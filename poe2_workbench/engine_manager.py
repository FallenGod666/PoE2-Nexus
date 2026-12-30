"""
PoE2 Nexus Workbench — Silent Headless Calculation Engine Manager (MIT).

Locates an existing local Path of Building Community (PoE2) runtime OR downloads
and unpacks the official portable release silently into `%APPDATA%\\PoE2-Nexus\\engine\\`
with live progress reporting — zero external installer wizard, zero manual folder setup.

Calculation engine credit: Path of Building Community (PoE2) — MIT License.
"""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import re
import threading
import time
from typing import Any, Dict, List, Optional, Tuple
import urllib.parse
import urllib.request
import zipfile
import zlib

POB2_PORTABLE_RELEASE_API = (
    "https://api.github.com/repos/PathOfBuildingCommunity/PathOfBuilding-PoE2/releases/latest"
)
ENGINE_CREDIT = "Path of Building Community (PoE2) — MIT License"

_INSTALL_LOCK = threading.Lock()
_INSTALL_STATE: Dict[str, Any] = {
    "running": False,
    "progress_pct": 0,
    "stage": "idle",
    "error": None,
    "engine_dir": "",
}


def get_nexus_appdata_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    d = Path(base) / "PoE2-Nexus"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_managed_engine_dir() -> Path:
    """Managed silent runtime folder inside %APPDATA%\\PoE2-Nexus\\engine."""
    return get_nexus_appdata_dir() / "engine"


def get_managed_builds_dir() -> Path:
    """Default writable builds folder when user has no existing PoB2 Documents folder."""
    d = get_nexus_appdata_dir() / "builds"
    d.mkdir(parents=True, exist_ok=True)
    return d


def is_valid_engine_dir(path_str: Optional[str]) -> bool:
    if not path_str:
        return False
    p = Path(path_str)
    if not p.is_dir():
        return False
    has_lua = (p / "lua51.dll").is_file() or (p / "runtime" / "lua51.dll").is_file()
    has_launch = (
        (p / "Launch.lua").is_file()
        or (p / "src" / "Launch.lua").is_file()
        or (p / "HeadlessWrapper.lua").is_file()
    )
    return has_lua and has_launch


def resolve_engine_dir() -> Tuple[str, str]:
    """
    Locate the PoB2 headless calculation engine.
    Returns `(engine_dir, source)` where source is `'managed'`, `'local_pob2'`, or `'missing'`.
    """
    managed = get_managed_engine_dir()
    if is_valid_engine_dir(str(managed)):
        return str(managed), "managed"

    # Also check one nested folder inside managed/ (zip extraction root)
    if managed.is_dir():
        for child in managed.iterdir():
            if child.is_dir() and is_valid_engine_dir(str(child)):
                return str(child), "managed"

    # Check standard local Path of Building Community (PoE2) locations
    appdata = os.environ.get("APPDATA") or ""
    localappdata = os.environ.get("LOCALAPPDATA") or ""
    prog_files = os.environ.get("ProgramFiles") or r"C:\Program Files"
    prog_x86 = os.environ.get("ProgramFiles(x86)") or r"C:\Program Files (x86)"

    candidates = [
        Path(appdata) / "Path of Building Community (PoE2)",
        Path(localappdata) / "Path of Building Community (PoE2)",
        Path(prog_files) / "Path of Building Community (PoE2)",
        Path(prog_x86) / "Path of Building Community (PoE2)",
    ]
    for cand in candidates:
        if is_valid_engine_dir(str(cand)):
            return str(cand), "local_pob2"

    return "", "missing"


