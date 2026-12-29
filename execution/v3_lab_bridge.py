"""
PoE2-Nexus — Native v3.0 Lab (Multi-Slot Budget Optimizer & Session Co-Pilot) Bridge.

Manages the embedded `poe2_v3_lab.server` ThreadingHTTPServer in-process on a
lightweight daemon thread on port `8780` (strictly isolated from Farm Hub on
`8765`), exposes an O(1) non-blocking `should_pause_bot()` hook for
`session telemetry`, and works identically in dev mode and inside the compiled
PyInstaller `--onefile` `.exe`.

Strict public contract (`directives/v3_0_0_blueprint.md` Section 2):
- `get_v3_lab_controller() -> V3LabController`
- `V3LabController.ensure_started(host="127.0.0.1", preferred_port=8780) -> str`
- `V3LabController.open_lab(tab="optimizer", popout_copilot=False) -> Tuple[bool, str]`
- `V3LabController.get_status() -> dict` (10 exact keys, 100% non-blocking)
- `V3LabController.should_pause_bot() -> bool` (O(1) non-blocking fast path)
- `V3LabController.start_watcher(path=None) -> dict`
- `V3LabController.stop_watcher() -> dict`
- `V3LabController.sync_active_build(xml_path: Optional[str]) -> bool`
- `V3LabController.shutdown() -> None`
"""

from __future__ import annotations

import atexit
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import threading
import time
from typing import Any, List, Optional, Tuple
import urllib.parse
import urllib.request
import webbrowser

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8780
PORT_SCAN_RANGE = 20
LAB_WINDOW_SIZE = "1440,920"
POPOUT_COPILOT_WINDOW_SIZE = "420,580"

EXPECTED_SERVICE = "poe2-v3-lab"
_DEFAULT_ZONE_NAME = "Desconhecida"
_DEFAULT_ZONE_TYPE = "UNKNOWN"
_VALID_ZONE_TYPES = frozenset({"HIDEOUT", "TOWN", "MAP", "UNKNOWN"})
_SAFE_PAUSE_ZONES = frozenset({"HIDEOUT", "TOWN"})
_DEMO_PATH_ALIASES = frozenset(
    {
        "demo",
        "__demo__",
        "__demo_assassin__",
        "__demo__:assassin_blade_of_night_84",
    }
)


def _ensure_repo_root_on_path() -> None:
    """
    Ensure ONLY the repository root is on `sys.path` in non-frozen dev mode so
    `poe2_v3_lab.*` package imports resolve cleanly without EVER adding
    `poe2_v3_lab/` to `sys.path` (preventing any `server.py` collision with
    `poe2_farm_hub/server.py`).
    """
    if getattr(sys, "frozen", False):
        return
    repo_root = Path(__file__).resolve().parent.parent
    if repo_root.is_dir():
        s = str(repo_root)
        if s not in sys.path:
            sys.path.insert(0, s)


def _import_v3_server() -> Any:
    _ensure_repo_root_on_path()
    import poe2_v3_lab.server as v3_server

    return v3_server


def _import_v3_copilot_engine() -> Any:
    _ensure_repo_root_on_path()
    import poe2_v3_lab.copilot_engine as v3_copilot_engine

    return v3_copilot_engine


def _import_v3_budget_optimizer() -> Any:
    _ensure_repo_root_on_path()
    import poe2_v3_lab.budget_optimizer as v3_budget_optimizer

    return v3_budget_optimizer


def _check_existing_lab(host: str, port: int, timeout: float = 0.25) -> bool:
    """Return True if a healthy `poe2-v3-lab` server is listening on host:port."""
    if port <= 0:
        return False
    url = f"http://{host}:{port}/api/health"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            if resp.status != 200:
                return False
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            return bool(
                isinstance(data, dict)
                and data.get("ok") is True
                and data.get("service") == EXPECTED_SERVICE
            )
    except Exception:
        return False


def _is_port_free(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, port))
            return True
        except OSError:
            return False


