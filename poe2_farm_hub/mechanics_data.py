"""
PoE 2 Farm Hub — Mechanics Data Loader, Validator & Live Price Enricher.

Loads `poe2_farm_hub/research_meta.json` (auto-reloading cleanly whenever the
file changes on disk) with a complete 8-mechanic built-in fallback for resilient
startup and testing. Enriches signature drops with live prices from
`economy_live.py`, computes clamped `live_div_per_hour`, scales calculator
defaults, and returns all 8 canonical mechanics sorted strictly descending by
`live_div_per_hour`.
"""

from __future__ import annotations

import copy
import json
import math
from pathlib import Path
import re
import sys
import threading
from typing import Dict, List, Optional, Tuple, Union

_LOCAL_HUB_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _LOCAL_HUB_DIR.parent
if not getattr(sys, "frozen", False) and _REPO_ROOT.is_dir():
    if str(_REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(_REPO_ROOT))

try:
    from poe2_farm_hub import economy_live
except ImportError:
    if _LOCAL_HUB_DIR.is_dir() and str(_LOCAL_HUB_DIR) not in sys.path:
        sys.path.insert(0, str(_LOCAL_HUB_DIR))
    import economy_live  # type: ignore


def get_bundle_hub_dir() -> Path:
    """Return read-only poe2_farm_hub asset directory (sys._MEIPASS when frozen, local dir in dev)."""
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass) / "poe2_farm_hub"
    return Path(__file__).resolve().parent


def get_research_meta_path() -> Path:
    """Return read-only path to research_meta.json."""
    return get_bundle_hub_dir() / "research_meta.json"


HUB_DIR = get_bundle_hub_dir()
RESEARCH_META_PATH = get_research_meta_path()

CANONICAL_MECHANIC_IDS: Tuple[str, ...] = (
    "ritual",
    "abyss",
    "breach",
    "delirium",
    "vaal_temple",
    "tablets_boss_rush",
    "expedition",
    "trials",
)

MECHANIC_ID_ALIASES: Dict[str, str] = {
    "boss_rush": "tablets_boss_rush",
    "tablets_and_boss_rush": "tablets_boss_rush",
    "temple": "vaal_temple",
}

VALID_BUDGET_TIERS = {"low", "mid", "high"}
VALID_PRIORITIES = {"Obrigatório", "Recomendado"}
VALID_POINTS_TIERS = {
    "2 pts",
    "4 pts",
    "6 pts",
    "8 pts",
    "Fase 1 (Início)",
    "Fase 2 (Core)",
    "Fase 3 (Endgame)",
    "Fase 4 (Max)",
}
VALID_ACTIONS_PT = {"Vender na hora", "Guardar/Craftar", "Usar no Farm"}

MULTIPLIER_MIN = 0.65
MULTIPLIER_MAX = 1.65

_PRICE_NUM_RE = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*(?:[-–—a]\s*(\d+(?:[.,]\d+)?))?\s*\+?\s*(div(?:ine)?s?|chaos|c\b|ex(?:alted)?s?)",
    re.IGNORECASE,
)


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def _format_live_price(live_chaos: float, live_divine: float) -> str:
    if live_divine >= 0.5:
        return f"{live_divine:.2f} Div"
    if live_chaos >= 1.0:
        return f"{int(round(live_chaos))}c"
    return f"{live_chaos:.1f}c"


def _parse_baseline_div(
    price_text: str,
    divine_to_chaos: float,
    divine_to_exalted: float,
) -> Optional[float]:
    """Extract a baseline expected value in Divines from `estimated_price_text`."""
    if not price_text:
        return None
    m = _PRICE_NUM_RE.search(str(price_text))
    if not m:
        return None
    n1 = float(m.group(1).replace(",", "."))
    n2 = float(m.group(2).replace(",", ".")) if m.group(2) else n1
    val = (n1 + n2) / 2.0
    unit = m.group(3).lower()
    if val <= 0:
        return None
    if unit.startswith("div"):
        return val
    if unit.startswith("ex"):
        rate = divine_to_exalted if divine_to_exalted > 0 else 120.0
        return val / rate
    # Chaos
    rate = divine_to_chaos if divine_to_chaos > 0 else 105.0
    return val / rate


def _make_fallback_mechanic(
    mech_id: str,
    name: str,
    subtitle: str,
    icon: str,
    accent_color: str,
    category_tag: str,
    base_div: float,
    div_min: float,
    div_max: float,
    budget_tier: str,
    budget_label: str,
    invest_10: float,
    clear_r: int,
    boss_r: int,
    tank_r: int,
    ideal_builds: str,
    why_pt: str,
    boss_name: str,
    boss_find: str,
    main_nodes: List[Tuple[str, str, str]],
    mech_nodes: List[Tuple[str, str, str]],
    tablet_type: str,
    prefixes: List[str],
    suffixes: List[str],
    biomes: List[str],
    anoint: str,
    drops: List[Tuple[str, str, str, str, str, str]],
    steps: List[Tuple[str, str]],
    checklist: List[str],
    tablet_cost: float,
    waystone_cost: float,
    gross_10: float,
    mins_per_map: float,
) -> dict:
    return {
        "id": mech_id,
        "name": name,
        "subtitle": subtitle,
        "icon": icon,
        "accent_color": accent_color,
        "category_tag": category_tag,
        "base_div_per_hour": base_div,
        "div_per_hour_min": div_min,
        "div_per_hour_max": div_max,
        "live_div_per_hour": base_div,
        "budget_tier": budget_tier,
        "budget_label": budget_label,
        "investment_per_10_maps_div": invest_10,
        "build_profile": {
            "clear_rating": clear_r,
            "boss_rating": boss_r,
            "tank_rating": tank_r,
            "ideal_builds_pt": ideal_builds,
        },
        "why_profitable_pt": why_pt,
        "unlock_bosses": [
            {
                "stage": "Fase 1 (Hub)",
                "boss_name": f"{boss_name} — Desbloqueio Inicial",
                "how_to_find": boss_find,
                "tip_pt": "Complete mapas ao redor do Hub da mecânica no Atlas 1.0 para liberar os primeiros pontos.",
            },
            {
                "stage": "Fase 2 (Core)",
                "boss_name": f"{boss_name} — Escalada",
                "how_to_find": f"Aloque os Keystones/Notables principais da mecânica e rode mapas T15 (6 mods).",
                "tip_pt": "Garanta resistências capadas (75%+) e DPS consistente.",
            },
            {
                "stage": "Fase 3 (Pinnacle +3 pts)",
                "boss_name": f"{boss_name} (Pinnacle Boss)",
                "how_to_find": f"Derrote {boss_name} sendo o dono da área (Area Owner) para ganhar +3 pontos por kill.",
                "tip_pt": "Priorize mobilidade para evitar slams telegráficos e áreas de chão.",
            },
            {
                "stage": "Fase 4 (Árvore Full)",
                "boss_name": f"{boss_name} — Setup Endgame",
                "how_to_find": f"Feche os nós finais da sub-árvore (24–36 pts) + Masters of the Atlas (Doryani/Hilda/Jado).",
                "tip_pt": "Com a árvore completa + 3 Tablets Raros no Map Device, o Div/h atinge o teto.",
            },
        ],
        "atlas_main_tree": [
            {"node_name": n, "priority": p, "effect_pt": e}
            for n, p, e in main_nodes
        ],
        "atlas_mechanic_tree": [
            {"points_tier": pt, "node_name": n, "effect_pt": e}
            for pt, n, e in mech_nodes
        ],
        "tablets_guide": {
            "tablet_type": tablet_type,
            "quantity_needed": "3 Tablets Raros no Map Device (Waystone 6+ mods)",
            "prefix_mods": prefixes,
            "suffix_mods": suffixes,
            "avoid_mods": ["Tablets mágicos sem upgrade para Raro (alocar Divine Power / Environment of the Exceptional)"],
            "buying_tip_pt": "Dê upgrade nos Tablets para Raro (4 mods) via Divine Power e insira até 3 diretamente no Map Device.",
        },
        "tower_setup": {
            "overlap_target": "Map Device: 3 Slots de Tablet (Waystone 6+ mods) + Precursor Towers (Fog + Ancient Mods)",
            "ideal_biomes": biomes,
            "positioning_steps_pt": [
                "1. Insira até 3 Precursor Tablets Raros diretamente no Map Device junto com um Waystone T15/T16 de 6+ mods.",
                "2. Complete Precursor Towers para limpar Fog of War, dropar Tablets e injetar Ancient Modifiers (Spires of the Precursors).",
                "3. Configure Masters of the Atlas (Doryani: Disengaged Safeties / Improved Calibration ou Hilda / Jado).",
            ],
            "pro_tip_pt": "Com Doryani: Disengaged Safeties, suas áreas já ficam Irradiated (+1 Lv) sem gastar slot de Tablet!",
        },
        "waystone_t15_t16": {
            "recommended_tier": "T15 Rare 6-Mod (ou T16 Corrupted para Area Level 82)",
            "craft_steps_pt": [
                "1. Use Alchemy / Regal em Waystone T15 até fechar 4 mods.",
                "2. Feche 6 mods com Exalted Orbs priorizando Pack Size e Quantity.",
                "3. Aplique Distilled Emotions antes de corromper com Vaal Orb.",
            ],
            "distilled_anoint": anoint,
            "good_mods": ["Increased Pack Size", "Increased Quantity of Items", "Increased Rare Monsters"],
            "deadly_mods": ["Monsters penetrate Elemental Resistances", "-Max Player Resistances", "Temporal Chains + Burning Ground"],
        },
        "valuable_drops": [
            {
                "item_name": item,
                "poe_ninja_name": ninja,
                "category": cat,
                "estimated_price_text": price,
                "live_chaos": None,
                "live_divine": None,
                "action_pt": act,
                "drop_source_pt": src,
            }
            for item, ninja, cat, price, act, src in drops
        ],
        "step_by_step_strategy": [
            {"step": i + 1, "title_pt": title, "detail_pt": detail}
            for i, (title, detail) in enumerate(steps)
        ],
        "quick_checklist": [
            {"id": f"{mech_id}_{i + 1}", "label_pt": label}
            for i, label in enumerate(checklist)
        ],
        "calc_defaults": {
            "maps_count": 10,
            "tablet_cost_div": tablet_cost,
            "waystone_cost_div": waystone_cost,
            "expected_gross_div": gross_10,
            "avg_minutes_per_map": mins_per_map,
        },
        "has_temple_widget": mech_id == "vaal_temple",
    }


