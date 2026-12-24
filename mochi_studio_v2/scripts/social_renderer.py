#!/usr/bin/env python3
"""Offline HTML/CSS/SVG -> PNG renderer for MochiTeaches carousels (1080x1350),
Instagram Stories (1080x1920), and weekly revision quizzes using local Chrome
and offline Fredoka / Nunito / Klee One .woff2 fonts + Mochi pose PNGs."""

from __future__ import annotations

import html
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image

STUDIO_ROOT = Path(__file__).resolve().parent.parent
FONTS_DIR = STUDIO_ROOT / "assets" / "fonts"
POSES_DIR = STUDIO_ROOT / "assets" / "characters" / "mochi" / "poses"
CHROME_CANDIDATES = [
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
]

# Human-readable labels for raw register/category tokens emitted by AI or curriculum data
REGISTER_LABELS: dict[str, str] = {
    "polite_humble": "Polite & humble",
    "humble_polite": "Humble & polite",
    "polite_neutral": "Polite",
    "standard_polite": "Standard polite",
    "casual_polite": "Casual & polite",
    "polite_casual": "Polite & casual",
    "casual": "Casual",
    "polite": "Polite",
    "humble": "Humble",
    "honorific": "Honorific",
    "formal": "Formal",
    "slang_casual": "Casual slang",
    "spoken_casual": "Spoken casual",
    "everyday_polite": "Everyday polite",
    "everyday_casual": "Everyday casual",
    "literary": "Literary",
    "neutral": "Neutral",
}

_SNAKE_TOKEN_RE = re.compile(r"^[a-z0-9]+(?:_[a-z0-9]+)+$")


def format_register_label(raw: str | None) -> str:
    """Convert raw snake_case register labels (e.g. 'polite_humble') into readable copy."""
    text = str(raw or "").strip()
    if not text:
        return ""
    low = text.lower()
    if low in REGISTER_LABELS:
        return REGISTER_LABELS[low]
    if _SNAKE_TOKEN_RE.match(low):
        parts = [p for p in low.split("_") if p]
        if len(parts) == 2 and all(len(p) <= 10 for p in parts):
            return f"{parts[0].capitalize()} & {parts[1]}"
        return " ".join(parts).capitalize()
    # Replace any embedded raw snake_case register tokens inside free text
    def _repl(m: re.Match[str]) -> str:
        tok = m.group(0).lower()
        if tok in REGISTER_LABELS:
            return REGISTER_LABELS[tok]
        return tok.replace("_", " ").capitalize()

    return re.sub(r"\b(?:polite|humble|casual|formal|honorific|standard|everyday|spoken|slang|neutral)(?:_[a-z]+)+\b", _repl, text, flags=re.IGNORECASE)


def is_cjk_char(ch: str) -> bool:
    code = ord(ch)
    return (
        0x3000 <= code <= 0x303F  # CJK punctuation
        or 0x3040 <= code <= 0x309F  # Hiragana
        or 0x30A0 <= code <= 0x30FF  # Katakana
        or 0x4E00 <= code <= 0x9FFF  # Kanji
        or 0xFF00 <= code <= 0xFFEF  # Fullwidth
    )


def jp_visual_units(text: str) -> float:
    """Estimate full-width visual character units for Japanese / mixed strings."""
    total = 0.0
    for ch in str(text or ""):
        if is_cjk_char(ch):
            total += 1.0
        elif ch.isspace():
            total += 0.30
        else:
            total += 0.56
    return total


def fit_jp_font_size(
    text: str,
    base_px: int,
    max_width_px: int,
    min_px: int = 38,
    char_width_ratio: float = 1.04,
) -> int:
    """Adaptively shrink Japanese display font size so words stay cleanly on one line."""
    units = max(jp_visual_units(text), 1.0)
    est_width = units * base_px * char_width_ratio
    if est_width <= max_width_px:
        return int(base_px)
    scaled = int(max_width_px / (units * char_width_ratio))
    return max(int(min_px), min(int(base_px), scaled))


def fit_latin_font_size(
    text: str,
    base_px: int,
    max_width_px: int,
    max_lines: int = 2,
    min_px: int = 24,
    char_width_ratio: float = 0.56,
) -> int:
    """Adaptively scale Latin/mixed caption font size to fit within max_lines x max_width_px."""
    s = str(text or "").strip()
    if not s:
        return int(base_px)
    # Count Japanese chars wider than Latin chars
    eff_chars = sum(1.75 if is_cjk_char(ch) else (0.35 if ch.isspace() else 1.0) for ch in s)
    eff_chars = max(eff_chars, 1.0)
    # Reserve ~12% slack for word-wrap ragging across multiple lines
    capacity_units = max_lines * max_width_px * (0.88 if max_lines > 1 else 0.96)
    est_units = eff_chars * base_px * char_width_ratio
    if est_units <= capacity_units:
        return int(base_px)
    scaled = int(capacity_units / (eff_chars * char_width_ratio))
    return max(int(min_px), min(int(base_px), scaled))


