import ctypes
from ctypes import wintypes
import json
import math
import os
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog
import customtkinter as ctk
import keyboard

try:
    from app_paths import auto_fit_window, get_app_data_dir
    from pob_clipboard import (
        copy_hovered_poe_item,
        get_clipboard_text,
        looks_like_poe_item,
    )
    from pob_engine import (
        PoB2HeadlessEngine,
        find_pob2_builds_dir,
        find_pob2_install_dir,
        is_valid_pob2_dir,
        list_pob2_builds,
        looks_like_pob2_builds_dir,
        parse_pob_color_segments,
    )
    from win_hotkey import (
        get_cursor_pos,
        VK_CONTROL,
        VK_ESCAPE,
        VK_MENU,
        VK_SHIFT,
        Win32HotkeyPoller,
        is_hotkey_pressed_win32,
        is_poe_window_focused,
        is_vk_pressed,
        parse_hotkey_to_vks,
    )
    from screen_price_ocr import (
        get_economy_snapshot,
        lookup_clipboard_economy_item,
        scan_screen_for_economy_prices,
        shutdown_ocr_worker,
    )
    from waystone_analyzer import (
        analyze_waystone,
        is_waystone_item,
        load_pob_build_defensive_profile,
    )
except ImportError:
    from execution.app_paths import auto_fit_window, get_app_data_dir
    from execution.pob_clipboard import (
        copy_hovered_poe_item,
        get_clipboard_text,
        looks_like_poe_item,
    )
    from execution.pob_engine import (
        PoB2HeadlessEngine,
        find_pob2_builds_dir,
        find_pob2_install_dir,
        is_valid_pob2_dir,
        list_pob2_builds,
        looks_like_pob2_builds_dir,
        parse_pob_color_segments,
    )
    from execution.win_hotkey import (
        get_cursor_pos,
        VK_CONTROL,
        VK_ESCAPE,
        VK_MENU,
        VK_SHIFT,
        Win32HotkeyPoller,
        is_hotkey_pressed_win32,
        is_poe_window_focused,
        is_vk_pressed,
        parse_hotkey_to_vks,
    )
    from execution.screen_price_ocr import (
        get_economy_snapshot,
        lookup_clipboard_economy_item,
        scan_screen_for_economy_prices,
        shutdown_ocr_worker,
    )
    from execution.waystone_analyzer import (
        analyze_waystone,
        is_waystone_item,
        load_pob_build_defensive_profile,
    )


CONFIG_FILENAME = "pob_comparator_config.json"
DEFAULT_HOTKEY = "."
COMPARE_WATCHDOG_SECONDS = 10.0
RELOAD_WATCHDOG_SECONDS = 15.0
CAPTURE_HOOK_TIMEOUT_MS = 15000

MODIFIER_KEYS = {
    "alt", "left alt", "right alt", "alt gr",
    "ctrl", "left ctrl", "right ctrl",
    "shift", "left shift", "right shift",
    "windows", "left windows", "right windows",
}

FORBIDDEN_HOTKEYS = {"ctrl+c", "esc", "escape"}


def normalize_hotkey(raw_hotkey):
    """Normaliza uma combinação de atalho para o formato canônico do módulo keyboard (ex: 'alt+s')."""
    if not raw_hotkey:
        return DEFAULT_HOTKEY
    parts = [p.strip().lower() for p in str(raw_hotkey).split("+") if p.strip()]
    if not parts:
        return DEFAULT_HOTKEY
    mods = []
    key = ""
    for p in parts:
        if p in ("ctrl", "control", "left ctrl", "right ctrl"):
            if "ctrl" not in mods:
                mods.append("ctrl")
        elif p in ("alt", "left alt", "right alt", "alt gr"):
            if "alt" not in mods:
                mods.append("alt")
        elif p in ("shift", "left shift", "right shift"):
            if "shift" not in mods:
                mods.append("shift")
        else:
            key = p
    if not key:
        return DEFAULT_HOTKEY
    ordered_mods = [m for m in ("ctrl", "alt", "shift") if m in mods]
    return "+".join(ordered_mods + [key])


def format_hotkey_display(hotkey_str):
    """Formata o atalho para exibição legível na interface (ex: 'alt+s' -> 'Alt + S')."""
    norm = normalize_hotkey(hotkey_str)
    tokens = []
    for part in norm.split("+"):
        if part in ("ctrl", "alt", "shift"):
            tokens.append(part.capitalize())
        elif len(part) == 1:
            tokens.append(part.upper())
        else:
            tokens.append(part.upper() if part.startswith("f") and part[1:].isdigit() else part.capitalize())
    return " + ".join(tokens)

RARITY_COLORS = {
    "UNIQUE": "#af6025",
    "RELIC": "#82ad6a",
    "RARE": "#ffff77",
    "MAGIC": "#8888ff",
    "NORMAL": "#c8c8c8",
}

# Win32 window style flags para overlay que NUNCA rouba foco do PoE2
GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TOPMOST = 0x00000008
WS_EX_NOACTIVATE = 0x08000000
HWND_TOPMOST = -1
SWP_NOSIZE = 0x0001
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040


def make_default_pob2_profile_config():
    """Configuração padrão da integração PoB2 salva dentro de cada perfil do PoE2 Nexus."""
    return {
        "enabled": False,
        "build_path": "",
        "build_code": "",
        "hotkey": DEFAULT_HOTKEY,
        "display_mode": "full",
        "allow_outside_poe": True,
        "auto_hide_seconds": 14,
    }


def ensure_pob2_profile_config(pob_cfg):
    """Garante todos os campos válidos de pob2 dentro de um perfil."""
    defaults = make_default_pob2_profile_config()
    if not isinstance(pob_cfg, dict):
        return defaults
    merged = dict(defaults)
    merged.update(pob_cfg)
    merged["enabled"] = bool(merged.get("enabled", False))
    merged["hotkey"] = normalize_hotkey(merged.get("hotkey", DEFAULT_HOTKEY))
    if merged.get("display_mode") not in ("full", "compact"):
        merged["display_mode"] = "full"
    merged["allow_outside_poe"] = bool(merged.get("allow_outside_poe", True))
    try:
        merged["auto_hide_seconds"] = max(3, int(merged.get("auto_hide_seconds", 14)))
    except Exception:
        merged["auto_hide_seconds"] = 14
    return merged


def _get_config_path():
    return os.path.join(get_app_data_dir(), CONFIG_FILENAME)


def load_comparator_config():
    defaults = {
        "pob_dir": "",
        "builds_dir": "",
        "selected_build_path": "",
        "hotkey": DEFAULT_HOTKEY,
        "display_mode": "full",  # "full" (igual PoB) ou "compact" (Full DPS + EHP)
        "hotkey_enabled": True,
        "allow_outside_poe": True,
        "auto_hide_seconds": 14,
    }
    path = _get_config_path()
    if not os.path.isfile(path):
        return defaults
    try:
        with open(path, "r", encoding="utf-8") as f:
            loaded = json.load(f)
        if isinstance(loaded, dict):
            defaults.update(loaded)
    except Exception:
        pass
    defaults["hotkey"] = normalize_hotkey(defaults.get("hotkey", DEFAULT_HOTKEY))
    return defaults


def save_comparator_config(cfg):
    path = _get_config_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=4, ensure_ascii=False)
    except Exception:
        pass


def format_signed_number(val):
    v = float(val or 0.0)
    sign = "+" if v > 0 else ""
    av = abs(v)
    if av >= 1_000_000:
        return f"{sign}{v / 1_000_000:.2f}M"
    if av >= 10_000:
        return f"{sign}{v / 1_000:.1f}k"
    if av >= 100:
        return f"{sign}{v:,.0f}"
    if av >= 1:
        return f"{sign}{v:.1f}"
    return f"{sign}{v:.2f}"


def format_signed_pct(val):
    v = float(val or 0.0)
    sign = "+" if v > 0 else ""
    return f"{sign}{v:.1f}%"


def delta_color(val):
    if val > 0.0001:
        return "#33ff77"
    if val < -0.0001:
        return "#ff4d4d"
    return "#94a3b8"


class PoBWorkerThread:
    """
    Executa TODAS as operações do motor LuaJIT PoB2 em uma única thread dedicada
    (garantindo thread-safety do lua_State e mantendo o motor sempre aquecido).
    """

    def __init__(self, pob_dir="", builds_dir=""):
        self.engine = PoB2HeadlessEngine(pob_dir=pob_dir, builds_dir=builds_dir)
        self._queue = queue.Queue()
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def submit(self, task_type, payload=None, callback=None):
        self._queue.put((task_type, payload, callback))

    def shutdown(self):
        self._running = False
        self._queue.put(("shutdown", None, None))
        self._thread.join(timeout=2.0)

    def _loop(self):
        while self._running:
            try:
                task_type, payload, callback = self._queue.get(timeout=0.5)
            except queue.Empty:
                continue

            if task_type == "shutdown":
                self.engine.close()
                break

            try:
                if task_type == "init":
                    self.engine.initialize()
                    result = {"ok": True}
                elif task_type == "reinit":
                    self.engine.close()
                    self.engine.pob_dir = payload.get("pob_dir", "") or find_pob2_install_dir()
                    self.engine.builds_dir = payload.get("builds_dir", "") or find_pob2_builds_dir()
                    self.engine.initialize()
                    result = {"ok": True}
                elif task_type == "load_file":
                    result = self.engine.load_build_file(payload)
                elif task_type == "load_code":
                    result = self.engine.load_build_code(payload.get("code", ""), payload.get("name", "Imported Build"))
                elif task_type == "check_reload":
                    reloaded = self.engine.reload_if_modified()
                    result = {"ok": True, "reloaded": reloaded is not None, "build_info": reloaded}
                elif task_type == "compare":
                    result = self.engine.compare_item(payload)
                else:
                    result = {"ok": False, "error": f"Tarefa desconhecida: {task_type}"}
            except Exception as e:
                result = {"ok": False, "error": str(e)}

            if callback:
                try:
                    callback(result)
                except Exception:
                    pass


