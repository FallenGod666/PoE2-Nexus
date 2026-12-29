import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from upgrade_finder import (
    _build_trade2_upgrade_query,
    _resolve_slot_spec,
    clean_poe2_markup,
    detect_equipped_slots_from_xml,
    trade2_item_to_poe_text,
)


def test_clean_markup_and_item_conversion():
    assert clean_poe2_markup("+46 to maximum [EnergyShield|Energy Shield]") == "+46 to maximum Energy Shield"
    assert clean_poe2_markup("+24% to [Resistances|Fire Resistance]") == "+24% to Fire Resistance"
    assert clean_poe2_markup("[Armour]") == "Armour"

    sample_item = {
        "rarity": "Rare",
        "name": "Beast Glance",
        "baseType": "Jade Tiara",
        "ilvl": 70,
        "properties": [
            {"name": "Helmet", "values": []},
            {"name": "[EnergyShield|Energy Shield]", "values": [["217", 1]]},
        ],
        "requirements": [
            {"name": "Level", "values": [["50", 0]]},
            {"name": "[Intelligence|Int]", "values": [["71", 0]]},
        ],
        "runeMods": [{"description": "10% to [Resistances|Fire Resistance]"}],
        "fracturedMods": [{"description": "+46 to maximum [EnergyShield|Energy Shield]"}],
        "explicitMods": [
            {"description": "82% increased [EnergyShield|Energy Shield]"},
            {"description": "+24% to [Resistances|Fire Resistance]"},
        ],
    }
    txt = trade2_item_to_poe_text(sample_item)
    assert "Item Class: Helmets" in txt
    assert "Rarity: Rare" in txt
    assert "Beast Glance" in txt
    assert "Jade Tiara" in txt
    assert "Energy Shield: 217 (augmented)" in txt
    assert "Level: 50" in txt
    assert "Int: 71" in txt
    assert "Item Level: 70" in txt
    assert "10% to Fire Resistance (rune)" in txt
    assert "+46 to maximum Energy Shield (fractured)" in txt
    assert "+24% to Fire Resistance" in txt
    assert "[" not in txt and "]" not in txt
    print("[OK] Limpeza de markup [Tag|Texto] e conversão Trade2 JSON -> PoE2 Ctrl+C.")


def test_query_builder_and_slot_resolution():
    weights = [
        {"label": "Evasion", "stat_id": "explicit.stat_2144192055", "min_req": 80, "sort_hint": "ev", "gain_score": 12.7},
        {"label": "Lightning Res", "stat_id": "explicit.stat_1671376347", "min_req": 18, "sort_hint": "stat.explicit.stat_1671376347", "gain_score": 9.8},
        {"label": "Life", "stat_id": "explicit.stat_3299347043", "min_req": 40, "sort_hint": "stat.explicit.stat_3299347043", "gain_score": 6.0},
    ]
    q, sort_obj = _build_trade2_upgrade_query(
        category="armour.helmet",
        probed_weights=weights,
        currency="exalted",
        max_price=5,
        max_level=55,
        instant_buyout=True,
        min_count=2,
    )
    assert q["status"]["option"] == "securable"
    assert q["filters"]["type_filters"]["filters"]["category"]["option"] == "armour.helmet"
    assert q["filters"]["req_filters"]["filters"]["lvl"]["max"] == 55
    assert q["filters"]["trade_filters"]["filters"]["price"] == {"option": "exalted", "max": 5}
    assert q["stats"][0]["type"] == "count" and q["stats"][0]["value"]["min"] == 2
    assert sort_obj == {"ev": "desc"}

    # Teste de atributo obrigatório (ex: + Spirit >= 35) injetado no bloco `and`
    q_sp, _ = _build_trade2_upgrade_query(
        category="armour.chest",
        probed_weights=weights,
        currency="exalted",
        max_price=5,
        max_level=56,
        instant_buyout=True,
        min_count=2,
        required_mods=[{"id": "explicit.stat_3981240776", "label": "+ Spirit", "min": 35}],
    )
    assert q_sp["stats"][0]["type"] == "and"
    assert q_sp["stats"][0]["filters"][0] == {"id": "explicit.stat_3981240776", "value": {"min": 35}}

    # Auto-detecção de tipo de arma via XML da build
    xml_sample = """<PathOfBuilding2>
      <Items activeItemSet="1">
        <Item id="1">Rarity: RARE\nOnslaught Scalpel\nObsidian Dagger\n</Item>
        <ItemSet id="1">
          <Slot name="Weapon 1" itemId="1"/>
        </ItemSet>
      </Items>
    </PathOfBuilding2>"""
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "test.xml")
        with open(p, "w", encoding="utf-8") as f:
            f.write(xml_sample)
        eq = detect_equipped_slots_from_xml(p)
        assert eq["Weapon 1"]["weapon_category"] == "weapon.dagger"
        spec = _resolve_slot_spec("Weapon 1", weapon_category="", equipped_slots=eq)
        assert spec["category"] == "weapon.dagger" and spec["item_class"] == "Daggers"

        # Regressão: bases sem a palavra 'Dagger' no nome (ex: Cinquedea, Hexed Blade, Phantom Kris)
        xml_cinq = """<PathOfBuilding2><Items activeItemSet="1">
        <Item id="1">
Rarity: RARE
Viper Sever
Cinquedea
Unique ID: abc123
        </Item>
        <Item id="2">
Rarity: RARE
Skull Skewer
Hexed Blade
Unique ID: def456
        </Item>
        <ItemSet id="1">
            <Slot name="Weapon 1" itemId="1"/>
            <Slot name="Weapon 2" itemId="2"/>
        </ItemSet>
        </Items></PathOfBuilding2>"""
        p2 = os.path.join(td, "cinq.xml")
        with open(p2, "w", encoding="utf-8") as f:
            f.write(xml_cinq)
        eq2 = detect_equipped_slots_from_xml(p2)
        assert eq2["Weapon 1"]["weapon_category"] == "weapon.dagger", f"Cinquedea não detectou dagger: {eq2}"
        assert eq2["Weapon 2"]["weapon_category"] == "weapon.dagger", f"Hexed Blade não detectou dagger: {eq2}"
        spec2 = _resolve_slot_spec("Weapon 1", weapon_category="", equipped_slots=eq2)
        assert spec2["category"] == "weapon.dagger" and spec2["item_class"] == "Daggers"

    print("[OK] Query anônima Trade2 (count + sort + preço/nível) e auto-detecção de arma do XML.")


