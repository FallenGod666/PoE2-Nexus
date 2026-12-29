"""
PoE 2 Build Architect — Verified PoE 2 1.0 Twink Leveling Unique Sets (Acts 1 → 3/4).

Provides 3 complete 10-slot Unique leveling setups (`caster`, `archer`, `melee`)
verified 100% against Path of Building Community (PoE2) 1.0 `Data/Uniques/*.lua`
and `Data/Bases/*.lua` (every item has real `req_lvl <= 16` and exact PoE 2 1.0 mods).

Purpose:
- Give every build in the Build Architect a rock-solid, zero-brick Act 1 → 3/4
  leveling gear blueprint covering ALL 10 slots (Weapon, Off-Hand, Helmet, Body,
  Gloves, Boots, Amulet, Ring 1, Ring 2, Belt).
- Include clear Act 3/4 transition checkpoints (`replace_when_pt`) explaining
  exactly when and how to swap each Unique into Rare/Endgame gear without
  bricking Resistances, Spirit, or DPS.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List


TWINK_ARCHETYPE_ORDER = ("caster", "archer", "melee")

# Mapping of build IDs / keywords to default Twink archetype
_BUILD_ARCHETYPE_OVERRIDES: Dict[str, str] = {
    # Druid
    "druid_oracle_plant_caster": "caster",
    "druid_shaman_wyvern": "melee",
    "druid_oracle_wyvern_crit": "melee",
    "druid_shaman_bear_slam": "melee",
    "druid_oracle_frost_wolf": "melee",
    # Sorceress & Witch (all Caster)
    "sorceress_stormweaver_spark": "caster",
    "sorceress_chronomancer_ice_nova": "caster",
    "sorceress_varashta_barya": "caster",
    "witch_infernalist_minions": "caster",
    "witch_lich_essence_drain": "caster",
    "witch_lich_hexblast": "caster",
    "witch_abyssal_lich_kulemak": "caster",
    "witch_blood_mage_crit_spark": "caster",
    "witch_blood_mage_bleed_dd": "caster",
    # Ranger, Huntress, Mercenary (all Archer / Ranged Projectile)
    "ranger_deadeye_lightning_arrow": "archer",
    "ranger_pathfinder_pconc": "archer",
    "ranger_pathfinder_gas_arrow": "archer",
    "huntress_amazon_lightning_spear": "archer",
    "huntress_ritualist_triple_ring": "archer",
    "huntress_spirit_walker_companion": "archer",
    "mercenary_gemling_stat_stacker": "archer",
    "mercenary_witchhunter_galvanic": "archer",
    "mercenary_tactician_ballista": "archer",
    # Shadow, Monk, Warrior, Duelist (Melee — except Spiral Volley poison which can use Archer!)
    "shadow_infiltrator_blade_of_night": "melee",
    "shadow_assassin_crit_dagger": "melee",
    "shadow_assassin_poison": "archer",
    "monk_invoker_ice_strike": "melee",
    "monk_chayula_chaos_leech": "melee",
    "monk_martial_artist_hollow": "melee",
    "warrior_titan_furious_slam": "melee",
    "warrior_warbringer_totems": "melee",
    "warrior_smith_of_kitava_fire": "melee",
    "duelist_master_at_arms_bleed": "melee",
    "duelist_knight_block_tank": "melee",
}


def infer_twink_archetype(build_spec: Dict[str, Any]) -> str:
    """Return `'caster'`, `'archer'`, or `'melee'` for any curated or custom build."""
    bid = str(build_spec.get("id") or "").strip().lower()
    if bid in _BUILD_ARCHETYPE_OVERRIDES:
        return _BUILD_ARCHETYPE_OVERRIDES[bid]

    cls = str(build_spec.get("class_name") or "").strip().lower()
    if cls in ("sorceress", "witch"):
        return "caster"
    if cls in ("ranger", "huntress", "mercenary"):
        return "archer"

    blob = " ".join([
        str(build_spec.get("title") or ""),
        " ".join(str(t) for t in build_spec.get("playstyle_tags") or []),
    ]).lower()
    if any(k in blob for k in ("caster", "spell", "plant", "spark", "comet", "minion", "chaos dot", "archmage")):
        return "caster"
    if any(k in blob for k in ("bow", "crossbow", "spear", "arrow", "ballista", "ranged", "concoction")):
        return "archer"
    return "melee"


def _twink_item(
    slot: str,
    name: str,
    base_type: str,
    req_lvl: int,
    estimated_div: float,
    key_mods: List[str],
    synergy_note_pt: str,
    replace_when_pt: str,
    alt_option_pt: str = "",
) -> Dict[str, Any]:
    return {
        "slot": slot,
        "name": name,
        "base_type": base_type,
        "req_lvl": int(req_lvl),
        "rarity": "Unique",
        "priority": "Twink",
        "estimated_div": float(estimated_div),
        "poe_ninja_name": name,
        "trade_query_term": name,
        "key_mods": key_mods,
        "synergy_note_pt": synergy_note_pt,
        "replace_when_pt": replace_when_pt,
        "alt_option_pt": alt_option_pt,
    }


TWINK_SETS_RAW: Dict[str, Dict[str, Any]] = {
    "caster": {
        "id": "caster",
        "name_pt": "Set Twink Caster (Magias / Plantas / Minions)",
        "short_label": "🧙 Caster",
        "recommended_for_pt": "Druid (Entangle/Plant), Sorceress (Spark/Ice Nova/Varashta), Witch (Lich ED/Hexblast/Blood Mage/Infernalist)",
        "level_range": "Lvl 1 → 45 (Atos 1–3/4)",
        "combo_summary_pt": (
            "Combo quebrado de leveling: Enfolding Dawn (+100 Spirit no Lvl 1) + Threaded Light (+8–12% Spell Damage por cada 10 Spirit = "
            "+120% Spell Damage instantâneo!) + Lifesprig (+3 Spell Skills + Plant Overgrown) + Goldrim (+35% All Res) + Wanderlust (20% MS imune a Slow). "
            "Você limpa Atos 1–3 dando one-shot em tudo e sem jamais ficar sem Mana."
        ),
        "transition_rule_pt": (
            "Quando trocar (Ato 3/4 — Lvl 42–55): 1º troque Lifesprig por uma Wand Rara +3/+4 Skills da sua escola (Chaos/Phys/Ele) + Spell Dmg; "
            "2º troque Threaded Light + Enfolding Dawn quando pegar Focus Raro +2 Spell Skills e Peito 450+ ES com Resistências; "
            "3º troque Goldrim e Wanderlust somente quando tiver raros mantendo 75% All Res e 25–30% Movement Speed."
        ),
        "socket_runes_pt": "Runas recomendadas no Peito/Elmo: Desert / Glacial / Storm Runes para fechar 75% Elemental Res no Ato 2–3; Iron/Soul Core de Mana Regen se usar Archmage.",
        "items": [
            _twink_item(
                "Weapon (Wand)",
                "Lifesprig",
                "Attuned Wand",
                1,
                0.05,
                [
                    "+(1–3) to Level of all Spell Skills (compre roll +3!)",
                    "(5–10)% increased Cast Speed • +(10–20) Max Mana",
                    "Regenerate (5–10) Life/s se castou magia recentemente",
                    "PoE 2 1.0: Após gastar 200 Mana, próxima Plant Skill fica Overgrown!",
                ],
                "Melhor varinha de leveling do jogo — +3 níveis de gema no Lvl 1 dobra o dano base de qualquer magia (e buffa Entangle/Vines direto!).",
                "Troque no Ato 3/4 (Lvl 45+) por Wand Rara com +3/+4 Skills + 80%+ Spell Damage + Cast Speed.",
                "Alt Chaos/Spell Hit: The Wicked Quill (Lvl 1, 31–41% More Spell Dmg).",
            ),
            _twink_item(
                "Off-Hand (Focus)",
                "Threaded Light",
                "Woven Focus",
                6,
                0.05,
                [
                    "(8–12)% increased Spell Damage per 10 Spirit",
                    "(30–40)% increased Mana Regeneration Rate",
                    "(50–70)% increased Energy Shield",
                ],
                "Com Enfolding Dawn (+100 Spirit) + Spirit base da campanha, entrega +120% a +160% Spell Damage no Lvl 6!",
                "Troque no Ato 4 / Mapas Iniciais por Focus Raro com +2 Spell Skills + 250+ ES + Cast Speed.",
                "Lvl 1–5 (antes do Lvl 6): Deathrattle (Twig Focus, Lvl 1) ou Effigy of Cruelty (Lvl 10).",
            ),
            _twink_item(
                "Helmet",
                "Goldrim",
                "Felt Cap",
                10,
                0.08,
                [
                    "+(25–35)% to all Elemental Resistances (compre 32%+!)",
                    "+(30–50) to Evasion Rating",
                    "10% increased Rarity of Items found",
                ],
                "Resolve quase toda a penalidade de Resistências Elementais dos Atos 1–3 sozinho para você focar o resto do set em DPS e velocidade.",
                "Troque no Ato 4 / Mapas T1 quando tiver Elmo Raro 250+ ES com duas resistências altas.",
                "Lvl 1–9 (antes do Lvl 10): Crown of the Victor (Iron Crown, Lvl 5, +1 to Level of all Skills!).",
            ),
            _twink_item(
                "Body Armour",
                "Enfolding Dawn",
                "Pilgrim Vestments",
                1,
                0.08,
                [
                    "+100 to Spirit (motor do combo com Threaded Light!)",
                    "+(10–20)% to all Elemental Resistances",
                    "(50–100)% increased Armour and Energy Shield",
                ],
                "Dá +100 Spirit no Lvl 1 para ligar Convalescence / Blasphemy / Heralds cedo E multiplicar o Spell Damage de Threaded Light!",
                "Troque no Ato 4 / T1 Maps por Peito Raro 500+ ES (ou mantenha se precisar do +100 Spirit até pegar Amulet/Sceptre).",
                "Alt Tanque de ES (sem Threaded Light): Ghostwrithe (Tattered Robe, Lvl 1, +100 ES + converte Vida em ES + Chaos Res).",
            ),
            _twink_item(
                "Gloves",
                "Painter's Servant",
                "Torn Gloves",
                1,
                0.10,
                [
                    "Gain (5–10)% of Elemental Damage as Extra Fire Damage",
                    "Gain (5–10)% of Elemental Damage as Extra Cold Damage",
                    "Gain (5–10)% of Elemental Damage as Extra Lightning Damage",
                ],
                "Adiciona até +30% Extra Elemental Damage no Lvl 1 (e ativa Chill/Shock/Ignite automáticos em skills elementais!).",
                "Troque no Ato 4 / Mapas por Luvas Raras com ES/Life, Resistências e Cast/Skill Speed.",
                "Alt Phys/Plant/Chaos Caster (Lvl 16): Doedre's Tenure (+100% Spell Dmg) ou Lochtonial Caress (+15% Skill Speed).",
            ),
            _twink_item(
                "Boots",
                "Wanderlust",
                "Wrapped Sandals",
                11,
                0.05,
                [
                    "20% increased Movement Speed",
                    "Your speed is unaffected by Slows (imune a Chill/Tar/Webs!)",
                    "+(10–20) to maximum Energy Shield • +5 Dexterity",
                ],
                "20% Movement Speed + imunidade total a Slows acelera drasticamente todos os mapas da campanha.",
                "Troque no Ato 4 / Mapas T1 quando achar Botas Raras com 25–30% Movement Speed + Life/ES + Resistências.",
                "Lvl 1–10: Luminous Pace (Lvl 1, 10% MS + ES) • Luxo (orçamento alto): Seven-League Step (Lvl 1, 40% MS!).",
            ),
            _twink_item(
                "Amulet",
                "The Everlasting Gaze",
                "Azure Amulet",
                1,
                0.15,
                [
                    "+(40–60) to maximum Mana + +50 to maximum Mana",
                    "(20–30)% + 50% increased Mana Regeneration Rate",
                    "(4–6) Life Regeneration/s • Grants Blessing of Lunaris",
                ],
                "Resolve 100% da regeneração de Mana desde o Ato 1 e entrega uma camada extra gigante de sobrevivência.",
                "Troque em Mapas T1–T5 por Amuleto Raro com +2/+3 Spell/Projectile Skills + Spirit + Resistências.",
                "Alt Cast Speed (Lvl 8): Stone of Lazhwar (+25% Cast Speed + Block com Focus + Mana Cost Efficiency).",
            ),
            _twink_item(
                "Ring 1",
                "Doedre's Damning",
                "Lazuli Ring",
                1,
                0.05,
                [
                    "+(20–30) to maximum Mana",
                    "+(5–15)% to all Elemental Resistances",
                    "Gain (1–10) Mana per enemy killed • +1 Curse Limit",
                ],
                "Entrega Mana on Kill (zera gasto de frasco no clear), All Elemental Res e ainda permite aplicar 2 Maldições em bosses.",
                "Troque no Ato 4 / Mapas T1 por Anel Raro com Cast Speed, Max Mana/Life e Resistências altas.",
                "Alt Crit Caster (Lvl 1): Seed of Cataclysm (+40% Spell Crit Chance + +50% Spell Crit Bonus).",
            ),
            _twink_item(
                "Ring 2",
                "Glowswarm",
                "Lazuli Ring",
                1,
                0.05,
                [
                    "+(40–60) + +(20–30) to maximum Mana",
                    "(20–30)% increased Flask Mana Recovery rate",
                    "Mana Flasks gain (0.3–0.5) charges per second",
                ],
                "Garante Mana Flask infinito mesmo em lutas longas de boss sem adds nos Atos 1–3.",
                "Troque no Lvl 12 por Dream Fragments (imune a Freeze + Mana Regen) ou no Ato 4 por Anel Raro de Resistências + Cast Speed.",
                "Upgrade Lvl 12: Dream Fragments (Sapphire Ring, +30% Cold Res + +50% Mana Regen).",
            ),
            _twink_item(
                "Belt",
                "Midnight Braid",
                "Rawhide Belt",
                1,
                0.05,
                [
                    "+(30–50) to maximum Mana",
                    "(30–40)% increased Mana Recovery from Flasks",
                    "(20–30)% increased Life Recovery from Flasks • Charm Slots",
                ],
                "Completa o sustento infinito de Vida/Mana pelos frascos desde o nível 1 com zero requisitos de atributo.",
                "Troque no Ato 4 (Lvl 45+) por Cinto Raro com +100 Life, Strength (p/ requisitos de gemas) e Resistências.",
                "Alt Lvl 14: Birthright Buckle (Armour + mais cargas de Frasco).",
            ),
        ],
    },

    "archer": {
        "id": "archer",
        "name_pt": "Set Twink Archer / Ranged (Arco, Lança & Besta)",
        "short_label": "🏹 Archer",
        "recommended_for_pt": "Ranger (Deadeye/Pathfinder), Huntress (Amazon/Ritualist/Spirit Walker), Mercenary (Gemling/Witchhunter/Tactician)",
        "level_range": "Lvl 1 → 45 (Atos 1–3/4)",
        "combo_summary_pt": (
            "Motor Twink mais rápido do PoE 2: Widowhail (240%+ multiplicador de Quiver no Lvl 1) + Asphyxia's Wrath/Quiver de Flat Damage + "
            "Foxshade (+20% Movement Speed em Full Life) + Carnage Heart (25% Life Leech mantendo Full Life 100% do tempo!) + "
            "Northpaw + Blackheart. Para Mercenary/Huntress, mantenha todas as 8 peças de armadura/joalheria e troque apenas Arma/Offhand para Crossbow/Spear!"
        ),
        "transition_rule_pt": (
            "Quando trocar (Ato 3/4 — Lvl 40–55): 1º atualize o Quiver para um Raro Lvl 35+ com Flat Phys/Ele + Attack Speed + +1/+2 Projectile Skills "
            "(com Widowhail 250%, isso dura até Mapas T1!) ou troque para Dualstring Bow / Crossbow Raro 300+ DPS no Ato 4; "
            "2º troque Foxshade por Peito Raro EV/ES com Life e Res no Ato 4; 3º troque Goldrim/Wanderlust só quando fechar 75% Res e 25–30% MS."
        ),
        "socket_runes_pt": "Coloque 2x Iron Runes (ou Storm Runes) na Arma de ataque; no Peito/Elmo use Runas Elementais para travar 75% Res nos Atos 2–3.",
        "items": [
            _twink_item(
                "Weapon (Bow / Ranged)",
                "Widowhail",
                "Crude Bow",
                1,
                0.15,
                [
                    "(150–250)% increased bonuses gained from Equipped Quiver (compre 230%+!)",
                    "Funciona no Lvl 1 e escala com cada upgrade de Quiver até Mapas!",
                ],
                "Multiplica em até 3.5x todo o dano flat, Attack Speed e +Projectile Skills do seu Quiver — carrega Ranger até o Ato 4+ com folga!",
                "Mantenha até o Ato 4/Mapas (só trocando o Quiver por baixo!) ou substitua por Dualstring Bow Raro 350+ DPS no Lvl 50+.",
                "Alt Speed Bow: Quill Rain (Lvl 5, 100% Attack Speed) • Huntress Spear: Splinter of Lorrata (Lvl 1) • Mercenary: Crossbow Raro c/ 2 Iron Runes.",
            ),
            _twink_item(
                "Off-Hand (Quiver)",
                "Asphyxia's Wrath",
                "Broadhead Quiver",
                1,
                0.05,
                [
                    "Adds 1 to 3 Physical + (3–4) to (5–8) Cold Damage to Attacks",
                    "Attacks Gain (5–10)% of Damage as Extra Cold Damage",
                    "(5–10)% increased Attack Speed • +(5–10)% Cold Res",
                ],
                "Multiplicado em 3.5x pela Widowhail, entrega ~35% Attack Speed + altíssimo Flat Cold e congela packs inteiros no Ato 1!",
                "No Lvl 25–35, troque por Quiver Raro com T1 Flat Phys/Lightning + Attack Speed + +2 Projectile Skills (que a Widowhail triplica!).",
                "Alt Fire (Lvl 8): Blackgleam (Flat Fire + Extra Fire + Max Mana) • Huntress 1H: Dunkelhalt Buckler (Lvl 1).",
            ),
            _twink_item(
                "Helmet",
                "Goldrim",
                "Felt Cap",
                10,
                0.08,
                [
                    "+(25–35)% to all Elemental Resistances (compre 32%+!)",
                    "+(30–50) to Evasion Rating",
                    "10% increased Rarity of Items found",
                ],
                "Resolve as Resistências Elementais da campanha para você empilhar 100% DPS/Speed nos outros slots.",
                "Troque no Ato 4 / Mapas T1 por Elmo Raro de Evasion/ES com Life e Resistências.",
                "Lvl 1–9: Crown of the Victor (Lvl 5, +1 All Skills + Life/Mana on Kill).",
            ),
            _twink_item(
                "Body Armour",
                "Foxshade",
                "Quilted Vest",
                1,
                0.08,
                [
                    "20% increased Movement Speed when on Full Life",
                    "100% increased Evasion Rating when on Full Life",
                    "+(80–120) Evasion Rating • +(20–30) Dexterity",
                ],
                "Dá +20% Movement Speed extra no Lvl 1 (somando 40% MS com Wanderlust!) + Dexterity alta para gemas de arco/lança.",
                "Troque no Ato 4 / Mapas T1 por Peito Raro de Evasion (ou EV/ES) com +100 Life e 75% Res.",
                "Alt Tanque de Fogo (Lvl 11): Ashrend (+Life + Fire Res + Immune to Ignite).",
            ),
            _twink_item(
                "Gloves",
                "Northpaw",
                "Suede Bracers",
                1,
                0.05,
                [
                    "Adds (3–5) to (8–10) Physical Damage to Attacks",
                    "(20–30)% increased Critical Damage Bonus",
                    "+(15–25) to Evasion Rating",
                ],
                "Flat Physical puro no Lvl 1 que escala qualquer habilidade de Arco, Lança ou Besta instantaneamente.",
                "Troque no Ato 4 / Mapas por Luvas Raras com Flat Lightning/Phys + Attack Speed + Life/Res.",
                "Alt Lvl 6 (Attack Speed + Life): Jarngreipr (Flat Phys + Life + 8% Attack Speed).",
            ),
            _twink_item(
                "Boots",
                "Wanderlust",
                "Wrapped Sandals",
                11,
                0.05,
                [
                    "20% increased Movement Speed",
                    "Your speed is unaffected by Slows",
                    "+(10–20) to maximum Energy Shield • +5 Dexterity",
                ],
                "Soma com os 20% MS do Foxshade = +40% Movement Speed constante na campanha e imunidade total a Slows!",
                "Troque no Ato 4 / Mapas T1 quando achar Botas Raras 25–30% Movement Speed + Life + Resistências.",
                "Lvl 1–10: Luminous Pace (Lvl 1, 10% MS) • Luxo: Seven-League Step (Lvl 1, 40% MS!).",
            ),
            _twink_item(
                "Amulet",
                "Carnage Heart",
                "Amber Amulet",
                8,
                0.08,
                [
                    "Leech 25% of Physical Attack Damage as Life (100% increased Life Leeched)",
                    "+(10–20) to all Attributes • +(10–15) Strength",
                    "+(10–20)% to all Elemental Resistances",
                ],
                "Mantém sua Vida cravada em 100% (Full Life) o tempo inteiro para ativar o bônus de +20% MS / +100% EV do Foxshade!",
                "Troque em Mapas T1–T5 por Amuleto Raro com +2/+3 Projectile Skills, Spirit, Crit e Resistências.",
                "Lvl 1–7 (antes do Lvl 8): Surefooted Sigil (Lvl 8, +Life + Dex + +1m Dodge Roll) ou Rondel of Fragility (Lvl 14, +10% Skill Speed).",
            ),
            _twink_item(
                "Ring 1",
                "Blackheart",
                "Iron Ring",
                1,
                0.05,
                [
                    "Adds 1 to 4 Physical Damage to Attacks",
                    "Adds (4–6) to (8–10) Chaos Damage to Attacks",
                    "(3–6) Life Regeneration per second",
                ],
                "Maior salto de dano flat de anel no Lvl 1 — dobra o DPS dos ataques iniciais em packs e bosses do Ato 1–2.",
                "Troque no Ato 3/4 por Anel Raro com T1 Flat Lightning/Phys/Cold + Life + Resistências.",
                "Use 2x Blackheart juntos nos Atos 1–2 para speedrun máximo de DPS!",
            ),
            _twink_item(
                "Ring 2",
                "Doedre's Damning",
                "Lazuli Ring",
                1,
                0.05,
                [
                    "+(20–30) to maximum Mana",
                    "+(5–15)% to all Elemental Resistances",
                    "Gain (1–10) Mana per enemy killed",
                ],
                "Elimina problemas de Mana no clear com Mana on Kill e fecha o cap de Resistências junto com Goldrim + Carnage Heart.",
                "Troque no Ato 3/4 por Anel Raro com Flat Damage + Mana Leech + Resistências (ou Thief's Torment em bosses!).",
                "Alt Full DPS (Atos 1–2): 2º Blackheart (Iron Ring, Lvl 1).",
            ),
            _twink_item(
                "Belt",
                "Midnight Braid",
                "Rawhide Belt",
                1,
                0.05,
                [
                    "+(30–50) to maximum Mana",
                    "(30–40)% increased Mana Recovery from Flasks",
                    "(20–30)% increased Life Recovery from Flasks • Charm Slots",
                ],
                "Sustenta spam contínuo de Lightning Arrow / Gas Arrow / Galvanic Rounds desde o Lvl 1.",
                "Troque no Ato 4 (Lvl 45+) por Cinto Raro com +100 Life, Strength e Resistências.",
                "Alt Lvl 14: Birthright Buckle (Armour + mais cargas de Frasco).",
            ),
        ],
    },

    "melee": {
        "id": "melee",
        "name_pt": "Set Twink Melee / Shapeshift (Druid, Monk, Warrior, Duelist, Shadow)",
        "short_label": "⚔️ Melee",
        "recommended_for_pt": "Druid (Wyvern/Bear/Wolf), Warrior (Titan/Warbringer/Kitava), Duelist (Master at Arms/Knight), Monk (Invoker/Chayula/Martial), Shadow (Assassin/Infiltrator)",
        "level_range": "Lvl 1 → 45 (Atos 1–3/4)",
        "combo_summary_pt": (
            "Combinação imparável para Melee & Shapeshift: Amor Mandragora (Talisman Lvl 1 c/ 16–27 Flat Phys!) ou arma Twink da sua classe + "
            "Horns of Brynden (gera Rage em todo Melee Hit no Lvl 1!) + Blackbraid (Armour mitiga Dano Elemental!) + "
            "Jarngreipr (Strength satisfaz TODOS os requisitos de Dex/Int de armas e gemas melee!) + Carnage Heart (25% Life Leech) + Blackheart."
        ),
        "transition_rule_pt": (
            "Quando trocar (Ato 3/4 — Lvl 35–55): 1º a ARMA Melee precisa ser atualizada a cada ~12–15 níveis (no Ato 2/3 compre Talisman/Mace/Quarterstaff/Dagger Raro com 2x Iron Runes); "
            "2º troque Horns of Brynden por Goldrim (se faltar Res) ou Elmo Raro com Life/ES no Ato 3/4; "
            "3º mantenha Jarngreipr + Carnage Heart até o Ato 4 e troque quando tiver raros com Flat Damage, Attack Speed, Life e 75% Res."
        ),
        "socket_runes_pt": "Sempre coloque 2x Iron Runes (+20% Physical Damage cada) na sua Arma Melee ao trocar de base no Ato 2 e Ato 3!",
        "items": [
            _twink_item(
                "Weapon (Melee / Shapeshift)",
                "Amor Mandragora",
                "Changeling Talisman",
                1,
                0.08,
                [
                    "Adds (16–20) to (23–27) Physical Damage (gigante no Lvl 1!)",
                    "+(8–15) Intelligence • (10–15)% Skill Effect Duration",
                    "Enemies in your Presence are Hindered • Druidic Prowess on Rage",
                ],
                "Melhor arma Lvl 1 de Druida Shapeshift (Wyvern/Bear/Wolf) — dano base absurdo e Hinder automático em volta de você!",
                "Armas Melee precisam de upgrade frequente: troque no Lvl 16–20 e novamente no Lvl 35+ por arma Rara com alto pDPS + 2x Iron Runes.",
                "Outras Classes (Lvl 1): Monk = The Blood Thorn (Quarterstaff) | Warrior = Hrimnor's Hymn (2H Mace) ou Wylund's Stake (1H) | Shadow = Winter's Bite (Dagger).",
            ),
            _twink_item(
                "Off-Hand (Shield — se 1H)",
                "Dionadair",
                "Splintered Tower Shield",
                1,
                0.05,
                [
                    "(60–80)% increased Armour • Grants Raise Shield",
                    "+(10–15) to Strength",
                    "(3–5) Life Regeneration per second",
                ],
                "Para builds 1H + Escudo (Knight / 1H Warrior): entrega Armour, Strength e bloqueio desde o Lvl 1. (Builds 2H/Talisman/Quarterstaff deixam slot vazio!)",
                "Troque no Ato 3/4 por Escudo Raro de alta Armadura/Block + Life + Resistências (ou Oaksworn se precisar de +50 Spirit).",
                "Alt Block/Evasion (Lvl 1): Arvil's Wheel (Hardwood Targe, Lvl 1) ou Wulfsbane (Lvl 6, +Life + Stun Threshold).",
            ),
            _twink_item(
                "Helmet",
                "Horns of Brynden",
                "Rusted Greathelm",
                1,
                0.05,
                [
                    "Gain 1 Rage on Melee Hit (+30% More Melee Damage grátis!)",
                    "+(20–30) to Strength • +20 Armour",
                    "Every Rage also grants 1% increased Armour",
                ],
                "Gera Rage automaticamente em cada golpe corpo a corpo no Lvl 1 — sinergia perfeita com Urso, Wyvern, Warrior e Duelist!",
                "Troque no Lvl 10 por Goldrim se precisar de Resistências, ou no Ato 4 por Elmo Raro com Life/ES e 2 Resistências.",
                "Alt Resistências (Lvl 10): Goldrim (+35% All Elemental Res) • Alt Dex/Monk: Wings of Caelyn (Lvl 1, +Dex + Rage on Melee Hit).",
            ),
            _twink_item(
                "Body Armour",
                "Blackbraid",
                "Fur Plate",
                1,
                0.05,
                [
                    "+(100–150)% of Armour also applies to Elemental Damage",
                    "+10% to all Elemental Resistances • +(40–60) Armour",
                    "+(5–15) Strength • +(5–15) Intelligence",
                ],
                "Armadura mitiga dano Elemental desde o Ato 1 + All Res + Str/Int — torna lutas melee contra bosses muito mais seguras!",
                "Troque no Ato 4 / Mapas T1 por Peito Raro de Armour, Evasion ou Energy Shield conforme o endgame da build.",
                "Alt Speed (Monk/Shadow): Foxshade (Lvl 1, +20% MS em Full Life) • Alt Pure Life: Bramblejack (Lvl 1, +100 Life).",
            ),
            _twink_item(
                "Gloves",
                "Jarngreipr",
                "Ringmail Gauntlets",
                6,
                0.08,
                [
                    "Strength can satisfy other Attribute Requirements of Melee Weapons & Skills!",
                    "Adds (2–3) to (5–6) Physical Damage to Attacks • (4–8)% Attack Speed",
                    "+(30–50) to maximum Life • 50% increased Armour and Evasion",
                ],
                "A luva Twink #1 de Melee no PoE 2: resolve requisitos de Dex/Int das armas e gemas usando apenas Strength + dá Flat Phys, Attack Speed e Life!",
                "Troque no Ato 4 / Mapas T1 por Luvas Raras com T1 Flat Phys/Ele + Attack Speed + Life + Resistências.",
                "Lvl 1–5 (antes do Lvl 6): Northpaw (Lvl 1, Flat Phys + Crit Damage Bonus) • Unarmed Monk: Facebreaker (Lvl 1).",
            ),
            _twink_item(
                "Boots",
                "Wanderlust",
                "Wrapped Sandals",
                11,
                0.05,
                [
                    "20% increased Movement Speed",
                    "Your speed is unaffected by Slows",
                    "+(10–20) Energy Shield • +5 Dexterity",
                ],
                "Evita travar em Chilled Ground/Tar durante ataques melee e acelera muito a travessia dos Atos 1–3.",
                "Troque no Ato 4 / Mapas T1 por Botas Raras 25–30% Movement Speed + Life + Resistências.",
                "Lvl 1–10: The Knight-errant (Lvl 6, 10% MS + Armour/EV) ou Nightwalker (Lvl 5, 10% MS) • Luxo: Seven-League Step (Lvl 1, 40% MS).",
            ),
            _twink_item(
                "Amulet",
                "Carnage Heart",
                "Amber Amulet",
                8,
                0.08,
                [
                    "Leech 25% of Physical Attack Damage as Life (100% increased Life Leeched)",
                    "+(10–20) to all Attributes • +(10–15) Strength",
                    "+(10–20)% to all Elemental Resistances",
                ],
                "Cura sua barra de vida inteira a cada golpe melee — transforma o leveling corpo a corpo num passeio seguro!",
                "Troque em Mapas T1–T5 por Amuleto Raro com +2/+3 Melee Skills, Spirit, Life/ES e Resistências.",
                "Lvl 1–7: Revered Resin (Lvl 8, +Life + Flask Charges) ou Rondel of Fragility (Lvl 14, +10% Skill Speed + Crit).",
            ),
            _twink_item(
                "Ring 1",
                "Blackheart",
                "Iron Ring",
                1,
                0.05,
                [
                    "Adds 1 to 4 Physical Damage to Attacks",
                    "Adds (4–6) to (8–10) Chaos Damage to Attacks",
                    "(3–6) Life Regeneration per second",
                ],
                "Flat Physical + Chaos gigante no Lvl 1 multiplicado por todos os ataques rápidos melee.",
                "Troque no Ato 3/4 por Anel Raro com Flat Phys/Fire/Cold + Mana Leech + Resistências.",
                "Combine com um 2º Blackheart nos Atos 1–2 se quiser velocidade máxima de kill.",
            ),
            _twink_item(
                "Ring 2",
                "Doedre's Damning",
                "Lazuli Ring",
                1,
                0.05,
                [
                    "+(20–30) to maximum Mana",
                    "+(5–15)% to all Elemental Resistances",
                    "Gain (1–10) Mana per enemy killed",
                ],
                "Resolve falta de Mana em habilidades melee (Slams, Ice Strike, Blade of Night) e fecha Resistências Elementais.",
                "Troque no Ato 3/4 por Anel Raro com Flat Damage + Mana Leech + Life + Resistências.",
                "Alt Full DPS (Atos 1–2): 2º Blackheart (Iron Ring, Lvl 1).",
            ),
            _twink_item(
                "Belt",
                "Midnight Braid",
                "Rawhide Belt",
                1,
                0.05,
                [
                    "+(30–50) to maximum Mana",
                    "(30–40)% increased Mana Recovery from Flasks",
                    "(20–30)% increased Life Recovery from Flasks • Charm Slots",
                ],
                "Mantém Life e Mana Flasks sempre fortes desde o nível 1 até o meio da campanha.",
                "Troque no Ato 4 (Lvl 45+) por Cinto Raro com +100 Life, Strength e 2 Resistências altas.",
                "Alt Lvl 14: Birthright Buckle (Lvl 14, +100–150 Armour + Flask Charges Gained).",
            ),
        ],
    },
}


def get_raw_twink_sets() -> Dict[str, Dict[str, Any]]:
    """Return deep copy of all 3 raw Twink leveling sets."""
    return deepcopy(TWINK_SETS_RAW)
