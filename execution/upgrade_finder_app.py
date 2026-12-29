import os
import queue
import sys
import threading
import tkinter as tk
import webbrowser
import customtkinter as ctk

try:
    from app_paths import auto_fit_window
    from pob_clipboard import set_clipboard_text
    from pob_engine import (
        PoB2HeadlessEngine,
        find_pob2_builds_dir,
        find_pob2_install_dir,
        list_pob2_builds,
        parse_pob_color_segments,
    )
    from pob_overlay_app import delta_color, format_signed_number, format_signed_pct
    from poe2_economy import load_economy_cache
    from upgrade_finder import (
        ARMOUR_BASE_BY_LABEL,
        ARMOUR_BASE_OPTIONS,
        CORRUPTED_MODE_BY_LABEL,
        CORRUPTED_MODE_OPTIONS,
        JEWEL_TYPE_BY_LABEL,
        JEWEL_TYPE_OPTIONS,
        RARITY_MODE_BY_LABEL,
        RARITY_MODE_OPTIONS,
        REQUIRED_MOD_BY_LABEL,
        REQUIRED_MOD_GROUPS,
        REQUIRED_MOD_OPTIONS,
        UPGRADE_SLOTS,
        WEAPON_CATEGORY_OPTIONS,
        WEAPON_SLOT_KEYS,
        detect_equipped_slots_from_xml,
        is_jewel_slot,
        resolve_direct_item_trade2_url,
        resolve_pob_slot_name,
        search_and_rank_upgrades,
    )
except ImportError:
    from execution.app_paths import auto_fit_window
    from execution.pob_clipboard import set_clipboard_text
    from execution.pob_engine import (
        PoB2HeadlessEngine,
        find_pob2_builds_dir,
        find_pob2_install_dir,
        list_pob2_builds,
        parse_pob_color_segments,
    )
    from execution.pob_overlay_app import delta_color, format_signed_number, format_signed_pct
    from execution.poe2_economy import load_economy_cache
    from execution.upgrade_finder import (
        ARMOUR_BASE_BY_LABEL,
        ARMOUR_BASE_OPTIONS,
        CORRUPTED_MODE_BY_LABEL,
        CORRUPTED_MODE_OPTIONS,
        JEWEL_TYPE_BY_LABEL,
        JEWEL_TYPE_OPTIONS,
        RARITY_MODE_BY_LABEL,
        RARITY_MODE_OPTIONS,
        REQUIRED_MOD_BY_LABEL,
        REQUIRED_MOD_GROUPS,
        REQUIRED_MOD_OPTIONS,
        UPGRADE_SLOTS,
        WEAPON_CATEGORY_OPTIONS,
        WEAPON_SLOT_KEYS,
        detect_equipped_slots_from_xml,
        is_jewel_slot,
        resolve_direct_item_trade2_url,
        resolve_pob_slot_name,
        search_and_rank_upgrades,
    )


# Paleta moderna Dark Obsidian / Indigo / Emerald (coesa com todo o PoE2 Nexus)
BG_APP = "#090d16"
BG_CARD = "#111827"
BG_CARD_INNER = "#0d1424"
BG_INPUT = "#0b1120"
BORDER_SUBTLE = "#1e2d44"
BORDER_ACCENT = "#334b6e"
TEXT_PRIMARY = "#f8fafc"
TEXT_MUTED = "#94a3b8"
ACCENT_INDIGO = "#4f46e5"
ACCENT_INDIGO_HOV = "#4338ca"
ACCENT_EMERALD = "#10b981"
ACCENT_EMERALD_HOV = "#059669"
ACCENT_SKY = "#38bdf8"


class _UpgradePoBWorker:
    """Thread dedicada para 100% das chamadas ao lua_State do PoB2 (thread-safe)."""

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
                    res = {"ok": True}
                elif task_type == "load_file":
                    res = self.engine.load_build_file(payload)
                elif task_type == "search_upgrades":
                    res = search_and_rank_upgrades(engine=self.engine, **payload)
                else:
                    res = {"ok": False, "error": f"Tarefa desconhecida: {task_type}"}
            except Exception as e:
                res = {"ok": False, "error": str(e)}
            if callback:
                try:
                    callback(res)
                except Exception:
                    pass


RARITY_COLORS = {
    "UNIQUE": "#fb923c",
    "RARE": "#fef08a",
    "MAGIC": "#93c5fd",
    "NORMAL": "#e2e8f0",
}

CURRENCY_UI_TO_API = {
    "Exalted": "exalted",
    "Chaos": "chaos",
    "Divine": "divine",
}

OBJECTIVE_UI_TO_KEY = {
    "🛡️ EHP": "ehp",
    "⚔️ Full DPS": "dps",
    "⚖️ Equilibrado": "balanced",
}


