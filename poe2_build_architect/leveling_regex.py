"""
PoE 2 Build Architect — Per-Build Town Vendor Regex & League-Start / SSF / HC Leveling Blueprints.

Provides tailored PoE 2 Town Vendor search regex strings (strictly <= 250 characters,
PoE 2's in-game search bar limit) for ALL 34 curated builds (plus custom PoB2 imports),
alongside:
  - Decoded PT-BR highlight pills explaining every term in the regex
  - Bonus Salvage Regex (`Quality` / `Sockets`) for early Artificer's Orbs & Whetstones
  - 4 concrete Act 1 → 4 Rare/SSF Gear Blueprint cards so the `🌱 Leveling` tab
    is ALWAYS rich and actionable even when playing League Start, SSF, or Hardcore
    without access to Twink Uniques.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List

POE2_REGEX_MAX_CHARS = 250

SALVAGE_VENDOR_REGEX = '"ity: \\+|ckets"'
SALVAGE_EXPLANATION_PT = (
    "Cole este regex extra nos vendedores para destacar itens baratos com Quality (+%) ou Sockets — "
    "compre por Gold e quebre na Bancada de Salvage para farmar Artificer's Orbs (sockets) e Whetstones/Scraps no Ato 1–3!"
)

HOW_TO_USE_STEPS_PT: List[str] = [
    "A cada Level Up na campanha (Atos 1–4), visite os vendedores da cidade (Renly, Una, Finn, Zarka, Servi) — o estoque deles renova TODA vez que você sobe de nível!",
    "Clique na caixa de busca (lupa) do vendedor, pressione Ctrl+V para colar o Regex abaixo e pressione Enter.",
    "Todos os itens que acenderem/brilharem já possuem exatamente os afixos que a sua build precisa (Movement Speed, +Nível de Skill, Dano, Spirit, Vida ou Resistências). Ideal para League Start, SSF e Hardcore!",
]

# Explicit mapping of all 34 curated builds to their exact Vendor Regex profile
_BUILD_REGEX_PROFILE: Dict[str, str] = {
    # Plant / Physical Spell
    "druid_oracle_plant_caster": "plant_phys_caster",
    # Lightning Casters
    "sorceress_stormweaver_spark": "lightning_caster",
    "witch_blood_mage_crit_spark": "lightning_caster",
    # Cold Casters
    "sorceress_chronomancer_ice_nova": "cold_caster",
    # Fire / Corpse Casters
    "sorceress_varashta_barya": "fire_caster",
    "witch_blood_mage_bleed_dd": "fire_caster",
    # Chaos DoT & Curse Casters
    "witch_lich_essence_drain": "chaos_caster",
    "witch_lich_hexblast": "chaos_caster",
    "witch_abyssal_lich_kulemak": "chaos_caster",
    # Minion Summoner
    "witch_infernalist_minions": "minion_summoner",
    # Bow / Concoction / Ranged
    "ranger_deadeye_lightning_arrow": "bow_ranged",
    "ranger_pathfinder_gas_arrow": "bow_ranged",
    "ranger_pathfinder_pconc": "bow_ranged",
    "shadow_assassin_poison": "bow_ranged",
    # Spear Huntress
    "huntress_amazon_lightning_spear": "spear_huntress",
    "huntress_ritualist_triple_ring": "spear_huntress",
    "huntress_spirit_walker_companion": "spear_huntress",
    # Crossbow Mercenary
    "mercenary_gemling_stat_stacker": "crossbow_merc",
    "mercenary_witchhunter_galvanic": "crossbow_merc",
    "mercenary_tactician_ballista": "crossbow_merc",
    # Shapeshift Druid (Talisman)
    "druid_shaman_wyvern": "shapeshift_fire_talisman",
    "druid_oracle_wyvern_crit": "shapeshift_fire_talisman",
    "druid_shaman_bear_slam": "shapeshift_fire_talisman",
    "druid_oracle_frost_wolf": "shapeshift_cold_talisman",
    # Quarterstaff Monk
    "monk_invoker_ice_strike": "quarterstaff_monk",
    "monk_chayula_chaos_leech": "quarterstaff_monk",
    "monk_martial_artist_hollow": "quarterstaff_monk",
    # Dagger Shadow
    "shadow_infiltrator_blade_of_night": "dagger_shadow",
    "shadow_assassin_crit_dagger": "dagger_shadow",
    # Mace / Sword / Shield Warrior & Duelist
    "warrior_titan_furious_slam": "melee_slam_bleed",
    "warrior_warbringer_totems": "melee_slam_bleed",
    "warrior_smith_of_kitava_fire": "melee_slam_bleed",
    "duelist_master_at_arms_bleed": "melee_slam_bleed",
    "duelist_knight_block_tank": "melee_slam_bleed",
}


def _ssf_slot(slot: str, title: str, priorities: List[str], tip_pt: str) -> Dict[str, Any]:
    return {
        "slot": slot,
        "title": title,
        "priorities": priorities,
        "tip_pt": tip_pt,
    }


REGEX_PROFILES: Dict[str, Dict[str, Any]] = {
    "plant_phys_caster": {
        "profile_id": "plant_phys_caster",
        "label_pt": "Caster Físico / Plantas (Entangle & Thrashing Vines)",
        "vendor_regex": (
            '"y: (r|m)" '
            '"\\d+% i.+mov|ph.*da|ell.*ge$|^\\+.*l sp.*ls$|^\\+.*al sp.*ls$|spiri|st spe|\\d.+life" '
            '"s: (am|ri|be|wa|st|gl|boo|bod|he|fo)"'
        ),
        "highlights_pt": [
            "👟 Movement Speed nas Botas",
            "🌿 +Level of all Spell / Physical Spell Skills",
            "💥 Physical Damage & Spell Damage",
            "⚡ Cast Speed",
            "🔮 +Spirit (Amulet / Body)",
            "❤️ +Maximum Life",
            "🎒 Wands, Staves, Foci, Armaduras & Joias (Magic/Rare)",
        ],
        "ssf_slots": [
            _ssf_slot(
                "Weapon + Focus (Wand / Staff)",
                "Wand + Focus com +Level of Physical/All Spell Skills",
                ["+1/+2/+3 Physical ou All Spell Skills (PRIORIDADE #1!)", "% Spell Damage / Physical Damage", "Cast Speed + Gain Extra Damage"],
                "Em League Start/SSF, +2 Physical Spell Skills numa Wand Azul vale mais que uma Wand Rara sem +Levels!",
            ),
            _ssf_slot(
                "Boots",
                "Qualquer Bota com 10% → 25% Movement Speed",
                ["15–25% Increased Movement Speed", "Maximum Life ou Energy Shield", "1–2 Resistências Elementais"],
                "Compre imediatamente no vendedor sempre que aparecer Bota com MS maior que a sua e aplique Augment/Regal.",
            ),
            _ssf_slot(
                "Body Armour & Helmet",
                "Base Energy Shield / Hybrid + Spirit",
                ["+30–50 Spirit no Peito (Ato 2–3)", "Alto Energy Shield + Maximum Life", "2+ Resistências Elementais (Runas para fechar 75%)"],
                "Use Artificer's Orbs + Runas Elementais (Desert/Glacial/Storm) nos sockets para nunca travar em bosses elementais.",
            ),
            _ssf_slot(
                "Amulet, Rings & Belt",
                "Spirit, Mana Regen, Cast Speed & Resistências",
                ["Amuleto com +Spirit ou +Spell Skills", "Anéis com Cast Speed + Mana Regen + Res", "Cinto com Maximum Life + Strength (requisitos de gemas)"],
                "Guarde Essences of Sorcery/Body para craftar Anéis e Cinto raros no Ato 3.",
            ),
        ],
    },

    "lightning_caster": {
        "profile_id": "lightning_caster",
        "label_pt": "Caster de Raio / Archmage (Spark & Comet)",
        "vendor_regex": (
            '"y: (r|m)" '
            '"\\d+% i.+mov|htn.*da|ell.*ge$|^\\+.*l sp.*ls$|^\\+.*ng sp.*ls$|spiri|st spe|um ma|\\d.+life" '
            '"s: (am|ri|be|wa|st|gl|boo|bod|he|fo)"'
        ),
        "highlights_pt": [
            "👟 Movement Speed nas Botas",
            "⚡ +Level of Lightning / All Spell Skills",
            "🌩️ Lightning Damage & Spell Damage",
            "💨 Cast Speed",
            "💧 Maximum Mana & Spirit",
            "❤️ Maximum Life",
            "🎒 Wands, Staves, Foci, Armaduras & Joias",
        ],
        "ssf_slots": [
            _ssf_slot(
                "Weapon + Focus",
                "Wand + Focus com +Lightning Spell Skills & Mana",
                ["+2/+3/+4 Lightning ou All Spell Skills", "+Maximum Mana & Mana Regeneration", "Cast Speed + Gain % as Extra Lightning"],
                "Nível de gema + Mana máxima escalam simultaneamente Spark e Archmage.",
            ),
            _ssf_slot(
                "Boots",
                "Botas ES com Movement Speed + Mana",
                ["15–25% Movement Speed", "Maximum Mana / Energy Shield", "Elemental Resistances"],
                "Nunca sacrifique Movement Speed na campanha — desviar dos chefes é metade da sua defesa.",
            ),
            _ssf_slot(
                "Body Armour & Helmet",
                "Pure Energy Shield + Maximum Mana",
                ["Alto Energy Shield (para Eldritch Battery / MoM)", "Maximum Mana & Spirit", "Elemental Resistances + Runas"],
                "Peças puras de ES já preparam sua transição suave para Mind Over Matter no Ato 3/4.",
            ),
            _ssf_slot(
                "Amulet, Rings & Belt",
                "Mana Stacking & Cast Speed",
                ["+Maximum Mana e % Mana Regeneration Rate", "Cast Speed nos Anéis", "Resistências Elementais no Cinto/Anéis"],
                "Procure bases Sapphire/Lazuli Ring e Azure Amulet nos vendedores a cada level up!",
            ),
        ],
    },

    "cold_caster": {
        "profile_id": "cold_caster",
        "label_pt": "Caster de Gelo / Freeze (Ice Nova & Comet)",
        "vendor_regex": (
            '"y: (r|m)" '
            '"\\d+% i.+mov|old.*da|ell.*ge$|^\\+.*l sp.*ls$|^\\+.*ld sp.*ls$|spiri|st spe|um en|\\d.+life" '
            '"s: (am|ri|be|wa|st|gl|boo|bod|he|fo)"'
        ),
        "highlights_pt": [
            "👟 Movement Speed nas Botas",
            "❄️ +Level of Cold / All Spell Skills",
            "🧊 Cold Damage & Spell Damage",
            "💨 Cast Speed",
            "🔮 Spirit & Energy Shield",
            "❤️ Maximum Life",
            "🎒 Wands, Staves, Foci, Armaduras & Joias",
        ],
        "ssf_slots": [
            _ssf_slot(
                "Weapon + Focus",
                "Wand + Focus com +Cold Spell Skills",
                ["+2/+3 Cold ou All Spell Skills", "% Cold / Spell Damage + Gain Extra Cold", "Cast Speed / Critical Spell Chance"],
                "Aumentar o nível de Ice Nova e Comet dobra o Freeze Buildup contra chefes da campanha.",
            ),
            _ssf_slot(
                "Boots",
                "Botas ES com Movement Speed",
                ["15–25% Movement Speed", "Energy Shield / Life", "Elemental Resistances"],
                "Priorize MS alto para posicionar Frostbolts e Ice Nova com agilidade.",
            ),
            _ssf_slot(
                "Body Armour & Helmet",
                "Energy Shield + Resistências",
                ["Maximum Energy Shield", "Spirit (opcional p/ Blasphemy/Convalescence)", "Fire/Cold/Lightning Resistances"],
                "Soqueteie Runas Elementais assim que abrir 2 sockets com Artificer's Orbs.",
            ),
            _ssf_slot(
                "Amulet, Rings & Belt",
                "Cast Speed, Mana Regen & Cooldown",
                ["Cast Speed + Mana Regeneration", "+Cold / All Spell Skills no Amuleto", "Maximum Life + Resistências no Cinto"],
                "No Ato 3+, procure Cooldown Recovery se disponível para acelerar Time Freeze/Frost Bomb.",
            ),
        ],
    },

    "fire_caster": {
        "profile_id": "fire_caster",
        "label_pt": "Caster de Fogo / Explosões (Fireball & Detonate Dead)",
        "vendor_regex": (
            '"y: (r|m)" '
            '"\\d+% i.+mov|ire.*da|ell.*ge$|^\\+.*l sp.*ls$|^\\+.*re sp.*ls$|spiri|st spe|\\d.+life" '
            '"s: (am|ri|be|wa|st|gl|boo|bod|he|fo)"'
        ),
        "highlights_pt": [
            "👟 Movement Speed nas Botas",
            "🔥 +Level of Fire / All Spell Skills",
            "💥 Fire Damage & Spell Damage",
            "⚡ Cast Speed",
            "🔮 Spirit & Maximum Life",
            "🎒 Wands, Staves, Foci, Armaduras & Joias",
        ],
        "ssf_slots": [
            _ssf_slot(
                "Weapon + Focus",
                "Wand/Staff com +Fire Spell Skills & Cast Speed",
                ["+2/+3 Fire ou All Spell Skills", "% Fire / Spell Damage + Gain Extra Fire", "Cast Speed & Spell Crit"],
                "Para Blood Mage, priorize também Critical Damage Bonus e Life; para Varashta, ES e Fire Spell Skills.",
            ),
            _ssf_slot(
                "Boots",
                "Botas com 15–25% Movement Speed",
                ["Movement Speed", "Life / Energy Shield", "Resistências Elementais"],
                "Mantenha sempre o maior Movement Speed disponível no vendedor.",
            ),
            _ssf_slot(
                "Body Armour & Helmet",
                "Life / Energy Shield + Resistências",
                ["Maximum Life + Energy Shield", "Resistências Elementais (75% cap no Ato 3)", "+Spirit no Peito se precisar"],
                "Combine Flame Wall com qualquer projétil de Fogo para dobrar o dano nos Atos 1–2.",
            ),
            _ssf_slot(
                "Amulet, Rings & Belt",
                "Cast Speed, Life & Mana Regen",
                ["Cast Speed + Maximum Life", "Mana Regeneration Rate", "All Elemental Resistances"],
                "No Ato 3, use Essences em anéis/cintos para travar as resistências antes dos chefes finais.",
            ),
        ],
    },

    "chaos_caster": {
        "profile_id": "chaos_caster",
        "label_pt": "Caster de Caos / DoT (Essence Drain, Contagion & Hexblast)",
        "vendor_regex": (
            '"y: (r|m)" '
            '"\\d+% i.+mov|aos.*da|ell.*ge$|^\\+.*l sp.*ls$|^\\+.*os sp.*ls$|spiri|st spe|um en|\\d.+life" '
            '"s: (am|ri|be|wa|st|gl|boo|bod|he|fo)"'
        ),
        "highlights_pt": [
            "👟 Movement Speed nas Botas",
            "💀 +Level of Chaos / All Spell Skills",
            "🟣 Chaos Damage & Spell Damage",
            "⚡ Cast Speed",
            "🔮 +Spirit (para Blasphemy + Despair!)",
            "🛡️ Energy Shield & Maximum Life",
            "🎒 Wands (Withered!), Foci, Armaduras & Joias",
        ],
        "ssf_slots": [
            _ssf_slot(
                "Weapon + Focus (Withered Wand)",
                "Withered Wand + Focus com +Chaos Spell Skills",
                ["+2/+3/+4 Chaos ou All Spell Skills (MULTIPLICADOR #1 de ED!)", "% Spell Damage / Chaos Damage", "Cast Speed"],
                "Em Essence Drain + Dark Effigy, +1 nível de gema equivale a ~18–22% More DPS puro!",
            ),
            _ssf_slot(
                "Boots",
                "Botas de ES com Movement Speed",
                ["15–25% Movement Speed", "Maximum Energy Shield", "Elemental Resistances"],
                "Você joga Contagion + ED e sai correndo — Movement Speed é velocidade de farm direta.",
            ),
            _ssf_slot(
                "Body Armour & Helmet",
                "Pure Energy Shield + Spirit (para Eternal Life)",
                ["Alto Energy Shield (ativa Eternal Life da Lich!)", "+Spirit no Peito para ligar Blasphemy + Despair", "Resistências Elementais"],
                "Assim que pegar Eternal Life no 2º Trial, Energy Shield vira sua barra de vida principal!",
            ),
            _ssf_slot(
                "Amulet, Rings & Belt",
                "+Spirit, Cast Speed & Mana Regen",
                ["Amuleto com +Spirit ou +Spell/Projectile Skills", "Cast Speed + Energy Shield + Resistências", "Cinto com Life/Res/Attributes"],
                "Procure +Spirit no Amuleto (Solar Amulet) desde o Ato 2 para rodar Blasphemy cedo.",
            ),
        ],
    },

    "minion_summoner": {
        "profile_id": "minion_summoner",
        "label_pt": "Summoner / Minions (Skeletal Arsonists & Infernalist)",
        "vendor_regex": (
            '"y: (r|m)" '
            '"\\d+% i.+mov|nion|spiri|es in.*pr|um en|\\d.+life" '
            '"s: (am|ri|be|sc|sh|fo|gl|boo|bod|he)"'
        ),
        "highlights_pt": [
            "👟 Movement Speed nas Botas",
            "☠️ +Level of all Minion Skills & Minion Damage",
            "🔮 +Spirit & % Increased Spirit (MAIS ARSONISTS!)",
            "🔥 Allies in your Presence deal Increased Damage",
            "❤️ Maximum Life (vira Spirit com Beidat's Will!) & ES",
            "🎒 Sceptres (Rattling!), Shields, Foci, Armaduras & Joias",
        ],
        "ssf_slots": [
            _ssf_slot(
                "Weapon (Rattling Sceptre)",
                "Sceptre com +Minion Skills + % Increased Spirit",
                ["+2/+3/+4 Level of all Minion Skills", "+30–60% Increased Spirit (invoca mais esqueletos!)", "Allies in your Presence deal Increased Damage"],
                "SEMPRE cheque o vendedor de Sceptres (Una/Servi) a cada level up — é 70% do poder da build!",
            ),
            _ssf_slot(
                "Off-Hand (Shield / Focus)",
                "Shield de Block/Life ou Focus de ES + Minion",
                ["Maximum Life + Energy Shield", "Elemental & Chaos Resistances", "Block Chance ou Spirit"],
                "Um escudo com Life + 2 Resistências deixa a campanha de Summoner praticamente imortal.",
            ),
            _ssf_slot(
                "Helmet & Body Armour",
                "Elmo +Minion Skills & Peito +Spirit/Life/ES",
                ["Elmo com +1/+2 Minion Skills (PRIORIDADE!)", "Peito com +Spirit + Maximum Life + ES", "Resistências Elementais (foco em Fire Res p/ Altered Flesh)"],
                "Fique de olho em qualquer Elmo com +Minion Skills no vendedor a partir do Ato 2.",
            ),
            _ssf_slot(
                "Boots, Amulet & Rings",
                "Movement Speed + Spirit + Max Life",
                ["Botas 15–25% Movement Speed + Life", "Amuleto +Minion Skills ou +Spirit (Solar Amulet)", "Anéis com Maximum Life + Resistências"],
                "Maximum Life também vira Spirit grátis no endgame via Beidat's Will!",
            ),
        ],
    },

    "bow_ranged": {
        "profile_id": "bow_ranged",
        "label_pt": "Arco & Quiver (Deadeye, Pathfinder & Veneno)",
        "vendor_regex": (
            '"y: (r|m)" '
            '"\\d+% i.+mov|phys.*da|htn.*da|ack sp|^\\+.*le sk|\\d.+life|to a.*re" '
            '"s: (am|ri|be|bo|qui|gl|he)"'
        ),
        "highlights_pt": [
            "👟 Movement Speed nas Botas",
            "🏹 Physical & Lightning Damage (Arcos, Quivers, Anéis, Luvas)",
            "⚡ Attack Speed",
            "🎯 +Level of all Projectile Skills (Quiver / Amulet / Bow)",
            "❤️ Maximum Life & All Elemental Resistances",
            "🎒 Bows (Dualstring!), Quivers, Boots, Body Armours, Gloves, Helmets & Joias",
        ],
        "ssf_slots": [
            _ssf_slot(
                "Weapon (Dualstring Bow)",
                "Dualstring Bow de Alto DPS + 2x Iron Runes",
                ["Base Dualstring Bow (projétil extra grátis!)", "% Increased Physical Damage + Flat Phys/Lightning", "Attack Speed + 2x Iron Runes nos sockets"],
                "Troque o arco a cada ~10–12 níveis! Em SSF/League Start, 2x Iron Runes (+40% Phys) fazem mágica.",
            ),
            _ssf_slot(
                "Off-Hand (Quiver)",
                "Quiver com Flat Damage + Attack Speed + +Projectile Skills",
                ["Adds Flat Physical / Lightning / Cold Damage", "Attack Speed & Damage with Bow Skills", "+1/+2 to Level of all Projectile Skills"],
                "Para Pathfinder Concoction, o Quiver (+Projectile Skills + Attack Speed) É a sua arma principal!",
            ),
            _ssf_slot(
                "Boots & Gloves",
                "Botas MS + Luvas de Flat Damage / Attack Speed",
                ["Botas 15–25% Movement Speed + Life + Res", "Luvas com Flat Physical/Lightning + Attack Speed", "Evasion Rating alto"],
                "Gloves e Rings com Flat Damage multiplicam o dano de todas as flechas.",
            ),
            _ssf_slot(
                "Body Armour, Helmet & Jewellery",
                "Evasion + Maximum Life + Resistências",
                ["Peito/Elmo de Evasion + Maximum Life + 2 Resistências", "Anéis com Flat Damage + Mana on Kill / Mana Leech", "Cinto com Maximum Life + Strength/Resistências"],
                "A partir do Ato 2, 1 mod de Mana on Kill ou Mana Leech no anel/luva zera o aperto de Mana!",
            ),
        ],
    },

    "spear_huntress": {
        "profile_id": "spear_huntress",
        "label_pt": "Lança & Precisão (Huntress Amazon / Ritualist / Spirit Walker)",
        "vendor_regex": (
            '"y: (r|m)" '
            '"\\d+% i.+mov|phys.*da|htn.*da|ack sp|ccura|^\\+.*ck sk|\\d.+life" '
            '"s: (am|ri|be|sp|bu|gl|boo|bod|he)"'
        ),
        "highlights_pt": [
            "👟 Movement Speed nas Botas",
            "🔱 Physical & Lightning Damage (Lanças, Luvas, Anéis)",
            "🎯 Accuracy Rating (vira Crit & Flat Phys na Amazon!)",
            "⚡ Attack Speed & +Attack Skills",
            "❤️ Maximum Life",
            "🎒 Spears, Bucklers, Armaduras & Joias",
        ],
        "ssf_slots": [
            _ssf_slot(
                "Weapon (Spear)",
                "Lança de Alto pDPS / Lightning + Accuracy",
                ["High Physical + Flat Lightning Damage", "Accuracy Rating (CRÍTICO para Amazon!) & Attack Speed", "Critical Hit Chance + 2x Iron/Storm Runes"],
                "Na Amazon, uma Lança com Accuracy alta gera mais dano e crítico que quase qualquer outro mod!",
            ),
            _ssf_slot(
                "Off-Hand (Buckler)",
                "Buckler com Block, Evasion & Resistências",
                ["Evasion Rating + Block Chance", "Maximum Life + Resistências Elementais", "Dexterity / Accuracy"],
                "Garante sobrevivência excelente enquanto você salta e arremessa Lightning Spear.",
            ),
            _ssf_slot(
                "Boots & Gloves",
                "Movement Speed + Flat Lightning/Phys + Accuracy",
                ["Botas 15–25% Movement Speed + Life", "Luvas com Flat Phys/Lightning + Attack Speed + Accuracy", "Elemental Resistances"],
                "Accuracy nas Luvas e Anéis alimenta diretamente o Crit Cap da Amazon.",
            ),
            _ssf_slot(
                "Body Armour & Jewellery",
                "Anéis Flat Damage (3 slots na Ritualist!) & EV/ES",
                ["Anéis com T1 Flat Lightning/Cold/Phys + Accuracy + Res", "Peito Evasion/ES + Maximum Life + Spirit", "Amuleto com +Projectile/Attack Skills ou Spirit"],
                "Na Ritualist, aproveite o 3º slot de anel desde o Ato 2 para fechar Resistências e empilhar Flat Damage!",
            ),
        ],
    },

    "crossbow_merc": {
        "profile_id": "crossbow_merc",
        "label_pt": "Besta / Crossbow (Mercenary Gemling, Witchhunter & Tactician)",
        "vendor_regex": (
            '"y: (r|m)" '
            '"\\d+% i.+mov|phys.*da|htn.*da|ire.*da|ack sp|load|^\\+.*le sk|\\d.+life" '
            '"s: (am|ri|be|cro|gl|boo|bod|he)"'
        ),
        "highlights_pt": [
            "👟 Movement Speed nas Botas",
            "🔫 Physical, Lightning & Fire Damage (Crossbows & Joias)",
            "⚡ Attack Speed & Reload Speed",
            "🎯 +Level of Projectile Skills",
            "❤️ Maximum Life",
            "🎒 Crossbows, Armaduras & Joias",
        ],
        "ssf_slots": [
            _ssf_slot(
                "Weapon (Crossbow)",
                "Crossbow de Alto DPS + Iron/Storm Runes",
                ["% Increased Physical + Flat Phys/Lightning (ou Fire p/ Tactician)", "Attack Speed / Reload Speed / Additional Bolt", "+Level of Projectile Skills + 2x Iron Runes"],
                "Crossbow é 80% do seu DPS: atualize a base a cada 10–12 níveis nos vendedores (Renly/Zarka)!",
            ),
            _ssf_slot(
                "Boots & Gloves",
                "Movement Speed + Flat Attack Damage",
                ["Botas 15–25% Movement Speed + Life", "Luvas com Flat Phys/Lightning/Fire + Attack Speed", "Armour / Evasion + Resistências"],
                "Reload Speed e Attack Speed deixam Galvanic Rounds e Shockburst Shards super fluidos.",
            ),
            _ssf_slot(
                "Body Armour & Helmet",
                "Armour/Evasion + Life + Resistências",
                ["Maximum Life alto + Armour/Evasion", "2–3 Resistências Elementais (Runas nos sockets)", "+All Attributes (excelente no Gemling!)"],
                "No Gemling, qualquer mod de +Strength/Dexterity/Intelligence vale o DOBRO a partir do 2º Trial!",
            ),
            _ssf_slot(
                "Amulet, Rings & Belt",
                "Flat Damage, Attributes & Mana Sustain",
                ["Anéis com Flat Lightning/Phys + Mana on Kill / Leech", "Amuleto +Projectile Skills ou +All Attributes", "Cinto com Maximum Life + Resistências"],
                "Compre anéis com Mana on Kill cedo para nunca travar recarregando munição sem Mana.",
            ),
        ],
    },

    "shapeshift_fire_talisman": {
        "profile_id": "shapeshift_fire_talisman",
        "label_pt": "Druida Shapeshift Fogo (Wyvern Flame Breath & Bear Slam)",
        "vendor_regex": (
            '"y: (r|m)" '
            '"\\d+% i.+mov|phys.*da|ire.*da|ack sp|cal da|spiri|^\\+.*ee sk|\\d.+life" '
            '"s: (am|ri|be|tal|gl|boo|bod|he)"'
        ),
        "highlights_pt": [
            "👟 Movement Speed nas Botas (escala Rampage & clear!)",
            "🔥 Physical & Fire Damage (Talismans, Luvas, Anéis)",
            "⚡ Attack Speed & Critical Damage Bonus (top p/ Oracle!)",
            "🦅 +Level of Melee Skills & Spirit",
            "❤️ Maximum Life",
            "🎒 Talismans, Armaduras & Joias",
        ],
        "ssf_slots": [
            _ssf_slot(
                "Weapon (2H Talisman)",
                "Talisman 2H de Alto pDPS / Fire + 2x Iron Runes",
                ["High Physical + Flat Fire Damage (PRIORIDADE #1!)", "Attack Speed + +Melee Skills (ou Crit Damage no Oracle)", "2x Iron Runes nos sockets (Artificer's Orbs!)"],
                "O Talisman define TODO o dano da Wyvern e do Urso: cheque o vendedor a cada level up para trocar a base!",
            ),
            _ssf_slot(
                "Boots",
                "Botas com 15–25%+ Movement Speed",
                ["Movement Speed (escala velocidade do Rampage e clear!)", "Life / Energy Shield", "Resistências Elementais"],
                "No Urso (Rampage) e na Wyvern, Movement Speed é o maior ganho de conforto da campanha.",
            ),
            _ssf_slot(
                "Body Armour & Helmet",
                "Energy Shield (Wyvern) ou Armour (Urso) + Resistências",
                ["Wyvern: alto Energy Shield (+50% faster ES recharge nativo!)", "Urso: alto Armour + Maximum Life", "2+ Resistências Elementais + Runas nos sockets"],
                "A Wyvern recarrega ES quase instantaneamente entre voos — peças de ES brilham muito desde o Ato 2!",
            ),
            _ssf_slot(
                "Gloves, Rings, Amulet & Belt",
                "Flat Fire/Phys + Attack Speed + Life/Res",
                ["Luvas e Anéis com Flat Physical/Fire + Attack Speed", "Amuleto com +Spirit ou +Melee Skills", "Cinto com Maximum Life + Resistências"],
                "No Oracle Wyvern Crit após o 2º Trial (Forced Outcome), ignore Crit Chance e foque 100% em Critical Damage Bonus!",
            ),
        ],
    },

    "shapeshift_cold_talisman": {
        "profile_id": "shapeshift_cold_talisman",
        "label_pt": "Druida Shapeshift Gelo (Oracle Frost Wolf)",
        "vendor_regex": (
            '"y: (r|m)" '
            '"\\d+% i.+mov|phys.*da|old.*da|ack sp|cal da|spiri|^\\+.*ee sk|\\d.+life" '
            '"s: (am|ri|be|tal|gl|boo|bod|he)"'
        ),
        "highlights_pt": [
            "👟 Movement Speed nas Botas",
            "❄️ Physical & Cold Damage (Talismans, Luvas, Anéis)",
            "⚡ Attack Speed & Critical Damage Bonus",
            "🐺 +Level of Melee Skills & Spirit",
            "❤️ Maximum Life",
            "🎒 Talismans, Armaduras & Joias",
        ],
        "ssf_slots": [
            _ssf_slot(
                "Weapon (2H Talisman)",
                "Talisman com Alto Physical + Flat Cold + Crit Multi",
                ["High Physical + Flat Cold Damage", "Attack Speed & Critical Damage Bonus", "2x Iron Runes ou Glacial Runes"],
                "Quanto maior o hit de Cold da arma, mais rápido Lunar Assault congela Rares e Bosses.",
            ),
            _ssf_slot(
                "Boots & Gloves",
                "Movement Speed + Flat Cold/Phys + Attack Speed",
                ["Botas 15–25% Movement Speed + ES/Life", "Luvas com Flat Cold/Phys + Attack Speed", "Elemental Resistances"],
                "Attack Speed acelera drasticamente o Shred para arrancar Ice Fragments.",
            ),
            _ssf_slot(
                "Body Armour & Helmet",
                "Energy Shield / Hybrid + Resistências",
                ["Maximum Energy Shield + Life", "Elemental Resistances (75% cap)", "Spirit para Herald of Ice"],
                "Herald of Ice limpa packs congelados inteiros com 1 golpe de Lunar Assault.",
            ),
            _ssf_slot(
                "Amulet, Rings & Belt",
                "Flat Cold, Critical Damage Bonus & Mana Sustain",
                ["Anéis com Flat Cold + Resistências", "Amuleto +Melee Skills / Crit Multi / Spirit", "Cinto com Maximum Life + Resistências"],
                "Após pegar Forced Outcome (2º Trial), priorize Critical Damage Bonus em tudo!",
            ),
        ],
    },

    "quarterstaff_monk": {
        "profile_id": "quarterstaff_monk",
        "label_pt": "Monk Quarterstaff (Invoker, Chayula & Martial Artist)",
        "vendor_regex": (
            '"y: (r|m)" '
            '"\\d+% i.+mov|phys.*da|old.*da|htn.*da|ack sp|cal h|as mana|\\d.+life" '
            '"s: (am|ri|be|qua|gl|boo|bod|he)"'
        ),
        "highlights_pt": [
            "👟 Movement Speed nas Botas",
            "❄️ Physical, Cold & Lightning Damage (Quarterstaves & Joias)",
            "⚡ Attack Speed & Critical Hit Chance",
            "💧 Mana Leech (OBRIGATÓRIO p/ Chayula ES Leech!)",
            "❤️ Maximum Life",
            "🎒 Quarterstaves, Armaduras EV/ES & Joias",
        ],
        "ssf_slots": [
            _ssf_slot(
                "Weapon (Quarterstaff)",
                "Quarterstaff de Alto pDPS/Cold + Crit + 2x Iron Runes",
                ["High Physical + Flat Cold/Lightning Damage", "Critical Hit Chance + Attack Speed", "2x Iron Runes nos sockets"],
                "Sempre compre Quarterstaff de base mais nova no vendedor a cada 10–12 níveis!",
            ),
            _ssf_slot(
                "Body Armour (EV/ES)",
                "Peito Híbrido Evasion + Energy Shield",
                ["Alto Evasion + Energy Shield (vira Spirit no Invoker!)", "Maximum Life + 2 Resistências", "Runas Elementais para fechar 75% Res"],
                "Peito EV/ES alimenta Ghost Dance, Lead me through Grace (Invoker) e Sap of Nightmares (Chayula).",
            ),
            _ssf_slot(
                "Boots & Gloves",
                "Movement Speed + Flat Damage + Attack Speed",
                ["Botas 15–25% Movement Speed + EV/ES", "Luvas com Flat Phys/Cold/Lightning + Attack Speed", "Mana Leech nas Luvas ou Anel"],
                "Na Acolyte of Chayula, 1 único mod de '% Physical Damage Leeched as Mana' ativa cura instantânea de ES!",
            ),
            _ssf_slot(
                "Amulet, Rings & Belt",
                "Mana Leech, Flat Damage & Resistências",
                ["Anel com Mana Leech + Flat Damage + Res", "Amuleto com +Melee Skills / Crit / Spirit", "Cinto com Maximum Life + Resistências"],
                "Guarde qualquer anel com Mana Leech e Flat Cold/Lightning desde o Ato 1.",
            ),
        ],
    },

    "dagger_shadow": {
        "profile_id": "dagger_shadow",
        "label_pt": "Shadow Adaga Crítica (Assassin & Infiltrator — Blade of Night)",
        "vendor_regex": (
            '"y: (r|m)" '
            '"\\d+% i.+mov|phys.*da|old.*da|htn.*da|ack sp|cal |as mana|\\d.+life" '
            '"s: (am|ri|be|dag|gl|boo|bod|he)"'
        ),
        "highlights_pt": [
            "👟 Movement Speed nas Botas",
            "🗡️ Physical, Cold & Lightning Damage (Adagas & Joias)",
            "💥 Critical Hit Chance & Critical Damage Bonus",
            "⚡ Attack Speed & Mana Leech",
            "❤️ Maximum Life",
            "🎒 Daggers (Spectral Kris!), Armaduras EV/ES & Joias",
        ],
        "ssf_slots": [
            _ssf_slot(
                "Weapon (Daggers)",
                "Adaga de Alto Flat Elemental/Phys + Crit + Attack Speed",
                ["High Flat Cold/Lightning/Physical Damage", "+Level of Attack Skills + Attack Speed", "Critical Hit Chance / Crit Multi + 2x Runes"],
                "Mantenha a adaga sempre atualizada na campanha; no Ato 3+, busque bases com alto Crit Base (15%).",
            ),
            _ssf_slot(
                "Body Armour & Helmet (Combo EV + ES)",
                "Peito Evasion Pura + Elmo Energy Shield Puro",
                ["Peito com Evasion alta (alimenta Spectral Ward → +ES!)", "Elmo com Energy Shield alto (alimenta Subterfuge Mask → +EV!)", "Resistências Elementais + Spirit"],
                "Esse combo de Peito EV + Elmo ES dobra a sobrevivência do Shadow com Ghost Dance!",
            ),
            _ssf_slot(
                "Boots & Gloves",
                "Movement Speed + Flat Damage + Mana Leech",
                ["Botas 15–25% Movement Speed + Life/EV", "Luvas com Flat Damage + Attack Speed + Mana Leech", "Elemental Resistances"],
                "Mana Leech na luva ou anel resolve 100% da falta de mana do Assassin.",
            ),
            _ssf_slot(
                "Amulet, Rings & Belt",
                "Flat Elemental, Crit Multi & Resistências",
                ["Anéis com Flat Cold/Lightning + Mana Leech + Res", "Amuleto com +Spirit ou +Attack Skills + Crit", "Cinto com Maximum Life + Strength (gemas) + Res"],
                "Cuidado para não perder Strength no cinto ao trocar de peça durante a campanha!",
            ),
        ],
    },

    "melee_slam_bleed": {
        "profile_id": "melee_slam_bleed",
        "label_pt": "Warrior & Duelist Melee (Slams, Totems, Bleed & Knight Block)",
        "vendor_regex": (
            '"y: (r|m)" '
            '"\\d+% i.+mov|phys.*da|ire.*da|ack sp|^\\+.*ee sk|to bl|\\d.+life|to a.*re" '
            '"s: (am|ri|be|one|two|sh|gl|boo|bod|he)"'
        ),
        "highlights_pt": [
            "👟 Movement Speed nas Botas",
            "🔨 Physical & Fire Damage (Armas 1H/2H, Luvas, Anéis)",
            "💪 +Level of Melee Skills (gigante p/ Slams & Ancestral Totem!)",
            "⚡ Attack Speed & Block Chance (Shields)",
            "❤️ Maximum Life & All Elemental Resistances",
            "🎒 1H/2H Maces & Swords, Shields, Armaduras & Joias",
        ],
        "ssf_slots": [
            _ssf_slot(
                "Weapon (2H Mace / Sword ou 1H + Shield)",
                "Arma Física de Alto pDPS + 2x Iron Runes",
                ["% Increased Physical + High Flat Physical Damage", "+Level of all Melee Skills (crucial p/ Hammer/Totem!)", "Attack Speed + 2x Iron Runes nos sockets"],
                "Em Melee SSF, atualizar a arma a cada 10–12 níveis nos vendedores é o segredo para derreter os chefes!",
            ),
            _ssf_slot(
                "Off-Hand (Shield — Knight / Warbringer)",
                "Tower Shield de Alta Armadura & Block Chance",
                ["High Armour (escala dano do Shield Charge no Knight!)", "+Block Chance + Maximum Life", "Elemental Resistances"],
                "Para Titan 2H ou Cyclone 2H, mantenha 2H até liberar Giant's Blood no endgame.",
            ),
            _ssf_slot(
                "Body Armour & Helmet",
                "Pure Armour + Maximum Life + Resistências",
                ["Armour alto + Maximum Life", "Smith of Kitava: foque 100% em Fire Res (vira Cold/Lightning Res!) e Peito Branco!", "Runas Elementais nos sockets"],
                "Na Smith of Kitava, qualquer peitoral Branco (Normal) de base alta + 2 sockets vira sua melhor armadura da campanha!",
            ),
            _ssf_slot(
                "Boots, Gloves & Jewellery",
                "Movement Speed + Flat Phys + Life Leech",
                ["Botas 15–25% Movement Speed + Life + Res", "Luvas e Anéis com Flat Physical + Attack Speed + Life/Mana Leech", "Cinto Heavy/Plate com Maximum Life + Strength + Res"],
                "Life Leech + Mana Leech nos anéis/luvas mantêm Slams e Cyclone infinitos nos Atos 2–4.",
            ),
        ],
    },
}


def infer_regex_profile_key(build_spec: Dict[str, Any]) -> str:
    """Resolve the best Vendor Regex profile for any curated or custom imported build."""
    bid = str(build_spec.get("id") or "").strip().lower()
    if bid in _BUILD_REGEX_PROFILE:
        return _BUILD_REGEX_PROFILE[bid]

    cls = str(build_spec.get("class_name") or "").strip().lower()
    asc = str(build_spec.get("ascendancy") or "").strip().lower()
    blob = " ".join([
        str(build_spec.get("title") or ""),
        asc,
        " ".join(str(t) for t in build_spec.get("playstyle_tags") or []),
    ]).lower()

    if "entangle" in blob or "plant" in blob or "vine" in blob:
        return "plant_phys_caster"
    if "minion" in blob or "arsonist" in blob or "infernalist" in asc:
        return "minion_summoner"
    if "lich" in asc or "essence drain" in blob or "hexblast" in blob or "chaos dot" in blob:
        return "chaos_caster"
    if cls == "sorceress" or "spark" in blob or "comet" in blob or "archmage" in blob:
        if "cold" in blob or "ice" in blob or "chronomancer" in asc:
            return "cold_caster"
        if "fire" in blob or "varashta" in asc or "detonate" in blob:
            return "fire_caster"
        return "lightning_caster"
    if cls == "witch":
        if "fire" in blob or "bleed" in blob or "detonate" in blob:
            return "fire_caster"
        if "spark" in blob or "lightning" in blob:
            return "lightning_caster"
        return "chaos_caster"
    if cls == "ranger" or "bow" in blob or "arrow" in blob or "concoction" in blob:
        return "bow_ranged"
    if cls == "huntress" or "spear" in blob:
        return "spear_huntress"
    if cls == "mercenary" or "crossbow" in blob or "ballista" in blob:
        return "crossbow_merc"
    if cls == "druid":
        if "wolf" in blob or "frost" in blob or "cold" in blob:
            return "shapeshift_cold_talisman"
        return "shapeshift_fire_talisman"
    if cls == "monk" or "quarterstaff" in blob:
        return "quarterstaff_monk"
    if cls == "shadow" or "dagger" in blob:
        return "dagger_shadow"
    return "melee_slam_bleed"


def get_leveling_guide_for_build(build_spec: Dict[str, Any]) -> Dict[str, Any]:
    """Return complete Vendor Regex + SSF/League-Start leveling payload for a build."""
    pkey = infer_regex_profile_key(build_spec)
    prof = deepcopy(REGEX_PROFILES[pkey])
    regex_str = prof["vendor_regex"]
    return {
        "profile_id": prof["profile_id"],
        "label_pt": prof["label_pt"],
        "vendor_regex": regex_str,
        "regex_length": len(regex_str),
        "regex_max_chars": POE2_REGEX_MAX_CHARS,
        "salvage_regex": SALVAGE_VENDOR_REGEX,
        "salvage_explanation_pt": SALVAGE_EXPLANATION_PT,
        "how_to_use_pt": list(HOW_TO_USE_STEPS_PT),
        "highlights_pt": prof["highlights_pt"],
        "ssf_slots": prof["ssf_slots"],
    }
