"""
PoE 2 Vaal Temple — Deterministic Graph Analyzer, Blueprint Generator & Move Optimizer.

Implements:
1. Full 9x9 connectivity, cycle/loop detection, 2x2 box detection, and destabilization risk.
2. Dynamic Tier (T1/T2/T3) + Power aura (Generator radius <= 2) + Conversion calculation.
3. Mode A: Fast Route Blueprint (Entrance -> Architect -> Royal Access -> Atziri) with zero loops.
4. Mode B: Endgame Farm Snake Blueprint (Serpentine T3 chain + Atziri Bypass + Lock targets).
5. Turn-by-turn Placement Advisor: scores every valid cell for the user's current console hand.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from temple_rules import (
    DEFAULT_ARCHITECT,
    DEFAULT_ATZIRI,
    DEFAULT_ENTRANCE,
    GRID_SIZE,
    ROOMS,
    coord_label,
    get_synergy,
)

Coord = Tuple[int, int]
DIRS: Tuple[Coord, ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))

MODE_FAST_ROUTE = "fast_route"
MODE_ENDGAME_SNAKE = "endgame_snake"


@dataclass
class TileState:
    room_id: str
    locked: bool = False
    manual_tier: int = 0  # 0 = auto-calculated from adjacencies, 1..3 = override


@dataclass
class CellEvaluation:
    coord: Coord
    room_id: str
    tier: int
    display_name: str
    connected: bool
    powered: bool
    locked: bool
    in_loop: bool
    in_box_2x2: bool
    destab_risk: str  # "safe", "low", "medium", "high"
    recommend_lock: bool
    lock_reason: str = ""
    conversion_name: Optional[str] = None


@dataclass
class TempleAnalysis:
    cells: Dict[Coord, CellEvaluation]
    connected_coords: Set[Coord]
    loop_coords: Set[Coord]
    box_2x2_coords: Set[Coord]
    architect_coord: Optional[Coord]
    atziri_coord: Optional[Coord]
    entrance_coord: Coord
    architect_connected: bool
    architect_distance: Optional[int]
    royal_access_coords: List[Coord]
    royal_access_connected: bool
    atziri_unlocked: bool
    atziri_distance: Optional[int]
    t3_count: int
    total_rooms: int
    total_score: int
    recommended_locks: List[Tuple[Coord, str]]
    warnings: List[str]


@dataclass
class BlueprintStep:
    step_num: int
    coord: Coord
    room_id: str
    note: str
    recommend_lock: bool = False


@dataclass
class MoveRecommendation:
    rank: int
    room_id: str
    coord: Coord
    score: int
    creates_loop: bool
    creates_box: bool
    resulting_tier: int
    conversion_name: Optional[str]
    reasons: List[str]
    warnings: List[str]


class VaalTempleState:
    """Mutable 9x9 Vaal Temple board state with clean serialization."""

    def __init__(self) -> None:
        self.tiles: Dict[Coord, TileState] = {}
        self.reset_fresh()

    def reset_fresh(
        self,
        architect_coord: Optional[Coord] = DEFAULT_ARCHITECT,
        atziri_coord: Coord = DEFAULT_ATZIRI,
        entrance_coord: Coord = DEFAULT_ENTRANCE,
    ) -> None:
        self.tiles.clear()
        self.tiles[entrance_coord] = TileState("entrance", locked=True)
        self.tiles[atziri_coord] = TileState("atziri", locked=True)
        if architect_coord and architect_coord not in (entrance_coord, atziri_coord):
            self.tiles[architect_coord] = TileState("architect", locked=True)

    def clone(self) -> "VaalTempleState":
        copy = VaalTempleState.__new__(VaalTempleState)
        copy.tiles = {
            k: TileState(v.room_id, v.locked, v.manual_tier)
            for k, v in self.tiles.items()
        }
        return copy

    def find_room(self, room_id: str) -> Optional[Coord]:
        for coord, tile in self.tiles.items():
            if tile.room_id == room_id:
                return coord
        return None

    def find_all(self, room_id: str) -> List[Coord]:
        return [c for c, t in self.tiles.items() if t.room_id == room_id]

    def set_tile(self, coord: Coord, room_id: str, locked: bool = False) -> None:
        r, c = coord
        if not (0 <= r < GRID_SIZE and 0 <= c < GRID_SIZE):
            return
        if room_id in ("entrance", "atziri", "architect"):
            # Unique special rooms: remove old location first
            old = self.find_room(room_id)
            if old and old != coord:
                del self.tiles[old]
            self.tiles[coord] = TileState(room_id, locked=True)
            return
        # Never overwrite entrance or atziri accidentally
        existing = self.tiles.get(coord)
        if existing and existing.room_id in ("entrance", "atziri"):
            return
        self.tiles[coord] = TileState(room_id, locked=locked)

    def remove_tile(self, coord: Coord) -> None:
        existing = self.tiles.get(coord)
        if not existing:
            return
        if existing.room_id in ("entrance", "atziri"):
            return
        del self.tiles[coord]

    def toggle_lock(self, coord: Coord) -> bool:
        existing = self.tiles.get(coord)
        if not existing or existing.room_id in ("entrance", "atziri", "architect"):
            return False
        existing.locked = not existing.locked
        return existing.locked

    def to_dict(self) -> dict:
        return {
            "tiles": [
                {
                    "r": r,
                    "c": c,
                    "room_id": t.room_id,
                    "locked": t.locked,
                    "manual_tier": t.manual_tier,
                }
                for (r, c), t in sorted(self.tiles.items())
            ]
        }

    @classmethod
    def from_dict(cls, data: dict) -> "VaalTempleState":
        state = cls.__new__(cls)
        state.tiles = {}
        for item in data.get("tiles", []):
            r = int(item["r"])
            c = int(item["c"])
            rid = str(item["room_id"])
            if 0 <= r < GRID_SIZE and 0 <= c < GRID_SIZE and rid in ROOMS:
                state.tiles[(r, c)] = TileState(
                    room_id=rid,
                    locked=bool(item.get("locked", False)),
                    manual_tier=int(item.get("manual_tier", 0)),
                )
        if not state.find_room("entrance"):
            state.tiles[DEFAULT_ENTRANCE] = TileState("entrance", locked=True)
        if not state.find_room("atziri"):
            state.tiles[DEFAULT_ATZIRI] = TileState("atziri", locked=True)
        return state


def _neighbors(coord: Coord) -> List[Coord]:
    r, c = coord
    out: List[Coord] = []
    for dr, dc in DIRS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < GRID_SIZE and 0 <= nc < GRID_SIZE:
            out.append((nr, nc))
    return out


def _manhattan(a: Coord, b: Coord) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _traversable_coords(state: VaalTempleState) -> Set[Coord]:
    """Return all placed coordinates (everything except empty cells)."""
    return set(state.tiles.keys())


def _connected_component(state: VaalTempleState, start: Coord) -> Set[Coord]:
    """BFS from entrance. Note: Atziri only connects cleanly through Royal Access."""
    if start not in state.tiles:
        return set()
    visited: Set[Coord] = {start}
    q = deque([start])
    while q:
        cur = q.popleft()
        cur_id = state.tiles[cur].room_id
        for nb in _neighbors(cur):
            if nb in visited or nb not in state.tiles:
                continue
            nb_id = state.tiles[nb].room_id
            # Atziri's Chamber requires Royal Access Chamber adjacent to enter
            if nb_id == "atziri" and cur_id != "royal_access":
                continue
            visited.add(nb)
            q.append(nb)
    return visited


def _detect_boxes_2x2(coords: Set[Coord], ignore: Set[Coord] = frozenset()) -> Set[Coord]:
    """Detect any 2x2 solid square of tiles (breaks Snake spacing rule)."""
    box_coords: Set[Coord] = set()
    active = coords - ignore
    for r in range(GRID_SIZE - 1):
        for c in range(GRID_SIZE - 1):
            quad = ((r, c), (r + 1, c), (r, c + 1), (r + 1, c + 1))
            if all(q in active for q in quad):
                box_coords.update(quad)
    return box_coords


def _detect_cycle_coords(coords: Set[Coord], ignore: Set[Coord] = frozenset()) -> Set[Coord]:
    """
    Detect all nodes that belong to at least one cycle (2-core peeling).
    In an undirected graph, iteratively removing nodes with degree <= 1 leaves
    exactly the nodes in cycles (plus paths strictly between cycles).
    """
    active = set(coords) - set(ignore)
    adj: Dict[Coord, Set[Coord]] = {
        u: {v for v in _neighbors(u) if v in active}
        for u in active
    }
    q = deque([u for u, nbs in adj.items() if len(nbs) <= 1])
    removed: Set[Coord] = set()
    while q:
        u = q.popleft()
        if u in removed:
            continue
        removed.add(u)
        for v in adj[u]:
            if v not in removed:
                adj[v].discard(u)
                if len(adj[v]) <= 1:
                    q.append(v)
    return active - removed


def _powered_coords(state: VaalTempleState, connected: Set[Coord]) -> Set[Coord]:
    """Compute all grid cells covered by a connected Generator's power aura (Manhattan <= 2)."""
    powered: Set[Coord] = set()
    for coord, tile in state.tiles.items():
        if tile.room_id == "generator" and coord in connected:
            radius = ROOMS["generator"].power_radius
            for r in range(max(0, coord[0] - radius), min(GRID_SIZE, coord[0] + radius + 1)):
                for c in range(max(0, coord[1] - radius), min(GRID_SIZE, coord[1] + radius + 1)):
                    if _manhattan(coord, (r, c)) <= radius:
                        powered.add((r, c))
    return powered


