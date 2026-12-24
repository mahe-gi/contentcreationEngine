#!/usr/bin/env python3
"""Isolated local unit tests for media_host_server.py (zero Funnel / zero live API calls)."""

from __future__ import annotations

import hashlib
import shutil
import socket
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

from media_host_server import IsolatedMediaServer, generate_synthetic_dummy_images


class TestIsolatedMediaServer(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="mochi_mhs_test_"))
        self.dummy_items = generate_synthetic_dummy_images(self.tmp / "imgs")
        self.paths = [x["path"] for x in self.dummy_items]

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_nine_synthetic_images_get_head_concurrent_and_cleanup(self) -> None:
        srv = IsolatedMediaServer(preferred_port=4799, token_ttl_seconds=30.0, max_session_seconds=60.0)
        routes = srv.start(self.paths)
        try:
            self.assertEqual(len(routes), 9)
            self.assertTrue(srv.local_base and srv.local_base.startswith("http://127.0.0.1:"))

            # Verify token entropy (>= 128 bits -> urlsafe_b64 of 24 bytes = 32 chars)
            for rel in routes.values():
                tok = rel.removeprefix("/media/").removesuffix(".jpg")
                self.assertGreaterEqual(len(tok), 22)

            def _fetch_and_check(item: dict) -> None:
                rel = routes[str(item["path"].resolve())]
                url = f"{srv.local_base}{rel}"
                meta = srv.metadata_for_route(rel)
                assert meta is not None
                # HEAD check
                hreq = urllib.request.Request(url, method="HEAD")
                with urllib.request.urlopen(hreq, timeout=5) as hresp:
                    self.assertEqual(hresp.status, 200)
                    self.assertEqual(hresp.headers.get("Content-Type"), "image/jpeg")
                    self.assertEqual(int(hresp.headers.get("Content-Length") or 0), meta["content_length"])
                # Repeated GET check
                for _ in range(2):
                    with urllib.request.urlopen(url, timeout=5) as resp:
                        self.assertEqual(resp.status, 200)
                        body = resp.read()
                        self.assertTrue(body.startswith(b"\xff\xd8\xff"))
                        self.assertEqual(hashlib.sha256(body).hexdigest(), meta["sha256"])
                        self.assertEqual(meta["width"], item["width"])
                        self.assertEqual(meta["height"], item["height"])

            with ThreadPoolExecutor(max_workers=6) as ex:
                list(ex.map(_fetch_and_check, self.dummy_items))

            # Forbidden routes & methods
            for bad_path in (
                "/",
                "/media/",
                "/api/state",
                "/api/action",
                "/.env.instagram",
                "/publishing_log.json",
                "/backups/",
                "/media/unknown-token.jpg",
                "/media/../.env.instagram.jpg",
                "/media/foo%2fbar.jpg",
                f"{next(iter(routes.values()))}?x=1",
            ):
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(f"{srv.local_base}{bad_path}", timeout=5)
                self.assertEqual(ctx.exception.code, 404, f"Expected 404 for {bad_path}")

            # POST must be rejected (405)
            post_req = urllib.request.Request(f"{srv.local_base}{next(iter(routes.values()))}", data=b"x", method="POST")
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(post_req, timeout=5)
            self.assertEqual(ctx.exception.code, 405)

            tmp_stage = srv._tmp_dir
            assert tmp_stage is not None
        finally:
            srv.stop()

        self.assertFalse(tmp_stage.exists())

    def test_token_expiry_returns_410(self) -> None:
        srv = IsolatedMediaServer(preferred_port=0, token_ttl_seconds=1.0, max_session_seconds=30.0)
        try:
            routes = srv.start([self.paths[0]])
            url = f"{srv.local_base}{next(iter(routes.values()))}"
            with urllib.request.urlopen(url, timeout=5) as r:
                self.assertEqual(r.status, 200)
            time.sleep(1.15)
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(url, timeout=5)
            self.assertEqual(ctx.exception.code, 410)
        finally:
            srv.stop()

    def test_port_conflict_falls_back_to_free_loopback_port(self) -> None:
        blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        blocker.bind(("127.0.0.1", 0))
        blocker.listen(1)
        busy_port = blocker.getsockname()[1]
        srv = IsolatedMediaServer(preferred_port=busy_port, token_ttl_seconds=30.0, max_session_seconds=30.0)
        try:
            srv.start([self.paths[0]])
            self.assertNotEqual(srv.port, busy_port)
            self.assertTrue(srv.port and srv.port > 0)
        finally:
            srv.stop()
            blocker.close()

    def test_max_session_lifetime_auto_stops(self) -> None:
        srv = IsolatedMediaServer(preferred_port=0, token_ttl_seconds=30.0, max_session_seconds=1.0)
        srv.start([self.paths[0]])
        tmp_stage = srv._tmp_dir
        assert tmp_stage is not None
        deadline = time.time() + 3.0
        while time.time() < deadline and tmp_stage.exists():
            time.sleep(0.1)
        self.assertTrue(srv._stopped)
        self.assertFalse(tmp_stage.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
