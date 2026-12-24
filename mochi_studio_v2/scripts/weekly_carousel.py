#!/usr/bin/env python3
"""Weekly Weekend Revision Carousel Generator (Saturday Character + Sunday Beginner/N5).

Strict rules:
- Saturday 13:00 IST (`character_revision`): quizzes ONLY confirmed published Character lessons (`CHxxx`).
- Sunday 13:00 IST (`beginner_n5_quiz`): quizzes ONLY confirmed published Regular lessons (`EPxxx`).
- NEVER fabricates published lessons to fill slides.
- Proportionately sizes quiz for partial first weeks (minimum 1 published source lesson; otherwise defers cleanly).
- Writes independent supplemental manifest (`is_weekly_revision: true`, `series_id: "weekly_revision"`).
- Always starts `pending_approval` — NEVER auto-approves or auto-publishes.
- Idempotent per `(date, revision_type)` so duplicate weekly Carousels can never be created.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from automation_core import DEFAULT_ROOT, atomic_write_json, load_json_safe, log_event, now_ist, process_lock
from content_policy import expected_carousel_type_for_date
from social_renderer import render_carousel

WEEKLY_SERIES_ID = "weekly_revision"
CAROUSEL_SLOT_ID = "02_Carousel_1300"


def _week_window_for(target_date: str) -> tuple[str, str]:
    d = date.fromisoformat(target_date)
    start = d - timedelta(days=6)
    return start.isoformat(), d.isoformat()


def find_weekly_carousel_for_date(root: Path, target_date: str) -> Path | None:
    daily = root / "daily_content"
    if not daily.is_dir():
        return None
    for mp in sorted(daily.glob("*/manifest.json")):
        try:
            mf = load_json_safe(mp)
        except Exception:
            continue
        sd = str(mf.get("scheduled_date") or mf.get("date") or "")[:10]
        if sd == target_date and (mf.get("is_weekly_revision") or mf.get("series_id") == WEEKLY_SERIES_ID):
            return mp.parent
    return None


def _collect_published_sources(root: Path, rev_type: str, target_date: str) -> list[dict[str, Any]]:
    w_start, w_end = _week_window_for(target_date)
    if rev_type == "character_revision":
        ch = load_json_safe(root / "character_history.json", {"episodes": []})
        eps = [e for e in (ch.get("episodes") or []) if isinstance(e, dict) and e.get("published_confirmed")]
        recent = [e for e in eps if w_start <= str(e.get("published_date") or "")[:10] <= w_end]
        return recent or eps[-5:]
    eh = load_json_safe(root / "episode_history.json", {"episodes": []})
    eps = [e for e in (eh.get("episodes") or []) if isinstance(e, dict) and e.get("published_confirmed") and e.get("episode_number") != "DEMO"]
    recent = [e for e in eps if w_start <= str(e.get("published_date") or "")[:10] <= w_end]
    return recent or eps[-5:]


def build_weekly_carousel_spec(rev_type: str, sources: list[dict[str, Any]], target_date: str) -> dict[str, Any]:
    """Build an engaging 4–8 slide quiz spec strictly from actual confirmed published lessons."""
    used = sources[:5]
    ans_letters = ["A", "B", "C"]
    slides: list[dict[str, Any]] = []
    answer_lines: list[str] = []
    ep_refs: list[str] = []

    if rev_type == "character_revision":
        slides.append({
            "filename": "01_cover.png",
            "type": "cover",
            "tag": "Weekly Character Quiz",
            "headline": "Can you remember this week's Japanese characters?",
            "hero_jp": " · ".join(str(x.get("character") or "あ") for x in used[:3]),
            "sub": f"{len(used)} quick question{'s' if len(used)!=1 else ''} · Swipe to play!",
            "accent": "red",
            "pose": "curious",
        })
        pool = ["a", "i", "u", "e", "o", "ka", "ki", "ku", "mountain", "river"]
        for i, ch_ep in enumerate(used, start=1):
            ch_id = str(ch_ep.get("episode_number") or f"CH{i:03d}")
            ep_refs.append(ch_id)
            ch_char = str(ch_ep.get("character") or "")
            reading = str(ch_ep.get("reading_display") or ch_ep.get("example_meaning") or "").split("·")[0].strip()
            ex_word = str(ch_ep.get("example_word") or "")
            corr_lbl = ans_letters[(i - 1) % 3]
            distractors = [x for x in pool if x.lower() != reading.lower()][:2]
            opts = []
            di = 0
            for lbl in ans_letters:
                opts.append({"label": lbl, "text": reading if lbl == corr_lbl else distractors[di]})
                if lbl != corr_lbl:
                    di += 1
            slides.append({
                "filename": f"{i+1:02d}_quiz.png",
                "type": "quiz",
                "tag": f"Q{i} · {ch_id}",
                "question": f"Which reading matches {ch_char}?" + (f" (seen in {ex_word})" if ex_word else ""),
                "options": opts,
                "pose": "thinking",
            })
            answer_lines.append(f"Q{i}: {corr_lbl} — {ch_char} ({reading})")
        title = f"Weekly Character Revision Quiz ({len(used)}Q)"
        caption = (
            f"Saturday Character Revision Quiz! Can you score {len(used)}/{len(used)}? 🦊✨\n\n"
            + f"Reviewing {', '.join(ep_refs)} from this week's One Japanese Character a Day series.\n\n"
            + "Swipe to test yourself and comment your score below!\n\n"
            + "#LearnJapanese #Hiragana #Katakana #JapaneseQuiz #MochiTeaches #Nihongo"
        )
        pinned = f"How did you score — {len(used)}/{len(used)}? Which character tripped you up this week? 🦊"
    else:
        slides.append({
            "filename": "01_cover.png",
            "type": "cover",
            "tag": "Beginner / N5 Weekly Quiz",
            "headline": "How much Japanese did you learn this week?",
            "hero_jp": "復習",
            "sub": f"{len(used)} real-life questions · Swipe!",
            "accent": "teal",
            "pose": "curious",
        })
        fallback_distractors = ["Goodnight", "Train station", "Please wait", "Delicious"]
        for i, ep in enumerate(used, start=1):
            ep_id = str(ep.get("episode_number") or f"EP{i:03d}")
            ep_refs.append(ep_id)
            vocab = (ep.get("vocabulary") or [{}])[0] if isinstance(ep.get("vocabulary"), list) and ep.get("vocabulary") else {}
            jp = str(vocab.get("character") or ep.get("jp_hero") or ep.get("title") or ep_id)
            mn = str(vocab.get("short_meaning") or vocab.get("meaning") or ep.get("title") or "").split("/")[0].split("(")[0].strip()[:26]
            corr_lbl = ans_letters[(i - 1) % 3]
            d_list = [x for x in fallback_distractors if x.lower() != mn.lower()][:2]
            opts = []
            di = 0
            for lbl in ans_letters:
                opts.append({"label": lbl, "text": mn if lbl == corr_lbl else d_list[di]})
                if lbl != corr_lbl:
                    di += 1
            slides.append({
                "filename": f"{i+1:02d}_quiz.png",
                "type": "quiz",
                "tag": f"Q{i} · {ep_id}",
                "question": f"What does {jp} mean?",
                "options": opts,
                "pose": "thinking",
            })
            answer_lines.append(f"Q{i}: {corr_lbl} — {jp} = {mn}")
        title = f"Weekly Beginner/N5 Quiz ({len(used)}Q)"
        caption = (
            f"Sunday Beginner/N5 Quiz! How much Japanese stuck this week? 🦊✨\n\n"
            + f"Covering {', '.join(ep_refs)} taught on @mochiteaches.\n\n"
            + "Comment your score & tell us what topic to tackle next!\n\n"
            + "#LearnJapanese #JLPTN5 #JapaneseQuiz #MochiTeaches #StudyJapanese #Nihongo"
        )
        pinned = f"Drop your score (out of {len(used)}) and one topic you want next week! 🦊"

    slides.append({
        "filename": f"{len(slides)+1:02d}_answer.png",
        "type": "answer",
        "tag": "Answer Key",
        "answer_jp": "答え",
        "reading": f"{len(used)} question{'s' if len(used)!=1 else ''}",
        "meaning": " | ".join(answer_lines[:3]),
        "note": (" | ".join(answer_lines[3:]) if len(answer_lines) > 3 else "Save this post for Sunday review!"),
        "pose": "celebrate",
    })
    slides.append({
        "filename": f"{len(slides)+1:02d}_cta.png",
        "type": "cover",
        "tag": "Comment Your Score!",
        "headline": "Nice work! What was your score?",
        "hero_jp": "すごい！",
        "sub": "Save & follow @mochiteaches for daily Japanese!",
        "accent": "gold",
        "pose": "celebrate",
    })
    return {
        "title": title,
        "rev_type": rev_type,
        "target_date": target_date,
        "source_episodes": ep_refs,
        "slides": slides,
        "caption": caption,
        "pinned_comment": pinned,
    }


def generate_weekly_carousel(
    root: Path,
    target_date: str,
    *,
    rev_type: str | None = None,
    isolated_out: Path | None = None,
    render_pngs: bool = True,
) -> dict[str, Any]:
    """Generate Saturday Character Revision or Sunday Beginner/N5 Quiz Carousel (pending_approval)."""
    rtype = rev_type or expected_carousel_type_for_date(root, target_date)
    if rtype not in ("character_revision", "beginner_n5_quiz"):
        return {"ok": True, "skipped": True, "date": target_date, "reason": "not_a_weekly_carousel_day"}

    if isolated_out is None:
        existing = find_weekly_carousel_for_date(root, target_date)
        if existing is not None:
            return {"ok": True, "skipped": True, "date": target_date, "pack_id": existing.name, "reason": "already_exists"}

    sources = _collect_published_sources(root, rtype, target_date)
    if not sources:
        return {
            "ok": True,
            "deferred": True,
            "status": "awaiting_published_lessons",
            "date": target_date,
            "rev_type": rtype,
            "reason": f"No confirmed published source lessons available yet for {rtype}.",
        }

    spec = build_weekly_carousel_spec(rtype, sources, target_date)
    pack_id = f"{target_date}_weekly_{rtype}"
    if isolated_out is not None:
        slot_dir = isolated_out / pack_id / CAROUSEL_SLOT_ID
        pack_dir = isolated_out / pack_id
    else:
        pack_dir = root / "daily_content" / pack_id
        slot_dir = pack_dir / CAROUSEL_SLOT_ID

    with process_lock(root, f"weekly_carousel_{target_date}"):
        slot_dir.mkdir(parents=True, exist_ok=True)
        if render_pngs:
            render_carousel(spec, slot_dir)
        else:
            for sl in spec["slides"]:
                (slot_dir / sl["filename"]).write_bytes(b"PNG_STUB")
        (slot_dir / "caption.txt").write_text(spec["caption"] + "\n", encoding="utf-8")
        (slot_dir / "pinned_comment.txt").write_text(spec["pinned_comment"] + "\n", encoding="utf-8")

        media_paths = [f"{CAROUSEL_SLOT_ID}/{sl['filename']}" for sl in spec["slides"]]
        slot_key = f"{pack_id}|{CAROUSEL_SLOT_ID}|WEEKLY_{rtype.upper()}|carousel"
        manifest = {
            "schema_version": "1.0",
            "series_id": WEEKLY_SERIES_ID,
            "is_weekly_revision": True,
            "revision_type": rtype,
            "supplemental": True,
            "date": target_date,
            "scheduled_date": target_date,
            "timezone": "Asia/Kolkata",
            "approval_status": "pending_approval",
            "publishing_status": "not_published",
            "source_episodes": spec["source_episodes"],
            "partial_week": len(spec["source_episodes"]) < 5,
            "slots": [{
                "slot_id": CAROUSEL_SLOT_ID,
                "slot_key": slot_key,
                "series_id": WEEKLY_SERIES_ID,
                "is_weekly_revision": True,
                "revision_type": rtype,
                "content_type": "carousel",
                "episode_id": ",".join(spec["source_episodes"][:3]),
                "display_title": spec["title"],
                "scheduled_time_ist": "13:00",
                "scheduled_at_iso": f"{target_date}T13:00:00+05:30",
                "approval_status": "pending_approval",
                "publishing_status": "not_published",
                "published_confirmed": False,
                "requires_manual_sticker": False,
                "media_paths": media_paths,
                "caption": spec["caption"],
                "pinned_comment": spec["pinned_comment"],
            }],
        }
        atomic_write_json(pack_dir / "manifest.json", manifest, stamp_updated=False)

    if isolated_out is None:
        log_event(root, "weekly_carousel_generated", f"Generated {pack_id} from {spec['source_episodes']} (pending_approval)")
    return {
        "ok": True,
        "date": target_date,
        "pack_id": pack_id,
        "rev_type": rtype,
        "title": spec["title"],
        "slide_count": len(spec["slides"]),
        "source_episodes": spec["source_episodes"],
        "partial_week": len(spec["source_episodes"]) < 5,
        "status": "pending_approval",
        "pack_dir": str(pack_dir),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="MochiTeaches Weekly Revision Carousel Generator")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--date", required=True)
    ap.add_argument("--type", choices=["character_revision", "beginner_n5_quiz"], default=None)
    ap.add_argument("--isolated-out", default=None)
    args = ap.parse_args()
    iso = Path(args.isolated_out).resolve() if args.isolated_out else None
    out = generate_weekly_carousel(Path(args.root).resolve(), args.date, rev_type=args.type, isolated_out=iso)
    print(json.dumps(out, indent=2, ensure_ascii=False))
    if not out.get("ok"):
        sys.exit(1)


if __name__ == "__main__":
    main()
