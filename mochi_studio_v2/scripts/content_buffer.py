#!/usr/bin/env python3
"""Quota-aware configurable 3–7 day rolling content buffer for MochiTeaches.

Design invariants:
- Default feature flag `enabled: False` until the user explicitly opts in.
- Generation pause (`buffer.generation_paused`) and publishing pause (`paused`)
  are STRICTLY independent: pausing generation never pauses approved publishing.
- Never merges, modifies, or overwrites approved, published, or scheduled packs
  (including separate regular & supplemental packs on the same scheduled date).
- Never counts failed, incomplete, stale-QC, or invalid packs as ready.
- Never fabricates remaining AI quota when the provider exposes no usage API.
- Sequential, atomic, resumable batch execution with full per-episode quality.
"""

from __future__ import annotations

import json
import re
import shutil
import threading
import time
import traceback
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable

from audio_qc import check_pack_audio_qc_valid
from automation_core import (
    DEFAULT_ROOT,
    IST,
    LockBusyError,
    atomic_write_json,
    load_automation_state,
    load_json_safe,
    log_event,
    now_ist,
    process_lock,
    state_path,
)

VALID_TARGETS = (1, 3, 5, 7)
DEFAULT_BUFFER_CONFIG: dict[str, Any] = {
    "enabled": False,
    "target_days": 3,
    "replenish_threshold": 2,
    "generation_paused": False,
    "generation_pause_reason": None,
    "ai_cooldown_minutes": 120,
    "ai_cooldown_until": None,
    "last_ai_error": None,
    "last_ai_error_at": None,
    "min_free_disk_gb": 5.0,
}

BRIEF_QUEUE_REL = Path("research_briefs") / "saved_briefs.json"
JOB_STATE_REL = Path("logs") / "buffer_job_state.json"

_JOB_LOCK = threading.Lock()
_ACTIVE_THREAD_RUNNING = False


def get_buffer_config(root: Path) -> dict[str, Any]:
    st = load_automation_state(root)
    raw = st.get("buffer") if isinstance(st.get("buffer"), dict) else {}
    cfg = dict(DEFAULT_BUFFER_CONFIG)
    cfg.update(raw)
    if cfg["target_days"] not in VALID_TARGETS:
        cfg["target_days"] = 3
    cfg["replenish_threshold"] = max(0, min(int(cfg.get("replenish_threshold", 2)), cfg["target_days"]))
    return cfg


def update_buffer_config(root: Path, updates: dict[str, Any]) -> dict[str, Any]:
    with process_lock(root, "automation_state"):
        st = load_automation_state(root)
        cur = dict(DEFAULT_BUFFER_CONFIG)
        if isinstance(st.get("buffer"), dict):
            cur.update(st["buffer"])
        if "enabled" in updates:
            cur["enabled"] = bool(updates["enabled"])
        if "target_days" in updates:
            td = int(updates["target_days"])
            if td not in VALID_TARGETS:
                raise ValueError(f"target_days must be one of {VALID_TARGETS}.")
            cur["target_days"] = td
        if "replenish_threshold" in updates:
            rt = int(updates["replenish_threshold"])
            if rt < 0 or rt > int(cur["target_days"]):
                raise ValueError("replenish_threshold must be between 0 and target_days.")
            cur["replenish_threshold"] = rt
        else:
            cur["replenish_threshold"] = min(int(cur.get("replenish_threshold", 2)), int(cur["target_days"]))
        if "ai_cooldown_minutes" in updates:
            cur["ai_cooldown_minutes"] = max(5, min(int(updates["ai_cooldown_minutes"]), 1440))
        if "min_free_disk_gb" in updates:
            cur["min_free_disk_gb"] = max(1.0, float(updates["min_free_disk_gb"]))
        st["buffer"] = cur
        st["last_updated"] = now_ist().isoformat(timespec="seconds")
        atomic_write_json(state_path(root), st)
    log_event(root, "buffer_config_updated", f"Buffer enabled={cur['enabled']} target={cur['target_days']} threshold={cur['replenish_threshold']}")
    return cur


def is_generation_paused(root: Path) -> bool:
    return bool(get_buffer_config(root).get("generation_paused"))


