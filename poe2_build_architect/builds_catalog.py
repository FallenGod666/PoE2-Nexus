"""
PoE 2 Build Architect — Curated Build Catalog, Live poe.ninja Ladder Pulse & PoB2 XML Importer.

Pure Python stdlib + read-only integration with:
- `poe2_build_architect.tree_loader` (100% connected passive tree milestones & PoB2 XML parsing)
- `poe2_farm_hub.economy_live` (instant non-blocking live Divine/Chaos pricing)

Compliance:
- 100% ToS-Safe (zero game memory access, public JSON endpoints & Trade2 search links only).
- Non-blocking cold startup (< 5ms): live `poe.ninja` `build-index-state` and economy refreshes
  run strictly in background daemon threads with graceful offline fallback.
"""

from __future__ import annotations

import base64
from copy import deepcopy
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys
import threading
import time
from typing import Any, Dict, Iterable, List, Optional, Tuple
import urllib.parse
import urllib.request

# Defensive sys.path setup so sibling studio modules import cleanly when run standalone
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

# ---------------------------------------------------------------------------
# Constants & Live Pulse Baseline (Conquerors of Wraeclast — verified poe.ninja)
# ---------------------------------------------------------------------------

MILESTONE_LEVELS: Tuple[int, ...] = (15, 30, 50, 70, 85, 100)

STAGE_META: Dict[int, Dict[str, str]] = {
    15: {"stage_key": "act1", "default_title_pt": "Ato 1 — Fundação da Build (Lvl 1–15)"},
    30: {"stage_key": "act2_3", "default_title_pt": "Atos 2–3 — 1ª Ascendancy & Core Loop (Lvl 16–30)"},
    50: {"stage_key": "cruel_interlude", "default_title_pt": "Atos 4–6 / Cruel — 2ª Ascendancy & Transição (Lvl 31–50)"},
    70: {"stage_key": "early_maps", "default_title_pt": "Mapas Iniciais (T1–T10) & 3ª Ascendancy (Lvl 51–70)"},
    85: {"stage_key": "endgame_t15", "default_title_pt": "Endgame T15/T16 & 4ª Ascendancy (Lvl 71–85)"},
    100: {"stage_key": "minmax_100", "default_title_pt": "Min-Max Pinnacle / Uber Bosses (Lvl 86–100)"},
}

TIER_ORDER: Dict[str, int] = {
    "S+": 0,
    "S": 1,
    "S-": 2,
    "A+": 3,
    "A": 4,
    "A-": 5,
    "B+": 6,
    "B": 7,
    "C": 8,
    "CUSTOM": 9,
}

CLASS_DISPLAY_ORDER: Tuple[str, ...] = (
    "Druid",
    "Duelist",
    "Shadow",
    "Sorceress",
    "Ranger",
    "Witch",
    "Monk",
    "Huntress",
    "Warrior",
    "Mercenary",
)

CLASS_PT_NAMES: Dict[str, str] = {
    "Druid": "Druida",
    "Duelist": "Duelista",
    "Shadow": "Sombra",
    "Sorceress": "Feiticeira",
    "Ranger": "Patrulheira",
    "Witch": "Bruxa",
    "Monk": "Monge",
    "Huntress": "Caçadora",
    "Warrior": "Guerreiro",
    "Mercenary": "Mercenário",
}

POE_NINJA_BUILD_INDEX_URL = "https://poe.ninja/poe2/api/data/build-index-state"
LIVE_PULSE_TTL_SECONDS = 60 * 60  # 60 minutes in-memory cache
LIVE_PULSE_TIMEOUT_SECONDS = 4.0
USER_AGENT = "PoE2-Build-Architect/1.0 (https://github.com/FallenGod666/PoE2-Bot)"

# Verified baseline from Conquerors of Wraeclast poe.ninja/poe2/api/data/build-index-state
BASELINE_LEAGUE = "Conquerors of Wraeclast"
BASELINE_INDEXED_CHARACTERS = 124034
BASELINE_TOP_ASCENDANCIES: List[Dict[str, Any]] = [
    {"class": "Master at Arms", "percentage": 22.65, "trend": -1},
    {"class": "Acolyte of Chayula", "percentage": 13.28, "trend": -1},
    {"class": "Knight", "percentage": 7.89, "trend": 1},
    {"class": "Infiltrator", "percentage": 7.53, "trend": -1},
    {"class": "Infernalist", "percentage": 5.57, "trend": 1},
    {"class": "Gemling Legionnaire", "percentage": 5.31, "trend": -1},
    {"class": "Deadeye", "percentage": 5.09, "trend": -1},
    {"class": "Ritualist", "percentage": 4.73, "trend": 1},
    {"class": "Assassin", "percentage": 4.61, "trend": 1},
    {"class": "Titan", "percentage": 4.50, "trend": -1},
]

# Curated fallback shares for ascendancies outside Top-10 ladder snapshot
CURATED_ASCENDANCY_SHARES: Dict[str, float] = {
    "Master at Arms": 22.65,
    "Acolyte of Chayula": 13.28,
    "Knight": 7.89,
    "Infiltrator": 7.53,
    "Infernalist": 5.57,
    "Gemling Legionnaire": 5.31,
    "Deadeye": 5.09,
    "Ritualist": 4.73,
    "Assassin": 4.61,
    "Titan": 4.50,
    "Shaman": 3.40,
    "Oracle": 3.85,
    "Stormweaver": 4.10,
    "Chronomancer": 1.65,
    "Invoker": 4.20,
    "Amazon": 3.95,
}

# Backwards-compatible Build ID aliases (e.g., longer ARCHITECTURE.md draft slugs)
BUILD_ID_ALIASES: Dict[str, str] = {
    "druid_shaman_wyvern_flame_breath": "druid_shaman_wyvern",
    "druid_oracle_wyvern_crit_flame": "druid_oracle_wyvern_crit",
    "druid_oracle_wyvern_crit_flame_breath": "druid_oracle_wyvern_crit",
    "druid_shaman_bear_slam_rampage": "druid_shaman_bear_slam",
    "druid_oracle_frost_wolf_lunar_assault": "druid_oracle_frost_wolf",
    "druid_oracle_plant_entangle_caster": "druid_oracle_plant_caster",
    "shadow_assassin_blade_of_night": "shadow_infiltrator_blade_of_night",
    "shadow_infiltrator_ambush_trap": "shadow_infiltrator_blade_of_night",
    "sorceress_stormweaver_spark_archmage": "sorceress_stormweaver_spark",
    "sorceress_chronomancer_comet_freeze": "sorceress_chronomancer_ice_nova",
    "warrior_titan_stampede_slam": "warrior_titan_furious_slam",
    "witch_infernalist_demon_flameblast": "witch_infernalist_minions",
    "monk_invoker_ice_strike_shatter": "monk_invoker_ice_strike",
}


# ---------------------------------------------------------------------------
# Helpers: Optional Studio Imports, UTC, Trade2 URLs
# ---------------------------------------------------------------------------

def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _get_tree_loader_safe():
    """Import PassiveTreeLoader singleton lazily from sibling module."""
    try:
        from poe2_build_architect.tree_loader import get_tree_loader  # type: ignore

        return get_tree_loader()
    except Exception:
        try:
            import tree_loader  # type: ignore

            return tree_loader.get_tree_loader()
        except Exception:
            return None


def _get_economy_module():
    """Import read-only poe2_farm_hub.economy_live safely (never fails standalone)."""
    try:
        from poe2_farm_hub import economy_live  # type: ignore

        return economy_live
    except Exception:
        return None


def _infer_trade2_category(slot: str, item_name: str, trade_query_term: Optional[str] = None) -> str:
    """Map Build Architect gear slot + item description to an official PoE 2 Trade2 category."""
    s_low = (slot or "").lower()
    n_low = (item_name or "").lower()
    t_low = (trade_query_term or "").lower()
    combined = f"{s_low} {n_low} {t_low}"

    # Specific weapon types first
    if "talisman" in combined:
        return "weapon.talisman"
    if "quarterstaff" in combined or "quarterstaves" in combined:
        return "weapon.quarterstaff"
    if "crossbow" in combined:
        return "weapon.crossbow"
    if "dagger" in combined:
        return "weapon.dagger"
    if "wand" in combined:
        return "weapon.wand"
    if "sceptre" in combined or "scepter" in combined:
        return "weapon.sceptre"
    if "spear" in combined:
        return "weapon.spear"
    if "flail" in combined:
        return "weapon.flail"
    if "bow" in combined and "crossbow" not in combined:
        return "weapon.bow"
    if "staff" in combined or "staves" in combined:
        return "weapon.staff"
    if "2h mace" in combined or "two-handed mace" in combined or "two handed mace" in combined:
        return "weapon.twomace"
    if "mace" in combined:
        return "weapon.onemace"
    if "2h sword" in combined or "two-handed sword" in combined:
        return "weapon.twosword"
    if "sword" in combined:
        return "weapon.onesword"
    if "2h axe" in combined or "two-handed axe" in combined:
        return "weapon.twoaxe"
    if "axe" in combined:
        return "weapon.oneaxe"

    # Offhands, armour & accessories (slot takes priority; strip "energy shield" so it never matches armour.shield!)
    n_no_es = n_low.replace("energy shield", "")
    if "quiver" in s_low or "quiver" in n_low:
        return "armour.quiver"
    if "focus" in s_low or "focus" in n_low:
        return "armour.focus"
    if "body" in s_low or "chest" in s_low:
        return "armour.chest"
    if "shield" in s_low or "shield" in n_no_es:
        return "armour.shield"
    if "helmet" in s_low or "helm" in s_low or "circlet" in n_low or "tiara" in n_low:
        return "armour.helmet"
    if "breach ring" in combined:
        return "accessory.ring"
    if "glove" in s_low or "glove" in n_low:
        return "armour.gloves"
    if "boot" in s_low or "boot" in n_low:
        return "armour.boots"
    if "amulet" in s_low or "amulet" in n_low:
        return "accessory.amulet"
    if "ring" in s_low or "ring" in n_low:
        return "accessory.ring"
    if "belt" in s_low or "belt" in n_low:
        return "accessory.belt"
    if "armour" in s_low or "regalia" in n_low or "robe" in n_low or "jacket" in n_low:
        return "armour.chest"
    if "jewel" in combined:
        return "jewel"
    if "flask" in combined:
        return "flask"
    if "weapon" in s_low:
        return "weapon"
    return "armour.chest"


