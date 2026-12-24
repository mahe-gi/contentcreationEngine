#!/usr/bin/env python3
"""Reusable Visual Storytelling & KanjiVG Stroke-Order Animation Renderer
for MochiTeaches "One Japanese Character a Day" (`character_daily`).

Attribution:
- Stroke-order SVG path geometry uses KanjiVG (https://kanjivg.tagaini.net/)
  © Ulrich Apel, licensed under Creative Commons Attribution-Share Alike 3.0.
- Offline typography uses bundled Fredoka, Nunito, and Klee One WOFF2 fonts.
- Mascot reuses existing MochiRig (`components/mascot/mochi.js`).
"""

from __future__ import annotations

import html
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

STUDIO_ROOT = Path(__file__).resolve().parent.parent
KANJIVG_DIR = STUDIO_ROOT / "assets" / "kanjivg"


def parse_kanjivg_strokes(code_hex: str, *, allow_fetch: bool = False) -> dict[str, Any]:
    """Load verified KanjiVG stroke paths & stroke-number positions for a Unicode hex code."""
    KANJIVG_DIR.mkdir(parents=True, exist_ok=True)
    svg_path = KANJIVG_DIR / f"{code_hex.lower()}.svg"
    if not svg_path.is_file() and allow_fetch:
        url = f"https://raw.githubusercontent.com/KanjiVG/kanjivg/master/kanji/{code_hex.lower()}.svg"
        data = urllib.request.urlopen(url, timeout=15).read().decode("utf-8")
        svg_path.write_text(data, encoding="utf-8")
    if not svg_path.is_file():
        raise FileNotFoundError(f"KanjiVG stroke SVG not found locally: {svg_path}")

    raw = svg_path.read_text(encoding="utf-8")
    # Strip DTD/comments safely so ElementTree parses cleanly
    raw_clean = re.sub(r"<!DOCTYPE[^>]*\[.*?\]>", "", raw, flags=re.S)
    raw_clean = re.sub(r"<!--.*?-->", "", raw_clean, flags=re.S)
    root = ET.fromstring(raw_clean)

    ns = {"svg": "http://www.w3.org/2000/svg"}
    paths: list[dict[str, str]] = []
    for p in root.findall(".//svg:path", ns):
        pid = p.attrib.get("id", "")
        d = p.attrib.get("d", "")
        if d:
            paths.append({"id": pid, "d": d})

    numbers: list[dict[str, Any]] = []
    for t in root.findall(".//svg:text", ns):
        tr = t.attrib.get("transform", "")
        m = re.search(r"matrix\([^)]*\s+(-?[\d.]+)\s+(-?[\d.]+)\)", tr)
        txt = (t.text or "").strip()
        if m and txt:
            numbers.append({"num": txt, "x": float(m.group(1)), "y": float(m.group(2))})

    if not paths:
        raise ValueError(f"KanjiVG SVG {svg_path.name} contained zero stroke paths.")
    return {
        "code": code_hex.lower(),
        "source": f"KanjiVG CC BY-SA 3.0 ({svg_path.name})",
        "viewBox": "0 0 109 109",
        "stroke_count": len(paths),
        "paths": paths,
        "numbers": numbers,
    }


def _build_stroke_svg(stroke_data: dict[str, Any], *, accent: str = "#C23B2B", uid: str = "kvg") -> str:
    """Build reusable SVG with faint guide paths, animated calligraphy paths, and stroke numbers."""
    guides = []
    actives = []
    nums = []
    for i, p in enumerate(stroke_data["paths"], start=1):
        d = html.escape(p["d"])
        guides.append(f'<path d="{d}" fill="none" stroke="rgba(45,41,38,0.14)" stroke-width="6.5" stroke-linecap="round" stroke-linejoin="round" />')
        actives.append(
            f'<path id="{uid}-s{i}" class="kvg-active" d="{d}" fill="none" stroke="{accent}" '
            f'stroke-width="7.2" stroke-linecap="round" stroke-linejoin="round" />'
        )
    for n in stroke_data.get("numbers", []):
        idx = n["num"]
        x, y = n["x"], n["y"]
        nums.append(
            f'<g id="{uid}-n{idx}" class="kvg-num" opacity="0">'
            f'<circle cx="{x + 2:.1f}" cy="{y - 2.6:.1f}" r="5.3" fill="#25374A" />'
            f'<text x="{x + 2:.1f}" y="{y + 0.1:.1f}" text-anchor="middle" fill="#FFF9EF" font-family="Fredoka,sans-serif" font-size="6.4" font-weight="700">{html.escape(idx)}</text>'
            f'</g>'
        )
    return (
        f'<svg id="{uid}-svg" viewBox="0 0 109 109" width="460" height="460" aria-label="Stroke order animation">'
        f'<line x1="54.5" y1="6" x2="54.5" y2="103" stroke="rgba(45,41,38,0.10)" stroke-width="1" stroke-dasharray="3,4" />'
        f'<line x1="6" y1="54.5" x2="103" y2="54.5" stroke="rgba(45,41,38,0.10)" stroke-width="1" stroke-dasharray="3,4" />'
        f'<rect x="6" y="6" width="97" height="97" rx="14" fill="none" stroke="rgba(45,41,38,0.12)" stroke-width="1.2" />'
        f'{"".join(guides)}{"".join(actives)}{"".join(nums)}'
        f'</svg>'
    )