def _compute_room_tier_and_conversion(
    state: VaalTempleState,
    coord: Coord,
    connected: Set[Coord],
    powered: Set[Coord],
) -> Tuple[int, Optional[str]]:
    """Compute dynamic Tier (1..3) and conversion name based on PoE 2 adjacency rules."""
    tile = state.tiles[coord]
    spec = ROOMS[tile.room_id]
    if spec.is_special or tile.room_id in ("path", "royal_access"):
        return 1, None

    adj_ids = [
        state.tiles[nb].room_id
        for nb in _neighbors(coord)
        if nb in state.tiles and nb in connected
    ]

    conversion_name: Optional[str] = None
    for trigger_id, conv_label in spec.converts_with.items():
        if trigger_id in adj_ids:
            conversion_name = conv_label
            break

    if tile.manual_tier in (1, 2, 3):
        return tile.manual_tier, conversion_name

    # Count valid upgrade boosters from adjacent rooms + Generator power aura
    upgrade_points = 0
    for nb_id in adj_ids:
        if nb_id in spec.upgraded_by_adjacent:
            upgrade_points += 1
    if spec.requires_power and coord in powered:
        # Generator aura boosts power-dependent rooms (avoid double-counting adjacent generator)
        if "generator" not in adj_ids:
            upgrade_points += 1
        else:
            upgrade_points += 1  # adjacent generator gives strong power + adjacency

    # Tier thresholds: 0 boosters -> T1, 1 booster -> T2, 2+ boosters -> T3
    tier = min(3, 1 + upgrade_points)
    return tier, conversion_name


