# PoE 2 Build Architect (Standalone Lab) — System Architecture & Interface Contracts

> **Status:** Authoritative Blueprint (Single Source of Truth)
> **Scope:** Standalone Build Planner, 60 FPS Official Passive Tree Visualizer & PoB2 XML Studio strictly inside `c:\Users\glenn\Desktop\dev\PoE2 Nexus\poe2_build_architect\`
> **Port Isolation:** Default `127.0.0.1:8790` (auto-scan `8790..8810`) — **strictly isolated** from Farm Hub (`8765`) and v3.0 Lab (`8780`).
> **Golden Rule:** ZERO modifications outside `poe2_build_architect/` (`execution/`, `poe2_farm_hub/`, `poe2_v3_lab/`, `vaal_temple_builder/`, `PoE2 Nexus.spec` are **READ-ONLY**).
> **Compliance:** 100% ToS-Safe — zero game memory reading, zero DLL injection, zero gameplay macros. Pure read-only PoB2 `tree.json` & `.xml` parsing, local stdlib HTTP server, public `poe.ninja` / Trade2 links, and HTML5 `<canvas>` rendering.

---

## 1. Strict Zero-Overlap File Ownership

Every file in this sprint resides exclusively under `poe2_build_architect/`. No specialist may edit another specialist's owned files.

| Owner Role | Agent ID (`TypeName`) | Owned Files (Exclusive Write) |
| :--- | :--- | :--- |
| **Release Scrum Master & Architect** | `poe2_release_scrum` | `poe2_build_architect/ARCHITECTURE.md` |
| **PoB2 Tree Graph & Math Engineer** | `pob2_math_engineer` | `poe2_build_architect/tree_loader.py` |
| **Build Catalog & Economy Quant** | `trade2_economy_quant` | `poe2_build_architect/builds_catalog.py` |
| **Server, State & Launcher Integrator** | `farm_hub_integrator` | `poe2_build_architect/__init__.py`, `poe2_build_architect/server.py`, `poe2_build_architect/run_architect.py`, `poe2_build_architect/Abrir_Build_Architect.bat` |
| **60 FPS Canvas & Web UI Architect** | `ui_polish_architect` | `poe2_build_architect/web/index.html`, `poe2_build_architect/web/styles.css`, `poe2_build_architect/web/app.js`, `poe2_build_architect/web/tree_canvas.js` |
| **Full-Suite QA Certifier** | `release_qa_engineer` | `poe2_build_architect/test_build_architect.py` |

### Verified Read-Only Imports from Existing Studio Modules

Always prepend `Path(__file__).resolve().parent.parent` to `sys.path` defensively and wrap optional studio imports in `try/except` so `poe2_build_architect` boots cleanly standalone:

1. **`execution/pob_engine.py` (READ-ONLY)**
   - `find_pob2_install_dir() -> str` — discovers `%APPDATA%\Path of Building Community (PoE2)` (and Registry/LocalAppData fallbacks).
   - `find_pob2_builds_dir(pob_dir=None) -> str` — discovers `%USERPROFILE%\Documents\Path of Building (PoE2)\Builds` (and OneDrive / `Settings.xml` custom paths).
   - `list_pob2_builds(builds_dir=None) -> list[dict]` — returns `[{"label": str, "path": str, "mtime": float}, ...]` sorted newest first.
2. **`poe2_farm_hub/economy_live.py` (READ-ONLY)**
   - `get_snapshot() -> dict` — instant (`< 5ms`, never blocks HTTP), returns `{"league": str, "divine_to_chaos": float, "divine_to_exalted": float, "economy_status": "live"|"cached"|"baseline", "economy_updated_at": str, "items": dict}`.
   - `start_background_refresh_if_needed() -> None` — spawns non-blocking daemon refresh from `poe.ninja`.
   - `lookup_price(poe_ninja_name: Optional[str]) -> tuple[Optional[float], Optional[float]]` — returns `(live_chaos, live_divine)` or `(None, None)`.

---

## 2. Verified Ground-Truth PoB2 `tree.json` (`1_0` / `0_5`) & `.xml` Facts

Audited directly against local `C:\Users\glenn\AppData\Roaming\Path of Building Community (PoE2)\TreeData\1_0\tree.json` and `Classes/PassiveTree.lua`:

- **Tree versions available:** `1_0` (preferred), fallback order `("1_0", "0_5", "0_4", "0_3")`.
- **Total scale (`1_0`):** `5,459` nodes (`1,328` notables, `38` keystones, `66` jewel sockets, `26` ascendancy starts, `436` `isOnlyImage` decorative nodes, `305` `isAttribute`, `175` `isSwitchable`), `2,054` groups, world bounds `x ∈ [-24088, +24444]`, `y ∈ [-24500, +24702]`.
- **CRITICAL — `groups` is a 1-indexed JSON array (`list`):**
  - `node["group"]` is `1..len(groups)`. Always resolve via `group_obj = groups[node["group"] - 1]`.
- **CRITICAL — Exact PoB2 `(x, y)` coordinate formula (verified in `PassiveTree.lua` L573–576):**
  ```python
  group_obj = groups[int(node["group"]) - 1]
  orbit = int(node.get("orbit", 0))
  orbit_idx = int(node.get("orbitIndex", 0))
  angle = constants["orbitAnglesByOrbit"][orbit][orbit_idx]
  radius = constants["orbitRadii"][orbit]
  x = round(group_obj["x"] + math.sin(angle) * radius, 1)
  y = round(group_obj["y"] - math.cos(angle) * radius, 1)
  ```
- **CRITICAL — Directed `connections` in JSON MUST be symmetrized:**
  - Nodes store `connections: [{"id": int, "orbit": int}, ...]`, where leaf notables often have `connections: []` because their parent lists them. Building the undirected adjacency graph MUST insert both `u <-> v`.
- **CRITICAL — Graph Traversal Hygiene:**
  - Exclude `isOnlyImage == True` nodes completely from allocatable nodes and edges.
  - Exclude `isHideConnection == True` links from visual rendering and main-tree traversal.
  - Separate **Main Tree Graph** (`not node.get("ascendancyName")`) from **Ascendancy Subgraphs** (`node.get("ascendancyName") == asc_name`): class start nodes link to ascendancy start nodes in raw JSON, so main-tree BFS MUST NOT cross into ascendancy nodes (and ascendancy BFS starts strictly from the matching `isAscendancyStart == True` node).
  - Nodes with `unlockConstraint` (e.g., Oracle hidden `Unseen Path` passives) MUST NOT be used as intermediate transit bridges for non-Oracle builds.
- **Verified Class Start Nodes & PoE 2 Classes (`1_0`):**
  - `classesStart` attribute on root nodes:
    - `61525` (`TEMPLAR`): `["Templar", "Druid"]`
    - `44683` (`SIX`): `["Shadow", "Monk"]`
    - `47175` (`MARAUDER`): `["Marauder", "Warrior"]`
    - `50459` (`RANGER`): `["Ranger", "Huntress"]`
    - `50986` (`DUELIST`): `["Duelist", "Mercenary"]`
    - `54447` (`WITCH`): `["Witch", "Sorceress"]`
  - Official `classes` list & Ascendancies in `1_0/tree.json`:
    - **Druid:** `Shaman` (start `35535`: *Furious Wellspring*, *Druidic Champion*, *Bringer of the Apocalypse*, *Turning of the Seasons*, *Reactive Growth*, *Avatar of Evolution*, *Sacred Flow*, *Wisdom of the Maji*), `Oracle` (start `42761`: *Forced Outcome*, *The Unseen Path*, *Converging Paths*, *Fateful Vision*, *The Lesser Harm*, *Harmony Within*, *Entwined Realities*, *Unnamed Heartwood*)
    - **Shadow:** `Assassin`, `Infiltrator`
    - **Sorceress:** `Stormweaver`, `Chronomancer`, `Disciple of Varashta`
    - **Ranger:** `Deadeye`, `Pathfinder`
    - **Warrior:** `Titan`, `Warbringer`, `Smith of Kitava`
    - **Witch:** `Infernalist`, `Blood Mage`, `Lich`, `Abyssal Lich`
    - **Monk:** `Invoker`, `Acolyte of Chayula`, `Martial Artist`
    - **Huntress:** `Amazon`, `Spirit Walker`, `Ritualist`
    - **Mercenary:** `Gemling Legionnaire`, `Witchhunter`, `Tactician`
    - **Duelist:** `Master at Arms`, `Knight`
- **Verified Real PoB2 `.xml` Structure (`assassin.xml` / `Cronomancer.xml`):**
  ```xml
  <PathOfBuilding2>
    <Build level="88" targetVersion="0_1" className="Shadow" ascendClassName="Infiltrator" mainSocketGroup="1" viewMode="TREE">
      <PlayerStat stat="Life" value="2450"/>
    </Build>
    <Tree activeSpec="1">
      <Spec title="Lvl 100 Endgame" treeVersion="1_0" classId="4" ascendClassId="2" nodes="60,162,722,..."/>
    </Tree>
    <Skills activeSkillSet="1">...</Skills>
    <Items activeItemSet="1">...</Items>
    <Notes>...</Notes>
  </PathOfBuilding2>
  ```

---

## 3. Exact Python Module & Method Contracts

### 3.1 `poe2_build_architect/tree_loader.py` (`pob2_math_engineer`)

Zero external dependencies (Python stdlib only + optional read-only `execution.pob_engine`). Thread-safe lazy singleton cache so `tree.json` is parsed **once** at startup/first access (`< 150ms` cold load, `< 1ms` cached reads).

#### Constants
- `MILESTONE_LEVELS = (15, 30, 50, 70, 85, 100)`
- `PREFERRED_TREE_VERSIONS = ("1_0", "0_5", "0_4", "0_3")`
- `CLASS_TO_POB_IDS: dict[str, tuple[int, dict[str, int]]]` — maps `(class_name -> (classId, {asc_name: ascendClassId}))` for valid PoB2 XML export.

#### Public Class & Singleton Accessor
- `get_tree_loader(pob_dir: Optional[str] = None, force_fallback: bool = False) -> PassiveTreeLoader`
- `class PassiveTreeLoader`:
  - **Attributes / Properties:**
    - `source: str` — `"pob2_local"` or `"bundled_fallback"`
    - `tree_version: str` — e.g. `"1_0"`, `"0_5"`, or `"fallback_1_0"`
    - `nodes: dict[int, dict]` — normalized node table (`id, x, y, name, type, asc, stats, is_start, classes_start, unlock_constraint`)
      - Canonical `type` values: `"start" | "asc_start" | "keystone" | "notable" | "jewel" | "small"`
    - `main_adj: dict[int, set[int]]` — symmetric undirected adjacency for main tree ONLY (excludes `isOnlyImage`, excludes ascendancy nodes, excludes hidden connections)
    - `asc_adj: dict[str, dict[int, set[int]]]` — symmetric undirected adjacency per ascendancy name
    - `class_start_node: dict[str, int]` — maps class name (case-normalized + exact) to root start node ID
    - `asc_start_node: dict[str, int]` — maps ascendancy name to its `isAscendancyStart` node ID
    - `bounds: dict[str, float]` — `{"min_x", "max_x", "min_y", "max_y"}`
  - **Fallback Bundled Tree Subset:**
    - When no local PoB2 `tree.json` exists (or `force_fallback=True` for unit tests), builds a deterministic, topologically connected compact PoE 2 tree (~180–260 nodes) containing all 6 class start sectors, all 10 classes + ascendancy wheels (`Shaman`, `Oracle`, `Assassin`, `Infiltrator`, `Stormweaver`, `Chronomancer`, `Deadeye`, `Titan`, `Infernalist`, `Invoker`, `Amazon`, `Gemling Legionnaire`), and key notables so every catalog build and canvas feature works out-of-the-box even on machines without PoB2 installed!

#### Required Public Methods on `PassiveTreeLoader`

1. **`get_compact_graph_payload() -> dict`** (cached serialized payload for `< 20ms` `/api/tree/graph`):
   ```python
   {
     "tree_version": str,
     "source": "pob2_local" | "bundled_fallback",
     "bounds": {"min_x": float, "max_x": float, "min_y": float, "max_y": float},
     "class_starts": {class_name: int, ...},
     "asc_starts": {asc_name: int, ...},
     "asc_centers": {asc_name: {"x": float, "y": float}, ...},
     # Compact array rows for fast JSON transfer & 60 FPS Canvas parse:
     # [id, x, y, name, type_code, asc_name_or_empty, stats_list]
     # type_code: 0=small, 1=notable, 2=keystone, 3=jewel, 4=class_start, 5=asc_start
     "nodes": [[int, float, float, str, int, str, list[str]], ...],
     # Deduplicated undirected edges [a, b] where a < b (main + ascendancy)
     "edges": [[int, int], ...],
   }
   ```

2. **`find_node_id(name_or_id: Union[int, str], ascendancy: Optional[str] = None, prefer_near: Optional[int] = None) -> Optional[int]`**
   - Resolves an integer ID directly, exact node name (case-insensitive), or closest substring/token match (picking the node closest in graph distance to `prefer_near` if multiple notables share a name).

3. **`build_connected_milestones(class_name: str, ascendancy_name: str, target_notables_by_stage: dict[int, list[str]], ascendancy_targets_by_stage: Optional[dict[int, list[str]]] = None) -> dict`**
   - **Core Guarantee (ZERO Disconnected / Floating Nodes):**
     - Starts with `allocated_main = {class_start_id}` and `allocated_asc = {asc_start_id}` (when ascendancy points are unlocked).
     - Processes stages in strictly ascending level order (e.g. `15, 30, 50, 70, 85, 100`).
     - For each target notable/keystone in stage `L`:
       - Runs multi-source unweighted BFS (with slight weight penalty against crossing unwanted keystones or `unlockConstraint` nodes unless targeted/Oracle) from the **entire current `allocated_main` frontier** to the target node.
       - Adds the entire shortest connecting path to `allocated_main`.
       - If a target name does not exist in an older tree version (`0_5` vs `1_0`), resolves gracefully via stat/keyword match or skips cleanly without ever breaking connectivity!
     - Does the exact same multi-source BFS on `asc_adj[ascendancy_name]` from `allocated_asc` for `ascendancy_targets_by_stage` (capping ascendancy major steps at 2 / 4 / 6 / 8 points corresponding to Trials 1–4).
     - **Post-condition verified before return:** Every stage's `node_ids` induces a **single connected component** containing `class_start_id`, every stage's `ascendancy_node_ids` (if non-empty) induces a **single connected component** containing `asc_start_id`, and `stage[i] ⊆ stage[i+1]` monotonically!
   - **Return Schema:**
     ```python
     {
       "class_start_id": int,
       "asc_start_id": Optional[int],
       "milestones": {
         15: {
           "level": 15,
           "node_ids": list[int],            # cumulative connected main-tree nodes (incl. start)
           "new_node_ids": list[int],        # delta added in this bracket
           "ascendancy_node_ids": list[int], # cumulative connected asc nodes
           "new_asc_node_ids": list[int],    # delta asc nodes in this bracket
           "point_count": int,               # len(node_ids) - 1 (excluding class start)
           "asc_point_count": int,           # len(ascendancy_node_ids) - 1 (or 0)
           "resolved_notables": list[str],   # human names of notables hit in this stage
         },
         ...
       }
     }
     ```

4. **`verify_connectivity(node_ids: Iterable[int], root_id: int, ascendancy: Optional[str] = None) -> tuple[bool, list[int]]`**
   - BFS from `root_id` restricted to `set(node_ids)` using `asc_adj[ascendancy]` if `ascendancy` else `main_adj`.
   - Returns `(is_connected: bool, disconnected_ids: list[int])`.

5. **`parse_pob2_xml(xml_path_or_text: str) -> dict`**
   - Accepts either an existing file path or raw XML string.
   - Extracts `build_name`, `class_name`, `ascendancy_name`, `level`, `tree_version`, `allocated_main_ids`, `allocated_asc_ids`, `all_allocated_ids`, `stats` (`FullDPS`, `TotalEHP`, `Life`, `EnergyShield`, `Spirit`, resistances), `skills` (socket groups & gem names), and `items` (equipped slot names & titles).
   - Raises `FileNotFoundError` for missing file paths or `ValueError` for malformed XML.

6. **`diff_character_vs_guide(xml_path_or_text: str, guide_milestones: dict, target_level: Optional[int] = None) -> dict`**
   - Parses user's real PoB2 `.xml` and compares against the guide's milestone at `target_level` (defaults to the next milestone `>= user.level`, or `100` if capped).
   - Categorizes nodes cleanly:
     - `allocated_matched`: nodes user HAS that are in the guide (up to Lvl 100)
     - `next_points`: up to 15 highest-priority guide nodes in the current/next bracket that are **adjacent to or reachable next** from user's current tree (for Gold pulsing guidance!)
     - `future`: remaining guide nodes for later brackets
     - `extra_off_guide`: nodes user allocated that are NOT in the guide's Lvl 100 tree (respec candidates)
   - Also computes `match_pct`, `user_level`, `user_class`, `user_ascendancy`, `target_milestone_level`, `summary_pt`, and ascendancy diff (`asc_matched`, `asc_next`, `asc_extra`).

7. **`slice_allocated_nodes_into_milestones(class_name: str, ascendancy_name: str, allocated_main_ids: list[int], allocated_asc_ids: list[int]) -> dict`**
   - Used by **Import Any PoB2 XML as Custom Interactive Guide**: runs BFS traversal outward from `class_start_id` strictly within the imported node set (ensuring every intermediate slice `Lvl 15 / 30 / 50 / 70 / 85 / 100` is 100% connected with ZERO floating nodes!).

8. **`export_build_to_pob2_xml(build_detail: dict, level: int = 100) -> str`**
   - Generates a valid, ready-to-open **Path of Building 2 `.xml`** string (`<PathOfBuilding2>`) containing `<Build>`, `<Tree activeSpec="1"><Spec treeVersion="1_0" classId="..." ascendClassId="..." nodes="...">`, `<Skills>` populated from the build's gem links, `<Items>` placeholder/summary slots, and `<Notes>` with the build's Lvl 1→100 roadmap & synergy notes.

---

### 3.2 `poe2_build_architect/builds_catalog.py` (`trade2_economy_quant`)

Pure Python stdlib + read-only `poe2_build_architect.tree_loader` + read-only `poe2_farm_hub.economy_live`.

#### Class & Build Roster (Mandatory Coverage)

Organized by **Class → Ascendancy → Builds**, covering **9+ PoE 2 classes** and **13+ rich verified builds**, with **3 Flagship deep Druid Lvl 1→100 guides**:

| Class | Ascendancy | Build ID | Title | Tier | Tag |
| :--- | :--- | :--- | :--- | :---: | :---: |
| **Druid** *(Flagship)* | **Shaman** | `druid_shaman_wyvern_flame_breath` | Wyvern Flame Breath (Apocalypse Rage Caster) | `S+` | `META` |
| **Druid** *(Flagship)* | **Oracle** | `druid_oracle_wyvern_crit_flame` | Wyvern Crit Flame Breath (Forced Outcome Boss Melter) | `S+` | `META` |
| **Druid** *(Flagship)* | **Shaman** | `druid_shaman_bear_slam` | Bear Maul & Rampage Slam (Infinite Rage Juggernaut) | `S` | `META` |
| **Shadow** | **Assassin** | `shadow_assassin_blade_of_night` | Blade of Night Crit Poison | `S` | `META` |
| **Shadow** | **Infiltrator** | `shadow_infiltrator_ambush_trap` | Ambush Shadow Strike (Off-Meta Boss Killer) | `A` | `OFF-META` |
| **Sorceress** | **Stormweaver** | `sorceress_stormweaver_spark_archmage` | Archmage Spark & Lightning Conduit | `S+` | `META` |
| **Sorceress** | **Chronomancer** | `sorceress_chronomancer_comet_freeze` | Time Freeze Comet CoC | `S` | `OFF-META` |
| **Ranger** | **Deadeye** | `ranger_deadeye_lightning_arrow` | Tailwind Lightning Arrow & Rod | `S+` | `META` |
| **Warrior** | **Titan** | `warrior_titan_stampede_slam` | Hulking Form Stampede & Hammer of the Gods | `S` | `META` |
| **Witch** | **Infernalist** | `witch_infernalist_demon_flameblast` | Demon Form Arsonist / Flameblast | `S` | `META` |
| **Monk** | **Invoker** | `monk_invoker_ice_strike_shatter` | Ice Strike & Herald of Ice Shatter | `S+` | `META` |
| **Huntress** | **Amazon** | `huntress_amazon_lightning_spear` | Critical Strike Lightning Spear | `S` | `META` |
| **Mercenary** | **Gemling Legionnaire** | `mercenary_gemling_stat_stacker` | Attribute-Stacking Galvanic / Pillar | `S` | `META` |

#### Live Economy & Optional Non-Blocking `poe.ninja` Meta Enrichment
- **Live Cost Estimation:** Uses `poe2_farm_hub.economy_live.get_snapshot()` and `lookup_price()` (zero network blocking!) to compute live `estimated_cost_div` (budget / endgame / min-max) and item prices in Divines/Chaos. Calls `start_background_refresh_if_needed()` once lazily.
- **Optional Non-Blocking `poe.ninja` Meta Popularity:** Background daemon thread (with strict 4s timeout and silent graceful fallback to curated baseline `% share` & `meta_snapshot_status: "live" | "cached" | "baseline"`) enriches class/ascendancy popularity percentages without EVER blocking startup or API responses.
- **Trade2 1-Click Search Links:** Every gear/synergy item includes a clean `trade_url` built with `urllib.parse.quote` pointing to `https://www.pathofexile.com/trade2/search/poe2/<league>?q=<json>` so players open filtered Trade2 searches in 1 click.

