import io
import os
import sys
import tempfile
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import companion_tools as ct


def test_select_installer_assets():
    pob_assets = [
        {"name": "PathOfBuildingCommunity-PoE2-Portable.zip", "size": 495000000, "browser_download_url": "https://gh/pob.zip"},
        {"name": "PathOfBuildingCommunity-PoE2-Setup.exe", "size": 466000000, "browser_download_url": "https://gh/pob-setup.exe"},
    ]
    a1 = ct.select_installer_asset(pob_assets, ct.TOOLS_CATALOG["pob2"]["installer_asset_regex"])
    assert a1 and a1["name"] == "PathOfBuildingCommunity-PoE2-Setup.exe"

    ee2_assets = [
        {"name": "Exiled-Exchange-2-1.0.104-universal.dmg", "size": 220000000, "browser_download_url": "https://gh/ee2.dmg"},
        {"name": "Exiled-Exchange-2-Setup-1.0.104.exe.blockmap", "size": 200000, "browser_download_url": "https://gh/ee2.blockmap"},
        {"name": "Exiled-Exchange-2-Setup-1.0.104.exe", "size": 114000000, "browser_download_url": "https://gh/ee2-setup.exe"},
    ]
    a2 = ct.select_installer_asset(ee2_assets, ct.TOOLS_CATALOG["ee2"]["installer_asset_regex"])
    assert a2 and a2["name"] == "Exiled-Exchange-2-Setup-1.0.104.exe"
    print("[OK] Seleção oficial dos instaladores .exe (PoB2 e EE2, ignorando .dmg/.blockmap/.zip).")


def test_clean_reg_path():
    assert ct._clean_reg_path('"C:\\Apps\\Exiled Exchange 2\\Exiled Exchange 2.exe",0').endswith("Exiled Exchange 2.exe")
    assert ct._clean_reg_path("C:\\PoB2\\Path of Building-PoE2.exe,0").endswith("Path of Building-PoE2.exe")
    print("[OK] Normalização de caminhos do Registro do Windows.")


def test_download_validation_and_silent_install_mock():
    with tempfile.TemporaryDirectory() as tmpd:
        # 1. Rejeita arquivo HTML corrompido (sem cabeçalho PE 'MZ')
        bad_resp = MagicMock()
        bad_resp.__enter__.return_value = bad_resp
        bad_resp.headers = {"Content-Length": "2048"}
        bad_resp.read.side_effect = [b"<html>Error 500</html>", b""]
        with patch("companion_tools._get_installers_dir", return_value=tmpd), \
             patch("urllib.request.urlopen", return_value=bad_resp):
            try:
                ct.download_tool_installer("https://example.com/bad.exe", "bad.exe")
                assert False, "Deveria rejeitar arquivo sem cabeçalho MZ!"
            except RuntimeError as e:
                assert "PE" in str(e) or "inválido" in str(e)

        # 2. Aceita arquivo PE 'MZ' válido >= 1 MB
        good_payload = b"MZ" + (b"\x00" * (1024 * 1024 + 64))
        good_resp = MagicMock()
        good_resp.__enter__.return_value = good_resp
        good_resp.headers = {"Content-Length": str(len(good_payload))}
        good_resp.read.side_effect = [good_payload, b""]
        prog_hits = []
        with patch("companion_tools._get_installers_dir", return_value=tmpd), \
             patch("urllib.request.urlopen", return_value=good_resp):
            out_path = ct.download_tool_installer(
                "https://example.com/Exiled-Exchange-2-Setup-1.0.104.exe",
                "Exiled-Exchange-2-Setup-1.0.104.exe",
                progress_cb=lambda d, t: prog_hits.append((d, t)),
            )
            assert os.path.isfile(out_path) and len(prog_hits) >= 1

        # 3. Testa run_tool_installer silencioso ('/S') com detecção pós-instalação
        fake_proc = MagicMock()
        fake_proc.wait.return_value = 0
        with patch("subprocess.Popen", return_value=fake_proc) as mp, \
             patch("companion_tools.detect_tool_installation", return_value={"installed": True, "exe_path": "C:\\EE2\\Exiled Exchange 2.exe", "install_dir": "C:\\EE2"}):
            res = ct.run_tool_installer("ee2", out_path, silent=True, cleanup=True)
            assert res["ok"] is True
            called_cmd = mp.call_args[0][0]
            assert called_cmd[1:] == ["/S"], f"Esperava flag '/S', veio {called_cmd}"
            assert not os.path.exists(out_path)  # limpou instalador temporário!
    print("[OK] Validação PE 'MZ' no download + execução silenciosa '/S' + limpeza pós-instalação.")


