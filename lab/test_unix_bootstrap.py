"""Run the real POSIX bootstrap in an isolated shell with no Python on PATH.

Network, host architecture and the foreign interpreter are boundary fixtures.
This verifies installer behavior, not execution of Mach-O binaries on Windows.
"""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / 'web/public/downloads/realyu'

BOUNDARY = '''
import hashlib, json, os, pathlib, shutil, sys, urllib.parse
def native(value):
    if os.name == 'nt' and len(value) > 3 and value[0] == '/' and value[2] == '/':
        return value[1] + ':' + value[2:]
    return value
kind, *args = sys.argv[1:]
root = pathlib.Path(os.environ['FIXTURE_ROOT'])
if kind == 'uname':
    print(os.environ['FIXTURE_OS'] if args == ['-s'] else os.environ['FIXTURE_ARCH'])
elif kind == 'sha256sum':
    path = pathlib.Path(native(args[0]))
    print(hashlib.sha256(path.read_bytes()).hexdigest() + '  ' + str(path))
elif kind == 'curl':
    url = next(a for a in args if a.startswith('https://'))
    assert url.startswith('https://api.realyu.fun/downloads/realyu/')
    assert 'sk-' not in url
    name = pathlib.Path(urllib.parse.urlsplit(url).path).name
    assert '--progress-bar' in args and '--continue-at' in args
    assert '--silent' not in args and '--retry' not in args
    destination = pathlib.Path(native(args[args.index('-o') + 1]))
    offset = destination.stat().st_size if destination.exists() else 0
    with (root / 'downloads.jsonl').open('a') as log: log.write(json.dumps({'name':name,'offset':offset}) + '\\n')
    if os.environ.get('FAIL_DOWNLOAD') == name: sys.exit(22)
    data = (root / 'assets' / name).read_bytes()
    if name == 'fixture-runtime.tar.gz' and (os.environ.get('INTERRUPT_ALWAYS') or (os.environ.get('INTERRUPT_ONCE') and offset == 0)):
        with destination.open('ab') as output: output.write(data[offset:offset+max(1,len(data)//8)])
        print('######## 12.5%', file=sys.stderr)
        sys.exit(28)
    with destination.open('ab') as output: output.write(data[offset:])
    print('################################ 100.0%', file=sys.stderr)
elif kind == 'sleep': pass
elif kind == 'runtime':
    assert args[:2] == ['-I', '-B']
    if '-c' in args: sys.exit(0)
    assert pathlib.Path(native(os.environ['SSL_CERT_FILE'])).read_bytes() == b'fixture-ca'
    assert os.environ['REALYU_CA_BUNDLE'] == os.environ['SSL_CERT_FILE']
    key = sys.stdin.readline().strip()
    assert key == 'sk-unix-bootstrap-fixture-only'
    if os.environ.get('FAIL_INSTALL'):
        print('密钥验证未通过', file=sys.stderr); sys.exit(1)
    print('[1/3] 正在验证 API 密钥…')
    print('[2/3] 原配置已备份。')
    print('[3/3] 正在配置连接与图片功能…')
    print('设置完成，请重新打开 Codex。')
else: raise ValueError(kind)
'''


class UnixBootstrapTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='realyu-unix-test-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        self.assets = self.root / 'assets'
        self.assets.mkdir()
        if os.name == 'nt':
            git = Path(shutil.which('git')).resolve().parents[1]
            self.shell = git / 'usr/bin/sh.exe'
        else:
            self.shell = Path('/bin/sh')
        self.assertTrue(self.shell.exists())
        (self.root / 'boundary.py').write_text(BOUNDARY, encoding='utf-8')
        python = shlex.quote(Path(sys.executable).as_posix())
        boundary = shlex.quote((self.root / 'boundary.py').as_posix())
        self.wrapper = f'#!/bin/sh\nexec {python} -I -B -X utf8 {boundary} '
        for name in ['uname', 'curl', 'sha256sum', 'sleep']:
            path = self.bin / name
            path.write_text(self.wrapper + name + ' "$@"\n', encoding='utf-8', newline='\n')
            path.chmod(0o755)
        # Keep only the shell's system tools on PATH; Python is an absolute boundary fixture.
        if os.name == 'nt':
            tar = self.bin / 'tar'
            tar.write_text('#!/bin/sh\nexec "C:/Windows/system32/tar.exe" "$@"\n', newline='\n')
            tar.chmod(0o755)
        runtime = (self.wrapper + 'runtime "$@"\n').encode()
        archive = self.assets / 'fixture-runtime.tar.gz'
        with tarfile.open(archive, 'w:gz') as tar:
            entry = tarfile.TarInfo('python/bin/python3.13')
            entry.size = len(runtime)
            entry.mode = 0o755
            tar.addfile(entry, io.BytesIO(runtime))
        for name, data in [('cacert.pem', b'fixture-ca'), ('setup.py', b'fixture-installer'),
                           ('realyu_images.py', b'fixture-images'), ('models.json', b'{}')]:
            (self.assets / name).write_bytes(data)
        digest = lambda name: hashlib.sha256((self.assets / name).read_bytes()).hexdigest()
        pins = '\n'.join([
            "realyu_version='fixture-v1'", "realyu_archive='fixture-runtime.tar.gz'",
            f"realyu_digest='{digest('fixture-runtime.tar.gz')}'", "realyu_cert='cacert.pem'",
            f"realyu_cert_digest='{digest('cacert.pem')}'", f"realyu_setup_digest='{digest('setup.py')}'",
            f"realyu_images_digest='{digest('realyu_images.py')}'", f"realyu_models_digest='{digest('models.json')}'",
        ])
        source = (PUBLIC / 'setup.sh').read_text(encoding='utf-8')
        source = re.sub(r'(?s)# BEGIN PINNED ASSETS\n.*?# END PINNED ASSETS', '# BEGIN PINNED ASSETS\n' + pins + '\n# END PINNED ASSETS', source)
        self.script = self.root / 'setup.sh'
        self.script.write_text(source, encoding='utf-8', newline='\n')
        self.home = self.root / 'home with spaces'
        self.home.mkdir()
        (self.home / 'config.toml').write_bytes(b'model="existing"\n')
        shell_home = self.home.as_posix()
        if os.name == 'nt': shell_home = '/' + shell_home[0].lower() + shell_home[2:]
        self.env = {**os.environ, 'FIXTURE_ROOT': str(self.root), 'FIXTURE_OS': 'Darwin', 'FIXTURE_ARCH': 'arm64',
                    'CODEX_HOME': shell_home, 'PYTHONHOME': 'nonexistent-user-python', 'PYTHONPATH': 'nonexistent-user-python'}
        self.env['PATH'] = self.bin.as_posix() + os.pathsep + str(self.shell.parent)
        if os.name != 'nt':
            self.env['PATH'] += ':/usr/bin:/bin'

    def run_setup(self):
        result = subprocess.run([str(self.shell), str(self.script), 'sk-unix-bootstrap-fixture-only'],
                                env=self.env, capture_output=True, text=True, encoding='utf-8', timeout=30)
        self.assertNotIn('sk-unix-bootstrap-fixture-only', result.stdout + result.stderr)
        self.assertFalse(list((self.home / 'realyu-runtime').glob('.setup.*')))
        return result

    def test_first_install_without_system_python_then_cached_runtime(self):
        check = subprocess.run([str(self.shell), '-c', 'command -v python; command -v python3'], env=self.env, capture_output=True)
        if os.name == 'nt': self.assertNotEqual(check.returncode, 0)
        first = self.run_setup()
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertIn('首次使用，正在下载运行组件', first.stdout)
        self.assertTrue(first.stdout.rstrip().endswith('设置完成，请重新打开 Codex。'))
        private = self.home / 'realyu-runtime/fixture-v1-aarch64-apple-darwin/python/bin/python3.13'
        self.assertTrue(private.exists())
        second = self.run_setup()
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertIn('运行组件已就绪', second.stdout)
        downloads = (self.root / 'downloads.jsonl').read_text()
        self.assertEqual(downloads.count('fixture-runtime.tar.gz'), 1)

    def test_supported_architectures_select_the_expected_persistent_runtime(self):
        for system, arch, target in [('Darwin', 'x86_64', 'x86_64-apple-darwin'),
                                      ('Linux', 'x86_64', 'x86_64-unknown-linux-gnu'),
                                      ('Linux', 'aarch64', 'aarch64-unknown-linux-gnu')]:
            with self.subTest(system=system, arch=arch):
                self.env.update(FIXTURE_OS=system, FIXTURE_ARCH=arch)
                result = self.run_setup()
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue((self.home / f'realyu-runtime/fixture-v1-{target}/python/bin/python3.13').exists())

    def test_corrupt_download_is_rejected_before_extraction_and_keeps_configuration(self):
        (self.assets / 'fixture-runtime.tar.gz').write_bytes(b'corrupt')
        result = self.run_setup()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('下载文件不完整', result.stderr)
        self.assertNotIn('设置完成', result.stdout)
        self.assertEqual((self.home / 'config.toml').read_bytes(), b'model="existing"\n')

    def test_network_failure_reports_chinese_error_without_success(self):
        self.env['FAIL_DOWNLOAD'] = 'fixture-runtime.tar.gz'
        result = self.run_setup()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('进度已保留', result.stderr)
        self.assertNotIn('设置完成', result.stdout)

    def test_interruption_automatically_resumes_partial_bytes_with_progress(self):
        self.env['INTERRUPT_ONCE'] = '1'
        result = self.run_setup()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('正在续传', result.stdout)
        self.assertIn('100.0%', result.stderr)
        requests = [json.loads(line) for line in (self.root / 'downloads.jsonl').read_text().splitlines()]
        offsets = [r['offset'] for r in requests if r['name'] == 'fixture-runtime.tar.gz']
        self.assertEqual(offsets[0], 0)
        self.assertGreater(offsets[1], 0)
        self.assertEqual(len(offsets), 2)

    def test_failed_invocation_retains_download_for_next_command_run(self):
        self.env['INTERRUPT_ALWAYS'] = '1'
        first = self.run_setup()
        self.assertNotEqual(first.returncode, 0)
        self.assertIn('进度已保留', first.stderr)
        partials = list((self.home / 'realyu-runtime/downloads').glob('*.part'))
        self.assertEqual(len(partials), 1)
        saved_bytes = partials[0].stat().st_size
        self.assertGreater(saved_bytes, 0)
        del self.env['INTERRUPT_ALWAYS']
        second = self.run_setup()
        self.assertEqual(second.returncode, 0, second.stderr)
        requests = [json.loads(line) for line in (self.root / 'downloads.jsonl').read_text().splitlines()]
        offsets = [r['offset'] for r in requests if r['name'] == 'fixture-runtime.tar.gz']
        self.assertEqual(offsets[-1], saved_bytes)
        self.assertFalse(partials[0].exists())

    def test_installer_failure_is_propagated_without_success(self):
        self.env['FAIL_INSTALL'] = '1'
        result = self.run_setup()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('密钥验证未通过', result.stderr)
        self.assertNotIn('设置完成', result.stdout)

    def test_cached_certificate_corruption_stops_image_runtime_setup(self):
        self.assertEqual(self.run_setup().returncode, 0)
        cert = self.home / 'realyu-runtime/fixture-v1-aarch64-apple-darwin/cacert.pem'
        cert.write_bytes(b'corrupt')
        result = self.run_setup()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('下载文件不完整', result.stderr)


if __name__ == '__main__':
    unittest.main()
