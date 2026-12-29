import os

APP_DIR_NAME = "PoE2-Nexus"
DEFAULT_PRESET_NAME = "Default"
DEFAULT_BUILD_URL = "https://mobalytics.gg/poe-2/builds"


def get_app_data_dir():
    r"""Retorna o diretório persistente em AppData\Roaming\PoE2-Nexus."""
    appdata = os.environ.get("APPDATA")
    if not appdata:
        appdata = os.path.join(os.path.expanduser("~"), "AppData", "Roaming")
    app_dir = os.path.join(appdata, APP_DIR_NAME)
    os.makedirs(app_dir, exist_ok=True)
    return app_dir


def get_config_path():
    r"""Retorna o caminho completo do config.json em AppData\Roaming\PoE2-Nexus."""
    return os.path.join(get_app_data_dir(), "config.json")


def get_debug_log_path():
    r"""Retorna o caminho do log em AppData\Roaming\PoE2-Nexus\logs."""
    logs_dir = os.path.join(get_app_data_dir(), "logs")
    os.makedirs(logs_dir, exist_ok=True)
    return os.path.join(logs_dir, "nexus_debug.log")


def auto_fit_window(
    win,
    min_w=520,
    min_h=380,
    pad_w=24,
    pad_h=24,
    center=True,
    max_w_ratio=0.95,
    max_h_ratio=0.88,
):
    """Ajusta automaticamente a janela CustomTkinter/Tkinter ao conteúdo e DPI do Windows."""
    try:
        if not win or not win.winfo_exists():
            return
        win.update_idletasks()
        scale = 1.0
        if hasattr(win, "_get_window_scaling"):
            try:
                scale = max(0.5, float(win._get_window_scaling()))
            except Exception:
                scale = 1.0

        scr_w_phys = max(800, int(win.winfo_screenwidth() or 1280))
        scr_h_phys = max(600, int(win.winfo_screenheight() or 720))
        scr_w_log = int(scr_w_phys / scale)
        scr_h_log = int(scr_h_phys / scale)

        req_w_log = int((win.winfo_reqwidth() or 0) / scale)
        req_h_log = int((win.winfo_reqheight() or 0) / scale)

        max_w = max(480, int(scr_w_log * max_w_ratio))
        max_h = max(400, int(scr_h_log * max_h_ratio))

        target_w = min(max_w, max(int(min_w), req_w_log + int(pad_w)))
        target_h = min(max_h, max(int(min_h), req_h_log + int(pad_h)))

        safe_min_w = min(target_w, max(460, min(int(min_w), req_w_log)))
        safe_min_h = min(target_h, max(340, min(int(min_h), req_h_log)))
        win.minsize(safe_min_w, safe_min_h)

        if center:
            pos_x = max(12, int((scr_w_phys - target_w * scale) // 2))
            pos_y = max(12, int((scr_h_phys - target_h * scale) // 2) - 16)
            win.geometry(f"{target_w}x{target_h}+{pos_x}+{pos_y}")
        else:
            win.geometry(f"{target_w}x{target_h}")
    except Exception:
        pass
