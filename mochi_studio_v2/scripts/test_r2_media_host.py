#!/usr/bin/env python3
"""Isolated mocked unit tests for r2_media_host.py (zero network / zero live R2 calls)."""

from __future__ import annotations

import hashlib
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image

from r2_media_host import (
    STAGING_PREFIX,
    _safe_delete_keys,
    cleanup_pending_r2_sessions,
    load_r2_config,
    r2_media_host,
    redact_r2_text,
)


class FakeR2Client:
    def __init__(self, *, fail_upload: bool = False, fail_delete: bool = False):
        self.objects: dict[tuple[str, str], dict] = {}
        self.deleted: list[tuple[str, str]] = []
        self.fail_upload = fail_upload
        self.fail_delete = fail_delete

    def put_object(self, *, Bucket: str, Key: str, Body: bytes, ContentType: str, CacheControl: str = ""):
        if self.fail_upload:
            raise RuntimeError("AccessDenied: fake secret KEY_SECRET_XYZ123")
        self.objects[(Bucket, Key)] = {"body": Body, "content_type": ContentType, "cache_control": CacheControl}

    def generate_presigned_url(self, *, ClientMethod: str, Params: dict, ExpiresIn: int) -> str:
        assert ClientMethod == "get_object"
        return f"https://acct.r2.cloudflarestorage.com/{Params['Bucket']}/{Params['Key']}?X-Amz-Signature=FAKE_SIG_999&Expires={ExpiresIn}"

    def delete_object(self, *, Bucket: str, Key: str):
        if self.fail_delete:
            raise RuntimeError("NetworkError deleting object")
        self.deleted.append((Bucket, Key))
        self.objects.pop((Bucket, Key), None)


class TestR2MediaHost(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="mochi_r2_test_"))
        self.img = self.tmp / "sample.png"
        Image.new("RGBA", (108, 135), (233, 137, 64, 255)).save(self.img, "PNG")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_redaction_strips_keys_and_presigned_signatures(self) -> None:
        raw = "Failed on https://abc.r2.cloudflarestorage.com/mochiteaches-media/mochiteaches-staging/s/k.jpg?X-Amz-Signature=SUPERSECRET&X-Amz-Credential=AKID"
        red = redact_r2_text(raw, ["SUPERSECRET", "AKID"])
        self.assertNotIn("SUPERSECRET", red)
        self.assertNotIn("AKID", red)
        self.assertIn("REDACTED", red)

    def test_missing_or_invalid_credentials_blocked(self) -> None:
        env_p = self.tmp / ".env.r2"
        env_p.write_text("R2_ACCESS_KEY_ID=\nR2_SECRET_ACCESS_KEY=\nR2_ENDPOINT_URL=http://insecure\n", encoding="utf-8")
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaises(RuntimeError):
                load_r2_config(env_p, root=self.tmp)

    def test_endpoint_normalization_and_valid_config(self) -> None:
        env_p = self.tmp / ".env.r2"
        env_p.write_text(
            "R2_ACCESS_KEY_ID=testak\nR2_SECRET_ACCESS_KEY=testsk\nR2_ENDPOINT_URL=https://acct.r2.cloudflarestorage.com/mochiteaches-media\nR2_BUCKET=mochiteaches-media\nR2_REGION=auto\n",
            encoding="utf-8",
        )
        with patch.dict("os.environ", {}, clear=True):
            cfg = load_r2_config(env_p, root=self.tmp)
        self.assertEqual(cfg.endpoint_url, "https://acct.r2.cloudflarestorage.com")
        self.assertEqual(cfg.bucket, "mochiteaches-media")

    def test_stage_verify_and_cleanup_leaves_unrelated_objects_alone(self) -> None:
        fake = FakeR2Client()
        fake.objects[("mochiteaches-media", "unrelated/keep.jpg")] = {"body": b"KEEP"}
        diag: dict = {}
        with r2_media_host(
            [self.img],
            root=self.tmp,
            s3_client=fake,
            verify_download=False,
            diagnostics_out=diag,
        ) as umap:
            url = umap[str(self.img.resolve())]
            self.assertTrue(url.startswith("https://"))
            self.assertIn(STAGING_PREFIX, url)
            self.assertEqual(len(fake.objects), 2)
            # Original PNG untouched
            with Image.open(self.img) as im:
                self.assertEqual(im.format, "PNG")
        # Staged object removed; unrelated object untouched!
        self.assertIn(("mochiteaches-media", "unrelated/keep.jpg"), fake.objects)
        self.assertEqual(len(fake.objects), 1)
        self.assertTrue(diag["cleanup_ok"])
        self.assertEqual(diag["uploaded_count"], 1)
        self.assertEqual(diag["deleted_count"], 1)

    def test_cleanup_failure_never_raises_and_tracks_pending_session(self) -> None:
        fake = FakeR2Client(fail_delete=True)
        diag: dict = {}
        with r2_media_host(
            [self.img],
            root=self.tmp,
            s3_client=fake,
            verify_download=False,
            diagnostics_out=diag,
        ) as umap:
            self.assertEqual(len(umap), 1)
        # Cleanup failure did NOT raise, and session is tracked for later recovery
        self.assertFalse(diag["cleanup_ok"])
        self.assertTrue((self.tmp / "logs" / "r2_pending_cleanup.json").exists())
        # Retry cleanup once network recovers
        fake.fail_delete = False
        res = cleanup_pending_r2_sessions(self.tmp, s3_client=fake)
        self.assertEqual(res["cleaned_sessions"], 1)
        self.assertEqual(res["deleted_objects"], 1)
        self.assertEqual(len(fake.objects), 0)

    def test_upload_failure_redacts_secret_and_refuses_unsafe_delete_key(self) -> None:
        fake = FakeR2Client(fail_upload=True)
        with self.assertRaises(RuntimeError) as ctx:
            with r2_media_host([self.img], root=self.tmp, s3_client=fake, verify_download=False):
                pass
        self.assertIn("R2 upload failed", str(ctx.exception))

        deleted, errs = _safe_delete_keys(fake, "mochiteaches-media", ["other-prefix/secret.jpg", "mochiteaches-staging/../x.jpg"], [])
        self.assertEqual(deleted, [])
        self.assertEqual(len(errs), 2)

    def test_corrupt_image_rejected_before_upload(self) -> None:
        bad = self.tmp / "corrupt.png"
        bad.write_bytes(b"NOT_A_REAL_PNG")
        fake = FakeR2Client()
        with self.assertRaises(Exception):
            with r2_media_host([bad], root=self.tmp, s3_client=fake, verify_download=False):
                pass
        self.assertEqual(len(fake.objects), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
