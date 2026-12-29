import base64
import os
import shutil
import sys
import tempfile
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from pob_clipboard import looks_like_poe_item
from pob_engine import (
    PoB2HeadlessEngine,
    decode_pob_share_code,
    find_pob2_builds_dir,
    find_pob2_install_dir,
    is_valid_pob2_dir,
    list_pob2_builds,
    looks_like_pob2_builds_dir,
    parse_pob_color_segments,
)
from pob_overlay_app import (
    DEFAULT_HOTKEY,
    FORBIDDEN_HOTKEYS,
    ensure_pob2_profile_config,
    format_hotkey_display,
    make_default_pob2_profile_config,
    normalize_hotkey,
)


def test_color_segment_parser():
    line = "^7(replacing ^xFFFF77Damnation Palm, Tempered Mitts^7)"
    segs = parse_pob_color_segments(line)
    assert segs == [
        ("(replacing ", "#f8fafc"),
        ("Damnation Palm, Tempered Mitts", "#ffff77"),
        (")", "#f8fafc"),
    ], f"Unexpected segments: {segs}"

    green = parse_pob_color_segments("^x33FF77+422.5 Full DPS (+7.9%)")
    assert green == [("+422.5 Full DPS (+7.9%)", "#33ff77")]
    print("[OK] Parser de códigos de cor do PoB2.")


def test_share_code_decoding():
    sample_xml = "<PathOfBuilding2><Build level='40'/></PathOfBuilding2>"
    encoded = base64.urlsafe_b64encode(zlib.compress(sample_xml.encode("utf-8"))).decode("ascii").rstrip("=")
    decoded = decode_pob_share_code(encoded)
    assert decoded == sample_xml
    print("[OK] Decodificador de código de compartilhamento PoB2 (base64 + zlib).")


def test_item_clipboard_detector():
    assert looks_like_poe_item("Item Class: Gloves\nRarity: Unique\nAerisvane's Wings\n")
    assert looks_like_poe_item("Rarity: Rare\nDamnation Palm\nTempered Mitts\n")
    assert not looks_like_poe_item("https://poe.ninja/poe2/builds")
    assert not looks_like_poe_item("")
    print("[OK] Detecção de texto de item do PoE2.")


def test_live_pob2_engine_if_available():
    pob_dir = find_pob2_install_dir()
    builds = list_pob2_builds()
    if not pob_dir or not builds:
        print("[SKIP] Instalação local ou builds do PoB2 não acessíveis neste ambiente.")
        return

    # Simula ambiente PyInstaller --onefile (SetDllDirectoryW apontando para pasta temporária vazia)
    import ctypes
    sim_meipass = tempfile.mkdtemp()
    try:
        ctypes.windll.kernel32.SetDllDirectoryW(sim_meipass)
    except Exception:
        pass

    eng = PoB2HeadlessEngine(pob_dir=pob_dir)
    try:
        eng.initialize()
        binfo = eng.load_build_file(builds[0]["path"])
        assert binfo.get("ok"), f"Falha ao carregar build: {binfo}"

        # 1. Teste de Luva (1 slot + unsupported mod — formato real Ctrl+C do PoE2)
        gloves_text = (
            "Item Class: Gloves\n"
            "Rarity: Unique\n"
            "Aerisvane's Wings\n"
            "Burnished Gauntlets\n"
            "--------\n"
            "Quality: +20%\n"
            "Armour: 180\n"
            "Evasion Rating: 163\n"
            "--------\n"
            "Requirements:\n"
            "Level: 54\n"
            "--------\n"
            "Item Level: 54\n"
            "--------\n"
            "100% increased Armour and Evasion\n"
            "11% increased Attack Speed\n"
            "+25 to Intelligence\n"
            "Decimating Strike\n"
            "--------\n"
            "Even the boldest wings fall.\n"
        )
        res_gloves = eng.compare_item(gloves_text)
        assert res_gloves.get("ok"), f"Falha na luva: {res_gloves}"
        assert len(res_gloves["slots"]) == 1
        assert res_gloves["slots"][0]["slot_label"] == "Gloves"
        assert len(res_gloves["slots"][0]["tooltip_lines"]) > 0
        assert any("Decimating Strike" in m for m in res_gloves["item"]["unsupported_mods"])

        # 2. Teste de Anel (2 slots: Ring 1 e Ring 2)
        ring_text = (
            "Item Class: Rings\n"
            "Rarity: Rare\n"
            "Viper Band\n"
            "Ruby Ring\n"
            "--------\n"
            "+25% to Fire Resistance (implicit)\n"
            "--------\n"
            "+55 to maximum Life\n"
            "+20% to Cold Resistance\n"
            "Adds 5 to 12 Physical Damage to Attacks\n"
        )
        res_ring = eng.compare_item(ring_text)
        assert res_ring.get("ok"), f"Falha no anel: {res_ring}"
        assert len(res_ring["slots"]) == 2, f"Esperava 2 slots para anel, veio {len(res_ring['slots'])}"

        # 3. Texto inválido -> erro limpo (sem crash)
        res_bad = eng.compare_item("texto aleatorio qualquer")
        assert not res_bad.get("ok") and res_bad.get("error")

        # 4. Teste de auto-reload ao salvar a build em tempo real (Ctrl+S no PoB2)
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_xml = os.path.join(tmpdir, "live_build.xml")
            shutil.copyfile(builds[0]["path"], temp_xml)
            r_load = eng.load_build_file(temp_xml)
            assert r_load.get("ok")
            assert not eng.is_loaded_build_modified()

            new_mtime = os.path.getmtime(temp_xml) + 5.0
            os.utime(temp_xml, (new_mtime, new_mtime))
            assert eng.is_loaded_build_modified()
            reloaded = eng.reload_if_modified()
            assert reloaded is not None and reloaded.get("ok")
            assert not eng.is_loaded_build_modified()

        print(f"[OK] Motor real PoB2 validado na build '{binfo['build_name']}' (Luvas 1-slot, Anel 2-slots e Auto-Reload).")
    finally:
        eng.close()