def _pick_free_port(host: str, preferred_port: int) -> int:
    if preferred_port == 0:
        return 0
    if _is_port_free(host, preferred_port):
        return preferred_port
    for candidate in range(preferred_port + 1, preferred_port + PORT_SCAN_RANGE + 1):
        if _is_port_free(host, candidate):
            return candidate
    return 0


def _wait_until_healthy(host: str, port: int, timeout: float = 2.0) -> bool:
    deadline = time.monotonic() + max(0.1, float(timeout))
    while time.monotonic() < deadline:
        if _check_existing_lab(host, port, timeout=0.25):
            return True
        time.sleep(0.02)
    return False


def _find_chromium_app_browser() -> Optional[str]:
    """Locate Microsoft Edge or Google Chrome for native chromeless `--app` mode."""
    local_app = os.environ.get("LOCALAPPDATA", "")
    prog_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    prog_64 = os.environ.get("ProgramFiles", r"C:\Program Files")

    candidates: List[str] = [
        os.path.join(prog_x86, "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(prog_64, "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(local_app, "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(prog_64, "Google", "Chrome", "Application", "chrome.exe"),
        os.path.join(prog_x86, "Google", "Chrome", "Application", "chrome.exe"),
        os.path.join(local_app, "Google", "Chrome", "Application", "chrome.exe"),
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            return path

    for exe in ("msedge.exe", "msedge", "chrome.exe", "chrome", "chromium"):
        found = shutil.which(exe)
        if found:
            return found

    return None


def _get_app_profile_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or str(Path.home())
    profile = Path(base) / "PoE2V3Lab" / "app_profile"
    profile.mkdir(parents=True, exist_ok=True)
    return profile


def _launch_desktop_window(url: str, window_size: str = LAB_WINDOW_SIZE) -> bool:
    """
    Launch `url` in a native chromeless Edge/Chrome `--app` window (strictly non-blocking).
    Falls back cleanly to `webbrowser.open(url, new=2)` when no Chromium browser is available.
    """
    browser_exe = _find_chromium_app_browser()
    if browser_exe:
        try:
            profile_dir = _get_app_profile_dir()
            cmd = [
                browser_exe,
                f"--app={url}",
                f"--window-size={window_size}",
                f"--user-data-dir={profile_dir}",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-features=TranslateUI",
            ]
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
            subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creationflags,
            )
            return True
        except Exception:
            pass

    return bool(webbrowser.open(url, new=2))


class V3LabController:
    """Thread-safe singleton controller for the embedded PoE2 Nexus Lab server & Co-Pilot."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._server: Any = None
        self._thread: Optional[threading.Thread] = None
        self._copilot: Any = None
        self._external: bool = False
        self._host: str = DEFAULT_HOST
        self._port: int = 0
        self._url: str = ""
        self._atexit_registered: bool = False
        self._pending_synced_build: Tuple[str, str] = ("", "")

    def _get_active_copilot_fast(self) -> Optional[Any]:
        """Return the active CopilotEngine if already instantiated, without triggering imports/init."""
        copilot = self._copilot
        if copilot is not None:
            return copilot
        srv = self._server
        if srv is not None:
            srv_copilot = getattr(srv, "copilot", None)
            if srv_copilot is not None:
                return srv_copilot
        mod = sys.modules.get("poe2_v3_lab.copilot_engine")
        if mod is not None:
            return getattr(mod, "_DEFAULT_ENGINE", None)
        return None

    def _ensure_copilot(self) -> Any:
        """Obtain (or lazily initialize) the process-wide `CopilotEngine`."""
        with self._lock:
            if self._copilot is not None:
                return self._copilot
            if self._server is not None and getattr(self._server, "copilot", None) is not None:
                self._copilot = self._server.copilot
                return self._copilot
        copilot_mod = _import_v3_copilot_engine()
        copilot = copilot_mod.get_copilot_engine()
        with self._lock:
            self._copilot = copilot
            if not self._atexit_registered:
                atexit.register(self.shutdown)
                self._atexit_registered = True
        return copilot

    def ensure_started(self, host: str = DEFAULT_HOST, preferred_port: int = DEFAULT_PORT) -> str:
        """
        Ensure the v3.0 Lab HTTP/SSE server is running and healthy, returning its base URL
        (e.g. `"http://127.0.0.1:8780"`). Thread-safe, idempotent, and never blocks on
        external network I/O.
        """
        with self._lock:
            # 1. Reuse already-running embedded server
            if (
                self._server is not None
                and self._thread is not None
                and self._thread.is_alive()
                and self._url
            ):
                return self._url

            # 2. Reuse already-attached healthy external server
            if self._external and self._port > 0 and self._url:
                if _check_existing_lab(self._host, self._port):
                    return self._url
                self._external = False
                self._port = 0
                self._url = ""

            # 3. Attach to an existing healthy poe2-v3-lab already listening on preferred_port
            if preferred_port > 0 and _check_existing_lab(host, preferred_port):
                self._server = None
                self._thread = None
                self._external = True
                self._host = host
                self._port = int(preferred_port)
                self._url = f"http://{host}:{self._port}"
                return self._url

            # 4. Start embedded V3LabHTTPServer on a daemon thread
            v3_server = _import_v3_server()
            chosen_port = _pick_free_port(host, int(preferred_port))

            try:
                srv = v3_server.create_server(
                    host=host,
                    port=chosen_port,
                    auto_refresh_economy=True,
                    verbose=False,
                )
            except OSError:
                # Port race fallback -> let OS assign an ephemeral free port
                srv = v3_server.create_server(
                    host=host,
                    port=0,
                    auto_refresh_economy=True,
                    verbose=False,
                )

            actual_port = int(srv.server_port)
            pend_path, pend_prof = self._pending_synced_build
            if pend_path and hasattr(srv, "set_synced_build"):
                try:
                    srv.set_synced_build(pend_path, profile=pend_prof)
                except Exception:
                    pass
            thread = threading.Thread(
                target=srv.serve_forever,
                kwargs={"poll_interval": 0.2},
                name="v3-lab-http",
                daemon=True,
            )
            thread.start()

            self._server = srv
            self._thread = thread
            self._copilot = getattr(srv, "copilot", None) or self._copilot
            self._external = False
            self._host = host
            self._port = actual_port
            self._url = f"http://{host}:{actual_port}"

            if not self._atexit_registered:
                atexit.register(self.shutdown)
                self._atexit_registered = True

            url = self._url

        # Wait briefly outside the lock for the local socket to answer /api/health
        _wait_until_healthy(host, actual_port, timeout=2.0)
        return url

    def open_lab(
        self,
        tab: str = "optimizer",
        popout_copilot: bool = False,
        profile: Optional[str] = None,
    ) -> Tuple[bool, str]:
        """
        Ensure the v3.0 Lab server is running and open the Lab (or Mini-HUD popout)
        in a native chromeless Edge/Chrome `--app` window (falling back to default browser).
        Strictly non-blocking and never raises unhandled exceptions.
        """
        try:
            base_url = self.ensure_started()
            prof_clean = str(profile or "").strip()
            prof_qs = f"&profile={urllib.parse.quote(prof_clean)}" if prof_clean else ""
            if popout_copilot:
                target_url = f"{base_url}/?popout=copilot{prof_qs}"
                win_size = POPOUT_COPILOT_WINDOW_SIZE
            elif str(tab or "").strip().lower() == "copilot":
                target_url = f"{base_url}/?tab=copilot{prof_qs}"
                win_size = LAB_WINDOW_SIZE
            else:
                target_url = f"{base_url}/?tab=optimizer{prof_qs}"
                win_size = LAB_WINDOW_SIZE

            launched = _launch_desktop_window(target_url, window_size=win_size)
            if not launched:
                return False, f"Falha ao abrir janela do navegador para {target_url}"
            return True, target_url
        except Exception as exc:
            return False, str(exc)

    def should_pause_bot(self) -> bool:
        """
        O(1) non-blocking fast path called every tick (~100ms) by `session_telemetry.run_bot`.

        Zero HTTP calls, zero disk `stat()`, zero `deepcopy`, never raises.
        Returns True ONLY when:
        1. `CopilotEngine` is instantiated/active, AND
        2. `ClientLogWatcher` is actively running (`watcher_active is True`), AND
        3. Current `zone_type in ("HIDEOUT", "TOWN")`.
        """
        try:
            copilot = self._get_active_copilot_fast()
            if copilot is None:
                return False

            watcher = getattr(copilot, "_watcher", None)
            if watcher is not None and hasattr(copilot, "_zone_type"):
                if not bool(getattr(watcher, "is_running", False)):
                    return False
                lock = getattr(copilot, "_lock", None)
                if lock is not None:
                    with lock:
                        zone_type = str(getattr(copilot, "_zone_type", "") or "").upper()
                else:
                    zone_type = str(getattr(copilot, "_zone_type", "") or "").upper()
                return zone_type in _SAFE_PAUSE_ZONES

            # Duck-typed fallback for mocked CopilotEngine objects in unit tests
            get_state = getattr(copilot, "get_state", None)
            if callable(get_state):
                state = get_state()
                if isinstance(state, dict):
                    w = state.get("watcher") or {}
                    active = bool(w.get("active", False))
                    zone_type = str(w.get("zone_type") or "").upper()
                    return active and zone_type in _SAFE_PAUSE_ZONES
            return False
        except Exception:
            return False

    def get_status(self) -> dict:
        """
        Return current v3.0 Lab runtime + Co-Pilot telemetry snapshot without blocking
        on any network I/O. Safe for Tk `after()` polling. Always returns all 10 keys.
        """
        with self._lock:
            if self._server is not None and self._thread is not None:
                running = bool(self._thread.is_alive())
            elif self._external and self._port > 0:
                running = True
            else:
                running = False

            url = str(self._url) if running else ""
            port = int(self._port) if running else 0

        watcher_active = False
        zone_name = _DEFAULT_ZONE_NAME
        zone_type = _DEFAULT_ZONE_TYPE
        maps_run = 0
        realized_div_per_hour = 0.0
        client_txt_found = False

        try:
            copilot = self._get_active_copilot_fast()
            if copilot is not None:
                state = copilot.get_state()
                if isinstance(state, dict):
                    w = state.get("watcher") or {}
                    s = state.get("session") or {}
                    watcher_active = bool(w.get("active", False))
                    raw_zname = str(w.get("zone_name") or "").strip()
                    if raw_zname:
                        zone_name = raw_zname
                    raw_ztype = str(w.get("zone_type") or _DEFAULT_ZONE_TYPE).upper()
                    zone_type = raw_ztype if raw_ztype in _VALID_ZONE_TYPES else _DEFAULT_ZONE_TYPE
                    client_txt_found = bool(w.get("path_exists", False))
                    maps_run = int(s.get("maps_run") or 0)
                    realized_div_per_hour = float(s.get("realized_div_per_hour") or 0.0)
        except Exception:
            pass

        bot_should_pause = bool(watcher_active and zone_type in _SAFE_PAUSE_ZONES)

        return {
            "running": bool(running),
            "url": str(url),
            "port": int(port),
            "watcher_active": bool(watcher_active),
            "zone_name": str(zone_name),
            "zone_type": str(zone_type),
            "bot_should_pause": bool(bot_should_pause),
            "maps_run": int(maps_run),
            "realized_div_per_hour": round(float(realized_div_per_hour), 2),
            "client_txt_found": bool(client_txt_found),
        }

    def start_watcher(self, path: Optional[str] = None) -> dict:
        """
        Start the passive `Client.txt` watcher via `CopilotEngine.start_watching(path=path)`.
        Works independently of whether the v3 HTTP server has been opened yet.
        Returns `self.get_status()`.
        """
        try:
            copilot = self._ensure_copilot()
            clean_path = path.strip() if isinstance(path, str) and path.strip() else None
            copilot.start_watching(path=clean_path)
            srv = self._server
            if srv is not None and hasattr(srv, "persist_copilot_state"):
                try:
                    srv.persist_copilot_state()
                except Exception:
                    pass
        except Exception:
            pass
        return self.get_status()

    def stop_watcher(self) -> dict:
        """
        Stop the passive `Client.txt` watcher if `CopilotEngine` is active.
        Returns `self.get_status()`.
        """
        try:
            copilot = self._get_active_copilot_fast()
            if copilot is not None and hasattr(copilot, "stop_watching"):
                copilot.stop_watching()
        except Exception:
            pass
        return self.get_status()

    def sync_active_build(self, xml_path: Optional[str], profile: Optional[str] = None) -> bool:
        """
        Audit `xml_path` quietly via `poe2_v3_lab.budget_optimizer.audit_build(...)`
        and push extracted defenses into `CopilotEngine.set_active_build_defenses(...)`.
        Non-throwing; returns True on success, False otherwise.
        """
        if not isinstance(xml_path, str):
            return False
        clean_path = xml_path.strip()
        if not clean_path:
            return False
        if clean_path.lower() not in _DEMO_PATH_ALIASES and not os.path.isfile(clean_path):
            return False

        try:
            opt = _import_v3_budget_optimizer()
            audit = opt.audit_build(clean_path)
            if not isinstance(audit, dict):
                return False

            copilot = self._ensure_copilot()
            if hasattr(copilot, "set_active_build_defenses"):
                copilot.set_active_build_defenses(audit)

            prof_clean = str(profile or "").strip()
            with self._lock:
                self._pending_synced_build = (clean_path, prof_clean)

            srv = self._server
            if srv is not None:
                if hasattr(srv, "set_synced_build"):
                    try:
                        srv.set_synced_build(clean_path, profile=prof_clean)
                    except Exception:
                        pass
                if hasattr(srv, "persist_copilot_state"):
                    try:
                        srv.persist_copilot_state()
                    except Exception:
                        pass
            return True
        except Exception:
            return False

    def shutdown(self) -> None:
        """
        Cleanly stop `ClientLogWatcher` and shut down the embedded HTTP server if owned
        by this controller. Idempotent, bounded timeout (<= 2.0s), and never raises.
        """
        srv = None
        thread = None
        copilot = None
        with self._lock:
            copilot = self._get_active_copilot_fast()
            if not self._external and self._server is not None:
                srv = self._server
                thread = self._thread
            self._server = None
            self._thread = None
            self._external = False
            self._port = 0
            self._url = ""

        if copilot is not None and hasattr(copilot, "stop_watching"):
            try:
                copilot.stop_watching()
            except Exception:
                pass

        if srv is not None:
            try:
                srv.shutdown()
            except Exception:
                pass
            try:
                srv.server_close()
            except Exception:
                pass
        if thread is not None and thread.is_alive():
            try:
                thread.join(timeout=2.0)
            except Exception:
                pass


_SINGLETON_LOCK = threading.Lock()
_CONTROLLER: Optional[V3LabController] = None

# Guard against dual-import singleton split (`v3_lab_bridge` vs `execution.v3_lab_bridge`).
_peer_bridge = (
    sys.modules.get("v3_lab_bridge")
    if __name__ == "execution.v3_lab_bridge"
    else sys.modules.get("execution.v3_lab_bridge")
)
if _peer_bridge is not None and hasattr(_peer_bridge, "_CONTROLLER"):
    _CONTROLLER = _peer_bridge._CONTROLLER


def get_v3_lab_controller() -> V3LabController:
    """Return the process-wide thread-safe singleton V3LabController."""
    global _CONTROLLER
    with _SINGLETON_LOCK:
        if _CONTROLLER is None:
            _CONTROLLER = V3LabController()
        return _CONTROLLER


if __name__ == "execution.v3_lab_bridge":
    if "v3_lab_bridge" in sys.modules:
        sys.modules[__name__] = sys.modules["v3_lab_bridge"]
    else:
        sys.modules["v3_lab_bridge"] = sys.modules[__name__]
