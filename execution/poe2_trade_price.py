from datetime import datetime, timezone
import json
import math
import os
import re
import threading
import time
import urllib.parse

import requests

try:
    from app_paths import get_app_data_dir
    from poe2_economy import (
        format_price_label,
        load_economy_cache,
        parse_clipboard_item_header,
    )
except ImportError:
    from execution.app_paths import get_app_data_dir
    from execution.poe2_economy import (
        format_price_label,
        load_economy_cache,
        parse_clipboard_item_header,
    )

TRADE2_BASE = "https://www.pathofexile.com/api/trade2"
USER_AGENT = "OAuth poe2-bot/2.2.1 (contact: https://github.com/FallenGod666/PoE2-Bot)"
STATS_CACHE_FILE = "trade2_stats_cache.json"
STATS_CACHE_TTL_SECONDS = 86400  # 24 horas
ITEMS_CACHE_FILE = "trade2_items_cache.json"
ITEMS_CACHE_TTL_SECONDS = 7 * 86400  # 7 dias

# Mapeamento de "Item Class:" do Ctrl+C do PoE2 para category ID oficial da Trade2 API
ITEM_CLASS_TO_CATEGORY = {
    "boots": "armour.boots",
    "gloves": "armour.gloves",
    "helmets": "armour.helmet",
    "body armours": "armour.chest",
    "quivers": "armour.quiver",
    "shields": "armour.shield",
    "bucklers": "armour.buckler",
    "foci": "armour.focus",
    "amulets": "accessory.amulet",
    "rings": "accessory.ring",
    "belts": "accessory.belt",
    "bows": "weapon.bow",
    "crossbows": "weapon.crossbow",
    "wands": "weapon.wand",
    "sceptres": "weapon.sceptre",
    "staves": "weapon.staff",
    "quarterstaves": "weapon.warstaff",
    "one hand swords": "weapon.onesword",
    "two hand swords": "weapon.twosword",
    "one hand axes": "weapon.oneaxe",
    "two hand axes": "weapon.twoaxe",
    "one hand maces": "weapon.onemace",
    "two hand maces": "weapon.twomace",
    "spears": "weapon.spear",
    "flails": "weapon.flail",
    "daggers": "weapon.dagger",
    "claws": "weapon.claw",
    "talismans": "weapon.talisman",
    "traps": "weapon.trap",
    "jewels": "jewel",
}

# Skills genéricas presentes em praticamente toda a classe (não tornam a base exclusiva)
_GENERIC_CLASS_SKILLS = {
    "raise shield",
    "parry",
    "spear throw",
    "block",
    "shrapnel trap",
}

# Padrões de implícitos exclusivos/endgame em Joias e Quivers que justificam travar BaseType
_SPECIAL_JEWELLERY_IMPLICIT_PATTERNS = (
    "maximum quality is",          # Breach Ring (40% Quality!)
    "additional skill slot",       # Unset Ring
    "prefix modifier allowed",     # Anéis/Amuletos especiais com slot extra/reduzido
    "suffix modifier allowed",
    "grants skill:",               # Amuletos que concedem aura/skill
    "runic ward",                  # Bases Runic Ward
    "converted to life costs",
    "to spirit",                   # Solar Amulet
    "all elemental resistances",   # Prismatic Ring / Pearlescent Amulet
    "all attributes",              # Stellar Amulet
    "chaos resistance",            # Amethyst Ring
    "rarity of items found",       # Gold Amulet / Golden Obi
)

# Regras de pontuação para identificar prefixos/sufixos valiosos em itens Raros/Mágicos no PoE2
# Ancoradas com '^' para não dar falso positivo em mods de Companions/Minions/Monsters!
# (pattern_regex, priority_score, min_threshold_to_count, short_label)
VALUABLE_EXPLICIT_RULES = [
    # Tier S — Multiplicadores de Classe / Build-Defining (prio 94-100)
    (r"^\+# to level of all .+ skills$", 100, 1, "+Lvl Skills"),
    (r"^bow attacks fire (#|an) additional arrow", 98, 0, "+Arrow"),
    (r"^(attacks|grenade skills) fire an additional projectile$", 98, 0, "+Proj"),
    (r"^#% surpassing chance to fire an additional projectile$", 95, 10, "+Proj Chance"),
    (r"^#% increased movement speed$", 96, 15, "Move Speed"),
    (r"^#% of evasion rating also grants elemental damage reduction$", 96, 6, "Eva->Ele Red"),
    (r"^#% of current energy shield also grants elemental damage reduction$", 96, 6, "ES->Ele Red"),
    (r"^\+# to spirit$", 95, 20, "Spirit"),
    (r"^#% increased spirit$", 95, 20, "% Spirit"),
    (r"^has # charm slots?$", 95, 3, "3 Charm Slots"),
    (r"^gain deflection rating equal to #% of (evasion rating|armour)$", 95, 12, "Deflection"),
    (r"^\+?#% of armour also applies to elemental damage$", 95, 20, "Armour->Ele"),
    (r"^#% increased bonuses gained from equipped quiver$", 95, 12, "Quiver Bonus"),
    (r"^#% increased attributes$", 95, 4, "% Attributes"),
    (r"^\+?# to maximum number of summoned totems", 95, 1, "+Max Totems"),
    (r"^\+?# to ballista totem limit$", 95, 1, "+Ballista"),
    (r"^\+?#% to maximum (fire|cold|lightning|all elemental) resistance$", 94, 1, "+Max Res"),
    (r"^#% increased spirit reservation efficiency", 94, 5, "Spirit Eff"),
    (r"^undead minions have #% reduced reservation$", 94, 8, "Minion Reserv"),
    (r"^#% increased reservation efficiency of (minion|totem) skills$", 92, 8, "Reserv Eff"),
    (r"^#% increased effect of socketed items$", 92, 10, "Socket Effect"),
    (r"^#% of physical damage taken as (fire|cold|lightning|chaos) damage$", 92, 6, "Phys Taken As"),
    (r"^#% additional physical damage reduction$", 90, 4, "Phys Dmg Red"),
    (r"^#% increased shade duration$", 90, 15, "Shade Dur"),
    (r"^gain #% of damage as extra ", 90, 8, "Extra Dmg"),
    (r"^(attacks|spells) gain #% of (physical )?damage as extra ", 90, 8, "Extra Dmg"),
    (r"^#% increased skill speed$", 90, 5, "Skill Speed"),
    (r"^#% increased maximum mana$", 90, 5, "% Max Mana"),
    (r"^#% increased maximum life$", 89, 4, "% Max Life"),
    (r"^#% chance to gain a power charge on critical hit$", 90, 10, "Power on Crit"),
    # Tier A — Ofensivos, Quivers, Crossbows, Minions & Crit (prio 84-89)
    (r"^#% increased damage with bow skills$", 89, 25, "Bow Skill Dmg"),
    (r"^#% increased (crossbow )?reload speed$", 88, 15, "Reload Speed"),
    (r"^#% increased (damage|critical hit chance) with ambushing skills$", 88, 20, "Ambush"),
    (r"^#% increased damage with shades$", 88, 20, "Shade Dmg"),
    (r"^#% increased elemental damage with attacks$", 88, 30, "% Ele Atk"),
    (r"^#% increased global (defences|armour, evasion and energy shield)$", 88, 15, "Global Def"),
    (r"^allies in your presence deal #% increased damage$", 88, 20, "Allies Dmg"),
    (r"^allies in your presence have #% increased attack (and cast )?speed$", 86, 8, "Allies Speed"),
    (r"^allies in your presence have (\+?#% to|#% increased) critical (hit chance|damage bonus)$", 86, 15, "Allies Crit"),
    (r"^minions have #% increased maximum life$", 86, 15, "Minion Life"),
    (r"^minions have #% increased attack and cast speed$", 86, 10, "Minion Speed"),
    (r"^minions have #% increased critical (hit chance|damage bonus)$", 85, 15, "Minion Crit"),
    (r"^minions have \+?#% to all elemental resistances$", 84, 15, "Minion Res"),
    (r"^minions deal #% increased damage$", 84, 20, "Minion Dmg"),
    (r"^#% increased attack speed$", 86, 8, "Atk Speed"),
    (r"^#% increased cast speed$", 86, 10, "Cast Speed"),
    (r"^#% increased critical hit chance$", 84, 15, "Crit Chance"),
    (r"^#% increased critical hit chance for (spells|attacks)$", 86, 20, "Crit Chance"),
    (r"^\+?#% to critical hit chance$", 86, 1, "+Crit Chance"),
    (r"^\+?#% to critical damage bonus$", 88, 15, "Crit Bonus"),
    (r"^#% increased critical (spell )?damage bonus( for attack damage| with spears)?$", 87, 15, "Crit Bonus"),
    (r"^#% increased magnitude of critical weakness inflicted$", 86, 15, "Crit Weakness"),
    (r"^#% increased impale magnitude$", 85, 15, "Impale Mag"),
    (r"^adds # to # physical damage( to attacks)?$", 84, 8, "Flat Phys"),
    (r"^adds # to # lightning damage( to attacks)?$", 82, 10, "Flat Light"),
    (r"^adds # to # cold damage( to attacks)?$", 82, 10, "Flat Cold"),
    (r"^adds # to # fire damage( to attacks)?$", 82, 10, "Flat Fire"),
    (r"^#% increased physical damage$", 84, 60, "% Phys Dmg"),
    (r"^#% increased spell( physical)? damage$", 84, 35, "% Spell Dmg"),
    (r"^#% increased (lightning|cold|fire|chaos|elemental) damage$", 84, 35, "% Ele/Chaos Dmg"),
    (r"^#% increased (projectile|melee|attack|grenade) damage$", 84, 25, "% Dmg"),
    (r"^#% increased damage with (bows|crossbows|daggers|maces|quarterstaves|spears|swords)$", 84, 25, "% Weapon Dmg"),
    (r"^hits with this weapon penetrate #% (lightning|cold|fire) resistance$", 84, 10, "Ele Pen"),
    (r"^#% increased cooldown recovery rate( for grenade skills)?$", 84, 10, "CDR"),
    (r"^#% increased block chance$", 84, 15, "Block"),
    (r"^#% increased mana cost efficiency( of spells)?$", 84, 10, "Mana Cost Eff"),
    (r"^#% increased (curse magnitudes|effect of your mark skills)$", 84, 12, "Curse/Mark Eff"),
    (r"^#% faster start of energy shield recharge$", 84, 20, "ES Start"),
    (r"^#% increased energy shield (recharge|recovery) rate$", 83, 20, "ES Recharge"),
    (r"^#% increased projectile speed( with this weapon| for spell skills)?$", 84, 20, "Proj Speed"),
    (r"^#% increased area of effect( for attacks)?$", 82, 15, "AoE"),
    (r"^#% increased skill effect duration$", 82, 15, "Skill Dur"),
    (r"^gain # (mana|life) per enemy hit with attacks$", 84, 4, "On Hit"),
    (r"^recover #% of maximum (mana|life) on kill$", 84, 2, "Recover Kill"),
    (r"^gain # mana per enemy killed$", 78, 12, "Mana on Kill"),
    (r"^leech(es)? #% of physical( attack)? damage as (mana|life)$", 82, 3, "Leech"),
    (r"^\+?# to maximum rage$", 82, 4, "+Max Rage"),
    (r"^#% increased maximum runic ward$", 84, 20, "% Ward"),
    (r"^\+?# to maximum runic ward$", 82, 30, "+Ward"),
    (r"^#% increased magnitude of (shock|ignite|poison|bleeding|ailments)", 80, 15, "Ailment Mag"),
    (r"^#% of damage taken recouped as (life|mana)$", 78, 10, "Recoup"),
    (r"^#% increased rarity of items found$", 80, 15, "Rarity"),
    # Tier B — Defesas, Sustain & Atributos (prio 60-82)
    (r"^\+# to maximum life$", 78, 50, "Life"),
    (r"^# life regeneration per second$", 76, 20, "Life Regen"),
    (r"^regenerate #% of maximum life per second$", 80, 1, "% Life Regen"),
    (r"^#% increased life regeneration rate$", 76, 20, "% Life Regen"),
    (r"^\+# to maximum energy shield$", 78, 40, "Flat ES"),
    (r"^#% increased (maximum )?energy shield$", 78, 30, "% ES"),
    (r"^#% increased evasion rating$", 76, 20, "% Evasion"),
    (r"^#% increased armour$", 76, 20, "% Armour"),
    (r"^\+#% to chaos resistance$", 80, 13, "Chaos Res"),
    (r"^\+#% to all elemental resistances$", 82, 10, "All Res"),
    (r"^\+#% to (fire|cold|lightning) resistance$", 72, 20, "Ele Res"),
    (r"^\+# to all attributes$", 78, 12, "All Attr"),
    (r"^\+# to (strength|dexterity|intelligence)$", 68, 20, "Attr"),
    (r"^#% increased mana regeneration rate$", 74, 25, "Mana Regen"),
    (r"^\+# to maximum mana$", 66, 65, "Mana"),
    (r"^\+# to accuracy rating$", 60, 180, "Accuracy"),
    (r"^\+# to evasion rating$", 60, 150, "Evasion"),
]

