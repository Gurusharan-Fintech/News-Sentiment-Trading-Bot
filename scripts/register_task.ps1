<#
.SYNOPSIS
    Registers the LSEGNewsTrader-Supervisor scheduled task.

.DESCRIPTION
    Creates or replaces a Task Scheduler entry that runs scripts\supervisor.py
    with pythonw.exe every five minutes, and once at logon.

    There is deliberately no fixed trigger time. A fixed time is local
    wall-clock: it fires at the wrong UTC instant the moment the machine's
    timezone changes, which a VPN can do. The supervisor reads UTC and converts
    to IST itself, so the trigger only has to be frequent, not correct.

    The old fixed-time LSEGNewsTrader-Heartbeat task is removed, because it is
    exactly the pattern this replaces. The heartbeat line itself is kept: the
    supervisor writes one on every tick.

    Wake timers are enabled on AC and disabled on battery on this machine, so a
    sleeping laptop on battery will not wake for this task. It runs on the next
    wake instead. Keep the laptop on AC during 09:00-15:30 IST.

.PARAMETER RepeatMinutes
    Repetition interval. Five minutes by default, which is also the floor
    GitHub Actions imposes, and the reason GitHub cannot drive this.

.PARAMETER PythonwPath
    pythonw.exe of the project interpreter. The venv sits outside OneDrive on
    purpose (rules.md 3.1).

.PARAMETER Remove
    Unregister the task and exit.

.EXAMPLE
    .\scripts\register_task.ps1
#>
[CmdletBinding()]
param(
    [string]$TaskName = "LSEGNewsTrader-Supervisor",
    [string]$PythonwPath = "C:\Users\gurus\.venvs\lseg-trader\Scripts\pythonw.exe",
    [int]$RepeatMinutes = 5,
    [switch]$Remove
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$supervisor = Join-Path $projectRoot "scripts\supervisor.py"
$legacyTask = "LSEGNewsTrader-Heartbeat"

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

foreach ($path in @($PythonwPath, $supervisor)) {
    if (-not (Test-Path -LiteralPath $path)) {
        throw "Not found: $path"
    }
}

$action = New-ScheduledTaskAction -Execute $PythonwPath `
    -Argument ('"{0}"' -f $supervisor) `
    -WorkingDirectory $projectRoot

# Two triggers, deliberately.
#
# A logon trigger fires once, at logon. Attaching a repetition pattern to it
# does not make it repeat while the user stays logged on: the pattern starts
# from a firing, and the last firing was hours ago. That was measured, not
# assumed, and it is why the first version of this script never ran again.
#
# So: one logon trigger with no repetition, plus one time trigger whose start
# boundary is midnight today and whose repetition is every N minutes with an
# empty duration, which means indefinitely. The start boundary is not a
# decision point; the supervisor decides from UTC and IST on every tick, so a
# timezone change can only shift the phase by at most one interval.
$currentUser = "$env:USERDOMAIN\$env:USERNAME"

$logonTrigger = New-ScheduledTaskTrigger -AtLogOn -User $currentUser

$repeatTrigger = New-ScheduledTaskTrigger -Once -At (Get-Date).Date -RepetitionInterval (New-TimeSpan -Minutes $RepeatMinutes)
$repeatTrigger.Repetition.Duration = ""
$repeatTrigger.Repetition.StopAtDurationEnd = $false

$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 4) `
    -MultipleInstances IgnoreNew

$principal = New-ScheduledTaskPrincipal -UserId $currentUser -LogonType Interactive -RunLevel Limited

try {
    Register-ScheduledTask -TaskName $TaskName `
        -Action $action `
        -Trigger @($logonTrigger, $repeatTrigger) `
        -Settings $settings `
        -Principal $principal `
        -Description "LSEG news trader supervisor. Every 5 minutes, decides from UTC and IST. Writes logs\heartbeat.log." `
        -Force -ErrorAction Stop | Out-Null
}
catch {
    throw "Registration failed, nothing changed: $($_.Exception.Message)"
}

if (-not (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue)) {
    throw "Registration reported no error but the task does not exist"
}

if (Get-ScheduledTask -TaskName $legacyTask -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $legacyTask -Confirm:$false
    Write-Output "Removed the fixed-time task: $legacyTask"
}

$task = Get-ScheduledTask -TaskName $TaskName
$info = Get-ScheduledTaskInfo -TaskName $TaskName

Write-Output ""
Write-Output "Registered: $TaskName"
Write-Output "  execute     : $PythonwPath"
Write-Output "  argument    : $supervisor"
Write-Output "  workdir     : $projectRoot"
Write-Output "  trigger     : at logon, repeat every $RepeatMinutes min, indefinitely"
Write-Output "  next run    : $($info.NextRunTime)"
Write-Output "  state       : $($task.State)"