#### Public Functions in `builds_catalog.py`
1. `get_catalog() -> BuildCatalog` (singleton)
2. `catalog.list_classes() -> dict` — returns all classes, ascendancies, build counts, flagship tags, and live economy/meta summary.
3. `catalog.list_builds(class_name: str = "", ascendancy: str = "", meta_only: Optional[bool] = None) -> list[dict]` — returns filtered build cards (including imported custom PoB2 guides!).
4. `catalog.get_build_detail(build_id: str) -> Optional[dict]` — returns full build payload with resolved **connected milestones** from `tree_loader.build_connected_milestones(...)` cached in memory (`< 5ms` after first resolution).
5. `catalog.import_pob_xml_as_build(xml_path: str, custom_title: Optional[str] = None) -> dict` — parses any local PoB2 `.xml`, slices allocated nodes into 100% connected milestones via `tree_loader.slice_allocated_nodes_into_milestones(...)`, registers it in the catalog (with `id = "custom_<slug>_<hash>"`, `is_custom = True`), and returns the full build detail + card so the user can browse, track, and re-export it immediately.
6. `catalog.restore_custom_builds(custom_records: list[dict]) -> int` — reloads previously imported custom builds saved in `architect_state.json` on server startup.
7. `catalog.get_meta_status() -> dict` — returns economy & optional `poe.ninja` snapshot metadata.

