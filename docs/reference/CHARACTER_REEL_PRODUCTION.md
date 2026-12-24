# MochiTeaches — Character Reel Production Guide

This guide documents the architecture, animation components, Audio QC, activation workflow, supplemental backfilling, and rollback procedure for **One Japanese Character a Day** (`character_daily` / `CHxxx`).

---

## 1. Core Modules
- `mochi_studio_v2/config/character_curriculum.json` — 192-entry structured curriculum (`46` Hiragana, `46` Katakana, `100` beginner Kanji).
- `character_history.json` — Independent `CH001+` episode & publication history (never mixed with `episode_history.json`).
- `mochi_studio_v2/assets/kanjivg/*.svg` — Cached KanjiVG stroke-order SVG path vectors (CC BY-SA 3.0).
- `mochi_studio_v2/scripts/character_renderer.py` — Parses KanjiVG strokes, builds animated calligraphy SVGs (`stroke-dashoffset` + numbered badges), theme palettes, bespoke story/vocabulary vector illustrations, and HyperFrames/GSAP HTML compositions.
- `mochi_studio_v2/scripts/character_quality_check.py` — Final-MP4 audio QC classifying every Japanese segment as `exact_match`, `equivalent_reading`, `ambiguous_short_kana`, or `genuine_mismatch`.
- `mochi_studio_v2/scripts/character_generator.py` — Pilot generator, curriculum selector, progress calculator, and safe supplemental `05_Character_Reel_1030` backfill check.

---

## 2. Visual Storytelling Pipeline
Each Character Reel targets **18–28s** (`1080×1920`, `30 fps`, H.264 High `yuv420p`, `bt709`, AAC `48 kHz` `192 kbps`, `-15 LUFS`):
1. **Hook (0–2s):** Visual curiosity hook with hero character.
2. **Illustrated Story (2–7s):** Original bespoke SVG scene clearly labeled `MEMORY TRICK (not meaning)` or `TRUE PICTOGRAPH (象形文字)`.
3. **Transformation / Contrast (7–12s):** Morphs into the crisp character (+ cross-script `あ` = `ア` comparison for Katakana).
4. **Authentic Stroke Order (12–16s):** Real KanjiVG vector strokes traced sequentially with glowing brush lines and numbered stroke dots + native Edge `ja-JP-NanamiNeural` reading.
5. **Vocabulary Scene (16–20s):** Illustrated real-life example word (`あさ`, `アイス`, `富士山`).
6. **Interactive Quiz + Answer Reveal (20–25s):** Varied `A`/`B`/`C` position, countdown timer, Mochi celebrate bounce.
7. **CTA:** Natural continuation prompt + `@mochiteaches`.

---

## 3. Commands

```powershell
# Generate the 3 isolated pilot Reels (does NOT consume CH001+ or touch histories)
.\.venv\Scripts\python.exe mochi_studio_v2\scripts\character_generator.py --pilots

# Check curriculum progress
.\.venv\Scripts\python.exe mochi_studio_v2\scripts\character_generator.py --progress

# Dry-run supplemental backfill check (respects feature flag & refuses past dates)
.\.venv\Scripts\python.exe mochi_studio_v2\scripts\character_generator.py --dry-backfill 2026-12-30
```

---

## 4. Feature Flag, Activation & Rollback
Controlled strictly by `automation_state.json`:
```json
"character_series": {
  "enabled": false,
  "series_id": "character_daily",
  "series_name": "One Japanese Character a Day",
  "schedule_time_ist": "10:30",
  "slot_id": "05_Character_Reel_1030",
  "activation_date": null,
  "require_pilot_approval": true
}
```
- **While `enabled: false`:** All existing 4-slot packs remain 100% compatible, no `10:30` Windows Scheduled Task exists, and no supplemental backfilling runs.
- **Activation (after explicit user pilot approval):**
  1. Set `character_series.enabled = true` and `activation_date = "YYYY-MM-DD"` (future date only).
  2. Register `MochiTeaches_Daily_1030_Character_Reel` pointing to `run_recurring_task.ps1 -Job publish_character_reel`.
  3. Use `add_missing_character_reel_pack()` to attach supplemental `YYYY-MM-DD_character_daily` packs (`05_Character_Reel_1030`) onto already-generated future dates without modifying existing 4-slot manifests or approvals.
- **Rollback:** Set `character_series.enabled = false` and disable `MochiTeaches_Daily_1030_Character_Reel`. Existing `EPxxx` automation and published history remain completely unaffected.

---

## 5. Independence & Safety Guarantees
- Separate history (`character_history.json` vs `episode_history.json`), numbering (`CHxxx` vs `EPxxx`), slot (`05_Character_Reel_1030` vs `03_Reel_1930`), and `slot_key`.
- Two distinct Reels on the same day (`CH001` at `10:30` + `EP013` at `19:30`) publish and fail **independently**.
- Uses the exact same `instagram_publisher.py`, `publish_now.py`, private Cloudflare R2 cover staging, Audio QC gate, and `instagram_publish` lock.
- Historical 4-slot packs are never flagged incomplete because `content_buffer._eval_pack_day()` only enforces `05_Character_Reel_1030` for dates `>= activation_date` when enabled.