def jp_wrap_style(text: str, short_threshold: float = 8.0) -> str:
    """Return CSS preventing awkward mid-word line breaks in Japanese text."""
    units = jp_visual_units(text)
    if units <= short_threshold:
        return "white-space: nowrap; word-break: keep-all;"
    return "word-break: keep-all; overflow-wrap: break-word; line-break: strict;"


def shorten_text(text: str, max_chars: int = 48) -> str:
    """Trim overly long prose cleanly at a clause or word boundary."""
    s = re.sub(r"\s+", " ", str(text or "").strip())
    if len(s) <= max_chars:
        return s
    # Prefer the first concise clause if split by ';' or '—'
    for sep in (";", " — ", "—", ". "):
        if sep in s:
            head = s.split(sep, 1)[0].strip()
            if 6 <= len(head) <= max_chars:
                return head
    cut = s[: max_chars - 1].rsplit(" ", 1)[0].rstrip(" ,;:-—")
    return (cut or s[: max_chars - 1]) + "…"


def shorten_quiz_answer_caption(
    answer_label: str,
    answer_text: str,
    quiz_options: list[dict[str, Any]] | None = None,
    max_chars: int = 42,
) -> str:
    """Keep on-screen quiz answer callouts punchy so they never overflow caption boxes."""
    lbl = str(answer_label or "").strip().upper()
    raw = re.sub(r"\s+", " ", str(answer_text or "").strip())
    if raw and len(raw) <= max_chars:
        return raw
    if quiz_options and lbl:
        for opt in quiz_options:
            if str(opt.get("label", "")).strip().upper() == lbl:
                opt_txt = str(opt.get("text") or opt.get("kanji") or "").strip()
                if opt_txt:
                    candidate = f"{lbl}! {opt_txt}"
                    return shorten_text(candidate, max_chars=max_chars)
    return shorten_text(raw, max_chars=max_chars)


def _format_display_note(text: str | None) -> str:
    """Sanitize display notes against raw snake_case register labels."""
    return format_register_label(text)


def _find_chrome() -> Path:
    for cand in CHROME_CANDIDATES:
        if cand.exists():
            return cand
    raise FileNotFoundError("Google Chrome not found at standard Windows paths.")


def _uri(path: Path) -> str:
    return path.resolve().as_uri()


def _pose_uri(pose: str | None) -> str | None:
    if not pose:
        return None
    p = POSES_DIR / f"mochi_{pose}.png"
    if not p.exists():
        p = POSES_DIR / "mochi_curious.png"
    return _uri(p) if p.exists() else None


