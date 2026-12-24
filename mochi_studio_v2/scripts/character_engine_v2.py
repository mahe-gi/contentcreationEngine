#!/usr/bin/env python3
"""Independent Resumable Character Curriculum Engine v2 (`character_daily`).

Generates isolated preview batches using PREVIEW_CH001..PREVIEW_CH007 identifiers
(NEVER consumes real CHxxx numbers, NEVER modifies production histories/manifests,
NEVER publishes to Instagram, and NEVER enables `character_series.enabled`).
"""

from __future__ import annotations

import argparse
import html
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from audio_qc import sha256_file
from automation_core import (
    DEFAULT_ROOT,
    atomic_write_json,
    load_json_safe,
    now_ist,
    process_lock,
)
from character_renderer import parse_kanjivg_strokes
from character_renderer_v2 import render_character_composition_v2, render_cover_png_chrome
from social_renderer import validate_html_overflow

STUDIO_ROOT = Path(__file__).resolve().parent.parent
REF_COMPOSITION_DIR = STUDIO_ROOT / "templates" / "composition_base"
BATCH_DIR_DEFAULT = STUDIO_ROOT / "character_series" / "review_batches" / "week_01_v2"


def get_week01_v2_specs() -> list[dict[str, Any]]:
    """Verified 7-day vowel sequence (あいうえお + アイ) plus standalone Kanji 山 reference."""
    return [
        {
            "folder": "day_01_hiragana_a",
            "preview_id": "PREVIEW_CH001",
            "day_index": 1,
            "is_reference": False,
            "slug": "preview_ch001_hiragana_a",
            "header_pill": "HIRAGANA · DAY 1",
            "character": "あ",
            "script_type": "hiragana",
            "kanjivg_code": "03042",
            "scene_kind": "hiragana_a_apple",
            "origin_badge": "MEMORY TRICK · not meaning",
            "historical_origin": "Derived from the sōsho cursive form of the kanji 安.",
            "pronunciation_note": "Short, crisp 'ah' — like 'a' in 'father' (NOT the flat 'a' in 'apple').",
            "reading_display": "a · あ (sound \"ah\")",
            "hook_badge": "Find あ inside this apple!",
            "speech_callout": "Watch the ant trace あ!",
            "example_word": "あさ",
            "example_kanji": "朝",
            "example_speak": "あさ",
            "example_romaji": "asa",
            "example_meaning": "asa · morning (朝)",
            "next_lesson_char": "い",
            "next_lesson_label": "Hiragana i",
            "quiz_question": "Which sound does あ make?",
            "quiz_options": [
                {"label": "A", "text": "i"},
                {"label": "B", "text": "a"},
                {"label": "C", "text": "o"},
            ],
            "answer_label": "B",
            "cap_hook": "Can you find あ hiding inside an apple?",
            "cap_story": "Memory trick: watch an ant trace the loop!",
            "cap_morph": "It says crisp \"ah\" — like in \"father\"!",
            "cap_stroke": "3 smooth strokes: across, down, then loop.",
            "cap_vocab": "Real word: あさ (asa) — morning!",
            "cap_answer": "YES! B — short, crisp \"ah\"!",
            "cap_cta": "Save this & come back for い tomorrow!",
            "cover_headline": "FIND あ IN THIS APPLE!",
            "segments": [
                {"id": "s1_hook", "scene": 1, "lang": "en", "text": "Can you spot a hidden Hiragana inside this apple?", "caption": "Find あ in this apple!", "highlight_color": "red", "pause_after": 0.25},
                {"id": "s2_story", "scene": 2, "lang": "en", "text": "Just a memory trick! Picture an ant tracing a curved loop around a round apple.", "caption": "Ant + apple loop (memory trick)", "highlight_color": "gold", "pause_after": 0.35},
                {"id": "s3_morph", "scene": 3, "lang": "en", "text": "It represents the short crisp vowel ah, like in father:", "caption": "Short crisp \"ah\" (like father)", "highlight_color": "red", "pause_after": 0.14},
                {"id": "s3_ja", "scene": 3, "lang": "ja", "text": "あ", "speak_text": "あ", "caption": "あ · a", "highlight_color": "red", "pause_after": 0.60},
                {"id": "s4_stroke", "scene": 4, "lang": "en", "text": "Three authentic strokes: across, curve down, then sweep the loop.", "caption": "Stroke order: 1 → 2 → 3", "highlight_color": "teal", "pause_after": 0.16},
                {"id": "s4_ja", "scene": 4, "lang": "ja", "text": "あ", "speak_text": "あ", "caption": "あ · a", "highlight_color": "teal", "pause_after": 0.60},
                {"id": "s5_vocab", "scene": 5, "lang": "en", "text": "Hear it in the word for morning:", "caption": "あさ (asa) · morning", "highlight_color": "gold", "pause_after": 0.14},
                {"id": "s5_ja", "scene": 5, "lang": "ja", "text": "あさ", "speak_text": "あさ", "caption": "あさ · asa", "highlight_color": "gold", "pause_after": 0.50},
                {"id": "s6_quiz", "scene": 6, "lang": "en", "text": "Quick quiz! Which sound does it make?", "caption": "Which sound is あ?", "highlight_color": "teal", "pause_after": 2.20},
                {"id": "s7_answer", "scene": 7, "lang": "en", "text": "Yes! B — short ah, like in father!", "caption": "YES! B — \"ah\"", "highlight_color": "gold", "pause_after": 0.25},
                {"id": "s7_cta", "scene": 7, "lang": "en", "text": "Save this for practice! Next lesson is Hiragana i.", "caption": "Next lesson: い", "highlight_color": "red", "pause_after": 0.45},
            ],
            "caption": "Learn Hiragana あ — One Japanese Character a Day! 🍎✨\n\nPronunciation tip: あ is a short, crisp \"ah\" (like 'a' in 'father'), NOT the flat English 'a' in 'apple'. The apple & ant loop is strictly a visual memory trick — Hiragana represents sounds, not meanings!\n\n✍️ Verified stroke order (KanjiVG): 3 strokes (across → curve down → loop).\n🌅 Real word: あさ (朝 / asa) = morning.\n📚 Historical note: evolved from the sōsho cursive form of 安.\n\nComment A, B, or C before the reveal! 🦊\n\n#LearnJapanese #Hiragana #OneCharacterADay #MochiTeaches #JapaneseForBeginners #Nihongo #StudyJapanese",
            "pinned_comment": "Quick check 🦊 Did the ant-on-an-apple loop help you remember あ? Tomorrow's lesson is い!",
            "notes": "Hiragana あ (U+3042) represents the short vowel /a/ ('ah', similar to 'a' in 'father', NOT 'apple'). No standalone meaning. Ant+apple loop is strictly a modern visual memory trick. Historical origin: sōsho cursive of 安. Verified example: あさ (朝, asa = morning). Stroke order: KanjiVG 03042.svg (CC BY-SA 3.0, © Ulrich Apel).",
            "sources": ["https://kanjivg.tagaini.net/viewer.html?kanji=あ", "https://en.wiktionary.org/wiki/あ", "https://jisho.org/word/朝"],
        },
        {
            "folder": "day_02_hiragana_i",
            "preview_id": "PREVIEW_CH002",
            "day_index": 2,
            "is_reference": False,
            "slug": "preview_ch002_hiragana_i",
            "header_pill": "HIRAGANA · DAY 2",
            "character": "い",
            "script_type": "hiragana",
            "kanjivg_code": "03044",
            "scene_kind": "hiragana_i_koi",
            "origin_badge": "MEMORY TRICK · not meaning",
            "historical_origin": "Derived from the sōsho cursive form of the kanji 以.",
            "pronunciation_note": "Short, crisp 'ee' — like 'ee' in 'see', relaxed jaw.",
            "reading_display": "i · い (sound \"ee\")",
            "hook_badge": "Two koi fish hiding い!",
            "speech_callout": "Tall fish left, small right!",
            "example_word": "いぬ",
            "example_kanji": "犬",
            "example_speak": "いぬ",
            "example_romaji": "inu",
            "example_meaning": "inu · dog (犬)",
            "next_lesson_char": "う",
            "next_lesson_label": "Hiragana u",
            "quiz_question": "Which sound does い make?",
            "quiz_options": [
                {"label": "A", "text": "e"},
                {"label": "B", "text": "u"},
                {"label": "C", "text": "i"},
            ],
            "answer_label": "C",
            "cap_hook": "Can two koi fish teach you Hiragana い?",
            "cap_story": "Memory trick: one tall koi, one smaller koi!",
            "cap_morph": "It says crisp \"ee\" — like in \"see\"!",
            "cap_stroke": "Just 2 curves: long hook left, short right.",
            "cap_vocab": "Real word: いぬ (inu) — dog!",
            "cap_answer": "YES! C — crisp \"ee\"!",
            "cap_cta": "Save this & come back for う tomorrow!",
            "cover_headline": "TWO KOI FISH = い!",
            "segments": [
                {"id": "s1_hook", "scene": 1, "lang": "en", "text": "Can two swimming koi fish help you remember Hiragana?", "caption": "Two koi fish = い!", "highlight_color": "teal", "pause_after": 0.25},
                {"id": "s2_story", "scene": 2, "lang": "en", "text": "Memory trick! A tall koi curves on the left, and a shorter koi glides on the right.", "caption": "Two koi curving side-by-side", "highlight_color": "gold", "pause_after": 0.35},
                {"id": "s3_morph", "scene": 3, "lang": "en", "text": "Together they make the crisp vowel ee, like in see:", "caption": "Crisp \"ee\" (like see)", "highlight_color": "teal", "pause_after": 0.14},
                {"id": "s3_ja", "scene": 3, "lang": "ja", "text": "い", "speak_text": "い", "caption": "い · i", "highlight_color": "teal", "pause_after": 0.60},
                {"id": "s4_stroke", "scene": 4, "lang": "en", "text": "Two gentle strokes: curve down and flick up, then sweep the right side.", "caption": "Stroke order: 1 → 2", "highlight_color": "red", "pause_after": 0.16},
                {"id": "s4_ja", "scene": 4, "lang": "ja", "text": "い", "speak_text": "い", "caption": "い · i", "highlight_color": "red", "pause_after": 0.60},
                {"id": "s5_vocab", "scene": 5, "lang": "en", "text": "You'll hear it in the word for dog:", "caption": "いぬ (inu) · dog", "highlight_color": "gold", "pause_after": 0.14},
                {"id": "s5_ja", "scene": 5, "lang": "ja", "text": "いぬ", "speak_text": "いぬ", "caption": "いぬ · inu", "highlight_color": "gold", "pause_after": 0.50},
                {"id": "s6_quiz", "scene": 6, "lang": "en", "text": "Quick quiz! Which sound does it make?", "caption": "Which sound is い?", "highlight_color": "teal", "pause_after": 2.20},
                {"id": "s7_answer", "scene": 7, "lang": "en", "text": "Yes! C — crisp ee!", "caption": "YES! C — \"ee\"", "highlight_color": "gold", "pause_after": 0.25},
                {"id": "s7_cta", "scene": 7, "lang": "en", "text": "Save this for practice and see you tomorrow for Hiragana u!", "caption": "Next lesson: う", "highlight_color": "red", "pause_after": 0.45},
            ],
            "caption": "Learn Hiragana い — One Japanese Character a Day! 🐟✨\n\nPronunciation tip: い is a short, crisp \"ee\" (like 'ee' in 'see'). The two koi fish are a visual memory trick only — Hiragana represents sounds, not meanings!\n\n✍️ Verified stroke order (KanjiVG): 2 strokes (tall left hook → shorter right curve).\n🐶 Real word: いぬ (犬 / inu) = dog.\n📚 Historical note: evolved from the sōsho cursive form of 以.\n\nComment A, B, or C before checking the reveal! 🦊\n\n#LearnJapanese #Hiragana #OneCharacterADay #MochiTeaches #JapaneseForBeginners #Nihongo #StudyJapanese",
            "pinned_comment": "Are you a dog person (いぬ) or a cat person (ねこ)? Tomorrow's lesson is う! 🦊",
            "notes": "Hiragana い (U+3044) represents the short vowel /i/ ('ee' as in 'see'). No standalone meaning. Two koi fish are strictly a visual memory trick. Historical origin: sōsho cursive of 以. Verified example: いぬ (犬, inu = dog). Stroke order: KanjiVG 03044.svg (CC BY-SA 3.0, © Ulrich Apel).",
            "sources": ["https://kanjivg.tagaini.net/viewer.html?kanji=い", "https://en.wiktionary.org/wiki/い", "https://jisho.org/word/犬"],
        },
        {
            "folder": "day_03_hiragana_u",
            "preview_id": "PREVIEW_CH003",
            "day_index": 3,
            "is_reference": False,
            "slug": "preview_ch003_hiragana_u",
            "header_pill": "HIRAGANA · DAY 3",
            "character": "う",
            "script_type": "hiragana",
            "kanjivg_code": "03046",
            "scene_kind": "hiragana_u_ear",
            "origin_badge": "MEMORY TRICK · not meaning",
            "historical_origin": "Derived from the sōsho cursive form of the kanji 宇.",
            "pronunciation_note": "Relaxed 'oo' — softer and less rounded than English 'oo' in 'boot'.",
            "reading_display": "u · う (relaxed \"oo\")",
            "hook_badge": "Looks like a tilted ear!",
            "speech_callout": "Relax your lips for う!",
            "example_word": "うみ",
            "example_kanji": "海",
            "example_speak": "うみ",
            "example_romaji": "umi",
            "example_meaning": "umi · sea (海)",
            "next_lesson_char": "え",
            "next_lesson_label": "Hiragana e",
            "quiz_question": "Which sound does う make?",
            "quiz_options": [
                {"label": "A", "text": "u"},
                {"label": "B", "text": "o"},
                {"label": "C", "text": "a"},
            ],
            "answer_label": "A",
            "cap_hook": "Wait… doesn't う look like a tilted ear?",
            "cap_story": "Memory trick: small dash + curved ear rim!",
            "cap_morph": "Relaxed \"oo\" — softer lips than English!",
            "cap_stroke": "2 strokes: little dash, then big curved hook.",
            "cap_vocab": "Real word: うみ (umi) — sea!",
            "cap_answer": "YES! A — relaxed \"oo\"!",
            "cap_cta": "Save this & come back for え tomorrow!",
            "cover_headline": "TILTED EAR = う!",
            "segments": [
                {"id": "s1_hook", "scene": 1, "lang": "en", "text": "Doesn't this Hiragana look just like a tilted ear?", "caption": "Tilted ear = う!", "highlight_color": "teal", "pause_after": 0.25},
                {"id": "s2_story", "scene": 2, "lang": "en", "text": "Memory trick! A little tick at the top, and a smooth curved ear catching sounds.", "caption": "Top tick + curved ear rim", "highlight_color": "gold", "pause_after": 0.35},
                {"id": "s3_morph", "scene": 3, "lang": "en", "text": "Keep your lips relaxed for Japanese u:", "caption": "Relaxed lips: Japanese \"u\"", "highlight_color": "teal", "pause_after": 0.14},
                {"id": "s3_ja", "scene": 3, "lang": "ja", "text": "う", "speak_text": "う", "caption": "う · u", "highlight_color": "teal", "pause_after": 0.60},
                {"id": "s4_stroke", "scene": 4, "lang": "en", "text": "Two simple strokes: short dash on top, then sweep down and curve back.", "caption": "Stroke order: 1 → 2", "highlight_color": "red", "pause_after": 0.16},
                {"id": "s4_ja", "scene": 4, "lang": "ja", "text": "う", "speak_text": "う", "caption": "う · u", "highlight_color": "red", "pause_after": 0.60},
                {"id": "s5_vocab", "scene": 5, "lang": "en", "text": "Listen for it in the word for sea:", "caption": "うみ (umi) · sea", "highlight_color": "gold", "pause_after": 0.14},
                {"id": "s5_ja", "scene": 5, "lang": "ja", "text": "うみ", "speak_text": "うみ", "caption": "うみ · umi", "highlight_color": "gold", "pause_after": 0.50},
                {"id": "s6_quiz", "scene": 6, "lang": "en", "text": "Quick quiz! Which sound does it make?", "caption": "Which sound is う?", "highlight_color": "teal", "pause_after": 2.20},
                {"id": "s7_answer", "scene": 7, "lang": "en", "text": "Yes! A — relaxed oo!", "caption": "YES! A — \"oo\"", "highlight_color": "gold", "pause_after": 0.25},
                {"id": "s7_cta", "scene": 7, "lang": "en", "text": "Save this for practice! Tomorrow we learn Hiragana e.", "caption": "Next lesson: え", "highlight_color": "red", "pause_after": 0.45},
            ],
            "caption": "Learn Hiragana う — One Japanese Character a Day! 🌊✨\n\nPronunciation tip: Japanese う (/ɯᵝ/) sounds like a softer, relaxed \"oo\" — don't push your lips tightly forward like English 'boot'! The tilted ear is a visual memory trick only.\n\n✍️ Verified stroke order (KanjiVG): 2 strokes (short top dash → wide curve).\n⛵ Real word: うみ (海 / umi) = sea.\n📚 Historical note: evolved from the sōsho cursive form of 宇.\n\nComment A, B, or C before checking the reveal! 🦊\n\n#LearnJapanese #Hiragana #OneCharacterADay #MochiTeaches #JapaneseForBeginners #Nihongo #StudyJapanese",
            "pinned_comment": "Do you love listening to ocean waves (うみ)? Tomorrow's lesson is え! 🦊",
            "notes": "Hiragana う (U+3046) represents the vowel /ɯᵝ/ (close back compressed vowel — softer, less rounded than English 'oo'). No standalone meaning. Ear image is strictly a visual memory trick. Historical origin: sōsho cursive of 宇. Verified example: うみ (海, umi = sea). Stroke order: KanjiVG 03046.svg (CC BY-SA 3.0, © Ulrich Apel).",
            "sources": ["https://kanjivg.tagaini.net/viewer.html?kanji=う", "https://en.wiktionary.org/wiki/う", "https://jisho.org/word/海"],
        },
        {
            "folder": "day_04_hiragana_e",
            "preview_id": "PREVIEW_CH004",
            "day_index": 4,
            "is_reference": False,
            "slug": "preview_ch004_hiragana_e",
            "header_pill": "HIRAGANA · DAY 4",
            "character": "え",
            "script_type": "hiragana",
            "kanjivg_code": "03048",
            "scene_kind": "hiragana_e_bird",
            "origin_badge": "MEMORY TRICK · not meaning",
            "historical_origin": "Derived from the sōsho cursive form of the kanji 衣.",
            "pronunciation_note": "Short, crisp 'eh' — like 'e' in 'bed' (no 'ey' glide).",
            "reading_display": "e · え (sound \"eh\")",
            "hook_badge": "Spot the bird taking off!",
            "speech_callout": "Watch the zigzag wing!",
            "example_word": "えき",
            "example_kanji": "駅",
            "example_speak": "えき",
            "example_romaji": "eki",
            "example_meaning": "eki · station (駅)",
            "next_lesson_char": "お",
            "next_lesson_label": "Hiragana o",
            "quiz_question": "Which is Hiragana \"e\"?",
            "quiz_options": [
                {"label": "A", "text": "う"},
                {"label": "B", "text": "え"},
                {"label": "C", "text": "い"},
            ],
            "answer_label": "B",
            "cap_hook": "Can you see a bird taking flight in え?",
            "cap_story": "Memory trick: crest tick + sweeping wing!",
            "cap_morph": "Short crisp \"eh\" — like in \"bed\"!",
            "cap_stroke": "2 strokes: top dash, then Z-curve sweep.",
            "cap_vocab": "Real word: えき (eki) — train station!",
            "cap_answer": "YES! B — Hiragana え!",
            "cap_cta": "Save this & come back for お tomorrow!",
            "cover_headline": "SWOOPING BIRD = え!",
            "segments": [
                {"id": "s1_hook", "scene": 1, "lang": "en", "text": "Can you spot a bird taking flight in this shape?", "caption": "Swooping bird = え!", "highlight_color": "red", "pause_after": 0.25},
                {"id": "s2_story", "scene": 2, "lang": "en", "text": "Memory trick! A little crest on top, and a sweeping wing that zigzags forward.", "caption": "Crest tick + zigzag wing", "highlight_color": "gold", "pause_after": 0.35},
                {"id": "s3_morph", "scene": 3, "lang": "en", "text": "It represents the crisp vowel eh, like in bed:", "caption": "Crisp \"eh\" (like bed)", "highlight_color": "red", "pause_after": 0.14},
                {"id": "s3_ja", "scene": 3, "lang": "ja", "text": "え", "speak_text": "え", "caption": "え · e", "highlight_color": "red", "pause_after": 0.60},
                {"id": "s4_stroke", "scene": 4, "lang": "en", "text": "Two smooth strokes: top tick first, then one flowing zigzag curve.", "caption": "Stroke order: 1 → 2", "highlight_color": "teal", "pause_after": 0.16},
                {"id": "s4_ja", "scene": 4, "lang": "ja", "text": "え", "speak_text": "え", "caption": "え · e", "highlight_color": "teal", "pause_after": 0.60},
                {"id": "s5_vocab", "scene": 5, "lang": "en", "text": "You'll see it at every train station:", "caption": "えき (eki) · station", "highlight_color": "gold", "pause_after": 0.14},
                {"id": "s5_ja", "scene": 5, "lang": "ja", "text": "えき", "speak_text": "えき", "caption": "えき · eki", "highlight_color": "gold", "pause_after": 0.50},
                {"id": "s6_quiz", "scene": 6, "lang": "en", "text": "Quick quiz! Which one is Hiragana eh?", "caption": "Which is Hiragana \"e\"?", "highlight_color": "teal", "pause_after": 2.20},
                {"id": "s7_answer", "scene": 7, "lang": "en", "text": "Yes! B — short crisp eh!", "caption": "YES! B — え", "highlight_color": "gold", "pause_after": 0.25},
                {"id": "s7_cta", "scene": 7, "lang": "en", "text": "Save this for practice! Tomorrow we finish the vowels with o.", "caption": "Next lesson: お", "highlight_color": "red", "pause_after": 0.45},
            ],
            "caption": "Learn Hiragana え — One Japanese Character a Day! 🚆✨\n\nPronunciation tip: え is a short, crisp \"eh\" (like 'e' in 'bed' — avoid gliding into \"ey\"!). The bird shape is a visual memory trick only.\n\n✍️ Verified stroke order (KanjiVG): 2 strokes (top dash → one continuous zigzag curve).\n🚉 Real word: えき (駅 / eki) = train station.\n📚 Historical note: evolved from the sōsho cursive form of 衣.\n\nComment A, B, or C before checking the reveal! 🦊\n\n#LearnJapanese #Hiragana #OneCharacterADay #MochiTeaches #JapaneseForBeginners #Nihongo #StudyJapanese",
            "pinned_comment": "If you ever visit Tokyo, えき (eki) is one of the FIRST signs you'll recognize! Tomorrow: お! 🦊",
            "notes": "Hiragana え (U+3048) represents the vowel /e/ ('eh' as in 'bed', monophthong with no 'ey' glide). No standalone meaning. Bird illustration is strictly a visual memory trick. Historical origin: sōsho cursive of 衣. Verified example: えき (駅, eki = train station). Stroke order: KanjiVG 03048.svg (CC BY-SA 3.0, © Ulrich Apel).",
            "sources": ["https://kanjivg.tagaini.net/viewer.html?kanji=え", "https://en.wiktionary.org/wiki/え", "https://jisho.org/word/駅"],
        },
        {
            "folder": "day_05_hiragana_o",
            "preview_id": "PREVIEW_CH005",
            "day_index": 5,
            "is_reference": False,
            "slug": "preview_ch005_hiragana_o",
            "header_pill": "HIRAGANA · DAY 5",
            "character": "お",
            "script_type": "hiragana",
            "kanjivg_code": "0304a",
            "scene_kind": "hiragana_o_golf",
            "origin_badge": "MEMORY TRICK · not meaning",
            "historical_origin": "Derived from the sōsho cursive form of the kanji 於.",
            "pronunciation_note": "Short, pure 'oh' — like 'o' in 'more', without a trailing 'w' glide.",
            "reading_display": "o · お (sound \"oh\")",
            "hook_badge": "Spot the flying golf ball!",
            "speech_callout": "The dot separates お from あ!",
            "example_word": "おに",
            "example_kanji": "鬼",
            "example_speak": "おに",
            "example_romaji": "oni",
            "example_meaning": "oni · ogre / folklore spirit (鬼)",
            "next_lesson_char": "ア",
            "next_lesson_label": "Katakana a",
            "quiz_question": "Which has the floating dot?",
            "quiz_options": [
                {"label": "A", "text": "あ"},
                {"label": "B", "text": "え"},
                {"label": "C", "text": "お"},
            ],
            "answer_label": "C",
            "cap_hook": "Spot the one detail separating お from あ!",
            "cap_story": "Memory trick: a golfer swings — fore! That ball!",
            "cap_morph": "Short pure \"oh\" — no trailing \"w\" glide!",
            "cap_stroke": "3 strokes: across, down-and-loop, floating dot.",
            "cap_vocab": "Real word: おに (oni) — folklore ogre!",
            "cap_answer": "YES! C — お has the flying dot!",
            "cap_cta": "All 5 Hiragana vowels done! Next: ア!",
            "cover_headline": "GOLF BALL DOT = お!",
            "segments": [
                {"id": "s1_hook", "scene": 1, "lang": "en", "text": "One tiny dot keeps this vowel separate from its twin!", "caption": "The dot separates お from あ!", "highlight_color": "teal", "pause_after": 0.25},
                {"id": "s2_story", "scene": 2, "lang": "en", "text": "Memory trick! A golfer swings a curved club, and a white golf ball flies off the corner.", "caption": "Golf club + flying ball dot", "highlight_color": "gold", "pause_after": 0.35},
                {"id": "s3_morph", "scene": 3, "lang": "en", "text": "It represents the short pure vowel oh:", "caption": "Short pure \"oh\"", "highlight_color": "teal", "pause_after": 0.14},
                {"id": "s3_ja", "scene": 3, "lang": "ja", "text": "お", "speak_text": "お", "caption": "お · o", "highlight_color": "teal", "pause_after": 0.60},
                {"id": "s4_stroke", "scene": 4, "lang": "en", "text": "Three strokes: across, down into the wide loop, then dot the top right.", "caption": "Stroke order: 1 → 2 → 3", "highlight_color": "red", "pause_after": 0.16},
                {"id": "s4_ja", "scene": 4, "lang": "ja", "text": "お", "speak_text": "お", "caption": "お · o", "highlight_color": "red", "pause_after": 0.60},
                {"id": "s5_vocab", "scene": 5, "lang": "en", "text": "Hear it in this classic folklore word:", "caption": "おに (oni) · ogre", "highlight_color": "gold", "pause_after": 0.14},
                {"id": "s5_ja", "scene": 5, "lang": "ja", "text": "おに", "speak_text": "おに", "caption": "おに · oni", "highlight_color": "gold", "pause_after": 0.50},
                {"id": "s6_quiz", "scene": 6, "lang": "en", "text": "Quick quiz! Which one has the floating dot?", "caption": "Which has the floating dot?", "highlight_color": "teal", "pause_after": 2.20},
                {"id": "s7_answer", "scene": 7, "lang": "en", "text": "Yes! C — remember that flying golf ball!", "caption": "YES! C — お", "highlight_color": "gold", "pause_after": 0.25},
                {"id": "s7_cta", "scene": 7, "lang": "en", "text": "You finished all five Hiragana vowels! Tomorrow we start Katakana!", "caption": "Next lesson: ア", "highlight_color": "red", "pause_after": 0.45},
            ],
            "caption": "Learn Hiragana お — You just finished all 5 Hiragana vowels (あいうえお)! ⛳🎉\n\nPronunciation tip: お is a short, pure \"oh\" (no English trailing \"w\" sound). The golfer & flying ball are a visual memory trick only — and that dot is the easiest way to tell お apart from あ!\n\n✍️ Verified stroke order (KanjiVG): 3 strokes (across → stem + loop → top-right dot).\n👹 Real word: おに (鬼 / oni) = ogre / folklore spirit.\n📚 Historical note: evolved from the sōsho cursive form of 於.\n\nComment A, B, or C before checking the reveal! 🦊\n\n#LearnJapanese #Hiragana #OneCharacterADay #MochiTeaches #JapaneseForBeginners #Nihongo #StudyJapanese",
            "pinned_comment": "Congrats on あ・い・う・え・お! 🎉 Ready to switch to sharp Katakana ア tomorrow?",
            "notes": "Hiragana お (U+304A) represents the vowel /o/ (short pure 'oh', no diphthong). No standalone meaning. Golfer+ball is strictly a visual memory trick. Historical origin: sōsho cursive of 於. Verified example: おに (鬼, oni = ogre/folklore demon). Stroke order: KanjiVG 0304a.svg (CC BY-SA 3.0, © Ulrich Apel).",
            "sources": ["https://kanjivg.tagaini.net/viewer.html?kanji=お", "https://en.wiktionary.org/wiki/お", "https://jisho.org/word/鬼"],
        },
        {
            "folder": "day_06_katakana_a",
            "preview_id": "PREVIEW_CH006",
            "day_index": 6,
            "is_reference": False,
            "slug": "preview_ch006_katakana_a",
            "header_pill": "KATAKANA · DAY 6",
            "character": "ア",
            "script_type": "katakana",
            "kanjivg_code": "030a2",
            "scene_kind": "katakana_a_axe",
            "origin_badge": "MEMORY TRICK · not meaning",
            "historical_origin": "Derived from the left radical (阝) of the kanji 阿.",
            "pronunciation_note": "Identical short crisp 'ah' sound as Hiragana あ (like 'a' in 'father').",
            "reading_display": "a · ア (same as あ!)",
            "hook_badge": "Same sound, sharper shape!",
            "speech_callout": "Curved あ = sharp ア!",
            "compare_pair": [{"char": "あ", "label": "Hiragana"}, {"char": "ア", "label": "Katakana"}],
            "example_word": "アイス",
            "example_kanji": "アイス",
            "example_speak": "あいす",
            "example_romaji": "aisu",
            "example_meaning": "aisu · ice cream",
            "next_lesson_char": "イ",
            "next_lesson_label": "Katakana i",
            "quiz_question": "Which is Katakana \"a\"?",
            "quiz_options": [
                {"label": "A", "text": "ア"},
                {"label": "B", "text": "あ"},
                {"label": "C", "text": "ウ"},
            ],
            "answer_label": "A",
            "cap_hook": "Same sound as あ — totally sharper shape!",
            "cap_story": "Memory trick: sharp axe head & curved handle!",
            "cap_morph": "Curved あ and sharp ア both say \"ah\"!",
            "cap_stroke": "Just 2 crisp strokes: angled hook, sweep down.",
            "cap_vocab": "Loanword: アイス (aisu) — ice cream!",
            "cap_answer": "YES! A — sharp Katakana ア!",
            "cap_cta": "Save this pair & come back for イ tomorrow!",
            "cover_headline": "SHARP TWIN OF あ!",
            "segments": [
                {"id": "s1_hook", "scene": 1, "lang": "en", "text": "These two look completely different, yet sound exactly the same!", "caption": "Same sound, sharper shape!", "highlight_color": "teal", "pause_after": 0.25},
                {"id": "s2_story", "scene": 2, "lang": "en", "text": "Memory trick! Picture a sharp axe blade resting on a curved wooden handle.", "caption": "Sharp axe head (memory trick)", "highlight_color": "gold", "pause_after": 0.35},
                {"id": "s3_morph", "scene": 3, "lang": "en", "text": "Meet Katakana, the crisp vowel ah:", "caption": "Same crisp \"ah\" as あ", "highlight_color": "teal", "pause_after": 0.14},
                {"id": "s3_ja", "scene": 3, "lang": "ja", "text": "ア", "speak_text": "あ", "caption": "ア · a", "highlight_color": "teal", "pause_after": 0.60},
                {"id": "s4_stroke", "scene": 4, "lang": "en", "text": "Just two crisp strokes: angled top hook, then sweep down to the left.", "caption": "Stroke order: 1 → 2", "highlight_color": "red", "pause_after": 0.16},
                {"id": "s4_ja", "scene": 4, "lang": "ja", "text": "ア", "speak_text": "あ", "caption": "ア · a", "highlight_color": "red", "pause_after": 0.60},
                {"id": "s5_vocab", "scene": 5, "lang": "en", "text": "Spot it on Japanese dessert menus:", "caption": "アイス (aisu) · ice cream", "highlight_color": "gold", "pause_after": 0.14},
                {"id": "s5_ja", "scene": 5, "lang": "ja", "text": "アイス", "speak_text": "あいす", "caption": "アイス · aisu", "highlight_color": "gold", "pause_after": 0.50},
                {"id": "s6_quiz", "scene": 6, "lang": "en", "text": "Quick quiz! Which one is Katakana ah?", "caption": "Which is Katakana \"a\"?", "highlight_color": "teal", "pause_after": 2.20},
                {"id": "s7_answer", "scene": 7, "lang": "en", "text": "Yes! A — angular Katakana!", "caption": "YES! A — ア", "highlight_color": "gold", "pause_after": 0.25},
                {"id": "s7_cta", "scene": 7, "lang": "en", "text": "Save this pair! Next lesson is Katakana i.", "caption": "Next lesson: イ", "highlight_color": "red", "pause_after": 0.45},
            ],
            "caption": "Learn Katakana ア — Same sound as Hiragana あ, sharper shape! 🍦✨\n\nKatakana is used mainly for foreign loanwords, emphasis, and sound effects — it carries sound, not standalone meaning. The axe shape is a visual memory trick only.\n\n✍️ Verified stroke order (KanjiVG): 2 crisp strokes (angled hook → downward sweep).\n🍨 Real loanword: アイス (aisu) = ice cream.\n📚 Historical note: derived from the left side (阝) of 阿.\n\nComment A, B, or C before checking the reveal! 🦊\n\n#LearnJapanese #Katakana #OneCharacterADay #MochiTeaches #JapaneseForBeginners #Nihongo #StudyJapanese",
            "pinned_comment": "What's your favorite ice cream flavor? Next up tomorrow: Katakana イ! 🦊",
            "notes": "Katakana ア (U+30A2) represents /a/, identical to Hiragana あ. No standalone meaning. Axe illustration is strictly a visual memory trick. Historical origin: left radical 阝 of 阿. Verified loanword: アイス (aisu = ice cream). Stroke order: KanjiVG 030a2.svg (CC BY-SA 3.0, © Ulrich Apel).",
            "sources": ["https://kanjivg.tagaini.net/viewer.html?kanji=ア", "https://en.wiktionary.org/wiki/ア", "https://jisho.org/word/アイス"],
        },
        {
            "folder": "day_07_katakana_i",
            "preview_id": "PREVIEW_CH007",
            "day_index": 7,
            "is_reference": False,
            "slug": "preview_ch007_katakana_i",
            "header_pill": "KATAKANA · DAY 7",
            "character": "イ",
            "script_type": "katakana",
            "kanjivg_code": "030a4",
            "scene_kind": "katakana_i_easel",
            "origin_badge": "MEMORY TRICK · not meaning",
            "historical_origin": "Derived from the left radical (亻) of the kanji 伊.",
            "pronunciation_note": "Identical short crisp 'ee' sound as Hiragana い (like 'ee' in 'see').",
            "reading_display": "i · イ (same as い!)",
            "hook_badge": "Painter's easel = イ!",
            "speech_callout": "Same sound as い!",
            "compare_pair": [{"char": "い", "label": "Hiragana"}, {"char": "イ", "label": "Katakana"}],
            "example_word": "インク",
            "example_kanji": "インク",
            "example_speak": "いんく",
            "example_romaji": "inku",
            "example_meaning": "inku · ink",
            "next_lesson_char": "ウ",
            "next_lesson_label": "Katakana u",
            "quiz_question": "Which is Katakana \"i\"?",
            "quiz_options": [
                {"label": "A", "text": "い"},
                {"label": "B", "text": "イ"},
                {"label": "C", "text": "ア"},
            ],
            "answer_label": "B",
            "cap_hook": "Same sound as い — spot the artist's easel!",
            "cap_story": "Memory trick: slanted board + vertical post!",
            "cap_morph": "Curved い and sharp イ both say \"ee\"!",
            "cap_stroke": "2 clean strokes: diagonal sweep, straight down.",
            "cap_vocab": "Loanword: インク (inku) — ink!",
            "cap_answer": "YES! B — Katakana イ!",
            "cap_cta": "Week 1 complete! Next lesson: ウ!",
            "cover_headline": "ARTIST'S EASEL = イ!",
            "segments": [
                {"id": "s1_hook", "scene": 1, "lang": "en", "text": "Same sound as Hiragana ee, shaped like an artist's easel!", "caption": "Same sound as い!", "highlight_color": "teal", "pause_after": 0.25},
                {"id": "s2_story", "scene": 2, "lang": "en", "text": "Memory trick! A slanted wooden canvas held up by one straight vertical post.", "caption": "Slanted easel + straight post", "highlight_color": "gold", "pause_after": 0.35},
                {"id": "s3_morph", "scene": 3, "lang": "en", "text": "Both Hiragana and Katakana say crisp ee:", "caption": "Same crisp \"ee\" as い", "highlight_color": "teal", "pause_after": 0.14},
                {"id": "s3_ja", "scene": 3, "lang": "ja", "text": "イ", "speak_text": "い", "caption": "イ · i", "highlight_color": "teal", "pause_after": 0.60},
                {"id": "s4_stroke", "scene": 4, "lang": "en", "text": "Two clean strokes: diagonal sweep down left, then straight vertical line.", "caption": "Stroke order: 1 → 2", "highlight_color": "red", "pause_after": 0.16},
                {"id": "s4_ja", "scene": 4, "lang": "ja", "text": "イ", "speak_text": "い", "caption": "イ · i", "highlight_color": "red", "pause_after": 0.60},
                {"id": "s5_vocab", "scene": 5, "lang": "en", "text": "A classic loanword you'll recognize immediately:", "caption": "インク (inku) · ink", "highlight_color": "gold", "pause_after": 0.14},
                {"id": "s5_ja", "scene": 5, "lang": "ja", "text": "インク", "speak_text": "いんく", "caption": "インク · inku", "highlight_color": "gold", "pause_after": 0.50},
                {"id": "s6_quiz", "scene": 6, "lang": "en", "text": "Quick quiz! Which one is Katakana ee?", "caption": "Which is Katakana \"i\"?", "highlight_color": "teal", "pause_after": 2.20},
                {"id": "s7_answer", "scene": 7, "lang": "en", "text": "Yes! B — sharp Katakana!", "caption": "YES! B — イ", "highlight_color": "gold", "pause_after": 0.25},
                {"id": "s7_cta", "scene": 7, "lang": "en", "text": "Amazing job on week one! Next lesson is Katakana u.", "caption": "Next lesson: ウ", "highlight_color": "red", "pause_after": 0.45},
            ],
            "caption": "Learn Katakana イ — Day 7 of One Japanese Character a Day! 🎨✨\n\nSame crisp \"ee\" sound as Hiragana い — the artist's easel is a visual memory trick only! (Katakana represents sounds, not meanings.)\n\n✍️ Verified stroke order (KanjiVG): 2 strokes (diagonal left sweep → straight vertical stem).\n🖋️ Real loanword: インク (inku) = ink.\n📚 Historical note: derived from the left side (亻) of 伊.\n\nComment A, B, or C before checking the reveal! 🦊\n\n#LearnJapanese #Katakana #OneCharacterADay #MochiTeaches #JapaneseForBeginners #Nihongo #StudyJapanese",
            "pinned_comment": "You made it through Week 1 (あ・い・う・え・お・ア・イ)! Which one stuck in your memory best? 🦊",
            "notes": "Katakana イ (U+30A4) represents /i/, identical to Hiragana い. No standalone meaning. Artist's easel is strictly a visual memory trick. Historical origin: left radical 亻 of 伊. Verified loanword: インク (inku = ink). Stroke order: KanjiVG 030a4.svg (CC BY-SA 3.0, © Ulrich Apel).",
            "sources": ["https://kanjivg.tagaini.net/viewer.html?kanji=イ", "https://en.wiktionary.org/wiki/イ", "https://jisho.org/word/インク"],
        },
        {
            "folder": "kanji_reference_yama",
            "preview_id": "REF_KANJI_YAMA",
            "day_index": 0,
            "is_reference": True,
            "slug": "ref_kanji_yama",
            "header_pill": "KANJI · JLPT N5",
            "character": "山",
            "script_type": "kanji",
            "kanjivg_code": "05c71",
            "scene_kind": "kanji_yama_mountain",
            "origin_badge": "TRUE PICTOGRAPH (象形文字)",
            "historical_origin": "Verified ancient pictograph (象形文字) depicting three mountain peaks.",
            "pronunciation_note": "Kun'yomi standalone: やま (yama). On'yomi in compounds: サン (san, e.g. 富士山).",
            "reading_display": "やま · yama (mountain)",
            "hook_badge": "3 peaks → 1 kanji!",
            "speech_callout": "Tall center peak FIRST!",
            "compound_note": "Alone: やま (kun) · In compounds: さん (on)",
            "example_word": "富士山",
            "example_kanji": "富士山",
            "example_speak": "ふじさん",
            "example_romaji": "Fujisan",
            "example_meaning": "Fujisan · Mount Fuji",
            "next_lesson_char": "川",
            "next_lesson_label": "Kanji kawa (river)",
            "quiz_question": "What does 山 mean?",
            "quiz_options": [
                {"label": "A", "text": "Mountain"},
                {"label": "B", "text": "River"},
                {"label": "C", "text": "Tree"},
            ],
            "answer_label": "A",
            "cap_hook": "Can three mountain peaks become a kanji?",
            "cap_story": "True pictograph: watch the peaks turn gold!",
            "cap_morph": "Three peaks simplify into 山 (mountain)!",
            "cap_stroke": "Tall CENTER stroke FIRST — then left, right.",
            "cap_vocab": "富士山 (Fujisan) — readings shift in compounds!",
            "cap_answer": "YES! A — Mountain!",
            "cap_cta": "Save this & watch 川 (river) next!",
            "cover_headline": "3 PEAKS = MOUNTAIN!",
            "segments": [
                {"id": "s1_hook", "scene": 1, "lang": "en", "text": "Can three mountain peaks become a single kanji?", "caption": "3 peaks → 1 kanji!", "highlight_color": "teal", "pause_after": 0.25},
                {"id": "s2_story", "scene": 2, "lang": "en", "text": "This one is a real ancient pictograph of three peaks rising at sunrise.", "caption": "True pictograph (象形文字)", "highlight_color": "gold", "pause_after": 0.35},
                {"id": "s3_morph", "scene": 3, "lang": "en", "text": "Alone, it means mountain and reads:", "caption": "山 = mountain (やま)", "highlight_color": "teal", "pause_after": 0.14},
                {"id": "s3_ja", "scene": 3, "lang": "ja", "text": "山", "speak_text": "やま", "caption": "山 · yama", "highlight_color": "teal", "pause_after": 0.60},
                {"id": "s4_stroke", "scene": 4, "lang": "en", "text": "Draw the tall center peak first, then left and base, then right.", "caption": "Center peak FIRST: 1 → 2 → 3", "highlight_color": "red", "pause_after": 0.16},
                {"id": "s4_ja", "scene": 4, "lang": "ja", "text": "山", "speak_text": "やま", "caption": "山 · yama", "highlight_color": "red", "pause_after": 0.60},
                {"id": "s5_vocab", "scene": 5, "lang": "en", "text": "Inside compounds like Mount Fuji, its reading shifts to san:", "caption": "富士山 · Fujisan (compound!)", "highlight_color": "gold", "pause_after": 0.14},
                {"id": "s5_ja", "scene": 5, "lang": "ja", "text": "富士山", "speak_text": "ふじさん", "caption": "富士山 · ふじさん", "highlight_color": "gold", "pause_after": 0.50},
                {"id": "s6_quiz", "scene": 6, "lang": "en", "text": "Quick quiz! What does this kanji mean?", "caption": "What does 山 mean?", "highlight_color": "teal", "pause_after": 2.20},
                {"id": "s7_answer", "scene": 7, "lang": "en", "text": "Yes! A — mountain!", "caption": "YES! A — Mountain", "highlight_color": "gold", "pause_after": 0.25},
                {"id": "s7_cta", "scene": 7, "lang": "en", "text": "Save this for practice! Next nature kanji is river.", "caption": "Next lesson: 川 (river)", "highlight_color": "red", "pause_after": 0.45},
            ],
            "caption": "Remember 山 in 20 Seconds — True Kanji Pictograph! ⛰️✨\n\nUnlike Hiragana and Katakana (sounds only), Kanji carry meaning — and 山 is a verified ancient pictograph (象形文字) of three mountain peaks.\n\n🗣️ Reading tip: Alone, 山 uses native kun'yomi やま (yama). Inside multi-kanji compounds like 富士山 (ふじさん / Mount Fuji), kanji often shift to their Chinese-origin on'yomi — here, サン (san)!\n✍️ Verified stroke order (KanjiVG): tall CENTER stroke first, then left+bottom, then right.\n\nComment A, B, or C before checking the reveal! 🦊\n\n#LearnJapanese #Kanji #JLPTN5 #OneCharacterADay #MochiTeaches #JapaneseForBeginners #Nihongo",
            "pinned_comment": "Fun fact 🦊 Most learners draw the LEFT line of 山 first — did you know the tall CENTER stroke comes first?",
            "notes": "Kanji 山 (U+5C71, JLPT N5, Grade 1 Jōyō kanji) is a verified historical pictograph (象形文字) of three mountain peaks. Kun'yomi standalone: やま (yama = mountain). On'yomi in compounds: サン (san, e.g., 富士山 Fujisan = Mount Fuji) — readings shift depending on whether the kanji stands alone or inside a Sino-Japanese compound. Stroke order: KanjiVG 05c71.svg (CC BY-SA 3.0, © Ulrich Apel).",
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
        tail = ((proc.stderr or "").strip() or (proc.stdout or "").strip())[-700:]
        raise RuntimeError(f"{script} failed ({proc.returncode}): {tail}")


def _remux_faststart(src_mp4: Path, dst_mp4: Path, env: dict[str, str]) -> None:
    ff = shutil.which("ffmpeg", path=env.get("PATH"))
    if not ff:
        shutil.copy2(src_mp4, dst_mp4)
        return
    proc = subprocess.run(
        [ff, "-y", "-i", str(src_mp4), "-c", "copy", "-movflags", "+faststart", str(dst_mp4), "-loglevel", "error"],
        env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, check=False,
    )
    if proc.returncode != 0 or not dst_mp4.is_file():
        shutil.copy2(src_mp4, dst_mp4)


def _check_batch_scripts_clean(specs: list[dict[str, Any]]) -> None:
    from bilingual_tts import contains_japanese, scan_transcript_for_tts_artifacts
    for sp in specs:
        for seg in sp["segments"]:
            if seg["lang"] == "en":
                if contains_japanese(seg["text"]):
                    raise ValueError(f"JP leak inside EN segment {sp['slug']}:{seg['id']} -> {seg['text']!r}")
                hits = scan_transcript_for_tts_artifacts(seg["text"])
                if hits:
                    raise ValueError(f"Forbidden TTS artifact phrasing in {sp['slug']}:{seg['id']} -> {hits}")


def generate_single_v2_reel(spec: dict[str, Any], batch_dir: Path, *, resume: bool = True) -> dict[str, Any]:
    """Generate one complete upgraded v2 Reel inside `batch_dir/<folder>/`."""
    ep_dir = batch_dir / spec["folder"]
    mf_path = ep_dir / "preview_manifest.json"
    mp4_path = ep_dir / "upload_ready.mp4"
    if resume and mf_path.is_file() and mp4_path.is_file() and mp4_path.stat().st_size > 100_000:
        existing = load_json_safe(mf_path)
        if existing.get("status") == "completed":
            print(f"[Resume] Skipping completed {spec['folder']} ({spec['character']})", flush=True)
            return existing

    t0 = time.time()
    stage = "init"
    try:
        comp_dir = ep_dir / "composition"
        comp_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(STUDIO_ROOT / "components" / "mascot" / "mochi.js", comp_dir / "mochi.js")
        for name in ("gsap.min.js", "hyperframes.json"):
            shutil.copy2(REF_COMPOSITION_DIR / name, comp_dir / name)
        if not (comp_dir / "fonts").exists():
            shutil.copytree(STUDIO_ROOT / "assets" / "fonts", comp_dir / "fonts")

        stroke_data = parse_kanjivg_strokes(spec["kanjivg_code"], allow_fetch=False)

        lesson_obj = {
            "preview_id": spec["preview_id"],
            "character": spec["character"],
            "script_type": spec["script_type"],
            "reading": spec["reading_display"],
            "meaning_when_applicable": "mountain" if spec["script_type"] == "kanji" else None,
            "stroke_count": stroke_data["stroke_count"],
            "stroke_source": stroke_data["source"],
            "origin_badge": spec["origin_badge"],
            "historical_origin": spec["historical_origin"],
            "pronunciation_note": spec["pronunciation_note"],
            "example_word": spec["example_word"],
            "example_kanji": spec["example_kanji"],
            "example_romaji": spec["example_romaji"],
            "example_meaning": spec["example_meaning"],
            "next_lesson": {"character": spec["next_lesson_char"], "label": spec["next_lesson_label"]},
            "characters": [c for c in (spec["character"], spec.get("example_kanji") or "") if c],
            "readings": [r for c, r in ((spec["character"], spec["segments"][3]["speak_text"]), (spec.get("example_kanji") or "", spec["example_speak"])) if c],
            "romaji": [spec["reading_display"], spec["example_romaji"]],
            "meanings": ["mountain" if spec["script_type"] == "kanji" else f"sound {spec['reading_display']}", spec["example_meaning"]],
        }
        ep_data = {
            "episode_id": spec["preview_id"],
            "slug": spec["slug"],
            "series_id": "character_daily",
            "brand": "MochiTeaches",
            "handle": "@mochiteaches",
            "series": f"One Japanese Character a Day ({spec['header_pill']})",
            "title": f"{spec['header_pill']}: {spec['character']}",
            "duration_target": 26.0,
            "lesson": lesson_obj,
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
                "pause_seconds": 2.20,
            },
            "cover": {
                "headline": spec["cover_headline"],
                "sub": spec["reading_display"],
                "cover_time_s": 8.8,
                "banner_bottom": 495,
                "output_png": "cover.png",
                "clean_png": f"thumbnail_clean_{spec['slug']}.png",
            },
            "instagram": {
                "caption": spec["caption"],
                "pinned_comment": spec["pinned_comment"],
            },
        }
        atomic_write_json(ep_dir / "episode.json", ep_data, stamp_updated=False)
        atomic_write_json(ep_dir / "lesson.json", lesson_obj, stamp_updated=False)
        atomic_write_json(ep_dir / "script.json", {"segments": spec["segments"], "captions": {k: spec[k] for k in spec if k.startswith("cap_")}}, stamp_updated=False)
        atomic_write_json(ep_dir / "source_references.json", {
            "character": spec["character"],
            "kanjivg_source": f"KanjiVG {spec['kanjivg_code']}.svg (CC BY-SA 3.0, © Ulrich Apel)",
            "attribution_required": True,
            "urls": spec["sources"],
            "historical_origin_note": spec["historical_origin"],
            "mnemonic_disclaimer": "Visual story is a modern memory trick, not the historical etymology." if spec["script_type"] != "kanji" else "Verified ancient pictograph (象形文字).",
        }, stamp_updated=False)
        notes_md = (
            f"# Educational Notes — {spec['header_pill']}: {spec['character']}\n\n"
            f"- **Preview ID:** `{spec['preview_id']}` *(does NOT consume real CHxxx)*\n"
            f"- **Script Type:** `{spec['script_type']}`\n"
            f"- **Origin / Mnemonic Label:** `{spec['origin_badge']}`\n"
            f"- **Pronunciation Guidance:** {spec['pronunciation_note']}\n"
            f"- **Historical Origin:** {spec['historical_origin']}\n"
            f"- **Example Word:** {spec['example_word']} ({spec['example_meaning']})\n"
            f"- **Stroke Count / Source:** `{stroke_data['stroke_count']}` strokes — KanjiVG `{spec['kanjivg_code']}.svg` (CC BY-SA 3.0, © Ulrich Apel)\n"
            f"- **Next Lesson Preview:** {spec['next_lesson_char']} ({spec['next_lesson_label']})\n\n"
            f"## Verification Notes\n{spec['notes']}\n\n"
            f"## Sources\n" + "\n".join(f"- {u}" for u in spec["sources"]) + "\n"
        )
        (ep_dir / "educational_notes.md").write_text(notes_md, encoding="utf-8")

        env = _ensure_ffmpeg_env()

        stage = "audio_tts"
        _run_py("generate_audio.py", [str(ep_dir)], env, timeout=240)
        _run_py("generate_captions.py", [str(ep_dir)], env, timeout=60)
        audio_mf = load_json_safe(ep_dir / "audio" / "segments_manifest.json")

        stage = "compose_html"
        comp_html = render_character_composition_v2(spec, audio_mf)
        (comp_dir / "index.html").write_text(comp_html, encoding="utf-8")

        stage = "overflow_check"
        overflow_issues = validate_html_overflow(
            comp_html, 1080, 1920,
            selectors=[".cap", ".quiz-card"],
            pre_measure_js='document.querySelectorAll(".cap,.scene,#quiz-wrap").forEach((n)=>{n.style.opacity="1";n.style.visibility="visible";});',
        )
        atomic_write_json(ep_dir / "visual_overflow_report.json", {"issues": overflow_issues, "passed": len(overflow_issues) == 0}, stamp_updated=False)

        stage = "render_video"
        _run_py("validate_episode.py", [str(ep_dir)], env, timeout=60)
        _run_py("render_episode.py", [str(ep_dir), "--quality", "looks", "--fps", "30"], env, timeout=420)

        stage = "faststart_and_cover"
        raw_mp4 = ep_dir / "output" / f"{spec['slug']}_final.mp4"
        _remux_faststart(raw_mp4, ep_dir / "upload_ready.mp4", env)
        # Keep output/ MP4 identical to upload_ready.mp4 so Audio QC SHA-256 matches!
        shutil.copy2(ep_dir / "upload_ready.mp4", raw_mp4)
        render_cover_png_chrome(spec, ep_dir / "cover.png", comp_dir)
        (ep_dir / "caption.txt").write_text(spec["caption"] + "\n", encoding="utf-8")
        (ep_dir / "pinned_comment.txt").write_text(spec["pinned_comment"] + "\n", encoding="utf-8")

        stage = "audio_qc"
        _run_py("character_quality_check.py", [str(ep_dir)], env, timeout=150)

        for p_name in ("contact_sheet.png", "safe_zone_check.png", "audio_qc_report.json", "qc_report.json"):
            src = ep_dir / "preview" / p_name
            if src.is_file():
                shutil.copy2(src, ep_dir / p_name)

        qc = load_json_safe(ep_dir / "qc_report.json")
        aqc = load_json_safe(ep_dir / "audio_qc_report.json")
        elapsed = round(time.time() - t0, 1)
        human_rev = bool(aqc.get("human_review_required"))
        manifest = {
            "schema_version": "2.0",
            "status": "completed",
            "preview_id": spec["preview_id"],
            "folder": spec["folder"],
            "day_index": spec["day_index"],
            "is_reference": spec["is_reference"],
            "character": spec["character"],
            "script_type": spec["script_type"],
            "header_pill": spec["header_pill"],
            "reading_display": spec["reading_display"],
            "example_word": spec["example_word"],
            "example_meaning": spec["example_meaning"],
            "stroke_count": stroke_data["stroke_count"],
            "next_lesson": f"{spec['next_lesson_char']} ({spec['next_lesson_label']})",
            "quiz_answer": spec["answer_label"],
            "render_elapsed_s": elapsed,
            "duration_s": qc.get("duration_s"),
            "size_mb": round((ep_dir / "upload_ready.mp4").stat().st_size / (1024 * 1024), 2),
            "mp4_sha256": sha256_file(ep_dir / "upload_ready.mp4"),
            "loudness_lufs": (qc.get("loudness") or {}).get("integrated_lufs"),
            "true_peak_dbfs": (qc.get("loudness") or {}).get("true_peak_dbfs"),
            "video_qc_passed": bool(qc.get("all_passed")),
            "audio_qc_passed": bool(aqc.get("passed")),
            "overflow_issues": len(overflow_issues),
            "human_review_required": human_rev,
            "human_review_flags": aqc.get("human_review_flags", []),
            # Phase 4 hard rule: unresolved human-review flag blocks auto-publishing eligibility!
            "eligible_for_auto_publish": bool(qc.get("all_passed") and aqc.get("passed") and not human_rev and len(overflow_issues) == 0),
            "production_enabled": False,
            "generated_at_ist": now_ist().isoformat(timespec="seconds"),
        }
        atomic_write_json(mf_path, manifest, stamp_updated=False)
        return manifest
    except Exception as exc:
        err = {
            "status": "failed",
            "preview_id": spec["preview_id"],
            "folder": spec["folder"],
            "character": spec["character"],
            "failed_stage": stage,
            "error": f"{type(exc).__name__}: {exc}",
            "traceback": traceback.format_exc()[-2500:],
            "elapsed_s": round(time.time() - t0, 1),
        }
        ep_dir.mkdir(parents=True, exist_ok=True)
        atomic_write_json(mf_path, err, stamp_updated=False)
        return err


def build_batch_preview_assets(batch_dir: Path, results: list[dict[str, Any]]) -> None:
    """Create week_contact_sheet.jpg, week_preview.html, batch_summary.json, and quality_report.md."""
    # 1. week_contact_sheet.jpg (4x2 grid of covers)
    covers = []
    for r in results:
        cp = batch_dir / r["folder"] / "cover.png"
        if cp.is_file():
            covers.append((r, Image.open(cp).convert("RGB").resize((360, 640), Image.Resampling.LANCZOS)))
    if covers:
        cols, rows = 4, (len(covers) + 3) // 4
        pad = 24
        sheet = Image.new("RGB", (cols * 360 + (cols + 1) * pad, rows * 680 + (rows + 1) * pad), (245, 239, 224))
        draw = ImageDraw.Draw(sheet)
        try:
            font = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 22)
        except Exception:
            font = ImageFont.load_default()
        for idx, (r, im) in enumerate(covers):
            col, row = idx % cols, idx // cols
            x = pad + col * (360 + pad)
            y = pad + row * (680 + pad)
            sheet.paste(im, (x, y))
            lbl = f"{r.get('preview_id','')} · {'PASS' if r.get('video_qc_passed') and r.get('audio_qc_passed') else 'CHECK'}"
            draw.text((x + 6, y + 646), lbl, fill=(45, 41, 38), font=font)
        sheet.save(batch_dir / "week_contact_sheet.jpg", "JPEG", quality=92, optimize=True)

    # 2. Local playable week_preview.html
    cards_html = []
    for r in results:
        fld = r["folder"]
        cap_p = batch_dir / fld / "caption.txt"
        cap_txt = html.escape(cap_p.read_text(encoding="utf-8")) if cap_p.is_file() else ""
        flags = r.get("human_review_flags") or []
        flag_html = f'<div class="warn">Ear check needed: {html.escape("; ".join(flags))}</div>' if flags else '<div class="ok">All Japanese segments auto-verified!</div>'
        badge_cls = "pass" if r.get("status") == "completed" and r.get("video_qc_passed") and r.get("audio_qc_passed") else "fail"
        cards_html.append(f"""
        <section class="card">
          <div class="card-head">
            <div>
              <span class="pill">{html.escape(str(r.get('header_pill') or fld))}</span>
              <h2>{html.escape(str(r.get('character', '')))} — {html.escape(str(r.get('reading_display', '')))}</h2>
              <div class="meta">{html.escape(str(r.get('preview_id')))} · {r.get('stroke_count','?')} strokes · {r.get('duration_s','?')}s · {r.get('size_mb','?')} MB · {r.get('loudness_lufs','?')} LUFS · Quiz: {html.escape(str(r.get('quiz_answer','?')))} · Next: {html.escape(str(r.get('next_lesson','?')))}</div>
            </div>
            <span class="status {badge_cls}">{'QC PASS' if badge_cls == 'pass' else 'NEEDS CHECK'}</span>
          </div>
          <div class="media-grid">
            <div><div class="lbl">Playable Reel</div><video controls preload="metadata" poster="{fld}/cover.png"><source src="{fld}/upload_ready.mp4" type="video/mp4"></video></div>
            <div><div class="lbl">Cover PNG</div><img src="{fld}/cover.png" alt="Cover"></div>
            <div><div class="lbl">Contact Sheet</div><a href="{fld}/contact_sheet.png" target="_blank"><img src="{fld}/contact_sheet.png" alt="Contact sheet"></a></div>
          </div>
          {flag_html}
          <details><summary>Caption &amp; Sources</summary><pre>{cap_txt}</pre><div class="links"><a href="{fld}/educational_notes.md" target="_blank">educational_notes.md</a> · <a href="{fld}/audio_qc_report.json" target="_blank">audio_qc_report.json</a> · <a href="{fld}/safe_zone_check.png" target="_blank">safe_zone_check.png</a></div></details>
        </section>""")

    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>MochiTeaches — Week 1 Character-Daily Review Batch (v2)</title>