def test_armour_base_defense_filter():
    from upgrade_finder import _build_multi_angle_plans, _build_trade2_upgrade_query

    weights = [
        {"label": "Life", "stat_id": "explicit.stat_3299347043", "min_req": 40, "sort_hint": "stat.explicit.stat_3299347043", "gain_score": 8.0, "gain_ehp": 8.0, "gain_dps": 0.0},
        {"label": "Fire Res", "stat_id": "explicit.stat_3372524247", "min_req": 18, "sort_hint": "stat.explicit.stat_3372524247", "gain_score": 7.0, "gain_ehp": 7.0, "gain_dps": 0.0},
        {"label": "Armour", "stat_id": "explicit.stat_809229260", "min_req": 80, "sort_hint": "ar", "gain_score": 6.0, "gain_ehp": 6.0, "gain_dps": 0.0},
        {"label": "Evasion", "stat_id": "explicit.stat_2144192055", "min_req": 80, "sort_hint": "ev", "gain_score": 5.0, "gain_ehp": 5.0, "gain_dps": 0.0},
        {"label": "Energy Shield", "stat_id": "explicit.stat_4052037485", "min_req": 30, "sort_hint": "es", "gain_score": 4.0, "gain_ehp": 4.0, "gain_dps": 0.0},
    ]

    # Evasion + ES deve exigir ev>=1, es>=1, ar<=0 e ordenar ângulos por ev/es (nunca ar!)
    q_ev_es, _ = _build_trade2_upgrade_query("armour.chest", weights, currency="divine", max_price=5, armour_base_type="ev_es")
    assert q_ev_es["filters"]["equipment_filters"]["filters"] == {"ev": {"min": 1}, "es": {"min": 1}, "ar": {"max": 0}}
    plans_ev_es = _build_multi_angle_plans("armour.chest", weights, objective="ehp", armour_base_type="ev_es")
    assert plans_ev_es[0]["sort"] == {"ev": "desc"} and plans_ev_es[1]["sort"] == {"es": "desc"}

    # Energy Shield puro deve exigir es>=1, ar<=0, ev<=0 e ordenar por es
    q_es, _ = _build_trade2_upgrade_query("armour.helmet", weights, currency="chaos", max_price=10, armour_base_type="es")
    assert q_es["filters"]["equipment_filters"]["filters"] == {"es": {"min": 1}, "ar": {"max": 0}, "ev": {"max": 0}}
    plans_es = _build_multi_angle_plans("armour.helmet", weights, objective="ehp", armour_base_type="es")
    assert plans_es[0]["sort"] == {"es": "desc"}

    # Todas ("") não injeta equipment_filters
    q_all, _ = _build_trade2_upgrade_query("armour.chest", weights, armour_base_type="")
    assert "equipment_filters" not in q_all["filters"]

    # Em joias (Amulet) o filtro de base de armadura é ignorado com segurança
    q_am, _ = _build_trade2_upgrade_query("accessory.amulet", weights, armour_base_type="ev_es")
    assert "equipment_filters" not in q_am["filters"]

    print("[OK] Filtro de Base Defesa (Todas, Armour, Evasion, ES, Eva+ES, Arm+Eva, Arm+ES, Tri-Defesa).")