def _build_fallback_mechanics() -> Dict[str, dict]:
    """Complete built-in schema-compliant fallback for all 8 canonical mechanics (PoE 2 1.0)."""
    items = [
        _make_fallback_mechanic(
            "ritual", "Ritual", "Caer Tarth, Queen's Ritual & Chaotic Omens", "🩸", "#EF4444", "Jackpot & Omens",
            21.0, 13.0, 35.0, "high", "Médio-Alto", 3.6, 4, 4, 5,
            "Spark Stormweaver, Blade of Night Assassin, Minion Infernalist",
            "Omens Chaotic (Rarity/Quantity/Monsters) e de crafting (Erasure/Annulment/Whittling) + Queen's Ritual (+10 Omens) geram lucros absurdos.",
            "The King in the Mists", "Complete mapas perto de Caer Tarth e use An Audience with the King no Realmgate (+3 pts por kill).",
            [
                ("The Journey Ahead", "Obrigatório", "Keystone Core 1.0: selecione +10% Pack Size para multiplicar Tribute."),
                ("Eons of Escalation", "Obrigatório", "+75% Rare Monsters e 1 Rare duplicado por área."),
            ],
            [
                ("Fase 1 (Início)", "Tempting Offers + Magnanimous Offerings", "+1 Reroll extra e 20% chance de Free Reroll nos altares."),
                ("Fase 2 (Core)", "Mysterious Rites + Reborn in Shadow", "8% chance de Queen's Ritual (+10 Omens!) e +40% Magic/Rare revividos."),
                ("Fase 3 (Endgame)", "Invigorated Sacrifices + Royal Lenience", "Menos penalidade de Tribute e Defer usando Tribute já ofertado ao Rei."),
                ("Fase 4 (Max)", "Prayer and Pledge + Royal Tithe", "10% do Tribute gasto + 15% extra ao ofertar aceleram Audience with the King."),
            ],
            "Ritual Precursor Tablet (Raro 4-mods)",
            ["+X% increased Tribute gained from monsters", "Maps have additional Ritual Altars"],
            ["+1 Reroll of Ritual Favours", "Reduced Tribute cost of rerolling Favours"],
            ["Augury", "Crypt", "Decay", "Savannah"],
            "Liquid Emotions de Pack Size / Rare Monsters (opcional)",
            [
                ("Omen of Chaotic Rarity", "Omen of Chaotic Rarity", "Omen", "~68 Div", "Vender na hora", "Altar de Ritual T15+ (Defer imediato!)"),
                ("Omen of Sinistral Erasure", "Omen of Sinistral Erasure", "Omen", "~6.6 Div", "Vender na hora", "Altar de Ritual T15+"),
                ("Omen of Whittling", "Omen of Whittling", "Omen", "~4.8 Div", "Vender na hora", "Altar de Ritual T15+"),
            ],
            [
                ("Equipe 3 Ritual Tablets no Map Device", "Use Waystone T15 de 6 mods com Pack Size alto."),
                ("Comece pelo altar com Boss ou mais Raros", "Monstros do 1º altar revivem em todos os seguintes."),
                ("Faça todos os altares antes de comprar", "Aproveite Magnanimous Offerings (20% Free Reroll) com Tribute cheio."),
                ("Dê Defer em Omens antes de rolar", "Use Royal Lenience se faltar Tribute normal em um jackpot."),
            ],
            [
                "Mysterious Rites + Tempting Offers + Magnanimous Offerings alocados",
                "3 Ritual Tablets Raros no Map Device (Waystone 6 mods)",
                "Area Level 79–80+ ativo (Doryani: Disengaged Safeties)",
                "Sempre checar itens diferidos antes de apertar Reroll",
            ],
            2.2, 1.4, 16.5, 3.7,
        ),
        _make_fallback_mechanic(
            "breach", "Breach", "Monastery, Breach Hives, Genesis Tree & Vruun", "🖐️", "#A855F7", "Hives & Speed Clear",
            15.5, 9.5, 24.0, "mid", "Médio Investimento", 2.2, 5, 4, 3,
            "Lightning Arrow Deadeye, Blade of Night Assassin, Herald Invoker",
            "Unstable Breaches, Breach Hives com Ailith, Wombgifts na The Genesis Tree, Breachlord Sac e Vruun dropando Lineage Supports.",
            "Xesht, We That Are One", "Complete mapas perto de Monastery of the Keepers e use Breachstone no Realmgate (+3 pts por kill).",
            [
                ("The Journey Ahead", "Obrigatório", "Selecione +10% Pack Size para escalar densidade em Unstable Breaches e Hives."),
                ("Eons of Escalation", "Obrigatório", "+75% Rare Monsters e +10% Rarity nos monstros de Breach."),
            ],
            [
                ("Fase 1 (Início)", "Shape the Chains + Reality Wound", "+15% Pack Size (ou +30% Rare Effectiveness) e +10s antes do Breach colapsar."),
                ("Fase 2 (Core)", "Breeding Program + Growing Wealth", "+100% chance do Wombgift escolhido (Lavish) e +5 pts na Currency Womb."),
                ("Fase 3 (Endgame)", "Frantic Invasion + Study the Chains", "+100% chance de Vruun e +50% chance de Vruun dropar Lineage Supports."),
                ("Fase 4 (Max)", "Swelling Hives + Reactive Hiveseeding", "+1 wave nos Breach Hives e 10% chance de adicionar Hive em mapa vizinho."),
            ],
            "Breach Precursor Tablet (Raro 4-mods)",
            ["+X% increased Quantity of Items found", "Maps contain an additional Breach"],
            ["+X% increased Breach Monster Density", "+X% increased Breach Splinters dropped"],
            ["Savannah", "Sandspit", "Rustbowl", "Steppe"],
            "Liquid Emotions de Pack Size / Rare Monsters",
            [
                ("Xesht's Reliquary Key", "Xesht's Reliquary Key", "Reliquary Key", "~7.5 Div", "Vender na hora", "Xesht / Breach endgame"),
                ("Breachlord Sac", "Breachlord Sac", "Fragment", "~5.9 Div", "Vender na hora", "Breach Hives / Vruun"),
                ("Refined Necrotic Catalyst", "Refined Necrotic Catalyst", "Catalyst", "~1.17 Div", "Vender na hora", "Unstable Breaches & Genesis Tree"),
            ],
            [
                ("Escolha mapas abertos (Savannah/Sandspit)", "Nunca desperdice Breach Tablet em corredores."),
                ("Equipe 2 Breach + 1 Delirium no Map Device", "Use Waystone 6 mods para escalar Moment of Risk."),
                ("Estabilize Unstable Breaches e derreta Vruun", "Entregue a cabeça de Vruun na Genesis Tree (Flesh Flower)."),
                ("Cultive Lavish Wombgifts na Genesis Tree", "Liquide Breachlord Sacs e Refined Catalysts na Exchange."),
            ],
            [
                "Shape the Chains + Reality Wound + Breeding Program + Frantic Invasion alocados",
                "Mapas de layout aberto selecionados",
                "Waystone 6 mods liberando 3 Tablets + bônus de Moment of Risk",
                "Growing Wealth + Diverse Control ativos na The Genesis Tree",
            ],
            1.3, 0.9, 11.2, 3.3,
        ),
        _make_fallback_mechanic(
            "delirium", "Delirium", "Withered Willow, Liquid Emotions & Simulacrum", "🌫️", "#94A3B8", "Simulacrum & Emotions",
            16.5, 10.0, 26.0, "high", "Endgame Juiced", 3.0, 5, 4, 5,
            "Spark Stormweaver, Blade of Night Assassin, Minion Infernalist",
            "Simulacrum (~9.9 Div), Concentrated Liquid Isolation (~5.2 Div) e Potent Liquid Ferocity (~2.5 Div) em Uniques na névoa.",
            "Simulacrum (Kosis & Omniphobia)", "Complete mapas perto de Withered Willow e vença o Simulacrum no Realmgate (+3 pts por kill).",
            [
                ("The Journey Ahead + Eons of Escalation", "Obrigatório", "+10% Pack Size e +75% Rare Monsters para encher Reward Tiers rápido."),
                ("Divine Power + Matriarch's Power", "Obrigatório", "Tablets Raros (4 mods) e +5% efeito por Tablet no mapa."),
            ],
            [
                ("Fase 1 (Início)", "Recurring Nightmares + The mirrors... the mirrors!", "+30% Deliriousness (ou +4 mapas de névoa) e +50% Fracturing Mirrors."),
                ("Fase 2 (Core)", "I know your childhood fears... + You can't scare me anymore!", "+25% Liquid Emotions (20% Ancient) e Uniques dropam Potent Liquid Emotions!"),
                ("Fase 3 (Endgame)", "You can't just wake up from this one. + Come on! Face me!", "Névoa 30% mais lenta, Shards no Simulacrum e Uniques pausam Mirror por 10s."),
                ("Fase 4 (Max)", "Is this about me... or you? + Are you sure you want to do that?", "Splinters em Lv 75+, 10% Megalomaniac 3-Notable e 20% multi-seleção no Simulacrum."),
            ],
            "Delirium Precursor Tablet (Raro 4-mods)",
            ["+X% increased Simulacrum Splinter stack size", "Maps contain a Delirium Mirror"],
            ["+X% increased Liquid Emotions dropped", "Delirium Fog dissipates slower"],
            ["Savannah", "Steppe", "Creek", "Sandspit"],
            "Sem anoint para Mirror; Liquid Emotions para Delirious estático",
            [
                ("Simulacrum", "Simulacrum", "Boss Key", "~9.9 Div", "Vender na hora", "300x Simulacrum Splinters"),
                ("Concentrated Liquid Isolation", "Concentrated Liquid Isolation", "Delirium", "~5.2 Div", "Vender na hora", "Delirium T15+ / Simulacrum"),
                ("Potent Liquid Ferocity", "Potent Liquid Ferocity", "Delirium", "~2.5 Div", "Vender na hora", "Unique Beasts na névoa (You can't scare me anymore!)"),
            ],
            [
                ("Escolha layouts lineares longos para o Mirror", "Não instile o Waystone se for rodar Mirror of Delirium."),
                ("Pise em todos os Fracturing Mirrors e Shards", "Mate Uniques no caminho para pausar o timer em 10s."),
                ("Foque em Uniques/Beasts na névoa", "Aproveite You can't scare me anymore! para Potent Liquid Ferocity."),
                ("Venda Simulacrum (~9.9 Div) ou rode com Pure Emotions", "Cheque sempre os preços ao vivo antes de reforjar."),
            ],
            [
                "I know your childhood fears... + You can't scare me anymore! + Is this about me... or you?",
                "Waystone SEM instilar ao rodar Mirror of Delirium",
                "Mitigação contra Stun/Freeze ativa",
                "Delirium Tablets Raros no Map Device",
            ],
            1.8, 1.2, 12.6, 3.5,
        ),
        _make_fallback_mechanic(
            "vaal_temple", "Vaal Temple", "Vaal Ruins — Salas Tier 4, Cobra 9×9 & Atziri", "🏛️", "#EAB308", "Árvore 1.0 & Tier 4",
            18.0, 11.0, 29.0, "mid", "Baixo-Médio", 1.1, 4, 5, 4,
            "Blade of Night Assassin, Lightning Arrow Deadeye, Spark Stormweaver",
            "No PoE 2 1.0 ganhou árvore própria de 36 pts com salas Tier 4 (Transcendent Progress), 15% duplicar Temple Currency e Atziri's Vault turbinado!",
            "Xipocado (Architect) & Atziri", "Complete mapas perto das Vaal Ruins e derrote Atziri (+3 pts por kill na árvore do Templo).",
            [
                ("Eons of Domination + Eons of Contamination", "Obrigatório", "Sustain infinito de Waystones T15 nos mapas rápidos de Vaal Beacons."),
                ("Divine Power + Matriarch's Power", "Recomendado", "Tablets Raros com +chance de Crystal extra nos Vaal Beacons."),
            ],
            [
                ("Fase 1 (Início)", "Stolen Authority + Training and Preparation", "+35% Medallions encontrados e +1 Area Level em Atziri's Temple."),
                ("Fase 2 (Core)", "Expanded Designs + Royal Prerogative", "+1 Restricted Room ao matar o Architect e 15% chance de evitar Desestabilização."),
                ("Fase 3 (Endgame)", "Transcendent Progress + Power Relays", "Libera salas até TIER 4 e +10% efeito de Room Temple Modifiers."),
                ("Fase 4 (Max)", "Atziri's Assets + Riches of the Empire", "Recompensa extra no Atziri's Vault e 15% chance de duplicar Temple Currency!"),
            ],
            "Vaal / Temple Precursor Tablet (Raro 4-mods)",
            ["Area contains Vaal Beacons", "+X% increased Quantity of Items"],
            ["Chance to gain an additional Crystal from Vaal Beacons", "+X% increased Waystones found"],
            ["Sandspit", "Creek", "Canyon", "Steppe"],
            "Nenhum nos mapas de recarga (velocidade pura)",
            [
                ("Vaal Catalysing Infuser", "Vaal Catalysing Infuser", "Vaal Craft", "~2.25 Div", "Vender na hora", "Salas T3/T4 do Vaal Temple"),
                ("Architect's Orb", "Architect's Orb", "Vaal Craft", "~1.47 Div", "Vender na hora", "Locus of Corruption T3/T4"),
                ("Vaal Cultivation Orb", "Vaal Cultivation Orb", "Vaal Craft", "~0.93 Div", "Vender na hora", "Atziri's Vault / salas T3/T4"),
            ],
            [
                ("Use o Planejador 9×9 integrado", "No 1.0 priorize peças retas e mantenha 1 casa de folga nas laterais."),
                ("Nunca feche loops ou quadrados 2×2", "Trave Spymasters e pontas com Lock Medallions (Stolen Authority)."),
                ("Evolua salas críticas até Tier 4", "Transcendent Progress + Riches of the Empire multiplicam o lucro."),
                ("Conecte Royal Access na Atziri's Chamber", "Mate Atziri e abra o Vault com Atziri's Assets em Temple Currency."),
            ],
            [
                "Transcendent Progress + Riches of the Empire + Stolen Authority + Atziri's Assets",
                "Zero loops e peças retas no Planejador 9×9",
                "Lock Medallions aplicados nos Spymasters e salas T3/T4",
                "Build pronta para as 2 fases de Atziri",
            ],
            0.6, 0.5, 13.0, 3.5,
        ),
        _make_fallback_mechanic(
            "abyss", "Abyss", "Well of Souls, Gazes, Omens & Vessel of Kulemak", "🕳️", "#22C55E", "Max Juice & Omens",
            22.0, 14.0, 36.0, "high", "Endgame Juiced", 4.2, 5, 4, 4,
            "Spark Archmage, Lightning Arrow Deadeye, Blade of Night Assassin",
            "Rei do Div/h no PoE 2 1.0: Tecrod's Gaze (~24.8 Div), Omen of Light (~17.3 Div), Amanamu's/Ulaman's Gaze (~6.5 Div) e Ancient Jawbone (~5.8 Div).",
            "Vessel of Kulemak", "Complete mapas perto de The Well of Souls e use Kulemak's Invitation (+3 pts por kill).",
            [
                ("Eons of Escalation + Adaptive Biology", "Obrigatório", "+75% Rare Monsters, +1 max Rare Mod e +10% Rarity nos monstros de Abyss."),
                ("Divine Power + Matriarch's Power", "Obrigatório", "Libera Abyss Tablets Raros (4 mods) e escala efeito de Tablets (+5%/Tablet)."),
            ],
            [
                ("Fase 1 (Início)", "Balance of Power + From Below", "Escolha facção (Amanamu para Omens ou Ulaman para Currency) e +1 Pit."),
                ("Fase 2 (Core)", "Lord of the Pit + Dark Depths", "+10% Effectiveness por Pit fechado (até 100%) e +2/+3/+4 Pits extras."),
                ("Fase 3 (Endgame)", "Vile Treasures + Rotting Bones + Unholy Influence", "+50% Omens, +25% Ancient Desecrated Currency e +100% Abyssal/Lichborn Mods."),
                ("Fase 4 (Max)", "Close to the Surface + Abyssal Ire + Endless War", "Mods de Waystone/Tablets aplicam nas Abyssal Depths + Boss Lv 78+ + cadeia Overrun."),
            ],
            "Abyss Precursor Tablet (Raro 4-mods)",
            ["Maps contain an additional Abyss", "+X% increased Quantity of Items"],
            ["+X% increased Abyss Rare Monsters", "+X% chance for Abyssal Depths"],
            ["Savannah", "Sandspit", "Steppe", "Creek"],
            "Liquid Emotions de Rare Monsters / Pack Size",
            [
                ("Tecrod's Gaze", "Tecrod's Gaze", "Abyss", "~24.8 Div", "Vender na hora", "Abyssal Depths / Abyss T15+"),
                ("Omen of Light", "Omen of Light", "Omen", "~17.3 Div", "Vender na hora", "Abyssal Troves (Amanamu + Vile Treasures)"),
                ("Ancient Jawbone", "Ancient Jawbone", "Abyss", "~5.8 Div", "Vender na hora", "Abyssal Troves (Rotting Bones) & Kulemak"),
            ],
            [
                ("Selecione Amanamu + Omens nos Keystones", "Ative Doryani: Disengaged Safeties para Area Lv 80+ grátis."),
                ("Equipe 2–3 Abyss Tablets Raros no Map Device", "Use layouts abertos para os Pits de Dark Depths."),
                ("Entre em todas as Abyssal Depths", "Com Close to the Surface e Abyssal Ire o boss dropa Invitations e Gazes."),
                ("Siga a cadeia Overrun de Endless War", "Liquide Gazes, Omens e Ancient Bones na Exchange."),
            ],
            [
                "Balance of Power + Vile Treasures + Close to the Surface alocados",
                "3 Tablets Raros no Map Device (Waystone 6 mods)",
                "Resistência a Chaos 75%",
                "Masters configurados (Doryani ou Hilda)",
            ],
            2.4, 1.8, 18.2, 3.8,
        ),
        _make_fallback_mechanic(
            "tablets_boss_rush", "Citadels, Fortress & Boss Rush", "Precursor Fortress, Crisis Fragments & Arbiters", "👑", "#F97316", "Boss Rush & Fragmentos",
            14.5, 8.5, 23.0, "mid", "Médio Investimento", 1.5, 3, 5, 4,
            "Blade of Night Assassin, Lightning Arrow Deadeye, Minion Sniper",
            "Os 3 Crisis Fragments (~2.9 Div cada), Fracturing Orbs (~2.9 Div via Healing the Land), Origin Core (~2.1 Div) e Doryani: Head of the Snake revelando Citadels!",
            "Arbiter of Ash & Arbiter of Divinity", "Mate Powerful Map Bosses Lv 79–80+ (6+ mods), Citadels e Arbiters (+3 pts Core Atlas por Arbiter).",
            [
                ("Eons of Domination + Divine Power", "Obrigatório", "Overseer Tablets em Powerful Map Bosses, Tablets Raros (4 mods) e +15% Anomaly Lineage Supports."),
                ("Spires of the Precursors + Healing the Land", "Recomendado", "+33% Tower reveal + 3 Ancient Mods + Fracturing Orbs em Cleansed Areas."),
            ],
            [
                ("Fase 1 (Início)", "Hilda T1: Mighty Prey + Doryani T1: Stitch the Flesh", "25% upgrade para Powerful Map Boss e +1 Revival nos mapas."),
                ("Fase 2 (Core)", "Doryani T2: Improved Calibration + Disengaged Safeties", "+25% MORE effect nos Prefixos/Sufixos do Waystone + mapas sempre Irradiated!"),
                ("Fase 3 (Endgame)", "Doryani T4: Head of the Snake + Jado T2: Unforeseen Threats", "5% de Powerful Map Boss revelar Citadel próxima + 5% revelar Anomaly Map."),
                ("Fase 4 (Max)", "Jado T4: Untold Histories + Hilda T4: Patient Battue", "+35% Lineage Supports (+50% em Pinnacles) e Raros viram Map Bosses extras."),
            ],
            "Overseer Precursor Tablet (Raro 4-mods)",
            ["+X% increased Waystone Drop Chance", "Map Bosses drop increased Quantity"],
            ["Map Bosses drop additional Precursor Tablets", "Map Bosses drop additional Currency"],
            ["Iron Citadel", "Copper Citadel", "Stone Citadel", "Precursor Fortress"],
            "Waystones de 500%+ Waystone Drop Chance reservados para Citadels",
            [
                ("The Arbiter's Reliquary Key", "The Arbiter's Reliquary Key", "Reliquary Key", "~11.1 Div", "Vender na hora", "Arbiter of Ash / Divinity"),
                ("Weathered Crisis Fragment", "Weathered Crisis Fragment", "Boss Fragment", "~2.92 Div", "Vender na hora", "Stone Citadel (Doryani)"),
                ("Fracturing Orb", "Fracturing Orb", "Currency", "~2.86 Div", "Vender na hora", "Cleansed Monsters (Healing the Land)"),
            ],
            [
                ("Ative Doryani: Improved Calibration + Head of the Snake", "Avance longe do centro do Atlas limpando Towers."),
                ("Faça Boss Rush nos mapas de caminho", "Cada Powerful Map Boss pode revelar uma Citadel próxima (5%)."),
                ("Nas Citadels, use 500%+ Waystone Chance + 3 Overseer", "Drope 2 a 4 Crisis Fragments de uma só vez."),
                ("Liquide Crisis Fragments e Fracturing Orbs na Exchange", "Ou use Origin Core na Origin Tower (Arbiter of Divinity)."),
            ],
            [
                "Eons of Domination + Divine Power + Spires of the Precursors + Healing the Land",
                "Waystones de 500%+ Waystone Drop Chance reservados para Citadels",
                "Masters: Doryani (Improved Calibration + Head of the Snake)",
                "3 Overseer Tablets prontos para cada Citadel",
            ],
            0.9, 0.6, 9.2, 2.8,
        ),
        _make_fallback_mechanic(
            "trials", "Trials (Sekhemas & Chaos)", "Zero Atlas Setup! Theses (~75–84 Div), Zarokh Key & Soul Cores", "⚖️", "#EC4899", "Zero Atlas & Mega Jackpots",
            16.0, 9.0, 30.0, "low", "Baixo Investimento", 1.2, 4, 5, 4,
            "Spark Stormweaver (alta Honour Res), Minion Infernalist, Blade of Night Assassin",
            "Zero dependência do Atlas 1.0! Guatelitzi's Thesis (~84 Div), Jiquani's Thesis (~75 Div), Zarokh Key (~49 Div) e Soul Cores líquidos.",
            "Zarokh, the Temporal / Trialmaster", "Use Djinn Barya (4 Floors) na Trial of the Sekhemas ou Inscribed Ultimatum (10 Rooms) no Trial of Chaos.",
            [
                ("Não utiliza árvore do Atlas 1.0!", "Obrigatório", "Trials escalam fora do Atlas — mantenha sua Core Tree focada em outra mecânica."),
                ("Desert Adept (Opcional)", "Recomendado", "Nó da Core Tree 1.0 caso queira farmar suas próprias chaves em mapas de Deserto."),
            ],
            [
                ("Fase 1 (Início)", "Relics: 75% Honour Resistance", "Trave 75% Honour Resistance no Altar antes de rodar 4 andares."),
                ("Fase 2 (Core)", "Relics: Merchant Choices + Movement Speed", "Garante Hare Foot (+40% Move Speed) e +50% Damage quase toda run."),
                ("Fase 3 (Endgame)", "Relics: +% Quantity of Relics + Desperate Alliance", "Multiplica Unique Relics e Zarokh's Reliquary Key (~49 Div!)."),
                ("Fase 4 (Max)", "Chaos 10 Rooms + 3 Fates → Trialmaster", "Farma Theses, Soul Cores de alto valor e Trialmaster's Reliquary Key (~12.6 Div)."),
            ],
            "Sem Tablet (Djinn Barya / Inscribed Ultimatum)",
            ["75% Honour Resistance (Relics)", "+X% increased Quantity of Relics dropped"],
            ["Merchant has additional Choices", "+X% Movement Speed"],
            ["Trial of the Sekhemas (4 Floors)", "Trial of Chaos (10 Rooms)"],
            "Não utiliza Waystone (Djinn Barya ou Ultimatum Lv 75–80)",
            [
                ("Guatelitzi's Thesis", "Guatelitzi's Thesis", "Soul Core / Thesis", "~84 Div", "Vender na hora", "Trial of Chaos endgame"),
                ("Zarokh's Reliquary Key: Against the Darkness", "Zarokh's Reliquary Key: Against the Darkness", "Reliquary Key", "~49 Div", "Vender na hora", "Zarokh (4º andar Sekhemas)"),
                ("Jiquani's Soul Core of Severing", "Jiquani's Soul Core of Severing", "Soul Core", "~10.5 Div", "Vender na hora", "Trial of Chaos (salas 4/7/10)"),
            ],
            [
                ("Escolha Sekhemas (Zarokh) ou Chaos (10 Salas)", "Zero custo de Atlas ou Precursor Tablets."),
                ("Trave 75% Honour Resistance no Altar de Sekhemas", "Compre Boons Hare Foot +50% Damage nos andares 1–2."),
                ("No Chaos, limpe salas 4, 7 e 10 sem morrer", "Junte os 3 Fates para abrir o Trialmaster."),
                ("Venda Theses, Soul Cores e Keys na Exchange", "Vender Carries de 4ª Ascendancy dobra seu Div/h!"),
            ],
            [
                "75% Honour Resistance cravado no Altar de Sekhemas",
                "Estoque de Djinn Barya (4 Floors) ou Ultimatum (10 Rooms)",
                "Filtro destacando Theses, Soul Cores e Reliquary Keys",
                "Evitar Afflictions de 'Lose Energy Shield' / '-25% Move Speed'",
            ],
            0.0, 1.2, 19.2, 6.5,
        ),
        _make_fallback_mechanic(
            "expedition", "Expedition", "Grand Expeditions, Verisium Remnants & Perfect Flux (~27 Div)", "💣", "#06B6D4", "Low Budget & Flux Jackpot",
            13.5, 8.0, 22.0, "low", "Baixo Investimento", 0.9, 4, 4, 4,
            "Grenade Mercenary, Poison/Chaos, Spark Stormweaver, Minion Infernalist",
            "Baixíssimo risco e altíssima consistência no PoE 2 1.0: árvore de 24 pts com Grand Expeditions (+1 Lv), Liquid Verisium no Farrow e Perfect Flux (~27.5 Div)!",
            "Olroth, Origin of the Fall", "Derrote Expedition Bosses em Logbooks e Grand Expeditions para completar os 24 pontos da árvore.",
            [
                ("The Journey Ahead", "Obrigatório", "Selecione +10% Pack Size / +15% Rarity na Core Tree 1.0."),
                ("Eons of Escalation + Divine Power", "Obrigatório", "Libera Expedition Tablets Raros (4 mods) e +10% Rarity nos monstros de Expedition."),
            ],
            [
                ("Fase 1 (Início)", "Steady Development + Strategic Advantage", "+1 Explosive/Verisium Remnant e explosivos mais rápidos (ou -20% Life em Runics)."),
                ("Fase 2 (Core)", "Sown Seeds + The Quest Continues", "+50% chance de Logbooks por Runic Mod e Grand Expeditions com +1 Area Level."),
                ("Fase 3 (Endgame)", "Double or Nothing + Calculated Investment", "Empilha Runic Modifiers extras e +1% Item Quantity por Runic Modifier!"),
                ("Fase 4 (Max)", "Feeling Lucky? + Gaining Traction + Face the Past", "Farrow vende Liquid Verisium, +50% Rarity/Remnant e Tomb of the Fallen Knight."),
            ],
            "Expedition Precursor Tablet (Raro 4-mods)",
            ["Increased Runic Monster Markers", "+X% increased Logbooks dropped"],
            ["Increased Effect of Remnants", "Increased Verisium / Artifacts dropped"],
            ["Savannah", "Sandspit", "Steppe", "Ocean / Island (Cultivate the Sea)"],
            "Opcional — lucra muito sem gastar Liquid Emotions caras",
            [
                ("Perfect Flux", "Perfect Flux", "Expedition", "~27.5 Div", "Vender na hora", "Grand Expeditions / Verisium Remnants"),
                ("Olroth's Reliquary Key", "Olroth's Reliquary Key", "Reliquary Key", "~2.53 Div", "Vender na hora", "Olroth (Logbooks Knights of the Sun)"),
                ("Expedition Logbook", "Expedition Logbook", "Logbook", "~0.07 Div", "Usar no Farm", "Runic Monsters (Sown Seeds)"),
            ],
            [
                ("Leia os Remnants amarelos antes de explodir", "NUNCA exploda imunidade ao seu tipo de dano."),
                ("Detone Quantity e Verisium Remnants PRIMEIRO", "Double or Nothing + Gaining Traction escalam todos os seguintes."),
                ("Compre Liquid Verisium no Farrow (Feeling Lucky?)", "Rerole Remnants ruins em Grand Expeditions."),
                ("Rode Logbooks craftados no Dannig", "Venda Perfect Flux, Olroth's Key e moedas de Tujen na Exchange."),
            ],
            [
                "Sown Seeds + The Quest Continues + Double or Nothing + Calculated Investment + Feeling Lucky?",
                "3 Expedition Tablets Raros no Map Device",
                "Checar Remnants amarelos de imunidade antes de detonar",
                "Logbooks craftados com Alchemy/Exalt antes de abrir no Dannig",
            ],
            0.5, 0.4, 9.5, 3.8,
        ),
    ]
    return {m["id"]: m for m in items}