<style>
  body {{ font-family: system-ui, -apple-system, Segoe UI, sans-serif; background:#f5efe0; color:#2d2926; margin:0; padding:24px; }}
  header {{ max-width:1280px; margin:0 auto 24px; background:#fff9ef; border:3px solid #2d2926; border-radius:20px; padding:20px 26px; }}
  header h1 {{ margin:0 0 6px; font-size:26px; }}
  .sub {{ color:#526273; font-size:14px; }}
  .wrap {{ max-width:1280px; margin:0 auto; display:grid; gap:22px; }}
  .card {{ background:#fff9ef; border:3px solid #2d2926; border-radius:20px; padding:18px 22px; }}
  .card-head {{ display:flex; justify-content:space-between; align-items:flex-start; gap:14px; margin-bottom:14px; }}
  .card-head h2 {{ margin:6px 0 4px; font-size:22px; }}
  .pill {{ display:inline-block; background:#25374a; color:#fff9ef; font-size:12px; font-weight:700; padding:4px 10px; border-radius:999px; }}
  .meta {{ font-size:13px; color:#526273; }}
  .status {{ font-size:12px; font-weight:800; padding:6px 12px; border-radius:999px; border:2px solid #2d2926; white-space:nowrap; }}
  .status.pass {{ background:#d8ecd2; color:#254d1d; }} .status.fail {{ background:#f8d4cf; color:#7a1f16; }}
  .media-grid {{ display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:14px; }}
  video, img {{ width:100%; max-height:540px; object-fit:contain; background:#efe6d4; border-radius:14px; border:2px solid #2d2926; }}
  .lbl {{ font-size:12px; font-weight:700; color:#526273; margin-bottom:4px; }}
  .ok {{ margin-top:10px; font-size:13px; color:#254d1d; font-weight:600; }}
  .warn {{ margin-top:10px; font-size:13px; color:#8b4a00; background:#fff1cc; border:2px solid #e9b949; border-radius:10px; padding:8px 12px; }}
  details {{ margin-top:12px; }} summary {{ cursor:pointer; font-weight:700; font-size:13px; }}
  pre {{ white-space:pre-wrap; font-family:inherit; background:#f7f1e3; padding:12px; border-radius:10px; font-size:13px; }}
  .links {{ font-size:13px; margin-top:6px; }}
  @media (max-width:900px) {{ .media-grid {{ grid-template-columns:1fr; }} }}
</style>
</head>
<body>
  <header>
    <h1>MochiTeaches — Week 1 Character-Daily Review Batch (v2)</h1>
    <div class="sub">Isolated Preview ONLY · <strong>character_series.enabled = false</strong> · Zero CHxxx numbers consumed · Zero live publishing executed · Includes Kanji 山 quality reference at bottom.</div>
  </header>
  <main class="wrap">{"".join(cards_html)}</main>
</body>
</html>"""
    (batch_dir / "week_preview.html").write_text(page, encoding="utf-8")

    # 3. batch_summary.json & quality_report.md
    ok_count = sum(1 for r in results if r.get("status") == "completed" and r.get("video_qc_passed") and r.get("audio_qc_passed"))
    hr_count = sum(1 for r in results if r.get("human_review_required"))
    summary = {
        "schema_version": "2.0",
        "batch_id": batch_dir.name,
        "generated_at_ist": now_ist().isoformat(timespec="seconds"),
        "production_enabled": False,
        "ch_numbers_consumed": 0,
        "total_reels": len(results),
        "qc_passed_count": ok_count,
        "human_review_flagged_count": hr_count,
        "total_render_seconds": round(sum(float(r.get("render_elapsed_s") or 0) for r in results), 1),
        "reels": results,
    }
    atomic_write_json(batch_dir / "batch_summary.json", summary, stamp_updated=False)

    lines = [
        f"# Week 1 Character-Daily Review Batch (v2) — Quality Report",
        "",
        f"- **Generated:** `{summary['generated_at_ist']}` (`Asia/Kolkata`)",
        f"- **Production Flag:** `character_series.enabled = false` *(isolated preview only)*",
        f"- **CHxxx Numbers Consumed:** `0` *(uses `PREVIEW_CH001`–`PREVIEW_CH007` + `REF_KANJI_YAMA`)*",
        f"- **QC Passed:** `{ok_count} / {len(results)}`",
        f"- **Human Ear-Check Flags:** `{hr_count}` *(flagged items have `eligible_for_auto_publish: false`)*",
        f"- **Total Render Time:** `{summary['total_render_seconds']}s`",
        "",
        "| ID | Char | Script | Duration | Size | Loudness | Video QC | Audio QC | Overflow | Ear Check | Auto-Publish Eligible |",
        "| :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in results:
        lines.append(
            f"| `{r.get('preview_id')}` | {r.get('character')} | {r.get('script_type')} | "
            f"{r.get('duration_s','?')}s | {r.get('size_mb','?')} MB | {r.get('loudness_lufs','?')} LUFS | "
            f"{'PASS' if r.get('video_qc_passed') else 'FAIL'} | {'PASS' if r.get('audio_qc_passed') else 'FAIL'} | "
            f"{r.get('overflow_issues','?')} | {'YES' if r.get('human_review_required') else 'no'} | "
            f"{'yes' if r.get('eligible_for_auto_publish') else 'NO'} |"
        )
    (batch_dir / "quality_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description="MochiTeaches Character Curriculum Engine v2 (Isolated Review Batch)")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--batch-dir", default=str(BATCH_DIR_DEFAULT))
    ap.add_argument("--only", action="append", default=[], help="Render only specific folder name(s)")
    ap.add_argument("--no-resume", action="store_true")
    ap.add_argument("--rebuild-preview-only", action="store_true")
    args = ap.parse_args()

    root = Path(args.root).resolve()
    batch_dir = Path(args.batch_dir).resolve()
    batch_dir.mkdir(parents=True, exist_ok=True)
    specs = get_week01_v2_specs()
    _check_batch_scripts_clean(specs)

    if args.rebuild_preview_only:
        results = [load_json_safe(batch_dir / s["folder"] / "preview_manifest.json", {"folder": s["folder"], "status": "missing"}) for s in specs]
        build_batch_preview_assets(batch_dir, results)
        print(json.dumps({"ok": True, "rebuilt_preview": True, "count": len(results)}, indent=2))
        return

    targets = [s for s in specs if not args.only or s["folder"] in args.only]
    results = []
    with process_lock(root, "character_v2_review_batch"):
        for sp in targets:
            print(f"[Week01 v2] Rendering {sp['folder']} ({sp['character']})...", flush=True)
            res = generate_single_v2_reel(sp, batch_dir, resume=not args.no_resume)
            print(f"  -> {res.get('status')} dur={res.get('duration_s')}s lufs={res.get('loudness_lufs')} audio_ok={res.get('audio_qc_passed')} ear_flag={res.get('human_review_required')} ({res.get('render_elapsed_s', res.get('elapsed_s'))}s)", flush=True)
            results.append(res)

    all_results = [load_json_safe(batch_dir / s["folder"] / "preview_manifest.json", {"folder": s["folder"], "status": "missing"}) for s in specs]
    build_batch_preview_assets(batch_dir, all_results)
    print(json.dumps({"ok": True, "batch_dir": str(batch_dir), "rendered": len(results), "summary_count": len(all_results)}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
