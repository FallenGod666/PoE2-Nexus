"""
PoE2 Nexus — Unified Single-Window Suite Bridge (`127.0.0.1:8760`).

Guarantees that clicking Workbench, Farm Hub, Templo Vaal, Build Architect, or
Co-Piloto ALWAYS opens or navigates ONE SINGLE desktop window (`PoE2 Nexus Suite`)
instead of spawning 5 separate windows on the Windows taskbar.
"""

from __future__ import annotations

import atexit
import ctypes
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
DEFAULT_PORT = 8760
PORT_SCAN_RANGE = 20
SUITE_WINDOW_SIZE = "1500,940"
EXPECTED_SERVICE = "poe2-nexus-shell"


def _ensure_repo_root_on_path() -> None:
    if getattr(sys, "frozen", False):
        return
    repo_root = Path(__file__).resolve().parent.parent
    if repo_root.is_dir():
        s = str(repo_root)
        if s not in sys.path:
            sys.path.insert(0, s)


def _import_shell_server() -> Any:
    _ensure_repo_root_on_path()
    import poe2_nexus_shell.server as shell_server

    return shell_server


def _check_existing_shell(host: str, port: int, timeout: float = 0.25) -> Optional[dict]:
    if port <= 0:
        return None
    url = f"http://{host}:{port}/api/health"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            if resp.status != 200:
                return None
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            if isinstance(data, dict) and data.get("ok") is True and data.get("service") == EXPECTED_SERVICE:
                return data
    except Exception:
        pass
    return None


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
        if _check_existing_shell(host, port, timeout=0.25) is not None:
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
    profile = Path(base) / "PoE2NexusSuite" / "app_profile"
    profile.mkdir(parents=True, exist_ok=True)
    return profile


def _resolve_nexus_ico_path() -> Optional[str]:
    roots: List[Path] = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            roots.append(Path(meipass))
    roots.append(Path(__file__).resolve().parent.parent)
    for r in roots:
        cand = r / "icon.ico"
        if cand.is_file():
            return str(cand)
    return None


def _apply_win32_icon_to_hwnd(hwnd: Any) -> bool:
    """Apply the official PoE2 Nexus icon.ico directly onto the Edge/Chrome --app HWND."""
    if os.name != "nt" or not hwnd:
        return False
    ico_path = _resolve_nexus_ico_path()
    if not ico_path:
        return False
    try:
        user32 = ctypes.windll.user32
        IMAGE_ICON = 1
        LR_LOADFROMFILE = 0x00000010
        WM_SETICON = 0x0080
        ICON_SMALL = 0
        ICON_BIG = 1
        h_small = user32.LoadImageW(None, ico_path, IMAGE_ICON, 16, 16, LR_LOADFROMFILE)
        h_big = user32.LoadImageW(None, ico_path, IMAGE_ICON, 32, 32, LR_LOADFROMFILE)
        if h_small:
            user32.SendMessageW(hwnd, WM_SETICON, ICON_SMALL, h_small)
        if h_big:
            user32.SendMessageW(hwnd, WM_SETICON, ICON_BIG, h_big)
        return bool(h_small or h_big)
    except Exception:
        return False


def _find_suite_hwnd() -> Optional[int]:
    if os.name != "nt":
        return None
    try:
        user32 = ctypes.windll.user32
        found_hwnd = ctypes.c_void_p(0)

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def _enum_cb(hwnd, _lparam):
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            if "PoE2 Nexus Suite" in buf.value:
                found_hwnd.value = hwnd
                return False
            return True

        user32.EnumWindows(_enum_cb, 0)
        return int(found_hwnd.value) if found_hwnd.value else None
    except Exception:
        return None


def _schedule_apply_suite_icon() -> None:
    if os.name != "nt":
        return

    def _worker() -> None:
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            hwnd = _find_suite_hwnd()
            if hwnd:
                _apply_win32_icon_to_hwnd(hwnd)
                time.sleep(0.6)
                _apply_win32_icon_to_hwnd(hwnd)
                return
            time.sleep(0.2)

    threading.Thread(target=_worker, name="suite-icon-apply", daemon=True).start()


def _focus_existing_suite_window() -> bool:
    """Bring the already-open 'PoE2 Nexus Suite' desktop window to foreground on Windows."""
    if os.name != "nt":
        return False
    try:
        hwnd = _find_suite_hwnd()
        if hwnd:
            user32 = ctypes.windll.user32
            _apply_win32_icon_to_hwnd(hwnd)
            SW_RESTORE = 9
            if user32.IsIconic(hwnd):
                user32.ShowWindow(hwnd, SW_RESTORE)
            user32.SetForegroundWindow(hwnd)
            return True
    except Exception:
        pass
    return False