#### Canonical Build Card & Build Detail JSON Schemas

**Build Card (`GET /api/builds` item):**
```json
{
  "id": "druid_shaman_wyvern_flame_breath",
  "title": "Wyvern Flame Breath (Apocalypse Rage Caster)",
  "class_name": "Druid",
  "ascendancy": "Shaman",
  "tier": "S+",
  "meta_tag": "META",
  "is_flagship": true,
  "is_custom": false,
  "playstyle_tags": ["Shapeshift", "Fire Channel", "Rage Scaling", "Boss Melter"],
  "difficulty_t15": {"score": 5, "label": "Fácil / Speedfarm"},
  "difficulty_pinnacle": {"score": 5, "label": "Derrete Pinnacles"},
  "estimated_cost_div": {"starter": 1.5, "endgame": 18.0, "minmax": 85.0},
  "poe_ninja_share_pct": 11.4,
  "summary_pt": "Transformação em Wyvern canalizando Flame Breath escalado por Rage infinito (Furious Wellspring + Druidic Champion) e explosões de Apocalypse.",
  "pros": ["Limpa T16 voando com AoE massivo", "Rage nunca decai (Furious Wellspring)", "Escala tanto Dano Elemental quanto Spell via Rage"],
  "cons": ["Requer gestão de Spirit para Auras + Shapeshift", "Posicionamento durante canalização em Uber Bosses"]
}
```

