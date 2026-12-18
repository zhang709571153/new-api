$ErrorActionPreference = 'Stop'
$labPython = 'C:\Users\chunhei\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
& $labPython (Join-Path $PSScriptRoot 'cloudflare_dns.py') restore
if ($LASTEXITCODE -ne 0) { throw 'DNS restore failed; lab services were left running.' }
Write-Output 'Original DNS restored. Old site and database were never modified. Cloudflare routing may take a few minutes to propagate.'
# Leave lab running during propagation. Run stop.ps1 once the original site is visible.
