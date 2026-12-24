#!/usr/bin/env python3
"""Render a MochiTeaches episode with HyperFrames + final BT.709 H.264 High / AAC 48kHz faststart encode + QC."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from quality_check import run_qc

STUDIO_ROOT = Path(__file__).resolve().parent.parent
PROJECT_ROOT = STUDIO_ROOT.parent


def find_bin(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    cand = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "ffmpeg" / "bin" / f"{name}.exe"
    if cand.exists():
        return str(cand)
    raise FileNotFoundError(name)


def find_hyperframes() -> str:
    local = PROJECT_ROOT / "node_modules" / ".bin" / ("hyperframes.cmd" if os.name == "nt" else "hyperframes")
    if local.exists():
        return str(local)
    raise FileNotFoundError(f"hyperframes CLI missing at {local}")


def env_with_ffmpeg() -> dict[str, str]:
    env = os.environ.copy()
    fb = Path(env.get("LOCALAPPDATA", "")) / "Programs" / "ffmpeg" / "bin"
    if fb.is_dir() and str(fb) not in env.get("PATH", ""):
        env["PATH"] = f"{fb};{env.get('PATH', '')}"
    return env


def render(episode_dir: Path, quality: str = "looks", fps: int = 30) -> None:
    ep = json.loads((episode_dir / "episode.json").read_text(encoding="utf-8"))
    comp_dir = episode_dir / "composition"
    out_dir = episode_dir / "output"
    preview_dir = episode_dir / "preview"
    out_dir.mkdir(parents=True, exist_ok=True)
    preview_dir.mkdir(parents=True, exist_ok=True)

    visuals_mp4 = preview_dir / "visuals.mp4"
    final_mp4 = out_dir / f"{ep['slug']}_final.mp4"
    audio_wav = episode_dir / "audio" / "final_mix.wav"
    hf = find_hyperframes()
    env = env_with_ffmpeg()

    print(f"[Render] Linting {comp_dir}...")
    subprocess.run([hf, "lint", str(comp_dir)], env=env, check=True)

    print(f"[Render] Rendering visuals ({fps} fps, quality={quality})...")
    subprocess.run(
        [hf, "render", str(comp_dir), "-o", str(visuals_mp4), "--fps", str(fps), "--quality", quality],
        env=env, check=True,
    )

    print(f"[Render] Final master mux -> {final_mp4}...")
    ffmpeg = find_bin("ffmpeg")
    cmd = [
        ffmpeg, "-y",
        "-i", str(visuals_mp4),
        "-i", str(audio_wav),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-profile:v", "high", "-preset", "medium", "-crf", "17",
        "-pix_fmt", "yuv420p",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart",
        "-shortest",
        str(final_mp4),
    ]
    subprocess.run(cmd, env=env, check=True)

    # Also export clean thumbnail (no text) & branded cover PNG from HyperFrames snapshot
    print("[Render] Running QC report & extracting contact sheet...")
    run_qc(final_mp4, preview_dir)
    print(f"[Render] DONE: {final_mp4}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("episode_dir", type=Path)
    parser.add_argument("--quality", default="looks", choices=["draft", "looks", "delivery", "standard", "high"])
    parser.add_argument("--fps", type=int, default=30)
    args = parser.parse_args()
    render(args.episode_dir.resolve(), args.quality, args.fps)
    return 0


if __name__ == "__main__":
    sys.exit(main())
