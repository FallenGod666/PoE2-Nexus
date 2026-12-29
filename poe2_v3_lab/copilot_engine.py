"""
PoE2 Nexus Lab — Live Session Co-Pilot Engine (Pilar 2).

100% ToS-Safe, thread-safe real-time session tracker, break-even calculator,
poe.ninja drop pricer, Waystone & Clipboard triage analyzer, Anti-Scam trade
whisper guard, Death Autopsy advisor, 7-trigger Simulation Deck, and SSE pub/sub.

Read-only integration with v2.6.0 (`poe2_farm_hub.economy_live`,
`poe2_farm_hub.mechanics_data`, `execution.waystone_analyzer`) — NEVER modifies
any v2.6.0 file and NEVER blocks HTTP threads on network I/O.
"""

from __future__ import annotations

import copy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import queue
import re
import sys
import threading
import time
from typing import Any, Dict, List, Optional, Tuple, Union
import uuid

# Ensure workspace root is importable in dev mode (NEVER insert _LAB_DIR onto sys.path,
# so `poe2_v3_lab/server.py` can never shadow `poe2_farm_hub/server.py`!)
_LAB_DIR = Path(__file__).resolve().parent
_WORKSPACE_ROOT = _LAB_DIR.parent
if not getattr(sys, "frozen", False) and str(_WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(_WORKSPACE_ROOT))

from poe2_v3_lab.client_log_watcher import (
    ClientLogWatcher,
    classify_zone,
    detect_client_txt_path,
    parse_client_log_line,
)

# Optional read-only v2.6.0 imports (defensively wrapped)
try:
    from poe2_farm_hub import economy_live as _economy_live  # type: ignore
except Exception:
    try:
        import economy_live as _economy_live  # type: ignore
    except Exception:
        _economy_live = None

try:
    from poe2_farm_hub import mechanics_data as _mechanics_data  # type: ignore
except Exception:
    try:
        import mechanics_data as _mechanics_data  # type: ignore
    except Exception:
        _mechanics_data = None

try:
    from execution import waystone_analyzer as _waystone_analyzer  # type: ignore
except Exception:
    _waystone_analyzer = None


# ---------------------------------------------------------------------------
# Constants, Canonical Mechanics & Offline Baseline Tables
# ---------------------------------------------------------------------------

CANONICAL_MECHANICS: Tuple[Tuple[str, str, float], ...] = (
    ("ritual", "Ritual", 12.0),
    ("breach", "Breach", 11.2),
    ("delirium", "Delirium", 10.5),
    ("vaal_temple", "Vaal Temple", 10.2),
    ("abyss", "Abyss", 9.8),
    ("tablets_boss_rush", "Tablets & Boss Rush", 9.5),
    ("trials", "Trials (Sekhemas & Chaos)", 8.4),
    ("expedition", "Expedition", 7.6),
)

MECHANIC_ALIASES: Dict[str, str] = {
    "boss_rush": "tablets_boss_rush",
    "tablets_and_boss_rush": "tablets_boss_rush",
    "temple": "vaal_temple",
}

DEFAULT_LEAGUE = "Conquerors of Wraeclast"
DEFAULT_DIVINE_TO_CHAOS = 105.0
DEFAULT_DIVINE_TO_EXALTED = 120.0

# Offline/baseline fallback values in Divines for common PoE 2 items/currency
# (used ONLY when live poe.ninja snapshot has no price for the item).
_BASELINE_PRICES_DIV: Dict[str, Tuple[str, float]] = {
    "divine orb": ("Divine Orb", 1.0),
    "divine": ("Divine Orb", 1.0),
    "mirror of kalandra": ("Mirror of Kalandra", 320.0),
    "mirror": ("Mirror of Kalandra", 320.0),
    "hinekora's lock": ("Hinekora's Lock", 45.0),
    "perfect jeweller's orb": ("Perfect Jeweller's Orb", 2.6),
    "greater jeweller's orb": ("Greater Jeweller's Orb", 0.35),
    "lesser jeweller's orb": ("Lesser Jeweller's Orb", 0.02),
    "fracturing orb": ("Fracturing Orb", 1.8),
    "orb of annulment": ("Orb of Annulment", 0.18),
    "annulment orb": ("Orb of Annulment", 0.18),
    "orb of chance": ("Orb of Chance", 0.04),
    "vaal orb": ("Vaal Orb", 0.02),
    "gemcutter's prism": ("Gemcutter's Prism", 0.08),
    "regal orb": ("Regal Orb", 0.01),
    "orb of alchemy": ("Orb of Alchemy", 0.01),
    "alchemy orb": ("Orb of Alchemy", 0.01),
    "an audience with the king": ("An Audience with the King", 2.8),
    "audience with the king": ("An Audience with the King", 2.8),
    "omen of whittling": ("Omen of Whittling", 4.5),
    "omen of sinistral erasure": ("Omen of Sinistral Erasure", 3.2),
    "omen of dextral erasure": ("Omen of Dextral Erasure", 3.0),
    "omen of sinistral annulment": ("Omen of Sinistral Annulment", 2.4),
    "omen of dextral annulment": ("Omen of Dextral Annulment", 2.4),
    "omen of amelioration": ("Omen of Amelioration", 0.35),
    "omen of corruption": ("Omen of Corruption", 0.25),
    "breachstone": ("Breachstone", 0.9),
    "simulacrum": ("Simulacrum", 1.2),
    "faded crisis fragment": ("Faded Crisis Fragment", 1.1),
    "ancient crisis fragment": ("Ancient Crisis Fragment", 1.1),
    "weathered crisis fragment": ("Weathered Crisis Fragment", 1.1),
    "crisis fragment": ("Weathered Crisis Fragment", 1.1),
    "cowardly fate": ("Cowardly Fate", 0.5),
    "deadly fate": ("Deadly Fate", 0.5),
    "victorious fate": ("Victorious Fate", 0.5),
    "distilled isolation": ("Distilled Isolation", 1.8),
    "concentrated liquid isolation": ("Concentrated Liquid Isolation", 1.8),
    "distilled suffering": ("Distilled Suffering", 0.7),
    "concentrated liquid suffering": ("Concentrated Liquid Suffering", 0.7),
    "distilled fear": ("Distilled Fear", 0.35),
    "concentrated liquid fear": ("Concentrated Liquid Fear", 0.35),
    "distilled paranoia": ("Distilled Paranoia", 0.12),
    "liquid paranoia": ("Liquid Paranoia", 0.12),
    "distilled greed": ("Distilled Greed", 0.08),
    "soul core of azcapa": ("Soul Core of Azcapa", 1.6),
    "soul core of citaqualotl": ("Soul Core of Citaqualotl", 0.4),
    "architect's orb": ("Architect's Orb", 1.4),
    "vaal cultivation orb": ("Vaal Cultivation Orb", 0.9),
    "exotic coinage": ("Exotic Coinage", 0.14),
    "expedition logbook": ("Expedition Logbook", 0.35),
    "ingenuity": ("Ingenuity", 14.0),
    "astramentis": ("Astramentis", 85.0),
    "headhunter": ("Headhunter", 38.0),
    "dream fragments": ("Dream Fragments", 22.0),
    "temporalis": ("Temporalis", 95.0),
    "hand of wisdom and action": ("Hand of Wisdom and Action", 3.5),
    "kalandra's touch": ("Kalandra's Touch", 28.0),
    "polcirkeln": ("Polcirkeln", 0.45),
    "thief's torment": ("Thief's Torment", 0.6),
    "breach splinter": ("Breach Splinter", 0.003),
    "simulacrum splinter": ("Simulacrum Splinter", 0.004),
    "adaptive catalyst": ("Adaptive Catalyst", 0.075),
}

# Realistic default build defenses matching Pilar 1 Demo Assassin (Blade of Night Lvl 84)
_DEFAULT_BUILD_DEFENSES: Dict[str, Any] = {
    "build_name": "Demo: Assassin (Blade of Night Lvl 84)",
    "life": 2140,
    "es": 860,
    "ehp": 19400.0,
    "resistances": {"fire": 75, "cold": 75, "lightning": 68, "chaos": 14},
    "max_hits": {"phys": 7200, "fire": 14800, "cold": 14800, "lightning": 11200, "chaos": 3650},
}

_SIM_MAPS: Tuple[str, ...] = (
    "Savannah (Tier 15)",
    "Sandspit (Tier 15)",
    "Blooming Field (Tier 16)",
    "Iron Citadel (Tier 16)",
)

