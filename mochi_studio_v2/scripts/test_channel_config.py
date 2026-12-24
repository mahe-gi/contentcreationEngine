#!/usr/bin/env python3
"""Offline unit tests for channel-independent configuration & fresh-install isolation."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import channel_config as cc


class TestChannelConfigIsolation(unittest.TestCase):
    def test_init_fresh_channel_starts_paused_and_isolated(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            res = cc.init_fresh_channel(
                root,
                channel_id="demo_history",
                channel_name="Demo History Bites",
                instagram_handle="demohistory",
                niche="world_history",
                port=4810,
                task_prefix="DemoHistory",
                r2_bucket="demo-history-media",
            )
            self.assertTrue(res["ok"])
            self.assertTrue(res["publishing_paused"])
            self.assertEqual(cc.get_dashboard_port(root), 4810)
            self.assertEqual(cc.get_task_prefix(root), "DemoHistory")
            self.assertEqual(cc.get_instagram_handle(root), "@demohistory")
            self.assertEqual(cc.get_expected_username(root), "demohistory")
            self.assertEqual(cc.get_r2_bucket(root), "demo-history-media")
            self.assertEqual(cc.get_r2_staging_prefix(root), "demo_history-staging/")

            ep = json.loads((root / "episode_history.json").read_text(encoding="utf-8"))
            ch = json.loads((root / "character_history.json").read_text(encoding="utf-8"))
            cal = json.loads((root / "content_calendar.json").read_text(encoding="utf-8"))
            st = json.loads((root / "automation_state.json").read_text(encoding="utf-8"))
            pl = json.loads((root / "publishing_log.json").read_text(encoding="utf-8"))
            self.assertEqual(ep["next_episode_number"], 1)
            self.assertEqual(ep["episodes"], [])
            self.assertEqual(ch["next_character_number"], 1)
            self.assertEqual(ch["episodes"], [])
            self.assertEqual(cal["daily_packs"], [])
            self.assertEqual(cal["weekly_quizzes"], [])
            self.assertTrue(st["paused"])
            self.assertFalse(st["character_series"]["enabled"])
            self.assertEqual(pl["slots"], {})

    def test_does_not_overwrite_existing_state_without_flag(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cc.init_fresh_channel(root, channel_id="c1", channel_name="C1", instagram_handle="@c1", port=4811)
            ep_path = root / "episode_history.json"
            ep_path.write_text(json.dumps({"next_episode_number": 9, "episodes": [{"episode_id": "008"}]}), encoding="utf-8")
            cc.init_fresh_channel(root, channel_id="c1", channel_name="C1", instagram_handle="@c1", port=4811)
            ep_after = json.loads(ep_path.read_text(encoding="utf-8"))
            self.assertEqual(ep_after["next_episode_number"], 9)


if __name__ == "__main__":
    unittest.main()
