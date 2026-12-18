# Apply the selected credential to Claude App and Claude Code CLI.
param(
    [string]$Token,
    [ValidateSet('personal', 'team')][string]$Scope = 'personal',
    [string]$BaseUrl = 'https://api.realyu.fun'
)
$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

$gateway = $BaseUrl.Trim().TrimEnd('/')
if ($gateway -cnotmatch '\A(https://[A-Za-z0-9.-]+(?::\d+)?|http://(?:localhost|127\.0\.0\.1)(?::\d+)?)\z') {
    throw 'Invalid gateway URL.'
}
if (-not $Token) {
    $secure = Read-Host 'API Key' -AsSecureString
    $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try { $Token = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer); $secure.Dispose() }
}
if ($Token -cnotmatch '\Ask-[A-Za-z0-9_-]{16,256}\z') {
    throw 'Invalid API key format.'
}

Write-Host 'Claude 连接设置（v1.1.0）'
Write-Host '[1/3] 获取连接配置…'
$client = New-Object Net.WebClient
$client.Encoding = [Text.Encoding]::UTF8
try {
    $presetRaw = $client.DownloadString("$gateway/downloads/realyu/claude-settings.json")
} finally {
    $client.Dispose()
}
$preset = $presetRaw | ConvertFrom-Json
if (-not $preset -or -not $preset.profile -or -not $preset.scopes.$Scope) {
    throw 'Unexpected preset response.'
}

function Read-Settings($Path, $Default) {
    if (![IO.File]::Exists($Path)) { return $Default }
    $raw = [IO.File]::ReadAllText($Path, [Text.Encoding]::UTF8)
    try {
        if (!$raw.TrimStart().StartsWith('{')) { throw 'Expected an object' }
        return ($raw | ConvertFrom-Json)
    } catch { throw "Cannot read settings at $Path. No configuration was applied." }
}
function Set-Field($Object, $Name, $Value) {
    $Object | Add-Member -NotePropertyName $Name -NotePropertyValue $Value -Force
}
function Write-Atomic($Path, [byte[]]$Bytes) {
    $temp = Join-Path ([IO.Path]::GetDirectoryName($Path)) ([guid]::NewGuid().ToString() + '.tmp')
    try {
        [IO.File]::WriteAllBytes($temp, $Bytes)
        if ([IO.File]::Exists($Path)) { [IO.File]::Replace($temp, $Path, [System.Management.Automation.Language.NullString]::Value) }
        else { [IO.File]::Move($temp, $Path) }
    } finally { if ([IO.File]::Exists($temp)) { [IO.File]::Delete($temp) } }
}

Write-Host '[2/3] 检查 Claude App 和 Claude Code 的本地配置…'
$library = Join-Path $env:LOCALAPPDATA 'Claude-3p\configLibrary'
$cliDir = if ($env:CLAUDE_CONFIG_DIR) { [IO.Path]::GetFullPath($env:CLAUDE_CONFIG_DIR) } else { Join-Path $env:USERPROFILE '.claude' }
$metaPath = Join-Path $library '_meta.json'
$cliPath = Join-Path $cliDir 'settings.json'
$entry = $preset.scopes.$Scope
$profilePath = Join-Path $library (([guid]$entry.id).ToString() + '.json')
[void][IO.Directory]::CreateDirectory($library)
[void][IO.Directory]::CreateDirectory($cliDir)
$lock = [IO.File]::Open((Join-Path $library '.realyu-setup.lock'), 'OpenOrCreate', 'ReadWrite', 'None')
try {
    $meta = Read-Settings $metaPath ([pscustomobject]@{entries = @()})
    $cli = Read-Settings $cliPath ([pscustomobject]@{})
    if ($meta.entries -isnot [array] -or $meta.hybridPointer) { throw 'Claude App profile is managed or unreadable.' }
    if (!$cli.PSObject.Properties['env']) { Set-Field $cli 'env' ([pscustomobject]@{}) }
    if ($cli.env -isnot [pscustomobject]) { throw 'Claude Code settings.env must be a JSON object.' }

    Set-Field $preset.profile 'inferenceGatewayBaseUrl' $gateway
    Set-Field $preset.profile 'inferenceGatewayApiKey' $Token
    if ($entry.id -notin @($meta.entries | ForEach-Object { $_.id })) { $meta.entries = @($meta.entries) + $entry }
    Set-Field $meta 'appliedId' $entry.id
    foreach ($item in $preset.claudeCode.env.PSObject.Properties) { Set-Field $cli.env $item.Name $item.Value }
    foreach ($name in $preset.clearProviderEnv) {
        if ($cli.env.PSObject.Properties[$name] -or [Environment]::GetEnvironmentVariable($name)) { Set-Field $cli.env $name '' }
    }
    Set-Field $cli.env 'ANTHROPIC_BASE_URL' $gateway
    Set-Field $cli.env 'ANTHROPIC_AUTH_TOKEN' $Token
    Set-Field $cli 'model' $preset.claudeCode.model
    if (!$cli.PSObject.Properties['autoCompactWindow']) { Set-Field $cli 'autoCompactWindow' 244000 }

    $changes = [ordered]@{}
    $changes[$profilePath] = $preset.profile
    $changes[$cliPath] = $cli
    $changes[$metaPath] = $meta
    $before = @{}
    foreach ($path in $changes.Keys) {
        if ([IO.Directory]::Exists($path)) { throw "Expected a file at $path." }
        if ([IO.File]::Exists($path)) {
            if (([IO.File]::GetAttributes($path) -band [IO.FileAttributes]::ReparsePoint) -ne 0) { throw "Cannot replace linked settings at $path." }
            $before[$path] = [IO.File]::ReadAllBytes($path)
        }
    }
    $written = New-Object 'System.Collections.Generic.List[string]'
    Write-Host '[3/3] 保存 Claude App 和 Claude Code 配置…'
    try {
        $utf8NoBom = New-Object Text.UTF8Encoding($false)
        foreach ($path in $changes.Keys) {
            Write-Atomic $path ($utf8NoBom.GetBytes(($changes[$path] | ConvertTo-Json -Depth 100)))
            $written.Add($path)
        }
    } catch {
        for ($i = $written.Count - 1; $i -ge 0; $i--) {
            $path = $written[$i]
            if ($before.ContainsKey($path)) { Write-Atomic $path $before[$path] }
            elseif ($path -in @($profilePath, $cliPath, $metaPath)) { [IO.File]::Delete($path) }
        }
        throw
    }
} finally {
    $lock.Dispose()
    $Token = $null
}
Write-Host '配置完成。请重新打开 Claude App，或在终端开始新的 Claude Code 会话。'