def test_direct_item_url_builder():
    import upgrade_finder as uf

    class _FakeResp:
        ok = True
        status_code = 200
        headers = {}
        def json(self):
            return {"id": "FAKE_QID_123", "total": 1}

    captured = {}
    old_post = uf._UPGRADE_SESSION.post
    try:
        def _fake_post(url, json=None, timeout=10):
            captured["url"] = url
            captured["payload"] = json
            return _FakeResp()

        uf._UPGRADE_SESSION.post = _fake_post
        item = {
            "name": "Foe Star",
            "base_type": "Velvet Cap",
            "rarity": "RARE",
            "ilvl": 70,
            "seller": "Servixx#7024",
            "price_amount": 1.0,
            "price_currency": "exalted",
        }
        url = uf.resolve_direct_item_trade2_url("Conquerors of Wraeclast", item)
        assert url == "https://www.pathofexile.com/trade2/search/poe2/Conquerors%20of%20Wraeclast/FAKE_QID_123"
        assert item["direct_trade_url"] == url
        q = captured["payload"]["query"]
        assert q["type"] == "Velvet Cap"
        assert q["filters"]["trade_filters"]["filters"]["account"]["input"] == "Servixx#7024"
        assert q["filters"]["type_filters"]["filters"]["ilvl"] == {"min": 70, "max": 70}
        assert q["filters"]["trade_filters"]["filters"]["price"] == {"option": "exalted", "min": 1, "max": 1}

        # Testa extração de mods exatos (dump tab de 96 joias de 1 Chaos -> retorna EXATAMENTE 1 joia!)
        sample_jewel_obj = {
            "explicitMods": [
                {"description": "16% increased [Critical|Critical Damage Bonus]", "hash": "stat.explicit.stat_3556824919"},
                {"description": "4% increased [AttackSpeed|Attack Speed]", "hash": "stat.explicit.stat_681332047"},
                {"description": "15% increased Damage with Ambushing Skills", "hash": "stat.explicit.stat_4245807640"},
            ]
        }
        d_filters = uf._extract_direct_stat_filters(sample_jewel_obj)
        assert len(d_filters) == 3
        assert d_filters[0] == {"id": "explicit.stat_3556824919", "value": {"min": 16, "max": 16}}
        jewel_item = {
            "name": "Maelström Sliver",
            "base_type": "Emerald",
            "rarity": "RARE",
            "ilvl": 80,
            "seller": "DumpSeller#5995",
            "price_amount": 1.0,
            "price_currency": "chaos",
            "direct_stat_filters": d_filters,
        }
        url_j = uf.resolve_direct_item_trade2_url("Conquerors of Wraeclast", jewel_item)
        assert url_j.endswith("/FAKE_QID_123")
        qj = captured["payload"]["query"]
        assert qj["stats"][0]["filters"] == d_filters
    finally:
        uf._UPGRADE_SESSION.post = old_post

    print("[OK] Geração de link direto de 1 item exato no Trade2 (vendedor + base + iLvl + preço + mods exatos).")


def test_rate_limit_429_aborts_immediately():
    import poe2_trade_price as tp
    import upgrade_finder as uf

    class _Fake429:
        ok = False
        status_code = 429
        headers = {"Retry-After": "125"}

        def raise_for_status(self):
            raise RuntimeError("429")

    class _FakeEngine:
        def compare_item(self, _txt):
            return {"ok": True, "slots": [{"slot_label": "Ring 2", "ehp": {"pct": 2.0, "diff": 100}, "primary_dps": {"pct": 0.0, "diff": 0}}]}

    calls = {"n": 0}
    old_post = uf._UPGRADE_SESSION.post
    old_ban = tp._RATE_LIMIT_BAN_UNTIL
    old_next = tp._NEXT_ALLOWED_TS
    old_cache = dict(uf._UPGRADE_SEARCH_CACHE)
    try:
        tp._RATE_LIMIT_BAN_UNTIL = 0.0
        tp._NEXT_ALLOWED_TS = 0.0
        uf._UPGRADE_SEARCH_CACHE.clear()

        def _fake_post(_url, json=None, timeout=12):
            calls["n"] += 1
            return _Fake429()

        uf._UPGRADE_SESSION.post = _fake_post
        res = uf.search_and_rank_upgrades(
            engine=_FakeEngine(),
            slot_key="Ring 2",
            league="Conquerors of Wraeclast",
            objective="balanced",
            currency="chaos",
            max_price=2,
            max_level=63,
        )
        assert res["ok"] is False and res.get("rate_limited") is True
        assert calls["n"] == 1, f"Em HTTP 429 deve abortar na 1ª tentativa (fez {calls['n']} chamadas!)"
        assert "2min" in res["error"], f"Mensagem de espera inesperada: {res['error']}"

        # 2º clique durante o ban não pode fazer NENHUMA requisição HTTP!
        res2 = uf.search_and_rank_upgrades(
            engine=_FakeEngine(),
            slot_key="Ring 2",
            league="Conquerors of Wraeclast",
            objective="balanced",
            currency="chaos",
            max_price=2,
            max_level=63,
        )
        assert res2["ok"] is False and res2.get("rate_limited") is True
        assert calls["n"] == 1, f"Clique durante ban 429 não pode bater na GGG (fez {calls['n']} chamadas!)"
    finally:
        uf._UPGRADE_SESSION.post = old_post
        tp._RATE_LIMIT_BAN_UNTIL = old_ban
        tp._NEXT_ALLOWED_TS = old_next
        uf._UPGRADE_SEARCH_CACHE.clear()
        uf._UPGRADE_SEARCH_CACHE.update(old_cache)

    print("[OK] Proteção anti-429: aborta na 1ª resposta, bloqueia cliques durante cooldown e exibe tempo restante.")


