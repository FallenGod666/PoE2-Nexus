"""
PoE2 Nexus — Pure Win32 Foreground Window & Hotkey Listener (100% ToS-Safe).
Zero memory reading, zero screen pixel scanning, zero gameplay automation.
"""

import ctypes
from ctypes import wintypes
import os
import threading
import time

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
POE_WINDOW_CLASS = "poewindowclass"
POE_EXACT_TITLES = ("path of exile", "path of exile 2")

_win32_apis_configured = False


def _get_win32_apis():
    """Configura tipos ctypes (64-bit safe) para user32 e kernel32 no Windows."""
    global _win32_apis_configured
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    if not _win32_apis_configured:
        user32.GetForegroundWindow.argtypes = []
        user32.GetForegroundWindow.restype = wintypes.HWND

        user32.IsIconic.argtypes = [wintypes.HWND]
        user32.IsIconic.restype = wintypes.BOOL

        user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        user32.GetWindowTextLengthW.restype = ctypes.c_int

        user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetWindowTextW.restype = ctypes.c_int

        user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetClassNameW.restype = ctypes.c_int

        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD

        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenProcess.restype = wintypes.HANDLE

        kernel32.QueryFullProcessImageNameW.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            wintypes.LPWSTR,
            ctypes.POINTER(wintypes.DWORD),
        ]
        kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL

        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL

        user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
        user32.GetAsyncKeyState.restype = ctypes.c_short

        _win32_apis_configured = True

    return user32, kernel32


# Códigos virtuais (Win32 VK) para atalhos nativos sem WH_KEYBOARD_LL (imunes a timeout/evicção do Windows)
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12  # Alt
VK_PAUSE = 0x13
VK_CAPITAL = 0x14
VK_ESCAPE = 0x1B
VK_END = 0x23
VK_DECIMAL = 0x6E
VK_SCROLL = 0x91
VK_OEM_PERIOD = 0xBE
VK_ABNT_C2 = 0xC2  # Ponto do teclado numérico no layout brasileiro ABNT2
VK_OEM_102 = 0xE2  # Tecla extra '<' / '\' em teclados ISO/ABNT2

_KEY_NAME_TO_VK = {
    "end": 0x23,
    "home": 0x24,
    "insert": 0x2D,
    "ins": 0x2D,
    "delete": 0x2E,
    "del": 0x2E,
    "page up": 0x21,
    "pageup": 0x21,
    "pgup": 0x21,
    "page down": 0x22,
    "pagedown": 0x22,
    "pgdn": 0x22,
    "esc": 0x1B,
    "escape": 0x1B,
    "space": 0x20,
    "spacebar": 0x20,
    "tab": 0x09,
    "enter": 0x0D,
    "return": 0x0D,
    "backspace": 0x08,
    "pause": VK_PAUSE,
    "break": VK_PAUSE,
    "caps lock": VK_CAPITAL,
    "capslock": VK_CAPITAL,
    "scroll lock": VK_SCROLL,
    "scrolllock": VK_SCROLL,
    "num lock": 0x90,
    "numlock": 0x90,
    "print screen": 0x2C,
    "printscreen": 0x2C,
    "prtsc": 0x2C,
    "left": 0x25,
    "up": 0x26,
    "right": 0x27,
    "down": 0x28,
    ".": VK_OEM_PERIOD,
    "period": VK_OEM_PERIOD,
    "decimal": VK_DECIMAL,
    "num .": VK_DECIMAL,
    "numpad .": VK_DECIMAL,
    "abnt_c2": VK_ABNT_C2,
    "num *": 0x6A,
    "numpad *": 0x6A,
    "multiply": 0x6A,
    "num +": 0x6B,
    "numpad +": 0x6B,
    "add": 0x6B,
    "num -": 0x6D,
    "numpad -": 0x6D,
    "subtract": 0x6D,
    "num /": 0x6F,
    "numpad /": 0x6F,
    "divide": 0x6F,
    ",": 0xBC,
    "comma": 0xBC,
    ";": 0xBA,
    "semicolon": 0xBA,
    "/": 0xBF,
    "slash": 0xBF,
    "`": 0xC0,
    "grave": 0xC0,
    "-": 0xBD,
    "minus": 0xBD,
    "=": 0xBB,
    "equal": 0xBB,
    "equals": 0xBB,
    "[": 0xDB,
    "]": 0xDD,
    "\\": 0xDC,
    "backslash": 0xDC,
    "'": 0xDE,
    "oem_102": VK_OEM_102,
}
for _ch in "abcdefghijklmnopqrstuvwxyz":
    _KEY_NAME_TO_VK[_ch] = ord(_ch.upper())
