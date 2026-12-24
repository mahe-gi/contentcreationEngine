# Channel Studio Engine — Unregister ONLY this channel's Windows Scheduled Tasks.
# Safety: Preserves ALL data, credentials, generated media, histories, and backups by default!
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File .\uninstall.ps1

$ErrorActionPreference = "Continue"
$Root = $PSScriptRoot
$cfgPath = Join-Path $Root "channel_config.json"
if (-not (Test-Path $cfgPath)) {
  Write-Host "No channel_config.json found — refusing wildcard task removal for safety." -ForegroundColor Yellow
  exit 1
}

$cfg = Get-Content $cfgPath -Raw -Encoding UTF8 | ConvertFrom-Json
$prefix = [string]$cfg.windows_tasks.prefix
if (-not $prefix) {
  Write-Host "No windows_tasks.prefix configured — aborting safely." -ForegroundColor Yellow
  exit 1
}

& (Join-Path $Root "stop.ps1")

$tasks = Get-ScheduledTask -TaskName "${prefix}_*" -ErrorAction SilentlyContinue
$count = 0
foreach ($t in $tasks) {
  Unregister-ScheduledTask -TaskName $t.TaskName -Confirm:$false
  Write-Host "Unregistered task: $($t.TaskName)" -ForegroundColor Green
  $count++
}

Write-Host "`nUnregistered $count task(s) for prefix '${prefix}_*'." -ForegroundColor Cyan
Write-Host "All data, generated content, credentials, and backups in $Root were PRESERVED." -ForegroundColor Gray
