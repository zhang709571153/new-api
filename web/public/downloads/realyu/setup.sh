#!/bin/sh
# POSIX bootstrap: system curl/tar/checksum tools only.
set -eu
umask 077
fail() { printf '%s\n' "设置未完成：$1" >&2; exit 1; }
realyu_origin=${2:-https://api.realyu.fun}
realyu_origin=${realyu_origin%/}
case "$realyu_origin" in
  https://*[!A-Za-z0-9.:-]*) fail '网关地址格式无效，请从接入页重新复制配置命令。' ;;
  https://*|http://localhost*|http://127.0.0.1*) ;;
  *) fail '网关地址格式无效，请从接入页重新复制配置命令。' ;;
esac
printf '%s\n' '正在准备配置工具…'
case "$(uname -s):$(uname -m)" in
  Darwin:arm64|Darwin:aarch64) realyu_target=aarch64-apple-darwin ;;
  Darwin:x86_64) realyu_target=x86_64-apple-darwin ;;
  Linux:aarch64|Linux:arm64) realyu_target=aarch64-unknown-linux-gnu ;;
  Linux:x86_64) realyu_target=x86_64-unknown-linux-gnu ;;
  *) fail '暂不支持此系统，请联系管理员。' ;;
esac
# BEGIN PINNED ASSETS
realyu_version='3.13.15-20260924'
case "$realyu_target" in
  aarch64-apple-darwin) realyu_archive='cpython-3.13.15+20260924-aarch64-apple-darwin-install_only_stripped.tar.gz'; realyu_digest='064afb7c2fc0bbf511d886288adf98696af5105e36c138cdf2c199c0146fcf68' ;;
  x86_64-apple-darwin) realyu_archive='cpython-3.13.15+20260924-x86_64-apple-darwin-install_only_stripped.tar.gz'; realyu_digest='327814efd865a0b6a99c149b12a261e9d0ad409183515c745d41bda2d07282e9' ;;
  aarch64-unknown-linux-gnu) realyu_archive='cpython-3.13.15+20260924-aarch64-unknown-linux-gnu-install_only_stripped.tar.gz'; realyu_digest='5ad58156cbec94e5643c13caa792e92df72a23f33d3a6425d4cbff5c4b7a040c' ;;
  x86_64-unknown-linux-gnu) realyu_archive='cpython-3.13.15+20260924-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz'; realyu_digest='d0b640eed27fbdd6f5f2bd33444aee53df2c8863f8b2a96f4094717411e3de9c' ;;
esac
realyu_cert='cacert-2026-09-25.pem'
realyu_cert_digest='a41b5d356aea97a529fe27e0f7316d2f9d946d75927476cf9cf1b90637d00505'
realyu_setup_digest='235a1142890dae766cf89721a243c654ff41971506e1579e58e25c47603e9ac7'
realyu_images_digest='732dfcb441442e178a59db4391b96954e2ddd0e76fbc426eff5b8529cb3d2516'
realyu_models_digest='43b27808be28eb0892371f41b8141edabd52fc1becf1988828be3e4266c8c119'
# END PINNED ASSETS

for realyu_tool in curl tar mktemp; do
  command -v "$realyu_tool" >/dev/null 2>&1 || fail "缺少系统工具 $realyu_tool，请联系管理员。"
done
if command -v shasum >/dev/null 2>&1; then
  realyu_hash_tool=shasum
elif command -v sha256sum >/dev/null 2>&1; then
  realyu_hash_tool=sha256sum
else
  fail '缺少文件校验工具，请联系管理员。'