for _d in "0123456789":
    _KEY_NAME_TO_VK[_d] = ord(_d)
for _nd in range(10):
    _vk_num = 0x60 + _nd
    _KEY_NAME_TO_VK[f"num {_nd}"] = _vk_num
    _KEY_NAME_TO_VK[f"numpad {_nd}"] = _vk_num
    _KEY_NAME_TO_VK[f"num{_nd}"] = _vk_num
    _KEY_NAME_TO_VK[f"numpad{_nd}"] = _vk_num
for _fn in range(1, 25):
    _KEY_NAME_TO_VK[f"f{_fn}"] = 0x6F + _fn

_MOD_NAME_TO_VK = {
    "ctrl": VK_CONTROL,
    "control": VK_CONTROL,
    "alt": VK_MENU,
    "shift": VK_SHIFT,
}

_vk_edge_lock = threading.Lock()
_vk_edge_prev_down = {}


def key_name_to_vk(key_name):
    """Resolve o nome de uma tecla (ex: '1', 'q', 'end', 'num 5', '.') para seu código Win32 VK ou None."""
    norm = str(key_name or "").strip().lower()
    if not norm:
        return None
    if norm in _KEY_NAME_TO_VK:
        return _KEY_NAME_TO_VK[norm]
    if norm in _MOD_NAME_TO_VK:
        return _MOD_NAME_TO_VK[norm]
    return None


def get_vk_state(vk_code):
    """
    Consulta Win32 GetAsyncKeyState e retorna `(is_down, was_pressed_since_last_call)`.
    - `is_down`: bit 0x8000 (tecla fisicamente pressionada neste instante)
    - `was_pressed_since_last_call`: bit 0x0001 (transição desde a última consulta — captura toques muito rápidos)
    """
    try:
        user32, _ = _get_win32_apis()
        state = int(user32.GetAsyncKeyState(int(vk_code)))
        return bool(state & 0x8000), bool(state & 0x0001)
    except Exception:
        return False, False


def is_vk_pressed(vk_code):
    """Consulta o estado físico atual da tecla direto no kernel Win32 (nunca perde hook nem trava modificador)."""
    is_down, _ = get_vk_state(vk_code)
    return is_down


def poll_vk_edge(vk_code, channel="default"):
    """
    Helper thread-safe com detecção de borda de subida (rising edge) que combina os bits
    0x8000 (estado atual) e 0x0001 (transição) de GetAsyncKeyState para nunca perder
    toques rápidos menores que o intervalo de polling nem repetir enquanto a tecla fica segurada.
    """
    vk = int(vk_code)
    key = (str(channel), vk)
    is_down, was_tapped = get_vk_state(vk)
    with _vk_edge_lock:
        if key not in _vk_edge_prev_down:
            # Primeira leitura: inicializa estado sem disparar por bit 0x0001 antigo
            _vk_edge_prev_down[key] = is_down
            return is_down
        prev_down = _vk_edge_prev_down[key]
        _vk_edge_prev_down[key] = is_down
    return (is_down or was_tapped) and (not prev_down)


def reset_vk_edge(vk_code=None, channel="default"):
    """Limpa o estado latched de `poll_vk_edge` para um canal/VK específico."""
    ch = str(channel)
    with _vk_edge_lock:
        if vk_code is None:
            for k in [k for k in _vk_edge_prev_down if k[0] == ch]:
                _vk_edge_prev_down.pop(k, None)
        else:
            _vk_edge_prev_down.pop((ch, int(vk_code)), None)


def parse_hotkey_to_vks(hotkey_str):
    """
    Converte uma string de atalho (ex: 'end', '.', 'alt+s', 'ctrl+d') em `(req_mods_vks, trigger_vks)`.
    Para '.' aceita o ponto principal (VK_OEM_PERIOD = 0xBE), ponto do numpad (VK_DECIMAL = 0x6E)
    e o ponto numérico do layout brasileiro ABNT2 (VK_ABNT_C2 = 0xC2).
    Retorna `(None, None)` se alguma tecla não estiver mapeada em VK.
    """
    parts = [p.strip().lower() for p in str(hotkey_str or "").split("+") if p.strip()]
    if not parts:
        return None, None
    req_mods = set()
    trigger_vks = []
    for p in parts:
        if p in _MOD_NAME_TO_VK:
            req_mods.add(_MOD_NAME_TO_VK[p])
        elif p in (".", "period", "decimal", "num .", "numpad .", "abnt_c2"):
            trigger_vks.extend([VK_OEM_PERIOD, VK_DECIMAL, VK_ABNT_C2])
        elif p in _KEY_NAME_TO_VK:
            trigger_vks.append(_KEY_NAME_TO_VK[p])
        else:
            return None, None
    if not trigger_vks:
        return None, None
    return frozenset(req_mods), tuple(dict.fromkeys(trigger_vks))


