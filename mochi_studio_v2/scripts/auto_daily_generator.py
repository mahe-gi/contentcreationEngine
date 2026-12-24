#!/usr/bin/env python3
"""Unattended daily content pack generator for MochiTeaches (06:00 IST).

Security & cost invariants:
- NEVER reads .env.instagram or any publishing credentials.
- Checks for official headless `gemini` CLI; when unavailable (not installed
  or unauthenticated), explicitly logs the blocker and uses our zero-cost
  verified local curriculum bank (`lesson_bank.json`) + local SVG/HyperFrames
  + Kokoro/Edge-TTS + social_renderer pipeline.
- Leaves every generated asset at `pending_approval` and `published_confirmed: false`.
- Never overwrites an approved or published daily pack.
- Supports `--supplemental-ep` to build EP006 in its own separate pack folder
  (`daily_content/2026-12-23_supplemental_ep006/`) without touching approved `2026-12-23`.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import shutil
import subprocess
import sys
import tempfile
import traceback
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from automation_core import (
    DEFAULT_ROOT,
    IST,
    atomic_write_json,
    is_automation_paused,
    load_automation_state,
    load_json_safe,
    log_event,
    now_ist,
    notify,
    process_lock,
    run_daily_backup,
    run_health_check,
    state_path,
    today_ist_iso,
)
from content_engine import (
    CATEGORY_MAP,
    SLOT_DIRS,
    STICKER_FOR_FORMAT,
    _next_story_format,
    cmd_assemble_daily,
    compute_category_balance,
)
from social_renderer import (
    fit_jp_font_size,
    fit_latin_font_size,
    format_register_label,
    jp_wrap_style,
    render_carousel,
    render_story_pair,
    shorten_quiz_answer_caption,
    shorten_text,
    validate_html_overflow,
)

STUDIO_ROOT = Path(__file__).resolve().parent.parent
LESSON_BANK_PATH = STUDIO_ROOT / "config" / "lesson_bank.json"
REF_COMPOSITION_DIR = STUDIO_ROOT / "templates" / "composition_base"


REQUIRED_LESSON_KEYS = {
    "slug_base", "series", "category", "title", "jp_hero", "speak_text", "reading",
    "romaji", "meaning", "origin_type", "register", "hook",
    "s2_label", "s2_en", "s2_caption", "s2_sub", "s2_color",
    "s3_label", "s3_en", "s3_caption", "s3_sub", "s3_color",
    "s4_label", "s4_en", "s4_caption", "s4_sub", "s4_color",
    "quiz_question", "quiz_options", "answer_label", "answer_text",
    "s6_en", "cta_en", "cover_headline", "hashtags", "pinned_comment", "notes",
}


def _find_agy_cli() -> str | None:
    found = shutil.which("agy")
    if found:
        return found
    cand = Path(os.environ.get("LOCALAPPDATA", "")) / "agy" / "bin" / "agy.exe"
    return str(cand) if cand.is_file() else None


def check_gemini_cli_status() -> dict[str, Any]:
    agy = _find_agy_cli()
    gem = shutil.which("gemini")
    if agy:
        return {
            "available": True,
            "engine": "antigravity_agy_cli",
            "path": agy,
            "mode": "agy_cli_or_scheduled_brief_with_lesson_bank_fallback",
            "reason": "Official Antigravity CLI (`agy`) detected; personal Google login supported via one-time `agy login` with zero extra API billing.",
        }
    if gem:
        return {
            "available": True,
            "engine": "gemini_cli",
            "path": gem,
            "mode": "gemini_cli_api_key_only",
            "reason": "`gemini` CLI detected (requires GEMINI_API_KEY; personal Google login unsupported).",
        }
    return {
        "available": False,
        "engine": "antigravity_sidecar_plus_lesson_bank",
        "mode": "scheduled_research_brief_or_lesson_bank_fallback",
        "reason": "Neither `agy` nor `gemini` CLI is on PATH yet. Live AI research runs via Antigravity scheduled automation (existing subscription) with verified lesson_bank.json fallback.",
    }


def validate_research_brief(brief: dict[str, Any], root: Path) -> tuple[bool, str, dict[str, Any] | None]:
    """Validate an AI-researched lesson brief JSON (zero credential access, strict schema + anti-repeat check)."""
    if not isinstance(brief, dict):
        return False, "Brief must be a JSON object.", None
    selected = brief.get("selected_lesson")
    if selected is not None and not isinstance(selected, dict):
        return False, "selected_lesson must be a JSON object when provided.", None
    lesson = selected if isinstance(selected, dict) else brief
    missing = sorted(REQUIRED_LESSON_KEYS - set(lesson.keys()))
    if missing:
        return False, f"Missing required lesson fields: {missing}", None
    for key in ("slug_base", "title", "jp_hero", "speak_text", "reading", "romaji", "meaning", "hook", "answer_text", "quiz_question"):
        if not isinstance(lesson.get(key), str) or not str(lesson.get(key)).strip():
            return False, f"Lesson field '{key}' must be a non-empty string.", None
    opts = lesson.get("quiz_options")
    if not isinstance(opts, list) or len(opts) != 3:
        return False, "quiz_options must contain exactly 3 items (A, B, C).", None
    if lesson.get("answer_label") not in ("A", "B", "C"):
        return False, "answer_label must be A, B, or C.", None
    # Check duplicate against episode_history.json
    eh = load_json_safe(root / "episode_history.json", {"episodes": []})
    if not isinstance(eh, dict) or not isinstance(eh.get("episodes", []), list):
        return False, "episode_history.json is malformed (episodes must be a list).", None
    used_jp = {
        ch
        for e in eh.get("episodes", [])
        if isinstance(e, dict)
        for ch in (e.get("japanese_characters") or [])
    }
    if lesson["jp_hero"] in used_jp:
        return False, f"Duplicate Japanese topic already covered: {lesson['jp_hero']}", None
    sources = brief.get("sources") or []
    if not isinstance(sources, list) or len(sources) == 0 or not all(isinstance(u, str) and u.startswith("https://") for u in sources):
        return False, "Research brief must cite at least one verified https:// source URL.", None
    hashtags = lesson.get("hashtags")
    if not isinstance(hashtags, list) or len(hashtags) == 0 or not all(isinstance(t, str) and t.strip() for t in hashtags):
        return False, "hashtags must be a non-empty list of strings.", None
    # Text-length safeguards so AI briefs cannot inject overflowing copy into fixed frames
    if len(str(lesson.get("hook", ""))) > 180:
        return False, f"hook exceeds 180 chars ({len(str(lesson.get('hook', '')))})", None
    if len(str(lesson.get("answer_text", ""))) > 220:
        return False, f"answer_text exceeds 220 chars ({len(str(lesson.get('answer_text', '')))})", None
    for opt in opts:
        if (
            not isinstance(opt, dict)
            or opt.get("label") not in ("A", "B", "C")
            or not isinstance(opt.get("text"), str)
            or not opt["text"].strip()
            or len(opt["text"]) > 48
        ):
            return False, "Each quiz_options item must have label A/B/C and non-empty text <= 48 chars.", None
    # Normalize readable register label on validation without destroying original meaning
    lesson["register_label"] = format_register_label(lesson.get("register"))
    return True, "ok", lesson


def _load_research_brief(root: Path, target_date: str, brief_path: Path | None = None) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    cand = brief_path or (root / "daily_content" / "research_briefs" / f"{target_date}.json")
    if not cand.is_file():
        return None, {"used": False, "reason": f"No AI research brief at {cand.name}; falling back."}
    raw = load_json_safe(cand)
    ok, msg, lesson = validate_research_brief(raw, root)
    if not ok or lesson is None:
        log_event(root, "research_brief_rejected", msg, level="WARNING", details={"path": str(cand)})
        return None, {"used": False, "reason": msg, "path": str(cand)}
    return lesson, {
        "used": True,
        "path": str(cand),
        "research_engine": raw.get("research_engine", "antigravity_web_search"),
        "evaluated_candidates_count": len(raw.get("evaluated_candidates", [])),
        "sources": raw.get("sources", []),
    }


def _extract_json_object(raw: str) -> dict[str, Any]:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = text.strip("`").strip()
        if text.lower().startswith("json"):
            text = text[4:].strip()
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        return json.loads(text[start : end + 1])
    raise ValueError("Could not parse JSON object from agy output.")


def run_agy_headless_research(root: Path, target_date: str, *, timeout_seconds: int = 180) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """Run unattended official `agy -p` web research inside a fresh EMPTY temp dir
    so the AI research process has ZERO filesystem access to .env.instagram or credentials."""
    agy = _find_agy_cli()
    if not agy:
        return None, {"used": False, "reason": "agy CLI not installed."}

    eh = load_json_safe(root / "episode_history.json", {"episodes": []})
    cal = load_json_safe(root / "content_calendar.json", {"category_targets": {}})
    ah = load_json_safe(root / "analytics_history.json", {"records": [], "snapshots": []})

    used_chars = sorted({ch for e in eh.get("episodes", []) for ch in e.get("japanese_characters", [])})
    used_titles = [e.get("title") for e in eh.get("episodes", []) if e.get("title")]
    bal = compute_category_balance(eh, cal).get("categories", {})
    top_gaps = sorted(bal.items(), key=lambda kv: kv[1].get("gap", 0.0), reverse=True)[:3]
    analytics_note = f"followers={ah.get('followers_latest')}, snapshots={len(ah.get('snapshots', []))}"

    prompt = (
        f"You are researching a daily beginner Japanese Instagram Reel for MochiTeaches (target date {target_date}). "
        f"Already covered Japanese characters/phrases (DO NOT repeat any): {json.dumps(used_chars, ensure_ascii=False)}. "
        f"Previous titles: {json.dumps(used_titles[-10:], ensure_ascii=False)}. "
        f"Category target gaps (prefer highest gap): {json.dumps({k: v['gap'] for k, v in top_gaps})}. "
        f"Analytics summary: {analytics_note}. "
        "Use ONLY your web search tool (NEVER run shell commands or read/write local files) to research 5 fresh beginner Japanese learning topics (mix of visual kanji, everyday Japanese, "
        "common mistakes, culture, interesting vocabulary, anime expressions). Pick the strongest topic and verify "
        "exact kanji/kana, hiragana pronunciation, romaji, English meaning, register (casual vs polite), and "
        "historical origin vs mnemonic against jisho.org or en.wiktionary.org. "
        "Return ONLY raw valid JSON (no markdown code fences, no extra prose) with top-level keys: "
        "\"research_engine\" (\"agy_headless_web_search\"), "
        "\"evaluated_candidates\" (array of 5 objects with topic, category, score, reason), "
        "\"sources\" (array of verified https:// URLs from jisho.org or wiktionary.org), "
        "\"selected_lesson\" (object containing ALL of these exact keys: "
        "slug_base, series, category, title, jp_hero, speak_text [pure hiragana for TTS], reading, romaji, meaning, "
        "origin_type, register, hook, s2_label, s2_en, s2_caption, s2_sub, s2_color [teal|red|gold], "
        "s3_label, s3_en, s3_caption, s3_sub, s3_color [teal|red|gold], "
        "s4_label, s4_en, s4_caption, s4_sub, s4_color [teal|red|gold], "
        "quiz_question, quiz_options [3 objects with label A/B/C and short text], answer_label [A|B|C], answer_text, "
        "s6_en, cta_en, cover_headline [max 4 words], hashtags [array of 6-8 tags], pinned_comment, notes)."
    )

    isolated_cwd = Path(tempfile.mkdtemp(prefix="mochi_agy_research_"))
    # Strip any IG_*/META_*/FB_*/R2_*/AWS_* secrets from subprocess environment too!
    clean_env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("IG_", "META_", "FB_", "R2_", "AWS_"))}
    clean_env["PYTHONIOENCODING"] = "utf-8"
    try:
        proc = subprocess.run(
            [agy, "--sandbox", "--disable-slash-commands", "--print-timeout", f"{timeout_seconds}s", "-p", prompt],
            cwd=str(isolated_cwd),
            env=clean_env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds + 20,
            check=False,
        )
        if proc.returncode != 0 or not (proc.stdout or "").strip():
            stderr_txt = proc.stderr or ""
            if "auto-denied" in stderr_txt.lower() and "permissions.allow" in stderr_txt:
                msg = f"Headless agy tool permission auto-denied (bounded single fallback; no retry loop): {stderr_txt[-220:]}"
                log_event(root, "agy_permission_denied", msg, level="WARNING")
                notify(root, "research_permission_denied", "MochiTeaches AI Research Fallback", "Headless agy requested a blocked tool permission; used verified lesson bank.", level="WARNING", toast=False)
                return None, {"used": False, "error_kind": "permission_denied", "reason": msg}
            msg = f"agy exit={proc.returncode}: {stderr_txt[-240:]}"
            notify(root, "research_failed", "MochiTeaches AI Research Failed", f"Falling back to lesson bank. {msg[:160]}", level="WARNING", toast=True)
            return None, {"used": False, "reason": msg}
        parsed = _extract_json_object(proc.stdout)
        ok, err, lesson = validate_research_brief(parsed, root)
        if not ok or lesson is None:
            notify(root, "research_invalid", "MochiTeaches Invalid Research", f"Falling back to lesson bank. {err[:160]}", level="WARNING", toast=True)
            return None, {"used": False, "reason": err}
        # Persist audit trail of the 5 evaluated candidates & verified URLs
        brief_dir = root / "daily_content" / "research_briefs"
        brief_dir.mkdir(parents=True, exist_ok=True)
        brief_file = brief_dir / f"{target_date}.json"
        atomic_write_json(brief_file, parsed)
        log_event(root, "agy_research_succeeded", f"Selected {lesson['jp_hero']} from {len(parsed.get('evaluated_candidates', []))} web-researched candidates.", details={"sources": parsed.get("sources", [])})
        return lesson, {
            "used": True,
            "path": str(brief_file),
            "research_engine": "agy_headless_web_search",
            "evaluated_candidates_count": len(parsed.get("evaluated_candidates", [])),
            "sources": parsed.get("sources", []),
            "credentials_stripped_from_env": True,
            "isolated_cwd": True,
        }
    except Exception as exc:
        msg = f"agy research exception: {exc}"
        log_event(root, "agy_research_exception", msg, level="WARNING")
        return None, {"used": False, "reason": msg}
    finally:
        shutil.rmtree(isolated_cwd, ignore_errors=True)


def _pick_lesson(root: Path, forced_slug: str | None = None, custom_lesson: dict[str, Any] | None = None) -> dict[str, Any]:
    if custom_lesson is not None:
        return custom_lesson
    bank = load_json_safe(LESSON_BANK_PATH, {"lessons": []})["lessons"]
    ep_hist = load_json_safe(root / "episode_history.json", {"episodes": []})
    cal = load_json_safe(root / "content_calendar.json", {"category_targets": {}})
    used_slugs = {str(e.get("slug", "")).lower() for e in ep_hist.get("episodes", [])}
    used_jp = {
        ch
        for e in ep_hist.get("episodes", [])
        for ch in e.get("japanese_characters", [])
    }

    if forced_slug:
        for les in bank:
            if les["slug_base"].lower() == forced_slug.lower():
                return les
        raise ValueError(f"Lesson '{forced_slug}' not found in lesson_bank.json.")

    candidates = [
        les for les in bank
        if not any(les["slug_base"].lower() in us for us in used_slugs)
        and les["jp_hero"] not in used_jp
    ]
    if not candidates:
        candidates = bank

    bal = compute_category_balance(ep_hist, cal)["categories"]
    candidates.sort(key=lambda les: bal.get(les["category"], {}).get("gap", 0.0), reverse=True)
    return candidates[0]


def _build_episode_json(ep_num: int, slug: str, lesson: dict[str, Any]) -> dict[str, Any]:
    ep_id = f"{ep_num:03d}"
    reg_label = format_register_label(lesson.get("register"))
    short_ans = shorten_quiz_answer_caption(lesson["answer_label"], lesson["answer_text"], lesson["quiz_options"], max_chars=42)
    caption = (
        f"{lesson['hook']} 🇯🇵✨\n\n"
        f"{lesson['jp_hero']} ({lesson['romaji']}) — {lesson['meaning']}\n\n"
        f"1️⃣ {lesson['s2_en']}\n"
        f"2️⃣ {lesson['s3_en']}\n"
        f"3️⃣ {lesson['s4_en']}\n\n"
        f"💡 {reg_label}\n\n"
        f"Save this for practice & follow @mochiteaches for daily tiny Japanese stories! 🦊\n\n"
        + " ".join(lesson["hashtags"])
    )
    return {
        "episode_id": ep_id,
        "slug": slug,
        "brand": "MochiTeaches",
        "handle": "@mochiteaches",
        "series": lesson["series"],
        "title": lesson["title"],
        "duration_target": 23.0,
        "environment": "washi_everyday_scenes",
        "character": "mochi",
        "lesson": {
            "characters": [lesson["jp_hero"]],
            "readings": [lesson["reading"]],
            "romaji": [lesson["romaji"]],
            "meanings": [lesson["meaning"]],
            "origin_type": lesson["origin_type"],
        },
        "hook": lesson["hook"],
        "voices": {
            "english": {"engine": "kokoro", "voice": "af_heart", "speed": 0.99, "lang": "en-us"},
            "japanese": {"engine": "edge", "voice": "ja-JP-NanamiNeural", "rate": "-8%"},
        },
        "segments": [
            {"id": "s1_hook", "scene": 1, "lang": "en", "text": lesson["hook"], "caption": lesson["hook"], "highlight_color": "gold", "pause_after": 0.25},
            {"id": "s1_ja", "scene": 1, "lang": "ja", "text": lesson["jp_hero"], "speak_text": lesson["speak_text"], "caption": f"{lesson['jp_hero']} · *{lesson['romaji']}*", "highlight_color": "red", "pause_after": 0.45},
            {"id": "s2_en", "scene": 2, "lang": "en", "text": lesson["s2_en"], "caption": lesson["s2_caption"], "highlight_color": lesson["s2_color"], "pause_after": 0.18},
            {"id": "s2_ja", "scene": 2, "lang": "ja", "text": lesson["jp_hero"], "speak_text": lesson["speak_text"], "caption": f"{lesson['jp_hero']} · *{lesson['romaji']}*", "highlight_color": lesson["s2_color"], "pause_after": 0.42},
            {"id": "s3_en", "scene": 3, "lang": "en", "text": lesson["s3_en"], "caption": lesson["s3_caption"], "highlight_color": lesson["s3_color"], "pause_after": 0.18},
            {"id": "s3_ja", "scene": 3, "lang": "ja", "text": lesson["jp_hero"], "speak_text": lesson["speak_text"], "caption": f"{lesson['jp_hero']} · *{lesson['romaji']}*", "highlight_color": lesson["s3_color"], "pause_after": 0.42},
            {"id": "s4_en", "scene": 4, "lang": "en", "text": lesson["s4_en"], "caption": lesson["s4_caption"], "highlight_color": lesson["s4_color"], "pause_after": 0.45},
            {"id": "s5_quiz", "scene": 5, "lang": "en", "text": f"Quick check! {lesson['quiz_question']}", "caption": lesson["quiz_question"], "highlight_color": "teal", "pause_after": 1.65},
            {"id": "s6_en", "scene": 6, "lang": "en", "text": lesson["s6_en"], "caption": f"YES! *{short_ans}*", "highlight_color": "gold", "pause_after": 0.22},
            {"id": "s6_cta", "scene": 6, "lang": "en", "text": lesson["cta_en"], "caption": "Save for practice · *@mochiteaches*", "highlight_color": "red", "pause_after": 0.50},
        ],
        "quiz": {
            "question": lesson["quiz_question"],
            "options": [{"label": o["label"], "kanji": o["text"], "reading": ""} for o in lesson["quiz_options"]],
            "answer": lesson["answer_text"],
            "answer_label": lesson["answer_label"],
            "pause_seconds": 1.65,
        },
        "cover": {
            "headline": lesson["cover_headline"],
            "sub": f"{lesson['jp_hero']} · {lesson['romaji']}",
            "cover_time_s": 2.4,
            "banner_bottom": 500,
            "output_png": f"cover_{slug}.png",
            "clean_png": f"thumbnail_clean_{slug}.png",
        },
        "instagram": {
            "caption": caption,
            "hashtags": lesson["hashtags"],
            "pinned_comment": lesson["pinned_comment"],
        },
    }


def _cap_html(raw: str, color_cls: str) -> str:
    esc = html.escape(raw)
    import re
    return re.sub(r"\*([^*]+)\*", rf'<span class="kw kw-{color_cls}">\1</span>', esc)


def _render_composition_html(ep_data: dict[str, Any], lesson: dict[str, Any], manifest: dict[str, Any]) -> str:
    total = float(manifest["total_duration"])
    segs = {s["id"]: s for s in manifest["segments"]}
    hero = html.escape(lesson["jp_hero"])
    hero_fs = fit_jp_font_size(lesson["jp_hero"], base_px=152, max_width_px=740, min_px=64)
    hero_wrap = jp_wrap_style(lesson["jp_hero"])
    ep_lbl = f"EP {int(ep_data['episode_id']):02d}"
    q_opts = lesson["quiz_options"]
    ans_lbl = lesson["answer_label"].lower()
    dim_cards = [f"#quiz-card-{o['label'].lower()}" for o in q_opts if o["label"].lower() != ans_lbl]
    short_ans = shorten_quiz_answer_caption(lesson["answer_label"], lesson["answer_text"], q_opts, max_chars=42)
    cta_meaning = shorten_text(lesson["meaning"], max_chars=52)
    cta_meaning_fs = fit_latin_font_size(cta_meaning, base_px=31, max_width_px=720, max_lines=2, min_px=23)
    cap_s1_fs = fit_latin_font_size(lesson["hook"], base_px=42, max_width_px=820, max_lines=3, min_px=28)
    cap_s5_fs = fit_latin_font_size(lesson["quiz_question"], base_px=38, max_width_px=800, max_lines=2, min_px=26)
    cap_s6_fs = fit_latin_font_size(f"YES! {short_ans}", base_px=45, max_width_px=820, max_lines=2, min_px=28)
    cap_cta_fs = fit_latin_font_size(f"{lesson['cta_en']} @mochiteaches", base_px=37, max_width_px=820, max_lines=3, min_px=26)

    def _seg_span(base_id: str) -> dict[str, Any]:
        if base_id in segs:
            return segs[base_id]
        parts = [s for s in manifest["segments"] if s["id"] == base_id or s["id"].startswith(base_id + "_p")]
        if not parts:
            raise KeyError(base_id)
        start = min(float(p["start"]) for p in parts)
        end = max(float(p["end"]) for p in parts)
        return {"id": base_id, "start": start, "end": end, "duration": round(end - start, 3)}

    s1_h = _seg_span("s1_hook")
    s1_j = _seg_span("s1_ja")
    s2_e = _seg_span("s2_en")
    s2_j = _seg_span("s2_ja")
    s3_e = _seg_span("s3_en")
    s3_j = _seg_span("s3_ja")
    s4_e = _seg_span("s4_en")
    s5_q = _seg_span("s5_quiz")
    s6_e = _seg_span("s6_en")
    s6_c = _seg_span("s6_cta")

    def _color_bg(c: str) -> str:
        return {"teal": "var(--teal)", "red": "var(--vermilion)", "gold": "#d18f1c"}.get(c, "var(--teal)")

    def _opt_card(o: dict[str, str]) -> str:
        otxt = str(o.get("text", ""))
        if any("\u3040" <= ch <= "\u9fff" for ch in otxt):
            fs = fit_jp_font_size(otxt, base_px=64, max_width_px=220, min_px=34)
            wrap_css = jp_wrap_style(otxt)
        else:
            fs = fit_latin_font_size(otxt, base_px=38, max_width_px=220, max_lines=3, min_px=24)
            wrap_css = "overflow-wrap: break-word;"
        return f"""<div id="quiz-card-{o['label'].lower()}" class="quiz-card">
          <span class="q-letter">{html.escape(o['label'])}</span>
          <div class="q-text" style="font-size:{fs}px;{wrap_css}">{html.escape(otxt)}</div>
        </div>"""

    return f"""<!doctype html>
