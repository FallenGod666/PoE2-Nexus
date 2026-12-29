from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
import threading
import time
import urllib.parse
import urllib.request

try:
    from app_paths import get_app_data_dir
except ImportError:
    from execution.app_paths import get_app_data_dir

API_BASE = "https://api.poe2scout.com/poe2"
POE_NINJA_EXCHANGE_API = "https://poe.ninja/poe2/api/economy/exchange/current/overview"
GGG_ITEMS_API = "https://www.pathofexile.com/api/trade2/data/items"
USER_AGENT = "PoE2-Nexus-Economy/2.3 (https://github.com/FallenGod666/PoE2-Nexus)"
ECONOMY_CACHE_FILENAME = "economy_cache.json"

# Categorias oficiais da Currency Exchange (Alva) no poe.ninja — fonte primária real de Moedas e Craft!
POE_NINJA_EXCHANGE_CATEGORIES = [
    ("Currency", "currency", "Moedas"),
    ("Ritual", "ritual", "Omens / Ritual"),
    ("SoulCores", "ultimatum", "Soul Cores"),
    ("Essences", "essences", "Essences"),
    ("Runes", "runes", "Runes / Talismans"),
    ("Delirium", "delirium", "Delirium"),
    ("Breach", "breach", "Breach / Catalysts"),
    ("Expedition", "expedition", "Expedition"),
    ("Abyss", "abyss", "Abyss"),
    ("Fragments", "fragments", "Fragmentos"),
    ("UncutGems", "uncutgems", "Uncut Gems"),
    ("LineageSupportGems", "lineagesupportgems", "Lineage Gems"),
    ("Idols", "idols", "Idols"),
]

CURRENCY_CATEGORIES = [
    ("currency", "Moedas"),
    ("ritual", "Omens / Ritual"),
    ("ultimatum", "Soul Cores"),
    ("essences", "Essences"),
    ("runes", "Runes / Talismans"),
    ("delirium", "Delirium"),
    ("breach", "Breach / Catalysts"),
    ("expedition", "Expedition"),
    ("abyss", "Abyss"),
    ("fragments", "Fragmentos"),
    ("uncutgems", "Uncut Gems"),
    ("vaultkeys", "Reliquary Keys"),
    ("lineagesupportgems", "Lineage Gems"),
]

UNIQUE_CATEGORIES = [
    ("weapon", "Arma"),
    ("armour", "Armadura"),
    ("accessory", "Acessório"),
    ("flask", "Frasco"),
    ("jewel", "Joia"),
]

# Bases conhecidas que NÃO podem ser obtidas com Orb of Chance (drops exclusivos de Pinnacle Boss / Sanctum / genéricos)
NON_CHANCEABLE_BASES = {
    "ring",
    "amulet",
    "belt",
    "jewel",
    "ruby",
    "emerald",
    "sapphire",
    "diamond",
    "time-lost ruby",
    "time-lost emerald",
    "time-lost sapphire",
    "time-lost diamond",
    "silk robe",            # Temporalis (Sanctum no-hit)
    "grand regalia",        # Morior Invictus (Arbiter of Ash)
    "ultimate mana flask",  # Melting Maelstrom (Delirium Simulacrum)
    "shrine sceptre",       # Sacred Flame (Arbiter of Ash)
    "golden charm",         # Rite of Passage (boss/special charm)
    "silver charm",
    "grand manchettes",
    "runic fork",
}

RUNEFORGED_PREFIXES = ("Runemastered ", "Runeforged ", "Runefather's ")

# Moedas essenciais de craft do PoE2 que SEMPRE recebem destaque B-Tier (mesmo quando < A-Tier Ex)
CORE_CRAFT_B_TIER_BASES = [
    "Exalted Orb",
    "Greater Exalted Orb",
    "Perfect Exalted Orb",
    "Chaos Orb",
    "Greater Chaos Orb",
    "Perfect Chaos Orb",
    "Orb of Alchemy",
    "Orb of Chance",
    "Orb of Annulment",
    "Fracturing Orb",
    "Regal Orb",
    "Greater Regal Orb",
    "Perfect Regal Orb",
    "Vaal Orb",
    "Vaal Cultivation Orb",
    "Architect's Orb",
    "Lesser Jeweller's Orb",
    "Greater Jeweller's Orb",
    "Perfect Jeweller's Orb",
    "Artificer's Orb",
    "Gemcutter's Prism",
    "Glassblower's Bauble",
    "Arcanist's Etcher",
    "Armourer's Scrap",
    "Blacksmith's Whetstone",
]

# Moedas básicas de craft / shards que SEMPRE aparecem estilizadas e legíveis (C-Tier)
BASIC_CRAFT_C_TIER_BASES = [
    "Orb of Transmutation",
    "Greater Orb of Transmutation",
    "Perfect Orb of Transmutation",
    "Orb of Augmentation",
    "Greater Orb of Augmentation",
    "Perfect Orb of Augmentation",
    "Chance Shard",
    "Regal Shard",
    "Artificer's Shard",
    "Transmutation Shard",
    "Scroll of Wisdom",
]


def get_economy_cache_path():
    return os.path.join(get_app_data_dir(), ECONOMY_CACHE_FILENAME)


def _http_get_json(url, timeout=12):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def clean_base_type_name(raw_base, fallback_type=""):
    """Limpa prefixos de variantes runeforged e espaços extras para gerar um BaseType válido no PoE2."""
    cand = (raw_base or "").strip()
    if not cand:
        cand = (fallback_type or "").strip()
    for prefix in RUNEFORGED_PREFIXES:
        if cand.startswith(prefix):
            cand = cand[len(prefix):].strip()
    return cand