def is_hotkey_modifiers_ok(req_mods, strict_mods=None):
    """
    Valida modificadores (Ctrl/Alt/Shift) via Win32 GetAsyncKeyState.
    - Se `req_mods` contém modificadores explícitos (ex: 'alt+s', 'ctrl+d') ou `strict_mods=True`,
      exige correspondência exata em Ctrl/Alt/Shift.
    - Para atalho de tecla única (ex: '.', 'end') com `strict_mods` padrão (None/False),
      permite segurar Shift (Attack in Place) ou Alt (ver tiers de mods no PoE2),
      bloqueando apenas Ctrl para não colidir com atalhos do sistema (ex: Ctrl+.).
    """
    mods = req_mods or frozenset()
    strict = bool(mods) if strict_mods is None else bool(strict_mods)
    if strict:
        for mod_vk in (VK_CONTROL, VK_MENU, VK_SHIFT):
            want = mod_vk in mods
            actual = is_vk_pressed(mod_vk)
            if want != actual:
                return False
        return True
    # Tecla única: bloqueia apenas Ctrl; tolera Alt e Shift no PoE2
    return not is_vk_pressed(VK_CONTROL)


def is_hotkey_pressed_win32(req_mods, trigger_vks, strict_mods=None, check_transition=False):
    """Verifica via Win32 GetAsyncKeyState se o atalho (modificadores + tecla) está ativo agora."""
    if not trigger_vks:
        return False
    if check_transition:
        triggered = False
        for vk in trigger_vks:
            down, tapped = get_vk_state(vk)
            if down or tapped:
                triggered = True
        if not triggered:
            return False
    else:
        if not any(is_vk_pressed(vk) for vk in trigger_vks):
            return False
    return is_hotkey_modifiers_ok(req_mods, strict_mods=strict_mods)


class Win32HotkeyPoller:
    """
    Thread daemon ultraleve (~15ms, <0.1% CPU) para monitorar atalhos globais via Win32
    GetAsyncKeyState sem WH_KEYBOARD_LL (imune a evicção de hook do Windows e a travamentos
    do loop principal do Tk). Combina os bits 0x8000 e 0x0001 com borda de subida + debounce.
    """

    def __init__(
        self,
        req_mods,
        trigger_vks,
        callback,
        debounce_seconds=0.30,
        poll_interval=0.015,
        strict_mods=None,
        is_enabled_fn=None,
        name="win32-hotkey-poller",
    ):
        self.req_mods = frozenset(req_mods or ())
        self.trigger_vks = tuple(int(v) for v in (trigger_vks or ()))
        self.callback = callback
        self.debounce_seconds = max(0.05, float(debounce_seconds))
        self.poll_interval = max(0.005, float(poll_interval))
        self.strict_mods = strict_mods
        self.is_enabled_fn = is_enabled_fn
        self._name = name
        self._stop_event = threading.Event()
        self._thread = None

    def start(self):
        if not self.trigger_vks or (self._thread is not None and self._thread.is_alive()):
            return
        self._stop_event.clear()
        # Drena bits 0x0001 antigos antes de iniciar o loop para evitar disparo fantasma
        for vk in self.trigger_vks:
            get_vk_state(vk)
        self._thread = threading.Thread(target=self._run, name=self._name, daemon=True)
        self._thread.start()

    def stop(self, timeout=0.5):
        self._stop_event.set()
        t = self._thread
        if t is not None and t.is_alive() and t is not threading.current_thread():
            t.join(timeout=timeout)
        self._thread = None

    @property
    def is_running(self):
        return self._thread is not None and self._thread.is_alive() and not self._stop_event.is_set()

    def _run(self):
        was_down = False
        last_fire = 0.0
        while not self._stop_event.is_set():
            try:
                enabled = True if self.is_enabled_fn is None else bool(self.is_enabled_fn())
                any_down = False
                any_tapped = False
                for vk in self.trigger_vks:
                    down, tapped = get_vk_state(vk)
                    if down:
                        any_down = True
                    if tapped:
                        any_tapped = True

                if enabled:
                    if (any_down or any_tapped) and not was_down:
                        if is_hotkey_modifiers_ok(self.req_mods, strict_mods=self.strict_mods):
                            now = time.monotonic()
                            if (now - last_fire) >= self.debounce_seconds:
                                last_fire = now
                                try:
                                    self.callback()
                                except Exception:
                                    pass
                    was_down = any_down
                else:
                    was_down = any_down
            except Exception:
                pass
            self._stop_event.wait(self.poll_interval)


