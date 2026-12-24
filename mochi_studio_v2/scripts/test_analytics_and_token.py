#!/usr/bin/env python3
"""Offline unit tests for Meta token expiry checks & detailed analytics (zero live calls)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import analytics_collector as ac
import meta_ig_check as mic


class TestTokenExpirationAndRedaction(unittest.TestCase):
    def test_expiration_warning_tiers(self) -> None:
        now = datetime.now(tz=timezone.utc)
        self.assertEqual(mic.compute_expiration_warning(0, True)["level"], "none")
        self.assertEqual(mic.compute_expiration_warning(None, False)["level"], "expired")
        self.assertEqual(mic.compute_expiration_warning(None, None, app_creds_present=False)["level"], "unconfigured_app_creds")
        self.assertEqual(mic.compute_expiration_warning(int((now + timedelta(days=45)).timestamp()), True)["level"], "none")
        self.assertEqual(mic.compute_expiration_warning(int((now + timedelta(days=10)).timestamp()), True)["level"], "expiring_soon")
        self.assertEqual(mic.compute_expiration_warning(int((now + timedelta(days=2)).timestamp()), True)["level"], "critical")
        self.assertEqual(mic.compute_expiration_warning(int((now - timedelta(days=1)).timestamp()), True)["level"], "expired")

    def test_sanitize_error_redacts_secrets(self) -> None:
        sec = "EAA_SECRET_TOKEN_XYZ987654321"
        out = mic._sanitize_error(400, {"error": {"code": 190, "message": f"Invalid {sec}"}}, [sec])
        self.assertNotIn(sec, out["message"])
        self.assertIn("[REDACTED]", out["message"])


class TestDetailedAnalytics(unittest.TestCase):
    def _seed_root(self, root: Path) -> None:
        (root / "episode_history.json").write_text(json.dumps({
            "episodes": [
                {"episode_id": "001", "title": "Forest", "series": "Magical Kanji"},
                {"episode_id": "003", "title": "Fireworks", "series": "Japanese Curiosities"},
            ]
        }), encoding="utf-8")
        (root / "character_history.json").write_text(json.dumps({
            "episodes": [
                {"episode_id": "CH001", "character": "あ", "script_type": "hiragana", "display_title": "Learn Hiragana あ"},
            ]
        }), encoding="utf-8")
        (root / "publishing_log.json").write_text(json.dumps({
            "slots": {
                "manual|2026-12-21|EP001|reel": {
                    "status": "published", "content_type": "reel", "ig_media_id": "M1",
                    "published_at_ist": "2026-12-21T17:05:17+05:30", "permalink": "https://instagram.com/reel/1",
                },
                "2026-12-25_character_ch001|05_Character_Reel_1030|CH001|reel": {
                    "status": "published", "episode_id": "CH001", "content_type": "reel", "ig_media_id": "M2",
                    "published_at_ist": "2026-12-25T10:30:00+05:30", "permalink": "https://instagram.com/reel/2",
                },
                "2026-12-23|02_Carousel_1300|EP001-EP004|carousel": {
                    "status": "published", "episode_id": "EP001-EP004", "content_type": "carousel", "ig_media_id": "M3",
                    "published_at_ist": "2026-12-23T13:01:30+05:30", "permalink": "https://instagram.com/p/3",
                },
            },
            "records": [],
        }), encoding="utf-8")

    def test_parse_episode_id_from_slot_key(self) -> None:
        self.assertEqual(ac.parse_episode_id_from_slot_key("manual|2026-12-21|EP001|reel"), "EP001")
        self.assertEqual(ac.parse_episode_id_from_slot_key("2026-12-25_character_ch001|05_Character_Reel_1030|CH001|reel"), "CH001")
        self.assertEqual(ac.parse_episode_id_from_slot_key("2026-12-23|02_Carousel_1300|EP001-EP004|carousel"), "EP001-EP004")

    def test_collect_with_insights_and_dedupe_and_summary(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._seed_root(root)
            env = root / ".env.instagram"
            env.write_text("IG_ACCESS_TOKEN=EAA_TEST_TOKEN_1234567890123456\nIG_USER_ID=12345\nIG_API_HOST=auto\n", encoding="utf-8")

            def fake_get(url: str, secrets: list[str], timeout: int = 20):
                if "/me/permissions" in url:
                    return 200, {"data": [{"permission": "instagram_manage_insights", "status": "granted"}]}
                if "/12345/insights" in url:
                    if "metric=reach" in url:
                        return 200, {"data": [{"name": "reach", "values": [{"value": 420}]}]}
                    return 200, {"data": [{"name": "views", "total_value": {"value": 900}}]}
                if "/12345?" in url:
                    return 200, {"id": "12345", "username": "mochiteaches", "followers_count": 24, "media_count": 3}
                if "/M1/insights" in url:
                    # Simulate optional total_watch_time unsupported on first try -> graceful fallback
                    if "ig_reels_video_view_total_time" in url:
                        return 400, {"error": {"code": 100, "message": "unsupported metric"}}
                    return 200, {"data": [
                        {"name": "views", "values": [{"value": 1200}]},
                        {"name": "reach", "values": [{"value": 980}]},
                        {"name": "saved", "values": [{"value": 64}]},
                        {"name": "shares", "values": [{"value": 19}]},
                        {"name": "total_interactions", "values": [{"value": 150}]},
                        {"name": "ig_reels_avg_watch_time", "values": [{"value": 14200}]},
                    ]}
                if "/M2/insights" in url:
                    return 200, {"data": [
                        {"name": "views", "values": [{"value": 800}]},
                        {"name": "reach", "values": [{"value": 650}]},
                        {"name": "saved", "values": [{"value": 40}]},
                        {"name": "shares", "values": [{"value": 10}]},
                        {"name": "total_interactions", "values": [{"value": 90}]},
                        {"name": "ig_reels_avg_watch_time", "values": [{"value": 16800}]},
                        {"name": "ig_reels_video_view_total_time", "values": [{"value": 13440000}]},
                    ]}
                if "/M3/insights" in url:
                    return 200, {"data": [
                        {"name": "views", "values": [{"value": 300}]},
                        {"name": "reach", "values": [{"value": 240}]},
                        {"name": "saved", "values": [{"value": 25}]},
                        {"name": "shares", "values": [{"value": 5}]},
                        {"name": "total_interactions", "values": [{"value": 40}]},
                    ]}
                if "/M1?" in url:
                    return 200, {"id": "M1", "like_count": 55, "comments_count": 3}
                if "/M2?" in url:
                    return 200, {"id": "M2", "like_count": 38, "comments_count": 2}
                if "/M3?" in url:
                    return 200, {"id": "M3", "like_count": 12, "comments_count": 1}
                return 404, {"error": {"code": 404, "message": "not found"}}

            with mock.patch.object(ac, "_get_json", side_effect=fake_get):
                res1 = ac.collect_analytics(root, env_path=env)
                self.assertTrue(res1["ok"])
                self.assertTrue(res1["insights_permission_granted"])
                self.assertEqual(res1["media_latest_updated"], 3)
                # Re-running same day updates account_snapshot without duplicating date_ist
                res2 = ac.collect_analytics(root, env_path=env)
                self.assertTrue(res2["ok"])

            ah = json.loads((root / "analytics_history.json").read_text(encoding="utf-8"))
            self.assertEqual(len(ah["account_snapshots"]), 1)
            s = ah["summary"]
            self.assertEqual(s["totals"]["views"], 2300)
            self.assertEqual(s["totals"]["saves"], 129)
            self.assertEqual(s["totals"]["shares"], 34)
            self.assertEqual(s["series_comparison"]["character_daily"]["count"], 1)
            self.assertEqual(s["series_comparison"]["regular"]["count"], 1)
            self.assertTrue(s["series_comparison"]["comparison_ready"])
            # M1 unsupported total_watch_time stays None; M2 keeps real value
            m1_latest = ah["media_latest"]["M1"]["metrics"]
            self.assertIsNone(m1_latest["total_watch_time_ms"])
            self.assertEqual(m1_latest["avg_watch_time_ms"], 14200)

            rep = ac.generate_weekly_report(root)
            self.assertEqual(rep["data_status"], "sufficient_data")
            self.assertTrue(Path(rep["md_path"]).exists())
            self.assertTrue(Path(rep["json_path"]).exists())

    def test_collect_without_insights_never_fabricates(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._seed_root(root)
            env = root / ".env.instagram"
            env.write_text("IG_ACCESS_TOKEN=EAA_TEST_TOKEN_1234567890123456\nIG_USER_ID=12345\n", encoding="utf-8")

            def fake_get(url: str, secrets: list[str], timeout: int = 20):
                if "/me/permissions" in url:
                    return 200, {"data": [{"permission": "instagram_basic", "status": "granted"}]}
                if "/12345?" in url:
                    return 200, {"id": "12345", "username": "mochiteaches", "followers_count": 19, "media_count": 3}
                if "/M1?" in url:
                    return 200, {"id": "M1", "like_count": 20, "comments_count": 1}
                return 400, {"error": {"code": 10, "message": "no insights"}}

            with mock.patch.object(ac, "_get_json", side_effect=fake_get):
                res = ac.collect_analytics(root, env_path=env)
            self.assertTrue(res["ok"])
            self.assertFalse(res["insights_permission_granted"])
            ah = json.loads((root / "analytics_history.json").read_text(encoding="utf-8"))
            self.assertIsNone(ah["summary"]["totals"]["views"])
            self.assertIsNone(ah["summary"]["totals"]["saves"])
            self.assertIsNone(ah["summary"]["totals"]["avg_watch_time_ms"])
            self.assertEqual(ah["summary"]["totals"]["likes"], 20)


if __name__ == "__main__":
    unittest.main()
