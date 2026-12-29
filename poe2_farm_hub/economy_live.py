"""
PoE 2 Farm Hub — Live Economy Engine (poe.ninja PoE 2 Currency Exchange + Disk Cache).

Zero external dependencies (Python stdlib only).
Never blocks startup on network I/O:
- Cold start reads `economy_cache.json` synchronously (< 5ms) or falls back to baseline.
- Background daemon thread refreshes from `poe.ninja` if cache is missing or > 15 min old.
- Exposes `get_snapshot()`, `refresh_sync(timeout=12)`, and `lookup_price(poe_ninja_name)`.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import threading
import time
from typing import Dict, List, Optional, Tuple, Union
import urllib.parse
import urllib.request


def get_bundle_hub_dir() -> Path:
    """Return read-only poe2_farm_hub asset directory (sys._MEIPASS when frozen, local dir in dev)."""
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass) / "poe2_farm_hub"
    return Path(__file__).resolve().parent


def get_farm_hub_data_dir(data_dir: Optional[Union[Path, str]] = None) -> Path:
    """
    Return persistent writable runtime directory for economy_cache.json & user_progress.json.
    - Explicit `data_dir` override always wins (auto-created if missing).
    - When frozen (PyInstaller --onefile): uses `app_paths.get_app_data_dir() / 'farm_hub'`,
      falling back to `%LOCALAPPDATA%\\PoE2-Nexus\\farm_hub`.
    - When NOT frozen (dev / standalone): preserves local `poe2_farm_hub/` path.
    """
    if data_dir is not None:
        target = Path(data_dir)
        target.mkdir(parents=True, exist_ok=True)
        return target

    if getattr(sys, "frozen", False):
        target: Optional[Path] = None
        try:
            import app_paths  # type: ignore

            target = Path(app_paths.get_app_data_dir()) / "farm_hub"
        except Exception:
            try:
                from execution import app_paths as exec_app_paths  # type: ignore

                target = Path(exec_app_paths.get_app_data_dir()) / "farm_hub"
            except Exception:
                target = None

        if target is None:
            base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or str(Path.home())
            target = Path(base) / "PoE2-Nexus" / "farm_hub"

        target.mkdir(parents=True, exist_ok=True)
        return target

    return Path(__file__).resolve().parent


def get_default_cache_path(data_dir: Optional[Union[Path, str]] = None) -> Path:
    """Return writable path for economy_cache.json."""
    return get_farm_hub_data_dir(data_dir=data_dir) / "economy_cache.json"


def get_bundled_seed_cache_path() -> Optional[Path]:
    """Return read-only bundled economy_cache.json seed inside sys._MEIPASS when frozen, if present."""
    if getattr(sys, "frozen", False):
        candidate = get_bundle_hub_dir() / "economy_cache.json"
        if candidate.is_file():
            return candidate
    return None


HUB_DIR = get_bundle_hub_dir()
CACHE_PATH = get_default_cache_path()

POE_NINJA_EXCHANGE_API = "https://poe.ninja/poe2/api/economy/exchange/current/overview"
POE2SCOUT_LEAGUES_API = "https://api.poe2scout.com/poe2/Leagues"
USER_AGENT = "PoE2-Farm-Hub/1.0 (https://github.com/FallenGod666/PoE2-Nexus)"

DEFAULT_LEAGUE = "Conquerors of Wraeclast"
DEFAULT_DIVINE_TO_CHAOS = 105.0
DEFAULT_DIVINE_TO_EXALTED = 120.0
CACHE_TTL_SECONDS = 15 * 60  # 15 minutes

# Official PoE 2 Currency Exchange categories on poe.ninja
EXCHANGE_CATEGORIES: Tuple[str, ...] = (
    "Currency",
    "Ritual",
    "Delirium",
    "Breach",
    "Expedition",
    "Abyss",
    "Fragments",
    "SoulCores",
    "Essences",
    "Runes",
    "UncutGems",
)

# Common aliases when meta text uses slightly different wording or 0.3->0.4/0.5 renames on poe.ninja Exchange
ITEM_ALIASES: Dict[str, str] = {
    "divine": "divine orb",
    "chaos": "chaos orb",
    "exalted": "exalted orb",
    "mirror": "mirror of kalandra",
    "annul": "orb of annulment",
    "annulment orb": "orb of annulment",
    "chance orb": "orb of chance",
    "alchemy orb": "orb of alchemy",
    "breach splinter": "breach splinter",
    "simulacrum splinter": "simulacrum splinter",
    "audience with the king": "an audience with the king",
    "an audience with the king": "audience with the king",
    "crisis fragment": "weathered crisis fragment",
    # PoE 2 0.4/0.5 Delirium Distilled Emotions -> Liquid Emotions on poe.ninja Exchange
    "distilled isolation": "concentrated liquid isolation",
    "distilled suffering": "concentrated liquid suffering",
    "distilled fear": "concentrated liquid fear",
    "distilled paranoia": "liquid paranoia",
    "distilled envy": "liquid envy",
    "distilled despair": "liquid despair",
    "distilled disgust": "liquid disgust",
    "distilled greed": "diluted liquid greed",
    "distilled guilt": "diluted liquid guilt",
    "distilled ire": "diluted liquid ire",
    "distilled contempt": "potent liquid contempt",
    "distilled ferocity": "potent liquid ferocity",
    "distilled melancholy": "potent liquid melancholy",
    # Expedition
    "logbook": "expedition logbook",
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _normalize_name(name: str) -> str:
    """Normalize an item name for fuzzy-safe dictionary lookup."""
    text = (name or "").strip().lower()
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    text = re.sub(r"\s+", " ", text)
    return text


def _normalize_alnum(name: str) -> str:
    """Alphanumeric-only normalization (ignores punctuation & leading articles)."""
    text = _normalize_name(name)
    text = re.sub(r"^(an?|the)\s+", "", text)
    text = re.sub(r"[^a-z0-9]+", "", text)
    return text


def _http_get_json(url: str, timeout: float = 3.5) -> dict | list:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return json.loads(raw)


def detect_active_league(timeout: float = 3.0) -> Tuple[str, float]:
    """
    Detect the active Softcore PoE 2 league via api.poe2scout.com/poe2/Leagues.
    Returns `(league_name, scout_divine_ex)`. Falls back cleanly to `DEFAULT_LEAGUE`.
    """
    try:
        data = _http_get_json(POE2SCOUT_LEAGUES_API, timeout=timeout)
        if not isinstance(data, list):
            return DEFAULT_LEAGUE, DEFAULT_DIVINE_TO_EXALTED

        leagues = []
        for entry in data:
            if not isinstance(entry, dict):
                continue
            val = str(entry.get("Value") or "").strip()
            if not val:
                continue
            low = val.lower()
            is_hc = low.startswith("hc ") or low == "hardcore" or "hardcore" in low
            is_ssf = "ssf" in low
            is_current = bool(entry.get("IsCurrent", False))
            div_ex = float(entry.get("DivinePrice") or 0.0)
            leagues.append({
                "name": val,
                "is_current": is_current,
                "is_hc": is_hc,
                "is_ssf": is_ssf,
                "div_ex": div_ex,
            })

        if not leagues:
            return DEFAULT_LEAGUE, DEFAULT_DIVINE_TO_EXALTED

        def _sort_key(item: dict) -> Tuple[int, str]:
            if item["is_current"] and not item["is_hc"] and not item["is_ssf"]:
                return (0, item["name"])
            if item["is_current"] and not item["is_hc"]:
                return (1, item["name"])
            if item["is_current"]:
                return (2, item["name"])
            if item["name"].lower() == "standard":
                return (3, item["name"])
            return (4, item["name"])

        leagues.sort(key=_sort_key)
        top = leagues[0]
        return top["name"], (top["div_ex"] if top["div_ex"] > 0 else DEFAULT_DIVINE_TO_EXALTED)
    except Exception:
        return DEFAULT_LEAGUE, DEFAULT_DIVINE_TO_EXALTED


def _fetch_exchange_category(
    league_quoted: str,
    category: str,
    timeout: float = 3.5,
) -> Tuple[List[dict], dict]:
    """
    Fetch one category from poe.ninja's official PoE 2 Exchange API.
    Returns `(raw_entries, rates_dict)`.
    """
    url = f"{POE_NINJA_EXCHANGE_API}?league={league_quoted}&type={urllib.parse.quote(category)}"
    data = _http_get_json(url, timeout=timeout)
    if not isinstance(data, dict):
        return [], {}

    core = data.get("core") or {}
    rates = core.get("rates") or {}

    div_ex = float(rates.get("exalted") or 0.0)
    chaos_per_div = float(rates.get("chaos") or 0.0)

    items_by_id: Dict[str, str] = {}
    for entry in (core.get("items") or []) + (data.get("items") or []):
        if not isinstance(entry, dict):
            continue
        eid = str(entry.get("id") or "").strip()
        ename = str(entry.get("name") or "").strip()
        if eid and ename:
            items_by_id[eid] = ename

    # Derive rates from lines if missing in core.rates
    lines = data.get("lines") or []
    if div_ex <= 0:
        for ln in lines:
            if isinstance(ln, dict) and ln.get("id") == "exalted":
                pv = float(ln.get("primaryValue") or 0.0)
                if pv > 0:
                    div_ex = 1.0 / pv
                    break

    if chaos_per_div <= 0:
        for ln in lines:
            if isinstance(ln, dict) and ln.get("id") == "chaos":
                pv = float(ln.get("primaryValue") or 0.0)
                if pv > 0:
                    chaos_per_div = 1.0 / pv
                    break

    raw_items: List[dict] = []
    for ln in lines:
        if not isinstance(ln, dict):
            continue
        eid = str(ln.get("id") or "").strip()
        ename = items_by_id.get(eid, "")
        if not ename:
            continue
        pv = float(ln.get("primaryValue") or 0.0)
        if pv <= 0 and eid not in ("divine", "chaos", "exalted"):
            continue
        raw_items.append({
            "id": eid,
            "name": ename,
            "primary_div": pv,
            "volume_div": float(ln.get("volumePrimaryValue") or 0.0),
            "category": category,
        })

    return raw_items, {
        "divine_to_exalted": div_ex,
        "divine_to_chaos": chaos_per_div,
    }


def _fetch_all_categories(league: str, per_req_timeout: float = 3.5) -> Tuple[Dict[str, dict], float, float]:
    """
    Fetch all PoE 2 Exchange categories in parallel via ThreadPoolExecutor.
    Returns `(items_by_lower, divine_to_chaos, divine_to_exalted)`.
    """
    league_quoted = urllib.parse.quote(league)
    all_raw: List[dict] = []
    div_to_chaos = 0.0
    div_to_ex = 0.0

    with ThreadPoolExecutor(max_workers=min(len(EXCHANGE_CATEGORIES), 8)) as pool:
        future_map = {
            pool.submit(_fetch_exchange_category, league_quoted, cat, per_req_timeout): cat
            for cat in EXCHANGE_CATEGORIES
        }
        for fut in as_completed(future_map):
            try:
                raw_items, rates = fut.result()
                if raw_items:
                    all_raw.extend(raw_items)
                if rates.get("divine_to_chaos", 0.0) > 0 and div_to_chaos <= 0:
                    div_to_chaos = float(rates["divine_to_chaos"])
                if rates.get("divine_to_exalted", 0.0) > 0 and div_to_ex <= 0:
                    div_to_ex = float(rates["divine_to_exalted"])
            except Exception:
                # Never fail whole refresh if one category is unavailable
                pass

    if not all_raw:
        return {}, div_to_chaos, div_to_ex

    if div_to_chaos <= 0:
        div_to_chaos = DEFAULT_DIVINE_TO_CHAOS
    if div_to_ex <= 0:
        div_to_ex = DEFAULT_DIVINE_TO_EXALTED

    items_by_lower: Dict[str, dict] = {}
    for entry in all_raw:
        eid = entry["id"]
        ename = entry["name"]
        pv = entry["primary_div"]

        if eid == "divine":
            div_val = 1.0
            chaos_val = div_to_chaos
        elif eid == "chaos":
            chaos_val = 1.0
            div_val = 1.0 / div_to_chaos if div_to_chaos > 0 else pv
        elif eid == "exalted":
            div_val = (1.0 / div_to_ex) if div_to_ex > 0 else pv
            chaos_val = div_val * div_to_chaos
        else:
            div_val = pv
            chaos_val = pv * div_to_chaos

        if div_val <= 0 and chaos_val <= 0:
            continue

        norm_key = _normalize_name(ename)
        existing = items_by_lower.get(norm_key)
        # Prefer Currency category or higher volume if an item appears in multiple tabs
        if existing is None or entry["volume_div"] > existing.get("volume_div", -1.0):
            items_by_lower[norm_key] = {
                "name": ename,
                "chaos": round(chaos_val, 2),
                "divine": round(div_val, 4),
                "category": entry["category"],
                "volume_div": round(entry["volume_div"], 2),
            }

    return items_by_lower, round(div_to_chaos, 2), round(div_to_ex, 2)


class EconomyLiveManager:
    """Thread-safe manager for live PoE 2 Exchange prices + non-blocking disk cache."""

    def __init__(
        self,
        cache_path: Optional[Union[Path, str]] = None,
        data_dir: Optional[Union[Path, str]] = None,
    ) -> None:
        if cache_path is not None:
            self._cache_path = Path(cache_path)
        else:
            self._cache_path = get_default_cache_path(data_dir=data_dir)
        self._lock = threading.RLock()
        self._refresh_lock = threading.Lock()
        self._bg_started = False

        self._league: str = DEFAULT_LEAGUE
        self._divine_to_chaos: float = DEFAULT_DIVINE_TO_CHAOS
        self._divine_to_exalted: float = DEFAULT_DIVINE_TO_EXALTED
        self._status: str = "baseline"        # "live" | "cached" | "baseline"
        self._source: str = "baseline"        # "poe.ninja (live)" | "cache" | "baseline"
        self._updated_at: str = _utc_now_iso()
        self._updated_ts: float = 0.0
        self._items: Dict[str, dict] = {}
        self._alnum_index: Dict[str, str] = {}

        # Immediate non-blocking disk cache load (< 5ms)
        self._load_cache_sync()

    def _rebuild_alnum_index_unlocked(self) -> None:
        idx: Dict[str, str] = {}
        for norm_key in self._items:
            alnum = _normalize_alnum(norm_key)
            if alnum and alnum not in idx:
                idx[alnum] = norm_key
        self._alnum_index = idx

    def _load_cache_sync(self) -> bool:
        source_path: Optional[Path] = None
        if self._cache_path.exists():
            source_path = self._cache_path
        elif getattr(sys, "frozen", False):
            seed_path = get_bundled_seed_cache_path()
            if seed_path is not None and seed_path.exists():
                source_path = seed_path

        if source_path is None:
            return False
        try:
            raw = source_path.read_text(encoding="utf-8")
            data = json.loads(raw)
            if not isinstance(data, dict):
                return False
            items_raw = data.get("items")
            if not isinstance(items_raw, dict) or not items_raw:
                return False

            cleaned_items: Dict[str, dict] = {}
            for k, v in items_raw.items():
                if not isinstance(v, dict):
                    continue
                name = str(v.get("name") or k).strip()
                chaos = float(v.get("chaos") or 0.0)
                divine = float(v.get("divine") or 0.0)
                if not name or (chaos <= 0 and divine <= 0):
                    continue
                norm_k = _normalize_name(name)
                cleaned_items[norm_k] = {
                    "name": name,
                    "chaos": round(chaos, 2),
                    "divine": round(divine, 4),
                    "category": str(v.get("category") or "Currency"),
                    "volume_div": float(v.get("volume_div") or 0.0),
                }

            if not cleaned_items:
                return False

            with self._lock:
                self._league = str(data.get("league") or DEFAULT_LEAGUE)
                self._divine_to_chaos = float(data.get("divine_to_chaos") or DEFAULT_DIVINE_TO_CHAOS)
                self._divine_to_exalted = float(data.get("divine_to_exalted") or DEFAULT_DIVINE_TO_EXALTED)
                self._updated_at = str(data.get("updated_at") or _utc_now_iso())
                self._updated_ts = float(data.get("updated_ts") or 0.0)
                self._items = cleaned_items
                self._status = "cached"
                self._source = "cache"
                self._rebuild_alnum_index_unlocked()
            return True
        except Exception:
            return False

    def _save_cache_atomic(self, payload: dict) -> None:
        try:
            self._cache_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = self._cache_path.with_suffix(".json.tmp")
            tmp_path.write_text(
                json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
                encoding="utf-8",
            )
            os.replace(tmp_path, self._cache_path)
        except Exception:
            pass

    def is_cache_stale(self) -> bool:
        with self._lock:
            if not self._items or self._updated_ts <= 0:
                return True
            return (time.time() - self._updated_ts) > CACHE_TTL_SECONDS

    def start_background_refresh_if_needed(self) -> None:
        """Spawn a daemon thread to refresh live prices if cache is missing or stale."""
        with self._lock:
            if self._bg_started:
                return
            self._bg_started = True
        if not self.is_cache_stale():
            return

        def _worker() -> None:
            try:
                self.refresh_sync(timeout=12.0)
            except Exception:
                pass

        t = threading.Thread(target=_worker, name="economy-live-refresh", daemon=True)
        t.start()

    def get_snapshot(self) -> dict:
        with self._lock:
            return {
                "league": self._league,
                "divine_to_chaos": round(self._divine_to_chaos, 2),
                "divine_to_exalted": round(self._divine_to_exalted, 2),
                "economy_status": self._status,
                "economy_source": self._source,
                "economy_updated_at": self._updated_at,
                "priced_items_count": len(self._items),
                "items": dict(self._items),
            }

    def refresh_sync(self, timeout: float = 12.0) -> dict:
        """
        Fetch live prices from poe.ninja with bounded timeout.
        Never raises on network error — falls back cleanly to cache/baseline.
        """
        per_req_timeout = max(1.5, min(3.5, float(timeout) / 2.5))

        with self._refresh_lock:
            league, scout_div_ex = detect_active_league(timeout=min(2.5, per_req_timeout))
            items, div_to_chaos, div_to_ex = _fetch_all_categories(league, per_req_timeout=per_req_timeout)

            # If detected league returned 0 items (e.g. poe.ninja uses Standard or alternate name), try fallback
            if not items and league != DEFAULT_LEAGUE:
                items, div_to_chaos, div_to_ex = _fetch_all_categories(
                    DEFAULT_LEAGUE, per_req_timeout=min(2.5, per_req_timeout)
                )
                if items:
                    league = DEFAULT_LEAGUE

            if not items and league.lower() != "standard":
                items, div_to_chaos, div_to_ex = _fetch_all_categories(
                    "Standard", per_req_timeout=min(2.5, per_req_timeout)
                )
                if items:
                    league = "Standard"

            if items:
                now_iso = _utc_now_iso()
                now_ts = time.time()
                final_div_ex = div_to_ex if div_to_ex > 0 else scout_div_ex
                final_div_chaos = div_to_chaos if div_to_chaos > 0 else DEFAULT_DIVINE_TO_CHAOS

                with self._lock:
                    self._league = league
                    self._divine_to_chaos = round(final_div_chaos, 2)
                    self._divine_to_exalted = round(final_div_ex, 2)
                    self._status = "live"
                    self._source = "poe.ninja (live)"
                    self._updated_at = now_iso
                    self._updated_ts = now_ts
                    self._items = items
                    self._rebuild_alnum_index_unlocked()

                self._save_cache_atomic({
                    "league": league,
                    "divine_to_chaos": round(final_div_chaos, 2),
                    "divine_to_exalted": round(final_div_ex, 2),
                    "updated_at": now_iso,
                    "updated_ts": now_ts,
                    "items": items,
                })

        return self.get_snapshot()

    def lookup_price(self, poe_ninja_name: Optional[str]) -> Tuple[Optional[float], Optional[float]]:
        """
        Look up `(live_chaos, live_divine)` for a given `poe_ninja_name`.
        Returns `(None, None)` when unmatched or running in pure offline baseline mode.
        """
        if not poe_ninja_name:
            return None, None

        norm = _normalize_name(poe_ninja_name)
        if not norm:
            return None, None

        with self._lock:
            if not self._items:
                return None, None

            # 1. Direct case-insensitive exact match
            hit = self._items.get(norm)

            # 2. Alias match
            if hit is None and norm in ITEM_ALIASES:
                hit = self._items.get(ITEM_ALIASES[norm])

            # 3. Alphanumeric normalized match (handles punctuation / leading articles)
            if hit is None:
                alnum = _normalize_alnum(norm)
                mapped_key = self._alnum_index.get(alnum)
                if mapped_key:
                    hit = self._items.get(mapped_key)

            # 4. Safe singular/plural match (e.g. "Breach Splinters" -> "Breach Splinter")
            if hit is None:
                if norm.endswith("s"):
                    hit = self._items.get(norm[:-1])
                else:
                    hit = self._items.get(norm + "s")

            if hit is None:
                return None, None

            chaos = round(float(hit["chaos"]), 2)
            div_rate = self._divine_to_chaos if self._divine_to_chaos > 0 else DEFAULT_DIVINE_TO_CHAOS
            divine = round(chaos / div_rate, 2) if chaos > 0 else round(float(hit["divine"]), 2)
            return chaos, divine


# Module-level singleton instance (cold-start safe: only reads local cache file, zero network blocking)
# Guard against dual-import singleton split (`economy_live` vs `poe2_farm_hub.economy_live`).
_peer_mod = (
    sys.modules.get("economy_live")
    if __name__ == "poe2_farm_hub.economy_live"
    else sys.modules.get("poe2_farm_hub.economy_live")
)
if _peer_mod is not None and hasattr(_peer_mod, "_DEFAULT_MANAGER"):
    _DEFAULT_MANAGER = _peer_mod._DEFAULT_MANAGER
else:
    _DEFAULT_MANAGER = EconomyLiveManager()


def get_manager() -> EconomyLiveManager:
    return _DEFAULT_MANAGER


def start_background_refresh_if_needed() -> None:
    _DEFAULT_MANAGER.start_background_refresh_if_needed()


def get_snapshot() -> dict:
    return _DEFAULT_MANAGER.get_snapshot()


def refresh_sync(timeout: float = 12.0) -> dict:
    return _DEFAULT_MANAGER.refresh_sync(timeout=timeout)


def lookup_price(poe_ninja_name: Optional[str]) -> Tuple[Optional[float], Optional[float]]:
    return _DEFAULT_MANAGER.lookup_price(poe_ninja_name)


if __name__ == "poe2_farm_hub.economy_live":
    if "economy_live" in sys.modules:
        sys.modules[__name__] = sys.modules["economy_live"]
    else:
        sys.modules["economy_live"] = sys.modules[__name__]
