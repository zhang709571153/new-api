$ErrorActionPreference = 'Stop'
$releaseRoot = [IO.Path]::GetFullPath((Split-Path $PSScriptRoot -Parent))
$env:REALYU_PRIVATE_DIR = Join-Path $releaseRoot '.lab'
$env:REALYU_BACKEND_PORT = '18300'
$env:REALYU_BRIDGE_PORT = '18301'
Remove-Item Env:REALYU_DISABLE_AUTH_SYNC -ErrorAction SilentlyContinue
foreach ($required in @('credentials.json', 'new-api.db')) {
    if (-not (Test-Path -LiteralPath (Join-Path $env:REALYU_PRIVATE_DIR $required))) {
        throw "Release state is incomplete: $required"
    }
}
$releaseConfig = Get-Content -LiteralPath (Join-Path $env:REALYU_PRIVATE_DIR 'credentials.json') -Raw | ConvertFrom-Json
if (-not $releaseConfig.binary_name -or -not (Test-Path -LiteralPath (Join-Path $env:REALYU_PRIVATE_DIR $releaseConfig.binary_name))) {
    throw 'The configured release executable is missing.'
}
$releasePython = 'C:\Users\chunhei\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
& $releasePython (Join-Path $PSScriptRoot 'manage.py') start-public
if ($LASTEXITCODE -ne 0) { throw 'Release startup failed; inspect release .lab logs.' }
