"""Local experiment bootstrap and lifecycle. Credentials remain in ignored .lab/."""
import argparse
import http.cookiejar
import json
import os
import pathlib
import re
import secrets
import subprocess
import sys
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
PRIVATE = pathlib.Path(os.environ.get('REALYU_PRIVATE_DIR', str(ROOT / '.lab')))
SETTINGS = PRIVATE / 'credentials.json'
BACKEND_PORT = int(os.environ.get('REALYU_BACKEND_PORT', '18300'))
BRIDGE_PORT = int(os.environ.get('REALYU_BRIDGE_PORT', '18301'))
BASE = 'http://127.0.0.1:' + str(BACKEND_PORT)

LEGACY_IMAGE_BRIDGE_ENV = 'REALYU_ENABLE_LEGACY_IMAGE_BRIDGE'


def legacy_image_bridge_enabled():
    """Return whether the isolated legacy image bridge was explicitly enabled.

    Native New API task-plugin image handling is the default. The old local
    bridge remains available for rollback experiments only when the operator
    opts in with REALYU_ENABLE_LEGACY_IMAGE_BRIDGE=1.
    """
    return os.environ.get(LEGACY_IMAGE_BRIDGE_ENV, '').strip() == '1'


def render_tunnel_config(config_text, service_port):
    """Point the first named-tunnel ingress at the selected local service."""
    pattern = r'(service:\s*http://127\.0\.0\.1:)\d+'
    rendered, count = re.subn(pattern, rf'\g<1>{int(service_port)}', config_text, count=1)
    if count != 1:
        raise ValueError('cloudflared config has no localhost ingress service')
    return rendered


def tunnel_config_path(legacy_bridge=False):
    """Return the native config or a private legacy-port copy."""
    source = ROOT / 'lab' / 'cloudflared.yml'
    if not legacy_bridge:
        return source
    PRIVATE.mkdir(exist_ok=True)
    target = PRIVATE / 'cloudflared-legacy-image-bridge.yml'
    target.write_text(render_tunnel_config(source.read_text(encoding='utf-8'), BRIDGE_PORT), encoding='utf-8')
    return target

def read_settings():
    return json.loads(SETTINGS.read_text(encoding='utf-8'))

def save_settings(value):
    SETTINGS.write_text(json.dumps(value, indent=2), encoding='utf-8')

class Client:
    def __init__(self, uid=1, token=''):
        self.uid, self.token = uid, token
        self.http = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(self, path, data=None, method=None):
        headers = {'Content-Type': 'application/json', 'New-Api-User': str(self.uid)}
        if self.token:
            headers['Authorization'] = 'Bearer ' + self.token
        request = urllib.request.Request(BASE + path, headers=headers, method=method,
            data=None if data is None else json.dumps(data).encode())
        with self.http.open(request, timeout=30) as response:
            result = json.load(response)
        if result.get('success') is False:
            raise RuntimeError(path + ': ' + result.get('message', 'request failed'))
        return result.get('data')

    def login(self, username, password):
        data = self.call('/api/user/login', {'username': username, 'password': password})
        self.uid = data.get('id', data.get('user', {}).get('id', self.uid))
        self.token = data.get('access_token', '')
        if not self.token:
            raise RuntimeError('Login did not return a dashboard access token')
        return self.token

def current_credential():
    source = json.loads((pathlib.Path.home() / '.codex/auth.json').read_text(encoding='utf-8'))['tokens']
    # The desktop remains the sole refresh-token owner; never copy its refresh token.
    return {k: source[k] for k in ('access_token', 'account_id')}