class PoBTooltipOverlay(tk.Toplevel):
    """
    Janela flutuante no estilo exato do tooltip do Path of Building 2:
    - Não rouba foco do PoE2 e é 100% click-through (WS_EX_NOACTIVATE + WS_EX_TRANSPARENT + WS_EX_TOOLWINDOW)
    - Aparece ao lado do cursor e desaparece ao afastar o mouse ou apertar ESC
    """

    def __init__(self, master):
        super().__init__(master)
        self.withdraw()
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        try:
            self.attributes("-alpha", 0.96)
        except Exception:
            pass

        self.configure(bg="#af6025")
        self._anchor_pos = None
        self._hide_after_id = None
        self._poll_after_id = None
        self._fit_after_id = None
        self._win_styled = False
        self._last_auto_hide_ms = 14000

        # Container interno escuro (cria borda de 2px na cor da raridade)
        self.inner = tk.Frame(self, bg="#080a0f", padx=12, pady=10)
        self.inner.pack(fill="both", expand=True, padx=2, pady=2)

        # Cabeçalho do item
        self.label_item_title = tk.Label(
            self.inner,
            text="",
            bg="#080a0f",
            fg="#af6025",
            font=("Segoe UI", 12, "bold"),
            justify="center",
        )
        self.label_item_title.pack(fill="x")

        self.label_item_base = tk.Label(
            self.inner,
            text="",
            bg="#080a0f",
            fg="#cbd5e1",
            font=("Segoe UI", 10, "bold"),
            justify="center",
        )
        self.label_item_base.pack(fill="x", pady=(0, 4))

        self.divider_top = tk.Frame(self.inner, bg="#334155", height=1)
        self.divider_top.pack(fill="x", pady=(2, 6))

        # Banner de Mercado / Base de Chance / Bom para Venda (quando houver match no cache da liga)
        self.frame_market = tk.Frame(
            self.inner,
            bg="#1a1228",
            padx=10,
            pady=6,
            highlightthickness=1,
            highlightbackground="#facc15",
        )
        self.label_market_badge = tk.Label(
            self.frame_market,
            text="",
            bg="#1a1228",
            fg="#33ff77",
            font=("Segoe UI", 10, "bold"),
            justify="center",
        )
        self.label_market_badge.pack(fill="x")

        self.label_market_headline = tk.Label(
            self.frame_market,
            text="",
            bg="#1a1228",
            fg="#fef08a",
            font=("Segoe UI", 10, "bold"),
            justify="center",
            wraplength=410,
        )
        self.label_market_headline.pack(fill="x")

        self.label_market_subline = tk.Label(
            self.frame_market,
            text="",
            bg="#1a1228",
            fg="#cbd5e1",
            font=("Segoe UI", 8),
            justify="center",
            wraplength=410,
        )
        self.label_market_subline.pack(fill="x")

        # Faixa de KPIs em destaque (Full DPS % e EHP %)
        self.frame_kpi = tk.Frame(self.inner, bg="#0f172a", padx=10, pady=6)
        self.frame_kpi.pack(fill="x", pady=(0, 6))

        self.kpi_left = tk.Frame(self.frame_kpi, bg="#0f172a")
        self.kpi_left.pack(side="left", expand=True, fill="x", padx=(0, 8))

        self.label_dps_caption = tk.Label(
            self.kpi_left,
            text="FULL DPS",
            bg="#0f172a",
            fg="#94a3b8",
            font=("Segoe UI", 8, "bold"),
        )
        self.label_dps_caption.pack()

        self.label_dps_val = tk.Label(
            self.kpi_left,
            text="+0.0%",
            bg="#0f172a",
            fg="#33ff77",
            font=("Segoe UI", 14, "bold"),
        )
        self.label_dps_val.pack()

        self.label_dps_abs = tk.Label(
            self.kpi_left,
            text="",
            bg="#0f172a",
            fg="#94a3b8",
            font=("Segoe UI", 9),
        )
        self.label_dps_abs.pack()

        tk.Frame(self.frame_kpi, bg="#1e293b", width=1).pack(side="left", fill="y", pady=2)

        self.kpi_right = tk.Frame(self.frame_kpi, bg="#0f172a")
        self.kpi_right.pack(side="left", expand=True, fill="x", padx=(8, 0))

        self.label_ehp_caption = tk.Label(
            self.kpi_right,
            text="EFFECTIVE HIT POOL",
            bg="#0f172a",
            fg="#94a3b8",
            font=("Segoe UI", 8, "bold"),
        )
        self.label_ehp_caption.pack()

        self.label_ehp_val = tk.Label(
            self.kpi_right,
            text="+0.0%",
            bg="#0f172a",
            fg="#33ff77",
            font=("Segoe UI", 14, "bold"),
        )
        self.label_ehp_val.pack()

        self.label_ehp_abs = tk.Label(
            self.kpi_right,
            text="",
            bg="#0f172a",
            fg="#94a3b8",
            font=("Segoe UI", 9),
        )
        self.label_ehp_abs.pack()

        # Aviso de mods não suportados pelo PoB
        self.label_unsupported = tk.Label(
            self.inner,
            text="",
            bg="#080a0f",
            fg="#f87171",
            font=("Segoe UI", 9, "bold"),
            justify="center",
            wraplength=390,
        )

        # Container de estatísticas estilo PoB2 (1 coluna normal OU 2 colunas lado a lado para Armas/Anéis)
        self.frame_stats_container = tk.Frame(self.inner, bg="#080a0f")

        self.text_stats = tk.Text(
            self.frame_stats_container,
            bg="#080a0f",
            fg="#f8fafc",
            bd=0,
            highlightthickness=0,
            font=("Segoe UI", 10),
            width=46,
            height=10,
            wrap="word",
            cursor="arrow",
        )
        self.text_stats.tag_configure("center", justify="center")

        self.stats_col_divider = tk.Frame(self.frame_stats_container, bg="#334155", width=1)

        self.text_stats_right = tk.Text(
            self.frame_stats_container,
            bg="#080a0f",
            fg="#f8fafc",
            bd=0,
            highlightthickness=0,
            font=("Segoe UI", 10),
            width=42,
            height=10,
            wrap="word",
            cursor="arrow",
        )
        self.text_stats_right.tag_configure("center", justify="center")

        self.label_footer = tk.Label(
            self.inner,
            text="PoB2 Comparator • Mova o mouse ou aperte ESC para fechar",
            bg="#080a0f",
            fg="#64748b",
            font=("Segoe UI", 8),
        )
        self.label_footer.pack(fill="x", pady=(6, 0))

    def _apply_noactivate_style(self):
        """Aplica estilos Win32 para garantir que o popup jamais roube foco do PoE2."""
        try:
            user32 = ctypes.windll.user32
            hwnd = user32.GetParent(self.winfo_id()) or self.winfo_id()
            if not hwnd:
                return None

            if ctypes.sizeof(ctypes.c_void_p) == 8:
                get_long = user32.GetWindowLongPtrW
                set_long = user32.SetWindowLongPtrW
                get_long.restype = ctypes.c_ssize_t
                get_long.argtypes = [wintypes.HWND, ctypes.c_int]
                set_long.restype = ctypes.c_ssize_t
                set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
            else:
                get_long = user32.GetWindowLongW
                set_long = user32.SetWindowLongW

            style = get_long(hwnd, GWL_EXSTYLE)
            new_style = style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST | WS_EX_TRANSPARENT
            set_long(hwnd, GWL_EXSTYLE, new_style)
            self._win_styled = True
            return hwnd
        except Exception:
            return None

    def update_market_banner_live(self, market_info):
        """Atualiza o banner de preço ao vivo in-place quando a resposta da Trade2 API chega."""
        self._is_loading_market = bool(market_info and market_info.get("loading_live"))
        if not self.winfo_viewable():
            return
        before_widget = self.frame_kpi if self.frame_kpi.winfo_manager() else self.label_footer
        self._render_market_banner(market_info, before_widget=before_widget)
        self.update_idletasks()
        # Garante que o popup não fique cortado fora da tela caso o banner tenha mudado de altura
        try:
            cur_x = self.winfo_x()
            cur_y = self.winfo_y()
            w = self.winfo_reqwidth()
            h = self.winfo_reqheight()
            scr_w = self.winfo_screenwidth()
            scr_h = self.winfo_screenheight()
            new_x = max(12, min(cur_x, scr_w - w - 12))
            new_y = max(12, min(cur_y, scr_h - h - 36))
            if new_x != cur_x or new_y != cur_y:
                self.geometry(f"+{int(new_x)}+{int(new_y)}")
        except Exception:
            pass
        # Renova o tempo de exibição e re-ancora o cursor após o preço carregar!
        if not self._is_loading_market:
            try:
                self._anchor_pos = get_cursor_pos()
            except Exception:
                pass
            if self._hide_after_id:
                try:
                    self.after_cancel(self._hide_after_id)
                except Exception:
                    pass
            self._hide_after_id = self.after(self._last_auto_hide_ms, self.hide_overlay)

    def _render_market_banner(self, market_info, before_widget=None):
        if not market_info:
            self._is_loading_market = False
            self.frame_market.pack_forget()
            return
        self._is_loading_market = bool(market_info.get("loading_live"))
        kind = market_info.get("kind", "")
        color = market_info.get("color", "#facc15")
        if kind == "chance_base":
            bg = "#241038"
            border = "#c084fc"
        elif market_info.get("good_to_sell"):
            bg = "#0c2418"
            border = color
        else:
            bg = "#131c2e"
            border = "#475569"

        self.frame_market.configure(bg=bg, highlightbackground=border)
        self.label_market_badge.configure(text=market_info.get("badge", ""), bg=bg, fg=color)
        self.label_market_headline.configure(text=market_info.get("headline", ""), bg=bg, fg="#f8fafc")
        self.label_market_subline.configure(text=market_info.get("subline", ""), bg=bg, fg="#cbd5e1")
        target_before = before_widget or self.label_footer
        try:
            self.frame_market.pack(fill="x", pady=(0, 6), before=target_before)
        except Exception:
            self.frame_market.pack(fill="x", pady=(0, 6))

    def show_message(self, title, message, color="#f59e0b", cursor_pos=None, duration_ms=3500):
        self._cancel_timers()
        self.configure(bg=color)
        self.label_item_title.configure(text=title, fg=color)
        self.label_item_base.configure(text="")
        self.frame_market.pack_forget()
        self.frame_kpi.pack_forget()
        self.label_unsupported.pack_forget()

        self.stats_col_divider.pack_forget()
        self.text_stats_right.pack_forget()
        self.text_stats.configure(state="normal", font=("Segoe UI", 10))
        self.text_stats.delete("1.0", "end")
        self.text_stats.tag_configure("msg", foreground="#e2e8f0", justify="center")
        self.text_stats.insert("end", message, ("msg", "center"))
        self.text_stats.configure(height=max(2, message.count("\n") + 2), width=42, state="disabled")
        self.text_stats.pack(side="left", fill="both", expand=True)
        self.frame_stats_container.pack(fill="both", expand=True, pady=(2, 2), before=self.label_footer)
        self._active_stats_widgets = []

        self._present_near_cursor(cursor_pos, auto_hide_ms=duration_ms, hide_on_move=True)

    def show_waystone_analysis(self, analysis, cursor_pos=None, auto_hide_seconds=14):
        """Exibe avaliação instantânea (0ms) de perigo de um Waystone (Mapa do Atlas) no overlay."""
        self._cancel_timers()
        if not analysis:
            return

        v_col = analysis.get("verdict_color", "#38bdf8")
        v_lvl = analysis.get("verdict_level", "SAFE")
        self.configure(bg=v_col)

        name = (analysis.get("name") or "Waystone").upper()
        tier_num = int(analysis.get("waystone_tier") or 0)
        base_parts = []
        if tier_num > 0:
            base_parts.append(f"WAYSTONE TIER {tier_num}")
        elif analysis.get("base_type"):
            base_parts.append(str(analysis["base_type"]).upper())
        if analysis.get("corrupted"):
            base_parts.append("CORRUPTED")
        if analysis.get("revives") is not None:
            rv = int(analysis["revives"])
            base_parts.append(f"{rv} REVIVES" if rv != 1 else "1 REVIVE")

        self.label_item_title.configure(text=name, fg=v_col)
        self.label_item_base.configure(text="  •  ".join(base_parts), fg="#cbd5e1")

        # Banner superior com Veredito + Score + Bônus de Drop
        score = int(analysis.get("danger_score") or 0)
        ext_n = int(analysis.get("extreme_count") or 0)
        high_n = int(analysis.get("high_count") or 0)
        meta_bits = [f"Perigo: {score}/100"]
        if ext_n > 0 or high_n > 0:
            meta_bits.append(f"{ext_n} Extremo(s) · {high_n} Pesado(s)")
        if analysis.get("waystone_drop_pct", 0) > 0:
            meta_bits.append(f"Drop +{analysis['waystone_drop_pct']}%")
        if analysis.get("item_rarity_pct", 0) > 0:
            meta_bits.append(f"Rarity +{analysis['item_rarity_pct']}%")
        if analysis.get("pack_size_pct", 0) > 0:
            meta_bits.append(f"Packs +{analysis['pack_size_pct']}%")

        bg_map = {
            "EXTREME": "#2b0d12",
            "HIGH": "#2b1608",
            "MEDIUM": "#26200b",
            "SAFE": "#0d2618",
            "UNKNOWN": "#0e2236",
        }
        banner_bg = bg_map.get(v_lvl, "#0e2236")
        self.frame_market.configure(bg=banner_bg, highlightbackground=v_col)
        self.label_market_badge.configure(text=analysis.get("verdict", ""), fg=v_col, bg=banner_bg)
        self.label_market_headline.configure(text="  •  ".join(meta_bits), fg="#f8fafc", bg=banner_bg)
        self.label_market_subline.configure(text=analysis.get("advice", ""), fg="#cbd5e1", bg=banner_bg)
        self.frame_market.pack(fill="x", pady=(0, 6), before=self.label_footer)

        self.frame_kpi.pack_forget()
        self.label_unsupported.pack_forget()
        self.stats_col_divider.pack_forget()
        self.text_stats_right.pack_forget()

        self.text_stats.configure(state="normal", font=("Segoe UI", 9))
        self.text_stats.delete("1.0", "end")

        def _ins(txt, color, bold=False):
            tag = f"ws_{color}_{'b' if bold else 'n'}"
            self.text_stats.tag_configure(
                tag,
                foreground=color,
                font=("Segoe UI", 9, "bold") if bold else ("Segoe UI", 9),
                justify="left",
            )
            self.text_stats.insert("end", txt, (tag,))

        combos = analysis.get("combos") or []
        if combos:
            _ins("─── 🔥 COMBOS LETAIS DETECTADOS ───\n", "#ef4444", bold=True)
            for cb in combos:
                _ins(f"{cb}\n", "#fca5a5", bold=True)
            _ins("\n", "#94a3b8")

        build_alerts = analysis.get("build_alerts") or []
        if build_alerts:
            _ins("─── 🩺 ALERTAS PARA SUA BUILD (PoB2) ───\n", "#f59e0b", bold=True)
            for al in build_alerts:
                _ins(f"{al}\n", "#fde68a", bold=True)
            _ins("\n", "#94a3b8")

        mods = analysis.get("mods") or []
        if mods:
            _ins("─── 📋 ANÁLISE DOS MODIFICADORES ───\n", "#38bdf8", bold=True)
            tier_badge = {
                "EXTREME": ("[☠️ EXTREMO] ", "#f87171"),
                "HIGH": ("[🔥 PESADO]  ", "#fb923c"),
                "MEDIUM": ("[⚠️ ATENÇÃO] ", "#facc15"),
                "LOW": ("[🟢 LEVE]    ", "#4ade80"),
            }
            for m in mods:
                b_txt, b_col = tier_badge.get(m.get("tier", "LOW"), ("[•] ", "#cbd5e1"))
                _ins(b_txt, b_col, bold=True)
                _ins(f"{m.get('raw', '')}\n", "#f8fafc", bold=(m.get("tier") in ("EXTREME", "HIGH")))
                if m.get("tier") in ("EXTREME", "HIGH", "MEDIUM") and m.get("reason"):
                    _ins(f"    ↳ {m['reason']}\n", "#94a3b8", bold=False)
        elif not analysis.get("unidentified"):
            _ins("Waystone sem modificadores negativos — mapa 100% tranquilo!\n", "#4ade80", bold=True)

        line_count = max(4, int(self.text_stats.index("end-1c").split(".")[0]))
        self.text_stats.configure(width=62, height=min(28, line_count + 1), state="disabled")
        self.text_stats.pack(side="left", fill="both", expand=True)
        self.frame_stats_container.pack(fill="both", expand=True, pady=(2, 2), before=self.label_footer)
        self._active_stats_widgets = [(self.text_stats, line_count, 9)]

        auto_ms = max(3000, int(auto_hide_seconds * 1000))
        self._present_near_cursor(cursor_pos, auto_hide_ms=auto_ms, hide_on_move=True)

    def show_economy_prices(self, eco_res, cursor_pos=None, auto_hide_seconds=14):
        """Exibe valor de mercado ao vivo (poe.ninja) para Runeshape Combinations / Moedas / Runas / Uncut Gems."""
        self._cancel_timers()
        if not eco_res or not eco_res.get("ok"):
            return

        items = eco_res.get("items") or []
        if not items:
            return

        mode = eco_res.get("mode", "single")
        top_item = items[0]
        border_col = top_item.get("color") or "#38bdf8"
        self.configure(bg=border_col)

        self.label_item_title.configure(text=(eco_res.get("title") or "VALOR DE MERCADO").upper(), fg=border_col)
        self.label_item_base.configure(text=eco_res.get("subtitle") or "", fg="#cbd5e1")

        self.label_unsupported.pack_forget()
        self.stats_col_divider.pack_forget()
        self.text_stats_right.pack_forget()

        if mode == "single":
            self.frame_market.pack_forget()
            qty = int(top_item.get("qty") or 1)
            div_ex = float(eco_res.get("divine_price_ex") or 300.0)
            chaos_ex = float(eco_res.get("chaos_price_ex") or 12.0)

            self.label_dps_caption.configure(text="PREÇO UNITÁRIO (POE.NINJA)")
            self.label_dps_val.configure(text=top_item.get("unit_display", "—"), fg=border_col)
            self.label_dps_abs.configure(text=top_item.get("category_label", ""), fg="#94a3b8")

            if qty > 1:
                self.label_ehp_caption.configure(text=f"TOTAL DO STACK ({qty}x)")
                self.label_ehp_val.configure(text=top_item.get("total_display", "—"), fg="#facc15")
                self.label_ehp_abs.configure(text=f"1 Div ≈ {div_ex:.0f} Ex · 1 Chaos ≈ {chaos_ex:.0f} Ex", fg="#94a3b8")
            else:
                self.label_ehp_caption.configure(text="COTAÇÃO DA LIGA")
                self.label_ehp_val.configure(text=f"1 Div ≈ {div_ex:.0f} Ex", fg="#e2e8f0")
                self.label_ehp_abs.configure(text=f"1 Chaos ≈ {chaos_ex:.1f} Ex", fg="#94a3b8")

            self.frame_kpi.pack(fill="x", pady=(0, 6), before=self.label_footer)
            self.frame_stats_container.pack_forget()
            self._active_stats_widgets = []
        else:
            # Modo Lista (ex: Runeshape Combinations) — destaca a MELHOR escolha no banner + ranking completo!
            self.frame_kpi.pack_forget()
            best_qty = int(top_item.get("qty") or 1)
            best_lbl = f"{best_qty}x {top_item['name']}"
            self.frame_market.configure(bg="#0d2618", highlightbackground=border_col)
            self.label_market_badge.configure(text="★ MELHOR ESCOLHA DE VALOR", fg="#34d399", bg="#0d2618")
            self.label_market_headline.configure(
                text=f"{best_lbl}  →  {top_item.get('total_display', '—')}",
                fg="#fef08a",
                bg="#0d2618",
            )
            self.label_market_subline.configure(
                text=f"{len(items)} recompensas identificadas na tela (ordenadas da mais cara para a mais barata)",
                fg="#cbd5e1",
                bg="#0d2618",
            )
            self.frame_market.pack(fill="x", pady=(0, 6), before=self.label_footer)

            self.text_stats.configure(state="normal", font=("Consolas", 9))
            self.text_stats.delete("1.0", "end")

            def _ins(txt, color, bold=False):
                tag = f"eco_{color}_{'b' if bold else 'n'}"
                self.text_stats.tag_configure(
                    tag,
                    foreground=color,
                    font=("Consolas", 9, "bold") if bold else ("Consolas", 9),
                    justify="left",
                )
                self.text_stats.insert("end", txt, (tag,))

            for idx, it in enumerate(items, start=1):
                q = int(it.get("qty") or 1)
                nm = f"{q}x {it['name']}"
                if len(nm) > 36:
                    nm = nm[:35] + "…"
                price_txt = it.get("total_display") or "—"
                cursor_tag = " ◀" if it.get("under_cursor") else ""
                rank_prefix = "★ " if idx == 1 else f"#{idx} "
                col = it.get("color") or "#e2e8f0"
                _ins(rank_prefix, "#facc15" if idx == 1 else "#64748b", bold=(idx == 1))
                _ins(f"{nm:<37s}", "#f8fafc" if (idx == 1 or it.get("under_cursor")) else "#cbd5e1", bold=(idx == 1 or bool(it.get("under_cursor"))))
                _ins(f" {price_txt}", col, bold=True)
                if cursor_tag:
                    _ins(cursor_tag, "#38bdf8", bold=True)
                if idx < len(items):
                    _ins("\n", "#94a3b8")

            line_count = len(items)
            self.text_stats.configure(width=62, height=min(14, max(3, line_count)), state="disabled")
            self.text_stats.pack(side="left", fill="both", expand=True)
            self.frame_stats_container.pack(fill="both", expand=True, pady=(2, 2), before=self.label_footer)
            self._active_stats_widgets = [(self.text_stats, line_count, 9)]

        auto_ms = max(3500, int(auto_hide_seconds * 1000))
        self._present_near_cursor(cursor_pos, auto_hide_ms=auto_ms, hide_on_move=True)

    def show_comparison(self, result, display_mode="full", cursor_pos=None, auto_hide_seconds=14):
        self._cancel_timers()

        if not result.get("ok"):
            self.show_message(
                "PoB2 Item Comparator",
                result.get("error", "Não foi possível comparar este item no PoB2."),
                color="#ef4444",
                cursor_pos=cursor_pos,
                duration_ms=3500,
            )
            return

        item = result.get("item", {})
        slots = result.get("slots", [])
        rarity = (item.get("rarity") or "NORMAL").upper()
        border_col = RARITY_COLORS.get(rarity, "#c8c8c8")
        self.configure(bg=border_col)
        self.frame_market.pack_forget()

        title = item.get("title") or item.get("name") or "Item"
        base_name = item.get("base_name") or ""
        if title.strip().lower() == base_name.strip().lower():
            base_name = item.get("type") or ""

        self.label_item_title.configure(text=title.upper(), fg=border_col)
        self.label_item_base.configure(text=base_name.upper() if base_name else "", fg="#cbd5e1")

        # KPI principal (melhor slot)
        primary_slot = slots[0] if slots else None
        is_dual = len(slots) >= 2
        if primary_slot:
            dps_label = (primary_slot.get("primary_dps_label") or "FULL DPS").upper()
            if is_dual and primary_slot.get("slot_label"):
                dps_label = f"{dps_label} ({primary_slot.get('slot_label').upper()})"
            dps_d = primary_slot.get("primary_dps", {})
            ehp_d = primary_slot.get("ehp", {})

            self.label_dps_caption.configure(text=dps_label)
            self.label_dps_val.configure(
                text=format_signed_pct(dps_d.get("pct", 0.0)),
                fg=delta_color(dps_d.get("diff", 0.0)),
            )
            self.label_dps_abs.configure(
                text=f"{format_signed_number(dps_d.get('diff', 0.0))} DPS",
                fg=delta_color(dps_d.get("diff", 0.0)),
            )

            self.label_ehp_val.configure(
                text=format_signed_pct(ehp_d.get("pct", 0.0)),
                fg=delta_color(ehp_d.get("diff", 0.0)),
            )
            self.label_ehp_abs.configure(
                text=f"{format_signed_number(ehp_d.get('diff', 0.0))} EHP",
                fg=delta_color(ehp_d.get("diff", 0.0)),
            )
            self.frame_kpi.pack(fill="x", pady=(0, 6), before=self.label_footer)
        else:
            self.frame_kpi.pack_forget()

        # Mods não suportados pelo PoB2
        unsupported = item.get("unsupported_mods") or []
        if unsupported:
            warn_lines = [f"⚠ {m} (Not supported in PoB yet)" for m in unsupported[:3]]
            self.label_unsupported.configure(text="\n".join(warn_lines))
            self.label_unsupported.pack(fill="x", pady=(0, 6), before=self.label_footer)
        else:
            self.label_unsupported.pack_forget()

        # Renderização das linhas detalhadas:
        # - 1 slot: coluna única centralizada
        # - 2 slots (Armas Dual-Wield / Ring 1 & Ring 2): 2 colunas lado a lado para nunca cortar o final!
        self.text_stats.pack_forget()
        self.stats_col_divider.pack_forget()
        self.text_stats_right.pack_forget()

        slots_to_show = slots[:2]
        self._active_stats_widgets = []
        if not slots_to_show:
            self.frame_stats_container.pack_forget()
        elif len(slots_to_show) == 1:
            lines_l, max_c_l = self._populate_slot_widget(self.text_stats, slots_to_show[0], display_mode)
            font_sz = 9 if lines_l > 22 else 10
            col_w = max(42, min(max_c_l + 3, 58))
            self.text_stats.configure(font=("Segoe UI", font_sz), width=col_w, height=max(2, lines_l), state="disabled")
            self.text_stats.pack(side="left", fill="both", expand=True)
            self.frame_stats_container.pack(fill="both", expand=True, pady=(2, 2), before=self.label_footer)
            self._active_stats_widgets = [(self.text_stats, lines_l, font_sz)]
        else:
            lines_l, max_c_l = self._populate_slot_widget(self.text_stats, slots_to_show[0], display_mode)
            lines_r, max_c_r = self._populate_slot_widget(self.text_stats_right, slots_to_show[1], display_mode)
            font_sz = 9
            col_w_l = max(36, min(max_c_l + 3, 46))
            col_w_r = max(36, min(max_c_r + 3, 46))
            init_h = max(2, lines_l, lines_r)
            self.text_stats.configure(font=("Segoe UI", font_sz), width=col_w_l, height=init_h, state="disabled")
            self.text_stats_right.configure(font=("Segoe UI", font_sz), width=col_w_r, height=init_h, state="disabled")
            self.text_stats.pack(side="left", fill="both", expand=True, padx=(0, 8))
            self.stats_col_divider.pack(side="left", fill="y", pady=4)
            self.text_stats_right.pack(side="left", fill="both", expand=True, padx=(8, 0))
            self.frame_stats_container.pack(fill="both", expand=True, pady=(2, 2), before=self.label_footer)
            self._active_stats_widgets = [(self.text_stats, lines_l, font_sz), (self.text_stats_right, lines_r, font_sz)]

        self._present_near_cursor(
            cursor_pos,
            auto_hide_ms=max(3000, int(auto_hide_seconds) * 1000),
            hide_on_move=True,
        )

    @staticmethod
    def _measure_display_lines(text_widget, fallback=2):
        """Usa tk.Text.count('1.0', 'end', 'displaylines') quando o widget já tem largura mapeada."""
        try:
            if text_widget.winfo_width() > 80:
                res = text_widget.count("1.0", "end", "displaylines")
                if isinstance(res, tuple) and res:
                    return max(1, int(res[0]))
                if isinstance(res, int) and res > 0:
                    return res
        except Exception:
            pass
        return max(1, int(fallback))

    def _fit_active_stats_heights(self):
        """Ajusta a altura exata das colunas de texto após o mapeamento para zero cortes e zero espaço vazio."""
        self._fit_after_id = None
        if not self.winfo_exists():
            return
        active = getattr(self, "_active_stats_widgets", None) or []
        if not active:
            return
        scr_h = self.winfo_screenheight()
        measured = []
        for widget, fallback_lines, font_sz in active:
            exact = self._measure_display_lines(widget, fallback=fallback_lines)
            max_lines = max(18, int((scr_h - 320) / (17 if font_sz == 9 else 19)))
            measured.append(max(2, min(exact, max_lines)))
        target_h = max(measured)
        for widget, _, _ in active:
            if int(widget.cget("height")) != target_h:
                widget.configure(height=target_h)

    def _populate_slot_widget(self, widget, slot, display_mode):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        line_count = 0
        max_chars = 34

        if display_mode == "compact":
            rep = slot.get("replaced_name")
            slot_hdr = f"{slot.get('slot_label', 'Slot')}" + (f" (vs {rep})" if rep else " (slot vazio)")
            self._insert_colored_line(slot_hdr, "#f8fafc", widget=widget)
            line_count += 1
            max_chars = max(max_chars, len(slot_hdr) + 2)

            dps_d = slot.get("primary_dps", {})
            ehp_d = slot.get("ehp", {})
            life_d = slot.get("life", {})
            es_d = slot.get("energy_shield", {})

            dps_str = f"{slot.get('primary_dps_label', 'Full DPS')}: {format_signed_number(dps_d.get('diff', 0))} ({format_signed_pct(dps_d.get('pct', 0))})"
            ehp_str = f"Effective Hit Pool: {format_signed_number(ehp_d.get('diff', 0))} ({format_signed_pct(ehp_d.get('pct', 0))})"
            self._insert_colored_line(dps_str, delta_color(dps_d.get("diff", 0)), widget=widget)
            self._insert_colored_line(ehp_str, delta_color(ehp_d.get("diff", 0)), widget=widget)
            line_count += 2
            max_chars = max(max_chars, len(dps_str) + 2, len(ehp_str) + 2)
            if abs(life_d.get("diff", 0)) >= 1:
                l_str = f"Total Life: {format_signed_number(life_d.get('diff', 0))} ({format_signed_pct(life_d.get('pct', 0))})"
                self._insert_colored_line(l_str, delta_color(life_d.get("diff", 0)), widget=widget)
                line_count += 1
                max_chars = max(max_chars, len(l_str) + 2)
            if abs(es_d.get("diff", 0)) >= 1:
                e_str = f"Energy Shield: {format_signed_number(es_d.get('diff', 0))} ({format_signed_pct(es_d.get('pct', 0))})"
                self._insert_colored_line(e_str, delta_color(es_d.get("diff", 0)), widget=widget)
                line_count += 1
                max_chars = max(max_chars, len(e_str) + 2)
        else:
            tt_lines = slot.get("tooltip_lines") or []
            if not tt_lines:
                msg = f"Equipar em {slot.get('slot_label', 'Slot')} não altera atributos."
                self._insert_colored_line(msg, "#94a3b8", widget=widget)
                line_count += 1
                max_chars = max(max_chars, len(msg) + 2)
            else:
                last_was_sep = True  # Ignora separadores vazios no início da coluna
                for entry in tt_lines:
                    if entry.get("separator"):
                        if not last_was_sep:
                            self._insert_colored_line("────────────────────────", "#334155", widget=widget)
                            line_count += 1
                            last_was_sep = True
                        continue
                    raw_line = entry.get("text", "")
                    for subline in raw_line.split("\n"):
                        segments = parse_pob_color_segments(subline)
                        if not segments:
                            continue
                        plain_text = "".join(seg_text for seg_text, _ in segments).strip()
                        if not plain_text:
                            continue
                        last_was_sep = False
                        max_chars = max(max_chars, min(len(plain_text) + 2, 60))
                        for seg_text, seg_color in segments:
                            tag = f"col_{seg_color}"
                            widget.tag_configure(tag, foreground=seg_color, justify="center")
                            widget.insert("end", seg_text, (tag, "center"))
                        widget.insert("end", "\n", ("center",))
                        line_count += 1

        # Remove a última quebra de linha sobrando (em tk.Text, o último caractere inserido fica em end-2c)
        if line_count > 0 and widget.get("end-2c", "end-1c") == "\n":
            widget.delete("end-2c", "end-1c")

        return line_count, max_chars

    def _insert_colored_line(self, text, hex_color, widget=None):
        w = widget or self.text_stats
        tag = f"col_{hex_color}"
        w.tag_configure(tag, foreground=hex_color, justify="center")
        w.insert("end", text + "\n", (tag, "center"))

    def _present_near_cursor(self, cursor_pos=None, auto_hide_ms=14000, hide_on_move=True):
        if cursor_pos is None:
            mx, my = get_cursor_pos()
        else:
            mx, my = cursor_pos

        self._anchor_pos = (mx, my)
        self._last_auto_hide_ms = auto_hide_ms
        self.update_idletasks()
        w = self.winfo_reqwidth()
        h = self.winfo_reqheight()

        scr_w = self.winfo_screenwidth()
        scr_h = self.winfo_screenheight()

        # Posiciona ao lado direito do cursor; se não couber, joga para a esquerda
        x = mx + 24
        if x + w > scr_w - 12:
            x = max(12, mx - w - 24)
        y = my - 20
        if y + h > scr_h - 36:
            y = max(12, scr_h - h - 36)
        if y < 12:
            y = 12

        self.geometry(f"+{int(x)}+{int(y)}")
        self.deiconify()
        self.update_idletasks()
        self._fit_active_stats_heights()
        self._fit_after_id = self.after(25, self._fit_active_stats_heights)
        self.update_idletasks()
        # Re-ajusta posição caso o fit de altura tenha alterado as dimensões
        w2 = self.winfo_reqwidth()
        h2 = self.winfo_reqheight()
        if w2 != w or h2 != h:
            x = mx + 24
            if x + w2 > scr_w - 12:
                x = max(12, mx - w2 - 24)
            y = my - 20
            if y + h2 > scr_h - 36:
                y = max(12, scr_h - h2 - 36)
            if y < 12:
                y = 12
            self.geometry(f"+{int(x)}+{int(y)}")
        hwnd = self._apply_noactivate_style()
        if hwnd:
            try:
                ctypes.windll.user32.SetWindowPos(
                    hwnd,
                    HWND_TOPMOST,
                    int(x),
                    int(y),
                    0,
                    0,
                    SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW,
                )
            except Exception:
                pass

        self._hide_after_id = self.after(auto_hide_ms, self.hide_overlay)
        if hide_on_move:
            self._poll_after_id = self.after(140, self._poll_cursor_dismiss)

    def _poll_cursor_dismiss(self):
        self._poll_after_id = None
        if not self.winfo_exists() or not self.winfo_viewable() or self._anchor_pos is None:
            return
        try:
            if is_vk_pressed(VK_ESCAPE):
                self.hide_overlay()
                return
        except Exception:
            pass

        try:
            mx, my = get_cursor_pos()
        except Exception:
            self._poll_after_id = self.after(80, self._poll_cursor_dismiss)
            return
        dist = math.hypot(mx - self._anchor_pos[0], my - self._anchor_pos[1])
        if dist > 130:
            self.hide_overlay()
            return
        self._poll_after_id = self.after(80, self._poll_cursor_dismiss)

    def _cancel_timers(self):
        if self._hide_after_id:
            try:
                self.after_cancel(self._hide_after_id)
            except Exception:
                pass
            self._hide_after_id = None
        if self._poll_after_id:
            try:
                self.after_cancel(self._poll_after_id)
            except Exception:
                pass
            self._poll_after_id = None
        if self._fit_after_id:
            try:
                self.after_cancel(self._fit_after_id)
            except Exception:
                pass
            self._fit_after_id = None

    def hide_overlay(self):
        self._cancel_timers()
        self._anchor_pos = None
        self._is_loading_market = False
        try:
            self.withdraw()
        except Exception:
            pass


