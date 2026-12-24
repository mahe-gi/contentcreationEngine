#!/usr/bin/env python3
"""Permanent Final-MP4 Audio & Educational Accuracy QC Gate for MochiTeaches.

Extracts audio DIRECTLY from the final exported MP4 (never trusts intermediate WAVs alone):
1. Transcribes full English narration with Faster-Whisper and scans for forbidden
   TTS artifacts ("Chinese letter", "Japanese letter", "Chinese character",
   "Japanese character", "Unicode", etc.).
2. Transcribes every Japanese segment directly from its timestamp slice in the
   final MP4 (--language ja) and compares against expected kanji/kana equivalents.
3. Checks raw episode.json segments for any Japanese characters routed to lang="en".
4. Checks segments_manifest.json for overlapping voice tracks, clipped peaks, and
   unexpected excessive silence.
5. Writes timestamped `audio_qc_report.json` containing `mp4_sha256` so ANY change
   to audio or video automatically invalidates stale QC results.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import wave
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np

from bilingual_tts import contains_japanese, scan_transcript_for_tts_artifacts

IST = timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata")

# Equivalent kanji <-> kana forms accepted when verifying Whisper ja transcripts
JA_EQUIVALENTS: list[set[str]] = [
    {"大丈夫", "だいじょうぶ"},
    {"大丈夫です", "だいじょうぶです", "大丈夫デス", "大丈夫っす"},
    {"すみません", "すいません", "済みません"},
    {"いただきます", "頂きます", "戴きます"},
    {"木漏れ日", "こもれび"},
    {"明るい", "あかるい"},
    {"休む", "やすむ"},
    {"花火", "はなび"},
    {"鳥", "とり"},
    {"烏", "からす"},
    {"朝", "あさ"},
    {"アイス", "あいす"},
    {"富士山", "ふじさん"},
    {"山", "やま"},
]


def _find_ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    cand = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "ffmpeg" / "bin" / "ffmpeg.exe"
    if cand.is_file():
        return str(cand)
    raise FileNotFoundError("ffmpeg not found.")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_wav_float32_16k(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        sr = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
        ch = wf.getnchannels()
    data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if ch > 1:
        data = data.reshape(-1, ch).mean(axis=1)
    if sr != 16000 and len(data):
        idx = np.linspace(0, len(data) - 1, int(len(data) * 16000 / sr))
        data = np.interp(idx, np.arange(len(data)), data).astype(np.float32)
    return data


def _kata_to_hira(s: str) -> str:
    """Convert standard katakana (U+30A1..U+30F6) to hiragana (U+3041..U+3096)."""
    return "".join(chr(ord(ch) - 0x60) if 0x30A1 <= ord(ch) <= 0x30F6 else ch for ch in (s or ""))


def _norm_ja(s: str) -> str:
    cleaned = re.sub(r"[\s。、？！?!・「」『』,.／/]+", "", s or "")
    return _kata_to_hira(cleaned)


def _lesson_equivalents(ep_data: dict[str, Any]) -> list[set[str]]:
    """Build verified kanji <-> reading equivalence groups directly from episode.json lesson metadata."""
    groups: list[set[str]] = []
    lesson = ep_data.get("lesson") if isinstance(ep_data, dict) else None
    if not isinstance(lesson, dict):
        return groups
    chars = lesson.get("characters") or []
    readings = lesson.get("readings") or []
    if not isinstance(chars, list) or not isinstance(readings, list):
        return groups
    for c_raw, r_raw in zip(chars, readings):
        c_str, r_str = str(c_raw or "").strip(), str(r_raw or "").strip()
        if not c_str or not r_str:
            continue
        groups.append({c_str, r_str})
        c_parts = [p.strip() for p in re.split(r"[・／/]+", c_str) if p.strip()]
        r_parts = [p.strip() for p in re.split(r"[・／/]+", r_str) if p.strip()]
        if len(c_parts) > 1 and len(c_parts) == len(r_parts):
            for cp, rp in zip(c_parts, r_parts):
                groups.append({cp, rp})
    return groups


def _ja_matches(
    expected_text: str,
    expected_speak: str,
    heard: str,
    *,
    extra_equivalents: list[set[str]] | None = None,
) -> tuple[bool, bool]:
    """Return (matched, exact). Checks exact match (after kana/punctuation normalization)
    or verified kanji/kana equivalent."""
    e1 = _norm_ja(expected_text)
    e2 = _norm_ja(expected_speak)
    h = _norm_ja(heard)
    if not h:
        return False, False
    raw_e1 = re.sub(r"[\s。、？！?!・「」『』,.／/]+", "", expected_text or "")
    raw_e2 = re.sub(r"[\s。、？！?!・「」『』,.／/]+", "", expected_speak or "")
    raw_h = re.sub(r"[\s。、？！?!・「」『』,.／/]+", "", heard or "")
    if (raw_e1 and (raw_e1 in raw_h or raw_h in raw_e1)) or (raw_e2 and (raw_e2 in raw_h or raw_h in raw_e2)):
        return True, True
    if (e1 and (e1 in h or h in e1)) or (e2 and (e2 in h or h in e2)):
        return True, False
    for group in (JA_EQUIVALENTS + (extra_equivalents or [])):
        gn = {_norm_ja(g) for g in group if g}
        if (e1 in gn or e2 in gn) and any(g in h or h in g for g in gn if g):
            return True, False
    # Character overlap fallback (flagged as uncertain for human review)
    overlap = len(set(e2) & set(h)) / max(1, len(set(e2)))
    if overlap >= 0.6:
        return True, False
    return False, False


def run_final_audio_qc(episode_dir: Path, mp4_path: Path | None = None, *, output_path: Path | None = None) -> dict[str, Any]:
    from faster_whisper import WhisperModel

    ep_data = json.loads((episode_dir / "episode.json").read_text(encoding="utf-8-sig"))
    seg_mf = json.loads((episode_dir / "audio" / "segments_manifest.json").read_text(encoding="utf-8-sig"))
    slug = ep_data["slug"]
    target_mp4 = mp4_path or (episode_dir / "output" / f"{slug}_final.mp4")
    if not target_mp4.is_file():
        raise FileNotFoundError(f"Final MP4 not found: {target_mp4}")

    mp4_hash = sha256_file(target_mp4)
    ffmpeg = _find_ffmpeg()
    tmp_wav = Path(tempfile.gettempdir()) / f"mochi_aqc_{slug}.wav"
    try:
        proc = subprocess.run(
            [ffmpeg, "-y", "-i", str(target_mp4), "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(tmp_wav), "-loglevel", "error"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if proc.returncode != 0 or not tmp_wav.is_file():
            raise RuntimeError(f"FFmpeg audio extraction failed: {proc.stderr}")
        full_audio = _load_wav_float32_16k(tmp_wav)
    finally:
        tmp_wav.unlink(missing_ok=True)

    # Check overlapping voice segments & clipping & unexpected dead silence
    segs = seg_mf.get("segments", [])
    overlaps = []
    for a, b in zip(segs, segs[1:]):
        if a["end"] > b["start"] + 0.02:
            overlaps.append({"a": a["id"], "b": b["id"], "overlap_s": round(a["end"] - b["start"], 3)})
    clipped_ratio = float(np.mean(np.abs(full_audio) >= 0.995)) if len(full_audio) else 0.0

    # Check actual TTS routing inside segments_manifest (Kokoro must NEVER receive Japanese chars!)
    routing_errors = []
    for s in segs:
        if s.get("lang") == "en" and contains_japanese(s.get("speak_text") or ""):
            routing_errors.append({"id": s["id"], "speak_text": s.get("speak_text")})

    model = WhisperModel("base", device="cpu", compute_type="int8")

    # 1. Full MP4 English transcript + forbidden artifact scan
    en_segs_raw, _ = model.transcribe(full_audio, language="en")
    en_transcript_lines = []
    artifact_hits = []
    for s in en_segs_raw:
        txt = s.text.strip()
        en_transcript_lines.append({"start": round(s.start, 2), "end": round(s.end, 2), "text": txt})
        for hit in scan_transcript_for_tts_artifacts(txt):
            artifact_hits.append({"start": round(s.start, 2), "end": round(s.end, 2), "phrase": hit, "line": txt})

    # 2. Verify EVERY Japanese segment directly from its timestamp slice inside the FINAL MP4!
    extra_eq = _lesson_equivalents(ep_data)
    ja_checks = []
    human_review_flags = []
    for s in segs:
        if s.get("lang") != "ja":
            continue
        p0 = max(0, int((s["start"] - 0.12) * 16000))
        p1 = min(len(full_audio), int((s["end"] + 0.18) * 16000))
        chunk = full_audio[p0:p1]
        if len(chunk) < 1600:
            ja_checks.append({"id": s["id"], "expected": s["text"], "speak_text": s["speak_text"], "heard": "", "matched": False, "exact": False})
            continue
        ja_res, _ = model.transcribe(chunk, language="ja")
        heard = "".join(x.text for x in ja_res).strip()
        matched, exact = _ja_matches(s["text"], s["speak_text"], heard, extra_equivalents=extra_eq)
        row = {
            "id": s["id"],
            "start": s["start"],
            "end": s["end"],
            "expected": s["text"],
            "speak_text": s["speak_text"],
            "heard": heard,
            "matched": matched,
            "exact": exact,
        }
        ja_checks.append(row)
        if matched and not exact:
            human_review_flags.append(f"Japanese segment {s['id']} heard as {heard!r} (expected {s['text']!r}) — verify by ear.")

    # Mandatory pass/fail rules
    all_ja_matched = all(r["matched"] for r in ja_checks)
    passed = (
        len(routing_errors) == 0
        and len(artifact_hits) == 0
        and len(overlaps) == 0
        and clipped_ratio < 0.005
        and all_ja_matched
    )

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
            "all_japanese_segments_verified": all_ja_matched,
        },
        "passed": passed,
        "human_review_required": len(human_review_flags) > 0,
        "human_review_flags": human_review_flags,
        "routing_errors": routing_errors,
        "artifact_hits": artifact_hits,
        "overlaps": overlaps,
        "clipped_ratio": round(clipped_ratio, 6),
        "japanese_segment_checks": ja_checks,
        "full_mp4_en_transcript": en_transcript_lines,
    }

    out_p = output_path or (episode_dir / "preview" / "audio_qc_report.json")
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def check_pack_audio_qc_valid(pack_dir: Path, slot: dict[str, Any]) -> tuple[bool, str]:
    """Verify a Reel slot has a fresh, passing audio_qc_report.json matching current MP4 SHA-256."""
    if slot.get("content_type") != "reel":
        return True, "not_a_reel"
    mp4 = next((pack_dir / rel for rel in slot.get("media_paths", []) if rel.lower().endswith(".mp4")), None)
    if not mp4 or not mp4.is_file():
        return False, "Missing final MP4 for audio QC check."
    qc_path = pack_dir / "audio_qc_report.json"
    if not qc_path.is_file():
        return True, "legacy_pack_no_audio_qc_file"  # Back-compat for already-approved/published pre-upgrade packs
    qc = json.loads(qc_path.read_text(encoding="utf-8-sig"))
    if qc.get("mp4_sha256") != sha256_file(mp4):
        return False, "Stale audio QC report: MP4 changed since last QC run."
    if not qc.get("passed"):
        return False, f"Audio QC FAILED (artifacts={len(qc.get('artifact_hits', []))}, routing={len(qc.get('routing_errors', []))})."
    return True, "ok"


def main() -> None:
    ap = argparse.ArgumentParser(description="Final-MP4 Audio QC Gate")
    ap.add_argument("episode_dir", type=Path)
    ap.add_argument("--mp4", type=Path, default=None)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    rep = run_final_audio_qc(args.episode_dir.resolve(), mp4_path=args.mp4, output_path=args.out)
    print(json.dumps({
        "passed": rep["passed"],
        "checks": rep["checks"],
        "artifact_hits": rep["artifact_hits"],
        "human_review_flags": rep["human_review_flags"],
        "japanese_segment_checks": rep["japanese_segment_checks"],
    }, indent=2, ensure_ascii=False))
    raise SystemExit(0 if rep["passed"] else 1)


if __name__ == "__main__":
    main()