fi
verify() {
  if [ "$realyu_hash_tool" = shasum ]; then
    realyu_actual=$(shasum -a 256 "$1") || fail '文件校验失败。'
  else
    realyu_actual=$(sha256sum "$1") || fail '文件校验失败。'
  fi
  [ "${realyu_actual%% *}" = "$2" ] || fail '下载文件不完整，请重新运行命令。原配置未变。'
}
download() {
  realyu_cached="$realyu_cache/$3"
  realyu_partial="$realyu_cached.part"
  [ ! -L "$realyu_cached" ] && [ ! -L "$realyu_partial" ] || fail '下载缓存是符号链接，请联系管理员。'
  if [ -f "$realyu_cached" ]; then
    if (verify "$realyu_cached" "$3" >/dev/null 2>&1); then
      cp "$realyu_cached" "$2"
      return
    fi
    printf '%s\n' '缓存校验未通过，正在重新下载…'
    rm -f -- "$realyu_cached"
  fi
  if [ -s "$realyu_partial" ] && (verify "$realyu_partial" "$3" >/dev/null 2>&1); then
    mv "$realyu_partial" "$realyu_cached"
    cp "$realyu_cached" "$2"
    return
  fi
  realyu_proto='--proto =https'
  case "$realyu_origin" in http://localhost*|http://127.0.0.1*) realyu_proto='--proto =http,https' ;; esac
  for realyu_attempt in 1 2 3; do
    if [ -s "$realyu_partial" ]; then printf '%s\n' '正在续传已下载的内容…'; fi
    realyu_download_code=0
    # Each invocation re-reads the current offset. curl --retry alone can restart
    # at the original offset; keep partial bytes even when this script exits.
    curl --fail --show-error --progress-bar --continue-at - $realyu_proto \
      --connect-timeout 20 --max-time 1800 --speed-time 45 --speed-limit 1024 \
      --header 'Accept-Encoding: identity' --user-agent 'Realyu-Setup/1.0' \
      "$realyu_origin/downloads/realyu/$1?v=$3&download=2" -o "$realyu_partial" || realyu_download_code=$?
    if [ "$realyu_download_code" = 0 ]; then
      # A corrupt complete file must not become a reusable or executable cache.
      if (verify "$realyu_partial" "$3"); then
        mv "$realyu_partial" "$realyu_cached"
        cp "$realyu_cached" "$2"
        return
      fi
      rm -f -- "$realyu_partial"
      fail '文件校验未通过，请重新运行命令。原配置未变。'
    fi
    [ "$realyu_download_code" != 33 ] || fail '下载服务暂不支持续传，进度已保留，请稍后重试。'
    [ "$realyu_download_code" != 23 ] || fail '无法写入下载文件，请检查磁盘空间和目录权限。'
    if [ "$realyu_attempt" != 3 ]; then
      printf '%s\n' '下载中断，保留进度后自动重试…'
      sleep 2
    fi
  done
  fail '下载暂未完成，进度已保留。重新运行同一命令即可继续，原配置未变。'
}

# Versioned runtime remains available to image tools after setup and to older configs.
realyu_home=${CODEX_HOME:-"$HOME/.codex"}
case "$realyu_home" in /*) ;; *) realyu_home="$PWD/$realyu_home" ;; esac
realyu_base="$realyu_home/realyu-runtime"
[ ! -L "$realyu_base" ] || fail '运行组件目录是符号链接，请联系管理员。'
mkdir -p "$realyu_base" || fail '无法创建配置目录，请检查目录权限。'
realyu_base=$(cd "$realyu_base" && pwd -P)
realyu_cache="$realyu_base/downloads"
[ ! -L "$realyu_cache" ] || fail '下载缓存目录是符号链接，请联系管理员。'
mkdir -p "$realyu_cache"
realyu_runtime="$realyu_base/$realyu_version-$realyu_target"
[ ! -L "$realyu_runtime" ] || fail '运行组件目录是符号链接，请联系管理员。'
realyu_temp=$(mktemp -d "$realyu_base/.setup.XXXXXX") || fail '无法创建临时目录。'
realyu_locked=0
cleanup() {
  # Only remove this invocation's exact mktemp directory, never the config/runtime.
  rm -rf -- "$realyu_temp"
  if [ "$realyu_locked" = 1 ]; then rmdir "$realyu_base/.setup-lock"; fi
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
mkdir "$realyu_base/.setup-lock" 2>/dev/null || fail '另一个配置任务正在运行，请稍后重试。'
realyu_locked=1
if [ ! -d "$realyu_runtime" ]; then
  printf '%s\n' '首次使用，正在下载运行组件（约 25–35 MB）…'
  download "runtime/$realyu_archive" "$realyu_temp/runtime.tar.gz" "$realyu_digest"
  mkdir "$realyu_temp/runtime"
  tar -xzf "$realyu_temp/runtime.tar.gz" -C "$realyu_temp/runtime" || fail '运行组件解压失败，请重新运行命令。'
  download "runtime/$realyu_cert" "$realyu_temp/runtime/cacert.pem" "$realyu_cert_digest"
  mv "$realyu_temp/runtime" "$realyu_runtime" || fail '无法保存运行组件，请检查目录权限。'
else
  printf '%s\n' '运行组件已就绪。'
fi
realyu_python="$realyu_runtime/python/bin/python3.13"
[ -x "$realyu_python" ] || fail '运行组件不可用，请联系管理员。'
verify "$realyu_runtime/cacert.pem" "$realyu_cert_digest"
export SSL_CERT_FILE="$realyu_runtime/cacert.pem"
export REALYU_CA_BUNDLE="$SSL_CERT_FILE"
# Ignore unrelated Python settings; do not install packages or change global PATH.
"$realyu_python" -I -B -c 'import ssl, tomllib, urllib.request' 2>/dev/null || fail '运行组件无法启动，请确认系统版本受支持。'
download setup.py "$realyu_temp/setup.py" "$realyu_setup_digest"
download realyu_images.py "$realyu_temp/realyu_images.py" "$realyu_images_digest"
download models.json "$realyu_temp/models.json" "$realyu_models_digest"
printf '%s\n' '配置工具已就绪。'
if [ "$#" -ge 1 ] && [ -n "$1" ]; then
  printf '%s\n' "$1" | "$realyu_python" -I -B "$realyu_temp/setup.py"
else
  "$realyu_python" -I -B "$realyu_temp/setup.py"
fi
