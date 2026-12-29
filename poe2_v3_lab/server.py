"""
PoE2 Nexus — Multi-Slot Budget Optimizer & Session Co-Pilot Stdlib HTTP/REST/SSE Server.

Zero external dependencies (Python stdlib `http.server.ThreadingHTTPServer`).
- Bound strictly to `127.0.0.1` on default port `8780` (isolated from Farm Hub on `8765`).
- Supports CLI `--port <int>` and programmatic `create_server(host="127.0.0.1", port=8780, state_path=None)`.
- `TCP_NODELAY`, `allow_reuse_address`, `daemon_threads = True`, cold start < 100ms.
- Serves static assets from `poe2_v3_lab/web/` with `Cache-Control: no-cache, no-store`
  and strict path traversal protection (403/404).
- Implements all REST & true Server-Sent Events (`text/event-stream`) endpoints from `ARCHITECTURE.md`:
  - GET  /api/health
  - GET  /api/optimizer/builds
  - POST /api/optimizer/audit
  - POST /api/optimizer/run
  - GET  /api/optimizer/job/<job_id>
  - GET  /api/copilot/state
  - GET  /api/copilot/stream
  - POST /api/copilot/config
  - POST /api/copilot/watcher
  - POST /api/copilot/drop
  - POST /api/copilot/clipboard
  - POST /api/copilot/simulate
  - POST /api/copilot/reset
- Persists Co-Pilot session state atomically (`tmp -> os.replace`) to `poe2_v3_lab/lab_state.json`
  (or `state_path` override in tests).
"""

from __future__ import annotations

import argparse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib
import json
import mimetypes
import os
from pathlib import Path
import queue
import socket
import sys
import threading
import time
from typing import Any, Dict, List, Optional, Tuple, Union
import urllib.parse
import webbrowser

def get_bundle_lab_dir() -> Path:
    """Return read-only poe2_v3_lab asset directory (`sys._MEIPASS/poe2_v3_lab` when frozen, local dir in dev)."""
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass) / "poe2_v3_lab"
    return Path(__file__).resolve().parent


def get_web_dir() -> Path:
    """Return read-only web static asset directory."""
    return get_bundle_lab_dir() / "web"


def get_v3_lab_data_dir(data_dir: Optional[Union[Path, str]] = None) -> Path:
    """
    Return persistent writable runtime directory for `lab_state.json`.
    - Explicit `data_dir` override always wins (auto-created if missing).
    - When frozen (PyInstaller `--onefile`): resolves to
      `%LOCALAPPDATA%\\PoE2-Nexus\\v3_lab` (fallback `%APPDATA%` / `~`), creates directory,
      and auto-migrates legacy `PoE2-Nexus\\v3_lab\\lab_state.json` if present.
    - When NOT frozen (dev / standalone): preserves local `poe2_v3_lab/` path.
    """
    if data_dir is not None:
        target = Path(data_dir)
        target.mkdir(parents=True, exist_ok=True)
        return target

    if getattr(sys, "frozen", False):
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or str(Path.home())
        target = Path(base) / "PoE2-Nexus" / "v3_lab"
        target.mkdir(parents=True, exist_ok=True)
        legacy = Path(base) / "PoE2-Nexus" / "v3_lab" / "lab_state.json"
        if legacy.is_file() and not (target / "lab_state.json").is_file():
            try:
                import shutil
                shutil.copy2(legacy, target / "lab_state.json")
            except Exception:
                pass
        return target

    return Path(__file__).resolve().parent


def get_default_state_path(data_dir: Optional[Union[Path, str]] = None) -> Path:
    """Return persistent writable path for `lab_state.json`."""
    return get_v3_lab_data_dir(data_dir=data_dir) / "lab_state.json"


LAB_DIR = get_bundle_lab_dir()
REPO_ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = get_web_dir()
DEFAULT_STATE_PATH = get_default_state_path()

# Ensure ONLY repo root is on sys.path in non-frozen dev mode so `poe2_v3_lab.*`
# package imports work without ever inserting `poe2_v3_lab/` onto `sys.path`
# (which would risk shadowing `poe2_farm_hub/server.py`).
if not getattr(sys, "frozen", False):
    _repo_root_str = str(REPO_ROOT)
    if REPO_ROOT.is_dir() and _repo_root_str not in sys.path:
        sys.path.insert(0, _repo_root_str)

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8780
SERVICE_NAME = "poe2-v3-lab"
SERVICE_VERSION = "3.0.0-lab"
SSE_KEEPALIVE_SECONDS = 15.0
MAX_JSON_BODY_BYTES = 2 * 1024 * 1024  # 2 MiB (safe ceiling for clipboard/XML paths)

