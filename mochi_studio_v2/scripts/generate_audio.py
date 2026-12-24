#!/usr/bin/env python3
"""MochiTeaches Studio v2 — Bilingual Audio, Procedural Koto BGM, Ambience & SFX Generator.

- English segments: Kokoro-82M ONNX (af_heart, local CPU)
- Japanese segments: Edge TTS (ja-JP-NanamiNeural, verified native pitch accent)
- Background music: Original procedural Japanese pentatonic koto/music-box bed (Yo scale: D-E-G-A-B)
- Ambience: Soft filtered morning breeze + subtle distant bird chirps
- SFX: Seed pop, growth shimmer, ink brush, wood rustle, quiz chime, success bell
- Master: FFmpeg loudnorm (-15 LUFS integrated, -1.0 dBTP true peak, 48 kHz stereo)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import edge_tts
import numpy as np
import soundfile as sf
from kokoro_onnx import Kokoro

from bilingual_tts import assert_no_japanese_in_english, expand_episode_segments

STUDIO_ROOT = Path(__file__).resolve().parent.parent
PROJECT_ROOT = STUDIO_ROOT.parent
CONFIG_VOICES = STUDIO_ROOT / "config" / "voices.json"

SR = 48000
KOKORO_CACHE = Path(os.environ.get("USERPROFILE", "")) / ".cache" / "hyperframes" / "tts"
KOKORO_MODEL = KOKORO_CACHE / "models" / "kokoro-v1.0.onnx"
KOKORO_VOICES = KOKORO_CACHE / "voices" / "voices-v1.0.bin"


def find_bin(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    cand = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "ffmpeg" / "bin" / f"{name}.exe"
    if cand.exists():
        return str(cand)
    raise FileNotFoundError(f"Could not locate '{name}'.")


def decode_to_wav_48k(src: Path, dst: Path) -> tuple[np.ndarray, int]:
    ffmpeg = find_bin("ffmpeg")
    cmd = [
        ffmpeg, "-y", "-i", str(src),
        "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le",
        str(dst),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg decode failed for {src}:\n{proc.stderr}")
    data, sr = sf.read(str(dst), dtype="float32")
    return data, sr


def trim_silence(samples: np.ndarray, threshold: float = 0.006, pad_s: float = 0.04) -> np.ndarray:
    if len(samples) == 0:
        return samples
    idx = np.where(np.abs(samples) > threshold)[0]
    if len(idx) == 0:
        return samples
    pad = int(pad_s * SR)
    start = max(0, int(idx[0]) - pad)
    end = min(len(samples), int(idx[-1]) + pad)
    return samples[start:end]


def apply_fade(samples: np.ndarray, fade_in_s: float = 0.012, fade_out_s: float = 0.025) -> np.ndarray:
    out = samples.copy()
    fi = min(int(fade_in_s * SR), len(out) // 3)
    fo = min(int(fade_out_s * SR), len(out) // 3)
    if fi > 1:
        out[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)
    if fo > 1:
        out[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)
    return out


async def synth_edge_to_wav(text: str, out_wav: Path, voice: str, rate: str = "-8%") -> np.ndarray:
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
        tmp_mp3 = Path(tmp.name)
    try:
        comm = edge_tts.Communicate(text=text, voice=voice, rate=rate)
        await comm.save(str(tmp_mp3))
        samples, _ = decode_to_wav_48k(tmp_mp3, out_wav)
        # Preserve soft unvoiced Japanese onsets (e.g., h in ひと, k/s/t devoicing)
        samples = apply_fade(trim_silence(samples, threshold=0.0008, pad_s=0.09), fade_in_s=0.01, fade_out_s=0.03)
        sf.write(str(out_wav), samples, SR, subtype="PCM_16")
        return samples
    finally:
        tmp_mp3.unlink(missing_ok=True)


def synth_kokoro_to_wav(kokoro: Kokoro, text: str, out_wav: Path, voice: str, speed: float, lang: str) -> np.ndarray:
    assert_no_japanese_in_english(text)
    samples, raw_sr = kokoro.create(text, voice=voice, speed=speed, lang=lang)
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp_raw = Path(tmp.name)
    try:
        sf.write(str(tmp_raw), samples, raw_sr, subtype="PCM_16")
        audio_48k, _ = decode_to_wav_48k(tmp_raw, out_wav)
        audio_48k = apply_fade(trim_silence(audio_48k, threshold=0.006, pad_s=0.04))
        sf.write(str(out_wav), audio_48k, SR, subtype="PCM_16")
        return audio_48k
    finally:
        tmp_raw.unlink(missing_ok=True)


def normalize_rms(samples: np.ndarray, target_rms: float = 0.14) -> np.ndarray:
    rms = float(np.sqrt(np.mean(samples ** 2))) if len(samples) else 0.0
    if rms < 1e-5:
        return samples
    gain = min(4.0, target_rms / rms)
    out = samples * gain
    peak = float(np.max(np.abs(out)))
    if peak > 0.92:
        out *= 0.92 / peak
    return out.astype(np.float32)


# --- Original Procedural Japanese Storybook Audio (100% copyright-free) ---

def _pluck_koto(freq: float, dur_s: float, rng: np.random.Generator) -> np.ndarray:
    n = int(dur_s * SR)
    t = np.linspace(0, dur_s, n, endpoint=False, dtype=np.float32)
    # Warm plucked harmonics with fast attack & natural wooden decay
    env = (1.0 - np.exp(-t * 160.0)) * np.exp(-t * 2.1)
    sig = (
        0.58 * np.sin(2 * np.pi * freq * t)
        + 0.24 * np.sin(2 * np.pi * freq * 2.0 * t) * np.exp(-t * 3.8)
        + 0.10 * np.sin(2 * np.pi * freq * 3.0 * t) * np.exp(-t * 6.0)
        + 0.04 * np.sin(2 * np.pi * freq * 4.0 * t) * np.exp(-t * 9.0)
    )
    # Soft bamboo/plectrum transient
    click_len = min(n, int(0.012 * SR))
    click = rng.normal(0, 0.12, click_len).astype(np.float32) * np.linspace(1, 0, click_len, dtype=np.float32)
    sig[:click_len] += click
    return (sig * env).astype(np.float32)


def generate_koto_bgm(duration_s: float, seed: int = 7) -> np.ndarray:
    """Gentle pentatonic Japanese Yo-scale plucked koto + warm pad (stereo)."""
    rng = np.random.default_rng(seed)
    n = int((duration_s + 1.0) * SR)
    left = np.zeros(n, dtype=np.float32)
    right = np.zeros(n, dtype=np.float32)

    # D4, E4, G4, A4, B4, D5, E5, G5 (peaceful sunrise pentatonic)
    scale = [293.66, 329.63, 392.00, 440.00, 493.88, 587.33, 659.25, 783.99]
    pattern = [
        (0.0, 0, 2.4, 0.35), (0.65, 3, 2.1, -0.30), (1.30, 5, 2.3, 0.25),
        (2.05, 4, 2.0, -0.25), (2.75, 2, 2.2, 0.32), (3.45, 3, 2.4, -0.20),
        (4.30, 0, 2.6, 0.10), (5.05, 6, 2.1, 0.35), (5.75, 5, 2.3, -0.30),
        (6.45, 3, 2.2, 0.25), (7.15, 1, 2.4, -0.28),
    ]
    bar_len = 8.0
    t_cursor = 0.2
    while t_cursor < duration_s:
        for offset, idx, dur, pan in pattern:
            pos = int((t_cursor + offset) * SR)
            if pos >= n:
                break
            note = _pluck_koto(scale[idx], dur, rng) * 0.22
            end = min(n, pos + len(note))
            seg = note[: end - pos]
            lg = float(np.cos((pan + 1.0) * np.pi / 4.0))
            rg = float(np.sin((pan + 1.0) * np.pi / 4.0))
            left[pos:end] += seg * lg
            right[pos:end] += seg * rg
        # Soft warm fifth drone per bar (D3 + A3)
        drone_n = min(n - int(t_cursor * SR), int(bar_len * SR))
        if drone_n > 0:
            td = np.linspace(0, drone_n / SR, drone_n, endpoint=False, dtype=np.float32)
            pad_env = np.sin(np.pi * td / (drone_n / SR)) ** 0.7
            drone = (0.045 * np.sin(2 * np.pi * 146.83 * td) + 0.032 * np.sin(2 * np.pi * 220.0 * td)) * pad_env
            p0 = int(t_cursor * SR)
            left[p0 : p0 + drone_n] += drone
            right[p0 : p0 + drone_n] += drone
        t_cursor += bar_len

    # Subtle delay reverb
    for delay_s, decay in [(0.19, 0.28), (0.37, 0.16)]:
        d = int(delay_s * SR)
        if d < n:
            left[d:] += right[:-d] * decay
            right[d:] += left[:-d] * decay

    stereo = np.stack([left[: int(duration_s * SR)], right[: int(duration_s * SR)]], axis=1)
    # Gentle master fade in/out for seamless loop
    fi = min(int(0.8 * SR), len(stereo) // 4)
    fo = min(int(1.0 * SR), len(stereo) // 4)
    stereo[:fi] *= np.linspace(0, 1, fi, dtype=np.float32)[:, None]
    stereo[-fo:] *= np.linspace(1, 0, fo, dtype=np.float32)[:, None]
    return stereo


def generate_forest_ambience(duration_s: float, seed: int = 19) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(duration_s * SR)
    # Soft breeze: heavily smoothed white noise modulated gently
    raw = rng.normal(0, 1, n).astype(np.float32)
    kernel = np.hanning(1400).astype(np.float32)
    kernel /= kernel.sum()
    breeze = np.convolve(raw, kernel, mode="same")
    t = np.linspace(0, duration_s, n, endpoint=False, dtype=np.float32)
    mod = 0.6 + 0.4 * np.sin(2 * np.pi * 0.14 * t + 0.5)
    breeze = breeze * mod * 0.18

    # Gentle distant morning bird chirps
    left = breeze.copy()
    right = np.roll(breeze, int(0.08 * SR))
    for chirp_t in [1.4, 5.2, 9.8, 15.1, 21.3]:
        if chirp_t + 0.5 > duration_s:
            continue
        p = int(chirp_t * SR)
        cn = int(0.22 * SR)
        tc = np.linspace(0, 0.22, cn, endpoint=False, dtype=np.float32)
        f = 2400.0 + 700.0 * np.sin(np.pi * tc / 0.22)
        env = np.sin(np.pi * tc / 0.22) ** 2
        chirp = 0.032 * np.sin(2 * np.pi * np.cumsum(f) / SR) * env
        end = min(n, p + cn)
        pan_l = 0.8 if chirp_t % 2 < 1 else 0.35
        left[p:end] += chirp[: end - p] * pan_l
        right[p:end] += chirp[: end - p] * (1.15 - pan_l)

    return np.stack([left, right], axis=1)


def sfx_pop(freq: float = 520.0) -> np.ndarray:
    n = int(0.14 * SR)
    t = np.linspace(0, 0.14, n, endpoint=False, dtype=np.float32)
    f = freq * (1.0 + 1.1 * np.exp(-t * 42))
    env = (1 - np.exp(-t * 320)) * np.exp(-t * 28)
    return (0.45 * np.sin(2 * np.pi * np.cumsum(f) / SR) * env).astype(np.float32)


def sfx_sparkle(base_freq: float = 880.0) -> np.ndarray:
    rng = np.random.default_rng(4)
    n = int(0.95 * SR)
    out = np.zeros(n, dtype=np.float32)
    notes = [base_freq, base_freq * 1.125, base_freq * 1.333, base_freq * 1.5, base_freq * 2.0]
    for i, f in enumerate(notes):
        p = int(i * 0.065 * SR)
        m = int(0.55 * SR)
        t = np.linspace(0, 0.55, m, endpoint=False, dtype=np.float32)
        env = (1 - np.exp(-t * 200)) * np.exp(-t * 6.5)
        tone = (0.18 * np.sin(2 * np.pi * f * t) + 0.06 * np.sin(2 * np.pi * f * 2 * t)) * env
        end = min(n, p + m)
        out[p:end] += tone[: end - p]
    return out


def sfx_brush_swish() -> np.ndarray:
    rng = np.random.default_rng(11)
    n = int(0.32 * SR)
    noise = rng.normal(0, 1, n).astype(np.float32)
    k = np.hanning(95).astype(np.float32)
    k /= k.sum()
    filt = np.convolve(noise, k, mode="same")
    t = np.linspace(0, 0.32, n, endpoint=False, dtype=np.float32)
    env = np.sin(np.pi * t / 0.32) ** 1.4
    return (filt * env * 0.35).astype(np.float32)


def sfx_bell_success() -> np.ndarray:
    n = int(1.4 * SR)
    t = np.linspace(0, 1.4, n, endpoint=False, dtype=np.float32)
    sig = (
        0.35 * np.sin(2 * np.pi * 587.33 * t) * np.exp(-t * 3.0)
        + 0.25 * np.sin(2 * np.pi * 880.00 * t) * np.exp(-t * 3.8)
        + 0.16 * np.sin(2 * np.pi * 1174.66 * t) * np.exp(-t * 5.2)
    )
    attack = 1 - np.exp(-t * 260)
    return (sig * attack).astype(np.float32)


def sfx_quiz_tick() -> np.ndarray:
    n = int(0.09 * SR)
    t = np.linspace(0, 0.09, n, endpoint=False, dtype=np.float32)
    return (0.22 * np.sin(2 * np.pi * 1046.5 * t) * np.exp(-t * 48)).astype(np.float32)


def place_mono_into_stereo(buf: np.ndarray, mono: np.ndarray, start_s: float, gain: float = 1.0, pan: float = 0.0) -> None:
    pos = int(max(0.0, start_s) * SR)
    if pos >= len(buf):
        return
    end = min(len(buf), pos + len(mono))
    seg = mono[: end - pos] * gain
    lg = float(np.cos((pan + 1.0) * np.pi / 4.0))
    rg = float(np.sin((pan + 1.0) * np.pi / 4.0))
    buf[pos:end, 0] += seg * lg
    buf[pos:end, 1] += seg * rg


def master_audio(raw_mix: Path, out_master: Path, target_lufs: float = -15.0, true_peak: float = -1.0) -> None:
    ffmpeg = find_bin("ffmpeg")
    af = (
        "highpass=f=65,"
        f"loudnorm=I={target_lufs}:TP={true_peak}:LRA=11"
    )
    cmd = [
        ffmpeg, "-y", "-i", str(raw_mix),
        "-af", af,
        "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le",
        str(out_master),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg master failed:\n{proc.stderr}")


def build_episode_audio(episode_dir: Path) -> dict[str, Any]:
    ep_path = episode_dir / "episode.json"
    ep = json.loads(ep_path.read_text(encoding="utf-8"))
    voice_cfg = json.loads(CONFIG_VOICES.read_text(encoding="utf-8"))

    audio_dir = episode_dir / "audio"
    seg_dir = audio_dir / "segments"
    seg_dir.mkdir(parents=True, exist_ok=True)

    en_cfg = ep.get("voices", {}).get("english", voice_cfg["english"])
    ja_cfg = ep.get("voices", {}).get("japanese", voice_cfg["japanese"])

    print(f"[Audio] Loading Kokoro-82M ({en_cfg.get('voice', 'af_heart')})...")
    kokoro = Kokoro(str(KOKORO_MODEL), str(KOKORO_VOICES))

    # 1. Generate each segment independently
    lead_in_s = 0.25
    cursor_s = lead_in_s
    manifest_segments: list[dict[str, Any]] = []
    audio_chunks: list[tuple[float, np.ndarray]] = []

    # Expand any mixed EN/JA segment into strictly pure-language segments before TTS!
    readings_map = ep.get("lesson", {}).get("readings_map") or {}
    if ep.get("lesson", {}).get("characters") and ep.get("lesson", {}).get("readings"):
        for ch, rd in zip(ep["lesson"]["characters"], ep["lesson"]["readings"]):
            readings_map.setdefault(ch, rd)
    expanded_segments = expand_episode_segments(ep["segments"], readings_map=readings_map)
    if len(expanded_segments) != len(ep["segments"]):
        print(f"[Audio] Bilingual splitter expanded {len(ep['segments'])} -> {len(expanded_segments)} pure EN/JA segments.")

    for seg in expanded_segments:
        seg_id = seg["id"]
        lang = seg["lang"]
        speak_text = seg.get("speak_text", seg["text"])
        seg_wav = seg_dir / f"{seg_id}_{lang}.wav"

        if lang == "ja":
            samples = asyncio.run(
                synth_edge_to_wav(
                    text=speak_text,
                    out_wav=seg_wav,
                    voice=ja_cfg.get("voice", "ja-JP-NanamiNeural"),
                    rate=ja_cfg.get("rate", "-8%"),
                )
            )
            voice_used = ja_cfg.get("voice", "ja-JP-NanamiNeural")
        else:
            samples = synth_kokoro_to_wav(
                kokoro=kokoro,
                text=speak_text,
                out_wav=seg_wav,
                voice=en_cfg.get("voice", "af_heart"),
                speed=float(en_cfg.get("speed", 1.0)),
                lang=en_cfg.get("lang", "en-us"),
            )
            voice_used = en_cfg.get("voice", "af_heart")

        samples = normalize_rms(samples, target_rms=0.145)
        sf.write(str(seg_wav), samples, SR, subtype="PCM_16")
        dur = len(samples) / SR
        start_s = cursor_s
        end_s = start_s + dur
        audio_chunks.append((start_s, samples))

        manifest_segments.append({
            "id": seg_id,
            "parent_id": seg.get("parent_id", seg_id),
            "scene": seg["scene"],
            "lang": lang,
            "voice": voice_used,
            "text": seg["text"],
            "speak_text": speak_text,
            "caption": seg.get("caption", seg["text"]),
            "highlight_color": seg.get("highlight_color", "gold"),
            "start": round(start_s, 3),
            "end": round(end_s, 3),
            "duration": round(dur, 3),
            "pause_after": float(seg.get("pause_after", 0.3)),
            "file": str(seg_wav.relative_to(episode_dir)),
        })
        print(f"  [{seg_id:<10}] ({lang}) {start_s:5.2f}s -> {end_s:5.2f}s ({dur:.2f}s) | {speak_text}")
        cursor_s = end_s + float(seg.get("pause_after", 0.3))

    total_duration = round(cursor_s + 0.65, 2)
    total_samples = int(total_duration * SR)

    # 2. Assemble narration track + speech envelope for ducking
    narration = np.zeros((total_samples, 2), dtype=np.float32)
    speech_mask = np.zeros(total_samples, dtype=np.float32)
    for start_s, samples in audio_chunks:
        place_mono_into_stereo(narration, samples, start_s, gain=1.0, pan=0.0)
        p0 = int(start_s * SR)
        p1 = min(total_samples, p0 + len(samples))
        speech_mask[p0:p1] = 1.0

    # Save pure English and pure Japanese tracks for deliverable completeness
    en_track = np.zeros(total_samples, dtype=np.float32)
    ja_track = np.zeros(total_samples, dtype=np.float32)
    for item, (start_s, samples) in zip(manifest_segments, audio_chunks):
        p0 = int(start_s * SR)
        p1 = min(total_samples, p0 + len(samples))
        if item["lang"] == "en":
            en_track[p0:p1] += samples[: p1 - p0]
        else:
            ja_track[p0:p1] += samples[: p1 - p0]
    sf.write(str(audio_dir / "narration_en.wav"), en_track, SR, subtype="PCM_16")
    sf.write(str(audio_dir / "pronunciation_ja.wav"), ja_track, SR, subtype="PCM_16")

    # 3. Generate BGM + Forest Ambience and save reusable assets
    bgm_dir = STUDIO_ROOT / "assets" / "music"
    sfx_dir = STUDIO_ROOT / "assets" / "sfx"
    bgm_dir.mkdir(parents=True, exist_ok=True)
    sfx_dir.mkdir(parents=True, exist_ok=True)

    bgm = generate_koto_bgm(total_duration)
    ambience = generate_forest_ambience(total_duration)
    sf.write(str(bgm_dir / "mochi_koto_sunrise.wav"), bgm, SR, subtype="PCM_16")
    sf.write(str(sfx_dir / "forest_ambience.wav"), ambience, SR, subtype="PCM_16")

    # Save reusable SFX clips
    p_pop = sfx_pop(540.0)
    p_sparkle = sfx_sparkle(783.99)
    p_brush = sfx_brush_swish()
    p_bell = sfx_bell_success()
    p_tick = sfx_quiz_tick()
    sf.write(str(sfx_dir / "soft_pop.wav"), p_pop, SR, subtype="PCM_16")
    sf.write(str(sfx_dir / "magical_sparkle.wav"), p_sparkle, SR, subtype="PCM_16")
    sf.write(str(sfx_dir / "ink_brush.wav"), p_brush, SR, subtype="PCM_16")
    sf.write(str(sfx_dir / "bell_success.wav"), p_bell, SR, subtype="PCM_16")
    sf.write(str(sfx_dir / "quiz_tick.wav"), p_tick, SR, subtype="PCM_16")

    # Smooth ducking envelope: ~-21 dB under speech, ~-13 dB during pauses
    win = int(0.18 * SR)
    smooth_speech = np.convolve(speech_mask, np.ones(win, dtype=np.float32) / win, mode="same")
    bgm_duck_gain = 0.24 - 0.14 * np.clip(smooth_speech, 0.0, 1.0)
    bgm_ducked = bgm * bgm_duck_gain[:, None]
    amb_scaled = ambience * 0.14

    # 4. Sync SFX cleanly to episode segment cues (supports split parent_id spans!)
    sfx_track = np.zeros((total_samples, 2), dtype=np.float32)
    by_id: dict[str, dict[str, Any]] = {}
    for s in manifest_segments:
        by_id[s["id"]] = s
        pid = s.get("parent_id", s["id"])
        if pid not in by_id:
            by_id[pid] = dict(s)
        else:
            by_id[pid]["end"] = max(by_id[pid]["end"], s["end"])

    if "s1_hook" in by_id:
        place_mono_into_stereo(sfx_track, p_sparkle, 0.08, gain=0.22, pan=0.0)
    if "s2_en" in by_id:
        place_mono_into_stereo(sfx_track, p_pop, by_id["s2_en"]["start"] + 0.1, gain=0.26, pan=-0.15)
    if "s2_ja" in by_id:
        place_mono_into_stereo(sfx_track, p_brush, by_id["s2_ja"]["start"] - 0.15, gain=0.28, pan=0.0)
    if "s3_en" in by_id:
        place_mono_into_stereo(sfx_track, p_pop, by_id["s3_en"]["start"] + 0.12, gain=0.24, pan=0.15)
    if "s3_ja" in by_id:
        place_mono_into_stereo(sfx_track, p_brush, by_id["s3_ja"]["start"] - 0.15, gain=0.28, pan=0.0)
    if "s4_en" in by_id:
        place_mono_into_stereo(sfx_track, p_sparkle, by_id["s4_en"]["start"] + 0.6, gain=0.30, pan=0.0)
    if "s5_quiz" in by_id:
        qz_end = by_id["s5_quiz"]["end"]
        place_mono_into_stereo(sfx_track, p_pop, by_id["s5_quiz"]["start"], gain=0.22, pan=0.0)
        # Two gentle soft ticks during thinking pause
        place_mono_into_stereo(sfx_track, p_tick, qz_end + 0.45, gain=0.20, pan=0.0)
        place_mono_into_stereo(sfx_track, p_tick, qz_end + 1.05, gain=0.20, pan=0.0)
    if "s6_en" in by_id:
        place_mono_into_stereo(sfx_track, p_bell, by_id["s6_en"]["start"] - 0.05, gain=0.36, pan=0.0)

    # 5. Mix and master to -15 LUFS / -1.0 dBTP
    raw_mix = narration * 0.96 + bgm_ducked + amb_scaled + sfx_track
    peak = float(np.max(np.abs(raw_mix)))
    if peak > 0.98:
        raw_mix *= 0.98 / peak
    raw_mix_path = audio_dir / "mix_raw.wav"
    master_path = audio_dir / "final_mix.wav"
    sf.write(str(raw_mix_path), raw_mix, SR, subtype="PCM_16")

    master_cfg = voice_cfg.get("mastering", {})
    master_audio(
        raw_mix_path,
        master_path,
        target_lufs=float(master_cfg.get("target_lufs", -15.0)),
        true_peak=float(master_cfg.get("true_peak_db", -1.0)),
    )

    manifest = {
        "episode_id": ep["episode_id"],
        "slug": ep["slug"],
        "total_duration": total_duration,
        "sample_rate": SR,
        "segments": manifest_segments,
        "files": {
            "narration_en": "audio/narration_en.wav",
            "pronunciation_ja": "audio/pronunciation_ja.wav",
            "final_mix": "audio/final_mix.wav",
        },
    }
    manifest_path = audio_dir / "segments_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[Audio] Mastered mix -> {master_path} ({total_duration:.2f}s)")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate bilingual narration, BGM, ambience, SFX, and master mix.")
    parser.add_argument("episode_dir", type=Path, help="Path to episode folder (containing episode.json).")
    args = parser.parse_args()
    build_episode_audio(args.episode_dir.resolve())
    return 0


if __name__ == "__main__":
    sys.exit(main())
