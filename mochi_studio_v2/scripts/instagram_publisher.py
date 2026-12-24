#!/usr/bin/env python3
"""Direct Meta Instagram Graph API Publishing Engine for MochiTeaches.

Reads approved daily packs from daily_content/YYYY-MM-DD/manifest.json.
Uses Python standard library only (zero extra dependencies).

Supported publishing flows:
- Reels: Official resumable binary upload (upload_type=resumable -> rupload.facebook.com)
  with optional public video_url fallback.
- Carousels: Ordered child containers (is_carousel_item=true, image_url) -> parent CAROUSEL -> publish.
- Image Stories: Single image STORY (image_url) -> poll FINISHED -> publish.
  (01_Story_0900 interactive poll/quiz frames are blocked by default so the native
  Instagram sticker can be added manually in-app.)

Temporary HTTPS media staging (for images):
- Copies ONLY explicitly approved image files into a fresh temp folder.
- Serves ONLY unguessable /<32-hex-token>/<exact-filename> paths on 127.0.0.1.
- Never exposes the project directory, credentials, Postiz, or directory listings.
- Pairs with Cloudflare Quick Tunnel (`cloudflared`) when installed and shuts down
  + deletes the temp directory in a finally block right after container ingestion.

Safety invariants:
- Dry-run mode by DEFAULT (live POST requires BOTH --live AND --confirm-publish).
- Publishes ONLY when manifest AND slot approval_status == "approved".
- Verifies connected Instagram username matches expected username (mochiteaches).
- Checks live rolling 24h content_publishing_limit quota.
- Prevents duplicate posts and blocks automatic retry of uncertain responses.
- Never prints tokens, app secrets, or Authorization headers.
"""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import mimetypes
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

from PIL import Image

from audio_qc import check_pack_audio_qc_valid
from media_host_server import IsolatedMediaServer
from r2_media_host import r2_media_host, redact_r2_text
from automation_core import (
    MIN_DISK_FREE_GB,
    LockBusyError,
    atomic_write_json,
    is_automation_paused,
    is_question_story_confirmed,
    load_json_with_recovery,
    log_event,
    notify,
    process_lock,
    retry_backoff,
    run_daily_backup,
)
from meta_ig_check import (
    DEFAULT_ENV_PATH,
    _redact,
    _sanitize_error,
    detect_api_host,
    load_env_file,
    run_check,
)

DEFAULT_ROOT = Path(__file__).resolve().parent.parent.parent
EXPECTED_USERNAME = "mochiteaches"
IST = timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata")
SUPPORTED_IMAGE_EXTS = {".png", ".jpg", ".jpeg"}


def now_ist() -> datetime:
    return datetime.now(IST)


def today_ist_iso() -> str:
    return now_ist().date().isoformat()


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save_json(path: Path, data: dict[str, Any]) -> None:
    atomic_write_json(path, data, stamp_updated=True)


# ---------------------------------------------------------------------------
# Ephemeral Allowlist HTTPS Media Server (never exposes project dir or .env)
# ---------------------------------------------------------------------------
class _AllowlistHandler(http.server.BaseHTTPRequestHandler):
    allowed: dict[str, Path] = {}

    def do_GET(self) -> None:  # noqa: N802
        clean = urllib.parse.urlsplit(self.path).path
        target = self.allowed.get(clean)
        if not target or not target.is_file():
            self.send_response(404)
            self.end_headers()
            return
        ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_HEAD(self) -> None:  # noqa: N802
        clean = urllib.parse.urlsplit(self.path).path
        target = self.allowed.get(clean)
        if not target or not target.is_file():
            self.send_response(404)
            self.end_headers()
            return
        ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(target.stat().st_size))
        self.end_headers()

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return  # Quiet — never log URLs/tokens


def _find_cloudflared() -> str | None:
    found = shutil.which("cloudflared")
    if found:
        return found
    candidates = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "cloudflared" / "cloudflared.exe",
        Path(r"C:\Program Files\cloudflared\cloudflared.exe"),
        Path(r"C:\Program Files (x86)\cloudflared\cloudflared.exe"),
    ]
    for c in candidates:
        if c.exists():
            return str(c)
    return None


def prepare_jpeg_for_meta(src: Path, dst_dir: Path, max_bytes: int = 8 * 1024 * 1024) -> Path:
    """Create a Meta-compatible baseline sRGB JPEG staging copy WITHOUT modifying the source file.

    Meta Instagram Graph API requires JPEG for image_url containers (max 8 MB).
    """
    dst_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(src.name).stem
    dst = dst_dir / f"{stem}.jpg"

    with Image.open(src) as im:
        if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
            rgba = im.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (245, 239, 224))  # Warm Washi Cream
            bg.paste(rgba, mask=rgba.split()[3])
            rgb = bg
        else:
            rgb = im.convert("RGB")

        for q in (94, 88, 82, 76):
            rgb.save(dst, "JPEG", quality=q, optimize=True, progressive=False)
            if dst.stat().st_size <= max_bytes:
                break

    if dst.stat().st_size > max_bytes:
        raise ValueError(f"Staged JPEG exceeds Meta 8 MB limit: {dst} ({dst.stat().st_size} bytes)")
    with Image.open(dst) as verify_im:
        if verify_im.format != "JPEG" or verify_im.mode != "RGB":
            raise ValueError(f"JPEG verification failed for {dst}: format={verify_im.format} mode={verify_im.mode}")
    return dst


def start_allowlist_server(
    approved_files: list[Path],
    *,
    convert_to_jpeg: bool = True,
) -> tuple[http.server.ThreadingHTTPServer, str, dict[str, str], Path]:
    """Copy ONLY approved files (converted to JPEG when images) into a fresh temp folder and bind strictly to 127.0.0.1."""
    tmp_dir = Path(tempfile.mkdtemp(prefix="mochi_ig_stage_"))
    token = secrets.token_hex(16)
    allowed_map: dict[str, Path] = {}
    rel_routes: dict[str, str] = {}

    for src in approved_files:
        if not src.is_file():
            raise FileNotFoundError(f"Approved media file missing: {src}")
        if convert_to_jpeg and src.suffix.lower() in SUPPORTED_IMAGE_EXTS:
            dst = prepare_jpeg_for_meta(src, tmp_dir)
            safe_name = dst.name
        else:
            safe_name = Path(src.name).name
            dst = tmp_dir / safe_name
            shutil.copy2(src, dst)
        route = f"/{token}/{safe_name}"
        allowed_map[route] = dst
        rel_routes[str(src.resolve())] = route

    handler_cls = type("_ScopedAllowlistHandler", (_AllowlistHandler,), {"allowed": allowed_map})
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{port}", rel_routes, tmp_dir


def _verify_doh_dns_ready(hostname: str) -> bool:
    """Query Cloudflare/Google DNS-over-HTTPS for A and AAAA records so Windows
    doesn't cache an early NXDOMAIN."""
    for qtype, rtype in (("A", 1), ("AAAA", 28)):
        for url in (
            f"https://1.1.1.1/dns-query?name={urllib.parse.quote(hostname)}&type={qtype}",
            f"https://dns.google/resolve?name={urllib.parse.quote(hostname)}&type={qtype}",
        ):
            try:
                req = urllib.request.Request(url, headers={"Accept": "application/dns-json"})
                with urllib.request.urlopen(req, timeout=6) as resp:
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
                    if any(a.get("type") == rtype for a in (data.get("Answer") or [])):
                        return True
            except Exception:
                continue
    # Fallback to local OS DNS check
    try:
        socket.getaddrinfo(hostname, 443)
        return True
    except OSError:
        return False


def _wait_for_tunnel_dns_and_media(
    public_url: str,
    full_url_map: dict[str, str],
    *,
    readiness_timeout: float = 120.0,
    initial_dns_delay: float = 8.0,
) -> dict[str, Any]:
    """Wait with bounded backoff until DNS resolves AND every staged file returns
    HTTP 200 with valid JPEG bytes (for images).

    Waits ``initial_dns_delay`` before the first DoH query to avoid poisoning
    1.1.1.1 with an early TTL=60s NXDOMAIN negative cache on new quick tunnels.
    """
    host = urllib.parse.urlsplit(public_url).hostname or ""
    deadline = time.time() + readiness_timeout
    if initial_dns_delay > 0:
        time.sleep(min(initial_dns_delay, max(0.0, deadline - time.time())))
    delay = 3.0
    attempts = 0
    dns_ready = False
    last_err = ""

    while time.time() < deadline:
        attempts += 1
        if not dns_ready:
            if _verify_doh_dns_ready(host):
                dns_ready = True
            else:
                last_err = f"DNS not yet propagated for {host}"
                time.sleep(min(delay, max(0.2, deadline - time.time())))
                delay = min(12.0, delay * 1.5)
                continue

        all_ok = True
        for src_path, pub_url in full_url_map.items():
            try:
                req = urllib.request.Request(pub_url, headers={"User-Agent": "MochiTeaches-Preflight/1.0"})
                with urllib.request.urlopen(req, timeout=12) as resp:
                    if resp.status != 200:
                        all_ok = False
                        last_err = f"{Path(src_path).name}: HTTP {resp.status}"
                        break
                    body = resp.read()
                    if Path(src_path).suffix.lower() in SUPPORTED_IMAGE_EXTS:
                        ctype = (resp.headers.get("Content-Type") or "").lower()
                        if "jpeg" not in ctype or not body.startswith(b"\xff\xd8\xff") or len(body) < 128:
                            all_ok = False
                            last_err = f"{Path(src_path).name}: invalid JPEG ({ctype}, {len(body)} B)"
                            break
            except Exception as exc:
                all_ok = False
                last_err = f"{Path(src_path).name}: {exc}"
                break

        if all_ok:
            return {"ready": True, "attempts": attempts, "host": host, "files_verified": len(full_url_map)}

        remaining = deadline - time.time()
        if remaining <= 0:
            break
        time.sleep(min(delay, remaining))
        delay = min(10.0, delay * 1.8)

    raise RuntimeError(f"Cloudflare quick tunnel failed HTTPS readiness check within {int(readiness_timeout)}s ({attempts} attempts): {last_err}")