def find_builds_dirs() -> List[Path]:
    """Return all existing build XML directories (PoB2 Documents + managed Nexus builds)."""
    dirs: List[Path] = []
    home = Path.home()
    candidates = [
        home / "Documents" / "Path of Building (PoE2)" / "Builds",
        home / "OneDrive" / "Documents" / "Path of Building (PoE2)" / "Builds",
        get_managed_builds_dir(),
    ]
    seen: set[str] = set()
    for c in candidates:
        try:
            if c.is_dir():
                key = str(c.resolve()).lower()
                if key not in seen:
                    seen.add(key)
                    dirs.append(c)
        except OSError:
            continue
    return dirs


def list_local_builds() -> List[Dict[str, Any]]:
    """List real .xml character builds sorted by most recently modified."""
    items: List[Dict[str, Any]] = []
    seen: set[str] = set()
    for bdir in find_builds_dirs():
        for xml_file in bdir.rglob("*.xml"):
            try:
                key = str(xml_file.resolve()).lower()
                if key in seen:
                    continue
                seen.add(key)
                st = xml_file.stat()
                items.append({
                    "name": xml_file.stem,
                    "path": str(xml_file.resolve()),
                    "dir": str(xml_file.parent),
                    "mtime": float(st.st_mtime),
                    "size": int(st.st_size),
                })
            except OSError:
                continue
    items.sort(key=lambda x: (-x["mtime"], x["name"].lower()))
    return items


def decode_pob_code_or_url(raw_input: str) -> str:
    """
    Decode a PoB share code or fetch raw code from `pobb.in` URL into plain XML text.
    """
    text = str(raw_input or "").strip()
    if not text:
        raise ValueError("Cole um código PoB ou link pobb.in válido.")

    if text.startswith("<?xml") or text.startswith("<PathOfBuilding"):
        return text

    # Fetch raw code if it's a pobb.in URL
    m_pobbin = re.match(r"^https?://(?:www\.)?pobb\.in/([A-Za-z0-9_\-]+)", text)
    if m_pobbin:
        slug = m_pobbin.group(1)
        raw_url = f"https://pobb.in/{slug}/raw"
        req = urllib.request.Request(
            raw_url,
            headers={"User-Agent": "PoE2-Nexus-Workbench/1.0"},
        )
        with urllib.request.urlopen(req, timeout=10.0) as resp:
            text = resp.read().decode("utf-8", errors="replace").strip()

    # Standard PoB base64url + zlib deflate encoding
    b64 = re.sub(r"\s+", "", text).replace("-", "+").replace("_", "/")
    pad = (-len(b64)) % 4
    if pad:
        b64 += "=" * pad
    compressed = base64.b64decode(b64)
    xml_bytes = zlib.decompress(compressed)
    xml_text = xml_bytes.decode("utf-8", errors="replace")
    if "<PathOfBuilding" not in xml_text:
        raise ValueError("O código informado não contém uma build válida do Path of Building 2.")
    return xml_text


def save_imported_build_xml(build_name: str, xml_text: str) -> Path:
    """Save an imported XML build atomically to the primary builds directory."""
    safe_name = re.sub(r'[<>:"/\\|?*]+', "_", str(build_name or "Imported_Build").strip()) or "Imported_Build"
    dirs = find_builds_dirs()
    target_dir = dirs[0] if dirs else get_managed_builds_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"{safe_name}.xml"
    tmp = target.with_suffix(".xml.tmp")
    tmp.write_text(xml_text, encoding="utf-8")
    os.replace(tmp, target)
    return target


def get_engine_status() -> Dict[str, Any]:
    eng_dir, source = resolve_engine_dir()
    with _INSTALL_LOCK:
        inst = dict(_INSTALL_STATE)
    return {
        "ready": bool(eng_dir),
        "engine_dir": eng_dir,
        "source": source,
        "credit": ENGINE_CREDIT,
        "install": inst,
    }


