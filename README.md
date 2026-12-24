# Channel Studio Engine

A portable, local-first educational Instagram content engine extracted from a working production channel. It runs independently on Windows via background Task Scheduler without requiring an AI IDE to remain open.

> **Safety default:** Fresh installations always start with **`paused: true`**, empty publication history/counters, and Windows Scheduled Tasks **disabled** until you explicitly verify your account, run dry runs, and activate automation.

---

## 1. What the Engine Does

- **Research & curriculum engine:** Structured curriculum progression (`curriculum_engine.py`), AI-assisted research via optional headless `agy` CLI with verified local `lesson_bank.json` fallback (`auto_daily_generator.py`).
- **Automated video & Carousel production:** HyperFrames + GSAP animated Reels, Character/topic-a-day Reels (`character_production.py`), and weekend revision Carousels (`weekly_carousel.py`, `social_renderer.py`).
- **Narration & QC:** Local Kokoro-82M English TTS + Edge TTS foreign-language pronunciation (`bilingual_tts.py`), Faster-Whisper audio verification (`audio_qc.py`), FFmpeg loudness normalization (`-15 LUFS`), and headless Chrome visual checks (`quality_check.py`).
- **Rolling 7-day buffer & Calendar-first mobile Studio:** Localhost-only Studio V3 (`approval_dashboard.py` + `studio_ui_v3.py`) for reviewing videos/slides, editing captions (auto-resets approval), approving, rejecting, regenerating, and manual **Publish Now**.
- **Safe Instagram publishing & analytics:** Direct Meta Graph API publisher (`instagram_publisher.py`) with private Cloudflare R2 temporary staging (`r2_media_host.py`, Cloudflared fallback), duplicate-publish protection, reconciliation (`ig_reconcile.py`), token expiry warnings (`meta_ig_check.py`), and real-data-only analytics (`analytics_collector.py`).
- **Background automation & recovery:** Uniquely prefixed Windows Scheduled Tasks, dashboard watchdog (`dashboard_watchdog.py`), daily backups, cross-process file locks, and pause/resume controls (`automation_core.py`, `mochi_cli.py`).

*(An example 2-Reels/day + Sat/Sun Carousel policy is provided in [examples/japanese-n5-channel/channel_config.example.json](examples/japanese-n5-channel/channel_config.example.json).)*

---

## 2. Hardware & Software Requirements

