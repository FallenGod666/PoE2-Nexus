"""
PoE2-Nexus v2.6.0 — Farm Hub & Vaal Temple Bridge Certification Test Suite.

Covers:
1. FarmHubController lifecycle: startup (< 500ms), GET /api/health, GET /api/hub,
   GET /api/temple/state, get_status() exact 8-key schema & types, idempotent
   ensure_started(), external server attachment, mocked non-blocking open_hub()
   (normal + popout_temple=True + webbrowser fallback), and clean shutdown().
2. Simulated PyInstaller --onefile (sys.frozen=True, sys._MEIPASS=temp_bundle):
   read-only web/, research_meta.json, economy_cache.json seed, and
   vaal_temple_builder/ resolve cleanly from _MEIPASS, while writable
   economy_cache.json and user_progress.json persist strictly in AppData
   `farm_hub/` (never writing inside _MEIPASS).
3. Dual-import singleton guard (`farm_hub_bridge` vs `execution.farm_hub_bridge`,
   plus `economy_live` / `mechanics_data` / `server` module aliasing).

Run with:
    .venv\\Scripts\\python.exe execution\\test_farm_hub_bridge.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import MagicMock, patch
import urllib.error
import urllib.request

EXEC_DIR = Path(__file__).resolve().parent
REPO_ROOT = EXEC_DIR.parent
HUB_DIR = REPO_ROOT / "poe2_farm_hub"
VAAL_DIR = REPO_ROOT / "vaal_temple_builder"

for _p in (str(REPO_ROOT), str(EXEC_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import farm_hub_bridge  # noqa: E402
from farm_hub_bridge import (  # noqa: E402
    HUB_WINDOW_SIZE,
    POPOUT_WINDOW_SIZE,
    FarmHubController,
    get_farm_hub_controller,
)

EXPECTED_STATUS_KEYS = frozenset(
    {
        "running",
        "url",
        "port",
        "league",
        "top_mechanic",
        "top_div_per_hour",
        "divine_to_chaos",
        "economy_status",
    }
)


def _http_json(url: str, method: str = "GET", payload: dict | None = None, timeout: float = 5.0) -> tuple[int, dict]:
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
        return resp.status, json.loads(raw)


def _http_text(url: str, timeout: float = 5.0) -> tuple[int, str]:
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return resp.status, resp.read().decode("utf-8")


class TestFarmHubControllerLifecycle(unittest.TestCase):
    """End-to-end verification of FarmHubController startup, HTTP API, status, launch, and shutdown."""

    def setUp(self) -> None:
        self.controller = FarmHubController()

    def tearDown(self) -> None:
        self.controller.shutdown()

    def _assert_status_contract(self, status: dict, *, expected_running: bool) -> None:
        self.assertIsInstance(status, dict)
        self.assertEqual(set(status.keys()), EXPECTED_STATUS_KEYS)
        self.assertIs(status["running"], expected_running)
        self.assertIsInstance(status["url"], str)
        self.assertIsInstance(status["port"], int)
        self.assertIsInstance(status["league"], str)
        self.assertTrue(len(status["league"]) > 0)
        self.assertIsInstance(status["top_mechanic"], str)
        self.assertTrue(len(status["top_mechanic"]) > 0)
        self.assertIsInstance(status["top_div_per_hour"], float)
        self.assertIsInstance(status["divine_to_chaos"], float)
        self.assertIn(status["economy_status"], ("live", "cached", "baseline"))

        if expected_running:
            self.assertTrue(status["url"].startswith("http://127.0.0.1:"))
            self.assertGreater(status["port"], 0)
        else:
            self.assertEqual(status["url"], "")
            self.assertEqual(status["port"], 0)

    def test_01_status_before_start_is_non_blocking_and_complete(self) -> None:
        t0 = time.perf_counter()
        status = self.controller.get_status()
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        self._assert_status_contract(status, expected_running=False)
        self.assertLess(elapsed_ms, 250.0, f"get_status() blocked for {elapsed_ms:.1f}ms")

    def test_02_startup_latency_http_endpoints_idempotency_and_shutdown(self) -> None:
        # 1. Startup (< 500ms) on ephemeral port so tests never collide with a live instance
        t0 = time.perf_counter()
        base_url = self.controller.ensure_started(host="127.0.0.1", preferred_port=0)
        startup_ms = (time.perf_counter() - t0) * 1000.0

        self.assertTrue(base_url.startswith("http://127.0.0.1:"))
        self.assertLess(
            startup_ms,
            500.0,
            f"FarmHubController.ensure_started() took {startup_ms:.1f}ms (budget < 500ms)",
        )

        # 2. Idempotent ensure_started() returns exact same URL & server/thread
        srv_before = self.controller._server
        thr_before = self.controller._thread
        self.assertIsNotNone(srv_before)
        self.assertIsNotNone(thr_before)
        self.assertTrue(thr_before.is_alive())

        base_url_2 = self.controller.ensure_started(host="127.0.0.1", preferred_port=0)
        self.assertEqual(base_url_2, base_url)
        self.assertIs(self.controller._server, srv_before)
        self.assertIs(self.controller._thread, thr_before)

        # 3. GET /api/health
        st_health, health = _http_json(f"{base_url}/api/health")
        self.assertEqual(st_health, 200)
        self.assertIs(health.get("ok"), True)
        self.assertEqual(health.get("mechanic_count"), 8)
        self.assertIn(health.get("economy_status"), ("live", "cached", "baseline"))

        # 4. GET /api/hub
        st_hub, hub = _http_json(f"{base_url}/api/hub")
        self.assertEqual(st_hub, 200)
        self.assertIn("league", hub)
        self.assertIn("divine_to_chaos", hub)
        self.assertIsInstance(hub.get("mechanics"), list)
        self.assertEqual(len(hub["mechanics"]), 8)
        dphs = [float(m["live_div_per_hour"]) for m in hub["mechanics"]]
        self.assertEqual(dphs, sorted(dphs, reverse=True))
        self.assertIn("user_progress", hub)

        # 5. GET /api/temple/state
        st_temple, temple = _http_json(f"{base_url}/api/temple/state")
        self.assertEqual(st_temple, 200)
        self.assertIs(temple.get("ok"), True)
        self.assertEqual(temple.get("grid_size"), 9)
        self.assertIn("board", temple)
        self.assertIn("analysis", temple)
        self.assertIn("blueprint", temple)
        self.assertIn("recommendations", temple)
        self.assertIn("rooms_catalog", temple)
        self.assertGreater(len(temple["rooms_catalog"]), 0)

        # 6. get_status() while running
        status = self.controller.get_status()
        self._assert_status_contract(status, expected_running=True)
        self.assertEqual(status["url"], base_url)
        self.assertEqual(status["port"], srv_before.server_port)
        self.assertEqual(status["top_mechanic"], hub["mechanics"][0]["name"])

        # 7. Clean shutdown() + idempotent second shutdown()
        t_sd = time.perf_counter()
        self.controller.shutdown()
        shutdown_ms = (time.perf_counter() - t_sd) * 1000.0
        self.assertLess(shutdown_ms, 2000.0)
        self.assertFalse(thr_before.is_alive())

        status_after = self.controller.get_status()
        self._assert_status_contract(status_after, expected_running=False)

        # Server must no longer respond after shutdown
        with self.assertRaises((urllib.error.URLError, ConnectionError, OSError)):
            _http_json(f"{base_url}/api/health", timeout=0.5)

        # Calling shutdown again must be a safe no-op
        self.controller.shutdown()

    def test_03_open_hub_mocked_normal_popout_and_browser_fallback(self) -> None:
        base_url = self.controller.ensure_started(host="127.0.0.1", preferred_port=0)

        # A. Edge/Chrome --app mode (popout_temple=False and popout_temple=True)
        fake_proc = MagicMock()
        with (
            patch.object(farm_hub_bridge, "_find_chromium_app_browser", return_value=r"C:\Fake\msedge.exe"),
            patch.object(farm_hub_bridge.subprocess, "Popen", return_value=fake_proc) as mock_popen,
        ):
            ok_hub, url_hub = self.controller.open_hub(popout_temple=False)
            self.assertTrue(ok_hub)
            self.assertEqual(url_hub, f"{base_url}/")
            cmd_hub = mock_popen.call_args_list[0][0][0]
            self.assertEqual(cmd_hub[0], r"C:\Fake\msedge.exe")
            self.assertIn(f"--app={base_url}/", cmd_hub)
            self.assertIn(f"--window-size={HUB_WINDOW_SIZE}", cmd_hub)

            ok_pop, url_pop = self.controller.open_hub(popout_temple=True)
            self.assertTrue(ok_pop)
            self.assertEqual(url_pop, f"{base_url}/?popout=temple")
            cmd_pop = mock_popen.call_args_list[1][0][0]
            self.assertEqual(cmd_pop[0], r"C:\Fake\msedge.exe")
            self.assertIn(f"--app={base_url}/?popout=temple", cmd_pop)
            self.assertIn(f"--window-size={POPOUT_WINDOW_SIZE}", cmd_pop)

            # Strictly non-blocking: .wait() must NEVER be called
            fake_proc.wait.assert_not_called()

        # B. Fallback to webbrowser.open when neither Edge nor Chrome is found
        with (
            patch.object(farm_hub_bridge, "_find_chromium_app_browser", return_value=None),
            patch.object(farm_hub_bridge.webbrowser, "open", return_value=True) as mock_wb,
        ):
            ok_fb, url_fb = self.controller.open_hub(popout_temple=True)
            self.assertTrue(ok_fb)
            self.assertEqual(url_fb, f"{base_url}/?popout=temple")
            mock_wb.assert_called_once_with(f"{base_url}/?popout=temple", new=2)

    def test_04_attach_to_existing_external_hub_without_spawning_duplicate(self) -> None:
        base_url = self.controller.ensure_started(host="127.0.0.1", preferred_port=0)
        host_port = self.controller.get_status()["port"]

        second = FarmHubController()
        try:
            attached_url = second.ensure_started(host="127.0.0.1", preferred_port=host_port)
            self.assertEqual(attached_url, base_url)
            self.assertTrue(second._external)
            self.assertIsNone(second._server)
            self.assertIsNone(second._thread)

            st = second.get_status()
            self._assert_status_contract(st, expected_running=True)
            self.assertEqual(st["port"], host_port)

            # Shutting down the attached controller must NOT stop the primary server
            second.shutdown()
            st_health, health = _http_json(f"{base_url}/api/health")
            self.assertEqual(st_health, 200)
            self.assertIs(health["ok"], True)
        finally:
            second.shutdown()


class TestPyInstallerFrozenPaths(unittest.TestCase):
    """Simulate PyInstaller --onefile (sys.frozen=True, sys._MEIPASS=temp_bundle) resource & AppData separation."""

    def test_frozen_read_only_meipass_and_writable_appdata_redirection(self) -> None:
        hub_server, economy_live, mechanics_data = farm_hub_bridge._import_hub_modules()
        import app_paths  # noqa: E402

        with tempfile.TemporaryDirectory(prefix="poe2_meipass_") as tmp_bundle_str, tempfile.TemporaryDirectory(
            prefix="poe2_appdata_"
        ) as tmp_appdata_str:
            meipass_root = Path(tmp_bundle_str)
            appdata_root = Path(tmp_appdata_str)

            # 1. Populate simulated read-only _MEIPASS bundle
            frozen_hub = meipass_root / "poe2_farm_hub"
            frozen_web = frozen_hub / "web"
            frozen_vaal = meipass_root / "vaal_temple_builder"
            frozen_web.mkdir(parents=True, exist_ok=True)
            frozen_vaal.mkdir(parents=True, exist_ok=True)

            sentinel_html = "<!doctype html><html><body><!-- FROZEN_MEIPASS_SENTINEL --></body></html>"
            (frozen_web / "index.html").write_text(sentinel_html, encoding="utf-8")

            # Copy & tag research_meta.json so we prove it loaded from _MEIPASS
            meta_src = HUB_DIR / "research_meta.json"
            meta_data = json.loads(meta_src.read_text(encoding="utf-8"))
            for m in meta_data.get("mechanics", []):
                if str(m.get("id", "")).lower() == "ritual":
                    m["subtitle"] = "FROZEN_MEIPASS_META_SUBTITLE"
            (frozen_hub / "research_meta.json").write_text(
                json.dumps(meta_data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

            # Create a bundled read-only economy_cache.json seed inside _MEIPASS
            seed_cache = {
                "league": "Frozen Seed League",
                "divine_to_chaos": 123.45,
                "divine_to_exalted": 140.0,
                "updated_at": "2026-01-01T00:00:00Z",
                "updated_ts": time.time(),
                "items": {
                    "divine orb": {
                        "name": "Divine Orb",
                        "chaos": 123.45,
                        "divine": 1.0,
                        "category": "Currency",
                        "volume_div": 5000.0,
                    },
                    "chaos orb": {
                        "name": "Chaos Orb",
                        "chaos": 1.0,
                        "divine": 0.0081,
                        "category": "Currency",
                        "volume_div": 9000.0,
                    },
                },
            }
            seed_cache_path = frozen_hub / "economy_cache.json"
            seed_cache_bytes_before = json.dumps(seed_cache, ensure_ascii=False).encode("utf-8")
            seed_cache_path.write_bytes(seed_cache_bytes_before)

            # Copy vaal_temple_builder modules into _MEIPASS
            for fname in ("temple_engine.py", "temple_rules.py"):
                shutil.copy2(VAAL_DIR / fname, frozen_vaal / fname)

            expected_writable_dir = (appdata_root / "farm_hub").resolve()
            srv = None
            srv_thread = None

            with (
                patch.object(sys, "frozen", True, create=True),
                patch.object(sys, "_MEIPASS", str(meipass_root), create=True),
                patch.object(app_paths, "get_app_data_dir", return_value=str(appdata_root)),
            ):
                # 2. Verify all read-only helpers resolve strictly inside _MEIPASS
                self.assertEqual(hub_server.get_bundle_hub_dir().resolve(), frozen_hub.resolve())
                self.assertEqual(hub_server.get_web_dir().resolve(), frozen_web.resolve())
                self.assertEqual(hub_server.get_vaal_temple_dir().resolve(), frozen_vaal.resolve())
                self.assertEqual(mechanics_data.get_research_meta_path().resolve(), (frozen_hub / "research_meta.json").resolve())
                self.assertEqual(economy_live.get_bundle_hub_dir().resolve(), frozen_hub.resolve())
                self.assertEqual(economy_live.get_bundled_seed_cache_path().resolve(), seed_cache_path.resolve())
                self.assertTrue((hub_server.get_vaal_temple_dir() / "temple_engine.py").is_file())
                self.assertTrue((hub_server.get_vaal_temple_dir() / "temple_rules.py").is_file())

                # 3. Verify all writable helpers redirect to AppData `farm_hub/` (NEVER _MEIPASS)
                data_dir = economy_live.get_farm_hub_data_dir().resolve()
                cache_path = economy_live.get_default_cache_path().resolve()
                progress_path = hub_server.get_default_progress_path().resolve()

                self.assertEqual(data_dir, expected_writable_dir)
                self.assertEqual(cache_path, expected_writable_dir / "economy_cache.json")
                self.assertEqual(progress_path, expected_writable_dir / "user_progress.json")
                self.assertFalse(str(cache_path).startswith(str(meipass_root.resolve())))
                self.assertFalse(str(progress_path).startswith(str(meipass_root.resolve())))

                # 4. Verify MechanicsRepository reads research_meta.json from _MEIPASS
                frozen_repo = mechanics_data.MechanicsRepository()
                ritual = frozen_repo.get_by_id("ritual")
                self.assertIsNotNone(ritual)
                self.assertEqual(ritual["subtitle"], "FROZEN_MEIPASS_META_SUBTITLE")

                # 5. Verify EconomyLiveManager loads seed from _MEIPASS and writes ONLY to AppData
                frozen_econ = economy_live.EconomyLiveManager()
                snap = frozen_econ.get_snapshot()
                self.assertEqual(snap["league"], "Frozen Seed League")
                self.assertEqual(snap["divine_to_chaos"], 123.45)
                self.assertEqual(snap["economy_status"], "cached")

                updated_payload = dict(seed_cache)
                updated_payload["league"] = "Persisted AppData League"
                updated_payload["divine_to_chaos"] = 150.0
                frozen_econ._save_cache_atomic(updated_payload)

                self.assertTrue(cache_path.is_file(), "economy_cache.json was not written to AppData farm_hub/")
                written_cache = json.loads(cache_path.read_text(encoding="utf-8"))
                self.assertEqual(written_cache["league"], "Persisted AppData League")
                # Read-only seed inside _MEIPASS must remain untouched!
                self.assertEqual(seed_cache_path.read_bytes(), seed_cache_bytes_before)

                # 6. Verify HTTP server serves web/ from _MEIPASS and persists user_progress.json to AppData
                try:
                    srv = hub_server.create_server(
                        host="127.0.0.1",
                        port=0,
                        auto_refresh_economy=False,
                        verbose=False,
                    )
                    srv_thread = threading.Thread(
                        target=srv.serve_forever,
                        kwargs={"poll_interval": 0.1},
                        daemon=True,
                    )
                    srv_thread.start()
                    base = f"http://127.0.0.1:{srv.server_port}"

                    # Serves frozen index.html from _MEIPASS
                    st_idx, html = _http_text(f"{base}/")
                    self.assertEqual(st_idx, 200)
                    self.assertIn("FROZEN_MEIPASS_SENTINEL", html)

                    # Vaal Temple engine works cleanly in frozen mode
                    st_ts, ts_data = _http_json(f"{base}/api/temple/state")
                    self.assertEqual(st_ts, 200)
                    self.assertIs(ts_data["ok"], True)

                    # Mutations write user_progress.json strictly to AppData (NEVER _MEIPASS)
                    st_cl, cl_data = _http_json(
                        f"{base}/api/progress/checklist",
                        method="POST",
                        payload={"mechanic_id": "ritual", "item_id": "frozen_check_1", "checked": True},
                    )
                    self.assertEqual(st_cl, 200)
                    self.assertIs(cl_data["ok"], True)

                    self.assertTrue(progress_path.is_file(), "user_progress.json not created in AppData farm_hub/")
                    saved_progress = json.loads(progress_path.read_text(encoding="utf-8"))
                    self.assertIs(saved_progress["checklists"]["ritual"]["frozen_check_1"], True)

                    # Zero writable files inside _MEIPASS!
                    self.assertFalse(
                        (frozen_hub / "user_progress.json").exists(),
                        "user_progress.json leaked into read-only _MEIPASS!",
                    )
                finally:
                    if srv is not None:
                        srv.shutdown()
                        srv.server_close()
                    if srv_thread is not None and srv_thread.is_alive():
                        srv_thread.join(timeout=2.0)


class TestDualImportSingletonGuard(unittest.TestCase):
    """Verify `farm_hub_bridge` and `execution.farm_hub_bridge` share the exact same singleton."""

    def test_bridge_dual_import_returns_identical_module_and_singleton(self) -> None:
        import execution.farm_hub_bridge as exec_bridge  # noqa: E402
        import farm_hub_bridge as top_bridge  # noqa: E402

        self.assertIs(exec_bridge, top_bridge)
        self.assertIs(exec_bridge.get_farm_hub_controller(), top_bridge.get_farm_hub_controller())
        self.assertIs(get_farm_hub_controller(), exec_bridge.get_farm_hub_controller())

    def test_hub_backend_modules_have_no_dual_import_split(self) -> None:
        hub_server, economy_live, mechanics_data = farm_hub_bridge._import_hub_modules()
        import poe2_farm_hub.economy_live as pkg_econ  # noqa: E402
        import poe2_farm_hub.mechanics_data as pkg_mech  # noqa: E402
        import poe2_farm_hub.server as pkg_srv  # noqa: E402

        self.assertIs(economy_live, pkg_econ)
        self.assertIs(economy_live.get_manager(), pkg_econ.get_manager())
        self.assertIs(mechanics_data, pkg_mech)
        self.assertIs(mechanics_data._DEFAULT_REPO, pkg_mech._DEFAULT_REPO)
        self.assertIs(hub_server, pkg_srv)


if __name__ == "__main__":
    unittest.main(verbosity=2)
