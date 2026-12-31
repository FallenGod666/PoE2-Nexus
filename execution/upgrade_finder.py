from datetime import datetime, timezone
import glob
import json
import os
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET

import requests

try:
    from pob_engine import find_pob2_install_dir
    from poe2_trade_price import (
        TRADE2_BASE,
        USER_AGENT,
        Trade2RateLimitError,
        _update_rate_limit_from_headers,
        format_rate_limit_wait,
        get_trade2_quota_status,
        get_trade2_rate_limit_remaining,
        register_trade2_rate_limit_ban,
        wait_for_trade2_pacing,
    )
except ImportError:
    from execution.pob_engine import find_pob2_install_dir
    from execution.poe2_trade_price import (
        TRADE2_BASE,
        USER_AGENT,
        Trade2RateLimitError,
        _update_rate_limit_from_headers,
        format_rate_limit_wait,
        get_trade2_quota_status,
        get_trade2_rate_limit_remaining,
        register_trade2_rate_limit_ban,
        wait_for_trade2_pacing,
    )


# Slots suportados no Upgrade Finder (inclui Weapon Set 1 e Weapon Set 2!)
UPGRADE_SLOTS = [
    ("Helmet", "armour.helmet", "Helmets", "Vermeil Circlet"),
    ("Body Armour", "armour.chest", "Body Armours", "Waxed Jacket"),
    ("Gloves", "armour.gloves", "Gloves", "Gauze Wraps"),
    ("Boots", "armour.boots", "Boots", "Laced Boots"),
    ("Amulet", "accessory.amulet", "Amulets", "Amber Amulet"),
    ("Ring 1", "accessory.ring", "Rings", "Iron Ring"),
    ("Ring 2", "accessory.ring", "Rings", "Iron Ring"),
    ("Belt", "accessory.belt", "Belts", "Rawhide Belt"),
    ("Weapon 1", "weapon", "Bows", "Shortbow"),
    ("Weapon 2", "weapon", "Daggers", "Glass Shank"),
    ("Weapon 1 (Set 2)", "weapon", "Daggers", "Glass Shank"),
    ("Weapon 2 (Set 2)", "weapon", "Daggers", "Glass Shank"),
]

SLOT_MAP = {s[0]: {"category": s[1], "item_class": s[2], "probe_base": s[3]} for s in UPGRADE_SLOTS}
WEAPON_SLOT_KEYS = ("Weapon 1", "Weapon 2", "Weapon 1 (Set 2)", "Weapon 2 (Set 2)")
SLOT_KEY_TO_POB_SLOT = {
    "Weapon 1 (Set 2)": "Weapon 1 Swap",
    "Weapon 2 (Set 2)": "Weapon 2 Swap",
}


def resolve_pob_slot_name(slot_key):
    """Mapeia o rótulo do slot na UI (ex: 'Weapon 1 (Set 2)') para o nome interno do PoB2 ('Weapon 1 Swap')."""
    return SLOT_KEY_TO_POB_SLOT.get(slot_key, slot_key)


def is_weapon_set2_slot(slot_key):
    return slot_key in ("Weapon 1 (Set 2)", "Weapon 2 (Set 2)")


def is_jewel_slot(slot_key):
    """Retorna True se o slot for um Jewel Socket da árvore (ex: 'Jewel #1', 'Jewel #2', 'Socket #1', 'Jewel 42747')."""
    s = (slot_key or "").strip().lower()
    return s == "jewel" or s.startswith("jewel ") or s.startswith("jewel #") or s.startswith("socket #")


# Tipos selecionáveis de Joia da árvore (para filtrar BaseType exato na Trade2 API)
JEWEL_TYPE_OPTIONS = [
    ("Todas as Joias", ""),
    ("Emerald (Dex / Atk / Crit)", "Emerald"),
    ("Ruby (Str / Armour / Melee)", "Ruby"),
    ("Sapphire (Int / ES / Spell)", "Sapphire"),
    ("Diamond (Únicos)", "Diamond"),
    ("Time-Lost Emerald", "Time-Lost Emerald"),
    ("Time-Lost Ruby", "Time-Lost Ruby"),
    ("Time-Lost Sapphire", "Time-Lost Sapphire"),
    ("Time-Lost Diamond", "Time-Lost Diamond"),
]
JEWEL_TYPE_BY_LABEL = {lbl: val for lbl, val in JEWEL_TYPE_OPTIONS}

# Categorias selecionáveis para Weapon 1 / Weapon 2 (também detectadas automaticamente da build!)
WEAPON_CATEGORY_OPTIONS = [
    ("Auto (da build)", ""),
    ("Daggers (Adagas)", "weapon.dagger"),
    ("Bows (Arcos)", "weapon.bow"),
    ("Crossbows (Bestas)", "weapon.crossbow"),
    ("Wands (Varinhas)", "weapon.wand"),
    ("Sceptres (Cetros)", "weapon.sceptre"),
    ("Quarterstaves", "weapon.warstaff"),
    ("Staves (Cajados)", "weapon.staff"),
    ("One Hand Maces", "weapon.onemace"),
    ("Two Hand Maces", "weapon.twomace"),
    ("One Hand Swords", "weapon.onesword"),
    ("Two Hand Swords", "weapon.twosword"),
    ("One Hand Axes", "weapon.oneaxe"),
    ("Two Hand Axes", "weapon.twoaxe"),
    ("Spears (Lanças)", "weapon.spear"),
    ("Claws (Garras)", "weapon.claw"),
    ("Flails", "weapon.flail"),
    ("Talismans", "weapon.talisman"),
    ("Shields (Escudos)", "armour.shield"),
    ("Foci (Focos)", "armour.focus"),
    ("Quivers (Aljavas)", "armour.quiver"),
    ("Bucklers", "armour.buckler"),
]

# Mapeamento de palavras da base/classe do XML do PoB2 -> categoria oficial Trade2 + item_class + base de probe
ITEM_CLASS_HINTS = {
    "dagger": ("weapon.dagger", "Daggers", "Glass Shank"),
    "bow": ("weapon.bow", "Bows", "Shortbow"),
    "crossbow": ("weapon.crossbow", "Crossbows", "Makeshift Crossbow"),
    "wand": ("weapon.wand", "Wands", "Withered Wand"),
    "sceptre": ("weapon.sceptre", "Sceptres", "Rattling Sceptre"),
    "quarterstaff": ("weapon.warstaff", "Quarterstaves", "Wrapped Quarterstaff"),
    "staff": ("weapon.staff", "Staves", "Ashen Staff"),
    "one hand mace": ("weapon.onemace", "One Hand Maces", "Wooden Club"),
    "two hand mace": ("weapon.twomace", "Two Hand Maces", "Felled Greatclub"),
    "one hand sword": ("weapon.onesword", "One Hand Swords", "Shortsword"),
    "two hand sword": ("weapon.twosword", "Two Hand Swords", "Broadsword"),
    "one hand axe": ("weapon.oneaxe", "One Hand Axes", "Dull Hatchet"),
    "two hand axe": ("weapon.twoaxe", "Two Hand Axes", "Splitting Greataxe"),
    "spear": ("weapon.spear", "Spears", "Hardwood Spear"),
    "claw": ("weapon.claw", "Claws", "Nailed Fist"),
    "flail": ("weapon.flail", "Flails", "Splintered Flail"),
    "talisman": ("weapon.talisman", "Talismans", "Changeling Talisman"),
    "shield": ("armour.shield", "Shields", "Splintered Tower Shield"),
    "focus": ("armour.focus", "Foci", "Twig Focus"),
    "quiver": ("armour.quiver", "Quivers", "Broadhead Quiver"),
    "buckler": ("armour.buckler", "Bucklers", "Leather Buckler"),
}

CATEGORY_TO_CLASS_AND_BASE = {v[0]: (v[1], v[2]) for v in ITEM_CLASS_HINTS.values()}

# Filtro selecionável de base defensiva para Armaduras (Helmet, Body Armour, Gloves, Boots e Shields)
ARMOUR_BASE_OPTIONS = [
    ("Todas", ""),
    ("Armour", "ar"),
    ("Evasion", "ev"),
    ("Energy Shield", "es"),
    ("Armour + Evasion", "ar_ev"),
    ("Armour + ES", "ar_es"),
    ("Evasion + ES", "ev_es"),
    ("Arm + Eva + ES", "ar_ev_es"),
]
ARMOUR_BASE_BY_LABEL = {lbl: key for lbl, key in ARMOUR_BASE_OPTIONS}
ARMOUR_BASE_LABEL_BY_KEY = {key: lbl for lbl, key in ARMOUR_BASE_OPTIONS}

_ARMOUR_BASE_SPECS = {
    "ar": ({"ar": {"min": 1}, "ev": {"max": 0}, "es": {"max": 0}}, ["ar"]),
    "ev": ({"ev": {"min": 1}, "ar": {"max": 0}, "es": {"max": 0}}, ["ev"]),
    "es": ({"es": {"min": 1}, "ar": {"max": 0}, "ev": {"max": 0}}, ["es"]),
    "ar_ev": ({"ar": {"min": 1}, "ev": {"min": 1}, "es": {"max": 0}}, ["ev", "ar"]),
    "ar_es": ({"ar": {"min": 1}, "es": {"min": 1}, "ev": {"max": 0}}, ["es", "ar"]),
    "ev_es": ({"ev": {"min": 1}, "es": {"min": 1}, "ar": {"max": 0}}, ["es", "ev"]),
    "ar_ev_es": ({"ar": {"min": 1}, "ev": {"min": 1}, "es": {"min": 1}}, ["es", "ev", "ar"]),
}


def _build_armour_base_equip_filters(category, armour_base_type=""):
    """Retorna `(equip_filters_dict, preferred_sorts)` para filtrar exatamente a base defensiva escolhida."""
    key = (armour_base_type or "").strip().lower()
    if not key or key not in _ARMOUR_BASE_SPECS:
        return {}, []
    if category not in ("armour.helmet", "armour.chest", "armour.gloves", "armour.boots", "armour.shield"):
        return {}, []
    ef, sorts = _ARMOUR_BASE_SPECS[key]
    return {k: dict(v) for k, v in ef.items()}, list(sorts)

# Modo de raridade no Upgrade Finder (permite incluir Únicos lado a lado com Raros!)
RARITY_MODE_OPTIONS = [
    ("Todos (Raros + Únicos)", "all"),
    ("Somente Únicos", "unique"),
    ("Somente Raros", "rare"),
]
RARITY_MODE_BY_LABEL = {lbl: key for lbl, key in RARITY_MODE_OPTIONS}
RARITY_LABEL_BY_KEY = {key: lbl for lbl, key in RARITY_MODE_OPTIONS}

# Filtro de status Corrupted no Upgrade Finder
CORRUPTED_MODE_OPTIONS = [
    ("Qualquer", "any"),
    ("Não Corrompido", "false"),
    ("Corrompido", "true"),
]
CORRUPTED_MODE_BY_LABEL = {lbl: key for lbl, key in CORRUPTED_MODE_OPTIONS}
CORRUPTED_LABEL_BY_KEY = {key: lbl for lbl, key in CORRUPTED_MODE_OPTIONS}

