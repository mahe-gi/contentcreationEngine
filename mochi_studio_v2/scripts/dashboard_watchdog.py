#!/usr/bin/env python3
"""Persistent localhost-only watchdog for MochiTeaches Approval Dashboard (127.0.0.1:4788).

Features:
- Cross-process lock prevents duplicate watchdogs or duplicate dashboard instances.
- Captures all stdout/stderr to logs/dashboard.log.
- Logs crashes & restarts to logs/dashboard_crashes.jsonl.
- Bounded exponential backoff: max 5 unexpected crashes within a rolling 10-minute window.
- Keeps dashboard strictly bound to 127.0.0.1:4788 (never public).
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from collections import deque
from pathlib import Path

from automation_core import DEFAULT_ROOT, LockBusyError, now_ist, notify, process_lock
from channel_config import get_dashboard_port

PORT = get_dashboard_port(DEFAULT_ROOT)
MAX_CRASHES_IN_WINDOW = 5
WINDOW_SECONDS = 600.0
BACKOFF_BASE = 2.0
BACKOFF_CAP = 30.0


def _port_listening(host: str = "127.0.0.1", port: int = PORT) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1.0)
        return s.connect_ex((host, port)) == 0


def _append_log(log_path: Path, line: str) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(f"[{now_ist().isoformat(timespec='seconds')}] {line}\n")


def _record_crash(root: Path, exit_code: int, retry_num: int, backoff_s: float) -> None:
    crash_file = root / "logs" / "dashboard_crashes.jsonl"
    crash_file.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "ts": now_ist().isoformat(timespec="seconds"),
        "exit_code": exit_code,
        "retry_num": retry_num,
        "backoff_seconds": backoff_s,
    }
    with crash_file.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")


def run_watchdog(root: Path = DEFAULT_ROOT, port: int = PORT) -> int:
    log_path = root / "logs" / "dashboard.log"
    dash_script = root / "mochi_studio_v2" / "scripts" / "approval_dashboard.py"
    py_exe = sys.executable

    if _port_listening("127.0.0.1", port):
        _append_log(log_path, f"Watchdog exiting cleanly: 127.0.0.1:{port} already listening.")
        return 0

    try:
        lock_cm = process_lock(root, "dashboard_watchdog", timeout_seconds=1.0, stale_seconds=120.0)
        lock_cm.__enter__()
    except LockBusyError:
        _append_log(log_path, "Watchdog exiting cleanly: another watchdog holds the lock.")
        return 0

    crash_times: deque[float] = deque()
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUNBUFFERED"] = "1"
    creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

    try:
        _append_log(log_path, f"Watchdog started (pid={os.getpid()}, python={py_exe}, target=127.0.0.1:{port}).")
        while True:
            if _port_listening("127.0.0.1", port):
                _append_log(log_path, f"Detected external listener on 127.0.0.1:{port}; standing down.")
                return 0

            with log_path.open("a", encoding="utf-8") as log_fh:
                log_fh.write(f"[{now_ist().isoformat(timespec='seconds')}] Launching approval_dashboard.py --port {port}\n")
                log_fh.flush()
                proc = subprocess.Popen(
                    [py_exe, str(dash_script), "--root", str(root), "--port", str(port)],
                    cwd=str(root),
                    env=env,
                    stdout=log_fh,
                    stderr=subprocess.STDOUT,
                    creationflags=creation_flags,
                )
                rc = proc.wait()

            now_m = time.monotonic()
            crash_times.append(now_m)
            while crash_times and (now_m - crash_times[0]) > WINDOW_SECONDS:
                crash_times.popleft()

            count = len(crash_times)
            backoff = min(BACKOFF_CAP, BACKOFF_BASE * (2 ** (count - 1)))
            _append_log(log_path, f"Dashboard exited unexpectedly with code {rc} (crash #{count} in 10m window).")
            _record_crash(root, rc, count, backoff)

            if count >= MAX_CRASHES_IN_WINDOW:
                msg = f"Dashboard crashed {count} times in 10 min (last exit={rc}). Stopped auto-restart; inspect logs/dashboard.log."
                _append_log(log_path, msg)
                notify(root, "dashboard_crash_limit", "MochiTeaches Dashboard Stopped", msg, level="CRITICAL", toast=True)
                return rc or 1

            _append_log(log_path, f"Restarting dashboard in {backoff:.0f}s...")
            time.sleep(backoff)
    finally:
        lock_cm.__exit__(None, None, None)


if __name__ == "__main__":
    raise SystemExit(run_watchdog())