_FALLBACK_MECHANICS: Dict[str, dict] = _build_fallback_mechanics()


def _split_step_text(text: str, idx: int) -> Tuple[str, str]:
    """Derive a concise `title_pt` and full `detail_pt` from a plain step string."""
    clean = text.strip()
    # Strip optional leading numbering like "1. " or "Passo 1: "
    clean_no_num = re.sub(r"^(?:passo\s*)?\d+\s*[.):\-–—]\s*", "", clean, flags=re.IGNORECASE).strip() or clean
    for sep in (" — ", ": ", " - "):
        if sep in clean_no_num:
            head, tail = clean_no_num.split(sep, 1)
            if 4 <= len(head.strip()) <= 72 and len(tail.strip()) >= 8:
                return head.strip(), clean_no_num
    # Otherwise take first phrase up to ~56 chars on word boundary
    words = clean_no_num.split()
    title_words: List[str] = []
    total = 0
    for w in words:
        if total + len(w) + 1 > 54 and title_words:
            break
        title_words.append(w)
        total += len(w) + 1
    title = " ".join(title_words).rstrip(",.;:")
    if len(title) < len(clean_no_num):
        title = title + "…"
    return title or f"Passo {idx}", clean_no_num


def _normalize_action_pt(raw_action: str) -> str:
    act = (raw_action or "").strip()
    if act in VALID_ACTIONS_PT:
        return act
    low = act.lower()
    if low.startswith("vend") or "venda imediatamente" in low or "vender na hora" in low or "liquidez" in low:
        return "Vender na hora"
    if low.startswith("use ") or low.startswith("usar") or "use no farm" in low or "rode " in low:
        return "Usar no Farm"
    if "guard" in low or "craft" in low or "segure" in low or "price check" in low or "verifique" in low:
        return "Guardar/Craftar"
    if "vend" in low:
        return "Vender na hora"
    return "Vender na hora"