def set_generation_paused(root: Path, paused: bool, reason: str | None = None) -> dict[str, Any]:
    with process_lock(root, "automation_state"):
        st = load_automation_state(root)
        cur = dict(DEFAULT_BUFFER_CONFIG)
        if isinstance(st.get("buffer"), dict):
            cur.update(st["buffer"])
        cur["generation_paused"] = bool(paused)
        cur["generation_pause_reason"] = (reason or "Paused by user") if paused else None
        st["buffer"] = cur
        st["last_updated"] = now_ist().isoformat(timespec="seconds")
        atomic_write_json(state_path(root), st)
    log_event(root, "generation_paused" if paused else "generation_resumed", f"Content generation {'paused' if paused else 'resumed'}. Publishing state unchanged.")
    return cur


def _is_ai_in_cooldown(cfg: dict[str, Any], ref_now: datetime | None = None) -> tuple[bool, str | None]:
    raw = cfg.get("ai_cooldown_until")
    if not raw:
        return False, None
    try:
        until = datetime.fromisoformat(str(raw))
        now = ref_now or now_ist()
        if until.tzinfo is None:
            until = until.replace(tzinfo=IST)
        if now < until:
            return True, until.isoformat(timespec="seconds")
    except Exception:
        return False, None
    return False, None


def record_ai_failure(root: Path, error_message: str, *, cooldown_minutes: int | None = None) -> dict[str, Any]:
    with process_lock(root, "automation_state"):
        st = load_automation_state(root)
        cur = dict(DEFAULT_BUFFER_CONFIG)
        if isinstance(st.get("buffer"), dict):
            cur.update(st["buffer"])
        mins = int(cooldown_minutes if cooldown_minutes is not None else cur.get("ai_cooldown_minutes", 120))
        now = now_ist()
        until = now + timedelta(minutes=max(5, mins))
        cur["ai_cooldown_until"] = until.isoformat(timespec="seconds")
        cur["last_ai_error"] = str(error_message)[:280]
        cur["last_ai_error_at"] = now.isoformat(timespec="seconds")
        st["buffer"] = cur
        st["last_updated"] = now.isoformat(timespec="seconds")
        atomic_write_json(state_path(root), st)
    log_event(root, "ai_cooldown_started", f"AI cooldown until {cur['ai_cooldown_until']}: {cur['last_ai_error']}", level="WARNING")
    return cur


def clear_ai_cooldown(root: Path) -> dict[str, Any]:
    with process_lock(root, "automation_state"):
        st = load_automation_state(root)
        cur = dict(DEFAULT_BUFFER_CONFIG)
        if isinstance(st.get("buffer"), dict):
            cur.update(st["buffer"])
        cur["ai_cooldown_until"] = None
        st["buffer"] = cur
        st["last_updated"] = now_ist().isoformat(timespec="seconds")
        atomic_write_json(state_path(root), st)
    return cur


def _classify_ai_error(exc_or_msg: Any) -> bool:
    s = str(exc_or_msg).lower()
    return any(k in s for k in ("quota", "rate limit", "429", "exhausted", "unauthorized", "401", "auth", "unavailable", "credit", "billing", "timeout"))