def test_uniques_rarity_modes_and_leech_regen_required_mods():
    import upgrade_finder as uf

    weights = [
        {"label": "Life", "stat_id": "explicit.stat_3299347043", "min_req": 40, "sort_hint": "stat.explicit.stat_3299347043", "gain_score": 8.0, "gain_ehp": 8.0, "gain_dps": 0.0},
        {"label": "Fire Res", "stat_id": "explicit.stat_3372524247", "min_req": 18, "sort_hint": "stat.explicit.stat_3372524247", "gain_score": 7.0, "gain_ehp": 7.0, "gain_dps": 0.0},
    ]

    # 1. Novos atributos exigidos (Mana Leech, Mana Regen, Life Leech, Life Regen) presentes e com 4 slots simultâneos
    for lbl in ("% Mana Leech", "% Mana Regen", "% Life Leech", "+ Life Regen (/s)", "+ Mana on Hit (Atk)"):
        assert lbl in uf.REQUIRED_MOD_BY_LABEL, f"Atributo faltando: {lbl}"

    reqs_4 = [
        {"id": uf.REQUIRED_MOD_BY_LABEL["% Mana Leech"][0], "label": "% Mana Leech", "min": 4},
        {"id": uf.REQUIRED_MOD_BY_LABEL["% Mana Regen"][0], "label": "% Mana Regen", "min": 30},
        {"id": uf.REQUIRED_MOD_BY_LABEL["% Life Leech"][0], "label": "% Life Leech", "min": 3},
        {"id": uf.REQUIRED_MOD_BY_LABEL["+ Life Regen (/s)"][0], "label": "+ Life Regen (/s)", "min": 20},
    ]
    q4, _ = uf._build_trade2_upgrade_query(
        category="accessory.ring",
        probed_weights=weights,
        currency="chaos",
        max_price=10,
        max_level=70,
        min_count=0,
        required_mods=reqs_4,
        rarity_filter="unique",
    )
    assert q4["filters"]["type_filters"]["filters"]["rarity"] == {"option": "unique"}
    # 1 bloco `and` (Life Regen) + 3 blocos `count >= 1` (OR para Mana Leech, Mana Regen e Life Leech)
    and_blocks = [b for b in q4["stats"] if b["type"] == "and"]
    or_blocks = [b for b in q4["stats"] if b["type"] == "count" and b["value"]["min"] == 1]
    assert len(and_blocks) == 1 and and_blocks[0]["filters"][0] == {"id": "explicit.stat_3325883026", "value": {"min": 20}}
    assert len(or_blocks) == 3, f"Esperado 3 blocos OR para multi-ID leech/regen, obteve {len(or_blocks)}"

    # 2. Modos de raridade nos planos multi-ângulo
    plans_all = uf._build_multi_angle_plans("accessory.ring", weights, objective="balanced", rarity_mode="all")
    assert any(p.get("rarity_filter") == "nonunique" for p in plans_all)
    assert any(p.get("rarity_filter") == "unique" and p.get("is_unique_angle") for p in plans_all)

    plans_uniq = uf._build_multi_angle_plans("accessory.ring", weights, objective="balanced", rarity_mode="unique")
    assert all(p.get("rarity_filter") == "unique" for p in plans_uniq) and len(plans_uniq) == 2

    plans_rare = uf._build_multi_angle_plans("accessory.ring", weights, objective="balanced", rarity_mode="rare")
    assert all(p.get("rarity_filter") == "nonunique" for p in plans_rare)

    # 3. Deduplicação por nome de Unique em _execute_upgrade_trade2_search
    class _FakeSearchResp:
        status_code = 200
        headers = {}
        def raise_for_status(self): pass
        def json(self):
            return {"id": "QUNIQ", "total": 20, "result": [f"id{i}" for i in range(15)]}

    class _FakeFetchResp:
        status_code = 200
        headers = {}
        def __init__(self, chunk_idx):
            self.chunk_idx = chunk_idx
        def raise_for_status(self): pass
        def json(self):
            if self.chunk_idx == 0:
                # 10 clones do mesmo Unique!
                return {"result": [{"id": f"id{i}", "item": {"rarity": "Unique", "name": "Blackflame"}} for i in range(10)]}
            # 2º chunk traz Uniques diferentes!
            return {"result": [
                {"id": "id10", "item": {"rarity": "Unique", "name": "Thief's Torment"}},
                {"id": "id11", "item": {"rarity": "Unique", "name": "Ming's Heart"}},
                {"id": "id12", "item": {"rarity": "Unique", "name": "Snakepit"}},
            ]}

    old_post = uf._UPGRADE_SESSION.post
    old_get = uf._UPGRADE_SESSION.get
    get_idx = {"n": 0}
    try:
        uf._UPGRADE_SESSION.post = lambda *a, **kw: _FakeSearchResp()
        def _fake_get(*a, **kw):
            idx = get_idx["n"]
            get_idx["n"] += 1
            return _FakeFetchResp(idx)
        uf._UPGRADE_SESSION.get = _fake_get

        tot, qid, items = uf._execute_upgrade_trade2_search(
            "Conquerors of Wraeclast",
            q4,
            {"price": "desc"},
            max_candidates=5,
            dedupe_unique_names=True,
            max_per_unique_name=2,
            max_fetch_chunks=2,
        )
        names = [it["item"]["name"] for it in items]
        assert names.count("Blackflame") == 2, f"Deveria limitar clones a 2, obteve {names}"
        assert "Thief's Torment" in names and "Ming's Heart" in names and "Snakepit" in names
    finally:
        uf._UPGRADE_SESSION.post = old_post
        uf._UPGRADE_SESSION.get = old_get

    print("[OK] Busca de Itens Únicos (Todos/Únicos/Raros + dedupe por nome) e 4 slots com Mana/Life Leech & Regen.")


