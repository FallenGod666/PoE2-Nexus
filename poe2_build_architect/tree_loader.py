"""
PoE 2 Build Architect — Official PoB2 Passive Tree Graph Loader,
100%-Connected Milestone Path Solver & PoB2 XML Studio Engine.

Zero external dependencies (Python stdlib only + optional read-only
`execution.pob_engine`). 100% ToS-safe: zero memory reading, zero injection.
"""

from __future__ import annotations

from collections import deque
import heapq
import json
import math
import os
from pathlib import Path
import re
import sys
import threading
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple, Union
import xml.etree.ElementTree as ET

# Defensively expose repo root so optional read-only studio imports resolve standalone.
_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

try:
    from execution.pob_engine import (
        find_pob2_builds_dir as _studio_find_pob2_builds_dir,
        find_pob2_install_dir as _studio_find_pob2_install_dir,
        list_pob2_builds as _studio_list_pob2_builds,
    )
except Exception:
    _studio_find_pob2_install_dir = None
    _studio_find_pob2_builds_dir = None
    _studio_list_pob2_builds = None

# ---------------------------------------------------------------------------
# Authoritative Constants (Verified against PoB2 1_0 / 0_5 tree.json)
# ---------------------------------------------------------------------------

MILESTONE_LEVELS: Tuple[int, ...] = (15, 30, 50, 70, 85, 100)
PREFERRED_TREE_VERSIONS: Tuple[str, ...] = ("1_0", "0_5", "0_4", "0_3")
MAX_ASCENDANCY_POINTS: int = 8

# Maps ClassName -> (classId, {AscendancyName: ascendClassId})
CLASS_TO_POB_IDS: Dict[str, Tuple[int, Dict[str, int]]] = {
    "Witch": (1, {"Infernalist": 1, "Blood Mage": 2, "Lich": 3, "Abyssal Lich": 4}),
    "Ranger": (2, {"Deadeye": 1, "Pathfinder": 2}),
    "Duelist": (3, {"Master at Arms": 1, "Knight": 2}),
    "Shadow": (4, {"Assassin": 1, "Infiltrator": 2}),
    "Warrior": (6, {"Titan": 1, "Warbringer": 2, "Smith of Kitava": 3}),
    "Sorceress": (7, {"Stormweaver": 1, "Chronomancer": 2, "Disciple of Varashta": 3}),
    "Huntress": (8, {"Amazon": 1, "Spirit Walker": 2, "Ritualist": 3}),
    "Mercenary": (9, {"Tactician": 1, "Witchhunter": 2, "Gemling Legionnaire": 3}),
    "Monk": (10, {"Martial Artist": 1, "Invoker": 2, "Acolyte of Chayula": 3}),
    "Druid": (11, {"Oracle": 1, "Shaman": 2}),
}

CLASS_ASC_INTERNAL_IDS: Dict[str, Dict[str, str]] = {
    "Witch": {
        "Infernalist": "Witch1",
        "Blood Mage": "Witch2",
        "Lich": "Witch3",
        "Abyssal Lich": "Witch3b",
    },
    "Ranger": {"Deadeye": "Ranger1", "Pathfinder": "Ranger3"},
    "Duelist": {"Master at Arms": "Duelist1", "Knight": "Duelist2"},
    "Shadow": {"Assassin": "Shadow1", "Infiltrator": "Shadow2"},
    "Warrior": {"Titan": "Warrior1", "Warbringer": "Warrior2", "Smith of Kitava": "Warrior3"},
    "Sorceress": {
        "Stormweaver": "Sorceress1",
        "Chronomancer": "Sorceress2",
        "Disciple of Varashta": "Sorceress3",
    },
    "Huntress": {"Amazon": "Huntress1", "Spirit Walker": "Huntress2", "Ritualist": "Huntress3"},
    "Mercenary": {
        "Tactician": "Mercenary1",
        "Witchhunter": "Mercenary2",
        "Gemling Legionnaire": "Mercenary3",
    },
    "Monk": {"Martial Artist": "Monk1", "Invoker": "Monk2", "Acolyte of Chayula": "Monk3"},
    "Druid": {"Oracle": "Druid1", "Shaman": "Druid2"},
}

TYPE_TO_CODE: Dict[str, int] = {
    "small": 0,
    "notable": 1,
    "keystone": 2,
    "jewel": 3,
    "start": 4,
    "asc_start": 5,
}

# Switchable ascendancy aliases (e.g., Abyssal Lich shares Lich's graph/start node)
SWITCHABLE_ASCENDANCY_BASE: Dict[str, str] = {
    "Abyssal Lich": "Lich",
}

ORACLE_UNSEEN_PATH_NODE_ID = 5571
DEFAULT_ORBIT_RADII: List[int] = [0, 82, 164, 334, 488, 657, 839, 250, 1076, 1320]

# Reverse lookup helpers for PoB2 XML classId / ascendClassId fallback
_POB_ID_TO_CLASS: Dict[int, str] = {cid: cname for cname, (cid, _) in CLASS_TO_POB_IDS.items()}
_POB_ID_TO_ASC: Dict[Tuple[int, int], str] = {
    (cid, aid): aname
    for _, (cid, asc_map) in CLASS_TO_POB_IDS.items()
    for aname, aid in asc_map.items()
}

_CANONICAL_CLASS_BY_LOW: Dict[str, str] = {k.lower(): k for k in CLASS_TO_POB_IDS}
_CANONICAL_ASC_BY_LOW: Dict[str, str] = {
    aname.lower(): aname
    for _, asc_map in CLASS_TO_POB_IDS.values()
    for aname in asc_map
}


# ---------------------------------------------------------------------------
# Discovery Helpers (Read-Only)
# ---------------------------------------------------------------------------

def _discover_pob2_install_dirs(explicit_dir: Optional[str] = None) -> List[str]:
    candidates: List[str] = []
    if explicit_dir:
        candidates.append(explicit_dir)
    if _studio_find_pob2_install_dir is not None:
        try:
            studio_dir = _studio_find_pob2_install_dir()
            if studio_dir:
                candidates.append(studio_dir)
        except Exception:
            pass

    appdata = os.environ.get("APPDATA", "")
    localappdata = os.environ.get("LOCALAPPDATA", "")
    progfiles = os.environ.get("ProgramFiles", "")
    progfiles86 = os.environ.get("ProgramFiles(x86)", "")
    for base in (
        os.path.join(appdata, "Path of Building Community (PoE2)"),
        os.path.join(localappdata, "Programs", "Path of Building Community (PoE2)"),
        os.path.join(progfiles, "Path of Building Community (PoE2)"),
        os.path.join(progfiles86, "Path of Building Community (PoE2)"),
    ):
        if base and base not in candidates:
            candidates.append(base)
    return [c for c in candidates if c and os.path.isdir(c)]


def _locate_tree_json(pob_dir: Optional[str] = None) -> Tuple[Optional[str], Optional[str]]:
    """Locate highest-priority official PoB2 TreeData/<version>/tree.json."""
    for base_dir in _discover_pob2_install_dirs(pob_dir):
        tree_root = os.path.join(base_dir, "TreeData")
        if not os.path.isdir(tree_root):
            continue
        for ver in PREFERRED_TREE_VERSIONS:
            cand = os.path.join(tree_root, ver, "tree.json")
            if os.path.isfile(cand):
                return cand, ver
    return None, None


def get_pob2_builds_dir(pob_dir: Optional[str] = None) -> str:
    """Return local Path of Building (PoE2) Builds directory (read-only)."""
    if _studio_find_pob2_builds_dir is not None:
        try:
            found = _studio_find_pob2_builds_dir(pob_dir=pob_dir)
            if found:
                return found
        except Exception:
            pass
    userprofile = os.environ.get("USERPROFILE", os.path.expanduser("~"))
    for cand in (
        os.path.join(userprofile, "Documents", "Path of Building (PoE2)", "Builds"),
        os.path.join(userprofile, "OneDrive", "Documents", "Path of Building (PoE2)", "Builds"),
    ):
        if os.path.isdir(cand):
            return cand
    return ""


def list_local_pob_builds(builds_dir: Optional[str] = None) -> List[Dict[str, Any]]:
    """List local PoB2 `.xml` builds sorted newest first (read-only)."""
    if _studio_list_pob2_builds is not None:
        try:
            return list(_studio_list_pob2_builds(builds_dir=builds_dir))
        except Exception:
            pass
    root = builds_dir or get_pob2_builds_dir()
    if not root or not os.path.isdir(root):
        return []
    found: List[Dict[str, Any]] = []
    for dirpath, _, filenames in os.walk(root):
        for fname in filenames:
            if fname.lower().endswith(".xml") and fname.lower() != "settings.xml":
                full = os.path.join(dirpath, fname)
                rel = os.path.relpath(full, root)
                try:
                    mtime = os.path.getmtime(full)
                except OSError:
                    mtime = 0.0
                found.append({"label": rel[:-4], "path": full, "mtime": mtime})
    found.sort(key=lambda item: item["mtime"], reverse=True)
    return found


def _normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "").strip()).lower()


def _canonical_class_name(name: str) -> str:
    low = _normalize_text(name)
    return _CANONICAL_CLASS_BY_LOW.get(low, (name or "").strip())


def _canonical_asc_name(name: str) -> str:
    low = _normalize_text(name)
    return _CANONICAL_ASC_BY_LOW.get(low, (name or "").strip())


def _dedupe_preserve_order(items: Iterable[Any]) -> List[Any]:
    seen: Set[Any] = set()
    out: List[Any] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


# ---------------------------------------------------------------------------
# Main Graph Engine: PassiveTreeLoader (alias: PassiveTreeGraph)
# ---------------------------------------------------------------------------