def initialize():
    cfg = read_settings()
    admin = Client()
    if not admin.call('/api/setup')['status']:
        admin.call('/api/setup', {'username': cfg['admin_username'], 'password': cfg['admin_password'],
            'confirmPassword': cfg['admin_password'], 'SelfUseModeEnabled': False, 'DemoSiteEnabled': False})
    cfg['admin_access_token'] = admin.login(cfg['admin_username'], cfg['admin_password'])
    save_settings(cfg)
    if not cfg.get('channel_id'):
        credential = current_credential()
        admin.call('/api/channel/', {'mode': 'single', 'channel': {'type': 57, 'name': 'current-codex-account-lab',
            'key': json.dumps(credential), 'base_url': 'https://chatgpt.com', 'models': 'gpt-5.6-luna,gpt-image-2',
            'group': 'default', 'status': 1, 'priority': 0, 'weight': 1}})
        channels = admin.call('/api/channel/?p=0&page_size=20')
        items = channels.get('items', []) if isinstance(channels, dict) else channels
        cfg['channel_id'] = next(x['id'] for x in items if x['name'] == 'current-codex-account-lab')
        cfg['source_account_id'] = credential['account_id']
        save_settings(cfg)
    # Explicit experimental rates; not OpenAI subscription cost or a customer tariff.
    options = {'SystemName': 'RealYu API Lab', 'ServerAddress': 'https://api.realyu.fun', 'theme.frontend': 'default',
        'Footer': 'RealYu API Lab · 实验余额与计价，仅用于链路验证。 Based on New API (AGPL-3.0).',
        'performance_setting.monitor_memory_threshold': '0',
        'ModelRatio': json.dumps({'gpt-5.6-luna': 1, 'gpt-image-2': 1})}
    for key, value in options.items():
        admin.call('/api/option/', {'key': key, 'value': value}, 'PUT')
    if not cfg.get('tenant_id'):
        admin.call('/api/user/', {'username': cfg['tenant_username'], 'password': cfg['tenant_password'],
            'display_name': 'OpenClaw Lab', 'role': 1})
        users = admin.call('/api/user/?p=0&page_size=20')
        cfg['tenant_id'] = next(x['id'] for x in users['items'] if x['username'] == cfg['tenant_username'])
        save_settings(cfg)
        admin.call('/api/user/manage', {'id': cfg['tenant_id'], 'action': 'add_quota', 'mode': 'add', 'value': 50000000})
    tenant = Client(cfg['tenant_id'])
    cfg['tenant_access_token'] = tenant.login(cfg['tenant_username'], cfg['tenant_password'])
    if not cfg.get('api_key'):
        tenant.call('/api/token/', {'name': 'openclaw-lab', 'remain_quota': 50000000, 'unlimited_quota': False,
            'expired_time': -1, 'group': 'default', 'model_limits_enabled': False})
        tokens = tenant.call('/api/token/')
        tokenid = next(x['id'] for x in tokens['items'] if x['name'] == 'openclaw-lab')
        key = tenant.call('/api/token/' + str(tokenid) + '/key', {})
        cfg['api_key'] = key if isinstance(key, str) else key['key']
        if not cfg['api_key'].startswith('sk-'):
            cfg['api_key'] = 'sk-' + cfg['api_key']
        cfg['token_id'] = tokenid
    save_settings(cfg)
    print(json.dumps({'initialized': True, 'channel_id': cfg['channel_id'], 'tenant_id': cfg['tenant_id'], 'credentials_file': str(SETTINGS)}))

def sync_auth():
    cfg = read_settings()
    source = current_credential()
    if source['account_id'] != cfg['source_account_id']:
        print('Desktop account changed; retained the originally selected pool account.', flush=True)
        return
    # Use the native login session; creating a PAT requires interactive proof.
    client = Client()
    client.login(cfg['admin_username'], cfg['admin_password'])
    client.call('/api/channel/', {'id': cfg['channel_id'], 'key': json.dumps(source)}, 'PUT')

def spawn(name, args, env):
    pidfile = PRIVATE / (name + '.pid')
    if pidfile.exists():
        pid = int(pidfile.read_text())
        # Verify process identity before treating a recycled PID as our service.
        import ctypes
        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
        if handle:
            buf = ctypes.create_unicode_buffer(32768)
            size = ctypes.c_ulong(len(buf))
            exists = ctypes.windll.kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size))
            ctypes.windll.kernel32.CloseHandle(handle)
            if exists and pathlib.Path(buf.value).resolve() == pathlib.Path(args[0]).resolve():
                command = subprocess.check_output(['powershell.exe', '-NoProfile', '-Command',
                    f"Get-CimInstance Win32_Process -Filter 'ProcessId = {pid}' | Select-Object -ExpandProperty CommandLine"],
                    creationflags=subprocess.CREATE_NO_WINDOW).decode(errors='replace').lower()
                owned_paths = [value.lower() for value in args[1:] if str(ROOT).lower() in value.lower()]
                if owned_paths and all(value in command for value in owned_paths):
                    return pid
    log = open(PRIVATE / (name + '.log'), 'ab', buffering=0)
    proc = subprocess.Popen(args, cwd=ROOT, env=env, stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW)
    pidfile.write_text(str(proc.pid))
    return proc.pid

