"""
PoE2 Nexus — Official PoB2 Passive Tree Sprite Atlas Extractor & Disk Cache.

Reads the official PoE 2 `.dds.zst` texture arrays already present inside the
local Path of Building Community (PoE2) `TreeData/` installation using Python's
native `compression.zstd` + `Pillow` (zero external binaries, zero `.exe` bloat)
and builds lightweight WebP sprite atlases cached in `%LOCALAPPDATA%/PoE2-Nexus/tree_assets_v1/`:

  - `ascendancies.webp`: circular-masked 320x320 portraits for all Ascendancies
  - `skills_active.webp`: 48x48 crisp active passive/notable/keystone icons
  - `skills_disabled.webp`: 48x48 dimmed inactive passive/notable/keystone icons
  - `manifest.json`: tile coordinates for O(1) GPU `ctx.drawImage` at 60 FPS
"""

from __future__ import annotations

from compression import zstd
import io
import json
import math
import os
from pathlib import Path
import struct
import threading
from typing import Any, Dict, List, Optional, Tuple

try:
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter
except Exception:  # pragma: no cover
    Image = None  # type: ignore

CACHE_SCHEMA_VERSION = "v1"
ASC_TILE = 320
ASC_COLS = 6
ICON_TILE = 48
ICON_COLS = 28

_BUILD_LOCK = threading.Lock()
_READY_CACHE_DIR: Optional[Path] = None
_BUILDING = False


def get_tree_assets_cache_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or str(Path.home())
    d = Path(base) / "PoE2-Nexus" / f"tree_assets_{CACHE_SCHEMA_VERSION}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _find_latest_tree_data_dir(pob_dir: Optional[str] = None) -> Optional[Path]:
    roots: List[Path] = []
    if pob_dir:
        roots.append(Path(pob_dir))
    for env_k in ("APPDATA", "LOCALAPPDATA"):
        ev = os.environ.get(env_k)
        if ev:
            roots.append(Path(ev) / "Path of Building Community (PoE2)")
    roots.append(Path.home() / "AppData" / "Roaming" / "Path of Building Community (PoE2)")

    seen = set()
    for root in roots:
        try:
            key = str(root.resolve()).lower()
        except Exception:
            key = str(root).lower()
        if key in seen:
            continue
        seen.add(key)
        td = root / "TreeData"
        if not td.is_dir():
            continue
        # Pick highest version folder containing tree.json + ascendancy-background
        ver_dirs = []
        for sub in td.iterdir():
            if not sub.is_dir() or not (sub / "tree.json").is_file():
                continue
            parts = sub.name.split("_")
            if all(p.isdigit() for p in parts):
                ver_dirs.append((tuple(int(p) for p in parts), sub))
        ver_dirs.sort(key=lambda x: x[0], reverse=True)
        for _, sub in ver_dirs:
            if any(sub.glob("ascendancy-background_*_BC7.dds.zst")):
                return sub
    return None


def _parse_dds_array(raw: bytes) -> Tuple[bytes, bytes, int, int]:
    """Return `(single_slice_header, payload, array_size, per_slice_bytes)`."""
    if len(raw) < 128 or raw[:4] != b"DDS ":
        raise ValueError("Invalid DDS header")
    pf_fourcc = raw[84:88]
    if pf_fourcc == b"DX10":
        _, _, _, array_size, _ = struct.unpack_from("<5I", raw, 128)
        hdr_len = 148
    else:
        array_size = 1
        hdr_len = 128
    array_size = max(1, int(array_size))
    payload = raw[hdr_len:]
    per_slice = len(payload) // array_size
    hdr = bytearray(raw[:hdr_len])
    if pf_fourcc == b"DX10":
        struct.pack_into("<I", hdr, 140, 1)  # arraySize = 1 for single-slice decode
    return bytes(hdr), payload, array_size, per_slice


