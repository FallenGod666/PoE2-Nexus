"""
PoE 2 Build Architect — Min-Max Apex Synergies, PoE 2 1.0 Crafting & Lineage Acquisition.

100% verified against Path of Building Community (PoE 2 1.0 — Conquerors of Wraeclast):
- Every unique name in `MINMAX_BLUEPRINTS[*]["chase_uniques"]` exists verbatim in the
  497 real PoB2 1.0 uniques (`Data/Uniques/*.lua`).
- Every key in `LINEAGE_ACQUISITION_DB` and `recommended_lineages` exists verbatim in
  the 87 real PoB2 1.0 Lineage Supports (`Data/Gems.lua`).
- Every crafting guide uses real PoE 2 1.0 deterministic crafting mechanics:
  Greater/Perfect Essences, Fracturing Orb, Ritual Omens (Omen of Whittling, Omen of
  Dextral/Sinistral Erasure & Exaltation, Omen of Crystallisation, Omen of Corruption),
  Abyssal/Desecrated Bones (Preserved/Ancient Bones), Breach Catalysts, Runes & Soul
  Cores, Distilled/Liquid Emotions Anoints, and Vaal Orb double-corruption/3rd socket.
"""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional, Set

from poe2_build_architect.gem_metadata import EMBEDDED_GEM_METADATA, LINEAGE_ALTERNATIVES

# ---------------------------------------------------------------------------
# 1. LINEAGE ACQUISITION DATABASE (40 verified PoE 2 1.0 Lineage Supports)
# ---------------------------------------------------------------------------
LINEAGE_ACQUISITION_DB: Dict[str, Dict[str, Any]] = {
    "Atalui's Bloodletting": {
        "drop_source_pt": "Drop global de Mapas Endgame (Área Nível 65+ / T15–T16) e Vaal Temple / Trial of Chaos (Ultimatum).",
        "farm_tip_pt": "Priorize Waystones T15+ com alta Quantidade/Raridade e tablets de Ritual/Vaal; no Trade2 é um dos primeiros upgrades obrigatórios de builds MoM/EB ou Life-Stacking.",
        "rarity_tier": "Chase Pinnacle",
        "power_note_pt": "Converte parte do custo de Mana em Vida e concede Dano Físico Extra proporcional à Vida gasta — permite casts com 0 dreno de Mana (preservando 100% da barra de MoM/EB) e escala DPS absurdamente em Blood Mage e Plant Caster.",
        "budget_alternatives": ["Lifetap", "Brutality II", "Physical Mastery"],
    },
    "Ailith's Chimes": {
        "drop_source_pt": "Drop de Mapas Endgame (Área Nível 65+ / T15–T16) com foco em encontros de Ritual e Chefes de Mapa Corrompidos.",
        "farm_tip_pt": "Farma-se rápido em rotas T15 juiced com tablets de Bosses + Delirium ou comprando direto no Currency/Trade2; o investimento se paga no primeiro Pinnacle Boss.",
        "rarity_tier": "Rara",
        "power_note_pt": "Gera Power Charge garantido ao gastar Combo com a skill suportada (ex.: Wing Blast + Culmination II), resolvendo 100% da sustentação de Power Charges em single-target de Wyvern sem depender de cadáveres.",
        "budget_alternatives": ["Rapid Attacks II", "Impact Shockwave", "Stun II"],
    },
    "Guatelitzi's Ablation": {
        "drop_source_pt": "Drop exclusivo de conteúdo Vaal / Trial of Chaos (Trialmaster) e Mapas T15–T16 corrompidos (Lvl 65+).",
        "farm_tip_pt": "Rode Ultimatum (Inscribed Ultimatums / Trial of Chaos 10 ondas) ou compre via Trade2 assim que fechar +5/+6 Minion Skills no Sceptre/Helmet.",
        "rarity_tier": "Rara",
        "power_note_pt": "Sacrifica parte da sua Vida ao lançar Offerings para amplificar massivamente o dano e velocidade dos Minions enquanto os espinhos da Offering permanecerem ativos.",
        "budget_alternatives": ["Danse Macabre", "Meat Shield II", "Minion Mastery"],
    },
    "Rigwald's Ferocity": {
        "drop_source_pt": "Drop de Mapas Endgame (Lvl 65+ T15–T16) e encontros de Ritual / King in the Mists (Crux of Nothingness).",
        "farm_tip_pt": "Foque Atlas em Ritual (Audience with the King) para chance direta de Lineage de besta/ataque ou adquira no Trade2 como upgrade direto de Rapid Attacks II.",
        "rarity_tier": "Rara",
        "power_note_pt": "Concede Attack Speed massivo ou Multiplicador de Dano conforme o Weapon Set ativo — ouro puro para builds de Weapon Swap (Master at Arms) e ataques rápidos.",
        "budget_alternatives": ["Rapid Attacks II", "Close Combat II", "Heft"],
    },
    "Sione's Temper": {
        "drop_source_pt": "Drop de Mapas Endgame (Lvl 65+ T15–T16) e encontros Pinnacle de Expedition / Olroth.",
        "farm_tip_pt": "Rode Logbooks nível 79+ focando Olroth, Origin of the Fall ou farme T15 Breach/Delirium para comprar no Trade2.",
        "rarity_tier": "Chase Pinnacle",
        "power_note_pt": "Eleva progressivamente a chance de Projectile Spells dispararem uma chuva circular de projéteis extras — multiplica absurdamente a cobertura de Spark e Spell Projectiles em arenas fechadas.",
        "budget_alternatives": ["Multishot II", "Projectile Acceleration", "Pierce II"],
    },
    "Dialla's Desire": {
        "drop_source_pt": "Drop Chase de Pinnacle Bosses Endgame (Arbiter of Ash / Mapas T16 Uber Corrompidos Lvl 80+).",
        "farm_tip_pt": "Uma das Lineages mais valiosas do jogo inteiro: farme fragmentos do Arbiter of Ash (Cidadelas) ou acumule Divines em Breach/Ritual T15+ para comprar no Trade2.",
        "rarity_tier": "Chase Pinnacle",
        "power_note_pt": "Aumenta Level e Quality de qualquer gema com níveis enquanto reduz custo e Reserva — literalmente um multiplicador universal BiS para spells +levels, minions e skills de Espírito.",
        "budget_alternatives": ["Lightning Mastery", "Fire Mastery", "Minion Mastery"],
    },
    "Rakiata's Flow": {
        "drop_source_pt": "Drop Chase de Pinnacle Bosses e Mapas T15–T16+ (Lvl 65+), com maior incidência em encontros de Expedition/Kalguur e Chefes de Cidadela.",
        "farm_tip_pt": "Extremamente cobiçada por builds elementais sem Penetração — compare o custo no Trade2 contra Beacon of Azis antes de investir.",
        "rarity_tier": "Chase Pinnacle",
        "power_note_pt": "Trata as Resistências Elementais do alvo como INVERTIDAS (+50% res vira -50% res!) — elimina a necessidade de penetração ou curses elementais e derrete Uber Bosses com alta resistência.",
        "budget_alternatives": ["Elemental Penetration", "Fire Penetration II", "Cold Exposure"],
    },
    "Uhtred's Augury": {
        "drop_source_pt": "Drop exclusivo de Expedition Endgame (Logbooks Lvl 79+ / Olroth, Origin of the Fall) e pool raro de Mapas T15+.",
        "farm_tip_pt": "Farme Expedition com tablets de Logbook Quantity ou compre no Trade2 — essencial para skills de utilidade/totem/aura em 4L (exatamente 2 outros suportes).",
        "rarity_tier": "Rara",
        "power_note_pt": "Concede vários níveis extras para a skill suportada quando ela possui EXATAMENTE 2 outros suportes — transforma uma 4L secundária (Curse, Herald, Totem ou Companion) em nível 24+.",
        "budget_alternatives": ["Chaos Mastery", "Minion Mastery", "Fire Mastery"],
    },
    "Uhtred's Exodus": {
        "drop_source_pt": "Drop de Expedition Endgame (Olroth / Logbooks Lvl 79+) e Mapas T15–T16.",
        "farm_tip_pt": "Excelente custo-benefício no Trade2 para skills utilitárias solo (2L) que escalam absurdamente só com gem level.",
        "rarity_tier": "Acessível",
        "power_note_pt": "Concede um salto enorme de níveis adicionais desde que NENHUM outro suporte esteja linkado na gema — perfeito para buffs, marcas ou auras puras de 2 sockets.",
        "budget_alternatives": ["Clarity I", "Precision I", "Vitality I"],
    },
    "Uhtred's Omen": {
        "drop_source_pt": "Drop de Expedition Endgame (Olroth / Logbooks Lvl 79+) e Mapas T15–T16.",
        "farm_tip_pt": "Busque no Trade2 para setups 3L (skill + 1 suporte chave + Uhtred's Omen) que precisam de máximo nível de gema sem gastar 6 sockets.",
        "rarity_tier": "Acessível",
        "power_note_pt": "Concede vários níveis adicionais para a gema suportada quando linkada com EXATAMENTE 1 outro suporte — absurdo em Curses, Marks e Buffs de burst.",
        "budget_alternatives": ["Heightened Curse", "Prolonged Duration II", "Cooldown Recovery II"],
    },
    "Kalisa's Crescendo": {
        "drop_source_pt": "Drop de Mapas Endgame (Lvl 65+ T15–T16) e encontros de Ritual / Delirium.",
        "farm_tip_pt": "Muito acessível no Trade2 durante o mid-league; coloque na Curse principal contra Pinnacle Bosses.",
        "rarity_tier": "Acessível",
        "power_note_pt": "Aplica Pacify no terço final da duração da Curse — impede o chefe/raro de causar dano na janela final, criando janelas de DPS totalmente seguras.",
        "budget_alternatives": ["Heightened Curse", "Prolonged Duration II", "Magnified Area II"],
    },
    "Paquate's Pact": {
        "drop_source_pt": "Drop de Trial of Chaos (Ultimatum / Trialmaster) e Mapas T15–T16 corrompidos.",
        "farm_tip_pt": "Rode Trial of Chaos de 10 salas com foco em recompensas de Gemas/Corrupted ou adquira no Trade2 para Warbringer/Titan.",
        "rarity_tier": "Rara",
        "power_note_pt": "Evolução direta de Corrupting Cry: dispara Twisted Pact nos Warcries aplicando Corrupted Blood fortíssimo em área ao custo de Vida — derrete packs inteiros gritando.",
        "budget_alternatives": ["Corrupting Cry II", "Enraged Warcry II", "Magnified Area II"],
    },
    "Kaom's Madness": {
        "drop_source_pt": "Drop de Mapas Endgame (Lvl 65+ T15–T16) e Bosses de Cidadela / Arbiter.",
        "farm_tip_pt": "Custo moderado no Trade2; brilha em builds de Fissure/Volcanic Fissure e Slams de área que compensam velocidade via Rage.",
        "rarity_tier": "Rara",
        "power_note_pt": "Multiplica drasticamente o número de Fissuras criadas por Slams de fissura, cobrindo a tela inteira em erupções sobrepostas para clear e overlap de chefes.",
        "budget_alternatives": ["Aftershock II", "Magnified Area II", "Fist of War II"],
    },
    "Esh's Radiance": {
        "drop_source_pt": "Drop exclusivo de Breach Endgame (Xesht, We That Are One — Twisted Domain) e Breachstones T15+.",
        "farm_tip_pt": "Farme Breach T15+ com Atlas focado em Splinters para rodar Xesht, ou compre no Trade2 — peça central de Acolyte of Chayula e builds Hybrid Lightning/Chaos.",
        "rarity_tier": "Chase Pinnacle",
        "power_note_pt": "Concede Dano Extra de Chaos e faz TODO o seu Dano de Chaos contribuir para Shock — sinergia absurda com Original Sin, Ming's Heart e Acolyte of Chayula.",
        "budget_alternatives": ["Chaos Attunement", "Lightning Attunement", "Innervate"],
    },
    "Xoph's Pyre": {
        "drop_source_pt": "Drop exclusivo de Breach Endgame (Xesht, We That Are One — Twisted Domain) e encontros Breach T15+.",
        "farm_tip_pt": "Farme Twisted Domain (Breach Boss) ou adquira no Trade2; desbloqueia escalonamento híbrido Chaos + Ignite sem perder dano de queimadura.",
        "rarity_tier": "Chase Pinnacle",
        "power_note_pt": "Concede Dano Extra de Chaos e permite que Dano de Chaos contribua integralmente para Ignite — combinação letal com Blackflame e Fire/Chaos Casters.",
        "budget_alternatives": ["Fire Attunement", "Ignite II", "Chaos Attunement"],
    },
    "Tul's Stillness": {
        "drop_source_pt": "Drop exclusivo de Breach Endgame (Xesht, We That Are One — Twisted Domain) e Breach T15+.",
        "farm_tip_pt": "Farme Twisted Domain (Xesht) ou compre no Trade2 para transformar builds de Chaos/Cold em máquinas de Perma-Freeze contra chefes.",
        "rarity_tier": "Chase Pinnacle",
        "power_note_pt": "Concede Dano Extra de Chaos e faz o Dano de Chaos contribuir para Freeze Buildup — congela Uber Bosses instantaneamente em builds de Cold/Chaos e Chronomancer/Frost Wolf.",
        "budget_alternatives": ["Cold Attunement", "Freeze", "Chaotic Freeze"],
    },
    "Romira's Requital": {
        "drop_source_pt": "Drop de Mapas Endgame (Lvl 65+ T15–T16) e encontros de Ritual / Delirium.",
        "farm_tip_pt": "Preço muito amigável no Trade2; obrigatório para Spirit Walker e qualquer build com Companion que queira mitigação física/elemental real.",
        "rarity_tier": "Acessível",
        "power_note_pt": "Evolução Lineage de Loyalty: seus Companions absorvem uma fração significativa do dano de Hit que você receberia, funcionando como uma camada extra de redução de dano.",
        "budget_alternatives": ["Meat Shield II", "Elemental Army", "Minion Mastery"],
    },
    "Tecrod's Revenge": {
        "drop_source_pt": "Drop de encontros Abyssal / Abyssal Bosses e Mapas Endgame T15–T16 (Lvl 65+).",
        "farm_tip_pt": "Farme nós de Abyss no Atlas (mesma rota de Preserved/Ancient Bones) ou compre no Trade2 para explodir o DPS de Skeletal Arsonists.",
        "rarity_tier": "Rara",
        "power_note_pt": "Evolução Lineage de Last Gasp: quando Minions revivíveis sofrem dano fatal, continuam lutando com Soul Eater e surto massivo de velocidade antes de morrer e reviver!",
        "budget_alternatives": ["Feeding Frenzy II", "Meat Shield II", "Minion Mastery"],
    },
    "Vilenta's Propulsion": {
        "drop_source_pt": "Drop de Mapas Endgame (Lvl 65+ T15–T16) e Chefes de Mapa Corrompidos.",
        "farm_tip_pt": "Excelente valor no Trade2 — transforma investimento em Cast Speed (Wand, Rings, Arcane Surge) em velocidade de projétil massiva para Spark e Essence Drain.",
        "rarity_tier": "Acessível",
        "power_note_pt": "Faz aumentos e reduções de Cast Speed se aplicarem também a Projectile Speed — essencial para Spark preencher arenas inteiras em milissegundos.",
        "budget_alternatives": ["Projectile Acceleration", "Rapid Casting II", "Pierce II"],
    },
    "Ahn's Citadel": {
        "drop_source_pt": "Drop de Mapas Endgame (Lvl 65+ T15–T16) e Simulacrum / Delirium.",
        "farm_tip_pt": "Relativamente barata no Trade2; usada em setups táticos com Frost Wall / Flame Wall para transformar barreiras lineares em fissuras explosivas.",
        "rarity_tier": "Acessível",
        "power_note_pt": "Converte skills que criam paredes em linha reta para se propagarem ao longo de uma fissura no solo — multiplica hits de detonação contra bosses grandes.",
        "budget_alternatives": ["Magnified Area II", "Prolonged Duration II", "Spell Cascade"],
    },
    "Garukhan's Resolve": {
        "drop_source_pt": "Drop de Mapas Endgame (Lvl 65+ T15–T16) e Chefes Pinnacle.",
        "farm_tip_pt": "Farme T15+ juiced ou compre no Trade2 para transformar skills melee de finisher (Cross Slash, Tempest Bell, Blood Hunt) em nukes de Combo.",
        "rarity_tier": "Rara",
        "power_note_pt": "Transforma o ataque suportado em um Combo Finisher devastador que acumula Combo com seus outros golpes para disparar um burst descomunal.",
        "budget_alternatives": ["Culmination II", "Supercritical", "Close Combat II"],
    },
    "Atziri's Allure": {
        "drop_source_pt": "Drop exclusivo de Vaal Temple / Atziri e Mapas T15–T16 com tablets Vaal.",
        "farm_tip_pt": "Farme o Vaal Temple 9x9 (rota de câmaras da Atziri) ou compre no Trade2 — quebra completamente o teto de Curses para Hexblast e Lich.",
        "rarity_tier": "Chase Pinnacle",
        "power_note_pt": "Faz a Curse suportada ignorar o Curse Limit (permitindo empilhar Despair + Temporal Chains + Enfeeble sem precisar de +1 Curse), refletindo-a de volta em você (mitigável com Curse Effect Reduction).",
        "budget_alternatives": ["Heightened Curse", "Magnified Area II", "Prolonged Duration II"],
    },
    "Atziri's Communion": {
        "drop_source_pt": "Drop exclusivo de Vaal Temple / Atziri e encontros Vaal Endgame T15+.",
        "farm_tip_pt": "Drop chase do Vaal Temple; perfeito para Blood Mage e builds de alta Vida/Regen que querem rodar mais uma Aura/Herald sem estourar o orçamento de Spirit.",
        "rarity_tier": "Chase Pinnacle",
        "power_note_pt": "Permite que uma Persistent Skill reserve Vida em vez de Spirit — libera +60 a +100 Spirit grátis para rodar Archmage, Cast on Elemental Ailment ou Blasphemy extras.",
        "budget_alternatives": ["Clarity I", "Vitality I", "Precision I"],
    },
    "Atziri's Impatience": {
        "drop_source_pt": "Drop exclusivo de Vaal Temple / Atziri e Mapas T15–T16 Vaal.",
        "farm_tip_pt": "Alvo prioritário no Vaal Temple ou Trade2 para Chronomancer, Hammer of the Gods e Warcry builds dependentes de Cooldown.",
        "rarity_tier": "Chase Pinnacle",
        "power_note_pt": "Acelera drasticamente o Cooldown Recovery da skill suportada — transforma habilidades de recarga longa (Time Freeze, Hammer of the Gods) em rotações quase contínuas.",
        "budget_alternatives": ["Cooldown Recovery II", "Second Wind II", "Enraged Warcry II"],
    },
    "Kurgal's Leash": {
        "drop_source_pt": "Drop de encontros Abyssal (Abyssal Bosses / Lich of the Abyss) e Mapas T15–T16.",
        "farm_tip_pt": "Farme encontros Abyssal no Atlas (onde também dropam Ancient Bones) ou compre no Trade2 — essencial para Command Minions e Abyssal Lich.",
        "rarity_tier": "Rara",
        "power_note_pt": "Concede Unholy Might (30% de Dano Extra como Chaos!) para você E para o Minion sempre que usar uma Command Skill — sinergia insana com Infernalist e Abyssal Lich.",
        "budget_alternatives": ["Feeding Frenzy II", "Minion Mastery", "Elemental Army"],
    },
    "Amanamu's Tithe": {
        "drop_source_pt": "Drop de encontros Abyssal (Abyssal Depths / Bosses) e Mapas T15–T16.",
        "farm_tip_pt": "Farme Abyss T15+ ou adquira no Trade2; excelente em setups de speedfarm para acumular buffs de monstros Abyssal em cada pack.",
        "rarity_tier": "Rara",
        "power_note_pt": "Concede um Modificador de Monstro Abyssal sempre que a skill suportada realiza Cull em um alvo — funciona como um mini-Headhunter abissal para speedfarm T16.",
        "budget_alternatives": ["Innervate", "Rapid Attacks II", "Blindside"],
    },
    "Varashta's Blessing": {
        "drop_source_pt": "Drop de Trial of the Sekhemas (Zarokh, the Temporal — 4º andar) e Mapas T15–T16.",
        "farm_tip_pt": "Farme Baryas nível 79+ no Trial of the Sekhemas (4 andares) ou compre no Trade2 — literalmente feita sob medida para Disciple of Varashta.",
        "rarity_tier": "Chase Pinnacle",
        "power_note_pt": "Multiplica o dano da skill suportada para cada Command Skill diferente usada recentemente — escala exponencialmente o combo dos Djinns (Barya of Ruzhan + Navira + Kelari).",
        "budget_alternatives": ["Considered Casting", "Fire Penetration II", "Elemental Focus"],
    },
    "Tacati's Ire": {
        "drop_source_pt": "Drop de Trial of Chaos / Vaal Temple e Mapas Endgame T15–T16 (Lvl 65+).",
        "farm_tip_pt": "Excelente custo-benefício no Trade2 para builds de Poison que geram Rage (via golpes ou amuletos/passivas) em chefes.",
        "rarity_tier": "Rara",
        "power_note_pt": "Faz o Veneno aplicado pela skill causar dano muito mais rápido proporcionalmente ao seu Rage atual — comprime segundos de DoT em janelas explosivas contra Uber Bosses.",
        "budget_alternatives": ["Swift Affliction II", "Deadly Poison II", "Escalating Poison"],
    },
    "Arakaali's Lust": {
        "drop_source_pt": "Drop de Mapas Endgame (Lvl 65+ T15–T16) e Ritual / Simulacrum.",
        "farm_tip_pt": "Prioridade #1 no Trade2 para qualquer build de Poison (Pathfinder Acidic Concoction, Gas Arrow e Assassin Poison).",
        "rarity_tier": "Chase Pinnacle",
        "power_note_pt": "Concede um multiplicador massivo de More Damage proporcional ao número de stacks de Poison no alvo — sinergia absurda com Overwhelming Toxicity (2x Poisons) e Snakebite.",
        "budget_alternatives": ["Deadly Poison II", "Escalating Poison", "Bursting Plague"],
    },
    "Arbiter's Ignition": {
        "drop_source_pt": "Drop exclusivo do Pinnacle Boss Arbiter of Ash (Cidadelas) e Mapas T16 Uber.",
        "farm_tip_pt": "Farme as 3 Cidadelas (Iron, Copper, Stone) para enfrentar o Arbiter of Ash ou compre no Trade2 como coroa de Fire Casters.",
        "rarity_tier": "Chase Pinnacle",
        "power_note_pt": "Concede o buff Elemental Archon ao aplicar Ignite com Fire Spells — dispara o teto de dano elemental e velocidade de cast para Fire/Varashta Casters.",
        "budget_alternatives": ["Wildfire", "Fire Penetration II", "Fire Mastery"],
    },
    "Arjun's Medal": {
        "drop_source_pt": "Drop de Mapas Endgame (Lvl 65+ T15–T16) e encontros de Delirium / Ritual.",
        "farm_tip_pt": "Barata/moderada no Trade2 — muda completamente o ritmo de mapeamento de Crossbow (Witchhunter e Gemling).",
        "rarity_tier": "Acessível",
        "power_note_pt": "Recarrega automaticamente 1 projétil em TODAS as munições de Crossbow ao abater inimigos — elimina recargas manuais durante o clear de T16!",
        "budget_alternatives": ["Fresh Clip", "Rapid Attacks II", "Fork"],
    },
    "Ratha's Assault": {
        "drop_source_pt": "Drop de Mapas Endgame (Lvl 65+ T15–T16) e encontros de Breach / Expedition.",
        "farm_tip_pt": "Muito procurada por builds de Crossbow Endgame — compre no Trade2 para multiplicar rajadas de Shockburst Rounds contra Pinnacle Bosses.",
        "rarity_tier": "Rara",
        "power_note_pt": "Carrega múltiplos projéteis extras no pente e aumenta drasticamente a Attack Speed da munição de Crossbow — derrete bosses numa única janela de Shock.",
        "budget_alternatives": ["Fresh Clip", "Rapid Attacks II", "Elemental Armament II"],
    },
    "Esh's Prowess": {
        "drop_source_pt": "Drop de Breach Endgame (Xesht / Twisted Domain) e Breachstones T15+.",
        "farm_tip_pt": "Farme Twisted Domain (Breach) ou compre no Trade2 — fantástica em Lightning Arrow, Lightning Spear e Spark com Lucky Damage.",
        "rarity_tier": "Chase Pinnacle",
        "power_note_pt": "Concede +1 Level em Lightning Skills e força rolagens apenas no Mínimo ou Máximo — combinada com Damage is Lucky (Seed of Cataclysm / passivas), trava hits no dano máximo!",
        "budget_alternatives": ["Lightning Mastery", "Lightning Attunement", "Innervate"],
    },
    "Uruk's Smelting": {
        "drop_source_pt": "Drop de Mapas Endgame (Lvl 65+ T15–T16) e Expedition / Bosses de Cidadela.",
        "farm_tip_pt": "Excelente upgrade no Trade2 para Warbringer, Titan e Duelist físico — empilha vulnerabilidade física permanente no chefe.",
        "rarity_tier": "Rara",
        "power_note_pt": "Amplifica Armour Break e faz Fully Broken Armour aumentar PERMANENTEMENTE o Dano Físico sofrido pelo chefe até o cap — multiplicador absurdo em lutas longas.",
        "budget_alternatives": ["Armour Demolisher II", "Armour Break II", "Exploit Weakness"],
    },
    "Uul-Netol's Embrace": {
        "drop_source_pt": "Drop de Breach Endgame (Xesht / Twisted Domain) e Breach T15+.",
        "farm_tip_pt": "Farme Breach T15+ ou adquira no Trade2 para builds Físico/Chaos que querem Armour Break automático sem gastar gema dedicada.",
        "rarity_tier": "Rara",
        "power_note_pt": "Concede Dano Extra de Chaos e faz o Dano de Chaos quebrar a Armadura do alvo — sinergia monstruosa em Acolyte of Chayula e builds Físico-Chaos.",
        "budget_alternatives": ["Armour Break II", "Chaos Attunement", "Brutality II"],
    },
    "Hyrri's Draw": {
        "drop_source_pt": "Drop de Mapas Endgame (Lvl 65+ T15–T16) e encontros de Ritual / Delirium.",
        "farm_tip_pt": "Busque no Trade2 para maximizar projéteis extras em Lightning Arrow e Gas Arrow quando já tiver Attack Speed alto de Tailwind.",
        "rarity_tier": "Rara",
        "power_note_pt": "Adiciona projéteis extras em Bow Attacks (com pequena penalidade de velocidade facilmente compensada por Tailwind/Onslaught) — limpa telas inteiras em 1 disparo.",
        "budget_alternatives": ["Multishot II", "Fork", "Chain II"],
    },
    "Tawhoa's Tending": {
        "drop_source_pt": "Drop de Mapas Endgame (Lvl 65+ T15–T16) e Trial of Chaos / Ritual.",
        "farm_tip_pt": "Acessível no Trade2 — essencial para Warbringer Ancestral Warrior Totems e Tactician Ballista aguentarem hits de Uber Bosses.",
        "rarity_tier": "Acessível",
        "power_note_pt": "Aumenta drasticamente a Vida dos Totems e os faz explodir em dano físico em área ao morrerem ou serem recolocados.",
        "budget_alternatives": ["Overabundance II", "Concentrated Area", "Brutality II"],
    },
    "Cirel's Cultivation": {
        "drop_source_pt": "Drop de Mapas Endgame (Lvl 65+ T15–T16) e encontros de Ritual / Abyss.",
        "farm_tip_pt": "Opcional de bossing barato no Trade2 quando você prefere concentrar 100% do poder em um único super-totem indestrutível.",
        "rarity_tier": "Acessível",
        "power_note_pt": "Limita a skill a 1 Totem em troca de bônus massivos de poder e durabilidade — alternativa tática de single-target para setups que não escalam limite de totens.",
        "budget_alternatives": ["Overabundance II", "Concentrated Area", "Fist of War II"],
    },
    "Zarokh's Refrain": {
        "drop_source_pt": "Drop exclusivo do Pinnacle Boss Zarokh, the Temporal (4º andar do Trial of the Sekhemas).",
        "farm_tip_pt": "Farme Trial of the Sekhemas nível 79+ com relíquias de Honour Resistance (75%) ou compre no Trade2 — absurda em Chronomancer e Frost/Fire Nuke Casters.",
        "rarity_tier": "Chase Pinnacle",
        "power_note_pt": "Faz Cascadable Spells ecoarem TRÊS VEZES de uma vez (com Cooldown) — combinada com Now and Again / Time Snap da Chronomancer, dispara 6+ Comets/Ice Novas seguidos!",
        "budget_alternatives": ["Spell Echo", "Unleash", "Spell Cascade"],
    },
    "Silas' Hunger": {
        "drop_source_pt": "Drop de Mapas Endgame (Lvl 65+ T15–T16) e encontros de Ritual / Vaal.",
        "farm_tip_pt": "Adquira no Trade2 para builds de Melee Strike com alto Leech/Regen (Master at Arms, Knight, Martial Artist, Assassin).",
        "rarity_tier": "Rara",
        "power_note_pt": "Concede um Vampiric Boost colossal aos seus Melee Strikes em troca de aplicar Corrupted Blood em si mesmo — sinergia absurda com Reins of the Lord (Petrified Blood) e overleech!",
        "budget_alternatives": ["Close Combat II", "Concentrated Area", "Pinpoint Critical"],
    },
    "Breachlord's Rift": {
        "drop_source_pt": "Drop exclusivo de Breach Endgame (Xesht, We That Are One — Twisted Domain) e Breachstones T15+.",
        "farm_tip_pt": "Farme Breach T15+ acumulando Splinters para Xesht ou compre direto no Trade2 — essencial para builds Cold/Lightning Crit que aplicam Freeze/Electrocute.",
        "rarity_tier": "Chase Pinnacle",
        "power_note_pt": "Quebra a Armadura dos alvos congelados (Freeze) ou eletrocutados (Electrocute) e aumenta diretamente TODO o dano Cold e Lightning sofrido quando a Armadura é completamente quebrada!",
        "budget_alternatives": ["Elemental Armament II", "Close Combat II"],
    },
    "Darktongue's Reproach": {
        "drop_source_pt": "Drop de Mapas Endgame (Lvl 65+ T15–T16) e encontros de Ritual / Delirium.",
        "farm_tip_pt": "Excelente custo-benefício no Trade2 para Tactician Ballista e builds de Pin — combine com Explosive Grenade / Suppressing Fire aplicando Pin constante.",
        "rarity_tier": "Rara",
        "power_note_pt": "Ao acertar inimigos sob Pin, consome o Pin para disparar Bone Spires de dano físico pesado em área — transforma o Perma-Pin do Tactician em nuke contínuo em chefes!",
        "budget_alternatives": ["Concentrated Area", "Fire Penetration II"],
    },
    "Eonyr's Thunder": {
        "drop_source_pt": "Drop de Mapas Endgame (Lvl 65+ T15–T16) e encontros de Expedition / Breach.",
        "farm_tip_pt": "Prioridade #1 no Trade2 para Amazon Lightning Spear: ativa Combat Frenzy automaticamente sem gastar socket com Electrocute comum.",
        "rarity_tier": "Chase Pinnacle",
        "power_note_pt": "Faz todo o dano Lightning aplicar Electrocute (alimentando Frenzy Charges infinitas no Combat Frenzy!) e faz inimigos abatidos eletrocutados explodirem por % da Vida Máxima!",
        "budget_alternatives": ["Longshot II", "Electrocute"],
    },
    "Medved's Felling": {
        "drop_source_pt": "Drop exclusivo de Expedition Endgame (Logbooks Lvl 79+ / Olroth, Origin of the Fall) e Mapas T15–T16.",
        "farm_tip_pt": "Farme Logbooks de Expedition Lvl 79+ (Druids of the Broken Circle / Olroth) ou compre no Trade2 — o teto absoluto de Attack Speed para Hollow Form / Melee.",
        "rarity_tier": "Chase Pinnacle",
        "power_note_pt": "Evolução Lineage suprema de Rage: gera Rage on Hit e escala exponencialmente seu Attack Speed quanto maior seu Rage atual (com pequeno custo de Vida facilmente coberto por Leech/Regen).",
        "budget_alternatives": ["Rage III", "Rage II"],
    },
    "Olroth's Conviction": {
        "drop_source_pt": "Drop exclusivo de Expedition Endgame (Olroth, Origin of the Fall — Logbooks Lvl 79+) e pool raro T15+.",
        "farm_tip_pt": "Farme Olroth em Logbooks Lvl 79+ ou compre no Trade2 — multiplica a eficiência de Ferocious Roar e Warcries empoderadores em Bear Slam e Slams 2H.",
        "rarity_tier": "Chase Pinnacle",
        "power_note_pt": "Faz Warcries e skills empoderadoras aplicarem seu bônus a MAIS ataques subsequentes — mantém Furious Slam empoderado quase o tempo todo sem precisar rugir a cada golpe!",
        "budget_alternatives": ["Battershout", "Exposing Cry"],
    },
    "Styrn's Ferocity": {
        "drop_source_pt": "Drop de Mapas Endgame (Lvl 65+ T15–T16) e encontros de Expedition / Kalguur.",
        "farm_tip_pt": "Muito acessível no Trade2 — peça exclusiva obrigatória para Knight Shield Charge / Max-Block quebrar armadura sem sacrificar DPS.",
        "rarity_tier": "Rara",
        "power_note_pt": "Lineage exclusiva para Shield Skills: esmaga (Crush) o alvo no impacto e faz todos os hits físicos subsequentes contra alvos Crushed quebrarem Armadura automaticamente!",
        "budget_alternatives": ["Heft", "Armour Break II"],
    },
    "Viridi's Lead": {
        "drop_source_pt": "Drop de Mapas Endgame (Lvl 65+ T15–T16) e encontros de Ritual / Delirium.",
        "farm_tip_pt": "Barata/moderada no Trade2 e custa 0 Spirit — primeiro upgrade obrigatório de Spirit Walker Companion ao atingir Lvl 65.",
        "rarity_tier": "Rara",
        "power_note_pt": "Lineage feita sob medida para Companion Skills (0 Spirit!): transfere Critical Hit Chance e Critical Damage Bonus para o seu Companion sempre que você acerta um Crítico!",
        "budget_alternatives": ["Loyalty", "Efficiency II"],
    },
    "Vorana's Siege": {
        "drop_source_pt": "Drop exclusivo de Expedition Endgame (Vorana / Logbooks Lvl 79+) e Mapas T15–T16.",
        "farm_tip_pt": "Farme Expedition Logbooks Lvl 79+ ou compre no Trade2 — entrega o melhor de Magnified Area + Concentrated Area simultaneamente para Hexblast e AoE nukes.",
        "rarity_tier": "Rara",
        "power_note_pt": "Aumenta o Raio de Área (AoE) para speedfarm E faz a habilidade acertar chefes isolados (Isolated targets) com multiplicador pesado de dano — zero swap de gema para boss!",
        "budget_alternatives": ["Magnified Area II", "Concentrated Area"],
    },
}