def fetch_ggg_official_base_types():
    """
    Consulta a API oficial da GGG (trade2/data/items) para obter:
      - valid_bases_by_lower: { base_lower: ExactOfficialBaseType } (100% válidos no patch atual do PoE2)
      - unique_name_to_base: { unique_name_lower: ExactOfficialBaseType }
    Isso garante que o .filter nunca contenha um BaseType renomeado ou removido em patches do PoE2.
    """
    data = _http_get_json(GGG_ITEMS_API, timeout=12)
    valid_by_lower = {}
    unique_to_base = {}

    for cat in data.get("result") or []:
        for entry in cat.get("entries") or []:
            btype = (entry.get("type") or "").strip()
            if btype:
                valid_by_lower[btype.lower()] = btype
            flags = entry.get("flags") or {}
            uname = (entry.get("name") or "").strip()
            if flags.get("unique") and uname and btype:
                unique_to_base[uname.lower()] = btype

    return valid_by_lower, unique_to_base


def resolve_official_base_type(base_type, valid_by_lower, unique_name="", unique_to_base=None):
    """
    Valida e normaliza um BaseType contra o catálogo oficial da GGG:
    - Se já existir (case-insensitive), retorna a grafia exata da GGG.
    - Se for Unique cujo BaseType mudou de nome no patch (ex: 'Armoured Cap' -> 'Plumed Cap'),
      remapeia automaticamente usando o nome oficial do Unique.
    - Retorna '' se o BaseType não existir no patch atual do PoE2 (evitando erro no Item Filter).
    """
    if not valid_by_lower:
        return (base_type or "").strip()

    cleaned = clean_base_type_name(base_type)
    if cleaned and cleaned.lower() in valid_by_lower:
        return valid_by_lower[cleaned.lower()]

    if base_type and base_type.strip().lower() in valid_by_lower:
        return valid_by_lower[base_type.strip().lower()]

    if unique_name and unique_to_base:
        official_raw = unique_to_base.get(unique_name.strip().lower(), "")
        if official_raw:
            official_clean = clean_base_type_name(official_raw)
            if official_clean and official_clean.lower() in valid_by_lower:
                return valid_by_lower[official_clean.lower()]
            if official_raw.lower() in valid_by_lower:
                return valid_by_lower[official_raw.lower()]

    return ""


def fetch_leagues():
    """Busca a lista de ligas do PoE2 no api.poe2scout.com, ordenando a liga ativa SC primeiro."""
    data = _http_get_json(f"{API_BASE}/Leagues")
    leagues = []
    for entry in data or []:
        val = (entry.get("Value") or "").strip()
        if not val:
            continue
        leagues.append({
            "name": val,
            "short_name": entry.get("ShortName", ""),
            "is_current": bool(entry.get("IsCurrent", False)),
            "is_hc": val.lower().startswith("hc ") or val.lower() == "hardcore",
            "divine_price_ex": float(entry.get("DivinePrice") or 0.0),
        })

    # Ordenação: Liga atual Softcore -> Liga atual HC -> Standard -> demais
    def _sort_key(l):
        if l["is_current"] and not l["is_hc"]:
            return (0, l["name"])
        if l["is_current"] and l["is_hc"]:
            return (1, l["name"])
        if l["name"].lower() == "standard":
            return (2, l["name"])
        return (3, l["name"])

    leagues.sort(key=_sort_key)
    return leagues


def _fetch_currency_category(league_quoted, cat_id, cat_label, divine_price_ex):
    items = []
    page = 1
    while page <= 5:
        url = f"{API_BASE}/Leagues/{league_quoted}/Currencies/ByCategory?category={cat_id}&page={page}&perPage=250"
        data = _http_get_json(url)
        for it in data.get("Items") or []:
            text = (it.get("Text") or "").strip()
            meta = it.get("ItemMetadata") or {}
            base_type = clean_base_type_name(meta.get("base_type"), text)
            if not base_type or "(" in base_type:
                continue
            price_ex = float(it.get("CurrentPrice") or 0.0)
            qty = int(it.get("CurrentQuantity") or 0)
            price_div = (price_ex / divine_price_ex) if divine_price_ex > 0 else 0.0
            items.append({
                "name": text or base_type,
                "base_type": base_type,
                "category_id": cat_id,
                "category_label": cat_label,
                "exalted_value": round(price_ex, 2),
                "divine_value": round(price_div, 3),
                "quantity": qty,
            })
        total_pages = int(data.get("Pages") or 1)
        if page >= total_pages:
            break
        page += 1
    return items


def _fetch_unique_category(league_quoted, cat_id, cat_label, divine_price_ex):
    items = []
    page = 1
    while page <= 5:
        url = f"{API_BASE}/Leagues/{league_quoted}/Uniques/ByCategory?category={cat_id}&page={page}&perPage=250"
        data = _http_get_json(url)
        for it in data.get("Items") or []:
            name = (it.get("Name") or "").strip()
            if not name or name.upper() == "INCOMPLETE":
                continue
            meta = it.get("ItemMetadata") or {}
            # ItemMetadata.base_type vem direto dos itens reais do patch atual na API de trade
            base_type = clean_base_type_name(meta.get("base_type"), it.get("Type"))
            if not base_type:
                continue
            price_ex = float(it.get("CurrentPrice") or 0.0)
            qty = int(it.get("CurrentQuantity") or 0)
            price_div = (price_ex / divine_price_ex) if divine_price_ex > 0 else 0.0
            items.append({
                "name": name,
                "base_type": base_type,
                "category_id": cat_id,
                "category_label": cat_label,
                "exalted_value": round(price_ex, 2),
                "divine_value": round(price_div, 3),
                "quantity": qty,
                "is_chanceable": bool(it.get("IsChanceable", False)),
            })
        total_pages = int(data.get("Pages") or 1)
        if page >= total_pages:
            break
        page += 1
    return items