# Regras dedicadas para Jewels Raras/Mágicas do PoE2 (Ruby, Emerald, Sapphire e Time-Lost)
# Ranges calibrados especificamente para rolls de Joias (bem menores que armaduras/armas!)
# (pattern_regex, priority_score, min_threshold_to_count, short_label)
JEWEL_VALUABLE_RULES = [
    # Ultra-meta / Corrupted / Time-Lost (prio 93-98)
    (r"corrupted blood cannot be inflicted on you", 98, 0, "No Corrupted Blood"),
    (r"#% increased maximum energy shield", 97, 10, "% Max ES"),
    (r"\+?#% to maximum (fire|cold|lightning|all elemental) resistance", 96, 1, "+Max Res"),
    (r"#% increased bonuses gained from equipped quiver", 96, 6, "Quiver Bonus"),
    (r"^(small|notable) passive skills in radius also grant .+", 95, 1, "Time-Lost Radius"),
    (r"recover #% of maximum (mana|life) on kill", 93, 1, "Recover on Kill"),
    (r"#% increased movement speed", 92, 2, "Move Speed"),
    # Ofensivos & Crit (prio 83-91)
    (r"#% increased critical (spell )?damage bonus", 91, 8, "Crit Bonus"),
    (r"#% increased critical hit chance", 89, 8, "Crit Chance"),
    (r"#% increased (attack|cast) speed", 89, 3, "Atk/Cast Speed"),
    (r"#% increased magnitude of (shock|ignite|poison|bleeding|ailments|damaging ailments)", 87, 8, "Ailment Mag"),
    (r"minions deal #% increased damage", 87, 8, "Minion Dmg"),
    (r"minions have #% increased (attack and cast speed|critical|maximum life)", 85, 4, "Minion Stat"),
    (r"gain # rage on melee hit", 86, 1, "Rage on Hit"),
    (r"#% increased (spell|attack|projectile|melee|elemental|lightning|cold|fire|chaos|physical) damage", 84, 8, "Inc Dmg"),
    (r"#% increased damage with (bows|crossbows|quarterstaves|spears|maces|wands|staves|two handed|one handed)", 83, 8, "Weapon Dmg"),
    (r"damage penetrates #% (fire|cold|lightning|elemental) resistance", 84, 4, "Ele Pen"),
    # Defensivos & Utilidade (prio 74-85)
    (r"#% increased block chance", 85, 4, "Block Chance"),
    (r"#% faster start of energy shield recharge", 85, 8, "ES Recharge Start"),
    (r"#% increased energy shield recharge rate", 82, 8, "ES Recharge"),
    (r"#% increased (area of effect|presence area of effect)", 82, 6, "AoE"),
    (r"\+?#% to all elemental resistances", 82, 5, "All Res"),
    (r"\+?#% to chaos resistance", 82, 7, "Chaos Res"),
    (r"#% increased mana regeneration rate", 81, 10, "Mana Regen"),
    (r"add #% of maximum energy shield to your (stun|ailment) threshold", 80, 8, "ES Threshold"),
    (r"#% increased rarity of items found", 80, 6, "Rarity"),
    (r"#% increased (evasion rating|armour|armour and evasion|armour and energy shield|evasion and energy shield)", 79, 10, "Defences"),
    (r"#% increased (skill effect duration|curse effect|effect of your curses|warcry speed|totem damage)", 78, 6, "Utility"),
    (r"\+?#% to (fire|cold|lightning) resistance", 76, 8, "Ele Res"),
    (r"\+# to (strength|dexterity|intelligence|all attributes)", 74, 8, "Attr"),
]

# Sessão HTTP persistente (Keep-Alive: reutiliza conexão TLS com pathofexile.com -> 3x mais rápido!)
def _make_trade2_session():
    sess = requests.Session()
    sess.headers.update({
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
    })
    return sess


_SESSION = _make_trade2_session()


def reset_trade2_session():
    """Recria o pool TCP/TLS quando a Cloudflare/GGG derruba uma conexão Keep-Alive ociosa (WinError 10054)."""
    global _SESSION
    try:
        _SESSION.close()
    except Exception:
        pass
    _SESSION = _make_trade2_session()
    return _SESSION


def _classify_trade2_endpoint(url):
    u = str(url or "").lower()
    if "/search/" in u:
        return "search"
    if "/fetch/" in u:
        return "fetch"
    return "other"


def trade2_http_request(method, url, payload_dict=None, timeout=10, on_wait=None):
    """
    Executa GET/POST no Trade2 com:
      - Rate-limiter preventivo por endpoint (search vs fetch) baseado nos headers reais da GGG
        (aguarda alguns segundos antes de estourar o bucket, evitando bans de 60s-300s!)
      - Retry automático (1x) em caso de socket Keep-Alive derrubado (ConnectionResetError 10054).
    """
    endpoint = _classify_trade2_endpoint(url)
    wait_for_trade2_pacing(endpoint=endpoint, on_wait=on_wait)
    last_err = None
    for attempt in range(2):
        try:
            if method.upper() == "POST":
                resp = _SESSION.post(url, json=payload_dict, timeout=timeout)
            else:
                resp = _SESSION.get(url, timeout=timeout)
            _record_endpoint_hit(endpoint)
            _update_rate_limit_from_headers(resp.headers, endpoint=endpoint)
            if resp.status_code == 429:
                ra = resp.headers.get("Retry-After")
                wait_s = register_trade2_rate_limit_ban(float(ra) if ra else 60.0)
                raise Trade2RateLimitError(wait_s)
            resp.raise_for_status()
            return resp
        except Trade2RateLimitError:
            raise
        except (requests.exceptions.ConnectionError, ConnectionResetError, OSError) as conn_err:
            last_err = conn_err
            if attempt == 0:
                reset_trade2_session()
                time.sleep(0.15)
                continue
            raise
    raise last_err

_TRADE_LOCK = threading.Lock()
_NEXT_ALLOWED_TS = 0.0
_RATE_LIMIT_BAN_UNTIL = 0.0
_RESULT_CACHE = {}  # item_hash -> (ts, result_dict)
_STATS_INDEX = None
_BASE_TYPES_LIST = None  # ordenado do maior para o menor para casar sufixo de itens Mágicos

# Janela deslizante real por endpoint (search vs fetch) sincronizada com X-Rate-Limit-Ip da GGG
_ENDPOINT_HITS = {
    "search": [],
    "fetch": [],
    "other": [],
}
_ENDPOINT_RULES = {
    # Defaults conservadores até a 1ª resposta oficial trazer X-Rate-Limit-Ip real da GGG
    "search": [(5, 10), (15, 60), (30, 300)],
    "fetch": [(6, 4), (16, 12)],
    "other": [(10, 10)],
}
# Estado real reportado pela GGG POR (endpoint, period) — NUNCA mistura hits da janela de 6h na de 5min!
_ENDPOINT_BUCKET_STATES = {
    "search": {},
    "fetch": {},
    "other": {},
}
_ENDPOINT_NEXT_TS = {
    "search": 0.0,
    "fetch": 0.0,
    "other": 0.0,
}
_PACING_LOCK = threading.Lock()


def _record_endpoint_hit(endpoint):
    now = time.time()
    hits = _ENDPOINT_HITS.setdefault(endpoint, [])
    hits.append(now)
    # Mantém apenas os últimos 21700s (6h+) para acompanhar buckets longos sem vazar memória
    cutoff = now - 21700.0
    if len(hits) > 400:
        _ENDPOINT_HITS[endpoint] = [t for t in hits if t >= cutoff]


def _effective_bucket_hits(endpoint, period, now):
    """
    Calcula o uso real de UM bucket específico (endpoint, period) combinando:
      - hits locais dentro de `period`
      - estado oficial da GGG (`cur_hits`) sincronizado para ESTE `period` + hits locais após o sync.
    Jamais contamina um bucket curto (10s/60s/300s) com contagens da janela de 6h (21600s)!
    """
    hits = _ENDPOINT_HITS.get(endpoint) or []
    local_recent = [t for t in hits if (now - t) < (period + 0.35)]
    st = (_ENDPOINT_BUCKET_STATES.get(endpoint) or {}).get(period)
    if not st:
        return len(local_recent), local_recent
    age = now - float(st.get("updated_at") or 0.0)
    if age >= period:
        return len(local_recent), local_recent
    synced_hits = int(st.get("cur_hits") or 0)
    hits_since_sync = sum(1 for t in hits if t > float(st.get("updated_at") or 0.0))
    return max(len(local_recent), synced_hits + hits_since_sync), local_recent


def _compute_bucket_wait_seconds(endpoint, now=None):
    """Calcula quantos segundos faltam para haver folga segura em TODOS os buckets do endpoint."""
    now = time.time() if now is None else now
    wait_sec = max(0.0, _NEXT_ALLOWED_TS - now, _ENDPOINT_NEXT_TS.get(endpoint, 0.0) - now)
    rules = _ENDPOINT_RULES.get(endpoint) or []
    for max_hits, period in rules:
        if max_hits <= 0 or period <= 0:
            continue
        # Mantém margem de segurança de 1 slot em buckets >= 4 para nunca encostar no 429
        safe_cap = max(1, max_hits - 1) if max_hits >= 4 else max_hits
        eff_hits, local_recent = _effective_bucket_hits(endpoint, period, now)
        if eff_hits >= safe_cap:
            if len(local_recent) >= safe_cap:
                oldest_blocking = sorted(local_recent)[-safe_cap]
                needed = (oldest_blocking + period + 0.45) - now
            else:
                # Uso externo no mesmo IP atingiu o teto: pausa proporcional conservadora sem travar 5min falsamente
                needed = min(float(period), max(2.0, float(period) / max(1, max_hits)))
            if needed > wait_sec:
                wait_sec = needed
    return max(0.0, wait_sec)


class Trade2RateLimitError(RuntimeError):
    """Lançada quando a API oficial Trade2 da GGG retorna HTTP 429 ou está em cooldown ativo."""

    def __init__(self, retry_after_sec=60.0, message=""):
        self.retry_after_sec = max(1.0, float(retry_after_sec or 60.0))
        super().__init__(message or f"Limite da API da GGG atingido (aguarde {format_rate_limit_wait(self.retry_after_sec)})")