def _shortest_snake_path(
    state: VaalTempleState,
    starts: Set[Coord],
    goal: Coord,
    avoid_coords: Set[Coord] = frozenset(),
    avoid_neighbors_of_existing: bool = True,
) -> Optional[List[Coord]]:
    """
    Find shortest empty-cell path from any tile in `starts` to `goal` (inclusive)
    without creating loops or 2x2 boxes against existing placed tiles.
    Uses BFS over empty cells with snake-spacing heuristics.
    """
    if goal in starts:
        return []

    existing = set(state.tiles.keys()) - {goal}
    # Use Dijkstra-like priority queue (simple sorted list / heapq) to prefer zero-loop paths
    import heapq

    # Priority: (cost, steps, coord)
    pq: List[Tuple[int, int, Coord]] = []
    best_cost: Dict[Coord, int] = {}
    parent: Dict[Coord, Optional[Coord]] = {}

    # Seed with empty neighbors of `starts` (or direct hit if goal is already adjacent)
    for s in starts:
        for nb in _neighbors(s):
            if nb == goal:
                return [goal]
            if nb in existing or nb in avoid_coords:
                continue
            # Count how many existing tiles this step touches (ideally exactly 1!)
            touch_existing = sum(1 for x in _neighbors(nb) if x in existing)
            step_cost = 10 + max(0, touch_existing - 1) * 120
            if nb not in best_cost or step_cost < best_cost[nb]:
                best_cost[nb] = step_cost
                parent[nb] = None
                heapq.heappush(pq, (step_cost, 1, nb))

    while pq:
        cost, steps, cur = heapq.heappop(pq)
        if cost > best_cost.get(cur, 10**9):
            continue
        if cur == goal:
            # Reconstruct path
            path: List[Coord] = []
            node: Optional[Coord] = cur
            while node is not None:
                path.append(node)
                node = parent[node]
            path.reverse()
            return path

        for nb in _neighbors(cur):
            if nb == goal:
                new_cost = cost + 10
                if new_cost < best_cost.get(goal, 10**9):
                    best_cost[goal] = new_cost
                    parent[goal] = cur
                    heapq.heappush(pq, (new_cost, steps + 1, goal))
                continue

            if nb in existing or nb in avoid_coords:
                continue

            # Penalty if touching existing board tiles (prevents accidental loops)
            touch_existing = sum(1 for x in _neighbors(nb) if x in existing)
            penalty = 0
            if avoid_neighbors_of_existing and touch_existing > 0:
                penalty += touch_existing * 110
            # Slight preference for staying away from immediate Atziri wall until Royal Access
            new_cost = cost + 10 + penalty
            if new_cost < best_cost.get(nb, 10**9):
                best_cost[nb] = new_cost
                parent[nb] = cur
                heapq.heappush(pq, (new_cost, steps + 1, nb))

    return None