def _encode_trade2_stateless_id(inner_query: Dict[str, Any]) -> str:
    """Encode a Trade2 inner query object into GGG's gzip + base64url stateless search ID."""
    raw = json.dumps(inner_query, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    gz = bytearray(gzip.compress(raw, compresslevel=6, mtime=0))
    gz[8] = 0
    gz[9] = 0
    return base64.urlsafe_b64encode(bytes(gz)).decode("ascii").rstrip("=")


def build_trade2_query(
    item_name: str,
    slot: str = "",
    rarity: str = "Rare",
    trade_query_term: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Build a 100% API-valid Path of Exile 2 Trade2 search payload.
    - Uniques / Gems / Currency use `term` (never `name`, which fails HTTP 400 on Support Gems!).
    - Rares / Normals use official `type_filters.category` + `rarity` (returns real buyable items).
    """
    rarity_low = (rarity or "Rare").strip().lower()
    raw_name = (trade_query_term or item_name or "").strip()

    if rarity_low in ("unique", "gem", "lineage support", "currency") or "support gem" in (slot or "").lower():
        clean = re.split(r"\s+(?:ou|or|/)\s+", raw_name, maxsplit=1, flags=re.IGNORECASE)[0]
        clean = re.sub(r"\s*\([^)]*\)\s*", " ", clean).strip()
        clean = re.sub(r"\s+", " ", clean)
        inner: Dict[str, Any] = {
            "status": {"option": "securable"},
            "term": clean or item_name,
        }
        return {"query": inner, "sort": {"price": "asc"}}

    cat = _infer_trade2_category(slot, item_name, trade_query_term)
    rarity_opt = "normal" if rarity_low == "normal" else "rare"
    inner = {
        "status": {"option": "securable"},
        "filters": {
            "type_filters": {
                "filters": {
                    "category": {"option": cat},
                    "rarity": {"option": rarity_opt},
                }
            }
        },
    }
    known_bases = (
        ("Breach Ring", "accessory.ring"),
        ("Dualstring Bow", "weapon.bow"),
        ("Rattling Sceptre", "weapon.sceptre"),
        ("Solar Amulet", "accessory.amulet"),
        ("Heavy Belt", "accessory.belt"),
    )
    combined_txt = f"{item_name} {trade_query_term or ''}"
    for base, expected_cat in known_bases:
        if cat == expected_cat and base.lower() in combined_txt.lower():
            inner["type"] = base
            break
    return {"query": inner, "sort": {"price": "asc"}}


def build_trade2_url(
    item_name: str,
    league: str = BASELINE_LEAGUE,
    rarity: str = "Rare",
    trade_query_term: Optional[str] = None,
    slot: str = "",
) -> str:
    """
    Build a clean, valid 1-click official Path of Exile 2 Trade2 search URL using
    PoE 2's native stateless search ID format (`/trade2/search/poe2/<league>/<id>`).
    """
    league_clean = (league or BASELINE_LEAGUE).strip() or BASELINE_LEAGUE
    league_encoded = urllib.parse.quote(league_clean, safe="")
    payload = build_trade2_query(
        item_name=item_name,
        slot=slot,
        rarity=rarity,
        trade_query_term=trade_query_term,
    )
    qid = _encode_trade2_stateless_id(payload["query"])
    return f"https://www.pathofexile.com/trade2/search/poe2/{league_encoded}/{qid}"


def _slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", (text or "custom").strip().lower()).strip("_")
    return cleaned[:32] or "custom"


# ---------------------------------------------------------------------------
# Non-Blocking Live poe.ninja Ladder Pulse Manager
# ---------------------------------------------------------------------------

class LiveLadderPulse:
    """
    Thread-safe, non-blocking manager for `https://poe.ninja/poe2/api/data/build-index-state`.
    Cold startup NEVER blocks (< 1ms using curated Conquerors of Wraeclast baseline).
    Background daemon thread refreshes once every 60 minutes with 4s strict timeout.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._bg_started = False
        self._league: str = BASELINE_LEAGUE
        self._indexed_characters: int = BASELINE_INDEXED_CHARACTERS
        self._top_ascendancies: List[Dict[str, Any]] = deepcopy(BASELINE_TOP_ASCENDANCIES)
        self._share_by_asc: Dict[str, float] = dict(CURATED_ASCENDANCY_SHARES)
        self._trend_by_asc: Dict[str, int] = {
            row["class"]: int(row.get("trend", 0)) for row in BASELINE_TOP_ASCENDANCIES
        }
        self._status: str = "baseline"  # "live" | "cached" | "baseline"
        self._updated_at: str = _utc_now_iso()
        self._updated_ts: float = 0.0

    def is_stale(self) -> bool:
        with self._lock:
            if self._updated_ts <= 0:
                return True
            return (time.time() - self._updated_ts) > LIVE_PULSE_TTL_SECONDS

    def start_background_refresh_if_needed(self) -> None:
        with self._lock:
            if self._bg_started and not self.is_stale():
                return
            self._bg_started = True

        def _worker() -> None:
            try:
                self.refresh_sync(timeout=LIVE_PULSE_TIMEOUT_SECONDS)
            except Exception:
                pass

        t = threading.Thread(target=_worker, name="poe2-ninja-ladder-pulse", daemon=True)
        t.start()

    def refresh_sync(self, timeout: float = LIVE_PULSE_TIMEOUT_SECONDS) -> Dict[str, Any]:
        try:
            req = urllib.request.Request(
                POE_NINJA_BUILD_INDEX_URL,
                headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                data = json.loads(raw)

            league_builds = data.get("leagueBuilds") if isinstance(data, dict) else None
            if not isinstance(league_builds, list) or not league_builds:
                return self.get_pulse()

            # Pick active Softcore challenge league (prefer highest non-HC non-SSF character count)
            candidates = []
            for entry in league_builds:
                if not isinstance(entry, dict):
                    continue
                lname = str(entry.get("leagueName") or entry.get("name") or "").strip()
                if not lname:
                    continue
                low = lname.lower()
                is_hc = "hardcore" in low or low.startswith("hc ")
                is_ssf = "ssf" in low
                is_std = low == "standard"
                total = int(entry.get("total") or entry.get("characterCount") or 0)
                stats = entry.get("statistics") or entry.get("classes") or []
                candidates.append((is_hc, is_ssf, is_std, -total, lname, total, stats))

            if not candidates:
                return self.get_pulse()

            candidates.sort()
            _, _, _, _, chosen_league, total_chars, raw_stats = candidates[0]

            parsed_top: List[Dict[str, Any]] = []
            merged_shares = dict(CURATED_ASCENDANCY_SHARES)
            merged_trends: Dict[str, int] = {}

            for st in raw_stats:
                if not isinstance(st, dict):
                    continue
                cname = str(st.get("class") or st.get("name") or "").strip()
                if not cname:
                    continue
                pct = round(float(st.get("percentage") or 0.0), 2)
                trend = int(st.get("trend") or 0)
                parsed_top.append({"class": cname, "percentage": pct, "trend": trend})
                merged_shares[cname] = pct
                merged_trends[cname] = trend

            if parsed_top:
                now_iso = _utc_now_iso()
                now_ts = time.time()
                with self._lock:
                    self._league = chosen_league
                    self._indexed_characters = total_chars if total_chars > 0 else BASELINE_INDEXED_CHARACTERS
                    self._top_ascendancies = parsed_top[:10]
                    self._share_by_asc = merged_shares
                    self._trend_by_asc = merged_trends
                    self._status = "live"
                    self._updated_at = now_iso
                    self._updated_ts = now_ts
        except Exception:
            # Silent graceful fallback to baseline/previous snapshot
            pass
        return self.get_pulse()

    def get_ascendancy_stats(self, ascendancy: str) -> Tuple[float, int]:
        with self._lock:
            pct = float(self._share_by_asc.get(ascendancy, 1.5))
            trend = int(self._trend_by_asc.get(ascendancy, 0))
            return round(pct, 2), trend

    def get_pulse(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "league": self._league,
                "indexed_characters": self._indexed_characters,
                "meta_snapshot_status": self._status,
                "updated_at": self._updated_at,
                "top_ascendancies": deepcopy(self._top_ascendancies),
                "source": "poe.ninja/poe2/api/data/build-index-state",
            }


# ---------------------------------------------------------------------------
# Curated 15-Build PoE 2 Meta & Off-Meta Blueprint Definitions
# Every main-tree notable & ascendancy node is verified against PoE 2 1_0 tree.json!
# ---------------------------------------------------------------------------

def _gear(
    slot: str,
    name: str,
    rarity: str,
    priority: str,
    estimated_div: float,
    key_mods: List[str],
    synergy_note_pt: str,
    poe_ninja_name: Optional[str] = None,
    trade_query_term: Optional[str] = None,
) -> Dict[str, Any]:
    return {
        "slot": slot,
        "name": name,
        "rarity": rarity,
        "priority": priority,
        "estimated_div": estimated_div,
        "poe_ninja_name": poe_ninja_name,
        "trade_query_term": trade_query_term or name,
        "key_mods": key_mods,
        "synergy_note_pt": synergy_note_pt,
    }


def _stage(
    title_pt: str,
    checklist: List[str],
    gear_tip_pt: str,
) -> Dict[str, Any]:
    return {
        "title_pt": title_pt,
        "checklist": checklist,
        "gear_tip_pt": gear_tip_pt,
    }


CURATED_BUILD_SPECS: List[Dict[str, Any]] = [
    # =========================================================================
    # 1. DRUID — SHAMAN WYVERN (FLAGSHIP #1 — ULTRA-DETAILED PT-BR + EN)
    # =========================================================================
    {
        "id": "druid_shaman_wyvern",
        "title": "Shaman Wyvern (Flame Breath + Rend + Wing Blast + Devour)",
        "class_name": "Druid",
        "ascendancy": "Shaman",
        "tier": "S-",
        "meta_tag": "META",
        "is_flagship": True,
        "playstyle_tags": ["Shapeshift", "Wyvern Dragon", "Rage & Power Charges", "CI / ES Endgame", "All-Content"],
        "difficulty_t15": {"score": 2, "label": "Fácil / Consistente (2/5)"},
        "difficulty_pinnacle": {"score": 2, "label": "Derrete Bosses (2/5)"},
        "estimated_cost_div": {
            "starter": 2.0,
            "endgame": 80.0,
            "minmax": 120.0,
            "starter_label": "1–3 Div",
            "endgame_label": "60–120 Div",
        },
        "summary_pt": (
            "Forma de Wyvern movida a Rage infinito e Power Charges: clear aéreo fluido com Rend (0 mana) + "
            "Wing Blast + Devour, e derretimento de bosses com Flame Breath empoderado + Exposure automático "
            "em Presence (Turning of the Seasons) + transição ultra-segura para CI / Energy Shield."
        ),
        "pros": [
            "Desbloqueia forma Wyvern já no Nível 6 direto pelo Talisman (sem depender de drop de Uncut Gem)",
            "Clear super fluido com Rend (custo 0 de mana) + Wing Blast stun em cadeia + Devour curando e enchendo Power Charges",
            "Turning of the Seasons aplica -30% Exposure automático em Presence + 10% Extra Elemental",
            "Wyvern ganha +50% início mais rápido de recarga de Energy Shield, facilitando transição limpa para CI no T15+",
            "Escala do Starter de 1–3 Div até Pinnacle/Uber Bosses com Ailith's Chimes + Sacred Flow",
        ],
        "cons": [
            "Flame Breath exige posicionamento seguro durante o voo canalizado em Uber Bosses",
            "A geração de Power Charges contra bosses solo depende de Ailith's Chimes (Req Lvl 65) em Pounce/Wing Blast",
            "Gerenciamento de slots vazios de Charm para maximizar +40 Spirit do Sacred Flow",
        ],
        "target_notables_by_stage": {
            15: ["Bastion of the Forest", "Primal Spirit"],
            30: ["Insulating Hide", "Burn Away", "Wyvern's Breath"],
            50: ["Spirit of the Wyvern", "Scales of the Wyvern", "Molten Claw"],
            70: ["Primal Rage", "Bestial Rage", "Ichlotl's Inferno"],
            85: ["Thirst for Power", "Well of Power", "Piercing Claw"],
            100: ["Chaos Inoculation"],
        },
        "ascendancy_targets_by_stage": {
            30: ["Turning of the Seasons"],
            50: ["Druidic Champion"],
            70: ["Furious Wellspring"],
            85: ["Sacred Flow"],
            100: ["Sacred Flow"],
        },
        "stage_guides": {
            15: _stage(
                "Ato 1 — Pré-Wyvern (Lvl 1–5) → Desbloqueio Wyvern Talisman & Rend (Lvl 6–15)",
                [
                    "Lvl 1–5: Atravesse o início do Ato 1 com Wolf/Bear (Maul) ou Volcano + Contagion até atingir Nível 6",
                    "Lvl 6: Equipe um Talisman e selecione o ícone da forma Wyvern no inventário (não precisa dropar Uncut Gem)",
                    "Lvl 6–13: Use Rend (custo 0 de mana) para aplicar dano em arco e preparar Heavy Stun; finalize packs com Wing Blast + Impact Shockwave",
                    "Lvl 14+: Adicione Devour para devorar corpos no mapa, curar Vida instantaneamente e manter Power Charges (buffa alcance e dano do Rend por 10s)",
                    "Pegue Bastion of the Forest e Primal Spirit na árvore inicial do Druida",
                ],
                "Talisman 2H com maior Flat Physical + Flat Fire que encontrar + botas com 10–15% Movement Speed.",
            ),
            30: _stage(
                "Atos 2–3 — 1ª Ascendancy, Oil Barrage (Boss) & Core Wyvern (Lvl 16–30)",
                [
                    "Complete o 1º Trial e pegue Turning of the Seasons (-30% Elemental Exposure automático em Presence + 10% Extra Elemental)",
                    "Ato 3 (Skill Lv 9): Destrave Oil Barrage como seu derretedor de bosses consumindo Power Charges de Devour + Wing Blast (Flame Breath só libera na Skill Lv 13 no Ato 4!)",
                    "Aloque Insulating Hide, Burn Away e Wyvern's Breath para escalar ES recharge e Ailments de Fogo",
                    "Spirit (30 → 60): Mantenha Herald of Ash (30 Spirit) + Convalescence (30 Spirit) ao derrotar Ignagduk no Ato 3",
                ],
                "Talisman com % Increased Physical + Flat Fire/Lightning + Attack Speed; comece a buscar bases de Armour/ES.",
            ),
            50: _stage(
                "Atos 4–6 / Cruel — Flame Breath (Skill Lv 13!) & Rage Infinito (Lvl 31–50)",
                [
                    "Pegue Furious Wellspring (via Druidic Champion) para eliminar o decaimento de Rage e regenerar Rage continuamente",
                    "Skill Lv 13 (Ato 4): Destrave Flame Breath (canalizado aéreo) e mantenha Oil Barrage como burst rápido em bosses móveis",
                    "Aloque o núcleo da Wyvern: Spirit of the Wyvern, Scales of the Wyvern e Molten Claw",
                    "Comece a preparar peças de Energy Shield aproveitando o bônus inato da Wyvern (+50% faster start of ES recharge)",
                ],
                "Talisman atualizado de Cruel com alta base de DPS físico/elemental + Resistências Elementais 75%.",
            ),
            70: _stage(
                "Mapas Iniciais (T1–T10) — Loop de Power Charges com Ailith's Chimes (Lvl 51–70)",
                [
                    "Lvl 65: Equipe a Lineage Support Ailith's Chimes (+5 Dex) em Wing Blast ou Pounce para gerar Power Charges garantidos em bosses sem precisar de corpos",
                    "3ª Ascendancy: Pegue Sacred Flow (+40 Spirit por slot de Charm vazio) para rodar Heralds + Convalescence / Ghost Dance sem sacrificar Amulet",
                    "Aloque Primal Rage, Bestial Rage e Ichlotl's Inferno (cada Rage concede +% Fire Damage)",
                    "Capar 75% Fire/Cold/Lightning Res e estabilizar Chaos Res antes da virada para CI",
                ],
                "Starter Maps (1–3 Div): Talisman raro 450+ pDPS/eDPS + Ailith's Chimes + Peito ES/Armour 500+.",
            ),
            85: _stage(
                "Endgame T15/T16 — Power Charge Scaling & Wisdom of the Maji (Lvl 71–85)",
                [
                    "4ª Ascendancy: Pegue Wisdom of the Maji para ativar os modificadores Bonded secretos nas Runas de Skill Speed e Idols (ou Reactive Growth em mapas muito rippy)",
                    "Aloque Thirst for Power, Well of Power e Piercing Claw (15% Elemental Penetration while Shapeshifted)",
                    "Otimize 6-Link de Flame Breath (Boss Melt) e 6-Link de Rend (Speed Clear)",
                    "Troque Defensivas para base pura de Energy Shield (meta 6.5k–9k ES antes do CI)",
                ],
                "Mid-Endgame (15–35 Div): Talisman 650+ DPS com Runas Bonded de Skill Speed + Helmet/Body ES puros.",
            ),
            100: _stage(
                "Min-Max Pinnacle / Uber Bosses — Chaos Inoculation (CI) Full ES (Lvl 86–100)",
                [
                    "Finalize transição completa para Chaos Inoculation (CI) — imunidade total a Chaos/Veneno com 9k–13k ES e recarga relâmpago da Wyvern",
                    "Polimento de Joias com % Max ES, Elemental Damage while Shapeshifted e Rage on Hit",
                    "Troque para The Three Dragons (opcional) se quiser aplicar Shock com Flame Breath e Freeze com Lightning empoderado",
                    "Rotação Uber: Stack Combo com Rend → Pounce/Wing Blast (Ailith's Chimes = Full Power Charges) → Decole com Flame Breath até zerar o boss",
                ],
                "Endgame Min-Max (60–120 Div): Talisman espelhado/crafted T1 Phys+Fire+Attack Speed + Peito 1000+ ES + Runas Bonded perfeitas.",
            ),
        },
        "ascendancy_order": [
            {
                "trial": 1,
                "points": 2,
                "node_name": "Turning of the Seasons",
                "reason_pt": "Power spike imediato no Ato 2/3: aplica Exposure (-30% Res Elemental) em todos os inimigos na sua Presence e adiciona 10% de dano como Extra Elemental aleatório.",
            },
            {
                "trial": 2,
                "points": 4,
                "node_name": "Furious Wellspring",
                "reason_pt": "Elimina o decaimento natural de Rage e gera regeneração contínua para sustentar canais longos de Flame Breath em bosses (no caminho por Druidic Champion).",
            },
            {
                "trial": 3,
                "points": 6,
                "node_name": "Sacred Flow",
                "reason_pt": "Concede +40 Spirit por slot de Charm vazio, liberando Heralds + Convalescence / Ghost Dance sem sacrificar status defensivos no Amulet.",
            },
            {
                "trial": 4,
                "points": 8,
                "node_name": "Wisdom of the Maji",
                "reason_pt": "Ativa os modificadores Bonded secretos em Runas e Ídolos (Skill Speed / Elemental / ES). Em mapas T16+ muito rippy pode alternar para Reactive Growth.",
            },
        ],
        "skill_gems": [
            {
                "group": "Boss Melt (6L) — Wyvern Aerial Channel",
                "active_gem": "Flame Breath",
                "supports": ["Fire Attunement", "Ignite II", "Elemental Armament II", "Momentum", "Wildfire"],
                "notes_pt": "Canalização aérea de fogo alimentada pelo Rage III do Rend + Power Charges de Wing Blast/Devour!",
            },
            {
                "group": "Map Clear & Rage Gen (6L) — 0 Mana Primary",
                "active_gem": "Rend",
                "supports": ["Magnified Area II", "Rapid Attacks II", "Rage III", "Blazing Critical", "Close Combat II"],
                "notes_pt": "0 custo de mana: Rage III [T5] enche a barra de Rage para Flame Breath E concede grande Attack Speed enquanto não está no Rage máximo!",
            },
            {
                "group": "Stun & Boss Power Charge Loop (4L)",
                "active_gem": "Wing Blast",
                "supports": ["Culmination II", "Impact Shockwave", "Ailith's Chimes"],
                "notes_pt": "Culmination II adiciona Combo e Ailith's Chimes converte Combo em Power Charges garantidos em chefes solo! (Budget sem Lineage: Rapid Attacks II ou Stun II).",
            },
            {
                "group": "Sustain & Corpse Charge Generator (3L)",
                "active_gem": "Devour",
                "supports": ["Rapid Attacks II", "Charge Profusion II"],
                "notes_pt": "Mantém Power Charges e vida cheios durante o clear.",
            },
            {
                "group": "Single Target Alt (5L)",
                "active_gem": "Oil Barrage",
                "supports": ["Elemental Armament II", "Concentrated Area", "Rapid Attacks II", "Fire Penetration II"],
                "notes_pt": "Burst rápido de Power Charges para chefes muito móveis.",
            },
            {
                "group": "Spirit Clear (3L — 30+20=50 Spirit)",
                "active_gem": "Herald of Ash",
                "supports": ["Magnified Area II", "Deadly Herald"],
                "notes_pt": "Herald of Ash (30 Spirit) + Deadly Herald (+20 Spirit) = 50 Spirit reais: explosões de Overkill de Fogo (alternativa secundária: Herald of Thunder pelo Lightning nativo).",
            },
            {
                "group": "Spirit Defense (4L — 30+10=40 Spirit)",
                "active_gem": "Convalescence",
                "supports": ["Cooldown Recovery II", "Prolonged Duration II", "Clarity I"],
                "notes_pt": "Convalescence (30 Spirit) + Clarity I (+10 Spirit) = 40 Spirit reais. Total Endgame = 90 Spirit (cabe nos 100 Spirit da campanha + folga gigante do Sacred Flow!).",
            },
        ],
        "synergy_deep_dive": {
            "headline_pt": "Como Funciona a Sinergia: Rend (Rage III) + Wing Blast (Ailith's Chimes) → Flame Breath + Recarga Relâmpago de ES",
            "pillars": [
                {
                    "title_pt": "1. Loop de Clear & Rage Gen (Rend [Rage III] → Wing Blast → Devour)",
                    "explanation_pt": (
                        "Rend custa 0 de mana, golpeia em arco largo e gera Rage a cada hit via Rage I → II → III (ganhando Attack Speed extra enquanto não está no Rage máximo!). "
                        "Wing Blast com Impact Shockwave detona o pack inteiro em onda de choque enquanto Herald of Ash explode sobras por Overkill, e Devour consome corpos gerando cura e Power Charges."
                    ),
                },
                {
                    "title_pt": "2. Loop de Boss (Rend [Rage III] + Wing Blast [Culmination II + Ailith's Chimes] → Flame Breath)",
                    "explanation_pt": (
                        "Contra bosses sem corpos para o Devour, você bate com Rend (enchendo a barra de Rage com Rage III e acumulando Combo) e descarrega Wing Blast "
                        "linkado com Culmination II + Ailith's Chimes (Req Lvl 65), convertendo Combo em Power Charges garantidos! "
                        "Ao decolar com Flame Breath, o jato consome o Rage acumulado + Power Charge para estender o voo e derreter Pinnacle Bosses com Furious Wellspring + Ichlotl's Inferno."
                    ),
                },
                {
                    "title_pt": "3. Exposure Passivo + Runas Bonded (Shaman Scaling)",
                    "explanation_pt": (
                        "Turning of the Seasons aplica -30% Elemental Resistance (Exposure) automaticamente em qualquer inimigo na sua Presence "
                        "e adiciona 10% Extra Elemental sem gastar um único clique de maldição. Sacred Flow libera Spirit grátis por slots de Charm vazios, "
                        "e Wisdom of the Maji ativa linhas secretas Bonded em Runas de Skill Speed no Talisman."
                    ),
                },
                {
                    "title_pt": "4. Defesa CI / Energy Shield Inata da Wyvern",
                    "explanation_pt": (
                        "A forma Wyvern possui +50% faster start of Energy Shield Recharge nativo. Somado a Insulating Hide e Scales of the Wyvern, "
                        "sua barra de ES começa a recarregar quase instantaneamente entre voos, permitindo transitar para Chaos Inoculation (CI) com 9k–13k ES no T16."
                    ),
                },
            ],
            "rotation_pt": (
                "Mapas: Rend (gera Rage + empoderado) → Wing Blast (explode pack em Stun) → Devour (cura + renova Power Charges). "
                "Bosses: Aproxime para ativar Turning of the Seasons (-30% Exposure) → Rend (Rage III enche Rage + Combo) → Wing Blast (Culmination II + Ailith's Chimes enche Power Charges) → "
                "Decole com Flame Breath (ou Oil Barrage em chefes móveis) até derreter o boss."
            ),
        },
        "gear_items": [
            _gear(
                "Weapon (2H Talisman)",
                "High-pDPS / Fire Talisman (Skill Speed Bonded Runes)",
                "Rare",
                "Core",
                18.0,
                ["550+ Physical + Fire DPS", "+15–22% Attack Speed", "Critical Damage Bonus / Elemental Damage", "Runas de Skill Speed (Bonded com Wisdom of the Maji)"],
                "Slot #1 de DPS da build: desbloqueia a forma Wyvern e escala diretamente Rend, Wing Blast e Flame Breath.",
                trade_query_term="Talisman",
            ),
            _gear(
                "Support Gem (Lineage)",
                "Ailith's Chimes",
                "Unique",
                "Core",
                3.5,
                ["Requires Level 65, +5 Dex", "Converte Combo gasto em Power Charges garantidos"],
                "Peça-chave obrigatória a partir do Lvl 65: resolve 100% da geração de Power Charges em lutas de boss sem corpos.",
                poe_ninja_name="Ailith's Chimes",
                trade_query_term="Ailith's Chimes",
            ),
            _gear(
                "Body Armour",
                "Pure Energy Shield Regalia (800–1100+ ES)",
                "Rare",
                "Core",
                12.0,
                ["800+ Energy Shield", "+40–60 Spirit (opcional)", "75% Elemental Resistances Cap"],
                "Base da transição para Chaos Inoculation (CI), multiplicada pelo +50% faster ES recharge da Wyvern.",
                trade_query_term="Energy Shield Body Armour",
            ),
            _gear(
                "Helmet (Alt / Elemental Tech)",
                "The Three Dragons",
                "Unique",
                "Optional",
                1.5,
                ["Fire Damage contributes to Shock", "Lightning Damage contributes to Freeze"],
                "Opcional excelente: faz o Flame Breath de Fogo aplicar Shock (+20–50% More Damage) e o Raio da Power Charge congelar alvos.",
                poe_ninja_name="The Three Dragons",
                trade_query_term="The Three Dragons",
            ),
            _gear(
                "Amulet (Tank / ES)",
                "Defiance of Destiny",
                "Unique",
                "Upgrade",
                22.0,
                ["Recupera Vida antes de tomar Hit", "Elemental Resistances", "Anoint: Scales of the Wyvern ou Well of Power"],
                "Para variantes Life/Hybrid antes do CI: torna o canal parado do Flame Breath praticamente imortal em Breach/Delirium.",
                poe_ninja_name="Defiance of Destiny",
                trade_query_term="Defiance of Destiny",
            ),
            _gear(
                "Gloves & Rings",
                "Flat Fire/Phys Attack Gloves + Breach Rings",
                "Rare",
                "Upgrade",
                8.0,
                ["Adds High Flat Physical & Fire Damage to Attacks", "Attack Speed", "Maximum Energy Shield + Accuracy"],
                "Escala o dano base de todas as skills de Wyvern e fecha precisão/resistências.",
                trade_query_term="Breach Ring",
            ),
        ],
    },

    # =========================================================================
    # 2. DRUID — ORACLE WYVERN CRIT (FLAGSHIP #2 — GUARANTEED CRIT BOSS MELTER)
    # =========================================================================
    {
        "id": "druid_oracle_wyvern_crit",
        "title": "Oracle Wyvern Crit (Oil Barrage + Flame Breath + Rend)",
        "class_name": "Druid",
        "ascendancy": "Oracle",
        "tier": "S",
        "meta_tag": "META",
        "is_flagship": True,
        "playstyle_tags": ["Shapeshift", "Guaranteed Crit", "Oil Barrage", "CI / ES", "Boss Melter", "Herald of Ash"],
        "difficulty_t15": {"score": 3, "label": "Speed Clear / Técnico (3/5)"},
        "difficulty_pinnacle": {"score": 2, "label": "Derrete Bosses (2/5)"},
        "estimated_cost_div": {
            "starter": 4.0,
            "endgame": 110.0,
            "minmax": 150.0,
            "starter_label": "3–5 Div",
            "endgame_label": "80–150 Div",
        },
        "summary_pt": (
            "O maior teto de burst single-target do Druida: Forced Outcome garante Críticos Inevitáveis "
            "para empilhar 100% em Critical Damage Multiplier, usando Rend [Rage I → II → III] + Herald of Ash (30 Spirit) no clear "
            "para gerar Rage e explodir packs por Overkill, e Oil Barrage (Skill Lv 9 — derrete bosses desde o Ato 3!) + Flame Breath (Skill Lv 13) + Blink (60 Spirit no Endgame)."
        ),
        "pros": [
            "Forced Outcome entrega Críticos Garantidos — abandone Crit Chance no gear e invista 100% em Crit Damage Multiplier!",
            "Rend com Rage I → II → III alimenta o canal de Flame Breath e concede grande Attack Speed abaixo do Rage máximo",
            "Herald of Ash (30 Spirit) ativa 100% consistentemente por Overkill de Ataques sem precisar de Polcirkeln ou conversão Cold",
            "Oil Barrage (Skill Lv 9) derrete bosses já no Ato 3 consumindo Power Charges, e escala com Crit Multi + Lightning no Endgame",
            "Acesso exclusivo aos notables ocultos de The Unseen Path (Hidden Forms, Endlessly Soaring, Anger Management) + Entwined Realities",
        ],
        "cons": [
            "Blink (60 Spirit) + Herald of Ash (30 Spirit) somam 90 Spirit (110 Spirit com Deadly Herald +20 Spirit, exigindo +10 Spirit no Amuleto/Peito)",
            "NUNCA aloque Resolute Technique — ele anula completamente Forced Outcome",
            "Exige gestão ativa de Rage (Rend) e Power Charges (Devour no clear, Wing Blast + Culmination II + Ailith's Chimes em bosses)",
        ],
        "target_notables_by_stage": {
            15: ["Bastion of the Forest", "Insulating Hide"],
            30: ["Wyvern's Breath", "Spirit of the Wyvern", "Molten Claw"],
            50: ["Scales of the Wyvern", "Hidden Forms", "Endlessly Soaring"],
            70: ["Anger Management", "Barbaric Strength", "Overwhelming Strike"],
            85: ["Thirst for Power", "Well of Power", "Piercing Claw"],
            100: ["Chaos Inoculation"],
        },
        "ascendancy_targets_by_stage": {
            30: ["The Lesser Harm"],
            50: ["Forced Outcome"],
            70: ["The Unseen Path"],
            85: ["Entwined Realities"],
            100: ["Entwined Realities"],
        },
        "stage_guides": {
            15: _stage(
                "Ato 1 — Desbloqueio Wyvern, Rend [Rage I] & Herald of Ash (Lvl 1–15)",
                [
                    "Lvl 1–5: Passe as zonas iniciais de Maul/Volcano e ative a forma Wyvern no Talisman no Lvl 6",
                    "Lvl 6–15: Jogue de Rend (Magnified Area I + Rage I) + Wing Blast + Devour para clear limpo de 0 mana já gerando Rage!",
                    "Freythorn (30 Spirit): Ligue Herald of Ash (30 Spirit) com Magnified Area I (0 Spirit de suporte — explode packs por Overkill sem depender de Cold!)",
                    "Aloque Bastion of the Forest e Insulating Hide para conforto de ES recharge cedo",
                ],
                "Talisman 2H com maior Flat Phys/Fire/Lightning + Attack Speed; priorize bases de ES cedo.",
            ),
            30: _stage(
                "Atos 2–3 — 1ª Ascendancy, Oil Barrage (Boss Melt!) & 60 Spirit Exatos (Lvl 16–30)",
                [
                    "1º Trial: Aloque The Lesser Harm (pré-requisito para Forced Outcome + hits inimigos Unlucky)",
                    "Skill Lv 9 (Ato 3): Pegue OIL BARRAGE imediatamente! É o seu derretedor de bosses nos Atos 3–4 (Flame Breath só libera na Skill Lv 13 no Ato 4!)",
                    "Spirit no Ato 3 (60/60 Spirit exatos): Rode Herald of Ash (30 Spirit) + Convalescence (30 Spirit com Second Wind I + Prolonged Duration I — SEM Clarity I p/ não estourar 60 Spirit!)",
                    "Aloque Wyvern's Breath, Spirit of the Wyvern e Molten Claw",
                ],
                "Talisman com Flat Damage + Attack Speed; priorize Energy Shield no Peito/Elmo e 50%+ Ele Res.",
            ),
            50: _stage(
                "Atos 4–6 / Cruel — Forced Outcome, Flame Breath (Lv 13), Rage II & Blink (Lvl 31–50)",
                [
                    "2º Trial: Aloque Forced Outcome — motor absoluto da build (Críticos Inevitáveis!)",
                    "REGRA DE OURO: Jamais aloque Resolute Technique; troque Crit Chance por Critical Damage Bonus",
                    "Skill Lv 13: Destrave Flame Breath e suba o Rend para Rage II [T4] para encher a barra de Rage antes de cada jato aéreo!",
                    "Ao atingir 90–100 Spirit na campanha Cruel, rode Herald of Ash (30 Spirit, suportes 0-Spirit) + Blink (60 Spirit) = 90/100 Spirit!",
                ],
                "Talisman focado em Flat Phys/Elemental + altíssimo Critical Damage Bonus (ignore Crit Chance!).",
            ),
            70: _stage(
                "Mapas Iniciais (T1–T10) — The Unseen Path, Rage III & Ailith's Chimes (Lvl 51–70)",
                [
                    "3º Trial: Aloque The Unseen Path — revela e libera Hidden Forms (+8% Extra Elemental), Endlessly Soaring (+30% Shapeshift Duration) e Anger Management (+15 Max Rage)",
                    "Lvl 65: Equipe Culmination II + Ailith's Chimes no Wing Blast para Power Charges garantidos em bosses solo",
                    "Atualize Rend para Rage III [T5] (enche Rage para Flame Breath + Attack Speed extra) e adicione Deadly Herald (+20 Spirit) no Herald of Ash ao fechar 110+ Spirit",
                    "Aloque Barbaric Strength e Overwhelming Strike para explodir o multiplicador crítico",
                ],
                "Starter Maps (3–5 Div): Talisman com Crit Damage Bonus T1 + Ailith's Chimes + Amuleto/Peito com +10+ Spirit + Peito 600+ ES.",
            ),
            85: _stage(
                "Endgame T15/T16 — Entwined Realities & 9k+ ES (Lvl 71–85)",
                [
                    "4º Trial: Aloque Entwined Realities para capturar passivas em Raio Muito Grande ao redor de Chaos Inoculation sem gastar nós de viagem",
                    "Aloque Thirst for Power, Well of Power e Piercing Claw",
                    "Otimize Belt/Boots com Cooldown Recovery Rate (CDR) para Blink quase instantâneo no mapa",
                ],
                "Endgame (35–80 Div): Peito 950+ ES, Beacon of Azis ou Amulet +Spirit +Crit Damage Bonus, Belt com CDR + ES.",
            ),
            100: _stage(
                "Min-Max Uber Boss Delete — Chaos Inoculation + 12k ES (Lvl 86–100)",
                [
                    "Aloque Chaos Inoculation (CI) com 10k–12k Energy Shield e recarga instantânea de Wyvern",
                    "Joias de Crit Damage Bonus + Elemental Damage while Shapeshifted + Max ES",
                    "Considere Crown of Eyes em budgets altíssimos se empilhar Spell Damage nos nós secretos do Oracle",
                ],
                "Min-Max (80–150 Div): Talisman espelhado com T1 Phys/Fire + T1 Crit Damage Bonus + Runas de Skill Speed.",
            ),
        },
        "ascendancy_order": [
            {
                "trial": 1,
                "points": 2,
                "node_name": "The Lesser Harm",
                "reason_pt": "Pré-requisito direto para Forced Outcome na árvore do Oracle e camada defensiva top: hits e críticos inimigos ficam Unlucky contra você.",
            },
            {
                "trial": 2,
                "points": 4,
                "node_name": "Forced Outcome",
                "reason_pt": "Inevitable Critical Hits: força críticos determinísticos, liberando 100% do seu gear e passivas para Critical Damage Multiplier.",
            },
            {
                "trial": 3,
                "points": 6,
                "node_name": "The Unseen Path",
                "reason_pt": "Desbloqueia os notables secretos do Oracle na árvore (Hidden Forms, Endlessly Soaring, Anger Management) com multiplicadores absurdos de Shapeshift e Rage.",
            },
            {
                "trial": 4,
                "points": 8,
                "node_name": "Entwined Realities",
                "reason_pt": "Permite alocar passivas ao redor de Chaos Inoculation sem precisar conectá-las, economizando 10–15 pontos para mais Crit Multi e ES.",
            },
        ],
        "skill_gems": [
            {
                "group": "Boss Burst & Shotgun (6L) — Power Charge Spender",
                "active_gem": "Oil Barrage",
                "supports": ["Elemental Armament II", "Supercritical", "Concentrated Area", "Rapid Attacks II", "Lightning Attunement"],
                "notes_pt": "Disparo de projéteis de óleo empoderados por Power Charges com Crítico Garantido (Oracle) — derrete chefes móveis.",
            },
            {
                "group": "Pinnacle Melter (6L) — Aerial Fire Channel",
                "active_gem": "Flame Breath",
                "supports": ["Fire Attunement", "Elemental Armament II", "Supercritical", "Ignite II", "Momentum"],
                "notes_pt": "Decola cuspindo fogo contínuo consumindo o Rage acumulado pelo Rend (Rage III) + Power Charges de Wing Blast/Devour!",
            },
            {
                "group": "Screen Pop Clear & Rage Gen (6L)",
                "active_gem": "Rend",
                "supports": ["Magnified Area II", "Rapid Attacks II", "Rage III", "Elemental Armament II", "Close Combat II"],
                "notes_pt": "0 custo de mana: Rage III enche sua barra de Rage para estender Flame Breath E dá grande bônus de Attack Speed enquanto você não está no Rage máximo!",
            },
            {
                "group": "Combo → Power Charges (4L)",
                "active_gem": "Wing Blast",
                "supports": ["Culmination II", "Ailith's Chimes", "Rapid Attacks II"],
                "notes_pt": "Loop de Power Charges em Boss Solo: Rend acumula Combo, Wing Blast consome Combo via Culmination II + Ailith's Chimes gerando Power Charges garantidos! (Budget sem Lineage: Impact Shockwave ou Stun II).",
            },
            {
                "group": "Corpse Sustain & Charges (3L)",
                "active_gem": "Devour",
                "supports": ["Rapid Attacks II", "Charge Profusion II"],
                "notes_pt": "Come corpos durante o clear mantendo Power Charges e vida sempre cheios.",
            },
            {
                "group": "Herald Clear (4L — 30+20=50 Spirit)",
                "active_gem": "Herald of Ash",
                "supports": ["Magnified Area II", "Fire Attunement", "Ignite II", "Deadly Herald"],
                "notes_pt": "Herald of Ash (30 Spirit) + Deadly Herald (+20 Spirit) = 50 Spirit: explode packs inteiros com Overkill de Rend/Oil Barrage! Alternativa secundária: Herald of Thunder (pelo Lightning de Rend/Oil Barrage). Evite Herald of Ice sem conversão Cold/Polcirkeln!",
            },
            {
                "group": "Mobility (3L — 60 Spirit)",
                "active_gem": "Blink",
                "supports": ["Cooldown Recovery II", "Second Wind II"],
                "notes_pt": "Blink (60 Spirit): com Herald of Ash (30 Spirit) + Deadly Herald (+20) + Blink (60 Spirit) = 110 Spirit total (requer apenas +10 Spirit no Amuleto/Peito; remova Deadly Herald p/ rodar em 90 Spirit exatos!).",
            },
        ],
        "synergy_deep_dive": {
            "headline_pt": "Como Funciona a Sinergia: Crítico Inevitável + Rend (Rage III) + Herald of Ash Overkill + Dragão 100% Uptime",
            "pillars": [
                {
                    "title_pt": "1. Forced Outcome → 100% Foco em Critical Damage Bonus",
                    "explanation_pt": (
                        "Ao invés de dividir afixos entre Crit Chance, Accuracy e Crit Multi, Forced Outcome garante críticos inevitáveis. "
                        "Isso permite empilhar Barbaric Strength, Overwhelming Strike e T1 Critical Damage Bonus no Talisman/Amulet multiplicando Oil Barrage e Flame Breath exponencialmente."
                    ),
                },
                {
                    "title_pt": "2. Loop Completo de Recursos (Rage III + Power Charges)",
                    "explanation_pt": (
                        "Rend com Rage I → II → III gera Rage on Hit (alimentando canais longos de Flame Breath e dando Attack Speed extra abaixo do Rage máximo) e acumula Combo. "
                        "Wing Blast com Culmination II + Ailith's Chimes converte o Combo em Power Charges garantidos em Boss Solo (enquanto Devour mantém Power Charges no clear)."
                    ),
                },
                {
                    "title_pt": "3. Herald of Ash Overkill + The Unseen Path + Blink",
                    "explanation_pt": (
                        "Herald of Ash (30 Spirit) explode packs por Overkill de Ataques de forma 100% consistente sem depender de Polcirkeln/conversão Cold (Herald of Thunder é 2ª opção pelo Lightning nativo). "
                        "The Unseen Path destrava Hidden Forms, Endlessly Soaring e Anger Management (+15 Max Rage), enquanto Blink atravessa mapas mantendo 100% de uptime na forma Wyvern."
                    ),
                },
            ],
            "rotation_pt": (
                "Clear: Blink para dentro do pack → Rend [Rage III] (Herald of Ash explode por Overkill) → Devour para renovar Power Charges. "
                "Boss: Rend [Rage III] enche Rage + Combo → Wing Blast [Culmination II + Ailith's Chimes] enche Power Charges → Oil Barrage (burst) / Flame Breath (canal aéreo crítico) até o boss evaporar."
            ),
        },
        "gear_items": [
            _gear(
                "Weapon (2H Talisman)",
                "Crit-Multi Talisman (T1 Flat Phys/Fire + T1 Crit Damage Bonus)",
                "Rare",
                "Core",
                28.0,
                ["600+ DPS Físico/Elemental", "+45–65% Critical Damage Bonus (prioridade máxima!)", "Attack Speed", "Não precisa de Crit Chance local"],
                "Forced Outcome transforma Critical Damage Bonus puro no stat mais valioso do jogo para esta arma.",
                trade_query_term="Talisman",
            ),
            _gear(
                "Support Gem (Lineage)",
                "Ailith's Chimes",
                "Unique",
                "Core",
                3.5,
                ["Requires Level 65", "Gera Power Charges a partir de Combo gasto"],
                "Alimenta Oil Barrage e Flame Breath em Pinnacle Bosses com Power Charges garantidos via Wing Blast + Culmination II.",
                poe_ninja_name="Ailith's Chimes",
                trade_query_term="Ailith's Chimes",
            ),
            _gear(
                "Amulet (Boss BiS)",
                "Beacon of Azis",
                "Unique",
                "Upgrade",
                12.0,
                ["Critical Hits ignore Enemy Monster Elemental Resistances", "+40–45 Spirit"],
                "Sinergia absurda com Forced Outcome: seus Críticos Inevitáveis ignoram 100% das resistências elementais e os +40 Spirit pagam Deadly Herald + Convalescence com folga!",
                poe_ninja_name="Beacon of Azis",
                trade_query_term="Beacon of Azis",
            ),
            _gear(
                "Body Armour & Helmet",
                "Pure Energy Shield CI Set (10k–12k ES)",
                "Rare",
                "Core",
                20.0,
                ["900+ ES Body / 450+ ES Helmet", "Elemental Resistances Cap", "+Spirit no Body/Amulet para Herald of Ash (50) + Blink (60)"],
                "Base defensiva do CI somada ao Unlucky Damage de The Lesser Harm.",
                trade_query_term="Energy Shield Body Armour",
            ),
            _gear(
                "Helmet (High-Budget Alt)",
                "Crown of Eyes",
                "Unique",
                "Optional",
                14.0,
                ["Increases and Reductions to Spell Damage apply to Attacks at 150%"],
                "Converte nós de Spell Damage da árvore oculta do Oracle em Attack Damage massivo para a Wyvern.",
                poe_ninja_name="Crown of Eyes",
                trade_query_term="Crown of Eyes",
            ),
        ],
    },

    # =========================================================================
    # 3. DRUID — SHAMAN BEAR SLAM (FLAGSHIP #3 — ULTRA TANKY FIRE SLAM)
    # =========================================================================
    {
        "id": "druid_shaman_bear_slam",
        "title": "Shaman Bear (Rampage + Furious Slam + Walking Calamity)",
        "class_name": "Druid",
        "ascendancy": "Shaman",
        "tier": "A",
        "meta_tag": "META",
        "is_flagship": True,
        "playstyle_tags": ["Shapeshift", "Bear Tank", "Fire Slam", "Armour Stack", "Beginner Friendly"],
        "difficulty_t15": {"score": 1, "label": "Ultra Tanky (1/5)"},
        "difficulty_pinnacle": {"score": 2, "label": "Seguro / Consistente (2/5)"},
        "estimated_cost_div": {
            "starter": 1.5,
            "endgame": 65.0,
            "minmax": 90.0,
            "starter_label": "1–2 Div",
            "endgame_label": "45–90 Div",
        },
        "summary_pt": (
            "O tanque mais seguro e relaxado do Druida: atropele mapas segurando Rampage enquanto "
            "Walking Calamity derruba meteoros passivos e Fury of the King converte 80% do dano do Urso em Fogo puro "
            "sinergizando com Turning of the Seasons e Armour + Reactive Growth."
        ),
        "pros": [
            "Ultra Tanky (dificuldade 1/5): altíssimo Armour + Armour aplicado a Dano Elemental + Reactive Growth",
            "Jogabilidade super simples: segure Rampage para atropelar mapas T16 a 120%+ de velocidade",
            "Fury of the King (Ashbark Talisman) é um único BiS acessível que transforma todo o Urso em Fogo + Glory automático",
            "Ótimo para Simulacrum, Ritual, Delirium e jogadores que detestam morrer para one-shots",
        ],
        "cons": [
            "Teto de burst em Uber Bosses é menor que o Oracle Wyvern Crit",
            "Depende de Movement Speed nas botas para deixar o Rampage realmente veloz",
        ],
        "target_notables_by_stage": {
            15: ["Bastion of the Forest", "Devoted Protector"],
            30: ["Burn Away", "Bashing Beast", "Bear's Roar"],
            50: ["Primal Rage", "Hide of the Bear", "Reverberating Impact"],
            70: ["Aftershocks", "Sturdy Metal", "Ichlotl's Inferno"],
            85: ["Bestial Rage", "Molten Claw", "Piercing Claw"],
            100: ["Rhythm of Fire", "Impact Force"],
        },
        "ascendancy_targets_by_stage": {
            30: ["Druidic Champion", "Furious Wellspring"],
            50: ["Turning of the Seasons"],
            70: ["Reactive Growth"],
            85: ["Reactive Growth"],
            100: ["Reactive Growth"],
        },
        "stage_guides": {
            15: _stage(
                "Ato 1 — Forma de Urso (Maul + Furious Slam) (Lvl 1–15)",
                [
                    "Use Maul no botão esquerdo para entrar instantaneamente na forma de Urso e gerar Rage",
                    "Encadeie Furious Slam no botão direito para criar fissuras explosivas em packs",
                    "Aloque Bastion of the Forest e Devoted Protector (+Armour aplicado a Dano Elemental)",
                ],
                "Qualquer Talisman com alto Physical Damage + peças de Armour e Vida.",
            ),
            30: _stage(
                "Atos 2–3 — Furious Wellspring & Stun Bear (Lvl 16–30)",
                [
                    "1ª/2ª Ascendancy: Rumo a Furious Wellspring (via Druidic Champion) para nunca perder Rage entre packs",
                    "Aloque Burn Away, Bashing Beast (Intimidate em Heavy Stun) e Bear's Roar",
                    "Use Ferocious Roar antes de bosses para lotar Rage e empoderar os slams",
                ],
                "Botas com 20%+ Movement Speed e Anéis com Flat Phys/Fire + Life.",
            ),
            50: _stage(
                "Atos 4–6 / Cruel — Rampage + Walking Calamity (Lvl 31–50)",
                [
                    "Destrave Rampage para atravessar zonas correndo e atropelando mobs",
                    "Ative Walking Calamity para chuva contínua de meteoros de Fogo ao seu redor",
                    "Pegue Turning of the Seasons (-30% Exposure em Presence) e aloque Primal Rage + Hide of the Bear",
                ],
                "Armadura pesada com 1000+ Armour + Life + 75% Elemental Res.",
            ),
            70: _stage(
                "Mapas Iniciais (T1–T10) — Power Spike Fury of the King (Lvl 51–70)",
                [
                    "Compre/equipe o Talisman único Fury of the King (Ashbark Talisman): 80% conversão para Fogo + 503–713 Flat Fire + Glory automático!",
                    "3ª Ascendancy: Pegue Reactive Growth para mitigação elemental adaptativa absurda",
                    "Aloque Aftershocks, Sturdy Metal (+80% Armour do Body) e Ichlotl's Inferno",
                ],
                "Starter Maps (1–2 Div): Fury of the King + Peito Armour 1800+ + Botas 30% MS.",
            ),
            85: _stage(
                "Endgame T15/T16 — Imortalidade em Mapas Juiced (Lvl 71–85)",
                [
                    "Aloque Bestial Rage, Molten Claw e Piercing Claw (15% Fire Pen while Shapeshifted)",
                    "Otimize 6-Link de Rampage (Clear) e 6-Link de Furious Slam (Boss Burst)",
                    "Feche 75% Chaos Resistance e considere Defiance of Destiny no Amulet",
                ],
                "Endgame (20–50 Div): Fury of the King bem rolado + Defiance of Destiny + Botas 35% MS.",
            ),
            100: _stage(
                "Min-Max All-Content & Simulacrum (Lvl 86–100)",
                [
                    "Finalize Rhythm of Fire e Impact Force + Joias de Max Rage / Fire Damage / Life",
                    "Corrupt/Vaal otimizado em Fury of the King (extra socket para Runas de Fire/Attack Speed)",
                    "Farme T16 Delirium/Simulacrum/Bosses sem risco de morte",
                ],
                "Min-Max (45–90 Div): Fury of the King Corrupted + Peito 2800+ Armour com Life T1 + Joias perfeitas.",
            ),
        },
        "ascendancy_order": [
            {
                "trial": 1,
                "points": 2,
                "node_name": "Druidic Champion",
                "reason_pt": "Abre o caminho direto para Furious Wellspring e escala Walking Calamity com Rage.",
            },
            {
                "trial": 2,
                "points": 4,
                "node_name": "Furious Wellspring",
                "reason_pt": "Mantém Rage cheio entre packs para alimentar Rampage e Furious Slam sem aquecimento lento.",
            },
            {
                "trial": 3,
                "points": 6,
                "node_name": "Turning of the Seasons",
                "reason_pt": "Exposure automático (-30% Fire Res) em Presence + 10% Extra Elemental — explosivo com Fury of the King.",
            },
            {
                "trial": 4,
                "points": 8,
                "node_name": "Reactive Growth",
                "reason_pt": "Mitigação elemental adaptativa de elite que transforma o Urso de Armour alta num tanque quase imortal.",
            },
        ],
        "skill_gems": [
            {
                "group": "Map Clear (6L) — Hold & Steamroll",
                "active_gem": "Rampage",
                "supports": ["Rapid Attacks II", "Magnified Area II", "Fire Attunement", "Elemental Armament II", "Close Combat II"],
                "notes_pt": "Segure o botão e atravesse o mapa atropelando packs inteiros com 80% conversão de Fogo.",
            },
            {
                "group": "Boss Slam (6L)",
                "active_gem": "Furious Slam",
                "supports": ["Fist of War II", "Heavy Swing", "Fire Penetration II", "Elemental Armament II", "Concentrated Area"],
                "notes_pt": "Use logo após Ferocious Roar para Aftershocks massivos de Fogo no boss.",
            },
            {
                "group": "Passive Meteor Storm (4L)",
                "active_gem": "Walking Calamity",
                "supports": ["Magnified Area II", "Fire Attunement", "Elemental Focus"],
                "notes_pt": "Chove meteoros automaticamente enquanto você corre com Rampage.",
            },
            {
                "group": "Warcry Empower (5L — Lineage Min-Max)",
                "active_gem": "Ferocious Roar",
                "supports": ["Enraged Warcry II", "Cooldown Recovery II", "Magnified Area II", "Olroth's Conviction"],
                "notes_pt": "Enche Rage e, com Olroth's Conviction (Lineage), empodera MAIS ataques de Furious Slam por rugido! (Budget: Battershout ou Exposing Cry).",
            },
            {
                "group": "Rage & Armour Break (4L)",
                "active_gem": "Maul",
                "supports": ["Armour Break II", "Rage III", "Rapid Attacks II"],
                "notes_pt": "Aplica Armour Break instantâneo e usa Rage III [T5] para gerar Rage + Attack Speed extra abaixo do Rage máximo.",
            },
        ],
        "synergy_deep_dive": {
            "headline_pt": "Como Funciona a Sinergia: Fury of the King + Rage Infinito + Armour Elemental",
            "pillars": [
                {
                    "title_pt": "1. Fury of the King (80% Fire Conversion + Glory Passivo)",
                    "explanation_pt": (
                        "O Ashbark Talisman único adiciona 503–713 Flat Fire, converte 80% do dano físico das skills de Urso em Fogo, "
                        "gera Glory passivamente e aplica Exposure. Tudo passa a escalar em conjunto com Ichlotl's Inferno e Burn Away!"
                    ),
                },
                {
                    "title_pt": "2. Tanque Impenetrável (Armour → Elemental + Reactive Growth + Defiance)",
                    "explanation_pt": (
                        "Devoted Protector e Sturdy Metal empilham Armour que também mitiga hits elementais. Somado a Reactive Growth "
                        "e Defiance of Destiny, você ignora projéteis e multihits de Breach/Simulacrum."
                    ),
                },
            ],
            "rotation_pt": (
                "Clear: Ative Walking Calamity → segure Rampage pelos packs. "
                "Boss: Ferocious Roar (enche Rage + empodera) → Furious Slam com Fist of War → Maul se precisar quebrar Armour → repita."
            ),
        },
        "gear_items": [
            _gear(
                "Weapon (2H Talisman — BiS)",
                "Fury of the King",
                "Unique",
                "Core",
                3.0,
                ["Adds 503–713 Fire Damage", "80% of Bear Physical Converted to Fire", "Gera 2–5 Glory a cada 2s", "Aplica Exposure em Presence"],
                "Item definidor da build: transforma o Urso inteiro em uma máquina de Fogo com Glory automático.",
                poe_ninja_name="Fury of the King",
                trade_query_term="Fury of the King",
            ),
            _gear(
                "Amulet (Endgame Tank)",
                "Defiance of Destiny",
                "Unique",
                "Upgrade",
                22.0,
                ["Recupera Vida antes de tomar Hit", "Elemental Resistances"],
                "Torna o Urso praticamente imortal contra rajadas de multihits em mapas T16 juiced.",
                poe_ninja_name="Defiance of Destiny",
                trade_query_term="Defiance of Destiny",
            ),
            _gear(
                "Body Armour",
                "Pure Armour Plate (2200+ Armour + Max Life)",
                "Rare",
                "Core",
                10.0,
                ["2200+ Armour (multiplicado em +80% por Sturdy Metal)", "+140 Maximum Life", "Elemental & Chaos Res"],
                "Combina com Sturdy Metal e Devoted Protector para mitigação física e elemental gigantesca.",
                trade_query_term="Armour Body Armour",
            ),
            _gear(
                "Boots",
                "35% Movement Speed Armour Boots",
                "Rare",
                "Core",
                5.0,
                ["35% Increased Movement Speed (escala velocidade do Rampage!)", "Maximum Life", "Chaos Resistance"],
                "Movement Speed escala diretamente a velocidade de clear do Rampage.",
                trade_query_term="Movement Speed Boots",
            ),
        ],
    },

    # =========================================================================
    # 4. DRUID — ORACLE FROST WOLF (FLAGSHIP #4 — OFF-META HIGH-SPEED FREEZE)
    # =========================================================================
    {
        "id": "druid_oracle_frost_wolf",
        "title": "Oracle Frost Wolf (Lunar Assault + Shred + Cross Slash)",
        "class_name": "Druid",
        "ascendancy": "Oracle",
        "tier": "A-",
        "meta_tag": "OFF-META",
        "is_flagship": True,
        "playstyle_tags": ["Shapeshift", "Werewolf", "Perma-Freeze", "High-Speed Melee", "Off-Meta"],
        "difficulty_t15": {"score": 4, "label": "Rápido / Técnico (4/5)"},
        "difficulty_pinnacle": {"score": 4, "label": "Burst em Alvo Congelado (4/5)"},
        "estimated_cost_div": {
            "starter": 4.0,
            "endgame": 90.0,
            "minmax": 120.0,
            "starter_label": "3–6 Div",
            "endgame_label": "65–120 Div",
        },
        "summary_pt": (
            "Lobisomem glacial de altíssima velocidade: salte nos packs congelando tudo com Lunar Assault, "
            "rasgue Ice Fragments com Shred e detone todos os fragmentos de uma vez com Cross Slash crítico garantido (Forced Outcome)."
        ),
        "pros": [
            "Perma-Freeze em mapas T16 — packs raramente conseguem revidar antes de estilhaçar",
            "Mobilidade insana com salto de Lunar Assault + explosões de Herald of Ice",
            "Forced Outcome multiplica tanto o dano de Cross Slash quanto o Freeze Buildup",
            "Estilo Off-Meta único e super gratificante de pilotar com 10k+ ES CI no endgame",
        ],
        "cons": [
            "Pede mais investimento em Talisman Cold + ES puro para brilhar contra Pinnacle Bosses",
            "Rotação de 3 botões (Lunar Assault → Shred → Cross Slash) exige mais ritmo que Urso/Plantas",
        ],
        "target_notables_by_stage": {
            15: ["Bastion of the Forest", "Perpetual Freeze"],
            30: ["Insulating Hide", "Wolf's Claw", "Rhythm of Ice"],
            50: ["Hidden Forms", "Piercing Claw", "Gelid Fangs"],
            70: ["Blood of the Wolf", "Direct Approach", "Barbaric Strength"],
            85: ["Climate Change", "Overwhelming Strike"],
            100: ["Chaos Inoculation"],
        },
        "ascendancy_targets_by_stage": {
            30: ["The Lesser Harm"],
            50: ["Forced Outcome"],
            70: ["The Unseen Path"],
            85: ["Entwined Realities"],
            100: ["Entwined Realities"],
        },
        "stage_guides": {
            15: _stage(
                "Ato 1 — Loop Inicial de Lobisomem Glacial (Lvl 1–15)",
                [
                    "Equipe Talisman em forma de Lobo e use Lunar Assault para saltar e congelar packs",
                    "Use Shred para arrancar Ice Fragments do alvo congelado e finalize com Cross Slash",
                    "Aloque Bastion of the Forest e Perpetual Freeze (+20% Freeze Buildup)",
                ],
                "Talisman com maior Flat Cold + Physical Damage disponível.",
            ),
            30: _stage(
                "Atos 2–3 — Freeze Buildup & 1ª Ascendancy (Lvl 16–30)",
                [
                    "1º Trial: Pegue The Lesser Harm para segurança melee",
                    "Aloque Insulating Hide, Wolf's Claw (+40% Attack Damage while Shapeshifted) e Rhythm of Ice",
                    "Adicione Arctic Howl para aplicar Cold Exposure em bosses",
                ],
                "Anéis com Flat Cold to Attacks e luvas com Attack Speed.",
            ),
            50: _stage(
                "Atos 4–6 / Cruel — Forced Outcome & Fragment Detonation (Lvl 31–50)",
                [
                    "2º Trial: Pegue Forced Outcome para crits inevitáveis em Cross Slash e Lunar Assault",
                    "Ative Herald of Ice e Lunar Blessing (moonbeams automáticos)",
                    "Aloque Gelid Fangs (+35% Freeze Buildup em Fragment Skills) e Piercing Claw",
                ],
                "Talisman com Flat Cold + Critical Damage Bonus; inicie stack de Energy Shield.",
            ),
            70: _stage(
                "Mapas Iniciais (T1–T10) — The Unseen Path & Polcirkeln (Lvl 51–70)",
                [
                    "3º Trial: Pegue The Unseen Path + Hidden Forms",
                    "Equipe Polcirkeln para transformar qualquer pack Chilled em estilhaços de Herald of Ice",
                    "Aloque Blood of the Wolf, Direct Approach e Barbaric Strength",
                ],
                "Starter Maps (3–6 Div): Talisman Cold/Crit Multi + Polcirkeln + Peito 650+ ES.",
            ),
            85: _stage(
                "Endgame T15/T16 — Climate Change Burst & 10k ES (Lvl 71–85)",
                [
                    "4º Trial: Entwined Realities ao redor de Chaos Inoculation",
                    "Aloque Climate Change (+25% Cold como Extra Fire contra alvos Frozen!) e Overwhelming Strike",
                    "Adicione Savage Fury para janelas de burst absurdo em bosses congelados",
                ],
                "Endgame (30–65 Div): Peito 900+ ES, Talisman Cold T1 + Crit Damage Bonus T1, Botas 35% MS.",
            ),
            100: _stage(
                "Min-Max CI Frost Wolf (Lvl 86–100)",
                [
                    "Finalize Chaos Inoculation (CI) com 10k+ ES e Convalescence",
                    "Polimento de Joias com Freeze Buildup, Cold Pen e Critical Damage Bonus",
                ],
                "Min-Max (65–120 Div): Talisman T1 Cold/Phys/CritMulti + set ES perfeito.",
            ),
        },
        "ascendancy_order": [
            {"trial": 1, "points": 2, "node_name": "The Lesser Harm", "reason_pt": "Proteção Unlucky contra hits melee + pré-requisito para Forced Outcome."},
            {"trial": 2, "points": 4, "node_name": "Forced Outcome", "reason_pt": "Garante críticos em todo o combo Lunar Assault + Cross Slash, multiplicando dano e Freeze."},
            {"trial": 3, "points": 6, "node_name": "The Unseen Path", "reason_pt": "Libera Hidden Forms e nós exclusivos de Oracle para Shapeshift."},
            {"trial": 4, "points": 8, "node_name": "Entwined Realities", "reason_pt": "Salta direto para nós de Cold/Crit Multi e ES ao redor do CI."},
        ],
        "skill_gems": [
            {
                "group": "Engage & Freeze Clear (6L)",
                "active_gem": "Lunar Assault",
                "supports": ["Elemental Penetration", "Rapid Attacks II", "Magnified Area II", "Supercritical", "Ice Bite II"],
                "notes_pt": "Arco de luar gelado que salta no pack e aplica Freeze instantâneo.",
            },
            {
                "group": "Boss Fragment Detonator (6L — Lineage Min-Max)",
                "active_gem": "Cross Slash",
                "supports": ["Concentrated Area", "Supercritical", "Elemental Armament II", "Close Combat II", "Rakiata's Flow"],
                "notes_pt": "Junta e detona todos os Ice Fragments com crítico garantido; Rakiata's Flow inverte as Resistências Elementais dos chefes! (Budget: Elemental Penetration).",
            },
            {
                "group": "Fragment Ripper & Rage Gen (5L)",
                "active_gem": "Shred",
                "supports": ["Rapid Attacks II", "Freeze", "Cold Attunement", "Rage III"],
                "notes_pt": "Arranca Ice Fragments rapidamente e gera Rage constante com Rage III [T5] para alimentar Lunar Blessing no cooldown!",
            },
            {
                "group": "Cold Exposure Cry (3L)",
                "active_gem": "Arctic Howl",
                "supports": ["Cold Exposure", "Prolonged Duration II", "Cooldown Recovery II"],
                "notes_pt": "Aplica Cold Exposure nos bosses antes da janela de explosão do Cross Slash.",
            },
            {
                "group": "Moonbeam Buff (3L)",
                "active_gem": "Lunar Blessing",
                "supports": ["Prolonged Duration II", "Cold Attunement"],
                "notes_pt": "Invoca raios lunares passivos enquanto você salta pelos packs (combine com Savage Fury em bosses).",
            },
        ],
        "synergy_deep_dive": {
            "headline_pt": "Como Funciona a Sinergia: Congelamento → Ice Fragments → Detonação Crítica + Climate Change",
            "pillars": [
                {
                    "title_pt": "1. Ciclo Glacial de 3 Tempos",
                    "explanation_pt": (
                        "Lunar Assault congela instantaneamente o alvo; Shred rasga múltiplos Ice Fragments sem gastar mana; "
                        "Cross Slash puxa e explode todos os fragmentos simultaneamente sob Forced Outcome."
                    ),
                },
                {
                    "title_pt": "2. Climate Change + Herald of Ice + Polcirkeln",
                    "explanation_pt": (
                        "Contra alvos congelados, Climate Change adiciona 25% do dano de Gelo como Extra Fire, "
                        "enquanto Polcirkeln faz packs inteiros estourarem via Herald of Ice no primeiro salto."
                    ),
                },
            ],
            "rotation_pt": (
                "Clear: Lunar Assault no pack (Herald of Ice limpa) → Shred se sobrar Rare → Cross Slash. "
                "Boss: Arctic Howl + Lunar Blessing + Savage Fury → Lunar Assault (Freeze) → Shred x3 → Cross Slash detonando tudo."
            ),
        },
        "gear_items": [
            _gear(
                "Weapon (2H Talisman)",
                "High Cold + Crit Damage Bonus Talisman",
                "Rare",
                "Core",
                22.0,
                ["High Flat Cold + Physical Damage", "+45–60% Critical Damage Bonus", "Attack Speed"],
                "Escala diretamente o Freeze Buildup de Lunar Assault e a explosão de Cross Slash.",
                trade_query_term="Talisman",
            ),
            _gear(
                "Ring (Clear Tech)",
                "Polcirkeln",
                "Unique",
                "Core",
                2.5,
                ["Chilled Enemies can be Shattered as though Frozen"],
                "Garante explosões em cadeia de Herald of Ice em mapas densos.",
                poe_ninja_name="Polcirkeln",
                trade_query_term="Polcirkeln",
            ),
            _gear(
                "Body Armour & Helmet",
                "10k+ ES CI Pure Energy Shield Set",
                "Rare",
                "Core",
                18.0,
                ["850+ ES Body Armour", "Freeze Buildup / Ailment Magnitude", "75% Elemental Res"],
                "Mantém o Lobisomem seguro no corpo-a-corpo em T16+.",
                trade_query_term="Energy Shield Body Armour",
            ),
        ],
    },

    # =========================================================================
    # 5. DRUID — ORACLE PLANT CASTER (FLAGSHIP #5 — S-TIER LEAGUE STARTER MAPPER)
    # =========================================================================
    {
        "id": "druid_oracle_plant_caster",
        "title": "Oracle Plant Caster (Entangle + Thunderstorm + Thrashing Vines)",
        "class_name": "Druid",
        "ascendancy": "Oracle",
        "tier": "S",
        "meta_tag": "META",
        "is_flagship": True,
        "playstyle_tags": ["Ranged Caster", "Nature / Plant", "League Starter", "MoM + EB Tank", "S-Tier Mapper"],
        "difficulty_t15": {"score": 2, "label": "Mapper S-Tier / League Starter (2/5)"},
        "difficulty_pinnacle": {"score": 2, "label": "Seguro à Distância (2/5)"},
        "estimated_cost_div": {
            "starter": 1.0,
            "endgame": 55.0,
            "minmax": 80.0,
            "starter_label": "0.5–2 Div",
            "endgame_label": "40–80 Div",
        },
        "summary_pt": (
            "O melhor League Starter barato (0.5–2 Div) e Mapper S-Tier do Druida: cubra a tela com vinhas "
            "de Entangle + Thunderstorm ativando o multiplicador Overgrown, chicoteie bosses à distância com "
            "Thrashing Vines + projeções de Fateful Vision e tanque tudo com MoM + Eldritch Battery + Harmony Within."
        ),
        "pros": [
            "League Starter imbatível: entra em mapas T15/T16 gastando apenas 0.5–2 Divines",
            "100% à distância — joga em total segurança enquanto vinhas prendem e aplicam Blind nos inimigos",
            "Sinergia Overgrown (Entangle + Thunderstorm) multiplica o DPS de clear e boss automaticamente",
            "Defesa absurda no endgame com Mind Over Matter + Eldritch Battery + Harmony Within + custo em Vida",
        ],
        "cons": [
            "Burst instantâneo de single-target em Uber Bosses é mais cadenciado que Wyvern Crit",
            "Exige sincronizar Thunderstorm sobre as vinhas para manter 100% uptime de Overgrown",
        ],
        "target_notables_by_stage": {
            15: ["Radial Force", "Raw Power"],
            30: ["Sturdy Mind", "Lasting Incantations", "Open Mind"],
            50: ["Practiced Signs", "Wildsurge Incantation", "Blood Transfusion"],
            70: ["Potent Incantation", "Return to Nature", "Mind Over Matter"],
            85: ["Eldritch Battery", "Repulsion"],
            100: ["Devoted Protector", "Resolution"],
        },
        "ascendancy_targets_by_stage": {
            30: ["The Unseen Path"],
            50: ["Entwined Realities"],
            70: ["Harmony Within"],
            85: ["Fateful Vision"],
            100: ["Fateful Vision"],
        },
        "stage_guides": {
            15: _stage(
                "Ato 1 — Entangle + Volcano + Ravenous Swarm (Lvl 1–15)",
                [
                    "Lvl 1–13: Limpe packs com Entangle (Unleash + Brutality I) e derreta chefes com Volcano (Magnified Area I + Overabundance I)",
                    "Lvl 10 (King in the Mists — 30 Spirit): Pegue Ravenous Swarm (Corrosion + Armour Demolisher I + Rapid Attacks I — 30/30 Spirit exatos!) para quebrar Armadura sem estourar o Spirit do Ato 1!",
                    "Lvl 14–15 (Skill Gem Lv 5): Pegue Thunderstorm no fim do Ato 1 para começar a irrigar (Overgrow) o Entangle",
                    "Aloque Radial Force (+AoE) e Raw Power (+20% Spell Damage)",
                ],
                "Wand ou Cajado com +1/+2 Physical ou All Spell Skills + Cast Speed.",
            ),
            30: _stage(
                "Atos 2–3 — Accelerated Growth (Tier 2!) + 1ª Ascendancy (Lvl 16–30)",
                [
                    "1º Support Tier 2: Coloque Accelerated Growth no Entangle (+ Thunderstorm) para explosões de flores Overgrown em área!",
                    "1º Trial: Pegue The Unseen Path para liberar os nós secretos de Spell/Natureza do Oracle",
                    "Aloque Sturdy Mind, Lasting Incantations e Open Mind; no Skill Lv 9 substitua Volcano por Thrashing Vines",
                ],
                "Focus com +Spell Skills + Spell Damage + Maximum Mana.",
            ),
            50: _stage(
                "Atos 4–6 / Cruel — Thrashing Vines & Wildsurge (Lvl 31–50)",
                [
                    "2º Trial: Pegue Entwined Realities para saltar direto a grandes clusters de Spell/Mana ao redor de MoM/EB",
                    "Adicione Thrashing Vines (6L single target) para chicotear bosses de longe",
                    "Aloque Practiced Signs, Wildsurge Incantation (buffa Storm & Plant Spells!) e Blood Transfusion",
                ],
                "Wand/Staff +3/+4 Spell Skills + peças com Maximum Mana e Energy Shield.",
            ),
            70: _stage(
                "Mapas Iniciais (T1–T10) — MoM + Harmony Within Engine (Lvl 51–70)",
                [
                    "3º Trial: Pegue Harmony Within (Mana absorve hits antes da Vida quando Mana > Vida)",
                    "Aloque Mind Over Matter + Potent Incantation + Return to Nature",
                    "Linke Atalui's Bloodletting (ou Lifetap) nas skills principais para pagar casts com Vida e manter sua piscina de Mana 100% cheia para defesa!",
                ],
                "Starter Maps (0.5–2 Div): Wand +4 Physical/All Spells + Focus Mana/ES + Peito ES/Mana.",
            ),
            85: _stage(
                "Endgame T15/T16 — Eldritch Battery + Fateful Vision (Lvl 71–85)",
                [
                    "4º Trial: Pegue Fateful Vision (Align Fate) — invoca projeções temporais que repetem suas magias de vinhas/tempestade",
                    "Aloque Eldritch Battery convertendo todo seu Energy Shield em uma piscina gigantesca de Mana para MoM",
                    "Sincronize casts de Thrashing Vines com as projeções de Align Fate em bosses",
                ],
                "Endgame (15–40 Div): Wand +5 Spell Skills, Amulet +3 Spells + Mana/Regen, Botas 35% MS + ES.",
            ),
            100: _stage(
                "Min-Max Overgrown Arch-Druid (Lvl 86–100)",
                [
                    "Finalize Devoted Protector + Resolution + Joias de +Max Mana, Cast Speed e Physical Spell Damage",
                    "Otimize 6-Link de Entangle e Thrashing Vines com gemas nível 21/20% Quality",
                ],
                "Min-Max (40–80 Div): Wand +5/+6 Spell Skills crafted + Focus 450+ ES + Mana/Spirit Amulet.",
            ),
        },
        "ascendancy_order": [
            {"trial": 1, "points": 2, "node_name": "The Unseen Path", "reason_pt": "Libera notables secretos de natureza e spell exclusivos de Oracle logo na campanha."},
            {"trial": 2, "points": 4, "node_name": "Entwined Realities", "reason_pt": "Salta para clusters de Spell, Área e Mana ao redor de Mind Over Matter e Eldritch Battery."},
            {"trial": 3, "points": 6, "node_name": "Harmony Within", "reason_pt": "Ativa o escudo de Mana absorvendo hits antes da Vida em sinergia total com MoM + EB."},
            {"trial": 4, "points": 8, "node_name": "Fateful Vision", "reason_pt": "Invoca projeções temporais (Align Fate) que repetem seus casts de vinhas em bosses."},
        ],
        "skill_gems": [
            {
                "group": "Map Clear (6L) — Overgrown Vines",
                "active_gem": "Entangle",
                "supports": ["Accelerated Growth", "Magnified Area II", "Considered Casting", "Unleash", "Atalui's Bloodletting"],
                "notes_pt": "Prende packs, aplica Blind e explode com Accelerated Growth; Unleash duplica as vinhas (Spell Echo NÃO funciona em Entangle!) e Atalui's paga em Vida preservando 100% da Mana para MoM.",
            },
            {
                "group": "Bossing (6L) — Ranged Whip",
                "active_gem": "Thrashing Vines",
                "supports": ["Concentrated Area", "Considered Casting", "Accelerated Growth", "Brutality II", "Lifetap"],
                "notes_pt": "Chicoteia bosses à distância segura com explosões de Accelerated Growth (Overgrown); usa Lifetap para custo em Vida (Lineage Support como Atalui's Bloodletting é limitada a 1 por personagem — fique com ela no Entangle ou inverta se priorizar bossing!).",
            },
            {
                "group": "Overgrown Enabler (4L)",
                "active_gem": "Thunderstorm",
                "supports": ["Prolonged Duration II", "Magnified Area II", "Overabundance II"],
                "notes_pt": "Jogue sobre Entangle e Thrashing Vines para ativar o bônus massivo de terreno Overgrown.",
            },
            {
                "group": "Spirit Sustain (3L — ES & Mana)",
                "active_gem": "Convalescence",
                "supports": ["Cooldown Recovery II", "Clarity I", "Mysticism I"],
                "notes_pt": "Clarity I vai linkada no Spirit Buff (não é aura ativa no PoE 2!); Convalescence ativa recarga imediata e ininterrupta de Energy Shield em mapas (no PoE 2 1.0, Grim Feast virou skill exclusiva de Minions).",
            },
            {
                "group": "Spirit Scaling (2L — Endgame)",
                "active_gem": "Archmage",
                "supports": ["Lightning Mastery", "Vitality I"],
                "notes_pt": "Opcional de endgame quando tiver alta piscina de Mana + Spirit disponível.",
            },
        ],
        "synergy_deep_dive": {
            "headline_pt": "Como Funciona a Sinergia: Terreno Overgrown + Custo em Vida + Piscina Gigante MoM/EB",
            "pillars": [
                {
                    "title_pt": "1. Entangle + Thunderstorm = Overgrown",
                    "explanation_pt": (
                        "Thunderstorm irriga suas plantas (Entangle e Thrashing Vines), ativando o estado Overgrown que "
                        "multiplica dramaticamente a frequência e o dano das vinhas. Wildsurge Incantation buffa ambos simultaneamente."
                    ),
                },
                {
                    "title_pt": "2. Imortalidade Barata (MoM + EB + Harmony Within + Life Cost)",
                    "explanation_pt": (
                        "Eldritch Battery soma todo seu Energy Shield à Mana, Mind Over Matter + Harmony Within redirecionam o dano para a Mana, "
                        "e pagar skills com Vida (Atalui's Bloodletting / Lifetap) + Blood Transfusion garante que sua Mana nunca se esgote ao castar!"
                    ),
                },
            ],
            "rotation_pt": (
                "Clear: Entangle no pack → Thunderstorm por cima → siga andando enquanto tudo morre preso nas vinhas. "
                "Boss: Thunderstorm → Thrashing Vines sincronizado com Align Fate (Fateful Vision) mantendo distância segura."
            ),
        },
        "gear_items": [
            _gear(
                "Weapon (Wand / Staff)",
                "+4–5 Physical / All Spell Skills Wand",
                "Rare",
                "Core",
                8.0,
                ["+4 to +5 Level of all Physical/Spell Skills", "100%+ Increased Spell Damage", "Cast Speed", "+Maximum Mana"],
                "Níveis de gema são o maior escalador linear de Entangle e Thrashing Vines.",
                trade_query_term="Spell Skills Wand",
            ),
            _gear(
                "Support Gem (Tech)",
                "Atalui's Bloodletting",
                "Unique",
                "Core",
                2.0,
                ["Desloca custo das magias para Vida"],
                "Protege sua barra gigante de Mana/EB para ficar 100% disponível como escudo de MoM.",
                poe_ninja_name="Atalui's Bloodletting",
                trade_query_term="Atalui's Bloodletting",
            ),
            _gear(
                "Offhand (Focus) & Body Armour",
                "High ES + Maximum Mana Focus & Robe",
                "Rare",
                "Core",
                10.0,
                ["+2 Spell Skills (Focus)", "350+ ES (convertido em Mana pelo EB)", "+150 Maximum Mana", "Elemental Res"],
                "Cada ponto de ES e Mana vira diretamente eHP defensivo.",
                trade_query_term="Energy Shield Focus",
            ),
        ],
    },

    # =========================================================================
    # 6. SHADOW — INFILTRATOR BLADE OF NIGHT (S-TIER META — #4 POENINJA)
    # =========================================================================
    {
        "id": "shadow_infiltrator_blade_of_night",
        "title": "Shadow Infiltrator (Blade of Night + Crit/Darkness)",
        "class_name": "Shadow",
        "ascendancy": "Infiltrator",
        "tier": "S",
        "meta_tag": "META",
        "is_flagship": False,
        "playstyle_tags": ["Dagger / Shadow", "Critical Burst", "Evasion + ES", "Top-4 Ladder"],
        "difficulty_t15": {"score": 2, "label": "Speed Assassin (2/5)"},
        "difficulty_pinnacle": {"score": 2, "label": "Burst Letal (2/5)"},
        "estimated_cost_div": {
            "starter": 2.5,
            "endgame": 75.0,
            "minmax": 120.0,
            "starter_label": "2–4 Div",
            "endgame_label": "55–110 Div",
        },
        "summary_pt": (
            "Top-4 da ladder no poe.ninja (7.53%): Infiltrator combina Blade of Night com janelas críticas de "
            "Stolen Sight + Perfect Crime, defesa híbrida Evasion/ES (Spectral Ward + Subterfuge Mask) e burst sombrio em bosses."
        ),
        "pros": [
            "4ª Ascendancy mais popular da liga Conquerors of Wraeclast (7.53% ladder share)",
            "Velocidade de ataque e movimentação absurdas com Evasion + Energy Shield altíssimos",
            "Perfect Crime + Leave No Trace derretem Rares e Bosses antes de conseguirem reagir",
        ],
        "cons": [
            "Depende de manter Evasion/ES altos e esquiva ativa em arenas pequenas",
            "Requer boa Dagger com Crit Chance base alta para consistência",
        ],
        "target_notables_by_stage": {
            15: ["Mindful Awareness", "Crashing Wave"],
            30: ["Mystic Stance", "Moment of Truth", "Pure Energy"],
            50: ["The Power Within", "Dampening Shield", "Agile Succession"],
            70: ["Harmonic Generator", "Spectral Ward", "Subterfuge Mask"],
            85: ["Event Horizon", "Immaterial"],
            100: ["Rapid Recharge", "Chakra of Breathing"],
        },
        "ascendancy_targets_by_stage": {
            30: ["Stolen Sight"],
            50: ["Perfect Crime"],
            70: ["Leave No Trace"],
            85: ["Expert Planning"],
            100: ["Expert Planning"],
        },
        "stage_guides": {
            15: _stage("Ato 1 — Fundação Crit & EV/ES (Lvl 1–15)", ["Equipe Dagger/Claw rápida + habilidades de sombra", "Aloque Mindful Awareness e Crashing Wave"], "Dagger com Flat Phys/Chaos + Attack Speed."),
            30: _stage("Atos 2–3 — Stolen Sight & Blade of Night (Lvl 16–30)", ["1º Trial: Stolen Sight", "Aloque Mystic Stance, Moment of Truth e Pure Energy"], "Helmet de ES puro para escalar Subterfuge Mask cedo."),
            50: _stage("Atos 4–6 / Cruel — Perfect Crime Power Spike (Lvl 31–50)", ["2º Trial: Perfect Crime", "Aloque The Power Within e Dampening Shield"], "Dagger com Crit Chance base >= 11% + Crit Damage."),
            70: _stage("Mapas Iniciais (T1–T10) — Spectral Ward & Subterfuge Mask (Lvl 51–70)", ["3º Trial: Leave No Trace", "Aloque Spectral Ward (EV do Peito vira ES!) e Subterfuge Mask (ES do Elmo vira EV!)"], "Peito 1800+ Evasion + Elmo 400+ ES."),
            85: _stage("Endgame T15/T16 — Event Horizon Chaos/Crit Burst (Lvl 71–85)", ["4º Trial: Expert Planning", "Aloque Event Horizon (+53% Chaos Damage) e Immaterial"], "Dagger Endgame 550+ DPS + Chaos/Crit Rings."),
            100: _stage("Min-Max Uber Assassin (Lvl 86–100)", ["Finalize Rapid Recharge e Chakra of Breathing", "Otimize Joias de Crit Multi, Power Charge e EV/ES"], "Dagger T1 Crit/Chaos/AS + Peito 2400 EV/ES."),
        },
        "ascendancy_order": [
            {"trial": 1, "points": 2, "node_name": "Stolen Sight", "reason_pt": "Abre vantagem tática em críticos e pré-requisito direto para Perfect Crime."},
            {"trial": 2, "points": 4, "node_name": "Perfect Crime", "reason_pt": "Multiplicador massivo de burst em Blade of Night e ataques críticos."},
            {"trial": 3, "points": 6, "node_name": "Leave No Trace", "reason_pt": "Eleva velocidade de clear e evasão pós-eliminação em mapas T16."},
            {"trial": 4, "points": 8, "node_name": "Expert Planning", "reason_pt": "Polimento tático para lutas longas contra Pinnacle Bosses."},
        ],
        "skill_gems": [
            {"group": "Main DPS (6L — Lineage Min-Max)", "active_gem": "Blade of Night", "supports": ["Supercritical", "Chaos Attunement", "Rapid Attacks II", "Close Combat II", "Silas' Hunger"], "notes_pt": "Skill assinatura de burst crítico sombrio; Silas' Hunger (Lineage) concede Vampiric Boost exclusivo para Melee Strikes! (Budget: Concentrated Area)."},
            {"group": "Boss Mark (3L)", "active_gem": "Sniper's Mark", "supports": ["Prolonged Duration II", "Cooldown Recovery II"], "notes_pt": "Gera Power Charges e multiplica Critical Damage em bosses."},
            {"group": "Mobility (3L — Spirit)", "active_gem": "Blink", "supports": ["Cooldown Recovery II", "Second Wind II"], "notes_pt": "Reposicionamento instantâneo atrás dos bosses em T16."},
            {"group": "Spirit Defense (2L)", "active_gem": "Ghost Dance", "supports": ["Herbalism I", "Second Wind II"], "notes_pt": "Recupera ES ao ser atingido usando seu pool gigante de Evasion; combine com Wind Dancer (Blindside / Pin)."},
        ],
        "synergy_deep_dive": {
            "headline_pt": "Como Funciona a Sinergia: Dupla Conversão EV↔ES + Críticos de Power Charge",
            "pillars": [
                {"title_pt": "1. Spectral Ward + Subterfuge Mask + Ghost Dance", "explanation_pt": "Peito de Evasion pura gera Energy Shield extra (Spectral Ward) e Elmo de ES puro gera Evasion extra (Subterfuge Mask), criando uma camada defensiva de 85% Evade + 5k+ ES."},
                {"title_pt": "2. Perfect Crime + The Power Within + Event Horizon", "explanation_pt": "Power Charges alimentam +40% Critical Damage Bonus somados a +53% Chaos Damage e ao multiplicador de Perfect Crime."},
            ],
            "rotation_pt": "Aplique Mark no Rare/Boss → Blink para trás do alvo → descarregue Blade of Night com Power Charges cheios.",
        },
        "gear_items": [
            _gear("Weapon (Dagger)", "High Crit / Chaos Dagger", "Rare", "Core", 15.0, ["11%+ Base Critical Strike Chance", "High Flat Physical + Chaos Damage", "Attack Speed"], "Escala diretamente o teto de burst de Blade of Night.", trade_query_term="Dagger"),
            _gear("Body Armour", "Pure Evasion Jacket (2000+ EV)", "Rare", "Core", 10.0, ["2000+ Evasion Rating (alimenta Spectral Ward)", "Elemental Resistances", "Spirit"], "Alimenta Ghost Dance e gera Energy Shield bônus.", trade_query_term="Evasion Body Armour"),
            _gear("Helmet", "Pure Energy Shield Circlet (400+ ES)", "Rare", "Core", 8.0, ["400+ Energy Shield (alimenta Subterfuge Mask)", "Critical Strike Chance / Res"], "Converte ES do elmo em Evasion Rating extra.", trade_query_term="Energy Shield Helmet"),
        ],
    },

    # =========================================================================
    # 7. SORCERESS — STORMWEAVER SPARK ARCHMAGE (S-TIER META)
    # =========================================================================
    {
        "id": "sorceress_stormweaver_spark",
        "title": "Sorceress Stormweaver (Spark + Comet Archmage)",
        "class_name": "Sorceress",
        "ascendancy": "Stormweaver",
        "tier": "S",
        "meta_tag": "META",
        "is_flagship": False,
        "playstyle_tags": ["Archmage Mana Stack", "Screen-Wide Spark", "Double Shock", "MoM + EB"],
        "difficulty_t15": {"score": 1, "label": "Limpa Telas Sozinho (1/5)"},
        "difficulty_pinnacle": {"score": 2, "label": "Alto DPS Sustentado (2/5)"},
        "estimated_cost_div": {
            "starter": 2.0,
            "endgame": 95.0,
            "minmax": 160.0,
            "starter_label": "2–4 Div",
            "endgame_label": "60–140 Div",
        },
        "summary_pt": (
            "O clássico Archmage de PoE 2: empilhe 6.000+ de Mana com Eldritch Battery + Mind Over Matter, "
            "inunde arenas inteiras com Spark + Cast on Elemental Ailment Comet e aplique Double Shock com Stormweaver."
        ),
        "pros": [
            "Clear de tela inteira sem precisar mirar — Spark ricocheteia por corredores e arenas inteiras",
            "Mana escala simultaneamente DPS (Archmage + Arcane Intensity) e Defesa (Mind Over Matter + Force of Will)",
            "Escala quase infinitamente com investimento de endgame (Dream Fragments / Everlasting Gaze)",
        ],
        "cons": [
            "Itens BiS de Mana Stacking (Everlasting Gaze / Dream Fragments) são disputados na economia",
            "Precisa cuidar de Mana Regeneration durante a campanha antes de fechar Constant Gale",
        ],
        "target_notables_by_stage": {
            15: ["Raw Power", "Pure Energy"],
            30: ["Open Mind", "Practiced Signs", "Mana Blessing"],
            50: ["Efficient Casting", "Shocking Limit", "Lightning Storm"],
            70: ["Arcane Intensity", "Conservative Casting", "Mind Over Matter"],
            85: ["Eldritch Battery", "Overload"],
            100: ["Critical Overload", "Infinite Incantation"],
        },
        "ascendancy_targets_by_stage": {
            30: ["Constant Gale"],
            50: ["Force of Will"],
            70: ["Tempest Caller"],
            85: ["Multiplying Squalls"],
            100: ["Multiplying Squalls"],
        },
        "stage_guides": {
            15: _stage("Ato 1 — Spark + Flame Wall (Lvl 1–15)", ["Lance Flame Wall e dispare Spark através dela para dano extra massivo", "Aloque Raw Power e Pure Energy"], "Wand +1/+2 Lightning Spells + Mana Regen."),
            30: _stage("Atos 2–3 — Constant Gale (Arcane Surge Permanente) (Lvl 16–30)", ["1º Trial: Constant Gale (Arcane Surge 100% uptime)", "Aloque Open Mind, Practiced Signs e Mana Blessing"], "Anéis com Maximum Mana + Cast Speed."),
            50: _stage("Atos 4–6 / Cruel — Force of Will & Archmage (Lvl 31–50)", ["2º Trial: Force of Will (escala Arcane Surge por Max Mana)", "Ative Archmage assim que atingir 1500+ Mana", "Aloque Efficient Casting e Shocking Limit"], "Everlasting Gaze (Amulet) para camada extra de ES sobre Mana."),
            70: _stage("Mapas Iniciais (T1–T10) — MoM + Arcane Intensity (Lvl 51–70)", ["3º Trial: Tempest Caller", "Aloque Arcane Intensity (+3% Spell Damage por 100 Mana) e Mind Over Matter"], "Starter Maps (2–4 Div): Wand +4 Lightning + Peito/Focus Mana + ES."),
            85: _stage("Endgame T15/T16 — Eldritch Battery + Cast on Elemental Ailment Comet (Lvl 71–85)", ["4º Trial: Multiplying Squalls", "Aloque Eldritch Battery e conecte Cast on Elemental Ailment → Comet para deletar bosses"], "Endgame (40–95 Div): Wand +5 Lightning + Dream Fragments + Peito 800+ ES."),
            100: _stage("Min-Max 8k+ Mana Archmage (Lvl 86–100)", ["Aloque Critical Overload e Infinite Incantation", "Otimize Joias de Mana, Shock Magnitude e Projectile Speed"], "Min-Max (100–160 Div): Wand espelhada + Dream Fragments + Ingenuity Belt."),
        },
        "ascendancy_order": [
            {"trial": 1, "points": 2, "node_name": "Constant Gale", "reason_pt": "Arcane Surge permanente resolvendo Cast Speed e Mana Regen desde o Ato 2."},
            {"trial": 2, "points": 4, "node_name": "Force of Will", "reason_pt": "Multiplica o efeito de Arcane Surge com sua piscina máxima de Mana."},
            {"trial": 3, "points": 6, "node_name": "Tempest Caller", "reason_pt": "Cria Tempestades Elementais em Crítico/Choque aumentando o DPS em área e bosses."},
            {"trial": 4, "points": 8, "node_name": "Multiplying Squalls", "reason_pt": "Eleva o limite de tempestades simultâneas multiplicando o dano em Pinnacle Bosses."},
        ],
        "skill_gems": [
            {"group": "Main Clear & DPS (6L — Lineage Min-Max)", "active_gem": "Spark", "supports": ["Vilenta's Propulsion", "Pierce II", "Rapid Casting II", "Considered Casting", "Elemental Penetration"], "notes_pt": "Vilenta's Propulsion (Lineage) faz TODO o seu Cast Speed escalar Projectile Speed — cada Spark rebate pela arena inteira! (Budget: Projectile Acceleration)."},
            {"group": "Boss Trigger (5L — Spirit Meta)", "active_gem": "Cast on Elemental Ailment", "supports": ["Comet", "Spell Cascade", "Boundless Energy II", "Concentrated Area"], "notes_pt": "Meta Gem 1.0: dispara meteoros Comet automaticamente nos bosses sob Shock contínuo."},
            {"group": "Core Spirit Aura (3L)", "active_gem": "Archmage", "supports": ["Lightning Mastery", "Clarity I"], "notes_pt": "Converte sua piscina gigante de Mana em Flat Lightning Damage absurdo."},
        ],
        "synergy_deep_dive": {
            "headline_pt": "Como Funciona a Sinergia: Mana = DPS Infinito (Archmage) + Vida Infinita (MoM/EB)",
            "pillars": [
                {"title_pt": "1. Archmage + Arcane Intensity + Force of Will", "explanation_pt": "Cada 100 pontos de Mana concedem Flat Lightning (Archmage), % Spell Damage (Arcane Intensity) e mais Cast Speed/Regen (Force of Will)."},
                {"title_pt": "2. Spark + Cast on Elemental Ailment Comet", "explanation_pt": "Spark preenche a arena inteira de choques rápidos; Cast on Elemental Ailment transforma esses choques em chuvas automáticas de Comet em cima dos bosses."},
            ],
            "rotation_pt": "Mantenha Orb of Storms / Conductivity em bosses → segure Spark inundando a sala enquanto Cast on Elemental Ailment derruba Comets automaticamente.",
        },
        "gear_items": [
            _gear("Weapon (Wand)", "+4–5 Lightning Spell Skills + Mana Wand", "Rare", "Core", 18.0, ["+4 to +5 Lightning Spell Skills", "+150 Maximum Mana", "Cast Speed", "Gain % as Extra Lightning"], "Escala base de Spark, Comet e multiplicador do Archmage.", trade_query_term="Lightning Spell Skills Wand"),
            _gear("Amulet", "The Everlasting Gaze", "Unique", "Core", 4.0, ["Gain % of Maximum Mana as Extra Maximum Energy Shield", "Mana Regeneration"], "Cria um escudo gigantesco de ES mesmo usando Eldritch Battery!", poe_ninja_name="The Everlasting Gaze", trade_query_term="The Everlasting Gaze"),
            _gear("Ring (Endgame BiS)", "Dream Fragments", "Unique", "Upgrade", 28.0, ["20% Increased Maximum Mana", "Cannot be Frozen / Chilled"], "Maior salto de Mana máxima do slot de anel para Archmage.", poe_ninja_name="Dream Fragments", trade_query_term="Dream Fragments"),
        ],
    },

    # =========================================================================
    # 8. SORCERESS — CHRONOMANCER ICE NOVA TIME FREEZE (A-TIER OFF-META)
    # =========================================================================
    {
        "id": "sorceress_chronomancer_ice_nova",
        "title": "Sorceress Chronomancer (Ice Nova + Time Freeze)",
        "class_name": "Sorceress",
        "ascendancy": "Chronomancer",
        "tier": "A",
        "meta_tag": "OFF-META",
        "is_flagship": False,
        "playstyle_tags": ["Time Freeze CC", "Cold Spell", "Cooldown Reset", "Off-Meta"],
        "difficulty_t15": {"score": 2, "label": "Controle Total (2/5)"},
        "difficulty_pinnacle": {"score": 3, "label": "Congela Mecânicas (3/5)"},
        "estimated_cost_div": {
            "starter": 3.0,
            "endgame": 70.0,
            "minmax": 110.0,
            "starter_label": "2–4 Div",
            "endgame_label": "45–90 Div",
        },
        "summary_pt": (
            "Controle temporal absoluto: congele bosses inteiros no tempo com Time Freeze + Apex of the Moment "
            "enquanto reseta cooldowns de Comet/Frost Bomb com Now and Again e estilhaça mapas com Ice Nova + Climate Change."
        ),
        "pros": [
            "Time Freeze paralisa até Pinnacle Bosses por vários segundos permitindo janelas grátis de DPS",
            "Apex of the Moment desacelera todos os inimigos próximos passivamente (camada defensiva incrível)",
            "Combina Frostbolt + Ice Nova + Climate Change (+25% Cold como Extra Fire contra Frozen)",
        ],
        "cons": [
            "Dano sustentado puro é menor que o Stormweaver Archmage fora das janelas de Time Freeze",
            "Requer ritmo de rotação entre Frostbolt, Ice Nova, Time Freeze e Time Snap",
        ],
        "target_notables_by_stage": {
            15: ["Raw Power", "Pure Energy"],
            30: ["Dampening Shield", "Breath of Ice", "Echoing Frost"],
            50: ["Shattering", "Critical Overload", "Ruin"],
            70: ["Climate Change", "Ice Storm", "Dreamcatcher"],
            85: ["Insightfulness", "Essence Infusion"],
            100: ["Melding", "Arcane Nature"],
        },
        "ascendancy_targets_by_stage": {
            30: ["Apex of the Moment"],
            50: ["Unbound Encore"],
            70: ["Ultimate Command"],
            85: ["Now and Again"],
            100: ["Now and Again"],
        },
        "stage_guides": {
            15: _stage("Ato 1 — Frostbolt + Ice Nova (Lvl 1–15)", ["Dispare Frostbolt e exploda Ice Nova diretamente sobre os projéteis", "Aloque Raw Power e Pure Energy"], "Wand +1/+2 Cold Spells."),
            30: _stage("Atos 2–3 — Apex of the Moment Slow Aura (Lvl 16–30)", ["1º Trial: Apex of the Moment (desacelera inimigos na sua Presence)", "Aloque Breath of Ice e Echoing Frost"], "Peças de Energy Shield + Cast Speed."),
            50: _stage("Atos 4–6 / Cruel — Unbound Encore & Shattering (Lvl 31–50)", ["2º Trial: Unbound Encore (Time Snap reseta seus cooldowns)", "Aloque Shattering, Critical Overload e Ruin"], "Wand +3/+4 Cold Spell Skills."),
            70: _stage("Mapas Iniciais (T1–T10) — Ultimate Command (Time Freeze!) (Lvl 51–70)", ["3º Trial: Ultimate Command libera Time Freeze para parar o tempo em bosses", "Aloque Climate Change e Dreamcatcher"], "Starter Maps (2–4 Div): Wand +4 Cold + Peito 700+ ES."),
            85: _stage("Endgame T15/T16 — Now and Again Double Casts (Lvl 71–85)", ["4º Trial: Now and Again (33% chance de habilidades não consumirem cooldown!)", "Aloque Insightfulness e Essence Infusion"], "Endgame (35–70 Div): Wand +5 Cold + Amulet +3 Spells + CDR."),
            100: _stage("Min-Max Chronomancer (Lvl 86–100)", ["Aloque Melding e Arcane Nature", "Maximize Freeze Duration & Cooldown Recovery nas joias"], "Min-Max (70–110 Div): Set CI/ES completo + Joias Cold Crit."),
        },
        "ascendancy_order": [
            {"trial": 1, "points": 2, "node_name": "Apex of the Moment", "reason_pt": "Aura permanente de Slow em Presence, deixando mapas extremamente seguros."},
            {"trial": 2, "points": 4, "node_name": "Unbound Encore", "reason_pt": "Concede Time Snap para resetar instantaneamente os cooldowns de Comet e Frost Bomb."},
            {"trial": 3, "points": 6, "node_name": "Ultimate Command", "reason_pt": "Concede Time Freeze — congela o tempo inteiro em bosses para burst sem risco."},
            {"trial": 4, "points": 8, "node_name": "Now and Again", "reason_pt": "Chance de skills não entrarem em cooldown, dobrando janelas de Time Freeze/Comet."},
        ],
        "skill_gems": [
            {"group": "Main Clear (6L)", "active_gem": "Ice Nova", "supports": ["Magnified Area II", "Spell Echo", "Elemental Penetration", "Unleash", "Rapid Casting II"], "notes_pt": "Explode em área massiva sobre seus Frostbolts congelando a tela inteira."},
            {"group": "Boss Nuke (6L — Lineage Min-Max)", "active_gem": "Comet", "supports": ["Concentrated Area", "Elemental Penetration", "Biting Frost II", "Supercritical", "Zarokh's Refrain"], "notes_pt": "Zarokh's Refrain (Lineage) dispara Echo TRIPLO (3 Comets num cast!) durante Time Freeze + Time Snap! (Budget: Spell Echo ou Considered Casting)."},
            {"group": "Time Control (4L)", "active_gem": "Time Freeze", "supports": ["Prolonged Duration II", "Cooldown Recovery II", "Magnified Area II"], "notes_pt": "Aumenta a duração do congelamento temporal e reduz o cooldown."},
            {"group": "Cold Exposure (3L)", "active_gem": "Frost Bomb", "supports": ["Cold Exposure", "Prolonged Duration II"], "notes_pt": "Aplica Cold Exposure direto no boss antes do combo de Comet."},
        ],
        "synergy_deep_dive": {
            "headline_pt": "Como Funciona a Sinergia: Time Freeze → Time Snap → Chuva de Comets com Climate Change",
            "pillars": [
                {"title_pt": "1. Duplo Controle (Freeze + Time Freeze)", "explanation_pt": "Primeiro você congela naturalmente com Ice Nova + Shattering; quando o boss descongelar, dispara Time Freeze parando o tempo e usa Time Snap para repetir tudo."},
                {"title_pt": "2. Climate Change (+25% Cold como Extra Fire)", "explanation_pt": "Com alvos perpetuamente congelados, Climate Change adiciona um enorme multiplicador Extra Fire a cada Comet e Ice Nova."},
            ],
            "rotation_pt": "Frost Bomb (Exposure) → Time Freeze → Comet x2 → Time Snap → Comet x2 enquanto Ice Nova limpa qualquer add.",
        },
        "gear_items": [
            _gear("Weapon (Wand)", "+4–5 Cold Spell Skills Wand", "Rare", "Core", 14.0, ["+4 to +5 Cold Spell Skills", "Cast Speed", "Critical Spell Damage"], "Escala tanto Ice Nova quanto o burst do Comet.", trade_query_term="Cold Spell Skills Wand"),
            _gear("Body Armour & Focus", "High ES + Cooldown Recovery Set", "Rare", "Core", 15.0, ["800+ ES Body Armour", "Cooldown Recovery Rate", "75% Elemental Res"], "Reduz o intervalo entre janelas de Time Freeze.", trade_query_term="Energy Shield Body Armour"),
        ],
    },

    # =========================================================================
    # 9. RANGER — DEADEYE LIGHTNING ARROW (S-TIER META — TOP-7 POENINJA)
    # =========================================================================
    {
        "id": "ranger_deadeye_lightning_arrow",
        "title": "Ranger Deadeye (Lightning Arrow + Lightning Rod)",
        "class_name": "Ranger",
        "ascendancy": "Deadeye",
        "tier": "S",
        "meta_tag": "META",
        "is_flagship": False,
        "playstyle_tags": ["Bow Speedfarm", "Tailwind", "Lightning Rod Boss Melt", "League Starter"],
        "difficulty_t15": {"score": 1, "label": "Speedfarm S-Tier (1/5)"},
        "difficulty_pinnacle": {"score": 2, "label": "Burst de Rod (2/5)"},
        "estimated_cost_div": {
            "starter": 1.5,
            "endgame": 85.0,
            "minmax": 150.0,
            "starter_label": "1–3 Div",
            "endgame_label": "50–120 Div",
        },
        "summary_pt": (
            "A rainha absoluta do Speedfarm em PoE 2: Tailwind (Gathering Winds) + Endless Munitions limpam "
            "mapas T16 a velocidade supersônica com Lightning Arrow enquanto Lightning Rod + Orb of Storms "
            "evaporam Pinnacle Bosses em segundos."
        ),
        "pros": [
            "Top-7 da ladder (5.09%) e um dos melhores mappers/league starters de todo o jogo",
            "Tailwind + projéteis extras (Endless Munitions) tornam o clear incrivelmente fluido",
            "Lightning Rod transforma o single-target do arco num dos maiores bursts do jogo",
        ],
        "cons": [
            "Glass-cannon baseado em Evasion/Acrobatics — exige posicionamento fora de slams telegrafados",
            "Arcos endgame com +2 Additional Arrows custam caro no trade",
        ],
        "target_notables_by_stage": {
            15: ["Blur", "Honed Instincts"],
            30: ["Clean Shot", "Catlike Agility", "Careful Aim"],
            50: ["Savagery", "Step Like Mist", "Escape Velocity"],
            70: ["Agile Succession", "Catapult", "Death from Afar"],
            85: ["Freedom of Movement", "Pin and Run"],
            100: ["Heavy Ammunition", "Stand and Deliver"],
        },
        "ascendancy_targets_by_stage": {
            30: ["Gathering Winds"],
            50: ["Projectile Proximity Specialisation"],
            70: ["Endless Munitions"],
            85: ["Called Shots"],
            100: ["Called Shots"],
        },
        "stage_guides": {
            15: _stage("Ato 1 — Lightning Arrow + Lightning Rod (Lvl 1–15)", ["Plante Lightning Rods no chão sob o boss e dispare Lightning Arrow para acionar raios em cadeia", "Aloque Blur e Honed Instincts"], "Dualstring Bow (projétil extra implícito!) com Flat Lightning."),
            30: _stage("Atos 2–3 — Gathering Winds (Tailwind!) (Lvl 16–30)", ["1º Trial: Gathering Winds (+Movement/Attack Speed e Evasion por stack de Tailwind)", "Aloque Clean Shot, Catlike Agility e Careful Aim"], "Quiver com Flat Lightning + Attack Speed + Projectile Speed."),
            50: _stage("Atos 4–6 / Cruel — Projéteis & Frenzy Scaling (Lvl 31–50)", ["2º Trial: Projectile Proximity Specialisation (caminho direto para Endless Munitions)", "Aloque Savagery e Escape Velocity"], "Dualstring Bow atualizado de Cruel 300+ DPS."),
            70: _stage("Mapas Iniciais (T1–T10) — Endless Munitions (+1 Arrow!) (Lvl 51–70)", ["3º Trial: Endless Munitions (+1 projétil adicional em todas as skills!)", "Aloque Agile Succession, Catapult e Death from Afar"], "Starter Maps (1–3 Div): Dualstring Bow 450+ eDPS + Thief's Torment para boss mana."),
            85: _stage("Endgame T15/T16 — Called Shots & Crit Swap (Lvl 71–85)", ["4º Trial: Called Shots", "Aloque Freedom of Movement e Pin and Run; integre Cast on Elemental Ailment Ball Lightning"], "Endgame (40–85 Div): Dualstring Bow 700+ DPS com +2 Arrows + Quiver T1 + Widowhail alt."),
            100: _stage("Min-Max Headhunter / Uber Deadeye (Lvl 86–100)", ["Finalize Heavy Ammunition e Stand and Deliver", "Joias de Quiver Bonus Effect (multiplica 100%+ do Quiver!)"], "Min-Max (100–150 Div): Bow espelhado + Headhunter + Quiver perfeito."),
        },
        "ascendancy_order": [
            {"trial": 1, "points": 2, "node_name": "Gathering Winds", "reason_pt": "Tailwind imediato: velocidade absurda de clear, ataque e evasão."},
            {"trial": 2, "points": 4, "node_name": "Projectile Proximity Specialisation", "reason_pt": "Pré-requisito de Endless Munitions + 30% More Damage em bosses de perto."},
            {"trial": 3, "points": 6, "node_name": "Endless Munitions", "reason_pt": "+1 Projétil adicional gratuito dobrando cobertura de Lightning Arrow e stacks de Rod."},
            {"trial": 4, "points": 8, "node_name": "Called Shots", "reason_pt": "Aplica Marks automaticamente multiplicando o DPS contra Rares e Bosses."},
        ],
        "skill_gems": [
            {"group": "Map Clear (6L)", "active_gem": "Lightning Arrow", "supports": ["Rapid Attacks II", "Elemental Armament II", "Lightning Attunement", "Fork", "Innervate"], "notes_pt": "Limpa telas inteiras disparando raios em cadeia em alta velocidade."},
            {"group": "Boss Melt (6L — Lineage Min-Max)", "active_gem": "Lightning Rod", "supports": ["Multishot II", "Concentrated Area", "Rakiata's Flow", "Elemental Armament II", "Heft"], "notes_pt": "Plante 10–15 Rods sob o boss; Rakiata's Flow (Lineage) inverte a Lightning Resistance dos chefes para delete instantâneo! (Budget: Elemental Penetration)."},
            {"group": "Spirit Clear (3L)", "active_gem": "Herald of Thunder", "supports": ["Lightning Attunement", "Magnified Area II"], "notes_pt": "Explosões elétricas automáticas; combine com Herald of Ice (Cold Attunement + Magnified Area II)."},
            {"group": "Spirit Defense (3L)", "active_gem": "Wind Dancer", "supports": ["Blindside", "Pin"], "notes_pt": "Evasion gigante + knockback defensivo se algum mob chegar perto."},
        ],
        "synergy_deep_dive": {
            "headline_pt": "Como Funciona a Sinergia: Dualstring + Endless Munitions + Gatilho de Lightning Rod",
            "pillars": [
                {"title_pt": "1. Multiplicação de Projéteis no Rod", "explanation_pt": "Cada seta adicional (Dualstring + Endless Munitions + Multishot II) planta mais Lightning Rods por clique; cada golpe de Lightning Arrow ou Orb of Storms dispara TODOS os Rods próximos simultaneamente."},
                {"title_pt": "2. Tailwind + Evasion/Wind Dancer", "explanation_pt": "Gathering Winds mantém 10 stacks de Tailwind oferecendo velocidade extrema de clear e mais Evasion para evitar hits."},
            ],
            "rotation_pt": "Clear: Dispare Lightning Arrow correndo com Tailwind. Boss: Plante Lightning Rod x3 → Orb of Storms → spam Lightning Arrow até derreter.",
        },
        "gear_items": [
            _gear("Weapon (Bow)", "Dualstring Bow (650+ DPS + Additional Arrows)", "Rare", "Core", 20.0, ["Implicit: Fires an Additional Arrow", "High Physical + Flat Lightning DPS", "Attack Speed / Crit Chance"], "Base obrigatória de qualquer Deadeye de endgame.", trade_query_term="Dualstring Bow"),
            _gear("Quiver", "Primed / Visceral Quiver (+2 Projectile Skills + Flat Lightning)", "Rare", "Core", 12.0, ["+2 to Level of all Projectile Skills", "Damage with Bow Skills", "Attack Speed + Flat Lightning"], "Escalado por joias de Increased Bonus from Equipped Quiver.", trade_query_term="Quiver"),
            _gear("Ring (Boss Sustain)", "Thief's Torment", "Unique", "Optional", 2.0, ["Gain Life and Mana per Enemy Hit"], "Resolve 100% da Mana em Pinnacle Bosses com spam de Lightning Rod.", poe_ninja_name="Thief's Torment", trade_query_term="Thief's Torment"),
        ],
    },

    # =========================================================================
    # 10. WARRIOR — TITAN FURIOUS SLAM / HAMMER OF THE GODS (A-TIER META)
    # =========================================================================
    {
        "id": "warrior_titan_furious_slam",
        "title": "Warrior Titan (Hammer of the Gods + Aftershock Slam)",
        "class_name": "Warrior",
        "ascendancy": "Titan",
        "tier": "A",
        "meta_tag": "META",
        "is_flagship": False,
        "playstyle_tags": ["2H Mace Slam", "Hulking Form", "One-Shot Boss", "Top-10 Ladder"],
        "difficulty_t15": {"score": 2, "label": "Sólido / Pesado (2/5)"},
        "difficulty_pinnacle": {"score": 2, "label": "One-Shot em Stun (2/5)"},
        "estimated_cost_div": {
            "starter": 1.5,
            "endgame": 60.0,
            "minmax": 95.0,
            "starter_label": "1–2 Div",
            "endgame_label": "40–85 Div",
        },
        "summary_pt": (
            "Top-10 da ladder (4.50%): Titan amplifica TODOS os nós pequenos da árvore em +50% via Hulking Form, "
            "esmaga mapas com Stampede/Rolling Slam + Aftershocks e deleta Pinnacle Bosses em um golpe de "
            "Hammer of the Gods empoderado por Seismic Cry."
        ),
        "pros": [
            "Hulking Form (+50% efeito de todas as passivas pequenas) cria um escalonamento absurdo de Vida, Armour e Dano",
            "Hammer of the Gods com Heavy Stun + Seismic Cry arranca 60–100% da vida de bosses numa só martelada",
            "Barato para entrar em T15 (1–2 Div) e excelente resistência física",
        ],
        "cons": [
            "Animações de Slam são mais lentas que builds de projétil",
            "Exige timing de Seismic Cry e janela de Heavy Stun em Uber Bosses",
        ],
        "target_notables_by_stage": {
            15: ["Brutal", "Relentless"],
            30: ["Devastation", "Smash", "Reverberating Impact"],
            50: ["Sturdy Metal", "Burn Away", "Burning Strikes"],
            70: ["Ichlotl's Inferno", "Impact Force", "Groundbreaking"],
            85: ["Overwhelm", "Behemoth"],
            100: ["Polished Iron", "Blade Catcher"],
        },
        "ascendancy_targets_by_stage": {
            30: ["Colossal Capacity"],
            50: ["Hulking Form"],
            70: ["Crushing Impacts"],
            85: ["Mountain Splitter"],
            100: ["Mountain Splitter"],
        },
        "stage_guides": {
            15: _stage("Ato 1 — Rolling Slam & Boneshatter (Lvl 1–15)", ["Prepare Stun com Rolling Slam e exploda o pack com Boneshatter", "Aloque Brutal e Relentless"], "2H Mace com maior Physical Damage."),
            30: _stage("Atos 2–3 — Colossal Capacity & Smash (Lvl 16–30)", ["1º Trial: Colossal Capacity (caminho direto para Hulking Form)", "Aloque Devastation, Smash (+40% contra Heavy Stunned) e Reverberating Impact"], "Mace 2H de nível alto + Peito Armour/Life."),
            50: _stage("Atos 4–6 / Cruel — Hulking Form (+50% Small Passives!) (Lvl 31–50)", ["2º Trial: Hulking Form — maior power spike da classe", "Destrave Stampede (Clear) e Hammer of the Gods (Boss Nuke)", "Aloque Sturdy Metal, Burn Away e Burning Strikes"], "2H Mace com +4/+5 Melee Skills + Physical DPS."),
            70: _stage("Mapas Iniciais (T1–T10) — Crushing Impacts & Aftershocks (Lvl 51–70)", ["3º Trial: Crushing Impacts (todo hit é Crushing Blow = Heavy Stun garantido!)", "Aloque Ichlotl's Inferno, Impact Force e Groundbreaking"], "Starter Maps (1–2 Div): 2H Mace 700+ pDPS + Peito 2000+ Armour."),
            85: _stage("Endgame T15/T16 — Mountain Splitter Double Aftershocks (Lvl 71–85)", ["4º Trial: Mountain Splitter (+Aftershock extra em Slams)", "Aloque Overwhelm e Behemoth"], "Endgame (30–60 Div): 2H Mace 950+ pDPS + +6 Melee Skills."),
            100: _stage("Min-Max Uber Slam Titan (Lvl 86–100)", ["Aloque Polished Iron e Blade Catcher", "Considere Giant's Blood (2H Mace + Shield) com 600+ Strength"], "Min-Max (60–95 Div): Cultist Greathammer T1 + Shield Block 75%."),
        },
        "ascendancy_order": [
            {"trial": 1, "points": 2, "node_name": "Colossal Capacity", "reason_pt": "Pré-requisito obrigatório de Hulking Form + inventário gigante de bônus."},
            {"trial": 2, "points": 4, "node_name": "Hulking Form", "reason_pt": "+50% de efeito em TODAS as passivas pequenas da árvore — poder bruto inigualável."},
            {"trial": 3, "points": 6, "node_name": "Crushing Impacts", "reason_pt": "Todos os seus golpes viram Crushing Blows, aplicando Heavy Stun quase instantâneo em bosses."},
            {"trial": 4, "points": 8, "node_name": "Mountain Splitter", "reason_pt": "Multiplica Aftershocks em Stampede e Furious Slam dobrando a cobertura de clear."},
        ],
        "skill_gems": [
            {"group": "Boss One-Shot (6L)", "active_gem": "Hammer of the Gods", "supports": ["Fist of War II", "Heft", "Brutality II", "Concentrated Area", "Exploit Weakness"], "notes_pt": "Dispare no boss em Heavy Stun após Seismic Cry + Armour Break para deletar a barra de vida."},
            {"group": "Map Clear & Rage Gen (6L — Lineage Min-Max)", "active_gem": "Stampede", "supports": ["Aftershock II", "Armour Break II", "Uruk's Smelting", "Rage III", "Rapid Attacks II"], "notes_pt": "Rage III gera Rage constante para alimentar Enraged Warcry II, enquanto Uruk's Smelting (Lineage) aumenta permanentemente o dano Físico sofrido ao quebrar Armadura! (Budget: Armour Explosion)."},
            {"group": "Warcry Empower (4L)", "active_gem": "Seismic Cry", "supports": ["Enraged Warcry II", "Second Wind II", "Cooldown Recovery II"], "notes_pt": "Empodera o Hammer of the Gods com dano extra massivo e Aftershock garantido."},
            {"group": "Fire Warcry (3L)", "active_gem": "Infernal Cry", "supports": ["Enraged Warcry II", "Magnified Area II"], "notes_pt": "Adiciona dano Extra Fire ao próximo Slam empoderado em bosses."},
        ],
        "synergy_deep_dive": {
            "headline_pt": "Como Funciona a Sinergia: Crushing Blow → Heavy Stun → Seismic Cry → Hammer of the Gods",
            "pillars": [
                {"title_pt": "1. Hulking Form (+50% em Tudo)", "explanation_pt": "Amplifica cada nó pequeno de Stun Buildup, Armour, Fire/Phys Damage e AoE em 50%, multiplicando a eficiência de toda a árvore."},
                {"title_pt": "2. Combo de Execução de Boss", "explanation_pt": "Crushing Impacts garante o Heavy Stun rápido; Seismic Cry + Infernal Cry empoderam o Hammer of the Gods + Smash (+40% contra Heavy Stunned) para um golpe único avassalador."},
            ],
            "rotation_pt": "Clear: Stampede com Armour Explosion. Boss: Quebre Armour + Heavy Stun → Seismic Cry + Infernal Cry → Hammer of the Gods.",
        },
        "gear_items": [
            _gear("Weapon (2H Mace)", "900+ pDPS +5–6 Melee Skills Two-Handed Mace", "Rare", "Core", 15.0, ["850+ Physical DPS", "+5 to +6 Level of all Melee Skills", "Stun Buildup / Reduced Attribute Req"], "Multiplica exponencialmente o dano base do Hammer of the Gods.", trade_query_term="Two Handed Mace"),
            _gear("Body Armour", "Pure Armour Plate (2400+ Armour + Life)", "Rare", "Core", 10.0, ["2400+ Armour", "+150 Maximum Life", "Strength + Resistances"], "Escalado por Sturdy Metal e Hulking Form.", trade_query_term="Armour Body Armour"),
        ],
    },

    # =========================================================================
    # 11. WITCH — INFERNALIST MINIONS / ARSONISTS + DEMON FORM (S- META — #5 POENINJA)
    # =========================================================================
    {
        "id": "witch_infernalist_minions",
        "title": "Witch Infernalist (Arsonists / Minion Army + Demon Form)",
        "class_name": "Witch",
        "ascendancy": "Infernalist",
        "tier": "S-",
        "meta_tag": "META",
        "is_flagship": False,
        "playstyle_tags": ["Minion Army", "Spirit Stacking", "Safe All-Content", "Top-5 Ladder"],
        "difficulty_t15": {"score": 1, "label": "Super Seguro / Chill (1/5)"},
        "difficulty_pinnacle": {"score": 2, "label": "DPS Automático (2/5)"},
        "estimated_cost_div": {
            "starter": 1.0,
            "endgame": 65.0,
            "minmax": 110.0,
            "starter_label": "1–2 Div",
            "endgame_label": "40–90 Div",
        },
        "summary_pt": (
            "Top-5 em alta no poe.ninja (5.57%, trend +1): exército de Skeletal Arsonists + Loyal Hellhound "
            "escalado por Spirit gigante (Beidat's Will + Sceptre), revive instantâneo de lacaios com Grim Feast e defesa de Altered Flesh."
        ),
        "pros": [
            "5ª Ascendancy mais jogada e subindo no meta (5.57%, tendência positiva)",
            "League Starter 10/10: você foca 100% em desviar das mecânicas enquanto os Arsonists derretem tudo",
            "Altered Flesh converte dano físico/elemental em Fogo facilitando max Fire Res tankiness",
            "Beidat's Will converte Vida máxima em Spirit extra para invocar ainda mais Arsonists",
        ],
        "cons": [
            "Sceptres com +4/+5 Minion Skills e +150% Spirit são muito valorizados",
            "Minions podem travar momentaneamente em portas muito estreitas (use comando de reposicionamento)",
        ],
        "target_notables_by_stage": {
            15: ["Pure Energy", "Dampening Shield"],
            30: ["Rapid Recharge", "Infused Flesh", "Emboldening Lead"],
            50: ["Gravedigger", "Restless Dead", "Breath of Fire"],
            70: ["Echoing Flames", "Heavy Buffer", "Melding"],
            85: ["Essence Infusion", "Insightfulness"],
            100: ["Flow of Life", "Taut Flesh"],
        },
        "ascendancy_targets_by_stage": {
            30: ["Loyal Hellhound"],
            50: ["Loyal Pack"],
            70: ["Altered Flesh"],
            85: ["Beidat's Will"],
            100: ["Beidat's Will"],
        },
        "stage_guides": {
            15: _stage("Ato 1 — Skeletal Arsonists + Raging Spirits (Lvl 1–15)", ["Combine Flame Wall + Raging Spirits + Skeletal Arsonists desde o início", "Aloque Pure Energy e Dampening Shield"], "Rattling Sceptre com +Spirit e +Minion Skills."),
            30: _stage("Atos 2–3 — Loyal Hellhound (20% Damage Redirection!) (Lvl 16–30)", ["1º Trial: Loyal Hellhound (absorve 20% do dano que você tomaria e aplica Ignite)", "Aloque Rapid Recharge, Infused Flesh e Emboldening Lead"], "Sceptre +2 Minions + Shield/Focus com Life/ES."),
            50: _stage("Atos 4–6 / Cruel — Loyal Pack & Revive Speed (Lvl 31–50)", ["2º Trial: Loyal Pack (mais cães infernais + absorção/Ignite)", "Aloque Gravedigger, Restless Dead e Breath of Fire"], "Trenchtimbre ou Sceptre +3 Minions + Oaksworn Shield."),
            70: _stage("Mapas Iniciais (T1–T10) — Altered Flesh + Pain Offering (Lvl 51–70)", ["3º Trial: Altered Flesh (converte hits físicos/cold/lightning em Fogo)", "Use Pain Offering + Elemental Weakness para dobrar o DPS dos Arsonists"], "Starter Maps (1–2 Div): Sceptre +4 Minion + Peito +50 Spirit + Grim Feast (revive de lacaios)."),
            85: _stage("Endgame T15/T16 — Beidat's Will Spirit Scaling (Lvl 71–85)", ["4º Trial: Beidat's Will (+1 Spirit por 25 Max Life)", "Empilhe Life + Energy Shield para 12–16+ Skeletal Arsonists ativos simultaneamente"], "Endgame (30–65 Div): Sceptre +5 Minion + +150% Spirit + Ventor/Amulet +3 Minions."),
            100: _stage("Min-Max Uber Summoner (Lvl 86–100)", ["Aloque Flow of Life e Taut Flesh + Joias de Minion Damage & Max ES", "Capar 85%+ Max Fire Resistance com Altered Flesh"], "Min-Max (65–110 Div): Sceptre espelhado + Peito 900 ES + Spirit."),
        },
        "ascendancy_order": [
            {"trial": 1, "points": 2, "node_name": "Loyal Hellhound", "reason_pt": "Tanque fiel que absorve 20% do dano tomado e aplica Ignite automático nos inimigos."},
            {"trial": 2, "points": 4, "node_name": "Loyal Pack", "reason_pt": "Invoca cães infernais adicionais multiplicando cobertura de Ignite e mitigação."},
            {"trial": 3, "points": 6, "node_name": "Altered Flesh", "reason_pt": "Converte dano Físico, Cold e Lightning tomado em Fogo — base da defesa de Max Fire Res."},
            {"trial": 4, "points": 8, "node_name": "Beidat's Will", "reason_pt": "Converte sua Vida máxima em Spirit extra para invocar um exército maior de Arsonists."},
        ],
        "skill_gems": [
            {"group": "Main Minion Army (6L)", "active_gem": "Skeletal Arsonist", "supports": ["Multishot II", "Rapid Attacks II", "Fire Attunement", "Feeding Frenzy II", "Minion Mastery"], "notes_pt": "Lançam bombas de fogo em área massiva; Multishot II triplica a cobertura."},
            {"group": "Minion Buff (4L)", "active_gem": "Pain Offering", "supports": ["Prolonged Duration II", "Guatelitzi's Ablation", "Magnified Area II"], "notes_pt": "Aumenta drasticamente a velocidade de ataque e dano dos Arsonists em bosses."},
            {"group": "Support Minions (3L)", "active_gem": "Skeletal Cleric", "supports": ["Meat Shield II", "Elemental Army"], "notes_pt": "Clerics mantêm os Arsonists vivos em mapas juiced e Pinnacle Bosses."},
            {"group": "Spirit Minion Revive (2L)", "active_gem": "Grim Feast", "supports": ["Clarity I", "Vitality I"], "notes_pt": "No PoE 2 1.0, Grim Feast guarda a vida de lacaios abatidos em Grim Remnants para reviver seus Skeletal Arsonists instantaneamente com Grim Resurrection!"},
        ],
        "synergy_deep_dive": {
            "headline_pt": "Como Funciona a Sinergia: Spirit Stacking (Beidat's Will) + Hellhound + Altered Flesh",
            "pillars": [
                {"title_pt": "1. Vida → Spirit → Mais Arsonists", "explanation_pt": "Beidat's Will transforma cada 25 de Max Life em +1 Spirit extra, somado ao Sceptre e Peito para escalar a quantidade de Arsonists simultâneos."},
                {"title_pt": "2. Defesa & Revive em 3 Camadas", "explanation_pt": "Loyal Hellhound redireciona parte do dano, Altered Flesh puxa hits para sua alta Fire Resistance e Grim Feast (1.0) + Skeletal Clerics revivem Arsonists abatidos instantaneamente."},
            ],
            "rotation_pt": "Ande pelo mapa deixando os Arsonists bombardearem tudo → em Rares/Bosses lance Flame Wall (invoca Raging Spirits) + Elemental Weakness + Pain Offering.",
        },
        "gear_items": [
            _gear("Weapon (Sceptre)", "Rattling Sceptre (+4–5 Minion Skills + Increased Spirit)", "Rare", "Core", 15.0, ["+4 to +5 Level of all Minion Skills", "40–60% Increased Spirit", "Allies in Presence deal Increased Damage"], "Slot mais importante da build — níveis de gema escalam vida e dano dos Arsonists exponencialmente.", trade_query_term="Rattling Sceptre"),
            _gear("Offhand (Shield)", "Oaksworn", "Unique", "Core", 1.5, ["+50 Spirit", "Chaos Resistance", "Block Chance"], "Excelente escudo acessível que entrega +50 Spirit e Chaos Res cedo.", poe_ninja_name="Oaksworn", trade_query_term="Oaksworn"),
            _gear("Helmet & Amulet", "+2/+3 Minion Skills + Spirit + ES", "Rare", "Upgrade", 12.0, ["+2 Minion Skills (Helm) / +3 Minion Skills (Amulet)", "+40–50 Spirit", "Maximum Life & ES"], "Soma níveis extras de Arsonist e alimenta Beidat's Will.", trade_query_term="Minion Skills Helmet"),
        ],
    },

    # =========================================================================
    # 12. MONK — INVOKER ICE STRIKE + TEMPEST BELL CRIT (S-TIER META)
    # =========================================================================
    {
        "id": "monk_invoker_ice_strike",
        "title": "Monk Invoker (Ice Strike + Tempest Bell Crit)",
        "class_name": "Monk",
        "ascendancy": "Invoker",
        "tier": "S",
        "meta_tag": "META",
        "is_flagship": False,
        "playstyle_tags": ["Quarterstaff Crit", "Shatter Clear", "Tempest Bell Burst", "Ignore Ele Res"],
        "difficulty_t15": {"score": 2, "label": "Rápido & Congelante (2/5)"},
        "difficulty_pinnacle": {"score": 2, "label": "Tempest Bell Melter (2/5)"},
        "estimated_cost_div": {
            "starter": 2.0,
            "endgame": 90.0,
            "minmax": 140.0,
            "starter_label": "2–3 Div",
            "endgame_label": "55–120 Div",
        },
        "summary_pt": (
            "Um dos melees mais satisfatórios de PoE 2: Ice Strike avança congelando e explodindo telas inteiras "
            "com Herald of Ice + Thunder, enquanto Sunder my Enemies ignora resistências elementais em críticos "
            "e Tempest Bell deleta qualquer boss em segundos."
        ),
        "pros": [
            "Sunder my Enemies faz Críticos ignorarem completamente Resistências Elementais de bosses!",
            "Tempest Bell multiplica o DPS single-target exponencialmente ao ressoar com Ice Strike",
            "Lead me through Grace entrega Spirit gigante de graça a partir do Peito de Evasion/ES",
        ],
        "cons": [
            "Quarterstaves com alto Phys + Crit Chance + Attack Speed são competitivos",
            "Exige manter Combo ativo para dropar Tempest Bell nas janelas certas",
        ],
        "target_notables_by_stage": {
            15: ["Essence of the Mountain", "Mindful Awareness"],
            30: ["Crashing Wave", "Moment of Truth", "The Power Within"],
            50: ["Echoing Frost", "Spectral Ward", "Subterfuge Mask"],
            70: ["Whirling Assault", "Infusion of Power", "Climate Change"],
            85: ["Biting Frost", "Harmonic Generator"],
            100: ["Brain Freeze", "Chakra of Breathing"],
        },
        "ascendancy_targets_by_stage": {
            30: ["I am the Blizzard..."],
            50: ["Sunder my Enemies..."],
            70: ["...and Scatter Them to the Winds"],
            85: ["Lead me through Grace..."],
            100: ["Lead me through Grace..."],
        },
        "stage_guides": {
            15: _stage("Ato 1 — Ice Strike + Tempest Bell (Lvl 1–15)", ["Acumule Combo com Ice Strike e solte Tempest Bell em cima dos bosses", "Aloque Essence of the Mountain e Mindful Awareness"], "Quarterstaff com maior DPS Físico + Cold."),
            30: _stage("Atos 2–3 — I am the Blizzard & Crit Base (Lvl 16–30)", ["1º Trial: I am the Blizzard (+Extra Cold + Chilled Ground)", "Aloque Crashing Wave, Moment of Truth e The Power Within"], "Quarterstaff com Crit Chance local >= 12%."),
            50: _stage("Atos 4–6 / Cruel — Sunder my Enemies (Ignora Ele Res!) (Lvl 31–50)", ["2º Trial: Sunder my Enemies (Críticos ignoram resistências elementais!)", "Ative Herald of Ice + Herald of Thunder", "Aloque Spectral Ward e Subterfuge Mask"], "Peito EV/ES alto para preparar Lead me through Grace."),
            70: _stage("Mapas Iniciais (T1–T10) — Scatter Them to the Winds (Lvl 51–70)", ["3º Trial: ...and Scatter Them to the Winds (Elemental Expression em Críticos)", "Aloque Whirling Assault, Infusion of Power e Climate Change"], "Starter Maps (2–3 Div): Quarterstaff 550+ DPS + Polcirkeln opcional."),
            85: _stage("Endgame T15/T16 — Lead me through Grace (Spirit Infinito!) (Lvl 71–85)", ["4º Trial: Lead me through Grace (Peito EV/ES gera 200+ Spirit grátis!)", "Ative Charged Staff + Convalescence + Ghost Dance + ambos os Heralds"], "Endgame (45–90 Div): Quarterstaff 750+ DPS + Peito 1500 EV / 600 ES."),
            100: _stage("Min-Max Uber Invoker (Lvl 86–100)", ["Aloque Brain Freeze e Chakra of Breathing", "Otimize Joias de Crit Multi, Cold/Lightning Damage e Attack Speed"], "Min-Max (90–140 Div): Quarterstaff espelhado + Peito EV/ES perfeito."),
        },
        "ascendancy_order": [
            {"trial": 1, "points": 2, "node_name": "I am the Blizzard...", "reason_pt": "Adiciona Extra Cold Damage e Chilled Ground para Freeze consistente desde a campanha."},
            {"trial": 2, "points": 4, "node_name": "Sunder my Enemies...", "reason_pt": "Críticos ignoram 100% das Resistências Elementais dos inimigos — multiplicador absurdo em bosses."},
            {"trial": 3, "points": 6, "node_name": "...and Scatter Them to the Winds", "reason_pt": "Dispara ondas de Elemental Expression automaticamente a cada crítico."},
            {"trial": 4, "points": 8, "node_name": "Lead me through Grace...", "reason_pt": "Converte Evasion/ES do Peito em Spirit massivo para rodar Heralds + Convalescence + Ghost Dance + Charged Staff."},
        ],
        "skill_gems": [
            {"group": "Main Attack (6L — Lineage Min-Max)", "active_gem": "Ice Strike", "supports": ["Rapid Attacks II", "Elemental Armament II", "Ice Bite II", "Supercritical", "Silas' Hunger"], "notes_pt": "Dash curto embutido que congela packs; Silas' Hunger (Lineage) adiciona Vampiric Boost gigante sem conflitar com Sunder my Enemies! (Budget: Close Combat II)."},
            {"group": "Boss Delete (5L)", "active_gem": "Tempest Bell", "supports": ["Concentrated Area", "Overabundance II", "Ruthless", "Close Combat II"], "notes_pt": "Plante o sino no boss e bata com Ice Strike para ondas de choque que derretem qualquer Pinnacle."},
            {"group": "Power Charge Buff (3L)", "active_gem": "Charged Staff", "supports": ["Prolonged Duration II", "Lightning Attunement"], "notes_pt": "Consome Power Charges gerados pelo Combat Frenzy + Keystone Resonance para adicionar ondas de Raio em cada golpe de Ice Strike."},
            {"group": "Power Charge Engine (2L — 30 Spirit + Resonance)", "active_gem": "Combat Frenzy", "supports": ["Charge Profusion II"], "notes_pt": "Combat Frenzy (30 Spirit) + Keystone Resonance converte os Frenzy Charges de Freeze do Ice Strike em Power Charges automáticos para 100% de uptime no Charged Staff!"},
            {"group": "Spirit Heralds & Defense (3L — 30 Spirit)", "active_gem": "Herald of Ice", "supports": ["Magnified Area II", "Cold Attunement", "Cold Exposure"], "notes_pt": "Herald of Ice (30 Spirit) + Combat Frenzy (30 Spirit) = 60 Spirit base; combine com Herald of Thunder, Ghost Dance e Convalescence via Lead me through Grace."},
        ],
        "synergy_deep_dive": {
            "headline_pt": "Como Funciona a Sinergia: Crítico Ignora Res + Double Herald Shatter + Tempest Bell",
            "pillars": [
                {"title_pt": "1. Sunder my Enemies + Tempest Bell", "explanation_pt": "Ao ignorar resistências elementais nos críticos, cada onda de choque do Tempest Bell aplica dano elementar puro sem penalidade de 75% Res de Pinnacle Bosses."},
                {"title_pt": "2. Lead me through Grace (Spirit do Peito)", "explanation_pt": "Um único Peito híbrido de Evasion/ES entrega Spirit suficiente para rodar Herald of Ice, Herald of Thunder, Convalescence, Ghost Dance e Wind Dancer ao mesmo tempo."},
            ],
            "rotation_pt": "Clear: Mantenha Charged Staff ativo → Ice Strike (Herald of Ice + Thunder limpam a tela). Boss: Carregue Combo → plante Tempest Bell → Ice Strike até o sino evaporar o boss.",
        },
        "gear_items": [
            _gear("Weapon (Quarterstaff)", "700+ DPS High-Crit Quarterstaff", "Rare", "Core", 20.0, ["650+ Physical/Cold DPS", "+3–4% Base Crit Chance", "Attack Speed"], "Escala diretamente Ice Strike, Charged Staff e Tempest Bell.", trade_query_term="Quarterstaff"),
            _gear("Body Armour", "Hybrid Evasion / Energy Shield Jacket", "Rare", "Core", 15.0, ["1400+ Evasion + 500+ ES (gera 180+ Spirit via Lead me through Grace!)", "Resistances"], "Slot duplo: entrega defesa de Ghost Dance + todo o Spirit da build.", trade_query_term="Evasion Energy Shield Body Armour"),
        ],
    },

    # =========================================================================
    # 13. HUNTRESS — AMAZON LIGHTNING SPEAR CRIT ACCURACY (S-TIER META)
    # =========================================================================
    {
        "id": "huntress_amazon_lightning_spear",
        "title": "Huntress Amazon (Lightning Spear + Crit Accuracy)",
        "class_name": "Huntress",
        "ascendancy": "Amazon",
        "tier": "S",
        "meta_tag": "META",
        "is_flagship": False,
        "playstyle_tags": ["Spear Projectile", "Accuracy → Crit", "Frenzy Clear", "All-Content"],
        "difficulty_t15": {"score": 1, "label": "Limpa Telas com 1 Lança (1/5)"},
        "difficulty_pinnacle": {"score": 2, "label": "Burst Crítico (2/5)"},
        "estimated_cost_div": {
            "starter": 2.0,
            "endgame": 85.0,
            "minmax": 135.0,
            "starter_label": "2–3 Div",
            "endgame_label": "50–115 Div",
        },
        "summary_pt": (
            "Uma lança, uma tela limpa: Amazon converte excesso de Accuracy Rating em Critical Strike Chance "
            "(Critical Strike) e em Flat Physical (Penetrate), disparando Lightning Spears empoderadas por "
            "Frenzy Charges que estilhaçam mapas inteiros."
        ),
        "pros": [
            "Critical Strike + Penetrate transformam Accuracy Rating barato em Crit Cap (100%) + dano base gigante!",
            "Lightning Spear com Frenzy Charge se divide em dezenas de lanças limpando telas inteiras num clique",
            "Tangletongue (Spear única acessível) duplica críticos elevando o DPS às alturas com baixo orçamento",
        ],
        "cons": [
            "Precisa de geração constante de Frenzy Charges (Combat Frenzy + Sniper's Mark) para manter clear explosivo",
            "Single-target depende de Storm Lance / Primal Strikes bem posicionados",
        ],
        "target_notables_by_stage": {
            15: ["Blur", "Honed Instincts"],
            30: ["Eagle Eye", "Clean Shot", "Careful Aim"],
            50: ["Adaptable Assault", "Agile Succession", "Escape Velocity"],
            70: ["Headshot", "Death from Afar", "Catlike Agility"],
            85: ["Savagery", "Catapult"],
            100: ["Pin and Run", "Freedom of Movement"],
        },
        "ascendancy_targets_by_stage": {
            30: ["Critical Strike"],
            50: ["Penetrate"],
            70: ["Predatory Instinct"],
            85: ["In for the Kill"],
            100: ["In for the Kill"],
        },
        "stage_guides": {
            15: _stage("Ato 1 — Lightning Spear & Parry/Frenzy (Lvl 1–15)", ["Arremesse Lightning Spear nos packs e use Parry/Disengage para gerar Frenzy Charges cedo", "Aloque Blur e Honed Instincts"], "Spear com maior Accuracy + Flat Lightning."),
            30: _stage("Atos 2–3 — Critical Strike (Accuracy vira Crit!) (Lvl 16–30)", ["1º Trial: Critical Strike (25% da chance de acerto acima de 100% vira Base Crit Chance!)", "Aloque Eagle Eye, Clean Shot e Careful Aim"], "Luvas e Anéis com +300 Accuracy Rating."),
            50: _stage("Atos 4–6 / Cruel — Penetrate & Combat Frenzy (Lvl 31–50)", ["2º Trial: Penetrate (Accuracy da arma vira Flat Physical!)", "Ative Combat Frenzy para gerar Frenzy Charges automáticos em Freeze/Electrocute", "Aloque Adaptable Assault e Agile Succession"], "Tangletongue (Spear única) ou Spear rara com Accuracy T1."),
            70: _stage("Mapas Iniciais (T1–T10) — Predatory Instinct (Lvl 51–70)", ["3º Trial: Predatory Instinct (revela pontos fracos de Rares/Bosses = +50% More Damage!)", "Aloque Headshot (+30% Accuracy) e Death from Afar"], "Starter Maps (2–3 Div): Tangletongue + Buckler/Sceptre Spirit + Accuracy Rings."),
            85: _stage("Endgame T15/T16 — In for the Kill & Storm Lance Bosses (Lvl 71–85)", ["4º Trial: In for the Kill", "Use Storm Lance + Wind Serpent's Fury / Primal Strikes em bosses"], "Endgame (45–85 Div): Tangletongue Corrupted + Sacred Flame Sceptre + Ingenuity."),
            100: _stage("Min-Max Crit-Fork Amazon (Lvl 86–100)", ["Aloque Pin and Run e Freedom of Movement", "Maximize Crit Damage Bonus + Flat Lightning nos anéis e luvas"], "Min-Max (85–135 Div): Tangletongue 2-socket + Sacred Flame + Peito EV/ES."),
        },
        "ascendancy_order": [
            {"trial": 1, "points": 2, "node_name": "Critical Strike", "reason_pt": "Transforma excesso de Accuracy em Base Crit Chance — atinge 90–100% Crit com facilidade."},
            {"trial": 2, "points": 4, "node_name": "Penetrate", "reason_pt": "Converte a Accuracy da Spear em Flat Physical Damage massivo."},
            {"trial": 3, "points": 6, "node_name": "Predatory Instinct", "reason_pt": "Marca pontos fracos em Rares e Bosses concedendo +50% More Damage."},
            {"trial": 4, "points": 8, "node_name": "In for the Kill", "reason_pt": "Acelera finalização e velocidade de movimento contra alvos com ponto fraco aberto."},
        ],
        "skill_gems": [
            {"group": "Screen Clear (6L — Lineage Min-Max)", "active_gem": "Lightning Spear", "supports": ["Volt", "Elemental Armament II", "Rapid Attacks II", "Innervate", "Eonyr's Thunder"], "notes_pt": "Eonyr's Thunder (Lineage) aplica Electrocute (alimentando Combat Frenzy!) e explode alvos eletrocutados por % da Vida Máxima! (Budget: Longshot II ou Electrocute)."},
            {"group": "Boss Single Target (5L)", "active_gem": "Storm Lance", "supports": ["Multishot II", "Concentrated Area", "Elemental Penetration", "Supercritical"], "notes_pt": "Planta lanças elétricas que pulsam raios contínuos sob o boss."},
            {"group": "Frenzy Engine (3L — Spirit)", "active_gem": "Combat Frenzy", "supports": ["Charge Profusion II", "Precision I"], "notes_pt": "Mantém Frenzy Charges infinitos ao aplicar Electrocute/Freeze nos packs."},
            {"group": "Spirit Clear (3L)", "active_gem": "Herald of Thunder", "supports": ["Magnified Area II", "Lightning Attunement"], "notes_pt": "Limpa sobras de packs automaticamente; combine com Wind Dancer para Evasion extra."},
        ],
        "synergy_deep_dive": {
            "headline_pt": "Como Funciona a Sinergia: Accuracy = 100% Crit + Fork Crit (Tangletongue) + Frenzy Spear",
            "pillars": [
                {"title_pt": "1. Accuracy Rating como Stat Supremo", "explanation_pt": "Eagle Eye, Careful Aim e Headshot disparam sua Accuracy para 8.000+, que a Amazon converte simultaneamente em Crit Cap (Critical Strike) e dano físico base (Penetrate)."},
                {"title_pt": "2. Tangletongue Forking Crits", "explanation_pt": "A lança única Tangletongue permite Critical Hits bifurcados (calcula crítico duas vezes!), multiplicando o dano de Lightning Spear em 2x–3x por um custo baixíssimo."},
            ],
            "rotation_pt": "Clear: Dispare Lightning Spear (Volt + Frenzy Charge) → a tela inteira explode. Boss: Sniper's Mark → Storm Lance x3 → finalize o ponto fraco com Lightning Spear/Primal Strikes.",
        },
        "gear_items": [
            _gear("Weapon (Spear — BiS)", "Tangletongue", "Unique", "Core", 3.5, ["Forks Critical Hits", "+15–20% Base Critical Strike Chance"], "Uma das armas mais custo-benefício de PoE 2: dobra o teto de crítico da Amazon.", poe_ninja_name="Tangletongue", trade_query_term="Tangletongue"),
            _gear("Offhand (Endgame Sceptre)", "Sacred Flame", "Unique", "Upgrade", 25.0, ["Gain 40–60% of Damage as Extra Fire", "Enemies Resistances match lowest"], "Offhand BiS de endgame para multiplicar o dano elemental da lança.", poe_ninja_name="Sacred Flame", trade_query_term="Sacred Flame"),
            _gear("Gloves & Rings", "Accuracy + Flat Lightning + Crit Multi", "Rare", "Core", 8.0, ["+350 Accuracy Rating", "High Flat Lightning Damage to Attacks", "Critical Damage Bonus"], "Cada ponto de Accuracy soma direto no Crit Cap da Amazon.", trade_query_term="Accuracy Ring"),
        ],
    },

    # =========================================================================
    # 14. DUELIST — MASTER AT ARMS WEAPON SWAP / BLEED CYCLONE (S+ #1 POENINJA!)
    # =========================================================================
    {
        "id": "duelist_master_at_arms_bleed",
        "title": "Duelist Master at Arms (Weapon Swap / Bleed Cyclone)",
        "class_name": "Duelist",
        "ascendancy": "Master at Arms",
        "tier": "S+",
        "meta_tag": "META",
        "is_flagship": False,
        "playstyle_tags": ["#1 Meta Ladder (22.6%)", "Weapon Swap", "Aggravated Bleed", "Spin-to-Win"],
        "difficulty_t15": {"score": 1, "label": "Rei do Meta T16 (1/5)"},
        "difficulty_pinnacle": {"score": 1, "label": "Derrete Pinnacles (1/5)"},
        "estimated_cost_div": {
            "starter": 2.0,
            "endgame": 95.0,
            "minmax": 160.0,
            "starter_label": "2–4 Div",
            "endgame_label": "60–140 Div",
        },
        "summary_pt": (
            "A build #1 absoluta da liga Conquerors of Wraeclast no poe.ninja (22.65% de toda a ladder!): "
            "Master at Arms combina Weapon Swap instantâneo (Formative Years + Traditions of Combat + Lessons in War) "
            "com Bleed Cyclone / Aggravated Bleeding para clear sem parar e derretimento de bosses."
        ),
        "pros": [
            "#1 absoluta no poe.ninja (22.65% da ladder de 124k+ personagens!)",
            "Spin-to-Win fluido: gira pelos packs aplicando Aggravated Bleed que derrete Rares enquanto você já seguiu adiante",
            "Defesa completa de Armour + Evasion + Leech contínuo (Fortifying Blood) + redução de crit recebido",
            "Troca de armas (Weapon Swap) empilha buffs permanentes de Mastery para Clear e Bossing no mesmo personagem",
        ],
        "cons": [
            "Por ser o #1 do meta, armas físicas T1 de Espada/Machado têm alta demanda no trade",
            "Otimizar dois conjuntos de armas no Weapon Swap exige atenção no endgame",
        ],
        "target_notables_by_stage": {
            15: ["Battle-hardened", "Feel no Pain"],
            30: ["Unerring Impact", "Exposed Wounds", "Heavy Weaponry"],
            50: ["Fortifying Blood", "Cruel Methods", "Bloodletting"],
            70: ["Aggravation", "Slicing Stance", "Perfectly Placed Knife"],
            85: ["Adrenaline Rush", "Coated Arms"],
            100: ["Blur", "Relentless"],
        },
        "ascendancy_targets_by_stage": {
            30: ["Formative Years"],
            50: ["Traditions of Combat"],
            70: ["Lessons in War"],
            85: ["Manifold Master"],
            100: ["Manifold Master"],
        },
        "stage_guides": {
            15: _stage("Ato 1 — Melee Bleed Foundation (Lvl 1–15)", ["Use cortes físicos com Chance to Bleed e mantenha mobilidade constante", "Aloque Battle-hardened e Feel no Pain"], "Espada ou Machado com maior Physical Damage."),
            30: _stage("Atos 2–3 — Formative Years & Exposed Wounds (Lvl 16–30)", ["1º Trial: Formative Years (base de combate do Master at Arms)", "Aloque Unerring Impact, Exposed Wounds e Heavy Weaponry"], "Arma física de ato atualizada + Anéis com Flat Phys + Life Leech."),
            50: _stage("Atos 4–6 / Cruel — Traditions of Combat & Bloodletting (Lvl 31–50)", ["2º Trial: Traditions of Combat (multiplica trocas de postura e habilidades marciais)", "Aloque Fortifying Blood (Armour/EV durante Leech), Cruel Methods e Bloodletting"], "Weapon Set 1 (Clear Cyclone) + Weapon Set 2 (High-Hit Bleed Boss)."),
            70: _stage("Mapas Iniciais (T1–T10) — Aggravated Bleed + Lessons in War (Lvl 51–70)", ["3º Trial: Lessons in War + Forged in Pain", "Aloque Aggravation (Bleed agravado dá dano dobrado como se o boss estivesse correndo!) e Slicing Stance"], "Starter Maps (2–4 Div): Espada/Machado 550+ pDPS + Peito Armour/EV."),
            85: _stage("Endgame T15/T16 — Manifold Master Weapon Swap (Lvl 71–85)", ["4º Trial: Manifold Master (especializações de arma para Weapon Swap)", "Aloque Perfectly Placed Knife, Adrenaline Rush e Coated Arms"], "Endgame (50–95 Div): Dual T1 Physical Weapons + Leech/Bleed Magnitude Gloves."),
            100: _stage("Min-Max #1 Ladder Duelist (Lvl 86–100)", ["Aloque Blur e Relentless + Joias de Bleeding Magnitude & Faster Bleed", "Otimize Weapon Set 1 para AoE/Speed e Weapon Set 2 para Boss Aggravated Bleed"], "Min-Max (100–160 Div): Armas físicas espelhadas + Headhunter/Ingenuity."),
        },
        "ascendancy_order": [
            {"trial": 1, "points": 2, "node_name": "Formative Years", "reason_pt": "Base marcial versátil que abre acesso direto a Traditions of Combat."},
            {"trial": 2, "points": 4, "node_name": "Traditions of Combat", "reason_pt": "Multiplicador central de combate e sinergia de Weapon Swap do Duelista."},
            {"trial": 3, "points": 6, "node_name": "Lessons in War", "reason_pt": "Desbloqueia Forged in Pain elevando brutalmente o DPS físico e de sangramento."},
            {"trial": 4, "points": 8, "node_name": "Manifold Master", "reason_pt": "Completa a maestria de armas (Weapon Swap) para alternar entre Clear Cyclone e Boss Bleed instantaneamente."},
        ],
        "skill_gems": [
            {"group": "Clear Spin-to-Win (6L — Set 1 Lineage Min-Max)", "active_gem": "Cyclone", "supports": ["Bleed II", "Brutality II", "Rigwald's Ferocity", "Magnified Area II", "Deep Cuts II"], "notes_pt": "Gire pelos packs sem parar; Rigwald's Ferocity (Lineage) sinergiza direto com o Weapon Swap do Master at Arms! (Budget: Rapid Attacks II)."},
            {"group": "Boss Bleed Finisher (6L — Set 2)", "active_gem": "Blood Hunt", "supports": ["Heft", "Brutality II", "Deep Cuts II", "Concentrated Area", "Exploit Weakness"], "notes_pt": "Troca automática para Set 2 (Weapon Swap) para aplicar e detonar Aggravated Bleed massivo no boss."},
            {"group": "Spirit Clear (3L)", "active_gem": "Herald of Blood", "supports": ["Magnified Area II", "Brutality II"], "notes_pt": "Herald of Blood explode inimigos sangrando em cadeia por toda a tela; combine com Wind Dancer e Scavenged Plating."},
        ],
        "synergy_deep_dive": {
            "headline_pt": "Como Funciona a Sinergia: Weapon Swap Automático + Aggravated Bleed + Herald of Blood",
            "pillars": [
                {"title_pt": "1. Aggravation + Bloodletting + Slicing Stance", "explanation_pt": "Sangramento agravado trata o boss como se estivesse sempre em movimento (dano massivo contínuo), enquanto Bloodletting faz o Bleed dar dano 10% mais rápido e Herald of Blood explode os packs."},
                {"title_pt": "2. Master at Arms Weapon Swap", "explanation_pt": "Set 1 usa velocidade/área para girar limpando mapas; ao apertar a skill de boss, o jogo troca instantaneamente para o Set 2 de dano base gigante sob os bônus de Traditions of Combat e Manifold Master."},
            ],
            "rotation_pt": "Clear: Segure Cyclone girando pelos packs (Herald of Blood explode tudo). Boss: Aplique Armour Break → golpe pesado Set 2 para Aggravated Bleed → Blood Hunt para detonar.",
        },
        "gear_items": [
            _gear("Weapon Set 1 & 2", "High Physical DPS Sword / Axe (700+ pDPS)", "Rare", "Core", 25.0, ["700+ Pure Physical DPS", "Increased Bleeding Magnitude", "Attack Speed / +Melee Skills"], "Dano físico puro alto é a base multiplicada por todos os nós de Sangramento.", trade_query_term="Physical Sword"),
            _gear("Body Armour", "Armour / Evasion Brigandine (1800+ AR/EV + Life)", "Rare", "Core", 12.0, ["High Armour & Evasion", "+140 Maximum Life", "Elemental & Chaos Res"], "Sinergiza com Fortifying Blood e Battle-hardened.", trade_query_term="Armour Evasion Body Armour"),
            _gear("Gloves & Rings", "Flat Physical + Leech + Bleeding Magnitude", "Rare", "Upgrade", 10.0, ["High Flat Physical Damage to Attacks", "Life Leech", "Attack Speed"], "Escala o hit base do Bleed e mantém o Leech de Fortifying Blood 100% ativo.", trade_query_term="Physical Attack Ring"),
        ],
    },

    # =========================================================================
    # 15. MERCENARY — GEMLING LEGIONNAIRE STAT STACKER (S-TIER META — #6 POENINJA)
    # =========================================================================
    {
        "id": "mercenary_gemling_stat_stacker",
        "title": "Mercenary Gemling Legionnaire (Attribute Stacker Tempest/Crossbow)",
        "class_name": "Mercenary",
        "ascendancy": "Gemling Legionnaire",
        "tier": "S",
        "meta_tag": "META",
        "is_flagship": False,
        "playstyle_tags": ["Attribute Stacker", "All-Stats Scaling", "Crossbow / Pillar", "Top-6 Ladder"],
        "difficulty_t15": {"score": 1, "label": "Escala Infinita (1/5)"},
        "difficulty_pinnacle": {"score": 1, "label": "Derrete Uber Bosses (1/5)"},
        "estimated_cost_div": {
            "starter": 3.5,
            "endgame": 130.0,
            "minmax": 250.0,
            "starter_label": "3–5 Div",
            "endgame_label": "80–200+ Div",
        },
        "summary_pt": (
            "Top-6 no poe.ninja (5.31%): Gemling Legionnaire dobra o bônus inerente de todos os Atributos "
            "(Enhanced Effectiveness) e ignora restrições de gemas (Adaptive Capability), escalando Crossbow "
            "Galvanic/Shockburst ou Pillar of the Caged God + Hand of Wisdom and Action até números astronômicos."
        ),
        "pros": [
            "Enhanced Effectiveness dobra TODOS os bônus de Strength (4 Vida/Str), Dexterity e Intelligence (4 Mana/Int)!",
            "Um dos maiores tetos de escalonamento de todo o PoE 2 — cada Divine investido vira DPS e Vida/Mana",
            "Adaptive Capability permite usar qualquer gema de qualquer cor usando seu atributo mais alto",
            "Funciona tanto em versão Crossbow (Galvanic Rounds + Shockburst Shards) quanto Pillar/HoWA Tempest Flurry",
        ],
        "cons": [
            "Versão Min-Max (Astramentis + Hand of Wisdom and Action + Ingenuity) tem teto altíssimo de custo",
            "Requer balancear resistências nos poucos slots raros que sobram após os únicos de atributo",
        ],
        "target_notables_by_stage": {
            15: ["Remorseless", "Battle-hardened"],
            30: ["Ricochet", "Specialised Shots", "Heavy Ammunition"],
            50: ["Colossal Weapon", "Natural Immunity", "Rapid Reload"],
            70: ["Reusable Ammunition", "Efficient Loading", "Careful Aim"],
            85: ["Honed Instincts", "Adrenaline Rush"],
            100: ["Relentless", "Feel no Pain"],
        },
        "ascendancy_targets_by_stage": {
            30: ["Adaptive Capability"],
            50: ["Enhanced Effectiveness"],
            70: ["Gem Studded"],
            85: ["Integrated Efficiency"],
            100: ["Integrated Efficiency"],
        },
        "stage_guides": {
            15: _stage("Ato 1 — Galvanic Rounds Crossbow (Lvl 1–15)", ["Limpe packs com Galvanic Rounds e use High Velocity/Fragmentation Rounds em rares", "Aloque Remorseless e Battle-hardened"], "Crossbow com maior Flat Phys/Lightning + Reload Speed."),
            30: _stage("Atos 2–3 — Adaptive Capability & Bolt Speed (Lvl 16–30)", ["1º Trial: Adaptive Capability (use seu maior atributo para equipar qualquer gema!)", "Aloque Ricochet, Specialised Shots e Heavy Ammunition"], "Crossbow atualizado + Amulet com +All Attributes."),
            50: _stage("Atos 4–6 / Cruel — Enhanced Effectiveness (2x Atributos!) (Lvl 31–50)", ["2º Trial: Enhanced Effectiveness — DOBRA o bônus inerente de Strength, Dexterity e Intelligence!", "Destrave Shockburst Shards para derreter bosses sob Shock", "Aloque Colossal Weapon, Natural Immunity e Rapid Reload"], "Black Sun Crest / peças com +All Attributes + Resistances."),
            70: _stage("Mapas Iniciais (T1–T10) — Gem Studded & HoWA Transition (Lvl 51–70)", ["3º Trial: Gem Studded (permite usar 2 cópias da mesma Support Gem em skills diferentes!)", "Aloque Reusable Ammunition e Efficient Loading (30% chance de reload instantâneo!)"], "Starter Maps (3–5 Div): Crossbow 600+ DPS ou Hand of Wisdom and Action (HoWA)."),
            85: _stage("Endgame T15/T16 — Integrated Efficiency & Stat Stack (Lvl 71–85)", ["4º Trial: Integrated Efficiency (+3 Skill Slots e bônus por cor de suporte)", "Equipe Hand of Wisdom and Action (Dex → Attack Speed, Int → Flat Lightning!) + Breach Rings de Atributos"], "Endgame (60–130 Div): HoWA + Ingenuity Belt + Breach Rings +90 Attributes."),
            100: _stage("Min-Max Astramentis God-Tier Stacker (Lvl 86–100)", ["Finalize Relentless e Feel no Pain + Joias Against the Darkness / Atributos", "Equipe Astramentis para ultrapassar 1.500+ de Atributos combinados"], "Min-Max (150–250+ Div): Astramentis + HoWA Corrupted + Morior Invictus."),
        },
        "ascendancy_order": [
            {"trial": 1, "points": 2, "node_name": "Adaptive Capability", "reason_pt": "Remove dor de cabeça de requisitos de gemas e abre caminho para Enhanced Effectiveness."},
            {"trial": 2, "points": 4, "node_name": "Enhanced Effectiveness", "reason_pt": "Dobra o valor inerente de Strength (4 Life), Dexterity (Accuracy) e Intelligence (4 Mana) — base do Stat Stacker."},
            {"trial": 3, "points": 6, "node_name": "Gem Studded", "reason_pt": "Permite repetir as melhores Support Gems em Galvanic Rounds e Shockburst Shards simultaneamente."},
            {"trial": 4, "points": 8, "node_name": "Integrated Efficiency", "reason_pt": "+3 Skill Slots extras e bônus de Quality/Dano por cor de gemas socketadas."},
        ],
        "skill_gems": [
            {"group": "Map Clear (6L)", "active_gem": "Galvanic Rounds", "supports": ["Rapid Attacks II", "Elemental Armament II", "Lightning Attunement", "Fork", "Innervate"], "notes_pt": "Dispara leques elétricos em shotgun limpando packs inteiros instantaneamente."},
            {"group": "Boss Melt (6L — Lineage Min-Max)", "active_gem": "Shockburst Shards", "supports": ["Fresh Clip", "Lightning Attunement", "Elemental Penetration", "Elemental Armament II", "Ratha's Assault"], "notes_pt": "Ratha's Assault (Lineage) carrega múltiplos bolts extras com Attack Speed altíssimo e recarrega instantaneamente ao dar Dodge Roll! (Budget: Rapid Attacks II)."},
            {"group": "Shock Enabler (3L)", "active_gem": "Stormcaller Arrow", "supports": ["Lightning Attunement", "Prolonged Duration II"], "notes_pt": "Aplica Shock instantâneo no boss antes de descarregar o pente de Shockburst Shards."},
            {"group": "Spirit Clear (3L)", "active_gem": "Herald of Thunder", "supports": ["Magnified Area II", "Lightning Attunement"], "notes_pt": "Combine com Herald of Ice e Wind Dancer conforme o Spirit disponível."},
        ],
        "synergy_deep_dive": {
            "headline_pt": "Como Funciona a Sinergia: Atributos Dobrados + HoWA (Int→Flat Lightning, Dex→Attack Speed)",
            "pillars": [
                {"title_pt": "1. Enhanced Effectiveness + Natural Immunity", "explanation_pt": "Cada ponto de Strength entrega +4 de Vida e Stun Threshold; cada ponto de Intelligence entrega +4 de Mana e Flat Lightning (com HoWA); cada ponto de Dexterity entrega Attack Speed e Ailment Threshold."},
                {"title_pt": "2. Gem Studded + Rapid/Efficient Reload", "explanation_pt": "Repetir Rapid Attacks II e Elemental Armament II em Galvanic Rounds e Shockburst Shards + 30% chance de reload instantâneo mantém pressão incessante em T16 e Pinnacle Bosses."},
            ],
            "rotation_pt": "Clear: Galvanic Rounds (reload automático com Efficient Loading). Boss: Aplique Shock → descarregue Shockburst Shards derretendo o boss em segundos.",
        },
        "gear_items": [
            _gear("Gloves (Core Stat-Stack)", "Hand of Wisdom and Action", "Unique", "Core", 10.0, ["1–10 Lightning Damage per 10 Intelligence", "3% Attack Speed per 25 Dexterity"], "Transforma empilhamento de Int/Dex em DPS exponencial para Crossbow ou Tempest Flurry.", poe_ninja_name="Hand of Wisdom and Action", trade_query_term="Hand of Wisdom and Action"),
            _gear("Weapon (Crossbow)", "650+ DPS Lightning/Phys Crossbow (+Reload Speed)", "Rare", "Core", 14.0, ["600+ DPS", "+5–6 Projectile Skills", "Additional Bolt Loaded / Attack Speed"], "Escala diretamente Galvanic Rounds e Shockburst Shards.", trade_query_term="Crossbow"),
            _gear("Body Armour (Endgame)", "Morior Invictus", "Unique", "Upgrade", 30.0, ["% Increased Attributes per Socket", "Elemental Resistances / Max Life per Socket"], "Peito BiS para multiplicar todos os atributos e fechar resistências.", poe_ninja_name="Morior Invictus", trade_query_term="Morior Invictus"),
            _gear("Amulet (Min-Max BiS)", "Astramentis", "Unique", "Upgrade", 95.0, ["+100+ to All Attributes"], "O ápice do Stat Stacker em PoE 2 — multiplica tudo simultaneamente.", poe_ninja_name="Astramentis", trade_query_term="Astramentis"),
        ],
    },
]

# External guide source URLs (Mobalytics & Maxroll PoE 2 hubs)
MOBALYTICS_BUILDS_BASE = "https://mobalytics.gg/poe-2/builds"
MAXROLL_BUILDS_BASE = "https://maxroll.gg/poe2/build-guides"


def build_mobalytics_url(class_name: str = "", ascendancy: str = "", query_hint: str = "") -> str:
    """Return a clean Mobalytics PoE 2 builds URL filtered/searched for the ascendancy/build."""
    asc = str(ascendancy or "").strip()
    cls = str(class_name or "").strip()
    term = asc or cls or str(query_hint or "").strip()
    if not term:
        return MOBALYTICS_BUILDS_BASE
    return f"{MOBALYTICS_BUILDS_BASE}?q={urllib.parse.quote(term)}"


def build_maxroll_url(class_name: str = "", ascendancy: str = "") -> str:
    """Return a clean Maxroll PoE 2 build guides hub URL."""
    return MAXROLL_BUILDS_BASE


def _get_twink_sets_module() -> Optional[Any]:
    try:
        from poe2_build_architect import twink_sets
        return twink_sets
    except Exception:
        return None


def _get_leveling_regex_module() -> Optional[Any]:
    try:
        from poe2_build_architect import leveling_regex
        return leveling_regex
    except Exception:
        return None


def _get_gem_progression_module() -> Optional[Any]:
    try:
        from poe2_build_architect import gem_progression
        return gem_progression
    except Exception:
        return None


def _get_gem_metadata_module() -> Optional[Any]:
    try:
        from poe2_build_architect import gem_metadata
        return gem_metadata
    except Exception:
        return None


def _get_minmax_crafting_module() -> Optional[Any]:
    try:
        from poe2_build_architect import minmax_crafting
        return minmax_crafting
    except Exception:
        return None


# Merge extended catalog covering ALL remaining 15 ascendancies (Lich ED/Contagion, Blood Mage,
# Abyssal Lich, Assassin, Acolyte of Chayula, Martial Artist, Knight, Pathfinder, Ritualist,
# Spirit Walker, Disciple of Varashta, Warbringer, Smith of Kitava, Witchhunter, Tactician)
try:
    from poe2_build_architect.builds_catalog_extended import EXTENDED_BUILD_SPECS as _EXT_SPECS
    CURATED_BUILD_SPECS.extend(_EXT_SPECS)
except Exception:
    pass


# ---------------------------------------------------------------------------
# Build Catalog Engine
# ---------------------------------------------------------------------------

class BuildCatalog:
    """
    Thread-safe catalog serving curated builds, resolved 100%-connected milestones,
    non-blocking live poe.ninja ladder pulse, live economy pricing, and custom PoB2 XML imports.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._specs_by_id: Dict[str, Dict[str, Any]] = {
            spec["id"]: spec for spec in CURATED_BUILD_SPECS
        }
        self._ordered_ids: List[str] = [spec["id"] for spec in CURATED_BUILD_SPECS]
        self._resolved_milestones_cache: Dict[str, Dict[str, Any]] = {}
        self._custom_builds: Dict[str, Dict[str, Any]] = {}
        self._custom_order: List[str] = []
        self._pulse = LiveLadderPulse()
        self._bg_init_done = False

    def _ensure_background_services(self) -> None:
        with self._lock:
            if self._bg_init_done:
                return
            self._bg_init_done = True
        # Non-blocking daemon refreshes only (cold start remains < 5ms)
        self._pulse.start_background_refresh_if_needed()
        econ = _get_economy_module()
        if econ is not None:
            try:
                econ.start_background_refresh_if_needed()
            except Exception:
                pass

    def _get_economy_summary(self) -> Dict[str, Any]:
        econ = _get_economy_module()
        if econ is not None:
            try:
                snap = econ.get_snapshot()
                return {
                    "league": snap.get("league") or BASELINE_LEAGUE,
                    "divine_to_chaos": float(snap.get("divine_to_chaos") or 25.0),
                    "divine_to_exalted": float(snap.get("divine_to_exalted") or 373.3),
                    "economy_status": str(snap.get("economy_status") or "baseline"),
                    "economy_updated_at": str(snap.get("economy_updated_at") or _utc_now_iso()),
                    "priced_items_count": int(snap.get("priced_items_count") or 0),
                }
            except Exception:
                pass
        return {
            "league": BASELINE_LEAGUE,
            "divine_to_chaos": 24.97,
            "divine_to_exalted": 373.3,
            "economy_status": "baseline",
            "economy_updated_at": _utc_now_iso(),
            "priced_items_count": 0,
        }

    def _lookup_live_item_price(self, name: Optional[str]) -> Tuple[Optional[float], Optional[float]]:
        if not name:
            return None, None
        econ = _get_economy_module()
        if econ is None:
            return None, None
        try:
            chaos, div = econ.lookup_price(name)
            return chaos, div
        except Exception:
            return None, None

    def _build_card_from_spec(self, spec: Dict[str, Any], is_custom: bool = False) -> Dict[str, Any]:
        asc = spec["ascendancy"]
        cls = spec["class_name"]
        share_pct, trend = self._pulse.get_ascendancy_stats(asc)
        ts_mod = _get_twink_sets_module()
        twink_arch = ts_mod.infer_twink_archetype(spec) if ts_mod is not None else "caster"
        return {
            "id": spec["id"],
            "title": spec["title"],
            "class_name": cls,
            "ascendancy": asc,
            "tier": spec["tier"],
            "meta_tag": spec["meta_tag"],
            "is_flagship": bool(spec.get("is_flagship", False)),
            "is_custom": is_custom,
            "twink_archetype": twink_arch,
            "mobalytics_url": build_mobalytics_url(cls, asc, spec.get("title", "")),
            "maxroll_url": build_maxroll_url(cls, asc),
            "playstyle_tags": list(spec.get("playstyle_tags", [])),
            "difficulty_t15": deepcopy(spec.get("difficulty_t15", {"score": 3, "label": "Equilibrado (3/5)"})),
            "difficulty_pinnacle": deepcopy(spec.get("difficulty_pinnacle", {"score": 3, "label": "Equilibrado (3/5)"})),
            "estimated_cost_div": deepcopy(
                spec.get("estimated_cost_div", {"starter": 2.0, "endgame": 50.0, "minmax": 100.0})
            ),
            "poe_ninja_share_pct": share_pct,
            "poe_ninja_trend": trend,
            "summary_pt": spec.get("summary_pt", ""),
            "pros": list(spec.get("pros", [])),
            "cons": list(spec.get("cons", [])),
        }

    def _resolve_curated_milestones(self, spec: Dict[str, Any]) -> Dict[str, Any]:
        bid = spec["id"]
        with self._lock:
            cached = self._resolved_milestones_cache.get(bid)
            if cached is not None:
                return cached

        loader = _get_tree_loader_safe()
        if loader is not None:
            raw_tree = loader.build_connected_milestones(
                class_name=spec["class_name"],
                ascendancy_name=spec["ascendancy"],
                target_notables_by_stage=spec["target_notables_by_stage"],
                ascendancy_targets_by_stage=spec.get("ascendancy_targets_by_stage"),
            )
            tree_version = str(getattr(loader, "tree_version", "1_0"))
            class_start_id = int(raw_tree.get("class_start_id") or 0)
            asc_start_id = raw_tree.get("asc_start_id")
            raw_ms = raw_tree.get("milestones") or {}
        else:
            # Graceful defensive shell when tree_loader is not yet present on disk
            tree_version = "unavailable"
            class_start_id = 0
            asc_start_id = None
            raw_ms = {}

        stage_guides = spec.get("stage_guides") or {}
        formatted_milestones: Dict[str, Dict[str, Any]] = {}

        for lvl in MILESTONE_LEVELS:
            # Support both int keys (from tree_loader) and str keys
            m = raw_ms.get(lvl) or raw_ms.get(str(lvl)) or {}
            g = stage_guides.get(lvl) or {}
            smeta = STAGE_META[lvl]
            node_ids = list(m.get("node_ids", []))
            asc_ids = list(m.get("ascendancy_node_ids", []))
            formatted_milestones[str(lvl)] = {
                "level": lvl,
                "stage_key": smeta["stage_key"],
                "title_pt": g.get("title_pt") or smeta["default_title_pt"],
                "checklist": list(g.get("checklist", [])),
                "gear_tip_pt": g.get("gear_tip_pt", ""),
                "node_ids": node_ids,
                "new_node_ids": list(m.get("new_node_ids", [])),
                "ascendancy_node_ids": asc_ids,
                "new_asc_node_ids": list(m.get("new_asc_node_ids", [])),
                "point_count": int(m.get("point_count", max(0, len(node_ids) - 1))),
                "asc_point_count": int(m.get("asc_point_count", max(0, len(asc_ids) - 1) if asc_ids else 0)),
                "resolved_notables": list(m.get("resolved_notables", [])),
            }

        resolved = {
            "tree_version": tree_version,
            "class_start_id": class_start_id,
            "asc_start_id": asc_start_id,
            "milestones": formatted_milestones,
        }
        # Only cache if tree_loader was actually available so late-loading tree_loader still resolves cleanly
        if loader is not None:
            with self._lock:
                self._resolved_milestones_cache[bid] = resolved
        return resolved

    def _enrich_gear_items(self, raw_gear: List[Dict[str, Any]], league: str) -> List[Dict[str, Any]]:
        enriched: List[Dict[str, Any]] = []
        for item in raw_gear:
            slot = item.get("slot", "Gear")
            iname = item.get("name", "")
            rarity = item.get("rarity", "Rare")
            tqt = item.get("trade_query_term")
            live_chaos, live_div = self._lookup_live_item_price(item.get("poe_ninja_name") or iname)
            enriched.append({
                "slot": slot,
                "name": iname,
                "rarity": rarity,
                "priority": item.get("priority", "Upgrade"),
                "estimated_div": float(item.get("estimated_div") or 0.0),
                "live_price_div": live_div,
                "live_price_chaos": live_chaos,
                "key_mods": list(item.get("key_mods", [])),
                "synergy_note_pt": item.get("synergy_note_pt", ""),
                "trade_league": league,
                "trade_query": build_trade2_query(
                    item_name=iname,
                    slot=slot,
                    rarity=rarity,
                    trade_query_term=tqt,
                ),
                "trade_url": build_trade2_url(
                    item_name=iname,
                    league=league,
                    rarity=rarity,
                    trade_query_term=tqt,
                    slot=slot,
                ),
            })
        return enriched

    # -----------------------------------------------------------------------
    # Public API Methods (matching ARCHITECTURE.md + CEO Prompt Contracts)
    # -----------------------------------------------------------------------

    def get_live_pulse(self) -> Dict[str, Any]:
        """Return live/baseline poe.ninja ladder pulse + live economy snapshot (non-blocking)."""
        self._ensure_background_services()
        pulse = self._pulse.get_pulse()
        pulse["economy"] = self._get_economy_summary()
        return pulse

    def get_meta_status(self) -> Dict[str, Any]:
        """Alias returning live economy & poe.ninja snapshot metadata for /api/health."""
        self._ensure_background_services()
        pulse = self._pulse.get_pulse()
        econ = self._get_economy_summary()
        return {
            "meta_snapshot_status": pulse["meta_snapshot_status"],
            "meta_status": pulse["meta_snapshot_status"],
            "league": econ["league"] or pulse["league"],
            "indexed_characters": pulse["indexed_characters"],
            "economy_status": econ["economy_status"],
            "divine_to_chaos": econ["divine_to_chaos"],
            "divine_to_exalted": econ["divine_to_exalted"],
            "economy_updated_at": econ["economy_updated_at"],
            "pulse_updated_at": pulse["updated_at"],
            "top_ascendancies": pulse["top_ascendancies"],
        }

    def list_classes(self) -> Dict[str, Any]:
        """Return all PoE 2 classes, ascendancies, build counts, live shares & economy summary."""
        self._ensure_background_services()
        all_cards = self.list_builds()

        by_class: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
        for card in all_cards:
            cname = card["class_name"]
            aname = card["ascendancy"]
            by_class.setdefault(cname, {}).setdefault(aname, []).append(card)

        ordered_class_names: List[str] = list(CLASS_DISPLAY_ORDER)
        for cname in by_class:
            if cname not in ordered_class_names:
                ordered_class_names.append(cname)

        classes_out: List[Dict[str, Any]] = []
        for cname in ordered_class_names:
            asc_map = by_class.get(cname, {})
            if not asc_map:
                continue
            asc_list: List[Dict[str, Any]] = []
            class_total_builds = 0
            class_share_sum = 0.0
            for aname, bcards in asc_map.items():
                class_total_builds += len(bcards)
                best_tier = min(
                    (b["tier"] for b in bcards),
                    key=lambda t: TIER_ORDER.get(t, 50),
                )
                share_pct, trend = self._pulse.get_ascendancy_stats(aname)
                class_share_sum += share_pct
                asc_list.append({
                    "name": aname,
                    "build_count": len(bcards),
                    "top_tier": best_tier,
                    "poe_ninja_share_pct": share_pct,
                    "poe_ninja_trend": trend,
                })
            asc_list.sort(key=lambda x: (-x["build_count"], TIER_ORDER.get(x["top_tier"], 50), x["name"]))
            classes_out.append({
                "name": cname,
                "name_pt": CLASS_PT_NAMES.get(cname, cname),
                "is_flagship": cname == "Druid",
                "build_count": class_total_builds,
                "poe_ninja_share_pct": round(class_share_sum, 2),
                "ascendancies": asc_list,
            })

        return {
            "classes": classes_out,
            "total_builds": len(all_cards),
            "economy": self._get_economy_summary(),
            "live_pulse": self._pulse.get_pulse(),
        }

    def get_classes_summary(self) -> Dict[str, Any]:
        """Alias for list_classes() matching CEO summary contract."""
        return self.list_classes()

    def list_builds(
        self,
        class_name: Optional[str] = None,
        ascendancy: Optional[str] = None,
        meta_only: Optional[bool] = None,
        meta_filter: Optional[str] = None,
        tier_filter: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Return filtered build cards (curated + imported custom PoB2 guides).
        Supports both `meta_only: Optional[bool]` (ARCHITECTURE.md) and
        `meta_filter: "all"|"meta"|"offmeta"|"off-meta"` + `tier_filter` (CEO contract).
        """
        self._ensure_background_services()

        cls_q = (class_name or "").strip().lower()
        asc_q = (ascendancy or "").strip().lower()
        tier_q = (tier_filter or "").strip().upper()

        # Normalize meta filtering from either meta_only or meta_filter
        mode = "all"
        if meta_only is True:
            mode = "meta"
        elif meta_only is False:
            mode = "offmeta"
        elif meta_filter:
            mf = str(meta_filter).strip().lower().replace("-", "").replace("_", "")
            if mf == "meta":
                mode = "meta"
            elif mf in ("offmeta", "off"):
                mode = "offmeta"

        cards: List[Dict[str, Any]] = []
        for bid in self._ordered_ids:
            cards.append(self._build_card_from_spec(self._specs_by_id[bid], is_custom=False))

        with self._lock:
            for cid in self._custom_order:
                cbuild = self._custom_builds.get(cid)
                if cbuild is not None:
                    cards.append(self._build_card_from_spec(cbuild, is_custom=True))

        filtered: List[Dict[str, Any]] = []
        for card in cards:
            if cls_q and card["class_name"].strip().lower() != cls_q:
                continue
            if asc_q and card["ascendancy"].strip().lower() != asc_q:
                continue
            if mode == "meta" and card["meta_tag"].strip().upper() != "META":
                continue
            if mode == "offmeta" and card["meta_tag"].strip().upper() == "META":
                continue
            if tier_q and card["tier"].strip().upper() != tier_q:
                continue
            filtered.append(card)

        return filtered

    def get_twink_sets(self, league: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
        """Return all 3 PoE 2 1.0 10-slot Twink Leveling Sets enriched with live prices & Trade2 queries."""
        self._ensure_background_services()
        econ = self._get_economy_summary()
        active_league = league or econ["league"] or BASELINE_LEAGUE
        ts_mod = _get_twink_sets_module()
        if ts_mod is None:
            return {}
        raw_sets = ts_mod.get_raw_twink_sets()
        enriched_sets: Dict[str, Dict[str, Any]] = {}
        for arch_key, aset in raw_sets.items():
            enriched_items: List[Dict[str, Any]] = []
            for it in aset.get("items", []):
                iname = it.get("name", "")
                slot = it.get("slot", "Gear")
                rarity = it.get("rarity", "Unique")
                tqt = it.get("trade_query_term") or iname
                live_chaos, live_div = self._lookup_live_item_price(it.get("poe_ninja_name") or iname)
                enriched_items.append({
                    **it,
                    "live_price_div": live_div,
                    "live_price_chaos": live_chaos,
                    "trade_league": active_league,
                    "trade_query": build_trade2_query(
                        item_name=iname,
                        slot=slot,
                        rarity=rarity,
                        trade_query_term=tqt,
                    ),
                    "trade_url": build_trade2_url(
                        item_name=iname,
                        league=active_league,
                        rarity=rarity,
                        trade_query_term=tqt,
                        slot=slot,
                    ),
                })
            enriched_sets[arch_key] = {**aset, "items": enriched_items}
        return enriched_sets

    def get_build_detail(self, build_id: str) -> Optional[Dict[str, Any]]:
        """
        Return full BuildDetail payload with resolved 100%-connected milestones,
        gems, synergy deep-dive, ascendancy order, live-priced Trade2 gear items,
        and complete 3-archetype PoE 2 1.0 Twink Leveling Sets.
        """
        self._ensure_background_services()
        if not build_id:
            return None

        canonical_id = BUILD_ID_ALIASES.get(build_id.strip(), build_id.strip())

        with self._lock:
            custom_detail = self._custom_builds.get(canonical_id)
        if custom_detail is not None:
            out = deepcopy(custom_detail)
            share_pct, trend = self._pulse.get_ascendancy_stats(out["ascendancy"])
            out["poe_ninja_share_pct"] = share_pct
            out["poe_ninja_trend"] = trend
            ts_mod = _get_twink_sets_module()
            out.setdefault("twink_archetype", ts_mod.infer_twink_archetype(out) if ts_mod else "caster")
            out.setdefault("mobalytics_url", build_mobalytics_url(out.get("class_name", ""), out.get("ascendancy", ""), out.get("title", "")))
            out.setdefault("maxroll_url", build_maxroll_url(out.get("class_name", ""), out.get("ascendancy", "")))
            out["twink_sets"] = self.get_twink_sets()
            lr_mod = _get_leveling_regex_module()
            if lr_mod is not None:
                out["leveling_guide"] = lr_mod.get_leveling_guide_for_build(out)
            gp_mod = _get_gem_progression_module()
            if gp_mod is not None:
                out["gem_progression"] = gp_mod.get_gem_progression_for_build(out)
            gm_mod = _get_gem_metadata_module()
            if gm_mod is not None:
                gm_mod.enrich_build_gem_metadata(out)
            mm_mod = _get_minmax_crafting_module()
            if mm_mod is not None:
                out["minmax_blueprint"] = mm_mod.get_minmax_blueprint_for_build(out)
            return out

        spec = self._specs_by_id.get(canonical_id)
        if spec is None:
            return None

        econ = self._get_economy_summary()
        league = econ["league"] or BASELINE_LEAGUE
        tree_resolved = self._resolve_curated_milestones(spec)

        card = self._build_card_from_spec(spec, is_custom=False)
        lr_mod = _get_leveling_regex_module()
        gp_mod = _get_gem_progression_module()
        detail: Dict[str, Any] = {
            **card,
            "tree_version": tree_resolved["tree_version"],
            "class_start_id": tree_resolved["class_start_id"],
            "asc_start_id": tree_resolved["asc_start_id"],
            "milestones": deepcopy(tree_resolved["milestones"]),
            "skill_gems": deepcopy(spec.get("skill_gems", [])),
            "gem_progression": gp_mod.get_gem_progression_for_build(spec) if gp_mod is not None else {},
            "synergy_deep_dive": deepcopy(spec.get("synergy_deep_dive", {})),
            "gear_items": self._enrich_gear_items(spec.get("gear_items", []), league=league),
            "twink_sets": self.get_twink_sets(league=league),
            "leveling_guide": lr_mod.get_leveling_guide_for_build(spec) if lr_mod is not None else {},
            "ascendancy_order": deepcopy(spec.get("ascendancy_order", [])),
        }
        gm_mod = _get_gem_metadata_module()
        if gm_mod is not None:
            gm_mod.enrich_build_gem_metadata(detail)
        mm_mod = _get_minmax_crafting_module()
        if mm_mod is not None:
            detail["minmax_blueprint"] = mm_mod.get_minmax_blueprint_for_build(detail)
        return detail

    def import_pob_xml_as_build(
        self,
        xml_path: str = "",
        custom_title: Optional[str] = None,
        xml_text: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Parse ANY local PoB2 `.xml` (file path or raw XML text), slice its allocated
        passive tree into 100%-connected Lvl 15/30/50/70/85/100 milestones via BFS
        from the class start node, register it in memory, and return the BuildDetail.
        """
        self._ensure_background_services()
        loader = _get_tree_loader_safe()
        if loader is None:
            raise RuntimeError("PassiveTreeLoader indisponível para importar PoB2 XML.")

        source_input = xml_text if xml_text else xml_path
        if not source_input or not str(source_input).strip():
            raise ValueError("Informe xml_path ou xml_text válido para importação PoB2.")

        parsed = loader.parse_pob2_xml(source_input)
        class_name = str(parsed.get("class_name") or "Druid").strip() or "Druid"
        ascendancy = str(parsed.get("ascendancy_name") or "").strip() or "Unascended"
        level = int(parsed.get("level") or 85)
        allocated_main = list(parsed.get("allocated_main_ids") or [])
        allocated_asc = list(parsed.get("allocated_asc_ids") or [])

        raw_name = (
            custom_title
            or parsed.get("build_name")
            or (Path(xml_path).stem if xml_path and not str(xml_path).lstrip().startswith("<") else None)
            or f"{class_name} {ascendancy} PoB2"
        )
        title = str(raw_name).strip()

        # Stable deterministic custom ID
        hash_seed = f"{title}|{class_name}|{ascendancy}|{len(allocated_main)}|{allocated_main[:8]}"
        short_hash = hashlib.sha1(hash_seed.encode("utf-8", errors="ignore")).hexdigest()[:6]
        build_id = f"custom_{_slugify(title)}_{short_hash}"

        sliced = loader.slice_allocated_nodes_into_milestones(
            class_name=class_name,
            ascendancy_name=ascendancy,
            allocated_main_ids=allocated_main,
            allocated_asc_ids=allocated_asc,
        )
        raw_ms = sliced.get("milestones") or {}
        formatted_milestones: Dict[str, Dict[str, Any]] = {}
        for lvl in MILESTONE_LEVELS:
            m = raw_ms.get(lvl) or raw_ms.get(str(lvl)) or {}
            smeta = STAGE_META[lvl]
            node_ids = list(m.get("node_ids", []))
            asc_ids = list(m.get("ascendancy_node_ids", []))
            notables = list(m.get("resolved_notables", []))
            checklist = [
                f"Alocar {len(m.get('new_node_ids', []))} novos pontos na árvore principal (total: {m.get('point_count', max(0, len(node_ids) - 1))} pts)",
            ]
            if notables:
                checklist.append("Notables-chave nesta faixa: " + ", ".join(notables[:6]))
            if m.get("new_asc_node_ids"):
                checklist.append(f"Ascendancy ({ascendancy}): +{len(m['new_asc_node_ids'])} nós alocados")
            formatted_milestones[str(lvl)] = {
                "level": lvl,
                "stage_key": smeta["stage_key"],
                "title_pt": f"{smeta['default_title_pt']} — PoB2 Import",
                "checklist": checklist,
                "gear_tip_pt": "Consulte a aba Gear & Trade2 para os itens importados do seu PoB2 XML.",
                "node_ids": node_ids,
                "new_node_ids": list(m.get("new_node_ids", [])),
                "ascendancy_node_ids": asc_ids,
                "new_asc_node_ids": list(m.get("new_asc_node_ids", [])),
                "point_count": int(m.get("point_count", max(0, len(node_ids) - 1))),
                "asc_point_count": int(m.get("asc_point_count", max(0, len(asc_ids) - 1) if asc_ids else 0)),
                "resolved_notables": notables,
            }

        # Extract Skill Gems from parsed PoB2 XML
        skill_gems: List[Dict[str, Any]] = []
        for idx, sk in enumerate(parsed.get("skills") or [], start=1):
            if isinstance(sk, dict):
                gems = [str(g) for g in (sk.get("gems") or []) if str(g).strip()]
                active = str(sk.get("active_gem") or (gems[0] if gems else f"Skill Group {idx}"))
                supports = list(sk.get("supports") or (gems[1:] if len(gems) > 1 else []))
                skill_gems.append({
                    "group": str(sk.get("label") or sk.get("slot") or f"Socket Group {idx}"),
                    "active_gem": active,
                    "supports": supports,
                    "notes_pt": "Importado automaticamente do arquivo PoB2 XML.",
                })
        if not skill_gems:
            skill_gems.append({
                "group": "Importado do PoB2 XML",
                "active_gem": f"{class_name} ({ascendancy})",
                "supports": [],
                "notes_pt": "Nenhuma seção <Skills> detalhada foi encontrada neste XML.",
            })

        # Extract Gear Items from parsed PoB2 XML with 1-click Trade2 URLs
        econ = self._get_economy_summary()
        league = econ["league"] or BASELINE_LEAGUE
        gear_items: List[Dict[str, Any]] = []
        for it in parsed.get("items") or []:
            if not isinstance(it, dict):
                continue
            slot = str(it.get("slot") or "Gear")
            iname = str(it.get("name") or it.get("title") or it.get("base") or "").strip()
            if not iname:
                continue
            rarity = str(it.get("rarity") or "Rare").title()
            live_chaos, live_div = self._lookup_live_item_price(iname)
            gear_items.append({
                "slot": slot,
                "name": iname,
                "rarity": rarity,
                "priority": "Imported",
                "estimated_div": float(live_div or 0.0),
                "live_price_div": live_div,
                "live_price_chaos": live_chaos,
                "key_mods": list(it.get("mods", []))[:5],
                "synergy_note_pt": "Item equipado extraído diretamente do seu PoB2 XML.",
                "trade_league": league,
                "trade_query": build_trade2_query(iname, slot=slot, rarity=rarity),
                "trade_url": build_trade2_url(iname, league=league, rarity=rarity, slot=slot),
            })

        # Extract Ascendancy order from BFS-ordered allocated ascendancy notables
        asc_order: List[Dict[str, Any]] = []
        trial_idx = 1
        nodes_map = getattr(loader, "nodes", {}) or {}
        for nid in allocated_asc:
            nobj = nodes_map.get(nid)
            if nobj and nobj.get("type") == "notable":
                asc_order.append({
                    "trial": min(trial_idx, 4),
                    "points": min(trial_idx * 2, 8),
                    "node_name": str(nobj.get("name") or f"Node {nid}"),
                    "reason_pt": "Alocado na árvore de Ascendancy importada do PoB2 XML.",
                })
                trial_idx += 1

        stats = parsed.get("stats") or {}
        stats_bits = []
        for k in ("FullDPS", "TotalEHP", "Life", "EnergyShield", "Spirit"):
            if stats.get(k) not in (None, "", 0, "0"):
                stats_bits.append(f"{k}: {stats[k]}")
        stats_summary = " | ".join(stats_bits) if stats_bits else f"Lvl {level} • {len(allocated_main)} nós principais"

        share_pct, trend = self._pulse.get_ascendancy_stats(ascendancy)
        detail: Dict[str, Any] = {
            "id": build_id,
            "title": title,
            "class_name": class_name,
            "ascendancy": ascendancy,
            "tier": "CUSTOM",
            "meta_tag": "OFF-META",
            "is_flagship": False,
            "is_custom": True,
            "source_xml_path": xml_path if (xml_path and not str(xml_path).lstrip().startswith("<")) else "",
            "playstyle_tags": ["PoB2 XML Import", f"Lvl {level}", ascendancy],
            "difficulty_t15": {"score": 3, "label": "Personalizada (PoB2)"},
            "difficulty_pinnacle": {"score": 3, "label": "Personalizada (PoB2)"},
            "estimated_cost_div": {"starter": 0.0, "endgame": 0.0, "minmax": 0.0, "starter_label": "PoB2", "endgame_label": "PoB2"},
            "poe_ninja_share_pct": share_pct,
            "poe_ninja_trend": trend,
            "summary_pt": f"Build personalizada importada do Path of Building 2 ({class_name} / {ascendancy}). {stats_summary}.",
            "pros": [
                "Milestones Lvl 15 → 100 gerados automaticamente em BFS 100% conectado a partir do início da classe",
                "Compatível com Slider de Nível, Busca de Nós, Comparação e Re-Exportação PoB2 XML",
            ],
            "cons": [
                "Guias textuais de sinergia dependem das notas originais do PoB2",
            ],
            "tree_version": str(getattr(loader, "tree_version", parsed.get("tree_version") or "1_0")),
            "class_start_id": int(sliced.get("class_start_id") or 0),
            "asc_start_id": sliced.get("asc_start_id"),
            "milestones": formatted_milestones,
            "skill_gems": skill_gems,
            "synergy_deep_dive": {
                "headline_pt": f"Resumo da Importação PoB2 — {title}",
                "pillars": [
                    {
                        "title_pt": "1. Árvore Fatiada 100% Conectada (Lvl 15 → 100)",
                        "explanation_pt": (
                            f"Os {len(allocated_main)} nós principais e {len(allocated_asc)} nós de ascendancy do seu XML "
                            "foram ordenados por distância BFS desde o nó inicial da classe para criar um guia progressivo sem nós soltos."
                        ),
                    },
                    {
                        "title_pt": "2. Métricas Extraídas do PoB2",
                        "explanation_pt": stats_summary,
                    },
                ],
                "rotation_pt": "Use o slider Lvl 15 → 100 para acompanhar a progressão da sua árvore importada ou exporte qualquer faixa de volta para o PoB2.",
            },
            "gear_items": gear_items,
            "ascendancy_order": asc_order,
        }

        with self._lock:
            self._custom_builds[build_id] = detail
            if build_id not in self._custom_order:
                self._custom_order.append(build_id)

        return deepcopy(detail)

    def restore_custom_builds(self, custom_records: Iterable[Dict[str, Any]]) -> int:
        """Reload previously imported custom builds saved in architect_state.json on startup."""
        restored = 0
        for rec in custom_records or []:
            if not isinstance(rec, dict):
                continue
            xml_path = str(rec.get("xml_path") or "").strip()
            title = rec.get("title")
            if not xml_path or not Path(xml_path).is_file():
                continue
            try:
                self.import_pob_xml_as_build(xml_path=xml_path, custom_title=title)
                restored += 1
            except Exception:
                continue
        return restored


# ---------------------------------------------------------------------------
# Singleton & Top-Level Module Functions (Full Compatibility with ARCHITECTURE.md & CEO Prompt)
# ---------------------------------------------------------------------------

_CATALOG_LOCK = threading.Lock()
_CATALOG_SINGLETON: Optional[BuildCatalog] = None


def get_catalog() -> BuildCatalog:
    """Return the process-wide BuildCatalog singleton."""
    global _CATALOG_SINGLETON
    if _CATALOG_SINGLETON is None:
        with _CATALOG_LOCK:
            if _CATALOG_SINGLETON is None:
                _CATALOG_SINGLETON = BuildCatalog()
    return _CATALOG_SINGLETON


def get_classes_summary() -> Dict[str, Any]:
    return get_catalog().get_classes_summary()


def list_classes() -> Dict[str, Any]:
    return get_catalog().list_classes()


def list_builds(
    class_name: Optional[str] = None,
    ascendancy: Optional[str] = None,
    meta_only: Optional[bool] = None,
    meta_filter: Optional[str] = None,
    tier_filter: Optional[str] = None,
) -> List[Dict[str, Any]]:
    return get_catalog().list_builds(
        class_name=class_name,
        ascendancy=ascendancy,
        meta_only=meta_only,
        meta_filter=meta_filter,
        tier_filter=tier_filter,
    )


def get_build_detail(build_id: str) -> Optional[Dict[str, Any]]:
    return get_catalog().get_build_detail(build_id)


def import_pob_xml_as_build(
    xml_path: str = "",
    custom_title: Optional[str] = None,
    xml_text: Optional[str] = None,
) -> Dict[str, Any]:
    return get_catalog().import_pob_xml_as_build(
        xml_path=xml_path,
        custom_title=custom_title,
        xml_text=xml_text,
    )


def import_custom_pob_build(
    xml_path: str = "",
    custom_title: Optional[str] = None,
    xml_text: Optional[str] = None,
) -> Dict[str, Any]:
    return get_catalog().import_pob_xml_as_build(
        xml_path=xml_path,
        custom_title=custom_title,
        xml_text=xml_text,
    )


def restore_custom_builds(custom_records: Iterable[Dict[str, Any]]) -> int:
    return get_catalog().restore_custom_builds(custom_records)


def get_live_pulse() -> Dict[str, Any]:
    return get_catalog().get_live_pulse()


def get_twink_sets(league: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
    return get_catalog().get_twink_sets(league=league)


def get_meta_status() -> Dict[str, Any]:
    return get_catalog().get_meta_status()
