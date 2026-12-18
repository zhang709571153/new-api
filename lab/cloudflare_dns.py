"""Back up and switch only api.realyu.fun; never modifies another hostname."""
import argparse, base64, json, pathlib, urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
RUNTIME = ROOT / '.lab'
HOST = 'api.realyu.fun'
TUNNEL = '301de9e9-190f-4339-bdca-b07796a5f439'

def call(path, method='GET', payload=None):
    pem = (pathlib.Path.home() / '.cloudflared/cert.pem').read_text()
    cert = json.loads(base64.b64decode(''.join(s for s in pem.splitlines() if not s.startswith('---'))))
    headers = {'Authorization': 'Bearer ' + cert['apiToken'], 'Content-Type': 'application/json'}
    req = urllib.request.Request('https://api.cloudflare.com/client/v4' + path.replace('{zone}', cert['zoneID']),
        headers=headers, method=method, data=None if payload is None else json.dumps(payload).encode())
    with urllib.request.urlopen(req, timeout=30) as resp:
        result = json.load(resp)
    if not result['success']:
        raise RuntimeError('Cloudflare request unsuccessful')
    return result['result']

def main():
    action = argparse.ArgumentParser()
    action.add_argument('action', choices=['backup', 'switch', 'restore', 'status'])
    args = action.parse_args()
    RUNTIME.mkdir(exist_ok=True)
    backup = RUNTIME / 'dns-before.json'
    records = call('/zones/{zone}/dns_records?name=' + HOST)
    if args.action == 'backup':
        if backup.exists():
            raise RuntimeError('Original backup already exists; refusing to overwrite recovery data')
        backup.write_text(json.dumps(records, indent=2), encoding='utf-8')
    elif args.action == 'switch':
        assert backup.exists(), 'Run backup first'
        assert len(records) == 1 and records[0]['type'] == 'CNAME', 'Unexpected DNS shape; inspect before switch'
        call('/zones/{zone}/dns_records/' + records[0]['id'], 'PATCH',
             {'type': 'CNAME', 'name': HOST, 'content': TUNNEL + '.cfargotunnel.com', 'proxied': True})
        records = call('/zones/{zone}/dns_records?name=' + HOST)
    elif args.action == 'restore':
        original = json.loads(backup.read_text())
        assert len(original) == 1 and len(records) == 1
        old = original[0]
        call('/zones/{zone}/dns_records/' + records[0]['id'], 'PATCH',
             {k: old[k] for k in ['type', 'name', 'content', 'ttl', 'proxied']})
        records = call('/zones/{zone}/dns_records?name=' + HOST)
    print(json.dumps({'action': args.action, 'records': [{k: r.get(k) for k in ['type','name','content','proxied']} for r in records]}))

if __name__ == '__main__':
    main()