**Full Build Detail (`GET /api/build/<id>`):**
Includes all Build Card fields PLUS:
```json
{
  "tree_version": "1_0",
  "class_start_id": 61525,
  "asc_start_id": 35535,
  "milestones": {
    "15": {
      "level": 15,
      "stage_key": "act1",
      "title_pt": "Ato 1 — Fundação Elemental & Shapeshift (Lvl 1–15)",
      "checklist": ["Pegar nós iniciais de Dano Elemental e Vida", "Desbloquear Wyvern Form + Flame Breath", "Manter 15+ Spirit livre para Herald of Ash"],
      "gear_tip_pt": "Cajado/Talisman com +1 Fire Skills e Mana Regen",
      "node_ids": [61525, ...],
      "new_node_ids": [...],
      "ascendancy_node_ids": [],
      "new_asc_node_ids": [],
      "point_count": 14,
      "asc_point_count": 0,
      "resolved_notables": ["..."]
    },
    "30": {"stage_key": "act2_3", "...": "..."},
    "50": {"stage_key": "cruel_interlude", "...": "..."},
    "70": {"stage_key": "early_maps", "...": "..."},
    "85": {"stage_key": "endgame_t15", "...": "..."},
    "100": {"stage_key": "minmax_100", "...": "..."}
  },
  "skill_gems": [
    {
      "group": "Main DPS — Wyvern Form",
      "active_gem": "Flame Breath",
      "supports": ["Elemental Focus", "Concentrated Effect", "Immolate", "Inspiration", "Fire Penetration"],
      "notes_pt": "Canalize após acumular 30+ Rage para multiplicar Spell Damage via Druidic Champion."
    }
  ],
  "synergy_deep_dive": {
    "headline_pt": "Como tudo conversa: Ciclo Rage → Spell Damage → Ignite → Apocalypse",
    "pillars": [
      {
        "title_pt": "1. Furious Wellspring + Druidic Champion",
        "explanation_pt": "Furious Wellspring remove a perda inerente de Rage; Druidic Champion converte cada 2 Rage em 1% MORE Spell Damage — transformando Rage em multiplicador puro para Flame Breath."
      }
    ],
    "rotation_pt": "Ative Volcano/Exposure → Shapeshift Wyvern → Pounce/Wing Blast para Rage → Canalize Flame Breath → Detone Apocalypse em Bosses."
  },
  "gear_items": [
    {
      "slot": "Weapon 1",
      "name": "Chiming Staff / Searing Talisman (+4–6 Fire Spell Skills)",
      "rarity": "Rare",
      "priority": "Core",
      "estimated_div": 4.5,
      "live_price_div": null,
      "key_mods": ["+4 to Level of all Fire Spell Skills", "120%+ Increased Fire/Spell Damage", "Gain % Damage as Extra Fire"],
      "synergy_note_pt": "Níveis de gema são o maior multiplicador base de Flame Breath.",
      "trade_url": "https://www.pathofexile.com/trade2/search/poe2/..."
    }
  ],
  "ascendancy_order": [
    {"trial": 1, "node_name": "Furious Wellspring", "reason_pt": "Elimina decaimento de Rage imediatamente no Cruel."},
    {"trial": 2, "node_name": "Druidic Champion", "reason_pt": "Converte Rage acumulado em MORE Spell Damage."},
    {"trial": 3, "node_name": "Turning of the Seasons", "reason_pt": "+10% Extra Damage elemental e sinergia com Exposure."},
    {"trial": 4, "node_name": "Bringer of the Apocalypse", "reason_pt": "Libera a skill Apocalypse para burst massivo em T16/Pinnacles."}
  ]
}
```

