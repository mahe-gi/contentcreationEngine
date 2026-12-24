# Channel Studio Engine — Repeatable Windows Setup (does NOT enable live publishing or register tasks).
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1 [-SkipNode] [-SkipPython]

param(
  [switch]$SkipNode,
  [switch]$SkipPython
)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
Set-Location $Root

Write-Host "=== Channel Studio Engine Setup ===" -ForegroundColor Cyan
Write-Host "Root: $Root" -ForegroundColor Gray

# 1. Check uv / Python 3.12+
if (-not $SkipPython) {
  $uv = Get-Command uv -ErrorAction SilentlyContinue
  if ($uv) {
    Write-Host "`n[1/3] Installing pinned Python dependencies via uv sync..." -ForegroundColor Yellow
    if (Test-Path (Join-Path $Root "uv.lock")) {
      & uv sync --frozen
      if ($LASTEXITCODE -ne 0) {
        Write-Host "uv sync --frozen failed; retrying uv sync..." -ForegroundColor Yellow
        & uv sync
      }
    } else {
      & uv sync
    }
    if ($LASTEXITCODE -ne 0) { throw "Python setup failed (exit $LASTEXITCODE)." }
  } else {
    Write-Host "`n[1/3] 'uv' not found — checking python venv fallback..." -ForegroundColor Yellow
    $pyCmd = Get-Command python -ErrorAction SilentlyContinue
    if (-not $pyCmd) { throw "Neither 'uv' nor 'python' (3.12+) found on PATH. Install Python 3.12+ or uv (https://docs.astral.sh/uv/)." }
    if (-not (Test-Path (Join-Path $Root ".venv"))) {
      & python -m venv (Join-Path $Root ".venv")
    }
    $venvPy = Join-Path $Root ".venv\Scripts\python.exe"
    & $venvPy -m pip install --upgrade pip
    & $venvPy -m pip install "boto3>=1.35.0" "edge-tts>=7.0.0" "faster-whisper>=1.1.0" "kokoro-onnx>=0.6.1" "pillow>=13.0.0" "soundfile>=0.14.0"
    if ($LASTEXITCODE -ne 0) { throw "pip install failed (exit $LASTEXITCODE)." }
  }
}

# 2. Install pinned Node.js dependencies (HyperFrames, GSAP, offline fonts)
if (-not $SkipNode) {
  $npm = Get-Command npm.cmd -ErrorAction SilentlyContinue
  if (-not $npm) {
    throw "Node.js / npm.cmd not found on PATH. Install Node.js 20+ LTS first."
  }
  Write-Host "`n[2/3] Installing pinned Node.js dependencies via npm.cmd ci..." -ForegroundColor Yellow
  if (Test-Path (Join-Path $Root "package-lock.json")) {
    & npm.cmd ci
  } else {
    & npm.cmd install
  }
  if ($LASTEXITCODE -ne 0) { throw "npm.cmd install failed (exit $LASTEXITCODE)." }
}

# 3. Ensure runtime directories exist (NEVER creates live credentials or enables publishing)
Write-Host "`n[3/3] Ensuring local runtime directories..." -ForegroundColor Yellow
foreach ($d in @("daily_content","logs","backups","weekly_reports","output","mochi_studio_v2\episodes")) {
  New-Item -ItemType Directory -Force -Path (Join-Path $Root $d) | Out-Null
}

Write-Host "`nSetup complete. Live publishing and scheduled tasks remain DISABLED." -ForegroundColor Green
Write-Host "Next steps:" -ForegroundColor Cyan
Write-Host "  1. Initialize a channel: .\.venv\Scripts\python.exe mochi_studio_v2\scripts\channel_config.py init --channel-id my_channel --channel-name 'My Channel' --handle '@my_channel' --port 4790"
Write-Host "  2. Run diagnostics:      powershell -NoProfile -ExecutionPolicy Bypass -File .\doctor.ps1"
Write-Host "  3. Start Studio:         powershell -NoProfile -ExecutionPolicy Bypass -File .\start-studio.ps1"
