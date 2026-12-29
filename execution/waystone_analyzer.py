import re
import xml.etree.ElementTree as ET

try:
    from poe2_trade_price import _extract_mod_numbers, _normalize_mod_template
except ImportError:
    from execution.poe2_trade_price import _extract_mod_numbers, _normalize_mod_template


# Classificação completa de modificadores oficiais de Waystones (Mapas do Atlas) do Path of Exile 2
# Extraída do catálogo oficial da GGG (/api/trade2/data/stats) + ModMap.lua do PoB2.
# Cada tupla: (regex_template, tier, base_score, tag, short_reason_pt)
# Tiers: "EXTREME" (absurdo/mortal), "HIGH" (perigoso/pesado), "MEDIUM" (chato/atenção), "LOW" (leve/aceitável)
WAYSTONE_MOD_RULES = [
    # =========================================================================
    # ☠️ EXTREMO / ABSURDO (transformam um mapa tranquilo em caos / one-shot)
    # =========================================================================
    (
        r"^(players have (minus )?-?#% to all maximum resistances|-?#% maximum player resistances)$",
        "EXTREME",
        45,
        "ele_vuln",
        "Reduz seu teto de resistências (ex: 75% → 63% = ~50% a mais de dano elemental sofrido!)",
    ),
    (
        r"^monster damage penetrates #% (of )?(elemental|fire|cold|lightning) resistances?$",
        "EXTREME",
        45,
        "ele_vuln",
        "Ignora parte da sua resistência mesmo com overcap — pode DOBRAR o dano elemental recebido!",
    ),
    (
        r"^players have #% less recovery rate of life and energy shield$",
        "EXTREME",
        42,
        "no_sustain",
        "Corta drasticamente cura de frascos, regeneração, leech e recarga de ES!",
    ),
    (
        r"^players cannot regenerate life, mana or energy shield$",
        "EXTREME",
        42,
        "no_sustain",
        "Desativa 100% da regeneração de Vida, Mana e Energy Shield!",
    ),
    (
        r"^monsters cannot be leeched from$",
        "EXTREME",
        40,
        "no_sustain",
        "Impede qualquer Life Leech e Mana Leech nos monstros do mapa!",
    ),
    (
        r"^monsters reflect #% of (physical|elemental) damage$",
        "EXTREME",
        45,
        "reflect",
        "Devolve dano direto contra você — risco de morte instantânea ao atacar!",
    ),
    (
        r"^players are cursed with temporal chains$",
        "EXTREME",
        38,
        "slow",
        "Desacelera seu movimento, ataque e cast o mapa inteiro — caos em packs rápidos e bosses!",
    ),
    (
        r"^natural rare monsters in area eat the souls of slain monsters",
        "EXTREME",
        40,
        "speed_burst",
        "SOUL EATER nos Raros: cada monstro morto deixa o Raro absurdamente rápido e letal!",
    ),
    (
        r"^area has patches of mana siphoning ground$",
        "EXTREME",
        36,
        "no_sustain",
        "Chão que drena toda a sua Mana instantaneamente e causa dano de Raio contínuo!",
    ),
    (
        r"^players and their minions deal no damage for # out of every # seconds$",
        "EXTREME",
        40,
        "dps_cut",
        "Janelas em que você simplesmente NÃO dá dano — monstros continuam te batendo!",
    ),
    (
        r"^players are marked for death for # seconds after killing a rare or unique monster$",
        "EXTREME",
        36,
        "ele_vuln",
        "Você recebe dano amplificado logo após matar cada Raro ou Único!",
    ),
    # =========================================================================
    # 🔥 PERIGOSO / PESADO (muito fortes sozinhos e LETAIS em combo!)
    # =========================================================================
    (
        r"^#% less armour, evasion and energy shield$",
        "HIGH",
        32,
        "def_cut",
        "Corta diretamente suas camadas principais de defesa (Armour, Evasion e ES)!",
    ),
    (
        r"^players have #% less (armour|evasion|deflection|block)",
        "HIGH",
        30,
        "def_cut",
        "Reduz severamente sua defesa principal contra hits!",
    ),
    (
        r"^players have #% reduced chance to block$",
        "HIGH",
        24,
        "def_cut",
        "Reduz sua chance de bloqueio.",
    ),
    (
        r"^monsters deal #% of damage as extra chaos$",
        "HIGH",
        30,
        "extra_chaos",
        "Adiciona dano de Chaos em TODOS os ataques — brutal se sua Chaos Res não estiver alta!",
    ),
    (
        r"^monsters gain #% of their physical damage as extra chaos damage$",
        "HIGH",
        30,
        "extra_chaos",
        "Adiciona dano de Chaos extra + Withered — muito perigoso com Chaos Res baixa!",
    ),
    (
        r"^monsters deal #% (of |extra physical )?damage as extra (fire|cold|lightning)$",
        "HIGH",
        26,
        "extra_ele",
        "Adiciona grande dano elemental extra em todos os hits do mapa!",
    ),
    (
        r"^monsters deal #% extra physical damage as (fire|cold|lightning)$",
        "HIGH",
        26,
        "extra_ele",
        "Adiciona grande dano elemental extra em todos os hits do mapa!",
    ),
    (
        r"^#% increased monster damage$",
        "HIGH",
        26,
        "monster_dmg",
        "Aumenta o dano bruto de TODOS os monstros e bosses do mapa!",
    ),
    (
        r"^monsters have #% increased critical (hit|strike) chance$",
        "HIGH",
        28,
        "crit",
        "Monstros criticam muito mais vezes — risco alto de one-shot súbito!",
    ),
    (
        r"^(\+?#% to monster critical (strike multiplier|damage bonus)|monsters have \+?#% (to )?critical damage bonus)$",
        "HIGH",
        28,
        "crit",
        "Críticos dos monstros causam dano massivo!",
    ),
    (
        r"^monsters have #% increased attack, cast and movement speed$",
        "HIGH",
        28,
        "speed",
        "Monstros correm e atacam muito mais rápido — difícil reagir e desviar!",
    ),
    (
        r"^#% increased monster (attack|cast|movement) speed$",
        "HIGH",
        22,
        "speed",
        "Acelera velocidade de ataque/cast/movimento dos monstros.",
    ),
    (
        r"^monsters fire # additional projectiles$",
        "HIGH",
        27,
        "proj",
        "Chuva de projéteis extras — risco de shotgun em corredores e bosses!",
    ),
    (
        r"^monsters' skills chain # additional times$",
        "HIGH",
        25,
        "proj",
        "Projéteis ricocheteiam entre alvos próximos.",
    ),
    (
        r"^players are cursed with elemental weakness$",
        "HIGH",
        28,
        "ele_vuln",
        "Derruba suas resistências elementais (mortal se você não tiver overcap sobrando!)",
    ),
    (
        r"^area has patches of (ignited|burning) ground$",
        "HIGH",
        26,
        "ground_dot",
        "Chão em chamas constante — derrete Vida e trava a recarga de Energy Shield!",
    ),
    (
        r"^area has patches of shocked ground",
        "HIGH",
        26,
        "ele_vuln",
        "Chão eletrificado: você toma +20%+ de dano aumentado de TUDO ao pisar nele!",
    ),
    (
        r"^monsters break armour equal to #% of physical damage dealt$",
        "HIGH",
        24,
        "phys_vuln",
        "Monstros quebram sua Armour rapidamente e amplificam dano físico.",
    ),
    (
        r"^players have #% less cooldown recovery rate$",
        "HIGH",
        24,
        "slow",
        "Aumenta o cooldown de todas as suas skills e buffs.",
    ),
    (
        r"^(unique monsters|map bosses) have # additional (rare )?modifier$",
        "HIGH",
        24,
        "boss_buff",
        "Boss do mapa ganha modificadores aleatórios de Raro (pode virar combinação brutal).",
    ),
    (
        r"^unique boss deals #% increased damage$",
        "HIGH",
        22,
        "boss_buff",
        "Boss do mapa bate bem mais forte.",
    ),
    (
        r"^monsters have #% increased (freeze buildup|stun buildup|shock chance)$",
        "HIGH",
        22,
        "ailment",
        "Alto risco de tomar Freeze-lock, Stun-lock ou Shock contínuo!",
    ),
    (
        r"^all monster damage from hits always ignites$",
        "HIGH",
        22,
        "ground_dot",
        "Todo hit aplica Ignite — trava recarga de ES e drena vida.",
    ),
    # =========================================================================
    # ⚠️ CHATO / ATENÇÃO (atrapalham o ritmo, mas são jogáveis com cuidado)
    # =========================================================================
    (
        r"^players are periodically cursed with (elemental weakness|temporal chains)$",
        "MEDIUM",
        20,
        "ele_vuln",
        "Maldição periódica no mapa — fique atento aos momentos em que ela ativa.",
    ),
    (
        r"^players are (periodically )?cursed with enfeeble$",
        "MEDIUM",
        18,
        "dps_cut",
        "Reduz seu dano e precisão contra os monstros.",
    ),
    (
        r"^area has patches of chilled ground$",
        "MEDIUM",
        16,
        "slow",
        "Chão de gelo desacelera movimento e velocidade de ataque ao pisar.",
    ),
    (
        r"^area has patches of desecrated ground$",
        "MEDIUM",
        18,
        "extra_chaos",
        "Chão de Chaos contínuo — desconfortável se Chaos Res estiver baixa.",
    ),
    (
        r"^monsters gain #% of maximum life as extra maximum energy shield$",
        "MEDIUM",
        16,
        "tanky",
        "Monstros ganham escudo extra enorme e demoram mais para morrer.",
    ),
    (
        r"^#% more monster life$",
        "MEDIUM",
        15,
        "tanky",
        "Monstros e Boss têm bem mais vida — lutas mais longas.",
    ),
    (
        r"^\+?#% monster (elemental resistances|physical damage reduction|chaos resistance)$",
        "MEDIUM",
        14,
        "tanky",
        "Monstros resistem mais ao seu dano.",
    ),
    (
        r"^monsters are (armoured|evasive)$",
        "MEDIUM",
        14,
        "tanky",
        "Monstros mitigam mais dano físico ou desviam de ataques.",
    ),
    (
        r"^monsters have #% increased armour, evasion and energy shield$",
        "MEDIUM",
        14,
        "tanky",
        "Monstros bem mais resistentes.",
    ),
    (
        r"^monsters take #% reduced extra damage from critical (hits|strikes)$",
        "MEDIUM",
        16,
        "anti_crit",
        "Corta boa parte do DPS de builds focadas em Crítico.",
    ),
    (
        r"^players gain #% reduced flask charges$",
        "MEDIUM",
        17,
        "no_sustain",
        "Frascos de Vida e Mana demoram mais para recarregar!",
    ),
    (
        r"^monsters inflict # grasping vine on hit$",
        "MEDIUM",
        16,
        "slow",
        "Prende seu movimento ao tomar hit — perigoso se ficar cercado.",
    ),
    (
        r"^monsters have #% chance to (poison|inflict bleeding) on hit$",
        "MEDIUM",
        15,
        "dot",
        "Monstros aplicam Poison/Bleed ao acertar.",
    ),
    (
        r"^monsters (poison|maim|hinder|blind) on hit",
        "MEDIUM",
        14,
        "dot",
        "Monstros aplicam debuff incômodo ao acertar.",
    ),
    (
        r"^monsters have #% increased area of effect$",
        "MEDIUM",
        16,
        "aoe",
        "Habilidades em área de Raros e Boss ficam bem maiores.",
    ),
    (
        r"^monsters have #% increased accuracy rating$",
        "MEDIUM",
        15,
        "anti_eva",
        "Monstros acertam mais fácil personagens de Evasion.",
    ),
    (
        r"^monsters have #% chance to steal power, frenzy and endurance charges on hit$",
        "MEDIUM",
        14,
        "charges",
        "Monstros roubam suas Charges ao te acertar.",
    ),
    (
        r"^rare monsters have # additional modifier$",
        "MEDIUM",
        14,
        "rare_buff",
        "Raros vêm mais fortes (em compensação, dão ótimo loot).",
    ),
    (
        r"^monsters have #% increased (ailment|stun) threshold$",
        "MEDIUM",
        12,
        "tanky",
        "Mais difícil congelar, stunnar ou aplicar Shock nos monstros.",
    ),
    (
        r"^monsters inflict #% increased flammability magnitude$",
        "MEDIUM",
        12,
        "ground_dot",
        "Aumenta chance/potência de Ignite dos monstros.",
    ),
    (
        r"^monsters cannot be stunned$",
        "MEDIUM",
        12,
        "tanky",
        "Monstros imunes a Stun.",
    ),
    (
        r"^monsters have #% increased effectiveness$",
        "MEDIUM",
        15,
        "monster_dmg",
        "Aumenta eficácia geral dos monstros.",
    ),
    # =========================================================================
    # 🟢 LEVE / ACEITÁVEL (bônus de packs/loot com risco baixo)
    # =========================================================================
    (
        r"^area contains # additional packs of ",
        "LOW",
        3,
        "bonus",
        "Packs extras no mapa (bom para XP e loot).",
    ),
    (
        r"^map has #% increased (magic monsters|number of rare monsters|monster rarity)$",
        "LOW",
        4,
        "bonus",
        "Mais monstros mágicos/raros — ótimo retorno de loot.",
    ),
    (
        r"^(area|map) contains an additional (magic|rare) chest$",
        "LOW",
        0,
        "bonus",
        "Baú extra grátis no mapa!",
    ),
    (
        r"^map bosses grant #% increased experience$",
        "LOW",
        0,
        "bonus",
        "Bônus de XP grátis no boss!",
    ),
    (
        r"^players have #% more ",
        "LOW",
        0,
        "bonus",
        "Mod benéfico para o jogador!",
    ),
]

