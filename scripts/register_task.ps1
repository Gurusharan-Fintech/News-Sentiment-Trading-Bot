<#
.SYNOPSIS
    Registers the LSEGNewsTrader-Heartbeat scheduled task.

.DESCRIPTION
    Creates or replaces a Windows Task Scheduler entry that runs
    scripts\heartbeat.py with pythonw.exe, so no console window appears.

    The task is registered with:
      - WakeToRun            "wake the computer to run this task"
      - StartWhenAvailable   "run as soon as possible after a missed start"
      - AllowStartIfOnBatteries, DontStopIfGoingOnBatteries
      - IgnoreNew instances, 10 minute execution limit

    This is the Stage 2 proof that the laptop can drive the execution plane.
    It is not the trading scheduler. See rules.md section 6.

    WakeToRun only works if the active power plan allows wake timers for the
    current power source. Check with: powercfg /q SCHEME_CURRENT SUB_SLEEP
    On the current laptop wake timers are enabled on AC and disabled on battery.

.PARAMETER Time
    Local start time, HH:mm, 24 hour. Default 08:45, the pre-market start in
    docs/ROADMAP.md. If the time has already passed today, the task is
    scheduled for tomorrow.

.PARAMETER PythonwPath
    pythonw.exe of the project interpreter. The venv sits outside OneDrive on
    purpose (rules.md 3.1).

.PARAMETER Remove
    Unregister the task and exit.

.EXAMPLE
    .\scripts\register_task.ps1 -Time 14:32
#>
[CmdletBinding()]
param(
    [string]$Time = "08:45",
    [string]$TaskName = "LSEGNewsTrader-Heartbeat",
    [string]$PythonwPath = "C:\Users\gurus\.venvs\lseg-trader\Scripts\pythonw.exe",
    [switch]$Remove
)

$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
$heartbeat = Join-Path $projectRoot "scripts\heartbeat.py"

if ($Remove) {
    if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        Write-Output "Removed scheduled task: $TaskName"
    }
    else {
        Write-Output "No scheduled task named: $TaskName"
    }
    return
}

foreach ($path in @($PythonwPath, $heartbeat)) {
    if (-not (Test-Path -LiteralPath $path)) {
        throw "Not found: $path"
    }
}

$parsed = [datetime]::MinValue
$formats = [string[]]@("HH:mm")
if (-not [datetime]::TryParseExact($Time, $formats, [cultureinfo]::InvariantCulture,
        [System.Globalization.DateTimeStyles]::None, [ref]$parsed)) {
    throw "Time must be HH:mm in 24 hour form, got '$Time'"
}

$start = (Get-Date).Date.AddHours($parsed.Hour).AddMinutes($parsed.Minute)
if ($start -le (Get-Date)) {
    $start = $start.AddDays(1)
    Write-Output "Time has passed today; scheduling for $($start.ToString('yyyy-MM-dd HH:mm'))"
}

$action = New-ScheduledTaskAction -Execute $PythonwPath `
    -Argument ('"{0}"' -f $heartbeat) `
    -WorkingDirectory $projectRoot

$trigger = New-ScheduledTaskTrigger -Once -At $start

$settings = New-ScheduledTaskSettingsSet `
    -WakeToRun `
    -StartWhenAvailable `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 10) `
    -MultipleInstances IgnoreNew

Register-ScheduledTask -TaskName $TaskName `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Description "LSEG news trader heartbeat. Stage 2 scheduling proof. Writes logs\heartbeat.log." `
    -Force | Out-Null

$task = Get-ScheduledTask -TaskName $TaskName
$info = Get-ScheduledTaskInfo -TaskName $TaskName

Write-Output ""
Write-Output "Registered: $TaskName"
Write-Output "  execute   : $PythonwPath"
Write-Output "  argument  : $heartbeat"
Write-Output "  workdir   : $projectRoot"
Write-Output "  next run  : $($info.NextRunTime)"
Write-Output "  wake      : $($task.Settings.WakeToRun)"
Write-Output "  catch up  : $($task.Settings.StartWhenAvailable)"
Write-Output "  state     : $($task.State)"