def _sanitize_mechanic(raw: dict, fallback: dict, canonical_id: Optional[str] = None) -> dict:
    """Validate and normalize a mechanic object to guarantee full Section 2.2/2.3 compliance."""
    m = copy.deepcopy(fallback)
    if not isinstance(raw, dict):
        return m

    mech_id = canonical_id or str(raw.get("id") or fallback["id"])
    m["id"] = mech_id

    for str_key in (
        "name",
        "subtitle",
        "icon",
        "accent_color",
        "category_tag",
        "budget_label",
        "why_profitable_pt",
    ):
        val = raw.get(str_key)
        if isinstance(val, str) and val.strip():
            m[str_key] = val.strip()

    bt = str(raw.get("budget_tier") or m["budget_tier"]).strip().lower()
    m["budget_tier"] = bt if bt in VALID_BUDGET_TIERS else fallback["budget_tier"]

    for num_key in (
        "base_div_per_hour",
        "div_per_hour_min",
        "div_per_hour_max",
        "investment_per_10_maps_div",
    ):
        try:
            v = float(raw[num_key])
            if math.isfinite(v) and v >= 0:
                m[num_key] = round(v, 2)
        except (KeyError, TypeError, ValueError):
            pass

    # Build profile
    bp = raw.get("build_profile")
    if isinstance(bp, dict):
        for rk in ("clear_rating", "boss_rating", "tank_rating"):
            try:
                m["build_profile"][rk] = int(_clamp(int(bp[rk]), 1, 5))
            except (KeyError, TypeError, ValueError):
                pass
        if isinstance(bp.get("ideal_builds_pt"), str) and bp["ideal_builds_pt"].strip():
            m["build_profile"]["ideal_builds_pt"] = bp["ideal_builds_pt"].strip()

    # Unlock bosses (accepts both canonical {stage, boss_name, how_to_find, tip_pt} and {points, requirement_pt})
    ub = raw.get("unlock_bosses")
    if isinstance(ub, list) and len(ub) >= 1:
        cleaned_ub = []
        fb_ub = fallback.get("unlock_bosses") or []
        for idx, entry in enumerate(ub):
            if not isinstance(entry, dict):
                continue
            fb_row = fb_ub[min(idx, len(fb_ub) - 1)] if fb_ub else {}
            stage = str(entry.get("stage") or entry.get("points") or fb_row.get("stage") or f"Etapa {idx + 1}").strip()
            req_text = str(entry.get("requirement_pt") or "").strip()
            how_to_find = str(entry.get("how_to_find") or req_text or fb_row.get("how_to_find") or "-").strip()
            boss_name = str(entry.get("boss_name") or "").strip()
            if not boss_name:
                boss_name = str(fb_row.get("boss_name") or f"{m['name']} — Desbloqueio {stage}")
            tip_pt = str(entry.get("tip_pt") or "").strip()
            if not tip_pt:
                tip_pt = str(fb_row.get("tip_pt") or "Complete esta etapa para destravar mais 2 pontos na árvore da mecânica.")
            cleaned_ub.append({
                "stage": stage,
                "boss_name": boss_name,
                "how_to_find": how_to_find,
                "tip_pt": tip_pt,
            })
        if cleaned_ub:
            m["unlock_bosses"] = cleaned_ub

    # Atlas main tree (accepts node_name or name)
    amt = raw.get("atlas_main_tree")
    if isinstance(amt, list) and len(amt) >= 1:
        cleaned = []
        for idx, entry in enumerate(amt):
            if not isinstance(entry, dict):
                continue
            node_name = str(entry.get("node_name") or entry.get("name") or "").strip()
            if not node_name:
                continue
            effect_pt = str(entry.get("effect_pt") or "-").strip()
            raw_prio = str(entry.get("priority") or "").strip()
            if raw_prio in VALID_PRIORITIES:
                prio = raw_prio
            elif "obrigat" in raw_prio.lower() or "obrigat" in effect_pt.lower() or idx < 2:
                prio = "Obrigatório"
            else:
                prio = "Recomendado"
            cleaned.append({
                "node_name": node_name,
                "priority": prio,
                "effect_pt": effect_pt,
            })
        if cleaned:
            m["atlas_main_tree"] = cleaned

    # Atlas mechanic tree (accepts points_tier/node_name or points/notables)
    amc = raw.get("atlas_mechanic_tree")
    if isinstance(amc, list) and len(amc) >= 1:
        tiers = ("Fase 1 (Início)", "Fase 2 (Core)", "Fase 3 (Endgame)", "Fase 4 (Max)")
        cleaned = []
        for idx, entry in enumerate(amc):
            if not isinstance(entry, dict):
                continue
            pt = str(entry.get("points_tier") or entry.get("points") or "").strip()
            if pt not in VALID_POINTS_TIERS:
                pt = tiers[min(idx, len(tiers) - 1)]
            node_name = str(entry.get("node_name") or "").strip()
            if not node_name:
                notables = entry.get("notables")
                if isinstance(notables, list) and notables:
                    node_name = " + ".join(str(x).strip() for x in notables if str(x).strip())
                elif isinstance(notables, str) and notables.strip():
                    node_name = notables.strip()
            cleaned.append({
                "points_tier": pt,
                "node_name": node_name or "Mechanic Node",
                "effect_pt": str(entry.get("effect_pt") or "-").strip(),
            })
        if cleaned:
            m["atlas_mechanic_tree"] = cleaned

    # Tablets guide (accepts avoid_mods or mods_to_avoid)
    tg = raw.get("tablets_guide")
    if isinstance(tg, dict):
        for k in ("tablet_type", "quantity_needed", "buying_tip_pt"):
            if isinstance(tg.get(k), str) and tg[k].strip():
                m["tablets_guide"][k] = tg[k].strip()
        for target_k, src_keys in (
            ("prefix_mods", ("prefix_mods",)),
            ("suffix_mods", ("suffix_mods",)),
            ("avoid_mods", ("avoid_mods", "mods_to_avoid")),
        ):
            for sk in src_keys:
                val = tg.get(sk)
                if isinstance(val, list) and val:
                    m["tablets_guide"][target_k] = [str(x).strip() for x in val if str(x).strip()]
                    break

    # Tower setup
    ts = raw.get("tower_setup")
    if isinstance(ts, dict):
        for k in ("overlap_target", "pro_tip_pt"):
            if isinstance(ts.get(k), str) and ts[k].strip():
                m["tower_setup"][k] = ts[k].strip()
        for lk in ("ideal_biomes", "positioning_steps_pt"):
            if isinstance(ts.get(lk), list) and ts[lk]:
                m["tower_setup"][lk] = [str(x).strip() for x in ts[lk] if str(x).strip()]

    # Waystone T15/T16 (accepts distilled_anoint or best_anoint; deadly_mods or deadly_mods_avoid)
    ws = raw.get("waystone_t15_t16")
    if isinstance(ws, dict):
        if isinstance(ws.get("recommended_tier"), str) and ws["recommended_tier"].strip():
            m["waystone_t15_t16"]["recommended_tier"] = ws["recommended_tier"].strip()
        for sk in ("distilled_anoint", "best_anoint"):
            if isinstance(ws.get(sk), str) and ws[sk].strip():
                m["waystone_t15_t16"]["distilled_anoint"] = ws[sk].strip()
                break
        for target_k, src_keys in (
            ("craft_steps_pt", ("craft_steps_pt",)),
            ("good_mods", ("good_mods",)),
            ("deadly_mods", ("deadly_mods", "deadly_mods_avoid")),
        ):
            for sk in src_keys:
                val = ws.get(sk)
                if isinstance(val, list) and val:
                    m["waystone_t15_t16"][target_k] = [str(x).strip() for x in val if str(x).strip()]
                    break

    # Valuable drops (accepts item_name or poe_ninja_name; estimated_price_text or baseline_price_text)
    vd = raw.get("valuable_drops")
    if isinstance(vd, list) and len(vd) >= 1:
        cleaned = []
        for entry in vd:
            if not isinstance(entry, dict):
                continue
            iname = str(entry.get("item_name") or entry.get("poe_ninja_name") or "").strip()
            if not iname:
                continue
            raw_act = str(entry.get("action_pt") or "Vender na hora").strip()
            act = _normalize_action_pt(raw_act)
            price_txt = str(
                entry.get("estimated_price_text")
                or entry.get("baseline_price_text")
                or ""
            ).strip() or "~0.5 Div"
            drop_obj = {
                "item_name": iname,
                "poe_ninja_name": str(entry.get("poe_ninja_name") or iname).strip(),
                "category": str(entry.get("category") or "Drop").strip(),
                "estimated_price_text": price_txt,
                "live_chaos": None,
                "live_divine": None,
                "action_pt": act,
                "drop_source_pt": str(entry.get("drop_source_pt") or "-").strip(),
            }
            cleaned.append(drop_obj)
        if cleaned:
            m["valuable_drops"] = cleaned

    # Step by step strategy (accepts structured objects OR plain strings)
    steps = raw.get("step_by_step_strategy")
    if isinstance(steps, list) and len(steps) >= 4:
        cleaned = []
        for idx, entry in enumerate(steps, start=1):
            if isinstance(entry, dict):
                cleaned.append({
                    "step": idx,
                    "title_pt": str(entry.get("title_pt") or f"Passo {idx}").strip(),
                    "detail_pt": str(entry.get("detail_pt") or "-").strip(),
                })
            elif isinstance(entry, str) and entry.strip():
                title_pt, detail_pt = _split_step_text(entry, idx)
                cleaned.append({
                    "step": idx,
                    "title_pt": title_pt,
                    "detail_pt": detail_pt,
                })
        if len(cleaned) >= 4:
            m["step_by_step_strategy"] = cleaned

    # Quick checklist (accepts structured {id, label_pt} OR plain strings)
    qc = raw.get("quick_checklist")
    if isinstance(qc, list) and len(qc) >= 1:
        cleaned = []
        seen_ids = set()
        for idx, entry in enumerate(qc, start=1):
            if isinstance(entry, dict):
                cid = str(entry.get("id") or f"{mech_id}_{idx}").strip()
                label = str(entry.get("label_pt") or "").strip()
            elif isinstance(entry, str) and entry.strip():
                cid = f"{mech_id}_{idx}"
                label = entry.strip()
            else:
                continue
            if cid in seen_ids:
                cid = f"{mech_id}_{idx}"
            seen_ids.add(cid)
            if label:
                cleaned.append({"id": cid, "label_pt": label})
        if cleaned:
            m["quick_checklist"] = cleaned

    # Calc defaults
    cd = raw.get("calc_defaults")
    if isinstance(cd, dict):
        for k, cast in (
            ("maps_count", int),
            ("tablet_cost_div", float),
            ("waystone_cost_div", float),
            ("expected_gross_div", float),
            ("avg_minutes_per_map", float),
        ):
            try:
                val = cast(cd[k])
                if val >= 0:
                    m["calc_defaults"][k] = round(val, 2) if cast is float else max(1, val)
            except (KeyError, TypeError, ValueError):
                pass

    # Strict temple widget flag rule
    m["has_temple_widget"] = (mech_id == "vaal_temple")
    m["live_div_per_hour"] = round(float(m["base_div_per_hour"]), 1)
    return m