class PoB2IntegrationService:
    """
    Serviço persistente da integração PoB2 dentro do PoE2 Nexus:
    - Mantém o motor PoB2 aquecido em background mesmo com a janela de config fechada
    - Troca automaticamente de build ao mudar de perfil no PoE2 Nexus
    - Monitora em tempo real (a cada 2s) se o usuário salvou a build no PoB2 (Ctrl+S)
      ou criou uma nova build .xml na pasta Builds
    """

    def __init__(self, master, on_state_changed=None):
        self.master = master
        self.on_state_changed = on_state_changed
        self.overlay = PoBTooltipOverlay(master)
        self.worker = None

        self.pob_dir = ""
        self.builds_dir = ""
        self.builds_list = []
        self._last_builds_signature = ()

        self.profile_name = ""
        self.profile_cfg = make_default_pob2_profile_config()
        self.engine_ready = False
        self.last_build_info = None
        self.status_text = "Desativado"
        self.status_color = "gray"

        self._registered_hotkey_handle = None
        self._hotkey_vks = (None, None)
        self._hotkey_was_down = False
        self._last_hotkey_ts = 0.0
        self._hotkey_poll_after_id = None
        self._hotkey_poller = None
        self._compare_lock = threading.Lock()
        self._compare_inflight = False
        self._compare_inflight_since = 0.0
        self._compare_gen = 0
        self._active_compare_seq = 0
        self._paused_for_capture = False
        self._poll_after_id = None
        self._check_reload_inflight = False
        self._check_reload_since = 0.0
        self._listeners = []
        # Aquece o cache de economia (poe.ninja: Currency, Runes, Uncut Gems) em background
        threading.Thread(target=get_economy_snapshot, daemon=True).start()

    def _safe_after(self, delay_ms, func):
        try:
            if self.master and self.master.winfo_exists():
                return self.master.after(delay_ms, func)
        except Exception:
            pass
        return None

    def add_listener(self, cb):
        if cb not in self._listeners:
            self._listeners.append(cb)

    def remove_listener(self, cb):
        if cb in self._listeners:
            self._listeners.remove(cb)

    def _notify(self, event_kind="state", payload=None):
        if self.on_state_changed:
            try:
                self.on_state_changed(event_kind, payload)
            except Exception:
                pass
        for cb in list(self._listeners):
            try:
                cb(event_kind, payload)
            except Exception:
                pass

    def _set_status(self, text, color="#f59e0b"):
        self.status_text = text
        self.status_color = color
        self._notify("status", {"text": text, "color": color})

    def ensure_paths(self, global_pob_settings=None):
        """Detecta sempre automaticamente o PoB2 (padrão em %APPDATA%) e a pasta de Builds."""
        self.pob_dir = find_pob2_install_dir()
        self.builds_dir = find_pob2_builds_dir(pob_dir=self.pob_dir)
        self.refresh_builds_catalog(notify=False)
        return self.pob_dir, self.builds_dir

    def refresh_builds_catalog(self, notify=True):
        self.builds_list = list_pob2_builds(self.builds_dir)
        sig = tuple((b["label"], b["path"]) for b in self.builds_list)
        changed = sig != self._last_builds_signature
        self._last_builds_signature = sig
        if notify and changed:
            self._notify("builds_list", self.builds_list)
        return self.builds_list

    @property
    def has_custom_profile(self):
        return bool(self.profile_name) and self.profile_name.lower() != "default"

    @property
    def is_active(self):
        return bool(self.profile_cfg.get("enabled", False)) and self.has_custom_profile

    def apply_profile(self, profile_name, pob_cfg, global_pob_settings=None, auto_select_first_build=False):
        """Aplica as configurações PoB2 do perfil ativo. O atalho '.' fica sempre ativo em perfis personalizados (Mercado/Waystones em paralelo!)."""
        self.profile_name = profile_name or ""
        self.profile_cfg = ensure_pob2_profile_config(pob_cfg)
        self._check_reload_inflight = False
        self._check_reload_since = 0.0
        self.ensure_paths(global_pob_settings)

        if not self.has_custom_profile:
            self._unregister_hotkey()
            self._stop_live_poll()
            self._set_status("Selecione ou crie um perfil para ativar.", "#94a3b8")
            self._notify("state")
            return self.profile_cfg

        # Atalho '.' sempre ativo em paralelo para Mercado (EE2) e Analisador de Waystones mesmo sem PoB2 ligado!
        self._register_hotkey(self.profile_cfg["hotkey"])

        if not self.profile_cfg["enabled"]:
            self._stop_live_poll()
            self._set_status("PoB2 desativado (atalho '.' ativo para Mercado & Waystones).", "#94a3b8")
            self._notify("state")
            return self.profile_cfg

        # Integração PoB2 ativa neste perfil!
        if not self.pob_dir:
            self._set_status(
                "⚠ Path of Building (PoE2) não encontrado em %APPDATA% (Mercado & Waystones continuam ativos no '.').",
                "#f59e0b",
            )
            self._notify("state")
            return self.profile_cfg

        # Se o perfil ainda não tem build selecionada e há builds disponíveis, escolhe a mais recente
        build_path = self.profile_cfg.get("build_path", "")
        build_code = self.profile_cfg.get("build_code", "")
        if auto_select_first_build and not build_code and (not build_path or not os.path.isfile(build_path)):
            if self.builds_list:
                build_path = self.builds_list[0]["path"]
                self.profile_cfg["build_path"] = build_path

        self._ensure_worker_and_load(build_path, build_code)
        self._start_live_poll()
        self._notify("state")
        return self.profile_cfg

    def _ensure_worker_and_load(self, build_path="", build_code=""):
        if self.worker is None:
            self.worker = PoBWorkerThread(pob_dir=self.pob_dir, builds_dir=self.builds_dir)
            self.engine_ready = False

        def _load_target():
            if build_code:
                self._set_status("⏳ Carregando build importada no PoB2...", "#f59e0b")
                self.worker.submit(
                    "load_code",
                    {"code": build_code, "name": self.profile_name or "Build Importada"},
                    self._on_build_loaded_async,
                )
            elif build_path and os.path.isfile(build_path):
                lbl = os.path.splitext(os.path.basename(build_path))[0]
                self._set_status(f"⏳ Carregando build '{lbl}' no PoB2...", "#f59e0b")
                self.worker.submit("load_file", build_path, self._on_build_loaded_async)
            else:
                self.last_build_info = None
                self._set_status("🟡 Motor PoB2 pronto — selecione uma build acima.", "#f59e0b")
                self._notify("build_loaded", None)

        if not self.engine_ready:
            self._set_status("⏳ Inicializando motor do Path of Building 2...", "#f59e0b")

            def _after_init(res):
                if not res.get("ok"):
                    err = res.get("error", "Falha ao inicializar PoB2")
                    self.master.after(0, lambda e=err: self._set_status(f"❌ {e}", "#ef4444"))
                    return
                self.engine_ready = True
                self.master.after(0, _load_target)

            self.worker.submit("init", None, _after_init)
        else:
            _load_target()

    def reinitialize_pob_dir(self, selected_dir):
        """
        Aceita de forma inteligente tanto a pasta de instalação do PoB2 (lua51.dll + Launch.lua)
        quanto a pasta de Builds (.xml) — sem nunca sobrescrever um pob_dir válido com uma pasta inválida.
        """
        folder = os.path.normpath((selected_dir or "").strip())
        if not folder or not os.path.isdir(folder):
            return False

        # Caso 1: Usuário selecionou a pasta 'Path of Building (PoE2)' (pai da pasta Builds) ou a própria 'Builds'
        if not is_valid_pob2_dir(folder):
            builds_sub = os.path.join(folder, "Builds")
            target_builds = None
            if looks_like_pob2_builds_dir(folder):
                target_builds = folder
            elif os.path.isdir(builds_sub):
                target_builds = builds_sub

            if target_builds:
                self.builds_dir = target_builds
                self.refresh_builds_catalog(notify=True)
                if not is_valid_pob2_dir(self.pob_dir):
                    self.pob_dir = find_pob2_install_dir()
                if is_valid_pob2_dir(self.pob_dir):
                    self._set_status(
                        f"🟢 Pasta de builds atualizada ({len(self.builds_list)} builds encontradas)!",
                        "#22c55e",
                    )
                    if not self.engine_ready:
                        self._ensure_worker_and_load(
                            self.profile_cfg.get("build_path", ""),
                            self.profile_cfg.get("build_code", ""),
                        )
                    return True
                self._set_status(
                    "⚠ Pasta de builds salva, mas ainda falta localizar a instalação do PoB2 (onde fica lua51.dll).",
                    "#f59e0b",
                )
                return False

            self._set_status(
                "⚠ Essa pasta não contém lua51.dll nem builds .xml. Selecione a pasta onde está o Path of Building-PoE2.exe.",
                "#ef4444",
            )
            return False

        # Caso 2: Pasta de instalação válida do PoB2
        self.pob_dir = folder
        if not self.builds_dir or not os.path.isdir(self.builds_dir):
            self.builds_dir = find_pob2_builds_dir(pob_dir=self.pob_dir)
        self.refresh_builds_catalog(notify=True)
        self.engine_ready = False
        self.last_build_info = None
        self._check_reload_inflight = False
        self._check_reload_since = 0.0

        if self.worker is None:
            self.worker = PoBWorkerThread(pob_dir=self.pob_dir, builds_dir=self.builds_dir)

        self._set_status("⏳ Reinicializando motor PoB2 na nova pasta...", "#f59e0b")

        def _after_reinit(res):
            if not res.get("ok"):
                err = res.get("error", "Erro ao inicializar PoB2")
                self.master.after(0, lambda e=err: self._set_status(f"❌ {e}", "#ef4444"))
                return
            self.engine_ready = True
            self.master.after(
                0,
                lambda: self._ensure_worker_and_load(
                    self.profile_cfg.get("build_path", ""),
                    self.profile_cfg.get("build_code", ""),
                ),
            )

        self.worker.submit("reinit", {"pob_dir": self.pob_dir, "builds_dir": self.builds_dir}, _after_reinit)
        return True

    def _on_build_loaded_async(self, res, is_auto_reload=False):
        self.master.after(0, lambda r=res, ar=is_auto_reload: self._apply_build_loaded(r, is_auto_reload=ar))

    def _apply_build_loaded(self, res, is_auto_reload=False):
        if not res or not res.get("ok"):
            err = (res or {}).get("error", "Erro desconhecido ao carregar build")
            self._set_status(f"❌ Erro na build: {err}", "#ef4444")
            return
        self.last_build_info = res
        hk = format_hotkey_display(self.profile_cfg.get("hotkey", DEFAULT_HOTKEY))
        name = res.get("build_name", "Build")
        if is_auto_reload:
            self._set_status(
                f"🔄 Build '{name}' atualizada automaticamente do PoB2! ({hk})",
                "#22c55e",
            )
        else:
            self._set_status(
                f"🟢 Pronto! Passe o mouse no item e aperte {hk}.",
                "#22c55e",
            )
        self._notify("build_loaded", res)

    # --- MONITORAMENTO EM TEMPO REAL (AUTO-RELOAD AO SALVAR NO POB2) ---
    def _start_live_poll(self):
        if self._poll_after_id is not None:
            return
        self._poll_after_id = self.master.after(2000, self._live_poll_tick)

    def _stop_live_poll(self):
        if self._poll_after_id is not None:
            try:
                self.master.after_cancel(self._poll_after_id)
            except Exception:
                pass
            self._poll_after_id = None

    def _live_poll_tick(self):
        self._poll_after_id = None
        if not self.is_active:
            return

        # 1. Detecta novas builds criadas/salvas na pasta Builds do PoB2
        self.refresh_builds_catalog(notify=True)

        # 2. Watchdog: se um check_reload anterior ficou preso > 15s, libera automaticamente
        now_mono = time.monotonic()
        if self._check_reload_inflight and (now_mono - self._check_reload_since) >= RELOAD_WATCHDOG_SECONDS:
            self._check_reload_inflight = False

        # 3. Detecta se o arquivo .xml atual foi salvo no PoB2 (Ctrl+S) e recarrega em background
        if self.worker is not None and self.engine_ready and not self._check_reload_inflight:
            self._check_reload_inflight = True
            self._check_reload_since = now_mono

            def _after_check(res):
                self._check_reload_inflight = False
                self._check_reload_since = 0.0
                if res and res.get("ok") and res.get("reloaded") and res.get("build_info"):
                    self._on_build_loaded_async(res["build_info"], is_auto_reload=True)

            self.worker.submit("check_reload", None, _after_check)

        self._poll_after_id = self._safe_after(2000, self._live_poll_tick)

    # --- ATALHO GLOBAL ---
    def pause_hotkey_for_capture(self, paused):
        self._paused_for_capture = bool(paused)
        if paused:
            self._unregister_hotkey()
        elif self.has_custom_profile:
            self._register_hotkey(self.profile_cfg.get("hotkey", DEFAULT_HOTKEY))

    def _unregister_hotkey(self):
        if self._hotkey_poller is not None:
            try:
                self._hotkey_poller.stop()
            except Exception:
                pass
            self._hotkey_poller = None
        if self._hotkey_poll_after_id is not None:
            try:
                self.master.after_cancel(self._hotkey_poll_after_id)
            except Exception:
                pass
            self._hotkey_poll_after_id = None
        self._hotkey_vks = (None, None)
        self._hotkey_was_down = False
        if self._registered_hotkey_handle is not None:
            try:
                keyboard.remove_hotkey(self._registered_hotkey_handle)
            except Exception:
                pass
            self._registered_hotkey_handle = None

    def _register_hotkey(self, hotkey_str):
        self._unregister_hotkey()
        norm = normalize_hotkey(hotkey_str)
        # Prefere thread dedicada Win32 GetAsyncKeyState (15ms, borda 0x8000+0x0001):
        # imune a evicção de hook WH_KEYBOARD_LL e a travamentos do loop principal Tk!
        req_mods, trig_vks = parse_hotkey_to_vks(norm)
        if trig_vks:
            self._hotkey_vks = (req_mods, trig_vks)
            self._hotkey_was_down = False
            self.profile_cfg["hotkey"] = norm
            self._hotkey_poller = Win32HotkeyPoller(
                req_mods=req_mods,
                trigger_vks=trig_vks,
                callback=self._on_compare_hotkey,
                debounce_seconds=0.30,
                poll_interval=0.015,
                is_enabled_fn=lambda: (not self._paused_for_capture) and self.has_custom_profile,
                name="pob-compare-hotkey",
            )
            self._hotkey_poller.start()
            return True
        try:
            self._registered_hotkey_handle = keyboard.add_hotkey(norm, self._on_compare_hotkey)
            self.profile_cfg["hotkey"] = norm
            return True
        except Exception as e:
            self._set_status(f"⚠ Erro no atalho {format_hotkey_display(norm)}: {e}", "#ef4444")
            return False

    def _on_compare_hotkey(self):
        if self._paused_for_capture or not self.has_custom_profile:
            return
        now = time.monotonic()
        with self._compare_lock:
            if self._compare_inflight:
                if (now - self._compare_inflight_since) < COMPARE_WATCHDOG_SECONDS:
                    return
                # Watchdog (10s): libera automaticamente caso OCR/clipboard anterior tenha travado
            self._compare_inflight = True
            self._compare_inflight_since = now
            self._compare_gen += 1
            my_gen = self._compare_gen

        try:
            cursor_pos = get_cursor_pos()
        except Exception:
            cursor_pos = (0, 0)
        threading.Thread(
            target=self._capture_and_compare_worker,
            args=(cursor_pos, my_gen),
            daemon=True,
        ).start()

    def _is_compare_gen_current(self, gen):
        with self._compare_lock:
            return self._compare_gen == gen

    def _capture_and_compare_worker(self, cursor_pos, gen):
        try:
            poe_focused = is_poe_window_focused()
            if poe_focused:
                item_text = copy_hovered_poe_item(timeout=0.38, restore_previous=True)
                if not self._is_compare_gen_current(gen):
                    return
                if not item_text:
                    # Fallback visual (Windows OCR): lê telas onde o PoE2 bloqueia Ctrl+C
                    # (ex.: livro 'Runeshape Combinations', recompensas de liga, tooltips sem cópia)
                    hide_s = int(self.profile_cfg.get("auto_hide_seconds", 14))
                    self._safe_after(0, self.overlay.hide_overlay)
                    time.sleep(0.04)
                    eco_ocr = scan_screen_for_economy_prices(cursor_pos=cursor_pos)
                    if not self._is_compare_gen_current(gen):
                        return
                    if eco_ocr and eco_ocr.get("ok"):
                        self._safe_after(
                            0,
                            lambda r=eco_ocr, p=cursor_pos, hs=hide_s: self._present_economy_prices(r, p, hs),
                        )
                        return
                    hk_disp = format_hotkey_display(self.profile_cfg.get("hotkey", DEFAULT_HOTKEY))
                    self._safe_after(0, lambda pos=cursor_pos, hk=hk_disp: self.overlay.show_message(
                        "PoB2 Item Comparator",
                        f"Nenhum item detectado sob o mouse.\nPasse o cursor sobre um item e aperte {hk}.",
                        color="#f59e0b",
                        cursor_pos=pos,
                        duration_ms=2600,
                    ))
                    return
            else:
                if not self.profile_cfg.get("allow_outside_poe", True):
                    return
                item_text = get_clipboard_text()
                if not looks_like_poe_item(item_text):
                    return

            if not self._is_compare_gen_current(gen):
                return
            self.compare_item_text(item_text, cursor_pos=cursor_pos)
        finally:
            with self._compare_lock:
                if self._compare_gen == gen:
                    self._compare_inflight = False

    def compare_item_text(self, item_text, cursor_pos=None):
        self._active_compare_seq += 1
        req_seq = self._active_compare_seq
        hide_s = int(self.profile_cfg.get("auto_hide_seconds", 14))

        # 1. Waystone (Mapa do Atlas): avaliação instantânea (0ms) de perigo + combos + alertas da build
        if is_waystone_item(item_text):
            build_prof = load_pob_build_defensive_profile(self.profile_cfg.get("build_path", ""))
            ws_res = analyze_waystone(item_text, build_profile=build_prof)
            if ws_res:
                self.master.after(
                    0,
                    lambda r=ws_res, p=cursor_pos, hs=hide_s: self._present_waystone_analysis(r, p, hs),
                )
                return

        # 2. Itens de economia não-equipáveis (Moedas, Runas, Soul Cores, Omens, Uncut Gems, Fragmentos):
        #    exibe cotação ao vivo (poe.ninja) em 0ms em vez de erro "não equipável no PoB2"!
        eco_clip = lookup_clipboard_economy_item(item_text)
        if eco_clip and eco_clip.get("ok"):
            self.master.after(
                0,
                lambda r=eco_clip, p=cursor_pos, hs=hide_s: self._present_economy_prices(r, p, hs),
            )
            return

        # 2. Equipamentos / Joias / Frascos: comparação 100% instantânea no PoB2 (Full DPS / EHP / diffs)
        if not self.is_active or self.worker is None or not self.engine_ready:
            self.master.after(0, lambda p=cursor_pos: self.overlay.show_message(
                "PoB2 Item Comparator",
                "Ative a integração com o PoB2 no perfil para comparar itens.",
                color="#f59e0b",
                cursor_pos=p,
                duration_ms=2600,
            ))
            return

        t0 = time.perf_counter()

        def _done(res):
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            mode = self.profile_cfg.get("display_mode", "full")

            def _render_pob():
                if req_seq != self._active_compare_seq:
                    return
                self._present_comparison(res, mode, cursor_pos, hide_s, elapsed_ms)

            self.master.after(0, _render_pob)

        self.worker.submit("compare", item_text, _done)

    def _present_economy_prices(self, eco_res, cursor_pos, hide_seconds):
        if self.overlay is None or not self.master.winfo_exists():
            return
        self.overlay.show_economy_prices(eco_res, cursor_pos=cursor_pos, auto_hide_seconds=hide_seconds)
        items = eco_res.get("items") or []
        if items:
            top = items[0]
            if eco_res.get("mode") == "list":
                self._set_status(
                    f"📖 Melhor: {top['qty']}x {top['name']} ({top['total_display']})",
                    top.get("color", "#34d399"),
                )
            else:
                self._set_status(
                    f"💰 {top['name']}: {top['total_display']}",
                    top.get("color", "#38bdf8"),
                )

    def _present_waystone_analysis(self, ws_res, cursor_pos, hide_seconds):
        if self.overlay is None or not self.master.winfo_exists():
            return
        self.overlay.show_waystone_analysis(ws_res, cursor_pos=cursor_pos, auto_hide_seconds=hide_seconds)
        self._set_status(
            f"🗺️ Waystone T{ws_res.get('waystone_tier', '?')}: {ws_res.get('verdict', '')} ({ws_res.get('danger_score', 0)}/100)",
            ws_res.get("verdict_color", "#38bdf8"),
        )

    def _present_comparison(self, result, mode, cursor_pos, hide_seconds, elapsed_ms):
        self.overlay.show_comparison(
            result,
            display_mode=mode,
            cursor_pos=cursor_pos,
            auto_hide_seconds=hide_seconds,
        )
        if result.get("ok"):
            item_name = result.get("item", {}).get("name", "Item")
            self._set_status(f"🟢 Comparado: {item_name} ({elapsed_ms:.0f} ms)", "#22c55e")

    def shutdown(self):
        self._stop_live_poll()
        self._unregister_hotkey()
        self.overlay.hide_overlay()
        shutdown_ocr_worker()
        if self.worker is not None:
            self.worker.shutdown()
            self.worker = None
        self.engine_ready = False


