"""Bounded public account/usage acceptance; never deletes historical fixtures.

Creates two disposable users, performs one text request and optionally one real
image request, then disables both users. Secrets remain in ignored .lab files.
"""
import argparse
import base64
import json
from pathlib import Path
import secrets
import sqlite3
import time
import urllib.request
import urllib.error

import verify_provider_release as provider
from verify_provider_release import API, BASE, ROOT, NoRedirect


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--public-acceptance', action='store_true', required=True)
    parser.add_argument('--images', action='store_true')
    parser.add_argument('--admin-config', type=Path, required=True)
    parser.add_argument('--fixture-management-url', choices=(BASE, 'http://127.0.0.1:18300'), default=BASE,
                        help='Optionally prepare fixtures on loopback; inference and usage checks remain public.')
    args = parser.parse_args()
    provider.BASE = args.fixture_management_url
    run_id = 'account-usage-' + secrets.token_hex(4)
    private = ROOT / '.lab' / run_id
    private.mkdir()
    report_path = ROOT / 'lab/results' / (run_id + '.json')
    report = {'run_id': run_id, 'checks': {}, 'cleanup': {}, 'images_requested': args.images,
              'fixture_management_url': args.fixture_management_url, 'inference_and_usage_url': BASE,
              'started_at': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'all_passed': False}
    cfg = json.loads(args.admin_config.read_text(encoding='utf-8-sig'))
    users = {}
    admin = API()

    def save():
        report_path.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')

    def check(name, value):
        report['checks'][name] = bool(value)
        save()
        print(name, bool(value), flush=True)
        if not value:
            raise AssertionError(name)

    def rows_for(token_id):
        with sqlite3.connect((args.admin_config.parent / 'new-api.db').as_uri() + '?mode=ro', uri=True) as db:
            db.row_factory = sqlite3.Row
            return [dict(r) for r in db.execute('SELECT * FROM logs WHERE token_id=? AND type=2 ORDER BY id', (token_id,))]

    def response(key, image=False):
        payload = {'model': 'gpt-5.6-luna' if image else 'gpt-6-luna', 'stream': True, 'store': False,
                   'instructions': 'Follow the request.', 'input': [{'role': 'user', 'content': 'Reply exactly OK.'}]}
        if image:
            payload['input'][0]['content'] = 'Create an illustration of a kitten and a fluffy white bichon running a neon barbecue shop in a cyberpunk city, friendly and detailed.'
            payload['tools'] = [{'type': 'image_generation', 'model': 'gpt-image-2', 'quality': 'auto', 'size': 'auto', 'output_format': 'png'}]
            payload['tool_choice'] = {'type': 'image_generation'}
        req = urllib.request.Request(BASE + '/v1/responses', data=json.dumps(payload).encode(), headers={
            'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json', 'Accept': 'text/event-stream',
            'User-Agent': 'Realyu-Codex-Images/1.0'})
        completed = None
        encoded = None
        with urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect()).open(req, timeout=300) as stream:
            for line in stream:
                if not line.startswith(b'data:') or line[5:].strip() == b'[DONE]':
                    continue
                event = json.loads(line[5:].strip())
                if event.get('type') in ('error', 'response.failed', 'response.incomplete'):
                    raise RuntimeError('Relay response failed; not retried')
                item = event.get('item', {})
                if item.get('type') == 'image_generation_call' and item.get('result'):
                    encoded = item['result']
                if event.get('type') == 'response.completed':
                    completed = event['response']
                    for item in completed.get('output', []):
                        if item.get('type') == 'image_generation_call' and item.get('result'):
                            encoded = item['result']
                    break
        check('image_completed' if image else 'text_completed', completed and completed.get('status') == 'completed')
        if image:
            raw = base64.b64decode(encoded, validate=True)
            check('image_png', raw.startswith(b'\x89PNG\r\n\x1a\n') and len(raw) > 10000)
            image_path = report_path.with_suffix('.png')
            image_path.write_bytes(raw)
            report['image_artifact'] = image_path.name
        return completed.get('usage', {})

    try:
        status = API().call('/api/status')
        report['version'] = status['version']
        check('security_features_disabled', status.get('passkey_login') is False and
              status.get('two_fa_enrollment_enabled') is False and status.get('email_binding_enabled') is False and
              status.get('email_verification') is False)
        admin.login(cfg['admin_username'], cfg['admin_password'])
        for role in ('owner', 'member'):
            client = API()
            password = secrets.token_urlsafe(24)
            username = 'usage' + secrets.token_hex(4)
            client.call('/api/user/register', {'username': username, 'password': password})
            profile = client.login(username, password)
            users[role] = {'client': client, 'id': profile['id'], 'username': username, 'password': password}
            (private / 'accounts.json').write_text(json.dumps({r: {k: v for k, v in u.items() if k != 'client'} for r, u in users.items()}), encoding='utf-8')
            workspace = client.call('/api/workspace')
            check(role + '_key_created_at_registration', bool(workspace.get('api_key')))
            key = client.call('/api/workspace/key/reveal', {})['api_key']
            check(role + '_key_persistently_revealable', key == client.call('/api/workspace/key/reveal', {})['api_key'])
        owner, member = users['owner']['client'], users['member']['client']
        for path in ('/api/user/2fa/setup', '/api/user/2fa/enable', '/api/oauth/email/bind/start', '/api/oauth/email/bind'):
            check('disabled_' + path.rsplit('/', 1)[-1] + ('_email' if '/email/' in path else '_2fa'), owner.denied(path, {}))
        check('email_registration_verification_disabled', owner.denied('/api/verification?email=unused@example.com'))
        proof = owner.call('/api/verify', {'method': 'password', 'scope': 'access_token.generate', 'password': users['owner']['password']})
        code, value, _, _ = owner.request('/api/user/token', {}, headers={'X-Security-Proof': proof['proof_token']})
        check('password_verified_access_token_created', code == 200 and value.get('success') is True and isinstance(value.get('data'), str))
        check('security_proof_replay_rejected', owner.denied('/api/user/token', {}, headers={'X-Security-Proof': proof['proof_token']}))
        proof = owner.call('/api/verify', {'method': 'password', 'scope': 'access_token.revoke', 'password': users['owner']['password']})
        code, value, _, _ = owner.request('/api/user/token', {}, 'DELETE', {'X-Security-Proof': proof['proof_token']})
        check('access_token_revoked', code == 200 and value.get('success') is True and not owner.call('/api/user/token/status')['exists'])
        team = owner.call('/api/workspace/team', {'name': '白夜验收 ' + run_id[-8:]})
        check('chinese_team_name', team['name'].startswith('白夜验收'))
        invite = owner.call('/api/workspace/team/invites', {})
        member.call('/api/workspace/team/join', {'code': invite['code']})
        admin.call('/api/user/manage', {'id': users['owner']['id'], 'action': 'add_quota', 'mode': 'add', 'value': 250000})
        owner.call('/api/workspace/team/members/' + str(users['member']['id']), {'allowance_usd': 0.5}, 'PATCH')
        key = member.call('/api/workspace/key/reveal', {})['api_key']
        token_id = member.call('/api/workspace')['api_key']['id']
        provider.BASE = BASE
        wallet_before = owner.call('/api/user/self')['quota']
        member_before = member.call('/api/user/self')['quota']
        text_usage = response(key)
        if args.images:
            print('Generating one image through the public billed Responses route', flush=True)
            response(key, True)
        expected = 2 if args.images else 1
        for _ in range(30):
            rows = rows_for(token_id)
            if len(rows) == expected:
                break
            time.sleep(1)
        check('every_request_logged_once', len(rows) == expected)
        first = rows[0]
        other = json.loads(first['other'])
        check('upstream_token_totals_exact', first['prompt_tokens'] == text_usage['input_tokens'] and first['completion_tokens'] == text_usage['output_tokens'])
        check('upstream_cache_exact', other['cache_tokens'] == text_usage.get('input_tokens_details', {}).get('cached_tokens', 0))
        check('reported_usage_not_estimated', other.get('usage_estimated') is False)
        usage_query = '/api/log/self?type=2&start_timestamp=0&end_timestamp=' + str(int(time.time()) + 3600)
        member_logs = member.call(usage_query + '&user_id=1&username=' + cfg['admin_username'])
        check('member_logs_only_own_team_requests', member_logs['total'] == expected and all(r['token_id'] == token_id for r in member_logs['items']))
        check('owner_personal_view_excludes_member', owner.call(usage_query)['total'] == 0)
        check('member_logs_strip_admin_metadata', all('admin_info' not in json.loads(r['other']) for r in member_logs['items']))
        check('member_cannot_read_global_logs', member.denied('/api/log/'))
        stat = member.call('/api/log/self/stat?start_timestamp=0&end_timestamp=' + str(int(time.time()) + 3600))
        charge = sum(r['quota'] for r in rows)
        check('request_stats_match_ledger', stat['quota'] == charge)
        check('owner_wallet_matches_ledger', wallet_before - owner.call('/api/user/self')['quota'] == charge)
        check('member_personal_wallet_unchanged', member_before == member.call('/api/user/self')['quota'])
        team_member = next(row for row in owner.call('/api/workspace/team')['members'] if row['user_id'] == users['member']['id'])
        check('team_dashboard_matches_ledger', round(team_member['used_usd'] * 500000) == charge)
        check('bounded_cost', 0 < charge <= 250000)
        report['charged_usd'] = charge / 500000
        report['request_ids'] = [r['request_id'] for r in rows]
        report['text_usage'] = text_usage
        report['user_ids'] = {r: u['id'] for r, u in users.items()}
        check('admin_usage_stats_available', isinstance(admin.call('/api/log/stat'), dict))
        check('admin_trends_available', isinstance(admin.call('/api/data/?start_timestamp=0&end_timestamp=' + str(int(time.time()) + 3600)), list))
    except Exception as error:
        report['failure_type'] = type(error).__name__
        if isinstance(error, urllib.error.HTTPError):
            report['failure_http_status'] = error.code
            (private / 'http-error.bin').write_bytes(error.read())
        print('Acceptance failed:', type(error).__name__, flush=True)
    finally:
        provider.BASE = args.fixture_management_url
        for role, user in users.items():
            try:
                admin.call('/api/user/manage', {'id': user['id'], 'action': 'disable'})
                report['cleanup'][role + '_disabled'] = True
            except Exception:
                report['cleanup'][role + '_disabled'] = False
        report['all_passed'] = 'failure_type' not in report and all(report['checks'].values()) and all(report['cleanup'].values())
        save()
        print('REPORT', report_path, 'PASS' if report['all_passed'] else 'FAIL', flush=True)
    return 0 if report['all_passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