def analyze_temple(state: VaalTempleState) -> TempleAnalysis:
    """Run full deterministic structural, synergy, and safety analysis on the 9x9 board."""
    entrance = state.find_room("entrance") or DEFAULT_ENTRANCE
    atziri = state.find_room("atziri")
    architect = state.find_room("architect")

    connected = _connected_component(state, entrance)
    # Ignore Atziri when checking loops if Atziri is not yet unlocked
    special_ignore: Set[Coord] = set()
    if atziri and atziri not in connected:
        special_ignore.add(atziri)
    if architect and architect not in connected:
        special_ignore.add(architect)

    box_coords = _detect_boxes_2x2(connected, ignore=special_ignore)
    loop_coords = _detect_cycle_coords(connected, ignore=special_ignore)
    powered = _powered_coords(state, connected)

    # Check Architect & Atziri status
    architect_connected = bool(architect and architect in connected)
    royal_access_coords = state.find_all("royal_access")
    royal_access_connected = any(c in connected for c in royal_access_coords)
    atziri_unlocked = bool(atziri and atziri in connected and royal_access_connected)

    # Distances from connected frontier
    architect_dist: Optional[int] = None
    if architect:
        if architect_connected:
            architect_dist = 0
        else:
            avoid = {atziri} if atziri else set()
            path_to_arch = _shortest_snake_path(state, connected, architect, avoid_coords=avoid)
            architect_dist = max(0, len(path_to_arch) - 1) if path_to_arch else None

    atziri_dist: Optional[int] = None
    if atziri:
        if atziri_unlocked:
            atziri_dist = 0
        else:
            path_to_atz = _shortest_snake_path(state, connected, atziri)
            atziri_dist = max(0, len(path_to_atz) - 1) if path_to_atz else None

    # Compute BFS depth from entrance for tail/dead-end destabilization analysis
    depth: Dict[Coord, int] = {entrance: 0}
    q = deque([entrance])
    while q:
        u = q.popleft()
        for v in _neighbors(u):
            if v in connected and v not in depth:
                depth[v] = depth[u] + 1
                q.append(v)

    max_depth = max(depth.values(), default=0)

    # Evaluate each placed cell
    cells: Dict[Coord, CellEvaluation] = {}
    t3_count = 0
    total_score = 0
    recommended_locks: List[Tuple[Coord, str, int]] = []  # (coord, reason, priority)

    for coord, tile in state.tiles.items():
        spec = ROOMS[tile.room_id]
        is_conn = coord in connected
        is_pow = coord in powered
        in_loop = coord in loop_coords
        in_box = coord in box_coords
        tier, conv = _compute_room_tier_and_conversion(state, coord, connected, powered)

        if conv:
            disp_name = f"{conv} (T{tier})"
        elif spec.is_special or tile.room_id in ("path", "royal_access"):
            disp_name = spec.name
        else:
            disp_name = f"{spec.tier_names[tier - 1]} (T{tier})"

        if not spec.is_special and tile.room_id != "path" and is_conn and tier == 3:
            t3_count += 1

        # Score contribution
        if is_conn and not spec.is_special:
            tier_mult = {1: 1.0, 2: 1.65, 3: 2.6}[tier]
            val = int(spec.base_farm_value * tier_mult)
            if conv:
                val += 28
            total_score += val

        # Destabilization risk assessment
        deg = sum(1 for nb in _neighbors(coord) if nb in connected)
        is_leaf = is_conn and deg <= 1 and coord != entrance and not spec.is_special
        if spec.is_special:
            risk = "safe"
        elif tile.locked:
            risk = "safe"
        elif not is_conn:
            risk = "high"
        elif is_leaf:
            risk = "high"
        elif depth.get(coord, 0) >= max(2, max_depth - 2):
            risk = "medium"
        else:
            risk = "low"

        # Recommend Juatalotli's Lock Medallion targets
        rec_lock = False
        lock_reason = ""
        lock_prio = 0
        if is_conn and not tile.locked and not spec.is_special and tile.room_id != "path":
            if tile.room_id == "royal_access":
                rec_lock = True
                lock_reason = "Travar Royal Access Chamber para não perder o acesso à Atziri na Desestabilização"
                lock_prio = 120
            elif is_leaf and depth.get(coord, 0) >= max(3, max_depth - 1):
                rec_lock = True
                lock_reason = f"Ponta final da Cobra ({spec.name} T{tier}) — travar protege toda a cadeia atrás dela"
                lock_prio = 105 + spec.lock_priority // 5
            elif tier == 3 and spec.lock_priority >= 70:
                rec_lock = True
                lock_reason = f"Sala T3 de altíssimo valor ({disp_name})"
                lock_prio = spec.lock_priority
            elif tile.room_id == "spymaster" and tier >= 2:
                rec_lock = True
                lock_reason = "Spymaster mantém seu sustento de Lock Medallions"
                lock_prio = 90

        if rec_lock:
            recommended_locks.append((coord, lock_reason, lock_prio))

        cells[coord] = CellEvaluation(
            coord=coord,
            room_id=tile.room_id,
            tier=tier,
            display_name=disp_name,
            connected=is_conn,
            powered=is_pow,
            locked=tile.locked,
            in_loop=in_loop,
            in_box_2x2=in_box,
            destab_risk=risk,
            recommend_lock=rec_lock,
            lock_reason=lock_reason,
            conversion_name=conv,
        )

    # Penalize structural issues in total score
    total_score -= len(loop_coords) * 35
    total_score -= len(box_coords) * 30
    if architect_connected:
        total_score += 80
    if atziri_unlocked:
        total_score += 180

    # Build warnings
    warnings: List[str] = []
    if loop_coords:
        sample = ", ".join(coord_label(r, c) for r, c in sorted(loop_coords)[:4])
        warnings.append(f"❌ Loop fechado detectado ({sample}) — quebre o loop para manter a regra da Cobra!")
    if box_coords:
        warnings.append("⚠️ Bloco 2×2 detectado — evite quadrados cheios para não travar a expansão da Cobra.")
    disconnected_normal = [
        c for c, ev in cells.items()
        if not ev.connected and not ROOMS[ev.room_id].is_special
    ]
    if disconnected_normal:
        warnings.append(f"⚠️ {len(disconnected_normal)} sala(s) desconectada(s) da Entrada (serão apagadas na Desestabilização).")
    if architect_connected and not royal_access_coords:
        warnings.append("🗝️ Architect conectado! Derrote Xipocado (lvl 75+) para pegar a Royal Access Chamber e encaixar abaixo da Atziri.")
    if royal_access_coords and not atziri_unlocked:
        warnings.append("👑 Royal Access Chamber colocada, mas ainda não conecta fisicamente a Entrada à Atziri's Chamber!")

    # Sort lock recommendations by priority (top 4)
    recommended_locks.sort(key=lambda x: (-x[2], x[0]))
    top_locks = [(c, reason) for c, reason, _ in recommended_locks[:4]]

    non_special_count = sum(1 for t in state.tiles.values() if not ROOMS[t.room_id].is_special)

    return TempleAnalysis(
        cells=cells,
        connected_coords=connected,
        loop_coords=loop_coords,
        box_2x2_coords=box_coords,
        architect_coord=architect,
        atziri_coord=atziri,
        entrance_coord=entrance,
        architect_connected=architect_connected,
        architect_distance=architect_dist,
        royal_access_coords=royal_access_coords,
        royal_access_connected=royal_access_connected,
        atziri_unlocked=atziri_unlocked,
        atziri_distance=atziri_dist,
        t3_count=t3_count,
        total_rooms=non_special_count,
        total_score=max(0, total_score),
        recommended_locks=top_locks,
        warnings=warnings,
    )