# Atributos obrigatórios organizados em grupos simétricos (múltiplos exatos de 4 por grupo -> grade 4xN limpa!)
# Cada item: (display_label, trade2_stat_id_or_tuple, default_min_value)
REQUIRED_MOD_GROUPS = [
    (
        "🛡️ Vida, Defesas & Resistências",
        [
            ("+ Life (Total)", "pseudo.pseudo_total_life", 80),
            ("+ Ele Res (Total)", "pseudo.pseudo_total_elemental_resistance", 50),
            ("+ All Ele Resistances", "explicit.stat_2901986750", 10),
            ("+ Chaos Resistance", "explicit.stat_2923486259", 15),
            ("+ Fire Resistance", "explicit.stat_3372524247", 25),
            ("+ Cold Resistance", "explicit.stat_4220027924", 25),
            ("+ Lightning Resistance", "explicit.stat_1671376347", 25),
            ("% Energy Shield", ("explicit.stat_2482852589", "explicit.stat_4052037485", "explicit.stat_3489782002"), 30),
            ("% Deflection Rating", "explicit.stat_3033371881", 15),
            ("% Armour -> Ele Dmg", "explicit.stat_3362812763", 25),
            ("% Eva -> Ele DR", "explicit.stat_2733471571", 10),
            ("% Block Chance", "explicit.stat_4147897060", 15),
        ],
    ),
    (
        "💙 Mana, Spirit & Recuperação",
        [
            ("+ Spirit", "explicit.stat_3981240776", 35),
            ("+ Maximum Mana", "explicit.stat_1050105434", 60),
            ("% Mana Leech", ("explicit.stat_707457662", "explicit.stat_669069897", "implicit.stat_669069897"), 3),
            ("% Mana Regen", ("explicit.stat_789117908", "implicit.stat_789117908", "explicit.stat_2736592050"), 25),
            ("+ Mana on Hit (Atk)", "explicit.stat_820939409", 5),
            ("+ Mana on Kill", ("explicit.stat_1368271171", "implicit.stat_1368271171"), 10),
            ("% Mana on Kill", "explicit.stat_1030153674", 2),
            ("% Life Leech", ("explicit.stat_2557965901", "explicit.stat_55876295"), 3),
            ("+ Life Regen (/s)", "explicit.stat_3325883026", 15),
            ("% Life Regen Rate", ("explicit.stat_44972811", "explicit.stat_2736592050"), 15),
            ("+ Life on Hit (Atk)", ("explicit.stat_2797971005", "explicit.stat_821021828"), 10),
            ("% Life on Kill", "explicit.stat_2023107756", 2),
        ],
    ),
    (
        "⚔️ Dano, Velocidade & Crítico",
        [
            ("% Attack Speed", ("explicit.stat_681332047", "explicit.stat_210067635", "desecrated.stat_681332047"), 12),
            ("% Cast Speed", ("explicit.stat_2891184298", "desecrated.stat_2891184298"), 15),
            ("% Crit Hit Chance", ("explicit.stat_587431675", "explicit.stat_2375316951"), 20),
            ("% Crit Damage Bonus", ("explicit.stat_3556824919", "explicit.stat_2694482655"), 20),
            ("Flat Cold Damage", ("explicit.stat_4067062424", "explicit.stat_1037193709", "desecrated.stat_4067062424", "desecrated.stat_1037193709"), 15),
            ("Flat Lightning Damage", ("explicit.stat_1754445556", "explicit.stat_3336890334", "desecrated.stat_1754445556", "desecrated.stat_3336890334"), 20),
            ("Flat Fire Damage", ("explicit.stat_1573130764", "explicit.stat_709508406", "desecrated.stat_1573130764", "desecrated.stat_709508406"), 15),
            ("Flat Physical Damage", ("explicit.stat_3032590688", "explicit.stat_1940865751", "desecrated.stat_3032590688", "desecrated.stat_1940865751"), 15),
            ("% Ele Dmg w/ Attacks", "explicit.stat_387439868", 40),
            ("% Physical Damage", ("explicit.stat_1509134228", "desecrated.stat_1509134228"), 80),
            ("% Spell Damage", ("explicit.stat_2974417149", "desecrated.stat_2974417149"), 40),
            ("% Gain Extra Chaos", ("explicit.stat_3398787959", "desecrated.stat_3398787959"), 8),
        ],
    ),
    (
        "⚡ Níveis de Skill & Dano Extra",
        [
            ("% Gain Extra Cold", ("explicit.stat_2505884597", "desecrated.stat_2505884597"), 10),
            ("% Gain Extra Lightning", ("explicit.stat_3278136794", "desecrated.stat_3278136794"), 10),
            ("% Gain Extra Fire", ("explicit.stat_3015669065", "desecrated.stat_3015669065"), 10),
            ("+ Lvl Melee Skills", "explicit.stat_9187492", 2),
            ("+ Lvl Attack Skills", "explicit.stat_3035140377", 1),
            ("+ Lvl Spell Skills", "explicit.stat_124131830", 1),
            ("+ Lvl Projectile Skills", "explicit.stat_1202301673", 1),
            ("+ Lvl Minion Skills", "explicit.stat_2162097452", 1),
            ("+ Lvl Lightning Spell", "explicit.stat_1545858329", 2),
            ("+ Lvl Cold Spell", "explicit.stat_2254480358", 2),
            ("+ Lvl Fire Spell", "explicit.stat_591105508", 2),
            ("+ Lvl Chaos Spell", "explicit.stat_4226189338", 2),
        ],
    ),
    (
        "✨ Mobilidade, Atributos & Especiais",
        [
            ("% Movement Speed", "explicit.stat_2250533757", 25),
            ("+ Charm Slots (Cinto)", ("implicit.stat_1416292992", "explicit.stat_2582079000", "explicit.stat_554899692"), 2),
            ("+ Shade Limit", ("explicit.stat_4085211790", "desecrated.stat_4085211790"), 1),
            ("% Rarity of Items", "explicit.stat_3917489142", 20),
            ("+ Strength", "explicit.stat_4080418644", 20),
            ("+ Dexterity", "explicit.stat_3261801346", 20),
            ("+ Intelligence", "explicit.stat_328541901", 20),
            ("+ All Attributes", "explicit.stat_1379411836", 12),
        ],
    ),
    (
        "🎯 Específicos de Classe & Exclusivos",
        [
            # Shadow / Assassin (Adagas, Darkness, Impale, Shades)
            ("+ Maximum Darkness", ("implicit.stat_1953405407", "explicit.stat_1953405407", "desecrated.stat_1953405407"), 5),
            ("Extract +1 Impale", ("implicit.stat_1540359657", "explicit.stat_2158964500", "desecrated.stat_2158964500"), 0),
            ("Impales Electrified", "implicit.stat_1978912280", 0),
            ("% Ambushing Dmg", ("explicit.stat_4245807640", "desecrated.stat_4245807640"), 20),
            ("% Damage w/ Shades", ("explicit.stat_218095694", "desecrated.stat_218095694"), 20),
            ("% Impale Magnitude", ("explicit.stat_859094198", "desecrated.stat_859094198"), 15),
            # Sorceress / Chronomancer / Mago (ES, Cooldown, Mana, AoE, Duração)
            ("% ES Recharge Rate", "explicit.stat_2339757871", 20),
            ("% Faster ES Start", ("explicit.stat_1782086450", "implicit.stat_1782086450", "desecrated.stat_1782086450"), 20),
            ("% Mana Cost Eff.", ("explicit.stat_2653231923", "explicit.stat_4101445926"), 10),
            ("% Cooldown Recovery", ("explicit.stat_1004011302", "explicit.stat_1493485657"), 10),
            ("% Area of Effect", "explicit.stat_280731498", 15),
            ("% Skill Duration", "explicit.stat_3377888098", 15),
            # Witch / Minions / Spirit / Curses
            ("% Minion Damage", "explicit.stat_1589917703", 20),
            ("% Minion Max Life", ("explicit.stat_770672621", "desecrated.stat_770672621"), 15),
            ("% Spirit Reserv. Eff.", ("explicit.stat_53386210", "desecrated.stat_53386210"), 5),
            ("% Curse / Mark Eff.", ("explicit.stat_2353576063", "explicit.stat_712554801"), 15),
            # Druid / Shapeshift / Companions / Totems / Freeze
            ("% Shapeshift Dmg", "explicit.stat_2440073079", 20),
            ("% Companion Dmg", "explicit.stat_234296660", 20),
            ("+ Max Totems", ("explicit.stat_429867172", "explicit.stat_2534271310", "explicit.stat_102379172"), 1),
            ("% Freeze Buildup", "explicit.stat_473429811", 20),
            # Ranger / Huntress / Mercenary / Warrior
            ("+ Additional Arrows", ("explicit.stat_3885405204", "implicit.stat_3885405204", "desecrated.stat_3885405204"), 1),
            ("% Quiver Bonuses", ("explicit.stat_1200678966", "desecrated.stat_1200678966"), 15),
            ("% Reload Speed", ("explicit.stat_3192728503", "explicit.stat_710476746", "desecrated.stat_3192728503", "desecrated.stat_710476746"), 15),
            ("+ Rage (Hit / Max)", ("explicit.stat_2709367754", "explicit.stat_1181501418"), 1),
        ],
    ),
]

REQUIRED_MOD_OPTIONS = [("(Nenhum)", "", 0)] + [
    opt for _grp_name, grp_items in REQUIRED_MOD_GROUPS for opt in grp_items
]

REQUIRED_MOD_BY_LABEL = {lbl: (sid, dmin) for lbl, sid, dmin in REQUIRED_MOD_OPTIONS}
# Alias retroativo para testes/configs que usavam o nome antigo
REQUIRED_MOD_BY_LABEL["% Crit Chance (Arma)"] = ("explicit.stat_2375316951", 20)

# Probes de stats oficiais da GGG Trade2 usados para medir o impacto REAL na build do usuário via PoB2
# Cada tupla: (label, pob_mod_line, trade2_stat_id, min_threshold, sort_key_hint, applies_to)
# applies_to: "armour", "jewellery", "weapon", "all_non_weapon"
STAT_PROBES = [
    # Defensivos / EHP
    ("Life", "+100 to maximum Life", "explicit.stat_3299347043", 40, "stat.explicit.stat_3299347043", "all_non_weapon"),
    ("Energy Shield", "+120 to maximum Energy Shield", "explicit.stat_4052037485", 30, "es", "armour"),
    ("Energy Shield", "+60 to maximum Energy Shield", "explicit.stat_3489782002", 25, "stat.explicit.stat_3489782002", "jewellery"),
    ("Armour", "+380 to Armour", "explicit.stat_809229260", 80, "ar", "armour"),
    ("Evasion", "+380 to Evasion Rating", "explicit.stat_2144192055", 80, "ev", "armour"),
    ("Deflection", "Gain Deflection Rating equal to 18% of Evasion Rating", "explicit.stat_3033371881", 12, "stat.explicit.stat_3033371881", "armour"),
    ("Armour->Ele", "35% of Armour also applies to Elemental Damage", "explicit.stat_3362812763", 20, "stat.explicit.stat_3362812763", "armour"),
    ("Fire Res", "+35% to Fire Resistance", "explicit.stat_3372524247", 18, "stat.explicit.stat_3372524247", "all_non_weapon"),
    ("Cold Res", "+35% to Cold Resistance", "explicit.stat_4220027924", 18, "stat.explicit.stat_4220027924", "all_non_weapon"),
    ("Lightning Res", "+35% to Lightning Resistance", "explicit.stat_1671376347", 18, "stat.explicit.stat_1671376347", "all_non_weapon"),
    ("All Ele Res", "+15% to all Elemental Resistances", "explicit.stat_2901986750", 8, "stat.explicit.stat_2901986750", "all_non_weapon"),
    ("Chaos Res", "+25% to Chaos Resistance", "explicit.stat_2923486259", 12, "stat.explicit.stat_2923486259", "all_non_weapon"),
    ("Spirit", "+35 to Spirit", "explicit.stat_3981240776", 20, "stat.explicit.stat_3981240776", "chest_amulet"),
    # Defesas globais e +Lvl Skills em Amuletos / Luvas / Quivers / Elmos
    ("% Evasion", "40% increased Evasion Rating", "explicit.stat_2106365538", 20, "stat.explicit.stat_2106365538", "amulet"),
    ("% Armour", "40% increased Armour", "explicit.stat_2866361420", 20, "stat.explicit.stat_2866361420", "amulet"),
    ("% Energy Shield", "40% increased maximum Energy Shield", "explicit.stat_2482852589", 20, "stat.explicit.stat_2482852589", "amulet"),
    ("% Max Life", "8% increased maximum Life", "explicit.stat_983749596", 4, "stat.explicit.stat_983749596", "amulet"),
    ("+Lvl Melee Skills", "+2 to Level of all Melee Skills", "explicit.stat_9187492", 1, "stat.explicit.stat_9187492", "amulet_gloves"),
    ("+Lvl Projectile Skills", "+2 to Level of all Projectile Skills", "explicit.stat_1202301673", 1, "stat.explicit.stat_1202301673", "amulet_quiver"),
    ("+Lvl Spell Skills", "+2 to Level of all Spell Skills", "explicit.stat_124131830", 1, "stat.explicit.stat_124131830", "amulet_focus"),
    ("+Lvl Minion Skills", "+2 to Level of all Minion Skills", "explicit.stat_2162097452", 1, "stat.explicit.stat_2162097452", "amulet_helmet"),
    # Ofensivos / DPS em luvas e joias
    ("Attack Speed", "14% increased Attack Speed", "explicit.stat_681332047", 6, "stat.explicit.stat_681332047", "gloves_ring"),
    ("Cast Speed", "16% increased Cast Speed", "explicit.stat_2891184298", 8, "stat.explicit.stat_2891184298", "jewellery"),
    ("Crit Chance", "25% increased Critical Hit Chance", "explicit.stat_587431675", 15, "stat.explicit.stat_587431675", "jewellery"),
    ("Crit Bonus", "25% increased Critical Damage Bonus", "explicit.stat_3556824919", 15, "stat.explicit.stat_3556824919", "jewellery"),
    ("Flat Phys", "Adds 14 to 26 Physical Damage to Attacks", "explicit.stat_3032590688", 6, "stat.explicit.stat_3032590688", "gloves_ring"),
    ("Flat Lightning", "Adds 4 to 42 Lightning Damage to Attacks", "explicit.stat_1754445556", 8, "stat.explicit.stat_1754445556", "gloves_ring"),
    ("Flat Cold", "Adds 12 to 24 Cold Damage to Attacks", "explicit.stat_4067062424", 8, "stat.explicit.stat_4067062424", "gloves_ring"),
    ("Flat Fire", "Adds 12 to 24 Fire Damage to Attacks", "explicit.stat_1573130764", 8, "stat.explicit.stat_1573130764", "gloves_ring"),
    ("Spell Damage", "40% increased Spell Damage", "explicit.stat_2974417149", 20, "stat.explicit.stat_2974417149", "amulet_focus"),
    # Armas (Ataque + Híbrido + Caster)
    ("Phys DPS", "Adds 60 to 110 Physical Damage", "", 0, "pdps", "weapon"),
    ("Ele DPS", "Adds 50 to 120 Lightning Damage", "", 0, "edps", "weapon"),
    ("Gain Extra Fire", "Gain 15% of Damage as Extra Fire Damage", "explicit.stat_3015669065", 8, "stat.explicit.stat_3015669065", "attack_weapon"),
    ("Gain Extra Cold", "Gain 15% of Damage as Extra Cold Damage", "explicit.stat_2505884597", 8, "stat.explicit.stat_2505884597", "attack_weapon"),
    ("Gain Extra Light", "Gain 15% of Damage as Extra Lightning Damage", "explicit.stat_3278136794", 8, "stat.explicit.stat_3278136794", "attack_weapon"),
    ("Ele Dmg Attacks", "80% increased Elemental Damage with Attacks", "explicit.stat_387439868", 35, "stat.explicit.stat_387439868", "attack_weapon"),
    ("+Lvl Melee Skills", "+2 to Level of all Melee Skills", "explicit.stat_9187492", 1, "stat.explicit.stat_9187492", "melee_weapon"),
    ("+Lvl Projectile Skills", "+2 to Level of all Projectile Skills", "explicit.stat_1202301673", 1, "stat.explicit.stat_1202301673", "ranged_weapon"),
    ("Attack Speed", "20% increased Attack Speed", "explicit.stat_210067635", 10, "aps", "attack_weapon"),
    ("Crit Chance", "40% increased Critical Hit Chance", "explicit.stat_2375316951", 20, "crit", "attack_weapon"),
    ("Crit Bonus", "+25% to Critical Damage Bonus", "explicit.stat_2694482655", 15, "stat.explicit.stat_2694482655", "attack_weapon"),
    ("Pen Fire Res", "Hits with this Weapon Penetrate 20% Fire Resistance", "explicit.stat_3398283493", 10, "stat.explicit.stat_3398283493", "attack_weapon"),
    ("Pen Cold Res", "Hits with this Weapon Penetrate 20% Cold Resistance", "explicit.stat_1740229525", 10, "stat.explicit.stat_1740229525", "attack_weapon"),
    ("Pen Light Res", "Hits with this Weapon Penetrate 20% Lightning Resistance", "explicit.stat_2387539034", 10, "stat.explicit.stat_2387539034", "attack_weapon"),
    ("Spell Damage", "80% increased Spell Damage", "explicit.stat_2974417149", 40, "stat.explicit.stat_2974417149", "caster_weapon"),
    ("Lightning Damage", "80% increased Lightning Damage", "explicit.stat_2231156303", 40, "stat.explicit.stat_2231156303", "caster_weapon"),
    ("Cold Damage", "80% increased Cold Damage", "explicit.stat_3291658075", 40, "stat.explicit.stat_3291658075", "caster_weapon"),
    ("Fire Damage", "80% increased Fire Damage", "explicit.stat_3962278098", 40, "stat.explicit.stat_3962278098", "caster_weapon"),
    ("Chaos Damage", "80% increased Chaos Damage", "explicit.stat_736967255", 40, "stat.explicit.stat_736967255", "caster_weapon"),
    ("+Lvl Spell Skills", "+2 to Level of all Spell Skills", "explicit.stat_124131830", 1, "stat.explicit.stat_124131830", "caster_weapon"),
    ("+Lvl Lightning Spell", "+3 to Level of all Lightning Spell Skills", "explicit.stat_1545858329", 2, "stat.explicit.stat_1545858329", "caster_weapon"),
    ("+Lvl Cold Spell", "+3 to Level of all Cold Spell Skills", "explicit.stat_2254480358", 2, "stat.explicit.stat_2254480358", "caster_weapon"),
    ("+Lvl Fire Spell", "+3 to Level of all Fire Spell Skills", "explicit.stat_591105508", 2, "stat.explicit.stat_591105508", "caster_weapon"),
    ("+Lvl Chaos Spell", "+3 to Level of all Chaos Spell Skills", "explicit.stat_4226189338", 2, "stat.explicit.stat_4226189338", "caster_weapon"),
    ("+Lvl Physical Spell", "+3 to Level of all Physical Spell Skills", "explicit.stat_1600707273", 2, "stat.explicit.stat_1600707273", "caster_weapon"),
    ("+Lvl Minion Skills", "+3 to Level of all Minion Skills", "explicit.stat_2162097452", 2, "stat.explicit.stat_2162097452", "sceptre_weapon"),
    ("Allies Damage", "Allies in your Presence deal 40% increased Damage", "explicit.stat_1798257884", 20, "stat.explicit.stat_1798257884", "sceptre_weapon"),
    ("Cast Speed", "22% increased Cast Speed", "explicit.stat_2891184298", 12, "stat.explicit.stat_2891184298", "caster_weapon"),
    ("Gain Extra Fire (Spell)", "Gain 15% of Damage as Extra Fire Damage", "explicit.stat_3015669065", 8, "stat.explicit.stat_3015669065", "caster_weapon"),
    ("Gain Extra Cold (Spell)", "Gain 15% of Damage as Extra Cold Damage", "explicit.stat_2505884597", 8, "stat.explicit.stat_2505884597", "caster_weapon"),
    ("Gain Extra Light (Spell)", "Gain 15% of Damage as Extra Lightning Damage", "explicit.stat_3278136794", 8, "stat.explicit.stat_3278136794", "caster_weapon"),
    ("Spell Crit Chance", "50% increased Critical Hit Chance for Spells", "explicit.stat_737908626", 25, "stat.explicit.stat_737908626", "caster_weapon"),
    ("Spell Crit Bonus", "40% increased Critical Spell Damage Bonus", "explicit.stat_274716455", 15, "stat.explicit.stat_274716455", "caster_weapon"),
    # Joias da Árvore de Passivas (Emerald, Ruby, Sapphire, Diamond, Time-Lost)
    ("Attack Damage", "12% increased Attack Damage", "explicit.stat_2843214518", 8, "stat.explicit.stat_2843214518", "jewel"),
    ("Melee Damage", "12% increased Melee Damage", "explicit.stat_1002362373", 8, "stat.explicit.stat_1002362373", "jewel"),
    ("Projectile Damage", "12% increased Projectile Damage", "explicit.stat_1839076647", 8, "stat.explicit.stat_1839076647", "jewel"),
    ("Ambushing Dmg", "15% increased Damage with Ambushing Skills", "explicit.stat_4245807640", 10, "stat.explicit.stat_4245807640", "jewel"),
    ("Rare/Unique Dmg", "12% increased Damage with Hits against Rare and Unique Enemies", "explicit.stat_1852872083", 8, "stat.explicit.stat_1852872083", "jewel"),
    ("Attack Speed", "4% increased Attack Speed", "explicit.stat_681332047", 2, "stat.explicit.stat_681332047", "jewel"),
    ("Crit Chance", "15% increased Critical Hit Chance", "explicit.stat_587431675", 10, "stat.explicit.stat_587431675", "jewel"),
    ("Crit Bonus", "18% increased Critical Damage Bonus", "explicit.stat_3556824919", 10, "stat.explicit.stat_3556824919", "jewel"),
    ("Spell Damage", "12% increased Spell Damage", "explicit.stat_2974417149", 8, "stat.explicit.stat_2974417149", "jewel"),
    ("Cast Speed", "4% increased Cast Speed", "explicit.stat_2891184298", 2, "stat.explicit.stat_2891184298", "jewel"),
    ("Spell Crit Chance", "15% increased Critical Hit Chance for Spells", "explicit.stat_737908626", 10, "stat.explicit.stat_737908626", "jewel"),
    ("Spell Crit Bonus", "15% increased Critical Spell Damage Bonus", "explicit.stat_274716455", 10, "stat.explicit.stat_274716455", "jewel"),
    ("Elemental Damage", "12% increased Elemental Damage", "explicit.stat_3141070085", 8, "stat.explicit.stat_3141070085", "jewel"),
    ("Cold Damage", "12% increased Cold Damage", "explicit.stat_3291658075", 8, "stat.explicit.stat_3291658075", "jewel"),
    ("Lightning Damage", "12% increased Lightning Damage", "explicit.stat_2231156303", 8, "stat.explicit.stat_2231156303", "jewel"),
    ("Fire Damage", "12% increased Fire Damage", "explicit.stat_3962278098", 8, "stat.explicit.stat_3962278098", "jewel"),
    ("Chaos Damage", "12% increased Chaos Damage", "explicit.stat_736967255", 8, "stat.explicit.stat_736967255", "jewel"),
    ("Cold Pen", "Damage Penetrates 8% Cold Resistance", "explicit.stat_3417711605", 5, "stat.explicit.stat_3417711605", "jewel"),
    ("Lightning Pen", "Damage Penetrates 8% Lightning Resistance", "explicit.stat_818778753", 5, "stat.explicit.stat_818778753", "jewel"),
    ("Fire Pen", "Damage Penetrates 8% Fire Resistance", "explicit.stat_2653955271", 5, "stat.explicit.stat_2653955271", "jewel"),
    ("% Max ES", "12% increased maximum Energy Shield", "explicit.stat_2482852589", 8, "stat.explicit.stat_2482852589", "jewel"),
    ("% Evasion", "15% increased Evasion Rating", "explicit.stat_2106365538", 10, "stat.explicit.stat_2106365538", "jewel"),
    ("% Armour", "15% increased Armour", "explicit.stat_2866361420", 10, "stat.explicit.stat_2866361420", "jewel"),
    ("% Block", "10% increased Block chance", "explicit.stat_4147897060", 6, "stat.explicit.stat_4147897060", "jewel"),
    ("All Ele Res", "+10% to all Elemental Resistances", "explicit.stat_2901986750", 6, "stat.explicit.stat_2901986750", "jewel"),
    ("Chaos Res", "+10% to Chaos Resistance", "explicit.stat_2923486259", 6, "stat.explicit.stat_2923486259", "jewel"),
    ("Minion Damage", "Minions deal 12% increased Damage", "explicit.stat_1589917703", 8, "stat.explicit.stat_1589917703", "jewel"),
]

