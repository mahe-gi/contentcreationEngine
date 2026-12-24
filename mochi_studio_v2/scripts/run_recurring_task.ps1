# Channel-independent recurring task runner (zero hardcoded paths, ports, or task prefixes).
param(
  [Parameter(Mandatory=$true)]
  [ValidateSet("generate","notify_dashboard","story_reminder","publish_character_reel","publish_carousel","publish_reel","publish_story_answer","analytics","weekly_report")]
  [string]$Job
)

$ErrorActionPreference = "Continue"
$Scripts = $PSScriptRoot
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Py = Join-Path $Root ".venv\Scripts\python.exe"
$LogDir = Join-Path $Root "logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$LogFile = Join-Path $LogDir "task_runner_$(Get-Date -Format 'yyyy-MM-dd').log"

# Read channel_config.json dynamically when present
$cfgPath = Join-Path $Root "channel_config.json"
$port = 4790
$taskPrefix = "ChannelStudio"
$channelName = "Channel Studio"
$r2Bucket = ""
if (Test-Path $cfgPath) {
  try {
    $cfg = Get-Content $cfgPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($cfg.studio.port) { $port = [int]$cfg.studio.port }
    if ($cfg.windows_tasks.prefix) { $taskPrefix = [string]$cfg.windows_tasks.prefix }
    if ($cfg.channel_name) { $channelName = [string]$cfg.channel_name }
    if ($cfg.media_host.r2_bucket) { $r2Bucket = [string]$cfg.media_host.r2_bucket }
  } catch {}
}

$env:PYTHONIOENCODING = "utf-8"
if (-not $env:MEDIA_HOST_PROVIDER) { $env:MEDIA_HOST_PROVIDER = "r2" }
if (-not $env:MEDIA_HOST_FALLBACK) { $env:MEDIA_HOST_FALLBACK = "cloudflare" }
if ($r2Bucket -and -not $env:R2_BUCKET) { $env:R2_BUCKET = $r2Bucket }
$ffBin = Join-Path $env:LOCALAPPDATA "Programs\ffmpeg\bin"
if (Test-Path $ffBin) { $env:PATH = "$ffBin;$env:PATH" }
Set-Location $Root

$today = (Get-Date -Format "yyyy-MM-dd")
$tomorrow = (Get-Date).AddDays(1).ToString("yyyy-MM-dd")
$stamp = (Get-Date).ToString("o")
"[$stamp] START job=$Job date=$today target_tomorrow=$tomorrow channel=$channelName" | Out-File -FilePath $LogFile -Encoding utf8 -Append