MIME_OVERRIDES: Dict[str, str] = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
}


def _import_sibling(module_name: str) -> Any:
    """
    Import a sibling module strictly under the `poe2_v3_lab.*` package namespace
    so all callers share one module instance with zero singleton split and zero
    top-level `server.py` collision with `poe2_farm_hub`.
    """
    pkg_name = f"poe2_v3_lab.{module_name}"
    if pkg_name in sys.modules:
        return sys.modules[pkg_name]

    if __package__ == "poe2_v3_lab" or getattr(sys, "frozen", False):
        return importlib.import_module(pkg_name)

    try:
        return importlib.import_module(pkg_name)
    except Exception:
        if module_name in sys.modules:
            return sys.modules[module_name]
        return importlib.import_module(module_name)


def _get_economy_live() -> Optional[Any]:
    """Read-only optional import of v2.6.0 `poe2_farm_hub.economy_live`."""
    for mod_name in ("poe2_farm_hub.economy_live", "economy_live"):
        if mod_name in sys.modules:
            return sys.modules[mod_name]
    try:
        return importlib.import_module("poe2_farm_hub.economy_live")
    except Exception:
        try:
            return importlib.import_module("economy_live")
        except Exception:
            return None


def _get_economy_status() -> str:
    """Non-blocking (< 5ms) economy status lookup with safe offline fallback."""
    eco = _get_economy_live()
    if eco is None:
        return "baseline"
    try:
        snap = eco.get_snapshot()
        if isinstance(snap, dict):
            status = snap.get("economy_status")
            if isinstance(status, str) and status:
                return status
    except Exception:
        pass
    return "baseline"


def _start_economy_refresh_async() -> None:
    """Trigger non-blocking background `poe.ninja` refresh (never stalls startup)."""
    eco = _get_economy_live()
    if eco is None:
        return
    try:
        fn = getattr(eco, "start_background_refresh_if_needed", None)
        if callable(fn):
            fn()
    except Exception:
        pass