def _launch_desktop_window(url: str, window_size: str = SUITE_WINDOW_SIZE) -> bool:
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
            _schedule_apply_suite_icon()
            return True
        except Exception:
            pass
    return bool(webbrowser.open(url, new=2))


class NexusShellController:
    """Thread-safe singleton controller for the unified PoE2 Nexus Suite window."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._server: Any = None
        self._thread: Optional[threading.Thread] = None
        self._external: bool = False
        self._host: str = DEFAULT_HOST
        self._port: int = 0
        self._url: str = ""
        self._last_spawn_ts: float = 0.0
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
                if _check_existing_shell(self._host, self._port) is not None:
                    return self._url
                self._external = False
                self._port = 0
                self._url = ""

            if preferred_port > 0 and _check_existing_shell(host, preferred_port) is not None:
                self._server = None
                self._thread = None
                self._external = True
                self._host = host
                self._port = int(preferred_port)
                self._url = f"http://{host}:{self._port}"
                return self._url

            shell_server = _import_shell_server()
            chosen_port = _pick_free_port(host, int(preferred_port))
            try:
                srv = shell_server.create_server(host=host, port=chosen_port, verbose=False)
            except OSError:
                srv = shell_server.create_server(host=host, port=0, verbose=False)

            actual_port = int(srv.server_port)
            thread = threading.Thread(
                target=srv.serve_forever,
                kwargs={"poll_interval": 0.2},
                name="nexus-shell-http",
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

    def open_module(
        self,
        module: str = "workbench",
        profile: Optional[str] = None,
        build_path: Optional[str] = None,
    ) -> Tuple[bool, str]:
        try:
            base_url = self.ensure_started()
            clean_mod = str(module or "workbench").strip().lower()
            clean_prof = str(profile or "").strip()
            clean_build = str(build_path or "").strip()

            # Check if Unified Window is ALREADY connected (SSE client active)
            has_window = False
            with self._lock:
                srv = self._server
            if srv is not None:
                has_window = bool(srv.has_connected_window())
            else:
                info = _check_existing_shell(self._host, self._port)
                has_window = bool(info and info.get("connected_windows", 0) > 0)

            if has_window:
                # Navigate IN-PLACE inside the existing window + bring it to foreground!
                if srv is not None:
                    srv.set_navigation(clean_mod, profile=clean_prof, build_path=clean_build)
                else:
                    req = urllib.request.Request(
                        f"{base_url}/api/shell/navigate",
                        data=json.dumps({"module": clean_mod, "profile": clean_prof, "build": clean_build}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    try:
                        urllib.request.urlopen(req, timeout=2.0).close()
                    except Exception:
                        pass
                _focus_existing_suite_window()
                return True, base_url

            # Not open yet -> anti-double-click debounce before spawning ONE window
            now = time.monotonic()
            with self._lock:
                if (now - self._last_spawn_ts) < 2.2:
                    _focus_existing_suite_window()
                    return True, base_url
                self._last_spawn_ts = now

            params = {"module": clean_mod}
            if clean_prof:
                params["profile"] = clean_prof
            if clean_build:
                params["build"] = clean_build
            target_url = f"{base_url}/?" + urllib.parse.urlencode(params)
            launched = _launch_desktop_window(target_url, window_size=SUITE_WINDOW_SIZE)
            if not launched:
                return False, f"Falha ao abrir janela para {target_url}"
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
_CONTROLLER: Optional[NexusShellController] = None

_peer = (
    sys.modules.get("nexus_shell_bridge")
    if __name__ == "execution.nexus_shell_bridge"
    else sys.modules.get("execution.nexus_shell_bridge")
)
if _peer is not None and hasattr(_peer, "_CONTROLLER"):
    _CONTROLLER = _peer._CONTROLLER


def get_nexus_shell_controller() -> NexusShellController:
    global _CONTROLLER
    with _SINGLETON_LOCK:
        if _CONTROLLER is None:
            _CONTROLLER = NexusShellController()
        return _CONTROLLER


if __name__ == "execution.nexus_shell_bridge":
    if "nexus_shell_bridge" in sys.modules:
        sys.modules[__name__] = sys.modules["nexus_shell_bridge"]
    else:
        sys.modules["nexus_shell_bridge"] = sys.modules[__name__]