_UPGRADE_SESSION = requests.Session()
_UPGRADE_SESSION.headers.update({
    "User-Agent": USER_AGENT,
    "Accept": "application/json",
})
_UPGRADE_SEARCH_CACHE = {}  # cache_key -> (ts, result_dict)
_UPGRADE_CACHE_TTL_SEC = 60.0
_PROVEN_UPGRADES_POOL = {}  # pool_key (sem max_price) -> dict(listing_id -> (ts, ranked_item_dict))
_PROVEN_POOL_TTL_SEC = 600.0
_PROVEN_POOL_MAX_PER_KEY = 45


def clean_poe2_markup(text):
    """Remove marcações [Key|Texto] da API Trade2 do PoE2 (ex: '[Resistances|Fire Resistance]' -> 'Fire Resistance')."""
    if not text:
        return ""
    return re.sub(r"\[(?:[^|\]]*\|)?([^\]]+)\]", r"\1", str(text)).strip()


def _extract_mod_strings(mod_list):
    """Extrai strings limpas tanto de listas de dicts ({'description': ...}) quanto de listas de strings."""
    out = []
    for entry in mod_list or []:
        if isinstance(entry, dict):
            raw = entry.get("description") or entry.get("text") or ""
        else:
            raw = str(entry or "")
        cleaned = clean_poe2_markup(raw)
        if cleaned:
            out.append(cleaned)
    return out


def _guess_item_class_from_trade2_item(item_obj, fallback_class="Helmets"):
    props = item_obj.get("properties") or []
    if props:
        first_prop = props[0]
        pname = clean_poe2_markup(first_prop.get("name", ""))
        pvals = first_prop.get("values") or []
        if pname and not pvals:
            low = pname.lower()
            plural_map = {
                "helmet": "Helmets",
                "body armour": "Body Armours",
                "gloves": "Gloves",
                "boots": "Boots",
                "amulet": "Amulets",
                "ring": "Rings",
                "belt": "Belts",
                "bow": "Bows",
                "crossbow": "Crossbows",
                "dagger": "Daggers",
                "wand": "Wands",
                "sceptre": "Sceptres",
                "staff": "Staves",
                "quarterstaff": "Quarterstaves",
                "shield": "Shields",
                "buckler": "Bucklers",
                "focus": "Foci",
                "quiver": "Quivers",
                "spear": "Spears",
                "claw": "Claws",
                "flail": "Flails",
                "talisman": "Talismans",
                "one hand sword": "One Hand Swords",
                "two hand sword": "Two Hand Swords",
                "one hand axe": "One Hand Axes",
                "two hand axe": "Two Hand Axes",
                "one hand mace": "One Hand Maces",
                "two hand mace": "Two Hand Maces",
                "jewel": "Jewels",
            }
            if low in plural_map:
                return plural_map[low]
    return fallback_class


def trade2_item_to_poe_text(item_obj, fallback_class="Helmets"):
    """
    Converte um objeto JSON `item` retornado por `/api/trade2/fetch` da GGG em texto
    idêntico ao `Ctrl+C` do Path of Exile 2, pronto para o motor Lua do PoB2.
    """
    if not isinstance(item_obj, dict):
        return ""

    item_class = _guess_item_class_from_trade2_item(item_obj, fallback_class=fallback_class)
    rarity = (item_obj.get("rarity") or "Rare").strip().capitalize()
    name = clean_poe2_markup(item_obj.get("name") or "")
    base_type = clean_poe2_markup(item_obj.get("baseType") or item_obj.get("typeLine") or "")

    sections = []

    # Cabeçalho
    hdr = [f"Item Class: {item_class}", f"Rarity: {rarity}"]
    if name:
        hdr.append(name)
    if base_type:
        hdr.append(base_type)
    sections.append(hdr)

    # Propriedades (Armour, Evasion, ES, Physical/Elemental/Chaos Damage, Crit, APS, Quality, Spirit)
    prop_lines = []
    for prop in item_obj.get("properties") or []:
        pname = clean_poe2_markup(prop.get("name", ""))
        vals = prop.get("values") or []
        if not pname or not vals:
            continue
        val_strs = [clean_poe2_markup(v[0]) for v in vals if isinstance(v, (list, tuple)) and v]
        if not val_strs:
            continue
        is_aug = any(isinstance(v, (list, tuple)) and len(v) > 1 and v[1] == 1 for v in vals)
        joined = ", ".join(val_strs)
        suffix = " (augmented)" if is_aug and pname.lower() in (
            "quality", "armour", "evasion rating", "energy shield",
            "physical damage", "critical hit chance", "attacks per second",
        ) else ""
        prop_lines.append(f"{pname}: {joined}{suffix}")
    if prop_lines:
        sections.append(prop_lines)

    # Requisitos
    req_lines = []
    for req in item_obj.get("requirements") or []:
        rname = clean_poe2_markup(req.get("name", ""))
        vals = req.get("values") or []
        if rname and vals and isinstance(vals[0], (list, tuple)) and vals[0]:
            req_lines.append(f"{rname}: {clean_poe2_markup(vals[0][0])}")
    if req_lines:
        sections.append(["Requirements:"] + req_lines)

    # Item Level
    ilvl = int(item_obj.get("ilvl") or 0)
    if ilvl > 0:
        sections.append([f"Item Level: {ilvl}"])

    # Runas / Enchants / Implicits
    rune_mods = _extract_mod_strings(item_obj.get("runeMods"))
    if rune_mods:
        sections.append([f"{m} (rune)" for m in rune_mods])

    enchant_mods = _extract_mod_strings(item_obj.get("enchantMods"))
    if enchant_mods:
        sections.append([f"{m} (enchant)" for m in enchant_mods])

    implicit_mods = _extract_mod_strings(item_obj.get("implicitMods"))
    if implicit_mods:
        sections.append([f"{m} (implicit)" for m in implicit_mods])

    # Fractured + Desecrated + Explicit
    main_mods = []
    for m in _extract_mod_strings(item_obj.get("fracturedMods")):
        main_mods.append(f"{m} (fractured)")
    for m in _extract_mod_strings(item_obj.get("desecratedMods")):
        main_mods.append(f"{m} (desecrated)")
    for m in _extract_mod_strings(item_obj.get("explicitMods")):
        main_mods.append(m)
    for m in _extract_mod_strings(item_obj.get("craftedMods")):
        main_mods.append(f"{m} (crafted)")
    if main_mods:
        sections.append(main_mods)

    if item_obj.get("corrupted"):
        sections.append(["Corrupted"])

    return "\n--------\n".join("\n".join(sec) for sec in sections if sec) + "\n"


_POB2_WEAPON_BASE_CACHE = {}  # pob_dir -> dict(base_name_lower -> trade2_category)

_POB2_TYPE_TO_TRADE_CAT = {
    "dagger": "weapon.dagger",
    "bow": "weapon.bow",
    "crossbow": "weapon.crossbow",
    "wand": "weapon.wand",
    "sceptre": "weapon.sceptre",
    "staff": "weapon.staff",
    "quarterstaff": "weapon.warstaff",
    "one hand mace": "weapon.onemace",
    "two hand mace": "weapon.twomace",
    "one hand sword": "weapon.onesword",
    "two hand sword": "weapon.twosword",
    "one hand axe": "weapon.oneaxe",
    "two hand axe": "weapon.twoaxe",
    "spear": "weapon.spear",
    "claw": "weapon.claw",
    "flail": "weapon.flail",
    "talisman": "weapon.talisman",
    "shield": "armour.shield",
    "buckler": "armour.buckler",
    "focus": "armour.focus",
    "quiver": "armour.quiver",
}

_POB2_WEAPON_BASE_FILES = (
    "dagger.lua", "bow.lua", "crossbow.lua", "wand.lua", "sceptre.lua", "staff.lua",
    "sword.lua", "axe.lua", "mace.lua", "spear.lua", "claw.lua", "flail.lua",
    "talisman.lua", "shield.lua", "focus.lua", "quiver.lua",
)

