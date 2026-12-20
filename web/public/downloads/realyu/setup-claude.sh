#!/bin/bash
# The scoped key arrives on stdin and never travels in a download URL.
set -eu
umask 077

scope=${1:-personal}
gateway=${2:-https://api.realyu.fun}
gateway=${gateway%/}

case "$scope" in personal|team) ;; *) echo 'Invalid setup scope.' >&2; exit 2 ;; esac
case "$gateway" in
  https://*[!A-Za-z0-9.:-]*) echo 'Invalid gateway URL.' >&2; exit 2 ;;
  https://*|http://localhost*|http://127.0.0.1*) ;;
  *) echo 'Invalid gateway URL.' >&2; exit 2 ;;
esac

IFS= read -r key || { echo 'Missing API key on stdin.' >&2; exit 1; }
valid_key() {
  local LC_ALL=C suffix=${1#sk-}
  [[ "$1" == sk-* && "$suffix" != *[!A-Za-z0-9_-]* && ${#suffix} -ge 16 && ${#suffix} -le 256 ]]
}
valid_key "$key" || { echo 'Invalid API key format.' >&2; exit 1; }

printf '%s\n' 'Claude 连接设置（v1.1.0）' '[1/3] 获取连接配置…'
cli_dir=${CLAUDE_CONFIG_DIR:-"$HOME/.claude"}
work_dir=$(mktemp -d "${TMPDIR:-/tmp}/realyu-claude.XXXXXXXX")
preset_file="$work_dir/preset.json"
script_file="$work_dir/configure"
lock_dir="$cli_dir/.realyu-setup-in-progress"
locked=''
cleanup() {
  rm -f "$script_file" "$preset_file"
  rmdir "$work_dir" 2>/dev/null || :
  if [ -n "$locked" ]; then rmdir "$lock_dir" 2>/dev/null || :; fi
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

curl -fsSL "$gateway/downloads/realyu/claude-settings.json" -o "$preset_file"
printf '%s\n' '[2/3] 检查 Claude 本地配置…'
mkdir -p "$cli_dir"
if ! mkdir "$lock_dir" 2>/dev/null; then
  echo 'Another setup process holds the Claude configuration lock.' >&2
  exit 1
fi
locked=1

if [ "$(uname -s)" = "Darwin" ] && [ -x /usr/bin/osascript ]; then
  library="$HOME/Library/Application Support/Claude-3p/configLibrary"
  mkdir -p "$library"
  cat > "$script_file" <<'JXA'
ObjC.import('Foundation')
function run([presetPath, library, cliPath, scope, gateway]) {
  const manager = $.NSFileManager.defaultManager
  const exists = path => manager.fileExistsAtPath(path)
  function read(path, fallback) {
    if (!exists(path)) return fallback
    const raw = $.NSString.stringWithContentsOfFileEncodingError(path, 4, null).js
    try {
      const value = JSON.parse(raw)
      if (!value || typeof value !== 'object' || Array.isArray(value)) throw Error()
      return value
    } catch (_) { throw Error('Cannot read settings at ' + path + '. No configuration was applied.') }
  }
  const key = $.NSString.alloc.initWithDataEncoding($.NSFileHandle.fileHandleWithStandardInput.readDataToEndOfFile, 4).js.replace(/\r?\n$/, '')
  const preset = read(presetPath)
  if (!/^sk-[A-Za-z0-9_-]{16,256}$/.test(key) || !preset || !preset.profile || !preset.scopes || !preset.scopes[scope]) {
    throw Error('Invalid API key or preset')
  }
  const entry = preset.scopes[scope], metaPath = library + '/_meta.json'
  const meta = read(metaPath, { entries: [] }), cli = read(cliPath, {})
  if (!Array.isArray(meta.entries) || meta.hybridPointer) throw Error('Claude App profile is managed or unreadable')
  if (cli.env === undefined) cli.env = {}
  if (!cli.env || typeof cli.env !== 'object' || Array.isArray(cli.env)) throw Error('Claude Code settings.env must be an object')
  if (!meta.entries.some(x => x.id === entry.id)) meta.entries.push(entry)
  meta.appliedId = entry.id
  preset.profile.inferenceGatewayBaseUrl = gateway
  preset.profile.inferenceGatewayApiKey = key
  const environment = $.NSProcessInfo.processInfo.environment
  for (const name of preset.clearProviderEnv) {
    const inherited = environment.objectForKey(name)
    if (Object.prototype.hasOwnProperty.call(cli.env, name) || (inherited && inherited.js)) cli.env[name] = ''
  }
  Object.assign(cli.env, preset.claudeCode.env, { ANTHROPIC_BASE_URL: gateway, ANTHROPIC_AUTH_TOKEN: key })
  cli.model = preset.claudeCode.model
  if (!Object.prototype.hasOwnProperty.call(cli, 'autoCompactWindow')) cli.autoCompactWindow = 244000
  const changes = [[library + '/' + entry.id + '.json', preset.profile], [cliPath, cli], [metaPath, meta]]
  const previous = changes.map(([path]) => {
    if (!exists(path)) return null
    if (manager.attributesOfItemAtPathError(path, null).objectForKey($.NSFileType).js !== 'NSFileTypeRegular') {
      throw Error('Expected a regular settings file at ' + path)
    }
    return $.NSData.dataWithContentsOfFile(path)
  })
  let written = 0
  $.NSFileHandle.fileHandleWithStandardOutput.writeData($('[3/3] 保存 Claude App 和 Claude Code 配置…\n').dataUsingEncoding($.NSUTF8StringEncoding))
  try {
    for (const [path, value] of changes) {
      if (!$(JSON.stringify(value, null, 2) + '\n').writeToFileAtomicallyEncodingError(path, true, 4, null)) {
        throw Error('Cannot save settings at ' + path)
      }
      written++
    }
  } catch (error) {
    while (written > 0) {
      const i = --written, path = changes[i][0]
      const restored = previous[i] ? previous[i].writeToFileAtomically(path, true) : manager.removeItemAtPathError(path, null)
      if (!restored) throw Error('Cannot restore previous settings at ' + path)
    }
    throw error
  }
}
JXA
  printf '%s\n' "$key" | /usr/bin/osascript -l JavaScript "$script_file" "$preset_file" "$library" "$cli_dir/settings.json" "$scope" "$gateway"
elif command -v node >/dev/null 2>&1; then
  cat > "$script_file" <<'NODE'
const fs = require('node:fs');
const path = require('node:path');
const [presetPath, cliPath, gateway] = process.argv.slice(2);
const key = fs.readFileSync(0, 'utf8').replace(/\r?\n$/, '');
if (!/^sk-[A-Za-z0-9_-]{16,256}$/.test(key)) throw new Error('Invalid API key');
const preset = JSON.parse(fs.readFileSync(presetPath, 'utf8'));
let cli = {};
if (fs.existsSync(cliPath)) {
  if (fs.lstatSync(cliPath).isSymbolicLink()) throw new Error('Refusing symlinked settings.json');
  cli = JSON.parse(fs.readFileSync(cliPath, 'utf8'));
  if (!cli || typeof cli !== 'object' || Array.isArray(cli)) throw new Error('settings.json must be an object');
}
if (cli.env === undefined) cli.env = {};
if (!cli.env || typeof cli.env !== 'object' || Array.isArray(cli.env)) throw new Error('settings.env must be an object');
for (const name of preset.clearProviderEnv || []) {
  if (Object.prototype.hasOwnProperty.call(cli.env, name) || process.env[name]) cli.env[name] = '';
}
Object.assign(cli.env, preset.claudeCode.env, { ANTHROPIC_BASE_URL: gateway, ANTHROPIC_AUTH_TOKEN: key });
cli.model = preset.claudeCode.model;
if (!Object.prototype.hasOwnProperty.call(cli, 'autoCompactWindow')) cli.autoCompactWindow = 244000;
console.log('[3/3] 保存 Claude Code 配置…');
const tmp = path.join(path.dirname(cliPath), `.realyu-${process.pid}.tmp`);
fs.writeFileSync(tmp, JSON.stringify(cli, null, 2) + '\n', { mode: 0o600 });
fs.renameSync(tmp, cliPath);
NODE
  printf '%s\n' "$key" | node "$script_file" "$preset_file" "$cli_dir/settings.json" "$gateway"
elif command -v python3 >/dev/null 2>&1; then
  cat > "$script_file" <<'PY'
import json, os, sys, tempfile
preset_path, cli_path, gateway = sys.argv[1:4]
key = sys.stdin.readline().rstrip('\r\n')
preset = json.loads(open(preset_path, 'r', encoding='utf-8').read())
cli = {}
if os.path.lexists(cli_path):
    if os.path.islink(cli_path):
        raise SystemExit('Refusing symlinked settings.json')
    cli = json.loads(open(cli_path, 'r', encoding='utf-8').read())
    if not isinstance(cli, dict):
        raise SystemExit('settings.json must be an object')
env = cli.setdefault('env', {})
if not isinstance(env, dict):
    raise SystemExit('settings.env must be an object')
for name in preset.get('clearProviderEnv', []):
    if name in env or os.environ.get(name):
        env[name] = ''
env.update(preset['claudeCode']['env'])
env['ANTHROPIC_BASE_URL'] = gateway
env['ANTHROPIC_AUTH_TOKEN'] = key
cli['model'] = preset['claudeCode']['model']
cli.setdefault('autoCompactWindow', 244000)
print('[3/3] 保存 Claude Code 配置…')
fd, tmp = tempfile.mkstemp(prefix='.realyu-', dir=os.path.dirname(cli_path))
with os.fdopen(fd, 'w', encoding='utf-8') as f:
    os.chmod(tmp, 0o600)
    json.dump(cli, f, ensure_ascii=False, indent=2)
    f.write('\n')
os.replace(tmp, cli_path)
PY
  printf '%s\n' "$key" | python3 "$script_file" "$preset_file" "$cli_dir/settings.json" "$gateway"
else
  echo 'Requires macOS osascript, Node.js, or Python 3 to update Claude settings.' >&2
  exit 1
fi

key=''
printf '%s\n' '配置完成。请重新打开 Claude App，或在终端运行 claude 开始新的会话。'
