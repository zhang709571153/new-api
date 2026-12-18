"""Exercise the production PowerShell download function with a curl boundary fixture."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

STUB = r'''
$destination = $args[[array]::IndexOf($args, '-o') + 1]
if ($args -notcontains '--progress-bar' -or $args -notcontains '--continue-at') { throw 'Missing progress or resume option' }
$data = [IO.File]::ReadAllBytes((Join-Path $PSScriptRoot 'payload.bin'))
$offset = if (Test-Path -LiteralPath $destination) { (Get-Item -LiteralPath $destination).Length } else { 0 }
Add-Content -LiteralPath (Join-Path $PSScriptRoot 'offsets.txt') -Value $offset
if ($env:REALYU_TEST_TRANSFER -eq 'unsupported') { exit 33 }
$interrupted = $env:REALYU_TEST_TRANSFER -eq 'always' -or ($env:REALYU_TEST_TRANSFER -eq 'once' -and $offset -eq 0)
$count = if ($interrupted) { [Math]::Min(256, $data.Length - $offset) } else { $data.Length - $offset }
$stream = [IO.File]::Open($destination, [IO.FileMode]::Append)
try { $stream.Write($data, $offset, $count) } finally { $stream.Dispose() }
Write-Host '######## 25.0%'
if ($interrupted) { exit 28 }
Write-Host '################################ 100.0%'
exit 0
'''


@unittest.skipUnless(os.name == 'nt', 'Windows PowerShell required')
class WindowsDownloadTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='realyu-download-test-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.data = bytes(range(256)) * 64
        (self.root / 'payload.bin').write_bytes(self.data)
        (self.root / 'curl-fixture.ps1').write_text(STUB, encoding='utf-8-sig')
        self.expected = hashlib.sha256(self.data).hexdigest()
        source = ROOT / 'web/public/downloads/realyu/setup.ps1'
        harness = r'''
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$tokens = $null; $parseErrors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile('__SOURCE__', [ref]$tokens, [ref]$parseErrors)
if ($parseErrors.Count) { throw 'Invalid PowerShell script' }
$functions = $ast.FindAll({param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst]}, $true)
foreach ($function in $functions) { . ([scriptblock]::Create($function.Extent.Text)) }
function Start-Sleep { param($Seconds) }
try {
    Save-RealyuDownload -Uri 'https://api.realyu.fun/downloads/realyu/test.exe' -Destination (Join-Path $PSScriptRoot 'client.exe') -Sha256 '__HASH__' -Bytes 16384 -CurlExe (Join-Path $PSScriptRoot 'curl-fixture.ps1')
    Write-Host 'DOWNLOAD_VALIDATED'
} catch {
    Write-Host $_.Exception.Message
    exit 1
}
'''.replace('__SOURCE__', str(source).replace("'", "''")).replace('__HASH__', self.expected)
        self.script = self.root / 'test.ps1'
        self.script.write_text(harness, encoding='utf-8-sig')

    def run_download(self, mode='normal'):
        powershell = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
        return subprocess.run([str(powershell), '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(self.script)],
                              env={**os.environ, 'REALYU_TEST_TRANSFER': mode}, capture_output=True,
                              text=True, encoding='utf-8', timeout=15)

    def offsets(self):
        return [int(x) for x in (self.root / 'offsets.txt').read_text().splitlines()]

    def test_interruption_resumes_and_verified_cache_avoids_repeat_download(self):
        result = self.run_download('once')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.offsets(), [0, 256])
        self.assertIn('正在续传', result.stdout)
        self.assertIn('100.0%', result.stdout)
        self.assertEqual((self.root / 'client.exe').read_bytes(), self.data)
        self.assertEqual(self.run_download().returncode, 0)
        self.assertEqual(self.offsets(), [0, 256])

    def test_failed_run_preserves_partial_bytes_for_next_invocation(self):
        first = self.run_download('always')
        self.assertNotEqual(first.returncode, 0)
        self.assertIn('进度已保留', first.stdout)
        self.assertEqual(self.offsets(), [0, 256, 512])
        self.assertFalse((self.root / 'client.exe').exists())
        self.assertEqual((self.root / 'client.exe.part').stat().st_size, 768)
        second = self.run_download()
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertEqual(self.offsets()[-1], 768)
        self.assertEqual((self.root / 'client.exe').read_bytes(), self.data)

    def test_corrupt_download_never_becomes_an_executable(self):
        (self.root / 'payload.bin').write_bytes(b'x' * 16384)
        result = self.run_download()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('文件校验未通过', result.stdout)
        self.assertNotIn('DOWNLOAD_VALIDATED', result.stdout)
        self.assertFalse((self.root / 'client.exe').exists())
        self.assertFalse((self.root / 'client.exe.part').exists())

    def test_server_ignoring_ranges_does_not_overwrite_saved_progress(self):
        partial = self.root / 'client.exe.part'
        partial.write_bytes(self.data[:256])
        result = self.run_download('unsupported')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('暂不支持续传', result.stdout)
        self.assertEqual(partial.read_bytes(), self.data[:256])


if __name__ == '__main__':
    unittest.main()
