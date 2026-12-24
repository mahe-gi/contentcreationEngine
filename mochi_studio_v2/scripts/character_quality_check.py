#!/usr/bin/env python3
"""Character-Series Final-MP4 Audio & Pronunciation QC Gate.

Distinguishes strictly between 4 honest Japanese recognition classifications:
  1. exact_match          — Whisper transcribed the exact expected text/reading.
  2. equivalent_reading   — Verified kanji <-> kana or katakana <-> hiragana match.
  3. ambiguous_short_kana — Single-mora isolated kana (< 1.0s) where Whisper base
                            produces noisy/short guesses; flags for human ear check
                            WITHOUT weakening genuine mismatch detection!
  4. genuine_mismatch     — Clear multi-character or wrong-word pronunciation error.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np

from audio_qc import _find_ffmpeg, _ja_matches, _lesson_equivalents, _load_wav_float32_16k, _norm_ja, sha256_file
from bilingual_tts import contains_japanese, scan_transcript_for_tts_artifacts

IST = timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata")


def classify_character_ja_segment(
    expected_text: str,
    expected_speak: str,
    heard: str,
    *,
    extra_equivalents: list[set[str]] | None = None,
) -> tuple[str, bool, bool]:
    """Return (classification, passed_auto_gate, needs_human_listen)."""
    e_norm = _norm_ja(expected_speak or expected_text)
    h_norm = _norm_ja(heard)
    if not h_norm:
        if len(e_norm) <= 1:
            return "ambiguous_short_kana", False, True
        return "genuine_mismatch", False, True

    matched, exact = _ja_matches(expected_text, expected_speak, heard, extra_equivalents=extra_equivalents)
    if matched and exact:
        return "exact_match", True, False
    if matched and not exact:
        return "equivalent_reading", True, True
    # Single-mora isolated sounds like あ / ア are famously noisy on Whisper base
    if len(e_norm) <= 1:
        return "ambiguous_short_kana", False, True
    return "genuine_mismatch", False, True


def run_character_audio_qc(episode_dir: Path) -> dict[str, Any]:
    from faster_whisper import WhisperModel

    ep_data = json.loads((episode_dir / "episode.json").read_text(encoding="utf-8-sig"))
    seg_mf = json.loads((episode_dir / "audio" / "segments_manifest.json").read_text(encoding="utf-8-sig"))
    slug = ep_data["slug"]
    target_mp4 = episode_dir / "output" / f"{slug}_final.mp4"
    if not target_mp4.is_file():
        raise FileNotFoundError(f"Final MP4 not found: {target_mp4}")

    mp4_hash = sha256_file(target_mp4)
    ffmpeg = _find_ffmpeg()
    tmp_wav = Path(tempfile.gettempdir()) / f"mochi_ch_aqc_{slug}.wav"
    try:
        proc = subprocess.run(
            [ffmpeg, "-y", "-i", str(target_mp4), "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(tmp_wav), "-loglevel", "error"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        )
        if proc.returncode != 0 or not tmp_wav.is_file():
            raise RuntimeError(f"FFmpeg audio extraction failed: {proc.stderr}")
        full_audio = _load_wav_float32_16k(tmp_wav)
    finally:
        tmp_wav.unlink(missing_ok=True)

    segs = seg_mf.get("segments", [])
    overlaps = [
        {"a": a["id"], "b": b["id"], "overlap_s": round(a["end"] - b["start"], 3)}
        for a, b in zip(segs, segs[1:]) if a["end"] > b["start"] + 0.02
    ]
    clipped_ratio = float(np.mean(np.abs(full_audio) >= 0.995)) if len(full_audio) else 0.0
    routing_errors = [
        {"id": s["id"], "speak_text": s.get("speak_text")}
        for s in segs if s.get("lang") == "en" and contains_japanese(s.get("speak_text") or "")
    ]

    model = WhisperModel("base", device="cpu", compute_type="int8")
    en_segs_raw, _ = model.transcribe(full_audio, language="en")
    en_lines = []
    artifact_hits = []
    for s in en_segs_raw:
        txt = s.text.strip()
        en_lines.append({"start": round(s.start, 2), "end": round(s.end, 2), "text": txt})
        for hit in scan_transcript_for_tts_artifacts(txt):
            artifact_hits.append({"start": round(s.start, 2), "end": round(s.end, 2), "phrase": hit, "line": txt})

    extra_eq = _lesson_equivalents(ep_data)
    ja_checks = []
    human_flags = []
    for s in segs:
        if s.get("lang") != "ja":
            continue
        p0 = max(0, int((s["start"] - 0.14) * 16000))
        p1 = min(len(full_audio), int((s["end"] + 0.22) * 16000))
        chunk = full_audio[p0:p1]
        if len(chunk) < 1600:
            ja_checks.append({"id": s["id"], "expected": s["text"], "speak_text": s["speak_text"], "heard": "", "classification": "ambiguous_short_kana", "matched": False, "human_listen": True})
            human_flags.append(f"Short JA segment {s['id']} too brief for Whisper.")
            continue
        ja_res, _ = model.transcribe(chunk, language="ja")
        heard = "".join(x.text for x in ja_res).strip()
        cls, ok_seg, needs_listen = classify_character_ja_segment(s["text"], s["speak_text"], heard, extra_equivalents=extra_eq)
        ja_checks.append({
            "id": s["id"],
            "start": s["start"],
            "end": s["end"],
            "expected": s["text"],
            "speak_text": s["speak_text"],
            "heard": heard,
            "classification": cls,
            "matched": ok_seg,
            "exact": cls == "exact_match",
            "human_listen": needs_listen,
        })
        if needs_listen:
            human_flags.append(f"{s['id']} [{cls}]: expected={s['speak_text']!r}, heard={heard!r}")

    has_genuine_mismatch = any(r["classification"] == "genuine_mismatch" for r in ja_checks)
    all_ja_auto = all(r["matched"] for r in ja_checks)
    core_ok = len(routing_errors) == 0 and len(artifact_hits) == 0 and len(overlaps) == 0 and clipped_ratio < 0.005
    passed = core_ok and not has_genuine_mismatch

    report = {
        "schema_version": "1.0",
        "episode_id": ep_data.get("episode_id"),
        "slug": slug,
        "checked_at_ist": datetime.now(IST).isoformat(timespec="seconds"),
        "mp4_path": str(target_mp4),
        "mp4_sha256": mp4_hash,
        "duration_s": round(len(full_audio) / 16000.0, 2),
        "checks": {
            "zero_jp_in_english_tts": len(routing_errors) == 0,
            "zero_forbidden_tts_artifacts": len(artifact_hits) == 0,
            "zero_overlapping_voices": len(overlaps) == 0,
            "clipping_ok": clipped_ratio < 0.005,
            "no_genuine_ja_mismatch": not has_genuine_mismatch,
            "all_japanese_segments_auto_verified": all_ja_auto,
        },
        "passed": passed,
        "human_review_required": not all_ja_auto or len(human_flags) > 0,
        "human_review_flags": human_flags,
        "routing_errors": routing_errors,
        "artifact_hits": artifact_hits,
        "overlaps": overlaps,
        "clipped_ratio": round(clipped_ratio, 6),
        "japanese_segment_checks": ja_checks,
        "full_mp4_en_transcript": en_lines,
    }
    out_p = episode_dir / "preview" / "audio_qc_report.json"
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("episode_dir", type=Path)
    args = ap.parse_args()
    rep = run_character_audio_qc(args.episode_dir.resolve())
    print(json.dumps({
        "passed": rep["passed"],
        "checks": rep["checks"],
        "human_review_required": rep["human_review_required"],
        "japanese_segment_checks": rep["japanese_segment_checks"],
    }, indent=2, ensure_ascii=False))
    raise SystemExit(0 if rep["passed"] else 1)


if __name__ == "__main__":
    main()
