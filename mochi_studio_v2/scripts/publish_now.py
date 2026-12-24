#!/usr/bin/env python3
"""Safe single-item "Publish Now" orchestration for MochiTeaches Studio.

Safety invariants:
- ONLY supports approved Reels, approved Carousels, and approved Answer Stories
  (`04_Story_2100`) whose matching Question Story is confirmed posted.
- NEVER supports manual native-sticker Question Stories (`01_Story_0900` /
  `requires_manual_sticker: true`).
- Uses a ONE-TIME timing override (`max_delay_minutes=None`) for the single
  explicitly confirmed item ONLY — never alters global scheduled tasks or
  global scheduling guards.
- Preserves approval, Audio QC, credential validation, publishing lock, R2
  hosting provider, and cross-date duplicate protection.
- Blocks repeated clicks and concurrent publication via an in-process thread
  guard AND the cross-process `instagram_publish` file lock.
- Blocks retrying uncertain (`uncertain_manual_check_required`) or
  `sync_pending` publishes until manually reconciled.
- Persists job progress across refreshes/devices in `logs/publish_job_state.json`.
"""

from __future__ import annotations

import threading
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from audio_qc import check_pack_audio_qc_valid
from automation_core import (
    atomic_write_json,
    is_automation_paused,
    is_question_story_confirmed,
    load_json_safe,
    log_event,
    now_ist,
)

PUBLISH_JOB_REL = Path("logs") / "publish_job_state.json"
_PUBLISH_THREAD_LOCK = threading.Lock()
_ACTIVE_PUBLISH_RUNNING = False


def load_publish_job_state(root: Path) -> dict[str, Any] | None:
    p = root / PUBLISH_JOB_REL
    if not p.is_file():
        return None
    try:
        data = load_json_safe(p)
        if not isinstance(data, dict):
            return None
        # Detect stale "running" state if process crashed/restarted without releasing lock
        lock_file = root / "logs" / "locks" / "instagram_publish.lock"
        if data.get("status") == "running" and not lock_file.is_file() and not _ACTIVE_PUBLISH_RUNNING:
            started = data.get("started_at_ist")
            stale = True
            if started:
                try:
                    age = (now_ist() - datetime.fromisoformat(str(started))).total_seconds()
                    stale = age > 10.0
                except Exception:
                    stale = True
            if stale:
                data = dict(data)
                data["stale"] = True
        return data
    except Exception:
        return None


def _save_publish_job_state(root: Path, payload: dict[str, Any]) -> None:
    atomic_write_json(root / PUBLISH_JOB_REL, payload, stamp_updated=True)


def clear_publish_job_state(root: Path) -> dict[str, Any]:
    cur = load_publish_job_state(root)
    if cur and cur.get("status") == "running" and not cur.get("stale"):
        raise ValueError("Cannot dismiss while a publish job is actively running.")
    p = root / PUBLISH_JOB_REL
    if p.exists():
        p.unlink()
    return {"ok": True, "message": "Publish status dismissed"}


def _slot_is_publish_now_supported(slot: dict[str, Any]) -> tuple[bool, str | None]:
    ctype = str(slot.get("content_type") or "").lower()
    slot_id = str(slot.get("slot_id") or "")
    if slot.get("requires_manual_sticker") or slot_id == "01_Story_0900":
        return False, "Manual native-sticker Question Stories must be posted directly in the Instagram app."
    if ctype == "reel":
        return True, None
    if ctype == "carousel":
        return True, None
    if ctype == "story" and slot_id == "04_Story_2100":
        return True, None
    return False, f"Publish Now does not support {ctype or 'unknown'} slot '{slot_id}'."


