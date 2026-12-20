"""Connect an existing Codex installation to Realyu, without third-party packages."""
import copy
import getpass
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import urllib.error
import urllib.request
import uuid

BASE = 'https://api.realyu.fun/v1'
ROOT_VALUES = {
    'model_provider': 'realyu', 'model': 'gpt-6-luna',
    'model_reasoning_effort': 'high', 'service_tier': 'default',
    'cli_auth_credentials_store': 'file',
}
OWNED_ROOT = {*ROOT_VALUES, 'profile', 'model_catalog_json'}
OWNED_TABLES = ('model_providers.realyu', 'mcp_servers.realyu_images')


def unrelated(config):
    result = copy.deepcopy(config)
    for key in OWNED_ROOT:
        result.pop(key, None)
    for table in OWNED_TABLES:
        parent, child = table.split('.')
        if parent in result:
            result[parent].pop(child, None)
            if not result[parent]:
                result.pop(parent)
    return result


def merge_config(source, home, python, standalone=False):
    """Keep comments/unrelated settings; reject unusual TOML rather than damaging it."""
    before = tomllib.loads(source)
    if before.get('forced_login_method') == 'chatgpt':
        raise ValueError('当前配置要求使用 ChatGPT 登录。请先移除本机的这一限制，再重新配置。')
    kept, section = [], ''
    for line in source.splitlines(keepends=True):
        header = re.match(r'^\s*\[([^\[\]]+)\]\s*(?:#.*)?$', line)
        if header:
            section = header.group(1).strip()
        elif line.lstrip().startswith('[['):
            section = '__array__'
        if any(section == name or section.startswith(name + '.') for name in OWNED_TABLES):
            continue
        if not section and re.match(r'^\s*(?:' + '|'.join(OWNED_ROOT) + r')\s*=', line):
            continue
        kept.append(line)
    values = {**ROOT_VALUES, 'model_catalog_json': str(home / 'realyu-models.json')}
    prefix = ''.join(f'{key} = {json.dumps(value)}\n' for key, value in values.items())
    generated = prefix + '\n' + ''.join(kept).strip() + '\n\n'
    image_command = home / 'realyu-client.exe' if standalone else python
    image_args = ['images'] if standalone else ['-I', '-B', '-X', 'utf8', str(home / 'realyu_images.py')]
    # Persist the private runtime's CA store for image requests after the shell exits.
    # Never turn off certificate verification to accommodate a portable runtime.
    ca_bundle = os.environ.get('REALYU_CA_BUNDLE') if not standalone else None
    certificate_env = ''
    if ca_bundle:
        if not Path(ca_bundle).is_absolute() or not Path(ca_bundle).is_file():
            raise ValueError('安全连接组件不可用，请重新运行配置命令。')
        certificate_env = 'SSL_CERT_FILE = ' + json.dumps(ca_bundle) + '\n'
    generated += f'''[model_providers.realyu]
name = "Realyu API"
base_url = "{BASE}"
wire_api = "responses"
requires_openai_auth = true

[mcp_servers.realyu_images]
command = {json.dumps(str(image_command))}
args = {json.dumps(image_args)}
tool_timeout_sec = 360
enabled_tools = ["generate_image", "edit_image"]

[mcp_servers.realyu_images.env]
REALYU_CODEX_HOME = {json.dumps(str(home))}
{certificate_env}

[mcp_servers.realyu_images.tools.generate_image]
approval_mode = "prompt"

[mcp_servers.realyu_images.tools.edit_image]
approval_mode = "prompt"
'''
    after = tomllib.loads(generated)
    if unrelated(before) != unrelated(after):
        raise ValueError('原配置的格式暂不支持自动合并，未修改任何文件。')
    return generated


def find_codex():
    installed = shutil.which('codex')
    candidates = [Path(installed)] if installed else []
    if os.name == 'nt':
        local = Path(os.environ.get('LOCALAPPDATA', ''))
        candidates.extend((local / 'OpenAI/Codex/bin').glob('*/codex.exe'))
    elif sys.platform == 'darwin':
        candidates.extend([Path('/Applications/Codex.app/Contents/Resources/codex'),
            Path('/Applications/ChatGPT.app/Contents/Resources/codex')])
    versions = []
    for path in candidates:
        if not path.is_file():
            continue
        try:
            check = subprocess.run([str(path), '--version'], capture_output=True, text=True, timeout=10)
            match = re.search(r'codex-cli\s+(\d+)\.(\d+)\.(\d+)', check.stdout)
            if check.returncode == 0 and match:
                versions.append((tuple(int(part) for part in match.groups()), str(path)))
        except (OSError, subprocess.SubprocessError):
            continue
    if not versions or max(versions)[0] < (0, 155, 0):
        raise ValueError('未找到可用的 Codex。请先安装或更新 Codex，再运行此命令：https://learn.chatgpt.com/docs/cli')
    return max(versions)[1]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError('服务地址发生跳转，已停止验证。密钥未发送到其他地址。')


