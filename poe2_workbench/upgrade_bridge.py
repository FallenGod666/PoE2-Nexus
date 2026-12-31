"""
PoE2 Nexus Character Workbench — Integrated Upgrade Finder Bridge.

Wraps the refined `execution/upgrade_finder.py` engine behind a persistent warm
`PoB2HeadlessEngine` with strict GGG Trade2 anti-429 quota telemetry, 0-API
direct item Trade2 URLs, and allocated-only Jewel socket discovery.
"""

from __future__ import annotations

import os
from pathlib import Path
import sys
import threading
import time
from typing import Any, Dict, List, Optional
import uuid

REPO_ROOT = Path(__file__).resolve().parent.parent
if not getattr(sys, "frozen", False):
    for p in (str(REPO_ROOT), str(REPO_ROOT / "execution")):
        if p not in sys.path:
            sys.path.insert(0, p)

from poe2_workbench import engine_manager

try:
    from execution.pob_engine import PoB2HeadlessEngine
    from execution.poe2_trade_price import get_trade2_quota_status
    from execution import upgrade_finder as uf
except ImportError:
    from pob_engine import PoB2HeadlessEngine  # type: ignore
    from poe2_trade_price import get_trade2_quota_status  # type: ignore
    import upgrade_finder as uf  # type: ignore

DEFAULT_LEAGUE = "Conquerors of Wraeclast"
AVAILABLE_LEAGUES = [
    "Conquerors of Wraeclast",
    "Fate of the Vaal",
    "Standard",
    "Hardcore",
    "Rise of the Abyssal",
]

_ENGINE_LOCK = threading.Lock()
_WARM_ENGINE: Optional[PoB2HeadlessEngine] = None
_WARM_ENGINE_DIR: str = ""
_WARM_BUILD_SIG: Optional[tuple] = None

_JOBS_LOCK = threading.Lock()
_JOBS: Dict[str, Dict[str, Any]] = {}


def _get_warm_engine(build_path: str) -> PoB2HeadlessEngine:
    global _WARM_ENGINE, _WARM_ENGINE_DIR, _WARM_BUILD_SIG
    eng_dir, _ = engine_manager.resolve_engine_dir()
    eng_dir = str(eng_dir or "")
    if _WARM_ENGINE is None or _WARM_ENGINE_DIR != eng_dir:
        if _WARM_ENGINE is not None:
            try:
                _WARM_ENGINE.close()
            except Exception:
                pass
        _WARM_ENGINE = PoB2HeadlessEngine(pob_dir=eng_dir)
        _WARM_ENGINE.initialize()
        _WARM_ENGINE_DIR = eng_dir
        _WARM_BUILD_SIG = None

    mtime = os.path.getmtime(build_path) if os.path.isfile(build_path) else 0.0
    sig = (str(build_path), mtime)
    if _WARM_BUILD_SIG != sig:
        res = _WARM_ENGINE.load_build_file(build_path)
        if not res or not res.get("ok"):
            raise RuntimeError((res or {}).get("error") or "Falha ao carregar build no motor PoB2.")
        _WARM_BUILD_SIG = sig
    return _WARM_ENGINE


def _build_equipped_slots_map(build_path: str, snapshot: Optional[dict] = None) -> Dict[str, Dict[str, Any]]:
    eng_dir, _ = engine_manager.resolve_engine_dir()
    eq = uf.detect_equipped_slots_from_xml(build_path, pob_dir=str(eng_dir or "")) if build_path else {}
    if isinstance(snapshot, dict):
        jewels = snapshot.get("jewels") or []
        for idx, j in enumerate(jewels, start=1):
            pob_slot = str(j.get("slot") or "").strip()
            j_key = f"Jewel #{idx}"
            it = j.get("item") if isinstance(j.get("item"), dict) else {}
            eq[j_key] = {
                "name": str(it.get("name") or ""),
                "base": str(it.get("base_name") or ""),
                "weapon_category": "",
                "pob_slot_name": pob_slot or j_key,
                "stats": {},
            }
    return eq