def _decode_dds_slice(hdr: bytes, payload: bytes, per_slice: int, slice_idx_0: int, array_size: int) -> Optional["Image.Image"]:
    if Image is None or slice_idx_0 < 0 or slice_idx_0 >= array_size:
        return None
    chunk = payload[slice_idx_0 * per_slice : (slice_idx_0 + 1) * per_slice]
    if len(chunk) < per_slice:
        return None
    try:
        im = Image.open(io.BytesIO(hdr + chunk))
        im.load()
        return im.convert("RGBA")
    except Exception:
        return None


def _make_circular_mask(size: int, feather: int = 2) -> "Image.Image":
    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    inset = max(1, feather)
    draw.ellipse((inset, inset, size - 1 - inset, size - 1 - inset), fill=255)
    if feather > 0:
        mask = mask.filter(ImageFilter.GaussianBlur(radius=feather * 0.7))
    return mask


def _atomic_save_webp(img: "Image.Image", target: Path, quality: int = 86) -> None:
    tmp = target.with_suffix(".webp.tmp")
    img.save(tmp, format="WEBP", quality=quality, method=4)
    os.replace(tmp, target)


def _extract_slice_and_crop(coord_val: Any) -> Tuple[int, Optional[Tuple[int, int, int, int]]]:
    """Parse PoB2 ddsCoords value (1-based int OR [x, y, w, h, slice_1based])."""
    if isinstance(coord_val, int):
        return coord_val - 1, None
    if isinstance(coord_val, list) and len(coord_val) >= 5:
        x, y, w, h, sl = int(coord_val[0]), int(coord_val[1]), int(coord_val[2]), int(coord_val[3]), int(coord_val[4])
        return sl - 1, (x, y, x + w, y + h)
    return -1, None