---

### 3.3 `poe2_build_architect/server.py`, `run_architect.py`, `Abrir_Build_Architect.bat` (`farm_hub_integrator`)

- **Stdlib Only:** `http.server.ThreadingHTTPServer` + `BaseHTTPRequestHandler`, `json`, `urllib.parse`, `threading`, `tempfile` (atomic write via `os.replace`).
- **Port Policy:** Default `127.0.0.1:8790` (launcher scans `8790..8810`, verifying `service == "poe2-build-architect"` to reuse an existing healthy instance and NEVER colliding with Farm Hub `8765` or v3.0 Lab `8780`).
- **QA Factory Contract:**
  ```python
  def create_server(
      host: str = "127.0.0.1",
      port: int = 8790,
      state_path: Optional[Path] = None,
  ) -> ThreadingHTTPServer
  ```
  - Supports `port=0` for ephemeral test binding (`server.server_address[1]`).
  - Supports custom `state_path` so QA tests NEVER mutate the user's real `architect_state.json`.
- **Atomic Persistence (`architect_state.json`):**
  ```json
  {
    "active_build_id": "druid_shaman_wyvern_flame_breath",
    "current_level": 70,
    "checked_milestones": {
      "druid_shaman_wyvern_flame_breath": ["15:0", "15:1", "30:0"]
    },
    "custom_builds": [
      {"id": "custom_...", "xml_path": "C:\\...\\assassin.xml", "title": "..."}
    ],
    "updated_at": "2026-12-27T04:10:00Z"
  }
  ```
