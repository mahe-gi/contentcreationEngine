#!/usr/bin/env python3
"""Single Authoritative Content & Curriculum Policy for MochiTeaches Studio V3.

Controls:
- Active curriculum levels (`["foundation", "n5"]`; N4–N1 strictly locked)
- Daily Reel schedule (10:30 Character Reel + 19:30 Interesting Japanese Reel)
- Weekend-only revision Carousels (Saturday: character_revision, Sunday: beginner_n5_quiz)
- Disabled future Stories (`question_stories.enabled=false`, `answer_stories.enabled=false`)
- Rolling 7-day Reel buffer settings
- Safe transition marking held legacy items WITHOUT deleting files or erasing approval history
"""

from __future__ import annotations

import copy
from datetime import date, datetime
from pathlib import Path
from typing import Any

from automation_core import (
    atomic_write_json,
    load_automation_state,
    load_json_safe,
    log_event,
    now_ist,
    process_lock,
    state_path,
)

DEFAULT_EFFECTIVE_DATE = "2026-12-25"
LOCKED_FUTURE_LEVELS = ("n4", "n3", "n2", "n1")

DEFAULT_CONTENT_POLICY: dict[str, Any] = {
    "schema_version": "1.0",
    "active_curriculum": {
        "levels": ["foundation", "n5"],
        "future_level_activation_requires_approval": True,
        "activation_phrase_for_n4": "ACTIVATE N4 CURRICULUM",
    },
    "content_strategy": {
        "effective_date": DEFAULT_EFFECTIVE_DATE,
        "timezone": "Asia/Kolkata",
        "character_reels": {
            "enabled": True,
            "frequency": "daily",
            "time_ist": "10:30",
            "slot_id": "05_Character_Reel_1030",
        },
        "regular_reels": {
            "enabled": True,
            "frequency": "daily",
            "time_ist": "19:30",
            "slot_id": "03_Reel_1930",
            "style": "educational_entertainment",
        },
        "carousels": {
            "enabled": True,
            "weekdays": ["Saturday", "Sunday"],
            "time_ist": "13:00",
            "slot_id": "02_Carousel_1300",
            "saturday_type": "character_revision",
            "sunday_type": "beginner_n5_quiz",
        },
        "question_stories": {
            "enabled": False,
            "slot_id": "01_Story_0900",
        },
        "answer_stories": {
            "enabled": False,
            "slot_id": "04_Story_2100",
        },
        "buffer": {
            "rolling_enabled": True,
            "target_days": 7,
        },
    },
}


def get_content_policy(root: Path) -> dict[str, Any]:
    """Return active content policy from automation_state.json merged with safe defaults."""
    st = load_automation_state(root)
    raw = st.get("content_policy")
    pol = copy.deepcopy(DEFAULT_CONTENT_POLICY)
    if not isinstance(raw, dict):
        # Policy not yet persisted — treat as not-yet-effective for legacy compatibility
        pol["content_strategy"]["effective_date"] = None
        pol["active_policy_persisted"] = False
        return pol
    pol["active_policy_persisted"] = True
    if isinstance(raw.get("active_curriculum"), dict):
        pol["active_curriculum"].update(raw["active_curriculum"])
    if isinstance(raw.get("content_strategy"), dict):
        for k, v in raw["content_strategy"].items():
            if isinstance(v, dict) and isinstance(pol["content_strategy"].get(k), dict):
                pol["content_strategy"][k].update(v)
            else:
                pol["content_strategy"][k] = v
    return pol


def get_active_levels(root: Path) -> list[str]:
    pol = get_content_policy(root)
    levels = [str(x).lower() for x in (pol["active_curriculum"].get("levels") or ["foundation", "n5"])]
    return [lv for lv in levels if lv in ("foundation", "n5")] or ["foundation", "n5"]


def is_policy_effective(root: Path, date_str: str) -> bool:
    pol = get_content_policy(root)
    eff = pol["content_strategy"].get("effective_date")
    if not eff or not date_str:
        return False
    return str(date_str)[:10] >= str(eff)[:10]


def weekday_name(date_str: str) -> str:
    d = date.fromisoformat(str(date_str)[:10])
    return d.strftime("%A")


def expected_carousel_type_for_date(root: Path, date_str: str) -> str | None:
    """Return 'character_revision' (Sat), 'beginner_n5_quiz' (Sun), or None (Mon–Fri)."""
    pol = get_content_policy(root)
    car = pol["content_strategy"].get("carousels") or {}
    if not car.get("enabled"):
        return None
    wd = weekday_name(date_str)
    allowed = {str(x) for x in (car.get("weekdays") or [])}
    if wd not in allowed:
        return None
    if wd == "Saturday":
        return str(car.get("saturday_type") or "character_revision")
    if wd == "Sunday":
        return str(car.get("sunday_type") or "beginner_n5_quiz")
    return "weekly_revision"


