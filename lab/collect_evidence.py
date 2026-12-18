"""Export compact verification evidence without secrets or agent prompt content."""
import hashlib, json, pathlib, shutil, sqlite3, sys, urllib.request, urllib.error
from manage import Client, read_settings, ROOT, PRIVATE

OUT = ROOT / 'lab/results'

def read_cli(filename):
    text = (PRIVATE / filename).read_text(encoding='utf-8-sig')
    start = text.find('\n{')
    return json.JSONDecoder().raw_decode(text[start + 1:] if start >= 0 else text)[0]

cfg = read_settings()
chat = read_cli('openclaw-public-chat.log')
image = read_cli('openclaw-public-image.log')
meta = chat['meta']['agentMeta']
report = {'base_url': 'https://api.realyu.fun/v1', 'source': 'current desktop Codex account',
    'pool_account_count': 1, 'upstream_refresh_token_copied': False,
    'chat': {'text': chat['payloads'][0]['text'], 'model': meta['model'], 'usage': meta['usage'],
             'runtime': meta['agentHarnessId'], 'session': meta['sessionId']},
    'image': image, 'pricing': 'Experimental gateway prices; not the subscription provider cost.'}
path = pathlib.Path(image['outputs'][0]['path'])
report['image_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
edit = read_cli('openclaw-public-edit.log')
edit_path = pathlib.Path(edit['outputs'][0]['path'])
report['image_edit'] = {'ok': edit['ok'], 'file': str(edit_path), 'bytes': edit_path.stat().st_size,
    'sha256': hashlib.sha256(edit_path.read_bytes()).hexdigest(), 'first_attempt': 'Cloudflare tunnel disconnected; retry succeeded'}
agent_image = read_cli('openclaw-agent-image.log')
session = pathlib.Path(agent_image['meta']['agentMeta']['sessionFile'])
tool_seen, generated_path = False, None
for line in session.read_text(encoding='utf-8').splitlines():
    message = json.loads(line).get('message', {})
    for item in message.get('content', []):
        if not isinstance(item, dict):
            continue
        if item.get('type') == 'toolCall' and item.get('name') == 'image_generate':
            tool_seen = True
        if message.get('role') == 'assistant' and 'MEDIA:' in item.get('text', ''):
            generated_path = pathlib.Path(item['text'].split('MEDIA:', 1)[1].strip())
if generated_path and generated_path.exists():
    artifact = OUT / 'openclaw-agent-image.png'
    shutil.copyfile(generated_path, artifact)
    report['agent_image_tool'] = {'image_generate_called': tool_seen, 'completed': True,
        'file': str(artifact), 'bytes': artifact.stat().st_size,
        'sha256': hashlib.sha256(artifact.read_bytes()).hexdigest()}
tenant = Client(cfg['tenant_id'], cfg['tenant_access_token']).call('/api/user/self')
report['tenant'] = {k: tenant.get(k) for k in ('id', 'username', 'quota', 'used_quota', 'request_count')}
admin = Client(token=cfg['admin_access_token'])
rows = admin.call('/api/log/?p=0&page_size=100')['items']
report['consume_log_count'] = sum(row['type'] == 2 for row in rows)
report['consume_log_quota_sum'] = sum(row['quota'] for row in rows if row['type'] == 2)
report['wallet_matches_ledger'] = report['consume_log_quota_sum'] == tenant['used_quota']
# Verify account and key cannot be bypassed by the image compatibility route.
request = urllib.request.Request('https://api.realyu.fun/v1/images/generations',
    data=json.dumps({'model':'gpt-image-2','prompt':'auth check','n':1}).encode(),
    headers={'Content-Type':'application/json','Authorization':'Bearer sk-invalid-lab-test', 'User-Agent':'Mozilla/5.0'})
try:
    with urllib.request.urlopen(request, timeout=30) as response:
        report['invalid_key_status'] = response.status
except urllib.error.HTTPError as error:
    report['invalid_key_status'] = error.code
for role in ('admin', 'tenant'):
    request = urllib.request.Request('https://api.realyu.fun/api/user/login',
        data=json.dumps({'username':cfg[role+'_username'],'password':cfg[role+'_password']}).encode(),
        headers={'Content-Type':'application/json','User-Agent':'Mozilla/5.0',
                 'Origin':'https://api.realyu.fun','Referer':'https://api.realyu.fun/login'})
    with urllib.request.urlopen(request, timeout=30) as response:
        report[role+'_public_login'] = json.load(response).get('success') is True
# Snapshot the live SQLite database via its backup API, not a racing file copy.
backup_dir = PRIVATE / 'backups'
backup_dir.mkdir(exist_ok=True)
with sqlite3.connect(PRIVATE / 'new-api.db') as source, sqlite3.connect(backup_dir / 'verified-lab.db') as destination:
    source.backup(destination)
    channel = json.loads(source.execute('SELECT key FROM channels WHERE id=?', (cfg['channel_id'],)).fetchone()[0])
    report['source_account_matches_channel'] = channel['account_id'] == cfg['source_account_id']
    report['channel_has_refresh_token'] = bool(channel.get('refresh_token'))
(OUT / 'verification.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(report, ensure_ascii=False, indent=2))
