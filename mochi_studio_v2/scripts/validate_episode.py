#!/usr/bin/env python3
"""Validate MochiTeaches episode configuration, fonts, audio, and HyperFrames composition."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import soundfile as sf


def validate(episode_dir: Path) -> bool:
    errors: list[str] = []
    warnings: list[str] = []

    ep_json = episode_dir / "episode.json"
    if not ep_json.exists():
        print(f"ERROR: missing {ep_json}")
        return False

    ep = json.loads(ep_json.read_text(encoding="utf-8"))
    for key in ["episode_id", "brand", "handle", "title", "lesson", "segments", "quiz"]:
        if key not in ep:
            errors.append(f"Missing required field in episode.json: {key}")

    if ep.get("handle") != "@mochiteaches":
        warnings.append(f"Unexpected handle: {ep.get('handle')}")

    lesson = ep.get("lesson", {})
    n_chars = len(lesson.get("characters", []))
    for k in ["readings", "romaji", "meanings"]:
        if len(lesson.get(k, [])) != n_chars:
            errors.append(f"lesson.{k} length does not match lesson.characters ({n_chars})")

    # Check composition & fonts
    comp_dir = episode_dir / "composition"
    if not (comp_dir / "index.html").exists():
        errors.append(f"Missing composition HTML: {comp_dir / 'index.html'}")
    fonts_dir = comp_dir / "fonts"
    for f in ["fredoka-latin-700-normal.woff2", "nunito-latin-800-normal.woff2", "klee-one-japanese-600-normal.woff2"]:
        if not (fonts_dir / f).exists():
            errors.append(f"Missing local font file: {fonts_dir / f}")

    # Check mastered audio
    mix = episode_dir / "audio" / "final_mix.wav"
    if not mix.exists():
        errors.append(f"Missing mastered audio: {mix}")
    else:
        data, sr = sf.read(str(mix), dtype="float32")
        peak = float(abs(data).max())
        dur = len(data) / sr
        if sr != 48000:
            warnings.append(f"final_mix.wav sample rate is {sr}, expected 48000")
        if peak >= 0.995:
            errors.append(f"final_mix.wav may be clipping (peak={peak:.4f})")
        print(f"Audio OK: {dur:.2f}s | {sr} Hz | peak={peak:.3f}")

    for w in warnings:
        print(f"WARN: {w}")
    for e in errors:
        print(f"ERROR: {e}")

    if not errors:
        print("VALIDATION PASSED (0 errors)")
        return True
    return False


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: validate_episode.py <episode_dir>")
        sys.exit(2)
    sys.exit(0 if validate(Path(sys.argv[1]).resolve()) else 1)
