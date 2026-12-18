#!/bin/bash
set -eu
umask 077
fail() { printf '%s\n' "$*" >&2; exit 1; }

gateway=${1:-https://api.realyu.fun}
gateway=${gateway%/}
case "$gateway" in
  https://*[!A-Za-z0-9.:-]*) fail '网关地址格式无效，请从接入页重新复制配置命令。' ;;
  https://*|http://localhost*|http://127.0.0.1*) ;;
  *) fail '网关地址格式无效，请从接入页重新复制配置命令。' ;;
esac

IFS= read -r key || fail '缺少 API Key。'
valid_key() {
    local LC_ALL=C suffix=${1#sk-}
    [[ "$1" == sk-* && "$suffix" != *[!A-Za-z0-9_-]* && ${#suffix} -ge 16 && ${#suffix} -le 256 ]]
}
valid_key "$key" || fail 'API Key 格式错误，请重新复制。'

system_name=$(uname -s)
if [ "$system_name" = "Linux" ]; then
    printf '%s\n' '正在写入 Linux Antigravity 网关环境变量配置…'
    env_dir="${XDG_CONFIG_HOME:-$HOME/.config}/environment.d"
    gemini_dir="$HOME/.gemini"
    mkdir -p "$env_dir" "$gemini_dir"
    env_file="$env_dir/realyu-antigravity.conf"
    shell_file="$gemini_dir/realyu-gateway.sh"
    default_models='gemini-4-carbon-medium,gemini-4-carbon,gemini-4-carbon-high,gemini-4-carbon-low,gemini-4-neon-medium,gemini-4-neon,gemini-4-neon-high,gemini-4-neon-xhigh,gemini-4-neon-low,gemini-4-hydrogen-medium,gemini-4-hydrogen,gemini-4-hydrogen-high,gemini-4-hydrogen-low,gemini-3.1-flash-image'
    cat > "$env_file" <<EOF
AGY_LLM_GATEWAY_URL=$gateway
AGY_LLM_GATEWAY_API_KEY=$key
AGY_LLM_GATEWAY_WIRE_PROTOCOL=genai
AGY_LLM_GATEWAY_MODELS=$default_models
AGY_CLI_AUTO_COMPACT_OVERRIDE=256000
EOF
    cat > "$shell_file" <<EOF
export AGY_LLM_GATEWAY_URL='$gateway'
export AGY_LLM_GATEWAY_API_KEY='$key'
export AGY_LLM_GATEWAY_WIRE_PROTOCOL='genai'
export AGY_LLM_GATEWAY_MODELS='$default_models'
export AGY_CLI_AUTO_COMPACT_OVERRIDE="\${AGY_CLI_AUTO_COMPACT_OVERRIDE:-256000}"
EOF
    chmod 600 "$env_file" "$shell_file"
    key=''
    printf '%s\n' "配置已保存至 $env_file 与 $shell_file。重新登录桌面会话或在当前终端执行 source ~/.gemini/realyu-gateway.sh 即可生效。"
    exit 0
fi

[ "$system_name" = Darwin ] || fail '请在 macOS 或 Linux 终端运行此命令。'
app=/Applications/Antigravity.app
printf '%s\n' '正在配置 Antigravity…'
google_original() {
    [ -d "$1" ] && [ ! -L "$1" ] && /usr/bin/codesign --verify --strict \
        -R='anchor apple generic and identifier "com.google.antigravity" and certificate leaf[subject.OU] = "EQHXZ8M8AV"' "$1" >/dev/null 2>&1
}
google_original "$app" || app="$HOME/Applications/Antigravity.app"
google_original "$app" || fail '请先将 Google 签名原版 Antigravity 安装到「应用程序」，然后重跑。'
support="$HOME/Library/Application Support/RealYu/Antigravity"
agents="$HOME/Library/LaunchAgents"
mkdir -p "$support" "$agents"
lock="$support/setup.lock"
mkdir "$lock" 2>/dev/null || fail '已有配置在运行，请稍后重试。'
work=''
finish() {
    if [ -n "$work" ]; then /bin/rm -rf "$work"; fi
    rmdir "$lock"
}
trap finish EXIT
trap 'exit 1' HUP INT TERM
work=$(/usr/bin/mktemp -d "$support/.setup.XXXXXXXX")
printf 'header = "Authorization: Bearer %s"\n' "$key" | /usr/bin/curl -q --config - --fail --silent --max-time 4 "$gateway/v1beta/models" -o "$work/models.json" || printf '{}' > "$work/models.json"
models=$(/usr/bin/osascript -l JavaScript - "$work/models.json" <<'JXA'
ObjC.import('Foundation')
function run(args) {
  var text = $.NSString.stringWithContentsOfFileEncodingError(args[0], $.NSUTF8StringEncoding, null)
  var list
  try { list = JSON.parse(ObjC.unwrap(text)).models } catch (_) {}
  if (!Array.isArray(list)) list = []
  var ids = []
  list.forEach(function(model) {
    var name = model && model.name
    if (typeof name !== 'string' || name.indexOf('models/') !== 0) return
    var id = name.slice('models/'.length)
    if (!id || /[,/\s\x00-\x1f\x7f]/.test(id)) return
    if (id === 'gemini-3.1-flash-lite' || id === 'gemini-3.6-flash' || /nano-?banana/i.test(id)) return
    if (ids.indexOf(id) < 0) ids.push(id)
  })
  if (!ids.length) ids = [
    'gemini-4-carbon-medium','gemini-4-carbon','gemini-4-carbon-high',
    'gemini-4-neon-medium','gemini-4-neon','gemini-4-neon-high','gemini-4-neon-xhigh',
    'gemini-4-hydrogen-medium','gemini-4-hydrogen','gemini-4-hydrogen-high','gemini-3.1-flash-image'
  ]
  var families = ['gemini-4-carbon', 'gemini-4-neon', 'gemini-4-hydrogen']
  var ordered = []
  families.forEach(function(family) {
    var members = ids.filter(function(id) { return id === family || id.indexOf(family + '-') === 0 })
    var medium = family + '-medium'
    if (members.indexOf(medium) >= 0) ordered.push(medium)
    ordered = ordered.concat(members.filter(function(id) { return id !== medium }))
    var low = family + '-low'
    if (members.indexOf(family) >= 0 && members.indexOf(low) < 0) ordered.push(low)
    ids = ids.filter(function(id) { return members.indexOf(id) < 0 })
  })
  return ordered.concat(ids).join(',')
}
JXA
)
config="$support/gateway"
printf '%s\n' "$gateway" "$key" 'genai' "$models" > "$work/gateway"

prepare_language() {
    version=0.5.5
    case "$(/usr/bin/uname -m)" in
        arm64) arch=arm64 ;;
        x86_64) if [ "$(/usr/sbin/sysctl -in hw.optional.arm64 2>/dev/null)" = 1 ]; then arch=arm64; else arch=amd64; fi ;;
        *) return 1 ;;
    esac
    case "$arch" in
        arm64) digest=e77398783033b2eb2b0296ea9401153c2347deeca00c10819920845383114c94 ;;
        amd64) digest=281c16143a4aead102b3c8cc674cc92411cd7b0882585153646bc7b1eb6f6a40 ;;
    esac
    hans_dir="$support/localization/$version-$arch"
    hans="$hans_dir/antigravity-hans"
    matches_release() {
        [ -f "$1" ] && [ ! -L "$1" ] && [ "$(/usr/bin/shasum -a 256 "$1" | /usr/bin/cut -c1-64)" = "$digest" ]
    }
    if ! matches_release "$hans"; then
        url="https://github.com/yuexps/Antigravity-Hans/releases/download/v$version/antigravity-hans-macos-$arch"
        mkdir -p "$hans_dir" || return 1
        partial="$hans_dir/antigravity-hans.part"
        if [ -L "$partial" ]; then /bin/rm -f "$partial"; fi
        for attempt in 1 2; do
            if matches_release "$partial"; then break; fi
            if [ "$attempt" -gt 1 ]; then /bin/sleep 1; fi
            status=0
            http=$(/usr/bin/curl -q --fail --silent --location --proto '=https' --proto-redir '=https' \
                --continue-at - --connect-timeout 6 --speed-limit 1024 --speed-time 12 --max-time 30 \
                --write-out '%{http_code}' --output "$partial" "$url") || status=$?
            if [ "$status" -eq 0 ] && matches_release "$partial"; then break; fi
            if [ "$status" -eq 0 ] || [ "$status" -eq 33 ] || [ "$http" = 416 ]; then /bin/rm -f "$partial"; fi
        done
        if ! matches_release "$partial"; then
            return 1
        fi
        /bin/chmod 700 "$partial" || return 1
        /bin/mv -f "$partial" "$hans" || return 1
    fi
}
label=fun.realyu.antigravity-gateway
domain="gui/$(id -u)"
if /bin/launchctl print "$domain/$label" >/dev/null 2>&1; then /bin/launchctl bootout "$domain/$label"; fi
localized=0
if prepare_language; then localized=1; fi