def get_upgrades_meta(
    build_path: str = "",
    snapshot: Optional[dict] = None,
    league: str = DEFAULT_LEAGUE,
) -> Dict[str, Any]:
    """Return all Upgrade Finder dropdown metadata, detected slots & live GGG quota."""
    eq_map = _build_equipped_slots_map(build_path, snapshot=snapshot)
    slots: List[Dict[str, Any]] = []

    for slot_key, cat, _cls, _probe in uf.UPGRADE_SLOTS:
        pob_slot = uf.resolve_pob_slot_name(slot_key)
        info = eq_map.get(slot_key) or eq_map.get(pob_slot) or {}
        slots.append({
            "key": slot_key,
            "label": slot_key,
            "pob_slot": pob_slot,
            "category": cat,
            "is_weapon": slot_key in uf.WEAPON_SLOT_KEYS,
            "is_armour": cat in ("armour.helmet", "armour.chest", "armour.gloves", "armour.boots"),
            "is_jewel": False,
            "equipped_name": info.get("name") or "",
            "equipped_base": info.get("base") or "",
            "detected_weapon_category": info.get("weapon_category") or "",
        })

    # Append strictly ALLOCATED jewel sockets from live Workbench snapshot
    if isinstance(snapshot, dict):
        for idx, j in enumerate(snapshot.get("jewels") or [], start=1):
            j_key = f"Jewel #{idx}"
            it = j.get("item") if isinstance(j.get("item"), dict) else {}
            j_name = str(it.get("name") or it.get("base_name") or "Vazio")
            slots.append({
                "key": j_key,
                "label": f"{j_key} ({j_name})",
                "pob_slot": str(j.get("slot") or j_key),
                "category": "jewel",
                "is_weapon": False,
                "is_armour": False,
                "is_jewel": True,
                "equipped_name": str(it.get("name") or ""),
                "equipped_base": str(it.get("base_name") or ""),
                "detected_weapon_category": "",
            })

    req_groups = []
    total_mods = 0
    for grp_name, items in uf.REQUIRED_MOD_GROUPS:
        mods_out = []
        for lbl, stat_id, def_min in items:
            mods_out.append({
                "label": lbl,
                "id": list(stat_id) if isinstance(stat_id, (list, tuple)) else str(stat_id),
                "default_min": int(def_min),
            })
            total_mods += 1
        req_groups.append({"group": grp_name, "mods": mods_out})

    return {
        "ok": True,
        "league": league or DEFAULT_LEAGUE,
        "leagues": list(AVAILABLE_LEAGUES),
        "slots": slots,
        "armour_bases": [{"label": lbl, "value": val} for lbl, val in uf.ARMOUR_BASE_OPTIONS],
        "weapon_categories": [{"label": lbl, "value": val} for lbl, val in uf.WEAPON_CATEGORY_OPTIONS],
        "jewel_types": [{"label": lbl, "value": val} for lbl, val in uf.JEWEL_TYPE_OPTIONS],
        "rarity_modes": [{"label": lbl, "value": val} for lbl, val in uf.RARITY_MODE_OPTIONS],
        "corrupted_modes": [{"label": lbl, "value": val} for lbl, val in uf.CORRUPTED_MODE_OPTIONS],
        "required_mod_groups": req_groups,
        "required_mod_count": total_mods,
        "quota": get_trade2_quota_status("search"),
    }


