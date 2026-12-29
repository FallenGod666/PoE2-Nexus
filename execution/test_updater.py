import os
import subprocess
import sys
import tempfile
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from updater import (
    _select_exe_asset,
    build_updater_script_content,
    check_for_update,
    is_newer_version,
    parse_version,
    validate_downloaded_exe,
)


def test_version_parsing():
    assert parse_version("1.0.0") == (1, 0, 0)
    assert parse_version("v1.1.0") == (1, 1, 0)
    assert is_newer_version("v1.1.0", "1.0.0")
    assert not is_newer_version("1.0.0", "1.0.0")
    print("[OK] Comparação de versões SemVer.")


def test_asset_selection_and_api_check():
    assets = [
        {"name": "SHA256SUMS.txt", "browser_download_url": "https://example.com/sha.txt", "size": 120},
        {"name": "PoE2-Nexus.exe", "browser_download_url": "https://example.com/PoE2-Nexus.exe", "size": 34_000_000},
    ]
    selected = _select_exe_asset(assets)
    assert selected is not None and selected["name"] == "PoE2-Nexus.exe"

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "tag_name": "v1.1.0",
        "body": "Atualização PoE2 Nexus",
        "html_url": "https://github.com/FallenGod666/PoE2-Nexus/releases/tag/v1.1.0",
        "assets": assets,
    }
    with patch("updater.requests.get", return_value=mock_resp):
        info = check_for_update(current_version="1.0.0")
        assert info["update_available"] is True
        assert info["latest_version"] == "1.1.0"
        assert info["download_url"] == "https://example.com/PoE2-Nexus.exe"

    with patch("updater.requests.get", return_value=mock_resp):
        info_same = check_for_update(current_version="1.1.0")
        assert info_same["update_available"] is False

    print("[OK] Seleção de asset e checagem GitHub Releases (mocked).")


def test_exe_validation_and_bat_script():
    with tempfile.TemporaryDirectory() as tmpdir:
        bad_html = os.path.join(tmpdir, "bad.exe")
        with open(bad_html, "wb") as f:
            f.write(b"<html>Error</html>" * 50000)
        ok, _ = validate_downloaded_exe(bad_html, min_bytes=100)
        assert not ok

        good_exe = os.path.join(tmpdir, "good.exe")
        with open(good_exe, "wb") as f:
            f.write(b"MZ" + b"\x00" * 1024)
        ok2, _ = validate_downloaded_exe(good_exe, min_bytes=512)
        assert ok2

    bat = build_updater_script_content(r"C:\Apps\PoE2-Nexus.exe", r"C:\Temp\new.exe")
    assert r'set "TARGET=C:\Apps\PoE2-Nexus.exe"' in bat
    assert 'copy /Y "%NEWEXE%" "%TARGET%"' in bat
    assert 'start "" "%TARGET%"' in bat
    print("[OK] Validação de .exe (MZ) e script .bat aprovados.")


if __name__ == "__main__":
    test_version_parsing()
    test_asset_selection_and_api_check()
    test_exe_validation_and_bat_script()
    print("=== TODOS OS TESTES DO UPDATER PASSARAM ===")
