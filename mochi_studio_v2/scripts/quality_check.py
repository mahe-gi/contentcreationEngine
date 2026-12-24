#!/usr/bin/env python3
"""MochiTeaches Quality Control: FFprobe audit, loudness check, 0.5s contact sheet, and Instagram safe-zone preview."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


def find_bin(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    cand = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "ffmpeg" / "bin" / f"{name}.exe"
    if cand.exists():
        return str(cand)
    raise FileNotFoundError(name)


def run_qc(video_path: Path, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    ffprobe = find_bin("ffprobe")
    ffmpeg = find_bin("ffmpeg")

    # 1. FFprobe metadata
    p = subprocess.run(
        [ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(video_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
    )
    info = json.loads(p.stdout)
    vs = next((s for s in info["streams"] if s["codec_type"] == "video"), {})
    aus = next((s for s in info["streams"] if s["codec_type"] == "audio"), {})
    dur = float(info["format"]["duration"])

    # 2. Loudness audit (ebur128)
    loud = subprocess.run(
        [ffmpeg, "-i", str(video_path), "-af", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
    )
    m_i = re.findall(r"I:\s*(-?[0-9.]+)\s*LUFS", loud.stderr)
    m_tp = re.findall(r"Peak:\s*(-?[0-9.]+)\s*dBFS", loud.stderr)
    integrated_lufs = float(m_i[-1]) if m_i else None
    true_peak = float(m_tp[-1]) if m_tp else None

    # 3. 16-frame contact sheet covering entire film evenly
    sheet = out_dir / "contact_sheet.png"
    fps_sample = 16.0 / max(dur, 1.0)
    subprocess.run(
        [ffmpeg, "-y", "-i", str(video_path), "-vf", f"fps={fps_sample:.4f},scale=270:-1,tile=4x4", "-frames:v", "1", str(sheet), "-loglevel", "error"],
        check=True,
    )

    # 4. Simulated Instagram safe-zone overlay check frame (at mid-point)
    safe_img = out_dir / "safe_zone_check.png"
    subprocess.run(
        [
            ffmpeg, "-y", "-ss", f"{dur * 0.55:.2f}", "-i", str(video_path),
            "-vf", "drawbox=x=80:y=220:w=840:h=1360:color=red@0.7:t=4",
            "-frames:v", "1", str(safe_img), "-loglevel", "error",
        ],
        check=True,
    )

    checks = {
        "exists": video_path.exists(),
        "resolution_1080x1920": vs.get("width") == 1080 and vs.get("height") == 1920,
        "codec_h264": vs.get("codec_name") == "h264",
        "pix_fmt_yuv420p": vs.get("pix_fmt") == "yuv420p",
        "audio_aac_48k": aus.get("codec_name") == "aac" and str(aus.get("sample_rate")) == "48000",
        "loudness_ok": integrated_lufs is not None and -17.5 <= integrated_lufs <= -12.5,
        "peak_ok": true_peak is not None and true_peak <= -0.5,
    }
    report = {
        "video": str(video_path),
        "duration_s": round(dur, 3),
        "size_mb": round(int(info["format"]["size"]) / (1024 * 1024), 2),
        "video_stream": {
            "codec": vs.get("codec_name"),
            "profile": vs.get("profile"),
            "width": vs.get("width"),
            "height": vs.get("height"),
            "pix_fmt": vs.get("pix_fmt"),
            "r_frame_rate": vs.get("r_frame_rate"),
            "color_space": vs.get("color_space"),
        },
        "audio_stream": {
            "codec": aus.get("codec_name"),
            "sample_rate": aus.get("sample_rate"),
            "channels": aus.get("channels"),
            "bit_rate": aus.get("bit_rate"),
        },
        "loudness": {"integrated_lufs": integrated_lufs, "true_peak_dbfs": true_peak},
        "checks": checks,
        "all_passed": all(checks.values()),
        "contact_sheet": str(sheet),
        "safe_zone_check": str(safe_img),
    }
    (out_dir / "qc_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("video", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = run_qc(args.video.resolve(), args.out.resolve())
    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
