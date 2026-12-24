#!/usr/bin/env python3
"""MochiTeaches Daily Instagram Content Engine.

Manages spaced-repetition scheduling (Day 0/1/3/7/14, Asia/Kolkata),
independent Reel/Carousel/Story publication tracking, duplicate prevention,
Story format rotation, weekly revision quizzes, audience analytics, and
organized daily_content/YYYY-MM-DD/ packaging.

Never auto-publishes. Never fabricates publication dates or analytics.
"""

from __future__ import annotations

import argparse
import json
import shutil
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from social_renderer import render_carousel, render_story_pair

SLOT_DIRS = {
    "01_Story_0900": ("09:00", "story"),
    "02_Carousel_1300": ("13:00", "carousel"),
    "03_Reel_1930": ("19:30", "reel"),
    "04_Story_2100": ("21:00", "story"),
}

DEFAULT_ROOT = Path(__file__).resolve().parent.parent.parent
try:
    from zoneinfo import ZoneInfo

    IST = ZoneInfo("Asia/Kolkata")
except Exception:
    # Asia/Kolkata (IST) has no DST and is permanently UTC+05:30
    IST = timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata")

CATEGORY_MAP = {
    "Magical Kanji": "visual_kanji_stories",
    "Visual kanji stories": "visual_kanji_stories",
    "Everyday Japanese": "everyday_japanese",
    "Interesting vocabulary": "interesting_vocabulary",
    "Japanese Curiosities": "interesting_vocabulary",
    "Japanese culture": "japanese_culture",
    "Common mistakes": "common_mistakes",
    "Interactive challenges": "interactive_challenges",
    "Japanese Quizzes": "interactive_challenges",
    "Katakana Stories": "visual_kanji_stories",
    "Hiragana Stories": "visual_kanji_stories",
    "Anime expressions": "anime_expressions",
    "Mochi's Little Adventures": "everyday_japanese",
}

STICKER_FOR_FORMAT = {
    "multiple_choice_quiz": "Quiz",
    "two_option_poll": "Poll",
    "guess_the_meaning": "Quiz",
    "find_the_correct_character": "Quiz",
    "guess_the_pronunciation": "Poll",
    "complete_the_sentence": "Quiz",
    "emoji_vocabulary_challenge": "Poll",
    "audience_topic_selection": "Poll",
}


def now_ist() -> datetime:
    return datetime.now(IST)


def today_ist() -> date:
    return now_ist().date()


def parse_date(val: str | None) -> date:
    return date.fromisoformat(val) if val else today_ist()


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save_json(path: Path, data: dict[str, Any]) -> None:
    data["last_updated"] = now_ist().isoformat(timespec="seconds")
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _paths(root: Path) -> dict[str, Path]:
    return {
        "episodes": root / "episode_history.json",
        "analytics": root / "analytics_history.json",
        "calendar": root / "content_calendar.json",
        "queue": root / "revision_queue.json",
        "carousels": root / "carousel_history.json",
        "stories": root / "story_history.json",
        "daily": root / "daily_content",
    }


def _find_episode(ep_hist: dict[str, Any], ep_ref: str) -> dict[str, Any]:
    key = ep_ref.strip().upper()
    for ep in ep_hist.get("episodes", []):
        if str(ep.get("episode_number", "")).upper() == key or str(ep.get("slug", "")).upper() == key:
            return ep
    raise ValueError(f"Episode '{ep_ref}' not found in episode_history.json.")


def cmd_publish(root: Path, ep_ref: str, asset: str, pub_date_str: str | None) -> dict[str, Any]:
    p = _paths(root)
    ep_hist = load_json(p["episodes"])
    queue = load_json(p["queue"])
    car_hist = load_json(p["carousels"])
    st_hist = load_json(p["stories"])
    cal = load_json(p["calendar"])

    ep = _find_episode(ep_hist, ep_ref)
    ep_num = ep["episode_number"]
    pub_date = parse_date(pub_date_str)
    pub_iso = pub_date.isoformat()
    intervals = cal["review_intervals_days"]

    if asset == "reel":
        ep["status"] = "published"
        ep["published_confirmed"] = True
        ep["published_date"] = pub_iso
        save_json(p["episodes"], ep_hist)

        # Schedule Day 1, 3, 7, 14 reviews strictly from confirmed publication date (no duplicates!)
        existing_keys = {(it["episode_number"], it["stage"]) for it in queue["items"]}
        stages = [
            ("day_1_carousel", intervals["carousel_reinforce"], "carousel"),
            ("day_3_story", intervals["story_recall"], "story"),
            ("day_7_weekly_quiz", intervals["weekly_quiz"], "weekly_quiz"),
            ("day_14_revisit", intervals["difficult_revisit"], "revisit"),
        ]
        added = []
        for stage, delta, target_type in stages:
            if (ep_num, stage) not in existing_keys:
                due = (pub_date + timedelta(days=delta)).isoformat()
                item = {
                    "episode_number": ep_num,
                    "slug": ep.get("slug"),
                    "stage": stage,
                    "target_format": target_type,
                    "published_date": pub_iso,
                    "due_date": due,
                    "status": "pending",
                    "completed_date": None,
                }
                queue["items"].append(item)
                added.append(item)
        save_json(p["queue"], queue)
        return {"confirmed": True, "episode": ep_num, "asset": "reel", "published_date": pub_iso, "scheduled_reviews": len(added)}

    if asset == "carousel":
        matched = False
        for c in car_hist["carousels"]:
            if c.get("source_episode", "").upper() == ep_num.upper():
                c["status"] = "published"
                c["published_confirmed"] = True
                c["published_date"] = pub_iso
                matched = True
        if not matched:
            car_hist["carousels"].append({
                "carousel_id": f"car_{ep.get('slug', ep_num.lower())}",
                "source_episode": ep_num,
                "status": "published",
                "published_confirmed": True,
                "published_date": pub_iso,
            })
        save_json(p["carousels"], car_hist)
        for it in queue["items"]:
            if it["episode_number"] == ep_num and it["stage"] == "day_1_carousel":
                it["status"] = "completed"
                it["completed_date"] = pub_iso
        save_json(p["queue"], queue)
        return {"confirmed": True, "episode": ep_num, "asset": "carousel", "published_date": pub_iso}

    if asset == "story":
        matched = False
        for s in st_hist["stories"]:
            if s.get("source_episode", "").upper() == ep_num.upper():
                s["status"] = "published"
                s["published_confirmed"] = True
                s["published_date"] = pub_iso
                matched = True
        if not matched:
            st_hist["stories"].append({
                "story_id": f"st_{ep.get('slug', ep_num.lower())}",
                "source_episode": ep_num,
                "status": "published",
                "published_confirmed": True,
                "published_date": pub_iso,
            })
        save_json(p["stories"], st_hist)
        for it in queue["items"]:
            if it["episode_number"] == ep_num and it["stage"] == "day_3_story":
                it["status"] = "completed"
                it["completed_date"] = pub_iso
        save_json(p["queue"], queue)
        return {"confirmed": True, "episode": ep_num, "asset": "story", "published_date": pub_iso}

    raise ValueError(f"Unsupported asset type: {asset}")