_COMPILED_WAYSTONE_RULES = [
    (re.compile(pat), tier, score, tag, reason)
    for pat, tier, score, tag, reason in WAYSTONE_MOD_RULES
]


def is_waystone_item(raw_item_text):
    """Detecta em <0.1ms se o texto copiado com Ctrl+C do PoE2 é um Waystone (Mapa do Atlas)."""
    if not raw_item_text or len(raw_item_text.strip()) < 15:
        return False
    head = str(raw_item_text).replace("\r\n", "\n")[:500].lower()
    return ("item class: waystones" in head) or ("waystone tier:" in head)


def load_pob_build_defensive_profile(build_xml_path):
    """
    Lê rapidamente (<5ms) as defesas atuais da build do PoB2 (.xml) para gerar alertas
    personalizados no mapa (ex: Chaos Res baixa, falta de overcap contra Ele Weakness, Evasion/ES/Leech).
    """
    if not build_xml_path:
        return None
    try:
        tree = ET.parse(build_xml_path)
        root = tree.getroot()
        build_el = root.find("Build")
        if build_el is None:
            return None
        stats = {}
        for st in build_el.findall("PlayerStat"):
            k = st.attrib.get("stat")
            if k:
                try:
                    stats[k] = float(st.attrib.get("value") or 0.0)
                except (TypeError, ValueError):
                    pass
        return {
            "level": int(float(build_el.attrib.get("level") or 0)),
            "ascendancy": str(build_el.attrib.get("ascendClassName") or build_el.attrib.get("className") or ""),
            "life": stats.get("Life", 0.0),
            "es": stats.get("EnergyShield", 0.0),
            "evasion": stats.get("Evasion", 0.0),
            "armour": stats.get("Armour", 0.0),
            "block": stats.get("EffectiveBlockChance", 0.0),
            "chaos_res": stats.get("ChaosResist", 0.0),
            "fire_overcap": stats.get("FireResistOverCap", 0.0),
            "cold_overcap": stats.get("ColdResistOverCap", 0.0),
            "light_overcap": stats.get("LightningResistOverCap", 0.0),
            "crit_chance": stats.get("CritChance", 0.0),
            "mana_leech": stats.get("ManaLeechGainRate", 0.0),
            "life_leech": stats.get("LifeLeechGainRate", 0.0),
            "mana_regen": stats.get("ManaRegenRecovery", 0.0),
        }
    except Exception:
        return None


