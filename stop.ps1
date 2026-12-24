# Channel Studio Engine — Stop ONLY this channel's dashboard & watchdog processes.
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File .\stop.ps1

$ErrorActionPreference = "Continue"
$Root = $PSScriptRoot
$port = 4790
$cfgPath = Join-Path $Root "channel_config.json"
if (Test-Path $cfgPath) {
  try {
    $cfg = Get-Content $cfgPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($cfg.studio.port) { $port = [int]$cfg.studio.port }
  } catch {}
}

$stopped = 0
# Stop watchdog/dashboard python processes belonging specifically to THIS repo root
$procs = Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" -ErrorAction SilentlyContinue
foreach ($p in $procs) {
  if ($p.CommandLine -and $p.CommandLine -like "*$Root*" -and ($p.CommandLine -like "*approval_dashboard.py*" -or $p.CommandLine -like "*dashboard_watchdog.py*")) {
    Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
    Write-Host "Stopped PID $($p.ProcessId): $($p.Name)" -ForegroundColor Green
    $stopped++
  }
}

# Also check configured port if owned by this channel's dashboard
$conn = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($conn) {
  $own = Get-CimInstance Win32_Process -Filter "ProcessId=$($conn.OwningProcess)" -ErrorAction SilentlyContinue
  if ($own -and $own.CommandLine -like "*$Root*") {
    Stop-Process -Id $conn.OwningProcess -Force -ErrorAction SilentlyContinue
    Write-Host "Stopped listener PID $($conn.OwningProcess) on port $port" -ForegroundColor Green
    $stopped++
  }
}

Write-Host "Stopped $stopped service process(es) for $Root." -ForegroundColor Cyan
