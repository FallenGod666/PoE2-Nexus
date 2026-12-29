import ctypes
from ctypes import wintypes
import json
import os
import re
import subprocess
import urllib.request
import winreg

try:
    from app_paths import get_app_data_dir
    from pob_engine import find_pob2_install_dir
except ImportError:
    from execution.app_paths import get_app_data_dir
    from execution.pob_engine import find_pob2_install_dir


USER_AGENT = "PoE2-Nexus-CompanionInstaller/2.5 (https://github.com/FallenGod666/PoE2-Nexus)"

TOOLS_CATALOG = {
    "pob2": {
        "id": "pob2",
        "name": "Path of Building 2",
        "short_name": "PoB2",
        "subtitle": "Calcula Full DPS, EHP e compara equipamentos com a sua build em tempo real.",
        "github_repo": "PathOfBuildingCommunity/PathOfBuilding-PoE2",
        "releases_url": "https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/releases/latest",
        "exe_names": ("Path of Building-PoE2.exe", "Path of Building.exe"),
        "registry_keywords": ("path of building community (poe2)", "path of building (poe2)"),
        "installer_asset_regex": r"PathOfBuildingCommunity-PoE2-Setup.*\.exe$",
        "silent_args": ["/S"],
    },
    "ee2": {
        "id": "ee2",
        "name": "Exiled Exchange 2",
        "short_name": "EE2",
        "subtitle": "Overlay oficial da comunidade para Price Check instantâneo no Trade2.",
        "github_repo": "Kvan7/Exiled-Exchange-2",
        "releases_url": "https://github.com/Kvan7/Exiled-Exchange-2/releases/latest",
        "exe_names": ("Exiled Exchange 2.exe",),
        "registry_keywords": ("exiled exchange 2", "exiled-exchange-2"),
        "installer_asset_regex": r"Exiled-Exchange-2-Setup-.*\.exe$",
        "silent_args": ["/S"],
    },
}


def _get_installers_dir():
    d = os.path.join(get_app_data_dir(), "installers")
    os.makedirs(d, exist_ok=True)
    return d


def _clean_reg_path(raw_val):
    if not raw_val:
        return ""
    s = str(raw_val).strip()
    # Remove aspas externas e sufixo de ícone ",0"
    if s.startswith('"'):
        end_q = s.find('"', 1)
        if end_q > 1:
            s = s[1:end_q]
    else:
        s = re.sub(r",\s*-?\d+\s*$", "", s).strip()
    return os.path.normpath(s) if s else ""


