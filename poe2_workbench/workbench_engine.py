"""
PoE2 Nexus Workbench — Thread-Safe Python Wrapper over PoB2 Headless LuaJIT.

Manages a dedicated LuaJIT state executing `poe2_workbench/workbench_bridge.lua`
against the user's local or managed PoB2 Community (MIT) calculation runtime.
Supports automatic XML `mtime` reload, cached Trade Impact computation, and
atomic build saving (`tmp -> os.replace`).
"""

from __future__ import annotations

import ctypes
import json
import os
from pathlib import Path
import sys
import threading
import zlib
from typing import Any, Dict, Optional

try:
    from poe2_workbench import engine_manager
except ImportError:
    import engine_manager  # type: ignore

LUA_GLOBALSINDEX = -10002


def _resolve_bridge_lua_path() -> Path:
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass) / "poe2_workbench" / "workbench_bridge.lua"
    return Path(__file__).resolve().parent / "workbench_bridge.lua"


BRIDGE_LUA_PATH = _resolve_bridge_lua_path()


class WorkbenchEngine:
    """Thread-safe local PoB2 LuaJIT calculation engine for Nexus Character Workbench."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._dll: Any = None
        self._L: Any = None
        self._dll_dir_handle: Any = None
        self._cfunc_refs: list[Any] = []
        self._engine_dir: str = ""
        self._loaded_path: str = ""
        self._loaded_mtime: float = 0.0
        self._loaded_name: str = ""
        self._revision: int = 0
        self._dirty: bool = False
        self._node_power_cache: Optional[tuple[str, int, Dict[str, Any]]] = None

    @property
    def loaded_path(self) -> str:
        with self._lock:
            return self._loaded_path

    @property
    def is_dirty(self) -> bool:
        with self._lock:
            return self._dirty

    def _setup_dll_signatures(self, dll: Any) -> None:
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
        self._lua_cfunction_t = ctypes.CFUNCTYPE(c_int, c_void_p)
        dll.lua_pushcclosure.argtypes = [c_void_p, self._lua_cfunction_t, c_int]
        dll.lua_pushcclosure.restype = None

    def _read_lua_bytes(self, L: Any, idx: int) -> bytes:
        length = ctypes.c_size_t(0)
        ptr = self._dll.lua_tolstring(L, idx, ctypes.byref(length))
        if not ptr:
            return b""
        return ctypes.string_at(ptr, length.value)

    def _register_zlib(self) -> None:
        def _lua_deflate(L: Any) -> int:
            raw = self._read_lua_bytes(L, 1)
            try:
                comp = zlib.compress(raw)
                self._dll.lua_pushlstring(L, comp, len(comp))
            except Exception:
                self._dll.lua_pushnil(L)
            return 1

        def _lua_inflate(L: Any) -> int:
            raw = self._read_lua_bytes(L, 1)
            try:
                decomp = zlib.decompress(raw)
                self._dll.lua_pushlstring(L, decomp, len(decomp))
            except Exception:
                self._dll.lua_pushnil(L)
            return 1

        cb_def = self._lua_cfunction_t(_lua_deflate)
        cb_inf = self._lua_cfunction_t(_lua_inflate)
        self._cfunc_refs.extend([cb_def, cb_inf])

        self._dll.lua_pushcclosure(self._L, cb_def, 0)
        self._dll.lua_setfield(self._L, LUA_GLOBALSINDEX, b"Deflate")
        self._dll.lua_pushcclosure(self._L, cb_inf, 0)
        self._dll.lua_setfield(self._L, LUA_GLOBALSINDEX, b"Inflate")

    def ensure_initialized(self) -> None:
        with self._lock:
            if self._L is not None:
                return
            eng_dir, _ = engine_manager.resolve_engine_dir()
            if not eng_dir:
                raise RuntimeError(
                    "Motor de cálculo não instalado. Clique em 'Baixar Motor de Cálculo' no topo."
                )
            self._engine_dir = eng_dir
            lua_dll = Path(eng_dir) / "lua51.dll"
            if not lua_dll.is_file():
                lua_dll = Path(eng_dir) / "runtime" / "lua51.dll"
            if not lua_dll.is_file():
                raise RuntimeError(f"lua51.dll não encontrado em {eng_dir}")

            if hasattr(os, "add_dll_directory"):
                self._dll_dir_handle = os.add_dll_directory(str(lua_dll.parent))

            cur_path = os.environ.get("PATH", "")
            norm_eng = os.path.normcase(os.path.abspath(eng_dir))
            if norm_eng not in [os.path.normcase(os.path.abspath(p)) for p in cur_path.split(os.pathsep) if p]:
                os.environ["PATH"] = eng_dir + os.pathsep + cur_path

            self._preloaded_dlls = []
            for dep_dll in ("z.dll", "zlib1.dll", "zstd.dll", "libcurl.dll", "lua-utf8.dll", "lcurl.dll"):
                dep_path = Path(eng_dir) / dep_dll
                if dep_path.is_file():
                    try:
                        self._preloaded_dlls.append(ctypes.CDLL(str(dep_path)))
                    except Exception:
                        pass

            dll = ctypes.CDLL(str(lua_dll))
            self._setup_dll_signatures(dll)
            self._dll = dll

            L = dll.luaL_newstate()
            if not L:
                raise RuntimeError("Falha ao criar estado LuaJIT.")
            self._L = L
            dll.luaL_openlibs(L)
            self._register_zlib()

            pob_lua_dir = eng_dir.replace("\\", "/")
            pob_b = pob_lua_dir.encode("utf-8")
            dll.lua_pushlstring(L, pob_b, len(pob_b))
            dll.lua_setfield(L, LUA_GLOBALSINDEX, b"_POB_DIR")
            user_dir = str(engine_manager.get_nexus_appdata_dir()).replace("\\", "/").encode("utf-8")
            dll.lua_pushlstring(L, user_dir, len(user_dir))
            dll.lua_setfield(L, LUA_GLOBALSINDEX, b"_POB_USER_DIR")

            path_setup = (
                f'package.path = "{pob_lua_dir}/lua/?.lua;{pob_lua_dir}/lua/?/init.lua;{pob_lua_dir}/?.lua;" .. package.path\n'
                f'package.cpath = "{pob_lua_dir}/?.dll;" .. package.cpath\n'
            ).encode("utf-8")
            rc = dll.luaL_loadbuffer(L, path_setup, len(path_setup), b"path_setup")
            if rc != 0 or dll.lua_pcall(L, 0, 0, 0) != 0:
                err = self._read_lua_bytes(L, -1).decode("utf-8", errors="replace")
                self.close()
                raise RuntimeError(f"Erro configurando package.path do PoB2: {err}")

            prev_cwd = os.getcwd()
            try:
                os.chdir(eng_dir)
                bridge_bytes = BRIDGE_LUA_PATH.read_bytes()
                rc = dll.luaL_loadbuffer(L, bridge_bytes, len(bridge_bytes), b"workbench_bridge.lua")
                if rc != 0:
                    err = self._read_lua_bytes(L, -1).decode("utf-8", errors="replace")
                    self.close()
                    raise RuntimeError(f"Erro de sintaxe em workbench_bridge.lua: {err}")
                rc = dll.lua_pcall(L, 0, 0, 0)
                if rc != 0:
                    err = self._read_lua_bytes(L, -1).decode("utf-8", errors="replace")
                    self.close()
                    raise RuntimeError(f"Erro inicializando motor PoB2: {err}")
            finally:
                os.chdir(prev_cwd)

    def _call_lua(self, fn_name: str, *args: str) -> Dict[str, Any]:
        with self._lock:
            self.ensure_initialized()
            prev_cwd = os.getcwd()
            try:
                os.chdir(self._engine_dir)
                self._dll.lua_getfield(self._L, LUA_GLOBALSINDEX, fn_name.encode("utf-8"))
                for arg in args:
                    b = str(arg if arg is not None else "").encode("utf-8")
                    self._dll.lua_pushlstring(self._L, b, len(b))
                rc = self._dll.lua_pcall(self._L, len(args), 1, 0)
                raw = self._read_lua_bytes(self._L, -1)
                self._dll.lua_settop(self._L, -2)
                if rc != 0:
                    return {"ok": False, "error": f"Lua error in {fn_name}: {raw.decode('utf-8', errors='replace')}"}
                return json.loads(raw.decode("utf-8", errors="replace"))
            finally:
                os.chdir(prev_cwd)

    def _attach_meta(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        if isinstance(payload, dict) and payload.get("ok"):
            payload["meta"] = {
                "build_path": self._loaded_path,
                "build_name": self._loaded_name,
                "dirty": self._dirty,
                "revision": self._revision,
                "credit": engine_manager.ENGINE_CREDIT,
            }
        return payload

    def load_build_file(self, xml_path: str) -> Dict[str, Any]:
        with self._lock:
            p = Path(xml_path)
            if not p.is_file():
                return {"ok": False, "error": f"Arquivo XML não encontrado: {xml_path}"}
            xml_text = p.read_text(encoding="utf-8", errors="replace")
            res = self._call_lua("wb_load_build_xml", xml_text, p.stem)
            if res.get("ok"):
                self._loaded_path = str(p.resolve())
                self._loaded_name = p.stem
                self._loaded_mtime = float(p.stat().st_mtime)
                self._dirty = False
                self._revision += 1
                self._node_power_cache = None
            return self._attach_meta(res)

    def maybe_reload_if_changed_on_disk(self) -> Optional[Dict[str, Any]]:
        with self._lock:
            if not self._loaded_path or self._dirty:
                return None
            p = Path(self._loaded_path)
            if not p.is_file():
                return None
            cur_mtime = float(p.stat().st_mtime)
            if cur_mtime > self._loaded_mtime + 1e-6:
                return self.load_build_file(self._loaded_path)
            return None

    def get_snapshot(self) -> Dict[str, Any]:
        with self._lock:
            reloaded = self.maybe_reload_if_changed_on_disk()
            if reloaded is not None:
                return reloaded
            if not self._loaded_path:
                return {"ok": False, "error": "Nenhuma build carregada ainda.", "no_build": True}
            return self._attach_meta(self._call_lua("wb_get_snapshot"))

    def set_character_level(self, level: int) -> Dict[str, Any]:
        with self._lock:
            lvl = max(1, min(100, int(level)))
            res = self._call_lua("wb_set_level", str(lvl))
            if res.get("ok"):
                self._dirty = True
                self._revision += 1
                self._node_power_cache = None
            return self._attach_meta(res)

    def set_main_skill(self, group_index: int) -> Dict[str, Any]:
        with self._lock:
            res = self._call_lua("wb_set_main_skill", str(int(group_index)))
            if res.get("ok"):
                self._dirty = True
                self._revision += 1
                self._node_power_cache = None
            return self._attach_meta(res)

    def toggle_skill_group(
        self,
        group_index: int,
        enabled: Optional[bool] = None,
        include_full_dps: Optional[bool] = None,
    ) -> Dict[str, Any]:
        with self._lock:
            e_str = "" if enabled is None else ("true" if enabled else "false")
            f_str = "" if include_full_dps is None else ("true" if include_full_dps else "false")
            res = self._call_lua("wb_toggle_skill_group", str(int(group_index)), e_str, f_str)
            if res.get("ok"):
                self._dirty = True
                self._revision += 1
                self._node_power_cache = None
            return self._attach_meta(res)

    def list_gem_catalog(self) -> Dict[str, Any]:
        with self._lock:
            return self._call_lua("wb_list_gem_catalog")

    def add_skill_group(self, label: str = "") -> Dict[str, Any]:
        with self._lock:
            res = self._call_lua("wb_add_skill_group", str(label or ""))
            if res.get("ok"):
                self._dirty = True
                self._revision += 1
                self._node_power_cache = None
            return self._attach_meta(res)

    def remove_skill_group(self, group_index: int) -> Dict[str, Any]:
        with self._lock:
            res = self._call_lua("wb_remove_skill_group", str(int(group_index)))
            if res.get("ok"):
                self._dirty = True
                self._revision += 1
                self._node_power_cache = None
            return self._attach_meta(res)

    def add_gem(
        self,
        group_index: int,
        gem_name: str,
        level: Optional[int] = None,
        quality: int = 0,
    ) -> Dict[str, Any]:
        with self._lock:
            l_str = "" if level is None else str(int(level))
            res = self._call_lua("wb_add_gem", str(int(group_index)), str(gem_name), l_str, str(int(quality or 0)))
            if res.get("ok"):
                self._dirty = True
                self._revision += 1
                self._node_power_cache = None
            return self._attach_meta(res)

    def replace_gem(self, group_index: int, gem_index: int, new_gem_name: str) -> Dict[str, Any]:
        with self._lock:
            res = self._call_lua("wb_replace_gem", str(int(group_index)), str(int(gem_index)), str(new_gem_name))
            if res.get("ok"):
                self._dirty = True
                self._revision += 1
                self._node_power_cache = None
            return self._attach_meta(res)

    def remove_gem(self, group_index: int, gem_index: int) -> Dict[str, Any]:
        with self._lock:
            res = self._call_lua("wb_remove_gem", str(int(group_index)), str(int(gem_index)))
            if res.get("ok"):
                self._dirty = True
                self._revision += 1
                self._node_power_cache = None
            return self._attach_meta(res)

    def update_gem(
        self,
        group_index: int,
        gem_index: int,
        level: Optional[int] = None,
        quality: Optional[int] = None,
        enabled: Optional[bool] = None,
    ) -> Dict[str, Any]:
        with self._lock:
            l_str = "" if level is None else str(int(level))
            q_str = "" if quality is None else str(int(quality))
            e_str = "" if enabled is None else ("true" if enabled else "false")
            res = self._call_lua("wb_update_gem", str(int(group_index)), str(int(gem_index)), l_str, q_str, e_str)
            if res.get("ok"):
                self._dirty = True
                self._revision += 1
                self._node_power_cache = None
            return self._attach_meta(res)

    def set_config(self, key: str, value: Any) -> Dict[str, Any]:
        with self._lock:
            if isinstance(value, bool):
                vtype, vstr = "bool", ("true" if value else "false")
            elif isinstance(value, (int, float)):
                vtype, vstr = "number", str(value)
            else:
                vtype, vstr = "string", str(value or "")
            res = self._call_lua("wb_set_config", str(key), vtype, vstr)
            if res.get("ok"):
                self._dirty = True
                self._revision += 1
                self._node_power_cache = None
            return self._attach_meta(res)

    def preview_item(self, slot_name: str, raw_item_text: str) -> Dict[str, Any]:
        with self._lock:
            return self._call_lua("wb_preview_item", str(slot_name), str(raw_item_text))

    def equip_item(self, slot_name: str, raw_item_text: str) -> Dict[str, Any]:
        with self._lock:
            res = self._call_lua("wb_equip_item", str(slot_name), str(raw_item_text))
            if res.get("ok"):
                self._dirty = True
                self._revision += 1
                self._node_power_cache = None
            return self._attach_meta(res)

    def unequip_slot(self, slot_name: str) -> Dict[str, Any]:
        with self._lock:
            res = self._call_lua("wb_unequip_slot", str(slot_name))
            if res.get("ok"):
                self._dirty = True
                self._revision += 1
                self._node_power_cache = None
            return self._attach_meta(res)

    def toggle_passive_node(self, node_id: int) -> Dict[str, Any]:
        with self._lock:
            res = self._call_lua("wb_toggle_node", str(int(node_id)))
            if res.get("ok"):
                self._dirty = True
                self._revision += 1
                self._node_power_cache = None
            return self._attach_meta(res)

    def compute_node_power(self, max_nodes: int = 55) -> Dict[str, Any]:
        with self._lock:
            if not self._loaded_path:
                return {"ok": False, "error": "Nenhuma build carregada."}
            if (
                self._node_power_cache is not None
                and self._node_power_cache[0] == self._loaded_path
                and self._node_power_cache[1] == self._revision
            ):
                return self._node_power_cache[2]
            res = self._call_lua("wb_compute_node_power", str(int(max_nodes)))
            if res.get("ok"):
                self._node_power_cache = (self._loaded_path, self._revision, res)
            return res

    def export_xml_text(self) -> Optional[str]:
        with self._lock:
            if not self._loaded_path:
                return None
            exp = self._call_lua("wb_export_xml")
            if exp.get("ok") and exp.get("xml"):
                return str(exp["xml"])
            return None

    def save_current_build(self) -> Dict[str, Any]:
        with self._lock:
            if not self._loaded_path:
                return {"ok": False, "error": "Nenhuma build carregada para salvar."}
            exp = self._call_lua("wb_export_xml")
            if not exp.get("ok") or not exp.get("xml"):
                return {"ok": False, "error": exp.get("error") or "Falha ao exportar XML."}
            target = Path(self._loaded_path)
            tmp = target.with_suffix(".xml.tmp")
            tmp.write_text(str(exp["xml"]), encoding="utf-8")
            os.replace(tmp, target)
            self._loaded_mtime = float(target.stat().st_mtime)
            self._dirty = False
            return {
                "ok": True,
                "path": str(target),
                "build_name": self._loaded_name,
                "dirty": False,
            }

    def close(self) -> None:
        with self._lock:
            if self._L is not None and self._dll is not None:
                try:
                    self._dll.lua_close(self._L)
                except Exception:
                    pass
            self._L = None
            self._cfunc_refs.clear()
            if self._dll_dir_handle is not None:
                try:
                    self._dll_dir_handle.close()
                except Exception:
                    pass
                self._dll_dir_handle = None