def check_publish_now_eligibility(
    root: Path,
    pack_id: str,
    slot_id: str,
    *,
    ignore_active_job: bool = False,
) -> dict[str, Any]:
    """Read-only server-side eligibility check for a single slot."""
    if not pack_id or "/" in pack_id or "\\" in pack_id or ".." in pack_id:
        return {"eligible": False, "supported": False, "reason": "Invalid pack_id."}
    pack_dir = root / "daily_content" / pack_id
    mf_path = pack_dir / "manifest.json"
    if not mf_path.is_file():
        return {"eligible": False, "supported": False, "reason": f"Pack not found: {pack_id}"}
    mf = load_json_safe(mf_path)
    slot = next((s for s in mf.get("slots", []) if s.get("slot_id") == slot_id), None)
    if not slot:
        return {"eligible": False, "supported": False, "reason": f"Slot not found: {slot_id}"}

    supported, unsup_reason = _slot_is_publish_now_supported(slot)
    if not supported:
        return {"eligible": False, "supported": False, "reason": unsup_reason}

    slot_key = str(slot.get("slot_key") or "")
    pub_status_low = str(slot.get("publishing_status") or "").lower()
    if slot.get("retired") or pub_status_low.startswith(("moved_", "retired")):
        return {
            "eligible": False,
            "supported": False,
            "reason": slot.get("retired_reason") or f"Slot is retired ({slot.get('publishing_status')}).",
        }
    if slot.get("held_by_policy"):
        return {
            "eligible": False,
            "supported": False,
            "reason": slot.get("held_reason") or "Held by active content policy.",
        }
    from content_policy import is_slot_enabled_by_policy
    _sd_pn = str(slot.get("scheduled_at_iso") or "")[:10] or str(mf.get("scheduled_date") or mf.get("date") or "")
    _wk_pn = bool(mf.get("is_weekly_revision") or slot.get("is_weekly_revision") or str(mf.get("series_id") or "") == "weekly_revision")
    _pol_ok, _pol_rsn = is_slot_enabled_by_policy(root, _sd_pn, slot_id, slot.get("content_type"), is_weekly_revision=_wk_pn)
    if not _pol_ok:
        return {"eligible": False, "supported": False, "reason": _pol_rsn}
    pub_log = load_json_safe(root / "publishing_log.json", {"slots": {}})
    prev = (pub_log.get("slots") or {}).get(slot_key)

    if slot.get("published_confirmed") or (prev and prev.get("status") == "published"):
        return {
            "eligible": False,
            "supported": True,
            "reason": "Already published on Instagram.",
            "ig_media_id": (prev or {}).get("ig_media_id") or slot.get("ig_media_id"),
        }
    if prev and prev.get("status") == "uncertain_manual_check_required":
        return {
            "eligible": False,
            "supported": True,
            "requires_reconciliation": True,
            "reason": "Previous publish outcome was uncertain — verify and reconcile on Instagram before retrying.",
        }
    if prev and prev.get("sync_pending"):
        return {
            "eligible": False,
            "supported": True,
            "requires_reconciliation": True,
            "reason": "Previous publish succeeded on Instagram but local sync is pending — reconcile before retrying.",
        }
    if mf.get("approval_status") != "approved" or slot.get("approval_status") != "approved":
        return {"eligible": False, "supported": True, "reason": "Content must be approved before using Publish Now."}

    is_char_slot = slot_id == "05_Character_Reel_1030" or str(slot.get("series_id") or "") == "character_daily"
    if is_char_slot:
        from automation_core import load_automation_state
        st_cs = load_automation_state(root)
        cs_cfg = st_cs.get("character_series") if isinstance(st_cs.get("character_series"), dict) else {}
        if not bool(cs_cfg.get("enabled")):
            return {"eligible": False, "supported": True, "reason": "Character Series is disabled."}
        if slot.get("requires_human_pronunciation_review") and not slot.get("pronunciation_confirmed"):
            return {"eligible": False, "supported": True, "reason": "Confirm Japanese pronunciation review first."}

    if slot_id == "04_Story_2100" and not is_question_story_confirmed(root, pack_id, "01_Story_0900"):
        return {
            "eligible": False,
            "supported": True,
            "reason": "Confirm the matching morning Question Story was posted before publishing this Answer Story.",
        }

    # Cross-date duplicate check
    from instagram_publisher import _check_cross_date_duplicate
    cross_dup = _check_cross_date_duplicate(root, slot, pub_log)
    if cross_dup:
        return {"eligible": False, "supported": True, "reason": cross_dup}

    # Media files exist
    media_paths = slot.get("media_paths") or []
    missing = [rel for rel in media_paths if not (pack_dir / rel).is_file()]
    if not media_paths or missing:
        return {"eligible": False, "supported": True, "reason": f"Missing media file(s): {missing or 'none attached'}"}

    # Reel Audio QC check
    aqc_ok, aqc_msg = check_pack_audio_qc_valid(pack_dir, slot)
    if not aqc_ok:
        return {"eligible": False, "supported": True, "reason": f"Audio QC blocked publishing: {aqc_msg}"}

    # Automation pause gate
    if is_automation_paused(root):
        return {"eligible": False, "supported": True, "reason": "Publishing is currently paused — resume publishing in Settings first."}

    if not ignore_active_job:
        job = load_publish_job_state(root)
        lock_file = root / "logs" / "locks" / "instagram_publish.lock"
        if (job and job.get("status") == "running" and not job.get("stale")) or lock_file.is_file():
            return {"eligible": False, "supported": True, "reason": "Another publication is currently in progress."}

    return {
        "eligible": True,
        "supported": True,
        "reason": None,
        "pack_id": pack_id,
        "slot_id": slot_id,
        "slot_key": slot_key,
        "episode_id": slot.get("episode_id"),
        "content_type": slot.get("content_type"),
        "scheduled_at_iso": slot.get("scheduled_at_iso"),
        "scheduled_time_ist": slot.get("scheduled_time_ist"),
        "scheduled_date": mf.get("scheduled_date") or mf.get("date") or pack_id,
    }


