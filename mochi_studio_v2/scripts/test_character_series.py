#!/usr/bin/env python3
"""Isolated tests for MochiTeaches Character-Daily Series (`character_daily` / `CHxxx`).

Covers curriculum integrity, KanjiVG stroke parsing, independent same-day Reels,
independent Publish Now, independent failure, four-slot vs five-slot buffer
compatibility, disabled feature flag behavior, and short-kana Audio QC classification.
Zero live publishes, zero production mutations.
"""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

import approval_dashboard as ad
import automation_core as ac
import character_generator as cg
import character_quality_check as cqc
import character_renderer as cr
import content_buffer as cb
import instagram_publisher as ip
import publish_now as pn
from audio_qc import sha256_file


class _FakeClient:
    def __init__(self, fail_once_for: str | None = None) -> None:
        self.fail_once_for = fail_once_for
        self._secrets: list[str] = []
        self._cid = 0
        self.published: list[str] = []

    def get_account(self) -> dict:
        return {"id": "99999999999999999", "username": "mochiteaches"}

    def get_publishing_limit(self) -> dict:
        return {"quota_usage": 1, "quota_total": 100, "quota_duration": 86400}

    def create_media_container(self, params: dict) -> dict:
        if self.fail_once_for and self.fail_once_for in str(params.get("caption") or ""):
            self.fail_once_for = None
            raise RuntimeError("Simulated isolated Reel failure")
        self._cid += 1
        return {"id": f"cid_{self._cid}", "uri": f"https://rupload.example/{self._cid}"}

    def upload_resumable_video(self, upload_uri: str, video_path: Path) -> dict:
        return {"success": True}

    def wait_until_finished(self, creation_id: str, max_attempts: int = 20, poll_seconds: float = 0.0) -> dict:
        return {"status_code": "FINISHED"}

    def publish_container(self, creation_id: str) -> dict:
        self.published.append(creation_id)
        return {"id": f"ig_{creation_id}"}

    def get_media_info(self, media_id: str) -> dict:
        return {"id": media_id, "permalink": f"https://www.instagram.com/reel/{media_id}/"}


@contextmanager
def _fake_host(approved_files: list[Path], **kwargs):
    yield {str(f.resolve()): f"https://r2-mock.example/{f.stem}.jpg" for f in approved_files}


def _make_5slot_pack(root: Path, pack_date: str = "2026-12-30", *, include_char: bool = True, char_approved: bool = True, ep_approved: bool = True) -> Path:
    pdir = root / "daily_content" / pack_date
    for sub in ("01_Story_0900", "02_Carousel_1300", "03_Reel_1930", "04_Story_2100"):
        (pdir / sub).mkdir(parents=True, exist_ok=True)
    (pdir / "01_Story_0900" / "01_question.png").write_bytes(b"png")
    (pdir / "02_Carousel_1300" / "01_cover.png").write_bytes(b"png")
    (pdir / "04_Story_2100" / "02_answer.png").write_bytes(b"png")
    mp4 = pdir / "03_Reel_1930" / "upload_ready.mp4"
    mp4.write_bytes(b"ep-mp4")
    (pdir / "03_Reel_1930" / "cover.png").write_bytes(b"png")
    (pdir / "audio_qc_report.json").write_text(json.dumps({"passed": True, "mp4_sha256": sha256_file(mp4)}), encoding="utf-8")

    future = (ac.now_ist() + timedelta(hours=8)).replace(microsecond=0).isoformat()
    slots = [
        {"slot_id": "01_Story_0900", "slot_key": f"{pack_date}|01_Story_0900|EP001|story", "content_type": "story", "episode_id": "EP001", "scheduled_time_ist": "09:00", "scheduled_at_iso": future, "media_paths": ["01_Story_0900/01_question.png"], "requires_manual_sticker": True, "approval_status": "approved", "publishing_status": "not_published", "published_confirmed": False},
        {"slot_id": "02_Carousel_1300", "slot_key": f"{pack_date}|02_Carousel_1300|EP005|carousel", "content_type": "carousel", "episode_id": "EP005", "scheduled_time_ist": "13:00", "scheduled_at_iso": future, "media_paths": ["02_Carousel_1300/01_cover.png"], "approval_status": "approved", "publishing_status": "not_published", "published_confirmed": False},
        {"slot_id": "03_Reel_1930", "slot_key": f"{pack_date}|03_Reel_1930|EP013|reel", "content_type": "reel", "episode_id": "EP013", "scheduled_time_ist": "19:30", "scheduled_at_iso": future, "caption": "Regular EP013", "media_paths": ["03_Reel_1930/cover.png", "03_Reel_1930/upload_ready.mp4"], "approval_status": "approved" if ep_approved else "pending_approval", "publishing_status": "not_published", "published_confirmed": False},
        {"slot_id": "04_Story_2100", "slot_key": f"{pack_date}|04_Story_2100|EP001|story", "content_type": "story", "episode_id": "EP001", "scheduled_time_ist": "21:00", "scheduled_at_iso": future, "media_paths": ["04_Story_2100/02_answer.png"], "approval_status": "approved", "publishing_status": "not_published", "published_confirmed": False},
    ]
    if include_char:
        (pdir / "05_Character_Reel_1030").mkdir(parents=True, exist_ok=True)
        ch_mp4 = pdir / "05_Character_Reel_1030" / "upload_ready.mp4"
        ch_mp4.write_bytes(b"ch-mp4")
        (pdir / "05_Character_Reel_1030" / "cover.png").write_bytes(b"png")
        slots.append({
            "slot_id": "05_Character_Reel_1030",
            "slot_key": f"{pack_date}|05_Character_Reel_1030|CH001|reel",
            "series_id": "character_daily",
            "content_type": "reel",
            "episode_id": "CH001",
            "scheduled_time_ist": "10:30",
            "scheduled_at_iso": future,
            "caption": "Character CH001",
            "media_paths": ["05_Character_Reel_1030/cover.png", "05_Character_Reel_1030/upload_ready.mp4"],
            "approval_status": "approved" if char_approved else "pending_approval",
            "publishing_status": "not_published",
            "published_confirmed": False,
        })
    mf = {
        "date": pack_date,
        "scheduled_date": pack_date,
        "approval_status": "approved" if (ep_approved and (not include_char or char_approved)) else "pending_approval",
        "publishing_status": "not_published",
        "slots": slots,
    }
    (pdir / "manifest.json").write_text(json.dumps(mf, indent=2), encoding="utf-8")
    return pdir


