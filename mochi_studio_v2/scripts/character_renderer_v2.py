#!/usr/bin/env python3
"""Upgraded v2 Visual Storytelling & KanjiVG Animation Renderer
for MochiTeaches "One Japanese Character a Day" (`character_daily`).

Design upgrades over v1:
- 25–35% larger mobile-first educational visuals, hero glyphs, and stroke cards
- Meaningful frame-0 visual hooks (zero empty openings or logo intros)
- Active teacher Mochi with wooden pointer wand, eye gaze tracking, arm pointing,
  reaction nods, thinking tilt, and celebrate bounce (leaves shared `mochi.js` untouched!)
- 8 bespoke SVG story + vocabulary illustrations with authentic KanjiVG stroke overlays
- Production-ready branding (zero Pilot/Test/Demo labels) + dynamic next-lesson preview
- Headless-Chrome cover PNG renderer using bundled offline Fredoka/Nunito/Klee One WOFF2
  (eliminates Pillow `segoeuib.ttf` missing-glyph tofu boxes on Japanese text!)

Attribution:
- Stroke-order SVG path geometry uses KanjiVG (https://kanjivg.tagaini.net/)
  © Ulrich Apel, licensed under Creative Commons Attribution-Share Alike 3.0.
"""

from __future__ import annotations

import html
import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from character_renderer import parse_kanjivg_strokes
from social_renderer import _find_chrome

STUDIO_ROOT = Path(__file__).resolve().parent.parent


def _theme_v2(scene_kind: str) -> dict[str, str]:
    themes = {
        "hiragana_a_apple": {
            "sky_top": "#FFF6E5", "sky_bot": "#F5DFC2",
            "hill_far": "#D7E4CE", "hill_near": "#BDD1B2",
            "floor": "#E3CEAC", "accent": "#C23B2B", "accent2": "#3F6A65",
            "badge_bg": "#C23B2B", "badge_txt": "#FFF9EF", "orb": "#FFFBF2",
            "glow": "#FFD97D",
        },
        "hiragana_i_koi": {
            "sky_top": "#EDF7F5", "sky_bot": "#CEE8E3",
            "hill_far": "#B8DCD6", "hill_near": "#9ECBC3",
            "floor": "#D8CBB3", "accent": "#2E6F68", "accent2": "#D96A3B",
            "badge_bg": "#2E6F68", "badge_txt": "#FFF9EF", "orb": "#F7FFFD",
            "glow": "#F7B57E",
        },
        "hiragana_u_ear": {
            "sky_top": "#EEF6FC", "sky_bot": "#D0E5F5",
            "hill_far": "#BDD7EA", "hill_near": "#A1C5DF",
            "floor": "#DDD0B8", "accent": "#28587A", "accent2": "#D97F3A",
            "badge_bg": "#28587A", "badge_txt": "#FFF9EF", "orb": "#F8FCFF",
            "glow": "#FFE08A",
        },
        "hiragana_e_bird": {
            "sky_top": "#FFF1E8", "sky_bot": "#F7D3C0",
            "hill_far": "#E6CBC4", "hill_near": "#D1B5B4",
            "floor": "#DFCBB1", "accent": "#B84735", "accent2": "#35586C",
            "badge_bg": "#B84735", "badge_txt": "#FFF9EF", "orb": "#FFF9F4",
            "glow": "#FFD97A",
        },
        "hiragana_o_golf": {
            "sky_top": "#F2F8E9", "sky_bot": "#D8E8C5",
            "hill_far": "#C3DCB0", "hill_near": "#A7C992",
            "floor": "#D9C9A9", "accent": "#466E36", "accent2": "#C23B2B",
            "badge_bg": "#466E36", "badge_txt": "#FFF9EF", "orb": "#FBFFF5",
            "glow": "#FFE17D",
        },
        "katakana_a_axe": {
            "sky_top": "#EEF4F9", "sky_bot": "#D4E3EE",
            "hill_far": "#C2D5E3", "hill_near": "#ABC2D4",
            "floor": "#D8CFC0", "accent": "#25374A", "accent2": "#C23B2B",
            "badge_bg": "#25374A", "badge_txt": "#FFF9EF", "orb": "#FFFFFF",
            "glow": "#F2C14E",
        },
        "katakana_i_easel": {
            "sky_top": "#F5F0FA", "sky_bot": "#E1D6EE",
            "hill_far": "#D0C4E0", "hill_near": "#B9AAD0",
            "floor": "#DDD0BF", "accent": "#4C3B6E", "accent2": "#C96A3B",
            "badge_bg": "#4C3B6E", "badge_txt": "#FFF9EF", "orb": "#FCF9FF",
            "glow": "#F5C469",
        },
        "kanji_yama_mountain": {
            "sky_top": "#FDEED6", "sky_bot": "#ECCFAE",
            "hill_far": "#D4CAC0", "hill_near": "#B8C7B6",
            "floor": "#DECDB3", "accent": "#2F6660", "accent2": "#C23B2B",
            "badge_bg": "#2F6660", "badge_txt": "#FFF9EF", "orb": "#FFF1D4",
            "glow": "#FFE078",
        },
        "generic_kanjivg_character": {
            "sky_top": "#F6F1E5", "sky_bot": "#E8DFCB",
            "hill_far": "#D4DDD4", "hill_near": "#BCCABB",
            "floor": "#DFD1B8", "accent": "#25374A", "accent2": "#C23B2B",
            "badge_bg": "#25374A", "badge_txt": "#FFF9EF", "orb": "#FFFBF2",
            "glow": "#F2C14E",
        },
    }
    return themes.get(scene_kind, themes["generic_kanjivg_character"])


def _kvg_overlay_group(stroke_data: dict[str, Any], *, tx: float = 0, ty: float = 0, scale: float = 1.0,
                       color: str = "#FFE17D", width: float = 8.5, uid: str = "ov") -> str:
    """Embed authentic KanjiVG path geometry as a morph overlay aligned over a story illustration."""
    paths = []
    for i, p in enumerate(stroke_data["paths"], start=1):
        d = html.escape(p["d"])
        paths.append(
            f'<path id="{uid}-s{i}" class="morph-stroke" d="{d}" fill="none" stroke="{color}" '
            f'stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round" />'
        )
    return f'<g id="{uid}-group" transform="translate({tx:.1f},{ty:.1f}) scale({scale:.3f})">{"".join(paths)}</g>'


