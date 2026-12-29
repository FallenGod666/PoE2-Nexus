import os
import re
import subprocess
import sys
import requests

try:
    from app_paths import get_app_data_dir
    from version import (
        APP_VERSION,
        GITHUB_LATEST_RELEASE_API,
        RELEASE_ASSET_NAME,
    )
except ImportError:
    from execution.app_paths import get_app_data_dir
    from execution.version import (
        APP_VERSION,
        GITHUB_LATEST_RELEASE_API,
        RELEASE_ASSET_NAME,
    )

MIN_VALID_EXE_BYTES = 500_000  # 500 KB mínimo para evitar páginas HTML de erro


def parse_version(version_str):
    """
    Converte strings como 'v2.1.0', '2.1', '2.1.3-beta' em tupla numérica (2, 1, 0)
    para comparação determinística de versões.
    """
    cleaned = str(version_str or "").strip().lstrip("vV")
    numbers = [int(n) for n in re.findall(r"\d+", cleaned)]
    while len(numbers) < 3:
        numbers.append(0)
    return tuple(numbers[:3])


def is_newer_version(latest_str, current_str=APP_VERSION):
    """Retorna True se latest_str for estritamente maior que current_str."""
    return parse_version(latest_str) > parse_version(current_str)


def get_updates_dir():
    """Retorna a pasta temporária de updates dentro de AppData\\Roaming\\PoE2-Nexus\\updates."""
    updates_dir = os.path.join(get_app_data_dir(), "updates")
    os.makedirs(updates_dir, exist_ok=True)
    return updates_dir


def _select_exe_asset(assets, preferred_name=RELEASE_ASSET_NAME):
    """Seleciona o asset .exe da release (priorizando RELEASE_ASSET_NAME)."""
    if not isinstance(assets, list):
        return None
    preferred_lower = preferred_name.lower()
    fallback = None
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name", ""))
        url = asset.get("browser_download_url", "")
        if not url:
            continue
        if name.lower() == preferred_lower:
            return asset
        if name.lower().endswith(".exe") and fallback is None:
            fallback = asset
    return fallback


def check_for_update(current_version=APP_VERSION, api_url=GITHUB_LATEST_RELEASE_API, timeout=6):
    """
    Consulta a última Release no GitHub e verifica se existe uma versão mais nova
    com executável (.exe) anexado. Nunca lança exceção para não travar a inicialização.
    """
    result = {
        "update_available": False,
        "current_version": str(current_version),
        "latest_version": str(current_version),
        "download_url": "",
        "asset_name": "",
        "asset_size": 0,
        "release_notes": "",
        "release_url": "",
        "error": None,
    }

    try:
        resp = requests.get(
            api_url,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": f"PoE2-Nexus-Updater/{current_version}",
            },
            timeout=timeout,
        )
        if resp.status_code == 404:
            # Nenhuma release publicada ainda no repositório
            return result
        if resp.status_code != 200:
            result["error"] = f"HTTP {resp.status_code}"
            return result

        payload = resp.json()
        tag = str(payload.get("tag_name") or payload.get("name") or "").strip()
        if not tag:
            return result

        latest_clean = tag.lstrip("vV")
        result["latest_version"] = latest_clean
        result["release_notes"] = str(payload.get("body") or "").strip()
        result["release_url"] = str(payload.get("html_url") or "").strip()

        asset = _select_exe_asset(payload.get("assets", []))
        if asset:
            result["download_url"] = str(asset.get("browser_download_url", ""))
            result["asset_name"] = str(asset.get("name", RELEASE_ASSET_NAME))
            result["asset_size"] = int(asset.get("size", 0) or 0)

        if is_newer_version(latest_clean, current_version) and result["download_url"]:
            result["update_available"] = True
        return result
    except Exception as e:
        result["error"] = str(e)
        return result