_SIM_JACKPOTS: Tuple[Tuple[str, int], ...] = (
    ("An Audience with the King", 1),
    ("Divine Orb", 2),
    ("Omen of Whittling", 1),
    ("Faded Crisis Fragment", 2),
)

_DEADLY_SIM_WAYSTONE = (
    "Item Class: Waystones\n"
    "Rarity: Rare\n"
    "Cataclysmic Passage\n"
    "Waystone (Tier 15)\n"
    "--------\n"
    "Waystone Tier: 15\n"
    "Waystone Drop Chance: +185% (augmented)\n"
    "Item Quantity: +34%\n"
    "Monster Pack Size: +28%\n"
    "Revives Available: 0\n"
    "--------\n"
    "Players have -12% to all Maximum Resistances\n"
    "Monster Damage Penetrates 18% Elemental Resistances\n"
    "Monsters gain 45% of their Physical Damage as Extra Chaos Damage\n"
    "Monsters have 30% increased Attack, Cast and Movement Speed\n"
    "Area contains 4 additional Packs of Monsters\n"
    "--------\n"
    "Corrupted\n"
)


# ---------------------------------------------------------------------------
# Standalone Waystone Mod Fallback Rules (used alongside execution.waystone_analyzer)
# ---------------------------------------------------------------------------

# (regex, severity, risk_points, tag, reason_pt)
_FALLBACK_WAYSTONE_RULES: Tuple[Tuple[re.Pattern[str], str, int, str, str], ...] = (
    (
        re.compile(r"(?:max(?:imum)?\s+(?:player\s+)?resistances?|-\d+%\s*(?:to\s+all\s+)?max(?:imum)?\s+res)", re.IGNORECASE),
        "fatal",
        45,
        "ele_vuln",
        "Reduz seu teto de resistências elementais (ex: 75% → 63% = ~50% mais dano sofrido!).",
    ),
    (
        re.compile(r"(?:penetrat(?:es?|ion)\s+\d*%?\s*(?:of\s+)?(?:elemental|fire|cold|lightning)|elemental\s+penetration)", re.IGNORECASE),
        "fatal",
        45,
        "ele_vuln",
        "Penetração Elemental ignora overcap de resistência e pode dobrar o dano recebido!",
    ),
    (
        re.compile(r"(?:cannot\s+regenerate|less\s+recovery\s+rate)", re.IGNORECASE),
        "fatal",
        42,
        "no_sustain",
        "Corta regeneração, cura de frascos, leech e recarga de Energy Shield.",
    ),
    (
        re.compile(r"(?:cannot\s+be\s+leeched\s+from)", re.IGNORECASE),
        "fatal",
        40,
        "no_sustain",
        "Desativa totalmente Life Leech e Mana Leech contra os monstros.",
    ),
    (
        re.compile(r"(?:reflect\s+\d+%\s+of\s+(?:physical|elemental))", re.IGNORECASE),
        "fatal",
        48,
        "reflect",
        "Devolve dano diretamente ao atacar — risco de morte instantânea.",
    ),
    (
        re.compile(r"(?:cursed\s+with\s+temporal\s+chains)", re.IGNORECASE),
        "high",
        36,
        "slow",
        "Temporal Chains desacelera movimento, ataque e cast durante todo o mapa.",
    ),
    (
        re.compile(r"(?:extra\s+(?:damage\s+as\s+)?chaos|as\s+extra\s+chaos)", re.IGNORECASE),
        "high",
        32,
        "extra_chaos",
        "Adiciona dano de Chaos em todos os hits — letal se sua Chaos Res estiver abaixo de 50%.",
    ),
    (
        re.compile(r"(?:cursed\s+with\s+elemental\s+weakness)", re.IGNORECASE),
        "high",
        30,
        "ele_vuln",
        "Elemental Weakness derruba resistências elementais sem overcap adequado.",
    ),
    (
        re.compile(r"(?:extra\s+(?:physical\s+)?damage\s+as\s+(?:fire|cold|lightning)|as\s+extra\s+(?:fire|cold|lightning))", re.IGNORECASE),
        "high",
        26,
        "extra_ele",
        "Adiciona grande dano elemental extra em todos os ataques dos monstros.",
    ),
    (
        re.compile(r"(?:critical\s+(?:hit|strike)\s+chance|critical\s+(?:strike\s+multiplier|damage\s+bonus))", re.IGNORECASE),
        "high",
        28,
        "crit",
        "Monstros criticam com frequência/multiplicador elevado — alto risco de one-shot.",
    ),
    (
        re.compile(r"(?:increased\s+attack,\s*cast\s+and\s+movement\s+speed|increased\s+monster\s+(?:attack|cast|movement)\s+speed)", re.IGNORECASE),
        "high",
        26,
        "speed",
        "Monstros muito mais rápidos — difícil reagir a slams e packs raros.",
    ),
    (
        re.compile(r"(?:additional\s+projectiles|chain\s+\d+\s+additional\s+times)", re.IGNORECASE),
        "high",
        26,
        "proj",
        "Chuva de projéteis extras — risco de shotgun em corredores e bosses.",
    ),
    (
        re.compile(r"(?:increased\s+monster\s+damage|unique\s+boss\s+deals\s+\d+%\s+increased\s+damage)", re.IGNORECASE),
        "high",
        25,
        "monster_dmg",
        "Aumenta diretamente o dano bruto de todos os monstros e bosses.",
    ),
    (
        re.compile(r"(?:less\s+armour|less\s+evasion|less\s+energy\s+shield|reduced\s+chance\s+to\s+block)", re.IGNORECASE),
        "high",
        28,
        "def_cut",
        "Reduz severamente suas camadas defensivas principais.",
    ),
    (
        re.compile(r"(?:(?:burning|ignited)\s+ground|shocked\s+ground|mana\s+siphoning\s+ground)", re.IGNORECASE),
        "high",
        26,
        "ground_dot",
        "Chão elemental perigoso — trava recarga de ES ou amplifica dano recebido.",
    ),
    (
        re.compile(r"(?:more\s+monster\s+life|monster\s+elemental\s+resistances|extra\s+maximum\s+energy\s+shield)", re.IGNORECASE),
        "medium",
        14,
        "tanky",
        "Monstros mais resistentes — lutas mais longas aumentam exposição a risco.",
    ),
    (
        re.compile(r"(?:reduced\s+flask\s+charges|chilled\s+ground|desecrated\s+ground|enfeeble)", re.IGNORECASE),
        "medium",
        16,
        "debuff",
        "Modificador incômodo que exige atenção redobrada em packs.",
    ),
)

_SAFE_WAYSTONE_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(r"(?:additional\s+packs|magic\s+monsters|rare\s+monsters|pack\s+size)", re.IGNORECASE),
    re.compile(r"(?:item\s+quantity|item\s+rarity|waystone\s+drop\s+chance)", re.IGNORECASE),
    re.compile(r"(?:additional\s+(?:magic|rare)\s+chest|increased\s+experience|grant\s+\d+%\s+increased\s+experience)", re.IGNORECASE),
)

_WAYSTONE_HINT_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(r"item\s+class:\s*waystones", re.IGNORECASE),
    re.compile(r"waystone\s+tier\s*:", re.IGNORECASE),
    re.compile(r"waystone\s*\(tier\s*\d+\)", re.IGNORECASE),
    re.compile(r"waystone\s+drop\s+chance", re.IGNORECASE),
)

_MAP_MOD_INDICATOR_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(r"monsters\s+(?:deal|gain|have|fire|cannot|reflect|break|inflict)", re.IGNORECASE),
    re.compile(r"players\s+(?:have|are|cannot|gain)", re.IGNORECASE),
    re.compile(r"area\s+(?:has\s+patches|contains)", re.IGNORECASE),
    re.compile(r"map\s+(?:has|bosses|contains)", re.IGNORECASE),
    re.compile(r"elemental\s+penetration|maximum\s+(?:player\s+)?resistances|extra\s+chaos", re.IGNORECASE),
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _norm_key(text: str) -> str:
    s = (text or "").strip().lower()
    s = s.replace("\u2019", "'").replace("\u2018", "'")
    return re.sub(r"\s+", " ", s)


def _break_even_status(pct: float) -> str:
    """Follow ARCHITECTURE.md: <75% crimson, 75-99.9% gold, >=100% emerald."""
    if pct >= 100.0:
        return "emerald"
    if pct >= 75.0:
        return "gold"
    return "crimson"


# ---------------------------------------------------------------------------
# CopilotEngine
# ---------------------------------------------------------------------------


