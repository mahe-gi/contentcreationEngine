#!/usr/bin/env python3
"""Production Activation, Idempotent Preview Promotion, Unattended Generation & Rollback
for MochiTeaches "One Japanese Character a Day" (`character_daily` / `CHxxx`).

Guarantees:
- Never modifies existing regular 4-slot `daily_content/YYYY-MM-DD/manifest.json` files.
- Never consumes EPxxx numbers.
- Never promotes `kanji_reference_yama` (`山`) or assigns it a CHxxx identifier.
- Reuses completed v2 MP4 bytes verbatim on promotion (SHA-256 verified).
- Preserves existing review approvals ONLY when media SHA-256 & QC gates pass.
- Unresolved Audio QC or pronunciation ear-check flags remain strictly BLOCKED.
- Re-running promotion/activation/generation is 100% idempotent.
- Never publishes to Instagram automatically during activation or generation.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import traceback
from pathlib import Path
from typing import Any

from audio_qc import sha256_file
from automation_core import (
    DEFAULT_ROOT,
    atomic_write_json,
    load_automation_state,
    load_json_safe,
    log_event,
    now_ist,
    process_lock,
    state_path,
)
from character_engine_v2 import generate_single_v2_reel
from character_generator import (
    CHARACTER_SERIES_ID,
    CHARACTER_SLOT_ID,
    CURRICULUM_PATH,
    is_character_series_enabled,
    load_curriculum,
    validate_curriculum_entry,
)
from character_renderer import parse_kanjivg_strokes
from character_review import BATCH_REL, PROPOSED_PREVIEW_DATES, PROPOSED_TIME_IST, STATE_REL

CHAR_GEN_JOB_REL = Path("logs") / "character_gen_job.json"
DEFAULT_ACTIVATION_DATE = "2026-12-25"
PROMOTION_MAP: list[tuple[str, str, str]] = [
    ("2026-12-25", "day_01_hiragana_a", "CH001"),
    ("2026-12-26", "day_02_hiragana_i", "CH002"),
    ("2026-12-27", "day_03_hiragana_u", "CH003"),
    ("2026-12-28", "day_04_hiragana_e", "CH004"),
    ("2026-12-29", "day_05_hiragana_o", "CH005"),
    ("2026-12-30", "day_06_katakana_a", "CH006"),
    ("2026-12-31", "day_07_katakana_i", "CH007"),
]
COPY_ASSETS = (
    "upload_ready.mp4",
    "cover.png",
    "audio_qc_report.json",
    "qc_report.json",
    "visual_overflow_report.json",
    "educational_notes.md",
    "source_references.json",
    "caption.txt",
    "pinned_comment.txt",
    "script.json",
    "contact_sheet.png",
    "safe_zone_check.png",
)


def _save_char_job(root: Path, payload: dict[str, Any]) -> None:
    payload["last_updated_ist"] = now_ist().isoformat(timespec="seconds")
    atomic_write_json(root / CHAR_GEN_JOB_REL, payload, stamp_updated=False)


def _find_curriculum_entry_by_char(cur: dict[str, Any], ch: str, script_type: str | None = None) -> dict[str, Any] | None:
    for e in cur.get("entries") or []:
        if e.get("character") == ch and (not script_type or e.get("script_type") == script_type):
            return e
    return None


def _ordered_curriculum_entries(cur: dict[str, Any]) -> list[dict[str, Any]]:
    """Follow `proposed_30_day_schedule` first (so CH008 is ウ after CH007 イ), then remaining entries by sequence_number."""
    ordered: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for step in cur.get("proposed_30_day_schedule") or []:
        ch = step.get("character")
        st = step.get("script_type")
        ent = _find_curriculum_entry_by_char(cur, ch, st)
        if ent and ent["curriculum_id"] not in seen_ids:
            ordered.append(ent)
            seen_ids.add(ent["curriculum_id"])
    for ent in sorted(cur.get("entries") or [], key=lambda x: int(x.get("sequence_number", 9999))):
        cid = str(ent.get("curriculum_id") or "")
        if cid and cid not in seen_ids:
            ordered.append(ent)
            seen_ids.add(cid)
    return ordered


def select_next_curriculum_entry_ordered(root: Path, curriculum_path: Path = CURRICULUM_PATH) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Select the next unseen curriculum entry (and the following entry for dynamic CTA preview)."""
    cur = load_curriculum(curriculum_path)
    ordered = _ordered_curriculum_entries(cur)
    ch_hist = load_json_safe(root / "character_history.json", {"episodes": []})
    done_ids = {
        str(e.get("curriculum_id") or "")
        for e in (ch_hist.get("episodes") or [])
        if isinstance(e, dict) and e.get("status") not in ("failed", "rejected")
    }
    done_chars = {
        (str(e.get("character") or ""), str(e.get("script_type") or ""))
        for e in (ch_hist.get("episodes") or [])
        if isinstance(e, dict) and e.get("status") not in ("failed", "rejected")
    }
    for i, ent in enumerate(ordered):
        if ent.get("curriculum_id") in done_ids:
            continue
        if (str(ent.get("character") or ""), str(ent.get("script_type") or "")) in done_chars:
            continue
        ok, err = validate_curriculum_entry(ent)
        if not ok:
            raise ValueError(err)
        nxt = ordered[i + 1] if i + 1 < len(ordered) else None
        return ent, nxt
    raise RuntimeError("No remaining valid curriculum entries available.")


