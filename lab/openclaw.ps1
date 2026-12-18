param([Parameter(ValueFromRemainingArguments = $true)][string[]]$ClawArgs)
$ErrorActionPreference = 'Stop'
$labRoot = Split-Path $PSScriptRoot -Parent
$labCredentials = Get-Content -LiteralPath (Join-Path $labRoot '.lab\credentials.json') -Raw | ConvertFrom-Json
$env:OPENCLAW_CONFIG_PATH = Join-Path $labRoot '.lab\openclaw\openclaw.json'
$env:OPENCLAW_STATE_DIR = Join-Path $labRoot '.lab\openclaw\state'
$env:CODEX_HOME = Join-Path $labRoot '.lab\openclaw\codex-home'
$env:OPENAI_API_KEY = $labCredentials.api_key
$env:NEW_API_KEY = $labCredentials.api_key
$env:OPENCLAW_LOCALE = 'zh-CN'
$clawCli = 'C:\srv\fluviush2-cc-connect\saas-workspaces\tenant-001\runtime\cli\node_modules\.bin\openclaw.cmd'
& $clawCli @ClawArgs
exit $LASTEXITCODE