def _fetch_poe_ninja_exchange_category(league_quoted, ninja_type, cat_id, cat_label):
    """
    Consulta a API oficial de Currency Exchange (Alva) do poe.ninja para PoE2.
    Retorna `(items_list, rates_dict)` com preços reais da Currency Exchange da liga.
    """
    url = f"{POE_NINJA_EXCHANGE_API}?league={league_quoted}&type={ninja_type}"
    data = _http_get_json(url, timeout=10)
    core = data.get("core") or {}
    rates = core.get("rates") or {}

    div_ex = float(rates.get("exalted") or 0.0)
    chaos_per_div = float(rates.get("chaos") or 0.0)

    items_by_id = {}
    for entry in (core.get("items") or []) + (data.get("items") or []):
        eid = (entry.get("id") or "").strip()
        ename = (entry.get("name") or "").strip()
        if eid and ename:
            items_by_id[eid] = ename

    # Caso div_ex não venha em core.rates, deriva da linha 'exalted' (primaryValue = Div por 1 Ex)
    if div_ex <= 0:
        for ln in data.get("lines") or []:
            if ln.get("id") == "exalted" and float(ln.get("primaryValue") or 0.0) > 0:
                div_ex = 1.0 / float(ln["primaryValue"])
                break

    items = []
    for ln in data.get("lines") or []:
        eid = (ln.get("id") or "").strip()
        ename = items_by_id.get(eid, "")
        if not ename or ("(" in ename and cat_id != "uncutgems"):
            continue
        base_type = clean_base_type_name(ename, ename)
        if not base_type:
            continue

        pv = float(ln.get("primaryValue") or 0.0)
        vol = float(ln.get("volumePrimaryValue") or 0.0)
        if eid == "exalted":
            ex_val = 1.0
            div_val = (1.0 / div_ex) if div_ex > 0 else pv
        elif eid == "divine":
            ex_val = div_ex if div_ex > 0 else 0.0
            div_val = 1.0
        elif eid == "chaos" and div_ex > 0 and chaos_per_div > 0:
            ex_val = div_ex / chaos_per_div
            div_val = 1.0 / chaos_per_div
        else:
            div_val = pv
            ex_val = (pv * div_ex) if div_ex > 0 else 0.0

        items.append({
            "name": ename,
            "base_type": base_type,
            "category_id": cat_id,
            "category_label": cat_label,
            "exalted_value": round(ex_val, 2),
            "divine_value": round(div_val, 4),
            "quantity": max(10, int(round(vol * 10))) if vol > 0 else 5,
            "volume_div": round(vol, 2),
            "price_source": "poe.ninja",
        })

    return items, {
        "divine_price_ex": div_ex,
        "chaos_per_div": chaos_per_div,
    }


