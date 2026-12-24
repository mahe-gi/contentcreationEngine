#!/usr/bin/env python3
"""Centralized Bilingual Narration Engine for MochiTeaches.

Guarantees that Japanese characters (kanji, hiragana, katakana, and Japanese
punctuation when attached to Japanese phrases) are NEVER passed to English TTS
(Kokoro / espeak-ng), preventing "Chinese letter, Japanese letter" defects.

- English spans -> Kokoro af_heart
- Japanese spans -> Edge TTS ja-JP-NanamiNeural (using explicit validated readings)
"""

from __future__ import annotations

import re
from typing import Any

# Unicode blocks covering Hiragana, Katakana, CJK Unified Ideographs + Ext A, iteration marks
JA_CHAR_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u3400-\u4dbf\u4e00-\u9fff\u3005\u30fc]")
# Contiguous Japanese run including attached Japanese punctuation / spaces between JP words
JA_SPAN_RE = re.compile(
    r"[\u3040-\u309f\u30a0-\u30ff\u3400-\u4dbf\u4e00-\u9fff\u3005\u30fc]"
    r"[\u3040-\u309f\u30a0-\u30ff\u3400-\u4dbf\u4e00-\u9fff\u3005\u30fc\u3001\u3002\uff01\uff1f\u300c\u300d\u300e\u300f\u30fb\u3000?!]*"
)

DEFAULT_READINGS_MAP: dict[str, str] = {
    "大丈夫です": "だいじょうぶです",
    "大丈夫？": "だいじょうぶ？",
    "大丈夫?": "だいじょうぶ？",
    "大丈夫": "だいじょうぶ",
    "すみません": "すみません",
    "いただきます": "いただきます",
    "ごちそうさまでした": "ごちそうさまでした",
    "木漏れ日": "こもれび",
    "明るい": "あかるい",
    "いいえ": "いいえ",
    "花火": "はなび",
    "火花": "ひばな",
    "花": "はな",
    "火": "ひ",
    "山": "やま",
    "川": "かわ",
    "木": "き",
    "林": "はやし",
    "森": "もり",
    "休む": "やすむ",
    "休": "やすむ",
    "人": "ひと",
    "日": "ひ",
    "月": "つき",
    "明": "あかるい",
    "何": "なに",
    "何？": "なに？",
    "何ですか": "なんですか",
    "出口": "でぐち",
    "入口": "いりぐち",
    "よろしくお願いします": "よろしくおねがいします",
    "キ": "き",
}

FORBIDDEN_EN_TTS_PATTERNS = [
    re.compile(r"\bchinese\s+letter\b", re.I),
    re.compile(r"\bjapanese\s+letter\b", re.I),
    re.compile(r"\bchinese\s+character\b", re.I),
    re.compile(r"\bjapanese\s+character\b", re.I),
    re.compile(r"\bcjk\s+unified\b", re.I),
    re.compile(r"\bunicode\b", re.I),
    re.compile(r"\bideograph\b", re.I),
    re.compile(r"\bhiragana\s+letter\b", re.I),
    re.compile(r"\bkatakana\s+letter\b", re.I),
    re.compile(r"\bkanji\s+letter\b", re.I),
]


def contains_japanese(text: str) -> bool:
    return bool(JA_CHAR_RE.search(text or ""))


def assert_no_japanese_in_english(text: str) -> None:
    if contains_japanese(text):
        bad = "".join(sorted(set(JA_CHAR_RE.findall(text))))
        raise ValueError(
            f"BLOCKED: Japanese characters ({bad}) cannot be sent to English TTS (Kokoro/espeak-ng). "
            f"Text was: {text!r}"
        )


def resolve_japanese_reading(jp_text: str, readings_map: dict[str, str] | None = None) -> str:
    """Resolve explicit validated hiragana reading for Japanese TTS."""
    raw = (jp_text or "").strip()
    merged = dict(DEFAULT_READINGS_MAP)
    if readings_map:
        merged.update(readings_map)
    if raw in merged:
        return merged[raw]
    # Preserve trailing punctuation (?/！/。) when matching base form
    stripped = raw.rstrip("。、？！?!. ")
    tail = raw[len(stripped):]
    if stripped in merged:
        # Convert ASCII ?/! to Japanese fullwidth for natural Nanami pitch accent
        tail_ja = tail.replace("?", "？").replace("!", "！").replace(".", "。")
        return merged[stripped] + tail_ja
    # Replace longest matching keys inside phrase
    out = raw
    for k in sorted(merged.keys(), key=len, reverse=True):
        if k in out and k != merged[k]:
            out = out.replace(k, merged[k])
    return out.replace("?", "？").replace("!", "！").replace(".", "。")


