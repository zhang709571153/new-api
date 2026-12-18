$ErrorActionPreference = 'Stop'
$labPowerShell = (Get-Command powershell.exe).Source
$labScript = Join-Path $PSScriptRoot 'start.ps1'
$labAction = New-ScheduledTaskAction -Execute $labPowerShell -Argument ('-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "{0}"' -f $labScript)
$labTriggers = @(
    (New-ScheduledTaskTrigger -AtLogOn -User ([Security.Principal.WindowsIdentity]::GetCurrent().Name)),
    (New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5) -RepetitionInterval (New-TimeSpan -Minutes 5))
)
$labSettings = New-ScheduledTaskSettingsSet -Hidden -MultipleInstances IgnoreNew -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 3) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$labPrincipal = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName 'RealYu-NewAPI-Lab' -Description 'Starts only missing components of the isolated New API experiment.' -Action $labAction -Trigger $labTriggers -Settings $labSettings -Principal $labPrincipal -Force | Select-Object TaskName, State