def ensure_tree_assets_built(pob_dir: Optional[str] = None, force: bool = False) -> Optional[Path]:
    """Build or validate the cached WebP sprite atlases. Returns cache directory if ready."""
    global _READY_CACHE_DIR
    if Image is None:
        return None
    cache_dir = get_tree_assets_cache_dir()
    manifest_path = cache_dir / "manifest.json"
    asc_path = cache_dir / "ascendancies.webp"
    act_path = cache_dir / "skills_active.webp"
    dis_path = cache_dir / "skills_disabled.webp"

    if not force and manifest_path.is_file() and asc_path.is_file() and act_path.is_file() and dis_path.is_file():
        _READY_CACHE_DIR = cache_dir
        return cache_dir

    with _BUILD_LOCK:
        if not force and manifest_path.is_file() and asc_path.is_file() and act_path.is_file() and dis_path.is_file():
            _READY_CACHE_DIR = cache_dir
            return cache_dir

        td = _find_latest_tree_data_dir(pob_dir)
        if td is None:
            return None

        try:
            tj = json.loads((td / "tree.json").read_text(encoding="utf-8"))
        except Exception:
            return None

        dds_coords: Dict[str, Dict[str, Any]] = tj.get("ddsCoords") or {}
        tree_ver = td.name

        # ------------------------------------------------------------------
        # 1. Build Ascendancy Portrait Atlas (320x320 circular portraits)
        # ------------------------------------------------------------------
        asc_file_key = next(
            (k for k in dds_coords if k.startswith("ascendancy-background_1500_1500")),
            "",
        )
        asc_map_out: Dict[str, List[int]] = {}
        if asc_file_key and (td / asc_file_key).is_file():
            raw_asc = zstd.decompress((td / asc_file_key).read_bytes())
            hdr, payload, arr_sz, per_slice = _parse_dds_array(raw_asc)

            # Map canonical ascendancy name -> image key from tree.json classes
            asc_entries: List[Tuple[str, str]] = []
            seen_asc = set()
            for cls_obj in tj.get("classes") or []:
                for a_obj in cls_obj.get("ascendancies") or []:
                    aname = str(a_obj.get("name") or "").strip()
                    bg = a_obj.get("background") or {}
                    img_key = str(bg.get("image") or f"Classes{aname}")
                    if aname and aname not in seen_asc and img_key in dds_coords[asc_file_key]:
                        seen_asc.add(aname)
                        asc_entries.append((aname, img_key))

            n_asc = max(1, len(asc_entries))
            asc_rows = math.ceil(n_asc / ASC_COLS)
            asc_atlas = Image.new("RGBA", (ASC_COLS * ASC_TILE, asc_rows * ASC_TILE), (0, 0, 0, 0))
            circ_mask = _make_circular_mask(ASC_TILE, feather=3)

            for idx, (aname, img_key) in enumerate(asc_entries):
                sl0, crop_box = _extract_slice_and_crop(dds_coords[asc_file_key][img_key])
                im = _decode_dds_slice(hdr, payload, per_slice, sl0, arr_sz)
                if im is None:
                    continue
                if crop_box:
                    im = im.crop(crop_box)
                im = im.resize((ASC_TILE, ASC_TILE), Image.Resampling.LANCZOS)
                # Slight contrast boost + soft dark edge vignette so nodes pop cleanly over artwork
                im = ImageEnhance.Contrast(im).enhance(1.06)
                im.putalpha(circ_mask)
                col = idx % ASC_COLS
                row = idx // ASC_COLS
                asc_atlas.paste(im, (col * ASC_TILE, row * ASC_TILE), im)
                asc_map_out[aname] = [col, row]

            _atomic_save_webp(asc_atlas, asc_path, quality=86)

        # ------------------------------------------------------------------
        # 2. Build Skill Icon Atlases (Active + Disabled, 48x48 circular)
        # ------------------------------------------------------------------
        # Collect every icon path referenced by renderable nodes in tree.json
        needed_icons: Dict[str, str] = {}  # lower_path -> original_path
        for rnode in (tj.get("nodes") or {}).values():
            if not isinstance(rnode, dict):
                continue
            ic = str(rnode.get("icon") or "").strip()
            if ic:
                needed_icons[ic.lower()] = ic

        # Locate each needed icon inside active & disabled DDS sheets
        active_sheets = sorted(k for k in dds_coords if k.startswith("skills_") and k.endswith(".dds.zst"))
        disabled_sheets = sorted(k for k in dds_coords if k.startswith("skills-disabled_") and k.endswith(".dds.zst"))

        # Map lower_path -> (sheet_key, coord_val)
        def _index_sheets(sheet_keys: List[str]) -> Dict[str, Tuple[str, Any]]:
            idx_map: Dict[str, Tuple[str, Any]] = {}
            for sk in sheet_keys:
                if not (td / sk).is_file():
                    continue
                for icon_k, cval in (dds_coords.get(sk) or {}).items():
                    low = str(icon_k).lower()
                    if low in needed_icons and low not in idx_map:
                        idx_map[low] = (sk, cval)
            return idx_map

        act_lookup = _index_sheets(active_sheets)
        dis_lookup = _index_sheets(disabled_sheets)
        all_icon_keys = sorted(act_lookup.keys())

        n_icons = max(1, len(all_icon_keys))
        icon_rows = math.ceil(n_icons / ICON_COLS)
        act_atlas = Image.new("RGBA", (ICON_COLS * ICON_TILE, icon_rows * ICON_TILE), (0, 0, 0, 0))
        dis_atlas = Image.new("RGBA", (ICON_COLS * ICON_TILE, icon_rows * ICON_TILE), (0, 0, 0, 0))
        icon_mask = _make_circular_mask(ICON_TILE, feather=1)
        icon_map_out: Dict[str, List[int]] = {}

        # Group by sheet so each .dds.zst is decompressed only ONCE!
        def _render_into_atlas(
            lookup: Dict[str, Tuple[str, Any]],
            target_atlas: "Image.Image",
            fallback_dim: bool = False,
            fallback_src: Optional[Dict[str, Tuple[str, Any]]] = None,
        ) -> None:
            by_sheet: Dict[str, List[Tuple[int, str, Any]]] = {}
            for idx, low_k in enumerate(all_icon_keys):
                hit = lookup.get(low_k)
                if hit is None and fallback_src is not None:
                    hit = fallback_src.get(low_k)
                if hit is None:
                    continue
                sk, cval = hit
                by_sheet.setdefault(sk, []).append((idx, low_k, cval))

            for sk, entries in by_sheet.items():
                fp = td / sk
                if not fp.is_file():
                    continue
                raw = zstd.decompress(fp.read_bytes())
                hdr, payload, arr_sz, per_slice = _parse_dds_array(raw)
                for idx, low_k, cval in entries:
                    sl0, crop_box = _extract_slice_and_crop(cval)
                    im = _decode_dds_slice(hdr, payload, per_slice, sl0, arr_sz)
                    if im is None:
                        continue
                    if crop_box:
                        im = im.crop(crop_box)
                    im = im.resize((ICON_TILE, ICON_TILE), Image.Resampling.LANCZOS)
                    if fallback_dim and low_k not in lookup:
                        im = ImageEnhance.Color(im).enhance(0.35)
                        im = ImageEnhance.Brightness(im).enhance(0.55)
                    im.putalpha(icon_mask)
                    col = idx % ICON_COLS
                    row = idx // ICON_COLS
                    target_atlas.paste(im, (col * ICON_TILE, row * ICON_TILE), im)

        for idx, low_k in enumerate(all_icon_keys):
            icon_map_out[low_k] = [idx % ICON_COLS, idx // ICON_COLS]

        _render_into_atlas(act_lookup, act_atlas, fallback_dim=False)
        _render_into_atlas(dis_lookup, dis_atlas, fallback_dim=True, fallback_src=act_lookup)

        _atomic_save_webp(act_atlas, act_path, quality=85)
        _atomic_save_webp(dis_atlas, dis_path, quality=82)

        manifest = {
            "ok": True,
            "schema": CACHE_SCHEMA_VERSION,
            "tree_version": tree_ver,
            "asc_tile": ASC_TILE,
            "asc_cols": ASC_COLS,
            "icon_tile": ICON_TILE,
            "icon_cols": ICON_COLS,
            "ascendancies": asc_map_out,
            "icons": icon_map_out,
        }
        tmp_m = manifest_path.with_suffix(".json.tmp")
        tmp_m.write_text(json.dumps(manifest, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
        os.replace(tmp_m, manifest_path)
        _READY_CACHE_DIR = cache_dir
        return cache_dir


def warm_tree_assets_async(pob_dir: Optional[str] = None) -> None:
    """Kick off background atlas extraction so server startup stays <200ms."""
    global _BUILDING
    if _READY_CACHE_DIR is not None or _BUILDING:
        return
    _BUILDING = True

    def _run() -> None:
        global _BUILDING
        try:
            ensure_tree_assets_built(pob_dir=pob_dir)
        except Exception:
            pass
        finally:
            _BUILDING = False

    threading.Thread(target=_run, daemon=True, name="poe2-tree-assets-builder").start()


def get_tree_asset_file(filename: str, pob_dir: Optional[str] = None) -> Tuple[Optional[bytes], str]:
    """Serve one cached tree sprite asset (`manifest.json`, `*.webp`)."""
    allowed = {
        "manifest.json": "application/json; charset=utf-8",
        "ascendancies.webp": "image/webp",
        "skills_active.webp": "image/webp",
        "skills_disabled.webp": "image/webp",
    }
    if filename not in allowed:
        return None, "application/octet-stream"
    cdir = ensure_tree_assets_built(pob_dir=pob_dir)
    if cdir is None:
        return None, allowed[filename]
    fp = cdir / filename
    if not fp.is_file():
        return None, allowed[filename]
    return fp.read_bytes(), allowed[filename]
