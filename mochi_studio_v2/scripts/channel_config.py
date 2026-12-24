#!/usr/bin/env python3
"""Channel-independent configuration loader & fresh-channel initializer.

Every Channel Studio Engine installation reads its identity, niche, schedule,
ports, R2 staging prefix, and Windows task prefix from `<root>/channel_config.json`
(or `CHANNEL_CONFIG_PATH`). When absent, safe fallback defaults keep all existing
offline regression tests working without requiring a live production config.
"""

from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ENGINE_ROOT = Path(__file__).resolve().parent.parent.parent
CONFIG_FILENAME = "channel_config.json"

DEFAULT_CHANNEL_CONFIG: dict[str, Any] = {
    "schema_version": "1.0",
    "channel_id": "example_channel",
    "channel_name": "Example Studio Channel",
    "instagram_handle": "@example_channel",
    "expected_instagram_username": "",
    "niche": "educational_short_form",
    "timezone": "Asia/Kolkata",
    "languages": {
        "primary": "en",
        "teaching": "ja",
    },
    "voices": {
        "primary_engine": "kokoro",
        "primary_voice": "af_heart",
        "teaching_engine": "edge",
        "teaching_voice": "ja-JP-NanamiNeural",
        "teaching_rate": "-8%",
    },
    "branding": {
        "brand_config": "mochi_studio_v2/config/brand.json",
        "mascot_rig": "mochi_studio_v2/components/mascot/mochi.js",
        "mascot_poses_dir": "mochi_studio_v2/assets/characters/mochi/poses",
        "fonts_dir": "mochi_studio_v2/assets/fonts",
        "video_template_dir": "compositions/template",
    },
    "curriculum": {
        "active_levels": ["foundation", "n5"],
        "curriculum_dir": "mochi_studio_v2/config/curriculum",
        "character_curriculum": "mochi_studio_v2/config/character_curriculum.json",
        "lesson_bank": "mochi_studio_v2/config/lesson_bank.json",
    },
    "research": {
        "provider": "agy_cli_with_lesson_bank_fallback",
        "enabled": True,
    },
    "content_policy": {
        "character_reels": {"enabled": False, "frequency": "daily", "time_ist": "10:30", "slot_id": "05_Character_Reel_1030"},
        "regular_reels": {"enabled": True, "frequency": "daily", "time_ist": "19:30", "slot_id": "03_Reel_1930"},
        "carousels": {"enabled": True, "weekdays": ["Saturday", "Sunday"], "time_ist": "13:00", "slot_id": "02_Carousel_1300"},
        "question_stories": {"enabled": False, "slot_id": "01_Story_0900"},
        "answer_stories": {"enabled": False, "slot_id": "04_Story_2100"},
    },
    "buffer": {
        "rolling_enabled": True,
        "target_days": 7,
        "replenish_threshold": 2,
        "min_free_disk_gb": 5.0,
    },
    "studio": {
        "host": "127.0.0.1",
        "port": 4788,
        "remote_hostname": "",
    },
    "data_dir": ".",
    "media_host": {
        "provider": "r2",
        "fallback": "cloudflare",
        "r2_bucket": "mochiteaches-media",
        "r2_staging_prefix": "mochiteaches-staging/",
    },
    "windows_tasks": {
        "prefix": "ChannelStudio",
        "generate_time": "06:00",
        "notify_time": "08:00",
        "character_reel_time": "10:30",
        "carousel_time": "13:00",
        "reel_time": "19:30",
        "analytics_time": "22:00",
        "weekly_report_day": "Sunday",
        "weekly_report_time": "22:30",
    },
    "safety": {
        "auto_publish_enabled": False,
        "require_human_approval": True,
    },
}


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def _config_path(root: Path | None = None) -> Path:
    env_p = os.environ.get("CHANNEL_CONFIG_PATH")
    if env_p:
        return Path(env_p)
    return (root or ENGINE_ROOT) / CONFIG_FILENAME


def load_channel_config(root: Path | None = None) -> dict[str, Any]:
    p = _config_path(root)
    if p.is_file():
        try:
            loaded = json.loads(p.read_text(encoding="utf-8-sig"))
            if isinstance(loaded, dict):
                return _deep_merge(DEFAULT_CHANNEL_CONFIG, loaded)
        except Exception:
            pass
    return dict(DEFAULT_CHANNEL_CONFIG)


def _has_config_file(root: Path | None = None) -> bool:
    return _config_path(root).is_file()


def get_channel_id(root: Path | None = None) -> str:
    return str(load_channel_config(root).get("channel_id") or "example_channel")


def get_brand_name(root: Path | None = None) -> str:
    return str(load_channel_config(root).get("channel_name") or "Channel Studio")


