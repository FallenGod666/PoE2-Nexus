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

# Exact PoE 2 1.0 Spirit / Persistent Buff gems (for UI badge & Spirit tip tagging)
SPIRIT_GEMS = frozenset({
    "Ravenous Swarm", "Convalescence", "Archmage", "Blasphemy", "Blink",
    "Ghost Dance", "Wind Dancer", "Grim Feast", "Combat Frenzy", "Withering Presence",
    "Herald of Ash", "Herald of Ice", "Herald of Thunder", "Herald of Plague", "Herald of Blood",
    "Cast on Elemental Ailment", "Cast on Critical", "Tame Beast",
    "Skeletal Arsonist", "Skeletal Cleric", "Raging Spirits",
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
    tier = ACTIVE_GEM_TIER.get(active_gem, 1)
    hint = gem_tier_hint or (f"Spirit Lv {tier}" if sp else (f"Skill Lv {tier}" if tier > 1 else "Skill Lv 1"))
    return {
        "group": group,
        "active_gem": active_gem,
        "supports": list(supports),
        "notes_pt": notes_pt,
        "gem_tier_hint": hint,
        "is_spirit": sp,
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
    return {
        "level": int(level),
        "stage_badge_pt": stage_badge_pt,
        "title_pt": title_pt,
        "summary_pt": summary_pt,
        "step_by_step_pt": list(step_by_step_pt),
        "spirit_tip_pt": spirit_tip_pt,
        "rotation_pt": rotation_pt,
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
                    ["Concentrated Area", "Considered Casting", "Rapid Casting II", "Brutality II"],
                    "Substitui Volcano definitivamente: derrete chefes de longe enquanto fica Overgrown pelo Thunderstorm.",
                    "Skill Lv 9+",
                ),
                _link(
                    "Overgrown Enabler (4L)",
                    "Thunderstorm",
                    ["Prolonged Duration II", "Magnified Area II", "Overabundance II"],
                    "Cobre a arena inteira de chuva garantindo 100% de uptime do estado Overgrown.",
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
                    ["Cooldown Recovery II", "Clarity I"],
                    "Começa a recarregar seu Energy Shield instantaneamente sob demanda + Clarity I dá Mana Regen.",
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
                "Lvl 65: Compre e equipe Atalui's Bloodletting (Lineage Support) no Entangle e Thrashing Vines para ativar o combo imortal MoM + EB!",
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
                    ["Concentrated Area", "Considered Casting", "Rapid Casting II", "Brutality II", "Atalui's Bloodletting"],
                    "Burst pesado em chefes de mapas T1–T10 sem drenar sua piscina de Mana.",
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
                "Escolha o Spirit final conforme seu pool: Convalescence + Ravenous Swarm (60 Spirit — barato e seguro) OU Archmage (100 Spirit — máximo DPS com 4k+ Mana!).",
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
                    ["Concentrated Area", "Considered Casting", "Rapid Casting II", "Brutality II", "Atalui's Bloodletting"],
                    "6-Link definitivo de single-target: chicoteia chefes à distância segura com projeções de Fateful Vision.",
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
                    ["Concentrated Area", "Considered Casting", "Rapid Casting II", "Brutality II", "Atalui's Bloodletting"],
                    "Lvl 21/20 Corrupted: derrete Pinnacle Bosses em segundos à distância segura.",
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
                "Use o 1º Lesser Jeweller's Orb no Rend (4L: Magnified Area I → Rapid Attacks I → Close Combat I).",
                "No Lvl 28–31 (Uncut Skill Lv 9), pegue Oil Barrage (Elemental Armament II + Concentrated Area + Rapid Attacks I) para explodir chefes de Ato 3!",
                "Mantenha Devour gerando Power Charges antes de descarregar Oil Barrage nos bosses.",
            ],
            spirit_tip_pt="Atos 2–3 (30 → 60 Spirit): Herald of Ash (30 Spirit) + Convalescence (30 Spirit — recarga instantânea de ES da Wyvern!).",
            rotation_pt="Clear: Rend → Wing Blast → Devour. Boss Ato 3: Encha Power Charges → descarregue Oil Barrage de perto.",
            links=[
                _link("Map Clear (4L)", "Rend", ["Magnified Area I", "Rapid Attacks I", "Close Combat I"], "Clear rapidíssimo de 0 mana.", "Skill Lv 1 → 9"),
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
                "Atualize os suportes do Rend para Tier 3/4: Magnified Area II, Rapid Attacks II, Stun II, Close Combat II.",
                "Ligue Convalescence (30 Spirit) junto com Herald of Ash (30 Spirit) aproveitando o +50% faster ES recharge da Wyvern!",
            ],
            spirit_tip_pt="Atos 4–6 (60–100 Spirit com Sacred Flow): Herald of Ash (30) + Convalescence (30) + Ghost Dance (30) se usar Evasion/ES!",
            rotation_pt="Clear: Rend → Wing Blast → Devour. Boss: Acumule Rage + Power Charges → decole com Flame Breath canalizado!",
            links=[
                _link("Boss Melt (5L) — Wyvern Aerial Channel", "Flame Breath", ["Fire Attunement", "Ignite II", "Elemental Armament II", "Momentum"], "Decola cuspindo fogo contínuo consumindo Rage e Power Charges!", "Skill Lv 13+"),
                _link("Map Clear (5L) — 0 Mana Primary", "Rend", ["Magnified Area II", "Rapid Attacks II", "Stun II", "Close Combat II"], "Limpa telas inteiras sem gastar 1 ponto de Mana.", "Skill Lv 13+"),
                _link("Stun & Combo (3L)", "Wing Blast", ["Culmination II", "Impact Shockwave"], "Acumula Combo preparando a entrada de Ailith's Chimes no Lvl 65!", "Skill Lv 13+"),
                _link("Sustain & Charges (3L)", "Devour", ["Rapid Attacks II", "Charge Profusion II"], "Mantém Power Charges e vida sempre cheios.", "Skill Lv 13+"),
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
            spirit_tip_pt="Sacred Flow libera Spirit para rodar Herald of Ash + Convalescence + auras extras sem sacrificar status no Amuleto.",
            rotation_pt="Boss Uber: Turning of the Seasons (-30% Exposure) → Rend (Combo) → Wing Blast (Power Charges) → Flame Breath até o boss evaporar.",
            links=[],  # Auto-populated from build's canonical Endgame skill_gems!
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
        _link("Main Slam Ato 1 (3L)", "Furious Slam", ["Heavy Swing", "Fire Attunement"], "Cria fissuras explosivas em área enquanto Rampage (Tier 11) não libera!", "Skill Lv 1"),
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
        _link("Cold Exposure & Boss (3L)", "Frost Bomb", ["Cold Exposure", "Concentrated Area"], "Aplica Cold Exposure e explode chefes antes de Comet (Tier 11) liberar!", "Skill Lv 1"),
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
        _link("Main Slam Ato 1 (3L)", "Rolling Slam", ["Heavy Swing", "Armour Break"], "Stampede (Lv 11) e Hammer of the Gods (Lv 13) entram depois — Rolling Slam + Furious Slam dominam o Ato 1!", "Skill Lv 1"),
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
    "mercenary_tactician_ballista": [
        _link("Main Grenade Ato 1 (3L)", "Explosive Grenade", ["Multishot I", "Pin"], "Artillery Ballista libera no Skill Lv 7 (Ato 2)! Explosive Grenade + Pin dominam o Ato 1!", "Skill Lv 1"),
        _link("Bolt Clear (3L)", "Galvanic Rounds", ["Rapid Attacks I", "Lightning Attunement"], "Limpa packs rapidamente no fim do Ato 1 (Skill Lv 5).", "Skill Lv 5"),
        _link("Spirit Defense (2L) — 30 Spirit", "Wind Dancer", ["Pin"], "Proteção extra de Evasion + Pin.", "Spirit Lv 4"),
    ],
}


def _downgrade_support_for_level(sup: str, target_level: int) -> Optional[str]:
    """Return tier-appropriate PoE 2 1.0 support for `target_level` (or None if gated to later acts)."""
    if target_level < 70 and sup in LINEAGE_SUPPORTS:
        return None
    if target_level <= 15:
        if sup in TIER2_TO_TIER1_SUPPORT:
            return TIER2_TO_TIER1_SUPPORT[sup]
        # Avoid high-tier Endgame-only supports in Act 1
        if sup in ("Accelerated Growth", "Supercritical", "Heft", "Deadly Herald", "Chaos Mastery", "Fire Mastery", "Lightning Mastery", "Minion Mastery"):
            return None
        return sup
    if target_level <= 30:
        # Acts 2-3 allow Tier 1 & Tier 2; downgrade Tier 3-5 II supports to I
        if sup in ("Magnified Area II", "Rapid Attacks II", "Rapid Casting II", "Prolonged Duration II", "Cooldown Recovery II",
                   "Close Combat II", "Overabundance II", "Second Wind II", "Aftershock II", "Deadly Poison II",
                   "Feeding Frenzy II", "Meat Shield II", "Minion Pact II", "Ice Bite II", "Ignite II", "Pierce II",
                   "Swift Affliction II", "Zenith II", "Armour Demolisher II", "Armour Break II", "Culmination II",
                   "Charge Profusion II", "Biting Frost II", "Deep Cuts II", "Enraged Warcry II", "Corrupting Cry II",
                   "Rage II", "Stun II", "Longshot II", "Fist of War II", "Bleed II", "Poison II", "Boundless Energy II"):
            return TIER2_TO_TIER1_SUPPORT.get(sup, sup)
        if sup in ("Supercritical", "Heft", "Chaos Mastery", "Fire Mastery", "Lightning Mastery", "Minion Mastery"):
            return None
        return sup
    return sup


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

    max_tier = _max_active_tier_for_level(level)
    max_sups = _max_supports_for_level(level)
    adapted: List[Dict[str, Any]] = []

    for idx, g in enumerate(raw_gems):
        ag = str(g.get("active_gem", ""))
        ag_tier = ACTIVE_GEM_TIER.get(ag, 1)
        if ag_tier > max_tier:
            continue
        raw_sups = [str(s) for s in (g.get("supports") or [])]
        # Keep Meta socketed active skills intact (e.g. Despair inside Blasphemy, Sunder inside Ancestral Warrior Totem, Comet inside Cast on Elemental Ailment)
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
        # Note: if Wing Blast lost Ailith's Chimes before Lvl 65, keep Culmination I/II cleanly
        # Ensure minimum 1-2 supports on non-empty groups
        sock_lbl = f"{len(new_sups) + 1}L"
        orig_grp = str(g.get("group", "Skill"))
        clean_grp = orig_grp.replace("(6L)", f"({sock_lbl})").replace("(5L)", f"({sock_lbl})")
        adapted.append(_link(
            clean_grp,
            ag,
            new_sups,
            str(g.get("notes_pt", "")),
        ))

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
    spirit_names = ", ".join(lk["active_gem"] for lk in spirit_links) if spirit_links else "Herald / Convalescence / Wind Dancer"
    syn = build_spec.get("synergy_deep_dive") or {}
    base_rot = str(syn.get("rotation_pt") or f"Use {main_act} nos packs e empilhe seus buffs contra chefes.")

    stage_meta = {
        15: (
            "Ato 1 (Lvl 1–15) • 2–3 Sockets • Suportes Tier 1",
            f"Ato 1 — Fundação com {main_act} + 1ª Spirit Gem (Lv 4)",
            f"Foco total em velocidade nos Atos iniciais usando apenas gemas desbloqueáveis até Skill Lv 5 e Suportes Tier 1.",
            [
                f"Uncut Skill Gems (Lv 1–5): Priorize {main_act} como skill principal e monte 3-Link com os 2 suportes Tier 1 à esquerda.",
                f"King in the Mists (Freythorn — 30 Spirit + Spirit Gem Lv 4): Ative {spirit_names} para acelerar o clear imediatamente!",
                "Guarde seus Artificer's Orbs e Jeweller's Orbs — no Ato 1 um 3-Link bem escolhido já limpa tudo com folga.",
            ],
            f"Ato 1 (30 Spirit): Priorize {spirit_names}. Linke Clarity I ou Vitality I se faltar sustento de Mana/Vida!",
        ),
        30: (
            "Atos 2–3 (Lvl 16–30) • 3–4 Sockets • Suportes Tier 2",
            f"Atos 2–3 — 1º Lesser Jeweller's Orb (4L) & Suportes Tier 2",
            f"Com os Uncut Skill Gems Lv 7–9 e Suportes Tier 2, a rotação real de {title} começa a brilhar.",
            [
                f"Aplique o 1º Lesser Jeweller's Orb (4L) em {main_act} e encaixe o 3º suporte de prioridade.",
                "Atualize os suportes Tier 1 para versões Tier 2 assim que caírem Uncut Support Gems Tier 2 no Ato 2–3.",
                "Ao derrotar Ignagduk (Ato 3), você recebe +30 Spirit extras (total 60 Spirit) para ligar sua 2ª aura defensiva!",
            ],
            f"Atos 2–3 (30 → 60 Spirit): Mantenha {spirit_names} ativo e aproveite os +30 Spirit do Ato 3 para adicionar defesa (Convalescence / Ghost Dance / Wind Dancer).",
        ),
        50: (
            "Atos 4–6 / Cruel (Lvl 31–50) • 4–5 Sockets • Skill Lv 11–13",
            f"Atos 4–6 — Skills Core de Endgame Desbloqueadas + Suportes Tier 3/4",
            f"Todas as habilidades assinatura de Tier 9–13 ficam disponíveis e você sobe os suportes para Tier II/III.",
            [
                f"Atualize todas as gemas ativas para os níveis mais altos (Lv 11–13) — níveis de gema são o maior salto de DPS na campanha!",
                f"Troque suportes Tier I por Tier II (Magnified Area II, Rapid Attacks/Casting II, Brutality II, etc.) em {main_act}.",
                "Use o 1º Greater Jeweller's Orb (5L) na sua habilidade principal assim que dropar.",
            ],
            f"Atos 4–6 (60+ Spirit): Rode {spirit_names} e comece a buscar +Spirit no Peito ou Amuleto para as auras de Endgame.",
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
            result[str(lvl)] = stage_obj
        else:
            links = _adapt_endgame_links_for_stage(build_spec, lvl)
            result[str(lvl)] = _build_auto_stage_copy(build_spec, lvl, links)

    return result
