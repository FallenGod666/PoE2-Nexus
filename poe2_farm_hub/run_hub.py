"""
PoE 2 Farm Hub — Native Desktop App Launcher.

Starts the lightweight stdlib server on 127.0.0.1:8765 (or first free port)
without blocking on network calls, and opens Microsoft Edge or Google Chrome in
chromeless `--app=http://127.0.0.1:<port>` desktop window mode (with graceful
fallback to the default system browser).

If an instance is already running on the target port (`/api/health` responds),
simply opens a new app window pointing to the existing server instead of
spawning a duplicate backend.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import threading
import time
from typing import List, Optional
import urllib.request
import webbrowser

HUB_DIR = Path(__file__).resolve().parent
if str(HUB_DIR) not in sys.path:
    sys.path.insert(0, str(HUB_DIR))

import server as hub_server  # noqa: E402

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
WINDOW_SIZE = "1420,900"


def _check_existing_hub(host: str, port: int, timeout: float = 0.25) -> bool:
    """Return True if a healthy PoE 2 Farm Hub instance is already listening on host:port."""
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
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def _pick_port(host: str, preferred_port: int) -> int:
    if preferred_port == 0:
        return 0
    if _is_port_free(host, preferred_port):
        return preferred_port
    for candidate in range(preferred_port + 1, preferred_port + 21):
        if _is_port_free(host, candidate):
            return candidate
    return 0


def _find_chromium_app_browser() -> Optional[str]:
    """Locate Microsoft Edge or Google Chrome on Windows for native `--app` mode."""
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
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    profile = Path(base) / "PoE2FarmHub" / "app_profile"
    profile.mkdir(parents=True, exist_ok=True)
    return profile


def launch_desktop_window(url: str, window_size: str = WINDOW_SIZE) -> Optional[subprocess.Popen]:
    """
    Launch the URL in a clean chromeless Edge/Chrome `--app` window.
    Returns the Popen handle when launched via Edge/Chrome, or None if using `webbrowser.open`.
    """
    browser_exe = _find_chromium_app_browser()
    if browser_exe:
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
        creationflags = 0
        if os.name == "nt":
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            return subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creationflags,
            )
        except Exception:
            pass

    webbrowser.open(url)
    return None


def _wait_until_healthy(host: str, port: int, timeout: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if _check_existing_hub(host, port, timeout=0.25):
            return True
        time.sleep(0.02)
    return False


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="PoE 2 Farm Hub Desktop Launcher")
    parser.add_argument("--host", default=DEFAULT_HOST, help="Server bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="Preferred port (default: 8765)")
    parser.add_argument("--no-browser", action="store_true", help="Start backend only without opening a window")
    parser.add_argument("--popout-temple", action="store_true", help="Open directly in Vaal Temple Pop-Out Mini-Guia mode")
    parser.add_argument("--verbose", action="store_true", help="Enable HTTP access logs")
    args = parser.parse_args(argv)

    suffix = "/?popout=temple" if args.popout_temple else "/"
    win_size = "1080,780" if args.popout_temple else WINDOW_SIZE

    # Reuse already-running PoE 2 Farm Hub instance if healthy on preferred port
    if args.port > 0 and _check_existing_hub(args.host, args.port):
        url = f"http://{args.host}:{args.port}{suffix}"
        print(f"PoE 2 Farm Hub already running at {url}", flush=True)
        if not args.no_browser:
            launch_desktop_window(url, window_size=win_size)
        return 0

    chosen_port = _pick_port(args.host, args.port)
    srv = hub_server.create_server(
        host=args.host,
        port=chosen_port,
        auto_refresh_economy=True,
        verbose=args.verbose,
    )
    actual_port = srv.server_port
    url = f"http://{args.host}:{actual_port}{suffix}"

    srv_thread = threading.Thread(
        target=srv.serve_forever,
        kwargs={"poll_interval": 0.25},
        name="farm-hub-http",
        daemon=True,
    )
    srv_thread.start()

    _wait_until_healthy(args.host, actual_port, timeout=3.0)
    print(f"PoE 2 Farm Hub ready at {url}", flush=True)

    if args.no_browser:
        try:
            while srv_thread.is_alive():
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass
        finally:
            srv.shutdown()
            srv.server_close()
        return 0

    started_at = time.monotonic()
    proc = launch_desktop_window(url, window_size=win_size)

    try:
        if proc is not None:
            proc.wait()
            elapsed = time.monotonic() - started_at
            # If the browser immediately handed off to an existing browser process (< 2s),
            # keep the local server alive until interrupted so the open tab keeps working.
            if elapsed < 2.0:
                while srv_thread.is_alive():
                    time.sleep(0.5)
        else:
            # Fallback browser launched via webbrowser.open — keep server alive until Ctrl+C
            while srv_thread.is_alive():
                time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        srv.shutdown()
        srv.server_close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