def validate_key(key):
    if not re.fullmatch(r'sk-[A-Za-z0-9_-]{16,256}', key):
        raise ValueError('密钥不完整，请从工作台重新复制一键配置命令。')
    request = urllib.request.Request(BASE + '/models', headers={
        'Authorization': 'Bearer ' + key, 'User-Agent': 'Realyu-Setup/1.0'})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        with opener.open(request, timeout=30) as response:
            data = json.loads(response.read(1024 * 1024))
    except urllib.error.HTTPError as error:
        raise ValueError(f'密钥验证未通过（HTTP {error.code}），请在 api.realyu.fun 检查密钥和可用额度。') from None
    if not isinstance(data.get('data'), list):
        raise ValueError('服务返回异常，请稍后重试。未修改任何文件。')


def atomic_write(path, data):
    descriptor, temporary = tempfile.mkstemp(prefix='.realyu-', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'wb') as output:
            output.write(data)
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def install(home, python, codex, key, helper, catalog, standalone=False):
    home = home.expanduser().resolve()
    home.mkdir(parents=True, exist_ok=True)
    paths = [home / 'config.toml', home / 'auth.json',
        home / ('realyu-client.exe' if standalone else 'realyu_images.py'), home / 'realyu-models.json']
    if any(path.is_symlink() for path in paths):
        raise ValueError('配置目录中存在符号链接，已停止配置，原文件未变。')
    old = {path.name: path.read_bytes() if path.exists() else None for path in paths}
    source = (old['config.toml'] or b'').decode('utf-8-sig')
    config = merge_config(source, home, python, standalone=standalone)
    backup = home / 'realyu-backups' / uuid.uuid4().hex
    backup.mkdir(parents=True, mode=0o700)
    for name, data in old.items():
        if data is not None:
            atomic_write(backup / name, data)
    print('[2/3] 原配置已备份。' if any(data is not None for data in old.values())
          else '[2/3] 首次配置，无需备份。', flush=True)
    env = os.environ.copy()
    env['CODEX_HOME'] = str(home)
    # Configuration and credentials are changed together; any failed login rolls back.
    try:
        print('[3/3] 正在配置连接与图片功能…', flush=True)
        atomic_write(paths[0], config.encode('utf-8'))
        atomic_write(paths[2], helper)
        atomic_write(paths[3], catalog)
        run = subprocess.run([codex, 'login', '--with-api-key'], input=key + '\n',
            env=env, text=True, encoding='utf-8', capture_output=True, timeout=45)
        if run.returncode:
            raise ValueError('Codex 登录未完成，已恢复原配置。请完全退出 Codex 后重试。')
        auth = json.loads(paths[1].read_text(encoding='utf-8-sig'))
        if auth.get('OPENAI_API_KEY') != key or auth.get('tokens'):
            raise ValueError('Codex 未正确保存密钥登录，已恢复原配置。请完全退出 Codex 后重试。')
        os.chmod(paths[1], 0o600)
    except BaseException:
        for path in paths:
            if old[path.name] is None:
                path.unlink(missing_ok=True)
            else:
                atomic_write(path, old[path.name])
        raise
    return backup


def read_key():
    if sys.stdin.isatty():
        return getpass.getpass('请输入 API 密钥（输入内容不显示）：').strip()
    # Windows PowerShell may prepend a UTF-8 BOM even for an ASCII key.
    # Decode bytes explicitly instead of using the machine's legacy code page.
    stream = getattr(sys.stdin, 'buffer', sys.stdin)
    value = stream.readline()
    if isinstance(value, bytes):
        value = value.decode('utf-8-sig')
    return value.lstrip('\ufeff').strip()


def main(standalone=False):
    if os.name == 'nt':
        for stream in (sys.stdout, sys.stderr):
            if hasattr(stream, 'reconfigure'):
                stream.reconfigure(encoding='utf-8', errors='replace')
    print('Realyu 一键配置', flush=True)
    print('请先完全退出 Codex，原配置和登录信息会自动备份。', flush=True)
    codex = find_codex()
    home = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex')
    helper_path = Path(sys.executable) if standalone else Path(__file__).with_name('realyu_images.py')
    helper = helper_path.read_bytes()
    catalog = Path(__file__).with_name('models.json').read_bytes()
    models = json.loads(catalog)['models']
    if {model['slug'] for model in models} != {'gpt-5.6-terra', 'gpt-5.6-sol', 'gpt-6-sol', 'gpt-6-luna', 'gpt-6-astra', 'gpt-5.6-luna', 'gpt-5.5'}:
        raise ValueError('模型列表校验失败，请稍后重试。未修改任何文件。')
    print(f'配置目录：{home}', flush=True)
    # getpass uses the Windows console even when stdin is a pipe. Read piped
    # credentials directly so headless setup works without echoing the key.
    key = read_key()
    print('[1/3] 正在验证 API 密钥…', flush=True)
    validate_key(key)
    backup = install(home, Path(sys.executable), codex, key, helper, catalog, standalone=standalone)
    if backup.is_dir() and any(backup.iterdir()):
        print(f'备份位置：{backup}', flush=True)
    print('设置完成，请重新打开 Codex。', flush=True)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError, json.JSONDecodeError) as error:
        # HTTP response bodies and subprocess output may contain secrets; never print them.
        print('配置未完成：' + (str(error) if isinstance(error, ValueError) else type(error).__name__), file=sys.stderr)
        raise SystemExit(1)