def _base_css(width: int, height: int) -> str:
    fredoka = _uri(FONTS_DIR / "fredoka-latin-700-normal.woff2")
    nunito7 = _uri(FONTS_DIR / "nunito-latin-700-normal.woff2")
    nunito8 = _uri(FONTS_DIR / "nunito-latin-800-normal.woff2")
    klee_ja = _uri(FONTS_DIR / "klee-one-japanese-600-normal.woff2")
    klee_la = _uri(FONTS_DIR / "klee-one-latin-600-normal.woff2")
    return f"""
    @font-face {{ font-family: "Fredoka"; src: url("{fredoka}") format("woff2"); font-weight: 700; font-display: block; }}
    @font-face {{ font-family: "Nunito"; src: url("{nunito7}") format("woff2"); font-weight: 700; font-display: block; }}
    @font-face {{ font-family: "Nunito"; src: url("{nunito8}") format("woff2"); font-weight: 800; font-display: block; }}
    @font-face {{ font-family: "Klee One"; src: url("{klee_ja}") format("woff2"); font-weight: 600; font-display: block; unicode-range: U+3000-9FFF, U+FF00-FFEF; }}
    @font-face {{ font-family: "Klee One"; src: url("{klee_la}") format("woff2"); font-weight: 600; font-display: block; unicode-range: U+0000-00FF, U+2000-206F; }}
    :root {{
      --cream: #F5EFE0;
      --paper: #FFF9EF;
      --ink: #2D2926;
      --red: #C23B2B;
      --teal: #3F6A65;
      --orange: #E98940;
      --gold: #E9B949;
      --bamboo: #76966A;
      --navy: #25374A;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: {width}px; height: {height}px; overflow: hidden;
      background: var(--cream); color: var(--ink);
      font-family: "Nunito", sans-serif;
      position: relative;
    }}
    .bamboo-tl, .bamboo-br {{
      position: absolute; pointer-events: none; z-index: 1; opacity: 0.55;
    }}
    .bamboo-tl {{ top: -18px; left: -16px; width: 150px; }}
    .bamboo-br {{ bottom: -18px; right: -16px; width: 150px; transform: rotate(180deg); }}
    .frame {{
      position: relative; z-index: 2; width: 100%; height: 100%;
      padding: 64px 72px; display: flex; flex-direction: column;
      align-items: center; justify-content: space-between;
    }}
    .card {{
      width: 100%; background: var(--paper); border-radius: 44px;
      border: 4px solid rgba(45,41,38,0.08);
      box-shadow: 0 18px 40px rgba(45,41,38,0.07);
      padding: 58px 54px; display: flex; flex-direction: column;
      align-items: center; justify-content: center; text-align: center; gap: 24px;
    }}
    .jp {{ font-family: "Klee One", serif; font-weight: 600; line-height: 1.24; word-break: keep-all; line-break: strict; }}
    .hd {{ font-family: "Fredoka", sans-serif; font-weight: 700; line-height: 1.15; word-break: keep-all; overflow-wrap: break-word; }}
    .c-red {{ color: var(--red); }}
    .c-teal {{ color: var(--teal); }}
    .c-gold {{ color: #B97D14; }}
    .c-navy {{ color: var(--navy); }}
    .footer {{
      width: 100%; display: flex; align-items: center; justify-content: space-between;
      font-family: "Fredoka", sans-serif; font-size: 26px; color: rgba(45,41,38,0.72);
    }}
    .dots {{ display: flex; gap: 10px; align-items: center; }}
    .dot {{ width: 12px; height: 12px; border-radius: 999px; background: rgba(45,41,38,0.18); }}
    .dot.active {{ width: 32px; background: var(--red); }}
    .swipe {{ color: var(--teal); font-size: 25px; }}
    .pill {{
      display: inline-block; padding: 10px 26px; border-radius: 999px;
      background: #F4E8CA; color: var(--navy);
      font-family: "Fredoka", sans-serif; font-size: 26px;
    }}
    .mascot {{ height: 250px; object-fit: contain; }}
    .opts {{ width: 100%; display: flex; gap: 22px; justify-content: center; }}
    .opt {{
      flex: 1; min-width: 0; background: var(--paper); border-radius: 30px;
      border: 5px solid var(--ink); padding: 34px 18px;
      display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 10px;
    }}
    .opt .lbl {{ font-family: "Fredoka", sans-serif; font-size: 32px; color: var(--teal); }}
    .opt .val {{ font-family: "Klee One", serif; font-size: 112px; line-height: 1.08; word-break: keep-all; overflow-wrap: break-word; text-align: center; }}
    .opt.small .val {{ font-family: "Nunito", sans-serif; font-size: 36px; font-weight: 800; line-height: 1.2; }}
    .jp-badge-circle {{
      width: 360px; height: 360px; border-radius: 50%; background: #F7E9C4;
      display: flex; align-items: center; justify-content: center; padding: 26px;
    }}
    .jp-badge-pill {{
      min-width: 360px; max-width: 780px; border-radius: 999px; background: #F7E9C4;
      display: flex; align-items: center; justify-content: center; padding: 44px 58px;
    }}
    """


def _bamboo_svg() -> str:
    return """
    <svg class="bamboo-tl" viewBox="0 0 180 180" fill="none">
      <ellipse cx="44" cy="48" rx="22" ry="52" transform="rotate(-32 44 48)" fill="#76966A"/>
      <ellipse cx="88" cy="30" rx="18" ry="42" transform="rotate(14 88 30)" fill="#5F8256"/>
    </svg>
    <svg class="bamboo-br" viewBox="0 0 180 180" fill="none">
      <ellipse cx="44" cy="48" rx="22" ry="52" transform="rotate(-32 44 48)" fill="#76966A"/>
      <ellipse cx="88" cy="30" rx="18" ry="42" transform="rotate(14 88 30)" fill="#5F8256"/>
    </svg>
    """


def _dots_html(idx: int, total: int) -> str:
    return "".join(f'<span class="dot{" active" if i == idx else ""}"></span>' for i in range(total))