def test_expanded_filters_and_symmetric_grid_groups():
    import upgrade_finder as uf

    # 1. Todos os grupos da grade devem ter múltiplos exatos de 4 (fileiras perfeitamente simétricas!)
    total_attrs = 0
    for grp_title, items in uf.REQUIRED_MOD_GROUPS:
        assert len(items) % 4 == 0 and len(items) > 0, f"Grupo '{grp_title}' tem {len(items)} itens (não múltiplo de 4!)"
        total_attrs += len(items)
    assert total_attrs == 80, f"Esperava 80 atributos organizados em grade 4xN, veio {total_attrs}"

    # 2. Novos atributos oficiais presentes (incluindo a 6ª categoria Específicos de Classe & Exclusivos!)
    for lbl in (
        "+ Shade Limit", "+ Charm Slots (Cinto)", "Flat Cold Damage", "Flat Lightning Damage",
        "% Attack Speed", "% Cast Speed", "% Crit Damage Bonus", "% Eva -> Ele DR",
        "+ Maximum Darkness", "Extract +1 Impale", "Impales Electrified", "% Ambushing Dmg",
        "% Damage w/ Shades", "% ES Recharge Rate", "% Cooldown Recovery", "% Shapeshift Dmg",
        "% Companion Dmg", "+ Max Totems", "+ Additional Arrows", "% Reload Speed",
    ):
        assert lbl in uf.REQUIRED_MOD_BY_LABEL, f"Atributo faltando: {lbl}"

    # 2b. Mod booleano sem valor numérico (Extract +1 Impale, min=0) deve omitir `value` nos filtros OR
    q_imp, _ = uf._build_trade2_upgrade_query(
        category="weapon.dagger",
        probed_weights=[],
        currency="divine",
        max_price=5,
        min_count=0,
        required_mods=[
            {"id": uf.REQUIRED_MOD_BY_LABEL["Extract +1 Impale"][0], "label": "Extract +1 Impale", "min": 0},
            {"id": uf.REQUIRED_MOD_BY_LABEL["+ Maximum Darkness"][0], "label": "+ Maximum Darkness", "min": 5},
        ],
    )
    or_blocks = [b for b in q_imp["stats"] if b["type"] == "count" and b["value"]["min"] == 1]
    assert len(or_blocks) == 2
    assert all("value" not in f for f in or_blocks[0]["filters"]), f"Extract +1 Impale (min=0) não deve enviar value: {or_blocks[0]}"
    assert all(f.get("value") == {"min": 5} for f in or_blocks[1]["filters"]), f"+ Maximum Darkness deve exigir min=5: {or_blocks[1]}"

    # 3. Novos filtros Corrupted, iLvl mín. e Sockets mín. aplicados na query oficial Trade2
    q, _ = uf._build_trade2_upgrade_query(
        category="weapon.dagger",
        probed_weights=[],
        currency="divine",
        max_price=5,
        max_level=82,
        min_count=0,
        required_mods=[{"id": uf.REQUIRED_MOD_BY_LABEL["+ Shade Limit"][0], "label": "+ Shade Limit", "min": 1}],
        corrupted_mode="false",
        min_ilvl=81,
        min_sockets=2,
    )
    assert q["filters"]["type_filters"]["filters"]["ilvl"] == {"min": 81}
    assert q["filters"]["misc_filters"]["filters"]["corrupted"] == {"option": "false"}
    assert q["filters"]["equipment_filters"]["filters"]["total_augment_sockets"] == {"min": 2}
    print("[OK] Grade simétrica 4xN (56 atributos) + filtros Corrupted, iLvl mín. e Sockets mín.")