def _eval_pack_day(root: Path, target_date: str) -> dict[str, Any]:
    """Evaluate a single date across regular + supplemental manifests without merging them on disk."""
    daily = root / "daily_content"
    matching_dirs: list[tuple[Path, dict[str, Any]]] = []
    if daily.is_dir():
        for mp in sorted(daily.glob("*/manifest.json")):
            try:
                mf = load_json_safe(mp)
            except Exception:
                continue
            sd = str(mf.get("scheduled_date") or mf.get("date") or mp.parent.name)
            if sd == target_date:
                matching_dirs.append((mp.parent, mf))

    if not matching_dirs:
        return {
            "date": target_date,
            "state": "missing",
            "ready": False,
            "generated": False,
            "approved": False,
            "scheduled": False,
            "incomplete_reasons": [],
            "pack_ids": [],
            "slots_summary": [],
            "has_reel": False,
            "has_carousel": False,
            "has_story": False,
        }

    # Combine slot view READ-ONLY (supplemental replaces superseded slot visually only)
    slot_map: dict[str, tuple[Path, dict[str, Any], bool]] = {}
    pack_ids: list[str] = []
    for pdir, mf in sorted(matching_dirs, key=lambda x: bool(x[1].get("supplemental"))):
        pack_ids.append(pdir.name)
        is_supp = bool(mf.get("supplemental"))
        for s in mf.get("slots", []):
            if s.get("approval_status") == "retired" or s.get("retired") or s.get("held_by_policy"):
                continue
            slot_map[str(s.get("slot_id") or "")] = (pdir, s, is_supp)

    incomplete_reasons: list[str] = []
    all_approved = True
    any_scheduled = False
    any_pending = False
    slots_summary: list[dict[str, Any]] = []
    has_reel = has_carousel = has_story = has_char_reel = False

    for sid in sorted(slot_map.keys()):
        pdir, s, is_supp = slot_map[sid]
        ct = str(s.get("content_type") or "")
        if sid == "05_Character_Reel_1030" or str(s.get("series_id") or "") == "character_daily":
            has_char_reel = True
        elif ct == "reel":
            has_reel = True
        elif ct == "carousel":
            has_carousel = True
        elif ct == "story":
            has_story = True

        # Media existence check
        media_paths = s.get("media_paths") or []
        if not media_paths:
            incomplete_reasons.append(f"{sid}: no media attached")
        for rel in media_paths:
            if not (pdir / rel).is_file():
                incomplete_reasons.append(f"{sid}: missing file {Path(rel).name}")

        # Mandatory Audio QC check for unpublished Reels
        if ct == "reel" and not s.get("published_confirmed"):
            qc_ok, qc_msg = check_pack_audio_qc_valid(pdir, s)
            if not qc_ok:
                incomplete_reasons.append(f"{sid}: Audio QC failed ({qc_msg})")

        ap_st = str(s.get("approval_status") or "pending_approval")
        pub_done = bool(s.get("published_confirmed"))
        if not pub_done and ap_st != "approved":
            all_approved = False
            if ap_st == "pending_approval":
                any_pending = True
            elif ap_st == "rejected":
                incomplete_reasons.append(f"{sid}: rejected")
        if not pub_done and ap_st == "approved":
            any_scheduled = True

        slots_summary.append({
            "slot_id": sid,
            "pack_id": pdir.name,
            "content_type": ct,
            "episode_id": s.get("episode_id"),
            "scheduled_time_ist": s.get("scheduled_time_ist"),
            "approval_status": ap_st,
            "published_confirmed": pub_done,
            "requires_manual_sticker": bool(s.get("requires_manual_sticker")),
            "supplemental": is_supp,
        })

    from content_policy import is_policy_effective
    pol_eff = is_policy_effective(root, target_date)
    if pol_eff:
        if not has_reel:
            incomplete_reasons.append("missing regular_reel (03_Reel_1930)")
    elif not (has_reel and has_carousel and has_story):
        missing_parts = [name for name, ok in (("reel", has_reel), ("carousel", has_carousel), ("story", has_story)) if not ok]
        incomplete_reasons.append(f"missing {', '.join(missing_parts)}")

    # Only require the Character Reel AFTER feature activation date (keeps 4-slot packs 100% compatible!)
    st_auto = load_automation_state(root)
    cs_cfg = st_auto.get("character_series") if isinstance(st_auto.get("character_series"), dict) else {}
    cs_enabled = bool(cs_cfg.get("enabled"))
    cs_act = cs_cfg.get("activation_date")
    if cs_enabled and cs_act and target_date >= str(cs_act) and not has_char_reel:
        incomplete_reasons.append("missing character_reel (05_Character_Reel_1030)")

    if incomplete_reasons:
        state = "incomplete"
        ready = False
    elif all_approved:
        state = "approved"
        ready = True
    else:
        state = "pending_approval"
        ready = False

    return {
        "date": target_date,
        "state": state,
        "ready": ready,
        "generated": True,
        "approved": all_approved and not incomplete_reasons,
        "scheduled": any_scheduled and not incomplete_reasons,
        "pending_approval": any_pending,
        "incomplete_reasons": incomplete_reasons,
        "pack_ids": pack_ids,
        "slots_summary": slots_summary,
        "has_reel": has_reel,
        "has_character_reel": has_char_reel,
        "has_carousel": has_carousel,
        "has_story": has_story,
    }


