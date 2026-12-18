"""Verify attribution and access controls without spending additional model tokens."""
import json
import os
import sqlite3
import time
import urllib.request
import urllib.error

from manage import Client, PRIVATE, ROOT, read_settings
from team_pilot import MODELS, STATE, admin_client, request


def main():
    state = json.loads(STATE.read_text(encoding='utf-8'))
    admin = admin_client()
    members = [state['pilot_alice'], state['pilot_bob']]
    report = {'checks': {}, 'members': [], 'base_url': os.environ.get('REALYU_PUBLIC_BASE', 'https://api.realyu.fun') + '/v1'}
    checks = report['checks']
    payload = {'model': 'gpt-6-luna', 'stream': True, 'input': 'This request must be rejected before inference.'}
    checks['invalid_key_401'] = request('/v1/responses', 'sk-invalid-team-test', payload)[0] == 401
    checks['anonymous_team_denied'] = request('/api/team/overview')[0] == 401
    for member in members:
        name, uid = member['user']['username'], member['user']['id']
        client = Client(uid)
        client.login(name, member['password'])
        # Member cannot read another employee's key, logs or administrator report.
        other = next(x for x in members if x is not member)
        try:
            client.call('/api/token/' + str(other['token_id']))
            checks[name + '_key_isolation'] = False
        except (RuntimeError, urllib.error.HTTPError):
            checks[name + '_key_isolation'] = True
        try:
            client.call('/api/team/overview')
            checks[name + '_admin_denied'] = False
        except (RuntimeError, urllib.error.HTTPError):
            checks[name + '_admin_denied'] = True
        self_logs = client.call('/api/log/self?p=0&page_size=100')['items']
        checks[name + '_log_isolation'] = all(x['user_id'] == uid for x in self_logs)
        original = client.call('/api/user/self')
        token = client.call('/api/token/' + str(member['token_id']))
        try:
            admin.call('/api/user/manage', {'id': uid, 'action': 'add_quota', 'mode': 'override', 'value': 0})
            status, body, _ = request('/v1/responses', member['api_key'], payload)
            checks[name + '_empty_wallet_403'] = status == 403 and b'insufficient_user_quota' in body
        finally:
            admin.call('/api/user/manage', {'id': uid, 'action': 'add_quota', 'mode': 'override', 'value': original['quota']})
        try:
            admin.call('/api/user/manage', {'id': uid, 'action': 'disable'})
            checks[name + '_disabled_denied'] = request('/v1/responses', member['api_key'], payload)[0] == 403
        finally:
            admin.call('/api/user/manage', {'id': uid, 'action': 'enable'})
            # Native security invalidates browser sessions when disabled.
            client.login(name, member['password'])
        try:
            client.call('/api/token/?status_only=true', {'id': member['token_id'], 'status': 2}, 'PUT')
            checks[name + '_revoked_key_denied'] = request('/v1/responses', member['api_key'], payload)[0] == 401
        finally:
            client.call('/api/token/?status_only=true', {'id': member['token_id'], 'status': token['status']}, 'PUT')
        forbidden = {**payload, 'model': 'gpt-4.1'}
        checks[name + '_key_model_restriction'] = request('/v1/responses', member['api_key'], forbidden)[0] == 403
        after = client.call('/api/user/self')
        checks[name + '_rejections_not_billed'] = after['quota'] == original['quota'] and after['used_quota'] == original['used_quota']
        with sqlite3.connect(PRIVATE / 'new-api.db') as db:
            db.row_factory = sqlite3.Row
            rows = db.execute('SELECT user_id,token_id,model_name,prompt_tokens,completion_tokens,quota FROM logs WHERE user_id=? AND type=2', (uid,)).fetchall()
            key_row = db.execute('SELECT used_quota FROM tokens WHERE id=?', (member['token_id'],)).fetchone()
        checks[name + '_wallet_key_ledger_match'] = sum(row['quota'] for row in rows) == after['used_quota'] == key_row['used_quota']
        text_rows = [row for row in rows if row['model_name'] in MODELS]
        checks[name + '_rates_correct'] = bool(text_rows) and all(row['quota'] == (row['prompt_tokens'] + row['completion_tokens']) * MODELS[row['model_name']] for row in text_rows)
        checks[name + '_attribution_correct'] = bool(rows) and all(row['token_id'] == member['token_id'] for row in rows)
        report['members'].append({'username': name, 'user_id': uid, 'token_id': member['token_id'],
            'remaining_quota': after['quota'], 'used_quota': after['used_quota'], 'requests': len(rows)})
    overview = admin.call('/api/team/overview')
    checks['overview_matches_members'] = all(next(x for x in overview['members'] if x['id'] == m['user_id'])['period_quota'] == m['used_quota'] for m in report['members'])
    # Verify the publicly reachable administrator login without printing any credential.
    cfg = read_settings()
    status, body, _ = request('/api/user/login', payload={'username': cfg['admin_username'], 'password': cfg['admin_password']})
    checks['admin_public_login'] = status == 200 and json.loads(body).get('success') is True
    report['all_passed'] = all(checks.values())
    target = ROOT / 'lab/results/team-verification.json'
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=True, indent=2))
    if not report['all_passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
