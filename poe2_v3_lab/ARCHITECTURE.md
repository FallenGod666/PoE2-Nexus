# PoE2 Nexus Lab — System Architecture & Interface Contracts

> **Status:** Authoritative Blueprint (Single Source of Truth)
> **Scope:** Standalone Sandbox strictly inside `c:\Users\glenn\Desktop\dev\PoE2 Nexus\poe2_v3_lab\`
> **Golden Rule:** ZERO modifications to v2.6.0 (`execution/`, `poe2_farm_hub/`, `vaal_temple_builder/`, `PoE2 Nexus.spec` are **READ-ONLY**).
> **Compliance:** 100% ToS-safe — zero game memory reading, zero injection, zero gameplay macros. Pure read-only PoB2 XML, public Trade2 search/instant-buyout URLs, live `poe.ninja` exchange rates, clipboard text analysis, and passive `Client.txt` log tailing.

---

## 1. Strict Non-Overlapping File Ownership

Every new file MUST reside under `poe2_v3_lab/`. No engineer may edit a file owned by another role.

| Owner Role | Agent ID | Owned Files (Exclusive Write) |
| :--- | :--- | :--- |
| **Scrum Master / Architect** | `scrum_master` | `poe2_v3_lab/ARCHITECTURE.md` |
| **Pilar 1 Engineer (Optimizer)** | `backend_engineer` | `poe2_v3_lab/budget_optimizer.py` |
| **Pilar 2 Engineer (Co-Pilot)** | `core_runtime_engineer` | `poe2_v3_lab/client_log_watcher.py`, `poe2_v3_lab/copilot_engine.py` |
| **Server & Launcher Engineer** | `farm_hub_integrator` | `poe2_v3_lab/server.py`, `poe2_v3_lab/run_v3_lab.py`, `poe2_v3_lab/Abrir_PoE2_v3_Lab.bat` |
| **Frontend Architect** | `frontend_architect` | `poe2_v3_lab/web/index.html`, `poe2_v3_lab/web/styles.css`, `poe2_v3_lab/web/app.js`, `poe2_v3_lab/web/optimizer_view.js`, `poe2_v3_lab/web/copilot_view.js` |
| **QA & Performance Engineer** | `qa_performance_engineer` | `poe2_v3_lab/test_v3_lab.py` |

### Read-Only v2.6.0 Imports (Verified Public Interfaces)

Add the workspace root (`Path(__file__).resolve().parent.parent`) to `sys.path` defensively when importing from v2.6.0 modules. Always wrap optional v2.6.0 imports in `try/except` so the v3.0 Lab runs cleanly even in minimal environments.

1. **`execution/pob_engine.py` (READ-ONLY)**
   - `find_pob2_install_dir() -> str`
   - `find_pob2_builds_dir(pob_dir=None) -> str`
   - `list_pob2_builds(builds_dir=None) -> list[dict]` — returns `[{"label": str, "path": str, "mtime": float}, ...]` sorted newest first.
   - `PoB2HeadlessEngine(pob_dir=None, builds_dir=None)`:
     - `initialize() -> None` (requires local PoB2 `lua51.dll` + `Launch.lua`)
     - `load_build_file(xml_path: str) -> dict` — returns `{"ok": bool, "build_name": str, "class_name": str, "character_level": float, "main_skill": str, "full_dps": float, "combined_dps": float, "total_dps": float, "total_ehp": float, "life": float, "energy_shield": float, "jewel_sockets": list}`
     - `load_build_xml(xml_text: str, build_name="Build") -> dict`
     - `compare_item(raw_item_text: str) -> dict` — returns `{"ok": bool, "item": {...}, "slots": [{"slot_name", "slot_label", "replaced_name", "primary_dps", "full_dps", "combined_dps", "ehp", "life", "energy_shield", "tooltip_lines"}]}` (NOTE: method is `compare_item`, NOT `compare_item_text`; there is NO `get_character_stats` method on `PoB2HeadlessEngine` — parse `<PlayerStat>` directly from the XML file for full resistances/attributes/spirit/max_hits!).
     - `close() -> None`
2. **`execution/upgrade_finder.py` (READ-ONLY)**
   - `UPGRADE_SLOTS`: list of `(slot_key, trade2_category, item_class, probe_base)` covering `Helmet`, `Body Armour`, `Gloves`, `Boots`, `Amulet`, `Ring 1`, `Ring 2`, `Belt`, `Weapon 1`, `Weapon 2`, `Weapon 1 (Set 2)`, `Weapon 2 (Set 2)`.
   - `SLOT_MAP: dict[str, dict]`
   - `detect_equipped_slots_from_xml(build_xml_path: str, pob_dir: str = "") -> dict` — returns `{slot_name: {"name": str, "base": str, "weapon_category": str, "stats": {"ar", "ev", "es", "life", "ele_res", "chaos_res"}}}`.
   - `search_and_rank_upgrades(engine, slot_key, league, objective="ehp", currency="divine", max_price=5, instant_buyout=True, equipped_slots=None, max_candidates=20, progress_cb=None) -> dict` — returns `{"ok": bool, "upgrades": [...], "trade_url": str, "qid": str, "partial_rate_limit": str}`.
   - `resolve_direct_item_trade2_url(league: str, upgrade_item: dict, fallback_url: str = "") -> str` — resolves exact single-item instant-buyout Trade2 URL.
3. **`poe2_farm_hub/economy_live.py` (READ-ONLY)**
   - `get_snapshot() -> dict` — instant (< 5ms, never blocks network), returns `{"league": str, "divine_to_chaos": float, "divine_to_exalted": float, "economy_status": "live"|"cached"|"baseline", "economy_source": str, "economy_updated_at": str, "priced_items_count": int, "items": dict}`.
   - `start_background_refresh_if_needed() -> None` — spawns non-blocking daemon refresh from `poe.ninja`.
   - `lookup_price(poe_ninja_name: Optional[str]) -> tuple[Optional[float], Optional[float]]` — returns `(live_chaos, live_divine)` or `(None, None)`.
4. **`poe2_farm_hub/mechanics_data.py` (READ-ONLY, optional reference)**
   - Canonical mechanic IDs: `("ritual", "abyss", "breach", "delirium", "vaal_temple", "tablets_boss_rush", "expedition", "trials")`.

---

## 2. Exact Python Class & Method Contracts

### 2.1 Pilar 1 — `poe2_v3_lab/budget_optimizer.py`

Pure Python stdlib + optional read-only imports from `execution.pob_engine`, `execution.upgrade_finder`, `poe2_farm_hub.economy_live`. **Never blocks HTTP threads.**

#### Constants
- `DEMO_BUILD_PATH = "__demo__:assassin_blade_of_night_84"`
- `DEMO_BUILD_LABEL = "Demo: Assassin (Blade of Night Lvl 84)"`
- `OPTIMIZABLE_SLOTS = ("Helmet", "Body Armour", "Gloves", "Boots", "Amulet", "Ring 1", "Ring 2", "Belt", "Weapon 1", "Weapon 2")`

#### Public Functions

1. **`list_available_builds() -> list[dict]`**
   - Always includes the built-in Demo profile FIRST (or clearly flagged with `"is_demo": True`) AND auto-discovers real PoB2 `.xml` builds via `execution.pob_engine.list_pob2_builds()` (Documents / OneDrive / PoB2 Settings.xml).
   - Return item schema:
     ```python
     {
       "id": str,          # stable path or DEMO_BUILD_PATH
       "label": str,       # e.g. "Demo: Assassin (Blade of Night Lvl 84)" or build filename without .xml
       "path": str,        # absolute XML path or DEMO_BUILD_PATH
       "is_demo": bool,
       "mtime": float,     # Unix timestamp (0.0 for demo)
     }
     ```

2. **`audit_build(build_path: str) -> dict`**
   - If `build_path == DEMO_BUILD_PATH` (or empty/missing when demo requested), returns the realistic deterministic Assassin (Blade of Night Lvl 84) audit showing real vulnerabilities (e.g., uncapped Lightning/Chaos res, thin Boots/Ring 2/Helmet, Spirit margin).
   - For a real `.xml` file: parses `<Build>` (`level`, `className`, `ascendClassName`), `<PlayerStat stat="..." value="..."/>` (`FullDPS`/`CombinedDPS`/`TotalDPS`, `TotalEHP`, `Life`, `EnergyShield`, `Spirit`, `FireResist`, `ColdResist`, `LightningResist`, `ChaosResist`, `Str`, `Dex`, `Int`, `PhysicalMaximumHitTaken`, `FireMaximumHitTaken`, `ColdMaximumHitTaken`, `LightningMaximumHitTaken`, `ChaosMaximumHitTaken`), and `<Items>` (via `detect_equipped_slots_from_xml` or direct XML parse) to score every slot's weakness (`0..100`, higher = weaker/bigger upgrade priority) and bottleneck tags in PT-BR.
   - Raises `FileNotFoundError` if a non-demo `build_path` does not exist, or `ValueError` if XML is malformed.
   - **Exact Return Schema:**
     ```python
     {
       "build_path": str,
       "is_demo": bool,
       "name": str,
       "class_name": str,
       "level": int,
       "main_skill": str,
       "full_dps": float,
       "ehp": float,
       "life": int,
       "es": int,
       "spirit": int,
       "resistances": {"fire": int, "cold": int, "lightning": int, "chaos": int},
       "attributes": {"str": int, "dex": int, "int": int},
       "max_hits": {"phys": int, "fire": int, "cold": int, "lightning": int, "chaos": int},
       "bottlenecks_pt": list[str],   # Top 2-4 build-wide issues in PT-BR
       "slots": [
         {
           "slot": str,               # e.g. "Helmet", "Ring 2", "Weapon 1"
           "item_name": str,
           "base_type": str,
           "weakness_score": int,     # 0..100 (higher = bigger upgrade priority)
           "bottleneck_tags": list[str],  # e.g. ["Sem Chaos Res", "Vida baixa", "Base T2"]
           "stats": {"ar": int, "ev": int, "es": int, "life": int, "ele_res": int, "chaos_res": int},
         }
       ],
     }
     ```

3. **`start_optimization_job(params: dict) -> str`**
   - Validates `params`, creates a UUID `job_id`, stores initial state `"running"` in a thread-safe job registry, spawns a background daemon thread, and immediately returns `job_id: str`.
   - **Input `params` Schema (all defaults safe):**
     ```python
     {
       "build_path": str,             # default: DEMO_BUILD_PATH
       "budget_div": float,           # default: 10.0, clamped >= 0.5
       "goal": str,                   # "dps" | "ehp" | "balanced" (default: "balanced")
       "slots": str | list[str],      # "auto" (picks top 4-6 weakest slots) or explicit list of slot names
       "min_ele_res": int,            # default: 75
       "min_chaos_res": int,          # default: 0
       "keep_attributes": bool,       # default: True
       "keep_spirit": bool,           # default: True
       "use_live_trade": bool,        # default: False (False = instant multi-slot solver demo < 0.2s; True = live Trade2 + PoB2 LuaJIT with graceful fallback)
     }
     ```
   - **Solver Algorithm (Both Demo & Live Modes):**
     - Multi-Choice Knapsack / Beam Search across selected slots (including a "keep equipped / 0 Div" option per slot!) enforcing:
       1. `sum(price_div) <= budget_div`
       2. `after_res[fire|cold|lightning] >= min_ele_res` (when achievable; sets `constraints_ok` honestly!)
       3. `after_res[chaos] >= min_chaos_res`
       4. If `keep_attributes`: `after_attr >= before_attr` (or requirement floor)
       5. If `keep_spirit`: `after_spirit >= before_spirit`
     - Computes **Best Cart** + up to **2 Alternative Carts** (e.g. "Foco Máximo DPS", "Custo-Benefício / Economia") + **Buy vs Craft** heuristic tips (`verdict`: `"COMPRAR"` | `"CRAFTAR"`, `craft_est_div`, `reason_pt`) computing `buy_vs_craft_savings_div`.
     - When `use_live_trade=False`: runs deterministically over rich, realistic slot-specific PoE 2 candidate pools tuned to the audited build in **< 0.2s**.
     - When `use_live_trade=True`: queries `execution.upgrade_finder.search_and_rank_upgrades` + `resolve_direct_item_trade2_url` with `PoB2HeadlessEngine` across the chosen slots; if PoB2 is unavailable or Trade2 returns 429 rate-limit, cleanly reports fallback note in `stage_text` / `constraint_summary_pt` without crashing.

4. **`get_job_status(job_id: str) -> dict`**
   - Returns `{"job_id": job_id, "status": "not_found", "progress_pct": 0, "stage_text": "Job não encontrado.", "result": None}` if unknown (server translates `"not_found"` to HTTP 404).
   - **Exact Return Schema:**
     ```python
     {
       "job_id": str,
       "status": "running" | "done" | "error",
       "progress_pct": int,     # 0..100
       "stage_text": str,       # PT-BR live stage description
       "error": str | None,     # populated only when status == "error"
       "mode": "demo" | "live",
       "elapsed_ms": int,
       "result": {              # None while status != "done"
         "audit": dict,         # same schema as audit_build()
         "params": dict,        # normalized input params
         "best_cart": {
           "label": str,        # e.g. "Combo Ótimo (Balanceado)"
           "items": [
             {
               "slot": str,
               "item_name": str,
               "base_type": str,
               "price_div": float,
               "price_text": str,           # e.g. "2.4 Div" or "85c"
               "dps_delta_pct": float,
               "ehp_delta_pct": float,
               "res_deltas": {"fire": int, "cold": int, "lightning": int, "chaos": int},
               "attr_deltas": {"str": int, "dex": int, "int": int},
               "spirit_delta": int,
               "trade_url": str,
               "whisper": str,
               "buy_vs_craft": {
                 "verdict": "COMPRAR" | "CRAFTAR",
                 "craft_est_div": float,
                 "reason_pt": str,
               },
               "mods": list[str],
             }
           ],
           "total_cost_div": float,
           "budget_remaining_div": float,
           "net_dps_pct": float,
           "net_ehp_pct": float,
           "before_stats": {
             "full_dps": float, "ehp": float, "life": int, "es": int, "spirit": int,
             "resistances": {"fire": int, "cold": int, "lightning": int, "chaos": int},
             "attributes": {"str": int, "dex": int, "int": int},
           },
           "after_stats": {
             "full_dps": float, "ehp": float, "life": int, "es": int, "spirit": int,
             "resistances": {"fire": int, "cold": int, "lightning": int, "chaos": int},
             "attributes": {"str": int, "dex": int, "int": int},
           },
           "constraints_ok": bool,
           "constraint_summary_pt": str,
           "buy_vs_craft_savings_div": float,
         },
         "alternative_carts": list[dict],   # same schema as best_cart (0..2 items)
         "buy_vs_craft_tips": [
           {
             "slot": str,
             "item_name": str,
             "verdict": "COMPRAR" | "CRAFTAR",
             "market_div": float,
             "craft_est_div": float,
             "savings_div": float,
             "reason_pt": str,
           }
         ],
       } | None,
     }
     ```

---

### 2.2 Pilar 2 — `poe2_v3_lab/client_log_watcher.py` & `poe2_v3_lab/copilot_engine.py`

#### `poe2_v3_lab/client_log_watcher.py`
Passive, read-only `Client.txt` path detector, pure log-line parser, and non-blocking tailer thread.

1. **`detect_client_txt_path() -> Optional[str]`**
   - Checks standard Windows paths (including Steam library drives `C:`..`F:` and Steam `libraryfolders.vdf` if readable):
     - `<Steam>\steamapps\common\Path of Exile 2\logs\Client.txt`
     - `C:\Program Files (x86)\Grinding Gear Games\Path of Exile 2\logs\Client.txt`
     - `C:\Program Files\Grinding Gear Games\Path of Exile 2\logs\Client.txt`
   - Returns the first existing path string, or `None` if not installed locally.

2. **`classify_zone(zone_name: str) -> str`**
   - Pure function returning `"HIDEOUT"` | `"TOWN"` | `"MAP"` | `"UNKNOWN"`.
   - Hideout keywords: `"hideout"`, `"refúgio"`, `"ziggurat refuge"`.
   - Town keywords: `"clearfell encampment"`, `"ardura caravan"`, `"ziggurat encampment"`, `"kingsmarch"`, `"town"`.
   - All other non-empty playable zones -> `"MAP"`.

3. **`parse_client_log_line(line: str) -> Optional[dict]`**
   - Pure regex parser handling PoE 2 `Client.txt` lines (EN & PT-BR safe):
     - Zone enter: `: You have entered <Zone>.` -> `{"type": "zone_enter", "zone_name": str, "zone_type": str, "raw": str}`
     - Death: `: <CharName> has been slain.` -> `{"type": "death", "character": str, "raw": str}`
     - Incoming Trade Whisper: `@From <Player>: Hi, I would like to buy your <Item> listed for <Amount> <Currency> in <League>` -> `{"type": "whisper", "direction": "from", "player": str, "item_name": str, "offer_amount": float, "offer_currency": str, "raw": str}`
   - Returns `None` for non-matching log lines.

4. **`class ClientLogWatcher`**
   - `__init__(self, on_event: Callable[[dict], None], poll_interval: float = 0.25)`
   - `start(self, path: Optional[str] = None) -> tuple[bool, Optional[str]]` — seeks to EOF on open (so old logs don't pollute the live session), handles file truncation/rotation cleanly, emits parsed events via `on_event`.
   - `stop(self) -> None`
   - `is_running: bool` property, `path: Optional[str]` property.

#### `poe2_v3_lab/copilot_engine.py`
Thread-safe real-time session state engine, drop pricer, Waystone & Clipboard analyzer, Scam/Underprice Whisper guard, Death Autopsy advisor, and SSE pub/sub hub.

1. **`get_copilot_engine() -> CopilotEngine`** (module-level singleton accessor).
2. **`class CopilotEngine`**
   - Uses `poe2_farm_hub.economy_live` (`get_snapshot`, `lookup_price`, `start_background_refresh_if_needed`) for live pricing with instant offline baseline fallback (never blocks).
   - **Core Methods:**
     - `get_state() -> dict` — thread-safe deep snapshot with EXACT schema:
       ```python
       {
         "timestamp": str,  # ISO-8601 UTC
         "economy": {
           "league": str,
           "divine_to_chaos": float,
           "divine_to_exalted": float,
           "status": str,   # "live" | "cached" | "baseline"
         },
         "watcher": {
           "active": bool,
           "client_txt_path": str | None,
           "path_exists": bool,
           "zone_name": str,
           "zone_type": "HIDEOUT" | "TOWN" | "MAP" | "UNKNOWN",
           "bot_should_pause": bool,         # True when zone_type in ("HIDEOUT", "TOWN") (0% idle GDI pause!), False in MAP
           "in_map_seconds": int,
           "total_hideout_seconds": int,
         },
         "session": {
           "mechanic_id": str,               # e.g. "ritual", "breach", "abyss", "delirium", ...
           "mechanic_name": str,
           "maps_run": int,
           "target_maps": int,
           "investment_div": float,
           "gross_div": float,
           "net_div": float,
           "break_even_pct": float,          # 0.0 .. 999.9 (gross_div / investment_div * 100)
           "break_even_status": "crimson" | "gold" | "emerald",  # <75% crimson, 75-99.9% gold, >=100% emerald
           "realized_div_per_hour": float,
           "avg_map_seconds": int,
           "target_map_seconds": int,
           "drops_log": [
             {
               "id": str,
               "timestamp": str,
               "item_name": str,
               "quantity": int,
               "unit_div": float,
               "total_div": float,
               "price_source": "poe.ninja" | "manual" | "estimate",
             }
           ],
         },
         "realized_vs_meta": [
           {
             "mechanic_id": str,
             "name": str,
             "realized_div_h": float,
             "meta_div_h": float,
             "maps_count": int,
           }
         ],
         "death_autopsies": [
           {
             "id": str,
             "timestamp": str,
             "zone_name": str,
             "likely_cause_pt": str,
             "weakest_defense": str,
             "recommendation_pt": str,
             "waystone_mods_involved": list[str],
           }
         ],
         "whisper_alerts": [
           {
             "id": str,
             "timestamp": str,
             "player": str,
             "item_name": str,
             "offer_text": str,
             "offer_div": float,
             "market_div": float,
             "ratio_pct": float,             # offer_div / market_div * 100
             "verdict": "SCAM_ALERT" | "LOWBALL" | "FAIR" | "OVERPAY",
             "message_pt": str,
           }
         ],
         "last_waystone": {                  # None until a waystone is analyzed or simulated
           "verdict": "RUN" | "REROLL",
           "risk_score": int,                # 0..100
           "tier": int | None,
           "name": str,
           "deadly_mods": [{"mod": str, "reason_pt": str, "severity": "fatal" | "high" | "medium"}],
           "safe_mods": list[str],
           "summary_pt": str,
         } | None,
         "active_build_defenses": {
           "build_name": str,
           "life": int,
           "es": int,
           "ehp": float,
           "resistances": {"fire": int, "cold": int, "lightning": int, "chaos": int},
           "max_hits": {"phys": int, "fire": int, "cold": int, "lightning": int, "chaos": int},
         },
       }
       ```
     - `start_watching(path: Optional[str] = None) -> dict` — starts `ClientLogWatcher`, updates state, broadcasts SSE, returns `get_state()`.
     - `stop_watching() -> dict` — stops watcher, broadcasts SSE, returns `get_state()`.
     - `configure_session(mechanic_id: str, target_maps: int = 20, investment_div: float = 5.0, target_map_seconds: int = 240) -> dict` — updates session parameters, recalculates `break_even_pct` / `break_even_status`, broadcasts SSE, returns `get_state()`.
     - `reset_session() -> dict` — resets counters, `drops_log`, `death_autopsies`, `whisper_alerts`, `last_waystone` while preserving watcher status & `active_build_defenses`; broadcasts SSE; returns `get_state()`.
     - `log_drop(item_name: str, quantity: int = 1, value_div: Optional[float] = None) -> dict` — if `value_div is None`, auto-prices via `economy_live.lookup_price(item_name)` (falling back to built-in common PoE2 currency/drop baseline map if offline), updates `gross_div`, `net_div`, `break_even_*`, `realized_div_per_hour`, `realized_vs_meta`; broadcasts SSE; returns `{"drop": dict, "state": dict}`.
     - `analyze_clipboard_text(text: str) -> dict` — auto-detects:
       1. **Waystone / Map text** (contains `"Waystone"` or `"Item Class: Waystones"` or map mod patterns like `"Monsters deal"`, `"Players have -"`, `"Elemental Penetration"`, `"Cannot Regenerate"`, `"Reduced Maximum Resistances"`, `"Extra Damage as Chaos"`): cross-references against `active_build_defenses`, returns `{"kind": "waystone", "waystone": {...}, "state": dict}` with `verdict: "RUN"` or `"REROLL"`.
       2. **Item / Currency text**: extracts item name (handles PoE 2 `Ctrl+C` blocks with `Rarity:` headers OR plain item name like `"Divine Orb"` / `"An Audience with the King"`), looks up live `poe.ninja` price (`chaos` + `divine`), returns `{"kind": "price_check", "price_check": {"item_name": str, "chaos": float | None, "divine": float | None, "formatted": str, "found": bool, "source": str}, "state": dict}`.
     - `simulate_event(event_type: str) -> dict` — 1-click simulation supporting ALL 7 canonical triggers:
       - `"enter_map"`: transitions zone to a high-tier PoE 2 map (e.g. `"Savannah (Tier 15)"`, `zone_type="MAP"`, `bot_should_pause=False`), increments `maps_run`, starts map timer.
       - `"enter_hideout"`: returns to `"Dreadnought Hideout"` (`zone_type="HIDEOUT"`, `bot_should_pause=True`), records completed map duration into `avg_map_seconds` & updates `realized_vs_meta`.
       - `"drop_jackpot"`: logs a realistic high-value drop (e.g. `"An Audience with the King"` or `"Divine Orb"` x2) priced via `economy_live`, pushing break-even bar upward.
       - `"death_oneshot"`: generates a detailed `death_autopsies` entry diagnosing the build's weakest resistance / max-hit + active waystone mods.
       - `"whisper_scam"`: injects an incoming whisper offering ~20% of real market value -> `verdict="SCAM_ALERT"`.
       - `"whisper_fair"`: injects an incoming whisper at ~100% market value -> `verdict="FAIR"`.
       - `"waystone_deadly"`: runs `analyze_clipboard_text` on a realistic deadly T15 Waystone (e.g. `-12% Max Resistances` + `Monsters gain 45% Extra Chaos` + `Elemental Penetration`) -> `verdict="REROLL"`.
       - Unknown `event_type` raises `ValueError`.
       - Broadcasts SSE and returns `{"event_type": event_type, "state": dict}`.
     - `set_active_build_defenses(audit: dict) -> None` — syncs `active_build_defenses` whenever Pilar 1 audits a build (optional helper called by `server.py`), broadcasts SSE.
     - `subscribe() -> queue.Queue` and `unsubscribe(q: queue.Queue) -> None` — bounded `Queue(maxsize=32)` per SSE client; slow clients drop oldest frame instead of blocking engine threads.

---

## 3. Exact REST + SSE API Contract (`server.py`, `run_v3_lab.py`, `Abrir_PoE2_v3_Lab.bat`)

### Runtime & Isolation Rules
- **Host:** `127.0.0.1` ONLY (loopback).
- **Default Port:** `8780` (NEVER collides with Farm Hub on `8765`). `run_v3_lab.py` checks `/api/health` on `8780` first (verifying `data.get("service") == "poe2-v3-lab"`), or picks the first free port in `8780..8799`.
- **Server Class:** `ThreadingHTTPServer` with `daemon_threads = True`, `allow_reuse_address = True`.
- **Testable Factory:** `create_server(host="127.0.0.1", port=8780) -> ThreadingHTTPServer` so `test_v3_lab.py` can spin up ephemeral servers on `port=0`.
- **Cold Start:** `< 100ms` (starts `economy_live.start_background_refresh_if_needed()` asynchronously; never waits on network).

### REST & SSE Endpoints

| Method | Path | Request Body (JSON) | Response (JSON / Stream) | Status |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | — | `{"ok": true, "service": "poe2-v3-lab", "version": "3.0.0-lab", "port": int, "economy_status": str}` | `200` |
| `GET` | `/api/optimizer/builds` | — | `{"ok": true, "builds": list[dict]}` | `200` |
| `POST` | `/api/optimizer/audit` | `{"build_path": str}` | `{"ok": true, "audit": dict}` (also syncs defenses to `CopilotEngine`) | `200` / `400` / `404` |
| `POST` | `/api/optimizer/run` | `{"build_path", "budget_div", "goal", "slots", "min_ele_res", "min_chaos_res", "keep_attributes", "keep_spirit", "use_live_trade"}` | `{"ok": true, "job_id": str, "status": "running"}` | `202` |
| `GET` | `/api/optimizer/job/<job_id>` | — | `{"ok": true, "job": <get_job_status dict>}` | `200` / `404` |
| `GET` | `/api/copilot/state` | — | `{"ok": true, "state": <get_state dict>}` | `200` |
| `GET` | `/api/copilot/stream` | — | **SSE (`Content-Type: text/event-stream`)**: immediately sends `event: state\ndata: <json of state>\n\n`, then pushes updates on every state mutation + `: keepalive\n\n` every 15s. | `200` |
| `POST` | `/api/copilot/config` | `{"mechanic_id", "target_maps", "investment_div", "target_map_seconds", "watch_action"?: "start"|"stop", "client_txt_path"?: str}` | `{"ok": true, "state": dict}` | `200` / `400` |
| `POST` | `/api/copilot/drop` | `{"item_name": str, "quantity"?: int, "value_div"?: float\|null}` | `{"ok": true, "drop": dict, "state": dict}` | `200` / `400` |
| `POST` | `/api/copilot/clipboard` | `{"text": str}` | `{"ok": true, "kind": "waystone"\|"price_check", "waystone"?: dict, "price_check"?: dict, "state": dict}` | `200` / `400` |
| `POST` | `/api/copilot/simulate` | `{"event_type": str}` | `{"ok": true, "event_type": str, "state": dict}` | `200` / `400` |
| `POST` | `/api/copilot/reset` | `{}` (optional) | `{"ok": true, "state": dict}` | `200` |

### Static Web Routes
- `GET /` and `GET /?popout=copilot` -> serves `poe2_v3_lab/web/index.html` (`text/html; charset=utf-8`)
- `GET /styles.css` -> `text/css; charset=utf-8`
- `GET /app.js`, `GET /optimizer_view.js`, `GET /copilot_view.js` -> `application/javascript; charset=utf-8`
- Strict path-traversal block (403/404 for `..` or files outside `poe2_v3_lab/web/`).
- `Cache-Control: no-store` on all responses.
- Invalid JSON body on `POST` -> `400 {"ok": false, "error": "..."}`.

### Launcher & Batch Script
- **`poe2_v3_lab/run_v3_lab.py`**: Starts `ThreadingHTTPServer` in background thread (or reuses healthy existing `poe2-v3-lab` instance on `127.0.0.1:8780`), opens Microsoft Edge / Chrome in `--app=http://127.0.0.1:<port>` native desktop mode (fallback: `webbrowser.open`), supports `--no-browser`, `--port`, `--popout` (opens `/?popout=copilot` in compact window `460,820`).
- **`poe2_v3_lab/Abrir_PoE2_v3_Lab.bat`**: Runs `.venv\Scripts\python.exe "%~dp0run_v3_lab.py"` (with fallback to `python`) with zero external dependencies.