<html lang="en" data-resolution="portrait">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1080, height=1920" />
    <script src="./gsap.min.js"></script>
    <script src="./mochi.js"></script>
    <style>
      @font-face {{ font-family: "Fredoka"; src: url("./fonts/fredoka-latin-700-normal.woff2") format("woff2"); font-weight: 700; font-display: block; }}
      @font-face {{ font-family: "Nunito"; src: url("./fonts/nunito-latin-700-normal.woff2") format("woff2"); font-weight: 700; font-display: block; }}
      @font-face {{ font-family: "Nunito"; src: url("./fonts/nunito-latin-800-normal.woff2") format("woff2"); font-weight: 800; font-display: block; }}
      @font-face {{ font-family: "Klee One"; src: url("./fonts/klee-one-japanese-600-normal.woff2") format("woff2"); font-weight: 600; font-display: block; unicode-range: U+3000-9FFF, U+FF00-FFEF; }}
      @font-face {{ font-family: "Klee One"; src: url("./fonts/klee-one-latin-600-normal.woff2") format("woff2"); font-weight: 600; font-display: block; unicode-range: U+0000-00FF, U+2000-206F; }}
      :root {{ --washi:#f5efe0; --paper:#fff9ef; --ink:#2d2926; --vermilion:#c23b2b; --teal:#3f6a65; --orange:#e98940; --gold:#e9b949; --navy:#25374a; }}
      * {{ margin:0; padding:0; box-sizing:border-box; }}
      html,body {{ width:1080px; height:1920px; overflow:hidden; background:var(--washi); font-family:"Nunito",sans-serif; color:var(--ink); }}
      #root {{ position:relative; width:1080px; height:1920px; overflow:hidden; background:var(--washi); }}
      .layer {{ position:absolute; inset:0; pointer-events:none; }}
      #brand-pill {{ position:absolute; top:226px; left:88px; z-index:48; display:inline-flex; align-items:center; gap:10px; padding:9px 20px; border-radius:999px; background:rgba(255,249,239,0.95); border:3px solid rgba(45,41,38,0.24); font-family:"Fredoka",sans-serif; font-size:26px; font-weight:700; color:var(--navy); }}
      #brand-dot {{ width:14px; height:14px; border-radius:50%; background:var(--orange); border:2.5px solid var(--ink); }}
      #ep-pill {{ position:absolute; top:226px; right:168px; z-index:48; padding:9px 18px; border-radius:999px; background:rgba(233,185,73,0.96); border:3px solid var(--ink); font-family:"Fredoka",sans-serif; font-size:24px; font-weight:700; color:var(--ink); }}
      #caption-zone {{ position:absolute; top:302px; left:80px; right:160px; height:196px; display:flex; align-items:center; justify-content:center; z-index:46; overflow:hidden; }}
      .cap {{ position:absolute; width:100%; max-height:196px; text-align:center; font-family:"Nunito",sans-serif; font-size:44px; line-height:1.22; font-weight:800; color:var(--ink); word-break:keep-all; overflow-wrap:break-word; text-shadow:-4px -4px 0 #fff9ef,4px -4px 0 #fff9ef,-4px 4px 0 #fff9ef,4px 4px 0 #fff9ef,0 5px 14px rgba(45,41,38,0.14); opacity:0; }}
      .kw {{ font-family:"Fredoka",sans-serif; font-weight:700; font-size:1.14em; text-shadow:-4px -4px 0 #fff9ef,4px -4px 0 #fff9ef,-4px 4px 0 #fff9ef,4px 4px 0 #fff9ef; }}
      .kw-ans {{ font-family:"Fredoka",sans-serif; font-weight:700; font-size:1.06em; color:#c77f0c; text-shadow:-4px -4px 0 #fff9ef,4px -4px 0 #fff9ef,-4px 4px 0 #fff9ef,4px 4px 0 #fff9ef; }}
      .kw-gold {{ color:#c77f0c; }} .kw-red {{ color:var(--vermilion); }} .kw-teal {{ color:var(--teal); }}
      #stage {{ position:absolute; left:80px; right:160px; top:514px; height:596px; display:flex; flex-direction:column; align-items:center; justify-content:center; z-index:36; }}
      .scene-card {{ position:absolute; width:100%; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:24px; opacity:0; }}
      .jp-hero {{ font-family:"Klee One",serif; font-size:{hero_fs}px; font-weight:600; line-height:1.08; color:var(--vermilion); {hero_wrap} text-shadow:-9px -9px 0 #fff9ef,9px -9px 0 #fff9ef,-9px 9px 0 #fff9ef,9px 9px 0 #fff9ef,0 -11px 0 #fff9ef,0 11px 0 #fff9ef,0 14px 28px rgba(45,41,38,0.18); }}
      .jp-hero.teal {{ color:var(--teal); }} .jp-hero.gold {{ color:#b8730a; }}
      .reading-pill {{ padding:12px 34px; border-radius:999px; background:rgba(255,249,239,0.97); border:4.5px solid var(--ink); box-shadow:0 8px 20px rgba(45,41,38,0.13); font-size:36px; font-weight:800; color:var(--ink); white-space:nowrap; }}
      .tag-pill {{ padding:10px 28px; border-radius:999px; font-family:"Fredoka",sans-serif; font-size:31px; font-weight:700; color:#fff9ef; border:3.5px solid var(--ink); max-width:780px; text-align:center; line-height:1.22; }}
      .sub-card {{ background:rgba(255,249,239,0.96); border:5px solid var(--ink); border-radius:36px; padding:34px 42px; box-shadow:0 12px 26px rgba(45,41,38,0.14); text-align:center; max-width:780px; display:flex; flex-direction:column; align-items:center; gap:18px; }}
      #quiz-wrap {{ position:absolute; left:80px; right:160px; top:560px; z-index:42; display:flex; flex-direction:column; align-items:center; gap:30px; opacity:0; }}
      #quiz-row {{ display:flex; gap:20px; justify-content:center; width:100%; }}
      .quiz-card {{ position:relative; width:260px; height:240px; border-radius:32px; background:rgba(255,249,239,0.98); border:6.5px solid var(--ink); box-shadow:0 12px 26px rgba(45,41,38,0.15); display:flex; flex-direction:column; align-items:center; justify-content:center; padding:18px 14px; }}
      .quiz-card .q-letter {{ position:absolute; top:14px; left:20px; font-family:"Fredoka",sans-serif; font-size:34px; font-weight:700; color:var(--teal); }}
      .quiz-card .q-text {{ font-family:"Fredoka",sans-serif; font-weight:700; line-height:1.15; text-align:center; color:var(--ink); margin-top:18px; }}
      #timer-track {{ width:580px; height:20px; border-radius:999px; background:rgba(45,41,38,0.14); border:3.5px solid var(--ink); overflow:hidden; }}
      #timer-fill {{ width:100%; height:100%; transform-origin:left center; transform:scaleX(1); background:linear-gradient(90deg,#e9b949,#c23b2b,#3f6a65); }}
      #mochi-wrap {{ position:absolute; left:72px; top:1126px; width:348px; height:400px; z-index:38; transform-origin:50% 92%; }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{total:.2f}" data-width="1080" data-height="1920">
      <svg class="layer" viewBox="0 0 1080 1920" width="1080" height="1920">
        <defs>
          <linearGradient id="bgSky" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#f8f2e4" /><stop offset="100%" stop-color="#e8dbc1" />
          </linearGradient>
        </defs>
        <rect width="1080" height="1920" fill="url(#bgSky)" />
        <circle cx="500" cy="790" r="355" fill="#fff9ef" opacity="0.58" />
        <path d="M-40 1320 Q240 1200 540 1285 Q820 1190 1120 1295 L1120 1560 L-40 1560 Z" fill="#d9e0d2" opacity="0.72" />
        <rect x="0" y="1480" width="1080" height="440" fill="#e1d0b1" />
        <rect x="0" y="1474" width="1080" height="18" fill="#8e5e3e" stroke="#2d2926" stroke-width="4" />
        <g id="petals" fill="#f3becb" stroke="#8f5363" stroke-width="1.8" opacity="0.72">
          <path d="M180 620 C196 606 212 614 206 632 C198 644 184 636 180 620 Z" />
          <path d="M840 720 C856 706 872 714 866 732 C858 744 844 736 840 720 Z" />
          <path d="M740 1190 C756 1176 772 1184 766 1202 C758 1214 744 1206 740 1190 Z" />
        </g>
      </svg>

      <div id="mochi-wrap"></div>

      <div id="stage">
        <div id="scene-hook" class="scene-card">
          <div class="jp-hero" id="hook-word">{hero}</div>
          <div class="reading-pill">{html.escape(lesson['romaji'])}</div>
          <div class="tag-pill" style="background:var(--teal);">{html.escape(lesson['series'])}</div>
        </div>
        <div id="scene-1" class="scene-card">
          <div class="tag-pill" style="background:{_color_bg(lesson['s2_color'])};">{html.escape(lesson['s2_label'])}</div>
          <div class="sub-card">
            <div class="jp-hero {lesson['s2_color']}" style="font-size:{max(96, hero_fs-22)}px;">{hero}</div>
            <div style="font-size:38px;font-weight:800;color:var(--navy);">{html.escape(lesson['s2_sub'])}</div>
          </div>
        </div>
        <div id="scene-2" class="scene-card">
          <div class="tag-pill" style="background:{_color_bg(lesson['s3_color'])};">{html.escape(lesson['s3_label'])}</div>
          <div class="sub-card">
            <div class="jp-hero {lesson['s3_color']}" style="font-size:{max(96, hero_fs-22)}px;">{hero}</div>
            <div style="font-size:38px;font-weight:800;color:var(--navy);">{html.escape(lesson['s3_sub'])}</div>
          </div>
        </div>
        <div id="scene-3" class="scene-card">
          <div class="tag-pill" style="background:{_color_bg(lesson['s4_color'])};">{html.escape(lesson['s4_label'])}</div>
          <div class="sub-card">
            <div class="jp-hero {lesson['s4_color']}" style="font-size:{max(96, hero_fs-22)}px;">{hero}</div>
            <div style="font-size:38px;font-weight:800;color:var(--navy);">{html.escape(lesson['s4_sub'])}</div>
          </div>
        </div>
        <div id="scene-cta" class="scene-card">
          <div class="jp-hero" style="font-size:{max(64, hero_fs-14)}px;">{hero}</div>
          <div class="reading-pill">{html.escape(lesson['reading'])} · {html.escape(lesson['romaji'])}</div>
          <div class="tag-pill" style="background:var(--vermilion);font-size:{cta_meaning_fs}px;">{html.escape(cta_meaning)}</div>
        </div>
      </div>

      <div id="quiz-wrap">
        <div id="quiz-row">{''.join(_opt_card(o) for o in q_opts)}</div>
        <div id="timer-track"><div id="timer-fill"></div></div>
      </div>

      <svg class="layer" viewBox="0 0 1080 1920" width="1080" height="1920" style="z-index:44;">
        <g id="bamboo-tl" style="transform-origin:0px 40px;">
          <path d="M-20 40 Q140 85 280 18" fill="none" stroke="#4d6850" stroke-width="6" />
          <path d="M55 56 Q22 108 10 146 Q68 124 80 62 Z" fill="#6f9368" stroke="#2d2926" stroke-width="3.5" />
          <path d="M125 60 Q108 118 116 154 Q162 116 152 58 Z" fill="#769b6c" stroke="#2d2926" stroke-width="3.5" />
        </g>
        <g transform="translate(1080,0) scale(-1,1)">
          <g id="bamboo-tr" style="transform-origin:0px 40px;">
            <path d="M-20 48 Q140 92 270 24" fill="none" stroke="#4d6850" stroke-width="6" />
            <path d="M55 64 Q22 114 10 152 Q68 130 80 70 Z" fill="#6f9368" stroke="#2d2926" stroke-width="3.5" />
            <path d="M128 66 Q112 124 120 158 Q166 122 156 64 Z" fill="#769b6c" stroke="#2d2926" stroke-width="3.5" />
          </g>
        </g>
        <g>
          <path d="M22 1940 Q62 1745 104 1660 Q102 1765 78 1940 Z" fill="#5c7e5a" stroke="#2d2926" stroke-width="3.5" />
          <g transform="translate(102,1695)">
            <ellipse cx="0" cy="-24" rx="18" ry="26" fill="#9a89be" stroke="#2d2926" stroke-width="3.5" />
            <ellipse cx="-24" cy="4" rx="22" ry="15" fill="#7f6da6" stroke="#2d2926" stroke-width="3.5" transform="rotate(-18)" />
            <ellipse cx="24" cy="4" rx="22" ry="15" fill="#7f6da6" stroke="#2d2926" stroke-width="3.5" transform="rotate(18)" />
            <circle cx="0" cy="0" r="8" fill="#f3c456" />
          </g>
          <path d="M1058 1940 Q1018 1755 972 1670 Q978 1775 1002 1940 Z" fill="#5c7e5a" stroke="#2d2926" stroke-width="3.5" />
          <g transform="translate(968,1705)">
            <ellipse cx="0" cy="-24" rx="18" ry="26" fill="#9a89be" stroke="#2d2926" stroke-width="3.5" />
            <ellipse cx="-24" cy="4" rx="22" ry="15" fill="#7f6da6" stroke="#2d2926" stroke-width="3.5" transform="rotate(-18)" />
            <ellipse cx="24" cy="4" rx="22" ry="15" fill="#7f6da6" stroke="#2d2926" stroke-width="3.5" transform="rotate(18)" />
            <circle cx="0" cy="0" r="8" fill="#f3c456" />
          </g>
        </g>
      </svg>

      <div id="brand-pill"><span id="brand-dot"></span>@mochiteaches</div>
      <div id="ep-pill">{ep_lbl}</div>

      <div id="caption-zone">
        <div id="cap-s1" class="cap" style="font-size:{cap_s1_fs}px;">{html.escape(lesson['hook'])}</div>
        <div id="cap-s1j" class="cap">{hero}<br /><span class="kw kw-red">{html.escape(lesson['romaji'])}</span></div>
        <div id="cap-s2" class="cap">{_cap_html(lesson['s2_caption'], lesson['s2_color'])}</div>
        <div id="cap-s3" class="cap">{_cap_html(lesson['s3_caption'], lesson['s3_color'])}</div>
        <div id="cap-s4" class="cap">{_cap_html(lesson['s4_caption'], lesson['s4_color'])}</div>
        <div id="cap-s5" class="cap" style="font-size:{cap_s5_fs}px;">Quick check!<br />{html.escape(lesson['quiz_question'])}</div>
        <div id="cap-s6" class="cap" style="font-size:{cap_s6_fs}px;">YES! <span class="kw-ans">{html.escape(short_ans)}</span></div>
        <div id="cap-cta" class="cap" style="font-size:{cap_cta_fs}px;">{html.escape(lesson['cta_en'])}<br /><span class="kw kw-red" style="font-size:0.95em;">@mochiteaches</span></div>
      </div>
    </div>

    <script>
      document.getElementById("mochi-wrap").innerHTML = MochiRig.createMochiSVG("mochi");
      gsap.set("#mochi-hand-seed", {{ opacity: 0 }});
      gsap.set(["#scene-hook","#scene-1","#scene-2","#scene-3","#scene-cta","#quiz-wrap"], {{ opacity: 0 }});
      const tl = gsap.timeline({{ paused: true }});
      const TOTAL = {total:.2f};
      MochiRig.applyIdleAnimations(tl, "mochi", TOTAL);
      function showCap(id, s, e) {{
        const el = document.getElementById(id);
        tl.fromTo(el, {{ opacity:0, y:14, scale:0.96 }}, {{ opacity:1, y:0, scale:1, duration:0.18, ease:"power3.out" }}, s);
        tl.to(el, {{ opacity:0, y:-10, duration:0.14, ease:"power2.in" }}, Math.max(s+0.25, e-0.16));
        tl.set(el, {{ opacity:0, visibility:"hidden" }}, e);
      }}
      showCap("cap-s1", {max(0.15, s1_h['start']-0.05):.2f}, {s1_j['start']-0.04:.2f});
      showCap("cap-s1j", {s1_j['start']:.2f}, {s2_e['start']-0.04:.2f});
      showCap("cap-s2", {s2_e['start']:.2f}, {s3_e['start']-0.04:.2f});
      showCap("cap-s3", {s3_e['start']:.2f}, {s4_e['start']-0.04:.2f});
      showCap("cap-s4", {s4_e['start']:.2f}, {s5_q['start']-0.04:.2f});
      showCap("cap-s5", {s5_q['start']:.2f}, {s6_e['start']-0.04:.2f});
      showCap("cap-s6", {s6_e['start']:.2f}, {s6_c['start']-0.04:.2f});
      showCap("cap-cta", {s6_c['start']:.2f}, {total-0.15:.2f});

      tl.to("#bamboo-tl", {{ rotation:2.2, duration:3.4, yoyo:true, repeat:5, ease:"sine.inOut" }}, 0);
      tl.to("#bamboo-tr", {{ rotation:2.0, duration:3.6, yoyo:true, repeat:5, ease:"sine.inOut" }}, 0);
      tl.to("#petals", {{ y:78, x:18, duration:11.0, yoyo:true, repeat:1, ease:"sine.inOut" }}, 0);

      MochiRig.setExpression(tl, "mochi", "amazed", 0.08);
      tl.fromTo("#scene-hook", {{ opacity:0, scale:0.86, y:22 }}, {{ opacity:1, scale:1, y:0, duration:0.35, ease:"back.out(1.4)" }}, 0.08);
      tl.to("#hook-word", {{ scale:1.06, duration:0.3, yoyo:true, repeat:1, ease:"sine.inOut" }}, {s1_j['start']:.2f});
      tl.to("#scene-hook", {{ opacity:0, y:-18, duration:0.22, ease:"power2.in" }}, {s2_e['start']-0.26:.2f});
      tl.set("#scene-hook", {{ opacity:0, visibility:"hidden" }}, {s2_e['start']-0.02:.2f});

      MochiRig.setExpression(tl, "mochi", "curious", {s2_e['start']:.2f});
      tl.fromTo("#scene-1", {{ opacity:0, scale:0.84, y:20 }}, {{ opacity:1, scale:1, y:0, duration:0.32, ease:"back.out(1.5)", immediateRender:false }}, {s2_e['start']:.2f});
      tl.to("#scene-1", {{ opacity:0, x:-24, duration:0.22, ease:"power2.in" }}, {s3_e['start']-0.26:.2f});
      tl.set("#scene-1", {{ opacity:0, visibility:"hidden" }}, {s3_e['start']-0.02:.2f});

      MochiRig.setExpression(tl, "mochi", "happy", {s3_e['start']:.2f});
      tl.fromTo("#scene-2", {{ opacity:0, scale:0.84, y:20 }}, {{ opacity:1, scale:1, y:0, duration:0.32, ease:"back.out(1.5)", immediateRender:false }}, {s3_e['start']:.2f});
      tl.to("#scene-2", {{ opacity:0, x:24, duration:0.22, ease:"power2.in" }}, {s4_e['start']-0.26:.2f});
      tl.set("#scene-2", {{ opacity:0, visibility:"hidden" }}, {s4_e['start']-0.02:.2f});

      MochiRig.setExpression(tl, "mochi", "happy", {s4_e['start']:.2f});
      tl.fromTo("#scene-3", {{ opacity:0, scale:0.84, y:20 }}, {{ opacity:1, scale:1, y:0, duration:0.32, ease:"back.out(1.5)", immediateRender:false }}, {s4_e['start']:.2f});
      tl.to("#scene-3", {{ opacity:0, y:-18, duration:0.22, ease:"power2.in" }}, {s5_q['start']-0.26:.2f});
      tl.set("#scene-3", {{ opacity:0, visibility:"hidden" }}, {s5_q['start']-0.02:.2f});

      MochiRig.setExpression(tl, "mochi", "thinking", {s5_q['start']:.2f});
      tl.fromTo("#quiz-wrap", {{ opacity:0, y:24 }}, {{ opacity:1, y:0, duration:0.32, ease:"back.out(1.4)", immediateRender:false }}, {s5_q['start']:.2f});
      tl.fromTo("#timer-fill", {{ scaleX:1 }}, {{ scaleX:0, duration:1.65, ease:"none", immediateRender:false }}, {s5_q['end']:.2f});

      MochiRig.setExpression(tl, "mochi", "celebrate", {s6_e['start']:.2f});
      tl.to("#mochi-wrap", {{ y:-46, duration:0.26, ease:"power2.out" }}, {s6_e['start']:.2f});
      tl.to("#mochi-wrap", {{ y:0, duration:0.28, ease:"bounce.out" }}, {s6_e['start']+0.26:.2f});
      tl.to({json.dumps(dim_cards)}, {{ opacity:0.28, scale:0.92, duration:0.26, ease:"power2.out" }}, {s6_e['start']:.2f});
      tl.to("#quiz-card-{ans_lbl}", {{ scale:1.09, y:-12, borderColor:"#e9b949", backgroundColor:"#fff4d6", duration:0.34, ease:"back.out(1.6)" }}, {s6_e['start']:.2f});
      tl.to("#timer-track", {{ opacity:0.2, duration:0.25 }}, {s6_e['start']:.2f});

      tl.to("#quiz-wrap", {{ opacity:0, y:-18, duration:0.26, ease:"power2.in" }}, {s6_c['start']-0.26:.2f});
      tl.set("#quiz-wrap", {{ opacity:0, visibility:"hidden" }}, {s6_c['start']:.2f});
      tl.fromTo("#scene-cta", {{ opacity:0, scale:0.88, y:18 }}, {{ opacity:1, scale:1, y:0, duration:0.34, ease:"back.out(1.4)", immediateRender:false }}, {s6_c['start']:.2f});
      MochiRig.setExpression(tl, "mochi", "happy", {s6_c['start']+0.1:.2f});

      window.__timelines = window.__timelines || {{}};
      window.__timelines["main"] = tl;
      tl.seek(0);
    </script>
  </body>
</html>
"""


def _ensure_ffmpeg_path() -> dict[str, str]:
    env = dict(os.environ)
    ff = str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "ffmpeg" / "bin")
    if Path(ff).is_dir() and ff not in env.get("PATH", ""):
        env["PATH"] = f"{ff};{env.get('PATH', '')}"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def _run_py(script: str, args: list[str], env: dict[str, str], timeout: int = 360) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        [sys.executable, str(STUDIO_ROOT / "scripts" / script), *args],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )
    if proc.returncode != 0:
        err_txt = (proc.stderr or "").strip()
        out_txt = (proc.stdout or "").strip()
        tail = (err_txt or out_txt)[-600:] or "(no subprocess output captured)"
        raise RuntimeError(f"{script} failed ({proc.returncode}): {tail}")
    return proc


def _build_supplemental_preview(pack_dir: Path, title: str, cover_png: Path) -> Path:
    W, H = 960, 720
    canvas = Image.new("RGB", (W, H), (245, 239, 224))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([0, 0, W, 92], fill=(37, 55, 74))
    draw.text((28, 24), f"MOCHITEACHES SUPPLEMENTAL REEL · {title}", fill=(255, 249, 239))
    draw.text((28, 56), "Approval: PENDING_APPROVAL  |  Publishing: NOT_PUBLISHED  |  Auto-publish: OFF", fill=(233, 185, 73))
    if cover_png.exists():
        with Image.open(cover_png) as im:
            im = im.convert("RGB")
            im.thumbnail((320, 568))
            canvas.paste(im, (320, 122))
    out = pack_dir / "daily_preview.jpg"
    canvas.save(out, "JPEG", quality=90)
    return out


def generate_episode_reel(root: Path, lesson_slug: str | None = None, custom_lesson: dict[str, Any] | None = None) -> dict[str, Any]:
    eh_path = root / "episode_history.json"
    eh = load_json_safe(eh_path, {"episodes": [], "next_episode_number": 1})
    ep_num = int(eh.get("next_episode_number", 1))
    lesson = _pick_lesson(root, forced_slug=lesson_slug, custom_lesson=custom_lesson)
    slug = f"ep{ep_num:03d}_{lesson['slug_base']}"
    ep_label = f"EP{ep_num:03d}"

    ep_dir = root / "mochi_studio_v2" / "episodes" / slug
    if (ep_dir / "output").exists():
        raise FileExistsError(f"Episode directory already has output: {ep_dir}")
    comp_dir = ep_dir / "composition"
    comp_dir.mkdir(parents=True, exist_ok=True)
    # Copy reusable assets (mochi.js, gsap.min.js, hyperframes.json, fonts/) from self-contained repo paths
    shutil.copy2(STUDIO_ROOT / "components" / "mascot" / "mochi.js", comp_dir / "mochi.js")
    for name in ("gsap.min.js", "hyperframes.json"):
        shutil.copy2(REF_COMPOSITION_DIR / name, comp_dir / name)
    if not (comp_dir / "fonts").exists():
        shutil.copytree(STUDIO_ROOT / "assets" / "fonts", comp_dir / "fonts")

    ep_data = _build_episode_json(ep_num, slug, lesson)
    atomic_write_json(ep_dir / "episode.json", ep_data, stamp_updated=False)

    notes_path = root / "mochi_studio_v2" / "documentation" / f"EDUCATIONAL_NOTES_{ep_label}.md"
    notes_path.parent.mkdir(parents=True, exist_ok=True)
    notes_path.write_text(
        f"# Educational Verification Notes — {ep_label}: {lesson['title']}\n\n"
        f"- **Expression:** `{lesson['jp_hero']}` (`{lesson['reading']}` / `{lesson['romaji']}`)\n"
        f"- **Meaning:** {lesson['meaning']}\n"
        f"- **Category:** `{lesson['category']}` (`{lesson['series']}`)\n"
        f"- **Register:** {format_register_label(lesson['register'])}\n"
        f"- **Source Verification:** {lesson['notes']}\n",
        encoding="utf-8",
    )

    env = _ensure_ffmpeg_path()
    _run_py("generate_audio.py", [str(ep_dir)], env, timeout=240)
    _run_py("generate_captions.py", [str(ep_dir)], env, timeout=60)
    audio_mf = load_json_safe(ep_dir / "audio" / "segments_manifest.json")
    if not isinstance(audio_mf, dict) or not isinstance(audio_mf.get("segments"), list):
        raise RuntimeError(f"Missing or malformed segments_manifest.json in {ep_dir / 'audio'}")
    comp_html = _render_composition_html(ep_data, lesson, audio_mf)
    (comp_dir / "index.html").write_text(comp_html, encoding="utf-8")
    # Visual overflow check across visible captions/cards before expensive render
    overflow_issues = validate_html_overflow(
        comp_html, 1080, 1920,
        selectors=[".cap", ".jp-hero", ".tag-pill", ".quiz-card"],
        pre_measure_js='document.querySelectorAll(".cap,.scene-card,#quiz-wrap").forEach((n)=>{n.style.opacity="1";n.style.visibility="visible";});',
    )
    atomic_write_json(ep_dir / "preview" / "visual_overflow_report.json", {"issues": overflow_issues, "passed": len(overflow_issues) == 0}, stamp_updated=False)
    if overflow_issues:
        log_event(root, "visual_overflow_detected", f"{ep_label} composition reported {len(overflow_issues)} overflow item(s).", level="WARNING", details={"issues": overflow_issues[:8]})
    _run_py("validate_episode.py", [str(ep_dir)], env, timeout=60)
    _run_py("render_episode.py", [str(ep_dir), "--quality", "looks", "--fps", "30"], env, timeout=360)
    _run_py("generate_episode.py", [str(ep_dir)], env, timeout=90)
    # Mandatory Final-MP4 Audio QC gate (fails loudly if JP leaks to EN TTS or artifacts appear!)
    _run_py("audio_qc.py", [str(ep_dir)], env, timeout=120)

    qc = load_json_safe(ep_dir / "preview" / "qc_report.json")
    if not isinstance(qc, dict) or not qc:
        raise RuntimeError(f"Missing or malformed qc_report.json in {ep_dir / 'preview'}")
    audio_qc = load_json_safe(ep_dir / "preview" / "audio_qc_report.json")
    if not isinstance(audio_qc, dict) or not audio_qc:
        raise RuntimeError(f"Missing or malformed audio_qc_report.json in {ep_dir / 'preview'}")
    if not audio_qc.get("passed"):
        raise RuntimeError(
            f"Final-MP4 audio QC failed for {ep_label}: checks={audio_qc.get('checks')}, "
            f"artifacts={len(audio_qc.get('artifact_hits') or [])}, routing={len(audio_qc.get('routing_errors') or [])}"
        )
    out_mp4 = ep_dir / "output" / f"{slug}_final.mp4"
    out_cov = ep_dir / "output" / f"cover_{slug}.png"
    out_cap = ep_dir / "output" / f"{slug}_instagram.txt"
    out_pin = ep_dir / "output" / f"{slug}_pinned_comment.txt"

    return {
        "episode_number": ep_label,
        "episode_id": f"{ep_num:03d}",
        "slug": slug,
        "lesson": lesson,
        "ep_dir": ep_dir,
        "notes_path": notes_path,
        "output_mp4": out_mp4,
        "cover_png": out_cov,
        "caption_txt": out_cap,
        "pinned_txt": out_pin,
        "qc": qc,
        "audio_qc": audio_qc,
        "ep_data": ep_data,
    }


def _record_episode_history(root: Path, gen: dict[str, Any], pack_slot_dir: str, scheduled_date: str) -> None:
    eh_path = root / "episode_history.json"
    eh = load_json_safe(eh_path, {"episodes": [], "next_episode_number": 1})
    ep_num = gen["episode_number"]
    if any(e.get("episode_number") == ep_num for e in eh["episodes"]):
        return
    les = gen["lesson"]
    eh["episodes"].append({
        "episode_number": ep_num,
        "episode_id": gen["episode_id"],
        "slug": gen["slug"],
        "series": les["series"],
        "category": les["category"],
        "title": les["title"],
        "topic": les["notes"],
        "japanese_characters": [les["jp_hero"]],
        "vocabulary": [{"character": les["jp_hero"], "reading": les["reading"], "romaji": les["romaji"], "meaning": les["meaning"]}],
        "hook": les["hook"],
        "duration_s": gen["qc"].get("duration_s"),
        "voice_english": "kokoro:af_heart (speed 0.99)",
        "voice_japanese": "edge:ja-JP-NanamiNeural (rate -8%)",
        "output_location": str(gen["output_mp4"]),
        "cover_location": str(gen["cover_png"]),
        "instagram_caption_location": str(gen["caption_txt"]),
        "pinned_comment_location": str(gen["pinned_txt"]),
        "qc_report_location": str(gen["ep_dir"] / "preview" / "qc_report.json"),
        "educational_notes_location": str(gen["notes_path"]),
        "daily_pack_location": pack_slot_dir,
        "episode_dir": str(gen["ep_dir"]),
        "generated_date": today_ist_iso(),
        "scheduled_date": scheduled_date,
        "status": "ready_to_upload",
        "published_confirmed": False,
    })
    eh["next_episode_number"] = max(int(eh.get("next_episode_number", 1)), int(gen["episode_id"]) + 1)
    atomic_write_json(eh_path, eh)


def generate_supplemental_ep006(root: Path, *, scheduled_date: str = "2026-12-23") -> dict[str, Any]:
    """Generate separate supplemental EP006 Reel for 2026-12-23 19:30 IST WITHOUT touching approved 2026-12-23."""
    pack_name = f"{scheduled_date}_supplemental_ep006"
    pack_dir = root / "daily_content" / pack_name
    if (pack_dir / "manifest.json").exists():
        return {"skipped": True, "reason": f"Supplemental pack already exists: {pack_dir}"}

    with process_lock(root, "content_generation"):
        gen = generate_episode_reel(root, lesson_slug="daijoubu")
        slot_dir = pack_dir / "03_Reel_1930"
        slot_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(gen["output_mp4"], slot_dir / "upload_ready.mp4")
        shutil.copy2(gen["cover_png"], slot_dir / "cover.png")
        shutil.copy2(gen["caption_txt"], slot_dir / "caption.txt")
        shutil.copy2(gen["pinned_txt"], slot_dir / "pinned_comment.txt")
        shutil.copy2(gen["notes_path"], pack_dir / "educational_notes.md")
        aqc_src = gen["ep_dir"] / "preview" / "audio_qc_report.json"
        if aqc_src.is_file():
            shutil.copy2(aqc_src, pack_dir / "audio_qc_report.json")
        preview_jpg = _build_supplemental_preview(pack_dir, f"{scheduled_date} 19:30 IST ({gen['episode_number']})", slot_dir / "cover.png")

        cap_txt = (slot_dir / "caption.txt").read_text(encoding="utf-8").strip()
        pin_txt = (slot_dir / "pinned_comment.txt").read_text(encoding="utf-8").strip()
        mf = {
            "schema_version": "1.0",
            "brand": "MochiTeaches",
            "handle": "@mochiteaches",
            "date": pack_name,
            "scheduled_date": scheduled_date,
            "supplemental": True,
            "timezone": "Asia/Kolkata",
            "created_at": now_ist().isoformat(timespec="seconds"),
            "approved_at": None,
            "approval_status": "pending_approval",
            "publishing_status": "not_published",
            "auto_publish": False,
            "preview_image": "daily_preview.jpg",
            "note": "Supplemental EP006 Reel for 2026-12-23 19:30 IST. Kept separate so approved 2026-12-23 manifest and EP005 state are never modified.",
            "slots": [
                {
                    "slot_id": "03_Reel_1930",
                    "slot_key": f"{pack_name}|03_Reel_1930|{gen['episode_number']}|reel",
                    "scheduled_time_ist": "19:30",
                    "scheduled_at_iso": f"{scheduled_date}T19:30:00+05:30",
                    "timezone": "Asia/Kolkata",
                    "content_type": "reel",
                    "episode_id": gen["episode_number"],
                    "media_paths": ["03_Reel_1930/cover.png", "03_Reel_1930/upload_ready.mp4"],
                    "caption": cap_txt,
                    "pinned_comment": pin_txt,
                    "requires_manual_sticker": False,
                    "approval_status": "pending_approval",
                    "publishing_status": "not_published",
                    "published_confirmed": False,
                }
            ],
        }
        atomic_write_json(pack_dir / "manifest.json", mf)
        atomic_write_json(pack_dir / "qc_report.json", {"supplemental_pack": pack_name, "reel_qc": gen["qc"], "approval_status": "pending_approval"})
        _record_episode_history(root, gen, str(slot_dir), scheduled_date)

        # Register in content_calendar.json as supplemental_packs (never touching approved 2026-12-23!)
        cal_path = root / "content_calendar.json"
        if cal_path.exists():
            cal = load_json_safe(cal_path)
            cal.setdefault("supplemental_packs", [])
            if not any(x.get("date") == pack_name for x in cal["supplemental_packs"]):
                cal["supplemental_packs"].append({
                    "date": pack_name,
                    "scheduled_date": scheduled_date,
                    "path": str(pack_dir),
                    "episode_id": gen["episode_number"],
                    "approval_status": "pending_approval",
                    "publishing_status": "not_published",
                    "has_reel": True,
                })
            atomic_write_json(cal_path, cal)

    notify(
        root,
        "approval_required",
        f"Supplemental {gen['episode_number']} Ready",
        f"Review {pack_name} in the approval dashboard before 2026-12-23 19:30 IST.",
        details={"pack_dir": str(pack_dir)},
    )
    return {"ok": True, "pack_dir": str(pack_dir), "episode": gen["episode_number"], "preview": str(preview_jpg), "qc_passed": gen["qc"].get("all_passed")}


def _build_story_distractors(correct_short: str, ep_num: str) -> list[str]:
    pool_by_ep = {
        "EP001": ["River", "Cloud"],
        "EP002": ["To run", "To eat"],
        "EP003": ["Snowfall", "Lantern"],
        "EP004": ["Rainy", "Quiet"],
        "EP005": ["Good night", "Thank you?"],
    }
    defaults = ["Good night", "Water", "Mountain", "To run"]
    cands = [x for x in (pool_by_ep.get(ep_num, []) + defaults) if x.lower() != correct_short.lower()]
    return cands[:2]


def pick_carousel_review_target(
    root: Path,
    target_date: str,
    pool: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Select the next Carousel revision target while avoiding consecutive-day repetition.

    Considers ALL existing generated, pending, approved, AND published Carousels
    (`carousel_history.json` + `daily_content/*/manifest.json`), NOT just `published_eps[-1]`.
    Prefers the least-recently reviewed episode and never repeats the previous day's
    Carousel episode when another candidate is available.
    """
    if not pool:
        return None
    if len(pool) == 1:
        return pool[0]

    prev_date = (datetime.strptime(target_date, "%Y-%m-%d").date() - timedelta(days=1)).isoformat()
    recent_counts: dict[str, int] = {}
    last_used_date: dict[str, str] = {}
    prev_day_ep: str | None = None

    def _record(ep_num: str, dt_str: str) -> None:
        nonlocal prev_day_ep
        en = (ep_num or "").strip().upper()
        if not en or "-" in en:
            return
        recent_counts[en] = recent_counts.get(en, 0) + 1
        if dt_str and dt_str >= last_used_date.get(en, ""):
            last_used_date[en] = dt_str
        if dt_str == prev_date:
            prev_day_ep = en

    ch = load_json_safe(root / "carousel_history.json", {"carousels": []})
    for c in (ch.get("carousels") or []):
        if isinstance(c, dict):
            dt_s = str(c.get("scheduled_date") or c.get("published_date") or "")[:10]
            _record(str(c.get("source_episode") or ""), dt_s)

    daily = root / "daily_content"
    if daily.is_dir():
        for mp in sorted(daily.glob("*/manifest.json")):
            mf = load_json_safe(mp, {})
            for s in (mf.get("slots") or []):
                if s.get("slot_id") == "02_Carousel_1300" and not s.get("retired"):
                    dt_s = str(s.get("scheduled_at_iso") or mf.get("scheduled_date") or mp.parent.name)[:10]
                    _record(str(s.get("episode_id") or ""), dt_s)

    candidates = [e for e in pool if str(e.get("episode_number") or "").upper() != prev_day_ep] or list(pool)
    candidates.sort(
        key=lambda e: (
            recent_counts.get(str(e.get("episode_number") or "").upper(), 0),
            last_used_date.get(str(e.get("episode_number") or "").upper(), ""),
            str(e.get("episode_number") or ""),
        )
    )
    return candidates[0]


def pick_story_review_target(
    root: Path,
    target_date: str,
    eh: dict[str, Any],
    *,
    exclude_same_as_prev_day: bool = True,
) -> tuple[dict[str, Any], dict[str, Any], str]:
    """Select a confirmed published episode/vocab for a daily revision Story while preventing
    unintentional consecutive-day repetition of the same episode or question."""
    valid_eps = [e for e in (eh.get("episodes") if isinstance(eh, dict) else []) or [] if isinstance(e, dict)]
    published_eps = [e for e in valid_eps if e.get("published_confirmed") and e.get("episode_number") != "DEMO"]
    if not published_eps:
        published_eps = [e for e in valid_eps if e.get("episode_number") != "DEMO"]
    if not published_eps:
        fallback_ep = {"episode_number": "BEGINNER", "vocabulary": [{"character": "すみません", "reading": "すみません", "romaji": "sumimasen", "meaning": "excuse me / sorry / thank you"}]}
        return fallback_ep, fallback_ep["vocabulary"][0], "Remember すみません?"

    sh = load_json_safe(root / "story_history.json", {"stories": []})
    recent_eps_by_date: dict[str, set[str]] = {}
    recent_qs: set[str] = set()
    for st in sh.get("stories", []):
        sd = str(st.get("scheduled_date") or "")
        ep_ref = str(st.get("source_episode") or "").upper()
        q_ref = str(st.get("question") or "").strip().lower()
        if sd and ep_ref:
            recent_eps_by_date.setdefault(sd, set()).add(ep_ref)
        if q_ref:
            recent_qs.add(q_ref)

    prev_date_eps: set[str] = set()
    if exclude_same_as_prev_day:
        try:
            td = datetime.fromisoformat(target_date).date()
            for delta in (1, 2):
                d_str = (td - timedelta(days=delta)).isoformat()
                if delta == 1:
                    prev_date_eps |= recent_eps_by_date.get(d_str, set())
                # Also inspect daily_content/YYYY-MM-DD* manifests on previous day
                dc = root / "daily_content"
                if dc.is_dir():
                    for p in dc.iterdir():
                        if p.is_dir() and p.name.startswith(d_str) and (p / "manifest.json").is_file():
                            mf = load_json_safe(p / "manifest.json")
                            for sl in mf.get("slots", []):
                                if sl.get("content_type") == "story" and sl.get("episode_id"):
                                    if delta == 1:
                                        prev_date_eps.add(str(sl["episode_id"]).upper())
        except Exception:
            pass

    # Prefer episodes NOT used on the previous day, and least-recently quizzed in story_history
    last_used_date: dict[str, str] = {}
    for st in sh.get("stories", []):
        ep_ref = str(st.get("source_episode") or "").upper()
        sd = str(st.get("scheduled_date") or st.get("generated_date") or "")
        if ep_ref and sd > last_used_date.get(ep_ref, ""):
            last_used_date[ep_ref] = sd

    # Rank: (used_yesterday?, last_used_date ascending, prefers later/final compound vocab)
    ranked = sorted(
        published_eps,
        key=lambda e: (
            str(e.get("episode_number", "")).upper() in prev_date_eps,
            last_used_date.get(str(e.get("episode_number", "")).upper(), ""),
            str(e.get("episode_number", "")),
        ),
    )
    chosen_ep = ranked[0]
    ep_num = str(chosen_ep.get("episode_number", "BEGINNER")).upper()
    vocab_list = chosen_ep.get("vocabulary") or [{"character": "すみません", "reading": "すみません", "romaji": "sumimasen", "meaning": "excuse me / sorry / thank you"}]
    # Pick the signature lesson word (last item for kanji progressions like 木→林→森, 日→月→明, 花→火→花火)
    chosen_vocab = vocab_list[-1]
    clean_meaning = shorten_text(str(chosen_vocab.get("meaning", "")).split("(")[0].strip(), max_chars=28)
    base_q = f"What does {chosen_vocab['character']} mean?"
    if base_q.lower() in recent_qs:
        base_q = f"Quick recall: {chosen_vocab['character']} means…?"
    if base_q.lower() in recent_qs:
        base_q = f"Still remember {chosen_vocab['character']} ({chosen_vocab.get('romaji', '')})?"
    # Ensure chosen_vocab dict has clean meaning preserved while callers can shorten for options
    out_vocab = dict(chosen_vocab)
    out_vocab["short_meaning"] = clean_meaning
    return chosen_ep, out_vocab, base_q


def generate_daily_pack(
    root: Path,
    target_date: str | None = None,
    *,
    dry_plan_only: bool = False,
    brief_path: Path | None = None,
    custom_brief: dict[str, Any] | None = None,
    _lock_held: bool = False,
) -> dict[str, Any]:
    from content_buffer import is_generation_paused, _save_job_state
    if is_generation_paused(root):
        return {"skipped": True, "reason": "Content generation is paused (approved publishing remains active)."}
    if is_automation_paused(root):
        log_event(root, "generation_while_publishing_paused", "Publishing is paused; generation check continuing independently.")
    run_health_check(root)
    run_daily_backup(root)

    t_date = target_date or today_ist_iso()
    pack_dir = root / "daily_content" / t_date
    if (pack_dir / "manifest.json").exists():
        mf = load_json_safe(pack_dir / "manifest.json")
        return {
            "skipped": True,
            "date": t_date,
            "reason": f"Pack already exists for {t_date} (approval={mf.get('approval_status')}, publish={mf.get('publishing_status')}). Duplicate prevented.",
        }

    # Persist job status for cross-device / refresh visibility when invoked directly
    if not dry_plan_only and not _lock_held:
        _save_job_state(root, {
            "mode": "scheduled_or_cli",
            "status": "running",
            "stage": "reconciling_instagram",
            "started_at_ist": now_ist().isoformat(timespec="seconds"),
            "requested_dates": [t_date],
            "remaining_dates": [t_date],
            "completed_dates": [],
            "errors": [],
        })

    # Daily read-only Instagram reconciliation BEFORE content generation (non-fatal)
    if not dry_plan_only and root.resolve() == DEFAULT_ROOT.resolve():
        try:
            from ig_reconcile import reconcile_instagram
            rec = reconcile_instagram(root, save_report=True)
            log_event(
                root,
                "pre_generation_ig_reconcile",
                f"Read-only IG sync ok={rec.get('ok')} fetched={(rec.get('counts') or {}).get('total_ig_media_fetched', 0)}",
                details={"counts": rec.get("counts"), "conflicts": len(rec.get("revision_conflicts") or [])},
            )
        except Exception as exc:
            log_event(root, "pre_generation_ig_reconcile_failed", f"Non-fatal IG sync error: {exc}", level="WARNING")

    g_status = check_gemini_cli_status()
    brief_lesson: dict[str, Any] | None = None
    brief_meta: dict[str, Any] = {"used": False, "reason": "No brief supplied."}
    if custom_brief is not None:
        ok, err, parsed_les = validate_research_brief(custom_brief, root)
        if ok and parsed_les is not None:
            brief_lesson = parsed_les
            brief_meta = {
                "used": True,
                "source": "buffer_queue_brief",
                "sources": custom_brief.get("sources", []),
            }
        else:
            log_event(root, "custom_brief_rejected", err, level="WARNING")
            brief_meta = {"used": False, "reason": f"Rejected queued brief: {err}"}
    if brief_lesson is None:
        brief_lesson, brief_meta = _load_research_brief(root, t_date, brief_path=brief_path)
    if brief_lesson is None and not dry_plan_only and g_status.get("engine") == "antigravity_agy_cli":
        if not _lock_held:
            _save_job_state(root, {
                "mode": "scheduled_or_cli", "status": "running", "stage": "ai_research",
                "started_at_ist": now_ist().isoformat(timespec="seconds"),
                "requested_dates": [t_date], "remaining_dates": [t_date], "completed_dates": [], "errors": [],
            })
        brief_lesson, brief_meta = run_agy_headless_research(root, t_date)
    source_mode = "ai_web_research_brief" if brief_lesson else "verified_lesson_bank_fallback"
    log_event(root, "generator_engine_check", g_status.get("reason") or "AI check complete", details={"cli": g_status, "brief": brief_meta, "source_mode": source_mode})

    if dry_plan_only:
        les = _pick_lesson(root, custom_lesson=brief_lesson)
        return {
            "dry_plan": True,
            "date": t_date,
            "source_mode": source_mode,
            "gemini_cli": g_status,
            "research_brief": brief_meta,
            "selected_lesson": les["slug_base"],
            "jp_hero": les["jp_hero"],
            "credentials_accessed": False,
        }

    from contextlib import nullcontext
    with (nullcontext() if _lock_held else process_lock(root, "content_generation")):
        gen = generate_episode_reel(root, custom_lesson=brief_lesson)
        from content_policy import is_policy_effective
        if is_policy_effective(root, t_date):
            reel_dir = pack_dir / "03_Reel_1930"
            reel_dir.mkdir(parents=True, exist_ok=True)
            out_dir = gen["ep_dir"] / "output"
            src_mp4 = out_dir / "upload_ready.mp4"
            if not src_mp4.is_file():
                hits = sorted(out_dir.glob("*_final.mp4"))
                src_mp4 = hits[0] if hits else src_mp4
            shutil.copy2(src_mp4, reel_dir / "upload_ready.mp4")
            src_cov = out_dir / "cover.png"
            if not src_cov.is_file():
                hits_c = sorted(out_dir.glob("*cover*.png"))
                src_cov = hits_c[0] if hits_c else src_cov
            if src_cov.is_file():
                shutil.copy2(src_cov, reel_dir / "cover.png")
            ep_json = load_json_safe(gen["ep_dir"] / "episode.json", {})
            ig_meta = ep_json.get("instagram") or {}
            cap_txt = str(ig_meta.get("caption") or "").strip()
            pin_txt = str(ig_meta.get("pinned_comment") or "").strip()
            if cap_txt:
                (reel_dir / "caption.txt").write_text(cap_txt + "\n", encoding="utf-8")
            if pin_txt:
                (reel_dir / "pinned_comment.txt").write_text(pin_txt + "\n", encoding="utf-8")
            aqc_src = gen["ep_dir"] / "preview" / "audio_qc_report.json"
            if aqc_src.is_file():
                shutil.copy2(aqc_src, pack_dir / "audio_qc_report.json")
            if gen.get("notes_path") and Path(gen["notes_path"]).is_file():
                shutil.copy2(gen["notes_path"], pack_dir / "educational_notes.md")
            qc_src = gen["ep_dir"] / "preview" / "qc_report.json"
            if qc_src.is_file():
                shutil.copy2(qc_src, pack_dir / "qc_report.json")
            ep_id = gen["episode_number"]
            media_paths = ["03_Reel_1930/upload_ready.mp4"]
            if (reel_dir / "cover.png").is_file():
                media_paths.append("03_Reel_1930/cover.png")
            mf = {
                "schema_version": "1.0",
                "date": t_date,
                "scheduled_date": t_date,
                "timezone": "Asia/Kolkata",
                "policy_reel_only": True,
                "approval_status": "pending_approval",
                "publishing_status": "not_published",
                "slots": [{
                    "slot_id": "03_Reel_1930",
                    "slot_key": f"{t_date}|03_Reel_1930|{ep_id}|reel",
                    "content_type": "reel",
                    "episode_id": ep_id,
                    "display_title": gen["lesson"]["title"],
                    "scheduled_time_ist": "19:30",
                    "scheduled_at_iso": f"{t_date}T19:30:00+05:30",
                    "approval_status": "pending_approval",
                    "publishing_status": "not_published",
                    "published_confirmed": False,
                    "requires_manual_sticker": False,
                    "media_paths": media_paths,
                    "caption": cap_txt,
                    "pinned_comment": pin_txt,
                }],
            }
            atomic_write_json(pack_dir / "manifest.json", mf, stamp_updated=False)
            _record_episode_history(root, gen, str(reel_dir), t_date)
            cal_p = root / "content_calendar.json"
            cal_d = load_json_safe(cal_p, {"daily_packs": [], "supplemental_packs": []})
            if not any(x.get("date") == t_date for x in (cal_d.get("daily_packs") or [])):
                cal_d.setdefault("daily_packs", []).append({
                    "date": t_date, "scheduled_date": t_date, "approval_status": "pending_approval",
                    "publishing_status": "not_published", "policy_reel_only": True,
                    "published_slots": [], "slot_statuses": {"03_Reel_1930": "not_published"},
                })
                atomic_write_json(cal_p, cal_d, stamp_updated=False)
            st = load_automation_state(root)
            st["last_generation_date"] = t_date
            atomic_write_json(state_path(root), st)
            if not _lock_held:
                _save_job_state(root, {
                    "mode": "policy_reel_only", "status": "completed", "stage": "done",
                    "requested_dates": [t_date], "remaining_dates": [], "completed_dates": [t_date],
                    "source_mode": source_mode, "episode": ep_id, "errors": [],
                    "finished_at_ist": now_ist().isoformat(timespec="seconds"),
                })
            notify(root, "generation_completed", f"MochiTeaches {t_date} Reel Ready", f"{ep_id} ({gen['lesson']['title']}) generated pending approval.", details={"date": t_date, "episode": ep_id})
            return {
                "ok": True, "date": t_date, "episode": ep_id, "policy_reel_only": True,
                "source_mode": source_mode,
                "used_fallback": "fallback" in str(source_mode).lower() or "lesson_bank" in str(source_mode).lower(),
                "gemini_cli": g_status, "qc_passed": gen["qc"].get("all_passed"),
                "title": gen["lesson"]["title"],
            }

        cal = load_json_safe(root / "content_calendar.json", {"story_format_rotation": ["two_option_poll"], "next_story_format_index": 0})
        if not isinstance(cal, dict):
            raise RuntimeError("content_calendar.json is malformed (expected JSON object).")
        eh = load_json_safe(root / "episode_history.json", {"episodes": []})
        if not isinstance(eh, dict) or not isinstance(eh.get("episodes", []), list):
            raise RuntimeError("episode_history.json is malformed (expected JSON object with episodes list).")
        valid_eps = [e for e in eh.get("episodes", []) if isinstance(e, dict) and e.get("episode_number") != "DEMO"]
        published_eps = [e for e in valid_eps if e.get("published_confirmed")]
        review_pool = published_eps if published_eps else valid_eps
        review_ep = pick_carousel_review_target(root, t_date, review_pool)
        rev_label = str(review_ep.get("episode_number") or "BEGINNER") if isinstance(review_ep, dict) else "BEGINNER"
        rev_vocab = (review_ep or {}).get("vocabulary") or [{"character": "すみません", "reading": "すみません", "romaji": "sumimasen", "meaning": "excuse me / sorry / thank you"}]
        main_v = rev_vocab[0] if isinstance(rev_vocab, list) and rev_vocab and isinstance(rev_vocab[0], dict) else {"character": "すみません", "reading": "すみません", "romaji": "sumimasen", "meaning": "excuse me / sorry / thank you"}
        lesson_obj = gen.get("lesson")
        if not isinstance(lesson_obj, dict):
            raise RuntimeError("Generated episode result missing valid 'lesson' metadata.")

        # Build 5-slide revision carousel reviewing most recent confirmed published Reel
        short_ans = shorten_quiz_answer_caption(gen["lesson"]["answer_label"], gen["lesson"]["answer_text"], gen["lesson"]["quiz_options"], max_chars=42)
        raw_ans_note = str(gen["lesson"]["answer_text"]).strip()
        ans_prefix = f"{gen['lesson']['answer_label']}!"
        if raw_ans_note.upper().startswith(ans_prefix.upper()):
            raw_ans_note = raw_ans_note[len(ans_prefix):].strip()
        ans_note = shorten_text(raw_ans_note, max_chars=96) if len(str(gen["lesson"]["answer_text"])) > 42 else "Save this card for daily practice!"
        if ans_note and ans_note[-1] not in ".!?…":
            ans_note += "."
        social_tmp = gen["ep_dir"] / "social_content"
        car_spec = {
            "title": f"Quick Review: {rev_label}",
            "source_episode": rev_label,
            "slides": [
                {"filename": "01_cover.png", "type": "cover", "tag": f"Daily Review · {rev_label}", "headline": f"Can you remember {main_v['character']}?", "hero_jp": main_v["character"], "sub": "Swipe to test yourself!", "accent": "red", "pose": "curious"},
                {"filename": "02_lesson.png", "type": "concept", "tag": "Reading", "hero_jp": main_v["character"], "reading": f"{main_v['reading']} · {main_v['romaji']}", "meaning": main_v["meaning"], "accent": "teal", "pose": "happy"},
                {"filename": "03_lesson.png", "type": "concept", "tag": "Today's New Word", "hero_jp": gen["lesson"]["jp_hero"], "reading": f"{gen['lesson']['reading']} · {gen['lesson']['romaji']}", "meaning": shorten_text(gen["lesson"]["meaning"], max_chars=58), "note": format_register_label(gen["lesson"]["register"]), "accent": "gold", "pose": "thinking"},
                {"filename": "04_quiz.png", "type": "quiz", "tag": "Quick Recall", "question": gen["lesson"]["quiz_question"], "options": gen["lesson"]["quiz_options"], "pose": "thinking"},
                {"filename": "05_answer.png", "type": "answer", "tag": "Answer", "answer_jp": gen["lesson"]["jp_hero"], "reading": gen["lesson"]["romaji"], "meaning": short_ans, "note": ans_note, "pose": "celebrate"},
            ],
            "caption": f"Daily Japanese review: {main_v['character']} ({main_v['romaji']}) = {main_v['meaning']}! Plus sneak peek at {gen['episode_number']}: {gen['lesson']['jp_hero']}! 🦊\n\n#LearnJapanese #MochiTeaches #EverydayJapanese #Nihongo #JLPTN5 #JapaneseStudy",
        }
        render_carousel(car_spec, social_tmp / "carousel")

        # Rotate Story format & avoid repeating yesterday's Story episode/question
        fmt = _next_story_format(cal)
        atomic_write_json(root / "content_calendar.json", cal)
        story_ep, story_v, story_q = pick_story_review_target(root, t_date, eh, exclude_same_as_prev_day=True)
        story_ep_lbl = story_ep["episode_number"]
        corr_raw = str(story_v.get("short_meaning") or story_v["meaning"]).split("/")[0].split(",")[0].strip()
        corr_opt = shorten_text(corr_raw, max_chars=18).rstrip(".…").capitalize()
        distractors = _build_story_distractors(corr_opt, story_ep_lbl)
        story_opts = [corr_opt, distractors[0]] if fmt == "two_option_poll" else [corr_opt, distractors[0], distractors[1]]
        st_spec = {
            "format": fmt,
            "sticker_type": STICKER_FOR_FORMAT.get(fmt, "Poll"),
            "badge": f"Daily Quiz · {story_ep_lbl}",
            "question": story_q,
            "options": story_opts,
            "correct_answer": corr_opt,
            "correct_display": story_v["character"],
            "reading": f"{story_v['reading']} · {story_v['romaji']}",
            "meaning": shorten_text(str(story_v["meaning"]).split("(")[0].strip(), max_chars=44),
            "explanation": f"Quick spaced-repetition check from {story_ep_lbl}!",
            "question_pose": "curious",
            "answer_pose": "celebrate",
        }
        render_story_pair(st_spec, social_tmp / "stories")

        cmd_assemble_daily(
            root=root,
            t_date_str=t_date,
            reel_dir=gen["ep_dir"] / "output",
            carousel_dir=social_tmp / "carousel",
            story_dir=social_tmp / "stories",
            ep_reel=gen["episode_number"],
            ep_carousel=rev_label,
            ep_story=story_ep_lbl,
            notes_path=gen["notes_path"],
            force=False,
        )
        aqc_src = gen["ep_dir"] / "preview" / "audio_qc_report.json"
        if aqc_src.is_file():
            shutil.copy2(aqc_src, pack_dir / "audio_qc_report.json")
        _record_episode_history(root, gen, str(pack_dir / "03_Reel_1930"), t_date)

        # Record carousel & story history as ready_to_upload
        ch_path = root / "carousel_history.json"
        ch = load_json_safe(ch_path, {"carousels": []})
        ch["carousels"].append({
            "carousel_id": f"car_{t_date}_{rev_label.lower()}",
            "source_episode": rev_label,
            "output_dir": f"daily_content/{t_date}/02_Carousel_1300",
            "scheduled_date": t_date,
            "slide_count": 5,
            "status": "ready_to_upload",
            "published_confirmed": False,
        })
        atomic_write_json(ch_path, ch)

        sh_path = root / "story_history.json"
        sh = load_json_safe(sh_path, {"stories": []})
        sh["stories"].append({
            "story_id": f"st_{t_date}_{story_ep_lbl.lower()}",
            "source_episode": story_ep_lbl,
            "format": fmt,
            "question": story_q,
            "correct_answer": corr_opt,
            "output_dir": f"daily_content/{t_date}",
            "question_slot": "01_Story_0900",
            "answer_slot": "04_Story_2100",
            "scheduled_date": t_date,
            "status": "ready_to_upload",
            "published_confirmed": False,
        })
        atomic_write_json(sh_path, sh)

        st = load_automation_state(root)
        st["last_generation_date"] = t_date
        atomic_write_json(state_path(root), st)

    if not _lock_held:
        _save_job_state(root, {
            "mode": "scheduled_or_cli",
            "status": "completed",
            "stage": "done",
            "requested_dates": [t_date],
            "remaining_dates": [],
            "completed_dates": [t_date],
            "source_mode": source_mode,
            "episode": gen["episode_number"],
            "errors": [],
            "finished_at_ist": now_ist().isoformat(timespec="seconds"),
        })

    notify(
        root,
        "generation_completed",
        f"MochiTeaches {t_date} Pack Ready",
        f"{gen['episode_number']} + Carousel + Story quiz generated. Open dashboard to approve.",
        details={"date": t_date, "episode": gen["episode_number"]},
    )
    return {
        "ok": True,
        "date": t_date,
        "episode": gen["episode_number"],
        "source_mode": source_mode,
        "used_fallback": "fallback" in str(source_mode).lower() or "lesson_bank" in str(source_mode).lower(),
        "gemini_cli": g_status,
        "qc_passed": gen["qc"].get("all_passed"),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="MochiTeaches Unattended Daily Generator")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--date", default=None)
    ap.add_argument("--supplemental-ep006", action="store_true")
    ap.add_argument("--research-brief", default=None, help="Optional path to validated AI web-research JSON brief")
    ap.add_argument("--dry-plan", action="store_true")
    args = ap.parse_args()
    root = Path(args.root).resolve()
    try:
        if args.supplemental_ep006:
            out = generate_supplemental_ep006(root, scheduled_date=args.date or "2026-12-23")
        else:
            bp = Path(args.research_brief).resolve() if args.research_brief else None
            out = generate_daily_pack(root, target_date=args.date, dry_plan_only=args.dry_plan, brief_path=bp)
    except Exception as exc:
        tb_str = traceback.format_exc()
        err_msg = f"{type(exc).__name__}: {exc}"
        log_event(
            root,
            "generation_exception",
            f"Generation failed for date={args.date or 'today'}: {err_msg}",
            level="ERROR",
            details={"date": args.date, "error_type": type(exc).__name__, "traceback": tb_str[-3000:]},
        )
        notify(root, "generation_failed", "MochiTeaches Generation Failed", err_msg[:200], level="ERROR")
        try:
            from content_buffer import _save_job_state
            if args.date:
                _save_job_state(root, {
                    "mode": "scheduled_or_cli", "status": "interrupted", "stage": "failed",
                    "requested_dates": [args.date], "remaining_dates": [args.date], "completed_dates": [],
                    "errors": [f"{args.date}: {err_msg}"[:280]],
                    "last_error_type": type(exc).__name__,
                    "last_traceback_tail": tb_str[-1800:],
                    "finished_at_ist": now_ist().isoformat(timespec="seconds"),
                })
        except Exception:
            pass
        out = {"ok": False, "error": err_msg, "error_type": type(exc).__name__}
        print(json.dumps(out, indent=2, ensure_ascii=False))
        sys.exit(1)
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