def _scan_registry_for_tool(keywords, exe_names):
    """Procura o executável nas chaves Uninstall do Registro do Windows (HKCU e HKLM)."""
    roots = [
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    kw_low = tuple(k.lower() for k in keywords)
    exe_low = tuple(e.lower() for e in exe_names)

    for root, subkey in roots:
        try:
            key = winreg.OpenKey(root, subkey)
        except OSError:
            continue
        try:
            idx = 0
            while True:
                try:
                    sub_name = winreg.EnumKey(key, idx)
                except OSError:
                    break
                idx += 1
                try:
                    sk = winreg.OpenKey(key, sub_name)
                except OSError:
                    continue
                try:
                    disp_name = ""
                    try:
                        disp_name = str(winreg.QueryValueEx(sk, "DisplayName")[0] or "").strip()
                    except OSError:
                        pass
                    if not disp_name or not any(k in disp_name.lower() for k in kw_low):
                        continue

                    # 1. Tenta DisplayIcon (frequentemente aponta direto para o .exe)
                    for field in ("DisplayIcon", "InstallLocation", "UninstallString"):
                        try:
                            val = str(winreg.QueryValueEx(sk, field)[0] or "").strip()
                        except OSError:
                            continue
                        cleaned = _clean_reg_path(val)
                        if not cleaned:
                            continue
                        if os.path.isfile(cleaned) and os.path.basename(cleaned).lower() in exe_low:
                            return cleaned
                        base_dir = cleaned if os.path.isdir(cleaned) else os.path.dirname(cleaned)
                        if base_dir and os.path.isdir(base_dir):
                            for exe_n in exe_names:
                                cand = os.path.join(base_dir, exe_n)
                                if os.path.isfile(cand):
                                    return cand
                finally:
                    try:
                        winreg.CloseKey(sk)
                    except OSError:
                        pass
        finally:
            try:
                winreg.CloseKey(key)
            except OSError:
                pass
    return ""


def find_pob2_exe():
    """Localiza o executável do Path of Building Community (PoE2) no PC."""
    exe_names = TOOLS_CATALOG["pob2"]["exe_names"]
    pob_dir = find_pob2_install_dir()
    if pob_dir:
        for exe_n in exe_names:
            cand = os.path.join(pob_dir, exe_n)
            if os.path.isfile(cand):
                return os.path.normpath(cand)

    candidate_dirs = [
        os.path.expandvars(r"%APPDATA%\Path of Building Community (PoE2)"),
        os.path.expandvars(r"%LOCALAPPDATA%\Path of Building Community (PoE2)"),
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Path of Building Community (PoE2)"),
        os.path.expandvars(r"%PROGRAMFILES%\Path of Building Community (PoE2)"),
        os.path.expandvars(r"%PROGRAMFILES(X86)%\Path of Building Community (PoE2)"),
    ]
    for d in candidate_dirs:
        if d and os.path.isdir(d):
            for exe_n in exe_names:
                cand = os.path.join(d, exe_n)
                if os.path.isfile(cand):
                    return os.path.normpath(cand)

    return _scan_registry_for_tool(TOOLS_CATALOG["pob2"]["registry_keywords"], exe_names)


def find_ee2_exe():
    """Localiza o executável do Exiled Exchange 2 no PC."""
    exe_names = TOOLS_CATALOG["ee2"]["exe_names"]
    candidate_dirs = [
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Exiled Exchange 2"),
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\exiled-exchange-2"),
        os.path.expandvars(r"%LOCALAPPDATA%\Exiled Exchange 2"),
        os.path.expandvars(r"%APPDATA%\Exiled Exchange 2"),
        os.path.expandvars(r"%PROGRAMFILES%\Exiled Exchange 2"),
        os.path.expandvars(r"%PROGRAMFILES(X86)%\Exiled Exchange 2"),
    ]
    for d in candidate_dirs:
        if d and os.path.isdir(d):
            for exe_n in exe_names:
                cand = os.path.join(d, exe_n)
                if os.path.isfile(cand):
                    return os.path.normpath(cand)

    return _scan_registry_for_tool(TOOLS_CATALOG["ee2"]["registry_keywords"], exe_names)


def _parse_version_tuple(ver_str):
    nums = [int(x) for x in re.findall(r"\d+", str(ver_str or ""))]
    while len(nums) > 3 and nums[-1] == 0:
        nums.pop()
    return tuple(nums)


def is_tool_update_available(installed_version, latest_tag):
    """Retorna True somente se a release oficial do GitHub for estritamente mais nova que a instalada."""
    cur = _parse_version_tuple(installed_version)
    lat = _parse_version_tuple(latest_tag)
    if not lat:
        return False
    if not cur:
        return True
    max_len = max(len(cur), len(lat))
    cur_pad = cur + (0,) * (max_len - len(cur))
    lat_pad = lat + (0,) * (max_len - len(lat))
    return lat_pad > cur_pad


def _get_exe_file_version(exe_path):
    """Lê a FileVersion (VS_FIXEDFILEINFO) nativa de um executável Windows via version.dll."""
    if not exe_path or not os.path.isfile(exe_path):
        return ""
    try:
        ver_dll = ctypes.windll.version
        size = ver_dll.GetFileVersionInfoSizeW(exe_path, None)
        if not size:
            return ""
        buf = ctypes.create_string_buffer(size)
        if not ver_dll.GetFileVersionInfoW(exe_path, 0, size, buf):
            return ""
        val_ptr = ctypes.c_void_p()
        val_len = ctypes.c_uint()
        if not ver_dll.VerQueryValueW(buf, "\\", ctypes.byref(val_ptr), ctypes.byref(val_len)):
            return ""
        # VS_FIXEDFILEINFO: dwFileVersionMS (offset 8, DWORD), dwFileVersionLS (offset 12, DWORD)
        raw = ctypes.string_at(val_ptr.value, 16)
        ms = int.from_bytes(raw[8:12], "little")
        ls = int.from_bytes(raw[12:16], "little")
        major = (ms >> 16) & 0xFFFF
        minor = ms & 0xFFFF
        build = (ls >> 16) & 0xFFFF
        rev = ls & 0xFFFF
        if major == 0 and minor == 0 and build == 0:
            return ""
        return f"{major}.{minor}.{build}" + (f".{rev}" if rev else "")
    except Exception:
        return ""


def _scan_registry_version(keywords):
    roots = [
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    kw_low = tuple(k.lower() for k in keywords)
    for root, subkey in roots:
        try:
            key = winreg.OpenKey(root, subkey)
        except OSError:
            continue
        try:
            idx = 0
            while True:
                try:
                    sub_name = winreg.EnumKey(key, idx)
                except OSError:
                    break
                idx += 1
                try:
                    sk = winreg.OpenKey(key, sub_name)
                except OSError:
                    continue
                try:
                    try:
                        disp_name = str(winreg.QueryValueEx(sk, "DisplayName")[0] or "").strip()
                    except OSError:
                        disp_name = ""
                    if not disp_name or not any(k in disp_name.lower() for k in kw_low):
                        continue
                    try:
                        dv = str(winreg.QueryValueEx(sk, "DisplayVersion")[0] or "").strip()
                        if dv:
                            return dv
                    except OSError:
                        pass
                finally:
                    try:
                        winreg.CloseKey(sk)
                    except OSError:
                        pass
        finally:
            try:
                winreg.CloseKey(key)
            except OSError:
                pass
    return ""


def get_installed_tool_version(tool_id, exe_path=""):
    """Retorna a versão real instalada localmente do PoB2 (via manifest.xml) ou EE2 (via FileVersion/Registro)."""
    meta = TOOLS_CATALOG.get(tool_id)
    if not meta:
        return ""
    install_dir = os.path.dirname(exe_path) if exe_path else ""

    if tool_id == "pob2" and install_dir:
        # PoB2 se auto-atualiza alterando manifest.xml (o Registro guarda apenas a versão do setup inicial!)
        man_path = os.path.join(install_dir, "manifest.xml")
        if os.path.isfile(man_path):
            try:
                with open(man_path, "r", encoding="utf-8", errors="ignore") as f:
                    head = f.read(1024)
                m = re.search(r'<Version[^>]*\bnumber=["\']([^"\']+)["\']', head, flags=re.IGNORECASE)
                if m:
                    return m.group(1).strip()
            except OSError:
                pass

    if exe_path:
        fv = _get_exe_file_version(exe_path)
        if fv:
            return fv

    return _scan_registry_version(meta["registry_keywords"])


_TH32CS_SNAPPROCESS = 0x00000002
_INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.POINTER(wintypes.ULONG)),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


def get_running_process_names():
    """Retorna um set em lowercase com os nomes dos executáveis ativos no Windows (< 2ms, 100% Win32 nativo)."""
    names = set()
    try:
        k32 = ctypes.windll.kernel32
        k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        snap = k32.CreateToolhelp32Snapshot(_TH32CS_SNAPPROCESS, 0)
        if not snap or snap == _INVALID_HANDLE_VALUE:
            return names
        try:
            entry = _PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
            if k32.Process32FirstW(snap, ctypes.byref(entry)):
                while True:
                    if entry.szExeFile:
                        names.add(entry.szExeFile.lower())
                    if not k32.Process32NextW(snap, ctypes.byref(entry)):
                        break
        finally:
            k32.CloseHandle(snap)
    except Exception:
        pass
    return names


def is_tool_running(tool_id, exe_path="", running_names=None):
    """Retorna True se o executável do PoB2 ou Exiled Exchange 2 estiver rodando (inclusive em 2º plano / tray)."""
    meta = TOOLS_CATALOG.get(tool_id)
    if not meta:
        return False
    targets = {e.lower() for e in meta.get("exe_names", ())}
    if exe_path:
        base = os.path.basename(exe_path).strip().lower()
        if base:
            targets.add(base)
    procs = running_names if running_names is not None else get_running_process_names()
    return any(t in procs for t in targets)


def detect_tool_installation(tool_id, running_names=None):
    """Retorna `{installed, exe_path, install_dir, installed_version, running}` para 'pob2' ou 'ee2'."""
    if tool_id == "pob2":
        exe = find_pob2_exe()
    elif tool_id == "ee2":
        exe = find_ee2_exe()
    else:
        exe = ""
    if exe and os.path.isfile(exe):
        return {
            "installed": True,
            "exe_path": exe,
            "install_dir": os.path.dirname(exe),
            "installed_version": get_installed_tool_version(tool_id, exe),
            "running": is_tool_running(tool_id, exe_path=exe, running_names=running_names),
        }
    return {
        "installed": False,
        "exe_path": "",
        "install_dir": "",
        "installed_version": "",
        "running": False,
    }


def detect_all_companion_tools():
    procs = get_running_process_names()
    return {tid: detect_tool_installation(tid, running_names=procs) for tid in ("pob2", "ee2")}


def select_installer_asset(assets, pattern_regex):
    """Seleciona o asset oficial de instalador Windows (.exe) dentro dos assets de uma GitHub Release."""
    if not assets:
        return None
    pat = re.compile(pattern_regex, flags=re.IGNORECASE)
    for asset in assets:
        name = (asset.get("name") or "").strip()
        if pat.search(name) and not name.lower().endswith(".blockmap"):
            return {
                "name": name,
                "size": int(asset.get("size") or 0),
                "download_url": asset.get("browser_download_url") or "",
            }
    # Fallback seguro: qualquer Setup*.exe
    for asset in assets:
        name = (asset.get("name") or "").strip()
        low = name.lower()
        if "setup" in low and low.endswith(".exe"):
            return {
                "name": name,
                "size": int(asset.get("size") or 0),
                "download_url": asset.get("browser_download_url") or "",
            }
    return None


def fetch_latest_tool_release(tool_id, timeout=12):
    """Consulta a GitHub Releases API oficial e retorna versão + URL do instalador Windows."""
    meta = TOOLS_CATALOG.get(tool_id)
    if not meta:
        return {"ok": False, "error": f"Ferramenta desconhecida: {tool_id}"}

    api_url = f"https://api.github.com/repos/{meta['github_repo']}/releases/latest"
    req = urllib.request.Request(
        api_url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/vnd.github+json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        return {"ok": False, "error": f"Erro ao consultar GitHub ({meta['short_name']}): {e}"}

    tag = (data.get("tag_name") or "").strip()
    asset = select_installer_asset(data.get("assets") or [], meta["installer_asset_regex"])
    if not asset or not asset.get("download_url"):
        return {
            "ok": False,
            "tag": tag,
            "error": f"Instalador Windows (.exe) não encontrado na release {tag or 'latest'}.",
        }
    return {
        "ok": True,
        "tool_id": tool_id,
        "tag": tag,
        "asset_name": asset["name"],
        "size_bytes": asset["size"],
        "download_url": asset["download_url"],
        "html_url": data.get("html_url") or meta["releases_url"],
    }


def download_tool_installer(download_url, filename, progress_cb=None, cancel_event=None, timeout=30):
    """
    Baixa o instalador oficial em %APPDATA%\\PoE2-Nexus\\installers com streaming,
    reportando progresso e validando o cabeçalho executável Windows (PE 'MZ').
    """
    installers_dir = _get_installers_dir()
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(filename or "installer.exe"))
    if not safe_name.lower().endswith(".exe"):
        safe_name += ".exe"
    dest_path = os.path.join(installers_dir, safe_name)
    tmp_path = dest_path + ".part"

    req = urllib.request.Request(download_url, headers={"User-Agent": USER_AGENT})
    downloaded = 0
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            with open(tmp_path, "wb") as out_f:
                while True:
                    if cancel_event is not None and cancel_event.is_set():
                        raise RuntimeError("Download cancelado pelo usuário.")
                    chunk = resp.read(256 * 1024)
                    if not chunk:
                        break
                    out_f.write(chunk)
                    downloaded += len(chunk)
                    if progress_cb:
                        progress_cb(downloaded, total)

        # Valida cabeçalho PE 'MZ' (garante que é executável Windows real e não página HTML de erro)
        with open(tmp_path, "rb") as f:
            sig = f.read(2)
        if sig != b"MZ" or downloaded < 1024 * 1024:
            raise RuntimeError("Arquivo baixado inválido ou incompleto (cabeçalho PE ausente).")

        if os.path.exists(dest_path):
            try:
                os.remove(dest_path)
            except OSError:
                pass
        os.replace(tmp_path, dest_path)
        return dest_path
    except Exception:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        raise


def run_tool_installer(tool_id, installer_path, silent=True, cleanup=True):
    """
    Executa o instalador NSIS oficial (modo silencioso '/S' por padrão) e re-escaneia
    o sistema para confirmar a instalação automática.
    """
    meta = TOOLS_CATALOG.get(tool_id)
    if not meta:
        return {"ok": False, "error": f"Ferramenta desconhecida: {tool_id}"}
    if not installer_path or not os.path.isfile(installer_path):
        return {"ok": False, "error": "Arquivo do instalador não encontrado."}

    cmd = [installer_path]
    if silent and meta.get("silent_args"):
        cmd.extend(meta["silent_args"])

    try:
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if silent else 0
        proc = subprocess.Popen(cmd, creationflags=creation_flags)
        rc = proc.wait(timeout=420)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "Tempo limite excedido aguardando o instalador finalizar."}
    except OSError as e:
        return {"ok": False, "error": f"Não foi possível iniciar o instalador: {e}"}

    if cleanup:
        try:
            os.remove(installer_path)
        except OSError:
            pass

    det = detect_tool_installation(tool_id)
    if det["installed"]:
        return {
            "ok": True,
            "return_code": rc,
            "exe_path": det["exe_path"],
            "install_dir": det["install_dir"],
        }
    return {
        "ok": False,
        "return_code": rc,
        "error": f"Instalador finalizou (código {rc}), mas o executável ainda não foi detectado. Clique em 'Re-escanear PC' se instalou em outra pasta.",
    }