def _next_story_format(cal: dict[str, Any]) -> str:
    formats = cal["story_format_rotation"]
    idx = int(cal.get("next_story_format_index", 0)) % len(formats)
    chosen = formats[idx]
    cal["next_story_format_index"] = (idx + 1) % len(formats)
    return chosen


def cmd_plan_daily(root: Path, target_date_str: str | None, force: bool = False) -> dict[str, Any]:
    p = _paths(root)
    cal = load_json(p["calendar"])
    ep_hist = load_json(p["episodes"])
    queue = load_json(p["queue"])

    t_date = parse_date(target_date_str)
    t_iso = t_date.isoformat()
    pack_dir = p["daily"] / t_iso

    # Duplicate-pack prevention guard
    existing = next((d for d in cal["daily_packs"] if d["date"] == t_iso), None)
    if existing and not force:
        return {
            "duplicate_prevented": True,
            "date": t_iso,
            "message": f"A daily content pack already exists for {t_iso}. Pass --force to overwrite.",
            "existing_pack": existing,
        }

    # Pick carousel target: prefer yesterday's confirmed published Reel (Day 1 due)
    due_carousels = [it for it in queue["items"] if it["status"] == "pending" and it["stage"] == "day_1_carousel" and it["due_date"] <= t_iso]
    if due_carousels:
        carousel_target = {"mode": "review_published", "episode_number": due_carousels[0]["episode_number"], "due_date": due_carousels[0]["due_date"]}
    else:
        carousel_target = {"mode": "standalone_beginner_practice", "episode_number": None, "reason": "Insufficient confirmed Day-1 published lessons due today."}

    # Pick Story target: prefer Day 3 due confirmed published Reel
    due_stories = [it for it in queue["items"] if it["status"] == "pending" and it["stage"] == "day_3_story" and it["due_date"] <= t_iso]
    story_fmt = _next_story_format(cal)
    if due_stories:
        story_target = {"mode": "review_published", "episode_number": due_stories[0]["episode_number"], "format": story_fmt, "sticker": STICKER_FOR_FORMAT[story_fmt]}
    else:
        story_target = {"mode": "standalone_beginner_quiz", "episode_number": None, "format": story_fmt, "sticker": STICKER_FOR_FORMAT[story_fmt], "reason": "Insufficient confirmed Day-3 published lessons due today."}

    # Weekly quiz due?
    due_weekly = [it for it in queue["items"] if it["status"] == "pending" and it["stage"] == "day_7_weekly_quiz" and it["due_date"] <= t_iso]

    plan = {
        "date": t_iso,
        "timezone": "Asia/Kolkata",
        "pack_dir": str(pack_dir),
        "duplicate_prevented": False,
        "next_reel_episode_number": f"EP{ep_hist['next_episode_number']:03d}",
        "carousel_target": carousel_target,
        "story_target": story_target,
        "weekly_quiz_due": len(due_weekly) > 0,
        "weekly_quiz_items": [it["episode_number"] for it in due_weekly],
        "category_balance": compute_category_balance(ep_hist, cal),
    }

    # Ensure organized 4-slot daily directory exists
    for sub in SLOT_DIRS:
        (pack_dir / sub).mkdir(parents=True, exist_ok=True)
    save_json(p["calendar"], cal)
    return plan


def compute_category_balance(ep_hist: dict[str, Any], cal: dict[str, Any]) -> dict[str, Any]:
    counts: Counter[str] = Counter()
    real_eps = [e for e in ep_hist.get("episodes", []) if e.get("episode_number") != "DEMO"]
    targets = cal["category_targets"]
    for ep in real_eps:
        explicit_cat = ep.get("category")
        if explicit_cat in targets:
            cat = explicit_cat
        else:
            cat = CATEGORY_MAP.get(ep.get("series", ""), "interesting_vocabulary")
        counts[cat] += 1
    total = max(1, len(real_eps))
    report = {}
    for cat, target in targets.items():
        actual = round(counts.get(cat, 0) / total, 2)
        report[cat] = {"count": counts.get(cat, 0), "actual_share": actual, "target_share": target, "gap": round(target - actual, 2)}
    return {"total_episodes": len(real_eps), "categories": report}


def _safe_ratio(num: float | None, den: float | None) -> float | None:
    if num is None or den is None or den <= 0:
        return None
    return round(num / den, 4)


