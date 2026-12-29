import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from waystone_analyzer import (
    analyze_waystone,
    is_waystone_item,
    load_pob_build_defensive_profile,
)


def test_waystone_detection():
    ws = "Item Class: Waystones\nRarity: Rare\nDoom Trail\nWaystone (Tier 10)\n--------\nWaystone Tier: 10\n"
    ring = "Item Class: Rings\nRarity: Rare\nGale Turn\nIron Ring\n--------\n+50 to maximum Life\n"
    assert is_waystone_item(ws) is True
    assert is_waystone_item(ring) is False
    print("[OK] Detecção instantânea de Waystones vs equipamentos normais.")


def test_safe_vs_extreme_waystone_verdicts():
    safe_map = """Item Class: Waystones
Rarity: Rare
Calm Reach
Waystone (Tier 10)
--------
Waystone Tier: 10
Waystone Drop Chance: +120% (augmented)
Item Rarity: +45% (augmented)
Revives Available: 2
--------
Item Level: 75
--------
Area contains 4 additional packs of Undead
Map has 40% increased Magic Monsters
Map has 25% increased number of Rare Monsters
Area contains an additional Rare Chest
"""
    r_safe = analyze_waystone(safe_map)
    assert r_safe["ok"] is True
    assert r_safe["verdict_level"] == "SAFE", f"Esperado SAFE, obteve {r_safe}"
    assert r_safe["danger_score"] < 25
    assert r_safe["waystone_tier"] == 10 and r_safe["waystone_drop_pct"] == 120

    chaos_map = """Item Class: Waystones
Rarity: Rare
Blight Pit
Waystone (Tier 10)
--------
Waystone Tier: 10
Waystone Drop Chance: +310% (augmented)
Item Rarity: +95% (augmented)
Revives Available: 0
--------
Item Level: 76
--------
-12% maximum Player Resistances
Monster Damage Penetrates 25% Elemental Resistances
Monsters deal 38% of Damage as Extra Cold
Monsters have 300% increased Critical Hit Chance
Monsters have 35% increased Attack, Cast and Movement Speed
Players have 60% less Recovery Rate of Life and Energy Shield
--------
Corrupted
"""
    r_ext = analyze_waystone(chaos_map)
    assert r_ext["verdict_level"] == "EXTREME", f"Esperado EXTREME, obteve {r_ext}"
    assert r_ext["danger_score"] == 100
    assert r_ext["extreme_count"] >= 3
    assert len(r_ext["combos"]) >= 3, f"Deveria detectar combos letais: {r_ext['combos']}"
    assert r_ext["corrupted"] is True and r_ext["revives"] == 0

    # Formato avançado PoE2 (Ctrl+Alt+C com { Prefix Modifier } e ranges N(min-max))
    adv_map = """Item Class: Waystones
Rarity: Rare
Foul Spire
Waystone (Tier 12)
--------
Waystone Tier: 12
--------
{ Suffix Modifier (Tier: 1) }
Players are Cursed with Temporal Chains
{ Prefix Modifier (Tier: 1) }
Monsters deal 34(30-40)% of Damage as Extra Chaos
{ Suffix Modifier (Tier: 1) }
Players are Cursed with Elemental Weakness
"""
    fake_profile = {
        "chaos_res": 15.0,
        "fire_overcap": 30.0,
        "cold_overcap": 0.0,
        "light_overcap": 20.0,
        "evasion": 5000.0,
        "es": 1200.0,
        "crit_chance": 45.0,
        "mana_leech": 10.0,
    }
    r_adv = analyze_waystone(adv_map, build_profile=fake_profile)
    assert r_adv["verdict_level"] == "EXTREME"
    assert any("Chaos Res" in a for a in r_adv["build_alerts"]), f"Faltou alerta Chaos Res: {r_adv['build_alerts']}"
    assert any("overcap" in a for a in r_adv["build_alerts"]), f"Faltou alerta overcap Ele Weakness: {r_adv['build_alerts']}"
    print("[OK] Classificação Seguro vs Caos Extremo, Combos Letais, formato Ctrl+Alt+C e Alertas da Build.")


def test_real_assassin_xml_profile_load():
    xml_path = r"C:\Users\glenn\Documents\Path of Building (PoE2)\Builds\assassin.xml"
    if os.path.isfile(xml_path):
        prof = load_pob_build_defensive_profile(xml_path)
        assert prof is not None and prof["level"] >= 50
        print(f"[OK] Perfil defensivo real carregado de assassin.xml (Lvl {prof['level']}, ChaosRes {prof['chaos_res']:.0f}%, Eva {prof['evasion']:.0f}).")


if __name__ == "__main__":
    test_waystone_detection()
    test_safe_vs_extreme_waystone_verdicts()
    test_real_assassin_xml_profile_load()
    print("=== TODOS OS TESTES DO WAYSTONE ANALYZER PASSARAM ===")
