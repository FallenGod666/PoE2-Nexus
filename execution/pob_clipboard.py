import ctypes
from ctypes import wintypes
import time
import keyboard

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002

_cb_apis_configured = False


def _get_clipboard_apis():
    global _cb_apis_configured
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    if not _cb_apis_configured:
        user32.OpenClipboard.argtypes = [wintypes.HWND]
        user32.OpenClipboard.restype = wintypes.BOOL

        user32.CloseClipboard.argtypes = []
        user32.CloseClipboard.restype = wintypes.BOOL

        user32.EmptyClipboard.argtypes = []
        user32.EmptyClipboard.restype = wintypes.BOOL

        user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
        user32.IsClipboardFormatAvailable.restype = wintypes.BOOL

        user32.GetClipboardData.argtypes = [wintypes.UINT]
        user32.GetClipboardData.restype = wintypes.HANDLE

        user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
        user32.SetClipboardData.restype = wintypes.HANDLE

        kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
        kernel32.GlobalAlloc.restype = wintypes.HGLOBAL

        kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
        kernel32.GlobalLock.restype = ctypes.c_void_p

        kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
        kernel32.GlobalUnlock.restype = wintypes.BOOL

        kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
        kernel32.GlobalFree.restype = wintypes.HGLOBAL

        _cb_apis_configured = True
    return user32, kernel32


def _open_clipboard_with_retry(user32, retries=8, delay=0.01):
    for _ in range(retries):
        if user32.OpenClipboard(None):
            return True
        time.sleep(delay)
    return False


def get_clipboard_text():
    """Lê texto Unicode da área de transferência do Windows de forma thread-safe."""
    user32, kernel32 = _get_clipboard_apis()
    if not _open_clipboard_with_retry(user32):
        return ""
    try:
        if not user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
            return ""
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return ""
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return ""
        try:
            return ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(handle)
    except Exception:
        return ""
    finally:
        user32.CloseClipboard()


def set_clipboard_text(text):
    """Escreve texto Unicode na área de transferência do Windows de forma thread-safe."""
    user32, kernel32 = _get_clipboard_apis()
    if not _open_clipboard_with_retry(user32):
        return False
    try:
        user32.EmptyClipboard()
        if text is None:
            return True
        encoded = (str(text) + "\0").encode("utf-16-le")
        hmem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(encoded))
        if not hmem:
            return False
        ptr = kernel32.GlobalLock(hmem)
        if not ptr:
            kernel32.GlobalFree(hmem)
            return False
        try:
            ctypes.memmove(ptr, encoded, len(encoded))
        finally:
            kernel32.GlobalUnlock(hmem)
        if not user32.SetClipboardData(CF_UNICODETEXT, hmem):
            kernel32.GlobalFree(hmem)
            return False
        return True
    except Exception:
        return False
    finally:
        user32.CloseClipboard()


def clear_clipboard():
    user32, _ = _get_clipboard_apis()
    if not _open_clipboard_with_retry(user32):
        return False
    try:
        user32.EmptyClipboard()
        return True
    finally:
        user32.CloseClipboard()


def looks_like_poe_item(text):
    """Verifica rapidamente se o texto parece ser um item copiado do PoE2."""
    if not text or len(text) < 15:
        return False
    head = text.lstrip()[:160]
    return ("Item Class:" in head) or ("Rarity:" in head)


def copy_hovered_poe_item(timeout=0.38, restore_previous=True):
    """
    Dispara o Ctrl+C oficial do Path of Exile 2 (liberando brevemente modificadores
    do atalho customizado como Alt/Shift/Ctrl), aguarda o jogo preencher a área de
    transferência com o item sob o mouse, e opcionalmente restaura o clipboard anterior.
    """
    previous_text = get_clipboard_text() if restore_previous else None
    clear_clipboard()

    try:
        # Solta quaisquer modificadores ainda pressionados pelo usuário para enviar Ctrl+C limpo
        for mod in (
            "alt", "left alt", "right alt", "alt gr",
            "shift", "left shift", "right shift",
            "ctrl", "left ctrl", "right ctrl",
        ):
            try:
                keyboard.release(mod)
            except Exception:
                pass
        time.sleep(0.025)

        keyboard.press("ctrl")
        time.sleep(0.015)
        keyboard.press("c")
        time.sleep(0.025)
        keyboard.release("c")
        time.sleep(0.01)
        keyboard.release("ctrl")

        deadline = time.time() + timeout
        copied = ""
        while time.time() < deadline:
            text = get_clipboard_text()
            if text and looks_like_poe_item(text):
                copied = text
                break
            time.sleep(0.015)
        return copied
    finally:
        if restore_previous and previous_text:
            # Pequena folga antes de restaurar
            time.sleep(0.01)
            set_clipboard_text(previous_text)
