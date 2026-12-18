param(
    [string]$ApiKey,
    [string]$BaseUrl = 'https://api.realyu.fun'
)

$ErrorActionPreference = 'Stop'
$realyuOrigin = $BaseUrl.Trim().TrimEnd('/')
if ($realyuOrigin -cnotmatch '\A(https://[A-Za-z0-9.-]+(?::\d+)?|http://(?:localhost|127\.0\.0\.1)(?::\d+)?)\z') {
    throw '网关地址格式无效，请从接入页重新复制配置命令。'
}
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
if (-not [Environment]::Is64BitOperatingSystem) { throw '此配置工具需要 64 位 Windows。' }

function Get-RealyuFileHash {
    param([string]$Path)
    $hasher = [Security.Cryptography.SHA256]::Create()
    $stream = [IO.File]::OpenRead($Path)
    try {
        return [BitConverter]::ToString($hasher.ComputeHash($stream)).Replace('-', '').ToLowerInvariant()
    } finally {
        $stream.Dispose()
        $hasher.Dispose()
    }
}

function Save-RealyuDownload {
    param([string]$Uri, [string]$Destination, [string]$Sha256, [long]$Bytes, [string]$CurlExe)
    $partial = $Destination + '.part'
    foreach ($path in @($Destination, $partial)) {
        if ((Test-Path -LiteralPath $path) -and ((Get-Item -LiteralPath $path -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw '下载缓存是符号链接，请联系管理员。'
        }
    }
    foreach ($path in @($Destination, $partial)) {
        if (Test-Path -LiteralPath $path) {
            $valid = (Get-Item -LiteralPath $path).Length -eq $Bytes -and (Get-RealyuFileHash -Path $path) -eq $Sha256
            if ($valid) {
                if ($path -eq $partial) { Move-Item -LiteralPath $partial -Destination $Destination -Force }
                Write-Host '已复用校验通过的下载文件。'
                return
            }
            if ($path -eq $Destination -or (Get-Item -LiteralPath $path).Length -ge $Bytes) {
                Remove-Item -LiteralPath $path -Force
            }
        }
    }
    for ($attempt = 1; $attempt -le 3; $attempt++) {
        if ((Test-Path -LiteralPath $partial) -and (Get-Item -LiteralPath $partial).Length -gt 0) {
            Write-Host '正在续传已下载的内容…'
        }
        $protoRule = if ($Uri.StartsWith('http://localhost') -or $Uri.StartsWith('http://127.0.0.1')) { '=http,https' } else { '=https' }
        & $CurlExe --fail --show-error --progress-bar --continue-at - --proto $protoRule --connect-timeout 20 --max-time 1800 --speed-time 45 --speed-limit 1024 --header 'Accept-Encoding: identity' --user-agent 'Realyu-Setup/1.0' $Uri -o $partial
        $downloadExit = $LASTEXITCODE
        if ($downloadExit -eq 0) {
            if ((Get-Item -LiteralPath $partial).Length -ne $Bytes -or (Get-RealyuFileHash -Path $partial) -ne $Sha256) {
                Remove-Item -LiteralPath $partial -Force
                throw '文件校验未通过，请重新运行命令。原配置未变。'
            }
            Move-Item -LiteralPath $partial -Destination $Destination -Force
            return
        }
        if ($downloadExit -eq 33) { throw '下载服务暂不支持续传，进度已保留，请稍后重试。' }
        if ($downloadExit -eq 23) { throw '无法写入下载文件，请检查磁盘空间和目录权限。' }
        if ($attempt -lt 3) {
            Write-Host '下载中断，保留进度后自动重试…'
            Start-Sleep -Seconds 2
        }
    }
    throw '下载暂未完成，进度已保留。重新运行同一命令即可继续，原配置未变。'
}

$realyuHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE '.codex' }
$realyuCache = Join-Path $realyuHome 'realyu-runtime\downloads'
if ((Test-Path -LiteralPath $realyuCache) -and ((Get-Item -LiteralPath $realyuCache -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
    throw '下载缓存目录是符号链接，请联系管理员。'
}
New-Item -ItemType Directory -Force -Path $realyuCache | Out-Null
$realyuCurl = Join-Path $env:SystemRoot 'System32\curl.exe'
if (-not (Test-Path -LiteralPath $realyuCurl)) { throw '系统下载工具不可用，请使用 64 位 Windows PowerShell 重试。' }
$realyuConsoleEncoding = [Console]::OutputEncoding
$realyuPipelineEncoding = $OutputEncoding
$realyuPreviousProgress = $ProgressPreference
$realyuLock = $null
try {
    [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
    $OutputEncoding = [Text.UTF8Encoding]::new($false)
    $ProgressPreference = 'SilentlyContinue'
    try {
        $realyuLock = [IO.File]::Open((Join-Path $realyuCache 'setup.lock'), [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
    } catch { throw '另一个配置任务正在运行，请稍后重试。' }
    Write-Host '正在准备配置工具…'
    $realyuManifest = Invoke-RestMethod -MaximumRedirection 0 -UserAgent 'Realyu-Setup/1.0' -Uri ($realyuOrigin + '/downloads/realyu/windows-client.json?v=' + [guid]::NewGuid().ToString('N'))
    if ($realyuManifest.file -ne 'realyu-client.exe' -or $realyuManifest.sha256 -notmatch '^[0-9a-f]{64}$' -or $realyuManifest.bytes -lt 1 -or $realyuManifest.bytes -gt 67108864) {
        throw '下载清单校验失败，请稍后重试。未修改任何配置。'
    }
    $realyuClient = Join-Path $realyuCache ($realyuManifest.sha256 + '.exe')
    Write-Host '正在下载配置工具，进度如下：'
    Save-RealyuDownload -Uri ($realyuOrigin + '/downloads/realyu/realyu-client.exe?v=' + $realyuManifest.sha256 + '&download=2') -Destination $realyuClient -Sha256 $realyuManifest.sha256 -Bytes $realyuManifest.bytes -CurlExe $realyuCurl
    Write-Host '下载完成，文件校验通过。'
    if ($ApiKey) {
        $ApiKey | & $realyuClient setup
        $realyuExitCode = $LASTEXITCODE
    } else {
        & $realyuClient setup
        $realyuExitCode = $LASTEXITCODE
    }
    if ($realyuExitCode -ne 0) { throw '设置未完成，请按上方提示处理后重试。' }
} finally {
    if ($realyuLock) { $realyuLock.Dispose() }
    [Console]::OutputEncoding = $realyuConsoleEncoding
    $OutputEncoding = $realyuPipelineEncoding
    $ProgressPreference = $realyuPreviousProgress
    $ApiKey = $null
}
