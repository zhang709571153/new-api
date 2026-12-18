import importlib.util
import base64
import io
import json
import os
from pathlib import Path
import subprocess
import shutil
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / 'web/public/downloads/realyu/setup.py'
spec = importlib.util.spec_from_file_location('realyu_setup', SOURCE)
setup = importlib.util.module_from_spec(spec)
previous_bytecode = sys.dont_write_bytecode
try:
    sys.dont_write_bytecode = True
    spec.loader.exec_module(setup)
finally:
    sys.dont_write_bytecode = previous_bytecode


class ClientSetupTests(unittest.TestCase):
    def test_unix_image_tools_keep_private_runtime_and_verified_tls_after_setup(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            runtime = home / 'realyu-runtime' / 'private-runtime'
            runtime.mkdir(parents=True)
            cert = runtime / 'cacert.pem'
            cert.write_text('test certificate fixture')
            python = runtime / 'python/bin/python3.13'
            with patch.dict(os.environ, {'REALYU_CA_BUNDLE': str(cert)}):
                config = tomllib.loads(setup.merge_config('', home, python))
            images = config['mcp_servers']['realyu_images']
            self.assertEqual(images['command'], str(python))
            self.assertEqual(images['args'], ['-I', '-B', '-X', 'utf8', str(home / 'realyu_images.py')])
            self.assertEqual(images['env']['SSL_CERT_FILE'], str(cert))
            self.assertEqual(images['env']['REALYU_CODEX_HOME'], str(home))

    @unittest.skipUnless(os.name == 'nt' and shutil.which('node'), 'Windows PowerShell and Node required')
    def test_copied_command_binds_key_when_irm_returns_utf8_bom(self):
        source = Path(__file__).resolve().parents[1] / 'web/src/features/dashboard/components/overview/setup-command.ts'
        key = 'sk-bootstrap-fixture-only'
        builder = "import {readFileSync} from 'node:fs';const x=JSON.parse(readFileSync(0,'utf8'));const m=await import(x.source);process.stdout.write(m.buildSetupCommand('windows',x.key));"
        command = subprocess.check_output([shutil.which('node'), '--input-type=module', '-e', builder],
            input=json.dumps({'source':source.as_uri(),'key':key}),text=True,encoding='utf-8')
        bootstrap = "param([string]$ApiKey); if ($ApiKey -ne '" + key + "') { throw 'Key binding failed' }; 'BOUND_OK'"
        mock = "Remove-Item Alias:irm -Force -ErrorAction SilentlyContinue; function irm { return ([char]65279 + '" + bootstrap.replace("'", "''") + "') }; "
        script = "$ErrorActionPreference='Stop'; " + mock + command
        encoded = base64.b64encode(script.encode('utf-16le')).decode()
        powershell = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
        result = subprocess.run([str(powershell), '-NoProfile', '-EncodedCommand', encoded],capture_output=True,text=True,timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('BOUND_OK', result.stdout)

    def test_chinese_progress_matches_completed_steps_without_exposing_key(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            (home / 'config.toml').write_text('model="previous"\n', encoding='utf-8')
            key = 'sk-progress-test-only'
            output = io.StringIO()

            def validate(value):
                self.assertEqual(value, key)
                self.assertIn('[1/3] 正在验证 API 密钥', output.getvalue())
                self.assertNotIn('[2/3]', output.getvalue())

            def login(command, **kwargs):
                self.assertIn('[2/3] 原配置已备份。', output.getvalue())
                self.assertIn('[3/3] 正在配置连接与图片功能', output.getvalue())
                self.assertNotIn('设置完成', output.getvalue())
                (home / 'auth.json').write_text(json.dumps({'OPENAI_API_KEY': key}), encoding='utf-8')
                return subprocess.CompletedProcess(command, 0)

            with patch.dict(os.environ, {'CODEX_HOME': directory}), \
                    patch.object(setup, 'find_codex', return_value='/test/codex'), \
                    patch.object(setup.sys, 'stdin', io.StringIO(key + '\n')), \
                    patch.object(setup.sys, 'stdout', output), \
                    patch.object(setup, 'validate_key', side_effect=validate), \
                    patch.object(setup.subprocess, 'run', side_effect=login):
                setup.main()
            self.assertIn('设置完成，请重新打开 Codex。', output.getvalue())
            self.assertIn('备份位置：', output.getvalue())
            self.assertNotIn(key, output.getvalue())

    def test_failed_validation_does_not_report_backup_or_success(self):
        output = io.StringIO()
        with patch.object(setup, 'find_codex', return_value='/test/codex'), \
                patch.object(setup.sys, 'stdin', io.StringIO('invalid\n')), \
                patch.object(setup.sys, 'stdout', output), \
                patch.object(setup, 'validate_key', side_effect=ValueError('密钥验证未通过')), \
                patch.object(setup, 'install') as install:
            with self.assertRaisesRegex(ValueError, '密钥验证未通过'):
                setup.main()
        install.assert_not_called()
        self.assertNotIn('[2/3]', output.getvalue())
        self.assertNotIn('设置完成', output.getvalue())

    def test_powershell_bom_is_decoded_independently_of_windows_code_page(self):
        for prefix in (b'', b'\xef\xbb\xbf'):
            stream = io.TextIOWrapper(io.BytesIO(prefix + b'sk-piped-input-test-only\r\n'), encoding='gbk')
            with self.subTest(prefix=prefix), patch.object(setup.sys, 'stdin', stream):
                self.assertEqual(setup.read_key(), 'sk-piped-input-test-only')

    def test_piped_setup_reads_key_without_console_prompt_or_echo(self):
        key = 'sk-piped-input-test-only'
        output = io.StringIO()
        with patch.object(setup, 'find_codex', return_value='/test/codex'), \
                patch.object(setup.sys, 'stdin', io.StringIO(key + '\n')), \
                patch.object(setup.sys, 'stdout', output), \
                patch.object(setup.getpass, 'getpass') as prompt, \
                patch.object(setup, 'validate_key') as validate, \
                patch.object(setup, 'install', return_value=Path('/test/backup')):
            setup.main()
        prompt.assert_not_called()
        validate.assert_called_once_with(key)
        self.assertNotIn(key, output.getvalue())

    def test_standalone_install_uses_bundled_image_tools_without_python(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            key = 'sk-standalone-test-only-key'

            def login(command, **kwargs):
                self.assertNotIn(key, str(command))
                self.assertEqual(kwargs['input'], key + '\n')
                (home / 'auth.json').write_text(json.dumps({'OPENAI_API_KEY': key}))
                return subprocess.CompletedProcess(command, 0)

            with patch.object(setup.subprocess, 'run', side_effect=login):
                setup.install(home, '/unused-python', '/codex', key, b'EXE fixture',
                    b'{"models":[]}', standalone=True)
            config = tomllib.loads((home / 'config.toml').read_text())
            image_tools = config['mcp_servers']['realyu_images']
            self.assertEqual(image_tools['command'], str(home / 'realyu-client.exe'))
            self.assertEqual(image_tools['args'], ['images'])
            self.assertEqual(image_tools['tools']['generate_image']['approval_mode'], 'prompt')
            self.assertEqual((home / 'realyu-client.exe').read_bytes(), b'EXE fixture')
            self.assertFalse((home / 'realyu_images.py').exists())
            self.assertNotIn(key, (home / 'config.toml').read_text())

    def test_failed_standalone_update_restores_previous_executable_and_credentials(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            before = {'config.toml': b'model="old"\n', 'auth.json': b'{"tokens":{}}',
                'realyu-client.exe': b'previous executable'}
            for name, data in before.items():
                (home / name).write_bytes(data)
            with patch.object(setup.subprocess, 'run', return_value=subprocess.CompletedProcess([], 1)):
                with self.assertRaises(ValueError):
                    setup.install(home, '/unused-python', '/codex', 'sk-test-only-key',
                        b'new executable', b'{"models":[]}', standalone=True)
            for name, data in before.items():
                self.assertEqual((home / name).read_bytes(), data)

    def test_key_validation_uses_explicit_installer_user_agent(self):
        with patch.object(setup.urllib.request, 'build_opener') as build:
            build.return_value.open.return_value = io.BytesIO(b'{"data":[]}')
            setup.validate_key('sk-client-install-test-key')
            request = build.return_value.open.call_args.args[0]
            self.assertEqual(request.get_header('User-agent'), 'Realyu-Setup/1.0')

    def test_merge_preserves_unrelated_configuration_and_is_repeatable(self):
        source = '''# User preference
model = "old-model"
profile = "work"
approval_policy = "on-request"
[projects."C:/work"]
trust_level = "trusted"
[model_providers.other]
base_url = "https://example.com/v1"
[mcp_servers.other]
command = "other-tool"
[model_providers.realyu]
name = "Previous Realyu"
base_url = "https://old.example.com/v1"
[mcp_servers.realyu_images]
command = "old-python"
'''
        home = Path('/example/codex')
        first = setup.merge_config(source, home, '/example/python')
        second = setup.merge_config(first, home, '/example/python')
        self.assertEqual(first, second)
        self.assertIn('# User preference', first)
        after = tomllib.loads(first)
        self.assertEqual(after['model'], 'gpt-6-luna')
        self.assertEqual(after['service_tier'], 'default')
        self.assertEqual(after['projects'], tomllib.loads(source)['projects'])
        self.assertEqual(after['mcp_servers']['other'], {'command': 'other-tool'})
        self.assertEqual(after['model_providers']['realyu']['base_url'], setup.BASE)

    def test_unusual_config_is_rejected_without_silent_loss(self):
        source = 'model="old"\ndeveloper_instructions="""\n[model_providers.realyu]\nKeep this text\n"""\n'
        with self.assertRaises((ValueError, tomllib.TOMLDecodeError)):
            setup.merge_config(source, Path('/test'), '/python')
        with self.assertRaises(ValueError):
            setup.merge_config('forced_login_method="chatgpt"', Path('/test'), '/python')

    def test_failed_login_restores_original_config_credentials_and_helper(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            before = {'config.toml': b'model="old"\n',
                'auth.json': b'{"tokens":{"access_token":"old-test-oauth"}}',
                'realyu_images.py': b'# old helper'}
            for name, data in before.items():
                (home / name).write_bytes(data)
            with patch.object(setup.subprocess, 'run', return_value=subprocess.CompletedProcess([], 1)):
                with self.assertRaises(ValueError):
                    setup.install(home, '/python', '/codex', 'sk-test-only-key', b'# new helper', b'{"models":[]}')
            for name, data in before.items():
                self.assertEqual((home / name).read_bytes(), data)
                self.assertEqual(next((home / 'realyu-backups').glob('*/' + name)).read_bytes(), data)

    def test_login_passes_key_via_stdin_only_and_selects_file_credentials(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            key = 'sk-not-a-real-key-for-test'

            def login(command, **kwargs):
                self.assertNotIn(key, str(command))
                self.assertEqual(kwargs['input'], key + '\n')
                self.assertEqual(kwargs['env']['CODEX_HOME'], str(home.resolve()))
                self.assertEqual(tomllib.loads((home / 'config.toml').read_text())['cli_auth_credentials_store'], 'file')
                (home / 'auth.json').write_text(json.dumps({'OPENAI_API_KEY': key, 'tokens': None}))
                return subprocess.CompletedProcess(command, 0)

            with patch.object(setup.subprocess, 'run', side_effect=login):
                backup = setup.install(home, '/python', '/codex', key, b'# image helper', b'{"models":[]}')
            self.assertTrue(backup.is_dir())
            self.assertEqual(json.loads((home / 'auth.json').read_text())['OPENAI_API_KEY'], key)
            self.assertNotIn(key, (home / 'config.toml').read_text())

    def test_invalid_key_does_not_make_a_request_and_redirects_are_rejected(self):
        with patch.object(setup.urllib.request, 'build_opener') as opener:
            with self.assertRaises(ValueError):
                setup.validate_key('not-a-key')
            opener.assert_not_called()
        with self.assertRaises(ValueError):
            setup.NoRedirect().redirect_request(None)


if __name__ == '__main__':
    unittest.main()
