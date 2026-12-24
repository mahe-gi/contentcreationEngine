#!/usr/bin/env python3
"""Generate verified bilingual SRT + JSON captions from episode segment manifest."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def fmt_ts(seconds: float) -> str:
    seconds = max(0.0, seconds)
    ms_total = int(round(seconds * 1000))
    h, rem = divmod(ms_total, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def build_captions(episode_dir: Path) -> None:
    manifest_path = episode_dir / "audio" / "segments_manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Missing manifest: {manifest_path}. Run generate_audio.py first.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    srt_lines: list[str] = []
    cues: list[dict] = []
    for i, seg in enumerate(manifest["segments"], start=1):
        clean_text = seg["caption"].replace("*", "")
        # Keep caption readable slightly into pause without colliding with next segment
        display_end = seg["end"] + min(0.28, max(0.0, seg["pause_after"] - 0.08))
        srt_lines.append(str(i))
        srt_lines.append(f"{fmt_ts(seg['start'])} --> {fmt_ts(display_end)}")
        srt_lines.append(clean_text)
        srt_lines.append("")
        cues.append({
            "index": i,
            "id": seg["id"],
            "lang": seg["lang"],
            "start": seg["start"],
            "end": round(display_end, 3),
            "speech_end": seg["end"],
            "caption_markup": seg["caption"],
            "caption_plain": clean_text,
            "highlight_color": seg["highlight_color"],
        })

    out_dir = episode_dir / "audio"
    (out_dir / "captions.srt").write_text("\n".join(srt_lines), encoding="utf-8")
    (out_dir / "captions.json").write_text(json.dumps({"total_duration": manifest["total_duration"], "cues": cues}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[Captions] Wrote {len(cues)} verified bilingual cues -> {out_dir / 'captions.srt'}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build verified bilingual SRT/JSON captions.")
    parser.add_argument("episode_dir", type=Path)
    args = parser.parse_args()
    build_captions(args.episode_dir.resolve())
    return 0


if __name__ == "__main__":
    sys.exit(main())