def compute_buffer_status(root: Path, *, base_date: date | None = None, horizon_days: int | None = None) -> dict[str, Any]:
    """Dynamically calculate rolling content buffer status from actual manifests & QC."""
    cfg = get_buffer_config(root)
    target = int(cfg["target_days"])
    threshold = int(cfg["replenish_threshold"])
    start_day = (base_date or now_ist().date()) + timedelta(days=1)
    span = max(target, int(horizon_days or target))

    all_days = [_eval_pack_day(root, (start_day + timedelta(days=i)).isoformat()) for i in range(span)]
    window_days = all_days[:target]

    ready_count = sum(1 for d in window_days if d["ready"])
    generated_count = sum(1 for d in window_days if d["generated"])
    approved_count = sum(1 for d in window_days if d["approved"])
    scheduled_count = sum(1 for d in window_days if d["scheduled"])
    pending_count = sum(1 for d in window_days if d["state"] == "pending_approval")
    incomplete_count = sum(1 for d in window_days if d["state"] == "incomplete")
    missing_dates = [d["date"] for d in window_days if d["state"] == "missing"]
    incomplete_dates = [d["date"] for d in window_days if d["state"] == "incomplete"]

    cooldown_active, cooldown_until = _is_ai_in_cooldown(cfg)
    needs_replenishment = ready_count < threshold

    try:
        disk_free_gb = round(shutil.disk_usage(root).free / (1024 ** 3), 1)
    except Exception:
        disk_free_gb = None

    return {
        "enabled": bool(cfg["enabled"]),
        "target_days": target,
        "replenish_threshold": threshold,
        "ready_days": ready_count,
        "generated_days": generated_count,
        "approved_days": approved_count,
        "scheduled_days": scheduled_count,
        "pending_approval_days": pending_count,
        "incomplete_days": incomplete_count,
        "missing_days": len(missing_dates),
        "missing_dates": missing_dates,
        "incomplete_dates": incomplete_dates,
        "needs_replenishment": needs_replenishment,
        "summary_label": f"{ready_count} of {target} upcoming day{'s' if target != 1 else ''} ready",
        "generation_paused": bool(cfg["generation_paused"]),
        "generation_pause_reason": cfg.get("generation_pause_reason"),
        "ai_status": {
            "in_cooldown": cooldown_active,
            "cooldown_until": cooldown_until,
            "last_error": cfg.get("last_ai_error"),
            "last_error_at": cfg.get("last_ai_error_at"),
            "quota_visibility": "unavailable_from_provider",
        },
        "disk_free_gb": disk_free_gb,
        "disk_ok": (disk_free_gb is None or disk_free_gb >= float(cfg.get("min_free_disk_gb", 5.0))),
        "days": all_days,
        "window_days": window_days,
        "active_job": load_job_state(root),
    }


def allocate_missing_dates(
    root: Path,
    mode: str,
    *,
    base_date: date | None = None,
    selected_date: str | None = None,
) -> list[str]:
    """Return ordered missing dates to generate without overwriting existing/approved packs."""
    cfg = get_buffer_config(root)
    start_day = (base_date or now_ist().date()) + timedelta(days=1)
    if mode == "selected_date":
        if not selected_date or not re.match(r"^\d{4}-\d{2}-\d{2}$", selected_date):
            raise ValueError("selected_date must be YYYY-MM-DD.")
        ev = _eval_pack_day(root, selected_date)
        return [] if ev["state"] != "missing" else [selected_date]
    if mode == "next_day":
        max_needed, horizon = 1, 14
    elif mode == "days_3":
        max_needed, horizon = 3, 14
    elif mode == "days_7":
        max_needed, horizon = 7, 21
    elif mode == "fill_buffer":
        max_needed, horizon = int(cfg["target_days"]), int(cfg["target_days"])
    else:
        raise ValueError(f"Unknown batch mode: {mode}")

    picked: list[str] = []
    for i in range(horizon):
        ds = (start_day + timedelta(days=i)).isoformat()
        ev = _eval_pack_day(root, ds)
        if ev["state"] == "missing":
            picked.append(ds)
            if len(picked) >= max_needed:
                break
    return picked