class MechanicsRepository:
    """Loads, caches, auto-reloads `research_meta.json`, and overlays live economy prices."""

    def __init__(self, meta_path: Optional[Union[Path, str]] = None) -> None:
        self._meta_path = Path(meta_path) if meta_path is not None else get_research_meta_path()
        self._lock = threading.RLock()
        self._file_sig: Optional[Tuple[int, int]] = None
        self._base_mechanics: Dict[str, dict] = copy.deepcopy(_FALLBACK_MECHANICS)
        self._reload_if_changed()

    def _reload_if_changed(self) -> None:
        with self._lock:
            if not self._meta_path.exists():
                if self._file_sig is not None:
                    self._file_sig = None
                    self._base_mechanics = copy.deepcopy(_FALLBACK_MECHANICS)
                return

            try:
                st = self._meta_path.stat()
                sig = (st.st_mtime_ns, st.st_size)
                if sig == self._file_sig:
                    return
                raw = json.loads(self._meta_path.read_text(encoding="utf-8"))
            except Exception:
                return

            raw_list = raw.get("mechanics") if isinstance(raw, dict) else (raw if isinstance(raw, list) else None)
            if not isinstance(raw_list, list):
                return

            by_id: Dict[str, dict] = {}
            for entry in raw_list:
                if not isinstance(entry, dict):
                    continue
                raw_id = str(entry.get("id") or "").strip().lower()
                canonical_id = MECHANIC_ID_ALIASES.get(raw_id, raw_id)
                if canonical_id in _FALLBACK_MECHANICS:
                    by_id[canonical_id] = _sanitize_mechanic(
                        entry,
                        _FALLBACK_MECHANICS[canonical_id],
                        canonical_id=canonical_id,
                    )

            # Ensure all 8 canonical mechanics exist
            merged: Dict[str, dict] = {}
            for mid in CANONICAL_MECHANIC_IDS:
                merged[mid] = by_id.get(mid, copy.deepcopy(_FALLBACK_MECHANICS[mid]))

            self._base_mechanics = merged
            self._file_sig = sig

    def _enrich_one(self, base_mech: dict, snapshot: dict) -> dict:
        m = copy.deepcopy(base_mech)
        div_to_chaos = float(snapshot.get("divine_to_chaos") or economy_live.DEFAULT_DIVINE_TO_CHAOS)
        div_to_ex = float(snapshot.get("divine_to_exalted") or economy_live.DEFAULT_DIVINE_TO_EXALTED)

        ratios: List[float] = []
        for drop in m.get("valuable_drops") or []:
            baseline_div = _parse_baseline_div(
                drop.get("estimated_price_text", ""),
                div_to_chaos,
                div_to_ex,
            )
            lookup_key = drop.get("poe_ninja_name") or drop.get("item_name")
            live_chaos, live_divine = economy_live.lookup_price(lookup_key)
            if live_chaos is None and drop.get("item_name") and drop.get("item_name") != lookup_key:
                live_chaos, live_divine = economy_live.lookup_price(drop.get("item_name"))

            if live_chaos is not None and live_divine is not None:
                drop["live_chaos"] = round(float(live_chaos), 2)
                drop["live_divine"] = round(float(live_divine), 2)
                drop["estimated_price_text"] = _format_live_price(drop["live_chaos"], drop["live_divine"])
                if baseline_div and baseline_div > 0 and drop["live_divine"] > 0:
                    ratio = _clamp(drop["live_divine"] / baseline_div, 0.35, 3.0)
                    ratios.append(ratio)
            else:
                drop["live_chaos"] = None
                drop["live_divine"] = None

        if ratios:
            # Geometric mean is robust against single-drop volatility
            log_avg = sum(math.log(r) for r in ratios) / len(ratios)
            multiplier = _clamp(math.exp(log_avg), MULTIPLIER_MIN, MULTIPLIER_MAX)
        else:
            multiplier = 1.0

        base_dph = float(m["base_div_per_hour"])
        m["live_div_per_hour"] = round(base_dph * multiplier, 1)

        base_gross = float(m["calc_defaults"]["expected_gross_div"])
        m["calc_defaults"]["expected_gross_div"] = round(base_gross * multiplier, 2)
        m["has_temple_widget"] = (m["id"] == "vaal_temple")
        return m

    def get_all_ranked(self, snapshot: Optional[dict] = None) -> List[dict]:
        """Return all 8 canonical mechanics enriched with live prices, sorted DESC by `live_div_per_hour`."""
        self._reload_if_changed()
        snap = snapshot if snapshot is not None else economy_live.get_snapshot()
        with self._lock:
            base_copy = [self._base_mechanics[mid] for mid in CANONICAL_MECHANIC_IDS]

        enriched = [self._enrich_one(m, snap) for m in base_copy]
        enriched.sort(key=lambda m: (-float(m["live_div_per_hour"]), -float(m["base_div_per_hour"]), m["id"]))
        return enriched

    def get_by_id(self, mech_id: str, snapshot: Optional[dict] = None) -> Optional[dict]:
        """Return a single enriched mechanic object by canonical ID, or `None` if invalid."""
        if mech_id not in CANONICAL_MECHANIC_IDS:
            return None
        self._reload_if_changed()
        snap = snapshot if snapshot is not None else economy_live.get_snapshot()
        with self._lock:
            base = self._base_mechanics.get(mech_id)
        if base is None:
            return None
        return self._enrich_one(base, snap)


_peer_mod = (
    sys.modules.get("mechanics_data")
    if __name__ == "poe2_farm_hub.mechanics_data"
    else sys.modules.get("poe2_farm_hub.mechanics_data")
)
if _peer_mod is not None and hasattr(_peer_mod, "_DEFAULT_REPO"):
    _DEFAULT_REPO = _peer_mod._DEFAULT_REPO
else:
    _DEFAULT_REPO = MechanicsRepository()


def get_all_mechanics_ranked(snapshot: Optional[dict] = None) -> List[dict]:
    return _DEFAULT_REPO.get_all_ranked(snapshot=snapshot)


def get_mechanic(mech_id: str, snapshot: Optional[dict] = None) -> Optional[dict]:
    return _DEFAULT_REPO.get_by_id(mech_id, snapshot=snapshot)


if __name__ == "poe2_farm_hub.mechanics_data":
    if "mechanics_data" in sys.modules:
        sys.modules[__name__] = sys.modules["mechanics_data"]
    else:
        sys.modules["mechanics_data"] = sys.modules[__name__]