def _is_int_strict(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number_strict(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


class LabStatePersister:
    """Thread-safe atomic JSON state persistence (`tmp -> os.replace`) for Co-Pilot session state."""

    def __init__(self, state_path: Union[Path, str]) -> None:
        self.path = Path(state_path)
        self._lock = threading.Lock()

    def load(self) -> Optional[dict]:
        with self._lock:
            if not self.path.is_file():
                return None
            try:
                raw = self.path.read_text(encoding="utf-8")
                data = json.loads(raw)
                return data if isinstance(data, dict) else None
            except Exception:
                return None

    def save(self, state: dict) -> bool:
        if not isinstance(state, dict):
            return False
        payload = json.dumps(state, ensure_ascii=False, indent=2)
        with self._lock:
            tmp_path: Optional[Path] = None
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                tmp_name = f"{self.path.name}.tmp.{os.getpid()}.{threading.get_ident()}"
                tmp_path = self.path.with_name(tmp_name)
                with open(tmp_path, "w", encoding="utf-8") as fh:
                    fh.write(payload)
                    fh.flush()
                    try:
                        os.fsync(fh.fileno())
                    except OSError:
                        pass
                os.replace(tmp_path, self.path)
                return True
            except Exception:
                if tmp_path is not None:
                    try:
                        if tmp_path.exists():
                            tmp_path.unlink()
                    except OSError:
                        pass
                return False

    def restore_into_copilot(self, copilot: Any) -> None:
        """Restore persisted full session state (or legacy config snapshot) into `CopilotEngine`."""
        data = self.load()
        if not isinstance(data, dict):
            return
        # Prefer full round-trip restore via CopilotEngine.import_state()
        if hasattr(copilot, "import_state") and callable(copilot.import_state):
            try:
                if "schema_version" in data or "drops_log" in data or "mech_stats" in data:
                    copilot.import_state(data)
                    return
            except Exception:
                pass
        session = data.get("session")
        if not isinstance(session, dict):
            return
        try:
            mech_id = session.get("mechanic_id")
            target_maps = session.get("target_maps")
            investment_div = session.get("investment_div")
            target_map_seconds = session.get("target_map_seconds")
            if (
                isinstance(mech_id, str)
                and mech_id.strip()
                and _is_int_strict(target_maps)
                and target_maps >= 1
                and _is_number_strict(investment_div)
                and float(investment_div) >= 0.0
                and _is_int_strict(target_map_seconds)
                and target_map_seconds >= 10
            ):
                copilot.configure_session(
                    mechanic_id=mech_id.strip(),
                    target_maps=int(target_maps),
                    investment_div=float(investment_div),
                    target_map_seconds=int(target_map_seconds),
                )
        except Exception:
            pass


def _format_sse_frame(item: Any, fallback_state_fn: Any) -> bytes:
    """Normalize any queued pub/sub message into a valid SSE `event: state\\ndata: ...\\n\\n` frame."""
    if isinstance(item, bytes):
        text = item.decode("utf-8", errors="replace")
        if text.startswith("event:") or text.startswith("data:") or text.startswith(":"):
            return (text.rstrip("\r\n") + "\n\n").encode("utf-8")
        return f"event: state\ndata: {text}\n\n".encode("utf-8")

    if isinstance(item, str):
        if item.startswith("event:") or item.startswith("data:") or item.startswith(":"):
            return (item.rstrip("\r\n") + "\n\n").encode("utf-8")
        return f"event: state\ndata: {item}\n\n".encode("utf-8")

    if isinstance(item, dict):
        if (
            "event" in item
            and "data" in item
            and isinstance(item["event"], str)
            and len(item) <= 3
        ):
            ev_name = item["event"].strip() or "state"
            ev_data = item["data"]
            serialized = (
                ev_data
                if isinstance(ev_data, str)
                else json.dumps(ev_data, ensure_ascii=False, separators=(",", ":"))
            )
            return f"event: {ev_name}\ndata: {serialized}\n\n".encode("utf-8")
        serialized = json.dumps(item, ensure_ascii=False, separators=(",", ":"))
        return f"event: state\ndata: {serialized}\n\n".encode("utf-8")

    state = fallback_state_fn()
    serialized = json.dumps(state, ensure_ascii=False, separators=(",", ":"))
    return f"event: state\ndata: {serialized}\n\n".encode("utf-8")


class V3LabHTTPServer(ThreadingHTTPServer):
    """Multi-threaded loopback HTTP/SSE server for PoE2 Nexus Lab."""

    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        server_address: Tuple[str, int],
        copilot: Any,
        state_persister: LabStatePersister,
        web_dir: Optional[Union[Path, str]] = None,
        verbose: bool = False,
    ) -> None:
        self.copilot = copilot
        self.state_persister = state_persister
        self.web_dir = Path(web_dir if web_dir is not None else get_web_dir()).resolve()
        self.verbose = verbose
        self._shutdown_event = threading.Event()
        self._profile_lock = threading.Lock()
        self.profile_builds: Dict[str, str] = {}
        self.synced_active_build: str = ""
        try:
            saved = self.state_persister.load()
            if isinstance(saved, dict) and isinstance(saved.get("profile_builds"), dict):
                self.profile_builds = {
                    str(k).strip(): str(v).strip()
                    for k, v in saved["profile_builds"].items()
                    if str(k).strip() and str(v).strip()
                }
        except Exception:
            pass
        super().__init__(server_address, V3LabRequestHandler)

    def set_profile_build(self, profile: str, build_path: str) -> None:
        prof = str(profile or "").strip()
        bpath = str(build_path or "").strip()
        if not prof or not bpath:
            return
        with self._profile_lock:
            self.profile_builds[prof] = bpath
        self.persist_copilot_state()

    def set_synced_build(self, build_path: str, profile: str = "") -> None:
        bpath = str(build_path or "").strip()
        prof = str(profile or "").strip()
        if not bpath:
            return
        with self._profile_lock:
            self.synced_active_build = bpath
            if prof:
                self.profile_builds[prof] = bpath
        if prof:
            self.persist_copilot_state()

    def get_preferred_build_path(self, builds: List[dict], profile: str = "") -> str:
        real_builds = [b for b in builds if not b.get("is_demo")]
        if not real_builds:
            return str(builds[0].get("path") or "") if builds else ""

        real_paths = {str(b.get("path") or "") for b in real_builds}
        prof = str(profile or "").strip()
        with self._profile_lock:
            saved_for_prof = self.profile_builds.get(prof, "") if prof else ""
            synced = self.synced_active_build

        if saved_for_prof and saved_for_prof in real_paths:
            return saved_for_prof
        if synced and synced in real_paths:
            return synced
        if prof:
            prof_low = prof.lower()
            for b in real_builds:
                lbl = str(b.get("label") or "").strip().lower()
                stem = Path(str(b.get("path") or "")).stem.lower()
                if prof_low == lbl or prof_low == stem:
                    return str(b.get("path") or "")
        return str(real_builds[0].get("path") or "")

    def persist_copilot_state(self, state: Optional[dict] = None) -> None:
        try:
            if hasattr(self.copilot, "export_state") and callable(self.copilot.export_state):
                snapshot = self.copilot.export_state()
            else:
                snapshot = state if isinstance(state, dict) else self.copilot.get_state()
            if isinstance(snapshot, dict):
                with self._profile_lock:
                    if self.profile_builds:
                        snapshot["profile_builds"] = dict(self.profile_builds)
            self.state_persister.save(snapshot)
        except Exception:
            pass

    def shutdown(self) -> None:
        # Signal all active SSE stream loops to exit promptly before stopping accept loop.
        self._shutdown_event.set()
        super().shutdown()


class V3LabRequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: V3LabHTTPServer  # type: ignore[assignment]

    def setup(self) -> None:
        super().setup()
        try:
            self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass

    def log_message(self, format: str, *args: Any) -> None:
        if getattr(self.server, "verbose", False):
            super().log_message(format, *args)

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        try:
            self.send_response(int(status))
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache, no-store")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass

    def _send_bytes(
        self,
        status: int,
        content_type: str,
        data: bytes,
        cache_control: str = "no-cache, no-store",
    ) -> None:
        try:
            self.send_response(int(status))
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", cache_control)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass

    def _read_json_body(self) -> Tuple[Optional[dict], Optional[str]]:
        length_header = self.headers.get("Content-Length")
        if not length_header:
            return {}, None
        try:
            length = int(length_header)
        except ValueError:
            return None, "invalid_content_length"
        if length == 0:
            return {}, None
        if length < 0 or length > MAX_JSON_BODY_BYTES:
            return None, "payload_too_large"
        raw = self.rfile.read(length)
        if not raw.strip():
            return {}, None
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except Exception:
            return None, "invalid_json"
        if not isinstance(parsed, dict):
            return None, "json_must_be_object"
        return parsed, None

    def _serve_static(self, req_path: str) -> None:
        # Strict path traversal protection across raw, single-decoded, and double-decoded paths.
        decoded_once = urllib.parse.unquote(req_path)
        decoded_twice = urllib.parse.unquote(decoded_once)
        for candidate in (req_path, decoded_once, decoded_twice):
            if "\x00" in candidate or "\\" in candidate:
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "forbidden_path"})
                return
            if "/../" in candidate or candidate.endswith("/..") or candidate.startswith("../"):
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "forbidden_path"})
                return

        rel = "index.html" if decoded_once in ("", "/") else decoded_once.lstrip("/")
        parts = Path(rel).parts
        if not parts or any(p in ("..", "") for p in parts):
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "forbidden_path"})
            return

        web_root = self.server.web_dir
        try:
            target = (web_root / rel).resolve()
            target.relative_to(web_root)
        except Exception:
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "forbidden_path"})
            return

        if not target.exists() or not target.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "file_not_found"})
            return

        ext = target.suffix.lower()
        ctype = MIME_OVERRIDES.get(ext)
        if not ctype:
            guessed, _ = mimetypes.guess_type(str(target))
            ctype = guessed or "application/octet-stream"

        try:
            data = target.read_bytes()
        except OSError:
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": "read_failed"})
            return

        self._send_bytes(HTTPStatus.OK, ctype, data, cache_control="no-cache, no-store")

    def _handle_copilot_stream(self) -> None:
        """True Server-Sent Events (`text/event-stream`) endpoint for live Co-Pilot updates."""
        copilot = self.server.copilot

        if self.command == "HEAD":
            try:
                self.send_response(int(HTTPStatus.OK))
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
                self.send_header("Connection", "close")
                self.send_header("X-Accel-Buffering", "no")
                self.end_headers()
            except OSError:
                pass
            self.close_connection = True
            return

        sub_queue: Optional[queue.Queue] = None
        try:
            # Subscribe BEFORE fetching initial snapshot so no mutation between them is lost.
            sub_queue = copilot.subscribe()
            initial_state = copilot.get_state()

            self.send_response(int(HTTPStatus.OK))
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
            self.send_header("Connection", "close")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()
            self.close_connection = True

            initial_frame = _format_sse_frame(initial_state, copilot.get_state)
            self.wfile.write(initial_frame)
            self.wfile.flush()

            last_sent = time.monotonic()

            while not self.server._shutdown_event.is_set():
                try:
                    item = sub_queue.get(timeout=0.5)
                except queue.Empty:
                    now = time.monotonic()
                    if now - last_sent >= SSE_KEEPALIVE_SECONDS:
                        self.wfile.write(b": ping\n\n")
                        self.wfile.flush()
                        last_sent = now
                    continue

                frame = _format_sse_frame(item, copilot.get_state)
                self.wfile.write(frame)
                self.wfile.flush()
                last_sent = time.monotonic()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass
        finally:
            if sub_queue is not None:
                try:
                    copilot.unsubscribe(sub_queue)
                except Exception:
                    pass

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path

        if path == "/api/health":
            self._send_json(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "service": SERVICE_NAME,
                    "version": SERVICE_VERSION,
                    "port": int(self.server.server_port),
                    "economy_status": _get_economy_status(),
                },
            )
            return

        if path == "/api/optimizer/builds":
            qs = urllib.parse.parse_qs(parsed.query)
            profile = (qs.get("profile") or [""])[0].strip()
            try:
                opt = _import_sibling("budget_optimizer")
                builds = opt.list_available_builds()
            except Exception as exc:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"ok": False, "error": f"optimizer_error: {exc}"},
                )
                return
            preferred = self.server.get_preferred_build_path(builds, profile=profile)
            self._send_json(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "builds": builds,
                    "preferred_build_path": preferred,
                    "profile": profile,
                },
            )
            return

        if path.startswith("/api/optimizer/job/"):
            job_id = urllib.parse.unquote(path[len("/api/optimizer/job/"):]).strip("/")
            if not job_id:
                self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "job_not_found"})
                return
            try:
                opt = _import_sibling("budget_optimizer")
                job = opt.get_job_status(job_id)
            except Exception as exc:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"ok": False, "error": f"optimizer_error: {exc}"},
                )
                return
            if not isinstance(job, dict) or job.get("status") == "not_found":
                self._send_json(
                    HTTPStatus.NOT_FOUND,
                    {"ok": False, "error": "job_not_found", "job": job},
                )
                return
            self._send_json(HTTPStatus.OK, {"ok": True, "job": job})
            return

        if path == "/api/copilot/state":
            try:
                state = self.server.copilot.get_state()
            except Exception as exc:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"ok": False, "error": f"copilot_error: {exc}"},
                )
                return
            self._send_json(HTTPStatus.OK, {"ok": True, "state": state})
            return

        if path == "/api/copilot/stream":
            self._handle_copilot_stream()
            return

        if path.startswith("/api/"):
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "endpoint_not_found"})
            return

        self._serve_static(path)

    def do_POST(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path

        body, err = self._read_json_body()
        if err is not None or body is None:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": err or "invalid_payload"})
            return

        if path == "/api/optimizer/audit":
            self._handle_optimizer_audit(body)
            return

        if path == "/api/optimizer/run":
            self._handle_optimizer_run(body)
            return

        if path == "/api/copilot/config":
            self._handle_copilot_config(body)
            return

        if path == "/api/copilot/watcher":
            self._handle_copilot_watcher(body)
            return

        if path == "/api/copilot/drop":
            self._handle_copilot_drop(body)
            return

        if path == "/api/copilot/clipboard":
            self._handle_copilot_clipboard(body)
            return

        if path == "/api/copilot/simulate":
            self._handle_copilot_simulate(body)
            return

        if path == "/api/copilot/reset":
            self._handle_copilot_reset()
            return

        if path == "/api/open-external":
            self._handle_open_external(body)
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "endpoint_not_found"})

    def _handle_open_external(self, body: dict) -> None:
        raw_url = body.get("url")
        live_item_key = str(body.get("live_item_key") or "").strip()
        is_simulated = bool(body.get("is_simulated", False))
        slot = str(body.get("slot") or "").strip()

        if live_item_key:
            try:
                opt = _import_sibling("budget_optimizer")
                direct = opt.resolve_direct_url_by_key(live_item_key, fallback_url=str(raw_url or ""))
                if direct:
                    raw_url = direct
            except Exception:
                pass
        elif is_simulated and slot:
            try:
                opt = _import_sibling("budget_optimizer")
                league = str(body.get("league") or "").strip()
                base_type = str(body.get("base_type") or "").strip()
                rarity = str(body.get("rarity") or "RARE").strip()
                price_div = body.get("price_div")
                raw_url = opt.resolve_live_trade2_url_for_slot(
                    league=league,
                    slot=slot,
                    base_type=base_type,
                    max_price_div=float(price_div) if price_div is not None else None,
                    rarity=rarity,
                )
            except Exception:
                pass

        if not isinstance(raw_url, str) or not raw_url.strip():
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "url must be a non-empty string"})
            return
        url = raw_url.strip()
        parsed = urllib.parse.urlsplit(url)
        host = (parsed.hostname or "").lower()
        allowed = {"www.pathofexile.com", "pathofexile.com", "poe.ninja", "poe2db.tw"}
        if parsed.scheme != "https" or host not in allowed:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "url_not_allowed"})
            return
        try:
            if hasattr(os, "startfile"):
                os.startfile(url)  # type: ignore[attr-defined]
            else:
                webbrowser.open(url, new=2)
        except Exception:
            try:
                webbrowser.open(url, new=2)
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": f"open_failed: {exc}"})
                return
        self._send_json(HTTPStatus.OK, {"ok": True, "url": url})

    def _handle_optimizer_audit(self, body: dict) -> None:
        raw_path = body.get("build_path", "")
        if raw_path is None:
            raw_path = ""
        if not isinstance(raw_path, str):
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "build_path must be a string"})
            return

        try:
            opt = _import_sibling("budget_optimizer")
            build_path = raw_path.strip() or getattr(
                opt, "DEMO_BUILD_PATH", "__demo__:assassin_blade_of_night_84"
            )
            audit = opt.audit_build(build_path)
        except FileNotFoundError as exc:
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": str(exc)})
            return
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return
        except Exception as exc:
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"ok": False, "error": f"audit_failed: {exc}"},
            )
            return

        # Persist selected build per profile when user picks a real PoB2 XML
        req_profile = str(body.get("profile") or "").strip()
        if req_profile and isinstance(audit, dict) and not audit.get("is_demo"):
            try:
                self.server.set_profile_build(req_profile, build_path)
            except Exception:
                pass

        # Sync audited build defenses into Co-Pilot engine so Death Autopsy & Waystone checks stay accurate.
        copilot = self.server.copilot
        if copilot is not None and hasattr(copilot, "set_active_build_defenses"):
            try:
                copilot.set_active_build_defenses(audit)
                self.server.persist_copilot_state()
            except Exception:
                pass

        self._send_json(HTTPStatus.OK, {"ok": True, "audit": audit})

    def _handle_optimizer_run(self, body: dict) -> None:
        if "budget_div" in body and body["budget_div"] is not None:
            if not _is_number_strict(body["budget_div"]) or float(body["budget_div"]) <= 0:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"ok": False, "error": "budget_div must be a positive number"},
                )
                return

        if "goal" in body and body["goal"] is not None:
            if not isinstance(body["goal"], str) or body["goal"] not in ("dps", "ehp", "balanced"):
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"ok": False, "error": "goal must be one of 'dps', 'ehp', 'balanced'"},
                )
                return

        try:
            opt = _import_sibling("budget_optimizer")
            job_id = opt.start_optimization_job(body)
        except (ValueError, TypeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return
        except Exception as exc:
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"ok": False, "error": f"optimizer_run_failed: {exc}"},
            )
            return

        self._send_json(
            HTTPStatus.ACCEPTED,
            {"ok": True, "job_id": str(job_id), "status": "running"},
        )

    def _handle_copilot_config(self, body: dict) -> None:
        copilot = self.server.copilot
        session_keys = ("mechanic_id", "target_maps", "investment_div", "target_map_seconds")
        has_session_cfg = any(k in body and body[k] is not None for k in session_keys)

        try:
            if has_session_cfg:
                cur_session = copilot.get_state().get("session", {})
                mech_id = body.get("mechanic_id", cur_session.get("mechanic_id", "ritual"))
                target_maps = body.get("target_maps", cur_session.get("target_maps", 20))
                investment_div = body.get("investment_div", cur_session.get("investment_div", 5.0))
                target_map_seconds = body.get(
                    "target_map_seconds", cur_session.get("target_map_seconds", 240)
                )

                if not isinstance(mech_id, str) or not mech_id.strip():
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"ok": False, "error": "mechanic_id must be a non-empty string"},
                    )
                    return
                if not _is_int_strict(target_maps) or target_maps < 1:
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"ok": False, "error": "target_maps must be an integer >= 1"},
                    )
                    return
                if not _is_number_strict(investment_div) or float(investment_div) < 0:
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"ok": False, "error": "investment_div must be a number >= 0"},
                    )
                    return
                if not _is_int_strict(target_map_seconds) or target_map_seconds < 10:
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"ok": False, "error": "target_map_seconds must be an integer >= 10"},
                    )
                    return

                copilot.configure_session(
                    mechanic_id=mech_id.strip(),
                    target_maps=int(target_maps),
                    investment_div=float(investment_div),
                    target_map_seconds=int(target_map_seconds),
                )

            watch_action = body.get("watch_action")
            client_txt_path = body.get("client_txt_path")
            if client_txt_path is not None and not isinstance(client_txt_path, str):
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"ok": False, "error": "client_txt_path must be a string"},
                )
                return

            if watch_action is not None:
                if watch_action == "start":
                    copilot.start_watching(path=(client_txt_path.strip() or None) if isinstance(client_txt_path, str) else None)
                elif watch_action == "stop":
                    copilot.stop_watching()
                else:
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"ok": False, "error": "watch_action must be 'start' or 'stop'"},
                    )
                    return
            elif isinstance(client_txt_path, str) and client_txt_path.strip():
                copilot.start_watching(path=client_txt_path.strip())

            state = copilot.get_state()
            self.server.persist_copilot_state(state)
        except (ValueError, TypeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return
        except Exception as exc:
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"ok": False, "error": f"copilot_config_failed: {exc}"},
            )
            return

        self._send_json(HTTPStatus.OK, {"ok": True, "state": state})

    def _handle_copilot_watcher(self, body: dict) -> None:
        copilot = self.server.copilot
        action = body.get("action")
        if action is None:
            action = body.get("watch_action")
        enabled = body.get("enabled")

        raw_path = body.get("client_txt_path")
        if raw_path is None:
            raw_path = body.get("path")
        if raw_path is not None and not isinstance(raw_path, str):
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"ok": False, "error": "client_txt_path must be a string"},
            )
            return
        clean_path = raw_path.strip() if isinstance(raw_path, str) and raw_path.strip() else None

        if action is None and isinstance(enabled, bool):
            action = "start" if enabled else "stop"

        try:
            if action == "start":
                state = copilot.start_watching(path=clean_path)
            elif action == "stop":
                state = copilot.stop_watching()
            elif action is None and clean_path is not None:
                state = copilot.start_watching(path=clean_path)
            else:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"ok": False, "error": "action must be 'start' or 'stop'"},
                )
                return
            self.server.persist_copilot_state(state)
        except (ValueError, TypeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return
        except Exception as exc:
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"ok": False, "error": f"copilot_watcher_failed: {exc}"},
            )
            return

        self._send_json(HTTPStatus.OK, {"ok": True, "state": state})

    def _handle_copilot_drop(self, body: dict) -> None:
        item_name = body.get("item_name")
        if not isinstance(item_name, str) or not item_name.strip():
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"ok": False, "error": "item_name must be a non-empty string"},
            )
            return

        quantity = body.get("quantity", 1)
        if not _is_int_strict(quantity) or quantity < 1:
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"ok": False, "error": "quantity must be an integer >= 1"},
            )
            return

        value_div = body.get("value_div", None)
        if value_div is not None:
            if not _is_number_strict(value_div) or float(value_div) < 0:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"ok": False, "error": "value_div must be a non-negative number or null"},
                )
                return
            value_div = float(value_div)

        try:
            result = self.server.copilot.log_drop(
                item_name=item_name.strip(),
                quantity=int(quantity),
                value_div=value_div,
            )
            state = result.get("state") if isinstance(result, dict) else self.server.copilot.get_state()
            self.server.persist_copilot_state(state)
        except (ValueError, TypeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return
        except Exception as exc:
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"ok": False, "error": f"copilot_drop_failed: {exc}"},
            )
            return

        payload = {"ok": True}
        if isinstance(result, dict):
            payload.update(result)
        else:
            payload["state"] = state
        self._send_json(HTTPStatus.OK, payload)

    def _handle_copilot_clipboard(self, body: dict) -> None:
        text = body.get("text")
        if not isinstance(text, str) or not text.strip():
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"ok": False, "error": "text must be a non-empty string"},
            )
            return

        try:
            result = self.server.copilot.analyze_clipboard_text(text)
            state = result.get("state") if isinstance(result, dict) else self.server.copilot.get_state()
            self.server.persist_copilot_state(state)
        except (ValueError, TypeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return
        except Exception as exc:
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"ok": False, "error": f"copilot_clipboard_failed: {exc}"},
            )
            return

        payload = {"ok": True}
        if isinstance(result, dict):
            payload.update(result)
        else:
            payload["state"] = state
        self._send_json(HTTPStatus.OK, payload)

    def _handle_copilot_simulate(self, body: dict) -> None:
        event_type = body.get("event_type")
        if not isinstance(event_type, str) or not event_type.strip():
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"ok": False, "error": "event_type must be a non-empty string"},
            )
            return

        try:
            result = self.server.copilot.simulate_event(event_type.strip())
            state = result.get("state") if isinstance(result, dict) else self.server.copilot.get_state()
            self.server.persist_copilot_state(state)
        except (ValueError, TypeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return
        except Exception as exc:
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"ok": False, "error": f"copilot_simulate_failed: {exc}"},
            )
            return

        payload = {"ok": True}
        if isinstance(result, dict):
            payload.update(result)
        else:
            payload["event_type"] = event_type.strip()
            payload["state"] = state
        self._send_json(HTTPStatus.OK, payload)

    def _handle_copilot_reset(self) -> None:
        try:
            state = self.server.copilot.reset_session()
            self.server.persist_copilot_state(state)
        except Exception as exc:
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"ok": False, "error": f"copilot_reset_failed: {exc}"},
            )
            return

        self._send_json(HTTPStatus.OK, {"ok": True, "state": state})


