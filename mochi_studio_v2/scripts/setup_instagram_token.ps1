# Interactive local credential installer for .env.instagram (hidden input — never echoes secrets).
# Usage:
#   powershell -NoProfile -ExecutionPolicy Bypass -File mochi_studio_v2\scripts\setup_instagram_token.ps1
#   powershell -NoProfile -ExecutionPolicy Bypass -File mochi_studio_v2\scripts\setup_instagram_token.ps1 -FromClipboard

param(
  [switch]$FromClipboard
)

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$EnvFile = Join-Path $Root ".env.instagram"
$Py = Join-Path $Root ".venv\Scripts\python.exe"
$Checker = Join-Path $Root "mochi_studio_v2\scripts\meta_ig_check.py"
$ExpectedUser = ""
$cfgP = Join-Path $Root "channel_config.json"
if (Test-Path $cfgP) {
  try {
    $cfg = Get-Content $cfgP -Raw -Encoding UTF8 | ConvertFrom-Json
    $ExpectedUser = [string]$cfg.expected_instagram_username
  } catch {}
}

function ConvertTo-PlainText([Security.SecureString]$sec) {
  if (-not $sec) { return "" }
  $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
  try { return [Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr) }
  finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
}

# Read existing non-secret keys (values are NEVER printed)
$existing = @{}
if (Test-Path $EnvFile) {
  foreach ($raw in (Get-Content $EnvFile -Encoding UTF8)) {
    $line = $raw.Trim()
    if (-not $line -or $line.StartsWith("#") -or -not $line.Contains("=")) { continue }
    $parts = $line.Split("=", 2)
    $existing[$parts[0].Trim()] = $parts[1].Trim().Trim('"').Trim("'")
  }
}

Write-Host "Channel Studio Engine — Secure Local Meta Instagram Token Setup (.env.instagram)" -ForegroundColor Cyan
Write-Host "All secret input is hidden and NEVER logged, printed, or sent to chat." -ForegroundColor Yellow

$usedClipboard = $false
if ($FromClipboard) {
  $clip = Get-Clipboard -Raw -ErrorAction SilentlyContinue
  $newTok = if ($clip) { $clip.Trim() } else { "" }
  $usedClipboard = $true
  Write-Host ("Read token from clipboard (length=" + $newTok.Length + ", value hidden).") -ForegroundColor Green
} else {
  Write-Host "Tip: In PowerShell, use Right-Click to paste (or re-run with -FromClipboard if Ctrl+V fails)." -ForegroundColor Gray
  $tokSec = Read-Host "Paste NEW IG_ACCESS_TOKEN (hidden)" -AsSecureString
  $newTok = (ConvertTo-PlainText $tokSec).Trim()
}
if (-not $newTok -or $newTok.Length -lt 20 -or $newTok -match '\s') {
  throw "Invalid token input (empty, too short, or contains whitespace). Aborted without modifying $EnvFile."
}

$curIgId = if ($existing["IG_USER_ID"]) { $existing["IG_USER_ID"] } else { "" }
$igIdPrompt = if ($curIgId) { "IG_USER_ID [press Enter to keep existing]" } else { "IG_USER_ID" }
$igIdIn = (Read-Host $igIdPrompt).Trim()
$igUserId = if ($igIdIn) { $igIdIn } else { $curIgId }
if (-not $igUserId) {
  throw "IG_USER_ID is required. Aborted without modifying $EnvFile."
}

$curAppId = if ($existing["META_APP_ID"]) { $existing["META_APP_ID"] } else { "" }
$appIdPrompt = if ($curAppId) { "META_APP_ID [optional; press Enter to keep existing]" } else { "META_APP_ID [optional — recommended for 60-day exchange & expiry warnings]" }
$appIdIn = (Read-Host $appIdPrompt).Trim()
$appId = if ($appIdIn) { $appIdIn } else { $curAppId }

$curAppSecret = if ($existing["META_APP_SECRET"]) { $existing["META_APP_SECRET"] } else { "" }
$appSecretIn = ""
if ($appId) {
  $secPrompt = if ($curAppSecret) { "META_APP_SECRET [hidden; press Enter to keep existing]" } else { "META_APP_SECRET [hidden — recommended for 60-day exchange & expiry warnings]" }
  $secObj = Read-Host $secPrompt -AsSecureString
  $appSecretIn = (ConvertTo-PlainText $secObj).Trim()
}
$appSecret = if ($appSecretIn) { $appSecretIn } else { $curAppSecret }

$apiHost = if ($existing["IG_API_HOST"]) { $existing["IG_API_HOST"] } else { "auto" }
$graphVer = if ($existing["META_GRAPH_VERSION"]) { $existing["META_GRAPH_VERSION"] } else { "v22.0" }

# Delegate atomic write (+ optional 60-day long-lived exchange) over STDIN JSON (zero secrets in CLI args!)
$payload = @{
  env_path     = $EnvFile
  access_token = $newTok
  ig_user_id   = $igUserId
  api_host     = $apiHost
  graph_version = $graphVer
  app_id       = $appId
  app_secret   = $appSecret
} | ConvertTo-Json -Compress

$exchangeOut = $payload | & $Py $Checker --install-stdin
$installExit = $LASTEXITCODE
Write-Host $exchangeOut
if ($installExit -ne 0) {
  throw "Token installation failed (exit $installExit)."
}

# Clear clipboard if token was read from it
if ($usedClipboard) {
  try { Set-Clipboard -Value $null } catch { try { cmd /c "echo off | clip" | Out-Null } catch {} }
  Write-Host "Cleared clipboard." -ForegroundColor Gray
}

# Lock Windows ACLs to current user, Administrators, and SYSTEM only
$me = "$env:USERDOMAIN\$env:USERNAME"
icacls $EnvFile /inheritance:r /grant:r "${me}:(R,W)" "*S-1-5-18:(F)" "*S-1-5-32-544:(F)" | Out-Null
Write-Host "Locked ACLs on $EnvFile (values not printed)." -ForegroundColor Green

# Immediately verify account, permissions, Insights API, expiry warnings, and publishing quota
Write-Host "`nRunning read-only Meta API & Insights validation..." -ForegroundColor Cyan
if ($ExpectedUser) {
  & $Py $Checker --expected-username $ExpectedUser --save-status
} else {
  & $Py $Checker --save-status
}
$checkExit = $LASTEXITCODE
if ($checkExit -ne 0) {
  Write-Host "Validation returned exit code $checkExit. Inspect JSON above." -ForegroundColor Yellow
}

Write-Host "`nSecurity reminder: Revoke/invalidate the old exposed token in Meta:" -ForegroundColor Yellow
Write-Host "  - Meta App Dashboard -> App Roles / System Users (or Facebook Settings -> Business Integrations) -> revoke old token or reset app secret." -ForegroundColor Gray
exit $checkExit
