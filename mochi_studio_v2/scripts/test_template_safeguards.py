#!/usr/bin/env python3
"""Regression tests for permanent visual layout, Japanese wrapping, readable label,
research length constraint, HTML overflow detection, and consecutive-day Story dedup."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from auto_daily_generator import (
    _build_episode_json,
    _render_composition_html,
    pick_story_review_target,
    validate_research_brief,
)
from social_renderer import (
    fit_jp_font_size,
    fit_latin_font_size,
    format_register_label,
    jp_visual_units,
    jp_wrap_style,
    shorten_quiz_answer_caption,
    shorten_text,
    validate_html_overflow,
)

EP007_BRIEF_PATH = Path(__file__).resolve().parent.parent.parent / "daily_content" / "research_briefs" / "2026-12-24.json"


class TestTemplateSafeguards(unittest.TestCase):
    def test_format_register_label_eliminates_snake_case(self):
        self.assertEqual(format_register_label("polite_humble"), "Polite & humble")
        self.assertEqual(format_register_label("casual_polite"), "Casual & polite")
        self.assertEqual(format_register_label("standard_polite"), "Standard polite")
        self.assertEqual(format_register_label("very_polite_form"), "Very polite form")
        self.assertEqual(format_register_label("Polite & casual"), "Polite & casual")
        self.assertNotIn("_", format_register_label("polite_humble"))
        self.assertEqual(format_register_label("Register: polite_humble"), "Register: Polite & humble")

    def test_jp_font_sizing_and_wrap_prevent_mid_word_breaks(self):
        words = ["木", "明", "花火", "休む", "すみません", "大丈夫です", "いただきます", "ごちそうさまでした"]
        for w in words:
            with self.subTest(word=w):
                fs = fit_jp_font_size(w, base_px=200, max_width_px=680, min_px=42)
                est_w = jp_visual_units(w) * fs * 1.04
                self.assertLessEqual(est_w, 680 + 2, f"{w} estimated width {est_w} exceeds 680 at {fs}px")
                wrap = jp_wrap_style(w)
                self.assertIn("word-break: keep-all", wrap)
                if jp_visual_units(w) <= 8.0:
                    self.assertIn("white-space: nowrap", wrap)

    def test_shorten_quiz_answer_caption_uses_option_on_long_prose(self):
        long_ans = (
            "B! Placing an item on or above your head showed deep respect when receiving "
            "from a superior—and later evolved into humbly receiving food."
        )
        opts = [
            {"label": "A", "text": "To cook quickly"},
            {"label": "B", "text": "To place on one's head"},
            {"label": "C", "text": "To share with friends"},
        ]
        short = shorten_quiz_answer_caption("B", long_ans, opts, max_chars=42)
        self.assertEqual(short, "B! To place on one's head")
        self.assertLessEqual(len(short), 42)
        # Concise answers pass through verbatim
        self.assertEqual(shorten_quiz_answer_caption("B", "B! No thanks", opts, max_chars=42), "B! No thanks")

    def test_shorten_text_splits_on_clause_boundary(self):
        raw = "I humbly receive (this meal); thank you for the meal; let's eat"
        self.assertEqual(shorten_text(raw, max_chars=52), "I humbly receive (this meal)")

    def test_fit_latin_font_size_shrinks_long_lines(self):
        short_fs = fit_latin_font_size("Hello!", base_px=48, max_width_px=800, max_lines=2, min_px=28)
        long_fs = fit_latin_font_size("A" * 160, base_px=48, max_width_px=800, max_lines=2, min_px=28)
        self.assertEqual(short_fs, 48)
        self.assertLess(long_fs, short_fs)
        self.assertGreaterEqual(long_fs, 28)

    def test_ep007_brief_builds_clean_caption_and_bounded_html(self):
        if not EP007_BRIEF_PATH.is_file():
            self.skipTest("EP007 brief missing")
        brief = json.loads(EP007_BRIEF_PATH.read_text(encoding="utf-8"))
        tmp = Path(tempfile.mkdtemp(prefix="mochi_brief_val_"))
        try:
            (tmp / "episode_history.json").write_text(json.dumps({"episodes": []}), encoding="utf-8")
            ok, msg, lesson = validate_research_brief(brief, tmp)
            self.assertTrue(ok, msg)
            assert lesson is not None
            self.assertEqual(lesson["register_label"], "Polite & humble")

            ep_data = _build_episode_json(7, "ep007_itadakimasu_before_eating", lesson)
            self.assertNotIn("polite_humble", ep_data["instagram"]["caption"])
            self.assertIn("Polite & humble", ep_data["instagram"]["caption"])
            s6 = next(s for s in ep_data["segments"] if s["id"] == "s6_en")
            self.assertNotIn("superior", s6["caption"])
            self.assertIn("B! To place on one's head", s6["caption"])

            # Fake segment spans matching EP007 structure
            fake_mf = {
                "total_duration": 34.6,
                "segments": [
                    {"id": sid, "start": i * 3.0, "end": (i + 1) * 3.0 - 0.1, "duration": 2.9}
                    for i, sid in enumerate(["s1_hook", "s1_ja", "s2_en", "s2_ja", "s3_en", "s3_ja", "s4_en", "s5_quiz", "s6_en", "s6_cta"])
                ],
            }
            comp_html = _render_composition_html(ep_data, lesson, fake_mf)
            self.assertIn("overflow:hidden;", comp_html)
            self.assertIn("B! To place on one&#x27;s head", comp_html)
            self.assertNotIn("showing deep respect", comp_html)
            self.assertNotIn("font-size:64px;", comp_html)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_validate_research_brief_rejects_excessive_option_or_answer_length(self):
        if not EP007_BRIEF_PATH.is_file():
            self.skipTest("EP007 brief missing")
        brief = json.loads(EP007_BRIEF_PATH.read_text(encoding="utf-8"))
        tmp = Path(tempfile.mkdtemp(prefix="mochi_brief_len_"))
        try:
            (tmp / "episode_history.json").write_text(json.dumps({"episodes": []}), encoding="utf-8")
            bad = json.loads(json.dumps(brief))
            bad["selected_lesson"]["quiz_options"][0]["text"] = "X" * 60
            ok, msg, _ = validate_research_brief(bad, tmp)
            self.assertFalse(ok)
            self.assertIn("48 chars", msg)

            bad2 = json.loads(json.dumps(brief))
            bad2["selected_lesson"]["answer_text"] = "Y" * 240
            ok2, msg2, _ = validate_research_brief(bad2, tmp)
            self.assertFalse(ok2)
            self.assertIn("220 chars", msg2)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_pick_story_review_target_avoids_consecutive_day_repeat(self):
        tmp = Path(tempfile.mkdtemp(prefix="mochi_story_dedup_"))
        try:
            eh = {
                "episodes": [
                    {"episode_number": "EP001", "published_confirmed": True, "vocabulary": [{"character": "森", "reading": "もり", "romaji": "mori", "meaning": "forest"}]},
                    {"episode_number": "EP003", "published_confirmed": True, "vocabulary": [{"character": "花火", "reading": "はなび", "romaji": "hanabi", "meaning": "fireworks"}]},
                    {"episode_number": "EP005", "published_confirmed": True, "vocabulary": [{"character": "すみません", "reading": "すみません", "romaji": "sumimasen", "meaning": "excuse me / sorry"}]},
                ]
            }
            sh = {
                "stories": [
                    {"story_id": "s1", "source_episode": "EP005", "scheduled_date": "2026-12-23", "question": "What does すみません mean at a restaurant?"},
                ]
            }
            (tmp / "story_history.json").write_text(json.dumps(sh, ensure_ascii=False), encoding="utf-8")
            ep, vocab, q = pick_story_review_target(tmp, "2026-12-24", eh, exclude_same_as_prev_day=True)
            self.assertNotEqual(ep["episode_number"], "EP005")
            self.assertIn(vocab["character"], q)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_chrome_overflow_validator_catches_real_overflow(self):
        bad_html = """<!doctype html><html><body style="margin:0;width:600px;height:400px;">
        <div class="cap" style="width:200px;height:40px;font-size:36px;line-height:1.2;">
          This extremely long quiz answer overflows completely outside its tiny box!
        </div></body></html>"""
        issues = validate_html_overflow(bad_html, 600, 400, selectors=[".cap"])
        self.assertTrue(len(issues) >= 1, "Expected overflow detector to catch overflowing .cap box")

        good_html = """<!doctype html><html><body style="margin:0;width:600px;height:400px;">
        <div class="cap" style="width:400px;height:80px;font-size:28px;line-height:1.2;">
          YES! B! On one's head
        </div></body></html>"""
        clean = validate_html_overflow(good_html, 600, 400, selectors=[".cap"])
        self.assertEqual(clean, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