def find_character_pack_for_date(root: Path, target_date: str) -> Path | None:
    """Return existing supplemental Character pack directory for `target_date`, or None."""
    daily = root / "daily_content"
    if not daily.is_dir():
        return None
    for mp in sorted(daily.glob("*/manifest.json")):
        try:
            mf = load_json_safe(mp)
        except Exception:
            continue
        sd = str(mf.get("scheduled_date") or mf.get("date") or "")
        if sd != target_date:
            continue
        if str(mf.get("series_id") or "") == CHARACTER_SERIES_ID or any(
            s.get("slot_id") == CHARACTER_SLOT_ID for s in (mf.get("slots") or [])
        ):
            return mp.parent
    return None


def _upsert_calendar_supplemental(root: Path, entry: dict[str, Any]) -> None:
    cal_path = root / "content_calendar.json"
    cal = load_json_safe(cal_path, {"daily_packs": [], "supplemental_packs": []})
    supps = cal.setdefault("supplemental_packs", [])
    for i, cur in enumerate(supps):
        if cur.get("date") == entry.get("date") and cur.get("series_id") == CHARACTER_SERIES_ID:
            supps[i] = entry
            atomic_write_json(cal_path, cal, stamp_updated=False)
            return
    supps.append(entry)
    atomic_write_json(cal_path, cal, stamp_updated=False)


def _sync_character_review_link(root: Path, folder: str, ch_id: str, sched_date: str, pack_id: str) -> None:
    p = root / STATE_REL
    st = load_json_safe(p, {"schema_version": "1.0", "items": {}})
    items = st.setdefault("items", {})
    rec = dict(items.get(folder) or {})
    rec["promoted_episode_id"] = ch_id
    rec["promoted_date"] = sched_date
    rec["promoted_pack_id"] = pack_id
    items[folder] = rec
    st["last_updated_ist"] = now_ist().isoformat(timespec="seconds")
    atomic_write_json(p, st, stamp_updated=False)


def activate_character_series(
    root: Path,
    *,
    activation_date: str = DEFAULT_ACTIVATION_DATE,
    skip_missed_day: str | None = "2026-12-24",
) -> dict[str, Any]:
    """Enable `character_series` safely in automation_state.json (idempotent)."""
    with process_lock(root, "automation_state"):
        st = load_automation_state(root)
        ts = now_ist().isoformat(timespec="seconds")
        prev_cs = st.get("character_series") if isinstance(st.get("character_series"), dict) else {}
        cs = dict(prev_cs)
        cs.update({
            "enabled": True,
            "series_id": CHARACTER_SERIES_ID,
            "series_name": "One Japanese Character a Day",
            "slot_id": CHARACTER_SLOT_ID,
            "schedule_time_ist": PROPOSED_TIME_IST,
            "episode_prefix": "CH",
            "activation_date": activation_date,
            "activated_at_ist": prev_cs.get("activated_at_ist") or ts,
            "require_pilot_approval": False,
            "pilot_approved_at_ist": prev_cs.get("pilot_approved_at_ist") or ts,
            "first_auto_publish_at_ist": f"{activation_date}T{PROPOSED_TIME_IST}:00+05:30",
        })
        if skip_missed_day:
            cs["skip_missed_activation_day"] = skip_missed_day
        st["character_series"] = cs
        st["character_series_enabled"] = True
        st["last_updated"] = ts
        atomic_write_json(state_path(root), st, stamp_updated=False)
    log_event(root, "character_series_activated", f"Activated character_daily with first auto-publish {activation_date} 10:30 IST")
    return cs


def rollback_character_series(root: Path) -> dict[str, Any]:
    """Safely disable Character Series publishing/generation while preserving ALL generated media & history."""
    with process_lock(root, "automation_state"):
        st = load_automation_state(root)
        ts = now_ist().isoformat(timespec="seconds")
        cs = dict(st.get("character_series") or {})
        cs["enabled"] = False
        cs["disabled_at_ist"] = ts
        st["character_series"] = cs
        st["character_series_enabled"] = False
        st["last_updated"] = ts
        atomic_write_json(state_path(root), st, stamp_updated=False)
    log_event(root, "character_series_disabled", "Disabled character_daily cleanly (media & history preserved).")
    return cs


