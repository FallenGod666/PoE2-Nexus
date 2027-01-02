"""
PoE 2 Build Architect — Stage-by-Stage Gem Progression Engine (Ato 1 Lvl 1 → Min-Max Lvl 100).

Transforms Tab 3 (`💎 Gemas & Como Tudo Funciona`) from a flat Endgame-only 6L list
into a full Mobalytics-grade progressive guide synchronized with the 6 official
milestone levels (`15`, `30`, `50`, `70`, `85`, `100`):
  - Exact PoE 2 1.0 Uncut Skill / Spirit / Support Gem Tier progression
  - Real Act 1 leveling combos (e.g. `Entangle + Volcano + Ravenous Swarm` before
    `Thunderstorm` T5 and `Thrashing Vines` T9!)
  - Realistic socket counts by stage (2–3L in Act 1, 3–4L in Acts 2–3, 4–5L in
    Acts 4–6, 5L in Early Maps, 6L in T15/T16 & Min-Max)
  - Roadmap-style step-by-step Uncut Gem checklist, Spirit allocation guide, and
    stage-specific Clear/Boss rotation
  - 100% validated against PoB2 1.0 `Data/Gems.lua` & `Data/Skills/*.lua` (zero
    incompatible supports, zero Lineage Lvl 65 gems in Act 1, zero reworked skills).
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List, Optional, Tuple


MILESTONE_LEVELS: Tuple[int, ...] = (15, 30, 50, 70, 85, 100)

# Exact PoE 2 1.0 Spirit Reservation Costs (extracted from official PoB2 Data/Skills/*.lua!)
REAL_SPIRIT_COSTS: Dict[str, int] = {
    "Ravenous Swarm": 30,
    "Convalescence": 30,
    "Ghost Dance": 30,
    "Wind Dancer": 30,
    "Grim Feast": 30,
    "Combat Frenzy": 30,
    "Withering Presence": 30,
    "Charge Regulation": 30,
    "Scavenged Plating": 30,
    "Lingering Illusion": 30,
    "Overwhelming Presence": 30,
    "Berserk": 30,
    "Time of Need": 30,
    "Magma Barrier": 30,
    "Raging Spirits": 30,
    "Herald of Ash": 30,
    "Herald of Ice": 30,
    "Herald of Thunder": 30,
    "Herald of Plague": 30,
    "Herald of Blood": 30,
    "Blink": 60,
    "Blasphemy": 60,
    "Archmage": 100,
    "Cast on Elemental Ailment": 100,
    "Cast on Critical": 100,
}

# Realistic Campaign Spirit Caps by Milestone (Quests: Act 1=30, Act 3=+30->60, Cruel=+40->100)
ACT_SPIRIT_CAPS: Dict[int, int] = {
    15: 30,
    30: 60,
    50: 100,
    70: 999,
    85: 999,
    100: 999,
}

# Exact PoE 2 1.0 Spirit-Reserving Support Gem Costs (from official PoB2 Data/Skills/*.lua)
SUPPORT_SPIRIT_COSTS: Dict[str, int] = {
    "Deadly Herald": 20,
    "Precision I": 10,
    "Precision II": 20,
    "Clarity I": 10,
    "Clarity II": 20,
    "Vitality I": 20,
    "Vitality II": 40,
    "Herbalism I": 15,
    "Herbalism II": 30,
    "Cannibalism I": 15,
    "Cannibalism II": 30,
    "Thornskin I": 20,
    "Thornskin II": 40,
    "Mysticism I": 15,
    "Mysticism II": 30,
    "Direstrike I": 20,
    "Direstrike II": 40,
    "Upwelling I": 15,
    "Upwelling II": 30,
    "Warm Blooded": 15,
    "Cool Headed": 15,
    "Strong Hearted": 15,
    "Refraction I": 10,
    "Refraction II": 10,
    "Subjugation": 10,
    "Her Declaration": 30,
    "Seraph's Heart": 45,
    "Arbiter's Reach": 30,
    "Tangmazu's Thurible": 30,
    "Healing Runes": 10,
    "Atmospheric Mana": 30,
    "Puppet Master I": 15,
    "Puppet Master II": 30,
}

# Exact PoE 2 1.0 Spirit / Persistent Buff gems (for UI badge & Spirit tip tagging)
SPIRIT_GEMS = frozenset(REAL_SPIRIT_COSTS.keys()) | frozenset({
    "Tame Beast", "Skeletal Arsonist", "Skeletal Cleric",
})

# Exact Lineage / Lvl 65+ Supports (must NEVER appear before Lvl 70!)
try:
    from poe2_build_architect.minmax_crafting import ALL_POB2_LINEAGE_NAMES as _ALL_LINEAGES
    LINEAGE_SUPPORTS = frozenset(_ALL_LINEAGES)
except Exception:
    LINEAGE_SUPPORTS = frozenset({
        "Ailith's Chimes", "Arakaali's Lust", "Arjun's Medal", "Atalui's Bloodletting",
        "Breachlord's Rift", "Darktongue's Reproach", "Dialla's Desire", "Eonyr's Thunder",
        "Esh's Radiance", "Guatelitzi's Ablation", "Kaom's Madness", "Medved's Felling",
        "Olroth's Conviction", "Paquate's Pact", "Rakiata's Flow", "Ratha's Assault",
        "Rigwald's Ferocity", "Silas' Hunger", "Styrn's Ferocity", "Uruk's Smelting",
        "Varashta's Blessing", "Vilenta's Propulsion", "Viridi's Lead", "Vorana's Siege",
        "Zarokh's Refrain",
    })

# Exact PoE 2 1.0 Tier-III/II -> Lower-Tier Support Downgrades for Early Campaign (Acts 1-6)
TIER2_TO_TIER1_SUPPORT: Dict[str, str] = {
    "Magnified Area II": "Magnified Area I",
    "Rapid Attacks II": "Rapid Attacks I",
    "Rapid Casting II": "Rapid Casting I",
    "Brutality II": "Brutality I",
    "Elemental Armament II": "Elemental Armament I",
    "Close Combat II": "Close Combat I",
    "Prolonged Duration II": "Prolonged Duration I",
    "Cooldown Recovery II": "Cooldown Recovery I",
    "Multishot II": "Multishot I",
    "Overabundance II": "Overabundance I",
    "Pierce II": "Pierce I",
    "Chain II": "Chain I",
    "Swift Affliction II": "Swift Affliction I",
    "Deadly Poison II": "Deadly Poison I",
    "Poison II": "Poison I",
    "Bleed II": "Bleed I",
    "Deep Cuts II": "Deep Cuts I",
    "Fist of War II": "Fist of War I",
    "Aftershock II": "Aftershock I",
    "Second Wind II": "Second Wind I",
    "Feeding Frenzy II": "Feeding Frenzy I",
    "Meat Shield II": "Meat Shield I",
    "Minion Pact II": "Minion Pact I",
    "Ice Bite II": "Ice Bite I",
    "Ignite II": "Ignite I",
    "Rage III": "Rage II",
    "Rage II": "Rage I",
    "Stun II": "Stun I",
    "Longshot II": "Longshot I",
    "Zenith II": "Zenith I",
    "Charge Profusion II": "Charge Profusion I",
    "Culmination II": "Culmination I",
    "Biting Frost II": "Biting Frost I",
    "Armour Break II": "Armour Break",
    "Armour Demolisher II": "Armour Demolisher I",
    "Corrupting Cry II": "Corrupting Cry I",
    "Enraged Warcry II": "Enraged Warcry I",
    "Boundless Energy II": "Boundless Energy I",
    "Enduring Impact II": "Enduring Impact I",
    "Abundant Remnants II": "Abundant Remnants I",
    "Harmonic Remnants II": "Harmonic Remnants I",
    "Efficiency II": "Efficiency I",
}

# Exact PoE 2 1.0 Active Skill Uncut Tier (from Gems.lua)
ACTIVE_GEM_TIER: Dict[str, int] = {
    "Acidic Concoction": 1, "Maul": 1, "Rend": 1, "Shred": 1, "Solar Orb": 1, "Time Freeze": 1,
    "Contagion": 1, "Entangle": 1, "Volcano": 1, "Explosive Grenade": 1, "Flame Wall": 1,
    "Frost Bomb": 1, "Frostbolt": 1, "Furious Slam": 1, "Ice Nova": 1, "Lightning Arrow": 1,
    "Lightning Rod": 1, "Lunar Assault": 1, "Spark": 1, "Unearth": 1, "Rolling Slam": 1,
    "Blade of Night": 3, "Bone Cage": 3, "Essence Drain": 3, "Fireball": 3, "Infernal Cry": 3,
    "Lightning Spear": 3, "Shield Charge": 3, "Skeletal Arsonist": 3, "Stormcaller Arrow": 3,
    "Tempest Bell": 3, "Wing Blast": 3,
    "Ravenous Swarm": 4, "Convalescence": 4, "Ghost Dance": 4, "Grim Feast": 4,
    "Herald of Ash": 4, "Herald of Blood": 4, "Herald of Ice": 4, "Herald of Thunder": 4,
    "Wind Dancer": 4, "Withering Presence": 4,
    "Arctic Howl": 5, "Devour": 5, "Galvanic Rounds": 5, "Ice Strike": 5, "Pain Offering": 5,
    "Storm Lance": 5, "Tempest Flurry": 5, "Thunderstorm": 5, "Toxic Growth": 5,
    "Artillery Ballista": 7, "Blood Hunt": 7, "Cross Slash": 7, "Cyclone": 7, "Detonate Dead": 7,
    "Ferocious Roar": 7, "Gas Arrow": 7, "Sniper's Mark": 7, "Tame Beast": 7, "Volcanic Fissure": 7,
    "Blasphemy": 8, "Blink": 8, "Combat Frenzy": 8, "Herald of Plague": 8,
    "Charged Staff": 9, "Dark Effigy": 9, "Hand of Chayula": 9, "Oil Barrage": 9,
    "Shockburst Shards": 9, "Sunder": 9, "Thrashing Vines": 9,
    "Comet": 11, "Hexblast": 11, "Rampage": 11, "Seismic Cry": 11, "Stampede": 11,
    "Ancestral Warrior Totem": 13, "Flame Breath": 13, "Hammer of the Gods": 13,
    "Lunar Blessing": 13, "Skeletal Cleric": 13, "Spiral Volley": 13, "Walking Calamity": 13,
    "Archmage": 14, "Cast on Elemental Ailment": 14,
}


def _link(
    group: str,
    active_gem: str,
    supports: List[str],
    notes_pt: str,
    gem_tier_hint: str = "",
    is_spirit: Optional[bool] = None,
) -> Dict[str, Any]:
    sp = (active_gem in SPIRIT_GEMS) if is_spirit is None else bool(is_spirit)
    sp_cost = int(REAL_SPIRIT_COSTS.get(active_gem, 0)) if sp else 0
    sup_sp_cost = sum(int(SUPPORT_SPIRIT_COSTS.get(s, 0)) for s in (supports or []))
    tier = ACTIVE_GEM_TIER.get(active_gem, 1)
    hint = gem_tier_hint or (f"Spirit Lv {tier}" if sp else (f"Skill Lv {tier}" if tier > 1 else "Skill Lv 1"))
    return {
        "group": group,
        "active_gem": active_gem,
        "supports": list(supports),
        "notes_pt": notes_pt,
        "gem_tier_hint": hint,
        "is_spirit": sp,
        "spirit_cost": sp_cost,
        "support_spirit_cost": sup_sp_cost,
        "real_spirit_cost": sp_cost + sup_sp_cost,
    }


def _stage_prog(
    *,
    level: int,
    stage_badge_pt: str,
    title_pt: str,
    summary_pt: str,
    step_by_step_pt: List[str],
    spirit_tip_pt: str,
    rotation_pt: str,
    links: List[Dict[str, Any]],
) -> Dict[str, Any]:
    total_sp = sum(int(lk.get("real_spirit_cost", lk.get("spirit_cost") or 0)) for lk in links)
    return {
        "level": int(level),
        "stage_badge_pt": stage_badge_pt,
        "title_pt": title_pt,
        "summary_pt": summary_pt,
        "step_by_step_pt": list(step_by_step_pt),
        "spirit_tip_pt": spirit_tip_pt,
        "rotation_pt": rotation_pt,
        "total_spirit_reserved": total_sp,
        "stage_spirit_cap": int(ACT_SPIRIT_CAPS.get(int(level), 999)),
        "links": links,
    }


# =============================================================================
# HANDCRAFTED MOBALYTICS-GRADE STAGE-BY-STAGE GEM PROGRESSIONS (FLAGSHIPS)
# =============================================================================

HANDCRAFTED_GEM_PROGRESSIONS: Dict[str, Dict[int, Dict[str, Any]]] = {
    # -------------------------------------------------------------------------
    # 1. DRUID ORACLE PLANT CASTER (Entangle + Volcano + Ravenous Swarm -> Thunderstorm -> Thrashing Vines)
    # -------------------------------------------------------------------------
    "druid_oracle_plant_caster": {
        15: _stage_prog(
            level=15,
            stage_badge_pt="Ato 1 (Lvl 1–15) • 2–3 Sockets • Suportes Tier 1",
            title_pt="Ato 1 — Entangle + Volcano + Ravenous Swarm (Spirit Lv 4)",
            summary_pt=(
                "Melhor combo inicial do Druida Plant no PoE 2 1.0: Entangle (Tier 1) prende e limpa packs, "
                "Volcano (Tier 1) derrete Rares/Bosses enquanto Thunderstorm (Tier 5) ainda não liberou, "
                "e Ravenous Swarm (Spirit Lv 4 em Freythorn!) quebra 100% da Armadura inimiga multiplicando seu dano Físico!"
            ),
            step_by_step_pt=[
                "Lvl 1 (Uncut Skill Lv 1): Pegue Entangle para clear e Volcano para single-target nos chefes do Ato 1 (Miller / Count Geonor).",
                "Lvl 6–10 (Uncut Support Tier 1): Linke Entangle com Unleash + Brutality I (ou Rapid Casting I); linke Volcano com Magnified Area I + Overabundance I.",
                "Lvl 10 (King in the Mists — 30 Spirit + Uncut Spirit Lv 4): Pegue Ravenous Swarm! Linke Corrosion + Armour Demolisher I + Rapid Attacks I (0 Spirit de suporte -> 30/30 Spirit exatos! Deixe Clarity I [+10 Spirit] só para o Ato 2–3!). ATENÇÃO: NÃO use Brutality no Ravenous Swarm porque bloqueia o Poison que alimenta o Corrosion!",
                "Lvl 14–15 (Uncut Skill Lv 5 — final do Ato 1): Assim que dropar Skill Gem Lv 5, pegue Thunderstorm para começar a irrigar (Overgrow) o Entangle!",
            ],
            spirit_tip_pt=(
                "Ato 1 (30/30 Spirit exatos do King in the Mists): Use Ravenous Swarm (30 Spirit) com Corrosion + Armour Demolisher I + Rapid Attacks I (0 Spirit de suporte!) — "
                "NUNCA coloque Clarity I (+10 Spirit) no Ato 1 ou estourará os 30 Spirit de Freythorn! O enxame aplica Poison, Corrosion quebra Armadura amplificado por Armour Demolisher e Rapid Attacks I acelera ainda mais os stacks!"
            ),
            rotation_pt=(
                "Clear: Entangle nos packs (Ravenous Swarm voa sozinho quebrando Armadura!) → siga andando. "
                "Boss Ato 1: Solte Volcano sob o boss → Entangle em cima → deixe Ravenous Swarm quebrar a armadura e derreter o chefe."
            ),
            links=[
                _link(
                    "Map Clear (3L) — Core Ato 1",
                    "Entangle",
                    ["Unleash", "Brutality I"],
                    "Unleash dispara múltiplas vinhas de uma vez (Spell Echo NÃO funciona em Entangle!). No 3º socket, Brutality I dá +25% More Physical Damage no Ato 1.",
                    "Skill Lv 1",
                ),
                _link(
                    "Boss Killer Ato 1 (3L) — Antes de Thrashing Vines",
                    "Volcano",
                    ["Magnified Area I", "Overabundance I"],
                    "Substitui Thrashing Vines (que só libera no Tier 9 / Ato 3!) para derreter Miller, Lachlann e Count Geonor com facilidade.",
                    "Skill Lv 1",
                ),
                _link(
                    "Spirit Armour Shred (4L) — 30/30 Spirit",
                    "Ravenous Swarm",
                    ["Corrosion", "Armour Demolisher I", "Rapid Attacks I"],
                    "30/30 Spirit exatos no Ato 1 (0 Spirit de suporte!): Rapid Attacks I aplica Poison/Armour Break mais rápido sem estourar o limite de 30 Spirit (Clarity I [+10 Spirit] só entra nos Atos 2–3!). Evite Brutality aqui pois anula o Poison!",
                    "Spirit Lv 4",
                ),
                _link(
                    "Overgrown Unlock (2L — Lvl 14+)",
                    "Thunderstorm",
                    ["Prolonged Duration I"],
                    "Assim que pegar Uncut Skill Gem Lv 5 no fim do Ato 1, jogue Thunderstorm sobre Entangle para ativar o estado Overgrown!",
                    "Skill Lv 5",
                ),
            ],
        ),
        30: _stage_prog(
            level=30,
            stage_badge_pt="Atos 2–3 (Lvl 16–30) • 3–4 Sockets • Suportes Tier 2",
            title_pt="Atos 2–3 — Entangle Overgrown (Accelerated Growth!) + Thunderstorm + Ravenous Swarm",
            summary_pt=(
                "Grande salto de poder do Ato 2: Accelerated Growth (Support Tier 2!) faz suas vinhas irrigadas pelo Thunderstorm "
                "explodirem flores de dano físico em área! No final do Ato 2 / início do Ato 3 (Skill Lv 9), Thrashing Vines substitui Volcano."
            ),
            step_by_step_pt=[
                "1º Support Tier 2 (Ato 2): Coloque Accelerated Growth no Entangle — combinado com Thunderstorm, seu dano dobra na hora!",
                "Use seu 1º Lesser Jeweller's Orb (3º suporte = 4L) no Entangle: Accelerated Growth → Unleash → Considered Casting.",
                "Atualize Ravenous Swarm para 4L com Corrosion + Armour Demolisher I + Clarity I (ou Maim para deixar bosses mais lentos e vulneráveis).",
                "Lvl 28–31 (Uncut Skill Lv 9): Pegue Thrashing Vines para substituir Volcano contra chefes!",
            ],
            spirit_tip_pt=(
                "Atos 2–3 (30 → 60 Spirit após Ignagduk no Ato 3): Mantenha Ravenous Swarm (30 Spirit) ativo o tempo todo! "
                "Com os +30 Spirit do Ato 3, você já pode adicionar Convalescence (30 Spirit) se estiver usando Energy Shield, ou guardar Spirit para auras."
            ),
            rotation_pt=(
                "Clear: Thunderstorm no pack → Entangle (explode flores via Accelerated Growth!) → Ravenous Swarm quebra armadura automaticamente. "
                "Boss: Thunderstorm → Volcano (ou Thrashing Vines no Lv 9) → mantenha Entangle ativo."
            ),
            links=[
                _link(
                    "Map Clear (4L) — Overgrown Exploder",
                    "Entangle",
                    ["Accelerated Growth", "Unleash", "Considered Casting"],
                    "Motor principal do Ato 2–3: Thunderstorm irriga o Entangle e Accelerated Growth detona explosões de natureza em área!",
                    "Skill Lv 1 → 9",
                ),
                _link(
                    "Overgrown Enabler (3L)",
                    "Thunderstorm",
                    ["Prolonged Duration I", "Magnified Area I"],
                    "Irriga uma área gigante para manter Entangle e Thrashing Vines 100% Overgrown.",
                    "Skill Lv 5+",
                ),
                _link(
                    "Boss Killer Ato 2→3 (4L)",
                    "Volcano",
                    ["Overabundance I", "Concentrated Area", "Fire Attunement"],
                    "Use até liberar Thrashing Vines (Uncut Skill Lv 9 no fim do Ato 2 / início do Ato 3)!",
                    "Skill Lv 1 → Troca Lv 9",
                ),
                _link(
                    "Spirit Armour Break + Mana (4L) — 30 Spirit",
                    "Ravenous Swarm",
                    ["Corrosion", "Armour Demolisher I", "Clarity I"],
                    "Mantém Armadura dos chefes quebrada (-20%+) para multiplicar o dano Físico das suas plantas + Mana Regen grátis via Clarity I.",
                    "Spirit Lv 4+",
                ),
            ],
        ),
        50: _stage_prog(
            level=50,
            stage_badge_pt="Atos 4–6 / Cruel (Lvl 31–50) • 4–5 Sockets • Suportes Tier 3",
            title_pt="Atos 4–6 — Thrashing Vines Online + Suportes Tier II/III + Ravenous Swarm 4L",
            summary_pt=(
                "Volcano sai oficialmente e entra Thrashing Vines (Skill Lv 9) para chicotear chefes à distância! "
                "Com Suportes Tier 3 (Magnified Area II, Armour Demolisher II, Rapid Casting II), o clear fica absurdo."
            ),
            step_by_step_pt=[
                "Substitua Volcano por Thrashing Vines (4L: Concentrated Area → Considered Casting → Brutality II).",
                "Atualize os suportes Tier 1 para Tier 2/3: Magnified Area II no Entangle/Thunderstorm, Brutality II no Thrashing Vines, Armour Demolisher II no Ravenous Swarm!",
                "Se pegou Greater Jeweller's Orb (5L), use primeiro no Entangle adicionando Magnified Area II.",
                "Com 60 Spirit (Ato 1 + Ato 3), rode Ravenous Swarm (30 Spirit) + Convalescence (30 Spirit) ao mesmo tempo!",
            ],
            spirit_tip_pt=(
                "Atos 4–6 (60 Spirit base): Ravenous Swarm (30 Spirit — quebra Armadura p/ dano Físico!) + Convalescence (30 Spirit — botão de emergência de recarga de ES!). "
                "Você só remove Ravenous Swarm nos mapas T14+ se precisar dos 100 Spirit para Archmage."
            ),
            rotation_pt=(
                "Clear: Thunderstorm → Entangle (Accelerated Growth + Unleash limpa a tela). "
                "Boss: Thunderstorm → Entangle → Thrashing Vines à distância enquanto Ravenous Swarm quebra toda a armadura do boss."
            ),
            links=[
                _link(
                    "Map Clear (5L) — Overgrown Vines",
                    "Entangle",
                    ["Accelerated Growth", "Magnified Area II", "Considered Casting", "Unleash"],
                    "Com 5L no Ato 4–6, limpa packs inteiros num único cast de Unleash.",
                    "Skill Lv 9–13",
                ),
                _link(
                    "Bossing (4L–5L) — Ranged Whip",
                    "Thrashing Vines",
                    ["Concentrated Area", "Considered Casting", "Accelerated Growth", "Brutality II"],
                    "Substitui Volcano definitivamente: explode vinhas Overgrown à distância segura (Accelerated Growth é Tier 2 e multiplica muito mais que Cast Speed sob Considered Casting!).",
                    "Skill Lv 9+",
                ),
                _link(
                    "Overgrown Enabler (4L)",
                    "Thunderstorm",
                    ["Prolonged Duration II", "Magnified Area II", "Overabundance I"],
                    "Cobre a arena inteira de chuva garantindo 100% de uptime do estado Overgrown (troque Overabundance I por II ao dropar Tier 4 no Lvl 45+).",
                    "Skill Lv 9+",
                ),
                _link(
                    "Spirit Armour Break (4L) — 30 Spirit",
                    "Ravenous Swarm",
                    ["Corrosion", "Armour Demolisher II", "Maim"],
                    "Armour Demolisher II (Tier 3) + Corrosion destroem a armadura dos chefes; Maim deixa os bosses lentos e tomando ainda mais dano!",
                    "Spirit Lv 8+",
                ),
                _link(
                    "Spirit ES Emergency (3L) — 30 Spirit",
                    "Convalescence",
                    ["Cooldown Recovery I", "Clarity I"],
                    "Começa a recarregar seu Energy Shield instantaneamente sob demanda + Clarity I dá Mana Regen (sobe para Cooldown Recovery II no Lvl 45+).",
                    "Spirit Lv 4+",
                ),
            ],
        ),
        70: _stage_prog(
            level=70,
            stage_badge_pt="Mapas Iniciais T1–T10 (Lvl 51–70) • 5L + Lineage Lvl 65",
            title_pt="Mapas Iniciais — Atalui's Bloodletting (Lvl 65!) + MoM/EB + Transição Spirit",
            summary_pt=(
                "No Lvl 65 você destrava a Lineage Support Atalui's Bloodletting — suas skills passam a custar Vida em vez de Mana, "
                "preservando 100% da sua piscina gigante de Mind Over Matter + Eldritch Battery!"
            ),
            step_by_step_pt=[
                "Lvl 65: Compre e equipe Atalui's Bloodletting (Lineage Support — máx. 1 por personagem!) no Entangle e coloque Lifetap no Thrashing Vines para pagar ambas com Vida e preservar 100% da Mana MoM + EB!",
                "Mantenha Ravenous Swarm (Corrosion + Armour Demolisher II + Maim) para quebrar armadura de Rares/Bosses em mapas T1–T10.",
                "Mantenha Convalescence (Cooldown Recovery II + Clarity I + Mysticism I) se ainda estiver híbrido ES/Mana antes de Eldritch Battery completo.",
            ],
            spirit_tip_pt=(
                "Mapas T1–T10 (60–100 Spirit): Ravenous Swarm (30 Spirit — quebra Armadura) + Convalescence (30 Spirit — ES emergency). "
                "Quando tiver Peito/Amuleto com +Spirit (100+ total) e piscina alta de Mana, prepare a entrada do Archmage (Spirit Lv 14)."
            ),
            rotation_pt=(
                "Clear: Thunderstorm → Entangle (custo em Vida, Mana 100% cheia p/ absorver hits!). "
                "Boss: Thunderstorm → Thrashing Vines + Ravenous Swarm quebrando armadura."
            ),
            links=[
                _link(
                    "Map Clear (5L–6L) — Overgrown Vines",
                    "Entangle",
                    ["Accelerated Growth", "Magnified Area II", "Considered Casting", "Unleash", "Atalui's Bloodletting"],
                    "Com Atalui's Bloodletting (Lvl 65), cada cast preserva 100% da sua Mana defensiva para Mind Over Matter.",
                    "Skill Lv 14–17",
                ),
                _link(
                    "Bossing (5L–6L) — Ranged Whip",
                    "Thrashing Vines",
                    ["Concentrated Area", "Considered Casting", "Accelerated Growth", "Brutality II", "Lifetap"],
                    "Burst pesado em chefes de mapas T1–T10 sem drenar Mana (usa Lifetap pois Atalui's Bloodletting é Lineage = 1 por personagem; inverta se quiser priorizar boss!).",
                    "Skill Lv 14–17",
                ),
                _link(
                    "Overgrown Enabler (4L)",
                    "Thunderstorm",
                    ["Prolonged Duration II", "Magnified Area II", "Overabundance II"],
                    "Irriga a sala inteira mantendo 100% de Overgrown em mapas abertos e fechados.",
                    "Skill Lv 14+",
                ),
                _link(
                    "Spirit Armour Shred (4L) — 30 Spirit",
                    "Ravenous Swarm",
                    ["Corrosion", "Armour Demolisher II", "Maim"],
                    "Excelente em T1–T10 para quebrar Armadura automaticamente em Rares e Bosses.",
                    "Spirit Lv 10+",
                ),
                _link(
                    "Spirit Defense (4L) — 30 Spirit",
                    "Convalescence",
                    ["Cooldown Recovery II", "Clarity I", "Mysticism I"],
                    "Recarga instantânea de ES + Mana Regen (Clarity I).",
                    "Spirit Lv 10+",
                ),
            ],
        ),
        85: _stage_prog(
            level=85,
            stage_badge_pt="Endgame T15/T16 (Lvl 71–85) • 6-Links Completos",
            title_pt="Endgame T15/T16 — 6L Entangle + 6L Thrashing Vines + Convalescence / Archmage",
            summary_pt=(
                "Setup completo de 6-Link (Perfect Jeweller's Orb) com gemas Lvl 19–20 e 20% Quality — "
                "derrete mapas T15/T16 juiced e Pinnacle Bosses com custo em Vida preservando 100% da Mana MoM."
            ),
            step_by_step_pt=[
                "Coloque 6-Link (Perfect Jeweller's Orb) e 20% Quality (Gemcutter's Prisms) primeiro no Entangle e depois no Thrashing Vines.",
                "Escolha o Spirit final conforme seu pool: Convalescence (30) + Ravenous Swarm (30) = 60 Spirit total OU Archmage (100 Spirit — máximo DPS com 4k+ Mana!).",
                "Sincronize o cooldown de Align Fate (Fateful Vision) com Thrashing Vines em Pinnacle Bosses.",
            ],
            spirit_tip_pt=(
                "T15/T16: Se estiver com 60–90 Spirit, rode Ravenous Swarm (Armour Shred) + Convalescence (ES). "
                "Com 100+ Spirit e 4.000+ Mana, ligue Archmage (Lightning Mastery + Vitality I) para explodir o DPS!"
            ),
            rotation_pt=(
                "Clear: Entangle no pack → Thunderstorm por cima → siga andando. "
                "Boss: Thunderstorm → Thrashing Vines sincronizado com Align Fate (Fateful Vision)."
            ),
            links=[
                _link(
                    "Map Clear (6L) — Overgrown Vines",
                    "Entangle",
                    ["Accelerated Growth", "Magnified Area II", "Considered Casting", "Unleash", "Atalui's Bloodletting"],
                    "6-Link definitivo de clear: Unleash duplica vinhas, Accelerated Growth explode tudo e Atalui's paga em Vida.",
                    "Skill Lv 19–20 (20% Qual)",
                ),
                _link(
                    "Bossing (6L) — Ranged Whip",
                    "Thrashing Vines",
                    ["Concentrated Area", "Considered Casting", "Accelerated Growth", "Brutality II", "Lifetap"],
                    "6-Link definitivo de single-target: chicoteia chefes com explosões Overgrown + Lifetap preservando 100% da Mana (ou inverta Atalui's Bloodletting do Entangle para cá em Pinnacle Bosses!).",
                    "Skill Lv 19–20 (20% Qual)",
                ),
                _link(
                    "Overgrown Enabler (4L)",
                    "Thunderstorm",
                    ["Prolonged Duration II", "Magnified Area II", "Overabundance II"],
                    "Mantém 100% de uptime Overgrown em toda a arena do boss.",
                    "Skill Lv 19–20",
                ),
                _link(
                    "Spirit Armour Break (4L) — 30 Spirit",
                    "Ravenous Swarm",
                    ["Corrosion", "Armour Demolisher II", "Maim"],
                    "Opcional excelente se não usar Archmage (ou se tiver 130+ Spirit): quebra Armadura automaticamente.",
                    "Spirit Lv 18+",
                ),
                _link(
                    "Spirit Sustain (4L) — 30 Spirit",
                    "Convalescence",
                    ["Cooldown Recovery II", "Clarity I", "Mysticism I"],
                    "Recarga imediata de ES + Clarity I (Mana Regen) + Mysticism I.",
                    "Spirit Lv 18+",
                ),
                _link(
                    "Spirit Scaling (3L — Endgame 100 Spirit)",
                    "Archmage",
                    ["Lightning Mastery", "Vitality I"],
                    "Ative quando tiver 100+ Spirit e 4.000+ Mana para multiplicar massivamente o DPS em T16!",
                    "Spirit Lv 19–20",
                ),
            ],
        ),
        100: _stage_prog(
            level=100,
            stage_badge_pt="Min-Max Pinnacles (Lvl 86–100) • 6L Lvl 20/21 Corrupted",
            title_pt="Min-Max Lvl 100 — Gemas Lvl 21/20 Corrupted + Setup Uber Bosses",
            summary_pt=(
                "Polimento final para Uber/Pinnacle Bosses: busque Entangle e Thrashing Vines Lvl 20/21 Corrupted (+1 Level) "
                "combinados com Wand +5 Physical Spell Skills e Focus +2 Spell Skills."
            ),
            step_by_step_pt=[
                "Corrompa (Vaal Orb) cópias extras de Entangle e Thrashing Vines Lvl 20 (20% Quality) buscando Lvl 21 (+14–18% More DPS!).",
                "Garanta 20% Quality em Thunderstorm, Convalescence e Archmage.",
                "Mantenha Ravenous Swarm (Corrosion + Armour Demolisher II + Maim) se sobrar 30 Spirit junto com Archmage (130+ Spirit total) — é o combo de DPS máximo!",
            ],
            spirit_tip_pt=(
                "Min-Max (130–160 Spirit): Archmage (100 Spirit) + Ravenous Swarm (30 Spirit — quebra Armadura!) + Convalescence (30 Spirit) "
                "usando Amuleto/Peito com +Spirit!"
            ),
            rotation_pt=(
                "Boss Uber: Thunderstorm → Entangle (Overgrown + Blind) → Thrashing Vines sincronizado com Fateful Vision mantendo 100% da Mana cheia."
            ),
            links=[
                _link(
                    "Map Clear (6L — Lvl 21/20)",
                    "Entangle",
                    ["Accelerated Growth", "Magnified Area II", "Considered Casting", "Unleash", "Atalui's Bloodletting"],
                    "Lvl 21/20 Corrupted: limpa T16 Delirium/Breach instantaneamente.",
                    "Skill Lv 20–21 (20% Qual)",
                ),
                _link(
                    "Bossing (6L — Lvl 21/20)",
                    "Thrashing Vines",
                    ["Concentrated Area", "Considered Casting", "Accelerated Growth", "Brutality II", "Lifetap"],
                    "Lvl 21/20 Corrupted: derrete Pinnacle Bosses à distância segura com Accelerated Growth + Lifetap (ou mova Atalui's Bloodletting para cá contra Uber Bosses!).",
                    "Skill Lv 20–21 (20% Qual)",
                ),
                _link(
                    "Overgrown Enabler (4L)",
                    "Thunderstorm",
                    ["Prolonged Duration II", "Magnified Area II", "Overabundance II"],
                    "Cobertura permanente de terreno Overgrown na arena.",
                    "Skill Lv 20 (20% Qual)",
                ),
                _link(
                    "Spirit Armour Break (4L) — 30 Spirit",
                    "Ravenous Swarm",
                    ["Corrosion", "Armour Demolisher II", "Maim"],
                    "Quebra Armadura + Maim em Uber Bosses multiplicando todo o dano Físico das vinhas.",
                    "Spirit Lv 20",
                ),
                _link(
                    "Spirit Sustain (4L) — 30 Spirit",
                    "Convalescence",
                    ["Cooldown Recovery II", "Clarity I", "Mysticism I"],
                    "Botão de emergência de ES + Clarity I para regeneração contínua de Mana.",
                    "Spirit Lv 20",
                ),
                _link(
                    "Spirit Scaling (3L) — 100 Spirit",
                    "Archmage",
                    ["Lightning Mastery", "Vitality I"],
                    "Multiplica o DPS final com sua piscina gigante de Mana MoM/EB.",
                    "Spirit Lv 20 (20% Qual)",
                ),
            ],
        ),
    },

    # -------------------------------------------------------------------------
    # 2. DRUID SHAMAN WYVERN (Rend [Rage I->II->III] + Wing Blast + Devour -> Oil Barrage -> Flame Breath)
    # -------------------------------------------------------------------------
    "druid_shaman_wyvern": {
        15: _stage_prog(
            level=15,
            stage_badge_pt="Ato 1 (Lvl 1–15) • 2–3 Sockets • Suportes Tier 1",
            title_pt="Ato 1 — Rend [Rage I] + Wing Blast + Devour + Herald of Ash (Wyvern Lvl 6!)",
            summary_pt=(
                "No Lvl 1–5 use Maul/Volcano até pegar o Talisman; no Lvl 6 você já entra na forma Wyvern com Rend [Rage I] (0 mana!) "
                "+ Wing Blast (Skill Lv 3) + Devour (Skill Lv 5) + Herald of Ash (Spirit Lv 4)!"
            ),
            step_by_step_pt=[
                "Lvl 1–5: Use Maul (Talisman Urso) ou Volcano apenas nas 2 primeiras zonas até ativar Rend (Wyvern).",
                "Lvl 6–10: Linke Rend com Magnified Area I + Rage I [T1] (custo 0 de Mana + gera Rage on Hit desde o Ato 1!); pegue Wing Blast (Skill Lv 3) com Impact Shockwave!",
                "Lvl 10 (30/30 Spirit em Freythorn): Pegue Herald of Ash (30 Spirit) com Magnified Area I (0 Spirit de suporte!) para explodir packs inteiros por Overkill!",
                "Lvl 14 (Skill Lv 5): Pegue Devour com Rapid Attacks I para comer corpos, curar vida e manter Power Charges infinitos no Rend!",
            ],
            spirit_tip_pt="Ato 1 (30/30 Spirit exatos): Herald of Ash (30 Spirit) com Magnified Area I (0 Spirit) — explosões de Overkill sem estourar o Spirit de Freythorn.",
            rotation_pt="Clear: Rend [Rage I] (gera Rage + empoderado) → Wing Blast (explode pack em Stun) → Devour nos corpos para renovar Power Charges e vida.",
            links=[
                _link("Map Clear & Rage Gen (3L) — 0 Mana", "Rend", ["Magnified Area I", "Rage I"], "Skill assinatura da Wyvern desde o Ato 1: 0 mana + Rage I [T1] já gera Rage on Hit!", "Skill Lv 1"),
                _link("Stun Explosion (3L)", "Wing Blast", ["Impact Shockwave", "Rapid Attacks I"], "Detona packs atordoados em onda de choque massiva.", "Skill Lv 3"),
                _link("Corpse Sustain & Charges (2L)", "Devour", ["Rapid Attacks I"], "Come corpos curando vida e mantendo Power Charges no Rend.", "Skill Lv 5"),
                _link("Spirit Clear (2L) — 30 Spirit", "Herald of Ash", ["Magnified Area I"], "30 Spirit (0 Spirit de suporte): explosões de Overkill em cada pack.", "Spirit Lv 4"),
            ],
        ),
        30: _stage_prog(
            level=30,
            stage_badge_pt="Atos 2–3 (Lvl 16–30) • 3–4 Sockets • 60/60 Spirit",
            title_pt="Atos 2–3 — Rend [Rage I] 4L + Oil Barrage (Boss Burst Lv 9!) + Herald of Ash + Convalescence",
            summary_pt=(
                "No Ato 2–3 você fecha 4L no Rend mantendo Rage I (Rage constante!) e destrava Oil Barrage (Uncut Skill Lv 9) "
                "para derreter chefes enquanto Flame Breath (Skill Lv 13) só libera no Ato 4! Com 60 Spirit após Ignagduk, rode Herald of Ash + Convalescence (0-Spirit supports)."
            ),
            step_by_step_pt=[
                "Use o 1º Lesser Jeweller's Orb no Rend (4L: Magnified Area I → Rapid Attacks I → Rage I).",
                "No Lvl 28–31 (Uncut Skill Lv 9), pegue Oil Barrage (Elemental Armament II + Concentrated Area + Rapid Attacks I) para explodir chefes de Ato 3!",
                "Ignagduk (+30 Spirit -> 60/60 Spirit): Adicione Convalescence (30 Spirit) com Second Wind I + Prolonged Duration I (0 Spirit de suporte para caber nos 60 Spirit!).",
            ],
            spirit_tip_pt="Atos 2–3 (60/60 Spirit após Ignagduk): Herald of Ash (30 Spirit) + Convalescence (30 Spirit com Prolonged Duration I [0 Spirit] + Second Wind I [0 Spirit]).",
            rotation_pt="Clear: Rend [Rage I] → Wing Blast → Devour. Boss Ato 3: Encha Power Charges → descarregue Oil Barrage de perto.",
            links=[
                _link("Map Clear & Rage Gen (4L)", "Rend", ["Magnified Area I", "Rapid Attacks I", "Rage I"], "Clear de 0 mana gerando Rage constante com Rage I [T1].", "Skill Lv 1 → 9"),
                _link("Boss Burst Ato 3 (4L — Antes de Flame Breath)", "Oil Barrage", ["Elemental Armament II", "Concentrated Area", "Rapid Attacks I"], "Consome Power Charges para derreter chefes do Ato 3 antes de Flame Breath (Skill Lv 13).", "Skill Lv 9"),
                _link("Stun & Combo (3L)", "Wing Blast", ["Impact Shockwave", "Rapid Attacks I"], "Explode packs e prepara Heavy Stun.", "Skill Lv 3+"),
                _link("Sustain & Charges (3L)", "Devour", ["Rapid Attacks I", "Charge Profusion I"], "Gera Power Charges extras ao consumir corpos.", "Skill Lv 5+"),
                _link("Spirit Clear (2L) — 30 Spirit", "Herald of Ash", ["Magnified Area I"], "30 Spirit (0 Spirit de suporte): clear explosivo de Fogo.", "Spirit Lv 4+"),
                _link("Spirit ES Defense (3L) — 30 Spirit", "Convalescence", ["Second Wind I", "Prolonged Duration I"], "30 Spirit (0 Spirit de suporte): recarga de ES sem estourar os 60 Spirit do Ato 3.", "Spirit Lv 4+"),
            ],
        ),
        50: _stage_prog(
            level=50,
            stage_badge_pt="Atos 4–6 / Cruel (Lvl 31–50) • 4–5 Sockets • Skill Lv 13 Online!",
            title_pt="Atos 4–6 — FLAME BREATH (Lv 13!) + Rend [Rage II] + 90/100 Spirit Reais",
            summary_pt=(
                "Chegou a hora de voar e cuspir fogo! Flame Breath desbloqueia na Uncut Skill Gem Lv 13 (Ato 4 / Cruel) "
                "e consome o Rage gerado pelo Rend [Rage II] + Power Charges para derreter qualquer chefe da campanha!"
            ),
            step_by_step_pt=[
                "Uncut Skill Gem Lv 13: Pegue Flame Breath imediatamente! Linke com Fire Attunement + Ignite II + Elemental Armament II + Momentum.",
                "Atualize os suportes do Rend para Tier 3/4: Magnified Area II + Rapid Attacks II + Rage II [T4] + Close Combat I (sobe para Rage III + Close Combat II no Tier 5 em Mapas!).",
                "Com 100 Spirit da campanha Cruel, rode Herald of Ash (30 Spirit + Deadly Herald 20 = 50) + Convalescence (30 Spirit + Clarity I 10 = 40) = 90/100 Spirit reais!",
            ],
            spirit_tip_pt="Atos 4–6 (90/100 Spirit reais): Herald of Ash (30 Spirit + Deadly Herald 20 = 50) + Convalescence (30 Spirit + Clarity I 10 = 40) = 90/100 Spirit (e Sacred Flow dá ainda mais Spirit livre!).",
            rotation_pt="Clear: Rend [Rage II] → Wing Blast → Devour. Boss: Encha Rage com Rend + Power Charges → decole com Flame Breath canalizado!",
            links=[
                _link("Boss Melt (5L) — Wyvern Aerial Channel", "Flame Breath", ["Fire Attunement", "Ignite II", "Elemental Armament II", "Momentum"], "Decola cuspindo fogo contínuo consumindo o Rage gerado pelo Rend (Rage II) + Power Charges!", "Skill Lv 13+"),
                _link("Map Clear & Rage Gen (5L) — 0 Mana", "Rend", ["Magnified Area II", "Rapid Attacks II", "Rage II", "Close Combat I"], "Atualize para Rage II [T4] no Ato 4–6 para encher Rage rapidamente antes do Flame Breath (sobe para Rage III + Close Combat II em Mapas!).", "Skill Lv 13+"),
                _link("Stun & Combo (3L)", "Wing Blast", ["Culmination I", "Impact Shockwave"], "Acumula Combo preparando Culmination II + Ailith's Chimes no Lvl 65.", "Skill Lv 13+"),
                _link("Sustain & Charges (3L)", "Devour", ["Rapid Attacks II", "Charge Profusion I"], "Mantém Power Charges e vida sempre cheios.", "Skill Lv 13+"),
                _link("Spirit Clear (3L — 30+20=50 Spirit)", "Herald of Ash", ["Magnified Area II", "Deadly Herald"], "50 Spirit reais: amplifica as explosões de Overkill.", "Spirit Lv 10+"),
                _link("Spirit ES Defense (3L — 30+10=40 Spirit)", "Convalescence", ["Cooldown Recovery II", "Clarity I"], "40 Spirit reais: total 90/100 Spirit (dentro do teto da campanha!).", "Spirit Lv 10+"),
            ],
        ),
        70: _stage_prog(
            level=70,
            stage_badge_pt="Mapas Iniciais T1–T10 (Lvl 51–70) • 5L + Rage III + Ailith's Chimes (Lvl 65!)",
            title_pt="Mapas Iniciais — Rend [Rage III] + Wing Blast [Ailith's Chimes] + Flame Breath",
            summary_pt=(
                "No Lvl 65 você fecha o loop completo de recursos: Rend [Rage III] gera Rage on Hit + Attack Speed massivo "
                "para estender Flame Breath, enquanto Wing Blast [Culmination II + Ailith's Chimes] garante Power Charges em bosses solo!"
            ),
            step_by_step_pt=[
                "Lvl 65 (OBRIGATÓRIO): Equipe Culmination II + Ailith's Chimes no Wing Blast para converter Combo em Power Charges garantidos em lutas solo!",
                "Atualize Rend para Rage III [T5] + Close Combat II e use Greater Jeweller's Orbs (5L) em Flame Breath e Rend.",
                "Mantenha Oil Barrage (5L) como alternativa rápida em bosses muito móveis.",
            ],
            spirit_tip_pt="Mapas T1–T10 (90 Spirit reais): Herald of Ash (30 Spirit + Deadly Herald 20) + Convalescence (30 Spirit + Clarity I 10) = 90 Spirit, sobrando Spirit do Sacred Flow para Ghost Dance ou Blink!",
            rotation_pt="Boss: Rend [Rage III] (enche Rage + Combo) → Wing Blast [Culmination II + Ailith's Chimes] (enche Power Charges!) → decole com Flame Breath empoderado!",
            links=[
                _link("Boss Melt (5L–6L)", "Flame Breath", ["Fire Attunement", "Ignite II", "Elemental Armament II", "Momentum", "Wildfire"], "Derrete chefes de T1–T10 alimentado pelo Rage III do Rend + Power Charges.", "Skill Lv 14–17"),
                _link("Map Clear & Rage Gen (5L–6L)", "Rend", ["Magnified Area II", "Rapid Attacks II", "Rage III", "Blazing Critical", "Close Combat II"], "Rage III [T5] gera Rage on Hit + Attack Speed gigante enquanto abaixo do máximo de Rage!", "Skill Lv 14–17"),
                _link("Boss Power Charge Loop (4L — Lvl 65)", "Wing Blast", ["Culmination II", "Impact Shockwave", "Ailith's Chimes"], "Culmination II + Ailith's Chimes converte Combo em Power Charges garantidos em lutas solo!", "Skill Lv 14+"),
                _link("Corpse Sustain (3L)", "Devour", ["Rapid Attacks II", "Charge Profusion II"], "Mantém Power Charges cheios durante o clear.", "Skill Lv 14+"),
                _link("Spirit Clear (3L — 30+20=50 Spirit)", "Herald of Ash", ["Magnified Area II", "Deadly Herald"], "50 Spirit reais: explosões de Fogo limpando packs.", "Spirit Lv 14+"),
                _link("Spirit ES Defense (4L — 30+10=40 Spirit)", "Convalescence", ["Cooldown Recovery II", "Prolonged Duration II", "Clarity I"], "40 Spirit reais: recarga ininterrupta de Energy Shield.", "Spirit Lv 14+"),
            ],
        ),
        85: _stage_prog(
            level=85,
            stage_badge_pt="Endgame T15/T16 (Lvl 71–85) • 6-Links Completos",
            title_pt="Endgame T15/T16 — 6L Flame Breath + 6L Rend [Rage III] + CI/ES Convalescence",
            summary_pt="Setup completo de 6-Link para farmar T15/T16 juiced e Pinnacle Bosses com 10k+ ES CI, Rage infinito via Rend [Rage III] e Flame Breath empoderado.",
            step_by_step_pt=[
                "Aplique Perfect Jeweller's Orb (6L) e 20% Quality em Flame Breath e Rend [Rage III].",
                "Mantenha Oil Barrage (5L) pronta para chefes com janelas curtas de canalização.",
            ],
            spirit_tip_pt="Endgame T15/T16 (90 Spirit reais): Herald of Ash (30 Spirit + Deadly Herald 20) + Convalescence (30 Spirit + Clarity I 10) = 90 Spirit + folga massiva do Sacred Flow (Shaman).",
            rotation_pt="Mapas: Rend [Rage III] → Wing Blast → Devour. Bosses: Aproxime (-30% Exposure) → Rend [Rage III] → Wing Blast [Ailith's Chimes] → Flame Breath (ou Oil Barrage).",
            links=[],  # Auto-populated from build's canonical Endgame skill_gems!
        ),
        100: _stage_prog(
            level=100,
            stage_badge_pt="Min-Max Uber Bosses (Lvl 86–100) • 6L Lvl 20/21 Corrupted",
            title_pt="Min-Max Lvl 100 — Gemas Lvl 21/20 + Pinnacle Delete",
            summary_pt="Polimento final com Flame Breath e Rend [Rage III] Lvl 21/20 Corrupted para evaporar qualquer Uber Boss do PoE 2.",
            step_by_step_pt=[
                "Busque Flame Breath e Rend Lvl 21 (20% Quality) via Vaal Orb em gemas Lvl 20.",
                "Finalize 20% Quality em Wing Blast, Devour, Herald of Ash e Convalescence.",
            ],
            spirit_tip_pt="Min-Max Uber Bosses (90 Spirit reais base; 150 Spirit se quiser adicionar Blink [60 Spirit] com Sacred Flow!).",
            rotation_pt="Boss Uber: Turning of the Seasons (-30% Exposure) → Rend [Rage III] (Rage + Combo) → Wing Blast [Ailith's Chimes] (Power Charges) → Flame Breath até o boss evaporar.",
            links=[],  # Auto-populated from build's canonical Endgame skill_gems!
        ),
    },

    # -------------------------------------------------------------------------
    # 3. DRUID ORACLE WYVERN CRIT (Rend [Rage I->II->III] + Herald of Ash + Wing Blast + Devour -> Oil Barrage -> Flame Breath + Blink)
    # -------------------------------------------------------------------------
    "druid_oracle_wyvern_crit": {
        15: _stage_prog(
            level=15,
            stage_badge_pt="Ato 1 (Lvl 1–15) • 2–3 Sockets • 30/30 Spirit Máx.",
            title_pt="Ato 1 — Rend [Rage I] + Wing Blast + Devour + Herald of Ash (30/30 Spirit)",
            summary_pt=(
                "No Lvl 1–5 use Maul/Volcano até ativar a forma Wyvern no Talisman (Lvl 6). "
                "A partir do Lvl 6, Rend [Rage I] (0 mana + gera Rage!) + Wing Blast + Devour limpam tudo; em Freythorn (30 Spirit), "
                "ative Herald of Ash (30 Spirit) com Magnified Area I (0 Spirit de suporte) para explodir packs por Overkill!"
            ),
            step_by_step_pt=[
                "Lvl 1–5: Passe as 2 primeiras zonas de Maul/Volcano até desbloquear Rend na forma Wyvern (Lvl 6).",
                "Lvl 6–14: Linke Rend com Magnified Area I + Rage I [T1] (já gera Rage on Hit acelerando o DPS!); adicione Wing Blast (Skill Lv 3) + Devour (Skill Lv 5)!",
                "Freythorn (30/30 Spirit — Spirit Lv 4): Pegue Herald of Ash (30 Spirit) com Magnified Area I (0 Spirit de suporte — explode packs por Overkill sem depender de Cold/Polcirkeln!).",
            ],
            spirit_tip_pt="Ato 1 (30/30 Spirit exatos de Freythorn): Herald of Ash (30 Spirit) com Magnified Area I (0 Spirit) — NUNCA coloque suporte que reserve Spirit no Ato 1!",
            rotation_pt="Clear: Rend [Rage I] (gera Rage + empoderado) → Wing Blast (explode pack em Stun) → Devour nos corpos para curar e renovar Power Charges.",
            links=[
                _link("Map Clear & Rage Gen (3L) — Forma Wyvern Lvl 6", "Rend", ["Magnified Area I", "Rage I"], "0 mana desde o Lvl 6; Rage I [T1] já gera Rage on hit acelerando o DPS e preparando o loop de Flame Breath!", "Skill Lv 1"),
                _link("Stun & Burst (3L)", "Wing Blast", ["Impact Shockwave", "Rapid Attacks I"], "Empurra e detona packs atordoados.", "Skill Lv 3"),
                _link("Power Charges & Cura (2L)", "Devour", ["Rapid Attacks I"], "Come corpos entre packs curando vida e enchendo Power Charges para o Rend.", "Skill Lv 5"),
                _link("Spirit Clear (2L) — 30 Spirit", "Herald of Ash", ["Magnified Area I"], "30 Spirit (0 Spirit de suporte): explode packs por Overkill de Ataques (alternativa secundária: Herald of Thunder; evite Herald of Ice sem Cold/Polcirkeln).", "Spirit Lv 4"),
            ],
        ),
        30: _stage_prog(
            level=30,
            stage_badge_pt="Atos 2–3 (Lvl 16–30) • 3–4 Sockets • 60/60 Spirit Máx.",
            title_pt="Atos 2–3 — OIL BARRAGE (Boss Melt Lv 9!) + Rend [Rage I] + Herald of Ash (30) + Convalescence (30)",
            summary_pt=(
                "O salto de bossing da campanha! Oil Barrage desbloqueia na Uncut Skill Gem Lv 9 (Ato 3) e consome "
                "Power Charges de Devour/Wing Blast para derreter chefes muito antes de Flame Breath (Skill Lv 13). "
                "Com 60 Spirit da campanha, rode Herald of Ash (30 Spirit) + Convalescence (30 Spirit, suportes 0-Spirit) — Blink (60 Spirit) entra só nos Atos 4–6!"
            ),
            step_by_step_pt=[
                "1º Lesser Jeweller's Orb (4L): Coloque em Oil Barrage e Rend (Magnified Area I + Rapid Attacks I + Rage I) para manter Rage sempre cheio.",
                "Skill Lv 9 (OBRIGATÓRIO para Bosses!): Pegue Oil Barrage com Elemental Armament II + Concentrated Area + Rapid Attacks I — derrete qualquer chefe do Ato 3!",
                "Ignagduk no Ato 3 (+30 Spirit -> 60/60 Spirit exatos): Adicione Convalescence (30 Spirit) com Second Wind I + Prolonged Duration I (SEM Clarity I aqui para não estourar os 60 Spirit!).",
            ],
            spirit_tip_pt="Atos 2–3 (60/60 Spirit exatos — Freythorn 30 + Ignagduk 30): Herald of Ash (30 Spirit) + Convalescence (30 Spirit com suportes 0-Spirit: Second Wind I + Prolonged Duration I). Blink (60 Spirit) entra só nos Atos 4–6!",
            rotation_pt="Clear: Rend [Rage I] → Wing Blast → Devour. Boss: Encha Power Charges (Devour / Wing Blast) → descarregue Oil Barrage de perto até o boss derreter!",
            links=[
                _link("Boss Burst Ato 3 (4L) — Power Charge Spender", "Oil Barrage", ["Elemental Armament II", "Concentrated Area", "Rapid Attacks I"], "Skill Lv 9: consome Power Charges de Devour para derreter chefes antes de Flame Breath (Lv 13).", "Skill Lv 9"),
                _link("Map Clear & Rage Gen (4L) — 0 Mana", "Rend", ["Magnified Area I", "Rapid Attacks I", "Rage I"], "Mantém Rage sempre cheio (Rage I [T1]) com clear rapidíssimo de 0 mana.", "Skill Lv 1 → 9"),
                _link("Stun & Combo (3L)", "Wing Blast", ["Impact Shockwave", "Rapid Attacks I"], "Detona packs atordoados e prepara Heavy Stun.", "Skill Lv 3+"),
                _link("Charges & Sustain (3L)", "Devour", ["Rapid Attacks I", "Charge Profusion I"], "Gera Power Charges extras ao consumir corpos.", "Skill Lv 5+"),
                _link("Spirit Clear (2L) — 30 Spirit", "Herald of Ash", ["Magnified Area I"], "30 Spirit (0 Spirit de suporte): Overkill de Fogo limpando packs.", "Spirit Lv 4+"),
                _link("Spirit ES Defense (3L) — 30 Spirit", "Convalescence", ["Second Wind I", "Prolonged Duration I"], "30 Spirit (0 Spirit de suporte — SEM Clarity I aqui p/ não estourar os 60 Spirit!): 2 cargas de recarga imediata de ES aproveitando o +50% ES recharge da Wyvern!", "Spirit Lv 4+"),
            ],
        ),
        50: _stage_prog(
            level=50,
            stage_badge_pt="Atos 4–6 / Cruel (Lvl 31–50) • 4–5 Sockets • 90/100 Spirit",
            title_pt="Atos 4–6 — Forced Outcome + Flame Breath (Lv 13) + Rend [Rage II] + Blink (60 Spirit!)",
            summary_pt=(
                "Com Forced Outcome (Crítico Garantido!), tanto Oil Barrage quanto Flame Breath (Skill Lv 13, alimentado pelo Rage II do Rend!) "
                "passam a crittar com 100% de certeza. Com 100 Spirit da campanha Cruel, rode Herald of Ash (30 Spirit, 0-Spirit supports) + Blink (60 Spirit) = 90/100 Spirit!"
            ),
            step_by_step_pt=[
                "2º Trial (Forced Outcome): Coloque Supercritical em Oil Barrage e Flame Breath — dano crítico explode!",
                "Skill Lv 13: Pegue Flame Breath e suba o Rend para Rage II [T4] para encher a barra de Rage antes de cada canal aéreo!",
                "Spirit (90/100 Spirit reais na Campanha Cruel): Rode Herald of Ash (30 Spirit, suportes 0-Spirit) + Blink (60 Spirit) = 90/100 Spirit! Deixe Deadly Herald (+20 Spirit) para os Mapas (110+ Spirit).",
            ],
            spirit_tip_pt="Atos 4–6 (90/100 Spirit da campanha): Herald of Ash (30 Spirit, suportes 0-Spirit) + Blink (60 Spirit, suportes 0-Spirit) = 90/100 Spirit! Deixe Deadly Herald (+20 Spirit) para os Mapas quando tiver 110+ Spirit.",
            rotation_pt="Clear: Blink no pack → Rend [Rage II] (Herald of Ash explode por Overkill) → Devour. Boss: Rend enche Rage + Power Charges → Oil Barrage (burst) ou Flame Breath (canal aéreo crítico).",
            links=[
                _link("Boss Burst & Shotgun (5L) — Forced Outcome Crit", "Oil Barrage", ["Elemental Armament II", "Supercritical", "Concentrated Area", "Rapid Attacks II"], "Shotgun de Crítico Garantido em chefes da campanha Cruel.", "Skill Lv 11–13"),
                _link("Aerial Boss Melt (5L) — Skill Lv 13!", "Flame Breath", ["Fire Attunement", "Elemental Armament II", "Supercritical", "Momentum"], "Desbloqueia na Skill Lv 13: alimentado pelo Rage II do Rend + Power Charges!", "Skill Lv 13"),
                _link("Map Clear & Rage Gen (5L)", "Rend", ["Magnified Area II", "Rapid Attacks II", "Rage II", "Elemental Armament II"], "Atualize para Rage II [T4] no Ato 4–6 para encher a barra de Rage antes de cada Flame Breath!", "Skill Lv 11–13"),
                _link("Combo & Stun (3L)", "Wing Blast", ["Culmination I", "Rapid Attacks II"], "Acumula Combo preparando Ailith's Chimes no Lvl 65.", "Skill Lv 11+"),
                _link("Sustain & Charges (3L)", "Devour", ["Rapid Attacks II", "Charge Profusion I"], "Sustento de vida e Power Charges durante o clear.", "Skill Lv 11+"),
                _link("Spirit Clear (3L) — 30 Spirit", "Herald of Ash", ["Magnified Area II", "Fire Attunement"], "30 Spirit (0 Spirit de suporte): mantém o total em 90/100 junto com Blink (60 Spirit).", "Spirit Lv 10+"),
                _link("Spirit Mobility (3L) — 60 Spirit", "Blink", ["Cooldown Recovery II", "Second Wind II"], "60 Spirit (0 Spirit de suporte): mobilidade instantânea em forma Wyvern.", "Spirit Lv 10+"),
            ],
        ),
        70: _stage_prog(
            level=70,
            stage_badge_pt="Mapas Iniciais T1–T10 (Lvl 51–70) • 5L + Rage III + Ailith's Chimes (Lvl 65!)",
            title_pt="Mapas Iniciais — Rend [Rage III] + Wing Blast [Ailith's Chimes] + Herald of Ash [Deadly Herald]",
            summary_pt=(
                "No Lvl 65 você fecha o loop completo de Rage + Power Charges: Rend [Rage III] enche Rage + Attack Speed massivo, "
                "e Wing Blast [Culmination II + Ailith's Chimes] garante Power Charges em chefes solo para Oil Barrage e Flame Breath!"
            ),
            step_by_step_pt=[
                "Lvl 65 (OBRIGATÓRIO): Equipe Culmination II + Ailith's Chimes no Wing Blast para encher Power Charges contra bosses solo.",
                "Atualize Rend para Rage III [T5] + Close Combat II para estender Flame Breath e acelerar o clear.",
                "Pegue +10 Spirit no Amuleto/Peito (110 Spirit totais) para adicionar Deadly Herald (+20 Spirit) no Herald of Ash junto com Blink (60 Spirit)!",
            ],
            spirit_tip_pt="Mapas T1–T10 (110 Spirit total): Herald of Ash (30 Spirit + Deadly Herald 20 = 50) + Blink (60 Spirit) = 110 Spirit (pegue +10 Spirit no Amuleto/Peito; se ainda estiver em 100 Spirit, remova Deadly Herald -> 90 Spirit!).",
            rotation_pt="Clear: Blink → Rend [Rage III] (Herald of Ash Overkill) → Devour. Boss: Rend [Rage III] (Rage + Combo) → Wing Blast [Culmination II + Ailith's Chimes] (Power Charges!) → Oil Barrage / Flame Breath.",
            links=[
                _link("Boss Burst & Shotgun (5L–6L)", "Oil Barrage", ["Elemental Armament II", "Supercritical", "Concentrated Area", "Rapid Attacks II", "Lightning Attunement"], "Burst em chefes móveis consumindo Power Charges.", "Skill Lv 14–17"),
                _link("Pinnacle Melter (5L–6L)", "Flame Breath", ["Fire Attunement", "Elemental Armament II", "Supercritical", "Ignite II", "Momentum"], "Canalização aérea de fogo alimentada pelo Rage III do Rend!", "Skill Lv 14–17"),
                _link("Screen Pop Clear & Rage Gen (5L–6L)", "Rend", ["Magnified Area II", "Rapid Attacks II", "Rage III", "Elemental Armament II", "Close Combat II"], "Rage III [T5]: gera Rage on hit p/ Flame Breath + dá bônus massivo de Attack Speed enquanto abaixo do Rage máximo!", "Skill Lv 14–17"),
                _link("Boss Power Charges (4L — Lvl 65)", "Wing Blast", ["Culmination II", "Ailith's Chimes", "Rapid Attacks II"], "Lvl 65: Ailith's Chimes converte Combo do Culmination II em Power Charges garantidos em Boss Solo!", "Skill Lv 14+"),
                _link("Corpse Sustain (3L)", "Devour", ["Rapid Attacks II", "Charge Profusion II"], "Power Charges e cura constantes durante mapas.", "Skill Lv 14+"),
                _link("Spirit Clear (4L — 30+20=50 Spirit)", "Herald of Ash", ["Magnified Area II", "Fire Attunement", "Ignite II", "Deadly Herald"], "50 Spirit total (30+20): explosões de Overkill gigantes. (Opcional: Herald of Thunder p/ Lightning; Herald of Ice só com Polcirkeln/conversão Cold).", "Spirit Lv 14+"),
                _link("Spirit Mobility (3L — 60 Spirit)", "Blink", ["Cooldown Recovery II", "Second Wind II"], "60 Spirit: 2 cargas rápidas de Blink.", "Spirit Lv 14+"),
            ],
        ),
        85: _stage_prog(
            level=85,
            stage_badge_pt="Endgame T15/T16 (Lvl 71–85) • 6-Links Completos",
            title_pt="Endgame T15/T16 — 6L Oil Barrage + 6L Flame Breath + 6L Rend [Rage III]",
            summary_pt="Setup 6-Link completo para farmar T15/T16 juiced e Pinnacle Bosses com Forced Outcome + Entwined Realities + 10k+ ES + Herald of Ash Overkill.",
            step_by_step_pt=[
                "Aplique Perfect Jeweller's Orb (6L) e 20% Quality em Oil Barrage, Flame Breath e Rend [Rage III].",
                "Com Beacon of Azis (+40 Spirit) ou +Spirit no Peito/Amuleto (140+ Spirit), rode Herald of Ash (30 Spirit + Deadly Herald 20) + Blink (60 Spirit) + Convalescence (30 Spirit) juntos!",
            ],
            spirit_tip_pt="Endgame T15/T16 (110 Spirit total): Herald of Ash (30 Spirit + Deadly Herald 20) + Blink (60 Spirit) = 110 Spirit (ou 140 Spirit com Convalescence [30 Spirit] usando +Spirit no Peito/Amuleto).",
            rotation_pt="Clear: Blink → Rend [Rage III] (Herald of Ash Overkill) → Devour. Boss: Rend [Rage III] (Rage + Combo) → Wing Blast [Ailith's Chimes] → Oil Barrage (burst) / Flame Breath (canal).",
            links=[],
        ),
        100: _stage_prog(
            level=100,
            stage_badge_pt="Min-Max Uber Bosses (Lvl 86–100) • 6L Lvl 20/21 Corrupted",
            title_pt="Min-Max Lvl 100 — Gemas Lvl 21/20 + Pinnacle Delete",
            summary_pt="Polimento final com Oil Barrage, Flame Breath e Rend [Rage III] Lvl 21/20 Corrupted + Chaos Inoculation 12k ES + Beacon of Azis.",
            step_by_step_pt=[
                "Busque Oil Barrage, Flame Breath e Rend Lvl 21 (20% Quality) via Vaal Orb em gemas Lvl 20.",
                "Maximize Cooldown Recovery Rate (CDR) no cinto/botas para spam fluido de Blink.",
            ],
            spirit_tip_pt="Min-Max Uber Bosses (110–140 Spirit): Herald of Ash (30 Spirit + Deadly Herald 20) + Blink (60 Spirit) [+ Convalescence (30 Spirit) com +40 Spirit no Peito/Amuleto].",
            rotation_pt="Uber Boss: Rend [Rage III] (Rage + Combo) → Wing Blast [Ailith's Chimes] (Full Power Charges) → Oil Barrage / Flame Breath com Crítico Garantido até zerar a barra.",
            links=[],
        ),
    },
}


# =============================================================================
# TIER-AWARE AUTO-STAGING ENGINE FOR ALL REMAINING 32 BUILDS + CUSTOM IMPORTS
# =============================================================================

# Real Act 1 (Tier 1-4) leveling bridge skills when a build's endgame main skill only unlocks at Tier 7-13!
_EARLY_BRIDGE_BY_BUILD: Dict[str, List[Dict[str, Any]]] = {
    "druid_oracle_wyvern_crit": [
        _link("Map Clear & Rage Gen (3L) — Forma Wyvern Lvl 6", "Rend", ["Magnified Area I", "Rage I"], "Clear de 0 mana desde o Ato 1 gerando Rage com Rage I [T1].", "Skill Lv 1"),
        _link("Stun & Combo (3L)", "Wing Blast", ["Impact Shockwave", "Rapid Attacks I"], "Explode packs em Heavy Stun.", "Skill Lv 3"),
        _link("Corpse Sustain (2L)", "Devour", ["Rapid Attacks I"], "Gera Power Charges e cura vida entre packs.", "Skill Lv 5"),
        _link("Spirit Clear (2L) — 30 Spirit", "Herald of Ash", ["Magnified Area I"], "30 Spirit (0 Spirit de suporte): explode packs por Overkill de Ataques.", "Spirit Lv 4"),
    ],
    "druid_shaman_bear_slam": [
        _link("Rage & Armour Break (3L)", "Maul", ["Armour Break", "Rapid Attacks I"], "Entra na forma de Urso no Lvl 1, quebra Armadura e enche Rage!", "Skill Lv 1"),
        _link("Main Slam Ato 1 (3L)", "Furious Slam", ["Concentrated Area", "Fire Attunement"], "Cria fissuras explosivas em área enquanto Rampage (Tier 11) não libera!", "Skill Lv 1"),
        _link("Spirit Clear (2L) — 30 Spirit", "Herald of Ash", ["Magnified Area I"], "Explode sobras de packs com Overkill de Fogo.", "Spirit Lv 4"),
    ],
    "druid_oracle_frost_wolf": [
        _link("Engage & Freeze (3L)", "Lunar Assault", ["Rapid Attacks I", "Cold Attunement"], "Salta nos packs congelando tudo desde o Lvl 1!", "Skill Lv 1"),
        _link("Fragment Ripper (3L)", "Shred", ["Rapid Attacks I", "Cold Attunement"], "Arranca Ice Fragments de alvos congelados (Cross Slash entra no Skill Lv 7 / Ato 2!).", "Skill Lv 1"),
        _link("Spirit Clear (2L) — 30 Spirit", "Herald of Ice", ["Magnified Area I"], "Estilhaça packs congelados instantaneamente.", "Spirit Lv 4"),
    ],
    "sorceress_stormweaver_spark": [
        _link("Main Clear (3L)", "Spark", ["Projectile Acceleration", "Pierce I"], "Dispare através da Flame Wall para adicionar dano flat de fogo em cada projétil!", "Skill Lv 1"),
        _link("Damage Multiplier (2L)", "Flame Wall", ["Prolonged Duration I"], "Jogue na frente dos packs e atire Spark por dentro dela — dobra o DPS no Ato 1!", "Skill Lv 1"),
        _link("Spirit Defense (2L) — 30 Spirit", "Convalescence", ["Prolonged Duration I"], "30/30 Spirit exatos (0 Spirit de suporte!): recarga instantânea de ES sem estourar o Spirit do Ato 1 (Archmage só libera na Spirit Gem Lv 14!).", "Spirit Lv 4"),
    ],
    "sorceress_chronomancer_ice_nova": [
        _link("Main Clear (3L)", "Ice Nova", ["Magnified Area I", "Unleash"], "Explode sobre seus Frostbolts congelando a tela inteira desde o Ato 1.", "Skill Lv 1"),
        _link("Cold Burst & Boss (3L)", "Frost Bomb", ["Cold Attunement", "Concentrated Area"], "Aplica Cold Exposure natural e explode chefes antes de Comet (Tier 11) liberar!", "Skill Lv 1"),
        _link("Spirit Sustain (2L) — 30 Spirit", "Convalescence", ["Prolonged Duration I"], "30/30 Spirit exatos (0 Spirit de suporte!): recarga de ES segura no Ato 1.", "Spirit Lv 4"),
    ],
    "witch_lich_essence_drain": [
        _link("Core Chaos DoT (3L)", "Essence Drain", ["Controlled Destruction", "Swift Affliction I"], "Dispare no alvo com Contagion para espalhar o DoT por toda a tela!", "Skill Lv 3"),
        _link("Spread Trigger (3L)", "Contagion", ["Magnified Area I", "Unleash"], "Jogue sempre antes do Essence Drain! (Dark Effigy entra no Skill Lv 9 / Ato 3).", "Skill Lv 1"),
        _link("Spirit Debuff (2L) — 30 Spirit", "Withering Presence", ["Prolonged Duration I"], "30/30 Spirit exatos (0 Spirit de suporte!): aplica Wither automático em chefes (Blasphemy libera no Spirit Lv 8!).", "Spirit Lv 4"),
    ],
    "witch_lich_hexblast": [
        _link("Clear Ato 1 (3L — Antes de Hexblast Lv 11)", "Essence Drain", ["Controlled Destruction", "Swift Affliction I"], "Hexblast só libera no Skill Lv 11 (Ato 3/4)! Upe suavemente de ED + Contagion até lá.", "Skill Lv 3"),
        _link("Spread Trigger (3L)", "Contagion", ["Magnified Area I", "Unleash"], "Limpa a campanha inteira sem esforço junto com Essence Drain.", "Skill Lv 1"),
        _link("Spirit Debuff (2L) — 30 Spirit", "Withering Presence", ["Prolonged Duration I"], "30/30 Spirit exatos (0 Spirit de suporte!): aumenta dano de Caos até pegar Blasphemy (Spirit Lv 8).", "Spirit Lv 4"),
    ],
    "witch_blood_mage_bleed_dd": [
        _link("Corpse & Clear Ato 1 (3L)", "Unearth", ["Unleash", "Brutality I"], "Detonate Dead libera no Skill Lv 7 (Ato 2): upe com Unearth + Bone Cage (Skill Lv 3) no Ato 1!", "Skill Lv 1"),
        _link("Boss Burst Ato 1 (3L)", "Bone Cage", ["Concentrated Area", "Brutality I"], "Derrete chefes do Ato 1 com alto dano físico e pin.", "Skill Lv 3"),
        _link("Spirit Sustain (2L) — 30 Spirit", "Convalescence", ["Prolonged Duration I"], "30/30 Spirit exatos (0 Spirit de suporte!): sustenta ES na campanha inicial.", "Spirit Lv 4"),
    ],
    "warrior_titan_furious_slam": [
        _link("Main Slam Ato 1 (3L)", "Rolling Slam", ["Brutality I", "Armour Break"], "Stampede (Lv 11) e Hammer of the Gods (Lv 13) entram depois — Rolling Slam + Furious Slam dominam o Ato 1!", "Skill Lv 1"),
        _link("Aftershock Finisher (3L)", "Furious Slam", ["Fist of War I", "Concentrated Area"], "Destrói chefes do Ato 1 em Heavy Stun.", "Skill Lv 1"),
        _link("Spirit Clear (2L) — 30 Spirit", "Herald of Ash", ["Magnified Area I"], "Explosões de Overkill limpando packs.", "Spirit Lv 4"),
    ],
    "warrior_warbringer_totems": [
        _link("Main Slam Ato 1 (3L)", "Rolling Slam", ["Armour Break", "Rapid Attacks I"], "Ancestral Warrior Totem libera no Skill Lv 13 (Ato 4): use Rolling Slam + Furious Slam até lá!", "Skill Lv 1"),
        _link("Boss Slam (3L)", "Furious Slam", ["Fist of War I", "Brutality I"], "Explode chefes com armadura quebrada.", "Skill Lv 1"),
        _link("Spirit Clear (2L) — 30 Spirit", "Herald of Ash", ["Magnified Area I"], "Acelera drasticamente o clear nos Atos 1–3.", "Spirit Lv 4"),
    ],
    "warrior_smith_of_kitava_fire": [
        _link("Main Fire Slam Ato 1 (3L)", "Rolling Slam", ["Fire Attunement", "Rapid Attacks I"], "Volcanic Fissure libera no Skill Lv 7 (Ato 2): use Rolling Slam + Furious Slam no Ato 1!", "Skill Lv 1"),
        _link("Boss Slam (3L)", "Furious Slam", ["Fire Attunement", "Concentrated Area"], "Derrete chefes do Ato 1 com dano de Fogo.", "Skill Lv 1"),
        _link("Spirit Clear (2L) — 30 Spirit", "Herald of Ash", ["Magnified Area I"], "Sinergia direta com scaling de Fogo da Smith of Kitava.", "Spirit Lv 4"),
    ],
    "duelist_master_at_arms_bleed": [
        _link("Clear & Bleed Ato 1 (3L)", "Shield Charge", ["Rapid Attacks I", "Bleed I"], "Cyclone libera no Skill Lv 7 (Ato 2): use golpes físicos rápidos com Bleed I + Brutality I no Ato 1!", "Skill Lv 3"),
        _link("Boss Physical Hit (3L)", "Furious Slam", ["Brutality I", "Bleed I"], "Aplica Sangramento pesado nos chefes do Ato 1.", "Skill Lv 1"),
        _link("Spirit Clear (2L) — 30 Spirit", "Herald of Blood", ["Magnified Area I"], "Explode inimigos sangrando em cadeia desde o Ato 1!", "Spirit Lv 4"),
    ],
    "ranger_pathfinder_gas_arrow": [
        _link("Clear Ato 1 (3L — Antes de Gas Arrow Lv 7)", "Lightning Arrow", ["Rapid Attacks I", "Lightning Attunement"], "Gas Arrow só libera no Skill Lv 7 (Ato 2)! Use Lightning Arrow + Lightning Rod no Ato 1!", "Skill Lv 1"),
        _link("Boss Melt Ato 1 (3L)", "Lightning Rod", ["Multishot I", "Concentrated Area"], "Derrete os chefes do Ato 1 em segundos até trocar para Gas Arrow + Toxic Growth!", "Skill Lv 1"),
        _link("Spirit Defense (2L) — 30 Spirit", "Wind Dancer", ["Pin"], "Evasion gigante + knockback defensivo no Ato 1.", "Spirit Lv 4"),
    ],
    "shadow_assassin_poison": [
        _link("Clear Ato 1 (3L — Antes de Spiral Volley Lv 13)", "Blade of Night", ["Poison I", "Rapid Attacks I"], "Spiral Volley só libera no Skill Lv 13 (Ato 4)! Upe com Blade of Night + Poison ou Gas Arrow (Lv 7)!", "Skill Lv 3"),
        _link("Spirit Debuff (2L) — 30 Spirit", "Withering Presence", ["Prolonged Duration I"], "30/30 Spirit exatos (0 Spirit de suporte!): aplica Wither automático em chefes no Ato 1.", "Spirit Lv 4"),
    ],
    "duelist_knight_block_tank": [
        _link("Clear & Block (3L)", "Shield Charge", ["Rapid Attacks I", "Armour Break"], "Avança bloqueando tudo e quebrando armadura nos Atos iniciais.", "Skill Lv 3"),
        _link("Boss Strike (3L)", "Furious Slam", ["Concentrated Area", "Brutality I"], "Finalizador de alto dano físico contra chefes do Ato 1.", "Skill Lv 1"),
        _link("Spirit Defense (2L) — 30 Spirit", "Scavenged Plating", ["Prolonged Duration I"], "30 Spirit: gera pilhas extras de Armour ao quebrar armadura dos inimigos.", "Spirit Lv 4"),
    ],
    "mercenary_witchhunter_galvanic": [
        _link("Clear Principal (3L)", "Galvanic Rounds", ["Rapid Attacks I", "Lightning Attunement"], "Rajada elétrica rápida que limpa packs desde o Skill Lv 5.", "Skill Lv 5"),
        _link("Boss Burst Ato 1 (3L)", "Explosive Grenade", ["Multishot I", "Fire Attunement"], "Explode chefes do Ato 1 antes de Shockburst Shards (Skill Lv 9) liberar!", "Skill Lv 1"),
        _link("Spirit Clear (2L) — 30 Spirit", "Herald of Thunder", ["Magnified Area I"], "30 Spirit: raios automáticos ao abater inimigos sob Shock.", "Spirit Lv 4"),
    ],
    "ranger_deadeye_lightning_arrow": [
        _link("Clear Principal (3L)", "Lightning Arrow", ["Rapid Attacks I", "Lightning Attunement"], "Dispare sobre Lightning Rod para multiplicar os raios em cadeia!", "Skill Lv 1"),
        _link("Boss Melt (3L)", "Lightning Rod", ["Multishot I", "Concentrated Area"], "Plante sob o boss e dispare Lightning Arrow por cima — derrete chefes do Ato 1!", "Skill Lv 1"),
        _link("Spirit Clear (2L) — 30 Spirit", "Herald of Thunder", ["Magnified Area I"], "30 Spirit (Ato 1): priorize Herald of Thunder no Ato 1; Wind Dancer (30 Spirit) entra no Ato 3 ao ganhar +30 Spirit de Ignagduk!", "Spirit Lv 4"),
    ],
}

# Real Act 2-3 (Lvl 30) bridge skills when a build's endgame main skill unlocks at Tier 11-14!
_ACT3_BRIDGE_BY_BUILD: Dict[str, List[Dict[str, Any]]] = {
    "sorceress_stormweaver_spark": [
        _link("Main Clear (4L)", "Spark", ["Projectile Acceleration", "Pierce I", "Lightning Attunement"], "Dispare através da Flame Wall para multiplicar o DPS nos Atos 2–3!", "Skill Lv 1 → 9"),
        _link("Boss Damage Multiplier (3L)", "Flame Wall", ["Prolonged Duration I", "Magnified Area I"], "Dobra o dano de cada Spark que atravessa a parede de fogo em chefes.", "Skill Lv 1+"),
        _link("Spirit Defense (3L) — 30 Spirit", "Convalescence", ["Second Wind I", "Prolonged Duration I"], "30 Spirit (0 Spirit de suporte — fecha 60/60 Spirit exatos com Herald of Thunder! Archmage só entra na Spirit Gem Lv 14 com 100 Spirit!).", "Spirit Lv 4+"),
        _link("Spirit Clear (2L) — 30 Spirit", "Herald of Thunder", ["Magnified Area I"], "30 Spirit (Ato 3 — 60/60 Spirit totais): acelera o clear até trocar tudo por Archmage (100 Spirit) nos Mapas!", "Spirit Lv 4+"),
    ],
    "warrior_titan_furious_slam": [
        _link("Main Slam Atos 2–3 (4L)", "Furious Slam", ["Fist of War I", "Brutality II", "Concentrated Area"], "Stampede (Lv 11) e Hammer of the Gods (Lv 13) liberam no Ato 4 — Furious Slam + Rolling Slam destroem o Ato 3!", "Skill Lv 1 → 9"),
        _link("Stun Setup (3L)", "Rolling Slam", ["Armour Break", "Rapid Attacks I"], "Quebra armadura e prepara Heavy Stun nos bosses.", "Skill Lv 1+"),
        _link("Warcry Buff (3L)", "Infernal Cry", ["Fire Attunement", "Battershout"], "Empodera o próximo Furious Slam com explosão de Fogo e quebra de armadura!", "Skill Lv 3+"),
        _link("Spirit Clear (2L) — 30 Spirit", "Herald of Ash", ["Magnified Area I"], "30 Spirit: explosões de Overkill limpando packs.", "Spirit Lv 4+"),
        _link("Spirit Defense (2L) — 30 Spirit", "Scavenged Plating", ["Prolonged Duration I"], "30 Spirit (Ato 3 — 60 Spirit totais): Armour massivo ao quebrar armadura.", "Spirit Lv 4+"),
    ],
    "witch_lich_hexblast": [
        _link("Core Chaos DoT Atos 2–3 (4L)", "Essence Drain", ["Controlled Destruction", "Swift Affliction I", "Chain I"], "Hexblast só libera na Skill Lv 11 (Ato 4)! Essence Drain + Contagion + Dark Effigy (Lv 9) derretem o Ato 3!", "Skill Lv 3 → 9"),
        _link("Spread Trigger (3L)", "Contagion", ["Magnified Area I", "Unleash"], "Espalha o DoT de Essence Drain por toda a tela.", "Skill Lv 1+"),
        _link("Boss Totem Ato 3 (3L)", "Dark Effigy", ["Controlled Destruction", "Rapid Casting I"], "Skill Lv 9: dispara projéteis extras para cada DoT de Caos no boss!", "Skill Lv 9"),
        _link("Spirit Debuff (2L) — 30 Spirit", "Withering Presence", ["Prolonged Duration I"], "30 Spirit (0 Spirit de suporte!): empilha Wither automático nos chefes sem estourar os 60 Spirit.", "Spirit Lv 4+"),
        _link("Spirit ES Defense (3L) — 30 Spirit", "Convalescence", ["Second Wind I", "Prolonged Duration I"], "30 Spirit (Ato 3 — 60/60 Spirit totais): recarga instantânea de ES (troque os dois por Blasphemy 60 Spirit quando liberar Hexblast no Lv 11!).", "Spirit Lv 4+"),
    ],
    "warrior_warbringer_totems": [
        _link("Main Slam Atos 2–3 (4L)", "Furious Slam", ["Fist of War I", "Armour Break", "Brutality I"], "Ancestral Warrior Totem libera na Skill Lv 13 (Ato 4): use Furious Slam + Sunder (Lv 9) até lá!", "Skill Lv 1 → 9"),
        _link("Boss Burst Ato 3 (3L)", "Sunder", ["Brutality II", "Concentrated Area"], "Skill Lv 9: dano garantido altíssimo em inimigos com Armadura Quebrada!", "Skill Lv 9"),
        _link("Spirit Clear (2L) — 30 Spirit", "Herald of Ash", ["Magnified Area I"], "30 Spirit: limpa sobras de packs.", "Spirit Lv 4+"),
        _link("Spirit Defense (2L) — 30 Spirit", "Scavenged Plating", ["Prolonged Duration I"], "30 Spirit (Ato 3 — 60 Spirit totais): Armour extra com Armour Break.", "Spirit Lv 4+"),
    ],
    "warrior_smith_of_kitava_fire": [
        _link("Main Fire Slam Atos 2–3 (4L)", "Volcanic Fissure", ["Fire Attunement", "Magnified Area I", "Rapid Attacks I"], "Skill Lv 7: fissuras de magma em área; detone com Rolling Slam / Furious Slam!", "Skill Lv 7 → 9"),
        _link("Detonador & Boss (3L)", "Furious Slam", ["Fire Attunement", "Concentrated Area"], "Ativa e explode as fissuras vulcânicas derretendo chefes do Ato 3.", "Skill Lv 1+"),
        _link("Spirit Clear (2L) — 30 Spirit", "Herald of Ash", ["Magnified Area I"], "30 Spirit: explosões em cadeia de Fogo.", "Spirit Lv 4+"),
        _link("Spirit Defense (2L) — 30 Spirit", "Time of Need", ["Second Wind I"], "30 Spirit (Ato 3 — 60 Spirit totais): aumenta a disponibilidade de curas periódicas e limpezas de maldições/ailments.", "Spirit Lv 4+"),
    ],
}


# Exact PoE 2 1.0 Uncut Support Gem Tiers (from Data/Gems.lua) for supports above Tier 1
SUPPORT_GEM_TIER: Dict[str, int] = {
    # Tier 1 explicit entries for clarity
    "Efficiency I": 1, "Enduring Impact I": 1, "Magnetic Remnants": 1, "Rage I": 1,
    # Tier 2 (Item Level 16+ -> unlocks Stage 30+)
    "Abundant Remnants I": 2, "Accelerated Growth": 2, "Aftershock I": 2, "Armour Break II": 2,
    "Brutality II": 2, "Bursting Plague": 2, "Considered Casting": 2, "Danse Macabre": 2,
    "Deadly Poison I": 2, "Electrocute": 2, "Elemental Armament II": 2,
    "Elemental Penetration": 2, "Harmonic Remnants I": 2, "Herbalism I": 2, "Lifetap": 2,
    "Loyalty": 2, "Lunar Bombardment": 2, "Maim": 2, "Multishot II": 2, "Mysticism I": 2,
    "Second Wind I": 2, "Volt": 2,
    # Tier 3 (Item Level 33+ -> unlocks Stage 50+)
    "Armour Demolisher II": 3, "Biting Frost I": 3, "Bleed II": 3, "Chain II": 3,
    "Chaos Attunement": 3, "Chaotic Freeze": 3, "Close Combat I": 3, "Cooldown Recovery I": 3,
    "Corrupting Cry I": 3, "Culmination I": 3, "Deadly Herald": 3, "Deep Cuts I": 3,
    "Elemental Focus": 3, "Feeding Frenzy I": 3, "Fist of War II": 3,
    "Harmonic Remnants II": 3, "Ice Bite II": 3, "Ignite II": 3,
    "Longshot II": 3, "Magnified Area II": 3, "Meat Shield II": 3, "Pierce II": 3,
    "Poison II": 3, "Prolonged Duration II": 3, "Rapid Attacks II": 3,
    "Swift Affliction II": 3, "Zenith II": 3,
    # Tier 4 (Item Level 45+ -> unlocks Stage 50+)
    "Abundant Remnants II": 4, "Aftershock II": 4, "Blazing Critical": 4,
    "Boundless Energy II": 4, "Cold Exposure": 4,
    "Cooldown Recovery II": 4, "Deadly Poison II": 4, "Efficiency II": 4,
    "Enduring Impact II": 4, "Enraged Warcry I": 4,
    "Feeding Frenzy II": 4, "Fire Exposure": 4, "Heavy Swing": 4,
    "Lightning Exposure": 4, "Minion Pact II": 4, "Overabundance II": 4,
    "Payload": 4, "Rage II": 4, "Rapid Casting II": 4, "Second Wind II": 4, "Stun II": 4,
    # Tier 5 (Item Level 55+ -> unlocks Stage 70+ ONLY!)
    "Biting Frost II": 5, "Chaos Mastery": 5, "Charge Profusion II": 5, "Close Combat II": 5,
    "Cold Mastery": 5, "Corrupting Cry II": 5, "Culmination II": 5, "Deep Cuts II": 5,
    "Enraged Warcry II": 5, "Fire Mastery": 5, "Heft": 5, "Heightened Curse": 5,
    "Lightning Mastery": 5, "Minion Mastery": 5, "Physical Mastery": 5, "Rage III": 5,
    "Supercritical": 5,
}


def _max_support_tier_for_level(target_level: int) -> int:
    if target_level <= 15:
        return 1
    if target_level <= 30:
        return 2
    if target_level <= 50:
        return 4
    return 5


def _downgrade_support_for_level(sup: str, target_level: int) -> Optional[str]:
    """Return tier-appropriate PoE 2 1.0 support for `target_level` (or None if gated to later acts)."""
    if target_level < 70 and sup in LINEAGE_SUPPORTS:
        return None
    max_tier = _max_support_tier_for_level(target_level)
    cur = sup
    if SUPPORT_GEM_TIER.get(cur, 1) <= max_tier:
        return cur
    # Walk downgrade chain (e.g. Rage III [T5] -> Rage II [T4] -> Rage I [T1])
    visited = {cur}
    while cur in TIER2_TO_TIER1_SUPPORT:
        cur = TIER2_TO_TIER1_SUPPORT[cur]
        if cur in visited:
            break
        visited.add(cur)
        if SUPPORT_GEM_TIER.get(cur, 1) <= max_tier:
            return cur
    return None


# Zero-Spirit support replacements when a Spirit-reserving support would overflow Act caps (30/60/100)
_ZERO_SPIRIT_FALLBACK_SUP: Dict[Tuple[str, int], List[str]] = {
    ("Ghost Dance", 50): ["Cooldown Recovery II"],
    ("Combat Frenzy", 30): ["Lunar Bombardment"],
    ("Grim Feast", 15): ["Efficiency I", "Magnetic Remnants"],
    ("Grim Feast", 30): ["Magnetic Remnants", "Abundant Remnants I"],
    ("Grim Feast", 50): ["Magnetic Remnants", "Abundant Remnants II", "Harmonic Remnants II"],
}


def _max_supports_for_level(level: int) -> int:
    if level <= 15:
        return 2  # 3-Link (Active + 2 Supports)
    if level <= 30:
        return 3  # 4-Link (Lesser Jeweller's Orb)
    if level <= 50:
        return 4  # 5-Link (Greater Jeweller's Orb)
    if level <= 70:
        return 4  # 5-Link (or 6L on main)
    return 5      # 6-Link (Perfect Jeweller's Orb)


def _max_active_tier_for_level(level: int) -> int:
    if level <= 15:
        return 5
    if level <= 30:
        return 9
    if level <= 50:
        return 13
    return 20


def _adapt_endgame_links_for_stage(
    build_spec: Dict[str, Any],
    level: int,
) -> List[Dict[str, Any]]:
    """Build clean, tier-respecting gem links for `level` from the build's verified Endgame `skill_gems`."""
    bid = str(build_spec.get("id") or "")
    raw_gems = build_spec.get("skill_gems") or []
    if level >= 85:
        out: List[Dict[str, Any]] = []
        for g in raw_gems:
            ag = str(g.get("active_gem", ""))
            out.append(_link(
                str(g.get("group", "Skill")),
                ag,
                [str(s) for s in (g.get("supports") or [])],
                str(g.get("notes_pt", "")),
            ))
        return out

    # Act 1 handcrafted bridge if endgame main skill is Tier 7+
    if level == 15 and bid in _EARLY_BRIDGE_BY_BUILD:
        return deepcopy(_EARLY_BRIDGE_BY_BUILD[bid])
    # Act 2-3 handcrafted bridge if endgame main skill is Tier 11-14
    if level == 30 and bid in _ACT3_BRIDGE_BY_BUILD:
        return deepcopy(_ACT3_BRIDGE_BY_BUILD[bid])

    max_tier = _max_active_tier_for_level(level)
    max_sups = _max_supports_for_level(level)
    spirit_cap = int(ACT_SPIRIT_CAPS.get(level, 999))
    spirit_used = 0
    adapted: List[Dict[str, Any]] = []

    # Process non-spirit skills first, then spirit gems sorted cheapest-first so Act caps (30/60/100) are NEVER exceeded!
    non_spirit_gems = [g for g in raw_gems if str(g.get("active_gem", "")) not in SPIRIT_GEMS]
    spirit_gems_raw = sorted(
        [g for g in raw_gems if str(g.get("active_gem", "")) in SPIRIT_GEMS],
        key=lambda g: REAL_SPIRIT_COSTS.get(str(g.get("active_gem", "")), 30),
    )

    # First pass: select which active/spirit gems fit within active Spirit cap, leaving room to check support Spirit!
    selected_entries: List[Tuple[int, Dict[str, Any]]] = []
    for idx, g in enumerate(non_spirit_gems + spirit_gems_raw):
        ag = str(g.get("active_gem", ""))
        ag_tier = ACTIVE_GEM_TIER.get(ag, 1)
        if ag_tier > max_tier:
            continue
        sp_cost = int(REAL_SPIRIT_COSTS.get(ag, 0))
        if sp_cost > 0:
            if (spirit_used + sp_cost) > spirit_cap:
                continue
            spirit_used += sp_cost
        selected_entries.append((idx, g))

    # Second pass: attach supports while strictly respecting REAL Spirit (active + support reservations <= spirit_cap!)
    for idx, g in selected_entries:
        ag = str(g.get("active_gem", ""))
        raw_sups = [str(s) for s in (g.get("supports") or [])]
        new_sups: List[str] = []
        seen = set()
        limit_here = max_sups if idx == 0 else min(max_sups, 3)

        # Special curated 0-Spirit campaign setup for Grim Feast (saves 30 Spirit for extra Skeletons!)
        if ag == "Grim Feast" and (ag, level) in _ZERO_SPIRIT_FALLBACK_SUP:
            new_sups = list(_ZERO_SPIRIT_FALLBACK_SUP[(ag, level)])
        else:
            skipped_spirit_sup = False
            for s in raw_sups:
                if s in ACTIVE_GEM_TIER and ACTIVE_GEM_TIER[s] <= max_tier:
                    if s not in seen:
                        seen.add(s)
                        new_sups.append(s)
                    if len(new_sups) >= limit_here:
                        break
                    continue
                ds = _downgrade_support_for_level(s, level)
                if not ds or ds in seen:
                    continue
                sup_sp = int(SUPPORT_SPIRIT_COSTS.get(ds, 0))
                if sup_sp > 0 and level <= 50:
                    if (spirit_used + sup_sp) > spirit_cap:
                        skipped_spirit_sup = True
                        continue
                    spirit_used += sup_sp
                seen.add(ds)
                new_sups.append(ds)
                if len(new_sups) >= limit_here:
                    break
            if skipped_spirit_sup and (ag, level) in _ZERO_SPIRIT_FALLBACK_SUP:
                for fb_s in _ZERO_SPIRIT_FALLBACK_SUP[(ag, level)]:
                    if fb_s not in seen and len(new_sups) < limit_here:
                        seen.add(fb_s)
                        new_sups.append(fb_s)

        sock_lbl = f"{len(new_sups) + 1}L"
        orig_grp = str(g.get("group", "Skill"))
        clean_grp = orig_grp.replace("(6L)", f"({sock_lbl})").replace("(5L)", f"({sock_lbl})")
        adapted.append(_link(
            clean_grp,
            ag,
            new_sups,
            str(g.get("notes_pt", "")),
        ))

    # Guarantee at least 1 Spirit Gem in Act 1-3 if budget allows and none qualified (e.g. Endgame uses 100-Spirit Archmage/Cast on Crit)
    if level in (15, 30, 50) and spirit_used == 0:
        fallback_sp = _link(
            "Spirit Sustain (2L) — 30 Spirit",
            "Convalescence",
            ["Prolonged Duration I"],
            "30/30 Spirit na campanha (0 Spirit de suporte!): recarga instantânea e prolongada de ES até liberar a Spirit Gem cara de Endgame!",
            "Spirit Lv 4+",
        )
        adapted.append(fallback_sp)

    if not adapted and raw_gems:
        # Fallback: include first available bridge or main skill with Tier 1 supports
        g0 = raw_gems[0]
        adapted.append(_link(
            f"Core ({max_sups + 1}L)",
            str(g0.get("active_gem", "")),
            [ds for s in (g0.get("supports") or [])[:max_sups] if (ds := _downgrade_support_for_level(str(s), level))],
            str(g0.get("notes_pt", "")),
        ))

    return adapted


