#!/usr/bin/env python3
"""Independent Character-Daily Reel Generator (`character_daily` / `CHxxx`).

Additive feature controlled by `automation_state.json -> character_series.enabled`
(default: `false`). NEVER modifies regular EPxxx episode numbering, approved
four-slot packs, or live Instagram state unless explicitly invoked after activation.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from automation_core import (
    DEFAULT_ROOT,
    atomic_write_json,
    load_automation_state,
    load_json_safe,
    now_ist,
    process_lock,
    today_ist_iso,
)
from character_renderer import parse_kanjivg_strokes, render_character_composition_html
from social_renderer import validate_html_overflow

STUDIO_ROOT = Path(__file__).resolve().parent.parent
CURRICULUM_PATH = STUDIO_ROOT / "config" / "character_curriculum.json"
REF_COMPOSITION_DIR = STUDIO_ROOT / "templates" / "composition_base"
CHARACTER_SLOT_ID = "05_Character_Reel_1030"
CHARACTER_SERIES_ID = "character_daily"


def is_character_series_enabled(root: Path) -> bool:
    st = load_automation_state(root)
    cs = st.get("character_series")
    if isinstance(cs, dict) and "enabled" in cs:
        return bool(cs["enabled"])
    return bool(st.get("character_series_enabled", False))


def get_character_activation_date(root: Path) -> str | None:
    st = load_automation_state(root)
    cs = st.get("character_series")
    if isinstance(cs, dict):
        return cs.get("activation_date")
    return None


def load_curriculum(path: Path = CURRICULUM_PATH) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"Character curriculum not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        raise ValueError("character_curriculum.json must contain an 'entries' list.")
    return data


def compute_character_progress(root: Path, curriculum_path: Path = CURRICULUM_PATH) -> dict[str, Any]:
    """Count confirmed published vs generated/scheduled/draft per script type."""
    cur = load_curriculum(curriculum_path)
    totals = cur.get("counts") or {
        "hiragana": sum(1 for e in cur["entries"] if e.get("script_type") == "hiragana"),
        "katakana": sum(1 for e in cur["entries"] if e.get("script_type") == "katakana"),
        "kanji": sum(1 for e in cur["entries"] if e.get("script_type") == "kanji"),
    }
    ch_hist = load_json_safe(root / "character_history.json", {"episodes": [], "next_character_number": 1})
    eps = [e for e in (ch_hist.get("episodes") or []) if isinstance(e, dict)]
    by_script = {k: {"published": 0, "scheduled_or_generated": 0, "total": int(totals.get(k, 0))} for k in ("hiragana", "katakana", "kanji")}
    for e in eps:
        st_type = str(e.get("script_type") or "").lower()
        if st_type not in by_script:
            continue
        if e.get("published_confirmed"):
            by_script[st_type]["published"] += 1
        else:
            by_script[st_type]["scheduled_or_generated"] += 1
    return {
        "enabled": is_character_series_enabled(root),
        "activation_date": get_character_activation_date(root),
        "next_character_number": int(ch_hist.get("next_character_number", 1)),
        "by_script": by_script,
    }


def validate_curriculum_entry(entry: dict[str, Any]) -> tuple[bool, str]:
    required = ("curriculum_id", "character", "script_type", "kana_reading", "romaji", "stroke_count", "kanjivg_code")
    for k in required:
        if entry.get(k) in (None, ""):
            return False, f"Missing required curriculum field: {k}"
    if entry["script_type"] not in ("hiragana", "katakana", "kanji"):
        return False, f"Invalid script_type: {entry['script_type']!r}"
    if entry["script_type"] in ("hiragana", "katakana") and entry.get("meaning_when_applicable") is not None:
        return False, f"Kana entry {entry['character']} must not assign standalone meaning_when_applicable."
    if not isinstance(entry.get("stroke_count"), int) or entry["stroke_count"] <= 0:
        return False, f"Invalid stroke_count for {entry['character']}"
    return True, "ok"


def select_next_character_entry(
    root: Path,
    *,
    curriculum_path: Path = CURRICULUM_PATH,
    avoid_characters: set[str] | None = None,
) -> dict[str, Any]:
    """Select next unpublished/ungenerated curriculum entry without losing skipped/failed items."""
    cur = load_curriculum(curriculum_path)
    ch_hist = load_json_safe(root / "character_history.json", {"episodes": []})
    done_ids = {
        str(e.get("curriculum_id") or "")
        for e in (ch_hist.get("episodes") or [])
        if isinstance(e, dict) and e.get("status") not in ("failed", "rejected")
    }
    avoid = avoid_characters or set()
    for entry in sorted(cur["entries"], key=lambda x: int(x.get("sequence_number", 9999))):
        if entry.get("curriculum_id") in done_ids:
            continue
        if entry.get("character") in avoid:
            continue
        ok, err = validate_curriculum_entry(entry)
        if not ok:
            raise ValueError(err)
        return entry
    raise RuntimeError("No remaining valid curriculum entries available.")


def get_pilot_specs() -> list[dict[str, Any]]:
    """Three genuinely distinct pilot lessons (do NOT consume CHxxx production numbers)."""
    return [
        {
            "slug": "pilot_hira_a",
            "ep_badge": "PILOT 1 · HIRAGANA",
            "character": "あ",
            "script_type": "hiragana",
            "script_label": "HIRAGANA",
            "kanjivg_code": "03042",
            "scene_kind": "hiragana_a_apple",
            "origin_badge": "MEMORY TRICK (not meaning)",
            "reading_display": "a · あ (sound)",
            "hook_badge": "Say \"ah\" like apple!",
            "example_word": "あさ",
            "example_speak": "あさ",
            "example_meaning": "asa · morning",
            "quiz_question": "Which sound is あ?",
            "quiz_options": [
                {"label": "A", "text": "i"},
                {"label": "B", "text": "a"},
                {"label": "C", "text": "o"},
            ],
            "answer_label": "B",
            "cap_hook": "How do you remember this curvy Hiragana?",
            "cap_story": "Picture an ant crawling a round apple loop!",
            "cap_morph": "That memory trick hides the sound あ (a)!",
            "cap_stroke": "3 smooth strokes — watch the authentic order.",
            "cap_vocab": "Real word: あさ (asa) — morning!",
            "cap_answer": "YES! B — あ sounds like \"ah\"!",
            "cap_cta": "Save this & watch Pilot 2: Katakana ア!",
            "cta_badge": "Next: Katakana ア · @mochiteaches",
            "cover_headline": "HIRAGANA 'A'!",
            "segments": [
                {"id": "s1_hook", "scene": 1, "lang": "en", "text": "How do you remember this curvy Hiragana?", "caption": "How do you remember あ?", "highlight_color": "red", "pause_after": 0.25},
                {"id": "s2_story", "scene": 2, "lang": "en", "text": "Memory trick! Picture an ant walking around a round apple loop.", "caption": "Ant + apple loop (memory trick)", "highlight_color": "gold", "pause_after": 0.35},
                {"id": "s3_morph", "scene": 3, "lang": "en", "text": "It represents the vowel sound", "caption": "Represents vowel sound あ", "highlight_color": "red", "pause_after": 0.12},
                {"id": "s3_ja", "scene": 3, "lang": "ja", "text": "あ", "speak_text": "あ", "caption": "あ · a", "highlight_color": "red", "pause_after": 0.55},
                {"id": "s4_stroke", "scene": 4, "lang": "en", "text": "Three smooth strokes: across, down, then sweep the loop.", "caption": "Stroke order: 1 → 2 → 3", "highlight_color": "teal", "pause_after": 0.15},
                {"id": "s4_ja", "scene": 4, "lang": "ja", "text": "あ", "speak_text": "あ", "caption": "あ · a", "highlight_color": "teal", "pause_after": 0.55},
                {"id": "s5_vocab", "scene": 5, "lang": "en", "text": "You'll see it in morning:", "caption": "Example: あさ (morning)", "highlight_color": "gold", "pause_after": 0.12},
                {"id": "s5_ja", "scene": 5, "lang": "ja", "text": "あさ", "speak_text": "あさ", "caption": "あさ · asa", "highlight_color": "gold", "pause_after": 0.45},
                {"id": "s6_quiz", "scene": 6, "lang": "en", "text": "Quick check! Which sound is it?", "caption": "Which sound is あ?", "highlight_color": "teal", "pause_after": 1.65},
                {"id": "s7_answer", "scene": 7, "lang": "en", "text": "Yes! B — a, like apple!", "caption": "YES! B — a", "highlight_color": "gold", "pause_after": 0.25},
                {"id": "s7_cta", "scene": 7, "lang": "en", "text": "Save this for practice and follow for one character a day!", "caption": "Save & follow @mochiteaches", "highlight_color": "red", "pause_after": 0.45},
            ],
            "caption": "One Japanese Character a Day (Pilot 1): Hiragana あ (a)! 🍎✨\n\nRemember: Hiragana represents a SOUND (\"ah\"), not a standalone meaning — the ant & apple loop is a visual memory trick only!\n\n✍️ Stroke order (KanjiVG verified): 3 strokes (across → curve down → loop).\n🌅 Example word: あさ (asa) = morning.\n\nComment A, B, or C before checking the reveal! 🦊\n\n#LearnJapanese #Hiragana #OneCharacterADay #MochiTeaches #JapaneseForBeginners #Nihongo #StudyJapanese",
            "pinned_comment": "Pilot 1 check 🦊 Did the apple-and-ant memory trick help you remember あ (a)? Which Hiragana row do you find hardest?",
            "notes": "Hiragana あ (Unicode U+3042) represents the vowel sound /a/ (short, crisp 'ah'). It does NOT have a standalone meaning. The ant-and-apple loop is strictly a modern visual memory trick, NOT the historical origin (historically derived from sōsho cursive of 安). Stroke count & order verified against KanjiVG 03042.svg (CC BY-SA 3.0, © Ulrich Apel). Example word: あさ (朝, asa = morning) verified against Jisho.org / Wiktionary.",
            "sources": ["https://kanjivg.tagaini.net/viewer.html?kanji=あ", "https://en.wiktionary.org/wiki/あ", "https://jisho.org/word/朝"],
        },
        {
            "slug": "pilot_kata_a",
            "ep_badge": "PILOT 2 · KATAKANA",
            "character": "ア",
            "script_type": "katakana",
            "script_label": "KATAKANA",
            "kanjivg_code": "030a2",
            "scene_kind": "katakana_a_axe",
            "origin_badge": "MEMORY TRICK (not meaning)",
            "reading_display": "a · ア (same as あ!)",
            "hook_badge": "Sharp sibling of あ!",
            "example_word": "アイス",
            "example_speak": "あいす",
            "example_meaning": "aisu · ice cream",
            "compare_pair": [{"char": "あ", "label": "Hiragana"}, {"char": "ア", "label": "Katakana"}],
            "quiz_question": "Which is Katakana \"a\"?",
            "quiz_options": [
                {"label": "A", "text": "あ"},
                {"label": "B", "text": "マ"},
                {"label": "C", "text": "ア"},
            ],
            "answer_label": "C",
            "cap_hook": "Same sound \"a\" — completely sharper shape!",
            "cap_story": "Picture a sharp axe head & wooden handle!",
            "cap_morph": "Curved あ vs sharp ア — both say \"a\"!",
            "cap_stroke": "Just 2 crisp strokes — watch the order.",
            "cap_vocab": "Loanword time: アイス (aisu) — ice cream!",
            "cap_answer": "YES! C — Katakana ア!",
            "cap_cta": "Save this & watch Pilot 3: Kanji 山!",
            "cta_badge": "Next: Kanji 山 · @mochiteaches",
            "cover_headline": "KATAKANA 'A'!",
            "segments": [
                {"id": "s1_hook", "scene": 1, "lang": "en", "text": "Same sound as Hiragana, totally sharper shape!", "caption": "Same sound, sharper shape!", "highlight_color": "teal", "pause_after": 0.25},
                {"id": "s2_story", "scene": 2, "lang": "en", "text": "Memory trick! Picture a sharp axe blade and curved handle.", "caption": "Sharp axe head (memory trick)", "highlight_color": "gold", "pause_after": 0.35},
                {"id": "s3_morph", "scene": 3, "lang": "en", "text": "Meet Katakana", "caption": "Same vowel sound: \"a\"", "highlight_color": "teal", "pause_after": 0.12},
                {"id": "s3_ja", "scene": 3, "lang": "ja", "text": "ア", "speak_text": "あ", "caption": "ア · a", "highlight_color": "teal", "pause_after": 0.55},
                {"id": "s4_stroke", "scene": 4, "lang": "en", "text": "Just two crisp strokes: angled hook, then sweep down.", "caption": "Stroke order: 1 → 2", "highlight_color": "red", "pause_after": 0.15},
                {"id": "s4_ja", "scene": 4, "lang": "ja", "text": "ア", "speak_text": "あ", "caption": "ア · a", "highlight_color": "red", "pause_after": 0.55},
                {"id": "s5_vocab", "scene": 5, "lang": "en", "text": "You'll spot it on dessert menus:", "caption": "Example: アイス (ice cream)", "highlight_color": "gold", "pause_after": 0.12},
                {"id": "s5_ja", "scene": 5, "lang": "ja", "text": "アイス", "speak_text": "あいす", "caption": "アイス · aisu", "highlight_color": "gold", "pause_after": 0.45},
                {"id": "s6_quiz", "scene": 6, "lang": "en", "text": "Quick check! Which one is Katakana?", "caption": "Which is Katakana \"a\"?", "highlight_color": "teal", "pause_after": 1.65},
                {"id": "s7_answer", "scene": 7, "lang": "en", "text": "Yes! C — angular Katakana!", "caption": "YES! C — ア", "highlight_color": "gold", "pause_after": 0.25},
                {"id": "s7_cta", "scene": 7, "lang": "en", "text": "Save this pair and follow for one character a day!", "caption": "Save & follow @mochiteaches", "highlight_color": "red", "pause_after": 0.45},
            ],
            "caption": "One Japanese Character a Day (Pilot 2): Katakana ア (a)! 🍦✨\n\nSame sound as Hiragana あ — Katakana is angular and mostly used for loanwords, emphasis, and sound effects!\n\n✍️ Stroke order (KanjiVG verified): 2 crisp strokes.\n🍨 Example loanword: アイス (aisu) = ice cream.\n💡 The axe-head image is a visual memory trick only (historically derived from the left side of 阿).\n\nWhich do you prefer learning first: Hiragana or Katakana? 🦊\n\n#LearnJapanese #Katakana #OneCharacterADay #MochiTeaches #JapaneseForBeginners #Nihongo #StudyJapanese",
            "pinned_comment": "Pilot 2 check 🦊 What's the first Katakana loanword you ever learned — アイス (ice cream), コーヒー (coffee), or something else?",
            "notes": "Katakana ア (Unicode U+30A2) represents the vowel sound /a/ — identical sound to Hiragana あ, no standalone meaning. Used mainly for foreign loanwords, emphasis, and onomatopoeia. The axe-head image is strictly a modern visual memory trick, NOT its historical origin (historically derived from the left radical 阝 of 阿). Stroke order verified against KanjiVG 030a2.svg (CC BY-SA 3.0, © Ulrich Apel). Example word: アイス (aisu = ice cream) verified against Jisho.org / Wiktionary.",
            "sources": ["https://kanjivg.tagaini.net/viewer.html?kanji=ア", "https://en.wiktionary.org/wiki/ア", "https://jisho.org/word/アイス"],
        },
        {
            "slug": "pilot_kanji_yama",
            "ep_badge": "PILOT 3 · KANJI",
            "character": "山",
            "script_type": "kanji",
            "script_label": "KANJI · JLPT N5",
            "kanjivg_code": "05c71",
            "scene_kind": "kanji_yama_mountain",
            "origin_badge": "TRUE PICTOGRAPH (象形文字)",
            "reading_display": "やま · yama (mountain)",
            "hook_badge": "Drawn straight from nature!",
            "example_word": "富士山",
            "example_speak": "ふじさん",
            "example_meaning": "Fujisan · Mt. Fuji (san)",
            "quiz_question": "What does 山 mean?",
            "quiz_options": [
                {"label": "A", "text": "Mountain"},
                {"label": "B", "text": "River"},
                {"label": "C", "text": "Tree"},
            ],
            "answer_label": "A",
            "cap_hook": "This kanji was literally drawn from nature!",
            "cap_story": "Count the three peaks rising at sunrise...",
            "cap_morph": "Three peaks simplify into 山 (mountain)!",
            "cap_stroke": "Center peak FIRST — watch all 3 strokes.",
            "cap_vocab": "Famous word: 富士山 (Fujisan) — Mt. Fuji!",
            "cap_answer": "YES! A — Mountain!",
            "cap_cta": "Save this & watch more nature kanji!",
            "cta_badge": "Next nature kanji: 川 · @mochiteaches",
            "cover_headline": "3 PEAKS = MOUNTAIN!",
            "segments": [
                {"id": "s1_hook", "scene": 1, "lang": "en", "text": "This Japanese kanji was literally drawn from nature!", "caption": "Literally drawn from nature!", "highlight_color": "teal", "pause_after": 0.25},
                {"id": "s2_story", "scene": 2, "lang": "en", "text": "Look at three mountain peaks rising at sunrise.", "caption": "Three rocky mountain peaks", "highlight_color": "gold", "pause_after": 0.35},
                {"id": "s3_morph", "scene": 3, "lang": "en", "text": "Simplify those outlines into mountain:", "caption": "山 = mountain (pictograph)", "highlight_color": "teal", "pause_after": 0.12},
                {"id": "s3_ja", "scene": 3, "lang": "ja", "text": "山", "speak_text": "やま", "caption": "山 · yama", "highlight_color": "teal", "pause_after": 0.55},
                {"id": "s4_stroke", "scene": 4, "lang": "en", "text": "Draw the tall center peak first, then left, then right.", "caption": "Center peak FIRST: 1 → 2 → 3", "highlight_color": "red", "pause_after": 0.15},
                {"id": "s4_ja", "scene": 4, "lang": "ja", "text": "山", "speak_text": "やま", "caption": "山 · yama", "highlight_color": "red", "pause_after": 0.55},
                {"id": "s5_vocab", "scene": 5, "lang": "en", "text": "In Japan's most famous peak:", "caption": "富士山 · Mt. Fuji (san)", "highlight_color": "gold", "pause_after": 0.12},
                {"id": "s5_ja", "scene": 5, "lang": "ja", "text": "富士山", "speak_text": "ふじさん", "caption": "富士山 · ふじさん", "highlight_color": "gold", "pause_after": 0.45},
                {"id": "s6_quiz", "scene": 6, "lang": "en", "text": "Quick check! What does it mean?", "caption": "What does 山 mean?", "highlight_color": "teal", "pause_after": 1.65},
                {"id": "s7_answer", "scene": 7, "lang": "en", "text": "Yes! A — mountain!", "caption": "YES! A — Mountain", "highlight_color": "gold", "pause_after": 0.25},
                {"id": "s7_cta", "scene": 7, "lang": "en", "text": "Save this for practice and follow for one character a day!", "caption": "Save & follow @mochiteaches", "highlight_color": "red", "pause_after": 0.45},
            ],
            "caption": "One Japanese Character a Day (Pilot 3): Kanji 山 (やま / yama — mountain)! ⛰️✨\n\nUnlike Hiragana/Katakana, Kanji carry meaning — and 山 is a TRUE ancient pictograph (象形文字) of three mountain peaks!\n\n✍️ Stroke order (KanjiVG verified): draw the TALL center stroke FIRST, then left-and-base, then right!\n🗻 Example word: 富士山 (ふじさん / Fujisan) = Mt. Fuji (note: 山 reads サン in this compound!).\n\nComment A, B, or C before checking the reveal! 🦊\n\n#LearnJapanese #Kanji #OneCharacterADay #MochiTeaches #JLPTN5 #JapaneseForBeginners #Nihongo",
            "pinned_comment": "Pilot 3 check 🦊 Did you know the tall CENTER stroke of 山 comes first? What nature kanji should we animate next — 川 (river), 木 (tree), or 火 (fire)?",
            "notes": "Kanji 山 (Unicode U+5C71, JLPT N5, Grade 1 Jōyō kanji) is a verified historical pictograph (象形文字) depicting three mountain peaks. Common beginner kun'yomi: やま (yama, mountain). On'yomi in compounds: サン (san, e.g., 富士山 Fujisan = Mt. Fuji). Stroke count (3) and stroke order (center vertical first, then L-shaped left/bottom, then right vertical) verified against KanjiVG 05c71.svg (CC BY-SA 3.0, © Ulrich Apel).",
            "sources": ["https://kanjivg.tagaini.net/viewer.html?kanji=山", "https://jisho.org/word/山", "https://en.wiktionary.org/wiki/山", "https://jisho.org/word/富士山"],
        },
    ]


def _ensure_ffmpeg_env() -> dict[str, str]:
    env = dict(os.environ)
    ff = str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "ffmpeg" / "bin")
    if Path(ff).is_dir() and ff not in env.get("PATH", ""):
        env["PATH"] = f"{ff};{env.get('PATH', '')}"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def _run_py(script: str, args: list[str], env: dict[str, str], timeout: int = 360) -> None:
    proc = subprocess.run(
        [sys.executable, str(STUDIO_ROOT / "scripts" / script), *args],
        env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, check=False,
    )
    if proc.returncode != 0:
        tail = ((proc.stderr or "").strip() or (proc.stdout or "").strip())[-600:]
        raise RuntimeError(f"{script} failed ({proc.returncode}): {tail}")


def generate_pilot_episode(spec: dict[str, Any], out_root: Path) -> dict[str, Any]:
    """Generate one isolated Character Reel pilot (never touches CHxxx or histories)."""
    t0 = time.time()
    slug = spec["slug"]
    ep_dir = out_root / slug
    comp_dir = ep_dir / "composition"
    comp_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(STUDIO_ROOT / "components" / "mascot" / "mochi.js", comp_dir / "mochi.js")
    for name in ("gsap.min.js", "hyperframes.json"):
        shutil.copy2(REF_COMPOSITION_DIR / name, comp_dir / name)
    if not (comp_dir / "fonts").exists():
        shutil.copytree(STUDIO_ROOT / "assets" / "fonts", comp_dir / "fonts")

    ep_data = {
        "episode_id": slug,
        "slug": slug,
        "series_id": CHARACTER_SERIES_ID,
        "brand": "MochiTeaches",
        "handle": "@mochiteaches",
        "series": f"One Japanese Character a Day ({spec['script_label']})",
        "title": f"Remember {spec['character']} with Mochi",
        "duration_target": 24.0,
        "lesson": {
            "characters": [spec["character"]],
            "readings": [spec["example_speak"] if spec["script_type"] != "kanji" else "やま"],
            "romaji": [spec["reading_display"]],
            "meanings": [spec["example_meaning"]],
        },
        "voices": {
            "english": {"engine": "kokoro", "voice": "af_heart", "speed": 0.99, "lang": "en-us"},
            "japanese": {"engine": "edge", "voice": "ja-JP-NanamiNeural", "rate": "-8%"},
        },
        "segments": spec["segments"],
        "quiz": {
            "question": spec["quiz_question"],
            "options": [{"label": o["label"], "kanji": o["text"], "reading": ""} for o in spec["quiz_options"]],
            "answer": spec["cap_answer"],
            "answer_label": spec["answer_label"],
            "pause_seconds": 1.65,
        },
        "cover": {
            "headline": spec["cover_headline"],
            "sub": spec["reading_display"],
            "cover_time_s": 8.6,
            "banner_bottom": 495,
            "output_png": "cover.png",
            "clean_png": f"thumbnail_clean_{slug}.png",
        },
        "instagram": {
            "caption": spec["caption"],
            "pinned_comment": spec["pinned_comment"],
        },
    }
    if spec["character"] == "あ":
        ep_data["lesson"]["characters"] = ["あ", "朝"]
        ep_data["lesson"]["readings"] = ["あ", "あさ"]
        ep_data["lesson"]["romaji"] = ["a", "asa"]
        ep_data["lesson"]["meanings"] = ["sound a", "morning"]
    elif spec["character"] == "ア":
        ep_data["lesson"]["characters"] = ["ア", "アイス"]
        ep_data["lesson"]["readings"] = ["あ", "あいす"]
        ep_data["lesson"]["romaji"] = ["a", "aisu"]
        ep_data["lesson"]["meanings"] = ["sound a", "ice cream"]
    elif spec["character"] == "山":
        ep_data["lesson"]["characters"] = ["山", "富士山"]
        ep_data["lesson"]["readings"] = ["やま", "ふじさん"]
        ep_data["lesson"]["romaji"] = ["yama", "fujisan"]
        ep_data["lesson"]["meanings"] = ["mountain", "Mt. Fuji"]

    atomic_write_json(ep_dir / "episode.json", ep_data, stamp_updated=False)
    notes_md = (
        f"# Educational Notes — {spec['ep_badge']}: {spec['character']}\n\n"
        f"- **Script Type:** `{spec['script_type']}`\n"
        f"- **Origin / Mnemonic Type:** `{spec['origin_badge']}`\n"
        f"- **Reading:** {spec['reading_display']}\n"
        f"- **Example Word:** {spec['example_word']} ({spec['example_meaning']})\n"
        f"- **Stroke Data Source:** KanjiVG `{spec['kanjivg_code']}.svg` (CC BY-SA 3.0, © Ulrich Apel)\n\n"
        f"## Verification Notes\n{spec['notes']}\n\n"
        f"## Sources\n" + "\n".join(f"- {u}" for u in spec["sources"]) + "\n"
    )
    (ep_dir / "educational_notes.md").write_text(notes_md, encoding="utf-8")

    env = _ensure_ffmpeg_env()
    _run_py("generate_audio.py", [str(ep_dir)], env, timeout=240)
    _run_py("generate_captions.py", [str(ep_dir)], env, timeout=60)
    audio_mf = load_json_safe(ep_dir / "audio" / "segments_manifest.json")
    comp_html = render_character_composition_html(ep_data, spec, audio_mf)
    (comp_dir / "index.html").write_text(comp_html, encoding="utf-8")

    overflow_issues = validate_html_overflow(
        comp_html, 1080, 1920,
        selectors=[".cap", ".quiz-card"],
        pre_measure_js='document.querySelectorAll(".cap,.scene,#quiz-wrap").forEach((n)=>{n.style.opacity="1";n.style.visibility="visible";});',
    )
    atomic_write_json(ep_dir / "preview" / "visual_overflow_report.json", {"issues": overflow_issues, "passed": len(overflow_issues) == 0}, stamp_updated=False)

    _run_py("validate_episode.py", [str(ep_dir)], env, timeout=60)
    _run_py("render_episode.py", [str(ep_dir), "--quality", "looks", "--fps", "30"], env, timeout=360)
    _run_py("generate_episode.py", [str(ep_dir)], env, timeout=90)
    _run_py("character_quality_check.py", [str(ep_dir)], env, timeout=120)

    # Copy standard deliverables to episode root for clean review
    out_dir = ep_dir / "output"
    shutil.copy2(out_dir / f"{slug}_final.mp4", ep_dir / "upload_ready.mp4")
    shutil.copy2(out_dir / "cover.png", ep_dir / "cover.png")
    shutil.copy2(out_dir / f"{slug}_instagram.txt", ep_dir / "caption.txt")
    shutil.copy2(out_dir / f"{slug}_pinned_comment.txt", ep_dir / "pinned_comment.txt")
    for p_name in ("contact_sheet.png", "safe_zone_check.png", "audio_qc_report.json", "visual_overflow_report.json", "qc_report.json"):
        src = ep_dir / "preview" / p_name
        if src.is_file():
            shutil.copy2(src, ep_dir / p_name)

    elapsed = round(time.time() - t0, 1)
    qc = load_json_safe(ep_dir / "qc_report.json")
    aqc = load_json_safe(ep_dir / "audio_qc_report.json")
    return {
        "slug": slug,
        "character": spec["character"],
        "script_type": spec["script_type"],
        "dir": str(ep_dir),
        "elapsed_s": elapsed,
        "duration_s": qc.get("duration_s"),
        "size_mb": qc.get("size_mb"),
        "video_qc_passed": qc.get("all_passed"),
        "audio_qc_passed": aqc.get("passed"),
        "human_review_required": aqc.get("human_review_required"),
        "overflow_issues": len(overflow_issues),
    }


def add_missing_character_reel_pack(
    root: Path,
    scheduled_date: str,
    *,
    dry_run: bool = True,
) -> dict[str, Any]:
    """Supplemental-pack architecture for backfilling 05_Character_Reel_1030 onto an existing
    date WITHOUT rewriting its four-slot manifest, approvals, or media.

    Strictly respects `character_series_enabled` and never backfills past dates!
    """
    if not is_character_series_enabled(root):
        return {"skipped": True, "reason": "character_series_enabled is false (awaiting pilot approval)."}
    if scheduled_date < today_ist_iso():
        return {"skipped": True, "reason": f"Refusing to backfill past date {scheduled_date}."}
    if scheduled_date == today_ist_iso() and now_ist().strftime("%H:%M") >= "10:30":
        return {"skipped": True, "reason": f"10:30 IST already passed for {scheduled_date}; will not schedule late slot."}

    # Prevent duplicate supplemental character pack for same date
    daily = root / "daily_content"
    if daily.is_dir():
        for mp in daily.glob("*/manifest.json"):
            mf = load_json_safe(mp)
            sd = mf.get("scheduled_date") or mf.get("date")
            if sd == scheduled_date and any(s.get("slot_id") == CHARACTER_SLOT_ID for s in mf.get("slots", [])):
                return {"skipped": True, "reason": f"{CHARACTER_SLOT_ID} already exists for {scheduled_date} ({mp.parent.name})."}

    entry = select_next_character_entry(root)
    if dry_run:
        return {
            "dry_run": True,
            "scheduled_date": scheduled_date,
            "slot_id": CHARACTER_SLOT_ID,
            "would_select": entry["character"],
            "curriculum_id": entry["curriculum_id"],
            "pack_name": f"{scheduled_date}_character_daily",
        }
    return {"ok": False, "reason": "Live supplemental CHxxx generation requires pilot approval & activation first."}


def main() -> None:
    ap = argparse.ArgumentParser(description="MochiTeaches Character-Daily Series Generator")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--pilots", action="store_true", help="Generate the 3 isolated pilot Reels (あ, ア, 山)")
    ap.add_argument("--pilot-slug", default=None, help="Generate only one specific pilot slug")
    ap.add_argument("--progress", action="store_true", help="Print character learning progress JSON")
    ap.add_argument("--dry-backfill", default=None, help="Dry-run supplemental character Reel check for YYYY-MM-DD")
    args = ap.parse_args()
    root = Path(args.root).resolve()

    if args.progress:
        print(json.dumps(compute_character_progress(root), indent=2, ensure_ascii=False))
        return
    if args.dry_backfill:
        print(json.dumps(add_missing_character_reel_pack(root, args.dry_backfill, dry_run=True), indent=2, ensure_ascii=False))
        return
    if args.pilots:
        out_root = root / "mochi_studio_v2" / "character_series" / "pilots"
        out_root.mkdir(parents=True, exist_ok=True)
        specs = [s for s in get_pilot_specs() if not args.pilot_slug or s["slug"] == args.pilot_slug]
        results = []
        with process_lock(root, "character_pilot_generation"):
            for sp in specs:
                print(f"[Pilot] Generating {sp['slug']} ({sp['character']})...", flush=True)
                results.append(generate_pilot_episode(sp, out_root))
        print(json.dumps({"ok": True, "pilots": results}, indent=2, ensure_ascii=False))
        return
    ap.print_help()


if __name__ == "__main__":
    main()
