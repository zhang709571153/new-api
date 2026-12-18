param(
    [Parameter(Mandatory = $true)][string]$ApiKey,
    [string]$BaseUrl = 'https://api.realyu.fun'
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
if ($ApiKey -cnotmatch '\Ask-[A-Za-z0-9_-]{16,256}\z') {
    throw 'API Key 格式错误，请从接入页重新复制。'
}

$gateway = $BaseUrl.Trim().TrimEnd('/')
if ($gateway -cnotmatch '\A(https://[A-Za-z0-9.-]+(?::\d+)?|http://(?:localhost|127\.0\.0\.1)(?::\d+)?)\z') {
    throw '网关地址格式无效，请从接入页重新复制配置命令。'
}
$exe = Join-Path $env:LOCALAPPDATA 'Programs\antigravity\Antigravity.exe'
if (!(Test-Path -LiteralPath $exe -PathType Leaf)) {
    $exe = Join-Path $env:ProgramFiles 'Antigravity\Antigravity.exe'
}
if (!(Test-Path -LiteralPath $exe -PathType Leaf)) {
    throw '请先安装 Antigravity 桌面应用，然后重跑此命令。'
}
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
Write-Host '正在配置 Antigravity…'
try {
    $catalog = Invoke-RestMethod -Method Get -Uri "$gateway/v1beta/models" -Headers @{ Authorization = "Bearer $ApiKey" } -UseBasicParsing -MaximumRedirection 0 -TimeoutSec 4
} catch {
    $catalog = $null
}
$ids = @(
    if ($catalog.models -is [array]) {
        foreach ($model in $catalog.models) {
            if ($model.name -isnot [string] -or $model.name -cnotmatch '\Amodels/([^,/\s\x00-\x1f\x7f]+)\z') { continue }
            $id = $Matches[1]
            if ($id -cnotin @('gemini-3.1-flash-lite', 'gemini-3.6-flash') -and $id -notmatch '(?i)nano-?banana') { $id }
        }
    }
)
if ($ids.Count) {
    $ids = @($ids | Select-Object -Unique)
} else {
    $ids = @(
        'gemini-4-carbon-medium', 'gemini-4-carbon', 'gemini-4-carbon-high',
        'gemini-4-neon-medium', 'gemini-4-neon', 'gemini-4-neon-high', 'gemini-4-neon-xhigh',
        'gemini-4-hydrogen-medium', 'gemini-4-hydrogen', 'gemini-4-hydrogen-high', 'gemini-3.1-flash-image'
    )
}
$remaining = $ids
$ids = @(
    foreach ($family in @('gemini-4-carbon', 'gemini-4-neon', 'gemini-4-hydrogen')) {
        $members = @($remaining | Where-Object { $_ -ceq $family -or $_ -clike "$family-*" })
        if ($members -ccontains "$family-medium") { "$family-medium" }
        $members | Where-Object { $_ -cne "$family-medium" }
        if ($members -ccontains $family -and $members -cnotcontains "$family-low") { "$family-low" }
        $remaining = @($remaining | Where-Object { $_ -cnotin $members })
    }
    $remaining
)
$models = $ids -join ','
$settings = [ordered]@{
    AGY_LLM_GATEWAY_URL           = $gateway
    AGY_LLM_GATEWAY_API_KEY       = $ApiKey
    AGY_LLM_GATEWAY_WIRE_PROTOCOL = 'genai'
    AGY_LLM_GATEWAY_MODELS        = $models
}

function Get-DesktopProcesses {
    @(Get-Process -Name Antigravity -ErrorAction SilentlyContinue | Where-Object { try { $_.Path -eq $exe } catch { $false } })
}

function Set-DefaultDesktopTheme {
    $dir = Join-Path $env:USERPROFILE '.gemini\config'
    $file = Join-Path $dir 'config.json'
    $exists = [IO.File]::Exists($file)
    if ($exists) { $json = [IO.File]::ReadAllText($file) } else { $json = '{}' }
    Add-Type -AssemblyName System.Runtime.Serialization
    $factory = [System.Runtime.Serialization.Json.JsonReaderWriterFactory]
    $reader = $factory::CreateJsonReader([Text.Encoding]::UTF8.GetBytes($json), [Xml.XmlDictionaryReaderQuotas]::Max)
    $doc = New-Object Xml.XmlDocument
    try { $doc.Load($reader) } finally { $reader.Close() }
    $root = $doc.DocumentElement
    if ($root.GetAttribute('type') -ne 'object') { throw 'Invalid Antigravity settings' }
    $user = $root.SelectSingleNode('userSettings')
    if (!$user) {
        $user = $doc.CreateElement('userSettings')
        $user.SetAttribute('type', 'object')
        [void]$root.AppendChild($user)
    }
    if ($user.GetAttribute('type') -ne 'object') { throw 'Invalid Antigravity user settings' }
    $mode = $user.SelectSingleNode('themeMode')
    if ($mode -and $mode.InnerText -cnotin @('', 'THEME_MODE_UNSPECIFIED')) { return }
    if (!$mode) { $mode = $doc.CreateElement('themeMode'); [void]$user.AppendChild($mode) }
    $mode.SetAttribute('type', 'string')
    $mode.InnerText = 'THEME_MODE_INHERIT'
    [void][IO.Directory]::CreateDirectory($dir)
    $temp = Join-Path $dir ([IO.Path]::GetRandomFileName())
    try {
        $stream = [IO.File]::Open($temp, [IO.FileMode]::CreateNew)
        try {
            $writer = $factory::CreateJsonWriter($stream, [Text.Encoding]::UTF8, $false, $true)
            try { $doc.WriteTo($writer) } finally { $writer.Close() }
        } finally { $stream.Dispose() }
        if ($exists) {
            if ([IO.File]::ReadAllText($file) -cne $json) { throw 'Antigravity settings changed' }
            [IO.File]::Replace($temp, $file, [NullString]::Value)
        } else { [IO.File]::Move($temp, $file) }
    } finally { [IO.File]::Delete($temp) }
}

function Get-ResourceHash([string]$path) {
    $algorithm = [Security.Cryptography.SHA256]::Create()
    $stream = [IO.File]::OpenRead($path)
    try { [BitConverter]::ToString($algorithm.ComputeHash($stream)).Replace('-', '').ToLowerInvariant() }
    finally { $stream.Dispose(); $algorithm.Dispose() }
}

function Get-DesktopLanguageDelta([string]$asar, [string]$before, [string]$version, [string]$expected, [string]$partial) {
    $hash = @{
        '7781b2aa00300902a2a3e2e5f6722eedc32216c290f426b47b767c7ce8c08e5f' = '7102e0f42b7d79408afa80a9a7faed9654764875ec037eaf2ecd2a60d4293ff7'
        '2c503f76478789fdb3eb6d50fbcaa679ce3ad953fe7ac2c08a93d368981ef192' = '8e168ab41e18c6e7162ad966458cc03b9ce1a24c12e9ae54c5343315184312f0'
        '5648860bfb7c4ed5fca02c94a1f5bc3b373efd906c9b91f11eeab5b605610677' = '81f8a8e929b93639c410f0b1551acbaa5a4604bdf235627035cf7d6fa7660797'
    }[$before]
    if (!$hash) { return }
    $url = "$gateway/downloads/realyu/antigravity-zh-$version-$($hash.Substring(0,12)).delta"
    $delta = "$partial.$([Guid]::NewGuid().ToString('N')).delta"
    $output = "$delta.asar"
    try {
        [void](Invoke-WebRequest -Uri $url -UseBasicParsing -MaximumRedirection 0 -TimeoutSec 12 -OutFile $delta)
        if ((Get-ResourceHash $delta) -ne $hash) { return }
        if (!('RealYu.AntigravityDelta' -as [type])) {
            Add-Type -Namespace RealYu -Name AntigravityDelta -MemberDefinition @'
[System.Runtime.InteropServices.DefaultDllImportSearchPaths(System.Runtime.InteropServices.DllImportSearchPath.System32)]
[System.Runtime.InteropServices.DllImport("msdelta.dll", CharSet=System.Runtime.InteropServices.CharSet.Unicode, ExactSpelling=true)]
public static extern bool ApplyDeltaW(long flags, string source, string delta, string target);
'@
        }
        if ([RealYu.AntigravityDelta]::ApplyDeltaW(0, $asar, $delta, $output) -and (Get-ResourceHash $output) -eq $expected) {
            [IO.File]::Copy($output, $partial, $true)
        }
    } catch {
    } finally {
        [IO.File]::Delete($delta)
        [IO.File]::Delete($output)
    }
}

function Install-DesktopLanguage {
    $version = ([version][Diagnostics.FileVersionInfo]::GetVersionInfo($exe).ProductVersion).ToString(3)
    $source = "https://github.com/antigravity-cn-community/Antigravity-Chinese-Localization/releases/download/v$version"
    $digests = @{
        '2.37.0' = '2155ea67fd94a98bd6344e70b9984318b0c1358195135ff386543fcb8d6f0f20'
        '2.38.0' = '8f8aa1bf6a343a947798275f70c99764aa13aef137a1579f2d9830e648cefcc4'
        '2.39.0' = '7cb8873dbaa7cac4635c491f487178992e837d8cd93c85d1d08c531dacb15bbb'
    }
    $expected = $digests[$version]
    if (!$expected) {
        $sums = Invoke-RestMethod -Uri "$source/SHA256SUMS.txt" -UseBasicParsing -TimeoutSec 12
        $expected = [regex]::Match($sums, '(?im)^([a-f0-9]{64})[ \t]+\*?app\.asar[ \t]*\r?$').Groups[1].Value
        if (!$expected) { return $false }
    }
    $asar = Join-Path (Split-Path -Parent $exe) 'resources\app.asar'
    $before = Get-ResourceHash $asar
    if ($before -eq $expected) { return $true }

    $cache = Join-Path $env:LOCALAPPDATA "RealYu\Antigravity\localization\$version"
    [void][IO.Directory]::CreateDirectory($cache)
    $partial = Join-Path $cache 'app.asar.part'
    if (![IO.File]::Exists($partial) -or (Get-ResourceHash $partial) -ne $expected) {
        Get-DesktopLanguageDelta $asar $before $version $expected $partial
    }
    $curl = Join-Path ([Environment]::SystemDirectory) 'curl.exe'
    for ($attempt = 0; $attempt -lt 2; $attempt++) {
        if ([IO.File]::Exists($partial) -and (Get-ResourceHash $partial) -eq $expected) { break }
        if ([IO.File]::Exists($curl)) {
            & $curl -q --fail --silent --location --proto '=https' --proto-redir '=https' --connect-timeout 6 --max-time 25 --continue-at - --output $partial "$source/app.asar"
            if ($LASTEXITCODE -eq 33 -or $LASTEXITCODE -eq 22) { [IO.File]::Delete($partial) }
            if ($LASTEXITCODE -ne 0) { continue }
        } else {
            try { [void](Invoke-WebRequest -Uri "$source/app.asar" -UseBasicParsing -OutFile $partial -TimeoutSec 25) }
            catch { continue }
        }
        if ((Get-ResourceHash $partial) -eq $expected) { break }
        [IO.File]::Delete($partial)
    }
    if (![IO.File]::Exists($partial) -or (Get-ResourceHash $partial) -ne $expected) { return $false }
    if (([version][Diagnostics.FileVersionInfo]::GetVersionInfo($exe).ProductVersion).ToString(3) -ne $version -or
        (Get-ResourceHash $asar) -ne $before -or (Get-DesktopProcesses)) { return $false }
    $staging = Join-Path (Split-Path -Parent $asar) ('realyu-' + [Guid]::NewGuid().ToString('N') + '.tmp')
    try {
        [IO.File]::Copy($partial, $staging)
        if ((Get-ResourceHash $staging) -ne $expected) { return $false }
        $backup = "$asar.realyu-$version-$($before.Substring(0,12)).bak"
        if ([IO.File]::Exists($backup)) {
            if ((Get-ResourceHash $backup) -ne $before) { return $false }
            $backup = "$backup.$([Guid]::NewGuid().ToString('N'))"
        }
        [IO.File]::Replace($staging, $asar, $backup)
        return ((Get-ResourceHash $asar) -eq $expected)
    } finally { if ([IO.File]::Exists($staging)) { [IO.File]::Delete($staging) } }
}

$guard = New-Object Threading.Mutex($false, 'Local\RealYu-Antigravity-Setup')
try { $held = $guard.WaitOne(0) } catch [Threading.AbandonedMutexException] { $held = $true }
if (!$held) { $guard.Dispose(); throw '已有 Antigravity 配置在运行。' }
try {
    $running = @(Get-DesktopProcesses)
    if ($running.Count) {
        foreach ($process in $running) {
            if ($process.MainWindowHandle) { [void]$process.CloseMainWindow() }
        }
        $until = [DateTime]::UtcNow.AddSeconds(15)
        while ((Get-DesktopProcesses) -and [DateTime]::UtcNow -lt $until) { Start-Sleep -Milliseconds 250 }
        if (Get-DesktopProcesses) { throw '请保存工作并完全退出 Antigravity，再运行配置命令。' }
    }
    $userEnv = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey('Environment')
    $previous = @{}
    $kinds = @{}
    $written = @()
    try {
        $compactName = 'AGY_CLI_AUTO_COMPACT_OVERRIDE'
        if ([string]::IsNullOrWhiteSpace($userEnv.GetValue($compactName)) -and
            [string]::IsNullOrWhiteSpace([Environment]::GetEnvironmentVariable($compactName, 'Machine'))) {
            $settings[$compactName] = '256000'
        }
        foreach ($name in $settings.Keys) {
            $old = $userEnv.GetValue($name, $null, [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
            if ($settings[$name] -ceq $old) { continue }
            $previous[$name] = $old
            if ($null -ne $old) { $kinds[$name] = $userEnv.GetValueKind($name) }
            $userEnv.SetValue($name, $settings[$name], [Microsoft.Win32.RegistryValueKind]::String)
            $written += $name
        }
        foreach ($name in $settings.Keys) {
            if ($userEnv.GetValue($name) -cne $settings[$name]) { throw 'registry readback failed' }
        }
        [Environment]::SetEnvironmentVariable('AGY_LLM_GATEWAY_URL', $gateway, 'User')
    } catch {
        foreach ($name in $written) {
            if ($null -eq $previous[$name]) { $userEnv.DeleteValue($name, $false) }
            else { $userEnv.SetValue($name, $previous[$name], $kinds[$name]) }
        }
        throw '无法保存当前用户的 Antigravity 配置，请检查 Windows 用户设置后重试。'
    } finally { $userEnv.Dispose() }
    foreach ($name in $settings.Keys) {
        [Environment]::SetEnvironmentVariable($name, $settings[$name], 'Process')
    }
    try { Set-DefaultDesktopTheme } catch { Write-Warning '未能保存外观设置，可在「外观」中选择「跟随系统」。' }
    $localized = $false
    try { $localized = Install-DesktopLanguage } catch { $localized = $false }
    $launch = New-Object Diagnostics.ProcessStartInfo
    $launch.FileName = Join-Path $env:SystemRoot 'explorer.exe'
    $launch.Arguments = '"' + $exe + '"'
    $launch.UseShellExecute = $false
    $launch.CreateNoWindow = $true
    try { [Diagnostics.Process]::Start($launch).Dispose() }
    catch { throw '配置已保存。请从开始菜单打开 Antigravity。' }
    $until = [DateTime]::UtcNow.AddSeconds(8)
    while (!(Get-DesktopProcesses) -and [DateTime]::UtcNow -lt $until) { Start-Sleep -Milliseconds 200 }
    if (!(Get-DesktopProcesses)) { throw '配置已保存。请从开始菜单打开 Antigravity。' }
    if ($localized) { Write-Host 'Antigravity 已配置。' }
    else { Write-Warning '网关已配置。中文资源暂未就绪，可使用英文版或稍后重跑。' }
} finally {
    $ApiKey = $null
    $guard.ReleaseMutex()
    $guard.Dispose()
}
