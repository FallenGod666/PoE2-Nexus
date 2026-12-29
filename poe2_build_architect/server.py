"""
PoE 2 Build Architect — Ultra-Lightweight Stdlib HTTP & REST API Server.

Zero external dependencies (Python stdlib `http.server.ThreadingHTTPServer`).
- Bound strictly to `127.0.0.1` on default port `8790` (isolated from Farm Hub
  on `8765` and v3.0 Lab on `8780`).
- Supports CLI `--port <int>` and programmatic `create_server(...)` factory for
  QA (`port=0`, custom `state_path`, custom `web_dir`, `auto_refresh=True`).
- `TCP_NODELAY`, `allow_reuse_address`, `daemon_threads = True`.
- Pre-serialized + gzip-compressed caching on `/api/tree/graph` (including
  optional `?class=<ClassName>` switchable node names) for `< 10ms` transfers.
- PyInstaller `--onefile` ready (`sys._MEIPASS` read-only `web/` + AppData
  writable `architect_state.json` when `getattr(sys, "frozen", False)` is True).
- Serves static assets from `poe2_build_architect/web/` with `Cache-Control:
  no-cache` and strict path-traversal protection (`403`/`404`).
- Implements all 10 REST API endpoints from `ARCHITECTURE.md`:
  - GET  /api/health
  - GET  /api/classes
  - GET  /api/builds
  - GET  /api/build/<id>
  - GET  /api/build/<id>/export-xml
  - GET  /api/tree/graph
  - GET  /api/pob/local-builds
  - POST /api/pob/compare
  - POST /api/pob/import
  - GET  /api/progress
  - POST /api/progress
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import gzip
import hashlib
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib
import inspect
import json
import mimetypes
import os
from pathlib import Path
import re
import socket
import sys
import threading
from typing import Any, Dict, List, Optional, Tuple, Union
import urllib.parse
import urllib.request
import webbrowser


def get_bundle_architect_dir() -> Path:
    """Return read-only poe2_build_architect asset dir (`sys._MEIPASS` when frozen, local dir in dev)."""
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass) / "poe2_build_architect"
    return Path(__file__).resolve().parent


def get_web_dir() -> Path:
    """Return read-only web static asset directory."""
    return get_bundle_architect_dir() / "web"


def get_architect_data_dir(data_dir: Optional[Union[Path, str]] = None) -> Path:
    """
    Return persistent writable runtime directory for `architect_state.json`.
    - Explicit `data_dir` override always wins (auto-created if missing).
    - When frozen (PyInstaller `--onefile`): resolves to
      `%LOCALAPPDATA%\\PoE2-Nexus\\build_architect` (fallback `%APPDATA%` / `~`),
      ensures the directory exists, and auto-migrates legacy `PoE2-Nexus\\build_architect` data.
    - When NOT frozen (dev / standalone): preserves local `poe2_build_architect/`.
    """
    if data_dir is not None:
        target = Path(data_dir)
        target.mkdir(parents=True, exist_ok=True)
        return target

    if getattr(sys, "frozen", False):
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or str(Path.home())
        target = Path(base) / "PoE2-Nexus" / "build_architect"
        target.mkdir(parents=True, exist_ok=True)
        legacy = Path(base) / "PoE2-Nexus" / "build_architect"
        if legacy.is_dir() and not (target / "architect_state.json").is_file():
            try:
                import shutil
                for entry in legacy.iterdir():
                    dst = target / entry.name
                    if dst.exists():
                        continue
                    if entry.is_file():
                        shutil.copy2(entry, dst)
                    elif entry.is_dir():
                        shutil.copytree(entry, dst, dirs_exist_ok=True)
            except Exception:
                pass
        return target

    return Path(__file__).resolve().parent


def get_default_state_path(data_dir: Optional[Union[Path, str]] = None) -> Path:
    """Return persistent writable path for `architect_state.json`."""
    return get_architect_data_dir(data_dir=data_dir) / "architect_state.json"


ARCHITECT_DIR = get_bundle_architect_dir()
REPO_ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = get_web_dir()
DEFAULT_STATE_PATH = get_default_state_path()

# Ensure ONLY repo root is on sys.path in non-frozen dev mode so
# `poe2_build_architect.*`, `execution.*`, and `poe2_farm_hub.*` resolve
# cleanly without inserting `poe2_build_architect/` onto `sys.path`
# (which would risk shadowing `poe2_farm_hub/server.py` or `poe2_v3_lab/server.py`).
if not getattr(sys, "frozen", False):
    _repo_root_str = str(REPO_ROOT)
    if REPO_ROOT.is_dir() and _repo_root_str not in sys.path:
        sys.path.insert(0, _repo_root_str)

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8790
SERVICE_NAME = "poe2-build-architect"
SERVICE_VERSION = "1.0.0"
DEFAULT_ACTIVE_BUILD_ID = "druid_shaman_wyvern_flame_breath"
DEFAULT_LEVEL = 70
VALID_DETAIL_TABS = {"tree", "roadmap", "gems", "gear", "pob"}
ALLOWED_EXTERNAL_HOSTS = frozenset({
    "www.pathofexile.com",
    "pathofexile.com",
    "poe.ninja",
    "poe2db.tw",
    "mobalytics.gg",
    "www.mobalytics.gg",
    "maxroll.gg",
    "www.maxroll.gg",
})
MAX_JSON_BODY_BYTES = 4 * 1024 * 1024  # 4 MiB (safe ceiling for raw PoB2 XML imports)
MAX_GRAPH_CACHE_ENTRIES = 16

MIME_OVERRIDES: Dict[str, str] = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".xml": "application/xml; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _is_int_strict(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _import_sibling(module_name: str) -> Any:
    """
    Import a sibling module strictly under `poe2_build_architect.<module_name>`
    to avoid singleton splits and top-level `server.py` collisions.
    """
    pkg_name = f"poe2_build_architect.{module_name}"
    if pkg_name in sys.modules:
        return sys.modules[pkg_name]

    if __package__ == "poe2_build_architect" or getattr(sys, "frozen", False):
        return importlib.import_module(pkg_name)

    try:
        return importlib.import_module(pkg_name)
    except Exception:
        if module_name in sys.modules:
            return sys.modules[module_name]
        return importlib.import_module(module_name)


def _get_economy_live() -> Optional[Any]:
    """Read-only optional import of `poe2_farm_hub.economy_live`."""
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


def _get_economy_snapshot() -> Dict[str, Any]:
    """Non-blocking (< 5ms) live economy snapshot with safe offline fallback."""
    eco = _get_economy_live()
    if eco is not None:
        try:
            snap = eco.get_snapshot()
            if isinstance(snap, dict):
                return snap
        except Exception:
            pass
    return {
        "league": "Standard",
        "divine_to_chaos": 100.0,
        "divine_to_exalted": 100.0,
        "economy_status": "baseline",
        "economy_updated_at": "",
    }


def _start_economy_refresh_async() -> None:
    """Trigger non-blocking background `poe.ninja` refresh (never blocks HTTP)."""
    eco = _get_economy_live()
    if eco is None:
        return
    try:
        fn = getattr(eco, "start_background_refresh_if_needed", None)
        if callable(fn):
            fn()
    except Exception:
        pass


def _get_pob_engine() -> Optional[Any]:
    """Read-only optional import of `execution.pob_engine`."""
    for mod_name in ("execution.pob_engine", "pob_engine"):
        if mod_name in sys.modules:
            return sys.modules[mod_name]
    try:
        return importlib.import_module("execution.pob_engine")
    except Exception:
        try:
            return importlib.import_module("pob_engine")
        except Exception:
            return None


def _client_accepts_gzip(accept_encoding: Optional[str]) -> bool:
    """Return True if HTTP `Accept-Encoding` permits gzip responses."""
    if not accept_encoding:
        return False
    for part in accept_encoding.split(","):
        token = part.strip().lower()
        if not token:
            continue
        pieces = [p.strip() for p in token.split(";")]
        encoding = pieces[0]
        if encoding != "gzip":
            continue
        q_val = 1.0
        for param in pieces[1:]:
            if param.startswith("q="):
                try:
                    q_val = float(param[2:])
                except ValueError:
                    q_val = 0.0
        if q_val > 0.0:
            return True
    return False


def _sanitize_filename_token(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", str(value or "build")).strip("._")
    return cleaned or "build"


def _make_default_state() -> Dict[str, Any]:
    return {
        "active_build_id": DEFAULT_ACTIVE_BUILD_ID,
        "current_level": DEFAULT_LEVEL,
        "checked_milestones": {},
        "custom_builds": [],
        "profile_states": {},
        "updated_at": _utc_now_iso(),
    }


def _normalize_state(raw: Optional[dict]) -> Dict[str, Any]:
    state = _make_default_state()
    if not isinstance(raw, dict):
        return state

    active = raw.get("active_build_id")
    if isinstance(active, str) and active.strip():
        state["active_build_id"] = active.strip()

    lvl = raw.get("current_level")
    if _is_int_strict(lvl) and 1 <= lvl <= 100:
        state["current_level"] = int(lvl)

    checked = raw.get("checked_milestones")
    if isinstance(checked, dict):
        clean_checked: Dict[str, List[str]] = {}
        for bid, keys in checked.items():
            if isinstance(bid, str) and bid.strip() and isinstance(keys, list):
                deduped: List[str] = []
                seen = set()
                for item in keys:
                    if isinstance(item, str) and item.strip() and item not in seen:
                        seen.add(item)
                        deduped.append(item)
                clean_checked[bid.strip()] = deduped
        state["checked_milestones"] = clean_checked

    custom_builds = raw.get("custom_builds")
    if isinstance(custom_builds, list):
        clean_custom: List[Dict[str, str]] = []
        seen_ids = set()
        for rec in custom_builds:
            if not isinstance(rec, dict):
                continue
            cid = rec.get("id")
            xml_path = rec.get("xml_path")
            title = rec.get("title")
            if isinstance(cid, str) and cid.strip() and isinstance(xml_path, str) and xml_path.strip():
                if cid in seen_ids:
                    continue
                seen_ids.add(cid)
                clean_custom.append(
                    {
                        "id": cid.strip(),
                        "xml_path": xml_path.strip(),
                        "title": str(title).strip() if isinstance(title, str) and title.strip() else cid.strip(),
                    }
                )
        state["custom_builds"] = clean_custom

    updated = raw.get("updated_at")
    if isinstance(updated, str) and updated.strip():
        state["updated_at"] = updated.strip()

    pstates = raw.get("profile_states")
    if isinstance(pstates, dict):
        clean_ps: Dict[str, Dict[str, Any]] = {}
        for pname, pentry in pstates.items():
            if not isinstance(pname, str) or not pname.strip() or not isinstance(pentry, dict):
                continue
            pbid = pentry.get("build_id")
            plvl = pentry.get("current_level")
            ptab = pentry.get("active_tab")
            pcls = pentry.get("selected_class")
            pasc = pentry.get("selected_asc")
            clean_ps[pname.strip()] = {
                "build_id": pbid.strip() if isinstance(pbid, str) else "",
                "current_level": int(plvl) if (_is_int_strict(plvl) and 1 <= plvl <= 100) else 100,
                "active_tab": ptab if (isinstance(ptab, str) and ptab in VALID_DETAIL_TABS) else "tree",
                "selected_class": pcls.strip() if isinstance(pcls, str) else "",
                "selected_asc": pasc.strip() if isinstance(pasc, str) else "",
            }
        state["profile_states"] = clean_ps

    return state


class ArchitectStatePersister:
    """Thread-safe atomic JSON persistence (`tmp -> fsync -> os.replace`) for `architect_state.json`."""

    def __init__(self, state_path: Union[Path, str]) -> None:
        self.path = Path(state_path)
        self._lock = threading.Lock()

    def load(self) -> Dict[str, Any]:
        with self._lock:
            if not self.path.is_file():
                return _make_default_state()
            try:
                raw = self.path.read_text(encoding="utf-8")
                data = json.loads(raw)
                return _normalize_state(data if isinstance(data, dict) else None)
            except Exception:
                return _make_default_state()

    def save(self, state: Dict[str, Any]) -> bool:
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

    def save_imported_xml_text(self, xml_text: str) -> Path:
        """Persist raw imported PoB2 XML text alongside state_path so custom builds survive restarts."""
        digest = hashlib.sha256(xml_text.encode("utf-8", errors="replace")).hexdigest()[:16]
        imports_dir = self.path.parent / "imported_xmls"
        target = imports_dir / f"import_{digest}.xml"
        with self._lock:
            tmp_path: Optional[Path] = None
            try:
                imports_dir.mkdir(parents=True, exist_ok=True)
                tmp_path = imports_dir / f"import_{digest}.xml.tmp.{os.getpid()}.{threading.get_ident()}"
                with open(tmp_path, "w", encoding="utf-8") as fh:
                    fh.write(xml_text)
                    fh.flush()
                    try:
                        os.fsync(fh.fileno())
                    except OSError:
                        pass
                os.replace(tmp_path, target)
            except Exception:
                if tmp_path is not None:
                    try:
                        if tmp_path.exists():
                            tmp_path.unlink()
                    except OSError:
                        pass
                raise
        return target


def _call_compact_graph_payload(tree_loader: Any, class_name: Optional[str]) -> Dict[str, Any]:
    """
    Call `tree_loader.get_compact_graph_payload(...)` supporting both:
    - `get_compact_graph_payload(class_name=...)` (switchable class node names)
    - `get_compact_graph_payload()` (no parameters)
    """
    fn = tree_loader.get_compact_graph_payload
    try:
        sig = inspect.signature(fn)
        params = list(sig.parameters.values())
    except (TypeError, ValueError):
        params = []

    if class_name:
        param_names = [p.name for p in params]
        if "class_name" in param_names:
            return fn(class_name=class_name)
        if "cls_name" in param_names:
            return fn(cls_name=class_name)
        if any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params):
            return fn(class_name=class_name)
        if params and params[0].kind in (
            inspect.Parameter.POSITIONAL_ONLY,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
        ):
            return fn(class_name)
    return fn()


def _call_list_builds(
    catalog: Any,
    class_name: str,
    ascendancy: str,
    meta_only: Optional[bool],
    tier: str,
) -> List[Dict[str, Any]]:
    """Call `catalog.list_builds(...)` and apply defensive filtering for `tier` & `meta`."""
    fn = catalog.list_builds
    kwargs: Dict[str, Any] = {}
    try:
        sig = inspect.signature(fn)
        param_names = set(sig.parameters.keys())
        has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())
    except (TypeError, ValueError):
        param_names = {"class_name", "ascendancy", "meta_only"}
        has_var_kw = False

    if "class_name" in param_names or has_var_kw:
        kwargs["class_name"] = class_name
    if "ascendancy" in param_names or has_var_kw:
        kwargs["ascendancy"] = ascendancy
    if "meta_only" in param_names or has_var_kw:
        kwargs["meta_only"] = meta_only
    if tier and ("tier" in param_names or has_var_kw):
        kwargs["tier"] = tier

    builds = list(fn(**kwargs) or [])

    # Defensive post-filtering to guarantee exact query behavior across all query params
    if class_name:
        cls_low = class_name.strip().lower()
        builds = [b for b in builds if str(b.get("class_name", "")).strip().lower() == cls_low]
    if ascendancy:
        asc_low = ascendancy.strip().lower()
        builds = [b for b in builds if str(b.get("ascendancy", "")).strip().lower() == asc_low]
    if meta_only is True:
        builds = [
            b
            for b in builds
            if str(b.get("meta_tag", "")).strip().upper().replace("-", "").replace("_", "") == "META"
        ]
    elif meta_only is False:
        builds = [
            b
            for b in builds
            if str(b.get("meta_tag", "")).strip().upper().replace("-", "").replace("_", "") == "OFFMETA"
        ]
    if tier:
        tier_up = tier.strip().upper()
        builds = [b for b in builds if str(b.get("tier", "")).strip().upper() == tier_up]

    return builds


class BuildArchitectHTTPServer(ThreadingHTTPServer):
    """Multi-threaded loopback HTTP/REST server for PoE 2 Build Architect."""

    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        server_address: Tuple[str, int],
        tree_loader: Any,
        catalog: Any,
        state_persister: ArchitectStatePersister,
        initial_state: Dict[str, Any],
        web_dir: Optional[Union[Path, str]] = None,
        verbose: bool = False,
    ) -> None:
        self.tree_loader = tree_loader
        self.catalog = catalog
        self.state_persister = state_persister
        self.web_dir = Path(web_dir if web_dir is not None else get_web_dir()).resolve()
        self.verbose = verbose

        self._state_lock = threading.Lock()
        self._state: Dict[str, Any] = _normalize_state(initial_state)

        # Pre-serialized + pre-gzipped cache for `/api/tree/graph` keyed by normalized class name
        self._graph_cache_lock = threading.Lock()
        self._graph_cache: Dict[str, Tuple[bytes, bytes]] = {}

        # In-memory cache of resolved live PoE 2 Trade2 URLs (avoids redundant API hits)
        self._trade_url_cache_lock = threading.Lock()
        self._trade_url_cache: Dict[str, str] = {}

        super().__init__(server_address, BuildArchitectRequestHandler)

    def resolve_live_trade2_url(self, league: str, trade_query: Dict[str, Any], fallback_url: str) -> str:
        """
        Resolve a live-registered PoE 2 Trade2 search ID via POST /api/trade2/search/poe2/<league>
        so opening the URL in the user's browser NEVER shows 'Failed to load search state'.
        Cached in memory and falls back cleanly to `fallback_url` on timeout or rate-limit.
        """
        league_clean = (league or "Conquerors of Wraeclast").strip() or "Conquerors of Wraeclast"
        payload_bytes = json.dumps(trade_query, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        cache_key = f"{league_clean}|{payload_bytes.decode('utf-8')}"
        with self._trade_url_cache_lock:
            cached = self._trade_url_cache.get(cache_key)
            if cached:
                return cached

        lq = urllib.parse.quote(league_clean, safe="")
        api_url = f"https://www.pathofexile.com/api/trade2/search/poe2/{lq}"
        req = urllib.request.Request(
            api_url,
            data=payload_bytes,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "PoE2-Nexus/3.4 (BuildArchitect)",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=4.0) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            qid = str(data.get("id") or "").strip()
            if qid:
                live_url = f"https://www.pathofexile.com/trade2/search/poe2/{lq}/{qid}"
                with self._trade_url_cache_lock:
                    if len(self._trade_url_cache) >= 256:
                        self._trade_url_cache.clear()
                    self._trade_url_cache[cache_key] = live_url
                return live_url
        except Exception:
            pass
        return fallback_url

    def get_state_snapshot(self) -> Dict[str, Any]:
        with self._state_lock:
            return {
                "active_build_id": self._state["active_build_id"],
                "current_level": self._state["current_level"],
                "checked_milestones": {
                    k: list(v) for k, v in self._state["checked_milestones"].items()
                },
                "custom_builds": [dict(r) for r in self._state["custom_builds"]],
                "profile_states": {
                    k: dict(v) for k, v in self._state.get("profile_states", {}).items()
                },
                "updated_at": self._state["updated_at"],
            }

    def update_progress(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        with self._state_lock:
            if "active_build_id" in patch and patch["active_build_id"] is not None:
                self._state["active_build_id"] = patch["active_build_id"]

            if "current_level" in patch and patch["current_level"] is not None:
                self._state["current_level"] = int(patch["current_level"])

            if "checked_milestones" in patch and isinstance(patch["checked_milestones"], dict):
                for bid, keys in patch["checked_milestones"].items():
                    self._state["checked_milestones"][bid] = list(keys)

            if "build_id" in patch and "checked_keys" in patch:
                self._state["checked_milestones"][patch["build_id"]] = list(patch["checked_keys"])

            if "toggle_build_id" in patch and "toggle_key" in patch:
                bid = patch["toggle_build_id"]
                mkey = patch["toggle_key"]
                is_checked = bool(patch["toggle_checked"])
                current = list(self._state["checked_milestones"].get(bid, []))
                if is_checked and mkey not in current:
                    current.append(mkey)
                elif not is_checked and mkey in current:
                    current = [k for k in current if k != mkey]
                self._state["checked_milestones"][bid] = current

            prof = patch.get("profile")
            if isinstance(prof, str) and prof.strip():
                pkey = prof.strip()
                pstates = self._state.setdefault("profile_states", {})
                pentry = pstates.setdefault(
                    pkey,
                    {
                        "build_id": "",
                        "current_level": 100,
                        "active_tab": "tree",
                        "selected_class": "",
                        "selected_asc": "",
                    },
                )
                if "profile_build_id" in patch:
                    pentry["build_id"] = str(patch["profile_build_id"] or "").strip()
                elif "active_build_id" in patch and patch["active_build_id"] is not None:
                    pentry["build_id"] = str(patch["active_build_id"]).strip()
                if "current_level" in patch and patch["current_level"] is not None:
                    pentry["current_level"] = int(patch["current_level"])
                if "active_tab" in patch and patch["active_tab"] in VALID_DETAIL_TABS:
                    pentry["active_tab"] = patch["active_tab"]
                if "selected_class" in patch and patch["selected_class"] is not None:
                    pentry["selected_class"] = str(patch["selected_class"]).strip()
                if "selected_asc" in patch and patch["selected_asc"] is not None:
                    pentry["selected_asc"] = str(patch["selected_asc"]).strip()

            self._state["updated_at"] = _utc_now_iso()
            snapshot = {
                "active_build_id": self._state["active_build_id"],
                "current_level": self._state["current_level"],
                "checked_milestones": {
                    k: list(v) for k, v in self._state["checked_milestones"].items()
                },
                "custom_builds": [dict(r) for r in self._state["custom_builds"]],
                "profile_states": {
                    k: dict(v) for k, v in self._state.get("profile_states", {}).items()
                },
                "updated_at": self._state["updated_at"],
            }
            self.state_persister.save(snapshot)
            return snapshot

    def register_custom_build_record(self, build_id: str, xml_path: str, title: str) -> Dict[str, Any]:
        with self._state_lock:
            existing = [
                r for r in self._state["custom_builds"] if r.get("id") != build_id
            ]
            existing.append(
                {
                    "id": build_id,
                    "xml_path": xml_path,
                    "title": title,
                }
            )
            self._state["custom_builds"] = existing
            self._state["updated_at"] = _utc_now_iso()
            snapshot = {
                "active_build_id": self._state["active_build_id"],
                "current_level": self._state["current_level"],
                "checked_milestones": {
                    k: list(v) for k, v in self._state["checked_milestones"].items()
                },
                "custom_builds": [dict(r) for r in self._state["custom_builds"]],
                "profile_states": {
                    k: dict(v) for k, v in self._state.get("profile_states", {}).items()
                },
                "updated_at": self._state["updated_at"],
            }
            self.state_persister.save(snapshot)
            return snapshot

    def get_serialized_tree_graph(self, class_name: Optional[str] = None) -> Tuple[bytes, bytes]:
        """Return cached `(raw_json_bytes, gzipped_json_bytes)` for `/api/tree/graph`."""
        clean_cls = class_name.strip() if isinstance(class_name, str) and class_name.strip() else ""
        cache_key = clean_cls.lower()

        with self._graph_cache_lock:
            cached = self._graph_cache.get(cache_key)
            if cached is not None:
                return cached

        payload = _call_compact_graph_payload(self.tree_loader, clean_cls or None)
        envelope = {"ok": True}
        if isinstance(payload, dict):
            envelope.update(payload)
        raw_bytes = json.dumps(envelope, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        gz_bytes = gzip.compress(raw_bytes, compresslevel=6)

        with self._graph_cache_lock:
            if len(self._graph_cache) >= MAX_GRAPH_CACHE_ENTRIES and cache_key not in self._graph_cache:
                # Preserve default empty-class entry while evicting oldest optional class entry
                for k in list(self._graph_cache.keys()):
                    if k != "":
                        self._graph_cache.pop(k, None)
                        break
            self._graph_cache[cache_key] = (raw_bytes, gz_bytes)
        return raw_bytes, gz_bytes


class BuildArchitectRequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: BuildArchitectHTTPServer  # type: ignore[assignment]

    def setup(self) -> None:
        super().setup()
        try:
            self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass

    def log_message(self, format: str, *args: Any) -> None:
        if getattr(self.server, "verbose", False):
            super().log_message(format, *args)

    def _send_json(
        self,
        status: int,
        payload: dict,
        cache_control: str = "no-cache, no-store",
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self._send_bytes(
            status=status,
            content_type="application/json; charset=utf-8",
            data=body,
            cache_control=cache_control,
        )

    def _send_bytes(
        self,
        status: int,
        content_type: str,
        data: bytes,
        cache_control: str = "no-cache, no-store",
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> None:
        try:
            self.send_response(int(status))
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", cache_control)
            if extra_headers:
                for key, val in extra_headers.items():
                    self.send_header(key, val)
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
            if "/../" in candidate or candidate.endswith("/..") or candidate.startswith("../") or candidate == "..":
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

        self._send_bytes(HTTPStatus.OK, ctype, data, cache_control="no-cache")

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query, keep_blank_values=False)

        if path == "/api/health":
            self._handle_health()
            return

        if path == "/api/classes":
            self._handle_classes()
            return

        if path == "/api/builds":
            self._handle_builds(qs)
            return

        if path == "/api/twink-sets":
            self._handle_twink_sets()
            return

        if path == "/api/tree/graph":
            self._handle_tree_graph(qs)
            return

        if path == "/api/pob/local-builds":
            self._handle_pob_local_builds()
            return

        if path == "/api/progress":
            self._handle_get_progress()
            return

        if path.startswith("/api/build/"):
            rest = path[len("/api/build/"):]
            if rest.endswith("/export-xml"):
                raw_id = rest[:-len("/export-xml")].strip("/")
                build_id = urllib.parse.unquote(raw_id)
                self._handle_export_xml(build_id, qs)
                return
            if "/" not in rest.strip("/") and rest.strip("/"):
                build_id = urllib.parse.unquote(rest.strip("/"))
                self._handle_build_detail(build_id)
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "endpoint_not_found"})
            return

        if path.startswith("/api/"):
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "endpoint_not_found"})
            return

        self._serve_static(path)

    def do_POST(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path

        if not path.startswith("/api/"):
            self._send_json(HTTPStatus.METHOD_NOT_ALLOWED, {"ok": False, "error": "method_not_allowed"})
            return

        body, err = self._read_json_body()
        if err is not None or body is None:
            status = (
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE
                if err == "payload_too_large"
                else HTTPStatus.BAD_REQUEST
            )
            self._send_json(status, {"ok": False, "error": err or "invalid_json"})
            return

        if path == "/api/pob/compare":
            self._handle_pob_compare(body)
            return

        if path == "/api/pob/import":
            self._handle_pob_import(body)
            return

        if path == "/api/progress":
            self._handle_post_progress(body)
            return

        if path == "/api/open-external":
            self._handle_open_external(body)
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "endpoint_not_found"})

    # ------------------------------------------------------------------
    # REST API Endpoint Handlers
    # ------------------------------------------------------------------

    def _handle_health(self) -> None:
        loader = self.server.tree_loader
        catalog = self.server.catalog

        tree_version = str(getattr(loader, "tree_version", "unknown"))
        tree_source = str(getattr(loader, "source", "unknown"))
        nodes_obj = getattr(loader, "nodes", None)
        node_count = len(nodes_obj) if isinstance(nodes_obj, (dict, list)) else 0

        try:
            build_count = len(catalog.list_builds() or [])
        except Exception:
            build_count = 0

        eco = _get_economy_snapshot()
        eco_status = str(eco.get("economy_status") or "baseline")

        meta_status = "baseline"
        try:
            get_meta_fn = getattr(catalog, "get_meta_status", None)
            if callable(get_meta_fn):
                meta_info = get_meta_fn()
                if isinstance(meta_info, dict):
                    meta_status = str(
                        meta_info.get("meta_snapshot_status")
                        or meta_info.get("meta_status")
                        or meta_info.get("status")
                        or "baseline"
                    )
        except Exception:
            pass

        self._send_json(
            HTTPStatus.OK,
            {
                "ok": True,
                "service": SERVICE_NAME,
                "version": SERVICE_VERSION,
                "port": int(self.server.server_port),
                "tree_version": tree_version,
                "tree_source": tree_source,
                "node_count": int(node_count),
                "build_count": int(build_count),
                "builds_count": int(build_count),
                "economy_status": eco_status,
                "meta_status": meta_status,
            },
        )

    def _handle_classes(self) -> None:
        try:
            raw = self.server.catalog.list_classes()
        except Exception as exc:
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"ok": False, "error": f"classes_error: {exc}"},
            )
            return

        progress = self.server.get_state_snapshot()
        eco = _get_economy_snapshot()

        if isinstance(raw, dict):
            payload = dict(raw)
            payload["ok"] = True
            payload.setdefault("classes", [])
            payload.setdefault("economy", eco)
            payload["progress"] = progress
        else:
            payload = {
                "ok": True,
                "classes": list(raw or []),
                "economy": eco,
                "progress": progress,
            }

        self._send_json(HTTPStatus.OK, payload)

    def _handle_builds(self, qs: Dict[str, List[str]]) -> None:
        class_q = (qs.get("class") or qs.get("class_name") or [""])[0].strip()
        asc_q = (qs.get("ascendancy") or qs.get("asc") or [""])[0].strip()
        tier_q = (qs.get("tier") or [""])[0].strip()
        meta_raw = (qs.get("meta") or ["all"])[0].strip().lower()

        meta_only: Optional[bool]
        if meta_raw in ("", "all"):
            meta_only = None
        elif meta_raw in ("meta", "true", "1", "yes"):
            meta_only = True
        elif meta_raw in ("offmeta", "off-meta", "off_meta", "false", "0", "no"):
            meta_only = False
        else:
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"ok": False, "error": "meta must be one of: all, meta, offmeta"},
            )
            return

        try:
            builds = _call_list_builds(
                self.server.catalog,
                class_name=class_q,
                ascendancy=asc_q,
                meta_only=meta_only,
                tier=tier_q,
            )
        except Exception as exc:
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"ok": False, "error": f"builds_error: {exc}"},
            )
            return

        self._send_json(
            HTTPStatus.OK,
            {
                "ok": True,
                "total": len(builds),
                "builds": builds,
                "economy": _get_economy_snapshot(),
            },
        )

    def _handle_twink_sets(self) -> None:
        try:
            sets = self.server.catalog.get_twink_sets()
        except Exception as exc:
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"ok": False, "error": f"twink_sets_error: {exc}"},
            )
            return
        self._send_json(
            HTTPStatus.OK,
            {
                "ok": True,
                "twink_sets": sets,
                "economy": _get_economy_snapshot(),
            },
        )

    def _handle_build_detail(self, build_id: str) -> None:
        if not build_id:
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "build_not_found"})
            return

        try:
            detail = self.server.catalog.get_build_detail(build_id)
        except Exception as exc:
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"ok": False, "error": f"build_detail_error: {exc}"},
            )
            return

        if not detail:
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "build_not_found"})
            return

        state = self.server.get_state_snapshot()
        checked = list(state.get("checked_milestones", {}).get(build_id, []))
        self._send_json(
            HTTPStatus.OK,
            {
                "ok": True,
                "build": detail,
                "progress": {
                    "checked": checked,
                    "current_level": state.get("current_level", DEFAULT_LEVEL),
                    "active_build_id": state.get("active_build_id", DEFAULT_ACTIVE_BUILD_ID),
                },
            },
        )

    def _handle_export_xml(self, build_id: str, qs: Dict[str, List[str]]) -> None:
        if not build_id:
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "build_not_found"})
            return

        level_raw = (qs.get("level") or ["100"])[0].strip()
        try:
            level = int(level_raw)
        except ValueError:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "level must be an integer (1-100)"})
            return

        if level < 1 or level > 100:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "level must be between 1 and 100"})
            return

        try:
            detail = self.server.catalog.get_build_detail(build_id)
        except Exception as exc:
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"ok": False, "error": f"build_detail_error: {exc}"},
            )
            return

        if not detail:
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "build_not_found"})
            return

        try:
            xml_text = self.server.tree_loader.export_build_to_pob2_xml(detail, level=level)
        except (ValueError, TypeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return
        except Exception as exc:
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"ok": False, "error": f"export_xml_error: {exc}"},
            )
            return

        safe_id = _sanitize_filename_token(build_id)
        filename = f"{safe_id}_lvl{level}.xml"
        data = str(xml_text).encode("utf-8")
        self._send_bytes(
            status=HTTPStatus.OK,
            content_type="application/xml; charset=utf-8",
            data=data,
            cache_control="no-cache, no-store",
            extra_headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
            },
        )

    def _handle_tree_graph(self, qs: Dict[str, List[str]]) -> None:
        class_q = (qs.get("class") or qs.get("class_name") or [""])[0].strip() or None
        try:
            raw_bytes, gz_bytes = self.server.get_serialized_tree_graph(class_name=class_q)
        except Exception as exc:
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"ok": False, "error": f"tree_graph_error: {exc}"},
            )
            return

        accept_enc = self.headers.get("Accept-Encoding", "")
        if _client_accepts_gzip(accept_enc):
            self._send_bytes(
                status=HTTPStatus.OK,
                content_type="application/json; charset=utf-8",
                data=gz_bytes,
                cache_control="private, max-age=60",
                extra_headers={
                    "Content-Encoding": "gzip",
                    "Vary": "Accept-Encoding",
                },
            )
        else:
            self._send_bytes(
                status=HTTPStatus.OK,
                content_type="application/json; charset=utf-8",
                data=raw_bytes,
                cache_control="private, max-age=60",
                extra_headers={
                    "Vary": "Accept-Encoding",
                },
            )

    def _handle_pob_local_builds(self) -> None:
        builds_dir = ""
        builds: List[Dict[str, Any]] = []
        pob = _get_pob_engine()
        if pob is not None:
            try:
                find_dir = getattr(pob, "find_pob2_builds_dir", None)
                list_fn = getattr(pob, "list_pob2_builds", None)
                if callable(find_dir):
                    builds_dir = str(find_dir() or "")
                if callable(list_fn):
                    raw_builds = list_fn(builds_dir or None)
                    if isinstance(raw_builds, list):
                        builds = raw_builds
            except Exception:
                pass

        self._send_json(
            HTTPStatus.OK,
            {
                "ok": True,
                "builds_dir": builds_dir,
                "builds": builds,
            },
        )

    def _handle_pob_compare(self, body: dict) -> None:
        build_id = body.get("build_id")
        if not isinstance(build_id, str) or not build_id.strip():
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"ok": False, "error": "build_id must be a non-empty string"},
            )
            return
        build_id = build_id.strip()

        xml_path = body.get("xml_path")
        xml_text = body.get("xml_text")
        xml_input: Optional[str] = None
        if isinstance(xml_text, str) and xml_text.strip():
            xml_input = xml_text
        elif isinstance(xml_path, str) and xml_path.strip():
            xml_input = xml_path.strip()
        else:
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"ok": False, "error": "xml_path or xml_text must be a non-empty string"},
            )
            return

        raw_level = body.get("target_level")
        if raw_level is None:
            raw_level = body.get("level")
        target_level: Optional[int] = None
        if raw_level is not None:
            if not _is_int_strict(raw_level) or raw_level < 1 or raw_level > 100:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"ok": False, "error": "level/target_level must be an integer between 1 and 100"},
                )
                return
            target_level = int(raw_level)

        detail = self.server.catalog.get_build_detail(build_id)
        if not detail:
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "build_not_found"})
            return

        milestones_obj = detail.get("milestones", {})
        try:
            diff_result = self.server.tree_loader.diff_character_vs_guide(
                xml_input,
                milestones_obj,
                target_level=target_level,
            )
        except KeyError:
            # Compatibility fallback if diff_character_vs_guide expects the full build/milestones envelope
            try:
                diff_result = self.server.tree_loader.diff_character_vs_guide(
                    xml_input,
                    detail,
                    target_level=target_level,
                )
            except FileNotFoundError as exc:
                self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": str(exc)})
                return
            except (ValueError, TypeError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
                return
            except Exception as exc:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"ok": False, "error": f"pob_compare_error: {exc}"},
                )
                return
        except FileNotFoundError as exc:
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": str(exc)})
            return
        except (ValueError, TypeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return
        except Exception as exc:
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"ok": False, "error": f"pob_compare_error: {exc}"},
            )
            return

        self._send_json(
            HTTPStatus.OK,
            {
                "ok": True,
                "build_id": build_id,
                "diff": diff_result,
            },
        )

    def _handle_pob_import(self, body: dict) -> None:
        xml_path = body.get("xml_path")
        xml_text = body.get("xml_text")
        custom_title = body.get("title")
        if custom_title is not None:
            if not isinstance(custom_title, str):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "title must be a string"})
                return
            custom_title = custom_title.strip() or None

        persisted_xml_path: Optional[str] = None
        if isinstance(xml_path, str) and xml_path.strip():
            persisted_xml_path = xml_path.strip()
        elif isinstance(xml_text, str) and xml_text.strip():
            # Validate XML parseability first via tree_loader before writing to disk
            try:
                self.server.tree_loader.parse_pob2_xml(xml_text)
            except (ValueError, TypeError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
                return
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": f"invalid_xml: {exc}"})
                return
            try:
                saved_path = self.server.state_persister.save_imported_xml_text(xml_text)
                persisted_xml_path = str(saved_path)
            except Exception as exc:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"ok": False, "error": f"xml_persist_error: {exc}"},
                )
                return
        else:
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"ok": False, "error": "xml_path or xml_text must be a non-empty string"},
            )
            return

        try:
            imported_build = self.server.catalog.import_pob_xml_as_build(
                persisted_xml_path,
                custom_title=custom_title,
            )
        except FileNotFoundError as exc:
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": str(exc)})
            return
        except (ValueError, TypeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return
        except Exception as exc:
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"ok": False, "error": f"pob_import_error: {exc}"},
            )
            return

        if isinstance(imported_build, dict):
            bid = str(imported_build.get("id") or "").strip()
            btitle = str(imported_build.get("title") or bid)
            if bid:
                self.server.register_custom_build_record(
                    build_id=bid,
                    xml_path=persisted_xml_path,
                    title=btitle,
                )

        self._send_json(
            HTTPStatus.OK,
            {
                "ok": True,
                "build": imported_build,
            },
        )

    def _handle_get_progress(self) -> None:
        self._send_json(
            HTTPStatus.OK,
            {
                "ok": True,
                "state": self.server.get_state_snapshot(),
            },
        )

    def _handle_post_progress(self, body: dict) -> None:
        patch: Dict[str, Any] = {}

        if "active_build_id" in body and body["active_build_id"] is not None:
            active_id = body["active_build_id"]
            if not isinstance(active_id, str) or not active_id.strip():
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"ok": False, "error": "active_build_id must be a non-empty string"},
                )
                return
            patch["active_build_id"] = active_id.strip()

        if "current_level" in body and body["current_level"] is not None:
            lvl = body["current_level"]
            if not _is_int_strict(lvl) or lvl < 1 or lvl > 100:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"ok": False, "error": "current_level must be an integer between 1 and 100"},
                )
                return
            patch["current_level"] = int(lvl)

        if "checked_milestones" in body and body["checked_milestones"] is not None:
            raw_map = body["checked_milestones"]
            if not isinstance(raw_map, dict):
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"ok": False, "error": "checked_milestones must be an object mapping build_id -> list[str]"},
                )
                return
            clean_map: Dict[str, List[str]] = {}
            for bid, keys in raw_map.items():
                if not isinstance(bid, str) or not bid.strip() or not isinstance(keys, list):
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"ok": False, "error": "checked_milestones entries must map build_id to list[str]"},
                    )
                    return
                deduped: List[str] = []
                seen = set()
                for item in keys:
                    if not isinstance(item, str):
                        self._send_json(
                            HTTPStatus.BAD_REQUEST,
                            {"ok": False, "error": "checked_milestones keys must be strings"},
                        )
                        return
                    s = item.strip()
                    if s and s not in seen:
                        seen.add(s)
                        deduped.append(s)
                clean_map[bid.strip()] = deduped
            patch["checked_milestones"] = clean_map

        if "checked_keys" in body and body["checked_keys"] is not None:
            bid = body.get("build_id") or patch.get("active_build_id") or self.server.get_state_snapshot().get("active_build_id")
            if not isinstance(bid, str) or not bid.strip():
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"ok": False, "error": "build_id must be provided with checked_keys"},
                )
                return
            keys = body["checked_keys"]
            if not isinstance(keys, list) or any(not isinstance(k, str) for k in keys):
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"ok": False, "error": "checked_keys must be a list of strings"},
                )
                return
            deduped = []
            seen = set()
            for item in keys:
                s = item.strip()
                if s and s not in seen:
                    seen.add(s)
                    deduped.append(s)
            patch["build_id"] = bid.strip()
            patch["checked_keys"] = deduped

        if "milestone_key" in body and body["milestone_key"] is not None:
            bid = body.get("build_id") or patch.get("active_build_id") or self.server.get_state_snapshot().get("active_build_id")
            mkey = body["milestone_key"]
            checked_flag = body.get("checked", True)
            if not isinstance(bid, str) or not bid.strip():
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"ok": False, "error": "build_id must be provided with milestone_key"},
                )
                return
            if not isinstance(mkey, str) or not mkey.strip():
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"ok": False, "error": "milestone_key must be a non-empty string"},
                )
                return
            if not isinstance(checked_flag, bool):
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"ok": False, "error": "checked must be a boolean"},
                )
                return
            patch["toggle_build_id"] = bid.strip()
            patch["toggle_key"] = mkey.strip()
            patch["toggle_checked"] = checked_flag

        if "profile" in body and body["profile"] is not None:
            prof = body["profile"]
            if not isinstance(prof, str) or not prof.strip():
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"ok": False, "error": "profile must be a non-empty string"},
                )
                return
            patch["profile"] = prof.strip()

        if "profile_build_id" in body and body["profile_build_id"] is not None:
            pbid = body["profile_build_id"]
            if not isinstance(pbid, str):
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"ok": False, "error": "profile_build_id must be a string"},
                )
                return
            patch["profile_build_id"] = pbid.strip()

        if "active_tab" in body and body["active_tab"] is not None:
            atab = body["active_tab"]
            if not isinstance(atab, str) or atab not in VALID_DETAIL_TABS:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"ok": False, "error": "invalid active_tab"},
                )
                return
            patch["active_tab"] = atab

        if "selected_class" in body and body["selected_class"] is not None:
            if not isinstance(body["selected_class"], str):
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"ok": False, "error": "selected_class must be a string"},
                )
                return
            patch["selected_class"] = body["selected_class"].strip()

        if "selected_asc" in body and body["selected_asc"] is not None:
            if not isinstance(body["selected_asc"], str):
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"ok": False, "error": "selected_asc must be a string"},
                )
                return
            patch["selected_asc"] = body["selected_asc"].strip()

        updated_state = self.server.update_progress(patch)
        self._send_json(
            HTTPStatus.OK,
            {
                "ok": True,
                "state": updated_state,
            },
        )

    def _handle_open_external(self, body: dict) -> None:
        raw_url = body.get("url")
        if not isinstance(raw_url, str) or not raw_url.strip():
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "url must be a non-empty string"})
            return
        url = raw_url.strip()
        parsed = urllib.parse.urlsplit(url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme != "https" or host not in ALLOWED_EXTERNAL_HOSTS:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "url_not_allowed"})
            return

        # If a structured Trade2 query is supplied, resolve a live-registered search ID first
        trade_query = body.get("trade_query")
        league = body.get("league")
        if isinstance(trade_query, dict) and isinstance(trade_query.get("query"), dict) and "pathofexile.com" in host:
            url = self.server.resolve_live_trade2_url(
                league=str(league or "Conquerors of Wraeclast"),
                trade_query=trade_query,
                fallback_url=url,
            )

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


def create_server(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    state_path: Optional[Union[Path, str]] = None,
    web_dir: Optional[Union[Path, str]] = None,
    auto_refresh: bool = True,
    verbose: bool = False,
) -> BuildArchitectHTTPServer:
    """
    Create and bind the PoE 2 Build Architect `ThreadingHTTPServer` without
    blocking on external network calls.

    Supports `port=0` for ephemeral QA test ports (`server.server_port`),
    isolated `state_path` overrides, and custom `web_dir`.
    """
    if auto_refresh:
        _start_economy_refresh_async()

    tree_mod = _import_sibling("tree_loader")
    catalog_mod = _import_sibling("builds_catalog")

    tree_loader = tree_mod.get_tree_loader()
    catalog = catalog_mod.get_catalog()

    resolved_state_path = Path(state_path) if state_path is not None else get_default_state_path()
    persister = ArchitectStatePersister(resolved_state_path)
    initial_state = persister.load()

    # Restore previously imported custom PoB2 builds from architect_state.json
    custom_records = initial_state.get("custom_builds") or []
    if custom_records:
        restore_fn = getattr(catalog, "restore_custom_builds", None)
        if callable(restore_fn):
            try:
                restore_fn(custom_records)
            except Exception:
                pass

    resolved_web_dir = Path(web_dir) if web_dir is not None else get_web_dir()
    srv = BuildArchitectHTTPServer(
        (host, int(port)),
        tree_loader=tree_loader,
        catalog=catalog,
        state_persister=persister,
        initial_state=initial_state,
        web_dir=resolved_web_dir,
        verbose=verbose,
    )

    # Pre-warm default serialized + gzipped `/api/tree/graph` bytes so first request is < 10ms
    try:
        srv.get_serialized_tree_graph(class_name=None)
    except Exception:
        pass

    return srv


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="PoE 2 Build Architect Local REST Server")
    parser.add_argument("--host", default=DEFAULT_HOST, help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="Bind port (default: 8790, 0 = ephemeral)")
    parser.add_argument("--state-path", default=None, help="Optional override path for architect_state.json")
    parser.add_argument("--web-dir", default=None, help="Optional override path for web static assets")
    parser.add_argument("--no-bg-refresh", action="store_true", help="Disable background economy/meta refresh on startup")
    parser.add_argument("--verbose", action="store_true", help="Enable HTTP access logs")
    args = parser.parse_args(argv)

    srv = create_server(
        host=args.host,
        port=args.port,
        state_path=args.state_path,
        web_dir=args.web_dir,
        auto_refresh=not args.no_bg_refresh,
        verbose=args.verbose,
    )
    actual_port = srv.server_port
    print(f"PoE 2 Build Architect listening on http://{args.host}:{actual_port}", flush=True)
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