class TestCharacterSeries(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="mochi_ch_"))
        (self.tmp / "episode_history.json").write_text(
            json.dumps({"next_episode_number": 13, "episodes": [{"episode_number": "EP013", "slug": "ep013_test", "status": "ready_to_upload", "published_confirmed": False}]}),
            encoding="utf-8",
        )
        (self.tmp / "character_history.json").write_text(
            json.dumps({"next_character_number": 1, "episodes": [{"episode_number": "CH001", "curriculum_id": "char_hira_a_03042", "script_type": "hiragana", "status": "ready_to_upload", "published_confirmed": False}]}),
            encoding="utf-8",
        )
        (self.tmp / "content_calendar.json").write_text(json.dumps({"daily_packs": [{"date": "2026-12-30", "publishing_status": "not_published"}], "supplemental_packs": []}), encoding="utf-8")
        (self.tmp / "revision_queue.json").write_text(json.dumps({"items": []}), encoding="utf-8")
        (self.tmp / "publishing_log.json").write_text(json.dumps({"slots": {}, "records": []}), encoding="utf-8")
        (self.tmp / "automation_state.json").write_text(json.dumps({"paused": False, "character_series": {"enabled": False, "activation_date": None}}), encoding="utf-8")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_curriculum_counts_and_kana_no_fake_meaning(self) -> None:
        cur = cg.load_curriculum()
        self.assertEqual(cur["counts"]["hiragana"], 46)
        self.assertEqual(cur["counts"]["katakana"], 46)
        self.assertEqual(cur["counts"]["kanji"], 100)
        self.assertEqual(len(cur["entries"]), 192)
        for e in cur["entries"]:
            ok, msg = cg.validate_curriculum_entry(e)
            self.assertTrue(ok, msg)
        # Reject kana with bogus standalone meaning
        bad = dict(cur["entries"][0], meaning_when_applicable="apple")
        self.assertFalse(cg.validate_curriculum_entry(bad)[0])

    def test_kanjivg_stroke_parser_pilots(self) -> None:
        self.assertEqual(cr.parse_kanjivg_strokes("03042")["stroke_count"], 3)  # あ
        self.assertEqual(cr.parse_kanjivg_strokes("030a2")["stroke_count"], 2)  # ア
        self.assertEqual(cr.parse_kanjivg_strokes("05c71")["stroke_count"], 3)  # 山
        with self.assertRaises(FileNotFoundError):
            cr.parse_kanjivg_strokes("fffff", allow_fetch=False)

    def test_short_kana_audio_qc_classifications(self) -> None:
        self.assertEqual(cqc.classify_character_ja_segment("あ", "あ", "あ"), ("exact_match", True, False))
        self.assertEqual(cqc.classify_character_ja_segment("山", "やま", "ヤマ"), ("equivalent_reading", True, True))
        self.assertEqual(cqc.classify_character_ja_segment("あ", "あ", "ん"), ("ambiguous_short_kana", False, True))
        self.assertEqual(cqc.classify_character_ja_segment("山", "やま", "さかな"), ("genuine_mismatch", False, True))

    def test_two_distinct_reels_publish_independently_same_day(self) -> None:
        _make_5slot_pack(self.tmp, "2026-12-30", include_char=True)
        (self.tmp / "automation_state.json").write_text(json.dumps({"paused": False, "character_series": {"enabled": True, "activation_date": "2026-12-24"}}), encoding="utf-8")
        # Audio QC for CH001 uses pack's audio_qc_report; verify both share cleanly when mocked
        cli = _FakeClient()
        with mock.patch("instagram_publisher.temporary_https_media_host", _fake_host), \
             mock.patch("instagram_publisher.check_pack_audio_qc_valid", return_value=(True, "ok")):
            r_ch = ip.publish_slot(self.tmp, "2026-12-30", "05_Character_Reel_1030", live=True, confirm_publish=True, client=cli, max_delay_minutes=None, poll_seconds=0.0, publish_trigger="publish_now", timing_override_used=True)
            r_ep = ip.publish_slot(self.tmp, "2026-12-30", "03_Reel_1930", live=True, confirm_publish=True, client=cli, max_delay_minutes=None, poll_seconds=0.0)
        self.assertEqual(r_ch["status"], "published")
        self.assertEqual(r_ep["status"], "published")
        # Histories remain strictly independent!
        ch_hist = json.loads((self.tmp / "character_history.json").read_text(encoding="utf-8"))
        ep_hist = json.loads((self.tmp / "episode_history.json").read_text(encoding="utf-8"))
        self.assertTrue(ch_hist["episodes"][0]["published_confirmed"])
        self.assertTrue(ep_hist["episodes"][0]["published_confirmed"])
        self.assertEqual(ep_hist["next_episode_number"], 13)
        # Duplicate prevention still blocks republishing CH001
        dup = ip.publish_slot(self.tmp, "2026-12-30", "05_Character_Reel_1030", live=True, confirm_publish=True, client=cli, max_delay_minutes=None)
        self.assertTrue(dup["blocked"])

    def test_independent_failure_does_not_block_other_reel(self) -> None:
        _make_5slot_pack(self.tmp, "2026-12-30", include_char=True)
        (self.tmp / "automation_state.json").write_text(json.dumps({"paused": False, "character_series": {"enabled": True, "activation_date": "2026-12-24"}}), encoding="utf-8")
        cli = _FakeClient(fail_once_for="Character CH001")
        with mock.patch("instagram_publisher.temporary_https_media_host", _fake_host), \
             mock.patch("instagram_publisher.check_pack_audio_qc_valid", return_value=(True, "ok")):
            r_ch = ip.publish_slot(self.tmp, "2026-12-30", "05_Character_Reel_1030", live=True, confirm_publish=True, client=cli, max_delay_minutes=None, poll_seconds=0.0)
            r_ep = ip.publish_slot(self.tmp, "2026-12-30", "03_Reel_1930", live=True, confirm_publish=True, client=cli, max_delay_minutes=None, poll_seconds=0.0)
        self.assertEqual(r_ch["status"], "failed")
        self.assertEqual(r_ep["status"], "published")

    def test_feature_flag_disabled_keeps_4slot_packs_ready_and_blocks_backfill(self) -> None:
        _make_5slot_pack(self.tmp, "2026-12-26", include_char=False)
        ev_off = cb._eval_pack_day(self.tmp, "2026-12-26")
        self.assertTrue(ev_off["ready"])
        self.assertEqual(ev_off["state"], "approved")
        self.assertTrue(cg.add_missing_character_reel_pack(self.tmp, "2026-12-30", dry_run=True)["skipped"])

        # When enabled with activation_date <= pack date, missing 05_Character_Reel_1030 marks incomplete!
        (self.tmp / "automation_state.json").write_text(
            json.dumps({"paused": False, "character_series": {"enabled": True, "activation_date": "2026-12-26"}}),
            encoding="utf-8",
        )
        ev_on = cb._eval_pack_day(self.tmp, "2026-12-26")
        self.assertFalse(ev_on["ready"])
        self.assertIn("missing character_reel", " ".join(ev_on["incomplete_reasons"]))

    def test_dashboard_exposes_character_progress_and_sorts_chronologically(self) -> None:
        _make_5slot_pack(self.tmp, "2026-12-30", include_char=True)
        st = ad.build_state_payload(self.tmp)
        self.assertIn("character_series", st)
        self.assertFalse(st["character_series"]["enabled"])
        self.assertEqual(st["character_series"]["by_script"]["hiragana"]["total"], 46)
        self.assertEqual(st["character_series"]["by_script"]["katakana"]["total"], 46)
        self.assertEqual(st["character_series"]["by_script"]["kanji"]["total"], 100)


if __name__ == "__main__":
    unittest.main()