def promote_week01_previews_to_production(
    root: Path,
    *,
    batch_dir: Path | None = None,
    curriculum_path: Path = CURRICULUM_PATH,
) -> dict[str, Any]:
    """Idempotently promote the 7 completed v2 previews to CH001–CH007 supplemental manifests.

    NEVER re-renders video, NEVER allocates CHxxx for 山, NEVER touches regular 4-slot packs.
    """
    src_batch = batch_dir or (root / BATCH_REL)
    if not src_batch.is_dir():
        raise FileNotFoundError(f"Review batch not found: {src_batch}")
    cur = load_curriculum(curriculum_path)
    rev_state = load_json_safe(root / STATE_REL, {"items": {}})
    rev_items = rev_state.get("items") or {}

    promoted: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []

    with process_lock(root, "character_promotion"):
        ch_hist_path = root / "character_history.json"
        ch_hist = load_json_safe(ch_hist_path, {
            "brand": "MochiTeaches",
            "handle": "@mochiteaches",
            "series_id": CHARACTER_SERIES_ID,
            "series_name": "One Japanese Character a Day",
            "timezone": "Asia/Kolkata",
            "schedule_time_ist": PROPOSED_TIME_IST,
            "next_character_number": 1,
            "episodes": [],
        })
        episodes: list[dict[str, Any]] = ch_hist.setdefault("episodes", [])
        existing_ch_nums = {str(e.get("episode_number") or "").upper() for e in episodes}
        existing_folders = {str(e.get("source_preview_folder") or "") for e in episodes}

        for sched_date, folder, ch_id in PROMOTION_MAP:
            pack_id = f"{sched_date}_character_{ch_id.lower()}"
            pack_dir = root / "daily_content" / pack_id
            slot_dir = pack_dir / CHARACTER_SLOT_ID
            mf_path = pack_dir / "manifest.json"

            # Idempotency: if already promoted, skip safely!
            if mf_path.is_file() and ch_id in existing_ch_nums:
                skipped.append({"date": sched_date, "episode_id": ch_id, "folder": folder, "reason": "already_promoted"})
                continue
            if folder in existing_folders:
                skipped.append({"date": sched_date, "episode_id": ch_id, "folder": folder, "reason": "folder_already_in_history"})
                continue
            if ch_id in existing_ch_nums:
                raise RuntimeError(f"CH ID collision detected: {ch_id} already exists in character_history.json.")

            item_dir = src_batch / folder
            if not item_dir.is_dir():
                raise FileNotFoundError(f"Preview folder missing: {item_dir}")
            pmf = load_json_safe(item_dir / "preview_manifest.json", {})
            if pmf.get("is_reference") or folder == "kanji_reference_yama":
                raise ValueError(f"Refusing to promote reference-only item: {folder}")

            lesson = load_json_safe(item_dir / "lesson.json", {})
            aqc = load_json_safe(item_dir / "audio_qc_report.json", {})
            qc = load_json_safe(item_dir / "qc_report.json", {})
            vor = load_json_safe(item_dir / "visual_overflow_report.json", {})
            char_val = str(pmf.get("character") or lesson.get("character") or "")
            script_type = str(pmf.get("script_type") or lesson.get("script_type") or "")
            cur_entry = _find_curriculum_entry_by_char(cur, char_val, script_type)
            cur_id = cur_entry["curriculum_id"] if cur_entry else f"char_{folder}"

            src_mp4 = item_dir / "upload_ready.mp4"
            if not src_mp4.is_file():
                raise FileNotFoundError(f"Missing MP4 for promotion: {src_mp4}")
            src_sha = sha256_file(src_mp4)
            expected_sha = pmf.get("mp4_sha256")
            if expected_sha and expected_sha != src_sha:
                raise RuntimeError(f"MP4 SHA-256 mismatch on {folder}: manifest={expected_sha[:12]} file={src_sha[:12]}")

            # Copy assets byte-for-byte (never re-renders!)
            slot_dir.mkdir(parents=True, exist_ok=True)
            for asset in COPY_ASSETS:
                s_p = item_dir / asset
                if s_p.is_file():
                    shutil.copy2(s_p, slot_dir / asset)
            # Copy audio_qc_report.json to pack root so check_pack_audio_qc_valid finds it!
            if (item_dir / "audio_qc_report.json").is_file():
                shutil.copy2(item_dir / "audio_qc_report.json", pack_dir / "audio_qc_report.json")
            if (item_dir / "educational_notes.md").is_file():
                shutil.copy2(item_dir / "educational_notes.md", pack_dir / "educational_notes.md")
            if (item_dir / "qc_report.json").is_file():
                shutil.copy2(item_dir / "qc_report.json", pack_dir / "qc_report.json")

            # Verify promoted MP4 hash matches source byte-for-byte
            dst_mp4 = slot_dir / "upload_ready.mp4"
            dst_sha = sha256_file(dst_mp4)
            if dst_sha != src_sha:
                raise RuntimeError(f"Promoted MP4 copy hash mismatch for {ch_id}!")

            # Apply review state strictly — preserve あ approval ONLY if media & QC/human-review gates pass!
            st_rec = rev_items.get(folder) if isinstance(rev_items.get(folder), dict) else {}
            cap_txt = st_rec.get("caption_override")
            if cap_txt is None:
                cap_txt = (item_dir / "caption.txt").read_text(encoding="utf-8") if (item_dir / "caption.txt").is_file() else ""
            pin_txt = st_rec.get("pinned_comment_override")
            if pin_txt is None:
                pin_txt = (item_dir / "pinned_comment.txt").read_text(encoding="utf-8") if (item_dir / "pinned_comment.txt").is_file() else ""
            cap_txt = str(cap_txt).strip()
            pin_txt = str(pin_txt).strip()
            if cap_txt:
                (slot_dir / "caption.txt").write_text(cap_txt + "\n", encoding="utf-8")
            if pin_txt:
                (slot_dir / "pinned_comment.txt").write_text(pin_txt + "\n", encoding="utf-8")

            audio_ok = bool(aqc.get("passed", pmf.get("audio_qc_passed", False)))
            video_ok = bool(qc.get("all_passed", pmf.get("video_qc_passed", False)))
            overflow_cnt = len(vor.get("issues") or [])
            human_req = bool(aqc.get("human_review_required", pmf.get("human_review_required", False))) or (not audio_ok)
            pron_conf = bool(st_rec.get("pronunciation_confirmed", False))
            prior_approved = str(st_rec.get("approval_status") or "") == "approved"

            # Strict preservation rule: keep approved ONLY when video passes, audio passes, AND ear-check satisfied!
            can_preserve_approval = prior_approved and video_ok and audio_ok and (not human_req or pron_conf)
            slot_approval = "approved" if can_preserve_approval else ("rejected" if st_rec.get("approval_status") == "rejected" else "pending_approval")
            ts_now = now_ist().isoformat(timespec="seconds")

            sc_label = script_type.capitalize()
            ex_word = str(pmf.get("example_word") or lesson.get("example_word") or "")
            ex_mean = str(pmf.get("example_meaning") or lesson.get("example_meaning") or "")
            display_title = f"Learn {sc_label} {char_val}" + (f" — {ex_word} ({ex_mean})" if ex_word else "")
            slot_key = f"{pack_id}|{CHARACTER_SLOT_ID}|{ch_id}|reel"

            manifest = {
                "schema_version": "1.0",
                "series_id": CHARACTER_SERIES_ID,
                "series_name": "One Japanese Character a Day",
                "supplemental": True,
                "date": sched_date,
                "scheduled_date": sched_date,
                "timezone": "Asia/Kolkata",
                "approval_status": slot_approval,
                "publishing_status": "not_published",
                "approved_at": (st_rec.get("approved_at_ist") or ts_now) if slot_approval == "approved" else None,
                "source_preview_folder": folder,
                "slots": [{
                    "slot_id": CHARACTER_SLOT_ID,
                    "slot_key": slot_key,
                    "series_id": CHARACTER_SERIES_ID,
                    "content_type": "reel",
                    "episode_id": ch_id,
                    "curriculum_id": cur_id,
                    "character": char_val,
                    "script_type": script_type,
                    "display_title": display_title,
                    "reading_display": pmf.get("reading_display") or lesson.get("reading") or "",
                    "example_word": ex_word,
                    "example_meaning": ex_mean,
                    "stroke_count": pmf.get("stroke_count") or lesson.get("stroke_count"),
                    "origin_badge": lesson.get("origin_badge") or "",
                    "pronunciation_note": lesson.get("pronunciation_note") or "",
                    "scheduled_time_ist": PROPOSED_TIME_IST,
                    "scheduled_at_iso": f"{sched_date}T{PROPOSED_TIME_IST}:00+05:30",
                    "approval_status": slot_approval,
                    "publishing_status": "not_published",
                    "published_confirmed": False,
                    "requires_manual_sticker": False,
                    "requires_human_pronunciation_review": human_req,
                    "human_review_flags": aqc.get("human_review_flags") or [],
                    "pronunciation_confirmed": pron_conf,
                    "pronunciation_confirmed_at_ist": st_rec.get("pronunciation_confirmed_at_ist"),
                    "audio_qc_passed": audio_ok,
                    "video_qc_passed": video_ok,
                    "overflow_issues": overflow_cnt,
                    "mp4_sha256": dst_sha,
                    "source_preview_folder": folder,
                    "source_preview_id": pmf.get("preview_id"),
                    "media_paths": [
                        f"{CHARACTER_SLOT_ID}/upload_ready.mp4",
                        f"{CHARACTER_SLOT_ID}/cover.png",
                    ],
                    "caption": cap_txt,
                    "pinned_comment": pin_txt,
                }],
            }
            atomic_write_json(mf_path, manifest, stamp_updated=False)

            # Append character_history.json entry
            ch_num = int(re.sub(r"\D+", "", ch_id))
            episodes.append({
                "episode_number": ch_id,
                "series_id": CHARACTER_SERIES_ID,
                "curriculum_id": cur_id,
                "character": char_val,
                "script_type": script_type,
                "title": display_title,
                "reading_display": pmf.get("reading_display") or "",
                "example_word": ex_word,
                "example_meaning": ex_mean,
                "stroke_count": pmf.get("stroke_count"),
                "scheduled_date": sched_date,
                "scheduled_time_ist": PROPOSED_TIME_IST,
                "pack_id": pack_id,
                "output_dir": f"daily_content/{pack_id}/{CHARACTER_SLOT_ID}",
                "source_preview_folder": folder,
                "mp4_sha256": dst_sha,
                "audio_qc_passed": audio_ok,
                "video_qc_passed": video_ok,
                "requires_human_pronunciation_review": human_req,
                "pronunciation_confirmed": pron_conf,
                "approval_status": slot_approval,
                "status": "ready_to_upload",
                "published_confirmed": False,
                "created_at_ist": ts_now,
            })
            ch_hist["next_character_number"] = max(int(ch_hist.get("next_character_number", 1)), ch_num + 1)
            existing_ch_nums.add(ch_id)
            existing_folders.add(folder)

            _upsert_calendar_supplemental(root, {
                "date": pack_id,
                "scheduled_date": sched_date,
                "series_id": CHARACTER_SERIES_ID,
                "episode_id": ch_id,
                "character": char_val,
                "script_type": script_type,
                "supplemental": True,
                "approval_status": slot_approval,
                "publishing_status": "not_published",
                "published_slots": [],
                "slot_statuses": {CHARACTER_SLOT_ID: "not_published"},
            })
            _sync_character_review_link(root, folder, ch_id, sched_date, pack_id)

            promoted.append({
                "date": sched_date,
                "episode_id": ch_id,
                "character": char_val,
                "script_type": script_type,
                "pack_id": pack_id,
                "approval_status": slot_approval,
                "preserved_approval": bool(can_preserve_approval),
                "audio_qc_passed": audio_ok,
                "human_review_required": human_req,
                "pronunciation_confirmed": pron_conf,
                "mp4_sha256": dst_sha[:12],
            })

        ch_hist["last_updated_ist"] = now_ist().isoformat(timespec="seconds")
        atomic_write_json(ch_hist_path, ch_hist, stamp_updated=False)

    log_event(root, "character_previews_promoted", f"Promoted {len(promoted)}, skipped {len(skipped)} previews (next CH={ch_hist['next_character_number']})")
    return {
        "ok": True,
        "promoted": promoted,
        "skipped": skipped,
        "next_character_number": ch_hist["next_character_number"],
    }