def _build_story_and_vocab_svgs_v2(scene_kind: str, stroke_data: dict[str, Any], accent: str) -> tuple[str, str]:
    """Return large, bespoke (story_svg, vocab_svg) illustrations with exact KanjiVG morph overlays."""
    if scene_kind == "hiragana_a_apple":
        # Align 0..109 KanjiVG space cleanly onto the apple body
        ov = _kvg_overlay_group(stroke_data, tx=118, ty=26, scale=3.15, color="#FFE380", width=9.0, uid="ov")
        story_svg = f"""
        <svg id="story-svg" viewBox="0 0 580 420" width="720" height="520">
          <rect x="20" y="14" width="540" height="392" rx="44" fill="#FFF9EF" stroke="#2D2926" stroke-width="6" />
          <circle cx="290" cy="212" r="158" fill="#FCECD8" opacity="0.72" />
          <!-- Stem (echoes stroke 2) -->
          <path d="M294 64 C290 100 278 144 282 288" fill="none" stroke="#6E4626" stroke-width="18" stroke-linecap="round" />
          <!-- Top twig cross (echoes stroke 1) -->
          <path d="M196 126 Q286 116 372 102" fill="none" stroke="#5A7D4D" stroke-width="14" stroke-linecap="round" />
          <!-- Leaf -->
          <path d="M298 92 Q358 38 394 82 Q350 122 298 92 Z" fill="#76966A" stroke="#2D2926" stroke-width="5" />
          <!-- Lush red apple -->
          <path id="story-obj" d="M290 144 C206 128 134 188 152 276 C168 346 234 378 288 358 C348 378 418 342 428 268 C438 186 374 132 290 144 Z"
                fill="#D94E3B" stroke="#2D2926" stroke-width="7" />
          <ellipse cx="222" cy="218" rx="22" ry="38" fill="#F69E8E" opacity="0.62" transform="rotate(-18 222 218)" />
          <!-- Authentic KanjiVG あ morph overlay -->
          {ov}
          <!-- Cute ant that actually crawls along あ stroke 3! -->
          <g id="story-ant" transform="translate(324,165)">
            <circle cx="0" cy="0" r="11" fill="#2D2926" />
            <circle cx="-15" cy="3" r="9" fill="#2D2926" />
            <circle cx="-28" cy="5" r="7.5" fill="#2D2926" />
            <path d="M-2 -10 L8 -20 M3 -9 L15 -14" stroke="#2D2926" stroke-width="3" stroke-linecap="round" />
            <circle cx="4" cy="-2" r="2.5" fill="#FFF9EF" />
          </g>
        </svg>"""
        vocab_svg = """
        <svg viewBox="0 0 500 290" width="540" height="314">
          <rect x="14" y="14" width="472" height="262" rx="38" fill="#FFF2D6" stroke="#2D2926" stroke-width="6" />
          <circle cx="250" cy="148" r="66" fill="#F29F3D" stroke="#2D2926" stroke-width="5" />
          <g stroke="#E98940" stroke-width="8" stroke-linecap="round">
            <line x1="250" y1="44" x2="250" y2="66" /><line x1="164" y1="84" x2="180" y2="98" />
            <line x1="336" y1="84" x2="320" y2="98" /><line x1="138" y1="152" x2="158" y2="152" />
            <line x1="362" y1="152" x2="342" y2="152" />
          </g>
          <path d="M18 206 Q142 152 258 190 Q374 152 482 206 L482 252 Q482 272 460 272 L40 272 Q18 272 18 252 Z" fill="#8EAD7F" stroke="#2D2926" stroke-width="5" />
          <path d="M18 228 Q200 202 482 232 L482 254 Q482 272 460 272 L40 272 Q18 272 18 254 Z" fill="#6B9263" opacity="0.88" />
          <!-- Tiny morning bird -->
          <path d="M352 98 Q364 88 376 98 Q388 88 400 98" fill="none" stroke="#2D2926" stroke-width="4" stroke-linecap="round" />
        </svg>"""
        return story_svg, vocab_svg

    if scene_kind == "hiragana_i_koi":
        ov = _kvg_overlay_group(stroke_data, tx=118, ty=26, scale=3.15, color="#FFE380", width=9.0, uid="ov")
        story_svg = f"""
        <svg id="story-svg" viewBox="0 0 580 420" width="720" height="520">
          <rect x="20" y="14" width="540" height="392" rx="44" fill="#DFF3EF" stroke="#2D2926" stroke-width="6" />
          <!-- Pond ripples -->
          <ellipse cx="290" cy="215" rx="220" ry="152" fill="none" stroke="#96C9C1" stroke-width="5" stroke-dasharray="14 10" />
          <ellipse cx="290" cy="215" rx="154" ry="102" fill="none" stroke="#AED9D2" stroke-width="4" />
          <!-- Lily pad -->
          <path d="M88 322 C66 294 94 256 128 274 L112 296 L138 292 C142 326 112 344 88 322 Z" fill="#76966A" stroke="#2D2926" stroke-width="4" />
          <!-- Left koi fish (tall stroke 1!) -->
          <g id="story-koi-l">
            <path d="M188 118 C166 176 174 248 214 282 C232 296 244 274 236 248 C222 204 218 164 206 118 Z"
                  fill="#E98940" stroke="#2D2926" stroke-width="6" stroke-linejoin="round" />
            <circle cx="196" cy="144" r="5" fill="#2D2926" />
            <path d="M214 282 L202 316 L232 302 Z" fill="#FFF9EF" stroke="#2D2926" stroke-width="4" />
            <ellipse cx="196" cy="212" rx="12" ry="18" fill="#FFF9EF" opacity="0.85" />
          </g>
          <!-- Right koi fish (shorter stroke 2!) -->
          <g id="story-koi-r">
            <path d="M352 142 C386 168 416 208 410 256 C394 260 378 240 368 206 C360 182 348 162 342 148 Z"
                  fill="#C23B2B" stroke="#2D2926" stroke-width="6" stroke-linejoin="round" />
            <circle cx="358" cy="160" r="4.5" fill="#2D2926" />
            <path d="M408 256 L426 280 L394 274 Z" fill="#FFF9EF" stroke="#2D2926" stroke-width="4" />
            <ellipse cx="384" cy="198" rx="9" ry="14" fill="#FFF9EF" opacity="0.85" />
          </g>
          <!-- Authentic KanjiVG い overlay -->
          {ov}
        </svg>"""
        vocab_svg = """
        <svg viewBox="0 0 500 290" width="540" height="314">
          <rect x="14" y="14" width="472" height="262" rx="38" fill="#FFF8E8" stroke="#2D2926" stroke-width="6" />
          <!-- Ground hill -->
          <path d="M18 228 Q250 198 482 228 L482 272 L18 272 Z" fill="#CFE0C3" />
          <!-- Cute Shiba Inu puppy -->
          <g transform="translate(250,152)">
            <ellipse cx="0" cy="64" rx="56" ry="38" fill="#E69E55" stroke="#2D2926" stroke-width="5" />
            <ellipse cx="0" cy="68" rx="34" ry="26" fill="#FFF9EF" />
            <!-- Curled tail -->
            <path d="M48 56 C84 36 86 8 62 12 C48 14 52 38 40 48" fill="#E69E55" stroke="#2D2926" stroke-width="5" stroke-linecap="round" />
            <!-- Ears -->
            <polygon points="-48,-24 -58,-80 -12,-46" fill="#E69E55" stroke="#2D2926" stroke-width="5" stroke-linejoin="round" />
            <polygon points="48,-24 58,-80 12,-46" fill="#E69E55" stroke="#2D2926" stroke-width="5" stroke-linejoin="round" />
            <!-- Head -->
            <ellipse cx="0" cy="-6" rx="64" ry="52" fill="#E69E55" stroke="#2D2926" stroke-width="5" />
            <path d="M-54 -4 Q-30 -20 0 2 Q30 -20 54 -4 C54 34 30 44 0 44 C-30 44 -54 34 -54 -4 Z" fill="#FFF9EF" />
            <circle cx="-24" cy="-10" r="7" fill="#2D2926" /><circle cx="24" cy="-10" r="7" fill="#2D2926" />
            <circle cx="-21" cy="-13" r="2.5" fill="#FFF9EF" /><circle cx="27" cy="-13" r="2.5" fill="#FFF9EF" />
            <ellipse cx="0" cy="10" rx="8" ry="6" fill="#2D2926" />
            <path d="M-12 20 Q0 30 12 20" fill="none" stroke="#2D2926" stroke-width="4" stroke-linecap="round" />
            <ellipse cx="-38" cy="14" rx="10" ry="6" fill="#F1B8BF" opacity="0.7" />
            <ellipse cx="38" cy="14" rx="10" ry="6" fill="#F1B8BF" opacity="0.7" />
          </g>
        </svg>"""
        return story_svg, vocab_svg

    if scene_kind == "hiragana_u_ear":
        ov = _kvg_overlay_group(stroke_data, tx=118, ty=26, scale=3.15, color="#FFE380", width=9.0, uid="ov")
        story_svg = f"""
        <svg id="story-svg" viewBox="0 0 580 420" width="720" height="520">
          <rect x="20" y="14" width="540" height="392" rx="44" fill="#F7FCFF" stroke="#2D2926" stroke-width="6" />
          <!-- Sound waves floating toward ear -->
          <g id="story-waves" fill="none" stroke="#4D96C4" stroke-width="7" stroke-linecap="round">
            <path d="M126 172 Q102 214 126 256" />
            <path d="M90 144 Q52 214 90 284" opacity="0.7" />
            <path d="M454 172 Q478 214 454 256" />
            <path d="M490 144 Q528 214 490 284" opacity="0.7" />
          </g>
          <!-- Stylized tilted ear echoing う! -->
          <g id="story-ear">
            <path d="M242 74 C272 80 294 86 306 88" fill="none" stroke="#D97F3A" stroke-width="20" stroke-linecap="round" />
            <path d="M222 158 C242 156 290 132 320 138 C362 146 376 202 356 266 C338 320 298 352 248 366 C206 376 196 322 224 274 C252 226 226 192 222 158 Z"
                  fill="#F7C7A3" stroke="#2D2926" stroke-width="7" stroke-linejoin="round" />
            <path d="M250 184 C290 174 320 198 310 246 C302 284 274 306 248 312" fill="none" stroke="#D69470" stroke-width="10" stroke-linecap="round" />
          </g>
          {ov}
        </svg>"""
        vocab_svg = """
        <svg viewBox="0 0 500 290" width="540" height="314">
          <rect x="14" y="14" width="472" height="262" rx="38" fill="#DCF0FA" stroke="#2D2926" stroke-width="6" />
          <circle cx="388" cy="74" r="34" fill="#F4C152" stroke="#2D2926" stroke-width="4" />
          <!-- Sailboat -->
          <path d="M168 158 L272 158 L254 186 L184 186 Z" fill="#C23B2B" stroke="#2D2926" stroke-width="5" stroke-linejoin="round" />
          <line x1="220" y1="158" x2="220" y2="74" stroke="#2D2926" stroke-width="6" />
          <polygon points="222,78 274,148 222,148" fill="#FFF9EF" stroke="#2D2926" stroke-width="5" stroke-linejoin="round" />
          <!-- Layered ocean waves -->
          <path d="M18 182 Q82 158 146 182 Q210 206 274 182 Q338 158 402 182 Q446 196 482 182 L482 272 L18 272 Z" fill="#4E95B8" stroke="#2D2926" stroke-width="5" />
          <path d="M18 222 Q94 198 170 222 Q246 246 322 222 Q398 198 482 222 L482 272 L18 272 Z" fill="#2E6F92" />
          <path d="M62 246 Q102 232 142 246 M298 250 Q340 236 382 250" fill="none" stroke="#DCEFF7" stroke-width="6" stroke-linecap="round" />
        </svg>"""
        return story_svg, vocab_svg

    if scene_kind == "hiragana_e_bird":
        ov = _kvg_overlay_group(stroke_data, tx=118, ty=26, scale=3.15, color="#FFE380", width=9.0, uid="ov")
        story_svg = f"""
        <svg id="story-svg" viewBox="0 0 580 420" width="720" height="520">
          <rect x="20" y="14" width="540" height="392" rx="44" fill="#FFF5EE" stroke="#2D2926" stroke-width="6" />
          <!-- Soft sunset clouds -->
          <circle cx="290" cy="218" r="144" fill="#FCE0D2" opacity="0.65" />
          <path d="M74 114 Q98 92 126 106 Q150 86 178 106 Q190 112 186 128 L66 128 Z" fill="#FFFFFF" opacity="0.88" />
          <!-- Energetic swooping bird echoing え strokes! -->
          <g id="story-bird">
            <!-- Crest tick (stroke 1) -->
            <path d="M244 74 C266 78 292 84 316 88" fill="none" stroke="#E98940" stroke-width="18" stroke-linecap="round" />
            <!-- Sweeping wing-and-tail zigzag (stroke 2) -->
            <path d="M214 166 L318 134 L198 298 Q266 230 302 242 Q328 252 324 304 Q346 322 414 306"
                  fill="none" stroke="#35586C" stroke-width="36" stroke-linecap="round" stroke-linejoin="round" />
            <path d="M214 166 L318 134 L198 298 Q266 230 302 242 Q328 252 324 304 Q346 322 414 306"
                  fill="none" stroke="#C23B2B" stroke-width="18" stroke-linecap="round" stroke-linejoin="round" />
            <!-- Tiny beak & eye -->
            <circle cx="316" cy="138" r="18" fill="#25374A" stroke="#2D2926" stroke-width="5" />
            <circle cx="321" cy="134" r="4" fill="#FFF9EF" />
            <polygon points="334,132 362,140 334,148" fill="#E9B949" stroke="#2D2926" stroke-width="4" stroke-linejoin="round" />
          </g>
          {ov}
        </svg>"""
        vocab_svg = """
        <svg viewBox="0 0 500 290" width="540" height="314">
          <rect x="14" y="14" width="472" height="262" rx="38" fill="#FBEFE6" stroke="#2D2926" stroke-width="6" />
          <!-- Station canopy & sign -->
          <rect x="78" y="48" width="344" height="26" rx="10" fill="#3F6A65" stroke="#2D2926" stroke-width="5" />
          <rect x="168" y="84" width="164" height="58" rx="12" fill="#FFFFFF" stroke="#2D2926" stroke-width="5" />
          <rect x="174" y="122" width="152" height="14" rx="4" fill="#76966A" />
          <text x="250" y="116" text-anchor="middle" font-family="Klee One,serif" font-size="30" font-weight="600" fill="#2D2926">えき</text>
          <!-- Platform line -->
          <rect x="18" y="232" width="464" height="40" rx="10" fill="#CFC4B4" stroke="#2D2926" stroke-width="4" />
          <line x1="24" y1="244" x2="476" y2="244" stroke="#E9B949" stroke-width="8" />
          <!-- Cute commuter train -->
          <rect x="52" y="156" width="396" height="76" rx="18" fill="#FFF9EF" stroke="#2D2926" stroke-width="5" />
          <rect x="56" y="196" width="388" height="16" fill="#C23B2B" />
          <rect x="86" y="168" width="60" height="24" rx="6" fill="#88B5CE" stroke="#2D2926" stroke-width="3.5" />
          <rect x="170" y="168" width="60" height="24" rx="6" fill="#88B5CE" stroke="#2D2926" stroke-width="3.5" />
          <rect x="254" y="168" width="60" height="24" rx="6" fill="#88B5CE" stroke="#2D2926" stroke-width="3.5" />
          <rect x="338" y="168" width="60" height="24" rx="6" fill="#88B5CE" stroke="#2D2926" stroke-width="3.5" />
        </svg>"""
        return story_svg, vocab_svg

    if scene_kind == "hiragana_o_golf":
        ov = _kvg_overlay_group(stroke_data, tx=118, ty=26, scale=3.15, color="#FFE380", width=9.0, uid="ov")
        story_svg = f"""
        <svg id="story-svg" viewBox="0 0 580 420" width="720" height="520">
          <rect x="20" y="14" width="540" height="392" rx="44" fill="#F2F9E8" stroke="#2D2926" stroke-width="6" />
          <!-- Putting green hill -->
          <path d="M24 316 Q290 248 556 316 L556 376 Q556 402 526 402 L54 402 Q24 402 24 376 Z" fill="#95BE7E" stroke="#2D2926" stroke-width="5" />
          <!-- Flag stick on far right -->
          <line x1="474" y1="292" x2="474" y2="174" stroke="#2D2926" stroke-width="5" />
          <polygon points="474,174 522,190 474,206" fill="#C23B2B" stroke="#2D2926" stroke-width="4" />
          <!-- Stylized golf club + curved ball path (echoing お strokes 1 & 2) -->
          <g id="story-golf">
            <path d="M188 136 L296 118" fill="none" stroke="#2D2926" stroke-width="18" stroke-linecap="round" />
            <path d="M250 76 C252 152 248 258 250 302 C250 330 202 316 184 282 C202 232 292 186 356 196 C418 206 436 276 346 314"
                  fill="none" stroke="#466E36" stroke-width="24" stroke-linecap="round" stroke-linejoin="round" />
          </g>
          <!-- Bright floating golf ball (stroke 3 DOT — separates お from あ!) -->
          <g id="story-ball">
            <circle cx="364" cy="112" r="24" fill="#FFFFFF" stroke="#C23B2B" stroke-width="7" />
            <circle cx="356" cy="105" r="5" fill="#E6EAE0" />
            <path d="M388 86 L406 72 M396 116 L418 118" stroke="#E9B949" stroke-width="6" stroke-linecap="round" />
          </g>
          {ov}
        </svg>"""
        vocab_svg = """
        <svg viewBox="0 0 500 290" width="540" height="314">
          <rect x="14" y="14" width="472" height="262" rx="38" fill="#FFF3E0" stroke="#2D2926" stroke-width="6" />
          <!-- Friendly traditional red Oni mask -->
          <g transform="translate(250,152)">
            <!-- Golden horns -->
            <polygon points="-46,-54 -66,-110 -16,-70" fill="#E9B949" stroke="#2D2926" stroke-width="5" stroke-linejoin="round" />
            <polygon points="46,-54 66,-110 16,-70" fill="#E9B949" stroke="#2D2926" stroke-width="5" stroke-linejoin="round" />
            <!-- Fluffy hair tuft -->
            <circle cx="-38" cy="-64" r="22" fill="#2D2926" /><circle cx="0" cy="-76" r="26" fill="#2D2926" /><circle cx="38" cy="-64" r="22" fill="#2D2926" />
            <!-- Face -->
            <rect x="-78" y="-56" width="156" height="140" rx="64" fill="#D9483B" stroke="#2D2926" stroke-width="6" />
            <!-- Expressive eyebrows -->
            <path d="M-50 -20 L-16 -6 M50 -20 L16 -6" stroke="#2D2926" stroke-width="8" stroke-linecap="round" />
            <!-- Eyes -->
            <circle cx="-30" cy="8" r="14" fill="#FFF9EF" stroke="#2D2926" stroke-width="5" />
            <circle cx="30" cy="8" r="14" fill="#FFF9EF" stroke="#2D2926" stroke-width="5" />
            <circle cx="-28" cy="8" r="6" fill="#2D2926" /><circle cx="28" cy="8" r="6" fill="#2D2926" />
            <!-- Nose -->
            <ellipse cx="0" cy="28" rx="14" ry="9" fill="#B63026" stroke="#2D2926" stroke-width="4" />
            <!-- Cheeky smile + little fangs -->
            <path d="M-40 50 Q0 76 40 50" fill="#FFF9EF" stroke="#2D2926" stroke-width="5" stroke-linejoin="round" />
            <polygon points="-24,54 -16,66 -8,54" fill="#FFF9EF" stroke="#2D2926" stroke-width="3" />
            <polygon points="8,54 16,66 24,54" fill="#FFF9EF" stroke="#2D2926" stroke-width="3" />
          </g>
        </svg>"""
        return story_svg, vocab_svg

    if scene_kind == "katakana_a_axe":
        ov = _kvg_overlay_group(stroke_data, tx=118, ty=26, scale=3.15, color="#F4C152", width=9.0, uid="ov")
        story_svg = f"""
        <svg id="story-svg" viewBox="0 0 580 420" width="720" height="520">
          <rect x="20" y="14" width="540" height="392" rx="44" fill="#FFFFFF" stroke="#25374A" stroke-width="6" />
          <g stroke="rgba(37,55,74,0.09)" stroke-width="2">
            <line x1="20" y1="112" x2="560" y2="112" /><line x1="20" y1="210" x2="560" y2="210" /><line x1="20" y1="308" x2="560" y2="308" />
            <line x1="155" y1="14" x2="155" y2="406" /><line x1="290" y1="14" x2="290" y2="406" /><line x1="425" y1="14" x2="425" y2="406" />
          </g>
          <!-- Axe handle (echoes stroke 2) -->
          <path d="M294 152 Q272 248 214 338" fill="none" stroke="#8E5E3E" stroke-width="30" stroke-linecap="round" />
          <!-- Metallic axe head (echoes stroke 1) -->
          <path d="M168 108 L404 82 C432 80 440 108 412 128 L302 204 L288 134 Z"
                fill="#4E738E" stroke="#25374A" stroke-width="7" stroke-linejoin="round" />
          <path d="M358 88 L406 84 C428 82 432 106 406 124 L346 164 Z" fill="#C7DFED" opacity="0.82" />
          <path d="M448 70 L476 52 M460 106 L488 106" stroke="#E9B949" stroke-width="8" stroke-linecap="round" />
          {ov}
        </svg>"""
        vocab_svg = """
        <svg viewBox="0 0 500 290" width="540" height="314">
          <rect x="14" y="14" width="472" height="262" rx="38" fill="#FFFFFF" stroke="#25374A" stroke-width="6" />
          <polygon points="196,138 304,138 250,264" fill="#E6B26C" stroke="#2D2926" stroke-width="6" stroke-linejoin="round" />
          <g stroke="#B88240" stroke-width="4">
            <line x1="212" y1="168" x2="286" y2="168" /><line x1="224" y1="202" x2="274" y2="202" />
            <line x1="234" y1="140" x2="264" y2="232" /><line x1="268" y1="140" x2="236" y2="232" />
          </g>
          <circle cx="250" cy="112" r="52" fill="#F8C8D4" stroke="#2D2926" stroke-width="6" />
          <circle cx="250" cy="70" r="42" fill="#FFF6DE" stroke="#2D2926" stroke-width="6" />
          <line x1="232" y1="56" x2="242" y2="62" stroke="#C23B2B" stroke-width="6" stroke-linecap="round" />
          <line x1="264" y1="62" x2="258" y2="74" stroke="#3F6A65" stroke-width="6" stroke-linecap="round" />
          <line x1="224" y1="112" x2="236" y2="118" stroke="#E9B949" stroke-width="6" stroke-linecap="round" />
          <line x1="270" y1="112" x2="282" y2="104" stroke="#25374A" stroke-width="6" stroke-linecap="round" />
          <path d="M148 82 L152 64 L156 82 L174 86 L156 90 L152 108 L148 90 L130 86 Z" fill="#E9B949" />
          <path d="M352 118 L356 104 L360 118 L374 122 L360 126 L356 140 L352 126 L338 122 Z" fill="#E98940" />
        </svg>"""
        return story_svg, vocab_svg

    if scene_kind == "katakana_i_easel":
        ov = _kvg_overlay_group(stroke_data, tx=118, ty=26, scale=3.15, color="#F4C152", width=9.0, uid="ov")
        story_svg = f"""
        <svg id="story-svg" viewBox="0 0 580 420" width="720" height="520">
          <rect x="20" y="14" width="540" height="392" rx="44" fill="#FCF9FF" stroke="#4C3B6E" stroke-width="6" />
          <!-- Faint grid -->
          <g stroke="rgba(76,59,110,0.08)" stroke-width="2">
            <line x1="20" y1="112" x2="560" y2="112" /><line x1="20" y1="210" x2="560" y2="210" /><line x1="20" y1="308" x2="560" y2="308" />
          </g>
          <!-- Stylized wooden artist's easel echoing イ! -->
          <g id="story-easel">
            <!-- Rear leg hint -->
            <line x1="302" y1="160" x2="366" y2="344" stroke="#C5B2D4" stroke-width="14" stroke-linecap="round" opacity="0.55" />
            <!-- Slanted canvas board (echoes stroke 1!) -->
            <path d="M342 82 C292 140 242 198 184 240" fill="none" stroke="#8E5E3E" stroke-width="28" stroke-linecap="round" />
            <rect x="208" y="106" width="126" height="84" rx="10" fill="#FFF9EF" stroke="#4C3B6E" stroke-width="6" transform="rotate(-38 271 148)" />
            <!-- Mini painted sunset inside canvas -->
            <circle cx="268" cy="144" r="18" fill="#E98940" opacity="0.85" />
            <!-- Vertical main post (echoes stroke 2!) -->
            <line x1="296" y1="162" x2="296" y2="348" stroke="#6E4626" stroke-width="26" stroke-linecap="round" />
          </g>
          {ov}
        </svg>"""
        vocab_svg = """
        <svg viewBox="0 0 500 290" width="540" height="314">
          <rect x="14" y="14" width="472" height="262" rx="38" fill="#F4EFFA" stroke="#4C3B6E" stroke-width="6" />
          <!-- Glass ink bottle -->
          <rect x="148" y="112" width="136" height="132" rx="22" fill="#DCE7F5" stroke="#2D2926" stroke-width="6" />
          <rect x="158" y="152" width="116" height="82" rx="14" fill="#3B4F8C" />
          <!-- Cap -->
          <rect x="184" y="64" width="64" height="48" rx="10" fill="#25374A" stroke="#2D2926" stroke-width="5" />
          <!-- Bottle label -->
          <rect x="174" y="168" width="84" height="44" rx="8" fill="#FFF9EF" stroke="#2D2926" stroke-width="3.5" />
          <text x="216" y="198" text-anchor="middle" font-family="Klee One,serif" font-size="24" font-weight="600" fill="#25374A">インク</text>
          <!-- Fountain pen nib + playful ink drops -->
          <polygon points="342,66 376,128 342,196 308,128" fill="#E9B949" stroke="#2D2926" stroke-width="5" stroke-linejoin="round" />
          <line x1="342" y1="66" x2="342" y2="146" stroke="#2D2926" stroke-width="4" />
          <circle cx="342" cy="148" r="6" fill="#2D2926" />
          <circle cx="342" cy="224" r="10" fill="#3B4F8C" />
          <circle cx="372" cy="240" r="6" fill="#3B4F8C" />
        </svg>"""
        return story_svg, vocab_svg

    if scene_kind == "kanji_yama_mountain":
        # Kanji 山 reference: scenic sunrise peaks morphing directly into authentic KanjiVG 山!
        ov = _kvg_overlay_group(stroke_data, tx=118, ty=26, scale=3.15, color="#FFE37A", width=10.0, uid="ov")
        story_svg = f"""
        <svg id="story-svg" viewBox="0 0 580 420" width="720" height="520">
          <defs>
            <linearGradient id="mSky2" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="#FFE7C4" /><stop offset="100%" stop-color="#F6C392" />
            </linearGradient>
          </defs>
          <rect x="20" y="14" width="540" height="392" rx="44" fill="url(#mSky2)" stroke="#2D2926" stroke-width="6" />
          <circle cx="290" cy="138" r="68" fill="#C23B2B" opacity="0.86" />
          <path d="M68 96 Q92 74 120 88 Q144 68 172 90 Q186 94 182 110 L62 110 Z" fill="#FFF9EF" opacity="0.88" />
          <path d="M396 108 Q418 88 442 100 Q464 84 488 104 L390 116 Z" fill="#FFF9EF" opacity="0.84" />
          <g id="story-peaks">
            <polygon points="58,342 158,182 256,342" fill="#5D7E73" stroke="#2D2926" stroke-width="6" stroke-linejoin="round" />
            <polygon points="124,236 158,182 190,236 172,224 158,238 140,224" fill="#FFF9EF" />
            <polygon points="334,342 434,172 528,342" fill="#54736A" stroke="#2D2926" stroke-width="6" stroke-linejoin="round" />
            <polygon points="398,230 434,172 468,230 448,218 434,234 416,218" fill="#FFF9EF" />
            <polygon points="160,342 290,92 420,342" fill="#2F6660" stroke="#2D2926" stroke-width="6" stroke-linejoin="round" />
            <polygon points="240,188 290,92 340,188 316,168 290,192 264,168" fill="#FFF9EF" />
          </g>
          <rect x="24" y="328" width="532" height="72" rx="22" fill="#EFE4D2" opacity="0.86" />
          {ov}
        </svg>"""
        vocab_svg = """
        <svg viewBox="0 0 500 290" width="540" height="314">
          <rect x="14" y="14" width="472" height="262" rx="38" fill="#E6F1F7" stroke="#2D2926" stroke-width="6" />
          <circle cx="394" cy="78" r="34" fill="#E9B949" stroke="#2D2926" stroke-width="4" />
          <path d="M72 246 Q188 136 226 76 Q250 86 274 76 Q312 136 428 246 Z" fill="#46627A" stroke="#2D2926" stroke-width="6" stroke-linejoin="round" />
          <path d="M188 138 Q226 76 250 82 Q274 76 312 138 Q286 122 272 138 Q250 120 228 138 Q210 122 188 138 Z" fill="#FFF9EF" stroke="#2D2926" stroke-width="5" />
          <path d="M18 246 Q250 218 482 246 L482 272 L18 272 Z" fill="#6F9368" />
        </svg>"""
        return story_svg, vocab_svg

    # Honest, clean generic KanjiVG stroke-card fallback for any future unseen character
    ov = _kvg_overlay_group(stroke_data, tx=118, ty=26, scale=3.15, color=accent, width=7.5, uid="ov")
    base_guides = _kvg_overlay_group(stroke_data, tx=118, ty=26, scale=3.15, color="rgba(45,41,38,0.12)", width=9.0, uid="bg")
    story_svg = f"""
    <svg id="story-svg" viewBox="0 0 580 420" width="720" height="520">
      <rect x="20" y="14" width="540" height="392" rx="44" fill="#FFF9EF" stroke="#2D2926" stroke-width="6" />
      <rect x="116" y="28" width="348" height="364" rx="28" fill="#F8F3E6" stroke="rgba(45,41,38,0.14)" stroke-width="3" />
      <line x1="290" y1="36" x2="290" y2="384" stroke="rgba(45,41,38,0.10)" stroke-width="2" stroke-dasharray="10 10" />
      <line x1="126" y1="210" x2="454" y2="210" stroke="rgba(45,41,38,0.10)" stroke-width="2" stroke-dasharray="10 10" />
      {base_guides}
      {ov}
    </svg>"""
    vocab_svg = """
    <svg viewBox="0 0 500 290" width="540" height="314">
      <rect x="14" y="14" width="472" height="262" rx="38" fill="#F6F1E5" stroke="#2D2926" stroke-width="6" />
      <circle cx="250" cy="145" r="88" fill="#E9E0CB" opacity="0.72" />
      <circle cx="250" cy="145" r="64" fill="#FFF9EF" stroke="#2D2926" stroke-width="5" />
      <path d="M222 150 L244 172 L284 126" fill="none" stroke="#3F6A65" stroke-width="11" stroke-linecap="round" stroke-linejoin="round" />
    </svg>"""
    return story_svg, vocab_svg


