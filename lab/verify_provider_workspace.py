"""Isolated provider workspace acceptance; never runs against the public site.

Uses three disposable registered users and a local mock model. Existing staged
users and balances are untouched. Credentials are kept only under .lab/.
"""
import json
import os
from pathlib import Path
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / '.lab/provider-v2'
BASE = 'http://127.0.0.1:20301'


class API:
    def __init__(self, token=''):
        self.token = token
        self.http = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def request(self, path, data=None, method=None, *, expected=200):
        headers = {'Content-Type': 'application/json', 'User-Agent': 'Realyu-Workspace-Acceptance'}
        if self.token:
            headers['Authorization'] = 'Bearer ' + self.token
        req = urllib.request.Request(BASE + path, headers=headers, method=method,
            data=None if data is None else json.dumps(data).encode())
        try:
            response = self.http.open(req, timeout=30)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            raw = response.read()
            payload = json.loads(raw)
            accepted = (expected,) if isinstance(expected, int) else expected
            assert response.status in accepted, f'{path}: expected HTTP {expected}, got {response.status}'
            if expected == 200:
                assert payload.get('success') is not False, f'{path}: {payload.get("message")}'
                return payload.get('data', payload)
            return payload

    def login(self, username, password):
        result = self.request('/api/user/login', {'username': username, 'password': password})
        self.token = result['access_token']
        return self.request('/api/user/self')