def start_upgrade_search_job(params: Dict[str, Any], snapshot: Optional[dict] = None) -> str:
    """Launch an async Upgrade Finder search + PoB2 ranking job."""
    job_id = uuid.uuid4().hex[:12]
    with _JOBS_LOCK:
        _JOBS[job_id] = {
            "job_id": job_id,
            "status": "running",
            "stage": "Preparando motor de cálculo PoB2...",
            "progress_pct": 8,
            "result": None,
            "error": "",
            "quota": get_trade2_quota_status("search"),
            "started_at": time.time(),
        }
        if len(_JOBS) > 24:
            oldest = sorted(_JOBS.items(), key=lambda kv: kv[1].get("started_at", 0))[:-12]
            for k, _ in oldest:
                _JOBS.pop(k, None)

    def _update(stage: str, pct: int) -> None:
        with _JOBS_LOCK:
            j = _JOBS.get(job_id)
            if j and j["status"] == "running":
                j["stage"] = stage
                j["progress_pct"] = pct
                j["quota"] = get_trade2_quota_status("search")

    def _worker() -> None:
        try:
            build_path = str(params.get("build_path") or "").strip()
            if not build_path or not os.path.isfile(build_path):
                raise RuntimeError("Carregue uma build válida no Workbench antes de buscar upgrades.")

            slot_key = str(params.get("slot_key") or "Ring 1").strip()
            league = str(params.get("league") or DEFAULT_LEAGUE).strip() or DEFAULT_LEAGUE
            objective = str(params.get("objective") or "ehp").strip().lower()
            if objective not in ("ehp", "dps", "balanced"):
                objective = "ehp"
            currency = str(params.get("currency") or "exalted").strip().lower()
            if currency not in ("exalted", "chaos", "divine"):
                currency = "exalted"
            max_price = float(params.get("max_price") or 5)
            max_level_raw = params.get("max_level")
            max_level = int(max_level_raw) if (max_level_raw is not None and int(max_level_raw) > 0) else None
            instant_buyout = bool(params.get("instant_buyout", True))
            weapon_category = str(params.get("weapon_category") or "").strip()
            armour_base_type = str(params.get("armour_base_type") or "").strip()
            rarity_mode = str(params.get("rarity_mode") or "all").strip().lower()
            corrupted_mode = str(params.get("corrupted_mode") or "any").strip().lower()
            min_ilvl_raw = params.get("min_ilvl")
            min_ilvl = int(min_ilvl_raw) if (min_ilvl_raw not in (None, "", 0, "0")) else None
            min_sock_raw = params.get("min_sockets")
            min_sockets = int(min_sock_raw) if (min_sock_raw not in (None, "", 0, "0")) else None
            required_mods = params.get("required_mods") if isinstance(params.get("required_mods"), list) else []

            eq_map = _build_equipped_slots_map(build_path, snapshot=snapshot)

            def _progress(msg: str) -> None:
                pct = 25
                low = msg.lower()
                if "trade2" in low:
                    pct = 48
                elif "simulando" in low:
                    pct = 78
                _update(msg, pct)

            with _ENGINE_LOCK:
                _update("Sincronizando build no motor PoB2 local...", 15)
                eng = _get_warm_engine(build_path)
                res = uf.search_and_rank_upgrades(
                    engine=eng,
                    slot_key=slot_key,
                    league=league,
                    objective=objective,
                    currency=currency,
                    max_price=max_price,
                    max_level=max_level,
                    instant_buyout=instant_buyout,
                    weapon_category=weapon_category,
                    armour_base_type=armour_base_type,
                    rarity_mode=rarity_mode,
                    corrupted_mode=corrupted_mode,
                    min_ilvl=min_ilvl,
                    min_sockets=min_sockets,
                    equipped_slots=eq_map,
                    required_mods=required_mods,
                    max_candidates=10,
                    progress_cb=_progress,
                )

            with _JOBS_LOCK:
                j = _JOBS.get(job_id)
                if j:
                    j["quota"] = get_trade2_quota_status("search")
                    if res and res.get("ok"):
                        j["status"] = "done"
                        j["progress_pct"] = 100
                        j["stage"] = f"Concluído ({res.get('evaluated_count', 0)} itens avaliados)"
                        j["result"] = res
                    else:
                        j["status"] = "error"
                        j["error"] = (res or {}).get("error") or "Falha ao buscar upgrades."
                        j["result"] = res
        except Exception as exc:
            with _JOBS_LOCK:
                j = _JOBS.get(job_id)
                if j:
                    j["status"] = "error"
                    j["error"] = str(exc)
                    j["quota"] = get_trade2_quota_status("search")

    threading.Thread(target=_worker, daemon=True, name=f"upgrade-search-{job_id}").start()
    return job_id


def get_upgrade_job(job_id: str) -> Optional[Dict[str, Any]]:
    with _JOBS_LOCK:
        j = _JOBS.get(job_id)
        if not j:
            return None
        out = dict(j)
    out["quota"] = get_trade2_quota_status("search")
    return out


def resolve_direct_item_url(league: str, item_payload: Dict[str, Any], fallback_url: str = "") -> str:
    """Zero-API exact 1-item Trade2 URL builder."""
    return uf.resolve_direct_item_trade2_url(league or DEFAULT_LEAGUE, dict(item_payload or {}), fallback_url=fallback_url)
