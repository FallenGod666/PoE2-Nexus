"""
PoE 2 Farm Hub — Ultra-Lightweight Stdlib HTTP & REST API Server.

Zero external framework dependencies (Python stdlib `http.server.ThreadingHTTPServer`).
- Bound strictly to `127.0.0.1` (default port 8765, supports `--port 0` and `create_server()`).
- Serves static assets from `poe2_farm_hub/web/` with `Cache-Control: no-cache` and path traversal protection.
- Implements all REST endpoints defined in `ARCHITECTURE.md`:
  - GET  /api/health
  - GET  /api/hub
  - GET  /api/mechanic/<id>
  - POST /api/economy/refresh
  - POST /api/progress/checklist
  - POST /api/progress/prefs
  - GET  /api/temple/state
  - POST /api/temple/action
  - POST /api/temple/recommend (compatibility alias)
- Imports `../vaal_temple_builder/temple_engine.py` & `temple_rules.py` READ-ONLY.
- Thread-safe atomic persistence to `user_progress.json`.
"""

from __future__ import annotations

import argparse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import socket
import sys
import threading
import time
from typing import Any, Dict, List, Optional, Tuple, Union
import urllib.parse


def get_bundle_hub_dir() -> Path:
    """Return read-only poe2_farm_hub asset directory (sys._MEIPASS when frozen, local dir in dev)."""
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass) / "poe2_farm_hub"
    return Path(__file__).resolve().parent


def get_web_dir() -> Path:
    """Return read-only web static asset directory."""
    return get_bundle_hub_dir() / "web"


def get_vaal_temple_dir() -> Path:
    """Return read-only vaal_temple_builder directory (sys._MEIPASS when frozen, sibling dir in dev)."""
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass) / "vaal_temple_builder"
    return Path(__file__).resolve().parent.parent / "vaal_temple_builder"


HUB_DIR = get_bundle_hub_dir()
WEB_DIR = get_web_dir()
VAAL_TEMPLE_DIR = get_vaal_temple_dir()

# Ensure repo root & read-only Vaal Temple engine are importable (package-safe)
_LOCAL_HUB_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _LOCAL_HUB_DIR.parent
if not getattr(sys, "frozen", False) and _REPO_ROOT.is_dir():
    if str(_REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(_REPO_ROOT))

if VAAL_TEMPLE_DIR.is_dir() and str(VAAL_TEMPLE_DIR) not in sys.path:
    sys.path.insert(0, str(VAAL_TEMPLE_DIR))

try:
    from poe2_farm_hub import economy_live  # noqa: E402
    from poe2_farm_hub import mechanics_data  # noqa: E402
except ImportError:
    if _LOCAL_HUB_DIR.is_dir() and str(_LOCAL_HUB_DIR) not in sys.path:
        sys.path.insert(0, str(_LOCAL_HUB_DIR))
    import economy_live  # type: ignore  # noqa: E402
    import mechanics_data  # type: ignore  # noqa: E402
import temple_engine  # noqa: E402  (READ-ONLY upstream module)
import temple_rules  # noqa: E402   (READ-ONLY upstream module)


def get_default_progress_path(data_dir: Optional[Union[Path, str]] = None) -> Path:
    """Return persistent writable path for user_progress.json."""
    return economy_live.get_farm_hub_data_dir(data_dir=data_dir) / "user_progress.json"


DEFAULT_PROGRESS_PATH = get_default_progress_path()

DEFAULT_HAND: List[str] = ["spymaster", "garrison", "armoury"]
VALID_TEMPLE_MODES = {temple_engine.MODE_FAST_ROUTE, temple_engine.MODE_ENDGAME_SNAKE}
VALID_BUDGET_FILTERS = {"all", "low", "mid", "high"}
VALID_HUB_TABS = {"resumo", "atlas", "tablets", "mapas", "drops", "estrategia", "calculadora", "temple"}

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


def _coord_label_compact(r: int, c: int) -> str:
    return f"L{r + 1}C{c + 1}"


