#!/usr/bin/env python3
"""Comprehensive isolated sandbox test suite for MochiTeaches daily automation."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from approval_dashboard import apply_dashboard_action, build_state_payload
from auto_daily_generator import generate_daily_pack
from automation_core import (
    LockBusyError,
    atomic_write_json,
    confirm_question_story_posted,
    is_automation_paused,
    process_lock,
    retry_backoff,
    run_daily_backup,
    run_health_check,
    set_automation_paused,
)
from instagram_publisher import publish_slot

IST = timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata")


class _StubClient:
    def __init__(self, *, username="mochiteaches", quota_usage=0, account_exc=None):
        self.username = username
        self.quota_usage = quota_usage
        self.account_exc = account_exc
        self._secrets = ["FAKE_TOK_SECRET_12345"]
        self._seq = 0

    def get_account(self):
        if self.account_exc:
            raise self.account_exc
        return {"id": "99999999999999999", "username": self.username, "name": "Mochi"}

    def get_publishing_limit(self):
        return {"quota_usage": self.quota_usage, "quota_total": 100, "quota_duration": 86400}

    def create_media_container(self, params):
        self._seq += 1
        out = {"id": f"C_{self._seq}"}
        if params.get("upload_type") == "resumable":
            out["uri"] = f"https://rupload.facebook.com/ig-api-upload/v22.0/C_{self._seq}"
        return out

    def upload_resumable_video(self, uri, path):
        return {"success": True}

    def wait_until_finished(self, cid, poll_seconds=0):
        return {"status_code": "FINISHED"}

    def publish_container(self, cid):
        return {"id": f"M_{cid}"}

    def get_media_info(self, mid):
        return {"id": mid, "permalink": f"https://www.instagram.com/p/{mid}/"}


class TestFullAutomationSandbox(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mochi_auto_sbx_"))
        self.date = "2026-12-24"
        self.pack = self.tmp / "daily_content" / self.date
        for sid in ("01_Story_0900", "02_Carousel_1300", "03_Reel_1930", "04_Story_2100"):
            (self.pack / sid).mkdir(parents=True)
        (self.pack / "01_Story_0900" / "01_question.png").write_bytes(b"Q")
        (self.pack / "02_Carousel_1300" / "01_cover.png").write_bytes(b"1")
        (self.pack / "02_Carousel_1300" / "02_lesson.png").write_bytes(b"2")
        (self.pack / "03_Reel_1930" / "upload_ready.mp4").write_bytes(b"MP4")
        (self.pack / "04_Story_2100" / "02_answer.png").write_bytes(b"A")

        atomic_write_json(self.tmp / "content_calendar.json", {
            "category_targets": {"common_mistakes": 0.1, "everyday_japanese": 0.2, "visual_kanji_stories": 0.3},
            "review_intervals_days": {"carousel_reinforce": 1, "story_recall": 3, "weekly_quiz": 7, "difficult_revisit": 14},
            "daily_packs": [{"date": self.date, "approval_status": "approved", "publishing_status": "not_published"}],
        })
        atomic_write_json(self.tmp / "episode_history.json", {
            "next_episode_number": 7,
            "episodes": [
                {"episode_number": "EP005", "slug": "ep005_sumimasen", "series": "Everyday Japanese", "japanese_characters": ["すみません"], "status": "published", "published_confirmed": True, "published_date": "2026-12-22"},
                {"episode_number": "EP006", "slug": "ep006_daijoubu", "series": "Common Mistakes", "japanese_characters": ["大丈夫です"], "status": "ready_to_upload", "published_confirmed": False},
            ],
        })
        atomic_write_json(self.tmp / "story_history.json", {
            "stories": [{"story_id": "s1", "output_dir": f"daily_content/{self.date}", "question_slot": "01_Story_0900", "answer_slot": "04_Story_2100", "status": "ready_to_upload", "published_confirmed": False}],
        })
        atomic_write_json(self.tmp / "publishing_log.json", {"slots": {}, "records": []})
        self._write_manifest("approved", reel_ep="EP007")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _write_manifest(self, approval="approved", reel_ep="EP007"):
        mf = {
            "date": self.date,
            "timezone": "Asia/Kolkata",
            "approval_status": approval,
            "publishing_status": "not_published",
            "slots": [
                {"slot_id": "01_Story_0900", "slot_key": f"{self.date}|01|s", "scheduled_time_ist": "09:00", "scheduled_at_iso": f"{self.date}T09:00:00+05:30", "content_type": "story", "episode_id": "EP005", "media_paths": ["01_Story_0900/01_question.png"], "requires_manual_sticker": True, "approval_status": approval, "published_confirmed": False},
                {"slot_id": "02_Carousel_1300", "slot_key": f"{self.date}|02|c", "scheduled_time_ist": "13:00", "scheduled_at_iso": f"{self.date}T13:00:00+05:30", "content_type": "carousel", "episode_id": "EP005", "media_paths": ["02_Carousel_1300/01_cover.png", "02_Carousel_1300/02_lesson.png"], "caption": "cap", "requires_manual_sticker": False, "approval_status": approval, "published_confirmed": False},
                {"slot_id": "03_Reel_1930", "slot_key": f"{self.date}|03|{reel_ep}|reel", "scheduled_time_ist": "19:30", "scheduled_at_iso": f"{self.date}T19:30:00+05:30", "content_type": "reel", "episode_id": reel_ep, "media_paths": ["03_Reel_1930/upload_ready.mp4"], "caption": "cap", "requires_manual_sticker": False, "approval_status": approval, "published_confirmed": False},
                {"slot_id": "04_Story_2100", "slot_key": f"{self.date}|04|a", "scheduled_time_ist": "21:00", "scheduled_at_iso": f"{self.date}T21:00:00+05:30", "content_type": "story", "episode_id": "EP005", "media_paths": ["04_Story_2100/02_answer.png"], "requires_manual_sticker": False, "approval_status": approval, "published_confirmed": False},
            ],
        }
        atomic_write_json(self.pack / "manifest.json", mf)

    def test_generation_dry_plan_avoids_repeats(self):
        plan = generate_daily_pack(self.tmp, "2026-12-25", dry_plan_only=True)
        self.assertTrue(plan["dry_plan"])
        self.assertNotIn(plan["selected_lesson"], ("sumimasen", "daijoubu"))
        self.assertFalse(plan["credentials_accessed"])
        self.assertIn("engine", plan["gemini_cli"])

    def test_missing_assets_blocked(self):
        (self.pack / "03_Reel_1930" / "upload_ready.mp4").unlink()
        res = publish_slot(self.tmp, self.date, "03_Reel_1930", live=True, confirm_publish=True, client=_StubClient())
        self.assertTrue(res["blocked"])
        self.assertIn("Missing media", res["reason"])

    def test_unapproved_blocked(self):
        self._write_manifest("pending_approval")
        res = publish_slot(self.tmp, self.date, "03_Reel_1930", live=True, confirm_publish=True, client=_StubClient())
        self.assertTrue(res["blocked"])
        self.assertIn("not approved", res["reason"])

    def test_cross_date_ep005_duplicate_blocked(self):
        self._write_manifest("approved", reel_ep="EP005")
        res = publish_slot(self.tmp, self.date, "03_Reel_1930", live=True, confirm_publish=True, client=_StubClient())
        self.assertTrue(res["blocked"])
        self.assertIn("Cross-date duplicate", res["reason"])

    def test_internet_and_expired_token_blocked(self):
        r_net = publish_slot(self.tmp, self.date, "03_Reel_1930", live=True, confirm_publish=True, client=_StubClient(account_exc=ConnectionError("Network unreachable")))
        self.assertTrue(r_net["blocked"])
        r_tok = publish_slot(self.tmp, self.date, "03_Reel_1930", live=True, confirm_publish=True, client=_StubClient(account_exc=RuntimeError("OAuthException code 190: Session has expired")))
        self.assertTrue(r_tok["blocked"])
        self.assertIn("expired", r_tok["reason"].lower())

    def test_missed_schedule_and_early_guard(self):
        late = datetime(2026, 12, 24, 22, 30, tzinfo=IST)
        res_late = publish_slot(self.tmp, self.date, "03_Reel_1930", live=True, confirm_publish=True, client=_StubClient(), max_delay_minutes=120, current_time=late)
        self.assertTrue(res_late["skipped"])
        early = datetime(2026, 12, 24, 18, 0, tzinfo=IST)
        res_early = publish_slot(self.tmp, self.date, "03_Reel_1930", live=True, confirm_publish=True, client=_StubClient(), max_delay_minutes=120, current_time=early)
        self.assertTrue(res_early["blocked"])

    def test_pause_resume_and_concurrent_lock(self):
        set_automation_paused(self.tmp, True, "Emergency test")
        self.assertTrue(is_automation_paused(self.tmp))
        res_p = publish_slot(self.tmp, self.date, "03_Reel_1930", live=True, confirm_publish=True, client=_StubClient())
        self.assertTrue(res_p["blocked"])
        self.assertIn("paused", res_p["reason"].lower())
        set_automation_paused(self.tmp, False)

        # Simulate concurrent process holding lock
        with process_lock(self.tmp, "instagram_publish"):
            res_lock = publish_slot(self.tmp, self.date, "03_Reel_1930", live=True, confirm_publish=True, client=_StubClient())
            self.assertTrue(res_lock["blocked"])
            self.assertIn("Lock", res_lock["reason"])

    def test_stale_lock_recovery_after_restart(self):
        lock_dir = self.tmp / "logs" / "locks"
        lock_dir.mkdir(parents=True, exist_ok=True)
        lp = lock_dir / "instagram_publish.lock"
        lp.write_text(json.dumps({"pid": 999999, "name": "instagram_publish"}), encoding="utf-8")
        old_time = (datetime.now() - timedelta(hours=1)).timestamp()
        os.utime(lp, (old_time, old_time))
        with process_lock(self.tmp, "instagram_publish", timeout_seconds=2.0):
            self.assertTrue(lp.exists())
        self.assertFalse(lp.exists())

    def test_answer_story_requires_manual_question_confirmation(self):
        res_blk = publish_slot(
            self.tmp, self.date, "04_Story_2100",
            live=True, confirm_publish=True, client=_StubClient(),
            media_base_url="https://media.example.test/s", poll_seconds=0,
        )
        self.assertTrue(res_blk["blocked"])
        self.assertIn("question Story has not been confirmed", res_blk["reason"])
        confirm_question_story_posted(self.tmp, self.date, "01_Story_0900")
        res_ok = publish_slot(
            self.tmp, self.date, "04_Story_2100",
            live=True, confirm_publish=True, client=_StubClient(),
            media_base_url="https://media.example.test/s", poll_seconds=0,
        )
        self.assertEqual(res_ok["status"], "published")

    def test_dashboard_edit_invalidates_approval_and_backups(self):
        apply_dashboard_action(self.tmp, "edit_caption", {"pack_id": self.date, "slot_id": "03_Reel_1930", "caption": "Edited caption!", "pinned_comment": "Edited pin"})
        mf = json.loads((self.pack / "manifest.json").read_text(encoding="utf-8"))
        reel = next(s for s in mf["slots"] if s["slot_id"] == "03_Reel_1930")
        self.assertEqual(reel["approval_status"], "pending_approval")
        self.assertEqual(mf["approval_status"], "pending_approval")
        # Editing invalidates approval -> publishing MUST now be blocked!
        res = publish_slot(self.tmp, self.date, "03_Reel_1930", live=True, confirm_publish=True, client=_StubClient())
        self.assertTrue(res["blocked"])
        # Backup & health check
        b = run_daily_backup(self.tmp, force=True)
        self.assertFalse(b["skipped"])
        self.assertGreaterEqual(b["files_copied"], 3)
        st = build_state_payload(self.tmp)
        self.assertEqual(len(st["packs"]), 1)

    def test_backoff_retries_transient_only(self):
        calls = {"n": 0}
        def flaky():
            calls["n"] += 1
            if calls["n"] < 3:
                raise ConnectionError("temp")
            return "ok"
        self.assertEqual(retry_backoff(flaky, attempts=3, base_delay=0.01), "ok")
        self.assertEqual(calls["n"], 3)

    def test_health_check_reports_cleanly(self):
        hc = run_health_check(self.tmp)
        self.assertIn("disk_free_gb", hc)
        self.assertTrue(hc["disk_ok"])

    def test_corrupted_json_backup_recovery(self):
        from automation_core import load_json_with_recovery
        # Create valid backup first
        run_daily_backup(self.tmp, force=True)
        eh_path = self.tmp / "episode_history.json"
        eh_path.write_text("{corrupt json!!!", encoding="utf-8")
        recovered = load_json_with_recovery(eh_path, self.tmp)
        self.assertEqual(recovered["next_episode_number"], 7)
        corrupt_copies = list(self.tmp.glob("episode_history.json.corrupt_*"))
        self.assertEqual(len(corrupt_copies), 1)
        # Re-read confirms disk file is valid JSON again
        reloaded = json.loads(eh_path.read_text(encoding="utf-8"))
        self.assertEqual(reloaded["next_episode_number"], 7)

    def test_publish_succeeded_sync_failure_prevents_duplicate(self):
        from unittest.mock import patch
        client = _StubClient()
        with patch("instagram_publisher.sync_published_state", side_effect=RuntimeError("Simulated local disk write error")):
            res = publish_slot(self.tmp, self.date, "03_Reel_1930", live=True, confirm_publish=True, client=client, poll_seconds=0)
        self.assertEqual(res["status"], "published")
        self.assertTrue(res["sync_pending"])
        self.assertIn("ig_media_id", res)
        # Retry MUST be blocked as duplicate even though local sync failed!
        dup = publish_slot(self.tmp, self.date, "03_Reel_1930", live=True, confirm_publish=True, client=client, poll_seconds=0)
        self.assertTrue(dup["blocked"])
        self.assertIn("Duplicate", dup["reason"])

    def test_insufficient_disk_space_blocks_publish(self):
        from unittest.mock import patch
        from collections import namedtuple
        DU = namedtuple("DU", ["total", "used", "free"])
        low = DU(100 * 1024**3, 99 * 1024**3, int(1.0 * 1024**3))
        with patch("instagram_publisher.shutil.disk_usage", return_value=low):
            res = publish_slot(self.tmp, self.date, "03_Reel_1930", live=True, confirm_publish=True, client=_StubClient())
        self.assertTrue(res["blocked"])
        self.assertIn("Insufficient disk space", res["reason"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
