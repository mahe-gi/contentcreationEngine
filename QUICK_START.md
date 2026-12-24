# Quick Start — Second Windows Computer

Follow these steps to install **Channel Studio Engine** cleanly on another Windows PC without touching any other channel.

## 1. Prerequisites
Install: **Git**, **Python 3.12+** (or [`uv`](https://docs.astral.sh/uv/)), **Node.js 20+ LTS**, **FFmpeg**, and **Google Chrome**.

## 2. Clone & Install
```powershell
git clone <YOUR_PRIVATE_REPO_URL> C:\Users\<you>\Desktop\channel-studio-engine
cd C:\Users\<you>\Desktop\channel-studio-engine
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1
```

## 3. Initialize Your New Channel (Isolated State, Port & Tasks)
```powershell
.\.venv\Scripts\python.exe mochi_studio_v2\scripts\channel_config.py init `
  --channel-id second_channel `
  --channel-name "Second Channel" `
  --handle '@second_channel' `
  --expected-username second_channel `
  --niche "your_niche" `
  --port 4790 `
  --task-prefix ChannelStudio_Second `
  --r2-bucket second-channel-media `
  --r2-staging-prefix second-channel-staging/
```

## 4. Check Environment & Start Studio
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\doctor.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\start-studio.ps1
```
Open `http://127.0.0.1:4790/`. Publishing starts **paused** for safety.

## 5. Connect Credentials (When Ready to Publish)
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File mochi_studio_v2\scripts\setup_instagram_token.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File mochi_studio_v2\scripts\setup_r2_credentials.ps1
.\.venv\Scripts\python.exe mochi_studio_v2\scripts\meta_ig_check.py --expected-username second_channel --save-status
```

## 6. Test, Then Activate Automation
```powershell
# Run offline regression tests
.\.venv\Scripts\python.exe -m unittest discover -s mochi_studio_v2\scripts -p "test_*.py" -q

# Register tasks DISABLED first
powershell -NoProfile -ExecutionPolicy Bypass -File .\register-tasks.ps1

# Once dry-run & auth pass, enable tasks and unpause publishing
powershell -NoProfile -ExecutionPolicy Bypass -File .\register-tasks.ps1 -Enable
.\.venv\Scripts\python.exe mochi_studio_v2\scripts\mochi_cli.py resume
```

## Stop / Remove Tasks (Data Preserved)
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\stop.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\uninstall.ps1
```
