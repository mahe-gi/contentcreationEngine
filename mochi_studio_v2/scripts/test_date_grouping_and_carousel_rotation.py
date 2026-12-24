#!/usr/bin/env python3
"""Regression tests for Carousel date grouping, readable titles, exact bulk approve,
and consecutive-day Carousel revision avoidance."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from approval_dashboard import apply_dashboard_action, build_state_payload
from auto_daily_generator import pick_carousel_review_target


class TestDateGroupingAndCarouselRotation(unittest.TestCase):
    def _seed_multi_day_same_ep(self, root: Path) -> None:
        (root / "automation_state.json").write_text(json.dumps({"character_series": {"enabled": False}}), encoding="utf-8")
        (root / "episode_history.json").write_text(json.dumps({"episodes": [
            {"episode_number": "EP005", "title": "Sumimasen", "published_confirmed": True},
            {"episode_number": "EP006", "title": "Daijoubu", "published_confirmed": True},
        ]}), encoding="utf-8")
        cars = []
        for ds, ep_rev, ap, sneak_ep, sneak_jp in [
            ("2026-12-24", "EP005", "approved", "EP007", "いただきます"),
            ("2026-12-25", "EP005", "pending_approval", "EP008", "鳥・烏"),
            ("2026-12-26", "EP006", "pending_approval", "EP009", "何？"),
            ("2026-12-27", "EP006", "pending_approval", "EP010", "お疲れ様です"),
            ("2026-12-28", "EP006", "pending_approval", "EP011", "木漏れ日"),
            ("2026-12-29", "EP006", "pending_approval", "EP012", "好"),
        ]:
            pd = root / "daily_content" / ds
            cd = pd / "02_Carousel_1300"
            cd.mkdir(parents=True, exist_ok=True)
            rev_jp = "すみません" if ep_rev == "EP005" else "大丈夫です"
            (cd / "caption.txt").write_text(
                f"Daily Japanese review: {rev_jp} (test) = meaning! Plus sneak peek at {sneak_ep}: {sneak_jp}! 🦊\n",
                encoding="utf-8",
            )
            (pd / "manifest.json").write_text(json.dumps({
                "date": ds, "scheduled_date": ds, "approval_status": ap, "publishing_status": "not_published",
                "slots": [
                    {"slot_id": "04_Story_2100", "content_type": "story", "episode_id": "EP001", "scheduled_at_iso": f"{ds}T21:00:00+05:30", "scheduled_time_ist": "21:00", "approval_status": ap, "published_confirmed": False},
                    {"slot_id": "02_Carousel_1300", "content_type": "carousel", "episode_id": ep_rev, "scheduled_at_iso": f"{ds}T13:00:00+05:30", "scheduled_time_ist": "13:00", "approval_status": ap, "published_confirmed": False},
                    {"slot_id": "01_Story_0900", "content_type": "story", "episode_id": "EP001", "scheduled_at_iso": f"{ds}T09:00:00+05:30", "scheduled_time_ist": "09:00", "approval_status": ap, "published_confirmed": False},
                ],
            }), encoding="utf-8")
            cars.append({
                "carousel_id": f"car_{ds}_{ep_rev.lower()}",
                "source_episode": ep_rev,
                "scheduled_date": ds,
                "slide_count": 5,
                "status": "ready_to_upload",
                "published_confirmed": False,
                "output_dir": f"daily_content/{ds}/02_Carousel_1300",
            })
        (root / "carousel_history.json").write_text(json.dumps({"carousels": cars}), encoding="utf-8")

    def test_carousels_keep_exact_dates_readable_titles_and_chronological_sort(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._seed_multi_day_same_ep(root)
            st = build_state_payload(root)
            car_items = {it["key"]: it for it in st["catalog_items"] if it["format"] == "Carousel"}

            for ds in ("2026-12-24", "2026-12-25", "2026-12-26", "2026-12-27", "2026-12-28", "2026-12-29"):
                ep = "ep005" if ds <= "2026-12-25" else "ep006"
                it = car_items[f"carousel:car_{ds}_{ep}"]
                self.assertEqual(it["scheduled_date"], ds)
                self.assertEqual(it["pack_id"], ds)
                self.assertFalse(it["title"].startswith("car_"), f"Internal ID leaked in title: {it['title']}")
                if ds == "2026-12-24":
                    self.assertEqual(it["status"], "Approved")
                else:
                    self.assertEqual(it["status"], "Pending Approval")

            # Verify chronological sorting inside every pack
            for p in st["packs"]:
                times = [s["scheduled_time_ist"] for s in p["slots"]]
                self.assertEqual(times, ["09:00", "13:00", "21:00"])

    def test_bulk_approve_date_only_touches_exact_selected_date(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._seed_multi_day_same_ep(root)
            apply_dashboard_action(root, "bulk_approve_date", {"date": "2026-12-26"})
            for ds in ("2026-12-25", "2026-12-26", "2026-12-27", "2026-12-28", "2026-12-29"):
                mf = json.loads((root / "daily_content" / ds / "manifest.json").read_text(encoding="utf-8"))
                expected = "approved" if ds == "2026-12-26" else "pending_approval"
                self.assertEqual(mf["approval_status"], expected, f"Date {ds} got unexpected approval {mf['approval_status']}")

    def test_pick_carousel_review_target_avoids_consecutive_repetition(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            pool = [
                {"episode_number": "EP001"},
                {"episode_number": "EP002"},
                {"episode_number": "EP005"},
                {"episode_number": "EP006"},
            ]
            (root / "carousel_history.json").write_text(json.dumps({"carousels": [
                {"source_episode": "EP006", "scheduled_date": "2026-12-29"},
                {"source_episode": "EP005", "scheduled_date": "2026-12-25"},
            ]}), encoding="utf-8")
            picked = pick_carousel_review_target(root, "2026-12-30", pool)
            self.assertIsNotNone(picked)
            self.assertNotEqual(picked["episode_number"], "EP006")
            self.assertIn(picked["episode_number"], ("EP001", "EP002"))


if __name__ == "__main__":
    unittest.main()
