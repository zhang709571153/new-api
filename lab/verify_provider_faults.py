"""Failure/concurrency/restart acceptance on the exact release binary, locally.

Creates a fresh database and only a loopback mock channel. Never reads production
credentials or routes to an external provider. Stops only owned Popen handles.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import socket
import sqlite3
import subprocess
import sys
import threading
import time

import verify_provider_release as client

ROOT = Path(__file__).resolve().parents[1]
PORT, BRIDGE, MOCK = 20500, 20501, 20580
client.BASE = f'http://127.0.0.1:{BRIDGE}'
API = client.API


class Upstream(BaseHTTPRequestHandler):
    calls = 0
    started = threading.Event()
    release = threading.Event()

    def log_message(self, *_):
        pass

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        type(self).calls += 1
        prompt = str(data.get('input', ''))
        if 'hold' in prompt:
            self.started.set()
            if not self.release.wait(15):
                self.send_error(504)
                return
        if 'disconnect' in prompt:
            self.connection.shutdown(socket.SHUT_RDWR)
            self.connection.close()
            return
        if 'failure' in prompt:
            self.send_response(500)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(b'{"error":{"message":"isolated fixture failure","type":"server_error"}}')
            return
        response = {'id': 'resp_fixture', 'object': 'response', 'created_at': int(time.time()),
            'status': 'completed', 'model': data.get('model'),
            'output': [{'id': 'msg_fixture', 'type': 'message', 'role': 'assistant', 'status': 'completed',
                'content': [{'type': 'output_text', 'text': 'OK', 'annotations': []}]}],
            'usage': {'input_tokens': 10, 'output_tokens': 2, 'total_tokens': 12,
                'input_tokens_details': {'cached_tokens': 0}, 'output_tokens_details': {'reasoning_tokens': 0}}}
        if data.get('stream'):
            events = [{'type': 'response.output_text.delta', 'delta': 'OK', 'output_index': 0, 'content_index': 0},
                {'type': 'response.output_item.done', 'output_index': 0, 'item': response['output'][0]},
                {'type': 'response.completed', 'response': response}]
            body = b''.join(('data: ' + json.dumps(e) + '\n\n').encode() for e in events)
            content_type = 'text/event-stream'
        else:
            body, content_type = json.dumps(response).encode(), 'application/json'
        self.send_response(200)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--binary', type=Path, required=True)
    args = parser.parse_args()
    binary = args.binary.resolve(strict=True)
    for port in (PORT, BRIDGE, MOCK):
        with socket.socket() as sock:
            if sock.connect_ex(('127.0.0.1', port)) == 0:
                raise RuntimeError(f'Port {port} occupied; refusing to reuse')
    run = 'faults-' + secrets.token_hex(4)
    private = ROOT / '.lab' / run
    private.mkdir()
    report = {'run_id': run, 'binary_sha256': hashlib.sha256(binary.read_bytes()).hexdigest(),
        'base_url': client.BASE, 'external_model_calls': 0, 'checks': {}, 'all_passed': False, 'failure': None}
    report_path = ROOT / 'lab/results' / (run + '.json')
    processes, handles = [], []
    server = ThreadingHTTPServer(('127.0.0.1', MOCK), Upstream)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    env = {k: v for k, v in os.environ.items() if 'proxy' not in k.lower()
        and k.upper() not in ('SQL_DSN', 'LOG_SQL_DSN', 'REDIS_CONN_STRING')}
    env.update(PORT=str(PORT), NEWAPI_PORT=str(PORT), BRIDGE_PORT=str(BRIDGE), BIND_ADDRESS='127.0.0.1',
        SQLITE_PATH=str(private / 'new-api.db') + '?_pragma=busy_timeout(30000)&_pragma=journal_mode(WAL)&_txlock=immediate',
        SESSION_SECRET=secrets.token_hex(32), GIN_MODE='release', RELAY_USER_CONCURRENCY='1',
        RELAY_CONCURRENCY_EXEMPT_IDS='', SESSION_COOKIE_SECURE='false', IMAGE_RESPONSES_MODEL='gpt-6-luna')

    def start(label, command):
        log = (private / (label + '.log')).open('ab')
        handles.append(log)
        process = subprocess.Popen([str(s) for s in command], cwd=private, env=env, stdout=log,
            stderr=subprocess.STDOUT, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        processes.append(process)
        return process

    def stop(process):
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=15)

    def ready():
        for _ in range(100):
            try:
                API().call('/api/setup')
                return
            except Exception:
                time.sleep(.2)
        raise RuntimeError('Isolated gateway did not become ready')

    def check(name, value):
        report['checks'][name] = bool(value)
        report_path.write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(json.dumps({'check': name, 'passed': bool(value)}), flush=True)
        if not value:
            raise AssertionError(name)

    def balances():
        with sqlite3.connect(private / 'new-api.db') as db:
            users = db.execute('select id,quota,used_quota,request_count from users order by id').fetchall()
            tokens = db.execute('select id,remain_quota,used_quota from tokens order by id').fetchall()
        return {'users': users, 'tokens': tokens}

    def refund_matches(before):
        for _ in range(30):
            if balances() == before:
                return True
            time.sleep(.1)
        return False

    def settled_balances(expected_requests):
        # A successful HTTP body can arrive before its asynchronous usage
        # counters/log row. Establish an exactly reconciled baseline first.
        for _ in range(50):
            snapshot = balances()
            owner_row = next(row for row in snapshot['users'] if row[0] == users['owner'][1])
            with sqlite3.connect(private / 'new-api.db') as db:
                count, total = db.execute('select count(*),coalesce(sum(quota),0) from logs where type=2').fetchone()
            if count == owner_row[3] == expected_requests and total == owner_row[2] == sum(row[2] for row in snapshot['tokens']) and owner_row[1] == 2500000 - total:
                return snapshot
            time.sleep(.1)
        raise AssertionError('Successful calls did not reconcile within five seconds')

    try:
        backend = start('backend', [binary, '--log-dir', private / 'logs'])
        start('bridge', [sys.executable, ROOT / 'lab/image_bridge.py'])
        ready()
        password = secrets.token_urlsafe(24)
        admin = API()
        admin.call('/api/setup', {'username': 'faultadmin', 'password': password, 'confirmPassword': password,
            'SelfUseModeEnabled': False, 'DemoSiteEnabled': False})
        admin.login('faultadmin', password)
        for key, value in {'ModelRatio': json.dumps({'gpt-6-luna': 1}),
            'CompletionRatio': json.dumps({'gpt-6-luna': 1}), 'quota_setting.trust_quota_usd': '0',
            'RetryTimes': '0'}.items():
            admin.call('/api/option/', {'key': key, 'value': value}, 'PUT')
        admin.call('/api/channel/', {'mode': 'single', 'channel': {'type': 1, 'name': 'isolated-fixture',
            'key': 'fixture-only-not-a-real-credential', 'base_url': f'http://127.0.0.1:{MOCK}',
            'models': 'gpt-6-luna', 'group': 'default', 'status': 1, 'priority': 0, 'weight': 1}})
        users = {}
        for role in ('owner', 'member', 'peer'):
            account = API()
            account.call('/api/user/register', {'username': role, 'password': password})
            profile = account.login(role, password)
            users[role] = (account, profile['id'])
        owner, member, peer = (users[r][0] for r in ('owner', 'member', 'peer'))
        admin.call('/api/user/manage', {'id': users['owner'][1], 'action': 'add_quota', 'mode': 'add', 'value': 2500000})
        owner.call('/api/workspace/team', {'name': 'Fault acceptance'})
        keys = {}
        for role in ('member', 'peer'):
            invite = owner.call('/api/workspace/team/invites', {})
            users[role][0].call('/api/workspace/team/join', {'code': invite['code']})
            owner.call('/api/workspace/team/members/' + str(users[role][1]), {'allowance_usd': 1}, 'PATCH')
            keys[role] = users[role][0].call('/api/workspace/key/reveal', {})['api_key']

        def relay(role, prompt, stream=False):
            return API(keys[role]).request('/v1/responses', {'model': 'gpt-6-luna', 'input': prompt,
                'max_output_tokens': 20, 'stream': stream})

        def after_release(role, label):
            started = time.monotonic()
            transient = 0
            for _ in range(50):
                response = relay(role, 'good')
                if response[0] != 429:
                    report.setdefault('slot_recovery', {})[label] = {'seconds': round(time.monotonic() - started, 3), 'transient_429': transient}
                    return response[0] == 200
                transient += 1
                time.sleep(.1)
            return False

        before_calls = Upstream.calls
        with ThreadPoolExecutor(max_workers=2) as pool:
            held = pool.submit(relay, 'member', 'hold')
            check('request_reaches_mock', Upstream.started.wait(10))
            rejected = relay('member', 'second')
            check('same_member_concurrency_429', rejected[0] == 429 and rejected[2].get('Retry-After') == '5')
            check('rejected_request_never_reaches_upstream', Upstream.calls == before_calls + 1)
            check('other_member_same_pool_not_blocked', relay('peer', 'good')[0] == 200)
            Upstream.release.set()
            check('first_request_completes', held.result(timeout=10)[0] == 200)
        check('slot_released_after_success', after_release('member', 'success'))
        successful = 3
        for failure in ('failure', 'disconnect'):
            before = settled_balances(successful)
            response = relay('member', failure)
            check(failure + '_not_success', response[0] >= 400)
            refunded = refund_matches(before)
            if not refunded:
                report['refund_difference'] = {'before': before, 'after': balances()}
            check(failure + '_refund_exact', refunded)
            check(failure + '_slot_released', after_release('member', failure))
            successful += 1
        settled_balances(successful)
        stream = relay('member', 'good', True)
        check('stream_is_sse_and_completed', stream[0] == 200 and 'text/event-stream' in stream[2].get('Content-Type', '')
            and b'response.completed' in stream[3] and b'OK' in stream[3])
        successful += 1
        before = settled_balances(successful)
        response = API(keys['member']).request('/v1/images/generations', {'model': 'gpt-image-2', 'prompt': 'failure',
            'quality': 'low', 'size': '1024x1024', 'n': 1})
        check('image_failure_not_success', response[0] >= 400)
        check('image_failure_refunded', refund_matches(before))
        before_count = Upstream.calls
        invalid = API(keys['member']).request('/v1/images/generations', {'prompt': 'good', 'n': 0})
        check('invalid_image_rejected_before_upstream', invalid[0] == 400 and Upstream.calls == before_count)
        before = balances()
        key_before = member.call('/api/workspace/key/reveal', {})['api_key']
        for index in (1, 2):
            stop(backend)
            backend = start('backend', [binary, '--log-dir', private / 'logs'])
            ready()
            check(f'restart_{index}_session_and_key_persist', member.call('/api/workspace/key/reveal', {})['api_key'] == key_before)
            check(f'restart_{index}_billing_persists', balances() == before)
        with sqlite3.connect(private / 'new-api.db') as db:
            check('sqlite_integrity', db.execute('pragma quick_check').fetchone()[0] == 'ok')
        report['all_passed'] = all(report['checks'].values())
    except Exception as error:
        report['failure'] = {'type': type(error).__name__, 'stage': next(reversed(report['checks']), 'startup')}
    finally:
        Upstream.release.set()
        for process in reversed(processes):
            stop(process)
        server.shutdown()
        server.server_close()
        worker.join(timeout=3)
        for log in handles:
            log.close()
        report['owned_processes_stopped'] = all(p.poll() is not None for p in processes)
        report['all_passed'] = report['all_passed'] and report['owned_processes_stopped']
        report_path.write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(json.dumps({'report': str(report_path), 'all_passed': report['all_passed'], 'failure': report['failure']}), flush=True)
    return 0 if report['all_passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