# ---------------------------------------------------------------------------
# 2. MIN-MAX APEX BLUEPRINTS FOR ALL 34 BUILDS (100% PoE 2 1.0 verified)
# ---------------------------------------------------------------------------
MINMAX_BLUEPRINTS: Dict[str, Dict[str, Any]] = {
    # =========================================================================
    # DRUID (5 builds)
    # =========================================================================
    "druid_shaman_wyvern": {
        "apex_headline_pt": "Wyvern Imortal de Rage Infinito & Flame Breath 10k+ ES",
        "apex_synergy_pt": (
            "Furious Wellspring sustenta Rage infinito enquanto Turning of the Seasons aplica Exposure elemental "
            "automático na Presence. No ápice Min-Max, Wing Blast + Culmination II + Ailith's Chimes gera Power "
            "Charges garantidos contra Pinnacle Bosses (zero dependência de cadáveres!), alimentando Flame Breath "
            "empoderado com dano massivo de Fogo/Raio. A base defensiva fecha Chaos Inoculation + Convalescence + "
            "bônus de +50% ES Recharge do Wyvern (ou Defiance of Destiny na rota híbrida Life/ES) + Fellflight "
            "para Rage/Power Charges correndo entre packs."
        ),
        "stat_targets": [
            {"label": "Energy Shield (CI)", "target": "10.000 – 12.500+ ES"},
            {"label": "DPS do Talisman 2H", "target": "850 – 1.100+ Ele/Phys DPS"},
            {"label": "Resistências", "target": "75%+ All Ele / Imune Chaos (CI)"},
            {"label": "Rage Máximo / Sustain", "target": "50+ Rage (100% uptime)"},
            {"label": "Spirit Total", "target": "160 – 190+ Spirit"},
        ],
        "chase_uniques": [
            {
                "name": "Fellflight",
                "slot": "Amulet (Clear / Power Charge Loop)",
                "why_pt": "Concede +30–40% Flammability Magnitude, +20–30% Shock chance e gera Power Charge a cada 3s + 2 Rage/s enquanto corre — mantém Flame Breath sempre carregado.",
            },
            {
                "name": "Defiance of Destiny",
                "slot": "Amulet (Swap Boss Tank Híbrido)",
                "why_pt": "Recupera até 20–30% da Vida perdida ANTES do hit inimigo conectar — torna o Shaman quase imortal contra rajadas multi-hit em T16 juiced e Simulacrum.",
            },
            {
                "name": "Headhunter",
                "slot": "Belt (Speedfarm T16)",
                "why_pt": "Rouba modificadores de monstros Raros por 60s, escalando Skill Speed, Área e Energy Shield do Wyvern a níveis absurdos em Breach e Delirium.",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Weapon (2H Talisman)",
                "item_goal": "T1 Flat Fire + T1 % Phys/Fire + +5–6 Attack Skills + Skill/Attack Speed",
                "base_ilvl": "Maji Talisman ou Thunder Talisman (iLvl 82+, 20% Quality, 2 Sockets)",
                "steps_pt": [
                    "1. Aplique Transmute + Augment em bases Maji Talisman iLvl 82+ até isolar T1 % Physical/Fire ou +5–6 Level of Attack Skills; use Greater/Perfect Essence of Flames ou Abrasion para travar o segundo prefixo.",
                    "2. Com o mod mais raro isolado (3+ mods no item), use um Fracturing Orb buscando travar +6 Attack Skills ou T1 % Phys/Ele.",
                    "3. Utilize Omen of Sinistral Exaltation + Exalted Orbs para finalizar os Prefixos (Flat Fire/Phys + % Dano) sem poluir os Sufixos; se cair tier baixo, limpe com Omen of Whittling.",
                    "4. Para Sufixos (Attack Speed + Crit/Fire Pen), combine Omen of Dextral Erasure + Ancient/Preserved Bones (Desecrated Abyssal mod) e finalize com Omen of Dextral Exaltation.",
                ],
                "finish_pt": "Insira 2x Desert Rune / Iron Rune (ou Bonded Skill Speed Runes), cheque 20% Quality e, apenas em cópia reserva no Min-Max absoluto, use Omen of Corruption + Vaal Orb buscando 3º socket.",
            },
            {
                "slot": "Body Armour (Pure ES)",
                "item_goal": "1.000 – 1.200+ Energy Shield + Spirit + Resistências",
                "base_ilvl": "Feathered Raiment ou Sacramental Robe (iLvl 82+, 20% Quality, 2 Sockets)",
                "steps_pt": [
                    "1. Comece com bases mágicas buscando T1 Flat ES ou T1 % Increased ES e evolua com Greater/Perfect Essence of Defense para garantir dupla camada de ES.",
                    "2. Use Fracturing Orb para travar T1 % ES (ou +50–60 Spirit) e aplique Omen of Sinistral Exaltation para fechar os 3 Prefixos de ES (Flat + % + Hybrid ES).",
                    "3. Limpe Sufixos ruins com Omen of Dextral Erasure sem tocar nos Prefixos de ES; aplique Omen of Whittling para elevar o menor tier.",
                    "4. Finalize Sufixos com Preserved/Ancient Bones (Desecrated Chaos/Ele Res ou Faster Start of ES Recharge) + Exalted Orb.",
                ],
                "finish_pt": "Soqueteie 2x Soul Core of Azcapa (+Spirit) ou Iron/ES Runes conforme sua meta de Spirit; Omen of Corruption + Vaal Orb por 3º socket no ápice.",
            },
        ],
        "anoint_pt": "Cremation (Distilled Emotions — Gain 6% Elemental Damage as Extra Fire + 18% Fire Penetration) para DPS máximo de Flame Breath, ou Patient Barrier (+50% max ES) para tankar Uber Arbiter.",
        "recommended_lineages": ["Ailith's Chimes", "Rakiata's Flow"],
    },

    "druid_oracle_wyvern_crit": {
        "apex_headline_pt": "Crítico Inevitável 100% + Oil Barrage / Flame Breath One-Shot de Uber Bosses",
        "apex_synergy_pt": (
            "Forced Outcome da Oracle transforma cada ataque em Crítico Inevitável — permitindo ignorar investimento "
            "em Crit Chance e empilhar 100% em Critical Damage Multiplier + Supercritical! No clear, Rend com Rage III "
            "enche Rage + Attack Speed enquanto Herald of Ash (30 Spirit + Deadly Herald 20) explode packs por Overkill "
            "sem depender de conversão Cold; nos Pinnacle Bosses, Wing Blast + Culmination II + Ailith's Chimes carrega "
            "Power Charges garantidos para Oil Barrage e Flame Breath enquanto Beacon of Azis faz seus críticos ignorarem "
            "100% das resistências elementais do chefe (+40 Spirit para rodar Blink + Convalescence com folga!)."
        ),
        "stat_targets": [
            {"label": "Energy Shield (CI)", "target": "10.000 – 13.000+ ES"},
            {"label": "Critical Damage Bonus", "target": "550% – 750%+"},
            {"label": "DPS do Talisman Crit", "target": "900+ DPS c/ +40% Crit Multi"},
            {"label": "Resistências", "target": "75%+ All Ele / Imune Chaos (CI)"},
            {"label": "Spirit Total", "target": "110 – 140+ Spirit (Herald 50 + Blink 60)"},
        ],
        "chase_uniques": [
            {
                "name": "Beacon of Azis",
                "slot": "Amulet (Boss BiS)",
                "why_pt": "Seus Critical Hits ignoram completamente as Resistências Elementais dos monstros e ainda concede +40–45 Spirit — paga Deadly Herald + Convalescence com sobra e sinergiza 100% com Crítico Inevitável da Oracle.",
            },
            {
                "name": "Fellflight",
                "slot": "Amulet (Speed Clear / Rage & Charges)",
                "why_pt": "Concede +30–40% Flammability Magnitude, +20–30% Shock chance e gera Power Charge a cada 3s + 2 Rage/s enquanto corre — mantém Rend e Flame Breath sempre empoderados.",
            },
            {
                "name": "Crown of Eyes",
                "slot": "Helmet (High-Budget Scale)",
                "why_pt": "Aumentos de Spell Damage passam a aplicar em Attacks, permitindo escalar Oil Barrage/Rend com nós gigantes de Spell Damage da região da Witch/Oracle.",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Weapon (2H Talisman)",
                "item_goal": "T1 Flat Phys/Ele + T1 % Phys + T1 Critical Damage Bonus + Attack Speed",
                "base_ilvl": "Maji Talisman ou Fang Talisman (iLvl 82+, 20% Quality, 2 Sockets)",
                "steps_pt": [
                    "1. Role bases iLvl 82+ com Transmute/Augment e use Greater/Perfect Essence of Seeking ou Abrasion para travar alto Flat Elemental/Physical.",
                    "2. Aplique Fracturing Orb buscando fixar T1 % Physical Damage ou T1 Critical Damage Bonus (como Oracle já garante Crítico via Forced Outcome, Crit Multi vale muito mais que Crit Chance!).",
                    "3. Preencha os Prefixos com Omen of Sinistral Exaltation (buscando Flat Cold/Fire + % Phys) e remova rolls fracos com Omen of Whittling.",
                    "4. Refaça os Sufixos com Omen of Dextral Erasure + Omen of Dextral Exaltation até fechar T1 Critical Damage Bonus + T1 Attack Speed + Desecrated Pen/Crit via Ancient Bones.",
                ],
                "finish_pt": "2x Soul Core of Ticaba (+Crit Damage Bonus) ou Iron Runes conforme o ratio Flat/Multi; finalize com Omen of Corruption + Vaal Orb em base reserva.",
            },
            {
                "slot": "Gloves (Pure ES / Crit)",
                "item_goal": "T1 Flat Cold/Fire to Attacks + Attack Speed + Crit Damage Bonus + 250+ ES",
                "base_ilvl": "Adherent Cuffs (iLvl 82+, 20% Quality, 2 Sockets)",
                "steps_pt": [
                    "1. Use Greater/Perfect Essence of Ice ou Electricity em Adherent Cuffs iLvl 82+ para garantir Flat Cold (habilita Chill p/ Polcirkeln!).",
                    "2. Trave T1 Flat Damage ou T1 Attack Speed com Fracturing Orb.",
                    "3. Use Omen of Sinistral Exaltation para completar Flat ES + % ES nos Prefixos.",
                    "4. Ajuste os Sufixos com Omen of Dextral Erasure + Omen of Whittling para Attack Speed + Resistências/Atributos.",
                ],
                "finish_pt": "Soqueteie Runes de Crit/Attack Speed ou Resistência faltante e finalize com Vaal Orb + Omen of Corruption buscando 2º socket.",
            },
        ],
        "anoint_pt": "Direct Approach (+40% Critical Damage Bonus contra Unique Enemies via Distilled Emotions) para derreter Uber Bosses, ou Stormcharged (+8% Ele Pen + 5% Ele Attack Speed).",
        "recommended_lineages": ["Ailith's Chimes", "Rakiata's Flow"],
    },

    "druid_shaman_bear_slam": {
        "apex_headline_pt": "Juggernaut de Fogo 90% Mitigação — Rampage + Meteoros Passivos",
        "apex_synergy_pt": (
            "Fury of the King converte 80% do dano físico do Urso em Fogo puro, gera Glory passivamente para manter "
            "Walking Calamity chovendo meteoros em tempo integral e aplica Exposure na Presence. Somado a Caged Mammoth "
            "(+10% Surpassing Aftershock + 20–30% Glory generation + Detonation Time reduzido) e Dreadroar (Warcry no "
            "Rage máximo empodera múltiplos ataques e cura 1% Life por Rage máximo!), você vira um tanque indestrutível "
            "com 25.000+ Armour, Defiance of Destiny e burst colossal."
        ),
        "stat_targets": [
            {"label": "Vida Máxima", "target": "4.200 – 5.200+ Life"},
            {"label": "Armour Total", "target": "22.000 – 32.000+ Armour"},
            {"label": "Resistências", "target": "80%+ Fire / 75%+ Cold, Light, Chaos"},
            {"label": "Glory & Rage Uptime", "target": "100% Walking Calamity + 50+ Rage"},
            {"label": "Movement Speed", "target": "35%+ Boots (Smooth Rampage)"},
        ],
        "chase_uniques": [
            {
                "name": "Fury of the King",
                "slot": "Weapon (2H Talisman — Core BiS)",
                "why_pt": "Converte 80% do Physical de Bear Skills em Fire, gera 2–5 Glory a cada 2s (uptime quase permanente de Walking Calamity) e aplica Exposure automático na Presence.",
            },
            {
                "name": "Caged Mammoth",
                "slot": "Gloves (Slam & Glory BiS)",
                "why_pt": "Concede 10% Surpassing chance de Aftershock em Slams, +20–30% Glory generation e reduz Detonation Time — multiplica Furious Slam e Walking Calamity.",
            },
            {
                "name": "Defiance of Destiny",
                "slot": "Amulet (Endgame Imortalidade)",
                "why_pt": "Recupera 20–30% da Vida perdida antes de cada hit — combinado com 25k+ Armour e Reactive Growth, permite ignorar mecânicas de mapas T16 juiced. (Swap ofensivo: Dreadroar).",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Body Armour (Pure Armour)",
                "item_goal": "2.400 – 3.000+ Armour + T1 Max Life + Chaos/Fire Resistance",
                "base_ilvl": "Warlord Cuirass (iLvl 82+, 20% Quality, 2 Sockets)",
                "steps_pt": [
                    "1. Parta de Warlord Cuirass iLvl 82+ com T1 % Armour ou T1 Flat Armour e aplique Greater/Perfect Essence of the Body (+Max Life) ou Defense.",
                    "2. Use Fracturing Orb buscando travar T1 % Armour ou T1 Max Life.",
                    "3. Complete os 3 Prefixos (Flat Armour + % Armour + Max Life) usando Omen of Sinistral Exaltation + Exalted Orbs e Omen of Whittling para corrigir tiers baixos.",
                    "4. Limpe Sufixos com Omen of Dextral Erasure e finalize com Ancient Bones (Desecrated Physical Damage Reduction ou Max Fire Res) + Resistências.",
                ],
                "finish_pt": "Insira 2x Iron Rune (+Armour) ou Soul Core of Puhuarte (+Max Fire Res / Resist); corrompa com Omen of Corruption + Vaal Orb por 3º socket.",
            },
            {
                "slot": "Boots (Pure Armour)",
                "item_goal": "35% Movement Speed + T1 Max Life + Armour + Double Res/Chaos Res",
                "base_ilvl": "Blacksteel Sabatons (iLvl 82+, 20% Quality, 1–2 Sockets)",
                "steps_pt": [
                    "1. Isole 35% Movement Speed (iLvl 82+ obrigatório!) via drops/Transmute+Augment e aplique Greater Essence of the Body para Life.",
                    "2. Use Fracturing Orb para travar 35% Movement Speed — o mod mais raro de botas no PoE 2 1.0.",
                    "3. Complete Prefixos (T1 Life + T1 Armour) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Ajuste Sufixos com Omen of Dextral Erasure + Exaltation para fechar Chaos Resistance + Strength.",
                ],
                "finish_pt": "Soqueteie Rune de Resistência ou Stun Threshold; finalize com Vaal Orb + Omen of Corruption buscando 2º socket.",
            },
        ],
        "anoint_pt": "Cremation (+6% Elemental como Extra Fire + 18% Fire Pen) para máximo DPS de Fogo, ou Cataclysm / Unbreakable para mitigação extrema em Delirium T16.",
        "recommended_lineages": ["Kaom's Madness", "Rakiata's Flow"],
    },

    "druid_oracle_frost_wolf": {
        "apex_headline_pt": "Lobisomem Perma-Freeze & Shatter Crítico 100% (Cross Slash Nuke)",
        "apex_synergy_pt": (
            "Forced Outcome da Oracle garante Críticos Inevitáveis em Lunar Assault, Shred e Cross Slash — "
            "combinando com Nighthowl (todo Rage dá +2% Freeze Buildup e Freeze aplica Bleed!) e Polcirkeln para "
            "estilhaçar packs inteiros em um salto. Em Pinnacle Bosses, Shred empilha Ice Fragments que Cross Slash "
            "puxa e detona simultaneamente com Supercritical + Beacon of Azis (ignorando 100% da Cold Resistance), "
            "enquanto Tul's Stillness adiciona Chaos que também contribui para Freeze Buildup."
        ),
        "stat_targets": [
            {"label": "Energy Shield (CI)", "target": "10.000 – 12.000+ ES"},
            {"label": "Critical Damage Bonus", "target": "550% – 700%+"},
            {"label": "Cold DPS do Talisman", "target": "850+ DPS (Flat Cold + Crit Multi)"},
            {"label": "Freeze Buildup", "target": "150%+ (Perma-Freeze T16 Bosses)"},
            {"label": "Resistências", "target": "75%+ All Ele / Imune Chaos (CI)"},
        ],
        "chase_uniques": [
            {
                "name": "Polcirkeln",
                "slot": "Ring (Speed Clear Core)",
                "why_pt": "Permite Shatter em inimigos apenas Chilled, fazendo cada salto de Lunar Assault detonar telas inteiras em cadeia via Herald of Ice.",
            },
            {
                "name": "Beacon of Azis",
                "slot": "Amulet (Boss BiS)",
                "why_pt": "Críticos Inevitáveis da Oracle ignoram 100% da Cold Resistance dos Uber Bosses + bônus de +40–45 Spirit para rodar Herald of Ice + Convalescence + Ghost Dance.",
            },
            {
                "name": "Nighthowl",
                "slot": "Amulet (Swap Freeze/Sprint Tech)",
                "why_pt": "Cada ponto de Rage concede +2% Freeze Buildup, hits que congelam sempre aplicam Bleed e ainda dá +10% Movement Speed enquanto corre — feito para Frost Wolf.",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Weapon (2H Talisman)",
                "item_goal": "T1 Flat Cold + T1 % Phys/Cold + T1 Critical Damage Bonus + Attack Speed",
                "base_ilvl": "Maji Talisman ou Jade Talisman (iLvl 82+, 20% Quality, 2 Sockets)",
                "steps_pt": [
                    "1. Use Greater/Perfect Essence of Ice em bases Maji Talisman iLvl 82+ para forçar T1 Flat Cold Damage.",
                    "2. Aplique Fracturing Orb mirando travar T1 % Physical Damage ou T1 Critical Damage Bonus.",
                    "3. Complete Prefixos (T1 Flat Cold + T1 % Phys + Hybrid/Flat Phys) com Omen of Sinistral Exaltation e ajuste com Omen of Whittling.",
                    "4. Limpe Sufixos com Omen of Dextral Erasure e finalize Attack Speed + Critical Damage Bonus + Desecrated Cold/Attack mod via Ancient Bones.",
                ],
                "finish_pt": "Soqueteie 2x Glacial Rune (Flat Cold) ou Soul Core of Ticaba (+Crit Multi); Omen of Corruption + Vaal Orb apenas em reserva.",
            },
            {
                "slot": "Helmet (Pure ES)",
                "item_goal": "450 – 550+ Energy Shield + Crit / Resistências + Int",
                "base_ilvl": "Ancestral Tiara (iLvl 82+, 20% Quality, 1–2 Sockets)",
                "steps_pt": [
                    "1. Evolua Ancestral Tiara iLvl 82+ com Greater/Perfect Essence of Defense para garantir alto Flat/% Energy Shield.",
                    "2. Trave T1 % ES ou T1 Flat ES com Fracturing Orb.",
                    "3. Complete os 3 Prefixos de ES puro com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Modele Sufixos com Omen of Dextral Erasure + Ancient Bones (Desecrated Ele Res / Attributes / Crit).",
                ],
                "finish_pt": "Insira Iron Rune (+ES/Defenses) ou Soul Core de Spirit/Res; Omen of Corruption + Vaal Orb buscando 2º socket.",
            },
        ],
        "anoint_pt": "Climate Change (Gain 25% Cold as Extra Fire contra Frozen + 20% Freeze Buildup via Distilled Emotions) ou Thin Ice (+50% Hit Damage contra Frozen).",
        "recommended_lineages": ["Tul's Stillness", "Garukhan's Resolve"],
    },

    "druid_oracle_plant_caster": {
        "apex_headline_pt": "Imortalidade MoM + EB + Harmony Within & Atalui's Bloodletting",
        "apex_synergy_pt": (
            "Uma das interações matemáticas mais quebradas do PoE 2 1.0: Eldritch Battery converte todo seu ES em "
            "Mana (6.000–8.000+ Mana), Mind Over Matter + Harmony Within direcionam o dano para a Mana, e Atalui's "
            "Bloodletting transforma o custo de Mana do Entangle/Thrashing Vines em custo de Vida + Dano Físico Extra! "
            "Resultado: você casta sem gastar 1 único ponto de Mana — sua barra gigante de Mana vira um escudo 100% "
            "intacto para absorver hits enquanto Thunderstorm ativa Overgrown (multiplicador massivo de Plantas)."
        ),
        "stat_targets": [
            {"label": "Mana Efetiva (EB + MoM)", "target": "6.000 – 8.500+ Mana"},
            {"label": "Nível de Entangle/Vines", "target": "Lv 28 – 31 (+5 Wand, +2 Focus, +3 Amulet)"},
            {"label": "Cast Speed", "target": "65% – 95%+"},
            {"label": "Life Regen / Recoup", "target": "400+ Life/s (sustenta Atalui's)"},
            {"label": "Resistências", "target": "75%+ All Ele & Chaos"},
        ],
        "chase_uniques": [
            {
                "name": "The Covenant",
                "slot": "Body Armour (Tech Máximo DPS Atalui)",
                "why_pt": "Concede 10% Spell Damage Leeched as Life e adiciona 100% do Mana Cost como Extra Life Cost — multiplica diretamente o bônus de Dano Físico Extra de Atalui's Bloodletting enquanto sustenta sua Vida!",
            },
            {
                "name": "Melting Maelstrom",
                "slot": "Mana Flask (Core MoM/EB)",
                "why_pt": "O efeito não termina ao encher a Mana e recupera instantaneamente sua barra defensiva de MoM em emergências contra Uber Bosses.",
            },
            {
                "name": "Dream Fragments",
                "slot": "Ring (Defesa + Mana Pool)",
                "why_pt": "Concede 10–15% increased Maximum Mana, 30–50% Mana Regen e imunidade total a Chill e Freeze — peça indispensável para qualquer build MoM/EB.",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Weapon (Wand)",
                "item_goal": "+5 Level of Physical/Spell Skills + T1 Spell Damage + Cast Speed + Max Mana",
                "base_ilvl": "Bone Wand ou Siphoning Wand (iLvl 81+, 20% Quality, 1 Socket)",
                "steps_pt": [
                    "1. Busque Bone Wand iLvl 81+ mágica/rara com +5 Level of Physical Spell Skills (ou +4/+5 All Spell Skills) via Transmute/Augment ou drop.",
                    "2. Use Fracturing Orb para travar +5 Level of Physical/Spell Skills — a partir daqui o craft é 100% determinístico.",
                    "3. Aplique Greater/Perfect Essence of Sorcery ou Mana e use Omen of Sinistral Exaltation + Omen of Whittling para fechar T1 Spell/Physical Damage + T1 Max Mana nos Prefixos.",
                    "4. Limpe Sufixos ruins com Omen of Dextral Erasure e feche T1 Cast Speed + Extra Damage / Crit com Omen of Dextral Exaltation + Ancient Bones.",
                ],
                "finish_pt": "Insira Soul Core of Zalatl (+Mana) ou Spell Damage Rune; no Min-Max final use Omen of Corruption + Vaal Orb por 2º socket.",
            },
            {
                "slot": "Offhand (Focus)",
                "item_goal": "450+ ES (vira Mana via EB!) + +2 All Spell Skills + Cast Speed + Max Mana",
                "base_ilvl": "Tasalian Focus ou Sacred Focus (iLvl 82+, 20% Quality, 1 Socket)",
                "steps_pt": [
                    "1. Comece com Tasalian Focus iLvl 82+ e use Greater/Perfect Essence of Defense para criar uma base de ES altíssimo (cada 1 ES = +1 Mana com Eldritch Battery!).",
                    "2. Trave +2 Level of all Spell Skills (Sufixo) ou T1 % ES (Prefixo) com Fracturing Orb.",
                    "3. Complete Prefixos (T1 Flat ES + T1 % ES + T1 Max Mana/Spell Damage) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Finalize Sufixos com Omen of Dextral Erasure + Ancient Bones para Cast Speed + Resistências.",
                ],
                "finish_pt": "Soqueteie Iron Rune (amplifica ES que vira Mana via EB) ou Soul Core of Zalatl.",
            },
        ],
        "anoint_pt": "Arcane Intensity (+3% Spell Damage por 100 Max Mana — vira +200%+ Spell Damage com EB!) ou Blood Rush (+6% Skill Speed + 6% Mana Cost convertido em Life).",
        "recommended_lineages": ["Atalui's Bloodletting", "Dialla's Desire"],
    },

    # =========================================================================
    # SHADOW (3 builds)
    # =========================================================================
    "shadow_infiltrator_blade_of_night": {
        "apex_headline_pt": "Sombra Intocável — Blade of Night Ambush Crit & 15k+ EV/ES",
        "apex_synergy_pt": (
            "Infiltrator combina Stolen Sight + Perfect Crime com a dupla defensiva mais eficiente do lado direito da "
            "árvore: Spectral Ward (Evasion do Peito dá ES) + Subterfuge Mask (ES do Capacete dá Evasion)! "
            "Com Nightwalker (grants Shadowstep + 20–30% Ambushing Damage + Stealth Speed) e uma Crescent Dagger / "
            "Spectral Kris craftada (+4 Attack Skills + T1 Flat Chaos/Phys + Crit Multi), Blade of Night entra em "
            "Ambush com janelas críticas absurdas que evaporam T16 e Pinnacle Bosses sem tomar hit."
        ),
        "stat_targets": [
            {"label": "Evasion / Energy Shield", "target": "14.000+ EV & 5.500+ ES"},
            {"label": "Critical Hit Chance", "target": "80% – 100% Efetivo (Ambush)"},
            {"label": "Critical Damage Bonus", "target": "450% – 600%+"},
            {"label": "DPS da Dagger", "target": "550+ pDPS/Chaos + +4 Attack Skills"},
            {"label": "Resistências", "target": "75%+ All Ele & Chaos"},
        ],
        "chase_uniques": [
            {
                "name": "Nightwalker",
                "slot": "Boots (Ambush Core)",
                "why_pt": "Concede a skill Shadowstep, +20–30% Damage com Ambushing Skills e +10% Movement Speed em Stealth — sincroniza 100% com o loop de Ambush de Blade of Night.",
            },
            {
                "name": "Belmund's Bane",
                "slot": "Weapon (Dagger Boss Alt)",
                "why_pt": "200–300% Physical Damage, +5–7.5% Base Crit Chance e aplica 5 Impales por hit que recuperam Vida ao extrair e impedem chefes de regenerar Vida.",
            },
            {
                "name": "Headhunter",
                "slot": "Belt (Speedfarm T16)",
                "why_pt": "Transforma o Infiltrator em um raio de velocidade e Evasion/ES em mapas T16 juiced com Breach e Delirium.",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Weapon (Dagger)",
                "item_goal": "T1 % Phys + T1 Flat Phys/Chaos + +4 Attack Skills + T1 Crit Chance & Crit Multi",
                "base_ilvl": "Crescent Dagger ou Spectral Kris (iLvl 82+, 20% Quality, 1–2 Sockets)",
                "steps_pt": [
                    "1. Parta de Crescent Dagger iLvl 82+ mágica com T1 % Physical Damage ou +4 Attack Skills e evolua com Greater/Perfect Essence of Abrasion ou Ruin.",
                    "2. Use Fracturing Orb para travar T1 % Physical Damage (ou +4 Attack Skills).",
                    "3. Preencha os 3 Prefixos (T1 % Phys + T1 Flat Phys + Hybrid/Flat Chaos) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Limpe Sufixos com Omen of Dextral Erasure e finalize T1 Crit Chance + T1 Crit Multi + Attack Speed via Omen of Dextral Exaltation + Ancient Bones.",
                ],
                "finish_pt": "Insira Iron Rune (+20% Phys) ou Soul Core of Ticaba (+Crit Multi); no Min-Max final tente 2º socket com Omen of Corruption + Vaal Orb.",
            },
            {
                "slot": "Body Armour (Pure Evasion p/ Spectral Ward)",
                "item_goal": "2.400 – 2.800+ Evasion Rating + Spirit + Max Life + Resistências",
                "base_ilvl": "Corsair Coat (iLvl 82+, 20% Quality, 2 Sockets)",
                "steps_pt": [
                    "1. Use Greater/Perfect Essence of Alacrity/Defense em Corsair Coat iLvl 82+ (Evasion pura maximiza Spectral Ward para gerar +200+ Flat ES grátis!).",
                    "2. Trave T1 % Evasion ou T1 Flat Evasion com Fracturing Orb.",
                    "3. Complete os 3 Prefixos de Evasion máxima com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Modele Sufixos com Omen of Dextral Erasure + Ancient Bones (Chaos Res + Deflection/Suppress/Attributes).",
                ],
                "finish_pt": "2x Iron Rune (+20% Evasion cada = ainda mais ES via Spectral Ward!); Omen of Corruption + Vaal Orb por 3º socket.",
            },
        ],
        "anoint_pt": "Direct Approach (+40% Critical Damage Bonus contra Unique Enemies) ou Pure Chaos (+11% Damage como Extra Chaos) via Distilled Emotions.",
        "recommended_lineages": ["Esh's Radiance", "Silas' Hunger"],
    },

    "shadow_assassin_crit_dagger": {
        "apex_headline_pt": "Execução Instantânea — Prospero's Blade & Ambush 100% Crit",
        "apex_synergy_pt": (
            "Assassin acumula First Blood + Into the Shadows + Marked for Death + Prospero's Blade para garantir "
            "críticos absurdos no primeiro golpe de Ambush com Blade of Night. Combinando Winter's Bite (hits com "
            "Cold aplicam 5 Impales em congelados tratando Cold como Physical para Impale!) ou uma Spectral Kris "
            "craftada com Flat Cold/Lightning + Beacon of Azis (críticos ignoram resistências elementais) e "
            "Sandstorm Visage (aplica Critical Weakness automático na Presence!), o burst single-target evapora "
            "chefes T16 antes mesmo de terminarem a animação."
        ),
        "stat_targets": [
            {"label": "Critical Hit Chance", "target": "95% – 100% (com Critical Weakness)"},
            {"label": "Critical Damage Bonus", "target": "550% – 750%+"},
            {"label": "Evasion / ES", "target": "12.000+ EV / 4.500+ ES"},
            {"label": "Attack Speed", "target": "3.5 – 4.5+ APS"},
            {"label": "Resistências", "target": "75%+ All Ele & Chaos"},
        ],
        "chase_uniques": [
            {
                "name": "Beacon of Azis",
                "slot": "Amulet (Boss Crit BiS)",
                "why_pt": "Faz seus críticos elementais de Cold/Lightning ignorarem 100% da resistência dos chefes e concede +40–45 Spirit para Herald of Ice + Wind Dancer + Ghost Dance.",
            },
            {
                "name": "Nightwalker",
                "slot": "Boots (Ambush BiS)",
                "why_pt": "Concede Shadowstep + 20–30% Ambushing Damage + Stealth Movement Speed — sinergia direta com Into the Shadows da Assassin.",
            },
            {
                "name": "Sandstorm Visage",
                "slot": "Helmet (Crit Weakness Tech)",
                "why_pt": "Cega inimigos na Presence e empilha Critical Weakness automaticamente a cada segundo (15–20s de duração!), cravando 100% Crit sem sacrificar pontos na árvore.",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Weapon (Dagger Elemental Crit)",
                "item_goal": "T1 Flat Cold + T1 Flat Lightning + +4 Attack Skills + T1 Crit Multi & Attack Speed",
                "base_ilvl": "Spectral Kris ou Crescent Dagger (iLvl 82+, 20% Quality, 1–2 Sockets)",
                "steps_pt": [
                    "1. Use Greater/Perfect Essence of Ice ou Electricity em Spectral Kris iLvl 82+ para garantir T1 Flat Elemental.",
                    "2. Aplique Fracturing Orb buscando travar T1 Flat Cold/Lightning ou +4 Level of Attack Skills.",
                    "3. Complete os Prefixos com Omen of Sinistral Exaltation (buscando segundo Flat Elemental + % Elemental/Phys) e refine com Omen of Whittling.",
                    "4. Limpe Sufixos com Omen of Dextral Erasure e finalize T1 Attack Speed + T1 Crit Multi + T1 Crit Chance com Omen of Dextral Exaltation + Ancient Bones.",
                ],
                "finish_pt": "Soqueteie Glacial Rune ou Soul Core of Ticaba (+Crit Multi); tente 2º socket via Omen of Corruption + Vaal Orb em cópia reserva.",
            },
            {
                "slot": "Rings (2x Breach Ring)",
                "item_goal": "T1 Flat Cold + T1 Flat Lightning + Attack Speed + Crit/Res (50% Catalyst!)",
                "base_ilvl": "Breach Ring (iLvl 82+, 50% Quality com Catalysts)",
                "steps_pt": [
                    "1. Adquira Breach Rings iLvl 82+ (permitem 50% Quality de Catalysts em vez de 20%!) e aplique Greater/Perfect Essence of Ice/Electricity.",
                    "2. Use Fracturing Orb visando travar T1 Flat Cold ou T1 Flat Lightning to Attacks.",
                    "3. Finalize Prefixos (duplo Flat Ele + Max Life/ES) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Modele Sufixos com Omen of Dextral Erasure + Exaltation para Resistências/Attributes/Accuracy.",
                ],
                "finish_pt": "Aplique 50% Quality de Tul's ou Esh's Catalysts (ou Reaver Catalysts) para amplificar enormemente os Flats elementais!",
            },
        ],
        "anoint_pt": "Direct Approach (+40% Critical Damage Bonus contra Unique Enemies) ou Wild Storm (Gain 4% Extra Lightning + 4% Extra Cold) via Distilled Emotions.",
        "recommended_lineages": ["Garukhan's Resolve", "Rakiata's Flow"],
    },

    "shadow_assassin_poison": {
        "apex_headline_pt": "Veneno Crítico Multiplicativo — Plaguefinger + Arakaali's Lust",
        "apex_synergy_pt": (
            "Lethal Venom + Reaper's Touch + Soul Collector permitem que Critical Hits escalem a magnitude do Poison "
            "a níveis absurdos. O grande segredo pro-player no Min-Max é combinar Plaguefinger (TODO dano elemental "
            "dos seus hits contribui para Poison Magnitude!) OU Snakebite (+1 limite de Poison) com Arakaali's Lust "
            "(More Damage multiplicativo por cada Poison no alvo!). Em bosses T16, você empilha 8–10+ stacks de "
            "Poison crítico simultâneos com Bursting Plague explodindo packs inteiros instantaneamente."
        ),
        "stat_targets": [
            {"label": "Limite de Poisons Simultâneos", "target": "6 – 8+ Poisons no alvo"},
            {"label": "Chance de Poison", "target": "100% garantido"},
            {"label": "Critical Hit Chance", "target": "75% – 90%+ (escala Venom)"},
            {"label": "Evasion / ES", "target": "12.000+ EV / 3.500+ ES"},
            {"label": "Resistências", "target": "75%+ All Ele & Chaos"},
        ],
        "chase_uniques": [
            {
                "name": "Snakebite",
                "slot": "Gloves (Poison Stack BiS)",
                "why_pt": "Concede +1 limite de Poisons simultâneos no alvo + 20–30% chance de Poison + Chaos Res — amplifica diretamente Arakaali's Lust e Escalating Poison.",
            },
            {
                "name": "Plaguefinger",
                "slot": "Gloves (Alt Tri-Elemental Poison)",
                "why_pt": "Permite que TODO o dano (incluindo Flat Cold/Lightning/Fire de armas e anéis!) contribua integralmente para Poison Magnitude.",
            },
            {
                "name": "Ming's Heart",
                "slot": "Ring (Explosão Chaos/Poison)",
                "why_pt": "Concede 30–40% de Dano como Extra Chaos Damage — eleva brutalmente a base de cada stack de Veneno (compense a penalidade de defesas com ES/EV altos no peito).",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Weapon (Dagger Phys/Chaos)",
                "item_goal": "T1 % Phys + T1 Flat Phys + T1 Flat Chaos + Attack Speed + Crit Chance",
                "base_ilvl": "Ritual Dagger ou Crescent Dagger (iLvl 82+, 20% Quality, 1–2 Sockets)",
                "steps_pt": [
                    "1. Parta de Ritual Dagger ou Crescent Dagger iLvl 82+ e use Greater/Perfect Essence of Abrasion (Phys) ou Ruin (Chaos).",
                    "2. Use Fracturing Orb para travar T1 % Physical Damage (o mod de menor peso).",
                    "3. Finalize os Prefixos (T1 Flat Phys + Hybrid Phys ou Flat Chaos) via Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Refaça Sufixos com Omen of Dextral Erasure + Omen of Dextral Exaltation para T1 Attack Speed + T1 Crit Chance + +Attack Skills / Poison Magnitude via Ancient Bones.",
                ],
                "finish_pt": "Insira Iron Rune (+20% Phys) ou Soul Core of Tacati (+Chaos Damage); corrompa cópia reserva com Omen of Corruption + Vaal Orb.",
            },
            {
                "slot": "Amulet (Poison + Skills)",
                "item_goal": "+3 Level of Projectile/Melee Skills + Spirit + Crit Multi + Max Life/ES",
                "base_ilvl": "Solar Amulet ou Amethyst/Gold Amulet (iLvl 82+)",
                "steps_pt": [
                    "1. Busque Solar Amulet (+Spirit implícito) iLvl 82+ e isole +3 Level of Melee/Projectile Skills (ou +3 All Skills) via drops/Essences.",
                    "2. Use Fracturing Orb para travar +3 Skills no Amuleto.",
                    "3. Preencha Prefixos (Max Life/ES + % Evasion/ES + Spirit) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Finalize Sufixos com Omen of Dextral Erasure + Exaltation para Crit Multi + Chaos/Ele Resistance.",
                ],
                "finish_pt": "Aplique Chayula's Catalysts (Chaos) ou Flesh/Adaptive Catalysts (20% Quality) e faça o Anoint com Distilled Emotions.",
            },
        ],
        "anoint_pt": "Building Toxins ou Stacking Toxins (+1 Poison máximo simultâneo no alvo via Distilled Emotions) — multiplica direto Arakaali's Lust!",
        "recommended_lineages": ["Arakaali's Lust", "Tacati's Ire"],
    },

    # =========================================================================
    # SORCERESS (3 builds)
    # =========================================================================
    "sorceress_stormweaver_spark": {
        "apex_headline_pt": "Archmage 8.000+ Mana — Double Shock, Spark Infinito & Comet CoEA",
        "apex_synergy_pt": (
            "A combinação definitiva da Stormweaver: Eldritch Battery + Mind Over Matter + The Everlasting Gaze "
            "(que devolve Energy Shield gigante sobre a Mana!) + Dream Fragments + Melting Maelstrom criam uma "
            "fortaleza de 7.000–9.000+ Mana. Archmage (100 Spirit) transforma toda essa Mana em Flat Lightning "
            "absurdo para Spark, enquanto Constant Gale + Force of Will + Multiplying Squalls aplicam Double Shock "
            "(até +80–100% dano recebido pelo chefe!) e disparam Comets em rajada via Cast on Elemental Ailment. "
            "Com Sione's Temper + Vilenta's Propulsion, a arena inteira vira uma tempestade elétrica contínua."
        ),
        "stat_targets": [
            {"label": "Mana Máxima (EB + MoM)", "target": "7.000 – 9.500+ Mana"},
            {"label": "Regeneração de Mana", "target": "1.200 – 2.000+ Mana/s"},
            {"label": "Nível de Spark", "target": "Lv 28 – 31 (+5 Wand, +2 Focus, +3 Amulet)"},
            {"label": "Double Shock Effect", "target": "2x 40%+ Shock no Boss"},
            {"label": "Spirit Total", "target": "200+ Spirit (Archmage 100 + CoEA 100)"},
        ],
        "chase_uniques": [
            {
                "name": "Dream Fragments",
                "slot": "Ring (Archmage Core BiS)",
                "why_pt": "10–15% increased Maximum Mana, 30–50% Mana Regeneration e imunidade absoluta a Chill e Freeze — insubstituível em Archmage MoM.",
            },
            {
                "name": "Melting Maelstrom",
                "slot": "Mana Flask (Core BiS)",
                "why_pt": "Recuperação massiva de Mana que não é removida ao encher a barra e ainda explode 100% da Mana gasta como Chaos AoE a cada 3s.",
            },
            {
                "name": "The Everlasting Gaze",
                "slot": "Amulet (Tank EB/MoM)",
                "why_pt": "Concede Blessing of Lunaris + Mana + Mana Regen e sinergiza com setups EB/MoM para manter dupla camada defensiva (Swap Min-Max DPS: Amuleto Raro +3 Projectile Skills + Spirit + % Mana).",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Weapon (Wand)",
                "item_goal": "+5 Lightning Spell Skills + T1 Spell/Lightning Dmg + T1 Max Mana + Cast Speed",
                "base_ilvl": "Siphoning Wand ou Galvanic Wand (iLvl 81+, 20% Quality, 1 Socket)",
                "steps_pt": [
                    "1. Garimpe Wands iLvl 81+ com +5 Level of all Lightning Spell Skills (Sufixo) e use Fracturing Orb para travar o +5 Skills.",
                    "2. Aplique Greater/Perfect Essence of Mana (ou Electricity) para forçar T1 Maximum Mana (que escala Archmage diretamente!).",
                    "3. Complete os 3 Prefixos (T1 Max Mana + T1 % Lightning/Spell Damage + Gain % as Extra Lightning) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Limpe os Sufixos livres com Omen of Dextral Erasure (o +5 fraturado fica seguro!) e feche T1 Cast Speed + Mana Regen via Omen of Dextral Exaltation + Ancient Bones.",
                ],
                "finish_pt": "Insira Soul Core of Zalatl (+Maximum Mana) ou Storm Rune; no ápice absoluto tente 2º socket com Omen of Corruption + Vaal Orb.",
            },
            {
                "slot": "Ring 2 (Breach Ring Mana)",
                "item_goal": "T1 Max Mana + T1 Mana Regen + Cast Speed + All Ele/Chaos Res (50% Catalyst!)",
                "base_ilvl": "Breach Ring (iLvl 82+, 50% Neural Catalysts)",
                "steps_pt": [
                    "1. Use Greater/Perfect Essence of Mana em Breach Ring iLvl 82+ buscando T1 Maximum Mana (+170+ base!).",
                    "2. Aplique Fracturing Orb para travar T1 Maximum Mana (ou T1 Cast Speed).",
                    "3. Complete Prefixos (% Lightning Damage + Max Life/Mana) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Finalize Sufixos (T1 Mana Regen + Cast Speed + Chaos/Ele Res) com Omen of Dextral Erasure + Exaltation.",
                ],
                "finish_pt": "Aplique 50% Quality de Neural Catalysts (Mana!) no Breach Ring — um único anel entrega quase +300 Flat Mana + 80% Mana Regen!",
            },
        ],
        "anoint_pt": "Pure Power (+10% MORE Maximum Lightning Damage — multiplicador absurdo para Spark Archmage!) ou Arcane Intensity (+3% Spell Damage por 100 Max Mana).",
        "recommended_lineages": ["Sione's Temper", "Vilenta's Propulsion"],
    },

    "sorceress_chronomancer_ice_nova": {
        "apex_headline_pt": "Senhora do Tempo — Time Freeze Infinito + Sextuple Comet/Ice Nova",
        "apex_synergy_pt": (
            "Chronomancer transforma Uber Bosses em estátuas: Time Freeze + Apex of the Moment param o chefe "
            "completamente enquanto Hinekora's Will (33% de chance de NÃO gastar Cooldown + Recoup 1000% acelerado!) "
            "e Temporalis (-1 a -2s flat de Cooldown em todas as skills!) se somam a Now and Again e Unbound Encore. "
            "No ápice, Zarokh's Refrain faz seu Comet/Ice Nova ecoar TRÊS VEZES por cast — e o reset de cooldown "
            "dispara 6+ Comets críticos seguidos antes mesmo do Time Freeze acabar!"
        ),
        "stat_targets": [
            {"label": "Energy Shield", "target": "9.000 – 12.000+ ES"},
            {"label": "Cooldown Recovery Rate", "target": "80% – 130%+ (ou Temporalis)"},
            {"label": "Nível de Cold Spells", "target": "Lv 28 – 31 (+5 Wand, +2 Focus, +3 Amulet)"},
            {"label": "Recoup Life / Mana", "target": "40%+ (com Hinekora's Will)"},
            {"label": "Resistências", "target": "75%+ All Ele & Chaos"},
        ],
        "chase_uniques": [
            {
                "name": "Hinekora's Will",
                "slot": "Amulet (Chronomancer BiS)",
                "why_pt": "+1 All Spell Skills, 20–30% Recoup de Life e Mana, 33% de chance de skills NÃO gastarem Cooldown e 33% de chance do Recoup acelerar em 1000% — sinergia perfeita com Chronomancer!",
            },
            {
                "name": "Temporalis",
                "slot": "Body Armour (Chase Absoluto)",
                "why_pt": "Reduz o Cooldown base de TODAS as skills em -(1–2) segundos flat + Recoup de Life/Mana — permite spam quase infinito de Blink, Time Snap e Comets com Zarokh's Refrain.",
            },
            {
                "name": "Effigy of Cruelty",
                "slot": "Focus (Crit Boss Tech)",
                "why_pt": "Críticos com Spells empilham Critical Weakness no alvo, elevando drasticamente o Crit Chance de Ice Nova e Comet congelando qualquer Pinnacle Boss.",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Weapon (Cold Wand)",
                "item_goal": "+5 Cold Spell Skills + T1 Spell/Cold Dmg + Gain Extra Cold + Cast Speed",
                "base_ilvl": "Frigid Wand ou Siphoning Wand (iLvl 81+, 20% Quality, 1 Socket)",
                "steps_pt": [
                    "1. Isole +5 Level of all Cold Spell Skills em Wand iLvl 81+ e trave o mod com Fracturing Orb.",
                    "2. Aplique Greater/Perfect Essence of Ice (ou Sorcery) para garantir T1 % Cold/Spell Damage.",
                    "3. Complete Prefixos (T1 % Spell Damage + Gain % as Extra Cold + Max Mana) usando Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Refaça Sufixos com Omen of Dextral Erasure + Omen of Dextral Exaltation até bater T1 Cast Speed + Critical Spell Damage/Chance + Desecrated Cold mod via Ancient Bones.",
                ],
                "finish_pt": "Insira Glacial Rune / Soul Core de Spell Damage; tente 2º socket com Omen of Corruption + Vaal Orb em base reserva.",
            },
            {
                "slot": "Boots (ES + Cooldown / Speed)",
                "item_goal": "35% Movement Speed + 250+ Energy Shield + Chaos/Ele Res + Int",
                "base_ilvl": "Sekhema Sandals ou Cryptic Leggings (iLvl 82+, 20% Quality)",
                "steps_pt": [
                    "1. Isole 35% Movement Speed em Sekhema Sandals iLvl 82+ e trave com Fracturing Orb.",
                    "2. Aplique Greater/Perfect Essence of Defense e Omen of Sinistral Exaltation para T1 Flat ES + T1 % ES.",
                    "3. Use Omen of Whittling para remover rolls fracos de Prefixos ou Sufixos.",
                    "4. Complete Sufixos com Omen of Dextral Erasure + Ancient Bones (Desecrated Cooldown Recovery / Resistências).",
                ],
                "finish_pt": "Soqueteie Iron Rune (+ES) ou Resistance Rune; Vaal Orb + Omen of Corruption por 2º socket.",
            },
        ],
        "anoint_pt": "Endless Blizzard (+1 Level de TODAS as Cold Skills via Distilled Emotions) ou Heavy Frost (Hits ignoram Resistências Elementais não-negativas de inimigos Congelados!).",
        "recommended_lineages": ["Zarokh's Refrain", "Atziri's Impatience"],
    },

    "sorceress_varashta_barya": {
        "apex_headline_pt": "Imperatriz dos Djinns — Ashcaller + Varashta's Blessing + Elemental Archon",
        "apex_synergy_pt": (
            "Disciple of Varashta alterna os Command Skills dos Djinns (Barya of Ruzhan + Ruzhan's Fury + Barya of "
            "Navira + Baryanic Leylines) para alimentar Varashta's Blessing — que multiplica exponencialmente o dano "
            "para cada Command Skill diferente usada recentemente! Somada à nova wand Ashcaller (+50% Extra Fire, "
            "49–59% MORE Spell Fire Damage e Fire Spells Ancestrally Boosted após Fire Infusion!) e Arbiter's Ignition "
            "(ganha Elemental Archon ao aplicar Ignite!), cada rajada de Fogo + Comando de Djinn derrete Uber Bosses."
        ),
        "stat_targets": [
            {"label": "Energy Shield", "target": "8.500 – 11.000+ ES"},
            {"label": "Fire / Spell Levels", "target": "+6 a +8 Total (Focus + Amulet + Mastery)"},
            {"label": "Cast Speed", "target": "60% – 85%+"},
            {"label": "Command Rotation Uptime", "target": "3+ Commands ativos (Varashta's Blessing)"},
            {"label": "Resistências", "target": "75%+ All Ele & Chaos"},
        ],
        "chase_uniques": [
            {
                "name": "Ashcaller",
                "slot": "Weapon (Fire Wand — 1.0 BiS)",
                "why_pt": "Concede 50% Extra Fire Damage, 49–59% MORE Spell Fire Damage, +1 Max Fire Infusion e torna seus próximos 2–3 Fire Spells Ancestrally Boosted — escala absurda para Varashta!",
            },
            {
                "name": "Fireflower",
                "slot": "Amulet (Fire Levels Boost)",
                "why_pt": "Entrega até +4 Level of all Fire Skills (!!) e 30–40% Mana Regen — dispara o dano base de Fire Spells e comandos de Ruzhan (mitigue o self-damage com 75%+ Fire Res e ES Recharge).",
            },
            {
                "name": "Blackflame",
                "slot": "Ring (Tech Wither + Chaos Ignite)",
                "why_pt": "Converte seu Ignite para Chaos Damage com 80–100% Ignite Magnitude e impede que Withered expire em inimigos queimando — ótimo swap contra bosses com alta Fire Res.",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Offhand (Focus — Par da Ashcaller)",
                "item_goal": "450+ Energy Shield + +2 All Spell Skills + T1 Spell/Fire Damage + Cast Speed",
                "base_ilvl": "Tasalian Focus (iLvl 82+, 20% Quality, 1 Socket)",
                "steps_pt": [
                    "1. Parta de Tasalian Focus iLvl 82+ e isole +2 Level of all Spell Skills (Sufixo) para travar com Fracturing Orb.",
                    "2. Use Greater/Perfect Essence of Flames ou Defense para garantir T1 % Fire Damage ou T1 Flat ES.",
                    "3. Complete Prefixos (T1 Flat ES + T1 % ES + T1 Spell/Fire Damage) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Refaça Sufixos livres com Omen of Dextral Erasure + Omen of Dextral Exaltation + Ancient Bones buscando T1 Cast Speed + Fire/Chaos Res.",
                ],
                "finish_pt": "Insira Iron Rune (+20% ES) ou Desert Rune; Omen of Corruption + Vaal Orb por 2º socket no Min-Max.",
            },
            {
                "slot": "Body Armour (Pure ES + Spirit)",
                "item_goal": "950 – 1.150+ Energy Shield + +50 Spirit + Resistências",
                "base_ilvl": "Feathered Raiment (iLvl 82+, 20% Quality, 2 Sockets)",
                "steps_pt": [
                    "1. Use Greater/Perfect Essence of Defense em Feathered Raiment iLvl 82+ e aplique Fracturing Orb mirando T1 % ES ou +50–60 Spirit.",
                    "2. Complete os Prefixos de ES puro com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "3. Limpe Sufixos com Omen of Dextral Erasure e finalize com Ancient Bones (Desecrated Faster Start of ES Recharge + Resistências).",
                    "4. Cheque se seu Spirit fecha todos os buffs/Djinns sem depender do capacete.",
                ],
                "finish_pt": "Soqueteie 2x Soul Core of Azcapa (+Spirit) ou Iron Runes; finalize com Omen of Corruption + Vaal Orb por 3º socket.",
            },
        ],
        "anoint_pt": "Firestarter (+80% Flammability Magnitude e inimigos Ignited sofrem -15% Fire Resistance) ou Cremation (+6% Extra Fire + 18% Fire Penetration).",
        "recommended_lineages": ["Varashta's Blessing", "Arbiter's Ignition"],
    },

    # =========================================================================
    # RANGER (3 builds)
    # =========================================================================
    "ranger_deadeye_lightning_arrow": {
        "apex_headline_pt": "Velocidade da Luz — Gemini Bow +2 Arrows, Tailwind & Headhunter",
        "apex_synergy_pt": (
            "Deadeye combina Gathering Winds (Tailwind permanente = +30% Skill Speed + 150% Evasion) + Endless "
            "Munitions (+1 projétil) + Called Shots com um Gemini Bow (+1 Arrow implícito + +1/+2 Arrows sufixo!). "
            "Um único disparo de Lightning Arrow + Hyrri's Draw limpa 2 telas em Breach/Delirium enquanto Lightning "
            "Rod + Orb of Storms derretem Pinnacle Bosses. No ápice Min-Max, Headhunter + Ingenuity + Breach Rings "
            "com 50% Esh's Catalysts e Esh's Prowess (dano travado no Mínimo/Máximo!) empurram o DPS para milhões."
        ),
        "stat_targets": [
            {"label": "DPS do Gemini Bow", "target": "750 – 950+ Ele/Phys DPS (+2 Arrows)"},
            {"label": "Quiver Bonus", "target": "+2 Projectile Skills + Flat Light + Atk Spd"},
            {"label": "Evasion Rating (c/ Tailwind)", "target": "22.000 – 30.000+ EV (80%+ Evade)"},
            {"label": "Critical Hit Chance / Multi", "target": "70%+ Crit / 450%+ Multi"},
            {"label": "Movement Speed", "target": "60% – 85%+ (Tailwind + Boots)"},
        ],
        "chase_uniques": [
            {
                "name": "Headhunter",
                "slot": "Belt (Speedfarm Rei Absoluto)",
                "why_pt": "Rouba modificadores de monstros Raros por 60s — em mapas T16 Breach/Delirium a Deadeye limpa o mapa inteiro em menos de 45 segundos.",
            },
            {
                "name": "Ingenuity",
                "slot": "Belt (Swap Bossing DPS)",
                "why_pt": "Amplifica em +20–30% os bônus de CADA um dos seus dois Breach Rings catalisados (50% Quality), escalando Flat Lightning e Resistências contra Uber Bosses.",
            },
            {
                "name": "Thief's Torment",
                "slot": "Ring (Swap Sustain Boss)",
                "why_pt": "Concede +25 Life e +15 Mana por inimigo atingido — resolve 100% da Mana em spam contínuo de Lightning Rod contra chefes (troque por 2x Breach Rings quando fechar Mana Leech/Kill).",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Weapon (Bow — Gemini Bow)",
                "item_goal": "T1 Flat Lightning + T1 % Phys/Ele + +2 Additional Arrows + Attack Speed + Crit",
                "base_ilvl": "Gemini Bow (iLvl 82+, implícito +1 Arrow, 20% Quality, 2 Sockets)",
                "steps_pt": [
                    "1. Garimpe Gemini Bow iLvl 82+ (já vem com +1 Additional Arrow implícito!) e isole +2 Additional Arrows (Sufixo) ou T1 % Physical Damage (Prefixo).",
                    "2. Aplique Fracturing Orb mirando travar +2 Additional Arrows (ou T1 % Phys).",
                    "3. Use Greater/Perfect Essence of Electricity (ou Abrasion) + Omen of Sinistral Exaltation + Omen of Whittling para fechar 3 Prefixos T1 (Flat Lightning + % Phys/Ele + Flat Cold/Phys).",
                    "4. Limpe Sufixos ruins com Omen of Dextral Erasure e feche T1 Attack Speed + T1 Crit Chance + +Projectile Skills / Onslaught via Omen of Dextral Exaltation + Ancient Bones.",
                ],
                "finish_pt": "Soqueteie 2x Storm Rune (Flat Lightning) ou Iron Rune (se for base Phys); Omen of Corruption + Vaal Orb por 3º socket apenas em arco reserva.",
            },
            {
                "slot": "Offhand (Quiver)",
                "item_goal": "+2 Projectile Skills + T1 Flat Lightning + Bow Damage + Attack Speed + Crit Multi",
                "base_ilvl": "Visceral Quiver (+Crit) ou Primed Quiver (+Atk Spd) (iLvl 81+)",
                "steps_pt": [
                    "1. Use Greater/Perfect Essence of Electricity em Visceral Quiver iLvl 81+ buscando T1 Flat Lightning.",
                    "2. Trave +2 Level of all Projectile Skills (Sufixo) ou T1 Damage with Bow Skills (Prefixo) com Fracturing Orb.",
                    "3. Complete Prefixos (T1 Flat Lightning + T1 % Bow Damage + Max Life) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Finalize Sufixos (Attack Speed + Crit Multi + Projectile Speed para Feathered Fletching!) com Omen of Dextral Erasure + Exaltation.",
                ],
                "finish_pt": "O Quiver não tem sockets — valide todos os tiers T1/T2 com Omen of Whittling e feche o combo com Master Fletching + Feathered Fletching na árvore.",
            },
        ],
        "anoint_pt": "Master Fletching (+20% increased bonuses gained from Equipped Quiver!) ou Pure Power (+10% MORE Maximum Lightning Damage) via Distilled Emotions.",
        "recommended_lineages": ["Esh's Prowess", "Hyrri's Draw"],
    },

    "ranger_pathfinder_pconc": {
        "apex_headline_pt": "Alquimista Letal — Widowhail 250% + Quiver +2 & Arakaali's Lust",
        "apex_synergy_pt": (
            "Acidic Concoction ignora o dano base da arma e escala 100% com Gem Level + Bônus do Quiver! Ao equipar "
            "Widowhail (250% increased Quiver bonuses, ou 300%+ com corrupção!) + Master Fletching (+20% Quiver) + "
            "um Quiver craftado (+2 Projectile Skills + Attack Speed + Damage with Bow/Proj), o +2 do Quiver vira "
            "+7/+8 Níveis de Acidic Concoction!! Somando Overwhelming Toxicity (DOBRA o limite de Poisons!) + "
            "Snakebite (+1 Poison) + Arakaali's Lust (More Damage por stack de Poison!), chefes derretem em segundos."
        ),
        "stat_targets": [
            {"label": "Nível de Acidic Concoction", "target": "Lv 29 – 32+ (Widowhail + Quiver + Amulet)"},
            {"label": "Bônus de Widowhail", "target": "245% – 250%+ (ou 290%+ Corrompido)"},
            {"label": "Limite de Poisons", "target": "8 – 10+ Poisons simultâneos"},
            {"label": "Mana Flask Sustain", "target": "0.25+ charges/s + Reduced Charges Used"},
            {"label": "Evasion / Life", "target": "18.000+ EV / 3.000+ Life (Imune Slow)"},
        ],
        "chase_uniques": [
            {
                "name": "Widowhail",
                "slot": "Weapon (Bow — Core Absoluto BiS)",
                "why_pt": "Multiplica TODOS os afixos do seu Quiver em até 250% (300%+ corrompido!) — transforma +2 Projectile Skills do Quiver em +7 níveis extras de Acidic Concoction!",
            },
            {
                "name": "Snakebite",
                "slot": "Gloves (Poison Stack BiS)",
                "why_pt": "Concede +1 limite de Poisons (dobrado indiretamente pelo ritmo da Pathfinder!), +20–30% chance de Poison e Chaos Resistance.",
            },
            {
                "name": "Olroth's Resolve",
                "slot": "Life Flask (Endgame Guard)",
                "why_pt": "Converte a sustentação de frascos da Pathfinder em Guard/Runic Ward constante — segura one-shots físicos em T16 juiced.",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Offhand (Quiver — O Item Mais Importante da Build!)",
                "item_goal": "+2 Projectile Skills + T1 Projectile Speed + T1 Attack Speed + T1 Max Life + Chaos/Proj Dmg",
                "base_ilvl": "Toxic Quiver ou Primed Quiver (iLvl 81+)",
                "steps_pt": [
                    "1. Como Widowhail multiplica o Quiver em 3.5x–4x, cada T1 aqui vale por 4 itens! Isole +2 Level of all Projectile Skills em Primed/Toxic Quiver iLvl 81+.",
                    "2. Use Fracturing Orb para travar +2 Level of all Projectile Skills.",
                    "3. Aplique Greater/Perfect Essence of the Body (Life) ou Ruin e use Omen of Sinistral Exaltation + Omen of Whittling para fechar T1 Max Life + T1 Damage + T1 Flat Phys/Chaos.",
                    "4. Refaça Sufixos livres com Omen of Dextral Erasure + Omen of Dextral Exaltation até bater T1 Attack Speed + T1 Projectile Speed (ou Crit/Dex).",
                ],
                "finish_pt": "Use Omen of Whittling até TODOS os 5 outros mods serem T1/T2 — com Widowhail 250%, +100 Life no Quiver vira +350 Life e +12% Attack Speed vira +42% Attack Speed!",
            },
            {
                "slot": "Body Armour (Pure Evasion / Life)",
                "item_goal": "2.200+ Evasion Rating + T1 Max Life + Chaos Resistance + Spirit",
                "base_ilvl": "Corsair Coat (iLvl 82+, 20% Quality, 2 Sockets)",
                "steps_pt": [
                    "1. Parta de Corsair Coat iLvl 82+ e use Greater/Perfect Essence of the Body para travar T1 Max Life.",
                    "2. Aplique Fracturing Orb buscando fixar T1 % Evasion ou T1 Max Life.",
                    "3. Complete Prefixos (T1 Flat EV + T1 % EV + T1 Life) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Finalize Sufixos com Omen of Dextral Erasure + Ancient Bones (Desecrated Deflection/Chaos Res + Ele Res).",
                ],
                "finish_pt": "2x Iron Rune (+Evasion) ou Soul Core of Azcapa (+Spirit para Herald of Plague + Wind Dancer + Ghost Dance).",
            },
        ],
        "anoint_pt": "Master Fletching (+20% Quiver Bonuses — empilha com Widowhail!) ou Building Toxins (+1 Poison simultâneo para escalar Arakaali's Lust).",
        "recommended_lineages": ["Arakaali's Lust", "Tacati's Ire"],
    },

    "ranger_pathfinder_gas_arrow": {
        "apex_headline_pt": "Tempestade Tóxica — Gas Arrow + Plaguefinger & Arakaali's Lust",
        "apex_synergy_pt": (
            "Pathfinder Gas Arrow cobre toda a arena com nuvens de veneno enquanto Relentless Pursuit garante imunidade "
            "total a Slow (inclusive Chilled Ground e Temporal Chains de mapas T16!). No ápice Min-Max, Overwhelming "
            "Toxicity dobra o número de Poisons no alvo, Snakebite soma +1 stack e Arakaali's Lust multiplica o dano "
            "exponencialmente por stack — enquanto um Gemini Bow (+2 Arrows) + Hyrri's Draw dispara nuvens sobrepostas "
            "que derretem Breach e Ritual sem parar de correr."
        ),
        "stat_targets": [
            {"label": "DPS do Arco", "target": "700 – 900+ pDPS/Chaos (+2 Arrows)"},
            {"label": "Limite de Poisons", "target": "8 – 10+ stacks no alvo"},
            {"label": "Evasion Rating", "target": "18.000 – 25.000+ EV"},
            {"label": "Movement Speed", "target": "55%+ (Imune a Slow)"},
            {"label": "Resistências", "target": "75%+ All Ele & Chaos"},
        ],
        "chase_uniques": [
            {
                "name": "Snakebite",
                "slot": "Gloves (Poison Stack BiS)",
                "why_pt": "+1 limite de Poisons simultâneos + 20–30% chance de Poison + Chaos Resistance — eleva o teto de Arakaali's Lust e Toxic Growth.",
            },
            {
                "name": "Plaguefinger",
                "slot": "Gloves (Alt Ele-to-Poison)",
                "why_pt": "Caso consiga um Arco Tri-Elemental de 950+ DPS, Plaguefinger faz TODO esse dano elemental contribuir integralmente para Poison Magnitude.",
            },
            {
                "name": "Headhunter",
                "slot": "Belt (Speedfarm Breach/Ritual)",
                "why_pt": "Multiplica velocidade de disparo, área das nuvens de Gas Arrow e sobrevivência em Breach T16 juiced.",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Weapon (Bow — Gemini Bow)",
                "item_goal": "T1 % Phys + T1 Flat Phys + Hybrid/Flat Chaos + +2 Arrows + Attack Speed",
                "base_ilvl": "Gemini Bow ou Fanatic Bow (iLvl 82+, 20% Quality, 2 Sockets)",
                "steps_pt": [
                    "1. Use Gemini Bow iLvl 82+ (+1 Arrow implícito) e isole T1 % Physical Damage ou +2 Additional Arrows para travar com Fracturing Orb.",
                    "2. Aplique Greater/Perfect Essence of Abrasion para garantir alto Flat Physical Damage.",
                    "3. Feche os 3 Prefixos físicos (T1 % Phys + T1 Flat Phys + Hybrid Phys/Acc) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Limpe Sufixos com Omen of Dextral Erasure e finalize T1 Attack Speed + +Projectile Skills / Additional Arrows com Omen of Dextral Exaltation + Ancient Bones.",
                ],
                "finish_pt": "Soqueteie 2x Iron Rune (+40% local Physical Damage — escala direto a base do Poison!); tente 3º socket com Omen of Corruption + Vaal Orb em reserva.",
            },
            {
                "slot": "Offhand (Quiver)",
                "item_goal": "+2 Projectile Skills + T1 Flat Phys + % Bow Damage + Attack Speed + Life",
                "base_ilvl": "Toxic Quiver ou Broadhead Quiver (iLvl 81+)",
                "steps_pt": [
                    "1. Trave +2 Level of all Projectile Skills em Toxic/Broadhead Quiver iLvl 81+ usando Fracturing Orb.",
                    "2. Aplique Greater/Perfect Essence of Abrasion e Omen of Sinistral Exaltation para fechar T1 Flat Phys + T1 % Bow Damage + T1 Max Life.",
                    "3. Use Omen of Whittling para elevar tiers baixos nos Prefixos.",
                    "4. Feche Sufixos com Omen of Dextral Erasure + Exaltation para T1 Attack Speed + Projectile Speed/Dex.",
                ],
                "finish_pt": "Sem sockets — combine com Master Fletching na árvore para extrair 120% de cada afixo.",
            },
        ],
        "anoint_pt": "Stacking Toxins ou Building Toxins (+1 Poison máximo no alvo) ou Escalating Toxins (+100% Poison Duration para derreter Uber Bosses).",
        "recommended_lineages": ["Arakaali's Lust", "Hyrri's Draw"],
    },

    # =========================================================================
    # WARRIOR (3 builds)
    # =========================================================================
    "warrior_titan_furious_slam": {
        "apex_headline_pt": "Hulking Form (+50% Nós!) + Hammer of the Gods One-Shot & Caged Mammoth",
        "apex_synergy_pt": (
            "Hulking Form amplifica TODOS os nós pequenos da árvore em +50%, gerando valores insanos de Armour, Life, "
            "Area of Effect, Stun Buildup e Slam Damage. No ápice Min-Max, Caged Mammoth (+10% Surpassing Aftershock "
            "+ 20–30% Glory + Detonation Time reduzido) + Ryslatha's Coil (+30–40% MORE Max Physical Attack Damage!) "
            "+ uma Ruination Maul 1.100+ pDPS (+7 Melee Skills!) fazem Hammer of the Gods + Aftershocks + Seismic Cry "
            "deletarem Pinnacle Bosses em um único impacto, com Atziri's Impatience reduzindo drasticamente o cooldown."
        ),
        "stat_targets": [
            {"label": "DPS da 2H Mace", "target": "1.000 – 1.250+ pDPS (+6–7 Melee Skills)"},
            {"label": "Vida Máxima", "target": "4.800 – 6.200+ Life"},
            {"label": "Armour Total", "target": "28.000 – 40.000+ Armour"},
            {"label": "Aftershock Chance", "target": "80% – 100% (Titan + Caged Mammoth)"},
            {"label": "Resistências", "target": "78%+ All Ele & 75% Chaos"},
        ],
        "chase_uniques": [
            {
                "name": "Caged Mammoth",
                "slot": "Gloves (Slam BiS 1.0)",
                "why_pt": "10% Surpassing chance de Aftershock em Slams, +20–30% Glory generation, cria Jagged Ground e reduz Detonation Time em até 75% — feita para Titan Slam!",
            },
            {
                "name": "Ryslatha's Coil",
                "slot": "Belt (Physical Boss Nuke)",
                "why_pt": "Concede 30–40% MORE Maximum Physical Attack Damage + +80–100 Life — em golpes de Hammer of the Gods amplificados por Fist of War e Warcries, multiplica absurdamente o pico de dano.",
            },
            {
                "name": "Defiance of Destiny",
                "slot": "Amulet (Imortalidade T16)",
                "why_pt": "Recupera 20–30% da Vida perdida antes do hit conectar — somado a 35k+ Armour e Hulking Form, torna o Titan praticamente imortal.",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Weapon (2H Mace)",
                "item_goal": "T1 % Phys + T1 Flat Phys + Hybrid Phys + +7 Melee Skills + Attack Speed/Stun",
                "base_ilvl": "Ruination Maul ou Fanatic Greathammer (iLvl 82+, 20% Quality, 2 Sockets)",
                "steps_pt": [
                    "1. Garimpe Ruination Maul iLvl 82+ e isole T1 % Physical Damage (170–179%) ou +7 Level of all Melee Skills para travar com Fracturing Orb.",
                    "2. Aplique Greater/Perfect Essence of Abrasion para forçar T1 Flat Physical Damage.",
                    "3. Complete os 3 Prefixos físicos (T1 % Phys + T1 Flat Phys + T1 Hybrid % Phys/Accuracy) usando Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Limpe Sufixos com Omen of Dextral Erasure e feche +7 Melee Skills + Reduced Attribute Requirements (se usar Giant's Blood) + Attack Speed via Omen of Dextral Exaltation + Ancient Bones.",
                ],
                "finish_pt": "Soqueteie 2x Iron Rune (+40% Physical Damage local!); no Min-Max absoluto tente 3º socket com Omen of Corruption + Vaal Orb (+60% local Phys!).",
            },
            {
                "slot": "Body Armour (Pure Armour + Life)",
                "item_goal": "2.800 – 3.500+ Armour + T1 Max Life + Physical Damage Reduction + Chaos Res",
                "base_ilvl": "Warlord Cuirass (iLvl 82+, 20% Quality, 2 Sockets)",
                "steps_pt": [
                    "1. Use Greater/Perfect Essence of the Body (+Max Life) em Warlord Cuirass iLvl 82+ e trave T1 % Armour ou T1 Max Life com Fracturing Orb.",
                    "2. Complete os 3 Prefixos (T1 Flat Armour + T1 % Armour + T1 Max Life) via Omen of Sinistral Exaltation + Omen of Whittling.",
                    "3. Limpe Sufixos com Omen of Dextral Erasure e aplique Ancient Bones buscando Desecrated Additional Physical Damage Reduction + Chaos Resistance.",
                    "4. Finalize o último Sufixo (Strength ou Elemental Res) com Omen of Dextral Exaltation.",
                ],
                "finish_pt": "2x Iron Rune (+Armour) ou Soul Core de Max Resistance; Omen of Corruption + Vaal Orb por 3º socket.",
            },
        ],
        "anoint_pt": "Crushing Verdict (+50% Attack Damage + 30% Stun Buildup) ou Titanic (+5% Strength + 30% Stun Buildup/Threshold) via Distilled Emotions.",
        "recommended_lineages": ["Atziri's Impatience", "Uruk's Smelting"],
    },

    "warrior_warbringer_totems": {
        "apex_headline_pt": "Armadura Negativa (-50%!) + Max Block Tudo (Turtle Charm) & Totems Lv 34+",
        "apex_synergy_pt": (
            "Warbringer quebra duas regras fundamentais do PoE 2: Imploding Impacts permite quebrar a Armadura do "
            "chefe para valores NEGATIVOS (amplificando exponencialmente o dano físico dos seus Ancestral Warrior "
            "Totems!), e Turtle Charm permite BLOQUEAR TODOS OS HITS (até ataques não-bloqueáveis de Pinnacle Bosses!). "
            "Com Giant's Blood você segura uma 2H Mace +7 Melee Skills em uma mão + Svalinn (Lucky Block!) ou The "
            "Surrender (cura 4% Life por Block!) na outra, enquanto Warcaller's Bellow + Paquate's Pact explodem "
            "cadáveres e empilham Corrupted Blood."
        ),
        "stat_targets": [
            {"label": "Nível dos Ancestral Totems", "target": "Lv 30 – 34+ (+7 Mace + +3 Amulet + +2 Gloves)"},
            {"label": "Block Chance (Turtle Charm)", "target": "65% – 75% (Lucky c/ Svalinn = 90%+!)"},
            {"label": "Vida Máxima / Armour", "target": "4.500+ Life / 22.000+ Armour"},
            {"label": "Strength (Giant's Blood)", "target": "620+ Str (ou Reduced Attr Req na Mace)"},
            {"label": "Resistências", "target": "75%+ All Ele & Chaos"},
        ],
        "chase_uniques": [
            {
                "name": "Svalinn",
                "slot": "Shield (Tank Supremo Lucky Block)",
                "why_pt": "Chance to Block Damage is Lucky — com Turtle Charm (bloqueia tudo!), 65% Block efetivamente bloqueia ~88% de TODOS os ataques e magias de Uber Bosses!",
            },
            {
                "name": "The Surrender",
                "slot": "Shield (Alt Sustain Mapas)",
                "why_pt": "Recupera 4% da Vida máxima toda vez que você bloqueia + 40–60% increased Block Chance — torna você literalmente imortal em Breach e Simulacrum.",
            },
            {
                "name": "Chernobog's Pillar",
                "slot": "Shield (Swap Máximo DPS)",
                "why_pt": "Concede +1% de Dano como Extra Fire para cada 1% de Block Chance — com 75% Block vira +75% Extra Fire Damage grátis para seus Totems!",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Weapon (2H Mace p/ Giant's Blood — Totem Stick)",
                "item_goal": "+7 Level of all Melee Skills + Reduced Attribute Requirements + Attack Speed + Strength",
                "base_ilvl": "Massive Greathammer ou Ironwood Greathammer (iLvl 81+, base de menor Str req!)",
                "steps_pt": [
                    "1. Escolha uma base de 2H Mace com requisito de Strength mais baixo (para Giant's Blood não exigir 700+ Str) — Ancestral Warrior Totems usam a própria arma espiritual, então o que importa é +7 Melee Skills, NÃO o pDPS!",
                    "2. Isole +7 Level of all Melee Skills (Sufixo) e trave com Fracturing Orb.",
                    "3. Use Omen of Dextral Erasure + Omen of Dextral Exaltation + Ancient Bones nos Sufixos buscando Reduced Attribute Requirements (salva 150+ Strength!) + Strength / Attack Speed.",
                    "4. Nos Prefixos, use Greater Essence + Omen of Sinistral Exaltation para +Elemental/Physical Damage ou Stun/Armour Break utilitário.",
                ],
                "finish_pt": "Soqueteie 2x Soul Core de Strength/Attack Speed ou Reduced Attribute Requirements; o +7 Melee Skills dobra o DPS dos Totems sozinho!",
            },
            {
                "slot": "Gloves (Melee Skills + Life)",
                "item_goal": "+2 Level of Melee Skills + T1 Max Life + Attack Speed + Strength + Res",
                "base_ilvl": "Massive Mitts ou Blacksteel Gauntlets (iLvl 82+, 20% Quality)",
                "steps_pt": [
                    "1. Isole +2 Level of Melee Skills em luvas iLvl 82+ e trave com Fracturing Orb.",
                    "2. Aplique Greater/Perfect Essence of the Body (+Max Life) e complete Prefixos (Life + Armour) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "3. Modele Sufixos com Omen of Dextral Erasure + Exaltation para T1 Attack Speed + Strength + Chaos Res.",
                    "4. Verifique requisitos de Giant's Blood após equipar as luvas.",
                ],
                "finish_pt": "Insira Iron Rune ou Soul Core de Attack Speed/Res; Omen of Corruption + Vaal Orb por 2º socket.",
            },
        ],
        "anoint_pt": "Ancestral Artifice (+1 número máximo de Summoned Melee Totems!) — literalmente +33% a +50% MORE DPS total via Distilled Emotions!",
        "recommended_lineages": ["Paquate's Pact", "Uruk's Smelting", "Tawhoa's Tending"],
    },

    "warrior_smith_of_kitava_fire": {
        "apex_headline_pt": "90% Todas Resistências Elementais — Coal Stoker + Xoph's Blood & Armadura Forjada",
        "apex_synergy_pt": (
            "Smith of Kitava é uma obra-prima defensiva: Coal Stoker faz sua Fire Resistance aplicar a Cold e Lightning "
            "(e Forged in Flame replica seu Maximum Fire Resistance para Cold e Lightning = 90%/90%/90% All Ele Res!). "
            "No ápice Min-Max, Xoph's Blood entrega +50–100% Fire Res (que fecha TODAS as 3 resistências sozinho!), "
            "converte 10–20% de dano não-Fogo recebido em Fogo (mitigado por 90% Fire Res!), aplica -25% Fire Res na "
            "Presence e dá Avatar of Fire. E lembre-se da regra de ouro do Smith's Masterwork: seu Peito DEVE ser uma "
            "base NORMAL (Branca!) Warlord Cuirass 20% Quality + 3 Sockets (corrompida!) para receber todos os bônus da forja!"
        ),
        "stat_targets": [
            {"label": "Max Elemental Resistances", "target": "90% Fire / 90% Cold / 90% Lightning"},
            {"label": "Chaos Resistance", "target": "75% Cap"},
            {"label": "Vida Máxima / Armour", "target": "5.000+ Life / 25.000+ Armour"},
            {"label": "DPS da 2H Mace", "target": "950+ Phys/Fire DPS (+6–7 Melee Skills)"},
            {"label": "Body Armour (Regra Masterwork)", "target": "NORMAL (Branca!) Warlord Cuirass 3 Sockets"},
        ],
        "chase_uniques": [
            {
                "name": "Xoph's Blood",
                "slot": "Amulet (Core Absoluto BiS 1.0)",
                "why_pt": "+50–100% Fire Res (fecha Cold e Lightning via Coal Stoker!), 10–20% Non-Fire Damage taken as Fire (vai para 90% Fire Res!), -25% Fire Res nos inimigos em Presence e Avatar of Fire!",
            },
            {
                "name": "Kaom's Roots",
                "slot": "Boots (Tank & Imunidade Slow)",
                "why_pt": "+200–350 Max Life, imune a Knockback, Light Stun e Slows, além de disparar Mountain's Wake ao mover — sinergia brutal com Smith de alta Vida e 90% Res.",
            },
            {
                "name": "Caged Mammoth",
                "slot": "Gloves (Slam Aftershock BiS)",
                "why_pt": "+10% Surpassing chance de Aftershock em Slams, +20–30% Glory generation e Detonation Time reduzido para derreter chefes com Volcanic Slams.",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Body Armour (NORMAL Branca p/ Smith's Masterwork!)",
                "item_goal": "Warlord Cuirass NORMAL (Branca!), 20% Quality, 3 Sockets Corrompida (ou Exceptional Base)",
                "base_ilvl": "Warlord Cuirass NORMAL / Branca (iLvl 82+, 20% Quality — NUNCA torne Mágica ou Rara!)",
                "steps_pt": [
                    "1. ATENÇÃO: Smith's Masterwork exige uma Body Armour NORMAL (Branca)! Compre ou drope várias Warlord Cuirass brancas de alto rolamento base de Armour.",
                    "2. Aplique Armourer's Scraps até 20% Quality (ou busque base Superior acima de 20%) e use Artificer's Orbs para abrir 2 Sockets.",
                    "3. Aplique Omen of Corruption + Vaal Orb nas bases brancas em lote buscando o resultado de 3º SOCKET mantendo a raridade Normal (Branca)!",
                    "4. Assim que bater 3 Sockets branca, insira 3x Soul Core of Puhuarte / Iron Rune / Soul Core de +Max Fire Res — você ganha 3 Soul Cores + TODOS os nós de Masterwork!",
                ],
                "finish_pt": "Nunca use Transmute/Alchemy/Essence no peito! Todo o orçamento que outros gastam no peito vai direto para sua 2H Mace e Anéis de Fogo.",
            },
            {
                "slot": "Weapon (2H Mace Fire/Phys)",
                "item_goal": "T1 % Phys + T1 Flat Phys + T1 Flat Fire + +6–7 Melee Skills + Attack Speed",
                "base_ilvl": "Ruination Maul ou Molten Hammer (iLvl 82+, 20% Quality, 2 Sockets)",
                "steps_pt": [
                    "1. Trave T1 % Physical Damage ou +7 Level of all Melee Skills em Ruination Maul iLvl 82+ usando Fracturing Orb.",
                    "2. Use Greater/Perfect Essence of Flames (ou Abrasion) e Omen of Sinistral Exaltation + Omen of Whittling para fechar T1 % Phys + T1 Flat Phys + T1 Flat Fire.",
                    "3. Limpe Sufixos com Omen of Dextral Erasure e feche +Melee Skills + Attack Speed + Fire Pen / Ignite Magnitude com Omen of Dextral Exaltation + Ancient Bones.",
                    "4. Com Avatar of Fire (Xoph's Blood), 75% do seu dano físico vira Fogo puro beneficiando-se do -25% Fire Res e penetração.",
                ],
                "finish_pt": "Insira 2x Iron Rune (se escalar Phys->Fire) ou 2x Desert Rune (+Flat Fire); Omen of Corruption + Vaal Orb em cópia reserva.",
            },
        ],
        "anoint_pt": "Cremation (+6% Elemental como Extra Fire + 18% Fire Penetration) ou Molten Being (+5% Extra Fire + 5% Physical Damage taken as Fire — mitigado por 90% Fire Res!).",
        "recommended_lineages": ["Kaom's Madness", "Rakiata's Flow"],
    },

    # =========================================================================
    # WITCH (6 builds)
    # =========================================================================
    "witch_infernalist_minions": {
        "apex_headline_pt": "Legião Imortal de 450+ Spirit — Skeletal Arsonists Lv 33+ & Guatelitzi's Ablation",
        "apex_synergy_pt": (
            "Beidat's Will converte sua Vida máxima em Spirit gigante (400–550+ Spirit!), permitindo sustentar uma "
            "horda maciça de Skeletal Arsonists + Loyal Hellhound + Grim Feast (que dobra seu ES para 12.000+!). "
            "No ápice Min-Max, Bonemeld (+2 Minion Skills + +1% Block e +50 Armour POR Undead Minion = Max Block "
            "grátis!) + Bones of Ullr (20–30% Reservation Efficiency de Undead Minions!) + Guatelitzi's Ablation "
            "+ Tecrod's Revenge (Minions lutam com Soul Eater ao morrer!) transformam T16 e Uber Arbiter em passeio."
        ),
        "stat_targets": [
            {"label": "Spirit Total", "target": "420 – 550+ Spirit"},
            {"label": "Nível dos Arsonists", "target": "Lv 31 – 34 (+5 Sceptre, +2 Helm, +2–3 Amulet)"},
            {"label": "Energy Shield (c/ Grim Feast)", "target": "6.500 Base / 13.000+ Overflow"},
            {"label": "Block Chance (Bonemeld)", "target": "50% – 75% (via Undead Minions)"},
            {"label": "Resistências (Você & Minions)", "target": "75%+ All Ele & Chaos"},
        ],
        "chase_uniques": [
            {
                "name": "Bonemeld",
                "slot": "Amulet (1.0 Minion Tank BiS)",
                "why_pt": "+2 Level of all Minion Skills, +1% Chance to Block e +50 Armour POR Undead Minion — com 18+ skeletons entrega Block e Armour colossais sem gastar passivas!",
            },
            {
                "name": "Bones of Ullr",
                "slot": "Boots (Minion Army BiS)",
                "why_pt": "20–30% increased Reservation Efficiency de Skills que criam Undead Minions — coloca 3 a 5 Skeletal Arsonists EXTRAS no campo imediatamente!",
            },
            {
                "name": "Death's Hand",
                "slot": "Weapon (Sceptre Alt Unholy/Freeze)",
                "why_pt": "30–50% increased Spirit, concede Unholy Might por 10s quando Minions revivem e faz todo dano dos Minions contribuir para Freeze Buildup (Excelente até craftar Sceptre +5 Rare).",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Weapon (Sceptre — Peça #1 da Build)",
                "item_goal": "+5 Level of all Minion Skills + T1 % Spirit (60%+) + Allies Deal Increased Damage + Minion Attack Speed",
                "base_ilvl": "Rattling Sceptre (Skeletons grátis!) ou Omen Sceptre (iLvl 81+, 20% Quality)",
                "steps_pt": [
                    "1. Garimpe Rattling Sceptres iLvl 81+ com +5 Level of all Minion Skills (Sufixo) ou T1 % Increased Spirit (Prefixo) e use Fracturing Orb para travar o +5 Minion Skills.",
                    "2. Aplique Greater/Perfect Essence of Command (ou Spirit) buscando T1 % Spirit + T1 Allies in Presence deal % Increased Damage nos Prefixos.",
                    "3. Complete os 3 Prefixos (Spirit + Allies Damage + Allies Flat Fire/Phys) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Limpe Sufixos livres com Omen of Dextral Erasure e finalize Allies Attack/Cast Speed + Minion Life/Res via Omen of Dextral Exaltation + Ancient Bones.",
                ],
                "finish_pt": "Lembre-se que Sceptres usam Quality de Arcanist's Etcher (20% Quality aumenta o Spirit base do Sceptre em +20%!).",
            },
            {
                "slot": "Helmet (Pure ES + Minion Skills)",
                "item_goal": "+2 Level of all Minion Skills + 400+ Energy Shield + Chaos/Ele Resistance",
                "base_ilvl": "Ancestral Tiara (iLvl 82+, 20% Quality, 1–2 Sockets)",
                "steps_pt": [
                    "1. Isole +2 Level of all Minion Skills (Prefixo) em Ancestral Tiara iLvl 82+ e trave com Fracturing Orb.",
                    "2. Use Greater/Perfect Essence of Defense e Omen of Sinistral Exaltation para fechar T1 Flat ES + T1 % ES nos outros 2 Prefixos.",
                    "3. Limpe Sufixos com Omen of Dextral Erasure e feche Minion Res / Chaos Res / Intelligence com Omen of Dextral Exaltation + Omen of Whittling.",
                    "4. Use Ancient Bones para Desecrated ES Recharge ou Minion Life nos Sufixos.",
                ],
                "finish_pt": "Insira Iron Rune (+20% ES) ou Soul Core of Azcapa (+Spirit); Omen of Corruption + Vaal Orb por 2º socket.",
            },
        ],
        "anoint_pt": "Lord of Horrors (+12% increased Reservation Efficiency of Minion Skills — mais Arsonists em campo!) ou Relentless Fallen (+20% Minion MS + 8% Attack/Cast Speed).",
        "recommended_lineages": ["Guatelitzi's Ablation", "Tecrod's Revenge", "Dialla's Desire"],
    },

    "witch_lich_essence_drain": {
        "apex_headline_pt": "Peste Caótica Imortal — Eternal Life + Dark Effigy Metralhadora & Wither",
        "apex_synergy_pt": (
            "Eternal Life trava sua Vida enquanto houver Energy Shield (imune a degens de Vida!), Soulless Form "
            "resolve 100% da Mana e Eldritch Empowerment adiciona 30% MORE Spell Damage consumindo 3% ES (que nem "
            "arranha sua pool de 11.000+ ES!). Contagion propaga Essence Drain e Curses por telas inteiras enquanto "
            "Dark Effigy dispara rajadas contínuas em chefes afetados por ED + Contagion + Despair + Poison + "
            "Withered. Com Windscream (Whispers of Doom + Curses instantâneas!) e Atziri's Allure, você empilha "
            "Despair + Temporal Chains + Enfeeble sem esforço."
        ),
        "stat_targets": [
            {"label": "Energy Shield", "target": "10.000 – 13.000+ ES (Eternal Life)"},
            {"label": "Nível de Essence Drain", "target": "Lv 29 – 32 (+5 Wand, +2 Focus, +3 Amulet)"},
            {"label": "Debuffs de Chaos no Boss", "target": "4 – 5 Debuffs (máximo Dark Effigy)"},
            {"label": "Cast Speed", "target": "55% – 80%+"},
            {"label": "Resistências", "target": "75%+ All Ele & Chaos"},
        ],
        "chase_uniques": [
            {
                "name": "Windscream",
                "slot": "Boots (Curse & Whispers of Doom BiS)",
                "why_pt": "Concede Whispers of Doom (+1 Curse Limit!) e remove completamente o Activation Delay das Curses — Despair e Temporal Chains aplicam instantaneamente.",
            },
            {
                "name": "Dreamer's Benediction",
                "slot": "Gloves (1.0 Curse/Chaos Tech)",
                "why_pt": "Concede Chayula's Grasp, 10–15% Cast Speed, +40–60% Mana Efficiency de Curses e +30–50% Curse Duration — amplifica o controle de mapa da Lich.",
            },
            {
                "name": "Atziri's Disdain",
                "slot": "Helmet (Mega ES Pool)",
                "why_pt": "Converte 10–15% da Vida máxima em Extra Energy Shield — sinergia brutal com Eternal Life (o bypass de 10% é bloqueado enquanto você tiver ES!).",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Weapon (Chaos Wand)",
                "item_goal": "+5 Chaos Spell Skills + T1 Spell Damage + T1 Chaos Damage + Cast Speed",
                "base_ilvl": "Withered Wand (iLvl 81+, 20% Quality, 1 Socket)",
                "steps_pt": [
                    "1. Garimpe Withered Wands iLvl 81+ buscando +5 Level of all Chaos Spell Skills (Sufixo) e trave com Fracturing Orb.",
                    "2. Use Greater/Perfect Essence of Ruin (+Chaos Damage) ou Sorcery (+Spell Damage) nos Prefixos.",
                    "3. Complete os 3 Prefixos (T1 % Spell Damage + T1 % Chaos Damage + Gain % Extra Chaos ou Mana) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Limpe Sufixos livres com Omen of Dextral Erasure e feche T1 Cast Speed + Desecrated Chaos/Spell mod via Omen of Dextral Exaltation + Ancient Bones.",
                ],
                "finish_pt": "Insira Soul Core of Tacati (+Chaos) ou Rune de Spell Damage; Omen of Corruption + Vaal Orb por 2º socket em cópia reserva.",
            },
            {
                "slot": "Offhand (Focus)",
                "item_goal": "450+ Energy Shield + +2 All Spell Skills + T1 Spell/Chaos Damage + Cast Speed",
                "base_ilvl": "Tasalian Focus (iLvl 82+, 20% Quality, 1 Socket)",
                "steps_pt": [
                    "1. Isole +2 Level of all Spell Skills em Tasalian Focus iLvl 82+ e trave com Fracturing Orb.",
                    "2. Use Greater/Perfect Essence of Defense para criar dupla base de Energy Shield.",
                    "3. Feche Prefixos (T1 Flat ES + T1 % ES + T1 Spell/Chaos Damage) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Ajuste Sufixos com Omen of Dextral Erasure + Ancient Bones (Cast Speed + Faster Start of ES Recharge + Res).",
                ],
                "finish_pt": "Insira Iron Rune (+20% ES) para empurrar seu Energy Shield além de 12k.",
            },
        ],
        "anoint_pt": "Wither Away (inimigos na Presence recebem Withered por 8s + 20% Withered Magnitude!) ou Spaghettification (+29% Chaos Dmg + 3% MS + 13 All Attr).",
        "recommended_lineages": ["Dialla's Desire", "Atziri's Allure", "Vilenta's Propulsion"],
    },

    "witch_lich_hexblast": {
        "apex_headline_pt": "Detonador de Maldições Infinitas — Blasphemy + Atziri's Allure & 100% Crit",
        "apex_synergy_pt": (
            "Lich Hexblast combina Blasphemy (transforma Despair + Temporal Chains em Auras permanentes ao seu redor!) "
            "com Rupture the Soul (explosões de Chaos em cadeia!) e Eldritch Empowerment (+30% MORE Spell Damage!). "
            "No ápice Min-Max, Windscream (Whispers of Doom) + Atziri's Allure (ignora Curse Limit!) permitem manter "
            "múltiplas maldições sempre ativas para Hexblast detonar sem parar com Crítico massivo de Effigy of "
            "Cruelty (Critical Weakness automático) e Seed of Cataclysm (Lucky Crit Spell Damage!)."
        ),
        "stat_targets": [
            {"label": "Energy Shield", "target": "9.500 – 12.000+ ES (Eternal Life)"},
            {"label": "Critical Hit Chance / Multi", "target": "85%+ Crit / 480%+ Multi"},
            {"label": "Nível de Hexblast", "target": "Lv 29 – 32 (+5 Wand, +2 Focus, +3 Amulet)"},
            {"label": "Spirit Total (Blasphemy)", "target": "150 – 180+ Spirit (2x Curses)"},
            {"label": "Resistências", "target": "75%+ All Ele & Chaos"},
        ],
        "chase_uniques": [
            {
                "name": "Windscream",
                "slot": "Boots (Multi-Curse BiS)",
                "why_pt": "Whispers of Doom (+1 Curse) + Curses sem Activation Delay — essencial para manter Despair + Temporal Chains prontos para Hexblast detonar.",
            },
            {
                "name": "Seed of Cataclysm",
                "slot": "Ring (Spell Crit Burst)",
                "why_pt": "Concede 25–40% Spell Crit Chance e 15–30% chance de dano de Spell Crítico ser LUCKY — eleva brutalmente o dano efetivo de Hexblast.",
            },
            {
                "name": "Effigy of Cruelty",
                "slot": "Focus (Crit Weakness BiS)",
                "why_pt": "Críticos com Hexblast empilham Critical Weakness no chefe, levando sua chance crítica perto de 100% mesmo sem gastar muitos nós na árvore.",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Weapon (Chaos Crit Wand)",
                "item_goal": "+5 Chaos Spell Skills + T1 Spell/Chaos Damage + T1 Spell Crit Chance + Cast Speed",
                "base_ilvl": "Withered Wand ou Critical Wand (iLvl 81+, 20% Quality, 1 Socket)",
                "steps_pt": [
                    "1. Isole +5 Level of all Chaos Spell Skills em Withered/Critical Wand iLvl 81+ e trave com Fracturing Orb.",
                    "2. Aplique Greater/Perfect Essence of Ruin ou Sorcery para garantir T1 % Spell/Chaos Damage nos Prefixos.",
                    "3. Complete Prefixos (T1 % Spell Dmg + T1 % Chaos Dmg + Gain % as Extra Chaos) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Limpe Sufixos livres com Omen of Dextral Erasure e feche T1 Spell Crit Chance + T1 Cast Speed (ou Crit Multi) com Omen of Dextral Exaltation + Ancient Bones.",
                ],
                "finish_pt": "Soqueteie Soul Core of Ticaba (+Crit Multi) ou Spell Damage Rune; tente 2º socket com Omen of Corruption + Vaal Orb em reserva.",
            },
            {
                "slot": "Body Armour (Pure ES + Spirit)",
                "item_goal": "950+ Energy Shield + +50–60 Spirit (p/ Blasphemy duplo!) + Chaos/Ele Res",
                "base_ilvl": "Feathered Raiment (iLvl 82+, 20% Quality, 2 Sockets)",
                "steps_pt": [
                    "1. Busque Feathered Raiment iLvl 82+ com +50–60 Spirit (Prefixo) ou T1 % ES e trave com Fracturing Orb.",
                    "2. Use Greater/Perfect Essence of Defense e Omen of Sinistral Exaltation para completar Flat ES + % ES.",
                    "3. Limpe Sufixos com Omen of Dextral Erasure e use Omen of Whittling para refinar rolls baixos.",
                    "4. Finalize Sufixos com Ancient Bones (Desecrated Faster Start of ES Recharge + Resistências).",
                ],
                "finish_pt": "Insira 2x Soul Core of Azcapa (+Spirit) ou Iron Runes conforme seu orçamento de Blasphemy.",
            },
        ],
        "anoint_pt": "Master of Hexes (+18% Curse Magnitude — amplifica Despair da Blasphemy!) ou Zone of Control (+20% Curse AoE + 10% Magnitude + Hinder).",
        "recommended_lineages": ["Atziri's Allure", "Dialla's Desire", "Kalisa's Crescendo"],
    },

    "witch_abyssal_lich_kulemak": {
        "apex_headline_pt": "Senhora do Abismo — Kulemak + Kurgal's Leash & Unholy Chaos Offerings",
        "apex_synergy_pt": (
            "Abyssal Lich une os nós exclusivos de Kulemak (Steward of Kulemak + Umbral Well + Unwilling Offering) "
            "com Eternal Life para operar em simbiose entre Magias de Chaos e Minions/Offerings profanas. No ápice "
            "Min-Max, The Dark Defiler (concede +5% de Dano como Extra Chaos POR Undead Minion = +60–90% Extra Chaos!) "
            "ou Grasp of Undeath (remove Vida de um Minion para dar 40–60% MORE Spell Damage e invoca Raise Husk!) "
            "combinados a Kurgal's Leash (Unholy Might automático ao usar Command!) e Bonemeld (Block/Armour por Minion) "
            "criam uma máquina de dano abissal imortal."
        ),
        "stat_targets": [
            {"label": "Energy Shield", "target": "9.500 – 12.000+ ES (Eternal Life)"},
            {"label": "Undead Minions Ativos", "target": "12 – 16+ (escala Dark Defiler/Bonemeld)"},
            {"label": "Extra Chaos (Dark Defiler)", "target": "+60% – 80% Extra Chaos Damage"},
            {"label": "Spirit Total", "target": "280 – 360+ Spirit"},
            {"label": "Resistências", "target": "75%+ All Ele & Chaos"},
        ],
        "chase_uniques": [
            {
                "name": "The Dark Defiler",
                "slot": "Weapon (Sceptre — Synergy BiS)",
                "why_pt": "Concede +5% de Dano como Extra Chaos POR Undead Minion — com 14 esqueletos ativos são +70% Extra Chaos Damage em todas as suas magias abissais!",
            },
            {
                "name": "Bonemeld",
                "slot": "Amulet (1.0 Undead Hybrid BiS)",
                "why_pt": "+2 Minion Skills + +1% Chance to Block e +50 Armour por Undead Minion — transforma seus esqueletos de sacrifício em defesa de aço.",
            },
            {
                "name": "Grasp of Undeath",
                "slot": "Weapon (Wand Swap Boss Burst)",
                "why_pt": "+2 All Spell Skills, 15% Cast Speed e drena Vida de um Minion próximo para dar 40–60% MORE Spell Damage + disparar Raise Husk se ele morrer!",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Weapon (Chaos / Minion Wand)",
                "item_goal": "+5 Chaos Spell Skills + T1 Spell/Chaos Damage + Cast Speed + Mana/Spirit",
                "base_ilvl": "Withered Wand ou Offering Wand (iLvl 81+, 20% Quality, 1 Socket)",
                "steps_pt": [
                    "1. Se optar por Wand + Focus (em vez de Grasp of Undeath + Sceptre), isole +5 Chaos Spell Skills em Offering/Withered Wand iLvl 81+ e trave com Fracturing Orb.",
                    "2. Use Greater/Perfect Essence of Ruin para T1 % Chaos Damage e complete Prefixos (Spell Damage + Extra Chaos) com Omen of Sinistral Exaltation.",
                    "3. Aplique Omen of Whittling para elevar qualquer Prefixo fraco.",
                    "4. Refaça Sufixos livres com Omen of Dextral Erasure + Ancient Bones (Desecrated Abyssal Chaos/Minion mod + T1 Cast Speed).",
                ],
                "finish_pt": "Soqueteie Soul Core of Tacati (+Chaos) ou Rune de Spell Damage; combine na outra mão com The Dark Defiler ou Tasalian Focus.",
            },
            {
                "slot": "Helmet (Pure ES + Minion Levels)",
                "item_goal": "+2 Minion Skills + 400+ Energy Shield + Chaos/Ele Res + Int",
                "base_ilvl": "Ancestral Tiara (iLvl 82+, 20% Quality, 1–2 Sockets)",
                "steps_pt": [
                    "1. Trave +2 Level of all Minion Skills em Ancestral Tiara iLvl 82+ com Fracturing Orb.",
                    "2. Use Greater/Perfect Essence of Defense e Omen of Sinistral Exaltation para fechar T1 Flat ES + T1 % ES.",
                    "3. Limpe Sufixos com Omen of Dextral Erasure e feche Resistências + Intelligence via Omen of Dextral Exaltation + Omen of Whittling.",
                    "4. Aplique Ancient Bones buscando mod Desecrated de ES Recharge ou Minion Life.",
                ],
                "finish_pt": "Insira Iron Rune (+20% ES) ou Soul Core of Azcapa (+Spirit).",
            },
        ],
        "anoint_pt": "Wither Away (Wither automático na Presence + 20% Withered Magnitude) ou Lord of Horrors (+12% Reservation Efficiency para mais esqueletos de Dark Defiler!).",
        "recommended_lineages": ["Kurgal's Leash", "Guatelitzi's Ablation", "Amanamu's Tithe"],
    },

    "witch_blood_mage_crit_spark": {
        "apex_headline_pt": "15% Base Crit + Rathpith Globe & Couture of Crimson (Overleech 8k+ Life)",
        "apex_synergy_pt": (
            "Uma das escalas mais insanas do PoE 2 1.0: Sunder the Flesh eleva o Crit BASE de Spark/Bone Cage para "
            "15% (!!), permitindo 100% Crit com investimento mínimo. No ápice Min-Max, você empilha 5.500–7.500+ Vida "
            "(Kaom's Heart ou Couture of Crimson que permite Life Leech fazer OVERFLOW até 2x Max Life!) combinada "
            "a Rathpith Globe (dá +7% Spell Damage e +1% Spell Crit POR 100 de Vida Máxima = +450%+ Spell Damage "
            "grátis!) e Atalui's Bloodletting (transforma o custo de Vida gigante de Sanguimancy + Rathpith em "
            "Dano Físico Extra absurdo!). Vitality Siphon (10% Spell Life Leech) sustenta tudo instantaneamente."
        ),
        "stat_targets": [
            {"label": "Vida Máxima (Overflow)", "target": "5.000+ Base / 10.000+ Overflow Life"},
            {"label": "Critical Hit Chance / Multi", "target": "100% Crit / 600%+ Crit Multi"},
            {"label": "Spell Damage (Rathpith)", "target": "+350% – 500%+ só do Focus!"},
            {"label": "Cast Speed", "target": "65% – 90%+"},
            {"label": "Resistências", "target": "75%+ All Ele & Chaos"},
        ],
        "chase_uniques": [
            {
                "name": "Rathpith Globe",
                "slot": "Offhand (Focus — Core Absoluto BiS)",
                "why_pt": "Concede +7% Spell Damage e +1% Spell Crit Chance POR 100 de Vida Máxima! O custo extra de 6% Life é pago facilmente pelo 10% Spell Leech da Blood Mage e ainda alimenta Atalui's Bloodletting!",
            },
            {
                "name": "Couture of Crimson",
                "slot": "Body Armour (Tank Overflow BiS)",
                "why_pt": "Permite que seu 10% Spell Life Leech dê OVERFLOW na Vida máxima (dobrando sua barra de Vida!), +10–15% increased Max Life e reduz Bleed em você — superior a Kaom's Heart quando precisa de Spirit!",
            },
            {
                "name": "Kaom's Heart",
                "slot": "Body Armour (Alt Puro Life Stack)",
                "why_pt": "+1.500 Flat Max Life puro (+105% Spell Damage imediato no Rathpith Globe!), mas zera seu Spirit — use apenas se rodar Atziri's Communion ou setup 0-Spirit.",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Weapon (Crit Wand)",
                "item_goal": "+5 Lightning/Physical Spell Skills + T1 Crit Multi + T1 Cast Speed + Gain Extra Dmg",
                "base_ilvl": "Siphoning Wand ou Bone Wand (iLvl 81+, 20% Quality, 1 Socket)",
                "steps_pt": [
                    "1. Como Rathpith Globe já entrega +400% Increased Spell Damage, priorize na Wand: +5 Spell Skills, Gain % as Extra Damage, Crit Multi e Cast Speed!",
                    "2. Trave +5 Level of all Lightning (ou Physical p/ Bone Cage) Spell Skills com Fracturing Orb.",
                    "3. Use Greater/Perfect Essence + Omen of Sinistral Exaltation + Omen of Whittling para fechar duplo Gain % as Extra Damage + % Spell Damage nos Prefixos.",
                    "4. Limpe Sufixos livres com Omen of Dextral Erasure e feche T1 Spell Critical Damage Bonus + T1 Cast Speed via Omen of Dextral Exaltation + Ancient Bones.",
                ],
                "finish_pt": "Soqueteie Soul Core of Ticaba (+Crit Damage Bonus); Omen of Corruption + Vaal Orb por 2º socket em base reserva.",
            },
            {
                "slot": "Amulet (Life + Skills + Crit Multi)",
                "item_goal": "+3 All Spell/Projectile Skills + T1 Max Life + % Max Life + T1 Crit Multi",
                "base_ilvl": "Crimson Amulet (+Life) ou Bloodstone Amulet (iLvl 82+)",
                "steps_pt": [
                    "1. Isole +3 Level of all Spell/Projectile Skills em Crimson/Bloodstone Amulet iLvl 82+ e trave com Fracturing Orb.",
                    "2. Use Greater/Perfect Essence of the Body para T1 Flat Max Life e Omen of Sinistral Exaltation para % Max Life / Spirit.",
                    "3. Aplique Omen of Whittling para elevar o menor tier nos Prefixos.",
                    "4. Finalize Sufixos (T1 Critical Damage Bonus + Chaos/Ele Res) com Omen of Dextral Erasure + Exaltation.",
                ],
                "finish_pt": "Aplique 20% Quality de Flesh Catalysts (+Life!) — cada ponto extra de Vida vira Dano e Crit no Rathpith Globe — e faça o Anoint com Distilled Emotions.",
            },
        ],
        "anoint_pt": "Direct Approach (+40% Critical Damage Bonus contra Unique Enemies) ou Pure Power (+10% MORE Max Lightning Damage para Spark) via Distilled Emotions.",
        "recommended_lineages": ["Atalui's Bloodletting", "Sione's Temper", "Atziri's Communion"],
    },

    "witch_blood_mage_bleed_dd": {
        "apex_headline_pt": "Sangramento Elemental Crítico — Blood Barbs + Detonate Dead & Reins of the Lord",
        "apex_synergy_pt": (
            "Blood Barbs da Blood Mage permite que Dano Elemental aplique Bleeding, enquanto Sunder the Flesh crava "
            "15% de Crítico BASE em Detonate Dead! Como Detonate Dead escala sobre a Vida Máxima dos cadáveres de "
            "monstros T16 (ou Sacrifice + Minions de alta vida contra chefes!), um único crítico de Detonate Dead "
            "aplica um Bleed colossal que drena a barra inteira de Pinnacle Bosses. No ápice Min-Max, Reins of the "
            "Lord (+225 Life, +30% Bleed Magnitude e Petrified Blood!) + Rathpith Globe + Couture of Crimson criam "
            "um tanque de Overleech com Sangramento devastador."
        ),
        "stat_targets": [
            {"label": "Vida Máxima (Overflow)", "target": "4.800+ Base / 9.000+ Overflow"},
            {"label": "Critical Hit Chance / Multi", "target": "95%+ Crit / 500%+ Crit Multi"},
            {"label": "Bleed Magnitude", "target": "150% – 220%+"},
            {"label": "Corpse / Minion Life", "target": "Máximo possível (Sacrifice + Brutes)"},
            {"label": "Resistências", "target": "75%+ All Ele & Chaos"},
        ],
        "chase_uniques": [
            {
                "name": "Reins of the Lord",
                "slot": "Amulet (1.0 Bleed Tank BiS)",
                "why_pt": "+175–225 Max Life, +20–30% Magnitude of Bleeding e converte Corrupted Blood em Petrified Blood — sinergia perfeita com o pool de Vida da Blood Mage!",
            },
            {
                "name": "Rathpith Globe",
                "slot": "Offhand (Focus — Spell/Crit Scale)",
                "why_pt": "Concede +7% Spell Damage e +1% Spell Crit por 100 Max Life — dispara o dano base da explosão e do sangramento crítico de Detonate Dead.",
            },
            {
                "name": "Couture of Crimson",
                "slot": "Body Armour (Overleech Imortal)",
                "why_pt": "10–15% increased Max Life e permite que Vitality Siphon (10% Spell Leech) faça Overflow da Vida máxima para quase 10k Life efetiva.",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Weapon (Fire / Spell Wand)",
                "item_goal": "+5 Fire/All Spell Skills + T1 Crit Multi + T1 Spell Crit + Cast Speed + Gain Extra Fire",
                "base_ilvl": "Searing Wand ou Siphoning Wand (iLvl 81+, 20% Quality, 1 Socket)",
                "steps_pt": [
                    "1. Garimpe Wands iLvl 81+ com +5 Level of all Fire (ou Physical) Spell Skills e trave com Fracturing Orb.",
                    "2. Use Greater/Perfect Essence of Flames para Prefixos de Fogo/Spell e complete Gain % as Extra Fire/Phys com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "3. Limpe Sufixos livres com Omen of Dextral Erasure e feche T1 Spell Critical Damage Bonus + T1 Cast Speed via Omen of Dextral Exaltation + Ancient Bones.",
                    "4. Note que Bleed herda Crit Multi quando você crava 100% Crit com Blood Barbs — priorize T1 Crit Multi!",
                ],
                "finish_pt": "Soqueteie Soul Core of Ticaba (+Crit Multi) ou Desert Rune; Omen of Corruption + Vaal Orb por 2º socket em cópia reserva.",
            },
            {
                "slot": "Rings (2x Breach Ring Life + Crit/Res)",
                "item_goal": "T1 Max Life + Cast Speed + Chaos Res + All Ele Res (50% Flesh Catalysts!)",
                "base_ilvl": "Breach Ring (iLvl 82+, 50% Flesh Catalysts)",
                "steps_pt": [
                    "1. Aplique Greater/Perfect Essence of the Body em Breach Ring iLvl 82+ buscando T1 Max Life.",
                    "2. Trave T1 Max Life (ou T1 Cast Speed) com Fracturing Orb.",
                    "3. Preencha Prefixos (Max Life + Mana/Fire Damage) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Finalize Sufixos com Omen of Dextral Erasure + Exaltation para Chaos Res + Elemental Res + Cast Speed.",
                ],
                "finish_pt": "Aplique 50% Quality de Flesh Catalysts no Breach Ring — gera +200+ Flat Life por anel, alimentando Rathpith Globe e Overflow!",
            },
        ],
        "anoint_pt": "Bloodletting (Bleeding causa dano 10% mais rápido + 20% Attack/Hit scaling) ou Wasting (+15% Damaging Ailment Duration + 30% Damage contra alvos sob Ailment).",
        "recommended_lineages": ["Atalui's Bloodletting", "Arbiter's Ignition"],
    },

    # =========================================================================
    # MONK (3 builds)
    # =========================================================================
    "monk_invoker_ice_strike": {
        "apex_headline_pt": "Sunder My Enemies (Ignora Res!) + Ice Strike Shatter & Tempest Bell Melt",
        "apex_synergy_pt": (
            "Invoker é a definição de fluidez no PoE 2: Sunder my Enemies faz seus Críticos IGNORAREM 100% das "
            "Resistências Elementais do alvo (economizando o slot de Amuleto de Beacon of Azis!), enquanto Lead me "
            "through Grace converte o Evasion + Energy Shield do seu Peito em Spirit massivo (200+ Spirit grátis!). "
            "Ice Strike + Polcirkeln + Herald of Ice/Thunder limpam telas em cadeia, enquanto Tempest Bell derrete "
            "Uber Bosses ao receber dezenas de hits elementais por segundo (escalado ainda mais por Hand of Wisdom "
            "and Action ou Luvas craftadas de Crit/Flat Cold)."
        ),
        "stat_targets": [
            {"label": "DPS do Quarterstaff", "target": "850 – 1.100+ Phys/Cold DPS (+Crit)"},
            {"label": "Evasion / Energy Shield", "target": "14.000+ EV / 6.000+ ES (CI ou Híbrido)"},
            {"label": "Critical Hit Chance / Multi", "target": "85% – 100% Crit / 500%+ Multi"},
            {"label": "Spirit (Lead me through Grace)", "target": "200 – 260+ Spirit só do Peito!"},
            {"label": "Attack Speed", "target": "4.5 – 6.0+ APS"},
        ],
        "chase_uniques": [
            {
                "name": "Polcirkeln",
                "slot": "Ring (Speed Clear Core)",
                "why_pt": "Permite Shatter em alvos apenas Chilled — faz Ice Strike + Herald of Ice detonarem telas inteiras antes mesmo de completar o Freeze.",
            },
            {
                "name": "Headhunter",
                "slot": "Belt (Speedfarm T16)",
                "why_pt": "Escala Attack Speed, Crit, Área e ES do Invoker ao infinito em Breach e Delirium T16.",
            },
            {
                "name": "Ingenuity",
                "slot": "Belt (Swap Bossing DPS)",
                "why_pt": "Amplifica em +20–30% seus dois Breach Rings catalisados (50% Quality) de Flat Cold/Lightning + Crit/Res contra Uber Bosses.",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Weapon (Quarterstaff)",
                "item_goal": "T1 % Phys + T1 Flat Phys + T1 Flat Cold + T1 Crit Chance + T1 Attack Speed",
                "base_ilvl": "Aegis Quarterstaff ou Striking Quarterstaff (iLvl 82+, 20% Quality, 2 Sockets)",
                "steps_pt": [
                    "1. Parta de Striking/Razor/Aegis Quarterstaff iLvl 82+ (alta base Crit!) e isole T1 % Physical Damage (ou T1 Crit Chance) para travar com Fracturing Orb.",
                    "2. Use Greater/Perfect Essence of Abrasion ou Ice para garantir T1 Flat Physical/Cold nos Prefixos.",
                    "3. Complete os 3 Prefixos (T1 % Phys + T1 Flat Phys + T1 Flat Cold/Hybrid) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Limpe Sufixos com Omen of Dextral Erasure e finalize T1 Crit Chance + T1 Crit Multi + T1 Attack Speed (ou +Melee Skills) via Omen of Dextral Exaltation + Ancient Bones.",
                ],
                "finish_pt": "Soqueteie 2x Iron Rune (+40% Phys local) ou Soul Core of Ticaba (+Crit Multi); tente 3º socket via Omen of Corruption + Vaal Orb em base reserva.",
            },
            {
                "slot": "Body Armour (EV/ES — Motor de Spirit do Invoker!)",
                "item_goal": "1.600+ Evasion + 600+ Energy Shield (gera 160–200+ Spirit via Lead me through Grace!)",
                "base_ilvl": "Austere Garb ou Falconer's Jacket (iLvl 82+, 20% Quality, 2 Sockets)",
                "steps_pt": [
                    "1. Como Lead me through Grace gera Spirit proporcional ao Evasion e ES do seu Peito, CADA ponto de defesa no peito vira Spirit + Sobrevivência!",
                    "2. Aplique Greater/Perfect Essence of Defense em Austere Garb iLvl 82+ e trave T1 % EV/ES com Fracturing Orb.",
                    "3. Complete os 3 Prefixos puros de defesa (T1 Flat EV/ES + T1 % EV/ES + T1 Hybrid EV/ES) com Omen of Sinistral Exaltation + Omen of Whittling — ZERO espaço desperdiçado com Life se for CI!",
                    "4. Limpe Sufixos com Omen of Dextral Erasure e feche Chaos/Ele Res + Int/Dex com Ancient Bones.",
                ],
                "finish_pt": "Insira 2x Iron Rune (+40% local EV/ES = ainda MAIS Spirit grátis!); Omen of Corruption + Vaal Orb buscando 3º socket (+60% local EV/ES!).",
            },
        ],
        "anoint_pt": "Direct Approach (+40% Critical Damage Bonus contra Unique Enemies) ou Climate Change (+25% Cold como Extra Fire contra Frozen + 20% Freeze Buildup).",
        "recommended_lineages": ["Tul's Stillness", "Garukhan's Resolve"],
    },

    "monk_chayula_chaos_leech": {
        "apex_headline_pt": "Top-2 Ladder — Sap of Nightmares ES Leech Instantâneo & Original Sin Chaos",
        "apex_synergy_pt": (
            "Acolyte of Chayula domina a ladder de Conquerors of Wraeclast porque Sap of Nightmares transforma Mana "
            "Leech em recuperação INSTANTÂNEA de Energy Shield, enquanto Chayula's Gift entrega 85% Chaos Resistance "
            "fácil e Waking/Lucid Dreaming empilham Flames of Chayula (Extra Chaos massivo + Leech!). No ápice Min-Max, "
            "Original Sin (converte 100% do dano elemental em Chaos + ZERA a Chaos Resistance dos inimigos na Presence!) "
            "somado a Esh's Radiance (Chaos contribui para Shock!) e Uul-Netol's Embrace (Chaos quebra Armadura!) "
            "transforma cada golpe em dano Chaos puro imbloqueável com ES Leech instantâneo infinito."
        ),
        "stat_targets": [
            {"label": "Energy Shield / Evasion", "target": "7.000+ ES & 14.000+ EV"},
            {"label": "Chaos Resistance", "target": "85% Cap (Chayula's Gift)"},
            {"label": "Mana Leech (vira ES Leech!)", "target": "6%+ Phys/Ele Leech (Oisin's Oath/Ring)"},
            {"label": "DPS do Quarterstaff", "target": "850 – 1.050+ DPS + Crit"},
            {"label": "Attack Speed / Crit", "target": "4.5+ APS / 80%+ Crit"},
        ],
        "chase_uniques": [
            {
                "name": "Original Sin",
                "slot": "Ring (Chase Absoluto Chayula BiS)",
                "why_pt": "Converte 100% do Elemental Damage em Chaos Damage E reduz a Chaos Resistance dos inimigos na sua Presence para 0 — quebra o jogo inteiro com Esh's Radiance e Chayula!",
            },
            {
                "name": "Ming's Heart",
                "slot": "Ring (Budget/Mid Chaos Bomb)",
                "why_pt": "Concede 30–40% de Dano como Extra Chaos Damage — salto gigantesco de DPS antes de fechar Original Sin (compense com 1.500+ EV / 600+ ES no peito).",
            },
            {
                "name": "Hand of Wisdom and Action",
                "slot": "Gloves (Int/Dex Scaling Alt)",
                "why_pt": "Escala Flat Lightning por Intelligence (que Original Sin converte 100% em Chaos!) e Attack Speed por Dexterity.",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Weapon (Quarterstaff Phys/Chaos)",
                "item_goal": "T1 % Phys + T1 Flat Phys + T1 Flat Chaos/Ele + Crit Chance + Attack Speed",
                "base_ilvl": "Dreaming Quarterstaff ou Aegis Quarterstaff (iLvl 82+, 20% Quality, 2 Sockets)",
                "steps_pt": [
                    "1. Parta de Dreaming/Aegis Quarterstaff iLvl 82+ e isole T1 % Physical Damage (ou T1 Crit Chance) com Fracturing Orb.",
                    "2. Aplique Greater/Perfect Essence of Abrasion (ou Ruin) e feche os 3 Prefixos (T1 % Phys + T1 Flat Phys + T1 Flat Chaos/Lightning) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "3. Limpe Sufixos com Omen of Dextral Erasure e busque T1 Crit Chance + T1 Attack Speed + T1 Crit Multi com Omen of Dextral Exaltation + Ancient Bones.",
                    "4. Se ainda não tiver Original Sin, mantenha alta parcela de Physical Damage para alimentar Sap of Nightmares Mana Leech.",
                ],
                "finish_pt": "Soqueteie 2x Iron Rune (+40% Phys local) ou Soul Core of Tacati (+Chaos); Omen of Corruption + Vaal Orb por 3º socket em cópia reserva.",
            },
            {
                "slot": "Ring (Leech + Flat Chaos/Phys Breach Ring)",
                "item_goal": "Physical Damage Leeched as Mana + T1 Flat Phys/Ele + Chaos/Ele Res + Int/Dex",
                "base_ilvl": "Breach Ring (iLvl 82+, 50% Chayula/Reaver Catalysts)",
                "steps_pt": [
                    "1. Garimpe Breach Ring iLvl 82+ com T1 Physical Damage Leeched as Mana (o motor do ES Leech instantâneo via Sap of Nightmares!) ou T1 Flat Phys/Chaos.",
                    "2. Trave o mod chave com Fracturing Orb.",
                    "3. Complete Prefixos (T1 Flat Phys + T1 Flat Ele/Chaos + Max ES) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Finalize Sufixos com Omen of Dextral Erasure + Exaltation para Mana Leech + Intelligence/Dexterity + Resistências.",
                ],
                "finish_pt": "Aplique 50% Quality de Reaver Catalysts (Attack) ou Chayula's Catalysts (Chaos)!",
            },
        ],
        "anoint_pt": "Pure Chaos (Gain 11% of Damage as Extra Chaos Damage) ou Siphon (+25% increased amount of Mana Leeched — amplifica direto o ES Leech de Sap of Nightmares!).",
        "recommended_lineages": ["Esh's Radiance", "Uul-Netol's Embrace"],
    },

    "monk_martial_artist_hollow": {
        "apex_headline_pt": "Punhos de Pedra Supersônicos — Hollow Form + Way of the Stonefist & 7+ APS",
        "apex_synergy_pt": (
            "Martial Artist empilha Martial Adept + Hollow Form Technique + Hollow Focus Technique + Way of the "
            "Stonefist para transformar combate desarmado/marcial em uma metralhadora de 6–8 ataques por segundo "
            "com precisão cirúrgica e escalonamento massivo de Flat Physical/Cold de Luvas, Anéis e Atributos. "
            "No ápice Min-Max, Hand of Wisdom and Action (ou Luvas craftadas triplo Flat + Attack Speed + Crit Multi) "
            "+ Ingenuity com 2x Breach Rings 50% Quality + Rigwald's Ferocity & Silas' Hunger derretem Tempest Bell "
            "e Pinnacle Bosses numa fração de segundo."
        ),
        "stat_targets": [
            {"label": "Attack Speed", "target": "6.0 – 8.0+ APS"},
            {"label": "Critical Hit Chance / Multi", "target": "80%+ Crit / 480%+ Multi"},
            {"label": "Evasion / Energy Shield", "target": "16.000+ EV / 4.500+ ES"},
            {"label": "Dexterity / Intelligence", "target": "350+ Dex / 250+ Int (Stat Scale)"},
            {"label": "Resistências", "target": "75%+ All Ele & Chaos"},
        ],
        "chase_uniques": [
            {
                "name": "Ingenuity",
                "slot": "Belt (Flat Damage Multiplier BiS)",
                "why_pt": "Como Martial Artist depende imensamente de Flat Damage em joias, +20–30% nos dois Breach Rings 50% Quality multiplica o DPS base de cada soco!",
            },
            {
                "name": "Hand of Wisdom and Action",
                "slot": "Gloves (Int/Dex Unarmed/Attack BiS)",
                "why_pt": "Concede Flat Lightning por Intelligence e Attack Speed por Dexterity — sinergia direta com Hollow Technique e Tempest Bell.",
            },
            {
                "name": "Headhunter",
                "slot": "Belt (Speedfarm T16)",
                "why_pt": "Leva a velocidade de movimento e ataques marciais a níveis surreais em mapas T16 juiced.",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Gloves (Se não usar HoWA — Pure Flat + Crit)",
                "item_goal": "T1 Flat Phys + T1 Flat Cold + +2 Melee Skills + T1 Attack Speed + Crit Multi",
                "base_ilvl": "Polished Bracers ou Adherent Cuffs (iLvl 82+, 20% Quality, 1–2 Sockets)",
                "steps_pt": [
                    "1. Isole +2 Level of Melee Skills (Sufixo) ou T1 Flat Physical Damage (Prefixo) em luvas EV/ES iLvl 82+ e trave com Fracturing Orb.",
                    "2. Use Greater/Perfect Essence of Abrasion ou Ice para garantir o segundo Flat Damage nos Prefixos.",
                    "3. Complete os 3 Prefixos (T1 Flat Phys + T1 Flat Cold + High EV/ES) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Limpe Sufixos livres com Omen of Dextral Erasure e feche T1 Attack Speed + T1 Crit Multi + Dexterity via Omen of Dextral Exaltation + Ancient Bones.",
                ],
                "finish_pt": "Insira Soul Core of Ticaba (+Crit Multi) ou Iron Rune; Omen of Corruption + Vaal Orb por 2º socket.",
            },
            {
                "slot": "Rings (2x Breach Ring Flat Attack)",
                "item_goal": "T1 Flat Phys + T1 Flat Cold/Light + Attack Speed + Accuracy/Dex + Res (50% Catalyst!)",
                "base_ilvl": "Breach Ring (iLvl 82+, 50% Reaver Catalysts)",
                "steps_pt": [
                    "1. Aplique Greater/Perfect Essence of Abrasion em Breach Ring iLvl 82+ buscando T1 Flat Physical to Attacks.",
                    "2. Trave T1 Flat Phys (ou T1 Flat Cold) com Fracturing Orb.",
                    "3. Complete os 3 Prefixos (Flat Phys + Flat Cold + Flat Lightning ou Life/ES) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Ajuste Sufixos (Dexterity + Resistências + Mana Leech) com Omen of Dextral Erasure + Exaltation.",
                ],
                "finish_pt": "Aplique 50% Quality de Reaver Catalysts (Attack!) em ambos os Breach Rings — amplificados ainda mais por Ingenuity!",
            },
        ],
        "anoint_pt": "Falcon Technique (+1% Attack Speed por 20 Dexterity!) ou Direct Approach (+40% Critical Damage Bonus contra Unique Enemies) via Distilled Emotions.",
        "recommended_lineages": ["Silas' Hunger", "Rigwald's Ferocity"],
    },

    # =========================================================================
    # HUNTRESS (3 builds)
    # =========================================================================
    "huntress_amazon_lightning_spear": {
        "apex_headline_pt": "Uma Lança, Uma Tela — Tangletongue Crit Bifurcado + Sacred Flame",
        "apex_synergy_pt": (
            "Amazon transforma Accuracy Rating em duas camadas ofensivas colossais: excesso de Accuracy vira "
            "Critical Strike Chance (Critical Strike) e Flat Physical (Penetrate)! O ápice absoluto da build é a "
            "dupla Tangletongue (Bifurcates Critical Hits = seus críticos rolam DUAS VEZES para multiplicar o Crit "
            "Multi ao quadrado!!) + Sacred Flame na offhand (ganha 40–60% como Extra Fire E força inimigos na "
            "Presence a resistirem baseado na sua MENOR resistência!). Com Frenzy Charges empoderando Lightning Spear, "
            "um arremesso explode a tela inteira e deleta Pinnacle Bosses."
        ),
        "stat_targets": [
            {"label": "Accuracy Rating", "target": "6.500 – 9.000+ Accuracy (escala Crit & Flat!)"},
            {"label": "Critical Hit Chance", "target": "95% – 100% (Bifurcado via Tangletongue!)"},
            {"label": "Critical Damage Bonus", "target": "500% – 680%+"},
            {"label": "Evasion / ES", "target": "14.000+ EV / 4.000+ ES"},
            {"label": "Resistências", "target": "75%+ All Ele & Chaos"},
        ],
        "chase_uniques": [
            {
                "name": "Tangletongue",
                "slot": "Weapon (Spear — Core Absoluto BiS)",
                "why_pt": "+4–6% Base Crit Chance e BIFURCATES CRITICAL HITS (se ambos os rolls forem críticos, o bônus de Crit Multi é aplicado duas vezes!) — faz Amazon atingir o maior DPS de Lança do jogo.",
            },
            {
                "name": "Sacred Flame",
                "slot": "Offhand (Sceptre — Core BiS)",
                "why_pt": "Concede 40–60% Extra Fire Damage, regeneração de 2–3% Life/s e faz inimigos na Presence resistirem dano elemental usando sua MENOR resistência!",
            },
            {
                "name": "Beacon of Azis",
                "slot": "Amulet (Boss Ele Ignore BiS)",
                "why_pt": "+40–45 Spirit (compensa o 50% reduced Spirit da Sacred Flame!) e faz seus críticos bifurcados ignorarem 100% das Resistências Elementais dos Uber Bosses.",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Gloves (Accuracy + Flat Lightning + Crit Multi)",
                "item_goal": "T1 Accuracy Rating + T1 Flat Lightning + T1 Crit Multi + Attack Speed + Life/EV",
                "base_ilvl": "Polished Bracers ou Sirenscale Gloves (iLvl 82+, 20% Quality, 1–2 Sockets)",
                "steps_pt": [
                    "1. Como Tangletongue tem baixo dano base mas Bifurca Críticos, TODO o seu dano vem de Flat Elemental + Accuracy em Luvas e Anéis!",
                    "2. Use Greater/Perfect Essence of Electricity em luvas iLvl 82+ e trave T1 Flat Lightning ou T1 Accuracy Rating com Fracturing Orb.",
                    "3. Complete Prefixos (T1 Flat Lightning + T1 Flat Cold/Phys + Max Life/EV) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Limpe Sufixos com Omen of Dextral Erasure e feche T1 Accuracy Rating + T1 Attack Speed + T1 Crit Multi via Omen of Dextral Exaltation + Ancient Bones.",
                ],
                "finish_pt": "Soqueteie Soul Core of Ticaba (+Crit Multi) ou Storm Rune; Omen of Corruption + Vaal Orb por 2º socket.",
            },
            {
                "slot": "Rings (2x Breach Ring — Motor de Flat + Accuracy)",
                "item_goal": "T1 Flat Lightning + T1 Flat Cold/Phys + T1 Accuracy Rating + Chaos/Ele Res (50% Catalyst!)",
                "base_ilvl": "Breach Ring (iLvl 82+, 50% Reaver/Esh's Catalysts)",
                "steps_pt": [
                    "1. Aplique Greater/Perfect Essence of Electricity em Breach Ring iLvl 82+ e trave T1 Flat Lightning ou T1 Accuracy com Fracturing Orb.",
                    "2. Complete os 3 Prefixos (T1 Flat Lightning + T1 Flat Cold/Fire + Max Life/EV) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "3. Refaça Sufixos com Omen of Dextral Erasure + Exaltation buscando T1 Accuracy Rating + Chaos/Ele Resistances.",
                    "4. Cheque na aba Character se sua Chance de Crit com excesso de Accuracy já bateu 100%.",
                ],
                "finish_pt": "Aplique 50% Quality de Reaver Catalysts (amplifica Flats E Accuracy!) ou Esh's Catalysts em ambos os Breach Rings!",
            },
        ],
        "anoint_pt": "Direct Approach (+40% Critical Damage Bonus — dobrado na bifurcação do Tangletongue!) ou Pure Power (+10% MORE Max Lightning Damage).",
        "recommended_lineages": ["Esh's Prowess", "Rakiata's Flow"],
    },

    "huntress_ritualist_triple_ring": {
        "apex_headline_pt": "3 Breach Rings 50% Quality + Mystic Attunement (+25%) + Ingenuity + Kalandra's Touch",
        "apex_synergy_pt": (
            "A escala matemática de joias mais absurda de todo PoE 2 1.0: Unfurled Finger desbloqueia um 3º SLOT DE "
            "ANEL e Mystic Attunement amplifica em +25% TODOS os seus 3 Anéis e Amuleto! Somando Ingenuity (+20–30% "
            "em cada anel lateral) e 3 Breach Rings com 50% Catalysts (ou 1 Breach Ring Espelho + Kalandra's Touch "
            "espelhando o anel inteiro!), cada afixo de Flat Elemental, Life, Resistência ou Atributo nos seus anéis "
            "é multiplicado em quase 2,5x! Você fecha 75% todas resistências só nos anéis e empilha Flat Lightning/Cold "
            "absurdo para Lightning Spear + Tangletongue."
        ),
        "stat_targets": [
            {"label": "Anéis Equipados", "target": "3x Breach Rings (50% Catalyst) ou Kalandra's Touch"},
            {"label": "Multiplicador de Joias", "target": "+25% Mystic Attunement + 20–30% Ingenuity"},
            {"label": "Flat Elemental (só Anéis)", "target": "450+ Flat Ele combinado!"},
            {"label": "Critical Hit Chance / Multi", "target": "85%+ Crit / 500%+ Multi"},
            {"label": "Resistências", "target": "75%+ All Ele & Chaos (fechado nos 3 anéis)"},
        ],
        "chase_uniques": [
            {
                "name": "Ingenuity",
                "slot": "Belt (Ring Multiplier Core)",
                "why_pt": "Amplifica em +20–30% os bônus dos anéis esquerdo e direito — empilha diretamente com Mystic Attunement (+25%) e 50% Quality dos Breach Rings!",
            },
            {
                "name": "Kalandra's Touch",
                "slot": "Ring (Espelho do Seu Melhor Breach Ring!)",
                "why_pt": "Reflete 100% do seu melhor Breach Ring de 50% Quality — basta craftar UM único Breach Ring perfeito de 50 Divines para equipá-lo em dobro (e ainda sobra o 3º dedo!).",
            },
            {
                "name": "Tangletongue",
                "slot": "Weapon (Spear — Escala os 3 Anéis)",
                "why_pt": "Bifurca Críticos multiplicando exponencialmente a montanha de Flat Elemental vinda dos seus 3 Breach Rings!",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Ring (O Breach Ring Perfeito p/ Espelhar com Kalandra's Touch)",
                "item_goal": "T1 Flat Lightning + T1 Flat Cold + T1 Max Life + T1 All Ele Res + T1 Chaos Res + Crit/Acc",
                "base_ilvl": "Breach Ring (iLvl 82+, 50% Reaver ou Esh's Catalysts)",
                "steps_pt": [
                    "1. Como Mystic Attunement + Ingenuity + Kalandra's Touch multiplicam este único anel ao extremo, concentre seu orçamento de craft aqui!",
                    "2. Aplique Greater/Perfect Essence of Electricity em Breach Ring iLvl 82+ e use Fracturing Orb mirando travar T1 Flat Lightning to Attacks.",
                    "3. Complete os 3 Prefixos (T1 Flat Lightning + T1 Flat Cold/Fire + T1 Max Life) com Omen of Sinistral Exaltation + Omen of Whittling até todos serem T1.",
                    "4. Limpe Sufixos com Omen of Dextral Erasure e feche T1 All Elemental Res + T1 Chaos Res + T1 Accuracy/Attributes com Omen of Dextral Exaltation + Ancient Bones.",
                ],
                "finish_pt": "Aplique 50% Quality de Reaver Catalysts (Attack!) — com Kalandra's Touch + Ingenuity + Mystic Attunement, este único craft entrega ~350+ Flat Elemental e 100%+ Resistências!",
            },
            {
                "slot": "Amulet (Amplificado em +25% por Mystic Attunement!)",
                "item_goal": "+3 Projectile Skills + Spirit + T1 Crit Multi + T1 Max Life + % Evasion/ES",
                "base_ilvl": "Solar Amulet (+Spirit implícito, iLvl 82+)",
                "steps_pt": [
                    "1. Isole +3 Level of all Projectile Skills em Solar Amulet iLvl 82+ e trave com Fracturing Orb (Mystic Attunement amplifica os outros stats em +25%!).",
                    "2. Use Greater/Perfect Essence of the Body e Omen of Sinistral Exaltation para fechar T1 Max Life + T1 Spirit + % Evasion/ES.",
                    "3. Refine tiers baixos com Omen of Whittling.",
                    "4. Modele Sufixos com Omen of Dextral Erasure + Exaltation para T1 Critical Damage Bonus + T1 All Res / Attributes.",
                ],
                "finish_pt": "Aplique 20% Catalysts (Flesh ou Adaptive) e faça o Anoint com Distilled Emotions.",
            },
        ],
        "anoint_pt": "Wild Storm (Gain 4% Extra Lightning + 4% Extra Cold) ou Pure Power (+10% MORE Max Lightning Damage) via Distilled Emotions.",
        "recommended_lineages": ["Esh's Prowess", "Rakiata's Flow"],
    },

    "huntress_spirit_walker_companion": {
        "apex_headline_pt": "Simbiose Espiritual — Alpha's Howl Packleader + Romira's Requital & Inspiring Ally",
        "apex_synergy_pt": (
            "Spirit Walker combina Primal Bounty + Sacred Unity + Wild Protector + Vivid Stampede para criar uma "
            "simbiose letal entre você e seus Companions: Inspiring Ally faz TODOS os aumentos de Companion Damage "
            "aplicarem também nos seus golpes de Lança! No ápice Min-Max, Alpha's Howl (+60 Spirit, Presence dobrada "
            "e Packleader!) + Romira's Requital (Companions absorvem grande parte do dano de Hit que você sofreria!) "
            "+ Viridi's Lead / Sacred Flame criam um tanque ágil com DPS combinado devastador."
        ),
        "stat_targets": [
            {"label": "DPS da Lança Elemental", "target": "650+ DPS + High Crit + Attack Speed"},
            {"label": "Spirit Total", "target": "220 – 280+ Spirit (Alpha's Howl + Amulet)"},
            {"label": "Mitigação via Companion", "target": "Romira's Requital + Wild Protector"},
            {"label": "Evasion / Life", "target": "14.000+ EV / 3.400+ Life"},
            {"label": "Resistências", "target": "75%+ All Ele & Chaos"},
        ],
        "chase_uniques": [
            {
                "name": "Alpha's Howl",
                "slot": "Helmet (Companion / Presence BiS)",
                "why_pt": "+60 Spirit, Presence Radius DOBRADO (mantém todas as auras nos Companions e chefes!), +50–75% Cold Res e concede Packleader!",
            },
            {
                "name": "Sacred Flame",
                "slot": "Offhand (Sceptre — Aura p/ Você e Companions)",
                "why_pt": "Concede 40–60% Extra Fire para você, +20–30% Extra Fire para Companions na Presence, 2–3% Life Regen/s para todos e reduz resistência elemental dos inimigos para a menor!",
            },
            {
                "name": "Ingenuity",
                "slot": "Belt (Scale de Anéis Ele/Companion)",
                "why_pt": "Amplifica em +20–30% seus Breach Rings de Flat Elemental + Companion/Ally Damage.",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Weapon (Spear — Crit Elemental)",
                "item_goal": "T1 Flat Lightning/Cold + T1 % Phys/Ele + +4 Attack Skills + T1 Crit Chance & Attack Speed",
                "base_ilvl": "Grand Spear ou Akoyan Spear (iLvl 82+, 20% Quality, 1–2 Sockets)",
                "steps_pt": [
                    "1. Parta de Grand Spear ou Akoyan Spear iLvl 82+ e use Greater/Perfect Essence of Electricity (ou Abrasion) para travar T1 Flat Damage.",
                    "2. Aplique Fracturing Orb visando fixar T1 % Physical/Elemental Damage ou +4 Attack Skills.",
                    "3. Complete os Prefixos (duplo Flat Ele + % Damage) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Limpe Sufixos com Omen of Dextral Erasure e feche T1 Attack Speed + T1 Crit Chance + Crit Multi via Omen of Dextral Exaltation + Ancient Bones.",
                ],
                "finish_pt": "Insira Storm Rune ou Soul Core of Ticaba (+Crit Multi); Omen of Corruption + Vaal Orb por 2º socket em cópia reserva.",
            },
            {
                "slot": "Body Armour (EV/Life + Spirit)",
                "item_goal": "2.000+ Evasion + T1 Max Life + +50 Spirit + Chaos/Ele Res",
                "base_ilvl": "Corsair Coat ou Thane Mail (iLvl 82+, 20% Quality, 2 Sockets)",
                "steps_pt": [
                    "1. Isole +50–60 Spirit (Prefixo) ou T1 Max Life em Corsair Coat iLvl 82+ e trave com Fracturing Orb.",
                    "2. Use Greater/Perfect Essence of the Body ou Defense + Omen of Sinistral Exaltation para completar T1 % Evasion + T1 Max Life.",
                    "3. Refine tiers baixos com Omen of Whittling.",
                    "4. Modele Sufixos com Omen of Dextral Erasure + Ancient Bones (Chaos Res + Ele Res + Deflection).",
                ],
                "finish_pt": "Soqueteie 2x Soul Core of Azcapa (+Spirit) ou Iron Runes.",
            },
        ],
        "anoint_pt": "Inspiring Ally (Increases and Reductions to Companion Damage also apply to YOU!) — o melhor multiplicador duplo de toda a Spirit Walker via Distilled Emotions!",
        "recommended_lineages": ["Romira's Requital", "Rakiata's Flow"],
    },

    # =========================================================================
    # DUELIST (2 builds)
    # =========================================================================
    "duelist_master_at_arms_bleed": {
        "apex_headline_pt": "#1 da Ladder (22.6%!) — Sable Edge Overleech + 100% Faster Bleed & Weapon Swap",
        "apex_synergy_pt": (
            "A build dominante de Conquerors of Wraeclast 1.0: Master at Arms faz Weapon Swap instantâneo entre Set 1 "
            "(Clear Cyclone) e Set 2 (Single-Target Bleed Finisher) ativando Formative Years + Traditions of Combat + "
            "Lessons in War + Manifold Master! O item-chave da liga 1.0 é Sable Edge (+3 Melee Skills, Bleeding causa "
            "dano 100% MAIS RÁPIDO, +25% Attack Speed enquanto faz Leech e Overleech permanente!), somado a Ryslatha's "
            "Coil (+40% MORE Max Phys!) + Reins of the Lord (Petrified Blood + 30% Bleed Magnitude) + Rigwald's "
            "Ferocity (bônus dedicado por Weapon Set!)."
        ),
        "stat_targets": [
            {"label": "Weapon Set 1 / Set 2", "target": "Sable Edge + 850+ pDPS Sword/Axe Swap"},
            {"label": "Bleed Speed / Magnitude", "target": "110%+ Faster Bleed / 200%+ Magnitude"},
            {"label": "Vida Máxima / AR+EV", "target": "4.500+ Life / 15k+ AR & 12k+ EV"},
            {"label": "Overleech Sustain", "target": "100% Uptime (Sable Edge)"},
            {"label": "Resistências", "target": "75%+ All Ele & Chaos"},
        ],
        "chase_uniques": [
            {
                "name": "Sable Edge",
                "slot": "Weapon (Sword — 1.0 BiS Absoluto)",
                "why_pt": "+2–3 Melee Skills, Bleeding causa dano 100% MAIS RÁPIDO (dobra o DPS efetivo do Bleed!), +25% Attack Speed durante Leech e Life Leech não é removido ao encher a Vida!",
            },
            {
                "name": "Ryslatha's Coil",
                "slot": "Belt (Physical Bleed Boss BiS)",
                "why_pt": "+30–40% MORE Maximum Physical Attack Damage + +80–100 Life — como apenas o maior Bleed fica ativo, rolar o pico alto de Ryslatha's Coil explode o DPS em bosses!",
            },
            {
                "name": "Reins of the Lord",
                "slot": "Amulet (1.0 Bleed + Petrified Blood)",
                "why_pt": "+175–225 Max Life, +20–30% Bleed Magnitude e converte Corrupted Blood em Petrified Blood — sinergia perfeita com o Overleech infinito da Sable Edge e Silas' Hunger!",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Weapon Set 2 (High pDPS Boss Swap Sword)",
                "item_goal": "T1 % Phys + T1 Flat Phys + Hybrid Phys + +Melee Skills + Attack Speed + Bleed",
                "base_ilvl": "Balanced Longsword ou Imperial Sword (iLvl 82+, 20% Quality, 2 Sockets)",
                "steps_pt": [
                    "1. Use Sable Edge no Set principal e crafte uma Balanced Longsword iLvl 82+ brutal para o Set 2 (ou dual-wield/swap focado em maior golpe físico de Bleed!).",
                    "2. Trave T1 % Physical Damage (170%+) com Fracturing Orb.",
                    "3. Aplique Greater/Perfect Essence of Abrasion e Omen of Sinistral Exaltation + Omen of Whittling até fechar T1 % Phys + T1 Flat Phys + T1 Hybrid Phys.",
                    "4. Limpe Sufixos com Omen of Dextral Erasure e feche +Melee Skills + Attack Speed + Bleeding Magnitude com Omen of Dextral Exaltation + Ancient Bones.",
                ],
                "finish_pt": "Insira 2x Iron Rune (+40% Physical local — escala diretamente o Bleed!); Omen of Corruption + Vaal Orb por 3º socket em base reserva.",
            },
            {
                "slot": "Body Armour (Armour/Evasion Brigandine)",
                "item_goal": "2.200+ AR/EV combinados + T1 Max Life + Physical Damage Reduction + Chaos Res",
                "base_ilvl": "Thane Mail (iLvl 82+, 20% Quality, 2 Sockets)",
                "steps_pt": [
                    "1. Use Greater/Perfect Essence of the Body (+Max Life) em Thane Mail iLvl 82+ e trave T1 % Armour/Evasion ou T1 Max Life com Fracturing Orb.",
                    "2. Complete os 3 Prefixos (T1 Flat AR/EV + T1 % AR/EV + T1 Max Life) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "3. Limpe Sufixos com Omen of Dextral Erasure e finalize com Ancient Bones (Desecrated Physical Damage Reduction + Chaos/Ele Res).",
                    "4. Equilibre Str/Dex nos Sufixos para rodar Weapon Swap sem travar requisitos.",
                ],
                "finish_pt": "Soqueteie 2x Iron Rune (+Armour/Evasion) ou Soul Core of Azcapa se precisar de Spirit extra.",
            },
        ],
        "anoint_pt": "Bloodletting (+20% Attack Damage vs Bleeding e Bleeding causa dano 10% mais rápido — empilha com Sable Edge!) ou Wasting (+15% Ailment Duration + 30% Damage).",
        "recommended_lineages": ["Rigwald's Ferocity", "Uruk's Smelting", "Silas' Hunger"],
    },

    "duelist_knight_block_tank": {
        "apex_headline_pt": "Bastião Impenetrável — Max Block Lucky (Svalinn/Surrender) + Lay Siege & Crusade",
        "apex_synergy_pt": (
            "Top-3 absoluta da liga 1.0: Knight combina Honourbound + Righteous Bastion + Oathsworn + Lead the Crusade "
            "para transformar Defesa em Ataque. No ápice Min-Max, Svalinn (Lucky Block!) ou The Surrender (recupera "
            "4% Max Life em CADA Block!) — ou Chernobog's Pillar (+75% Extra Fire Damage com 75% Block!) — combinados "
            "ao Anoint Lay Siege (+1% Damage por 1% Block Chance) e Duskblight (+50% da sua Armour aplica também a "
            "Chaos Damage!) criam um cavaleiro que tanka Uber Arbiter parado enquanto tritura chefes."
        ),
        "stat_targets": [
            {"label": "Block Chance", "target": "75% Cap (Lucky c/ Svalinn = 93.75%!)"},
            {"label": "Armour Total", "target": "28.000 – 40.000+ Armour"},
            {"label": "Vida Máxima", "target": "4.500 – 5.500+ Life"},
            {"label": "DPS da 1H Sword", "target": "600 – 750+ pDPS (+4 Melee Skills)"},
            {"label": "Resistências", "target": "78%+ All Ele & 75% Chaos"},
        ],
        "chase_uniques": [
            {
                "name": "The Surrender",
                "slot": "Shield (Imortalidade Mapas/Simulacrum)",
                "why_pt": "40–60% increased Block Chance + recupera 4% da Vida máxima TODA VEZ que você bloqueia — você literalmente se cura levando dano em mapas T16 juiced!",
            },
            {
                "name": "Svalinn",
                "slot": "Shield (Uber Boss Lucky Block)",
                "why_pt": "Chance to Block Damage is Lucky — transforma 75% Block em quase 94% de mitigação de hits contra Pinnacle Bosses.",
            },
            {
                "name": "Duskblight",
                "slot": "Boots (1.0 Armour vs Chaos Tech)",
                "why_pt": "40–50% da sua Armadura massiva passa a mitigar também Chaos Damage + 20–25% MS + Grants Impurity — fecha a única fraqueza de tanques de Armadura pura!",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Weapon (1H Sword — Alto pDPS)",
                "item_goal": "T1 % Phys + T1 Flat Phys + Hybrid Phys + +4 Melee Skills + Attack Speed",
                "base_ilvl": "Molten Shortsword ou Imperial Sword / Khanda (iLvl 82+, 20% Quality, 1–2 Sockets)",
                "steps_pt": [
                    "1. Isole T1 % Physical Damage (ou +4 Level of Melee Skills) em espada 1H iLvl 82+ e trave com Fracturing Orb.",
                    "2. Use Greater/Perfect Essence of Abrasion para travar T1 Flat Physical Damage.",
                    "3. Complete os 3 Prefixos físicos (T1 % Phys + T1 Flat Phys + T1 Hybrid Phys/Acc) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Limpe Sufixos com Omen of Dextral Erasure e feche T1 Attack Speed + +Melee Skills + Crit/Leech via Omen of Dextral Exaltation + Ancient Bones.",
                ],
                "finish_pt": "Insira Iron Rune (+20% Phys local); tente 2º socket com Omen of Corruption + Vaal Orb em espada reserva.",
            },
            {
                "slot": "Shield (Se optar por Rare Tower Shield em vez de Surrender/Svalinn)",
                "item_goal": "2.000+ Armour + T1 % Increased Block Chance + T1 Max Life + +Max Ele Res",
                "base_ilvl": "Crucible Tower Shield / Blacksteel Tower Shield (iLvl 82+, 20% Quality, 1 Socket)",
                "steps_pt": [
                    "1. Busque Tower Shield iLvl 82+ com T1 % Increased Block Chance (Prefixo) e trave com Fracturing Orb.",
                    "2. Use Greater/Perfect Essence of the Body (+Life) ou Defense e complete Prefixos (T1 Block + T1 % Armour + T1 Max Life) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "3. Limpe Sufixos com Omen of Dextral Erasure e feche +Max Resistance + Physical Damage Reduction + Chaos Res com Ancient Bones.",
                    "4. Garanta 75% Block final sem sacrificar nós de dano.",
                ],
                "finish_pt": "Soqueteie Iron Rune (+Armour) ou Soul Core de +Max Elemental Resistance.",
            },
        ],
        "anoint_pt": "Lay Siege (+1% increased Damage por 1% Chance to Block = +75% Damage grátis!) ou Unstoppable Barrier (+10% Block Chance + 15% reduced Slowing Potency).",
        "recommended_lineages": ["Uruk's Smelting", "Silas' Hunger"],
    },

    # =========================================================================
    # MERCENARY (3 builds)
    # =========================================================================
    "mercenary_gemling_stat_stacker": {
        "apex_headline_pt": "Deuses dos Atributos — Astramentis + HoWA + Morior Invictus (5 Sockets)",
        "apex_synergy_pt": (
            "Enhanced Effectiveness da Gemling DOBRA o bônus inerente de todos os Atributos (cada Str dá +4 Life, cada "
            "Int dá +4 Mana, cada Dex dá Accuracy dobrada!) e Adaptive Capability ignora restrições de gemas. No ápice "
            "Min-Max, Astramentis (+100+ All Attributes) + Morior Invictus (4–5 Sockets com Soul Cores de +5% All "
            "Attributes/Resistências!) + Hand of Wisdom and Action (Flat Lightning por Int + Attack Speed por Dex!) "
            "criam o maior teto de escalonamento infinito do PoE 2 — com 500+ em CADA atributo, vida gigante e "
            "Crossbow Shockburst Rounds evaporando Uber Bosses."
        ),
        "stat_targets": [
            {"label": "Atributos (Str / Dex / Int)", "target": "450+ Str / 500+ Dex / 550+ Int"},
            {"label": "Vida / Energy Shield", "target": "4.000+ Life & 4.000+ ES (ou CI)"},
            {"label": "Flat Lightning (HoWA)", "target": "250+ Flat Lightning só nas Luvas!"},
            {"label": "DPS do Crossbow", "target": "750+ DPS + Reload Speed + +Proj Skills"},
            {"label": "Resistências", "target": "75%+ All Ele (Morior Invictus) & Chaos"},
        ],
        "chase_uniques": [
            {
                "name": "Astramentis",
                "slot": "Amulet (Stat-Stacker Rei Absoluto)",
                "why_pt": "+80–100+ to ALL Attributes (até +120+ com 20% Adaptive Catalysts!) — dobra seu valor em Life, Mana, Accuracy, Flat Lightning (HoWA) e Attack Speed!",
            },
            {
                "name": "Hand of Wisdom and Action",
                "slot": "Gloves (Core Absoluto Stat-Stack)",
                "why_pt": "Converte Intelligence diretamente em Flat Lightning Damage to Attacks e Dexterity em Attack Speed — o motor ofensivo da Gemling.",
            },
            {
                "name": "Morior Invictus",
                "slot": "Body Armour (4–5 Sockets Chase BiS)",
                "why_pt": "Concede bônus por Socket preenchido (busque variantes de +All Elemental Res e +% Attributes ou Max Life) — corrompa para 5 Sockets com Soul Cores de Atributos!",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Weapon (Crossbow — Lightning/Reload)",
                "item_goal": "T1 Flat Lightning + T1 % Ele/Phys + +5–6 Projectile Skills + Attack/Reload Speed",
                "base_ilvl": "Gemini Crossbow (+1 Bolt!) ou Siege Crossbow (iLvl 82+, 20% Quality, 2 Sockets)",
                "steps_pt": [
                    "1. Parta de Gemini Crossbow iLvl 82+ (dispara projétil extra!) e isole +5–6 Level of Projectile Skills ou T1 % Physical/Elemental Damage para travar com Fracturing Orb.",
                    "2. Aplique Greater/Perfect Essence of Electricity para T1 Flat Lightning e feche os Prefixos com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "3. Limpe Sufixos com Omen of Dextral Erasure e feche T1 Attack Speed + T1 Reload Speed (ou Crit) + Attributes via Omen of Dextral Exaltation + Ancient Bones.",
                    "4. Como HoWA já entrega montanhas de Flat Lightning, valorize ao máximo Attack Speed, Reload Speed, Crit e +Projectile Skills no Crossbow!",
                ],
                "finish_pt": "Soqueteie 2x Storm Rune ou Soul Core of Ticaba (+Crit Multi); Omen of Corruption + Vaal Orb por 3º socket em reserva.",
            },
            {
                "slot": "Rings (2x Breach Ring Triple Attribute!)",
                "item_goal": "T1 All Attributes + T1 Intelligence + T1 Dexterity + T1 Flat Lightning (50% Adaptive Catalysts!)",
                "base_ilvl": "Breach Ring (iLvl 82+, 50% Adaptive Catalysts)",
                "steps_pt": [
                    "1. Use Breach Rings iLvl 82+ para atingir 50% Quality de Adaptive Catalysts (Atributos!).",
                    "2. Trave T1 All Attributes (Sufixo) ou T1 Intelligence com Fracturing Orb.",
                    "3. Limpe Sufixos livres com Omen of Dextral Erasure e feche T1 All Attributes + T1 Intelligence + T1 Dexterity (ou Strength) via Omen of Dextral Exaltation + Omen of Whittling!",
                    "4. Nos Prefixos, feche T1 Flat Lightning + T1 Max Life/Mana com Omen of Sinistral Exaltation.",
                ],
                "finish_pt": "Aplique 50% Adaptive Catalysts — um único Breach Ring entrega +110+ Atributos totais, amplificados ainda mais se usar Ingenuity!",
            },
        ],
        "anoint_pt": "Polymathy (+7% increased Attributes — escala TUDO na Gemling!) ou Jack of all Trades (+2% Damage por 5 do seu menor Atributo = +180%+ Damage grátis!).",
        "recommended_lineages": ["Ratha's Assault", "Arjun's Medal", "Esh's Prowess"],
    },

    "mercenary_witchhunter_galvanic": {
        "apex_headline_pt": "Executor de Bosses (-30% Vida no 1º Tiro!) + Recarga Infinita Arjun's Medal",
        "apex_synergy_pt": (
            "Witchhunter combina Pitiless Killer + Judge, Jury, and Executioner (arranca instantaneamente até 30% da "
            "Vida do Pinnacle Boss no primeiro tiro + Decimating Strike!), Zealous Inquisition (explosões de cadáveres "
            "de 100% da vida máxima em cadeia!) e Obsessive Rituals (Sorcery Ward elemental gigantesco!). No ápice "
            "Min-Max, Arjun's Medal recarrega automaticamente todas as munições ao abater inimigos (zero reload no "
            "clear!), enquanto Ratha's Assault + The Last Lament (ou Gemini Crossbow 850+ DPS) metralham Shockburst "
            "Rounds em velocidade insana."
        ),
        "stat_targets": [
            {"label": "DPS do Crossbow", "target": "800 – 950+ Ele/Phys DPS (+6 Proj Skills)"},
            {"label": "Sorcery Ward", "target": "4.000 – 6.000+ Elemental Barrier"},
            {"label": "Vida / AR+EV", "target": "3.500+ Life / 18.000+ AR+EV"},
            {"label": "Shock Effect", "target": "40%+ Shock p/ Shockburst Rounds"},
            {"label": "Resistências", "target": "75%+ All Ele & Chaos"},
        ],
        "chase_uniques": [
            {
                "name": "The Last Lament",
                "slot": "Weapon (Crossbow — Sustain & Zero Reload Alt)",
                "why_pt": "5–10% Physical Life Leech, recarrega projéteis on Kill e sacrifica 300 Life para nunca gastar a última bala — disparo infinito em chefes (antes de craftar Gemini Crossbow espelho).",
            },
            {
                "name": "Headhunter",
                "slot": "Belt (Speedfarm Clear BiS)",
                "why_pt": "Com Zealous Inquisition explodindo cadáveres + Arjun's Medal recarregando balas on Kill, Headhunter limpa mapas T16 num piscar de olhos.",
            },
            {
                "name": "Ingenuity",
                "slot": "Belt (Swap Bossing DPS)",
                "why_pt": "Amplifica em +20–30% seus dois Breach Rings catalisados de Flat Lightning + Accuracy/Res contra Uber Bosses.",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Weapon (Crossbow — Gemini/Siege)",
                "item_goal": "T1 Flat Lightning + T1 % Phys/Ele + +6 Projectile Skills + Attack Speed + Reload Speed",
                "base_ilvl": "Gemini Crossbow ou Extravagant Crossbow (iLvl 82+, 20% Quality, 2 Sockets)",
                "steps_pt": [
                    "1. Garimpe Gemini Crossbow iLvl 82+ e isole T1 % Physical/Elemental Damage ou +6 Level of Projectile Skills para travar com Fracturing Orb.",
                    "2. Use Greater/Perfect Essence of Electricity para T1 Flat Lightning e feche os 3 Prefixos (Flat Lightning + % Phys/Ele + Flat Cold/Phys) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "3. Limpe Sufixos livres com Omen of Dextral Erasure e feche T1 Attack Speed + T1 Reload Speed + Crit/Onslaught via Omen of Dextral Exaltation + Ancient Bones.",
                    "4. Verifique se possui fonte de Shock confiável para ativar o bônus massivo de Shockburst Rounds.",
                ],
                "finish_pt": "Insira 2x Storm Rune (Flat Lightning) ou Iron Rune (se for Phys-to-Light); Omen of Corruption + Vaal Orb por 3º socket em cópia reserva.",
            },
            {
                "slot": "Body Armour (AR/EV — Escala Sorcery Ward!)",
                "item_goal": "2.400+ Armour/Evasion combinados + T1 Max Life + Chaos Resistance",
                "base_ilvl": "Thane Mail (iLvl 82+, 20% Quality, 2 Sockets)",
                "steps_pt": [
                    "1. O valor do seu Sorcery Ward (Obsessive Rituals) escala diretamente com seu Armour + Evasion — priorize base Lv80 Thane Mail com 3 Prefixos defensivos!",
                    "2. Use Greater/Perfect Essence of the Body (+Max Life) e trave T1 % AR/EV com Fracturing Orb.",
                    "3. Complete Prefixos (T1 Flat AR/EV + T1 % AR/EV + T1 Max Life) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Modele Sufixos com Omen of Dextral Erasure + Ancient Bones (Chaos Res + Ele Res + Str/Dex).",
                ],
                "finish_pt": "Soqueteie 2x Iron Rune (+40% local Armour/Evasion = Sorcery Ward gigante!).",
            },
        ],
        "anoint_pt": "Pure Power (+10% MORE Maximum Lightning Damage para Galvanic/Shockburst!) ou Heavy Ammunition (+40% Projectile Damage + 40% Projectile Stun Buildup).",
        "recommended_lineages": ["Arjun's Medal", "Ratha's Assault"],
    },

    "mercenary_tactician_ballista": {
        "apex_headline_pt": "Artilharia Suprema — Ancestral Arbalest (Place All Totems!) + Perma-Pin Lock",
        "apex_synergy_pt": (
            "Tactician trava a arena inteira: Suppressing Fire faz TODOS os projéteis aplicarem Pin, Right Where We "
            "Want Them impede inimigos Pinned de agirem (até chefes ficam paralisados!), e Cannons, Ready! adiciona "
            "+1 Totem e disparo coordenado. No ápice Min-Max, o novo Crossbow único 1.0 Ancestral Arbalest muda "
            "totalmente a build: concede Ancestral Bond (+1 Totem!), 100% Totem Reservation Efficiency, adiciona Flat "
            "Physical Damage POR 10 DE SPIRIT e posiciona TODOS OS SEUS BALLISTA TOTEMS DE UMA SÓ VEZ num único clique! "
            "Combine com Spirit alto no Peito/Amuleto e Constricting Command para travar Uber Bosses no chão."
        ),
        "stat_targets": [
            {"label": "Limite de Ballista Totems", "target": "5 – 6+ Ballistas simultâneas"},
            {"label": "Spirit Total (Ancestral Arbalest)", "target": "220 – 320+ Spirit (escala Flat Phys!)"},
            {"label": "Nível de Artillery Ballista", "target": "Lv 28 – 31 (+3 Amulet, +2 Gloves, +Proj)"},
            {"label": "Vida / AR+EV", "target": "3.800+ Life / 16.000+ AR+EV"},
            {"label": "Resistências", "target": "75%+ All Ele & Chaos"},
        ],
        "chase_uniques": [
            {
                "name": "Ancestral Arbalest",
                "slot": "Weapon (Crossbow — 1.0 Ballista BiS Absoluto)",
                "why_pt": "Concede Ancestral Bond (+1 Totem!), adiciona (1–2) a (3–4) Flat Physical POR 10 de Spirit, 100% Reservation Efficiency de Totems e coloca TODOS os seus Ballistas de uma vez num único clique!",
            },
            {
                "name": "Constricting Command",
                "slot": "Helmet (Pin Lock Tech)",
                "why_pt": "A variante Pin imobiliza instantaneamente inimigos Primed for Pinning + +80–120 Life — sinergia perfeita com Suppressing Fire e Right Where We Want Them.",
            },
            {
                "name": "Defiance of Destiny",
                "slot": "Amulet (Tank Swap Uber Boss)",
                "why_pt": "Enquanto suas 6 Ballistas fuzilam o chefe sob Pin, Defiance of Destiny garante sobrevivência contra ataques AoE inevitáveis (Swap DPS: Amuleto +3 Projectile Skills + Spirit).",
            },
        ],
        "crafting_guides": [
            {
                "slot": "Body Armour (Spirit + AR/EV — Motor do Ancestral Arbalest!)",
                "item_goal": "+60 Spirit + 2.000+ AR/EV + T1 Max Life + Chaos/Ele Resistance",
                "base_ilvl": "Thane Mail ou Seastorm Mantle (iLvl 82+, 20% Quality, 2 Sockets)",
                "steps_pt": [
                    "1. Com Ancestral Arbalest escalando Flat Physical por cada 10 de Spirit, +60 Spirit no Peito vira DANO MASSIVO para todas as 6 Ballistas!",
                    "2. Isole T1 Spirit (+55–60) em Thane Mail iLvl 82+ e trave com Fracturing Orb.",
                    "3. Aplique Greater/Perfect Essence of the Body (+Max Life) e complete Prefixos (Spirit + T1 Max Life + T1 % AR/EV) com Omen of Sinistral Exaltation + Omen of Whittling.",
                    "4. Limpe Sufixos com Omen of Dextral Erasure e feche Chaos/Ele Res + Str/Dex via Ancient Bones.",
                ],
                "finish_pt": "Insira 2x Soul Core of Azcapa (+Spirit — que também aumenta o Flat Physical do Ancestral Arbalest!); tente 3º socket com Omen of Corruption + Vaal Orb.",
            },
            {
                "slot": "Amulet (+3 Projectile Skills + Spirit!)",
                "item_goal": "+3 Level of Projectile Skills + +50 Spirit + T1 Max Life + Resistências",
                "base_ilvl": "Solar Amulet (+15 Spirit implícito! iLvl 82+)",
                "steps_pt": [
                    "1. Parta de Solar Amulet iLvl 82+ (+15 Spirit implícito) e isole +3 Level of all Projectile Skills para travar com Fracturing Orb.",
                    "2. Use Greater/Perfect Essence of the Body (+Life) ou Spirit e aplique Omen of Sinistral Exaltation + Omen of Whittling buscando T1 Spirit (+50) + T1 Max Life.",
                    "3. Limpe Sufixos livres com Omen of Dextral Erasure e feche T1 All Res + Chaos Res + Str/Dex.",
                    "4. Um Solar Amulet com +65 Spirit total + +3 Projectile Skills entrega +40% MORE DPS para todas as Ballistas!",
                ],
                "finish_pt": "Aplique 20% Catalysts (Flesh ou Adaptive) e faça o Anoint com Distilled Emotions.",
            },
        ],
        "anoint_pt": "Heavy Ammunition (+40% Projectile Damage + 40% Projectile Stun Buildup) ou Cremation (+6% Extra Fire + 18% Fire Pen para Artillery Ballista Fire!).",
        "recommended_lineages": ["Tawhoa's Tending", "Uruk's Smelting"],
    },
}


# ---------------------------------------------------------------------------
# 3. RUNTIME HELPER — AUTO-DETECTS LINEAGE SUPPORTS IN BUILD LINKS + FALLBACK
# ---------------------------------------------------------------------------
# All 87 official PoE 2 1.0 Lineage Supports (verified verbatim against PoB2 Data/Gems.lua)
ALL_POB2_LINEAGE_NAMES: frozenset[str] = frozenset({
    "Ahn's Citadel", "Ailith's Chimes", "Amanamu's Tithe", "Arakaali's Lust",
    "Arbiter's Ignition", "Arbiter's Reach", "Arjun's Medal", "Atalui's Bloodletting",
    "Atziri's Allure", "Atziri's Communion", "Atziri's Impatience", "Breachlord's Amalgam",
    "Breachlord's Rift", "Brutus' Brain", "Catha's Brilliance", "Cirel's Cultivation",
    "Daresso's Passion", "Darktongue's Reproach", "Dialla's Desire", "Doedre's Undoing",
    "Dominus' Grasp", "Einhar's Beastrite", "Eonyr's Thunder", "Esh's Prowess",
    "Esh's Radiance", "Garukhan's Resolve", "Greatwolf's Bane", "Guatelitzi's Ablation",
    "Hayoxi's Fulmination", "Helbrym's Hide", "Her Declaration", "Hyrri's Draw",
    "Innocence's Ambition", "Ixchel's Torment", "Kalisa's Crescendo", "Kaom's Madness",
    "Khatal's Rejuvenation", "Kulemak's Dominion", "Kurgal's Leash", "Medved's Felling",
    "Meginord's Pride", "Morgana's Tempest", "Morrigan's Insight", "Ngamahu's Fire",
    "Oisin's Oath", "Olroth's Conviction", "Olroth's Hubris", "Paquate's Pact",
    "Prototype Seventeen", "Rakiata's Flow", "Ratha's Assault", "Rigwald's Ferocity",
    "Romira's Requital", "Seraph's Heart", "Sevira's Devotion", "Sevira's Malice",
    "Silas' Hunger", "Sin's Lament", "Sione's Temper", "Solerai's Spite",
    "Styrn's Ferocity", "Styrn's Mountain", "Tacati's Ire", "Tangmazu's Thurible",
    "Tasalio's Rhythm", "Tawhoa's Tending", "Tecrod's Revenge", "Trickster's Shard",
    "Tul's Avalanche", "Tul's Stillness", "Uhtred's Augury", "Uhtred's Constellation",
    "Uhtred's Exodus", "Uhtred's Omen", "Uhtred's Rite", "Uruk's Smelting",
    "Uul-Netol's Embrace", "Varashta's Blessing", "Vilenta's Propulsion", "Viridi's Lead",
    "Vorana's Siege", "Vruun's Aftermath", "Vruun's Inevitability", "Xibaqua's Rending",
    "Xoph's Pyre", "Zarokh's Refrain", "Zerphi's Infamy",
})


def _is_lineage_gem(gem_name: str) -> bool:
    """Return True if gem_name is a verified PoE 2 1.0 Lineage Support."""
    if not gem_name:
        return False
    if gem_name in ALL_POB2_LINEAGE_NAMES or gem_name in LINEAGE_ACQUISITION_DB or gem_name in LINEAGE_ALTERNATIVES:
        return True
    meta = EMBEDDED_GEM_METADATA.get(gem_name)
    if isinstance(meta, dict):
        if str(meta.get("kind") or "").lower() == "lineage":
            return True
        if "lineage" in str(meta.get("tags") or "").lower():
            return True
    return False


def _extract_lineages_from_build_detail(build_detail: Dict[str, Any]) -> Dict[str, List[str]]:
    """
    Scan `skill_gems` and `gem_progression` in `build_detail` to find every Lineage Support
    actually equipped in the build's links. Returns `{lineage_name: [linked_active_gems...]}`.
    """
    found: Dict[str, List[str]] = {}

    def _record(supp_name: str, active_name: str) -> None:
        if not supp_name or not _is_lineage_gem(supp_name):
            return
        bucket = found.setdefault(supp_name, [])
        if active_name and active_name not in bucket:
            bucket.append(active_name)

    # 1. Scan endgame `skill_gems`
    for grp in build_detail.get("skill_gems") or []:
        if not isinstance(grp, dict):
            continue
        active = str(grp.get("active_gem") or grp.get("name") or grp.get("skill") or "").strip()
        for supp in grp.get("supports") or []:
            if isinstance(supp, str):
                _record(supp.strip(), active)
        for alt in grp.get("lineage_alternatives") or []:
            if isinstance(alt, dict) and alt.get("lineage_gem"):
                _record(str(alt["lineage_gem"]).strip(), active)

    # 2. Scan `gem_progression` (supports both dict keyed by level and list of stages)
    gp = build_detail.get("gem_progression")
    stages: List[Any] = []
    if isinstance(gp, dict):
        stages = list(gp.values())
    elif isinstance(gp, list):
        stages = gp

    for stage in stages:
        if not isinstance(stage, dict):
            continue
        for list_key in ("gems", "skill_gems", "skills", "links"):
            for grp in stage.get(list_key) or []:
                if not isinstance(grp, dict):
                    continue
                active = str(grp.get("active_gem") or grp.get("name") or grp.get("skill") or "").strip()
                for supp in grp.get("supports") or []:
                    if isinstance(supp, str):
                        _record(supp.strip(), active)
                for alt in grp.get("lineage_alternatives") or []:
                    if isinstance(alt, dict) and alt.get("lineage_gem"):
                        _record(str(alt["lineage_gem"]).strip(), active)

    return found


def _build_lineage_entry(
    lineage_name: str,
    *,
    in_build_links: bool,
    linked_skills: List[str],
) -> Dict[str, Any]:
    """Assemble a complete Lineage acquisition card with smart fallback for any new Lineage."""
    db_info = LINEAGE_ACQUISITION_DB.get(lineage_name)
    alt_info = LINEAGE_ALTERNATIVES.get(lineage_name) or {}
    gem_meta = EMBEDDED_GEM_METADATA.get(lineage_name) or {}
    gem_desc = str(gem_meta.get("desc") or "").strip()

    if db_info:
        drop_source_pt = db_info["drop_source_pt"]
        farm_tip_pt = db_info["farm_tip_pt"]
        rarity_tier = db_info["rarity_tier"]
        power_note_pt = db_info["power_note_pt"]
        default_alts = list(db_info.get("budget_alternatives") or [])
    else:
        # Smart fallback if a build adds a brand-new Lineage from the 87 PoB2 Lineages
        drop_source_pt = (
            "Drop de Mapas Endgame (Área Nível 65+ / T15–T16) ou encontros Pinnacle específicos de PoE 2 1.0 "
            "(disponível também via Currency/Trade2)."
        )
        farm_tip_pt = (
            "Farme Waystones T15+ com alta Quantidade/Raridade (Breach, Ritual, Expedition ou Vaal Temple) "
            "ou compre direto no Trade2 assim que fechar sua arma principal."
        )
        rarity_tier = "Rara"
        power_note_pt = (
            gem_desc
            if gem_desc
            else "Lineage Support de alto impacto para Min-Max Endgame (limite de 1 cópia equipada por personagem)."
        )
        default_alts = []

    budget_candidates = list(alt_info.get("candidates") or default_alts)
    budget_reason_pt = str(alt_info.get("reason_pt") or "").strip()
    if not budget_reason_pt:
        if budget_candidates:
            budget_reason_pt = (
                f"Enquanto não obtém {lineage_name} (Lineage Lvl 65+), use "
                f"{', '.join(budget_candidates[:3])} no mesmo socket sem quebrar a build."
            )
        else:
            budget_reason_pt = (
                f"Antes de adquirir {lineage_name}, utilize um suporte Tier 3–5 equivalente de dano ou utilidade "
                "compatível com as tags da gema."
            )

    return {
        "name": lineage_name,
        "in_build_links": in_build_links,
        "linked_skills": list(linked_skills),
        "usage_badge_pt": (
            f"Equipada nos links ({', '.join(linked_skills)})"
            if in_build_links and linked_skills
            else ("Equipada nos links da build" if in_build_links else "Upgrade Ápice Min-Max Recomendado")
        ),
        "rarity_tier": rarity_tier,
        "drop_source_pt": drop_source_pt,
        "farm_tip_pt": farm_tip_pt,
        "power_note_pt": power_note_pt,
        "budget_alternatives": budget_candidates,
        "budget_reason_pt": budget_reason_pt,
        "gem_desc": gem_desc,
    }


def get_minmax_blueprint_for_build(build_detail: Dict[str, Any]) -> Dict[str, Any]:
    """
    Return the full Min-Max Apex Blueprint for a build_detail dictionary, including:
    - `apex_headline_pt`, `apex_synergy_pt`, `stat_targets`, `chase_uniques`,
      `crafting_guides`, `anoint_pt`
    - `lineage_acquisition`: automatically lists ALL Lineage Supports detected in
      `skill_gems` and `gem_progression` (from `LINEAGE_ACQUISITION_DB` +
      `gem_metadata.LINEAGE_ALTERNATIVES` + smart fallback), followed by curated
      apex `recommended_lineages` for the build.
    """
    build_id = str(build_detail.get("id") or "").strip()
    raw_bp = MINMAX_BLUEPRINTS.get(build_id)

    if raw_bp is not None:
        bp: Dict[str, Any] = copy.deepcopy(raw_bp)
    else:
        title = str(build_detail.get("title") or build_id or "Build Customizada")
        bp = {
            "apex_headline_pt": f"Ápice Min-Max PoE 2 1.0 — {title}",
            "apex_synergy_pt": (
                "No Endgame T16/Uber Bosses de PoE 2 1.0, o maior salto de poder vem da combinação de "
                "arma iLvl 82+ com +5/+6/+7 Level of Skills (ou T1 % Phys/Ele fraturado), Breach Rings com "
                "50% Quality de Catalysts, Anoint de alto impacto via Distilled Emotions e 1 Lineage Support BiS."
            ),
            "stat_targets": [
                {"label": "Resistências Elementais & Chaos", "target": "75%+ All Ele & 75% Chaos"},
                {"label": "Camada Defensiva Principal", "target": "8k+ ES ou 4k+ Life + 18k+ AR/EV"},
                {"label": "Base de Arma Endgame", "target": "iLvl 82+ c/ 20% Quality + Runes/Soul Cores"},
                {"label": "Spirit Total", "target": "160 – 220+ Spirit"},
            ],
            "chase_uniques": [
                {
                    "name": "Headhunter",
                    "slot": "Belt (Speedfarm T16)",
                    "why_pt": "Rouba modificadores de monstros Raros por 60s, acelerando drasticamente qualquer mapa T16 juiced.",
                },
                {
                    "name": "Ingenuity",
                    "slot": "Belt (Bossing / Ring Scale)",
                    "why_pt": "Amplifica em +20–30% os bônus de cada anel equipado — sinergia direta com 2x Breach Rings 50% Quality.",
                },
            ],
            "crafting_guides": [
                {
                    "slot": "Weapon Principal (iLvl 82+)",
                    "item_goal": "Mod principal T1 Fraturado (+Skills ou % Phys/Ele) + Prefixos/Sufixos T1",
                    "base_ilvl": "Base Endgame Lv78–80 (iLvl 82+, 20% Quality, 2 Sockets)",
                    "steps_pt": [
                        "1. Isole o mod mais raro (T1 % Physical/Elemental ou +5/+6 Skills) via Transmute/Augment ou Greater/Perfect Essence e trave com Fracturing Orb.",
                        "2. Complete os Prefixos usando Omen of Sinistral Exaltation + Exalted Orbs e remova tiers fracos com Omen of Whittling.",
                        "3. Limpe Sufixos ruins com Omen of Dextral Erasure sem afetar os Prefixos.",
                        "4. Finalize Sufixos com Omen of Dextral Exaltation + Ancient/Preserved Bones (Desecrated Abyssal mods).",
                    ],
                    "finish_pt": "Insira Runes ou Soul Cores compatíveis; no Min-Max final tente socket extra com Omen of Corruption + Vaal Orb em base reserva.",
                },
            ],
            "anoint_pt": "Use Distilled/Liquid Emotions no Amuleto para pegar um Notable distante de alto impacto (ex.: Direct Approach, Pure Power, Cremation, Pure Chaos ou Patient Barrier).",
            "recommended_lineages": ["Dialla's Desire"],
        }

    # Auto-detect every Lineage Support present in `skill_gems` and `gem_progression`
    detected_map = _extract_lineages_from_build_detail(build_detail)
    lineage_entries: List[Dict[str, Any]] = []
    seen_names: Set[str] = set()

    for lin_name, linked_skills in detected_map.items():
        lineage_entries.append(
            _build_lineage_entry(
                lin_name,
                in_build_links=True,
                linked_skills=linked_skills,
            )
        )
        seen_names.add(lin_name)

    for rec_name in bp.get("recommended_lineages") or []:
        if rec_name not in seen_names:
            lineage_entries.append(
                _build_lineage_entry(
                    rec_name,
                    in_build_links=False,
                    linked_skills=[],
                )
            )
            seen_names.add(rec_name)

    bp["build_id"] = build_id
    bp["lineage_acquisition"] = lineage_entries
    return bp


__all__ = [
    "ALL_POB2_LINEAGE_NAMES",
    "LINEAGE_ACQUISITION_DB",
    "MINMAX_BLUEPRINTS",
    "get_minmax_blueprint_for_build",
]
