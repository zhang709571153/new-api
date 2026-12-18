"""Mirror pinned standalone runtimes and pin every Unix bootstrap download.

Run before the web build. No system installation or latest-version lookup.
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import posixpath
import tarfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / 'web/public/downloads/realyu'


def prepare_asset(asset):
    destination = PUBLIC / 'runtime' / asset['file']
    destination.parent.mkdir(parents=True, exist_ok=True)
    if not destination.exists() or hashlib.sha256(destination.read_bytes()).hexdigest() != asset['sha256']:
        request = urllib.request.Request(asset['url'], headers={'User-Agent': 'Realyu-Release/1.0'})
        with urllib.request.urlopen(request, timeout=120) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != asset['sha256']:
            raise ValueError('Upstream asset checksum mismatch: ' + asset['file'])
        if asset.get('bytes') and len(data) != asset['bytes']:
            raise ValueError('Upstream asset size mismatch')
        destination.write_bytes(data)
    if asset['file'].endswith('.tar.gz'):
        with tarfile.open(destination) as archive:
            entries = archive.getmembers()
            # Only a pinned, inspected archive may be extracted by the client.
            for entry in entries:
                path = Path(entry.name)
                if not entry.name.startswith('python/') or '..' in path.parts or path.is_absolute():
                    raise ValueError('Unexpected archive path: ' + entry.name)
                if entry.isdev() or entry.isfifo() or entry.islnk():
                    raise ValueError('Unexpected archive entry: ' + entry.name)
                if entry.issym():
                    target = posixpath.normpath(posixpath.join(posixpath.dirname(entry.name), entry.linkname))
                    if not target.startswith('python/') or entry.linkname.startswith('/'):
                        raise ValueError('Unexpected archive link: ' + entry.name)
            if not any(e.name == 'python/bin/python3.13' and e.isfile() for e in entries):
                raise ValueError('Runtime executable missing')
            if not any('LICENSE' in e.name for e in entries):
                raise ValueError('Runtime licenses missing')
    print('Verified: ' + asset['file'], flush=True)


def main():
    lock = json.loads((ROOT / 'lab/unix-runtime-lock.json').read_text())
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(prepare_asset, [*lock['runtimes'].values(), lock['certificate']]))
    lines = [f"realyu_version='{lock['version']}'", 'case "$realyu_target" in']
    for target, asset in lock['runtimes'].items():
        lines.append(f"  {target}) realyu_archive='{asset['file']}'; realyu_digest='{asset['sha256']}' ;;")
    lines.extend(['esac', f"realyu_cert='{lock['certificate']['file']}'", f"realyu_cert_digest='{lock['certificate']['sha256']}'"])
    for filename, variable in [('setup.py', 'setup'), ('realyu_images.py', 'images'), ('models.json', 'models')]:
        digest = hashlib.sha256((PUBLIC / filename).read_bytes()).hexdigest()
        lines.append(f"realyu_{variable}_digest='{digest}'")
    script = PUBLIC / 'setup.sh'
    source = script.read_text(encoding='utf-8')
    start, rest = source.split('# BEGIN PINNED ASSETS\n', 1)
    _, end = rest.split('# END PINNED ASSETS\n', 1)
    script.write_text(start + '# BEGIN PINNED ASSETS\n' + '\n'.join(lines) + '\n# END PINNED ASSETS\n' + end, encoding='utf-8', newline='\n')


if __name__ == '__main__':
    main()
