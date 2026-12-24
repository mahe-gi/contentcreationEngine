#!/usr/bin/env python3
"""Isolated unit & mocked-publish tests for MochiTeaches Studio "Publish Now".

Zero live Instagram API calls, zero R2 uploads, zero production file mutations.
"""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

import approval_dashboard as ad
import automation_core as ac
import instagram_publisher as ip
import publish_now as pn
from audio_qc import sha256_file


class _FakeClient:
    def __init__(self, *, uncertain: bool = False, fail_create: bool = False) -> None:
        self.uncertain = uncertain
        self.fail_create = fail_create
        self.calls: list[str] = []
        self._cid = 0
        self._secrets: list[str] = []

    def get_account(self) -> dict:
        self.calls.append("get_account")
        return {"id": "99999999999999999", "username": "mochiteaches"}

    def get_publishing_limit(self) -> dict:
        self.calls.append("get_publishing_limit")
        return {"quota_usage": 1, "quota_total": 100, "quota_duration": 86400}

    def create_media_container(self, params: dict) -> dict:
        self.calls.append(f"create:{params.get('media_type') or 'ITEM'}")
        if self.fail_create:
            raise RuntimeError("Simulated pre-publish API rejection")
        self._cid += 1
        return {"id": f"cid_{self._cid}", "uri": f"https://rupload.example/{self._cid}"}

    def upload_resumable_video(self, upload_uri: str, video_path: Path) -> dict:
        self.calls.append("upload_video")
        return {"success": True}

    def wait_until_finished(self, creation_id: str, max_attempts: int = 20, poll_seconds: float = 0.0) -> dict:
        self.calls.append(f"wait:{creation_id}")
        return {"status_code": "FINISHED"}

    def publish_container(self, creation_id: str) -> dict:
        self.calls.append(f"publish:{creation_id}")
        if self.uncertain:
            raise ip.UncertainPublishError(creation_id, "Simulated HTTP 504 timeout")
        return {"id": f"ig_live_{creation_id}"}

    def get_media_info(self, media_id: str) -> dict:
        return {"id": media_id, "permalink": f"https://www.instagram.com/p/{media_id}/"}


@contextmanager
def _fake_media_host(approved_files: list[Path], **kwargs):
    yield {str(f.resolve()): f"https://r2-mock.example/mochiteaches-staging/{f.stem}.jpg" for f in approved_files}


