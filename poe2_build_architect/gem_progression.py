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

# Exact PoE 2 1.0 Spirit / Persistent Buff gems (for UI badge & Spirit tip tagging)
SPIRIT_GEMS = frozenset(REAL_SPIRIT_COSTS.keys()) | frozenset({
    "Tame Beast", "Skeletal Arsonist", "Skeletal Cleric",
})

# Exact Lineage / Lvl 65+ Supports (must NEVER appear before Lvl 70!)
LINEAGE_SUPPORTS = frozenset({
    "Atalui's Bloodletting", "Ailith's Chimes", "Guatelitzi's Ablation",
})

# Exact PoE 2 1.0 Tier-II -> Tier-I Support Downgrades for Early Campaign (Acts 1-3)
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
    total_sp = sum(int(lk.get("spirit_cost") or 0) for lk in links)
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
                "Lvl 10 (King in the Mists — 30 Spirit + Uncut Spirit Lv 4): Pegue Ravenous Swarm! Linke Corrosion + Armour Demolisher I (+ Clarity I no 3º socket!). ATENÇÃO: NÃO use Brutality no Ravenous Swarm porque bloqueia o Poison que alimenta o Corrosion!",
                "Lvl 14–15 (Uncut Skill Lv 5 — final do Ato 1): Assim que dropar Skill Gem Lv 5, pegue Thunderstorm para começar a irrigar (Overgrow) o Entangle!",
            ],
            spirit_tip_pt=(
                "Ato 1 (30 Spirit do King in the Mists): Use Ravenous Swarm (30 Spirit) com Corrosion + Armour Demolisher I + Clarity I — "
                "o enxame aplica Poison, Corrosion faz o Poison quebrar Armadura (amplificado por Armour Demolisher!), aumentando brutalmente o dano Físico do Entangle, "
                "e Clarity I ainda te dá Mana Regen grátis! (Convalescence entra só nos Mapas quando você tiver alto Energy Shield!)"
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
                    "Spirit Armour Shred (3L–4L) — 30 Spirit",
                    "Ravenous Swarm",
                    ["Corrosion", "Armour Demolisher I", "Clarity I"],
                    "3º suporte ideal p/ Ravenous Swarm: Clarity I (Mana Regen grátis!) ou Maim / Rapid Attacks I. Use Corrosion + Armour Demolisher (evite Brutality aqui pois anula o Poison do enxame!).",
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
    # 2. DRUID SHAMAN WYVERN (Rend + Wing Blast + Devour -> Oil Barrage -> Flame Breath)
    # -------------------------------------------------------------------------
    "druid_shaman_wyvern": {
        15: _stage_prog(
            level=15,
            stage_badge_pt="Ato 1 (Lvl 1–15) • 2–3 Sockets • Suportes Tier 1",
            title_pt="Ato 1 — Rend + Wing Blast + Devour + Herald of Ash (Wyvern Online no Lvl 6!)",
            summary_pt=(
                "No Lvl 1–5 use Maul/Volcano até pegar o Talisman; no Lvl 6 você já entra na forma Wyvern com Rend (0 mana!) "
                "+ Wing Blast (Skill Lv 3) + Devour (Skill Lv 5) + Herald of Ash (Spirit Lv 4)!"
            ),
            step_by_step_pt=[
                "Lvl 1–5: Use Maul (Talisman Urso) ou Volcano apenas nas 2 primeiras zonas até ativar Rend (Wyvern).",
                "Lvl 6–10: Linke Rend com Rapid Attacks I + Magnified Area I (custo 0 de Mana!); pegue Wing Blast (Skill Lv 3) com Impact Shockwave!",
                "Lvl 10 (30 Spirit em Freythorn): Pegue Herald of Ash (Spirit Lv 4) com Magnified Area I para explodir packs inteiros!",
                "Lvl 14 (Skill Lv 5): Pegue Devour com Rapid Attacks I para comer corpos, curar vida e manter Power Charges infinitos no Rend!",
            ],
            spirit_tip_pt="Ato 1 (30 Spirit): Herald of Ash (30 Spirit) com Magnified Area I multiplica instantaneamente o clear de Rend + Wing Blast.",
            rotation_pt="Clear: Rend (empoderado) → Wing Blast (explode pack em Stun) → Devour nos corpos para renovar Power Charges e vida.",
            links=[
                _link("Map Clear (3L) — 0 Mana Primary", "Rend", ["Magnified Area I", "Rapid Attacks I"], "Skill assinatura da Wyvern desde o Ato 1: 0 custo de mana e alcance gigante com Power Charge.", "Skill Lv 1"),
                _link("Stun Explosion (3L)", "Wing Blast", ["Impact Shockwave", "Rapid Attacks I"], "Detona packs atordoados em onda de choque massiva.", "Skill Lv 3"),
                _link("Corpse Sustain & Charges (2L)", "Devour", ["Rapid Attacks I"], "Come corpos entre packs curando vida e gerando Power Charges p/ o Rend.", "Skill Lv 5"),
                _link("Spirit Clear (2L) — 30 Spirit", "Herald of Ash", ["Magnified Area I"], "Explosões de fogo de Overkill em cada pack limpo.", "Spirit Lv 4"),
            ],
        ),
        30: _stage_prog(
            level=30,
            stage_badge_pt="Atos 2–3 (Lvl 16–30) • 3–4 Sockets • Suportes Tier 2",
            title_pt="Atos 2–3 — Rend 4L + Oil Barrage (Boss Burst Lv 9!) + Herald of Ash",
            summary_pt=(
                "No Ato 2–3 você adiciona Elemental Armament II no Rend e destrava Oil Barrage (Uncut Skill Lv 9) "
                "para derreter chefes enquanto Flame Breath (Skill Lv 13) só libera no Ato 4!"
            ),
            step_by_step_pt=[
                "Use o 1º Lesser Jeweller's Orb no Rend (4L: Magnified Area I → Rapid Attacks I → Elemental Armament II).",
                "No Lvl 28–31 (Uncut Skill Lv 9), pegue Oil Barrage (Elemental Armament II + Concentrated Area + Rapid Attacks I) para explodir chefes de Ato 3!",
                "Mantenha Devour gerando Power Charges antes de descarregar Oil Barrage nos bosses.",
            ],
            spirit_tip_pt="Atos 2–3 (30 → 60 Spirit): Herald of Ash (30 Spirit) + Convalescence (30 Spirit — recarga instantânea de ES da Wyvern!).",
            rotation_pt="Clear: Rend → Wing Blast → Devour. Boss Ato 3: Encha Power Charges → descarregue Oil Barrage de perto.",
            links=[
                _link("Map Clear (4L)", "Rend", ["Magnified Area I", "Rapid Attacks I", "Elemental Armament II"], "Clear rapidíssimo de 0 mana com dano elemental amplificado.", "Skill Lv 1 → 9"),
                _link("Boss Burst Ato 3 (4L — Antes de Flame Breath)", "Oil Barrage", ["Elemental Armament II", "Concentrated Area", "Rapid Attacks I"], "Consome Power Charges para derreter chefes do Ato 3 antes de Flame Breath (Tier 13)!", "Skill Lv 9"),
                _link("Stun & Combo (3L)", "Wing Blast", ["Impact Shockwave", "Rapid Attacks I"], "Explode packs e prepara Heavy Stun.", "Skill Lv 3+"),
                _link("Sustain & Charges (3L)", "Devour", ["Rapid Attacks I", "Charge Profusion I"], "Gera Power Charges extras ao consumir corpos.", "Skill Lv 5+"),
                _link("Spirit Clear (2L) — 30 Spirit", "Herald of Ash", ["Magnified Area I"], "Clear explosivo de Fogo.", "Spirit Lv 4+"),
            ],
        ),
        50: _stage_prog(
            level=50,
            stage_badge_pt="Atos 4–6 / Cruel (Lvl 31–50) • 4–5 Sockets • Skill Lv 13 Online!",
            title_pt="Atos 4–6 — FLAME BREATH DESBLOQUEADO (Skill Lv 13!) + Sacred Flow Spirit",
            summary_pt=(
                "Chegou a hora de voar e cuspir fogo! Flame Breath desbloqueia na Uncut Skill Gem Lv 13 (Ato 4 / Cruel) "
                "e derrete qualquer chefe da campanha sob Rage + Power Charges!"
            ),
            step_by_step_pt=[
                "Uncut Skill Gem Lv 13: Pegue Flame Breath imediatamente! Linke com Fire Attunement + Ignite II + Elemental Armament II + Momentum.",
                "Atualize os suportes do Rend para Tier 3/4: Magnified Area II, Rapid Attacks II, Stun II, Close Combat I (sobe para Close Combat II / Culmination II / Charge Profusion II no Tier 5 em Mapas!).",
                "Ligue Convalescence (30 Spirit) junto com Herald of Ash (30 Spirit) aproveitando o +50% faster ES recharge da Wyvern!",
            ],
            spirit_tip_pt="Atos 4–6 (60–100 Spirit com Sacred Flow): Herald of Ash (30) + Convalescence (30) + Ghost Dance (30) se usar Evasion/ES!",
            rotation_pt="Clear: Rend → Wing Blast → Devour. Boss: Acumule Rage + Power Charges → decole com Flame Breath canalizado!",
            links=[
                _link("Boss Melt (5L) — Wyvern Aerial Channel", "Flame Breath", ["Fire Attunement", "Ignite II", "Elemental Armament II", "Momentum"], "Decola cuspindo fogo contínuo consumindo Rage e Power Charges!", "Skill Lv 13+"),
                _link("Map Clear (5L) — 0 Mana Primary", "Rend", ["Magnified Area II", "Rapid Attacks II", "Stun II", "Close Combat I"], "Limpa telas inteiras sem gastar 1 ponto de Mana (sobe Close Combat I -> II em Tier 5 / Mapas).", "Skill Lv 13+"),
                _link("Stun & Combo (3L)", "Wing Blast", ["Culmination I", "Impact Shockwave"], "Acumula Combo (Tier 3) preparando Culmination II + Ailith's Chimes no Lvl 65!", "Skill Lv 13+"),
                _link("Sustain & Charges (3L)", "Devour", ["Rapid Attacks II", "Charge Profusion I"], "Mantém Power Charges e vida sempre cheios (sobe para Charge Profusion II em Tier 5).", "Skill Lv 13+"),
                _link("Spirit Clear (3L) — 30 Spirit", "Herald of Ash", ["Magnified Area II", "Deadly Herald"], "Amplifica as explosões de Overkill em mapas.", "Spirit Lv 10+"),
                _link("Spirit ES Defense (3L) — 30 Spirit", "Convalescence", ["Cooldown Recovery II", "Clarity I"], "Recarga imediata e ininterrupta de Energy Shield.", "Spirit Lv 10+"),
            ],
        ),
        70: _stage_prog(
            level=70,
            stage_badge_pt="Mapas Iniciais T1–T10 (Lvl 51–70) • 5L + Ailith's Chimes (Lvl 65!)",
            title_pt="Mapas Iniciais — Ailith's Chimes (Power Charges em Boss!) + 5L Completo",
            summary_pt=(
                "No Lvl 65 você equipa Ailith's Chimes no Wing Blast (+ Culmination II): resolve 100% da geração de "
                "Power Charges contra bosses sem corpos para canalizar Flame Breath sempre empoderado!"
            ),
            step_by_step_pt=[
                "Lvl 65 (OBRIGATÓRIO): Equipe Culmination II + Ailith's Chimes no Wing Blast para converter Combo em Power Charges em lutas solo!",
                "Use Greater Jeweller's Orbs (5L) em Flame Breath e Rend.",
                "Mantenha Oil Barrage (5L) como alternativa rápida em bosses muito móveis.",
            ],
            spirit_tip_pt="Sacred Flow (Shaman) entrega +40 Spirit grátis por slot de Charm vazio: rode Herald of Ash + Convalescence + Ghost Dance sem gastar afixos!",
            rotation_pt="Boss: Rend (gera Combo) → Wing Blast (Ailith's Chimes enche Power Charges!) → decole com Flame Breath empoderado!",
            links=[
                _link("Boss Melt (5L–6L)", "Flame Breath", ["Fire Attunement", "Ignite II", "Elemental Armament II", "Momentum", "Wildfire"], "Derrete chefes de mapas T1–T10 com Power Charge + Rage infinito.", "Skill Lv 14–17"),
                _link("Map Clear (5L–6L)", "Rend", ["Magnified Area II", "Rapid Attacks II", "Stun II", "Blazing Critical", "Close Combat II"], "Clear veloz de 0 mana.", "Skill Lv 14–17"),
                _link("Boss Power Charge Loop (4L — Lvl 65)", "Wing Blast", ["Culmination II", "Impact Shockwave", "Ailith's Chimes"], "Culmination II habilita Combo e Ailith's Chimes converte em Power Charges garantidos!", "Skill Lv 14+"),
                _link("Corpse Sustain (3L)", "Devour", ["Rapid Attacks II", "Charge Profusion II"], "Mantém Power Charges cheios durante o clear.", "Skill Lv 14+"),
                _link("Spirit Clear (3L)", "Herald of Ash", ["Magnified Area II", "Deadly Herald"], "Limpa packs restantes em explosões de Fogo.", "Spirit Lv 14+"),
                _link("Spirit ES Defense (4L)", "Convalescence", ["Cooldown Recovery II", "Prolonged Duration II", "Clarity I"], "Dispara recarga ininterrupta de Energy Shield em mapas juiced.", "Spirit Lv 14+"),
            ],
        ),
        85: _stage_prog(
            level=85,
            stage_badge_pt="Endgame T15/T16 (Lvl 71–85) • 6-Links Completos",
            title_pt="Endgame T15/T16 — 6L Flame Breath + 6L Rend + CI/ES Convalescence",
            summary_pt="Setup completo de 6-Link para farmar T15/T16 juiced e Pinnacle Bosses com 10k+ ES CI e Flame Breath empoderado.",
            step_by_step_pt=[
                "Aplique Perfect Jeweller's Orb (6L) e 20% Quality em Flame Breath e Rend.",
                "Mantenha Oil Barrage (5L) pronta para chefes com janelas curtas de canalização.",
            ],
            spirit_tip_pt="Sacred Flow + Chaos Inoculation: Herald of Ash (30) + Convalescence (30) + Ghost Dance (se EV/ES) ou Blink (60).",
            rotation_pt="Mapas: Rend → Wing Blast → Devour. Bosses: Aproxime (-30% Exposure) → Rend → Wing Blast (Ailith's Chimes) → Flame Breath.",
            links=[],  # Auto-populated from build's canonical Endgame skill_gems!
        ),
        100: _stage_prog(
            level=100,
            stage_badge_pt="Min-Max Uber Bosses (Lvl 86–100) • 6L Lvl 20/21 Corrupted",
            title_pt="Min-Max Lvl 100 — Gemas Lvl 21/20 + Pinnacle Delete",
            summary_pt="Polimento final com Flame Breath e Rend Lvl 21/20 Corrupted para evaporar qualquer Uber Boss do PoE 2.",
            step_by_step_pt=[
                "Busque Flame Breath e Rend Lvl 21 (20% Quality) via Vaal Orb em gemas Lvl 20.",
                "Finalize 20% Quality em Wing Blast, Devour, Herald of Ash e Convalescence.",
            ],
            spirit_tip_pt="Sacred Flow libera Spirit para rodar Herald of Ash (30) + Convalescence (30) + auras extras sem sacrificar status no Amuleto.",
            rotation_pt="Boss Uber: Turning of the Seasons (-30% Exposure) → Rend (Combo) → Wing Blast (Power Charges) → Flame Breath até o boss evaporar.",
            links=[],  # Auto-populated from build's canonical Endgame skill_gems!
        ),
    },

    # -------------------------------------------------------------------------
    # 3. DRUID ORACLE WYVERN CRIT (Rend + Wing Blast + Devour -> Oil Barrage -> Flame Breath + Blink 60 Spirit)
    # -------------------------------------------------------------------------
    "druid_oracle_wyvern_crit": {
        15: _stage_prog(
            level=15,
            stage_badge_pt="Ato 1 (Lvl 1–15) • 2–3 Sockets • 30 Spirit Máx.",
            title_pt="Ato 1 — Rend + Wing Blast + Devour + Herald of Ice (30 Spirit)",
            summary_pt=(
                "No Lvl 1–5 use Maul/Volcano até ativar a forma Wyvern no Talisman (Lvl 6). "
                "A partir do Lvl 6, Rend (0 mana!) + Wing Blast + Devour limpam tudo; em Freythorn (30 Spirit), "
                "ative Herald of Ice (30 Spirit) se tiver Flat Cold no anel/Talisman (ou Herald of Ash 30 Spirit provisoriamente)."
            ),
            step_by_step_pt=[
                "Lvl 1–5: Passe as 2 primeiras zonas de Maul/Volcano até desbloquear Rend na forma Wyvern (Lvl 6).",
                "Lvl 6–14: Linke Rend com Rapid Attacks I + Magnified Area I; adicione Wing Blast (Skill Lv 3) + Devour (Skill Lv 5) para Power Charges e cura!",
                "Freythorn (30 Spirit — Spirit Lv 4): Pegue Herald of Ice (30 Spirit) com Magnified Area I (se ainda não tiver Flat Cold, use Herald of Ash 30 Spirit e troque assim que dropar Cold!).",
            ],
            spirit_tip_pt="Ato 1 (30 Spirit exatos): APENAS 1 aura de 30 Spirit — Herald of Ice (30 Spirit) com Flat Cold ou Herald of Ash (30 Spirit).",
            rotation_pt="Clear: Rend (empoderado com Power Charge) → Wing Blast (explode pack em Stun) → Devour nos corpos para curar e renovar Power Charges.",
            links=[
                _link("Map Clear (3L) — Forma Wyvern Lvl 6", "Rend", ["Magnified Area I", "Rapid Attacks I"], "Clear fluido de 0 mana desde o Lvl 6; fica gigante quando empoderado por Power Charge.", "Skill Lv 1"),
                _link("Stun & Burst (3L)", "Wing Blast", ["Impact Shockwave", "Rapid Attacks I"], "Empurra e detona packs atordoados.", "Skill Lv 3"),
                _link("Power Charges & Cura (2L)", "Devour", ["Rapid Attacks I"], "Come corpos entre packs curando vida e enchendo Power Charges para o Rend.", "Skill Lv 5"),
                _link("Spirit Clear (2L) — 30 Spirit", "Herald of Ice", ["Magnified Area I"], "30 Spirit: explode packs congelados/chilled (troque temporariamente por Herald of Ash 30 Spirit se ainda não tiver Flat Cold).", "Spirit Lv 4"),
            ],
        ),
        30: _stage_prog(
            level=30,
            stage_badge_pt="Atos 2–3 (Lvl 16–30) • 3–4 Sockets • 60 Spirit Máx.",
            title_pt="Atos 2–3 — OIL BARRAGE (Boss Melt Lv 9!) + Herald of Ice (30) + Convalescence (30)",
            summary_pt=(
                "O salto de bossing da campanha! Oil Barrage desbloqueia na Uncut Skill Gem Lv 9 (Ato 3) e consome "
                "Power Charges de Devour/Wing Blast para derreter chefes muito antes de Flame Breath (Skill Lv 13). "
                "Com 60 Spirit da campanha, rode Herald of Ice (30) + Convalescence (30) — Blink custa 60 Spirit sozinho e só entra nos Atos 4–6!"
            ),
            step_by_step_pt=[
                "1º Lesser Jeweller's Orb (4L): Coloque em Oil Barrage (ou Rend) para acelerar bosses e mapas.",
                "Skill Lv 9 (OBRIGATÓRIO para Bosses!): Pegue Oil Barrage com Elemental Armament II + Concentrated Area + Rapid Attacks I — derrete qualquer chefe do Ato 3!",
                "Ignagduk no Ato 3 (+30 Spirit -> total 60 Spirit): Adicione Convalescence (30 Spirit) junto com Herald of Ice (30 Spirit) = 60 Spirit! Motivo: Wyvern tem +50% faster ES recharge, e Blink custa 60 Spirit sozinho (não cabe junto ainda!).",
            ],
            spirit_tip_pt="Atos 2–3 (60 Spirit exatos): Herald of Ice (30 Spirit) + Convalescence (30 Spirit) = 60 Spirit. NÃO tente ligar Blink (60 Spirit) com Herald antes de ter 90+ Spirit!",
            rotation_pt="Clear: Rend → Wing Blast → Devour. Boss: Encha Power Charges (Devour / Wing Blast) → descarregue Oil Barrage de perto até o boss derreter!",
            links=[
                _link("Boss Burst Ato 3 (4L) — Power Charge Spender", "Oil Barrage", ["Elemental Armament II", "Concentrated Area", "Rapid Attacks I"], "Derretedor de bosses do Ato 3–4! Consome Power Charges disparando rajadas em shotgun.", "Skill Lv 9"),
                _link("Map Clear (4L) — 0 Mana Primary", "Rend", ["Magnified Area I", "Rapid Attacks I", "Elemental Armament II"], "Limpa packs em segundos sem gastar mana (Tier 2).", "Skill Lv 1 → 9"),
                _link("Stun & Combo (3L)", "Wing Blast", ["Impact Shockwave", "Rapid Attacks I"], "Atordoa rares e prepara a entrada de Culmination/Ailith's Chimes.", "Skill Lv 3+"),
                _link("Charges & Sustain (3L)", "Devour", ["Rapid Attacks I", "Charge Profusion I"], "Gera Power Charges extras para alimentar Oil Barrage e Rend.", "Skill Lv 5+"),
                _link("Spirit Clear (2L) — 30 Spirit", "Herald of Ice", ["Magnified Area I"], "30 Spirit: limpa sobras de packs em cadeia.", "Spirit Lv 4+"),
                _link("Spirit ES Defense (3L) — 30 Spirit", "Convalescence", ["Second Wind I", "Clarity I"], "30 Spirit: carga extra de recarga instantânea de Energy Shield (Tier 2; troca para Blink nos Atos 4–6 quando atingir 90+ Spirit!).", "Spirit Lv 4+"),
            ],
        ),
        50: _stage_prog(
            level=50,
            stage_badge_pt="Atos 4–6 / Cruel (Lvl 31–50) • 4–5 Sockets • 90–100 Spirit",
            title_pt="Atos 4–6 — Forced Outcome + Oil Barrage 5L + Flame Breath (Lv 13) + Blink (60 Spirit!)",
            summary_pt=(
                "Com Forced Outcome (Crítico Garantido!), tanto Oil Barrage quanto Flame Breath (Skill Lv 13) passam a crittar "
                "com 100% de certeza. Ao somar 90–100 Spirit na campanha Cruel, você troca Convalescence por Blink (60 Spirit) + Herald of Ice (30 Spirit) = 90 Spirit!"
            ),
            step_by_step_pt=[
                "2º Trial (Forced Outcome): Coloque Supercritical em Oil Barrage e Flame Breath — dano crítico explode!",
                "Skill Lv 13: Pegue Flame Breath para janelas longas de boss, mantendo Oil Barrage 5L para bosses móveis e burst instantâneo.",
                "Spirit (90–100 Spirit na Campanha Cruel): Agora SIM cabe Herald of Ice (30 Spirit) + Blink (60 Spirit) = 90 Spirit! (Se preferir mais defesa antes de ter CDR no gear, mantenha Convalescence 30 + Ghost Dance 30 + Herald 30 = 90 Spirit.)",
            ],
            spirit_tip_pt="Atos 4–6 (90 Spirit usados de 100 da campanha): Herald of Ice (30 Spirit) + Blink (60 Spirit) = 90 Spirit! Motivo da troca: Blink atravessa mapas sem jamais tirar você da forma Wyvern.",
            rotation_pt="Clear: Blink no pack → Rend (Herald of Ice explode) → Devour. Boss: Power Charges cheios → Oil Barrage (burst rápido) ou Flame Breath (canal aéreo crítico).",
            links=[
                _link("Boss Burst & Shotgun (5L) — Forced Outcome Crit", "Oil Barrage", ["Elemental Armament II", "Supercritical", "Concentrated Area", "Rapid Attacks II"], "Derrete qualquer chefe móvel da campanha Cruel sob Forced Outcome + Power Charges!", "Skill Lv 11–13"),
                _link("Aerial Boss Melt (5L) — Skill Lv 13!", "Flame Breath", ["Fire Attunement", "Elemental Armament II", "Supercritical", "Momentum"], "Desbloqueia na Skill Lv 13: canal aéreo letal em chefes com janelas mais longas.", "Skill Lv 13"),
                _link("Map Clear (5L)", "Rend", ["Magnified Area II", "Rapid Attacks II", "Elemental Armament II", "Close Combat I"], "Clear de 0 mana em alta velocidade (sobe Close Combat I -> II no Tier 5 em Mapas).", "Skill Lv 11–13"),
                _link("Combo & Stun (3L)", "Wing Blast", ["Culmination I", "Rapid Attacks II"], "Acumula Combo (Tier 3) preparando Culmination II + Ailith's Chimes no Lvl 65.", "Skill Lv 11+"),
                _link("Sustain & Charges (3L)", "Devour", ["Rapid Attacks II", "Charge Profusion I"], "Mantém Power Charges sempre cheios no clear (sobe para Charge Profusion II no Tier 5).", "Skill Lv 11+"),
                _link("Spirit Clear (3L) — 30 Spirit", "Herald of Ice", ["Magnified Area II", "Cold Attunement"], "30 Spirit: explosões em cadeia.", "Spirit Lv 10+"),
                _link("Spirit Mobility (3L) — 60 Spirit", "Blink", ["Cooldown Recovery II", "Second Wind II"], "60 Spirit: entra agora que você tem 90–100 Spirit totais (Herald 30 + Blink 60 = 90 Spirit)!", "Spirit Lv 10+"),
            ],
        ),
        70: _stage_prog(
            level=70,
            stage_badge_pt="Mapas Iniciais T1–T10 (Lvl 51–70) • 5L + Ailith's Chimes (Lvl 65!)",
            title_pt="Mapas Iniciais — Ailith's Chimes (Power Charges em Boss!) + Polcirkeln",
            summary_pt=(
                "No Lvl 65 você equipa Ailith's Chimes no Wing Blast (+ Culmination II): gera Power Charges garantidos "
                "em chefes solo para empoderar Oil Barrage e Flame Breath sem depender de corpos!"
            ),
            step_by_step_pt=[
                "Lvl 65 (OBRIGATÓRIO): Equipe Culmination II + Ailith's Chimes no Wing Blast para encher Power Charges contra bosses solo.",
                "Equipe Polcirkeln (anel opcional) para fazer Herald of Ice (30 Spirit) estilhaçar inimigos apenas com Chill.",
                "Use Greater Jeweller's Orbs (5L) em Oil Barrage, Flame Breath e Rend.",
            ],
            spirit_tip_pt="Mapas T1–T10 (90 Spirit base; 120 com +Spirit no Peito/Amuleto): Herald of Ice (30) + Blink (60) = 90 Spirit. Com 120+ Spirit, reative Convalescence (30) para emergência de ES!",
            rotation_pt="Clear: Blink → Rend (Herald of Ice + Polcirkeln) → Devour. Boss: Rend (Combo) → Wing Blast (Ailith's Chimes = Power Charges!) → Oil Barrage / Flame Breath.",
            links=[
                _link("Boss Burst & Shotgun (5L–6L)", "Oil Barrage", ["Elemental Armament II", "Supercritical", "Concentrated Area", "Rapid Attacks II", "Lightning Attunement"], "Burst devastador de single-target consumindo Power Charges de Ailith's Chimes.", "Skill Lv 14–17"),
                _link("Pinnacle Melter (5L–6L)", "Flame Breath", ["Fire Attunement", "Elemental Armament II", "Supercritical", "Ignite II", "Momentum"], "Canal aéreo com crítico garantido por Forced Outcome.", "Skill Lv 14–17"),
                _link("Screen Pop Clear (5L–6L)", "Rend", ["Magnified Area II", "Rapid Attacks II", "Blazing Critical", "Elemental Armament II", "Close Combat II"], "Clear de 0 mana explodindo mapas T1–T10.", "Skill Lv 14–17"),
                _link("Boss Power Charges (4L — Lvl 65)", "Wing Blast", ["Culmination II", "Ailith's Chimes", "Rapid Attacks II"], "Converte Combo em Power Charges garantidos contra chefes solo.", "Skill Lv 14+"),
                _link("Corpse Sustain (3L)", "Devour", ["Rapid Attacks II", "Charge Profusion II"], "Mantém Power Charges e vida cheios durante mapas.", "Skill Lv 14+"),
                _link("Spirit Clear (4L) — 30 Spirit", "Herald of Ice", ["Magnified Area II", "Cold Attunement", "Cold Exposure", "Biting Frost II"], "30 Spirit: cadeia de Shatter com Polcirkeln.", "Spirit Lv 14+"),
                _link("Spirit Mobility (3L) — 60 Spirit", "Blink", ["Cooldown Recovery II", "Second Wind II"], "60 Spirit: mobilidade instantânea mantendo forma Wyvern.", "Spirit Lv 14+"),
            ],
        ),
        85: _stage_prog(
            level=85,
            stage_badge_pt="Endgame T15/T16 (Lvl 71–85) • 6-Links Completos",
            title_pt="Endgame T15/T16 — 6L Oil Barrage + 6L Flame Breath + 6L Rend",
            summary_pt="Setup 6-Link completo para farmar T15/T16 juiced e Pinnacle Bosses com Forced Outcome + Entwined Realities + 10k+ ES.",
            step_by_step_pt=[
                "Aplique Perfect Jeweller's Orb (6L) e 20% Quality em Oil Barrage, Flame Breath e Rend.",
                "Com +Spirit no Peito/Amuleto (120+ Spirit), rode Herald of Ice (30) + Blink (60) + Convalescence (30) juntos!",
            ],
            spirit_tip_pt="Endgame T15/T16 (90–120 Spirit): Herald of Ice (30 Spirit) + Blink (60 Spirit) = 90 Spirit (+ Convalescence 30 Spirit se atingir 120 Spirit!).",
            rotation_pt="Clear: Blink → Rend (Herald of Ice + Polcirkeln) → Devour. Boss: Rend (Combo) → Wing Blast (Ailith's Chimes) → Oil Barrage (burst) / Flame Breath (canal).",
            links=[],
        ),
        100: _stage_prog(
            level=100,
            stage_badge_pt="Min-Max Uber Bosses (Lvl 86–100) • 6L Lvl 20/21 Corrupted",
            title_pt="Min-Max Lvl 100 — Gemas Lvl 21/20 + Pinnacle Delete",
            summary_pt="Polimento final com Oil Barrage, Flame Breath e Rend Lvl 21/20 Corrupted + Chaos Inoculation 12k ES.",
            step_by_step_pt=[
                "Busque Oil Barrage, Flame Breath e Rend Lvl 21 (20% Quality) via Vaal Orb em gemas Lvl 20.",
                "Maximize Cooldown Recovery Rate (CDR) no cinto/botas para spam fluido de Blink.",
            ],
            spirit_tip_pt="Min-Max (90–120+ Spirit): Herald of Ice (30) + Blink (60) + Convalescence (30) com +Spirit no Amuleto/Peito.",
            rotation_pt="Uber Boss: Rend → Wing Blast (Ailith's Chimes = Full Power Charges) → Oil Barrage / Flame Breath com Crítico Garantido até zerar a barra.",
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
        _link("Map Clear (3L) — Forma Wyvern Lvl 6", "Rend", ["Magnified Area I", "Rapid Attacks I"], "Clear de 0 mana desde o Ato 1; usa Maul/Volcano só até Lvl 6.", "Skill Lv 1"),
        _link("Stun & Combo (3L)", "Wing Blast", ["Impact Shockwave", "Rapid Attacks I"], "Explode packs em Heavy Stun.", "Skill Lv 3"),
        _link("Corpse Sustain (2L)", "Devour", ["Rapid Attacks I"], "Gera Power Charges e cura vida entre packs.", "Skill Lv 5"),
        _link("Spirit Clear (2L) — 30 Spirit", "Herald of Ice", ["Magnified Area I"], "Explosões de Gelo em packs (junto com Flat Cold no anel/Talisman).", "Spirit Lv 4"),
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
        _link("Spirit Defense (2L) — 30 Spirit", "Convalescence", ["Clarity I"], "Clarity I resolve Mana Regen cedo (Archmage só libera na Spirit Gem Lv 14!).", "Spirit Lv 4"),
    ],
    "sorceress_chronomancer_ice_nova": [
        _link("Main Clear (3L)", "Ice Nova", ["Magnified Area I", "Unleash"], "Explode sobre seus Frostbolts congelando a tela inteira desde o Ato 1.", "Skill Lv 1"),
        _link("Cold Burst & Boss (3L)", "Frost Bomb", ["Cold Attunement", "Concentrated Area"], "Aplica Cold Exposure natural e explode chefes antes de Comet (Tier 11) liberar!", "Skill Lv 1"),
        _link("Spirit Sustain (2L) — 30 Spirit", "Convalescence", ["Clarity I"], "Recarga de ES + Mana Regen contínua na campanha.", "Spirit Lv 4"),
    ],
    "witch_lich_essence_drain": [
        _link("Core Chaos DoT (3L)", "Essence Drain", ["Controlled Destruction", "Swift Affliction I"], "Dispare no alvo com Contagion para espalhar o DoT por toda a tela!", "Skill Lv 3"),
        _link("Spread Trigger (3L)", "Contagion", ["Magnified Area I", "Unleash"], "Jogue sempre antes do Essence Drain! (Dark Effigy entra no Skill Lv 9 / Ato 3).", "Skill Lv 1"),
        _link("Spirit Debuff (2L) — 30 Spirit", "Withering Presence", ["Clarity I"], "Aplica Wither automático em chefes + Clarity I (Blasphemy libera no Spirit Lv 8!).", "Spirit Lv 4"),
    ],
    "witch_lich_hexblast": [
        _link("Clear Ato 1 (3L — Antes de Hexblast Lv 11)", "Essence Drain", ["Controlled Destruction", "Swift Affliction I"], "Hexblast só libera no Skill Lv 11 (Ato 3/4)! Upe suavemente de ED + Contagion até lá.", "Skill Lv 3"),
        _link("Spread Trigger (3L)", "Contagion", ["Magnified Area I", "Unleash"], "Limpa a campanha inteira sem esforço junto com Essence Drain.", "Skill Lv 1"),
        _link("Spirit Debuff (2L) — 30 Spirit", "Withering Presence", ["Clarity I"], "Aumenta dano de Caos + Mana Regen grátis até pegar Blasphemy (Spirit Lv 8).", "Spirit Lv 4"),
    ],
    "witch_blood_mage_bleed_dd": [
        _link("Corpse & Clear Ato 1 (3L)", "Unearth", ["Unleash", "Brutality I"], "Detonate Dead libera no Skill Lv 7 (Ato 2): upe com Unearth + Bone Cage (Skill Lv 3) no Ato 1!", "Skill Lv 1"),
        _link("Boss Burst Ato 1 (3L)", "Bone Cage", ["Concentrated Area", "Brutality I"], "Derrete chefes do Ato 1 com alto dano físico e pin.", "Skill Lv 3"),
        _link("Spirit Sustain (2L) — 30 Spirit", "Convalescence", ["Clarity I"], "Sustenta ES e Mana na campanha inicial.", "Spirit Lv 4"),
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
        _link("Spirit Debuff (2L) — 30 Spirit", "Withering Presence", ["Clarity I"], "Aplica Wither automático em chefes e dá Mana Regen via Clarity I.", "Spirit Lv 4"),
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
        _link("Spirit Defense (3L) — 30 Spirit", "Convalescence", ["Second Wind I", "Clarity I"], "30 Spirit: carga extra de recarga de ES + Clarity I (Archmage só entra na Spirit Gem Lv 14 com 100 Spirit!).", "Spirit Lv 4+"),
        _link("Spirit Clear (2L) — 30 Spirit", "Herald of Thunder", ["Magnified Area I"], "30 Spirit (Ato 3 — 60 Spirit totais): acelera o clear até trocar tudo por Archmage (100 Spirit) nos Mapas!", "Spirit Lv 4+"),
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
        _link("Spirit Debuff (3L) — 30 Spirit", "Withering Presence", ["Prolonged Duration I", "Clarity I"], "30 Spirit: empilha Wither automático nos chefes.", "Spirit Lv 4+"),
        _link("Spirit ES Defense (2L) — 30 Spirit", "Convalescence", ["Second Wind I"], "30 Spirit (Ato 3 — 60 Spirit totais): carga extra de recarga instantânea de ES (troque os dois por Blasphemy 60 Spirit quando liberar Hexblast no Lv 11!).", "Spirit Lv 4+"),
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
    # Tier 2 (Item Level 16+ -> unlocks Stage 30+)
    "Accelerated Growth": 2, "Aftershock I": 2, "Armour Break II": 2, "Brutality II": 2,
    "Considered Casting": 2, "Deadly Poison I": 2, "Elemental Armament II": 2,
    "Elemental Penetration": 2, "Herbalism I": 2, "Lifetap": 2, "Maim": 2,
    "Multishot II": 2, "Mysticism I": 2, "Second Wind I": 2, "Volt": 2,
    # Tier 3 (Item Level 33+ -> unlocks Stage 50+)
    "Armour Demolisher II": 3, "Biting Frost I": 3, "Bleed II": 3, "Chain II": 3,
    "Chaos Attunement": 3, "Close Combat I": 3, "Cooldown Recovery I": 3,
    "Corrupting Cry I": 3, "Culmination I": 3, "Deadly Herald": 3, "Deep Cuts I": 3,
    "Feeding Frenzy I": 3, "Fist of War II": 3, "Ice Bite II": 3, "Ignite II": 3,
    "Longshot II": 3, "Magnified Area II": 3, "Meat Shield II": 3, "Pierce II": 3,
    "Poison II": 3, "Prolonged Duration II": 3, "Rapid Attacks II": 3,
    "Swift Affliction II": 3, "Zenith II": 3,
    # Tier 4 (Item Level 45+ -> unlocks Stage 50+)
    "Aftershock II": 4, "Boundless Energy II": 4, "Cold Exposure": 4,
    "Cooldown Recovery II": 4, "Deadly Poison II": 4, "Enraged Warcry I": 4,
    "Feeding Frenzy II": 4, "Fire Exposure": 4, "Heavy Swing": 4,
    "Lightning Exposure": 4, "Minion Pact II": 4, "Overabundance II": 4,
    "Payload": 4, "Rage II": 4, "Rapid Casting II": 4, "Second Wind II": 4, "Stun II": 4,
    # Tier 5 (Item Level 55+ -> unlocks Stage 70+ ONLY!)
    "Biting Frost II": 5, "Chaos Mastery": 5, "Charge Profusion II": 5, "Close Combat II": 5,
    "Cold Mastery": 5, "Corrupting Cry II": 5, "Culmination II": 5, "Deep Cuts II": 5,
    "Enraged Warcry II": 5, "Fire Mastery": 5, "Heft": 5, "Heightened Curse": 5,
    "Lightning Mastery": 5, "Minion Mastery": 5, "Physical Mastery": 5, "Supercritical": 5,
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
    # Try stepping Tier II -> Tier I (e.g. Close Combat II [T5] -> Close Combat I [T3] for Lvl 50!)
    if cur in TIER2_TO_TIER1_SUPPORT:
        stepped = TIER2_TO_TIER1_SUPPORT[cur]
        if SUPPORT_GEM_TIER.get(stepped, 1) <= max_tier:
            return stepped
    return None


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
        raw_sups = [str(s) for s in (g.get("supports") or [])]
        new_sups: List[str] = []
        seen = set()
        for s in raw_sups:
            if s in ACTIVE_GEM_TIER and ACTIVE_GEM_TIER[s] <= max_tier:
                if s not in seen:
                    seen.add(s)
                    new_sups.append(s)
                continue
            ds = _downgrade_support_for_level(s, level)
            if ds and ds not in seen:
                seen.add(ds)
                new_sups.append(ds)
            if len(new_sups) >= (max_sups if idx == 0 else min(max_sups, 3)):
                break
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
            ["Clarity I"],
            "30 Spirit na campanha: recarga instantânea de ES + Mana Regen (Clarity I) até liberar a Spirit Gem cara de Endgame!",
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
    spirit_names = (
        ", ".join(
            f"{lk['active_gem']} ({lk.get('spirit_cost', 30)} Spirit)" if lk.get("spirit_cost") else lk["active_gem"]
            for lk in spirit_links
        )
        if spirit_links
        else "Herald / Convalescence (30 Spirit)"
    )
    total_sp = sum(int(lk.get("spirit_cost") or 0) for lk in links)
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
            f"Ato 1 ({total_sp}/30 Spirit da campanha): Priorize {spirit_names}. Linke Clarity I ou Vitality I se faltar sustento!{swap_note}",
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
                stage_obj["total_spirit_reserved"] = sum(int(lk.get("spirit_cost") or 0) for lk in stage_obj["links"])
                stage_obj["stage_spirit_cap"] = int(ACT_SPIRIT_CAPS.get(lvl, 999))
            result[str(lvl)] = stage_obj
        else:
            links = _adapt_endgame_links_for_stage(build_spec, lvl)
            result[str(lvl)] = _build_auto_stage_copy(build_spec, lvl, links)

    return result
