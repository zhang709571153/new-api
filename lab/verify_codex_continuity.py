"""Bounded live Codex conversation/compact/resume test in a disposable home.

Reuses only disabled accounts owned by verify_provider_release. Never changes
the operator's Codex configuration; transcripts and credentials stay in .lab.
"""
import argparse
import json
import os
from pathlib import Path
import queue
import secrets
import sqlite3
import subprocess
import threading
import time

from verify_provider_release import API, ROOT


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--accounts', type=Path, required=True)
    parser.add_argument('--admin-config', type=Path, required=True)
    parser.add_argument('--installed-home', type=Path, required=True)
    args = parser.parse_args()
    accounts = args.accounts.resolve(strict=True)
    assert accounts.is_relative_to((ROOT / '.lab').resolve()) and accounts.parent.name.startswith('e2e')
    installed = args.installed_home.resolve(strict=True)
    assert installed.is_relative_to((ROOT / '.lab').resolve())
    users = json.loads(accounts.read_text())
    cfg = json.loads(args.admin_config.read_text(encoding='utf-8-sig'))
    db_path = args.admin_config.resolve().parent / 'new-api.db'
    codex = (ROOT / '.lab/codex-binary-path.txt').read_text().strip()
    run = 'codex-continuity-' + secrets.token_hex(4)
    private = ROOT / '.lab' / run
    home = private / 'home'
    workspace = private / 'workspace'
    home.mkdir(parents=True)
    workspace.mkdir()
    # This is exactly the installer configuration; change only paths to isolate it.
    for name in ('config.toml', 'realyu-models.json', 'auth.json'):
        value = (installed / name).read_text(encoding='utf-8')
        if name == 'config.toml':
            value = value.replace(str(installed).replace('\\', '\\\\'), str(home).replace('\\', '\\\\'))
        (home / name).write_text(value, encoding='utf-8')
    report = {'run_id': run, 'checks': {}, 'cleanup': {}, 'all_passed': False}
    admin = API()
    admin.login(cfg['admin_username'], cfg['admin_password'])
    enabled = []
    process = None
    events = []

    def ledger():
        with sqlite3.connect(db_path.as_uri() + '?mode=ro', uri=True) as db:
            wallet = db.execute('select quota from users where id=?', (users['owner']['id'],)).fetchone()[0]
            rows = db.execute('select id,quota,model_name,prompt_tokens,completion_tokens from logs where user_id=? and type=2 order by id', (users['owner']['id'],)).fetchall()
        return wallet, rows

    def check(name, value):
        report['checks'][name] = bool(value)
        print(json.dumps({'check': name, 'passed': bool(value)}), flush=True)
        assert value, name

    try:
        with sqlite3.connect(db_path.as_uri() + '?mode=ro', uri=True) as db:
            for role in ('owner', 'member'):
                assert db.execute('select username,status from users where id=?', (users[role]['id'],)).fetchone() == (accounts.parent.name + '_' + role, 2)
        for role in ('owner', 'member'):
            admin.call('/api/user/manage', {'id': users[role]['id'], 'action': 'enable'})
            enabled.append(role)
        env = {k: v for k, v in os.environ.items() if 'proxy' not in k.lower() and k.upper() not in ('OPENAI_API_KEY', 'OPENAI_BASE_URL', 'REALYU_API_KEY')}
        env['CODEX_HOME'] = str(home)
        before, old_rows = ledger()
        (private / 'baseline.json').write_text(json.dumps({'wallet': before, 'ids': [r[0] for r in old_rows]}))
        messages = queue.Queue()
        with (private / 'stderr.log').open('w', encoding='utf-8') as stderr:
            process = subprocess.Popen([codex, '-c', 'mcp_servers.realyu_images.enabled=false', '-c', 'model_providers.realyu.request_max_retries=0', '-c', 'model_providers.realyu.stream_max_retries=0', 'app-server'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=stderr, text=True, encoding='utf-8', env=env, cwd=workspace)

            def read():
                for line in process.stdout:
                    try:
                        messages.put(json.loads(line))
                    except ValueError:
                        pass

            threading.Thread(target=read, daemon=True).start()

            def send(method, params, ident=None):
                data = {'jsonrpc': '2.0', 'method': method, 'params': params}
                if ident is not None:
                    data['id'] = ident
                process.stdin.write(json.dumps(data) + '\n')
                process.stdin.flush()

            def wait(predicate, timeout=65):
                deadline = time.monotonic() + timeout
                while time.monotonic() < deadline:
                    data = messages.get(timeout=max(.1, deadline - time.monotonic()))
                    events.append(data)
                    if 'error' in data and data.get('id') is not None:
                        raise AssertionError('RPC failed: ' + str(data['error'].get('code')))
                    if predicate(data):
                        return data
                raise TimeoutError('Codex did not finish')

            send('initialize', {'clientInfo': {'name': 'realyu_acceptance', 'version': '1.0'}}, 1)
            wait(lambda d: d.get('id') == 1)
            send('initialized', {})
            send('thread/start', {'model': 'gpt-6-luna', 'modelProvider': 'realyu', 'cwd': str(workspace), 'approvalPolicy': 'never', 'sandbox': 'read-only', 'ephemeral': True, 'baseInstructions': 'Follow the user. Answer concisely. Do not use tools. Preserve any remembered code when summarizing.'}, 2)
            thread = wait(lambda d: d.get('id') == 2)['result']['thread']['id']
            send('turn/start', {'threadId': thread, 'effort': 'low', 'input': [{'type': 'text', 'text': 'Remember our project code CYAN-7391 and reply OK.', 'text_elements': []}]}, 3)
            first = wait(lambda d: d.get('method') == 'turn/completed')
            check('initial_conversation_completed', first['params']['turn']['status'] == 'completed')
            marker = len(events)
            send('thread/compact/start', {'threadId': thread}, 4)
            compact = wait(lambda d: d.get('method') == 'turn/completed')
            check('manual_compaction_completed', compact['params']['turn']['status'] == 'completed')
            check('compaction_event_received', any(d.get('method') in ('thread/compacted', 'item/completed') and (d.get('method') == 'thread/compacted' or d.get('params', {}).get('item', {}).get('type') == 'contextCompaction') for d in events[marker:]))
            marker = len(events)
            send('turn/start', {'threadId': thread, 'effort': 'low', 'input': [{'type': 'text', 'text': 'What was our project code? Reply with the code only.', 'text_elements': []}]}, 5)
            final = wait(lambda d: d.get('method') == 'turn/completed')
            check('conversation_continues_after_compaction', final['params']['turn']['status'] == 'completed')
            text = '\n'.join(d.get('params', {}).get('item', {}).get('text', '') for d in events[marker:] if d.get('method') == 'item/completed')
            check('remembered_fact_survives_compaction', 'CYAN-7391' in text)
            after, rows = ledger()
            old_ids = {r[0] for r in old_rows}
            added = [r for r in rows if r[0] not in old_ids]
            check('wallet_matches_logged_charges', before - after == sum(r[1] for r in added))
            check('bounded_spend', 0 <= before - after < 25000)
            check('three_requests_logged', len(added) == 3)
            report['charged_usd'] = (before - after) / 500000
            report['requests'] = [dict(zip(('log_id', 'quota', 'model', 'input_tokens', 'output_tokens'), r)) for r in added]
            report['all_passed'] = all(report['checks'].values())
    except Exception as error:
        report['failure'] = type(error).__name__ + ': ' + str(error)[:150]
    finally:
        if process and process.poll() is None:
            subprocess.run(['taskkill.exe', '/PID', str(process.pid), '/T', '/F'], capture_output=True, timeout=15)
        (private / 'transcript.json').write_text(json.dumps(events), encoding='utf-8')
        for role in enabled:
            admin.call('/api/user/manage', {'id': users[role]['id'], 'action': 'disable'})
            report['cleanup'][role] = True
        admin.call('/api/user/auth/logout', {})
        (ROOT / 'lab/results' / (run + '.json')).write_text(json.dumps(report, indent=2))
        print(json.dumps(report, indent=2), flush=True)
    assert report['all_passed']


if __name__ == '__main__':
    main()
