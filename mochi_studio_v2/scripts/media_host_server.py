#!/usr/bin/env python3
"""Isolated loopback-only temporary media host server for MochiTeaches.

Designed to sit behind Tailscale Funnel HTTPS :8443 (or Cloudflare Quick Tunnel)
without EVER exposing the approval dashboard (127.0.0.1:4788), project root,
manifests, logs, backups, or .env.instagram.

Security invariants:
- Binds strictly to 127.0.0.1 (prefers port 4799; falls back to unused loopback port).
- Serves ONLY GET and HEAD for explicitly registered in-memory random tokens
  (>=192 bits of entropy via secrets.token_urlsafe(24)) under /media/<token>.jpg.
- Rejects directory listings, uploads, query-based paths, path traversal,
  symlink escapes, and any non-allowlisted route with 404/405/410.
- Converts staged images to verified baseline RGB JPEG in a dedicated temp dir
  and leaves original source files untouched.
- Enforces per-token expiry AND an independent maximum session lifetime timer.
- Never logs full media tokens, URLs, or credentials.
"""

from __future__ import annotations

import hashlib
import http.server
import io
import os
import secrets
import shutil
import socket
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

DEFAULT_PORT = 4799
SUPPORTED_IMAGE_EXTS = {".png", ".jpg", ".jpeg"}


def _prepare_baseline_rgb_jpeg(src: Path, dst_dir: Path, stem: str) -> tuple[Path, int, int]:
    """Convert any PNG/JPEG into a clean, baseline, non-progressive RGB JPEG."""
    dst = dst_dir / f"{stem}.jpg"
    with Image.open(src) as im:
        if im.mode in ("RGBA", "LA", "PA"):
            bg = Image.new("RGB", im.size, (245, 239, 224))
            rgba = im.convert("RGBA")
            bg.paste(rgba, mask=rgba.split()[3])
            rgb = bg
        else:
            rgb = im.convert("RGB")
        rgb.save(dst, format="JPEG", quality=92, optimize=False, progressive=False)
        width, height = rgb.size
    with Image.open(dst) as check_im:
        if check_im.format != "JPEG" or check_im.mode != "RGB":
            raise ValueError(f"Baseline RGB JPEG check failed for {dst}: {check_im.format}/{check_im.mode}")
    return dst, width, height


def _safe_is_within(child: Path, parent: Path) -> bool:
    """True only when resolved child sits strictly inside resolved parent (blocks symlinks/traversal)."""
    try:
        if child.is_symlink():
            return False
        child_res = child.resolve(strict=True)
        parent_res = parent.resolve(strict=True)
        child_res.relative_to(parent_res)
        return True
    except (ValueError, OSError):
        return False


def _find_loopback_port(preferred: int = DEFAULT_PORT) -> int:
    """Return preferred loopback port if free, else an OS-assigned unused loopback port."""
    for candidate in (preferred, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 0)
            try:
                s.bind(("127.0.0.1", candidate))
                return int(s.getsockname()[1])
            except OSError:
                continue
    raise RuntimeError("Unable to bind an unused loopback port on 127.0.0.1.")


@dataclass
class StagedMediaEntry:
    token_hash: str
    staged_path: Path
    content_type: str
    content_length: int
    sha256: str
    width: int
    height: int
    expires_at: float
    source_label: str