def test_hotkey_normalization_and_display():
    assert DEFAULT_HOTKEY == "."
    assert normalize_hotkey(".") == "."
    assert normalize_hotkey("Alt+S") == "alt+s"
    assert normalize_hotkey("shift+ctrl+q") == "ctrl+shift+q"
    assert normalize_hotkey("left alt + d") == "alt+d"
    assert normalize_hotkey("f3") == "f3"
    assert normalize_hotkey("") == "."
    assert format_hotkey_display(".") == "."
    assert format_hotkey_display("alt+s") == "Alt + S"
    assert format_hotkey_display("ctrl+shift+q") == "Ctrl + Shift + Q"
    assert format_hotkey_display("f4") == "F4"
    assert "ctrl+c" in FORBIDDEN_HOTKEYS
    print("[OK] Normalização e formatação de atalho configurável (padrão '.').")


def test_pob2_profile_config_defaults():
    cfg = make_default_pob2_profile_config()
    assert cfg["enabled"] is False
    assert cfg["hotkey"] == "."
    assert cfg["display_mode"] == "full"

    fixed = ensure_pob2_profile_config({"enabled": 1, "hotkey": "Shift+Alt+D", "display_mode": "invalid"})
    assert fixed["enabled"] is True
    assert fixed["hotkey"] == "alt+shift+d"
    assert fixed["display_mode"] == "full"
    print("[OK] Normalização da configuração PoB2 por perfil.")


def test_pob2_folder_validation_regression():
    with tempfile.TemporaryDirectory() as tmpdir:
        builds_dir = os.path.join(tmpdir, "Builds")
        os.makedirs(builds_dir)
        with open(os.path.join(builds_dir, "assassin.xml"), "w", encoding="utf-8") as f:
            f.write("<PathOfBuilding2/>")

        # Pasta Builds NUNCA deve ser aceita como pasta de instalação do PoB2
        assert not is_valid_pob2_dir(builds_dir)
        assert looks_like_pob2_builds_dir(builds_dir)

        # Pasta de instalação real exige lua51.dll + Launch.lua
        install_dir = os.path.join(tmpdir, "PoB2Install")
        os.makedirs(install_dir)
        assert not is_valid_pob2_dir(install_dir)
        open(os.path.join(install_dir, "lua51.dll"), "wb").close()
        open(os.path.join(install_dir, "Launch.lua"), "w", encoding="utf-8").close()
        assert is_valid_pob2_dir(install_dir)
        assert not looks_like_pob2_builds_dir(install_dir)
    print("[OK] Regressão: validação de pasta PoB2 vs pasta Builds.")


if __name__ == "__main__":
    test_color_segment_parser()
    test_share_code_decoding()
    test_item_clipboard_detector()
    test_hotkey_normalization_and_display()
    test_pob2_profile_config_defaults()
    test_pob2_folder_validation_regression()
    test_live_pob2_engine_if_available()
    print("=== TODOS OS TESTES DO POB2 COMPARATOR PASSARAM ===")
