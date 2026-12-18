$ErrorActionPreference = 'Stop'
$labPython = 'C:\Users\chunhei\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
& $labPython (Join-Path $PSScriptRoot 'manage.py') start-public
if ($LASTEXITCODE -ne 0) { throw 'New API lab startup failed; inspect .lab logs.' }