def _classify_single_result(rec: dict[str, Any]) -> tuple[str, bool]:
    """Return (job_status, requires_reconciliation)."""
    if rec.get("status") == "uncertain_manual_check_required" or rec.get("sync_pending"):
        return "uncertain", True
    if rec.get("status") == "published":
        return "published", False
    if rec.get("status") == "failed" or rec.get("error"):
        return "failed", False
    if rec.get("blocked") or rec.get("skipped"):
        return "blocked", False
    return "failed", False


def execute_publish_now(
    root: Path,
    pack_id: str,
    slot_id: str,
    *,
    expected_slot_key: str | None = None,
    confirmed: bool = False,
    publish_fn: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run one confirmed Publish Now execution synchronously (used by background thread & tests)."""
    if not confirmed:
        raise ValueError("Explicit confirmation is required before Publish Now.")

    elig = check_publish_now_eligibility(root, pack_id, slot_id, ignore_active_job=True)
    if not elig.get("eligible"):
        raise ValueError(elig.get("reason") or "Slot is not eligible for Publish Now.")
    if expected_slot_key and elig.get("slot_key") != expected_slot_key:
        raise ValueError("Slot changed since confirmation dialog opened. Refresh and try again.")

    job: dict[str, Any] = {
        "status": "running",
        "stage": "publishing_to_instagram",
        "pack_id": pack_id,
        "slot_id": slot_id,
        "slot_key": elig["slot_key"],
        "episode_id": elig.get("episode_id"),
        "content_type": elig.get("content_type"),
        "original_scheduled_at_iso": elig.get("scheduled_at_iso"),
        "original_scheduled_date": elig.get("scheduled_date"),
        "original_scheduled_time_ist": elig.get("scheduled_time_ist"),
        "started_at_ist": now_ist().isoformat(timespec="seconds"),
        "finished_at_ist": None,
        "ig_media_id": None,
        "permalink": None,
        "published_at_ist": None,
        "error": None,
        "failure_stage": None,
        "sync_pending": False,
        "requires_reconciliation": False,
        "timing_override_used": True,
        "publish_trigger": "publish_now",
    }
    _save_publish_job_state(root, job)
    log_event(
        root,
        "publish_now_started",
        f"Publish Now confirmed for {pack_id}/{slot_id} ({elig.get('episode_id') or ''} {elig.get('content_type')}).",
        details={
            "slot_key": elig["slot_key"],
            "original_scheduled_at_iso": elig.get("scheduled_at_iso"),
            "timing_override_used": True,
        },
    )

    if publish_fn is None:
        from instagram_publisher import publish_slot

        def _default_publish() -> dict[str, Any]:
            return publish_slot(
                root,
                pack_id,
                slot_id,
                live=True,
                confirm_publish=True,
                max_delay_minutes=None,  # Single-item one-time timing override ONLY
                publish_trigger="publish_now",
                timing_override_used=True,
            )

        publish_fn = _default_publish

    try:
        rec = publish_fn()
        if not isinstance(rec, dict):
            raise RuntimeError(f"Publisher returned unexpected result type: {type(rec).__name__}")
        final_status, needs_recon = _classify_single_result(rec)
        job.update({
            "status": final_status,
            "stage": "done" if final_status == "published" else final_status,
            "finished_at_ist": now_ist().isoformat(timespec="seconds"),
            "ig_media_id": rec.get("ig_media_id"),
            "permalink": rec.get("permalink"),
            "published_at_ist": rec.get("published_at_ist"),
            "error": rec.get("sync_error") or rec.get("error") or rec.get("reason"),
            "failure_stage": rec.get("failure_stage"),
            "sync_pending": bool(rec.get("sync_pending")),
            "requires_reconciliation": needs_recon,
        })
        _save_publish_job_state(root, job)
        log_event(
            root,
            f"publish_now_{final_status}",
            f"Publish Now {final_status} for {pack_id}/{slot_id}" + (f": {job['error']}" if job.get("error") else ""),
            level="INFO" if final_status == "published" else ("CRITICAL" if needs_recon else "ERROR"),
            details={
                "slot_key": elig["slot_key"],
                "ig_media_id": job.get("ig_media_id"),
                "failure_stage": job.get("failure_stage"),
                "sync_pending": job.get("sync_pending"),
            },
        )
        return {"ok": final_status == "published", "job": job, "result": rec}
    except Exception as exc:
        tb_str = traceback.format_exc()
        job.update({
            "status": "failed",
            "stage": "failed",
            "finished_at_ist": now_ist().isoformat(timespec="seconds"),
            "error": f"{type(exc).__name__}: {exc}",
            "failure_stage": "unexpected_exception",
        })
        _save_publish_job_state(root, job)
        log_event(
            root,
            "publish_now_exception",
            f"Publish Now raised for {pack_id}/{slot_id}: {job['error']}",
            level="ERROR",
            details={"slot_key": elig["slot_key"], "traceback": tb_str[-2500:]},
        )
        return {"ok": False, "job": job, "error": job["error"]}


def start_publish_now_async(
    root: Path,
    pack_id: str,
    slot_id: str,
    *,
    expected_slot_key: str | None = None,
    confirmed: bool = False,
    publish_fn: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Validate eligibility and launch a single Publish Now background thread."""
    global _ACTIVE_PUBLISH_RUNNING
    if not confirmed:
        raise ValueError("Explicit confirmation is required before Publish Now.")

    with _PUBLISH_THREAD_LOCK:
        if _ACTIVE_PUBLISH_RUNNING:
            raise ValueError("A Publish Now job is already running. Wait for it to finish.")
        elig = check_publish_now_eligibility(root, pack_id, slot_id)
        if not elig.get("eligible"):
            raise ValueError(elig.get("reason") or "Slot is not eligible for Publish Now.")
        if expected_slot_key and elig.get("slot_key") != expected_slot_key:
            raise ValueError("Slot changed since confirmation dialog opened. Refresh and try again.")
        _ACTIVE_PUBLISH_RUNNING = True
        _save_publish_job_state(root, {
            "status": "running",
            "stage": "starting",
            "pack_id": pack_id,
            "slot_id": slot_id,
            "slot_key": elig["slot_key"],
            "episode_id": elig.get("episode_id"),
            "content_type": elig.get("content_type"),
            "original_scheduled_at_iso": elig.get("scheduled_at_iso"),
            "original_scheduled_date": elig.get("scheduled_date"),
            "original_scheduled_time_ist": elig.get("scheduled_time_ist"),
            "started_at_ist": now_ist().isoformat(timespec="seconds"),
            "finished_at_ist": None,
            "ig_media_id": None,
            "permalink": None,
            "published_at_ist": None,
            "error": None,
            "failure_stage": None,
            "sync_pending": False,
            "requires_reconciliation": False,
            "timing_override_used": True,
            "publish_trigger": "publish_now",
        })

    def _runner() -> None:
        global _ACTIVE_PUBLISH_RUNNING
        try:
            execute_publish_now(
                root,
                pack_id,
                slot_id,
                expected_slot_key=expected_slot_key,
                confirmed=True,
                publish_fn=publish_fn,
            )
        finally:
            with _PUBLISH_THREAD_LOCK:
                _ACTIVE_PUBLISH_RUNNING = False

    threading.Thread(target=_runner, daemon=True, name="mochi-publish-now").start()
    return {
        "ok": True,
        "started": True,
        "pack_id": pack_id,
        "slot_id": slot_id,
        "slot_key": elig["slot_key"],
        "message": f"Publishing {elig.get('episode_id') or ''} {str(elig.get('content_type') or '').title()} now… (original scheduled run will be skipped automatically)".strip(),
    }