def start(tunnel=False):
    PRIVATE.mkdir(exist_ok=True)
    if not SETTINGS.exists():
        save_settings({'admin_username': 'labadmin', 'admin_password': secrets.token_urlsafe(28) + 'aA1!',
            'tenant_username': 'openclawlab', 'tenant_password': secrets.token_urlsafe(12) + 'aA1!',
            'session_secret': secrets.token_hex(32)})
    cfg = read_settings()
    env = os.environ.copy()
    # Match upstream #7030 for this custom path as well as the Go default DSN.
    sqlite_dsn = str(PRIVATE / 'new-api.db') + '?_pragma=busy_timeout(30000)&_pragma=journal_mode(WAL)&_txlock=immediate'
    env.update(PORT=str(BACKEND_PORT), NEWAPI_PORT=str(BACKEND_PORT), BRIDGE_PORT=str(BRIDGE_PORT),
        BIND_ADDRESS='127.0.0.1', SQLITE_PATH=sqlite_dsn,
        SESSION_SECRET=cfg['session_secret'], GIN_MODE='release', HTTPS_PROXY='http://127.0.0.1:7890',
        HTTP_PROXY='http://127.0.0.1:7890', NO_PROXY='127.0.0.1,localhost')
    if tunnel:
        env.update(SESSION_COOKIE_SECURE='true', SESSION_COOKIE_TRUSTED_URL='https://api.realyu.fun')
    # Single-process team pilot: reserve every request and limit one employee
    # across all of their keys. Wallet balance remains the shared employee cap.
    env.update(RELAY_USER_CONCURRENCY=str(cfg.get('user_concurrency', 2)),
        RELAY_CONCURRENCY_EXEMPT_IDS=','.join(str(x) for x in cfg.get('concurrency_exempt_ids', [cfg.get('tenant_id', 0)])))
    pids = {'newapi': spawn('newapi', [str(PRIVATE / cfg.get('binary_name', 'new-api.exe')), '--log-dir', str(PRIVATE / 'logs')], env)}
    for _ in range(100):
        try:
            Client().call('/api/setup')
            break
        except Exception:
            time.sleep(.3)
    else:
        raise RuntimeError('New API did not start; inspect .lab/newapi.log')
    legacy_bridge = legacy_image_bridge_enabled()
    if legacy_bridge:
        pids['legacy-image-bridge'] = spawn(
            'legacy-image-bridge', [sys.executable, str(ROOT / 'lab/image_bridge.py')], env
        )
    if cfg.get('channel_id') and os.environ.get('REALYU_DISABLE_AUTH_SYNC') != '1':
        pids['auth-sync'] = spawn('auth-sync', [sys.executable, str(ROOT / 'lab/manage.py'), 'watch-auth'], env)
    if tunnel:
        tunnel_config = tunnel_config_path(legacy_bridge)
        pids['tunnel'] = spawn('tunnel', [r'C:\srv\tools\bin\cloudflared.exe', 'tunnel', '--config',
            str(tunnel_config), 'run'], env)
    print(json.dumps({'running': pids, 'legacy_image_bridge': legacy_bridge}))

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['start', 'start-public', 'init', 'sync-auth', 'watch-auth', 'ledger'])
    args = parser.parse_args()
    if args.action in ('start', 'start-public'):
        start(args.action == 'start-public')
    elif args.action == 'init':
        initialize()
    elif args.action == 'sync-auth':
        sync_auth()
    elif args.action == 'watch-auth':
        previous = None
        while True:
            try:
                current = current_credential()
                if current != previous:
                    sync_auth()
                    previous = current
            except Exception as error:
                print('Credential sync failed: ' + type(error).__name__, flush=True)
            time.sleep(60)
    elif args.action == 'ledger':
        cfg = read_settings()
        data = Client(token=cfg['admin_access_token']).call('/api/log/?p=0&page_size=100')
        rows = [{k: x.get(k) for k in ('id', 'created_at', 'type', 'user_id', 'username', 'token_name', 'channel',
            'model_name', 'prompt_tokens', 'completion_tokens', 'quota', 'other')} for x in data['items']]
        target = ROOT / 'lab/results/ledger.json'
        target.parent.mkdir(exist_ok=True)
        target.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({'records': len(rows), 'file': str(target)}))

if __name__ == '__main__':
    main()
