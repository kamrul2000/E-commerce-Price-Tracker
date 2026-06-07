<#
    Registers a Windows Scheduled Task that runs run_once.bat every 3 hours.
    Run this once from an elevated (or normal) PowerShell prompt:

        powershell -ExecutionPolicy Bypass -File .\schedule_task.ps1

    Remove later with:
        Unregister-ScheduledTask -TaskName "ChaldalPriceTracker" -Confirm:$false
#>

$ErrorActionPreference = "Stop"

$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
$BatFile    = Join-Path $ProjectDir "run_once.bat"
$TaskName   = "ChaldalPriceTracker"
$IntervalHours = 3

if (-not (Test-Path $BatFile)) {
    throw "run_once.bat not found at $BatFile"
}

$action = New-ScheduledTaskAction -Execute $BatFile -WorkingDirectory $ProjectDir

# Start ~1 minute from now, then repeat every N hours indefinitely.
$startAt  = (Get-Date).AddMinutes(1)
$trigger  = New-ScheduledTaskTrigger -Once -At $startAt `
                -RepetitionInterval (New-TimeSpan -Hours $IntervalHours)

$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable `
                -DontStopOnIdleEnd -AllowStartIfOnBatteries `
                -DontStopIfGoingOnBatteries

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger `
    -Settings $settings -Description "Scrape Chaldal prices every $IntervalHours hours." -Force

Write-Host "Registered scheduled task '$TaskName' (every $IntervalHours hours)."
Write-Host "First run at: $startAt"