# ---------------------------------------------------------------------------
# Optimal Blueprint Generators (Mode A: Fast Route | Mode B: Endgame Snake)
# ---------------------------------------------------------------------------

# Ideal alternating Endgame Snake template on 9x9 (zero loops, zero 2x2 boxes!)
# Winds cleanly from Entrance (8,4) -> bottom -> right -> row 6 -> left -> row 4 -> right -> row 2 -> top -> Royal Access (1,4) -> Atziri (0,4).
_ENDGAME_SNAKE_COORDS: List[Tuple[Coord, str, str, bool]] = [
    # Row 8 right wing
    ((8, 5), "armoury", "Início da Cobra: Armoury ativa Garrison seguinte", False),
    ((8, 6), "garrison", "Converte em Legion Barracks com Spymaster à direita", False),
    ((8, 7), "spymaster", "1º Spymaster: gera Lock Medallions e converte Garrisons", True),
    ((8, 8), "garrison", "Legion Barracks (convertida pelo Spymaster)", False),
    # Turn up along Col 8 with breathing row 7 empty on interior!
    ((7, 8), "armoury", "Curva segura na borda direita (mantém 1 linha vazia = zero loop)", False),
    ((6, 8), "smithy", "Smithy energizada pelo Generator logo à esquerda", False),
    # Row 6 going left
    ((6, 7), "generator", "Generator centraliza aura ⚡ (raio 2) em Smithy, Golem e Labs", True),
    ((6, 6), "golem_works", "Golem Works energizado multiplica Generator/Synthflesh/Alchemy", False),
    ((6, 5), "synthflesh", "Synthflesh Lab energizado converte Garrison vizinha em Transcendent", False),
    ((6, 4), "garrison", "Transcendent Barracks (convertida pelo Synthflesh Lab)", False),
    ((6, 3), "flesh_surgeon", "Flesh Surgeon em sinergia com Synthflesh (buff T3)", False),
    ((6, 2), "alchemy", "Alchemy Lab aumenta raridade e moedas + upa Armoury", False),
    ((6, 1), "armoury", "Armoury upada pela Alchemy Lab e pela Garrison acima", False),
    ((6, 0), "garrison", "Borda esquerda: sobe rumo ao cluster de Spymaster/Corrupção", False),
    # Turn up along Col 0 (Row 5 empty on interior -> zero 2x2 boxes!)
    ((5, 0), "spymaster", "2º Spymaster na dobra esquerda: converte Garrisons e sustenta Locks", True),
    ((4, 0), "garrison", "Legion Barracks (T3 com Spymaster + Commander)", False),
    # Row 4 going right
    ((4, 1), "commander", "Commander escala monstros Raros + upa Garrison vizinha", False),
    ((4, 2), "garrison", "Garrison no meio da espinha central", False),
    ((4, 3), "spymaster", "3º Spymaster: sustento pesado de Juatalotli's Medallions", True),
    ((4, 4), "garrison", "Legion Barracks central", False),
    ((4, 5), "armoury", "Armoury alternada na cobra", False),
    ((4, 6), "smithy", "2ª Smithy (energizada pelo Generator em L7, C8!)", False),
    ((4, 7), "alchemy", "Alchemy Lab escala drops no meio-topo", False),
    ((4, 8), "generator", "2º Generator energiza metade superior", False),
    # Turn up along Col 8 (Row 3 interior kept open for zero loops / Architect spawn!)
    ((3, 8), "path", "Corredor de curva (mantém espaço aberto para Architect)", False),
    ((2, 8), "vault", "Treasure Vault amplificado pelo Thaumaturge à esquerda", False),
    # Row 2 going left — Corruption / Thaumaturge / Atziri Bypass wing
    ((2, 7), "thaumaturge", "Thaumaturge escala Vault + Corruption Chamber (T3)", True),
    ((2, 6), "corruption", "Locus of Corruption (T3) — maior lucro do templo!", True),
    ((2, 5), "sacrificial", "Sacrificial Chamber upa Thaumaturge e dropa Vile Cultivation Orb", False),
    ((2, 4), "spymaster", "Trave antes da Royal Access (Atziri Bypass seguro!)", True),
    # Branch straight up into Atziri via Royal Access
    ((1, 4), "royal_access", "Royal Access Chamber conectada à Atziri (trave com Medallion!)", True),
]