def launch_companion_tool(tool_id, exe_path=None):
    """Abre o Path of Building 2 ou Exiled Exchange 2 em processo independente."""
    target = exe_path or detect_tool_installation(tool_id).get("exe_path", "")
    if not target or not os.path.isfile(target):
        return {"ok": False, "error": "Executável não encontrado neste PC."}
    try:
        work_dir = os.path.dirname(target)
        detached = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        subprocess.Popen([target], cwd=work_dir, creationflags=detached)
        return {"ok": True, "exe_path": target}
    except Exception as e:
        return {"ok": False, "error": f"Falha ao abrir aplicativo: {e}"}


# --- DETECÇÃO & LAUNCH DO PRÓPRIO PATH OF EXILE 2 (STEAM / STANDALONE / CUSTOM) ---

POE2_STEAM_APP_ID = "2694490"
POE2_PROCESS_NAMES = frozenset({
    "pathofexilesteam.exe",
    "pathofexile_x64steam.exe",
    "pathofexile.exe",
    "pathofexile_x64.exe",
    "pathofexile2.exe",
    "pathofexile_x64_kg.exe",
})


def is_poe2_game_running(running_names=None):
    """Retorna True se o executável oficial do Path of Exile 2 estiver aberto no Windows (<2ms)."""
    names = running_names if running_names is not None else get_running_process_names()
    return any(p in names for p in POE2_PROCESS_NAMES)