def _theme_for_scene(scene_kind: str) -> dict[str, str]:
    if scene_kind == "hiragana_a_apple":
        return {
            "sky_top": "#FDF4E3", "sky_bot": "#F2DEC0",
            "hill_far": "#D7E3CF", "hill_near": "#BFD1B4",
            "floor": "#E2CEAE", "accent": "#C23B2B", "accent2": "#3F6A65",
            "badge_bg": "#C23B2B", "badge_txt": "#FFF9EF", "orb": "#FFF8EA",
        }
    if scene_kind == "katakana_a_axe":
        return {
            "sky_top": "#EDF4F8", "sky_bot": "#D5E3EC",
            "hill_far": "#C9D8E2", "hill_near": "#B3C7D6",
            "floor": "#D8CFC0", "accent": "#25374A", "accent2": "#D18F1C",
            "badge_bg": "#25374A", "badge_txt": "#FFF9EF", "orb": "#FFFFFF",
        }
    if scene_kind == "kanji_yama_mountain":
        return {
            "sky_top": "#FCECD4", "sky_bot": "#E8D5BC",
            "hill_far": "#D2CCC3", "hill_near": "#BCC7B8",
            "floor": "#DDD0B8", "accent": "#3F6A65", "accent2": "#C23B2B",
            "badge_bg": "#3F6A65", "badge_txt": "#FFF9EF", "orb": "#FDE6BD",
        }
    return {
        "sky_top": "#F8F2E4", "sky_bot": "#E8DBC1",
        "hill_far": "#D9E0D2", "hill_near": "#C6D3BC",
        "floor": "#E1D0B1", "accent": "#C23B2B", "accent2": "#3F6A65",
        "badge_bg": "#3F6A65", "badge_txt": "#FFF9EF", "orb": "#FFF9EF",
    }