def validate_batch_briefs(briefs: list[dict[str, Any]], root: Path) -> tuple[list[dict[str, Any]], list[str]]:
    """Validate structured AI research briefs against accuracy & anti-repetition rules."""
    ep_hist = load_json_safe(root / "episode_history.json", {"episodes": []})
    used_jp = {ch for e in ep_hist.get("episodes", []) for ch in (e.get("japanese_characters") or [])}
    used_slugs = {str(e.get("slug") or "").lower() for e in ep_hist.get("episodes", [])}
    saved = load_saved_briefs(root)
    for sb in saved:
        if sb.get("jp_hero"):
            used_jp.add(sb["jp_hero"])

    required = ("slug_base", "title", "category", "jp_hero", "reading", "romaji", "meaning", "hook", "source_url")
    valid: list[dict[str, Any]] = []
    errors: list[str] = []
    seen_batch: set[str] = set()

    for idx, b in enumerate(briefs):
        if not isinstance(b, dict):
            errors.append(f"Brief #{idx+1}: not an object")
            continue
        missing = [k for k in required if not str(b.get(k) or "").strip()]
        if missing:
            errors.append(f"Brief #{idx+1}: missing {', '.join(missing)}")
            continue
        jp = str(b["jp_hero"]).strip()
        slug = re.sub(r"[^a-z0-9_]", "_", str(b["slug_base"]).lower().strip())
        src = str(b["source_url"]).strip()
        if not src.startswith("https://"):
            errors.append(f"Brief '{jp}': source_url must be https://")
            continue
        if jp in used_jp or jp in seen_batch:
            errors.append(f"Brief '{jp}': duplicate Japanese topic")
            continue
        if any(slug in us for us in used_slugs):
            errors.append(f"Brief '{slug}': slug already exists in history")
            continue
        if not re.search(r"[\u3040-\u30ff\u4e00-\u9faf]", jp):
            errors.append(f"Brief '{jp}': jp_hero contains no Japanese characters")
            continue
        seen_batch.add(jp)
        b_clean = dict(b)
        b_clean["slug_base"] = slug
        b_clean["validated_at_ist"] = now_ist().isoformat(timespec="seconds")
        valid.append(b_clean)

    return valid, errors


def load_saved_briefs(root: Path) -> list[dict[str, Any]]:
    p = root / BRIEF_QUEUE_REL
    if not p.is_file():
        return []
    data = load_json_safe(p, {"briefs": []})
    return data.get("briefs", []) if isinstance(data, dict) else []


def save_validated_briefs(root: Path, briefs: list[dict[str, Any]]) -> int:
    p = root / BRIEF_QUEUE_REL
    p.parent.mkdir(parents=True, exist_ok=True)
    existing = load_saved_briefs(root)
    existing_jp = {str(b.get("jp_hero") or "") for b in existing}
    added = 0
    for b in briefs:
        jp = str(b.get("jp_hero") or "")
        if jp and jp not in existing_jp:
            existing.append(b)
            existing_jp.add(jp)
            added += 1
    atomic_write_json(p, {"updated_at_ist": now_ist().isoformat(timespec="seconds"), "briefs": existing})
    return added


def pop_next_saved_brief(root: Path) -> dict[str, Any] | None:
    p = root / BRIEF_QUEUE_REL
    if not p.is_file():
        return None
    data = load_json_safe(p, {"briefs": []})
    briefs = data.get("briefs", [])
    if not briefs:
        return None
    chosen = briefs.pop(0)
    data["briefs"] = briefs
    data["updated_at_ist"] = now_ist().isoformat(timespec="seconds")
    atomic_write_json(p, data)
    return chosen


def load_job_state(root: Path) -> dict[str, Any] | None:
    p = root / JOB_STATE_REL
    if not p.is_file():
        return None
    try:
        data = load_json_safe(p)
        if not isinstance(data, dict):
            return None
        # Detect active cross-process lock even if job state file was written by CLI/scheduled task
        lock_file = root / "logs" / "locks" / "content_generation.lock"
        if data.get("status") == "running" and not lock_file.is_file() and not _ACTIVE_THREAD_RUNNING:
            # Check age to avoid race during startup
            fin = data.get("last_updated") or data.get("started_at_ist")
            try:
                if fin and (now_ist() - datetime.fromisoformat(str(fin))).total_seconds() > 30:
                    data["stale"] = True
            except Exception:
                pass
        return data
    except Exception:
        return None


def _save_job_state(root: Path, state: dict[str, Any]) -> None:
    p = root / JOB_STATE_REL
    p.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(p, state)


def preview_buffer_plan(
    root: Path,
    mode: str,
    *,
    base_date: date | None = None,
    selected_date: str | None = None,
) -> dict[str, Any]:
    cfg = get_buffer_config(root)
    dates = allocate_missing_dates(root, mode, base_date=base_date, selected_date=selected_date)
    saved = load_saved_briefs(root)
    cooldown_active, cooldown_until = _is_ai_in_cooldown(cfg)
    return {
        "mode": mode,
        "dates_to_generate": dates,
        "count": len(dates),
        "saved_briefs_available": len(saved),
        "generation_paused": bool(cfg["generation_paused"]),
        "ai_in_cooldown": cooldown_active,
        "ai_cooldown_until": cooldown_until,
    }


