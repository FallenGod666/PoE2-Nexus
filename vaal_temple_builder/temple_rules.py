"""
PoE 2 Vaal Temple — Complete Room Definitions, Adjacency Rules & Conversions.

Standalone module (ready for future integration into PoE2-Nexus).
All rules are deterministic and modeled after Path of Exile 2's 9x9 Vaal Temple
(Fate of the Vaal / Conquerors of Wraeclast).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

GRID_SIZE = 9
DEFAULT_ENTRANCE: Tuple[int, int] = (8, 4)  # L9, C5 (bottom-center)
DEFAULT_ATZIRI: Tuple[int, int] = (0, 4)    # L1, C5 (top-center)
DEFAULT_ARCHITECT: Tuple[int, int] = (3, 6) # L4, C7 (typical mid-upper offset)


@dataclass(frozen=True)
class RoomSpec:
    id: str
    name: str
    short_name: str
    icon: str
    family: str           # core, combat, crafting, support, corruption, reward, special
    color: str            # primary fill color for grid tile
    border_color: str     # accent border color
    tier_names: Tuple[str, str, str]
    description: str
    upgraded_by_adjacent: Tuple[str, ...] = ()
    requires_power: bool = False
    power_radius: int = 0  # Manhattan distance for Generator aura
    converts_with: Dict[str, str] = field(default_factory=dict)  # neighbor_id -> converted name
    base_farm_value: int = 10
    lock_priority: int = 0
    is_special: bool = False
    is_placeable_in_hand: bool = True


# Complete PoE 2 Vaal Temple room catalog
ROOMS: Dict[str, RoomSpec] = {
    # --- Special / Fixed / Boss Rooms ---
    "entrance": RoomSpec(
        id="entrance",
        name="Entrada (Foyer)",
        short_name="ENTRADA",
        icon="🚪",
        family="special",
        color="#14532D",
        border_color="#22C55E",
        tier_names=("Entrada", "Entrada", "Entrada"),
        description="Ponto de entrada fixo do Templo Vaal (L9, C5). Todo o caminho da cobra parte daqui.",
        base_farm_value=0,
        lock_priority=0,
        is_special=True,
        is_placeable_in_hand=False,
    ),
    "atziri": RoomSpec(
        id="atziri",
        name="Atziri's Chamber",
        short_name="ATZIRI",
        icon="👑",
        family="special",
        color="#7F1D1D",
        border_color="#EF4444",
        tier_names=("Atziri's Chamber", "Atziri's Chamber", "Atziri's Chamber"),
        description="Câmara da Atziri (topo). Exige conectar e limpar a Royal Access Chamber para destravar a porta.",
        base_farm_value=0,
        lock_priority=0,
        is_special=True,
        is_placeable_in_hand=False,
    ),
    "architect": RoomSpec(
        id="architect",
        name="Architect's Chamber",
        short_name="ARCHITECT",
        icon="🏛️",
        family="special",
        color="#581C87",
        border_color="#C084FC",
        tier_names=("Architect's Chamber", "Architect's Chamber", "Architect's Chamber"),
        description="Xipocado, o Arquiteto Real (área 75+). Derrotá-lo libera a Royal Access Chamber (mas gera Desestabilização forte).",
        base_farm_value=0,
        lock_priority=0,
        is_special=True,
        is_placeable_in_hand=False,
    ),
    "royal_access": RoomSpec(
        id="royal_access",
        name="Royal Access Chamber",
        short_name="ROYAL ACC",
        icon="🗝️",
        family="special",
        color="#78350F",
        border_color="#FBBF24",
        tier_names=("Royal Access", "Royal Access", "Royal Access"),
        description="Sala-chave obtida no console do Architect. Conecte fisicamente à Atziri's Chamber e limpe para abrir a luta contra Atziri.",
        base_farm_value=90,
        lock_priority=100,
        is_special=False,
        is_placeable_in_hand=True,
    ),

    # --- Corridors / Neutral ---
    "path": RoomSpec(
        id="path",
        name="Corredor (Path)",
        short_name="PATH",
        icon="➕",
        family="core",
        color="#1E293B",
        border_color="#64748B",
        tier_names=("Corredor", "Corredor", "Corredor"),
        description="Conector neutro para estender a cobra, alcançar o Architect/Atziri ou absorver desestabilização sem perder salas caras.",
        base_farm_value=4,
        lock_priority=0,
    ),

    # --- Combat & Snake Spine Core ---
    "spymaster": RoomSpec(
        id="spymaster",
        name="Spymaster",
        short_name="SPYMASTER",
        icon="🗡️",
        family="support",
        color="#312E81",
        border_color="#818CF8",
        tier_names=("Spymaster's Den", "Hall of Whispers", "Viper Spymaster"),
        description="Motor principal do Endgame! Converte Garrison vizinha em Legion Barracks, amplifica Labs/Generators e dropa Juatalotli's Medallions (Locks).",
        upgraded_by_adjacent=("garrison", "alchemy", "synthflesh", "generator"),
        base_farm_value=42,
        lock_priority=95,
    ),
    "garrison": RoomSpec(
        id="garrison",
        name="Garrison",
        short_name="GARRISON",
        icon="🛡️",
        family="combat",
        color="#1E3A5F",
        border_color="#38BDF8",
        tier_names=("Guardhouse", "Barracks", "Hall of War"),
        description="Espinha dorsal da cobra. Converte em Legion Barracks ao lado de Spymaster ou Transcendent Barracks ao lado de Synthflesh Lab.",
        upgraded_by_adjacent=("commander", "armoury", "spymaster", "synthflesh"),
        converts_with={
            "spymaster": "Legion Barracks",
            "synthflesh": "Transcendent Barracks",
        },
        base_farm_value=28,
        lock_priority=65,
    ),
    "armoury": RoomSpec(
        id="armoury",
        name="Armoury",
        short_name="ARMOURY",
        icon="⚔️",
        family="combat",
        color="#164E63",
        border_color="#22D3EE",
        tier_names=("Armoury Depot", "Arsenal", "Hall of Arms"),
        description="Upa Garrison adjacente e recebe upgrade de Smithy ou Alchemy Lab. Peça-chave na alternância da cobra (Armoury ↔ Garrison ↔ Spymaster).",
        upgraded_by_adjacent=("smithy", "alchemy", "garrison"),
        base_farm_value=24,
        lock_priority=50,
    ),
    "commander": RoomSpec(
        id="commander",
        name="Commander",
        short_name="COMMANDER",
        icon="🎖️",
        family="combat",
        color="#1E3A8A",
        border_color="#60A5FA",
        tier_names=("Commander's Post", "War Room", "Hall of Command"),
        description="Aumenta drasticamente monstros Raros (+15% a +60%). Sobe de Tier com Garrison vizinha e escala com Golem Works.",
        upgraded_by_adjacent=("garrison", "golem_works"),
        base_farm_value=22,
        lock_priority=45,
    ),

    # --- Power & Crafting ---
    "generator": RoomSpec(
        id="generator",
        name="Generator",
        short_name="GENERATOR",
        icon="⚡",
        family="crafting",
        color="#0F4C5C",
        border_color="#2DD4BF",
        tier_names=("Dynamo", "Shrine of Empowerment", "Solar Nexus"),
        description="Projeta energia num raio de 2 casas (aura azul) para energizar Smithy, Synthflesh Lab, Golem Works e Alchemy Lab rumo ao T3.",
        upgraded_by_adjacent=("spymaster", "golem_works"),
        power_radius=2,
        base_farm_value=32,
        lock_priority=80,
    ),
    "smithy": RoomSpec(
        id="smithy",
        name="Smithy",
        short_name="SMITHY",
        icon="🔨",
        family="crafting",
        color="#7C2D12",
        border_color="#FB923C",
        tier_names=("Bronzeworks", "Chamber of Iron", "Golden Forge"),
        description="Recompensas top de craft (Catalyzing Infusers no T3!). Precisa de energia do Generator (raio 2) ou Armoury/Golem Works vizinhos.",
        upgraded_by_adjacent=("armoury", "golem_works", "generator"),
        requires_power=True,
        base_farm_value=36,
        lock_priority=85,
    ),
    "golem_works": RoomSpec(
        id="golem_works",
        name="Golem Works",
        short_name="GOLEM WRK",
        icon="🤖",
        family="support",
        color="#365314",
        border_color="#A3E635",
        tier_names=("Golem Workshop", "Construct Foundry", "Apex Golem Works"),
        description="Multiplica efeitos (+8% a +30%) de Generator, Synthflesh Lab, Flesh Surgeon, Alchemy Lab e Transcendent Barracks.",
        upgraded_by_adjacent=("generator", "synthflesh", "smithy"),
        requires_power=True,
        base_farm_value=26,
        lock_priority=55,
    ),

    # --- Labs & XP / Buffs ---
    "synthflesh": RoomSpec(
        id="synthflesh",
        name="Synthflesh Lab",
        short_name="SYNTH LAB",
        icon="🧬",
        family="support",
        color="#064E3B",
        border_color="#34D399",
        tier_names=("Synthflesh Lab", "Apex Lab", "Transcendent Lab"),
        description="Escala XP e densidade; converte Garrison vizinha em Transcendent Barracks. Sinergia direta com Flesh Surgeon, Generator e Golem Works.",
        upgraded_by_adjacent=("generator", "golem_works", "flesh_surgeon", "spymaster"),
        requires_power=True,
        base_farm_value=26,
        lock_priority=60,
    ),
    "flesh_surgeon": RoomSpec(
        id="flesh_surgeon",
        name="Flesh Surgeon",
        short_name="SURGEON",
        icon="🩺",
        family="support",
        color="#831843",
        border_color="#F472B6",
        tier_names=("Surgeon's Table", "Operating Theatre", "Apex Flesh Surgeon"),
        description="Amplifica monstros Únicos. No T3 libera modificação de membro (buff grátis até morrer).",
        upgraded_by_adjacent=("synthflesh", "golem_works"),
        base_farm_value=24,
        lock_priority=50,
    ),
    "alchemy": RoomSpec(
        id="alchemy",
        name="Alchemy Lab",
        short_name="ALCHEMY",
        icon="⚗️",
        family="reward",
        color="#713F12",
        border_color="#FACC15",
        tier_names=("Alchemy Lab", "Transmutation Lab", "Grand Alchemist"),
        description="Aumenta raridade de itens e drops de moeda/ouro. Upa Armoury vizinha e escala com Spymaster, Generator e Golem Works.",
        upgraded_by_adjacent=("spymaster", "golem_works", "generator"),
        requires_power=True,
        base_farm_value=28,
        lock_priority=60,
    ),

    # --- Corruption, Sacrifice & Vault Cluster ---
    "thaumaturge": RoomSpec(
        id="thaumaturge",
        name="Thaumaturge",
        short_name="THAUMAT.",
        icon="🔮",
        family="corruption",
        color="#4C1D95",
        border_color="#A78BFA",
        tier_names=("Thaumaturge's Study", "Arcane Sanctum", "Thaumaturge's Lab"),
        description="Escala brutalmente Corruption Chamber, Sacrificial Chamber e Treasure Vault. Sobe de Tier com Sacrificial/Corruption adjacentes.",
        upgraded_by_adjacent=("sacrificial", "corruption", "vault"),
        base_farm_value=36,
        lock_priority=85,
    ),
    "corruption": RoomSpec(
        id="corruption",
        name="Corruption Chamber",
        short_name="CORRUPT.",
        icon="🩸",
        family="corruption",
        color="#7F1D1D",
        border_color="#F87171",
        tier_names=("Corruption Chamber", "Catalyst of Corruption", "Locus of Corruption"),
        description="Altíssimo lucro! T1-T2 têm Altar de Corrupção; T3 dá Corruption Instiller / Architect's Orb. Coloque ao lado do Thaumaturge.",
        upgraded_by_adjacent=("thaumaturge", "sacrificial"),
        base_farm_value=40,
        lock_priority=92,
    ),
    "sacrificial": RoomSpec(
        id="sacrificial",
        name="Sacrificial Chamber",
        short_name="SACRIF.",
        icon="🔥",
        family="corruption",
        color="#9A3412",
        border_color="#F97316",
        tier_names=("Sacrificial Altar", "Hall of Offerings", "Apex of Ascension"),
        description="Permite sacrificar sala vizinha para upar/alterar nós; upa Thaumaturge adjacente e dropa Vile Cultivation Orb no T3.",
        upgraded_by_adjacent=("thaumaturge", "corruption"),
        base_farm_value=32,
        lock_priority=75,
    ),
    "vault": RoomSpec(
        id="vault",
        name="Treasure Vault",
        short_name="VAULT",
        icon="💎",
        family="reward",
        color="#854D0E",
        border_color="#EAB308",
        tier_names=("Sealed Vault", "Gilded Vault", "Vault of Atziri"),
        description="Baús de alta raridade e Únicos exclusivos no T3. Coloque ao lado de Thaumaturge para maximizar recompensas.",
        upgraded_by_adjacent=("thaumaturge", "alchemy"),
        base_farm_value=30,
        lock_priority=70,
    ),
}

# Ordered list for UI selectors (hand picker & manual brush)
HAND_ROOM_IDS: List[str] = [
    "spymaster",
    "garrison",
    "armoury",
    "smithy",
    "generator",
    "thaumaturge",
    "corruption",
    "sacrificial",
    "alchemy",
    "vault",
    "commander",
    "synthflesh",
    "golem_works",
    "flesh_surgeon",
    "path",
    "royal_access",
]

# Pairwise synergy bonuses used by the deterministic placement optimizer
# (room_a, room_b) -> (score_bonus, human_readable_reason_pt)
SYNERGY_PAIRS: Dict[Tuple[str, str], Tuple[int, str]] = {
    ("garrison", "spymaster"): (55, "Converte Garrison em Legion Barracks + gera Lock Medallions"),
    ("garrison", "synthflesh"): (42, "Converte Garrison em Transcendent Barracks"),
    ("garrison", "armoury"): (32, "Armoury ↔ Garrison upam de Tier juntos (base da Cobra)"),
    ("garrison", "commander"): (28, "Commander ↔ Garrison escalam monstros raros e sobem Tier"),
    ("smithy", "generator"): (50, "Generator energiza Smithy rumo à Golden Forge (T3)"),
    ("smithy", "armoury"): (34, "Smithy ↔ Armoury se fortalecem e sobem de Tier"),
    ("smithy", "golem_works"): (30, "Golem Works potencializa Smithy"),
    ("alchemy", "armoury"): (28, "Alchemy Lab upa Armoury adjacente"),
    ("alchemy", "spymaster"): (32, "Spymaster amplifica Alchemy Lab"),
    ("alchemy", "generator"): (26, "Generator energiza Alchemy Lab"),
    ("alchemy", "golem_works"): (26, "Golem Works multiplica Alchemy Lab"),
    ("thaumaturge", "corruption"): (55, "Thaumaturge escala Locus of Corruption (altíssimo lucro)"),
    ("thaumaturge", "sacrificial"): (48, "Sacrificial upa Thaumaturge e escala ofertas T3"),
    ("thaumaturge", "vault"): (40, "Thaumaturge melhora os baús do Treasure Vault"),
    ("corruption", "sacrificial"): (35, "Sinergia direta de Corrupção + Sacrifício"),
    ("synthflesh", "flesh_surgeon"): (34, "Synthflesh Lab + Flesh Surgeon escalam XP e buff T3"),
    ("synthflesh", "golem_works"): (30, "Golem Works multiplica Synthflesh Lab"),
    ("synthflesh", "generator"): (30, "Generator energiza Synthflesh Lab"),
    ("synthflesh", "spymaster"): (30, "Spymaster amplifica Synthflesh Lab"),
    ("generator", "golem_works"): (36, "Generator energiza Golem Works e escala infraestrutura"),
    ("generator", "spymaster"): (34, "Spymaster amplifica Generator"),
    ("commander", "golem_works"): (24, "Golem Works escala o Commander"),
    ("vault", "alchemy"): (22, "Alchemy Lab complementa raridade do Vault"),
}


def get_synergy(room_a: str, room_b: str) -> Optional[Tuple[int, str]]:
    """Return symmetric synergy (bonus, explanation) between two room IDs."""
    if (room_a, room_b) in SYNERGY_PAIRS:
        return SYNERGY_PAIRS[(room_a, room_b)]
    if (room_b, room_a) in SYNERGY_PAIRS:
        return SYNERGY_PAIRS[(room_b, room_a)]
    return None


def coord_label(r: int, c: int) -> str:
    """Human-friendly 1-based coordinate label (L1..L9, C1..C9)."""
    return f"L{r + 1}, C{c + 1}"