def get_instagram_handle(root: Path | None = None, default: str = "@mochiteaches") -> str:
    if not _has_config_file(root):
        return os.environ.get("CHANNEL_HANDLE") or default
    h = str(load_channel_config(root).get("instagram_handle") or default).strip()
    return h if h.startswith("@") else f"@{h}"


def get_expected_username(root: Path | None = None) -> str:
    cfg = load_channel_config(root)
    return str(cfg.get("expected_instagram_username") or cfg.get("instagram_handle") or "").strip().lstrip("@")


def get_timezone_name(root: Path | None = None) -> str:
    return str(os.environ.get("CHANNEL_TIMEZONE") or load_channel_config(root).get("timezone") or "Asia/Kolkata")


def get_dashboard_port(root: Path | None = None, default: int = 4788) -> int:
    env_port = os.environ.get("STUDIO_PORT") or os.environ.get("DASHBOARD_PORT")
    if env_port and env_port.isdigit():
        return int(env_port)
    if not _has_config_file(root):
        return default
    try:
        return int((load_channel_config(root).get("studio") or {}).get("port") or default)
    except Exception:
        return default


def get_task_prefix(root: Path | None = None, default: str = "MochiTeaches") -> str:
    env_pref = os.environ.get("CHANNEL_TASK_PREFIX")
    if env_pref:
        return re.sub(r"[^A-Za-z0-9_-]", "", env_pref) or default
    if not _has_config_file(root):
        return default
    raw = str((load_channel_config(root).get("windows_tasks") or {}).get("prefix") or default)
    return re.sub(r"[^A-Za-z0-9_-]", "", raw) or default


def get_r2_bucket(root: Path | None = None, default: str = "mochiteaches-media") -> str:
    env_b = os.environ.get("R2_BUCKET")
    if env_b:
        return env_b.strip()
    if not _has_config_file(root):
        return default
    return str((load_channel_config(root).get("media_host") or {}).get("r2_bucket") or default).strip()


def get_r2_staging_prefix(root: Path | None = None, default: str = "mochiteaches-staging/") -> str:
    env_p = os.environ.get("R2_STAGING_PREFIX")
    if env_p:
        p = env_p.strip().lstrip("/")
        return p if p.endswith("/") else p + "/"
    if not _has_config_file(root):
        return default
    p = str((load_channel_config(root).get("media_host") or {}).get("r2_staging_prefix") or default).strip().lstrip("/")
    return p if p.endswith("/") else p + "/"