def fetch_league_economy(league_name=None, divine_price_ex=None, save_cache=True):
    """
    Baixa em paralelo a economia completa da liga combinando:
      1. poe.ninja Currency Exchange (fonte PRIMÁRIA oficial da Alva — cotações reais de Divine/Chaos/Craft/Omens/Abyss/Runes/Essences)
      2. api.poe2scout.com (Uniques + IsChanceable + fallback para itens fora do poe.ninja)
      3. pathofexile.com/api/trade2/data/items (validação 100% oficial dos BaseTypes do patch atual)
    """
    leagues = fetch_leagues()
    if not leagues:
        raise RuntimeError("Não foi possível obter a lista de ligas do api.poe2scout.com.")

    selected = None
    if league_name:
        for l in leagues:
            if l["name"].lower() == league_name.strip().lower():
                selected = l
                break
    if selected is None:
        selected = leagues[0]

    target_league = selected["name"]
    scout_div_ex = float(divine_price_ex or selected.get("divine_price_ex") or 100.0)
    if scout_div_ex <= 0:
        scout_div_ex = 100.0

    league_quoted = urllib.parse.quote(target_league)
    ninja_craft_items = []
    scout_craft_items = []
    unique_items = []
    valid_by_lower = {}
    unique_to_base = {}
    ninja_div_ex = 0.0
    ninja_chaos_per_div = 0.0

    with ThreadPoolExecutor(max_workers=12) as pool:
        futures = [("ggg", pool.submit(fetch_ggg_official_base_types))]
        for ninja_type, cat_id, cat_label in POE_NINJA_EXCHANGE_CATEGORIES:
            futures.append((
                "ninja",
                pool.submit(_fetch_poe_ninja_exchange_category, league_quoted, ninja_type, cat_id, cat_label),
            ))
        for cat_id, cat_label in CURRENCY_CATEGORIES:
            futures.append(("scout_craft", pool.submit(_fetch_currency_category, league_quoted, cat_id, cat_label, scout_div_ex)))
        for cat_id, cat_label in UNIQUE_CATEGORIES:
            futures.append(("unique", pool.submit(_fetch_unique_category, league_quoted, cat_id, cat_label, scout_div_ex)))

        for kind, fut in futures:
            try:
                res = fut.result()
                if kind == "ggg":
                    valid_by_lower, unique_to_base = res
                elif kind == "ninja":
                    items_n, rates_n = res
                    ninja_craft_items.extend(items_n)
                    if rates_n.get("divine_price_ex", 0.0) > 0 and ninja_div_ex <= 0:
                        ninja_div_ex = float(rates_n["divine_price_ex"])
                    if rates_n.get("chaos_per_div", 0.0) > 0 and ninja_chaos_per_div <= 0:
                        ninja_chaos_per_div = float(rates_n["chaos_per_div"])
                elif kind == "scout_craft":
                    scout_craft_items.extend(res)
                else:
                    unique_items.extend(res)
            except Exception:
                # Continua mesmo se uma categoria específica estiver temporariamente vazia/indisponível
                pass

    # Usa a cotação oficial da Currency Exchange (poe.ninja) sempre que disponível!
    div_ex = ninja_div_ex if ninja_div_ex > 0 else scout_div_ex
    chaos_ex = round(div_ex / ninja_chaos_per_div, 2) if (div_ex > 0 and ninja_chaos_per_div > 0) else 0.0

    # Mescla Craft/Moedas: poe.ninja (Alva Exchange real) tem prioridade absoluta; poe2scout entra só como fallback
    craft_by_key = {}
    for it in ninja_craft_items:
        # Recalcula exalted_value caso alguma categoria tenha chegado sem core.rates
        if it["base_type"].lower() == "exalted orb":
            it["exalted_value"] = 1.0
        elif it["base_type"].lower() == "divine orb":
            it["exalted_value"] = round(div_ex, 2)
        elif it["exalted_value"] <= 0 and it.get("divine_value", 0.0) > 0 and div_ex > 0:
            it["exalted_value"] = round(it["divine_value"] * div_ex, 2)
        key = it["base_type"].strip().lower()
        if key not in craft_by_key or it.get("volume_div", 0.0) > craft_by_key[key].get("volume_div", 0.0):
            craft_by_key[key] = it

    # Para itens só presentes no poe2scout (ex: Reliquary Keys), ajusta pela proporção real Divine/Ex
    scout_to_ninja_ratio = (div_ex / scout_div_ex) if (ninja_div_ex > 0 and scout_div_ex > 0) else 1.0
    for it in scout_craft_items:
        key = it["base_type"].strip().lower()
        if key not in craft_by_key:
            it["exalted_value"] = round(float(it.get("exalted_value") or 0.0) * scout_to_ninja_ratio, 2)
            it["price_source"] = "poe2scout"
            craft_by_key[key] = it

    craft_items = list(craft_by_key.values())

    # Alinha Uniques do poe2scout à mesma taxa real Divine/Ex da Currency Exchange (mantendo valor em Divines!)
    if scout_to_ninja_ratio != 1.0:
        for it in unique_items:
            it["exalted_value"] = round(float(it.get("exalted_value") or 0.0) * scout_to_ninja_ratio, 2)

    # Valida e remapeia TODOS os BaseTypes contra o catálogo oficial da GGG do patch atual
    if valid_by_lower:
        validated_craft = []
        for it in craft_items:
            official_bt = resolve_official_base_type(it["base_type"], valid_by_lower)
            if official_bt:
                it["base_type"] = official_bt
                validated_craft.append(it)
        craft_items = validated_craft

        validated_uniques = []
        for it in unique_items:
            official_bt = resolve_official_base_type(
                it["base_type"],
                valid_by_lower,
                unique_name=it.get("name", ""),
                unique_to_base=unique_to_base,
            )
            if official_bt:
                it["base_type"] = official_bt
                validated_uniques.append(it)
        unique_items = validated_uniques

    # Garante cotação exata de Divine Orb e Chaos Orb caso presentes
    for it in craft_items:
        bt_l = it["base_type"].lower()
        if bt_l == "divine orb" and it["exalted_value"] > 0:
            div_ex = it["exalted_value"]
        elif bt_l == "chaos orb" and it["exalted_value"] > 0 and chaos_ex <= 0:
            chaos_ex = it["exalted_value"]

    # Recalcula divine_value com a cotação final e ordena do mais caro para o mais barato
    for bucket in (craft_items, unique_items):
        for it in bucket:
            it["divine_value"] = round(it["exalted_value"] / div_ex, 3) if div_ex > 0 else 0.0
        bucket.sort(key=lambda x: x["exalted_value"], reverse=True)

    # Preserva cotações ao vivo de Bases Brancas (cache de 6h) caso a liga seja a mesma
    prev_cache = load_economy_cache()
    preserved_base_prices = {}
    if isinstance(prev_cache, dict) and prev_cache.get("league") == target_league:
        preserved_base_prices = dict(prev_cache.get("chance_base_prices") or {})

    snapshot = {
        "source": "poe.ninja (Alva Exchange) + poe2scout + pathofexile.com",
        "league": target_league,
        "leagues": [l["name"] for l in leagues],
        "divine_price_ex": round(div_ex, 2),
        "chaos_price_ex": round(chaos_ex, 2),
        "fetched_at": int(time.time()),
        "valid_base_types": sorted(valid_by_lower.values()),
        "craft_items": craft_items,
        "unique_items": unique_items,
        "chance_base_prices": preserved_base_prices,
    }

    if save_cache:
        save_economy_cache(snapshot)
    return snapshot


def save_economy_cache(snapshot):
    path = get_economy_cache_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(snapshot, f, indent=2, ensure_ascii=False)
        return True
    except Exception:
        return False


def load_economy_cache():
    path = get_economy_cache_path()
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and "craft_items" in data and "unique_items" in data:
            return data
    except Exception:
        pass
    return None


