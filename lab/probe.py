"""Real requests using only the isolated tenant's New API key, never OAuth."""
import argparse, base64, hashlib, json, pathlib, time, urllib.request, urllib.error
from manage import read_settings

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / 'lab/results'

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--base', default='http://127.0.0.1:18301')
    parser.add_argument('--image', action='store_true')
    args = parser.parse_args()
    key = read_settings()['api_key']
    if args.image:
        path = '/v1/images/generations'
        payload = {'model': 'gpt-image-2', 'prompt': 'A small blue square centered on a white background.',
            'n': 1, 'size': '1024x1024', 'quality': 'low', 'response_format': 'b64_json'}
    else:
        path = '/v1/responses'
        payload = {'model': 'gpt-5.6-luna', 'instructions': 'Reply exactly as requested.', 'store': False, 'stream': True,
            'input': [{'role': 'user', 'content': [{'type': 'input_text', 'text': 'Reply exactly REALYU-NEWAPI-LAB-OK'}]}]}
    req = urllib.request.Request(args.base + path, data=json.dumps(payload).encode(),
        headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
    start = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            body = resp.read()
            status = resp.status
    except urllib.error.HTTPError as error:
        status, body = error.code, error.read()
    report = {'url': args.base + path, 'status': status, 'seconds': round(time.monotonic() - start, 2)}
    OUT.mkdir(exist_ok=True)
    if status != 200:
        report['error'] = body.decode(errors='replace')[:1000]
    elif args.image:
        result = json.loads(body)
        image = base64.b64decode(result['data'][0]['b64_json'])
        target = OUT / 'bridge-image.png'
        target.write_bytes(image)
        report.update(image_bytes=len(image), image_sha256=hashlib.sha256(image).hexdigest(), file=str(target))
    else:
        parts = []
        for line in body.splitlines():
            if not line.startswith(b'data:'):
                continue
            try:
                event = json.loads(line[5:].strip())
            except ValueError:
                continue
            if event.get('type') == 'response.output_text.delta':
                parts.append(event.get('delta', ''))
            if event.get('type') == 'response.completed':
                report['usage'] = {k: v for k, v in event.get('response', {}).get('usage', {}).items() if k != 'attribution'}
                report['completed'] = True
        report['text'] = ''.join(parts)
    target = OUT / ('bridge-image.json' if args.image else 'text-probe.json')
    target.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report))

if __name__ == '__main__':
    main()