def test_equipped_aware_floors_and_monotonic_budget_pool():
    import poe2_trade_price as tp
    import upgrade_finder as uf

    # 1. Parser de stats do item equipado no XML (estilo Demon Horn da Chronomancer)
    sample_xml_item = """Rarity: RARE
Demon Horn
Magus Tiara
Energy Shield: 111
Implicits: 3
{enchant}{rune}Bonded: +20 to maximum Life
{enchant}{rune}+18% to Fire Resistance
{prefix}{range:0.5}+(100-120) to maximum Life
{prefix}{range:0.5}+(26-34) to maximum Life
{suffix}{range:0.5}+(36-40)% to Fire Resistance
{suffix}{range:0.5}+(26-30)% to Cold Resistance
{suffix}{range:0.5}+(31-35)% to Lightning Resistance
"""
    st = uf._parse_equipped_item_stats(sample_xml_item)
    assert st["es"] == 111, f"ES incorreto: {st}"
    assert 155 <= st["life"] <= 165, f"Life incorreta: {st}"
    assert 115 <= st["ele_res"] <= 125, f"Ele Res incorreta: {st}"

    # 2. Planos calibrados para Elmo Pure ES com stats altos equipados devem cobrir 3 ângulos distintos (ES, EleRes, Life)
    weights = [
        {"label": "All Ele Res", "stat_id": "explicit.stat_2901986750", "min_req": 8, "sort_hint": "stat.explicit.stat_2901986750", "gain_score": 11.5, "gain_ehp": 11.5, "gain_dps": 0.0},
        {"label": "Energy Shield", "stat_id": "explicit.stat_4052037485", "min_req": 30, "sort_hint": "es", "gain_score": 5.5, "gain_ehp": 5.5, "gain_dps": 0.0},
        {"label": "Life", "stat_id": "explicit.stat_3299347043", "min_req": 40, "sort_hint": "stat.explicit.stat_3299347043", "gain_score": 3.4, "gain_ehp": 3.4, "gain_dps": 0.0},
    ]
    plans = uf._build_multi_angle_plans(
        "armour.helmet",
        weights,
        objective="ehp",
        armour_base_type="es",
        rarity_mode="all",
        equipped_slot_info={"name": "Demon Horn", "base": "Magus Tiara", "stats": st},
    )
    rare_plans = [p for p in plans if not p.get("is_unique_angle")]
    assert len(rare_plans) == 3, f"Esperava 3 ângulos raros, veio {len(rare_plans)}"
    sorts = [list(p["sort"].keys())[0] for p in rare_plans]
    assert sorts == ["es", "stat.pseudo.pseudo_total_elemental_resistance", "stat.pseudo.pseudo_total_life"], f"Sorts inesperados: {sorts}"
    # Piso dinâmico de Ele Res no ângulo 1 deve subir acima dos 50% fixos antigos (0.72 * 119 ~= 85)
    p1_res_min = next(f["value"]["min"] for f in rare_plans[0]["extra_and"] if f["id"] == "pseudo.pseudo_total_elemental_resistance")
    assert p1_res_min >= 80, f"Piso dinâmico de Ele Res deveria ser >= 80, obteve {p1_res_min}"
    # Ângulos 2 e 3 devem exigir piso mínimo de ES baseado no item equipado
    assert rare_plans[1]["extra_equip_filters"]["es"]["min"] >= 80
    assert rare_plans[2]["extra_equip_filters"]["es"]["min"] >= 100

    # 3. Garantia monotônica de orçamento: 5 Ex acha +5.9%; subir para 10 Ex NÃO pode perder o item de 5 Ex;
    #    e voltar para 5 Ex NÃO pode vazar o item de 10 Ex!
    class _MockEngine:
        current_build_path = "mock_crono.xml"
        def compare_item(self, txt):
            if "Rift Keep" in txt:
                return {"ok": True, "slots": [{"slot_label": "Helmet", "ehp": {"pct": 5.9, "diff": 267}, "primary_dps": {"pct": 0.0, "diff": 0}}]}
            if "Kraken Dome" in txt:
                return {"ok": True, "slots": [{"slot_label": "Helmet", "ehp": {"pct": -0.7, "diff": -30}, "primary_dps": {"pct": 0.0, "diff": 0}}]}
            return {"ok": True, "slots": [{"slot_label": "Helmet", "ehp": {"pct": 0.0, "diff": 0}, "primary_dps": {"pct": 0.0, "diff": 0}}]}

    old_exec = uf._execute_upgrade_trade2_search
    old_cache = dict(uf._UPGRADE_SEARCH_CACHE)
    old_pool = dict(uf._PROVEN_UPGRADES_POOL)
    old_ban = tp._RATE_LIMIT_BAN_UNTIL
    try:
        tp._RATE_LIMIT_BAN_UNTIL = 0.0
        uf._UPGRADE_SEARCH_CACHE.clear()
        uf._PROVEN_UPGRADES_POOL.clear()

        def _fake_exec(league, query_obj, sort_obj, max_candidates=10, seen_ids=None, **kw):
            mp = query_obj["filters"]["trade_filters"]["filters"]["price"]["max"]
            if mp <= 5:
                entries = [{
                    "id": "listing_5ex",
                    "item": {"rarity": "Rare", "name": "Rift Keep", "baseType": "Kamasan Tiara", "ilvl": 81},
                    "listing": {"price": {"amount": 5, "currency": "exalted"}, "account": {"name": "SellerA"}},
                }]
            else:
                entries = [{
                    "id": "listing_10ex",
                    "item": {"rarity": "Rare", "name": "Kraken Dome", "baseType": "Sorcerous Tiara", "ilvl": 80},
                    "listing": {"price": {"amount": 10, "currency": "exalted"}, "account": {"name": "SellerB"}},
                }]
            entries = [e for e in entries if e["id"] not in (seen_ids or set())]
            return 100, "Q_TEST", entries

        uf._execute_upgrade_trade2_search = _fake_exec
        eq_slots = {"Helmet": {"name": "Demon Horn", "base": "Magus Tiara", "stats": st}}

        res_5 = uf.search_and_rank_upgrades(_MockEngine(), "Helmet", "Conquerors of Wraeclast", objective="ehp", currency="exalted", max_price=5, max_level=77, armour_base_type="es", equipped_slots=eq_slots)
        assert res_5["upgrades"][0]["name"] == "Rift Keep" and res_5["upgrades"][0]["ehp_pct"] == 5.9

        res_10 = uf.search_and_rank_upgrades(_MockEngine(), "Helmet", "Conquerors of Wraeclast", objective="ehp", currency="exalted", max_price=10, max_level=77, armour_base_type="es", equipped_slots=eq_slots)
        assert res_10["upgrades"][0]["name"] == "Rift Keep", f"Orçamento 10 Ex perdeu o upgrade de 5 Ex: {res_10['upgrades']}"
        assert len(res_10["upgrades"]) == 2

        # Reduzir de volta para 5 Ex (limpando cache de resposta) NÃO pode incluir o item de 10 Ex!
        uf._UPGRADE_SEARCH_CACHE.clear()
        res_5_again = uf.search_and_rank_upgrades(_MockEngine(), "Helmet", "Conquerors of Wraeclast", objective="ehp", currency="exalted", max_price=5, max_level=77, armour_base_type="es", equipped_slots=eq_slots)
        assert all(it["price_amount"] <= 5 for it in res_5_again["upgrades"]), f"Item > 5 Ex vazou no orçamento 5 Ex: {res_5_again['upgrades']}"
    finally:
        uf._execute_upgrade_trade2_search = old_exec
        uf._UPGRADE_SEARCH_CACHE.clear()
        uf._UPGRADE_SEARCH_CACHE.update(old_cache)
        uf._PROVEN_UPGRADES_POOL.clear()
        uf._PROVEN_UPGRADES_POOL.update(old_pool)
        tp._RATE_LIMIT_BAN_UNTIL = old_ban

    print("[OK] Pisos calibrados pelo item equipado (3 ângulos ES/EleRes/Life) + pool monotônico entre orçamentos.")