# Fallback offline de nomes de bases comuns que não contêm o nome da classe (ex: Cinquedea, Kris, Glass Shank)
_FALLBACK_WEAPON_BASE_MAP = {
    "cinquedea": "weapon.dagger",
    "glass shank": "weapon.dagger",
    "crone knife": "weapon.dagger",
    "simplistic dagger": "weapon.dagger",
    "skinning knife": "weapon.dagger",
    "phantom kris": "weapon.dagger",
    "hexed blade": "weapon.dagger",
    "moonblade": "weapon.dagger",
    "kukri": "weapon.dagger",
    "sai": "weapon.dagger",
    "ethereal blade": "weapon.dagger",
    "obsidian blade": "weapon.dagger",
    "gladius": "weapon.onesword",
    "rapier": "weapon.onesword",
    "scimitar": "weapon.onesword",
    "flamberge": "weapon.twosword",
    "zweihander": "weapon.twosword",
    "claymore": "weapon.twosword",
    "halberd": "weapon.twoaxe",
    "targe": "armour.shield",
}


def _load_pob2_weapon_base_index(pob_dir=""):
    """
    Lê `Data/Bases/*.lua` diretamente da instalação local do PoB2 (< 5ms, com cache em memória)
    para mapear 100% de TODOS os BaseTypes de armas/escudos/focos/quivers (ex: 'Cinquedea' -> 'weapon.dagger').
    """
    resolved_dir = (pob_dir or "").strip() or (find_pob2_install_dir() or "")
    cache_key = os.path.normcase(resolved_dir) if resolved_dir else "__offline__"
    if cache_key in _POB2_WEAPON_BASE_CACHE:
        return _POB2_WEAPON_BASE_CACHE[cache_key]

    mapping = dict(_FALLBACK_WEAPON_BASE_MAP)
    bases_dir = os.path.join(resolved_dir, "Data", "Bases") if resolved_dir else ""
    if bases_dir and os.path.isdir(bases_dir):
        block_re = re.compile(r'itemBases\["[^"]+"\]\s*=\s*\{(.*?)\n\}', flags=re.DOTALL)
        name_re = re.compile(r'\bname\s*=\s*"([^"]+)"')
        type_re = re.compile(r'\btype\s*=\s*"([^"]+)"')
        sub_re = re.compile(r'\bsubType\s*=\s*"([^"]+)"')
        for fn in _POB2_WEAPON_BASE_FILES:
            fp = os.path.join(bases_dir, fn)
            if not os.path.isfile(fp):
                continue
            try:
                with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                    txt = f.read()
                for body in block_re.findall(txt):
                    nm = name_re.search(body)
                    tm = type_re.search(body)
                    if not nm or not tm:
                        continue
                    bname = nm.group(1).strip().lower()
                    btype = tm.group(1).strip().lower()
                    sm = sub_re.search(body)
                    sub = sm.group(1).strip().lower() if sm else ""
                    if btype == "staff" and sub == "warstaff":
                        cat = "weapon.warstaff"
                    elif btype == "shield" and sub == "evasion":
                        cat = "armour.buckler"
                    else:
                        cat = _POB2_TYPE_TO_TRADE_CAT.get(btype, "")
                    if bname and cat:
                        mapping[bname] = cat
            except Exception:
                continue

    _POB2_WEAPON_BASE_CACHE[cache_key] = mapping
    return mapping


def _resolve_weapon_category_from_base(base_ln, title_ln="", raw_text="", pob_dir=""):
    """Identifica a categoria oficial Trade2 de qualquer arma/offhand do XML do PoB2."""
    base_idx = _load_pob2_weapon_base_index(pob_dir)
    candidates = []
    for ln in (base_ln, title_ln):
        clean = re.sub(r"\s+of\s+.*$", "", (ln or "").strip(), flags=re.IGNORECASE).strip().lower()
        if clean:
            candidates.append(clean)

    # 1. Match exato no catálogo completo do PoB2 (ex: 'cinquedea' -> 'weapon.dagger')
    for cand in candidates:
        if cand in base_idx:
            return base_idx[cand]

    # 2. Match de sufixo para itens Mágicos (ex: 'cruel cinquedea' -> 'cinquedea')
    for cand in candidates:
        best_match = ""
        best_cat = ""
        for bname, cat in base_idx.items():
            if cand.endswith(" " + bname) and len(bname) > len(best_match):
                best_match = bname
                best_cat = cat
        if best_cat:
            return best_cat

    # 3. Fallback por palavras-chave na linha da base ou 'Item Class:'
    raw_low = (raw_text or "").lower()
    base_low = (base_ln or "").lower()
    for hint_kw, (cat_id, _, _) in ITEM_CLASS_HINTS.items():
        if hint_kw in base_low or f"item class: {hint_kw}" in raw_low:
            return cat_id
    return ""


def _extract_pob_mod_number(line):
    """Extrai o valor numérico efetivo de uma linha de mod do XML do PoB2 (respeitando `{range:r}` e `(min-max)`)."""
    if not line:
        return 0.0
    m_rng = re.search(r"\{range:([0-9.]+)\}", line)
    r_frac = float(m_rng.group(1)) if m_rng else 0.5
    clean = re.sub(r"\{[^}]*\}", "", line)
    m_pair = re.search(r"\((\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\)", clean)
    if m_pair:
        lo, hi = float(m_pair.group(1)), float(m_pair.group(2))
        return lo + max(0.0, min(1.0, r_frac)) * (hi - lo)
    m_single = re.search(r"[+-]?(\d+(?:\.\d+)?)", clean)
    if m_single:
        return float(m_single.group(1))
    return 0.0


def _parse_equipped_item_stats(raw_text):
    """
    Extrai os stats base (Armour, Evasion, Energy Shield, Life, Ele Res total, Chaos Res)
    de um item equipado no XML do PoB2 para calibrar pisos de busca inteligentes no Trade2.
    """
    stats = {"ar": 0, "ev": 0, "es": 0, "life": 0, "ele_res": 0, "chaos_res": 0}
    if not raw_text:
        return stats
    life_sum = 0.0
    ele_sum = 0.0
    chaos_sum = 0.0
    for raw_ln in raw_text.splitlines():
        ln = raw_ln.strip()
        if not ln:
            continue
        low = ln.lower()
        if low.startswith("armour:"):
            m = re.search(r"(\d+)", ln)
            if m:
                stats["ar"] = int(m.group(1))
            continue
        if low.startswith("evasion:") or low.startswith("evasion rating:"):
            m = re.search(r"(\d+)", ln)
            if m:
                stats["ev"] = int(m.group(1))
            continue
        if low.startswith("energy shield:"):
            m = re.search(r"(\d+)", ln)
            if m:
                stats["es"] = int(m.group(1))
            continue
        if low.startswith(("prefix:", "suffix:", "rarity:", "unique id:", "item level:", "quality:", "sockets:", "rune:", "levelreq:", "implicits:", "crafted:")):
            continue

        clean_low = re.sub(r"\{[^}]*\}", "", low).strip()
        if "to maximum life" in clean_low and "%" not in clean_low:
            life_sum += _extract_pob_mod_number(ln)
        elif "to all elemental resistances" in clean_low:
            ele_sum += 3.0 * _extract_pob_mod_number(ln)
        elif "resistance" in clean_low and ("reduced" not in clean_low) and (not clean_low.startswith("-")):
            val = _extract_pob_mod_number(ln)
            if val <= 0:
                continue
            has_fire = "fire" in clean_low
            has_cold = "cold" in clean_low
            has_light = "lightning" in clean_low
            has_chaos = "chaos" in clean_low
            ele_cnt = int(has_fire) + int(has_cold) + int(has_light)
            if ele_cnt > 0:
                ele_sum += ele_cnt * val
            if has_chaos:
                chaos_sum += val

    stats["life"] = int(round(life_sum))
    stats["ele_res"] = int(round(ele_sum))
    stats["chaos_res"] = int(round(chaos_sum))
    return stats


def detect_equipped_slots_from_xml(build_xml_path, pob_dir=""):
    """
    Lê o XML da build do PoB2 para detectar quais itens estão equipados em cada slot
    (tipo exato da arma/offhand e stats defensivos/resistências base para calibrar buscas).
    """
    slots_info = {}
    if not build_xml_path:
        return slots_info
    try:
        tree = ET.parse(build_xml_path)
        root = tree.getroot()
        items_el = root.find("Items")
        if items_el is None:
            return slots_info

        active_set_id = items_el.attrib.get("activeItemSet", "1")
        items_by_id = {}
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

        if target_set is not None:
            for sl in target_set.findall("Slot"):
                sname = sl.attrib.get("name", "")
                iid = sl.attrib.get("itemId", "0")
                if not sname or iid == "0" or iid not in items_by_id:
                    continue
                raw = items_by_id[iid]
                lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
                rarity_line = lines[0].lower() if lines else ""
                title = lines[1] if len(lines) > 1 and rarity_line.startswith("rarity:") else (lines[0] if lines else "")
                base_ln = lines[2] if len(lines) > 2 and rarity_line.startswith("rarity:") else ""
                # Em itens Mágicos/Normais no XML do PoB2, lines[2] costuma ser 'Unique ID:' (não a base!)
                if base_ln.lower().startswith(("unique id:", "item level:", "crafted:", "quality:", "sockets:", "levelreq:", "implicits:")):
                    base_ln = title
                detected_cat = _resolve_weapon_category_from_base(base_ln, title_ln=title, raw_text=raw, pob_dir=pob_dir)
                slots_info[sname] = {
                    "name": title,
                    "base": base_ln,
                    "weapon_category": detected_cat,
                    "stats": _parse_equipped_item_stats(raw),
                }
    except Exception:
        pass
    return slots_info


def _resolve_slot_spec(slot_key, weapon_category="", equipped_slots=None):
    if is_jewel_slot(slot_key):
        j_base = (weapon_category or "").strip()
        if j_base not in ("Emerald", "Ruby", "Sapphire", "Diamond", "Time-Lost Emerald", "Time-Lost Ruby", "Time-Lost Sapphire", "Time-Lost Diamond"):
            j_base = "Emerald"
        return {
            "category": "jewel",
            "item_class": "Jewels",
            "probe_base": j_base,
        }
    base_spec = dict(SLOT_MAP.get(slot_key, SLOT_MAP["Helmet"]))
    if slot_key in WEAPON_SLOT_KEYS:
        pob_slot = resolve_pob_slot_name(slot_key)
        cat = (weapon_category or "").strip()
        if not cat and equipped_slots and pob_slot in equipped_slots:
            cat = equipped_slots[pob_slot].get("weapon_category", "")
        if not cat and equipped_slots and slot_key in equipped_slots:
            cat = equipped_slots[slot_key].get("weapon_category", "")
        if not cat and is_weapon_set2_slot(slot_key) and equipped_slots and "Weapon 1 Swap" in equipped_slots:
            cat = equipped_slots["Weapon 1 Swap"].get("weapon_category", "")
        if not cat and equipped_slots and "Weapon 1" in equipped_slots:
            cat = equipped_slots["Weapon 1"].get("weapon_category", "")
        if not cat:
            cat = "weapon.bow" if slot_key == "Weapon 1" else "weapon.dagger"
        cls_name, p_base = CATEGORY_TO_CLASS_AND_BASE.get(cat, ("Bows", "Shortbow"))
        base_spec["category"] = cat
        base_spec["item_class"] = cls_name
        base_spec["probe_base"] = p_base
    return base_spec


def _select_slot_result(compare_res, target_slot_key, target_pob_slot=""):
    """Seleciona o resultado exato do slot pedido em comparações multi-slot (ex: Ring 1 vs 2, Weapon Set 2, Jewel #1..N)."""
    slots = (compare_res or {}).get("slots") or []
    if not slots:
        return None
    pob_slot = (target_pob_slot or "").strip() or resolve_pob_slot_name(target_slot_key)
    p_low = (pob_slot or "").strip().lower()
    t_low = (target_slot_key or "").strip().lower()
    # Para 'Jewel #2', também casa com 'Socket #2' (label oficial do PoB2)
    socket_alias = ""
    if t_low.startswith("jewel #"):
        socket_alias = "socket #" + t_low.split("#", 1)[1].strip()
    # 1. Match exato em slot_name (distingue 'Weapon 1 Swap' vs 'Weapon 2 Swap' e 'Jewel 42747' vs 'Jewel 25809')
    for sl in slots:
        sname = (sl.get("slot_name") or "").strip().lower()
        if sname and sname in (p_low, t_low):
            return sl
    # 2. Match em slot_label (ex: 'Socket #2', 'Weapon 1', 'Weapon 2')
    fallback_lbl = "weapon 1" if target_slot_key == "Weapon 1 (Set 2)" else ("weapon 2" if target_slot_key == "Weapon 2 (Set 2)" else (socket_alias or t_low))
    for sl in slots:
        lbl = (sl.get("slot_label") or sl.get("slot_name") or "").strip().lower()
        if lbl in (t_low, p_low, fallback_lbl):
            return sl
    return slots[0]


def _score_slot_delta(slot_res, objective):
    if not slot_res:
        return -999999.0, 0.0, 0.0
    ehp_pct = float((slot_res.get("ehp") or {}).get("pct") or 0.0)
    dps_pct = float((slot_res.get("primary_dps") or {}).get("pct") or 0.0)
    if objective == "dps":
        score = dps_pct + (ehp_pct * 0.08)
    elif objective == "balanced":
        score = (dps_pct * 0.50) + (ehp_pct * 0.50)
    else:  # ehp
        score = ehp_pct + (dps_pct * 0.08)
    return score, ehp_pct, dps_pct


def _probe_applies_to_slot(applies_to, slot_key, category):
    is_jewel = (category == "jewel")
    if applies_to == "jewel":
        return is_jewel
    if is_jewel:
        return False

    is_weapon_cat = category.startswith("weapon.")
    is_caster_weapon = category in ("weapon.wand", "weapon.staff", "weapon.sceptre", "armour.focus")
    is_armour = category.startswith("armour.") and category != "armour.quiver"
    is_jewellery = category.startswith("accessory.") or category == "armour.quiver"

    if applies_to == "all_non_weapon":
        return not is_weapon_cat
    if applies_to == "armour":
        return is_armour
    if applies_to == "jewellery":
        return is_jewellery
    if applies_to == "chest_amulet":
        return slot_key in ("Body Armour", "Amulet") or category == "weapon.sceptre"
    if applies_to == "gloves_ring":
        return slot_key in ("Gloves", "Ring 1", "Ring 2") or category == "armour.quiver"
    if applies_to == "amulet_focus":
        return slot_key == "Amulet" or category == "armour.focus"
    if applies_to == "amulet":
        return slot_key == "Amulet"
    if applies_to == "amulet_gloves":
        return slot_key in ("Amulet", "Gloves")
    if applies_to == "amulet_quiver":
        return slot_key == "Amulet" or category == "armour.quiver"
    if applies_to == "amulet_helmet":
        return slot_key in ("Amulet", "Helmet")
    if applies_to == "weapon":
        return is_weapon_cat
    if applies_to == "caster_weapon":
        return is_caster_weapon
    if applies_to == "sceptre_weapon":
        return category == "weapon.sceptre"
    if applies_to == "attack_weapon":
        return is_weapon_cat and not is_caster_weapon
    if applies_to == "melee_weapon":
        return category in (
            "weapon.dagger", "weapon.claw", "weapon.onesword", "weapon.twosword",
            "weapon.oneaxe", "weapon.twoaxe", "weapon.onemace", "weapon.twomace",
            "weapon.warstaff", "weapon.spear", "weapon.flail", "weapon.talisman",
        )
    if applies_to == "ranged_weapon":
        return category in ("weapon.bow", "weapon.crossbow", "weapon.spear")
    return False


