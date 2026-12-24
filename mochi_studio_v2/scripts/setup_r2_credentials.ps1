# Interactive local credential entry for .env.r2 (hidden input — never echoes secrets).
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File mochi_studio_v2\scripts\setup_r2_credentials.ps1

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$EnvFile = Join-Path $Root ".env.r2"

function ConvertTo-PlainText([Security.SecureString]$sec) {
  $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
  try { return [Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr) }
  finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
}

Write-Host "Channel Studio Engine — Local Cloudflare R2 Credential Setup (.env.r2)" -ForegroundColor Cyan
Write-Host "Input is hidden. Credentials stay strictly in $EnvFile (gitignored)." -ForegroundColor Yellow

$akSec = Read-Host "R2 Access Key ID" -AsSecureString
$skSec = Read-Host "R2 Secret Access Key" -AsSecureString
$ep = (Read-Host "R2 S3 API Endpoint URL (https://<account-id>.r2.cloudflarestorage.com)").Trim()
$bucket = (Read-Host "R2 Bucket Name (required, e.g. my-channel-media)").Trim()
if (-not $bucket) { throw "R2 Bucket Name is required." }

$ak = (ConvertTo-PlainText $akSec).Trim()
$sk = (ConvertTo-PlainText $skSec).Trim()
if (-not $ak -or -not $sk -or -not $ep.StartsWith("https://")) {
  throw "All fields are required and R2_ENDPOINT_URL must start with https://"
}

$content = @(
  "R2_ACCESS_KEY_ID=$ak"
  "R2_SECRET_ACCESS_KEY=$sk"
  "R2_ENDPOINT_URL=$ep"
  "R2_BUCKET=$bucket"
  "R2_REGION=auto"
) -join "`n"

[System.IO.File]::WriteAllText($EnvFile, $content + "`n", (New-Object System.Text.UTF8Encoding($false)))

# Restrict file ACLs to current user, Administrators, and SYSTEM only
$me = "$env:USERDOMAIN\$env:USERNAME"
icacls $EnvFile /inheritance:r /grant:r "${me}:(R,W)" "*S-1-5-18:(F)" "*S-1-5-32-544:(F)" | Out-Null

Write-Host "Saved and locked ACLs on $EnvFile (values not printed)." -ForegroundColor Green
