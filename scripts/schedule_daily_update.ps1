param([string]$At = '09:00')

$ErrorActionPreference = 'Stop'
$name = 'Crypto Market Tracker daily update'
$project = Split-Path $PSScriptRoot -Parent
$python = (Get-Command pythonw.exe).Source

$task = @{
    TaskName    = $name
    Description = 'Updates crypto prices, market data and 7-day forecasts for the Crypto Market Tracker project.'
    Action      = New-ScheduledTaskAction -Execute $python -Argument "`"$project\src\run_pipeline.py`"" -WorkingDirectory $project
    Trigger     = New-ScheduledTaskTrigger -Daily -At $At
    Settings    = New-ScheduledTaskSettingsSet -StartWhenAvailable -RunOnlyIfNetworkAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
}
Register-ScheduledTask @task -Force | Out-Null
Get-ScheduledTask -TaskName $name | Get-ScheduledTaskInfo | Select-Object TaskName, NextRunTime
