"""
PoE2 Nexus Character Workbench — Standalone Launcher (`127.0.0.1:8795`).

Opens a native chromeless Edge/Chrome `--app` window (falling back to default browser).
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import webbrowser

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from poe2_workbench.server import DEFAULT_HOST, DEFAULT_PORT, create_server


def _find_chromium_app() -> str | None:
    local = os.environ.get("LOCALAPPDATA", "")
    p86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    p64 = os.environ.get("ProgramFiles", r"C:\Program Files")
    for cand in (
        os.path.join(p86, "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(p64, "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(local, "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(p64, "Google", "Chrome", "Application", "chrome.exe"),
        os.path.join(p86, "Google", "Chrome", "Application", "chrome.exe"),
    ):
        if os.path.isfile(cand):
            return cand
    return shutil.which("msedge.exe") or shutil.which("chrome.exe")


def launch_window(url: str) -> None:
    browser = _find_chromium_app()
    if browser:
        try:
            subprocess.Popen([browser, f"--app={url}", "--window-size=1520,920"])
            return
        except Exception:
            pass
    webbrowser.open(url, new=2)


def main() -> int:
    parser = argparse.ArgumentParser(description="PoE2 Nexus Character Workbench")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    srv = create_server(host=DEFAULT_HOST, port=args.port, verbose=args.verbose)
    actual_port = int(srv.server_port)
    url = f"http://{DEFAULT_HOST}:{actual_port}/"
    print(f"PoE2 Nexus Workbench online at {url}", flush=True)

    if not args.no_browser:
        threading.Timer(0.25, launch_window, args=(url,)).start()

    try:
        srv.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        pass
    finally:
        srv.shutdown()
        srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