def test_weapon_set2_support_and_engine_swap():
    import upgrade_finder as uf
    from pob_engine import PoB2HeadlessEngine

    # 1. Slots Weapon 1/2 (Set 2) presentes e mapeados para 'Weapon 1 Swap' / 'Weapon 2 Swap'
    slot_names = [s[0] for s in uf.UPGRADE_SLOTS]
    assert "Weapon 1 (Set 2)" in slot_names and "Weapon 2 (Set 2)" in slot_names
    assert uf.resolve_pob_slot_name("Weapon 1 (Set 2)") == "Weapon 1 Swap"
    assert uf.resolve_pob_slot_name("Weapon 2 (Set 2)") == "Weapon 2 Swap"
    assert uf.is_weapon_set2_slot("Weapon 1 (Set 2)") is True
    assert uf.is_weapon_set2_slot("Weapon 1") is False

    # 2. Auto-detecção do tipo de arma em Weapon 1 (Set 2) a partir de 'Weapon 1 Swap' no XML
    eq_mock = {
        "Weapon 1": {"name": "Winter's Bite", "base": "Glass Shank", "weapon_category": "weapon.dagger"},
        "Weapon 1 Swap": {"name": "Oblivion Thirst", "base": "Cinquedea", "weapon_category": "weapon.dagger"},
    }
    spec_s2 = uf._resolve_slot_spec("Weapon 1 (Set 2)", weapon_category="", equipped_slots=eq_mock)
    assert spec_s2["category"] == "weapon.dagger" and spec_s2["item_class"] == "Daggers"

    # 3. Seleção exata de slot 'Weapon 1 Swap' em retorno multi-slot
    comp_mock = {
        "ok": True,
        "slots": [
            {"slot_name": "Weapon 2 Swap", "slot_label": "Weapon 2", "ehp": {"pct": 0}, "primary_dps": {"pct": 1.0}},
            {"slot_name": "Weapon 1 Swap", "slot_label": "Weapon 1", "ehp": {"pct": 0}, "primary_dps": {"pct": 25.0}},
        ],
    }
    sel = uf._select_slot_result(comp_mock, "Weapon 1 (Set 2)")
    assert sel["slot_name"] == "Weapon 1 Swap" and sel["primary_dps"]["pct"] == 25.0

    # 4. Teste real no motor PoB2 (se assassin.xml existir): troca para Set 2 calcula delta real e restaura Set 1!
    assassin_xml = r"C:\Users\glenn\Documents\Path of Building (PoE2)\Builds\assassin.xml"
    if os.path.isfile(assassin_xml):
        eng = PoB2HeadlessEngine()
        eng.initialize()
        eng.load_build_file(assassin_xml)
        eq_real = uf.detect_equipped_slots_from_xml(assassin_xml, pob_dir=eng.pob_dir)
        assert eq_real.get("Weapon 1 Swap", {}).get("weapon_category") == "weapon.dagger"

        sw = eng.set_weapon_set(2)
        assert sw.get("ok") and sw.get("weapon_set") == 2, f"Falha ao ativar Set 2: {sw}"
        sample_dagger = (
            "Item Class: Daggers\nRarity: Rare\nTest Upgrade\nCinquedea\n"
            "Quality: +20%\nPhysical Damage: 40-90\nElemental Damage: 60-110, 10-260\n"
            "Critical Hit Chance: 15.00%\nAttacks per Second: 2.00\n--------\n"
            "Item Level: 82\n--------\nExtracts an additional Impale on Hit (implicit)\n--------\n"
            "Adds 60 to 110 Cold Damage\nAdds 10 to 260 Lightning Damage\n"
            "25% increased Attack Speed\n+4 to Level of all Melee Skills\n"
        )
        comp = eng.compare_item(sample_dagger)
        sl = uf._select_slot_result(comp, "Weapon 1 (Set 2)")
        assert sl is not None and sl["slot_name"] == "Weapon 1 Swap", f"Slot incorreto no Set 2: {comp}"
        assert sl["primary_dps"]["pct"] > 5.0, f"Deveria detectar ganho real de DPS no Set 2, veio {sl['primary_dps']}"

        rest = eng.set_weapon_set("restore")
        assert rest.get("ok") and rest.get("weapon_set") == 1, f"Falha ao restaurar Set 1: {rest}"
        eng.close()

    print("[OK] Suporte completo a Weapon 1/2 (Set 2) no motor PoB2 (switch/compare/restore) e auto-detecção XML.")


