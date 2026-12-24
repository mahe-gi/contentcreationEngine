#!/usr/bin/env python3
"""Batch render multiple MochiTeaches episodes under mochi_studio_v2/episodes/."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from generate_audio import build_episode_audio
from generate_captions import build_captions
from render_episode import render
from validate_episode import validate

STUDIO_ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    parser = argparse.ArgumentParser(description="Batch-build and render MochiTeaches episodes.")
    parser.add_argument("--episodes", nargs="*", help="Episode folder names (default: all under episodes/).")
    parser.add_argument("--quality", default="looks")
    args = parser.parse_args()

    ep_root = STUDIO_ROOT / "episodes"
    targets = [ep_root / name for name in args.episodes] if args.episodes else sorted(p for p in ep_root.iterdir() if p.is_dir() and (p / "episode.json").exists())

    for ep_dir in targets:
        print(f"\n=== PROCESSING {ep_dir.name} ===")
        build_episode_audio(ep_dir)
        build_captions(ep_dir)
        if not validate(ep_dir):
            print(f"Skipping render for {ep_dir.name} due to validation errors.")
            return 1
        render(ep_dir, quality=args.quality)
    return 0


if __name__ == "__main__":
    sys.exit(main())