def build_spec_from_curriculum(
    entry: dict[str, Any],
    ch_id: str,
    next_entry: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Construct an accurate v2 Character Reel spec directly from `character_curriculum.json`."""
    ch = str(entry["character"])
    st_type = str(entry["script_type"])
    romaji = str(entry["romaji"])
    sc_label = st_type.capitalize()
    code = str(entry["kanjivg_code"])
    stroke_count = int(entry["stroke_count"])
    ex_words = entry.get("example_words") or []
    ex_means = entry.get("example_meanings") or []
    ex_word = str(ex_words[0]) if ex_words else ch
    ex_meaning = str(ex_means[0]) if ex_means else ""
    mnemonic = str(entry.get("mnemonic") or "").replace("— memory trick only!", "").strip()
    is_kana = st_type in ("hiragana", "katakana")
    origin_badge = "MEMORY TRICK · not meaning" if is_kana else str(entry.get("mnemonic_type") or "STUDY NOTE").replace("_", " ").upper()

    nxt_char = str(next_entry["character"]) if next_entry else "…"
    nxt_lbl = f"{next_entry['script_type'].capitalize()} {next_entry['romaji']}" if next_entry else "next lesson"

    # Rotate quiz answer position deterministically across A/B/C
    seq_idx = int(re.sub(r"\D+", "", ch_id) or entry.get("sequence_number") or 1)
    correct_pos = ["A", "B", "C"][(seq_idx - 1) % 3]
    distractor_pool = [x for x in ("a", "i", "u", "e", "o", "ka", "ki", "ku", "ke", "ko") if x != romaji]
    if is_kana:
        opts_vals = [distractor_pool[0], distractor_pool[1]]
    else:
        meaning_short = (str(entry.get("meaning_when_applicable") or "").split(",")[0]).strip() or romaji
        opts_vals = ["River", "Fire"] if meaning_short.lower() not in ("river", "fire") else ["Tree", "Sun"]
        romaji = meaning_short
    quiz_options = []
    di = 0
    for lbl in ("A", "B", "C"):
        if lbl == correct_pos:
            quiz_options.append({"label": lbl, "text": romaji})
        else:
            quiz_options.append({"label": lbl, "text": opts_vals[di]})
            di += 1

    # Use clean KanjiVG stroke-card scene unless a bespoke SVG exists
    scene_kind = "generic_kanjivg_character"
    if ch == "山" and st_type == "kanji":
        scene_kind = "kanji_yama_mountain"

    speak_word = str(entry.get("kana_reading") or ch) if not ex_word or ex_word == ch else ex_word
    # Use hiragana reading for Japanese TTS pronunciation clarity
    from audio_qc import _kata_to_hira
    ex_speak = _kata_to_hira(ex_word) if is_kana else speak_word
    ch_speak = _kata_to_hira(str(entry.get("kana_reading") or ch))

    hook_txt = f"Can you read this {sc_label} in 20 seconds?" if is_kana else f"Can you recognize the kanji {ch}?"
    reading_disp = f"{entry['romaji']} · {entry['kana_reading']}" + (" (sound)" if is_kana else f" ({entry.get('meaning_when_applicable') or ''})")
    quiz_q = f"Which sound does {ch} make?" if is_kana else f"What does {ch} mean?"
    pron_guide = str(entry.get("pronunciation_guidance") or "Short, crisp Japanese vowel sound.")

    return {
        "folder": f"{ch_id.lower()}_{st_type}_{entry['romaji']}",
        "preview_id": ch_id,
        "day_index": seq_idx,
        "is_reference": False,
        "slug": f"{ch_id.lower()}_{st_type}_{entry['romaji']}",
        "header_pill": f"{sc_label.upper()} · {ch_id}",
        "character": ch,
        "script_type": st_type,
        "kanjivg_code": code,
        "scene_kind": scene_kind,
        "origin_badge": origin_badge,
        "historical_origin": str(entry.get("historical_origin") or "See referenced Wiktionary/KanjiVG sources."),
        "pronunciation_note": pron_guide,
        "reading_display": reading_disp,
        "hook_badge": f"Learn {sc_label} {ch}!",
        "speech_callout": f"Watch all {stroke_count} stroke{'s' if stroke_count != 1 else ''}!",
        "example_word": ex_word,
        "example_kanji": ex_word,
        "example_speak": ex_speak,
        "example_romaji": entry.get("romaji") or "",
        "example_meaning": ex_meaning or entry.get("meaning_when_applicable") or "",
        "next_lesson_char": nxt_char,
        "next_lesson_label": nxt_lbl,
        "quiz_question": quiz_q,
        "quiz_options": quiz_options,
        "answer_label": correct_pos,
        "cap_hook": hook_txt,
        "cap_story": f"Focus on the shape — {stroke_count} clean stroke{'s' if stroke_count != 1 else ''}!",
        "cap_morph": f"{ch} reads as \"{entry['romaji']}\"!",
        "cap_stroke": f"Verified KanjiVG stroke order ({stroke_count} stroke{'s' if stroke_count != 1 else ''}).",
        "cap_vocab": f"Example word: {ex_word}" + (f" ({ex_meaning})" if ex_meaning else ""),
        "cap_answer": f"YES! {correct_pos} — {romaji}!",
        "cap_cta": f"Save this & come back for {nxt_char} tomorrow!",
        "cover_headline": f"LEARN {sc_label.upper()} {ch}!",
        "segments": [
            {"id": "s1_hook", "scene": 1, "lang": "en", "text": hook_txt, "caption": f"Learn {sc_label} {ch}", "highlight_color": "red", "pause_after": 0.25},
            {"id": "s2_story", "scene": 2, "lang": "en", "text": f"Look closely at the clean strokes. {mnemonic or 'Notice how each line balances.'}", "caption": "Study the balanced strokes", "highlight_color": "gold", "pause_after": 0.35},
            {"id": "s3_morph", "scene": 3, "lang": "en", "text": f"It represents the Japanese sound {entry['romaji']}:" if is_kana else "This kanji reads:", "caption": f"{ch} · {entry['romaji']}", "highlight_color": "teal", "pause_after": 0.14},
            {"id": "s3_ja", "scene": 3, "lang": "ja", "text": ch, "speak_text": ch_speak, "caption": f"{ch} · {entry['romaji']}", "highlight_color": "teal", "pause_after": 0.60},
            {"id": "s4_stroke", "scene": 4, "lang": "en", "text": f"Watch the authentic {stroke_count}-stroke order carefully.", "caption": f"{stroke_count} authentic stroke{'s' if stroke_count != 1 else ''}", "highlight_color": "red", "pause_after": 0.16},
            {"id": "s4_ja", "scene": 4, "lang": "ja", "text": ch, "speak_text": ch_speak, "caption": f"{ch} · {entry['romaji']}", "highlight_color": "red", "pause_after": 0.60},
            {"id": "s5_vocab", "scene": 5, "lang": "en", "text": "You'll see it in this word:", "caption": f"{ex_word} · {ex_meaning}" if ex_meaning else ex_word, "highlight_color": "gold", "pause_after": 0.14},
            {"id": "s5_ja", "scene": 5, "lang": "ja", "text": ex_word, "speak_text": ex_speak, "caption": ex_word, "highlight_color": "gold", "pause_after": 0.50},
            {"id": "s6_quiz", "scene": 6, "lang": "en", "text": "Quick check! Pick A, B, or C!", "caption": quiz_q, "highlight_color": "teal", "pause_after": 2.10},
            {"id": "s7_answer", "scene": 7, "lang": "en", "text": f"Yes! {correct_pos} — {romaji}!", "caption": f"YES! {correct_pos} — {romaji}", "highlight_color": "gold", "pause_after": 0.25},
            {"id": "s7_cta", "scene": 7, "lang": "en", "text": f"Save this for practice! Next lesson is {nxt_lbl}.", "caption": f"Next lesson: {nxt_char}", "highlight_color": "red", "pause_after": 0.45},
        ],
        "caption": (
            f"Learn {sc_label} {ch} ({entry['romaji']}) — One Japanese Character a Day! ✨\n\n"
            f"{entry.get('phonetic_note') or ''}\n"
            f"✍️ Verified stroke order (KanjiVG): {stroke_count} stroke{'s' if stroke_count != 1 else ''}.\n"
            f"📚 Example: {ex_word}" + (f" ({ex_meaning})" if ex_meaning else "") + "\n"
            f"💡 Memory trick (not historical origin): {mnemonic}\n\n"
            f"Comment A, B, or C before checking the reveal! 🦊\n\n"
            f"#LearnJapanese #{sc_label} #OneCharacterADay #MochiTeaches #JapaneseForBeginners #Nihongo #StudyJapanese"
        ),
        "pinned_comment": f"Quick check 🦊 Can you think of another word with {ch}? Next up: {nxt_char}!",
        "notes": (
            f"{sc_label} {ch} (KanjiVG {code}.svg, CC BY-SA 3.0 © Ulrich Apel). "
            f"Reading: {entry['kana_reading']} ({entry['romaji']}). "
            f"Example: {ex_word} ({ex_meaning}). "
            f"Sources: {', '.join(entry.get('educational_sources') or [])}."
        ),
        "sources": list(entry.get("educational_sources") or []),
    }


def generate_character_day_pack(
    root: Path,
    target_date: str,
    *,
    isolated_dir: Path | None = None,
    curriculum_path: Path = CURRICULUM_PATH,
    require_enabled: bool = True,
) -> dict[str, Any]:
    """Independently generate ONE Character Reel pack for `target_date` (starts `pending_approval`).

    If `isolated_dir` is provided, writes strictly inside `isolated_dir` and consumes ZERO
    production CHxxx numbers or history records.
    """
    if require_enabled and isolated_dir is None and not is_character_series_enabled(root):
        return {"ok": True, "skipped": True, "date": target_date, "reason": "character_series_disabled"}

    st = load_automation_state(root)
    cs = st.get("character_series") if isinstance(st.get("character_series"), dict) else {}
    act_date = cs.get("activation_date")
    if isolated_dir is None and act_date and target_date < str(act_date):
        return {"ok": True, "skipped": True, "date": target_date, "reason": f"before_activation_date_{act_date}"}

    if isolated_dir is None:
        existing = find_character_pack_for_date(root, target_date)
        if existing is not None:
            return {"ok": True, "skipped": True, "date": target_date, "pack_id": existing.name, "reason": "already_exists"}

    with process_lock(root, "character_generate", timeout_seconds=5.0):
        # Double-check inside lock
        if isolated_dir is None:
            existing = find_character_pack_for_date(root, target_date)
            if existing is not None:
                return {"ok": True, "skipped": True, "date": target_date, "pack_id": existing.name, "reason": "already_exists"}

        ch_hist_path = root / "character_history.json"
        ch_hist = load_json_safe(ch_hist_path, {"next_character_number": 1, "episodes": []})
        next_num = int(ch_hist.get("next_character_number", 1))
        ch_id = f"TEST_CH{next_num:03d}" if isolated_dir is not None else f"CH{next_num:03d}"

        entry, nxt_entry = select_next_curriculum_entry_ordered(root, curriculum_path=curriculum_path)
        # Ensure authentic KanjiVG SVG exists (auto-fetch official asset if missing)
        parse_kanjivg_strokes(entry["kanjivg_code"], allow_fetch=True)

        spec = build_spec_from_curriculum(entry, ch_id, nxt_entry)
        render_root = isolated_dir if isolated_dir is not None else (root / "mochi_studio_v2" / "character_series" / "production_runs")
        render_root.mkdir(parents=True, exist_ok=True)
        if isolated_dir is None:
            _save_char_job(root, {"status": "running", "date": target_date, "episode_id": ch_id, "character": entry["character"], "stage": "rendering"})

        try:
            res = generate_single_v2_reel(spec, render_root, resume=False)
            if res.get("status") != "completed":
                raise RuntimeError(f"Character render failed at {res.get('failed_stage')}: {res.get('error')}")
        except Exception as exc:
            if isolated_dir is None:
                _save_char_job(root, {"status": "failed", "date": target_date, "episode_id": ch_id, "error": str(exc)[:300]})
                log_event(root, "character_generation_failed", f"{target_date} {ch_id}: {exc}\n{traceback.format_exc()[-1000:]}", level="ERROR")
            return {"ok": False, "date": target_date, "episode_id": ch_id, "error": str(exc)}

        item_dir = render_root / spec["folder"]
        aqc = load_json_safe(item_dir / "audio_qc_report.json", {})
        qc = load_json_safe(item_dir / "qc_report.json", {})
        vor = load_json_safe(item_dir / "visual_overflow_report.json", {})
        audio_ok = bool(aqc.get("passed"))
        video_ok = bool(qc.get("all_passed"))
        human_req = bool(aqc.get("human_review_required")) or (not audio_ok)

        if isolated_dir is not None:
            return {
                "ok": True,
                "isolated": True,
                "date": target_date,
                "episode_id": ch_id,
                "curriculum_id": entry["curriculum_id"],
                "character": entry["character"],
                "script_type": entry["script_type"],
                "output_dir": str(item_dir),
                "duration_s": res.get("duration_s"),
                "size_mb": res.get("size_mb"),
                "loudness_lufs": res.get("loudness_lufs"),
                "video_qc_passed": video_ok,
                "audio_qc_passed": audio_ok,
                "overflow_issues": len(vor.get("issues") or []),
                "human_review_required": human_req,
                "human_review_flags": aqc.get("human_review_flags") or [],
            }

        # Assemble production supplemental pack (STRICTLY pending_approval!)
        pack_id = f"{target_date}_character_{ch_id.lower()}"
        pack_dir = root / "daily_content" / pack_id
        slot_dir = pack_dir / CHARACTER_SLOT_ID
        slot_dir.mkdir(parents=True, exist_ok=True)
        for asset in COPY_ASSETS:
            sp = item_dir / asset
            if sp.is_file():
                shutil.copy2(sp, slot_dir / asset)
        for root_copy in ("audio_qc_report.json", "educational_notes.md", "qc_report.json"):
            sp = item_dir / root_copy
            if sp.is_file():
                shutil.copy2(sp, pack_dir / root_copy)

        dst_sha = sha256_file(slot_dir / "upload_ready.mp4")
        sc_label = entry["script_type"].capitalize()
        ex_word = spec["example_word"]
        ex_mean = spec["example_meaning"]
        display_title = f"Learn {sc_label} {entry['character']}" + (f" — {ex_word} ({ex_mean})" if ex_word else "")
        slot_key = f"{pack_id}|{CHARACTER_SLOT_ID}|{ch_id}|reel"
        ts_now = now_ist().isoformat(timespec="seconds")

        manifest = {
            "schema_version": "1.0",
            "series_id": CHARACTER_SERIES_ID,
            "series_name": "One Japanese Character a Day",
            "supplemental": True,
            "date": target_date,
            "scheduled_date": target_date,
            "timezone": "Asia/Kolkata",
            "approval_status": "pending_approval",
            "publishing_status": "not_published",
            "approved_at": None,
            "slots": [{
                "slot_id": CHARACTER_SLOT_ID,
                "slot_key": slot_key,
                "series_id": CHARACTER_SERIES_ID,
                "content_type": "reel",
                "episode_id": ch_id,
                "curriculum_id": entry["curriculum_id"],
                "character": entry["character"],
                "script_type": entry["script_type"],
                "display_title": display_title,
                "reading_display": spec["reading_display"],
                "example_word": ex_word,
                "example_meaning": ex_mean,
                "stroke_count": entry["stroke_count"],
                "origin_badge": spec["origin_badge"],
                "pronunciation_note": spec["pronunciation_note"],
                "scheduled_time_ist": PROPOSED_TIME_IST,
                "scheduled_at_iso": f"{target_date}T{PROPOSED_TIME_IST}:00+05:30",
                "approval_status": "pending_approval",
                "publishing_status": "not_published",
                "published_confirmed": False,
                "requires_manual_sticker": False,
                "requires_human_pronunciation_review": human_req,
                "human_review_flags": aqc.get("human_review_flags") or [],
                "pronunciation_confirmed": False,
                "audio_qc_passed": audio_ok,
                "video_qc_passed": video_ok,
                "overflow_issues": len(vor.get("issues") or []),
                "mp4_sha256": dst_sha,
                "media_paths": [
                    f"{CHARACTER_SLOT_ID}/upload_ready.mp4",
                    f"{CHARACTER_SLOT_ID}/cover.png",
                ],
                "caption": spec["caption"].strip(),
                "pinned_comment": spec["pinned_comment"].strip(),
            }],
        }
        atomic_write_json(pack_dir / "manifest.json", manifest, stamp_updated=False)

        ch_hist.setdefault("episodes", []).append({
            "episode_number": ch_id,
            "series_id": CHARACTER_SERIES_ID,
            "curriculum_id": entry["curriculum_id"],
            "character": entry["character"],
            "script_type": entry["script_type"],
            "title": display_title,
            "scheduled_date": target_date,
            "scheduled_time_ist": PROPOSED_TIME_IST,
            "pack_id": pack_id,
            "output_dir": f"daily_content/{pack_id}/{CHARACTER_SLOT_ID}",
            "mp4_sha256": dst_sha,
            "audio_qc_passed": audio_ok,
            "video_qc_passed": video_ok,
            "requires_human_pronunciation_review": human_req,
            "pronunciation_confirmed": False,
            "approval_status": "pending_approval",
            "status": "ready_to_upload",
            "published_confirmed": False,
            "created_at_ist": ts_now,
        })
        ch_hist["next_character_number"] = next_num + 1
        ch_hist["last_updated_ist"] = ts_now
        atomic_write_json(ch_hist_path, ch_hist, stamp_updated=False)

        _upsert_calendar_supplemental(root, {
            "date": pack_id,
            "scheduled_date": target_date,
            "series_id": CHARACTER_SERIES_ID,
            "episode_id": ch_id,
            "character": entry["character"],
            "script_type": entry["script_type"],
            "supplemental": True,
            "approval_status": "pending_approval",
            "publishing_status": "not_published",
            "published_slots": [],
            "slot_statuses": {CHARACTER_SLOT_ID: "not_published"},
        })
        _save_char_job(root, {"status": "completed", "date": target_date, "episode_id": ch_id, "character": entry["character"], "stage": "done"})
        log_event(root, "character_generated", f"Generated {ch_id} ({entry['character']}) for {target_date} (pending_approval).")
        return {"ok": True, "date": target_date, "episode_id": ch_id, "pack_id": pack_id, "character": entry["character"], "audio_qc_passed": audio_ok, "video_qc_passed": video_ok, "human_review_required": human_req}


def main() -> None:
    ap = argparse.ArgumentParser(description="MochiTeaches Character Series Production Manager")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    sub = ap.add_subparsers(dest="cmd", required=True)

    sp_act = sub.add_parser("activate")
    sp_act.add_argument("--activation-date", default=DEFAULT_ACTIVATION_DATE)
    sub.add_parser("promote")
    sub.add_parser("rollback")
    sub.add_parser("next-entry")

    sp_gen = sub.add_parser("generate")
    sp_gen.add_argument("--date", required=True)
    sp_gen.add_argument("--isolated-dir", default=None)

    args = ap.parse_args()
    root = Path(args.root).resolve()
    if args.cmd == "activate":
        out = activate_character_series(root, activation_date=args.activation_date)
    elif args.cmd == "promote":
        out = promote_week01_previews_to_production(root)
    elif args.cmd == "rollback":
        out = rollback_character_series(root)
    elif args.cmd == "next-entry":
        ent, nxt = select_next_curriculum_entry_ordered(root)
        out = {"next": {"curriculum_id": ent["curriculum_id"], "character": ent["character"], "script_type": ent["script_type"], "romaji": ent["romaji"]}, "following": nxt["character"] if nxt else None}
    elif args.cmd == "generate":
        iso = Path(args.isolated_dir).resolve() if args.isolated_dir else None
        out = generate_character_day_pack(root, args.date, isolated_dir=iso)
    else:
        raise ValueError(args.cmd)
    print(json.dumps(out, indent=2, ensure_ascii=False))
    if isinstance(out, dict) and out.get("ok") is False:
        sys.exit(1)


if __name__ == "__main__":
    main()
