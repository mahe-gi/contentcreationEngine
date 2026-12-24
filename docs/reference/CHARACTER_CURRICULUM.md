# MochiTeaches — Character Curriculum (`character_daily`)

**Series Name:** One Japanese Character a Day  
**Internal Series ID:** `character_daily`  
**Episode Numbering:** `CH001`, `CH002`, `CH003`… (strictly independent of regular `EPxxx`)  
**Proposed Daily Schedule:** `10:30 IST` (`Asia/Kolkata`, slot `05_Character_Reel_1030`)  
**Current Feature Flag:** **`character_series.enabled = false`** (pilot review pending — production scheduling NOT active yet)

---

## 1. Curriculum Structure (`mochi_studio_v2/config/character_curriculum.json`)

Total: **192 structured entries** (`46` Hiragana + `46` Katakana + `100` beginner JLPT N5 / Grade 1 Kanji).

### Pedagogical Sequencing Rationale
Rather than splitting the Katakana vowel row across two weeks (`あいうえおアイ` / `ウエオかきくけ`), the curriculum groups each consonant row cleanly in **paired script blocks**:
1. **Days 1–5:** Hiragana Vowels — `あ い う え お`
2. **Days 6–10:** Katakana Vowels — `ア イ ウ エ オ` *(contrast curved vs angular immediately while vowel sounds are fresh!)*
3. **Days 11–92:** Consonant rows K → S → T → N → H → M → Y → R → W+N (Hiragana row, then matching Katakana row).
4. **Days 93–192:** 100 beginner JLPT N5 / Grade 1 Kanji (concrete nature pictographs first: `山 川 木 日 月 火 水 土 金 田 口 目 耳 手 足 人 力` → numbers → directions/size → family/people → time → everyday verbs/adjectives).

### Kana Extension Reference (`kana_extensions`)
Structured reference metadata tracks:
- **Dakuten:** `が/ざ/だ/ば` & `ガ/ザ/ダ/バ`
- **Handakuten:** `ぱ` & `パ`
- **Yōon:** `きゃ/しゃ/ちゃ/にゃ` & `キャ/シャ/チャ`
- **Small kana:** `っ/ッ` (sokuon), `ゃ/ゅ/ょ`, `ャ/ュ/ョ`
- **Long vowels:** Hiragana vowel lengthening (`おう`/`えい`) and Katakana long dash `ー`
- **Commonly confused pairs:** `シ/ツ`, `ソ/ン`, `あ/お`, `ぬ/め`, `ね/れ/わ`, `る/ろ`, `は/ほ`, `カ/力`

---

## 2. First 30-Day Proposed Schedule

| Day | Char | Script | Teaching Note |
| :---: | :---: | :--- | :--- |
| 1 | `あ` | Hiragana | Vowel 1 (`a`) — curved foundation |
| 2 | `い` | Hiragana | Vowel 2 (`i`) |
| 3 | `う` | Hiragana | Vowel 3 (`u`) |
| 4 | `え` | Hiragana | Vowel 4 (`e`) |
| 5 | `お` | Hiragana | Vowel 5 (`o`) — compare with `あ` |
| 6 | `ア` | Katakana | Vowel 1 Katakana — link back to `あ` |
| 7 | `イ` | Katakana | Vowel 2 Katakana — link back to `い` |
| 8 | `ウ` | Katakana | Vowel 3 Katakana |
| 9 | `エ` | Katakana | Vowel 4 Katakana |
| 10 | `オ` | Katakana | Vowel 5 Katakana — vowel row complete |
| 11–15 | `か き く け こ` | Hiragana | K-row |
| 16–20 | `カ キ ク ケ コ` | Katakana | K-row Katakana (`カ` vs kanji `力`) |
| 21–25 | `さ し す せ そ` | Hiragana | S-row (`さ` vs `き`, `し` = `shi`) |
| 26–30 | `サ シ ス セ ソ` | Katakana | S-row Katakana (prepares `シ`/`ツ` & `ソ`/`ン`) |

---

## 3. Educational Accuracy & Attribution Rules

- **Kana represent sounds, NOT standalone meanings.** Every Hiragana/Katakana entry keeps `meaning_when_applicable: null`.
- **Visual memory tricks vs. historical origins:** Mnemonics (e.g., ant+apple for `あ`, axe-head for `ア`) are always labeled **`MEMORY TRICK (not meaning)`**; genuine ancient pictographs (e.g., `山`) are labeled **`TRUE PICTOGRAPH (象形文字)`**.
- **Review honesty:** Entries with custom-built stories and verified scenes carry `"review_status": "verified"`. Seeded entries awaiting custom illustration scripts carry `"review_status": "curriculum_seeded_needs_scene_review"`.
- **Regular EP cross-references:** Characters introduced inside regular `EP` lessons (`木` `EP001`, `休` `EP002`, `花`/`火` `EP003`, `日`/`月`/`明` `EP004`, `何` `EP009`, `好` `EP012`) are tracked in `regular_ep_cross_refs` rather than permanently excluded.

### Licensing & Attribution
- **Stroke Order Vectors:** [KanjiVG](https://kanjivg.tagaini.net/) © Ulrich Apel, licensed under **CC BY-SA 3.0**. Cached locally under `mochi_studio_v2/assets/kanjivg/`.
- **Dictionary / Meaning Verification:** Jisho.org (`JMdict`/`KANJIDIC2` © EDRDG, CC BY-SA 4.0) and English Wiktionary (CC BY-SA 4.0).
- **Fonts:** Offline `Fredoka`, `Nunito`, and `Klee One` WOFF2 assets bundled in `mochi_studio_v2/assets/fonts/`.