def probe_slot_stat_weights(engine, slot_key, objective="ehp", slot_spec=None, target_pob_slot=""):
    """
    Usa o motor real do PoB2 para medir o ganho marginal de cada stat na build do jogador
    naquele slot (em ~150-250ms), descobrindo exatamente quais stats buscar no Trade2!
    """
    spec = slot_spec or SLOT_MAP.get(slot_key, SLOT_MAP["Helmet"])
    item_class = spec["item_class"]
    probe_base = spec["probe_base"]
    category = spec["category"]

    def _make_probe_item(mod_line=None):
        lines = [
            f"Item Class: {item_class}",
            "Rarity: Rare",
            "Probe Item",
            probe_base,
            "--------",
            "Item Level: 75",
        ]
        if mod_line:
            lines.append("--------")
            lines.append(mod_line)
        return "\n".join(lines) + "\n"

    base_res = _select_slot_result(engine.compare_item(_make_probe_item(None)), slot_key, target_pob_slot=target_pob_slot)
    base_score, base_ehp, base_dps = _score_slot_delta(base_res, objective)

    weights = []
    for label, mod_line, stat_id, min_req, sort_hint, applies_to in STAT_PROBES:
        if not _probe_applies_to_slot(applies_to, slot_key, category):
            continue
        res = _select_slot_result(engine.compare_item(_make_probe_item(mod_line)), slot_key, target_pob_slot=target_pob_slot)
        sc, ehp_p, dps_p = _score_slot_delta(res, objective)
        gain_score = sc - base_score
        gain_ehp = ehp_p - base_ehp
        gain_dps = dps_p - base_dps
        if gain_score > 0.05:
            weights.append({
                "label": label,
                "stat_id": stat_id,
                "min_req": min_req,
                "sort_hint": sort_hint,
                "gain_score": round(gain_score, 3),
                "gain_ehp": round(gain_ehp, 2),
                "gain_dps": round(gain_dps, 2),
            })

    weights.sort(key=lambda w: w["gain_score"], reverse=True)
    return weights


def _extract_direct_stat_filters(item_obj, max_stats=4):
    """
    Extrai até `max_stats` filtros exatos (`id` + `min`/`max` quando valor único) diretamente dos
    modificadores retornados pelo `/fetch` da Trade2 (`hash` + `description` ou `extended.hashes`),
    garantindo que 'Abrir Este Item no Trade2' aponte para O ITEM EXATO mesmo em vendedores
    com 50-100 joias/itens iguais no mesmo preço (abas de dump de 1 Chaos)!
    """
    if not isinstance(item_obj, dict):
        return []
    out = []
    seen = set()

    for field in ("explicitMods", "desecratedMods", "fracturedMods", "craftedMods"):
        for mod in item_obj.get(field) or []:
            if not isinstance(mod, dict):
                continue
            raw_hash = (mod.get("hash") or "").strip()
            if not raw_hash:
                continue
            sid = raw_hash[5:] if raw_hash.startswith("stat.") else raw_hash
            if not sid or sid in seen:
                continue
            # Evita hashes de pseudo/enchant estranhos que possam rejeitar na query direta
            if not sid.startswith(("explicit.", "desecrated.", "fractured.", "crafted.", "implicit.")):
                continue
            seen.add(sid)

            desc = clean_poe2_markup(mod.get("description") or "")
            nums = re.findall(r"(?<![A-Za-z0-9_])(\d+(?:\.\d+)?)", desc)
            flt = {"id": sid}
            # Quando o mod tem exatamente 1 número claro (ex: "16% increased Critical Damage Bonus"), trava min=max!
            if len(nums) == 1:
                try:
                    v = float(nums[0])
                    v_clean = v if (v % 1) else int(v)
                    flt["value"] = {"min": v_clean, "max": v_clean}
                except Exception:
                    pass
            out.append(flt)
            if len(out) >= max_stats:
                return out

    # Fallback: se os mods vieram como strings simples, usa `extended.hashes`
    if not out:
        hashes_obj = ((item_obj.get("extended") or {}).get("hashes") or {})
        for domain in ("explicit", "desecrated", "fractured"):
            for pair in hashes_obj.get(domain) or []:
                if isinstance(pair, (list, tuple)) and pair and isinstance(pair[0], str):
                    sid = pair[0].strip()
                    if sid and sid not in seen:
                        seen.add(sid)
                        out.append({"id": sid})
                        if len(out) >= max_stats:
                            return out
    return out


def _format_age(iso_str):
    if not iso_str:
        return ""
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        delta = max(0, int((datetime.now(timezone.utc) - dt).total_seconds()))
        if delta < 60:
            return f"{delta}s"
        if delta < 3600:
            return f"{delta // 60}m"
        if delta < 86400:
            return f"{delta // 3600}h"
        return f"{delta // 86400}d"
    except Exception:
        return ""


def _format_listing_price(price_obj):
    if not isinstance(price_obj, dict):
        return "—", 0.0, ""
    amt = float(price_obj.get("amount") or 0.0)
    curr = (price_obj.get("currency") or "").strip().lower()
    if amt <= 0 or not curr:
        return "—", 0.0, ""
    amt_str = f"{amt:g}"
    short = {"exalted": "Ex", "divine": "Div", "chaos": "Chaos", "alch": "Alch", "regal": "Regal"}.get(curr, curr.capitalize())
    return f"{amt_str} {short}", amt, curr


def _make_base_filters_dict(
    category,
    currency="exalted",
    max_price=5,
    max_level=None,
    armour_base_type="",
    rarity_filter="",
    corrupted_mode="any",
    min_ilvl=None,
    min_sockets=None,
    extra_equip_filters=None,
):
    type_f = {
        "category": {"option": category},
    }
    rf = (rarity_filter or "").strip().lower()
    if rf in ("unique", "nonunique", "rare", "magic", "normal"):
        type_f["rarity"] = {"option": rf}
    if min_ilvl is not None and int(min_ilvl) > 0:
        type_f["ilvl"] = {"min": int(min_ilvl)}

    filters_dict = {
        "type_filters": {
            "filters": type_f,
        },
        "trade_filters": {
            "filters": {
                "collapse": {"option": "true"},
            }
        },
    }
    cm = (corrupted_mode or "any").strip().lower()
    if cm in ("true", "false"):
        filters_dict["misc_filters"] = {"filters": {"corrupted": {"option": cm}}}

    eq_base, _ = _build_armour_base_equip_filters(category, armour_base_type)
    for ek, ev in (extra_equip_filters or {}).items():
        if not ek or not isinstance(ev, dict):
            continue
        if ek in eq_base and isinstance(eq_base[ek], dict):
            merged = dict(eq_base[ek])
            for mk, mv in ev.items():
                if mk == "min" and "min" in merged:
                    merged["min"] = max(merged["min"], mv)
                elif mk == "max" and "max" in merged:
                    merged["max"] = min(merged["max"], mv)
                else:
                    merged[mk] = mv
            eq_base[ek] = merged
        else:
            eq_base[ek] = dict(ev)
    if min_sockets is not None and int(min_sockets) > 0:
        eq_base["total_augment_sockets"] = {"min": int(min_sockets)}
    if eq_base:
        filters_dict["equipment_filters"] = {"filters": eq_base}
    if max_price is not None and float(max_price) > 0:
        filters_dict["trade_filters"]["filters"]["price"] = {
            "option": currency,
            "max": float(max_price) if float(max_price) % 1 else int(max_price),
        }
    if max_level is not None and int(max_level) > 0 and category != "jewel":
        filters_dict["req_filters"] = {
            "filters": {
                "lvl": {"max": int(max_level)},
            }
        }
    return filters_dict


def _normalize_req_mod_ids(raw_id):
    """Aceita tanto string única ('explicit.stat_...') quanto tupla/lista de IDs equivalentes."""
    if isinstance(raw_id, (list, tuple, set)):
        return [str(x).strip() for x in raw_id if x and str(x).strip()]
    s = str(raw_id or "").strip()
    return [s] if s else []


def _build_trade2_upgrade_query(
    category,
    probed_weights,
    currency="exalted",
    max_price=5,
    max_level=None,
    instant_buyout=True,
    min_count=2,
    required_mods=None,
    extra_and_filters=None,
    sort_override=None,
    armour_base_type="",
    rarity_filter="",
    corrupted_mode="any",
    min_ilvl=None,
    min_sockets=None,
    extra_equip_filters=None,
    item_base_type="",
):
    """
    Constrói uma query 100% compatível com a API pública (sem POESESSID!) da Trade2:
    combina filtros obrigatórios do usuário (`required_mods`, incluindo multi-ID OR para
    Mana/Life Leech e Regen), raridade (`unique` / `nonunique`), base defensiva
    (`armour_base_type`, ex: Evasion + ES), Corrupted, iLvl mín. e Sockets mín. + `count` / `and` com os top stats detectados pelo PoB2!
    """
    filters_dict = _make_base_filters_dict(
        category,
        currency=currency,
        max_price=max_price,
        max_level=max_level,
        armour_base_type=armour_base_type,
        rarity_filter=rarity_filter,
        corrupted_mode=corrupted_mode,
        min_ilvl=min_ilvl,
        min_sockets=min_sockets,
        extra_equip_filters=extra_equip_filters,
    )

    and_filters = []
    or_blocks = []
    and_ids = set()
    for rm in (required_mods or []):
        ids_list = _normalize_req_mod_ids(rm.get("id"))
        if not ids_list:
            continue
        val_min = rm.get("min")
        min_obj = None
        if val_min is not None and float(val_min) > 0:
            min_obj = {"min": float(val_min) if float(val_min) % 1 else int(val_min)}

        if len(ids_list) == 1:
            sid = ids_list[0]
            if sid in and_ids:
                continue
            entry = {"id": sid}
            if min_obj is not None:
                entry["value"] = dict(min_obj)
            and_filters.append(entry)
            and_ids.add(sid)
        else:
            # Multi-ID equivalente (ex: Mana Leech em Anéis/Luvas OU Armas OU Implícito) -> bloco count >= 1 (OR)
            sub_filters = []
            for sid in ids_list:
                entry = {"id": sid}
                if min_obj is not None:
                    entry["value"] = dict(min_obj)
                sub_filters.append(entry)
                and_ids.add(sid)
            or_blocks.append({"type": "count", "value": {"min": 1}, "filters": sub_filters})

    for ef in (extra_and_filters or []):
        sid = (ef.get("id") or "").strip()
        if not sid or sid in and_ids:
            continue
        and_filters.append(ef)
        and_ids.add(sid)

    # Seleciona os top 8 stats com stat_id válido (que já não estejam no bloco `and`/`or`) para o bloco `count`
    stat_filters = []
    seen_ids = set(and_ids)
    for w in probed_weights:
        sid = w.get("stat_id") or ""
        if not sid or sid in seen_ids:
            continue
        seen_ids.add(sid)
        raw_min = int(w.get("min_req") or 1)
        if max_level and int(max_level) < 55 and raw_min > 5:
            raw_min = max(1, int(raw_min * 0.65))
        stat_filters.append({"id": sid, "value": {"min": raw_min}})
        if len(stat_filters) >= 8:
            break

    # Escolhe a melhor ordenação (`es`, `ar`, `ev`, `pdps`, `edps`, `dps`, `crit`, `aps`, `stat.<top>`, ou `price: desc`)
    if sort_override:
        sort_obj = dict(sort_override)
    else:
        sort_obj = {"price": "desc"}
        if probed_weights:
            top_hint = probed_weights[0].get("sort_hint") or ""
            if top_hint in ("es", "ar", "ev", "pdps", "edps", "dps", "crit", "aps"):
                sort_obj = {top_hint: "desc"}
            elif top_hint.startswith("stat."):
                sort_obj = {top_hint: "desc"}
        elif category.startswith("weapon."):
            sort_obj = {"dps": "desc"}

    stats_blocks = []
    if and_filters:
        stats_blocks.append({"type": "and", "filters": and_filters})
    stats_blocks.extend(or_blocks)
    if min_count > 0 and len(stat_filters) >= min_count:
        stats_blocks.append({"type": "count", "value": {"min": min_count}, "filters": stat_filters})
    if not stats_blocks:
        stats_blocks = [{"type": "and", "filters": []}]

    query_obj = {
        "status": {"option": "securable" if instant_buyout else "online"},
        "filters": filters_dict,
        "stats": stats_blocks,
    }
    if item_base_type and str(item_base_type).strip():
        query_obj["type"] = str(item_base_type).strip()
    return query_obj, sort_obj


