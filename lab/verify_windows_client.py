"""Verify the frozen Windows installer and MCP with Python absent from PATH.

Only reuses this suite's disabled e2e accounts. --images opts into one real
Codex generation/edit pair. Credentials/transcripts remain in ignored .lab.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import subprocess
import time
import tomllib

from verify_provider_release import API, ROOT


def run_owned(command, *, input=None, timeout, **kwargs):
    """Terminate only this test's child tree if a frozen bootloader times out."""
    kwargs.pop('capture_output', None)
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, **kwargs) as process:
        try:
            stdout, stderr = process.communicate(input, timeout=timeout)
        except subprocess.TimeoutExpired:
            if os.name == 'nt':
                subprocess.run([str(Path(os.environ['SystemRoot']) / 'System32/taskkill.exe'),
                    '/PID', str(process.pid), '/T', '/F'], capture_output=True, timeout=15)
            else:
                process.kill()
            process.communicate(timeout=15)
            raise
        return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--client', type=Path, required=True)
    parser.add_argument('--accounts', type=Path, required=True)
    parser.add_argument('--admin-config', type=Path, required=True)
    parser.add_argument('--images', action='store_true')
    parser.add_argument('--public-installer', action='store_true', help='Download and run the published PowerShell bootstrap')
    parser.add_argument('--copied-command', action='store_true', help='Run the frontend-generated command with its key already included')
    args = parser.parse_args()
    client = args.client.resolve(strict=True)
    accounts_path = args.accounts.resolve(strict=True)
    if not accounts_path.is_relative_to((ROOT / '.lab').resolve()) or not accounts_path.parent.name.startswith('e2e'):
        raise ValueError('Only existing disposable suite accounts may be used')
    users = json.loads(accounts_path.read_text(encoding='utf-8'))
    cfg = json.loads(args.admin_config.read_text(encoding='utf-8-sig'))
    db_path = args.admin_config.resolve().parent / 'new-api.db'
    token_id = json.loads((ROOT / 'lab/results' / accounts_path.parent.name / 'public-e2e.json').read_text())['token_id']
    run = 'windows-client-' + secrets.token_hex(4)
    private = ROOT / '.lab' / run
    home = private / 'codex'
    home.mkdir(parents=True)
    report = {'run_id': run, 'client_sha256': hashlib.sha256(client.read_bytes()).hexdigest(),
        'checks': {}, 'images_requested': args.images, 'public_installer': args.public_installer,
        'copied_command': args.copied_command,
        'cleanup': {}, 'all_passed': False}
    report_path = ROOT / 'lab/results' / (run + '.json')
    original = {}

    def check(name, value):
        report['checks'][name] = bool(value)
        print(json.dumps({'check': name, 'passed': bool(value)}), flush=True)
        if not value:
            raise AssertionError(name)

    def ledger():
        with sqlite3.connect(db_path.as_uri() + '?mode=ro', uri=True) as db:
            owner = db.execute('select quota,used_quota from users where id=?', (users['owner']['id'],)).fetchone()
            member = db.execute('select quota,used_quota from users where id=?', (users['member']['id'],)).fetchone()
            token = db.execute('select remain_quota,used_quota from tokens where id=?', (token_id,)).fetchone()
            rows = db.execute('select id,quota,other from logs where token_id=? and type=2', (token_id,)).fetchall()
            return owner, member, token, rows

    admin = API()
    admin.login(cfg['admin_username'], cfg['admin_password'])
    try:
        with sqlite3.connect(db_path.as_uri() + '?mode=ro', uri=True) as db:
            for role in ('owner', 'member'):
                name, status = db.execute('select username,status from users where id=?', (users[role]['id'],)).fetchone()
                if name != accounts_path.parent.name + '_' + role or status != 2:
                    raise ValueError('Expected disabled suite-owned accounts')
                original[role] = status
        for role in original:
            admin.call('/api/user/manage', {'id': users[role]['id'], 'action': 'enable'})
        env = {k: v for k, v in os.environ.items() if 'proxy' not in k.lower()
            and k.upper() not in ('OPENAI_API_KEY', 'OPENAI_BASE_URL', 'REALYU_API_KEY', 'PYTHONPATH', 'PYTHONHOME')}
        env.update(CODEX_HOME=str(home), PATH=str(Path(os.environ['SystemRoot']) / 'System32'),
            PYTHONHOME=str(private / 'no-python-installed'), PYTHONPATH=str(private / 'no-python-packages'))
        check('python_not_on_path', not any((Path(p) / 'python.exe').exists() for p in env['PATH'].split(os.pathsep)))
        original_config = 'model="previous-model"\napproval_policy="on-request"\n[projects."C:/unrelated"]\ntrust_level="trusted"\n'
        (home / 'config.toml').write_text(original_config, encoding='utf-8')
        key = users['member']['api_key']
        command = [str(client), 'setup']
        installer_input = key + '\n'
        if args.public_installer:
            status, _, _, script = API().request('/downloads/realyu/setup.ps1')
            check('published_bootstrap_matches_source', status == 200 and script == (ROOT / 'web/public/downloads/realyu/setup.ps1').read_bytes())
            script_path = private / 'setup.ps1'
            script_path.write_bytes(script)
            powershell = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
            command = [str(powershell), '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(script_path)]
        if args.copied_command:
            # Use the exact frontend builder, passing the credential over stdin;
            # private command text never appears in process arguments or reports.
            source = ROOT / 'web/src/features/dashboard/components/overview/setup-command.ts'
            node = shutil.which('node')
            if not node:
                raise ValueError('Node is required for the test command builder')
            build_js = '''import {readFileSync,writeFileSync} from 'node:fs';
const input=JSON.parse(readFileSync(0,'utf8'));
const {buildSetupCommand}=await import(input.module);
writeFileSync(input.destination,buildSetupCommand('windows',input.key));'''
            generated_path = private / 'copied-command.ps1'
            built = subprocess.run([node, '--input-type=module', '-e', build_js],
                input=json.dumps({'module': source.as_uri(), 'destination': str(generated_path), 'key': key}),
                text=True, capture_output=True, timeout=30)
            check('frontend_command_generated', built.returncode == 0 and generated_path.exists())
            powershell = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
            command = [str(powershell), '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(generated_path)]
            installer_input = ''  # Any unexpected interactive prompt must fail this test.
        installed = run_owned(command, input=installer_input, text=True,
            encoding='utf-8', errors='replace', capture_output=True, env=env, timeout=75)
        (private / 'installer.log').write_text(installed.stdout + installed.stderr, encoding='utf-8')
        check('installer_completed_without_python', installed.returncode == 0)
        if args.public_installer or args.copied_command:
            check('download_progress_reaches_completion', '100.0%' in installed.stdout + installed.stderr)
        check('chinese_progress_is_readable_and_ordered',
            '\ufffd' not in installed.stdout and
            all(message in installed.stdout for message in (
                'Realyu 一键配置', '配置目录：', '[1/3] 正在验证 API 密钥',
                '[2/3] 原配置已备份。', '[3/3] 正在配置连接与图片功能',
                '设置完成，请重新打开 Codex。', '备份位置：')) and
            installed.stdout.index('[1/3]') < installed.stdout.index('[2/3]') < installed.stdout.index('[3/3]') < installed.stdout.index('设置完成'))
        config = tomllib.loads((home / 'config.toml').read_text(encoding='utf-8'))
        tools = config['mcp_servers']['realyu_images']
        installed_client = home / 'realyu-client.exe'
        check('image_tools_use_executable', tools['command'] == str(installed_client) and tools['args'] == ['images'])
        check('installed_executable_matches', hashlib.sha256(installed_client.read_bytes()).hexdigest() == report['client_sha256'])
        check('configuration_preserved_and_backed_up', config['projects'] == tomllib.loads(original_config)['projects']
            and next((home / 'realyu-backups').glob('*/config.toml')).read_text() == original_config)
        check('key_login_saved_without_exposing_key_in_config', json.loads((home / 'auth.json').read_text())['OPENAI_API_KEY'] == key
            and key not in (home / 'config.toml').read_text() and key not in installed.stdout + installed.stderr)
        calls = [{'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-03-26'}},
            {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'},
            {'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call', 'params': {'name': 'generate_image', 'arguments': {'prompt': ''}}}]
        protocol = run_owned([str(installed_client), 'images'], input=''.join(json.dumps(c) + '\n' for c in calls),
            text=True, capture_output=True, env=env, timeout=30)
        replies = [json.loads(line) for line in protocol.stdout.splitlines()]
        check('mcp_initialize_and_tools_without_python', protocol.returncode == 0 and len(replies) == 3
            and replies[0]['result']['protocolVersion'] == '2025-03-26'
            and {t['name'] for t in replies[1]['result']['tools']} == {'generate_image', 'edit_image'})
        check('invalid_image_rejected_by_packaged_tool', replies[2]['result']['isError'] is True)
        if args.copied_command:
            import importlib.util
            from unittest.mock import patch
            spec = importlib.util.spec_from_file_location('client_setup_relogin', ROOT / 'web/public/downloads/realyu/setup.py')
            setup = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(setup)
            codex = setup.find_codex()
            before_files = {name: (home / name).read_bytes() for name in ('config.toml', 'realyu-models.json', 'realyu-client.exe')}
            # A synthetic replacement validates local credential switching only;
            # it is never submitted to an upstream service or used for billing.
            replacement = 'sk-isolated-relogin-' + secrets.token_hex(16)
            relogin = run_owned([codex, 'login', '--with-api-key'], input=replacement + '\n',
                text=True, capture_output=True, env=env, timeout=30)
            check('relogin_changes_only_credentials', relogin.returncode == 0
                and json.loads((home / 'auth.json').read_text())['OPENAI_API_KEY'] == replacement
                and all((home / name).read_bytes() == value for name, value in before_files.items()))
            image_spec = importlib.util.spec_from_file_location('client_image_relogin', ROOT / 'web/public/downloads/realyu/realyu_images.py')
            images = importlib.util.module_from_spec(image_spec)
            image_spec.loader.exec_module(images)
            with patch.dict(os.environ, {'REALYU_CODEX_HOME': str(home), 'REALYU_API_KEY': ''}):
                check('image_helper_reads_replacement_key_without_reinstall', images.personal_key() == replacement)
            restored = run_owned([codex, 'login', '--with-api-key'], input=key + '\n',
                text=True, capture_output=True, env=env, timeout=30)
            check('original_test_key_restored', restored.returncode == 0
                and json.loads((home / 'auth.json').read_text())['OPENAI_API_KEY'] == key)
        if args.images:
            # Only the disposable config approves the explicitly requested image pair.
            text = (home / 'config.toml').read_text()
            (home / 'config.toml').write_text('project_doc_max_bytes = 0\n' + text.replace('approval_mode = "prompt"', 'approval_mode = "approve"'), encoding='utf-8')
            workspace = home / 'workspace'
            workspace.mkdir()
            import importlib.util
            spec = importlib.util.spec_from_file_location('client_setup', ROOT / 'web/public/downloads/realyu/setup.py')
            setup = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(setup)
            codex = setup.find_codex()
            before = ledger()
            prompt = ('Use Realyu image tools only. Generate exactly one 1024x1024 low-quality image of an orange kitten and a white Bichon '
                'running a neon cyberpunk barbecue stall, both clearly visible. Then edit the returned image exactly once, low quality 1024x1024, '
                'making the kitten apron green and dog apron orange. Use exactly one generate_image and one edit_image call. '
                'Do not use shell or other tools. Never retry. If generation fails, stop. Return the two image file paths.')
            print(json.dumps({'phase': 'codex_packaged_image_tools_started'}), flush=True)
            started = time.monotonic()
            generated = run_owned([codex, '-c', 'model_providers.realyu.request_max_retries=0', '-c',
                'model_providers.realyu.stream_max_retries=0', '-a', 'never', 'exec', '--skip-git-repo-check', '--ephemeral',
                '--ignore-rules', '-s', 'workspace-write', '-C', str(workspace), '--json', prompt], env=env,
                capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=600)
            (private / 'codex.jsonl').write_text(generated.stdout, encoding='utf-8')
            (private / 'codex.stderr').write_text(generated.stderr, encoding='utf-8')
            report['image_seconds'] = round(time.monotonic() - started, 2)
            calls = [e['item'] for line in generated.stdout.splitlines() if (e := json.loads(line)).get('type') == 'item.completed'
                and e.get('item', {}).get('type') == 'mcp_tool_call']
            check('codex_generated_and_edited_with_packaged_tool', generated.returncode == 0
                and [c['tool'] for c in calls] == ['generate_image', 'edit_image']
                and all(c.get('status') == 'completed' and not c.get('error') and not c.get('result', {}).get('isError') for c in calls))
            outputs = [json.loads(c['result']['content'][0]['text']) for c in calls]
            check('edit_reuses_generated_image', calls[1]['arguments']['image_path'] == outputs[0]['file'])
            report['artifacts'] = []
            for name, output in zip(('generation', 'edit'), outputs):
                path = Path(output['file']).resolve()
                check(name + '_isolated_valid_png', path.is_relative_to(home.resolve()) and path.read_bytes().startswith(b'\x89PNG\r\n\x1a\n'))
                destination = ROOT / 'lab/results' / (run + '-' + name + '.png')
                destination.write_bytes(path.read_bytes())
                report['artifacts'].append(destination.name)
            before_ids = {r[0] for r in before[3]}
            for _ in range(50):
                after = ledger()
                rows = [r for r in after[3] if r[0] not in before_ids]
                charge = before[0][0] - after[0][0]
                if 0 < charge == after[2][1] - before[2][1] == sum(r[1] for r in rows):
                    break
                time.sleep(.1)
            image_rows = [r for r in rows if any(s.get('name') == 'image_generation' for s in json.loads(r[2] or '{}').get('tool_surcharges', []))]
            check('wallet_key_and_bills_reconcile', 0 < charge == after[2][1] - before[2][1] == sum(r[1] for r in rows))
            check('two_image_bills_and_member_wallet_untouched', len(image_rows) == 2 and after[1] == before[1])
            report['charged_usd'] = charge / 500000
            check('bounded_spend', charge <= 250000)
        report['all_passed'] = all(report['checks'].values())
    except Exception as error:
        report['failure'] = {'type': type(error).__name__, 'stage': next(reversed(report['checks']), 'startup')}
    finally:
        for role in original:
            try:
                admin.call('/api/user/manage', {'id': users[role]['id'], 'action': 'disable'})
                with sqlite3.connect(db_path.as_uri() + '?mode=ro', uri=True) as db:
                    status = db.execute('select status from users where id=?', (users[role]['id'],)).fetchone()[0]
                report['cleanup'][role + '_disabled'] = status == original[role]
            except Exception:
                report['cleanup'][role + '_disabled'] = False
        report['all_passed'] = report['all_passed'] and all(report['cleanup'].values())
        report_path.write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(json.dumps({'report': str(report_path), 'all_passed': report['all_passed'], 'failure': report.get('failure')}), flush=True)
    return 0 if report['all_passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
