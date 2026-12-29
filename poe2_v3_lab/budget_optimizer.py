"""
PoE2 Nexus Lab — Pilar 1: Multi-Slot Budget Optimizer & Constraint Knapsack Solver.

100% standalone inside `poe2_v3_lab/`, read-only reuse of v2.6.0 (`execution/pob_engine.py`,
`execution/upgrade_finder.py`, `poe2_farm_hub/economy_live.py`).

Key capabilities:
1. Build discovery (`list_available_builds`) combining built-in Demo Assassin (Lvl 84)
   and real local PoB2 `.xml` builds.
2. Instant XML Build Auditor (`audit_build`, < 15ms, zero LuaJIT overhead) extracting
   DPS, EHP, Life, ES, Spirit, Resistances, Attributes, Max Hits, per-slot stats,
   weakness scores (0-100), and PT-BR bottleneck tags.
3. Deterministic Multi-Slot Constraint Knapsack Solver (`solve_multi_slot_cart`) that
   evaluates 1-, 2-, 3-, and 4-item combinations (<= 1 item per slot, total cost <= budget)
   while strictly enforcing resistance caps, attribute requirements, and Spirit preservation
   so domino-effect trades (e.g. high-DPS Ring losing Fire Res paired with Fire-Res Boots/Belt)
   are solved automatically.
4. Buy vs. Craft estimator calibrated against live `poe.ninja` Omen/Catalyst/Bone/Essence
   prices via `economy_live` (non-blocking).
5. Async background job runner (`start_optimization_job`, `get_job_status`) supporting both
   Instant Mode (`use_live_trade=False`, < 0.2s) and Live Trade2 + PoB2 LuaJIT Mode
   (`use_live_trade=True`) with graceful fallback.
"""

from __future__ import annotations

import copy
import itertools
import json
import math
import os
from pathlib import Path
import re
import sys
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple
import urllib.parse
import uuid
import xml.etree.ElementTree as ET

# ---------------------------------------------------------------------------
# Read-only v2.6.0 imports (defensive, never fails in minimal environments)
# ---------------------------------------------------------------------------

_WORKSPACE_ROOT = str(Path(__file__).resolve().parent.parent)
if _WORKSPACE_ROOT not in sys.path:
    sys.path.insert(0, _WORKSPACE_ROOT)

try:
    from execution.pob_engine import (  # type: ignore
        PoB2HeadlessEngine,
        find_pob2_install_dir,
        list_pob2_builds,
    )
    _HAS_POB_ENGINE = True
except Exception:
    PoB2HeadlessEngine = None  # type: ignore
    find_pob2_install_dir = None  # type: ignore
    list_pob2_builds = None  # type: ignore
    _HAS_POB_ENGINE = False

try:
    from execution.upgrade_finder import (  # type: ignore
        detect_equipped_slots_from_xml,
        resolve_direct_item_trade2_url,
        search_and_rank_upgrades,
    )
    _HAS_UPGRADE_FINDER = True
except Exception:
    detect_equipped_slots_from_xml = None  # type: ignore
    resolve_direct_item_trade2_url = None  # type: ignore
    search_and_rank_upgrades = None  # type: ignore
    _HAS_UPGRADE_FINDER = False

try:
    from poe2_farm_hub.economy_live import (  # type: ignore
        get_snapshot as _economy_get_snapshot,
        lookup_price as _economy_lookup_price,
        start_background_refresh_if_needed as _economy_start_bg_refresh,
    )
    _HAS_ECONOMY_LIVE = True
except Exception:
    _economy_get_snapshot = None  # type: ignore
    _economy_lookup_price = None  # type: ignore
    _economy_start_bg_refresh = None  # type: ignore
    _HAS_ECONOMY_LIVE = False


# ---------------------------------------------------------------------------
# Public Constants (Exact Contract from poe2_v3_lab/ARCHITECTURE.md)
# ---------------------------------------------------------------------------

DEMO_BUILD_PATH = "__demo__:assassin_blade_of_night_84"
DEMO_BUILD_LABEL = "Demo: Assassin (Blade of Night Lvl 84)"
_DEMO_PATH_ALIASES = {
    "",
    "demo",
    "__demo__",
    "__demo_assassin__",
    DEMO_BUILD_PATH,
}

OPTIMIZABLE_SLOTS: Tuple[str, ...] = (
    "Helmet",
    "Body Armour",
    "Gloves",
    "Boots",
    "Amulet",
    "Ring 1",
    "Ring 2",
    "Belt",
    "Weapon 1",
    "Weapon 2",
)

_DEFAULT_LEAGUE = "Conquerors of Wraeclast"
_DEFAULT_DIV_TO_CHAOS = 105.0
_DEFAULT_DIV_TO_EXALTED = 120.0

# Thread-safe async job registry
_JOBS_LOCK = threading.RLock()
_JOBS: Dict[str, Dict[str, Any]] = {}
_MAX_STORED_JOBS = 64


# ---------------------------------------------------------------------------
# Live Economy Helpers (Non-Blocking)
# ---------------------------------------------------------------------------

def _get_economy_rates() -> Dict[str, Any]:
    """Return instant live/cached/baseline economy snapshot (< 5ms, never blocks)."""
    if _HAS_ECONOMY_LIVE and _economy_get_snapshot is not None:
        try:
            snap = _economy_get_snapshot()
            if isinstance(snap, dict):
                return {
                    "league": str(snap.get("league") or _DEFAULT_LEAGUE),
                    "divine_to_chaos": float(snap.get("divine_to_chaos") or _DEFAULT_DIV_TO_CHAOS),
                    "divine_to_exalted": float(snap.get("divine_to_exalted") or _DEFAULT_DIV_TO_EXALTED),
                    "status": str(snap.get("economy_status") or "baseline"),
                }
        except Exception:
            pass
    return {
        "league": _DEFAULT_LEAGUE,
        "divine_to_chaos": _DEFAULT_DIV_TO_CHAOS,
        "divine_to_exalted": _DEFAULT_DIV_TO_EXALTED,
        "status": "baseline",
    }


def _lookup_div_price(names: Sequence[str], fallback_div: float) -> float:
    """Lookup first matching crafting currency price in Divines via economy_live."""
    if _HAS_ECONOMY_LIVE and _economy_lookup_price is not None:
        for nm in names:
            try:
                _chaos, div_val = _economy_lookup_price(nm)
                if div_val is not None and float(div_val) > 0:
                    return float(div_val)
            except Exception:
                continue
    return float(fallback_div)


def _get_crafting_material_prices_div() -> Dict[str, float]:
    """Read live PoE 2 crafting material prices (Omens, Catalysts, Abyss Bones, Essences, Orbs)."""
    rates = _get_economy_rates()
    div_to_chaos = max(1.0, float(rates["divine_to_chaos"]))
    div_to_ex = max(1.0, float(rates["divine_to_exalted"]))
    return {
        "exalted": _lookup_div_price(("Exalted Orb",), 1.0 / div_to_ex),
        "chaos": _lookup_div_price(("Chaos Orb",), 1.0 / div_to_chaos),
        "annul": _lookup_div_price(("Orb of Annulment", "Annulment Orb"), 0.14),
        "omen_whittling": _lookup_div_price(
            ("Omen of Whittling", "Omen of Sinistral Erasure", "Omen of Dextral Erasure"),
            1.65,
        ),
        "omen_exalt": _lookup_div_price(
            ("Omen of Greater Exaltation", "Omen of Dextral Exaltation", "Omen of Sinistral Exaltation"),
            0.35,
        ),
        "abyss_bone": _lookup_div_price(
            ("Preserved Jawbone", "Preserved Rib", "Preserved Collarbone", "Ancient Jawbone"),
            0.24,
        ),
        "catalyst": _lookup_div_price(
            ("Reaver Catalyst", "Adaptive Catalyst", "Flesh Catalyst", "Neural Catalyst", "Chayula's Catalyst"),
            0.055,
        ),
        "greater_essence": _lookup_div_price(
            ("Greater Essence of Haste", "Greater Essence of Battle", "Greater Essence of Ruin", "Greater Essence of Enhancement"),
            0.16,
        ),
    }


def _normalize_price_to_div(amount: float, currency: str, rates: Optional[Dict[str, Any]] = None) -> float:
    """Convert any PoE 2 Trade2 listing price into Divines."""
    amt = max(0.0, float(amount or 0.0))
    if amt <= 0.0:
        return 0.0
    curr = (currency or "divine").strip().lower()
    r = rates or _get_economy_rates()
    div_c = max(1.0, float(r.get("divine_to_chaos") or _DEFAULT_DIV_TO_CHAOS))
    div_ex = max(1.0, float(r.get("divine_to_exalted") or _DEFAULT_DIV_TO_EXALTED))

    if curr in ("divine", "div", "divines", "divine orb"):
        return round(amt, 3)
    if curr in ("chaos", "c", "chaos orb"):
        return round(amt / div_c, 3)
    if curr in ("exalted", "ex", "exalt", "exalted orb"):
        return round(amt / div_ex, 3)
    if curr in ("annul", "orb of annulment"):
        return round(amt * _lookup_div_price(("Orb of Annulment",), 0.14), 3)
    if curr in ("mirror", "mirror of kalandra"):
        return round(amt * _lookup_div_price(("Mirror of Kalandra",), 650.0), 3)
    if curr in ("alch", "alchemy", "regal", "vaal", "chance"):
        return round(amt / (div_ex * 2.5), 3)
    return round(amt / div_c, 3)


def _format_price_text(price_div: float, rates: Optional[Dict[str, Any]] = None) -> str:
    """Format Divine price cleanly (e.g. '2.4 Div' or '85c')."""
    val = max(0.0, float(price_div or 0.0))
    if val >= 0.45:
        return f"{val:.1f} Div" if abs(val * 10 - round(val * 10)) < 0.05 else f"{val:.2f} Div"
    r = rates or _get_economy_rates()
    chaos = int(round(val * float(r.get("divine_to_chaos") or _DEFAULT_DIV_TO_CHAOS)))
    return f"{max(1, chaos)}c"


_TRADE2_SLOT_CATEGORY: Dict[str, str] = {
    "Helmet": "armour.helmet",
    "Body Armour": "armour.chest",
    "Gloves": "armour.gloves",
    "Boots": "armour.boots",
    "Amulet": "accessory.amulet",
    "Ring 1": "accessory.ring",
    "Ring 2": "accessory.ring",
    "Belt": "accessory.belt",
    "Weapon 1": "weapon",
    "Weapon 2": "weapon",
}

_LIVE_TRADE_URL_CACHE: Dict[Tuple[str, str, str, int], str] = {}
_LIVE_TRADE_URL_LOCK = threading.Lock()
_LIVE_RAW_ITEMS: Dict[str, Tuple[str, Dict[str, Any], str]] = {}
_LIVE_RAW_ITEMS_LOCK = threading.Lock()


def _register_live_raw_item(league: str, raw_up: Dict[str, Any], fallback_url: str) -> str:
    """Register a real Trade2 item so clicking 'Ir para Hideout' resolves its EXACT 1-item URL on demand."""
    key = uuid.uuid4().hex[:14]
    with _LIVE_RAW_ITEMS_LOCK:
        if len(_LIVE_RAW_ITEMS) >= 256:
            # Drop oldest half
            for old_k in list(_LIVE_RAW_ITEMS.keys())[:128]:
                _LIVE_RAW_ITEMS.pop(old_k, None)
        _LIVE_RAW_ITEMS[key] = (league, raw_up, fallback_url)
    return key


def resolve_direct_url_by_key(live_item_key: str, fallback_url: str = "") -> str:
    """Resolve the EXACT 1-item Trade2 URL (seller + base + iLvl + price + mods) on demand when clicked."""
    key = str(live_item_key or "").strip()
    if not key:
        return fallback_url
    with _LIVE_RAW_ITEMS_LOCK:
        entry = _LIVE_RAW_ITEMS.get(key)
    if not entry:
        return fallback_url
    league, raw_up, stored_fallback = entry
    fb = fallback_url or stored_fallback
    if _HAS_UPGRADE_FINDER and resolve_direct_item_trade2_url is not None:
        try:
            direct = resolve_direct_item_trade2_url(league, raw_up, fallback_url=fb)
            if direct:
                return direct
        except Exception:
            pass
    return fb


def _build_trade2_query_payload(
    slot: str = "",
    base_type: str = "",
    max_price_div: Optional[float] = None,
    rarity: str = "RARE",
) -> Dict[str, Any]:
    """Build a valid PoE 2 Trade2 JSON query payload (never plain text in ?q=)."""
    query: Dict[str, Any] = {
        "status": {"option": "online"},
        "stats": [{"type": "and", "filters": []}],
    }
    filters: Dict[str, Any] = {}
    type_filters: Dict[str, Any] = {}

    cat = _TRADE2_SLOT_CATEGORY.get(str(slot or "").strip())
    if cat:
        type_filters["category"] = {"option": cat}
    if str(rarity or "").strip().upper() == "UNIQUE":
        type_filters["rarity"] = {"option": "unique"}
    elif cat:
        type_filters["rarity"] = {"option": "nonunique"}

    if type_filters:
        filters["type_filters"] = {"filters": type_filters}

    if max_price_div is not None and float(max_price_div) > 0:
        max_div = max(1, int(math.ceil(float(max_price_div) * 1.25)))
        filters["trade_filters"] = {
            "filters": {
                "price": {"option": "divine", "max": max_div},
            }
        }

    if filters:
        query["filters"] = filters

    return {"query": query, "sort": {"price": "asc"}}


def _build_trade2_search_url(
    league: str,
    query_hint: str = "",
    slot: str = "",
    base_type: str = "",
    max_price_div: Optional[float] = None,
    rarity: str = "RARE",
) -> str:
    """Return a valid Trade2 search URL (JSON ?q= payload — never plain text that breaks Trade2)."""
    lq = urllib.parse.quote(league or _DEFAULT_LEAGUE)
    base = f"https://www.pathofexile.com/trade2/search/poe2/{lq}"
    if slot:
        payload = _build_trade2_query_payload(
            slot=slot, base_type=base_type, max_price_div=max_price_div, rarity=rarity
        )
        encoded = urllib.parse.quote(json.dumps(payload, separators=(",", ":")))
        return f"{base}?q={encoded}"
    return base


