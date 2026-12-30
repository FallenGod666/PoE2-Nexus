"""
PoE2 Nexus — 100% GGG ToS-Safe Companion Hub for Path of Exile 2.

Desktop Hub Shell (CustomTkinter) integrating:
- Build Architect (Lvl 1 -> 100, 60 FPS Official Passive Tree, PoB2-Verified Gems, Twink & Regex)
- Farm Hub Live (Div/h via poe.ninja) & Deterministic 9x9 Vaal Temple Solver
- Nexus Lab: Multi-Slot Budget Optimizer ("I have X Divines") & Passive Client.txt Co-Pilot
- Instant PoB2 Item Comparator & Waystone Danger Analyzer (`.` hotkey)
- Trade2 + PoB2 Upgrade Finder & 1-Click PoB2 / Exiled Exchange 2 Companion Installer

Strictly ToS-Safe: zero memory reading, zero pixel scanning, zero gameplay automation.
"""

from __future__ import annotations

import copy
import json
import multiprocessing
import os
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox
import webbrowser

import customtkinter as ctk

try:
    from app_paths import (
        DEFAULT_BUILD_URL,
        DEFAULT_PRESET_NAME,
        auto_fit_window,
        get_config_path,
    )
    from companion_tools import is_poe2_game_running, launch_poe2_game
    from companion_tools_app import CompanionToolsWindow
    from pob_overlay_app import (
        PoB2IntegrationService,
        PoB2IntegrationWindow,
        ensure_pob2_profile_config,
        format_hotkey_display,
        make_default_pob2_profile_config,
    )
    from updater import (
        apply_update_and_restart,
        check_for_update,
        download_update,
    )
    from upgrade_finder_app import UpgradeFinderWindow
    from version import (
        APP_NAME,
        APP_VERSION,
        GITHUB_ISSUES_URL,
        GITHUB_REPO_URL,
        SUPPORT_LINKS,
        SUPPORT_URL,
    )
except ImportError:
    from execution.app_paths import (
        DEFAULT_BUILD_URL,
        DEFAULT_PRESET_NAME,
        auto_fit_window,
        get_config_path,
    )
    from execution.companion_tools import is_poe2_game_running, launch_poe2_game
    from execution.companion_tools_app import CompanionToolsWindow
    from execution.pob_overlay_app import (
        PoB2IntegrationService,
        PoB2IntegrationWindow,
        ensure_pob2_profile_config,
        format_hotkey_display,
        make_default_pob2_profile_config,
    )
    from execution.updater import (
        apply_update_and_restart,
        check_for_update,
        download_update,
    )
    from execution.upgrade_finder_app import UpgradeFinderWindow
    from execution.version import (
        APP_NAME,
        APP_VERSION,
        GITHUB_ISSUES_URL,
        GITHUB_REPO_URL,
        SUPPORT_LINKS,
        SUPPORT_URL,
    )

try:
    from farm_hub_bridge import get_farm_hub_controller
except ImportError:
    try:
        from execution.farm_hub_bridge import get_farm_hub_controller
    except ImportError:
        get_farm_hub_controller = None

try:
    from v3_lab_bridge import get_v3_lab_controller
except ImportError:
    try:
        from execution.v3_lab_bridge import get_v3_lab_controller
    except ImportError:
        get_v3_lab_controller = None

try:
    from build_architect_bridge import get_build_architect_controller
except ImportError:
    try:
        from execution.build_architect_bridge import get_build_architect_controller
    except ImportError:
        get_build_architect_controller = None

try:
    from workbench_bridge import get_workbench_controller
except ImportError:
    try:
        from execution.workbench_bridge import get_workbench_controller
    except ImportError:
        get_workbench_controller = None

try:
    from nexus_shell_bridge import get_nexus_shell_controller
except ImportError:
    try:
        from execution.nexus_shell_bridge import get_nexus_shell_controller
    except ImportError:
        get_nexus_shell_controller = None


CONFIG_FILE = get_config_path()


