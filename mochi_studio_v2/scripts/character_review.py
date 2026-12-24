#!/usr/bin/env python3
"""Independent Review State & Actions for MochiTeaches Character Series Previews.

Strictly isolated from production `character_history.json`, `episode_history.json`,
`content_calendar.json`, `publishing_log.json`, and `automation_state.json`.
Approval NEVER schedules or publishes anything while `character_series.enabled` is false.
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

from automation_core import (
    DEFAULT_ROOT,
    atomic_write_json,
    load_automation_state,
    load_json_safe,
    log_event,
    now_ist,
    process_lock,
)

BATCH_REL = Path("mochi_studio_v2") / "character_series" / "review_batches" / "week_01_v2"
STATE_REL = Path("character_review_state.json")
REGEN_JOB_REL = Path("logs") / "character_regen_job.json"
ALLOWED_EXTS = {".mp4", ".png", ".jpg", ".jpeg", ".webp", ".json", ".txt", ".md"}

# Proposed preview-only Calendar mapping (NOT scheduled, zero CH numbers allocated).
PROPOSED_PREVIEW_DATES: dict[str, str] = {
    "day_01_hiragana_a": "2026-12-25",
    "day_02_hiragana_i": "2026-12-26",
    "day_03_hiragana_u": "2026-12-27",
    "day_04_hiragana_e": "2026-12-28",
    "day_05_hiragana_o": "2026-12-29",
    "day_06_katakana_a": "2026-12-30",
    "day_07_katakana_i": "2026-12-31",
}
PROPOSED_TIME_IST = "10:30"

_REGEN_LOCK = threading.Lock()
_REGEN_RUNNING = False


def get_batch_dir(root: Path) -> Path:
    cand = root / BATCH_REL
    if cand.is_dir():
        return cand
    return DEFAULT_ROOT / BATCH_REL


def _state_path(root: Path) -> Path:
    return root / STATE_REL


def _load_review_state(root: Path) -> dict[str, Any]:
    data = load_json_safe(_state_path(root), {"schema_version": "1.0", "items": {}})
    if not isinstance(data, dict) or not isinstance(data.get("items"), dict):
        return {"schema_version": "1.0", "items": {}}
    return data


def _save_review_state(root: Path, data: dict[str, Any]) -> None:
    data["last_updated_ist"] = now_ist().isoformat(timespec="seconds")
    atomic_write_json(_state_path(root), data, stamp_updated=False)


def _is_series_enabled(root: Path) -> bool:
    st = load_automation_state(root)
    cs = st.get("character_series")
    if isinstance(cs, dict) and "enabled" in cs:
        return bool(cs["enabled"])
    return bool(st.get("character_series_enabled", False))


def list_character_review_items(root: Path) -> dict[str, Any]:
    """Return all v2 review-batch Reels (7 sequence + 1 山 reference) with QC & independent approval state."""
    batch_dir = get_batch_dir(root)
    rev_state = _load_review_state(root)
    items_state = rev_state.get("items") or {}
    summary = load_json_safe(batch_dir / "batch_summary.json", {})
    reels_raw = summary.get("reels") or []
    enabled = _is_series_enabled(root)

    out_items: list[dict[str, Any]] = []
    for raw in reels_raw:
        folder = str(raw.get("folder") or "").strip()
        if not folder or "/" in folder or "\\" in folder or ".." in folder:
            continue
        item_dir = batch_dir / folder
        if not item_dir.is_dir():
            continue
        mf = load_json_safe(item_dir / "preview_manifest.json", raw)
        lesson = load_json_safe(item_dir / "lesson.json", {})
        aqc = load_json_safe(item_dir / "audio_qc_report.json", {})
        qc = load_json_safe(item_dir / "qc_report.json", {})
        vor = load_json_safe(item_dir / "visual_overflow_report.json", {})
        src_ref = load_json_safe(item_dir / "source_references.json", {})
        script = load_json_safe(item_dir / "script.json", {})
        cap_file = item_dir / "caption.txt"
        pin_file = item_dir / "pinned_comment.txt"
        notes_file = item_dir / "educational_notes.md"

        st_rec = items_state.get(folder) if isinstance(items_state.get(folder), dict) else {}
        cap_txt = st_rec.get("caption_override")
        if cap_txt is None:
            cap_txt = cap_file.read_text(encoding="utf-8") if cap_file.is_file() else ""
        pin_txt = st_rec.get("pinned_comment_override")
        if pin_txt is None:
            pin_txt = pin_file.read_text(encoding="utf-8") if pin_file.is_file() else ""
        notes_txt = notes_file.read_text(encoding="utf-8") if notes_file.is_file() else ""

        mp4_p = item_dir / "upload_ready.mp4"
        cover_p = item_dir / "cover.png"
        sheet_p = item_dir / "contact_sheet.png"
        sz_p = item_dir / "safe_zone_check.png"
        is_ref = bool(mf.get("is_reference") or folder == "kanji_reference_yama")
        human_req = bool(aqc.get("human_review_required", mf.get("human_review_required", False)))
        audio_ok = bool(aqc.get("passed", mf.get("audio_qc_passed", False)))
        video_ok = bool(qc.get("all_passed", mf.get("video_qc_passed", False)))
        overflow_cnt = len(vor.get("issues") or [])
        pron_confirmed = bool(st_rec.get("pronunciation_confirmed", False))
        approval_status = str(st_rec.get("approval_status") or "pending_review")

        out_items.append({
            "folder": folder,
            "preview_id": mf.get("preview_id") or lesson.get("preview_id") or folder,
            "day_index": int(mf.get("day_index") or 0),
            "is_reference": is_ref,
            "character": mf.get("character") or lesson.get("character") or "",
            "script_type": mf.get("script_type") or lesson.get("script_type") or "",
            "header_pill": mf.get("header_pill") or folder,
            "reading_display": mf.get("reading_display") or lesson.get("reading") or "",
            "example_word": mf.get("example_word") or lesson.get("example_word") or "",
            "example_kanji": lesson.get("example_kanji") or "",
            "example_romaji": lesson.get("example_romaji") or "",
            "example_meaning": mf.get("example_meaning") or lesson.get("example_meaning") or "",
            "meaning_when_applicable": lesson.get("meaning_when_applicable"),
            "stroke_count": mf.get("stroke_count") or lesson.get("stroke_count"),
            "stroke_source": lesson.get("stroke_source") or src_ref.get("kanjivg_source") or "",
            "origin_badge": lesson.get("origin_badge") or "",
            "historical_origin": lesson.get("historical_origin") or src_ref.get("historical_origin_note") or "",
            "pronunciation_note": lesson.get("pronunciation_note") or "",
            "next_lesson": mf.get("next_lesson") or "",
            "quiz_answer": mf.get("quiz_answer") or "",
            "sources": src_ref.get("urls") or [],
            "duration_s": mf.get("duration_s") or qc.get("duration_s"),
            "size_mb": mf.get("size_mb"),
            "loudness_lufs": mf.get("loudness_lufs") or (qc.get("loudness") or {}).get("integrated_lufs"),
            "true_peak_dbfs": mf.get("true_peak_dbfs") or (qc.get("loudness") or {}).get("true_peak_dbfs"),
            "mp4_url": f"/character-media/{folder}/upload_ready.mp4" if mp4_p.is_file() else None,
            "cover_url": f"/character-media/{folder}/cover.png" if cover_p.is_file() else None,
            "contact_sheet_url": f"/character-media/{folder}/contact_sheet.png" if sheet_p.is_file() else None,
            "safe_zone_url": f"/character-media/{folder}/safe_zone_check.png" if sz_p.is_file() else None,
            "caption": cap_txt.strip(),
            "pinned_comment": pin_txt.strip(),
            "educational_notes": notes_txt.strip(),
            "script_segments": script.get("segments") or [],
            "video_qc_passed": video_ok,
            "audio_qc_passed": audio_ok,
            "overflow_issues": overflow_cnt,
            "human_review_required": human_req,
            "human_review_flags": aqc.get("human_review_flags") or [],
            "japanese_segment_checks": aqc.get("japanese_segment_checks") or [],
            "pronunciation_confirmed": pron_confirmed,
            "pronunciation_confirmed_at_ist": st_rec.get("pronunciation_confirmed_at_ist"),
            "pronunciation_note_user": st_rec.get("pronunciation_note") or "",
            "approval_status": approval_status,
            "approved_at_ist": st_rec.get("approved_at_ist"),
            "rejected_at_ist": st_rec.get("rejected_at_ist"),
            "edited_at_ist": st_rec.get("edited_at_ist"),
            "regen_requested_at_ist": st_rec.get("regen_requested_at_ist"),
            "can_approve": (not is_ref) and video_ok and (not (human_req or not audio_ok) or pron_confirmed),
            "approve_blocked_reason": (
                "Reference only — not part of the 7-day sequence."
                if is_ref
                else ("Video QC failed." if not video_ok else ("Confirm pronunciation review first." if ((human_req or not audio_ok) and not pron_confirmed) else None))
            ),
            "production_enabled": enabled,
            "is_preview": True,
            "is_scheduled": False,
            "publish_now_eligible": False,
            "proposed_date": None if is_ref else PROPOSED_PREVIEW_DATES.get(folder),
            "proposed_time_ist": None if is_ref else PROPOSED_TIME_IST,
            "will_auto_publish": False,  # Always false during preview/review stage
        })

    out_items.sort(key=lambda x: (1 if x["is_reference"] else 0, x["day_index"], x["folder"]))
    regen_job = load_json_safe(root / REGEN_JOB_REL, {})
    return {
        "batch_id": batch_dir.name,
        "enabled": enabled,
        "total_items": len(out_items),
        "sequence_count": sum(1 for x in out_items if not x["is_reference"]),
        "reference_count": sum(1 for x in out_items if x["is_reference"]),
        "approved_count": sum(1 for x in out_items if x["approval_status"] == "approved" and not x["is_reference"]),
        "rejected_count": sum(1 for x in out_items if x["approval_status"] == "rejected"),
        "needs_ear_check_count": sum(1 for x in out_items if (x["human_review_required"] or not x["audio_qc_passed"]) and not x["pronunciation_confirmed"]),
        "proposed_date_map": dict(PROPOSED_PREVIEW_DATES),
        "regen_job": regen_job,
        "items": out_items,
    }


def _validate_folder(root: Path, folder: str) -> Path:
    f = (folder or "").strip()
    if not f or "/" in f or "\\" in f or ".." in f:
        raise ValueError("Invalid character review folder.")
    item_dir = get_batch_dir(root) / f
    if not item_dir.is_dir() or not (item_dir / "preview_manifest.json").is_file():
        raise FileNotFoundError(f"Character preview not found: {f}")
    return item_dir


def apply_character_review_action(root: Path, action: str, payload: dict[str, Any]) -> dict[str, Any]:
    folder = str(payload.get("folder") or "").strip()
    item_dir = _validate_folder(root, folder)
    mf = load_json_safe(item_dir / "preview_manifest.json", {})
    aqc = load_json_safe(item_dir / "audio_qc_report.json", {})
    qc = load_json_safe(item_dir / "qc_report.json", {})
    is_ref = bool(mf.get("is_reference") or folder == "kanji_reference_yama")
    ts = now_ist().isoformat(timespec="seconds")

    with process_lock(root, "character_review_state"):
        st = _load_review_state(root)
        rec = dict(st["items"].get(folder) or {})

        if action == "char_confirm_pronunciation":
            confirmed = bool(payload.get("confirmed", True))
            rec["pronunciation_confirmed"] = confirmed
            rec["pronunciation_confirmed_at_ist"] = ts if confirmed else None
            if payload.get("note") is not None:
                rec["pronunciation_note"] = str(payload.get("note") or "")[:300]
            if not confirmed and rec.get("approval_status") == "approved" and (aqc.get("human_review_required") or not aqc.get("passed")):
                rec["approval_status"] = "pending_review"
                rec["approved_at_ist"] = None
            st["items"][folder] = rec
            _save_review_state(root, st)
            log_event(root, "char_pronunciation_review", f"{folder}: confirmed={confirmed}")
            return {"ok": True, "folder": folder, "pronunciation_confirmed": confirmed, "message": "Pronunciation ear-check confirmed" if confirmed else "Pronunciation confirmation cleared"}

        if action == "char_approve":
            if is_ref:
                raise ValueError("Reference-only item (山) cannot be approved for the daily sequence.")
            if not bool(qc.get("all_passed", mf.get("video_qc_passed", False))):
                raise ValueError("Cannot approve: Video QC has not passed.")
            needs_ear = bool(aqc.get("human_review_required", mf.get("human_review_required", False))) or not bool(aqc.get("passed", mf.get("audio_qc_passed", False)))
            if needs_ear and not bool(rec.get("pronunciation_confirmed")):
                raise ValueError("Explicit pronunciation review confirmation is required before approving this Reel.")
            rec["approval_status"] = "approved"
            rec["approved_at_ist"] = ts
            rec["rejected_at_ist"] = None
            st["items"][folder] = rec
            _save_review_state(root, st)
            log_event(root, "char_preview_approved", f"Approved review preview {folder} (publishing disabled; nothing scheduled).")
            return {
                "ok": True,
                "folder": folder,
                "approval_status": "approved",
                "message": f"{mf.get('character') or folder} approved for review (nothing scheduled or published — series is disabled).",
            }

        if action == "char_reject":
            rec["approval_status"] = "rejected"
            rec["rejected_at_ist"] = ts
            rec["approved_at_ist"] = None
            st["items"][folder] = rec
            _save_review_state(root, st)
            log_event(root, "char_preview_rejected", f"Rejected review preview {folder}")
            return {"ok": True, "folder": folder, "approval_status": "rejected", "message": f"{mf.get('character') or folder} marked Rejected"}

        if action == "char_edit_caption":
            new_cap = str(payload.get("caption") or "").strip()
            new_pin = str(payload.get("pinned_comment") or "").strip()
            if not new_cap:
                raise ValueError("Caption cannot be empty.")
            was_approved = rec.get("approval_status") == "approved"
            rec["caption_override"] = new_cap
            rec["pinned_comment_override"] = new_pin
            rec["edited_at_ist"] = ts
            # Editing caption ALWAYS invalidates approval for fresh human review!
            rec["approval_status"] = "pending_review"
            rec["approved_at_ist"] = None
            st["items"][folder] = rec
            _save_review_state(root, st)
            log_event(root, "char_caption_edited", f"Edited caption for {folder}; approval reset.")
            msg = "Caption saved — approval reset for fresh review" if was_approved else "Caption saved"
            return {"ok": True, "folder": folder, "approval_status": "pending_review", "message": msg}

        if action == "char_regenerate":
            if not payload.get("confirmed"):
                raise ValueError("Explicit confirmation required to regenerate a preview Reel.")
            rec["regen_requested_at_ist"] = ts
            rec["approval_status"] = "pending_review"
            rec["approved_at_ist"] = None
            rec["pronunciation_confirmed"] = False
            rec["pronunciation_confirmed_at_ist"] = None
            st["items"][folder] = rec
            _save_review_state(root, st)
            return start_character_regen_async(root, folder)

    raise ValueError(f"Unknown character review action: {action}")


def start_character_regen_async(root: Path, folder: str) -> dict[str, Any]:
    global _REGEN_RUNNING
    with _REGEN_LOCK:
        if _REGEN_RUNNING:
            return {"ok": False, "skipped": True, "message": "Another Character Series regeneration is already running."}
        _REGEN_RUNNING = True

    job_p = root / REGEN_JOB_REL
    job_p.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(job_p, {
        "status": "running",
        "folder": folder,
        "started_at_ist": now_ist().isoformat(timespec="seconds"),
    }, stamp_updated=False)

    def _worker() -> None:
        global _REGEN_RUNNING
        try:
            proc = subprocess.run(
                [
                    sys.executable,
                    str(DEFAULT_ROOT / "mochi_studio_v2" / "scripts" / "character_engine_v2.py"),
                    "--root", str(DEFAULT_ROOT),
                    "--batch-dir", str(get_batch_dir(root)),
                    "--only", folder,
                    "--no-resume",
                ],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=480, check=False,
            )
            ok = proc.returncode == 0
            atomic_write_json(job_p, {
                "status": "completed" if ok else "failed",
                "folder": folder,
                "finished_at_ist": now_ist().isoformat(timespec="seconds"),
                "error": None if ok else ((proc.stderr or proc.stdout or "")[-400:]),
            }, stamp_updated=False)
            log_event(root, "char_regen_done" if ok else "char_regen_failed", f"Character regen {folder}: {'ok' if ok else 'failed'}")
        except Exception as exc:
            atomic_write_json(job_p, {
                "status": "failed",
                "folder": folder,
                "finished_at_ist": now_ist().isoformat(timespec="seconds"),
                "error": str(exc)[:400],
            }, stamp_updated=False)
        finally:
            with _REGEN_LOCK:
                _REGEN_RUNNING = False

    threading.Thread(target=_worker, daemon=True).start()
    return {"ok": True, "folder": folder, "status": "running", "message": f"Regeneration started for {folder} (~2 min)…"}
