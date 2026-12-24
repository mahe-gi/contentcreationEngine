# MochiTeaches — Beginner + JLPT N5 Curriculum Guide

> **Disclaimer:** Planning ranges (`46` Hiragana, `46` Katakana, `~100–120` Kanji, `~700–900` vocabulary words, `~80–120` grammar patterns) are **internal MochiTeaches targets** — **NOT** an official JLPT syllabus. Watching videos alone does not guarantee passing JLPT N5.

## Active Levels & Future Progression
- **Active:** `foundation` (Absolute Beginner) + `n5` (JLPT N5-oriented)
- **Locked Future Levels:** `n4`, `n3`, `n2`, `n1` *(require explicit user command `"ACTIVATE N4 CURRICULUM"` — never auto-advance)*

## Curriculum Architecture (`mochi_studio_v2/config/curriculum/`)
| File | Stage | Purpose |
| :--- | :---: | :--- |
| `curriculum_index.json` | — | Master index, balance targets (`30/25/20/15/10`), roadmap, disclaimers |
| `foundation.json` | A | Writing systems, 5 vowels, greetings, self-intro, polite basics, numbers, kana bridge |
| `n5_vocabulary.json` | C | 44 thematic vocabulary clusters (~700–900 word planning target) |
| `n5_grammar.json` | B/D | 90 sentence foundation & basic grammar patterns (`です`, `ます`, particles, forms) |
| `n5_kanji.json` | C | 100 beginner Kanji objectives linked to `character_curriculum.json` (zero duplication) |
| `n5_conversation.json` | E | 10 real-life dialogue scenarios (café, shopping, directions, konbini, station) |
| `n5_reading.json` | F | Short sentences, signs/menus, dialogues, descriptions |
| `n5_listening.json` | F | Recognition, politeness cues, numbers/times, quick Q&A |
| `n5_enrichment.json` | A/E/F | Culture, surprising expressions, anime vs real Japanese, common mistakes |
| `n5_revision.json` | G | Weekend Carousel quizzes & 3/7/14/30/60/90-day spaced repetition |

- **Current Counts (`curriculum_engine.py validate`):** **`282` total objectives** (`95` `verified`, `187` `seeded_needs_verification`, `0` errors, `0` circular dependencies).
- **Character Series link:** Reuses `mochi_studio_v2/config/character_curriculum.json` (`192` entries: `46` Hiragana, `46` Katakana, `100` Kanji).

## Category Balance Targets (Rolling 30-Day Window, Series B `19:30 IST`)
- `30%` Interesting Japanese expressions, facts & culture
- `25%` Vocabulary & practical conversations
- `20%` Grammar through entertaining storytelling
- `15%` Kanji stories & visual memory techniques
- `10%` Anime-related language, quizzes & beginner mistakes

## Existing Episode Mapping (`EP001`–`EP012`, `CH001`–`CH007`)
- **Published (`published_taught`):** `EP001` (`森`/`林`/`木` → `KNJ_*`), `EP002` (`休` → `KNJ_*`), `EP003` (`花火` → `ENR_001`), `EP005` (`すみません` → `FND_006`), `EP006` (`大丈夫です` → `ENR_002`).
- **Scheduled / Generated (`reserved`):** `EP004` (`明`), `EP007` (`いただきます` → `ENR_003`), `EP008` (`鳥・烏` → `ENR_004`), `EP009` (`なに/なん` → `ENR_005`), `EP010` (`お疲れ様です` → `ENR_006`), `EP011` (`木漏れ日` → `ENR_007`), `EP012` (`好` → `KNJ_*`).
- **Character Series (`character_daily`):** `CH001`–`CH005` (`あ`–`お` → `FND_012`), `CH006`–`CH007` (`ア`–`イ` → `FND_013`). `CH008` onward continues with `ウ`, `エ`, `オ`, `か`, `き`...