def cmd_update_analytics(root: Path, ep_ref: str, asset: str, metrics: dict[str, Any]) -> dict[str, Any]:
    p = _paths(root)
    ep_hist = load_json(p["episodes"])
    analytics = load_json(p["analytics"])
    ep = _find_episode(ep_hist, ep_ref)

    views = metrics.get("views")
    reach = metrics.get("reach")
    likes = metrics.get("likes")
    comments = metrics.get("comments")
    shares = metrics.get("shares")
    saves = metrics.get("saves")
    followers = metrics.get("followers_gained")
    story_viewers = metrics.get("story_viewers")
    story_responses = metrics.get("story_responses")
    correct_poll = metrics.get("correct_poll_responses")

    interactions = None
    if any(v is not None for v in (likes, comments, shares, saves)):
        interactions = sum(v for v in (likes, comments, shares, saves) if v is not None)

    record = {
        "episode_number": ep["episode_number"],
        "slug": ep.get("slug"),
        "series": ep.get("series"),
        "hook": ep.get("hook"),
        "asset": asset,
        "recorded_at": now_ist().isoformat(timespec="seconds"),
        "raw": metrics,
        "computed": {
            "save_rate_per_reach": _safe_ratio(saves, reach or views),
            "share_rate_per_reach": _safe_ratio(shares, reach or views),
            "engagement_rate_per_reach": _safe_ratio(interactions, reach or views),
            "follower_conversion_rate": _safe_ratio(followers, reach or views),
            "story_participation_rate": _safe_ratio(story_responses, story_viewers),
            "poll_accuracy_rate": _safe_ratio(correct_poll, story_responses),
        },
    }
    analytics["records"].append(record)
    save_json(p["analytics"], analytics)
    return record


def cmd_weekly_report(root: Path) -> dict[str, Any]:
    p = _paths(root)
    analytics = load_json(p["analytics"])
    records = analytics.get("records", [])
    min_samples = int(analytics.get("minimum_samples_for_trend", 3))

    if len(records) == 0:
        return {
            "status": "insufficient_data",
            "records_count": 0,
            "message": "No real analytics recorded yet. Use 'update analytics EPXXX' after uploading to record actual Instagram metrics.",
        }

    def avg_metric(field: str, subset: list[dict[str, Any]]) -> float | None:
        vals = [r["computed"][field] for r in subset if r["computed"].get(field) is not None]
        return round(sum(vals) / len(vals), 4) if vals else None

    summary: dict[str, Any] = {
        "status": "preliminary" if len(records) < min_samples else "sufficient",
        "records_count": len(records),
        "minimum_samples_for_trend": min_samples,
        "averages": {
            "save_rate_per_reach": avg_metric("save_rate_per_reach", records),
            "share_rate_per_reach": avg_metric("share_rate_per_reach", records),
            "engagement_rate_per_reach": avg_metric("engagement_rate_per_reach", records),
            "follower_conversion_rate": avg_metric("follower_conversion_rate", records),
            "story_participation_rate": avg_metric("story_participation_rate", records),
            "poll_accuracy_rate": avg_metric("poll_accuracy_rate", records),
        },
    }
    if len(records) >= min_samples:
        by_saves = sorted(records, key=lambda r: r["raw"].get("saves") or 0, reverse=True)
        by_shares = sorted(records, key=lambda r: r["raw"].get("shares") or 0, reverse=True)
        summary["top_saved"] = {"episode": by_saves[0]["episode_number"], "asset": by_saves[0]["asset"], "saves": by_saves[0]["raw"].get("saves")}
        summary["top_shared"] = {"episode": by_shares[0]["episode_number"], "asset": by_shares[0]["asset"], "shares": by_shares[0]["raw"].get("shares")}
    else:
        summary["note"] = f"Need at least {min_samples} records before drawing category or hook trends."
    return summary


def cmd_calendar(root: Path) -> dict[str, Any]:
    p = _paths(root)
    ep_hist = load_json(p["episodes"])
    cal = load_json(p["calendar"])
    queue = load_json(p["queue"])
    t_iso = today_ist().isoformat()
    pending = [it for it in queue["items"] if it["status"] == "pending"]
    due_now = [it for it in pending if it["due_date"] <= t_iso]
    upcoming = [it for it in pending if it["due_date"] > t_iso]
    return {
        "today_ist": t_iso,
        "next_episode_number": ep_hist["next_episode_number"],
        "unpublished_episodes": [e["episode_number"] for e in ep_hist["episodes"] if not e.get("published_confirmed") and e.get("episode_number") != "DEMO"],
        "due_now": due_now,
        "upcoming_reviews": sorted(upcoming, key=lambda x: x["due_date"]),
        "daily_packs_count": len(cal["daily_packs"]),
        "category_balance": compute_category_balance(ep_hist, cal),
    }


