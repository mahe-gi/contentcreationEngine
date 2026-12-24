# Channel Studio Engine — Register uniquely prefixed Windows Scheduled Tasks for THIS channel ONLY.
# Safety: Tasks are registered DISABLED by default until you explicitly pass -Enable after dry-run checks!
# Usage:
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\register-tasks.ps1
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\register-tasks.ps1 -Enable

param(
  [switch]$Enable
)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
$cfgPath = Join-Path $Root "channel_config.json"
if (-not (Test-Path $cfgPath)) {
  throw "Missing channel_config.json. Run channel_config.py init first so this channel gets a unique task prefix and port."
}

$cfg = Get-Content $cfgPath -Raw -Encoding UTF8 | ConvertFrom-Json
$prefix = [string]$cfg.windows_tasks.prefix
if (-not $prefix) { throw "channel_config.json windows_tasks.prefix is required." }

$runner = Join-Path $Root "mochi_studio_v2\scripts\run_recurring_task.ps1"
$startStudio = Join-Path $Root "start-studio.ps1"
$userId = "$env:USERDOMAIN\$env:USERNAME"

$principal = New-ScheduledTaskPrincipal -UserId $userId -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable:$false -RestartCount 0 -ExecutionTimeLimit (New-TimeSpan -Hours 1)

$defs = @(
  @{ Name="${prefix}_Daily_0600_Generate";       Job="generate";               Time=($cfg.windows_tasks.generate_time       | ForEach-Object { if($_){$_}else{"06:00"} }) },
  @{ Name="${prefix}_Daily_0800_Notify_Dashboard"; Job="notify_dashboard";     Time=($cfg.windows_tasks.notify_time         | ForEach-Object { if($_){$_}else{"08:00"} }) },
  @{ Name="${prefix}_Daily_1030_Character_Reel"; Job="publish_character_reel"; Time=($cfg.windows_tasks.character_reel_time | ForEach-Object { if($_){$_}else{"10:30"} }) },
  @{ Name="${prefix}_Daily_1300_Carousel";       Job="publish_carousel";       Time=($cfg.windows_tasks.carousel_time       | ForEach-Object { if($_){$_}else{"13:00"} }) },
  @{ Name="${prefix}_Daily_1930_Reel";           Job="publish_reel";           Time=($cfg.windows_tasks.reel_time           | ForEach-Object { if($_){$_}else{"19:30"} }) },
  @{ Name="${prefix}_Daily_2200_Analytics";      Job="analytics";              Time=($cfg.windows_tasks.analytics_time      | ForEach-Object { if($_){$_}else{"22:00"} }) }
)

foreach ($d in $defs) {
  $action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$runner`" -Job $($d.Job)" -WorkingDirectory $Root
  $trigger = New-ScheduledTaskTrigger -Daily -At $d.Time
  Register-ScheduledTask -TaskName $d.Name -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null
  if (-not $Enable) { Disable-ScheduledTask -TaskName $d.Name | Out-Null }
  Write-Host ("Registered " + $d.Name + " (" + $d.Time + " daily) [" + $(if($Enable){"ENABLED"}else{"DISABLED"}) + "]") -ForegroundColor $(if($Enable){"Green"}else{"Yellow"})
}

# Weekly report (Sunday)
$wkTime = if ($cfg.windows_tasks.weekly_report_time) { [string]$cfg.windows_tasks.weekly_report_time } else { "22:30" }
$wkName = "${prefix}_Weekly_Sun2230_Report"
$wkAct = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$runner`" -Job weekly_report" -WorkingDirectory $Root
$wkTrig = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Sunday -At $wkTime
Register-ScheduledTask -TaskName $wkName -Action $wkAct -Trigger $wkTrig -Principal $principal -Settings $settings -Force | Out-Null
if (-not $Enable) { Disable-ScheduledTask -TaskName $wkName | Out-Null }
Write-Host ("Registered $wkName (Sun $wkTime) [" + $(if($Enable){"ENABLED"}else{"DISABLED"}) + "]") -ForegroundColor $(if($Enable){"Green"}else{"Yellow"})

# Dashboard at logon
$dashName = "${prefix}_AtLogOn_Dashboard"
$dashAct = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$startStudio`" -NoOpen" -WorkingDirectory $Root
$dashTrig = New-ScheduledTaskTrigger -AtLogOn -User $userId
Register-ScheduledTask -TaskName $dashName -Action $dashAct -Trigger $dashTrig -Principal $principal -Settings $settings -Force | Out-Null
if (-not $Enable) { Disable-ScheduledTask -TaskName $dashName | Out-Null }
Write-Host ("Registered $dashName (AtLogOn) [" + $(if($Enable){"ENABLED"}else{"DISABLED"}) + "]") -ForegroundColor $(if($Enable){"Green"}else{"Yellow"})

if (-not $Enable) {
  Write-Host "`nAll tasks were registered DISABLED for safety. After verifying account access & dry runs, re-run with -Enable and resume publishing in Studio." -ForegroundColor Cyan
}