class _AttributeGridPicker(ctk.CTkToplevel):
    """
    Painel seletor moderno em GRADE (4 colunas iguais lado a lado por fileira, divididas por categoria)
    com busca instantânea — elimina totalmente listas verticais longas com setinha!
    """

    COLS = 4

    def __init__(self, master, current_label, on_pick, slot_index=1):
        super().__init__(master)
        self._on_pick = on_pick
        self._current_label = current_label or "(Nenhum)"

        self.title(f"Selecionar Atributo Obrigatório #{slot_index}")
        self.configure(fg_color=BG_APP)
        self.resizable(True, True)
        try:
            self.transient(master)
        except Exception:
            pass

        self.minsize(640, 440)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # Topo: Título + Busca instantânea + Limpar slot + Fechar
        top = ctk.CTkFrame(self, fg_color=BG_CARD, corner_radius=10, border_width=1, border_color=BORDER_SUBTLE)
        top.grid(row=0, column=0, padx=12, pady=(10, 6), sticky="ew")
        top.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            top,
            text=f"✨ Atributo #{slot_index}",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=ACCENT_SKY,
        ).grid(row=0, column=0, padx=(12, 10), pady=8, sticky="w")

        self.entry_filter = ctk.CTkEntry(
            top,
            placeholder_text="🔎 Filtrar atributo... (ex: mana, cold, melee, shade, charm, leech, res)",
            height=30,
            fg_color=BG_INPUT,
            border_color=BORDER_ACCENT,
            font=ctk.CTkFont(size=12),
        )
        self.entry_filter.grid(row=0, column=1, padx=4, pady=8, sticky="ew")
        self.entry_filter.bind("<KeyRelease>", lambda _e: self._render_grid())

        ctk.CTkButton(
            top,
            text="🧹 Nenhum",
            width=92,
            height=30,
            corner_radius=7,
            fg_color="#1e293b",
            hover_color="#334155",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=lambda: self._choose("(Nenhum)"),
        ).grid(row=0, column=2, padx=(8, 6), pady=8)

        ctk.CTkButton(
            top,
            text="✕ Fechar",
            width=76,
            height=30,
            corner_radius=7,
            fg_color="#1f2937",
            hover_color="#991b1b",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self.destroy,
        ).grid(row=0, column=3, padx=(0, 10), pady=8)

        # Corpo rolável com categorias em fileiras de 4 colunas iguais!
        self.scroll = ctk.CTkScrollableFrame(
            self,
            fg_color=BG_CARD_INNER,
            corner_radius=10,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )
        self.scroll.grid(row=1, column=0, padx=12, pady=(0, 10), sticky="nsew")
        self.scroll.grid_columnconfigure(0, weight=1)

        self._render_grid()
        auto_fit_window(
            self,
            min_w=760,
            min_h=480,
            pad_w=20,
            pad_h=20,
            center=True,
            max_w_ratio=0.92,
            max_h_ratio=0.86,
        )
        self.bind("<Escape>", lambda _e: self.destroy())
        self.after(40, self._focus_picker)

    def _focus_picker(self):
        if not self.winfo_exists():
            return
        try:
            self.lift()
            self.focus_force()
            self.entry_filter.focus_set()
        except Exception:
            pass

    def _choose(self, label):
        cb = self._on_pick
        try:
            self.destroy()
        except Exception:
            pass
        if cb:
            cb(label)

    def _render_grid(self):
        for w in self.scroll.winfo_children():
            w.destroy()

        query = (self.entry_filter.get() or "").strip().lower()
        row_cursor = 0
        any_shown = False

        for grp_title, grp_items in REQUIRED_MOD_GROUPS:
            if query:
                matched = [it for it in grp_items if query in it[0].lower() or query in grp_title.lower()]
            else:
                matched = list(grp_items)
            if not matched:
                continue
            any_shown = True

            sec = ctk.CTkFrame(self.scroll, fg_color=BG_CARD, corner_radius=8, border_width=1, border_color=BORDER_SUBTLE)
            sec.grid(row=row_cursor, column=0, padx=6, pady=(6, 4), sticky="ew")
            for c in range(self.COLS):
                sec.grid_columnconfigure(c, weight=1, uniform="gcol")

            ctk.CTkLabel(
                sec,
                text=grp_title,
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color="#cbd5e1",
                anchor="w",
            ).grid(row=0, column=0, columnspan=self.COLS, padx=10, pady=(7, 4), sticky="w")

            for i, (lbl, _sid, dmin) in enumerate(matched):
                r_i = (i // self.COLS) + 1
                c_i = i % self.COLS
                is_sel = (lbl == self._current_label)
                btn = ctk.CTkButton(
                    sec,
                    text=lbl,
                    height=32,
                    corner_radius=6,
                    fg_color=ACCENT_INDIGO if is_sel else "#162033",
                    hover_color=ACCENT_INDIGO_HOV if is_sel else "#223352",
                    border_width=1,
                    border_color=ACCENT_SKY if is_sel else "#263650",
                    text_color="#ffffff" if is_sel else "#e2e8f0",
                    font=ctk.CTkFont(size=11, weight="bold" if is_sel else "normal"),
                    anchor="w",
                    command=lambda val=lbl: self._choose(val),
                )
                btn.grid(row=r_i, column=c_i, padx=4, pady=(2, 6 if (i >= len(matched) - self.COLS) else 3), sticky="ew")

            row_cursor += 1

        if not any_shown:
            ctk.CTkLabel(
                self.scroll,
                text="Nenhum atributo encontrado com esse filtro.",
                font=ctk.CTkFont(size=12),
                text_color=TEXT_MUTED,
            ).grid(row=0, column=0, pady=28)


class _AttrSlotSelector:
    """Botão clicável para um slot de atributo obrigatório com interface compatível `.get()` / `.set()`."""

    def __init__(self, parent, slot_index, on_open_picker):
        self._slot_index = slot_index
        self._value = "(Nenhum)"
        self.button = ctk.CTkButton(
            parent,
            text=f"+ Exigir Atributo {slot_index}  ▾",
            height=30,
            corner_radius=6,
            fg_color=BG_INPUT,
            hover_color="#1b2840",
            border_width=1,
            border_color=BORDER_SUBTLE,
            text_color=TEXT_MUTED,
            font=ctk.CTkFont(size=11, weight="bold"),
            anchor="w",
            command=lambda: on_open_picker(self),
        )

    def get(self):
        return self._value

    def set(self, label):
        val = label or "(Nenhum)"
        self._value = val
        if val == "(Nenhum)":
            self.button.configure(
                text=f"+ Exigir Atributo {self._slot_index}  ▾",
                fg_color=BG_INPUT,
                border_color=BORDER_SUBTLE,
                text_color=TEXT_MUTED,
            )
        else:
            self.button.configure(
                text=f"{val}  ▾",
                fg_color="#172554",
                border_color=ACCENT_SKY,
                text_color="#f8fafc",
            )


class _UpgradeFinderMixin:
    """
    Interface moderna e simétrica do PoB2 Upgrade Finder:
      - Filtros em fileiras de quantidades iguais (4 colunas uniformes)
      - Novos filtros: Corrupted, Item Level mínimo, Sockets mínimos e 56 atributos em Grade 4xN
      - Ranking visual limpo + painel detalhado PoB2 com ações em 1 clique
    """

    def _init_upgrade_finder(self, pob_dir="", builds_dir="", initial_build_path="", is_standalone=False):
        self._is_standalone = is_standalone
        self._initial_build_path = (initial_build_path or "").strip()
        self._active_picker = None

        self.title("PoE2 Nexus — Procurar Itens & Upgrades (PoB2 + Trade2)")
        self.configure(fg_color=BG_APP)
        self.geometry("1060x660")
        self.minsize(880, 520)

        self.pob_dir = pob_dir or find_pob2_install_dir()
        self.builds_dir = builds_dir or find_pob2_builds_dir(pob_dir=self.pob_dir)
        self.builds_list = list_pob2_builds(self.builds_dir)
        self.current_build_path = ""
        self.current_build_info = None
        self.equipped_slots = {}

        eco = load_economy_cache() or {}
        self.leagues = eco.get("leagues") or [eco.get("league") or "Conquerors of Wraeclast"]
        self.active_league = eco.get("league") or self.leagues[0]

        self.engine_ready = False
        self._searching = False
        self._last_result = None
        self._selected_upgrade = None
        self._result_cards = []
        self._req_expanded = self._get_logical_screen_height() > 780

        self.worker = _UpgradePoBWorker(pob_dir=self.pob_dir, builds_dir=self.builds_dir)
        self.protocol("WM_DELETE_WINDOW", self.on_closing)

        self._build_ui()
        auto_fit_window(self, min_w=920, min_h=560, pad_w=20, pad_h=18, center=True)
        self.after(80, lambda: auto_fit_window(self, min_w=920, min_h=560, pad_w=20, pad_h=18, center=True))
        self._start_engine_warmup()

    def _get_logical_screen_height(self):
        """Retorna a altura lógica da tela descontando a escala DPI do CustomTkinter."""
        try:
            scale = 1.0
            if hasattr(self, "_get_window_scaling"):
                scale = max(0.5, float(self._get_window_scaling()))
            return int((self.winfo_screenheight() or 720) / scale)
        except Exception:
            return 720

    def bring_to_front(self):
        try:
            self.deiconify()
            self.lift()
            self.attributes("-topmost", True)
            self.focus_force()
            self.after(220, lambda: self.winfo_exists() and self.attributes("-topmost", False))
        except Exception:
            pass

    def sync_build_from_profile(self, build_path):
        target = (build_path or "").strip()
        if not target or not os.path.isfile(target) or target == self.current_build_path:
            return
        self.builds_list = list_pob2_builds(self.builds_dir)
        build_labels = [b["label"] for b in self.builds_list] or ["(Nenhuma build .xml)"]
        self.combo_builds.configure(values=build_labels)
        for b in self.builds_list:
            if os.path.normcase(b["path"]) == os.path.normcase(target):
                self.combo_builds.set(b["label"])
                if self.engine_ready:
                    self._load_build_path(b["path"])
                else:
                    self._initial_build_path = b["path"]
                return

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # === ROW 0: CABEÇALHO MODERNO (Título + Status Build + Build + Liga) ===
        hdr = ctk.CTkFrame(self, fg_color=BG_CARD, corner_radius=12, border_width=1, border_color=BORDER_SUBTLE)
        hdr.grid(row=0, column=0, padx=12, pady=(10, 6), sticky="ew")
        hdr.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            hdr,
            text="🔍 Procurar Itens & Upgrades",
            font=ctk.CTkFont(size=17, weight="bold"),
            text_color=TEXT_PRIMARY,
        ).grid(row=0, column=0, padx=(14, 10), pady=(8, 3), sticky="w")

        self.label_char_summary = ctk.CTkLabel(
            hdr,
            text="⏳ Inicializando motor do Path of Building 2...",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#f59e0b",
            anchor="w",
        )
        self.label_char_summary.grid(row=0, column=1, padx=4, pady=(8, 3), sticky="ew")

        ctk.CTkLabel(hdr, text="Build:", font=ctk.CTkFont(size=11, weight="bold"), text_color=TEXT_MUTED).grid(row=0, column=2, padx=(6, 4), pady=(8, 3))
        build_labels = [b["label"] for b in self.builds_list] or ["(Nenhuma build .xml)"]
        self.combo_builds = ctk.CTkComboBox(
            hdr, values=build_labels, width=148, height=28,
            fg_color=BG_INPUT, border_color=BORDER_ACCENT, button_color="#1e293b",
            command=self._on_build_selected,
        )
        self.combo_builds.grid(row=0, column=3, padx=4, pady=(8, 3))

        ctk.CTkLabel(hdr, text="Liga:", font=ctk.CTkFont(size=11, weight="bold"), text_color=TEXT_MUTED).grid(row=0, column=4, padx=(8, 4), pady=(8, 3))
        self.combo_league = ctk.CTkComboBox(
            hdr, values=self.leagues, width=180, height=28,
            fg_color=BG_INPUT, border_color=BORDER_ACCENT, button_color="#1e293b",
        )
        self.combo_league.set(self.active_league)
        self.combo_league.grid(row=0, column=5, padx=(4, 12), pady=(8, 3))

        self.label_status = ctk.CTkLabel(
            hdr,
            text="Configure os filtros abaixo e clique em 'Buscar Melhor Upgrade' para simular itens reais do Trade2 no seu PoB2.",
            font=ctk.CTkFont(size=11),
            text_color=TEXT_MUTED,
            anchor="w",
        )
        self.label_status.grid(row=1, column=0, columnspan=5, padx=14, pady=(0, 8), sticky="ew")

        self.btn_open_trade_search = ctk.CTkButton(
            hdr,
            text="🌐 Abrir Busca no Trade2",
            width=168,
            height=26,
            corner_radius=7,
            fg_color="#1d4ed8",
            hover_color="#1e40af",
            font=ctk.CTkFont(size=11, weight="bold"),
            state="disabled",
            command=self._open_trade_url,
        )
        self.btn_open_trade_search.grid(row=1, column=5, padx=(4, 12), pady=(0, 8), sticky="e")

        # === ROW 1: DECK DE FILTROS SIMÉTRICO (FILEIRAS COM 4 COLUNAS IGUAIS!) ===
        card_filters = ctk.CTkFrame(self, fg_color=BG_CARD, corner_radius=12, border_width=1, border_color=BORDER_SUBTLE)
        card_filters.grid(row=1, column=0, padx=12, pady=(0, 6), sticky="ew")
        card_filters.grid_columnconfigure(0, weight=1)

        # --- FILEIRA 1 (4 colunas iguais): Slot | Base Defesa | Tipo de Arma | Raridade ---
        grid_main = ctk.CTkFrame(card_filters, fg_color="transparent")
        grid_main.grid(row=0, column=0, padx=10, pady=(7, 4), sticky="ew")
        for c in range(4):
            grid_main.grid_columnconfigure(c, weight=1, uniform="fcol")

        def _make_field(parent, r, c, title_txt, title_col=TEXT_MUTED):
            box = ctk.CTkFrame(parent, fg_color=BG_CARD_INNER, corner_radius=8, border_width=1, border_color=BORDER_SUBTLE)
            box.grid(row=r, column=c, padx=4, pady=3, sticky="nsew")
            box.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(
                box,
                text=title_txt,
                font=ctk.CTkFont(size=10, weight="bold"),
                text_color=title_col,
                anchor="w",
            ).grid(row=0, column=0, padx=8, pady=(4, 2), sticky="w")
            return box

        # Col 0: Slot
        b_slot = _make_field(grid_main, 0, 0, "SLOT DO EQUIPAMENTO")
        slot_names = [s[0] for s in UPGRADE_SLOTS]
        self.combo_slot = ctk.CTkComboBox(
            b_slot, values=slot_names, height=28,
            fg_color=BG_INPUT, border_color=BORDER_ACCENT, button_color="#1e293b",
            command=self._on_slot_changed,
        )
        self.combo_slot.set("Helmet")
        self.combo_slot.grid(row=1, column=0, padx=8, pady=(0, 7), sticky="ew")

        # Col 1: Base Defesa
        b_def = _make_field(grid_main, 0, 1, "BASE DEFENSIVA")
        armour_base_labels = [b[0] for b in ARMOUR_BASE_OPTIONS]
        self.combo_armour_base = ctk.CTkComboBox(
            b_def, values=armour_base_labels, height=28,
            fg_color=BG_INPUT, border_color=BORDER_ACCENT, button_color="#1e293b",
        )
        self.combo_armour_base.set(armour_base_labels[0])
        self.combo_armour_base.grid(row=1, column=0, padx=8, pady=(0, 7), sticky="ew")

        # Col 2: Tipo de Arma (ou Tipo de Joia quando um Jewel Socket está selecionado!)
        b_wpn = ctk.CTkFrame(grid_main, fg_color=BG_CARD_INNER, corner_radius=8, border_width=1, border_color=BORDER_SUBTLE)
        b_wpn.grid(row=0, column=2, padx=4, pady=4, sticky="nsew")
        b_wpn.grid_columnconfigure(0, weight=1)
        self.label_weapon_type_hdr = ctk.CTkLabel(
            b_wpn,
            text="TIPO DE ARMA / OFFHAND",
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color=TEXT_MUTED,
            anchor="w",
        )
        self.label_weapon_type_hdr.grid(row=0, column=0, padx=8, pady=(5, 2), sticky="w")
        weapon_labels = [w[0] for w in WEAPON_CATEGORY_OPTIONS]
        self._combo_type_mode = "weapon"
        self.combo_weapon_type = ctk.CTkComboBox(
            b_wpn, values=weapon_labels, height=28,
            fg_color=BG_INPUT, border_color=BORDER_ACCENT, button_color="#1e293b",
            command=self._on_weapon_type_changed,
        )
        self.combo_weapon_type.set(weapon_labels[0])
        self.combo_weapon_type.configure(state="disabled")
        self.combo_weapon_type.grid(row=1, column=0, padx=8, pady=(0, 7), sticky="ew")

        # Col 3: Raridade
        b_rar = _make_field(grid_main, 0, 3, "RARIDADE", title_col="#fb923c")
        rarity_labels = [r[0] for r in RARITY_MODE_OPTIONS]
        self.combo_rarity = ctk.CTkComboBox(
            b_rar, values=rarity_labels, height=28,
            fg_color=BG_INPUT, border_color=BORDER_ACCENT, button_color="#1e293b",
        )
        self.combo_rarity.set(rarity_labels[0])
        self.combo_rarity.grid(row=1, column=0, padx=8, pady=(0, 7), sticky="ew")

        # --- FILEIRA 2 (4 colunas iguais): Orçamento | Nível Máx. | Corrupted | iLvl & Sockets ---
        # Col 0: Preço Máx. + Moeda
        b_price = _make_field(grid_main, 1, 0, "ORÇAMENTO MÁXIMO", title_col="#facc15")
        p_row = ctk.CTkFrame(b_price, fg_color="transparent")
        p_row.grid(row=1, column=0, padx=8, pady=(0, 7), sticky="ew")
        p_row.grid_columnconfigure(0, weight=1)
        p_row.grid_columnconfigure(1, weight=1)
        self.entry_max_price = ctk.CTkEntry(
            p_row, height=28, fg_color=BG_INPUT, border_color=BORDER_ACCENT, justify="center",
        )
        self.entry_max_price.insert(0, "5")
        self.entry_max_price.grid(row=0, column=0, padx=(0, 4), sticky="ew")
        self.combo_currency = ctk.CTkComboBox(
            p_row, values=list(CURRENCY_UI_TO_API.keys()), height=28,
            fg_color=BG_INPUT, border_color=BORDER_ACCENT, button_color="#1e293b",
        )
        self.combo_currency.set("Exalted")
        self.combo_currency.grid(row=0, column=1, sticky="ew")

        # Col 1: Nível Máximo do Personagem
        b_lvl = _make_field(grid_main, 1, 1, "NÍVEL REQUERIDO")
        l_row = ctk.CTkFrame(b_lvl, fg_color="transparent")
        l_row.grid(row=1, column=0, padx=8, pady=(0, 7), sticky="ew")
        l_row.grid_columnconfigure(0, weight=1)
        self.var_use_level = ctk.BooleanVar(value=True)
        self.chk_use_level = ctk.CTkCheckBox(
            l_row, text="Respeitar ≤", variable=self.var_use_level,
            font=ctk.CTkFont(size=11, weight="bold"), checkbox_width=16, checkbox_height=16,
        )
        self.chk_use_level.grid(row=0, column=0, sticky="w")
        self.entry_max_level = ctk.CTkEntry(
            l_row, width=54, height=28, fg_color=BG_INPUT, border_color=BORDER_ACCENT, justify="center",
        )
        self.entry_max_level.insert(0, "80")
        self.entry_max_level.grid(row=0, column=1, sticky="e")

        # Col 2: Corrupted (NOVO!)
        b_corr = _make_field(grid_main, 1, 2, "CORRUPTED")
        corr_labels = [c[0] for c in CORRUPTED_MODE_OPTIONS]
        self.combo_corrupted = ctk.CTkComboBox(
            b_corr, values=corr_labels, height=28,
            fg_color=BG_INPUT, border_color=BORDER_ACCENT, button_color="#1e293b",
        )
        self.combo_corrupted.set(corr_labels[0])
        self.combo_corrupted.grid(row=1, column=0, padx=8, pady=(0, 7), sticky="ew")

        # Col 3: iLvl Mín. & Sockets Mín. (NOVO!)
        b_meta = _make_field(grid_main, 1, 3, "ITEM LEVEL MÍN.  •  SOCKETS MÍN.")
        m_row = ctk.CTkFrame(b_meta, fg_color="transparent")
        m_row.grid(row=1, column=0, padx=8, pady=(0, 7), sticky="ew")
        m_row.grid_columnconfigure(0, weight=1)
        m_row.grid_columnconfigure(1, weight=1)
        self.entry_min_ilvl = ctk.CTkEntry(
            m_row, height=28, fg_color=BG_INPUT, border_color=BORDER_ACCENT,
            placeholder_text="iLvl ≥", justify="center",
        )
        self.entry_min_ilvl.grid(row=0, column=0, padx=(0, 4), sticky="ew")
        self.entry_min_sockets = ctk.CTkEntry(
            m_row, height=28, fg_color=BG_INPUT, border_color=BORDER_ACCENT,
            placeholder_text="Sock ≥", justify="center",
        )
        self.entry_min_sockets.grid(row=0, column=1, sticky="ew")

        # --- FILEIRA 3: Objetivo (EHP / DPS / Equilibrado) + Compra Instantânea + Botão Buscar ---
        bar_action = ctk.CTkFrame(card_filters, fg_color=BG_CARD_INNER, corner_radius=8, border_width=1, border_color=BORDER_SUBTLE)
        bar_action.grid(row=1, column=0, padx=16, pady=(0, 6), sticky="ew")
        bar_action.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            bar_action,
            text="PRIORIZAR:",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=TEXT_MUTED,
        ).grid(row=0, column=0, padx=(10, 8), pady=7, sticky="w")

        self.seg_objective = ctk.CTkSegmentedButton(
            bar_action,
            values=list(OBJECTIVE_UI_TO_KEY.keys()),
            height=30,
            selected_color=ACCENT_INDIGO,
            selected_hover_color=ACCENT_INDIGO_HOV,
            unselected_color="#162033",
            unselected_hover_color="#243450",
            font=ctk.CTkFont(size=12, weight="bold"),
        )
        self.seg_objective.set("🛡️ EHP")
        self.seg_objective.grid(row=0, column=1, padx=(0, 12), pady=7, sticky="ew")

        self.var_instant_buyout = ctk.BooleanVar(value=True)
        ctk.CTkSwitch(
            bar_action,
            text="⚡ Compra Instantânea",
            variable=self.var_instant_buyout,
            font=ctk.CTkFont(size=12, weight="bold"),
            progress_color=ACCENT_EMERALD,
        ).grid(row=0, column=2, padx=(4, 14), pady=7)

        self.btn_search = ctk.CTkButton(
            bar_action,
            text="⚡ Buscar Melhor Upgrade",
            height=34,
            width=220,
            corner_radius=8,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=ACCENT_EMERALD,
            hover_color=ACCENT_EMERALD_HOV,
            text_color="#052e16",
            command=self.start_upgrade_search,
        )
        self.btn_search.grid(row=0, column=3, padx=(0, 8), pady=6, sticky="e")

        # --- FILEIRA 4: 4 SLOTS DE ATRIBUTOS OBRIGATÓRIOS EM GRADE 2×2 RECOLHÍVEL ---
        req_card = ctk.CTkFrame(card_filters, fg_color=BG_CARD_INNER, corner_radius=8, border_width=1, border_color=BORDER_SUBTLE)
        req_card.grid(row=2, column=0, padx=14, pady=(0, 8), sticky="ew")
        req_card.grid_columnconfigure(0, weight=1)

        req_hdr = ctk.CTkFrame(req_card, fg_color="transparent")
        req_hdr.grid(row=0, column=0, padx=8, pady=(4, 4), sticky="ew")
        req_hdr.grid_columnconfigure(0, weight=1)

        self.btn_toggle_req_mods = ctk.CTkButton(
            req_hdr,
            text="",
            height=26,
            corner_radius=6,
            fg_color="transparent",
            hover_color="#162033",
            text_color=ACCENT_SKY,
            font=ctk.CTkFont(size=11, weight="bold"),
            anchor="w",
            command=self._toggle_required_mods,
        )
        self.btn_toggle_req_mods.grid(row=0, column=0, padx=(0, 8), sticky="ew")

        ctk.CTkButton(
            req_hdr,
            text="🧹 Limpar Todos",
            width=112,
            height=24,
            corner_radius=6,
            fg_color="#1e293b",
            hover_color="#334155",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self._clear_required_mods,
        ).grid(row=0, column=1, sticky="e")

        self._req_slots_container = ctk.CTkFrame(req_card, fg_color="transparent")
        self._req_slots_container.grid_columnconfigure(0, weight=1, uniform="rcol")
        self._req_slots_container.grid_columnconfigure(1, weight=1, uniform="rcol")

        self._req_slots = []
        for idx_slot in range(1, 5):
            r_i = 0 if idx_slot <= 2 else 1
            c_i = (idx_slot - 1) % 2
            slot_box = ctk.CTkFrame(self._req_slots_container, fg_color="transparent")
            slot_box.grid(row=r_i, column=c_i, padx=8, pady=(2, 6 if r_i == 1 else 2), sticky="ew")
            slot_box.grid_columnconfigure(0, weight=1)

            entry_min = ctk.CTkEntry(
                slot_box, width=60, height=28,
                fg_color=BG_INPUT, border_color=BORDER_ACCENT,
                placeholder_text="mín", justify="center",
            )
            selector = _AttrSlotSelector(
                slot_box,
                slot_index=idx_slot,
                on_open_picker=lambda sel, e=entry_min, i=idx_slot: self._open_attr_grid_picker(sel, e, i),
            )
            selector.button.grid(row=0, column=0, padx=(0, 6), sticky="ew")

            ctk.CTkLabel(slot_box, text="≥", font=ctk.CTkFont(size=13, weight="bold"), text_color=TEXT_MUTED).grid(row=0, column=1, padx=(0, 4))
            entry_min.grid(row=0, column=2, padx=(0, 4))

            ctk.CTkButton(
                slot_box,
                text="✕",
                width=28,
                height=28,
                corner_radius=6,
                fg_color="#1e293b",
                hover_color="#7f1d1d",
                font=ctk.CTkFont(size=11, weight="bold"),
                command=lambda s=selector, e=entry_min: self._clear_single_req_slot(s, e),
            ).grid(row=0, column=3)

            self._req_slots.append((selector, entry_min))

        if self._req_expanded:
            self._req_slots_container.grid(row=1, column=0, sticky="ew")
        self._update_req_toggle_label()

        # Compatibilidade retroativa de atributos
        self.combo_req1, self.entry_req1_min = self._req_slots[0]
        self.combo_req2, self.entry_req2_min = self._req_slots[1]
        self.combo_req3, self.entry_req3_min = self._req_slots[2]
        self.combo_req4, self.entry_req4_min = self._req_slots[3]

        # === ROW 2: PAINEL DIVIDIDO (ESQUERDA: RANKING | DIREITA: DETALHES POB2) ===
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.grid(row=2, column=0, padx=12, pady=(0, 10), sticky="nsew")
        body.grid_columnconfigure(0, weight=11)
        body.grid_columnconfigure(1, weight=9)
        body.grid_rowconfigure(0, weight=1)

        # Painel Esquerdo: Lista de Upgrades
        left_panel = ctk.CTkFrame(body, fg_color=BG_CARD, corner_radius=12, border_width=1, border_color=BORDER_SUBTLE)
        left_panel.grid(row=0, column=0, padx=(0, 8), sticky="nsew")
        left_panel.grid_columnconfigure(0, weight=1)
        left_panel.grid_rowconfigure(1, weight=1)

        self.label_list_header = ctk.CTkLabel(
            left_panel,
            text="🏆 Ranking de Upgrades (clique em um item para ver o comparativo completo do PoB2)",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#e2e8f0",
            anchor="w",
        )
        self.label_list_header.grid(row=0, column=0, padx=12, pady=(8, 4), sticky="ew")

        self.scroll_results = ctk.CTkScrollableFrame(left_panel, fg_color="#080c15", corner_radius=8)
        self.scroll_results.grid(row=1, column=0, padx=8, pady=(2, 8), sticky="nsew")
        self.scroll_results.grid_columnconfigure(0, weight=1)

        # Painel Direito: Comparativo Colorido PoB2 + Ações sempre visíveis
        right_panel = ctk.CTkFrame(body, fg_color=BG_CARD, corner_radius=12, border_width=1, border_color=BORDER_SUBTLE)
        right_panel.grid(row=0, column=1, padx=(4, 0), sticky="nsew")
        right_panel.grid_columnconfigure(0, weight=1)
        right_panel.grid_rowconfigure(2, weight=1)

        self.label_detail_title = ctk.CTkLabel(
            right_panel,
            text="Nenhum item selecionado",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#facc15",
            anchor="center",
        )
        self.label_detail_title.grid(row=0, column=0, padx=10, pady=(8, 2), sticky="ew")

        self.label_detail_meta = ctk.CTkLabel(
            right_panel,
            text="Faça uma busca e clique em um upgrade à esquerda.",
            font=ctk.CTkFont(size=11),
            text_color=TEXT_MUTED,
            anchor="center",
        )
        self.label_detail_meta.grid(row=1, column=0, padx=10, pady=(0, 5), sticky="ew")

        detail_text_wrap = ctk.CTkFrame(
            right_panel,
            fg_color="#080c15",
            corner_radius=6,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )
        detail_text_wrap.grid(row=2, column=0, padx=10, pady=(0, 6), sticky="nsew")
        detail_text_wrap.grid_columnconfigure(0, weight=1)
        detail_text_wrap.grid_rowconfigure(0, weight=1)

        self.text_detail = tk.Text(
            detail_text_wrap,
            bg="#080c15",
            fg="#f8fafc",
            bd=0,
            highlightthickness=0,
            font=("Segoe UI", 10),
            wrap="word",
            height=6,
            padx=8,
            pady=6,
            state="disabled",
        )
        self.text_detail.grid(row=0, column=0, padx=(2, 0), pady=2, sticky="nsew")

        detail_scroll = ctk.CTkScrollbar(
            detail_text_wrap,
            orientation="vertical",
            command=self.text_detail.yview,
            width=14,
            fg_color="#080c15",
            button_color="#1e293b",
            button_hover_color="#334155",
        )
        detail_scroll.grid(row=0, column=1, padx=(2, 2), pady=2, sticky="ns")
        self.text_detail.configure(yscrollcommand=detail_scroll.set)

        row_detail_btns = ctk.CTkFrame(right_panel, fg_color="transparent")
        row_detail_btns.grid(row=3, column=0, padx=10, pady=(0, 8), sticky="ew")
        row_detail_btns.grid_columnconfigure(0, weight=1)
        row_detail_btns.grid_columnconfigure(1, weight=1)

        self.btn_buy_on_trade = ctk.CTkButton(
            row_detail_btns,
            text="🛒 Abrir Este Item no Trade2 (Ir para Hideout)",
            height=34,
            corner_radius=8,
            fg_color=ACCENT_EMERALD,
            hover_color=ACCENT_EMERALD_HOV,
            text_color="#052e16",
            font=ctk.CTkFont(size=12, weight="bold"),
            state="disabled",
            command=self._open_selected_item_on_trade,
        )
        self.btn_buy_on_trade.grid(row=0, column=0, columnspan=2, pady=(0, 5), sticky="ew")

        self.btn_copy_whisper = ctk.CTkButton(
            row_detail_btns,
            text="📋 Copiar Whisper",
            height=28,
            corner_radius=7,
            fg_color="#0f766e",
            hover_color="#115e59",
            font=ctk.CTkFont(size=11, weight="bold"),
            state="disabled",
            command=self._copy_selected_whisper,
        )
        self.btn_copy_whisper.grid(row=1, column=0, padx=(0, 4), sticky="ew")

        self.btn_copy_item = ctk.CTkButton(
            row_detail_btns,
            text="📄 Copiar Item (PoB2)",
            height=28,
            corner_radius=7,
            fg_color="#1e293b",
            hover_color="#334155",
            font=ctk.CTkFont(size=11, weight="bold"),
            state="disabled",
            command=self._copy_selected_item_text,
        )
        self.btn_copy_item.grid(row=1, column=1, padx=(4, 0), sticky="ew")

    # --- SELETOR EM GRADE & TOGGLE DE ATRIBUTOS OBRIGATÓRIOS ---
    def _count_active_req_mods(self):
        return sum(1 for sel, _e in getattr(self, "_req_slots", []) if sel.get() != "(Nenhum)")

    def _update_req_toggle_label(self):
        if not hasattr(self, "btn_toggle_req_mods"):
            return
        active = self._count_active_req_mods()
        total_opts = max(0, len(REQUIRED_MOD_OPTIONS) - 1)
        if self._req_expanded:
            txt = f"▴ Recolher Atributos Obrigatórios ({active}/4 ativos • {total_opts} opções)"
        else:
            txt = f"▾ Mostrar Atributos Obrigatórios ({active}/4 ativos • {total_opts} opções)"
        self.btn_toggle_req_mods.configure(text=txt)

    def _toggle_required_mods(self):
        self._req_expanded = not self._req_expanded
        if self._req_expanded:
            self._req_slots_container.grid(row=1, column=0, sticky="ew")
        else:
            self._req_slots_container.grid_remove()
        self._update_req_toggle_label()

    def _open_attr_grid_picker(self, selector, min_entry, slot_index):
        try:
            if self._active_picker is not None and self._active_picker.winfo_exists():
                self._active_picker.destroy()
        except Exception:
            pass

        def _picked(label):
            selector.set(label)
            self._on_req_mod_selected(label, min_entry)
            self._update_req_toggle_label()

        self._active_picker = _AttributeGridPicker(
            self,
            current_label=selector.get(),
            on_pick=_picked,
            slot_index=slot_index,
        )

    def _clear_single_req_slot(self, selector, min_entry):
        selector.set("(Nenhum)")
        min_entry.delete(0, "end")
        self._update_req_toggle_label()

    # --- INICIALIZAÇÃO DO MOTOR POB2 ---
    def _start_engine_warmup(self):
        if not self.pob_dir:
            self.label_char_summary.configure(
                text="❌ Path of Building (PoE2) não encontrado em %APPDATA%.",
                text_color="#ef4444",
            )
            return

        def _after_init(res):
            if not self.winfo_exists():
                return
            if not res.get("ok"):
                err = res.get("error", "Falha ao inicializar PoB2")
                self.after(0, lambda e=err: self.winfo_exists() and self.label_char_summary.configure(text=f"❌ {e}", text_color="#ef4444"))
                return
            self.engine_ready = True
            if self.builds_list:
                chosen = self.builds_list[0]
                if self._initial_build_path:
                    for b in self.builds_list:
                        if os.path.normcase(b["path"]) == os.path.normcase(self._initial_build_path):
                            chosen = b
                            break
                self.after(0, lambda lbl=chosen["label"]: self.winfo_exists() and self.combo_builds.set(lbl))
                self._load_build_path(chosen["path"])
            else:
                self.after(0, lambda: self.winfo_exists() and self.label_char_summary.configure(
                    text="⚠ Nenhuma build .xml encontrada em Documents\\Path of Building (PoE2)\\Builds.",
                    text_color="#f59e0b",
                ))

        self.worker.submit("init", None, _after_init)

    def _on_build_selected(self, label):
        for b in self.builds_list:
            if b["label"] == label:
                self._load_build_path(b["path"])
                return

    def _load_build_path(self, path):
        self.current_build_path = path
        self.equipped_slots = detect_equipped_slots_from_xml(path, pob_dir=self.pob_dir)
        lbl = os.path.splitext(os.path.basename(path))[0]
        self.after(0, lambda: self.label_char_summary.configure(text=f"⏳ Carregando '{lbl}' no PoB2...", text_color="#f59e0b"))

        def _done(res):
            self.after(0, lambda r=res: self._apply_loaded_build(r))

        self.worker.submit("load_file", path, _done)

    def _apply_loaded_build(self, res):
        if not self.winfo_exists():
            return
        if not res or not res.get("ok"):
            err = (res or {}).get("error", "Erro ao carregar build")
            self.label_char_summary.configure(text=f"❌ {err}", text_color="#ef4444")
            return
        self.current_build_info = res
        name = res.get("build_name", "Build")
        lvl = int(res.get("character_level") or 0)
        full_dps = float(res.get("full_dps") or res.get("combined_dps") or 0.0)
        ehp = float(res.get("total_ehp") or 0.0)

        dps_compact = f"{full_dps / 1000:.1f}k" if full_dps >= 10000 else f"{full_dps:,.0f}"
        ehp_compact = f"{ehp / 1000:.1f}k" if ehp >= 10000 else f"{ehp:,.0f}"
        self.label_char_summary.configure(
            text=f"🟢 {name} (Lvl {lvl})  •  DPS: {dps_compact}  |  EHP: {ehp_compact}",
            text_color="#34d399",
        )
        if lvl > 0:
            self.entry_max_level.delete(0, "end")
            self.entry_max_level.insert(0, str(lvl))

        # Atualiza dinamicamente os Jewel Sockets alocados da build no seletor de slots!
        jewel_sockets = res.get("jewel_sockets") or []
        base_slots = [s[0] for s in UPGRADE_SLOTS]
        jewel_slot_keys = []
        # Limpa entradas antigas de Jewel Socket em self.equipped_slots
        for old_k in [k for k in list(self.equipped_slots.keys()) if is_jewel_slot(k)]:
            self.equipped_slots.pop(old_k, None)
        for js in jewel_sockets:
            idx = int(js.get("index") or (len(jewel_slot_keys) + 1))
            jkey = f"Jewel #{idx}"
            jewel_slot_keys.append(jkey)
            self.equipped_slots[jkey] = {
                "name": js.get("item_name") or "",
                "base": js.get("base_name") or "",
                "pob_slot_name": js.get("slot_name") or "",
                "pob_slot_label": js.get("slot_label") or f"Socket #{idx}",
                "empty": bool(js.get("empty")),
                "is_jewel_socket": True,
                "weapon_category": "",
                "stats": {},
            }
        if not jewel_slot_keys:
            jewel_slot_keys = ["Jewel #1"]

        all_slots = base_slots + jewel_slot_keys
        cur_slot = self.combo_slot.get()
        self.combo_slot.configure(values=all_slots)
        if cur_slot not in all_slots:
            self.combo_slot.set(all_slots[0])
            self._on_slot_changed(all_slots[0])
        else:
            self._on_slot_changed(cur_slot)

    def _on_req_mod_selected(self, label, min_entry):
        _, default_min = REQUIRED_MOD_BY_LABEL.get(label, ("", 0))
        min_entry.delete(0, "end")
        if default_min > 0:
            min_entry.insert(0, str(default_min))

    def _clear_required_mods(self):
        default_lbl = REQUIRED_MOD_OPTIONS[0][0]
        for selector, entry in self._req_slots:
            selector.set(default_lbl)
            entry.delete(0, "end")
        self._update_req_toggle_label()

    def _collect_required_mods(self):
        out = []
        for selector, entry in self._req_slots:
            lbl = selector.get()
            sid, default_min = REQUIRED_MOD_BY_LABEL.get(lbl, ("", 0))
            if not sid:
                continue
            raw_m = entry.get().replace(",", ".").strip()
            try:
                val_min = float(raw_m) if raw_m else float(default_min)
            except Exception:
                val_min = float(default_min)
            out.append({"id": sid, "label": lbl, "min": max(0.0, val_min)})
        return out

    def _sync_base_defense_state(self):
        slot = self.combo_slot.get()
        is_armour_slot = slot in ("Helmet", "Body Armour", "Gloves", "Boots")
        if slot in WEAPON_SLOT_KEYS:
            w_lbl = self.combo_weapon_type.get()
            pob_slot = resolve_pob_slot_name(slot)
            eq_cat = ((self.equipped_slots.get(pob_slot) or self.equipped_slots.get(slot)) or {}).get("weapon_category", "")
            is_shield = ("Shields" in w_lbl) or (w_lbl.startswith("Auto") and eq_cat == "armour.shield")
            is_armour_slot = is_shield
        self.combo_armour_base.configure(state="normal" if is_armour_slot else "disabled")

    def _on_weapon_type_changed(self, _val):
        self._sync_base_defense_state()

    def _on_slot_changed(self, _val):
        slot = self.combo_slot.get()
        if is_jewel_slot(slot):
            if self._combo_type_mode != "jewel":
                j_labels = [j[0] for j in JEWEL_TYPE_OPTIONS]
                self.label_weapon_type_hdr.configure(text="💎 TIPO DE JOIA", text_color=ACCENT_SKY)
                self.combo_weapon_type.configure(values=j_labels, state="normal")
                self.combo_weapon_type.set(j_labels[0])
                self._combo_type_mode = "jewel"
            else:
                self.combo_weapon_type.configure(state="normal")
        elif slot in WEAPON_SLOT_KEYS:
            if self._combo_type_mode != "weapon":
                w_labels = [w[0] for w in WEAPON_CATEGORY_OPTIONS]
                self.label_weapon_type_hdr.configure(text="TIPO DE ARMA / OFFHAND", text_color=TEXT_MUTED)
                self.combo_weapon_type.configure(values=w_labels, state="normal")
                self.combo_weapon_type.set(w_labels[0])
                self._combo_type_mode = "weapon"
            else:
                self.combo_weapon_type.configure(state="normal")
        else:
            if self._combo_type_mode != "weapon":
                w_labels = [w[0] for w in WEAPON_CATEGORY_OPTIONS]
                self.label_weapon_type_hdr.configure(text="TIPO DE ARMA / OFFHAND", text_color=TEXT_MUTED)
                self.combo_weapon_type.configure(values=w_labels)
                self.combo_weapon_type.set(w_labels[0])
                self._combo_type_mode = "weapon"
            self.combo_weapon_type.configure(state="disabled")
        self._sync_base_defense_state()
        self._update_slot_hint()

    def _update_slot_hint(self):
        slot = self.combo_slot.get()
        pob_slot = resolve_pob_slot_name(slot)
        eq = self.equipped_slots.get(slot) or self.equipped_slots.get(pob_slot)
        if is_jewel_slot(slot):
            if eq and eq.get("name"):
                eq_txt = f"{eq['name']}" + (f" ({eq['base']})" if eq.get("base") and eq["base"] != eq["name"] else "")
                s_lbl = eq.get("pob_slot_label") or slot
                self.label_status.configure(
                    text=f"💎 Equipado em {slot} ({s_lbl}): {eq_txt}  •  Escolha o Tipo de Joia e clique em 'Buscar Melhor Upgrade'.",
                    text_color="#cbd5e1",
                )
            elif eq and eq.get("empty"):
                s_lbl = eq.get("pob_slot_label") or slot
                self.label_status.configure(
                    text=f"💎 {slot} ({s_lbl}) está VAZIO na árvore  •  Qualquer joia compatível será um upgrade direto!",
                    text_color="#34d399",
                )
            else:
                self.label_status.configure(
                    text=f"💎 Buscando Joias para {slot}  •  Escolha Emerald / Ruby / Sapphire / Diamond ou Todas.",
                    text_color="#94a3b8",
                )
            return
        if eq and eq.get("name"):
            eq_txt = f"{eq['name']}" + (f" ({eq['base']})" if eq.get("base") and eq["base"] != eq["name"] else "")
            wcat = eq.get("weapon_category") or ""
            cat_tag = ""
            if slot in WEAPON_SLOT_KEYS and wcat:
                cat_lbl = next((lbl for lbl, cid in WEAPON_CATEGORY_OPTIONS if cid == wcat), wcat)
                cat_tag = f" • Auto: {cat_lbl}"
            self.label_status.configure(
                text=f"Equipado em {slot}: {eq_txt}{cat_tag}  •  Ajuste os filtros e clique em 'Buscar Melhor Upgrade'.",
                text_color="#cbd5e1",
            )
        elif slot in WEAPON_SLOT_KEYS:
            self.label_status.configure(
                text=f"Slot {slot} vazio na build atual  •  Escolha o Tipo de Arma e clique em 'Buscar Melhor Upgrade'.",
                text_color="#94a3b8",
            )

    @staticmethod
    def _parse_optional_int(entry):
        raw = (entry.get() or "").strip()
        if not raw:
            return None
        try:
            v = int(float(raw.replace(",", ".")))
            return v if v > 0 else None
        except Exception:
            return None

    # --- BUSCA DE UPGRADES ---
    def start_upgrade_search(self):
        if self._searching:
            return
        if not self.engine_ready or not self.current_build_info:
            self.label_status.configure(text="⚠ Aguarde a build do PoB2 terminar de carregar.", text_color="#f59e0b")
            return

        slot_key = self.combo_slot.get()
        league = (self.combo_league.get() or "Conquerors of Wraeclast").strip()
        objective = OBJECTIVE_UI_TO_KEY.get(self.seg_objective.get(), "ehp")
        currency = CURRENCY_UI_TO_API.get(self.combo_currency.get(), "exalted")

        try:
            max_price = float(self.entry_max_price.get().replace(",", ".").strip())
            if max_price <= 0:
                max_price = None
        except Exception:
            max_price = None

        max_level = None
        if self.var_use_level.get():
            try:
                max_level = max(1, int(self.entry_max_level.get().strip()))
            except Exception:
                max_level = int(self.current_build_info.get("character_level") or 0) or None

        weapon_cat = ""
        if is_jewel_slot(slot_key):
            weapon_cat = JEWEL_TYPE_BY_LABEL.get(self.combo_weapon_type.get(), "")
        elif slot_key in WEAPON_SLOT_KEYS:
            w_lbl = self.combo_weapon_type.get()
            for lbl, cat_id in WEAPON_CATEGORY_OPTIONS:
                if lbl == w_lbl:
                    weapon_cat = cat_id
                    break

        armour_base_type = ""
        if self.combo_armour_base.cget("state") == "normal":
            armour_base_type = ARMOUR_BASE_BY_LABEL.get(self.combo_armour_base.get(), "")

        rarity_mode = RARITY_MODE_BY_LABEL.get(self.combo_rarity.get(), "all")
        corrupted_mode = CORRUPTED_MODE_BY_LABEL.get(self.combo_corrupted.get(), "any")
        min_ilvl = self._parse_optional_int(self.entry_min_ilvl)
        min_sockets = self._parse_optional_int(self.entry_min_sockets)
        instant_buyout = bool(self.var_instant_buyout.get())
        required_mods = self._collect_required_mods()

        self._searching = True
        self.btn_search.configure(state="disabled", text="⏳ Buscando...")
        self.btn_open_trade_search.configure(state="disabled")
        self.label_status.configure(text=f"⏳ Iniciando busca multi-ângulo para {slot_key}...", text_color="#f59e0b")

        def _progress(msg):
            try:
                self.after(0, lambda m=msg: self.winfo_exists() and self.label_status.configure(text=f"⏳ {m}", text_color="#f59e0b"))
            except Exception:
                pass

        def _done(res):
            try:
                if res and res.get("ok"):
                    self.after(0, lambda r=res: self.winfo_exists() and self._on_search_finished(r))
                else:
                    err = (res or {}).get("error", "Falha desconhecida na busca")
                    self.after(0, lambda e=err: self.winfo_exists() and self._on_search_error(e))
            except Exception:
                pass

        self.worker.submit(
            "search_upgrades",
            {
                "slot_key": slot_key,
                "league": league,
                "objective": objective,
                "currency": currency,
                "max_price": max_price,
                "max_level": max_level,
                "instant_buyout": instant_buyout,
                "weapon_category": weapon_cat,
                "armour_base_type": armour_base_type,
                "rarity_mode": rarity_mode,
                "corrupted_mode": corrupted_mode,
                "min_ilvl": min_ilvl,
                "min_sockets": min_sockets,
                "equipped_slots": self.equipped_slots,
                "required_mods": required_mods,
                "max_candidates": 30,
                "progress_cb": _progress,
            },
            _done,
        )

    def _on_search_error(self, err):
        if not self.winfo_exists():
            return
        self._searching = False
        self.btn_search.configure(state="normal", text="⚡ Buscar Melhor Upgrade")
        is_rl = ("429" in str(err)) or ("Limite da API" in str(err))
        icon = "⏳" if is_rl else "❌"
        color = "#f59e0b" if is_rl else "#ef4444"
        self.label_status.configure(text=f"{icon} {str(err)[:160]}", text_color=color)
        for child in self.scroll_results.winfo_children():
            child.destroy()
        self._result_cards = []
        ctk.CTkLabel(
            self.scroll_results,
            text=f"{icon} {err}",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=color,
            wraplength=420,
            justify="center",
        ).pack(pady=36, padx=16)

    def _on_search_finished(self, res):
        if not self.winfo_exists():
            return
        self._searching = False
        self.btn_search.configure(state="normal", text="⚡ Buscar Melhor Upgrade")
        self._last_result = res

        if res.get("trade_url"):
            self.btn_open_trade_search.configure(state="normal")

        weights_str = ", ".join(f"{w['label']}" for w in (res.get("probed_weights") or [])[:4]) or "Geral"
        upgrades = res.get("upgrades") or []
        pos_count = sum(1 for u in upgrades if u.get("is_upgrade"))
        self.label_status.configure(
            text=(
                f"🟢 {res.get('evaluated_count', 0)} itens simulados no PoB2 ({res.get('elapsed_ms', 0) / 1000:.1f}s) | "
                f"{pos_count} upgrades reais de {res.get('total_matched', 0):,} anúncios | Pesos: {weights_str}"
            ),
            text_color="#34d399" if pos_count > 0 else "#f59e0b",
        )
        self._render_results_list(upgrades, res.get("slot_key", ""))
        if upgrades:
            self._select_upgrade(upgrades[0])

    def _render_results_list(self, upgrades, slot_key):
        for child in self.scroll_results.winfo_children():
            child.destroy()
        self._result_cards = []

        if not upgrades:
            ctk.CTkLabel(
                self.scroll_results,
                text="Nenhum item encontrado nesse orçamento/filtros.\nTente aumentar o preço máximo, relaxar um atributo ou desmarcar 'Compra Instantânea'.",
                text_color=TEXT_MUTED,
                justify="center",
            ).pack(pady=28)
            return

        for u in upgrades:
            border_c = "#10b981" if u["is_upgrade"] else "#263449"
            card = ctk.CTkFrame(
                self.scroll_results,
                fg_color=BG_CARD,
                border_width=1,
                border_color=border_c,
                corner_radius=8,
                cursor="hand2",
            )
            card.pack(fill="x", pady=3, padx=3)

            row_top = ctk.CTkFrame(card, fg_color="transparent")
            row_top.pack(fill="x", padx=10, pady=(7, 2))

            rank_bg = "#059669" if u["rank"] == 1 and u["is_upgrade"] else ("#1e293b" if u["is_upgrade"] else "#334155")
            ctk.CTkLabel(
                row_top,
                text=f"#{u['rank']}",
                fg_color=rank_bg,
                text_color="#ffffff",
                font=ctk.CTkFont(size=11, weight="bold"),
                corner_radius=5,
                width=30,
            ).pack(side="left", padx=(0, 8))

            name_col = RARITY_COLORS.get(u["rarity"], "#fef08a")
            if u.get("rarity") == "UNIQUE":
                ctk.CTkLabel(
                    row_top,
                    text="ÚNICO",
                    fg_color="#7c2d12",
                    text_color="#fdba74",
                    font=ctk.CTkFont(size=10, weight="bold"),
                    corner_radius=4,
                    padx=5,
                ).pack(side="left", padx=(0, 6))
            lbl_name = ctk.CTkLabel(
                row_top,
                text=u["display_name"],
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=name_col,
                anchor="w",
            )
            lbl_name.pack(side="left", fill="x", expand=True)

            ctk.CTkLabel(
                row_top,
                text=u["price_display"],
                fg_color="#422006",
                text_color="#facc15",
                font=ctk.CTkFont(size=11, weight="bold"),
                corner_radius=5,
                padx=8,
            ).pack(side="right", padx=(6, 0))

            row_bot = ctk.CTkFrame(card, fg_color="transparent")
            row_bot.pack(fill="x", padx=10, pady=(0, 7))

            ehp_txt = f"EHP: {format_signed_pct(u['ehp_pct'])} ({format_signed_number(u['ehp_diff'])})"
            dps_txt = f"Full DPS: {format_signed_pct(u['dps_pct'])}"
            ctk.CTkLabel(
                row_bot,
                text=ehp_txt,
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=delta_color(u["ehp_diff"]),
            ).pack(side="left", padx=(0, 14))

            ctk.CTkLabel(
                row_bot,
                text=dps_txt,
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=delta_color(u["dps_diff"]),
            ).pack(side="left", padx=(0, 12))

            ilvl_tag = f"iLvl {u['ilvl']} • " if u.get("ilvl", 0) > 0 else ""
            meta_txt = f"{ilvl_tag}Lvl {u['req_level']} • {u['age'] or 'agora'} • {u['seller'][:16]}"
            ctk.CTkLabel(
                row_bot,
                text=meta_txt,
                font=ctk.CTkFont(size=10),
                text_color=TEXT_MUTED,
            ).pack(side="right")

            def _bind_click(widget, item_data=u):
                widget.bind("<Button-1>", lambda _e, d=item_data: self._select_upgrade(d))
                for ch in widget.winfo_children():
                    _bind_click(ch, item_data)

            _bind_click(card, u)
            self._result_cards.append((card, u))

    def _select_upgrade(self, u):
        self._selected_upgrade = u
        for card, item_d in self._result_cards:
            if item_d is u:
                card.configure(fg_color="#172554", border_color=ACCENT_SKY, border_width=2)
            else:
                card.configure(
                    fg_color=BG_CARD,
                    border_color="#10b981" if item_d["is_upgrade"] else "#263449",
                    border_width=1,
                )

        self.label_detail_title.configure(
            text=f"#{u['rank']}  {u['display_name']}",
            text_color=RARITY_COLORS.get(u["rarity"], "#facc15"),
        )
        self.label_detail_meta.configure(
            text=(
                f"Preço: {u['price_display']}  •  EHP: {format_signed_pct(u['ehp_pct'])}  •  "
                f"DPS: {format_signed_pct(u['dps_pct'])}  •  Vendedor: {u['seller']}"
            ),
            text_color="#e2e8f0",
        )

        self.btn_buy_on_trade.configure(state="normal", text="🛒 Abrir Este Item no Trade2 (Ir para Hideout)")
        self.btn_copy_whisper.configure(state="normal" if u.get("whisper") else "disabled")
        self.btn_copy_item.configure(state="normal")

        self.text_detail.configure(state="normal")
        self.text_detail.delete("1.0", "end")

        tt_lines = u.get("tooltip_lines") or []
        for entry in tt_lines:
            if entry.get("separator"):
                self._insert_detail_line("────────────────────────────────", "#334155")
                continue
            for subline in (entry.get("text") or "").split("\n"):
                segments = parse_pob_color_segments(subline)
                if not segments:
                    continue
                if not "".join(t for t, _ in segments).strip():
                    continue
                for seg_t, seg_c in segments:
                    tag = f"col_{seg_c}"
                    self.text_detail.tag_configure(tag, foreground=seg_c)
                    self.text_detail.insert("end", seg_t, (tag,))
                self.text_detail.insert("end", "\n")

        self._insert_detail_line("\n─── MODIFICADORES DO ITEM (TRADE2) ───", ACCENT_SKY)
        for ln in (u.get("item_text") or "").splitlines():
            if ln.startswith(("Item Class:", "Rarity:", "--------")):
                continue
            self._insert_detail_line(ln, "#cbd5e1")

        self.text_detail.configure(state="disabled")

    def _insert_detail_line(self, text, hex_color):
        tag = f"col_{hex_color}"
        self.text_detail.tag_configure(tag, foreground=hex_color)
        self.text_detail.insert("end", text + "\n", (tag,))

    def _copy_selected_whisper(self):
        if not self._selected_upgrade or not self._selected_upgrade.get("whisper"):
            return
        set_clipboard_text(self._selected_upgrade["whisper"])
        self.label_status.configure(
            text=f"📋 Whisper copiado para '{self._selected_upgrade['display_name']}'! Cole no chat do PoE2 (Ctrl+V).",
            text_color="#34d399",
        )

    def _copy_selected_item_text(self):
        if not self._selected_upgrade:
            return
        set_clipboard_text(self._selected_upgrade["item_text"])
        self.label_status.configure(
            text="📄 Texto do item copiado! Você pode colar (Ctrl+V) direto no PoB2 se quiser.",
            text_color=ACCENT_SKY,
        )

    def _open_selected_item_on_trade(self):
        u = self._selected_upgrade
        if not u:
            return
        league = (self._last_result or {}).get("league") or self.combo_league.get() or "Conquerors of Wraeclast"
        fallback_url = (self._last_result or {}).get("trade_url") or ""

        if u.get("direct_trade_url"):
            webbrowser.open(u["direct_trade_url"], new=2)
            return

        self.btn_buy_on_trade.configure(state="disabled", text="⏳ Gerando link direto no Trade2...")
        self.label_status.configure(
            text=f"⏳ Abrindo '{u['display_name']}' ({u['seller']}) direto no Trade2...",
            text_color="#f59e0b",
        )

        def _worker():
            url = resolve_direct_item_trade2_url(league, u, fallback_url=fallback_url)

            def _done():
                if not self.winfo_exists():
                    return
                self.btn_buy_on_trade.configure(state="normal", text="🛒 Abrir Este Item no Trade2 (Ir para Hideout)")
                if url:
                    webbrowser.open(url, new=2)
                    self.label_status.configure(
                        text=f"🛒 Item '{u['display_name']}' aberto no Trade2! Clique em 'Travel to Hideout' no site.",
                        text_color="#34d399",
                    )

            self.after(0, _done)

        threading.Thread(target=_worker, daemon=True).start()

    def _open_trade_url(self):
        if self._last_result and self._last_result.get("trade_url"):
            webbrowser.open(self._last_result["trade_url"], new=2)

    def on_closing(self):
        try:
            if self._active_picker is not None and self._active_picker.winfo_exists():
                self._active_picker.destroy()
        except Exception:
            pass
        try:
            self.worker.shutdown()
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass
        if getattr(self, "_is_standalone", False):
            sys.exit(0)


class UpgradeFinderWindow(_UpgradeFinderMixin, ctk.CTkToplevel):
    """Janela integrada ao PoE2 Nexus (abre sempre à frente da janela principal)."""

    def __init__(self, master, pob_dir="", builds_dir="", initial_build_path=""):
        super().__init__(master)
        self.transient(master)
        self._init_upgrade_finder(
            pob_dir=pob_dir,
            builds_dir=builds_dir,
            initial_build_path=initial_build_path,
            is_standalone=False,
        )
        self.bring_to_front()


class UpgradeFinderApp(_UpgradeFinderMixin, ctk.CTk):
    """Modo standalone para execução direta/testes isolados."""

    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        self._init_upgrade_finder(is_standalone=True)


if __name__ == "__main__":
    app = UpgradeFinderApp()
    app.mainloop()