def validate_downloaded_exe(file_path, min_bytes=MIN_VALID_EXE_BYTES):
    """Valida que o arquivo baixado existe, tem tamanho válido e cabeçalho PE ('MZ')."""
    if not file_path or not os.path.exists(file_path):
        return False, "Arquivo baixado não encontrado."
    size = os.path.getsize(file_path)
    if size < min_bytes:
        return False, f"Arquivo incompleto ou inválido ({size} bytes)."
    try:
        with open(file_path, "rb") as f:
            header = f.read(2)
        if header != b"MZ":
            return False, "Arquivo baixado não é um executável Windows válido."
    except Exception as e:
        return False, f"Erro ao validar arquivo: {e}"
    return True, "OK"


def download_update(download_url, progress_callback=None, timeout=30):
    """
    Baixa o novo executável via streaming para AppData\\Roaming\\PoE2-Nexus\\updates.
    Retorna o caminho do arquivo baixado após validação.
    """
    updates_dir = get_updates_dir()
    dest_path = os.path.join(updates_dir, "PoE2-Nexus_update.exe")
    part_path = dest_path + ".part"

    with requests.get(
        download_url,
        headers={"User-Agent": f"PoE2-Nexus-Updater/{APP_VERSION}"},
        stream=True,
        timeout=timeout,
    ) as resp:
        resp.raise_for_status()
        total = int(resp.headers.get("Content-Length", 0) or 0)
        downloaded = 0

        with open(part_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=65536):
                if not chunk:
                    continue
                f.write(chunk)
                downloaded += len(chunk)
                if progress_callback:
                    progress_callback(downloaded, total)

    ok, reason = validate_downloaded_exe(part_path)
    if not ok:
        try:
            os.remove(part_path)
        except Exception:
            pass
        raise RuntimeError(reason)

    os.replace(part_path, dest_path)
    return dest_path


def build_updater_script_content(current_exe, new_exe, pid=None):
    """
    Gera o script .bat silencioso que aguarda o executável antigo liberar o arquivo,
    substitui pelo novo .exe, reabre o app e se auto-remove.
    Evita tasklist/find/timeout (que podem travar ou abrir console no Windows).
    """
    return (
        "@echo off\r\n"
        "chcp 65001 >nul\r\n"
        f'set "TARGET={current_exe}"\r\n'
        f'set "NEWEXE={new_exe}"\r\n'
        "set /a TRIES=0\r\n"
        ":tryloop\r\n"
        "ping -n 2 127.0.0.1 >nul\r\n"
        'copy /Y "%NEWEXE%" "%TARGET%" >nul 2>&1\r\n'
        "if errorlevel 1 (\r\n"
        "    set /a TRIES+=1\r\n"
        "    if %TRIES% LSS 25 goto tryloop\r\n"
        "    goto cleanup\r\n"
        ")\r\n"
        ":cleanup\r\n"
        'del /F /Q "%NEWEXE%" >nul 2>&1\r\n'
        'start "" "%TARGET%"\r\n'
        'del /F /Q "%~f0" >nul 2>&1\r\n'
    )


def apply_update_and_restart(new_exe_path):
    """
    Em modo executável (PyInstaller), dispara o script silencioso de substituição
    e reinício automático. Em modo dev (.py), retorna False sem sobrescrever python.exe.
    """
    if not getattr(sys, "frozen", False):
        return False

    current_exe = os.path.abspath(sys.executable)
    updates_dir = get_updates_dir()
    bat_path = os.path.join(updates_dir, "apply_update.bat")

    script_content = build_updater_script_content(
        current_exe=current_exe,
        new_exe=os.path.abspath(new_exe_path),
    )
    with open(bat_path, "w", encoding="utf-8") as f:
        f.write(script_content)

    # Limpa variáveis internas do PyInstaller/Tcl do processo antigo para o novo .exe iniciar limpo
    clean_env = os.environ.copy()
    for var in (
        "_MEIPASS",
        "_MEIPASS2",
        "_PYI_APPLICATION_HOME_DIR",
        "_PYI_ARCHIVE_FILE",
        "TCL_LIBRARY",
        "TK_LIBRARY",
    ):
        clean_env.pop(var, None)

    # Usa apenas CREATE_NO_WINDOW (sem DETACHED_PROCESS) + DEVNULL para não abrir janela CMD
    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    subprocess.Popen(
        ["cmd.exe", "/c", bat_path],
        env=clean_env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creation_flags,
        close_fds=True,
    )
    return True