def generate_blueprint(state: VaalTempleState, mode: str) -> List[BlueprintStep]:
    """
    Generate step-by-step ghost blueprint overlay for the chosen mode:
    - MODE_FAST_ROUTE: shortest zero-loop route from current connected temple -> Architect -> Royal Access -> Atziri.
    - MODE_ENDGAME_SNAKE: optimal full 9x9 serpentine T3 snake + Atziri Bypass (filtered to empty cells).
    """
    analysis = analyze_temple(state)
    steps: List[BlueprintStep] = []

    if mode == MODE_ENDGAME_SNAKE:
        step_idx = 1
        for coord, room_id, note, rec_lock in _ENDGAME_SNAKE_COORDS:
            if coord in state.tiles:
                continue
            steps.append(BlueprintStep(
                step_num=step_idx,
                coord=coord,
                room_id=room_id,
                note=note,
                recommend_lock=rec_lock,
            ))
            step_idx += 1
        return steps

    # MODE_FAST_ROUTE: Architect -> Royal Access -> Atziri
    virtual = state.clone()
    connected = set(analysis.connected_coords)
    step_idx = 1
    atziri = analysis.atziri_coord or DEFAULT_ATZIRI
    architect = analysis.architect_coord

    # Phase 1: Connect to Architect's Chamber if placed and not yet connected
    if architect and not analysis.architect_connected:
        path_arch = _shortest_snake_path(
            virtual,
            connected,
            architect,
            avoid_coords={atziri},
            avoid_neighbors_of_existing=True,
        )
        if path_arch:
            # All cells along path before Architect
            route_cells = [c for c in path_arch if c != architect]
            spine_cycle = ("armoury", "garrison", "spymaster", "garrison", "path")
            for idx, c in enumerate(route_cells):
                suggested = spine_cycle[idx % len(spine_cycle)]
                is_last = idx == len(route_cells) - 1
                note = (
                    "Conecta direto no Architect's Chamber! Derrote Xipocado (lvl 75+) para liberar a Royal Access."
                    if is_last
                    else f"Passo {step_idx} rumo ao Architect (sem loops)."
                )
                steps.append(BlueprintStep(step_idx, c, suggested, note, recommend_lock=is_last))
                virtual.set_tile(c, suggested)
                connected.add(c)
                step_idx += 1
            connected.add(architect)

    # Phase 2: Connect to Atziri's Chamber via Royal Access Chamber
    if atziri and not analysis.atziri_unlocked:
        # Ideal Royal Access spot is directly adjacent to Atziri (prefer below: (r+1, c))
        royal_candidates = [
            nb for nb in ((atziri[0] + 1, atziri[1]), (atziri[0], atziri[1] - 1), (atziri[0], atziri[1] + 1))
            if 0 <= nb[0] < GRID_SIZE and 0 <= nb[1] < GRID_SIZE
            and (nb not in virtual.tiles or virtual.tiles[nb].room_id == "royal_access")
        ]
        if royal_candidates:
            target_royal = royal_candidates[0]
            if target_royal not in virtual.tiles:
                path_royal = _shortest_snake_path(
                    virtual,
                    connected,
                    target_royal,
                    avoid_coords={atziri},
                    avoid_neighbors_of_existing=True,
                )
                if path_royal:
                    for idx, c in enumerate(path_royal):
                        is_royal = c == target_royal
                        if is_royal:
                            steps.append(BlueprintStep(
                                step_idx,
                                c,
                                "royal_access",
                                "Coloque a Royal Access Chamber aqui e limpe-a para destravar a Atziri's Chamber!",
                                recommend_lock=True,
                            ))
                        else:
                            suggested = "spymaster" if idx == len(path_royal) - 2 else "path"
                            note = (
                                "Antecâmara da Atziri — use Lock Medallion aqui antes de fazer a luta!"
                                if idx == len(path_royal) - 2
                                else "Estende o caminho limpo rumo à Atziri's Chamber (sem loops)."
                            )
                            steps.append(BlueprintStep(
                                step_idx,
                                c,
                                suggested,
                                note,
                                recommend_lock=(idx == len(path_royal) - 2),
                            ))
                        virtual.set_tile(c, "royal_access" if is_royal else "path")
                        connected.add(c)
                        step_idx += 1

    return steps


# ---------------------------------------------------------------------------
# Turn-by-Turn Deterministic Placement Optimizer ("Peças na Mão")
# ---------------------------------------------------------------------------

