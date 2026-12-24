#!/usr/bin/env python3
"""Isolated test suite covering all 20 rolling content-buffer & quota-safety scenarios.

Zero real multi-day content is generated; zero production files are modified;
zero live AI or Instagram publishing calls are made.
"""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

import approval_dashboard as ad
import automation_core as ac
import content_buffer as cb
from audio_qc import sha256_file
from ig_reconcile import detect_revision_conflicts


def _make_pack(
    root: Path,
    pack_id: str,
    sched_date: str,
    *,
    approval: str = "approved",
    reel_ep: str = "EP010",
    qc_passed: bool = True,
    supplemental: bool = False,
    include_all_slots: bool = True,
) -> Path:
    pdir = root / "daily_content" / pack_id
    (pdir / "03_Reel_1930").mkdir(parents=True, exist_ok=True)
    mp4 = pdir / "03_Reel_1930" / "upload_ready.mp4"
    mp4.write_bytes(b"fake-mp4-bytes")
    (pdir / "audio_qc_report.json").write_text(
        json.dumps({"passed": qc_passed, "duration_s": 18.0, "mp4_sha256": sha256_file(mp4), "human_review_required": not qc_passed}),
        encoding="utf-8",
    )
    slots = [
        {
            "slot_id": "03_Reel_1930",
            "content_type": "reel",
            "episode_id": reel_ep,
            "scheduled_time_ist": "19:30",
            "approval_status": approval,
            "publishing_status": "not_published",
            "published_confirmed": False,
            "media_paths": ["03_Reel_1930/upload_ready.mp4"],
        }
    ]
    if include_all_slots:
        (pdir / "01_Story_0900").mkdir(parents=True, exist_ok=True)
        (pdir / "02_Carousel_1300").mkdir(parents=True, exist_ok=True)
        (pdir / "01_Story_0900" / "01_question.png").write_bytes(b"png")
        (pdir / "02_Carousel_1300" / "01_cover.png").write_bytes(b"png")
        slots.extend([
            {
                "slot_id": "01_Story_0900",
                "content_type": "story",
                "episode_id": reel_ep,
                "scheduled_time_ist": "09:00",
                "approval_status": approval,
                "publishing_status": "not_published",
                "published_confirmed": False,
                "requires_manual_sticker": True,
                "media_paths": ["01_Story_0900/01_question.png"],
            },
            {
                "slot_id": "02_Carousel_1300",
                "content_type": "carousel",
                "episode_id": reel_ep,
                "scheduled_time_ist": "13:00",
                "approval_status": approval,
                "publishing_status": "not_published",
                "published_confirmed": False,
                "media_paths": ["02_Carousel_1300/01_cover.png"],
            },
        ])
    mf = {
        "date": pack_id,
        "scheduled_date": sched_date,
        "supplemental": supplemental,
        "approval_status": approval,
        "publishing_status": "not_published",
        "slots": slots,
    }
    (pdir / "manifest.json").write_text(json.dumps(mf), encoding="utf-8")
    return pdir


def _valid_brief(jp: str, slug: str) -> dict:
    return {
        "slug_base": slug,
        "title": f"Lesson {jp}",
        "category": "everyday_japanese",
        "jp_hero": jp,
        "reading": "てすと",
        "romaji": "tesuto",
        "meaning": "test",
        "hook": f"Know {jp}?",
        "source_url": "https://jisho.org/word/%E3%81%82",
    }


