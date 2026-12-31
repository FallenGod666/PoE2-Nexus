"""
PoE2 Nexus Unified Suite Shell — Stdlib HTTP, Module Orchestrator & SSE Server.

Bound strictly to `127.0.0.1:8760`. Lazily starts embedded module servers on first
visit (`workbench`, `farm_hub`, `vaal_temple`, `build_architect`, `copilot`) and
pushes instant in-window navigation commands via SSE so the Profile GUI never
spawns duplicate windows.
"""

from __future__ import annotations

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import queue
import socket
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import urllib.parse

REPO_ROOT = Path(__file__).resolve().parent.parent
if not getattr(sys, "frozen", False):
    _r = str(REPO_ROOT)
    if _r not in sys.path:
        sys.path.insert(0, _r)

SERVICE_NAME = "poe2-nexus-shell"
SERVICE_VERSION = "1.0.0"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8760
SSE_KEEPALIVE_SEC = 15.0

VALID_MODULES = ("workbench", "upgrades", "farm_hub", "vaal_temple", "build_architect", "copilot")


def get_web_dir() -> Path:
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass) / "poe2_nexus_shell" / "web"
    return Path(__file__).resolve().parent / "web"


def _find_brand_asset(rel_candidates: Tuple[str, ...]) -> Optional[Path]:
    roots: List[Path] = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            roots.append(Path(meipass))
    roots.append(REPO_ROOT)
    for root in roots:
        for rel in rel_candidates:
            cand = root / rel
            if cand.is_file():
                return cand
    return None


WEB_DIR = get_web_dir()


def _import_controller(mod_name: str, getter_name: str) -> Optional[Any]:
    for candidate in (mod_name, f"execution.{mod_name}"):
        try:
            mod = __import__(candidate, fromlist=[getter_name])
            getter = getattr(mod, getter_name, None)
            if callable(getter):
                return getter()
        except Exception:
            continue
    return None


class NexusShellHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        server_address: Tuple[str, int],
        web_dir: Optional[Path] = None,
        verbose: bool = False,
    ) -> None:
        self.web_dir = (web_dir or get_web_dir()).resolve()
        self.verbose = verbose
        self._state_lock = threading.RLock()
        self._active_module: str = "workbench"
        self._active_profile: str = ""
        self._active_build: str = ""
        self._module_urls: Dict[str, str] = {}
        self._sse_lock = threading.Lock()
        self._sse_clients: List[queue.Queue] = []
        super().__init__(server_address, NexusShellRequestHandler)

    def has_connected_window(self) -> bool:
        with self._sse_lock:
            return len(self._sse_clients) > 0

    def register_sse_client(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=32)
        with self._sse_lock:
            self._sse_clients.append(q)
        return q

    def unregister_sse_client(self, q: queue.Queue) -> None:
        with self._sse_lock:
            try:
                self._sse_clients.remove(q)
            except ValueError:
                pass

    def broadcast_event(self, event_name: str, payload: Dict[str, Any]) -> int:
        msg = f"event: {event_name}\ndata: {json.dumps(payload, ensure_ascii=False, separators=(',', ':'))}\n\n".encode("utf-8")
        delivered = 0
        with self._sse_lock:
            clients = list(self._sse_clients)
        for q in clients:
            try:
                q.put_nowait(msg)
                delivered += 1
            except queue.Full:
                pass
        return delivered

    def ensure_module_url(
        self,
        module: str,
        profile: str = "",
        build_path: str = "",
    ) -> Tuple[bool, str]:
        mod = str(module or "workbench").strip().lower()
        if mod not in VALID_MODULES:
            return False, f"Módulo inválido: {mod}"

        clean_profile = str(profile or "").strip()
        clean_build = str(build_path or "").strip()

        try:
            if mod in ("workbench", "upgrades"):
                ctrl = _import_controller("workbench_bridge", "get_workbench_controller")
                if ctrl is None:
                    return False, "Character Workbench indisponível."
                base = ctrl.ensure_started()
                params: Dict[str, str] = {"tab": "upgrades" if mod == "upgrades" else "home"}
                if clean_build:
                    params["build"] = clean_build
                url = f"{base}/?" + urllib.parse.urlencode(params)
            elif mod in ("farm_hub", "vaal_temple"):
                ctrl = _import_controller("farm_hub_bridge", "get_farm_hub_controller")
                if ctrl is None:
                    return False, "Farm Hub indisponível."
                base = ctrl.ensure_started()
                params: Dict[str, str] = {}
                if clean_profile:
                    params["profile"] = clean_profile
                if mod == "vaal_temple":
                    params["tab"] = "temple"
                    params["popout"] = "temple"
                url = f"{base}/" + (("?" + urllib.parse.urlencode(params)) if params else "")
            elif mod == "build_architect":
                ctrl = _import_controller("build_architect_bridge", "get_build_architect_controller")
                if ctrl is None:
                    return False, "Build Architect indisponível."
                base = ctrl.ensure_started()
                params = {}
                if clean_profile:
                    params["profile"] = clean_profile
                url = f"{base}/" + (("?" + urllib.parse.urlencode(params)) if params else "")
            elif mod == "copilot":
                ctrl = _import_controller("v3_lab_bridge", "get_v3_lab_controller")
                if ctrl is None:
                    return False, "Co-Piloto indisponível."
                base = ctrl.ensure_started()
                url = f"{base}/?tab=copilot&only=copilot"
            else:
                return False, f"Módulo desconhecido: {mod}"

            with self._state_lock:
                self._module_urls[mod] = url
            return True, url
        except Exception as exc:
            return False, str(exc)

    def set_navigation(self, module: str, profile: str = "", build_path: str = "") -> Dict[str, Any]:
        mod = str(module or "workbench").strip().lower()
        if mod not in VALID_MODULES:
            mod = "workbench"
        with self._state_lock:
            self._active_module = mod
            if profile:
                self._active_profile = str(profile).strip()
            if build_path:
                self._active_build = str(build_path).strip()
            snap = {
                "module": self._active_module,
                "profile": self._active_profile,
                "build": self._active_build,
                "ts": time.time(),
            }
        delivered = self.broadcast_event("navigate", snap)
        snap["delivered"] = delivered
        return snap

    def get_shell_state(self) -> Dict[str, Any]:
        with self._state_lock:
            return {
                "ok": True,
                "active_module": self._active_module,
                "profile": self._active_profile,
                "build": self._active_build,
                "module_urls": dict(self._module_urls),
                "connected_windows": 1 if self.has_connected_window() else 0,
            }


class NexusShellRequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: NexusShellHTTPServer  # type: ignore[assignment]

    def setup(self) -> None:
        super().setup()
        try:
            self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass

    def log_message(self, format: str, *args: Any) -> None:
        if getattr(self.server, "verbose", False):
            super().log_message(format, *args)

    def _send_json(self, status: int, payload: Dict[str, Any]) -> None:
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        try:
            self.send_response(int(status))
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-cache, no-store")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(raw)
        except OSError:
            pass

    def _read_json(self) -> Tuple[Optional[dict], Optional[str]]:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None, "invalid_content_length"
        if length <= 0:
            return {}, None
        if length > 1024 * 1024:
            return None, "payload_too_large"
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            return None, "invalid_json"
        if not isinstance(data, dict):
            return None, "json_object_required"
        return data, None

    def _serve_static(self, req_path: str) -> None:
        rel = "index.html" if req_path in ("", "/") else req_path.lstrip("/")
        if ".." in rel or "\\" in rel:
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "forbidden"})
            return
        candidate = (self.server.web_dir / rel).resolve()
        try:
            candidate.relative_to(self.server.web_dir)
        except ValueError:
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "forbidden"})
            return
        if not candidate.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not_found"})
            return
        ctype, _ = mimetypes.guess_type(str(candidate))
        data = candidate.read_bytes()
        try:
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", f"{ctype or 'application/octet-stream'}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-cache, no-store")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)
        except OSError:
            pass

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path

        if path in ("/favicon.ico", "/nexus-icon.png"):
            if path == "/favicon.ico":
                asset = _find_brand_asset(("icon.ico", "assets/favicon_32.png", "assets/poe2_nexus_icon.png"))
                ctype = "image/x-icon"
            else:
                asset = _find_brand_asset(("assets/poe2_nexus_icon.png", "assets/favicon_32.png", "icon.ico"))
                ctype = "image/png"
            if asset is not None:
                data = asset.read_bytes()
                try:
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("Cache-Control", "public, max-age=86400")
                    self.end_headers()
                    if self.command != "HEAD":
                        self.wfile.write(data)
                except OSError:
                    pass
                return

        if path == "/api/health":
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "service": SERVICE_NAME,
                "version": SERVICE_VERSION,
                "port": int(self.server.server_port),
                "connected_windows": 1 if self.server.has_connected_window() else 0,
            })
            return

        if path == "/api/shell/state":
            self._send_json(HTTPStatus.OK, self.server.get_shell_state())
            return

        if path == "/api/shell/events":
            q = self.server.register_sse_client()
            try:
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "keep-alive")
                self.end_headers()
                self.wfile.write(b": connected\n\n")
                self.wfile.flush()
                while True:
                    try:
                        chunk = q.get(timeout=SSE_KEEPALIVE_SEC)
                        self.wfile.write(chunk)
                        self.wfile.flush()
                    except queue.Empty:
                        self.wfile.write(b": keepalive\n\n")
                        self.wfile.flush()
            except (OSError, BrokenPipeError, ConnectionResetError):
                pass
            finally:
                self.server.unregister_sse_client(q)
            return

        if path.startswith("/api/"):
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "endpoint_not_found"})
            return

        self._serve_static(path)

    def do_POST(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        body, err = self._read_json()
        if err or body is None:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": err or "bad_request"})
            return

        if path == "/api/shell/ensure-module":
            mod = str(body.get("module") or "workbench").strip().lower()
            prof = str(body.get("profile") or "").strip()
            bpath = str(body.get("build") or "").strip()
            ok, url_or_err = self.server.ensure_module_url(mod, profile=prof, build_path=bpath)
            if ok:
                self._send_json(HTTPStatus.OK, {"ok": True, "module": mod, "url": url_or_err})
            else:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": url_or_err})
            return

        if path == "/api/shell/navigate":
            mod = str(body.get("module") or "workbench").strip().lower()
            prof = str(body.get("profile") or "").strip()
            bpath = str(body.get("build") or "").strip()
            snap = self.server.set_navigation(mod, profile=prof, build_path=bpath)
            self._send_json(HTTPStatus.OK, {"ok": True, **snap})
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "endpoint_not_found"})


def create_server(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    verbose: bool = False,
) -> NexusShellHTTPServer:
    return NexusShellHTTPServer((host, int(port)), verbose=verbose)