def format_rate_limit_wait(seconds):
    sec = max(1, int(math.ceil(float(seconds or 1))))
    if sec >= 60:
        mins, rem = divmod(sec, 60)
        return f"{mins}min {rem}s" if rem else f"{mins}min"
    return f"{sec}s"


def get_trade2_rate_limit_remaining():
    rem = _RATE_LIMIT_BAN_UNTIL - time.time()
    return max(0.0, rem)


def register_trade2_rate_limit_ban(seconds):
    global _RATE_LIMIT_BAN_UNTIL
    wait_s = max(5.0, float(seconds or 60.0))
    _RATE_LIMIT_BAN_UNTIL = max(_RATE_LIMIT_BAN_UNTIL, time.time() + wait_s + 1.0)
    return wait_s


def get_trade2_quota_status(endpoint="search"):
    """Retorna cota preventiva restante na janela operacional (60s) e cooldown real (sem fazer chamadas HTTP)."""
    now = time.time()
    rem_ban = get_trade2_rate_limit_remaining()
    wait_s = _compute_bucket_wait_seconds(endpoint, now=now)
    rules = _ENDPOINT_RULES.get(endpoint) or [(5, 10), (15, 60), (30, 300)]
    # Seleciona o bucket operacional de 60s (ou o mais próximo de 60s <= 300s) para exibição clara na UI
    short_rules = [r for r in rules if r[1] <= 300] or list(rules)
    disp_max, disp_period = min(short_rules, key=lambda r: abs(r[1] - 60))
    safe_cap = max(1, disp_max - 1) if disp_max >= 4 else disp_max
    used, _ = _effective_bucket_hits(endpoint, disp_period, now)
    cooldown = max(rem_ban, wait_s)
    return {
        "cooldown_sec": round(cooldown, 1),
        "ban_remaining_sec": round(rem_ban, 1),
        "wait_sec": round(wait_s, 1),
        "used": int(used),
        "limit": int(safe_cap),
        "safe_cap": int(safe_cap),
        "remaining": max(0, int(safe_cap - used)),
        "period_sec": int(disp_period),
    }


def wait_for_trade2_pacing(max_wait=15.0, endpoint="search", on_wait=None):
    """
    Respeita ban 429 e a janela deslizante real da GGG sem NUNCA disparar com bucket cheio.
    Se o tempo necessário exceder `max_wait`, aborta preventivamente (antes de bater na API!)
    para impedir que a GGG aplique ban de 30 minutos (HTTP 429).
    """
    with _PACING_LOCK:
        rem_ban = get_trade2_rate_limit_remaining()
        if rem_ban > 0:
            raise Trade2RateLimitError(rem_ban)
        wait = _compute_bucket_wait_seconds(endpoint)
        if wait > max_wait:
            raise Trade2RateLimitError(
                wait,
                message=(
                    f"Proteção anti-ban ativa: aguarde {format_rate_limit_wait(wait)} para "
                    f"liberar a cota da GGG (evita bloqueio de 30 min)."
                ),
            )
        if wait > 0:
            if on_wait and wait >= 0.6:
                try:
                    on_wait(wait)
                except Exception:
                    pass
            time.sleep(wait)
        # Registra o hit imediatamente antes de enviar a requisição para manter a janela 100% precisa
        _record_endpoint_hit(endpoint)


def _update_rate_limit_from_headers(headers, endpoint="search"):
    """Lê os headers reais X-Rate-Limit-Ip / X-Rate-Limit-Ip-State da GGG e sincroniza os buckets por endpoint."""
    global _NEXT_ALLOWED_TS, _RATE_LIMIT_BAN_UNTIL
    try:
        now = time.time()
        retry_after = headers.get("Retry-After")
        if retry_after:
            wait_s = float(retry_after)
            _RATE_LIMIT_BAN_UNTIL = max(_RATE_LIMIT_BAN_UNTIL, now + wait_s + 1.0)
            _NEXT_ALLOWED_TS = max(_NEXT_ALLOWED_TS, now + min(wait_s, 10.0))
            return

        # A GGG pode enviar X-Rate-Limit-Ip ou X-Rate-Limit-Account
        limits_raw = headers.get("X-Rate-Limit-Ip") or headers.get("X-Rate-Limit-Account") or ""
        states_raw = headers.get("X-Rate-Limit-Ip-State") or headers.get("X-Rate-Limit-Account-State") or ""
        if not limits_raw or not states_raw:
            return

        parsed_rules = []
        with _PACING_LOCK:
            b_states = _ENDPOINT_BUCKET_STATES.setdefault(endpoint, {})
            hits = _ENDPOINT_HITS.setdefault(endpoint, [])
            for lim_part, st_part in zip(limits_raw.split(","), states_raw.split(",")):
                lim_nums = [int(x) for x in lim_part.strip().split(":")]
                st_nums = [int(x) for x in st_part.strip().split(":")]
                if len(st_nums) >= 3 and st_nums[2] > 0:
                    _RATE_LIMIT_BAN_UNTIL = max(_RATE_LIMIT_BAN_UNTIL, now + st_nums[2] + 1.0)
                if len(lim_nums) >= 2 and len(st_nums) >= 2:
                    max_hits, period = lim_nums[0], lim_nums[1]
                    cur_hits = st_nums[0]
                    parsed_rules.append((max_hits, period))
                    # Armazena o estado exato ISOLADO por `period` (nunca injeta hits de 6h na janela de 5min!)
                    b_states[period] = {
                        "max_hits": max_hits,
                        "cur_hits": cur_hits,
                        "updated_at": now,
                    }

                    # Quando ESTE bucket específico encosta no limite seguro, agenda pausa preventiva apenas se necessário
                    safe_cap = max(1, max_hits - 1) if max_hits >= 4 else max_hits
                    if cur_hits >= safe_cap:
                        recent_sorted = sorted([t for t in hits if (now - t) < (period + 0.35)])
                        if len(recent_sorted) >= safe_cap:
                            oldest = recent_sorted[-safe_cap]
                            pause = max(1.2, (oldest + period + 0.5) - now)
                        else:
                            pause = min(float(period), max(1.5, float(period) / max(1, max_hits)))
                        _ENDPOINT_NEXT_TS[endpoint] = max(_ENDPOINT_NEXT_TS.get(endpoint, 0.0), now + pause)

            if parsed_rules:
                _ENDPOINT_RULES[endpoint] = parsed_rules
    except Exception:
        pass


def _http_request_json(url, payload_dict=None, timeout=8):
    method = "POST" if payload_dict is not None else "GET"
    resp = trade2_http_request(method, url, payload_dict=payload_dict, timeout=timeout)
    return resp.json()


def _strip_advanced_mod_annotations(text):
    """
    Limpa anotações avançadas do PoE2 (Ctrl+Alt+C / Inspect / tags múltiplas):
    - '+162(160-179) to maximum Life' -> '+162 to maximum Life'
    - 'Adds 24(20-28) to 48(42-55) Physical Damage (fractured)' -> 'Adds 24 to 48 Physical Damage'
    - '[Resistances|Fire Resistance]' -> 'Fire Resistance'
    """
    s = (text or "").strip()
    # Remove marcações [Tag|Texto] caso apareçam
    s = re.sub(r"\[(?:[^|\]]*\|)?([^\]]+)\]", r"\1", s)
    # Remove ranges de roll avançados do Ctrl+Alt+C: 162(160-179) -> 162
    s = re.sub(r"(\d+(?:\.\d+)?)\s*\(\s*[+-]?\d+(?:\.\d+)?\s*-\s*[+-]?\d+(?:\.\d+)?\s*\)", r"\1", s)
    # Remove tags finais (podem ser múltiplas, ex: '(fractured) (unscalable)')
    s = re.sub(
        r"(?:\s*\((?:implicit|enchant|fractured|desecrated|crafted|augmented|rune|unscalable|mutated)\))+\s*$",
        "",
        s,
        flags=re.IGNORECASE,
    )
    return s.strip()


def _normalize_mod_template(text):
    """Transforma uma linha de mod com números em template com '#' (ex: '+838 to Accuracy' -> '+# to accuracy')."""
    s = _strip_advanced_mod_annotations(text)
    s = re.sub(r"[+-]?\d+(?:\.\d+)?", lambda m: ("+" if m.group(0).startswith("+") else "") + "#", s)
    s = " ".join(s.lower().split())
    return s


def _extract_mod_numbers(text):
    clean = _strip_advanced_mod_annotations(text)
    return [float(m) for m in re.findall(r"[-+]?\d+(?:\.\d+)?", clean)]


def _get_stats_cache_path():
    return os.path.join(get_app_data_dir(), STATS_CACHE_FILE)


def load_or_fetch_trade2_stats():
    """Carrega e indexa os ~9.400 stat IDs oficiais da GGG (/api/trade2/data/stats) com cache local de 24h."""
    global _STATS_INDEX
    if _STATS_INDEX is not None:
        return _STATS_INDEX

    cache_path = _get_stats_cache_path()
    raw_data = None
    if os.path.isfile(cache_path):
        try:
            if (time.time() - os.path.getmtime(cache_path)) < STATS_CACHE_TTL_SECONDS:
                with open(cache_path, "r", encoding="utf-8") as f:
                    raw_data = json.load(f)
        except Exception:
            raw_data = None

    if raw_data is None:
        raw_data = _http_request_json(f"{TRADE2_BASE}/data/stats", timeout=12)
        try:
            os.makedirs(os.path.dirname(cache_path), exist_ok=True)
            with open(cache_path, "w", encoding="utf-8") as f:
                json.dump(raw_data, f)
        except Exception:
            pass

    by_group = {}
    for grp in raw_data.get("result") or []:
        gid = grp.get("id", "")
        mapping = {}
        for entry in grp.get("entries") or []:
            txt = entry.get("text", "")
            sid = entry.get("id", "")
            if not txt or not sid:
                continue
            norm = _normalize_mod_template(txt)
            if norm not in mapping:
                mapping[norm] = sid
            no_plus = norm.lstrip("+")
            if no_plus not in mapping:
                mapping[no_plus] = sid
        by_group[gid] = mapping

    _STATS_INDEX = by_group
    return _STATS_INDEX


def load_or_fetch_trade2_base_types():
    """Carrega a lista oficial de BaseTypes da GGG (/api/trade2/data/items) para limpar prefixos/sufixos de itens Mágicos."""
    global _BASE_TYPES_LIST
    if _BASE_TYPES_LIST is not None:
        return _BASE_TYPES_LIST

    cache_path = os.path.join(get_app_data_dir(), ITEMS_CACHE_FILE)
    raw_data = None
    if os.path.isfile(cache_path):
        try:
            if (time.time() - os.path.getmtime(cache_path)) < ITEMS_CACHE_TTL_SECONDS:
                with open(cache_path, "r", encoding="utf-8") as f:
                    raw_data = json.load(f)
        except Exception:
            raw_data = None

    if raw_data is None:
        try:
            raw_data = _http_request_json(f"{TRADE2_BASE}/data/items", timeout=12)
            os.makedirs(os.path.dirname(cache_path), exist_ok=True)
            with open(cache_path, "w", encoding="utf-8") as f:
                json.dump(raw_data, f)
        except Exception:
            _BASE_TYPES_LIST = []
            return _BASE_TYPES_LIST

    bases = set()
    for grp in raw_data.get("result") or []:
        for entry in grp.get("entries") or []:
            if entry.get("flags", {}).get("unique"):
                continue
            t = (entry.get("type") or "").strip()
            if t:
                bases.add(t)

    # Ordena do maior para o menor para evitar que "Dagger" case antes de "Bloodletting Dagger"
    _BASE_TYPES_LIST = sorted(bases, key=len, reverse=True)
    return _BASE_TYPES_LIST


