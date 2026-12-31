"""
PoE2 Nexus Unified Suite Shell — Automated Functional & Contract QA Suite.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from poe2_nexus_shell.server import create_server


def _http_json(port: int, method: str, path: str, body: dict | None = None):
    url = f"http://127.0.0.1:{port}{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"} if data is not None else {},
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=10.0) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


class TestNexusShellSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        t0 = time.perf_counter()
        cls.srv = create_server(host="127.0.0.1", port=0, verbose=False)
        cls.port = int(cls.srv.server_port)
        cls.thread = threading.Thread(target=cls.srv.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        cls.thread.start()
        cls.boot_ms = (time.perf_counter() - t0) * 1000.0

    @classmethod
    def tearDownClass(cls) -> None:
        cls.srv.shutdown()
        cls.srv.server_close()

    def test_s1_health_and_cold_boot(self) -> None:
        st, data = _http_json(self.port, "GET", "/api/health")
        self.assertEqual(st, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(data["service"], "poe2-nexus-shell")
        self.assertLess(self.boot_ms, 500.0)

    def test_s2_static_assets_and_traversal_block(self) -> None:
        for route in ("/", "/styles.css", "/app.js", "/favicon.ico", "/nexus-icon.png"):
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{route}", timeout=5.0) as resp:
                self.assertEqual(resp.status, 200)
                self.assertGreater(len(resp.read()), 150)

        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(f"http://127.0.0.1:{self.port}/../server.py", timeout=5.0)
        self.assertIn(ctx.exception.code, (403, 404))

    def test_s3_navigation_state_and_module_validation(self) -> None:
        st_nav, nav = _http_json(
            self.port, "POST", "/api/shell/navigate",
            {"module": "farm_hub", "profile": "Wyvern"},
        )
        self.assertEqual(st_nav, 200)
        self.assertEqual(nav["module"], "farm_hub")
        self.assertEqual(nav["profile"], "Wyvern")

        st_state, st_data = _http_json(self.port, "GET", "/api/shell/state")
        self.assertEqual(st_state, 200)
        self.assertEqual(st_data["active_module"], "farm_hub")
        self.assertEqual(st_data["profile"], "Wyvern")

        st_bad, bad = _http_json(
            self.port, "POST", "/api/shell/ensure-module",
            {"module": "invalid_mod"},
        )
        self.assertEqual(st_bad, 400)
        self.assertFalse(bad["ok"])

        # Ensure workbench & upgrades modules route cleanly via lazy orchestrator
        st_ok, mod_res = _http_json(
            self.port, "POST", "/api/shell/ensure-module",
            {"module": "workbench"},
        )
        self.assertEqual(st_ok, 200)
        self.assertTrue(mod_res["ok"])
        self.assertIn("http://127.0.0.1:", mod_res["url"])
        self.assertIn("tab=home", mod_res["url"])

        st_upg, upg_res = _http_json(
            self.port, "POST", "/api/shell/ensure-module",
            {"module": "upgrades"},
        )
        self.assertEqual(st_upg, 200)
        self.assertTrue(upg_res["ok"])
        self.assertIn("tab=upgrades", upg_res["url"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
