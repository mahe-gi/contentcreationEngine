#!/usr/bin/env python3
"""Isolated tests for Character Series Review UI API & content_buffer fallback fix."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from character_review import apply_character_review_action, list_character_review_items
from content_buffer import run_buffer_batch


class TestCharacterReviewAndBufferFix(unittest.TestCase):
    def _make_fake_batch(self, root: Path) -> None:
        b = root / "mochi_studio_v2" / "character_series" / "review_batches" / "week_01_v2"
        for folder, pid, ch, is_ref, aqc_ok, hr in [
            ("day_01_hiragana_a", "PREVIEW_CH001", "あ", False, True, True),
            ("day_06_katakana_a", "PREVIEW_CH006", "ア", False, True, False),
            ("kanji_reference_yama", "REF_KANJI_YAMA", "山", True, True, False),
        ]:
            d = b / folder
            d.mkdir(parents=True, exist_ok=True)
            (d / "upload_ready.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"0" * 64)
            (d / "cover.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 32)
            (d / "caption.txt").write_text("Test caption\n", encoding="utf-8")
            (d / "pinned_comment.txt").write_text("Test pin\n", encoding="utf-8")
            (d / "educational_notes.md").write_text("# Notes\n", encoding="utf-8")
            (d / "preview_manifest.json").write_text(json.dumps({
                "status": "completed", "preview_id": pid, "folder": folder,
                "day_index": 0 if is_ref else 1, "is_reference": is_ref,
                "character": ch, "script_type": "kanji" if is_ref else "hiragana",
                "video_qc_passed": True, "audio_qc_passed": aqc_ok,
                "human_review_required": hr,
            }), encoding="utf-8")
            (d / "qc_report.json").write_text(json.dumps({"all_passed": True, "duration_s": 31.5}), encoding="utf-8")
            (d / "audio_qc_report.json").write_text(json.dumps({
                "passed": aqc_ok, "human_review_required": hr, "human_review_flags": ["flag"] if hr else [],
            }), encoding="utf-8")
            (d / "visual_overflow_report.json").write_text(json.dumps({"issues": [], "passed": True}), encoding="utf-8")
        (b / "batch_summary.json").write_text(json.dumps({
            "reels": [
                {"folder": "day_01_hiragana_a"},
                {"folder": "day_06_katakana_a"},
                {"folder": "kanji_reference_yama"},
            ]
        }), encoding="utf-8")
        (root / "automation_state.json").write_text(json.dumps({"character_series": {"enabled": False}}), encoding="utf-8")

    def test_pronunciation_gate_reference_block_and_edit_resets_approval(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._make_fake_batch(root)

            # Reference-only 山 cannot be approved for sequence
            with self.assertRaises(ValueError):
                apply_character_review_action(root, "char_approve", {"folder": "kanji_reference_yama"})

            # あ requires explicit pronunciation confirmation before approval
            with self.assertRaises(ValueError):
                apply_character_review_action(root, "char_approve", {"folder": "day_01_hiragana_a"})

            apply_character_review_action(root, "char_confirm_pronunciation", {"folder": "day_01_hiragana_a", "confirmed": True})
            res = apply_character_review_action(root, "char_approve", {"folder": "day_01_hiragana_a"})
            self.assertEqual(res["approval_status"], "approved")

            # Editing caption resets approval to pending_review
            res_ed = apply_character_review_action(root, "char_edit_caption", {"folder": "day_01_hiragana_a", "caption": "New cap", "pinned_comment": "New pin"})
            self.assertEqual(res_ed["approval_status"], "pending_review")

            # Reject works independently and never creates character_history.json
            apply_character_review_action(root, "char_reject", {"folder": "day_06_katakana_a"})
            st = list_character_review_items(root)
            by_f = {i["folder"]: i for i in st["items"]}
            self.assertEqual(by_f["day_01_hiragana_a"]["caption"], "New cap")
            self.assertEqual(by_f["day_06_katakana_a"]["approval_status"], "rejected")
            self.assertTrue(by_f["kanji_reference_yama"]["is_reference"])
            self.assertFalse((root / "character_history.json").exists())

    def test_content_buffer_does_not_double_count_live_agy_research(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "automation_state.json").write_text(json.dumps({"buffer": {"target_days": 3}}), encoding="utf-8")
            (root / "episode_history.json").write_text(json.dumps({"episodes": []}), encoding="utf-8")
            fb_path = root / "fb.json"
            fb_path.write_text(json.dumps({"lessons": [{"slug_base": "only_one", "jp_hero": "水"}]}), encoding="utf-8")

            calls = []
            def fake_day_gen(r: Path, ds: str, brief):
                calls.append(ds)
                # First 2 days use live agy research (used_fallback=False); 3rd day uses fallback!
                used_fb = len(calls) == 3
                return {
                    "ok": True, "date": ds, "episode": f"EP{len(calls):03d}",
                    "source_mode": "verified_lesson_bank_fallback" if used_fb else "agy_headless_web_search",
                    "used_fallback": used_fb,
                }

            res = run_buffer_batch(
                root,
                mode="days_3",
                base_date=date(2026, 12, 30),
                day_generator_fn=fake_day_gen,
                fallback_bank_path=fb_path,
                resume_job=False,
            )
            self.assertEqual(len(calls), 3)
            self.assertEqual(res["job"]["used_fallback_count"], 1)
            self.assertEqual(res["job"]["status"], "completed")


if __name__ == "__main__":
    unittest.main()
