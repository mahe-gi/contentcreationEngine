#!/usr/bin/env python3
"""Regression & E2E HTTP/API tests for MochiTeaches Studio V3."""

from __future__ import annotations

import http.server
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from approval_dashboard import apply_dashboard_action, make_handler
from studio_ui_v3 import render_studio_v3_html


class TestStudioV3(unittest.TestCase):
    def _seed(self, root: Path) -> None:
        (root / "automation_state.json").write_text(json.dumps({
            "paused": False,
            "character_series": {"enabled": False},
        }), encoding="utf-8")
        (root / "episode_history.json").write_text(json.dumps({"episodes": [
            {"episode_number": "EP005", "title": "Sumimasen", "published_confirmed": True},
        ]}), encoding="utf-8")
        for ds, ap in [("2026-12-25", "pending_approval"), ("2026-12-26", "pending_approval")]:
            pd = root / "daily_content" / ds
            (pd / "02_Carousel_1300").mkdir(parents=True, exist_ok=True)
            (pd / "02_Carousel_1300" / "caption.txt").write_text(
                f"Daily Japanese review: すみません (sumimasen) = excuse me! Plus sneak peek at EP008: 鳥・烏! 🦊\n",
                encoding="utf-8",
            )
            (pd / "manifest.json").write_text(json.dumps({
                "date": ds, "scheduled_date": ds, "approval_status": ap, "publishing_status": "not_published",
                "slots": [
                    {"slot_id": "01_Story_0900", "content_type": "story", "episode_id": "EP002", "scheduled_at_iso": f"{ds}T09:00:00+05:30", "scheduled_time_ist": "09:00", "approval_status": ap, "published_confirmed": False},
                    {"slot_id": "02_Carousel_1300", "content_type": "carousel", "episode_id": "EP005", "scheduled_at_iso": f"{ds}T13:00:00+05:30", "scheduled_time_ist": "13:00", "approval_status": ap, "published_confirmed": False},
                ],
            }), encoding="utf-8")
        (root / "carousel_history.json").write_text(json.dumps({"carousels": [
            {"carousel_id": "car_2026-12-25_ep005", "source_episode": "EP005", "scheduled_date": "2026-12-25", "output_dir": "daily_content/2026-12-25/02_Carousel_1300", "published_confirmed": False},
            {"carousel_id": "car_2026-12-26_ep005", "source_episode": "EP005", "scheduled_date": "2026-12-26", "output_dir": "daily_content/2026-12-26/02_Carousel_1300", "published_confirmed": False},
        ]}), encoding="utf-8")

    def test_v3_html_contains_core_views_and_zero_secrets(self) -> None:
        h = render_studio_v3_html("TOK123")
        for needle in ("Calendar", "Analytics", "Settings", "Approve date", "Post now", "/?ui=legacy", "Character Series"):
            self.assertIn(needle, h)
        for bad in (".env.instagram", ".env.r2", "R2_SECRET_ACCESS_KEY", "IG_ACCESS_TOKEN"):
            self.assertNotIn(bad, h)

    def test_stale_bulk_approve_rejected_and_exact_date_isolated(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._seed(root)
            # Stale expected_slot_keys must fail without mutating anything!
            with self.assertRaises(ValueError):
                apply_dashboard_action(root, "bulk_approve_date", {
                    "date": "2026-12-25",
                    "expected_slot_keys": ["2026-12-25|01_Story_0900"],  # missing carousel
                })
            m25 = json.loads((root / "daily_content" / "2026-12-25" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m25["approval_status"], "pending_approval")

            # Exact expected_slot_keys succeeds for Dec 25 ONLY!
            apply_dashboard_action(root, "bulk_approve_date", {
                "date": "2026-12-25",
                "expected_slot_keys": ["2026-12-25|01_Story_0900", "2026-12-25|02_Carousel_1300"],
            })
            m25_after = json.loads((root / "daily_content" / "2026-12-25" / "manifest.json").read_text(encoding="utf-8"))
            m26_after = json.loads((root / "daily_content" / "2026-12-26" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m25_after["approval_status"], "approved")
            self.assertEqual(m26_after["approval_status"], "pending_approval")

    def test_http_v3_default_legacy_rollback_csrf_and_traversal_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._seed(root)
            token = "TEST_CSRF_V3"
            srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), make_handler(root, token))
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                # Default serves V3
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as r:
                    body = r.read().decode("utf-8")
                    self.assertEqual(r.status, 200)
                    self.assertIn("Studio V3", body)
                # /?ui=legacy serves V2 rollback
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/?ui=legacy", timeout=5) as r:
                    body_leg = r.read().decode("utf-8")
                    self.assertEqual(r.status, 200)
                    self.assertNotIn("Studio V3 · @mochiteaches", body_leg)
                # Missing CSRF rejected with 403
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/action",
                    data=json.dumps({"action": "approve_slot", "pack_id": "2026-12-25", "slot_id": "01_Story_0900"}).encode(),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(req, timeout=5)
                self.assertEqual(ctx.exception.code, 403)
                # Path traversal blocked on /media/ and /character-media/
                for bad_p in ("/media/..%2Fautomation_state.json", "/character-media/..%2F..%2Fautomation_state.json"):
                    with self.assertRaises(urllib.error.HTTPError) as ctx2:
                        urllib.request.urlopen(f"http://127.0.0.1:{port}{bad_p}", timeout=5)
                    self.assertIn(ctx2.exception.code, (403, 404))
            finally:
                srv.shutdown()
                srv.server_close()

    def test_character_preview_date_mapping_and_reference_isolation(self) -> None:
        from character_review import PROPOSED_PREVIEW_DATES, list_character_review_items
        expected = {
            "day_01_hiragana_a": "2026-12-25",
            "day_02_hiragana_i": "2026-12-26",
            "day_03_hiragana_u": "2026-12-27",
            "day_04_hiragana_e": "2026-12-28",
            "day_05_hiragana_o": "2026-12-29",
            "day_06_katakana_a": "2026-12-30",
            "day_07_katakana_i": "2026-12-31",
        }
        self.assertEqual(PROPOSED_PREVIEW_DATES, expected)
        # Run strictly against an isolated temp root (no dependency on live production state!)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "automation_state.json").write_text(
                json.dumps({"character_series": {"enabled": True}}),
                encoding="utf-8",
            )
            batch_dir = root / "mochi_studio_v2" / "character_series" / "review_batches" / "week_01_v2"
            batch_dir.mkdir(parents=True, exist_ok=True)
            entries = []
            for folder in list(expected.keys()) + ["kanji_reference_yama"]:
                fdir = batch_dir / folder
                fdir.mkdir(parents=True, exist_ok=True)
                entries.append({
                    "folder": folder,
                    "character": folder[-1],
                    "script_type": "kanji" if "yama" in folder else "hiragana",
                    "qc_passed": True,
                })
            (batch_dir / "batch_summary.json").write_text(json.dumps({"reels": entries}), encoding="utf-8")
            (root / "character_review_state.json").write_text(
                json.dumps({"items": {"day_01_hiragana_a": {"approval_status": "approved"}}}),
                encoding="utf-8",
            )
            data = list_character_review_items(root)
            self.assertTrue(data["enabled"])
            by_folder = {it["folder"]: it for it in data["items"]}
            for folder, exp_date in expected.items():
                it = by_folder[folder]
                self.assertEqual(it["proposed_date"], exp_date)
                self.assertEqual(it["proposed_time_ist"], "10:30")
                self.assertTrue(it["is_preview"])
                self.assertFalse(it["is_scheduled"])
                self.assertFalse(it["publish_now_eligible"])
                self.assertFalse(it["will_auto_publish"])
            yama = by_folder["kanji_reference_yama"]
            self.assertTrue(yama["is_reference"])
            self.assertIsNone(yama["proposed_date"])
            self.assertFalse(yama["can_approve"])
            self.assertEqual(by_folder["day_01_hiragana_a"]["approval_status"], "approved")

    def test_v3_ui_integrates_character_preview_card_contract(self) -> None:
        h = render_studio_v3_html("TOK123")
        for needle in (
            "Preview — not scheduled",
            "charPreviewToSlot",
            "char_confirm_pronunciation",
            "char_approve",
            "char_reject",
            "openCharCaptionModal",
            "confirmCharRegen",
            "CHAR_PANEL_ONLY_REF",
            "Reference: 山",
            "10:30",
        ):
            self.assertIn(needle, h)


if __name__ == "__main__":
    unittest.main()