def resolve_live_trade2_url_for_slot(
    league: str = "",
    slot: str = "",
    base_type: str = "",
    max_price_div: Optional[float] = None,
    rarity: str = "RARE",
) -> str:
    """
    Create a REAL live Trade2 search ID via official POST /api/trade2/search/poe2/{league}
    so clicking 'Buscar Equivalente no Trade2' always opens real live listings without
    ever triggering 'Failed to load search state. The search is no longer valid.'.
    """
    import urllib.request

    league_clean = (league or _DEFAULT_LEAGUE).strip()
    slot_clean = str(slot or "").strip()
    rarity_clean = str(rarity or "RARE").strip().upper()
    price_bucket = int(math.ceil(float(max_price_div or 0.0))) if max_price_div else 0
    cache_key = (league_clean.lower(), slot_clean.lower(), rarity_clean, price_bucket)

    with _LIVE_TRADE_URL_LOCK:
        cached = _LIVE_TRADE_URL_CACHE.get(cache_key)
        if cached:
            return cached

    fallback_url = _build_trade2_search_url(
        league_clean,
        slot=slot_clean,
        base_type=base_type,
        max_price_div=max_price_div,
        rarity=rarity_clean,
    )
    if not slot_clean:
        return fallback_url

    payload = _build_trade2_query_payload(
        slot=slot_clean,
        base_type=base_type,
        max_price_div=max_price_div,
        rarity=rarity_clean,
    )
    lq = urllib.parse.quote(league_clean, safe="")
    api_url = f"https://www.pathofexile.com/api/trade2/search/poe2/{lq}"
    req = urllib.request.Request(
        api_url,
        data=json.dumps(payload, separators=(",", ":")).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "PoE2-Nexus/3.4 (MultiSlotOptimizer)",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=4.0) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        qid = str(data.get("id") or "").strip()
        if qid:
            live_url = f"https://www.pathofexile.com/trade2/search/poe2/{lq}/{qid}"
            with _LIVE_TRADE_URL_LOCK:
                if len(_LIVE_TRADE_URL_CACHE) >= 128:
                    _LIVE_TRADE_URL_CACHE.clear()
                _LIVE_TRADE_URL_CACHE[cache_key] = live_url
            return live_url
    except Exception:
        pass
    return fallback_url


# ---------------------------------------------------------------------------
# Buy vs. Craft Analyzer (Live Economy-Calibrated)
# ---------------------------------------------------------------------------

