#!/usr/bin/env python3
"""Read-only Production Baseline Snapshot & Verification Tool for MochiTeaches.

Safely handles UTF-8 BOMs, distinguishes legitimate scheduled automation changes
from unexpected modifications, and returns exit code 0 (clean) or 1 (unexpected/missing).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

IST = timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata")
DEFAULT_ROOT = Path(__file__).resolve().parent.parent.parent

ROOT_STATE_FILES = (
    "episode_history.json",
    "carousel_history.json",
    "story_history.json",
    "analytics_history.json",
    "content_calendar.json",
    "revision_queue.json",
    "automation_state.json",
    "publishing_log.json",
    "character_history.json",
)

# Files that scheduled production tasks legitimately update during normal operation
LEGITIMATE_RUNTIME_FILES = {
    "analytics_history.json",
    "automation_state.json",
    "publishing_log.json",
    "content_calendar.json",
    "episode_history.json",
    "carousel_history.json",
    "story_history.json",
    "revision_queue.json",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json_bom(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def collect_snapshot(root: Path) -> dict[str, Any]:
    files: dict[str, dict[str, Any]] = {}
    for rel in ROOT_STATE_FILES:
        p = root / rel
        if p.is_file():
            files[rel] = {"sha256": sha256_file(p), "size": p.stat().st_size}

    # Include all daily_content manifests + key media
    dc = root / "daily_content"
    if dc.is_dir():
        for mf in sorted(dc.glob("*/manifest.json")):
            rel = mf.relative_to(root).as_posix()
            files[rel] = {"sha256": sha256_file(mf), "size": mf.stat().st_size}
            try:
                data = load_json_bom(mf)
            except Exception:
                continue
            for slot in (data.get("slots") or []):
                if not isinstance(slot, dict):
                    continue
                for media_key in ("media_path", "cover_path"):
                    mp = slot.get(media_key)
                    if isinstance(mp, str) and mp:
                        p = Path(mp) if Path(mp).is_absolute() else (root / mp)
                        if p.is_file():
                            r = p.relative_to(root).as_posix()
                            files[r] = {"sha256": sha256_file(p), "size": p.stat().st_size}
                for slide in (slot.get("slides") or []):
                    if isinstance(slide, str) and slide:
                        p = Path(slide) if Path(slide).is_absolute() else (root / slide)
                        if p.is_file():
                            r = p.relative_to(root).as_posix()
                            files[r] = {"sha256": sha256_file(p), "size": p.stat().st_size}

    ep_hist = load_json_bom(root / "episode_history.json") if (root / "episode_history.json").is_file() else {}
    ch_hist = load_json_bom(root / "character_history.json") if (root / "character_history.json").is_file() else {}
    auto_st = load_json_bom(root / "automation_state.json") if (root / "automation_state.json").is_file() else {}

    # Check scheduled tasks read-only
    tasks = []
    try:
        ps = (
            "Get-ScheduledTask -TaskName 'MochiTeaches_*' | "
            "ForEach-Object { $i=Get-ScheduledTaskInfo $_.TaskName; "
            "[PSCustomObject]@{TaskName=$_.TaskName;State=[string]$_.State;"
            "LastRun=$i.LastRunTime.ToString('s');LastResult=$i.LastTaskResult} } | "
            "ConvertTo-Json -Compress"
        )
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20, check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            raw = json.loads(proc.stdout)
            tasks = raw if isinstance(raw, list) else [raw]
    except Exception as exc:
        tasks = [{"error": str(exc)}]

    # Check local dashboard health read-only
    dash_http = None
    try:
        with urllib.request.urlopen("http://127.0.0.1:4788/api/state", timeout=4) as resp:
            dash_http = resp.status
    except Exception as exc:
        dash_http = f"error:{exc}"

    locks = [p.name for p in (root / "logs" / "locks").glob("*.lock")] if (root / "logs" / "locks").is_dir() else []

    return {
        "schema_version": "1.0",
        "captured_at_ist": datetime.now(IST).isoformat(timespec="seconds"),
        "root": str(root),
        "counters": {
            "next_episode_number": ep_hist.get("next_episode_number"),
            "next_character_number": ch_hist.get("next_character_number"),
            "character_series_enabled": bool((auto_st.get("character_series") or {}).get("enabled", False)),
            "character_episodes_count": len(ch_hist.get("episodes") or []),
            "publishing_paused": bool(auto_st.get("paused", False)),
            "generation_paused": bool((auto_st.get("buffer") or {}).get("generation_paused", False)),
        },
        "dashboard_http": dash_http,
        "active_locks": locks,
        "scheduled_tasks_count": len([t for t in tasks if "TaskName" in t]),
        "scheduled_tasks": tasks,
        "files": files,
    }


def compare_snapshots(
    baseline: dict[str, Any],
    current: dict[str, Any],
    *,
    expected_changed: set[str] | None = None,
    allow_runtime_changes: bool = True,
) -> dict[str, Any]:
    expected = expected_changed or set()
    b_files = baseline.get("files") or {}
    c_files = current.get("files") or {}

    unchanged: list[str] = []
    expected_changes: list[dict[str, str]] = []
    legitimate_runtime: list[dict[str, str]] = []
    unexpected_changes: list[dict[str, str]] = []
    missing: list[str] = []

    for rel, meta in sorted(b_files.items()):
        old_h = meta["sha256"]
        if rel not in c_files:
            missing.append(rel)
            continue
        new_h = c_files[rel]["sha256"]
        if old_h == new_h:
            unchanged.append(rel)
        elif rel in expected:
            expected_changes.append({"file": rel, "old": old_h[:12], "new": new_h[:12], "reason": "explicitly expected"})
        elif allow_runtime_changes and (rel in LEGITIMATE_RUNTIME_FILES or rel.startswith("daily_content/")):
            reason = (
                "root state file updated by scheduled automation or approval"
                if rel in LEGITIMATE_RUNTIME_FILES
                else "manifest updated by scheduled publish/approval"
            )
            legitimate_runtime.append({"file": rel, "old": old_h[:12], "new": new_h[:12], "reason": reason})
        else:
            unexpected_changes.append({"file": rel, "old": old_h[:12], "new": new_h[:12], "reason": "unexplained drift"})

    # Check hard safety invariants
    counter_issues = []
    bc = baseline.get("counters") or {}
    cc = current.get("counters") or {}
    if cc.get("character_series_enabled"):
        counter_issues.append("character_series_enabled flipped to true!")
    if bc.get("next_character_number") != cc.get("next_character_number"):
        counter_issues.append(f"next_character_number changed: {bc.get('next_character_number')} -> {cc.get('next_character_number')}")
    if bc.get("character_episodes_count") != cc.get("character_episodes_count"):
        counter_issues.append(f"character_episodes_count changed: {bc.get('character_episodes_count')} -> {cc.get('character_episodes_count')}")
    task_names_base = sorted(t["TaskName"] for t in (baseline.get("scheduled_tasks") or []) if "TaskName" in t)
    task_names_cur = sorted(t["TaskName"] for t in (current.get("scheduled_tasks") or []) if "TaskName" in t)
    if task_names_base != task_names_cur:
        counter_issues.append(f"Scheduled task list changed: {set(task_names_cur) ^ set(task_names_base)}")

    ok = len(missing) == 0 and len(unexpected_changes) == 0 and len(counter_issues) == 0
    return {
        "ok": ok,
        "compared_at_ist": current["captured_at_ist"],
        "baseline_at_ist": baseline.get("captured_at_ist"),
        "total_baseline_files": len(b_files),
        "unchanged_count": len(unchanged),
        "expected_changes": expected_changes,
        "legitimate_runtime_changes": legitimate_runtime,
        "unexpected_changes": unexpected_changes,
        "missing_files": missing,
        "counter_issues": counter_issues,
        "counters_now": cc,
        "dashboard_http": current.get("dashboard_http"),
        "scheduled_tasks_count": current.get("scheduled_tasks_count"),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Read-only MochiTeaches production baseline tool")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--snapshot", default=None, help="Write JSON snapshot to path")
    ap.add_argument("--verify", default=None, help="Compare current state against baseline snapshot JSON")
    ap.add_argument("--expect-changed", action="append", default=[], help="Relative file expected to change")
    ap.add_argument("--strict", action="store_true", help="Treat runtime/manifest changes as unexpected")
    args = ap.parse_args()
    root = Path(args.root).resolve()

    snap = collect_snapshot(root)
    if args.snapshot:
        out_p = Path(args.snapshot)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(snap, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(json.dumps({
            "ok": True,
            "action": "snapshot_saved",
            "path": str(out_p),
            "files_hashed": len(snap["files"]),
            "scheduled_tasks_count": snap["scheduled_tasks_count"],
            "dashboard_http": snap["dashboard_http"],
            "counters": snap["counters"],
        }, indent=2, ensure_ascii=False))
        return

    if args.verify:
        base = load_json_bom(Path(args.verify))
        report = compare_snapshots(
            base, snap,
            expected_changed={x.replace("\\", "/") for x in args.expect_changed},
            allow_runtime_changes=not args.strict,
        )
        print(json.dumps(report, indent=2, ensure_ascii=False))
        raise SystemExit(0 if report["ok"] else 1)

    print(json.dumps({
        "ok": True,
        "files_hashed": len(snap["files"]),
        "scheduled_tasks_count": snap["scheduled_tasks_count"],
        "dashboard_http": snap["dashboard_http"],
        "counters": snap["counters"],
        "active_locks": snap["active_locks"],
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