def start_silent_engine_install() -> Dict[str, Any]:
    """
    Download and unpack the official MIT Path of Building 2 portable archive silently
    into `%APPDATA%\\PoE2-Nexus\\engine\\` on a background thread.
    """
    eng_dir, _ = resolve_engine_dir()
    if eng_dir:
        return get_engine_status()

    with _INSTALL_LOCK:
        if _INSTALL_STATE["running"]:
            return get_engine_status()
        _INSTALL_STATE.update({
            "running": True,
            "progress_pct": 5,
            "stage": "Consultando última versão do motor de cálculo (MIT)...",
            "error": None,
            "engine_dir": "",
        })

    def _worker() -> None:
        zip_tmp: Optional[Path] = None
        try:
            req = urllib.request.Request(
                POB2_PORTABLE_RELEASE_API,
                headers={
                    "Accept": "application/vnd.github+json",
                    "User-Agent": "PoE2-Nexus-Workbench/1.0",
                },
            )
            with urllib.request.urlopen(req, timeout=15.0) as resp:
                rel = json.loads(resp.read().decode("utf-8", errors="replace"))

            assets = rel.get("assets") or []
            portable_url = ""
            portable_name = ""
            for a in assets:
                name = str(a.get("name") or "")
                low = name.lower()
                if low.endswith(".zip") and "portable" in low:
                    portable_url = str(a.get("browser_download_url") or "")
                    portable_name = name
                    break
            if not portable_url:
                for a in assets:
                    name = str(a.get("name") or "")
                    if name.lower().endswith(".zip"):
                        portable_url = str(a.get("browser_download_url") or "")
                        portable_name = name
                        break

            if not portable_url:
                raise RuntimeError("Pacote portátil (.zip) do motor de cálculo não encontrado na release.")

            with _INSTALL_LOCK:
                _INSTALL_STATE.update({
                    "progress_pct": 15,
                    "stage": f"Baixando motor de cálculo ({portable_name})...",
                })

            target_dir = get_managed_engine_dir()
            target_dir.mkdir(parents=True, exist_ok=True)
            zip_tmp = target_dir / "_engine_download.zip"

            dl_req = urllib.request.Request(
                portable_url,
                headers={"User-Agent": "PoE2-Nexus-Workbench/1.0"},
            )
            with urllib.request.urlopen(dl_req, timeout=60.0) as dl_resp:
                total = int(dl_resp.headers.get("Content-Length") or 0)
                downloaded = 0
                with open(zip_tmp, "wb") as fh:
                    while True:
                        chunk = dl_resp.read(131072)
                        if not chunk:
                            break
                        fh.write(chunk)
                        downloaded += len(chunk)
                        if total > 0:
                            pct = 15 + int((downloaded / total) * 65)
                            with _INSTALL_LOCK:
                                _INSTALL_STATE["progress_pct"] = min(80, pct)

            with _INSTALL_LOCK:
                _INSTALL_STATE.update({
                    "progress_pct": 85,
                    "stage": "Extraindo motor de cálculo em segundo plano...",
                })

            with zipfile.ZipFile(zip_tmp, "r") as zf:
                zf.extractall(target_dir)

            try:
                zip_tmp.unlink(missing_ok=True)
            except OSError:
                pass

            resolved_dir, _ = resolve_engine_dir()
            if not resolved_dir:
                raise RuntimeError("Arquivos extraídos, mas lua51.dll / HeadlessWrapper.lua não foram encontrados.")

            with _INSTALL_LOCK:
                _INSTALL_STATE.update({
                    "running": False,
                    "progress_pct": 100,
                    "stage": "Motor de cálculo pronto!",
                    "error": None,
                    "engine_dir": resolved_dir,
                })
        except Exception as exc:
            if zip_tmp and zip_tmp.exists():
                try:
                    zip_tmp.unlink()
                except OSError:
                    pass
            with _INSTALL_LOCK:
                _INSTALL_STATE.update({
                    "running": False,
                    "progress_pct": 0,
                    "stage": "Falha ao baixar motor de cálculo.",
                    "error": str(exc),
                })

    threading.Thread(target=_worker, name="workbench-engine-install", daemon=True).start()
    return get_engine_status()