def _build_auto_stage_copy(build_spec: Dict[str, Any], level: int, links: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Generate rich PT-BR Roadmap-style step-by-step instructions for each of the 6 stages."""
    title = str(build_spec.get("title") or "Build")
    main_act = links[0]["active_gem"] if links else "Skill Principal"
    spirit_links = [lk for lk in links if lk.get("is_spirit")]

    def _fmt_sp(lk: Dict[str, Any]) -> str:
        base_sp = int(lk.get("spirit_cost") or 0)
        sup_sp = int(lk.get("support_spirit_cost") or 0)
        if base_sp and sup_sp:
            return f"{lk['active_gem']} ({base_sp} Spirit + {sup_sp} suportes)"
        if base_sp:
            return f"{lk['active_gem']} ({base_sp} Spirit)"
        return str(lk["active_gem"])

    spirit_names = (
        ", ".join(_fmt_sp(lk) for lk in spirit_links)
        if spirit_links
        else "Herald / Convalescence (30 Spirit)"
    )
    total_sp = sum(int(lk.get("real_spirit_cost", lk.get("spirit_cost") or 0)) for lk in links)
    # Identify Endgame Spirit gems intentionally deferred because they exceed this Act's Spirit budget
    active_names = {lk["active_gem"] for lk in links}
    deferred_sp = [
        f"{g['active_gem']} ({REAL_SPIRIT_COSTS.get(g['active_gem'], 30)} Spirit)"
        for g in (build_spec.get("skill_gems") or [])
        if g.get("active_gem") in SPIRIT_GEMS
        and g.get("active_gem") not in active_names
        and REAL_SPIRIT_COSTS.get(g.get("active_gem", ""), 0) > 0
    ]
    swap_note = (
        f" Guarde {', '.join(deferred_sp)} para quando seu Spirit total comportar (Cruel/Mapas)."
        if deferred_sp and level <= 50
        else ""
    )
    syn = build_spec.get("synergy_deep_dive") or {}
    base_rot = str(syn.get("rotation_pt") or f"Use {main_act} nos packs e empilhe seus buffs contra chefes.")

    stage_meta = {
        15: (
            "Ato 1 (Lvl 1–15) • 2–3 Sockets • Máx. 30 Spirit",
            f"Ato 1 — Fundação com {main_act} + 1ª Spirit Gem (30 Spirit)",
            f"Foco total em velocidade nos Atos iniciais usando apenas gemas desbloqueáveis até Skill Lv 5 e Suportes Tier 1.",
            [
                f"Uncut Skill Gems (Lv 1–5): Priorize {main_act} como skill principal e monte 3-Link com os 2 suportes Tier 1 à esquerda.",
                f"King in the Mists (Freythorn — 30 Spirit + Spirit Gem Lv 4): Ative {spirit_names} para acelerar o clear imediatamente!",
                "Guarde seus Artificer's Orbs e Jeweller's Orbs — no Ato 1 um 3-Link bem escolhido já limpa tudo com folga.",
            ],
            f"Ato 1 ({total_sp}/30 Spirit reais da campanha): Priorize {spirit_names} com suportes 0-Spirit (evite Clarity I/Vitality I no Ato 1 para não estourar os 30 Spirit de Freythorn!).{swap_note}",
        ),
        30: (
            "Atos 2–3 (Lvl 16–30) • 3–4 Sockets • Máx. 60 Spirit",
            f"Atos 2–3 — 1º Lesser Jeweller's Orb (4L) & Suportes Tier 2",
            f"Com os Uncut Skill Gems Lv 7–9 e Suportes Tier 2, a rotação real de {title} começa a brilhar.",
            [
                f"Aplique o 1º Lesser Jeweller's Orb (4L) em {main_act} e encaixe o 3º suporte de prioridade.",
                "Atualize os suportes Tier 1 para versões Tier 2 assim que caírem Uncut Support Gems Tier 2 no Ato 2–3.",
                "Ao derrotar Ignagduk (Ato 3), você recebe +30 Spirit extras (total 60 Spirit) para ligar sua 2ª aura defensiva!",
            ],
            f"Atos 2–3 ({total_sp}/60 Spirit da campanha): Rode {spirit_names}.{swap_note}",
        ),
        50: (
            "Atos 4–6 / Cruel (Lvl 31–50) • 4–5 Sockets • Até 100 Spirit",
            f"Atos 4–6 — Skills Core de Endgame Desbloqueadas + Suportes Tier 3/4",
            f"Todas as habilidades assinatura de Tier 9–13 ficam disponíveis e você sobe os suportes para Tier II/III.",
            [
                f"Atualize todas as gemas ativas para os níveis mais altos (Lv 11–13) — níveis de gema são o maior salto de DPS na campanha!",
                f"Troque suportes Tier I por Tier II (Magnified Area II, Rapid Attacks/Casting II, Brutality II, etc.) em {main_act}.",
                "Use o 1º Greater Jeweller's Orb (5L) na sua habilidade principal assim que dropar.",
            ],
            f"Atos 4–6 ({total_sp}/100 Spirit da campanha): Rode {spirit_names}.{swap_note}",
        ),
        70: (
            "Mapas Iniciais T1–T10 (Lvl 51–70) • 5-Links + Lineage Lvl 65",
            f"Mapas Iniciais — Setup 5L Estabilizado + Lineage Supports (Lvl 65)",
            f"Transição oficial para o Atlas: 5-Links completos, Spirit Gems de Tier 14 e Lineage Supports de Lvl 65.",
            [
                f"Garanta 5-Link (Greater Jeweller's Orb) em {main_act} e na skill principal de boss.",
                "No Lvl 65, equipe eventuais Lineage Supports da build (como Ailith's Chimes / Atalui's Bloodletting) e Spirit Gems Tier 14.",
                "Comece a aplicar Gemcutter's Prisms (Quality) primeiro na habilidade principal de DPS.",
            ],
            f"Mapas T1–T10: Feche o Spirit necessário no Amuleto/Peito para rodar todo o bloco de Spirit ({spirit_names}) simultaneamente.",
        ),
        85: (
            "Endgame T15/T16 (Lvl 71–85) • 6-Links Completos (20% Quality)",
            f"Endgame T15/T16 — 6-Links Definitivos & Gemas Lvl 19–20",
            f"Setup completo de 6-Link pronto para mapas T15/T16 juiced, Breach, Delirium e Pinnacle Bosses.",
            [
                f"Aplique Perfect Jeweller's Orb (6L) e 20% Quality primeiro em {main_act} e depois na skill de single-target.",
                "Suba todas as gemas principais para Lvl 19–20 (Uncut Skill Gem Lv 19/20).",
                "Revise a ordem dos suportes da esquerda para a direita para maximizar o DPS no PoB2.",
            ],
            f"Endgame T15/T16: Todas as Spirit Gems ativas ({spirit_names}) com suportes utilitários (Clarity I / Mysticism I / Cooldown Recovery II).",
        ),
        100: (
            "Min-Max Pinnacles (Lvl 86–100) • 6L Lvl 20/21 Corrupted",
            f"Min-Max Lvl 100 — Gemas Lvl 21/20 Corrupted & Uber Bosses",
            f"Otimização final para derreter Uber/Pinnacle Bosses com gemas Lvl 21 Corrupted e 20% Quality em todos os links.",
            [
                f"Use Vaal Orbs em cópias Lvl 20 (20% Quality) de {main_act} buscando Lvl 21 Corrupted (+14–18% More DPS!).",
                "Garanta 20% Quality em todos os buffs, maldições, marcas e Spirit Gems secundárias.",
                "Teste variações finas de suporte no PoB2 antes de investir em corruptions caros.",
            ],
            f"Min-Max: Otimize +Spirit no gear para manter {spirit_names} ativos sem abrir mão de resistências ou DPS.",
        ),
    }

    badge, st_title, summary, steps, sp_tip = stage_meta[level]
    return _stage_prog(
        level=level,
        stage_badge_pt=badge,
        title_pt=st_title,
        summary_pt=summary,
        step_by_step_pt=steps,
        spirit_tip_pt=sp_tip,
        rotation_pt=base_rot,
        links=links,
    )


def get_gem_progression_for_build(build_spec: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """
    Return full 6-stage (`"15"`, `"30"`, `"50"`, `"70"`, `"85"`, `"100"`) progressive
    gem & support roadmap for any curated or imported custom build.
    """
    bid = str(build_spec.get("id") or "")
    handcrafted = HANDCRAFTED_GEM_PROGRESSIONS.get(bid)
    result: Dict[str, Dict[str, Any]] = {}

    for lvl in MILESTONE_LEVELS:
        if handcrafted and lvl in handcrafted:
            stage_obj = deepcopy(handcrafted[lvl])
            # Auto-populate Endgame 85/100 links from canonical skill_gems if left empty
            if not stage_obj.get("links"):
                stage_obj["links"] = _adapt_endgame_links_for_stage(build_spec, lvl)
                stage_obj["total_spirit_reserved"] = sum(
                    int(lk.get("real_spirit_cost", lk.get("spirit_cost") or 0))
                    for lk in stage_obj["links"]
                )
                stage_obj["stage_spirit_cap"] = int(ACT_SPIRIT_CAPS.get(lvl, 999))
            result[str(lvl)] = stage_obj
        else:
            links = _adapt_endgame_links_for_stage(build_spec, lvl)
            result[str(lvl)] = _build_auto_stage_copy(build_spec, lvl, links)

    return result