def _build_story_and_vocab_svgs(scene_kind: str) -> tuple[str, str]:
    """Return bespoke (story_svg, vocab_svg) illustrations for distinct visual storytelling."""
    if scene_kind == "hiragana_a_apple":
        story_svg = """
        <svg viewBox="0 0 460 360" width="560" height="440">
          <!-- Soft orchard backdrop glow -->
          <circle cx="230" cy="180" r="148" fill="#FFF9EF" stroke="rgba(45,41,38,0.12)" stroke-width="3" />
          <!-- Stem (stroke 2 visual echo) -->
          <path id="story-stem" d="M236 62 C234 95 224 140 226 248" fill="none" stroke="#6B4423" stroke-width="14" stroke-linecap="round" />
          <!-- Top twig cross (stroke 1 visual echo) -->
          <path id="story-cross" d="M168 106 Q230 98 292 86" fill="none" stroke="#5A7D4D" stroke-width="11" stroke-linecap="round" />
          <!-- Leaf -->
          <path d="M238 82 Q284 42 308 74 Q274 106 238 82 Z" fill="#76966A" stroke="#2D2926" stroke-width="4" />
          <!-- Round apple body (visual loop echoing stroke 3!) -->
          <g id="story-apple">
            <path d="M230 128 C168 116 116 164 128 228 C138 282 186 306 228 292 C274 306 324 278 332 222 C340 162 292 118 230 128 Z" fill="#D94E3B" stroke="#2D2926" stroke-width="6" />
            <ellipse cx="182" cy="178" rx="18" ry="30" fill="#F29584" opacity="0.65" transform="rotate(-18 182 178)" />
          </g>
          <!-- Glowing ant trail curve matching あ stroke 3! -->
          <path id="story-loop-guide" d="M276 146 C262 198 222 252 178 278 C144 298 134 246 168 206 C206 164 282 152 306 202 C322 238 294 278 238 292" fill="none" stroke="#FFE18D" stroke-width="11" stroke-linecap="round" stroke-dasharray="14 12" />
          <!-- Tiny cute ant -->
          <g id="story-ant" transform="translate(274,144)">
            <circle cx="0" cy="0" r="9" fill="#2D2926" />
            <circle cx="-13" cy="2" r="7" fill="#2D2926" />
            <circle cx="-24" cy="4" r="6" fill="#2D2926" />
            <path d="M-2 -8 L6 -16 M2 -7 L12 -12" stroke="#2D2926" stroke-width="2.5" stroke-linecap="round" />
          </g>
        </svg>"""
        vocab_svg = """
        <svg viewBox="0 0 420 260" width="420" height="260">
          <rect x="20" y="16" width="380" height="228" rx="34" fill="#FFF4DC" stroke="#2D2926" stroke-width="5" />
          <circle cx="210" cy="126" r="56" fill="#F29F3D" stroke="#2D2926" stroke-width="4" />
          <g stroke="#E98940" stroke-width="7" stroke-linecap="round">
            <line x1="210" y1="44" x2="210" y2="58" /><line x1="138" y1="78" x2="150" y2="88" />
            <line x1="282" y1="78" x2="270" y2="88" /><line x1="118" y1="130" x2="134" y2="130" />
            <line x1="302" y1="130" x2="286" y2="130" />
          </g>
          <path d="M24 176 Q128 134 218 164 Q314 134 396 176 L396 220 Q396 240 374 240 L46 240 Q24 240 24 220 Z" fill="#8EAD7F" stroke="#2D2926" stroke-width="4" />
          <path d="M24 198 Q160 176 396 202 L396 224 Q396 240 374 240 L46 240 Q24 240 24 224 Z" fill="#6F9368" opacity="0.85" />
        </svg>"""
        return story_svg, vocab_svg

    if scene_kind == "katakana_a_axe":
        story_svg = """
        <svg viewBox="0 0 460 360" width="560" height="440">
          <!-- Blueprint grid card (distinct workshop vibe!) -->
          <rect x="46" y="26" width="368" height="308" rx="34" fill="#FFFFFF" stroke="#25374A" stroke-width="5" />
          <g stroke="rgba(37,55,74,0.08)" stroke-width="2">
            <line x1="46" y1="103" x2="414" y2="103" /><line x1="46" y1="180" x2="414" y2="180" /><line x1="46" y1="257" x2="414" y2="257" />
            <line x1="138" y1="26" x2="138" y2="334" /><line x1="230" y1="26" x2="230" y2="334" /><line x1="322" y1="26" x2="322" y2="334" />
          </g>
          <!-- Stylized sharp wooden axe / directional arrow -->
          <g id="story-axe">
            <!-- Handle curving down-left (echoes stroke 2!) -->
            <path d="M246 138 Q230 226 178 302" fill="none" stroke="#8E5E3E" stroke-width="24" stroke-linecap="round" />
            <path d="M246 138 Q230 226 178 302" fill="none" stroke="#2D2926" stroke-width="28" stroke-linecap="round" opacity="0.22" transform="translate(3,4)" />
            <!-- Sharp metallic axe-blade wedge (echoes stroke 1!) -->
            <path d="M116 92 L344 74 C366 72 372 96 348 114 L256 172 L248 124 Z" fill="#4E738E" stroke="#25374A" stroke-width="6" stroke-linejoin="round" />
            <path d="M312 80 L344 76 C362 74 366 94 344 110 L294 142 Z" fill="#BFD7E6" opacity="0.8" />
          </g>
          <!-- Sharp accent spark lines -->
          <path d="M372 62 L392 48 M382 88 L402 88" stroke="#E9B949" stroke-width="6" stroke-linecap="round" />
        </svg>"""
        vocab_svg = """
        <svg viewBox="0 0 420 280" width="420" height="280">
          <rect x="20" y="14" width="380" height="252" rx="34" fill="#FFFFFF" stroke="#25374A" stroke-width="5" />
          <!-- Waffle cone -->
          <polygon points="164,132 256,132 210,248" fill="#E6B26C" stroke="#2D2926" stroke-width="5" stroke-linejoin="round" />
          <g stroke="#B88240" stroke-width="3">
            <line x1="178" y1="158" x2="236" y2="158" /><line x1="188" y1="188" x2="228" y2="188" />
            <line x1="196" y1="134" x2="222" y2="218" /><line x1="226" y1="134" x2="198" y2="218" />
          </g>
          <!-- Double scoops -->
          <circle cx="210" cy="108" r="46" fill="#F8C8D4" stroke="#2D2926" stroke-width="5" />
          <circle cx="210" cy="70" r="38" fill="#FFF6DE" stroke="#2D2926" stroke-width="5" />
          <!-- Sprinkles -->
          <line x1="194" y1="58" x2="202" y2="62" stroke="#C23B2B" stroke-width="5" stroke-linecap="round" />
          <line x1="222" y1="64" x2="218" y2="74" stroke="#3F6A65" stroke-width="5" stroke-linecap="round" />
          <line x1="186" y1="108" x2="196" y2="112" stroke="#E9B949" stroke-width="5" stroke-linecap="round" />
          <line x1="226" y1="106" x2="236" y2="100" stroke="#25374A" stroke-width="5" stroke-linecap="round" />
          <!-- Sparkles -->
          <path d="M126 78 L130 64 L134 78 L148 82 L134 86 L130 100 L126 86 L112 82 Z" fill="#E9B949" />
          <path d="M294 114 L297 104 L300 114 L310 117 L300 120 L297 130 L294 120 L284 117 Z" fill="#E98940" />
        </svg>"""
        return story_svg, vocab_svg

    # Default / kanji_yama_mountain: full scenic sunrise three-peak mountain landscape!
    story_svg = """
    <svg viewBox="0 0 500 360" width="590" height="425">
      <defs>
        <linearGradient id="mSky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#FFE7C4" /><stop offset="100%" stop-color="#F6C89B" />
        </linearGradient>
      </defs>
      <rect x="20" y="18" width="460" height="324" rx="36" fill="url(#mSky)" stroke="#2D2926" stroke-width="5" />
      <!-- Rising sun -->
      <circle cx="250" cy="118" r="56" fill="#C23B2B" opacity="0.88" />
      <!-- Drifting clouds -->
      <path d="M62 84 Q78 68 98 76 Q116 62 134 78 Q144 80 144 92 L58 92 Q54 84 62 84 Z" fill="#FFF9EF" opacity="0.88" />
      <path d="M342 96 Q358 80 378 88 Q396 76 414 92 L338 100 Z" fill="#FFF9EF" opacity="0.82" />
      <!-- Three dramatic mountain peaks matching 山! -->
      <g id="story-peaks">
        <!-- Left peak -->
        <polygon points="48,296 132,162 214,296" fill="#5D7E73" stroke="#2D2926" stroke-width="5" stroke-linejoin="round" />
        <polygon points="104,207 132,162 158,207 142,196 132,208 118,196" fill="#FFF9EF" />
        <!-- Right peak -->
        <polygon points="288,296 372,152 454,296" fill="#54736A" stroke="#2D2926" stroke-width="5" stroke-linejoin="round" />
        <polygon points="342,202 372,152 400,202 384,191 372,204 358,192" fill="#FFF9EF" />
        <!-- Tall center peak -->
        <polygon points="136,296 250,82 364,296" fill="#3F6A65" stroke="#2D2926" stroke-width="5" stroke-linejoin="round" />
        <polygon points="208,162 250,82 292,162 272,146 250,164 228,146" fill="#FFF9EF" />
      </g>
      <!-- Highlighted stroke overlay that reveals 山 right on top of the peaks! -->
      <g id="story-yama-overlay" opacity="0">
        <path d="M250 86 L250 286" fill="none" stroke="#FFE18D" stroke-width="18" stroke-linecap="round" />
        <path d="M126 174 L120 286 L378 272" fill="none" stroke="#FFE18D" stroke-width="18" stroke-linecap="round" stroke-linejoin="round" />
        <path d="M376 158 L378 286" fill="none" stroke="#FFE18D" stroke-width="18" stroke-linecap="round" />
      </g>
      <!-- Soft mist band -->
      <rect x="24" y="286" width="452" height="52" rx="18" fill="#EFE4D2" opacity="0.88" />
    </svg>"""
    vocab_svg = """
    <svg viewBox="0 0 440 270" width="440" height="270">
      <rect x="18" y="14" width="404" height="242" rx="34" fill="#EAF2F6" stroke="#2D2926" stroke-width="5" />
      <circle cx="348" cy="76" r="30" fill="#E9B949" />
      <path d="M72 222 Q168 128 198 76 Q220 84 242 76 Q272 128 368 222 Z" fill="#46627A" stroke="#2D2926" stroke-width="5" stroke-linejoin="round" />
      <path d="M168 126 Q198 76 220 80 Q242 76 272 126 Q250 112 238 126 Q220 112 204 126 Q188 112 168 126 Z" fill="#FFF9EF" stroke="#2D2926" stroke-width="4" />
      <path d="M22 222 Q220 198 418 222 L418 242 Q418 254 402 254 L38 254 Q22 254 22 242 Z" fill="#6F9368" />
    </svg>"""
    return story_svg, vocab_svg