def resolve_magic_base_type(raw_name, allow_network=True):
    """
    Extrai o BaseType oficial de um item Mágico (azul), ex.:
    'Acclaimed Dueling Wand of the Storm' -> 'Dueling Wand'
    'Cruel Bloodletting Dagger of Celebration' -> 'Bloodletting Dagger'
    """
    cleaned = re.sub(r"\s+of\s+.*$", "", (raw_name or "").strip(), flags=re.IGNORECASE).strip()
    if not cleaned:
        return ""
    if not allow_network and _BASE_TYPES_LIST is None:
        return ""
    cleaned_low = cleaned.lower()
    for bt in load_or_fetch_trade2_base_types():
        bt_low = bt.lower()
        if cleaned_low == bt_low or cleaned_low.endswith(" " + bt_low):
            return bt
    return ""


def _sum_damage_ranges(line):
    """Soma a média de todos os pares 'min-max' em uma linha de dano de arma (ex: '14-29, 8-16')."""
    pairs = re.findall(r"(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)", line or "")
    total_avg = 0.0
    for lo, hi in pairs:
        total_avg += (float(lo) + float(hi)) / 2.0
    return total_avg


def parse_clipboard_item_mods(raw_item_text):
    """
    Extrai propriedades de equipamento (DPS, Armour, Evasion, ES, Spirit), metadados
    e todas as linhas de modificadores (implicit/explicit/fractured/enchant/rune) do Ctrl+C do PoE2.
    """
    hdr = parse_clipboard_item_header(raw_item_text)
    sections = [
        [ln.strip() for ln in sec.strip().splitlines() if ln.strip()]
        for sec in str(raw_item_text or "").replace("\r\n", "\n").split("--------")
        if sec.strip()
    ]

    item_level = 0
    corrupted = False
    unidentified = False
    mod_lines = []

    # Propriedades base do equipamento (para equipment_filters precisos!)
    equip = {
        "quality": 0.0,
        "armour": 0.0,
        "evasion": 0.0,
        "es": 0.0,
        "ward": 0.0,
        "block": 0.0,
        "spirit": 0.0,
        "aps": 0.0,
        "aps_augmented": False,
        "crit": 0.0,
        "phys_avg": 0.0,
        "ele_avg": 0.0,
        "chaos_avg": 0.0,
        "sockets": 0,
        "charm_slots": 0,
    }
    grants_skills = []

    skip_prefixes = (
        "item class:", "rarity:", "quality:", "armour:", "evasion rating:", "energy shield:",
        "runic ward:", "physical damage:", "elemental damage:", "chaos damage:", "critical hit chance:",
        "attacks per second:", "weapon range:", "block chance:", "spirit:", "charm slots:",
        "requirements:", "requires:", "level:", "str:", "dex:", "int:", "sockets:", "item level:",
        "stack size:", "place into", "right click", "cannot use", "note:", "waystone tier:",
        "area level:", "reload time:", "unidentified", "mirrored", "split", "sanctified", "foil",
    )

    for sec_idx, lines in enumerate(sections[1:], start=1):
        if hdr["rarity"] == "UNIQUE" and sec_idx == len(sections) - 1:
            if all(not re.search(r"\d", ln) and "(" not in ln and ln.lower() != "corrupted" for ln in lines):
                continue

        # Se a seção inteira pertence a implícitos ou runas (incluindo linhas 'Bonded:' sem tag final)
        sec_has_implicit_tag = any("(implicit)" in ln.lower() for ln in lines)
        sec_has_rune_tag = any("(rune)" in ln.lower() for ln in lines)

        for ln in lines:
            low = ln.lower()
            if low.startswith("item level:"):
                nums = _extract_mod_numbers(ln)
                if nums:
                    item_level = int(nums[0])
                continue
            if low.startswith("quality:"):
                nums = _extract_mod_numbers(ln)
                if nums:
                    equip["quality"] = max(0.0, nums[0])
                continue
            if low.startswith("armour:"):
                nums = _extract_mod_numbers(ln)
                if nums:
                    equip["armour"] = nums[0]
                continue
            if low.startswith("evasion rating:"):
                nums = _extract_mod_numbers(ln)
                if nums:
                    equip["evasion"] = nums[0]
                continue
            if low.startswith("energy shield:"):
                nums = _extract_mod_numbers(ln)
                if nums:
                    equip["es"] = nums[0]
                continue
            if low.startswith("runic ward:"):
                nums = _extract_mod_numbers(ln)
                if nums:
                    equip["ward"] = nums[0]
                continue
            if low.startswith("block chance:"):
                nums = _extract_mod_numbers(ln)
                if nums:
                    equip["block"] = nums[0]
                continue
            if low.startswith("spirit:"):
                nums = _extract_mod_numbers(ln)
                if nums:
                    equip["spirit"] = nums[0]
                continue
            if low.startswith("charm slots:"):
                nums = _extract_mod_numbers(ln)
                if nums:
                    equip["charm_slots"] = int(nums[0])
                continue
            if low.startswith("sockets:"):
                sock_part = ln.split(":", 1)[1]
                equip["sockets"] = len(re.findall(r"[A-Za-z]", sock_part))
                continue
            if low.startswith("attacks per second:"):
                nums = _extract_mod_numbers(ln)
                if nums:
                    equip["aps"] = nums[0]
                    equip["aps_augmented"] = "(augmented)" in low
                continue
            if low.startswith("critical hit chance:"):
                nums = _extract_mod_numbers(ln)
                if nums:
                    equip["crit"] = nums[0]
                continue
            if low.startswith("physical damage:"):
                equip["phys_avg"] += _sum_damage_ranges(ln)
                continue
            if low.startswith("elemental damage:") or low.startswith("fire damage:") or low.startswith("cold damage:") or low.startswith("lightning damage:"):
                equip["ele_avg"] += _sum_damage_ranges(ln)
                continue
            if low.startswith("chaos damage:"):
                equip["chaos_avg"] += _sum_damage_ranges(ln)
                continue
            if low.startswith("grants skill:"):
                clean_sk = re.sub(r"\s*\((?:implicit|enchant|fractured|desecrated|crafted|augmented|rune)\)\s*$", "", ln, flags=re.IGNORECASE)
                sk_name = re.sub(r"^grants skill:\s*(?:level\s+\d+\s+)?", "", clean_sk, flags=re.IGNORECASE).strip()
                if sk_name:
                    grants_skills.append(sk_name.lower())
            if low == "corrupted":
                corrupted = True
                continue
            if low == "unidentified":
                unidentified = True
                continue
            if low.startswith(skip_prefixes) or low.startswith("(") or low.startswith("{"):
                continue

            kind = "explicit"
            if "(rune)" in low or "(augmented)" in low or low.startswith("bonded:") or (sec_has_rune_tag and not any(t in low for t in ("(implicit)", "(enchant)", "(fractured)", "(desecrated)"))):
                kind = "rune"
            elif "(implicit)" in low or (sec_has_implicit_tag and not any(t in low for t in ("(enchant)", "(rune)", "(fractured)", "(desecrated)"))):
                kind = "implicit"
            elif "(fractured)" in low:
                kind = "fractured"
            elif "(enchant)" in low:
                kind = "enchant"
            elif "(desecrated)" in low:
                kind = "desecrated"

            nums = _extract_mod_numbers(ln)
            val = (sum(nums) / len(nums)) if nums else None
            mod_lines.append({
                "raw": ln,
                "template": _normalize_mod_template(ln),
                "kind": kind,
                "numbers": nums,
                "value": val,
            })

    aps = equip["aps"] if equip["aps"] > 0 else 1.0
    equip["pdps"] = equip["phys_avg"] * aps
    equip["edps"] = equip["ele_avg"] * aps
    equip["dps"] = (equip["phys_avg"] + equip["ele_avg"] + equip["chaos_avg"]) * aps

    return {
        "header": hdr,
        "item_level": item_level,
        "corrupted": corrupted,
        "unidentified": unidentified,
        "equip": equip,
        "grants_skills": grants_skills,
        "mods": mod_lines,
    }


def _match_stat_id(mod, stats_index, is_jewel=False):
    tpl = mod["template"]
    no_plus = tpl.lstrip("+")
    kind = mod["kind"]

    # Em itens Raros, 'fractured'/'desecrated' usam o mesmo stat_id em 'explicit' na Trade2 API
    # (buscar pelo ID 'explicit' encontra tanto itens normais quanto fractured equivalentes no mercado!)
    if kind in ("fractured", "desecrated"):
        search_order = ["explicit", kind, "implicit", "enchant", "rune"]
    else:
        search_order = [kind, "explicit", "implicit", "enchant", "fractured", "desecrated", "rune"]
    seen = set()
    for g in search_order:
        if g in seen:
            continue
        seen.add(g)
        grp_map = stats_index.get(g) or {}
        if is_jewel:
            # Alguns afixos da GGG têm variante explícita '(jewel)', ex: 'Recover #% of maximum Mana on Kill (Jewel)'
            for cand in (f"{tpl} (jewel)", f"{no_plus} (jewel)"):
                if cand in grp_map:
                    return grp_map[cand]
        if tpl in grp_map:
            return grp_map[tpl]
        if no_plus in grp_map:
            return grp_map[no_plus]
    return ""


def _build_currency_rates_ex(economy):
    div_ex = float((economy or {}).get("divine_price_ex") or 281.0)
    chaos_ex = float((economy or {}).get("chaos_price_ex") or max(1.0, div_ex / 20.0))
    rates = {
        "exalted": 1.0,
        "divine": div_ex,
        "chaos": chaos_ex,
        "alch": 1.1,
        "alchemy": 1.1,
        "regal": 0.9,
        "vaal": 3.5,
        "chance": 11.0,
        "annul": max(1.0, div_ex * 0.22),
        "mirror": div_ex * 1000.0,
        "transmute": 0.05,
        "aug": 0.05,
        "wisdom": 0.01,
        "chisel": 0.5,
        "gcp": 3.0,
        "artificers": 0.3,
    }
    name_to_api_id = {
        "divine orb": ("divine",),
        "exalted orb": ("exalted",),
        "chaos orb": ("chaos",),
        "orb of alchemy": ("alch", "alchemy"),
        "regal orb": ("regal",),
        "vaal orb": ("vaal",),
        "orb of chance": ("chance",),
        "orb of annulment": ("annul",),
        "orb of transmutation": ("transmute",),
        "orb of augmentation": ("aug",),
        "gemcutter's prism": ("gcp",),
        "mirror of kalandra": ("mirror",),
        "greater exalted orb": ("greater-exalted-orb",),
        "perfect exalted orb": ("perfect-exalted-orb",),
    }
    for it in (economy or {}).get("craft_items", []):
        bt_low = (it.get("base_type") or "").strip().lower()
        api_ids = name_to_api_id.get(bt_low)
        ex_v = float(it.get("exalted_value") or 0.0)
        if api_ids and ex_v > 0:
            for aid in api_ids:
                rates[aid] = ex_v
    return rates, div_ex


def _format_age(iso_str):
    if not iso_str:
        return ""
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        delta = max(0, int((datetime.now(timezone.utc) - dt).total_seconds()))
        if delta < 60:
            return f"{delta}s"
        if delta < 3600:
            return f"{delta // 60}m"
        if delta < 86400:
            return f"{delta // 3600}h"
        return f"{delta // 86400}d"
    except Exception:
        return ""


def prewarm_trade2():
    """Pré-carrega o catálogo de stats/bases (cache local) e aquece o socket TLS Keep-Alive com pathofexile.com."""
    try:
        load_or_fetch_trade2_stats()
    except Exception:
        pass
    try:
        load_or_fetch_trade2_base_types()
    except Exception:
        pass
    try:
        _SESSION.head(f"{TRADE2_BASE}/data/leagues", timeout=5)
    except Exception:
        pass


