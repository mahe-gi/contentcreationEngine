#!/usr/bin/env python3
"""Lightweight Local Approval Dashboard for MochiTeaches (127.0.0.1:4788 only).

Security guarantees:
- Binds strictly to 127.0.0.1 (never public / 0.0.0.0).
- Every mutating POST requires per-session CSRF token in `X-Mochi-Token` header
  AND localhost Origin/Host validation.
- Never reads or exposes .env.instagram, tokens, or secrets.
- Editing a caption or pinned comment automatically INVALIDATES approval for
  that slot and its parent pack, forcing fresh human review before publishing.
- Supports HTTP Range requests so MP4 Reel previews play smoothly in browsers.
"""

from __future__ import annotations

import argparse
import html
import http.server
import importlib.util
import json
import mimetypes
import os
import re
import secrets
import shutil
import subprocess
import time
import urllib.parse
from datetime import timedelta
from pathlib import Path
from typing import Any

from audio_qc import check_pack_audio_qc_valid
from automation_core import (
    DEFAULT_ROOT,
    atomic_write_json,
    confirm_question_story_posted,
    load_automation_state,
    load_json_safe,
    log_event,
    now_ist,
    process_lock,
    set_automation_paused,
    today_ist_iso,
)
from ig_reconcile import RECON_REL_PATH, detect_revision_conflicts, reconcile_instagram
from content_buffer import (
    clear_ai_cooldown,
    compute_buffer_status,
    get_buffer_config,
    preview_buffer_plan,
    set_generation_paused,
    start_buffer_job_async,
    update_buffer_config,
)
from studio_ui import render_studio_html
from studio_ui_v3 import render_studio_v3_html
from character_generator import compute_character_progress
from character_review import (
    ALLOWED_EXTS as CHAR_ALLOWED_EXTS,
    apply_character_review_action,
    get_batch_dir as get_char_batch_dir,
    list_character_review_items,
)
from publish_now import (
    check_publish_now_eligibility,
    clear_publish_job_state,
    load_publish_job_state,
    start_publish_now_async,
)

from channel_config import (
    get_dashboard_port as _cfg_dashboard_port,
    get_instagram_handle as _cfg_ig_handle,
    get_task_prefix as _cfg_task_prefix,
)

DEFAULT_PORT = _cfg_dashboard_port(DEFAULT_ROOT)
_TASKS_CACHE: dict[str, Any] = {"ts": 0.0, "tasks": []}
_TS_HOST_CACHE: dict[str, Any] = {"ts": 0.0, "host": None}