def create_server(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    state_path: Optional[Union[Path, str]] = None,
    web_dir: Optional[Union[Path, str]] = None,
    auto_refresh_economy: bool = True,
    copilot: Optional[Any] = None,
    verbose: bool = False,
) -> V3LabHTTPServer:
    """
    Create and bind the PoE2 Nexus Lab ThreadingHTTPServer without blocking on network I/O.
    Supports `port=0` for ephemeral test ports (`server.server_port`) and `state_path` override for QA.
    """
    if auto_refresh_economy:
        _start_economy_refresh_async()

    if copilot is None:
        copilot_mod = _import_sibling("copilot_engine")
        copilot = copilot_mod.get_copilot_engine()

    resolved_state_path = Path(state_path) if state_path is not None else get_default_state_path()
    persister = LabStatePersister(resolved_state_path)
    persister.restore_into_copilot(copilot)

    resolved_web_dir = Path(web_dir) if web_dir is not None else get_web_dir()
    return V3LabHTTPServer(
        (host, int(port)),
        copilot=copilot,
        state_persister=persister,
        web_dir=resolved_web_dir,
        verbose=verbose,
    )


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="PoE2 Nexus Lab Local REST & SSE Server")
    parser.add_argument("--host", default=DEFAULT_HOST, help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="Bind port (default: 8780, 0 = ephemeral)")
    parser.add_argument("--state-path", default=None, help="Optional override path for lab_state.json")
    parser.add_argument("--no-bg-refresh", action="store_true", help="Disable background poe.ninja refresh on startup")
    parser.add_argument("--verbose", action="store_true", help="Enable HTTP access logs")
    args = parser.parse_args(argv)

    srv = create_server(
        host=args.host,
        port=args.port,
        state_path=args.state_path,
        auto_refresh_economy=not args.no_bg_refresh,
        verbose=args.verbose,
    )
    actual_port = srv.server_port
    print(f"PoE2 Nexus Lab listening on http://{args.host}:{actual_port}", flush=True)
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