def _build_unique_stat_filters(parsed, stats_index):
    filters = []
    used_ids = set()
    for mod in parsed["mods"]:
        if mod["value"] is None or mod["value"] <= 0:
            continue
        if mod["kind"] not in ("explicit", "implicit"):
            continue
        sid = _match_stat_id(mod, stats_index)
        if not sid or sid in used_ids:
            continue
        # Tolerância de 88% (estilo Exiled Exchange 2) evita retry lento de 2ª busca
        min_val = math.floor(mod["value"] * 0.88)
        if mod["value"] < 10:
            min_val = max(1, int(mod["value"]))
        if min_val > 0:
            clean_lbl = re.sub(
                r"\s*\((?:implicit|enchant|fractured|desecrated|crafted|augmented|rune)\)\s*$",
                "",
                mod["raw"],
                flags=re.IGNORECASE,
            ).strip()
            filters.append({
                "id": sid,
                "value": {"min": min_val},
                "label": clean_lbl[:34],
            })
            used_ids.add(sid)
        if len(filters) >= 2:
            break
    return filters


def _detect_exclusive_base(parsed, cat_id, allow_network=True):
    """
    Detecta universalmente (sem depender de lista fixa desatualizável!) quando uma Arma
    (ataque ou mágica/caster), Armadura, Escudo, Foco, Quiver ou Joia possui implícito
    exclusivo da base ou skill embutida de alto valor (ex: Bloodletting Dagger, Gemini Bow,
    Dueling Wand, Omen Sceptre, Falconer's Jacket, Breach Ring, Unset Ring, Solar Amulet).
    Retorna `(lock_base: bool, base_type: str)`.
    """
    hdr = (parsed or {}).get("header") or {}
    base_type = (hdr.get("base_type") or "").strip()
    if not base_type or not cat_id or cat_id == "jewel":
        return False, base_type

    # Em itens Mágicos (azuis), o nome tem prefixo/sufixo ('Acclaimed Dueling Wand of ...'):
    # resolvemos para o BaseType oficial da GGG ('Dueling Wand') antes de travar a base!
    if hdr.get("rarity") == "MAGIC":
        resolved = resolve_magic_base_type(base_type, allow_network=allow_network)
        if not resolved:
            return False, ""
        base_type = resolved

    eq = (parsed or {}).get("equip") or {}
    grants_skills = (parsed or {}).get("grants_skills") or []
    implicit_mods = [m for m in (parsed or {}).get("mods") or [] if m.get("kind") == "implicit"]

    # Qualquer skill embutida que não seja genérica da classe (todas Wands, Staves, Sceptres e Amuletos especiais!)
    has_special_skill = any(sk not in _GENERIC_CLASS_SKILLS for sk in grants_skills)

    # Implícitos reais excluindo apenas skills genéricas de classe ('Grants Skill: Raise Shield / Parry / Spear Throw')
    non_generic_implicits = []
    for m in implicit_mods:
        tpl = (m.get("template") or "").strip()
        if tpl.startswith("grants skill:"):
            sk_clean = re.sub(r"^grants skill:\s*(?:level\s+#\s+)?", "", tpl).strip()
            if sk_clean in _GENERIC_CLASS_SKILLS:
                continue
        if tpl:
            non_generic_implicits.append(tpl)

    is_weapon = cat_id.startswith("weapon.")
    is_armour = cat_id in (
        "armour.chest", "armour.helmet", "armour.gloves", "armour.boots",
        "armour.shield", "armour.buckler", "armour.focus",
    )

    if is_weapon or is_armour:
        if has_special_skill or non_generic_implicits or eq.get("ward", 0) > 0:
            return True, base_type
        return False, base_type

    # Joias (Ring, Amulet, Belt) e Quivers: todas têm implícito básico, então travamos BaseType
    # apenas nas bases premium/endgame de mecânica exclusiva!
    if has_special_skill or eq.get("ward", 0) > 0:
        return True, base_type
    if cat_id == "accessory.belt" and eq.get("charm_slots", 0) >= 3:
        return True, base_type
    for tpl in non_generic_implicits:
        if any(pat in tpl for pat in _SPECIAL_JEWELLERY_IMPLICIT_PATTERNS):
            return True, base_type
        if cat_id == "armour.quiver" and any(k in tpl for k in ("attack speed", "critical hit chance", "projectile speed")):
            return True, base_type
    return False, base_type


def _build_equipment_filters(parsed, cat_id):
    """
    Constrói equipment_filters (DPS, APS, Crit, ES/Armour/Evasion, Runic Ward, Block, Spirit, Sockets)
    para evitar buscas genéricas de '10,000 anúncios' em Raros/Mágicos de alto valor.
    """
    eq = parsed.get("equip") or {}
    ef = {}
    labels = []

    is_weapon = bool(cat_id and cat_id.startswith("weapon."))
    is_chest = cat_id == "armour.chest"
    is_focus = cat_id == "armour.focus"
    is_shield = cat_id in ("armour.shield", "armour.buckler")
    is_gloves_boots = cat_id in ("armour.gloves", "armour.boots")

    # No PoE2, Quality é multiplicador direto (×1.20 em Q20): itens não corrompidos com <20% Quality
    # competem no mercado pelo seu valor real em Q20 (igual ao Q20% automático do Exiled Exchange 2!)
    qual = float(eq.get("quality") or 0.0)
    q20_mult = 1.0
    if (not parsed.get("corrupted")) and 0.0 <= qual < 20.0:
        q20_mult = 1.20 / (1.0 + qual / 100.0)

    if is_weapon and eq.get("dps", 0) >= 120:
        phys_q = eq.get("pdps", 0) * q20_mult
        ele_q = eq.get("edps", 0)
        tot_q = phys_q + ele_q + (eq.get("chaos_avg", 0) * (eq["aps"] if eq["aps"] > 0 else 1.0))
        if phys_q >= tot_q * 0.75:
            min_pdps = math.floor(phys_q * 0.88)
            ef["pdps"] = {"min": min_pdps}
            labels.append(f"{int(round(phys_q))} pDPS")
        else:
            min_dps = math.floor(tot_q * 0.88)
            ef["dps"] = {"min": min_dps}
            labels.append(f"{int(round(tot_q))} DPS")
            if ele_q >= 180 and ele_q >= tot_q * 0.45:
                ef["edps"] = {"min": math.floor(ele_q * 0.88)}
                labels.append(f"{int(round(ele_q))} eDPS")

    # Velocidade de Ataque alta em armas (ex: Bloodletting Dagger 2.15 APS com 26% AS vale 2+ Div!)
    if is_weapon and eq.get("aps", 0) > 0:
        fast_weapon_cats = ("weapon.dagger", "weapon.claw", "weapon.onesword", "weapon.wand")
        if (cat_id in fast_weapon_cats and eq["aps"] >= 1.95) or (eq.get("aps_augmented") and eq["aps"] >= 1.60):
            ef["aps"] = {"min": round(eq["aps"] * 0.92, 2)}
            labels.append(f"{eq['aps']:.2f} APS")

    # Crit local de arma (ex: Warmonger Bow 8.05% Crit ou Honed Dagger 22.8% Crit faz diferença de 50-200+ Div!)
    if is_weapon and eq.get("crit", 0) > 0:
        high_base_crit_cats = ("weapon.dagger", "weapon.warstaff", "weapon.wand", "weapon.claw")
        crit_thresh = 13.5 if cat_id in high_base_crit_cats else 7.5
        if eq["crit"] >= crit_thresh:
            ef["crit"] = {"min": round(eq["crit"] * 0.92, 1)}
            labels.append(f"{eq['crit']:.1f}% Crit")

    if eq.get("spirit", 0) >= 115:
        ef["spirit"] = {"min": math.floor(eq["spirit"] * 0.90)}
        labels.append(f"{int(round(eq['spirit']))} Spirit")

    if eq.get("ward", 0) >= 60:
        ef["ward"] = {"min": math.floor(eq["ward"] * 0.88)}
        labels.append(f"{int(round(eq['ward']))} Ward")

    if is_shield and eq.get("block", 0) >= 32:
        ef["block"] = {"min": math.floor(eq["block"] * 0.92)}
        labels.append(f"{int(round(eq['block']))}% Block")

    if eq.get("sockets", 0) >= 3 and (is_weapon or cat_id in ("armour.chest", "armour.helmet")):
        ef["total_augment_sockets"] = {"min": int(eq["sockets"])}
        labels.append(f"{int(eq['sockets'])} Sockets")

    if is_chest or is_focus:
        es_thresh = 260
    elif is_gloves_boots:
        es_thresh = 85
    else:
        es_thresh = 130

    if is_chest:
        ar_ev_thresh = 500
    elif is_gloves_boots:
        ar_ev_thresh = 180
    else:
        ar_ev_thresh = 220

    es_q = eq.get("es", 0) * q20_mult
    ev_q = eq.get("evasion", 0) * q20_mult
    ar_q = eq.get("armour", 0) * q20_mult

    if es_q >= es_thresh:
        ef["es"] = {"min": math.floor(es_q * 0.88)}
        labels.append(f"{int(round(es_q))} ES")
    if ev_q >= ar_ev_thresh:
        ef["ev"] = {"min": math.floor(ev_q * 0.88)}
        labels.append(f"{int(round(ev_q))} Eva")
    if ar_q >= ar_ev_thresh:
        ef["ar"] = {"min": math.floor(ar_q * 0.88)}
        labels.append(f"{int(round(ar_q))} Arm")

    return ef, labels