def extract_valuable_tiers(
    economy,
    s_tier_div=1.0,
    a_tier_ex=20.0,
    chance_min_div=1.0,
    chance_min_chaos=1.0,
    include_unflagged_chance=True,
    excluded_chance_bases=None,
    custom_chance_bases=None,
    min_quantity=3,
):
    """
    Classifica os dados da liga nos 3 grupos pedidos pelo usuário:
      1. Materiais de Craft & Moedas (S-Tier, A-Tier, B-Tier e C-Tier)
      2. Bases Brancas (Normal) de Orb of Chance cuja PRÓPRIA BASE vale >= `chance_min_chaos` Chaos
         (avaliada ao vivo no Trade2; se ainda não cotada, lista as candidatas aguardando cotação)
      3. Lendários (Uniques) que já dropam caros (S-Tier e A-Tier)
    """
    div_ex = float((economy or {}).get("divine_price_ex") or 100.0)
    chaos_ex = float((economy or {}).get("chaos_price_ex") or max(1.0, div_ex / 20.0))
    s_tier_ex = max(1.0, float(s_tier_div) * div_ex)
    a_tier_ex_val = max(1.0, float(a_tier_ex))
    chance_min_ex = max(1.0, float(chance_min_div) * div_ex)
    chance_base_min_ex = max(0.5, float(chance_min_chaos) * chaos_ex)
    min_qty = max(1, int(min_quantity))

    excluded_norm = {b.strip().lower() for b in (excluded_chance_bases or []) if b and b.strip()}

    # 1. Materiais de Craft & Moedas (S-Tier, A-Tier, B-Tier essencial e C-Tier básico)
    craft_s = []
    craft_a = []
    craft_b = []
    craft_c = []
    seen_craft = set()
    always_s = {"mirror of kalandra", "divine orb", "hinekora's lock"}
    core_b_set = {b.lower() for b in CORE_CRAFT_B_TIER_BASES}
    basic_c_set = {b.lower() for b in BASIC_CRAFT_C_TIER_BASES}

    valid_by_lower = {
        b.lower(): b for b in ((economy or {}).get("valid_base_types") or []) if isinstance(b, str) and b.strip()
    }

    for it in (economy or {}).get("craft_items", []):
        bt = (it.get("base_type") or "").strip()
        bt_low = bt.lower()
        if not bt or bt_low in seen_craft:
            continue
        price_ex = float(it.get("exalted_value") or 0.0)
        qty = int(it.get("quantity") or 0)

        if bt_low in always_s or (price_ex >= s_tier_ex and qty >= min_qty):
            craft_s.append(it)
            seen_craft.add(bt_low)
        elif price_ex >= a_tier_ex_val and qty >= min_qty:
            craft_a.append(it)
            seen_craft.add(bt_low)
        elif bt_low in core_b_set or (price_ex >= 1.0 and qty >= min_qty):
            craft_b.append(it)
            seen_craft.add(bt_low)
        elif bt_low in basic_c_set or qty >= min_qty:
            craft_c.append(it)
            seen_craft.add(bt_low)

    # Garante que TODAS as moedas essenciais de craft do PoE2 estejam no B-Tier (mesmo fora do poe2scout)
    for core_bt in CORE_CRAFT_B_TIER_BASES:
        resolved = resolve_official_base_type(core_bt, valid_by_lower) if valid_by_lower else core_bt
        if resolved and resolved.lower() not in seen_craft:
            craft_b.append({
                "name": resolved,
                "base_type": resolved,
                "category_id": "currency",
                "category_label": "Craft Essencial",
                "exalted_value": 1.0 if resolved.lower() == "exalted orb" else 0.0,
                "divine_value": 0.0,
                "quantity": 999,
            })
            seen_craft.add(resolved.lower())

    # Garante que moedas básicas e shards estejam sempre legíveis no C-Tier
    for basic_bt in BASIC_CRAFT_C_TIER_BASES:
        resolved = resolve_official_base_type(basic_bt, valid_by_lower) if valid_by_lower else basic_bt
        if resolved and resolved.lower() not in seen_craft:
            craft_c.append({
                "name": resolved,
                "base_type": resolved,
                "category_id": "currency",
                "category_label": "Craft Básico",
                "exalted_value": 0.0,
                "divine_value": 0.0,
                "quantity": 999,
            })
            seen_craft.add(resolved.lower())

    # 2. Bases Brancas de Orb of Chance (candidatas cujo Unique >= 1 Div, filtradas pelo preço REAL da Base Branca >= X Chaos!)
    chance_map = {}
    base_prices = (economy or {}).get("chance_base_prices") or {}
    has_any_base_quotes = any(
        isinstance(v, dict) and float(v.get("fetched_at") or 0.0) > 0
        for v in base_prices.values()
    )

    for it in (economy or {}).get("unique_items", []):
        bt = (it.get("base_type") or "").strip()
        bt_low = bt.lower()
        if not bt or bt_low in excluded_norm or bt_low in NON_CHANCEABLE_BASES:
            continue
        if it.get("category_id") == "jewel":
            continue
        price_ex = float(it.get("exalted_value") or 0.0)
        qty = int(it.get("quantity") or 0)
        if price_ex < chance_min_ex or qty < min_qty:
            continue

        is_flagged = bool(it.get("is_chanceable", False))
        if not is_flagged and not include_unflagged_chance:
            continue

        existing = chance_map.get(bt_low)
        if existing is None or price_ex > existing["exalted_value"]:
            bp = base_prices.get(bt_low) if isinstance(base_prices.get(bt_low), dict) else None
            base_checked = bool(bp and float(bp.get("fetched_at") or 0.0) > 0)
            base_ex = float(bp.get("median_ex") or 0.0) if base_checked else 0.0
            base_chaos = float(bp.get("median_chaos") or (base_ex / chaos_ex if chaos_ex > 0 else 0.0)) if base_checked else 0.0
            base_div = float(bp.get("divine_value") or (base_ex / div_ex if div_ex > 0 else 0.0)) if base_checked else 0.0
            chance_map[bt_low] = {
                "base_type": bt,
                "target_unique": it.get("name", ""),
                "category_label": it.get("category_label", ""),
                "exalted_value": price_ex,
                "divine_value": round(price_ex / div_ex, 2) if div_ex > 0 else 0.0,
                "base_price_checked": base_checked,
                "base_exalted_value": round(base_ex, 2),
                "base_chaos_value": round(base_chaos, 2),
                "base_divine_value": round(base_div, 3),
                "base_min_display": (bp.get("min_display") or "") if base_checked else "",
                "quantity": qty,
                "is_chanceable_flagged": is_flagged,
                "is_custom": False,
            }

    for custom_bt in (custom_chance_bases or []):
        bt = resolve_official_base_type(custom_bt, valid_by_lower) if valid_by_lower else clean_base_type_name(custom_bt)
        bt_low = bt.lower()
        if bt and bt_low not in excluded_norm and bt_low not in chance_map:
            bp = base_prices.get(bt_low) if isinstance(base_prices.get(bt_low), dict) else None
            base_checked = bool(bp and float(bp.get("fetched_at") or 0.0) > 0)
            base_ex = float(bp.get("median_ex") or chance_base_min_ex) if base_checked else chance_base_min_ex
            base_chaos = float(bp.get("median_chaos") or float(chance_min_chaos)) if base_checked else float(chance_min_chaos)
            chance_map[bt_low] = {
                "base_type": bt,
                "target_unique": "Base personalizada",
                "category_label": "Manual",
                "exalted_value": chance_min_ex,
                "divine_value": round(float(chance_min_div), 2),
                "base_price_checked": base_checked,
                "base_exalted_value": round(base_ex, 2),
                "base_chaos_value": round(base_chaos, 2),
                "base_divine_value": round(base_ex / div_ex, 3) if div_ex > 0 else 0.0,
                "base_min_display": (bp.get("min_display") or "") if base_checked else "",
                "quantity": 999,
                "is_chanceable_flagged": True,
                "is_custom": True,
            }

    all_chance_candidates = sorted(chance_map.values(), key=lambda x: x["exalted_value"], reverse=True)
    chance_bases = []
    chance_bases_cheap = []
    for entry in all_chance_candidates:
        if entry.get("is_custom"):
            chance_bases.append(entry)
        elif entry.get("base_price_checked"):
            if entry["base_exalted_value"] >= chance_base_min_ex:
                chance_bases.append(entry)
            else:
                chance_bases_cheap.append(entry)
        elif not has_any_base_quotes:
            # Enquanto nenhuma cotação de base branca foi feita ainda, exibe candidatas marcadas como "não cotadas"
            chance_bases.append(entry)
        else:
            # Já existem cotações na liga: bases ainda não cotadas vão para a fila pendente (não sujam o filtro)
            chance_bases_cheap.append(entry)

    if has_any_base_quotes:
        chance_bases.sort(key=lambda x: (x.get("base_exalted_value", 0.0), x["exalted_value"]), reverse=True)
        chance_bases_cheap.sort(key=lambda x: (x.get("base_exalted_value", 0.0), x["exalted_value"]), reverse=True)

    # 3. Lendários (Uniques) caros que já dropam prontos (agrupados por BaseType para o filtro)
    unique_best_by_base = {}
    for it in (economy or {}).get("unique_items", []):
        bt = (it.get("base_type") or "").strip()
        bt_low = bt.lower()
        if not bt or bt_low in ("ring", "amulet", "belt", "jewel"):
            continue
        price_ex = float(it.get("exalted_value") or 0.0)
        qty = int(it.get("quantity") or 0)
        if price_ex < a_tier_ex_val or qty < min_qty:
            continue
        prev = unique_best_by_base.get(bt_low)
        if prev is None or price_ex > prev["exalted_value"]:
            unique_best_by_base[bt_low] = it

    unique_s = []
    unique_a = []
    for it in sorted(unique_best_by_base.values(), key=lambda x: x["exalted_value"], reverse=True):
        if float(it["exalted_value"]) >= s_tier_ex:
            unique_s.append(it)
        else:
            unique_a.append(it)

    return {
        "league": (economy or {}).get("league", ""),
        "divine_price_ex": div_ex,
        "chaos_price_ex": chaos_ex,
        "craft_s_tier": craft_s,
        "craft_a_tier": craft_a,
        "craft_b_tier": craft_b,
        "craft_c_tier": craft_c,
        "chance_bases": chance_bases,
        "chance_bases_cheap": chance_bases_cheap,
        "chance_candidates": all_chance_candidates,
        "has_chance_base_quotes": has_any_base_quotes,
        "unique_s_tier": unique_s,
        "unique_a_tier": unique_a,
    }