def test_local_detection_and_gui_states():
    # Detecção real no PC atual
    det = ct.detect_all_companion_tools()
    print(f"    Local detectado: PoB2={det['pob2']['installed']} ({det['pob2']['exe_path']}) | EE2={det['ee2']['installed']} ({det['ee2']['exe_path']})")

    # Smoke test da UI em ambos os estados (instalado -> 'Abrir' | não instalado -> 'Baixar e Instalar')
    import customtkinter as ctk
    from companion_tools_app import CompanionToolsWindow

    root = ctk.CTk()
    root.withdraw()
    with patch("companion_tools_app.fetch_latest_tool_release", return_value={"ok": True, "tag": "v1.0.0", "size_bytes": 100 * 1024 * 1024, "download_url": "https://x", "asset_name": "setup.exe"}):
        win = CompanionToolsWindow(root)
        win._apply_scan_results({
            "pob2": {"installed": True, "exe_path": "C:\\PoB2\\Path of Building-PoE2.exe", "install_dir": "C:\\PoB2"},
            "ee2": {"installed": False, "exe_path": "", "install_dir": ""},
        })
        root.update_idletasks()
        assert "Abrir" in win._cards["pob2"]["btn_primary"].cget("text")
        assert "Baixar e Instalar" in win._cards["ee2"]["btn_primary"].cget("text")
        win.on_closing()
    root.destroy()
    print("[OK] GUI CompanionToolsWindow validada nos 2 estados (Instalado -> Abrir | Ausente -> Baixar e Instalar).")


def test_version_comparison_and_update_button_guard():
    assert ct.is_tool_update_available("0.26.0", "v0.27.0") is True
    assert ct.is_tool_update_available("0.27.0", "v0.27.0") is False
    assert ct.is_tool_update_available("1.0.104", "v1.0.104") is False
    assert ct.is_tool_update_available("1.0.105", "v1.0.104") is False
    assert ct.is_tool_update_available("1.0.103", "v1.0.104") is True

    det = ct.detect_all_companion_tools()
    print(f"    Local detectado: PoB2={det['pob2']['installed']} v={det['pob2']['installed_version']!r} | EE2={det['ee2']['installed']} v={det['ee2']['installed_version']!r}")

    import customtkinter as ctk
    from companion_tools_app import CompanionToolsWindow

    root = ctk.CTk()
    root.withdraw()
    with patch("companion_tools_app.fetch_latest_tool_release", return_value={"ok": True, "tag": "v0.27.0", "size_bytes": 100 * 1024 * 1024, "download_url": "https://x", "asset_name": "setup.exe"}):
        win = CompanionToolsWindow(root)
        win._apply_scan_results({
            "pob2": {"installed": True, "exe_path": "C:\\PoB2\\Path of Building-PoE2.exe", "install_dir": "C:\\PoB2", "installed_version": "0.27.0"},
            "ee2": {"installed": True, "exe_path": "C:\\EE2\\Exiled Exchange 2.exe", "install_dir": "C:\\EE2", "installed_version": "1.0.100"},
        })
        win._apply_release_info("pob2", {"ok": True, "tag": "v0.27.0", "size_bytes": 445 * 1024 * 1024})
        win._apply_release_info("ee2", {"ok": True, "tag": "v1.0.104", "size_bytes": 109 * 1024 * 1024})
        root.update_idletasks()
        # PoB2 já atualizado -> botão desabilitado '✓ Atualizado'
        assert win._cards["pob2"]["btn_reinstall"].cget("state") == "disabled"
        assert "Atualizado" in win._cards["pob2"]["btn_reinstall"].cget("text")
        # EE2 desatualizado -> botão habilitado '⬇ Atualizar v1.0.104'
        assert win._cards["ee2"]["btn_reinstall"].cget("state") == "normal"
        assert "v1.0.104" in win._cards["ee2"]["btn_reinstall"].cget("text")
        win.on_closing()
    root.destroy()
    print("[OK] Comparação de versão local vs GitHub: bloqueia download se atualizado e libera se houver update.")


