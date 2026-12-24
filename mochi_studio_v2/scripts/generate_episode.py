#!/usr/bin/env python3
"""Generate branded Reel cover PNG, clean text-free thumbnail PNG, and Instagram post copy for a MochiTeaches episode."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

STUDIO_ROOT = Path(__file__).resolve().parent.parent


def find_bin(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    cand = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "ffmpeg" / "bin" / f"{name}.exe"
    if cand.exists():
        return str(cand)
    raise FileNotFoundError(name)


def load_font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), size=size)


def export_deliverables(episode_dir: Path) -> None:
    ep = json.loads((episode_dir / "episode.json").read_text(encoding="utf-8"))
    out_dir = episode_dir / "output"
    out_dir.mkdir(parents=True, exist_ok=True)
    final_mp4 = out_dir / f"{ep['slug']}_final.mp4"
    ffmpeg = find_bin("ffmpeg")

    # 1. Extract expressive frame for base visual (supports optional cover.cover_time_s)
    cover_ts = str(ep.get("cover", {}).get("cover_time_s", "11.3"))
    raw_frame = out_dir / "_cover_raw.png"
    subprocess.run(
        [ffmpeg, "-y", "-ss", cover_ts, "-i", str(final_mp4), "-frames:v", "1", str(raw_frame), "-loglevel", "error"],
        check=True,
    )

    # 2. Clean thumbnail (no extra text overlays — pure scene from sunrise hook)
    clean_png = out_dir / ep["cover"]["clean_png"]
    subprocess.run(
        [ffmpeg, "-y", "-ss", "0.8", "-i", str(final_mp4), "-frames:v", "1", str(clean_png), "-loglevel", "error"],
        check=True,
    )

    # 3. Branded Reel Cover PNG (1080x1920, profile-grid 4:5 safe center)
    img = Image.open(raw_frame).convert("RGBA")
    # Crop-safe warm cream header banner covering the video caption cleanly
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    banner_bottom = int(ep.get("cover", {}).get("banner_bottom", 495))
    draw.rounded_rectangle((70, 210, 1010, banner_bottom), radius=42, fill=(255, 249, 239, 255), outline=(45, 41, 38, 255), width=8)

    # Use Fredoka TTF fallback via system/Pillow (woff2 isn't loaded by older FreeType builds, check graceful fallback)
    font_candidates = [
        Path(r"C:\Windows\Fonts\segoeuib.ttf"),
        Path(r"C:\Windows\Fonts\arialbd.ttf"),
    ]
    bold_font_path = next((p for p in font_candidates if p.exists()), None)
    if bold_font_path:
        f_head = load_font(bold_font_path, 58)
        f_tag = load_font(bold_font_path, 34)
    else:
        f_head = ImageFont.load_default()
        f_tag = ImageFont.load_default()

    headline = ep["cover"]["headline"]
    sub = f"{ep['brand'].upper()}  •  {ep['handle']}"

    bbox = draw.textbbox((0, 0), headline, font=f_head)
    tw = bbox[2] - bbox[0]
    draw.text(((1080 - tw) // 2, 275), headline, font=f_head, fill=(194, 59, 43, 255))

    sb = draw.textbbox((0, 0), sub, font=f_tag)
    sw = sb[2] - sb[0]
    draw.text(((1080 - sw) // 2, 378), sub, font=f_tag, fill=(37, 55, 74, 255))

    cover = Image.alpha_composite(img, overlay).convert("RGB")
    cover_png = out_dir / ep["cover"]["output_png"]
    cover.save(cover_png, "PNG")
    raw_frame.unlink(missing_ok=True)

    # 4. Instagram caption + hashtags
    ig_txt = out_dir / f"{ep['slug']}_instagram.txt"
    ig_txt.write_text(ep["instagram"]["caption"] + "\n", encoding="utf-8")

    # 5. Suggested pinned comment
    pinned_comment = ep.get("instagram", {}).get("pinned_comment") or ep.get("pinned_comment")
    if not pinned_comment:
        q = ep.get("quiz", {})
        if q.get("question"):
            pinned_comment = f"Quiz time 🦊 {q['question']} Drop your answer below BEFORE peeking! (Save this reel so Mochi can test you again tomorrow!)"
        else:
            pinned_comment = f"Did you remember today's Japanese? Comment it below without looking! 🦊 — @mochiteaches"
    pin_txt = out_dir / f"{ep['slug']}_pinned_comment.txt"
    pin_txt.write_text(pinned_comment + "\n", encoding="utf-8")

    # 6. Copy SRT into output folder as deliverable
    srt_src = episode_dir / "audio" / "captions.srt"
    if srt_src.exists():
        shutil.copy2(srt_src, out_dir / f"{ep['slug']}.srt")

    print(f"[Deliverables] Cover PNG -> {cover_png}")
    print(f"[Deliverables] Clean Thumbnail -> {clean_png}")
    print(f"[Deliverables] Instagram TXT -> {ig_txt}")
    print(f"[Deliverables] Pinned Comment TXT -> {pin_txt}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("episode_dir", type=Path)
    args = parser.parse_args()
    export_deliverables(args.episode_dir.resolve())
    return 0


if __name__ == "__main__":
    sys.exit(main())