def _pick_unused_fallback_count(root: Path, fallback_bank_path: Path | None = None) -> int:
    bank_path = fallback_bank_path or (DEFAULT_ROOT / "mochi_studio_v2" / "config" / "lesson_bank.json")
    if not bank_path.is_file():
        return 0
    bank = load_json_safe(bank_path, {"lessons": []}).get("lessons", [])
    ep_hist = load_json_safe(root / "episode_history.json", {"episodes": []})
    used_jp = {ch for e in ep_hist.get("episodes", []) for ch in (e.get("japanese_characters") or [])}
    return sum(1 for les in bank if les.get("jp_hero") not in used_jp)


def run_buffer_batch(
    root: Path,
    mode: str,
    *,
    base_date: date | None = None,
    selected_date: str | None = None,
    resume_job: bool = False,
    allow_fallback: bool = True,
    research_fn: Callable[[list[str]], list[dict[str, Any]]] | None = None,
    day_generator_fn: Callable[[Path, str, dict[str, Any] | None], dict[str, Any]] | None = None,
    fallback_bank_path: Path | None = None,
) -> dict[str, Any]:
    """Sequential, quota-aware, resumable batch generator.

    NEVER compromises per-episode quality: calls `day_generator_fn` (or the full
    `generate_daily_pack` pipeline) one complete episode at a time.
    """
    cfg = get_buffer_config(root)
    if cfg.get("generation_paused"):
        return {"ok": False, "skipped": True, "reason": "Content generation is paused (publishing remains unaffected)."}

    try:
        free_gb = shutil.disk_usage(root).free / (1024 ** 3)
        if free_gb < float(cfg.get("min_free_disk_gb", 5.0)):
            return {"ok": False, "skipped": True, "reason": f"Low disk space ({free_gb:.1f} GB free; minimum {cfg['min_free_disk_gb']} GB required)."}
    except Exception:
        pass

    prev_job = load_job_state(root) if resume_job else None
    if prev_job and prev_job.get("status") in ("interrupted", "running") and prev_job.get("remaining_dates"):
        dates = list(prev_job["remaining_dates"])
        completed = list(prev_job.get("completed_dates") or [])
    else:
        dates = allocate_missing_dates(root, mode, base_date=base_date, selected_date=selected_date)
        completed = []

    if not dates:
        return {"ok": True, "skipped": True, "reason": "Buffer already covers target dates — no generation needed.", "completed_dates": completed}

    # Acquire exclusive generation lock so concurrent jobs never overlap
    try:
        lock_ctx = process_lock(root, "content_generation", timeout_seconds=0.5)
        lock_ctx.__enter__()
    except LockBusyError:
        return {"ok": False, "skipped": True, "reason": "Another generation job is already running."}

    try:
        job = {
            "mode": mode,
            "status": "running",
            "started_at_ist": now_ist().isoformat(timespec="seconds"),
            "requested_dates": list(dates),
            "remaining_dates": list(dates),
            "completed_dates": list(completed),
            "errors": [],
            "used_fallback_count": 0,
        }
        _save_job_state(root, job)

        # Single batch research call if needed & AI not in cooldown
        saved_briefs = load_saved_briefs(root)
        cooldown_active, cooldown_until = _is_ai_in_cooldown(cfg)
        if research_fn and len(saved_briefs) < len(dates) and not cooldown_active:
            try:
                raw_briefs = research_fn(dates)
                valid_briefs, b_errors = validate_batch_briefs(raw_briefs or [], root)
                if valid_briefs:
                    save_validated_briefs(root, valid_briefs)
                if b_errors:
                    job["errors"].extend([f"Research validation: {e}" for e in b_errors])
            except Exception as exc:
                tb_str = traceback.format_exc()
                err_txt = f"{type(exc).__name__}: {exc}"
                log_event(
                    root,
                    "buffer_research_failed",
                    f"Batch research failed: {err_txt}",
                    level="ERROR",
                    details={"error_type": type(exc).__name__, "traceback": tb_str[-2500:]},
                )
                if _classify_ai_error(exc):
                    record_ai_failure(root, str(exc))
                    cooldown_active = True
                    job["errors"].append(f"AI unavailable (cooldown started): {err_txt}")
                else:
                    job["errors"].append(f"Research error: {err_txt}")

        if day_generator_fn is None:
            from auto_daily_generator import generate_daily_pack

            def _default_gen(r: Path, ds: str, brief: dict[str, Any] | None) -> dict[str, Any]:
                return generate_daily_pack(
                    r,
                    target_date=ds,
                    dry_plan_only=False,
                    custom_brief=brief,
                    _lock_held=True,
                )

            day_generator_fn = _default_gen

        unused_fb = _pick_unused_fallback_count(root, fallback_bank_path)

        for ds in list(dates):
            # Re-check generation pause between episodes
            if is_generation_paused(root):
                job["status"] = "interrupted"
                job["errors"].append("Paused by user between episodes.")
                _save_job_state(root, job)
                break

            # Never overwrite an existing/approved/published pack
            ev = _eval_pack_day(root, ds)
            if ev["generated"]:
                job["remaining_dates"].remove(ds)
                continue

            brief = pop_next_saved_brief(root)
            if brief is None and (not allow_fallback or unused_fb <= 0):
                job["status"] = "postponed"
                job["errors"].append(f"No validated briefs or unused fallback lessons remaining for {ds}. Generation postponed.")
                _save_job_state(root, job)
                break

            try:
                res = day_generator_fn(root, ds, brief)
                if not isinstance(res, dict):
                    raise RuntimeError(f"Day generator returned invalid result type: {type(res).__name__}")
                if res.get("skipped") and not res.get("ok"):
                    job["errors"].append(f"{ds}: skipped ({res.get('reason')})")
                else:
                    job["completed_dates"].append(ds)
                    # Only decrement fallback inventory when fallback was ACTUALLY used
                    # (never double-count days fulfilled by live agy research!).
                    used_fb_actual = res.get("used_fallback")
                    if used_fb_actual is None:
                        src_mode = str(res.get("source_mode") or "").lower()
                        used_fb_actual = (brief is None) and ("agy" not in src_mode) and ("research" not in src_mode) and (allow_fallback and unused_fb > 0)
                    if used_fb_actual:
                        unused_fb = max(0, unused_fb - 1)
                        job["used_fallback_count"] += 1
                job["remaining_dates"].remove(ds)
                _save_job_state(root, job)
            except Exception as exc:
                tb_str = traceback.format_exc()
                err_txt = f"{type(exc).__name__}: {exc}"
                job["status"] = "interrupted"
                job["errors"].append(f"{ds}: {err_txt}")
                job["last_error_type"] = type(exc).__name__
                job["last_traceback_tail"] = tb_str[-1800:]
                log_event(
                    root,
                    "buffer_generation_failed",
                    f"Generation interrupted for {ds}: {err_txt}",
                    level="ERROR",
                    details={"date": ds, "error_type": type(exc).__name__, "traceback": tb_str[-3000:]},
                )
                if _classify_ai_error(exc):
                    record_ai_failure(root, str(exc))
                _save_job_state(root, job)
                break

        if job["status"] == "running":
            job["status"] = "completed"
        job["finished_at_ist"] = now_ist().isoformat(timespec="seconds")
        _save_job_state(root, job)
        return {"ok": job["status"] == "completed", "job": job}
    finally:
        lock_ctx.__exit__(None, None, None)


def start_buffer_job_async(root: Path, mode: str, *, selected_date: str | None = None) -> dict[str, Any]:
    """Launch a confirmed buffer batch in a single background daemon thread."""
    global _ACTIVE_THREAD_RUNNING
    with _JOB_LOCK:
        if _ACTIVE_THREAD_RUNNING:
            return {"ok": False, "error": "A batch generation job is already running."}
        cfg = get_buffer_config(root)
        if cfg.get("generation_paused"):
            return {"ok": False, "error": "Content generation is paused."}
        dates = allocate_missing_dates(root, mode, selected_date=selected_date)
        if not dates:
            return {"ok": True, "started": False, "message": "No missing buffer days to generate."}
        _ACTIVE_THREAD_RUNNING = True

    def _runner() -> None:
        global _ACTIVE_THREAD_RUNNING
        try:
            run_buffer_batch(root, mode, selected_date=selected_date, resume_job=(mode == "resume"))
        finally:
            with _JOB_LOCK:
                _ACTIVE_THREAD_RUNNING = False

    threading.Thread(target=_runner, daemon=True, name="mochi-buffer-batch").start()
    return {"ok": True, "started": True, "dates": dates, "message": f"Started sequential generation for {len(dates)} day(s)."}
