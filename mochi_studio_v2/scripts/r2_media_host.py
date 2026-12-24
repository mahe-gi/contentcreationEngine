#!/usr/bin/env python3
"""Private Cloudflare R2 temporary media hosting provider for MochiTeaches.

Uses the official Cloudflare R2 S3-compatible API via boto3 with AWS Signature
Version 4 (``s3v4``) and short-lived presigned HTTPS GET URLs.

Security & safety invariants:
- Bucket stays strictly PRIVATE (never enables public access or r2.dev).
- Manages objects ONLY under the dedicated ``mochiteaches-staging/<session>/``
  prefix; never lists, modifies, or deletes unrelated objects in the bucket.
- Converts staged images into clean baseline RGB JPEG files in an isolated temp
  directory while leaving original PNG files untouched.
- Never prints or logs Access Keys, Secret Keys, or full presigned URLs.
- Tracks pending staging keys in ``logs/r2_pending_cleanup.json`` so interrupted
  sessions can be safely cleaned up later without affecting unrelated objects.
- A cleanup failure after a confirmed Instagram publish never raises into the
  publishing path (never triggers duplicate publishing).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import shutil
import tempfile
import time
import urllib.parse
import urllib.request
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

from automation_core import atomic_write_json, load_json_safe
from media_host_server import SUPPORTED_IMAGE_EXTS, _prepare_baseline_rgb_jpeg
from meta_ig_check import load_env_file

DEFAULT_ROOT = Path(__file__).resolve().parent.parent.parent
IST = timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata")
from channel_config import get_r2_bucket as _cfg_r2_bucket, get_r2_staging_prefix as _cfg_r2_prefix
STAGING_PREFIX = _cfg_r2_prefix(DEFAULT_ROOT)
DEFAULT_BUCKET = _cfg_r2_bucket(DEFAULT_ROOT)
DEFAULT_REGION = "auto"
DEFAULT_PRESIGN_SECONDS = 3600  # 60 minutes
PENDING_CLEANUP_REL = Path("logs") / "r2_pending_cleanup.json"


def _now_iso() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


def redact_r2_text(text: str, extra_secrets: list[str] | None = None) -> str:
    """Strip credentials and signed query parameters from error/log strings."""
    out = str(text or "")
    for sec in extra_secrets or []:
        if sec and len(sec) >= 6:
            out = out.replace(sec, "[REDACTED]")
    out = re.sub(
        r"(X-Amz-Signature|X-Amz-Credential|X-Amz-Security-Token|R2_SECRET_ACCESS_KEY|R2_ACCESS_KEY_ID)=[^&\s\"']+",
        r"\1=[REDACTED]",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"(https://[^\s\"']+\.r2\.cloudflarestorage\.com/[^\s\"'?]+)\?[^\s\"']+",
        r"\1?[REDACTED_SIG]",
        out,
        flags=re.IGNORECASE,
    )
    return out


@dataclass
class R2Config:
    access_key_id: str
    secret_access_key: str
    endpoint_url: str
    bucket: str = DEFAULT_BUCKET
    region: str = DEFAULT_REGION
    staging_prefix: str = STAGING_PREFIX
    presign_seconds: int = DEFAULT_PRESIGN_SECONDS

    @property
    def secrets(self) -> list[str]:
        return [s for s in (self.access_key_id, self.secret_access_key) if s]

    def validate(self) -> None:
        if not self.access_key_id or not self.secret_access_key:
            raise RuntimeError("Missing R2_ACCESS_KEY_ID or R2_SECRET_ACCESS_KEY in .env.r2.")
        if not self.endpoint_url or not self.endpoint_url.startswith("https://"):
            raise RuntimeError("R2_ENDPOINT_URL must be configured and start with https://.")
        parsed = urllib.parse.urlsplit(self.endpoint_url)
        if not parsed.hostname:
            raise RuntimeError("R2_ENDPOINT_URL is malformed (missing hostname).")
        if not self.bucket:
            raise RuntimeError("R2_BUCKET must be configured.")
        if not self.staging_prefix.startswith(STAGING_PREFIX) or ".." in self.staging_prefix:
            raise RuntimeError(f"Unsafe staging prefix {self.staging_prefix!r}; must start with {STAGING_PREFIX!r}.")


def load_r2_config(env_path: Path | None = None, *, root: Path = DEFAULT_ROOT) -> R2Config:
    """Load R2 configuration from os.environ overriding .env.r2 (never prints secrets)."""
    ep = env_path or (root / ".env.r2")
    vals = load_env_file(ep) if ep.is_file() else {}

    def _get(key: str, default: str = "") -> str:
        return (os.environ.get(key) or vals.get(key) or default).strip()

    endpoint = _get("R2_ENDPOINT_URL").rstrip("/")
    # If the user pasted a bucket-suffixed endpoint, normalize to account endpoint
    bucket = _get("R2_BUCKET", DEFAULT_BUCKET)
    if bucket and endpoint.endswith(f"/{bucket}"):
        endpoint = endpoint[: -(len(bucket) + 1)]

    cfg = R2Config(
        access_key_id=_get("R2_ACCESS_KEY_ID"),
        secret_access_key=_get("R2_SECRET_ACCESS_KEY"),
        endpoint_url=endpoint,
        bucket=bucket,
        region=_get("R2_REGION", DEFAULT_REGION),
        presign_seconds=max(30, min(int(_get("R2_PRESIGN_SECONDS", str(DEFAULT_PRESIGN_SECONDS))), 86400)),
    )
    cfg.validate()
    return cfg


def r2_env_has_keys(root: Path = DEFAULT_ROOT) -> dict[str, bool]:
    """Return presence booleans only (never secret values) for dashboard health UI."""
    ep = root / ".env.r2"
    vals = load_env_file(ep) if ep.is_file() else {}
    return {
        "env_file_exists": ep.is_file(),
        "R2_ACCESS_KEY_ID": bool((os.environ.get("R2_ACCESS_KEY_ID") or vals.get("R2_ACCESS_KEY_ID") or "").strip()),
        "R2_SECRET_ACCESS_KEY": bool((os.environ.get("R2_SECRET_ACCESS_KEY") or vals.get("R2_SECRET_ACCESS_KEY") or "").strip()),
        "R2_ENDPOINT_URL": bool((os.environ.get("R2_ENDPOINT_URL") or vals.get("R2_ENDPOINT_URL") or "").strip()),
        "R2_BUCKET": bool((os.environ.get("R2_BUCKET") or vals.get("R2_BUCKET") or "").strip()),
    }


def make_r2_client(cfg: R2Config, *, connect_timeout: int = 10, read_timeout: int = 30, max_attempts: int = 3):
    """Build a boto3 S3 client pinned to AWS SigV4 with bounded timeouts & retries."""
    try:
        import boto3
        from botocore.config import Config
    except ImportError as exc:
        raise RuntimeError("boto3 is not installed in the project virtual environment.") from exc

    bcfg = Config(
        signature_version="s3v4",
        region_name=cfg.region or "auto",
        connect_timeout=connect_timeout,
        read_timeout=read_timeout,
        retries={"max_attempts": max_attempts, "mode": "standard"},
        s3={"addressing_style": "path"},
    )
    return boto3.client(
        "s3",
        endpoint_url=cfg.endpoint_url,
        aws_access_key_id=cfg.access_key_id,
        aws_secret_access_key=cfg.secret_access_key,
        config=bcfg,
    )


def _pending_path(root: Path) -> Path:
    return root / PENDING_CLEANUP_REL


def _track_pending_keys(root: Path, session_id: str, keys: list[str], bucket: str) -> None:
    if not keys:
        return
    p = _pending_path(root)
    data = load_json_safe(p, {"sessions": {}})
    data.setdefault("sessions", {})[session_id] = {
        "bucket": bucket,
        "keys": list(keys),
        "created_at_ist": _now_iso(),
    }
    atomic_write_json(p, data, stamp_updated=True)


def _clear_pending_keys(root: Path, session_id: str) -> None:
    p = _pending_path(root)
    if not p.exists():
        return
    data = load_json_safe(p, {"sessions": {}})
    if session_id in (data.get("sessions") or {}):
        data["sessions"].pop(session_id, None)
        atomic_write_json(p, data, stamp_updated=True)


def _safe_delete_keys(s3_client: Any, bucket: str, keys: list[str], secrets_list: list[str]) -> tuple[list[str], list[str]]:
    """Delete ONLY keys strictly inside ``mochiteaches-staging/``. Returns (deleted, errors)."""
    deleted: list[str] = []
    errors: list[str] = []
    for key in keys:
        if not key.startswith(STAGING_PREFIX) or ".." in key:
            errors.append(f"Refused unsafe delete key outside {STAGING_PREFIX}")
            continue
        try:
            s3_client.delete_object(Bucket=bucket, Key=key)
            deleted.append(key)
        except Exception as exc:
            errors.append(redact_r2_text(str(exc), secrets_list))
    return deleted, errors


def cleanup_pending_r2_sessions(
    root: Path = DEFAULT_ROOT,
    *,
    env_path: Path | None = None,
    s3_client: Any = None,
) -> dict[str, Any]:
    """Best-effort cleanup for any interrupted R2 staging sessions tracked locally."""
    p = _pending_path(root)
    if not p.exists():
        return {"cleaned_sessions": 0, "deleted_objects": 0, "errors": []}
    data = load_json_safe(p, {"sessions": {}})
    sessions = dict(data.get("sessions") or {})
    if not sessions:
        return {"cleaned_sessions": 0, "deleted_objects": 0, "errors": []}

    cfg = load_r2_config(env_path, root=root) if s3_client is None else None
    client = s3_client or make_r2_client(cfg)  # type: ignore[arg-type]
    sec = cfg.secrets if cfg else []

    cleaned = 0
    total_del = 0
    all_errs: list[str] = []
    for sid, rec in sessions.items():
        bucket = str(rec.get("bucket") or (cfg.bucket if cfg else DEFAULT_BUCKET))
        keys = [str(k) for k in (rec.get("keys") or [])]
        deleted, errs = _safe_delete_keys(client, bucket, keys, sec)
        total_del += len(deleted)
        if not errs:
            _clear_pending_keys(root, sid)
            cleaned += 1
        else:
            all_errs.extend(errs)
    return {"cleaned_sessions": cleaned, "deleted_objects": total_del, "errors": all_errs}


def _verify_staged_https_jpeg(url: str, expected_sha256: str, timeout: float = 12.0) -> None:
    if not url.startswith("https://"):
        raise ValueError("Presigned R2 URL must use https://")
    req = urllib.request.Request(url, headers={"User-Agent": "MochiTeaches-R2-Preflight/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        if resp.status != 200:
            raise RuntimeError(f"R2 preflight returned HTTP {resp.status}")
        ctype = (resp.headers.get("Content-Type") or "").lower()
        if "jpeg" not in ctype:
            raise RuntimeError(f"R2 preflight invalid Content-Type: {ctype!r}")
        body = resp.read()
        if not body.startswith(b"\xff\xd8\xff") or len(body) < 128:
            raise RuntimeError("R2 preflight invalid JPEG magic bytes or truncated body")
        if hashlib.sha256(body).hexdigest() != expected_sha256:
            raise RuntimeError("R2 preflight SHA-256 mismatch")


@contextmanager
def r2_media_host(
    approved_files: list[Path],
    *,
    root: Path = DEFAULT_ROOT,
    env_path: Path | None = None,
    presign_seconds: int | None = None,
    s3_client: Any = None,
    verify_download: bool = True,
    diagnostics_out: dict[str, Any] | None = None,
) -> Iterator[dict[str, str]]:
    """Stage approved image files to private Cloudflare R2 under a unique random
    session prefix, yield presigned HTTPS GET URLs, and clean up strictly those
    uploaded objects in a ``finally`` block.

    Cleanup failures are recorded in ``logs/r2_pending_cleanup.json`` and inside
    ``diagnostics_out`` WITHOUT masking a confirmed publish outcome.
    """
    cfg = load_r2_config(env_path, root=root) if s3_client is None else R2Config(
        access_key_id="mock",
        secret_access_key="mock",
        endpoint_url="https://mock.r2.cloudflarestorage.com",
        bucket=DEFAULT_BUCKET,
    )
    ttl = int(presign_seconds if presign_seconds is not None else cfg.presign_seconds)
    client = s3_client or make_r2_client(cfg)
    session_id = f"{datetime.now(IST).strftime('%Y%m%d_%H%M%S')}_{secrets.token_hex(8)}"
    session_prefix = f"{STAGING_PREFIX}{session_id}/"
    tmp_dir = Path(tempfile.mkdtemp(prefix="mochi_r2_stage_"))
    uploaded_keys: list[str] = []
    url_map: dict[str, str] = {}
    diag: dict[str, Any] = {
        "provider": "r2",
        "bucket": cfg.bucket,
        "session_id": session_id,
        "started_at_ist": _now_iso(),
        "uploaded_count": 0,
        "deleted_count": 0,
        "cleanup_ok": False,
        "cleanup_errors": [],
        "verified": False,
    }
    t0 = time.time()
    upload_ms = 0.0
    presign_ms = 0.0

    try:
        staged_specs: list[tuple[Path, Path, str, str, int, int]] = []
        for idx, src in enumerate(approved_files):
            if src.is_symlink():
                raise ValueError(f"Refusing symlink source file: {src.name}")
            if not src.is_file():
                raise FileNotFoundError(f"Media file not found: {src}")
            if src.suffix.lower() not in SUPPORTED_IMAGE_EXTS:
                raise ValueError(f"Unsupported image extension for R2 hosting: {src.suffix}")
            dst, w, h = _prepare_baseline_rgb_jpeg(src, tmp_dir, f"img_{idx:02d}")
            raw = dst.read_bytes()
            sha = hashlib.sha256(raw).hexdigest()
            obj_key = f"{session_prefix}{secrets.token_urlsafe(24)}.jpg"
            staged_specs.append((src, dst, obj_key, sha, w, h))

        # Upload all images with bounded retry
        ut0 = time.time()
        for src, dst, obj_key, _sha, _w, _h in staged_specs:
            last_exc: Exception | None = None
            for attempt in range(1, 3):
                try:
                    raw_bytes = dst.read_bytes()
                    client.put_object(
                        Bucket=cfg.bucket,
                        Key=obj_key,
                        Body=raw_bytes,
                        ContentType="image/jpeg",
                        CacheControl="no-store",
                    )
                    uploaded_keys.append(obj_key)
                    last_exc = None
                    break
                except Exception as exc:
                    last_exc = exc
                    if attempt < 2:
                        time.sleep(1.0)
            if last_exc is not None:
                raise RuntimeError(f"R2 upload failed for {src.name}: {redact_r2_text(str(last_exc), cfg.secrets)}")
        upload_ms = round((time.time() - ut0) * 1000, 1)
        diag["uploaded_count"] = len(uploaded_keys)
        diag["upload_ms"] = upload_ms
        _track_pending_keys(root, session_id, uploaded_keys, cfg.bucket)

        # Generate presigned HTTPS GET URLs
        pt0 = time.time()
        for src, _dst, obj_key, sha, _w, _h in staged_specs:
            signed_url = client.generate_presigned_url(
                ClientMethod="get_object",
                Params={"Bucket": cfg.bucket, "Key": obj_key},
                ExpiresIn=ttl,
            )
            if not str(signed_url).startswith("https://"):
                raise RuntimeError("R2 presigned URL did not use https://")
            if verify_download:
                _verify_staged_https_jpeg(str(signed_url), sha)
            url_map[str(src.resolve())] = str(signed_url)
        presign_ms = round((time.time() - pt0) * 1000, 1)
        diag["presign_and_verify_ms"] = presign_ms
        diag["verified"] = True
        diag["readiness_s"] = round(time.time() - t0, 2)
        diag["presign_ttl_s"] = ttl

        yield url_map
    finally:
        # Always remove local staging dir
        shutil.rmtree(tmp_dir, ignore_errors=True)
        # Delete ONLY our exact session keys; NEVER raise on cleanup failure!
        if uploaded_keys:
            ct0 = time.time()
            deleted, errs = _safe_delete_keys(client, cfg.bucket, uploaded_keys, cfg.secrets)
            diag["deleted_count"] = len(deleted)
            diag["cleanup_ms"] = round((time.time() - ct0) * 1000, 1)
            diag["cleanup_errors"] = errs
            diag["cleanup_ok"] = len(errs) == 0
            if diag["cleanup_ok"]:
                _clear_pending_keys(root, session_id)
        else:
            diag["cleanup_ok"] = True
        diag["finished_at_ist"] = _now_iso()
        if diagnostics_out is not None:
            diagnostics_out.update(diag)