def format_price_label(exalted_value, divine_value):
    div = float(divine_value or 0.0)
    ex = float(exalted_value or 0.0)
    if div >= 10.0:
        return f"{div:,.0f} Div"
    if div >= 1.0:
        return f"{div:.1f} Div"
    if ex >= 1.0:
        return f"{ex:,.0f} Ex"
    if ex > 0:
        return f"{ex:.2f} Ex"
    return "< 1 Ex"


def parse_clipboard_item_header(raw_item_text):
    """
    Extrai Item Class, Rarity, Name e BaseType do texto copiado do PoE2 com Ctrl+C.
    Funciona para Moedas, Omens, Soul Cores, Uniques, Bases Brancas e Raros.
    """
    if not raw_item_text:
        return {"item_class": "", "rarity": "", "name": "", "base_type": ""}

    lines = [ln.strip() for ln in str(raw_item_text).replace("\r\n", "\n").split("\n")]
    header_lines = []
    for ln in lines:
        if ln == "--------":
            break
        if ln:
            header_lines.append(ln)

    item_class = ""
    rarity = ""
    body = []
    for ln in header_lines:
        low = ln.lower()
        if low.startswith("item class:"):
            item_class = ln.split(":", 1)[1].strip()
        elif low.startswith("rarity:"):
            rarity = ln.split(":", 1)[1].strip().upper()
        else:
            body.append(ln)

    name = ""
    base_type = ""
    if len(body) >= 2:
        name = body[0]
        base_type = body[1]
    elif len(body) == 1:
        name = body[0]
        base_type = body[0]

    # Remove prefixo 'Superior ' de itens brancos com qualidade (ex: 'Superior Heavy Belt')
    if rarity == "NORMAL" and base_type.lower().startswith("superior "):
        base_type = base_type[9:].strip()
        if name.lower().startswith("superior "):
            name = name[9:].strip()

    return {
        "item_class": item_class,
        "rarity": rarity,
        "name": name,
        "base_type": clean_base_type_name(base_type),
    }