def init_fresh_channel(
    root: Path,
    *,
    channel_id: str,
    channel_name: str,
    instagram_handle: str,
    expected_username: str = "",
    niche: str = "educational_short_form",
    port: int = 4790,
    task_prefix: str | None = None,
    timezone_name: str = "Asia/Kolkata",
    r2_bucket: str = "",
    r2_staging_prefix: str | None = None,
    buffer_days: int = 7,
    enable_character_reels: bool = False,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Initialize a clean, independent channel data directory with empty history & publishing paused."""
    safe_id = re.sub(r"[^a-z0-9_-]", "_", channel_id.strip().lower()).strip("_") or "channel"
    pref = re.sub(r"[^A-Za-z0-9_-]", "", task_prefix or f"ChannelStudio_{safe_id}")
    handle = instagram_handle.strip() if instagram_handle.strip().startswith("@") else f"@{instagram_handle.strip()}"
    staging = (r2_staging_prefix or f"{safe_id}-staging/").lstrip("/")
    if not staging.endswith("/"):
        staging += "/"

    root.mkdir(parents=True, exist_ok=True)
    for sub in ("daily_content", "logs", "backups", "weekly_reports", "output", "mochi_studio_v2/episodes"):
        (root / sub).mkdir(parents=True, exist_ok=True)

    now_iso = datetime.now(timezone(timedelta(hours=5, minutes=30))).isoformat(timespec="seconds")
    cfg = _deep_merge(DEFAULT_CHANNEL_CONFIG, {
        "channel_id": safe_id,
        "channel_name": channel_name.strip(),
        "instagram_handle": handle,
        "expected_instagram_username": (expected_username or handle).strip().lstrip("@"),
        "niche": niche.strip(),
        "timezone": timezone_name.strip(),
        "studio": {"host": "127.0.0.1", "port": int(port), "remote_hostname": ""},
        "media_host": {
            "provider": "r2",
            "fallback": "cloudflare",
            "r2_bucket": r2_bucket.strip(),
            "r2_staging_prefix": staging,
        },
        "buffer": {"rolling_enabled": True, "target_days": int(buffer_days), "replenish_threshold": 2, "min_free_disk_gb": 5.0},
        "windows_tasks": {"prefix": pref},
        "content_policy": {
            "character_reels": {"enabled": bool(enable_character_reels), "frequency": "daily", "time_ist": "10:30", "slot_id": "05_Character_Reel_1030"},
        },
        "safety": {"auto_publish_enabled": False, "require_human_approval": True},
        "initialized_at": now_iso,
    })

    def _write_if_needed(name: str, obj: dict[str, Any]) -> bool:
        p = root / name
        if p.exists() and not overwrite:
            return False
        p.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return True

    written: list[str] = []
    if _write_if_needed(CONFIG_FILENAME, cfg):
        written.append(CONFIG_FILENAME)

    empty_states: dict[str, dict[str, Any]] = {
        "episode_history.json": {"channel_id": safe_id, "brand": channel_name, "handle": handle, "timezone": timezone_name, "next_episode_number": 1, "episodes": []},
        "character_history.json": {"channel_id": safe_id, "brand": channel_name, "handle": handle, "timezone": timezone_name, "next_character_number": 1, "episodes": []},
        "character_review_state.json": {"items": {}},
        "carousel_history.json": {"channel_id": safe_id, "handle": handle, "timezone": timezone_name, "carousels": []},
        "story_history.json": {"channel_id": safe_id, "handle": handle, "timezone": timezone_name, "stories": []},
        "analytics_history.json": {"channel_id": safe_id, "brand": channel_name, "handle": handle, "timezone": timezone_name, "minimum_samples_for_trend": 3, "records": [], "snapshots": [], "account_snapshots": [], "media_latest": {}, "insights_permission_granted": False, "missing_permissions": ["instagram_manage_insights"]},
        "content_calendar.json": {"channel_id": safe_id, "timezone": timezone_name, "daily_packs": [], "weekly_quizzes": [], "category_targets": {}},
        "revision_queue.json": {"channel_id": safe_id, "timezone": timezone_name, "items": []},
        "publishing_log.json": {"channel_id": safe_id, "slots": {}, "records": []},
        "automation_state.json": {
            "channel_id": safe_id,
            "paused": True,
            "pause_reason": "Fresh installation — complete account verification, dry run, and explicit activation first.",
            "last_health_check": None,
            "last_backup_date": None,
            "last_analytics_at": None,
            "last_generation_date": None,
            "buffer": {"enabled": True, "target_days": int(buffer_days), "replenish_threshold": 2, "generation_paused": False, "generation_pause_reason": None, "ai_cooldown_minutes": 120, "ai_cooldown_until": None, "last_ai_error": None, "last_ai_error_at": None, "min_free_disk_gb": 5.0},
            "character_series": {"enabled": bool(enable_character_reels), "series_id": "character_daily", "slot_id": "05_Character_Reel_1030", "schedule_time_ist": "10:30", "episode_prefix": "CH"},
            "content_policy": {
                "schema_version": "1.0",
                "active_curriculum": {"levels": list(cfg["curriculum"]["active_levels"]), "future_level_activation_requires_approval": True},
                "content_strategy": dict(cfg["content_policy"], buffer={"rolling_enabled": True, "target_days": int(buffer_days)}),
            },
        },
    }
    for fname, data in empty_states.items():
        if _write_if_needed(fname, data):
            written.append(fname)

    return {
        "ok": True,
        "root": str(root),
        "channel_id": safe_id,
        "task_prefix": pref,
        "dashboard_port": int(port),
        "publishing_paused": True,
        "files_created": written,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Channel Studio Engine config helper")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("show")
    sp_i = sub.add_parser("init")
    sp_i.add_argument("--root", default=str(ENGINE_ROOT))
    sp_i.add_argument("--channel-id", required=True)
    sp_i.add_argument("--channel-name", required=True)
    sp_i.add_argument("--handle", required=True)
    sp_i.add_argument("--expected-username", default="")
    sp_i.add_argument("--niche", default="educational_short_form")
    sp_i.add_argument("--port", type=int, default=4790)
    sp_i.add_argument("--task-prefix", default=None)
    sp_i.add_argument("--timezone", default="Asia/Kolkata")
    sp_i.add_argument("--r2-bucket", default="")
    sp_i.add_argument("--r2-staging-prefix", default=None)
    sp_i.add_argument("--buffer-days", type=int, default=7)
    sp_i.add_argument("--enable-character-reels", action="store_true")
    sp_i.add_argument("--overwrite", action="store_true")
    args = ap.parse_args()

    if args.cmd == "show":
        print(json.dumps(load_channel_config(), indent=2, ensure_ascii=False))
    else:
        res = init_fresh_channel(
            Path(args.root).resolve(),
            channel_id=args.channel_id,
            channel_name=args.channel_name,
            instagram_handle=args.handle,
            expected_username=args.expected_username,
            niche=args.niche,
            port=args.port,
            task_prefix=args.task_prefix,
            timezone_name=args.timezone,
            r2_bucket=args.r2_bucket,
            r2_staging_prefix=args.r2_staging_prefix,
            buffer_days=args.buffer_days,
            enable_character_reels=args.enable_character_reels,
            overwrite=args.overwrite,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