def analyze_waystone(raw_item_text, build_profile=None):
    """
    Analisa um Waystone (Mapa do Atlas) copiado do PoE2 e retorna veredito de perigo,
    nota (0–100), combos letais detectados, alertas personalizados da build PoB2 e
    classificação mod-por-mod. Execução 100% local (< 1 ms, zero tráfego HTTP).
    """
    if not is_waystone_item(raw_item_text):
        return None

    sections = [
        [ln.strip() for ln in sec.strip().splitlines() if ln.strip()]
        for sec in str(raw_item_text).replace("\r\n", "\n").split("--------")
        if sec.strip()
    ]
    if not sections:
        return None

    hdr_lines = sections[0]
    rarity = "NORMAL"
    body = []
    for ln in hdr_lines:
        low = ln.lower()
        if low.startswith("item class:"):
            continue
        elif low.startswith("rarity:"):
            rarity = ln.split(":", 1)[1].strip().upper()
        else:
            body.append(ln)
    name = body[0] if body else "Waystone"
    base_type = body[1] if len(body) >= 2 else name

    waystone_tier = 0
    waystone_drop_pct = 0
    item_rarity_pct = 0
    item_quant_pct = 0
    pack_size_pct = 0
    revives = None
    corrupted = False
    unidentified = False
    delirious_pct = 0

    skip_prefixes = (
        "item class:", "rarity:", "waystone tier:", "waystone drop chance:",
        "item rarity:", "item quantity:", "monster pack size:", "revives available:",
        "item level:", "can be used in a map device", "right click", "requirements:",
        "level:", "quality:", "area level:",
    )

    classified_mods = []
    seen_templates = set()
    tags_count = {}

    for sec in sections[1:]:
        for ln in sec:
            low = ln.lower()
            if low.startswith("{") or low.startswith("("):
                continue
            if low == "corrupted":
                corrupted = True
                continue
            if low == "unidentified":
                unidentified = True
                continue
            if low.startswith("waystone tier:"):
                nums = _extract_mod_numbers(ln)
                if nums:
                    waystone_tier = int(nums[0])
                continue
            if low.startswith("waystone drop chance:"):
                nums = _extract_mod_numbers(ln)
                if nums:
                    waystone_drop_pct = int(nums[0])
                continue
            if low.startswith("item rarity:"):
                nums = _extract_mod_numbers(ln)
                if nums:
                    item_rarity_pct = int(nums[0])
                continue
            if low.startswith("item quantity:"):
                nums = _extract_mod_numbers(ln)
                if nums:
                    item_quant_pct = int(nums[0])
                continue
            if low.startswith("monster pack size:"):
                nums = _extract_mod_numbers(ln)
                if nums:
                    pack_size_pct = int(nums[0])
                continue
            if low.startswith("revives available:"):
                nums = _extract_mod_numbers(ln)
                if nums:
                    revives = int(nums[0])
                continue
            if "players in area are" in low and "delirious" in low:
                nums = _extract_mod_numbers(ln)
                if nums:
                    delirious_pct = int(nums[0])
                classified_mods.append({
                    "raw": ln,
                    "tier": "HIGH" if delirious_pct >= 40 else "MEDIUM",
                    "score": 28 if delirious_pct >= 60 else (20 if delirious_pct >= 40 else 12),
                    "tag": "delirium",
                    "reason": f"Delirium ({delirious_pct}%): monstros dão bem mais dano e reduzem seu dano!",
                })
                tags_count["delirium"] = tags_count.get("delirium", 0) + 1
                continue
            if low.startswith(skip_prefixes):
                continue

            tpl = _normalize_mod_template(ln)
            if not tpl or tpl in seen_templates:
                continue
            # Ignora flavor/instrução de mapa sem números e sem palavras de mod
            if "map device" in tpl or "atlas" in tpl and "boss" not in tpl:
                continue

            nums = _extract_mod_numbers(ln)
            val = abs(nums[0]) if nums else 0.0

            matched = None
            for rx, tier, base_sc, tag, reason in _COMPILED_WAYSTONE_RULES:
                if rx.search(tpl):
                    sc = base_sc
                    # Escala levemente gravidade conforme magnitude do roll!
                    if tag == "no_sustain" and "less recovery" in tpl and val >= 50:
                        sc = 46
                    elif tag == "monster_dmg" and val >= 30:
                        sc = 32
                    elif tag == "extra_ele" and val >= 35:
                        sc = 30
                    elif tag == "ele_vuln" and "maximum player" in tpl and val >= 10:
                        sc = 48
                    elif tag == "speed" and val >= 30:
                        sc = 32
                    matched = (tier, sc, tag, reason)
                    break

            if matched:
                tier, sc, tag, reason = matched
                seen_templates.add(tpl)
                classified_mods.append({
                    "raw": re.sub(r"\s*\((?:implicit|enchant|fractured|desecrated|crafted|augmented)\)\s*$", "", ln, flags=re.IGNORECASE).strip(),
                    "tier": tier,
                    "score": sc,
                    "tag": tag,
                    "reason": reason,
                })
                tags_count[tag] = tags_count.get(tag, 0) + 1
            else:
                # Mod não mapeado explicitamente — exibe como informativo leve para nada passar invisível
                seen_templates.add(tpl)
                classified_mods.append({
                    "raw": ln,
                    "tier": "LOW",
                    "score": 5,
                    "tag": "other",
                    "reason": "Modificador secundário do mapa.",
                })

    # === DETECÇÃO DE COMBOS LETAIS ===
    combos = []
    combo_bonus = 0
    has = lambda k: tags_count.get(k, 0) > 0

    if has("ele_vuln") and (has("extra_ele") or has("monster_dmg") or tags_count.get("ele_vuln", 0) >= 2):
        combo_bonus += 28
        combos.append(
            "☠️ COMBO ELEMENTAL MORTAL: Redução/Penetração de Resistência + Dano Elemental/Extra (dano elemental multiplicado por 2x–3x!)"
        )
    if has("crit") and (has("monster_dmg") or has("extra_ele") or has("extra_chaos") or has("speed") or has("proj")):
        combo_bonus += 24
        combos.append(
            "☠️ COMBO ONE-SHOT DE CRÍTICO: Crítico dos monstros + Dano Extra / Velocidade / Projéteis!"
        )
    if (has("speed") or has("speed_burst")) and (has("proj") or has("aoe")):
        combo_bonus += 20
        combos.append(
            "☠️ COMBO METRALHADORA: Monstros acelerados + Projéteis Extras ou AoE gigante (muito difícil desviar)!"
        )
    if has("no_sustain") and (has("ground_dot") or has("ele_vuln") or has("monster_dmg") or has("def_cut")):
        combo_bonus += 22
        combos.append(
            "☠️ COMBO SEM SUSTAIN: Recuperação cortada junto com dano alto/chão de fogo — poções não seguram!"
        )
    if has("def_cut") and (has("monster_dmg") or has("crit") or has("phys_vuln")):
        combo_bonus += 20
        combos.append(
            "☠️ COMBO DEFESA QUEBRADA: Sua defesa foi reduzida em um mapa de dano amplificado!"
        )
    if tags_count.get("tanky", 0) >= 2:
        combo_bonus += 10
        combos.append(
            "⚠️ COMBO ESPONJA DE VIDA: Monstros muito tanques (lutas longas aumentam risco de erro)."
        )

    # === ALERTAS PERSONALIZADOS PARA A BUILD CARREGADA NO POB2 ===
    build_alerts = []
    build_bonus = 0
    if isinstance(build_profile, dict):
        chaos_res = float(build_profile.get("chaos_res") or 0.0)
        if has("extra_chaos") and chaos_res < 50:
            build_bonus += 14
            build_alerts.append(
                f"🚨 SUA BUILD: Chaos Res está em {chaos_res:.0f}% — mapa com Extra Chaos vai dar dano absurdo!"
            )
        min_overcap = min(
            float(build_profile.get("fire_overcap") or 0.0),
            float(build_profile.get("cold_overcap") or 0.0),
            float(build_profile.get("light_overcap") or 0.0),
        )
        if any("elemental weakness" in m["raw"].lower() for m in classified_mods) and min_overcap < 25:
            build_bonus += 12
            build_alerts.append(
                f"🚨 SUA BUILD: Seu menor overcap elemental é +{min_overcap:.0f}% — Elemental Weakness vai derrubar sua Res abaixo de 75%!"
            )
        evasion = float(build_profile.get("evasion") or 0.0)
        es = float(build_profile.get("es") or 0.0)
        if has("anti_eva") and evasion >= 2500:
            build_bonus += 8
            build_alerts.append(
                f"⚠️ SUA BUILD: Defesa principal é Evasion ({evasion:,.0f}) — Accuracy alta dos monstros corta seu desvio!"
            )
        if has("ground_dot") and es >= 700:
            build_bonus += 6
            build_alerts.append(
                f"⚠️ SUA BUILD: Você usa Energy Shield ({es:,.0f}) — chão em chamas trava a recarga do ES!"
            )
        if has("anti_crit") and float(build_profile.get("crit_chance") or 0.0) >= 35:
            build_alerts.append(
                f"⚠️ SUA BUILD: Sua build usa Crítico — monstros reduzem dano crítico (clear bem mais lento)."
            )
        if has("no_sustain") and (float(build_profile.get("mana_leech") or 0.0) > 0 or float(build_profile.get("life_leech") or 0.0) > 0):
            build_bonus += 8
            build_alerts.append(
                "⚠️ SUA BUILD: Você depende de Leech/Frascos — mod de sustain cortado vai faltar Mana/Vida!"
            )

    # Se o mapa tem 0 revives disponíveis (ex: 6 mods no PoE2 = 1 portal/0 revives!), risco de perder o mapa sobe!
    if revives is not None and revives == 0 and (any(m["tier"] in ("EXTREME", "HIGH") for m in classified_mods)):
        combo_bonus += 8

    # === PONTUAÇÃO FINAL E VEREDITO ===
    mod_sum = sum(m["score"] for m in classified_mods)
    total_score = min(100, mod_sum + combo_bonus + build_bonus)
    extreme_count = sum(1 for m in classified_mods if m["tier"] == "EXTREME")
    high_count = sum(1 for m in classified_mods if m["tier"] == "HIGH")

    if unidentified:
        verdict = "❓ WAYSTONE NÃO IDENTIFICADO"
        verdict_level = "UNKNOWN"
        verdict_color = "#38bdf8"
        advice = "Use um Scroll of Wisdom para identificar os modificadores antes de entrar no mapa."
    elif extreme_count >= 2 or total_score >= 82 or (extreme_count >= 1 and len(combos) >= 1):
        verdict = "☠️ MAPA ABSURDO / EXTREMO — EVITE OU RE-ROLE!"
        verdict_level = "EXTREME"
        verdict_color = "#ef4444"
        advice = "Altíssima chance de one-shot ou brick! Recomendado vender, guardar para build mais tanque ou usar outro Waystone."
    elif extreme_count >= 1 or high_count >= 3 or total_score >= 55:
        verdict = "🔥 MAPA PERIGOSO — ALTO RISCO DE MORTE"
        verdict_level = "HIGH"
        verdict_color = "#f97316"
        advice = "Mods pesados presentes. Só entre se estiver sobrando DPS/EHP e com muito cuidado em packs e bosses."
    elif high_count >= 1 or total_score >= 28:
        verdict = "⚠️ MAPA MODERADO — JOGÁVEL COM ATENÇÃO"
        verdict_level = "MEDIUM"
        verdict_color = "#facc15"
        advice = "Tem 1–2 mods que exigem cuidado, mas é perfeitamente realizável sem sufoco."
    else:
        verdict = "🟢 MAPA TRANQUILO — LEVE E SEGURO!"
        verdict_level = "SAFE"
        verdict_color = "#22c55e"
        advice = "Mods leves/aceitáveis! Ótimo mapa para farmar rápido e subir XP sem sustos."

    tier_order = {"EXTREME": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
    classified_mods.sort(key=lambda m: (tier_order.get(m["tier"], 9), -m["score"]))

    return {
        "ok": True,
        "name": name,
        "base_type": base_type,
        "rarity": rarity,
        "waystone_tier": waystone_tier,
        "waystone_drop_pct": waystone_drop_pct,
        "item_rarity_pct": item_rarity_pct,
        "item_quant_pct": item_quant_pct,
        "pack_size_pct": pack_size_pct,
        "revives": revives,
        "corrupted": corrupted,
        "unidentified": unidentified,
        "danger_score": int(total_score),
        "verdict": verdict,
        "verdict_level": verdict_level,
        "verdict_color": verdict_color,
        "advice": advice,
        "extreme_count": extreme_count,
        "high_count": high_count,
        "combos": combos,
        "build_alerts": build_alerts,
        "mods": classified_mods,
    }