def lookup_item_market_info(
    raw_item_text,
    economy,
    s_tier_div=1.0,
    a_tier_ex=20.0,
    chance_min_div=1.0,
    chance_min_chaos=1.0,
    include_unflagged_chance=True,
    custom_chance_bases=None,
):
    """
    Consulta rapidamente no cache local de economia da liga:
      - Se é Moeda / Omen / Soul Core / Craft material -> retorna preço + selo BOM PARA VENDA (S/A)
      - Se é Base Branca (Rarity Normal) de Orb of Chance -> retorna selo BASE DE CHANCE + Unique alvo + valor
      - Se é Lendário (Rarity Unique) -> retorna preço na liga + selo BOM PARA VENDA se caro
    Retorna None se não houver informação relevante de mercado para o item.
    """
    if not economy or not raw_item_text:
        return None

    hdr = parse_clipboard_item_header(raw_item_text)
    rarity = hdr["rarity"]
    name = hdr["name"]
    base_type = hdr["base_type"]
    if not name and not base_type:
        return None

    league = economy.get("league", "")
    div_ex = float(economy.get("divine_price_ex") or 100.0)
    s_tier_ex = max(1.0, float(s_tier_div) * div_ex)
    a_tier_ex_val = max(1.0, float(a_tier_ex))
    chance_min_ex = max(1.0, float(chance_min_div) * div_ex)

    name_low = name.lower()
    base_low = base_type.lower()

    # 1. Verifica se é item de Craft / Moeda / Omen / Soul Core / Fragmento / Gema Lineage
    if rarity in ("CURRENCY", "GEM", "NORMAL", ""):
        for it in economy.get("craft_items", []):
            bt_low = (it.get("base_type") or "").strip().lower()
            it_name_low = (it.get("name") or "").strip().lower()
            if (name_low and name_low in (bt_low, it_name_low)) or (base_low and base_low in (bt_low, it_name_low)):
                ex_val = float(it.get("exalted_value") or 0.0)
                div_val = float(it.get("divine_value") or 0.0)
                price_str = format_price_label(ex_val, div_val)
                is_s = ex_val >= s_tier_ex or bt_low in ("mirror of kalandra", "divine orb", "hinekora's lock")
                is_a = (not is_s) and ex_val >= a_tier_ex_val
                if is_s:
                    badge = "💰 BOM PARA VENDA (S-TIER)"
                    color = "#33ff77"
                    tier = "S"
                elif is_a:
                    badge = "💰 BOM PARA VENDA (A-TIER)"
                    color = "#facc15"
                    tier = "A"
                else:
                    badge = "💎 ITEM DE CRAFT / MOEDA"
                    color = "#38bdf8"
                    tier = "B"
                chaos_ex = float(economy.get("chaos_price_ex") or 0.0)
                extra_curr = ""
                if chaos_ex > 0 and bt_low not in ("chaos orb", "exalted orb") and ex_val >= chaos_ex * 0.5 and div_val < 0.8:
                    extra_curr = f"  (~{ex_val / chaos_ex:.1f} Chaos)"
                src_lbl = "Exchange poe.ninja" if it.get("price_source") == "poe.ninja" else "Mercado da Liga"
                return {
                    "kind": "craft",
                    "tier": tier,
                    "good_to_sell": is_s or is_a,
                    "badge": badge,
                    "color": color,
                    "headline": f"{it.get('name', base_type)}  •  ~{price_str}{extra_curr}",
                    "subline": f"{it.get('category_label', 'Craft')}  |  {src_lbl}  |  Liga: {league}  ({ex_val:,.1f} Ex)",
                    "exalted_value": ex_val,
                    "divine_value": div_val,
                    "league": league,
                    "item_name": it.get("name", name),
                    "base_type": it.get("base_type", base_type),
                    "rarity": rarity or "CURRENCY",
                }

    # 2. Verifica se é Base Branca (Rarity Normal) de Orb of Chance
    if rarity == "NORMAL" and base_low and base_low not in NON_CHANCEABLE_BASES:
        best_unique = None
        for it in economy.get("unique_items", []):
            if it.get("category_id") == "jewel":
                continue
            if (it.get("base_type") or "").strip().lower() != base_low:
                continue
            ex_val = float(it.get("exalted_value") or 0.0)
            qty = int(it.get("quantity") or 0)
            if ex_val < chance_min_ex or qty < 3:
                continue
            if not it.get("is_chanceable", False) and not include_unflagged_chance:
                continue
            if best_unique is None or ex_val > float(best_unique.get("exalted_value") or 0.0):
                best_unique = it

        if best_unique is not None:
            ex_val = float(best_unique.get("exalted_value") or 0.0)
            div_val = float(best_unique.get("divine_value") or 0.0)
            price_str = format_price_label(ex_val, div_val)
            chaos_ex = float(economy.get("chaos_price_ex") or max(1.0, div_ex / 20.0))
            bp = ((economy.get("chance_base_prices") or {}).get(base_low))
            if isinstance(bp, dict) and float(bp.get("fetched_at") or 0.0) > 0:
                b_ex = float(bp.get("median_ex") or 0.0)
                b_ch = float(bp.get("median_chaos") or (b_ex / chaos_ex if chaos_ex > 0 else 0.0))
                is_val = b_ex >= max(0.5, float(chance_min_chaos) * chaos_ex)
                badge = (
                    f"✨ BASE BRANCA VALIOSA (≥ {chance_min_chaos:g} Chaos) — BOA PARA VENDA!"
                    if is_val
                    else f"✨ BASE DE CHANCE BARATA (< {chance_min_chaos:g} Chaos)"
                )
                return {
                    "kind": "chance_base",
                    "tier": "CHANCE",
                    "good_to_sell": is_val,
                    "badge": badge,
                    "color": "#33ff77" if is_val else "#e879f9",
                    "headline": f"Base Branca: ~{b_ch:.1f} Chaos ({b_ex:.0f} Ex)  •  Alvo: {best_unique.get('name')} (~{price_str})",
                    "subline": f"Base Normal '{base_type}' (Menor: {bp.get('min_display', '—')})  |  Liga: {league}",
                    "exalted_value": b_ex,
                    "divine_value": round(b_ex / div_ex, 3) if div_ex > 0 else 0.0,
                    "league": league,
                    "item_name": name or base_type,
                    "base_type": base_type,
                    "rarity": "NORMAL",
                }
            return {
                "kind": "chance_base",
                "tier": "CHANCE",
                "good_to_sell": True,
                "badge": "✨ BASE DE CHANCE — CONFERINDO PREÇO DA BASE...",
                "color": "#e879f9",
                "headline": f"Pode virar: {best_unique.get('name')} (~{price_str})",
                "subline": f"Base Normal '{base_type}' para Orb of Chance  |  Liga: {league}",
                "exalted_value": ex_val,
                "divine_value": div_val,
                "league": league,
                "item_name": name or base_type,
                "base_type": base_type,
                "rarity": "NORMAL",
            }

        custom_set = {c.strip().lower() for c in (custom_chance_bases or []) if c and c.strip()}
        if base_low in custom_set:
            return {
                "kind": "chance_base",
                "tier": "CHANCE",
                "good_to_sell": True,
                "badge": "✨ BASE DE CHANCE (MANUAL) — GUARDAR!",
                "color": "#e879f9",
                "headline": f"Base marcada manualmente: {base_type}",
                "subline": f"Salva na sua lista de Bases de Chance  |  Liga: {league}",
                "exalted_value": chance_min_ex,
                "divine_value": float(chance_min_div),
                "league": league,
                "item_name": name or base_type,
                "base_type": base_type,
                "rarity": "NORMAL",
            }

    # 3. Verifica se é Lendário (Rarity Unique)
    if rarity == "UNIQUE":
        matched = None
        for it in economy.get("unique_items", []):
            if (it.get("name") or "").strip().lower() == name_low:
                matched = it
                break
        if matched is None and base_low:
            # Fallback para Uniques ainda não identificados (Unidentified): pega o Unique mais caro dessa base!
            candidates = [
                it for it in economy.get("unique_items", [])
                if (it.get("base_type") or "").strip().lower() == base_low and int(it.get("quantity") or 0) >= 3
            ]
            if candidates:
                candidates.sort(key=lambda x: float(x.get("exalted_value") or 0.0), reverse=True)
                matched = candidates[0]

        if matched is not None:
            ex_val = float(matched.get("exalted_value") or 0.0)
            div_val = float(matched.get("divine_value") or 0.0)
            price_str = format_price_label(ex_val, div_val)
            is_s = ex_val >= s_tier_ex
            is_a = (not is_s) and ex_val >= a_tier_ex_val
            if is_s:
                badge = "💰 LENDÁRIO CARO — BOM PARA VENDA (S-TIER)!"
                color = "#33ff77"
                tier = "S"
            elif is_a:
                badge = "💰 BOM PARA VENDA (A-TIER)"
                color = "#facc15"
                tier = "A"
            else:
                badge = "🏷 PREÇO NA LIGA (BAIXO VALOR)"
                color = "#94a3b8"
                tier = "LOW"
            return {
                "kind": "unique",
                "tier": tier,
                "good_to_sell": is_s or is_a,
                "badge": badge,
                "color": color,
                "headline": f"{matched.get('name', name)}  •  ~{price_str}",
                "subline": f"Base: {matched.get('base_type', base_type)}  |  Liga: {league}  ({ex_val:,.0f} Ex)",
                "exalted_value": ex_val,
                "divine_value": div_val,
                "league": league,
                "item_name": matched.get("name", name),
                "base_type": matched.get("base_type", base_type),
                "rarity": "UNIQUE",
            }

    return None