def test_running_process_detection_and_app_aberto_state():
    # Win32 snapshot deve encontrar pelo menos python.exe rodando agora
    procs = ct.get_running_process_names()
    assert len(procs) > 5 and any("python" in p for p in procs), f"Snapshot Win32 falhou: {len(procs)}"
    assert ct.is_tool_running("ee2", running_names={"exiled exchange 2.exe", "explorer.exe"}) is True
    assert ct.is_tool_running("ee2", running_names={"explorer.exe"}) is False
    assert ct.is_tool_running("pob2", running_names={"path of building-poe2.exe"}) is True

    import customtkinter as ctk
    from companion_tools_app import CompanionToolsWindow

    root = ctk.CTk()
    root.withdraw()
    with patch("companion_tools_app.fetch_latest_tool_release", return_value={"ok": True, "tag": "v1.0.104", "size_bytes": 100 * 1024 * 1024, "download_url": "https://x", "asset_name": "setup.exe"}):
        win = CompanionToolsWindow(root)
        win._apply_scan_results({
            "pob2": {"installed": True, "exe_path": "C:\\PoB2\\Path of Building-PoE2.exe", "install_dir": "C:\\PoB2", "installed_version": "0.27.0", "running": False},
            "ee2": {"installed": True, "exe_path": "C:\\EE2\\Exiled Exchange 2.exe", "install_dir": "C:\\EE2", "installed_version": "1.0.104", "running": True},
        })
        root.update_idletasks()
        assert "Abrir" in win._cards["pob2"]["btn_primary"].cget("text")
        assert win._cards["pob2"]["btn_primary"].cget("state") == "normal"
        assert "App Aberto" in win._cards["ee2"]["btn_primary"].cget("text")
        assert win._cards["ee2"]["btn_primary"].cget("state") == "disabled"
        win.on_closing()
    root.destroy()
    print("[OK] Detecção Win32 de processo ativo: muda automaticamente para '🟢 App Aberto' (desabilitado) quando rodando.")


def test_poe2_game_detection_and_running_check():
    det = ct.detect_poe2_game()
    assert isinstance(det, dict) and "found" in det
    print(f"    PoE2 detectado localmente: found={det['found']} kind='{det['kind']}' target='{det['target']}'")
    assert ct.is_poe2_game_running(running_names={"explorer.exe", "pathofexilesteam.exe"}) is True
    assert ct.is_poe2_game_running(running_names={"explorer.exe", "pathofexile_x64.exe"}) is True
    assert ct.is_poe2_game_running(running_names={"explorer.exe", "chrome.exe"}) is False
    print("[OK] Detecção do jogo Path of Exile 2 (Steam/Standalone) e status Win32 '🟢 PoE 2 Aberto'.")


if __name__ == "__main__":
    test_select_installer_assets()
    test_clean_reg_path()
    test_download_validation_and_silent_install_mock()
    test_local_detection_and_gui_states()
    test_version_comparison_and_update_button_guard()
    test_running_process_detection_and_app_aberto_state()
    test_poe2_game_detection_and_running_check()
    print("=== TODOS OS TESTES DO COMPANION TOOLS PASSARAM ===")