def _extract_rare_valuable_filters(parsed, stats_index, cat_id=None, equip_filters=None):
    candidates = []
    total_ele_res = 0.0
    total_chaos_res = 0.0
    total_life = 0.0
    total_str = 0.0
    total_int = 0.0
    total_es = 0.0
    total_inc_es = 0.0
    total_move_speed = 0.0
    total_attr = 0.0
    total_mana = 0.0

    ef = equip_filters or {}
    has_eq_es = "es" in ef
    has_eq_ev = "ev" in ef
    has_eq_ar = "ar" in ef
    has_eq_block = "block" in ef
    has_eq_dps = ("pdps" in ef) or ("dps" in ef)
    has_eq_crit = "crit" in ef
    is_weapon = bool(cat_id and cat_id.startswith("weapon."))
    used_explicit_ids = set()

    # Mods locais de arma já estão embutidos em equipment_filters (pDPS/DPS e Crit):
    # filtrá-los de novo por stat_id global derrubava a busca para 0 resultados!
    weapon_local_templates = {
        "#% increased physical damage",
        "#% increased attack speed",
        "adds # to # physical damage",
        "adds # to # lightning damage",
        "adds # to # cold damage",
        "adds # to # fire damage",
    }

    for mod in parsed["mods"]:
        # Runas encaixadas (augment) são intercambiáveis e NÃO definem o valor intrínseco do Raro (igual ao Exiled Exchange 2!)
        if mod.get("kind") == "rune":
            continue
        tpl = mod["template"]
        val = mod["value"]

        if val is not None and val > 0:
            if re.fullmatch(r"\+#% to (fire|cold|lightning) resistance", tpl):
                total_ele_res += val
                continue
            if re.fullmatch(r"\+?#% to (fire|cold|lightning) and (fire|cold|lightning) resistances", tpl):
                total_ele_res += val * 2.0
                continue
            if re.fullmatch(r"\+?#% to (fire|cold|lightning) and chaos resistances", tpl):
                total_ele_res += val
                total_chaos_res += val
                continue
            if tpl in ("+#% to all elemental resistances", "#% to all elemental resistances"):
                total_ele_res += val * 3.0
                continue
            if tpl in ("+#% to chaos resistance", "#% to chaos resistance"):
                total_chaos_res += val
                continue
            if tpl == "+# to maximum life":
                total_life += val
                continue
            if tpl == "+# to maximum energy shield":
                total_es += val
                continue
            if tpl in ("#% increased energy shield", "#% increased maximum energy shield"):
                total_inc_es += val
                continue
            if tpl == "#% increased movement speed":
                total_move_speed += val
                continue
            m_attr = re.fullmatch(r"\+# to (strength|dexterity|intelligence)", tpl)
            if m_attr:
                total_attr += val
                if m_attr.group(1) == "strength":
                    total_str += val
                elif m_attr.group(1) == "intelligence":
                    total_int += val
                continue
            m_dual_attr = re.fullmatch(r"\+# to (strength|dexterity|intelligence) and (strength|dexterity|intelligence)", tpl)
            if m_dual_attr:
                total_attr += val * 2.0
                if "strength" in m_dual_attr.groups():
                    total_str += val
                if "intelligence" in m_dual_attr.groups():
                    total_int += val
                continue
            if tpl == "+# to all attributes":
                total_attr += val * 3.0
                total_str += val
                total_int += val
                continue
            if tpl == "+# to maximum mana":
                total_mana += val
                continue

        # Evita desperdiçar slot de filtro em mods locais já filtrados em equipment_filters!
        if has_eq_ev and tpl in ("+# to evasion rating", "#% increased evasion rating"):
            continue
        if has_eq_ar and tpl in ("+# to armour", "#% increased armour"):
            continue
        if has_eq_block and tpl == "#% increased block chance":
            continue
        if is_weapon and has_eq_dps and tpl in weapon_local_templates:
            continue
        if is_weapon and has_eq_crit and tpl in ("#% increased critical hit chance", "+#% to critical hit chance"):
            continue

        for pat, prio, min_req, short_lbl in VALUABLE_EXPLICIT_RULES:
            if not re.search(pat, tpl):
                continue
            # Mod booleano sem número (ex: 'Bow Attacks fire an additional Arrow')
            if min_req == 0 and val is None:
                sid = _match_stat_id(mod, stats_index)
                if sid and sid not in used_explicit_ids:
                    candidates.append({
                        "priority": prio,
                        "id": sid,
                        "value": {},
                        "label": short_lbl,
                    })
                    used_explicit_ids.add(sid)
                break
            if val is None or val < min_req:
                continue
            sid = _match_stat_id(mod, stats_index)
            if sid and sid not in used_explicit_ids:
                min_v = int(val) if val <= 5 else max(1, math.floor(val * 0.92))
                candidates.append({
                    "priority": prio,
                    "id": sid,
                    "value": {"min": min_v},
                    "label": f"{short_lbl} ({int(round(val))})",
                })
                used_explicit_ids.add(sid)
            break

    # Em botas exige >= 15% MS; em peitorais (ex: Falconer's Jacket) 3-5% MS implícito é mod S-Tier!
    ms_min_req = 3 if cat_id == "armour.chest" else 15
    if total_move_speed >= ms_min_req:
        ms_min_val = int(total_move_speed) if total_move_speed <= 10 else max(15, math.floor(total_move_speed * 0.95))
        candidates.append({
            "priority": 94 if cat_id == "armour.chest" else 96,
            "id": "pseudo.pseudo_increased_movement_speed",
            "value": {"min": ms_min_val},
            "label": f"{int(round(total_move_speed))}% Move Speed",
        })
    if total_ele_res >= 45:
        prio = 88 if total_ele_res >= 75 else 80
        candidates.append({
            "priority": prio,
            "id": "pseudo.pseudo_total_elemental_resistance",
            "value": {"min": math.floor(total_ele_res * 0.92)},
            "label": f"+{int(round(total_ele_res))}% Ele Res",
        })
    if total_chaos_res >= 15:
        candidates.append({
            "priority": 83,
            "id": "pseudo.pseudo_total_chaos_resistance",
            "value": {"min": math.floor(total_chaos_res * 0.90)},
            "label": f"+{int(round(total_chaos_res))}% Chaos Res",
        })
    # No PoE2, cada +1 Strength concede +2 maximum Life e a API Trade2 soma isso em pseudo_total_life!
    pseudo_life = total_life + (total_str * 2.0)
    if total_life >= 55 or pseudo_life >= 90:
        prio = 86 if pseudo_life >= 140 else (84 if pseudo_life >= 90 else 76)
        candidates.append({
            "priority": prio,
            "id": "pseudo.pseudo_total_life",
            "value": {"min": math.floor(pseudo_life * 0.92)},
            "label": f"+{int(round(pseudo_life))} Life",
        })
    # Só adiciona flat/% ES como stat filter se equipment_filters ainda NÃO estiver filtrando ES total
    if total_es >= 45 and not has_eq_es:
        candidates.append({
            "priority": 80,
            "id": "pseudo.pseudo_total_energy_shield",
            "value": {"min": math.floor(total_es * 0.90)},
            "label": f"+{int(round(total_es))} ES",
        })
    if total_inc_es >= 30 and not has_eq_es:
        candidates.append({
            "priority": 79,
            "id": "pseudo.pseudo_increased_energy_shield",
            "value": {"min": math.floor(total_inc_es * 0.90)},
            "label": f"+{int(round(total_inc_es))}% ES",
        })
    if total_attr >= 45:
        candidates.append({
            "priority": 75,
            "id": "pseudo.pseudo_total_attributes",
            "value": {"min": math.floor(total_attr * 0.90)},
            "label": f"+{int(round(total_attr))} Attr",
        })
    # Cada +1 Intelligence concede +2 maximum Mana em pseudo_total_mana
    pseudo_mana = total_mana + (total_int * 2.0)
    if total_mana >= 75 or pseudo_mana >= 110:
        candidates.append({
            "priority": 68,
            "id": "pseudo.pseudo_total_mana",
            "value": {"min": math.floor(pseudo_mana * 0.90)},
            "label": f"+{int(round(pseudo_mana))} Mana",
        })

    candidates.sort(key=lambda c: c["priority"], reverse=True)
    return candidates[:5]


def _extract_jewel_valuable_filters(parsed, stats_index):
    """
    Avalia afixos de Jewels (Ruby, Emerald, Sapphire e Time-Lost) usando ranges e regras
    próprias de Joias — incluindo mods booleanos valiosos (ex: Corrupted Blood immunity).
    """
    candidates = []
    used_ids = set()

    for mod in parsed["mods"]:
        # Runas encaixadas (augment) são intercambiáveis e NÃO definem o valor intrínseco do Raro (igual ao Exiled Exchange 2!)
        if mod.get("kind") == "rune":
            continue
        tpl = mod["template"]
        val = mod["value"]
        for pat, prio, min_req, short_lbl in JEWEL_VALUABLE_RULES:
            if not re.search(pat, tpl):
                continue
            # Mod booleano (sem número, ex: 'Corrupted Blood cannot be inflicted on you')
            if min_req == 0 and val is None:
                sid = _match_stat_id(mod, stats_index, is_jewel=True)
                if sid and sid not in used_ids:
                    candidates.append({
                        "priority": prio,
                        "id": sid,
                        "value": {},
                        "label": short_lbl,
                    })
                    used_ids.add(sid)
                break

            if val is None or val < min_req:
                continue

            sid = _match_stat_id(mod, stats_index, is_jewel=True)
            if sid and sid not in used_ids:
                if val <= 3:
                    min_v = max(1, int(val))
                elif val <= 10:
                    min_v = max(1, math.floor(val * 0.85))
                else:
                    min_v = max(1, math.floor(val * 0.88))
                val_str = f"{int(round(val))}" if abs(val - round(val)) < 0.01 else f"{val:g}"
                candidates.append({
                    "priority": prio,
                    "id": sid,
                    "value": {"min": min_v},
                    "label": f"{short_lbl} ({val_str})",
                })
                used_ids.add(sid)
            break

    candidates.sort(key=lambda c: c["priority"], reverse=True)
    return candidates[:4]


def _is_jewel_item(hdr, cat_id):
    if cat_id == "jewel":
        return True
    cls_low = (hdr.get("item_class") or "").strip().lower()
    return "jewel" in cls_low


def _has_enough_rare_signals(val_filters, equip_labels, is_jewel=False, lock_base=False):
    if is_jewel:
        # Em Jewels: 2+ afixos valiosos OU 1 afixo ultra-raro (ex: Corrupted Blood / +Max Res / Time-Lost)
        if len(val_filters) >= 2:
            return True
        if len(val_filters) == 1 and val_filters[0].get("priority", 0) >= 98:
            return True
        return False
    total_signals = len(val_filters) + len(equip_labels)
    if total_signals >= 2:
        return True
    # Base exclusiva (ex: Bloodletting Dagger, Dueling Wand, Gemini Bow, Breach Ring) + 1 sinal forte já merece consulta!
    if lock_base and total_signals >= 1:
        return True
    # Base Mágica (azul) ou Rara com 1 afixo S-Tier isolado (ex: +3/4 Lvl Skills, 30%+ MS, +1 Arrow, 3 Charm Slots)
    if len(val_filters) == 1 and val_filters[0].get("priority", 0) >= 95:
        return True
    return False


def _execute_trade2_search(league, query_obj, max_fetch=4):
    """
    Executa POST /search + GET /fetch reutilizando conexão TLS Keep-Alive e baixando apenas
    os `max_fetch` (4) anúncios mais baratos — sem sleep artificial em consultas avulsas!
    """
    global _NEXT_ALLOWED_TS
    with _TRADE_LOCK:
        wait = _NEXT_ALLOWED_TS - time.time()
        if wait > 0:
            time.sleep(min(wait, 2.5))

        league_q = urllib.parse.quote(league)
        search_url = f"{TRADE2_BASE}/search/poe2/{league_q}"
        search_res = _http_request_json(
            search_url,
            payload_dict={"query": query_obj, "sort": {"price": "asc"}},
            timeout=8,
        )
        ids = (search_res.get("result") or [])[:max_fetch]
        total = int(search_res.get("total") or 0)
        qid = search_res.get("id", "")
        if not ids:
            return total, []

        fetch_url = f"{TRADE2_BASE}/fetch/{','.join(ids)}?query={qid}"
        fetch_res = _http_request_json(fetch_url, timeout=8)
        return total, fetch_res.get("result") or []


def _summarize_listings(listings, rates_ex, div_ex):
    parsed_prices = []
    for entry in listings:
        listing = entry.get("listing") or {}
        price = listing.get("price") or {}
        amount = float(price.get("amount") or 0.0)
        curr = (price.get("currency") or "").strip().lower()
        if amount <= 0 or not curr:
            continue
        ex_val = amount * float(rates_ex.get(curr, 1.0))
        div_val = ex_val / div_ex if div_ex > 0 else 0.0
        age = _format_age(listing.get("indexed", ""))

        curr_disp = curr.capitalize()
        amt_str = f"{amount:g}"
        if curr == "exalted":
            raw_lbl = f"{amt_str} Ex"
        elif curr == "divine":
            raw_lbl = f"{amt_str} Div"
        else:
            raw_lbl = f"{amt_str} {curr_disp} ({ex_val:,.0f} Ex)"

        parsed_prices.append({
            "amount": amount,
            "currency": curr,
            "exalted_value": ex_val,
            "divine_value": div_val,
            "age": age,
            "display": raw_lbl,
        })

    if not parsed_prices:
        return None

    ex_list = sorted(p["exalted_value"] for p in parsed_prices)
    sample = ex_list[1:] if len(ex_list) >= 4 else ex_list
    mid = len(sample) // 2
    median_ex = sample[mid] if len(sample) % 2 == 1 else (sample[mid - 1] + sample[mid]) / 2.0
    median_div = median_ex / div_ex if div_ex > 0 else 0.0

    return {
        "median_ex": round(median_ex, 1),
        "median_div": round(median_div, 2),
        "min_display": parsed_prices[0]["display"],
        "samples": parsed_prices[:4],
    }