- **OS:** Windows 10/11 (64-bit) with PowerShell 5.1+
- **RAM / Disk:** 8 GB RAM minimum (16 GB recommended); 10+ GB free disk space
- **Required software:**
  - **Git** (`2.40+`)
  - **Python `3.12+`** (recommended installer: [`uv`](https://docs.astral.sh/uv/))
  - **Node.js `20+ LTS`** (`npm.cmd`)
  - **FFmpeg / FFprobe** on `PATH` (or `%LOCALAPPDATA%\Programs\ffmpeg\bin`)
  - **Google Chrome** (for headless rendering & visual QC)
- **Optional tools:**
  - **Cloudflare R2** private bucket (recommended temporary HTTPS media host for Carousels/covers/Stories)
  - **`cloudflared`** (fallback quick tunnel host)
  - **Tailscale** (private mobile HTTPS access to Studio — never expose Studio publicly)
  - **Antigravity CLI (`agy`)** (optional headless web research; falls back to `lesson_bank.json` when absent)
  - **Kokoro-82M** ONNX voice models (`kokoro-onnx` downloads/uses models on first narration run)

---

## 3. Clone the Repository

Keep your repository **private**:

```powershell
git clone <YOUR_PRIVATE_REPO_URL> C:\Users\<you>\Desktop\channel-studio-engine
cd C:\Users\<you>\Desktop\channel-studio-engine
```

---

## 4. Install Dependencies

Run the repeatable setup script (never enables live publishing or registers tasks):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1
```

Then run diagnostics:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\doctor.ps1
```

---

## 5. Configure a New Channel

Initialize an independent `channel_config.json` and empty history/state files (`paused: true`, counters at `1`):

```powershell
.\.venv\Scripts\python.exe mochi_studio_v2\scripts\channel_config.py init `
  --channel-id my_second_channel `
  --channel-name "My Second Channel" `
  --handle '@my_second_channel' `
  --expected-username my_second_channel `
  --niche "your_educational_niche" `
  --port 4790 `
  --task-prefix ChannelStudio_Second `
  --r2-bucket my-second-channel-media `
  --r2-staging-prefix second-channel-staging/
```

Each installation gets its own `channel_config.json`, histories, `daily_content/`, `logs/`, `backups/`, port, R2 staging prefix, and Windows Scheduled Task prefix. See [channel_config.example.json](channel_config.example.json).

---

## 6. Configure Meta Authorization Securely

1. Copy `.env.instagram.example` → `.env.instagram` (gitignored), **or** run the secure local installer:
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File mochi_studio_v2\scripts\setup_instagram_token.ps1
   ```
   *(If `Ctrl+V` doesn't paste into PowerShell's hidden prompt, use Right-Click, `-FromClipboard`, or `notepad .env.instagram`.)*
2. Verify account identity, permissions, publishing quota, Insights API, and expiry warnings (**read-only** — never prints secrets):
   ```powershell
   .\.venv\Scripts\python.exe mochi_studio_v2\scripts\meta_ig_check.py --expected-username <your_username> --save-status
   ```
3. Optional: fill `META_APP_ID` and `META_APP_SECRET` in `.env.instagram` to enable automatic 60-day long-lived exchange and exact expiry warnings in Studio.

---

## 7. Configure Cloudflare R2 (Recommended for Image Hosting)

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File mochi_studio_v2\scripts\setup_r2_credentials.ps1
```

Creates gitignored, ACL-locked `.env.r2` for a **private** bucket using `s3v4` presigned HTTPS GET URLs (`60 min` expiry, auto-delete inside `<your-staging-prefix>`). Never enable public bucket access.

---

## 8. Customize Branding, Curriculum & Voices

- **Branding & mascot:** `mochi_studio_v2/config/brand.json`, `mochi_studio_v2/components/mascot/`, `mochi_studio_v2/assets/characters/`
- **Fonts:** `mochi_studio_v2/assets/fonts/` (replace with your own licensed WOFF2 files)
- **Voices & loudness:** `mochi_studio_v2/config/voices.json`
- **Video template:** `compositions/template/`
- **Curriculum & lesson bank:** `mochi_studio_v2/config/curriculum/`, `mochi_studio_v2/config/character_curriculum.json`, `mochi_studio_v2/config/lesson_bank.json`
- **Content schedule & policy:** `channel_config.json` → `content_policy`, `buffer`, `windows_tasks`

---

## 9. Start & Access Studio

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\start-studio.ps1
```

Opens `http://127.0.0.1:<port>/` (localhost-only, CSRF-protected). Stop anytime with:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\stop.ps1
```

---

## 10. Generate Test Content

Generate an upcoming pack locally without publishing (starts `pending_approval`):

```powershell
.\.venv\Scripts\python.exe mochi_studio_v2\scripts\auto_daily_generator.py --date 2027-01-05
```

Test publishing safely with **dry run** (zero Instagram API writes):

```powershell
.\.venv\Scripts\python.exe mochi_studio_v2\scripts\instagram_publisher.py publish-approved --date 2027-01-05 --slot 03_Reel_1930 --dry-run
```

---

## 11. Review & Approve Content

Open Studio → **Calendar** → select a date:
- Preview video with audio & Carousel slides
- Review audio/visual QC badges and edit captions (editing resets approval)
- Approve individual items, approve a full date, reject, regenerate, or use **Publish Now** on eligible approved items.

---

## 12. Activate Scheduled Automation

1. First register this channel's uniquely prefixed tasks **DISABLED**:
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\register-tasks.ps1
   ```
2. After verifying `meta_ig_check.py`, `doctor.ps1`, and `--dry-run` publishing, **enable tasks**:
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\register-tasks.ps1 -Enable
   ```
3. Resume publishing in **Studio → Settings** (or via CLI):
   ```powershell
   .\.venv\Scripts\python.exe mochi_studio_v2\scripts\mochi_cli.py resume
   ```

The background tasks run via Windows Task Scheduler even when Antigravity / your editor is closed (the PC must stay powered on, signed in, and online).

---

## 13. Configure Private Mobile Access (Optional)

Use **Tailscale Serve** (private tailnet HTTPS only — **never** Tailscale Funnel on the dashboard port!):

```powershell
tailscale serve --bg http://127.0.0.1:<port>
```

Open `https://<your-machine>.<your-tailnet>.ts.net/` on your phone with Tailscale enabled.

---

## 14. Monitor Analytics

- Automatic collection runs daily (`22:00` local time) via `analytics_collector.py collect`.
- Weekly Markdown + JSON reports generate Sundays (`22:30`) in `weekly_reports/`.
- **Studio → Analytics** shows follower growth, views, reach, likes, comments, saves, shares, watch time / avg watch time, Character vs Regular Reel comparison, topic performance, and recommendations.
- Grant `instagram_manage_insights` to unlock Views, Reach, Saves, Shares, and Watch Time; unavailable metrics stay strictly `null` (never fabricated).

---

## 15. Troubleshooting

- Run `.\doctor.ps1` for dependencies/paths/config.
- Run `.\.venv\Scripts\python.exe mochi_studio_v2\scripts\mochi_cli.py show-failures` and inspect `logs\task_runner_YYYY-MM-DD.log` or `logs\dashboard.log`.
- Run `.\.venv\Scripts\python.exe mochi_studio_v2\scripts\meta_ig_check.py --expected-username <your_username> --save-status` for Meta auth errors (`subcode 33` = account/asset not bound to token; `code 10` = missing optional Insights scope).
- Never retry an uncertain Meta submission (`exit code 2` / `sync_pending`) until reconciled via `ig_reconcile.py`.

---

## 16. Pause, Update, Back Up, Recover & Uninstall

- **Pause / resume publishing:** `mochi_cli.py pause --reason "Maintenance"` / `mochi_cli.py resume`
- **Backup state & configs:** `mochi_cli.py backup` (saves to `backups/YYYY-MM-DD/`, 14-day retention; excludes `.env*` secrets)
- **Update code safely:** pause publishing → `git pull` → run `.\setup.ps1` → run offline tests (`.\.venv\Scripts\python.exe -m unittest discover -s mochi_studio_v2\scripts -p "test_*.py" -q`) → restart Studio (`.\stop.ps1; .\start-studio.ps1`)
- **Uninstall tasks (preserves ALL data):**
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File .\uninstall.ps1
  ```

---

## Testing

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s mochi_studio_v2\scripts -p "test_*.py" -q
```

All unit tests run strictly offline without calling live Meta APIs or spending credits.

## Licensing & Attribution

See [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) for font, KanjiVG (CC BY-SA 3.0), and dependency attributions.