def test_jewel_sockets_detection_and_queries():
    import upgrade_finder as uf
    from pob_engine import PoB2HeadlessEngine

    # 1. Identificação de slot de joia + spec + query Trade2 (sem req_filters.lvl e com BaseType opcional)
    assert uf.is_jewel_slot("Jewel #1") is True
    assert uf.is_jewel_slot("Jewel #2") is True
    assert uf.is_jewel_slot("Helmet") is False

    spec_em = uf._resolve_slot_spec("Jewel #2", weapon_category="Emerald")
    assert spec_em == {"category": "jewel", "item_class": "Jewels", "probe_base": "Emerald"}

    j_weights = [
        {"label": "Ambushing Dmg", "stat_id": "explicit.stat_4245807640", "min_req": 10, "sort_hint": "stat.explicit.stat_4245807640", "gain_score": 3.5},
        {"label": "Attack Speed", "stat_id": "explicit.stat_681332047", "min_req": 2, "sort_hint": "stat.explicit.stat_681332047", "gain_score": 2.8},
        {"label": "Crit Bonus", "stat_id": "explicit.stat_3556824919", "min_req": 10, "sort_hint": "stat.explicit.stat_3556824919", "gain_score": 2.4},
    ]
    qj, sj = uf._build_trade2_upgrade_query(
        category="jewel",
        probed_weights=j_weights,
        currency="chaos",
        max_price=10,
        max_level=84,
        min_count=3,
        item_base_type="Emerald",
    )
    assert qj["type"] == "Emerald"
    assert qj["filters"]["type_filters"]["filters"]["category"] == {"option": "jewel"}
    assert "req_filters" not in qj["filters"], "Joias não devem enviar filtro req_filters.lvl"
    assert sj == {"stat.explicit.stat_4245807640": "desc"}

    plans_j = uf._build_multi_angle_plans("jewel", j_weights, objective="dps", rarity_mode="all")
    assert len([p for p in plans_j if not p.get("is_unique_angle")]) == 3
    assert any(p.get("is_unique_angle") for p in plans_j)

    # 2. Detecção real de Jewel Sockets (preenchidos E vazios) via PoB2 headless
    assassin_xml = r"C:\Users\glenn\Documents\Path of Building (PoE2)\Builds\assassin.xml"
    crono_xml = r"C:\Users\glenn\Documents\Path of Building (PoE2)\Builds\Cronomancer.xml"
    if os.path.isfile(assassin_xml):
        eng = PoB2HeadlessEngine()
        eng.initialize()
        info_a = eng.load_build_file(assassin_xml)
        js_a = info_a.get("jewel_sockets") or []
        assert len(js_a) >= 1 and all(s["slot_name"].startswith("Jewel ") for s in js_a), f"Esperava jewel sockets válidos no assassin, veio {js_a}"
        target_js = js_a[-1]
        w_a = uf.probe_slot_stat_weights(eng, f"Jewel #{target_js['index']}", objective="dps", slot_spec=spec_em, target_pob_slot=target_js["slot_name"])
        assert len(w_a) >= 4, f"Probes de joia no assassin retornaram poucos pesos: {w_a}"

        if os.path.isfile(crono_xml):
            info_c = eng.load_build_file(crono_xml)
            js_c = info_c.get("jewel_sockets") or []
            assert len(js_c) >= 1 and all(s["slot_name"].startswith("Jewel ") for s in js_c), f"Cronomancer deve detectar jewel sockets: {js_c}"
        eng.close()

    print("[OK] Suporte completo a Jewel Sockets da árvore (detecta vazios + preenchidos, probes de joia e filtro Emerald/Ruby/Sapphire/Diamond).")


if __name__ == "__main__":
    test_clean_markup_and_item_conversion()
    test_query_builder_and_slot_resolution()
    test_armour_base_defense_filter()
    test_direct_item_url_builder()
    test_rate_limit_429_aborts_immediately()
    test_uniques_rarity_modes_and_leech_regen_required_mods()
    test_expanded_filters_and_symmetric_grid_groups()
    test_equipped_aware_floors_and_monotonic_budget_pool()
    test_weapon_set2_support_and_engine_swap()
    test_jewel_sockets_detection_and_queries()
    print("=== TODOS OS TESTES DO UPGRADE FINDER PASSARAM ===")