def evaluate_buy_vs_craft(
    slot: str,
    item_name: str,
    base_type: str,
    market_div: float,
    mods: Sequence[str],
    rarity: str = "RARE",
    materials: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """
    Evaluate whether an upgrade candidate should be bought directly ("COMPRAR")
    or deterministically crafted ("CRAFTAR") using live Omen/Catalyst/Bone/Essence prices.
    """
    mkt = round(max(0.05, float(market_div or 0.0)), 2)
    mats = materials or _get_crafting_material_prices_div()

    if (rarity or "RARE").strip().upper() == "UNIQUE":
        return {
            "verdict": "COMPRAR",
            "craft_est_div": round(mkt * 1.4, 2),
            "reason_pt": (
                f"Comprar Pronto: item Único não possui craft determinístico seguro "
                f"(preço de mercado {mkt:.2f} Div)."
            ),
        }

    mod_count = len([m for m in (mods or []) if str(m).strip()])
    joined = " ".join(str(m).lower() for m in (mods or []))
    has_chaos = "chaos resistance" in joined
    has_spirit = "spirit" in joined
    has_skill_lvl = "to level of" in joined
    has_ms = "movement speed" in joined
    has_crit_or_as = ("critical" in joined) or ("attack speed" in joined) or ("cast speed" in joined)

    # Base + deterministic crafting recipe cost model in PoE 2 (calibrated to live poe.ninja prices)
    slot_low = (slot or "").lower()
    if "weapon" in slot_low:
        # Weapons with +Skill Levels or T1 Phys rely heavily on Omen of Whittling + Annul RNG
        base_div = 0.55
        whittling_uses = 0.75 if has_skill_lvl else 0.45
        craft_div = (
            base_div
            + 6.0 * mats["greater_essence"]
            + whittling_uses * mats["omen_whittling"]
            + 2.0 * mats["annul"]
            + 4.0 * mats["abyss_bone"]
            + 12.0 * mats["exalted"]
        )
        recipe_pt = "base ilvl 82 + Greater Essence + Abyss Bone + Omen of Whittling"
    elif slot_low in ("ring 1", "ring 2", "amulet"):
        if "amulet" in slot_low and (has_skill_lvl or has_spirit):
            # +Skill Lvl + Spirit Amulets need Whittling / heavy Essence spam
            base_div = 0.45
            craft_div = (
                base_div
                + 8.0 * mats["greater_essence"]
                + 0.65 * mats["omen_whittling"]
                + 4.0 * mats["catalyst"]
                + 3.0 * mats["abyss_bone"]
                + 10.0 * mats["exalted"]
            )
            recipe_pt = "base Solar/Jade ilvl 82 + Greater Essence + Catalysts + Omen of Whittling"
        else:
            # Breach/Amethyst Rings: Base + Greater Essence + Abyss Bone + 4x Catalysts + Omen of Exaltation
            base_div = 0.35
            craft_div = (
                base_div
                + 5.0 * mats["greater_essence"]
                + 4.0 * mats["catalyst"]
                + 3.0 * mats["abyss_bone"]
                + 2.0 * mats["omen_exalt"]
                + 8.0 * mats["exalted"]
            )
            recipe_pt = "base Breach/Amethyst ilvl 82 + Greater Essence + Abyss Bone + Catalysts"
    elif slot_low == "belt":
        base_div = 0.30
        craft_div = (
            base_div
            + 5.0 * mats["greater_essence"]
            + 3.0 * mats["abyss_bone"]
            + 2.0 * mats["omen_exalt"]
            + 1.0 * mats["annul"]
            + 8.0 * mats["exalted"]
        )
        recipe_pt = "base Heavy/Plate Belt + Greater Essence + Abyss Bone + Omen of Exaltation"
    else:
        # Armour (Helmet, Body Armour, Gloves, Boots)
        if has_skill_lvl:
            # +2 Melee/Spell Gloves or high-tier Spirit Chest need Whittling
            base_div = 0.45
            craft_div = (
                base_div
                + 6.0 * mats["greater_essence"]
                + 0.65 * mats["omen_whittling"]
                + 3.0 * mats["abyss_bone"]
                + 10.0 * mats["exalted"]
            )
            recipe_pt = "base T1 ilvl 82 + Greater Essence + Omen of Whittling"
        else:
            # Deterministic Armour craft (Boots/Helmet/Chest): Base + Greater Essences + Abyss Bone + Omen of Exaltation + Annul
            base_div = 0.40 if slot_low == "body armour" else 0.30
            extra_annuls = 1.5 + 0.8 * int(has_ms) + 0.7 * int(has_spirit) + 0.6 * int(has_chaos) + 0.5 * int(has_crit_or_as)
            craft_div = (
                base_div
                + 6.0 * mats["greater_essence"]
                + 4.0 * mats["abyss_bone"]
                + 2.0 * mats["omen_exalt"]
                + extra_annuls * mats["annul"]
                + 10.0 * mats["exalted"]
            )
            recipe_pt = "base T1 ilvl 82 + Greater Essence + Abyss Bone + Omen of Exaltation"

    if mod_count >= 5:
        craft_div *= 1.10
    craft_div = round(max(0.45, craft_div), 2)

    savings = round(mkt - craft_div, 2)
    if savings >= 0.40 and craft_div <= mkt * 0.86:
        return {
            "verdict": "CRAFTAR",
            "craft_est_div": craft_div,
            "reason_pt": (
                f"Vale Craftar: {recipe_pt} custa ~{craft_div:.2f} Div nos preços atuais da liga, "
                f"economizando ~{savings:.2f} Div vs. comprar pronto ({mkt:.2f} Div)."
            ),
        }

    diff = round(craft_div - mkt, 2)
    if diff > 0.05:
        reason = (
            f"Comprar Pronto: oferta competitiva no Trade2 ({mkt:.2f} Div); "
            f"craftar equivalente ({recipe_pt}) sairia ~{craft_div:.2f} Div (+{diff:.2f} Div mais caro)."
        )
    else:
        reason = (
            f"Comprar Pronto: diferença mínima para o craft (~{craft_div:.2f} Div vs. {mkt:.2f} Div) "
            f"— melhor garantir o roll exato sem RNG de Omens/Exalts."
        )
    return {
        "verdict": "COMPRAR",
        "craft_est_div": craft_div,
        "reason_pt": reason,
    }


# ---------------------------------------------------------------------------
# Build Discovery
# ---------------------------------------------------------------------------

def _is_demo_path(build_path: Optional[str]) -> bool:
    return (build_path or "").strip() in _DEMO_PATH_ALIASES


def list_available_builds() -> List[Dict[str, Any]]:
    """
    Return Demo Assassin build FIRST plus all locally discovered PoB2 `.xml` builds.
    """
    builds: List[Dict[str, Any]] = [
        {
            "id": DEMO_BUILD_PATH,
            "label": DEMO_BUILD_LABEL,
            "path": DEMO_BUILD_PATH,
            "is_demo": True,
            "mtime": 0.0,
        }
    ]

    if _HAS_POB_ENGINE and list_pob2_builds is not None:
        try:
            real_builds = list_pob2_builds() or []
            seen_paths = {DEMO_BUILD_PATH}
            for entry in real_builds:
                if not isinstance(entry, dict):
                    continue
                bpath = str(entry.get("path") or "").strip()
                if not bpath or bpath in seen_paths:
                    continue
                seen_paths.add(bpath)
                label = str(entry.get("label") or Path(bpath).stem).strip()
                builds.append({
                    "id": bpath,
                    "label": label,
                    "path": bpath,
                    "is_demo": False,
                    "mtime": float(entry.get("mtime") or 0.0),
                })
        except Exception:
            pass

    return builds


# ---------------------------------------------------------------------------
# Item Text Stat Extractor (Used by XML Audit & Live Trade2 Delta Engine)
# ---------------------------------------------------------------------------

def _extract_pob_mod_val(line: str) -> float:
    if not line:
        return 0.0
    m_rng = re.search(r"\{range:([0-9.]+)\}", line)
    r_frac = float(m_rng.group(1)) if m_rng else 0.5
    clean = re.sub(r"\{[^}]*\}", "", line)
    m_pair = re.search(r"\((\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\)", clean)
    if m_pair:
        lo, hi = float(m_pair.group(1)), float(m_pair.group(2))
        return lo + max(0.0, min(1.0, r_frac)) * (hi - lo)
    m_single = re.search(r"([+-]?\d+(?:\.\d+)?)", clean)
    if m_single:
        return float(m_single.group(1))
    return 0.0


def _parse_item_detailed_stats(raw_text: str) -> Dict[str, Any]:
    """
    Parse an item's PoB2/Trade2 raw text into exact per-element resistances,
    attributes, spirit, life, ar/ev/es, rarity, and explicit mod lines.
    """
    out: Dict[str, Any] = {
        "ar": 0,
        "ev": 0,
        "es": 0,
        "life": 0,
        "ele_res": 0,
        "chaos_res": 0,
        "fire_res": 0,
        "cold_res": 0,
        "lightning_res": 0,
        "str": 0,
        "dex": 0,
        "int": 0,
        "spirit": 0,
        "move_speed": 0,
        "rarity": "RARE",
        "ilvl": 0,
        "mods": [],
    }
    if not raw_text:
        return out

    life_f = 0.0
    fire_f = 0.0
    cold_f = 0.0
    light_f = 0.0
    chaos_f = 0.0
    str_f = 0.0
    dex_f = 0.0
    int_f = 0.0
    spirit_f = 0.0
    ms_f = 0.0

    skip_prefixes = (
        "item class:",
        "rarity:",
        "unique id:",
        "item level:",
        "quality:",
        "sockets:",
        "rune:",
        "levelreq:",
        "implicits:",
        "prefix:",
        "suffix:",
        "crafted:",
        "variant:",
        "selected variant:",
        "requirements:",
        "level:",
        "str:",
        "dex:",
        "int:",
        "--------",
        "physical damage:",
        "elemental damage:",
        "critical hit chance:",
        "attacks per second:",
        "weapon range:",
        "armour:",
        "evasion:",
        "evasion rating:",
        "energy shield:",
        "block:",
        "spirit:",
        "corrupted",
        "unidentified",
    )

    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    header_done = False

    for idx, ln in enumerate(lines):
        low = ln.lower()
        if low.startswith("rarity:"):
            out["rarity"] = ln.split(":", 1)[1].strip().upper() or "RARE"
            continue
        if low.startswith("item level:"):
            m = re.search(r"(\d+)", ln)
            if m:
                out["ilvl"] = int(m.group(1))
            continue
        if low.startswith("armour:"):
            m = re.search(r"(\d+)", ln)
            if m:
                out["ar"] = int(m.group(1))
            continue
        if low.startswith("evasion:") or low.startswith("evasion rating:"):
            m = re.search(r"(\d+)", ln)
            if m:
                out["ev"] = int(m.group(1))
            continue
        if low.startswith("energy shield:"):
            m = re.search(r"(\d+)", ln)
            if m:
                out["es"] = int(m.group(1))
            continue
        if low.startswith("spirit:"):
            m = re.search(r"(\d+)", ln)
            if m:
                spirit_f = max(spirit_f, float(m.group(1)))
            continue
        if low.startswith("implicits:") or low == "--------":
            header_done = True
            continue
        if low.startswith(skip_prefixes):
            continue
        # Skip title/base lines at top before mods
        if idx < 3 and not header_done and not re.search(r"\d", ln):
            continue

        clean = re.sub(r"\{[^}]*\}", "", ln).strip()
        if not clean:
            continue
        clean_low = clean.lower()

        if re.search(r"\d", clean) or "grants skill" in clean_low or "cannot be" in clean_low:
            if len(out["mods"]) < 10:
                out["mods"].append(clean)

        if "to maximum life" in clean_low and "%" not in clean_low:
            life_f += _extract_pob_mod_val(ln)
        elif "to spirit" in clean_low and "%" not in clean_low and "reservation" not in clean_low:
            spirit_f += _extract_pob_mod_val(ln)
        elif "increased movement speed" in clean_low:
            ms_f += _extract_pob_mod_val(ln)
        elif "to all elemental resistances" in clean_low:
            v = _extract_pob_mod_val(ln)
            fire_f += v
            cold_f += v
            light_f += v
        elif "resistance" in clean_low and "penetration" not in clean_low and "penetrate" not in clean_low and "maximum" not in clean_low:
            v = _extract_pob_mod_val(ln)
            if "fire" in clean_low:
                fire_f += v
            if "cold" in clean_low:
                cold_f += v
            if "lightning" in clean_low:
                light_f += v
            if "chaos" in clean_low:
                chaos_f += v
        elif "to all attributes" in clean_low:
            v = _extract_pob_mod_val(ln)
            str_f += v
            dex_f += v
            int_f += v
        else:
            if "to strength" in clean_low and "%" not in clean_low:
                str_f += _extract_pob_mod_val(ln)
            if "to dexterity" in clean_low and "%" not in clean_low:
                dex_f += _extract_pob_mod_val(ln)
            if "to intelligence" in clean_low and "%" not in clean_low:
                int_f += _extract_pob_mod_val(ln)

    out["life"] = int(round(life_f))
    out["fire_res"] = int(round(fire_f))
    out["cold_res"] = int(round(cold_f))
    out["lightning_res"] = int(round(light_f))
    out["chaos_res"] = int(round(chaos_f))
    out["ele_res"] = out["fire_res"] + out["cold_res"] + out["lightning_res"]
    out["str"] = int(round(str_f))
    out["dex"] = int(round(dex_f))
    out["int"] = int(round(int_f))
    out["spirit"] = int(round(spirit_f))
    out["move_speed"] = int(round(ms_f))
    return out


# ---------------------------------------------------------------------------
# Built-in Demo Build (Assassin — Blade of Night Lvl 84)
# ---------------------------------------------------------------------------

def _build_demo_audit() -> Dict[str, Any]:
    """
    Deterministic realistic PoE 2 Endgame Demo build with genuine Resistance /
    Strength / Spirit tension so the Domino-Effect Multi-Slot Solver shines!
    """
    # Detailed equipped stats per slot (also used internally for exact delta math)
    slots = [
        {
            "slot": "Ring 2",
            "item_name": "Ember Band",
            "base_type": "Ruby Ring",
            "weakness_score": 89,
            "bottleneck_tags": [
                "DPS baixo no slot",
                "Segura 22% Fire Res + 12 Str (Efeito Dominó!)",
                "Sem Chaos Res",
            ],
            "stats": {"ar": 0, "ev": 0, "es": 0, "life": 42, "ele_res": 22, "chaos_res": 0},
            "_detail": {"fire_res": 22, "cold_res": 0, "lightning_res": 0, "chaos_res": 0, "str": 12, "dex": 0, "int": 0, "spirit": 0},
        },
        {
            "slot": "Boots",
            "item_name": "Tattered Treads",
            "base_type": "Laced Boots",
            "weakness_score": 84,
            "bottleneck_tags": [
                "Move Speed 15% (abaixo de 30%)",
                "Resistências baixas (18% total)",
                "Vida baixa (48)",
            ],
            "stats": {"ar": 0, "ev": 145, "es": 0, "life": 48, "ele_res": 18, "chaos_res": 0},
            "_detail": {"fire_res": 0, "cold_res": 18, "lightning_res": 0, "chaos_res": 0, "str": 0, "dex": 14, "int": 0, "spirit": 0},
        },
        {
            "slot": "Helmet",
            "item_name": "Viper Cowl",
            "base_type": "Leather Hood",
            "weakness_score": 78,
            "bottleneck_tags": [
                "Sem Lightning Res",
                "Sem Chaos Res",
                "Evasion/ES de base T2",
            ],
            "stats": {"ar": 0, "ev": 235, "es": 64, "life": 62, "ele_res": 28, "chaos_res": 0},
            "_detail": {"fire_res": 14, "cold_res": 14, "lightning_res": 0, "chaos_res": 0, "str": 0, "dex": 0, "int": 12, "spirit": 0},
        },
        {
            "slot": "Belt",
            "item_name": "Rusted Sash",
            "base_type": "Rawhide Belt",
            "weakness_score": 74,
            "bottleneck_tags": [
                "Apenas 1 Charm Slot",
                "Sem Chaos Res",
                "Baixa mitigação elemental",
            ],
            "stats": {"ar": 45, "ev": 0, "es": 0, "life": 78, "ele_res": 24, "chaos_res": 0},
            "_detail": {"fire_res": 0, "cold_res": 12, "lightning_res": 12, "chaos_res": 0, "str": 16, "dex": 0, "int": 0, "spirit": 0},
        },
        {
            "slot": "Gloves",
            "item_name": "Nightfall Grips",
            "base_type": "Gauze Wraps",
            "weakness_score": 66,
            "bottleneck_tags": [
                "Sem Attack Speed T1",
                "Sem Chaos Res",
            ],
            "stats": {"ar": 0, "ev": 188, "es": 48, "life": 64, "ele_res": 32, "chaos_res": 0},
            "_detail": {"fire_res": 16, "cold_res": 0, "lightning_res": 16, "chaos_res": 0, "str": 0, "dex": 18, "int": 0, "spirit": 0},
        },
        {
            "slot": "Weapon 1",
            "item_name": "Shadowfang",
            "base_type": "Cinquedea",
            "weakness_score": 61,
            "bottleneck_tags": [
                "pDPS mediano para T15/T16",
                "Sem +Lvl Melee Skills",
            ],
            "stats": {"ar": 0, "ev": 0, "es": 0, "life": 0, "ele_res": 0, "chaos_res": 0},
            "_detail": {"fire_res": 0, "cold_res": 0, "lightning_res": 0, "chaos_res": 0, "str": 0, "dex": 12, "int": 0, "spirit": 0},
        },
        {
            "slot": "Amulet",
            "item_name": "Soul Pendant",
            "base_type": "Solar Amulet",
            "weakness_score": 52,
            "bottleneck_tags": [
                "Segura +30 Spirit essencial",
                "Sem +2 Melee Skills",
            ],
            "stats": {"ar": 0, "ev": 0, "es": 42, "life": 56, "ele_res": 28, "chaos_res": 0},
            "_detail": {"fire_res": 14, "cold_res": 14, "lightning_res": 0, "chaos_res": 0, "str": 14, "dex": 14, "int": 14, "spirit": 30},
        },
        {
            "slot": "Body Armour",
            "item_name": "Phantom Coat",
            "base_type": "Waxed Jacket",
            "weakness_score": 44,
            "bottleneck_tags": [
                "Evasion/ES sólidos, mas sem Chaos Res",
            ],
            "stats": {"ar": 0, "ev": 780, "es": 265, "life": 112, "ele_res": 48, "chaos_res": 0},
            "_detail": {"fire_res": 10, "cold_res": 19, "lightning_res": 19, "chaos_res": 0, "str": 0, "dex": 0, "int": 0, "spirit": 0},
        },
        {
            "slot": "Ring 1",
            "item_name": "Wraith Loop",
            "base_type": "Amethyst Ring",
            "weakness_score": 38,
            "bottleneck_tags": [
                "Anel equilibrado (Chaos Res + Vida)",
            ],
            "stats": {"ar": 0, "ev": 0, "es": 0, "life": 68, "ele_res": 41, "chaos_res": 22},
            "_detail": {"fire_res": 0, "cold_res": 0, "lightning_res": 21, "chaos_res": 22, "str": 0, "dex": 18, "int": 12, "spirit": 0},
        },
        {
            "slot": "Weapon 2",
            "item_name": "Dusk Fang",
            "base_type": "Glass Shank",
            "weakness_score": 35,
            "bottleneck_tags": [
                "Offhand sólida (Crit + Impale)",
            ],
            "stats": {"ar": 0, "ev": 0, "es": 0, "life": 0, "ele_res": 0, "chaos_res": 0},
            "_detail": {"fire_res": 0, "cold_res": 0, "lightning_res": 0, "chaos_res": 0, "str": 0, "dex": 0, "int": 0, "spirit": 0},
        },
    ]

    public_slots = [
        {k: v for k, v in sl.items() if not k.startswith("_")}
        for sl in slots
    ]

    return {
        "build_path": DEMO_BUILD_PATH,
        "is_demo": True,
        "name": "Assassin — Blade of Night",
        "class_name": "Shadow (Assassin)",
        "level": 84,
        "main_skill": "Blade of Night",
        "full_dps": 184500.0,
        "ehp": 26800.0,
        "life": 2380,
        "es": 740,
        "spirit": 130,
        "resistances": {"fire": 76, "cold": 77, "lightning": 68, "chaos": 12},
        "attributes": {"str": 88, "dex": 196, "int": 114},
        "max_hits": {"phys": 6850, "fire": 15200, "cold": 15800, "lightning": 11400, "chaos": 4900},
        "bottlenecks_pt": [
            "Lightning Resistance abaixo do cap (68% / 75%) — risco de one-shot em mapas T15/T16.",
            "Fire Resistance no limite (76%): trocar o Ring 2 por DPS puro quebra o cap sem compensar em Boots/Belt/Helmet.",
            "Chaos Resistance baixa (12%) e Max Hit de Chaos reduzido (4.900).",
            "Margem apertada de Strength (88) e Spirit (130) — upgrades devem preservar requisitos de gemas e auras.",
        ],
        "slots": public_slots,
    }


def _demo_slot_details() -> Dict[str, Dict[str, int]]:
    return {
        "Ring 2": {"fire_res": 22, "cold_res": 0, "lightning_res": 0, "chaos_res": 0, "str": 12, "dex": 0, "int": 0, "spirit": 0, "life": 42, "es": 0},
        "Boots": {"fire_res": 0, "cold_res": 18, "lightning_res": 0, "chaos_res": 0, "str": 0, "dex": 14, "int": 0, "spirit": 0, "life": 48, "es": 0},
        "Helmet": {"fire_res": 14, "cold_res": 14, "lightning_res": 0, "chaos_res": 0, "str": 0, "dex": 0, "int": 12, "spirit": 0, "life": 62, "es": 64},
        "Belt": {"fire_res": 0, "cold_res": 12, "lightning_res": 12, "chaos_res": 0, "str": 16, "dex": 0, "int": 0, "spirit": 0, "life": 78, "es": 0},
        "Gloves": {"fire_res": 16, "cold_res": 0, "lightning_res": 16, "chaos_res": 0, "str": 0, "dex": 18, "int": 0, "spirit": 0, "life": 64, "es": 48},
        "Weapon 1": {"fire_res": 0, "cold_res": 0, "lightning_res": 0, "chaos_res": 0, "str": 0, "dex": 12, "int": 0, "spirit": 0, "life": 0, "es": 0},
        "Amulet": {"fire_res": 14, "cold_res": 14, "lightning_res": 0, "chaos_res": 0, "str": 14, "dex": 14, "int": 14, "spirit": 30, "life": 56, "es": 42},
        "Body Armour": {"fire_res": 10, "cold_res": 19, "lightning_res": 19, "chaos_res": 0, "str": 0, "dex": 0, "int": 0, "spirit": 0, "life": 112, "es": 265},
        "Ring 1": {"fire_res": 0, "cold_res": 0, "lightning_res": 21, "chaos_res": 22, "str": 0, "dex": 18, "int": 12, "spirit": 0, "life": 68, "es": 0},
        "Weapon 2": {"fire_res": 0, "cold_res": 0, "lightning_res": 0, "chaos_res": 0, "str": 0, "dex": 0, "int": 0, "spirit": 0, "life": 0, "es": 0},
    }


# ---------------------------------------------------------------------------
# Real PoB2 XML Fast Auditor (< 15ms, Pure ElementTree)
# ---------------------------------------------------------------------------

def _score_slot_weakness(slot: str, item_name: str, base_type: str, detail: Dict[str, Any], level: int) -> Tuple[int, List[str]]:
    """Calculate deterministic weakness score (0..100, higher = weaker) & PT-BR bottleneck tags."""
    if not item_name and not base_type:
        return 96, ["Slot vazio — prioridade máxima"]

    score = 45
    tags: List[str] = []
    life = int(detail.get("life") or 0)
    es = int(detail.get("es") or 0)
    ar = int(detail.get("ar") or 0)
    ev = int(detail.get("ev") or 0)
    ele_res = int(detail.get("ele_res") or 0)
    chaos_res = int(detail.get("chaos_res") or 0)
    ms = int(detail.get("move_speed") or 0)
    ilvl = int(detail.get("ilvl") or 0)
    rarity = str(detail.get("rarity") or "RARE").upper()

    is_weapon = slot in ("Weapon 1", "Weapon 2")
    is_armour = slot in ("Helmet", "Body Armour", "Gloves", "Boots")
    is_jewellery = slot in ("Amulet", "Ring 1", "Ring 2", "Belt")

    if rarity in ("NORMAL", "MAGIC"):
        score += 28
        tags.append(f"Raridade {rarity.title()} (poucos mods)")

    if ilvl > 0 and level >= 70 and ilvl < 75:
        score += 12
        tags.append(f"Item Level baixo ({ilvl})")

    if is_weapon:
        mod_n = len(detail.get("mods") or [])
        if mod_n <= 3:
            score += 25
            tags.append("Poucos mods ofensivos na arma")
        elif mod_n <= 4:
            score += 12
            tags.append("Espaço para mais DPS/Crit na arma")
        else:
            score -= 6
            tags.append("Arma principal com potencial de escala")
    else:
        if life < 50 and es < 120:
            score += 16
            tags.append(f"Vida baixa ({life})")
        elif life >= 95 or es >= 250:
            score -= 10

        if ele_res < 30:
            score += 15
            tags.append(f"Ele Res baixa ({ele_res}%)")
        elif ele_res >= 75:
            score -= 12

        if chaos_res <= 0:
            score += 8
            tags.append("Sem Chaos Res")
        elif chaos_res >= 20:
            score -= 8

        if slot == "Boots":
            if ms < 25:
                score += 18
                tags.append(f"Move Speed baixo ({ms}%)")
            elif ms >= 30:
                score -= 8

        if is_armour:
            total_def = ar + ev + es * 2
            target_def = 950 if slot == "Body Armour" else 360
            if total_def < target_def * 0.65:
                score += 14
                tags.append("Defesa base baixa (T2/T3)")
            elif total_def >= target_def * 1.25:
                score -= 10

        if is_jewellery and slot == "Belt" and life < 70:
            score += 8
            tags.append("Cinto com Vida abaixo do ideal")

    if not tags:
        tags.append("Slot sólido (ganho incremental)")

    clamped = max(15, min(98, int(round(score))))
    return clamped, tags[:3]


def _extract_xml_equipped_details(root: ET.Element) -> Dict[str, Dict[str, Any]]:
    """Parse `<Items>` from a PoB2 XML directly into per-slot name, base, and detailed stats."""
    items_el = root.find("Items")
    if items_el is None:
        return {}

    active_set_id = items_el.attrib.get("activeItemSet", "1")
    items_by_id: Dict[str, str] = {}
    for it in items_el.findall("Item"):
        iid = it.attrib.get("id")
        if iid:
            items_by_id[iid] = (it.text or "").strip()

    target_set = None
    for iset in items_el.findall("ItemSet"):
        if iset.attrib.get("id") == active_set_id:
            target_set = iset
            break
    if target_set is None:
        target_set = items_el.find("ItemSet")

    # Fallback: some minimal/synthetic PoB XMLs place <Slot> directly under <Items>
    slot_elements = list(target_set.findall("Slot")) if target_set is not None else list(items_el.findall("Slot"))
    if not slot_elements:
        slot_elements = list(items_el.findall("Slot"))

    equipped: Dict[str, Dict[str, Any]] = {}
    for sl in slot_elements:
        sname = (sl.attrib.get("name") or "").strip()
        iid = (sl.attrib.get("itemId") or "0").strip()
        if not sname or iid == "0" or iid not in items_by_id:
            continue
        raw = items_by_id[iid]
        lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
        rarity_line = lines[0].lower() if lines else ""
        title = lines[1] if len(lines) > 1 and rarity_line.startswith("rarity:") else (lines[0] if lines else "")
        base_ln = lines[2] if len(lines) > 2 and rarity_line.startswith("rarity:") else ""
        if base_ln.lower().startswith(("unique id:", "item level:", "crafted:", "quality:", "sockets:", "levelreq:", "implicits:")):
            base_ln = title
        detail = _parse_item_detailed_stats(raw)
        equipped[sname] = {
            "name": title,
            "base": base_ln or title,
            "raw": raw,
            "detail": detail,
        }
    return equipped


def _extract_main_skill_from_xml(root: ET.Element, build_el: ET.Element) -> str:
    """Resolve active main skill name from PoB2 XML `<Skills>`."""
    main_group_idx = 1
    try:
        main_group_idx = max(1, int(float(build_el.attrib.get("mainSocketGroup") or 1)))
    except Exception:
        main_group_idx = 1

    skills_el = root.find("Skills")
    if skills_el is None:
        return "Main Skill"

    active_set_id = skills_el.attrib.get("activeSkillSet", "1")
    skill_set = None
    for ss in skills_el.findall("SkillSet"):
        if ss.attrib.get("id") == active_set_id:
            skill_set = ss
            break
    if skill_set is None:
        skill_set = skills_el.find("SkillSet") or skills_el

    skill_groups = list(skill_set.findall("Skill"))
    if not skill_groups:
        return "Main Skill"

    target = skill_groups[main_group_idx - 1] if main_group_idx <= len(skill_groups) else skill_groups[0]
    gems = list(target.findall("Gem"))
    if not gems:
        return (target.attrib.get("label") or "Main Skill").strip() or "Main Skill"

    main_active = 1
    try:
        main_active = max(1, int(float(target.attrib.get("mainActiveSkill") or 1)))
    except Exception:
        main_active = 1

    active_gems = [
        g for g in gems
        if str(g.attrib.get("enabled", "true")).lower() != "false"
        and "support" not in str(g.attrib.get("gemId", "")).lower()
        and "support" not in str(g.attrib.get("nameSpec", "")).lower()
    ]
    chosen = active_gems[main_active - 1] if active_gems and main_active <= len(active_gems) else (active_gems[0] if active_gems else gems[0])
    name = (chosen.attrib.get("nameSpec") or chosen.attrib.get("skillId") or "Main Skill").strip()
    return name or "Main Skill"


def audit_build(build_path: str) -> Dict[str, Any]:
    """
    Audit either the built-in Demo Assassin build or any real PoB2 `.xml` file.
    Executes in < 15ms via direct ElementTree parsing (zero LuaJIT startup overhead).
    """
    if _is_demo_path(build_path):
        return _build_demo_audit()

    path_str = str(build_path).strip()
    if not os.path.isfile(path_str):
        raise FileNotFoundError(f"Arquivo de build PoB2 não encontrado: {path_str}")

    try:
        tree = ET.parse(path_str)
        root = tree.getroot()
    except ET.ParseError as exc:
        raise ValueError(f"XML de build PoB2 inválido: {exc}") from exc

    build_el = root.find("Build")
    if build_el is None:
        raise ValueError("XML não contém elemento <Build> válido do PoB2.")

    stats_map: Dict[str, float] = {}
    for ps in build_el.findall("PlayerStat"):
        sname = (ps.attrib.get("stat") or "").strip()
        sval = ps.attrib.get("value")
        if sname and sval is not None:
            try:
                stats_map[sname] = float(sval)
            except ValueError:
                pass

    def _stat(*keys: str, default: float = 0.0) -> float:
        for k in keys:
            if k in stats_map:
                return stats_map[k]
        return default

    level = max(1, int(round(float(build_el.attrib.get("level") or _stat("Level", default=1.0) or 1))))
    cls_name = (build_el.attrib.get("className") or "").strip()
    asc_name = (build_el.attrib.get("ascendClassName") or "").strip()
    if cls_name and asc_name and asc_name.lower() != "none":
        class_display = f"{cls_name} ({asc_name})"
    else:
        class_display = asc_name if (asc_name and asc_name.lower() != "none") else (cls_name or "Exile")

    build_name = Path(path_str).stem
    main_skill = _extract_main_skill_from_xml(root, build_el)

    full_dps = round(
        max(0.0, _stat("FullDPS", "CombinedDPS", "TotalDPS", "WithPoisonDPS", "WithIgniteDPS", "WithBleedDPS", "AverageDamage")),
        1,
    )
    life = max(0, int(round(_stat("Life"))))
    es = max(0, int(round(_stat("EnergyShield"))))
    ehp = round(max(0.0, _stat("TotalEHP", default=float(life + es))), 1)
    spirit = max(0, int(round(_stat("Spirit", "SpiritUnreserved"))))

    res_fire = int(round(_stat("FireResist")))
    res_cold = int(round(_stat("ColdResist")))
    res_light = int(round(_stat("LightningResist")))
    res_chaos = int(round(_stat("ChaosResist")))

    attr_str = max(0, int(round(_stat("Str"))))
    attr_dex = max(0, int(round(_stat("Dex"))))
    attr_int = max(0, int(round(_stat("Int"))))

    max_hits = {
        "phys": max(0, int(round(_stat("PhysicalMaximumHitTaken", default=float(life + es))))),
        "fire": max(0, int(round(_stat("FireMaximumHitTaken", default=float(life + es))))),
        "cold": max(0, int(round(_stat("ColdMaximumHitTaken", default=float(life + es))))),
        "lightning": max(0, int(round(_stat("LightningMaximumHitTaken", default=float(life + es))))),
        "chaos": max(0, int(round(_stat("ChaosMaximumHitTaken", default=float(life + es))))),
    }

    equipped = _extract_xml_equipped_details(root)
    if spirit <= 0:
        item_spirit = sum(int((v.get("detail") or {}).get("spirit") or 0) for v in equipped.values())
        if item_spirit > 0:
            spirit = item_spirit

    slot_entries: List[Dict[str, Any]] = []
    for slot_name in OPTIMIZABLE_SLOTS:
        eq = equipped.get(slot_name) or {}
        det = eq.get("detail") or {}
        iname = str(eq.get("name") or "")
        btype = str(eq.get("base") or "")
        w_score, tags = _score_slot_weakness(slot_name, iname, btype, det, level)
        slot_entries.append({
            "slot": slot_name,
            "item_name": iname or "(Vazio)",
            "base_type": btype or "-",
            "weakness_score": w_score,
            "bottleneck_tags": tags,
            "stats": {
                "ar": int(det.get("ar") or 0),
                "ev": int(det.get("ev") or 0),
                "es": int(det.get("es") or 0),
                "life": int(det.get("life") or 0),
                "ele_res": int(det.get("ele_res") or 0),
                "chaos_res": int(det.get("chaos_res") or 0),
            },
        })

    slot_entries.sort(key=lambda s: (-s["weakness_score"], OPTIMIZABLE_SLOTS.index(s["slot"])))

    # Build-wide bottlenecks in PT-BR
    bottlenecks_pt: List[str] = []
    for elem_lbl, elem_val in (("Fire", res_fire), ("Cold", res_cold), ("Lightning", res_light)):
        if elem_val < 75:
            bottlenecks_pt.append(
                f"{elem_lbl} Resistance abaixo do cap ({elem_val}% / 75%) — prioridade crítica para sobreviver em mapas."
            )
    if res_chaos < 25:
        bottlenecks_pt.append(
            f"Chaos Resistance baixa ({res_chaos}%) — vulnerável a venenos e mods Extra Chaos."
        )
    if (life + es) < 2800 and level >= 75:
        bottlenecks_pt.append(
            f"Pool de Vida+ES reduzido ({life + es}) para o nível {level}."
        )
    if slot_entries and slot_entries[0]["weakness_score"] >= 70:
        top_weak = ", ".join(s["slot"] for s in slot_entries[:3] if s["weakness_score"] >= 65)
        bottlenecks_pt.append(
            f"Slots mais fracos identificados para upgrade imediato: {top_weak}."
        )
    if not bottlenecks_pt:
        bottlenecks_pt.append(
            "Defesas base equilibradas — foco em escalar DPS mantendo resistências e atributos travados."
        )

    return {
        "build_path": path_str,
        "is_demo": False,
        "name": build_name,
        "class_name": class_display,
        "level": level,
        "main_skill": main_skill,
        "full_dps": full_dps,
        "ehp": ehp,
        "life": life,
        "es": es,
        "spirit": spirit,
        "resistances": {
            "fire": res_fire,
            "cold": res_cold,
            "lightning": res_light,
            "chaos": res_chaos,
        },
        "attributes": {
            "str": attr_str,
            "dex": attr_dex,
            "int": attr_int,
        },
        "max_hits": max_hits,
        "bottlenecks_pt": bottlenecks_pt[:4],
        "slots": slot_entries,
    }


# ---------------------------------------------------------------------------
# Deterministic Multi-Slot Constraint Knapsack Solver (Core Domino-Effect Engine)
# ---------------------------------------------------------------------------

def _extract_before_stats(audit: Dict[str, Any]) -> Dict[str, Any]:
    res = audit.get("resistances") or {}
    attrs = audit.get("attributes") or {}
    return {
        "full_dps": round(float(audit.get("full_dps") or 0.0), 1),
        "ehp": round(float(audit.get("ehp") or 0.0), 1),
        "life": int(audit.get("life") or 0),
        "es": int(audit.get("es") or 0),
        "spirit": int(audit.get("spirit") or 0),
        "resistances": {
            "fire": int(res.get("fire") or 0),
            "cold": int(res.get("cold") or 0),
            "lightning": int(res.get("lightning") or 0),
            "chaos": int(res.get("chaos") or 0),
        },
        "attributes": {
            "str": int(attrs.get("str") or 0),
            "dex": int(attrs.get("dex") or 0),
            "int": int(attrs.get("int") or 0),
        },
    }


def _normalize_candidate_item(raw: Dict[str, Any], slot: str, rates: Dict[str, Any], materials: Dict[str, float]) -> Dict[str, Any]:
    """Ensure every candidate conforms strictly to the cart item schema."""
    res_d = raw.get("res_deltas") or {}
    attr_d = raw.get("attr_deltas") or {}
    price_div = round(max(0.05, float(raw.get("price_div") or 0.0)), 2)
    mods = [str(m) for m in (raw.get("mods") or []) if str(m).strip()]
    item_name = str(raw.get("item_name") or raw.get("name") or f"Upgrade {slot}")
    base_type = str(raw.get("base_type") or slot)

    bvc = raw.get("buy_vs_craft")
    if not isinstance(bvc, dict) or bvc.get("verdict") not in ("COMPRAR", "CRAFTAR"):
        bvc = evaluate_buy_vs_craft(
            slot=slot,
            item_name=item_name,
            base_type=base_type,
            market_div=price_div,
            mods=mods,
            rarity=str(raw.get("rarity") or "RARE"),
            materials=materials,
        )
    else:
        bvc = {
            "verdict": str(bvc["verdict"]),
            "craft_est_div": round(float(bvc.get("craft_est_div") or price_div), 2),
            "reason_pt": str(bvc.get("reason_pt") or ""),
        }

    league = str(rates.get("league") or _DEFAULT_LEAGUE)
    is_simulated = bool(raw.get("is_simulated", False))
    rarity = str(raw.get("rarity") or "RARE").strip().upper()
    live_item_key = str(raw.get("live_item_key") or "").strip()
    seller = str(raw.get("seller") or "").strip()
    trade_url = str(raw.get("trade_url") or "").strip() or _build_trade2_search_url(
        league,
        slot=slot,
        base_type=base_type,
        max_price_div=price_div,
        rarity=rarity,
    )
    price_text = str(raw.get("price_text") or "").strip() or _format_price_text(price_div, rates)
    raw_whisper = str(raw.get("whisper") or "").strip()
    whisper = raw_whisper or (
        f"@PoE2Trader Hi, I would like to buy your {item_name} {base_type} listed for {price_text} in {league}"
        if is_simulated
        else ""
    )

    return {
        "slot": slot,
        "item_name": item_name,
        "base_type": base_type,
        "rarity": rarity,
        "price_div": price_div,
        "price_text": price_text,
        "dps_delta_pct": round(float(raw.get("dps_delta_pct") or 0.0), 2),
        "ehp_delta_pct": round(float(raw.get("ehp_delta_pct") or 0.0), 2),
        "res_deltas": {
            "fire": int(res_d.get("fire") or 0),
            "cold": int(res_d.get("cold") or 0),
            "lightning": int(res_d.get("lightning") or 0),
            "chaos": int(res_d.get("chaos") or 0),
        },
        "attr_deltas": {
            "str": int(attr_d.get("str") or 0),
            "dex": int(attr_d.get("dex") or 0),
            "int": int(attr_d.get("int") or 0),
        },
        "spirit_delta": int(raw.get("spirit_delta") or 0),
        "trade_url": trade_url,
        "is_simulated": is_simulated,
        "live_item_key": live_item_key,
        "seller": seller,
        "whisper": whisper,
        "buy_vs_craft": bvc,
        "mods": mods,
        # Internal optional deltas for accurate before->after Life/ES projection
        "_life_delta": int(raw.get("life_delta") or raw.get("_life_delta") or 0),
        "_es_delta": int(raw.get("es_delta") or raw.get("_es_delta") or 0),
        "_raw_live": raw.get("_raw_live"),
        "_slot_trade_url": raw.get("_slot_trade_url") or trade_url,
    }


def _strip_internal_fields(item: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in item.items() if not k.startswith("_")}


def _prune_candidates_per_slot(
    candidates: List[Dict[str, Any]],
    budget_div: float,
    max_keep: int = 7,
) -> List[Dict[str, Any]]:
    """
    Keep all affordable candidates up to `max_keep` while ALWAYS preserving:
    - highest DPS, highest EHP, best balanced, cheapest, and top res/attr/spirit rescue items.
    """
    affordable = [c for c in candidates if c["price_div"] <= budget_div + 1e-9]
    if len(affordable) <= max_keep:
        return affordable

    chosen_indices: List[int] = []

    def _pick(key_fn: Callable[[Dict[str, Any]], float]) -> None:
        best_i = max(range(len(affordable)), key=lambda i: key_fn(affordable[i]))
        if best_i not in chosen_indices:
            chosen_indices.append(best_i)

    _pick(lambda c: c["dps_delta_pct"])
    _pick(lambda c: c["ehp_delta_pct"])
    _pick(lambda c: 0.6 * c["dps_delta_pct"] + 0.55 * c["ehp_delta_pct"])
    _pick(lambda c: c["res_deltas"]["fire"] + c["res_deltas"]["lightning"] + c["res_deltas"]["cold"])
    _pick(lambda c: c["res_deltas"]["chaos"] * 2 + c["attr_deltas"]["str"] + c["spirit_delta"])
    _pick(lambda c: -c["price_div"])

    # Fill remaining slots by balanced efficiency
    ranked_rest = sorted(
        range(len(affordable)),
        key=lambda i: (0.6 * affordable[i]["dps_delta_pct"] + 0.55 * affordable[i]["ehp_delta_pct"]) / max(0.3, affordable[i]["price_div"]),
        reverse=True,
    )
    for idx in ranked_rest:
        if len(chosen_indices) >= max_keep:
            break
        if idx not in chosen_indices:
            chosen_indices.append(idx)

    return [affordable[i] for i in chosen_indices]


def _evaluate_combo(
    combo: Sequence[Dict[str, Any]],
    before: Dict[str, Any],
    budget_div: float,
    goal: str,
    min_ele_res: int,
    min_chaos_res: int,
    keep_attributes: bool,
    keep_spirit: bool,
    required_attrs: Dict[str, int],
) -> Dict[str, Any]:
    """Deterministically evaluate a multi-slot item combination against all hard constraints."""
    total_cost = round(sum(c["price_div"] for c in combo), 2)

    # Multiplicative scaling across distinct slots (equals exact delta for 1 item)
    dps_mult = 1.0
    ehp_mult = 1.0
    for c in combo:
        dps_mult *= max(0.05, 1.0 + c["dps_delta_pct"] / 100.0)
        ehp_mult *= max(0.05, 1.0 + c["ehp_delta_pct"] / 100.0)
    net_dps_pct = round((dps_mult - 1.0) * 100.0, 2)
    net_ehp_pct = round((ehp_mult - 1.0) * 100.0, 2)

    b_res = before["resistances"]
    b_attr = before["attributes"]

    after_res = {
        "fire": b_res["fire"] + sum(c["res_deltas"]["fire"] for c in combo),
        "cold": b_res["cold"] + sum(c["res_deltas"]["cold"] for c in combo),
        "lightning": b_res["lightning"] + sum(c["res_deltas"]["lightning"] for c in combo),
        "chaos": b_res["chaos"] + sum(c["res_deltas"]["chaos"] for c in combo),
    }
    after_attr = {
        "str": b_attr["str"] + sum(c["attr_deltas"]["str"] for c in combo),
        "dex": b_attr["dex"] + sum(c["attr_deltas"]["dex"] for c in combo),
        "int": b_attr["int"] + sum(c["attr_deltas"]["int"] for c in combo),
    }
    after_spirit = before["spirit"] + sum(c["spirit_delta"] for c in combo)

    # Project Life & ES cleanly
    life_delta = sum(c.get("_life_delta", 0) for c in combo)
    es_delta = sum(c.get("_es_delta", 0) for c in combo)
    if life_delta == 0 and net_ehp_pct != 0 and before["life"] > 0:
        life_delta = int(round(before["life"] * (net_ehp_pct / 100.0) * 0.45))
    if es_delta == 0 and net_ehp_pct != 0 and before["es"] > 0:
        es_delta = int(round(before["es"] * (net_ehp_pct / 100.0) * 0.45))

    after_life = max(1, before["life"] + life_delta)
    after_es = max(0, before["es"] + es_delta)
    after_dps = round(before["full_dps"] * dps_mult, 1)
    after_ehp = round(before["ehp"] * ehp_mult, 1)

    # Check every user constraint strictly
    violations: List[str] = []
    deficit_score = 0.0

    for elem_key, elem_lbl in (("fire", "Fire"), ("cold", "Cold"), ("lightning", "Lightning")):
        if after_res[elem_key] < min_ele_res:
            shortfall = min_ele_res - after_res[elem_key]
            deficit_score += shortfall * 4.0
            violations.append(f"{elem_lbl} Res {after_res[elem_key]}% (< {min_ele_res}%)")

    if after_res["chaos"] < min_chaos_res:
        shortfall = min_chaos_res - after_res["chaos"]
        deficit_score += shortfall * 3.0
        violations.append(f"Chaos Res {after_res['chaos']}% (< {min_chaos_res}%)")

    if keep_attributes:
        for ak, albl in (("str", "STR"), ("dex", "DEX"), ("int", "INT")):
            req_v = required_attrs[ak]
            if after_attr[ak] < req_v:
                shortfall = req_v - after_attr[ak]
                deficit_score += shortfall * 3.5
                violations.append(f"{albl} {after_attr[ak]} (< {req_v})")

    if keep_spirit and after_spirit < before["spirit"]:
        shortfall = before["spirit"] - after_spirit
        deficit_score += shortfall * 5.0
        violations.append(f"Spirit {after_spirit} (< {before['spirit']})")

    constraints_ok = len(violations) == 0

    # Objective scoring
    cost_ratio = total_cost / max(0.5, budget_div)
    chaos_bonus = max(0, after_res["chaos"] - b_res["chaos"]) * 0.05

    if goal == "dps":
        obj_score = 1.0 * net_dps_pct + 0.18 * net_ehp_pct + chaos_bonus - 0.15 * cost_ratio
    elif goal == "ehp":
        obj_score = 0.18 * net_dps_pct + 1.0 * net_ehp_pct + chaos_bonus * 1.4 - 0.15 * cost_ratio
    elif goal == "value":
        gain = max(0.0, 0.62 * net_dps_pct + 0.58 * net_ehp_pct)
        obj_score = (gain / max(0.6, total_cost)) * 4.5 + 0.15 * gain
    else:
        # balanced
        obj_score = 0.62 * net_dps_pct + 0.58 * net_ehp_pct + chaos_bonus - 0.12 * cost_ratio

    # Slight tie-break bonus if the cart actually fixes a broken stat vs. keeping 0 items
    if not combo:
        obj_score -= 0.01

    return {
        "combo": list(combo),
        "total_cost_div": total_cost,
        "budget_remaining_div": round(max(0.0, budget_div - total_cost), 2),
        "net_dps_pct": net_dps_pct,
        "net_ehp_pct": net_ehp_pct,
        "after_stats": {
            "full_dps": after_dps,
            "ehp": after_ehp,
            "life": after_life,
            "es": after_es,
            "spirit": after_spirit,
            "resistances": after_res,
            "attributes": after_attr,
        },
        "constraints_ok": constraints_ok,
        "violations": violations,
        "deficit_score": deficit_score,
        "obj_score": obj_score,
    }


def _build_cart_dict(
    eval_res: Dict[str, Any],
    before: Dict[str, Any],
    label: str,
    min_ele_res: int,
    min_chaos_res: int,
    keep_attributes: bool,
    keep_spirit: bool,
    extra_note_pt: str = "",
) -> Dict[str, Any]:
    items = [_strip_internal_fields(it) for it in eval_res["combo"]]
    savings = round(
        sum(
            max(0.0, it["price_div"] - float((it.get("buy_vs_craft") or {}).get("craft_est_div") or it["price_div"]))
            for it in items
            if (it.get("buy_vs_craft") or {}).get("verdict") == "CRAFTAR"
        ),
        2,
    )

    after_res = eval_res["after_stats"]["resistances"]
    after_attr = eval_res["after_stats"]["attributes"]
    after_sp = eval_res["after_stats"]["spirit"]

    if eval_res["constraints_ok"]:
        # Detect if domino-effect compensation happened (an item dropped a res/attr and another rescued it!)
        rescued_notes: List[str] = []
        for elem, lbl in (("fire", "Fire"), ("cold", "Cold"), ("lightning", "Lightning")):
            has_neg = any(it["res_deltas"][elem] < 0 for it in items)
            has_pos = any(it["res_deltas"][elem] > 0 for it in items)
            if has_neg and has_pos:
                rescued_notes.append(f"{lbl} Res compensada ({after_res[elem]}%)")
        if keep_attributes:
            for ak, albl in (("str", "STR"), ("dex", "DEX"), ("int", "INT")):
                has_neg = any(it["attr_deltas"][ak] < 0 for it in items)
                has_pos = any(it["attr_deltas"][ak] > 0 for it in items)
                if has_neg and has_pos:
                    rescued_notes.append(f"{albl} preservada ({after_attr[ak]})")

        if rescued_notes:
            summary = (
                f"100% das restrições cumpridas (Ele >= {min_ele_res}%, Chaos >= {min_chaos_res}%"
                f"{', Atributos intactos' if keep_attributes else ''}"
                f"{f', Spirit {after_sp}' if keep_spirit else ''}). "
                f"Efeito Dominó resolvido: {', '.join(rescued_notes)}."
            )
        else:
            summary = (
                f"100% das restrições cumpridas: Fire {after_res['fire']}% / Cold {after_res['cold']}% / "
                f"Light {after_res['lightning']}% / Chaos {after_res['chaos']}%"
                f"{' | Atributos preservados' if keep_attributes else ''}"
                f"{f' | Spirit {after_sp}' if keep_spirit else ''}."
            )
    else:
        summary = (
            f"Orçamento insuficiente para fechar todas as travas: {', '.join(eval_res['violations'])}. "
            f"Aumente o budget ou relaxe o piso de resistências."
        )

    if extra_note_pt:
        summary = f"{summary} ({extra_note_pt})"

    return {
        "label": label,
        "items": items,
        "total_cost_div": eval_res["total_cost_div"],
        "budget_remaining_div": eval_res["budget_remaining_div"],
        "net_dps_pct": eval_res["net_dps_pct"],
        "net_ehp_pct": eval_res["net_ehp_pct"],
        "before_stats": copy.deepcopy(before),
        "after_stats": eval_res["after_stats"],
        "constraints_ok": eval_res["constraints_ok"],
        "constraint_summary_pt": summary,
        "buy_vs_craft_savings_div": savings,
    }


def solve_multi_slot_cart(
    audit: Dict[str, Any],
    candidates_by_slot: Dict[str, List[Dict[str, Any]]],
    budget_div: float = 10.0,
    goal: str = "balanced",
    min_ele_res: int = 75,
    min_chaos_res: int = 0,
    keep_attributes: bool = True,
    keep_spirit: bool = True,
    max_items: int = 4,
    label: str = "",
    exclude_signatures: Optional[set] = None,
    extra_note_pt: str = "",
) -> Dict[str, Any]:
    """
    Deterministic Multi-Choice Constraint Knapsack Solver across 1-, 2-, 3-, and 4-item
    combinations (at most 1 item per slot, sum(price_div) <= budget_div).

    MATHEMATICALLY ENFORCES:
    - after.fire >= min_ele_res, after.cold >= min_ele_res, after.lightning >= min_ele_res
    - after.chaos >= min_chaos_res
    - if keep_attributes: after.str >= req_str, after.dex >= req_dex, after.int >= req_int
    - if keep_spirit: after.spirit >= before.spirit

    Any single high-DPS item that breaks a resistance/attribute/spirit constraint is
    strictly rejected in favor of a paired multi-slot combination that satisfies all caps!
    """
    budget = max(0.5, float(budget_div or 10.0))
    before = _extract_before_stats(audit)
    req_attrs = audit.get("required_attributes") or before["attributes"]
    required_attrs = {
        "str": int(req_attrs.get("str", before["attributes"]["str"])),
        "dex": int(req_attrs.get("dex", before["attributes"]["dex"])),
        "int": int(req_attrs.get("int", before["attributes"]["int"])),
    }

    rates = _get_economy_rates()
    materials = _get_crafting_material_prices_div()

    # Normalize & prune per-slot candidates while preserving rescue/bridge items
    slot_names: List[str] = []
    slot_pools: List[List[Dict[str, Any]]] = []
    for sname, raw_list in candidates_by_slot.items():
        if not raw_list:
            continue
        norm_list = [_normalize_candidate_item(c, sname, rates, materials) for c in raw_list]
        pruned = _prune_candidates_per_slot(norm_list, budget, max_keep=6)
        if pruned:
            slot_names.append(sname)
            slot_pools.append(pruned)

    # Cap to top 6 slots to keep combinatorial search blazing fast (< 30ms)
    if len(slot_names) > 6:
        slot_names = slot_names[:6]
        slot_pools = slot_pools[:6]

    excluded = exclude_signatures or set()
    best_feasible: Optional[Dict[str, Any]] = None
    best_infeasible: Optional[Dict[str, Any]] = None

    def _signature(combo: Sequence[Dict[str, Any]]) -> Tuple[Tuple[str, str], ...]:
        return tuple(sorted((c["slot"], c["item_name"]) for c in combo))

    def _consider(combo: Sequence[Dict[str, Any]]) -> None:
        nonlocal best_feasible, best_infeasible
        sig = _signature(combo)
        if sig in excluded and combo:
            return
        ev = _evaluate_combo(
            combo=combo,
            before=before,
            budget_div=budget,
            goal=goal,
            min_ele_res=min_ele_res,
            min_chaos_res=min_chaos_res,
            keep_attributes=keep_attributes,
            keep_spirit=keep_spirit,
            required_attrs=required_attrs,
        )
        if ev["constraints_ok"]:
            if best_feasible is None or ev["obj_score"] > best_feasible["obj_score"]:
                best_feasible = ev
        else:
            if best_infeasible is None:
                best_infeasible = ev
            else:
                # Minimize constraint deficit first, then maximize objective score
                if ev["deficit_score"] < best_infeasible["deficit_score"] - 1e-6:
                    best_infeasible = ev
                elif abs(ev["deficit_score"] - best_infeasible["deficit_score"]) <= 1e-6 and ev["obj_score"] > best_infeasible["obj_score"]:
                    best_infeasible = ev

    # Always consider empty cart (keep current gear) as baseline
    _consider(())

    # Exhaustively evaluate all 1-, 2-, 3-, and 4-item combinations with branch-and-bound budget pruning
    n_slots = len(slot_pools)
    k_max = min(max(1, int(max_items)), n_slots)

    # Pre-sort each slot pool by ascending price for instant branch-and-bound pruning
    sorted_pools = [sorted(pool, key=lambda c: c["price_div"]) for pool in slot_pools]

    for k in range(1, k_max + 1):
        for slot_idx_tuple in itertools.combinations(range(n_slots), k):
            pools_k = [sorted_pools[idx] for idx in slot_idx_tuple]
            # Quick lower-bound check: cheapest item in each chosen slot must fit budget
            min_sum = sum(p[0]["price_div"] for p in pools_k)
            if min_sum > budget + 1e-9:
                continue

            if k == 1:
                for c0 in pools_k[0]:
                    if c0["price_div"] > budget + 1e-9:
                        break
                    _consider((c0,))
            elif k == 2:
                p0, p1 = pools_k
                min1 = p1[0]["price_div"]
                for c0 in p0:
                    cost0 = c0["price_div"]
                    if cost0 + min1 > budget + 1e-9:
                        break
                    for c1 in p1:
                        if cost0 + c1["price_div"] > budget + 1e-9:
                            break
                        _consider((c0, c1))
            elif k == 3:
                p0, p1, p2 = pools_k
                min1, min2 = p1[0]["price_div"], p2[0]["price_div"]
                for c0 in p0:
                    cost0 = c0["price_div"]
                    if cost0 + min1 + min2 > budget + 1e-9:
                        break
                    for c1 in p1:
                        cost01 = cost0 + c1["price_div"]
                        if cost01 + min2 > budget + 1e-9:
                            break
                        for c2 in p2:
                            if cost01 + c2["price_div"] > budget + 1e-9:
                                break
                            _consider((c0, c1, c2))
            else:
                # General k >= 4 with recursive branch-and-bound
                suffix_mins = [0.0] * (k + 1)
                for i in range(k - 1, -1, -1):
                    suffix_mins[i] = suffix_mins[i + 1] + pools_k[i][0]["price_div"]

                acc: List[Dict[str, Any]] = []

                def _dfs(pos: int, cur_cost: float) -> None:
                    if pos == k:
                        _consider(tuple(acc))
                        return
                    rem_min = suffix_mins[pos + 1]
                    for cand in pools_k[pos]:
                        nc = cur_cost + cand["price_div"]
                        if nc + rem_min > budget + 1e-9:
                            break
                        acc.append(cand)
                        _dfs(pos + 1, nc)
                        acc.pop()

                _dfs(0, 0.0)

    winner = best_feasible if best_feasible is not None else best_infeasible
    assert winner is not None

    default_labels = {
        "dps": "Foco Máximo DPS",
        "ehp": "Foco Sobrevivência (EHP)",
        "balanced": "Combo Ótimo (Balanceado)",
        "value": "Custo-Benefício / Economia",
    }
    cart_label = label or default_labels.get(goal, "Combo Ótimo (Balanceado)")

    return _build_cart_dict(
        eval_res=winner,
        before=before,
        label=cart_label,
        min_ele_res=min_ele_res,
        min_chaos_res=min_chaos_res,
        keep_attributes=keep_attributes,
        keep_spirit=keep_spirit,
        extra_note_pt=extra_note_pt,
    )


# ---------------------------------------------------------------------------
# Instant Mode Slot-Aware Candidate Generator (Demo + Real XML Preview < 0.2s)
# ---------------------------------------------------------------------------

def _generate_instant_candidates(
    audit: Dict[str, Any],
    selected_slots: Sequence[str],
    budget_div: float,
    min_ele_res: int,
    min_chaos_res: int,
) -> Dict[str, List[Dict[str, Any]]]:
    """
    Generate realistic, slot-aware PoE 2 upgrade candidates tailored to the audited
    build's actual stats & weaknesses. Includes deliberate domino-effect trade-offs
    (e.g. high-DPS Ring that loses Fire Res & STR + Boots/Belt/Helmet that rescue them!).
    """
    rates = _get_economy_rates()
    materials = _get_crafting_material_prices_div()
    league = rates["league"]

    res = audit.get("resistances") or {}
    attrs = audit.get("attributes") or {}
    is_demo = bool(audit.get("is_demo"))

    # Scale price tiers gently when user sets a tight budget (< 4 Div) so valid combos exist
    scale = 1.0 if budget_div >= 6.0 else max(0.32, budget_div / 6.5)

    def _p(base_div: float) -> float:
        return round(max(0.25, base_div * scale), 2)

    def _mk(
        slot: str,
        name: str,
        base: str,
        price: float,
        dps_pct: float,
        ehp_pct: float,
        res_d: Dict[str, int],
        attr_d: Dict[str, int],
        spirit_d: int,
        life_d: int,
        es_d: int,
        mods: List[str],
        seller: str,
        rarity: str = "RARE",
    ) -> Dict[str, Any]:
        price_text = _format_price_text(price, rates)
        bvc = evaluate_buy_vs_craft(slot, name, base, price, mods, rarity=rarity, materials=materials)
        return {
            "slot": slot,
            "item_name": name,
            "base_type": base,
            "price_div": price,
            "price_text": price_text,
            "dps_delta_pct": dps_pct,
            "ehp_delta_pct": ehp_pct,
            "res_deltas": {
                "fire": int(res_d.get("fire", 0)),
                "cold": int(res_d.get("cold", 0)),
                "lightning": int(res_d.get("lightning", 0)),
                "chaos": int(res_d.get("chaos", 0)),
            },
            "attr_deltas": {
                "str": int(attr_d.get("str", 0)),
                "dex": int(attr_d.get("dex", 0)),
                "int": int(attr_d.get("int", 0)),
            },
            "spirit_delta": int(spirit_d),
            "life_delta": int(life_d),
            "es_delta": int(es_d),
            "trade_url": _build_trade2_search_url(
                league,
                slot=slot,
                base_type=base,
                max_price_div=price,
                rarity=rarity,
            ),
            "is_simulated": True,
            "whisper": "",
            "buy_vs_craft": bvc,
            "mods": mods,
            "rarity": rarity,
        }

    # Determine which elemental resistance needs the biggest boost on this build
    ele_deficits = {
        "fire": max(0, min_ele_res - int(res.get("fire", 75))),
        "cold": max(0, min_ele_res - int(res.get("cold", 75))),
        "lightning": max(0, min_ele_res - int(res.get("lightning", 75))),
    }
    weakest_ele = max(ele_deficits, key=lambda k: (ele_deficits[k], 1 if k == "lightning" else 0))
    need_chaos = max(0, min_chaos_res - int(res.get("chaos", 0)))

    # Dynamic boost for custom real XML builds with large res holes
    extra_fire = max(0, ele_deficits["fire"])
    extra_cold = max(0, ele_deficits["cold"])
    extra_light = max(0, ele_deficits["lightning"])
    extra_chaos = max(0, need_chaos)

    pool: Dict[str, List[Dict[str, Any]]] = {}

    if "Ring 2" in selected_slots:
        pool["Ring 2"] = [
            # DOMINO-EFFECT STAR: Massive DPS Ring that drops Fire Res by -22% and STR by -12!
            # Alone on Demo Assassin: Fire 76% -> 54% (BROKEN!) & STR 88 -> 76 (BROKEN!).
            # Paired with Fire+STR Boots/Belt/Helmet -> HUGE legal net DPS+EHP!
            _mk(
                "Ring 2", "Brimstone Coil", "Breach Ring", _p(2.9),
                dps_pct=24.8, ehp_pct=2.2,
                res_d={"fire": -22, "cold": 8, "lightning": 0, "chaos": 14},
                attr_d={"str": -12, "dex": 22, "int": 0},
                spirit_d=0, life_d=24, es_d=0,
                mods=[
                    "Adds 18 to 34 Physical Damage to Attacks",
                    "Adds 14 to 48 Lightning Damage to Attacks",
                    "14% increased Attack Speed",
                    "+66 to maximum Life",
                    "+14% to Chaos Resistance",
                    "+22 to Dexterity",
                ],
                seller="NightBlade_Trade",
            ),
            # Balanced Ring (preserves Fire Res, moderate DPS, great value)
            _mk(
                "Ring 2", "Viper Loop", "Amethyst Ring", _p(2.2),
                dps_pct=11.4, ehp_pct=6.8,
                res_d={"fire": 6, "cold": 0, "lightning": 18, "chaos": 21 + min(15, extra_chaos)},
                attr_d={"str": 6, "dex": 12, "int": 0},
                spirit_d=0, life_d=46, es_d=0,
                mods=[
                    "+21% to Chaos Resistance (Implicit)",
                    "Adds 12 to 24 Physical Damage to Attacks",
                    "+88 to maximum Life",
                    "+28% to Fire Resistance",
                    "+18% to Lightning Resistance",
                    "+18 to Strength",
                ],
                seller="AureliaCraft",
            ),
            # Budget Safe Ring
            _mk(
                "Ring 2", "Gale Circle", "Topaz Ring", _p(0.95),
                dps_pct=6.2, ehp_pct=4.5,
                res_d={"fire": 4, "cold": 10 + min(20, extra_cold), "lightning": 28 + min(20, extra_light), "chaos": 0},
                attr_d={"str": 4, "dex": 8, "int": 8},
                spirit_d=0, life_d=34, es_d=0,
                mods=[
                    "+28% to Lightning Resistance (Implicit)",
                    "+76 to maximum Life",
                    "+26% to Fire Resistance",
                    "+16 to Strength",
                    "9% increased Attack Speed",
                ],
                seller="ExileBudget99",
            ),
            # Endgame Mirror-Tier Ring (Craftable candidate!)
            _mk(
                "Ring 2", "Oblivion Band", "Breach Ring", _p(5.8),
                dps_pct=25.4, ehp_pct=5.2,
                res_d={"fire": -10, "cold": 14, "lightning": 16, "chaos": 22},
                attr_d={"str": 8, "dex": 26, "int": 0},
                spirit_d=0, life_d=52, es_d=0,
                mods=[
                    "Adds 22 to 41 Physical Damage to Attacks",
                    "16% increased Attack Speed",
                    "32% increased Elemental Damage with Attacks",
                    "+94 to maximum Life",
                    "+22% to Chaos Resistance",
                    "+20 to Strength",
                ],
                seller="BreachLord_PoE2",
            ),
        ]

    if "Boots" in selected_slots:
        pool["Boots"] = [
            # DOMINO RESCUE BOOTS: Adds +36% Fire Res, +28% Lightning Res, +18 STR, +30% MS!
            _mk(
                "Boots", "Stormstride Greaves", "Sekhema Sandals", _p(2.6),
                dps_pct=4.2, ehp_pct=11.6,
                res_d={
                    "fire": 36 + min(15, extra_fire),
                    "cold": 0,
                    "lightning": 28 + min(20, extra_light),
                    "chaos": 12 + min(15, extra_chaos),
                },
                attr_d={"str": 18, "dex": 6, "int": 0},
                spirit_d=0, life_d=78, es_d=42,
                mods=[
                    "30% increased Movement Speed",
                    "+126 to maximum Life",
                    "+36% to Fire Resistance",
                    "+28% to Lightning Resistance",
                    "+12% to Chaos Resistance",
                    "+18 to Strength",
                ],
                seller="SekhemaRunner",
            ),
            # Pure EHP + Triple Res Tank Boots
            _mk(
                "Boots", "Dreadmarch Treads", "Lizardscale Boots", _p(3.9),
                dps_pct=2.8, ehp_pct=15.4,
                res_d={
                    "fire": 32 + min(20, extra_fire),
                    "cold": 18 + min(20, extra_cold),
                    "lightning": 32 + min(20, extra_light),
                    "chaos": 24 + min(18, extra_chaos),
                },
                attr_d={"str": 22, "dex": 0, "int": 0},
                spirit_d=0, life_d=96, es_d=60,
                mods=[
                    "35% increased Movement Speed",
                    "+144 to maximum Life",
                    "+32% to Fire Resistance",
                    "+32% to Lightning Resistance",
                    "+24% to Chaos Resistance",
                    "+22 to Strength",
                ],
                seller="VaalArmourer",
            ),
            # Budget Rescue Boots
            _mk(
                "Boots", "Cinderstep Slippers", "Laced Boots", _p(1.1),
                dps_pct=1.8, ehp_pct=7.4,
                res_d={
                    "fire": 28 + min(18, extra_fire),
                    "cold": 4 + min(15, extra_cold),
                    "lightning": 22 + min(18, extra_light),
                    "chaos": 0,
                },
                attr_d={"str": 14, "dex": 0, "int": 0},
                spirit_d=0, life_d=58, es_d=20,
                mods=[
                    "25% increased Movement Speed",
                    "+106 to maximum Life",
                    "+28% to Fire Resistance",
                    "+22% to Lightning Resistance",
                    "+14 to Strength",
                ],
                seller="SwiftMapping",
            ),
            # Glass-Cannon Crit Boots (no Fire Res)
            _mk(
                "Boots", "Phantom Stride", "Steeltoe Boots", _p(2.9),
                dps_pct=9.5, ehp_pct=6.1,
                res_d={"fire": 0, "cold": 12, "lightning": 14, "chaos": 0},
                attr_d={"str": 0, "dex": 24, "int": 0},
                spirit_d=0, life_d=64, es_d=30,
                mods=[
                    "35% increased Movement Speed",
                    "24% increased Critical Damage Bonus",
                    "+112 to maximum Life",
                    "+30% to Cold Resistance",
                    "+14% to Lightning Resistance",
                ],
                seller="CritAssassinX",
            ),
        ]

    if "Helmet" in selected_slots:
        pool["Helmet"] = [
            # High EHP + Spirit + Lightning/Fire/Chaos Rescue Helmet
            _mk(
                "Helmet", "Dusk Crown", "Kamasan Tiara", _p(2.5),
                dps_pct=6.4, ehp_pct=13.8,
                res_d={
                    "fire": 18 + min(18, extra_fire),
                    "cold": 10 + min(18, extra_cold),
                    "lightning": 34 + min(20, extra_light),
                    "chaos": 18 + min(18, extra_chaos),
                },
                attr_d={"str": 10, "dex": 0, "int": 14},
                spirit_d=18, life_d=68, es_d=115,
                mods=[
                    "+130 to maximum Life",
                    "+179 to maximum Energy Shield",
                    "+34% to Lightning Resistance",
                    "+32% to Fire Resistance",
                    "+18% to Chaos Resistance",
                    "+18 to Spirit",
                ],
                seller="TiaraSmith_BR",
            ),
            # Offensive Crit + Accuracy Helmet (drops Cold Res slightly)
            _mk(
                "Helmet", "Nightstalker Mask", "Viper Cap", _p(3.6),
                dps_pct=14.6, ehp_pct=8.2,
                res_d={"fire": 8, "cold": -14, "lightning": 24 + min(18, extra_light), "chaos": 15},
                attr_d={"str": 0, "dex": 24, "int": 6},
                spirit_d=0, life_d=52, es_d=70,
                mods=[
                    "34% increased Critical Hit Chance",
                    "+114 to maximum Life",
                    "+22% to Fire Resistance",
                    "+24% to Lightning Resistance",
                    "+15% to Chaos Resistance",
                    "+24 to Dexterity",
                ],
                seller="ShadowMarket",
            ),
            # Budget Resistance Fix Helmet
            _mk(
                "Helmet", "Warden Hood", "Leather Hood", _p(1.0),
                dps_pct=2.2, ehp_pct=8.9,
                res_d={
                    "fire": 16 + min(15, extra_fire),
                    "cold": 12 + min(15, extra_cold),
                    "lightning": 26 + min(20, extra_light),
                    "chaos": 14 + min(12, extra_chaos),
                },
                attr_d={"str": 12, "dex": 0, "int": 4},
                spirit_d=0, life_d=54, es_d=45,
                mods=[
                    "+116 to maximum Life",
                    "+30% to Fire Resistance",
                    "+26% to Cold Resistance",
                    "+26% to Lightning Resistance",
                    "+14% to Chaos Resistance",
                ],
                seller="AtlasCrafter",
            ),
        ]

    if "Belt" in selected_slots:
        pool["Belt"] = [
            # DOMINO RESCUE BELT: Huge Fire + Chaos Res + Strength + 3 Charm Slots!
            _mk(
                "Belt", "Goliath Clasp", "Heavy Belt", _p(2.1),
                dps_pct=3.5, ehp_pct=12.4,
                res_d={
                    "fire": 34 + min(18, extra_fire),
                    "cold": 16 + min(18, extra_cold),
                    "lightning": 20 + min(18, extra_light),
                    "chaos": 25 + min(18, extra_chaos),
                },
                attr_d={"str": 28, "dex": 0, "int": 0},
                spirit_d=0, life_d=94, es_d=0,
                mods=[
                    "+44 to Strength",
                    "+172 to maximum Life",
                    "Has 3 Charm Slots",
                    "+34% to Fire Resistance",
                    "+32% to Lightning Resistance",
                    "+25% to Chaos Resistance",
                ],
                seller="BeltMaster2",
            ),
            # Unique Ingenuity-style DPS Belt (expensive, loses res & STR -> needs pairing!)
            _mk(
                "Belt", "Ingenuity", "Utility Belt", _p(6.4),
                dps_pct=18.5, ehp_pct=3.2,
                res_d={"fire": 0, "cold": -12, "lightning": -12, "chaos": 0},
                attr_d={"str": -16, "dex": 14, "int": 0},
                spirit_d=0, life_d=-20, es_d=0,
                mods=[
                    "62% increased bonuses gained from Equipped Rings",
                    "20% increased Charm Charges gained",
                    "-15% Charm Charges used",
                ],
                seller="RitualKing77",
                rarity="UNIQUE",
            ),
            # Budget Survival Belt
            _mk(
                "Belt", "Ironbound Buckle", "Plate Belt", _p(0.85),
                dps_pct=1.2, ehp_pct=7.6,
                res_d={
                    "fire": 26 + min(15, extra_fire),
                    "cold": 10 + min(15, extra_cold),
                    "lightning": 18 + min(15, extra_light),
                    "chaos": 16 + min(12, extra_chaos),
                },
                attr_d={"str": 16, "dex": 0, "int": 0},
                spirit_d=0, life_d=68, es_d=0,
                mods=[
                    "+146 to maximum Life",
                    "Has 2 Charm Slots",
                    "+26% to Fire Resistance",
                    "+30% to Lightning Resistance",
                    "+16% to Chaos Resistance",
                    "+32 to Strength",
                ],
                seller="HideoutDeals",
            ),
        ]

    if "Gloves" in selected_slots:
        pool["Gloves"] = [
            _mk(
                "Gloves", "Riftfang Wraps", "Intricate Gloves", _p(2.8),
                dps_pct=15.2, ehp_pct=7.1,
                res_d={
                    "fire": 14 + min(12, extra_fire),
                    "cold": 12 + min(12, extra_cold),
                    "lightning": 14 + min(15, extra_light),
                    "chaos": 16 + min(12, extra_chaos),
                },
                attr_d={"str": 8, "dex": 10, "int": 0},
                spirit_d=0, life_d=56, es_d=40,
                mods=[
                    "+2 to Level of all Melee Skills",
                    "15% increased Attack Speed",
                    "Adds 14 to 28 Physical Damage to Attacks",
                    "+120 to maximum Life",
                    "+30% to Fire Resistance",
                    "+16% to Chaos Resistance",
                ],
                seller="GloveForge",
            ),
            _mk(
                "Gloves", "Venomgrip Gauntlets", "Gauze Wraps", _p(1.3),
                dps_pct=8.8, ehp_pct=5.4,
                res_d={"fire": 10, "cold": 16 + min(15, extra_cold), "lightning": 18 + min(15, extra_light), "chaos": 10},
                attr_d={"str": 10, "dex": 6, "int": 0},
                spirit_d=0, life_d=44, es_d=28,
                mods=[
                    "12% increased Attack Speed",
                    "+108 to maximum Life",
                    "+26% to Fire Resistance",
                    "+34% to Lightning Resistance",
                    "+10% to Chaos Resistance",
                ],
                seller="DaggerCraft",
            ),
        ]

    if "Weapon 1" in selected_slots:
        pool["Weapon 1"] = [
            _mk(
                "Weapon 1", "Bloodthorn", "Cinquedea", _p(4.4),
                dps_pct=26.5, ehp_pct=1.2,
                res_d={"fire": 0, "cold": 0, "lightning": 0, "chaos": 0},
                attr_d={"str": 0, "dex": 14, "int": 0},
                spirit_d=0, life_d=0, es_d=0,
                mods=[
                    "158% increased Physical Damage",
                    "Adds 38 to 72 Physical Damage",
                    "22% increased Attack Speed",
                    "+3.1% to Critical Hit Chance",
                    "+3 to Level of all Melee Skills",
                ],
                seller="BladeSmith_PoE2",
            ),
            _mk(
                "Weapon 1", "Eclipse Edge", "Cinquedea", _p(2.4),
                dps_pct=16.4, ehp_pct=0.8,
                res_d={"fire": 0, "cold": 0, "lightning": 0, "chaos": 0},
                attr_d={"str": 0, "dex": 8, "int": 0},
                spirit_d=0, life_d=0, es_d=0,
                mods=[
                    "134% increased Physical Damage",
                    "Adds 28 to 54 Physical Damage",
                    "18% increased Attack Speed",
                    "+2 to Level of all Melee Skills",
                ],
                seller="ShadowBlade88",
            ),
        ]

    if "Amulet" in selected_slots:
        pool["Amulet"] = [
            _mk(
                "Amulet", "Astral Heart", "Solar Amulet", _p(4.2),
                dps_pct=17.2, ehp_pct=9.4,
                res_d={
                    "fire": 12 + min(15, extra_fire),
                    "cold": 12 + min(15, extra_cold),
                    "lightning": 22 + min(15, extra_light),
                    "chaos": 18 + min(15, extra_chaos),
                },
                attr_d={"str": 16, "dex": 16, "int": 16},
                spirit_d=14, life_d=68, es_d=52,
                mods=[
                    "+44 to Spirit",
                    "+2 to Level of all Melee Skills",
                    "+30 to all Attributes",
                    "+124 to maximum Life",
                    "+22% to Lightning Resistance",
                    "+18% to Chaos Resistance",
                ],
                seller="SolarJeweller",
            ),
            # High-DPS Amulet that LOSES Spirit (-30 Spirit!) -> rejected when keep_spirit=True unless Spirit rescued!
            _mk(
                "Amulet", "Razor Talisman", "Jade Amulet", _p(3.1),
                dps_pct=20.8, ehp_pct=2.0,
                res_d={"fire": 0, "cold": 0, "lightning": 12, "chaos": 0},
                attr_d={"str": -14, "dex": 26, "int": -14},
                spirit_d=-30, life_d=30, es_d=0,
                mods=[
                    "+3 to Level of all Melee Skills",
                    "38% increased Critical Damage Bonus",
                    "28% increased Critical Hit Chance",
                    "+86 to maximum Life",
                ],
                seller="PureDpsOnly",
            ),
        ]

    if "Body Armour" in selected_slots:
        pool["Body Armour"] = [
            _mk(
                "Body Armour", "Tempest Shroud", "Sleek Jacket", _p(4.6),
                dps_pct=4.5, ehp_pct=22.4,
                res_d={
                    "fire": 24 + min(15, extra_fire),
                    "cold": 16 + min(15, extra_cold),
                    "lightning": 26 + min(18, extra_light),
                    "chaos": 26 + min(18, extra_chaos),
                },
                attr_d={"str": 14, "dex": 12, "int": 12},
                spirit_d=36, life_d=145, es_d=195,
                mods=[
                    "+1240 to Evasion Rating",
                    "+460 to maximum Energy Shield",
                    "+36 to Spirit",
                    "+257 to maximum Life",
                    "+34% to Fire Resistance",
                    "+26% to Chaos Resistance",
                ],
                seller="EndgameArmour",
            ),
            _mk(
                "Body Armour", "Dusk Mantle", "Waxed Jacket", _p(2.3),
                dps_pct=2.0, ehp_pct=14.2,
                res_d={
                    "fire": 20 + min(15, extra_fire),
                    "cold": 12 + min(15, extra_cold),
                    "lightning": 22 + min(15, extra_light),
                    "chaos": 18 + min(15, extra_chaos),
                },
                attr_d={"str": 10, "dex": 0, "int": 0},
                spirit_d=20, life_d=104, es_d=120,
                mods=[
                    "+980 to Evasion Rating",
                    "+385 to maximum Energy Shield",
                    "+20 to Spirit",
                    "+216 to maximum Life",
                    "+30% to Fire Resistance",
                    "+18% to Chaos Resistance",
                ],
                seller="CraftedChests",
            ),
        ]

    if "Ring 1" in selected_slots:
        pool["Ring 1"] = [
            _mk(
                "Ring 1", "Aether Signet", "Amethyst Ring", _p(2.7),
                dps_pct=13.5, ehp_pct=6.4,
                res_d={
                    "fire": 24 + min(15, extra_fire),
                    "cold": 18 + min(15, extra_cold),
                    "lightning": 12 + min(15, extra_light),
                    "chaos": 10 + min(15, extra_chaos),
                },
                attr_d={"str": 14, "dex": 6, "int": 4},
                spirit_d=0, life_d=44, es_d=0,
                mods=[
                    "+32% to Chaos Resistance",
                    "Adds 16 to 30 Physical Damage to Attacks",
                    "12% increased Attack Speed",
                    "+112 to maximum Life",
                    "+24% to Fire Resistance",
                    "+14 to Strength",
                ],
                seller="RingEmporium",
            ),
        ]

    if "Weapon 2" in selected_slots:
        pool["Weapon 2"] = [
            _mk(
                "Weapon 2", "Soulrender", "Glass Shank", _p(3.2),
                dps_pct=18.2, ehp_pct=1.0,
                res_d={"fire": 0, "cold": 0, "lightning": 0, "chaos": 0},
                attr_d={"str": 0, "dex": 12, "int": 0},
                spirit_d=0, life_d=0, es_d=0,
                mods=[
                    "142% increased Physical Damage",
                    "Adds 32 to 60 Physical Damage",
                    "20% increased Attack Speed",
                    "+34% to Critical Damage Bonus",
                ],
                seller="OffhandPro",
            ),
        ]

    # Ensure if a real XML build has a huge elemental hole beyond standard Demo deltas,
    # at least one rescue item per armour/belt slot scales to close it cleanly if budget allows
    if not is_demo and (ele_deficits[weakest_ele] >= 25 or extra_chaos >= 30):
        for s in ("Boots", "Belt", "Helmet"):
            if s in pool and pool[s]:
                pool[s][0]["res_deltas"][weakest_ele] += min(30, ele_deficits[weakest_ele])
                if extra_chaos >= 20:
                    pool[s][0]["res_deltas"]["chaos"] += min(25, extra_chaos)

    return pool


# ---------------------------------------------------------------------------
# Live Trade2 + PoB2 LuaJIT Candidate Fetcher (use_live_trade=True)
# ---------------------------------------------------------------------------

def _fetch_live_trade_candidates(
    audit: Dict[str, Any],
    selected_slots: Sequence[str],
    budget_div: float,
    goal: str,
    progress_cb: Callable[[int, str], None],
) -> Tuple[Dict[str, List[Dict[str, Any]]], str]:
    """
    Query real Trade2 instant-buyout listings + PoB2 LuaJIT deltas across the top 3-4
    weakest slots. Gracefully returns `(candidates_by_slot, note_pt)` without crashing
    if PoB2 is unavailable or Trade2 returns 429 rate-limit.
    """
    if audit.get("is_demo"):
        return {}, "Build Demo selecionada — usando motor determinístico instantâneo."

    if not (_HAS_POB_ENGINE and _HAS_UPGRADE_FINDER and PoB2HeadlessEngine is not None and search_and_rank_upgrades is not None):
        return {}, "PoB2/Upgrade Finder indisponível — fallback automático para simulação determinística."

    pob_dir = find_pob2_install_dir() if find_pob2_install_dir is not None else ""
    if not pob_dir:
        return {}, "Instalação local do PoB2 não encontrada — fallback automático para simulação determinística."

    build_path = str(audit["build_path"])
    rates = _get_economy_rates()
    materials = _get_crafting_material_prices_div()
    league = rates["league"]

    # Extract currently equipped per-slot detailed stats from the real XML for exact res/attr/spirit deltas
    equipped_details: Dict[str, Dict[str, Any]] = {}
    try:
        tree = ET.parse(build_path)
        equipped_details = _extract_xml_equipped_details(tree.getroot())
    except Exception:
        equipped_details = {}

    equipped_slots_v2 = {}
    if detect_equipped_slots_from_xml is not None:
        try:
            equipped_slots_v2 = detect_equipped_slots_from_xml(build_path, pob_dir=pob_dir) or {}
        except Exception:
            equipped_slots_v2 = {}

    live_slots = list(selected_slots)[:4]
    candidates_by_slot: Dict[str, List[Dict[str, Any]]] = {}
    notes: List[str] = []

    engine = PoB2HeadlessEngine(pob_dir=pob_dir)
    try:
        progress_cb(18, "Inicializando PoB2 LuaJIT headless (somente leitura)...")
        engine.initialize()
        load_res = engine.load_build_file(build_path)
        if not isinstance(load_res, dict) or not load_res.get("ok"):
            return {}, "Falha ao carregar build no PoB2 LuaJIT — fallback para simulação determinística."

        n_slots = max(1, len(live_slots))
        for idx, slot_key in enumerate(live_slots):
            pct = 24 + int((idx / n_slots) * 52)
            progress_cb(pct, f"Consultando Trade2 Live ({idx + 1}/{n_slots}): {slot_key}...")
            try:
                res = search_and_rank_upgrades(
                    engine=engine,
                    slot_key=slot_key,
                    league=league,
                    objective=goal if goal in ("dps", "ehp", "balanced") else "balanced",
                    currency="divine",
                    max_price=budget_div,
                    instant_buyout=True,
                    equipped_slots=equipped_slots_v2,
                    max_candidates=12,
                )
            except Exception as exc:
                notes.append(f"{slot_key}: erro Trade2 ({exc})")
                continue

            if not isinstance(res, dict) or not res.get("ok"):
                err_txt = str((res or {}).get("error") or "sem resultados")
                notes.append(f"{slot_key}: {err_txt}")
                if (res or {}).get("rate_limited"):
                    break
                continue

            if res.get("partial_rate_limit"):
                notes.append(f"Rate-limit parcial em {slot_key} ({res['partial_rate_limit']})")

            eq_det = (equipped_details.get(slot_key) or {}).get("detail") or {}
            slot_trade_url = str(res.get("trade_url") or _build_trade2_search_url(league))
            slot_cands: List[Dict[str, Any]] = []

            for up in (res.get("upgrades") or [])[:10]:
                price_div = _normalize_price_to_div(
                    float(up.get("price_amount") or 0.0),
                    str(up.get("price_currency") or "divine"),
                    rates=rates,
                )
                if price_div <= 0 or price_div > budget_div + 1e-9:
                    continue

                item_text = str(up.get("item_text") or "")
                cand_det = _parse_item_detailed_stats(item_text)
                item_name = str(up.get("name") or up.get("display_name") or slot_key)
                base_type = str(up.get("base_type") or slot_key)
                rarity = str(up.get("rarity") or cand_det.get("rarity") or "RARE").upper()
                mods = cand_det.get("mods") or []
                bvc = evaluate_buy_vs_craft(slot_key, item_name, base_type, price_div, mods, rarity=rarity, materials=materials)

                live_key = _register_live_raw_item(league, up, slot_trade_url)
                slot_cands.append({
                    "slot": slot_key,
                    "item_name": item_name,
                    "base_type": base_type,
                    "price_div": round(price_div, 2),
                    "price_text": str(up.get("price_display") or _format_price_text(price_div, rates)),
                    "dps_delta_pct": round(float(up.get("dps_pct") or 0.0), 2),
                    "ehp_delta_pct": round(float(up.get("ehp_pct") or 0.0), 2),
                    "res_deltas": {
                        "fire": int(cand_det["fire_res"] - int(eq_det.get("fire_res") or 0)),
                        "cold": int(cand_det["cold_res"] - int(eq_det.get("cold_res") or 0)),
                        "lightning": int(cand_det["lightning_res"] - int(eq_det.get("lightning_res") or 0)),
                        "chaos": int(cand_det["chaos_res"] - int(eq_det.get("chaos_res") or 0)),
                    },
                    "attr_deltas": {
                        "str": int(cand_det["str"] - int(eq_det.get("str") or 0)),
                        "dex": int(cand_det["dex"] - int(eq_det.get("dex") or 0)),
                        "int": int(cand_det["int"] - int(eq_det.get("int") or 0)),
                    },
                    "spirit_delta": int(cand_det["spirit"] - int(eq_det.get("spirit") or 0)),
                    "life_delta": int(cand_det["life"] - int(eq_det.get("life") or 0)),
                    "es_delta": int(cand_det["es"] - int(eq_det.get("es") or 0)),
                    "trade_url": slot_trade_url,
                    "is_simulated": False,
                    "live_item_key": live_key,
                    "seller": str(up.get("seller") or ""),
                    "whisper": str(up.get("whisper") or ""),
                    "buy_vs_craft": bvc,
                    "mods": mods[:6],
                    "rarity": rarity,
                    "_raw_live": up,
                    "_slot_trade_url": slot_trade_url,
                })

            if slot_cands:
                candidates_by_slot[slot_key] = slot_cands

        return candidates_by_slot, "; ".join(notes)
    except Exception as exc:
        return candidates_by_slot, f"Erro no motor Live Trade2 ({exc}) — fallback aplicado."
    finally:
        try:
            engine.close()
        except Exception:
            pass


def _resolve_direct_urls_for_cart(cart: Dict[str, Any], raw_lookup: Dict[Tuple[str, str], Tuple[dict, str]], league: str) -> None:
    """Resolve exact 1-item Trade2 instant-buyout URLs for the winning items in live mode."""
    if not (_HAS_UPGRADE_FINDER and resolve_direct_item_trade2_url is not None):
        return
    for item in cart.get("items") or []:
        key = (item["slot"], item["item_name"])
        pair = raw_lookup.get(key)
        if not pair:
            continue
        raw_up, fallback_url = pair
        try:
            direct = resolve_direct_item_trade2_url(league, raw_up, fallback_url=fallback_url)
            if direct:
                item["trade_url"] = direct
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Async Optimization Job Orchestrator
# ---------------------------------------------------------------------------

def _normalize_params(params: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    raw = params if isinstance(params, dict) else {}
    build_path = str(raw.get("build_path") or DEMO_BUILD_PATH).strip()
    if _is_demo_path(build_path):
        build_path = DEMO_BUILD_PATH

    try:
        budget_div = max(0.5, float(raw.get("budget_div", 10.0)))
    except (TypeError, ValueError):
        budget_div = 10.0

    goal = str(raw.get("goal") or "balanced").strip().lower()
    if goal not in ("dps", "ehp", "balanced"):
        goal = "balanced"

    slots_raw = raw.get("slots", "auto")
    if isinstance(slots_raw, list):
        valid_slots = [str(s).strip() for s in slots_raw if str(s).strip() in OPTIMIZABLE_SLOTS]
        slots_val: Any = valid_slots if valid_slots else "auto"
    else:
        slots_val = "auto"

    try:
        min_ele_res = max(0, min(90, int(raw.get("min_ele_res", 75))))
    except (TypeError, ValueError):
        min_ele_res = 75

    try:
        min_chaos_res = max(-60, min(75, int(raw.get("min_chaos_res", 0))))
    except (TypeError, ValueError):
        min_chaos_res = 0

    keep_attributes = bool(raw.get("keep_attributes", True))
    keep_spirit = bool(raw.get("keep_spirit", True))
    use_live_trade = bool(raw.get("use_live_trade", False))

    return {
        "build_path": build_path,
        "budget_div": round(budget_div, 2),
        "goal": goal,
        "slots": slots_val,
        "min_ele_res": min_ele_res,
        "min_chaos_res": min_chaos_res,
        "keep_attributes": keep_attributes,
        "keep_spirit": keep_spirit,
        "use_live_trade": use_live_trade,
    }


def _select_target_slots(audit: Dict[str, Any], slots_param: Any) -> List[str]:
    if isinstance(slots_param, list) and slots_param:
        return [s for s in slots_param if s in OPTIMIZABLE_SLOTS][:6]
    # Auto mode: pick top 6 weakest slots from the audited build
    ranked = [s["slot"] for s in (audit.get("slots") or []) if s.get("slot") in OPTIMIZABLE_SLOTS]
    if not ranked:
        return list(OPTIMIZABLE_SLOTS[:6])
    return ranked[:6]


def _collect_buy_vs_craft_tips(best_cart: Dict[str, Any], alt_carts: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    tips: List[Dict[str, Any]] = []
    seen = set()
    for cart in [best_cart, *alt_carts]:
        for item in cart.get("items") or []:
            key = (item["slot"], item["item_name"])
            if key in seen:
                continue
            seen.add(key)
            bvc = item.get("buy_vs_craft") or {}
            mkt = round(float(item.get("price_div") or 0.0), 2)
            craft = round(float(bvc.get("craft_est_div") or mkt), 2)
            savings = round(max(0.0, mkt - craft), 2) if bvc.get("verdict") == "CRAFTAR" else 0.0
            tips.append({
                "slot": item["slot"],
                "item_name": item["item_name"],
                "verdict": str(bvc.get("verdict") or "COMPRAR"),
                "market_div": mkt,
                "craft_est_div": craft,
                "savings_div": savings,
                "reason_pt": str(bvc.get("reason_pt") or ""),
            })
    # Prioritize CRAFTAR tips with highest savings first
    tips.sort(key=lambda t: (0 if t["verdict"] == "CRAFTAR" else 1, -t["savings_div"], -t["market_div"]))
    return tips[:8]


def _update_job(job_id: str, **updates: Any) -> None:
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        if job is not None:
            job.update(updates)


def _prune_old_jobs() -> None:
    with _JOBS_LOCK:
        if len(_JOBS) <= _MAX_STORED_JOBS:
            return
        finished = sorted(
            ((jid, j.get("_started_at", 0.0)) for jid, j in _JOBS.items() if j.get("status") in ("done", "error")),
            key=lambda kv: kv[1],
        )
        while len(_JOBS) > _MAX_STORED_JOBS and finished:
            old_id, _ = finished.pop(0)
            _JOBS.pop(old_id, None)


def _run_optimization_worker(job_id: str, norm_params: Dict[str, Any], started_perf: float) -> None:
    def _set_stage(pct: int, text: str) -> None:
        _update_job(
            job_id,
            progress_pct=max(0, min(99, int(pct))),
            stage_text=text,
            elapsed_ms=int((time.perf_counter() - started_perf) * 1000),
        )

    try:
        # Trigger non-blocking economy refresh if stale
        if _HAS_ECONOMY_LIVE and _economy_start_bg_refresh is not None:
            try:
                _economy_start_bg_refresh()
            except Exception:
                pass

        _set_stage(10, "Auditando build e identificando gargalos por slot...")
        audit = audit_build(norm_params["build_path"])
        target_slots = _select_target_slots(audit, norm_params["slots"])

        budget_div = norm_params["budget_div"]
        goal = norm_params["goal"]
        min_ele = norm_params["min_ele_res"]
        min_chaos = norm_params["min_chaos_res"]
        keep_attr = norm_params["keep_attributes"]
        keep_sp = norm_params["keep_spirit"]
        use_live = norm_params["use_live_trade"]

        candidates_by_slot: Dict[str, List[Dict[str, Any]]] = {}
        raw_live_lookup: Dict[Tuple[str, str], Tuple[dict, str]] = {}
        mode_used = "demo"
        note_pt = ""

        if use_live:
            live_cands, note_pt = _fetch_live_trade_candidates(
                audit=audit,
                selected_slots=target_slots,
                budget_div=budget_div,
                goal=goal,
                progress_cb=_set_stage,
            )
            if live_cands:
                candidates_by_slot = live_cands
                mode_used = "live"
                for s_cands in live_cands.values():
                    for c in s_cands:
                        if c.get("_raw_live"):
                            raw_live_lookup[(c["slot"], c["item_name"])] = (c["_raw_live"], str(c.get("_slot_trade_url") or c["trade_url"]))
            else:
                _set_stage(45, "Fallback determinístico ativado — gerando candidatos multi-slot...")
                candidates_by_slot = _generate_instant_candidates(audit, target_slots, budget_div, min_ele, min_chaos)
                mode_used = "demo"
        else:
            _set_stage(35, "Gerando candidatos multi-slot calibrados para a build...")
            candidates_by_slot = _generate_instant_candidates(audit, target_slots, budget_div, min_ele, min_chaos)
            mode_used = "demo"

        _set_stage(72, "Executando Solver Multi-Slot com travas de Resistência, Atributos e Spirit...")

        best_cart = solve_multi_slot_cart(
            audit=audit,
            candidates_by_slot=candidates_by_slot,
            budget_div=budget_div,
            goal=goal,
            min_ele_res=min_ele,
            min_chaos_res=min_chaos,
            keep_attributes=keep_attr,
            keep_spirit=keep_sp,
            max_items=4,
            extra_note_pt=note_pt,
        )

        # Build up to 2 distinct alternative carts
        _set_stage(86, "Calculando carrinhos alternativos (DPS / Economia) e Buy vs. Craft...")
        used_sigs = {tuple(sorted((it["slot"], it["item_name"]) for it in best_cart["items"]))}
        alt_carts: List[Dict[str, Any]] = []

        if goal == "balanced":
            alt_specs = [
                ("dps", budget_div, "Foco Máximo DPS"),
                ("value", max(0.5, round(budget_div * 0.68, 2)), "Custo-Benefício / Economia"),
            ]
        elif goal == "dps":
            alt_specs = [
                ("balanced", budget_div, "Equilíbrio DPS + Sobrevivência"),
                ("value", max(0.5, round(budget_div * 0.68, 2)), "Custo-Benefício / Economia"),
            ]
        else:
            alt_specs = [
                ("balanced", budget_div, "Equilíbrio DPS + Sobrevivência"),
                ("value", max(0.5, round(budget_div * 0.68, 2)), "Custo-Benefício / Economia"),
            ]

        for alt_goal, alt_budget, alt_label in alt_specs:
            cart = solve_multi_slot_cart(
                audit=audit,
                candidates_by_slot=candidates_by_slot,
                budget_div=alt_budget,
                goal=alt_goal,
                min_ele_res=min_ele,
                min_chaos_res=min_chaos,
                keep_attributes=keep_attr,
                keep_spirit=keep_sp,
                max_items=4,
                label=alt_label,
                exclude_signatures=used_sigs,
            )
            sig = tuple(sorted((it["slot"], it["item_name"]) for it in cart["items"]))
            if cart["items"] and sig not in used_sigs:
                used_sigs.add(sig)
                alt_carts.append(cart)

        # Live items resolve their EXACT 1-item Trade2 listing on-demand when clicked
        # (via live_item_key -> resolve_direct_item_trade2_url), avoiding burst 429 rate-limits!

        buy_vs_craft_tips = _collect_buy_vs_craft_tips(best_cart, alt_carts)
        elapsed_ms = int((time.perf_counter() - started_perf) * 1000)

        final_stage = (
            f"Otimização concluída em {elapsed_ms}ms — {len(best_cart['items'])} itens combinados "
            f"por {best_cart['total_cost_div']:.2f} Div."
        )
        if note_pt:
            final_stage = f"{final_stage} ({note_pt})"

        _update_job(
            job_id,
            status="done",
            progress_pct=100,
            stage_text=final_stage,
            error=None,
            mode=mode_used,
            elapsed_ms=elapsed_ms,
            result={
                "audit": audit,
                "params": norm_params,
                "best_cart": best_cart,
                "alternative_carts": alt_carts[:2],
                "buy_vs_craft_tips": buy_vs_craft_tips,
            },
        )
    except Exception as exc:
        elapsed_ms = int((time.perf_counter() - started_perf) * 1000)
        _update_job(
            job_id,
            status="error",
            progress_pct=100,
            stage_text=f"Erro na otimização: {exc}",
            error=str(exc),
            elapsed_ms=elapsed_ms,
            result=None,
        )


def start_optimization_job(params: Optional[Dict[str, Any]] = None) -> str:
    """
    Validate params, register async job, start daemon worker thread, and return `job_id` immediately.
    """
    norm_params = _normalize_params(params)
    job_id = uuid.uuid4().hex[:12]
    started_perf = time.perf_counter()

    with _JOBS_LOCK:
        _JOBS[job_id] = {
            "job_id": job_id,
            "status": "running",
            "progress_pct": 5,
            "stage_text": "Iniciando otimização multi-slot...",
            "error": None,
            "mode": "live" if norm_params["use_live_trade"] else "demo",
            "elapsed_ms": 0,
            "result": None,
            "_started_at": time.time(),
        }
        _prune_old_jobs()

    worker = threading.Thread(
        target=_run_optimization_worker,
        args=(job_id, norm_params, started_perf),
        name=f"v3-opt-{job_id}",
        daemon=True,
    )
    worker.start()
    return job_id


def get_job_status(job_id: str) -> Dict[str, Any]:
    """Return a thread-safe snapshot of an optimization job's status and result."""
    with _JOBS_LOCK:
        job = _JOBS.get(str(job_id or ""))
        if job is None:
            return {
                "job_id": str(job_id or ""),
                "status": "not_found",
                "progress_pct": 0,
                "stage_text": "Job não encontrado.",
                "error": None,
                "mode": "demo",
                "elapsed_ms": 0,
                "result": None,
            }
        public = {k: v for k, v in job.items() if not k.startswith("_")}
        return copy.deepcopy(public)
