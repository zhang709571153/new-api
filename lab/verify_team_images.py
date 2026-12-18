"""Real public generation and edit using the same personal key as Codex."""
import base64
import hashlib
import json
import time

from manage import Client, ROOT
from team_pilot import STATE, TEAM_MODELS, request


def main():
    member = json.loads(STATE.read_text(encoding='utf-8'))['pilot_alice']
    user = Client(member['user']['id'])
    user.login(member['user']['username'], member['password'])
    token = user.call('/api/token/' + str(member['token_id']))
    # Keep the existing bridge's parent model authorized; never silently swap it.
    token['model_limits'] = ','.join(TEAM_MODELS)
    user.call('/api/token/', token, 'PUT')
    before = user.call('/api/user/self')
    report = {'member': member['user']['username'], 'same_key_as_codex': True,
        'parent_model': 'gpt-5.6-luna', 'image_model': 'gpt-image-2', 'direct_public_network': True}
    for action in ('generation', 'edit'):
        payload = {'model': 'gpt-image-2', 'prompt': 'A simple flat illustration of one orange sailboat on a pale ivory background. No text.',
            'n': 1, 'size': '1024x1024', 'quality': 'low', 'response_format': 'b64_json'}
        endpoint = '/v1/images/generations'
        if action == 'edit':
            # The existing bridge accepts multipart for image edits.
            image_path = ROOT / 'lab/results/team-image-generation.png'
            boundary = 'realyu-team-pilot-image-boundary'
            fields = {**payload, 'prompt': 'Change the orange sailboat to teal. Keep the ivory background and composition.'}
            body = b''
            for name, value in fields.items():
                body += (f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n').encode()
            body += (f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="sailboat.png"\r\nContent-Type: image/png\r\n\r\n').encode()
            body += image_path.read_bytes() + f'\r\n--{boundary}--\r\n'.encode()
            import urllib.request
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            req = urllib.request.Request('https://api.realyu.fun/v1/images/edits', data=body,
                headers={'Authorization': 'Bearer ' + member['api_key'], 'User-Agent': 'codex_cli_rs/0.145.0',
                    'Content-Type': 'multipart/form-data; boundary=' + boundary})
            started = time.monotonic()
            with opener.open(req, timeout=300) as response:
                status, body = response.status, response.read()
        else:
            started = time.monotonic()
            status, body, _ = request(endpoint, member['api_key'], payload)
        if status != 200:
            raise RuntimeError(f'{action} failed with HTTP {status}: ' + body.decode(errors='replace')[:500])
        result = json.loads(body)
        image = base64.b64decode(result['data'][0]['b64_json'], validate=True)
        if not image.startswith(b'\x89PNG\r\n\x1a\n'):
            raise RuntimeError('Image result is not PNG')
        target = ROOT / 'lab/results' / ('team-image-' + action + '.png')
        target.write_bytes(image)
        report[action] = {'http_status': status, 'bytes': len(image), 'sha256': hashlib.sha256(image).hexdigest(),
            'seconds': round(time.monotonic() - started, 2), 'file': str(target),
            'usage': result.get('realyu_responses_usage')}
        print(json.dumps({action: report[action]}), flush=True)
    after = user.call('/api/user/self')
    rows = user.call('/api/log/self?p=0&page_size=100')['items']
    images = [x for x in rows if x['type'] == 2 and x['model_name'] == 'gpt-5.6-luna'
        and x['token_id'] == member['token_id']]
    report['charged_quota'] = before['quota'] - after['quota']
    report['checks'] = {'two_images_returned': True,
        'generation_edit_differ': report['generation']['sha256'] != report['edit']['sha256'],
        'two_new_requests': after['request_count'] - before['request_count'] == 2,
        'positive_charge': report['charged_quota'] > 0,
        'wallet_matches_used_delta': report['charged_quota'] == after['used_quota'] - before['used_quota'],
        'image_tool_billing_recorded': len(images) >= 2 and all('image' in row['other'] for row in images[:2])}
    target = ROOT / 'lab/results/team-image-verification.json'
    target.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps({'checks': report['checks'], 'charged_quota': report['charged_quota'], 'report': str(target)}))
    if not all(report['checks'].values()):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