$exitCode = 0
switch ($Job) {
  "generate" {
    & $Py (Join-Path $Scripts "auto_daily_generator.py") --date $tomorrow 2>&1 | Out-File -FilePath $LogFile -Encoding utf8 -Append
    $regExit = $LASTEXITCODE
    & $Py (Join-Path $Scripts "character_production.py") generate --date $tomorrow 2>&1 | Out-File -FilePath $LogFile -Encoding utf8 -Append
    $charExit = $LASTEXITCODE
    & $Py (Join-Path $Scripts "weekly_carousel.py") --date $tomorrow 2>&1 | Out-File -FilePath $LogFile -Encoding utf8 -Append
    $exitCode = if ($regExit -ne 0) { $regExit } else { $charExit }
  }
  "publish_character_reel" {
    $charPack = Get-ChildItem (Join-Path $Root "daily_content") -Directory -Filter "${today}_character_*" -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $charPack) {
      "[$((Get-Date).ToString('o'))] SKIP publish_character_reel: no supplemental Character pack for $today" | Out-File -FilePath $LogFile -Encoding utf8 -Append
      $exitCode = 3
    } else {
      & $Py (Join-Path $Scripts "instagram_publisher.py") publish-approved --date $charPack.Name --slot 05_Character_Reel_1030 --max-delay-minutes 120 --live --confirm-publish 2>&1 | Out-File -FilePath $LogFile -Encoding utf8 -Append
      $exitCode = $LASTEXITCODE
    }
  }
  "notify_dashboard" {
    $listening = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    if (-not $listening) {
      Start-ScheduledTask -TaskName "${taskPrefix}_AtLogOn_Dashboard" -ErrorAction SilentlyContinue
      Start-Sleep -Seconds 3
    }
    Start-Process "http://127.0.0.1:$port"
    & $Py -c "import sys; sys.path.insert(0, r'$Scripts'); from pathlib import Path; from automation_core import notify; notify(Path(r'$Root'), 'approval_required', '$channelName Approval Required', 'Open http://127.0.0.1:$port to review upcoming content.')" 2>&1 | Out-File -FilePath $LogFile -Encoding utf8 -Append
  }
  "story_reminder" {
    $storyEnabled = (& $Py -c "import sys; sys.path.insert(0, r'$Scripts'); from pathlib import Path; from content_policy import is_slot_enabled_by_policy; print('1' if is_slot_enabled_by_policy(Path(r'$Root'), '$today', '01_Story_0900', 'story')[0] else '0')").Trim()
    if ($storyEnabled -eq "1") {
      & $Py -c "import sys; sys.path.insert(0, r'$Scripts'); from pathlib import Path; from automation_core import notify; notify(Path(r'$Root'), 'manual_intervention', '09:00 Story Reminder', 'Post 01_Story_0900/01_question.png with native Quiz/Poll sticker, then confirm in Studio.')" 2>&1 | Out-File -FilePath $LogFile -Encoding utf8 -Append
    } else {
      $exitCode = 3
    }
  }
  "publish_carousel" {
    $polEff = (& $Py -c "import sys; sys.path.insert(0, r'$Scripts'); from pathlib import Path; from content_policy import is_policy_effective; print('1' if is_policy_effective(Path(r'$Root'), '$today') else '0')").Trim()
    if ($polEff -eq "1") {
      $wkPack = Get-ChildItem (Join-Path $Root "daily_content") -Directory -Filter "${today}_weekly_*" -ErrorAction SilentlyContinue | Select-Object -First 1
      if (-not $wkPack) {
        $exitCode = 3
      } else {
        & $Py (Join-Path $Scripts "instagram_publisher.py") publish-approved --date $wkPack.Name --slot 02_Carousel_1300 --max-delay-minutes 120 --live --confirm-publish 2>&1 | Out-File -FilePath $LogFile -Encoding utf8 -Append
        $exitCode = $LASTEXITCODE
      }
    } else {
      & $Py (Join-Path $Scripts "instagram_publisher.py") publish-approved --date $today --slot 02_Carousel_1300 --max-delay-minutes 120 --live --confirm-publish 2>&1 | Out-File -FilePath $LogFile -Encoding utf8 -Append
      $exitCode = $LASTEXITCODE
    }
  }
  "publish_reel" {
    & $Py (Join-Path $Scripts "instagram_publisher.py") publish-approved --date $today --slot 03_Reel_1930 --max-delay-minutes 120 --live --confirm-publish 2>&1 | Out-File -FilePath $LogFile -Encoding utf8 -Append
    $exitCode = $LASTEXITCODE
  }
  "publish_story_answer" {
    $ansEnabled = (& $Py -c "import sys; sys.path.insert(0, r'$Scripts'); from pathlib import Path; from content_policy import is_slot_enabled_by_policy; print('1' if is_slot_enabled_by_policy(Path(r'$Root'), '$today', '04_Story_2100', 'story')[0] else '0')").Trim()
    if ($ansEnabled -ne "1") {
      $exitCode = 3
    } else {
      & $Py (Join-Path $Scripts "instagram_publisher.py") publish-approved --date $today --slot 04_Story_2100 --max-delay-minutes 120 --live --confirm-publish 2>&1 | Out-File -FilePath $LogFile -Encoding utf8 -Append
      $exitCode = $LASTEXITCODE
    }
  }
  "analytics" {
    & $Py (Join-Path $Scripts "analytics_collector.py") collect 2>&1 | Out-File -FilePath $LogFile -Encoding utf8 -Append
    $exitCode = $LASTEXITCODE
    $dow = (Get-Date).DayOfWeek.ToString()
    if ($dow -eq "Friday" -or $dow -eq "Saturday") {
      & $Py (Join-Path $Scripts "weekly_carousel.py") --date $tomorrow 2>&1 | Out-File -FilePath $LogFile -Encoding utf8 -Append
    }
  }
  "weekly_report" {
    & $Py (Join-Path $Scripts "analytics_collector.py") weekly-report 2>&1 | Out-File -FilePath $LogFile -Encoding utf8 -Append
    $exitCode = $LASTEXITCODE
  }
}

$stampEnd = (Get-Date).ToString("o")
"[$stampEnd] END job=$Job exit=$exitCode" | Out-File -FilePath $LogFile -Encoding utf8 -Append
exit $exitCode