### Frontend UI Contract (`poe2_v3_lab/web/`)
- **Zero CDN, zero frameworks**: Pure HTML5, CSS3, Vanilla ES6 modules/scripts.
- **Visual System**: Dark PoE 2 Obsidian (`#0c0e13` / `#141821`) + Antiqued Gold (`#d4a656`) + Emerald (`#2dd4bf`) / Crimson (`#f43f5e`) semantic signals, crisp typography using system UI + monospace numeric alignment (`font-variant-numeric: tabular-nums`).
- **Two Top-Level Pillars** (tab navigation in `app.js`):
  1. **Pilar 1 — Multi-Slot Budget Optimizer (`optimizer_view.js`)**: Build selector (auto-loads Demo on startup + real PoB2 builds), instant Build Audit card (DPS, EHP, Res caps, Attrs, Spirit, slot weakness badges), Budget & Goal form (`budget_div`, `goal`, `min_ele_res`, `min_chaos_res`, `keep_attributes`, `keep_spirit`, `use_live_trade` toggle with clear "Modo Demo (<0.2s)" vs "Live Trade2" badge), async progress bar polling `/api/optimizer/job/<id>`, Best Cart + Alternative Carts with Before→After stat diff table, direct `trade_url` + 1-click Copy Whisper button, and **Buy vs Craft** verdict badges.
  2. **Pilar 2 — Live Session Co-Pilot (`copilot_view.js`)**: Real-time **SSE (`EventSource('/api/copilot/stream')`)** connection (with graceful auto-reconnect & live indicator), Zone & Combat Pause banner (`HIDEOUT` vs `MAP — BOT PAUSED`), Break-Even Progress Bar (`crimson` / `gold` / `emerald`), Session KPIs (`Div/h`, `Net Div`, `Avg Map Time`), Realized vs Meta bar comparison, Quick Drop Logger, Clipboard Analyzer textarea (`Ctrl+V` Waystone ✅ RUN / ❌ REROLL or Item Price Check), Death Autopsy feed, Whisper Scam Guard alerts, **1-Click Simulation Deck** (all 7 simulation buttons), and **"Pop-Out Co-Pilot HUD"** button opening `/?popout=copilot`.
