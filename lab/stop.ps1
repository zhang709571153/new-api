$ErrorActionPreference = 'Stop'
$labRoot = [IO.Path]::GetFullPath((Split-Path $PSScriptRoot -Parent))
$labTask = Get-ScheduledTask -TaskName 'RealYu-NewAPI-Lab' -ErrorAction SilentlyContinue
if ($labTask) { Disable-ScheduledTask -InputObject $labTask | Out-Null }
# Only stop processes whose command line references this isolated project.
foreach ($labName in @('tunnel', 'auth-sync', 'bridge', 'newapi')) {
    $labPidFile = Join-Path $labRoot ".lab\$labName.pid"
    if (-not (Test-Path -LiteralPath $labPidFile)) { continue }
    $labProcessId = [int](Get-Content -LiteralPath $labPidFile)
    $labProcess = Get-CimInstance Win32_Process -Filter "ProcessId = $labProcessId"
    if ($labProcess -and $labProcess.CommandLine -and $labProcess.CommandLine.Contains($labRoot)) {
        Stop-Process -Id $labProcessId
        Write-Output "Stopped lab component: $labName"
    }
}
