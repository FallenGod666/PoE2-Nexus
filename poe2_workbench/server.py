"""
PoE2 Nexus Character Workbench — Ultra-Lightweight Stdlib HTTP & REST Server.

Bound strictly to `127.0.0.1:8795` (isolated from Farm Hub 8765, Nexus Lab 8780,
and Build Architect 8790). Zero external dependencies, zero CDN, path-traversal safe.
"""

from __future__ import annotations

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
from typing import Any, Dict, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if not getattr(sys, "frozen", False):
    _r = str(REPO_ROOT)
    if _r not in sys.path:
        sys.path.insert(0, _r)

from poe2_workbench import engine_manager, icon_resolver, upgrade_bridge
from poe2_workbench.workbench_engine import WorkbenchEngine

try:
    from poe2_build_architect.tree_loader import PassiveTreeLoader
except Exception:
    PassiveTreeLoader = None  # type: ignore

SERVICE_NAME = "poe2-nexus-workbench"
SERVICE_VERSION = "1.0.0"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8795
DEFAULT_LEAGUE = "Conquerors of Wraeclast"

def get_web_dir() -> Path:
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass) / "poe2_workbench" / "web"
    return Path(__file__).resolve().parent / "web"


WEB_DIR = get_web_dir()

_SLOT_TRADE2_CATEGORY = {
    "Weapon 1": "weapon",
    "Weapon 2": "weapon",
    "Weapon 1 Swap": "weapon",
    "Weapon 2 Swap": "weapon",
    "Helmet": "armour.helmet",
    "Body Armour": "armour.chest",
    "Gloves": "armour.gloves",
    "Boots": "armour.boots",
    "Amulet": "accessory.amulet",
    "Ring 1": "accessory.ring",
    "Ring 2": "accessory.ring",
    "Belt": "accessory.belt",
}


def _resolve_trade2_slot_url(slot: str, league: str = DEFAULT_LEAGUE) -> str:
    """Resolve a live Trade2 search URL for the given slot via official Trade2 API."""
    cat = _SLOT_TRADE2_CATEGORY.get(slot, "jewel" if "jewel" in slot.lower() else "")
    query: Dict[str, Any] = {
        "status": {"option": "online"},
        "stats": [{"type": "and", "filters": []}],
    }
    if cat:
        query["filters"] = {"type_filters": {"filters": {"category": {"option": cat}}}}
    payload = {"query": query, "sort": {"price": "asc"}}
    lq = urllib.parse.quote(league or DEFAULT_LEAGUE, safe="")
    fallback = f"https://www.pathofexile.com/trade2/search/poe2/{lq}?q={urllib.parse.quote(json.dumps(payload, separators=(',', ':')))}"
    req = urllib.request.Request(
        f"https://www.pathofexile.com/api/trade2/search/poe2/{lq}",
        data=json.dumps(payload, separators=(",", ":")).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "PoE2-Nexus-Workbench/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=4.0) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        qid = str(data.get("id") or "").strip()
        if qid:
            return f"https://www.pathofexile.com/trade2/search/poe2/{lq}/{qid}"
    except Exception:
        pass
    return fallback


class WorkbenchHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        server_address: Tuple[str, int],
        engine: Optional[WorkbenchEngine] = None,
        web_dir: Optional[Path] = None,
        verbose: bool = False,
    ) -> None:
        self.engine = engine or WorkbenchEngine()
        self.web_dir = (web_dir or WEB_DIR).resolve()
        self.verbose = verbose
        self._tree_lock = threading.Lock()
        self._tree_bytes: Optional[bytes] = None
        self._open_url_lock = threading.Lock()
        self._open_url_recent: Dict[str, float] = {}
        self._open_url_inflight: set[str] = set()
        super().__init__(server_address, WorkbenchRequestHandler)

    def acquire_open_slot(self, dedupe_key: str, cooldown_sec: float = 3.0) -> bool:
        """Prevent duplicate browser tab launches from rapid/double clicks."""
        now = time.monotonic()
        with self._open_url_lock:
            if dedupe_key in self._open_url_inflight:
                return False
            last_ts = self._open_url_recent.get(dedupe_key, 0.0)
            if (now - last_ts) < cooldown_sec:
                return False
            self._open_url_inflight.add(dedupe_key)
            return True

    def release_open_slot(self, dedupe_key: str, opened: bool = True) -> None:
        now = time.monotonic()
        with self._open_url_lock:
            self._open_url_inflight.discard(dedupe_key)
            if opened:
                self._open_url_recent[dedupe_key] = now
                if len(self._open_url_recent) > 128:
                    cutoff = now - 30.0
                    self._open_url_recent = {k: v for k, v in self._open_url_recent.items() if v >= cutoff}

    def get_tree_graph_bytes(self) -> bytes:
        with self._tree_lock:
            if self._tree_bytes is not None:
                return self._tree_bytes
            if PassiveTreeLoader is None:
                self._tree_bytes = json.dumps({"ok": False, "error": "PassiveTreeLoader indisponível"}).encode("utf-8")
                return self._tree_bytes
            eng_dir, _ = engine_manager.resolve_engine_dir()
            loader = PassiveTreeLoader(pob_dir=eng_dir or None)
            self._tree_bytes = loader.get_compact_graph_json_bytes()
            return self._tree_bytes

    def resolve_active_xml_for_upgrades(self) -> str:
        """Return active XML path (writing a temp snapshot if user made unsaved edits)."""
        cur_path = self.engine.loaded_path
        if not cur_path:
            return ""
        if self.engine.is_dirty:
            xml_text = self.engine.export_xml_text()
            if xml_text:
                tmp_file = Path(tempfile.gettempdir()) / "poe2_nexus_workbench_live_upg.xml"
                tmp_file.write_text(xml_text, encoding="utf-8")
                return str(tmp_file)
        return cur_path

    def shutdown(self) -> None:
        try:
            self.engine.close()
        except Exception:
            pass
        super().shutdown()


class WorkbenchRequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: WorkbenchHTTPServer  # type: ignore[assignment]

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
        if length > 4 * 1024 * 1024:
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

        if path == "/api/health":
            st = engine_manager.get_engine_status()
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "service": SERVICE_NAME,
                "version": SERVICE_VERSION,
                "port": int(self.server.server_port),
                "engine_ready": st["ready"],
            })
            return

        if path == "/api/engine/status":
            self._send_json(HTTPStatus.OK, {"ok": True, **engine_manager.get_engine_status()})
            return

        if path == "/api/builds":
            builds = engine_manager.list_local_builds()
            self._send_json(HTTPStatus.OK, {"ok": True, "builds": builds})
            return

        if path == "/api/skills/catalog":
            res = self.server.engine.list_gem_catalog()
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            return

        if path == "/api/snapshot":
            res = self.server.engine.get_snapshot()
            self._send_json(HTTPStatus.OK, res)
            return

        if path == "/api/icon":
            qs = urllib.parse.parse_qs(parsed.query)
            kind = (qs.get("kind") or ["item"])[0]
            name = (qs.get("name") or [""])[0]
            base = (qs.get("base") or [""])[0]
            rarity = (qs.get("rarity") or [""])[0]
            slot = (qs.get("slot") or [""])[0]
            color = (qs.get("color") or [""])[0]
            data, ctype = icon_resolver.get_icon_bytes(
                kind=kind, name=name, base=base, rarity=rarity, slot=slot, color=color
            )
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

        if path == "/api/tree/graph":
            data = self.server.get_tree_graph_bytes()
            try:
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "public, max-age=3600")
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(data)
            except OSError:
                pass
            return

        if path.startswith("/api/tree/assets/"):
            fname = path[len("/api/tree/assets/"):].strip("/")
            try:
                from poe2_build_architect import tree_assets as ta
                eng_dir, _ = engine_manager.resolve_engine_dir()
                data, ctype = ta.get_tree_asset_file(fname, pob_dir=str(eng_dir or "") or None)
            except Exception:
                data, ctype = None, "application/octet-stream"
            if data is None:
                self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "tree_asset_not_found"})
                return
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

        if path == "/api/upgrades/meta":
            qs = urllib.parse.parse_qs(parsed.query)
            league = (qs.get("league") or [DEFAULT_LEAGUE])[0].strip() or DEFAULT_LEAGUE
            bpath = self.server.resolve_active_xml_for_upgrades()
            snap = self.server.engine.get_snapshot() if bpath else None
            meta = upgrade_bridge.get_upgrades_meta(
                build_path=bpath,
                snapshot=snap if isinstance(snap, dict) and snap.get("ok") else None,
                league=league,
            )
            self._send_json(HTTPStatus.OK, meta)
            return

        if path == "/api/upgrades/job":
            qs = urllib.parse.parse_qs(parsed.query)
            job_id = (qs.get("id") or [""])[0].strip()
            if not job_id:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "id required"})
                return
            st = upgrade_bridge.get_upgrade_job(job_id)
            if not st:
                self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "job_not_found"})
                return
            self._send_json(HTTPStatus.OK, {"ok": True, **st})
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

        if path == "/api/engine/install":
            st = engine_manager.start_silent_engine_install()
            self._send_json(HTTPStatus.OK, {"ok": True, **st})
            return

        if path == "/api/builds/load":
            bpath = str(body.get("path") or "").strip()
            if not bpath:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "path is required"})
                return
            try:
                res = self.server.engine.load_build_file(bpath)
                if res.get("ok"):
                    threading.Thread(
                        target=icon_resolver.prefetch_snapshot_icons,
                        args=(res,),
                        daemon=True,
                    ).start()
            except Exception as exc:
                res = {"ok": False, "error": str(exc)}
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            return

        if path == "/api/builds/import":
            code = str(body.get("code") or "").strip()
            name = str(body.get("name") or "Imported_Build").strip()
            try:
                xml_text = engine_manager.decode_pob_code_or_url(code)
                saved = engine_manager.save_imported_build_xml(name, xml_text)
                res = self.server.engine.load_build_file(str(saved))
                res["saved_path"] = str(saved)
                if res.get("ok"):
                    threading.Thread(
                        target=icon_resolver.prefetch_snapshot_icons,
                        args=(res,),
                        daemon=True,
                    ).start()
            except Exception as exc:
                res = {"ok": False, "error": str(exc)}
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            return

        if path == "/api/builds/save":
            res = self.server.engine.save_current_build()
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            return

        if path == "/api/character/level":
            lvl = body.get("level")
            if lvl is None:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "level required"})
                return
            res = self.server.engine.set_character_level(int(lvl))
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            return

        if path == "/api/tree/toggle":
            nid = body.get("node_id")
            if nid is None:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "node_id required"})
                return
            res = self.server.engine.toggle_passive_node(int(nid))
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            return

        if path == "/api/tree/node-power":
            max_n = int(body.get("max_nodes") or 55)
            res = self.server.engine.compute_node_power(max_nodes=max_n)
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            return

        if path == "/api/upgrades/search":
            bpath = str(body.get("build_path") or "").strip() or self.server.resolve_active_xml_for_upgrades()
            if not bpath:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Carregue uma build primeiro."})
                return
            snap = self.server.engine.get_snapshot()
            params = dict(body)
            params["build_path"] = bpath
            try:
                job_id = upgrade_bridge.start_upgrade_search_job(
                    params,
                    snapshot=snap if isinstance(snap, dict) and snap.get("ok") else None,
                )
                self._send_json(HTTPStatus.OK, {"ok": True, "job_id": job_id})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/upgrades/open-item":
            league = str(body.get("league") or DEFAULT_LEAGUE).strip() or DEFAULT_LEAGUE
            item_obj = body.get("item") if isinstance(body.get("item"), dict) else {}
            fallback_url = str(body.get("fallback_url") or body.get("trade_url") or "").strip()
            dry_run = bool(body.get("dry_run", False))
            dedupe_key = f"upg-item:{item_obj.get('listing_id') or item_obj.get('direct_trade_url') or fallback_url}"

            if not self.server.acquire_open_slot(dedupe_key, cooldown_sec=3.0):
                self._send_json(HTTPStatus.OK, {"ok": True, "opened": False, "deduped": True})
                return

            try:
                final_url = str(item_obj.get("direct_trade_url") or "").strip()
                if not final_url:
                    final_url = upgrade_bridge.resolve_direct_item_url(league, item_obj, fallback_url=fallback_url)
                if not final_url:
                    final_url = fallback_url or _resolve_trade2_slot_url(str(item_obj.get("slot_label") or "Ring 1"), league=league)
                if not dry_run:
                    try:
                        if hasattr(os, "startfile"):
                            os.startfile(final_url)  # type: ignore[attr-defined]
                        else:
                            webbrowser.open(final_url, new=2)
                    except Exception:
                        webbrowser.open(final_url, new=2)
                self.server.release_open_slot(dedupe_key, opened=True)
                self._send_json(HTTPStatus.OK, {"ok": True, "opened": True, "deduped": False, "url": final_url})
            except Exception as exc:
                self.server.release_open_slot(dedupe_key, opened=False)
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/upgrades/open-search":
            url = str(body.get("url") or "").strip()
            dry_run = bool(body.get("dry_run", False))
            if not url or not url.startswith("https://www.pathofexile.com/trade2/"):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "URL do Trade2 inválida."})
                return
            dedupe_key = f"upg-search:{url}"
            if not self.server.acquire_open_slot(dedupe_key, cooldown_sec=2.5):
                self._send_json(HTTPStatus.OK, {"ok": True, "opened": False, "deduped": True})
                return
            try:
                if not dry_run:
                    try:
                        if hasattr(os, "startfile"):
                            os.startfile(url)  # type: ignore[attr-defined]
                        else:
                            webbrowser.open(url, new=2)
                    except Exception:
                        webbrowser.open(url, new=2)
                self.server.release_open_slot(dedupe_key, opened=True)
                self._send_json(HTTPStatus.OK, {"ok": True, "opened": True, "deduped": False, "url": url})
            except Exception as exc:
                self.server.release_open_slot(dedupe_key, opened=False)
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/skills/main":
            idx = int(body.get("group_index") or 1)
            res = self.server.engine.set_main_skill(idx)
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            return

        if path == "/api/skills/group":
            idx = int(body.get("group_index") or 1)
            enabled = body.get("enabled") if "enabled" in body else None
            full_dps = body.get("include_full_dps") if "include_full_dps" in body else None
            res = self.server.engine.toggle_skill_group(idx, enabled=enabled, include_full_dps=full_dps)
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            return

        if path == "/api/skills/group/add":
            label = str(body.get("label") or "").strip()
            res = self.server.engine.add_skill_group(label=label)
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            return

        if path == "/api/skills/group/remove":
            idx = int(body.get("group_index") or 0)
            res = self.server.engine.remove_skill_group(idx)
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            return

        if path == "/api/skills/gem/add":
            idx = int(body.get("group_index") or 1)
            gem_name = str(body.get("gem_name") or "").strip()
            if not gem_name:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "gem_name required"})
                return
            res = self.server.engine.add_gem(
                group_index=idx,
                gem_name=gem_name,
                level=body.get("level"),
                quality=int(body.get("quality") or 0),
            )
            if res.get("ok"):
                threading.Thread(target=icon_resolver.prefetch_snapshot_icons, args=(res,), daemon=True).start()
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            return

        if path == "/api/skills/gem/replace":
            g_idx = int(body.get("group_index") or 1)
            m_idx = int(body.get("gem_index") or 1)
            gem_name = str(body.get("gem_name") or "").strip()
            if not gem_name:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "gem_name required"})
                return
            res = self.server.engine.replace_gem(g_idx, m_idx, gem_name)
            if res.get("ok"):
                threading.Thread(target=icon_resolver.prefetch_snapshot_icons, args=(res,), daemon=True).start()
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            return

        if path == "/api/skills/gem/remove":
            g_idx = int(body.get("group_index") or 1)
            m_idx = int(body.get("gem_index") or 1)
            res = self.server.engine.remove_gem(g_idx, m_idx)
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            return

        if path == "/api/skills/gem":
            res = self.server.engine.update_gem(
                group_index=int(body.get("group_index") or 1),
                gem_index=int(body.get("gem_index") or 1),
                level=body.get("level"),
                quality=body.get("quality"),
                enabled=body.get("enabled"),
            )
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            return

        if path == "/api/config/set":
            key = str(body.get("key") or "").strip()
            if not key:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "key required"})
                return
            res = self.server.engine.set_config(key, body.get("value"))
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            return

        if path == "/api/items/preview":
            slot = str(body.get("slot") or "").strip()
            raw = str(body.get("raw_text") or "").strip()
            if not raw:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Cole o texto do item (Ctrl+C no PoE 2)."})
                return
            res = self.server.engine.preview_item(slot, raw)
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            return

        if path == "/api/items/equip":
            slot = str(body.get("slot") or "").strip()
            raw = str(body.get("raw_text") or "").strip()
            if not raw:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "raw_text required"})
                return
            res = self.server.engine.equip_item(slot, raw)
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            return

        if path == "/api/items/unequip":
            slot = str(body.get("slot") or "").strip()
            res = self.server.engine.unequip_slot(slot)
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            return

        if path == "/api/trade/open-slot":
            slot = str(body.get("slot") or "").strip()
            league = str(body.get("league") or DEFAULT_LEAGUE).strip()
            url = _resolve_trade2_slot_url(slot, league=league)
            try:
                if hasattr(os, "startfile"):
                    os.startfile(url)  # type: ignore[attr-defined]
                else:
                    webbrowser.open(url, new=2)
            except Exception:
                webbrowser.open(url, new=2)
            self._send_json(HTTPStatus.OK, {"ok": True, "url": url})
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "endpoint_not_found"})


def create_server(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    verbose: bool = False,
) -> WorkbenchHTTPServer:
    return WorkbenchHTTPServer((host, int(port)), verbose=verbose)