def render_character_composition_html(
    ep_data: dict[str, Any],
    spec: dict[str, Any],
    audio_mf: dict[str, Any],
) -> str:
    """Compose a full 1080×1920 HyperFrames/GSAP Character of the Day Reel."""
    total = float(audio_mf["total_duration"])
    segs = {s["id"]: s for s in audio_mf["segments"]}

    def _span(base_id: str) -> dict[str, float]:
        if base_id in segs:
            return {"start": float(segs[base_id]["start"]), "end": float(segs[base_id]["end"])}
        parts = [s for s in audio_mf["segments"] if s["id"] == base_id or s["id"].startswith(base_id + "_p")]
        if not parts:
            raise KeyError(f"Missing audio segment '{base_id}' in segments_manifest.json")
        return {"start": min(float(p["start"]) for p in parts), "end": max(float(p["end"]) for p in parts)}

    s1 = _span("s1_hook")
    s2 = _span("s2_story")
    s3 = _span("s3_morph")
    s3_ja = _span("s3_ja")
    s4 = _span("s4_stroke")
    s4_ja = _span("s4_ja")
    s5 = _span("s5_vocab")
    s5_ja = _span("s5_ja")
    s6_q = _span("s6_quiz")
    s7_a = _span("s7_answer")
    s7_cta = _span("s7_cta")

    stroke_data = parse_kanjivg_strokes(spec["kanjivg_code"], allow_fetch=False)
    n_strokes = stroke_data["stroke_count"]
    theme = _theme_for_scene(spec["scene_kind"])
    story_svg, vocab_svg = _build_story_and_vocab_svgs(spec["scene_kind"])
    stroke_svg = _build_stroke_svg(stroke_data, accent=theme["accent"], uid="kvg")

    ch = html.escape(spec["character"])
    badge_text = html.escape(spec["origin_badge"])
    series_tag = html.escape(spec.get("script_label", spec["script_type"].upper()))
    ep_badge = html.escape(spec.get("ep_badge", "PILOT"))
    quiz_opts = spec["quiz_options"]
    ans_lbl = spec["answer_label"].lower()
    dim_cards = [f"#quiz-card-{o['label'].lower()}" for o in quiz_opts if o["label"].lower() != ans_lbl]

    cross_html = ""
    if spec.get("compare_pair"):
        p_left, p_right = spec["compare_pair"]
        cross_html = (
            f'<div class="compare-pill">'
            f'<span class="jp" style="color:#C23B2B;">{html.escape(p_left["char"])}</span>'
            f'<span class="cmp-sub">{html.escape(p_left["label"])}</span>'
            f'<span style="color:#7E8D9B;font-size:28px;">=</span>'
            f'<span class="jp" style="color:#25374A;">{html.escape(p_right["char"])}</span>'
            f'<span class="cmp-sub">{html.escape(p_right["label"])}</span>'
            f'</div>'
        )

    opt_cards_html = "".join(
        f'<div id="quiz-card-{o["label"].lower()}" class="quiz-card">'
        f'<span class="q-letter">{html.escape(o["label"])}</span>'
        f'<div class="q-text {"jp" if any(ord(c) > 127 for c in o["text"]) else ""}" style="font-size:{84 if len(o["text"])==1 else 44}px;">{html.escape(o["text"])}</div>'
        f'</div>'
        for o in quiz_opts
    )

    stroke_js_lines = []
    # Distribute stroke-tracing smoothly across s4 start -> s4_ja end
    t_stroke_start = max(s4["start"] + 0.12, s3_ja["end"] + 0.15)
    t_stroke_end = max(t_stroke_start + 1.4, s4_ja["end"] - 0.15)
    per_stroke = (t_stroke_end - t_stroke_start) / max(1, n_strokes)
    for i in range(1, n_strokes + 1):
        t0 = t_stroke_start + (i - 1) * per_stroke
        draw_d = max(0.35, per_stroke * 0.78)
        stroke_js_lines.append(
            f'traceStroke("#kvg-s{i}", "#kvg-n{i}", {t0:.2f}, {draw_d:.2f});'
        )
    stroke_js = "\n      ".join(stroke_js_lines)

    yama_overlay_js = ""
    if spec["scene_kind"] == "kanji_yama_mountain":
        yama_overlay_js = f'tl.to("#story-yama-overlay", {{ opacity: 0.92, duration: 0.55, ease: "power2.out" }}, {s2["start"] + 1.2:.2f});'

    return f"""<!doctype html>
<html lang="en" data-resolution="portrait">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1080, height=1920" />
    <script src="./gsap.min.js"></script>
    <script src="./mochi.js"></script>
    <style>
      @font-face {{ font-family: "Fredoka"; src: url("./fonts/fredoka-latin-700-normal.woff2") format("woff2"); font-weight: 700; font-display: block; }}
      @font-face {{ font-family: "Nunito"; src: url("./fonts/nunito-latin-700-normal.woff2") format("woff2"); font-weight: 700; font-display: block; }}
      @font-face {{ font-family: "Nunito"; src: url("./fonts/nunito-latin-800-normal.woff2") format("woff2"); font-weight: 800; font-display: block; }}
      @font-face {{ font-family: "Klee One"; src: url("./fonts/klee-one-japanese-600-normal.woff2") format("woff2"); font-weight: 600; font-display: block; unicode-range: U+3000-9FFF, U+FF00-FFEF; }}
      @font-face {{ font-family: "Klee One"; src: url("./fonts/klee-one-latin-600-normal.woff2") format("woff2"); font-weight: 600; font-display: block; unicode-range: U+0000-00FF, U+2000-206F; }}
      :root {{
        --ink:#2d2926; --paper:#fff9ef; --accent:{theme['accent']}; --accent2:{theme['accent2']};
        --navy:#25374a; --gold:#e9b949; --orange:#e98940;
      }}
      * {{ margin:0; padding:0; box-sizing:border-box; }}
      html,body {{ width:1080px; height:1920px; overflow:hidden; background:{theme['sky_top']}; font-family:"Nunito",sans-serif; color:var(--ink); }}
      #root {{ position:relative; width:1080px; height:1920px; overflow:hidden; }}
      .layer {{ position:absolute; inset:0; pointer-events:none; }}
      .jp {{ font-family:"Klee One", serif; font-weight:600; }}
      #brand-pill {{ position:absolute; top:224px; left:86px; z-index:48; display:inline-flex; align-items:center; gap:10px; padding:9px 20px; border-radius:999px; background:rgba(255,249,239,0.95); border:3px solid rgba(45,41,38,0.24); font-family:"Fredoka",sans-serif; font-size:25px; font-weight:700; color:var(--navy); }}
      #brand-dot {{ width:13px; height:13px; border-radius:50%; background:var(--orange); border:2.5px solid var(--ink); }}
      #ep-pill {{ position:absolute; top:224px; right:166px; z-index:48; padding:9px 18px; border-radius:999px; background:{theme['badge_bg']}; border:3px solid var(--ink); font-family:"Fredoka",sans-serif; font-size:22px; font-weight:700; color:{theme['badge_txt']}; }}
      #caption-zone {{ position:absolute; top:298px; left:80px; right:160px; height:180px; display:flex; align-items:center; justify-content:center; z-index:46; overflow:hidden; }}
      .cap {{ position:absolute; width:100%; max-height:180px; text-align:center; font-family:"Nunito",sans-serif; font-size:40px; line-height:1.22; font-weight:800; color:var(--ink); text-shadow:-4px -4px 0 #fff9ef,4px -4px 0 #fff9ef,-4px 4px 0 #fff9ef,4px 4px 0 #fff9ef,0 5px 12px rgba(45,41,38,0.12); opacity:0; }}
      .cap strong {{ font-family:"Fredoka",sans-serif; color:var(--accent); }}
      #stage {{ position:absolute; left:80px; right:160px; top:486px; height:640px; display:flex; flex-direction:column; align-items:center; justify-content:center; z-index:36; }}
      .scene {{ position:absolute; width:100%; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:20px; opacity:0; }}
      .badge-chip {{ padding:8px 24px; border-radius:999px; font-family:"Fredoka",sans-serif; font-size:24px; font-weight:700; color:#fff9ef; background:{theme['badge_bg']}; border:3px solid var(--ink); letter-spacing:0.02em; }}
      .badge-chip.soft {{ background:#fff9ef; color:var(--navy); }}
      .hero-card {{ background:rgba(255,249,239,0.97); border:6px solid var(--ink); border-radius:42px; padding:26px 48px; box-shadow:0 14px 30px rgba(45,41,38,0.15); display:flex; flex-direction:column; align-items:center; gap:10px; }}
      .hero-glyph {{ font-family:"Klee One", serif; font-size:228px; font-weight:600; line-height:1.05; color:var(--accent); }}
      .pill-read {{ padding:10px 30px; border-radius:999px; background:#fff9ef; border:4px solid var(--ink); font-size:34px; font-weight:800; color:var(--navy); }}
      .compare-pill {{ display:inline-flex; align-items:center; gap:18px; padding:10px 28px; border-radius:999px; background:rgba(255,249,239,0.96); border:4px solid var(--ink); font-family:"Fredoka",sans-serif; font-size:44px; }}
      .cmp-sub {{ font-size:20px; font-family:"Nunito",sans-serif; font-weight:800; color:#526273; }}
      .vocab-word {{ font-family:"Klee One", serif; font-size:88px; font-weight:600; color:var(--accent); line-height:1.08; }}
      .vocab-mean {{ font-size:34px; font-weight:800; color:var(--navy); }}
      .stroke-card {{ background:#fff9ef; border:6px solid var(--ink); border-radius:40px; padding:20px; box-shadow:0 14px 28px rgba(45,41,38,0.14); display:flex; flex-direction:column; align-items:center; gap:8px; }}
      #quiz-wrap {{ position:absolute; left:80px; right:160px; top:556px; z-index:42; display:flex; flex-direction:column; align-items:center; gap:26px; opacity:0; }}
      #quiz-row {{ display:flex; gap:18px; justify-content:center; width:100%; }}
      .quiz-card {{ position:relative; width:256px; height:236px; border-radius:30px; background:rgba(255,249,239,0.98); border:6px solid var(--ink); box-shadow:0 12px 24px rgba(45,41,38,0.14); display:flex; flex-direction:column; align-items:center; justify-content:center; }}
      .quiz-card .q-letter {{ position:absolute; top:12px; left:18px; font-family:"Fredoka",sans-serif; font-size:30px; font-weight:700; color:var(--accent2); }}
      .quiz-card .q-text {{ font-family:"Fredoka",sans-serif; font-weight:700; color:var(--ink); margin-top:16px; text-align:center; }}
      #timer-track {{ width:580px; height:20px; border-radius:999px; background:rgba(45,41,38,0.14); border:3.5px solid var(--ink); overflow:hidden; }}
      #timer-fill {{ width:100%; height:100%; transform-origin:left center; transform:scaleX(1); background:linear-gradient(90deg,#e9b949,{theme['accent']},{theme['accent2']}); }}
      #mochi-wrap {{ position:absolute; left:76px; top:1158px; width:336px; height:386px; z-index:38; transform-origin:50% 92%; }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{total:.2f}" data-width="1080" data-height="1920">
      <svg class="layer" viewBox="0 0 1080 1920" width="1080" height="1920">
        <defs>
          <linearGradient id="bgSky" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="{theme['sky_top']}" /><stop offset="100%" stop-color="{theme['sky_bot']}" />
          </linearGradient>
        </defs>
        <rect width="1080" height="1920" fill="url(#bgSky)" />
        <circle cx="500" cy="800" r="350" fill="{theme['orb']}" opacity="0.62" />
        <path d="M-40 1330 Q240 1200 540 1290 Q820 1190 1120 1300 L1120 1560 L-40 1560 Z" fill="{theme['hill_far']}" opacity="0.78" />
        <path d="M-40 1400 Q260 1320 560 1390 Q860 1330 1120 1395 L1120 1560 L-40 1560 Z" fill="{theme['hill_near']}" opacity="0.62" />
        <rect x="0" y="1496" width="1080" height="424" fill="{theme['floor']}" />
        <rect x="0" y="1490" width="1080" height="14" fill="#8e5e3e" stroke="#2d2926" stroke-width="3.5" />
      </svg>

      <div id="mochi-wrap"></div>

      <div id="stage">
        <div id="sc-hook" class="scene">
          <div class="badge-chip soft">{series_tag} · 1 CHARACTER A DAY</div>
          <div class="hero-card"><div class="hero-glyph" style="font-size:210px;">{ch}</div></div>
          <div class="pill-read">{html.escape(spec['hook_badge'])}</div>
        </div>

        <div id="sc-story" class="scene">
          <div class="badge-chip">{badge_text}</div>
          {story_svg}
        </div>

        <div id="sc-morph" class="scene">
          <div class="badge-chip">{badge_text}</div>
          <div class="hero-card">
            <div class="hero-glyph">{ch}</div>
            <div class="pill-read">{html.escape(spec['reading_display'])}</div>
          </div>
          {cross_html}
        </div>

        <div id="sc-stroke" class="scene">
          <div class="badge-chip">STROKE ORDER · {n_strokes} STROKES</div>
          <div class="stroke-card">{stroke_svg}</div>
        </div>

        <div id="sc-vocab" class="scene">
          <div class="badge-chip soft">EXAMPLE WORD</div>
          {vocab_svg}
          <div class="vocab-word">{html.escape(spec['example_word'])}</div>
          <div class="vocab-mean">{html.escape(spec['example_meaning'])}</div>
        </div>

        <div id="sc-cta" class="scene">
          <div class="hero-card" style="padding:22px 46px;">
            <div class="hero-glyph" style="font-size:176px;">{ch}</div>
            <div class="pill-read">{html.escape(spec['reading_display'])}</div>
          </div>
          <div class="badge-chip">{html.escape(spec['cta_badge'])}</div>
        </div>
      </div>

      <div id="quiz-wrap">
        <div class="badge-chip soft">{html.escape(spec['quiz_question'])}</div>
        <div id="quiz-row">{opt_cards_html}</div>
        <div id="timer-track"><div id="timer-fill"></div></div>
      </div>

      <div id="brand-pill"><span id="brand-dot"></span>@mochiteaches</div>
      <div id="ep-pill">{ep_badge}</div>

      <div id="caption-zone">
        <div id="cap-s1" class="cap">{html.escape(spec['cap_hook'])}</div>
        <div id="cap-s2" class="cap">{html.escape(spec['cap_story'])}</div>
        <div id="cap-s3" class="cap">{html.escape(spec['cap_morph'])}</div>
        <div id="cap-s4" class="cap">{html.escape(spec['cap_stroke'])}</div>
        <div id="cap-s5" class="cap">{html.escape(spec['cap_vocab'])}</div>
        <div id="cap-s6" class="cap">{html.escape(spec['quiz_question'])}</div>
        <div id="cap-s7" class="cap"><strong>{html.escape(spec['cap_answer'])}</strong></div>
        <div id="cap-cta" class="cap">{html.escape(spec['cap_cta'])}</div>
      </div>
    </div>

    <script>
      document.getElementById("mochi-wrap").innerHTML = MochiRig.createMochiSVG("mochi");
      gsap.set("#mochi-hand-seed", {{ opacity: 0 }});
      gsap.set(["#sc-hook","#sc-story","#sc-morph","#sc-stroke","#sc-vocab","#sc-cta","#quiz-wrap"], {{ opacity: 0 }});

      // Prepare KanjiVG stroke dash lengths for true calligraphy tracing
      document.querySelectorAll(".kvg-active").forEach((p) => {{
        const len = p.getTotalLength();
        p.style.strokeDasharray = String(len);
        p.style.strokeDashoffset = String(len);
        p.dataset.len = String(len);
      }});

      const tl = gsap.timeline({{ paused: true }});
      const TOTAL = {total:.2f};
      MochiRig.applyIdleAnimations(tl, "mochi", TOTAL);

      function showCap(id, s, e) {{
        const el = document.getElementById(id);
        tl.fromTo(el, {{ opacity:0, y:12, scale:0.97 }}, {{ opacity:1, y:0, scale:1, duration:0.18, ease:"power3.out" }}, s);
        tl.to(el, {{ opacity:0, y:-10, duration:0.14, ease:"power2.in" }}, Math.max(s+0.25, e-0.16));
        tl.set(el, {{ opacity:0, visibility:"hidden" }}, e);
      }}
      function showScene(id, s, e) {{
        tl.fromTo(id, {{ opacity:0, scale:0.88, y:18 }}, {{ opacity:1, scale:1, y:0, duration:0.32, ease:"back.out(1.4)", immediateRender:false }}, s);
        tl.to(id, {{ opacity:0, y:-16, duration:0.22, ease:"power2.in" }}, Math.max(s+0.4, e-0.24));
        tl.set(id, {{ opacity:0, visibility:"hidden" }}, e);
      }}
      function traceStroke(pathSel, numSel, tStart, dur) {{
        const p = document.querySelector(pathSel);
        if (!p) return;
        const len = parseFloat(p.dataset.len || "100");
        tl.fromTo(numSel, {{ opacity:0, scale:0.6 }}, {{ opacity:1, scale:1, duration:0.18, ease:"back.out(2)", immediateRender:false }}, tStart);
        tl.fromTo(pathSel, {{ strokeDashoffset: len }}, {{ strokeDashoffset: 0, duration: dur, ease:"power1.inOut", immediateRender:false }}, tStart);
      }}

      showCap("cap-s1", 0.12, {s2['start'] - 0.04:.2f});
      showCap("cap-s2", {s2['start']:.2f}, {s3['start'] - 0.04:.2f});
      showCap("cap-s3", {s3['start']:.2f}, {s4['start'] - 0.04:.2f});
      showCap("cap-s4", {s4['start']:.2f}, {s5['start'] - 0.04:.2f});
      showCap("cap-s5", {s5['start']:.2f}, {s6_q['start'] - 0.04:.2f});
      showCap("cap-s6", {s6_q['start']:.2f}, {s7_a['start'] - 0.04:.2f});
      showCap("cap-s7", {s7_a['start']:.2f}, {s7_cta['start'] - 0.04:.2f});
      showCap("cap-cta", {s7_cta['start']:.2f}, {total - 0.12:.2f});

      MochiRig.setExpression(tl, "mochi", "amazed", 0.05);
      showScene("#sc-hook", 0.05, {s2['start'] - 0.02:.2f});

      MochiRig.setExpression(tl, "mochi", "curious", {s2['start']:.2f});
      showScene("#sc-story", {s2['start']:.2f}, {s3['start'] - 0.02:.2f});
      {yama_overlay_js}

      MochiRig.setExpression(tl, "mochi", "happy", {s3['start']:.2f});
      showScene("#sc-morph", {s3['start']:.2f}, {s4['start'] - 0.02:.2f});

      MochiRig.setExpression(tl, "mochi", "thinking", {s4['start']:.2f});
      showScene("#sc-stroke", {s4['start']:.2f}, {s5['start'] - 0.02:.2f});
      {stroke_js}

      MochiRig.setExpression(tl, "mochi", "happy", {s5['start']:.2f});
      showScene("#sc-vocab", {s5['start']:.2f}, {s6_q['start'] - 0.02:.2f});

      MochiRig.setExpression(tl, "mochi", "thinking", {s6_q['start']:.2f});
      tl.fromTo("#quiz-wrap", {{ opacity:0, y:22 }}, {{ opacity:1, y:0, duration:0.32, ease:"back.out(1.4)", immediateRender:false }}, {s6_q['start']:.2f});
      tl.fromTo("#timer-fill", {{ scaleX:1 }}, {{ scaleX:0, duration:1.65, ease:"none", immediateRender:false }}, {s6_q['end']:.2f});

      MochiRig.setExpression(tl, "mochi", "celebrate", {s7_a['start']:.2f});
      tl.to("#mochi-wrap", {{ y:-44, duration:0.25, ease:"power2.out" }}, {s7_a['start']:.2f});
      tl.to("#mochi-wrap", {{ y:0, duration:0.28, ease:"bounce.out" }}, {s7_a['start'] + 0.25:.2f});
      tl.to({json.dumps(dim_cards)}, {{ opacity:0.28, scale:0.92, duration:0.26, ease:"power2.out" }}, {s7_a['start']:.2f});
      tl.to("#quiz-card-{ans_lbl}", {{ scale:1.1, y:-12, borderColor:"#e9b949", backgroundColor:"#fff4d6", duration:0.34, ease:"back.out(1.6)" }}, {s7_a['start']:.2f});
      tl.to("#timer-track", {{ opacity:0.18, duration:0.22 }}, {s7_a['start']:.2f});
      tl.to("#quiz-wrap", {{ opacity:0, y:-18, duration:0.24, ease:"power2.in" }}, {s7_cta['start'] - 0.24:.2f});
      tl.set("#quiz-wrap", {{ opacity:0, visibility:"hidden" }}, {s7_cta['start']:.2f});

      tl.fromTo("#sc-cta", {{ opacity:0, scale:0.88, y:18 }}, {{ opacity:1, scale:1, y:0, duration:0.32, ease:"back.out(1.4)", immediateRender:false }}, {s7_cta['start']:.2f});
      MochiRig.setExpression(tl, "mochi", "happy", {s7_cta['start'] + 0.08:.2f});

      window.__timelines = window.__timelines || {{}};
      window.__timelines["main"] = tl;
      tl.seek(0);
    </script>
  </body>
</html>
"""
