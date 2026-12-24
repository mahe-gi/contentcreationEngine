#!/usr/bin/env python3
"""Shared reliability, locking, atomic JSON, backup, health-check, and Windows
notification primitives for MochiTeaches daily automation (stdlib only)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterator, TypeVar

DEFAULT_ROOT = Path(__file__).resolve().parent.parent.parent
IST = timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata")
MIN_DISK_FREE_GB = 5.0
BACKUP_KEEP_DAYS = 14
BACKUP_FILES = [
    "episode_history.json",
    "carousel_history.json",
    "story_history.json",
    "content_calendar.json",
    "revision_queue.json",
    "analytics_history.json",
    "publishing_log.json",
    "automation_state.json",
]

T = TypeVar("T")

SECRET_PATTERNS = [
    re.compile(r"(EAA[A-Za-z0-9_-]{16,})"),
    re.compile(r"(IG[A-Za-z0-9_-]{24,})"),
    re.compile(r"(access_token=)[^&\s\"']+"),
    re.compile(r"(OAuth\s+)[^\s\"']+"),
    re.compile(r"(client_secret=)[^&\s\"']+"),
]


def now_ist() -> datetime:
    return datetime.now(IST)


def today_ist_iso() -> str:
    return now_ist().date().isoformat()


def redact_text(text: str, extra_secrets: list[str] | None = None) -> str:
    out = str(text or "")
    for s in extra_secrets or []:
        if s and len(s) >= 8:
            out = out.replace(s, "[REDACTED]")
    for pat in SECRET_PATTERNS:
        if pat.groups == 1:
            out = pat.sub(r"\1[REDACTED]" if "=" in pat.pattern or "OAuth" in pat.pattern else "[REDACTED]", out)
        else:
            out = pat.sub("[REDACTED]", out)
    return out


# ---------------------------------------------------------------------------
# Atomic JSON I/O
# ---------------------------------------------------------------------------
def load_json_safe(path: Path, default: dict[str, Any] | None = None) -> dict[str, Any]:
    if not path.exists():
        return dict(default) if default is not None else {}
    return json.loads(path.read_text(encoding="utf-8-sig"))


def restore_json_from_backup(root: Path, filename: str) -> dict[str, Any]:
    """Find newest valid backup copy of `filename` in backups/YYYY-MM-DD/ and restore atomically."""
    backups_root = root / "backups"
    if not backups_root.is_dir():
        return {"restored": False, "reason": "No backups directory exists."}
    date_dirs = sorted(
        (d for d in backups_root.iterdir() if d.is_dir()),
        key=lambda d: d.name,
        reverse=True,
    )
    for d in date_dirs:
        cand = d / filename
        if not cand.is_file():
            continue
        try:
            data = json.loads(cand.read_text(encoding="utf-8-sig"))
            if not isinstance(data, dict):
                continue
        except Exception:
            continue
        target = root / filename
        atomic_write_json(target, data, stamp_updated=False)
        log_event(root, "json_restored_from_backup", f"Restored {filename} from backups/{d.name}/{filename}", level="WARNING")
        return {"restored": True, "backup_date": d.name, "file": filename, "data": data}
    return {"restored": False, "reason": f"No valid backup found for {filename}."}


def load_json_with_recovery(path: Path, root: Path, default: dict[str, Any] | None = None) -> dict[str, Any]:
    """Load JSON normally; if corrupted, preserve bad copy and recover from newest valid backup."""
    if not path.exists():
        return dict(default) if default is not None else {}
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        stamp = now_ist().strftime("%Y%m%d_%H%M%S")
        bad_copy = path.with_name(f"{path.name}.corrupt_{stamp}")
        try:
            shutil.copy2(path, bad_copy)
        except Exception:
            pass
        rec = restore_json_from_backup(root, path.name)
        if rec.get("restored"):
            notify(
                root,
                "json_recovered_from_backup",
                f"Recovered {path.name}",
                f"Corrupted JSON saved to {bad_copy.name}; restored from backups/{rec['backup_date']}.",
                level="WARNING",
                toast=True,
            )
            return rec["data"]
        notify(
            root,
            "json_corrupt_unrecoverable",
            f"Corrupted JSON: {path.name}",
            f"JSON error: {exc}. No valid backup found.",
            level="CRITICAL",
            toast=True,
        )
        raise


def atomic_write_json(path: Path, data: dict[str, Any], *, stamp_updated: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = dict(data)
    if stamp_updated:
        payload["last_updated"] = now_ist().isoformat(timespec="seconds")
    raw = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(raw)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


# ---------------------------------------------------------------------------
# Cross-process File Lock (safe stale-lock recovery)
# ---------------------------------------------------------------------------
def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            proc = subprocess.run(
                ["tasklist", "/FI", f"PID eq {pid}", "/NH"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=5,
                check=False,
            )
            return str(pid) in (proc.stdout or "")
        except Exception:
            return True
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


class LockBusyError(RuntimeError):
    pass


@contextmanager
def process_lock(
    root: Path,
    name: str,
    *,
    timeout_seconds: float = 15.0,
    stale_seconds: float = 900.0,
) -> Iterator[Path]:
    lock_dir = root / "logs" / "locks"
    lock_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^a-zA-Z0-9_.-]+", "_", name)
    lock_path = lock_dir / f"{safe_name}.lock"
    deadline = time.time() + timeout_seconds
    fd: int | None = None

    while fd is None:
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            meta = {"pid": os.getpid(), "name": name, "acquired_at": now_ist().isoformat(timespec="seconds")}
            os.write(fd, json.dumps(meta).encode("utf-8"))
            os.close(fd)
            fd = -1
            break
        except FileExistsError:
            try:
                raw = json.loads(lock_path.read_text(encoding="utf-8"))
                holder_pid = int(raw.get("pid", 0))
                age = time.time() - lock_path.stat().st_mtime
                if age > stale_seconds or (holder_pid and not _pid_alive(holder_pid)):
                    lock_path.unlink(missing_ok=True)
                    continue
            except Exception:
                if lock_path.exists() and (time.time() - lock_path.stat().st_mtime) > stale_seconds:
                    lock_path.unlink(missing_ok=True)
                    continue
            if time.time() >= deadline:
                raise LockBusyError(f"Lock '{name}' is held by another active process ({lock_path}).")
            time.sleep(0.25)

    try:
        yield lock_path
    finally:
        lock_path.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Structured Redacted Logging & Notifications
# ---------------------------------------------------------------------------
def log_event(
    root: Path,
    event_type: str,
    message: str,
    *,
    level: str = "INFO",
    details: dict[str, Any] | None = None,
    extra_secrets: list[str] | None = None,
) -> dict[str, Any]:
    log_dir = root / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    entry = {
        "ts": now_ist().isoformat(timespec="seconds"),
        "level": level.upper(),
        "event": event_type,
        "message": redact_text(message, extra_secrets),
        "details": json.loads(redact_text(json.dumps(details or {}, ensure_ascii=False), extra_secrets)),
    }
    day_file = log_dir / f"automation_{today_ist_iso()}.jsonl"
    with day_file.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    if level.upper() in ("ERROR", "CRITICAL", "WARNING"):
        fail_file = log_dir / "failures.jsonl"
        with fail_file.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def send_windows_toast(title: str, body: str) -> bool:
    """Show a native Windows 10/11 toast notification via WinRT PowerShell (zero installs)."""
    if os.name != "nt":
        return False
    safe_title = title.replace("'", "''").replace("\n", " ")[:120]
    safe_body = body.replace("'", "''").replace("\n", " ")[:220]
    ps_script = (
        "$ErrorActionPreference='SilentlyContinue';"
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;"
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null;"
        f"$t='{safe_title}'; $b='{safe_body}';"
        "$xml = New-Object Windows.Data.Xml.Dom.XmlDocument;"
        "$xml.LoadXml('<toast><visual><binding template=\"ToastGeneric\"><text>' + [Security.SecurityElement]::Escape($t) + '</text><text>' + [Security.SecurityElement]::Escape($b) + '</text></binding></visual></toast>');"
        "$toast = [Windows.UI.Notifications.ToastNotification]::new($xml);"
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('MochiTeaches').Show($toast)"
    )
    try:
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", ps_script],
            capture_output=True,
            timeout=10,
            check=False,
        )
        return proc.returncode == 0
    except Exception:
        return False


def notify(
    root: Path,
    event_type: str,
    title: str,
    body: str,
    *,
    level: str = "INFO",
    details: dict[str, Any] | None = None,
    toast: bool = True,
) -> dict[str, Any]:
    toast_sent = send_windows_toast(title, body) if toast else False
    notif_file = root / "logs" / "notifications.jsonl"
    notif_file.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "ts": now_ist().isoformat(timespec="seconds"),
        "event": event_type,
        "level": level.upper(),
        "title": redact_text(title),
        "body": redact_text(body),
        "toast_sent": toast_sent,
        "details": details or {},
    }
    with notif_file.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    log_event(root, event_type, f"{title} — {body}", level=level, details=details)
    return record


# ---------------------------------------------------------------------------
# Emergency Pause / Resume State
# ---------------------------------------------------------------------------
def state_path(root: Path) -> Path:
    return root / "automation_state.json"


def load_automation_state(root: Path) -> dict[str, Any]:
    default = {
        "brand": "MochiTeaches",
        "timezone": "Asia/Kolkata",
        "paused": False,
        "paused_at": None,
        "pause_reason": None,
        "dashboard_port": __import__("channel_config").get_dashboard_port(root),
        "last_backup_date": None,
        "last_health_check": None,
        "token_warning": None,
        "last_generation_date": None,
        "last_analytics_at": None,
    }
    st = load_json_safe(state_path(root), default)
    for k, v in default.items():
        st.setdefault(k, v)
    return st


def is_automation_paused(root: Path) -> bool:
    return bool(load_automation_state(root).get("paused"))


def set_automation_paused(root: Path, paused: bool, reason: str | None = None) -> dict[str, Any]:
    st = load_automation_state(root)
    st["paused"] = bool(paused)
    st["paused_at"] = now_ist().isoformat(timespec="seconds") if paused else None
    st["pause_reason"] = reason if paused else None
    atomic_write_json(state_path(root), st)
    log_event(root, "automation_paused" if paused else "automation_resumed", reason or ("Paused" if paused else "Resumed"))
    return st


# ---------------------------------------------------------------------------
# Daily Backups, Temp Cleanup & Health Checks
# ---------------------------------------------------------------------------
def run_daily_backup(root: Path, *, force: bool = False) -> dict[str, Any]:
    today = today_ist_iso()
    b_dir = root / "backups" / today
    if b_dir.exists() and not force:
        return {"skipped": True, "date": today, "backup_dir": str(b_dir)}
    b_dir.mkdir(parents=True, exist_ok=True)
    copied: list[str] = []
    for name in BACKUP_FILES:
        src = root / name
        if src.is_file():
            shutil.copy2(src, b_dir / name)
            copied.append(name)
    # Also snapshot active daily manifests (not heavy videos!)
    daily_dir = root / "daily_content"
    if daily_dir.is_dir():
        for mf in daily_dir.glob("*/manifest.json"):
            dst_mf = b_dir / "manifests" / f"{mf.parent.name}_manifest.json"
            dst_mf.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(mf, dst_mf)
            copied.append(f"manifests/{mf.parent.name}_manifest.json")

    # Prune old backups > BACKUP_KEEP_DAYS
    cutoff = now_ist().date() - timedelta(days=BACKUP_KEEP_DAYS)
    pruned: list[str] = []
    backups_root = root / "backups"
    if backups_root.is_dir():
        for d in backups_root.iterdir():
            if not d.is_dir():
                continue
            try:
                dd = datetime.strptime(d.name, "%Y-%m-%d").date()
                if dd < cutoff:
                    shutil.rmtree(d, ignore_errors=True)
                    pruned.append(d.name)
            except ValueError:
                continue

    st = load_automation_state(root)
    st["last_backup_date"] = today
    atomic_write_json(state_path(root), st)
    log_event(root, "backup_completed", f"Backed up {len(copied)} files to backups/{today}", details={"pruned": pruned})
    return {"skipped": False, "date": today, "backup_dir": str(b_dir), "files_copied": len(copied), "pruned": pruned}


def cleanup_temp_staging(max_age_minutes: int = 30) -> int:
    tmp_root = Path(tempfile.gettempdir())
    removed = 0
    cutoff = time.time() - (max_age_minutes * 60)
    for pat in ("mochi_ig_stage_*", "mochi_car_preflight_*"):
        for d in tmp_root.glob(pat):
            try:
                if d.is_dir() and d.stat().st_mtime < cutoff:
                    shutil.rmtree(d, ignore_errors=True)
                    removed += 1
            except Exception:
                continue
    return removed


def retry_backoff(
    fn: Callable[[], T],
    *,
    attempts: int = 3,
    base_delay: float = 1.0,
    retry_if: Callable[[Exception], bool] | None = None,
) -> T:
    """Bounded exponential backoff strictly for safe read-only or idempotent ops."""
    last_exc: Exception | None = None
    for i in range(attempts):
        try:
            return fn()
        except Exception as exc:
            last_exc = exc
            if i == attempts - 1 or (retry_if is not None and not retry_if(exc)):
                raise
            time.sleep(base_delay * (2 ** i))
    assert last_exc is not None
    raise last_exc


def run_health_check(root: Path, *, env_path: Path | None = None) -> dict[str, Any]:
    usage = shutil.disk_usage(root)
    free_gb = round(usage.free / (1024 ** 3), 2)
    disk_ok = free_gb >= MIN_DISK_FREE_GB
    chrome_ok = any(
        Path(p).exists()
        for p in (
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        )
    )
    cf_found = shutil.which("cloudflared") or (
        str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "cloudflared" / "cloudflared.exe")
        if (Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "cloudflared" / "cloudflared.exe").exists()
        else None
    )
    ffmpeg_found = shutil.which("ffmpeg") or (
        str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "ffmpeg" / "bin" / "ffmpeg.exe")
        if (Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "ffmpeg" / "bin" / "ffmpeg.exe").exists()
        else None
    )
    gemini_found = shutil.which("gemini")
    ep = env_path or (root / ".env.instagram")
    cleaned = cleanup_temp_staging()
    result = {
        "checked_at": now_ist().isoformat(timespec="seconds"),
        "disk_free_gb": free_gb,
        "disk_ok": disk_ok,
        "chrome_ok": chrome_ok,
        "cloudflared_ok": bool(cf_found),
        "ffmpeg_ok": bool(ffmpeg_found),
        "gemini_cli_available": bool(gemini_found),
        "env_instagram_present": ep.is_file(),
        "stale_temp_dirs_cleaned": cleaned,
        "paused": is_automation_paused(root),
        "ok": disk_ok and chrome_ok and bool(ffmpeg_found) and ep.is_file(),
    }
    st = load_automation_state(root)
    st["last_health_check"] = result
    atomic_write_json(state_path(root), st)
    if not disk_ok:
        notify(root, "low_disk_space", "MochiTeaches Low Disk Space", f"Only {free_gb} GB free on C:.", level="WARNING")
    return result


# ---------------------------------------------------------------------------
# Manual Interactive Story Confirmation Helper
# ---------------------------------------------------------------------------
def is_question_story_confirmed(root: Path, pack_date: str, question_slot_id: str = "01_Story_0900") -> bool:
    mf_path = root / "daily_content" / pack_date / "manifest.json"
    if not mf_path.exists():
        return False
    mf = load_json_safe(mf_path)
    q_slot = next((s for s in mf.get("slots", []) if s.get("slot_id") == question_slot_id), None)
    if not q_slot:
        return True  # No question slot exists in this pack
    return bool(q_slot.get("published_confirmed"))


def confirm_question_story_posted(root: Path, pack_date: str, question_slot_id: str = "01_Story_0900") -> dict[str, Any]:
    mf_path = root / "daily_content" / pack_date / "manifest.json"
    if not mf_path.exists():
        raise FileNotFoundError(f"manifest.json not found for {pack_date}: {mf_path}")
    with process_lock(root, f"manifest_{pack_date}"):
        mf = load_json_safe(mf_path)
        q_slot = next((s for s in mf.get("slots", []) if s.get("slot_id") == question_slot_id), None)
        if not q_slot:
            raise ValueError(f"Slot {question_slot_id} not found in {pack_date}.")
        ts = now_ist().isoformat(timespec="seconds")
        q_slot["published_confirmed"] = True
        q_slot["publishing_status"] = "published_manual"
        q_slot["published_at_ist"] = ts
        q_slot["confirmed_via"] = "manual_user_confirmation"
        if all(s.get("published_confirmed") for s in mf.get("slots", [])):
            mf["publishing_status"] = "published"
        else:
            mf["publishing_status"] = "partially_published"
        atomic_write_json(mf_path, mf)

        # Sync content_calendar.json
        cal_path = root / "content_calendar.json"
        if cal_path.exists():
            cal = load_json_safe(cal_path)
            for dp in cal.get("daily_packs", []):
                if dp.get("date") == pack_date:
                    dp["publishing_status"] = mf["publishing_status"]
                    dp["published_slots"] = [s["slot_id"] for s in mf["slots"] if s.get("published_confirmed")]
                    dp["slot_statuses"] = {
                        s["slot_id"]: ("published" if s.get("published_confirmed") else "not_published")
                        for s in mf["slots"]
                    }
                    break
            atomic_write_json(cal_path, cal)

        # Sync story_history.json
        sh_path = root / "story_history.json"
        if sh_path.exists():
            sh = load_json_safe(sh_path)
            for st in sh.get("stories", []):
                if str(st.get("output_dir") or "").replace("\\", "/") == f"daily_content/{pack_date}" and st.get("question_slot") == question_slot_id:
                    st["question_published_confirmed"] = True
                    st["question_published_at_ist"] = ts
                    break
            atomic_write_json(sh_path, sh)

    log_event(root, "story_question_confirmed", f"Confirmed manual posting of {pack_date}/{question_slot_id}")
    return {"confirmed": True, "date": pack_date, "slot_id": question_slot_id, "confirmed_at": ts}
