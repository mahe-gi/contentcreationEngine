#!/usr/bin/env python3
"""Tests for Long-Term Beginner+N5 Curriculum, Centralized Content Policy & Weekly Revision Carousels."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from approval_dashboard import apply_dashboard_action
from content_buffer import _eval_pack_day
from content_policy import (
    apply_policy_cutover,
    expected_carousel_type_for_date,
    expected_weekly_slots_for_date,
    get_active_levels,
    is_slot_enabled_by_policy,
)
from curriculum_engine import (
    compute_curriculum_coverage,
    select_next_n5_objective,
    validate_curriculum,
)
from instagram_publisher import publish_slot
from publish_now import check_publish_now_eligibility
from weekly_carousel import generate_weekly_carousel


class TestCurriculumAndPolicy(unittest.TestCase):
    def _seed(self, root: Path) -> None:
        (root / "automation_state.json").write_text(json.dumps({
            "paused": False,
            "character_series": {"enabled": True, "activation_date": "2026-12-25"},
        }), encoding="utf-8")
        (root / "episode_history.json").write_text(json.dumps({
            "next_episode_number": 13,
            "episodes": [
                {"episode_number": "EP005", "title": "Sumimasen", "published_confirmed": True, "published_date": "2026-12-22", "vocabulary": [{"character": "すみません", "short_meaning": "Excuse me"}]},
                {"episode_number": "EP006", "title": "Daijoubu", "published_confirmed": True, "published_date": "2026-12-23", "vocabulary": [{"character": "大丈夫です", "short_meaning": "No thank you"}]},
            ],
        }), encoding="utf-8")
        (root / "character_history.json").write_text(json.dumps({
            "next_character_number": 8,
            "episodes": [
                {"episode_number": "CH001", "character": "あ", "script_type": "hiragana", "reading_display": "a", "example_word": "あさ", "published_confirmed": True, "published_date": "2026-12-25"},
                {"episode_number": "CH002", "character": "い", "script_type": "hiragana", "reading_display": "i", "example_word": "いぬ", "published_confirmed": True, "published_date": "2026-12-26"},
            ],
        }), encoding="utf-8")
        (root / "content_calendar.json").write_text(json.dumps({"daily_packs": [], "supplemental_packs": []}), encoding="utf-8")
        (root / "publishing_log.json").write_text(json.dumps({"slots": {}}), encoding="utf-8")

        for ds in ("2026-12-24", "2026-12-25", "2026-12-26"):
            pd = root / "daily_content" / ds
            pd.mkdir(parents=True, exist_ok=True)
            for rel in ("01_Story_0900/01_question.png", "02_Carousel_1300/01_cover.png", "03_Reel_1930/upload_ready.mp4", "04_Story_2100/02_answer.png"):
                p = pd / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b"DATA")
            (pd / "manifest.json").write_text(json.dumps({
                "date": ds, "scheduled_date": ds, "approval_status": "approved", "publishing_status": "not_published",
                "slots": [
                    {"slot_id": "01_Story_0900", "slot_key": f"{ds}|01_Story_0900|EP001|story", "content_type": "story", "episode_id": "EP001", "scheduled_at_iso": f"{ds}T09:00:00+05:30", "scheduled_time_ist": "09:00", "approval_status": "approved", "published_confirmed": False, "requires_manual_sticker": True, "media_paths": ["01_Story_0900/01_question.png"]},
                    {"slot_id": "02_Carousel_1300", "slot_key": f"{ds}|02_Carousel_1300|EP005|carousel", "content_type": "carousel", "episode_id": "EP005", "scheduled_at_iso": f"{ds}T13:00:00+05:30", "scheduled_time_ist": "13:00", "approval_status": "approved", "published_confirmed": False, "media_paths": ["02_Carousel_1300/01_cover.png"]},
                    {"slot_id": "03_Reel_1930", "slot_key": f"{ds}|03_Reel_1930|EP008|reel", "content_type": "reel", "episode_id": "EP008", "scheduled_at_iso": f"{ds}T19:30:00+05:30", "scheduled_time_ist": "19:30", "approval_status": "approved", "published_confirmed": False, "media_paths": ["03_Reel_1930/upload_ready.mp4"]},
                    {"slot_id": "04_Story_2100", "slot_key": f"{ds}|04_Story_2100|EP001|story", "content_type": "story", "episode_id": "EP001", "scheduled_at_iso": f"{ds}T21:00:00+05:30", "scheduled_time_ist": "21:00", "approval_status": "approved", "published_confirmed": False, "media_paths": ["04_Story_2100/02_answer.png"]},
                ],
            }), encoding="utf-8")

    def test_real_curriculum_valid_and_no_n4_leak(self) -> None:
        v = validate_curriculum()
        self.assertTrue(v["ok"], v["errors"])
        self.assertGreaterEqual(v["total_objectives"], 250)
        self.assertGreater(v["verified_objectives"], 50)
        self.assertGreater(v["seeded_objectives"], 100)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._seed(root)
            self.assertEqual(get_active_levels(root), ["foundation", "n5"])
            cov = compute_curriculum_coverage(root)
            self.assertIn("n4", cov["locked_future_levels"])
            nxt = select_next_n5_objective(root)
            self.assertIn(nxt["level"], ("foundation", "n5"))
            self.assertNotIn(nxt["objective_id"], ("FND_006",))  # EP005 already published!

    def test_circular_prerequisite_detection(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cd = Path(td)
            (cd / "curriculum_index.json").write_text(json.dumps({"files": ["a.json"]}), encoding="utf-8")
            (cd / "a.json").write_text(json.dumps({"objectives": [
                {"objective_id": "X1", "level": "n5", "japanese_topic": "A", "prerequisite_objective_ids": ["X2"]},
                {"objective_id": "X2", "level": "n5", "japanese_topic": "B", "prerequisite_objective_ids": ["X1"]},
            ]}), encoding="utf-8")
            res = validate_curriculum(cd)
            self.assertFalse(res["ok"])
            self.assertTrue(any("Circular" in e for e in res["errors"]))

    def test_policy_cutover_preserves_dec24_holds_future_stories_and_blocks_publish(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._seed(root)
            rep = apply_policy_cutover(root, effective_date="2026-12-25")
            self.assertEqual(rep["held_count"], 6)  # 3 held slots each on Dec 25 & Dec 26

            # Dec 24 remains UNTOUCHED (legacy 4 slots still enabled)
            self.assertTrue(is_slot_enabled_by_policy(root, "2026-12-24", "02_Carousel_1300", "carousel")[0])
            self.assertTrue(is_slot_enabled_by_policy(root, "2026-12-24", "04_Story_2100", "story")[0])

            # Dec 25 (Fri): 2 slots expected; Story & Carousel held & blocked from publish & Publish Now
            self.assertEqual(expected_weekly_slots_for_date(root, "2026-12-25"), ["05_Character_Reel_1030", "03_Reel_1930"])
            self.assertIsNone(expected_carousel_type_for_date(root, "2026-12-25"))
            self.assertEqual(expected_carousel_type_for_date(root, "2026-12-26"), "character_revision")
            self.assertEqual(expected_carousel_type_for_date(root, "2026-12-27"), "beginner_n5_quiz")

            res_st = publish_slot(root, "2026-12-25", "04_Story_2100", live=False)
            self.assertTrue(res_st.get("skipped"))
            res_car = publish_slot(root, "2026-12-25", "02_Carousel_1300", live=False)
            self.assertTrue(res_car.get("skipped"))
            self.assertFalse(check_publish_now_eligibility(root, "2026-12-25", "02_Carousel_1300")["eligible"])
            self.assertFalse(check_publish_now_eligibility(root, "2026-12-26", "02_Carousel_1300")["eligible"])  # legacy Sat carousel held!

            # Original files & approval history remain strictly intact!
            self.assertTrue((root / "daily_content" / "2026-12-25" / "01_Story_0900" / "01_question.png").is_file())
            m25 = json.loads((root / "daily_content" / "2026-12-25" / "manifest.json").read_text(encoding="utf-8"))
            st_slot = next(s for s in m25["slots"] if s["slot_id"] == "01_Story_0900")
            self.assertEqual(st_slot["approval_status"], "approved")
            self.assertTrue(st_slot["held_by_policy"])

            # Buffer evaluation no longer flags Dec 25 missing Story/Carousel!
            ev = _eval_pack_day(root, "2026-12-25")
            self.assertTrue(ev["has_reel"])
            self.assertFalse(any("carousel" in r or "story" in r for r in ev["incomplete_reasons"]))

    def test_weekly_carousels_partial_week_and_no_duplicates(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._seed(root)
            apply_policy_cutover(root, effective_date="2026-12-25")

            # Saturday Character Revision Carousel (partial week: 2 published CH)
            r_sat = generate_weekly_carousel(root, "2026-12-26", render_pngs=False)
            self.assertTrue(r_sat["ok"])
            self.assertEqual(r_sat["rev_type"], "character_revision")
            self.assertTrue(r_sat["partial_week"])
            self.assertEqual(r_sat["status"], "pending_approval")
            self.assertEqual(r_sat["source_episodes"], ["CH001", "CH002"])

            # Duplicate prevented on rerun
            r_sat2 = generate_weekly_carousel(root, "2026-12-26", render_pngs=False)
            self.assertTrue(r_sat2.get("skipped"))

            # Sunday Beginner/N5 Quiz Carousel (2 published EP)
            r_sun = generate_weekly_carousel(root, "2026-12-27", render_pngs=False)
            self.assertTrue(r_sun["ok"])
            self.assertEqual(r_sun["rev_type"], "beginner_n5_quiz")
            self.assertEqual(r_sun["source_episodes"], ["EP005", "EP006"])

            # Weekday skipped cleanly
            r_fri = generate_weekly_carousel(root, "2026-12-25", render_pngs=False)
            self.assertTrue(r_fri.get("skipped"))


if __name__ == "__main__":
    unittest.main()