def _build_rooms_catalog() -> List[dict]:
    """Static metadata catalog of all Vaal Temple rooms (hand-placeable first, then special)."""
    ordered_ids: List[str] = list(temple_rules.HAND_ROOM_IDS)
    for rid in temple_rules.ROOMS:
        if rid not in ordered_ids:
            ordered_ids.append(rid)

    catalog: List[dict] = []
    for rid in ordered_ids:
        spec = temple_rules.ROOMS[rid]
        catalog.append({
            "id": spec.id,
            "name": spec.name,
            "short_name": spec.short_name,
            "icon": spec.icon,
            "family": spec.family,
            "color": spec.color,
            "border_color": spec.border_color,
            "description": spec.description,
            "requires_power": bool(spec.requires_power),
            "is_special": bool(spec.is_special),
            "is_placeable_in_hand": bool(spec.is_placeable_in_hand),
        })
    return catalog


ROOMS_CATALOG: List[dict] = _build_rooms_catalog()


class HubStateStore:
    """Thread-safe persistent store for checklists, preferences, and Vaal Temple board."""

    def __init__(
        self,
        progress_path: Optional[Union[Path, str]] = None,
        data_dir: Optional[Union[Path, str]] = None,
    ) -> None:
        if progress_path is not None:
            self._path = Path(progress_path)
        else:
            self._path = get_default_progress_path(data_dir=data_dir)
        self._lock = threading.RLock()
        self._rec_cache: Dict[Tuple[Any, ...], List[Any]] = {}
        self._rec_cache_lock = threading.Lock()

        self._checklists: Dict[str, Dict[str, bool]] = {}
        self._favorite_mechanic: str = "ritual"
        self._budget_filter: str = "all"
        self._profile_views: Dict[str, Dict[str, Any]] = {}

        self._temple_mode: str = temple_engine.MODE_ENDGAME_SNAKE
        self._temple_hand: List[str] = list(DEFAULT_HAND)
        self._temple_state: temple_engine.VaalTempleState = temple_engine.VaalTempleState()

        self._load_sync()

    @staticmethod
    def _board_key(state: temple_engine.VaalTempleState) -> Tuple[Tuple[int, int, str, int], ...]:
        return tuple(
            (r, c, t.room_id, t.manual_tier)
            for (r, c), t in sorted(state.tiles.items())
        )

    def _get_recommendations_cached(
        self,
        state: temple_engine.VaalTempleState,
        hand: List[str],
        mode: str,
        top_k: int = 3,
    ) -> List[Any]:
        """
        Deterministic per-room recommendation cache.
        Since `temple_engine.recommend_best_moves` scores each `(room_id, coord)`
        independently and selects the global top-K by `(creates_loop, creates_box, -score, coord)`,
        combining each room's cached top-K yields the exact same ranked result in < 2ms.
        """
        unique_hand = [
            rid for rid in dict.fromkeys(hand)
            if rid in temple_rules.ROOMS and not temple_rules.ROOMS[rid].is_special
        ]
        if not unique_hand:
            return []

        bkey = self._board_key(state)
        merged: List[Any] = []
        for rid in unique_hand:
            ckey = (bkey, mode, rid)
            with self._rec_cache_lock:
                per_room = self._rec_cache.get(ckey)
            if per_room is None:
                per_room = temple_engine.recommend_best_moves(state, [rid], mode=mode, top_k=top_k)
                with self._rec_cache_lock:
                    if len(self._rec_cache) >= 256:
                        self._rec_cache.clear()
                    self._rec_cache[ckey] = per_room
            merged.extend(per_room)

        merged.sort(key=lambda m: (m.creates_loop, m.creates_box, -m.score, m.coord))
        selected: List[Any] = []
        seen = set()
        for move in merged:
            pair = (move.room_id, move.coord)
            if pair in seen:
                continue
            seen.add(pair)
            selected.append(
                temple_engine.MoveRecommendation(
                    rank=len(selected) + 1,
                    room_id=move.room_id,
                    coord=move.coord,
                    score=move.score,
                    creates_loop=move.creates_loop,
                    creates_box=move.creates_box,
                    resulting_tier=move.resulting_tier,
                    conversion_name=move.conversion_name,
                    reasons=list(move.reasons),
                    warnings=list(move.warnings),
                )
            )
            if len(selected) >= top_k:
                break
        return selected

    def start_background_prewarm(self) -> None:
        """Warm recommendation cache for fresh board & example presets on a daemon thread (zero startup blocking)."""
        def _warm() -> None:
            try:
                fresh = temple_engine.VaalTempleState()
                for rid in DEFAULT_HAND:
                    self._get_recommendations_cached(fresh, [rid], temple_engine.MODE_ENDGAME_SNAKE)
                    self._get_recommendations_cached(fresh, [rid], temple_engine.MODE_FAST_ROUTE)
                    time.sleep(0.001)
                snake = temple_engine.build_example_endgame_snake()
                for rid in DEFAULT_HAND:
                    self._get_recommendations_cached(snake, [rid], temple_engine.MODE_ENDGAME_SNAKE)
                    time.sleep(0.002)
                fast = temple_engine.build_example_fast_route()
                for rid in DEFAULT_HAND:
                    self._get_recommendations_cached(fast, [rid], temple_engine.MODE_FAST_ROUTE)
                    time.sleep(0.002)
            except Exception:
                pass

        threading.Thread(target=_warm, name="temple-prewarm", daemon=True).start()

    def _load_sync(self) -> None:
        if not self._path.exists():
            return
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return
        except Exception:
            # Corrupted JSON recovers silently to clean defaults
            return

        with self._lock:
            cl = raw.get("checklists")
            if isinstance(cl, dict):
                cleaned_cl: Dict[str, Dict[str, bool]] = {}
                for mech_id, items in cl.items():
                    if mech_id in mechanics_data.CANONICAL_MECHANIC_IDS and isinstance(items, dict):
                        cleaned_cl[mech_id] = {str(k): bool(v) for k, v in items.items() if str(k).strip()}
                self._checklists = cleaned_cl

            fav = raw.get("favorite_mechanic")
            if isinstance(fav, str) and fav in mechanics_data.CANONICAL_MECHANIC_IDS:
                self._favorite_mechanic = fav

            bf = raw.get("budget_filter")
            if isinstance(bf, str) and bf in VALID_BUDGET_FILTERS:
                self._budget_filter = bf

            pv = raw.get("profile_views")
            if isinstance(pv, dict):
                cleaned_pv: Dict[str, Dict[str, Any]] = {}
                for pname, pentry in pv.items():
                    if not isinstance(pname, str) or not pname.strip() or not isinstance(pentry, dict):
                        continue
                    rec: Dict[str, Any] = {}
                    mid = pentry.get("mechanic_id")
                    if isinstance(mid, str) and mid in mechanics_data.CANONICAL_MECHANIC_IDS:
                        rec["mechanic_id"] = mid
                    else:
                        rec["mechanic_id"] = ""
                    tab = pentry.get("tab")
                    rec["tab"] = tab if isinstance(tab, str) and tab in VALID_HUB_TABS else "resumo"
                    pbf = pentry.get("budget_filter")
                    rec["budget_filter"] = pbf if isinstance(pbf, str) and pbf in VALID_BUDGET_FILTERS else "all"
                    cleaned_pv[pname.strip()] = rec
                self._profile_views = cleaned_pv

            temple_raw = raw.get("temple")
            if isinstance(temple_raw, dict):
                mode = temple_raw.get("mode")
                if isinstance(mode, str) and mode in VALID_TEMPLE_MODES:
                    self._temple_mode = mode

                hand = temple_raw.get("hand")
                if isinstance(hand, list):
                    valid_hand = [
                        str(r) for r in hand[:6]
                        if isinstance(r, str) and r in temple_rules.ROOMS and temple_rules.ROOMS[r].is_placeable_in_hand
                    ]
                    self._temple_hand = valid_hand

                tiles = temple_raw.get("tiles")
                if isinstance(tiles, list) and tiles:
                    try:
                        self._temple_state = temple_engine.VaalTempleState.from_dict({"tiles": tiles})
                    except Exception:
                        self._temple_state = temple_engine.VaalTempleState()

    def _persist_unlocked(self) -> None:
        payload = {
            "checklists": self._checklists,
            "favorite_mechanic": self._favorite_mechanic,
            "budget_filter": self._budget_filter,
            "profile_views": self._profile_views,
            "temple": {
                "mode": self._temple_mode,
                "hand": list(self._temple_hand),
                "tiles": self._temple_state.to_dict()["tiles"],
            },
        }
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = self._path.with_suffix(".json.tmp")
            tmp_path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            os.replace(tmp_path, self._path)
        except Exception:
            pass

    def get_user_progress_summary(self) -> dict:
        with self._lock:
            return {
                "checklists": {k: dict(v) for k, v in self._checklists.items()},
                "favorite_mechanic": self._favorite_mechanic,
                "budget_filter": self._budget_filter,
                "profile_views": {k: dict(v) for k, v in self._profile_views.items()},
            }

    def get_checklist_state(self, mechanic_id: str) -> Dict[str, bool]:
        with self._lock:
            return dict(self._checklists.get(mechanic_id, {}))

    def set_checklist_item(self, mechanic_id: str, item_id: str, checked: bool) -> Dict[str, bool]:
        with self._lock:
            mech_map = self._checklists.setdefault(mechanic_id, {})
            mech_map[item_id] = bool(checked)
            self._persist_unlocked()
            return dict(mech_map)

    def update_prefs(
        self,
        favorite_mechanic: Optional[str] = None,
        budget_filter: Optional[str] = None,
        profile: Optional[str] = None,
        last_mechanic: Optional[str] = None,
        last_tab: Optional[str] = None,
    ) -> dict:
        with self._lock:
            if favorite_mechanic in mechanics_data.CANONICAL_MECHANIC_IDS:
                self._favorite_mechanic = favorite_mechanic
            if budget_filter in VALID_BUDGET_FILTERS:
                self._budget_filter = budget_filter
            if isinstance(profile, str) and profile.strip():
                pkey = profile.strip()
                entry = self._profile_views.setdefault(
                    pkey,
                    {"mechanic_id": "", "tab": "resumo", "budget_filter": self._budget_filter},
                )
                if last_mechanic is not None:
                    if last_mechanic == "":
                        entry["mechanic_id"] = ""
                    elif last_mechanic in mechanics_data.CANONICAL_MECHANIC_IDS:
                        entry["mechanic_id"] = last_mechanic
                if last_tab is not None and last_tab in VALID_HUB_TABS:
                    entry["tab"] = last_tab
                if budget_filter in VALID_BUDGET_FILTERS:
                    entry["budget_filter"] = budget_filter
            self._persist_unlocked()
            return self.get_user_progress_summary()

    def _serialize_temple_unlocked(self) -> dict:
        analysis = temple_engine.analyze_temple(self._temple_state)
        blueprint = temple_engine.generate_blueprint(self._temple_state, self._temple_mode)
        recs = self._get_recommendations_cached(
            self._temple_state,
            self._temple_hand,
            mode=self._temple_mode,
            top_k=3,
        )

        cells_json: Dict[str, dict] = {}
        for (r, c), ev in analysis.cells.items():
            cells_json[f"{r},{c}"] = {
                "r": r,
                "c": c,
                "coord_label": _coord_label_compact(r, c),
                "room_id": ev.room_id,
                "tier": ev.tier,
                "display_name": ev.display_name,
                "connected": bool(ev.connected),
                "powered": bool(ev.powered),
                "locked": bool(ev.locked),
                "in_loop": bool(ev.in_loop),
                "in_box_2x2": bool(ev.in_box_2x2),
                "destab_risk": ev.destab_risk,
                "recommend_lock": bool(ev.recommend_lock),
                "lock_reason": ev.lock_reason,
                "conversion_name": ev.conversion_name,
            }

        rec_locks_json = [
            {
                "r": r,
                "c": c,
                "coord_label": _coord_label_compact(r, c),
                "reason": reason,
            }
            for (r, c), reason in analysis.recommended_locks
        ]

        blueprint_json = [
            {
                "step_num": bp.step_num,
                "r": bp.coord[0],
                "c": bp.coord[1],
                "coord_label": _coord_label_compact(bp.coord[0], bp.coord[1]),
                "room_id": bp.room_id,
                "note": bp.note,
                "recommend_lock": bool(bp.recommend_lock),
            }
            for bp in blueprint
        ]

        recs_json = [
            {
                "rank": rec.rank,
                "room_id": rec.room_id,
                "r": rec.coord[0],
                "c": rec.coord[1],
                "coord_label": _coord_label_compact(rec.coord[0], rec.coord[1]),
                "score": rec.score,
                "creates_loop": bool(rec.creates_loop),
                "creates_box": bool(rec.creates_box),
                "resulting_tier": rec.resulting_tier,
                "conversion_name": rec.conversion_name,
                "reasons": list(rec.reasons),
                "warnings": list(rec.warnings),
            }
            for rec in recs
        ]

        return {
            "ok": True,
            "grid_size": temple_rules.GRID_SIZE,
            "mode": self._temple_mode,
            "hand": list(self._temple_hand),
            "board": self._temple_state.to_dict(),
            "analysis": {
                "cells": cells_json,
                "architect_connected": bool(analysis.architect_connected),
                "architect_distance": analysis.architect_distance,
                "royal_access_connected": bool(analysis.royal_access_connected),
                "atziri_unlocked": bool(analysis.atziri_unlocked),
                "atziri_distance": analysis.atziri_distance,
                "t3_count": int(analysis.t3_count),
                "total_rooms": int(analysis.total_rooms),
                "total_score": int(analysis.total_score),
                "loop_count": len(analysis.loop_coords),
                "box_2x2_count": len(analysis.box_2x2_coords),
                "recommended_locks": rec_locks_json,
                "warnings": list(analysis.warnings),
            },
            "blueprint": blueprint_json,
            "recommendations": recs_json,
            "rooms_catalog": ROOMS_CATALOG,
        }

    def get_temple_payload(self) -> dict:
        with self._lock:
            return self._serialize_temple_unlocked()

    def _validate_coord(self, payload: dict) -> Tuple[Optional[Tuple[int, int]], Optional[str]]:
        r_raw = payload.get("r")
        c_raw = payload.get("c")
        if isinstance(r_raw, bool) or isinstance(c_raw, bool):
            return None, "invalid_coordinates"
        try:
            r = int(r_raw)
            c = int(c_raw)
        except (TypeError, ValueError):
            return None, "invalid_coordinates"
        if not (0 <= r < temple_rules.GRID_SIZE and 0 <= c < temple_rules.GRID_SIZE):
            return None, "coordinates_out_of_bounds"
        return (r, c), None

    def _validate_hand(self, hand_raw: Any) -> Tuple[Optional[List[str]], Optional[str]]:
        if not isinstance(hand_raw, list):
            return None, "invalid_hand"
        if len(hand_raw) > 6:
            return None, "hand_too_large"
        cleaned: List[str] = []
        for item in hand_raw:
            if not isinstance(item, str) or item not in temple_rules.ROOMS:
                return None, f"invalid_room_id:{item}"
            if not temple_rules.ROOMS[item].is_placeable_in_hand:
                return None, f"room_not_placeable_in_hand:{item}"
            cleaned.append(item)
        return cleaned, None

    def execute_temple_action(self, payload: dict) -> Tuple[Optional[dict], Optional[str]]:
        """Execute one of the 9 deterministic Vaal Temple actions, persist, and return full state."""
        if not isinstance(payload, dict):
            return None, "invalid_payload"
        action = payload.get("action")
        if not isinstance(action, str) or not action.strip():
            return None, "missing_action"
        action = action.strip()

        with self._lock:
            if action == "set_tile":
                coord, err = self._validate_coord(payload)
                if err:
                    return None, err
                room_id = payload.get("room_id")
                if not isinstance(room_id, str) or room_id not in temple_rules.ROOMS:
                    return None, "invalid_room_id"
                locked = bool(payload.get("locked", False))
                self._temple_state.set_tile(coord, room_id, locked=locked)

            elif action == "remove_tile":
                coord, err = self._validate_coord(payload)
                if err:
                    return None, err
                self._temple_state.remove_tile(coord)

            elif action == "toggle_lock":
                coord, err = self._validate_coord(payload)
                if err:
                    return None, err
                self._temple_state.toggle_lock(coord)

            elif action == "set_mode":
                mode = payload.get("mode")
                if not isinstance(mode, str) or mode not in VALID_TEMPLE_MODES:
                    return None, "invalid_mode"
                self._temple_mode = mode

            elif action == "set_hand":
                hand, err = self._validate_hand(payload.get("hand"))
                if err:
                    return None, err
                self._temple_hand = hand

            elif action == "apply_rec":
                recs = self._get_recommendations_cached(
                    self._temple_state,
                    self._temple_hand,
                    mode=self._temple_mode,
                    top_k=3,
                )
                if not recs:
                    return None, "no_recommendations_available"

                idx: Optional[int] = None
                if "rank" in payload and payload["rank"] is not None:
                    try:
                        rank = int(payload["rank"])
                        if 1 <= rank <= len(recs):
                            idx = rank - 1
                    except (TypeError, ValueError):
                        return None, "invalid_rank"
                elif "index" in payload and payload["index"] is not None:
                    try:
                        raw_idx = int(payload["index"])
                        if 0 <= raw_idx < len(recs):
                            idx = raw_idx
                    except (TypeError, ValueError):
                        return None, "invalid_index"
                else:
                    idx = 0

                if idx is None:
                    return None, "recommendation_out_of_range"

                chosen = recs[idx]
                self._temple_state.set_tile(chosen.coord, chosen.room_id)
                if chosen.room_id in self._temple_hand:
                    self._temple_hand.remove(chosen.room_id)

            elif action == "reset":
                arch_raw = payload.get("architect")
                arch_coord = temple_rules.DEFAULT_ARCHITECT
                if arch_raw is not None:
                    if not isinstance(arch_raw, (list, tuple)) or len(arch_raw) != 2:
                        return None, "invalid_architect_coord"
                    try:
                        ar, ac = int(arch_raw[0]), int(arch_raw[1])
                    except (TypeError, ValueError):
                        return None, "invalid_architect_coord"
                    if not (0 <= ar < temple_rules.GRID_SIZE and 0 <= ac < temple_rules.GRID_SIZE):
                        return None, "architect_out_of_bounds"
                    arch_coord = (ar, ac)
                self._temple_state.reset_fresh(architect_coord=arch_coord)
                if not self._temple_hand:
                    self._temple_hand = list(DEFAULT_HAND)

            elif action == "example_fast":
                self._temple_state = temple_engine.build_example_fast_route()
                self._temple_mode = temple_engine.MODE_FAST_ROUTE

            elif action == "example_snake":
                self._temple_state = temple_engine.build_example_endgame_snake()
                self._temple_mode = temple_engine.MODE_ENDGAME_SNAKE

            else:
                return None, f"unknown_action:{action}"

            self._persist_unlocked()
            return self._serialize_temple_unlocked(), None

    def execute_temple_recommend(self, payload: dict) -> Tuple[Optional[dict], Optional[str]]:
        """Compatibility alias for `POST /api/temple/recommend` (`{hand: [...], mode?: '...'}`)."""
        if not isinstance(payload, dict):
            return None, "invalid_payload"

        with self._lock:
            if "mode" in payload and payload["mode"] is not None:
                mode = payload["mode"]
                if not isinstance(mode, str) or mode not in VALID_TEMPLE_MODES:
                    return None, "invalid_mode"
                self._temple_mode = mode

            if "hand" in payload:
                hand, err = self._validate_hand(payload["hand"])
                if err:
                    return None, err
                self._temple_hand = hand

            self._persist_unlocked()
            return self._serialize_temple_unlocked(), None


class FarmHubHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        server_address: Tuple[str, int],
        store: HubStateStore,
        web_dir: Optional[Union[Path, str]] = None,
        verbose: bool = False,
    ) -> None:
        self.store = store
        self.web_dir = Path(web_dir if web_dir is not None else get_web_dir()).resolve()
        self.verbose = verbose
        super().__init__(server_address, FarmHubRequestHandler)


class FarmHubRequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: FarmHubHTTPServer  # type: ignore[assignment]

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
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _send_bytes(self, status: int, content_type: str, data: bytes, cache_control: str = "no-cache") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache_control)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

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
        if length < 0 or length > 1_048_576:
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
        # Reject raw traversal segments before resolving
        clean_path = urllib.parse.unquote(req_path)
        if "\x00" in clean_path or "\\" in clean_path:
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "forbidden_path"})
            return

        rel = "index.html" if clean_path in ("", "/") else clean_path.lstrip("/")
        parts = Path(rel).parts
        if any(p in ("..", "") for p in parts):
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

        data = target.read_bytes()
        self._send_bytes(HTTPStatus.OK, ctype, data, cache_control="no-cache")

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path

        if path == "/api/health":
            snap = economy_live.get_snapshot()
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "league": snap["league"],
                "economy_status": snap["economy_status"],
                "mechanic_count": len(mechanics_data.CANONICAL_MECHANIC_IDS),
            })
            return

        if path == "/api/hub":
            snap = economy_live.get_snapshot()
            ranked = mechanics_data.get_all_mechanics_ranked(snapshot=snap)
            self._send_json(HTTPStatus.OK, {
                "league": snap["league"],
                "divine_to_chaos": snap["divine_to_chaos"],
                "economy_updated_at": snap["economy_updated_at"],
                "economy_source": snap["economy_source"],
                "mechanics": ranked,
                "user_progress": self.server.store.get_user_progress_summary(),
            })
            return

        if path.startswith("/api/mechanic/"):
            mech_id = urllib.parse.unquote(path[len("/api/mechanic/"):]).strip("/")
            snap = economy_live.get_snapshot()
            mech = mechanics_data.get_mechanic(mech_id, snapshot=snap)
            if mech is None:
                self._send_json(HTTPStatus.NOT_FOUND, {
                    "ok": False,
                    "error": "mechanic_not_found",
                    "id": mech_id,
                })
                return
            mech["checklist_state"] = self.server.store.get_checklist_state(mech_id)
            mech["divine_to_chaos"] = snap["divine_to_chaos"]
            mech["economy_source"] = snap["economy_source"]
            self._send_json(HTTPStatus.OK, mech)
            return

        if path == "/api/temple/state":
            self._send_json(HTTPStatus.OK, self.server.store.get_temple_payload())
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

        if path == "/api/economy/refresh":
            # Never returns HTTP 500 — falls back cleanly to cache/baseline on timeout/offline
            try:
                snap = economy_live.refresh_sync(timeout=9.0)
            except Exception:
                snap = economy_live.get_snapshot()
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "league": snap["league"],
                "divine_to_chaos": snap["divine_to_chaos"],
                "economy_status": snap["economy_status"],
                "economy_source": snap["economy_source"],
                "economy_updated_at": snap["economy_updated_at"],
                "priced_items_count": snap["priced_items_count"],
            })
            return

        if path == "/api/progress/checklist":
            mech_id = body.get("mechanic_id")
            item_id = body.get("item_id")
            checked = body.get("checked")
            if (
                not isinstance(mech_id, str)
                or mech_id not in mechanics_data.CANONICAL_MECHANIC_IDS
                or not isinstance(item_id, str)
                or not item_id.strip()
                or not isinstance(checked, bool)
            ):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_payload"})
                return
            state = self.server.store.set_checklist_item(mech_id, item_id.strip(), checked)
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "mechanic_id": mech_id,
                "item_id": item_id.strip(),
                "checked": checked,
                "checklist_state": state,
            })
            return

        if path == "/api/progress/prefs":
            fav = body.get("favorite_mechanic")
            bf = body.get("budget_filter")
            prof = body.get("profile")
            last_mech = body.get("last_mechanic")
            last_tab = body.get("last_tab")
            if fav is not None and (not isinstance(fav, str) or fav not in mechanics_data.CANONICAL_MECHANIC_IDS):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_favorite_mechanic"})
                return
            if bf is not None and (not isinstance(bf, str) or bf not in VALID_BUDGET_FILTERS):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_budget_filter"})
                return
            if prof is not None and (not isinstance(prof, str) or not prof.strip()):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_profile"})
                return
            if last_mech is not None and (
                not isinstance(last_mech, str)
                or (last_mech != "" and last_mech not in mechanics_data.CANONICAL_MECHANIC_IDS)
            ):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_last_mechanic"})
                return
            if last_tab is not None and (not isinstance(last_tab, str) or last_tab not in VALID_HUB_TABS):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_last_tab"})
                return
            summary = self.server.store.update_prefs(
                favorite_mechanic=fav,
                budget_filter=bf,
                profile=prof.strip() if isinstance(prof, str) else None,
                last_mechanic=last_mech,
                last_tab=last_tab,
            )
            self._send_json(HTTPStatus.OK, {"ok": True, "user_progress": summary})
            return

        if path == "/api/temple/action":
            result, action_err = self.server.store.execute_temple_action(body)
            if action_err is not None or result is None:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": action_err or "invalid_action"})
                return
            self._send_json(HTTPStatus.OK, result)
            return

        if path == "/api/temple/recommend":
            result, action_err = self.server.store.execute_temple_recommend(body)
            if action_err is not None or result is None:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": action_err or "invalid_payload"})
                return
            self._send_json(HTTPStatus.OK, result)
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "endpoint_not_found"})