ALLOWED_FUNNEL_PORTS = {8443, 10000}
from channel_config import get_dashboard_port as _cfg_dashboard_port
FORBIDDEN_DASHBOARD_LOCAL_PORT = _cfg_dashboard_port(DEFAULT_ROOT)


def _find_tailscale() -> str | None:
    found = shutil.which("tailscale")
    if found:
        return found
    cand = Path(r"C:\Program Files\Tailscale\tailscale.exe")
    return str(cand) if cand.is_file() else None


def _run_tailscale(ts_exe: str, *args: str, timeout: float = 20.0) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [ts_exe, *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def _assert_funnel_safety_cfg(serve_cfg: dict[str, Any], funnel_host: str) -> None:
    """Hard safety invariant: NEVER permit Funnel on port 443 or proxying to dashboard 4788."""
    allow = serve_cfg.get("AllowFunnel") or {}
    if allow.get(f"{funnel_host}:443"):
        raise RuntimeError("SAFETY BLOCK: Tailscale Funnel is unexpectedly enabled on port 443 (dashboard port)!")
    for hp, spec in (serve_cfg.get("Web") or {}).items():
        if allow.get(hp):
            for _path, handler in ((spec or {}).get("Handlers") or {}).items():
                proxy = str((handler or {}).get("Proxy") or "")
                if f":{FORBIDDEN_DASHBOARD_LOCAL_PORT}" in proxy:
                    raise RuntimeError(f"SAFETY BLOCK: Funnel route {hp} points to dashboard port {FORBIDDEN_DASHBOARD_LOCAL_PORT}!")


@contextmanager
def tailscale_funnel_media_host(
    approved_files: list[Path],
    *,
    funnel_port: int = 8443,
    local_port: int = 4799,
    readiness_timeout: float = 180.0,
    initial_dns_delay: float = 6.0,
) -> Iterator[dict[str, str]]:
    """Expose ONLY approved images via IsolatedMediaServer + Tailscale Funnel (:8443).

    Safety guarantees:
    - Never touches port 443 or dashboard port 4788.
    - Never calls `tailscale serve reset` or `tailscale funnel reset`.
    - Removes ONLY the temporary `:funnel_port` route using `off` on exit.
    - Verifies public DoH DNS + HTTPS 200 valid JPEG bytes before yielding.
    - Never logs full media tokens or signed URLs.
    """
    if int(funnel_port) not in ALLOWED_FUNNEL_PORTS:
        raise ValueError(f"Refusing disallowed Funnel port {funnel_port}; allowed={sorted(ALLOWED_FUNNEL_PORTS)}.")
    if int(local_port) == FORBIDDEN_DASHBOARD_LOCAL_PORT:
        raise ValueError(f"Refusing dashboard port {FORBIDDEN_DASHBOARD_LOCAL_PORT} for temporary media hosting.")

    ts_exe = _find_tailscale()
    if not ts_exe:
        raise RuntimeError("Tailscale CLI not found; cannot start tailscale_funnel media host.")

    st_proc = _run_tailscale(ts_exe, "status", "--json")
    if st_proc.returncode != 0 or not st_proc.stdout.strip():
        raise RuntimeError(f"tailscale status failed: {(st_proc.stderr or st_proc.stdout).strip()[:200]}")
    st = json.loads(st_proc.stdout)
    if st.get("BackendState") != "Running":
        raise RuntimeError(f"Tailscale is not Running (state={st.get('BackendState')}).")
    cap_map = (st.get("Self") or {}).get("CapMap") or {}
    if "funnel" not in cap_map:
        raise RuntimeError("Tailscale Funnel capability is not authorized for this node.")
    funnel_host = str((st.get("Self") or {}).get("DNSName") or "").rstrip(".").lower()
    if not funnel_host.endswith(".ts.net"):
        raise RuntimeError(f"Unexpected Tailscale DNSName: {funnel_host!r}")

    pre_cfg_proc = _run_tailscale(ts_exe, "serve", "status", "--json")
    pre_cfg = json.loads(pre_cfg_proc.stdout) if pre_cfg_proc.returncode == 0 and pre_cfg_proc.stdout.strip() else {}
    _assert_funnel_safety_cfg(pre_cfg, funnel_host)

    srv = IsolatedMediaServer(
        preferred_port=int(local_port),
        token_ttl_seconds=readiness_timeout + 300.0,
        max_session_seconds=readiness_timeout + 600.0,
    )
    target_url: str | None = None
    funnel_started = False
    try:
        rel_routes = srv.start(approved_files)
        if srv.port is None or srv.port == FORBIDDEN_DASHBOARD_LOCAL_PORT:
            raise RuntimeError(f"Invalid isolated media server port: {srv.port}")
        target_url = f"http://127.0.0.1:{srv.port}"

        p_on = _run_tailscale(ts_exe, "funnel", "--bg", f"--https={int(funnel_port)}", "--yes", target_url)
        if p_on.returncode != 0:
            raise RuntimeError(f"tailscale funnel start failed: {(p_on.stderr or p_on.stdout).strip()[:200]}")
        funnel_started = True

        live_cfg_proc = _run_tailscale(ts_exe, "serve", "status", "--json")
        live_cfg = json.loads(live_cfg_proc.stdout) if live_cfg_proc.returncode == 0 and live_cfg_proc.stdout.strip() else {}
        _assert_funnel_safety_cfg(live_cfg, funnel_host)
        if not (live_cfg.get("AllowFunnel") or {}).get(f"{funnel_host}:{int(funnel_port)}"):
            raise RuntimeError(f"Tailscale Funnel did not activate on {funnel_host}:{funnel_port}.")

        public_base = f"https://{funnel_host}:{int(funnel_port)}"
        full_url_map = {k: f"{public_base}{route}" for k, route in rel_routes.items()}
        _wait_for_tunnel_dns_and_media(
            public_base,
            full_url_map,
            readiness_timeout=readiness_timeout,
            initial_dns_delay=initial_dns_delay,
        )
        yield full_url_map
    finally:
        if funnel_started and target_url:
            off_proc = _run_tailscale(ts_exe, "funnel", f"--https={int(funnel_port)}", "--yes", target_url, "off")
            if off_proc.returncode != 0:
                _run_tailscale(ts_exe, "funnel", "--bg", f"--https={int(funnel_port)}", "--yes", target_url, "off")
        srv.stop()


@contextmanager
def _cloudflare_quick_tunnel_host(
    approved_files: list[Path],
    *,
    readiness_timeout: float = 180.0,
    max_tunnel_attempts: int = 2,
) -> Iterator[dict[str, str]]:
    """Expose ONLY approved media files via ephemeral Cloudflare Quick Tunnel."""
    cloudflared = _find_cloudflared()
    if not cloudflared:
        raise RuntimeError(
            "No public HTTPS media host available: 'cloudflared' is not installed and --media-base-url was not provided. "
            "Install cloudflared (free Cloudflare Quick Tunnel) or configure MEDIA_HOST_PROVIDER=tailscale_funnel."
        )

    attempts_limit = max(1, int(max_tunnel_attempts))
    per_attempt_readiness = max(30.0, float(readiness_timeout) / attempts_limit) if attempts_limit > 1 else float(readiness_timeout)
    server, local_base, rel_routes, tmp_dir = start_allowlist_server(approved_files, convert_to_jpeg=True)
    proc: subprocess.Popen[str] | None = None
    full_url_map: dict[str, str] | None = None
    last_error: Exception | None = None
    try:
        for attempt in range(1, attempts_limit + 1):
            proc = subprocess.Popen(
                [cloudflared, "tunnel", "--url", local_base, "--protocol", "http2", "--no-autoupdate"],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            found_state: dict[str, Any] = {"url": None, "registered": False}
            ready_ev = threading.Event()

            def _drain_stdout(p_ref: subprocess.Popen[str] = proc, st_ref: dict[str, Any] = found_state, ev_ref: threading.Event = ready_ev) -> None:
                assert p_ref.stdout is not None
                for line in p_ref.stdout:
                    m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", line)
                    if m and not st_ref["url"]:
                        st_ref["url"] = m.group(0)
                    if "Registered tunnel connection" in line:
                        st_ref["registered"] = True
                    if st_ref["url"] and st_ref["registered"]:
                        ev_ref.set()

            reader = threading.Thread(target=_drain_stdout, daemon=True)
            reader.start()

            deadline = time.time() + 45
            while time.time() < deadline and not ready_ev.is_set():
                if proc.poll() is not None:
                    break
                time.sleep(0.2)

            public_url = found_state["url"]
            try:
                if not public_url or not found_state["registered"]:
                    raise RuntimeError(f"cloudflared did not establish a registered https://*.trycloudflare.com tunnel within 45s (attempt {attempt}/{attempts_limit}).")
                cand_map = {k: f"{public_url}{route}" for k, route in rel_routes.items()}
                _wait_for_tunnel_dns_and_media(public_url, cand_map, readiness_timeout=per_attempt_readiness)
                full_url_map = cand_map
                break
            except Exception as exc:
                last_error = exc
                if proc and proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                proc = None
                if attempt < attempts_limit:
                    time.sleep(2.0)

        if full_url_map is None:
            raise RuntimeError(f"Cloudflare quick tunnel failed after {attempts_limit} attempt(s): {last_error}")

        yield full_url_map
    finally:
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        server.shutdown()
        server.server_close()
        shutil.rmtree(tmp_dir, ignore_errors=True)


MEDIA_HOST_STATUS_REL = Path("logs") / "media_host_status.json"


def _record_media_host_status(root: Path, payload: dict[str, Any]) -> None:
    """Persist redacted non-secret media hosting status for Settings -> System Health."""
    safe = {
        "provider": payload.get("provider"),
        "fallback": payload.get("fallback"),
        "ok": bool(payload.get("ok")),
        "fallback_used": bool(payload.get("fallback_used")),
        "readiness_s": payload.get("readiness_s"),
        "cleanup_ok": payload.get("cleanup_ok"),
        "error": redact_r2_text(str(payload.get("error") or ""))[:200] if payload.get("error") else None,
        "checked_at_ist": now_ist().isoformat(timespec="seconds"),
    }
    try:
        atomic_write_json(root / MEDIA_HOST_STATUS_REL, safe, stamp_updated=True)
    except Exception:
        pass


@contextmanager
def temporary_https_media_host(
    approved_files: list[Path],
    base_https_url: str | None = None,
    *,
    readiness_timeout: float = 180.0,
    max_tunnel_attempts: int = 2,
    provider: str | None = None,
    fallback: str | None = None,
    root: Path = DEFAULT_ROOT,
) -> Iterator[dict[str, str]]:
    """Modular temporary HTTPS media hosting dispatcher with safe pre-publish fallback.

    Default production configuration:
      MEDIA_HOST_PROVIDER=r2
      MEDIA_HOST_FALLBACK=cloudflare

    Supported providers: r2, cloudflare, tailscale_funnel (opt-in only).
    Fallback executes ONLY if the primary provider fails BEFORE yielding (i.e., strictly
    before any Meta API container creation or publishing request).
    """
    if base_https_url:
        prefix = base_https_url.rstrip("/")
        if not prefix.startswith("https://"):
            raise ValueError("Media host URL must use https://")
        yield {str(f.resolve()): f"{prefix}/{Path(f.name).stem}.jpg" if f.suffix.lower() in SUPPORTED_IMAGE_EXTS else f"{prefix}/{Path(f.name).name}" for f in approved_files}
        return

    env_r2 = load_env_file(root / ".env.r2") if (root / ".env.r2").is_file() else {}
    primary = (provider or os.environ.get("MEDIA_HOST_PROVIDER") or env_r2.get("MEDIA_HOST_PROVIDER") or "r2").strip().lower()
    fb = (fallback or os.environ.get("MEDIA_HOST_FALLBACK") or env_r2.get("MEDIA_HOST_FALLBACK") or "cloudflare").strip().lower()
    if primary not in ("r2", "cloudflare", "tailscale_funnel"):
        raise ValueError(f"Unsupported MEDIA_HOST_PROVIDER: {primary!r}")
    if fb not in ("disabled", "none", "", "r2", "cloudflare", "tailscale_funnel"):
        raise ValueError(f"Unsupported MEDIA_HOST_FALLBACK: {fb!r}")

    order = [primary]
    if fb in ("r2", "cloudflare", "tailscale_funnel") and fb != primary:
        order.append(fb)

    funnel_port = int(os.environ.get("TAILSCALE_FUNNEL_PORT") or "8443")
    funnel_local_port = int(os.environ.get("TAILSCALE_FUNNEL_LOCAL_PORT") or "4799")
    diag: dict[str, Any] = {}

    def _open_provider(name: str):
        if name == "r2":
            return r2_media_host(
                approved_files,
                root=root,
                env_path=root / ".env.r2",
                diagnostics_out=diag,
            )
        if name == "cloudflare":
            return _cloudflare_quick_tunnel_host(
                approved_files,
                readiness_timeout=readiness_timeout,
                max_tunnel_attempts=max_tunnel_attempts,
            )
        return tailscale_funnel_media_host(
            approved_files,
            funnel_port=funnel_port,
            local_port=funnel_local_port,
            readiness_timeout=readiness_timeout,
        )

    active_cm = None
    active_map: dict[str, str] | None = None
    chosen_provider = primary
    errors: list[str] = []
    t_start = time.time()
    for idx, name in enumerate(order):
        diag.clear()
        cm = _open_provider(name)
        try:
            active_map = cm.__enter__()
            active_cm = cm
            chosen_provider = name
            break
        except Exception as exc:
            errors.append(f"{name}: {redact_r2_text(str(exc))}")
            try:
                cm.__exit__(type(exc), exc, exc.__traceback__)
            except Exception:
                pass
            active_cm = None

    if active_cm is None or active_map is None:
        err_msg = " | ".join(errors)
        _record_media_host_status(root, {"provider": primary, "fallback": fb, "ok": False, "fallback_used": len(order) > 1, "error": err_msg})
        raise RuntimeError(f"All media hosting provider(s) failed ({err_msg})")

    try:
        yield active_map
    except BaseException as exc:
        active_cm.__exit__(type(exc), exc, exc.__traceback__)
        _record_media_host_status(root, {
            "provider": chosen_provider,
            "fallback": fb,
            "ok": False,
            "fallback_used": chosen_provider != primary,
            "readiness_s": round(time.time() - t_start, 2),
            "cleanup_ok": diag.get("cleanup_ok", True),
            "error": str(exc),
        })
        raise
    else:
        active_cm.__exit__(None, None, None)
        _record_media_host_status(root, {
            "provider": chosen_provider,
            "fallback": fb,
            "ok": True,
            "fallback_used": chosen_provider != primary,
            "readiness_s": diag.get("readiness_s") or round(time.time() - t_start, 2),
            "cleanup_ok": diag.get("cleanup_ok", True),
        })


# ---------------------------------------------------------------------------
# Meta Graph API Client (strictly redacts credentials from all errors)
# ---------------------------------------------------------------------------
class MetaIGClient:
    def __init__(self, access_token: str, ig_user_id: str, api_host: str = "https://graph.facebook.com", version: str = "v22.0", app_secret: str = ""):
        self.access_token = access_token
        self.ig_user_id = ig_user_id
        self.api_host = api_host.rstrip("/")
        self.version = version
        self._secrets = [access_token, app_secret]

    def _request_json(self, method: str, url: str, form: dict[str, Any] | None = None, timeout: int = 30) -> tuple[int, dict[str, Any]]:
        data = urllib.parse.urlencode(form).encode("utf-8") if form is not None else None
        headers = {"Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                return resp.status, json.loads(raw)
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(_redact(raw, self._secrets))
            except Exception:
                parsed = {"error": {"message": _redact(raw[:300], self._secrets)}}
            return e.code, parsed
        except Exception as e:
            return 0, {"error": {"message": _redact(str(e), self._secrets)}}

    def get_account(self) -> dict[str, Any]:
        q = urllib.parse.urlencode({"fields": "id,username,name", "access_token": self.access_token})
        def _do() -> tuple[int, dict[str, Any]]:
            code, data = self._request_json("GET", f"{self.api_host}/{self.version}/{self.ig_user_id}?{q}")
            if code == 0 or code >= 500:
                raise RuntimeError(f"Transient account error: {_sanitize_error(code, data, self._secrets)}")
            return code, data
        code, data = retry_backoff(_do, attempts=3, base_delay=1.0)
        if code != 200 or "error" in data:
            raise RuntimeError(f"Account verification failed: {_sanitize_error(code, data, self._secrets)}")
        return data

    def get_publishing_limit(self) -> dict[str, Any]:
        q = urllib.parse.urlencode({"fields": "config,quota_usage", "access_token": self.access_token})
        def _do() -> tuple[int, dict[str, Any]]:
            code, data = self._request_json("GET", f"{self.api_host}/{self.version}/{self.ig_user_id}/content_publishing_limit?{q}")
            if code == 0 or code >= 500:
                raise RuntimeError(f"Transient quota error: {_sanitize_error(code, data, self._secrets)}")
            return code, data
        code, data = retry_backoff(_do, attempts=3, base_delay=1.0)
        if code != 200 or "error" in data:
            raise RuntimeError(f"Quota check failed: {_sanitize_error(code, data, self._secrets)}")
        item = (data.get("data") or [{}])[0]
        return {
            "quota_usage": int(item.get("quota_usage", 0)),
            "quota_total": int((item.get("config") or {}).get("quota_total", 100)),
            "quota_duration": int((item.get("config") or {}).get("quota_duration", 86400)),
        }

    def check_token_expiry(self, app_id: str = "", app_secret: str = "") -> dict[str, Any]:
        """Optional /debug_token check when app credentials exist."""
        if not app_id or not app_secret:
            return {"checked": False, "is_valid": None, "expires_at_ist": None}
        q = urllib.parse.urlencode({
            "input_token": self.access_token,
            "access_token": f"{app_id}|{app_secret}",
        })
        code, data = self._request_json("GET", f"https://graph.facebook.com/{self.version}/debug_token?{q}")
        if code != 200 or "error" in data:
            return {"checked": True, "is_valid": None, "error": _sanitize_error(code, data, self._secrets)}
        info = data.get("data") or {}
        exp = info.get("expires_at")
        exp_iso = datetime.fromtimestamp(exp, tz=IST).isoformat(timespec="seconds") if exp else None
        return {
            "checked": True,
            "is_valid": bool(info.get("is_valid")),
            "expires_at_ist": exp_iso,
            "expires_unix": exp,
        }

    def create_media_container(self, params: dict[str, Any]) -> dict[str, Any]:
        payload = dict(params)
        payload["access_token"] = self.access_token
        code, data = self._request_json("POST", f"{self.api_host}/{self.version}/{self.ig_user_id}/media", form=payload, timeout=45)
        if code != 200 or "id" not in data:
            raise RuntimeError(f"Container creation failed: {_sanitize_error(code, data, self._secrets)}")
        return data

    def upload_resumable_video(self, upload_uri: str, video_path: Path) -> dict[str, Any]:
        file_bytes = video_path.read_bytes()
        req = urllib.request.Request(
            upload_uri,
            data=file_bytes,
            method="POST",
            headers={
                "Authorization": f"OAuth {self.access_token}",
                "offset": "0",
                "file_size": str(len(file_bytes)),
                "Content-Type": "application/octet-stream",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                return json.loads(raw) if raw.strip() else {"success": True}
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Resumable video upload failed (HTTP {e.code}): {_redact(raw[:300], self._secrets)}")
        except Exception as e:
            raise RuntimeError(f"Resumable video upload failed: {_redact(str(e), self._secrets)}")

    def get_container_status(self, creation_id: str) -> dict[str, Any]:
        q = urllib.parse.urlencode({"fields": "status_code,status", "access_token": self.access_token})
        code, data = self._request_json("GET", f"{self.api_host}/{self.version}/{creation_id}?{q}")
        if code != 200 or "error" in data:
            raise RuntimeError(f"Status poll failed for {creation_id}: {_sanitize_error(code, data, self._secrets)}")
        return data

    def wait_until_finished(self, creation_id: str, max_attempts: int = 20, poll_seconds: float = 3.0) -> dict[str, Any]:
        last: dict[str, Any] = {}
        for _ in range(max_attempts):
            last = self.get_container_status(creation_id)
            st = str(last.get("status_code") or "").upper()
            if st == "FINISHED":
                return last
            if st in ("ERROR", "EXPIRED"):
                raise RuntimeError(f"Container {creation_id} failed with status={st}: {last.get('status')}")
            time.sleep(poll_seconds)
        raise TimeoutError(f"Container {creation_id} did not reach FINISHED (last={last.get('status_code')}).")

    def publish_container(self, creation_id: str) -> dict[str, Any]:
        """Publish container. Raises UncertainPublishError on timeout/5xx/network ambiguity."""
        payload = {"creation_id": creation_id, "access_token": self.access_token}
        code, data = self._request_json("POST", f"{self.api_host}/{self.version}/{self.ig_user_id}/media_publish", form=payload, timeout=45)
        if code == 0 or code >= 500:
            raise UncertainPublishError(
                creation_id=creation_id,
                detail=f"Ambiguous publish response (HTTP {code}): {_sanitize_error(code, data, self._secrets)}",
            )
        if code != 200 or "id" not in data:
            raise RuntimeError(f"Publish rejected: {_sanitize_error(code, data, self._secrets)}")
        return data

    def get_media_info(self, media_id: str) -> dict[str, Any]:
        q = urllib.parse.urlencode({"fields": "id,media_type,permalink,timestamp", "access_token": self.access_token})
        code, data = self._request_json("GET", f"{self.api_host}/{self.version}/{media_id}?{q}")
        return data if code == 200 and "error" not in data else {}


class UncertainPublishError(RuntimeError):
    def __init__(self, creation_id: str, detail: str):
        super().__init__(detail)
        self.creation_id = creation_id


# ---------------------------------------------------------------------------
# Slot Publishing Engine with All Safeguards
# ---------------------------------------------------------------------------
def _log_path(root: Path) -> Path:
    return root / "publishing_log.json"


def _load_log(root: Path) -> dict[str, Any]:
    lp = _log_path(root)
    if not lp.exists():
        from channel_config import get_brand_name as _bn, get_instagram_handle as _ih, get_timezone_name as _tz
        return {"brand": _bn(root), "handle": _ih(root), "timezone": _tz(root), "slots": {}, "records": []}
    return load_json(lp)


def _record_log(log: dict[str, Any], slot_key: str, entry: dict[str, Any]) -> None:
    entry["logged_at"] = now_ist().isoformat(timespec="seconds")
    log.setdefault("slots", {})[slot_key] = entry
    log.setdefault("records", []).append(entry)


def _preflight_client_from_env(env_path: Path) -> MetaIGClient:
    env_vals = load_env_file(env_path)

    def cfg(k: str, d: str = "") -> str:
        return os.environ.get(k) or env_vals.get(k) or d

    token = cfg("IG_ACCESS_TOKEN")
    ig_id = cfg("IG_USER_ID")
    if not token or not ig_id:
        raise RuntimeError(f"Missing IG_ACCESS_TOKEN or IG_USER_ID in {env_path}.")
    host = detect_api_host(token, cfg("IG_API_HOST", "auto"))
    ver = cfg("META_GRAPH_VERSION", "v22.0")
    return MetaIGClient(token, ig_id, api_host=host, version=ver, app_secret=cfg("META_APP_SECRET"))


def _check_cross_date_duplicate(root: Path, slot: dict[str, Any], log: dict[str, Any]) -> str | None:
    """Prevent republishing the same episode+type across ANY date (e.g., EP005 never republishes)."""
    ep_id = str(slot.get("episode_id") or "").strip().upper()
    ctype = str(slot.get("content_type") or "").strip().lower()
    slot_id = slot.get("slot_id")
    if not ep_id:
        return None
    if ctype == "reel":
        for k, entry in log.get("slots", {}).items():
            if entry.get("status") == "published" and str(entry.get("content_type")).lower() == "reel":
                if str(entry.get("episode_id") or "").upper() == ep_id or f"|{ep_id}|reel" in k:
                    return f"Cross-date duplicate prevented: {ep_id} Reel already published ({entry.get('ig_media_id')})."
        eh_path = root / "episode_history.json"
        if eh_path.exists():
            eh = load_json(eh_path)
            for ep in eh.get("episodes", []):
                if str(ep.get("episode_number", "")).upper() == ep_id and ep.get("published_confirmed"):
                    return f"Cross-date duplicate prevented: {ep_id} marked published in episode_history.json ({ep.get('published_date')})."
        ch_path = root / "character_history.json"
        if ep_id.startswith("CH") and ch_path.exists():
            ch = load_json(ch_path)
            for ep in ch.get("episodes", []):
                if str(ep.get("episode_number", "")).upper() == ep_id and ep.get("published_confirmed"):
                    return f"Cross-date duplicate prevented: {ep_id} marked published in character_history.json ({ep.get('published_date')})."
    elif ctype == "carousel":
        for entry in log.get("slots", {}).values():
            if entry.get("status") == "published" and entry.get("slot_key") == slot.get("slot_key"):
                return f"Duplicate prevented: carousel slot already published ({entry.get('ig_media_id')})."
    elif ctype == "story" and slot_id == "04_Story_2100":
        for entry in log.get("slots", {}).values():
            if entry.get("status") == "published" and entry.get("slot_key") == slot.get("slot_key"):
                return f"Duplicate prevented: answer Story already published ({entry.get('ig_media_id')})."
    return None


def publish_slot(
    root: Path,
    pack_date: str,
    slot_id: str,
    *,
    live: bool = False,
    confirm_publish: bool = False,
    client: MetaIGClient | None = None,
    media_base_url: str | None = None,
    expected_username: str = EXPECTED_USERNAME,
    env_path: Path = DEFAULT_ENV_PATH,
    allow_manual_sticker_override: bool = False,
    require_question_story_posted: bool = True,
    max_delay_minutes: int | None = None,
    current_time: datetime | None = None,
    poll_seconds: float = 3.0,
    publish_trigger: str = "scheduled",
    timing_override_used: bool = False,
) -> dict[str, Any]:
    pack_dir = root / "daily_content" / pack_date
    mf_path = pack_dir / "manifest.json"
    if not mf_path.exists():
        if live and confirm_publish:
            notify(root, "missing_content", "MochiTeaches Missing Content", f"manifest.json missing for {pack_date}/{slot_id}.", level="WARNING")
        raise FileNotFoundError(f"manifest.json not found for {pack_date}: {mf_path}")
    manifest = load_json(mf_path)
    slot = next((s for s in manifest.get("slots", []) if s["slot_id"] == slot_id), None)
    if not slot:
        raise ValueError(f"Slot '{slot_id}' not found in {mf_path}.")

    slot_key = slot["slot_key"]
    log = _load_log(root)

    # Safeguard 0: Emergency pause gate
    if is_automation_paused(root) and live and confirm_publish:
        notify(root, "automation_paused_skip", "MochiTeaches Paused", f"Skipped {pack_date}/{slot_id} while automation is paused.", level="WARNING", toast=False)
        return {"slot_id": slot_id, "slot_key": slot_key, "blocked": True, "reason": "Automation is paused. Run 'resume automation' first."}

    # Safeguard 0a: Character Series feature flag & activation-date guard
    is_char_slot = slot_id == "05_Character_Reel_1030" or str(slot.get("series_id") or "") == "character_daily"
    if is_char_slot:
        from automation_core import load_automation_state
        st_cs = load_automation_state(root)
        cs_cfg = st_cs.get("character_series") if isinstance(st_cs.get("character_series"), dict) else {}
        if not bool(cs_cfg.get("enabled")):
            return {"slot_id": slot_id, "slot_key": slot_key, "skipped": True, "reason": "Character Series is disabled (character_series.enabled=false)."}
        act_date = str(cs_cfg.get("activation_date") or "")
        slot_dt = str(slot.get("scheduled_at_iso") or "")[:10] or str(manifest.get("scheduled_date") or "")
        if act_date and slot_dt and slot_dt < act_date:
            return {"slot_id": slot_id, "slot_key": slot_key, "skipped": True, "reason": f"Character slot date {slot_dt} precedes activation_date {act_date}."}
        skip_day = str(cs_cfg.get("skip_missed_activation_day") or "")
        if skip_day and slot_dt == skip_day:
            return {"slot_id": slot_id, "slot_key": slot_key, "skipped": True, "reason": f"Missed activation-day Character slot ({skip_day}) is skipped automatically."}

    # Safeguard 0b: Single authoritative content_policy gate (disables future Stories, weekday Carousels & held legacy items)
    if slot.get("held_by_policy"):
        return {"slot_id": slot_id, "slot_key": slot_key, "skipped": True, "reason": slot.get("held_reason") or "Held by active content policy."}
    from content_policy import is_slot_enabled_by_policy
    _slot_date_pol = str(slot.get("scheduled_at_iso") or "")[:10] or str(manifest.get("scheduled_date") or manifest.get("date") or "")
    _is_wk_rev = bool(manifest.get("is_weekly_revision") or slot.get("is_weekly_revision") or str(manifest.get("series_id") or "") == "weekly_revision")
    pol_ok, pol_reason = is_slot_enabled_by_policy(root, _slot_date_pol, slot_id, slot.get("content_type"), is_weekly_revision=_is_wk_rev)
    if not pol_ok:
        return {"slot_id": slot_id, "slot_key": slot_key, "skipped": True, "reason": pol_reason}

    # Safeguard 1: Approval & retired-slot Gate
    pub_st_low = str(slot.get("publishing_status") or "").lower()
    if slot.get("retired") or pub_st_low.startswith(("moved_", "retired")):
        return {"slot_id": slot_id, "slot_key": slot_key, "skipped": True, "reason": slot.get("retired_reason") or f"Slot is retired ({slot.get('publishing_status')})."}
    if manifest.get("approval_status") != "approved" or slot.get("approval_status") != "approved":
        return {"slot_id": slot_id, "slot_key": slot_key, "blocked": True, "reason": "Content is not approved. Run 'approve YYYY-MM-DD' first."}

    # Safeguard 2: Manual interactive sticker gate (01_Story_0900)
    if slot.get("requires_manual_sticker") and not allow_manual_sticker_override:
        return {
            "slot_id": slot_id,
            "slot_key": slot_key,
            "skipped": True,
            "reason": "Requires manual native Instagram Poll/Quiz sticker (not supported by Meta API). Post manually using story_instructions.txt.",
        }

    # Safeguard 2b: Answer Story gate (04_Story_2100 requires 01_Story_0900 confirmed posted!)
    if slot_id == "04_Story_2100" and require_question_story_posted:
        if not is_question_story_confirmed(root, pack_date, "01_Story_0900"):
            return {
                "slot_id": slot_id,
                "slot_key": slot_key,
                "blocked": True,
                "reason": "Answer Story blocked: corresponding 01_Story_0900 question Story has not been confirmed as posted yet.",
            }

    # Safeguard 3: Duplicate / Cross-date Duplicate / Uncertain block
    prev = log.get("slots", {}).get(slot_key)
    if slot.get("published_confirmed") or (prev and prev.get("status") == "published"):
        return {"slot_id": slot_id, "slot_key": slot_key, "blocked": True, "reason": "Duplicate prevented: slot already published.", "ig_media_id": (prev or {}).get("ig_media_id") or slot.get("ig_media_id")}
    if prev and prev.get("status") == "uncertain_manual_check_required":
        return {
            "slot_id": slot_id,
            "slot_key": slot_key,
            "blocked": True,
            "reason": "Previous publish outcome was uncertain — verify on Instagram manually before retrying.",
            "creation_id": prev.get("creation_id"),
        }
    if prev and prev.get("sync_pending"):
        return {
            "slot_id": slot_id,
            "slot_key": slot_key,
            "blocked": True,
            "reason": "Previous publish succeeded on Instagram but local sync is pending — reconcile before retrying.",
            "ig_media_id": prev.get("ig_media_id"),
        }
    cross_dup = _check_cross_date_duplicate(root, slot, log)
    if cross_dup:
        return {"slot_id": slot_id, "slot_key": slot_key, "blocked": True, "reason": cross_dup}

    media_files = [pack_dir / rel for rel in slot.get("media_paths", [])]
    missing = [str(f) for f in media_files if not f.is_file()]
    if missing:
        if live and confirm_publish:
            notify(root, "missing_content", "MochiTeaches Missing Media", f"Missing files for {pack_date}/{slot_id}.", level="ERROR", details={"missing": missing})
        return {"slot_id": slot_id, "slot_key": slot_key, "blocked": True, "reason": f"Missing media files: {missing}"}

    # Safeguard 3a: Mandatory Final-MP4 Audio QC gate for Reels (blocks failed/stale QC!)
    aqc_ok, aqc_msg = check_pack_audio_qc_valid(pack_dir, slot)
    if not aqc_ok:
        if live and confirm_publish:
            notify(root, "audio_qc_failed", "MochiTeaches Publish Blocked (Audio QC)", f"{pack_date}/{slot_id}: {aqc_msg}", level="ERROR")
        return {"slot_id": slot_id, "slot_key": slot_key, "blocked": True, "reason": f"Audio QC gate blocked publishing: {aqc_msg}"}

    # Safeguard 3a2: Explicit human pronunciation ear-check gate for flagged Character Reels
    if is_char_slot and slot.get("requires_human_pronunciation_review") and not slot.get("pronunciation_confirmed"):
        return {
            "slot_id": slot_id,
            "slot_key": slot_key,
            "blocked": True,
            "reason": "Pronunciation ear-check required: listen and confirm Japanese pronunciation in Studio before publishing.",
        }

    # Safeguard 3b: Optional schedule-window guard (prevents early or overly stale execution!)
    if max_delay_minutes is not None and slot.get("scheduled_at_iso"):
        now_dt = current_time or now_ist()
        sched_dt = datetime.fromisoformat(slot["scheduled_at_iso"])
        delta_min = (now_dt - sched_dt).total_seconds() / 60.0
        if delta_min < -5.0:
            return {
                "slot_id": slot_id,
                "slot_key": slot_key,
                "blocked": True,
                "reason": f"Too early: scheduled for {slot['scheduled_at_iso']} (more than 5 min in the future).",
            }
        if delta_min > max_delay_minutes:
            if live and confirm_publish:
                notify(root, "missed_schedule", "MochiTeaches Missed Schedule", f"{pack_date}/{slot_id} missed window ({int(delta_min)} min late). Skipped for manual review.", level="WARNING")
            return {
                "slot_id": slot_id,
                "slot_key": slot_key,
                "skipped": True,
                "reason": f"Missed schedule window ({int(delta_min)} min late > {max_delay_minutes} min limit). Skipped for manual review.",
            }

    # Safeguard 4: Dry-run by default!
    if not (live and confirm_publish):
        return {
            "slot_id": slot_id,
            "slot_key": slot_key,
            "mode": "dry_run",
            "would_publish": True,
            "content_type": slot["content_type"],
            "scheduled_at_iso": slot["scheduled_at_iso"],
            "media_files": [f.name for f in media_files],
            "upload_strategy": "resumable_binary_rupload" if slot["content_type"] == "reel" else "temp_https_image_url",
            "caption_preview": (slot.get("caption") or "")[:120],
            "note": "Dry-run only. No API POST was sent.",
        }

    # Acquire cross-process publishing lock for live execution!
    try:
        lock_cm = process_lock(root, "instagram_publish", timeout_seconds=5.0)
        lock_cm.__enter__()
    except LockBusyError as lbe:
        return {"slot_id": slot_id, "slot_key": slot_key, "blocked": True, "reason": str(lbe)}

    try:
        # Safeguard 0b: Disk space guard (never publish or stage when disk is nearly full)
        free_gb = shutil.disk_usage(root).free / (1024 ** 3)
        if free_gb < MIN_DISK_FREE_GB:
            msg = f"Insufficient disk space ({free_gb:.2f} GB free < {MIN_DISK_FREE_GB} GB minimum)."
            notify(root, "low_disk_space", "MochiTeaches Publish Blocked (Disk)", msg, level="ERROR")
            return {"slot_id": slot_id, "slot_key": slot_key, "blocked": True, "reason": msg}

        run_daily_backup(root, force=False)
        # Re-check approval, duplicate, and uncertain state inside lock in case another process just acted
        mf_lock = load_json(mf_path)
        slot_lock = next((s for s in mf_lock.get("slots", []) if s["slot_id"] == slot_id), None)
        if not slot_lock:
            return {"slot_id": slot_id, "slot_key": slot_key, "blocked": True, "reason": f"Slot '{slot_id}' missing inside lock."}
        if mf_lock.get("approval_status") != "approved" or slot_lock.get("approval_status") != "approved":
            return {"slot_id": slot_id, "slot_key": slot_key, "blocked": True, "reason": "Approval changed before publish started (post-lock check)."}
        if slot_lock.get("published_confirmed"):
            return {"slot_id": slot_id, "slot_key": slot_key, "blocked": True, "reason": "Duplicate prevented (post-lock check): slot already published.", "ig_media_id": slot_lock.get("ig_media_id")}
        log = _load_log(root)
        prev = log.get("slots", {}).get(slot_key)
        if prev and prev.get("status") == "published":
            return {"slot_id": slot_id, "slot_key": slot_key, "blocked": True, "reason": "Duplicate prevented (post-lock check): slot already published.", "ig_media_id": prev.get("ig_media_id")}
        if prev and prev.get("status") == "uncertain_manual_check_required":
            return {"slot_id": slot_id, "slot_key": slot_key, "blocked": True, "reason": "Previous publish outcome was uncertain (post-lock check) — verify on Instagram before retrying.", "creation_id": prev.get("creation_id")}
        if prev and prev.get("sync_pending"):
            return {"slot_id": slot_id, "slot_key": slot_key, "blocked": True, "reason": "Previous publish requires local reconciliation (post-lock check).", "ig_media_id": prev.get("ig_media_id")}
        cross_dup_lock = _check_cross_date_duplicate(root, slot_lock, log)
        if cross_dup_lock:
            return {"slot_id": slot_id, "slot_key": slot_key, "blocked": True, "reason": cross_dup_lock}
        manifest = mf_lock
        slot = slot_lock

        # Live mode requires authenticated client
        api = client or _preflight_client_from_env(env_path)

        # Safeguard 5: Verify username == mochiteaches & check optional token expiration
        try:
            acct = api.get_account()
        except Exception as exc:
            msg = str(exc)
            ev = "token_expired" if ("190" in msg or "token" in msg.lower() or "oauth" in msg.lower()) else "internet_unavailable"
            notify(root, ev, f"MochiTeaches Publish Blocked ({ev})", msg[:200], level="ERROR")
            return {"slot_id": slot_id, "slot_key": slot_key, "blocked": True, "reason": msg}

        actual_user = str(acct.get("username") or "").strip().lower()
        if actual_user != expected_username.strip().lower().lstrip("@"):
            notify(root, "manual_intervention", "MochiTeaches Username Mismatch", f"Expected {expected_username}, got {acct.get('username')}", level="ERROR")
            return {"slot_id": slot_id, "slot_key": slot_key, "blocked": True, "reason": f"Username mismatch: expected '{expected_username}', got '{acct.get('username')}'."}

        # Safeguard 6: Check rolling 24h quota
        quota = api.get_publishing_limit()
        if quota["quota_usage"] >= quota["quota_total"]:
            notify(root, "quota_exceeded", "MochiTeaches Quota Reached", f"{quota['quota_usage']}/{quota['quota_total']}", level="WARNING")
            return {"slot_id": slot_id, "slot_key": slot_key, "blocked": True, "reason": f"Publishing quota reached: {quota['quota_usage']}/{quota['quota_total']}."}

        ctype = slot["content_type"]
        caption = slot.get("caption") or ""
        creation_id: str | None = None

        try:
            if ctype == "reel":
                mp4 = next((f for f in media_files if f.suffix.lower() == ".mp4"), None)
                if not mp4:
                    raise FileNotFoundError("No .mp4 file found in Reel slot.")
                cover_img = next((f for f in media_files if f.suffix.lower() in SUPPORTED_IMAGE_EXTS), None)
                params: dict[str, Any] = {
                    "media_type": "REELS",
                    "upload_type": "resumable",
                    "caption": caption,
                    "share_to_feed": "true",
                }
                if cover_img is not None:
                    with temporary_https_media_host([cover_img], base_https_url=media_base_url, root=root) as url_map:
                        params["cover_url"] = url_map[str(cover_img.resolve())]
                        init = api.create_media_container(params)
                        creation_id = init["id"]
                        upload_uri = init.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{api.version}/{creation_id}"
                        api.upload_resumable_video(upload_uri, mp4)
                        api.wait_until_finished(creation_id, poll_seconds=poll_seconds)
                else:
                    init = api.create_media_container(params)
                    creation_id = init["id"]
                    upload_uri = init.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{api.version}/{creation_id}"
                    api.upload_resumable_video(upload_uri, mp4)
                    api.wait_until_finished(creation_id, poll_seconds=poll_seconds)
                pub = api.publish_container(creation_id)

            elif ctype == "carousel":
                imgs = sorted(f for f in media_files if f.suffix.lower() in SUPPORTED_IMAGE_EXTS)
                if len(imgs) < 2 or len(imgs) > 10:
                    raise ValueError(f"Carousel requires 2-10 ordered images (found {len(imgs)}).")
                with temporary_https_media_host(imgs, base_https_url=media_base_url, root=root) as url_map:
                    child_ids: list[str] = []
                    for img in imgs:
                        child = api.create_media_container({
                            "image_url": url_map[str(img.resolve())],
                            "is_carousel_item": "true",
                        })
                        cid = child["id"]
                        api.wait_until_finished(cid, poll_seconds=poll_seconds)
                        child_ids.append(cid)
                parent = api.create_media_container({
                    "media_type": "CAROUSEL",
                    "children": ",".join(child_ids),
                    "caption": caption,
                })
                creation_id = parent["id"]
                api.wait_until_finished(creation_id, poll_seconds=poll_seconds)
                pub = api.publish_container(creation_id)

            elif ctype == "story":
                img = next((f for f in media_files if f.suffix.lower() in SUPPORTED_IMAGE_EXTS), None)
                if not img:
                    raise FileNotFoundError("No image file found in Story slot.")
                with temporary_https_media_host([img], base_https_url=media_base_url, root=root) as url_map:
                    st = api.create_media_container({
                        "media_type": "STORIES",
                        "image_url": url_map[str(img.resolve())],
                    })
                    creation_id = st["id"]
                    api.wait_until_finished(creation_id, poll_seconds=poll_seconds)
                pub = api.publish_container(creation_id)

            else:
                raise ValueError(f"Unsupported content_type: {ctype}")

            ig_media_id = str(pub["id"])
            meta = api.get_media_info(ig_media_id)
            ts = now_ist().isoformat(timespec="seconds")

            orig_sched = slot.get("scheduled_at_iso")
            rec = {
                "slot_key": slot_key,
                "date": pack_date,
                "slot_id": slot_id,
                "episode_id": slot.get("episode_id"),
                "content_type": ctype,
                "status": "published",
                "ig_media_id": ig_media_id,
                "creation_id": creation_id,
                "permalink": meta.get("permalink"),
                "published_at_ist": ts,
                "publish_method": "automatic",
                "publish_trigger": publish_trigger,
                "timing_override_used": bool(timing_override_used),
                "original_scheduled_at_iso": orig_sched,
                "quota_before": quota,
            }
            _record_log(log, slot_key, rec)
            save_json(_log_path(root), log)
            try:
                sync_published_state(
                    root=root,
                    pack_date=pack_date,
                    slot_id=slot_id,
                    ig_media_id=ig_media_id,
                    creation_id=creation_id,
                    published_at_ist=ts,
                    permalink=meta.get("permalink"),
                    publish_method="automatic",
                    publish_trigger=publish_trigger,
                    timing_override_used=bool(timing_override_used),
                    original_scheduled_at_iso=orig_sched,
                )
            except Exception as sync_exc:
                # Publish ALREADY succeeded on Instagram — NEVER retry publishing!
                # Mark sync_pending in publishing_log so duplicate guard stays active and alert user to reconcile.
                rec["sync_pending"] = True
                rec["sync_error"] = _redact(str(sync_exc), api._secrets)
                _record_log(log, slot_key, rec)
                save_json(_log_path(root), log)
                notify(
                    root,
                    "publish_succeeded_sync_failed",
                    f"Published {slot.get('episode_id')} — Sync Failed!",
                    f"Live ID {ig_media_id}. Do NOT republish; run reconcile --date {pack_date} --slot {slot_id}.",
                    level="CRITICAL",
                    details={"ig_media_id": ig_media_id, "error": rec["sync_error"]},
                )
                return rec
            notify(
                root,
                "publish_success",
                f"Published {slot.get('episode_id')} {ctype.title()}",
                f"{meta.get('permalink') or ig_media_id}",
                details={"ig_media_id": ig_media_id, "slot_id": slot_id},
            )
            return rec

        except UncertainPublishError as ue:
            rec = {
                "slot_key": slot_key,
                "date": pack_date,
                "slot_id": slot_id,
                "episode_id": slot.get("episode_id"),
                "content_type": ctype,
                "status": "uncertain_manual_check_required",
                "creation_id": ue.creation_id,
                "publish_trigger": publish_trigger,
                "timing_override_used": bool(timing_override_used),
                "error": _redact(str(ue), api._secrets),
            }
            _record_log(log, slot_key, rec)
            save_json(_log_path(root), log)
            notify(root, "manual_intervention", "MochiTeaches Uncertain Publish", f"Verify {pack_date}/{slot_id} manually on Instagram before retrying.", level="CRITICAL")
            return rec

        except Exception as exc:
            failure_stage = "pre_publish" if creation_id is None else "post_container_create"
            rec = {
                "slot_key": slot_key,
                "date": pack_date,
                "slot_id": slot_id,
                "episode_id": slot.get("episode_id"),
                "content_type": ctype,
                "status": "failed",
                "failure_stage": failure_stage,
                "creation_id": creation_id,
                "publish_trigger": publish_trigger,
                "timing_override_used": bool(timing_override_used),
                "error": _redact(str(exc), api._secrets),
            }
            _record_log(log, slot_key, rec)
            save_json(_log_path(root), log)
            notify(root, "publish_failed", f"Publish Failed: {pack_date}/{slot_id}", rec["error"][:200], level="ERROR", details={"failure_stage": failure_stage})
            return rec
    finally:
        lock_cm.__exit__(None, None, None)


def sync_published_state(
    root: Path,
    pack_date: str,
    slot_id: str,
    *,
    ig_media_id: str,
    creation_id: str | None = None,
    published_at_ist: str | None = None,
    permalink: str | None = None,
    publish_method: str | None = None,
    publish_trigger: str | None = None,
    timing_override_used: bool = False,
    original_scheduled_at_iso: str | None = None,
) -> dict[str, Any]:
    """Idempotently synchronize manifest, publishing_log, content_calendar,
    relevant content history, and revision_queue after a confirmed publish."""
    pack_dir = root / "daily_content" / pack_date
    mf_path = pack_dir / "manifest.json"
    if not mf_path.exists():
        raise FileNotFoundError(f"manifest.json not found for {pack_date}: {mf_path}")

    manifest = load_json(mf_path)
    slot = next((s for s in manifest.get("slots", []) if s["slot_id"] == slot_id), None)
    if not slot:
        raise ValueError(f"Slot '{slot_id}' not found in {mf_path}.")

    ts = published_at_ist or slot.get("published_at_ist") or now_ist().isoformat(timespec="seconds")
    pub_date = datetime.fromisoformat(ts).astimezone(IST).date()
    pub_iso = pub_date.isoformat()
    ctype = slot["content_type"]
    ep_id = str(slot.get("episode_id") or "").strip()
    slot_key = slot["slot_key"]
    updated_files: list[str] = []

    # 1. manifest.json
    slot["published_confirmed"] = True
    slot["publishing_status"] = "published"
    slot["ig_media_id"] = str(ig_media_id)
    if creation_id:
        slot["creation_id"] = str(creation_id)
    slot["published_at_ist"] = ts
    if permalink:
        slot["permalink"] = permalink
    if publish_trigger:
        slot["publish_trigger"] = publish_trigger
    if timing_override_used:
        slot["timing_override_used"] = True
        slot["original_scheduled_at_iso"] = original_scheduled_at_iso or slot.get("scheduled_at_iso")

    if all(s.get("published_confirmed") or s.get("requires_manual_sticker") for s in manifest.get("slots", [])):
        pack_status = "published"
    elif any(s.get("published_confirmed") for s in manifest.get("slots", [])):
        pack_status = "partially_published"
    else:
        pack_status = "not_published"
    manifest["publishing_status"] = pack_status
    save_json(mf_path, manifest)
    updated_files.append("manifest.json")

    # 2. publishing_log.json (idempotent by slot_key — never duplicates records)
    log_p = _log_path(root)
    log = _load_log(root)
    existing_log = log.get("slots", {}).get(slot_key)
    if not existing_log or existing_log.get("status") != "published" or existing_log.get("ig_media_id") != str(ig_media_id):
        rec = {
            "slot_key": slot_key,
            "date": pack_date,
            "slot_id": slot_id,
            "episode_id": ep_id,
            "content_type": ctype,
            "status": "published",
            "ig_media_id": str(ig_media_id),
            "creation_id": creation_id or (existing_log or {}).get("creation_id"),
            "permalink": permalink or (existing_log or {}).get("permalink"),
            "published_at_ist": ts,
        }
        _record_log(log, slot_key, rec)
        save_json(log_p, log)
        updated_files.append("publishing_log.json")

    # 3. content_calendar.json
    cal_path = root / "content_calendar.json"
    cal: dict[str, Any] = {}
    if cal_path.exists():
        cal = load_json(cal_path)
        published_slots = [s["slot_id"] for s in manifest.get("slots", []) if s.get("published_confirmed")]
        slot_statuses = {
            s["slot_id"]: ("published" if s.get("published_confirmed") else "not_published")
            for s in manifest.get("slots", [])
        }
        matched_pack = False
        for list_key in ("daily_packs", "supplemental_packs"):
            for dp in cal.get(list_key, []):
                if dp.get("date") == pack_date:
                    dp["publishing_status"] = pack_status
                    dp["published_slots"] = published_slots
                    dp["slot_statuses"] = slot_statuses
                    matched_pack = True
                    break
            if matched_pack:
                break
        if matched_pack:
            save_json(cal_path, cal)
            updated_files.append("content_calendar.json")

    intervals = (cal.get("review_intervals_days") if cal else None) or {
        "carousel_reinforce": 1,
        "story_recall": 3,
        "weekly_quiz": 7,
        "difficult_revisit": 14,
    }

    rel_slot_dir = f"daily_content/{pack_date}/{slot_id}"
    rel_pack_dir = f"daily_content/{pack_date}"

    # 4. Relevant content history
    if ctype == "reel":
        is_char_reel = ep_id.upper().startswith("CH") or str(slot.get("series_id") or "") == "character_daily"
        hist_name = "character_history.json" if is_char_reel else "episode_history.json"
        eh_path = root / hist_name
        if eh_path.exists():
            eh = load_json(eh_path)
            matched_ep = None
            for ep in eh.get("episodes", []):
                if str(ep.get("episode_number", "")).upper() == ep_id.upper():
                    matched_ep = ep
                    break
            if matched_ep is not None:
                matched_ep["status"] = "published"
                matched_ep["published_confirmed"] = True
                matched_ep["published_date"] = pub_iso
                matched_ep["published_at_ist"] = ts
                matched_ep["ig_media_id"] = str(ig_media_id)
                if creation_id:
                    matched_ep["creation_id"] = str(creation_id)
                if permalink:
                    matched_ep["permalink"] = permalink
                if publish_method:
                    matched_ep["publish_method"] = publish_method
                save_json(eh_path, eh)
                updated_files.append(hist_name)

    elif ctype == "carousel":
        ch_path = root / "carousel_history.json"
        if ch_path.exists():
            ch = load_json(ch_path)
            matched = False
            for c in ch.get("carousels", []):
                out_dir_norm = str(c.get("output_dir") or "").replace("\\", "/")
                if out_dir_norm == rel_slot_dir or (
                    c.get("scheduled_date") == pack_date and str(c.get("source_episode", "")).upper() == ep_id.upper()
                ):
                    c["status"] = "published"
                    c["published_confirmed"] = True
                    c["published_date"] = pub_iso
                    c["published_at_ist"] = ts
                    c["ig_media_id"] = str(ig_media_id)
                    if creation_id:
                        c["creation_id"] = str(creation_id)
                    if permalink:
                        c["permalink"] = permalink
                    if publish_method:
                        c["publish_method"] = publish_method
                    matched = True
            if not matched:
                ch.setdefault("carousels", []).append({
                    "carousel_id": f"car_{pack_date}_{ep_id.lower()}",
                    "source_episode": ep_id,
                    "output_dir": rel_slot_dir,
                    "scheduled_date": pack_date,
                    "status": "published",
                    "published_confirmed": True,
                    "published_date": pub_iso,
                    "published_at_ist": ts,
                    "ig_media_id": str(ig_media_id),
                    "creation_id": creation_id,
                    "permalink": permalink,
                })
            save_json(ch_path, ch)
            updated_files.append("carousel_history.json")

    elif ctype == "story":
        sh_path = root / "story_history.json"
        if sh_path.exists():
            sh = load_json(sh_path)
            matched = False
            for st in sh.get("stories", []):
                out_dir_norm = str(st.get("output_dir") or "").replace("\\", "/")
                slot_match = st.get("question_slot") == slot_id or st.get("answer_slot") == slot_id
                cross_date_answer = (
                    st.get("answer_slot") == slot_id
                    and str(st.get("answer_scheduled_date") or "") == pack_date
                    and (not ep_id or str(st.get("source_episode") or "").upper() == ep_id.upper())
                )
                cross_date_question = (
                    st.get("question_slot") == slot_id
                    and str(st.get("question_scheduled_date") or "") == pack_date
                    and (not ep_id or str(st.get("source_episode") or "").upper() == ep_id.upper())
                )
                same_ig_id = bool(ig_media_id) and (
                    str(st.get("ig_media_id") or "") == str(ig_media_id)
                    or str(st.get("answer_ig_media_id") or "") == str(ig_media_id)
                    or str(st.get("question_ig_media_id") or "") == str(ig_media_id)
                )
                if same_ig_id or (out_dir_norm == rel_pack_dir and slot_match) or out_dir_norm == rel_slot_dir or cross_date_answer or cross_date_question:
                    if st.get("answer_slot") == slot_id:
                        st["answer_published_confirmed"] = True
                        st["answer_published_at_ist"] = ts
                        st["answer_ig_media_id"] = str(ig_media_id)
                        if permalink:
                            st["answer_permalink"] = permalink
                    if st.get("question_slot") == slot_id:
                        st["question_published_confirmed"] = True
                        st["question_published_at_ist"] = ts
                        st["question_ig_media_id"] = str(ig_media_id)
                        if permalink:
                            st["question_permalink"] = permalink
                    st["status"] = "published"
                    st["published_confirmed"] = True
                    st["published_date"] = pub_iso
                    st["published_at_ist"] = ts
                    st["ig_media_id"] = str(ig_media_id)
                    if creation_id:
                        st["creation_id"] = str(creation_id)
                    if permalink:
                        st["permalink"] = permalink
                    if publish_method:
                        st["publish_method"] = publish_method
                    elif creation_id:
                        st["publish_method"] = "automatic"
                    matched = True
            if not matched:
                inferred_kind = "answer" if "answer" in slot_id.lower() or "2100" in slot_id else ("question" if "question" in slot_id.lower() or "0900" in slot_id else "poll")
                sh.setdefault("stories", []).append({
                    "story_id": f"st_{pack_date}_{slot_id.lower()}",
                    "source_episode": ep_id,
                    "story_kind": inferred_kind,
                    "output_dir": rel_slot_dir,
                    "scheduled_date": pack_date,
                    "status": "published",
                    "published_confirmed": True,
                    "published_date": pub_iso,
                    "published_at_ist": ts,
                    "ig_media_id": str(ig_media_id),
                    "creation_id": creation_id,
                    "permalink": permalink,
                    "publish_method": publish_method or ("automatic" if creation_id else "manual"),
                })
            save_json(sh_path, sh)
            updated_files.append("story_history.json")

    # 5. revision_queue.json
    rq_path = root / "revision_queue.json"
    if rq_path.exists():
        rq = load_json(rq_path)
        rq_changed = False
        if ctype == "reel" and ep_id and not ep_id.upper().startswith("CH"):
            existing_keys = {(it["episode_number"], it["stage"]) for it in rq.get("items", [])}
            slug = None
            eh_path = root / "episode_history.json"
            if eh_path.exists():
                for ep in load_json(eh_path).get("episodes", []):
                    if str(ep.get("episode_number", "")).upper() == ep_id.upper():
                        slug = ep.get("slug")
                        break
            stages = [
                ("day_1_carousel", int(intervals["carousel_reinforce"]), "carousel"),
                ("day_3_story", int(intervals["story_recall"]), "story"),
                ("day_7_weekly_quiz", int(intervals["weekly_quiz"]), "weekly_quiz"),
                ("day_14_revisit", int(intervals["difficult_revisit"]), "revisit"),
            ]
            for stage, delta, target_type in stages:
                if (ep_id, stage) not in existing_keys:
                    rq.setdefault("items", []).append({
                        "episode_number": ep_id,
                        "slug": slug,
                        "stage": stage,
                        "target_format": target_type,
                        "published_date": pub_iso,
                        "due_date": (pub_date + timedelta(days=delta)).isoformat(),
                        "status": "pending",
                        "completed_date": None,
                    })
                    rq_changed = True
        elif ctype == "carousel" and ep_id:
            for it in rq.get("items", []):
                if it.get("episode_number", "").upper() == ep_id.upper() and it.get("stage") == "day_1_carousel" and it.get("status") != "completed":
                    it["status"] = "completed"
                    it["completed_date"] = pub_iso
                    rq_changed = True
        elif ctype == "story" and ep_id:
            for it in rq.get("items", []):
                if it.get("episode_number", "").upper() == ep_id.upper() and it.get("stage") == "day_3_story" and it.get("status") != "completed":
                    it["status"] = "completed"
                    it["completed_date"] = pub_iso
                    rq_changed = True
        if rq_changed:
            save_json(rq_path, rq)
            updated_files.append("revision_queue.json")

    return {
        "synced": True,
        "date": pack_date,
        "slot_id": slot_id,
        "episode_id": ep_id,
        "pack_publishing_status": pack_status,
        "updated_files": updated_files,
    }


def reconcile_slot(root: Path, pack_date: str, slot_id: str) -> dict[str, Any]:
    """Reconcile an already-published slot across all tracking files without calling Instagram API."""
    mf = load_json(root / "daily_content" / pack_date / "manifest.json")
    slot = next((s for s in mf.get("slots", []) if s["slot_id"] == slot_id), None)
    if not slot:
        raise ValueError(f"Slot '{slot_id}' not found in manifest for {pack_date}.")
    log_entry = _load_log(root).get("slots", {}).get(slot["slot_key"], {})
    ig_media_id = slot.get("ig_media_id") or log_entry.get("ig_media_id")
    if not ig_media_id:
        raise ValueError(f"Slot '{slot_id}' has no confirmed ig_media_id to reconcile.")
    return sync_published_state(
        root=root,
        pack_date=pack_date,
        slot_id=slot_id,
        ig_media_id=str(ig_media_id),
        creation_id=slot.get("creation_id") or log_entry.get("creation_id"),
        published_at_ist=slot.get("published_at_ist") or log_entry.get("published_at_ist"),
        permalink=slot.get("permalink") or log_entry.get("permalink"),
    )


# ---------------------------------------------------------------------------
# High-Level CLI Commands
# ---------------------------------------------------------------------------
def cmd_preview_schedule(root: Path) -> dict[str, Any]:
    tasks_cfg = root / "mochi_studio_v2" / "config" / "windows_tasks.json"
    tasks = load_json(tasks_cfg)["tasks"] if tasks_cfg.exists() else []
    cal_path = root / "content_calendar.json"
    cal = load_json(cal_path) if cal_path.exists() else {"daily_packs": []}
    cf = _find_cloudflared()
    return {
        "timezone": "Asia/Kolkata",
        "today_ist": today_ist_iso(),
        "cloudflared_installed": cf is not None,
        "cloudflared_path": cf,
        "image_jpeg_conversion": "enabled (staging copies only; originals preserved)",
        "scheduled_tasks_active": False,
        "windows_task_plan": tasks,
        "prepared_daily_packs": cal.get("daily_packs", []),
    }


def cmd_show_status(root: Path) -> dict[str, Any]:
    log = _load_log(root)
    cal = load_json(root / "content_calendar.json") if (root / "content_calendar.json").exists() else {"daily_packs": []}
    slots = log.get("slots", {})
    return {
        "today_ist": today_ist_iso(),
        "default_mode": "dry_run",
        "daily_packs": cal.get("daily_packs", []),
        "confirmed_published_count": sum(1 for v in slots.values() if v.get("status") == "published"),
        "uncertain_count": sum(1 for v in slots.values() if v.get("status") == "uncertain_manual_check_required"),
        "failed_count": sum(1 for v in slots.values() if v.get("status") == "failed"),
        "slots": slots,
    }


def classify_publish_results(results: list[dict[str, Any]]) -> tuple[str, int]:
    """Map publish-approved slot outcomes to explicit Task Scheduler exit codes.

    Exit codes:
      0 = published (or dry_run preview / empty no-op)
      1 = failed (genuine error; check failure_stage before retrying)
      2 = uncertain (uncertain_manual_check_required or sync_pending — reconcile manually!)
      3 = skipped_or_blocked (intentional safe skip or safety-gate block)
    """
    if not results:
        return "dry_run", 0
    if any(r.get("status") == "uncertain_manual_check_required" or r.get("sync_pending") for r in results):
        return "uncertain", 2
    if any(r.get("status") == "failed" or r.get("error") for r in results):
        return "failed", 1
    if any(r.get("status") == "published" for r in results):
        return "published", 0
    if all(r.get("mode") == "dry_run" for r in results):
        return "dry_run", 0
    if any(r.get("skipped") or r.get("blocked") for r in results):
        return "skipped_or_blocked", 3
    return "ok", 0


def main() -> None:
    ap = argparse.ArgumentParser(description="MochiTeaches Direct Instagram Publishing Engine")
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    ap.add_argument("--env-file", default=str(DEFAULT_ENV_PATH))
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("test-instagram")
    sub.add_parser("preview-schedule")

    sp_app = sub.add_parser("approve")
    sp_app.add_argument("date")

    sp_pub = sub.add_parser("publish-approved")
    sp_pub.add_argument("--date", default=None)
    sp_pub.add_argument("--slot", default=None)
    sp_pub.add_argument("--live", action="store_true", help="Enable live API POST (also requires --confirm-publish)")
    sp_pub.add_argument("--confirm-publish", action="store_true", help="Explicit confirmation for live publishing")
    sp_pub.add_argument("--media-base-url", default=None, help="Optional HTTPS base URL for approved image hosting")
    sp_pub.add_argument("--max-delay-minutes", type=int, default=None, help="Skip if missed by more than N minutes or block if >5 min early")

    sp_rec = sub.add_parser("reconcile")
    sp_rec.add_argument("--date", required=True)
    sp_rec.add_argument("--slot", required=True)

    sub.add_parser("status")

    args = ap.parse_args()
    root = Path(args.root).resolve()

    if args.cmd == "test-instagram":
        sys.exit(run_check(Path(args.env_file), prompt_if_missing=False, expected_username=EXPECTED_USERNAME))
    elif args.cmd == "preview-schedule":
        out = cmd_preview_schedule(root)
    elif args.cmd == "approve":
        from content_engine import cmd_approve

        out = cmd_approve(root, args.date)
    elif args.cmd == "publish-approved":
        t_date = args.date or today_ist_iso()
        mf_path = root / "daily_content" / t_date / "manifest.json"
        exit_code = 0
        if not mf_path.exists():
            out = {"date": t_date, "error": f"No manifest.json found for {t_date}.", "mode": "dry_run", "outcome": "failed", "exit_code": 1}
            exit_code = 1
        else:
            mf = load_json(mf_path)
            target_slots = [args.slot] if args.slot else [s["slot_id"] for s in mf.get("slots", [])]
            results = [
                publish_slot(
                    root,
                    t_date,
                    sid,
                    live=args.live,
                    confirm_publish=args.confirm_publish,
                    media_base_url=args.media_base_url,
                    env_path=Path(args.env_file),
                    max_delay_minutes=args.max_delay_minutes,
                )
                for sid in target_slots
            ]
            outcome, exit_code = classify_publish_results(results)
            out = {
                "date": t_date,
                "mode": "live" if (args.live and args.confirm_publish) else "dry_run",
                "outcome": outcome,
                "exit_code": exit_code,
                "results": results,
            }
        print(json.dumps(out, indent=2, ensure_ascii=False))
        sys.exit(exit_code)
    elif args.cmd == "reconcile":
        out = reconcile_slot(root, args.date, args.slot)
    elif args.cmd == "status":
        out = cmd_show_status(root)
    else:
        raise ValueError(args.cmd)

    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