def _build_multi_angle_plans(
    category,
    probed_weights,
    objective,
    max_level=None,
    required_mods=None,
    armour_base_type="",
    rarity_mode="all",
    equipped_slot_info=None,
):
    """
    Monta 3 ângulos complementares calibrados pelo item atualmente equipado na build
    (ex: piso dinâmico de Ele Res, Life e Defesa base) + ângulo dedicado de Itens Únicos,
    evitando que orçamentos maiores inundem o top 10 com itens de defesa alta mas sem resistências!
    """
    rmode = (rarity_mode or "all").strip().lower()
    if rmode not in ("all", "unique", "rare"):
        rmode = "all"

    is_weapon = category.startswith("weapon.")
    is_armour = category.startswith("armour.") and category != "armour.quiver"
    has_req = bool(required_mods)
    eq_stats = (equipped_slot_info or {}).get("stats") or {}
    eq_life = int(eq_stats.get("life") or 0)
    eq_res = int(eq_stats.get("ele_res") or 0)

    # Identifica os top 2 tipos de defesa que realmente ajudam esta build (respeitando a Base Defesa escolhida!)
    _, forced_sorts = _build_armour_base_equip_filters(category, armour_base_type)
    def_sorts = []
    for w in probed_weights:
        h = w.get("sort_hint") or ""
        if h in ("ev", "ar", "es") and h not in def_sorts:
            if not forced_sorts or h in forced_sorts:
                def_sorts.append(h)
    for fs in forced_sorts:
        if fs not in def_sorts:
            def_sorts.append(fs)
    if not def_sorts and is_armour:
        def_sorts = ["ev", "ar"]

    # Modo "Somente Únicos": 2 ângulos complementares dedicados 100% a Uniques (valor alto no orçamento + destaque de stat/baratos)
    if rmode == "unique":
        sec_sort = {"dps": "desc"} if is_weapon else ({def_sorts[0]: "desc"} if (is_armour and def_sorts) else {"price": "asc"})
        return [
            {
                "min_count": 0,
                "extra_and": [],
                "sort": {"price": "desc"},
                "limit": 16,
                "rarity_filter": "unique",
                "is_unique_angle": True,
                "dedupe_unique_names": True,
                "max_fetch_chunks": 3,
            },
            {
                "min_count": 0,
                "extra_and": [],
                "sort": sec_sort,
                "limit": 12,
                "rarity_filter": "unique",
                "is_unique_angle": True,
                "dedupe_unique_names": True,
                "max_fetch_chunks": 2,
            },
        ]

    life_wants = any(w.get("label") == "Life" and w.get("gain_ehp", 0) > 1.0 for w in probed_weights)
    res_wants = any("Res" in (w.get("label") or "") and w.get("gain_ehp", 0) > 1.0 for w in probed_weights)

    is_chest = (category == "armour.chest")
    if not max_level or int(max_level) >= 52:
        life_floor = 110 if is_chest else 85
        res_floor = 60 if is_chest else 50
    else:
        life_floor = 70 if is_chest else 55
        res_floor = 40 if is_chest else 35
    if has_req:
        # Quando o usuário exige mod raro (ex: Spirit >= 35), relaxa os pisos para não zerar o pool
        life_floor = int(life_floor * 0.65)
        res_floor = int(res_floor * 0.65)

    # Pisos dinâmicos ancorados no item equipado (evita perder 70%+ de resistência ao subir o orçamento!)
    smart_life_floor = life_floor
    if eq_life > 0 and life_wants:
        life_cap = 175 if is_chest else 140
        smart_life_floor = max(life_floor, min(life_cap, int(eq_life * (0.45 if has_req else 0.58))))
    smart_res_floor = res_floor
    if eq_res > 0 and res_wants:
        smart_res_floor = max(res_floor, min(115, int(eq_res * (0.55 if has_req else 0.72))))

    rare_angle_lim = 8 if rmode == "all" else 10
    plans = []
    if category == "jewel":
        # Joias da árvore: 3 ângulos complementares (top stat #1 c/ 3+ mods, top stat #2 c/ 3+ mods, e 2+ mods ordenados por preço)
        stat_sorts = [
            w["sort_hint"] for w in probed_weights
            if (w.get("sort_hint") or "").startswith("stat.")
        ]
        s1 = {stat_sorts[0]: "desc"} if stat_sorts else {"price": "desc"}
        s2 = {stat_sorts[1]: "desc"} if len(stat_sorts) >= 2 else {"price": "desc"}
        mc_hi = 2 if has_req else 3
        mc_lo = 1 if has_req else 2
        plans.append({"min_count": mc_hi, "extra_and": [], "sort": s1, "limit": rare_angle_lim})
        plans.append({"min_count": mc_hi, "extra_and": [], "sort": s2, "limit": rare_angle_lim})
        plans.append({"min_count": mc_lo, "extra_and": [], "sort": {"price": "desc"}, "limit": rare_angle_lim})
    elif is_weapon and category in ("weapon.wand", "weapon.staff", "weapon.sceptre"):
        stat_sorts = [
            w["sort_hint"] for w in probed_weights
            if (w.get("sort_hint") or "").startswith("stat.")
        ]
        s1 = {stat_sorts[0]: "desc"} if stat_sorts else {"price": "desc"}
        s2 = {stat_sorts[1]: "desc"} if len(stat_sorts) >= 2 else {"price": "desc"}
        plans.append({"min_count": 3, "extra_and": [], "sort": s1, "limit": rare_angle_lim})
        plans.append({"min_count": 2, "extra_and": [], "sort": s2, "limit": rare_angle_lim})
        plans.append({"min_count": 2, "extra_and": [], "sort": {"price": "desc"}, "limit": rare_angle_lim})
    elif is_weapon:
        phys_gain = next((float(w.get("gain_score") or 0.0) for w in probed_weights if w.get("label") == "Phys DPS"), 0.0)
        ele_gain = next((float(w.get("gain_score") or 0.0) for w in probed_weights if w.get("label") == "Ele DPS"), 0.0)
        # Detecta se +Lvl Skills (Melee ou Projectile) realmente escala a build (multiplicador invisível no sheet DPS!)
        skill_lvl_probe = next(
            (w for w in probed_weights if w.get("label") in ("+Lvl Melee Skills", "+Lvl Projectile Skills") and float(w.get("gain_score") or 0.0) >= 2.0),
            None,
        )
        if ele_gain >= phys_gain * 0.40:
            # Build híbrida ou elemental:
            # Ângulo 1: DPS bruto máximo no orçamento (min_count=0 para NUNCA excluir armas com Flat Elemental/Físico monstro!)
            primary_dps_sort = "edps" if phys_gain < ele_gain * 0.35 else "dps"
            plans.append({"min_count": 0, "extra_and": [], "sort": {primary_dps_sort: "desc"}, "limit": 20, "max_fetch_chunks": 2})
            # Ângulo 2: Especialista em +Lvl Skills (maior multiplicador invisível no sheet DPS!) + maior DPS
            if skill_lvl_probe:
                lvl_min = 2 if (not max_level or int(max_level) >= 36) else 1
                plans.append({
                    "min_count": 0,
                    "extra_and": [{"id": skill_lvl_probe["stat_id"], "value": {"min": lvl_min}}],
                    "sort": {primary_dps_sort: "desc"},
                    "limit": 10,
                    "max_fetch_chunks": 1,
                })
            else:
                plans.append({"min_count": 2, "extra_and": [], "sort": {primary_dps_sort: "desc"}, "limit": 10, "max_fetch_chunks": 1})
            plans.append({"min_count": 1, "extra_and": [], "sort": {"dps": "desc"}, "limit": 10, "max_fetch_chunks": 1})
        else:
            # Build puramente física (ex: Bleed / Brutality)
            plans.append({"min_count": 0, "extra_and": [], "sort": {"pdps": "desc"}, "limit": 20, "max_fetch_chunks": 2})
            if skill_lvl_probe:
                lvl_min = 2 if (not max_level or int(max_level) >= 36) else 1
                plans.append({
                    "min_count": 0,
                    "extra_and": [{"id": skill_lvl_probe["stat_id"], "value": {"min": lvl_min}}],
                    "sort": {"pdps": "desc"},
                    "limit": 10,
                    "max_fetch_chunks": 1,
                })
            else:
                plans.append({"min_count": 2, "extra_and": [], "sort": {"pdps": "desc"}, "limit": 10, "max_fetch_chunks": 1})
            plans.append({"min_count": 1, "extra_and": [], "sort": {"pdps": "desc"}, "limit": 10, "max_fetch_chunks": 1})
    elif is_armour and objective in ("ehp", "balanced"):
        prim_def = def_sorts[0]
        eq_prim_def = int(eq_stats.get(prim_def) or 0)
        def_floor_80 = max(1, int(eq_prim_def * (0.60 if has_req else 0.80))) if eq_prim_def > 0 else 0
        def_floor_95 = max(1, int(eq_prim_def * (0.70 if has_req else 0.95))) if eq_prim_def > 0 else 0

        if life_wants and res_wants:
            combo_smart = [
                {"id": "pseudo.pseudo_total_life", "value": {"min": smart_life_floor}},
                {"id": "pseudo.pseudo_total_elemental_resistance", "value": {"min": smart_res_floor}},
            ]
            combo_base = [
                {"id": "pseudo.pseudo_total_life", "value": {"min": life_floor}},
                {"id": "pseudo.pseudo_total_elemental_resistance", "value": {"min": res_floor}},
            ]
            # Ângulo 1: Alta Defesa #1 preservando Life + Ele Res compatíveis com o item equipado
            p1 = {"min_count": 0, "extra_and": combo_smart, "sort": {prim_def: "desc"}, "limit": rare_angle_lim}
            if smart_life_floor > life_floor or smart_res_floor > res_floor:
                p1["relaxed_extra_and"] = combo_base
            plans.append(p1)

            # Ângulo 2: Defesa #2 (se armadura híbrida) OU Especialista em Resistência Elemental c/ Defesa #1 + Life
            if len(def_sorts) >= 2:
                p2 = {"min_count": 0, "extra_and": combo_smart, "sort": {def_sorts[1]: "desc"}, "limit": rare_angle_lim}
                if smart_life_floor > life_floor or smart_res_floor > res_floor:
                    p2["relaxed_extra_and"] = combo_base
                plans.append(p2)
            else:
                p2 = {
                    "min_count": 0,
                    "extra_and": [{"id": "pseudo.pseudo_total_life", "value": {"min": max(50, int(smart_life_floor * 0.78))}}],
                    "sort": {"stat.pseudo.pseudo_total_elemental_resistance": "desc"},
                    "limit": rare_angle_lim,
                }
                if def_floor_80 > 0:
                    p2["extra_equip_filters"] = {prim_def: {"min": def_floor_80}}
                plans.append(p2)

            # Ângulo 3: Especialista em Life alta c/ Defesa #1 sólida + Ele Res (captura upgrades balanceados de 5-10 Ex!)
            if def_floor_95 > 0:
                p3 = {
                    "min_count": 0,
                    "extra_and": [{"id": "pseudo.pseudo_total_elemental_resistance", "value": {"min": max(res_floor, int(smart_res_floor * 0.85))}}],
                    "extra_equip_filters": {prim_def: {"min": def_floor_95}},
                    "sort": {"stat.pseudo.pseudo_total_life": "desc"},
                    "limit": rare_angle_lim,
                }
                p3["relaxed_extra_and"] = [{"id": "pseudo.pseudo_total_elemental_resistance", "value": {"min": res_floor}}]
                plans.append(p3)
            else:
                plans.append({
                    "min_count": 0,
                    "extra_and": combo_smart,
                    "sort": {"stat.pseudo.pseudo_total_elemental_resistance": "desc"} if len(def_sorts) >= 2 else {"stat.pseudo.pseudo_total_life": "desc"},
                    "limit": rare_angle_lim,
                })
        elif res_wants:
            # Builds sem Life (ex: Chaos Inoculation / Pure ES): prioriza ES/Defesa + Ele Res alta
            p1 = {
                "min_count": 0,
                "extra_and": [{"id": "pseudo.pseudo_total_elemental_resistance", "value": {"min": smart_res_floor}}],
                "sort": {prim_def: "desc"},
                "limit": rare_angle_lim,
            }
            if smart_res_floor > res_floor:
                p1["relaxed_extra_and"] = [{"id": "pseudo.pseudo_total_elemental_resistance", "value": {"min": res_floor}}]
            plans.append(p1)
            p2 = {
                "min_count": 0,
                "extra_and": [],
                "sort": {"stat.pseudo.pseudo_total_elemental_resistance": "desc"},
                "limit": rare_angle_lim,
            }
            if def_floor_80 > 0:
                p2["extra_equip_filters"] = {prim_def: {"min": def_floor_80}}
            plans.append(p2)
            plans.append({"min_count": 2, "extra_and": [], "sort": {prim_def: "desc"}, "limit": rare_angle_lim})
        else:
            plans.append({"min_count": 2, "extra_and": [], "sort": {prim_def: "desc"}, "limit": rare_angle_lim})
            if len(def_sorts) >= 2:
                plans.append({"min_count": 2, "extra_and": [], "sort": {def_sorts[1]: "desc"}, "limit": rare_angle_lim})
    else:
        # Joias (Amulet, Rings, Belt, Quiver) ou DPS em Armaduras/Luvas
        stat_sorts = []
        for w in probed_weights:
            h = w.get("sort_hint") or ""
            if (h.startswith("stat.") or h in ("ev", "ar", "es")) and h not in stat_sorts:
                stat_sorts.append(h)
        top_stat_sort = {stat_sorts[0]: "desc"} if stat_sorts else {"price": "desc"}
        second_stat_sort = {stat_sorts[1]: "desc"} if len(stat_sorts) >= 2 else top_stat_sort

        if objective in ("ehp", "balanced") and (life_wants or res_wants):
            j_life = max(40, int(life_floor * 0.60))
            j_res = max(30, int(res_floor * 0.85))
            if eq_life > 0 and life_wants:
                j_life = max(j_life, min(115, int(eq_life * (0.45 if has_req else 0.58))))
            if eq_res > 0 and res_wants:
                j_res = max(j_res, min(105, int(eq_res * (0.50 if has_req else 0.68))))
            combo_and = []
            if life_wants:
                combo_and.append({"id": "pseudo.pseudo_total_life", "value": {"min": j_life}})
            if res_wants:
                combo_and.append({"id": "pseudo.pseudo_total_elemental_resistance", "value": {"min": j_res}})

            # Ângulo 1: Resistência Elemental total no topo + Life (pega joias tri-res/all-res!)
            if res_wants:
                plans.append({"min_count": 0, "extra_and": combo_and, "sort": {"stat.pseudo.pseudo_total_elemental_resistance": "desc"}, "limit": rare_angle_lim})
            # Ângulo 2: Defesa Global de Amuleto (% Evasion / % Armour / % ES) + Life + Ele Res (pega Torment Pendant e superiores!)
            global_def_probe = next(
                (w for w in probed_weights if w.get("label") in ("% Evasion", "% Armour", "% Energy Shield", "% Max Life") and float(w.get("gain_ehp") or 0.0) >= 1.5),
                None,
            )
            if global_def_probe:
                def_and = []
                if life_wants:
                    def_and.append({"id": "pseudo.pseudo_total_life", "value": {"min": j_life}})
                if res_wants:
                    def_and.append({"id": "pseudo.pseudo_total_elemental_resistance", "value": {"min": max(48, j_res)}})
                def_and.append({"id": global_def_probe["stat_id"], "value": {"min": int(global_def_probe.get("min_req") or 20)}})
                plans.append({"min_count": 0, "extra_and": def_and, "sort": {global_def_probe["sort_hint"]: "desc"}, "limit": rare_angle_lim})
            else:
                plans.append({"min_count": 2, "extra_and": combo_and, "sort": {"stat.pseudo.pseudo_total_life": "desc"} if life_wants else top_stat_sort, "limit": rare_angle_lim})
            # Ângulo 3: Equilibrado com foco em DPS real do slot (+Lvl Skills / Crit / Flat em Anéis) ou Life alta se EHP puro
            dps_skill_probe = next(
                (w for w in probed_weights if float(w.get("gain_dps") or 0.0) >= 2.0 and w.get("stat_id")),
                None,
            )
            if objective == "balanced" and dps_skill_probe:
                dps_and = [{"id": dps_skill_probe["stat_id"], "value": {"min": int(dps_skill_probe.get("min_req") or 1)}}]
                if res_wants and not has_req:
                    dps_and.append({"id": "pseudo.pseudo_total_elemental_resistance", "value": {"min": max(25, int(j_res * 0.75))}})
                sort_a3 = {"stat.pseudo.pseudo_total_elemental_resistance": "desc"} if (res_wants and not has_req) else {"price": "desc"}
                plans.append({"min_count": 0, "extra_and": dps_and, "sort": sort_a3, "limit": rare_angle_lim})
            else:
                plans.append({"min_count": 0, "extra_and": combo_and, "sort": {"stat.pseudo.pseudo_total_life": "desc"} if life_wants else top_stat_sort, "limit": rare_angle_lim})
        else:
            # DPS puro em Joias / Luvas / Quiver
            plans.append({"min_count": 3, "extra_and": [], "sort": top_stat_sort, "limit": rare_angle_lim})
            plans.append({"min_count": 2, "extra_and": [], "sort": second_stat_sort, "limit": rare_angle_lim})
            plans.append({"min_count": 1, "extra_and": [], "sort": top_stat_sort, "limit": rare_angle_lim})

    # Marca os planos de Raros com `nonunique` para não desperdiçar cota duplicando Únicos
    for p in plans:
        p.setdefault("rarity_filter", "nonunique")
        p.setdefault("is_unique_angle", False)

    # No modo "Todos (Raros + Únicos)", acrescenta 1 ângulo dedicado a Únicos (respeita preço, nível, base e mods exigidos!)
    if rmode == "all":
        plans.append({
            "min_count": 0,
            "extra_and": [],
            "sort": {"price": "desc"},
            "limit": 6,
            "rarity_filter": "unique",
            "is_unique_angle": True,
            "dedupe_unique_names": True,
            "max_fetch_chunks": 2,
        })

    return plans