def recommend_best_moves(
    state: VaalTempleState,
    hand_room_ids: List[str],
    mode: str = MODE_FAST_ROUTE,
    top_k: int = 3,
) -> List[MoveRecommendation]:
    """
    Given the current 9x9 board and the list of rooms currently offered in the
    in-game Vaal Temple console hand, evaluate every legal empty cell adjacent
    to the connected temple and return the Top K optimal placements.
    """
    unique_hand = [rid for rid in dict.fromkeys(hand_room_ids) if rid in ROOMS and not ROOMS[rid].is_special]
    if not unique_hand:
        return []

    base_analysis = analyze_temple(state)
    connected = base_analysis.connected_coords
    blueprint = generate_blueprint(state, mode)
    blueprint_map: Dict[Coord, BlueprintStep] = {bp.coord: bp for bp in blueprint}

    # Candidate empty cells: adjacent to at least one connected room (except Atziri if not unlocked)
    candidate_cells: Set[Coord] = set()
    for c in connected:
        if state.tiles[c].room_id == "atziri":
            continue
        for nb in _neighbors(c):
            if nb not in state.tiles:
                candidate_cells.add(nb)

    if not candidate_cells:
        return []

    atziri = base_analysis.atziri_coord
    architect = base_analysis.architect_coord

    scored_moves: List[MoveRecommendation] = []

    for room_id in unique_hand:
        spec = ROOMS[room_id]
        for coord in sorted(candidate_cells):
            sim = state.clone()
            sim.set_tile(coord, room_id)
            sim_analysis = analyze_temple(sim)
            cell_ev = sim_analysis.cells[coord]

            score = 0
            reasons: List[str] = []
            warnings: List[str] = []

            # 1. Structural integrity (Snake Rule: ZERO loops, ZERO 2x2 boxes!)
            new_loops = sim_analysis.loop_coords - base_analysis.loop_coords
            new_boxes = sim_analysis.box_2x2_coords - base_analysis.box_2x2_coords
            creates_loop = bool(new_loops)
            creates_box = bool(new_boxes)

            if creates_loop:
                score -= 220
                warnings.append("Cria LOOP fechado — quebra a regra da Cobra!")
            if creates_box:
                score -= 140
                warnings.append("Forma quadrado 2×2 — dificulta expansão segura")
            if not creates_loop and not creates_box:
                score += 35
                reasons.append("Mantém a Cobra limpa (zero loops / zero 2×2)")

            # Degree check: extending from the current head (1 existing connection) is cleaner than branching
            adj_existing = [nb for nb in _neighbors(coord) if nb in connected]
            if len(adj_existing) == 1:
                score += 18

            # 2. Special rule for Royal Access Chamber
            if room_id == "royal_access":
                if atziri and _manhattan(coord, atziri) == 1:
                    score += 420
                    reasons.insert(0, "👑 DESTRAVA A ATZIRI'S CHAMBER imediatamente!")
                else:
                    score -= 180
                    warnings.append("Royal Access Chamber só deve ser colocada encostada na Atziri's Chamber!")

            # 3. Goal progression (Architect & Atziri)
            if architect and not base_analysis.architect_connected:
                if sim_analysis.architect_connected:
                    bonus = 260 if mode == MODE_FAST_ROUTE else 120
                    score += bonus
                    reasons.insert(0, "🏛️ Conecta direto no Architect's Chamber!")
                elif (
                    base_analysis.architect_distance is not None
                    and sim_analysis.architect_distance is not None
                    and sim_analysis.architect_distance < base_analysis.architect_distance
                ):
                    delta = base_analysis.architect_distance - sim_analysis.architect_distance
                    bonus = (75 if mode == MODE_FAST_ROUTE else 22) * delta
                    score += bonus
                    reasons.append(f"Aproxima {delta} casa(s) do Architect (restam {sim_analysis.architect_distance})")

            if atziri and not base_analysis.atziri_unlocked and room_id != "royal_access":
                # Don't waste the exact Royal Access slot right under Atziri with a random room!
                if _manhattan(coord, atziri) == 1 and not base_analysis.royal_access_coords:
                    score -= 130
                    warnings.append("Reserve essa casa encostada na Atziri para a Royal Access Chamber!")
                elif (
                    base_analysis.atziri_distance is not None
                    and sim_analysis.atziri_distance is not None
                    and sim_analysis.atziri_distance < base_analysis.atziri_distance
                ):
                    # In Fast Route, push to Atziri especially after Architect is reached
                    weight = 70 if (mode == MODE_FAST_ROUTE and base_analysis.architect_connected) else (30 if mode == MODE_FAST_ROUTE else 14)
                    delta = base_analysis.atziri_distance - sim_analysis.atziri_distance
                    score += weight * delta
                    reasons.append(f"Aproxima {delta} casa(s) da Atziri's Chamber")

            # 4. Blueprint alignment bonus
            if coord in blueprint_map:
                bp = blueprint_map[coord]
                # Stronger weight for next few steps of blueprint
                step_bonus = max(18, 65 - (bp.step_num - 1) * 8)
                if bp.room_id == room_id:
                    score += step_bonus + 45
                    reasons.append(f"Encaixe PERFEITO do Blueprint (Passo #{bp.step_num}: {spec.name})")
                else:
                    score += step_bonus // 2
                    reasons.append(f"Segue o traçado ideal do Blueprint (Passo #{bp.step_num})")

            # 5. Room quality, Tier-ups, Conversions & Adjacency Synergies
            farm_weight = 1.45 if mode == MODE_ENDGAME_SNAKE else 0.75
            score += int(spec.base_farm_value * farm_weight)

            # Check synergies with adjacent connected rooms
            synergy_notes: List[str] = []
            for nb in adj_existing:
                nb_id = state.tiles[nb].room_id
                syn = get_synergy(room_id, nb_id)
                if syn:
                    syn_bonus, syn_text = syn
                    score += int(syn_bonus * farm_weight)
                    synergy_notes.append(syn_text)

                # Bonus if placing this room UPGRADES an existing neighbor's Tier!
                old_nb_tier = base_analysis.cells[nb].tier
                new_nb_tier = sim_analysis.cells[nb].tier
                if new_nb_tier > old_nb_tier:
                    nb_name = ROOMS[nb_id].name
                    score += int(45 * farm_weight)
                    reasons.append(f"Sobe {nb_name} vizinha para T{new_nb_tier}!")

                # Bonus if placing this room CONVERTS an existing Garrison!
                if not base_analysis.cells[nb].conversion_name and sim_analysis.cells[nb].conversion_name:
                    score += int(50 * farm_weight)
                    reasons.append(f"Converte vizinha em {sim_analysis.cells[nb].conversion_name}!")

            # Check if this newly placed room itself gets converted or powered or higher tier
            if cell_ev.conversion_name:
                score += int(48 * farm_weight)
                reasons.append(f"Já entra convertida em {cell_ev.conversion_name}!")
            if cell_ev.tier >= 2:
                score += int((cell_ev.tier - 1) * 35 * farm_weight)
                reasons.append(f"Entra direto no Tier {cell_ev.tier} ({cell_ev.display_name})")
            if spec.requires_power and cell_ev.powered:
                score += int(42 * farm_weight)
                reasons.append("⚡ Energizada pela aura do Generator!")
            elif spec.requires_power and not cell_ev.powered:
                score -= 10
                warnings.append("Sem energia de Generator ainda (coloque Generator a até 2 casas)")

            # Generator aura bonus: count existing power-needing rooms within radius 2
            if room_id == "generator":
                powered_targets = [
                    c for c, t in state.tiles.items()
                    if c in connected and ROOMS[t.room_id].requires_power and _manhattan(coord, c) <= spec.power_radius
                ]
                if powered_targets:
                    score += int(len(powered_targets) * 48 * farm_weight)
                    names = ", ".join(ROOMS[state.tiles[c].room_id].name for c in powered_targets[:3])
                    reasons.append(f"⚡ Energiza {len(powered_targets)} sala(s): {names}")

            # Deduplicate synergy notes into reasons (keep top 2 concise)
            for s_note in dict.fromkeys(synergy_notes):
                if not any(s_note[:18].lower() in r.lower() for r in reasons):
                    reasons.append(s_note)

            if not reasons:
                reasons.append(f"Expande o templo com {spec.name}")

            scored_moves.append(MoveRecommendation(
                rank=0,
                room_id=room_id,
                coord=coord,
                score=score,
                creates_loop=creates_loop,
                creates_box=creates_box,
                resulting_tier=cell_ev.tier,
                conversion_name=cell_ev.conversion_name,
                reasons=reasons[:4],
                warnings=warnings[:3],
            ))

    # Sort descending by score; prefer clean non-loop moves first
    scored_moves.sort(key=lambda m: (m.creates_loop, m.creates_box, -m.score, m.coord))

    # Pick diverse Top K (avoid showing 3 identical coords unless no other option)
    selected: List[MoveRecommendation] = []
    used_pairs: Set[Tuple[str, Coord]] = set()
    for move in scored_moves:
        key = (move.room_id, move.coord)
        if key in used_pairs:
            continue
        used_pairs.add(key)
        move.rank = len(selected) + 1
        selected.append(move)
        if len(selected) >= top_k:
            break

    return selected