class PassiveTreeLoader:
    """
    Official PoB2 Passive Skill Tree graph engine, 60 FPS Canvas payload builder,
    100%-connected milestone path solver, and PoB2 XML importer/comparator/exporter.
    """

    def __init__(self, pob_dir: Optional[str] = None, force_fallback: bool = False) -> None:
        self.source: str = "bundled_fallback"
        self.tree_version: str = "fallback_1_0"
        self.tree_json_path: Optional[str] = None

        self.nodes: Dict[int, Dict[str, Any]] = {}
        self.main_adj: Dict[int, Set[int]] = {}
        self.asc_adj: Dict[str, Dict[int, Set[int]]] = {}
        self.class_start_node: Dict[str, int] = {}
        self.asc_start_node: Dict[str, int] = {}
        self.asc_centers: Dict[str, Dict[str, Any]] = {}
        self._edge_arcs: Dict[Tuple[int, int], List[float]] = {}
        self.bounds: Dict[str, float] = {"min_x": -1000.0, "max_x": 1000.0, "min_y": -1000.0, "max_y": 1000.0}
        self.orbit_radii: List[int] = list(DEFAULT_ORBIT_RADII)
        self.classes_meta: Dict[str, Dict[str, Any]] = {}
        self.ascendancies_meta: Dict[str, Dict[str, Any]] = {}

        # Internal lookup indices & caches
        self._all_class_start_ids: Set[int] = set()
        self._name_index_main: Dict[str, List[int]] = {}
        self._name_index_asc: Dict[str, Dict[str, List[int]]] = {}
        self._dist_cache: Dict[int, Dict[int, int]] = {}
        self._compact_payload_cache: Optional[Dict[str, Any]] = None
        self._compact_json_bytes_cache: Optional[bytes] = None
        self._lock = threading.RLock()

        loaded = False
        if not force_fallback:
            tree_path, version = _locate_tree_json(pob_dir)
            if tree_path and version:
                try:
                    self._load_from_pob2_json(tree_path, version)
                    loaded = True
                except Exception:
                    loaded = False

        if not loaded:
            self._build_bundled_fallback()

        self._build_indices()

    # ------------------------------------------------------------------
    # 1. Official PoB2 tree.json Loader
    # ------------------------------------------------------------------

    def _load_from_pob2_json(self, tree_path: str, version: str) -> None:
        with open(tree_path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)

        groups = raw.get("groups") or []
        constants = raw.get("constants") or {}
        orbit_radii = [int(r) for r in (constants.get("orbitRadii") or DEFAULT_ORBIT_RADII)]
        orbit_angles_by_orbit = constants.get("orbitAnglesByOrbit") or []
        raw_nodes: Dict[str, Dict[str, Any]] = raw.get("nodes") or {}

        self.source = "pob2_local"
        self.tree_version = version
        self.tree_json_path = tree_path
        self.orbit_radii = orbit_radii

        nodes: Dict[int, Dict[str, Any]] = {}
        main_adj: Dict[int, Set[int]] = {}
        asc_adj: Dict[str, Dict[int, Set[int]]] = {}
        class_start_node: Dict[str, int] = {}
        asc_start_node: Dict[str, int] = {}

        # Pass 1: Normalize all renderable nodes & compute exact PoB2 (x, y) coordinates.
        for nid_str, rnode in raw_nodes.items():
            if rnode.get("isOnlyImage"):
                continue
            try:
                nid = int(nid_str)
            except (TypeError, ValueError):
                continue

            group_idx_1 = rnode.get("group")
            if group_idx_1 is None:
                continue
            g_idx = int(group_idx_1) - 1
            if g_idx < 0 or g_idx >= len(groups):
                continue
            group_obj = groups[g_idx]
            if not isinstance(group_obj, dict):
                continue

            orbit = int(rnode.get("orbit", 0))
            orbit_idx = int(rnode.get("orbitIndex", 0))
            radius = float(orbit_radii[orbit]) if 0 <= orbit < len(orbit_radii) else 0.0
            angle = 0.0
            if 0 <= orbit < len(orbit_angles_by_orbit):
                angles_row = orbit_angles_by_orbit[orbit]
                if 0 <= orbit_idx < len(angles_row):
                    angle = float(angles_row[orbit_idx])
                elif angles_row:
                    angle = float(angles_row[orbit_idx % len(angles_row)])

            x = round(float(group_obj.get("x", 0.0)) + math.sin(angle) * radius, 1)
            y = round(float(group_obj.get("y", 0.0)) - math.cos(angle) * radius, 1)
            if not (math.isfinite(x) and math.isfinite(y)):
                continue

            classes_start = list(rnode.get("classesStart") or [])
            is_start = bool(classes_start)
            is_asc_start = bool(rnode.get("isAscendancyStart"))
            asc_name = str(rnode.get("ascendancyName") or "")

            if is_start:
                node_type = "start"
            elif is_asc_start:
                node_type = "asc_start"
            elif rnode.get("isKeystone"):
                node_type = "keystone"
            elif rnode.get("isNotable"):
                node_type = "notable"
            elif rnode.get("isJewelSocket"):
                node_type = "jewel"
            else:
                node_type = "small"

            raw_options = rnode.get("options") if rnode.get("isSwitchable") else None
            options_clean: Dict[str, Dict[str, Any]] = {}
            if isinstance(raw_options, dict):
                for opt_key, opt_val in raw_options.items():
                    if isinstance(opt_val, dict):
                        options_clean[str(opt_key)] = {
                            "name": str(opt_val.get("name") or rnode.get("name") or ""),
                            "stats": [str(s) for s in (opt_val.get("stats") or [])],
                            "asc": str(opt_val.get("ascendancyName") or ""),
                        }

            uc_raw = rnode.get("unlockConstraint")
            unlock_constraint: Optional[Dict[str, Any]] = None
            if isinstance(uc_raw, dict):
                unlock_constraint = {
                    "ascendancy": uc_raw.get("ascendancy"),
                    "nodes": [int(x) for x in (uc_raw.get("nodes") or [])],
                }

            node_entry: Dict[str, Any] = {
                "id": nid,
                "x": x,
                "y": y,
                "name": str(rnode.get("name") or f"Node {nid}"),
                "type": node_type,
                "asc": asc_name,
                "stats": [str(s) for s in (rnode.get("stats") or [])],
                "is_start": is_start,
                "classes_start": classes_start,
                "unlock_constraint": unlock_constraint,
                "is_switchable": bool(options_clean),
                "options": options_clean,
                "is_hide_connection": bool(rnode.get("isHideConnection")),
                "group": int(group_idx_1),
                "group_x": round(float(group_obj.get("x", 0.0)), 1),
                "group_y": round(float(group_obj.get("y", 0.0)), 1),
                "orbit": orbit,
                "orbit_index": orbit_idx,
                "icon": str(rnode.get("icon") or "").strip().lower(),
            }
            nodes[nid] = node_entry

            if asc_name:
                asc_adj.setdefault(asc_name, {})[nid] = set()
                if is_asc_start:
                    asc_start_node[asc_name] = nid
                    asc_start_node[asc_name.lower()] = nid
            else:
                main_adj[nid] = set()

            if is_start:
                for cname in classes_start:
                    c_str = str(cname)
                    class_start_node[c_str] = nid
                    class_start_node[c_str.lower()] = nid

        # Pass 2: Symmetrize connections, guard dangling IDs, exclude hidden & cross-boundary edges,
        # and compute exact PoB2 PassiveTree.lua circular arc centers for curved edges.
        edge_arcs: Dict[Tuple[int, int], List[float]] = {}
        for nid, node in nodes.items():
            if node["is_hide_connection"]:
                continue
            rnode = raw_nodes.get(str(nid))
            if not rnode:
                continue
            asc_u = node["asc"]
            for conn in rnode.get("connections") or []:
                if not isinstance(conn, dict) or "id" not in conn:
                    continue
                try:
                    vid = int(conn["id"])
                except (TypeError, ValueError):
                    continue
                other = nodes.get(vid)
                if other is None or vid == nid:
                    continue
                if other["is_hide_connection"]:
                    continue
                asc_v = other["asc"]
                # Separate main tree strictly from ascendancy subgraphs
                if asc_u != asc_v:
                    continue
                if not asc_u:
                    main_adj[nid].add(vid)
                    main_adj[vid].add(nid)
                else:
                    asc_adj[asc_u][nid].add(vid)
                    asc_adj[asc_u][vid].add(nid)

                ekey = (nid, vid) if nid < vid else (vid, nid)
                if ekey not in edge_arcs:
                    try:
                        c_orb = int(conn.get("orbit", 0))
                    except (TypeError, ValueError):
                        c_orb = 0
                    abs_orb = abs(c_orb)
                    if c_orb != 0 and abs_orb < len(orbit_radii) and orbit_radii[abs_orb] > 0:
                        r_arc = float(orbit_radii[abs_orb])
                        dx = float(other["x"]) - float(node["x"])
                        dy = float(other["y"]) - float(node["y"])
                        dist = math.hypot(dx, dy)
                        if 0.5 < dist < r_arc * 2.0:
                            perp = math.sqrt(max(0.0, r_arc * r_arc - (dist * dist) / 4.0)) * (1.0 if c_orb > 0 else -1.0)
                            cx = float(node["x"]) + dx * 0.5 + perp * (dy / dist)
                            cy = float(node["y"]) + dy * 0.5 - perp * (dx / dist)
                            if math.isfinite(cx) and math.isfinite(cy):
                                edge_arcs[ekey] = [round(cx, 1), round(cy, 1), round(r_arc, 1)]
                    elif (
                        c_orb == 0
                        and node["group"] == other["group"]
                        and node["orbit"] == other["orbit"]
                        and 0 < node["orbit"] < len(orbit_radii)
                    ):
                        r_arc = float(orbit_radii[node["orbit"]])
                        if r_arc > 0:
                            edge_arcs[ekey] = [float(node["group_x"]), float(node["group_y"]), round(r_arc, 1)]

        # Register switchable ascendancies (e.g., Abyssal Lich shares Lich subgraph & start node).
        for sw_asc, base_asc in SWITCHABLE_ASCENDANCY_BASE.items():
            if base_asc in asc_adj and sw_asc not in asc_adj:
                asc_adj[sw_asc] = asc_adj[base_asc]
            if base_asc in asc_start_node and sw_asc not in asc_start_node:
                asc_start_node[sw_asc] = asc_start_node[base_asc]
                asc_start_node[sw_asc.lower()] = asc_start_node[base_asc]

        # Extract official class & ascendancy metadata (including background centers).
        classes_meta: Dict[str, Dict[str, Any]] = {}
        ascendancies_meta: Dict[str, Dict[str, Any]] = {}
        asc_bg_centers: Dict[str, Dict[str, float]] = {}
        for cls_obj in raw.get("classes") or []:
            cname = str(cls_obj.get("name") or "")
            if not cname:
                continue
            asc_names: List[str] = []
            for a_obj in cls_obj.get("ascendancies") or []:
                aname = str(a_obj.get("name") or "")
                if not aname:
                    continue
                asc_names.append(aname)
                bg = a_obj.get("background") or {}
                if isinstance(bg, dict) and "x" in bg and "y" in bg:
                    # PoE 2 tree.json stores background.width=1500 at 0.5x image scale (~1500 world radius = 3000 diameter)
                    bg_w = float(bg.get("width") or 1500.0)
                    asc_bg_centers[aname] = {
                        "x": round(float(bg["x"]), 1),
                        "y": round(float(bg["y"]), 1),
                        "r": round(max(1500.0, bg_w), 1),
                        "cls": cname,
                    }
                ascendancies_meta[aname] = {
                    "name": aname,
                    "class_name": cname,
                    "internal_id": str(a_obj.get("internalId") or ""),
                    "start_node_id": asc_start_node.get(aname),
                }
            classes_meta[cname] = {
                "name": cname,
                "integer_id": int(cls_obj.get("integerId", 0)),
                "start_node_id": class_start_node.get(cname),
                "ascendancies": asc_names,
            }

        self.nodes = nodes
        self.main_adj = main_adj
        self.asc_adj = asc_adj
        self._edge_arcs = edge_arcs
        self.class_start_node = class_start_node
        self.asc_start_node = asc_start_node
        self.classes_meta = classes_meta
        self.ascendancies_meta = ascendancies_meta
        self._compute_bounds_and_asc_centers(asc_bg_centers)

    # ------------------------------------------------------------------
    # 2. Deterministic Bundled Fallback Tree (No PoB2 Required)
    # ------------------------------------------------------------------

    def _build_bundled_fallback(self) -> None:
        """
        Build a self-contained, 100%-connected compact PoE 2 passive tree (~240 nodes)
        covering all 6 class start sectors, all 10 classes + major ascendancies,
        and flagship notables so tests & UI work identically without local PoB2.
        """
        self.source = "bundled_fallback"
        self.tree_version = "fallback_1_0"
        self.tree_json_path = None
        self.orbit_radii = list(DEFAULT_ORBIT_RADII)

        nodes: Dict[int, Dict[str, Any]] = {}
        main_adj: Dict[int, Set[int]] = {}
        asc_adj: Dict[str, Dict[int, Set[int]]] = {}
        class_start_node: Dict[str, int] = {}
        asc_start_node: Dict[str, int] = {}

        def add_main_node(
            nid: int,
            x: float,
            y: float,
            name: str,
            ntype: str = "small",
            stats: Optional[List[str]] = None,
            classes_start: Optional[List[str]] = None,
            unlock_constraint: Optional[Dict[str, Any]] = None,
            options: Optional[Dict[str, Dict[str, Any]]] = None,
        ) -> int:
            nodes[nid] = {
                "id": nid,
                "x": round(float(x), 1),
                "y": round(float(y), 1),
                "name": name,
                "type": ntype,
                "asc": "",
                "stats": list(stats or []),
                "is_start": bool(classes_start),
                "classes_start": list(classes_start or []),
                "unlock_constraint": unlock_constraint,
                "is_switchable": bool(options),
                "options": dict(options or {}),
                "is_hide_connection": False,
                "group": 0,
                "orbit": 0,
                "orbit_index": 0,
            }
            main_adj.setdefault(nid, set())
            if classes_start:
                for cname in classes_start:
                    class_start_node[cname] = nid
                    class_start_node[cname.lower()] = nid
            return nid

        def link_main(u: int, v: int) -> None:
            if u == v or u not in main_adj or v not in main_adj:
                return
            main_adj[u].add(v)
            main_adj[v].add(u)

        # 6 Official PoE 2 Class Start Hubs arranged on inner ring (radius 1500)
        start_specs = [
            (54447, -90.0, "WITCH", ["Witch", "Sorceress"]),
            (44683, -30.0, "SIX", ["Shadow", "Monk"]),
            (50459, 30.0, "RANGER", ["Ranger", "Huntress"]),
            (50986, 90.0, "DUELIST", ["Duelist", "Mercenary"]),
            (47175, 150.0, "MARAUDER", ["Marauder", "Warrior"]),
            (61525, 210.0, "TEMPLAR", ["Templar", "Druid"]),
        ]

        # Sector ring hubs (6 sectors x 3 concentric rings so EVERY class reaches EVERY sector
        # WITHOUT ever stepping through another class start node!)
        sector_ring_nodes: List[List[int]] = [[], [], []]
        next_id = 70000
        for s_idx, (start_id, deg, label, cls_list) in enumerate(start_specs):
            rad = math.radians(deg)
            sx = math.cos(rad) * 1500.0
            sy = math.sin(rad) * 1500.0
            add_main_node(start_id, sx, sy, label, "start", [], classes_start=cls_list)

            prev = start_id
            for r_idx, dist in enumerate((2300.0, 3500.0, 5000.0)):
                nid = next_id
                next_id += 1
                rx = math.cos(rad) * dist
                ry = math.sin(rad) * dist
                add_main_node(nid, rx, ry, f"Highway {label.title()} {r_idx + 1}", "small", ["+5 to all Attributes"])
                link_main(prev, nid)
                sector_ring_nodes[r_idx].append(nid)
                prev = nid

        # Connect concentric rings between adjacent sectors (with midpoint travel nodes)
        for r_idx, ring in enumerate(sector_ring_nodes):
            dist = (2300.0, 3500.0, 5000.0)[r_idx]
            for s_idx in range(6):
                u = ring[s_idx]
                v = ring[(s_idx + 1) % 6]
                mid_deg = start_specs[s_idx][1] + 30.0
                mid_rad = math.radians(mid_deg)
                mid_id = next_id
                next_id += 1
                add_main_node(
                    mid_id,
                    math.cos(mid_rad) * dist,
                    math.sin(mid_rad) * dist,
                    f"Junction {r_idx + 1}-{s_idx + 1}",
                    "small",
                    ["+5 to Strength, Dexterity and Intelligence"],
                )
                link_main(u, mid_id)
                link_main(mid_id, v)

        # Curated real PoE 2 notables & keystones anchored to each class sector
        sector_notables: Dict[int, List[Tuple[int, str, str, List[str], Optional[Dict[str, Any]]]]] = {
            # Sector 5: Druid / Templar (index 5, deg 210)
            5: [
                (18465, "Cruel Fate", "notable", ["15% increased Damage"], {"Druid": {"name": "Primal Spirit", "stats": ["20% increased Elemental Damage while Shapeshifted", "+10 to Maximum Rage"]}}),
                (6898, "Relentless Vindicator", "notable", ["10% increased Damage"], {"Druid": {"name": "Guardian of the Wilds", "stats": ["Gain 5% of Damage as Extra Damage of a random Element", "10% increased Damage"]}}),
                (28950, "Devoted Protector", "notable", ["15% increased Armour"], {"Druid": {"name": "Bastion of the Forest", "stats": ["15% increased Armour", "+15% of Armour also applies to Elemental Damage"]}}),
                (71001, "Furious Slam", "notable", ["25% increased Melee Area Damage", "+5 to Maximum Rage"], None),
                (71002, "Roaring Flames", "notable", ["30% increased Fire Damage", "15% increased Ignite Magnitude"], None),
                (71003, "Wildfire Surge", "notable", ["24% increased Elemental Damage", "10% increased Cast Speed"], None),
                (71004, "Primal Instinct", "notable", ["20% increased Damage while Shapeshifted", "8% increased Skill Speed while Shapeshifted"], None),
                (71005, "Raging Tempest", "notable", ["+10 to Maximum Rage", "Gain 1 Rage on Hit"], None),
                (71006, "Molten Heart", "notable", ["25% increased Fire Damage", "+15% to Fire Resistance", "6% increased maximum Life"], None),
                (71007, "Searing Focus", "notable", ["30% increased Critical Hit Chance for Spells", "20% increased Critical Damage Bonus"], None),
                (71008, "Ancient Resonance", "notable", ["20% increased Spell Damage", "15% increased Mana Regeneration Rate"], None),
                (71009, "Heart of the Wyvern", "notable", ["28% increased Elemental Damage while Shapeshifted", "15% increased Area of Effect"], None),
                (71010, "Ursine Might", "notable", ["30% increased Slam Damage", "20% increased Armour", "20% increased Stun Buildup"], None),
                (71011, "Avatar of Fire", "keystone", ["75% of Damage Converted to Fire Damage", "Deal no Non-Fire Damage"], None),
                (71012, "Jewel Socket (Druid)", "jewel", [], None),
                (479, "Hidden Forms", "notable", ["Gain 8% of Damage as Extra Damage of a random Element while Shapeshifted"], None),
            ],
            # Sector 0: Witch / Sorceress (deg -90)
            0: [
                (72001, "Raw Power", "notable", ["20% increased Spell Damage", "+10 to Intelligence"], None),
                (72002, "Pure Energy", "notable", ["25% increased maximum Energy Shield", "15% faster start of Energy Shield Recharge"], None),
                (72003, "Lightning Quick", "notable", ["25% increased Lightning Damage", "8% increased Cast Speed"], None),
                (72004, "Stormcharged", "notable", ["30% increased Critical Hit Chance", "25% increased Elemental Damage if you have Crit Recently"], None),
                (72005, "Mana Blessing", "notable", ["20% increased maximum Mana", "20% increased Mana Regeneration Rate"], None),
                (72006, "Glacial Wave", "notable", ["25% increased Cold Damage", "20% increased Freeze Buildup"], None),
                (72007, "Cremation Mastery", "notable", ["30% increased Fire Damage", "20% increased Minion Damage"], None),
                (72008, "Mind Over Matter", "keystone", ["100% of Damage is taken from Mana before Life"], None),
                (72009, "Eldritch Battery", "keystone", ["Converts all Energy Shield to Mana"], None),
                (72010, "Jewel Socket (Witch)", "jewel", [], None),
            ],
            # Sector 1: Shadow / Monk (deg -30)
            1: [
                (73001, "Lethal Assault", "notable", ["25% increased Critical Hit Chance", "20% increased Critical Damage Bonus"], None),
                (73002, "Venomous Blade", "notable", ["30% increased Poison Magnitude", "20% increased Chaos Damage"], None),
                (73003, "Flowing Ice", "notable", ["25% increased Cold Attack Damage", "10% increased Attack Speed"], None),
                (73004, "Shadow Dance", "notable", ["25% increased Evasion Rating", "20% increased Energy Shield"], None),
                (73005, "Heartstopper", "notable", ["35% increased Critical Damage Bonus", "10% increased Skill Speed"], None),
                (73006, "Ambush Precision", "notable", ["30% increased Damage against Enemies on Full Life", "20% increased Trap Damage"], None),
                (73007, "Chaos Inoculation", "keystone", ["Maximum Life becomes 1", "Immune to Chaos Damage"], None),
                (73008, "Jewel Socket (Shadow)", "jewel", [], None),
            ],
            # Sector 2: Ranger / Huntress (deg 30)
            2: [
                (74001, "Eagle Eye", "notable", ["25% increased Projectile Damage", "15% increased Accuracy Rating"], None),
                (74002, "Wind Ward", "notable", ["25% increased Evasion Rating", "5% increased Movement Speed"], None),
                (74003, "Voltaic Arrow", "notable", ["30% increased Lightning Attack Damage", "20% increased Shock Chance"], None),
                (74004, "Spear Mastery", "notable", ["30% increased Spear Damage", "25% increased Critical Hit Chance with Spears"], None),
                (74005, "Frenzy Surge", "notable", ["+1 to Maximum Frenzy Charges", "10% increased Attack Speed"], None),
                (74006, "Acrobatics", "keystone", ["Can Evade All Hits", "70% less Evasion Rating"], None),
                (74007, "Jewel Socket (Ranger)", "jewel", [], None),
            ],
            # Sector 3: Duelist / Mercenary (deg 90)
            3: [
                (75001, "Polymathy", "notable", ["10% increased Attributes", "15% increased Attack Damage"], None),
                (75002, "Crossbow Barrage", "notable", ["25% increased Projectile Damage", "15% increased Reload Speed"], None),
                (75003, "Iron Reflexes", "keystone", ["Converts all Evasion Rating to Armour"], None),
                (75004, "Battle Hardened", "notable", ["25% increased Armour and Evasion", "+20 to Strength and Dexterity"], None),
                (75005, "Stat Master", "notable", ["+25 to Strength, Dexterity and Intelligence"], None),
                (75006, "Jewel Socket (Mercenary)", "jewel", [], None),
            ],
            # Sector 4: Marauder / Warrior (deg 150)
            4: [
                (76001, "Crushing Blows", "notable", ["30% increased Slam Damage", "25% increased Stun Buildup"], None),
                (76002, "Titan's Grip", "notable", ["25% increased Area of Effect", "20% increased Two-Handed Melee Damage"], None),
                (76003, "Juggernaut Plate", "notable", ["30% increased Armour", "+1% to Maximum Fire Resistance"], None),
                (76004, "Giant's Blood", "keystone", ["You can wield Two-Handed Axes, Maces and Swords in one hand"], None),
                (76005, "Resolute Technique", "keystone", ["Your hits can't be Evaded", "Never deal Critical Hits"], None),
                (76006, "Jewel Socket (Warrior)", "jewel", [], None),
            ],
        }

        for s_idx, entries in sector_notables.items():
            base_deg = start_specs[s_idx][1]
            for i, (nid, name, ntype, stats, opts) in enumerate(entries):
                ring_idx = min(2, i // 4)
                anchor = sector_ring_nodes[ring_idx][s_idx]
                offset_deg = base_deg + ((i % 4) - 1.5) * 11.0
                rad = math.radians(offset_deg)
                dist = (2750.0, 4150.0, 5650.0)[ring_idx]
                # Small connector node between ring hub and notable
                travel_id = next_id
                next_id += 1
                tx = math.cos(rad) * (dist - 320.0)
                ty = math.sin(rad) * (dist - 320.0)
                add_main_node(travel_id, tx, ty, f"Path to {name}", "small", ["8% increased Damage"])
                link_main(anchor, travel_id)

                uc = {"ascendancy": "Oracle", "nodes": [ORACLE_UNSEEN_PATH_NODE_ID]} if nid == 479 else None
                add_main_node(
                    nid,
                    math.cos(rad) * dist,
                    math.sin(rad) * dist,
                    name,
                    ntype,
                    stats,
                    unlock_constraint=uc,
                    options=opts,
                )
                link_main(travel_id, nid)

        # Ascendancy Wheels (outer perimeter, exact official start IDs and key notables)
        asc_specs: List[Tuple[str, str, int, float, List[Tuple[int, str, List[str]]]]] = [
            ("Druid", "Shaman", 35535, 200.0, [
                (80101, "Furious Wellspring", ["Rage does not inherently decay", "Gain 1 Rage per second"]),
                (80102, "Druidic Champion", ["1% more Spell Damage per 2 Rage"]),
                (80103, "Turning of the Seasons", ["Gain 10% of Damage as Extra Elemental Damage"]),
                (80104, "Bringer of the Apocalypse", ["Grants Skill: Apocalypse"]),
                (80105, "Reactive Growth", ["10% less Elemental Damage taken while Shapeshifted"]),
                (80106, "Avatar of Evolution", ["20% of Physical Damage taken as Elemental Damage"]),
                (80107, "Sacred Flow", ["+40 to Spirit while you have no Charm active"]),
                (80108, "Wisdom of the Maji", ["Bonded Runes grant additional bonuses"]),
            ]),
            ("Druid", "Oracle", 42761, 222.0, [
                (80201, "Forced Outcome", ["Your Critical Hits are Inevitable"]),
                (ORACLE_UNSEEN_PATH_NODE_ID, "The Unseen Path", ["Reveals hidden Oracle Passive Skills on the Passive Tree"]),
                (80203, "Converging Paths", ["Grants Skill: Moment of Vulnerability"]),
                (80204, "Fateful Vision", ["20% more Damage against Enemies affected by Foresight"]),
                (80205, "The Lesser Harm", ["Enemies' Damage with Hits is Unlucky"]),
                (80206, "Harmony Within", ["Take 15% of Damage from Mana before Life"]),
                (80207, "Entwined Realities", ["Allocate Passive Skills around Keystones without being connected"]),
                (80208, "Unnamed Heartwood", ["+1 to Maximum Totems"]),
            ]),
            ("Shadow", "Assassin", 5162, -40.0, [
                (80301, "Deadly Infusion", ["+1.5% to Critical Hit Chance per Power Charge"]),
                (80302, "Toxic Delivery", ["30% more Damage with Poison on Critical Hits"]),
                (80303, "Opportunistic", ["25% more Damage while near only one Rare or Unique Enemy"]),
                (80304, "Mistwalker", ["Gain Elusive on Critical Hit"]),
            ]),
            ("Shadow", "Infiltrator", 45406, -20.0, [
                (80401, "Hidden in Shadow", ["Grants Skill: Ambush"]),
                (80402, "Scapegoat", ["Grants Skill: Scapegoat"]),
                (80403, "Subtle Execution", ["25% more Damage with Traps and Mines"]),
                (80404, "Smoke Veil", ["20% more Evasion Rating"]),
            ]),
            ("Sorceress", "Stormweaver", 40721, -100.0, [
                (80501, "Constant Gale", ["You have Arcane Surge"]),
                (80502, "Force of Will", ["1% increased Effect of Arcane Surge per 15 maximum Mana"]),
                (80503, "Strike Twice", ["You can inflict an additional Shock on Enemies"]),
                (80504, "Shaper of Storms", ["All Damage with Hits Contributes to Shock Chance"]),
            ]),
            ("Sorceress", "Chronomancer", 22147, -80.0, [
                (80601, "Time Freeze", ["Grants Skill: Time Freeze"]),
                (80602, "Now and Again", ["33% chance for Skills to not consume a Cooldown"]),
                (80603, "Footprints in the Sand", ["Grants Skill: Temporal Rift"]),
                (80604, "Apex of the Moment", ["Enemies in your Presence are Slowed by 20%"]),
            ]),
            ("Ranger", "Deadeye", 46990, 20.0, [
                (80701, "Gathering Winds", ["Gain Tailwind on Skill use"]),
                (80702, "Endless Munitions", ["Skills fire an additional Projectile"]),
                (80703, "Bullseye", ["Apply Critical Weakness when Consuming a Mark"]),
                (80704, "Avidity", ["50% chance to gain an additional Frenzy Charge"]),
            ]),
            ("Ranger", "Pathfinder", 1583, 40.0, [
                (80801, "Running Assault", ["40% less Movement Speed Penalty while using Skills"]),
                (80802, "Overwhelming Toxicity", ["Double the number of Poisons on targets"]),
                (80803, "Relentless Pursuit", ["Your speed is unaffected by Slows"]),
                (80804, "Enduring Elixirs", ["Life Flask Effects are not removed when Unreserved Life is Filled"]),
            ]),
            ("Warrior", "Titan", 32534, 140.0, [
                (80901, "Crushing Impacts", ["Your Hits are Crushing Blows"]),
                (80902, "Surprising Strength", ["40% more Damage against Heavy Stunned Enemies"]),
                (80903, "Hulking Form", ["50% increased Effect of Small Passive Skills"]),
                (80904, "Earthbreaker", ["20% chance for Slam Skills to cause Aftershocks"]),
            ]),
            ("Witch", "Infernalist", 32699, -120.0, [
                (81001, "Demonic Possession", ["Grants Skill: Demon Form"]),
                (81002, "Mastered Darkness", ["Demonflame has no maximum"]),
                (81003, "Loyal Hellhound", ["Grants Skill: Summon Infernal Hound"]),
                (81004, "Altered Flesh", ["20% of Cold and Lightning Damage taken as Fire Damage"]),
                (81005, "Pyromantic Pact", ["Gain 5% of Damage as Extra Fire Damage"]),
            ]),
            ("Monk", "Invoker", 9994, -5.0, [
                (81101, "I am the Blizzard...", ["Gain 10% of Damage as Extra Cold Damage"]),
                (81102, "Sunder my Enemies...", ["Critical Hits ignore Non-Negative Elemental Resistances"]),
                (81103, "Lead me through Grace...", ["Gain Spirit from Body Armour Evasion and Energy Shield"]),
                (81104, "...and Protect me from Harm", ["Evasion Rating also grants Physical Damage Reduction"]),
            ]),
            ("Huntress", "Amazon", 41736, 55.0, [
                (81201, "Critical Strike", ["Excess Accuracy Rating grants Critical Hit Chance"]),
                (81202, "Predatory Instinct", ["Reveal Weaknesses on Rare and Unique Enemies"]),
                (81203, "Elemental Infusion", ["Consuming Charges Infuses Projectiles with Elemental Damage"]),
                (81204, "Mystic Harvest", ["Elemental Damage Leeches Life"]),
            ]),
            ("Mercenary", "Gemling Legionnaire", 55536, 90.0, [
                (81301, "Enhanced Effectiveness", ["Inherent bonuses from Intelligence, Strength and Dexterity are Doubled"]),
                (81302, "Adaptive Capability", ["Attribute Requirements of Gems can be satisfied by your highest Attribute"]),
                (81303, "Crystalline Potential", ["+14% to Quality of all Skills"]),
                (81304, "Gem Studded", ["+1 to Level of all Skill Gems"]),
            ]),
        ]

        classes_meta: Dict[str, Dict[str, Any]] = {}
        ascendancies_meta: Dict[str, Dict[str, Any]] = {}

        for cls_name, asc_name, a_start_id, deg, notables in asc_specs:
            rad = math.radians(deg)
            cx = math.cos(rad) * 8400.0
            cy = math.sin(rad) * 8400.0
            g = asc_adj.setdefault(asc_name, {})
            nodes[a_start_id] = {
                "id": a_start_id,
                "x": round(cx, 1),
                "y": round(cy, 1),
                "name": asc_name,
                "type": "asc_start",
                "asc": asc_name,
                "stats": [],
                "is_start": False,
                "classes_start": [],
                "unlock_constraint": None,
                "is_switchable": False,
                "options": {},
                "is_hide_connection": False,
                "group": 0,
                "orbit": 0,
                "orbit_index": 0,
            }
            g[a_start_id] = set()
            asc_start_node[asc_name] = a_start_id
            asc_start_node[asc_name.lower()] = a_start_id

            n_count = max(1, len(notables))
            for idx, (nid, nname, nstats) in enumerate(notables):
                theta = (2.0 * math.pi * idx) / n_count
                sm_id = next_id
                next_id += 1
                sx = cx + math.cos(theta) * 320.0
                sy = cy + math.sin(theta) * 320.0
                nodes[sm_id] = {
                    "id": sm_id,
                    "x": round(sx, 1),
                    "y": round(sy, 1),
                    "name": f"{asc_name} Minor",
                    "type": "small",
                    "asc": asc_name,
                    "stats": ["5% increased Damage"],
                    "is_start": False,
                    "classes_start": [],
                    "unlock_constraint": None,
                    "is_switchable": False,
                    "options": {},
                    "is_hide_connection": False,
                    "group": 0,
                    "orbit": 0,
                    "orbit_index": 0,
                }
                g[sm_id] = set()
                g[a_start_id].add(sm_id)
                g[sm_id].add(a_start_id)

                nx = cx + math.cos(theta) * 680.0
                ny = cy + math.sin(theta) * 680.0
                nodes[nid] = {
                    "id": nid,
                    "x": round(nx, 1),
                    "y": round(ny, 1),
                    "name": nname,
                    "type": "notable",
                    "asc": asc_name,
                    "stats": list(nstats),
                    "is_start": False,
                    "classes_start": [],
                    "unlock_constraint": None,
                    "is_switchable": False,
                    "options": {},
                    "is_hide_connection": False,
                    "group": 0,
                    "orbit": 0,
                    "orbit_index": 0,
                }
                g[nid] = set()
                g[sm_id].add(nid)
                g[nid].add(sm_id)

            ascendancies_meta[asc_name] = {
                "name": asc_name,
                "class_name": cls_name,
                "internal_id": CLASS_ASC_INTERNAL_IDS.get(cls_name, {}).get(asc_name, ""),
                "start_node_id": a_start_id,
            }

        for cname, (cid, asc_map) in CLASS_TO_POB_IDS.items():
            classes_meta[cname] = {
                "name": cname,
                "integer_id": cid,
                "start_node_id": class_start_node.get(cname),
                "ascendancies": list(asc_map.keys()),
            }

        self.nodes = nodes
        self.main_adj = main_adj
        self.asc_adj = asc_adj
        self.class_start_node = class_start_node
        self.asc_start_node = asc_start_node
        self.classes_meta = classes_meta
        self.ascendancies_meta = ascendancies_meta
        self._compute_bounds_and_asc_centers({})

    def _compute_bounds_and_asc_centers(self, bg_centers: Dict[str, Dict[str, float]]) -> None:
        if not self.nodes:
            return
        xs = [n["x"] for n in self.nodes.values()]
        ys = [n["y"] for n in self.nodes.values()]
        self.bounds = {
            "min_x": round(min(xs), 1),
            "max_x": round(max(xs), 1),
            "min_y": round(min(ys), 1),
            "max_y": round(max(ys), 1),
        }

        centers: Dict[str, Dict[str, float]] = {}
        for asc_name, g in self.asc_adj.items():
            if asc_name in bg_centers:
                centers[asc_name] = bg_centers[asc_name]
                continue
            if g:
                ax = sum(self.nodes[nid]["x"] for nid in g if nid in self.nodes) / max(1, len(g))
                ay = sum(self.nodes[nid]["y"] for nid in g if nid in self.nodes) / max(1, len(g))
                centers[asc_name] = {"x": round(ax, 1), "y": round(ay, 1)}
        self.asc_centers = centers

    def _build_indices(self) -> None:
        self._all_class_start_ids = {
            nid for nid, node in self.nodes.items() if node.get("is_start")
        }
        name_main: Dict[str, List[int]] = {}
        name_asc: Dict[str, Dict[str, List[int]]] = {}

        for nid, node in self.nodes.items():
            asc = node["asc"]
            base_key = _normalize_text(node["name"])
            if asc:
                bucket = name_asc.setdefault(asc.lower(), {})
                bucket.setdefault(base_key, []).append(nid)
                for opt_key, opt_val in (node.get("options") or {}).items():
                    opt_asc = (opt_val.get("asc") or opt_key or asc).lower()
                    opt_name = _normalize_text(opt_val.get("name") or node["name"])
                    name_asc.setdefault(opt_asc, {}).setdefault(opt_name, []).append(nid)
            else:
                name_main.setdefault(base_key, []).append(nid)
                for opt_val in (node.get("options") or {}).values():
                    opt_name = _normalize_text(opt_val.get("name") or "")
                    if opt_name and opt_name != base_key:
                        name_main.setdefault(opt_name, []).append(nid)

        self._name_index_main = name_main
        self._name_index_asc = name_asc
        self._dist_cache.clear()
        self._compact_payload_cache = None
        self._compact_json_bytes_cache = None

    # ------------------------------------------------------------------
    # 3. Switchable Node Resolution & Distance Cache
    # ------------------------------------------------------------------

    def resolve_node_for_class(
        self,
        node_id: int,
        class_name: Optional[str] = None,
        ascendancy_name: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """Return node metadata with `isSwitchable` options resolved for class/ascendancy."""
        node = self.nodes.get(int(node_id))
        if node is None:
            return None
        options = node.get("options") or {}
        if not options:
            return dict(node)

        resolved = dict(node)
        for key in (ascendancy_name, class_name):
            if not key:
                continue
            canon = _canonical_asc_name(key) if key == ascendancy_name else _canonical_class_name(key)
            for probe in (key, canon):
                if probe in options:
                    opt = options[probe]
                    if opt.get("name"):
                        resolved["name"] = opt["name"]
                    if opt.get("stats"):
                        resolved["stats"] = list(opt["stats"])
                    return resolved
            low = key.lower()
            for opt_k, opt in options.items():
                if opt_k.lower() == low:
                    if opt.get("name"):
                        resolved["name"] = opt["name"]
                    if opt.get("stats"):
                        resolved["stats"] = list(opt["stats"])
                    return resolved
        return resolved

    def _get_distances_from(self, root_id: int) -> Dict[int, int]:
        cached = self._dist_cache.get(root_id)
        if cached is not None:
            return cached
        if root_id not in self.main_adj:
            return {}
        other_starts = self._all_class_start_ids - {root_id}
        dist: Dict[int, int] = {root_id: 0}
        q: deque[int] = deque([root_id])
        while q:
            u = q.popleft()
            du = dist[u]
            for v in self.main_adj.get(u, ()):
                if v in dist or v in other_starts:
                    continue
                dist[v] = du + 1
                q.append(v)
        self._dist_cache[root_id] = dist
        return dist

    def _get_asc_graph(self, ascendancy_name: Optional[str]) -> Tuple[str, Dict[int, Set[int]], Optional[int]]:
        if not ascendancy_name:
            return "", {}, None
        canon = _canonical_asc_name(ascendancy_name)
        if canon in self.asc_adj:
            return canon, self.asc_adj[canon], self.asc_start_node.get(canon)
        low = ascendancy_name.strip().lower()
        for k, g in self.asc_adj.items():
            if k.lower() == low:
                return k, g, self.asc_start_node.get(k)
        return canon, {}, self.asc_start_node.get(low)

    def get_class_start_id(self, class_name: str) -> Optional[int]:
        if not class_name:
            return None
        canon = _canonical_class_name(class_name)
        if canon in self.class_start_node:
            return self.class_start_node[canon]
        return self.class_start_node.get(_normalize_text(class_name))

    def get_ascendancy_start_id(self, ascendancy_name: str) -> Optional[int]:
        if not ascendancy_name:
            return None
        canon = _canonical_asc_name(ascendancy_name)
        if canon in self.asc_start_node:
            return self.asc_start_node[canon]
        return self.asc_start_node.get(_normalize_text(ascendancy_name))

    # ------------------------------------------------------------------
    # 4. Compact 60 FPS Canvas Payload
    # ------------------------------------------------------------------

    def get_compact_graph_payload(self, class_name: Optional[str] = None) -> Dict[str, Any]:
        """
        Return compact, cached payload for 60 FPS Canvas rendering (`< 1ms` warm).
        When `class_name` is provided (e.g. `"Druid"`), resolves class-specific
        `isSwitchable` node names & stats (e.g. 18465 -> `Primal Spirit`).
        Matches `ARCHITECTURE.md` Section 3.1 & Section 4 Endpoint #5 verbatim.
        """
        with self._lock:
            base = self._compact_payload_cache
            if base is None:
                compact_nodes: List[List[Any]] = []
                icon_table: List[str] = []
                icon_to_idx: Dict[str, int] = {}
                node_icons: List[int] = []
                valid_ids: Set[int] = set()
                for nid in sorted(self.nodes.keys()):
                    node = self.nodes[nid]
                    x = float(node["x"])
                    y = float(node["y"])
                    if not (math.isfinite(x) and math.isfinite(y)):
                        continue
                    valid_ids.add(nid)
                    tcode = TYPE_TO_CODE.get(node["type"], 0)
                    compact_nodes.append([
                        nid,
                        x,
                        y,
                        node["name"],
                        tcode,
                        node["asc"],
                        node["stats"],
                    ])
                    ic_str = str(node.get("icon") or "")
                    if ic_str:
                        ic_idx = icon_to_idx.get(ic_str)
                        if ic_idx is None:
                            ic_idx = len(icon_table)
                            icon_to_idx[ic_str] = ic_idx
                            icon_table.append(ic_str)
                        node_icons.append(ic_idx)
                    else:
                        node_icons.append(-1)

                edge_set: Set[Tuple[int, int]] = set()
                for u, nbrs in self.main_adj.items():
                    if u not in valid_ids:
                        continue
                    for v in nbrs:
                        if v in valid_ids and u != v:
                            edge_set.add((u, v) if u < v else (v, u))

                for g in self.asc_adj.values():
                    for u, nbrs in g.items():
                        if u not in valid_ids:
                            continue
                        for v in nbrs:
                            if v in valid_ids and u != v:
                                edge_set.add((u, v) if u < v else (v, u))

                sorted_edges = sorted(edge_set)
                compact_edges = [[a, b] for a, b in sorted_edges]
                compact_edge_arcs: List[List[Any]] = []
                for e_idx, (a, b) in enumerate(sorted_edges):
                    arc = self._edge_arcs.get((a, b))
                    if arc is not None:
                        compact_edge_arcs.append([e_idx, arc[0], arc[1], arc[2]])

                class_starts_clean = {
                    cname: sid
                    for cname, sid in self.class_start_node.items()
                    if cname and cname[0].isupper()
                }
                asc_starts_clean = {
                    aname: sid
                    for aname, sid in self.asc_start_node.items()
                    if aname and aname[0].isupper()
                }

                base = {
                    "tree_version": self.tree_version,
                    "version": self.tree_version,
                    "source": self.source,
                    "bounds": dict(self.bounds),
                    "orbit_radii": list(self.orbit_radii),
                    "classes": dict(self.classes_meta),
                    "ascendancies": dict(self.ascendancies_meta),
                    "class_starts": class_starts_clean,
                    "asc_starts": asc_starts_clean,
                    "asc_centers": dict(self.asc_centers),
                    "nodes": compact_nodes,
                    "edges": compact_edges,
                    "icons": icon_table,
                    "node_icons": node_icons,
                    "edge_arcs": compact_edge_arcs,
                }
                self._compact_payload_cache = base

            if not class_name or not str(class_name).strip():
                return base

            resolved_nodes: List[List[Any]] = []
            for row in base["nodes"]:
                nid = row[0]
                raw_node = self.nodes.get(nid)
                if raw_node and raw_node.get("options"):
                    rnode = self.resolve_node_for_class(nid, class_name=class_name)
                    if rnode is not None:
                        resolved_nodes.append([
                            nid,
                            row[1],
                            row[2],
                            rnode["name"],
                            row[4],
                            row[5],
                            rnode["stats"],
                        ])
                        continue
                resolved_nodes.append(row)

            out = dict(base)
            out["nodes"] = resolved_nodes
            return out

    def get_canvas_graph(self) -> Dict[str, Any]:
        """Alias for `get_compact_graph_payload()`."""
        return self.get_compact_graph_payload()

    def get_compact_graph_json_bytes(self) -> bytes:
        """Pre-serialized UTF-8 JSON bytes for ultra-fast HTTP serving."""
        with self._lock:
            if self._compact_json_bytes_cache is None:
                payload = self.get_compact_graph_payload()
                self._compact_json_bytes_cache = json.dumps(
                    {"ok": True, **payload},
                    separators=(",", ":"),
                    ensure_ascii=False,
                ).encode("utf-8")
            return self._compact_json_bytes_cache

    # ------------------------------------------------------------------
    # 5. Smart Node Lookup (Exact, Switchable, Substring & Closest)
    # ------------------------------------------------------------------

    def find_node_id(
        self,
        name_or_id: Union[int, str],
        ascendancy: Optional[str] = None,
        prefer_near: Optional[int] = None,
        class_name: Optional[str] = None,
        allowed_fn: Optional[Callable[[int], bool]] = None,
    ) -> Optional[int]:
        """
        Resolve an integer ID, exact node name (case-insensitive, incl. switchable
        class/ascendancy names), or best substring/token match, preferring nodes
        closest to `prefer_near`.
        """
        if name_or_id is None:
            return None

        # 1. Direct integer or numeric string ID
        if isinstance(name_or_id, int) or (isinstance(name_or_id, str) and name_or_id.strip().isdigit()):
            nid = int(name_or_id)
            node = self.nodes.get(nid)
            if node is None:
                return None
            if ascendancy:
                canon_asc, asc_g, _ = self._get_asc_graph(ascendancy)
                if nid not in asc_g:
                    return None
            elif node["asc"]:
                return None
            if allowed_fn is not None and not allowed_fn(nid):
                return None
            return nid

        query = _normalize_text(str(name_or_id))
        if not query:
            return None

        def filter_allowed(cands: List[int]) -> List[int]:
            if allowed_fn is None:
                return cands
            return [c for c in cands if allowed_fn(c)]

        def rank_best(cands: List[int]) -> Optional[int]:
            cands = filter_allowed(_dedupe_preserve_order(cands))
            if not cands:
                return None
            if len(cands) == 1:
                return cands[0]

            dist_map = self._get_distances_from(prefer_near) if (prefer_near is not None and not ascendancy) else {}
            ref_node = self.nodes.get(prefer_near) if prefer_near is not None else None
            cls_low = _normalize_text(class_name or "")

            def score(nid: int) -> Tuple[int, int, float, int]:
                node = self.nodes[nid]
                # Prefer notable/keystone over small travel node
                type_prio = 0 if node["type"] in ("notable", "keystone") else (1 if node["type"] == "jewel" else 2)
                # Prefer direct class-switched match if class_name matches
                sw_prio = 0
                if cls_low and node.get("options"):
                    for ok, ov in node["options"].items():
                        if ok.lower() == cls_low and _normalize_text(ov.get("name", "")) == query:
                            sw_prio = -1
                            break
                gdist = dist_map.get(nid, 999999)
                euclid = 0.0
                if ref_node is not None:
                    euclid = math.hypot(node["x"] - ref_node["x"], node["y"] - ref_node["y"])
                return (sw_prio, type_prio, gdist if gdist < 999999 else euclid, nid)

            return min(cands, key=score)

        # Ascendancy scope lookup
        if ascendancy:
            canon_asc, asc_g, _ = self._get_asc_graph(ascendancy)
            asc_low = canon_asc.lower()
            bucket = self._name_index_asc.get(asc_low, {})
            if query in bucket:
                hit = rank_best([c for c in bucket[query] if c in asc_g])
                if hit is not None:
                    return hit

            # Partial / substring match within ascendancy
            partial: List[int] = []
            for nid in asc_g:
                res = self.resolve_node_for_class(nid, class_name=class_name, ascendancy_name=canon_asc) or self.nodes[nid]
                n_low = _normalize_text(res["name"])
                if query in n_low or n_low in query:
                    partial.append(nid)
            if partial:
                return rank_best(partial)

            # Token / stat fallback within ascendancy
            q_tokens = {t for t in re.split(r"[^a-z0-9]+", query) if len(t) >= 3}
            if q_tokens:
                scored_hits: List[Tuple[int, int]] = []
                for nid in asc_g:
                    node = self.nodes[nid]
                    if node["type"] == "asc_start":
                        continue
                    blob = _normalize_text(node["name"] + " " + " ".join(node["stats"]))
                    overlap = sum(1 for t in q_tokens if t in blob)
                    if overlap > 0:
                        scored_hits.append((-overlap, nid))
                if scored_hits:
                    scored_hits.sort()
                    top = [nid for neg, nid in scored_hits if neg == scored_hits[0][0]]
                    return rank_best(top)
            return None

        # Main tree scope lookup
        # 2. Exact name match (including switchable class names)
        if query in self._name_index_main:
            hit = rank_best(self._name_index_main[query])
            if hit is not None:
                return hit

        # 3. Substring match on main tree names (notables & keystones first)
        partial_notable: List[int] = []
        partial_other: List[int] = []
        for nid in self.main_adj:
            node = self.nodes[nid]
            if node["is_start"]:
                continue
            res = self.resolve_node_for_class(nid, class_name=class_name) if node["is_switchable"] else node
            names_to_check = [_normalize_text(node["name"])]
            if res and _normalize_text(res["name"]) != names_to_check[0]:
                names_to_check.append(_normalize_text(res["name"]))
            if any(query in nm for nm in names_to_check):
                if node["type"] in ("notable", "keystone"):
                    partial_notable.append(nid)
                else:
                    partial_other.append(nid)

        if partial_notable:
            hit = rank_best(partial_notable)
            if hit is not None:
                return hit
        if partial_other:
            hit = rank_best(partial_other)
            if hit is not None:
                return hit

        # 4. Graceful keyword/stat match for cross-version resilience (e.g., 0_5 vs 1_0 or fallback)
        q_tokens = {t for t in re.split(r"[^a-z0-9]+", query) if len(t) >= 3}
        if q_tokens:
            best_overlap = 0
            best_cands: List[int] = []
            for nid in self.main_adj:
                node = self.nodes[nid]
                if node["type"] not in ("notable", "keystone"):
                    continue
                if allowed_fn is not None and not allowed_fn(nid):
                    continue
                blob = _normalize_text(node["name"] + " " + " ".join(node["stats"]))
                overlap = sum(1 for t in q_tokens if t in blob)
                if overlap > best_overlap:
                    best_overlap = overlap
                    best_cands = [nid]
                elif overlap == best_overlap and overlap > 0:
                    best_cands.append(nid)
            if best_cands:
                return rank_best(best_cands)

        return None

    # ------------------------------------------------------------------
    # 6. Mathematical Connectivity Verification & Multi-Source Pathfinding
    # ------------------------------------------------------------------

    def verify_connectivity(
        self,
        node_ids: Iterable[int],
        root_id: int,
        ascendancy: Optional[str] = None,
    ) -> Tuple[bool, List[int]]:
        """
        Verify that `node_ids` induces a single connected component containing `root_id`.
        Returns `(is_connected, sorted_disconnected_ids)`.
        """
        node_set = {int(x) for x in node_ids}
        if not node_set:
            return True, []
        root_id = int(root_id)
        if root_id not in node_set:
            return False, sorted(node_set)

        if ascendancy:
            _, adj, _ = self._get_asc_graph(ascendancy)
        else:
            adj = self.main_adj

        if root_id not in adj:
            return False, sorted(node_set)

        visited: Set[int] = {root_id}
        q: deque[int] = deque([root_id])
        while q:
            u = q.popleft()
            for v in adj.get(u, ()):
                if v in node_set and v not in visited:
                    visited.add(v)
                    q.append(v)

        disconnected = sorted(node_set - visited)
        return (len(disconnected) == 0), disconnected

    def verify_connected(
        self,
        class_name: str,
        node_ids: Iterable[int],
        ascendancy_name: Optional[str] = None,
        asc_node_ids: Optional[Iterable[int]] = None,
    ) -> bool:
        """Convenience boolean QA verifier for both main tree and optional ascendancy."""
        start_id = self.get_class_start_id(class_name)
        if start_id is None:
            return False
        ok_main, _ = self.verify_connectivity(node_ids, start_id, ascendancy=None)
        if not ok_main:
            return False
        if asc_node_ids:
            asc_list = list(asc_node_ids)
            if asc_list:
                if not ascendancy_name:
                    return False
                asc_start = self.get_ascendancy_start_id(ascendancy_name)
                if asc_start is None:
                    return False
                ok_asc, _ = self.verify_connectivity(asc_list, asc_start, ascendancy=ascendancy_name)
                if not ok_asc:
                    return False
        return True

    def _is_main_node_permitted(
        self,
        nid: int,
        class_start_id: int,
        ascendancy_name: str,
        allocated_main: Set[int],
        allocated_asc: Set[int],
    ) -> bool:
        """
        Enforce strict PoE 2 traversal rules:
        - Never pass through another class's start node.
        - Never pass through `unlockConstraint` nodes unless unlocked
          (e.g., Oracle must have `5571` *The Unseen Path* allocated!).
        """
        if nid != class_start_id and nid in self._all_class_start_ids:
            return False
        node = self.nodes.get(nid)
        if node is None or node["asc"]:
            return False
        uc = node.get("unlock_constraint")
        if not uc:
            return True
        req_asc = uc.get("ascendancy")
        if req_asc and _normalize_text(str(req_asc)) != _normalize_text(ascendancy_name):
            return False
        req_nodes = uc.get("nodes") or []
        if req_nodes:
            unlocked = allocated_main | allocated_asc
            if not any(r in unlocked for r in req_nodes):
                return False
        return True

    def _shortest_path_from_frontier(
        self,
        adj: Dict[int, Set[int]],
        frontier: Set[int],
        target: int,
        allowed_fn: Optional[Callable[[int], bool]] = None,
        avoid_unwanted_keystones: bool = True,
    ) -> Optional[List[int]]:
        """
        Multi-source shortest-path search from `frontier` to `target`.
        Uses weighted Dijkstra (cost 1.0 normal, 6.0 non-target keystone) so paths
        remain minimal while avoiding accidental build-breaking keystone transits.
        """
        if target in frontier:
            return [target]
        if target not in adj:
            return None
        if allowed_fn is not None and not allowed_fn(target):
            return None

        dist: Dict[int, float] = {}
        parent: Dict[int, Optional[int]] = {}
        pq: List[Tuple[float, int]] = []

        for src in frontier:
            if src in adj:
                dist[src] = 0.0
                parent[src] = None
                heapq.heappush(pq, (0.0, src))

        while pq:
            d_u, u = heapq.heappop(pq)
            if d_u > dist.get(u, float("inf")):
                continue
            if u == target:
                path: List[int] = []
                cur: Optional[int] = target
                while cur is not None:
                    path.append(cur)
                    cur = parent.get(cur)
                path.reverse()
                return path

            for v in adj.get(u, ()):
                if v != target and allowed_fn is not None and not allowed_fn(v):
                    continue
                step_cost = 1.0
                if avoid_unwanted_keystones and v != target:
                    vnode = self.nodes.get(v)
                    if vnode and vnode["type"] == "keystone":
                        step_cost = 6.0
                nd = d_u + step_cost
                if nd < dist.get(v, float("inf")):
                    dist[v] = nd
                    parent[v] = u
                    heapq.heappush(pq, (nd, v))

        return None

    # ------------------------------------------------------------------
    # 7. 100%-Connected Milestone Path Solver
    # ------------------------------------------------------------------

    def build_connected_milestones(
        self,
        class_name: str,
        ascendancy_name: str,
        target_notables_by_stage: Union[Dict[int, Sequence[Union[int, str]]], Sequence[Dict[str, Any]]],
        ascendancy_targets_by_stage: Optional[Dict[int, Sequence[Union[int, str]]]] = None,
    ) -> Dict[str, Any]:
        """
        Greedily connect each stage's target notables & ascendancy notables to the
        growing connected frontier via shortest-path BFS/Dijkstra.

        Accepts either:
        - `target_notables_by_stage: dict[int, list[str|int]]` + optional `ascendancy_targets_by_stage`
          (exact `ARCHITECTURE.md` Section 3.1 contract), OR
        - `stages: list[{level, label_pt?, target_notables, target_asc_notables?, max_points?}]`.

        Post-conditions guaranteed before return:
        - Every milestone's `node_ids` is 100% connected to `class_start_id`.
        - Every milestone's `ascendancy_node_ids` (if non-empty) is 100% connected to `asc_start_id`.
        - Milestones are strictly monotonic supersets (`M[i] ⊆ M[i+1]`).
        """
        canon_class = _canonical_class_name(class_name)
        canon_asc, asc_graph, asc_start_id = self._get_asc_graph(ascendancy_name)
        class_start_id = self.get_class_start_id(canon_class)
        if class_start_id is None:
            raise ValueError(f"Unknown PoE 2 class: {class_name!r}")

        # Normalize stage inputs (dict or list of stage dicts)
        main_targets: Dict[int, List[Union[int, str]]] = {}
        asc_targets: Dict[int, List[Union[int, str]]] = {}
        max_points_by_stage: Dict[int, int] = {}

        if isinstance(target_notables_by_stage, dict):
            for lvl_k, tlist in target_notables_by_stage.items():
                main_targets[int(lvl_k)] = list(tlist or [])
            if ascendancy_targets_by_stage:
                for lvl_k, alist in ascendancy_targets_by_stage.items():
                    asc_targets[int(lvl_k)] = list(alist or [])
        else:
            for st in target_notables_by_stage:
                lvl = int(st["level"])
                main_targets[lvl] = list(st.get("target_notables") or [])
                asc_targets[lvl] = list(st.get("target_asc_notables") or [])
                if st.get("max_points") is not None:
                    max_points_by_stage[lvl] = int(st["max_points"])

        all_levels = sorted(set(MILESTONE_LEVELS) | set(main_targets.keys()) | set(asc_targets.keys()))

        allocated_main: Set[int] = {class_start_id}
        allocated_asc: Set[int] = set()
        milestones: Dict[int, Dict[str, Any]] = {}

        for lvl in all_levels:
            prev_main = set(allocated_main)
            prev_asc = set(allocated_asc)
            resolved_names: List[str] = []

            # Step A: Resolve & connect Ascendancy targets FIRST (so Oracle 5571 unlocks main-tree nodes).
            stage_asc_targets = asc_targets.get(lvl) or []
            if stage_asc_targets and asc_graph and asc_start_id is not None:
                for raw_t in stage_asc_targets:
                    tid = self.find_node_id(
                        raw_t,
                        ascendancy=canon_asc,
                        prefer_near=asc_start_id,
                        class_name=canon_class,
                    )
                    if tid is None or tid not in asc_graph:
                        continue
                    if not allocated_asc:
                        allocated_asc.add(asc_start_id)
                    path = self._shortest_path_from_frontier(
                        asc_graph,
                        allocated_asc,
                        tid,
                        allowed_fn=None,
                        avoid_unwanted_keystones=False,
                    )
                    if path:
                        candidate_asc = allocated_asc | set(path)
                        if (len(candidate_asc) - 1) <= MAX_ASCENDANCY_POINTS:
                            allocated_asc = candidate_asc
                            rnode = self.resolve_node_for_class(tid, class_name=canon_class, ascendancy_name=canon_asc)
                            if rnode:
                                resolved_names.append(rnode["name"])

                # For ascendancies with a 1-pt gateway notable (e.g. Blood Mage / Spirit Walker),
                # spend the final odd 8th point on an adjacent connected minor ascendancy node at Lvl 100.
                if lvl >= 100 and allocated_asc and (len(allocated_asc) - 1) < MAX_ASCENDANCY_POINTS:
                    while (len(allocated_asc) - 1) < MAX_ASCENDANCY_POINTS:
                        added_one = False
                        for u in sorted(allocated_asc):
                            for nb in sorted(asc_graph.get(u, ())):
                                if nb not in allocated_asc:
                                    allocated_asc.add(nb)
                                    added_one = True
                                    break
                            if added_one:
                                break
                        if not added_one:
                            break

            # Step B: Resolve & connect Main Tree targets greedily from current connected frontier.
            def allow_main(nid: int) -> bool:
                return self._is_main_node_permitted(
                    nid,
                    class_start_id=class_start_id,
                    ascendancy_name=canon_asc,
                    allocated_main=allocated_main,
                    allocated_asc=allocated_asc,
                )

            budget_cap = max_points_by_stage.get(lvl)
            for raw_t in main_targets.get(lvl) or []:
                if budget_cap is not None and (len(allocated_main) - 1) >= budget_cap:
                    break
                tid = self.find_node_id(
                    raw_t,
                    ascendancy=None,
                    prefer_near=class_start_id,
                    class_name=canon_class,
                    allowed_fn=allow_main,
                )
                if tid is None or tid not in self.main_adj:
                    continue
                if tid in allocated_main:
                    rnode = self.resolve_node_for_class(tid, class_name=canon_class)
                    if rnode:
                        resolved_names.append(rnode["name"])
                    continue
                path = self._shortest_path_from_frontier(
                    self.main_adj,
                    allocated_main,
                    tid,
                    allowed_fn=allow_main,
                    avoid_unwanted_keystones=True,
                )
                if path:
                    allocated_main.update(path)
                    rnode = self.resolve_node_for_class(tid, class_name=canon_class)
                    if rnode:
                        resolved_names.append(rnode["name"])

            # Step C: Strict mathematical connectivity certification before emitting stage.
            ok_main, bad_main = self.verify_connectivity(allocated_main, class_start_id, ascendancy=None)
            if not ok_main:
                raise RuntimeError(
                    f"Connectivity invariant violated at Lvl {lvl} for {canon_class}: disconnected={bad_main}"
                )
            if allocated_asc and asc_start_id is not None:
                ok_asc, bad_asc = self.verify_connectivity(allocated_asc, asc_start_id, ascendancy=canon_asc)
                if not ok_asc:
                    raise RuntimeError(
                        f"Ascendancy connectivity invariant violated at Lvl {lvl} for {canon_asc}: disconnected={bad_asc}"
                    )

            new_main = sorted(allocated_main - prev_main)
            new_asc = sorted(allocated_asc - prev_asc)
            milestones[lvl] = {
                "level": lvl,
                "node_ids": sorted(allocated_main),
                "new_node_ids": new_main,
                "ascendancy_node_ids": sorted(allocated_asc),
                "new_asc_node_ids": new_asc,
                "point_count": max(0, len(allocated_main) - 1),
                "asc_point_count": max(0, len(allocated_asc) - 1) if allocated_asc else 0,
                "resolved_notables": _dedupe_preserve_order(resolved_names),
            }

        return {
            "class_start_id": class_start_id,
            "asc_start_id": asc_start_id,
            "milestones": milestones,
        }

    # ------------------------------------------------------------------
    # 8. PoB2 XML Importer, Milestone Slicer, Diff Comparator & Exporter
    # ------------------------------------------------------------------

    def parse_pob2_xml(self, xml_path_or_text: str) -> Dict[str, Any]:
        """
        Parse a local Path of Building 2 `.xml` file path OR raw XML text.
        Raises `FileNotFoundError` for missing file paths or `ValueError` for invalid XML.
        """
        if not isinstance(xml_path_or_text, str) or not xml_path_or_text.strip():
            raise ValueError("Empty PoB2 XML path or content.")

        stripped = xml_path_or_text.lstrip("\ufeff \t\r\n")
        source_path: Optional[str] = None
        if stripped.startswith("<"):
            xml_text = stripped
            default_name = ""
        else:
            if not os.path.isfile(xml_path_or_text):
                raise FileNotFoundError(f"PoB2 XML file not found: {xml_path_or_text}")
            source_path = xml_path_or_text
            default_name = Path(xml_path_or_text).stem
            with open(xml_path_or_text, "r", encoding="utf-8", errors="replace") as fh:
                xml_text = fh.read().lstrip("\ufeff")

        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError as exc:
            raise ValueError(f"Malformed PoB2 XML: {exc}") from exc

        if root.tag not in ("PathOfBuilding2", "PathOfBuilding"):
            raise ValueError(f"Unexpected PoB XML root tag: <{root.tag}>")

        build_el = root.find("Build")
        class_name = ""
        ascendancy_name = ""
        level = 1
        stats: Dict[str, float] = {}

        if build_el is not None:
            class_name = _canonical_class_name(build_el.attrib.get("className", ""))
            ascendancy_name = _canonical_asc_name(build_el.attrib.get("ascendClassName", ""))
            try:
                level = max(1, min(100, int(float(build_el.attrib.get("level", "1")))))
            except (TypeError, ValueError):
                level = 1
            for ps in build_el.findall("PlayerStat"):
                sname = ps.attrib.get("stat", "")
                sval = ps.attrib.get("value", "")
                if sname:
                    try:
                        stats[sname] = round(float(sval), 2)
                    except (TypeError, ValueError):
                        pass

        # Parse active <Tree><Spec .../>
        tree_el = root.find("Tree")
        spec_el = None
        if tree_el is not None:
            specs = tree_el.findall("Spec")
            if specs:
                try:
                    active_idx = int(tree_el.attrib.get("activeSpec", "1")) - 1
                except (TypeError, ValueError):
                    active_idx = 0
                if 0 <= active_idx < len(specs):
                    spec_el = specs[active_idx]
                else:
                    spec_el = specs[0]

        tree_version = self.tree_version
        spec_title = ""
        all_ids: List[int] = []

        if spec_el is not None:
            tree_version = spec_el.attrib.get("treeVersion") or tree_version
            spec_title = (spec_el.attrib.get("title") or "").strip()
            # Fallback class/ascendancy resolution via integer IDs if Build attrs missing
            if not class_name and spec_el.attrib.get("classId"):
                try:
                    cid = int(spec_el.attrib["classId"])
                    class_name = _POB_ID_TO_CLASS.get(cid, "")
                    if not ascendancy_name and spec_el.attrib.get("ascendClassId"):
                        aid = int(spec_el.attrib["ascendClassId"])
                        ascendancy_name = _POB_ID_TO_ASC.get((cid, aid), "")
                except (TypeError, ValueError):
                    pass

            nodes_str = spec_el.attrib.get("nodes", "")
            seen_ids: Set[int] = set()
            for tok in nodes_str.split(","):
                tok = tok.strip()
                if not tok:
                    continue
                try:
                    nid = int(tok)
                except ValueError:
                    continue
                if nid not in seen_ids:
                    seen_ids.add(nid)
                    all_ids.append(nid)

        allocated_main_ids: List[int] = []
        allocated_asc_ids: List[int] = []
        inferred_asc = ascendancy_name

        for nid in all_ids:
            node = self.nodes.get(nid)
            if node is not None and node["asc"]:
                allocated_asc_ids.append(nid)
                if not inferred_asc:
                    inferred_asc = node["asc"]
            else:
                allocated_main_ids.append(nid)

        if not ascendancy_name and inferred_asc:
            ascendancy_name = _canonical_asc_name(inferred_asc)

        # Parse <Skills>
        skills: List[Dict[str, Any]] = []
        skills_el = root.find("Skills")
        if skills_el is not None:
            active_set_id = skills_el.attrib.get("activeSkillSet", "1")
            skill_sets = skills_el.findall("SkillSet")
            target_set = None
            for ss in skill_sets:
                if ss.attrib.get("id") == active_set_id:
                    target_set = ss
                    break
            if target_set is None and skill_sets:
                target_set = skill_sets[0]
            container = target_set if target_set is not None else skills_el
            for sk in container.findall("Skill"):
                if sk.attrib.get("enabled", "true").lower() == "false":
                    continue
                gems = [
                    (g.attrib.get("nameSpec") or g.attrib.get("skillId") or "").strip()
                    for g in sk.findall("Gem")
                    if g.attrib.get("enabled", "true").lower() != "false"
                ]
                gems = [g for g in gems if g]
                if not gems:
                    continue
                skills.append({
                    "label": (sk.attrib.get("label") or gems[0]).strip(),
                    "active_gem": gems[0],
                    "supports": gems[1:],
                    "gems": gems,
                    "slot": sk.attrib.get("slot", ""),
                })

        # Parse <Items>
        items_by_id: Dict[str, Dict[str, str]] = {}
        items_out: List[Dict[str, str]] = []
        items_el = root.find("Items")
        if items_el is not None:
            for it_el in items_el.findall("Item"):
                iid = it_el.attrib.get("id", "")
                raw_lines = [ln.strip() for ln in (it_el.text or "").splitlines() if ln.strip()]
                rarity = ""
                title = ""
                base_type = ""
                for ln in raw_lines:
                    if ln.startswith("Rarity:"):
                        rarity = ln.split(":", 1)[1].strip()
                    elif not title:
                        title = ln
                    elif not base_type:
                        base_type = ln
                        break
                items_by_id[iid] = {
                    "id": iid,
                    "rarity": rarity or "Rare",
                    "name": title or f"Item {iid}",
                    "base_type": base_type,
                }

            active_iset = items_el.attrib.get("activeItemSet", "1")
            item_sets = items_el.findall("ItemSet")
            chosen_iset = None
            for iset in item_sets:
                if iset.attrib.get("id") == active_iset:
                    chosen_iset = iset
                    break
            if chosen_iset is None and item_sets:
                chosen_iset = item_sets[0]

            slot_elements = chosen_iset.findall("Slot") if chosen_iset is not None else items_el.findall("Slot")
            for sl in slot_elements:
                sname = (sl.attrib.get("name") or "").strip()
                iid = sl.attrib.get("itemId", "0")
                if not sname or iid in ("", "0"):
                    continue
                meta = items_by_id.get(iid)
                if meta:
                    items_out.append({
                        "slot": sname,
                        "name": meta["name"],
                        "base_type": meta["base_type"],
                        "rarity": meta["rarity"],
                    })

        build_name = default_name or spec_title or f"{class_name or 'PoE2'} {ascendancy_name}".strip()

        return {
            "build_name": build_name,
            "name": build_name,
            "source_path": source_path,
            "class_name": class_name or "Druid",
            "ascendancy_name": ascendancy_name,
            "level": level,
            "tree_version": tree_version,
            "allocated_main_ids": sorted(allocated_main_ids),
            "allocated_asc_ids": sorted(allocated_asc_ids),
            "all_allocated_ids": sorted(all_ids),
            "main_node_ids": sorted(allocated_main_ids),
            "asc_node_ids": sorted(allocated_asc_ids),
            "stats": stats,
            "skills": skills,
            "items": items_out,
        }

    def slice_allocated_nodes_into_milestones(
        self,
        class_name: str,
        ascendancy_name: str,
        allocated_main_ids: Sequence[int],
        allocated_asc_ids: Sequence[int],
    ) -> Dict[str, Any]:
        """
        Slice an imported PoB2 character's allocated nodes into 6 progressive,
        100%-connected milestones (Lvl 15 / 30 / 50 / 70 / 85 / 100) via BFS
        outward from `class_start_id` (and `asc_start_id` for ascendancy).
        Every prefix of a BFS discovery order is mathematically connected!
        """
        canon_class = _canonical_class_name(class_name)
        canon_asc, asc_graph, asc_start_id = self._get_asc_graph(ascendancy_name)
        class_start_id = self.get_class_start_id(canon_class)
        if class_start_id is None:
            # Fallback to first valid start node in allocated_main_ids or Druid start
            for nid in allocated_main_ids:
                if nid in self._all_class_start_ids:
                    class_start_id = nid
                    break
            if class_start_id is None:
                class_start_id = 61525

        main_set = {int(x) for x in allocated_main_ids if int(x) in self.main_adj}
        main_set.add(class_start_id)

        # BFS outward from class_start_id strictly inside main_set
        bfs_main_order: List[int] = [class_start_id]
        visited_main: Set[int] = {class_start_id}
        q: deque[int] = deque([class_start_id])
        while q:
            u = q.popleft()
            for v in sorted(self.main_adj.get(u, ())):
                if v in main_set and v not in visited_main:
                    visited_main.add(v)
                    bfs_main_order.append(v)
                    q.append(v)

        # Same BFS outward from asc_start_id inside allocated_asc_ids
        bfs_asc_order: List[int] = []
        if asc_start_id is not None and asc_graph and allocated_asc_ids:
            asc_set = {int(x) for x in allocated_asc_ids if int(x) in asc_graph}
            if asc_set:
                asc_set.add(asc_start_id)
                bfs_asc_order = [asc_start_id]
                visited_asc: Set[int] = {asc_start_id}
                aq: deque[int] = deque([asc_start_id])
                while aq:
                    u = aq.popleft()
                    for v in sorted(asc_graph.get(u, ())):
                        if v in asc_set and v not in visited_asc:
                            visited_asc.add(v)
                            bfs_asc_order.append(v)
                            aq.append(v)

        total_main = len(bfs_main_order)
        main_ratios = {15: 0.16, 30: 0.34, 50: 0.54, 70: 0.74, 85: 0.90, 100: 1.00}
        # Ascendancy point caps (excluding start node): Lvl 15=0, 30=2, 50=4, 70=6, 85=8, 100=all
        asc_caps = {15: 0, 30: 3, 50: 5, 70: 7, 85: 9, 100: len(bfs_asc_order)}

        milestones: Dict[int, Dict[str, Any]] = {}
        prev_main: Set[int] = set()
        prev_asc: Set[int] = set()
        prev_count = 1

        for lvl in MILESTONE_LEVELS:
            if lvl == 100:
                count = total_main
            else:
                target_count = max(1, int(round(total_main * main_ratios[lvl])))
                count = max(prev_count, min(total_main, target_count))
            prev_count = count

            cur_main = set(bfs_main_order[:count])
            cap = asc_caps[lvl]
            cur_asc = set(bfs_asc_order[: min(len(bfs_asc_order), cap)]) if (cap > 0 and len(bfs_asc_order) > 1) else set()

            new_main = sorted(cur_main - prev_main)
            new_asc = sorted(cur_asc - prev_asc)

            notables_hit: List[str] = []
            for nid in new_main + new_asc:
                node = self.nodes.get(nid)
                if node and node["type"] in ("notable", "keystone"):
                    rnode = self.resolve_node_for_class(nid, class_name=canon_class, ascendancy_name=canon_asc)
                    notables_hit.append((rnode or node)["name"])

            milestones[lvl] = {
                "level": lvl,
                "node_ids": sorted(cur_main),
                "new_node_ids": new_main,
                "ascendancy_node_ids": sorted(cur_asc),
                "new_asc_node_ids": new_asc,
                "point_count": max(0, len(cur_main) - 1),
                "asc_point_count": max(0, len(cur_asc) - 1) if cur_asc else 0,
                "resolved_notables": _dedupe_preserve_order(notables_hit),
            }
            prev_main = cur_main
            prev_asc = cur_asc

        return {
            "class_start_id": class_start_id,
            "asc_start_id": asc_start_id,
            "milestones": milestones,
        }

    def diff_character_vs_guide(
        self,
        xml_path_or_text: str,
        guide_milestones: Dict[str, Any],
        target_level: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Compare a user's real PoB2 `.xml` against a guide's milestones.
        Returns matched, frontier-ordered next recommended points (up to 15),
        future guide nodes, off-guide respec candidates, and ascendancy diff.
        """
        parsed = self.parse_pob2_xml(xml_path_or_text)
        ms_raw = guide_milestones.get("milestones", guide_milestones) if isinstance(guide_milestones, dict) else {}
        ms_by_int: Dict[int, Dict[str, Any]] = {}
        for k, v in ms_raw.items():
            try:
                ms_by_int[int(k)] = v
            except (TypeError, ValueError):
                continue

        if not ms_by_int:
            raise ValueError("Guide milestones dictionary is empty.")

        levels_sorted = sorted(ms_by_int.keys())
        max_lvl = levels_sorted[-1]

        if target_level is not None:
            chosen_lvl = min(levels_sorted, key=lambda l: (abs(l - int(target_level)), -l))
        else:
            user_lvl = parsed["level"]
            higher = [l for l in levels_sorted if l >= user_lvl]
            chosen_lvl = higher[0] if higher else max_lvl

        target_ms = ms_by_int[chosen_lvl]
        full_ms = ms_by_int[max_lvl]

        target_main: Set[int] = {int(x) for x in target_ms.get("node_ids", [])}
        full_main: Set[int] = {int(x) for x in full_ms.get("node_ids", [])}
        target_asc: Set[int] = {int(x) for x in target_ms.get("ascendancy_node_ids", [])}
        full_asc: Set[int] = {int(x) for x in full_ms.get("ascendancy_node_ids", [])}

        user_main: Set[int] = set(parsed["allocated_main_ids"])
        user_asc: Set[int] = set(parsed["allocated_asc_ids"])

        # Remove class/asc start nodes from off-guide respec noise if class matches
        guide_starts = {nid for nid in full_main if nid in self._all_class_start_ids}

        allocated_matched = sorted(user_main & full_main)
        extra_off_guide = sorted((user_main - full_main) - guide_starts)

        # Compute BFS distance from user's current main tree to recommend adjacent NEXT points first
        frontier = user_main & set(self.main_adj.keys())
        if not frontier:
            frontier = guide_starts
        dist_from_user: Dict[int, int] = {u: 0 for u in frontier}
        q: deque[int] = deque(frontier)
        while q:
            u = q.popleft()
            du = dist_from_user[u]
            for v in self.main_adj.get(u, ()):
                if v not in dist_from_user:
                    dist_from_user[v] = du + 1
                    q.append(v)

        missing_target = target_main - user_main
        missing_later = (full_main - user_main) - missing_target

        def sort_priority(nid: int) -> Tuple[int, int, int]:
            d = dist_from_user.get(nid, 999999)
            ntype = self.nodes.get(nid, {}).get("type", "small")
            # Adjacent nodes first; ties broken by notable/keystone priority
            t_rank = 0 if ntype in ("notable", "keystone") else 1
            return (d, t_rank, nid)

        ordered_target_missing = sorted(missing_target, key=sort_priority)
        ordered_later_missing = sorted(missing_later, key=sort_priority)

        # Up to 15 highest-priority next points (from target bracket first, topping up from future if target done)
        next_points = ordered_target_missing[:15]
        if len(next_points) < 15 and not ordered_target_missing:
            next_points = ordered_later_missing[:15]
        next_set = set(next_points)
        future = sorted((full_main - user_main) - next_set)

        # Ascendancy diff
        asc_matched = sorted(user_asc & full_asc)
        asc_extra = sorted(user_asc - full_asc)
        asc_missing_target = sorted(target_asc - user_asc)
        asc_missing_full = sorted(full_asc - user_asc)
        asc_next = (asc_missing_target or asc_missing_full)[:4]

        # Match percentage against chosen target milestone (excluding start node when possible)
        denom_nodes = {nid for nid in target_main if nid not in self._all_class_start_ids} or target_main
        matched_target_nodes = user_main & denom_nodes
        match_pct = round(100.0 * len(matched_target_nodes) / max(1, len(denom_nodes)), 1)
        match_pct = max(0.0, min(100.0, match_pct))

        next_recommended_nodes = []
        for nid in next_points:
            node = self.resolve_node_for_class(nid, class_name=parsed["class_name"], ascendancy_name=parsed["ascendancy_name"])
            if node:
                next_recommended_nodes.append({
                    "id": nid,
                    "name": node["name"],
                    "type": node["type"],
                    "stats": node["stats"],
                })

        summary_pt = (
            f"{parsed['build_name']} (Lvl {parsed['level']} {parsed['class_name']}"
            f"{' / ' + parsed['ascendancy_name'] if parsed['ascendancy_name'] else ''}) — "
            f"{match_pct:.1f}% alinhado ao marco Lvl {chosen_lvl} "
            f"({len(allocated_matched)} nós corretos, {len(next_points)} próximos pontos em destaque, "
            f"{len(extra_off_guide)} fora do guia)."
        )

        return {
            "user_name": parsed["build_name"],
            "user_class": parsed["class_name"],
            "user_ascendancy": parsed["ascendancy_name"],
            "user_level": parsed["level"],
            "target_milestone_level": chosen_lvl,
            "match_pct": match_pct,
            "completion_pct": match_pct,
            "allocated_matched": allocated_matched,
            "allocated_matching_ids": allocated_matched,
            "next_points": next_points,
            "next_recommended_nodes": next_recommended_nodes,
            "missing_guide_ids": sorted(full_main - user_main),
            "future": future,
            "extra_off_guide": extra_off_guide,
            "extra_user_ids": extra_off_guide,
            "asc_matched": asc_matched,
            "asc_next": asc_next,
            "asc_extra": asc_extra,
            "summary_pt": summary_pt,
        }

    def export_build_to_pob2_xml(self, build_detail: Dict[str, Any], level: int = 100) -> str:
        """
        Generate a valid, ready-to-open Path of Building 2 `.xml` string (`<PathOfBuilding2>`)
        containing `<Build>`, `<Tree><Spec .../>`, `<Skills>`, `<Items>`, and `<Notes>`.
        """
        class_name = _canonical_class_name(
            str(build_detail.get("class_name") or build_detail.get("class") or "Druid")
        )
        asc_name = _canonical_asc_name(
            str(build_detail.get("ascendancy") or build_detail.get("ascendancy_name") or "")
        )
        title = str(build_detail.get("title") or build_detail.get("name") or f"{class_name} {asc_name}").strip()

        class_id, asc_map = CLASS_TO_POB_IDS.get(class_name, (11, {"Oracle": 1, "Shaman": 2}))
        asc_id = asc_map.get(asc_name, 0)
        asc_internal = CLASS_ASC_INTERNAL_IDS.get(class_name, {}).get(asc_name, "")

        # Resolve milestone at requested level (supports int & str keys)
        ms_raw = build_detail.get("milestones") or {}
        ms_by_int: Dict[int, Dict[str, Any]] = {}
        for k, v in ms_raw.items():
            try:
                ms_by_int[int(k)] = v
            except (TypeError, ValueError):
                continue

        chosen_lvl = max(1, min(100, int(level)))
        chosen_ms: Dict[str, Any] = {}
        if ms_by_int:
            levels_sorted = sorted(ms_by_int.keys())
            snapped = min(levels_sorted, key=lambda l: (abs(l - chosen_lvl), -l))
            chosen_lvl = snapped
            chosen_ms = ms_by_int[snapped]

        node_ids = sorted(
            {int(x) for x in (chosen_ms.get("node_ids") or build_detail.get("node_ids") or [])}
            | {int(x) for x in (chosen_ms.get("ascendancy_node_ids") or build_detail.get("ascendancy_node_ids") or [])}
        )
        if not node_ids:
            start_id = self.get_class_start_id(class_name)
            if start_id is not None:
                node_ids = [start_id]

        raw_ver = str(build_detail.get("tree_version") or self.tree_version or "1_0")
        pob_tree_version = raw_ver if raw_ver in PREFERRED_TREE_VERSIONS else "1_0"

        root = ET.Element("PathOfBuilding2")

        # <Build>
        build_el = ET.SubElement(
            root,
            "Build",
            {
                "level": str(chosen_lvl),
                "targetVersion": "0_1",
                "className": class_name,
                "ascendClassName": asc_name or "None",
                "mainSocketGroup": "1",
                "viewMode": "TREE",
            },
        )
        ET.SubElement(build_el, "PlayerStat", {"stat": "Level", "value": str(chosen_lvl)})

        # <Tree>
        tree_el = ET.SubElement(root, "Tree", {"activeSpec": "1"})
        spec_attrs = {
            "title": f"{title} (Lvl {chosen_lvl})",
            "treeVersion": pob_tree_version,
            "classId": str(class_id),
            "classInternalId": str(class_id),
            "ascendClassId": str(asc_id),
            "ascendancyInternalId": asc_internal,
            "masteryEffects": "",
            "nodes": ",".join(str(nid) for nid in node_ids),
        }
        ET.SubElement(tree_el, "Spec", spec_attrs)

        # <Skills>
        skills_el = ET.SubElement(root, "Skills", {"activeSkillSet": "1", "defaultGemLevel": "normalMaximum"})
        skill_set = ET.SubElement(skills_el, "SkillSet", {"id": "1"})
        for idx, group in enumerate(build_detail.get("skill_gems") or build_detail.get("skills") or [], start=1):
            active_gem = str(group.get("active_gem") or "").strip()
            supports = [str(s).strip() for s in (group.get("supports") or []) if str(s).strip()]
            label = str(group.get("group") or group.get("label") or active_gem or f"Skill Group {idx}").strip()
            sk_el = ET.SubElement(
                skill_set,
                "Skill",
                {
                    "enabled": "true",
                    "includeInFullDPS": "true" if idx == 1 else "false",
                    "label": label,
                    "mainActiveSkill": "1",
                    "slot": str(group.get("slot") or ""),
                },
            )
            gem_list = ([active_gem] if active_gem else []) + supports
            for gname in gem_list:
                ET.SubElement(
                    sk_el,
                    "Gem",
                    {
                        "enabled": "true",
                        "level": str(min(20, max(1, chosen_lvl // 5))),
                        "quality": "0",
                        "count": "1",
                        "nameSpec": gname,
                    },
                )

        # <Items>
        items_el = ET.SubElement(root, "Items", {"activeItemSet": "1", "showStatDifferences": "true"})
        item_set = ET.SubElement(items_el, "ItemSet", {"id": "1", "useSecondWeaponSet": "false"})
        for idx, gitem in enumerate(build_detail.get("gear_items") or build_detail.get("items") or [], start=1):
            slot = str(gitem.get("slot") or f"Slot {idx}").strip()
            iname = str(gitem.get("name") or f"Recommended {slot}").strip()
            rarity = str(gitem.get("rarity") or "RARE").upper()
            key_mods = [str(m).strip() for m in (gitem.get("key_mods") or []) if str(m).strip()]
            it_el = ET.SubElement(items_el, "Item", {"id": str(idx)})
            lines = [f"Rarity: {rarity}", iname, slot, "Implicits: 0"] + key_mods
            it_el.text = "\n" + "\n".join(lines) + "\n"
            ET.SubElement(item_set, "Slot", {"name": slot, "itemId": str(idx)})

        # <Notes> — PT-BR roadmap summary, synergy deep-dive & ascendancy order
        notes_lines = [
            f"=== {title} (Lvl {chosen_lvl}) ===",
            f"Classe: {class_name} | Ascendancy: {asc_name or 'Nenhuma'}",
            f"Tree Version: {pob_tree_version} | Nos Alocados: {len(node_ids)}",
            "",
        ]
        summary_pt = str(build_detail.get("summary_pt") or "").strip()
        if summary_pt:
            notes_lines.extend(["Resumo:", summary_pt, ""])

        asc_order = build_detail.get("ascendancy_order") or []
        if asc_order:
            notes_lines.append("Ordem de Ascendancy (Trials 1-4):")
            for step in asc_order:
                notes_lines.append(
                    f"  Trial {step.get('trial', '?')}: {step.get('node_name', '')} — {step.get('reason_pt', '')}"
                )
            notes_lines.append("")

        synergy = build_detail.get("synergy_deep_dive") or {}
        if isinstance(synergy, dict) and synergy.get("headline_pt"):
            notes_lines.append(f"Sinergia: {synergy['headline_pt']}")
            for pillar in synergy.get("pillars") or []:
                notes_lines.append(f"  - {pillar.get('title_pt', '')}: {pillar.get('explanation_pt', '')}")
            if synergy.get("rotation_pt"):
                notes_lines.append(f"Rotacao: {synergy['rotation_pt']}")
            notes_lines.append("")

        if ms_by_int:
            notes_lines.append("Roadmap 1 -> 100:")
            for mlvl in sorted(ms_by_int.keys()):
                ms = ms_by_int[mlvl]
                mtitle = ms.get("title_pt") or f"Nivel {mlvl}"
                pts = ms.get("point_count", max(0, len(ms.get("node_ids") or []) - 1))
                apts = ms.get("asc_point_count", 0)
                notes_lines.append(f"  [Lvl {mlvl}] {mtitle} (Main: {pts} pts | Asc: {apts} pts)")
                for chk in (ms.get("checklist") or [])[:4]:
                    notes_lines.append(f"    * {chk}")

        notes_el = ET.SubElement(root, "Notes")
        notes_el.text = "\n" + "\n".join(notes_lines) + "\n"

        if hasattr(ET, "indent"):
            ET.indent(root, space="\t")
        xml_body = ET.tostring(root, encoding="unicode")
        return '<?xml version="1.0" encoding="UTF-8"?>\n' + xml_body + "\n"


# Alias matching both ARCHITECTURE.md (`PassiveTreeLoader`) and prompt (`PassiveTreeGraph`)
PassiveTreeGraph = PassiveTreeLoader


# ---------------------------------------------------------------------------
# Thread-Safe Lazy Singleton Accessor & Module-Level Convenience Wrappers
# ---------------------------------------------------------------------------

_SINGLETON_LOCK = threading.RLock()
_LOADER_CACHE: Dict[Tuple[str, bool], PassiveTreeLoader] = {}


def get_tree_loader(pob_dir: Optional[str] = None, force_fallback: bool = False) -> PassiveTreeLoader:
    """Thread-safe lazy singleton for `PassiveTreeLoader` (`< 1ms` cached)."""
    key = (pob_dir or "", bool(force_fallback))
    with _SINGLETON_LOCK:
        loader = _LOADER_CACHE.get(key)
        if loader is None:
            loader = PassiveTreeLoader(pob_dir=pob_dir, force_fallback=force_fallback)
            _LOADER_CACHE[key] = loader
        return loader


get_tree_graph = get_tree_loader


def parse_pob_xml_tree(xml_path_or_text: str) -> Dict[str, Any]:
    """Module-level wrapper around `get_tree_loader().parse_pob2_xml(...)`."""
    return get_tree_loader().parse_pob2_xml(xml_path_or_text)


def compare_pob_xml(
    guide_milestones: Dict[str, Any],
    xml_path_or_text: str,
    target_level: Optional[int] = None,
) -> Dict[str, Any]:
    """Module-level wrapper around `get_tree_loader().diff_character_vs_guide(...)`."""
    return get_tree_loader().diff_character_vs_guide(
        xml_path_or_text=xml_path_or_text,
        guide_milestones=guide_milestones,
        target_level=target_level,
    )


def export_pob_xml(build_detail: Dict[str, Any], level: int = 100) -> str:
    """Module-level wrapper around `get_tree_loader().export_build_to_pob2_xml(...)`."""
    return get_tree_loader().export_build_to_pob2_xml(build_detail=build_detail, level=level)