class TestContentBuffer(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="mochi_buf_"))
        self.base = date(2026, 12, 22)
        (self.tmp / "episode_history.json").write_text(
            json.dumps({"episodes": [{"episode_number": "EP005", "slug": "ep005_sumimasen", "japanese_characters": ["すみません"]}]}),
            encoding="utf-8",
        )
        (self.tmp / "revision_queue.json").write_text(json.dumps({"items": []}), encoding="utf-8")
        self.bank = self.tmp / "lesson_bank.json"
        self.bank.write_text(json.dumps({"lessons": [{"slug_base": "fb1", "jp_hero": "水"}, {"slug_base": "fb2", "jp_hero": "山"}]}), encoding="utf-8")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_01_empty_buffer(self) -> None:
        st = cb.compute_buffer_status(self.tmp, base_date=self.base)
        self.assertEqual(st["ready_days"], 0)
        self.assertEqual(st["missing_days"], 3)
        self.assertTrue(st["needs_replenishment"])
        self.assertEqual(st["summary_label"], "0 of 3 upcoming days ready")
        self.assertFalse(st["enabled"])

    def test_02_partial_buffer(self) -> None:
        _make_pack(self.tmp, "2026-12-23", "2026-12-23", approval="approved")
        st = cb.compute_buffer_status(self.tmp, base_date=self.base)
        self.assertEqual(st["ready_days"], 1)
        self.assertEqual(st["missing_days"], 2)
        self.assertTrue(st["needs_replenishment"])
        self.assertEqual(st["summary_label"], "1 of 3 upcoming days ready")

    def test_03_complete_3_day_buffer(self) -> None:
        for d in ("2026-12-23", "2026-12-24", "2026-12-25"):
            _make_pack(self.tmp, d, d, approval="approved")
        st = cb.compute_buffer_status(self.tmp, base_date=self.base)
        self.assertEqual(st["ready_days"], 3)
        self.assertEqual(st["missing_days"], 0)
        self.assertFalse(st["needs_replenishment"])
        self.assertEqual(cb.allocate_missing_dates(self.tmp, "fill_buffer", base_date=self.base), [])

    def test_04_complete_7_day_buffer(self) -> None:
        cb.update_buffer_config(self.tmp, {"target_days": 7, "replenish_threshold": 2})
        for i in range(1, 8):
            ds = f"2026-12-{22 + i:02d}"
            _make_pack(self.tmp, ds, ds, approval="approved")
        st = cb.compute_buffer_status(self.tmp, base_date=self.base)
        self.assertEqual(st["ready_days"], 7)
        self.assertEqual(st["summary_label"], "7 of 7 upcoming days ready")

    def test_05_pending_not_counted_as_ready(self) -> None:
        _make_pack(self.tmp, "2026-12-23", "2026-12-23", approval="pending_approval")
        st = cb.compute_buffer_status(self.tmp, base_date=self.base)
        self.assertEqual(st["generated_days"], 1)
        self.assertEqual(st["pending_approval_days"], 1)
        self.assertEqual(st["approved_days"], 0)
        self.assertEqual(st["ready_days"], 0)

    def test_06_and_07_dec23_and_supplemental_ep006_separate(self) -> None:
        _make_pack(self.tmp, "2026-12-23", "2026-12-23", approval="approved", reel_ep="EP005")
        _make_pack(self.tmp, "2026-12-23_supplemental_ep006", "2026-12-23", approval="approved", reel_ep="EP006", supplemental=True, include_all_slots=False)
        st = cb.compute_buffer_status(self.tmp, base_date=self.base)
        d0 = st["window_days"][0]
        self.assertEqual(d0["date"], "2026-12-23")
        self.assertEqual(d0["ready"], True)
        self.assertEqual(set(d0["pack_ids"]), {"2026-12-23", "2026-12-23_supplemental_ep006"})
        reel_slot = next(s for s in d0["slots_summary"] if s["slot_id"] == "03_Reel_1930")
        self.assertEqual(reel_slot["episode_id"], "EP006")
        # Both manifests remain separate on disk!
        self.assertTrue((self.tmp / "daily_content" / "2026-12-23" / "manifest.json").is_file())
        self.assertTrue((self.tmp / "daily_content" / "2026-12-23_supplemental_ep006" / "manifest.json").is_file())

    def test_08_duplicate_date_never_overwritten(self) -> None:
        _make_pack(self.tmp, "2026-12-23", "2026-12-23", approval="approved")
        dates = cb.allocate_missing_dates(self.tmp, "days_3", base_date=self.base)
        self.assertNotIn("2026-12-23", dates)
        self.assertEqual(dates, ["2026-12-24", "2026-12-25", "2026-12-26"])

    def test_09_and_10_batch_interruption_and_resume(self) -> None:
        created: list[str] = []
        failed_once = [False]

        def flaky_gen(root: Path, ds: str, brief: dict | None) -> dict:
            if ds == "2026-12-25" and not failed_once[0]:
                failed_once[0] = True
                raise RuntimeError("Simulated power drop")
            created.append(ds)
            _make_pack(root, ds, ds, approval="pending_approval")
            return {"ok": True}

        _make_pack(self.tmp, "2026-12-23", "2026-12-23", approval="approved")
        r1 = cb.run_buffer_batch(self.tmp, "fill_buffer", base_date=self.base, day_generator_fn=flaky_gen, fallback_bank_path=self.bank)
        self.assertFalse(r1["ok"])
        self.assertEqual(r1["job"]["status"], "interrupted")
        self.assertEqual(r1["job"]["completed_dates"], ["2026-12-24"])
        self.assertEqual(r1["job"]["remaining_dates"], ["2026-12-25"])

        r2 = cb.run_buffer_batch(self.tmp, "fill_buffer", base_date=self.base, resume_job=True, day_generator_fn=flaky_gen, fallback_bank_path=self.bank)
        self.assertTrue(r2["ok"])
        self.assertEqual(r2["job"]["completed_dates"], ["2026-12-24", "2026-12-25"])
        self.assertEqual(created, ["2026-12-24", "2026-12-25"])  # 2026-12-24 NOT recreated!

    def test_11_and_14_topic_repetition_and_invalid_research(self) -> None:
        raw = [
            _valid_brief("すみません", "ep_dup"),  # already in episode_history!
            {"slug_base": "bad", "jp_hero": "hello"},  # missing fields + non-JP
            _valid_brief("ありがとう", "arigatou"),
            _valid_brief("ありがとう", "arigatou_2"),  # duplicate in batch
        ]
        valid, errs = cb.validate_batch_briefs(raw, self.tmp)
        self.assertEqual(len(valid), 1)
        self.assertEqual(valid[0]["jp_hero"], "ありがとう")
        self.assertEqual(len(errs), 3)

    def test_12_revision_conflict_detected(self) -> None:
        _make_pack(self.tmp, "2026-12-23", "2026-12-23", approval="approved", reel_ep="EP001-EP004")
        (self.tmp / "revision_queue.json").write_text(
            json.dumps({"items": [{"episode_number": "EP005", "stage": "day_1_carousel", "target_format": "carousel", "due_date": "2026-12-23", "status": "pending"}]}),
            encoding="utf-8",
        )
        conflicts = detect_revision_conflicts(self.tmp)
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0]["recommended_deferred_date"], "2026-12-24")

    def test_13_ai_quota_exhaustion_sets_cooldown(self) -> None:
        def quota_fail(dates: list[str]) -> list[dict]:
            raise RuntimeError("HTTP 429 quota exhausted")

        r = cb.run_buffer_batch(
            self.tmp, "next_day", base_date=self.base,
            research_fn=quota_fail,
            day_generator_fn=lambda root, ds, b: (_make_pack(root, ds, ds, approval="pending_approval"), {"ok": True})[1],
            fallback_bank_path=self.bank,
        )
        self.assertTrue(r["ok"])
        st = cb.compute_buffer_status(self.tmp, base_date=self.base)
        self.assertTrue(st["ai_status"]["in_cooldown"])
        self.assertEqual(st["ai_status"]["quota_visibility"], "unavailable_from_provider")

    def test_15_fallback_lesson_exhaustion_postpones(self) -> None:
        empty_bank = self.tmp / "empty_bank.json"
        empty_bank.write_text(json.dumps({"lessons": []}), encoding="utf-8")
        r = cb.run_buffer_batch(self.tmp, "next_day", base_date=self.base, fallback_bank_path=empty_bank)
        self.assertFalse(r["ok"])
        self.assertEqual(r["job"]["status"], "postponed")

    def test_16_low_disk_space_blocks_generation(self) -> None:
        fake_usage = shutil._ntuple_diskusage(100 * 1024**3, 98 * 1024**3, 2 * 1024**3)
        with mock.patch("content_buffer.shutil.disk_usage", return_value=fake_usage):
            r = cb.run_buffer_batch(self.tmp, "next_day", base_date=self.base, fallback_bank_path=self.bank)
            self.assertFalse(r["ok"])
            self.assertIn("disk space", r["reason"].lower())

    def test_17_concurrent_generation_blocked(self) -> None:
        with ac.process_lock(self.tmp, "content_generation"):
            r = cb.run_buffer_batch(self.tmp, "next_day", base_date=self.base, fallback_bank_path=self.bank)
            self.assertFalse(r["ok"])
            self.assertTrue(r["skipped"])

    def test_18_and_19_failed_audio_qc_blocks_buffer_and_bulk_approval(self) -> None:
        _make_pack(self.tmp, "2026-12-23", "2026-12-23", approval="pending_approval", qc_passed=False)
        st = cb.compute_buffer_status(self.tmp, base_date=self.base)
        self.assertEqual(st["window_days"][0]["state"], "incomplete")
        self.assertEqual(st["ready_days"], 0)
        with self.assertRaises(ValueError):
            ad.apply_dashboard_action(self.tmp, "bulk_approve_date", {"date": "2026-12-23"})

        # Passing QC allows explicit bulk approval
        _make_pack(self.tmp, "2026-12-24", "2026-12-24", approval="pending_approval", qc_passed=True)
        res = ad.apply_dashboard_action(self.tmp, "bulk_approve_date", {"date": "2026-12-24"})
        self.assertTrue(res["ok"])
        self.assertEqual(res["approved_count"], 3)

    def test_20_generation_pause_independent_of_publishing(self) -> None:
        cb.set_generation_paused(self.tmp, True, "Saving quota")
        self.assertTrue(cb.is_generation_paused(self.tmp))
        self.assertFalse(ac.is_automation_paused(self.tmp))  # Publishing NOT paused!
        r = cb.run_buffer_batch(self.tmp, "next_day", base_date=self.base, fallback_bank_path=self.bank)
        self.assertFalse(r["ok"])
        self.assertTrue(r["skipped"])
        # Publishing pause does NOT set generation_paused
        cb.set_generation_paused(self.tmp, False)
        ac.set_automation_paused(self.tmp, True, "Hold posts")
        self.assertTrue(ac.is_automation_paused(self.tmp))
        self.assertFalse(cb.is_generation_paused(self.tmp))


if __name__ == "__main__":
    unittest.main()
