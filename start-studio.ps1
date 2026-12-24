# Channel Studio Engine — Start localhost-only Studio dashboard + watchdog for THIS channel.
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File .\start-studio.ps1 [-NoOpen] [-Foreground]

param(
  [switch]$NoOpen,
  [switch]$Foreground
)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
$Py = Join-Path $Root ".venv\Scripts\python.exe"
$Scripts = Join-Path $Root "mochi_studio_v2\scripts"
if (-not (Test-Path $Py)) { throw "Missing .venv — run .\setup.ps1 first." }

$port = 4790
$cfgPath = Join-Path $Root "channel_config.json"
if (Test-Path $cfgPath) {
  $cfg = Get-Content $cfgPath -Raw -Encoding UTF8 | ConvertFrom-Json
  if ($cfg.studio.port) { $port = [int]$cfg.studio.port }
}

$env:PYTHONIOENCODING = "utf-8"
$env:STUDIO_PORT = "$port"
Set-Location $Root

$existing = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($existing) {
  Write-Host "Studio is already listening on http://127.0.0.1:$port/ (PID $($existing.OwningProcess))." -ForegroundColor Green
  if (-not $NoOpen) { Start-Process "http://127.0.0.1:$port/" }
  exit 0
}

if ($Foreground) {
  Write-Host "Starting Studio in foreground on http://127.0.0.1:$port/ (Ctrl+C to stop)..." -ForegroundColor Cyan
  & $Py (Join-Path $Scripts "approval_dashboard.py") --root $Root --port $port
  exit $LASTEXITCODE
}

$logFile = Join-Path $Root "logs\dashboard_launcher.log"
New-Item -ItemType Directory -Force -Path (Join-Path $Root "logs") | Out-Null
Start-Process -FilePath $Py -ArgumentList @((Join-Path $Scripts "dashboard_watchdog.py"), "--root", $Root) -WorkingDirectory $Root -WindowStyle Hidden
Start-Sleep -Seconds 3

$check = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($check) {
  Write-Host "Studio started on http://127.0.0.1:$port/ (PID $($check.OwningProcess))." -ForegroundColor Green
  if (-not $NoOpen) { Start-Process "http://127.0.0.1:$port/" }
} else {
  Write-Host "Watchdog launched; check $logFile or logs\dashboard.log if port $port is not yet ready." -ForegroundColor Yellow
}
