"""
PoE2 Nexus — Native Build Architect (Lvl 1 -> 100 + Official Passive Tree) Bridge.

Manages the embedded `poe2_build_architect.server` ThreadingHTTPServer in-process
on a lightweight daemon thread on port `8790` (strictly isolated from Farm Hub
`8765` and v3.0 Lab `8780`), using package-qualified imports so zero `server.py`
collision is ever possible in dev mode or PyInstaller `--onefile`.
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
DEFAULT_PORT = 8790
PORT_SCAN_RANGE = 20
ARCHITECT_WINDOW_SIZE = "1460,920"
EXPECTED_SERVICE = "poe2-build-architect"


def _ensure_repo_root_on_path() -> None:
    if getattr(sys, "frozen", False):
        return
    repo_root = Path(__file__).resolve().parent.parent
    if repo_root.is_dir():
        s = str(repo_root)
        if s not in sys.path:
            sys.path.insert(0, s)


def _import_architect_server() -> Any:
    _ensure_repo_root_on_path()
    import poe2_build_architect.server as arch_server

    return arch_server


def _check_existing_architect(host: str, port: int, timeout: float = 0.25) -> bool:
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
        if _check_existing_architect(host, port, timeout=0.25):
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
    profile = Path(base) / "PoE2BuildArchitect" / "app_profile"
    profile.mkdir(parents=True, exist_ok=True)
    return profile


def _launch_desktop_window(url: str, window_size: str = ARCHITECT_WINDOW_SIZE) -> bool:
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


class BuildArchitectController:
    """Thread-safe singleton controller for the embedded PoE 2 Build Architect server."""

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
        with self._lock:
            if (
                self._server is not None
                and self._thread is not None
                and self._thread.is_alive()
                and self._url
            ):
                return self._url

            if self._external and self._port > 0 and self._url:
                if _check_existing_architect(self._host, self._port):
                    return self._url
                self._external = False
                self._port = 0
                self._url = ""

            if preferred_port > 0 and _check_existing_architect(host, preferred_port):
                self._server = None
                self._thread = None
                self._external = True
                self._host = host
                self._port = int(preferred_port)
                self._url = f"http://{host}:{self._port}"
                return self._url

            arch_server = _import_architect_server()
            chosen_port = _pick_free_port(host, int(preferred_port))
            try:
                srv = arch_server.create_server(
                    host=host,
                    port=chosen_port,
                    auto_refresh=True,
                    verbose=False,
                )
            except OSError:
                srv = arch_server.create_server(
                    host=host,
                    port=0,
                    auto_refresh=True,
                    verbose=False,
                )

            actual_port = int(srv.server_port)
            thread = threading.Thread(
                target=srv.serve_forever,
                kwargs={"poll_interval": 0.2},
                name="build-architect-http",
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

    def open_architect(
        self,
        class_name: Optional[str] = None,
        build_id: Optional[str] = None,
        profile: Optional[str] = None,
    ) -> Tuple[bool, str]:
        try:
            base_url = self.ensure_started()
            params = {}
            clean_profile = str(profile or "").strip()
            if clean_profile:
                params["profile"] = clean_profile
            if class_name:
                params["class"] = str(class_name)
            if build_id:
                params["build"] = str(build_id)
            target_url = f"{base_url}/"
            if params:
                target_url += "?" + urllib.parse.urlencode(params)
            launched = _launch_desktop_window(target_url, window_size=ARCHITECT_WINDOW_SIZE)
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
            srv = self._server

        build_count = 34
        node_count = 5023
        if srv is not None:
            try:
                build_count = len(srv.catalog.list_builds())
            except Exception:
                pass
            try:
                node_count = len(srv.tree_loader.nodes)
            except Exception:
                pass

        return {
            "running": bool(running),
            "url": str(url),
            "port": int(port),
            "build_count": int(build_count),
            "node_count": int(node_count),
        }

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
_CONTROLLER: Optional[BuildArchitectController] = None

_peer = (
    sys.modules.get("build_architect_bridge")
    if __name__ == "execution.build_architect_bridge"
    else sys.modules.get("execution.build_architect_bridge")
)
if _peer is not None and hasattr(_peer, "_CONTROLLER"):
    _CONTROLLER = _peer._CONTROLLER


def get_build_architect_controller() -> BuildArchitectController:
    global _CONTROLLER
    with _SINGLETON_LOCK:
        if _CONTROLLER is None:
            _CONTROLLER = BuildArchitectController()
        return _CONTROLLER


if __name__ == "execution.build_architect_bridge":
    if "build_architect_bridge" in sys.modules:
        sys.modules[__name__] = sys.modules["build_architect_bridge"]
    else:
        sys.modules["build_architect_bridge"] = sys.modules[__name__]