cat > "$work/environment.sh" <<'SH'
#!/bin/sh
set -eu
file="$HOME/Library/Application Support/RealYu/Antigravity/gateway"
{ IFS= read -r gateway; IFS= read -r key; IFS= read -r protocol; IFS= read -r models; } < "$file"
/bin/launchctl setenv AGY_LLM_GATEWAY_URL "$gateway"
/bin/launchctl setenv AGY_LLM_GATEWAY_API_KEY "$key"
/bin/launchctl setenv AGY_LLM_GATEWAY_WIRE_PROTOCOL "$protocol"
if [ -n "$models" ]; then /bin/launchctl setenv AGY_LLM_GATEWAY_MODELS "$models"; else /bin/launchctl unsetenv AGY_LLM_GATEWAY_MODELS; fi
if [ -z "$(/bin/launchctl getenv AGY_CLI_AUTO_COMPACT_OVERRIDE)" ]; then
    /bin/launchctl setenv AGY_CLI_AUTO_COMPACT_OVERRIDE "${AGY_CLI_AUTO_COMPACT_OVERRIDE:-256000}"
fi
if [ "$#" -gt 0 ]; then
    export AGY_LLM_GATEWAY_URL="$gateway" AGY_LLM_GATEWAY_API_KEY="$key" AGY_LLM_GATEWAY_WIRE_PROTOCOL="$protocol" AGY_LLM_GATEWAY_MODELS="$models"
    exec "$1" --daemon --app --no-tray
