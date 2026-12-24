#!/usr/bin/env python3
"""35+ regression tests for centralized bilingual TTS splitting, forbidden-artifact
scanning, final-MP4 Audio QC gate, and approval/publish blocking."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from approval_dashboard import apply_dashboard_action
from audio_qc import check_pack_audio_qc_valid, sha256_file
from bilingual_tts import (
    assert_no_japanese_in_english,
    contains_japanese,
    expand_episode_segments,
    scan_transcript_for_tts_artifacts,
    split_mixed_narration,
)
from instagram_publisher import publish_slot

MIXED_CASES = [
    "Quick check! At checkout, 大丈夫です means:",
    "A cashier offers you a bag. You reply 大丈夫です. What do you mean?",
    "Checking on a friend? Say 大丈夫？ with a gentle rising tone.",
    "Use すみません to say excuse me, sorry, or thank you.",
    "In Japanese, いただきます doesn't literally mean let's eat!",
    "After finishing your meal, say ごちそうさまでした.",
    "What does 木漏れ日 describe in English?",
    "Put two trees together and you get 林, then three makes 森.",
    "Remember 木 from episode one — it means tree!",
    "Person 亻 plus tree 木 gives you 休む, to rest.",
    "Combine flower 花 and fire 火 to get 花火!",
    "Reverse 花火 and you get 火花, meaning a spark.",
    "On the left is 日 (sun) and on the right is 月 (moon).",
    "Together 日 and 月 help you remember 明るい!",
    "In Tokyo stations, look for 出口 to find the exit.",
    "The opposite of 出口 is 入口, the entrance.",
    "Don't shout 何？！ at strangers in Japan!",
    "A polite way to ask what is 何ですか.",
    "Katakana キ sounds just like the English word key.",
    "Try reading カタカナ signs on your next trip.",
    "Order coffee with これ、お願いします please!",
    "At a ramen shop, say すみません、お水をお願いします.",
    "Casual わかんない differs from polite わかりません.",
    "Friends might say うまっ！ instead of おいしいです.",
    "Before entering a home, take off your shoes and say おじゃまします.",
    "A softer refusal than いいえ is 大丈夫です.",
    "Quiz: Which character means mountain — 山, 川, or 木?",
    "Option A is 山, option B is 川, and option C is 火.",
    "Does 明るい mean bright or dark?",
    "Save よろしくお願いします for meeting new coworkers!",
    "Comment below: would you use 大丈夫？ or 大丈夫です?",
    "What is the reading of 休む?",
    "Tap save to remember すみません and 大丈夫です!",
    "Follow @mochiteaches for more 毎日 Japanese stories!",
    "Review: 「大丈夫です」 is polite, while 「大丈夫？」 is casual.",
]


class TestBilingualTTSAndAudioQC(unittest.TestCase):
    def test_35_mixed_language_cases_never_leak_jp_to_english(self):
        self.assertGreaterEqual(len(MIXED_CASES), 30)
        for text in MIXED_CASES:
            with self.subTest(text=text):
                pieces = split_mixed_narration(text)
                self.assertGreaterEqual(len(pieces), 2, f"Expected split for: {text}")
                langs = {p["lang"] for p in pieces}
                self.assertIn("ja", langs)
                for p in pieces:
                    if p["lang"] == "en":
                        # ABSOLUTE INVARIANT: zero kanji/hiragana/katakana in English TTS!
                        assert_no_japanese_in_english(p["speak_text"])
                        self.assertFalse(contains_japanese(p["speak_text"]))
                    else:
                        self.assertTrue(len(p["speak_text"]) > 0)

    def test_daijoubu_question_vs_polite_readings(self):
        q = split_mixed_narration("Ask a friend 大丈夫？ casually.")
        ja_q = [p for p in q if p["lang"] == "ja"][0]
        self.assertEqual(ja_q["text"], "大丈夫？")
        self.assertEqual(ja_q["speak_text"], "だいじょうぶ？")

        p = split_mixed_narration("Reply 大丈夫です at checkout.")
        ja_p = [x for x in p if x["lang"] == "ja"][0]
        self.assertEqual(ja_p["text"], "大丈夫です")
        self.assertEqual(ja_p["speak_text"], "だいじょうぶです")

    def test_hard_guard_raises_on_japanese_in_english_tts(self):
        with self.assertRaises(ValueError):
            assert_no_japanese_in_english("Quick check! At checkout, 大丈夫です means:")
        with self.assertRaises(ValueError):
            assert_no_japanese_in_english("Katakana キ sounds like key")
        with self.assertRaises(ValueError):
            assert_no_japanese_in_english("Try いただきます today")

    def test_expand_episode_segments_preserves_order_and_splits_quiz(self):
        segs = [
            {"id": "s1", "scene": 1, "lang": "en", "text": "Hello!", "pause_after": 0.2},
            {"id": "s5_quiz", "scene": 5, "lang": "en", "text": "A cashier offers you a bag. You reply 大丈夫です. What do you mean?", "pause_after": 1.8},
        ]
        out = expand_episode_segments(segs)
        self.assertEqual(len(out), 4)
        self.assertEqual([x["lang"] for x in out], ["en", "en", "ja", "en"])
        self.assertEqual(out[2]["speak_text"], "だいじょうぶです")
        self.assertEqual(out[3]["pause_after"], 1.8)

    def test_artifact_scanner_catches_bad_transcripts(self):
        bad = "Quick check at checkout. Chinese letter, Chinese letter, Chinese letter, Japanese letter, Japanese letter means."
        hits = scan_transcript_for_tts_artifacts(bad)
        self.assertTrue(len(hits) >= 2)
        self.assertEqual(scan_transcript_for_tts_artifacts("A cashier offers you a bag. You reply daijoubu desu."), [])
        self.assertTrue(len(scan_transcript_for_tts_artifacts("Unexpected Chinese character here")) >= 1)
        self.assertTrue(len(scan_transcript_for_tts_artifacts("Reads Unicode symbol")) >= 1)

    def test_qc_gate_blocks_failed_and_stale_approval_and_publish(self):
        tmp = Path(tempfile.mkdtemp(prefix="mochi_aqc_gate_"))
        try:
            pack = tmp / "daily_content" / "2026-12-25"
            reel_dir = pack / "03_Reel_1930"
            reel_dir.mkdir(parents=True)
            mp4 = reel_dir / "upload_ready.mp4"
            mp4.write_bytes(b"FAKE_MP4_BYTES_V1")
            mf = {
                "date": "2026-12-25",
                "approval_status": "pending_approval",
                "publishing_status": "not_published",
                "slots": [
                    {
                        "slot_id": "03_Reel_1930",
                        "slot_key": "2026-12-25|03_Reel_1930|EP099|reel",
                        "content_type": "reel",
                        "episode_id": "EP099",
                        "scheduled_at_iso": "2026-12-25T19:30:00+05:30",
                        "media_paths": ["03_Reel_1930/upload_ready.mp4"],
                        "approval_status": "pending_approval",
                        "published_confirmed": False,
                    }
                ],
            }
            (pack / "manifest.json").write_text(json.dumps(mf, indent=2), encoding="utf-8")

            # 1. Failed audio QC MUST block approval in dashboard!
            (pack / "audio_qc_report.json").write_text(json.dumps({
                "mp4_sha256": sha256_file(mp4),
                "passed": False,
                "artifact_hits": [{"phrase": "Chinese letter"}],
            }), encoding="utf-8")
            with self.assertRaises(ValueError):
                apply_dashboard_action(tmp, "approve_slot", {"pack_id": "2026-12-25", "slot_id": "03_Reel_1930"})

            # 2. Passing QC matches MP4 SHA -> allowed; changing MP4 invalidates QC!
            (pack / "audio_qc_report.json").write_text(json.dumps({
                "mp4_sha256": sha256_file(mp4),
                "passed": True,
                "artifact_hits": [],
            }), encoding="utf-8")
            ok1, _ = check_pack_audio_qc_valid(pack, mf["slots"][0])
            self.assertTrue(ok1)

            mp4.write_bytes(b"FAKE_MP4_BYTES_V2_MODIFIED")
            ok2, msg2 = check_pack_audio_qc_valid(pack, mf["slots"][0])
            self.assertFalse(ok2)
            self.assertIn("Stale", msg2)

            # 3. Even if manifest were marked approved, publisher MUST block stale/failed QC!
            mf["approval_status"] = "approved"
            mf["slots"][0]["approval_status"] = "approved"
            (pack / "manifest.json").write_text(json.dumps(mf, indent=2), encoding="utf-8")
            pub_res = publish_slot(tmp, "2026-12-25", "03_Reel_1930", live=False)
            self.assertTrue(pub_res["blocked"])
            self.assertIn("Audio QC gate", pub_res["reason"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