# ---------------------------------------------------------------------------
# Ready-Made Example Temples (for learning / testing)
# ---------------------------------------------------------------------------

def build_example_fast_route() -> VaalTempleState:
    """Example mid-run board approaching Architect -> Royal Access -> Atziri cleanly."""
    st = VaalTempleState()
    st.reset_fresh(architect_coord=(3, 6))
    for coord, rid, locked in [
        ((8, 5), "armoury", False),
        ((8, 6), "garrison", False),
        ((7, 6), "spymaster", True),
        ((6, 6), "garrison", False),
        ((5, 6), "armoury", False),
        ((4, 6), "smithy", False),
        # Connects right into Architect at (3, 6)!
        ((4, 5), "generator", True),
        ((4, 4), "golem_works", False),
        ((3, 4), "thaumaturge", False),
        ((2, 4), "corruption", True),
        ((1, 4), "royal_access", True),
    ]:
        st.set_tile(coord, rid, locked=locked)
    return st


def build_example_endgame_snake() -> VaalTempleState:
    """Full optimal Endgame 9x9 Snake with T3 synergies, Locks & Atziri Bypass."""
    st = VaalTempleState()
    st.reset_fresh(architect_coord=(3, 2))
    for coord, rid, _note, rec_lock in _ENDGAME_SNAKE_COORDS:
        st.set_tile(coord, rid, locked=rec_lock)
    return st