def _find_steam_poe2_installed():
    """Verifica via Registro do Steam + libraryfolders.vdf se Path of Exile 2 (AppID 2694490) está instalado."""
    steam_dirs = []
    if winreg is not None:
        for hive, subkey, val_name in (
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
        ):
            try:
                with winreg.OpenKey(hive, subkey) as k:
                    v = str(winreg.QueryValueEx(k, val_name)[0] or "").strip()
                    if v and os.path.isdir(v):
                        steam_dirs.append(os.path.normpath(v))
            except OSError:
                continue

    if not steam_dirs:
        for fallback in (r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam"):
            if os.path.isdir(fallback):
                steam_dirs.append(fallback)

    library_roots = []
    for sdir in steam_dirs:
        library_roots.append(sdir)
        vdf = os.path.join(sdir, "steamapps", "libraryfolders.vdf")
        if os.path.isfile(vdf):
            try:
                with open(vdf, "r", encoding="utf-8", errors="ignore") as f:
                    txt = f.read()
                if f'"{POE2_STEAM_APP_ID}"' in txt:
                    return True
                for m in re.finditer(r'"path"\s+"([^"]+)"', txt):
                    lib = os.path.normpath(m.group(1).replace("\\\\", "\\"))
                    if lib and os.path.isdir(lib) and lib not in library_roots:
                        library_roots.append(lib)
            except OSError:
                pass

    for root in library_roots:
        if os.path.isfile(os.path.join(root, "steamapps", f"appmanifest_{POE2_STEAM_APP_ID}.acf")):
            return True
        game_dir = os.path.join(root, "steamapps", "common", "Path of Exile 2")
        if os.path.isdir(game_dir):
            return True

    # Varre unidades comuns para SteamLibrary (ex: D:\SteamLibrary\steamapps\common\Path of Exile 2)
    for drive in ("C:", "D:", "E:", "F:"):
        if os.path.isdir(os.path.join(drive + "\\", "SteamLibrary", "steamapps", "common", "Path of Exile 2")):
            return True

    return False


def _find_standalone_poe2_exe():
    """Procura o cliente Standalone oficial do Path of Exile 2 (GGG) no Registro e pastas padrão."""
    candidates = []
    for drive in ("C:", "D:", "E:", "F:"):
        for base in (
            os.path.join(drive + "\\", "Program Files (x86)", "Grinding Gear Games", "Path of Exile 2"),
            os.path.join(drive + "\\", "Program Files", "Grinding Gear Games", "Path of Exile 2"),
            os.path.join(drive + "\\", "Games", "Path of Exile 2"),
        ):
            for exe_name in ("PathOfExile_x64.exe", "PathOfExile.exe"):
                candidates.append(os.path.join(base, exe_name))

    for reg_dir in _scan_registry_install_dirs(["path of exile 2"]):
        for exe_name in ("PathOfExile_x64.exe", "PathOfExile.exe"):
            candidates.append(os.path.join(reg_dir, exe_name))

    for cand in candidates:
        if cand and os.path.isfile(cand):
            return os.path.normpath(cand)
    return ""


def detect_poe2_game(custom_exe_path=""):
    """
    Detecta automaticamente a instalação do Path of Exile 2 no PC:
      1. Caminho customizado salvo pelo usuário (se existir)
      2. Steam (AppID 2694490 -> `steam://rungameid/2694490`)
      3. Cliente Standalone da GGG (`PathOfExile_x64.exe` / `PathOfExile.exe`)
    """
    custom = (custom_exe_path or "").strip()
    if custom and os.path.isfile(custom):
        return {"found": True, "kind": "custom", "target": custom, "label": "Standalone"}

    if _find_steam_poe2_installed():
        return {
            "found": True,
            "kind": "steam",
            "target": f"steam://rungameid/{POE2_STEAM_APP_ID}",
            "label": "Steam",
        }

    standalone = _find_standalone_poe2_exe()
    if standalone:
        return {"found": True, "kind": "standalone", "target": standalone, "label": "Standalone"}

    return {"found": False, "kind": "", "target": "", "label": ""}


def launch_poe2_game(custom_exe_path=""):
    """Inicia o Path of Exile 2 via Steam ou executável Standalone."""
    det = detect_poe2_game(custom_exe_path=custom_exe_path)
    if not det.get("found"):
        return {"ok": False, "not_found": True, "error": "Instalação do Path of Exile 2 não encontrada automaticamente."}

    target = det["target"]
    try:
        if det["kind"] == "steam":
            os.startfile(target)
        else:
            work_dir = os.path.dirname(target)
            detached = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            subprocess.Popen([target], cwd=work_dir, creationflags=detached)
        return {"ok": True, "kind": det["kind"], "label": det["label"], "target": target}
    except Exception as e:
        return {"ok": False, "not_found": False, "error": f"Falha ao iniciar Path of Exile 2: {e}"}