- **Launcher (`run_architect.py` + `Abrir_Build_Architect.bat`):**
  - Follows the exact studio pattern of `poe2_v3_lab/run_v3_lab.py` and `Abrir_PoE2_v3_Lab.bat`: uses `..\.venv\Scripts\pythonw.exe`, waits for `/api/health`, opens Microsoft Edge or Google Chrome in chromeless `--app=http://127.0.0.1:<port>` (`1480,940`) mode with `webbrowser.open` fallback.

---

## 4. Exact REST API Contract (10 Endpoints)

All JSON responses return `Content-Type: application/json; charset=utf-8` and `Cache-Control: no-store` (except `/api/tree/graph` which MAY return `Cache-Control: private, max-age=60` since the tree graph is immutable per session). Error responses ALWAYS return `{"ok": false, "error": str}` with appropriate 4xx/5xx HTTP status.

| # | Method & Path | Query / Body | Response Schema & Performance Target |
| :---: | :--- | :--- | :--- |
| 1 | `GET /api/health` | — | `{"ok": true, "service": "poe2-build-architect", "version": "1.0.0", "port": int, "tree_version": str, "tree_source": str, "builds_count": int, "economy_status": str, "meta_status": str}` (`< 5ms`) |
| 2 | `GET /api/classes` | — | `{"ok": true, "classes": [{"name": str, "ascendancies": [{"name": str, "build_count": int, "top_tier": str}], "build_count": int, "is_flagship": bool}], "economy": dict, "progress": dict}` (`< 10ms`) |
| 3 | `GET /api/builds` | `?class=<name>&ascendancy=<name>&meta=<all\|meta\|offmeta>` | `{"ok": true, "total": int, "builds": [BuildCard, ...], "economy": dict}` (`< 10ms`) |
| 4 | `GET /api/build/<id>` | — | `{"ok": true, "build": BuildDetail, "progress": {"checked": list[str], "current_level": int}}` (`404` if unknown, `< 15ms` warm) |
| 5 | `GET /api/tree/graph` | — | Compact 60 FPS Canvas JSON: `{"ok": true, "tree_version": str, "source": str, "bounds": {...}, "class_starts": {...}, "asc_starts": {...}, "asc_centers": {...}, "nodes": [[id, x, y, name, type_code, asc, stats], ...], "edges": [[a, b], ...]}` (pre-serialized bytes cache in memory for `< 15ms` response!) |
| 6 | `GET /api/pob/local-builds` | — | `{"ok": true, "builds_dir": str, "builds": [{"label": str, "path": str, "mtime": float}, ...]}` (auto-discovers user's local PoB2 `.xml` files via `execution.pob_engine.list_pob2_builds`) |
| 7 | `POST /api/pob/compare` | `{"build_id": str, "xml_path": str, "target_level": int?}` (also supports `"xml_text": str`) | `{"ok": true, "build_id": str, "diff": {"user_name": str, "user_class": str, "user_ascendancy": str, "user_level": int, "target_milestone_level": int, "match_pct": float, "allocated_matched": list[int], "next_points": list[int], "future": list[int], "extra_off_guide": list[int], "asc_matched": list[int], "asc_next": list[int], "asc_extra": list[int], "summary_pt": str}}` |
| 8 | `POST /api/pob/import` | `{"xml_path": str, "title": str?}` (also supports `"xml_text": str`) | `{"ok": true, "build": BuildDetail}` — turns ANY PoB2 XML into a browsable interactive build guide with 100% connected milestones & persists to `architect_state.json` |
| 9 | `GET /api/build/<id>/export-xml` | `?level=100` (accepts `15\|30\|50\|70\|85\|100`, default `100`) | `Content-Type: application/xml; charset=utf-8` + `Content-Disposition: attachment; filename="<id>_lvl<level>.xml"` returning valid `<PathOfBuilding2>` XML! |
| 10 | `POST /api/progress` | `{"active_build_id": str?, "current_level": int?, "build_id": str?, "checked_keys": list[str]?}` | `{"ok": true, "state": {...}}` — atomically persists active build, level slider, and checked roadmap milestones to `architect_state.json` (`< 10ms`) |

Static Frontend Routes:
- `GET /` → `web/index.html`
- `GET /styles.css`, `GET /app.js`, `GET /tree_canvas.js` → served from `poe2_build_architect/web/` with strict path-traversal protection (`Path.resolve()` containment check).

---

## 5. Frontend 60 FPS Canvas & Dark Luxury ARPG UX (`ui_polish_architect`)

Owned files: `web/index.html`, `web/styles.css`, `web/app.js`, `web/tree_canvas.js`. Zero npm/CDN runtime dependencies (pure vanilla ES2020 JS + HTML5 `<canvas>` + CSS3).

### 5.1 `web/tree_canvas.js` — 60 FPS Official Passive Skill Tree Renderer
Exports `window.PassiveTreeCanvas` class:
- **Camera & Interaction:**
  - Smooth mouse-wheel zoom centered on cursor (`0.03x .. 0.45x` world scale) + drag-to-pan + double-click to recenter + Reset View & Focus Build buttons.
  - HiDPI crisp rendering (`window.devicePixelRatio`) using `requestAnimationFrame` driven only when camera moves, hovered node changes, or Gold pulse animation is active.
  - Spatial grid bucketing (`cellSize = 260` world units) for `O(1)` hover hit-testing across 5,459 nodes at 60 FPS.
- **Visual Node States (Level Slider & PoB2 Compare Modes):**
  - **Level Progression Mode (`Lvl 1 → 15 → 30 → 50 → 70 → 85 → 100`):**
    - **Emerald (`#10b981`)**: Nodes allocated in earlier level brackets (already taken).
    - **Pulsing Gold (`#f59e0b` / `#fbbf24`)**: NEW points unlocked in the currently selected level bracket (`new_node_ids` + `new_asc_node_ids`), with animated glowing ring!
    - **Dim Amber/Slate (`rgba(212, 175, 55, 0.28)`)**: Upcoming future levels in this build (`Lvl 100` preview silhouette).
    - **Unallocated Tree (`rgba(148, 163, 184, 0.16)`)**: Subtle dark obsidian backdrop so the build path pops immediately.
  - **PoB2 Character Compare Mode (`Compare with My PoB2 Character`):**
    - **Emerald (`#10b981`)**: Allocated & matches guide.
    - **Pulsing Gold (`#f59e0b`)**: Recommended NEXT points to allocate (`next_points`).
    - **Crimson (`#f43f5e`)**: Allocated on your character but off-guide (`extra_off_guide`, respec candidates).
    - **Dim Guide (`rgba(148, 163, 184, 0.35)`)**: Future guide nodes.
- **Interactive Features:**
  - Floating tooltip card showing node name, type badge (`KEYSTONE / NOTABLE / ASCENDANCY / JEWEL`), ascendancy name, and **exact GGG stat lines** (`stats[]`).
  - **Search Node** input highlighting matching nodes by name or stat substring (e.g. `"Fire"`, `"Rage"`, `"Spirit"`, `"Critical"`) + click to pan directly to match.
  - **Ascendancy Wheel View** toggle button that smoothly pans & zooms straight into the active build's Ascendancy cluster (`asc_centers[asc_name]`) and back to the Main Tree.

### 5.2 `web/app.js`, `web/index.html`, `web/styles.css` — Dark Luxury ARPG Layout
- **Scroll-Safe Responsive Layout (NO scroll traps!):**
  - Top Header Bar: Brand (`⚔️ PoE 2 Build Architect`), Live Economy pill (`1 Div = Xc`), Local PoB2 Status (`Tree 1_0`), and quick actions (**Importar meu PoB2 XML**, **Comparar meu Personagem**).
  - **View 1 — Class → Ascendancy → Build Browser:**
    - Horizontal Class Selector bar (Druid highlighted as Flagship with `🔥 3 Builds`), Ascendancy filter pills, `Todos / 🔥 META / 🧪 OFF-META` filter, and rich Build Cards displaying Tier badge (`S+ / S / A / B`), Meta/Off-Meta pill, Endgame Difficulty bars (`T15/T16` & `Pinnacles`), Live Cost (`Starter / Endgame / Min-Max Div`), and Pros/Cons preview.
  - **View 2 — Interactive Build Studio (Split Workspace):**
    - **Left/Top Interactive Tree Stage (~58% width on desktop, stacked cleanly on `< 1100px`):**
      - 60 FPS `<canvas>` + Level Slider bar (`Lvl 15 | 30 | 50 | 70 | 85 | 100`) with point counters (`Main: X pts | Asc: Y/8`), Search Node input, **Ver Ascendancy / Ver Árvore**, **Comparar PoB2**, and **Exportar PoB2 XML (Lvl X)**.
    - **Right Guide Inspector (~42% width, independent `overflow-y: auto`):**
      - Sub-tabs:
        1. **`🗺️ Roadmap 1→100`** — Interactive acts/endgame checklist persisted via `POST /api/progress` + Ascendancy Trials 1–4 order.
        2. **`💎 Gemas & Links`** — Active skills + Support gems + usage notes.
        3. **`🧠 Como Tudo Conversa`** — Synergy Deep-Dive pillars & Boss/Map rotation.
        4. **`🛡️ Gear & Trade2`** — Slot-by-slot items with key mods, live/estimated Div cost, synergy notes, and 1-click **Buscar no Trade2** links.
        5. **`⚖️ Pros/Cons & Diff`** — Full strengths/weaknesses + PoB2 Character vs Guide Diff breakdown when active.

---

## 6. Automated QA Certification — 8 Mandatory Quality Gates (`release_qa_engineer`)

Implemented in `poe2_build_architect/test_build_architect.py` (run via `.venv\Scripts\python.exe -m unittest poe2_build_architect.test_build_architect -v`):

| Gate | Name | Pass Criteria |
| :---: | :--- | :--- |
| **1** | **Graph Connectivity Certification** | For **EVERY** build in the catalog across **ALL 6 level milestones (`15, 30, 50, 70, 85, 100`)**: `verify_connectivity(node_ids, class_start_id)` returns `(True, [])` (ZERO floating nodes!), `verify_connectivity(asc_ids, asc_start_id, asc)` returns `(True, [])` whenever `asc_ids` is non-empty, AND milestones are monotonic supersets (`M[15] ⊆ M[30] ⊆ ... ⊆ M[100]`). |
| **2** | **Tree Coordinate & Graph Integrity** | All exported canvas nodes have finite `(x, y)` coordinates, zero `isOnlyImage` nodes appear in paths, all edges are undirected and reference valid node IDs, AND `force_fallback=True` passes full connectivity cleanly without local PoB2 installed. |
| **3** | **PoB2 XML Export & Import Round-Trip** | `GET /api/build/<id>/export-xml?level=100` (and `level=50`) produces valid `<PathOfBuilding2>` XML parsed by `xml.etree.ElementTree`; `POST /api/pob/import` turns that XML into a custom interactive build with 100% connected milestones; `POST /api/pob/compare` returns exact `match_pct`, `allocated_matched`, `next_points`, `future`, and `extra_off_guide`. |
| **4** | **REST API Contract & `< 20ms` Latency** | Ephemeral `create_server(port=0, state_path=tmp)` verifies HTTP 200 & schema on all 10 endpoints (`service == "poe2-build-architect"`), 404 on invalid build ID, and warm p95 latency `< 20ms` on `/api/health`, `/api/classes`, `/api/builds`, `/api/build/<id>`, `/api/tree/graph`, and `POST /api/progress`. |
| **5** | **Atomic State Persistence** | `POST /api/progress` and `POST /api/pob/import` persist across a fresh server restart using an isolated temp `architect_state.json`, with zero partial/corrupt JSON writes. |
| **6** | **Frontend JS Syntax (`node --check`)** | Runs `node --check` on `web/app.js` and `web/tree_canvas.js` (skipped gracefully only if `node` is not on PATH; passes cleanly on this machine). |
| **7** | **CSS Scroll-Trap & Static Asset Integrity** | Verifies `web/index.html` references only existing local assets, contains `<canvas`, level slider, and class/build containers, and `web/styles.css` has zero root scroll-trapping lockouts. |
| **8** | **Isolation & 100% ToS Compliance Audit** | Scans all `.py` files under `poe2_build_architect/` to certify zero banned memory-reading APIs (`ReadProcessMemory`, `OpenProcess`, `pymem`, `ctypes.windll.kernel32.ReadProcessMemory`), default port `8790` (not `8765` or `8780`), and verifies `git status` shows zero unintended edits outside `poe2_build_architect/`. |