fi
SH
agent="$agents/$label.plist"
/usr/bin/plutil -create xml1 "$work/login.plist"
/usr/bin/plutil -insert Label -string "$label" "$work/login.plist"
/usr/bin/plutil -insert RunAtLoad -bool true "$work/login.plist"
/usr/bin/plutil -insert ProgramArguments -json '["/bin/sh"]' "$work/login.plist"
/usr/bin/plutil -insert ProgramArguments.1 -string "$support/environment.sh" "$work/login.plist"
if [ "$localized" -eq 1 ]; then /usr/bin/plutil -insert ProgramArguments.2 -string "$hans" "$work/login.plist"; fi
log="$support/localization.log"
/usr/bin/plutil -insert StandardOutPath -string "$log" "$work/login.plist"
/usr/bin/plutil -insert StandardErrorPath -string "$log" "$work/login.plist"
/usr/bin/plutil -insert KeepAlive -json '{"SuccessfulExit":false}' "$work/login.plist"
/usr/bin/plutil -lint "$work/login.plist" >/dev/null

/usr/bin/osascript -l JavaScript - <<'JXA' || fail '请保存工作并完全退出 Antigravity，然后重跑。'
ObjC.import('AppKit')
function instances() { return $.NSRunningApplication.runningApplicationsWithBundleIdentifier('com.google.antigravity') }
function run() {
  var apps = instances()
  for (var i = 0; i < Number(apps.count); i++) apps.objectAtIndex(i).terminate
  for (var n = 0; n < 60 && Number(instances().count); n++) delay(0.25)
  if (Number(instances().count)) throw Error('Antigravity is still running')
}
JXA
/bin/mv -f "$work/gateway" "$config"
/bin/mv -f "$work/environment.sh" "$support/environment.sh"
/bin/mv -f "$work/login.plist" "$agent"
/bin/sh "$support/environment.sh"
key=''
theme_dir="$HOME/.gemini/config"
if ! { mkdir -p "$theme_dir" && /usr/bin/osascript -l JavaScript - "$theme_dir/config.json" <<'JXA'
ObjC.import('Foundation')
function run(args) {
  var path = args[0]
  var files = $.NSFileManager.defaultManager
  var exists = files.fileExistsAtPath(path)
  var original = exists ? $.NSData.dataWithContentsOfFile(path) : $('{}').dataUsingEncoding($.NSUTF8StringEncoding)
  var config = $.NSJSONSerialization.JSONObjectWithDataOptionsError(original, $.NSJSONReadingMutableContainers, null)
  if (!config.isKindOfClass($.NSDictionary)) throw Error('Invalid Antigravity settings')
  var user = config.objectForKey('userSettings')
  if (ObjC.unwrap(user) == null) {
    user = $.NSMutableDictionary.alloc.init
    config.setObjectForKey(user, 'userSettings')
  }
  if (!user.isKindOfClass($.NSDictionary)) throw Error('Invalid Antigravity user settings')
  var mode = ObjC.unwrap(user.objectForKey('themeMode'))
  if (mode != null && mode !== '' && mode !== 'THEME_MODE_UNSPECIFIED') return
  user.setObjectForKey('THEME_MODE_INHERIT', 'themeMode')
  var json = $.NSJSONSerialization.dataWithJSONObjectOptionsError(config, $.NSJSONWritingPrettyPrinted, null)
  if (files.fileExistsAtPath(path) !== exists || (exists && !original.isEqualToData($.NSData.dataWithContentsOfFile(path))))
    throw Error('Antigravity settings changed')
  if (!json.writeToFileAtomically(path, true)) throw Error('Unable to save Antigravity settings')
}
JXA
} 2>/dev/null; then
    printf '%s\n' '未能保存外观设置，可在「外观」中选择「跟随系统」。' >&2
fi
/usr/bin/touch "$log"
offset=$(/usr/bin/stat -f %z "$log")
if ! /bin/launchctl bootstrap "$domain" "$agent"; then
    /usr/bin/open "$app" || fail '配置已保存，请从「应用程序」打开 Antigravity。'
    fail '本次已接入网关，登录项未能保存。请重新运行配置命令。'
fi
/usr/bin/open "$app" || fail '配置已保存，请从「应用程序」打开 Antigravity。'
if [ "$localized" -eq 0 ]; then
    printf '%s\n' '网关已配置。中文资源暂未就绪，可使用英文版或稍后重跑。' >&2
    exit 0
fi
for ((i=0; i<30; i++)); do
    if /usr/bin/tail -c "+$((offset+1))" "$log" | /usr/bin/grep -Eq '成功注入汉化: ((Antigravity|应用主页面)( |$)|(https?://)?(127[.]0[.]0[.]1|localhost):[0-9]+/)'; then
        printf '%s\n' 'Antigravity 已配置。'
        exit 0
    fi
    /bin/sleep 1
done
printf '%s\n' '网关已配置。尚未确认主窗口已切换到中文，可稍后重跑。' >&2
