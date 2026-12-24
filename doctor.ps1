# Channel Studio Engine — Environment, Dependency & Config Diagnostics (read-only, zero secrets printed).
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File .\doctor.ps1

$ErrorActionPreference = "Continue"
$Root = $PSScriptRoot
Set-Location $Root
$ok = $true

function Check-Item([string]$Label, [bool]$Passed, [string]$Detail = "") {
  $tag = if ($Passed) { "[OK]  " } else { "[WARN]" }
  $col = if ($Passed) { "Green" } else { "Yellow" }
  Write-Host "$tag $Label $(if ($Detail) { "- $Detail" })" -ForegroundColor $col
}

Write-Host "=== Channel Studio Engine Doctor ===" -ForegroundColor Cyan
Write-Host "Root: $Root`n" -ForegroundColor Gray

# Python & venv
$venvPy = Join-Path $Root ".venv\Scripts\python.exe"
$pyOk = Test-Path $venvPy
$pyVer = if ($pyOk) { (& $venvPy --version 2>&1) -join " " } else { "missing .venv (run setup.ps1)" }
Check-Item "Python venv" $pyOk $pyVer
if (-not $pyOk) { $ok = $false }

if ($pyOk) {
  foreach ($pkg in @("boto3","edge_tts","faster_whisper","kokoro_onnx","PIL","soundfile")) {
    & $venvPy -c "import $pkg" 2>$null
    Check-Item "Python pkg: $pkg" ($LASTEXITCODE -eq 0) $(if ($LASTEXITCODE -ne 0) { "run setup.ps1" } else { "" })
  }
}

# Node & HyperFrames
$node = Get-Command node -ErrorAction SilentlyContinue
Check-Item "Node.js" ($null -ne $node) $(if ($node) { (& node --version) } else { "install Node.js 20+" })
$hf = Join-Path $Root "node_modules\.bin\hyperframes.cmd"
Check-Item "HyperFrames CLI" (Test-Path $hf) $(if (Test-Path $hf) { $hf } else { "run setup.ps1" })

# External tools
$ff = Get-Command ffmpeg -ErrorAction SilentlyContinue
if (-not $ff) {
  $ffAlt = Join-Path $env:LOCALAPPDATA "Programs\ffmpeg\bin\ffmpeg.exe"
  if (Test-Path $ffAlt) { $ff = Get-Item $ffAlt }
}
Check-Item "FFmpeg" ($null -ne $ff) $(if ($ff) { $ff.Source } else { "install FFmpeg and add bin to PATH" })

$chromeCands = @(
  "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
  "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
  "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe",
  "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe"
)
$chromeHit = $chromeCands | Where-Object { Test-Path $_ } | Select-Object -First 1
Check-Item "Headless Chrome/Edge" ($null -ne $chromeHit) $(if ($chromeHit) { $chromeHit } else { "install Google Chrome" })

$cf = Get-Command cloudflared -ErrorAction SilentlyContinue
Check-Item "Cloudflared (fallback)" ($null -ne $cf) $(if ($cf) { $cf.Source } else { "optional if using R2" })

$agy = Get-Command agy -ErrorAction SilentlyContinue
if (-not $agy) {
  $agyAlt = Join-Path $env:LOCALAPPDATA "agy\bin\agy.exe"
  if (Test-Path $agyAlt) { $agy = Get-Item $agyAlt }
}
Check-Item "Antigravity CLI (optional AI research)" ($null -ne $agy) $(if ($agy) { $agy.Source } else { "uses local lesson_bank.json fallback" })

# Fonts & assets
$fontsDir = Join-Path $Root "mochi_studio_v2\assets\fonts"
$fontCnt = if (Test-Path $fontsDir) { (Get-ChildItem $fontsDir -Filter "*.woff2" -ErrorAction SilentlyContinue).Count } else { 0 }
Check-Item "Bundled offline fonts" ($fontCnt -ge 3) "$fontCnt WOFF2 files"

# Channel config & credentials (presence only — NEVER prints values!)
$cfgP = Join-Path $Root "channel_config.json"
Check-Item "channel_config.json" (Test-Path $cfgP) $(if (Test-Path $cfgP) { "present" } else { "run channel_config.py init" })
if (Test-Path $cfgP) {
  $cfg = Get-Content $cfgP -Raw -Encoding UTF8 | ConvertFrom-Json
  Check-Item "Channel ID / Port / Prefix" $true "id=$($cfg.channel_id) port=$($cfg.studio.port) tasks=$($cfg.windows_tasks.prefix)_*"
}

$envIg = Join-Path $Root ".env.instagram"
Check-Item ".env.instagram (Meta creds)" (Test-Path $envIg) $(if (Test-Path $envIg) { "present (values hidden)" } else { "optional until publishing; copy .env.instagram.example" })
$envR2 = Join-Path $Root ".env.r2"
Check-Item ".env.r2 (Cloudflare R2)" (Test-Path $envR2) $(if (Test-Path $envR2) { "present (values hidden)" } else { "optional until publishing; copy .env.r2.example" })

# Disk space
$drive = (Split-Path $Root -Qualifier).TrimEnd(':')
$freeGb = [math]::Round(((Get-PSDrive -Name $drive).Free / 1GB), 1)
Check-Item "Disk free space ($drive`:)" ($freeGb -ge 5.0) "$freeGb GB free"

Write-Host "`nDoctor completed." -ForegroundColor Cyan
exit $(if ($ok) { 0 } else { 1 })