class CopilotEngine:
    """
    Thread-safe real-time PoE 2 Session Co-Pilot Engine.

    Manages:
    - Passive `ClientLogWatcher` lifecycle & zone/combat-pause state
    - Live farming session metrics, Break-Even bar & Realized vs Meta Div/h
    - `poe.ninja` drop pricing with instant offline baseline fallback
    - Waystone & Clipboard instant triage (`RUN`/`REROLL` or live price check)
    - Instant Death Autopsy correlated with active Waystone & PoB2 defenses
    - Anti-Scam Live Trade Whisper Analyzer
    - 7-trigger 1-click Simulation Deck
    - Bounded thread-safe SSE pub/sub queues + atomic state persistence
    """

    def __init__(self, state_path: Optional[Union[str, Path]] = None) -> None:
        self._lock = threading.RLock()
        self._sub_lock = threading.Lock()
        self._subscribers: List[queue.Queue] = []
        self._state_path: Optional[Path] = Path(state_path) if state_path else None

        # Watcher & Zone state
        detected_path = detect_client_txt_path()
        self._watcher = ClientLogWatcher(on_event=self._on_log_event, poll_interval=0.12)
        self._client_txt_path: Optional[str] = detected_path
        self._zone_name: str = "Dreadnought Hideout"
        self._zone_type: str = "HIDEOUT"
        self._bot_should_pause: bool = True
        self._zone_entered_mono: float = time.monotonic()
        self._accumulated_hideout_seconds: float = 0.0
        self._accumulated_map_seconds: float = 0.0
        self._completed_map_durations: List[int] = []
        self._last_map_name: str = "Savannah (Tier 15)"

        # Session configuration & stats
        self._mechanic_id: str = "ritual"
        self._target_maps: int = 20
        self._investment_div: float = 5.0
        self._target_map_seconds: int = 240
        self._maps_run: int = 0
        self._gross_div: float = 0.0
        self._drops_log: List[dict] = []

        # Per-mechanic realized tracking for Realized vs Meta comparison
        self._mech_stats: Dict[str, Dict[str, float]] = {
            mid: {"maps": 0.0, "map_seconds": 0.0, "gross_div": 0.0}
            for mid, _, _ in CANONICAL_MECHANICS
        }

        # Feeds & Triage
        self._death_autopsies: List[dict] = []
        self._whisper_alerts: List[dict] = []
        self._last_waystone: Optional[dict] = None
        self._active_build_defenses: Dict[str, Any] = copy.deepcopy(_DEFAULT_BUILD_DEFENSES)

        # Simulation cycling counters
        self._sim_map_idx: int = 0
        self._sim_jackpot_idx: int = 0

        # Non-blocking economy background refresh kick-off
        if _economy_live is not None:
            try:
                _economy_live.start_background_refresh_if_needed()
            except Exception:
                pass

        if self._state_path is not None and self._state_path.is_file():
            self.load_state(self._state_path)

    # ------------------------------------------------------------------
    # Economy & Mechanics Read-Only Helpers (Never block network)
    # ------------------------------------------------------------------

    def _get_economy_info(self) -> dict:
        if _economy_live is not None:
            try:
                snap = _economy_live.get_snapshot()
                return {
                    "league": str(snap.get("league") or DEFAULT_LEAGUE),
                    "divine_to_chaos": round(float(snap.get("divine_to_chaos") or DEFAULT_DIVINE_TO_CHAOS), 2),
                    "divine_to_exalted": round(float(snap.get("divine_to_exalted") or DEFAULT_DIVINE_TO_EXALTED), 2),
                    "status": str(snap.get("economy_status") or "baseline"),
                }
            except Exception:
                pass
        return {
            "league": DEFAULT_LEAGUE,
            "divine_to_chaos": DEFAULT_DIVINE_TO_CHAOS,
            "divine_to_exalted": DEFAULT_DIVINE_TO_EXALTED,
            "status": "baseline",
        }

    def _get_meta_mechanics_map(self) -> Dict[str, Tuple[str, float]]:
        meta: Dict[str, Tuple[str, float]] = {
            mid: (name, dph) for mid, name, dph in CANONICAL_MECHANICS
        }
        if _mechanics_data is not None:
            try:
                ranked = _mechanics_data.get_all_mechanics_ranked()
                for entry in ranked:
                    mid = str(entry.get("id") or "")
                    if mid in meta:
                        name = str(entry.get("name") or meta[mid][0])
                        dph = float(entry.get("live_div_per_hour") or entry.get("base_div_per_hour") or meta[mid][1])
                        meta[mid] = (name, round(dph, 1))
            except Exception:
                pass
        return meta

    def _resolve_item_price(self, item_name: str) -> Tuple[Optional[float], Optional[float], str, str]:
        """
        Resolve `(chaos, divine, source, display_name)` for an item.
        `source` is `"poe.ninja"` when found in live/cached economy_live,
        otherwise `"estimate"` when matched in offline baseline.
        """
        cleaned = (item_name or "").strip()
        if not cleaned:
            return None, None, "estimate", ""

        econ = self._get_economy_info()
        div_to_chaos = econ["divine_to_chaos"] or DEFAULT_DIVINE_TO_CHAOS
        div_to_ex = econ["divine_to_exalted"] or DEFAULT_DIVINE_TO_EXALTED

        # 1. Live / cached poe.ninja lookup
        if _economy_live is not None:
            try:
                live_chaos, live_div = _economy_live.lookup_price(cleaned)
                if live_chaos is not None and live_div is not None and (live_chaos > 0 or live_div > 0):
                    # Ensure exact 1.0 Div for Divine Orb
                    if _norm_key(cleaned) in ("divine orb", "divine"):
                        return round(div_to_chaos, 2), 1.0, "poe.ninja", "Divine Orb"
                    return round(float(live_chaos), 2), round(float(live_div), 4), "poe.ninja", cleaned
            except Exception:
                pass

        # 2. Direct currency rate conversions
        nk = _norm_key(cleaned)
        if nk in ("chaos orb", "chaos", "c"):
            return 1.0, round(1.0 / div_to_chaos, 4), "estimate", "Chaos Orb"
        if nk in ("exalted orb", "exalted", "exalt", "ex"):
            ex_div = 1.0 / div_to_ex
            return round(ex_div * div_to_chaos, 2), round(ex_div, 4), "estimate", "Exalted Orb"

        # 3. Baseline fallback table (exact, singular/plural, or article-stripped)
        hit = _BASELINE_PRICES_DIV.get(nk)
        if hit is None and nk.endswith("s"):
            hit = _BASELINE_PRICES_DIV.get(nk[:-1])
        if hit is None and nk.startswith(("an ", "a ", "the ")):
            stripped = re.sub(r"^(?:an?|the)\s+", "", nk)
            hit = _BASELINE_PRICES_DIV.get(stripped)
        if hit is None:
            hit = _BASELINE_PRICES_DIV.get(f"an {nk}")

        if hit is not None:
            display_name, div_val = hit
            chaos_val = round(div_val * div_to_chaos, 2)
            return chaos_val, round(div_val, 4), "estimate", display_name

        return None, None, "estimate", cleaned

    def _convert_offer_to_div(self, amount: float, currency: str) -> float:
        econ = self._get_economy_info()
        div_to_chaos = econ["divine_to_chaos"] or DEFAULT_DIVINE_TO_CHAOS
        div_to_ex = econ["divine_to_exalted"] or DEFAULT_DIVINE_TO_EXALTED

        cur = _norm_key(currency)
        if cur in ("div", "divine", "divines", "divine orb", "divine orbs", "orbe divino", "orbes divinos"):
            return float(amount)
        if cur in ("c", "chaos", "chaos orb", "chaos orbs", "orbe do caos", "orbes do caos"):
            return float(amount) / div_to_chaos
        if cur in ("ex", "exa", "exalt", "exalted", "exalted orb", "exalted orbs", "orbe exaltado", "orbes exaltados"):
            return float(amount) / div_to_ex
        if "mirror" in cur or "espelho" in cur:
            return float(amount) * 320.0

        # Fallback: try resolving the currency item itself
        _, unit_div, _, _ = self._resolve_item_price(currency)
        if unit_div and unit_div > 0:
            return float(amount) * float(unit_div)
        # Default to chaos if ambiguous short token
        return float(amount) / div_to_chaos

    # ------------------------------------------------------------------
    # State Snapshot Construction (Thread-Safe, Exact ARCHITECTURE.md Schema)
    # ------------------------------------------------------------------

    def _build_state_unlocked(self) -> dict:
        now_mono = time.monotonic()
        elapsed_current = max(0.0, now_mono - self._zone_entered_mono)

        in_map_seconds = int(elapsed_current) if self._zone_type == "MAP" else 0
        total_hideout_seconds = int(
            self._accumulated_hideout_seconds
            + (elapsed_current if self._zone_type in ("HIDEOUT", "TOWN") else 0.0)
        )

        # Average map time
        if self._completed_map_durations:
            avg_map_seconds = int(round(sum(self._completed_map_durations) / len(self._completed_map_durations)))
        elif in_map_seconds >= 15:
            avg_map_seconds = in_map_seconds
        else:
            avg_map_seconds = 0

        # Effective elapsed mapping seconds for Div/h projection
        actual_map_seconds = self._accumulated_map_seconds + (elapsed_current if self._zone_type == "MAP" else 0.0)
        if self._gross_div > 0:
            if actual_map_seconds >= 30.0:
                effective_seconds = actual_map_seconds
            else:
                # Prevent unrealistic 99999 Div/h spikes during rapid simulated events
                effective_maps = max(1, self._maps_run)
                per_map_est = avg_map_seconds if avg_map_seconds >= 30 else self._target_map_seconds
                effective_seconds = float(effective_maps * max(60, per_map_est))
            realized_div_per_hour = round(self._gross_div / (effective_seconds / 3600.0), 2)
        else:
            realized_div_per_hour = 0.0

        gross_div = round(self._gross_div, 2)
        investment_div = round(self._investment_div, 2)
        net_div = round(gross_div - investment_div, 2)
        if investment_div > 0:
            break_even_pct = round(min(999.9, (gross_div / investment_div) * 100.0), 1)
        else:
            break_even_pct = 100.0 if gross_div > 0 else 0.0
        be_status = _break_even_status(break_even_pct)

        meta_map = self._get_meta_mechanics_map()
        mech_name = meta_map.get(self._mechanic_id, (self._mechanic_id.title(), 10.0))[0]

        # Build realized_vs_meta array across all 8 canonical mechanics
        realized_vs_meta: List[dict] = []
        for mid, default_name, default_dph in CANONICAL_MECHANICS:
            m_name, meta_dph = meta_map.get(mid, (default_name, default_dph))
            ms = self._mech_stats.get(mid, {"maps": 0.0, "map_seconds": 0.0, "gross_div": 0.0})
            m_maps = int(ms.get("maps", 0.0))
            m_gross = float(ms.get("gross_div", 0.0))
            m_secs = float(ms.get("map_seconds", 0.0))
            if mid == self._mechanic_id and self._zone_type == "MAP":
                m_secs += elapsed_current

            if m_gross > 0:
                if m_secs >= 30.0:
                    eff = m_secs
                else:
                    eff = float(max(1, m_maps) * max(60, self._target_map_seconds))
                m_realized_dph = round(m_gross / (eff / 3600.0), 2)
            else:
                m_realized_dph = 0.0

            realized_vs_meta.append(
                {
                    "mechanic_id": mid,
                    "name": m_name,
                    "realized_div_h": m_realized_dph,
                    "meta_div_h": round(float(meta_dph), 1),
                    "maps_count": m_maps,
                }
            )
        realized_vs_meta.sort(key=lambda r: (-r["meta_div_h"], r["mechanic_id"]))

        path_exists = bool(self._client_txt_path and os.path.isfile(self._client_txt_path))

        return {
            "timestamp": _utc_now_iso(),
            "economy": self._get_economy_info(),
            "watcher": {
                "active": self._watcher.is_running,
                "client_txt_path": self._client_txt_path,
                "path_exists": path_exists,
                "zone_name": self._zone_name,
                "zone_type": self._zone_type,
                "bot_should_pause": self._bot_should_pause,
                "in_map_seconds": in_map_seconds,
                "total_hideout_seconds": total_hideout_seconds,
            },
            "session": {
                "mechanic_id": self._mechanic_id,
                "mechanic_name": mech_name,
                "maps_run": self._maps_run,
                "target_maps": self._target_maps,
                "investment_div": investment_div,
                "gross_div": gross_div,
                "net_div": net_div,
                "break_even_pct": break_even_pct,
                "break_even_status": be_status,
                "realized_div_per_hour": realized_div_per_hour,
                "avg_map_seconds": avg_map_seconds,
                "target_map_seconds": self._target_map_seconds,
                "drops_log": copy.deepcopy(self._drops_log),
            },
            "realized_vs_meta": realized_vs_meta,
            "death_autopsies": copy.deepcopy(self._death_autopsies),
            "whisper_alerts": copy.deepcopy(self._whisper_alerts),
            "last_waystone": copy.deepcopy(self._last_waystone),
            "active_build_defenses": copy.deepcopy(self._active_build_defenses),
        }

    def get_state(self) -> dict:
        with self._lock:
            return self._build_state_unlocked()

    # ------------------------------------------------------------------
    # SSE Pub/Sub (Bounded Non-Blocking Queues)
    # ------------------------------------------------------------------

    def subscribe(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=32)
        with self._sub_lock:
            self._subscribers.append(q)
        return q

    def unsubscribe(self, q: queue.Queue) -> None:
        with self._sub_lock:
            try:
                self._subscribers.remove(q)
            except ValueError:
                pass

    def _broadcast(self, state: Optional[dict] = None) -> None:
        payload = state if state is not None else self.get_state()
        with self._sub_lock:
            subs = list(self._subscribers)
        for q in subs:
            try:
                q.put_nowait(payload)
            except queue.Full:
                try:
                    q.get_nowait()
                except queue.Empty:
                    pass
                try:
                    q.put_nowait(payload)
                except queue.Full:
                    pass

    def _maybe_persist(self) -> None:
        if self._state_path is not None:
            self.save_state(self._state_path)

    # ------------------------------------------------------------------
    # Watcher Control & Event Dispatch
    # ------------------------------------------------------------------

    def start_watching(self, path: Optional[str] = None) -> dict:
        with self._lock:
            target = (path or "").strip() if path else (self._client_txt_path or detect_client_txt_path())
            started, resolved = self._watcher.start(target)
            if resolved:
                self._client_txt_path = resolved
            elif target:
                self._client_txt_path = target
            state = self._build_state_unlocked()
        self._broadcast(state)
        return state

    def stop_watching(self) -> dict:
        with self._lock:
            self._watcher.stop()
            state = self._build_state_unlocked()
        self._broadcast(state)
        return state

    def _on_log_event(self, event: dict) -> None:
        etype = event.get("type")
        state: Optional[dict] = None
        with self._lock:
            if etype == "zone_enter":
                self._handle_zone_enter_unlocked(
                    zone_name=str(event.get("zone_name") or "Unknown"),
                    zone_type=str(event.get("zone_type") or "UNKNOWN"),
                    simulated=False,
                )
                state = self._build_state_unlocked()
            elif etype == "death":
                self._record_death_unlocked(
                    character=str(event.get("character") or "Você"),
                    zone_override=None,
                )
                state = self._build_state_unlocked()
            elif etype == "whisper":
                self._record_whisper_unlocked(
                    player=str(event.get("player") or "Desconhecido"),
                    item_name=str(event.get("item_name") or ""),
                    offer_amount=float(event.get("offer_amount") or 0.0),
                    offer_currency=str(event.get("offer_currency") or "Chaos Orb"),
                    item_quantity=int(event.get("item_quantity") or 1),
                )
                state = self._build_state_unlocked()

        if state is not None:
            self._broadcast(state)
            self._maybe_persist()

    def _handle_zone_enter_unlocked(
        self,
        zone_name: str,
        zone_type: str,
        simulated: bool = False,
    ) -> None:
        now_mono = time.monotonic()
        elapsed = max(0.0, now_mono - self._zone_entered_mono)
        prev_type = self._zone_type
        prev_name = self._zone_name

        # Close out timing for previous zone
        if prev_type == "MAP" and zone_type != "MAP":
            if simulated and elapsed < 15.0:
                duration = max(90, int(round(self._target_map_seconds * 0.88)))
            else:
                duration = max(1, int(round(elapsed)))
            self._completed_map_durations.append(duration)
            if len(self._completed_map_durations) > 200:
                self._completed_map_durations = self._completed_map_durations[-200:]
            self._accumulated_map_seconds += float(duration)
            ms = self._mech_stats.setdefault(
                self._mechanic_id, {"maps": 0.0, "map_seconds": 0.0, "gross_div": 0.0}
            )
            ms["map_seconds"] = float(ms.get("map_seconds", 0.0)) + float(duration)
        elif prev_type in ("HIDEOUT", "TOWN") and zone_type == "MAP":
            self._accumulated_hideout_seconds += elapsed

        # Count new map entry
        if zone_type == "MAP" and (prev_type != "MAP" or zone_name != prev_name):
            self._maps_run += 1
            self._last_map_name = zone_name
            ms = self._mech_stats.setdefault(
                self._mechanic_id, {"maps": 0.0, "map_seconds": 0.0, "gross_div": 0.0}
            )
            ms["maps"] = float(ms.get("maps", 0.0)) + 1.0

        self._zone_name = zone_name
        self._zone_type = zone_type
        # Per ARCHITECTURE.md: True when zone_type == "MAP" (zero-distraction combat guard!)
        self._bot_should_pause = zone_type in ("HIDEOUT", "TOWN")
        self._zone_entered_mono = now_mono

    # ------------------------------------------------------------------
    # Session Configuration, Reset & Drop Logging
    # ------------------------------------------------------------------

    def configure_session(
        self,
        mechanic_id: str,
        target_maps: int = 20,
        investment_div: float = 5.0,
        target_map_seconds: int = 240,
    ) -> dict:
        canonical_ids = {mid for mid, _, _ in CANONICAL_MECHANICS}
        raw_mid = (mechanic_id or "").strip().lower()
        resolved_mid = MECHANIC_ALIASES.get(raw_mid, raw_mid)
        if resolved_mid and resolved_mid not in canonical_ids:
            raise ValueError(f"Unknown mechanic_id: {mechanic_id}")

        with self._lock:
            if resolved_mid:
                self._mechanic_id = resolved_mid
            self._target_maps = max(1, int(target_maps))
            self._investment_div = max(0.0, round(float(investment_div), 3))
            self._target_map_seconds = max(10, int(target_map_seconds))
            state = self._build_state_unlocked()

        self._broadcast(state)
        self._maybe_persist()
        return state

    def reset_session(self) -> dict:
        with self._lock:
            self._maps_run = 0
            self._gross_div = 0.0
            self._drops_log = []
            self._death_autopsies = []
            self._whisper_alerts = []
            self._last_waystone = None
            self._accumulated_hideout_seconds = 0.0
            self._accumulated_map_seconds = 0.0
            self._completed_map_durations = []
            self._zone_entered_mono = time.monotonic()
            self._mech_stats = {
                mid: {"maps": 0.0, "map_seconds": 0.0, "gross_div": 0.0}
                for mid, _, _ in CANONICAL_MECHANICS
            }
            state = self._build_state_unlocked()

        self._broadcast(state)
        self._maybe_persist()
        return state

    def log_drop(
        self,
        item_name: str,
        quantity: int = 1,
        value_div: Optional[float] = None,
    ) -> dict:
        cleaned = (item_name or "").strip()
        if not cleaned:
            raise ValueError("item_name must not be empty.")
        qty = max(1, int(quantity))

        if value_div is not None:
            unit_div = max(0.0, round(float(value_div), 4))
            price_source = "manual"
            display_name = cleaned
        else:
            _, live_div, src, resolved_name = self._resolve_item_price(cleaned)
            unit_div = round(float(live_div), 4) if live_div is not None else 0.0
            price_source = "poe.ninja" if src == "poe.ninja" else "estimate"
            display_name = resolved_name or cleaned

        total_div = round(unit_div * qty, 3)

        drop_entry = {
            "id": uuid.uuid4().hex[:10],
            "timestamp": _utc_now_iso(),
            "item_name": display_name,
            "quantity": qty,
            "unit_div": round(unit_div, 3),
            "total_div": total_div,
            "price_source": price_source,
        }

        with self._lock:
            self._drops_log.insert(0, drop_entry)
            if len(self._drops_log) > 100:
                self._drops_log = self._drops_log[:100]
            self._gross_div = round(self._gross_div + total_div, 4)
            ms = self._mech_stats.setdefault(
                self._mechanic_id, {"maps": 0.0, "map_seconds": 0.0, "gross_div": 0.0}
            )
            ms["gross_div"] = round(float(ms.get("gross_div", 0.0)) + total_div, 4)
            state = self._build_state_unlocked()

        self._broadcast(state)
        self._maybe_persist()
        return {"drop": drop_entry, "state": state}

    # ------------------------------------------------------------------
    # Active Build Defenses Sync (from Pilar 1 Audit)
    # ------------------------------------------------------------------

    def set_active_build_defenses(self, audit: dict) -> None:
        if not isinstance(audit, dict):
            return
        res = audit.get("resistances") or {}
        mh = audit.get("max_hits") or {}
        with self._lock:
            self._active_build_defenses = {
                "build_name": str(audit.get("name") or audit.get("build_name") or "Active Build"),
                "life": int(float(audit.get("life") or 0)),
                "es": int(float(audit.get("es") or 0)),
                "ehp": round(float(audit.get("ehp") or 0.0), 1),
                "resistances": {
                    "fire": int(float(res.get("fire") if res.get("fire") is not None else 75)),
                    "cold": int(float(res.get("cold") if res.get("cold") is not None else 75)),
                    "lightning": int(float(res.get("lightning") if res.get("lightning") is not None else 75)),
                    "chaos": int(float(res.get("chaos") if res.get("chaos") is not None else 0)),
                },
                "max_hits": {
                    "phys": int(float(mh.get("phys") or 0)),
                    "fire": int(float(mh.get("fire") or 0)),
                    "cold": int(float(mh.get("cold") or 0)),
                    "lightning": int(float(mh.get("lightning") or 0)),
                    "chaos": int(float(mh.get("chaos") or 0)),
                },
            }
            state = self._build_state_unlocked()
        self._broadcast(state)
        self._maybe_persist()

    # ------------------------------------------------------------------
    # Instant Death Autopsy
    # ------------------------------------------------------------------

    def _record_death_unlocked(
        self,
        character: str,
        zone_override: Optional[str] = None,
    ) -> dict:
        zone = zone_override or (self._zone_name if self._zone_type == "MAP" else self._last_map_name or self._zone_name)
        defenses = self._active_build_defenses
        res = defenses.get("resistances") or {}
        max_hits = defenses.get("max_hits") or {}

        fire_r = int(res.get("fire", 75))
        cold_r = int(res.get("cold", 75))
        light_r = int(res.get("lightning", 75))
        chaos_r = int(res.get("chaos", 0))

        # Identify weakest resistance & lowest max hit
        ele_res_pairs = [("Fire", fire_r), ("Cold", cold_r), ("Lightning", light_r)]
        lowest_ele_name, lowest_ele_val = min(ele_res_pairs, key=lambda x: x[1])

        valid_mh = [(k, int(v)) for k, v in max_hits.items() if int(v or 0) > 0]
        lowest_mh_key, lowest_mh_val = (
            min(valid_mh, key=lambda x: x[1]) if valid_mh else ("chaos", 0)
        )

        # Inspect active Waystone deadly mods
        ws = self._last_waystone
        mods_involved: List[str] = []
        ws_mod_blob = ""
        if isinstance(ws, dict) and ws.get("deadly_mods"):
            mods_involved = [str(m.get("mod") or "") for m in ws["deadly_mods"][:4] if m.get("mod")]
            ws_mod_blob = " ".join(mods_involved).lower()

        # Correlate most likely lethal damage vector
        if ("chaos" in ws_mod_blob and chaos_r < 50) or (chaos_r < 25 and lowest_ele_val >= 75):
            weakest_defense = f"Chaos Res {chaos_r}% (Max Hit: {max_hits.get('chaos', 0):,})".replace(",", ".")
            likely_cause_pt = (
                f"One-shot de Dano Chaos em {zone}: sua Chaos Res está em {chaos_r}%"
                + (" combinada com mod Extra Chaos no Waystone!" if "chaos" in ws_mod_blob else ".")
            )
            recommendation_pt = (
                "Suba Chaos Resistance para 50%+ (anel/cinto/amuleto ou Amethyst Charm) e evite Waystones com 'Extra Chaos'."
            )
        elif ("penetrat" in ws_mod_blob or "maximum" in ws_mod_blob or "elemental weakness" in ws_mod_blob) or lowest_ele_val < 75:
            weakest_defense = f"{lowest_ele_name} Res {lowest_ele_val}% (Max Hit: {max_hits.get(lowest_ele_name.lower(), 0):,})".replace(",", ".")
            likely_cause_pt = (
                f"Burst Elemental ({lowest_ele_name}) em {zone}: "
                + (
                    f"{lowest_ele_name} Res abaixo do cap ({lowest_ele_val}%)"
                    if lowest_ele_val < 75
                    else "Penetração/-Max Res do Waystone cortou sua mitigação elemental"
                )
                + "!"
            )
            recommendation_pt = (
                f"Cap {lowest_ele_name} Res em 75%+ com overcap (+25%) no Pilar 1 (Optimizer) e dê REROLL em mapas com -Max Res / Penetration."
            )
        elif "critical" in ws_mod_blob or lowest_mh_key == "phys":
            weakest_defense = f"Phys Max Hit {max_hits.get('phys', 0):,} / Life+ES {int(defenses.get('life', 0)) + int(defenses.get('es', 0)):,}".replace(",", ".")
            likely_cause_pt = (
                f"Hit Físico/Crítico letal em {zone}: seu pool efetivo contra hits físicos ({max_hits.get('phys', 0):,}) não segurou o burst."
            ).replace(",", ".")
            recommendation_pt = (
                "Aumente pool de Vida/ES + Armour/Evasion ou mitigação física, e evite combinar Crit + Speed/Damage em Waystones T15+."
            )
        else:
            weakest_defense = f"{lowest_mh_key.title()} Max Hit {lowest_mh_val:,}".replace(",", ".")
            likely_cause_pt = (
                f"Dano concentrado ({lowest_mh_key.title()}) em {zone} excedeu seu Max Hit atual ({lowest_mh_val:,})."
            ).replace(",", ".")
            recommendation_pt = (
                "Revise seu menor Max Hit no Pilar 1 (Budget Optimizer com foco EHP/Balanced) e cheque mods letais antes de abrir o mapa."
            )

        entry = {
            "id": uuid.uuid4().hex[:10],
            "timestamp": _utc_now_iso(),
            "zone_name": zone,
            "likely_cause_pt": likely_cause_pt,
            "weakest_defense": weakest_defense,
            "recommendation_pt": recommendation_pt,
            "waystone_mods_involved": mods_involved,
        }
        self._death_autopsies.insert(0, entry)
        if len(self._death_autopsies) > 30:
            self._death_autopsies = self._death_autopsies[:30]
        return entry

    # ------------------------------------------------------------------
    # Anti-Scam Live Trade Whisper Analyzer
    # ------------------------------------------------------------------

    def _record_whisper_unlocked(
        self,
        player: str,
        item_name: str,
        offer_amount: float,
        offer_currency: str,
        item_quantity: int = 1,
    ) -> dict:
        offer_div = round(self._convert_offer_to_div(offer_amount, offer_currency), 3)
        _, unit_market_div, _, resolved_name = self._resolve_item_price(item_name)
        qty = max(1, int(item_quantity))
        market_div = round(float(unit_market_div) * qty, 3) if unit_market_div is not None else 0.0

        econ = self._get_economy_info()
        div_to_chaos = econ["divine_to_chaos"] or DEFAULT_DIVINE_TO_CHAOS

        amt_fmt = f"{offer_amount:g}"
        offer_text = f"{amt_fmt} {offer_currency}"

        if market_div <= 0:
            ratio_pct = 0.0
            verdict = "UNKNOWN"
            message_pt = (
                f"Oferta de {offer_text} ({offer_div:.2f} Div) por {resolved_name or item_name}. "
                "Item fora da tabela poe.ninja — confira no Trade2 antes de aceitar."
            )
        else:
            ratio_pct = round((offer_div / market_div) * 100.0, 1)
            diff_div = round(market_div - offer_div, 2)
            diff_chaos = int(round(abs(diff_div) * div_to_chaos))
            if ratio_pct < 75.0:
                verdict = "SCAM_ALERT"
                message_pt = (
                    f"ALERTA DE SCAM / UNDERPRICE! Oferta ({offer_text} = {offer_div:.2f} Div) é apenas "
                    f"{ratio_pct:.0f}% do valor de mercado ({market_div:.2f} Div). Prejuízo estimado: -{diff_div:.2f} Div (~{diff_chaos}c)!"
                )
            elif ratio_pct < 90.0:
                verdict = "LOWBALL"
                message_pt = (
                    f"Oferta abaixo do mercado ({ratio_pct:.0f}%): {offer_text} vs {market_div:.2f} Div "
                    f"(-{diff_div:.2f} Div). Considere recusar ou negociar."
                )
            elif ratio_pct <= 115.0:
                verdict = "FAIR"
                message_pt = (
                    f"Oferta justa ({ratio_pct:.0f}% do mercado): {offer_text} ({offer_div:.2f} Div) "
                    f"alinhada ao preço atual ({market_div:.2f} Div). Pode fechar trade!"
                )
            else:
                verdict = "OVERPAY"
                message_pt = (
                    f"Ótima oferta acima do mercado ({ratio_pct:.0f}%): {offer_text} ({offer_div:.2f} Div) "
                    f"vs {market_div:.2f} Div (+{abs(diff_div):.2f} Div de bônus)!"
                )

        alert = {
            "id": uuid.uuid4().hex[:10],
            "timestamp": _utc_now_iso(),
            "player": player,
            "item_name": resolved_name or item_name,
            "offer_text": offer_text,
            "offer_div": round(offer_div, 2),
            "market_div": round(market_div, 2),
            "ratio_pct": ratio_pct,
            "verdict": verdict,
            "message_pt": message_pt,
        }
        self._whisper_alerts.insert(0, alert)
        if len(self._whisper_alerts) > 50:
            self._whisper_alerts = self._whisper_alerts[:50]
        return alert

    # ------------------------------------------------------------------
    # Instant Clipboard Triage (Waystone RUN/REROLL or Currency/Item Price)
    # ------------------------------------------------------------------

    def _is_waystone_text(self, text: str) -> bool:
        for pat in _WAYSTONE_HINT_PATTERNS:
            if pat.search(text):
                return True
        if _waystone_analyzer is not None:
            try:
                if _waystone_analyzer.is_waystone_item(text):
                    return True
            except Exception:
                pass
        # Also recognize pasted map-mod lists (2+ map mod indicators)
        mod_hits = sum(1 for pat in _MAP_MOD_INDICATOR_PATTERNS if pat.search(text))
        if mod_hits >= 2:
            return True
        if "waystone" in text.lower() and mod_hits >= 1:
            return True
        return False

    def _analyze_waystone_text(self, text: str) -> dict:
        defenses = self._active_build_defenses
        res = defenses.get("resistances") or {}
        chaos_res = int(res.get("chaos", 0))
        min_ele_res = min(int(res.get("fire", 75)), int(res.get("cold", 75)), int(res.get("lightning", 75)))
        es_val = int(defenses.get("es", 0))

        lines = [ln.strip() for ln in text.replace("\r\n", "\n").splitlines() if ln.strip()]

        # Extract tier & name
        tier: Optional[int] = None
        for ln in lines:
            m = re.search(r"waystone\s+tier\s*:\s*(\d+)", ln, re.IGNORECASE) or re.search(
                r"waystone\s*\(tier\s*(\d+)\)", ln, re.IGNORECASE
            ) or re.search(r"\bT(\d{1,2})\s+waystone\b", ln, re.IGNORECASE)
            if m:
                tier = int(m.group(1))
                break

        name = "Waystone"
        sections = [
            [x.strip() for x in sec.strip().splitlines() if x.strip()]
            for sec in text.replace("\r\n", "\n").split("--------")
            if sec.strip()
        ]
        if sections:
            hdr_body = [
                ln for ln in sections[0]
                if not ln.lower().startswith(("item class:", "rarity:"))
            ]
            if hdr_body:
                name = hdr_body[0]

        deadly_mods: List[dict] = []
        safe_mods: List[str] = []
        seen_mods: set[str] = set()
        risk_score = 0

        # 1. Try read-only execution.waystone_analyzer if full Waystone block
        used_v2_analyzer = False
        if _waystone_analyzer is not None:
            try:
                if _waystone_analyzer.is_waystone_item(text):
                    v2_profile = {
                        "chaos_res": chaos_res,
                        "es": es_val,
                        "life": int(defenses.get("life", 0)),
                        "fire_overcap": max(0, int(res.get("fire", 75)) - 75),
                        "cold_overcap": max(0, int(res.get("cold", 75)) - 75),
                        "light_overcap": max(0, int(res.get("lightning", 75)) - 75),
                    }
                    v2_res = _waystone_analyzer.analyze_waystone(text, build_profile=v2_profile)
                    if isinstance(v2_res, dict) and v2_res.get("ok"):
                        used_v2_analyzer = True
                        if v2_res.get("waystone_tier"):
                            tier = int(v2_res["waystone_tier"])
                        if v2_res.get("name"):
                            name = str(v2_res["name"])
                        risk_score = int(v2_res.get("score") or 0)
                        for m in v2_res.get("mods") or []:
                            raw_m = str(m.get("raw") or "").strip()
                            if not raw_m:
                                continue
                            m_tier = str(m.get("tier") or "LOW").upper()
                            m_reason = str(m.get("reason") or "")
                            m_tag = str(m.get("tag") or "")
                            if m_tier == "EXTREME":
                                sev = "fatal"
                            elif m_tier == "HIGH":
                                sev = "high"
                                if m_tag == "extra_chaos" and chaos_res < 40:
                                    sev = "fatal"
                                    m_reason += f" (Sua Chaos Res atual é {chaos_res}%!)"
                                elif m_tag == "ele_vuln" and min_ele_res < 75:
                                    sev = "fatal"
                                    m_reason += f" (Sua menor Ele Res é {min_ele_res}%!)"
                            elif m_tier == "MEDIUM":
                                sev = "medium"
                            else:
                                safe_mods.append(raw_m)
                                seen_mods.add(raw_m.lower())
                                continue

                            deadly_mods.append(
                                {"mod": raw_m, "reason_pt": m_reason, "severity": sev}
                            )
                            seen_mods.add(raw_m.lower())
            except Exception:
                used_v2_analyzer = False

        # 2. Supplemental / fallback pattern pass (ensures short snippets & custom phrasing are always caught)
        skip_prefixes = (
            "item class:", "rarity:", "waystone tier:", "revives available:",
            "item level:", "requirements:", "corrupted", "unidentified",
            "can be used in a map device", "--------",
        )
        for ln in lines:
            low = ln.lower()
            if low in seen_mods or low.startswith(skip_prefixes) or ln == name:
                continue

            matched_rule = False
            for rx, sev, pts, tag, reason in _FALLBACK_WAYSTONE_RULES:
                if rx.search(ln):
                    eff_sev = sev
                    eff_pts = pts
                    eff_reason = reason
                    if tag == "extra_chaos" and chaos_res < 40:
                        eff_sev = "fatal"
                        eff_pts += 12
                        eff_reason += f" (Build atual com Chaos Res {chaos_res}%!)"
                    elif tag == "ele_vuln" and min_ele_res < 75:
                        eff_sev = "fatal"
                        eff_pts += 12
                        eff_reason += f" (Build atual com Ele Res mínima {min_ele_res}%!)"
                    elif tag == "ground_dot" and es_val >= 700:
                        eff_pts += 6

                    if not used_v2_analyzer:
                        deadly_mods.append({"mod": ln, "reason_pt": eff_reason, "severity": eff_sev})
                        risk_score += eff_pts
                    else:
                        # Catch any fatal/high mod missed by strict v2 template match
                        if eff_sev in ("fatal", "high") and low not in seen_mods:
                            deadly_mods.append({"mod": ln, "reason_pt": eff_reason, "severity": eff_sev})
                            risk_score += eff_pts
                    seen_mods.add(low)
                    matched_rule = True
                    break

            if not matched_rule and not used_v2_analyzer:
                for srx in _SAFE_WAYSTONE_PATTERNS:
                    if srx.search(ln):
                        safe_mods.append(ln)
                        seen_mods.add(low)
                        break

        # Combo escalation if multiple severe mods stack
        fatal_cnt = sum(1 for m in deadly_mods if m["severity"] == "fatal")
        high_cnt = sum(1 for m in deadly_mods if m["severity"] == "high")
        if not used_v2_analyzer and (fatal_cnt + high_cnt) >= 2:
            risk_score += 18

        risk_score = max(0, min(100, int(risk_score)))

        # Sort deadly_mods by severity (fatal -> high -> medium)
        sev_rank = {"fatal": 0, "high": 1, "medium": 2}
        deadly_mods.sort(key=lambda d: sev_rank.get(d["severity"], 9))

        should_reroll = (fatal_cnt >= 1) or (high_cnt >= 2) or (risk_score >= 55)
        verdict = "REROLL" if should_reroll else "RUN"

        if verdict == "REROLL":
            top_names = ", ".join(m["mod"] for m in deadly_mods[:2])
            summary_pt = (
                f"❌ REROLL RECOMENDADO (Risco {risk_score}/100): "
                f"{fatal_cnt} mod(s) fatal(is) e {high_cnt} alto(s) — destaque: {top_names}."
            )
        else:
            if deadly_mods:
                summary_pt = (
                    f"✅ RUN LIBERADO (Risco {risk_score}/100): "
                    f"apenas {len(deadly_mods)} mod(s) moderado(s), jogável com atenção."
                )
            else:
                summary_pt = (
                    f"✅ RUN LIMPO E SEGURO (Risco {risk_score}/100): "
                    "nenhum mod letal detectado para sua build atual!"
                )

        return {
            "verdict": verdict,
            "risk_score": risk_score,
            "tier": tier,
            "name": name,
            "deadly_mods": deadly_mods,
            "safe_mods": safe_mods,
            "summary_pt": summary_pt,
        }

    def _extract_clipboard_item_candidates(self, text: str) -> Tuple[List[str], int]:
        """Extract candidate item names and optional stack size from PoE 2 Ctrl+C text or plain text."""
        clean = text.replace("\r\n", "\n").strip()
        stack_qty = 1
        m_stack = re.search(r"stack\s+size\s*:\s*(\d+)", clean, re.IGNORECASE)
        if m_stack:
            stack_qty = max(1, int(m_stack.group(1)))

        if "--------" in clean or "rarity:" in clean.lower():
            first_sec = clean.split("--------", 1)[0]
            body = [
                ln.strip()
                for ln in first_sec.splitlines()
                if ln.strip() and not ln.strip().lower().startswith(("item class:", "rarity:"))
            ]
            if body:
                return body[:2], stack_qty

        # Plain single-line input (supports optional leading "2x Divine Orb" or "2 Divine Orb")
        first_line = clean.splitlines()[0].strip()
        m_qty = re.match(r"^(\d+)\s*[x×]?\s+(.+)$", first_line, re.IGNORECASE)
        if m_qty and len(m_qty.group(2).strip()) >= 3:
            return [m_qty.group(2).strip()], max(1, int(m_qty.group(1)))
        return [first_line], stack_qty

    def analyze_clipboard_text(self, text: str) -> dict:
        raw = (text or "").strip()
        if not raw:
            raise ValueError("Clipboard text must not be empty.")

        if self._is_waystone_text(raw):
            with self._lock:
                waystone = self._analyze_waystone_text(raw)
                self._last_waystone = waystone
                state = self._build_state_unlocked()
            self._broadcast(state)
            self._maybe_persist()
            return {"kind": "waystone", "waystone": waystone, "state": state}

        candidates, qty = self._extract_clipboard_item_candidates(raw)
        chosen_name = candidates[0] if candidates else raw
        found_chaos: Optional[float] = None
        found_div: Optional[float] = None
        found_source = "unpriced"

        for cand in candidates:
            c_val, d_val, src, display = self._resolve_item_price(cand)
            if c_val is not None and d_val is not None:
                found_chaos = round(c_val, 2)
                found_div = round(d_val, 4)
                found_source = src
                chosen_name = display or cand
                break

        found = found_chaos is not None and found_div is not None
        if found:
            assert found_chaos is not None and found_div is not None
            if found_div >= 0.5:
                formatted = f"{found_div:.2f} Div ({int(round(found_chaos))}c)"
            else:
                formatted = f"{found_chaos:.1f}c ({found_div:.3f} Div)"
        else:
            formatted = "Sem preço na tabela poe.ninja"

        price_check = {
            "item_name": chosen_name,
            "chaos": found_chaos,
            "divine": found_div,
            "formatted": formatted,
            "found": found,
            "source": found_source,
            "ready_drop_payload": {
                "item_name": chosen_name,
                "quantity": qty,
                "value_div": round(found_div, 3) if found_div is not None else None,
            },
        }
        state = self.get_state()
        return {"kind": "price_check", "price_check": price_check, "state": state}

    # ------------------------------------------------------------------
    # All 7 1-Click Simulator Triggers
    # ------------------------------------------------------------------

    def simulate_event(self, event_type: str) -> dict:
        ev = (event_type or "").strip().lower()

        if ev == "enter_map":
            with self._lock:
                map_name = _SIM_MAPS[self._sim_map_idx % len(_SIM_MAPS)]
                self._sim_map_idx += 1
                self._handle_zone_enter_unlocked(map_name, "MAP", simulated=True)
                state = self._build_state_unlocked()
            self._broadcast(state)
            self._maybe_persist()
            return {"event_type": ev, "state": state}

        if ev == "enter_hideout":
            with self._lock:
                self._handle_zone_enter_unlocked("Dreadnought Hideout", "HIDEOUT", simulated=True)
                state = self._build_state_unlocked()
            self._broadcast(state)
            self._maybe_persist()
            return {"event_type": ev, "state": state}

        if ev == "drop_jackpot":
            with self._lock:
                item_name, qty = _SIM_JACKPOTS[self._sim_jackpot_idx % len(_SIM_JACKPOTS)]
                self._sim_jackpot_idx += 1
            res = self.log_drop(item_name=item_name, quantity=qty, value_div=None)
            return {"event_type": ev, "state": res["state"]}

        if ev == "death_oneshot":
            with self._lock:
                self._record_death_unlocked(
                    character="BladeOfNight_Exile",
                    zone_override=self._zone_name if self._zone_type == "MAP" else self._last_map_name,
                )
                state = self._build_state_unlocked()
            self._broadcast(state)
            self._maybe_persist()
            return {"event_type": ev, "state": state}

        if ev == "whisper_scam":
            item_name = "Omen of Whittling"
            market_chaos, market_div, _, _ = self._resolve_item_price(item_name)
            econ = self._get_economy_info()
            div_to_chaos = econ["divine_to_chaos"] or DEFAULT_DIVINE_TO_CHAOS
            eff_chaos = market_chaos if market_chaos and market_chaos > 0 else (4.5 * div_to_chaos)
            scam_chaos = max(10, int(round(eff_chaos * 0.20)))
            with self._lock:
                self._record_whisper_unlocked(
                    player="FastFlipper99",
                    item_name=item_name,
                    offer_amount=float(scam_chaos),
                    offer_currency="Chaos Orb",
                    item_quantity=1,
                )
                state = self._build_state_unlocked()
            self._broadcast(state)
            self._maybe_persist()
            return {"event_type": ev, "state": state}

        if ev == "whisper_fair":
            item_name = "An Audience with the King"
            _, market_div, _, _ = self._resolve_item_price(item_name)
            fair_div = round(float(market_div) if market_div and market_div > 0 else 2.8, 2)
            with self._lock:
                self._record_whisper_unlocked(
                    player="ExileTrader_BR",
                    item_name=item_name,
                    offer_amount=fair_div,
                    offer_currency="Divine Orb",
                    item_quantity=1,
                )
                state = self._build_state_unlocked()
            self._broadcast(state)
            self._maybe_persist()
            return {"event_type": ev, "state": state}

        if ev == "waystone_deadly":
            res = self.analyze_clipboard_text(_DEADLY_SIM_WAYSTONE)
            return {"event_type": ev, "state": res["state"]}

        raise ValueError(f"Unsupported simulation event_type: {event_type!r}")

    # ------------------------------------------------------------------
    # Atomic Persistence Helpers (export_state / import_state / save / load)
    # ------------------------------------------------------------------

    def export_state(self) -> dict:
        """Return a JSON-serializable persistence snapshot for `lab_state.json`."""
        with self._lock:
            return {
                "schema_version": 1,
                "saved_at": _utc_now_iso(),
                "client_txt_path": self._client_txt_path,
                "mechanic_id": self._mechanic_id,
                "target_maps": self._target_maps,
                "investment_div": self._investment_div,
                "target_map_seconds": self._target_map_seconds,
                "maps_run": self._maps_run,
                "gross_div": self._gross_div,
                "accumulated_hideout_seconds": round(self._accumulated_hideout_seconds, 2),
                "accumulated_map_seconds": round(self._accumulated_map_seconds, 2),
                "completed_map_durations": list(self._completed_map_durations[-200:]),
                "drops_log": copy.deepcopy(self._drops_log),
                "mech_stats": copy.deepcopy(self._mech_stats),
                "death_autopsies": copy.deepcopy(self._death_autopsies),
                "whisper_alerts": copy.deepcopy(self._whisper_alerts),
                "last_waystone": copy.deepcopy(self._last_waystone),
                "active_build_defenses": copy.deepcopy(self._active_build_defenses),
            }

    def import_state(self, data: dict) -> dict:
        """Restore persisted session data safely (ignoring missing/corrupt keys)."""
        if not isinstance(data, dict):
            return self.get_state()

        canonical_ids = {mid for mid, _, _ in CANONICAL_MECHANICS}
        with self._lock:
            if isinstance(data.get("client_txt_path"), str) and data["client_txt_path"].strip():
                self._client_txt_path = data["client_txt_path"].strip()
            mid = str(data.get("mechanic_id") or "").strip().lower()
            if mid in canonical_ids:
                self._mechanic_id = mid
            try:
                if "target_maps" in data:
                    self._target_maps = max(1, int(data["target_maps"]))
                if "investment_div" in data:
                    self._investment_div = max(0.0, float(data["investment_div"]))
                if "target_map_seconds" in data:
                    self._target_map_seconds = max(10, int(data["target_map_seconds"]))
                if "maps_run" in data:
                    self._maps_run = max(0, int(data["maps_run"]))
                if "gross_div" in data:
                    self._gross_div = max(0.0, float(data["gross_div"]))
                if "accumulated_hideout_seconds" in data:
                    self._accumulated_hideout_seconds = max(0.0, float(data["accumulated_hideout_seconds"]))
                if "accumulated_map_seconds" in data:
                    self._accumulated_map_seconds = max(0.0, float(data["accumulated_map_seconds"]))
            except (TypeError, ValueError):
                pass

            if isinstance(data.get("completed_map_durations"), list):
                self._completed_map_durations = [
                    max(1, int(x)) for x in data["completed_map_durations"][-200:] if isinstance(x, (int, float))
                ]
            if isinstance(data.get("drops_log"), list):
                self._drops_log = copy.deepcopy(data["drops_log"][:100])
            if isinstance(data.get("death_autopsies"), list):
                self._death_autopsies = copy.deepcopy(data["death_autopsies"][:30])
            if isinstance(data.get("whisper_alerts"), list):
                self._whisper_alerts = copy.deepcopy(data["whisper_alerts"][:50])
            if isinstance(data.get("last_waystone"), dict) or data.get("last_waystone") is None:
                self._last_waystone = copy.deepcopy(data.get("last_waystone"))
            if isinstance(data.get("active_build_defenses"), dict):
                self._active_build_defenses = copy.deepcopy(data["active_build_defenses"])
            if isinstance(data.get("mech_stats"), dict):
                for k in canonical_ids:
                    entry = data["mech_stats"].get(k)
                    if isinstance(entry, dict):
                        self._mech_stats[k] = {
                            "maps": float(entry.get("maps") or 0.0),
                            "map_seconds": float(entry.get("map_seconds") or 0.0),
                            "gross_div": float(entry.get("gross_div") or 0.0),
                        }

            state = self._build_state_unlocked()

        self._broadcast(state)
        return state

    def save_state(self, path: Union[str, Path]) -> bool:
        """Atomically persist session state to disk (`*.tmp` + `os.replace`)."""
        target = Path(path)
        payload = self.export_state()
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = target.with_suffix(target.suffix + ".tmp")
            tmp_path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            os.replace(tmp_path, target)
            return True
        except OSError:
            return False

    def load_state(self, path: Union[str, Path]) -> bool:
        """Load persisted session state from disk if file exists and is valid JSON."""
        target = Path(path)
        if not target.is_file():
            return False
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self.import_state(raw)
                return True
        except (OSError, json.JSONDecodeError):
            pass
        return False


# ---------------------------------------------------------------------------
# Process-Wide Singleton Accessor
# ---------------------------------------------------------------------------

_SINGLETON_LOCK = threading.Lock()
_DEFAULT_ENGINE: Optional[CopilotEngine] = None


def get_copilot_engine() -> CopilotEngine:
    """Return the process-wide thread-safe singleton `CopilotEngine`."""
    global _DEFAULT_ENGINE
    if _DEFAULT_ENGINE is None:
        with _SINGLETON_LOCK:
            if _DEFAULT_ENGINE is None:
                _DEFAULT_ENGINE = CopilotEngine()
    return _DEFAULT_ENGINE
