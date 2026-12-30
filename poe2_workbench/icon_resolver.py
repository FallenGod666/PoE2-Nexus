"""
PoE2 Nexus Character Workbench — Local Disk-Cached Icon Resolver.

Fetches official Path of Exile 2 item, unique, skill gem, support gem, and rune icons
in batch from `poe2wiki.net` (MediaWiki API) and `pathofexile.com/api/trade2/data/static`,
caches PNG bytes permanently on disk in `%APPDATA%\\PoE2-Nexus\\icon_cache\\`, and
falls back cleanly to local PoB2 Assets or crisp generated SVG emblems when offline.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import threading
from typing import Any, Dict, List, Optional, Tuple
import urllib.parse
import urllib.request

try:
    from poe2_workbench import engine_manager
except ImportError:
    import engine_manager  # type: ignore

WIKI_API = "https://www.poe2wiki.net/w/api.php"
TRADE2_STATIC_API = "https://www.pathofexile.com/api/trade2/data/static"
USER_AGENT = "PoE2-Nexus-Workbench/1.0 (https://github.com/FallenGod666/PoE2-Nexus)"

_CACHE_LOCK = threading.Lock()
_URL_INDEX: Dict[str, str] = {}
_URL_INDEX_LOADED = False
_RUNE_MAP: Dict[str, str] = {}
_RUNE_MAP_LOADED = False


def get_icon_cache_dir() -> Path:
    d = engine_manager.get_nexus_appdata_dir() / "icon_cache"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _index_path() -> Path:
    return get_icon_cache_dir() / "_url_index.json"


def _rune_map_path() -> Path:
    return get_icon_cache_dir() / "_runes_map.json"


def _norm_key(kind: str, name: str, base: str = "") -> str:
    return f"{kind.lower()}|{name.strip().lower()}|{base.strip().lower()}"


def _cache_file_for_key(key: str) -> Path:
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]
    return get_icon_cache_dir() / f"{digest}.png"


def _load_url_index() -> None:
    global _URL_INDEX_LOADED, _URL_INDEX
    with _CACHE_LOCK:
        if _URL_INDEX_LOADED:
            return
        p = _index_path()
        if p.is_file():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    _URL_INDEX.update({str(k): str(v) for k, v in data.items()})
            except Exception:
                pass
        _URL_INDEX_LOADED = True


def _save_url_index() -> None:
    with _CACHE_LOCK:
        try:
            p = _index_path()
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps(_URL_INDEX, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, p)
        except Exception:
            pass


def _ensure_rune_map() -> Dict[str, str]:
    global _RUNE_MAP_LOADED, _RUNE_MAP
    with _CACHE_LOCK:
        if _RUNE_MAP_LOADED and _RUNE_MAP:
            return _RUNE_MAP
        p = _rune_map_path()
        if p.is_file():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, dict) and data:
                    _RUNE_MAP = data
                    _RUNE_MAP_LOADED = True
                    return _RUNE_MAP
            except Exception:
                pass
        _RUNE_MAP_LOADED = True

    # Fetch Trade2 static data (152 Runes & Soul Cores + Currency)
    try:
        req = urllib.request.Request(
            TRADE2_STATIC_API,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=6.0) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        rmap: Dict[str, str] = {}
        for cat in (data.get("result") or []):
            cid = str(cat.get("id") or "")
            if cid in ("Runes", "Currency", "Ritual", "Vaal", "Breach", "Delirium"):
                for ent in (cat.get("entries") or []):
                    txt = str(ent.get("text") or "").strip().lower()
                    img = str(ent.get("image") or "").strip()
                    if txt and img:
                        full = img if img.startswith("http") else f"https://web.poecdn.com{img}"
                        rmap[txt] = full
        if rmap:
            with _CACHE_LOCK:
                _RUNE_MAP = rmap
            p = _rune_map_path()
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps(rmap, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, p)
    except Exception:
        pass
    return _RUNE_MAP


def _strip_roman_tier(name: str) -> str:
    return re.sub(r"\s+(?:I|II|III|IV|V)$", "", name.strip()).strip()


def _candidate_wiki_titles(kind: str, name: str, base: str = "", rarity: str = "") -> List[str]:
    clean_name = name.strip()
    clean_base = base.strip()
    titles: List[str] = []

    if kind == "skill":
        if clean_name:
            titles.append(f"File:{clean_name} skill icon.png")
            titles.append(f"File:{clean_name} inventory icon.png")
            stripped = _strip_roman_tier(clean_name)
            if stripped != clean_name:
                titles.append(f"File:{stripped} skill icon.png")
    elif kind == "support":
        if clean_name:
            titles.append(f"File:{clean_name} inventory icon.png")
            stripped = _strip_roman_tier(clean_name)
            if stripped:
                titles.append(f"File:{stripped} I inventory icon.png")
                titles.append(f"File:{stripped} inventory icon.png")
                titles.append(f"File:{stripped} II inventory icon.png")
    elif kind == "rune":
        if clean_name:
            titles.append(f"File:{clean_name} inventory icon.png")
    else:
        # Item: Unique prefers item name first; Rare/Magic prefers base type!
        if rarity.upper() == "UNIQUE" and clean_name:
            titles.append(f"File:{clean_name} inventory icon.png")
        if clean_base:
            titles.append(f"File:{clean_base} inventory icon.png")
            # Strip quality/superior/prefix words from base if needed
            parts = clean_base.split()
            if len(parts) >= 2:
                titles.append(f"File:{' '.join(parts[-2:])} inventory icon.png")
        if clean_name and clean_name != clean_base:
            titles.append(f"File:{clean_name} inventory icon.png")

    # Preserve order, deduplicate
    return list(dict.fromkeys(titles))


def _query_wiki_image_urls(titles: List[str]) -> Dict[str, str]:
    """Batch query MediaWiki imageinfo URLs (up to 45 titles per HTTP call)."""
    found: Dict[str, str] = {}
    unique_titles = list(dict.fromkeys(t for t in titles if t))
    for i in range(0, len(unique_titles), 45):
        batch = unique_titles[i : i + 45]
        qs = urllib.parse.urlencode({
            "action": "query",
            "prop": "imageinfo",
            "iiprop": "url",
            "format": "json",
            "titles": "|".join(batch),
        })
        try:
            req = urllib.request.Request(
                f"{WIKI_API}?{qs}",
                headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=6.0) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            pages = (data.get("query") or {}).get("pages") or {}
            for page in pages.values():
                title = str(page.get("title") or "")
                ii = page.get("imageinfo") or []
                if title and ii and ii[0].get("url"):
                    found[title.lower()] = str(ii[0]["url"])
        except Exception:
            continue
    return found


def _download_png(url: str, dest: Path) -> bool:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=6.0) as resp:
            data = resp.read()
        if len(data) < 64:
            return False
        tmp = dest.with_suffix(".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, dest)
        return True
    except Exception:
        return False


def prefetch_snapshot_icons(snapshot: Dict[str, Any]) -> None:
    """
    Batch-resolve and cache all icons for a loaded character snapshot (gear, jewels,
    runes, active skills, and support gems) in 1-2 fast HTTP queries.
    """
    if not isinstance(snapshot, dict) or not snapshot.get("ok"):
        return
    _load_url_index()
    rmap = _ensure_rune_map()

    pending: List[Tuple[str, str, str, str, str]] = []  # (key, kind, name, base, rarity)

    for entry in [*(snapshot.get("gear") or []), *(snapshot.get("jewels") or [])]:
        it = entry.get("item")
        if not it:
            continue
        name = str(it.get("name") or "")
        base = str(it.get("base_name") or "")
        rarity = str(it.get("rarity") or "RARE")
        k = _norm_key("item", name, base)
        if not _cache_file_for_key(k).is_file():
            pending.append((k, "item", name, base, rarity))

        for rname in (it.get("socketed_runes") or []):
            rk = _norm_key("rune", rname)
            if not _cache_file_for_key(rk).is_file():
                pending.append((rk, "rune", rname, "", ""))

    for grp in (snapshot.get("skills") or []):
        for gem in (grp.get("gems") or []):
            gname = str(gem.get("name") or "")
            gkind = "support" if gem.get("is_support") else "skill"
            gk = _norm_key(gkind, gname)
            if not _cache_file_for_key(gk).is_file():
                pending.append((gk, gkind, gname, "", ""))

    if not pending:
        return

    # Collect wiki titles for items not yet in URL index or rune map
    all_titles: List[str] = []
    cand_by_key: Dict[str, List[str]] = {}
    to_download: List[Tuple[str, str]] = []

    for k, kind, name, base, rarity in pending:
        if kind == "rune" and name.lower() in rmap:
            to_download.append((k, rmap[name.lower()]))
            continue
        with _CACHE_LOCK:
            existing_url = _URL_INDEX.get(k)
        if existing_url:
            if existing_url != "__MISS__":
                to_download.append((k, existing_url))
            continue
        cands = _candidate_wiki_titles(kind, name, base, rarity)
        cand_by_key[k] = cands
        all_titles.extend(cands)

    if all_titles:
        wiki_urls = _query_wiki_image_urls(all_titles)
        changed = False
        for k, cands in cand_by_key.items():
            matched_url = ""
            for t in cands:
                u = wiki_urls.get(t.lower())
                if u:
                    matched_url = u
                    break
            with _CACHE_LOCK:
                _URL_INDEX[k] = matched_url or "__MISS__"
            changed = True
            if matched_url:
                to_download.append((k, matched_url))
        if changed:
            _save_url_index()

    if to_download:
        with ThreadPoolExecutor(max_workers=6) as pool:
            futs = [pool.submit(_download_png, url, _cache_file_for_key(k)) for k, url in to_download]
            for f in futs:
                try:
                    f.result(timeout=8.0)
                except Exception:
                    pass


def _local_pob_slot_asset(slot: str, kind: str) -> Optional[Path]:
    eng_dir, _ = engine_manager.resolve_engine_dir()
    if not eng_dir:
        return None
    assets = Path(eng_dir) / "Assets"
    if not assets.is_dir():
        return None
    s = (slot or "").lower()
    mapping = {
        "helmet": "icon_helmet.png",
        "body armour": "icon_body_armour.png",
        "gloves": "icon_gloves.png",
        "boots": "icon_boots.png",
        "amulet": "icon_amulet.png",
        "ring 1": "icon_ring.png",
        "ring 2": "icon_ring.png",
        "belt": "icon_belt.png",
        "flask 1": "icon_flask.png",
        "flask 2": "icon_flask.png",
    }
    if "jewel" in s or "socket" in s:
        fname = "icon_jewel.png"
    elif "weapon" in s:
        fname = "icon_sword.png"
    else:
        fname = mapping.get(s, "")
    if fname and (assets / fname).is_file():
        return assets / fname
    return None


def _fallback_svg(kind: str, name: str, color: str = "", slot: str = "") -> bytes:
    """Generate a crisp dark-fantasy SVG badge if external icon is unavailable."""
    c_map = {
        "str": ("#ef4444", "#450a0a"),
        "dex": ("#22c55e", "#052e16"),
        "int": ("#38bdf8", "#0c2d48"),
        "white": ("#e2e8f0", "#1e293b"),
    }
    stroke, fill = c_map.get((color or "").lower(), ("#f59e0b", "#1c1917"))
    initials = "".join(w[0].upper() for w in re.findall(r"[A-Za-z0-9]+", name or slot or "?")[:2]) or "?"

    if kind in ("skill", "support"):
        shape = (
            f'<polygon points="24,4 42,24 24,44 6,24" fill="{fill}" stroke="{stroke}" stroke-width="2.5"/>'
            if kind == "support"
            else f'<circle cx="24" cy="24" r="19" fill="{fill}" stroke="{stroke}" stroke-width="2.5"/>'
        )
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">'
            f"{shape}"
            f'<text x="24" y="29" text-anchor="middle" font-family="Segoe UI,sans-serif" '
            f'font-size="14" font-weight="800" fill="{stroke}">{initials}</text></svg>'
        )
    elif kind == "rune":
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
            '<rect x="3" y="3" width="26" height="26" rx="5" fill="#0c1929" stroke="#38bdf8" stroke-width="2"/>'
            '<polygon points="16,7 24,16 16,25 8,16" fill="#1d4ed8" stroke="#93c5fd" stroke-width="1.5"/>'
            "</svg>"
        )
    else:
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
            f'<rect x="4" y="4" width="56" height="56" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="2"/>'
            f'<text x="32" y="38" text-anchor="middle" font-family="Segoe UI,sans-serif" '
            f'font-size="18" font-weight="800" fill="{stroke}">{initials}</text></svg>'
        )
    return svg.encode("utf-8")


def get_icon_bytes(
    kind: str,
    name: str = "",
    base: str = "",
    rarity: str = "",
    slot: str = "",
    color: str = "",
) -> Tuple[bytes, str]:
    """
    Return `(image_bytes, content_type)` for any PoE 2 item, skill, support, or rune.
    Always resolves instantly from disk cache when available; gracefully falls back to
    PoB2 local assets or crisp SVG offline.
    """
    _load_url_index()
    k = _norm_key(kind, name, base)
    cached = _cache_file_for_key(k)
    if cached.is_file():
        return cached.read_bytes(), "image/png"

    # On-demand lookup if not prefetched yet
    url = ""
    if kind == "rune":
        rmap = _ensure_rune_map()
        url = rmap.get(name.strip().lower(), "")
    if not url:
        with _CACHE_LOCK:
            existing = _URL_INDEX.get(k)
        if existing is None:
            cands = _candidate_wiki_titles(kind, name, base, rarity)
            found = _query_wiki_image_urls(cands)
            for t in cands:
                if t.lower() in found:
                    url = found[t.lower()]
                    break
            with _CACHE_LOCK:
                _URL_INDEX[k] = url or "__MISS__"
            _save_url_index()
        elif existing != "__MISS__":
            url = existing

    if url and _download_png(url, cached):
        return cached.read_bytes(), "image/png"

    if kind == "item":
        local_asset = _local_pob_slot_asset(slot, kind)
        if local_asset is not None:
            return local_asset.read_bytes(), "image/png"

    return _fallback_svg(kind, name or base, color=color, slot=slot), "image/svg+xml"