def get_foreground_window_info():
    """
    Retorna metadados da janela atualmente em foco no Windows:
    hwnd, title, class_name, exe_name e is_minimized.
    """
    empty = {
        "hwnd": 0,
        "title": "",
        "class_name": "",
        "exe_name": "",
        "is_minimized": False,
    }
    try:
        user32, kernel32 = _get_win32_apis()
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return empty

        is_minimized = bool(user32.IsIconic(hwnd))

        title = ""
        length = user32.GetWindowTextLengthW(hwnd)
        if length > 0:
            title_buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, title_buf, length + 1)
            title = title_buf.value

        class_buf = ctypes.create_unicode_buffer(256)
        class_len = user32.GetClassNameW(hwnd, class_buf, 256)
        class_name = class_buf.value if class_len > 0 else ""

        exe_name = ""
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value:
            proc_handle = kernel32.OpenProcess(
                PROCESS_QUERY_LIMITED_INFORMATION,
                False,
                pid.value,
            )
            if proc_handle:
                try:
                    exe_buf = ctypes.create_unicode_buffer(1024)
                    exe_len = wintypes.DWORD(len(exe_buf))
                    if kernel32.QueryFullProcessImageNameW(
                        proc_handle,
                        0,
                        exe_buf,
                        ctypes.byref(exe_len),
                    ):
                        exe_name = os.path.basename(exe_buf.value)
                finally:
                    kernel32.CloseHandle(proc_handle)

        return {
            "hwnd": int(hwnd),
            "title": title,
            "class_name": class_name,
            "exe_name": exe_name,
            "is_minimized": is_minimized,
        }
    except Exception:
        return empty


def get_foreground_window_title():
    """Retorna o título da janela atualmente em foco no Windows."""
    return get_foreground_window_info().get("title", "")


def is_poe_window_info(title, class_name="", exe_name="", is_minimized=False):
    """
    Valida de forma estrita se os metadados de uma janela pertencem ao processo
    real do Path of Exile / Path of Exile 2 (evitando falsos positivos em
    navegadores com abas de Trade/PoB/Wiki, Discord, Steam, etc.).
    """
    if is_minimized:
        return False

    title_norm = (title or "").strip().lower()
    class_norm = (class_name or "").strip().lower()
    exe_base = os.path.basename((exe_name or "").strip().replace("\\", "/")).lower()

    is_poe_class = class_norm == POE_WINDOW_CLASS
    is_poe_title = title_norm in POE_EXACT_TITLES
    is_poe_exe = exe_base.startswith("pathofexile") and exe_base.endswith(".exe")

    # Se conseguimos identificar o executável, ele DEVE ser um cliente oficial do PoE
    if exe_base:
        if not is_poe_exe:
            return False
        return is_poe_class or is_poe_title

    # Fallback seguro se o SO bloquear leitura do processo (ex: diferença de privilégios):
    # exige a classe nativa POEWindowClass (navegadores/Discord/Steam nunca possuem)
    if class_norm:
        return is_poe_class and (is_poe_title or title_norm.startswith("path of exile"))

    # Último recurso: apenas título exato do jogo (nunca substring genérica)
    return is_poe_title


def is_poe_window_focused():
    """Verifica de forma estrita se a janela ativa é o cliente real do PoE / PoE2."""
    info = get_foreground_window_info()
    if not info.get("hwnd"):
        return False
    return is_poe_window_info(
        title=info.get("title", ""),
        class_name=info.get("class_name", ""),
        exe_name=info.get("exe_name", ""),
        is_minimized=info.get("is_minimized", False),
    )




class _POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


def get_cursor_pos():
    """Retorna (x, y) atual do cursor via Win32 GetCursorPos (via Win32 API)."""
    pt = _POINT()
    try:
        if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
            return int(pt.x), int(pt.y)
    except Exception:
        pass
    return 0, 0