- **Pop-Out Mode (`/?popout=copilot`)**: Hides top tabs/Pilar 1 and renders a compact, scrollable single-column Co-Pilot HUD optimized for second-monitor / side-by-side play.
- **Zero Clipping & 60 FPS**: Natural vertical scrolling on `1280×720`, `1366×768`, and `1080p@150% DPI`; never locks `body { overflow: hidden }`.

---

## 4. Eight Mandatory QA Quality Gates (`poe2_v3_lab/test_v3_lab.py`)

`test_v3_lab.py` MUST run cleanly with `.venv\Scripts\python.exe -m unittest poe2_v3_lab/test_v3_lab.py -v` (or direct script execution) in **< 10 seconds** with **zero live internet dependency** and **zero PoE 2 client required**.

| Gate | Name | Verification Criteria |
| :--- | :--- | :--- |
| **Q1** | **v2.6.0 Isolation & Read-Only Guard** | Confirms all v3.0 files reside inside `poe2_v3_lab/`, no `poe2_v3_lab` file writes to `execution/` or `poe2_farm_hub/`, and `GET /api/health` identifies `service == "poe2-v3-lab"` on port `8780` (isolated from Farm Hub `8765`). |
| **Q2** | **Pilar 1 Build Discovery & Audit** | `list_available_builds()` always includes the Demo build; `audit_build(DEMO_BUILD_PATH)` returns valid non-zero DPS/EHP/Life/Res/Attrs/Spirit/MaxHits + ranked slot weaknesses; also verifies parsing a synthetic temporary PoB2 `.xml` file. |
| **Q3** | **Pilar 1 Multi-Slot Constraint Solver & Speed** | `start_optimization_job(..., use_live_trade=False)` completes in `< 1.0s`, returns `status == "done"`, `best_cart.total_cost_div <= budget_div`, respects `min_ele_res` / `min_chaos_res` / `keep_attributes` / `keep_spirit`, includes `alternative_carts` & `buy_vs_craft_tips`, and every cart item has valid `trade_url`, `whisper`, and `buy_vs_craft`. |
| **Q4** | **Pilar 2 `Client.txt` Parser & Watcher** | `parse_client_log_line()` accurately parses zone enter (`HIDEOUT` / `MAP`), player death, and incoming trade whisper; `ClientLogWatcher` tails a real temporary `Client.txt` file and emits appended lines within `< 1.0s` without replaying pre-existing lines. |
| **Q5** | **Pilar 2 Session Math, Pricing & Clipboard** | `log_drop()` auto-prices known currency (e.g. `"Divine Orb"`), updates `gross_div`/`net_div`/`break_even_pct` & transitions `break_even_status` (`crimson` -> `gold` -> `emerald`); `analyze_clipboard_text()` detects a deadly Waystone as `REROLL` and a safe Waystone as `RUN`, plus returns a valid `price_check` for currency text. |
| **Q6** | **Pilar 2 1-Click Simulation Suite** | Exercises ALL 7 `simulate_event()` triggers (`enter_map`, `enter_hideout`, `drop_jackpot`, `death_oneshot`, `whisper_scam`, `whisper_fair`, `waystone_deadly`) and verifies state mutations (`bot_should_pause`, `maps_run`, `drops_log`, `death_autopsies`, `whisper_alerts` with `SCAM_ALERT`/`FAIR`, `last_waystone.verdict == "REROLL"`). |
| **Q7** | **HTTP REST + Live SSE Streaming** | Spins up ephemeral `server.create_server("127.0.0.1", 0)`, tests all 12 REST endpoints (including `202` async job + poll to `done`, `400` on invalid JSON, `404` on unknown job, static asset serving, and path-traversal block), AND opens a real streaming `GET /api/copilot/stream` client confirming initial `event: state` frame + live pushed frame after `POST /api/copilot/simulate`. |
| **Q8** | **Frontend Static & Zero-CDN Hygiene** | Inspects `web/index.html`, `styles.css`, `app.js`, `optimizer_view.js`, `copilot_view.js`: confirms zero external CDN URLs (`http://`/`https://` `<script>` or `<link>`), zero `overflow: hidden` body lock, valid `/?popout=copilot` support, and every REST/SSE endpoint called in JS matches `server.py` exactly. |
