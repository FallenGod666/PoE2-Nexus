"""
PoE2 Nexus — Native Character Workbench Bridge.

Manages the embedded `poe2_workbench.server` ThreadingHTTPServer in-process on
a lightweight daemon thread at `127.0.0.1:8795` (strictly isolated from Farm Hub
8765, v3.0 Lab 8780, and Build Architect 8790), using package-qualified imports
so zero `server.py` collision occurs in dev mode or PyInstaller `--onefile`.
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
DEFAULT_PORT = 8795
PORT_SCAN_RANGE = 20
WORKBENCH_WINDOW_SIZE = "1480,920"
EXPECTED_SERVICE = "poe2-nexus-workbench"


def _ensure_repo_root_on_path() -> None:
    if getattr(sys, "frozen", False):
        return
    repo_root = Path(__file__).resolve().parent.parent
    if repo_root.is_dir():
        s = str(repo_root)
        if s not in sys.path:
            sys.path.insert(0, s)


def _import_workbench_server() -> Any:
    _ensure_repo_root_on_path()
    import poe2_workbench.server as wb_server

    return wb_server


def _check_existing_workbench(host: str, port: int, timeout: float = 0.25) -> bool:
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


def _wait_until_healthy(host: str, port: int, timeout: float = 2.5) -> bool:
    deadline = time.monotonic() + max(0.1, float(timeout))
    while time.monotonic() < deadline:
        if _check_existing_workbench(host, port, timeout=0.25):
            return True
        time.sleep(0.025)
    return False


def _find_chromium_app_browser() -> Optional[str]:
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
    profile = Path(base) / "PoE2NexusWorkbench" / "app_profile"
    profile.mkdir(parents=True, exist_ok=True)
    return profile


def _launch_desktop_window(url: str, window_size: str = WORKBENCH_WINDOW_SIZE) -> bool:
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


class WorkbenchController:
    """Thread-safe singleton controller for the embedded PoE2 Nexus Character Workbench."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._server: Any = None
        self._thread: Optional[threading.Thread] = None
        self._external: bool = False
        self._host: str = DEFAULT_HOST
        self._port: int = 0
        self._url: str = ""
        self._last_open_ts: float = 0.0
        self._atexit_registered: bool = False

    def ensure_started(self, host: str = DEFAULT_HOST, preferred_port: int = DEFAULT_PORT) -> str:
        with self._lock:
            if (
                self._server is not None
                and self._thread is not None
                and self._thread.is_alive()
                and self._url
            ):
                return self._url

            if self._external and self._port > 0 and self._url:
                if _check_existing_workbench(self._host, self._port):
                    return self._url
                self._external = False
                self._port = 0
                self._url = ""

            if preferred_port > 0 and _check_existing_workbench(host, preferred_port):
                self._server = None
                self._thread = None
                self._external = True
                self._host = host
                self._port = int(preferred_port)
                self._url = f"http://{host}:{self._port}"
                return self._url

            wb_server = _import_workbench_server()
            chosen_port = _pick_free_port(host, int(preferred_port))
            try:
                srv = wb_server.create_server(host=host, port=chosen_port, verbose=False)
            except OSError:
                srv = wb_server.create_server(host=host, port=0, verbose=False)

            actual_port = int(srv.server_port)
            thread = threading.Thread(
                target=srv.serve_forever,
                kwargs={"poll_interval": 0.2},
                name="nexus-workbench-http",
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

        _wait_until_healthy(host, actual_port, timeout=2.5)
        return url

    def open_workbench(self, build_path: Optional[str] = None) -> Tuple[bool, str]:
        try:
            now = time.monotonic()
            with self._lock:
                if (now - self._last_open_ts) < 2.2:
                    return True, self._url or f"http://{DEFAULT_HOST}:{DEFAULT_PORT}/"
                self._last_open_ts = now

            base_url = self.ensure_started()
            target_url = f"{base_url}/"
            clean_build = str(build_path or "").strip()
            if clean_build:
                target_url += "?" + urllib.parse.urlencode({"build": clean_build})
            launched = _launch_desktop_window(target_url, window_size=WORKBENCH_WINDOW_SIZE)
            if not launched:
                return False, f"Falha ao abrir janela do navegador para {target_url}"
            return True, target_url
        except Exception as exc:
            return False, str(exc)

    def get_status(self) -> dict:
        with self._lock:
            if self._server is not None and self._thread is not None:
                running = bool(self._thread.is_alive())
            elif self._external and self._port > 0:
                running = True
            else:
                running = False
            url = str(self._url) if running else ""
            port = int(self._port) if running else 0
        return {"running": bool(running), "url": url, "port": port}

    def shutdown(self) -> None:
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
_CONTROLLER: Optional[WorkbenchController] = None

_peer = (
    sys.modules.get("workbench_bridge")
    if __name__ == "execution.workbench_bridge"
    else sys.modules.get("execution.workbench_bridge")
)
if _peer is not None and hasattr(_peer, "_CONTROLLER"):
    _CONTROLLER = _peer._CONTROLLER


def get_workbench_controller() -> WorkbenchController:
    global _CONTROLLER
    with _SINGLETON_LOCK:
        if _CONTROLLER is None:
            _CONTROLLER = WorkbenchController()
        return _CONTROLLER


if __name__ == "execution.workbench_bridge":
    if "workbench_bridge" in sys.modules:
        sys.modules[__name__] = sys.modules["workbench_bridge"]
    else:
        sys.modules["workbench_bridge"] = sys.modules[__name__]