_AUTO_REFRESH_LOCK = threading.Lock()
_AUTO_REFRESH_RUNNING = False


def refresh_economy_cache_async(force=False, max_age_seconds=1800, league=None, on_done=None):
    """
    Atualiza o cache local de economia da liga (poe.ninja Exchange + poe2scout) em segundo plano.
    Se force=False, só atualiza se o cache estiver ausente ou mais velho que max_age_seconds.
    """
    global _AUTO_REFRESH_RUNNING
    with _AUTO_REFRESH_LOCK:
        if _AUTO_REFRESH_RUNNING:
            return False
        if not force:
            cache_path = get_economy_cache_path()
            if os.path.isfile(cache_path):
                try:
                    age = time.time() - os.path.getmtime(cache_path)
                    if age < max_age_seconds:
                        cached = load_economy_cache()
                        if on_done and cached:
                            on_done({"ok": True, "cached": True, "economy": cached})
                        return False
                except OSError:
                    pass
        _AUTO_REFRESH_RUNNING = True

    def _worker():
        global _AUTO_REFRESH_RUNNING
        try:
            target_league = league
            if not target_league:
                prev = load_economy_cache()
                if prev and prev.get("league"):
                    target_league = prev["league"]
            if not target_league:
                leagues = fetch_leagues()
                target_league = leagues[0]["value"] if leagues else "Conquerors of Wraeclast"
            eco = fetch_league_economy(league_name=target_league, save_cache=True)
            if on_done:
                on_done({"ok": True, "cached": False, "economy": eco})
        except Exception as e:
            if on_done:
                on_done({"ok": False, "error": str(e)})
        finally:
            with _AUTO_REFRESH_LOCK:
                _AUTO_REFRESH_RUNNING = False

    threading.Thread(target=_worker, daemon=True).start()
    return True