def _execute_upgrade_trade2_search(
    league,
    query_obj,
    sort_obj,
    max_candidates=10,
    seen_ids=None,
    dedupe_unique_names=False,
    max_per_unique_name=2,
    max_fetch_chunks=1,
):
    wait_for_trade2_pacing(endpoint="search")
    lq = urllib.parse.quote(league)
    search_url = f"{TRADE2_BASE}/search/poe2/{lq}"
    resp = _UPGRADE_SESSION.post(search_url, json={"query": query_obj, "sort": sort_obj}, timeout=12)
    _update_rate_limit_from_headers(resp.headers, endpoint="search")
    if resp.status_code == 429:
        ra = resp.headers.get("Retry-After")
        wait_s = register_trade2_rate_limit_ban(float(ra) if ra else 60.0)
        raise Trade2RateLimitError(wait_s)
    resp.raise_for_status()
    data = resp.json()

    already = seen_ids if seen_ids is not None else set()
    raw_ids = [i for i in (data.get("result") or []) if i not in already]
    total = int(data.get("total") or 0)
    qid = data.get("id") or ""
    if not raw_ids:
        return total, qid, []

    cap_chunks = max(1, min(int(max_fetch_chunks or 1), 2))
    if dedupe_unique_names:
        ids_pool = raw_ids[: min(max(max_candidates, cap_chunks * 10), cap_chunks * 10)]
    else:
        ids_pool = raw_ids[: min(max_candidates, cap_chunks * 10)]

    fetched = []
    unique_name_counts = {}
    # API Trade2 aceita até 10 IDs por chamada /fetch (bucket 'fetch' isolado de 'search'!)
    for i in range(0, len(ids_pool), 10):
        if len(fetched) >= max_candidates:
            break
        wait_for_trade2_pacing(endpoint="fetch")
        chunk = ids_pool[i:i + 10]
        fetch_url = f"{TRADE2_BASE}/fetch/{','.join(chunk)}?query={qid}"
        rf = _UPGRADE_SESSION.get(fetch_url, timeout=12)
        _update_rate_limit_from_headers(rf.headers, endpoint="fetch")
        if rf.status_code == 429:
            ra = rf.headers.get("Retry-After")
            wait_s = register_trade2_rate_limit_ban(float(ra) if ra else 60.0)
            raise Trade2RateLimitError(wait_s)
        rf.raise_for_status()
        chunk_res = rf.json().get("result") or []
        if dedupe_unique_names:
            for ent in chunk_res:
                item_obj = ent.get("item") or {}
                uname = clean_poe2_markup(item_obj.get("name") or item_obj.get("baseType") or "").lower()
                if uname:
                    cnt = unique_name_counts.get(uname, 0)
                    if cnt >= max_per_unique_name:
                        continue
                    unique_name_counts[uname] = cnt + 1
                fetched.append(ent)
                if len(fetched) >= max_candidates:
                    break
        else:
            fetched.extend(chunk_res)
        if len(fetched) < max_candidates and i + 10 < len(ids_pool):
            time.sleep(0.35)

    return total, qid, fetched[:max_candidates]


def search_and_rank_upgrades(
    engine,
    slot_key,
    league,
    objective="ehp",
    currency="exalted",
    max_price=5,
    max_level=None,
    instant_buyout=True,
    weapon_category="",
    armour_base_type="",
    rarity_mode="all",
    corrupted_mode="any",
    min_ilvl=None,
    min_sockets=None,
    equipped_slots=None,
    required_mods=None,
    max_candidates=26,
    progress_cb=None,
):
    """Wrapper seguro que alterna e restaura o Weapon Set 2 no PoB2 automaticamente quando necessário."""
    use_set2 = is_weapon_set2_slot(slot_key) and hasattr(engine, "set_weapon_set")
    if use_set2:
        engine.set_weapon_set(2)
    try:
        return _search_and_rank_upgrades_impl(
            engine=engine,
            slot_key=slot_key,
            league=league,
            objective=objective,
            currency=currency,
            max_price=max_price,
            max_level=max_level,
            instant_buyout=instant_buyout,
            weapon_category=weapon_category,
            armour_base_type=armour_base_type,
            rarity_mode=rarity_mode,
            corrupted_mode=corrupted_mode,
            min_ilvl=min_ilvl,
            min_sockets=min_sockets,
            equipped_slots=equipped_slots,
            required_mods=required_mods,
            max_candidates=max_candidates,
            progress_cb=progress_cb,
        )
    finally:
        if use_set2:
            try:
                engine.set_weapon_set("restore")
            except Exception:
                pass