def build_weekly_quiz_spec(root: Path) -> dict[str, Any]:
    """Build a 5-question mixed weekly revision quiz with varied A/B/C answer positions."""
    p = _paths(root)
    ep_hist = load_json(p["episodes"])
    published = [e for e in ep_hist["episodes"] if e.get("published_confirmed") and e.get("vocabulary")]
    pool_eps = published if len(published) >= 2 else [e for e in ep_hist["episodes"] if e.get("episode_number") != "DEMO" and e.get("vocabulary")]
    mode = "published_revision" if len(published) >= 2 else "beginner_practice_insufficient_published"

    vocab_bank: list[dict[str, str]] = []
    for ep in pool_eps:
        for v in ep["vocabulary"]:
            vocab_bank.append({
                "ep": ep["episode_number"],
                "char": v["character"],
                "reading": v["reading"],
                "romaji": v["romaji"],
                "meaning": v["meaning"].split("(")[0].strip(),
            })

    # Choose up to 5 distinct characters
    seen: set[str] = set()
    chosen: list[dict[str, str]] = []
    for item in vocab_bank:
        if item["char"] not in seen:
            seen.add(item["char"])
            chosen.append(item)
        if len(chosen) == 5:
            break

    labels = ["A", "B", "C"]
    slides: list[dict[str, Any]] = [{
        "type": "cover",
        "filename": "01_cover.png",
        "tag": "Weekly Revision" if mode == "published_revision" else "Beginner Practice Quiz",
        "headline": "Can you score 5 / 5?",
        "hero_jp": "復習",
        "sub": "5 quick questions with Mochi",
        "pose": "happy",
        "accent": "teal",
    }]
    answer_rows: list[dict[str, str]] = []
    questions_meta: list[dict[str, Any]] = []

    for i, target in enumerate(chosen):
        distractors = [x["char"] for x in vocab_bank if x["char"] != target["char"]]
        # Deterministic unique distractors
        uniq_d: list[str] = []
        for d in distractors:
            if d not in uniq_d:
                uniq_d.append(d)
            if len(uniq_d) == 2:
                break
        while len(uniq_d) < 2:
            uniq_d.append("山" if "山" not in uniq_d and target["char"] != "山" else "川")

        ans_pos = (i * 2 + 1) % 3  # Varied positions: B, A, C, B, A
        ordered = uniq_d[:]
        ordered.insert(ans_pos, target["char"])
        opts = [{"label": labels[j], "text": ordered[j]} for j in range(3)]

        slides.append({
            "type": "quiz",
            "filename": f"{i + 2:02d}_q{i + 1}.png",
            "tag": f"Question {i + 1} / {len(chosen)}",
            "question": f'Which means "{target["meaning"]}"?',
            "options": opts,
            "cta": "Hold your answer & swipe!",
            "pose": "thinking" if i % 2 == 0 else "curious",
        })
        answer_rows.append({"q": f"Q{i + 1} ({target['meaning']})", "a": f"{labels[ans_pos]}. {target['char']} ({target['romaji']})"})
        questions_meta.append({"index": i + 1, "episode": target["ep"], "prompt": target["meaning"], "answer": target["char"], "label": labels[ans_pos]})

    slides.append({
        "type": "answer",
        "filename": f"{len(chosen) + 2:02d}_answers.png",
        "tag": "Score Check",
        "headline": "Answer Key",
        "items": answer_rows,
        "cta": "Comment your score out of 5! @mochiteaches",
        "pose": "celebrate",
    })

    return {
        "mode": mode,
        "question_count": len(chosen),
        "slides": slides,
        "questions": questions_meta,
        "caption": (
            f"Weekly Japanese Revision Quiz! 🦊\n"
            f"Can you get all {len(chosen)} right?\n\n"
            "Swipe through, keep count, and share your score in the comments before peeking at the last slide!\n\n"
            "#LearnJapanese #JapaneseQuiz #KanjiPractice #MochiTeaches #Nihongo #JLPTN5"
        ),
    }


def _img_info(path: Path) -> dict[str, Any]:
    with Image.open(path) as im:
        return {"file": path.name, "width": im.width, "height": im.height, "bytes": path.stat().st_size}