def _make_daily_pack(
    root: Path,
    pack_id: str = "2026-12-23",
    *,
    q_confirmed: bool = False,
    reel_approved: bool = True,
    carousel_approved: bool = True,
    answer_approved: bool = True,
    supplemental_reel_only: bool = False,
    qc_passed: bool = True,
) -> Path:
    pdir = root / "daily_content" / pack_id
    future_iso = (ac.now_ist() + timedelta(hours=10)).replace(microsecond=0).isoformat()
    (pdir / "03_Reel_1930").mkdir(parents=True, exist_ok=True)
    mp4 = pdir / "03_Reel_1930" / "upload_ready.mp4"
    mp4.write_bytes(b"mp4-dummy")
    cov = pdir / "03_Reel_1930" / "cover.png"
    cov.write_bytes(b"\x89PNG\r\n\x1a\n")
    (pdir / "audio_qc_report.json").write_text(
        json.dumps({"passed": qc_passed, "mp4_sha256": sha256_file(mp4), "duration_s": 22.5}),
        encoding="utf-8",
    )

    slots = []
    if not supplemental_reel_only:
        (pdir / "01_Story_0900").mkdir(parents=True, exist_ok=True)
        (pdir / "01_Story_0900" / "01_question.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (pdir / "02_Carousel_1300").mkdir(parents=True, exist_ok=True)
        (pdir / "02_Carousel_1300" / "01_cover.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (pdir / "02_Carousel_1300" / "02_lesson.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (pdir / "04_Story_2100").mkdir(parents=True, exist_ok=True)
        (pdir / "04_Story_2100" / "02_answer.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        slots.extend([
            {
                "slot_id": "01_Story_0900",
                "slot_key": f"{pack_id}|01_Story_0900|EP005|story",
                "content_type": "story",
                "episode_id": "EP005",
                "scheduled_time_ist": "09:00",
                "scheduled_at_iso": future_iso,
                "media_paths": ["01_Story_0900/01_question.png"],
                "requires_manual_sticker": True,
                "approval_status": "approved",
                "publishing_status": "published_manual" if q_confirmed else "not_published",
                "published_confirmed": q_confirmed,
            },
            {
                "slot_id": "02_Carousel_1300",
                "slot_key": f"{pack_id}|02_Carousel_1300|EP005|carousel",
                "content_type": "carousel",
                "episode_id": "EP005",
                "scheduled_time_ist": "13:00",
                "scheduled_at_iso": future_iso,
                "caption": "Carousel caption",
                "media_paths": ["02_Carousel_1300/01_cover.png", "02_Carousel_1300/02_lesson.png"],
                "requires_manual_sticker": False,
                "approval_status": "approved" if carousel_approved else "pending_approval",
                "publishing_status": "not_published",
                "published_confirmed": False,
            },
            {
                "slot_id": "04_Story_2100",
                "slot_key": f"{pack_id}|04_Story_2100|EP005|story",
                "content_type": "story",
                "episode_id": "EP005",
                "scheduled_time_ist": "21:00",
                "scheduled_at_iso": future_iso,
                "media_paths": ["04_Story_2100/02_answer.png"],
                "requires_manual_sticker": False,
                "approval_status": "approved" if answer_approved else "pending_approval",
                "publishing_status": "not_published",
                "published_confirmed": False,
            },
        ])
    slots.append({
        "slot_id": "03_Reel_1930",
        "slot_key": f"{pack_id}|03_Reel_1930|EP006|reel",
        "content_type": "reel",
        "episode_id": "EP006",
        "scheduled_time_ist": "19:30",
        "scheduled_at_iso": future_iso,
        "caption": "Reel caption",
        "media_paths": ["03_Reel_1930/cover.png", "03_Reel_1930/upload_ready.mp4"],
        "requires_manual_sticker": False,
        "approval_status": "approved" if reel_approved else "pending_approval",
        "publishing_status": "not_published",
        "published_confirmed": False,
    })

    all_app = all(s["approval_status"] == "approved" for s in slots)
    mf = {
        "date": pack_id,
        "scheduled_date": "2026-12-23",
        "supplemental": supplemental_reel_only,
        "approval_status": "approved" if all_app else "pending_approval",
        "publishing_status": "not_published",
        "slots": slots,
    }
    (pdir / "manifest.json").write_text(json.dumps(mf, indent=2), encoding="utf-8")
    return pdir


class TestPublishNow(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="mochi_pn_"))
        (self.tmp / "episode_history.json").write_text(
            json.dumps({"episodes": [{"episode_number": "EP006", "slug": "ep006_daijoubu", "status": "ready_to_upload", "published_confirmed": False}]}),
            encoding="utf-8",
        )
        (self.tmp / "carousel_history.json").write_text(
            json.dumps({"carousels": [{"carousel_id": "car_1", "source_episode": "EP005", "output_dir": "daily_content/2026-12-23/02_Carousel_1300", "scheduled_date": "2026-12-23", "published_confirmed": False}]}),
            encoding="utf-8",
        )
        (self.tmp / "story_history.json").write_text(
            json.dumps({"stories": [{"story_id": "st_1", "source_episode": "EP005", "output_dir": "daily_content/2026-12-23", "question_slot": "01_Story_0900", "answer_slot": "04_Story_2100", "scheduled_date": "2026-12-23", "published_confirmed": False}]}),
            encoding="utf-8",
        )
        (self.tmp / "content_calendar.json").write_text(
            json.dumps({
                "daily_packs": [{"date": "2026-12-23", "publishing_status": "not_published"}],
                "supplemental_packs": [{"date": "2026-12-23_supplemental_ep006", "scheduled_date": "2026-12-23", "publishing_status": "not_published"}],
            }),
            encoding="utf-8",
        )
        (self.tmp / "revision_queue.json").write_text(json.dumps({"items": []}), encoding="utf-8")
        (self.tmp / "publishing_log.json").write_text(json.dumps({"slots": {}, "records": []}), encoding="utf-8")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_eligibility_rules(self) -> None:
        _make_daily_pack(self.tmp, "2026-12-23", q_confirmed=False)
        # Manual native-sticker Question Story: unsupported
        q_el = pn.check_publish_now_eligibility(self.tmp, "2026-12-23", "01_Story_0900")
        self.assertFalse(q_el["supported"])
        self.assertFalse(q_el["eligible"])
        # Answer Story without confirmed Question Story: blocked
        a_el = pn.check_publish_now_eligibility(self.tmp, "2026-12-23", "04_Story_2100")
        self.assertTrue(a_el["supported"])
        self.assertFalse(a_el["eligible"])
        self.assertIn("Question Story", a_el["reason"])
        # Reel & Carousel approved: eligible
        self.assertTrue(pn.check_publish_now_eligibility(self.tmp, "2026-12-23", "03_Reel_1930")["eligible"])
        self.assertTrue(pn.check_publish_now_eligibility(self.tmp, "2026-12-23", "02_Carousel_1300")["eligible"])

        # Confirm Q-Story -> Answer Story becomes eligible
        ac.confirm_question_story_posted(self.tmp, "2026-12-23", "01_Story_0900")
        self.assertTrue(pn.check_publish_now_eligibility(self.tmp, "2026-12-23", "04_Story_2100")["eligible"])

        # Retired/moved slot MUST be blocked from both Publish Now and publish_slot
        mf_p = self.tmp / "daily_content" / "2026-12-23" / "manifest.json"
        mf_d = json.loads(mf_p.read_text(encoding="utf-8"))
        for sl in mf_d["slots"]:
            if sl["slot_id"] == "04_Story_2100":
                sl["retired"] = True
                sl["publishing_status"] = "moved_to_2026-12-22"
        mf_p.write_text(json.dumps(mf_d), encoding="utf-8")
        ret_el = pn.check_publish_now_eligibility(self.tmp, "2026-12-23", "04_Story_2100")
        self.assertFalse(ret_el["eligible"])
        self.assertFalse(ret_el["supported"])
        ret_pub = ip.publish_slot(self.tmp, "2026-12-23", "04_Story_2100", live=False)
        self.assertTrue(ret_pub["skipped"])

        # Paused automation blocks Publish Now
        ac.set_automation_paused(self.tmp, True, "Hold")
        self.assertFalse(pn.check_publish_now_eligibility(self.tmp, "2026-12-23", "03_Reel_1930")["eligible"])
        ac.set_automation_paused(self.tmp, False)

    def test_reel_publish_now_overrides_window_syncs_supplemental_and_skips_scheduled_run(self) -> None:
        pack_id = "2026-12-23_supplemental_ep006"
        _make_daily_pack(self.tmp, pack_id, supplemental_reel_only=True)
        fake_cli = _FakeClient()

        # Without Publish Now override, scheduled guard blocks (10h early!)
        early = ip.publish_slot(self.tmp, pack_id, "03_Reel_1930", live=True, confirm_publish=True, client=fake_cli, max_delay_minutes=60)
        self.assertTrue(early["blocked"])
        self.assertIn("Too early", early["reason"])
        self.assertEqual(fake_cli.calls, [])

        def _mocked_pub():
            with mock.patch("instagram_publisher.temporary_https_media_host", _fake_media_host):
                return ip.publish_slot(
                    self.tmp, pack_id, "03_Reel_1930",
                    live=True, confirm_publish=True, client=fake_cli,
                    max_delay_minutes=None, poll_seconds=0.0,
                    publish_trigger="publish_now", timing_override_used=True,
                )

        # Missing confirmation rejected
        with self.assertRaises(ValueError):
            pn.execute_publish_now(self.tmp, pack_id, "03_Reel_1930", confirmed=False, publish_fn=_mocked_pub)

        # Stale slot_key rejected
        with self.assertRaises(ValueError):
            pn.execute_publish_now(self.tmp, pack_id, "03_Reel_1930", expected_slot_key="wrong|key", confirmed=True, publish_fn=_mocked_pub)

        # Explicit Publish Now succeeds and syncs all tracking files including supplemental_packs
        res = pn.execute_publish_now(
            self.tmp, pack_id, "03_Reel_1930",
            expected_slot_key=f"{pack_id}|03_Reel_1930|EP006|reel",
            confirmed=True, publish_fn=_mocked_pub,
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["job"]["status"], "published")
        self.assertTrue(res["job"]["permalink"].startswith("https://"))
        mf = json.loads((self.tmp / "daily_content" / pack_id / "manifest.json").read_text(encoding="utf-8"))
        self.assertTrue(mf["slots"][0]["published_confirmed"])
        self.assertEqual(mf["slots"][0]["publish_trigger"], "publish_now")
        self.assertTrue(mf["slots"][0]["timing_override_used"])
        cal = json.loads((self.tmp / "content_calendar.json").read_text(encoding="utf-8"))
        self.assertEqual(cal["supplemental_packs"][0]["publishing_status"], "published")
        eh = json.loads((self.tmp / "episode_history.json").read_text(encoding="utf-8"))
        self.assertTrue(eh["episodes"][0]["published_confirmed"])
        rq = json.loads((self.tmp / "revision_queue.json").read_text(encoding="utf-8"))
        self.assertEqual(len(rq["items"]), 4)

        # Original scheduled run later skips safely (exit code 3) with NO second publish call!
        calls_before = len(fake_cli.calls)
        sched_res = ip.publish_slot(self.tmp, pack_id, "03_Reel_1930", live=True, confirm_publish=True, client=fake_cli, max_delay_minutes=60)
        self.assertTrue(sched_res["blocked"])
        self.assertIn("Duplicate prevented", sched_res["reason"])
        self.assertEqual(ip.classify_publish_results([sched_res]), ("skipped_or_blocked", 3))
        self.assertEqual(len(fake_cli.calls), calls_before)

    def test_carousel_and_answer_story_publish_now_sync(self) -> None:
        _make_daily_pack(self.tmp, "2026-12-23", q_confirmed=True)
        fake_cli = _FakeClient()

        def _pub_car():
            with mock.patch("instagram_publisher.temporary_https_media_host", _fake_media_host):
                return ip.publish_slot(self.tmp, "2026-12-23", "02_Carousel_1300", live=True, confirm_publish=True, client=fake_cli, max_delay_minutes=None, poll_seconds=0.0, publish_trigger="publish_now", timing_override_used=True)

        r_car = pn.execute_publish_now(self.tmp, "2026-12-23", "02_Carousel_1300", confirmed=True, publish_fn=_pub_car)
        self.assertTrue(r_car["ok"])
        ch = json.loads((self.tmp / "carousel_history.json").read_text(encoding="utf-8"))
        self.assertTrue(ch["carousels"][0]["published_confirmed"])
        self.assertEqual(ch["carousels"][0]["publish_method"], "automatic")

        def _pub_ans():
            with mock.patch("instagram_publisher.temporary_https_media_host", _fake_media_host):
                return ip.publish_slot(self.tmp, "2026-12-23", "04_Story_2100", live=True, confirm_publish=True, client=fake_cli, max_delay_minutes=None, poll_seconds=0.0, publish_trigger="publish_now", timing_override_used=True)

        r_ans = pn.execute_publish_now(self.tmp, "2026-12-23", "04_Story_2100", confirmed=True, publish_fn=_pub_ans)
        self.assertTrue(r_ans["ok"])
        sh = json.loads((self.tmp / "story_history.json").read_text(encoding="utf-8"))
        self.assertTrue(sh["stories"][0]["answer_published_confirmed"])

    def test_uncertain_publish_requires_reconciliation_and_blocks_retry(self) -> None:
        _make_daily_pack(self.tmp, "2026-12-23", q_confirmed=True)
        fake_cli = _FakeClient(uncertain=True)

        def _pub_unc():
            with mock.patch("instagram_publisher.temporary_https_media_host", _fake_media_host):
                return ip.publish_slot(self.tmp, "2026-12-23", "02_Carousel_1300", live=True, confirm_publish=True, client=fake_cli, max_delay_minutes=None, poll_seconds=0.0, publish_trigger="publish_now", timing_override_used=True)

        res = pn.execute_publish_now(self.tmp, "2026-12-23", "02_Carousel_1300", confirmed=True, publish_fn=_pub_unc)
        self.assertFalse(res["ok"])
        self.assertEqual(res["job"]["status"], "uncertain")
        self.assertTrue(res["job"]["requires_reconciliation"])

        # Subsequent eligibility & retry MUST be blocked until manually reconciled
        el = pn.check_publish_now_eligibility(self.tmp, "2026-12-23", "02_Carousel_1300")
        self.assertFalse(el["eligible"])
        self.assertTrue(el.get("requires_reconciliation"))
        with self.assertRaises(ValueError):
            pn.execute_publish_now(self.tmp, "2026-12-23", "02_Carousel_1300", confirmed=True, publish_fn=_pub_unc)

    def test_failure_and_active_lock_blocked(self) -> None:
        _make_daily_pack(self.tmp, "2026-12-23", q_confirmed=True)
        fake_cli = _FakeClient(fail_create=True)

        def _pub_fail():
            with mock.patch("instagram_publisher.temporary_https_media_host", _fake_media_host):
                return ip.publish_slot(self.tmp, "2026-12-23", "02_Carousel_1300", live=True, confirm_publish=True, client=fake_cli, max_delay_minutes=None, poll_seconds=0.0, publish_trigger="publish_now", timing_override_used=True)

        res = pn.execute_publish_now(self.tmp, "2026-12-23", "02_Carousel_1300", confirmed=True, publish_fn=_pub_fail)
        self.assertFalse(res["ok"])
        self.assertEqual(res["job"]["status"], "failed")
        self.assertEqual(res["job"]["failure_stage"], "pre_publish")

        # Active cross-process lock prevents concurrent Publish Now
        with ac.process_lock(self.tmp, "instagram_publish"):
            el = pn.check_publish_now_eligibility(self.tmp, "2026-12-23", "03_Reel_1930")
            self.assertFalse(el["eligible"])
            self.assertIn("progress", el["reason"].lower())

    def test_dashboard_state_and_action_guards_and_ui_presence(self) -> None:
        _make_daily_pack(self.tmp, "2026-12-23", q_confirmed=False)
        st = ad.build_state_payload(self.tmp)
        self.assertIn("publish_job", st)
        slots = {s["slot_id"]: s for s in st["packs"][0]["slots"]}
        self.assertFalse(slots["01_Story_0900"]["publish_now_supported"])
        self.assertTrue(slots["03_Reel_1930"]["publish_now_eligible"])
        self.assertFalse(slots["04_Story_2100"]["publish_now_eligible"])

        # Action without confirmation fails loudly
        with self.assertRaises(ValueError):
            ad.apply_dashboard_action(self.tmp, "publish_now", {"pack_id": "2026-12-23", "slot_id": "03_Reel_1930"})

        html_out = ad._dashboard_html("tok_test")
        for needle in ("Publish Now", "Confirm &amp; Publish", "publish-now-modal", "renderPublishJobBanner", "openPublishNowModal", "btn-publish-now"):
            self.assertIn(needle, html_out)


if __name__ == "__main__":
    unittest.main()
