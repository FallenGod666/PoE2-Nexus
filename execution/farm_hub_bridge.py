"""
PoE2 Nexus — Native Farm Hub & Vaal Temple Bridge Controller.

Manages the embedded `poe2_farm_hub/server.py` ThreadingHTTPServer in-process
on a lightweight daemon thread so the Farm Hub and 9x9 Vaal Temple planner run
identically in dev mode and inside the compiled PyInstaller `--onefile` .exe.

Strict public contract (`directives/v2_6_0_blueprint.md` Section 3):
- `get_farm_hub_controller() -> FarmHubController`
- `FarmHubController.ensure_started(host="127.0.0.1", preferred_port=8765) -> str`
- `FarmHubController.open_hub(popout_temple=False) -> Tuple[bool, str]`
- `FarmHubController.get_status() -> dict` (8 exact keys, 100% non-blocking)
- `FarmHubController.shutdown() -> None`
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
DEFAULT_PORT = 8765
PORT_SCAN_RANGE = 20
HUB_WINDOW_SIZE = "1420,900"
POPOUT_WINDOW_SIZE = "1080,780"

_DEFAULT_LEAGUE = "Conquerors of Wraeclast"
_DEFAULT_DIVINE_TO_CHAOS = 105.0
_DEFAULT_TOP_MECHANIC = "Ritual"


def _ensure_hub_sys_path() -> None:
    """
    Ensure repo root & `vaal_temple_builder` are on `sys.path` in dev mode
    so `poe2_farm_hub.*` package imports resolve cleanly without EVER using
    ambiguous bare `import server` (prevents any collision with `poe2_v3_lab.server`
    or `poe2_build_architect.server` in both dev and PyInstaller `--onefile`!).
    """
    if getattr(sys, "frozen", False):
        return
    repo_root = Path(__file__).resolve().parent.parent
    for candidate in (repo_root, repo_root / "vaal_temple_builder"):
        if candidate.is_dir():
            s = str(candidate)
            if s not in sys.path:
                sys.path.insert(0, s)


def _import_hub_modules() -> Tuple[Any, Any, Any]:
    """Import package-qualified `(poe2_farm_hub.server, economy_live, mechanics_data)`."""
    _ensure_hub_sys_path()
    from poe2_farm_hub import economy_live  # type: ignore
    from poe2_farm_hub import mechanics_data  # type: ignore
    from poe2_farm_hub import server as hub_server  # type: ignore

    return hub_server, economy_live, mechanics_data


def _check_existing_hub(host: str, port: int, timeout: float = 0.25) -> bool:
    """Return True if a healthy PoE 2 Farm Hub instance is listening on host:port."""
    if port <= 0:
        return False
    url = f"http://{host}:{port}/api/health"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            if resp.status != 200:
                return False
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            return bool(isinstance(data, dict) and data.get("ok") is True and "mechanic_count" in data)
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
        if _check_existing_hub(host, port, timeout=0.25):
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
    profile = Path(base) / "PoE2FarmHub" / "app_profile"
    profile.mkdir(parents=True, exist_ok=True)
    return profile


def _launch_desktop_window(url: str, window_size: str = HUB_WINDOW_SIZE) -> bool:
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


class FarmHubController:
    """Thread-safe singleton controller for the embedded PoE 2 Farm Hub & Vaal Temple server."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._server: Any = None
        self._thread: Optional[threading.Thread] = None
        self._external: bool = False
        self._host: str = DEFAULT_HOST
        self._port: int = 0
        self._url: str = ""
        self._atexit_registered: bool = False

    def ensure_started(self, host: str = DEFAULT_HOST, preferred_port: int = DEFAULT_PORT) -> str:
        """
        Ensure the Farm Hub HTTP server is running and healthy, returning its base URL
        (e.g. `"http://127.0.0.1:8765"`). Thread-safe, idempotent, and never blocks on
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
                if _check_existing_hub(self._host, self._port):
                    return self._url
                self._external = False
                self._port = 0
                self._url = ""

            # 3. Attach to an existing healthy Farm Hub already listening on preferred_port
            if preferred_port > 0 and _check_existing_hub(host, preferred_port):
                self._server = None
                self._thread = None
                self._external = True
                self._host = host
                self._port = int(preferred_port)
                self._url = f"http://{host}:{self._port}"
                return self._url

            # 4. Start embedded ThreadingHTTPServer on a daemon thread
            hub_server, _, _ = _import_hub_modules()
            chosen_port = _pick_free_port(host, int(preferred_port))

            try:
                srv = hub_server.create_server(
                    host=host,
                    port=chosen_port,
                    auto_refresh_economy=True,
                    verbose=False,
                )
            except OSError:
                # Port race fallback -> let OS assign an ephemeral free port
                srv = hub_server.create_server(
                    host=host,
                    port=0,
                    auto_refresh_economy=True,
                    verbose=False,
                )

            actual_port = int(srv.server_port)
            thread = threading.Thread(
                target=srv.serve_forever,
                kwargs={"poll_interval": 0.2},
                name="farm-hub-http",
                daemon=True,
            )
            thread.start()

            self._server = srv
            self._thread = thread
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

    def open_hub(self, popout_temple: bool = False, profile: Optional[str] = None) -> Tuple[bool, str]:
        """
        Ensure the Farm Hub server is running and open the Hub (or Vaal Temple Pop-Out)
        in a native chromeless Edge/Chrome `--app` window (falling back to default browser).
        Strictly non-blocking and never raises unhandled exceptions.
        """
        try:
            base_url = self.ensure_started()
            if popout_temple:
                target_url = f"{base_url}/?popout=temple"
                win_size = POPOUT_WINDOW_SIZE
            else:
                clean_profile = str(profile or "").strip()
                if clean_profile:
                    qs = urllib.parse.urlencode({"profile": clean_profile})
                    target_url = f"{base_url}/?{qs}"
                else:
                    target_url = f"{base_url}/"
                win_size = HUB_WINDOW_SIZE

            launched = _launch_desktop_window(target_url, window_size=win_size)
            if not launched:
                return False, f"Falha ao abrir janela do navegador para {target_url}"
            return True, target_url
        except Exception as exc:
            return False, str(exc)

    def get_status(self) -> dict:
        """
        Return current Farm Hub runtime + economy meta snapshot without blocking on any
        network I/O. Safe to invoke on a Tk UI timer. Always returns all 8 blueprint keys.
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

        league = _DEFAULT_LEAGUE
        divine_to_chaos = _DEFAULT_DIVINE_TO_CHAOS
        economy_status = "baseline"
        top_mechanic = _DEFAULT_TOP_MECHANIC
        top_div_per_hour = 0.0

        try:
            _, economy_live, mechanics_data = _import_hub_modules()
            snap = economy_live.get_snapshot()
            if isinstance(snap, dict):
                league = str(snap.get("league") or _DEFAULT_LEAGUE)
                divine_to_chaos = float(snap.get("divine_to_chaos") or _DEFAULT_DIVINE_TO_CHAOS)
                raw_status = str(snap.get("economy_status") or "baseline")
                economy_status = raw_status if raw_status in ("live", "cached", "baseline") else "baseline"

            ranked = mechanics_data.get_all_mechanics_ranked(snapshot=snap)
            if isinstance(ranked, list) and ranked:
                top = ranked[0]
                if isinstance(top, dict):
                    top_mechanic = str(top.get("name") or _DEFAULT_TOP_MECHANIC)
                    top_div_per_hour = float(
                        top.get("live_div_per_hour")
                        if top.get("live_div_per_hour") is not None
                        else top.get("base_div_per_hour") or 0.0
                    )
        except Exception:
            pass

        return {
            "running": bool(running),
            "url": str(url),
            "port": int(port),
            "league": str(league),
            "top_mechanic": str(top_mechanic),
            "top_div_per_hour": round(float(top_div_per_hour), 2),
            "divine_to_chaos": round(float(divine_to_chaos), 2),
            "economy_status": str(economy_status),
        }

    def shutdown(self) -> None:
        """
        Cleanly stop the embedded HTTP server if owned by this controller.
        Idempotent, bounded timeout (<= 2.0s), and never raises.
        """
        srv = None
        thread = None
        with self._lock:
            if not self._external and self._server is not None:
                srv = self._server
                thread = self._thread
            self._server = None
            self._thread = None
            self._external = False
            self._port = 0
            self._url = ""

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
_CONTROLLER: Optional[FarmHubController] = None

# Guard against dual-import singleton split (`farm_hub_bridge` vs `execution.farm_hub_bridge`).
_peer_bridge = (
    sys.modules.get("farm_hub_bridge")
    if __name__ == "execution.farm_hub_bridge"
    else sys.modules.get("execution.farm_hub_bridge")
)
if _peer_bridge is not None and hasattr(_peer_bridge, "_CONTROLLER"):
    _CONTROLLER = _peer_bridge._CONTROLLER


def get_farm_hub_controller() -> FarmHubController:
    """Return the process-wide thread-safe singleton FarmHubController."""
    global _CONTROLLER
    with _SINGLETON_LOCK:
        if _CONTROLLER is None:
            _CONTROLLER = FarmHubController()
        return _CONTROLLER


if __name__ == "execution.farm_hub_bridge":
    if "farm_hub_bridge" in sys.modules:
        sys.modules[__name__] = sys.modules["farm_hub_bridge"]
    else:
        sys.modules["farm_hub_bridge"] = sys.modules[__name__]