def _get_exact_tailscale_dns(max_age_s: float = 60.0) -> str | None:
    """Return this machine's exact Tailscale MagicDNS hostname (no wildcards)."""
    now_t = time.time()
    if now_t - _TS_HOST_CACHE["ts"] < max_age_s:
        return _TS_HOST_CACHE["host"]
    ts_exe = shutil.which("tailscale") or r"C:\Program Files\Tailscale\tailscale.exe"
    host: str | None = None
    if os.name == "nt" and Path(ts_exe).is_file():
        try:
            proc = subprocess.run(
                [ts_exe, "status", "--json"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=4,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if proc.returncode == 0 and proc.stdout.strip():
                st = json.loads(proc.stdout)
                if st.get("BackendState") == "Running":
                    dns = str(((st.get("Self") or {}).get("DNSName") or "")).rstrip(".").lower()
                    if dns.endswith(".ts.net") and " " not in dns:
                        host = dns
        except Exception:
            host = _TS_HOST_CACHE["host"]
    _TS_HOST_CACHE["ts"] = now_t
    _TS_HOST_CACHE["host"] = host
    return host


def _parse_story_info(raw_text: str) -> dict[str, str]:
    info: dict[str, str] = {}
    if not raw_text:
        return info
    patterns = {
        "sticker_type": r"Suggested Sticker:\s*(.+)",
        "question": r"Exact Question:\s*(.+)",
        "options": r"Answer Options:\s*(.+)",
        "answer": r"Correct Answer:\s*(.+)",
        "explanation": r"Explanation:\s*(.+)",
    }
    for key, pat in patterns.items():
        m = re.search(pat, raw_text, re.IGNORECASE)
        if m:
            info[key] = m.group(1).strip()
    return info


def _read_reel_duration(pack_dir: Path) -> float | None:
    for rel in ("audio_qc_report.json", "03_Reel_1930/audio_qc_report.json"):
        p = pack_dir / rel
        if p.is_file():
            try:
                d = load_json_safe(p)
                if d.get("duration_s") is not None:
                    return float(d["duration_s"])
            except Exception:
                pass
    for rel in ("qc_report.json", "03_Reel_1930/qc_report.json"):
        p = pack_dir / rel
        if p.is_file():
            try:
                d = load_json_safe(p)
                rc = d.get("reel_qc") or {}
                if rc.get("duration_s") is not None:
                    return float(rc["duration_s"])
                if d.get("duration_s") is not None:
                    return float(d["duration_s"])
            except Exception:
                pass
    return None


def _get_scheduled_tasks_cached(root: Path, max_age_s: float = 30.0) -> list[dict[str, Any]]:
    # Only query host Windows Task Scheduler when serving the real production root.
    if root.resolve() != DEFAULT_ROOT.resolve() or os.name != "nt":
        return []
    now_t = time.time()
    if now_t - _TASKS_CACHE["ts"] < max_age_s and _TASKS_CACHE["tasks"]:
        return _TASKS_CACHE["tasks"]
    pref = _cfg_task_prefix(root)
    ps = (
        f"$tasks = Get-ScheduledTask -TaskName '{pref}_*' -ErrorAction SilentlyContinue | Sort-Object TaskName; "
        "$out = foreach ($t in $tasks) { "
        "$i = Get-ScheduledTaskInfo -TaskName $t.TaskName -ErrorAction SilentlyContinue; "
        "[pscustomobject]@{ "
        "name=$t.TaskName; "
        "enabled=($t.State -ne 'Disabled'); "
        "state=[string]$t.State; "
        "next_run_iso=if($i -and $i.NextRunTime -and $i.NextRunTime.Year -gt 2000){$i.NextRunTime.ToString('o')}else{$null}; "
        "last_run_iso=if($i -and $i.LastRunTime -and $i.LastRunTime.Year -gt 2000){$i.LastRunTime.ToString('o')}else{$null}; "
        "last_result=if($i){$i.LastTaskResult}else{$null} "
        "} }; "
        "$out | ConvertTo-Json -Compress"
    )
    try:
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", ps],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if proc.returncode == 0 and proc.stdout.strip():
            parsed = json.loads(proc.stdout.strip())
            tasks = parsed if isinstance(parsed, list) else [parsed]
            _TASKS_CACHE["ts"] = now_t
            _TASKS_CACHE["tasks"] = tasks
            return tasks
    except Exception:
        pass
    return _TASKS_CACHE["tasks"]


def _match_task_for_slot(tasks: list[dict[str, Any]], sched_date: str, slot_id: str) -> dict[str, Any] | None:
    if not tasks:
        return None
    by_name = {t["name"]: t for t in tasks}
    pref = _cfg_task_prefix(root)
    candidates: list[tuple[str, str]] = []
    if slot_id == "02_Carousel_1300":
        candidates.append((f"{pref}_Daily_1300_Carousel", "Daily Carousel Task"))
    elif slot_id == "03_Reel_1930":
        candidates.append((f"{pref}_Daily_1930_Reel", "Daily Reel Task"))
    elif slot_id == "05_Character_Reel_1030":
        candidates.append((f"{pref}_Daily_1030_Character_Reel", "Daily Character Reel Task"))
    elif slot_id == "04_Story_2100":
        candidates.append((f"{pref}_Daily_2100_Story_Answer", "Daily Answer Story Task"))
    for tname, label in candidates:
        t = by_name.get(tname)
        if t and t.get("enabled"):
            return {"name": tname, "short_name": label, "enabled": True, "next_run_iso": t.get("next_run_iso")}
    return None


def _env_has_keys(root: Path, keys: list[str]) -> dict[str, bool]:
    """Check key PRESENCE only; NEVER return secret values."""
    found = {k: False for k in keys}
    env_path = root / ".env.instagram"
    if not env_path.is_file():
        return found
    try:
        for line in env_path.read_text(encoding="utf-8", errors="replace").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            k = k.strip()
            if k in found and v.strip():
                found[k] = True
    except Exception:
        pass
    return found


def _tail_redacted_logs(path: Path, limit: int = 40) -> list[str]:
    if not path.is_file():
        return []
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()[-limit:]
    except Exception:
        return []
    redacted = []
    for ln in lines:
        ln = re.sub(r"(EAA[A-Za-z0-9_-]{12,}|IGAA[A-Za-z0-9_-]{12,})", "[REDACTED_TOKEN]", ln)
        ln = re.sub(r"(access_token|app_secret|META_APP_SECRET|R2_SECRET_ACCESS_KEY|R2_ACCESS_KEY_ID|X-Amz-Signature|X-Amz-Credential|X-Amz-Security-Token)=[^\s&]+", r"\1=[REDACTED]", ln, flags=re.IGNORECASE)
        redacted.append(ln)
    return redacted


def _list_packs(
    root: Path,
    ep_titles: dict[str, str],
    pub_by_key: dict[str, dict[str, Any]],
    tasks: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    daily = root / "daily_content"
    if not daily.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for mf_path in sorted(daily.glob("*/manifest.json")):
        pack_id = mf_path.parent.name
        mf = load_json_safe(mf_path)
        sched_date = mf.get("scheduled_date", mf.get("date", pack_id))
        reel_dur = _read_reel_duration(mf_path.parent)
        # Fallback story_instructions.txt for answer Story explanation
        shared_story_txt = ""
        si_file = mf_path.parent / "01_Story_0900" / "story_instructions.txt"
        if si_file.is_file():
            try:
                shared_story_txt = si_file.read_text(encoding="utf-8", errors="replace")
            except Exception:
                pass
        slots = []
        for s in mf.get("slots", []):
            aqc_ok, aqc_msg = check_pack_audio_qc_valid(mf_path.parent, s)
            media_items = []
            for rel in s.get("media_paths", []):
                fp = mf_path.parent / rel
                media_items.append({
                    "rel": rel,
                    "name": Path(rel).name,
                    "exists": fp.is_file(),
                    "is_video": fp.suffix.lower() == ".mp4",
                    "url": f"/media/{urllib.parse.quote(pack_id)}/{urllib.parse.quote(rel)}",
                })
            ep_id = s.get("episode_id")
            slot_key = s.get("slot_key") or f"{pack_id}|{s['slot_id']}|{ep_id or ''}|{s['content_type']}"
            pub_rec = pub_by_key.get(slot_key)
            raw_si = s.get("sticker_instructions") or shared_story_txt
            pn_elig = check_publish_now_eligibility(root, pack_id, s["slot_id"])
            slot_disp_title = s.get("display_title") or None
            if s["content_type"] == "carousel":
                cap_p = mf_path.parent / s["slot_id"] / "caption.txt"
                if cap_p.is_file():
                    try:
                        first_l = cap_p.read_text(encoding="utf-8", errors="replace").splitlines()[0].strip()
                        m_r = re.search(r"Daily Japanese review:\s*([^\(\n]+?)\s*\([^)]+\)", first_l)
                        m_s = re.search(r"sneak peek at\s*(EP\d{3}):\s*([^!🦊\n]+)", first_l, re.I)
                        if m_r and m_s:
                            slot_disp_title = f"Review: {m_r.group(1).strip()} + {m_s.group(2).strip()} Preview"
                        elif m_r:
                            slot_disp_title = f"Review: {m_r.group(1).strip()}"
                    except Exception:
                        pass
            slots.append({
                "display_title": slot_disp_title,
                "slot_id": s["slot_id"],
                "slot_key": slot_key,
                "content_type": s["content_type"],
                "episode_id": ep_id,
                "episode_title": ep_titles.get(ep_id or "", ""),
                "scheduled_time_ist": s.get("scheduled_time_ist"),
                "scheduled_at_iso": s.get("scheduled_at_iso"),
                "approval_status": s.get("approval_status", "pending_approval"),
                "publishing_status": s.get("publishing_status", "not_published"),
                "published_confirmed": bool(s.get("published_confirmed")),
                "published_at_ist": s.get("published_at_ist") or (pub_rec.get("published_at_ist") if pub_rec else None),
                "last_publish_status": (pub_rec or {}).get("status") if not s.get("published_confirmed") else "published",
                "last_publish_error": (str((pub_rec or {}).get("error") or "")[:140] or None) if (pub_rec and pub_rec.get("status") in ("failed", "uncertain_manual_check_required")) else None,
                "sync_pending": bool((pub_rec or {}).get("sync_pending")),
                "paired_question_confirmed": bool(mf.get("paired_question_confirmed")),
                "requires_manual_sticker": bool(s.get("requires_manual_sticker")),
                "publish_now_supported": bool(pn_elig.get("supported")),
                "publish_now_eligible": bool(pn_elig.get("eligible")),
                "publish_now_blocked_reason": pn_elig.get("reason"),
                "publish_now_requires_reconciliation": bool(pn_elig.get("requires_reconciliation")),
                "publish_trigger": s.get("publish_trigger") or (pub_rec or {}).get("publish_trigger"),
                "sticker_instructions": s.get("sticker_instructions", ""),
                "story_info": _parse_story_info(raw_si) if s["content_type"] == "story" else {},
                "caption": s.get("caption", ""),
                "pinned_comment": s.get("pinned_comment", ""),
                "permalink": s.get("permalink") or (pub_rec.get("permalink") if pub_rec else None),
                "ig_media_id": s.get("ig_media_id") or (pub_rec.get("ig_media_id") if pub_rec else None),
                "duration_s": reel_dur if s["content_type"] == "reel" else None,
                "audio_qc_ok": aqc_ok,
                "audio_qc_message": aqc_msg,
                "series_id": s.get("series_id") or mf.get("series_id"),
                "character": s.get("character"),
                "script_type": s.get("script_type"),
                "reading_display": s.get("reading_display"),
                "example_word": s.get("example_word"),
                "example_meaning": s.get("example_meaning"),
                "stroke_count": s.get("stroke_count"),
                "origin_badge": s.get("origin_badge"),
                "pronunciation_note": s.get("pronunciation_note"),
                "requires_human_pronunciation_review": bool(s.get("requires_human_pronunciation_review")),
                "human_review_flags": s.get("human_review_flags") or [],
                "pronunciation_confirmed": bool(s.get("pronunciation_confirmed")),
                "video_qc_passed": s.get("video_qc_passed"),
                "overflow_issues": s.get("overflow_issues"),
                "held_by_policy": bool(s.get("held_by_policy")),
                "held_reason": s.get("held_reason"),
                "is_weekly_revision": bool(mf.get("is_weekly_revision") or s.get("is_weekly_revision")),
                "revision_type": s.get("revision_type") or mf.get("revision_type"),
                "scheduled_task": None if s.get("published_confirmed") else _match_task_for_slot(tasks, sched_date, s["slot_id"]),
                "media": media_items,
            })
        out.append({
            "pack_id": pack_id,
            "date": mf.get("date", pack_id),
            "scheduled_date": sched_date,
            "supplemental": bool(mf.get("supplemental")),
            "paired_question_confirmed": bool(mf.get("paired_question_confirmed")),
            "approval_status": mf.get("approval_status", "pending_approval"),
            "publishing_status": mf.get("publishing_status", "not_published"),
            "approved_at": mf.get("approved_at"),
            "preview_url": f"/media/{urllib.parse.quote(pack_id)}/daily_preview.jpg" if (mf_path.parent / "daily_preview.jpg").is_file() else None,
            "slots": slots,
        })
    return out


def _recent_jsonl(path: Path, limit: int = 12) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    items = []
    for ln in reversed(lines[-limit:]):
        try:
            items.append(json.loads(ln))
        except Exception:
            continue
    return items


def _detect_agy_cli() -> bool:
    if shutil.which("agy"):
        return True
    local = os.environ.get("LOCALAPPDATA") or ""
    if local and (Path(local) / "agy" / "bin" / "agy.exe").is_file():
        return True
    return False


def _detect_chrome() -> bool:
    if shutil.which("chrome") or shutil.which("google-chrome"):
        return True
    for p in (
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ):
        if Path(p).is_file():
            return True
    return False


def _detect_ffmpeg() -> bool:
    if shutil.which("ffmpeg"):
        return True
    win_links = Path(os.environ.get("LOCALAPPDATA") or "") / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe"
    return win_links.is_file()


def _detect_cloudflared() -> bool:
    if shutil.which("cloudflared"):
        return True
    for p in (
        r"C:\Program Files (x86)\cloudflared\cloudflared.exe",
        r"C:\Program Files\cloudflared\cloudflared.exe",
    ):
        if Path(p).is_file():
            return True
    return False


def _safe_load(root: Path, filename: str, default: Any) -> Any:
    p = root / filename
    if not p.is_file():
        return default
    try:
        return load_json_safe(p)
    except Exception:
        return default


def _find_episode_thumb(root: Path, slug: str | None) -> str | None:
    if not slug:
        return None
    ep_dir = root / "mochi_studio_v2" / "episodes" / slug
    if not ep_dir.is_dir():
        return None
    for pat in ("output/*cover*.png", "output/thumbnail_clean*.png", "social_content/carousel/01_cover.png"):
        hits = sorted(ep_dir.glob(pat))
        if hits:
            rel = hits[0].relative_to(root / "mochi_studio_v2" / "episodes").as_posix()
            return f"/assets/episode-media/{urllib.parse.quote(rel)}"
    return None


def _find_dir_thumb(root: Path, rel_dir: str | None, preferred: tuple[str, ...]) -> str | None:
    if not rel_dir:
        return None
    p = root / rel_dir
    if not p.is_dir():
        return None
    for pat in preferred:
        hits = sorted(p.glob(pat))
        if hits:
            fp = hits[0]
            daily_root = root / "daily_content"
            ep_root = root / "mochi_studio_v2" / "episodes"
            try:
                r = fp.relative_to(daily_root).as_posix()
                return f"/media/{urllib.parse.quote(r)}"
            except ValueError:
                pass
            try:
                r = fp.relative_to(ep_root).as_posix()
                return f"/assets/episode-media/{urllib.parse.quote(r)}"
            except ValueError:
                pass
    return None


def _build_unified_catalog(
    root: Path,
    today: str,
    tomorrow: str,
    packs: list[dict[str, Any]],
    episodes: list[dict[str, Any]],
    carousels: list[dict[str, Any]],
    stories: list[dict[str, Any]],
    pub_records: list[dict[str, Any]],
    recon: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any], list[dict[str, Any]]]:
    """Compute unified human-readable status rows, factual counts, and 7-day plan.

    Strictly read-only: NEVER mutates history or auto-marks uncertain matches.
    """
    suspected = recon.get("suspected_local_matches") or {}
    ig_media = recon.get("instagram_media") or []
    ig_by_id = {str(m.get("ig_media_id") or ""): m for m in ig_media}
    pub_by_ep_fmt: dict[tuple[str, str], dict[str, Any]] = {}
    pub_by_slot_key: dict[str, dict[str, Any]] = {}
    for r in pub_records:
        sk = str(r.get("slot_key") or "")
        if sk:
            pub_by_slot_key[sk] = r
        m = re.search(r"(EP\d{3}(?:-EP\d{3})?)", sk)
        if m:
            pub_by_ep_fmt[(m.group(1), str(r.get("content_type") or "").lower())] = r

    # Active pack slots indexed strictly by (pack_id, slot_id) FIRST, then (scheduled_date, content_type),
    # and ONLY finally by (episode_id, content_type) so multi-day revisions of the same EP never collide!
    slot_by_pack_id: dict[tuple[str, str], dict[str, Any]] = {}
    slot_by_date_fmt: dict[tuple[str, str], dict[str, Any]] = {}
    active_by_ep_fmt: dict[tuple[str, str], dict[str, Any]] = {}
    for p in packs:
        sched_d = p.get("scheduled_date")
        p["slots"] = sorted(
            p.get("slots", []),
            key=lambda x: (str(x.get("scheduled_time_ist") or "99:99"), str(x.get("slot_id") or "")),
        )
        for s in p.get("slots", []):
            ep_id = str(s.get("episode_id") or "")
            ct = str(s.get("content_type") or "")
            sid = str(s.get("slot_id") or "")
            entry = {**s, "pack_id": p["pack_id"], "scheduled_date": sched_d, "is_supplemental": p.get("supplemental")}
            slot_by_pack_id[(p["pack_id"], sid)] = entry
            if sched_d and ct and not s.get("retired"):
                if (sched_d, ct) not in slot_by_date_fmt or entry.get("is_supplemental"):
                    slot_by_date_fmt[(sched_d, ct)] = entry
            key = (ep_id, ct)
            if key not in active_by_ep_fmt or entry.get("is_supplemental"):
                active_by_ep_fmt[key] = entry

    def _derive_carousel_title(c_rec: dict[str, Any], slot_obj: dict[str, Any] | None, src_ep: str) -> str:
        raw_title = str(c_rec.get("title") or "").strip()
        if raw_title and not raw_title.startswith("car_"):
            return raw_title
        out_dir = str(c_rec.get("output_dir") or "")
        cap_path = root / out_dir / "caption.txt"
        if cap_path.is_file():
            try:
                first = cap_path.read_text(encoding="utf-8", errors="replace").splitlines()[0].strip()
                m_rev = re.search(r"Daily Japanese review:\s*([^\(\n]+?)\s*\([^)]+\)", first)
                m_sneak = re.search(r"sneak peek at\s*(EP\d{3}):\s*([^!🦊\n]+)", first, re.I)
                if m_rev and m_sneak:
                    return f"Review: {m_rev.group(1).strip()} + {m_sneak.group(2).strip()} Preview"
                if m_rev:
                    return f"Review: {m_rev.group(1).strip()} ({src_ep})"
            except Exception:
                pass
        if slot_obj and slot_obj.get("episode_title"):
            return str(slot_obj["episode_title"])
        return f"Revision Carousel ({src_ep})"

    morning_q_confirmed: dict[str, bool] = {}
    for p in packs:
        for s in p.get("slots", []):
            if s.get("slot_id") == "01_Story_0900":
                morning_q_confirmed[p["scheduled_date"]] = bool(s.get("published_confirmed"))

    items: list[dict[str, Any]] = []

    # 1. Episodes (Reels)
    for ep in episodes:
        eid = str(ep.get("episode_number") or "")
        slug = ep.get("slug")
        thumb = _find_episode_thumb(root, slug)
        pub_rec = pub_by_ep_fmt.get((eid, "reel"))
        slot = active_by_ep_fmt.get((eid, "reel"))
        cand = suspected.get(eid)

        status = "Draft"
        publish_method = None
        sched_at = None
        pub_at = None
        perm = ep.get("permalink")
        ig_mid = ep.get("ig_media_id")
        likes = None
        comments = None
        next_action = "Schedule or leave in library"
        needs_dup_guard = False
        pack_id = slot["pack_id"] if slot else None
        slot_id = slot["slot_id"] if slot else None

        if ep.get("published_confirmed") or pub_rec:
            status = "Published"
            raw_method = str((pub_rec or {}).get("publish_method") or ep.get("publish_method") or "").lower()
            if raw_method == "manual" or (pub_rec or {}).get("confirmed_by_user"):
                publish_method = "Manual"
            elif raw_method == "automatic" or (pub_rec and pub_rec.get("creation_id")):
                publish_method = "Automatic"
            else:
                publish_method = "Automatic" if pub_rec else "Manual"
            pub_at = (pub_rec or {}).get("published_at_ist") or ep.get("published_date")
            ig_mid = str((pub_rec or {}).get("ig_media_id") or ig_mid or "")
            perm = (pub_rec or {}).get("permalink") or perm
            if ig_mid in ig_by_id:
                pub_at = ig_by_id[ig_mid].get("published_at_ist") or pub_at
                likes = ig_by_id[ig_mid].get("like_count")
                comments = ig_by_id[ig_mid].get("comments_count")
            next_action = "Live on Instagram"
        elif cand:
            status = "Needs Verification"
            publish_method = "Manual (suspected)"
            pub_at = cand.get("published_at_ist")
            perm = cand.get("permalink")
            ig_mid = cand.get("ig_media_id")
            if ig_mid in ig_by_id:
                likes = ig_by_id[ig_mid].get("like_count")
                comments = ig_by_id[ig_mid].get("comments_count")
            needs_dup_guard = True
            next_action = "Confirm match to live post (do not republish)"
        elif slot and not slot.get("published_confirmed"):
            sched_at = slot.get("scheduled_at_iso")
            if not slot.get("audio_qc_ok"):
                status = "Failed"
                next_action = "Fix Audio QC before publishing"
            elif slot.get("approval_status") == "rejected":
                status = "Failed"
                next_action = "Edit or regenerate"
            elif slot.get("approval_status") == "pending_approval":
                status = "Pending Approval"
                next_action = "Review & approve"
            elif slot.get("approval_status") == "approved" and slot.get("scheduled_task"):
                status = "Scheduled"
                publish_method = "Automatic"
                next_action = "Publishes automatically"
            elif slot.get("approval_status") == "approved":
                status = "Approved"
                next_action = "Assign publishing schedule"
        else:
            status = "Draft"
            next_action = "Unscheduled — pick a future slot"

        items.append({
            "key": f"reel:{eid}",
            "episode": eid,
            "title": ep.get("title") or slug or eid,
            "topic": ep.get("topic") or "",
            "format": "Reel",
            "created_date": ep.get("generated_date"),
            "scheduled_at_iso": sched_at,
            "scheduled_date": slot.get("scheduled_date") if (slot and status not in ("Published", "Needs Verification")) else None,
            "scheduled_time_ist": slot.get("scheduled_time_ist") if (slot and status not in ("Published", "Needs Verification")) else None,
            "published_at_ist": pub_at,
            "published_date_ist": pub_at[:10] if (pub_at and len(pub_at) >= 10) else None,
            "status": status,
            "publish_method": publish_method,
            "permalink": perm,
            "ig_media_id": ig_mid,
            "likes": likes,
            "comments": comments,
            "thumbnail_url": thumb,
            "duplicate_guard": needs_dup_guard,
            "next_action": next_action,
            "pack_id": pack_id,
            "slot_id": slot_id,
            "is_confirmed_published": status == "Published",
        })

    # 2. Carousels
    for c in carousels:
        cid = str(c.get("carousel_id") or "")
        src_ep = str(c.get("source_episode") or cid)
        thumb = _find_dir_thumb(root, c.get("output_dir"), ("01_cover.png", "*.png"))
        cand = suspected.get(cid)
        out_dir_str = str(c.get("output_dir") or "").replace("\\", "/")
        slot = None
        m_out = re.match(r"daily_content/([^/]+)/([^/]+)$", out_dir_str)
        if m_out:
            slot = slot_by_pack_id.get((m_out.group(1), m_out.group(2)))
        if slot is None and c.get("scheduled_date"):
            slot = slot_by_date_fmt.get((str(c["scheduled_date"]), "carousel"))
        if slot is None and c.get("published_confirmed"):
            slot = active_by_ep_fmt.get((src_ep, "carousel"))
        if slot is None and not c.get("scheduled_date"):
            slot = active_by_ep_fmt.get((src_ep, "carousel"))
        status = "Draft"
        publish_method = None
        sched_at = None
        pub_at = None
        perm = c.get("permalink") or c.get("canva_edit_url")
        ig_perm = None
        ig_mid = c.get("ig_media_id")
        likes = None
        comments = None
        needs_link_verify = False
        next_action = "Unscheduled"

        if c.get("published_confirmed"):
            status = "Published"
            raw_cm = str(c.get("publish_method") or "").lower()
            publish_method = "Manual" if raw_cm == "manual" or not c.get("ig_media_id") else "Automatic"
            pub_at = c.get("published_at_ist") or c.get("published_date")
            if ig_mid and str(ig_mid) in ig_by_id:
                likes = ig_by_id[str(ig_mid)].get("like_count")
                comments = ig_by_id[str(ig_mid)].get("comments_count")
                pub_at = ig_by_id[str(ig_mid)].get("published_at_ist") or pub_at
            if cand:
                ig_perm = cand.get("permalink")
                perm = ig_perm
                ig_mid = cand.get("ig_media_id")
                pub_at = cand.get("published_at_ist") or pub_at
                needs_link_verify = True
                if ig_mid in ig_by_id:
                    likes = ig_by_id[ig_mid].get("like_count")
                    comments = ig_by_id[ig_mid].get("comments_count")
            next_action = "Live on Instagram (confirm ID link)" if needs_link_verify else "Live on Instagram"
        elif slot and not slot.get("published_confirmed"):
            sched_at = slot.get("scheduled_at_iso")
            if slot.get("approval_status") == "pending_approval":
                status = "Pending Approval"
                next_action = "Review & approve"
            elif slot.get("approval_status") == "approved" and slot.get("scheduled_task"):
                status = "Scheduled"
                publish_method = "Automatic"
                next_action = "Publishes automatically"
            else:
                status = "Approved" if slot.get("approval_status") == "approved" else "Failed"
                next_action = "Review schedule"
        else:
            status = "Draft"
            next_action = "Unscheduled"

        display_title = _derive_carousel_title(c, slot, src_ep)
        actual_sched_d = (
            (slot.get("scheduled_date") if slot else None)
            or (str(c.get("scheduled_date")) if c.get("scheduled_date") else None)
        )
        items.append({
            "key": f"carousel:{cid}",
            "episode": src_ep,
            "title": display_title,
            "topic": f"{c.get('slide_count', 0)}-slide revision · {src_ep}",
            "format": "Carousel",
            "created_date": c.get("generated_date"),
            "scheduled_at_iso": sched_at,
            "scheduled_date": actual_sched_d if status != "Published" else None,
            "scheduled_time_ist": slot.get("scheduled_time_ist") if (slot and status != "Published") else None,
            "published_at_ist": pub_at,
            "published_date_ist": pub_at[:10] if (pub_at and len(pub_at) >= 10) else None,
            "status": status,
            "publish_method": publish_method,
            "permalink": ig_perm or (c.get("permalink") if c.get("published_confirmed") else None),
            "edit_url": c.get("canva_edit_url"),
            "ig_media_id": ig_mid,
            "likes": likes,
            "comments": comments,
            "thumbnail_url": thumb,
            "duplicate_guard": needs_link_verify,
            "next_action": next_action,
            "pack_id": slot["pack_id"] if slot else None,
            "slot_id": slot["slot_id"] if slot else None,
            "is_confirmed_published": status == "Published",
        })

    # 3. Stories (split scheduled Question & Answer frames cleanly; deduplicate by ig_media_id)
    seen_story_ig_ids: set[str] = set()
    for st_rec in stories:
        sid = str(st_rec.get("story_id") or "")
        src_ep = str(st_rec.get("source_episode") or sid)
        out_dir = str(st_rec.get("output_dir") or "")
        if st_rec.get("question_slot") and st_rec.get("scheduled_date"):
            sd = st_rec["scheduled_date"]
            target_pack_name = Path(out_dir).name if out_dir.startswith("daily_content/") else ""
            pack_match = next((p for p in packs if p.get("pack_id") == target_pack_name), None) or next((p for p in packs if not p.get("supplemental") and p.get("scheduled_date") == sd), None)
            q_slot = next((s for s in (pack_match or {}).get("slots", []) if s.get("slot_id") == st_rec.get("question_slot")), None)
            a_sd = st_rec.get("answer_scheduled_date") or sd
            a_pack = next((p for p in packs if p.get("scheduled_date") == a_sd and not p.get("supplemental")), pack_match) if a_sd != sd else pack_match
            a_slot = next((s for s in (a_pack or {}).get("slots", []) if s.get("slot_id") == st_rec.get("answer_slot") and s.get("approval_status") != "retired"), None)
            if q_slot and q_slot.get("approval_status") != "retired":
                q_done = bool(q_slot.get("published_confirmed"))
                q_pub_ts = q_slot.get("published_at_ist") or st_rec.get("question_published_at_ist")
                q_mid = str(q_slot.get("ig_media_id") or st_rec.get("question_ig_media_id") or "")
                if q_mid:
                    seen_story_ig_ids.add(q_mid)
                items.append({
                    "key": f"story:{sid}:q",
                    "episode": src_ep,
                    "title": f"Question Story: {st_rec.get('question') or ''}",
                    "topic": "Interactive quiz sticker (manual post)",
                    "format": "Story (Question)",
                    "created_date": st_rec.get("generated_date"),
                    "scheduled_at_iso": q_slot.get("scheduled_at_iso"),
                    "scheduled_date": sd if not q_done else None,
                    "scheduled_time_ist": q_slot.get("scheduled_time_ist") if not q_done else None,
                    "published_at_ist": q_pub_ts if (q_done and q_pub_ts and "T" in str(q_pub_ts)) else None,
                    "published_date_ist": (str(q_pub_ts)[:10] if q_pub_ts else None) if q_done else None,
                    "status": "Published" if q_done else ("Pending Approval" if q_slot.get("approval_status") == "pending_approval" else "Manual Action Required"),
                    "publish_method": "Manual",
                    "permalink": q_slot.get("permalink") or st_rec.get("question_permalink"),
                    "thumbnail_url": _find_dir_thumb(root, f"{out_dir}/{q_slot['slot_id']}", ("*.png",)),
                    "duplicate_guard": False,
                    "next_action": "Posted & confirmed" if q_done else "Upload with native Quiz sticker & confirm",
                    "pack_id": pack_match["pack_id"] if pack_match else None,
                    "slot_id": q_slot["slot_id"],
                    "is_confirmed_published": q_done,
                })
            if a_slot:
                a_done = bool(a_slot.get("published_confirmed"))
                a_pub_ts = a_slot.get("published_at_ist") or st_rec.get("answer_published_at_ist") or (st_rec.get("published_at_ist") if st_rec.get("answer_published_confirmed") else None)
                a_mid = str(a_slot.get("ig_media_id") or st_rec.get("answer_ig_media_id") or (st_rec.get("ig_media_id") if a_done else "") or "")
                if a_mid:
                    seen_story_ig_ids.add(a_mid)
                q_conf = bool(
                    (q_slot and q_slot.get("published_confirmed"))
                    or (a_pack and a_pack.get("paired_question_confirmed"))
                    or st_rec.get("question_published_confirmed")
                )
                log_rec = pub_by_slot_key.get(str(a_slot.get("slot_key") or ""))
                a_next = "Publishes automatically after Q-Story confirmed" if not q_conf else "Publishes automatically"
                if a_done:
                    a_status = "Published"
                    a_next = "Published to Instagram Story"
                elif log_rec and (log_rec.get("status") == "uncertain_manual_check_required" or log_rec.get("sync_pending")):
                    a_status = "Needs Verification"
                    a_next = "Uncertain publish — check Instagram live before retrying"
                elif log_rec and log_rec.get("status") == "failed":
                    a_status = "Failed"
                    err_txt = str(log_rec.get("error") or "Publish failed")
                    if "trycloudflare" in err_txt.lower() or "cloudflare quick tunnel" in err_txt.lower():
                        a_next = "Cloudflare tunnel DNS failed — retry or post manually"
                    else:
                        a_next = err_txt[:90]
                elif a_slot.get("approval_status") == "pending_approval":
                    a_status = "Pending Approval"
                elif not q_conf:
                    a_status = "Waiting for Confirmation"
                elif a_slot.get("approval_status") == "approved":
                    a_status = "Scheduled"
                else:
                    a_status = "Pending Approval"
                items.append({
                    "key": f"story:{sid}:a",
                    "episode": src_ep,
                    "title": f"Answer Story: {st_rec.get('correct_answer') or ''}",
                    "topic": "Follow-up answer reveal",
                    "format": "Story (Answer)",
                    "created_date": st_rec.get("generated_date"),
                    "scheduled_at_iso": a_slot.get("scheduled_at_iso"),
                    "scheduled_date": a_sd if not a_done else None,
                    "scheduled_time_ist": a_slot.get("scheduled_time_ist") if not a_done else None,
                    "published_at_ist": a_pub_ts if (a_done and a_pub_ts and "T" in str(a_pub_ts)) else None,
                    "published_date_ist": (str(a_pub_ts)[:10] if a_pub_ts else None) if a_done else None,
                    "status": a_status,
                    "publish_method": "Automatic",
                    "permalink": a_slot.get("permalink") or st_rec.get("answer_permalink") or (st_rec.get("permalink") if a_done else None),
                    "thumbnail_url": _find_dir_thumb(root, f"daily_content/{a_pack['pack_id']}/{a_slot['slot_id']}" if a_pack else f"{out_dir}/{a_slot['slot_id']}", ("*.png",)),
                    "duplicate_guard": False,
                    "next_action": a_next,
                    "pack_id": a_pack["pack_id"] if a_pack else None,
                    "slot_id": a_slot["slot_id"],
                    "is_confirmed_published": a_done,
                })
        else:
            st_mid = str(st_rec.get("ig_media_id") or "")
            if st_mid and st_mid in seen_story_ig_ids:
                continue  # Deduplicate legacy/transition duplicate sharing same Instagram media ID
            if st_mid:
                seen_story_ig_ids.add(st_mid)
            st_kind = str(st_rec.get("story_kind") or "").lower()
            out_low = out_dir.lower()
            sid_low = sid.lower()
            if st_kind == "answer" or "04_story_2100" in out_low or "04_story_2100" in sid_low:
                st_fmt = "Story (Answer)"
                st_topic = "Follow-up answer reveal"
            elif st_kind == "question" or "01_story_0900" in out_low or "01_story_0900" in sid_low:
                st_fmt = "Story (Question)"
                st_topic = "Interactive quiz sticker (manual post)"
            else:
                st_fmt = "Story (Poll)"
                st_topic = "Standalone poll Story (manual sticker)"
            raw_pm = str(st_rec.get("publish_method") or "").lower()
            st_pm = "Automatic" if (raw_pm.startswith("auto") or bool(st_rec.get("creation_id"))) else "Manual"
            raw_ts = st_rec.get("published_at_ist") or st_rec.get("answer_published_at_ist") or st_rec.get("question_published_at_ist")
            full_ts = str(raw_ts) if (st_rec.get("published_confirmed") and raw_ts and "T" in str(raw_ts)) else None
            pub_d = (full_ts[:10] if full_ts else st_rec.get("published_date")) if st_rec.get("published_confirmed") else None
            items.append({
                "key": f"story:{sid}",
                "episode": src_ep,
                "title": st_rec.get("question") or sid,
                "topic": st_topic,
                "format": st_fmt,
                "created_date": st_rec.get("generated_date"),
                "scheduled_at_iso": None,
                "scheduled_date": None,
                "scheduled_time_ist": None,
                "published_at_ist": full_ts,
                "published_date_ist": pub_d,
                "status": "Published" if st_rec.get("published_confirmed") else "Draft",
                "publish_method": st_pm,
                "permalink": st_rec.get("permalink") if st_rec.get("published_confirmed") else None,
                "edit_url": st_rec.get("canva_poll_edit_url"),
                "thumbnail_url": _find_dir_thumb(root, out_dir, ("*poll*.png", "*question*.png", "*.png")),
                "duplicate_guard": False,
                "next_action": "Published to Instagram Story" if st_rec.get("published_confirmed") else "Unscheduled standalone Story",
                "pack_id": None,
                "slot_id": None,
                "is_confirmed_published": bool(st_rec.get("published_confirmed")),
            })

    # Accurate separated dashboard counts
    rc = recon.get("counts") or {}
    scheduled_today = sum(1 for it in items if it.get("scheduled_date") == today and it["status"] in ("Scheduled", "Manual Action Required", "Waiting for Confirmation"))
    scheduled_tomorrow = sum(1 for it in items if it.get("scheduled_date") == tomorrow and it["status"] in ("Scheduled", "Manual Action Required", "Waiting for Confirmation"))
    counts = {
        "total_instagram_posts": rc.get("account_media_count") if rc.get("account_media_count") is not None else rc.get("total_ig_media_fetched", 0),
        "published_automated": sum(1 for it in items if it["status"] == "Published" and it.get("publish_method") == "Automatic"),
        "published_manual": sum(1 for it in items if it["status"] == "Published" and it.get("publish_method") == "Manual"),
        "needs_verification": sum(1 for it in items if it["status"] == "Needs Verification"),
        "scheduled_today": scheduled_today,
        "scheduled_tomorrow": scheduled_tomorrow,
        "pending_review": sum(1 for it in items if it["status"] == "Pending Approval"),
        "unscheduled": sum(1 for it in items if it["status"] == "Draft"),
        "manual_actions_required": sum(1 for it in items if it["status"] == "Manual Action Required"),
        "waiting_for_confirmation": sum(1 for it in items if it["status"] == "Waiting for Confirmation"),
    }

    # Coming Soon: next 7 days starting after tomorrow (or from today if no pack)
    start_dt = now_ist().date()
    scheduled_dates_with_packs = {p["scheduled_date"] for p in packs}
    coming_soon: list[dict[str, Any]] = []
    for offset in range(1, 10):
        d = start_dt + timedelta(days=offset)
        ds = d.isoformat()
        if ds in scheduled_dates_with_packs:
            continue  # Already in Up Next!
        if len(coming_soon) >= 7:
            break
        day_slots = [
            {"time": "06:00", "label": "AI research scheduled", "kind": "Planned", "mode": "Automatic"},
            {"time": "09:00", "label": "Question Story", "kind": "Planned", "mode": "Manual"},
            {"time": "13:00", "label": "Carousel", "kind": "Planned", "mode": "Automatic"},
            {"time": "19:30", "label": "Reel", "kind": "Planned", "mode": "Automatic"},
            {"time": "21:00", "label": "Answer Story", "kind": "Planned", "mode": "Automatic"},
        ]
        if d.weekday() == 6:  # Sunday
            day_slots.append({"time": "22:30", "label": "Weekly Performance Report", "kind": "Planned", "mode": "Automatic"})
        coming_soon.append({"date": ds, "slots": day_slots})

    return items, counts, coming_soon


def build_state_payload(root: Path) -> dict[str, Any]:
    today = today_ist_iso()
    tomorrow = (now_ist().date() + timedelta(days=1)).isoformat()
    st = load_automation_state(root)

    ep_hist = _safe_load(root, "episode_history.json", {})
    episodes = ep_hist.get("episodes", [])
    ep_titles = {str(e.get("episode_number") or ""): str(e.get("title") or "") for e in episodes}

    car_hist = _safe_load(root, "carousel_history.json", {})
    st_hist = _safe_load(root, "story_history.json", {})
    pub_log = _safe_load(root, "publishing_log.json", {})
    pub_records = pub_log.get("records", [])
    pub_by_key = {str(r.get("slot_key") or ""): r for r in pub_records}
    rev_q = _safe_load(root, "revision_queue.json", {})
    analytics = _safe_load(root, "analytics_history.json", {})

    # Read-only cached Instagram reconciliation report (refreshed manually or on startup script)
    recon = _safe_load(root, str(RECON_REL_PATH), {})
    conflicts = detect_revision_conflicts(root)
    analytics = dict(analytics) if isinstance(analytics, dict) else {}
    if recon and recon.get("account", {}).get("followers_count") is not None:
        analytics["followers_latest"] = recon["account"]["followers_count"]
    try:
        from analytics_collector import compute_analytics_summary
        analytics["summary"] = compute_analytics_summary(root, analytics)
    except Exception:
        analytics.setdefault("summary", {})
    tok_status = _safe_load(root, "logs/instagram_token_status.json", {})

    tasks = _get_scheduled_tasks_cached(root)
    tasks_ready_count = sum(1 for t in tasks if t.get("enabled") and t.get("state") in ("Ready", "Running"))

    # Live disk + tooling status (strictly read-only, zero secrets)
    try:
        disk_free_gb = round(shutil.disk_usage(root).free / (1024 ** 3), 1)
    except Exception:
        disk_free_gb = None
    env_flags = _env_has_keys(root, ["IG_ACCESS_TOKEN", "IG_USER_ID", "META_APP_ID", "META_APP_SECRET"])
    backups_dir = root / "backups"
    backup_count = len([p for p in backups_dir.iterdir() if p.is_dir() and re.match(r"\d{4}-\d{2}-\d{2}", p.name)]) if backups_dir.is_dir() else 0
    last_pub_at = max((r.get("published_at_ist") or r.get("logged_at") or "" for r in pub_records), default=None) or None
    hc = st.get("last_health_check") or {}

    ffmpeg_ok = _detect_ffmpeg() or bool(hc.get("ffmpeg_ok"))
    chrome_ok = _detect_chrome() or bool(hc.get("chrome_ok"))
    cf_ok = _detect_cloudflared() or bool(hc.get("cloudflared_ok"))
    agy_ok = _detect_agy_cli()
    kokoro_ok = importlib.util.find_spec("kokoro_onnx") is not None
    edge_ok = importlib.util.find_spec("edge_tts") is not None
    disk_ok = (disk_free_gb is not None and disk_free_gb >= 5.0)
    creds_present = env_flags["IG_ACCESS_TOKEN"] and env_flags["IG_USER_ID"]

    from r2_media_host import r2_env_has_keys
    r2_flags = r2_env_has_keys(root)
    r2_ok = bool(r2_flags["R2_ACCESS_KEY_ID"] and r2_flags["R2_SECRET_ACCESS_KEY"] and r2_flags["R2_ENDPOINT_URL"])
    mh_status = _safe_load(root, "logs/media_host_status.json", {})
    mh_provider = (os.environ.get("MEDIA_HOST_PROVIDER") or "r2").strip().lower()
    mh_fallback = (os.environ.get("MEDIA_HOST_FALLBACK") or "cloudflare").strip().lower()
    health_details = {
        "overall_ok": bool(disk_ok and ffmpeg_ok and chrome_ok and (r2_ok or cf_ok) and creds_present),
        "disk_free_gb": disk_free_gb,
        "disk_ok": disk_ok,
        "ffmpeg_ok": ffmpeg_ok,
        "chrome_ok": chrome_ok,
        "cloudflared_ok": cf_ok,
        "agy_cli_ok": agy_ok,
        "kokoro_ok": kokoro_ok,
        "edge_tts_ok": edge_ok,
        "backup_count": backup_count,
        "last_generation_date": st.get("last_generation_date"),
        "last_publish_at": last_pub_at,
        "tasks_ready_count": tasks_ready_count,
        "tasks_total_count": len(tasks),
        "media_host": {
            "provider": mh_provider,
            "fallback": mh_fallback,
            "r2_configured": r2_ok,
            "last_ok": mh_status.get("ok"),
            "last_checked_at_ist": mh_status.get("checked_at_ist"),
            "last_cleanup_ok": mh_status.get("cleanup_ok"),
        },
        "instagram": {
            "handle": _cfg_ig_handle(root),
            "credentials_present": creds_present,
            "token_expiry_configured": env_flags["META_APP_ID"] and env_flags["META_APP_SECRET"],
            "insights_granted": bool(tok_status.get("insights_ok") if tok_status.get("insights_ok") is not None else analytics.get("insights_permission_granted")),
            "token_status": tok_status or None,
        },
    }

    packs = _list_packs(root, ep_titles, pub_by_key, tasks)
    carousels = car_hist.get("carousels", [])
    stories = st_hist.get("stories", [])
    catalog_items, studio_counts, coming_soon = _build_unified_catalog(
        root, today, tomorrow, packs, episodes, carousels, stories, pub_records, recon
    )

    return {
        "today_ist": today,
        "tomorrow_ist": tomorrow,
        "now_ist": now_ist().isoformat(timespec="seconds"),
        "paused": bool(st.get("paused")),
        "pause_reason": st.get("pause_reason"),
        "last_health_check": st.get("last_health_check"),
        "last_backup_date": st.get("last_backup_date"),
        "last_analytics_at": st.get("last_analytics_at"),
        "last_ig_sync_at": recon.get("synced_at_ist"),
        "packs": packs,
        "episodes": episodes,
        "carousels": carousels,
        "stories": stories,
        "publishing_log": pub_records,
        "revision_queue": rev_q.get("items", []),
        "revision_conflicts": conflicts,
        "catalog_items": catalog_items,
        "studio_counts": studio_counts,
        "coming_soon": coming_soon,
        "reconciliation": {
            "synced_at_ist": recon.get("synced_at_ist"),
            "ok": recon.get("ok"),
            "counts": recon.get("counts") or {},
            "instagram_media": recon.get("instagram_media") or [],
            "potential_duplicates": recon.get("potential_duplicates") or [],
        },
        "analytics": analytics,
        "token_status": tok_status or None,
        "scheduled_tasks": tasks,
        "health_details": health_details,
        "buffer_status": compute_buffer_status(root),
        "buffer_config": get_buffer_config(root),
        "character_series": compute_character_progress(root),
        "character_review": list_character_review_items(root),
        "content_policy": _load_policy_safe(root),
        "curriculum_coverage": _load_curriculum_cov_safe(root),
        "publish_job": load_publish_job_state(root),
        "remote_access": {
            "tailscale_host": _get_exact_tailscale_dns(),
            "url": f"https://{_get_exact_tailscale_dns()}/" if _get_exact_tailscale_dns() else None,
            "mode": "Tailscale Serve (private tailnet only)",
        },
        "recent_logs": _tail_redacted_logs(root / "logs" / "dashboard.log", 40) if root.resolve() == DEFAULT_ROOT.resolve() else [],
        "notifications": _recent_jsonl(root / "logs" / "notifications.jsonl", 16),
        "failures": _recent_jsonl(root / "logs" / "failures.jsonl", 12),
    }


def _recompute_pack_approval(mf: dict[str, Any]) -> None:
    statuses = [s.get("approval_status") for s in mf.get("slots", [])]
    if statuses and all(st == "approved" for st in statuses):
        mf["approval_status"] = "approved"
        mf["approved_at"] = mf.get("approved_at") or now_ist().isoformat(timespec="seconds")
    elif any(st == "rejected" for st in statuses):
        mf["approval_status"] = "rejected"
        mf["approved_at"] = None
    else:
        mf["approval_status"] = "pending_approval"
        mf["approved_at"] = None


def _sync_calendar_approval(root: Path, pack_id: str, mf: dict[str, Any]) -> None:
    cal_path = root / "content_calendar.json"
    if not cal_path.exists():
        return
    cal = load_json_safe(cal_path)
    for key in ("daily_packs", "supplemental_packs"):
        for dp in cal.get(key, []):
            if dp.get("date") == pack_id:
                dp["approval_status"] = mf["approval_status"]
                dp["approved_at"] = mf.get("approved_at")
                dp["publishing_status"] = mf.get("publishing_status", dp.get("publishing_status"))
    atomic_write_json(cal_path, cal)


def _slot_label(slot: dict[str, Any] | None, slot_id: str | None) -> str:
    ep = (slot or {}).get("episode_id") or ""
    ct = (slot or {}).get("content_type") or ""
    kind = "Reel" if ct == "reel" else ("Carousel" if ct == "carousel" else ("Question Story" if slot_id == "01_Story_0900" else ("Answer Story" if slot_id == "04_Story_2100" else "Story")))
    return f"{ep} {kind}".strip()


def apply_dashboard_action(root: Path, action: str, payload: dict[str, Any]) -> dict[str, Any]:
    if action == "sync_instagram":
        rep = reconcile_instagram(root, save_report=True)
        if not rep.get("ok"):
            raise ValueError(f"Instagram sync failed: {rep.get('api_error') or rep.get('error')}")
        cnt = (rep.get("counts") or {}).get("total_ig_media_fetched", 0)
        return {"ok": True, "synced_at_ist": rep.get("synced_at_ist"), "message": f"Synced {cnt} Instagram posts (read-only)"}
    if action == "pause":
        st = set_automation_paused(root, True, payload.get("reason") or "Paused from local dashboard")
        return {"ok": True, "paused": st["paused"], "message": "Publishing paused (generation unchanged)"}
    if action == "resume":
        st = set_automation_paused(root, False)
        return {"ok": True, "paused": st["paused"], "message": "Publishing resumed"}
    if action == "pause_generation":
        cfg = set_generation_paused(root, True, payload.get("reason") or "Paused from Studio Settings")
        return {"ok": True, "generation_paused": cfg["generation_paused"], "message": "Content generation paused (approved publishing continues)"}
    if action == "resume_generation":
        cfg = set_generation_paused(root, False)
        return {"ok": True, "generation_paused": cfg["generation_paused"], "message": "Content generation resumed"}
    if action == "set_buffer_config":
        cfg = update_buffer_config(root, payload)
        return {"ok": True, "buffer_config": cfg, "message": f"Buffer updated: {cfg['target_days']} day(s), {'enabled' if cfg['enabled'] else 'disabled'}"}
    if action == "clear_ai_cooldown":
        cfg = clear_ai_cooldown(root)
        return {"ok": True, "buffer_config": cfg, "message": "AI cooldown cleared"}
    if action == "preview_buffer_plan":
        plan = preview_buffer_plan(root, str(payload.get("mode") or "fill_buffer"), selected_date=payload.get("selected_date"))
        return {"ok": True, "plan": plan, "message": f"Plan ready: {plan['count']} missing day(s)"}
    if action == "start_buffer_job":
        if not payload.get("confirmed"):
            raise ValueError("Explicit confirmation required before launching a batch generation job.")
        return start_buffer_job_async(root, str(payload.get("mode") or "next_day"), selected_date=payload.get("selected_date"))
    if action == "publish_now":
        if not payload.get("confirmed"):
            raise ValueError("Explicit confirmation required before publishing now.")
        return start_publish_now_async(
            root,
            str(payload.get("pack_id") or "").strip(),
            str(payload.get("slot_id") or "").strip(),
            expected_slot_key=payload.get("expected_slot_key"),
            confirmed=True,
        )
    if action in ("char_approve", "char_reject", "char_edit_caption", "char_confirm_pronunciation", "char_regenerate"):
        return apply_character_review_action(root, action, payload)
    if action == "dismiss_publish_job":
        return clear_publish_job_state(root)
    if action == "bulk_approve_date":
        target_date = str(payload.get("date") or "").strip()
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", target_date):
            raise ValueError("Invalid date format (expected YYYY-MM-DD).")
        daily = root / "daily_content"
        approved_items: list[str] = []
        excluded_items: list[str] = []
        matched_packs: list[tuple[Path, dict[str, Any]]] = []
        pub_log_slots = (_safe_load(root, "publishing_log.json", {"slots": {}}) or {}).get("slots") or {}
        if daily.is_dir():
            for mp in sorted(daily.glob("*/manifest.json")):
                mf = load_json_safe(mp)
                sd = str(mf.get("scheduled_date") or mf.get("date") or mp.parent.name)
                if sd != target_date:
                    continue
                matched_packs.append((mp, mf))
        if not matched_packs:
            raise ValueError(f"No content packs found for {target_date}.")

        # Classify eligible vs excluded strictly on the exact selected date (never fails whole day on one flagged slot!)
        eligible_pairs: list[tuple[Path, str]] = []
        for mp, mf in matched_packs:
            for s in mf.get("slots", []):
                s_dt = str(s.get("scheduled_at_iso") or "")[:10]
                if s_dt and s_dt != target_date:
                    continue
                if s.get("published_confirmed") or s.get("retired") or s.get("held_by_policy") or s.get("approval_status") == "approved":
                    continue
                pub_rec = pub_log_slots.get(str(s.get("slot_key") or "")) or {}
                if pub_rec.get("status") == "uncertain_manual_check_required" or pub_rec.get("sync_pending"):
                    excluded_items.append(f"{s['slot_id']}: requires reconciliation")
                    continue
                aqc_ok, aqc_msg = check_pack_audio_qc_valid(mp.parent, s)
                if not aqc_ok:
                    excluded_items.append(f"{s['slot_id']}: Audio QC failed ({aqc_msg})")
                    continue
                if s.get("requires_human_pronunciation_review") and not s.get("pronunciation_confirmed"):
                    excluded_items.append(f"{s['slot_id']}: pronunciation review required")
                    continue
                eligible_pairs.append((mp, str(s["slot_id"])))

        expected_raw = payload.get("expected_slot_keys")
        if not (isinstance(expected_raw, list) and expected_raw):
            qc_blocked = [x for x in excluded_items if "Audio QC failed" in x]
            if qc_blocked:
                raise ValueError(f"Bulk approval blocked for {target_date}: {'; '.join(qc_blocked)}")
        live_eligible_keys = {f"{mp.parent.name}|{sid}" for mp, sid in eligible_pairs}
        if isinstance(expected_raw, list) and expected_raw:
            exp_set = {str(x) for x in expected_raw}
            if exp_set != live_eligible_keys:
                raise ValueError("Eligible items changed since the approval dialog opened. Refresh the date and try again.")
        if not eligible_pairs:
            raise ValueError(f"No eligible items require approval for {target_date}.")

        ts = now_ist().isoformat(timespec="seconds")
        elig_by_pack: dict[Path, set[str]] = {}
        for mp, sid in eligible_pairs:
            elig_by_pack.setdefault(mp, set()).add(sid)
        for mp, sids in elig_by_pack.items():
            with process_lock(root, f"manifest_{mp.parent.name}"):
                mf_live = load_json_safe(mp)
                for s in mf_live.get("slots", []):
                    if str(s.get("slot_id")) in sids and not s.get("published_confirmed"):
                        s["approval_status"] = "approved"
                        approved_items.append(f"{s.get('episode_id') or ''} {s.get('content_type')}")
                        if s.get("slot_id") == "05_Character_Reel_1030" or str(s.get("series_id") or "") == "character_daily":
                            _sync_char_hist_slot(root, s)
                _recompute_pack_approval(mf_live)
                mf_live["approved_at"] = mf_live.get("approved_at") or ts
                atomic_write_json(mp, mf_live)
                _sync_calendar_approval(root, mp.parent.name, mf_live)
        log_event(root, "dashboard_bulk_approve_date", f"Bulk approved {len(approved_items)} slot(s) for {target_date}; excluded={len(excluded_items)}")
        return {"ok": True, "date": target_date, "approved_count": len(approved_items), "excluded": excluded_items, "message": f"Approved {len(approved_items)} eligible item(s) for {target_date}"}

    pack_id = str(payload.get("pack_id") or "").strip()
    if not pack_id or "/" in pack_id or "\\" in pack_id or ".." in pack_id:
        raise ValueError("Invalid pack_id.")
    pack_dir = root / "daily_content" / pack_id
    mf_path = pack_dir / "manifest.json"
    if not mf_path.exists():
        raise FileNotFoundError(f"Pack not found: {pack_id}")

    human_msg = "Changes saved"
    with process_lock(root, f"manifest_{pack_id}"):
        mf = load_json_safe(mf_path)
        slot_id = payload.get("slot_id")
        ts = now_ist().isoformat(timespec="seconds")

        if action == "approve_all":
            for s in mf.get("slots", []):
                aqc_ok, aqc_msg = check_pack_audio_qc_valid(pack_dir, s)
                if not aqc_ok:
                    raise ValueError(f"Cannot approve {s['slot_id']}: {aqc_msg}")
            for s in mf.get("slots", []):
                s["approval_status"] = "approved"
            mf["approval_status"] = "approved"
            mf["approved_at"] = ts
            log_event(root, "dashboard_approve_all", f"Approved all slots in {pack_id}")
            human_msg = f"All slots in {pack_id} approved successfully"

        elif action in ("approve_slot", "reject_slot"):
            target = next((s for s in mf.get("slots", []) if s["slot_id"] == slot_id), None)
            if not target:
                raise ValueError(f"Slot not found: {slot_id}")
            if action == "approve_slot":
                aqc_ok, aqc_msg = check_pack_audio_qc_valid(pack_dir, target)
                if not aqc_ok:
                    raise ValueError(f"Cannot approve {slot_id}: {aqc_msg}")
                if target.get("requires_human_pronunciation_review") and not target.get("pronunciation_confirmed"):
                    raise ValueError("Confirm Japanese pronunciation review first before approving this Character Reel.")
            target["approval_status"] = "approved" if action == "approve_slot" else "rejected"
            _recompute_pack_approval(mf)
            if target.get("slot_id") == "05_Character_Reel_1030" or str(target.get("series_id") or "") == "character_daily":
                _sync_char_hist_slot(root, target)
            log_event(root, f"dashboard_{action}", f"{action} {pack_id}/{slot_id}")
            lbl = _slot_label(target, slot_id)
            human_msg = f"{lbl} approved successfully" if action == "approve_slot" else f"{lbl} rejected"

        elif action == "char_confirm_pronunciation_slot":
            target = next((s for s in mf.get("slots", []) if s["slot_id"] == slot_id), None)
            if not target:
                raise ValueError(f"Slot not found: {slot_id}")
            confirmed = bool(payload.get("confirmed", True))
            target["pronunciation_confirmed"] = confirmed
            target["pronunciation_confirmed_at_ist"] = ts if confirmed else None
            if not confirmed and target.get("requires_human_pronunciation_review") and target.get("approval_status") == "approved":
                target["approval_status"] = "pending_approval"
                _recompute_pack_approval(mf)
            _sync_char_hist_slot(root, target)
            log_event(root, "char_slot_pronunciation_review", f"{pack_id}/{slot_id}: confirmed={confirmed}")
            human_msg = "Pronunciation review confirmed" if confirmed else "Pronunciation confirmation cleared"

        elif action == "edit_caption":
            target = next((s for s in mf.get("slots", []) if s["slot_id"] == slot_id), None)
            if not target:
                raise ValueError(f"Slot not found: {slot_id}")
            if target.get("published_confirmed"):
                raise ValueError("Cannot edit caption of an already-published slot.")
            new_cap = str(payload.get("caption") or "")
            new_pin = str(payload.get("pinned_comment") or "")
            was_approved = target.get("approval_status") == "approved"
            changed = (new_cap != (target.get("caption") or "")) or (new_pin != (target.get("pinned_comment") or ""))
            target["caption"] = new_cap
            target["pinned_comment"] = new_pin
            cap_file = pack_dir / slot_id / "caption.txt"
            if cap_file.parent.is_dir() and new_cap:
                cap_file.write_text(new_cap.strip() + "\n", encoding="utf-8")
            pin_file = pack_dir / slot_id / "pinned_comment.txt"
            if pin_file.parent.is_dir() and new_pin:
                pin_file.write_text(new_pin.strip() + "\n", encoding="utf-8")
            lbl = _slot_label(target, slot_id)
            if changed:
                # Mandatory rule: ANY edit after approval invalidates approval!
                target["approval_status"] = "pending_approval"
                target["edited_at_ist"] = ts
                _recompute_pack_approval(mf)
                if target.get("slot_id") == "05_Character_Reel_1030" or str(target.get("series_id") or "") == "character_daily":
                    _sync_char_hist_slot(root, target)
                log_event(root, "caption_edited_approval_reset", f"Edited {pack_id}/{slot_id}; approval reset to pending_approval.")
                human_msg = f"{lbl} caption saved — approval reset for fresh review" if was_approved else f"{lbl} caption updated"
            else:
                human_msg = f"{lbl} caption unchanged"

        elif action == "confirm_story_posted":
            pass  # handled outside lock below

        elif action == "request_regenerate":
            mf["regeneration_requested_at"] = ts
            mf["approval_status"] = "pending_approval"
            mf["approved_at"] = None
            for s in mf.get("slots", []):
                if not s.get("published_confirmed"):
                    s["approval_status"] = "pending_approval"
            log_event(root, "regeneration_requested", f"User requested regeneration for {pack_id}")
            human_msg = f"Regeneration requested for {pack_id} — un-published slots reset to Pending Review"

        else:
            raise ValueError(f"Unknown action: {action}")

        if action != "confirm_story_posted":
            atomic_write_json(mf_path, mf)
            _sync_calendar_approval(root, pack_id, mf)

    if action == "confirm_story_posted":
        res = confirm_question_story_posted(root, pack_id, slot_id or "01_Story_0900")
        res["ok"] = True
        res["message"] = "Question Story confirmed posted — evening answer Story unlocked"
        return res
    return {"ok": True, "pack_id": pack_id, "approval_status": mf["approval_status"], "message": human_msg}


def _load_policy_safe(root: Path) -> dict[str, Any]:
    try:
        from content_policy import get_content_policy
        return get_content_policy(root)
    except Exception:
        return {}


def _load_curriculum_cov_safe(root: Path) -> dict[str, Any]:
    try:
        from curriculum_engine import compute_curriculum_coverage
        return compute_curriculum_coverage(root)
    except Exception:
        return {}


def _sync_char_hist_slot(root: Path, slot: dict[str, Any]) -> None:
    ch_path = root / "character_history.json"
    if not ch_path.is_file():
        return
    ch_id = str(slot.get("episode_id") or "").upper()
    if not ch_id:
        return
    ch = load_json_safe(ch_path, {"episodes": []})
    for ep in ch.get("episodes") or []:
        if str(ep.get("episode_number") or "").upper() == ch_id:
            ep["approval_status"] = slot.get("approval_status")
            ep["pronunciation_confirmed"] = bool(slot.get("pronunciation_confirmed"))
            if slot.get("pronunciation_confirmed_at_ist"):
                ep["pronunciation_confirmed_at_ist"] = slot.get("pronunciation_confirmed_at_ist")
            atomic_write_json(ch_path, ch, stamp_updated=False)
            return


def _dashboard_html(token: str) -> str:
    return render_studio_html(token)


def make_handler(root: Path, csrf_token: str) -> type[http.server.BaseHTTPRequestHandler]:
    daily_root = (root / "daily_content").resolve()
    episodes_root = (root / "mochi_studio_v2" / "episodes").resolve()
    assets_fonts_root = (DEFAULT_ROOT / "mochi_studio_v2" / "assets" / "fonts").resolve()
    assets_mascot_root = (DEFAULT_ROOT / "mochi_studio_v2" / "assets" / "characters" / "mochi" / "poses").resolve()

    class DashboardHandler(http.server.BaseHTTPRequestHandler):
        def _allowed_tailnet_host(self) -> str | None:
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                return None
            return _get_exact_tailscale_dns()

        def _is_local_host(self) -> bool:
            host = (self.headers.get("Host") or "").split(":")[0].rstrip(".").lower()
            if host in ("127.0.0.1", "localhost", ""):
                return True
            ts_host = self._allowed_tailnet_host()
            return bool(ts_host and host == ts_host)

        def _send_json(self, code: int, data: dict[str, Any]) -> None:
            raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:  # noqa: N802
            if not self._is_local_host():
                self._send_json(403, {"error": "Forbidden host"})
                return
            parsed_url = urllib.parse.urlsplit(self.path)
            path = parsed_url.path
            qs = urllib.parse.parse_qs(parsed_url.query)
            if path == "/" or path == "/index.html":
                ui_mode = (qs.get("ui") or ["v3"])[0].lower()
                html_out = _dashboard_html(csrf_token) if ui_mode == "legacy" else render_studio_v3_html(csrf_token)
                raw = html_out.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(raw)
                return
            if path == "/api/state":
                self._send_json(200, build_state_payload(root))
                return
            if path.startswith("/assets/episode-media/"):
                rel = urllib.parse.unquote(path[len("/assets/episode-media/"):])
                if ".." in rel or rel.startswith("/") or "\\" in rel:
                    self._send_json(404, {"error": "Not found"})
                    return
                target = (episodes_root / rel).resolve()
                if not str(target).startswith(str(episodes_root)) or not target.is_file() or target.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
                    self._send_json(404, {"error": "Not found"})
                    return
                data = target.read_bytes()
                ctype = mimetypes.guess_type(target.name)[0] or "image/png"
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Cache-Control", "public, max-age=3600")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            if path.startswith("/assets/fonts/") or path.startswith("/assets/mascot/"):
                if path.startswith("/assets/fonts/"):
                    base = assets_fonts_root
                    fname = urllib.parse.unquote(path[len("/assets/fonts/"):])
                    allowed_exts = (".woff2", ".woff", ".ttf")
                else:
                    base = assets_mascot_root
                    fname = urllib.parse.unquote(path[len("/assets/mascot/"):])
                    allowed_exts = (".png", ".webp")
                if "/" in fname or "\\" in fname or ".." in fname:
                    self._send_json(404, {"error": "Not found"})
                    return
                target = (base / fname).resolve()
                if not str(target).startswith(str(base)) or not target.is_file() or target.suffix.lower() not in allowed_exts:
                    self._send_json(404, {"error": "Not found"})
                    return
                data = target.read_bytes()
                ctype = "font/woff2" if target.suffix.lower() == ".woff2" else (mimetypes.guess_type(target.name)[0] or "application/octet-stream")
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Cache-Control", "public, max-age=86400")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            if path.startswith("/character-media/"):
                rel = urllib.parse.unquote(path[len("/character-media/"):])
                if ".." in rel or "\\" in rel or rel.startswith("/"):
                    self._send_json(404, {"error": "Not found"})
                    return
                char_root = get_char_batch_dir(root).resolve()
                target = (char_root / rel).resolve()
                if not str(target).startswith(str(char_root)) or not target.is_file():
                    self._send_json(404, {"error": "Not found"})
                    return
                if target.name.startswith(".env") or target.suffix.lower() not in (".png", ".jpg", ".jpeg", ".mp4", ".webp"):
                    self._send_json(403, {"error": "Disallowed media type"})
                    return
                size = target.stat().st_size
                ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
                rng = self.headers.get("Range")
                if rng and rng.startswith("bytes="):
                    m = re.match(r"bytes=(\d+)-(\d*)", rng)
                    if m:
                        start = int(m.group(1))
                        end = int(m.group(2)) if m.group(2) else size - 1
                        end = min(end, size - 1)
                        length = max(0, end - start + 1)
                        self.send_response(206)
                        self.send_header("Content-Type", ctype)
                        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                        self.send_header("Accept-Ranges", "bytes")
                        self.send_header("Content-Length", str(length))
                        self.end_headers()
                        with target.open("rb") as fh:
                            fh.seek(start)
                            self.wfile.write(fh.read(length))
                        return
                data = target.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            if path.startswith("/media/"):
                rel = urllib.parse.unquote(path[len("/media/"):])
                target = (daily_root / rel).resolve()
                if not str(target).startswith(str(daily_root)) or not target.is_file():
                    self._send_json(404, {"error": "Not found"})
                    return
                if target.name.startswith(".env") or target.suffix.lower() not in (".png", ".jpg", ".jpeg", ".mp4", ".webp"):
                    self._send_json(403, {"error": "Disallowed media type"})
                    return
                size = target.stat().st_size
                ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
                rng = self.headers.get("Range")
                if rng and rng.startswith("bytes="):
                    m = re.match(r"bytes=(\d+)-(\d*)", rng)
                    if m:
                        start = int(m.group(1))
                        end = int(m.group(2)) if m.group(2) else size - 1
                        end = min(end, size - 1)
                        length = max(0, end - start + 1)
                        self.send_response(206)
                        self.send_header("Content-Type", ctype)
                        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                        self.send_header("Accept-Ranges", "bytes")
                        self.send_header("Content-Length", str(length))
                        self.end_headers()
                        with target.open("rb") as fh:
                            fh.seek(start)
                            self.wfile.write(fh.read(length))
                        return
                data = target.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            self._send_json(404, {"error": "Not found"})

        def do_POST(self) -> None:  # noqa: N802
            if not self._is_local_host():
                self._send_json(403, {"error": "Forbidden host"})
                return
            origin = (self.headers.get("Origin") or "").rstrip("/").lower()
            if origin:
                ts_host = self._allowed_tailnet_host()
                ok_origin = (
                    origin.startswith("http://127.0.0.1")
                    or origin.startswith("http://localhost")
                    or bool(ts_host and origin == f"https://{ts_host}")
                )
                if not ok_origin:
                    self._send_json(403, {"error": "Cross-origin POST rejected"})
                    return
            if self.headers.get("X-Mochi-Token") != csrf_token:
                self._send_json(403, {"error": "Invalid or missing CSRF token"})
                return
            path = urllib.parse.urlsplit(self.path).path
            if path != "/api/action":
                self._send_json(404, {"error": "Not found"})
                return
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            try:
                res = apply_dashboard_action(root, str(body.get("action") or ""), body)
                self._send_json(200, res)
            except Exception as exc:
                self._send_json(400, {"error": str(exc)})

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

    return DashboardHandler


def main() -> None:
    ap = argparse.ArgumentParser(description="MochiTeaches Local Approval Dashboard")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = ap.parse_args()
    root = Path(args.root).resolve()
    token = secrets.token_urlsafe(32)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(root, token))
    print(f"[MochiDashboard] Serving strictly on http://127.0.0.1:{args.port} (localhost only, pid={os.getpid()})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
