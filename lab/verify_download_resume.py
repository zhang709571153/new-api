"""Public HTTP range checks plus an interrupted/resumed real macOS package transfer."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / 'web/public/downloads/realyu'
BASE = 'https://api.realyu.fun/downloads/realyu/'


def main():
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    lock = json.loads((ROOT / 'lab/unix-runtime-lock.json').read_text())
    report = {'range_checks': {}, 'all_passed': False, 'native_macos_execution': False}
    assets = ['runtime/' + item['file'] for item in lock['runtimes'].values()] + ['realyu-client.exe']
    for name in assets:
        data = (PUBLIC / name).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        url = BASE + name + '?v=' + digest + '&download=2'
        request = urllib.request.Request(url, headers={'Range': 'bytes=1024-2047', 'User-Agent': 'Realyu-Setup/1.0', 'Accept-Encoding': 'identity'})
        with opener.open(request, timeout=90) as response:
            assert response.status == 206, f'Range ignored: {name}, status={response.status}'
            assert response.read() == data[1024:2048]
            assert response.headers['Content-Length'] == '1024'
            assert response.headers['Content-Range'] == f'bytes 1024-2047/{len(data)}'
            assert 'no-transform' in response.headers['Cache-Control']
            assert not response.headers.get('Content-Encoding')
        report['range_checks'][name] = True
        print('Public range verified: ' + name, flush=True)

    for name in ['setup.ps1', 'setup.sh', 'windows-client.json']:
        request = urllib.request.Request(BASE + name + '?v=2', headers={'User-Agent': 'Realyu-Setup/1.0'})
        with opener.open(request, timeout=30) as response:
            assert 'no-store' in response.headers['Cache-Control']
            assert response.read() == (PUBLIC / name).read_bytes()
    report['bootstrap_latest_uncached'] = True

    asset = lock['runtimes']['aarch64-apple-darwin']
    url = BASE + 'runtime/' + asset['file'] + '?v=' + asset['sha256'] + '&download=2'
    private = ROOT / '.lab/download-resume-v386'
    private.mkdir(parents=True, exist_ok=True)
    partial = private / 'macos-runtime.part'
    if partial.exists():
        raise ValueError('Use a fresh probe directory to preserve prior evidence')
    curl = str(Path(os.environ['SystemRoot']) / 'System32/curl.exe')
    env = {key: value for key, value in os.environ.items() if 'proxy' not in key.lower()}
    args = [curl, '--fail', '--show-error', '--progress-bar', '--proto', '=https', '--header', 'Accept-Encoding: identity', '--user-agent', 'Realyu-Setup/1.0', url, '-o', str(partial)]
    interrupted = subprocess.run(args + ['--limit-rate', '256K', '--max-time', '8'], env=env, capture_output=True, timeout=20)
    size = partial.stat().st_size if partial.exists() else 0
    assert interrupted.returncode == 28 and 0 < size < asset['bytes'], (interrupted.returncode, size)
    prefix = partial.read_bytes()
    assert prefix == (PUBLIC / 'runtime' / asset['file']).read_bytes()[:size]
    report['interrupted_saved_bytes'] = size
    print(f'Interrupted transfer retained {size} bytes', flush=True)
    headers = private / 'resume.headers'
    resumed = subprocess.run(args + ['--continue-at', '-', '--max-time', '240', '--dump-header', str(headers)], env=env, capture_output=True, timeout=250)
    assert resumed.returncode == 0, resumed.stderr[-500:]
    content_range = f'content-range: bytes {size}-{asset["bytes"]-1}/{asset["bytes"]}'
    assert content_range in headers.read_text().lower()
    assert hashlib.sha256(partial.read_bytes()).hexdigest() == asset['sha256']
    assert b'100.0%' in resumed.stderr
    report['resumed_from_saved_offset'] = True
    report['complete_archive_sha256_matches'] = True
    report['progress_reached_100_percent'] = True
    report['all_passed'] = True
    (ROOT / 'lab/results/v386-public-resume.json').write_text(json.dumps(report, indent=2) + '\n')
    print('Real interrupted transfer and resume passed', flush=True)


if __name__ == '__main__':
    main()
