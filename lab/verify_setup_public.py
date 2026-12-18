"""Read-only verification of published branding and pinned client downloads."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / 'web/public'
BASE = 'https://api.realyu.fun'


def read(path):
    request = urllib.request.Request(BASE + path, headers={'User-Agent': 'Realyu-Setup/1.0'})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=90) as response:
        return response.read()


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.icons = []
        self.assets = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'link' and 'icon' in attrs.get('rel', '').split():
            self.icons.append(attrs.get('href'))
        for key in ('href', 'src'):
            if attrs.get(key, '').startswith('/static/'):
                self.assets.append(attrs[key])


def check_asset(path):
    local = (PUBLIC / path).read_bytes()
    remote = read('/' + path)
    matches = hashlib.sha256(remote).digest() == hashlib.sha256(local).digest()
    if not matches:
        raise ValueError('Published asset mismatch: ' + path)
    print('Published asset verified: ' + path, flush=True)
    return path, {'bytes': len(remote), 'sha256': hashlib.sha256(remote).hexdigest()}


def main():
    status = json.loads(read('/api/status'))['data']
    assert status['version'] == 'realyu-provider-v3.8.5-20260925'
    html = read('/').decode()
    assert '<title>Realyu API</title>' in html
    remote, local = Page(), Page()
    remote.feed(html)
    local.feed((ROOT / 'web/dist/index.html').read_text())
    assert remote.icons == ['data:,']
    assert remote.assets == local.assets
    manifest = json.loads(read('/manifest.webmanifest'))
    assert manifest['name'] == 'Realyu API'
    lock = json.loads((ROOT / 'lab/unix-runtime-lock.json').read_text())
    names = ['setup.sh', 'setup.py', 'setup.ps1', 'realyu_images.py', 'models.json', 'windows-client.json', 'realyu-client.exe']
    names += ['runtime/' + a['file'] for a in [*lock['runtimes'].values(), lock['certificate']]]
    paths = ['downloads/realyu/' + name for name in names]
    with ThreadPoolExecutor(max_workers=4) as pool:
        assets = dict(pool.map(check_asset, paths))
    report = {'version': status['version'], 'branding_title_restored': True, 'favicon_blank': True,
              'frontend_bundle_matches': True, 'assets': assets, 'all_passed': True,
              'native_macos_executed': False}
    (ROOT / 'lab/results/v385-public-assets.json').write_text(json.dumps(report, indent=2) + '\n')
    print('Public release checks passed', flush=True)


if __name__ == '__main__':
    main()