def validate_html_overflow(
    html_str: str,
    width: int,
    height: int,
    selectors: list[str] | None = None,
    *,
    tolerance_px: int = 3,
    pre_measure_js: str = "",
) -> list[dict[str, Any]]:
    """Render HTML in local headless Chrome and detect horizontal/vertical text or box overflow."""
    chrome = _find_chrome()
    sel = selectors or [".jp", ".jp-hero", ".cap", ".card", ".opt", ".jp-badge-circle", ".jp-badge-pill", ".tag-pill", ".quiz-card"]
    probe_js = f"""
<script>
window.addEventListener("load", () => {{
  const measure = () => {{
    try {{
      {pre_measure_js}
    }} catch (e) {{}}
    const issues = [];
    const sels = {json.dumps(sel)};
    for (const s of sels) {{
      document.querySelectorAll(s).forEach((el) => {{
        const r = el.getBoundingClientRect();
        if (r.width === 0 || r.height === 0) return;
        const sw = Math.ceil(el.scrollWidth);
        const cw = Math.floor(el.clientWidth);
        const sh = Math.ceil(el.scrollHeight);
        const ch = Math.floor(el.clientHeight);
        if (sw > cw + {tolerance_px} || sh > ch + {tolerance_px}) {{
          issues.push({{
            selector: s,
            id: el.id || "",
            text: (el.innerText || "").replace(/\\s+/g, " ").trim().slice(0, 80),
            scrollWidth: sw, clientWidth: cw,
            scrollHeight: sh, clientHeight: ch
          }});
        }}
        // Also check parent clipping for JP single-line badges/cards
        const parent = el.parentElement;
        if (parent && (parent.classList.contains("card") || parent.classList.contains("jp-badge-circle") || parent.classList.contains("jp-badge-pill") || parent.id === "caption-zone")) {{
          const pr = parent.getBoundingClientRect();
          if (r.left < pr.left - {tolerance_px} || r.right > pr.right + {tolerance_px} || r.top < pr.top - {tolerance_px} || r.bottom > pr.bottom + {tolerance_px}) {{
            issues.push({{
              selector: s + "->parent_bounds",
              id: el.id || "",
              text: (el.innerText || "").replace(/\\s+/g, " ").trim().slice(0, 80),
              childBox: [Math.round(r.left), Math.round(r.top), Math.round(r.right), Math.round(r.bottom)],
              parentBox: [Math.round(pr.left), Math.round(pr.top), Math.round(pr.right), Math.round(pr.bottom)]
            }});
          }}
        }}
      }});
    }}
    const out = document.createElement("pre");
    out.id = "__mochi_overflow_json__";
    out.textContent = JSON.stringify(issues);
    document.body.appendChild(out);
  }};
  if (document.fonts && document.fonts.ready) {{
    document.fonts.ready.then(() => setTimeout(measure, 120));
  }} else {{
    setTimeout(measure, 300);
  }}
}});
</script>
"""
    injected = html_str.replace("</body>", probe_js + "</body>") if "</body>" in html_str else html_str + probe_js
    with tempfile.TemporaryDirectory() as td:
        hp = Path(td) / "probe.html"
        ud = Path(td) / "ud"
        hp.write_text(injected, encoding="utf-8")
        proc = subprocess.run(
            [
                str(chrome),
                "--headless=new",
                "--no-sandbox",
                "--disable-gpu",
                f"--user-data-dir={ud}",
                f"--window-size={width},{height}",
                "--virtual-time-budget=2200",
                "--dump-dom",
                hp.resolve().as_uri(),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    m = re.search(r'<pre id="__mochi_overflow_json__">(.*?)</pre>', proc.stdout or "", re.S)
    if not m:
        return []
    try:
        return json.loads(html.unescape(m.group(1)))
    except Exception:
        return []


def _screenshot_html(html_str: str, out_png: Path, width: int, height: int) -> None:
    chrome = _find_chrome()
    out_png.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        hp = Path(td) / "slide.html"
        ud = Path(td) / "ud"
        hp.write_text(html_str, encoding="utf-8")
        proc = subprocess.run(
            [
                str(chrome),
                "--headless=new",
                "--no-sandbox",
                "--disable-gpu",
                f"--user-data-dir={ud}",
                f"--window-size={width},{height}",
                "--virtual-time-budget=2500",
                f"--screenshot={out_png.resolve()}",
                hp.resolve().as_uri(),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if proc.returncode != 0 or not out_png.exists():
            raise RuntimeError(f"Chrome screenshot failed ({proc.returncode}): {proc.stderr[-300:]}")
    with Image.open(out_png) as im:
        if im.size != (width, height):
            im.crop((0, 0, width, height)).save(out_png, "PNG")


def _esc(val: Any) -> str:
    return html.escape(str(val or ""))


def render_carousel(spec: dict[str, Any], out_dir: Path, *, check_overflow: bool = True) -> list[Path]:
    """Render 5-7 portrait 1080x1350 carousel slides + caption.txt (+ overflow_report.json)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    slides = spec["slides"]
    total = len(slides)
    outputs: list[Path] = []
    overflow_by_slide: dict[str, list[dict[str, Any]]] = {}
    width, height = 1080, 1350

    for idx, slide in enumerate(slides):
        stype = slide.get("type", "concept")
        pose_url = _pose_uri(slide.get("pose"))
        mascot_img = f'<img class="mascot" src="{pose_url}" alt="Mochi"/>' if pose_url else ""
        accent = slide.get("accent", "red")
        cls_accent = {"red": "c-red", "teal": "c-teal", "gold": "c-gold", "ink": ""}.get(accent, "c-red")

        if stype == "cover":
            hero_txt = str(slide.get("hero_jp", ""))
            cover_fs = fit_jp_font_size(hero_txt, base_px=230, max_width_px=720, min_px=76)
            cover_wrap = jp_wrap_style(hero_txt)
            headline_txt = str(slide.get("headline", ""))
            head_fs = fit_latin_font_size(headline_txt, base_px=64, max_width_px=880, max_lines=2, min_px=42)
            body = f"""
            <div style="margin-top:16px;text-align:center;">
              <span class="pill">{_esc(_format_display_note(slide.get("tag", "MochiTeaches")))}</span>
              <h1 class="hd" style="font-size:{head_fs}px;margin-top:26px;">{_esc(headline_txt)}</h1>
            </div>
            <div class="card" style="padding:54px 42px;max-width:860px;">
              <div class="jp {cls_accent}" style="font-size:{cover_fs}px;{cover_wrap}">{_esc(hero_txt)}</div>
              {f'<div style="font-size:34px;font-weight:800;color:var(--teal);">{_esc(slide.get("sub"))}</div>' if slide.get("sub") else ''}
            </div>
            {mascot_img}
            """
        elif stype == "concept":
            hero_txt = str(slide.get("hero_jp", ""))
            hero_size = fit_jp_font_size(hero_txt, base_px=240, max_width_px=760, min_px=74)
            hero_wrap = jp_wrap_style(hero_txt)
            reading_txt = str(slide.get("reading", ""))
            reading_fs = fit_latin_font_size(reading_txt, base_px=56, max_width_px=780, max_lines=2, min_px=34)
            meaning_txt = str(slide.get("meaning", ""))
            meaning_fs = fit_latin_font_size(meaning_txt, base_px=44, max_width_px=780, max_lines=2, min_px=30)
            note_txt = _format_display_note(slide.get("note"))
            body = f"""
            <div class="card" style="flex:1;justify-content:center;gap:28px;">
              {f'<span class="pill">{_esc(_format_display_note(slide.get("tag")))}</span>' if slide.get("tag") else ''}
              <div class="jp {cls_accent}" style="font-size:{hero_size}px;{hero_wrap}">{_esc(hero_txt)}</div>
              {f'<div class="hd" style="font-size:{reading_fs}px;">{_esc(reading_txt)}</div>' if reading_txt else ''}
              {f'<div style="font-size:{meaning_fs}px;font-weight:800;color:var(--navy);max-width:780px;line-height:1.25;">{_esc(meaning_txt)}</div>' if meaning_txt else ''}
              {f'<div style="font-size:32px;font-weight:700;color:rgba(45,41,38,0.82);max-width:740px;">{_esc(note_txt)}</div>' if note_txt else ''}
            </div>
            {mascot_img}
            """
        elif stype == "example":
            jp_sent = str(slide.get("jp_sentence", ""))
            ex_fs = fit_jp_font_size(jp_sent, base_px=84, max_width_px=780, min_px=44)
            ex_wrap = jp_wrap_style(jp_sent)
            body = f"""
            <div class="card" style="flex:1;gap:30px;">
              <span class="pill">{_esc(_format_display_note(slide.get("tag", "In real life")))}</span>
              <div class="jp c-navy" style="font-size:{ex_fs}px;{ex_wrap}">{_esc(jp_sent)}</div>
              <div style="font-size:40px;font-weight:800;color:var(--teal);">{_esc(slide.get("reading"))}</div>
              <div class="hd" style="font-size:48px;">“{_esc(slide.get("translation"))}”</div>
              {f'<div style="font-size:29px;font-weight:700;color:rgba(45,41,38,0.78);max-width:760px;">{_esc(_format_display_note(slide.get("note")))}</div>' if slide.get("note") else ''}
            </div>
            {mascot_img}
            """
        elif stype == "quiz":
            opts = slide.get("options", [])
            small_cls = " small" if any(len(str(o.get("text", ""))) > 3 for o in opts) else ""
            q_txt = str(slide.get("question", ""))
            q_fs = fit_latin_font_size(q_txt, base_px=58, max_width_px=880, max_lines=3, min_px=38)
            opts_html_parts = []
            for o in opts:
                otxt = str(o.get("text", ""))
                if small_cls:
                    ofs = fit_latin_font_size(otxt, base_px=36, max_width_px=240, max_lines=3, min_px=24)
                    style_str = f"font-size:{ofs}px;"
                else:
                    ofs = fit_jp_font_size(otxt, base_px=112, max_width_px=220, min_px=48)
                    style_str = f"font-size:{ofs}px;{jp_wrap_style(otxt)}"
                opts_html_parts.append(
                    f'<div class="opt{small_cls}"><div class="lbl">{_esc(o.get("label"))}.</div><div class="val" style="{style_str}">{_esc(otxt)}</div></div>'
                )
            opts_html = "".join(opts_html_parts)
            body = f"""
            <div style="margin-top:24px;text-align:center;">
              <span class="pill">{_esc(_format_display_note(slide.get("tag", "Quick Quiz")))}</span>
              <h2 class="hd" style="font-size:{q_fs}px;margin-top:24px;">{_esc(q_txt)}</h2>
            </div>
            <div class="opts">{opts_html}</div>
            <div style="font-size:32px;font-weight:800;color:var(--teal);">{_esc(slide.get("cta", "Comment your answer before checking the next slide!"))}</div>
            {mascot_img}
            """
        elif stype == "answer":
            rows = slide.get("items", [])
            if rows:
                items_html = "".join(
                    f'<div style="width:100%;display:flex;justify-content:space-between;align-items:center;gap:16px;padding:18px 28px;border-radius:22px;background:#F5EFE0;font-size:36px;font-weight:800;">'
                    f'<span class="c-teal">{_esc(r.get("q"))}</span><span class="jp c-red" style="white-space:nowrap;flex-shrink:0;">{_esc(r.get("a"))}</span></div>'
                    for r in rows
                )
                body = f"""
                <div class="card" style="flex:1;gap:18px;padding:44px 42px;">
                  <span class="pill">{_esc(_format_display_note(slide.get("tag", "Answer Key")))}</span>
                  <h2 class="hd" style="font-size:52px;">{_esc(slide.get("headline", "How did you do?"))}</h2>
                  {items_html}
                  <div style="font-size:30px;font-weight:800;color:var(--navy);margin-top:8px;">{_esc(slide.get("cta", "Share your score in the comments!"))}</div>
                </div>
                {mascot_img}
                """
            else:
                ans_jp = str(slide.get("answer_jp", ""))
                ans_fs = fit_jp_font_size(ans_jp, base_px=185, max_width_px=760, min_px=68)
                ans_wrap = jp_wrap_style(ans_jp)
                ans_meaning = str(slide.get("meaning", ""))
                ans_meaning_fs = fit_latin_font_size(ans_meaning, base_px=44, max_width_px=760, max_lines=3, min_px=28)
                ans_note = _format_display_note(slide.get("note"))
                body = f"""
                <div class="card" style="flex:1;gap:26px;">
                  <span class="pill">{_esc(_format_display_note(slide.get("tag", "Answer")))}</span>
                  <div class="jp c-red" style="font-size:{ans_fs}px;{ans_wrap}">{_esc(ans_jp)}</div>
                  <div class="hd" style="font-size:52px;">{_esc(slide.get("reading"))}</div>
                  <div style="font-size:{ans_meaning_fs}px;font-weight:800;color:var(--teal);max-width:760px;line-height:1.25;">{_esc(ans_meaning)}</div>
                  {f'<div style="font-size:30px;font-weight:700;max-width:740px;color:rgba(45,41,38,0.82);line-height:1.3;">{_esc(ans_note)}</div>' if ans_note else ''}
                </div>
                {mascot_img}
                """
        else:
            body = f'<div class="card"><div class="hd" style="font-size:56px;">{_esc(slide.get("headline"))}</div></div>{mascot_img}'

        swipe_txt = "Save for practice" if idx == total - 1 else "Swipe →"
        page_html = f"""<!doctype html><html><head><meta charset="utf-8"><style>{_base_css(width, height)}</style></head>
        <body>{_bamboo_svg()}<div class="frame">
          <div style="width:100%;flex:1;display:flex;flex-direction:column;align-items:center;justify-content:space-between;gap:22px;padding-bottom:24px;">
            {body}
          </div>
          <div class="footer">
            <span>@mochiteaches</span>
            <div class="dots">{_dots_html(idx, total)}</div>
            <span class="swipe">{swipe_txt}</span>
          </div>
        </div></body></html>"""

        fname = slide.get("filename") or f"{idx + 1:02d}_{stype}.png"
        out_png = out_dir / fname
        if check_overflow:
            issues = validate_html_overflow(page_html, width, height, selectors=[".jp", ".hd", ".card", ".opt", ".pill"])
            if issues:
                overflow_by_slide[fname] = issues
        _screenshot_html(page_html, out_png, width, height)
        outputs.append(out_png)

    if check_overflow:
        (out_dir / "overflow_report.json").write_text(
            json.dumps({"passed": not overflow_by_slide, "slides_with_issues": overflow_by_slide}, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    if spec.get("caption"):
        (out_dir / "caption.txt").write_text(spec["caption"].strip() + "\n", encoding="utf-8")
    return outputs


def render_story_pair(spec: dict[str, Any], out_dir: Path, *, check_overflow: bool = True) -> dict[str, Path]:
    """Render Story 1 (01_question.png with reserved sticker zone) + Story 2 (02_answer.png) + story_instructions.txt."""
    out_dir.mkdir(parents=True, exist_ok=True)
    width, height = 1080, 1920

    q_pose = _pose_uri(spec.get("question_pose", "curious"))
    a_pose = _pose_uri(spec.get("answer_pose", "happy"))
    opts = spec.get("options", [])
    opt_max_w = 240 if len(opts) >= 3 else 360
    card_parts = []
    for o in opts[:3]:
        otxt = str(o)
        has_jp = any(is_cjk_char(ch) for ch in otxt)
        if has_jp:
            ofs = fit_jp_font_size(otxt, base_px=142, max_width_px=opt_max_w, min_px=42)
            ostyle = f"font-size:{ofs}px;font-family:'Klee One',serif;{jp_wrap_style(otxt)}"
        else:
            ofs = fit_latin_font_size(otxt, base_px=46, max_width_px=opt_max_w, max_lines=2, min_px=28)
            ostyle = f"font-size:{ofs}px;font-family:'Nunito',sans-serif;font-weight:800;line-height:1.18;"
        card_parts.append(f'<div class="opt" style="padding:46px 18px;"><div class="val" style="{ostyle}">{_esc(otxt)}</div></div>')
    cards_html = "".join(card_parts)

    q_text = str(spec.get("question", ""))
    q_fs = fit_latin_font_size(q_text, base_px=72, max_width_px=880, max_lines=3, min_px=42)

    q_html = f"""<!doctype html><html><head><meta charset="utf-8"><style>{_base_css(width, height)}</style></head>
    <body>{_bamboo_svg()}
      <div class="frame" style="padding:220px 80px 340px 80px;justify-content:flex-start;gap:42px;">
        <div style="width:100%;display:flex;justify-content:space-between;align-items:center;">
          <span class="hd" style="font-size:34px;color:var(--teal);">@mochiteaches</span>
          <span class="pill">{_esc(_format_display_note(spec.get("badge", "Daily Quiz")))}</span>
        </div>
        <h1 class="hd" style="font-size:{q_fs}px;text-align:center;line-height:1.18;">{_esc(q_text)}</h1>
        {f'<img src="{q_pose}" style="height:260px;object-fit:contain;" alt="Mochi"/>' if q_pose else ''}
        <div class="opts" style="gap:28px;">{cards_html}</div>
        <div style="width:100%;border-top:5px solid var(--gold);margin-top:12px;"></div>
        <div style="width:100%;height:330px;display:flex;align-items:center;justify-content:center;color:rgba(45,41,38,0.28);font-size:28px;font-weight:800;">
          <!-- Intentionally blank space reserved for Instagram native sticker -->
        </div>
      </div>
    </body></html>"""

    corr = str(spec.get("correct_display", ""))
    corr_units = jp_visual_units(corr)
    if corr_units <= 2.2:
        badge_cls = "jp-badge-circle"
        corr_fs = fit_jp_font_size(corr, base_px=205, max_width_px=280, min_px=64)
    else:
        # Use stadium pill badge for 3+ char Japanese words so they stay large, balanced, and single-line
        badge_cls = "jp-badge-pill"
        corr_fs = fit_jp_font_size(corr, base_px=108, max_width_px=680, min_px=48)
    corr_wrap = jp_wrap_style(corr, short_threshold=10.0)
    ans_reading = str(spec.get("reading", ""))
    ans_reading_fs = fit_latin_font_size(ans_reading, base_px=56, max_width_px=740, max_lines=2, min_px=34)
    ans_meaning = str(spec.get("meaning", ""))
    ans_meaning_fs = fit_latin_font_size(ans_meaning, base_px=66, max_width_px=740, max_lines=2, min_px=34)
    ans_expl = _format_display_note(spec.get("explanation", ""))

    a_html = f"""<!doctype html><html><head><meta charset="utf-8"><style>{_base_css(width, height)}</style></head>
    <body>{_bamboo_svg()}
      <div class="frame" style="padding:220px 80px 340px 80px;justify-content:space-between;">
        <div style="width:100%;display:flex;justify-content:space-between;align-items:center;">
          <span class="hd" style="font-size:34px;color:var(--teal);">@mochiteaches</span>
          <span class="pill">Answer</span>
        </div>
        <div class="card" style="padding:68px 46px;gap:28px;">
          <div class="{badge_cls}">
            <span class="jp" style="font-size:{corr_fs}px;{corr_wrap}">{_esc(corr)}</span>
          </div>
          <div class="hd" style="font-size:{ans_reading_fs}px;">{_esc(ans_reading)}</div>
          <div class="hd c-red" style="font-size:{ans_meaning_fs}px;max-width:740px;line-height:1.18;">{_esc(ans_meaning)}</div>
          <div style="font-size:34px;font-weight:700;color:var(--teal);max-width:760px;line-height:1.28;">{_esc(ans_expl)}</div>
        </div>
        {f'<img src="{a_pose}" style="height:290px;object-fit:contain;" alt="Mochi"/>' if a_pose else ''}
      </div>
    </body></html>"""

    q_png = out_dir / "01_question.png"
    a_png = out_dir / "02_answer.png"
    if check_overflow:
        q_issues = validate_html_overflow(q_html, width, height, selectors=[".jp", ".hd", ".opt", ".pill"])
        a_issues = validate_html_overflow(a_html, width, height, selectors=[".jp", ".hd", ".card", ".jp-badge-circle", ".jp-badge-pill", ".pill"])
        (out_dir / "overflow_report.json").write_text(
            json.dumps({"passed": not (q_issues or a_issues), "01_question.png": q_issues, "02_answer.png": a_issues}, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    _screenshot_html(q_html, q_png, width, height)
    _screenshot_html(a_html, a_png, width, height)

    instructions = (
        "=== STORY 1 — INSTAGRAM NATIVE STICKER INSTRUCTIONS ===\n"
        f"Format: {spec.get('format', 'two_option_poll')}\n"
        f"Suggested Sticker: {spec.get('sticker_type', 'Poll')}\n"
        f"Exact Question: {spec.get('question')}\n"
        f"Answer Options: {', '.join(str(o) for o in opts)}\n"
        f"Correct Answer: {spec.get('correct_answer')}\n"
        "Recommended Sticker Placement: Lower-middle blank cream zone below the gold line on 01_question.png (approx. y=1180..1500 px).\n"
        "Note: Exported PNG images alone cannot contain functional interactive Instagram stickers — add the native sticker in the Instagram app before posting.\n\n"
        "=== STORY 2 — ANSWER REVEAL ===\n"
        "Post 02_answer.png as the follow-up Story frame.\n"
        f"Explanation: {spec.get('explanation')}\n"
    )
    inst_path = out_dir / "story_instructions.txt"
    inst_path.write_text(instructions, encoding="utf-8")
    return {"question_png": q_png, "answer_png": a_png, "instructions": inst_path}


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["carousel", "story"])
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()
    data = json.loads(Path(args.spec).read_text(encoding="utf-8-sig"))
    if args.mode == "carousel":
        res = render_carousel(data, Path(args.out_dir))
        print(f"[SocialRenderer] Rendered {len(res)} carousel slides -> {args.out_dir}")
    else:
        res = render_story_pair(data, Path(args.out_dir))
        print(f"[SocialRenderer] Rendered Story pair -> {args.out_dir}")