def create_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    auto_refresh_economy: bool = True,
    progress_path: Optional[Union[Path, str]] = None,
    web_dir: Optional[Union[Path, str]] = None,
    data_dir: Optional[Union[Path, str]] = None,
    verbose: bool = False,
) -> FarmHubHTTPServer:
    """
    Create and bind the PoE 2 Farm Hub ThreadingHTTPServer without blocking on network I/O.
    Supports `port=0` for ephemeral test ports (`server.server_port`).
    """
    if auto_refresh_economy:
        economy_live.start_background_refresh_if_needed()

    resolved_progress = (
        Path(progress_path)
        if progress_path is not None
        else get_default_progress_path(data_dir=data_dir)
    )
    resolved_web = Path(web_dir) if web_dir is not None else get_web_dir()

    store = HubStateStore(progress_path=resolved_progress)
    store.start_background_prewarm()
    return FarmHubHTTPServer(
        (host, int(port)),
        store=store,
        web_dir=resolved_web,
        verbose=verbose,
    )


# Keep poe2_farm_hub.server isolated from any bare `server` module name!


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="PoE 2 Farm Hub Local Server")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Bind port (default: 8765, 0 = ephemeral)")
    parser.add_argument("--no-bg-refresh", action="store_true", help="Disable background poe.ninja refresh on startup")
    parser.add_argument("--verbose", action="store_true", help="Enable HTTP access logs")
    args = parser.parse_args(argv)

    srv = create_server(
        host=args.host,
        port=args.port,
        auto_refresh_economy=not args.no_bg_refresh,
        verbose=args.verbose,
    )
    actual_port = srv.server_port
    print(f"PoE 2 Farm Hub listening on http://{args.host}:{actual_port}", flush=True)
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