class IsolatedMediaServer:
    """Loopback-only HTTP server exposing an explicit in-memory token allowlist."""

    def __init__(
        self,
        *,
        preferred_port: int = DEFAULT_PORT,
        token_ttl_seconds: float = 300.0,
        max_session_seconds: float = 600.0,
    ) -> None:
        self.preferred_port = int(preferred_port)
        self.token_ttl_seconds = max(1.0, float(token_ttl_seconds))
        self.max_session_seconds = max(1.0, float(max_session_seconds))
        self._tmp_dir: Path | None = None
        self._server: http.server.ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._watchdog: threading.Timer | None = None
        self._lock = threading.Lock()
        self._entries: dict[str, StagedMediaEntry] = {}  # exact path "/media/<token>.jpg" -> entry
        self._expired_paths: set[str] = set()
        self._stopped = False
        self._started_at: float | None = None
        self.port: int | None = None
        self.local_base: str | None = None

    @staticmethod
    def _redact_token(token: str) -> str:
        return f"<tok:{token[:4]}…{len(token)}c>" if len(token) > 6 else "<tok:redacted>"

    def start(self, approved_files: list[Path], *, port_override: int | None = None) -> dict[str, str]:
        """Stage approved image files and start the loopback HTTP server.

        Returns a dict mapping resolved source path string -> relative route ("/media/<token>.jpg").
        """
        if self._server is not None:
            raise RuntimeError("IsolatedMediaServer is already running.")

        tmp_dir = Path(tempfile.mkdtemp(prefix="mochi_media_stage_"))
        self._tmp_dir = tmp_dir
        routes: dict[str, str] = {}
        now_m = time.monotonic()

        try:
            for idx, src in enumerate(approved_files):
                if src.is_symlink():
                    raise ValueError(f"Refusing symlink source file: {src.name}")
                if not src.is_file():
                    raise FileNotFoundError(f"Media file not found: {src}")
                if src.suffix.lower() not in SUPPORTED_IMAGE_EXTS:
                    raise ValueError(f"Unsupported image extension for media server: {src.suffix}")

                dst, w, h = _prepare_baseline_rgb_jpeg(src, tmp_dir, f"img_{idx:02d}")
                raw = dst.read_bytes()
                sha = hashlib.sha256(raw).hexdigest()
                token = secrets.token_urlsafe(24)  # 192 bits of entropy
                rel_route = f"/media/{token}.jpg"
                with self._lock:
                    self._entries[rel_route] = StagedMediaEntry(
                        token_hash=hashlib.sha256(token.encode("ascii")).hexdigest(),
                        staged_path=dst,
                        content_type="image/jpeg",
                        content_length=len(raw),
                        sha256=sha,
                        width=w,
                        height=h,
                        expires_at=now_m + self.token_ttl_seconds,
                        source_label=src.name,
                    )
                routes[str(src.resolve())] = rel_route

            chosen_port = int(port_override) if port_override is not None else _find_loopback_port(self.preferred_port)
            parent = self

            class _Handler(http.server.BaseHTTPRequestHandler):
                protocol_version = "HTTP/1.1"

                def log_message(self, format: str, *args: Any) -> None:
                    return  # Never log tokens or URLs

                def _send_empty(self, status: int, body: bytes = b"") -> None:
                    self.send_response(status)
                    self.send_header("Content-Type", "text/plain; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    if body and self.command != "HEAD":
                        self.wfile.write(body)

                def _handle_read(self, head_only: bool) -> None:
                    # Reject raw query strings or traversal sequences immediately
                    raw_path = self.path
                    if "?" in raw_path or "#" in raw_path or ".." in raw_path or "\\" in raw_path or "%2e" in raw_path.lower() or "%2f" in raw_path.lower() or "%5c" in raw_path.lower():
                        self._send_empty(404, b"Not found\n")
                        return
                    if not raw_path.startswith("/media/") or not raw_path.endswith(".jpg") or raw_path.count("/") != 2:
                        self._send_empty(404, b"Not found\n")
                        return

                    entry, state = parent._lookup(raw_path)
                    if state == "expired":
                        self._send_empty(410, b"Gone\n")
                        return
                    if state != "ok" or entry is None or parent._tmp_dir is None:
                        self._send_empty(404, b"Not found\n")
                        return
                    if not _safe_is_within(entry.staged_path, parent._tmp_dir):
                        self._send_empty(404, b"Not found\n")
                        return

                    try:
                        data = entry.staged_path.read_bytes()
                    except OSError:
                        self._send_empty(404, b"Not found\n")
                        return

                    self.send_response(200)
                    self.send_header("Content-Type", entry.content_type)
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("Cache-Control", "no-store, max-age=0")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    if not head_only:
                        self.wfile.write(data)

                def do_GET(self) -> None:
                    self._handle_read(head_only=False)

                def do_HEAD(self) -> None:
                    self._handle_read(head_only=True)

                def do_POST(self) -> None:
                    self._send_empty(405, b"Method Not Allowed\n")

                def do_PUT(self) -> None:
                    self._send_empty(405, b"Method Not Allowed\n")

                def do_DELETE(self) -> None:
                    self._send_empty(405, b"Method Not Allowed\n")

                def do_PATCH(self) -> None:
                    self._send_empty(405, b"Method Not Allowed\n")

            server = http.server.ThreadingHTTPServer(("127.0.0.1", chosen_port), _Handler)
            self._server = server
            self.port = int(server.server_address[1])
            self.local_base = f"http://127.0.0.1:{self.port}"
            self._started_at = now_m
            self._stopped = False

            t = threading.Thread(target=server.serve_forever, daemon=True, name="mochi-isolated-media")
            t.start()
            self._thread = t

            # Independent maximum session lifetime fail-safe
            wd = threading.Timer(self.max_session_seconds, self.stop)
            wd.daemon = True
            wd.start()
            self._watchdog = wd
            return routes
        except Exception:
            self.stop()
            raise

    def _lookup(self, rel_route: str) -> tuple[StagedMediaEntry | None, str]:
        with self._lock:
            if self._stopped:
                return None, "expired"
            if rel_route in self._expired_paths:
                return None, "expired"
            entry = self._entries.get(rel_route)
            if entry is None:
                return None, "missing"
            if time.monotonic() >= entry.expires_at:
                self._entries.pop(rel_route, None)
                self._expired_paths.add(rel_route)
                return None, "expired"
            return entry, "ok"

    def revoke_all(self) -> None:
        with self._lock:
            self._expired_paths.update(self._entries.keys())
            self._entries.clear()

    def metadata_for_route(self, rel_route: str) -> dict[str, Any] | None:
        with self._lock:
            e = self._entries.get(rel_route)
            if not e:
                return None
            return {
                "content_type": e.content_type,
                "content_length": e.content_length,
                "sha256": e.sha256,
                "width": e.width,
                "height": e.height,
                "source_label": e.source_label,
            }

    def stop(self) -> None:
        with self._lock:
            if self._stopped and self._server is None and self._tmp_dir is None:
                return
            self._stopped = True
            self._expired_paths.update(self._entries.keys())
            self._entries.clear()
            wd = self._watchdog
            self._watchdog = None
            srv = self._server
            self._server = None
            tmp_dir = self._tmp_dir
            self._tmp_dir = None

        if wd is not None:
            wd.cancel()
        if srv is not None:
            try:
                srv.shutdown()
            except Exception:
                pass
            try:
                srv.server_close()
            except Exception:
                pass
        if tmp_dir is not None and tmp_dir.exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)

    def __enter__(self) -> "IsolatedMediaServer":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.stop()


