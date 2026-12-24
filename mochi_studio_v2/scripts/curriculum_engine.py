#!/usr/bin/env python3
"""Beginner + JLPT N5 Long-Term Curriculum Engine, Validator & Creative Selector.

Enforces:
- Active levels only (`["foundation", "n5"]`; N4–N1 strictly locked until explicit approval)
- Duplicate objective_id check, missing prerequisite check, circular prerequisite DFS check
- Honest separation of `verified` vs `seeded_needs_verification` vs `published_taught`
- Never marks a published lesson as "mastered"
- Zero duplication of `character_curriculum.json` (192 Character entries referenced directly)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from automation_core import DEFAULT_ROOT, load_json_safe
from content_policy import get_active_levels

CURRICULUM_DIR = Path(__file__).resolve().parent.parent / "config" / "curriculum"
CHAR_CURRICULUM_PATH = Path(__file__).resolve().parent.parent / "config" / "character_curriculum.json"


def load_curriculum_bundle(curriculum_dir: Path = CURRICULUM_DIR) -> dict[str, Any]:
    idx_path = curriculum_dir / "curriculum_index.json"
    if not idx_path.is_file():
        raise FileNotFoundError(f"curriculum_index.json not found: {idx_path}")
    index = json.loads(idx_path.read_text(encoding="utf-8"))
    objectives: list[dict[str, Any]] = []
    for fname in index.get("files") or []:
        p = curriculum_dir / fname
        if not p.is_file():
            raise FileNotFoundError(f"Missing curriculum file: {p}")
        data = json.loads(p.read_text(encoding="utf-8"))
        for o in data.get("objectives") or []:
            o = dict(o)
            o["_source_file"] = fname
            objectives.append(o)
    return {"index": index, "objectives": objectives}


def validate_curriculum(curriculum_dir: Path = CURRICULUM_DIR) -> dict[str, Any]:
    """Validate ID uniqueness, prerequisites, cycles, levels, and status fields."""
    bundle = load_curriculum_bundle(curriculum_dir)
    objs = bundle["objectives"]
    errors: list[str] = []
    warnings: list[str] = []
    by_id: dict[str, dict[str, Any]] = {}
    for o in objs:
        oid = str(o.get("objective_id") or "").strip()
        if not oid:
            errors.append("Objective missing objective_id")
            continue
        if oid in by_id:
            errors.append(f"Duplicate objective_id: {oid}")
        by_id[oid] = o
        lv = str(o.get("level") or "").lower()
        if lv not in ("foundation", "n5", "n4", "n3", "n2", "n1"):
            errors.append(f"Invalid level '{lv}' on {oid}")
        if not o.get("japanese_topic"):
            errors.append(f"Missing japanese_topic on {oid}")

    # Missing prerequisites & DFS circularity check
    for oid, o in by_id.items():
        for pre in o.get("prerequisite_objective_ids") or []:
            if pre not in by_id:
                errors.append(f"Missing prerequisite '{pre}' referenced by {oid}")

    visiting: set[str] = set()
    visited: set[str] = set()

    def _dfs(nid: str) -> None:
        if nid in visiting:
            errors.append(f"Circular prerequisite detected involving {nid}")
            return
        if nid in visited or nid not in by_id:
            return
        visiting.add(nid)
        for pre in by_id[nid].get("prerequisite_objective_ids") or []:
            _dfs(pre)
        visiting.remove(nid)
        visited.add(nid)

    for oid in by_id:
        _dfs(oid)

    verified = sum(1 for o in objs if o.get("verification_status") == "verified")
    seeded = sum(1 for o in objs if o.get("verification_status") != "verified")
    return {
        "ok": len(errors) == 0,
        "total_objectives": len(objs),
        "verified_objectives": verified,
        "seeded_objectives": seeded,
        "errors": errors,
        "warnings": warnings,
    }


def compute_curriculum_coverage(root: Path, curriculum_dir: Path = CURRICULUM_DIR) -> dict[str, Any]:
    """Compute real live coverage strictly from confirmed published histories (never mastered!)."""
    bundle = load_curriculum_bundle(curriculum_dir)
    objs = bundle["objectives"]
    eh = load_json_safe(root / "episode_history.json", {"episodes": []})
    ch_hist = load_json_safe(root / "character_history.json", {"episodes": []})
    char_cur = load_json_safe(CHAR_CURRICULUM_PATH, {"counts": {"hiragana": 46, "katakana": 46, "kanji": 100}})

    pub_eps = {str(e.get("episode_number") or "").upper() for e in (eh.get("episodes") or []) if e.get("published_confirmed")}
    gen_eps = {str(e.get("episode_number") or "").upper() for e in (eh.get("episodes") or []) if e.get("episode_number") != "DEMO"}

    # Character script coverage strictly from confirmed published CHxxx
    pub_hira = sum(1 for e in (ch_hist.get("episodes") or []) if e.get("published_confirmed") and e.get("script_type") == "hiragana")
    pub_kata = sum(1 for e in (ch_hist.get("episodes") or []) if e.get("published_confirmed") and e.get("script_type") == "katakana")
    pub_kanji_ch = sum(1 for e in (ch_hist.get("episodes") or []) if e.get("published_confirmed") and e.get("script_type") == "kanji")
    gen_hira = sum(1 for e in (ch_hist.get("episodes") or []) if e.get("script_type") == "hiragana")
    gen_kata = sum(1 for e in (ch_hist.get("episodes") or []) if e.get("script_type") == "katakana")

    by_cat: dict[str, dict[str, int]] = {}
    verified_total = 0
    seeded_total = 0
    taught_total = 0
    reserved_total = 0

    for o in objs:
        cat = str(o.get("category") or "other")
        row = by_cat.setdefault(cat, {"total": 0, "verified": 0, "seeded": 0, "published_taught": 0, "generated_reserved": 0})
        row["total"] += 1
        if o.get("verification_status") == "verified":
            row["verified"] += 1
            verified_total += 1
        else:
            row["seeded"] += 1
            seeded_total += 1

        mapped_pub = {str(x).upper() for x in (o.get("published_episode_references") or [])}
        mapped_gen = {str(x).upper() for x in (o.get("generated_episode_references") or [])} | {str(x).upper() for x in (o.get("scheduled_episode_references") or [])}
        if mapped_pub & pub_eps:
            row["published_taught"] += 1
            taught_total += 1
        elif mapped_gen & gen_eps:
            row["generated_reserved"] += 1
            reserved_total += 1

    active_levels = get_active_levels(root)
    return {
        "active_levels": active_levels,
        "locked_future_levels": ["n4", "n3", "n2", "n1"],
        "n4_requires_approval": True,
        "disclaimer": bundle["index"].get("disclaimer"),
        "total_objectives": len(objs),
        "verified_objectives": verified_total,
        "seeded_objectives": seeded_total,
        "published_taught_objectives": taught_total,
        "generated_reserved_objectives": reserved_total,
        "characters": {
            "hiragana_published": pub_hira,
            "hiragana_generated": gen_hira,
            "hiragana_total": int((char_cur.get("counts") or {}).get("hiragana", 46)),
            "katakana_published": pub_kata,
            "katakana_generated": gen_kata,
            "katakana_total": int((char_cur.get("counts") or {}).get("katakana", 46)),
            "kanji_character_published": pub_kanji_ch,
            "kanji_total": int((char_cur.get("counts") or {}).get("kanji", 100)),
        },
        "by_category": by_cat,
        "category_balance_targets_pct": bundle["index"].get("category_balance_targets_pct") or {},
        "first_30_day_roadmap": bundle["index"].get("first_30_day_roadmap") or [],
    }


def _category_bucket(cat: str) -> str:
    c = str(cat or "").lower()
    if c in ("enrichment", "culture", "foundation"):
        return "expressions_facts_culture"
    if c in ("vocabulary", "conversation"):
        return "vocabulary_conversations"
    if c == "grammar":
        return "grammar_storytelling"
    if c == "kanji":
        return "kanji_stories"
    return "anime_quizzes_mistakes"


def select_next_n5_objective(
    root: Path,
    *,
    curriculum_dir: Path = CURRICULUM_DIR,
    exclude_ids: set[str] | None = None,
    require_verified: bool = True,
) -> dict[str, Any]:
    """Choose the best prerequisite-ready Beginner/N5 objective balancing entertainment & category mix.

    Never selects N4/N3/N2/N1 objectives. Never picks duplicates of already-generated/published objectives.
    """
    active_levels = set(get_active_levels(root))
    bundle = load_curriculum_bundle(curriculum_dir)
    eh = load_json_safe(root / "episode_history.json", {"episodes": []})
    pub_eps = {str(e.get("episode_number") or "").upper() for e in (eh.get("episodes") or []) if e.get("published_confirmed")}
    gen_eps = {str(e.get("episode_number") or "").upper() for e in (eh.get("episodes") or []) if e.get("episode_number") != "DEMO"}

    # Determine already taught/reserved objective IDs
    taught_ids: set[str] = set()
    reserved_ids: set[str] = set()
    recent_buckets: dict[str, int] = {k: 0 for k in (bundle["index"].get("category_balance_targets_pct") or {})}
    for o in bundle["objectives"]:
        oid = str(o["objective_id"])
        mp = {str(x).upper() for x in (o.get("published_episode_references") or [])}
        mg = {str(x).upper() for x in (o.get("generated_episode_references") or [])} | {str(x).upper() for x in (o.get("scheduled_episode_references") or [])}
        if mp & pub_eps:
            taught_ids.add(oid)
            bk = _category_bucket(o.get("category"))
            recent_buckets[bk] = recent_buckets.get(bk, 0) + 1
        elif mg & gen_eps:
            reserved_ids.add(oid)
            bk = _category_bucket(o.get("category"))
            recent_buckets[bk] = recent_buckets.get(bk, 0) + 1

    targets = bundle["index"].get("category_balance_targets_pct") or {}
    total_recent = max(1, sum(recent_buckets.values()))
    excl = exclude_ids or set()
    candidates: list[tuple[float, dict[str, Any]]] = []

    for o in bundle["objectives"]:
        oid = str(o["objective_id"])
        if oid in excl or oid in taught_ids or oid in reserved_ids:
            continue
        if str(o.get("level") or "").lower() not in active_levels:
            continue
        if o.get("category") == "revision":
            continue
        if require_verified and o.get("verification_status") != "verified":
            continue
        # Respect Kana bridge separately (handled by character_daily)
        if o.get("subcategory") == "kana_bridge":
            continue
        # Check prerequisites against taught + reserved foundation (allow progressive overlap)
        prereqs = [p for p in (o.get("prerequisite_objective_ids") or []) if p not in ("FND_001", "FND_012", "FND_013")]
        unmet = [p for p in prereqs if p not in taught_ids and p not in reserved_ids]
        # Score candidates: prefer unmet=0, underrepresented category bucket, lower difficulty, having an interesting angle!
        bk = _category_bucket(o.get("category"))
        tgt_pct = float(targets.get(bk, 15))
        cur_pct = (recent_buckets.get(bk, 0) / total_recent) * 100.0
        balance_bonus = max(-15.0, tgt_pct - cur_pct)
        angle_bonus = 8.0 if o.get("teaching_angle") else 0.0
        prereq_penalty = len(unmet) * 20.0
        diff_bonus = (3 - int(o.get("difficulty") or 1)) * 4.0
        score = balance_bonus + angle_bonus + diff_bonus - prereq_penalty
        candidates.append((score, o))

    if not candidates:
        raise RuntimeError("No eligible Beginner/N5 curriculum objective available without repeating or advancing to N4.")
    candidates.sort(key=lambda x: (-x[0], x[1]["objective_id"]))
    best = dict(candidates[0][1])
    best["_selection_score"] = round(candidates[0][0], 2)
    best["_category_bucket"] = _category_bucket(best.get("category"))
    return best


def main() -> None:
    ap = argparse.ArgumentParser(description="MochiTeaches Beginner + N5 Curriculum Engine")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("validate")
    sub.add_parser("coverage")
    sub.add_parser("next-objective")
    args = ap.parse_args()
    root = Path(args.root).resolve()
    if args.cmd == "validate":
        out = validate_curriculum()
    elif args.cmd == "coverage":
        out = compute_curriculum_coverage(root)
    elif args.cmd == "next-objective":
        out = select_next_n5_objective(root)
    else:
        raise ValueError(args.cmd)
    print(json.dumps(out, indent=2, ensure_ascii=False))
    if isinstance(out, dict) and out.get("ok") is False:
        sys.exit(1)


if __name__ == "__main__":
    main()
