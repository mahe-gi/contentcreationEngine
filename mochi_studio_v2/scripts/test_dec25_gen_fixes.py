#!/usr/bin/env python3
"""Regression tests for December 25 generation crash fixes (UTF-8 subprocess,
audio QC kana/kanji matching, brief validation, and traceback logging)."""

from __future__ import annotations

import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

import audio_qc as aqc
import auto_daily_generator as adg
import content_buffer as cb


class TestDec25GenFixes(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="mochi_dec25fix_"))
        (self.tmp / "episode_history.json").write_text(
            json.dumps({"episodes": [{"episode_number": "EP005", "slug": "ep005_sumimasen", "japanese_characters": ["すみません"]}]}),
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_run_py_handles_utf8_japanese_on_failure(self) -> None:
        script = self.tmp / "emit_jp_fail.py"
        script.write_text(
            "import json, sys\n"
            "print(json.dumps({'expected': '鳥・烏', 'heard': 'トリトカラス'}, ensure_ascii=False))\n"
            "sys.exit(1)\n",
            encoding="utf-8",
        )
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        with mock.patch.object(adg, "STUDIO_ROOT", self.tmp):
            (self.tmp / "scripts").mkdir(exist_ok=True)
            shutil.copy2(script, self.tmp / "scripts" / "emit_jp_fail.py")
            with self.assertRaises(RuntimeError) as ctx:
                adg._run_py("emit_jp_fail.py", [], env, timeout=15)
        self.assertIn("鳥・烏", str(ctx.exception))
        self.assertIn("トリトカラス", str(ctx.exception))

    def test_run_py_handles_none_streams_without_typeerror(self) -> None:
        fake = subprocess.CompletedProcess(args=["x"], returncode=1, stdout=None, stderr=None)
        with mock.patch("auto_daily_generator.subprocess.run", return_value=fake):
            with self.assertRaises(RuntimeError) as ctx:
                adg._run_py("audio_qc.py", [], {}, timeout=15)
        self.assertIn("no subprocess output captured", str(ctx.exception))

    def test_audio_qc_katakana_hiragana_and_lesson_equivalents(self) -> None:
        ep_data = {
            "lesson": {
                "characters": ["鳥・烏"],
                "readings": ["とり・からす"],
            }
        }
        extra = aqc._lesson_equivalents(ep_data)
        self.assertIn({"鳥", "とり"}, extra)
        self.assertIn({"烏", "からす"}, extra)

        # Katakana Whisper output vs hiragana speak_text
        m, exact = aqc._ja_matches("鳥・烏", "とりとからす", "トリトカラス", extra_equivalents=extra)
        self.assertTrue(m)
        self.assertFalse(exact)

        # Bare kanji speak_text vs kana Whisper output
        self.assertTrue(aqc._ja_matches("鳥", "鳥", "とり", extra_equivalents=extra)[0])
        self.assertTrue(aqc._ja_matches("烏", "烏", "カラス", extra_equivalents=extra)[0])

        # Exact match remains exact=True
        self.assertEqual(aqc._ja_matches("鳥・烏", "とりとからす", "とりとからす", extra_equivalents=extra), (True, True))

        # Genuinely wrong Japanese STILL fails
        self.assertEqual(aqc._ja_matches("鳥", "鳥", "さかな", extra_equivalents=extra), (False, False))
        self.assertEqual(aqc._ja_matches("鳥", "とり", "", extra_equivalents=extra), (False, False))
        # Empty expected strings never match spuriously
        self.assertEqual(aqc._ja_matches("", "", "とり", extra_equivalents=extra), (False, False))

    def test_validate_research_brief_strict_checks(self) -> None:
        valid_lesson = {
            "slug_base": "test_word", "series": "KANJI", "category": "visual_kanji",
            "title": "Test", "jp_hero": "猫", "speak_text": "ねこ", "reading": "ねこ",
            "romaji": "neko", "meaning": "cat", "origin_type": "pictograph", "register": "neutral",
            "hook": "Know cat?", "s2_label": "L2", "s2_en": "E2", "s2_caption": "C2", "s2_sub": "S2", "s2_color": "teal",
            "s3_label": "L3", "s3_en": "E3", "s3_caption": "C3", "s3_sub": "S3", "s3_color": "red",
            "s4_label": "L4", "s4_en": "E4", "s4_caption": "C4", "s4_sub": "S4", "s4_color": "gold",
            "quiz_question": "Which?", "quiz_options": [{"label": "A", "text": "猫"}, {"label": "B", "text": "犬"}, {"label": "C", "text": "鳥"}],
            "answer_label": "A", "answer_text": "A! 猫 means cat.", "s6_en": "Done", "cta_en": "Save!",
            "cover_headline": "Cat!", "hashtags": ["#LearnJapanese"], "pinned_comment": "Hi", "notes": "Verified",
        }
        brief = {"sources": ["https://jisho.org/word/%E7%8C%AB"], "selected_lesson": dict(valid_lesson)}
        ok, msg, les = adg.validate_research_brief(brief, self.tmp)
        self.assertTrue(ok, msg)
        self.assertIsNotNone(les)

        # Reject non-dict selected_lesson
        ok2, msg2, _ = adg.validate_research_brief({"sources": ["https://jisho.org"], "selected_lesson": "bad"}, self.tmp)
        self.assertFalse(ok2)
        self.assertIn("object", msg2)

        # Reject non-https source URL
        bad_src = {"sources": ["not-a-url"], "selected_lesson": dict(valid_lesson)}
        self.assertFalse(adg.validate_research_brief(bad_src, self.tmp)[0])

        # Reject empty hashtags
        bad_tags = dict(valid_lesson, hashtags=[])
        self.assertFalse(adg.validate_research_brief({"sources": ["https://jisho.org"], "selected_lesson": bad_tags}, self.tmp)[0])

        # Reject invalid quiz option label
        bad_opts = dict(valid_lesson, quiz_options=[{"label": "Z", "text": "猫"}, {"label": "B", "text": "犬"}, {"label": "C", "text": "鳥"}])
        self.assertFalse(adg.validate_research_brief({"sources": ["https://jisho.org"], "selected_lesson": bad_opts}, self.tmp)[0])

    def test_buffer_logs_traceback_and_error_type(self) -> None:
        bank = self.tmp / "bank.json"
        bank.write_text(json.dumps({"lessons": [{"slug_base": "fb1", "jp_hero": "水"}]}), encoding="utf-8")

        def boom(root: Path, ds: str, brief: dict | None) -> dict:
            raise TypeError("simulated NoneType subscript")

        res = cb.run_buffer_batch(self.tmp, "next_day", base_date=date(2026, 12, 22), day_generator_fn=boom, fallback_bank_path=bank)
        self.assertFalse(res["ok"])
        self.assertEqual(res["job"]["status"], "interrupted")
        self.assertEqual(res["job"]["last_error_type"], "TypeError")
        self.assertIn("simulated NoneType subscript", res["job"]["last_traceback_tail"])
        fail_log = (self.tmp / "logs" / "failures.jsonl").read_text(encoding="utf-8")
        self.assertIn("buffer_generation_failed", fail_log)
        self.assertIn("Traceback", fail_log)

    def test_buffer_default_gen_passes_brief_to_generate_daily_pack(self) -> None:
        bank = self.tmp / "bank.json"
        bank.write_text(json.dumps({"lessons": []}), encoding="utf-8")
        queued_brief = {
            "slug_base": "neko", "title": "Cat", "category": "visual_kanji",
            "jp_hero": "猫", "reading": "ねこ", "romaji": "neko", "meaning": "cat",
            "hook": "Know neko?", "source_url": "https://jisho.org/word/%E7%8C%AB",
        }
        cb.save_validated_briefs(self.tmp, [queued_brief])
        captured: dict = {}

        def fake_gen_daily_pack(r: Path, target_date: str | None = None, *, dry_plan_only: bool = False, custom_brief=None, _lock_held: bool = False):
            captured["brief"] = custom_brief
            captured["date"] = target_date
            captured["lock_held"] = _lock_held
            return {"ok": True, "date": target_date}

        with mock.patch("auto_daily_generator.generate_daily_pack", side_effect=fake_gen_daily_pack):
            res = cb.run_buffer_batch(self.tmp, "next_day", base_date=date(2026, 12, 22), fallback_bank_path=bank)
        self.assertTrue(res["ok"])
        self.assertEqual(captured["brief"]["jp_hero"], "猫")
        self.assertTrue(captured["lock_held"])

    def test_all_scripts_subprocess_text_calls_specify_encoding(self) -> None:
        scripts_dir = Path(__file__).resolve().parent
        missing = []
        for p in sorted(scripts_dir.glob("*.py")):
            tree = ast.parse(p.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    if (
                        isinstance(node.func.value, ast.Name)
                        and node.func.value.id == "subprocess"
                        and node.func.attr in ("run", "Popen", "check_output")
                    ):
                        kws = {kw.arg for kw in node.keywords if kw.arg}
                        if ("text" in kws or "universal_newlines" in kws) and "encoding" not in kws:
                            missing.append(f"{p.name}:{node.lineno}")
        self.assertEqual(missing, [], f"subprocess calls with text=True missing encoding=: {missing}")


if __name__ == "__main__":
    unittest.main()
