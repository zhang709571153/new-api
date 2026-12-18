$ErrorActionPreference = 'Stop'
$candidateRoot = [IO.Path]::GetFullPath((Split-Path $PSScriptRoot -Parent))
$env:REALYU_PRIVATE_DIR = Join-Path $candidateRoot '.lab\staging'
if (-not (Test-Path -LiteralPath (Join-Path $env:REALYU_PRIVATE_DIR 'credentials.json'))) {
    throw 'Prepare an isolated database and settings snapshot first. This script does not initialize or copy production state.'
}
$env:REALYU_BACKEND_PORT = '19300'
$env:REALYU_BRIDGE_PORT = '19301'
$env:REALYU_DISABLE_AUTH_SYNC = '1'
$candidatePython = 'C:\Users\chunhei\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
& $candidatePython (Join-Path $PSScriptRoot 'manage.py') start
if ($LASTEXITCODE -ne 0) { throw 'Candidate startup failed; inspect .lab/staging logs.' }