def _build_low_rare_result(hdr, league, equip_labels, val_filters, is_jewel=False):
    detected = list(equip_labels) + [f["label"] for f in val_filters]
    badge = (
        "🏷 JEWEL COMUM (POUCOS AFIXOS VALIOSOS)"
        if is_jewel
        else "🏷 RARO COMUM (POUCOS AFIXOS VALIOSOS)"
    )
    return {
        "kind": "rare_live",
        "tier": "LOW",
        "good_to_sell": False,
        "badge": badge,
        "color": "#94a3b8",
        "headline": "Sem combinação forte de prefixos/sufixos de alto valor",
        "subline": f"Detectados: {', '.join(detected) or 'nenhum afixo meta'}",
        "exalted_value": 0.0,
        "divine_value": 0.0,
        "league": league,
        "item_name": hdr["name"],
        "base_type": hdr["base_type"],
        "rarity": hdr["rarity"],
        "live_trade": True,
    }


def precheck_trade2_fast(raw_item_text, economy=None, allow_normal_base=False):
    """
    Verificação síncrona instantânea (< 0.5 ms) ANTES de abrir thread ou exibir spinner:
    Retorna `(resolved_now: bool, result_or_none)`:
    - Se já estiver em cache (90s), devolve o resultado ao vivo imediatamente (0 ms).
    - Se não for Unique/Rare/Magic (ou Normal Chance Base quando allow_normal_base=True), devolve `(True, None)`.
    - Se for Rare/Magic comum (ou Jewel comum) e o índice local já estiver carregado,
      devolve `(True, res_low)` em 0 ms — sem spinner e sem chamada HTTP!
    - Caso precise consultar a Trade2 API ao vivo, devolve `(False, None)`.
    """
    if not raw_item_text or len(raw_item_text.strip()) < 15:
        return True, None

    cache_key = raw_item_text.strip()
    cached = _RESULT_CACHE.get(cache_key)
    if cached and (time.time() - cached[0]) < 90.0:
        return True, cached[1]

    parsed = parse_clipboard_item_mods(raw_item_text)
    hdr = parsed["header"]
    rarity = hdr["rarity"]
    if rarity == "NORMAL":
        if allow_normal_base and hdr.get("base_type"):
            return False, None
        return True, None
    if rarity not in ("UNIQUE", "RARE", "MAGIC"):
        return True, None
    if rarity == "UNIQUE" and (parsed["unidentified"] or not hdr["name"]):
        return True, None

    if rarity in ("RARE", "MAGIC") and _STATS_INDEX is not None:
        cat_id = ITEM_CLASS_TO_CATEGORY.get((hdr["item_class"] or "").strip().lower())
        is_jewel = _is_jewel_item(hdr, cat_id)
        lock_base = False
        if is_jewel:
            val_filters = _extract_jewel_valuable_filters(parsed, _STATS_INDEX)
            equip_labels = []
        else:
            lock_base, _ = _detect_exclusive_base(parsed, cat_id, allow_network=False)
            equip_filters, equip_labels = _build_equipment_filters(parsed, cat_id)
            val_filters = _extract_rare_valuable_filters(parsed, _STATS_INDEX, cat_id=cat_id, equip_filters=equip_filters)
        if not _has_enough_rare_signals(val_filters, equip_labels, is_jewel=is_jewel, lock_base=lock_base):
            eco = economy or load_economy_cache() or {}
            league = (eco.get("league") or "Standard").strip()
            res_low = _build_low_rare_result(hdr, league, equip_labels, val_filters, is_jewel=is_jewel)
            _RESULT_CACHE[cache_key] = (time.time(), res_low)
            return True, res_low

    return False, None


def fetch_chance_bases_live_prices(
    economy,
    candidate_bases,
    max_to_fetch=12,
    cache_ttl_sec=6 * 3600,
    progress_cb=None,
    save_cache=True,
):
    """
    Consulta no Trade2 oficial da GGG o preço REAL da Base Branca (Rarity Normal, não corrompida)
    para cada candidata de Orb of Chance, respeitando rate-limits (pacing de 2.1s + cache de 6h).
    Salva progressivamente em `economy["chance_base_prices"]` para nunca perder o que já foi cotado.
    """
    if not economy or not candidate_bases:
        return {}

    league = (economy.get("league") or "Standard").strip()
    rates_ex, div_ex = _build_currency_rates_ex(economy)
    chaos_ex = float(rates_ex.get("chaos") or economy.get("chaos_price_ex") or max(1.0, div_ex / 20.0))

    existing = dict(economy.get("chance_base_prices") or {})
    now = time.time()
    fetched_now = 0
    rate_limited = False

    pending = []
    for bt in candidate_bases:
        bt_clean = (bt or "").strip()
        if not bt_clean:
            continue
        key = bt_clean.lower()
        prev = existing.get(key)
        if prev and (now - float(prev.get("fetched_at") or 0.0)) < cache_ttl_sec and prev.get("league") == league:
            continue
        pending.append(bt_clean)

    to_run = pending[: max(0, int(max_to_fetch))]
    total_run = len(to_run)

    for idx, bt_clean in enumerate(to_run, start=1):
        rem_ban = get_trade2_rate_limit_remaining()
        if rem_ban > 0:
            rate_limited = True
            break
        if progress_cb:
            progress_cb(idx, total_run, bt_clean)

        q_norm = {
            "status": {"option": "securable"},
            "type": bt_clean,
            "filters": {
                "type_filters": {"filters": {"rarity": {"option": "normal"}}},
                "misc_filters": {"filters": {"corrupted": {"option": "false"}}},
                "trade_filters": {
                    "filters": {
                        "indexed": {"option": "3days"},
                        "collapse": {"option": "true"},
                    }
                },
            },
            "stats": [{"type": "and", "filters": []}],
        }
        try:
            total_m, lst = _execute_trade2_search(league, q_norm, max_fetch=4)
            summ = _summarize_listings(lst, rates_ex, div_ex)
            med_ex = float(summ["median_ex"]) if summ else 0.0
            med_chaos = round(med_ex / chaos_ex, 2) if (chaos_ex > 0 and med_ex > 0) else 0.0
            existing[bt_clean.lower()] = {
                "base_type": bt_clean,
                "league": league,
                "median_ex": round(med_ex, 2),
                "median_chaos": med_chaos,
                "divine_value": round(med_ex / div_ex, 3) if (div_ex > 0 and med_ex > 0) else 0.0,
                "min_display": summ["min_display"] if summ else "Sem anúncio",
                "total": int(total_m or 0),
                "fetched_at": time.time(),
            }
            fetched_now += 1
        except Trade2RateLimitError:
            rate_limited = True
            break
        except Exception:
            continue

        if idx < total_run:
            time.sleep(2.1)

    economy["chance_base_prices"] = existing
    if save_cache and fetched_now > 0:
        try:
            from poe2_economy import save_economy_cache
        except ImportError:
            from execution.poe2_economy import save_economy_cache
        save_economy_cache(economy)

    return {
        "prices": existing,
        "fetched_now": fetched_now,
        "remaining": max(0, len(pending) - fetched_now),
        "rate_limited": rate_limited,
    }


