import os
import threading
import webbrowser
import customtkinter as ctk

try:
    from app_paths import auto_fit_window
    from companion_tools import (
        TOOLS_CATALOG,
        detect_all_companion_tools,
        detect_tool_installation,
        download_tool_installer,
        fetch_latest_tool_release,
        get_running_process_names,
        is_tool_running,
        is_tool_update_available,
        launch_companion_tool,
        run_tool_installer,
    )
except ImportError:
    from execution.app_paths import auto_fit_window
    from execution.companion_tools import (
        TOOLS_CATALOG,
        detect_all_companion_tools,
        detect_tool_installation,
        download_tool_installer,
        fetch_latest_tool_release,
        get_running_process_names,
        is_tool_running,
        is_tool_update_available,
        launch_companion_tool,
        run_tool_installer,
    )


BG_APP = "#090d16"
BG_CARD = "#111827"
BG_INNER = "#0d1424"
BORDER_SUBTLE = "#1e2d44"
BORDER_ACCENT = "#334b6e"
TEXT_PRIMARY = "#f8fafc"
TEXT_MUTED = "#94a3b8"


class _CompanionToolsMixin:
    """
    Central de Ferramentas (PoB2 & Exiled Exchange 2):
      - Escaneia o PC automaticamente ao abrir (caminhos padrão + Registro do Windows)
      - Se já instalado -> exibe botão '▶ Abrir' (+ Abrir Pasta e Atualizar/Reinstalar)
      - Se não instalado -> exibe botão '⬇ Baixar e Instalar Automaticamente' com progresso ao vivo
    """

    def _init_companion_ui(self, on_tool_installed=None, is_standalone=False):
        self._on_tool_installed = on_tool_installed
        self._is_standalone = is_standalone
        self._cards = {}
        self._states = {}
        self._releases = {}
        self._busy = {}
        self._launching = {}
        self._cancel_events = {}
        self._poll_after_id = None

        self.title("PoE2 Nexus — Instalar / Abrir PoB2 & Exiled Exchange 2")
        self.configure(fg_color=BG_APP)
        self.geometry("660x500")
        self.minsize(610, 460)
        self.protocol("WM_DELETE_WINDOW", self.on_closing)

        self._build_ui()
        auto_fit_window(self, min_w=650, min_h=480, pad_w=24, pad_h=20, center=True)
        self.after(60, lambda: auto_fit_window(self, min_w=650, min_h=480, pad_w=24, pad_h=20, center=True))

        # Escaneia PC imediatamente, consulta releases oficiais e monitora processos abertos a cada 2s
        self.scan_installed_tools()
        self._fetch_releases_async()
        self._poll_after_id = self._safe_after(1800, self._poll_running_status)

    def bring_to_front(self):
        if not self.winfo_exists():
            return
        try:
            self.deiconify()
            self.lift()
            self.attributes("-topmost", True)
            self.focus_force()
            self.after(200, lambda: self.winfo_exists() and self.attributes("-topmost", False))
        except Exception:
            pass

    def _safe_after(self, delay_ms, fn):
        try:
            if self.winfo_exists():
                return self.after(delay_ms, fn)
        except Exception:
            pass
        return None

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)

        # Cabeçalho
        hdr = ctk.CTkFrame(self, fg_color=BG_CARD, corner_radius=12, border_width=1, border_color=BORDER_SUBTLE)
        hdr.grid(row=0, column=0, padx=16, pady=(14, 10), sticky="ew")
        hdr.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            hdr,
            text="🧰 Ferramentas Essenciais — PoB2 & EE2",
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        ).grid(row=0, column=0, padx=(14, 8), pady=(12, 2), sticky="w")

        self.btn_rescan = ctk.CTkButton(
            hdr,
            text="🔄 Re-escanear PC",
            width=136,
            height=30,
            corner_radius=7,
            fg_color="#1e293b",
            hover_color="#334155",
            border_width=1,
            border_color=BORDER_ACCENT,
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self.scan_installed_tools,
        )
        self.btn_rescan.grid(row=0, column=1, padx=(4, 14), pady=(12, 2), sticky="e")

        ctk.CTkLabel(
            hdr,
            text="Detecta automaticamente no seu computador. Baixa e instala dos repositórios oficiais do GitHub em 1 clique.",
            font=ctk.CTkFont(size=11),
            text_color=TEXT_MUTED,
            anchor="w",
            wraplength=590,
        ).grid(row=1, column=0, columnspan=2, padx=14, pady=(0, 12), sticky="ew")

        # Cards de cada ferramenta
        self._build_tool_card("pob2", row_idx=1, icon="⚔")
        self._build_tool_card("ee2", row_idx=2, icon="💎")

        # Rodapé informativo
        ctk.CTkLabel(
            self,
            text="Fontes oficiais: PathOfBuildingCommunity/PathOfBuilding-PoE2  •  Kvan7/Exiled-Exchange-2",
            font=ctk.CTkFont(size=10),
            text_color="#64748b",
        ).grid(row=3, column=0, padx=16, pady=(6, 12))

    def _build_tool_card(self, tool_id, row_idx, icon="🔧"):
        meta = TOOLS_CATALOG[tool_id]
        card = ctk.CTkFrame(self, fg_color=BG_CARD, corner_radius=12, border_width=1, border_color=BORDER_SUBTLE)
        card.grid(row=row_idx, column=0, padx=16, pady=6, sticky="ew")
        card.grid_columnconfigure(0, weight=1)

        # Topo do card: Nome + Badges
        top = ctk.CTkFrame(card, fg_color="transparent")
        top.grid(row=0, column=0, padx=14, pady=(12, 3), sticky="ew")
        top.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            top,
            text=f"{icon} {meta['name']}",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        ).grid(row=0, column=0, sticky="w")

        badges = ctk.CTkFrame(top, fg_color="transparent")
        badges.grid(row=0, column=1, sticky="e")

        lbl_ver = ctk.CTkLabel(
            badges,
            text="GitHub: verificando...",
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color="#94a3b8",
            fg_color=BG_INNER,
            corner_radius=6,
            padx=8,
            pady=2,
        )
        lbl_ver.pack(side="left", padx=(0, 6))

        lbl_status_pill = ctk.CTkLabel(
            badges,
            text="⏳ ESCANEANDO...",
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color="#facc15",
            fg_color="#3b2f0b",
            corner_radius=6,
            padx=8,
            pady=2,
        )
        lbl_status_pill.pack(side="left")

        # Descrição
        ctk.CTkLabel(
            card,
            text=meta["subtitle"],
            font=ctk.CTkFont(size=12),
            text_color="#cbd5e1",
            anchor="w",
            wraplength=590,
            justify="left",
        ).grid(row=1, column=0, padx=14, pady=(0, 4), sticky="ew")

        # Caminho detectado ou feedback de instalação
        lbl_info = ctk.CTkLabel(
            card,
            text="Procurando instalação local...",
            font=ctk.CTkFont(size=11),
            text_color=TEXT_MUTED,
            anchor="w",
            wraplength=590,
            justify="left",
        )
        lbl_info.grid(row=2, column=0, padx=14, pady=(0, 6), sticky="ew")

        # Barra de progresso (oculta até iniciar download/instalação)
        prog_bar = ctk.CTkProgressBar(card, height=8, corner_radius=4, progress_color="#38bdf8", fg_color="#1e293b")
        prog_bar.set(0)

        # Barra de botões
        btn_row = ctk.CTkFrame(card, fg_color="transparent")
        btn_row.grid(row=4, column=0, padx=14, pady=(4, 12), sticky="ew")
        btn_row.grid_columnconfigure(0, weight=1)

        btn_primary = ctk.CTkButton(
            btn_row,
            text="⏳ Verificando...",
            height=36,
            corner_radius=8,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color="#334155",
            hover_color="#475569",
            state="disabled",
            command=lambda tid=tool_id: self._on_primary_clicked(tid),
        )
        btn_primary.grid(row=0, column=0, padx=(0, 6), sticky="ew")

        btn_secondary = ctk.CTkButton(
            btn_row,
            text="📂 Pasta",
            width=96,
            height=36,
            corner_radius=8,
            font=ctk.CTkFont(size=11, weight="bold"),
            fg_color="#1e293b",
            hover_color="#334155",
            border_width=1,
            border_color=BORDER_ACCENT,
            command=lambda tid=tool_id: self._on_secondary_clicked(tid),
        )
        btn_secondary.grid(row=0, column=1, padx=(0, 6))

        btn_reinstall = ctk.CTkButton(
            btn_row,
            text="⬇ Atualizar",
            width=102,
            height=36,
            corner_radius=8,
            font=ctk.CTkFont(size=11, weight="bold"),
            fg_color="#1e293b",
            hover_color="#334155",
            border_width=1,
            border_color=BORDER_ACCENT,
            command=lambda tid=tool_id: self._start_download_and_install(tid),
        )
        btn_reinstall.grid(row=0, column=2)

        self._cards[tool_id] = {
            "card": card,
            "lbl_ver": lbl_ver,
            "lbl_status_pill": lbl_status_pill,
            "lbl_info": lbl_info,
            "prog_bar": prog_bar,
            "btn_primary": btn_primary,
            "btn_secondary": btn_secondary,
            "btn_reinstall": btn_reinstall,
        }
        self._busy[tool_id] = False

    def scan_installed_tools(self):
        """Escaneia PoB2 e EE2 (instalação + versão + se já está rodando) sem travar a interface."""
        def _worker():
            res = detect_all_companion_tools()
            self._safe_after(0, lambda r=res: self._apply_scan_results(r))

        threading.Thread(target=_worker, daemon=True).start()

    def _poll_running_status(self):
        """Monitora em tempo real (a cada 1.8s) se PoB2 ou EE2 abriu/fechou — inclusive EE2 na bandeja!"""
        self._poll_after_id = None
        if not self.winfo_exists():
            return
        try:
            procs = get_running_process_names()
            for tid in ("pob2", "ee2"):
                det = self._states.get(tid)
                if not det or not det.get("installed") or self._busy.get(tid):
                    continue
                now_running = is_tool_running(tid, exe_path=det.get("exe_path", ""), running_names=procs)
                was_running = bool(det.get("running", False))
                if now_running:
                    self._launching[tid] = False
                if now_running != was_running:
                    det["running"] = now_running
                    self._refresh_card_visual(tid)
        except Exception:
            pass
        self._poll_after_id = self._safe_after(1800, self._poll_running_status)

    def _apply_scan_results(self, results):
        for tid, det in results.items():
            self._states[tid] = det
            if not self._busy.get(tid):
                self._refresh_card_visual(tid)

    def _fetch_releases_async(self):
        def _worker():
            for tid in ("pob2", "ee2"):
                rel = fetch_latest_tool_release(tid)
                self._safe_after(0, lambda t=tid, r=rel: self._apply_release_info(t, r))

        threading.Thread(target=_worker, daemon=True).start()

    def _apply_release_info(self, tool_id, rel):
        self._releases[tool_id] = rel
        if not self._busy.get(tool_id):
            self._refresh_card_visual(tool_id)

    def _refresh_card_visual(self, tool_id):
        meta = TOOLS_CATALOG[tool_id]
        c = self._cards[tool_id]
        det = self._states.get(tool_id) or {"installed": False, "exe_path": "", "install_dir": "", "installed_version": ""}
        rel = self._releases.get(tool_id)
        inst_ver = (det.get("installed_version") or "").strip()
        latest_tag = (rel.get("tag") or "").strip() if (rel and rel.get("ok")) else ""
        c["prog_bar"].grid_forget()

        if det["installed"]:
            is_running = bool(det.get("running", False))
            is_launching = bool(self._launching.get(tool_id, False))
            c["card"].configure(border_color="#10b981" if is_running else "#166534")
            ver_prefix = f"v{inst_ver.lstrip('v')}" if inst_ver else "INSTALADO"
            if is_running:
                c["lbl_status_pill"].configure(text=f"🟢 {ver_prefix} • ABERTO", fg_color="#064e3b", text_color="#34d399")
                c["lbl_info"].configure(
                    text=f"🟢 {meta['name']} está rodando (em execução / bandeja).  •  {det['exe_path']}",
                    text_color="#34d399",
                )
                c["btn_primary"].configure(
                    text="🟢 App Aberto",
                    fg_color="#064e3b",
                    hover_color="#064e3b",
                    text_color="#34d399",
                    border_width=1,
                    border_color="#10b981",
                    state="disabled",
                )
            elif is_launching:
                c["lbl_status_pill"].configure(text=f"⏳ {ver_prefix} • ABRINDO", fg_color="#0c4a6e", text_color="#38bdf8")
                c["lbl_info"].configure(text=f"⏳ Iniciando {meta['name']}...", text_color="#38bdf8")
                c["btn_primary"].configure(
                    text="⏳ Abrindo...",
                    fg_color="#1e293b",
                    hover_color="#1e293b",
                    text_color="#38bdf8",
                    border_width=0,
                    state="disabled",
                )
            else:
                c["lbl_status_pill"].configure(text=f"✅ {ver_prefix}", fg_color="#064e3b", text_color="#34d399")
                c["lbl_info"].configure(text=f"📁 {det['exe_path']}", text_color="#94a3b8")
                c["btn_primary"].configure(
                    text=f"▶ Abrir {meta['name']}",
                    fg_color="#10b981",
                    hover_color="#059669",
                    text_color="#052e16",
                    border_width=0,
                    state="normal",
                )
            c["btn_secondary"].configure(text="📂 Pasta", state="normal")
            c["btn_reinstall"].grid(row=0, column=2)

            if rel is None:
                c["lbl_ver"].configure(text="GitHub: verificando...", text_color="#94a3b8")
                c["btn_reinstall"].configure(
                    text="⏳ Checando...",
                    fg_color="#1e293b",
                    hover_color="#1e293b",
                    text_color="#94a3b8",
                    state="disabled",
                )
            elif not rel.get("ok"):
                c["lbl_ver"].configure(text="GitHub indisponível", text_color="#94a3b8")
                c["btn_reinstall"].configure(
                    text="⬇ Atualizar",
                    fg_color="#1e293b",
                    hover_color="#334155",
                    text_color="#94a3b8",
                    state="disabled",
                )
            elif is_tool_update_available(inst_ver, latest_tag):
                c["lbl_ver"].configure(text=f"Nova versão: {latest_tag}", text_color="#38bdf8")
                c["btn_reinstall"].configure(
                    text=f"⬇ Atualizar {latest_tag}",
                    fg_color="#4f46e5",
                    hover_color="#4338ca",
                    text_color="#ffffff",
                    state="normal",
                )
            else:
                c["lbl_ver"].configure(text=f"Última: {latest_tag}", text_color="#34d399")
                c["btn_reinstall"].configure(
                    text="✓ Atualizado",
                    fg_color="#0b291e",
                    hover_color="#0b291e",
                    text_color="#34d399",
                    border_color="#166534",
                    state="disabled",
                )
        else:
            c["card"].configure(border_color="#78350f")
            c["lbl_status_pill"].configure(text="⚠ NÃO INSTALADO", fg_color="#451a03", text_color="#fbbf24")
            if rel and rel.get("ok"):
                mb = (rel.get("size_bytes") or 0) / (1024 * 1024)
                ver_txt = f"Oficial {latest_tag} ({mb:.0f} MB)" if mb > 0 else f"Oficial {latest_tag}"
                c["lbl_ver"].configure(text=ver_txt, text_color="#38bdf8")
            elif rel is not None:
                c["lbl_ver"].configure(text="GitHub indisponível", text_color="#94a3b8")
            c["lbl_info"].configure(
                text=f"{meta['name']} não foi encontrado neste PC. Clique abaixo para baixar e instalar automaticamente.",
                text_color="#cbd5e1",
            )
            c["btn_primary"].configure(
                text=f"⬇ Baixar e Instalar {meta['short_name']} Automaticamente",
                fg_color="#4f46e5",
                hover_color="#4338ca",
                text_color="#ffffff",
                state="normal",
            )
            c["btn_secondary"].configure(text="🌐 GitHub ↗", state="normal")
            c["btn_reinstall"].grid_forget()

    def _on_primary_clicked(self, tool_id):
        if self._busy.get(tool_id):
            # Durante download, botão primário funciona como Cancelar
            ev = self._cancel_events.get(tool_id)
            if ev is not None:
                ev.set()
            return

        det = self._states.get(tool_id) or {}
        if det.get("installed"):
            # Dupla verificação imediata antes de lançar (evita abrir 2 instâncias)
            if is_tool_running(tool_id, exe_path=det.get("exe_path", "")):
                det["running"] = True
                self._launching[tool_id] = False
                self._refresh_card_visual(tool_id)
                return

            self._launching[tool_id] = True
            self._refresh_card_visual(tool_id)
            res = launch_companion_tool(tool_id, exe_path=det.get("exe_path"))
            c = self._cards[tool_id]
            if res.get("ok"):
                # Checagem rápida em 900ms para confirmar abertura quase instantaneamente
                def _confirm_started():
                    if not self.winfo_exists():
                        return
                    running_now = is_tool_running(tool_id, exe_path=det.get("exe_path", ""))
                    self._launching[tool_id] = False
                    det["running"] = running_now
                    self._refresh_card_visual(tool_id)

                self._safe_after(900, _confirm_started)
            else:
                self._launching[tool_id] = False
                self._refresh_card_visual(tool_id)
                c["lbl_info"].configure(text=f"❌ {res.get('error', 'Erro ao abrir')}", text_color="#ef4444")
        else:
            self._start_download_and_install(tool_id)

    def _on_secondary_clicked(self, tool_id):
        det = self._states.get(tool_id) or {}
        if det.get("installed") and det.get("install_dir") and os.path.isdir(det["install_dir"]):
            try:
                os.startfile(det["install_dir"])
            except Exception:
                pass
        else:
            rel = self._releases.get(tool_id) or {}
            url = rel.get("html_url") or TOOLS_CATALOG[tool_id]["releases_url"]
            try:
                webbrowser.open(url, new=2)
            except Exception:
                pass

    def _start_download_and_install(self, tool_id):
        if self._busy.get(tool_id):
            return
        # Guarda dupla: se já está instalado na mesma (ou maior) versão oficial, não baixa à toa!
        det_now = self._states.get(tool_id) or {}
        rel_now = self._releases.get(tool_id) or {}
        if det_now.get("installed") and rel_now.get("ok") and not is_tool_update_available(det_now.get("installed_version", ""), rel_now.get("tag", "")):
            self._refresh_card_visual(tool_id)
            self._cards[tool_id]["lbl_info"].configure(
                text=f"✅ {TOOLS_CATALOG[tool_id]['name']} já está na última versão ({rel_now.get('tag', '')})!",
                text_color="#34d399",
            )
            return

        self._busy[tool_id] = True
        cancel_ev = threading.Event()
        self._cancel_events[tool_id] = cancel_ev

        meta = TOOLS_CATALOG[tool_id]
        c = self._cards[tool_id]
        c["card"].configure(border_color="#38bdf8")
        c["lbl_status_pill"].configure(text="⏳ BAIXANDO...", fg_color="#0c4a6e", text_color="#38bdf8")
        c["lbl_info"].configure(text=f"⏳ Buscando último instalador oficial de {meta['name']}...", text_color="#38bdf8")
        c["prog_bar"].set(0)
        c["prog_bar"].grid(row=3, column=0, padx=14, pady=(0, 6), sticky="ew")
        c["btn_primary"].configure(
            text="✖ Cancelar Download",
            fg_color="#991b1b",
            hover_color="#7f1d1d",
            text_color="#ffffff",
            state="normal",
        )
        c["btn_secondary"].configure(state="disabled")
        c["btn_reinstall"].configure(state="disabled")

        def _worker():
            try:
                rel = self._releases.get(tool_id)
                if not rel or not rel.get("ok"):
                    rel = fetch_latest_tool_release(tool_id)
                    self._safe_after(0, lambda t=tool_id, r=rel: self._apply_release_info(t, r))
                if not rel.get("ok"):
                    raise RuntimeError(rel.get("error", "Falha ao obter link de download no GitHub."))

                tag = rel.get("tag", "")
                last_pct = {"v": -1}

                def _on_prog(done, total):
                    if total > 0:
                        pct = int((done * 100) / total)
                        if pct != last_pct["v"]:
                            last_pct["v"] = pct
                            mb_d = done / (1024 * 1024)
                            mb_t = total / (1024 * 1024)
                            self._safe_after(
                                0,
                                lambda p=pct / 100.0, txt=f"⏳ Baixando {meta['short_name']} {tag}... {pct}% ({mb_d:.1f} / {mb_t:.1f} MB)": (
                                    c["prog_bar"].set(p),
                                    c["lbl_info"].configure(text=txt, text_color="#38bdf8"),
                                ),
                            )
                    else:
                        mb_d = done / (1024 * 1024)
                        self._safe_after(
                            0,
                            lambda txt=f"⏳ Baixando {meta['short_name']} {tag}... {mb_d:.1f} MB": c["lbl_info"].configure(
                                text=txt, text_color="#38bdf8"
                            ),
                        )

                installer_path = download_tool_installer(
                    rel["download_url"],
                    rel["asset_name"],
                    progress_cb=_on_prog,
                    cancel_event=cancel_ev,
                )

                # Instalando automaticamente (silencioso NSIS '/S')
                def _enter_install_ui():
                    c["lbl_status_pill"].configure(text="⚙ INSTALANDO...", fg_color="#312e81", text_color="#a5b4fc")
                    c["lbl_info"].configure(
                        text=f"⚙ Instalando {meta['name']} automaticamente (aguarde alguns segundos)...",
                        text_color="#a5b4fc",
                    )
                    c["prog_bar"].configure(mode="indeterminate")
                    c["prog_bar"].start()
                    c["btn_primary"].configure(text="⚙ Instalando...", state="disabled", fg_color="#334155")

                self._safe_after(0, _enter_install_ui)
                inst_res = run_tool_installer(tool_id, installer_path, silent=True, cleanup=True)
                self._safe_after(0, lambda r=inst_res: self._finish_install_flow(tool_id, r))
            except Exception as exc:
                self._safe_after(0, lambda e=str(exc): self._finish_install_flow(tool_id, {"ok": False, "error": e}))

        threading.Thread(target=_worker, daemon=True).start()

    def _finish_install_flow(self, tool_id, res):
        self._busy[tool_id] = False
        self._cancel_events.pop(tool_id, None)
        c = self._cards[tool_id]
        try:
            c["prog_bar"].stop()
            c["prog_bar"].configure(mode="determinate")
        except Exception:
            pass

        self._states[tool_id] = detect_tool_installation(tool_id)
        self._refresh_card_visual(tool_id)

        if res.get("ok"):
            c["lbl_info"].configure(
                text=f"✅ {TOOLS_CATALOG[tool_id]['name']} instalado com sucesso! ({self._states[tool_id]['exe_path']})",
                text_color="#34d399",
            )
            if self._on_tool_installed:
                try:
                    self._on_tool_installed(tool_id)
                except Exception:
                    pass
        else:
            err = res.get("error", "Falha na instalação.")
            c["lbl_info"].configure(text=f"⚠ {err}", text_color="#f59e0b")

    def on_closing(self):
        if self._poll_after_id is not None:
            try:
                self.after_cancel(self._poll_after_id)
            except Exception:
                pass
            self._poll_after_id = None
        for ev in list(self._cancel_events.values()):
            try:
                ev.set()
            except Exception:
                pass
        try:
            self.destroy()
        except Exception:
            pass
        if self._is_standalone:
            import sys
            sys.exit(0)


class CompanionToolsWindow(_CompanionToolsMixin, ctk.CTkToplevel):
    """Janela integrada ao PoE2 Nexus para detectar, instalar ou abrir PoB2 e Exiled Exchange 2."""

    def __init__(self, master, on_tool_installed=None):
        super().__init__(master)
        try:
            self.transient(master)
        except Exception:
            pass
        self._init_companion_ui(on_tool_installed=on_tool_installed, is_standalone=False)
        self.after(30, self.bring_to_front)


class CompanionToolsApp(_CompanionToolsMixin, ctk.CTk):
    """Modo standalone para testes rápidos da janela PoB2 & EE2."""

    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        self._init_companion_ui(is_standalone=True)


if __name__ == "__main__":
    app = CompanionToolsApp()
    app.mainloop()
