# Third-Party Licenses & Attribution

## Bundled Assets

1. **KanjiVG Stroke-Order SVGs** (`mochi_studio_v2/assets/kanjivg/*.svg`)
   - Copyright (C) Ulrich Apel and contributors.
   - Licensed under **Creative Commons Attribution-Share Alike 3.0 (CC BY-SA 3.0)**.
   - Source: https://kanjivg.tagaini.net/
   - Attribution must be retained when redistributing or rendering stroke diagrams derived from KanjiVG.

2. **Fonts** (`mochi_studio_v2/assets/fonts/*.woff2`)
   - **Fredoka**, **Nunito**, **Klee One** (distributed via `@fontsource/*`).
   - Licensed under **SIL Open Font License 1.1 (OFL-1.1)**.

3. **Example Brand Mascot & Audio Assets**
   - `mochi_studio_v2/assets/characters/mochi/poses/*.png`, `mochi_studio_v2/components/mascot/mochi.js`, `mochi_studio_v2/assets/music/*.wav`, and `mochi_studio_v2/assets/sfx/*.wav` are included as reusable reference/example assets for the engine. Replace them with your own brand assets when launching a separate channel.

## Runtime Software Dependencies

- **Python dependencies (`pyproject.toml` / `uv.lock`):** `boto3` (Apache-2.0), `edge-tts` (LGPL-3.0), `faster-whisper` (MIT), `kokoro-onnx` (Apache-2.0), `pillow` (HPND/MIT-CMU), `soundfile` (BSD-3-Clause).
- **Node.js dependencies (`package.json` / `package-lock.json`):** `hyperframes`, `gsap`, `@fontsource/fredoka`, `@fontsource/nunito`, `@fontsource/klee-one`.
- **External tools (installed separately by the operator):** FFmpeg/FFprobe, Google Chrome, Cloudflared (optional), Tailscale (optional), Antigravity CLI (`agy`, optional).

No real credentials, API tokens, or proprietary production content are included in this repository.
