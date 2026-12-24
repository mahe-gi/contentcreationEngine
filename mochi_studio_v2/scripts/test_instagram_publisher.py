#!/usr/bin/env python3
"""Mocked unit & safety tests for instagram_publisher.py (zero real API POSTs!)."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image

from unittest.mock import MagicMock, patch

from instagram_publisher import (
    MetaIGClient,
    UncertainPublishError,
    classify_publish_results,
    prepare_jpeg_for_meta,
    publish_slot,
    start_allowlist_server,
    temporary_https_media_host,
)

IST = timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata")


class FakeMetaClient:
    """In-memory mock of MetaIGClient — records exact call sequence & order."""

    def __init__(self, username="mochiteaches", quota_usage=0, quota_total=100, uncertain_publish=False):
        self.username = username
        self.quota_usage = quota_usage
        self.quota_total = quota_total
        self.uncertain_publish = uncertain_publish
        self._secrets = ["FAKE_SECRET_TOKEN_XYZ999"]
        self.calls: list[tuple[str, object]] = []
        self._seq = 0

    def get_account(self):
        self.calls.append(("get_account", None))
        return {"id": "99999999999999999", "username": self.username, "name": "Mochi"}

    def get_publishing_limit(self):
        self.calls.append(("get_publishing_limit", None))
        return {"quota_usage": self.quota_usage, "quota_total": self.quota_total, "quota_duration": 86400}

    def create_media_container(self, params):
        self._seq += 1
        cid = f"CONT_{self._seq}"
        self.calls.append(("create_media_container", dict(params)))
        out = {"id": cid}
        if params.get("upload_type") == "resumable":
            out["uri"] = f"https://rupload.facebook.com/ig-api-upload/v22.0/{cid}"
        return out

    def upload_resumable_video(self, upload_uri, video_path):
        self.calls.append(("upload_resumable_video", (upload_uri, Path(video_path).name)))
        return {"success": True}

    def wait_until_finished(self, creation_id, poll_seconds=3.0):
        self.calls.append(("wait_until_finished", creation_id))
        return {"status_code": "FINISHED"}

    def publish_container(self, creation_id):
        self.calls.append(("publish_container", creation_id))
        if self.uncertain_publish:
            raise UncertainPublishError(creation_id, "Simulated HTTP 504 timeout FAKE_SECRET_TOKEN_XYZ999")
        return {"id": f"IG_MEDIA_{creation_id}"}

    def get_media_info(self, media_id):
        self.calls.append(("get_media_info", media_id))
        return {"id": media_id, "permalink": f"https://www.instagram.com/p/{media_id}/"}


class TestInstagramPublisher(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mochi_pub_test_"))
        self.date = "2026-12-23"
        self.pack = self.tmp / "daily_content" / self.date
        for sid in ("01_Story_0900", "02_Carousel_1300", "03_Reel_1930", "04_Story_2100"):
            (self.pack / sid).mkdir(parents=True)

        (self.pack / "01_Story_0900" / "01_question.png").write_bytes(b"PNGQ")
        (self.pack / "02_Carousel_1300" / "01_cover.png").write_bytes(b"PNG1")
        (self.pack / "02_Carousel_1300" / "02_lesson.png").write_bytes(b"PNG2")
        (self.pack / "02_Carousel_1300" / "03_quiz.png").write_bytes(b"PNG3")
        (self.pack / "03_Reel_1930" / "upload_ready.mp4").write_bytes(b"MP4DATA")
        (self.pack / "04_Story_2100" / "02_answer.png").write_bytes(b"PNGA")

        self.write_manifest(approval="approved")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write_manifest(self, approval="approved"):
        mf = {
            "date": self.date,
            "timezone": "Asia/Kolkata",
            "approval_status": approval,
            "publishing_status": "not_published",
            "slots": [
                {"slot_id": "01_Story_0900", "slot_key": "k1", "scheduled_at_iso": f"{self.date}T09:00:00+05:30", "content_type": "story", "media_paths": ["01_Story_0900/01_question.png"], "caption": "", "requires_manual_sticker": True, "approval_status": approval, "published_confirmed": False},
                {"slot_id": "02_Carousel_1300", "slot_key": "k2", "scheduled_at_iso": f"{self.date}T13:00:00+05:30", "content_type": "carousel", "media_paths": ["02_Carousel_1300/01_cover.png", "02_Carousel_1300/02_lesson.png", "02_Carousel_1300/03_quiz.png"], "caption": "Carousel cap #MochiTeaches", "requires_manual_sticker": False, "approval_status": approval, "published_confirmed": False},
                {"slot_id": "03_Reel_1930", "slot_key": "k3", "scheduled_at_iso": f"{self.date}T19:30:00+05:30", "content_type": "reel", "media_paths": ["03_Reel_1930/upload_ready.mp4"], "caption": "Reel cap #MochiTeaches", "requires_manual_sticker": False, "approval_status": approval, "published_confirmed": False},
                {"slot_id": "04_Story_2100", "slot_key": "k4", "scheduled_at_iso": f"{self.date}T21:00:00+05:30", "content_type": "story", "media_paths": ["04_Story_2100/02_answer.png"], "caption": "", "requires_manual_sticker": False, "approval_status": approval, "published_confirmed": False},
            ],
        }
        (self.pack / "manifest.json").write_text(json.dumps(mf, indent=2), encoding="utf-8")

    def test_unapproved_blocked(self):
        self.write_manifest(approval="pending_approval")
        res = publish_slot(self.tmp, self.date, "03_Reel_1930", live=True, confirm_publish=True, client=FakeMetaClient())
        self.assertTrue(res["blocked"])
        self.assertIn("not approved", res["reason"])

    def test_dry_run_default_never_calls_api(self):
        client = FakeMetaClient()
        res = publish_slot(self.tmp, self.date, "03_Reel_1930", client=client)
        self.assertEqual(res["mode"], "dry_run")
        self.assertEqual(client.calls, [])

    def test_manual_sticker_story_skipped(self):
        res = publish_slot(self.tmp, self.date, "01_Story_0900", live=True, confirm_publish=True, client=FakeMetaClient())
        self.assertTrue(res["skipped"])
        self.assertIn("native", res["reason"].lower())

    def test_wrong_username_blocked(self):
        res = publish_slot(self.tmp, self.date, "03_Reel_1930", live=True, confirm_publish=True, client=FakeMetaClient(username="wrong_account"))
        self.assertTrue(res["blocked"])
        self.assertIn("mismatch", res["reason"].lower())

    def test_quota_exceeded_blocked(self):
        res = publish_slot(self.tmp, self.date, "03_Reel_1930", live=True, confirm_publish=True, client=FakeMetaClient(quota_usage=100, quota_total=100))
        self.assertTrue(res["blocked"])
        self.assertIn("quota", res["reason"].lower())

    def test_reel_resumable_upload_and_duplicate_block(self):
        client = FakeMetaClient()
        res = publish_slot(self.tmp, self.date, "03_Reel_1930", live=True, confirm_publish=True, client=client, poll_seconds=0)
        self.assertEqual(res["status"], "published")
        self.assertEqual(res["ig_media_id"], "IG_MEDIA_CONT_1")
        call_names = [c[0] for c in client.calls]
        self.assertEqual(call_names, ["get_account", "get_publishing_limit", "create_media_container", "upload_resumable_video", "wait_until_finished", "publish_container", "get_media_info"])
        # Second attempt MUST be blocked as duplicate!
        dup = publish_slot(self.tmp, self.date, "03_Reel_1930", live=True, confirm_publish=True, client=client, poll_seconds=0)
        self.assertTrue(dup["blocked"])
        self.assertIn("Duplicate", dup["reason"])

    def test_ordered_carousel_and_story_publish(self):
        client = FakeMetaClient()
        res = publish_slot(
            self.tmp, self.date, "02_Carousel_1300",
            live=True, confirm_publish=True, client=client,
            media_base_url="https://media.example.test/slot", poll_seconds=0,
        )
        self.assertEqual(res["status"], "published")
        child_urls = [c[1]["image_url"] for c in client.calls if c[0] == "create_media_container" and c[1].get("is_carousel_item") == "true"]
        self.assertEqual(child_urls, [
            "https://media.example.test/slot/01_cover.jpg",
            "https://media.example.test/slot/02_lesson.jpg",
            "https://media.example.test/slot/03_quiz.jpg",
        ])
        parent_call = [c[1] for c in client.calls if c[0] == "create_media_container" and c[1].get("media_type") == "CAROUSEL"][0]
        self.assertEqual(parent_call["children"], "CONT_1,CONT_2,CONT_3")
        self.assertEqual(parent_call["caption"], "Carousel cap #MochiTeaches")

        st = publish_slot(
            self.tmp, self.date, "04_Story_2100",
            live=True, confirm_publish=True, client=client,
            media_base_url="https://media.example.test/story", poll_seconds=0,
            require_question_story_posted=False,
        )
        self.assertEqual(st["status"], "published")

    def test_uncertain_publish_blocks_retry_and_redacts_secret(self):
        client = FakeMetaClient(uncertain_publish=True)
        res = publish_slot(self.tmp, self.date, "03_Reel_1930", live=True, confirm_publish=True, client=client, poll_seconds=0)
        self.assertEqual(res["status"], "uncertain_manual_check_required")
        self.assertNotIn("FAKE_SECRET_TOKEN_XYZ999", res["error"])
        self.assertIn("[REDACTED]", res["error"])
        retry = publish_slot(self.tmp, self.date, "03_Reel_1930", live=True, confirm_publish=True, client=client, poll_seconds=0)
        self.assertTrue(retry["blocked"])
        self.assertIn("uncertain", retry["reason"].lower())

    def test_allowlist_media_server_isolation(self):
        approved = self.pack / "02_Carousel_1300" / "01_cover.png"
        # Write a real valid RGBA PNG so JPEG conversion + allowlist serving are both verified
        Image.new("RGBA", (64, 64), (233, 137, 64, 180)).save(approved, "PNG")
        server, local_base, rel_routes, tmp_dir = start_allowlist_server([approved], convert_to_jpeg=True)
        try:
            good_url = f"{local_base}{rel_routes[str(approved.resolve())]}"
            self.assertTrue(good_url.endswith(".jpg"))
            with urllib.request.urlopen(good_url, timeout=5) as r:
                self.assertEqual(r.status, 200)
                self.assertEqual(r.headers.get("Content-Type"), "image/jpeg")
                raw = r.read()
                self.assertTrue(raw.startswith(b"\xff\xd8\xff"))
            # Original PNG must remain untouched!
            with Image.open(approved) as orig_im:
                self.assertEqual(orig_im.format, "PNG")
            # Directory listing, traversal, un-tokenized, and .env paths MUST return 404
            for bad in ("/", "/../.env.instagram", "/01_cover.jpg", "/01_cover.png"):
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(f"{local_base}{bad}", timeout=5)
                self.assertEqual(ctx.exception.code, 404)
        finally:
            server.shutdown()
            server.server_close()
            shutil.rmtree(tmp_dir, ignore_errors=True)
        # Staging folder must be deleted automatically
        self.assertFalse(tmp_dir.exists())

    def test_jpeg_conversion_and_schedule_window_guards(self):
        src_png = self.tmp / "rgba_sample.png"
        Image.new("RGBA", (108, 135), (194, 59, 43, 128)).save(src_png, "PNG")
        out_dir = self.tmp / "staged"
        jpg = prepare_jpeg_for_meta(src_png, out_dir)
        self.assertTrue(jpg.exists())
        with Image.open(jpg) as im:
            self.assertEqual(im.format, "JPEG")
            self.assertEqual(im.mode, "RGB")
            self.assertEqual(im.size, (108, 135))
        # Early guard (> 5 min before 19:30 IST)
        early_dt = datetime(2026, 12, 23, 18, 0, tzinfo=IST)
        res_early = publish_slot(
            self.tmp, self.date, "03_Reel_1930",
            live=True, confirm_publish=True, client=FakeMetaClient(),
            max_delay_minutes=120, current_time=early_dt, poll_seconds=0,
        )
        self.assertTrue(res_early["blocked"])
        self.assertIn("Too early", res_early["reason"])
        # Stale/missed guard (> 120 min late after 13:00 IST)
        late_dt = datetime(2026, 12, 23, 16, 0, tzinfo=IST)
        res_late = publish_slot(
            self.tmp, self.date, "02_Carousel_1300",
            live=True, confirm_publish=True, client=FakeMetaClient(),
            max_delay_minutes=120, current_time=late_dt, poll_seconds=0,
        )
        self.assertTrue(res_late["skipped"])
        self.assertIn("Missed schedule window", res_late["reason"])
        # Single-slot isolation: running 04_Story_2100 on time leaves 03_Reel_1930 untouched
        on_time = datetime(2026, 12, 23, 21, 10, tzinfo=IST)
        client = FakeMetaClient()
        res_ok = publish_slot(
            self.tmp, self.date, "04_Story_2100",
            live=True, confirm_publish=True, client=client,
            media_base_url="https://media.example.test/s",
            max_delay_minutes=120, current_time=on_time, poll_seconds=0,
            require_question_story_posted=False,
        )
        self.assertEqual(res_ok["status"], "published")
        mf = json.loads((self.pack / "manifest.json").read_text(encoding="utf-8"))
        reel_slot = next(s for s in mf["slots"] if s["slot_id"] == "03_Reel_1930")
        self.assertFalse(reel_slot["published_confirmed"])

    def test_full_five_file_sync_and_idempotent_reconcile(self):
        # Seed calendar, histories, and revision queue inside isolated temp root
        (self.tmp / "content_calendar.json").write_text(json.dumps({
            "review_intervals_days": {"carousel_reinforce": 1, "story_recall": 3, "weekly_quiz": 7, "difficult_revisit": 14},
            "daily_packs": [{"date": self.date, "approval_status": "approved", "publishing_status": "not_published"}],
        }), encoding="utf-8")
        (self.tmp / "episode_history.json").write_text(json.dumps({
            "episodes": [{"episode_number": "EP005", "slug": "ep005_sumimasen", "status": "ready_to_upload", "published_confirmed": False}],
        }), encoding="utf-8")
        (self.tmp / "carousel_history.json").write_text(json.dumps({
            "carousels": [
                {"carousel_id": "car_ep004", "source_episode": "EP004", "output_dir": "mochi_studio_v2/episodes/ep004/carousel", "status": "published", "published_confirmed": True, "published_date": "2026-12-22"},
                {"carousel_id": "car_recap", "source_episode": "EP001-EP004", "output_dir": f"daily_content/{self.date}/02_Carousel_1300", "scheduled_date": self.date, "status": "ready_to_upload", "published_confirmed": False},
            ],
        }), encoding="utf-8")
        (self.tmp / "story_history.json").write_text(json.dumps({
            "stories": [
                {"story_id": "st_old", "source_episode": "EP004", "output_dir": "mochi_studio_v2/episodes/ep004/stories", "status": "ready_to_upload", "published_confirmed": False},
                {"story_id": "st_new", "source_episode": "EP004", "output_dir": f"daily_content/{self.date}", "question_slot": "01_Story_0900", "answer_slot": "04_Story_2100", "status": "ready_to_upload", "published_confirmed": False},
            ],
        }), encoding="utf-8")
        (self.tmp / "revision_queue.json").write_text(json.dumps({"items": []}), encoding="utf-8")

        # Update manifest episode_id tags so sync matches realistic pack
        mf = json.loads((self.pack / "manifest.json").read_text(encoding="utf-8"))
        mf["slots"][0]["episode_id"] = "EP004"
        mf["slots"][1]["episode_id"] = "EP001-EP004"
        mf["slots"][2]["episode_id"] = "EP005"
        mf["slots"][3]["episode_id"] = "EP004"
        (self.pack / "manifest.json").write_text(json.dumps(mf, indent=2), encoding="utf-8")

        client = FakeMetaClient()
        publish_slot(self.tmp, self.date, "03_Reel_1930", live=True, confirm_publish=True, client=client, poll_seconds=0)
        cal = json.loads((self.tmp / "content_calendar.json").read_text(encoding="utf-8"))
        self.assertEqual(cal["daily_packs"][0]["publishing_status"], "partially_published")
        self.assertEqual(cal["daily_packs"][0]["published_slots"], ["03_Reel_1930"])
        eh = json.loads((self.tmp / "episode_history.json").read_text(encoding="utf-8"))
        self.assertTrue(eh["episodes"][0]["published_confirmed"])
        rq = json.loads((self.tmp / "revision_queue.json").read_text(encoding="utf-8"))
        self.assertEqual(len(rq["items"]), 4)

        # Publish carousel & ensure older EP004 carousel stays intact
        publish_slot(self.tmp, self.date, "02_Carousel_1300", live=True, confirm_publish=True, client=client, media_base_url="https://media.example.test/c", poll_seconds=0)
        ch = json.loads((self.tmp / "carousel_history.json").read_text(encoding="utf-8"))
        self.assertEqual(ch["carousels"][0]["published_date"], "2026-12-22")
        self.assertTrue(ch["carousels"][1]["published_confirmed"])

        # Publish answer Story & ensure pack flips to fully 'published' (only manual sticker slot remains)
        publish_slot(self.tmp, self.date, "04_Story_2100", live=True, confirm_publish=True, client=client, media_base_url="https://media.example.test/s", poll_seconds=0, require_question_story_posted=False)
        cal2 = json.loads((self.tmp / "content_calendar.json").read_text(encoding="utf-8"))
        self.assertEqual(cal2["daily_packs"][0]["publishing_status"], "published")
        sh = json.loads((self.tmp / "story_history.json").read_text(encoding="utf-8"))
        self.assertFalse(sh["stories"][0]["published_confirmed"])
        self.assertTrue(sh["stories"][1]["answer_published_confirmed"])

        # Running reconcile again must NOT duplicate records or queue items
        from instagram_publisher import reconcile_slot
        reconcile_slot(self.tmp, self.date, "03_Reel_1930")
        rq2 = json.loads((self.tmp / "revision_queue.json").read_text(encoding="utf-8"))
        log2 = json.loads((self.tmp / "publishing_log.json").read_text(encoding="utf-8"))
        self.assertEqual(len(rq2["items"]), 4)
        self.assertEqual(len(log2["records"]), 3)

    def test_classify_publish_results_and_exit_codes(self):
        self.assertEqual(classify_publish_results([]), ("dry_run", 0))
        self.assertEqual(classify_publish_results([{"mode": "dry_run"}]), ("dry_run", 0))
        self.assertEqual(classify_publish_results([{"status": "published"}]), ("published", 0))
        self.assertEqual(classify_publish_results([{"skipped": True, "reason": "manual"}]), ("skipped_or_blocked", 3))
        self.assertEqual(classify_publish_results([{"blocked": True, "reason": "unapproved"}]), ("skipped_or_blocked", 3))
        self.assertEqual(classify_publish_results([{"status": "failed", "error": "dns"}]), ("failed", 1))
        self.assertEqual(classify_publish_results([{"status": "uncertain_manual_check_required"}]), ("uncertain", 2))
        self.assertEqual(classify_publish_results([{"status": "published", "sync_pending": True}]), ("uncertain", 2))
        # Precedence: uncertain (2) > failed (1) > published (0) > skipped (3)
        self.assertEqual(classify_publish_results([{"status": "published"}, {"status": "failed"}]), ("failed", 1))
        self.assertEqual(classify_publish_results([{"status": "failed"}, {"status": "uncertain_manual_check_required"}]), ("uncertain", 2))
        self.assertEqual(classify_publish_results([{"status": "published"}, {"skipped": True}]), ("published", 0))

    def test_publish_slot_records_failure_stage_pre_vs_post(self):
        # Pre-publish failure: media host raises before create_media_container
        client = FakeMetaClient()
        with patch("instagram_publisher.temporary_https_media_host", side_effect=RuntimeError("DNS timeout")):
            res_pre = publish_slot(
                self.tmp, self.date, "04_Story_2100",
                live=True, confirm_publish=True, client=client,
                poll_seconds=0, require_question_story_posted=False,
            )
        self.assertEqual(res_pre["status"], "failed")
        self.assertEqual(res_pre["failure_stage"], "pre_publish")
        self.assertIsNone(res_pre["creation_id"])
        self.assertNotIn("create_media_container", [c[0] for c in client.calls])

        # Post-container failure: wait_until_finished fails after container creation
        class PostCreateFailClient(FakeMetaClient):
            def wait_until_finished(self, creation_id, poll_seconds=3.0):
                self.calls.append(("wait_until_finished", creation_id))
                raise RuntimeError("Container processing error")

        res_post = publish_slot(
            self.tmp, self.date, "03_Reel_1930",
            live=True, confirm_publish=True, client=PostCreateFailClient(),
            poll_seconds=0,
        )
        self.assertEqual(res_post["status"], "failed")
        self.assertEqual(res_post["failure_stage"], "post_container_create")
        self.assertEqual(res_post["creation_id"], "CONT_1")

    def test_quick_tunnel_bounded_retry_and_cleanup(self):
        approved = self.pack / "04_Story_2100" / "02_answer.png"
        Image.new("RGBA", (64, 64), (233, 137, 64, 255)).save(approved, "PNG")

        def _make_proc(url: str):
            p = MagicMock()
            p.stdout = iter([f"INF +---- {url} ----+\n", "INF Registered tunnel connection connIndex=0\n"])
            p.poll.return_value = None
            return p

        p1 = _make_proc("https://attempt-one.trycloudflare.com")
        p2 = _make_proc("https://attempt-two.trycloudflare.com")
        with (
            patch("instagram_publisher._find_cloudflared", return_value="cloudflared.exe"),
            patch("instagram_publisher.subprocess.Popen", side_effect=[p1, p2]) as popen_mock,
            patch("instagram_publisher._wait_for_tunnel_dns_and_media", side_effect=[RuntimeError("DNS slow"), {"ready": True}]) as wait_mock,
            patch("instagram_publisher.time.sleep", return_value=None),
        ):
            with temporary_https_media_host([approved], readiness_timeout=60.0, max_tunnel_attempts=2, provider="cloudflare", fallback="disabled", root=self.tmp) as url_map:
                self.assertEqual(len(url_map), 1)
                self.assertIn("https://attempt-two.trycloudflare.com/", next(iter(url_map.values())))
            self.assertEqual(popen_mock.call_count, 2)
            self.assertEqual(wait_mock.call_count, 2)
            p1.terminate.assert_called()
            p2.terminate.assert_called()

        # Exhausting all attempts raises RuntimeError cleanly
        p3 = _make_proc("https://fail-one.trycloudflare.com")
        p4 = _make_proc("https://fail-two.trycloudflare.com")
        with (
            patch("instagram_publisher._find_cloudflared", return_value="cloudflared.exe"),
            patch("instagram_publisher.subprocess.Popen", side_effect=[p3, p4]),
            patch("instagram_publisher._wait_for_tunnel_dns_and_media", side_effect=RuntimeError("DNS failed")),
            patch("instagram_publisher.time.sleep", return_value=None),
        ):
            with self.assertRaises(RuntimeError) as ctx:
                with temporary_https_media_host([approved], readiness_timeout=60.0, max_tunnel_attempts=2, provider="cloudflare", fallback="disabled", root=self.tmp):
                    self.fail("Should not yield when all tunnel attempts fail")
            self.assertIn("failed after 2 attempt(s)", str(ctx.exception))
            p3.terminate.assert_called()
            p4.terminate.assert_called()

    def test_category_balance_respects_explicit_category(self):
        from content_engine import compute_category_balance
        ep_hist = {
            "episodes": [
                {"episode_number": "EP001", "series": "Magical Kanji"},
                {"episode_number": "EP006", "series": "Common Mistakes", "category": "common_mistakes"},
                {"episode_number": "EP007", "series": "Japanese Culture & Phrases", "category": "japanese_culture"},
            ]
        }
        cal = {"category_targets": {"visual_kanji_stories": 0.3, "common_mistakes": 0.1, "japanese_culture": 0.1, "interesting_vocabulary": 0.15}}
        bal = compute_category_balance(ep_hist, cal)
        self.assertEqual(bal["categories"]["visual_kanji_stories"]["count"], 1)
        self.assertEqual(bal["categories"]["common_mistakes"]["count"], 1)
        self.assertEqual(bal["categories"]["japanese_culture"]["count"], 1)
        self.assertEqual(bal["categories"]["interesting_vocabulary"]["count"], 0)

    def test_cli_publish_approved_exit_codes(self):
        import io
        import sys
        import contextlib
        from instagram_publisher import main as pub_main

        cases = [
            ([{"status": "published"}], 0),
            ([{"status": "failed", "error": "boom"}], 1),
            ([{"status": "uncertain_manual_check_required"}], 2),
            ([{"skipped": True, "reason": "manual"}], 3),
        ]
        for mocked_results, expected_rc in cases:
            buf = io.StringIO()
            argv = [
                "instagram_publisher.py", "--root", str(self.tmp),
                "publish-approved", "--date", self.date, "--slot", "03_Reel_1930",
                "--live", "--confirm-publish",
            ]
            with (
                patch.object(sys, "argv", argv),
                patch("instagram_publisher.publish_slot", return_value=mocked_results[0]),
                contextlib.redirect_stdout(buf),
            ):
                with self.assertRaises(SystemExit) as cm:
                    pub_main()
                self.assertEqual(cm.exception.code, expected_rc)
                payload = json.loads(buf.getvalue())
                self.assertEqual(payload["exit_code"], expected_rc)

    def test_verify_doh_dns_ready_accepts_aaaa_and_initial_delay(self):
        from instagram_publisher import _verify_doh_dns_ready, _wait_for_tunnel_dns_and_media

        def _fake_urlopen(req, timeout=6):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            resp = MagicMock()
            if "type=AAAA" in url and "1.1.1.1" in url:
                body = json.dumps({"Status": 0, "Answer": [{"type": 28, "data": "2606:4700::1"}]})
            else:
                body = json.dumps({"Status": 3, "Answer": []})
            resp.read.return_value = body.encode("utf-8")
            resp.__enter__.return_value = resp
            resp.__exit__.return_value = False
            return resp

        with patch("instagram_publisher.urllib.request.urlopen", side_effect=_fake_urlopen):
            self.assertTrue(_verify_doh_dns_ready("example.trycloudflare.com"))

        sleeps: list[float] = []
        with (
            patch("instagram_publisher._verify_doh_dns_ready", return_value=True),
            patch("instagram_publisher.urllib.request.urlopen") as http_mock,
            patch("instagram_publisher.time.sleep", side_effect=lambda s: sleeps.append(s)),
        ):
            r = MagicMock()
            r.status = 200
            r.headers = {"Content-Type": "image/jpeg"}
            r.read.return_value = b"\xff\xd8\xff" + b"0" * 200
            r.__enter__.return_value = r
            r.__exit__.return_value = False
            http_mock.return_value = r
            out = _wait_for_tunnel_dns_and_media(
                "https://ok.trycloudflare.com",
                {str(self.pack / "04_Story_2100" / "02_answer.png"): "https://ok.trycloudflare.com/t/a.jpg"},
                readiness_timeout=60.0,
                initial_dns_delay=8.0,
            )
            self.assertTrue(out["ready"])
            self.assertGreaterEqual(sleeps[0], 8.0)

    def test_dashboard_answer_story_shows_failed_and_uncertain_badges(self):
        from approval_dashboard import _build_unified_catalog

        packs = [
            {
                "pack_id": "2026-12-22",
                "scheduled_date": "2026-12-22",
                "supplemental": False,
                "paired_question_confirmed": True,
                "slots": [
                    {
                        "slot_id": "04_Story_2100",
                        "slot_key": "2026-12-22|04_Story_2100|EP004|story",
                        "scheduled_at_iso": "2026-12-22T21:00:00+05:30",
                        "scheduled_time_ist": "21:00",
                        "approval_status": "approved",
                        "published_confirmed": False,
                    }
                ],
            },
            {
                "pack_id": "2026-12-23",
                "scheduled_date": "2026-12-23",
                "supplemental": False,
                "slots": [
                    {
                        "slot_id": "01_Story_0900",
                        "slot_key": "2026-12-23|01_Story_0900|EP004|story",
                        "scheduled_at_iso": "2026-12-23T09:00:00+05:30",
                        "scheduled_time_ist": "09:00",
                        "approval_status": "approved",
                        "published_confirmed": True,
                    }
                ],
            },
        ]
        stories = [
            {
                "story_id": "st_ep004_sun_quiz",
                "source_episode": "EP004",
                "output_dir": "daily_content/2026-12-23",
                "question_slot": "01_Story_0900",
                "answer_slot": "04_Story_2100",
                "scheduled_date": "2026-12-23",
                "answer_scheduled_date": "2026-12-22",
                "correct_answer": "日",
            }
        ]
        items_fail, _, _ = _build_unified_catalog(
            self.tmp, "2026-12-22", "2026-12-23", packs, [], [], stories,
            [{"slot_key": "2026-12-22|04_Story_2100|EP004|story", "status": "failed", "error": "Cloudflare quick tunnel DNS failed"}],
            {},
        )
        ans_fail = next(it for it in items_fail if it["key"] == "story:st_ep004_sun_quiz:a")
        self.assertEqual(ans_fail["status"], "Failed")
        self.assertIn("Cloudflare tunnel", ans_fail["next_action"])

        items_unc, _, _ = _build_unified_catalog(
            self.tmp, "2026-12-22", "2026-12-23", packs, [], [], stories,
            [{"slot_key": "2026-12-22|04_Story_2100|EP004|story", "status": "uncertain_manual_check_required", "error": "timeout"}],
            {},
        )
        ans_unc = next(it for it in items_unc if it["key"] == "story:st_ep004_sun_quiz:a")
        self.assertEqual(ans_unc["status"], "Needs Verification")

    def test_tailscale_funnel_guards_teardown_and_provider_fallback(self):
        from instagram_publisher import FORBIDDEN_DASHBOARD_LOCAL_PORT, _assert_funnel_safety_cfg, tailscale_funnel_media_host

        # Safety guard blocks port 443 and this channel's configured dashboard port
        dash_port = FORBIDDEN_DASHBOARD_LOCAL_PORT
        with self.assertRaises(RuntimeError):
            _assert_funnel_safety_cfg({"AllowFunnel": {"h.ts.net:443": True}}, "h.ts.net")
        with self.assertRaises(RuntimeError):
            _assert_funnel_safety_cfg(
                {"AllowFunnel": {"h.ts.net:8443": True}, "Web": {"h.ts.net:8443": {"Handlers": {"/": {"Proxy": f"http://127.0.0.1:{dash_port}"}}}}},
                "h.ts.net",
            )
        approved = self.pack / "04_Story_2100" / "02_answer.png"
        Image.new("RGBA", (64, 64), (233, 137, 64, 255)).save(approved, "PNG")
        with self.assertRaises(ValueError):
            with tailscale_funnel_media_host([approved], funnel_port=443):
                self.fail("Must refuse port 443")
        with self.assertRaises(ValueError):
            with tailscale_funnel_media_host([approved], local_port=dash_port):
                self.fail(f"Must refuse dashboard port {dash_port}")

        # Mocked happy path verifies single-port off (never reset!) and clean exit
        ts_calls: list[tuple[str, ...]] = []

        def _fake_ts(_exe: str, *args: str, timeout: float = 20.0):
            ts_calls.append(args)
            r = MagicMock()
            r.returncode = 0
            r.stderr = ""
            if args[:2] == ("status", "--json"):
                r.stdout = json.dumps({"BackendState": "Running", "Self": {"DNSName": "example-host.tailnet.ts.net.", "CapMap": {"funnel": None}}})
            elif args[:3] == ("serve", "status", "--json"):
                funnel_on = any(c[0] == "funnel" and c[-1] != "off" for c in ts_calls) and not any(c[0] == "funnel" and c[-1] == "off" for c in ts_calls)
                r.stdout = json.dumps({
                    "AllowFunnel": {"example-host.tailnet.ts.net:8443": True} if funnel_on else {},
                    "Web": {"example-host.tailnet.ts.net:443": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:4788"}}}},
                })
            else:
                r.stdout = ""
            return r

        with (
            patch("instagram_publisher._find_tailscale", return_value="tailscale.exe"),
            patch("instagram_publisher._run_tailscale", side_effect=_fake_ts),
            patch("instagram_publisher._wait_for_tunnel_dns_and_media", return_value={"ready": True}),
        ):
            with tailscale_funnel_media_host([approved], funnel_port=8443, local_port=0, initial_dns_delay=0) as umap:
                self.assertTrue(next(iter(umap.values())).startswith("https://example-host.tailnet.ts.net:8443/media/"))
        self.assertTrue(any(c[0] == "funnel" and c[-1] == "off" for c in ts_calls))
        self.assertFalse(any("reset" in c for c in ts_calls))

        # Safe pre-publish fallback: cloudflare fails -> tailscale_funnel succeeds
        from contextlib import contextmanager

        @contextmanager
        def _ok_ts(*_a, **_kw):
            yield {"ok": "https://example-host.tailnet.ts.net:8443/media/tok.jpg"}

        @contextmanager
        def _fail_cf(*_a, **_kw):
            raise RuntimeError("CF NXDOMAIN")
            yield {}

        with (
            patch("instagram_publisher._cloudflare_quick_tunnel_host", side_effect=_fail_cf),
            patch("instagram_publisher.tailscale_funnel_media_host", side_effect=_ok_ts),
        ):
            with temporary_https_media_host([approved], provider="cloudflare", fallback="tailscale_funnel", root=self.tmp) as umap:
                self.assertIn("8443", umap["ok"])

        # Never fall back AFTER yield (post-publish exception must propagate without switching providers)
        ts_called = {"n": 0}

        @contextmanager
        def _ok_cf(*_a, **_kw):
            yield {"ok": "https://x.trycloudflare.com/t/a.jpg"}

        @contextmanager
        def _count_ts(*_a, **_kw):
            ts_called["n"] += 1
            yield {"ok": "https://example-host.tailnet.ts.net:8443/media/tok.jpg"}

        with (
            patch("instagram_publisher._cloudflare_quick_tunnel_host", side_effect=_ok_cf),
            patch("instagram_publisher.tailscale_funnel_media_host", side_effect=_count_ts),
        ):
            with self.assertRaises(RuntimeError):
                with temporary_https_media_host([approved], provider="cloudflare", fallback="tailscale_funnel", root=self.tmp):
                    raise RuntimeError("Post-yield error")
        self.assertEqual(ts_called["n"], 0)

    def test_r2_default_fallback_to_cloudflare_pre_publish_only(self):
        from contextlib import contextmanager

        approved = self.pack / "04_Story_2100" / "02_answer.png"
        Image.new("RGBA", (64, 64), (233, 137, 64, 255)).save(approved, "PNG")

        @contextmanager
        def _fail_r2(*_a, **_kw):
            raise RuntimeError("R2 unavailable")
            yield {}

        @contextmanager
        def _ok_cf(*_a, **_kw):
            yield {"ok": "https://fb.trycloudflare.com/t/a.jpg"}

        with (
            patch.dict("os.environ", {}, clear=False),
            patch("instagram_publisher.r2_media_host", side_effect=_fail_r2),
            patch("instagram_publisher._cloudflare_quick_tunnel_host", side_effect=_ok_cf),
        ):
            with temporary_https_media_host([approved], root=self.tmp) as umap:
                self.assertIn("trycloudflare.com", umap["ok"])

    def test_cross_date_story_sync_no_dup_and_dashboard_date_safety(self):
        from approval_dashboard import _build_unified_catalog
        from instagram_publisher import sync_published_state

        # Seed cross-date moved Answer Story pack (2026-12-22) + story_history (output_dir=2026-12-23)
        p22 = self.tmp / "daily_content" / "2026-12-22"
        (p22 / "04_Story_2100").mkdir(parents=True, exist_ok=True)
        (p22 / "manifest.json").write_text(json.dumps({
            "date": "2026-12-22",
            "scheduled_date": "2026-12-22",
            "approval_status": "approved",
            "publishing_status": "not_published",
            "paired_question_confirmed": True,
            "slots": [{
                "slot_id": "04_Story_2100",
                "slot_key": "2026-12-22|04_Story_2100|EP004|story",
                "content_type": "story",
                "episode_id": "EP004",
                "scheduled_time_ist": "21:00",
                "scheduled_at_iso": "2026-12-22T21:00:00+05:30",
                "approval_status": "approved",
                "published_confirmed": False,
                "media_paths": ["04_Story_2100/02_answer.png"],
            }],
        }), encoding="utf-8")
        (self.tmp / "story_history.json").write_text(json.dumps({
            "stories": [{
                "story_id": "st_ep004_sun_quiz",
                "source_episode": "EP004",
                "output_dir": "daily_content/2026-12-23",
                "question_slot": "01_Story_0900",
                "answer_slot": "04_Story_2100",
                "scheduled_date": "2026-12-23",
                "answer_scheduled_date": "2026-12-22",
                "question_published_confirmed": True,
                "question_published_at_ist": "2026-12-22T15:15:12+05:30",
                "status": "ready_to_upload",
                "published_confirmed": False,
            }]
        }), encoding="utf-8")

        sync_published_state(
            self.tmp, "2026-12-22", "04_Story_2100",
            ig_media_id="17913803652398009",
            creation_id="17933085159203042",
            published_at_ist="2026-12-23T00:20:16+05:30",
            permalink="https://www.instagram.com/stories/mochiteaches/4057950412170311332",
        )
        sh = json.loads((self.tmp / "story_history.json").read_text(encoding="utf-8"))
        # Must update existing record in place — ZERO duplicates!
        self.assertEqual(len(sh["stories"]), 1)
        self.assertEqual(sh["stories"][0]["answer_ig_media_id"], "17913803652398009")
        self.assertEqual(sh["stories"][0]["answer_published_at_ist"], "2026-12-23T00:20:16+05:30")

        # Dashboard must dedup legacy duplicate sharing same ig_media_id and never pass date-only as published_at_ist
        legacy_stories = sh["stories"] + [{
            "story_id": "st_legacy_dup",
            "source_episode": "EP004",
            "output_dir": "daily_content/2026-12-22/04_Story_2100",
            "published_confirmed": True,
            "published_date": "2026-12-23",
            "ig_media_id": "17913803652398009",
        }]
        packs = [{
            "pack_id": "2026-12-22",
            "scheduled_date": "2026-12-22",
            "supplemental": False,
            "paired_question_confirmed": True,
            "slots": [{
                "slot_id": "04_Story_2100",
                "slot_key": "2026-12-22|04_Story_2100|EP004|story",
                "approval_status": "approved",
                "published_confirmed": True,
                "published_at_ist": "2026-12-23T00:20:16+05:30",
                "ig_media_id": "17913803652398009",
                "permalink": "https://www.instagram.com/stories/mochiteaches/4057950412170311332",
            }],
        }]
        items, counts, _ = _build_unified_catalog(self.tmp, "2026-12-23", "2026-12-24", packs, [], [], legacy_stories, [], {})
        story_rows = [it for it in items if "Story" in it["format"]]
        self.assertEqual(len(story_rows), 1)
        self.assertEqual(story_rows[0]["format"], "Story (Answer)")
        self.assertEqual(story_rows[0]["published_at_ist"], "2026-12-23T00:20:16+05:30")
        self.assertEqual(story_rows[0]["permalink"], "https://www.instagram.com/stories/mochiteaches/4057950412170311332")
        self.assertEqual(counts["published_automated"], 1)
        self.assertEqual(counts["published_manual"], 0)

        # Standalone published record with date-only value must NOT leak YYYY-MM-DD into published_at_ist
        standalone = [{
            "story_id": "st_date_only",
            "source_episode": "EP004",
            "output_dir": "daily_content/2026-12-22/04_Story_2100",
            "published_confirmed": True,
            "published_date": "2026-12-23",
            "ig_media_id": "999999",
            "creation_id": "888888",
        }]
        items2, _, _ = _build_unified_catalog(self.tmp, "2026-12-23", "2026-12-24", [], [], [], standalone, [], {})
        self.assertIsNone(items2[0]["published_at_ist"])
        self.assertEqual(items2[0]["published_date_ist"], "2026-12-23")
        self.assertEqual(items2[0]["format"], "Story (Answer)")
        self.assertEqual(items2[0]["publish_method"], "Automatic")

        # studio_ui.py must guard fmtDate against bare YYYY-MM-DD and filter future Published today timestamps
        ui_src = (Path(__file__).resolve().parent / "studio_ui.py").read_text(encoding="utf-8")
        self.assertIn(r"/^\d{4}-\d{2}-\d{2}$/.test(s)", ui_src)
        self.assertIn("ms > nowMs", ui_src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