def _search_and_rank_upgrades_impl(
    engine,
    slot_key,
    league,
    objective="ehp",
    currency="exalted",
    max_price=5,
    max_level=None,
    instant_buyout=True,
    weapon_category="",
    armour_base_type="",
    rarity_mode="all",
    corrupted_mode="any",
    min_ilvl=None,
    min_sockets=None,
    equipped_slots=None,
    required_mods=None,
    max_candidates=26,
    progress_cb=None,
):
    """
    Pipeline completo do PoB2 Upgrade Finder (governança rígida anti-429 + multi-ângulo PoB2-grade):
      1. Verifica cache (60s) e cota/cooldown real da GGG antes de bater na API
      2. Calcula os pesos reais de cada atributo na SUA build via PoB2 headless (~200ms)
      3. Executa busca inteligente de 20–30 candidatos no Trade2 (1–2 /search + 2–3 /fetch, igual/melhor que PoB2!)
      4. Simula todos os candidatos no PoB2 e devolve o ranking exato (+% EHP / +% Full DPS)
    """
    t0 = time.perf_counter()
    max_candidates = max(1, min(int(max_candidates or 26), 32))
    slot_spec = _resolve_slot_spec(slot_key, weapon_category=weapon_category, equipped_slots=equipped_slots)
    category = slot_spec["category"]
    req_list = [rm for rm in (required_mods or []) if rm and _normalize_req_mod_ids(rm.get("id"))]
    is_boots_slot = (slot_key or "").strip().lower() == "boots" or category == "armour.boots"
    effective_req_list = list(req_list)
    if is_boots_slot:
        has_ms = any(
            "explicit.stat_2250533757" in _normalize_req_mod_ids(rm.get("id"))
            for rm in effective_req_list
        )
        if not has_ms:
            effective_req_list.append({"id": "explicit.stat_2250533757", "min": 10})
    arm_base_key = (armour_base_type or "").strip().lower()
    rmode = (rarity_mode or "all").strip().lower()
    if rmode not in ("all", "unique", "rare"):
        rmode = "all"
    cmode = (corrupted_mode or "any").strip().lower()
    if cmode not in ("any", "true", "false"):
        cmode = "any"
    ilvl_min_val = int(min_ilvl) if (min_ilvl is not None and int(min_ilvl) > 0) else None
    sock_min_val = int(min_sockets) if (min_sockets is not None and int(min_sockets) > 0) else None

    pob_slot_name = resolve_pob_slot_name(slot_key)
    eq_slot_info = None
    if isinstance(equipped_slots, dict):
        eq_slot_info = equipped_slots.get(slot_key) or equipped_slots.get(pob_slot_name)
    target_pob_slot = (eq_slot_info or {}).get("pob_slot_name") or pob_slot_name
    jewel_base_filter = (weapon_category or "").strip() if is_jewel_slot(slot_key) else ""
    eq_sig = (
        target_pob_slot,
        jewel_base_filter,
        (eq_slot_info or {}).get("name", ""),
        (eq_slot_info or {}).get("base", ""),
        tuple(sorted(((eq_slot_info or {}).get("stats") or {}).items())),
        getattr(engine, "current_build_path", "") or "",
    )
    req_sig = tuple((tuple(_normalize_req_mod_ids(r.get("id"))), float(r.get("min") or 0)) for r in effective_req_list)

    # Cache curto (60s) para cliques repetidos nos mesmos parâmetros não gastarem cota da GGG
    cache_key = (
        eq_sig,
        slot_key,
        category,
        arm_base_key,
        rmode,
        cmode,
        int(ilvl_min_val or 0),
        int(sock_min_val or 0),
        league,
        objective,
        currency,
        float(max_price or 0),
        int(max_level or 0),
        bool(instant_buyout),
        req_sig,
    )
    cached = _UPGRADE_SEARCH_CACHE.get(cache_key)
    if cached and (time.time() - cached[0]) < _UPGRADE_CACHE_TTL_SEC:
        return cached[1]

    # Pool monotônico por build/filtros (sem max_price/currency): garante que subir o orçamento
    # (ex: 5 Ex -> 10 Ex) NUNCA perca um upgrade melhor já encontrado em orçamento menor!
    pool_key = (
        eq_sig,
        slot_key,
        category,
        arm_base_key,
        rmode,
        cmode,
        int(ilvl_min_val or 0),
        int(sock_min_val or 0),
        league,
        objective,
        int(max_level or 0),
        bool(instant_buyout),
        req_sig,
    )

    # Se o IP estiver em pausa de rate-limit da GGG (HTTP 429), aborta imediatamente sem estender o bloqueio!
    rem_ban = get_trade2_rate_limit_remaining()
    if rem_ban > 0:
        wait_str = format_rate_limit_wait(rem_ban)
        return {
            "ok": False,
            "rate_limited": True,
            "retry_after_sec": rem_ban,
            "error": f"Limite da API da GGG ativo (HTTP 429). Aguarde {wait_str} antes de buscar novamente (não clique de novo para não estender o tempo).",
        }

    if progress_cb:
        progress_cb(f"Calculando pesos da sua build para {slot_key} no PoB2...")
    probed_weights = probe_slot_stat_weights(
        engine,
        slot_key,
        objective=objective,
        slot_spec=slot_spec,
        target_pob_slot=target_pob_slot,
    )

    if progress_cb:
        top_lbls = ", ".join(w["label"] for w in probed_weights[:4]) or "Atributos gerais"
        base_lbl = f" | Base: {ARMOUR_BASE_LABEL_BY_KEY.get(arm_base_key, arm_base_key)}" if arm_base_key and _build_armour_base_equip_filters(category, arm_base_key)[0] else ""
        rar_lbl = f" | {RARITY_LABEL_BY_KEY.get(rmode, rmode)}" if rmode != "all" else " | Raros + Únicos"
        req_lbl = (" | Exigindo: " + ", ".join(f"{r.get('label', 'Mod')} ≥ {r.get('min', 1)}" for r in req_list)) if req_list else ""
        progress_cb(f"Busca multi-ângulo no Trade2 ({league}) • Pesos: {top_lbls}{base_lbl}{rar_lbl}{req_lbl}...")

    all_plans = _build_multi_angle_plans(
        category=category,
        probed_weights=probed_weights,
        objective=objective,
        max_level=max_level,
        required_mods=effective_req_list,
        armour_base_type=arm_base_key,
        rarity_mode=rmode,
        equipped_slot_info=eq_slot_info,
    )

    # Governança inteligente anti-429 (estilo PoB2 Fetch Pages: 2):
    # - Ângulo 1: 1 /search + até 2 /fetch (20 itens — 0 cota extra de /search!)
    # - Ângulo 2 (ex: +Lvl Melee/Spell Skills em armas ou Defesa #2 em armaduras): +1 /search (10 itens) quando cota >= 5
    # - Ângulo Únicos (modo 'all'): +1 /search (4–6 itens) somente quando cota >= 7
    plans = []
    non_uniq_plans = [p for p in all_plans if not p.get("is_unique_angle")]
    uniq_plans = [p for p in all_plans if p.get("is_unique_angle")]

    if non_uniq_plans:
        p1 = dict(non_uniq_plans[0])
        p1["limit"] = min(20, max_candidates)
        p1["max_fetch_chunks"] = 2
        plans.append(p1)
        if len(non_uniq_plans) >= 2 and max_candidates > 12:
            p2 = dict(non_uniq_plans[1])
            p2["limit"] = min(10, max(6, max_candidates - 16))
            p2["max_fetch_chunks"] = 1
            p2["_min_quota_needed"] = 5
            plans.append(p2)
    if rmode == "unique" and uniq_plans:
        up = dict(uniq_plans[0])
        up["limit"] = min(20, max_candidates)
        up["max_fetch_chunks"] = 2
        plans.append(up)
    elif rmode == "all" and uniq_plans:
        up = dict(uniq_plans[0])
        up["limit"] = min(6, max(4, max_candidates - 20))
        up["max_fetch_chunks"] = 1
        up["_min_quota_needed"] = 7
        plans.append(up)

    seen_ids = set()
    fetched_entries = []
    rare_entries_count = 0
    rare_cap = max(18, max_candidates - 6) if (rmode == "all" and uniq_plans) else max_candidates
    total_matched = 0
    primary_qid = ""
    rate_limit_hit = None

    for idx_p, plan in enumerate(plans):
        is_uniq = bool(plan.get("is_unique_angle"))
        if len(fetched_entries) >= max_candidates:
            break
        min_q = int(plan.get("_min_quota_needed") or 0)
        if idx_p > 0 and min_q > 0:
            q_stat = get_trade2_quota_status("search")
            if q_stat.get("cooldown_sec", 0) > 0 or q_stat.get("remaining", 0) < min_q:
                continue
        if not is_uniq and rare_entries_count >= rare_cap:
            continue

        q_obj, sort_obj = _build_trade2_upgrade_query(
            category=category,
            probed_weights=probed_weights,
            currency=currency,
            max_price=max_price,
            max_level=max_level,
            instant_buyout=instant_buyout,
            min_count=plan["min_count"],
            required_mods=effective_req_list,
            extra_and_filters=plan["extra_and"],
            sort_override=plan["sort"],
            armour_base_type=arm_base_key,
            rarity_filter=plan.get("rarity_filter", ""),
            corrupted_mode=cmode,
            min_ilvl=ilvl_min_val,
            min_sockets=sock_min_val,
            extra_equip_filters=plan.get("extra_equip_filters"),
            item_base_type=jewel_base_filter,
        )
        if not is_uniq:
            want_n = min(plan["limit"], rare_cap - rare_entries_count, max_candidates - len(fetched_entries))
        else:
            want_n = min(plan["limit"], max_candidates - len(fetched_entries))
        if want_n <= 0:
            continue

        try:
            tot, qid, chunk_entries = _execute_upgrade_trade2_search(
                league=league,
                query_obj=q_obj,
                sort_obj=sort_obj,
                max_candidates=want_n,
                seen_ids=seen_ids,
                dedupe_unique_names=bool(plan.get("dedupe_unique_names")),
                max_fetch_chunks=int(plan.get("max_fetch_chunks") or 2),
            )
            # Relaxa somente se retornou ZERO itens e ainda há cota livre
            if len(chunk_entries) == 0 and plan.get("relaxed_extra_and") and get_trade2_quota_status("search").get("remaining", 0) >= 3:
                q_rel, sort_rel = _build_trade2_upgrade_query(
                    category=category,
                    probed_weights=probed_weights,
                    currency=currency,
                    max_price=max_price,
                    max_level=max_level,
                    instant_buyout=instant_buyout,
                    min_count=plan["min_count"],
                    required_mods=effective_req_list,
                    extra_and_filters=plan["relaxed_extra_and"],
                    sort_override=plan["sort"],
                    armour_base_type=arm_base_key,
                    rarity_filter=plan.get("rarity_filter", ""),
                    corrupted_mode=cmode,
                    min_ilvl=ilvl_min_val,
                    min_sockets=sock_min_val,
                    item_base_type=jewel_base_filter,
                )
                tot_r, qid_r, extra_entries = _execute_upgrade_trade2_search(
                    league=league,
                    query_obj=q_rel,
                    sort_obj=sort_rel,
                    max_candidates=want_n,
                    seen_ids=seen_ids,
                    dedupe_unique_names=bool(plan.get("dedupe_unique_names")),
                    max_fetch_chunks=1,
                )
                if tot_r > tot:
                    tot = tot_r
                if qid_r and not qid:
                    qid = qid_r
                chunk_entries.extend(extra_entries)
        except Trade2RateLimitError as rl_err:
            # PARE IMEDIATAMENTE em cooldown preventivo ou HTTP 429
            rate_limit_hit = rl_err
            break
        except requests.HTTPError as http_err:
            status_code = getattr(http_err.response, "status_code", 0)
            if status_code == 429:
                ra = http_err.response.headers.get("Retry-After") if http_err.response is not None else None
                wait_s = register_trade2_rate_limit_ban(float(ra) if ra else 60.0)
                rate_limit_hit = Trade2RateLimitError(wait_s)
                break
            if status_code != 400:
                continue
            try:
                tot, qid, chunk_entries = _execute_upgrade_trade2_search(
                    league=league,
                    query_obj=q_obj,
                    sort_obj={"price": "desc"},
                    max_candidates=want_n,
                    seen_ids=seen_ids,
                    dedupe_unique_names=bool(plan.get("dedupe_unique_names")),
                    max_fetch_chunks=1,
                )
            except Trade2RateLimitError as rl_err:
                rate_limit_hit = rl_err
                break
            except Exception:
                continue
        except Exception:
            continue

        if tot > total_matched:
            total_matched = tot
        if qid and not primary_qid and chunk_entries:
            primary_qid = qid
        for ent in chunk_entries:
            eid = ent.get("id")
            if eid and eid not in seen_ids:
                seen_ids.add(eid)
                fetched_entries.append(ent)
                if not is_uniq:
                    rare_entries_count += 1

    # Fallback somente se retornou ZERO itens e há cota disponível
    if rate_limit_hit is None and len(fetched_entries) == 0 and get_trade2_quota_status("search").get("remaining", 0) >= 2:
        fb_rarity = "unique" if rmode == "unique" else ("nonunique" if rmode == "rare" else "")
        q_fb, sort_fb = _build_trade2_upgrade_query(
            category=category,
            probed_weights=probed_weights,
            currency=currency,
            max_price=max_price,
            max_level=max_level,
            instant_buyout=instant_buyout,
            min_count=0,
            required_mods=effective_req_list,
            sort_override={"price": "desc"},
            armour_base_type=arm_base_key,
            rarity_filter=fb_rarity,
            corrupted_mode=cmode,
            min_ilvl=ilvl_min_val,
            min_sockets=sock_min_val,
            item_base_type=jewel_base_filter,
        )
        try:
            tot, qid, chunk_entries = _execute_upgrade_trade2_search(
                league=league,
                query_obj=q_fb,
                sort_obj=sort_fb,
                max_candidates=min(10, max_candidates),
                seen_ids=seen_ids,
                max_fetch_chunks=1,
            )
            if tot > total_matched:
                total_matched = tot
            if qid and not primary_qid:
                primary_qid = qid
            for ent in chunk_entries:
                eid = ent.get("id")
                if eid and eid not in seen_ids:
                    seen_ids.add(eid)
                    fetched_entries.append(ent)
        except Trade2RateLimitError as rl_err:
            rate_limit_hit = rl_err
        except Exception:
            pass

    if rate_limit_hit is not None and not fetched_entries:
        wait_str = format_rate_limit_wait(rate_limit_hit.retry_after_sec)
        return {
            "ok": False,
            "rate_limited": True,
            "retry_after_sec": rate_limit_hit.retry_after_sec,
            "quota": get_trade2_quota_status("search"),
            "error": f"Proteção anti-429 ativa. Aguarde {wait_str} para a janela da API da GGG liberar (nenhuma chamada extra foi enviada).",
        }

    qid = primary_qid

    if progress_cb:
        progress_cb(f"Simulando {len(fetched_entries)} itens encontrados no motor do PoB2...")

    ranked = []
    for entry in fetched_entries:
        item_obj = entry.get("item") or {}
        listing = entry.get("listing") or {}
        item_text = trade2_item_to_poe_text(item_obj, fallback_class=slot_spec["item_class"])
        if not item_text:
            continue
        if is_boots_slot and "movement speed" not in item_text.lower():
            continue

        comp = engine.compare_item(item_text)
        if not comp or not comp.get("ok"):
            continue
        sl_res = _select_slot_result(comp, slot_key, target_pob_slot=target_pob_slot)
        if not sl_res:
            continue

        score, ehp_pct, dps_pct = _score_slot_delta(sl_res, objective)
        ehp_diff = float((sl_res.get("ehp") or {}).get("diff") or 0.0)
        dps_diff = float((sl_res.get("primary_dps") or {}).get("diff") or 0.0)

        price_disp, price_amt, price_curr = _format_listing_price(listing.get("price"))
        req_lvl = 0
        for r in item_obj.get("requirements") or []:
            if clean_poe2_markup(r.get("name", "")).lower() == "level":
                vals = r.get("values") or []
                if vals and vals[0]:
                    try:
                        req_lvl = int(re.findall(r"\d+", str(vals[0][0]))[0])
                    except Exception:
                        pass

        name = clean_poe2_markup(item_obj.get("name") or "")
        base_t = clean_poe2_markup(item_obj.get("baseType") or item_obj.get("typeLine") or "")
        display_name = f"{name}, {base_t}" if (name and base_t and name.lower() != base_t.lower()) else (name or base_t)

        ranked.append({
            "listing_id": entry.get("id") or f"{display_name}|{price_amt}|{price_curr}|{(listing.get('account') or {}).get('name', '')}",
            "display_name": display_name,
            "name": name or base_t,
            "base_type": base_t,
            "rarity": (item_obj.get("rarity") or "Rare").upper(),
            "price_display": price_disp,
            "price_amount": price_amt,
            "price_currency": price_curr,
            "seller": (listing.get("account") or {}).get("name", ""),
            "age": _format_age(listing.get("indexed", "")),
            "whisper": listing.get("whisper") or "",
            "req_level": req_lvl,
            "ilvl": int(item_obj.get("ilvl") or 0),
            "ehp_pct": round(ehp_pct, 2),
            "ehp_diff": round(ehp_diff, 1),
            "dps_pct": round(dps_pct, 2),
            "dps_diff": round(dps_diff, 1),
            "score": round(score, 3),
            "is_upgrade": (ehp_pct > 0.05) if objective == "ehp" else ((dps_pct > 0.05) if objective == "dps" else (score > 0.05)),
            "slot_label": sl_res.get("slot_label") or slot_key,
            "replaced_name": sl_res.get("replaced_name") or "",
            "tooltip_lines": sl_res.get("tooltip_lines") or [],
            "unsupported_mods": (comp.get("item") or {}).get("unsupported_mods") or [],
            "item_text": item_text,
            "direct_stat_filters": _extract_direct_stat_filters(item_obj, max_stats=4),
        })

    # Merge monotônico com pool recente da sessão (mesma build/filtros, orçamento <= max_price atual)
    now_ts = time.time()
    pool_bucket = _PROVEN_UPGRADES_POOL.get(pool_key) or {}
    # Remove entradas expiradas (> 10 min)
    pool_bucket = {lid: (ts, it) for lid, (ts, it) in pool_bucket.items() if (now_ts - ts) < _PROVEN_POOL_TTL_SEC}
    ranked_ids = {it["listing_id"] for it in ranked}
    budget_max = float(max_price) if (max_price is not None and float(max_price) > 0) else None
    budget_curr = (currency or "").strip().lower()

    for lid, (_ts, prev_item) in pool_bucket.items():
        if lid in ranked_ids:
            continue
        p_amt = float(prev_item.get("price_amount") or 0.0)
        p_curr = (prev_item.get("price_currency") or "").strip().lower()
        fits_budget = (budget_max is None) or (p_curr == budget_curr and 0 < p_amt <= budget_max)
        if fits_budget:
            ranked.append(dict(prev_item))
            ranked_ids.add(lid)

    # Atualiza pool com os itens recém-avaliados (mantendo os top N melhores por score)
    for it in ranked:
        lid = it.get("listing_id")
        if lid:
            pool_bucket[lid] = (now_ts, dict(it))
    if len(pool_bucket) > _PROVEN_POOL_MAX_PER_KEY:
        top_pairs = sorted(pool_bucket.items(), key=lambda kv: kv[1][1].get("score", -999999.0), reverse=True)[:_PROVEN_POOL_MAX_PER_KEY]
        pool_bucket = dict(top_pairs)
    if pool_bucket:
        _PROVEN_UPGRADES_POOL[pool_key] = pool_bucket

    ranked.sort(key=lambda x: x["score"], reverse=True)
    for idx, item in enumerate(ranked, start=1):
        item["rank"] = idx
        item["direct_trade_url"] = resolve_direct_item_trade2_url(league, item, fallback_url="")

    lq = urllib.parse.quote(league)
    trade_url = f"https://www.pathofexile.com/trade2/search/poe2/{lq}/{qid}" if qid else f"https://www.pathofexile.com/trade2/search/poe2/{lq}"

    result_payload = {
        "ok": True,
        "slot_key": slot_key,
        "category": category,
        "league": league,
        "objective": objective,
        "probed_weights": probed_weights[:6],
        "total_matched": total_matched,
        "evaluated_count": len(ranked),
        "upgrades": ranked,
        "trade_url": trade_url,
        "qid": qid,
        "elapsed_ms": int((time.perf_counter() - t0) * 1000),
        "partial_rate_limit": format_rate_limit_wait(rate_limit_hit.retry_after_sec) if rate_limit_hit else "",
        "quota": get_trade2_quota_status("search"),
    }
    if ranked:
        _UPGRADE_SEARCH_CACHE[cache_key] = (time.time(), result_payload)
    return result_payload


def resolve_direct_item_trade2_url(league, upgrade_item, fallback_url=""):
    """
    Gera instantaneamente (0 chamadas à API da GGG / 0ms) um link direto do Trade2 (`?q=...`)
    apontando EXCLUSIVAMENTE para o item selecionado (vendedor + base + iLvl + preço exatos)
    para abrir direto na sessão autenticada do navegador do jogador!
    """
    if not isinstance(upgrade_item, dict):
        return fallback_url
    if upgrade_item.get("direct_trade_url"):
        return upgrade_item["direct_trade_url"]

    seller = (upgrade_item.get("seller") or "").strip()
    base_type = (upgrade_item.get("base_type") or "").strip()
    ilvl = int(upgrade_item.get("ilvl") or 0)
    price_amt = float(upgrade_item.get("price_amount") or 0.0)
    price_curr = (upgrade_item.get("price_currency") or "").strip().lower()
    rarity = (upgrade_item.get("rarity") or "").strip().upper()
    item_name = (upgrade_item.get("name") or "").strip()

    if not seller or not base_type:
        return fallback_url

    type_filters = {}
    if ilvl > 0:
        type_filters["ilvl"] = {"min": ilvl, "max": ilvl}

    trade_filters = {
        "account": {"input": seller},
    }
    if price_amt > 0 and price_curr:
        val_num = price_amt if (price_amt % 1) else int(price_amt)
        trade_filters["price"] = {"option": price_curr, "min": val_num, "max": val_num}

    q = {
        "status": {"option": "any"},
        "type": base_type,
        "filters": {
            "trade_filters": {"filters": trade_filters},
        },
        "stats": [{"type": "and", "filters": []}],
    }
    if rarity == "UNIQUE" and item_name and item_name.lower() != base_type.lower():
        q["name"] = item_name
    if type_filters:
        q["filters"]["type_filters"] = {"filters": type_filters}

    lq = urllib.parse.quote(league)
    q_param = urllib.parse.quote(
        json.dumps({"query": q, "sort": {"price": "asc"}}, separators=(",", ":")),
        safe="",
    )
    direct_url = f"https://www.pathofexile.com/trade2/search/poe2/{lq}?q={q_param}"
    upgrade_item["direct_trade_url"] = direct_url
    return direct_url