def generate_synthetic_dummy_images(out_dir: Path) -> list[dict[str, Any]]:
    """Generate 9 harmless synthetic test images (no production content):
    - 7 carousel slides at 1080x1350
    - 1 Story frame at 1080x1920
    - 1 Reel cover at 1080x1920
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    specs: list[tuple[str, tuple[int, int], tuple[int, int, int]]] = [
        (f"dummy_carousel_{i:02d}.png", (1080, 1350), (245 - i * 8, 235 - i * 5, 220))
        for i in range(1, 8)
    ]
    specs.append(("dummy_story_01.png", (1080, 1920), (233, 185, 73)))
    specs.append(("dummy_reel_cover.png", (1080, 1920), (63, 106, 101)))

    created: list[dict[str, Any]] = []
    for name, (w, h), bg_rgb in specs:
        fp = out_dir / name
        im = Image.new("RGBA", (w, h), (*bg_rgb, 255))
        draw = ImageDraw.Draw(im)
        draw.rectangle((48, 48, w - 48, h - 48), outline=(37, 55, 74, 255), width=10)
        draw.text((100, h // 2 - 40), f"SYNTHETIC TEST ONLY\n{name}\n{w}x{h}", fill=(45, 41, 38, 255))
        im.save(fp, "PNG")
        created.append({"path": fp, "name": name, "width": w, "height": h})
    return created


if __name__ == "__main__":
    # Safe local self-check only (no Funnel, no production files)
    dummy_root = Path(tempfile.mkdtemp(prefix="mochi_dummy_imgs_"))
    try:
        items = generate_synthetic_dummy_images(dummy_root)
        srv = IsolatedMediaServer(preferred_port=DEFAULT_PORT, token_ttl_seconds=60.0, max_session_seconds=120.0)
        try:
            rmap = srv.start([x["path"] for x in items])
            print(f"Started isolated loopback media server at {srv.local_base} with {len(rmap)} synthetic images.")
        finally:
            srv.stop()
            print("Stopped and cleaned up cleanly.")
    finally:
        shutil.rmtree(dummy_root, ignore_errors=True)