def _load_preview_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = (
        [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf"]
        if bold
        else [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf"]
    )
    for c in candidates:
        if Path(c).exists():
            return ImageFont.truetype(c, size=size)
    return ImageFont.load_default()


def _fit_paste(canvas: Image.Image, img_path: Path, box: tuple[int, int, int, int]) -> None:
    x1, y1, x2, y2 = box
    bw, bh = x2 - x1, y2 - y1
    with Image.open(img_path) as im:
        im = im.convert("RGB")
        im.thumbnail((bw, bh), Image.Resampling.LANCZOS)
        px = x1 + (bw - im.width) // 2
        py = y1 + (bh - im.height) // 2
        canvas.paste(im, (px, py))


def _read_text_opt(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig").strip() if path.exists() else ""


def generate_daily_preview_jpg(pack_dir: Path, manifest: dict[str, Any]) -> Path:
    """Create daily_preview.jpg showing all 4 time slots + carousel strip for quick visual approval."""
    width = 1600
    car_slot = next((s for s in manifest["slots"] if s["slot_id"] == "02_Carousel_1300"), None)
    car_paths = [pack_dir / rel for rel in (car_slot["media_paths"] if car_slot else []) if (pack_dir / rel).suffix.lower() in {".png", ".jpg", ".jpeg"}]
    has_strip = len(car_paths) > 1
    height = 1120 if has_strip else 760

    canvas = Image.new("RGB", (width, height), (245, 239, 224))
    draw = ImageDraw.Draw(canvas)
    f_title = _load_preview_font(34, bold=True)
    f_sub = _load_preview_font(22, bold=False)
    f_slot = _load_preview_font(22, bold=True)
    f_small = _load_preview_font(17, bold=False)

    # Header bar
    draw.rectangle((0, 0, width, 108), fill=(37, 55, 74))
    draw.text((40, 22), f"MOCHITEACHES DAILY PREVIEW  ·  {manifest['date']} ({manifest['timezone']})", font=f_title, fill=(255, 249, 239))
    status_line = f"Approval: {manifest['approval_status'].upper()}   |   Publishing: {manifest['publishing_status'].upper()}   |   Auto-publish: OFF"
    draw.text((40, 68), status_line, font=f_sub, fill=(233, 185, 73))

    # Row 1: 4 chronological time slots
    slot_w = 355
    gap = 30
    start_x = 45
    y_top = 136
    card_h = 560

    for i, slot in enumerate(manifest["slots"]):
        sx = start_x + i * (slot_w + gap)
        draw.rounded_rectangle((sx, y_top, sx + slot_w, y_top + card_h), radius=22, fill=(255, 249, 239), outline=(45, 41, 38), width=3)
        draw.rounded_rectangle((sx + 16, y_top + 14, sx + slot_w - 16, y_top + 54), radius=12, fill=(233, 185, 73))
        label = f"{slot['scheduled_time_ist']} · {slot['content_type'].upper()}"
        draw.text((sx + 28, y_top + 20), label, font=f_slot, fill=(45, 41, 38))
        ep_lbl = f"{slot['slot_id']}  ({slot.get('episode_id') or 'standalone'})"
        draw.text((sx + 20, y_top + 64), ep_lbl, font=f_small, fill=(63, 106, 101))

        # Pick best preview image for each slot
        preview_img = None
        for rel in slot["media_paths"]:
            p_cand = pack_dir / rel
            if p_cand.exists() and p_cand.name.lower() == "cover.png":
                preview_img = p_cand
                break
        if preview_img is None:
            for rel in slot["media_paths"]:
                p_cand = pack_dir / rel
                if p_cand.exists() and p_cand.suffix.lower() in {".png", ".jpg", ".jpeg"}:
                    preview_img = p_cand
                    break

        img_box = (sx + 18, y_top + 96, sx + slot_w - 18, y_top + card_h - 46)
        if preview_img:
            _fit_paste(canvas, preview_img, img_box)
        else:
            draw.rounded_rectangle(img_box, radius=14, fill=(240, 233, 214), outline=(180, 170, 150), width=2)
            draw.text((sx + 100, y_top + 290), "PENDING MEDIA", font=f_slot, fill=(130, 120, 105))

        media_count = len(slot["media_paths"])
        note = f"{media_count} file(s)" + (" · Native sticker" if slot.get("requires_manual_sticker") else "")
        draw.text((sx + 20, y_top + card_h - 34), note, font=f_small, fill=(45, 41, 38))

    # Row 2: Full carousel slide strip so every slide is approved at a glance
    if has_strip:
        draw.text((45, 722), f"CAROUSEL SLIDES IN ORDER ({len(car_paths)} slides · 13:00 IST)", font=f_slot, fill=(45, 41, 38))
        n = len(car_paths)
        s_gap = 18
        avail = width - 90 - s_gap * (n - 1)
        tw = min(220, avail // n)
        th = 285
        for idx, cp in enumerate(car_paths):
            cx = 45 + idx * (tw + s_gap)
            cy = 762
            draw.rounded_rectangle((cx, cy, cx + tw, cy + th + 34), radius=14, fill=(255, 249, 239), outline=(45, 41, 38), width=2)
            _fit_paste(canvas, cp, (cx + 8, cy + 8, cx + tw - 8, cy + th - 4))
            draw.text((cx + 12, cy + th + 4), cp.name, font=f_small, fill=(63, 106, 101))

    out_jpg = pack_dir / "daily_preview.jpg"
    canvas.save(out_jpg, "JPEG", quality=90)
    return out_jpg


def _build_postiz_payload(slot: dict[str, Any], pack_dir: Path) -> dict[str, Any]:
    """Postiz-API-ready placeholder payload (disabled until Postiz is installed & authorized)."""
    media_list = [{"path": str((pack_dir / rel).resolve()), "relative_path": rel} for rel in slot["media_paths"]]
    post_type_map = {"story": "STORY", "carousel": "CAROUSEL", "reel": "REEL"}
    return {
        "enabled": False,
        "provider": "instagram",
        "type": "schedule",
        "date": slot["scheduled_at_iso"],
        "timezone": "Asia/Kolkata",
        "value": [{"content": slot.get("caption") or "", "image": media_list}],
        "settings": {
            "__type": "instagram",
            "post_type": post_type_map.get(slot["content_type"], "POST"),
            "requires_manual_sticker": bool(slot.get("requires_manual_sticker")),
            "pinned_comment": slot.get("pinned_comment") or None,
        },
        "note": "Schema prepared for future Postiz API integration. Do NOT auto-publish without user authorization.",
    }


def _pack_is_approved(pack_dir: Path) -> bool:
    mf = pack_dir / "manifest.json"
    if not mf.exists():
        return False
    return load_json(mf).get("approval_status") == "approved"


def cmd_assemble_daily(
    root: Path,
    t_date_str: str,
    reel_dir: Path | None,
    carousel_dir: Path | None,
    story_dir: Path | None,
    notes_path: Path | None,
    force: bool,
    ep_reel: str | None = None,
    ep_carousel: str | None = None,
    ep_story: str | None = None,
) -> dict[str, Any]:
    p = _paths(root)
    cal = load_json(p["calendar"])
    cal.setdefault("scheduled_slot_keys", [])
    t_iso = parse_date(t_date_str).isoformat()
    pack_dir = p["daily"] / t_iso

    # NEVER overwrite previously approved content!
    if _pack_is_approved(pack_dir):
        raise RuntimeError(f"Pack for {t_iso} is already APPROVED and locked. Approved content is preserved and cannot be overwritten.")

    existing = next((d for d in cal["daily_packs"] if d["date"] == t_iso), None)
    if existing and not force:
        raise RuntimeError(f"Duplicate scheduling prevented: daily pack for {t_iso} already exists. Pass --force to rebuild an unapproved draft.")

    for sub in SLOT_DIRS:
        (pack_dir / sub).mkdir(parents=True, exist_ok=True)

    # 1. Populate 01_Story_0900 & 04_Story_2100
    st1_dir = pack_dir / "01_Story_0900"
    st2_dir = pack_dir / "04_Story_2100"
    if story_dir and story_dir.exists():
        q_src = next((f for f in (story_dir / "01_question.png", story_dir / "01_story_poll.png") if f.exists()), None)
        a_src = next((f for f in (story_dir / "02_answer.png", story_dir / "02_story_answer.png") if f.exists()), None)
        inst_src = next((f for f in (story_dir / "story_instructions.txt", story_dir.parent / "story_poll_text.txt") if f.exists()), None)
        if q_src:
            shutil.copy2(q_src, st1_dir / "01_question.png")
        if a_src:
            shutil.copy2(a_src, st2_dir / "02_answer.png")
        if inst_src:
            shutil.copy2(inst_src, st1_dir / "story_instructions.txt")
            shutil.copy2(inst_src, st2_dir / "story_instructions.txt")

    # 2. Populate 02_Carousel_1300
    car_dst = pack_dir / "02_Carousel_1300"
    if carousel_dir and carousel_dir.exists() and carousel_dir.resolve() != car_dst.resolve():
        for f in sorted(carousel_dir.iterdir()):
            if f.is_file():
                shutil.copy2(f, car_dst / f.name)
        cap_fallback = carousel_dir.parent / "caption.txt"
        if not (car_dst / "caption.txt").exists() and cap_fallback.exists():
            shutil.copy2(cap_fallback, car_dst / "caption.txt")

    # 3. Populate 03_Reel_1930
    reel_dst = pack_dir / "03_Reel_1930"
    if reel_dir and reel_dir.exists():
        mapping = {
            "upload_ready.mp4": next(reel_dir.glob("*_final.mp4"), None),
            "cover.png": next(reel_dir.glob("cover_*.png"), None),
            "caption.txt": next(reel_dir.glob("*_instagram.txt"), None),
            "pinned_comment.txt": next(reel_dir.glob("*_pinned_comment.txt"), None),
        }
        for dst_name, src in mapping.items():
            if src and src.exists():
                shutil.copy2(src, reel_dst / dst_name)

    if notes_path and notes_path.exists():
        shutil.copy2(notes_path, pack_dir / "educational_notes.md")
    elif not (pack_dir / "educational_notes.md").exists():
        (pack_dir / "educational_notes.md").write_text("# Educational Notes\n\nPopulate verified episode references here.\n", encoding="utf-8")

    # Build ordered manifest slots (chronological IST schedule!)
    slot_meta = [
        ("01_Story_0900", "09:00", "story", ep_story, True),
        ("02_Carousel_1300", "13:00", "carousel", ep_carousel, False),
        ("03_Reel_1930", "19:30", "reel", ep_reel, False),
        ("04_Story_2100", "21:00", "story", ep_story, False),
    ]
    slots: list[dict[str, Any]] = []
    slot_keys: list[str] = []
    for slot_id, hhmm, ctype, ep_id, manual_sticker in slot_meta:
        sdir = pack_dir / slot_id
        media_files = sorted(f for f in sdir.iterdir() if f.is_file() and f.suffix.lower() in {".png", ".jpg", ".jpeg", ".mp4"})
        rel_media = [f"{slot_id}/{f.name}" for f in media_files]
        slot_key = f"{t_iso}|{slot_id}|{ep_id or 'standalone'}|{ctype}"
        slot_keys.append(slot_key)
        slot_obj: dict[str, Any] = {
            "slot_id": slot_id,
            "slot_key": slot_key,
            "scheduled_time_ist": hhmm,
            "scheduled_at_iso": f"{t_iso}T{hhmm}:00+05:30",
            "timezone": "Asia/Kolkata",
            "content_type": ctype,
            "episode_id": ep_id,
            "media_paths": rel_media,
            "caption": _read_text_opt(sdir / "caption.txt"),
            "pinned_comment": _read_text_opt(sdir / "pinned_comment.txt"),
            "sticker_instructions": _read_text_opt(sdir / "story_instructions.txt") if ctype == "story" else "",
            "requires_manual_sticker": manual_sticker,
            "approval_status": "pending_approval",
            "publishing_status": "not_published",
            "published_confirmed": False,
        }
        slot_obj["postiz_payload"] = _build_postiz_payload(slot_obj, pack_dir)
        slots.append(slot_obj)

    manifest: dict[str, Any] = {
        "schema_version": "1.0",
        "brand": "MochiTeaches",
        "handle": "@mochiteaches",
        "date": t_iso,
        "timezone": "Asia/Kolkata",
        "created_at": now_ist().isoformat(timespec="seconds"),
        "approved_at": None,
        "approval_status": "pending_approval",
        "publishing_status": "not_published",
        "auto_publish": False,
        "postiz_integration": {"status": "prepared_not_installed", "api_enabled": False},
        "preview_image": "daily_preview.jpg",
        "slots": slots,
    }
    save_json(pack_dir / "manifest.json", manifest)

    preview_path = generate_daily_preview_jpg(pack_dir, manifest)

    car_imgs = [_img_info(x) for x in sorted(car_dst.glob("*.png"))]
    st_imgs = [_img_info(x) for x in sorted(list(st1_dir.glob("*.png")) + list(st2_dir.glob("*.png")))]
    checklist = (
        f"MOCHITEACHES DAILY PUBLISHING CHECKLIST — {t_iso} (Asia/Kolkata)\n"
        "=============================================================\n"
        "[ ] 0. Visually inspect daily_preview.jpg and run: approve " + t_iso + "\n"
        "[ ] 1. 09:00 IST — Post 01_Story_0900/01_question.png + native sticker (see story_instructions.txt)\n"
        "[ ] 2. 13:00 IST — Post 02_Carousel_1300 slides in order (1080x1350) with caption.txt\n"
        "[ ] 3. 19:30 IST — Post 03_Reel_1930/upload_ready.mp4 with cover.png, caption.txt & pinned_comment.txt\n"
        "[ ] 4. 21:00 IST — Post 04_Story_2100/02_answer.png\n"
        "[ ] 5. Confirm uploads: 'published EPXXX reel' / 'published EPXXX carousel' / 'published EPXXX story'\n"
        "[ ] 6. Auto-publish is OFF; record real stats later via 'update analytics EPXXX'\n"
    )
    (pack_dir / "publishing_checklist.txt").write_text(checklist, encoding="utf-8")

    qc = {
        "date": t_iso,
        "timezone": "Asia/Kolkata",
        "layout_slots": list(SLOT_DIRS.keys()),
        "preview_jpg": preview_path.name,
        "manifest_present": (pack_dir / "manifest.json").exists(),
        "carousel_images": car_imgs,
        "carousel_dims_ok": all(i["width"] == 1080 and i["height"] == 1350 for i in car_imgs),
        "story_images": st_imgs,
        "story_dims_ok": all(i["width"] == 1080 and i["height"] == 1920 for i in st_imgs),
        "reel_present": (reel_dst / "upload_ready.mp4").exists(),
        "story_instructions_present": (st1_dir / "story_instructions.txt").exists(),
        "checklist_present": (pack_dir / "publishing_checklist.txt").exists(),
        "approval_status": "pending_approval",
        "auto_published": False,
    }
    save_json(pack_dir / "qc_report.json", qc)

    # Update calendar + duplicate slot key guard
    cal["daily_packs"] = [d for d in cal["daily_packs"] if d["date"] != t_iso]
    cal["daily_packs"].append({
        "date": t_iso,
        "path": str(pack_dir),
        "approval_status": "pending_approval",
        "publishing_status": "not_published",
        "carousel_count": len(car_imgs),
        "story_count": len(st_imgs),
        "has_reel": (reel_dst / "upload_ready.mp4").exists(),
    })
    for k in slot_keys:
        if k not in cal["scheduled_slot_keys"]:
            cal["scheduled_slot_keys"].append(k)
    save_json(p["calendar"], cal)
    return qc


def cmd_prepare_tomorrow(
    root: Path,
    date_override: str | None,
    reel_dir: Path | None,
    carousel_dir: Path | None,
    story_dir: Path | None,
    notes_path: Path | None,
    ep_reel: str | None,
    ep_carousel: str | None,
    ep_story: str | None,
    force: bool,
) -> dict[str, Any]:
    target = parse_date(date_override) if date_override else (today_ist() + timedelta(days=1))
    t_iso = target.isoformat()
    pack_dir = _paths(root)["daily"] / t_iso
    if _pack_is_approved(pack_dir):
        return {
            "preserved_approved": True,
            "date": t_iso,
            "message": f"Pack for {t_iso} is already APPROVED and preserved unchanged.",
        }
    plan = cmd_plan_daily(root, t_iso, force=force)
    if plan.get("duplicate_prevented"):
        return plan
    qc = cmd_assemble_daily(
        root,
        t_iso,
        reel_dir,
        carousel_dir,
        story_dir,
        notes_path,
        force=force,
        ep_reel=ep_reel,
        ep_carousel=ep_carousel or plan["carousel_target"].get("episode_number"),
        ep_story=ep_story or plan["story_target"].get("episode_number"),
    )
    return {"prepared_for": t_iso, "plan": plan, "qc": qc}


def cmd_show_pack(root: Path, t_date_str: str | None) -> dict[str, Any]:
    t_iso = parse_date(t_date_str).isoformat()
    pack_dir = _paths(root)["daily"] / t_iso
    mf = pack_dir / "manifest.json"
    if not mf.exists():
        return {"date": t_iso, "timezone": "Asia/Kolkata", "exists": False, "message": f"No prepared pack found for {t_iso}."}
    manifest = load_json(mf)
    return {
        "date": t_iso,
        "exists": True,
        "approval_status": manifest["approval_status"],
        "publishing_status": manifest["publishing_status"],
        "approved_at": manifest.get("approved_at"),
        "preview_image": str(pack_dir / manifest["preview_image"]),
        "manifest_path": str(mf),
        "slots": [
            {
                "slot_id": s["slot_id"],
                "time_ist": s["scheduled_time_ist"],
                "type": s["content_type"],
                "episode_id": s.get("episode_id"),
                "media_count": len(s["media_paths"]),
                "media_paths": s["media_paths"],
                "approval_status": s["approval_status"],
                "publishing_status": s["publishing_status"],
            }
            for s in manifest["slots"]
        ],
    }


def cmd_approve(root: Path, t_date_str: str) -> dict[str, Any]:
    p = _paths(root)
    t_iso = parse_date(t_date_str).isoformat()
    pack_dir = p["daily"] / t_iso
    mf = pack_dir / "manifest.json"
    if not mf.exists():
        raise FileNotFoundError(f"Cannot approve {t_iso}: manifest.json not found in {pack_dir}.")
    manifest = load_json(mf)
    if manifest.get("approval_status") == "approved":
        return {"already_approved": True, "date": t_iso, "approved_at": manifest.get("approved_at"), "publishing_status": manifest["publishing_status"]}

    ts = now_ist().isoformat(timespec="seconds")
    manifest["approval_status"] = "approved"
    manifest["approved_at"] = ts
    for s in manifest["slots"]:
        s["approval_status"] = "approved"
    save_json(mf, manifest)
    generate_daily_preview_jpg(pack_dir, manifest)

    cal = load_json(p["calendar"])
    for d in cal["daily_packs"]:
        if d["date"] == t_iso:
            d["approval_status"] = "approved"
            d["approved_at"] = ts
    save_json(p["calendar"], cal)
    return {"approved": True, "date": t_iso, "approved_at": ts, "publishing_status": "not_published", "note": "Approved for manual upload (never auto-published)."}


def cmd_show_pending(root: Path) -> dict[str, Any]:
    p = _paths(root)
    cal = load_json(p["calendar"])
    ep_hist = load_json(p["episodes"])
    car_hist = load_json(p["carousels"])
    st_hist = load_json(p["stories"])

    pending_packs = [d for d in cal.get("daily_packs", []) if d.get("approval_status") != "approved" or d.get("publishing_status") != "published"]
    unpub_reels = [e["episode_number"] for e in ep_hist["episodes"] if not e.get("published_confirmed") and e.get("episode_number") != "DEMO"]
    unpub_cars = [c["source_episode"] for c in car_hist["carousels"] if not c.get("published_confirmed")]
    unpub_sts = [s["source_episode"] for s in st_hist["stories"] if not s.get("published_confirmed")]
    return {
        "today_ist": today_ist().isoformat(),
        "pending_daily_packs": pending_packs,
        "unpublished_reels": unpub_reels,
        "unpublished_carousels": unpub_cars,
        "unpublished_stories": unpub_sts,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="MochiTeaches Daily Instagram Content Engine")
    ap.add_argument("--root", default=str(DEFAULT_ROOT), help="Workspace root containing history JSON files")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sp_pub = sub.add_parser("publish")
    sp_pub.add_argument("episode")
    sp_pub.add_argument("asset", choices=["reel", "carousel", "story"])
    sp_pub.add_argument("--date", default=None)

    sp_plan = sub.add_parser("plan-daily")
    sp_plan.add_argument("--date", default=None)
    sp_plan.add_argument("--force", action="store_true")

    sub.add_parser("calendar")
    sub.add_parser("weekly-report")

    sp_ana = sub.add_parser("update-analytics")
    sp_ana.add_argument("episode")
    sp_ana.add_argument("--asset", default="reel", choices=["reel", "carousel", "story"])
    sp_ana.add_argument("--views", type=int)
    sp_ana.add_argument("--reach", type=int)
    sp_ana.add_argument("--likes", type=int)
    sp_ana.add_argument("--comments", type=int)
    sp_ana.add_argument("--shares", type=int)
    sp_ana.add_argument("--saves", type=int)
    sp_ana.add_argument("--followers-gained", type=int)
    sp_ana.add_argument("--avg-watch-time", type=float)
    sp_ana.add_argument("--story-viewers", type=int)
    sp_ana.add_argument("--story-responses", type=int)
    sp_ana.add_argument("--correct-poll-responses", type=int)

    sp_car = sub.add_parser("render-carousel")
    sp_car.add_argument("--spec", required=True)
    sp_car.add_argument("--out-dir", required=True)

    sp_st = sub.add_parser("render-story")
    sp_st.add_argument("--spec", required=True)
    sp_st.add_argument("--out-dir", required=True)

    sp_wk = sub.add_parser("weekly-quiz")
    sp_wk.add_argument("--out-dir", required=True)
    sp_wk.add_argument("--date", default=None)

    sp_asm = sub.add_parser("assemble-daily")
    sp_asm.add_argument("--date", required=True)
    sp_asm.add_argument("--reel-dir", default=None)
    sp_asm.add_argument("--carousel-dir", default=None)
    sp_asm.add_argument("--story-dir", default=None)
    sp_asm.add_argument("--ep-reel", default=None)
    sp_asm.add_argument("--ep-carousel", default=None)
    sp_asm.add_argument("--ep-story", default=None)
    sp_asm.add_argument("--notes", default=None)
    sp_asm.add_argument("--force", action="store_true")

    sp_pt = sub.add_parser("prepare-tomorrow")
    sp_pt.add_argument("--date", default=None)
    sp_pt.add_argument("--reel-dir", default=None)
    sp_pt.add_argument("--carousel-dir", default=None)
    sp_pt.add_argument("--story-dir", default=None)
    sp_pt.add_argument("--ep-reel", default=None)
    sp_pt.add_argument("--ep-carousel", default=None)
    sp_pt.add_argument("--ep-story", default=None)
    sp_pt.add_argument("--notes", default=None)
    sp_pt.add_argument("--force", action="store_true")

    sp_stoday = sub.add_parser("show-today")
    sp_stoday.add_argument("--date", default=None)

    sp_app = sub.add_parser("approve")
    sp_app.add_argument("date")

    sub.add_parser("show-pending")

    args = ap.parse_args()
    root = Path(args.root).resolve()

    if args.cmd == "publish":
        out = cmd_publish(root, args.episode, args.asset, args.date)
    elif args.cmd == "plan-daily":
        out = cmd_plan_daily(root, args.date, args.force)
    elif args.cmd == "calendar":
        out = cmd_calendar(root)
    elif args.cmd == "weekly-report":
        out = cmd_weekly_report(root)
    elif args.cmd == "update-analytics":
        metrics = {
            "views": args.views,
            "reach": args.reach,
            "likes": args.likes,
            "comments": args.comments,
            "shares": args.shares,
            "saves": args.saves,
            "followers_gained": args.followers_gained,
            "avg_watch_time_s": args.avg_watch_time,
            "story_viewers": args.story_viewers,
            "story_responses": args.story_responses,
            "correct_poll_responses": args.correct_poll_responses,
        }
        out = cmd_update_analytics(root, args.episode, args.asset, metrics)
    elif args.cmd == "render-carousel":
        res = render_carousel(load_json(Path(args.spec)), Path(args.out_dir))
        out = {"slides_rendered": len(res), "files": [str(x) for x in res]}
    elif args.cmd == "render-story":
        res = render_story_pair(load_json(Path(args.spec)), Path(args.out_dir))
        out = {k: str(v) for k, v in res.items()}
    elif args.cmd == "weekly-quiz":
        spec = build_weekly_quiz_spec(root)
        out_dir = Path(args.out_dir)
        files = render_carousel(spec, out_dir)
        save_json(out_dir / "weekly_quiz.json", {"mode": spec["mode"], "questions": spec["questions"], "date": parse_date(args.date).isoformat()})
        cal = load_json(_paths(root)["calendar"])
        cal.setdefault("weekly_quizzes", []).append({"date": parse_date(args.date).isoformat(), "mode": spec["mode"], "out_dir": str(out_dir), "question_count": spec["question_count"]})
        save_json(_paths(root)["calendar"], cal)
        out = {"mode": spec["mode"], "question_count": spec["question_count"], "slides": [str(f) for f in files]}
    elif args.cmd == "assemble-daily":
        out = cmd_assemble_daily(
            root,
            args.date,
            Path(args.reel_dir) if args.reel_dir else None,
            Path(args.carousel_dir) if args.carousel_dir else None,
            Path(args.story_dir) if args.story_dir else None,
            Path(args.notes) if args.notes else None,
            args.force,
            ep_reel=args.ep_reel,
            ep_carousel=args.ep_carousel,
            ep_story=args.ep_story,
        )
    elif args.cmd == "prepare-tomorrow":
        out = cmd_prepare_tomorrow(
            root,
            args.date,
            Path(args.reel_dir) if args.reel_dir else None,
            Path(args.carousel_dir) if args.carousel_dir else None,
            Path(args.story_dir) if args.story_dir else None,
            Path(args.notes) if args.notes else None,
            args.ep_reel,
            args.ep_carousel,
            args.ep_story,
            args.force,
        )
    elif args.cmd == "show-today":
        out = cmd_show_pack(root, args.date)
    elif args.cmd == "approve":
        out = cmd_approve(root, args.date)
    elif args.cmd == "show-pending":
        out = cmd_show_pending(root)
    else:
        raise ValueError(args.cmd)

    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
