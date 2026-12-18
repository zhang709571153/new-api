"""Small, repeatable team pilot. Secrets and rollback data stay in ignored .lab/."""
import argparse
import json
import os
import pathlib
import sqlite3
import urllib.error
import urllib.request

from manage import BASE, Client, PRIVATE, ROOT, read_settings

MODELS = {'gpt-6-luna': 1, 'gpt-6-sol': 3, 'gpt-6-astra': 6}
TEAM_MODELS = list(MODELS) + ['gpt-5.6-luna', 'gpt-image-2']
STATE = PRIVATE / 'team-pilot.json'


def admin_client():
    cfg = read_settings()
    client = Client()
    client.login(cfg['admin_username'], cfg['admin_password'])
    return client


def save(value):
    STATE.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def configure():
    admin = admin_client()
    cfg = read_settings()
    options = {x['key']: x['value'] for x in admin.call('/api/option/')}
    updates = {
        'RegisterEnabled': 'false', 'LogConsumeEnabled': 'true',
        'SelfUseModeEnabled': 'false', 'DataExportEnabled': 'true',
        'general_setting.quota_display_type': 'CUSTOM',
        'general_setting.custom_currency_symbol': '点',
        'general_setting.custom_currency_exchange_rate': '1',
    }
    for name, additions in [('ModelRatio', MODELS),
                            ('CompletionRatio', dict.fromkeys(MODELS, 1)),
                            ('CacheRatio', dict.fromkeys(MODELS, 1))]:
        value = json.loads(options.get(name, '{}'))
        value.update(additions)
        updates[name] = json.dumps(value)
    channel = admin.call('/api/channel/' + str(cfg['channel_id']))
    snapshot = PRIVATE / 'backups' / 'before-team-pilot.json'
    snapshot.parent.mkdir(exist_ok=True)
    if not snapshot.exists():
        snapshot.write_text(json.dumps({'options': {k: options.get(k) for k in updates},
            'channel': {k: channel[k] for k in ('id', 'models', 'name', 'group')},
            'binary_name': cfg.get('binary_name', 'new-api.exe')}, indent=2), encoding='utf-8')
        with sqlite3.connect(PRIVATE / 'new-api.db') as source, sqlite3.connect(snapshot.with_suffix('.db')) as target:
            source.backup(target)
    for key, value in updates.items():
        admin.call('/api/option/', {'key': key, 'value': value}, 'PUT')
    models = list(dict.fromkeys(channel['models'].split(',') + list(MODELS)))
    admin.call('/api/channel/', {'id': cfg['channel_id'], 'models': ','.join(models),
        'group': channel['group']}, 'PUT')
    print(json.dumps({'configured': True, 'models': MODELS, 'billing': 'internal points, not subscription cost',
        'backup': str(snapshot)}, ensure_ascii=False))


def provision():
    state = json.loads(STATE.read_text(encoding='utf-8')) if STATE.exists() else {}
    for name in ('pilot_alice', 'pilot_bob'):
        if name not in state:
            state[name] = admin_client().call('/api/team/members', {
                'username': name, 'display_name': '验收 A' if name == 'pilot_alice' else '验收 B',
                'quota': 500000, 'models': TEAM_MODELS})
            save(state)
    print(json.dumps({'test_members': [{k: v for k, v in row['user'].items() if k in ('id', 'username', 'quota')}
        for row in state.values()], 'private_credentials': str(STATE)}, ensure_ascii=False))


def request(path, key='', payload=None, base=None, method=None):
    # Bypass all local proxy variables: this verifies the employee-facing route.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    headers = {'User-Agent': 'codex_cli_rs/0.145.0', 'Content-Type': 'application/json'}
    if key:
        headers['Authorization'] = 'Bearer ' + key
    base = base or os.environ.get('REALYU_PUBLIC_BASE', 'https://api.realyu.fun')
    req = urllib.request.Request(base + path, headers=headers, method=method,
        data=None if payload is None else json.dumps(payload).encode())
    try:
        with opener.open(req, timeout=180) as response:
            return response.status, response.read(), dict(response.headers)
    except urllib.error.HTTPError as error:
        return error.code, error.read(), dict(error.headers)


def probe(name, model):
    state = json.loads(STATE.read_text(encoding='utf-8'))
    status, body, headers = request('/v1/responses', state[name]['api_key'], {
        'model': model, 'instructions': 'Reply exactly as requested.', 'stream': True, 'store': False,
        'reasoning': {'effort': 'low'},
        'input': [{'role': 'user', 'content': 'Reply exactly REALYU-TEAM-OK'}]})
    report = {'member': name, 'model': model, 'http_status': status,
        'base_url': os.environ.get('REALYU_PUBLIC_BASE', 'https://api.realyu.fun'), 'proxy_environment': False}
    parts = []
    for line in body.splitlines():
        if line.startswith(b'data:'):
            try:
                event = json.loads(line[5:])
            except ValueError:
                continue
            if event.get('type') == 'response.output_text.delta':
                parts.append(event.get('delta', ''))
            if event.get('type') == 'response.completed':
                report['completed'] = True
                report['usage'] = {k: v for k, v in event.get('response', {}).get('usage', {}).items()
                    if k in ('input_tokens', 'output_tokens', 'total_tokens', 'input_tokens_details')}
    report['text'] = ''.join(parts)
    if status != 200 or not report.get('completed'):
        report['error'] = body.decode(errors='replace')[:1200]
    out = ROOT / 'lab/results' / ('team-' + name + '-' + model + '.json')
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False))
    if not report.get('completed') or report['text'] != 'REALYU-TEAM-OK':
        raise SystemExit(1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['configure', 'provision', 'probe'])
    parser.add_argument('--member', default='pilot_alice')
    parser.add_argument('--model', default='gpt-6-luna')
    args = parser.parse_args()
    if args.action == 'configure':
        configure()
    elif args.action == 'provision':
        provision()
    else:
        probe(args.member, args.model)
