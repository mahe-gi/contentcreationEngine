#!/usr/bin/env python3
"""Unified CLI for MochiTeaches daily automation operations."""

from __future__ import annotations

import argparse
import json
from datetime import timedelta
from pathlib import Path

from analytics_collector import collect_analytics, generate_weekly_report
from auto_daily_generator import check_gemini_cli_status, generate_daily_pack
from automation_core import (
    DEFAULT_ROOT,
    confirm_question_story_posted,
    load_automation_state,
    load_json_safe,
    now_ist,
    run_daily_backup,
    run_health_check,
    set_automation_paused,
    today_ist_iso,
)
from content_engine import cmd_approve, cmd_show_pending


def main() -> None:
    ap = argparse.ArgumentParser(description="MochiTeaches Unified Automation CLI")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("automation-status")
    sp_p = sub.add_parser("pause")
    sp_p.add_argument("--reason", default="Manual pause by user")
    sub.add_parser("resume")
    sub.add_parser("prepare-today")
    sub.add_parser("prepare-tomorrow")
    sub.add_parser("approve-today")
    sub.add_parser("show-pending")
    sub.add_parser("show-failures")
    sub.add_parser("weekly-report")
    sub.add_parser("collect-analytics")
    sp_q = sub.add_parser("confirm-story-question")
    sp_q.add_argument("--date", default=None)
    sub.add_parser("backup")
    sub.add_parser("health-check")

    args = ap.parse_args()
    root = Path(args.root).resolve()

    if args.cmd == "automation-status":
        st = load_automation_state(root)
        pub_log = load_json_safe(root / "publishing_log.json", {"slots": {}})
        out = {
            "today_ist": today_ist_iso(),
            "paused": st.get("paused"),
            "pause_reason": st.get("pause_reason"),
            "dashboard_url": f"http://127.0.0.1:{st.get('dashboard_port', 4788)}",
            "gemini_cli": check_gemini_cli_status(),
            "confirmed_published_count": sum(1 for v in pub_log.get("slots", {}).values() if v.get("status") == "published"),
            "last_backup_date": st.get("last_backup_date"),
            "last_analytics_at": st.get("last_analytics_at"),
            "last_health_check": st.get("last_health_check"),
        }
    elif args.cmd == "pause":
        out = set_automation_paused(root, True, args.reason)
    elif args.cmd == "resume":
        out = set_automation_paused(root, False)
    elif args.cmd == "prepare-today":
        out = generate_daily_pack(root, today_ist_iso())
    elif args.cmd == "prepare-tomorrow":
        tmr = (now_ist().date() + timedelta(days=1)).isoformat()
        out = generate_daily_pack(root, tmr)
    elif args.cmd == "approve-today":
        out = cmd_approve(root, today_ist_iso())
    elif args.cmd == "show-pending":
        out = cmd_show_pending(root)
    elif args.cmd == "show-failures":
        fp = root / "logs" / "failures.jsonl"
        items = []
        if fp.exists():
            for ln in fp.read_text(encoding="utf-8", errors="replace").splitlines()[-25:]:
                try:
                    items.append(json.loads(ln))
                except Exception:
                    continue
        out = {"count": len(items), "failures": items}
    elif args.cmd == "weekly-report":
        out = generate_weekly_report(root)
    elif args.cmd == "collect-analytics":
        out = collect_analytics(root)
    elif args.cmd == "confirm-story-question":
        out = confirm_question_story_posted(root, args.date or today_ist_iso())
    elif args.cmd == "backup":
        out = run_daily_backup(root, force=True)
    elif args.cmd == "health-check":
        out = run_health_check(root)
    else:
        raise ValueError(args.cmd)

    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