def live_trade2_price_check(raw_item_text, economy=None, s_tier_div=1.0, a_tier_ex=20.0, chance_info=None, chance_min_chaos=1.0):
    """
    Consulta rápida ao vivo na API oficial Trade2 da GGG (Keep-Alive, top 4 anúncios dos últimos 3 dias,
    collapse por conta e equipment_filters para Raros/Uniques/Jewels e Bases Brancas de Chance).
    """
    if not raw_item_text or len(raw_item_text.strip()) < 15:
        return None

    cache_key = raw_item_text.strip()
    cached = _RESULT_CACHE.get(cache_key)
    if cached and (time.time() - cached[0]) < 90.0:
        return cached[1]

    t0 = time.perf_counter()
    eco = economy or load_economy_cache() or {}
    league = (eco.get("league") or "Standard").strip()
    rates_ex, div_ex = _build_currency_rates_ex(eco)
    s_tier_ex = max(1.0, float(s_tier_div) * div_ex)
    a_tier_ex_val = max(1.0, float(a_tier_ex))

    parsed = parse_clipboard_item_mods(raw_item_text)
    hdr = parsed["header"]
    rarity = hdr["rarity"]
    is_normal_chance = (rarity == "NORMAL" and bool(chance_info))
    if rarity not in ("UNIQUE", "RARE", "MAGIC") and not is_normal_chance:
        return None

    # Consulta ao vivo do preço REAL da Base Branca (ex: Tribal Mask / Heavy Belt / Stellar Amulet)
    if is_normal_chance:
        base_type = hdr.get("base_type") or ""
        if not base_type:
            return None
        trade_filters_normal = {
            "filters": {
                "indexed": {"option": "3days"},
                "collapse": {"option": "true"},
            }
        }
        q_norm = {
            "status": {"option": "securable"},
            "type": base_type,
            "filters": {
                "type_filters": {"filters": {"rarity": {"option": "normal"}}},
                "misc_filters": {"filters": {"corrupted": {"option": "false"}}},
                "trade_filters": trade_filters_normal,
            },
            "stats": [{"type": "and", "filters": []}],
        }
        # Se for base de endgame (ilvl >= 82), filtra ilvl >= 82 pois bases de craft ilvl 82+ podem valer muito mais
        ilvl = int(parsed.get("item_level") or 0)
        if ilvl >= 82:
            q_norm["filters"]["type_filters"]["filters"]["ilvl"] = {"min": 82}
        try:
            total_m, lst = _execute_trade2_search(league, q_norm, max_fetch=4)
        except Exception:
            return None
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        summ = _summarize_listings(lst, rates_ex, div_ex)
        if not summ:
            return None
        med_ex = summ["median_ex"]
        med_div = summ["median_div"]
        chaos_ex = float(rates_ex.get("chaos") or eco.get("chaos_price_ex") or max(1.0, div_ex / 20.0))
        med_chaos = (med_ex / chaos_ex) if chaos_ex > 0 else 0.0
        chance_min_ex_val = max(0.5, float(chance_min_chaos) * chaos_ex)
        base_price_str = (
            f"{med_chaos:.1f} Chaos ({format_price_label(med_ex, med_div)})"
            if (chaos_ex > 0 and med_chaos >= 0.5 and med_div < 0.8)
            else format_price_label(med_ex, med_div)
        )
        is_base_valuable = med_ex >= chance_min_ex_val
        chance_hl = (chance_info.get("headline") or "").replace("Pode virar: ", "")
        if is_base_valuable:
            badge = f"✨ BASE BRANCA VALIOSA (≥ {chance_min_chaos:g} Chaos) — BOA PARA VENDA!"
            color = "#33ff77"
        else:
            badge = f"✨ BASE DE CHANCE BARATA (< {chance_min_chaos:g} Chaos — SÓ PARA CHANCE ORB)"
            color = "#e879f9"
        samples_str = "  |  ".join(
            f"{s['display']}" + (f" ({s['age']})" if s["age"] else "")
            for s in summ["samples"][:3]
        )
        ilvl_lbl = f"iLvl {ilvl}" if ilvl > 0 else "Normal"
        res_norm = {
            "kind": "chance_base",
            "tier": "CHANCE",
            "good_to_sell": is_base_valuable,
            "badge": badge,
            "color": color,
            "headline": f"Base Branca: ~{base_price_str} (Menor: {summ['min_display']})  •  Alvo: {chance_hl}",
            "subline": f"Top 3 bases ({total_m:,} similares, {ilvl_lbl}, {elapsed_ms}ms): {samples_str}",
            "exalted_value": med_ex,
            "divine_value": med_div,
            "league": league,
            "item_name": hdr["name"] or base_type,
            "base_type": base_type,
            "rarity": "NORMAL",
            "live_trade": True,
        }
        _RESULT_CACHE[cache_key] = (time.time(), res_norm)
        return res_norm

    try:
        stats_index = load_or_fetch_trade2_stats()
    except Trade2RateLimitError as rl_err:
        wait_str = format_rate_limit_wait(rl_err.retry_after_sec)
        return {
            "kind": "rate_limit",
            "tier": "LOW",
            "good_to_sell": False,
            "badge": f"⏳ LIMITE DA API GGG — AGUARDE {wait_str}",
            "color": "#f59e0b",
            "headline": f"A API oficial Trade2 pediu pausa de {wait_str} para seu IP",
            "subline": "Evite consultas repetidas enquanto o contador zera para não estender o tempo.",
            "exalted_value": 0.0,
            "divine_value": 0.0,
            "league": league,
            "item_name": hdr["name"],
            "base_type": hdr["base_type"],
            "rarity": rarity,
            "live_trade": False,
        }
    except Exception:
        return None

    used_filter_labels = []
    total_matched = 0
    listings = []

    trade_filters_block = {
        "filters": {
            "indexed": {"option": "3days"},
            "collapse": {"option": "true"},
        }
    }

    try:
        if rarity == "UNIQUE":
            if parsed["unidentified"] or not hdr["name"]:
                return None
            roll_filters = _build_unique_stat_filters(parsed, stats_index)
            base_query = {
                "status": {"option": "securable"},
                "name": hdr["name"],
                "type": hdr["base_type"],
                "filters": {"trade_filters": trade_filters_block},
            }
            if roll_filters:
                q = dict(base_query)
                q["stats"] = [{"type": "and", "filters": [{"id": f["id"], "value": f["value"]} for f in roll_filters]}]
                total_matched, listings = _execute_trade2_search(league, q, max_fetch=4)
                used_filter_labels = [f["label"] for f in roll_filters]

            # No máximo 1 fallback para o Unique base se os rolls exatos tiverem < 2 anúncios
            if total_matched < 2 or not listings:
                q_base = dict(base_query)
                q_base["stats"] = [{"type": "and", "filters": []}]
                total_matched, listings = _execute_trade2_search(league, q_base, max_fetch=4)
                used_filter_labels = ["Rolls base"]

        else:
            cat_id = ITEM_CLASS_TO_CATEGORY.get((hdr["item_class"] or "").strip().lower())
            is_jewel = _is_jewel_item(hdr, cat_id)
            lock_base = False
            locked_base_name = ""
            if is_jewel:
                cat_id = "jewel"
                val_filters = _extract_jewel_valuable_filters(parsed, stats_index)
                equip_filters, equip_labels = {}, []
            else:
                lock_base, locked_base_name = _detect_exclusive_base(parsed, cat_id)
                equip_filters, equip_labels = _build_equipment_filters(parsed, cat_id)
                val_filters = _extract_rare_valuable_filters(parsed, stats_index, cat_id=cat_id, equip_filters=equip_filters)

            if not _has_enough_rare_signals(val_filters, equip_labels, is_jewel=is_jewel, lock_base=lock_base):
                res_low = _build_low_rare_result(hdr, league, equip_labels, val_filters, is_jewel=is_jewel)
                _RESULT_CACHE[cache_key] = (time.time(), res_low)
                return res_low

            def _make_rare_query(stat_subset, include_equip=True, use_base_lock=False):
                filters_dict = {
                    "type_filters": {
                        "filters": {
                            "rarity": {"option": "nonunique"},
                        }
                    },
                    "trade_filters": trade_filters_block,
                }
                if cat_id and not use_base_lock:
                    filters_dict["type_filters"]["filters"]["category"] = {"option": cat_id}
                if include_equip and equip_filters:
                    filters_dict["equipment_filters"] = {"filters": equip_filters}
                stat_entries = []
                for f in stat_subset:
                    entry = {"id": f["id"]}
                    if f.get("value"):
                        entry["value"] = f["value"]
                    stat_entries.append(entry)
                q_obj = {
                    "status": {"option": "securable"},
                    "filters": filters_dict,
                    "stats": [{"type": "and", "filters": stat_entries}],
                }
                if use_base_lock and locked_base_name:
                    q_obj["type"] = locked_base_name
                return q_obj

            base_prefix_labels = [f"Base: {locked_base_name}"] if (lock_base and locked_base_name) else []

            # Tentativa 1 (calibrada estilo Exiled Exchange 2: Base exclusiva se houver + equipment_filters + top 4 afixos)
            primary_stats = val_filters[:4]
            q1 = _make_rare_query(primary_stats, include_equip=not is_jewel, use_base_lock=lock_base)
            try:
                total_matched, listings = _execute_trade2_search(league, q1, max_fetch=4)
                used_filter_labels = base_prefix_labels + list(equip_labels) + [f["label"] for f in primary_stats]
            except requests.HTTPError as http_err:
                if lock_base and getattr(http_err.response, "status_code", 0) == 400:
                    lock_base = False
                    base_prefix_labels = []
                    q1_fb = _make_rare_query(primary_stats, include_equip=not is_jewel, use_base_lock=False)
                    total_matched, listings = _execute_trade2_search(league, q1_fb, max_fetch=4)
                    used_filter_labels = list(equip_labels) + [f["label"] for f in primary_stats]
                else:
                    raise

            # Tentativa 2 (relaxa progressivamente 4 -> 3 -> 2 afixos mantendo equipment_filters e Base exclusiva!)
            if (total_matched == 0 or not listings) and len(primary_stats) > 2:
                next_len = 3 if len(primary_stats) >= 4 else 2
                relaxed_stats = primary_stats[:next_len]
                q2 = _make_rare_query(relaxed_stats, include_equip=(not is_jewel and bool(equip_filters)), use_base_lock=lock_base)
                total_matched, listings = _execute_trade2_search(league, q2, max_fetch=4)
                used_filter_labels = base_prefix_labels + list(equip_labels) + [f["label"] for f in relaxed_stats]

            if (total_matched == 0 or not listings) and len(primary_stats) >= 4:
                relaxed_stats_2 = primary_stats[:2]
                q2b = _make_rare_query(relaxed_stats_2, include_equip=(not is_jewel and bool(equip_filters)), use_base_lock=lock_base)
                total_matched, listings = _execute_trade2_search(league, q2b, max_fetch=4)
                used_filter_labels = base_prefix_labels + list(equip_labels) + [f["label"] for f in relaxed_stats_2]

            # Tentativa 3 (em bases exclusivas de alto DPS/Defesa/Skill onde 2 mods explícitos deram 0 resultados,
            # tenta Base exclusiva + equipment_filters + top 1 mod para achar o piso real daquela base!)
            if (total_matched == 0 or not listings) and lock_base and (equip_filters or len(primary_stats) >= 1):
                minimal_stats = primary_stats[:1] if not equip_filters else []
                q3 = _make_rare_query(minimal_stats, include_equip=(not is_jewel and bool(equip_filters)), use_base_lock=True)
                total_matched, listings = _execute_trade2_search(league, q3, max_fetch=4)
                used_filter_labels = base_prefix_labels + list(equip_labels) + [f["label"] for f in minimal_stats]
    except Trade2RateLimitError as rl_err:
        wait_str = format_rate_limit_wait(rl_err.retry_after_sec)
        return {
            "kind": "rate_limit",
            "tier": "LOW",
            "good_to_sell": False,
            "badge": f"⏳ LIMITE DA API GGG — AGUARDE {wait_str}",
            "color": "#f59e0b",
            "headline": f"A API oficial Trade2 pediu pausa de {wait_str} para seu IP",
            "subline": "Evite consultas repetidas enquanto o contador zera para não estender o tempo.",
            "exalted_value": 0.0,
            "divine_value": 0.0,
            "league": league,
            "item_name": hdr["name"],
            "base_type": hdr["base_type"],
            "rarity": rarity,
            "live_trade": False,
        }
    except Exception:
        return None

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    summary = _summarize_listings(listings, rates_ex, div_ex)
    if summary is None:
        if rarity in ("RARE", "MAGIC") and used_filter_labels:
            is_jewel_gg = _is_jewel_item(hdr, ITEM_CLASS_TO_CATEGORY.get((hdr["item_class"] or "").strip().lower()))
            res_gg = {
                "kind": "rare_live",
                "tier": "S",
                "good_to_sell": True,
                "badge": "🔥 JEWEL MUITO INCOMUM — CONFIRA NO TRADE!" if is_jewel_gg else "🔥 RARO MUITO INCOMUM — CONFIRA NO TRADE!",
                "color": "#33ff77",
                "headline": f"0 similares nos últimos 3 dias (possível item GG) • {elapsed_ms}ms",
                "subline": f"Afixos: {' · '.join(used_filter_labels[:4])} | Liga: {league}",
                "exalted_value": s_tier_ex,
                "divine_value": float(s_tier_div),
                "league": league,
                "item_name": hdr["name"],
                "base_type": hdr["base_type"],
                "rarity": rarity,
                "live_trade": True,
            }
            _RESULT_CACHE[cache_key] = (time.time(), res_gg)
            return res_gg
        return None

    med_ex = summary["median_ex"]
    med_div = summary["median_div"]
    price_str = format_price_label(med_ex, med_div)
    is_s = med_ex >= s_tier_ex
    is_a = (not is_s) and med_ex >= a_tier_ex_val

    if rarity == "UNIQUE":
        if is_s:
            badge = "💰 TRADE2 AO VIVO — BOM PARA VENDA (S-TIER)!"
            color = "#33ff77"
            tier = "S"
        elif is_a:
            badge = "💰 TRADE2 AO VIVO — BOM PARA VENDA (A-TIER)!"
            color = "#facc15"
            tier = "A"
        else:
            badge = "🏷 TRADE2 AO VIVO (BAIXO VALOR)"
            color = "#38bdf8"
            tier = "LOW"
    else:
        is_jewel_res = _is_jewel_item(hdr, ITEM_CLASS_TO_CATEGORY.get((hdr["item_class"] or "").strip().lower()))
        lbl_kind = "JEWEL VALIOSA" if is_jewel_res else "RARO VALIOSO"
        if is_s:
            badge = f"💰 {lbl_kind} — BOM PARA VENDA (S-TIER)!"
            color = "#33ff77"
            tier = "S"
        elif is_a:
            badge = f"💰 {lbl_kind} — BOM PARA VENDA (A-TIER)!"
            color = "#facc15"
            tier = "A"
        else:
            badge = f"🏷 TRADE2 AO VIVO — {'JEWEL' if is_jewel_res else 'RARO'} (BAIXO VALOR)"
            color = "#94a3b8"
            tier = "LOW"

    samples_str = "  |  ".join(
        f"{s['display']}" + (f" ({s['age']})" if s["age"] else "")
        for s in summary["samples"][:3]
    )
    matched_str = "5k+ similares" if total_matched >= 5000 else f"{total_matched:,} similares"
    filters_str = " · ".join(used_filter_labels[:6])
    subline = f"Top 3 ({matched_str}, {elapsed_ms}ms): {samples_str}"
    if filters_str:
        subline += f"\nFiltros: {filters_str}"

    result = {
        "kind": "unique_live" if rarity == "UNIQUE" else "rare_live",
        "tier": tier,
        "good_to_sell": is_s or is_a,
        "badge": badge,
        "color": color,
        "headline": f"Mediana: ~{price_str} ({med_ex:,.0f} Ex)  •  Menor: {summary['min_display']}",
        "subline": subline,
        "exalted_value": med_ex,
        "divine_value": med_div,
        "league": league,
        "item_name": hdr["name"],
        "base_type": hdr["base_type"],
        "rarity": rarity,
        "live_trade": True,
    }
    _RESULT_CACHE[cache_key] = (time.time(), result)
    return result
