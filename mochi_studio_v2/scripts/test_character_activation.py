#!/usr/bin/env python3
"""Regression tests for Character Series Production Activation & Safeguards."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from approval_dashboard import apply_dashboard_action
from character_production import (
    activate_character_series,
    generate_character_day_pack,
    promote_week01_previews_to_production,
    rollback_character_series,
    select_next_curriculum_entry_ordered,
)
from instagram_publisher import publish_slot
from publish_now import check_publish_now_eligibility

IST = timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata")


def _make_fake_batch(batch_dir: Path, folders: list[tuple[str, str, str, bool, bool, bool]]) -> None:
    """Create minimal preview fixtures: (folder, char, script_type, audio_ok, human_req, is_ref)."""
    for i, (folder, ch, st_type, audio_ok, human_req, is_ref) in enumerate(folders, start=1):
        d = batch_dir / folder
        d.mkdir(parents=True, exist_ok=True)
        mp4 = d / "upload_ready.mp4"
        mp4.write_bytes(b"FAKE_MP4_" + folder.encode())
        import hashlib
        h = hashlib.sha256(mp4.read_bytes()).hexdigest()
        (d / "cover.png").write_bytes(b"FAKE_PNG")
        (d / "caption.txt").write_text(f"Learn {ch}\n", encoding="utf-8")
        (d / "pinned_comment.txt").write_text("Check!\n", encoding="utf-8")
        (d / "educational_notes.md").write_text("Notes\n", encoding="utf-8")
        (d / "preview_manifest.json").write_text(json.dumps({
            "preview_id": f"PREVIEW_CH{i:03d}", "character": ch, "script_type": st_type,
            "is_reference": is_ref, "mp4_sha256": h, "audio_qc_passed": audio_ok,
            "video_qc_passed": True, "human_review_required": human_req,
            "example_word": "ex", "example_meaning": "meaning", "stroke_count": 2,
        }), encoding="utf-8")
        (d / "audio_qc_report.json").write_text(json.dumps({
            "passed": audio_ok, "mp4_sha256": h, "human_review_required": human_req,
            "human_review_flags": ["ear check"] if human_req else [],
        }), encoding="utf-8")
        (d / "qc_report.json").write_text(json.dumps({"all_passed": True}), encoding="utf-8")
        (d / "visual_overflow_report.json").write_text(json.dumps({"issues": []}), encoding="utf-8")
        (d / "lesson.json").write_text(json.dumps({"character": ch, "script_type": st_type}), encoding="utf-8")


class TestCharacterActivation(unittest.TestCase):
    def _seed_root(self, root: Path) -> Path:
        batch = root / "mochi_studio_v2" / "character_series" / "review_batches" / "week_01_v2"
        _make_fake_batch(batch, [
            ("day_01_hiragana_a", "あ", "hiragana", True, True, False),
            ("day_02_hiragana_i", "い", "hiragana", True, False, False),
            ("day_03_hiragana_u", "う", "hiragana", False, True, False),
            ("day_04_hiragana_e", "え", "hiragana", True, False, False),
            ("day_05_hiragana_o", "お", "hiragana", True, False, False),
            ("day_06_katakana_a", "ア", "katakana", True, False, False),
            ("day_07_katakana_i", "イ", "katakana", True, False, False),
            ("kanji_reference_yama", "山", "kanji", True, False, True),
        ])
        (root / "automation_state.json").write_text(json.dumps({
            "paused": False,
            "character_series": {"enabled": False, "activation_date": None},
        }), encoding="utf-8")
        (root / "character_history.json").write_text(json.dumps({
            "series_id": "character_daily", "next_character_number": 1, "episodes": [],
        }), encoding="utf-8")
        (root / "character_review_state.json").write_text(json.dumps({
            "schema_version": "1.0",
            "items": {
                "day_01_hiragana_a": {"approval_status": "approved", "pronunciation_confirmed": True, "approved_at_ist": "2026-12-24T10:00:00+05:30"},
                "day_03_hiragana_u": {"approval_status": "approved", "pronunciation_confirmed": False},  # MUST NOT survive failed Audio QC!
            },
        }), encoding="utf-8")
        (root / "content_calendar.json").write_text(json.dumps({"daily_packs": [], "supplemental_packs": []}), encoding="utf-8")
        (root / "publishing_log.json").write_text(json.dumps({"slots": {}}), encoding="utf-8")
        return batch

    def test_promote_idempotent_preserves_valid_approval_blocks_failed_qc_and_isolates_yama(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._seed_root(root)
            r1 = promote_week01_previews_to_production(root)
            self.assertEqual(len(r1["promoted"]), 7)
            self.assertEqual(r1["next_character_number"], 8)

            # Re-running promotion is strictly idempotent
            r2 = promote_week01_previews_to_production(root)
            self.assertEqual(len(r2["promoted"]), 0)
            self.assertEqual(len(r2["skipped"]), 7)
            self.assertEqual(r2["next_character_number"], 8)

            # あ approval preserved; う approval MUST be downgraded because audio_qc failed!
            m1 = json.loads((root / "daily_content" / "2026-12-25_character_ch001" / "manifest.json").read_text(encoding="utf-8"))
            m3 = json.loads((root / "daily_content" / "2026-12-27_character_ch003" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m1["approval_status"], "approved")
            self.assertEqual(m3["approval_status"], "pending_approval")

            # 山 must NOT exist in character_history.json
            ch_hist = json.loads((root / "character_history.json").read_text(encoding="utf-8"))
            self.assertEqual(len(ch_hist["episodes"]), 7)
            self.assertFalse(any(e["character"] == "山" for e in ch_hist["episodes"]))

            # Next curriculum entry after CH007 (イ) MUST be ウ!
            nxt, following = select_next_curriculum_entry_ordered(root)
            self.assertEqual(nxt["character"], "ウ")
            self.assertEqual(following["character"], "エ")

    def test_disabled_missed_day_unapproved_and_ear_check_gates(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._seed_root(root)
            promote_week01_previews_to_production(root)

            # Disabled series skips safely even for approved CH001
            res_dis = publish_slot(root, "2026-12-25_character_ch001", "05_Character_Reel_1030", live=False)
            self.assertTrue(res_dis.get("skipped"))
            self.assertFalse(check_publish_now_eligibility(root, "2026-12-25_character_ch001", "05_Character_Reel_1030")["eligible"])

            # Activate starting 2026-12-25
            activate_character_series(root, activation_date="2026-12-25", skip_missed_day="2026-12-24")

            # Approved CH001 dry-run succeeds at scheduled window
            res_ok = publish_slot(
                root, "2026-12-25_character_ch001", "05_Character_Reel_1030",
                live=False, max_delay_minutes=120,
                current_time=datetime(2026, 12, 25, 10, 35, tzinfo=IST),
            )
            self.assertTrue(res_ok.get("would_publish"))

            # Missed window skips safely (> 120 min late)
            res_late = publish_slot(
                root, "2026-12-25_character_ch001", "05_Character_Reel_1030",
                live=False, max_delay_minutes=120,
                current_time=datetime(2026, 12, 25, 14, 0, tzinfo=IST),
            )
            self.assertTrue(res_late.get("skipped"))

            # Unapproved CH002 blocked
            res_unapp = publish_slot(root, "2026-12-26_character_ch002", "05_Character_Reel_1030", live=False)
            self.assertTrue(res_unapp.get("blocked"))

            # Failed Audio QC CH003 cannot be approved individually
            with self.assertRaises(ValueError):
                apply_dashboard_action(root, "approve_slot", {"pack_id": "2026-12-27_character_ch003", "slot_id": "05_Character_Reel_1030"})

            # Safe rollback disables series while keeping CH001-CH007 & history intact
            rollback_character_series(root)
            res_rb = publish_slot(root, "2026-12-25_character_ch001", "05_Character_Reel_1030", live=False)
            self.assertTrue(res_rb.get("skipped"))
            ch_hist = json.loads((root / "character_history.json").read_text(encoding="utf-8"))
            self.assertEqual(len(ch_hist["episodes"]), 7)

    def test_bulk_approve_date_excludes_flagged_char_reel_and_approves_eligible(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._seed_root(root)
            promote_week01_previews_to_production(root)
            activate_character_series(root, activation_date="2026-12-25")

            # Add a clean regular pack on 2026-12-27 alongside QC-flagged CH003
            rp = root / "daily_content" / "2026-12-27"
            rp.mkdir(parents=True, exist_ok=True)
            (rp / "manifest.json").write_text(json.dumps({
                "date": "2026-12-27", "scheduled_date": "2026-12-27", "approval_status": "pending_approval",
                "slots": [
                    {"slot_id": "01_Story_0900", "content_type": "story", "scheduled_at_iso": "2026-12-27T09:00:00+05:30", "approval_status": "pending_approval", "published_confirmed": False},
                    {"slot_id": "02_Carousel_1300", "content_type": "carousel", "scheduled_at_iso": "2026-12-27T13:00:00+05:30", "approval_status": "pending_approval", "published_confirmed": False},
                ],
            }), encoding="utf-8")

            res = apply_dashboard_action(root, "bulk_approve_date", {
                "date": "2026-12-27",
                "expected_slot_keys": ["2026-12-27|01_Story_0900", "2026-12-27|02_Carousel_1300"],
            })
            self.assertEqual(res["approved_count"], 2)
            self.assertTrue(any("05_Character_Reel_1030" in x for x in res["excluded"]))
            m_reg = json.loads((rp / "manifest.json").read_text(encoding="utf-8"))
            m_ch = json.loads((root / "daily_content" / "2026-12-27_character_ch003" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m_reg["approval_status"], "approved")
            self.assertEqual(m_ch["approval_status"], "pending_approval")

    def test_generate_skips_existing_character_pack_idempotently(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._seed_root(root)
            promote_week01_previews_to_production(root)
            activate_character_series(root, activation_date="2026-12-25")
            res = generate_character_day_pack(root, "2026-12-25")
            self.assertTrue(res["ok"])
            self.assertTrue(res.get("skipped"))
            self.assertEqual(res.get("reason"), "already_exists")


if __name__ == "__main__":
    unittest.main()