class PoB2IntegrationWindow(ctk.CTkToplevel):
    """
    Janela de configuração da integração PoB2 dentro do PoE2 Nexus (aberta pelo botão 'Integrar com PoB2').
    Fechar esta janela NÃO desliga o comparador — ele continua rodando em segundo plano.
    """

    def __init__(self, master, service, profile_name, on_config_updated):
        super().__init__(master)
        self.service = service
        self.profile_name = profile_name
        self.on_config_updated = on_config_updated
        self._capturing_hotkey = False
        self._capture_hook = None
        self._capture_timeout_id = None

        self.title(f"Integrar com PoB2 — Perfil: {profile_name}")
        self.geometry("530x535")
        self.minsize(490, 480)
        self.protocol("WM_DELETE_WINDOW", self.on_closing)

        self._build_ui()
        self.service.add_listener(self._on_service_event)
        self.sync_from_service()
        auto_fit_window(self, min_w=520, min_h=520, pad_w=24, pad_h=20, center=True)
        self.after(80, lambda: auto_fit_window(self, min_w=520, min_h=520, pad_w=24, pad_h=20, center=True))

        # Vincula ao PoE2 Nexus e força abertura SEMPRE na frente da janela principal no Windows
        try:
            self.transient(master)
        except Exception:
            pass
        self.after(30, self.bring_to_front)
        self.after(220, lambda: self.winfo_exists() and self.lift())

    def bring_to_front(self):
        """Garante que a janela abra e permaneça à frente do PoE2 Nexus no Windows."""
        if not self.winfo_exists():
            return
        try:
            self.deiconify()
            self.lift()
            self.attributes("-topmost", True)
            self.focus_force()
            self.after(180, lambda: self.winfo_exists() and self.attributes("-topmost", False))
        except Exception:
            pass

    def _build_ui(self):
        self.configure(fg_color="#090d16")
        self.grid_columnconfigure(0, weight=1)

        # Cabeçalho
        hdr = ctk.CTkFrame(self, fg_color="#111827", corner_radius=12, border_width=1, border_color="#1e2d44")
        hdr.grid(row=0, column=0, padx=14, pady=(14, 8), sticky="ew")
        hdr.grid_columnconfigure(0, weight=1)

        self.label_header_title = ctk.CTkLabel(
            hdr,
            text=f"⚔ Integração PoB2 — {self.profile_name}",
            font=ctk.CTkFont(size=17, weight="bold"),
            text_color="#f8fafc",
            anchor="w",
        )
        self.label_header_title.grid(row=0, column=0, padx=14, pady=(10, 2), sticky="w")

        self.label_status = ctk.CTkLabel(
            hdr,
            text=self.service.status_text,
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=self.service.status_color,
            anchor="w",
            wraplength=470,
        )
        self.label_status.grid(row=1, column=0, padx=14, pady=(0, 10), sticky="w")

        # Card Ativação + Seleção de Build
        card_build = ctk.CTkFrame(self, fg_color="#111827", corner_radius=12, border_width=1, border_color="#1e2d44")
        card_build.grid(row=1, column=0, padx=14, pady=6, sticky="ew")
        card_build.grid_columnconfigure(1, weight=1)

        self.var_enabled = ctk.BooleanVar(value=bool(self.service.profile_cfg.get("enabled", False)))
        self.switch_enabled = ctk.CTkSwitch(
            card_build,
            text="Ativar comparador PoB2 neste perfil",
            variable=self.var_enabled,
            command=self._on_toggle_enabled,
            font=ctk.CTkFont(size=13, weight="bold"),
            progress_color="#10b981",
        )
        self.switch_enabled.grid(row=0, column=0, columnspan=3, padx=12, pady=(10, 8), sticky="w")

        ctk.CTkLabel(
            card_build,
            text="Build PoB2:",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#cbd5e1",
        ).grid(row=1, column=0, padx=(12, 6), pady=(0, 6))

        self.combo_builds = ctk.CTkComboBox(
            card_build,
            values=["(Carregando builds...)"],
            fg_color="#0b1120",
            border_color="#334b6e",
            button_color="#1e293b",
            command=self._on_build_selected,
        )
        self.combo_builds.grid(row=1, column=1, padx=4, pady=(0, 6), sticky="ew")

        self.btn_refresh_builds = ctk.CTkButton(
            card_build,
            text="↻",
            width=34,
            corner_radius=7,
            fg_color="#1e293b",
            hover_color="#334155",
            command=self._on_refresh_builds,
        )
        self.btn_refresh_builds.grid(row=1, column=2, padx=(4, 10), pady=(0, 6))

        # Importar código pobb.in
        row_imp = ctk.CTkFrame(card_build, fg_color="transparent")
        row_imp.grid(row=2, column=0, columnspan=3, padx=10, pady=(0, 10), sticky="ew")
        row_imp.grid_columnconfigure(0, weight=1)

        self.entry_pob_code = ctk.CTkEntry(
            row_imp,
            placeholder_text="Ou cole um link pobb.in / código de importação do PoB2...",
            height=30,
            fg_color="#0b1120",
            border_color="#334b6e",
        )
        self.entry_pob_code.grid(row=0, column=0, padx=(2, 6), sticky="ew")

        self.btn_import_code = ctk.CTkButton(
            row_imp,
            text="Carregar Link/Código",
            width=146,
            height=30,
            corner_radius=7,
            fg_color="#059669",
            hover_color="#047857",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self._on_import_code,
        )
        self.btn_import_code.grid(row=0, column=1)

        # Card Personagem Carregado + Auto-Reload Info
        self.card_char = ctk.CTkFrame(self, fg_color="#0d1424", corner_radius=12, border_width=1, border_color="#263b5e")
        self.card_char.grid(row=2, column=0, padx=14, pady=6, sticky="ew")
        self.card_char.grid_columnconfigure(0, weight=1)

        self.label_char_title = ctk.CTkLabel(
            self.card_char,
            text="Personagem: —",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#38bdf8",
            anchor="w",
        )
        self.label_char_title.grid(row=0, column=0, padx=12, pady=(8, 2), sticky="w")

        self.label_char_stats = ctk.CTkLabel(
            self.card_char,
            text="Full DPS: —  |  EHP: —  |  Life: —  |  ES: —",
            font=ctk.CTkFont(size=12),
            text_color="#e2e8f0",
            anchor="w",
        )
        self.label_char_stats.grid(row=1, column=0, padx=12, pady=(0, 2), sticky="w")

        ctk.CTkLabel(
            self.card_char,
            text="🔄 Atualização automática: ao salvar (Ctrl+S) no PoB2, a build recarrega sozinha aqui.",
            font=ctk.CTkFont(size=11),
            text_color="#94a3b8",
            anchor="w",
        ).grid(row=2, column=0, padx=12, pady=(0, 8), sticky="w")

        # Card Opções (Atalho + Trade + Estilo)
        card_opts = ctk.CTkFrame(self, fg_color="#111827", corner_radius=12, border_width=1, border_color="#1e2d44")
        card_opts.grid(row=3, column=0, padx=14, pady=6, sticky="ew")
        card_opts.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            card_opts,
            text="Atalho:",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#cbd5e1",
        ).grid(row=0, column=0, padx=(12, 8), pady=(10, 8), sticky="w")

        row_hk = ctk.CTkFrame(card_opts, fg_color="transparent")
        row_hk.grid(row=0, column=1, padx=(0, 12), pady=(10, 8), sticky="ew")
        row_hk.grid_columnconfigure(0, weight=1)

        self.btn_hotkey_capture = ctk.CTkButton(
            row_hk,
            text=format_hotkey_display(self.service.profile_cfg.get("hotkey", DEFAULT_HOTKEY)),
            height=30,
            corner_radius=7,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color="#0b1120",
            hover_color="#1e293b",
            border_width=1,
            border_color="#38bdf8",
            command=self.start_hotkey_capture,
        )
        self.btn_hotkey_capture.grid(row=0, column=0, padx=(0, 6), sticky="ew")

        self.btn_hotkey_reset = ctk.CTkButton(
            row_hk,
            text="Padrão (.)",
            width=96,
            height=30,
            corner_radius=7,
            font=ctk.CTkFont(size=11, weight="bold"),
            fg_color="#1e293b",
            hover_color="#334155",
            command=self.reset_default_hotkey,
        )
        self.btn_hotkey_reset.grid(row=0, column=1)

        self.var_allow_outside = ctk.BooleanVar(value=bool(self.service.profile_cfg.get("allow_outside_poe", True)))
        ctk.CTkSwitch(
            card_opts,
            text="Também comparar itens copiados fora do jogo (ex: site de Trade)",
            variable=self.var_allow_outside,
            command=self._on_prefs_changed,
            font=ctk.CTkFont(size=12),
            progress_color="#4f46e5",
        ).grid(row=1, column=0, columnspan=2, padx=12, pady=(0, 8), sticky="w")

        ctk.CTkLabel(
            card_opts,
            text="Estilo do Popup:",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#cbd5e1",
        ).grid(row=2, column=0, padx=(12, 8), pady=(0, 10), sticky="w")

        self.seg_mode = ctk.CTkSegmentedButton(
            card_opts,
            values=["Completo (igual PoB)", "Compacto (DPS + EHP)"],
            selected_color="#4f46e5",
            selected_hover_color="#4338ca",
            unselected_color="#0b1120",
            unselected_hover_color="#1e293b",
            command=self._on_mode_changed,
        )
        self.seg_mode.grid(row=2, column=1, padx=(0, 12), pady=(0, 10), sticky="ew")

        self.label_footer_tip = ctk.CTkLabel(
            self,
            text="Pode fechar esta janela: o comparador continua ativo em segundo plano junto com o PoE2 Nexus.",
            font=ctk.CTkFont(size=11),
            text_color="#94a3b8",
            wraplength=480,
            justify="center",
        )
        self.label_footer_tip.grid(row=4, column=0, padx=14, pady=(8, 12), sticky="ew")

    def sync_from_service(self):
        cfg = self.service.profile_cfg
        self.profile_name = self.service.profile_name
        self.title(f"Integrar com PoB2 — Perfil: {self.profile_name}")
        self.label_header_title.configure(text=f"⚔ Integração PoB2 — {self.profile_name}")
        self.label_status.configure(text=self.service.status_text, text_color=self.service.status_color)
        self.var_enabled.set(bool(cfg.get("enabled", False)))
        self.var_allow_outside.set(bool(cfg.get("allow_outside_poe", True)))
        self.seg_mode.set(
            "Compacto (DPS + EHP)" if cfg.get("display_mode") == "compact" else "Completo (igual PoB)"
        )
        if not self._capturing_hotkey:
            self.btn_hotkey_capture.configure(
                text=format_hotkey_display(cfg.get("hotkey", DEFAULT_HOTKEY)),
                fg_color="#1e293b",
                border_color="#38bdf8",
            )
        self._sync_builds_dropdown()
        self._render_char_info(self.service.last_build_info)

    def _sync_builds_dropdown(self):
        builds = self.service.builds_list
        labels = [b["label"] for b in builds] or ["(Nenhuma build .xml encontrada)"]
        self.combo_builds.configure(values=labels)
        cur_path = self.service.profile_cfg.get("build_path", "")
        matched = None
        if cur_path:
            for b in builds:
                if os.path.normcase(b["path"]) == os.path.normcase(cur_path):
                    matched = b["label"]
                    break
        self.combo_builds.set(matched or labels[0])

    def _render_char_info(self, res):
        if not res or not res.get("ok"):
            self.label_char_title.configure(text="Personagem: —")
            self.label_char_stats.configure(text="Full DPS: —  |  EHP: —  |  Life: —  |  ES: —")
            return
        name = res.get("build_name", "Build")
        cls = res.get("class_name") or "Personagem"
        lvl = int(res.get("character_level", 0))
        skill = res.get("main_skill") or "—"
        full_dps = float(res.get("full_dps") or 0.0)
        comb_dps = float(res.get("combined_dps") or 0.0)
        dps_val = full_dps if full_dps > 0 else comb_dps
        dps_lbl = "Full DPS" if full_dps > 0 else "Combined DPS"
        ehp = float(res.get("total_ehp") or 0.0)
        life = float(res.get("life") or 0.0)
        es = float(res.get("energy_shield") or 0.0)
        self.label_char_title.configure(text=f"{name}  •  {cls} Lvl {lvl}  •  {skill}")
        self.label_char_stats.configure(
            text=f"{dps_lbl}: {dps_val:,.0f}   |   EHP: {ehp:,.0f}   |   Life: {life:,.0f}   |   ES: {es:,.0f}"
        )

    def _on_service_event(self, kind, payload):
        if not self.winfo_exists():
            return
        if kind == "status":
            self.label_status.configure(text=payload["text"], text_color=payload["color"])
        elif kind == "builds_list":
            self._sync_builds_dropdown()
        elif kind == "build_loaded":
            self._render_char_info(payload)
        elif kind == "state":
            self.sync_from_service()

    def _persist(self, reload_profile=False, auto_select=False):
        if self.on_config_updated:
            self.on_config_updated(
                self.service.profile_cfg,
                {"pob_dir": self.service.pob_dir, "builds_dir": self.service.builds_dir},
                reload_profile=reload_profile,
                auto_select_first_build=auto_select,
            )

    def _on_toggle_enabled(self):
        self.service.profile_cfg["enabled"] = bool(self.var_enabled.get())
        self._persist(reload_profile=True, auto_select=True)

    def _on_build_selected(self, label):
        for b in self.service.builds_list:
            if b["label"] == label:
                self.service.profile_cfg["build_path"] = b["path"]
                self.service.profile_cfg["build_code"] = ""
                self.service.profile_cfg["enabled"] = True
                self.var_enabled.set(True)
                self._persist(reload_profile=True)
                return

    def _on_refresh_builds(self):
        self.service.refresh_builds_catalog(notify=False)
        self._sync_builds_dropdown()

    def _on_import_code(self):
        code = self.entry_pob_code.get().strip()
        if not code:
            return
        self.service.profile_cfg["build_code"] = code
        self.service.profile_cfg["build_path"] = ""
        self.service.profile_cfg["enabled"] = True
        self.var_enabled.set(True)
        self._persist(reload_profile=True)

    def _on_prefs_changed(self):
        self.service.profile_cfg["allow_outside_poe"] = bool(self.var_allow_outside.get())
        self._persist(reload_profile=False)

    def _on_mode_changed(self, value):
        self.service.profile_cfg["display_mode"] = "compact" if "Compacto" in value else "full"
        self._persist(reload_profile=False)

    def _on_browse_pob_dir(self):
        folder = filedialog.askdirectory(
            parent=self,
            title="Selecione a pasta do PoB2 (instalação ou pasta Builds)",
        )
        if not folder:
            return
        if self.service.reinitialize_pob_dir(folder):
            self._persist(reload_profile=False)

    def _on_test_popup(self):
        cursor_pos = get_cursor_pos()
        item_text = get_clipboard_text()
        if not looks_like_poe_item(item_text):
            item_text = (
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
        self.service.compare_item_text(item_text, cursor_pos=cursor_pos)

    # --- CAPTURA INTERATIVA DE ATALHO ---
    def start_hotkey_capture(self):
        if self._capturing_hotkey:
            self._cancel_hotkey_capture()
            return
        self._capturing_hotkey = True
        self.service.pause_hotkey_for_capture(True)
        self.btn_hotkey_capture.configure(
            text="Pressione o novo atalho... (ESC cancela)",
            fg_color="#7c2d12",
            border_color="#f59e0b",
        )

        def _on_key_event(event):
            if not self._capturing_hotkey or event.event_type != "down":
                return
            name = (event.name or "").strip().lower()
            if not name:
                return
            if name in ("esc", "escape"):
                self.after(0, self._cancel_hotkey_capture)
                return
            if name in MODIFIER_KEYS:
                held = PoBComparatorApp._get_held_modifiers()
                if held:
                    preview = " + ".join(m.capitalize() for m in held) + " + ..."
                    self.after(0, lambda p=preview: self.btn_hotkey_capture.configure(text=p))
                return
            held = PoBComparatorApp._get_held_modifiers()
            candidate = normalize_hotkey("+".join(held + [name]))
            self.after(0, lambda c=candidate: self._finish_hotkey_capture(c))

        self._capture_hook = keyboard.hook(_on_key_event)
        self._capture_timeout_id = self.after(CAPTURE_HOOK_TIMEOUT_MS, self._cancel_hotkey_capture)

    def _stop_capture_hook(self):
        self._capturing_hotkey = False
        if self._capture_timeout_id is not None:
            try:
                self.after_cancel(self._capture_timeout_id)
            except Exception:
                pass
            self._capture_timeout_id = None
        if self._capture_hook is not None:
            try:
                keyboard.unhook(self._capture_hook)
            except Exception:
                pass
            self._capture_hook = None

    def _cancel_hotkey_capture(self):
        self._stop_capture_hook()
        self.service.pause_hotkey_for_capture(False)
        self.sync_from_service()

    def _finish_hotkey_capture(self, candidate):
        self._stop_capture_hook()
        if candidate in FORBIDDEN_HOTKEYS:
            self.service.pause_hotkey_for_capture(False)
            self.sync_from_service()
            self.label_status.configure(
                text="⚠ Evite Ctrl+C / ESC como atalho (conflito com PoE2/Windows).",
                text_color="#f59e0b",
            )
            return

        self.service.profile_cfg["hotkey"] = candidate
        self.service.pause_hotkey_for_capture(False)
        self._persist(reload_profile=False)
        self.sync_from_service()
        self.label_status.configure(
            text=f"🟢 Atalho atualizado para {format_hotkey_display(candidate)}!",
            text_color="#22c55e",
        )

    def reset_default_hotkey(self):
        if self._capturing_hotkey:
            self._stop_capture_hook()
        self.service.profile_cfg["hotkey"] = DEFAULT_HOTKEY
        self.service.pause_hotkey_for_capture(False)
        self._persist(reload_profile=False)
        self.sync_from_service()

    def on_closing(self):
        self._stop_capture_hook()
        self.service.pause_hotkey_for_capture(False)
        self.service.remove_listener(self._on_service_event)
        self.destroy()


class PoBComparatorApp(ctk.CTk):
    """
    Protótipo isolado do PoB2 Item Comparator (atalho configurável, padrão Alt+S):
    Conecta diretamente ao motor Lua do Path of Building (PoE2) local,
    sem tocar no PoE2 Nexus principal e sem leitura de memória do jogo.
    """

    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("PoB2 Item Comparator — Protótipo")
        self.geometry("510x555")
        self.minsize(470, 500)

        self.cfg = load_comparator_config()
        self.pob_dir = self.cfg.get("pob_dir") or find_pob2_install_dir()
        self.builds_dir = self.cfg.get("builds_dir") or find_pob2_builds_dir()
        self.builds_list = list_pob2_builds(self.builds_dir)
        self.current_hotkey = normalize_hotkey(self.cfg.get("hotkey", DEFAULT_HOTKEY))
        self._registered_hotkey_handle = None
        self._hotkey_poller = None
        self._capturing_hotkey = False
        self._capture_hook = None
        self._capture_timeout_id = None
        self._compare_lock = threading.Lock()
        self._compare_inflight = False
        self._compare_inflight_since = 0.0
        self._compare_gen = 0
        self._active_compare_seq = 0

        self.overlay = PoBTooltipOverlay(self)
        self.worker = PoBWorkerThread(pob_dir=self.pob_dir, builds_dir=self.builds_dir)

        self.protocol("WM_DELETE_WINDOW", self.on_closing)
        self._build_ui()
        self._register_hotkey(self.current_hotkey)
        self._start_engine_warmup()

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)

        # Cabeçalho
        hdr = ctk.CTkFrame(self, fg_color="#0f172a", corner_radius=10)
        hdr.grid(row=0, column=0, padx=14, pady=(14, 8), sticky="ew")
        hdr.grid_columnconfigure(0, weight=1)

        self.label_header_title = ctk.CTkLabel(
            hdr,
            text=f"⚔ PoB2 Item Comparator ({format_hotkey_display(self.current_hotkey)})",
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color="#f8fafc",
            anchor="w",
        )
        self.label_header_title.grid(row=0, column=0, padx=14, pady=(10, 2), sticky="w")

        self.label_engine_status = ctk.CTkLabel(
            hdr,
            text="⏳ Inicializando motor do Path of Building 2...",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#f59e0b",
            anchor="w",
        )
        self.label_engine_status.grid(row=1, column=0, padx=14, pady=(0, 10), sticky="w")

        # Card Seleção de Build
        card_build = ctk.CTkFrame(self)
        card_build.grid(row=1, column=0, padx=14, pady=6, sticky="ew")
        card_build.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            card_build,
            text="Build PoB2:",
            font=ctk.CTkFont(size=12, weight="bold"),
        ).grid(row=0, column=0, padx=(12, 6), pady=(10, 6))

        labels = [b["label"] for b in self.builds_list] or ["(Nenhuma build .xml encontrada)"]
        self.combo_builds = ctk.CTkComboBox(
            card_build,
            values=labels,
            command=self._on_build_selected,
        )
        self.combo_builds.grid(row=0, column=1, padx=4, pady=(10, 6), sticky="ew")

        self.btn_reload_builds = ctk.CTkButton(
            card_build,
            text="↻",
            width=34,
            command=self.refresh_builds_list,
        )
        self.btn_reload_builds.grid(row=0, column=2, padx=(4, 10), pady=(10, 6))

        # Importar código pobb.in ou arquivo XML
        row_imp = ctk.CTkFrame(card_build, fg_color="transparent")
        row_imp.grid(row=1, column=0, columnspan=3, padx=10, pady=(0, 10), sticky="ew")
        row_imp.grid_columnconfigure(0, weight=1)

        self.entry_pob_code = ctk.CTkEntry(
            row_imp,
            placeholder_text="Ou cole aqui um link pobb.in / código de compartilhamento do PoB2...",
            height=28,
        )
        self.entry_pob_code.grid(row=0, column=0, padx=(2, 6), sticky="ew")

        self.btn_import_code = ctk.CTkButton(
            row_imp,
            text="Carregar Link/Código",
            width=142,
            height=28,
            fg_color="#0f766e",
            hover_color="#115e59",
            command=self.load_from_code_entry,
        )
        self.btn_import_code.grid(row=0, column=1)

        # Card Resumo do Personagem Carregado
        self.card_char = ctk.CTkFrame(self, fg_color="#111827", border_width=1, border_color="#334155")
        self.card_char.grid(row=2, column=0, padx=14, pady=6, sticky="ew")
        self.card_char.grid_columnconfigure(0, weight=1)

        self.label_char_title = ctk.CTkLabel(
            self.card_char,
            text="Personagem: —",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#38bdf8",
            anchor="w",
        )
        self.label_char_title.grid(row=0, column=0, padx=12, pady=(8, 2), sticky="w")

        self.label_char_stats = ctk.CTkLabel(
            self.card_char,
            text="Full DPS: —  |  EHP: —  |  Life: —  |  ES: —",
            font=ctk.CTkFont(size=12),
            text_color="#e2e8f0",
            anchor="w",
        )
        self.label_char_stats.grid(row=1, column=0, padx=12, pady=(0, 8), sticky="w")

        # Card Opções
        card_opts = ctk.CTkFrame(self)
        card_opts.grid(row=3, column=0, padx=14, pady=6, sticky="ew")
        card_opts.grid_columnconfigure(1, weight=1)

        self.var_hotkey_enabled = ctk.BooleanVar(value=bool(self.cfg.get("hotkey_enabled", True)))
        self.switch_hotkey = ctk.CTkSwitch(
            card_opts,
            text=f"Atalho global ativo ({format_hotkey_display(self.current_hotkey)})",
            variable=self.var_hotkey_enabled,
            command=self._save_prefs,
            font=ctk.CTkFont(size=12, weight="bold"),
        )
        self.switch_hotkey.grid(row=0, column=0, columnspan=2, padx=12, pady=(10, 6), sticky="w")

        # Seletor de Atalho Personalizado
        ctk.CTkLabel(
            card_opts,
            text="Atalho:",
            font=ctk.CTkFont(size=12, weight="bold"),
        ).grid(row=1, column=0, padx=(12, 8), pady=(0, 8), sticky="w")

        row_hk = ctk.CTkFrame(card_opts, fg_color="transparent")
        row_hk.grid(row=1, column=1, padx=(0, 12), pady=(0, 8), sticky="ew")
        row_hk.grid_columnconfigure(0, weight=1)

        self.btn_hotkey_capture = ctk.CTkButton(
            row_hk,
            text=format_hotkey_display(self.current_hotkey),
            height=28,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color="#1e293b",
            hover_color="#334155",
            border_width=1,
            border_color="#38bdf8",
            command=self.start_hotkey_capture,
        )
        self.btn_hotkey_capture.grid(row=0, column=0, padx=(0, 6), sticky="ew")

        self.btn_hotkey_reset = ctk.CTkButton(
            row_hk,
            text="Padrão (.)",
            width=96,
            height=28,
            font=ctk.CTkFont(size=11),
            fg_color="#334155",
            hover_color="#475569",
            command=self.reset_default_hotkey,
        )
        self.btn_hotkey_reset.grid(row=0, column=1)

        self.var_allow_outside = ctk.BooleanVar(value=bool(self.cfg.get("allow_outside_poe", True)))
        ctk.CTkSwitch(
            card_opts,
            text="Também comparar itens copiados fora do jogo (ex: site de Trade)",
            variable=self.var_allow_outside,
            command=self._save_prefs,
            font=ctk.CTkFont(size=12),
        ).grid(row=2, column=0, columnspan=2, padx=12, pady=(0, 8), sticky="w")

        ctk.CTkLabel(
            card_opts,
            text="Estilo do Popup:",
            font=ctk.CTkFont(size=12, weight="bold"),
        ).grid(row=3, column=0, padx=(12, 8), pady=(0, 10), sticky="w")

        self.seg_mode = ctk.CTkSegmentedButton(
            card_opts,
            values=["Completo (igual PoB)", "Compacto (DPS + EHP)"],
            command=self._on_mode_changed,
        )
        self.seg_mode.set(
            "Compacto (DPS + EHP)" if self.cfg.get("display_mode") == "compact" else "Completo (igual PoB)"
        )
        self.seg_mode.grid(row=3, column=1, padx=(0, 12), pady=(0, 10), sticky="ew")

        # Ação de teste
        row_actions = ctk.CTkFrame(self, fg_color="transparent")
        row_actions.grid(row=4, column=0, padx=14, pady=(6, 6), sticky="ew")
        row_actions.grid_columnconfigure(0, weight=1)

        self.btn_test_clip = ctk.CTkButton(
            row_actions,
            text="🧪 Testar Item da Área de Transf.",
            height=36,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color="#2563eb",
            hover_color="#1d4ed8",
            command=self.test_from_clipboard,
        )
        self.btn_test_clip.grid(row=0, column=0, sticky="ew")

        # Instruções de uso
        self.label_help = ctk.CTkLabel(
            self,
            text=self._build_help_text(),
            font=ctk.CTkFont(size=11),
            text_color="#94a3b8",
            justify="left",
            anchor="w",
        )
        self.label_help.grid(row=5, column=0, padx=16, pady=(4, 12), sticky="ew")

    def _build_help_text(self):
        hk = format_hotkey_display(self.current_hotkey)
        return (
            "Como usar no PoE2:\n"
            "1. Selecione sua build acima (recarrega sozinho quando você salvar no PoB2).\n"
            f"2. No jogo, passe o mouse em qualquer item e aperte [{hk}].\n"
            "3. O tooltip aparece ao lado do mouse sem tirar o foco do jogo!"
        )

    def _refresh_hotkey_labels(self):
        hk = format_hotkey_display(self.current_hotkey)
        self.label_header_title.configure(text=f"⚔ PoB2 Item Comparator ({hk})")
        self.switch_hotkey.configure(text=f"Atalho global ativo ({hk})")
        self.btn_hotkey_capture.configure(
            text=hk,
            fg_color="#1e293b",
            border_color="#38bdf8",
        )
        self.label_help.configure(text=self._build_help_text())

    def _save_prefs(self):
        self.cfg["pob_dir"] = self.pob_dir
        self.cfg["builds_dir"] = self.builds_dir
        self.cfg["hotkey"] = self.current_hotkey
        self.cfg["hotkey_enabled"] = bool(self.var_hotkey_enabled.get())
        self.cfg["allow_outside_poe"] = bool(self.var_allow_outside.get())
        save_comparator_config(self.cfg)

    def _on_mode_changed(self, value):
        self.cfg["display_mode"] = "compact" if "Compacto" in value else "full"
        self._save_prefs()

    def _start_engine_warmup(self):
        def _after_init(res):
            if not res.get("ok"):
                err = res.get("error", "Falha ao inicializar PoB2")
                self.after(0, lambda e=err: self.label_engine_status.configure(text=f"❌ {e}", text_color="#ef4444"))
                return

            self.after(0, lambda: self.label_engine_status.configure(
                text="🟢 Motor PoB2 aquecido — carregando build...",
                text_color="#22c55e",
            ))

            # Carrega a última build usada (ou a mais recente de Documentos)
            target_path = self.cfg.get("selected_build_path", "")
            if not target_path or not os.path.isfile(target_path):
                if self.builds_list:
                    target_path = self.builds_list[0]["path"]

            if target_path and os.path.isfile(target_path):
                for b in self.builds_list:
                    if os.path.normcase(b["path"]) == os.path.normcase(target_path):
                        self.after(0, lambda lbl=b["label"]: self.combo_builds.set(lbl))
                        break
                self.worker.submit("load_file", target_path, self._on_build_loaded_async)
            else:
                self.after(0, lambda: self.label_engine_status.configure(
                    text="🟡 Motor PoB2 pronto — selecione ou cole uma build acima.",
                    text_color="#f59e0b",
                ))

        self.worker.submit("init", None, _after_init)

    def _on_build_loaded_async(self, res):
        self.after(0, lambda r=res: self._apply_build_loaded(r))

    def _apply_build_loaded(self, res):
        if not res.get("ok"):
            self.label_engine_status.configure(
                text=f"❌ Erro na build: {res.get('error', '')}",
                text_color="#ef4444",
            )
            return

        name = res.get("build_name", "Build")
        cls = res.get("class_name") or "Personagem"
        lvl = int(res.get("character_level", 0))
        skill = res.get("main_skill") or "—"
        full_dps = float(res.get("full_dps") or 0.0)
        comb_dps = float(res.get("combined_dps") or 0.0)
        dps_val = full_dps if full_dps > 0 else comb_dps
        dps_lbl = "Full DPS" if full_dps > 0 else "Combined DPS"
        ehp = float(res.get("total_ehp") or 0.0)
        life = float(res.get("life") or 0.0)
        es = float(res.get("energy_shield") or 0.0)

        self.label_engine_status.configure(
            text=f"🟢 Pronto! Aperte {format_hotkey_display(self.current_hotkey)} em cima de qualquer item no PoE2.",
            text_color="#22c55e",
        )
        self.label_char_title.configure(text=f"{name}  •  {cls} Lvl {lvl}  •  {skill}")
        self.label_char_stats.configure(
            text=f"{dps_lbl}: {dps_val:,.0f}   |   EHP: {ehp:,.0f}   |   Life: {life:,.0f}   |   ES: {es:,.0f}"
        )

    def refresh_builds_list(self):
        self.builds_list = list_pob2_builds(self.builds_dir)
        labels = [b["label"] for b in self.builds_list] or ["(Nenhuma build .xml encontrada)"]
        self.combo_builds.configure(values=labels)
        if self.builds_list:
            self.combo_builds.set(self.builds_list[0]["label"])
            self._on_build_selected(self.builds_list[0]["label"])

    def _on_build_selected(self, label):
        for b in self.builds_list:
            if b["label"] == label:
                self.cfg["selected_build_path"] = b["path"]
                self._save_prefs()
                self.label_engine_status.configure(
                    text=f"⏳ Carregando '{label}' no PoB2...",
                    text_color="#f59e0b",
                )
                self.worker.submit("load_file", b["path"], self._on_build_loaded_async)
                return

    def load_from_code_entry(self):
        code = self.entry_pob_code.get().strip()
        if not code:
            return
        self.label_engine_status.configure(
            text="⏳ Decodificando e carregando build...",
            text_color="#f59e0b",
        )
        self.worker.submit("load_code", {"code": code, "name": "Build Importada"}, self._on_build_loaded_async)

    def browse_pob_dir(self):
        folder = filedialog.askdirectory(title="Selecione a pasta de instalação do Path of Building Community (PoE2)")
        if not folder:
            return
        self.pob_dir = folder
        self._save_prefs()
        self.label_engine_status.configure(text="⏳ Reinicializando motor PoB2...", text_color="#f59e0b")
        self.worker.submit(
            "reinit",
            {"pob_dir": self.pob_dir, "builds_dir": self.builds_dir},
            lambda r: self._start_engine_warmup() if r.get("ok") else self.after(
                0, lambda err=r.get("error"): self.label_engine_status.configure(text=f"❌ {err}", text_color="#ef4444")
            ),
        )

    # --- ATALHO GLOBAL CONFIGURÁVEL (PADRÃO: '.') ---
    def _unregister_hotkey(self):
        if self._hotkey_poller is not None:
            try:
                self._hotkey_poller.stop()
            except Exception:
                pass
            self._hotkey_poller = None
        if self._registered_hotkey_handle is not None:
            try:
                keyboard.remove_hotkey(self._registered_hotkey_handle)
            except Exception:
                pass
            self._registered_hotkey_handle = None

    def _register_hotkey(self, hotkey_str):
        self._unregister_hotkey()
        norm = normalize_hotkey(hotkey_str)
        req_mods, trig_vks = parse_hotkey_to_vks(norm)
        if trig_vks:
            self.current_hotkey = norm
            self._hotkey_poller = Win32HotkeyPoller(
                req_mods=req_mods,
                trigger_vks=trig_vks,
                callback=self._on_compare_hotkey_triggered,
                debounce_seconds=0.30,
                poll_interval=0.015,
                is_enabled_fn=lambda: (not self._capturing_hotkey) and bool(self.var_hotkey_enabled.get()),
                name="pob-standalone-hotkey",
            )
            self._hotkey_poller.start()
            return True
        try:
            self._registered_hotkey_handle = keyboard.add_hotkey(norm, self._on_compare_hotkey_triggered)
            self.current_hotkey = norm
            return True
        except Exception as e:
            self.label_engine_status.configure(
                text=f"⚠ Erro ao registrar atalho '{format_hotkey_display(norm)}': {e}",
                text_color="#ef4444",
            )
            return False

    def start_hotkey_capture(self):
        """Permite ao usuário pressionar sua própria combinação de teclas (ESC cancela)."""
        if self._capturing_hotkey:
            self._cancel_hotkey_capture()
            return

        self._capturing_hotkey = True
        self._unregister_hotkey()
        self.btn_hotkey_capture.configure(
            text="Pressione o novo atalho... (ESC cancela)",
            fg_color="#7c2d12",
            border_color="#f59e0b",
        )

        def _on_key_event(event):
            if not self._capturing_hotkey or event.event_type != "down":
                return
            name = (event.name or "").strip().lower()
            if not name:
                return

            if name in ("esc", "escape"):
                self.after(0, self._cancel_hotkey_capture)
                return

            if name in MODIFIER_KEYS:
                held = self._get_held_modifiers()
                if held:
                    preview = " + ".join(m.capitalize() for m in held) + " + ..."
                    self.after(0, lambda p=preview: self.btn_hotkey_capture.configure(text=p))
                return

            held = self._get_held_modifiers()
            candidate = normalize_hotkey("+".join(held + [name]))
            self.after(0, lambda c=candidate: self._finish_hotkey_capture(c))

        self._capture_hook = keyboard.hook(_on_key_event)
        self._capture_timeout_id = self.after(CAPTURE_HOOK_TIMEOUT_MS, self._cancel_hotkey_capture)

    @staticmethod
    def _get_held_modifiers():
        mods = []
        for mod_name, vk_code in (
            ("ctrl", VK_CONTROL),
            ("alt", VK_MENU),
            ("shift", VK_SHIFT),
        ):
            if is_vk_pressed(vk_code):
                mods.append(mod_name)
        return mods

    def _stop_capture_hook(self):
        self._capturing_hotkey = False
        if self._capture_timeout_id is not None:
            try:
                self.after_cancel(self._capture_timeout_id)
            except Exception:
                pass
            self._capture_timeout_id = None
        if self._capture_hook is not None:
            try:
                keyboard.unhook(self._capture_hook)
            except Exception:
                pass
            self._capture_hook = None

    def _cancel_hotkey_capture(self):
        self._stop_capture_hook()
        self._register_hotkey(self.current_hotkey)
        self._refresh_hotkey_labels()

    def _finish_hotkey_capture(self, candidate):
        self._stop_capture_hook()
        if candidate in FORBIDDEN_HOTKEYS:
            self._register_hotkey(self.current_hotkey)
            self._refresh_hotkey_labels()
            self.label_engine_status.configure(
                text="⚠ Evite Ctrl+C / ESC como atalho (conflito com PoE2/Windows).",
                text_color="#f59e0b",
            )
            return

        if self._register_hotkey(candidate):
            self._save_prefs()
            self._refresh_hotkey_labels()
            self.label_engine_status.configure(
                text=f"🟢 Atalho atualizado para {format_hotkey_display(self.current_hotkey)}!",
                text_color="#22c55e",
            )
        else:
            self._register_hotkey(self.current_hotkey)
            self._refresh_hotkey_labels()

    def reset_default_hotkey(self):
        if self._capturing_hotkey:
            self._stop_capture_hook()
        if self._register_hotkey(DEFAULT_HOTKEY):
            self._save_prefs()
            self._refresh_hotkey_labels()
            self.label_engine_status.configure(
                text=f"🟢 Atalho restaurado para {format_hotkey_display(DEFAULT_HOTKEY)}.",
                text_color="#22c55e",
            )

    def _on_compare_hotkey_triggered(self):
        if self._capturing_hotkey or not self.var_hotkey_enabled.get():
            return
        now = time.monotonic()
        with self._compare_lock:
            if self._compare_inflight:
                if (now - self._compare_inflight_since) < COMPARE_WATCHDOG_SECONDS:
                    return
            self._compare_inflight = True
            self._compare_inflight_since = now
            self._compare_gen += 1
            my_gen = self._compare_gen

        try:
            cursor_pos = get_cursor_pos()
        except Exception:
            cursor_pos = (0, 0)
        threading.Thread(
            target=self._capture_and_compare_worker,
            args=(cursor_pos, my_gen),
            daemon=True,
        ).start()

    def _capture_and_compare_worker(self, cursor_pos, gen):
        try:
            poe_focused = is_poe_window_focused()
            if poe_focused:
                item_text = copy_hovered_poe_item(timeout=0.38, restore_previous=True)
                with self._compare_lock:
                    if self._compare_gen != gen:
                        return
                if not item_text:
                    hk_disp = format_hotkey_display(self.current_hotkey)
                    self.after(0, lambda pos=cursor_pos, hk=hk_disp: self.overlay.show_message(
                        "PoB2 Item Comparator",
                        f"Nenhum item detectado sob o mouse.\nPasse o cursor sobre um item e aperte {hk}.",
                        color="#f59e0b",
                        cursor_pos=pos,
                        duration_ms=2600,
                    ))
                    return
            else:
                if not self.var_allow_outside.get():
                    return
                item_text = get_clipboard_text()
                if not looks_like_poe_item(item_text):
                    return

            with self._compare_lock:
                if self._compare_gen != gen:
                    return
            self._dispatch_comparison(item_text, cursor_pos)
        finally:
            with self._compare_lock:
                if self._compare_gen == gen:
                    self._compare_inflight = False

    def test_from_clipboard(self):
        cursor_pos = get_cursor_pos()
        item_text = get_clipboard_text()
        if not looks_like_poe_item(item_text):
            # Usa a luva de exemplo se o clipboard não tiver um item
            item_text = (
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
        self._dispatch_comparison(item_text, cursor_pos)

    def _dispatch_comparison(self, item_text, cursor_pos):
        self._active_compare_seq += 1
        req_seq = self._active_compare_seq
        hide_s = int(self.cfg.get("auto_hide_seconds", 14))

        if is_waystone_item(item_text):
            build_prof = load_pob_build_defensive_profile(self.cfg.get("selected_build_path", ""))
            ws_res = analyze_waystone(item_text, build_profile=build_prof)
            if ws_res:
                self.after(
                    0,
                    lambda r=ws_res, p=cursor_pos, hs=hide_s: self.overlay.show_waystone_analysis(
                        r, cursor_pos=p, auto_hide_seconds=hs
                    ),
                )
                return

        t0 = time.perf_counter()

        def _done(res):
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            mode = self.cfg.get("display_mode", "full")

            def _render_pob():
                if req_seq != self._active_compare_seq:
                    return
                self._show_result(res, mode, cursor_pos, hide_s, elapsed_ms)

            self.after(0, _render_pob)

        self.worker.submit("compare", item_text, _done)

    def _show_result(self, result, mode, cursor_pos, hide_seconds, elapsed_ms):
        self.overlay.show_comparison(
            result,
            display_mode=mode,
            cursor_pos=cursor_pos,
            auto_hide_seconds=hide_seconds,
        )
        if result.get("ok"):
            item_name = result.get("item", {}).get("name", "Item")
            self.label_engine_status.configure(
                text=f"🟢 Comparado: {item_name} ({elapsed_ms:.0f} ms)",
                text_color="#22c55e",
            )

    def on_closing(self):
        self._stop_capture_hook()
        self._unregister_hotkey()
        self.overlay.hide_overlay()
        self.worker.shutdown()
        self.destroy()
        sys.exit(0)


if __name__ == "__main__":
    app = PoBComparatorApp()
    app.mainloop()