class PoE2NexusGUI(ctk.CTk):
    def __init__(self):
        super().__init__()

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")

        self.title(f"{APP_NAME} v{APP_VERSION}")
        self.configure(fg_color="#090d16")
        self.resizable(True, True)
        self.minsize(780, 560)
        self._apply_window_icon()

        self.pending_update_info = None
        self._updating_now = False
        self.pob2_window = None
        self.upgrade_finder_window = None
        self.companion_tools_window = None

        self._farm_hub_opening = False
        self._farm_hub_poll_after_id = None
        self._v3_lab_opening = False
        self._v3_lab_closing = False
        self._v3_lab_poll_after_id = None
        self._build_architect_opening = False
        self._workbench_opening = False
        self._nexus_shell_opening = False
        self._poe2_launching_until = 0.0
        self._initial_fit_done = False

        self.pob2_service = PoB2IntegrationService(
            self, on_state_changed=self._on_pob2_state_changed
        )
        self.config: dict = self.load_config()

        self.protocol("WM_DELETE_WINDOW", self.on_closing)

        # Grid: Row 0 Update Banner, Row 1 Top Bar, Row 2 Main 2-Col Dashboard, Row 3 Footer
        self.grid_columnconfigure(0, weight=5)
        self.grid_columnconfigure(1, weight=7)
        self.grid_rowconfigure(2, weight=1)

        self._build_update_banner()
        self._build_top_bar()
        self._build_left_dashboard()
        self._build_right_hubs()
        self._build_footer()

        self._apply_preset_to_ui()
        self.after(200, self._sync_pob2_with_active_profile)
        self.after(600, self._poll_farm_hub_status)
        self.after(800, self._poll_v3_lab_status)
        self.after(900, self._poll_poe2_game_state)
        self.after(1200, self._check_updates_async)
        self.after(120, self._fit_initial_window)

    # ------------------------------------------------------------------
    # ASSETS & WINDOW HELPERS
    # ------------------------------------------------------------------
    def _resolve_bundle_asset(self, *rel_parts):
        bases = []
        if getattr(sys, "frozen", False):
            meipass = getattr(sys, "_MEIPASS", None)
            if meipass:
                bases.append(meipass)
            bases.append(os.path.dirname(sys.executable))
        bases.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        for base in bases:
            candidate = os.path.join(base, *rel_parts)
            if os.path.isfile(candidate):
                return candidate
        return None

    def _apply_window_icon(self):
        try:
            ico_path = self._resolve_bundle_asset("icon.ico")
            if ico_path:
                self.iconbitmap(ico_path)
        except Exception:
            pass

    def _load_brand_logo_image(self, size=(28, 28)):
        try:
            from PIL import Image

            png_path = self._resolve_bundle_asset("assets", "poe2_nexus_icon.png")
            if not png_path:
                return None
            img = Image.open(png_path).convert("RGBA")
            return ctk.CTkImage(light_image=img, dark_image=img, size=size)
        except Exception:
            return None

    def _fit_initial_window(self):
        if self._initial_fit_done:
            return
        self._initial_fit_done = True
        auto_fit_window(self, min_w=1040, min_h=660, pad_w=28, pad_h=28, center=True)

    # ------------------------------------------------------------------
    # CONFIG & MULTI-PROFILE PERSISTENCE
    # ------------------------------------------------------------------
    def _make_empty_preset(self):
        return {
            "url": DEFAULT_BUILD_URL,
            "pob2": make_default_pob2_profile_config(),
        }

    def load_config(self):
        default_cfg = {
            "active_preset": "Meu Personagem",
            "pob2_settings": {"pob_dir": "", "builds_dir": ""},
            "presets": {
                "Meu Personagem": self._make_empty_preset(),
            },
        }
        if os.path.isfile(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict) and isinstance(loaded.get("presets"), dict):
                    presets = loaded["presets"]
                    if not presets:
                        presets["Meu Personagem"] = self._make_empty_preset()
                    # Ensure every preset has url and pob2 structure
                    for pname, pdata in list(presets.items()):
                        if not isinstance(pdata, dict):
                            presets[pname] = self._make_empty_preset()
                            continue
                        pdata.setdefault("url", DEFAULT_BUILD_URL)
                        pdata["pob2"] = ensure_pob2_profile_config(pdata.get("pob2"))
                    active = loaded.get("active_preset")
                    if not active or active not in presets:
                        active = next(iter(presets.keys()))
                    loaded["active_preset"] = active
                    loaded.setdefault("pob2_settings", {"pob_dir": "", "builds_dir": ""})
                    return loaded
            except Exception:
                pass
        self._write_config_dict(default_cfg)
        return default_cfg

    def _write_config_dict(self, cfg_dict):
        try:
            os.makedirs(os.path.dirname(CONFIG_FILE), exist_ok=True)
            tmp_path = CONFIG_FILE + ".tmp"
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(cfg_dict, f, indent=2, ensure_ascii=False)
            os.replace(tmp_path, CONFIG_FILE)
            return True
        except Exception:
            return False

    def _write_config_file(self):
        return self._write_config_dict(self.config)

    def _get_active_profile_name(self):
        return str(self.config.get("active_preset") or "Meu Personagem")

    def get_current_preset_data(self):
        active = self._get_active_profile_name()
        presets = self.config.setdefault("presets", {})
        if active not in presets:
            presets[active] = self._make_empty_preset()
        return presets[active]

    def _set_status(self, text: str, color: str = "#94a3b8"):
        try:
            self.status_label.configure(text=text, text_color=color)
        except Exception:
            pass

    # ------------------------------------------------------------------
    # UI BUILDERS
    # ------------------------------------------------------------------
    def _build_update_banner(self):
        self.frame_update_banner = ctk.CTkFrame(
            self,
            fg_color="#172554",
            border_width=1,
            border_color="#38bdf8",
            corner_radius=10,
        )
        self.frame_update_banner.grid_columnconfigure(0, weight=1)

        self.label_update_msg = ctk.CTkLabel(
            self.frame_update_banner,
            text="",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#f8fafc",
            anchor="w",
        )
        self.label_update_msg.grid(row=0, column=0, padx=(14, 10), pady=8, sticky="ew")

        self.btn_update_now = ctk.CTkButton(
            self.frame_update_banner,
            text="Atualizar Agora",
            width=128,
            height=28,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color="#d97706",
            hover_color="#b45309",
            command=self._start_update_download,
        )
        self.btn_update_now.grid(row=0, column=1, padx=(0, 12), pady=6)

    def _build_top_bar(self):
        self.frame_top = ctk.CTkFrame(
            self,
            fg_color="#111827",
            corner_radius=12,
            border_width=1,
            border_color="#1e2d44",
        )
        self.frame_top.grid(row=1, column=0, columnspan=2, padx=14, pady=(12, 0), sticky="ew")
        self.frame_top.grid_columnconfigure(2, weight=1)

        self._brand_logo_img = self._load_brand_logo_image(size=(28, 28))
        if self._brand_logo_img is not None:
            ctk.CTkLabel(
                self.frame_top,
                text=f"  {APP_NAME}",
                image=self._brand_logo_img,
                compound="left",
                font=ctk.CTkFont(size=16, weight="bold"),
                text_color="#f8fafc",
            ).grid(row=0, column=0, padx=(14, 10), pady=9, sticky="w")
        else:
            ctk.CTkLabel(
                self.frame_top,
                text=f"⚡ {APP_NAME}",
                font=ctk.CTkFont(size=16, weight="bold"),
                text_color="#f8fafc",
            ).grid(row=0, column=0, padx=(14, 10), pady=9, sticky="w")

        ctk.CTkLabel(
            self.frame_top,
            text="PERFIL:",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color="#94a3b8",
        ).grid(row=0, column=1, padx=(2, 4), pady=9)

        self.preset_list = list(self.config["presets"].keys())
        self.combo_presets = ctk.CTkComboBox(
            self.frame_top,
            values=self.preset_list,
            width=185,
            height=30,
            command=self._on_preset_selected,
            fg_color="#0f172a",
            border_color="#334155",
            button_color="#1e293b",
            button_hover_color="#334155",
        )
        self.combo_presets.grid(row=0, column=2, padx=(2, 6), pady=9, sticky="w")

        btn_row = ctk.CTkFrame(self.frame_top, fg_color="transparent")
        btn_row.grid(row=0, column=3, padx=(4, 12), pady=8, sticky="e")

        ctk.CTkButton(
            btn_row,
            text="+ Novo",
            width=66,
            height=30,
            corner_radius=8,
            fg_color="#15803d",
            hover_color="#166534",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._add_preset,
        ).pack(side="left", padx=3)

        ctk.CTkButton(
            btn_row,
            text="Renomear",
            width=76,
            height=30,
            corner_radius=8,
            fg_color="#1e293b",
            hover_color="#334155",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self._rename_preset,
        ).pack(side="left", padx=3)

        ctk.CTkButton(
            btn_row,
            text="Excluir",
            width=62,
            height=30,
            corner_radius=8,
            fg_color="#7f1d1d",
            hover_color="#991b1b",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self._delete_preset,
        ).pack(side="left", padx=(3, 10))

        self.btn_pob2 = ctk.CTkButton(
            btn_row,
            text="⚔ Integrar com PoB2",
            height=30,
            corner_radius=8,
            fg_color="#4f46e5",
            hover_color="#4338ca",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self.open_pob2_integration,
        )
        self.btn_pob2.pack(side="left", padx=3)

        self.btn_upgrade_finder = ctk.CTkButton(
            btn_row,
            text="🔍 Procurar Upgrades",
            height=30,
            corner_radius=8,
            fg_color="#0f766e",
            hover_color="#115e59",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self.open_upgrade_finder,
        )
        self.btn_upgrade_finder.pack(side="left", padx=3)

        self.btn_companion_tools = ctk.CTkButton(
            btn_row,
            text="📦 PoB2 & EE2",
            height=30,
            corner_radius=8,
            fg_color="#1e293b",
            hover_color="#334155",
            border_width=1,
            border_color="#475569",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self.open_companion_tools,
        )
        self.btn_companion_tools.pack(side="left", padx=(3, 0))

    def _build_left_dashboard(self):
        self.frame_left = ctk.CTkFrame(
            self,
            fg_color="#111827",
            corner_radius=12,
            border_width=1,
            border_color="#1e2d44",
        )
        self.frame_left.grid(row=2, column=0, padx=(14, 7), pady=12, sticky="nsew")
        self.frame_left.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            self.frame_left,
            text="🛡️ Central PoE2 Nexus",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color="#f8fafc",
        ).grid(row=0, column=0, padx=16, pady=(14, 6), sticky="w")

        # Badge 100% GGG ToS-Safe
        tos_pill = ctk.CTkFrame(
            self.frame_left,
            fg_color="#062e23",
            corner_radius=8,
            border_width=1,
            border_color="#059669",
        )
        tos_pill.grid(row=1, column=0, padx=16, pady=(0, 10), sticky="ew")
        ctk.CTkLabel(
            tos_pill,
            text="✅ 100% GGG ToS-Safe • Zero memória • Zero automação",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color="#34d399",
        ).pack(padx=10, pady=6)

        # Card 1: Comparador Instantâneo PoB2 & Waystones
        pob_card = ctk.CTkFrame(
            self.frame_left,
            fg_color="#0d1424",
            corner_radius=10,
            border_width=1,
            border_color="#312e81",
        )
        pob_card.grid(row=2, column=0, padx=16, pady=(0, 10), sticky="ew")
        pob_card.grid_columnconfigure(0, weight=1)

        pob_hdr = ctk.CTkFrame(pob_card, fg_color="transparent")
        pob_hdr.pack(fill="x", padx=12, pady=(10, 4))
        ctk.CTkLabel(
            pob_hdr,
            text="⚖️ Comparador PoB2 & Waystones",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color="#c7d2fe",
        ).pack(side="left")

        self.label_pob_status_badge = ctk.CTkLabel(
            pob_hdr,
            text="Inativo",
            font=ctk.CTkFont(size=10, weight="bold"),
            fg_color="#1e293b",
            text_color="#94a3b8",
            corner_radius=6,
            padx=8,
            pady=2,
        )
        self.label_pob_status_badge.pack(side="right")

        self.label_pob_build_summary = ctk.CTkLabel(
            pob_card,
            text="Nenhuma build PoB2 vinculada ainda. Clique abaixo para selecionar seu XML.",
            font=ctk.CTkFont(size=11),
            text_color="#cbd5e1",
            justify="left",
            wraplength=340,
            anchor="w",
        )
        self.label_pob_build_summary.pack(fill="x", padx=12, pady=(2, 6))

        ctk.CTkLabel(
            pob_card,
            text="💡 No jogo, aponte para um Item ou Waystone e aperte [ . ] para simular +Full DPS, +EHP e mods letais.",
            font=ctk.CTkFont(size=11),
            text_color="#94a3b8",
            justify="left",
            wraplength=340,
            anchor="w",
        ).pack(fill="x", padx=12, pady=(0, 8))

        pob_btns = ctk.CTkFrame(pob_card, fg_color="transparent")
        pob_btns.pack(fill="x", padx=12, pady=(0, 10))
        pob_btns.grid_columnconfigure(0, weight=1)
        pob_btns.grid_columnconfigure(1, weight=1)

        ctk.CTkButton(
            pob_btns,
            text="⚙️ Configurar PoB2",
            height=32,
            corner_radius=8,
            fg_color="#4f46e5",
            hover_color="#4338ca",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self.open_pob2_integration,
        ).grid(row=0, column=0, padx=(0, 4), sticky="ew")

        ctk.CTkButton(
            pob_btns,
            text="🔍 Buscar Upgrades",
            height=32,
            corner_radius=8,
            fg_color="#0f766e",
            hover_color="#115e59",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self.open_upgrade_finder,
        ).grid(row=0, column=1, padx=(4, 0), sticky="ew")

        # Card 2: Link da Build (Mobalytics / Maxroll / PoE Ninja)
        url_card = ctk.CTkFrame(
            self.frame_left,
            fg_color="#0d1424",
            corner_radius=10,
            border_width=1,
            border_color="#1e2d44",
        )
        url_card.grid(row=3, column=0, padx=16, pady=(0, 10), sticky="ew")

        ctk.CTkLabel(
            url_card,
            text="🔗 Guia Externo da Build (Mobalytics / Maxroll)",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#e2e8f0",
        ).pack(anchor="w", padx=12, pady=(10, 4))

        self.entry_build_url = ctk.CTkEntry(
            url_card,
            placeholder_text="https://mobalytics.gg/poe-2/builds/...",
            height=30,
            fg_color="#090d16",
            border_color="#334155",
        )
        self.entry_build_url.pack(fill="x", padx=12, pady=(0, 8))

        url_btns = ctk.CTkFrame(url_card, fg_color="transparent")
        url_btns.pack(fill="x", padx=12, pady=(0, 10))
        url_btns.grid_columnconfigure(0, weight=1)
        url_btns.grid_columnconfigure(1, weight=1)

        ctk.CTkButton(
            url_btns,
            text="💾 Salvar Link",
            height=30,
            corner_radius=8,
            fg_color="#1e293b",
            hover_color="#334155",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self.save_build_url,
        ).grid(row=0, column=0, padx=(0, 4), sticky="ew")

        ctk.CTkButton(
            url_btns,
            text="🌐 Abrir no Navegador",
            height=30,
            corner_radius=8,
            fg_color="#1d4ed8",
            hover_color="#1e40af",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self.open_build_url,
        ).grid(row=0, column=1, padx=(4, 0), sticky="ew")

        # Botão Iniciar Path of Exile 2
        self.btn_launch_poe2 = ctk.CTkButton(
            self.frame_left,
            text="▶ Iniciar Path of Exile 2",
            height=38,
            corner_radius=9,
            fg_color="#15803d",
            hover_color="#166534",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._on_launch_poe2_clicked,
        )
        self.btn_launch_poe2.grid(row=4, column=0, padx=16, pady=(0, 10), sticky="ew")

        # Card 3: Comunidade & Apoio
        comm_card = ctk.CTkFrame(
            self.frame_left,
            fg_color="#14121f",
            corner_radius=10,
            border_width=1,
            border_color="#78350f",
        )
        comm_card.grid(row=5, column=0, padx=16, pady=(0, 14), sticky="ew")

        ctk.CTkLabel(
            comm_card,
            text="💛 PoE2 Nexus é 100% gratuito e open-source",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color="#fde68a",
        ).pack(anchor="w", padx=12, pady=(9, 6))

        ctk.CTkButton(
            comm_card,
            text="☕ Apoiar o Desenvolvimento do PoE2 Nexus",
            height=32,
            corner_radius=8,
            fg_color="#b45309",
            hover_color="#92400e",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self.open_support_dialog,
        ).pack(fill="x", padx=12, pady=(0, 6))

        comm_row = ctk.CTkFrame(comm_card, fg_color="transparent")
        comm_row.pack(fill="x", padx=12, pady=(0, 10))
        comm_row.grid_columnconfigure(0, weight=1)
        comm_row.grid_columnconfigure(1, weight=1)

        ctk.CTkButton(
            comm_row,
            text="⭐ GitHub Oficial",
            height=28,
            corner_radius=7,
            fg_color="#1e293b",
            hover_color="#334155",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=lambda: webbrowser.open(GITHUB_REPO_URL, new=2),
        ).grid(row=0, column=0, padx=(0, 4), sticky="ew")

        ctk.CTkButton(
            comm_row,
            text="💬 Sugestões / Bugs",
            height=28,
            corner_radius=7,
            fg_color="#1e293b",
            hover_color="#334155",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=lambda: webbrowser.open(GITHUB_ISSUES_URL, new=2),
        ).grid(row=0, column=1, padx=(4, 0), sticky="ew")

    def _build_right_hubs(self):
        self.frame_right = ctk.CTkFrame(
            self,
            fg_color="#111827",
            corner_radius=12,
            border_width=1,
            border_color="#1e2d44",
        )
        self.frame_right.grid(row=2, column=1, padx=(7, 14), pady=12, sticky="nsew")
        self.frame_right.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            self.frame_right,
            text="⚡ Central PoE2 Nexus (Janela Única 60 FPS)",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color="#f8fafc",
        ).grid(row=0, column=0, padx=16, pady=(14, 10), sticky="w")

        suite_card = ctk.CTkFrame(
            self.frame_right,
            fg_color="#0e1627",
            corner_radius=12,
            border_width=1,
            border_color="#4f46e5",
        )
        suite_card.grid(row=1, column=0, padx=16, pady=(0, 14), sticky="ew")

        suite_top = ctk.CTkFrame(suite_card, fg_color="transparent")
        suite_top.pack(fill="x", padx=14, pady=(12, 4))
        ctk.CTkLabel(
            suite_top,
            text="🚀 Todos os Módulos em 1 Janela",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color="#e2e8f0",
        ).pack(side="left")

        self.label_suite_badge = ctk.CTkLabel(
            suite_top,
            text="🟢 Pronto • 60 FPS",
            font=ctk.CTkFont(size=11, weight="bold"),
            fg_color="#072c24",
            text_color="#34d399",
            corner_radius=7,
            padx=10,
            pady=3,
        )
        self.label_suite_badge.pack(side="right")

        self.label_farm_hub_meta = ctk.CTkLabel(
            suite_card,
            text=(
                "Clique em qualquer módulo abaixo para abrir — ou alternar instantaneamente "
                "dentro da mesma janela, sem poluir sua barra de tarefas."
            ),
            font=ctk.CTkFont(size=11),
            text_color="#cbd5e1",
            justify="left",
            wraplength=520,
            anchor="w",
        )
        self.label_farm_hub_meta.pack(fill="x", padx=14, pady=(2, 12))

        suite_btns = ctk.CTkFrame(suite_card, fg_color="transparent")
        suite_btns.pack(fill="x", padx=14, pady=(0, 14))
        suite_btns.grid_columnconfigure(0, weight=1, uniform="pubsuite")
        suite_btns.grid_columnconfigure(1, weight=1, uniform="pubsuite")

        ctk.CTkButton(
            suite_btns,
            text="🧬 Character Workbench",
            height=42,
            corner_radius=9,
            fg_color="#7c3aed",
            hover_color="#6d28d9",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=lambda: self._launch_nexus_shell("workbench"),
        ).grid(row=0, column=0, padx=(0, 6), pady=(0, 8), sticky="ew")

        ctk.CTkButton(
            suite_btns,
            text="🔥 Farm Hub Live (Div/h)",
            height=42,
            corner_radius=9,
            fg_color="#d97706",
            hover_color="#b45309",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=lambda: self._launch_nexus_shell("farm_hub"),
        ).grid(row=0, column=1, padx=(6, 0), pady=(0, 8), sticky="ew")

        ctk.CTkButton(
            suite_btns,
            text="🏛️ Templo Vaal 9×9",
            height=42,
            corner_radius=9,
            fg_color="#9333ea",
            hover_color="#7e22ce",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=lambda: self._launch_nexus_shell("vaal_temple"),
        ).grid(row=1, column=0, padx=(0, 6), pady=(0, 8), sticky="ew")

        ctk.CTkButton(
            suite_btns,
            text="🏗️ Build Architect (1→100)",
            height=42,
            corner_radius=9,
            fg_color="#0f766e",
            hover_color="#115e59",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=lambda: self._launch_nexus_shell("build_architect"),
        ).grid(row=1, column=1, padx=(6, 0), pady=(0, 8), sticky="ew")

        ctk.CTkButton(
            suite_btns,
            text="📡 Co-Piloto (Client.txt)",
            height=42,
            corner_radius=9,
            fg_color="#0284c7",
            hover_color="#0369a1",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=lambda: self._launch_nexus_shell("copilot"),
        ).grid(row=2, column=0, padx=(0, 6), sticky="ew")

        ctk.CTkButton(
            suite_btns,
            text="📌 Mini-HUD Flutuante",
            height=42,
            corner_radius=9,
            fg_color="#1e293b",
            hover_color="#334155",
            border_width=1,
            border_color="#475569",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=lambda: self._launch_v3_lab(tab="copilot", popout_copilot=True),
        ).grid(row=2, column=1, padx=(6, 0), sticky="ew")

    def _build_footer(self):
        footer = ctk.CTkFrame(self, fg_color="#0b101d", corner_radius=0, height=30)
        footer.grid(row=3, column=0, columnspan=2, sticky="ew")
        footer.grid_columnconfigure(0, weight=1)

        self.status_label = ctk.CTkLabel(
            footer,
            text=f"Pronto — {APP_NAME} v{APP_VERSION} (100% Open-Source & GGG ToS-Safe)",
            font=ctk.CTkFont(size=11),
            text_color="#94a3b8",
            anchor="w",
        )
        self.status_label.grid(row=0, column=0, padx=14, pady=5, sticky="w")

    # ------------------------------------------------------------------
    # PROFILE MANAGEMENT
    # ------------------------------------------------------------------
    def _apply_preset_to_ui(self):
        self.preset_list = list(self.config["presets"].keys())
        active = self._get_active_profile_name()
        self.combo_presets.configure(values=self.preset_list)
        self.combo_presets.set(active)

        data = self.get_current_preset_data()
        url = str(data.get("url") or DEFAULT_BUILD_URL)
        self.entry_build_url.delete(0, "end")
        self.entry_build_url.insert(0, url)
        self._update_pob2_button()

    def _on_preset_selected(self, selected_name):
        if not selected_name or selected_name not in self.config["presets"]:
            return
        self.config["active_preset"] = selected_name
        self._write_config_file()
        self._apply_preset_to_ui()
        self._sync_pob2_with_active_profile()
        self._set_status(f"Perfil ativo alterado para '{selected_name}'.", "#38bdf8")

    def _add_preset(self):
        dialog = ctk.CTkInputDialog(
            text="Nome do novo perfil (ex.: Shaman Entangle, Assassin):",
            title=f"{APP_NAME} — Novo Perfil",
        )
        name = (dialog.get_input() or "").strip()
        if not name:
            return
        if name in self.config["presets"]:
            messagebox.showwarning("Perfil já existe", f"Já existe um perfil chamado '{name}'.")
            return
        self.config["presets"][name] = self._make_empty_preset()
        self.config["active_preset"] = name
        self._write_config_file()
        self._apply_preset_to_ui()
        self._sync_pob2_with_active_profile()
        self._set_status(f"Perfil '{name}' criado!", "#22c55e")

    def _rename_preset(self):
        old_name = self._get_active_profile_name()
        dialog = ctk.CTkInputDialog(
            text=f"Novo nome para o perfil '{old_name}':",
            title=f"{APP_NAME} — Renomear Perfil",
        )
        new_name = (dialog.get_input() or "").strip()
        if not new_name or new_name == old_name:
            return
        if new_name in self.config["presets"]:
            messagebox.showwarning("Nome em uso", f"Já existe um perfil chamado '{new_name}'.")
            return
        self.config["presets"][new_name] = self.config["presets"].pop(old_name)
        self.config["active_preset"] = new_name
        self._write_config_file()
        self._apply_preset_to_ui()
        self._set_status(f"Perfil renomeado para '{new_name}'.", "#22c55e")

    def _delete_preset(self):
        if len(self.config["presets"]) <= 1:
            messagebox.showinfo("Aviso", "Mantenha pelo menos 1 perfil ativo.")
            return
        active = self._get_active_profile_name()
        if not messagebox.askyesno("Confirmar Exclusão", f"Excluir o perfil '{active}'?"):
            return
        self.config["presets"].pop(active, None)
        self.config["active_preset"] = next(iter(self.config["presets"].keys()))
        self._write_config_file()
        self._apply_preset_to_ui()
        self._sync_pob2_with_active_profile()
        self._set_status(f"Perfil '{active}' excluído.", "#f59e0b")

    def open_support_dialog(self):
        """Abre modal elegante com todas as opções de apoio (LivePix, Apoia.se, Ko-fi, GitHub Sponsors)."""
        win = ctk.CTkToplevel(self)
        win.title(f"💛 Apoiar o {APP_NAME}")
        win.configure(fg_color="#090d16")
        win.resizable(False, False)
        win.transient(self)
        win.grab_set()

        card = ctk.CTkFrame(
            win,
            fg_color="#111827",
            corner_radius=12,
            border_width=1,
            border_color="#78350f",
        )
        card.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(
            card,
            text=f"💛 Apoie o desenvolvimento do {APP_NAME}",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color="#fde68a",
        ).pack(padx=18, pady=(14, 4))

        ctk.CTkLabel(
            card,
            text="100% gratuito e open-source! Escolha sua forma preferida de apoio:",
            font=ctk.CTkFont(size=11),
            text_color="#cbd5e1",
        ).pack(padx=18, pady=(0, 12))

        for label, url, fg, hover in SUPPORT_LINKS:
            ctk.CTkButton(
                card,
                text=label,
                height=36,
                corner_radius=9,
                fg_color=fg,
                hover_color=hover,
                font=ctk.CTkFont(size=12, weight="bold"),
                command=lambda u=url: webbrowser.open(u, new=2),
            ).pack(fill="x", padx=18, pady=4)

        ctk.CTkButton(
            card,
            text="Fechar",
            height=30,
            corner_radius=8,
            fg_color="#1e293b",
            hover_color="#334155",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=win.destroy,
        ).pack(fill="x", padx=18, pady=(10, 14))

        auto_fit_window(win, min_w=390, min_h=340, pad_w=20, pad_h=20, center=True)

    # ------------------------------------------------------------------
    # BUILD URL HELPERS
    # ------------------------------------------------------------------
    @staticmethod
    def _normalize_url(raw_url: str) -> str:
        cleaned = (raw_url or "").strip()
        if not cleaned:
            return ""
        if not cleaned.startswith(("http://", "https://")):
            cleaned = "https://" + cleaned
        return cleaned

    def save_build_url(self):
        url = self._normalize_url(self.entry_build_url.get())
        self.entry_build_url.delete(0, "end")
        if url:
            self.entry_build_url.insert(0, url)
        self.get_current_preset_data()["url"] = url
        self._write_config_file()
        self._set_status("Link da build salvo no perfil ativo!", "#22c55e")

    def open_build_url(self):
        raw = self.entry_build_url.get().strip() or str(self.get_current_preset_data().get("url") or "")
        url = self._normalize_url(raw) or DEFAULT_BUILD_URL
        try:
            webbrowser.open(url, new=2)
            self._set_status("Guia externo aberto no navegador padrão!", "#38bdf8")
        except Exception as exc:
            self._set_status(f"Erro ao abrir navegador: {exc}", "#ef4444")

    # ------------------------------------------------------------------
    # POB2 COMPARATOR, UPGRADE FINDER & COMPANION TOOLS
    # ------------------------------------------------------------------
    def _sync_pob2_with_active_profile(self, auto_select_first_build=False):
        active_name = self._get_active_profile_name()
        global_pob = self.config.setdefault("pob2_settings", {"pob_dir": "", "builds_dir": ""})
        data = self.get_current_preset_data()
        pob_cfg = ensure_pob2_profile_config(data.get("pob2"))
        updated_cfg = self.pob2_service.apply_profile(
            active_name,
            pob_cfg,
            global_pob_settings=global_pob,
            auto_select_first_build=auto_select_first_build,
        )
        data["pob2"] = updated_cfg
        global_pob["pob_dir"] = self.pob2_service.pob_dir
        global_pob["builds_dir"] = self.pob2_service.builds_dir
        self._update_pob2_button()
        if self.pob2_window is not None and self.pob2_window.winfo_exists():
            self.pob2_window.sync_from_service()
        if self.upgrade_finder_window is not None and self.upgrade_finder_window.winfo_exists():
            self.upgrade_finder_window.sync_build_from_profile(updated_cfg.get("build_path", ""))
        build_path = updated_cfg.get("build_path", "")
        if build_path:
            self._sync_build_to_v3_lab_async(build_path)

    def _update_pob2_button(self):
        pob_cfg = ensure_pob2_profile_config(self.get_current_preset_data().get("pob2"))
        build_path = str(pob_cfg.get("build_path") or "").strip()
        build_name = os.path.splitext(os.path.basename(build_path))[0] if build_path else ""
        hk = format_hotkey_display(pob_cfg.get("hotkey", "."))
        if pob_cfg.get("enabled"):
            self.btn_pob2.configure(
                text=f"⚔ PoB2 Ativo ({hk})",
                fg_color="#15803d",
                hover_color="#166534",
            )
            self.label_pob_status_badge.configure(
                text=f"🟢 Ativo ({hk})",
                fg_color="#064e3b",
                text_color="#34d399",
            )
            summary = (
                f"Build vinculada: {build_name}"
                if build_name
                else "PoB2 ativo — selecione um arquivo .xml de build para iniciar."
            )
            self.label_pob_build_summary.configure(text=summary, text_color="#e2e8f0")
        else:
            self.btn_pob2.configure(
                text="⚔ Integrar com PoB2",
                fg_color="#4f46e5",
                hover_color="#4338ca",
            )
            self.label_pob_status_badge.configure(
                text="Desativado",
                fg_color="#1e293b",
                text_color="#94a3b8",
            )
            self.label_pob_build_summary.configure(
                text="Clique em 'Configurar PoB2' para detectar automaticamente sua pasta e builds do Path of Building 2.",
                text_color="#cbd5e1",
            )

    def _on_pob2_state_changed(self, kind, payload):
        try:
            if kind in ("state", "build_loaded"):
                self.after(0, self._update_pob2_button)
            if kind == "build_loaded":
                build_path = ""
                if isinstance(payload, dict):
                    build_path = str(payload.get("build_path") or "").strip()
                if not build_path:
                    pob_cfg = ensure_pob2_profile_config(self.get_current_preset_data().get("pob2"))
                    build_path = str(pob_cfg.get("build_path") or "").strip()
                if build_path:
                    self._sync_build_to_v3_lab_async(build_path)
        except Exception:
            pass

    def open_pob2_integration(self):
        active_name = self._get_active_profile_name()
        data = self.get_current_preset_data()
        pob_cfg = ensure_pob2_profile_config(data.get("pob2"))

        if not pob_cfg.get("enabled"):
            pob_cfg["enabled"] = True
            data["pob2"] = pob_cfg
            self._sync_pob2_with_active_profile(auto_select_first_build=True)
            self._write_config_file()
        else:
            self.pob2_service.ensure_paths(self.config.get("pob2_settings", {}))

        if self.pob2_window is not None and self.pob2_window.winfo_exists():
            self.pob2_window.sync_from_service()
            self.pob2_window.bring_to_front()
            return

        self.pob2_window = PoB2IntegrationWindow(
            self,
            service=self.pob2_service,
            profile_name=active_name,
            on_config_updated=self._on_pob2_config_updated,
        )

    def _on_pob2_config_updated(
        self,
        new_pob_cfg,
        new_global_settings,
        reload_profile=False,
        auto_select_first_build=False,
    ):
        data = self.get_current_preset_data()
        data["pob2"] = ensure_pob2_profile_config(new_pob_cfg)
        global_pob = self.config.setdefault("pob2_settings", {"pob_dir": "", "builds_dir": ""})
        if isinstance(new_global_settings, dict):
            global_pob.update(new_global_settings)
        self._write_config_file()

        if reload_profile:
            self._sync_pob2_with_active_profile(auto_select_first_build=auto_select_first_build)
            self._write_config_file()
        else:
            self._update_pob2_button()
            build_path = str(data["pob2"].get("build_path") or "").strip()
            if build_path:
                self._sync_build_to_v3_lab_async(build_path)

    def open_companion_tools(self):
        if self.companion_tools_window is not None and self.companion_tools_window.winfo_exists():
            self.companion_tools_window.bring_to_front()
            return
        self.companion_tools_window = CompanionToolsWindow(
            self,
            on_tool_installed=self._on_companion_tool_installed,
        )

    def _on_companion_tool_installed(self, tool_id):
        if tool_id == "pob2":
            try:
                self.pob2_service.ensure_paths(self.config.get("pob2_settings", {}))
                if self.pob2_window is not None and self.pob2_window.winfo_exists():
                    self.pob2_window.sync_from_service()
            except Exception:
                pass

    def open_upgrade_finder(self):
        self.pob2_service.ensure_paths(self.config.get("pob2_settings", {}))
        pob_cfg = ensure_pob2_profile_config(self.get_current_preset_data().get("pob2"))
        build_path = pob_cfg.get("build_path", "")

        if self.upgrade_finder_window is not None and self.upgrade_finder_window.winfo_exists():
            self.upgrade_finder_window.sync_build_from_profile(build_path)
            self.upgrade_finder_window.bring_to_front()
            return

        self.upgrade_finder_window = UpgradeFinderWindow(
            self,
            pob_dir=self.pob2_service.pob_dir,
            builds_dir=self.pob2_service.builds_dir,
            initial_build_path=build_path,
        )

    # ------------------------------------------------------------------
    # 3 EMBEDDED 60 FPS WEB HUBS
    # ------------------------------------------------------------------
    @staticmethod
    def _get_farm_hub_controller():
        if get_farm_hub_controller is None:
            return None
        try:
            return get_farm_hub_controller()
        except Exception:
            return None

    def _launch_farm_hub(self, popout_temple=False):
        ctrl = self._get_farm_hub_controller()
        if ctrl is None or self._farm_hub_opening:
            return
        self._farm_hub_opening = True
        label_mode = "Templo Vaal 9×9" if popout_temple else "Farm Hub"
        if hasattr(self, "label_farm_hub_badge"):
            self.label_farm_hub_badge.configure(text="⏳ Iniciando...", fg_color="#3b2609", text_color="#fbbf24")
        self._set_status(f"Abrindo {label_mode}...", "#fbbf24")
        active_profile = self._get_active_profile_name()

        def _worker():
            try:
                ok, info = ctrl.open_hub(popout_temple=popout_temple, profile=active_profile)
            except Exception as exc:
                ok, info = False, str(exc)

            def _finish():
                self._farm_hub_opening = False
                if not self.winfo_exists():
                    return
                if ok:
                    self._set_status(f"{label_mode} aberto!", "#22c55e")
                else:
                    self._set_status(f"Erro {label_mode}: {str(info)[:80]}", "#ef4444")
                self._refresh_farm_hub_status_ui()

            try:
                self.after(0, _finish)
            except Exception:
                self._farm_hub_opening = False

        threading.Thread(target=_worker, name="farm-hub-launch", daemon=True).start()

    def _refresh_farm_hub_status_ui(self):
        ctrl = self._get_farm_hub_controller()
        if ctrl is None:
            return
        try:
            st = ctrl.get_status()
        except Exception:
            return
        running = bool(st.get("running"))
        div_c = st.get("divine_to_chaos")
        top_mech = st.get("top_mechanic") or ""
        league = st.get("league") or ""
        if running and hasattr(self, "label_farm_hub_badge"):
            self.label_farm_hub_badge.configure(
                text=f"🟢 Online :{st.get('port', 8765)}",
                fg_color="#064e3b",
                text_color="#34d399",
            )
        if div_c:
            parts = [f"1 Div = {float(div_c):.1f}c"]
            if top_mech:
                parts.append(f"Top Lucro: {top_mech}")
            if league:
                parts.append(f"Liga: {league}")
            self.label_farm_hub_meta.configure(text=" • ".join(parts), text_color="#fde68a")

    def _poll_farm_hub_status(self):
        if not self.winfo_exists():
            return
        self._refresh_farm_hub_status_ui()
        self._farm_hub_poll_after_id = self.after(10000, self._poll_farm_hub_status)

    @staticmethod
    def _get_v3_lab_controller():
        if get_v3_lab_controller is None:
            return None
        try:
            return get_v3_lab_controller()
        except Exception:
            return None

    def _launch_v3_lab(self, tab="optimizer", popout_copilot=False):
        ctrl = self._get_v3_lab_controller()
        if ctrl is None or self._v3_lab_opening:
            return
        self._v3_lab_opening = True
        if hasattr(self, "label_v3_badge"):
            self.label_v3_badge.configure(text="⏳ Iniciando...", fg_color="#3b2609", text_color="#fbbf24")
        self._set_status("Abrindo Nexus Lab...", "#c4b5fd")

        active_profile = self._get_active_profile_name()

        def _worker():
            try:
                ok, info = ctrl.open_lab(
                    tab=tab,
                    popout_copilot=popout_copilot,
                    profile=active_profile,
                )
            except Exception as exc:
                ok, info = False, str(exc)

            def _finish():
                self._v3_lab_opening = False
                if not self.winfo_exists():
                    return
                if ok:
                    self._set_status("Nexus Lab aberto!", "#22c55e")
                else:
                    self._set_status(f"Erro Nexus Lab: {str(info)[:80]}", "#ef4444")
                self._refresh_v3_lab_status_ui()

            try:
                self.after(0, _finish)
            except Exception:
                self._v3_lab_opening = False

        threading.Thread(target=_worker, name="v3-lab-launch", daemon=True).start()

    def _sync_build_to_v3_lab_async(self, xml_path):
        ctrl = self._get_v3_lab_controller()
        if ctrl is None or not xml_path:
            return

        active_profile = self._get_active_profile_name()

        def _worker():
            try:
                ctrl.sync_active_build(xml_path, profile=active_profile)
            except Exception:
                pass

        threading.Thread(target=_worker, name="v3-lab-sync", daemon=True).start()

    def _refresh_v3_lab_status_ui(self):
        ctrl = self._get_v3_lab_controller()
        if ctrl is None:
            return
        try:
            st = ctrl.get_status()
        except Exception:
            return
        running = bool(st.get("running"))
        watcher_active = bool(st.get("watcher_active"))
        zone_type = str(st.get("zone_type") or "UNKNOWN").upper()
        zone_name = str(st.get("zone_name") or "")
        maps_run = int(st.get("maps_run") or 0)
        div_h = float(st.get("div_per_hour") or 0.0)

        if running and hasattr(self, "label_v3_badge"):
            self.label_v3_badge.configure(
                text=f"🟢 Online :{st.get('port', 8780)}",
                fg_color="#064e3b",
                text_color="#34d399",
            )
        if watcher_active and hasattr(self, "label_v3_meta"):
            map_word = "mapa" if maps_run == 1 else "mapas"
            if zone_type in ("HIDEOUT", "TOWN"):
                tag = "HIDEOUT" if zone_type == "HIDEOUT" else "CIDADE"
                self.label_v3_meta.configure(
                    text=f"🏠 {tag} ({zone_name or 'Zona Segura'}) • {maps_run} {map_word} • {div_h:.1f} Div/h",
                    text_color="#38bdf8",
                )
            elif zone_type == "MAP":
                self.label_v3_meta.configure(
                    text=f"🗺️ EM MAPA ({zone_name}) • {maps_run} {map_word} • {div_h:.1f} Div/h",
                    text_color="#34d399",
                )

    def _poll_v3_lab_status(self):
        if not self.winfo_exists() or self._v3_lab_closing:
            return
        self._refresh_v3_lab_status_ui()
        self._v3_lab_poll_after_id = self.after(5000, self._poll_v3_lab_status)

    @staticmethod
    def _get_build_architect_controller():
        if get_build_architect_controller is None:
            return None
        try:
            return get_build_architect_controller()
        except Exception:
            return None

    def _launch_build_architect(self, class_name=None, build_id=None):
        ctrl = self._get_build_architect_controller()
        if ctrl is None or self._build_architect_opening:
            return
        self._build_architect_opening = True
        if hasattr(self, "label_arch_badge"):
            self.label_arch_badge.configure(text="⏳ Iniciando...", fg_color="#3b2609", text_color="#fbbf24")
        self._set_status("Abrindo Build Architect (Lvl 1 → 100)...", "#5eead4")
        active_profile = self._get_active_profile_name()

        def _worker():
            try:
                ok, info = ctrl.open_architect(
                    class_name=class_name,
                    build_id=build_id,
                    profile=active_profile,
                )
            except Exception as exc:
                ok, info = False, str(exc)

            def _finish():
                self._build_architect_opening = False
                if not self.winfo_exists():
                    return
                if ok:
                    if hasattr(self, "label_arch_badge"):
                        st = ctrl.get_status()
                        self.label_arch_badge.configure(
                            text=f"🟢 Online :{st.get('port', 8790)}",
                            fg_color="#0b3b36",
                            text_color="#5eead4",
                        )
                    self._set_status("Build Architect aberto!", "#22c55e")
                else:
                    if hasattr(self, "label_arch_badge"):
                        self.label_arch_badge.configure(text="⚠️ Erro", fg_color="#450a0a", text_color="#fca5a5")
                    self._set_status(f"Erro Build Architect: {str(info)[:80]}", "#ef4444")

            try:
                self.after(0, _finish)
            except Exception:
                self._build_architect_opening = False

        threading.Thread(target=_worker, name="build-architect-launch", daemon=True).start()

    # ------------------------------------------------------------------
    # PATH OF EXILE 2 LAUNCHER
    # ------------------------------------------------------------------
    def _refresh_launch_poe2_button(self):
        try:
            running = bool(is_poe2_game_running())
        except Exception:
            running = False

        if running:
            self._poe2_launching_until = 0.0
            self.btn_launch_poe2.configure(
                text="🟢 Path of Exile 2 Aberto",
                fg_color="#065f46",
                hover_color="#065f46",
                state="disabled",
            )
        elif time.monotonic() < self._poe2_launching_until:
            self.btn_launch_poe2.configure(
                text="⏳ Iniciando Path of Exile 2...",
                fg_color="#b45309",
                hover_color="#b45309",
                state="disabled",
            )
        else:
            self.btn_launch_poe2.configure(
                text="▶ Iniciar Path of Exile 2",
                fg_color="#15803d",
                hover_color="#166534",
                state="normal",
            )

    def _poll_poe2_game_state(self):
        if not self.winfo_exists():
            return
        self._refresh_launch_poe2_button()
        self.after(4000, self._poll_poe2_game_state)

    def _on_launch_poe2_clicked(self):
        self._poe2_launching_until = time.monotonic() + 18.0
        self._refresh_launch_poe2_button()
        self._set_status("Iniciando Path of Exile 2...", "#fbbf24")

        def _worker():
            ok, msg = launch_poe2_game()

            def _done():
                if not self.winfo_exists():
                    return
                if not ok:
                    self._poe2_launching_until = 0.0
                    self._set_status(f"Aviso PoE 2: {msg}", "#f59e0b")
                else:
                    self._set_status("Path of Exile 2 iniciado!", "#22c55e")
                self._refresh_launch_poe2_button()

            try:
                self.after(0, _done)
            except Exception:
                pass

        threading.Thread(target=_worker, name="launch-poe2", daemon=True).start()

    # ------------------------------------------------------------------
    # AUTO-UPDATER
    # ------------------------------------------------------------------
    def _check_updates_async(self):
        def _worker():
            info = check_for_update()
            if info and info.get("update_available") and info.get("download_url"):
                try:
                    self.after(0, lambda: self._show_update_banner(info))
                except Exception:
                    pass

        threading.Thread(target=_worker, name="update-check", daemon=True).start()

    def _show_update_banner(self, info):
        self.pending_update_info = info
        latest = info.get("latest_version", "")
        self.label_update_msg.configure(
            text=f"✨ Nova versão disponível: {APP_NAME} v{latest} (atual: v{APP_VERSION})"
        )
        self.frame_update_banner.grid(row=0, column=0, columnspan=2, padx=14, pady=(10, 0), sticky="ew")

    def _start_update_download(self):
        if self._updating_now or not self.pending_update_info:
            return
        self._updating_now = True
        self.btn_update_now.configure(state="disabled", text="Baixando...")
        url = self.pending_update_info.get("download_url", "")
        latest = self.pending_update_info.get("latest_version", "")

        def _worker():
            ok, path_or_err = download_update(url)
            if not ok:
                self.after(0, lambda: self._on_update_failed(path_or_err))
                return
            applied = apply_update_and_restart(path_or_err)
            self.after(0, lambda: self._on_update_done(applied, path_or_err, latest))

        threading.Thread(target=_worker, name="update-dl", daemon=True).start()

    def _on_update_done(self, applied, new_exe_path, latest_version):
        if applied:
            self.label_update_msg.configure(
                text=f"✅ v{latest_version} baixada! Aplicando atualização e reiniciando..."
            )
            self.after(400, self.on_closing)
        else:
            self._updating_now = False
            self.btn_update_now.configure(state="normal", text="Atualizar Agora")
            messagebox.showinfo(
                "Atualização Baixada (Modo Dev)",
                f"O novo PoE2-Nexus.exe (v{latest_version}) foi salvo em:\n{new_exe_path}",
            )

    def _on_update_failed(self, err_msg):
        self._updating_now = False
        self.btn_update_now.configure(state="normal", text="Tentar Novamente")
        self.label_update_msg.configure(text=f"⚠️ Falha ao atualizar: {str(err_msg)[:60]}")

    @staticmethod
    def _get_workbench_controller():
        global get_workbench_controller
        if get_workbench_controller is None:
            try:
                from workbench_bridge import get_workbench_controller as _getter
                get_workbench_controller = _getter
            except ImportError:
                try:
                    from execution.workbench_bridge import get_workbench_controller as _getter
                    get_workbench_controller = _getter
                except ImportError:
                    return None
        try:
            return get_workbench_controller()
        except Exception:
            return None

    def _launch_workbench(self):
        ctrl = self._get_workbench_controller()
        if ctrl is None:
            self._set_status("Character Workbench indisponível neste ambiente.", "#f59e0b")
            return
        if self._workbench_opening:
            return
        self._workbench_opening = True
        if hasattr(self, "label_v3_badge"):
            self.label_v3_badge.configure(text="⏳ Abrindo...", fg_color="#3b2609", text_color="#fbbf24")
        self._set_status("Abrindo Character Workbench 60 FPS...", "#c4b5fd")

        build_path = ""
        try:
            preset = self._get_active_preset() or {}
            bpath = str((preset.get("pob2") or {}).get("build_path") or "").strip()
            if bpath and os.path.isfile(bpath):
                build_path = bpath
        except Exception:
            pass

        def _worker():
            try:
                ok, info = ctrl.open_workbench(build_path=build_path or None)
            except Exception as exc:
                ok, info = False, str(exc)

            def _done():
                self._workbench_opening = False
                if not self.winfo_exists():
                    return
                if ok:
                    if hasattr(self, "label_v3_badge"):
                        st = ctrl.get_status()
                        self.label_v3_badge.configure(
                            text=f"🟢 :{st.get('port', 8795)}",
                            fg_color="#052e1c",
                            text_color="#4ade80",
                        )
                    self._set_status("Character Workbench aberto!", "#22c55e")
                else:
                    if hasattr(self, "label_v3_badge"):
                        self.label_v3_badge.configure(text="⚠️ Erro", fg_color="#450a0a", text_color="#fca5a5")
                    self._set_status(f"Erro Workbench: {str(info)[:70]}", "#ef4444")

            try:
                self.after(0, _done)
            except Exception:
                self._workbench_opening = False

        threading.Thread(target=_worker, name="workbench-launch", daemon=True).start()

    @staticmethod
    def _get_nexus_shell_controller():
        global get_nexus_shell_controller
        if get_nexus_shell_controller is None:
            try:
                from nexus_shell_bridge import get_nexus_shell_controller as _getter
                get_nexus_shell_controller = _getter
            except ImportError:
                try:
                    from execution.nexus_shell_bridge import get_nexus_shell_controller as _getter
                    get_nexus_shell_controller = _getter
                except ImportError:
                    return None
        try:
            return get_nexus_shell_controller()
        except Exception:
            return None

    def _launch_nexus_shell(self, module="workbench"):
        ctrl = self._get_nexus_shell_controller()
        if ctrl is None:
            self._set_status("Central PoE2 Nexus indisponível.", "#f59e0b")
            return
        if self._nexus_shell_opening:
            return
        self._nexus_shell_opening = True
        if hasattr(self, "label_suite_badge"):
            self.label_suite_badge.configure(text="⏳ Abrindo...", fg_color="#3b2609", text_color="#fbbf24")
        self._set_status("Abrindo Central PoE2 Nexus (Janela Única)...", "#c4b5fd")

        active_profile = self._get_active_profile_name()
        build_path = ""
        try:
            preset = self._get_active_preset() or {}
            bpath = str((preset.get("pob2") or {}).get("build_path") or "").strip()
            if bpath and os.path.isfile(bpath):
                build_path = bpath
        except Exception:
            pass

        def _worker():
            try:
                ok, info = ctrl.open_module(
                    module=module,
                    profile=active_profile,
                    build_path=build_path or None,
                )
            except Exception as exc:
                ok, info = False, str(exc)

            def _done():
                self._nexus_shell_opening = False
                if not self.winfo_exists():
                    return
                if ok:
                    st = ctrl.get_status()
                    if hasattr(self, "label_suite_badge"):
                        self.label_suite_badge.configure(
                            text=f"🟢 Suite :{st.get('port', 8760)}",
                            fg_color="#052e1c",
                            text_color="#4ade80",
                        )
                    self._set_status("Central PoE2 Nexus aberta!", "#22c55e")
                else:
                    if hasattr(self, "label_suite_badge"):
                        self.label_suite_badge.configure(text="⚠️ Erro", fg_color="#450a0a", text_color="#fca5a5")
                    self._set_status(f"Erro Suite: {str(info)[:70]}", "#ef4444")

            try:
                self.after(0, _done)
            except Exception:
                self._nexus_shell_opening = False

        threading.Thread(target=_worker, name="nexus-shell-launch", daemon=True).start()

    # ------------------------------------------------------------------
    # CLEAN SHUTDOWN
    # ------------------------------------------------------------------
    def on_closing(self):
        self._v3_lab_closing = True
        for after_id in (self._farm_hub_poll_after_id, self._v3_lab_poll_after_id):
            if after_id:
                try:
                    self.after_cancel(after_id)
                except Exception:
                    pass
        try:
            self.pob2_service.shutdown()
        except Exception:
            pass
        for getter in (
            self._get_nexus_shell_controller,
            self._get_farm_hub_controller,
            self._get_v3_lab_controller,
            self._get_build_architect_controller,
            self._get_workbench_controller,
        ):
            ctrl = getter()
            if ctrl is not None:
                try:
                    ctrl.shutdown()
                except Exception:
                    pass
        try:
            self.destroy()
        except Exception:
            pass
        sys.exit(0)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    app = PoE2NexusGUI()
    app.mainloop()
