import base64
import ctypes
from ctypes import wintypes
import json
import os
import re
import sys
import urllib.request
import zlib

try:
    import winreg
except ImportError:
    winreg = None

# Constantes da C API do Lua 5.1 / LuaJIT
LUA_GLOBALSINDEX = -10002
LUA_MULTRET = -1
CSIDL_PERSONAL = 5


def is_valid_pob2_dir(path):
    """Retorna True somente se a pasta for a instalação real do PoB2 (lua51.dll + Launch.lua)."""
    return bool(
        path
        and os.path.isdir(path)
        and os.path.isfile(os.path.join(path, "lua51.dll"))
        and os.path.isfile(os.path.join(path, "Launch.lua"))
    )


_is_valid_pob2_dir = is_valid_pob2_dir


def looks_like_pob2_builds_dir(path):
    """Verifica se a pasta selecionada pelo usuário é a pasta de Builds (.xml) do PoB2."""
    if not path or not os.path.isdir(path):
        return False
    base_low = os.path.basename(os.path.normpath(path)).lower()
    if base_low == "builds":
        return True
    try:
        for entry in os.listdir(path):
            if entry.lower().endswith(".xml") and entry.lower() != "settings.xml":
                return True
    except OSError:
        pass
    return False


def _find_pob2_from_registry():
    """Busca o caminho de instalação do PoB2 nas chaves de desinstalação do Registro do Windows."""
    if winreg is None:
        return []
    found = []
    uninstall_keys = [
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    for hive, subkey_path in uninstall_keys:
        try:
            with winreg.OpenKey(hive, subkey_path) as root_key:
                idx = 0
                while True:
                    try:
                        subname = winreg.EnumKey(root_key, idx)
                        idx += 1
                    except OSError:
                        break
                    try:
                        with winreg.OpenKey(root_key, subname) as item_key:
                            display_name = ""
                            try:
                                display_name = str(winreg.QueryValueEx(item_key, "DisplayName")[0] or "")
                            except OSError:
                                pass
                            low = display_name.lower()
                            if "path of building" in low and ("poe2" in low or "poe 2" in low):
                                for val_name in ("InstallLocation", "DisplayIcon"):
                                    try:
                                        raw_val = str(winreg.QueryValueEx(item_key, val_name)[0] or "").strip().strip('"')
                                        if not raw_val:
                                            continue
                                        cand = os.path.dirname(raw_val) if val_name == "DisplayIcon" else raw_val
                                        if cand and cand not in found:
                                            found.append(cand)
                                    except OSError:
                                        pass
                    except OSError:
                        continue
        except OSError:
            continue
    return found


def _get_windows_documents_dir():
    """Retorna a pasta real de Documentos do Windows (respeitando pastas movidas e OneDrive)."""
    try:
        buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
        rc = ctypes.windll.shell32.SHGetFolderPathW(None, CSIDL_PERSONAL, None, 0, buf)
        if rc == 0 and buf.value and os.path.isdir(buf.value):
            return buf.value
    except Exception:
        pass
    userprofile = os.environ.get("USERPROFILE", os.path.expanduser("~"))
    return os.path.join(userprofile, "Documents")


def _read_build_path_from_pob_settings(settings_xml_path):
    """Lê eventual pasta customizada de builds configurada dentro do Settings.xml do PoB2."""
    if not settings_xml_path or not os.path.isfile(settings_xml_path):
        return ""
    try:
        with open(settings_xml_path, "r", encoding="utf-8", errors="replace") as f:
            content = f.read(32768)
        m = re.search(r'buildPath="([^"]+)"', content)
        if m:
            path = m.group(1).strip()
            if path and os.path.isdir(path):
                return path
    except Exception:
        pass
    return ""


def _resolve_bridge_lua_path():
    """Resolve pob_headless_bridge.lua tanto em modo dev quanto empacotado via PyInstaller."""
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(os.path.join(meipass, "pob_headless_bridge.lua"))
        candidates.append(os.path.join(meipass, "execution", "pob_headless_bridge.lua"))
    here = os.path.dirname(os.path.abspath(__file__))
    candidates.append(os.path.join(here, "pob_headless_bridge.lua"))
    candidates.append(os.path.abspath(os.path.join("execution", "pob_headless_bridge.lua")))
    for path in candidates:
        if os.path.isfile(path):
            return path
    return candidates[0]


def find_pob2_install_dir():
    """Procura automaticamente a pasta de instalação do Path of Building Community (PoE2)."""
    appdata = os.environ.get("APPDATA", "")
    localappdata = os.environ.get("LOCALAPPDATA", "")
    progfiles = os.environ.get("ProgramFiles", "")
    progfiles86 = os.environ.get("ProgramFiles(x86)", "")

    candidates = [
        os.path.join(appdata, "Path of Building Community (PoE2)"),
        os.path.join(localappdata, "Programs", "Path of Building Community (PoE2)"),
        os.path.join(progfiles, "Path of Building Community (PoE2)"),
        os.path.join(progfiles86, "Path of Building Community (PoE2)"),
    ]
    candidates.extend(_find_pob2_from_registry())

    for path in candidates:
        if _is_valid_pob2_dir(path):
            return path
    return ""


def find_pob2_builds_dir(pob_dir=None):
    """Retorna a pasta de builds XML do Path of Building (PoE2), checando Settings.xml e Documentos."""
    docs_dir = _get_windows_documents_dir()
    userprofile = os.environ.get("USERPROFILE", os.path.expanduser("~"))

    # 1. Checa Settings.xml do PoB2 (caso o usuário tenha pasta customizada de builds)
    settings_candidates = [
        os.path.join(docs_dir, "Path of Building (PoE2)", "Settings.xml"),
    ]
    if pob_dir:
        settings_candidates.append(os.path.join(pob_dir, "Settings.xml"))
    for sp in settings_candidates:
        custom_dir = _read_build_path_from_pob_settings(sp)
        if custom_dir:
            return custom_dir

    # 2. Caminhos padrão em Documentos / OneDrive / modo portátil
    candidates = [
        os.path.join(docs_dir, "Path of Building (PoE2)", "Builds"),
        os.path.join(userprofile, "Documents", "Path of Building (PoE2)", "Builds"),
        os.path.join(userprofile, "OneDrive", "Documents", "Path of Building (PoE2)", "Builds"),
        os.path.join(userprofile, "OneDrive", "Documentos", "Path of Building (PoE2)", "Builds"),
    ]
    if pob_dir:
        candidates.append(os.path.join(pob_dir, "Builds"))

    for path in candidates:
        if path and os.path.isdir(path):
            return path
    return ""


def list_pob2_builds(builds_dir=None):
    """Lista todos os arquivos .xml de builds salvos localmente no PoB2 (incluindo subpastas)."""
    root = builds_dir or find_pob2_builds_dir()
    if not root or not os.path.isdir(root):
        return []
    found = []
    for dirpath, _, filenames in os.walk(root):
        for fname in filenames:
            if fname.lower().endswith(".xml"):
                full = os.path.join(dirpath, fname)
                rel = os.path.relpath(full, root)
                label = rel[:-4]  # remove .xml
                try:
                    mtime = os.path.getmtime(full)
                except OSError:
                    mtime = 0.0
                found.append({"label": label, "path": full, "mtime": mtime})
    found.sort(key=lambda item: item["mtime"], reverse=True)
    return found


def decode_pob_share_code(code_or_url):
    """
    Decodifica um código de compartilhamento do PoB2 (base64 url-safe + zlib)
    ou baixa o raw de um link pobb.in (ex: https://pobb.in/XXXX).
    Retorna o XML decodificado como string.
    """
    text = (code_or_url or "").strip()
    if not text:
        raise ValueError("Código/URL do PoB vazio.")

    # Se for URL do pobb.in, baixa o endpoint /raw
    pobbin_match = re.match(r"^https?://(?:www\.)?pobb\.in/([A-Za-z0-9_-]+)/?$", text, re.IGNORECASE)
    if pobbin_match:
        raw_url = f"https://pobb.in/{pobbin_match.group(1)}/raw"
        req = urllib.request.Request(raw_url, headers={"User-Agent": "PoE2-Nexus-PoBComparator/1.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            text = resp.read().decode("utf-8", errors="replace").strip()

    # Converte base64 url-safe para padrão e adiciona padding
    b64 = text.replace("-", "+").replace("_", "/")
    b64 = re.sub(r"\s+", "", b64)
    pad = (-len(b64)) % 4
    if pad:
        b64 += "=" * pad

    compressed = base64.b64decode(b64)
    xml_bytes = zlib.decompress(compressed)
    return xml_bytes.decode("utf-8", errors="replace")


def parse_pob_color_segments(text):
    """
    Converte uma linha com códigos de cor do PoB2 (^xRRGGBB, ^7, ^8, etc.)
    em lista de tuplas [(segment_text, hex_color), ...].
    """
    if not text:
        return []

    code_map = {
        "^0": "#000000",
        "^1": "#ff3b3b",
        "^2": "#33ff77",
        "^3": "#38bdf8",
        "^4": "#facc15",
        "^5": "#f472b6",
        "^6": "#fb923c",
        "^7": "#f8fafc",
        "^8": "#94a3b8",
        "^9": "#d97706",
    }

    pattern = re.compile(r"(\^x[0-9a-fA-F]{6}|\^[0-9])")
    parts = pattern.split(text)
    current_color = "#f8fafc"
    segments = []
    for part in parts:
        if not part:
            continue
        if part.startswith("^x") and len(part) == 8:
            current_color = "#" + part[2:].lower()
        elif part in code_map:
            current_color = code_map[part]
        else:
            segments.append((part, current_color))
    return segments


class PoB2HeadlessEngine:
    """
    Wrapper Python sobre a própria lua51.dll (LuaJIT) instalada com o Path of Building (PoE2).
    Mantém o estado Lua aquecido na memória para comparações instantâneas (~50-150ms)
    sem nunca tocar na memória do Path of Exile 2.
    """

    def __init__(self, pob_dir=None, builds_dir=None):
        self.pob_dir = pob_dir or find_pob2_install_dir()
        self.builds_dir = builds_dir or find_pob2_builds_dir()
        self._dll = None
        self._L = None
        self._dll_dir_handle = None
        self._preloaded_dlls = []
        self._cfunc_refs = []  # Mantém referências vivas dos callbacks C para o GC não coletar
        self._loaded_build_path = ""
        self._loaded_build_mtime = 0.0
        self._loaded_build_name = ""
        self._loaded_build_info = None

    @property
    def is_initialized(self):
        return self._L is not None

    @property
    def loaded_build_info(self):
        return self._loaded_build_info

    def _setup_dll_signatures(self, dll):
        c_void_p = ctypes.c_void_p
        c_int = ctypes.c_int
        c_size_t = ctypes.c_size_t
        c_char_p = ctypes.c_char_p

        dll.luaL_newstate.argtypes = []
        dll.luaL_newstate.restype = c_void_p

        dll.lua_close.argtypes = [c_void_p]
        dll.lua_close.restype = None

        dll.luaL_openlibs.argtypes = [c_void_p]
        dll.luaL_openlibs.restype = None

        dll.luaL_loadfile.argtypes = [c_void_p, c_char_p]
        dll.luaL_loadfile.restype = c_int

        dll.luaL_loadbuffer.argtypes = [c_void_p, c_char_p, c_size_t, c_char_p]
        dll.luaL_loadbuffer.restype = c_int

        dll.lua_pcall.argtypes = [c_void_p, c_int, c_int, c_int]
        dll.lua_pcall.restype = c_int

        dll.lua_getfield.argtypes = [c_void_p, c_int, c_char_p]
        dll.lua_getfield.restype = None

        dll.lua_setfield.argtypes = [c_void_p, c_int, c_char_p]
        dll.lua_setfield.restype = None

        dll.lua_pushlstring.argtypes = [c_void_p, c_char_p, c_size_t]
        dll.lua_pushlstring.restype = None

        dll.lua_pushnil.argtypes = [c_void_p]
        dll.lua_pushnil.restype = None

        dll.lua_tolstring.argtypes = [c_void_p, c_int, ctypes.POINTER(c_size_t)]
        dll.lua_tolstring.restype = ctypes.POINTER(ctypes.c_char)

        dll.lua_settop.argtypes = [c_void_p, c_int]
        dll.lua_settop.restype = None

        dll.lua_gettop.argtypes = [c_void_p]
        dll.lua_gettop.restype = c_int

        self._lua_cfunction_t = ctypes.CFUNCTYPE(c_int, c_void_p)
        dll.lua_pushcclosure.argtypes = [c_void_p, self._lua_cfunction_t, c_int]
        dll.lua_pushcclosure.restype = None

    def _read_lua_bytes(self, L, idx):
        length = ctypes.c_size_t(0)
        ptr = self._dll.lua_tolstring(L, idx, ctypes.byref(length))
        if not ptr:
            return b""
        return ctypes.string_at(ptr, length.value)

    def _pop(self, n=1):
        self._dll.lua_settop(self._L, -n - 1)

    def _register_zlib_callbacks(self):
        """Registra Deflate e Inflate nativos (via Python zlib) no ambiente Lua do PoB2."""
        def _lua_deflate(L):
            raw = self._read_lua_bytes(L, 1)
            try:
                comp = zlib.compress(raw)
                self._dll.lua_pushlstring(L, comp, len(comp))
            except Exception:
                self._dll.lua_pushnil(L)
            return 1

        def _lua_inflate(L):
            raw = self._read_lua_bytes(L, 1)
            try:
                decomp = zlib.decompress(raw)
                self._dll.lua_pushlstring(L, decomp, len(decomp))
            except Exception:
                self._dll.lua_pushnil(L)
            return 1

        cb_deflate = self._lua_cfunction_t(_lua_deflate)
        cb_inflate = self._lua_cfunction_t(_lua_inflate)
        self._cfunc_refs.extend([cb_deflate, cb_inflate])

        self._dll.lua_pushcclosure(self._L, cb_deflate, 0)
        self._dll.lua_setfield(self._L, LUA_GLOBALSINDEX, b"Deflate")

        self._dll.lua_pushcclosure(self._L, cb_inflate, 0)
        self._dll.lua_setfield(self._L, LUA_GLOBALSINDEX, b"Inflate")

    def _set_global_str(self, name, value):
        bval = value.encode("utf-8")
        self._dll.lua_pushlstring(self._L, bval, len(bval))
        self._dll.lua_setfield(self._L, LUA_GLOBALSINDEX, name.encode("utf-8"))

    def initialize(self):
        """Inicializa o estado LuaJIT e carrega o motor do Path of Building (PoE2)."""
        if self._L is not None:
            return

        if not self.pob_dir or not os.path.isdir(self.pob_dir):
            raise FileNotFoundError(
                "Pasta do Path of Building Community (PoE2) não encontrada. "
                "Selecione a pasta onde está o Path of Building-PoE2.exe."
            )

        dll_path = os.path.join(self.pob_dir, "lua51.dll")
        if not os.path.isfile(dll_path):
            raise FileNotFoundError(f"lua51.dll não encontrada em: {self.pob_dir}")

        bridge_path = _resolve_bridge_lua_path()
        if not os.path.isfile(bridge_path):
            raise FileNotFoundError(f"Bridge Lua não encontrado em: {bridge_path}")

        prev_cwd = os.getcwd()
        try:
            # Em builds PyInstaller (--onefile), SetDllDirectoryW(_MEIPASS) remove o CWD da busca
            # padrão de LoadLibraryA usado pelo LuaJIT (require "lcurl.safe" / "lua-utf8").
            # Colocar pob_dir no início do PATH e pré-carregar as DLLs nativas garante resolução 100%.
            cur_path = os.environ.get("PATH", "")
            norm_pob = os.path.normcase(os.path.abspath(self.pob_dir))
            path_entries = [os.path.normcase(os.path.abspath(p)) for p in cur_path.split(os.pathsep) if p]
            if norm_pob not in path_entries:
                os.environ["PATH"] = self.pob_dir + os.pathsep + cur_path

            if hasattr(os, "add_dll_directory"):
                self._dll_dir_handle = os.add_dll_directory(self.pob_dir)
            os.chdir(self.pob_dir)

            # Pré-carrega dependências nativas do PoB2 pelo caminho absoluto
            for dep_dll in ("z.dll", "zlib1.dll", "zstd.dll", "libcurl.dll", "lua-utf8.dll", "lcurl.dll"):
                dep_path = os.path.join(self.pob_dir, dep_dll)
                if os.path.isfile(dep_path):
                    try:
                        self._preloaded_dlls.append(ctypes.CDLL(dep_path))
                    except Exception:
                        pass

            self._dll = ctypes.CDLL(dll_path)
            self._setup_dll_signatures(self._dll)

            self._L = self._dll.luaL_newstate()
            if not self._L:
                raise RuntimeError("Falha ao criar estado LuaJIT.")
            self._dll.luaL_openlibs(self._L)
            self._register_zlib_callbacks()

            # Define caminhos de busca Lua/C para a instalação local do PoB2
            pob_lua_dir = self.pob_dir.replace("\\", "/")
            user_root = os.path.dirname(self.builds_dir) if self.builds_dir else self.pob_dir
            user_parent = os.path.dirname(user_root) if user_root else self.pob_dir

            self._set_global_str("_POB_DIR", pob_lua_dir)
            self._set_global_str("_POB_USER_DIR", user_parent.replace("\\", "/"))

            path_setup = (
                f'package.path = "{pob_lua_dir}/lua/?.lua;{pob_lua_dir}/lua/?/init.lua;{pob_lua_dir}/?.lua;" .. package.path\n'
                f'package.cpath = "{pob_lua_dir}/?.dll;" .. package.cpath\n'
            ).encode("utf-8")
            rc = self._dll.luaL_loadbuffer(self._L, path_setup, len(path_setup), b"path_setup")
            if rc != 0 or self._dll.lua_pcall(self._L, 0, 0, 0) != 0:
                err = self._read_lua_bytes(self._L, -1).decode("utf-8", errors="replace")
                self.close()
                raise RuntimeError(f"Erro configurando package.path do PoB2: {err}")

            # Carrega e executa pob_headless_bridge.lua
            with open(bridge_path, "rb") as f:
                bridge_code = f.read()
            rc = self._dll.luaL_loadbuffer(self._L, bridge_code, len(bridge_code), b"pob_headless_bridge.lua")
            if rc != 0:
                err = self._read_lua_bytes(self._L, -1).decode("utf-8", errors="replace")
                self.close()
                raise RuntimeError(f"Erro de sintaxe no bridge Lua: {err}")

            rc = self._dll.lua_pcall(self._L, 0, 0, 0)
            if rc != 0:
                err = self._read_lua_bytes(self._L, -1).decode("utf-8", errors="replace")
                self.close()
                raise RuntimeError(f"Erro inicializando motor PoB2: {err}")
        finally:
            os.chdir(prev_cwd)

    def _call_lua_json(self, func_name, *str_args):
        if self._L is None:
            self.initialize()

        prev_cwd = os.getcwd()
        try:
            os.chdir(self.pob_dir)
            self._dll.lua_getfield(self._L, LUA_GLOBALSINDEX, func_name.encode("utf-8"))
            for arg in str_args:
                b = (arg or "").encode("utf-8")
                self._dll.lua_pushlstring(self._L, b, len(b))

            rc = self._dll.lua_pcall(self._L, len(str_args), 1, 0)
            out_bytes = self._read_lua_bytes(self._L, -1)
            self._pop(1)

            if rc != 0:
                err_msg = out_bytes.decode("utf-8", errors="replace")
                return {"ok": False, "error": f"Erro Lua em {func_name}: {err_msg}"}

            try:
                return json.loads(out_bytes.decode("utf-8", errors="replace"))
            except Exception as e:
                return {"ok": False, "error": f"Resposta JSON inválida do PoB2: {e}"}
        finally:
            os.chdir(prev_cwd)

    def load_build_xml(self, xml_text, build_name="Build"):
        """Carrega uma build diretamente de uma string XML no motor PoB2."""
        res = self._call_lua_json("pob_load_build_xml", xml_text, build_name)
        if res.get("ok"):
            self._loaded_build_name = build_name
            self._loaded_build_info = res
        return res

    def load_build_file(self, xml_path):
        """Carrega um arquivo .xml salvo do PoB2 e monitora mtime para auto-reload."""
        if not xml_path or not os.path.isfile(xml_path):
            return {"ok": False, "error": f"Arquivo de build não encontrado: {xml_path}"}
        with open(xml_path, "r", encoding="utf-8", errors="replace") as f:
            xml_text = f.read()
        build_name = os.path.splitext(os.path.basename(xml_path))[0]
        res = self.load_build_xml(xml_text, build_name=build_name)
        if res.get("ok"):
            self._loaded_build_path = xml_path
            try:
                self._loaded_build_mtime = os.path.getmtime(xml_path)
            except OSError:
                self._loaded_build_mtime = 0.0
        return res

    def load_build_code(self, code_or_url, build_name="Imported Build"):
        """Decodifica um código PoB ou link pobb.in e carrega a build."""
        try:
            xml_text = decode_pob_share_code(code_or_url)
        except Exception as e:
            return {"ok": False, "error": f"Falha ao decodificar código/link PoB: {e}"}
        self._loaded_build_path = ""
        self._loaded_build_mtime = 0.0
        return self.load_build_xml(xml_text, build_name=build_name)

    def is_loaded_build_modified(self):
        """Verifica se o arquivo .xml carregado foi salvo/modificado no PoB2 desde o último load."""
        if not self._loaded_build_path or not os.path.isfile(self._loaded_build_path):
            return False
        try:
            current_mtime = os.path.getmtime(self._loaded_build_path)
        except OSError:
            return False
        return current_mtime > self._loaded_build_mtime

    def reload_if_modified(self):
        """Recarrega automaticamente o .xml se o usuário salvou alterações no PoB2."""
        if not self.is_loaded_build_modified():
            return None
        res = self.load_build_file(self._loaded_build_path)
        return res if res.get("ok") else None

    def compare_item(self, raw_item_text):
        """
        Compara o texto de um item (copiado do PoE2 com Ctrl+C) contra a build carregada.
        Retorna Full DPS%, EHP%, Life/ES e todas as linhas coloridas idênticas ao PoB2.
        """
        if not raw_item_text or not raw_item_text.strip():
            return {"ok": False, "error": "Área de transferência vazia."}
        self.reload_if_modified()
        return self._call_lua_json("pob_compare_item", raw_item_text)

    def set_weapon_set(self, target_set="restore"):
        """Alterna temporariamente o Weapon Set ativo (1 ou 2) ou restaura ('restore') no motor headless."""
        if self._L is None:
            return {"ok": False, "error": "Motor PoB2 não inicializado."}
        return self._call_lua_json("pob_set_weapon_set", str(target_set))

    def close(self):
        if self._L is not None and self._dll is not None:
            try:
                self._dll.lua_close(self._L)
            except Exception:
                pass
        self._L = None
        if self._dll_dir_handle is not None:
            try:
                self._dll_dir_handle.close()
            except Exception:
                pass
            self._dll_dir_handle = None
        self._cfunc_refs.clear()
