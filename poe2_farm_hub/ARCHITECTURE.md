# PoE 2 Farm Hub — Architecture & Integration Contract

> **Status:** Authoritative Contract (v1.0)  
> **Owner:** Scrum Master & Delivery Architect  
> **Runtime:** Python 3 (`.venv\Scripts\python.exe`, stdlib only — zero external web frameworks) + Vanilla HTML5/CSS3/ES6  
> **Scope:** All project files live strictly inside `c:\Users\glenn\Desktop\dev\PoE2 Nexus\poe2_farm_hub\` (read-only import from `../vaal_temple_builder/`).

---

## 1. Directory Layout & Strict File Ownership

No two agents may edit the same file. Runtime state files are created/mutated exclusively by the running backend.

```text
poe2_farm_hub/
├── ARCHITECTURE.md               [Owner: Scrum Master]       Single source of truth & DoD
├── research_meta.json            [Owner: Meta Researcher]    Researched PT-BR + EN meta payload (8 mechanics)
├── economy_live.py               [Owner: Backend Engineer]   Async poe.ninja PoE 2 Exchange fetcher + disk cache + live Div/h scorer
├── mechanics_data.py             [Owner: Backend Engineer]   Loads/validates research_meta.json (with built-in fallback) & enriches live prices
├── server.py                     [Owner: Backend Engineer]   ThreadingHTTPServer, REST API, static assets, user_progress & Vaal Temple bridge
├── run_hub.py                    [Owner: Backend Engineer]   Zero-blocking desktop app launcher (Edge/Chrome --app mode + browser fallback)
├── Abrir_PoE2_Farm_Hub.bat       [Owner: Backend Engineer]   1-click Windows launcher using ..\.venv\Scripts\python.exe
├── web/
│   ├── index.html                [Owner: Frontend Architect] Semantic shell, Home Hub, Mechanic Deep-Dive, Temple Host, Pop-Out mode
│   ├── styles.css                [Owner: Frontend Architect] Dark Luxury ARPG theme, 60fps scroll layout, responsive DPI rules
│   ├── app.js                    [Owner: Frontend Architect] Router, API client, Home Hub, 7 Deep-Dive tabs, SVG diagrams, 10-Map Calculator
│   └── temple_widget.js          [Owner: Frontend Architect] 9x9 CSS Grid Vaal Temple interactive planner + Pop-Out Mini-Guia
├── test_farm_hub.py              [Owner: QA Engineer]        Automated contract, latency, temple, persistence & static asset test suite
├── user_progress.json            [Runtime Only - Backend]    Persisted checklists, Vaal Temple board/hand/mode, UI prefs
└── economy_cache.json            [Runtime Only - Backend]    Cached poe.ninja snapshot (TTL 15 min) for <0.5s cold start
```

### Read-Only Upstream Dependency
- `../vaal_temple_builder/temple_engine.py` & `../vaal_temple_builder/temple_rules.py`: Imported read-only by `server.py` (inserting `Path(__file__).resolve().parent.parent / "vaal_temple_builder"` into `sys.path`). **Never modify files inside `vaal_temple_builder/`.**

---

## 2. Canonical Mechanic JSON Schema

Used identically by `research_meta.json`, `mechanics_data.py`, `GET /api/hub`, `GET /api/mechanic/<id>`, and `web/app.js`.

### 2.1 Canonical Mechanic IDs (Exactly 8)
`ritual` | `abyss` | `breach` | `delirium` | `vaal_temple` | `tablets_boss_rush` | `expedition` | `trials`

### 2.2 Full Mechanic Object Contract
```json
{
  "id": "ritual",
  "name": "Ritual",
  "subtitle": "Audience with the King & Omens de Alto Valor",
  "icon": "🕯️",
  "accent_color": "#EF4444",
  "category_tag": "Jackpot & Omens",

  "base_div_per_hour": 11.5,
  "div_per_hour_min": 8.0,
  "div_per_hour_max": 16.0,
  "live_div_per_hour": 12.1,

  "budget_tier": "mid",
  "budget_label": "Médio Investimento",
  "investment_per_10_maps_div": 2.5,

  "build_profile": {
    "clear_rating": 4,
    "boss_rating": 3,
    "tank_rating": 4,
    "ideal_builds_pt": "Spark Stormweaver, Lightning Arrow Deadeye, Minion Infernalist"
  },

  "why_profitable_pt": "Frase direta explicando por que esta mecânica imprime Divines no meta atual.",

  "unlock_bosses": [
    {
      "stage": "0 → 2 pts",
      "boss_name": "The King in the Mists (Difficulty 0)",
      "how_to_find": "Compre ou encontre 'Audience with the King' nos altares de Ritual e ative no Realmgate.",
      "tip_pt": "Dica prática em PT-BR para vencer a luta sem perder portais."
    },
    {
      "stage": "2 → 4 pts",
      "boss_name": "The King in the Mists (Difficulty 1)",
      "how_to_find": "...",
      "tip_pt": "..."
    },
    {
      "stage": "4 → 6 pts",
      "boss_name": "The King in the Mists (Difficulty 2)",
      "how_to_find": "...",
      "tip_pt": "..."
    },
    {
      "stage": "6 → 8 pts",
      "boss_name": "The King in the Mists (Difficulty 3)",
      "how_to_find": "...",
      "tip_pt": "..."
    }
  ],

  "atlas_main_tree": [
    {
      "node_name": "Deadly Evolution",
      "priority": "Obrigatório",
      "effect_pt": "Explicação objetiva em PT-BR do impacto real no farm."
    }
  ],

  "atlas_mechanic_tree": [
    {
      "points_tier": "2 pts",
      "node_name": "He Approaches",
      "effect_pt": "Explicação objetiva em PT-BR."
    },
    {
      "points_tier": "4 pts",
      "node_name": "Tempting Offers",
      "effect_pt": "..."
    },
    {
      "points_tier": "6 pts",
      "node_name": "Spreading Darkness",
      "effect_pt": "..."
    },
    {
      "points_tier": "8 pts",
      "node_name": "Promised Devotion",
      "effect_pt": "..."
    }
  ],

  "tablets_guide": {
    "tablet_type": "Ritual Precursor Tablet",
    "quantity_needed": "3 a 4 Tablets por cluster de Torres",
    "prefix_mods": ["+X% increased Tribute gained from monsters", "Maps have additional Ritual Altars"],
    "suffix_mods": ["Ritual Favours have X% reduced Deferral cost", "+1 Reroll of Ritual Favours"],
    "avoid_mods": ["Mods defensivos/irrelevantes que desperdiçam slot de sufixo"],
    "buying_tip_pt": "Como filtrar barato no Trade mantendo os 2 mods essenciais."
  },

  "tower_setup": {
    "overlap_target": "3 Torres sobrepostas (Overlap 3x)",
    "ideal_biomes": ["Savannah", "Sandspit", "Steppe", "Blooming Field"],
    "positioning_steps_pt": [
      "1. Localize um triângulo de 3 Lost Towers próximas no Atlas.",
      "2. Limpe as 3 Torres com Waystone T15 barato para liberar 2-3 slots cada.",
      "3. Insira Tablets de Ritual + Irradiated antes de rodar os mapas no centro do overlap."
    ],
    "pro_tip_pt": "Dica de ouro de posicionamento e limpeza de mapas ruins antes de aplicar Tablets."
  },

  "waystone_t15_t16": {
    "recommended_tier": "T15 Rare 6-Mod (ou T16 Corrupted para Area Level 82)",
    "craft_steps_pt": [
      "1. Pegue Waystone T15 normal e use Alchemy / Regal até 4 mods.",
      "2. Use Exalted Orbs para fechar 6 mods priorizando Pack Size e Quantity.",
      "3. Aplique Distilled Emotions (Instill) antes de corromper com Vaal Orb."
    ],
    "distilled_anoint": "3x Distilled Paranoia (Raros) ou 3x Distilled Greed (Item Rarity)",
    "good_mods": ["Increased Pack Size", "Increased Quantity of Items", "Increased Rare Monsters"],
    "deadly_mods": ["Monsters penetrate Elemental Resistances", "-Max Player Resistances", "Temporal Chains + Burning Ground"]
  },

  "valuable_drops": [
    {
      "item_name": "Audience with the King",
      "poe_ninja_name": "Audience with the King",
      "category": "Boss Key",
      "estimated_price_text": "~3.5 Div",
      "live_chaos": 350.0,
      "live_divine": 3.5,
      "action_pt": "Vender na hora",
      "drop_source_pt": "Altar de Ritual (sempre dar Defer se faltar Tribute)"
    }
  ],

  "step_by_step_strategy": [
    {
      "step": 1,
      "title_pt": "Prepare o cluster de Torres",
      "detail_pt": "Instrução passo a passo direta e acionável."
    }
  ],

  "quick_checklist": [
    { "id": "ritual_1", "label_pt": "8/8 pontos no Atlas de Ritual ativos" },
    { "id": "ritual_2", "label_pt": "3+ Torres com Ritual Precursor Tablets (Reroll/Defer)" }
  ],

  "calc_defaults": {
    "maps_count": 10,
    "tablet_cost_div": 1.8,
    "waystone_cost_div": 0.7,
    "expected_gross_div": 10.5,
    "avg_minutes_per_map": 4.5
  },

  "has_temple_widget": false
}
```

### 2.3 Strict Field Enums & Constraints
| Field | Constraint |
|---|---|
| `budget_tier` | Exactly one of `"low"`, `"mid"`, `"high"` |
| `build_profile.*_rating` | Integer `1..5` |
| `unlock_bosses` | Non-empty array (4 items covering `0 → 2 pts`, `2 → 4 pts`, `4 → 6 pts`, `6 → 8 pts`) |
| `atlas_main_tree[].priority` | Exactly `"Obrigatório"` or `"Recomendado"` |
| `atlas_mechanic_tree[].points_tier` | Exactly `"2 pts"`, `"4 pts"`, `"6 pts"`, or `"8 pts"` |
| `valuable_drops[].action_pt` | Exactly `"Vender na hora"`, `"Guardar/Craftar"`, or `"Usar no Farm"` |
| `valuable_drops[].live_chaos` / `live_divine` | `float` (rounded 2 decimals) or `null` when unmatched; `estimated_price_text` ALWAYS populated |
| `step_by_step_strategy[].step` | Sequential integer `1..N` (`N >= 4`) |
| `quick_checklist[].id` | Globally unique slug within mechanic (e.g. `<mech_id>_1`) |
| `has_temple_widget` | `true` **ONLY** for `id == "vaal_temple"`, `false` for all other 7 |
| Language rule | All explanations in crisp PT-BR; official in-game item/boss/node/mod names preserved in English |

### 2.4 `research_meta.json` Root Envelope
`research_meta.json` produced by Meta Researcher MUST follow:
```json
{
  "schema_version": "1.0",
  "league_hint": "Dawn of the Hunt / Conquerors of Wraeclast (0.4/0.5)",
  "generated_at": "ISO-8601 UTC string",
  "mechanics": [ /* 8 mechanic objects matching Section 2.2 */ ]
}
```
Note: `research_meta.json` sets `live_div_per_hour = base_div_per_hour` and `live_chaos = null` / `live_divine = null` as baseline; `mechanics_data.py` overlays live economy data at runtime.

### 2.5 Live `live_div_per_hour` Dynamic Computation (`economy_live.py` + `mechanics_data.py`)
1. `economy_live.py` fetches live PoE 2 Exchange prices from `poe.ninja` (currency, fragments, omens, catalysts, emotions, soul cores, splinters, breachstones, logbooks) in a **background daemon thread** and saves to `economy_cache.json`.
2. For each drop in `valuable_drops`, match `poe_ninja_name` (case-insensitive exact then normalized fallback). Populate `live_chaos` and `live_divine = round(live_chaos / divine_to_chaos, 2)` and update `estimated_price_text` (e.g. `"2.45 Div"` if `>= 0.5 Div` else `"42c"`).
3. Compute `live_multiplier` per mechanic from matched signature drops vs their baseline expected Divine value (clamped strictly to `[0.65, 1.65]` to prevent outlier distortion):
   - `live_div_per_hour = round(base_div_per_hour * live_multiplier, 1)`
   - Scale `calc_defaults.expected_gross_div` proportionally by `live_multiplier` (rounded to 2 decimals) so the 10-Map Calculator reflects live prices.
   - If offline / no matched drops, `live_multiplier = 1.0` (`live_div_per_hour == base_div_per_hour`).
4. Sort `mechanics` strictly **descending by `live_div_per_hour`** (tie-breaker: `base_div_per_hour` desc, then `id` asc).

---

## 3. REST API & Static Routes Contract (`server.py`)

- **Bind:** `127.0.0.1` on default port `8765` (CLI override `--port <int>`, supports `--port 0` for QA ephemeral port).
- **Encoding:** All API responses return `Content-Type: application/json; charset=utf-8`.
- **Static Files (`poe2_farm_hub/web/`):**
  - `GET /` → `index.html` (`text/html; charset=utf-8`)
  - `GET /styles.css` → `styles.css` (`text/css; charset=utf-8`)
  - `GET /app.js` → `app.js` (`application/javascript; charset=utf-8`)
  - `GET /temple_widget.js` → `temple_widget.js` (`application/javascript; charset=utf-8`)
  - Headers include `Cache-Control: no-cache` and path traversal protection.

### 3.1 `GET /api/health`
**200 OK**
```json
{
  "ok": true,
  "league": "Conquerors of Wraeclast",
  "economy_status": "live | cached | baseline",
  "mechanic_count": 8
}
```

### 3.2 `GET /api/hub`
Returns the full dashboard payload. `mechanics` MUST be sorted strictly descending by `live_div_per_hour`.
**200 OK**
```json
{
  "league": "Conquerors of Wraeclast",
  "divine_to_chaos": 108.5,
  "economy_updated_at": "2026-12-26T20:45:00Z",
  "economy_source": "poe.ninja (live) | cache | baseline",
  "mechanics": [ /* 8 full mechanic objects sorted DESC by live_div_per_hour */ ],
  "user_progress": {
    "checklists": {
      "ritual": { "ritual_1": true, "ritual_2": false }
    },
    "favorite_mechanic": "ritual",
    "budget_filter": "all"
  }
}
```

### 3.3 `GET /api/mechanic/<id>`
Returns the single mechanic object (Section 2.2) enriched with live prices plus `checklist_state`.
- **200 OK:** Full mechanic object + `"checklist_state": { "<item_id>": true|false }`, `"divine_to_chaos": float`, `"economy_source": string`.
- **404 Not Found:** `{"ok": false, "error": "mechanic_not_found", "id": "<id>"}`

### 3.4 `POST /api/economy/refresh`
Triggers a live `poe.ninja` refresh (bounded HTTP timeout `<= 4s` per request; falls back gracefully to cache/baseline on network failure — never returns HTTP 500).
- **Request body:** `{}` (optional / empty allowed)
- **200 OK:**
```json
{
  "ok": true,
  "league": "Conquerors of Wraeclast",
  "divine_to_chaos": 108.5,
  "economy_status": "live | cached | baseline",
  "economy_source": "poe.ninja (live) | cache | baseline",
  "economy_updated_at": "2026-12-26T20:46:10Z",
  "priced_items_count": 42
}
```

### 3.5 `POST /api/progress/checklist`
Atomically persists a checklist toggle to `user_progress.json`.
- **Request body:**
```json
{
  "mechanic_id": "ritual",
  "item_id": "ritual_1",
  "checked": true
}
```
- **200 OK:**
```json
{
  "ok": true,
  "mechanic_id": "ritual",
  "item_id": "ritual_1",
  "checked": true,
  "checklist_state": { "ritual_1": true }
}
```
- **400 Bad Request:** If `mechanic_id` or `item_id` is missing/invalid: `{"ok": false, "error": "invalid_payload"}`.

### 3.6 `GET /api/temple/state`
Returns the complete Vaal Temple 9×9 planner state evaluated by `vaal_temple_builder/temple_engine.py`.
**200 OK**
```json
{
  "ok": true,
  "grid_size": 9,
  "mode": "endgame_snake",
  "hand": ["spymaster", "garrison", "armoury"],
  "board": {
    "tiles": [
      { "r": 8, "c": 4, "room_id": "entrance", "locked": true, "manual_tier": 0 }
    ]
  },
  "analysis": {
    "cells": {
      "8,4": {
        "r": 8, "c": 4, "coord_label": "L9C5",
        "room_id": "entrance", "tier": 1, "display_name": "Entrada",
        "connected": true, "powered": false, "locked": true,
        "in_loop": false, "in_box_2x2": false,
        "destab_risk": "safe", "recommend_lock": false,
        "lock_reason": "", "conversion_name": null
      }
    },
    "architect_connected": false,
    "architect_distance": 7,
    "royal_access_connected": false,
    "atziri_unlocked": false,
    "atziri_distance": 8,
    "t3_count": 0,
    "total_rooms": 3,
    "total_score": 0,
    "loop_count": 0,
    "box_2x2_count": 0,
    "recommended_locks": [
      { "r": 7, "c": 6, "coord_label": "L8C7", "reason": "Spymaster crítica" }
    ],
    "warnings": []
  },
  "blueprint": [
    { "step_num": 1, "r": 8, "c": 5, "coord_label": "L9C6", "room_id": "armoury", "note": "...", "recommend_lock": false }
  ],
  "recommendations": [
    {
      "rank": 1, "room_id": "spymaster", "r": 8, "c": 5, "coord_label": "L9C6",
      "score": 185, "creates_loop": false, "creates_box": false,
      "resulting_tier": 2, "conversion_name": null,
      "reasons": ["..."], "warnings": []
    }
  ],
  "rooms_catalog": [
    {
      "id": "spymaster", "name": "Spymaster", "short_name": "SPYMASTER",
      "icon": "🗡️", "family": "support", "color": "#312E81",
      "border_color": "#818CF8", "description": "...",
      "requires_power": false, "is_special": false, "is_placeable_in_hand": true
    }
  ]
}
```
> **Key serialization rule:** `analysis.cells` uses string keys `"r,c"` (e.g. `"8,4"`) so JS accesses cells in `O(1)` via `cells[\`${r},${c}\`]`.

### 3.7 `POST /api/temple/action`
Executes a deterministic state mutation on the Vaal Temple board, persists to `user_progress.json`, and returns the **exact same full payload as `GET /api/temple/state`**.

| `action` | Required Payload Fields | Behavior |
|---|---|---|
| `"set_tile"` | `r: int (0..8)`, `c: int (0..8)`, `room_id: string`, optional `locked: bool` | Calls `state.set_tile((r, c), room_id, locked)` |
| `"remove_tile"` | `r: int`, `c: int` | Calls `state.remove_tile((r, c))` (protects Entrance & Atziri) |
| `"toggle_lock"` | `r: int`, `c: int` | Calls `state.toggle_lock((r, c))` |
| `"set_mode"` | `mode: "fast_route" \| "endgame_snake"` | Switches blueprint & recommender strategy mode |
| `"set_hand"` | `hand: [room_id, ...]` (0..6 items) | Updates active console hand & recomputes top recommendations |
| `"apply_rec"` | `rank: int (1..3)` (or `index: 0..2`) | Places the Nth recommendation onto the board and removes one matching `room_id` from `hand` if present |
| `"reset"` | optional `architect: [r, c]` | Resets to fresh board (`state.reset_fresh(...)`) |
| `"example_fast"` | none | Loads `build_example_fast_route()` and sets `mode = "fast_route"` |
| `"example_snake"` | none | Loads `build_example_endgame_snake()` and sets `mode = "endgame_snake"` |

- **400 Bad Request:** Unknown `action`, out-of-bounds `(r, c)`, or invalid `room_id` → `{"ok": false, "error": "<reason>"}`.
- **Optional compatibility alias:** `POST /api/temple/recommend` accepts `{hand: [...], mode?: "..."}` and behaves identically to `set_hand` (plus optional `set_mode`), returning the full temple payload.

---

## 4. Persistence Contract (`user_progress.json`)

Thread-safe atomic write (`write temp file` → `os.replace`) guarded by a `threading.Lock`:
```json
{
  "checklists": {
    "ritual": { "ritual_1": true }
  },
  "favorite_mechanic": "ritual",
  "budget_filter": "all",
  "temple": {
    "mode": "endgame_snake",
    "hand": ["spymaster", "garrison", "armoury"],
    "tiles": [
      { "r": 8, "c": 4, "room_id": "entrance", "locked": true, "manual_tier": 0 }
    ]
  }
}
```
Corrupted or missing `user_progress.json` MUST recover silently to clean defaults without crashing startup.

---

## 5. Frontend Architecture & Visual Contract (`web/`)

### 5.1 Design Tokens (Dark Luxury ARPG)
- Background primary: `#090D16` | Surface card: `#111827` | Elevated surface: `#1A2234` | Border: `rgba(148, 163, 184, 0.16)`
- Text primary: `#F8FAFC` | Text muted: `#94A3B8`
- Accents: Gold `#F59E0B` (Divines / #1 Rank) | Emerald `#10B981` (Profit / Good Mods) | Crimson `#EF4444` (Deadly Mods / Loop Warning) | Arcane Violet `#A855F7` (Vaal / Endgame)
- Typography: `'Inter', 'Segoe UI', system-ui, sans-serif` + `'JetBrains Mono', 'Consolas', monospace` for prices/coords.

### 5.2 Views & Module Boundary
- **`app.js` owns:**
  1. **Top Global Bar (sticky, compact <= 60px):** Brand logo, active League pill, live `1 Div = Xc` badge, 1-click `🔄 Atualizar Preços` button (`POST /api/economy/refresh`), quick back-to-Hub button.
  2. **Home Hub View:**
     - **#1 Mecânica Mais Lucrativa Agora** Hero Banner (rank #1 from `/api/hub`, live Div/h, why profitable, 1-click CTA).
     - Instant Budget Filter pills: `Todos` (`all`), `Baixo Investimento` (`low`), `Médio` (`mid`), `Endgame Juiced` (`high`).
     - Ranked Mechanic Cards Grid (strictly preserving API descending `live_div_per_hour` order) with investment badge, Clear/Boss/Tank pips, top drop preview, and `Abrir Guia Completo`.
  3. **Mechanic Deep-Dive View:**
     - Sticky compact Mechanic Header (back button, icon, name, live Div/h badge, budget pill).
     - Fast Pill Navigation Tabs (7 tabs; `vaal_temple` prepends/integrates the live 9×9 Planner tab or section prominently):
       1. `📌 Resumo & Checklist` (why profitable, build ratings, interactive checklist calling `POST /api/progress/checklist`)
       2. `🌳 Atlas & Bosses` (visual 0→8 Atlas Progression Bar SVG/CSS, Unlock Bosses cards, Main Tree & Mechanic Tree)
       3. `🗿 Tablets & Torres` (visual 3-Tower Overlap SVG diagram, Prefix/Suffix/Avoid mods, Biomes & positioning)
       4. `🗺️ Mapas T15/T16` (craft steps, Distilled Anoint badge, side-by-side `Mods Bons ✅` vs `Evitar ❌` cards)
       5. `💰 Drops & Preços Live` (live Chaos/Divine table + `Vender na hora` / `Guardar/Craftar` / `Usar no Farm` badges)
       6. `⚡ Estratégia Passo-a-Passo` (numbered execution timeline)
       7. `🧮 Calculadora 10 Mapas` (reactive client-side profit/h & net Div calculator seeded from `calc_defaults`)
- **`temple_widget.js` owns:**
  - Exported global `window.TempleWidget = { mount(containerEl, options), unmount() }`.
  - Renders inside the `vaal_temple` deep-dive view AND standalone when `index.html` is opened with `/?popout=temple` (Pop-Out Mini-Guia window via `window.open('/?popout=temple', 'PoE2VaalTemple', 'width=1080,height=780')`).
  - Features: 9×9 CSS Grid (`aspect-ratio: 1`), left-click place selected room, right-click Lock toggle (`toggle_lock`), Shift+click or Eraser remove (`remove_tile`), Mode toggle (`🎯 Rota Rápida` / `💰 Cobra Endgame T3`), Hand selector, glowing `#1 / #2 / #3` recommendation overlays + 1-click Apply (`apply_rec`), Blueprint ghost overlay toggle, Example presets (`example_fast`, `example_snake`), Reset, and live Warnings / Loop / 2×2 Box indicators.

### 5.3 Desktop App Launcher (`run_hub.py` + `Abrir_PoE2_Farm_Hub.bat`)
- `run_hub.py`: Starts `server.py` on `127.0.0.1:8765` (or first free port in `8765..8785`), waits until `/api/health` responds (< 200ms), then launches Edge (`msedge.exe`) or Chrome (`chrome.exe`) with `--app=http://127.0.0.1:<port> --window-size=1360,840`, falling back to `webbrowser.open(...)` if neither is found.
- `Abrir_PoE2_Farm_Hub.bat`: Launches `..\.venv\Scripts\python.exe run_hub.py` cleanly from `poe2_farm_hub\` with zero global Python assumptions.

---

## 6. Performance, Scrollability & QA Definition of Done (DoD)

### 6.1 Non-Negotiable Performance Budgets
| Metric | Budget | Enforcement |
|---|---|---|
| Cold Server Startup (`/api/health` ready) | **< 500 ms** | Zero synchronous network I/O on startup; `economy_live.py` loads cache/baseline instantly and refreshes in a background thread |
| Local API Latency (`/api/health`, `/api/hub`, `/api/mechanic/<id>`, `/api/temple/*`) | **< 20 ms** (QA hard gate `< 30 ms`) | Pure in-memory reads + deterministic O(81) temple graph engine |
| Vaal Temple Grid Click-to-Visual-Update | **< 16 ms** (60fps) | Differential/fast CSS Grid re-render; zero heavy canvas/layout thrashing |
| Scroll Performance | **60 fps** everywhere | Natural document `overflow-y: auto`; avoid `backdrop-filter` over large scrolling surfaces; use GPU-friendly `transform`/`opacity` transitions |

### 6.2 Zero-Clipping Scrollability Rules (Mandatory CSS Audit)
- `html, body` MUST NEVER lock `height: 100vh; overflow: hidden;` on main views.
- Verified viewports: **1280×720**, **1366×768**, **1920×1080 @ 150% Windows DPI** (1280×720 CSS px), and **2560×1440**.
- Sticky headers + tab bars combined height MUST stay `<= 120px` so >= 600px remains visible on 720p viewports.
- All grids (`auto-fit, minmax(...)`), tables (`overflow-x: auto` wrapper), and the 9×9 Temple board (`max-width: min(100%, 560px)`) MUST adapt cleanly without horizontal page overflow or clipped bottom buttons.

### 6.3 Automated QA Gates (`poe2_farm_hub/test_farm_hub.py`)
QA MUST verify and report metrics for all 8 gates:
1. **Startup Time:** Ephemeral-port server boots and passes `GET /api/health` in `< 500ms`.
2. **Schema & Meta Completeness:** `GET /api/hub` returns all 8 canonical mechanics, strictly sorted descending by `live_div_per_hour`, with zero empty required fields (`unlock_bosses`, `atlas_main_tree`, `atlas_mechanic_tree`, `tablets_guide`, `tower_setup`, `waystone_t15_t16`, `valuable_drops`, `step_by_step_strategy`, `quick_checklist`, `calc_defaults`).
3. **Detail Endpoint & Latency:** Every `GET /api/mechanic/<id>` returns HTTP 200 in `< 30ms` (target `< 20ms`), plus invalid ID returns HTTP 404 JSON.
4. **Checklist Persistence Round-Trip:** `POST /api/progress/checklist` updates `user_progress.json` and persists across `GET /api/mechanic/<id>` and `GET /api/hub`.
5. **Economy Refresh Resilience:** `POST /api/economy/refresh` returns HTTP 200 valid JSON even offline/timeout.
6. **Vaal Temple Full Workflow:** `GET /api/temple/state` + `POST /api/temple/action` (`reset`, `set_mode`, `set_hand`, `apply_rec`, `set_tile`, `toggle_lock`, `remove_tile`, `example_fast`, `example_snake`) all return HTTP 200 in `< 20ms`, with zero-loop validation verified on `example_snake`.
7. **Frontend Asset & Syntax Integrity:** `/`, `/styles.css`, `/app.js`, `/temple_widget.js` return HTTP 200 with valid Content-Type, zero JS syntax errors, and no forbidden `overflow: hidden` body locks.
8. **Final Scrum Audit:** All files live strictly under `poe2_farm_hub/`, `.venv\Scripts\python.exe` runs both `test_farm_hub.py` and `run_hub.py` cleanly, and every user requirement is 100% green.