class ModelFixture(BaseHTTPRequestHandler):
    calls = 0

    def log_message(self, *_):
        pass

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        type(self).calls += 1
        result = {'id': 'resp_workspace_fixture', 'object': 'response', 'created_at': int(time.time()),
            'status': 'completed', 'model': request.get('model', 'gpt-6-luna'),
            'output': [{'id': 'msg_fixture', 'type': 'message', 'role': 'assistant', 'status': 'completed',
                'content': [{'type': 'output_text', 'text': 'WORKSPACE-OK', 'annotations': []}]}],
            'usage': {'input_tokens': 100, 'output_tokens': 20, 'total_tokens': 120,
                'input_tokens_details': {'cached_tokens': 0}, 'output_tokens_details': {'reasoning_tokens': 0}}}
        if request.get('stream'):
            events = [{'type': 'response.output_text.delta', 'output_index': 0, 'content_index': 0, 'delta': 'WORKSPACE-OK'},
                {'type': 'response.output_item.done', 'output_index': 0, 'item': result['output'][0]},
                {'type': 'response.completed', 'response': result}]
            data = b''.join(('data: ' + json.dumps(event) + '\n\n').encode() for event in events)
            content_type = 'text/event-stream'
        else:
            data = json.dumps(result).encode()
            content_type = 'application/json'
        self.send_response(200)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def main():
    if os.environ.get('REALYU_WORKSPACE_ACCEPTANCE') != '1':
        raise RuntimeError('Set REALYU_WORKSPACE_ACCEPTANCE=1 to confirm isolated local fixture use')
    cfg = json.loads((PRIVATE / 'credentials.json').read_text())
    admin = API()
    admin.login(cfg['admin_username'], cfg['admin_password'])
    run = 'w' + secrets.token_hex(4)
    users = {}
    checks = {}
    channel_id = None
    fixture = ThreadingHTTPServer(('127.0.0.1', 20480), ModelFixture)
    worker = threading.Thread(target=fixture.serve_forever, daemon=True)
    worker.start()
    try:
        for role in ('owner', 'member', 'outsider'):
            username, password = run + '_' + role, secrets.token_urlsafe(20)
            client = API()
            client.request('/api/user/register', {'username': username, 'password': password})
            profile = client.login(username, password)
            users[role] = {'client': client, 'username': username, 'password': password, 'id': profile['id']}
        (PRIVATE / (run + '-credentials.json')).write_text(json.dumps({k: {n: v for n, v in x.items() if n != 'client'} for k, x in users.items()}), encoding='utf-8')
        checks['public_registration_and_login'] = True
        owner, member, outsider = (users[x]['client'] for x in ('owner', 'member', 'outsider'))
        for role, amount in (('owner', 10_000_000), ('member', 500_000)):
            admin.request('/api/user/manage', {'id': users[role]['id'], 'action': 'add_quota', 'mode': 'add', 'value': amount})
        owner.request('/api/workspace/key', {})
        personal = owner.request('/api/workspace/key/reveal', {})['api_key']
        checks['key_can_be_revealed_again'] = personal == owner.request('/api/workspace/key/reveal', {})['api_key']
        owner.request('/api/workspace/team', {'name': 'Workspace acceptance ' + run})
        invite = owner.request('/api/workspace/team/invites', {})
        member.request('/api/workspace/team/join', {'code': invite['code']})
        joined = member.request('/api/workspace')
        checks['member_mode_and_no_pool_exposure'] = joined['mode'] == 'member' and 'pool_balance_usd' not in joined
        members = owner.request('/api/workspace/team')['members']
        checks['owner_sees_joined_member'] = any(x['user_id'] == users['member']['id'] for x in members)
        owner.request('/api/workspace/team/members/' + str(users['member']['id']), {'allowance_usd': 1}, 'PATCH')
        assigned = member.request('/api/workspace/key/reveal', {})['api_key']
        checks['owner_and_member_reveal_same_assigned_key'] = assigned == owner.request('/api/workspace/team/members/' + str(users['member']['id']) + '/key/reveal', {})['api_key']
        checks['member_key_persists'] = assigned == member.request('/api/workspace/key/reveal', {})['api_key']
        before_owner = owner.request('/api/user/self')
        before_member = member.request('/api/user/self')
        admin.request('/api/channel/', {'mode': 'single', 'channel': {'type': 1, 'name': run + '-fixture',
            'key': 'fixture-not-an-external-credential', 'base_url': 'http://127.0.0.1:20480',
            'models': 'gpt-6-luna', 'group': 'default', 'status': 1, 'priority': 999, 'weight': 100}})
        channels = admin.request('/api/channel/?page_size=100')['items']
        channel_id = next(item['id'] for item in channels if item['name'] == run + '-fixture')
        result = API(assigned).request('/v1/responses', {'model': 'gpt-6-luna', 'input': 'fixture', 'max_output_tokens': 20})
        assert ModelFixture.calls == 1, 'Expected only the isolated model fixture to be called'
        after_owner = owner.request('/api/user/self')
        after_member = member.request('/api/user/self')
        workspace = member.request('/api/workspace')
        checks['relay_completed'] = result['status'] == 'completed'
        checks['shared_owner_wallet_charged'] = after_owner['quota'] < before_owner['quota']
        checks['member_personal_wallet_untouched'] = after_member['quota'] == before_member['quota']
        checks['member_usage_attributed'] = workspace['requests'] == 1 and workspace['used_usd'] > 0
        checks['member_cap_consumed'] = 0 < workspace['balance_usd'] < 1
        owner.request('/api/workspace/team/members/' + str(users['member']['id']), {'allowance_usd': 0}, 'PATCH')
        checks['zero_cap_shown'] = member.request('/api/workspace')['balance_usd'] == 0
        relay_payload = {'model': 'gpt-6-luna', 'input': 'must not reach model', 'max_output_tokens': 20}
        API(assigned).request('/v1/responses', relay_payload, expected=(401, 403))
        checks['zero_cap_blocked_before_upstream'] = ModelFixture.calls == 1
        owner.request('/api/workspace/team/members/' + str(users['member']['id']), {'allowance_usd': 1, 'status': 2}, 'PATCH')
        API(assigned).request('/v1/responses', relay_payload, expected=(401, 403))
        checks['disabled_member_blocked_before_upstream'] = ModelFixture.calls == 1
        owner.request('/api/workspace/team/members/' + str(users['member']['id']), {'status': 1}, 'PATCH')
        rotated = member.request('/api/workspace/key/rotate', {})['api_key']
        API(assigned).request('/v1/responses', relay_payload, expected=(401, 403))
        checks['rotated_key_is_different_and_old_key_denied'] = rotated != assigned and ModelFixture.calls == 1
        checks['rotated_key_persists'] = member.request('/api/workspace/key/reveal', {})['api_key'] == rotated
        own_usage = member.request('/api/workspace/usage')
        checks['usage_does_not_contain_secrets'] = assigned not in json.dumps(own_usage) and rotated not in json.dumps(own_usage)
        checks['rejections_not_charged'] = after_owner['quota'] == owner.request('/api/user/self')['quota']
        report = {'run': run, 'base_url': BASE, 'external_model_calls': 0, 'checks': checks, 'all_passed': all(checks.values())}
        (ROOT / 'lab/results/provider-workspace-verification.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(json.dumps(report), flush=True)
        assert report['all_passed']
    finally:
        if channel_id:
            admin.request('/api/channel/' + str(channel_id) + '/status', {'status': 2})
        fixture.shutdown()
        fixture.server_close()
        worker.join(timeout=5)


if __name__ == '__main__':
    main()