def is_slot_enabled_by_policy(
    root: Path,
    date_str: str,
    slot_id: str,
    content_type: str | None = None,
    *,
    is_weekly_revision: bool = False,
) -> tuple[bool, str | None]:
    """Server-side policy gate checked by publisher, Publish Now, buffer, and approval."""
    if not is_policy_effective(root, date_str):
        return True, None
    pol = get_content_policy(root)
    cs = pol["content_strategy"]

    if slot_id == "01_Story_0900":
        if not bool((cs.get("question_stories") or {}).get("enabled", False)):
            return False, "Question Stories disabled by active content policy (effective " + str(cs.get("effective_date")) + ")."
        return True, None
    if slot_id == "04_Story_2100":
        if not bool((cs.get("answer_stories") or {}).get("enabled", False)):
            return False, "Answer Stories disabled by active content policy (effective " + str(cs.get("effective_date")) + ")."
        return True, None
    if slot_id == "05_Character_Reel_1030":
        if not bool((cs.get("character_reels") or {}).get("enabled", True)):
            return False, "Character Reels disabled by active content policy."
        return True, None
    if slot_id == "03_Reel_1930" or (content_type == "reel" and slot_id != "05_Character_Reel_1030"):
        if not bool((cs.get("regular_reels") or {}).get("enabled", True)):
            return False, "Regular Reels disabled by active content policy."
        return True, None
    if slot_id == "02_Carousel_1300" or content_type == "carousel":
        exp_t = expected_carousel_type_for_date(root, date_str)
        if exp_t is None:
            return False, f"Weekday Carousel held by policy — Carousels publish only on Saturday & Sunday ({weekday_name(date_str)} skipped)."
        if not is_weekly_revision:
            return False, f"Legacy daily Carousel held by policy — replaced by weekly '{exp_t}' revision Carousel on {weekday_name(date_str)}."
        return True, None
    return True, None


def expected_weekly_slots_for_date(root: Path, date_str: str) -> list[str]:
    """Return expected active slot IDs for a date under the active policy."""
    if not is_policy_effective(root, date_str):
        return ["01_Story_0900", "02_Carousel_1300", "03_Reel_1930", "04_Story_2100"]
    cs = get_content_policy(root)["content_strategy"]
    slots: list[str] = []
    if (cs.get("question_stories") or {}).get("enabled"):
        slots.append("01_Story_0900")
    if (cs.get("character_reels") or {}).get("enabled"):
        slots.append("05_Character_Reel_1030")
    if expected_carousel_type_for_date(root, date_str) is not None:
        slots.append("02_Carousel_1300")
    if (cs.get("regular_reels") or {}).get("enabled"):
        slots.append("03_Reel_1930")
    if (cs.get("answer_stories") or {}).get("enabled"):
        slots.append("04_Story_2100")
    return slots


def apply_policy_cutover(
    root: Path,
    *,
    effective_date: str = DEFAULT_EFFECTIVE_DATE,
    policy_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Persist authoritative policy & safely HOLD future legacy Stories/Carousels (zero deletions!).

    Preserves:
    - All existing media files on disk
    - All existing approval_status & publishing_status history
    - All dates < effective_date (e.g., today 2026-12-24 stays untouched!)
    - All Regular Reels (19:30) and Character Reels (10:30)
    """
    pol = copy.deepcopy(policy_override or DEFAULT_CONTENT_POLICY)
    pol["content_strategy"]["effective_date"] = effective_date
    ts = now_ist().isoformat(timespec="seconds")
    pol["activated_at_ist"] = ts

    with process_lock(root, "automation_state"):
        st = load_automation_state(root)
        st["content_policy"] = pol
        buf = dict(st.get("buffer") or {})
        buf["enabled"] = bool(pol["content_strategy"]["buffer"].get("rolling_enabled", True))
        buf["target_days"] = int(pol["content_strategy"]["buffer"].get("target_days", 7))
        st["buffer"] = buf
        st["last_updated"] = ts
        atomic_write_json(state_path(root), st, stamp_updated=False)

    # Mark held legacy slots >= effective_date WITHOUT erasing approval_status or files!
    held_report: list[dict[str, Any]] = []
    preserved_reels: list[dict[str, Any]] = []
    daily = root / "daily_content"
    if daily.is_dir():
        for mp in sorted(daily.glob("*/manifest.json")):
            pack_id = mp.parent.name
            with process_lock(root, f"manifest_{pack_id}"):
                mf = load_json_safe(mp)
                sd = str(mf.get("scheduled_date") or mf.get("date") or pack_id)[:10]
                if len(sd) != 10 or sd < effective_date:
                    continue
                is_weekly = bool(mf.get("is_weekly_revision") or str(mf.get("series_id") or "") == "weekly_revision")
                changed = False
                for s in mf.get("slots") or []:
                    sid = str(s.get("slot_id") or "")
                    ctype = str(s.get("content_type") or "")
                    if s.get("published_confirmed"):
                        continue
                    ok, reason = is_slot_enabled_by_policy(root, sd, sid, ctype, is_weekly_revision=is_weekly)
                    if not ok:
                        if not s.get("held_by_policy"):
                            s["held_by_policy"] = True
                            s["held_reason"] = reason
                            s["held_at_ist"] = ts
                            s["previous_approval_status"] = s.get("approval_status")
                            changed = True
                        held_report.append({
                            "date": sd,
                            "pack_id": pack_id,
                            "slot_id": sid,
                            "content_type": ctype,
                            "preserved_approval": s.get("approval_status"),
                            "reason": reason,
                        })
                    else:
                        if ctype == "reel":
                            preserved_reels.append({
                                "date": sd,
                                "pack_id": pack_id,
                                "slot_id": sid,
                                "episode_id": s.get("episode_id"),
                                "approval_status": s.get("approval_status"),
                            })
                if changed:
                    atomic_write_json(mp, mf, stamp_updated=False)

    report = {
        "ok": True,
        "effective_date": effective_date,
        "applied_at_ist": ts,
        "held_count": len(held_report),
        "preserved_reel_count": len(preserved_reels),
        "held_slots": held_report,
        "preserved_reels": preserved_reels,
    }
    log_event(root, "content_policy_cutover", f"Policy effective {effective_date}: held={len(held_report)} legacy slots, preserved={len(preserved_reels)} Reels.")
    return report