def render_character_composition_v2(spec: dict[str, Any], audio_mf: dict[str, Any]) -> str:
    """Compose an upgraded v2 1080×1920 HyperFrames/GSAP Character Reel."""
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
    theme = _theme_v2(spec["scene_kind"])
    story_svg, vocab_svg = _build_story_and_vocab_svgs_v2(spec["scene_kind"], stroke_data, theme["accent"])

    # Larger authentic KanjiVG stroke card (520×520)
    guides = []
    actives = []
    nums = []
    for i, p in enumerate(stroke_data["paths"], start=1):
        d = html.escape(p["d"])
        guides.append(f'<path d="{d}" fill="none" stroke="rgba(45,41,38,0.13)" stroke-width="6.8" stroke-linecap="round" stroke-linejoin="round" />')
        actives.append(
            f'<path id="kvg-s{i}" class="kvg-active" d="{d}" fill="none" stroke="{theme["accent"]}" '
            f'stroke-width="7.8" stroke-linecap="round" stroke-linejoin="round" />'
        )
    for n in stroke_data.get("numbers", []):
        idx, x, y = n["num"], n["x"], n["y"]
        nums.append(
            f'<g id="kvg-n{idx}" class="kvg-num" opacity="0">'
            f'<circle cx="{x + 2:.1f}" cy="{y - 2.6:.1f}" r="5.6" fill="#25374A" />'
            f'<text x="{x + 2:.1f}" y="{y + 0.2:.1f}" text-anchor="middle" fill="#FFF9EF" font-family="Fredoka,sans-serif" font-size="6.8" font-weight="700">{html.escape(idx)}</text>'
            f'</g>'
        )
    stroke_svg = (
        f'<svg id="kvg-svg" viewBox="0 0 109 109" width="520" height="520" aria-label="Stroke order animation">'
        f'<line x1="54.5" y1="6" x2="54.5" y2="103" stroke="rgba(45,41,38,0.10)" stroke-width="1" stroke-dasharray="3,4" />'
        f'<line x1="6" y1="54.5" x2="103" y2="54.5" stroke="rgba(45,41,38,0.10)" stroke-width="1" stroke-dasharray="3,4" />'
        f'<rect x="6" y="6" width="97" height="97" rx="14" fill="none" stroke="rgba(45,41,38,0.12)" stroke-width="1.2" />'
        f'{"".join(guides)}{"".join(actives)}{"".join(nums)}'
        f'<circle id="kvg-pen" cx="0" cy="0" r="4.2" fill="#FFE17D" stroke="#2D2926" stroke-width="1.6" opacity="0" />'
        f'</svg>'
    )

    ch = html.escape(spec["character"])
    badge_text = html.escape(spec["origin_badge"])
    header_pill = html.escape(spec["header_pill"])
    quiz_opts = spec["quiz_options"]
    ans_lbl = spec["answer_label"].lower()
    dim_cards = [f"#quiz-card-{o['label'].lower()}" for o in quiz_opts if o["label"].lower() != ans_lbl]

    cross_html = ""
    if spec.get("compare_pair"):
        pl, pr = spec["compare_pair"]
        cross_html = (
            f'<div class="compare-pill">'
            f'<span class="jp" style="color:#C23B2B;font-size:58px;">{html.escape(pl["char"])}</span>'
            f'<span class="cmp-sub">{html.escape(pl["label"])}</span>'
            f'<span style="color:#6E7D8C;font-size:34px;font-weight:800;">=</span>'
            f'<span class="jp" style="color:#25374A;font-size:58px;">{html.escape(pr["char"])}</span>'
            f'<span class="cmp-sub">{html.escape(pr["label"])}</span>'
            f'</div>'
        )

    reading_note_html = ""
    if spec.get("compound_note"):
        reading_note_html = f'<div class="compound-note">{html.escape(spec["compound_note"])}</div>'

    opt_cards_html = "".join(
        f'<div id="quiz-card-{o["label"].lower()}" class="quiz-card">'
        f'<span class="q-letter">{html.escape(o["label"])}</span>'
        f'<div class="q-text {"jp" if any(ord(c) > 127 for c in o["text"]) else ""}" '
        f'style="font-size:{100 if len(o["text"])==1 else 44}px;">{html.escape(o["text"])}</div>'
        f'</div>'
        for o in quiz_opts
    )

    # Stroke tracing timings distributed smoothly across s4 -> s4_ja
    t_stroke_start = max(s4["start"] + 0.10, s3_ja["end"] + 0.14)
    t_stroke_end = max(t_stroke_start + 1.6, s4_ja["end"] - 0.10)
    per_stroke = (t_stroke_end - t_stroke_start) / max(1, n_strokes)
    stroke_js_lines = []
    for i in range(1, n_strokes + 1):
        t0 = t_stroke_start + (i - 1) * per_stroke
        draw_d = max(0.45, per_stroke * 0.80)
        stroke_js_lines.append(f'traceStroke("#kvg-s{i}", "#kvg-n{i}", {t0:.2f}, {draw_d:.2f});')
    stroke_js = "\n      ".join(stroke_js_lines)

    # Morph overlay animation inside Scene 2 (object -> exact KanjiVG strokes!)
    t_ov = s2["start"] + max(0.85, (s2["end"] - s2["start"]) * 0.35)
    ov_dur = max(0.9, min(1.8, (s3["start"] - t_ov) * 0.72))
    ov_lines = [
        f'tl.fromTo("#ov-s{i}", {{ strokeDashoffset: parseFloat(document.getElementById("ov-s{i}").dataset.len) }}, '
        f'{{ strokeDashoffset: 0, duration: {ov_dur/n_strokes:.2f}, ease: "power1.inOut", immediateRender: false }}, '
        f'{t_ov + (i - 1) * (ov_dur / n_strokes):.2f});'
        for i in range(1, n_strokes + 1)
    ]
    if spec["scene_kind"] == "hiragana_a_apple":
        # Animate ant actually crawling along stroke 3 of あ!
        ov_lines.append(
            f'animateAntAlongStroke("#ov-s3", "#story-ant", {s2["start"] + 0.35:.2f}, {max(1.8, s3["start"] - s2["start"] - 0.65):.2f});'
        )
    ov_js = "\n      ".join(ov_lines)

    next_ch = html.escape(spec["next_lesson_char"])
    next_lbl = html.escape(spec["next_lesson_label"])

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

      /* Thin subtle progress bar inside top safe edge */
      #reel-progress-track {{ position:absolute; top:208px; left:86px; right:166px; height:8px; border-radius:999px; background:rgba(45,41,38,0.12); overflow:hidden; z-index:50; }}
      #reel-progress-fill {{ width:100%; height:100%; transform-origin:left center; background:{theme['accent']}; border-radius:999px; }}

      #brand-pill {{ position:absolute; top:226px; left:86px; z-index:48; display:inline-flex; align-items:center; gap:10px; padding:8px 20px; border-radius:999px; background:rgba(255,249,239,0.96); border:3px solid rgba(45,41,38,0.22); font-family:"Fredoka",sans-serif; font-size:24px; font-weight:700; color:var(--navy); }}
      #brand-dot {{ width:13px; height:13px; border-radius:50%; background:var(--orange); border:2.5px solid var(--ink); }}
      #ep-pill {{ position:absolute; top:226px; right:166px; z-index:48; padding:8px 20px; border-radius:999px; background:{theme['badge_bg']}; border:3px solid var(--ink); font-family:"Fredoka",sans-serif; font-size:23px; font-weight:700; color:{theme['badge_txt']}; }}

      #caption-zone {{ position:absolute; top:290px; left:78px; right:152px; height:172px; display:flex; align-items:center; justify-content:center; z-index:46; overflow:hidden; }}
      .cap {{ position:absolute; width:100%; max-height:172px; padding:6px 4px; text-align:center; font-family:"Nunito",sans-serif; font-size:43px; line-height:1.22; font-weight:800; color:var(--ink); text-shadow:-4px -4px 0 #fff9ef,4px -4px 0 #fff9ef,-4px 4px 0 #fff9ef,4px 4px 0 #fff9ef,0 5px 12px rgba(45,41,38,0.12); opacity:0; }}
      .cap strong {{ font-family:"Fredoka",sans-serif; color:var(--accent); }}

      /* Larger central educational stage (+30% scale vs v1!) */
      #stage {{ position:absolute; left:68px; right:142px; top:468px; height:736px; display:flex; flex-direction:column; align-items:center; justify-content:center; z-index:36; }}
      .scene {{ position:absolute; width:100%; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:20px; opacity:0; }}
      #sc-hook {{ opacity: 1; }} /* Frame 0 ALREADY rich & readable! */

      .badge-chip {{ padding:10px 28px; border-radius:999px; font-family:"Fredoka",sans-serif; font-size:25px; font-weight:700; color:#fff9ef; background:{theme['badge_bg']}; border:3.5px solid var(--ink); letter-spacing:0.015em; }}
      .badge-chip.soft {{ background:#fff9ef; color:var(--navy); }}
      .hero-card {{ background:rgba(255,249,239,0.98); border:7px solid var(--ink); border-radius:48px; padding:26px 68px; box-shadow:0 18px 34px rgba(45,41,38,0.16); display:flex; flex-direction:column; align-items:center; gap:10px; }}
      .hero-glyph {{ font-family:"Klee One", serif; font-size:292px; font-weight:600; line-height:1.02; color:var(--accent); }}
      .pill-read {{ padding:11px 34px; border-radius:999px; background:#fff9ef; border:4px solid var(--ink); font-size:38px; font-weight:800; color:var(--navy); }}
      .compare-pill {{ display:inline-flex; align-items:center; gap:18px; padding:10px 30px; border-radius:999px; background:rgba(255,249,239,0.98); border:4.5px solid var(--ink); font-family:"Fredoka",sans-serif; font-size:44px; box-shadow:0 10px 20px rgba(45,41,38,0.10); }}
      .cmp-sub {{ font-size:22px; font-family:"Nunito",sans-serif; font-weight:800; color:#4C5C6C; }}
      .vocab-word {{ font-family:"Klee One", serif; font-size:104px; font-weight:600; color:var(--accent); line-height:1.04; }}
      .vocab-mean {{ font-size:38px; font-weight:800; color:var(--navy); text-align:center; }}
      .compound-note {{ padding:6px 22px; border-radius:999px; background:rgba(255,249,239,0.92); border:3px solid rgba(45,41,38,0.22); font-size:24px; font-weight:800; color:#3F5266; }}
      .stroke-card {{ background:#fff9ef; border:7px solid var(--ink); border-radius:46px; padding:22px; box-shadow:0 18px 34px rgba(45,41,38,0.15); display:flex; flex-direction:column; align-items:center; }}

      /* Quiz cards (+20% bigger & cleaner) */
      #quiz-wrap {{ position:absolute; left:68px; right:142px; top:556px; z-index:42; display:flex; flex-direction:column; align-items:center; gap:28px; opacity:0; }}
      #quiz-row {{ display:flex; gap:20px; justify-content:center; width:100%; }}
      .quiz-card {{ position:relative; width:268px; height:258px; border-radius:34px; background:rgba(255,249,239,0.98); border:7px solid var(--ink); box-shadow:0 14px 26px rgba(45,41,38,0.15); display:flex; flex-direction:column; align-items:center; justify-content:center; }}
      .quiz-card .q-letter {{ position:absolute; top:12px; left:18px; font-family:"Fredoka",sans-serif; font-size:32px; font-weight:700; color:var(--accent2); }}
      .quiz-card .q-text {{ font-family:"Fredoka",sans-serif; font-weight:700; color:var(--ink); margin-top:14px; text-align:center; }}
      #timer-track {{ width:640px; height:22px; border-radius:999px; background:rgba(45,41,38,0.14); border:4px solid var(--ink); overflow:hidden; }}
      #timer-fill {{ width:100%; height:100%; transform-origin:left center; transform:scaleX(1); background:linear-gradient(90deg,#e9b949,{theme['accent']},{theme['accent2']}); }}

      #next-pill {{ display:inline-flex; align-items:center; gap:14px; padding:12px 32px; border-radius:999px; background:{theme['badge_bg']}; border:4px solid var(--ink); color:#fff9ef; font-family:"Fredoka",sans-serif; font-size:29px; font-weight:700; box-shadow:0 10px 22px rgba(45,41,38,0.16); }}
        #mochi-wrap {{ position:absolute; left:72px; top:1192px; width:348px; height:400px; z-index:38; transform-origin:50% 92%; }}
      #hook-bubble {{ position:absolute; left:412px; top:1296px; max-width:460px; padding:16px 26px; border-radius:26px; background:#FFF9EF; border:4.5px solid var(--ink); font-family:"Fredoka",sans-serif; font-size:28px; color:var(--navy); box-shadow:0 10px 20px rgba(45,41,38,0.12); z-index:39; opacity:0; }}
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
        <circle cx="500" cy="830" r="410" fill="{theme['orb']}" opacity="0.68" />
        <path d="M-40 1358 Q240 1230 540 1320 Q820 1218 1120 1328 L1120 1580 L-40 1580 Z" fill="{theme['hill_far']}" opacity="0.78" />
        <path d="M-40 1420 Q260 1344 560 1412 Q860 1354 1120 1418 L1120 1580 L-40 1580 Z" fill="{theme['hill_near']}" opacity="0.62" />
        <rect x="0" y="1516" width="1080" height="404" fill="{theme['floor']}" />
        <rect x="0" y="1510" width="1080" height="14" fill="#8e5e3e" stroke="#2d2926" stroke-width="3.5" />
      </svg>

      <div id="reel-progress-track"><div id="reel-progress-fill"></div></div>
      <div id="mochi-wrap"></div>
      <div id="hook-bubble">{html.escape(spec['speech_callout'])}</div>

      <div id="stage">
        <div id="sc-hook" class="scene">
          <div class="hero-card">
            <div class="hero-glyph" style="font-size:276px;">{ch}</div>
            <div class="pill-read">{html.escape(spec['hook_badge'])}</div>
          </div>
          {cross_html if spec.get("compare_pair") else ""}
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
          {cross_html if spec.get("compare_pair") else reading_note_html}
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
          {reading_note_html}
        </div>

        <div id="sc-cta" class="scene">
          <div class="hero-card" style="padding:24px 60px;">
            <div class="hero-glyph" style="font-size:210px;">{ch}</div>
            <div class="pill-read">{html.escape(spec['reading_display'])}</div>
          </div>
          <div id="next-pill">Next lesson: <span class="jp" style="font-size:36px;">{next_ch}</span> · {next_lbl}</div>
        </div>
      </div>

      <div id="quiz-wrap">
        <div class="badge-chip soft" style="font-size:28px;">{html.escape(spec['quiz_question'])}</div>
        <div id="quiz-row">{opt_cards_html}</div>
        <div id="timer-track"><div id="timer-fill"></div></div>
      </div>

      <div id="brand-pill"><span id="brand-dot"></span>@mochiteaches</div>
      <div id="ep-pill">{header_pill}</div>

      <div id="caption-zone">
        <div id="cap-s1" class="cap" style="opacity:1;">{html.escape(spec['cap_hook'])}</div>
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

      // Attach cute wooden calligraphy teacher pointer wand onto Mochi's right hand (isolated v2 upgrade!)
      // Anchored securely at Mochi's shoulder (248, 274) using explicit GSAP svgOrigin so the arm never detaches!
      const armR = document.getElementById("mochi-arm-r");
      if (armR) {{
        armR.style.transformOrigin = "";
        const ns = "http://www.w3.org/2000/svg";
        const wand = document.createElementNS(ns, "g");
        wand.setAttribute("id", "mochi-pointer");
        wand.setAttribute("transform", "translate(278,314) rotate(-52)");
        wand.innerHTML =
          '<line x1="0" y1="0" x2="108" y2="0" stroke="#7A4F2B" stroke-width="10" stroke-linecap="round"/>' +
          '<line x1="0" y1="0" x2="108" y2="0" stroke="#2D2926" stroke-width="2" stroke-linecap="round" opacity="0.22"/>' +
          '<circle cx="110" cy="0" r="11" fill="{theme["accent"]}" stroke="#2D2926" stroke-width="4"/>' +
          '<rect x="74" y="-7" width="8" height="14" rx="2" fill="#E9B949" stroke="#2D2926" stroke-width="2.5"/>';
        armR.appendChild(wand);
      }}
      gsap.set("#mochi-arm-r", {{ svgOrigin: "248 274", rotation: 0 }});

      gsap.set(["#sc-story","#sc-morph","#sc-stroke","#sc-vocab","#sc-cta","#quiz-wrap"], {{ opacity: 0 }});
      gsap.set(["#cap-s2","#cap-s3","#cap-s4","#cap-s5","#cap-s6","#cap-s7","#cap-cta"], {{ opacity: 0 }});

      // Prepare KanjiVG stroke lengths (both main calligraphy card and morph overlay)
      document.querySelectorAll(".kvg-active, .morph-stroke").forEach((p) => {{
        const len = p.getTotalLength();
        p.style.strokeDasharray = String(len);
        p.style.strokeDashoffset = String(len);
        p.dataset.len = String(len);
      }});

      const tl = gsap.timeline({{ paused: true }});
      const TOTAL = {total:.2f};
      MochiRig.applyIdleAnimations(tl, "mochi", TOTAL);
      tl.fromTo("#reel-progress-fill", {{ scaleX: 0 }}, {{ scaleX: 1, duration: TOTAL, ease: "none" }}, 0);

      function lookAt(x, y, t, dur = 0.25) {{
        tl.to(["#mochi-eye-l", "#mochi-eye-r"], {{ x, y, duration: dur, ease: "sine.inOut" }}, t);
      }}
      function pointArm(rotDeg, t, dur = 0.28) {{
        tl.to("#mochi-arm-r", {{ rotation: rotDeg, svgOrigin: "248 274", duration: dur, ease: "power2.out" }}, t);
      }}
      function showCap(id, s, e) {{
        const el = document.getElementById(id);
        if (s > 0.05) {{
          tl.fromTo(el, {{ opacity:0, y:10, scale:0.97 }}, {{ opacity:1, y:0, scale:1, duration:0.18, ease:"power3.out" }}, s);
        }}
        tl.to(el, {{ opacity:0, y:-10, duration:0.14, ease:"power2.in" }}, Math.max(s+0.25, e-0.16));
        tl.set(el, {{ opacity:0, visibility:"hidden" }}, e);
      }}
      function showScene(id, s, e) {{
        if (s > 0.05) {{
          tl.fromTo(id, {{ opacity:0, scale:0.90, y:16 }}, {{ opacity:1, scale:1, y:0, duration:0.30, ease:"back.out(1.4)", immediateRender:false }}, s);
        }}
        tl.to(id, {{ opacity:0, y:-14, duration:0.20, ease:"power2.in" }}, Math.max(s+0.4, e-0.22));
        tl.set(id, {{ opacity:0, visibility:"hidden" }}, e);
      }}
      function traceStroke(pathSel, numSel, tStart, dur) {{
        const p = document.querySelector(pathSel);
        if (!p) return;
        const len = parseFloat(p.dataset.len || "100");
        const pen = document.getElementById("kvg-pen");
        tl.fromTo(numSel, {{ opacity:0, scale:0.5 }}, {{ opacity:1, scale:1, duration:0.16, ease:"back.out(2)", immediateRender:false }}, tStart);
        tl.fromTo(pathSel, {{ strokeDashoffset: len }}, {{ strokeDashoffset: 0, duration: dur, ease:"power1.inOut", immediateRender:false }}, tStart);
        if (pen) {{
          const proxy = {{ f: 0 }};
          const p0 = p.getPointAtLength(0);
          tl.set(pen, {{ attr: {{ cx: p0.x.toFixed(1), cy: p0.y.toFixed(1) }}, opacity: 1 }}, tStart);
          tl.to(proxy, {{
            f: 1, duration: dur, ease: "power1.inOut",
            onUpdate: () => {{
              const pt = p.getPointAtLength(proxy.f * len);
              pen.setAttribute("cx", pt.x.toFixed(1));
              pen.setAttribute("cy", pt.y.toFixed(1));
            }},
          }}, tStart);
          tl.set(pen, {{ opacity: 0 }}, tStart + dur + 0.04);
        }}
      }}
      function animateAntAlongStroke(pathSel, antSel, tStart, dur) {{
        const p = document.querySelector(pathSel);
        const ant = document.querySelector(antSel);
        if (!p || !ant) return;
        const len = p.getTotalLength();
        const proxy = {{ f: 0 }};
        tl.to(proxy, {{
          f: 1, duration: dur, ease: "power1.inOut",
          onUpdate: () => {{
            const pt = p.getPointAtLength(proxy.f * len);
            const x = 118 + pt.x * 3.15;
            const y = 26 + pt.y * 3.15;
            ant.setAttribute("transform", `translate(${{x.toFixed(1)}},${{y.toFixed(1)}})`);
          }},
        }}, tStart);
      }}

      // Captions
      showCap("cap-s1", 0.0, {s2['start'] - 0.04:.2f});
      showCap("cap-s2", {s2['start']:.2f}, {s3['start'] - 0.04:.2f});
      showCap("cap-s3", {s3['start']:.2f}, {s4['start'] - 0.04:.2f});
      showCap("cap-s4", {s4['start']:.2f}, {s5['start'] - 0.04:.2f});
      showCap("cap-s5", {s5['start']:.2f}, {s6_q['start'] - 0.04:.2f});
      showCap("cap-s6", {s6_q['start']:.2f}, {s7_a['start'] - 0.04:.2f});
      showCap("cap-s7", {s7_a['start']:.2f}, {s7_cta['start'] - 0.04:.2f});
      showCap("cap-cta", {s7_cta['start']:.2f}, {total - 0.08:.2f});

      // Scene 1: Immediate frame-0 hook + Mochi points up at character!
      MochiRig.setExpression(tl, "mochi", "amazed", 0.02);
      pointArm(-34, 0.08, 0.3);
      lookAt(4, -5, 0.08);
      tl.fromTo("#hook-bubble", {{ opacity:0, scale:0.85, x:-12 }}, {{ opacity:1, scale:1, x:0, duration:0.26, ease:"back.out(1.6)" }}, 0.16);
      tl.to("#hook-bubble", {{ opacity:0, y:-10, duration:0.18 }}, {s2['start'] - 0.24:.2f});
      showScene("#sc-hook", 0.0, {s2['start'] - 0.02:.2f});

      // Scene 2: Bespoke object -> exact KanjiVG morph overlay!
      MochiRig.setExpression(tl, "mochi", "curious", {s2['start']:.2f});
      pointArm(-42, {s2['start'] + 0.1:.2f}, 0.3);
      lookAt(6, -6, {s2['start'] + 0.1:.2f});
      showScene("#sc-story", {s2['start']:.2f}, {s3['start'] - 0.02:.2f});
      {ov_js}

      // Scene 3: Character reveal + pronunciation
      MochiRig.setExpression(tl, "mochi", "happy", {s3['start']:.2f});
      pointArm(-22, {s3['start']:.2f});
      tl.to("#mochi-wrap", {{ y:-20, duration:0.20, ease:"power2.out" }}, {s3['start'] + 0.1:.2f});
      tl.to("#mochi-wrap", {{ y:0, duration:0.24, ease:"bounce.out" }}, {s3['start'] + 0.30:.2f});
      showScene("#sc-morph", {s3['start']:.2f}, {s4['start'] - 0.02:.2f});

      // Scene 4: Authentic stroke order tracing with moving pen dot + Mochi tracking gaze!
      MochiRig.setExpression(tl, "mochi", "thinking", {s4['start']:.2f});
      pointArm(-48, {s4['start'] + 0.1:.2f}, 0.32);
      lookAt(-2, -7, {s4['start'] + 0.1:.2f});
      lookAt(6, -6, {s4['start'] + 1.1:.2f}, 0.9);
      showScene("#sc-stroke", {s4['start']:.2f}, {s5['start'] - 0.02:.2f});
      {stroke_js}

      // Scene 5: Illustrated vocabulary example
      MochiRig.setExpression(tl, "mochi", "happy", {s5['start']:.2f});
      pointArm(-26, {s5['start'] + 0.1:.2f});
      lookAt(4, -5, {s5['start'] + 0.1:.2f});
      showScene("#sc-vocab", {s5['start']:.2f}, {s6_q['start'] - 0.02:.2f});

      // Scene 6: Interactive quiz with countdown
      MochiRig.setExpression(tl, "mochi", "thinking", {s6_q['start']:.2f});
      pointArm(-8, {s6_q['start']:.2f});
      lookAt(0, -6, {s6_q['start']:.2f});
      tl.fromTo("#quiz-wrap", {{ opacity:0, y:22 }}, {{ opacity:1, y:0, duration:0.30, ease:"back.out(1.4)", immediateRender:false }}, {s6_q['start']:.2f});
      tl.fromTo("#timer-fill", {{ scaleX:1 }}, {{ scaleX:0, duration:2.20, ease:"none", immediateRender:false }}, {s6_q['end']:.2f});

      // Scene 7: Answer reveal & celebration!
      MochiRig.setExpression(tl, "mochi", "celebrate", {s7_a['start']:.2f});
      pointArm(-52, {s7_a['start']:.2f}, 0.25);
      tl.to("#mochi-wrap", {{ y:-48, duration:0.24, ease:"power2.out" }}, {s7_a['start']:.2f});
      tl.to("#mochi-wrap", {{ y:0, duration:0.28, ease:"bounce.out" }}, {s7_a['start'] + 0.24:.2f});
      tl.to({json.dumps(dim_cards)}, {{ opacity:0.26, scale:0.92, duration:0.24, ease:"power2.out" }}, {s7_a['start']:.2f});
      tl.to("#quiz-card-{ans_lbl}", {{ scale:1.12, y:-14, borderColor:"#e9b949", backgroundColor:"#fff4d6", duration:0.32, ease:"back.out(1.7)" }}, {s7_a['start']:.2f});
      tl.to("#timer-track", {{ opacity:0.16, duration:0.2 }}, {s7_a['start']:.2f});
      tl.to("#quiz-wrap", {{ opacity:0, y:-18, duration:0.22, ease:"power2.in" }}, {s7_cta['start'] - 0.24:.2f});
      tl.set("#quiz-wrap", {{ opacity:0, visibility:"hidden" }}, {s7_cta['start']:.2f});

      // CTA with dynamic next lesson preview
      tl.fromTo("#sc-cta", {{ opacity:0, scale:0.90, y:18 }}, {{ opacity:1, scale:1, y:0, duration:0.30, ease:"back.out(1.4)", immediateRender:false }}, {s7_cta['start']:.2f});
      MochiRig.setExpression(tl, "mochi", "happy", {s7_cta['start'] + 0.08:.2f});
      pointArm(-28, {s7_cta['start']:.2f});

      window.__timelines = window.__timelines || {{}};
      window.__timelines["main"] = tl;
      tl.seek(0);
    </script>
  </body>
</html>
"""


def render_cover_png_chrome(spec: dict[str, Any], out_png: Path, comp_dir: Path) -> None:
    """Render a crisp 1080×1920 cover PNG via headless Chrome using bundled offline
    Fredoka, Nunito, and Klee One fonts (zero missing-glyph tofu boxes!)."""
    chrome = _find_chrome()
    theme = _theme_v2(spec["scene_kind"])
    ch = html.escape(spec["character"])
    headline = html.escape(spec["cover_headline"])
    sub = html.escape(spec["reading_display"])
    tag = html.escape(spec["header_pill"])
    story_svg, _ = _build_story_and_vocab_svgs_v2(
        spec["scene_kind"], parse_kanjivg_strokes(spec["kanjivg_code"], allow_fetch=False), theme["accent"]
    )
    # Strip yellow overlay strokes from cover preview illustration for clean crisp look
    fonts_url = (comp_dir / "fonts").as_uri()
    mochi_url = (comp_dir / "mochi.js").as_uri()
    cover_html = f"""<!doctype html>
<html>
<head>
<meta charset="UTF-8" />
<style>
  @font-face {{ font-family: "Fredoka"; src: url("{fonts_url}/fredoka-latin-700-normal.woff2") format("woff2"); font-weight: 700; font-display: block; }}
  @font-face {{ font-family: "Nunito"; src: url("{fonts_url}/nunito-latin-800-normal.woff2") format("woff2"); font-weight: 800; font-display: block; }}
  @font-face {{ font-family: "Klee One"; src: url("{fonts_url}/klee-one-japanese-600-normal.woff2") format("woff2"); font-weight: 600; font-display: block; unicode-range: U+3000-9FFF, U+FF00-FFEF; }}
  @font-face {{ font-family: "Klee One"; src: url("{fonts_url}/klee-one-latin-600-normal.woff2") format("woff2"); font-weight: 600; font-display: block; unicode-range: U+0000-00FF, U+2000-206F; }}
  * {{ box-sizing:border-box; margin:0; padding:0; }}
  body {{ width:1080px; height:1920px; overflow:hidden; background:linear-gradient(180deg,{theme['sky_top']},{theme['sky_bot']}); font-family:"Nunito",sans-serif; color:#2d2926; position:relative; }}
  .jp {{ font-family:"Klee One", serif; font-weight:600; }}
  .morph-stroke {{ opacity:0; }}
  #tag {{ position:absolute; top:226px; left:50%; transform:translateX(-50%); padding:12px 34px; border-radius:999px; background:{theme['badge_bg']}; color:#fff9ef; border:4px solid #2d2926; font-family:"Fredoka",sans-serif; font-size:32px; white-space:nowrap; }}
  #headline {{ position:absolute; top:312px; left:72px; right:72px; text-align:center; font-family:"Fredoka",sans-serif; font-size:66px; line-height:1.1; color:{theme['accent']}; text-shadow:-5px -5px 0 #fff9ef,5px -5px 0 #fff9ef,-5px 5px 0 #fff9ef,5px 5px 0 #fff9ef; }}
  #hero {{ position:absolute; top:458px; left:50%; transform:translateX(-50%); width:790px; padding:26px 42px 30px; background:rgba(255,249,239,0.98); border:8px solid #2d2926; border-radius:52px; box-shadow:0 22px 44px rgba(45,41,38,0.18); display:flex; flex-direction:column; align-items:center; gap:14px; }}
  #glyph {{ font-size:292px; line-height:1.0; color:{theme['accent']}; }}
  #sub {{ padding:11px 36px; border-radius:999px; border:4.5px solid #2d2926; background:#fff; font-size:40px; font-weight:800; color:#25374a; z-index:2; }}
  #mini-art {{ transform:scale(0.49); transform-origin:center; height:256px; display:flex; align-items:center; justify-content:center; margin-top:4px; margin-bottom:-24px; }}
  #mochi {{ position:absolute; left:92px; top:1286px; width:330px; height:380px; }}
  #brand {{ position:absolute; right:100px; top:1460px; padding:16px 34px; border-radius:999px; background:#fff9ef; border:5px solid #2d2926; font-family:"Fredoka",sans-serif; font-size:34px; color:#25374a; }}
  #floor {{ position:absolute; left:0; right:0; top:1580px; bottom:0; background:{theme['floor']}; border-top:12px solid #8e5e3e; }}
  #cv-hand-seed {{ opacity:0 !important; }}
</style>
<script src="{mochi_url}"></script>
</head>
<body>
  <div id="floor"></div>
  <div id="tag">{tag}</div>
  <div id="headline">{headline}</div>
  <div id="hero">
    <div id="glyph" class="jp">{ch}</div>
    <div id="sub">{sub}</div>
    <div id="mini-art">{story_svg}</div>
  </div>
  <div id="mochi"></div>
  <div id="brand">@mochiteaches</div>
  <script>document.getElementById("mochi").innerHTML = MochiRig.createMochiSVG("cv");</script>
</body>
</html>"""
    with tempfile.TemporaryDirectory(prefix="mochi_cover_") as td:
        hp = Path(td) / "cover.html"
        hp.write_text(cover_html, encoding="utf-8")
        out_png.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                "--window-size=1080,1920", f"--screenshot={out_png}",
                "--virtual-time-budget=2500", hp.as_uri(),
            ],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=45, check=True,
        )