def _clean_en_piece(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", text or "").strip()
    # Trim orphan leading/trailing quotes or separators left around split JP phrases
    cleaned = cleaned.strip(" ,;:.\"'“”‘’–—·")
    # If only punctuation remains, skip it
    if not re.search(r"[A-Za-z0-9]", cleaned):
        return ""
    # Preserve trailing punctuation if meaningful
    orig = (text or "").strip()
    if orig.endswith("?") and not cleaned.endswith("?"):
        cleaned += "?"
    elif orig.endswith("!") and not cleaned.endswith("!"):
        cleaned += "!"
    return cleaned


def split_mixed_narration(
    text: str,
    *,
    default_lang: str = "en",
    readings_map: dict[str, str] | None = None,
) -> list[dict[str, str]]:
    """Split mixed English/Japanese narration into strictly ordered single-language segments.

    Each returned item has:
      - lang: 'en' | 'ja'
      - text: display/original slice
      - speak_text: TTS-safe text (validated hiragana for 'ja', zero JP chars for 'en')
    """
    src = (text or "").strip()
    if not src:
        return []
    if not contains_japanese(src):
        if default_lang == "en":
            piece = _clean_en_piece(src)
            if not piece:
                return []
            assert_no_japanese_in_english(piece)
            return [{"lang": "en", "text": src, "speak_text": src}]
        return [{"lang": "ja", "text": src, "speak_text": resolve_japanese_reading(src, readings_map)}]

    # If the whole string has no Latin letters, treat entirely as Japanese
    if not re.search(r"[A-Za-z]", src):
        return [{"lang": "ja", "text": src, "speak_text": resolve_japanese_reading(src, readings_map)}]

    parts: list[dict[str, str]] = []
    pos = 0
    for m in JA_SPAN_RE.finditer(src):
        if m.start() > pos:
            en_raw = src[pos:m.start()]
            en_clean = _clean_en_piece(en_raw)
            if en_clean:
                assert_no_japanese_in_english(en_clean)
                parts.append({"lang": "en", "text": en_clean, "speak_text": en_clean})
        ja_raw = m.group(0).strip()
        # Preserve question/exclamation intonation inside Japanese span
        ja_speak = resolve_japanese_reading(ja_raw, readings_map)
        parts.append({"lang": "ja", "text": ja_raw, "speak_text": ja_speak})
        pos = m.end()

    if pos < len(src):
        en_raw = src[pos:]
        en_clean = _clean_en_piece(en_raw)
        if en_clean:
            assert_no_japanese_in_english(en_clean)
            parts.append({"lang": "en", "text": en_clean, "speak_text": en_clean})

    return parts


def expand_episode_segments(
    segments: list[dict[str, Any]],
    readings_map: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Expand any mixed-language segment inside episode.json into ordered pure-EN / pure-JA segments."""
    expanded: list[dict[str, Any]] = []
    for seg in segments:
        lang = seg.get("lang", "en")
        raw_speak = seg.get("speak_text") or seg.get("text") or ""
        if lang == "en" and contains_japanese(raw_speak):
            pieces = split_mixed_narration(raw_speak, default_lang="en", readings_map=readings_map)
            for idx, p in enumerate(pieces):
                sub_id = f"{seg['id']}_p{idx + 1}"
                is_last = idx == len(pieces) - 1
                expanded.append({
                    **seg,
                    "id": sub_id,
                    "parent_id": seg["id"],
                    "lang": p["lang"],
                    "text": p["text"],
                    "speak_text": p["speak_text"],
                    "pause_after": float(seg.get("pause_after", 0.3)) if is_last else 0.08,
                })
        elif lang == "ja":
            ja_speak = resolve_japanese_reading(raw_speak, readings_map)
            expanded.append({**seg, "speak_text": ja_speak})
        else:
            assert_no_japanese_in_english(raw_speak)
            expanded.append(dict(seg))
    return expanded


def scan_transcript_for_tts_artifacts(transcript: str) -> list[str]:
    """Return any forbidden TTS character-description phrases detected in a transcript."""
    hits: list[str] = []
    for pat in FORBIDDEN_EN_TTS_PATTERNS:
        m = pat.search(transcript or "")
        if m:
            hits.append(m.group(0))
    return hits
