"""
PoE2 Nexus Lab — Passive Client.txt Log Watcher (100% ToS-Safe).

Zero game memory reads, zero Win32 hooks, zero injection, zero gameplay macros.
Uses only passive filesystem polling (`os.stat` size checks every ~120ms) and
read-only UTF-8 tailing of Path of Exile 2's `logs/Client.txt`.
"""

from __future__ import annotations

import os
from pathlib import Path
import re
import threading
from typing import Callable, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Path Detection (Steam + Steam libraryfolders.vdf + Standalone GGG)
# ---------------------------------------------------------------------------

_DRIVE_LETTERS: Tuple[str, ...] = ("C", "D", "E", "F")

_STEAM_VDF_PATH_RE = re.compile(r'"path"\s+"([^"]+)"', re.IGNORECASE)


def _discover_steam_library_roots() -> List[Path]:
    """Read Steam's libraryfolders.vdf (if present) to find custom Steam libraries."""
    roots: List[Path] = []
    seen: set[str] = set()

    vdf_candidates: List[Path] = []
    for drive in _DRIVE_LETTERS:
        vdf_candidates.extend(
            [
                Path(f"{drive}:/Program Files (x86)/Steam/steamapps/libraryfolders.vdf"),
                Path(f"{drive}:/Program Files/Steam/steamapps/libraryfolders.vdf"),
                Path(f"{drive}:/Steam/steamapps/libraryfolders.vdf"),
                Path(f"{drive}:/Games/Steam/steamapps/libraryfolders.vdf"),
            ]
        )

    for vdf_path in vdf_candidates:
        if not vdf_path.is_file():
            continue
        try:
            content = vdf_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for match in _STEAM_VDF_PATH_RE.finditer(content):
            raw_root = match.group(1).replace("\\\\", "\\").strip()
            if not raw_root:
                continue
            key = raw_root.lower()
            if key not in seen:
                seen.add(key)
                roots.append(Path(raw_root))

    return roots


def detect_client_txt_path() -> Optional[str]:
    """
    Auto-detect Path of Exile 2's `logs/Client.txt` across standard Steam
    (including custom Steam libraries via `libraryfolders.vdf`) and Standalone
    Grinding Gear Games installation paths on drives C: through F:.

    Returns the first existing file path as a string, or `None` if not found.
    """
    candidates: List[Path] = []

    # 1. Steam library roots parsed from libraryfolders.vdf
    for lib_root in _discover_steam_library_roots():
        candidates.append(lib_root / "steamapps" / "common" / "Path of Exile 2" / "logs" / "Client.txt")

    # 2. Standard Steam & Standalone paths across C:..F:
    for drive in _DRIVE_LETTERS:
        candidates.extend(
            [
                Path(f"{drive}:/Program Files (x86)/Steam/steamapps/common/Path of Exile 2/logs/Client.txt"),
                Path(f"{drive}:/Program Files/Steam/steamapps/common/Path of Exile 2/logs/Client.txt"),
                Path(f"{drive}:/SteamLibrary/steamapps/common/Path of Exile 2/logs/Client.txt"),
                Path(f"{drive}:/Steam/steamapps/common/Path of Exile 2/logs/Client.txt"),
                Path(f"{drive}:/Games/Steam/steamapps/common/Path of Exile 2/logs/Client.txt"),
                Path(f"{drive}:/Program Files (x86)/Grinding Gear Games/Path of Exile 2/logs/Client.txt"),
                Path(f"{drive}:/Program Files/Grinding Gear Games/Path of Exile 2/logs/Client.txt"),
                Path(f"{drive}:/Grinding Gear Games/Path of Exile 2/logs/Client.txt"),
                Path(f"{drive}:/Games/Path of Exile 2/logs/Client.txt"),
            ]
        )

    seen: set[str] = set()
    for candidate in candidates:
        norm = os.path.normcase(os.path.normpath(str(candidate)))
        if norm in seen:
            continue
        seen.add(norm)
        try:
            if candidate.is_file():
                return str(candidate)
        except OSError:
            continue

    return None


# ---------------------------------------------------------------------------
# Zone Classification
# ---------------------------------------------------------------------------

_HIDEOUT_KEYWORDS: Tuple[str, ...] = (
    "hideout",
    "refúgio",
    "refugio",
    "ziggurat refuge",
)

_TOWN_KEYWORDS: Tuple[str, ...] = (
    "clearfell encampment",
    "ardura caravan",
    "ziggurat encampment",
    "kingsmarch",
    "acampamento de clearfell",
    "caravana ardura",
    "acampamento ziggurat",
    "sekhema's bazaar",
    "trial lobby",
    "town",
)


def classify_zone(zone_name: str) -> str:
    """
    Classify a PoE 2 zone name into `"HIDEOUT"`, `"TOWN"`, `"MAP"`, or `"UNKNOWN"`.
    """
    cleaned = (zone_name or "").strip().strip(".!\"'")
    if not cleaned:
        return "UNKNOWN"

    low = cleaned.lower()

    for kw in _HIDEOUT_KEYWORDS:
        if kw in low:
            return "HIDEOUT"

    for kw in _TOWN_KEYWORDS:
        if kw in low:
            return "TOWN"

    return "MAP"


# ---------------------------------------------------------------------------
# Pure Client.txt Line Parser (EN + PT-BR)
# ---------------------------------------------------------------------------

# Strip standard PoE Client.txt prefix:
#   2026/04/10 21:15:32 12345678 cff94592 [INFO Client 12345] : <body...>
_LOG_PREFIX_RE = re.compile(r"^.*?\[(?:INFO|WARN|DEBUG|CRIT)\s+Client\s+\d+\]\s*", re.IGNORECASE)

# Zone Entry (EN & PT-BR)
_ZONE_ENTER_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(r"^:?\s*You have entered\s+(.+?)\.\s*$", re.IGNORECASE),
    re.compile(r"^:?\s*Voc[eê]\s+entrou\s+(?:em|na|no)\s+(.+?)\.\s*$", re.IGNORECASE),
)

# Death (EN & PT-BR) — must NOT match chat channels
_CHAT_LEADING_MARKERS = ("@from ", "@to ", "@de ", "@para ", "#", "$", "%", "&")

_DEATH_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(r"^:?\s*(.+?)\s+(?:has|have) been slain\.\s*$", re.IGNORECASE),
    re.compile(r"^:?\s*(.+?)\s+foi\s+(?:morto|morta|abatido|abatida)\.\s*$", re.IGNORECASE),
)

# Incoming Whisper Header: `@From <GuildTag?>PlayerName: message` (EN & PT-BR)
_WHISPER_HEADER_RE = re.compile(
    r"^@(?:From|De)\s+(?:<[^>]+>\s*)?([^:]+?)\s*:\s*(.+)$",
    re.IGNORECASE,
)

# Trade Whisper Body Variants (EN Trade2, Bulk Currency Exchange, PT-BR)
_WHISPER_TRADE_PATTERNS: Tuple[re.Pattern[str], ...] = (
    # EN Standard Trade2: "Hi, I would like to buy your <Item> listed for <Amt> <Cur> in <League>..."
    re.compile(
        r"would like to buy your\s+(.+?)\s+listed for\s+(\d+(?:[.,]\d+)?)\s+([A-Za-z][A-Za-z\s'\-]{0,35}?)(?:\s+in\s+.+|\s*\(|$)",
        re.IGNORECASE,
    ),
    # EN Bulk / Currency Exchange: "Hi, I'd like to buy your <Item> for my <Amt> <Cur> in <League>..."
    re.compile(
        r"(?:i'd|i would)\s+like to buy your\s+(.+?)\s+for my\s+(\d+(?:[.,]\d+)?)\s+([A-Za-z][A-Za-z\s'\-]{0,35}?)(?:\s+in\s+.+|\s*\(|$)",
        re.IGNORECASE,
    ),
    # EN Compact: "WTB <Item> for <Amt> <Cur>" / "buy your <Item> for <Amt> <Cur>"
    re.compile(
        r"(?:buy your|wtb)\s+(.+?)\s+(?:listed\s+)?for\s+(\d+(?:[.,]\d+)?)\s+([A-Za-z][A-Za-z\s'\-]{0,35}?)(?:\s+in\s+.+|\s*\(|$)",
        re.IGNORECASE,
    ),
    # PT-BR Standard: "Olá, eu gostaria de comprar seu/sua <Item> listado(a) por <Amt> <Cur> na liga <League>"
    re.compile(
        r"gostaria de comprar\s+(?:seu|sua|o seu|a sua)?\s*(.+?)\s+(?:listad[oa]\s+)?por\s+(\d+(?:[.,]\d+)?)\s+([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ\s'\-]{0,35}?)(?:\s+(?:na|em)\s+.+|\s*\(|$)",
        re.IGNORECASE,
    ),
)

_STASH_TAB_SUFFIX_RE = re.compile(r"\s*\(stash tab.*$", re.IGNORECASE)
_LEADING_QTY_RE = re.compile(r"^(\d+)\s+(.+)$")


def _parse_float(num_str: str) -> float:
    return float(num_str.replace(",", ".").strip())


def parse_client_log_line(line: str) -> Optional[dict]:
    """
    Parse a single PoE 2 `Client.txt` line into a structured event dict, or `None`.

    Supported events:
    - Zone entry:
      `{"type": "zone_enter", "zone_name": str, "zone_type": str, "raw": str}`
    - Player death:
      `{"type": "death", "character": str, "raw": str}`
    - Incoming trade whisper:
      `{"type": "whisper", "direction": "from", "player": str, "buyer": str,
        "item_name": str, "offer_amount": float, "offer_qty": float,
        "offer_currency": str, "raw": str, "raw_line": str}`
    """
    raw = (line or "").strip()
    if not raw:
        return None

    # Extract payload after `[INFO Client <pid>] ` if present
    body = _LOG_PREFIX_RE.sub("", raw, count=1).strip()
    if not body:
        return None

    # 1. Incoming Trade Whisper (`@From` / `@De`)
    wh_match = _WHISPER_HEADER_RE.match(body)
    if wh_match:
        player = wh_match.group(1).strip()
        msg = wh_match.group(2).strip()
        for pat in _WHISPER_TRADE_PATTERNS:
            tm = pat.search(msg)
            if tm:
                raw_item = _STASH_TAB_SUFFIX_RE.sub("", tm.group(1)).strip().strip('"\'')
                try:
                    offer_amount = _parse_float(tm.group(2))
                except ValueError:
                    continue
                offer_currency = tm.group(3).strip().rstrip(".,;!?")
                if not raw_item or not offer_currency or offer_amount <= 0:
                    continue

                # Handle bulk whispers like "10 Breachstone" -> keep clean item_name
                qty_match = _LEADING_QTY_RE.match(raw_item)
                item_qty = 1
                item_name = raw_item
                if qty_match and len(qty_match.group(2).strip()) >= 3:
                    # Only treat leading integer as stack count if not part of a known proper name
                    candidate_qty = int(qty_match.group(1))
                    if 1 < candidate_qty <= 10000:
                        item_qty = candidate_qty
                        item_name = qty_match.group(2).strip()

                return {
                    "type": "whisper",
                    "direction": "from",
                    "player": player,
                    "buyer": player,
                    "item_name": item_name,
                    "item_quantity": item_qty,
                    "offer_amount": offer_amount,
                    "offer_qty": offer_amount,
                    "offer_currency": offer_currency,
                    "raw": raw,
                    "raw_line": raw,
                }
        return None

    # Ignore non-system chat lines for zone/death checks
    body_low = body.lstrip(":").strip().lower()
    if any(body_low.startswith(marker) for marker in _CHAT_LEADING_MARKERS):
        return None

    # 2. Zone Entry
    for pat in _ZONE_ENTER_PATTERNS:
        zm = pat.match(body)
        if zm:
            zone_name = zm.group(1).strip()
            if zone_name:
                return {
                    "type": "zone_enter",
                    "zone_name": zone_name,
                    "zone_type": classify_zone(zone_name),
                    "raw": raw,
                }

    # 3. Player Death
    for pat in _DEATH_PATTERNS:
        dm = pat.match(body)
        if dm:
            character = dm.group(1).strip()
            if character and len(character) <= 64:
                return {
                    "type": "death",
                    "character": character,
                    "raw": raw,
                }

    return None


# ---------------------------------------------------------------------------
# Passive Daemon Tailer (os.stat polling, EOF start, rotation-safe)
# ---------------------------------------------------------------------------


class ClientLogWatcher:
    """
    Non-blocking, passive `Client.txt` tailer thread.

    - Seeks to EOF synchronously on `start()` so historical log entries are never replayed.
    - Polls `os.stat(path).st_size` every `poll_interval` seconds (< 0.05% CPU).
    - Handles log rotation / truncation (`size < offset` -> seek 0) cleanly.
    - UTF-8 resilient (`errors="replace"`).
    """

    def __init__(
        self,
        on_event: Callable[[dict], None],
        poll_interval: float = 0.12,
    ) -> None:
        self._on_event = on_event
        self._poll_interval = max(0.05, min(2.0, float(poll_interval)))
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._path: Optional[str] = None
        self._offset: int = 0
        self._running: bool = False
        self._partial_buffer: str = ""

    @property
    def is_running(self) -> bool:
        with self._lock:
            return bool(self._running and self._thread is not None and self._thread.is_alive())

    @property
    def path(self) -> Optional[str]:
        with self._lock:
            return self._path

    def start(self, path: Optional[str] = None) -> Tuple[bool, Optional[str]]:
        """
        Start tailing `path` (or auto-detected `Client.txt` when `path is None`).
        Returns `(started_ok, resolved_path)`.
        """
        with self._lock:
            self._stop_unlocked()

            target = (path or "").strip() if path else (detect_client_txt_path() or "")
            if not target or not os.path.isfile(target):
                self._path = target or None
                self._running = False
                return False, self._path

            try:
                initial_size = os.stat(target).st_size
            except OSError:
                self._path = target
                self._running = False
                return False, target

            self._path = target
            self._offset = initial_size
            self._partial_buffer = ""
            self._stop_event.clear()
            self._running = True

            self._thread = threading.Thread(
                target=self._poll_loop,
                args=(target,),
                name="poe2-v3-client-log-watcher",
                daemon=True,
            )
            self._thread.start()
            return True, target

    def stop(self) -> None:
        """Cleanly stop the watcher thread and release resources."""
        with self._lock:
            self._stop_unlocked()

    def _stop_unlocked(self) -> None:
        self._stop_event.set()
        thread = self._thread
        self._thread = None
        self._running = False
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=1.5)

    def _poll_loop(self, target_path: str) -> None:
        while not self._stop_event.is_set():
            try:
                self._read_new_lines(target_path)
            except Exception:
                # Never crash watcher thread on transient file locks / rotation
                pass
            self._stop_event.wait(self._poll_interval)

    def _read_new_lines(self, target_path: str) -> None:
        try:
            st = os.stat(target_path)
        except OSError:
            return

        current_size = st.st_size
        if current_size < self._offset:
            # File was rotated or truncated by PoE 2
            self._offset = 0
            self._partial_buffer = ""

        if current_size == self._offset:
            return

        try:
            with open(target_path, "rb") as fh:
                fh.seek(self._offset)
                chunk = fh.read(current_size - self._offset)
                if not chunk:
                    return
                self._offset += len(chunk)
        except OSError:
            return

        text = self._partial_buffer + chunk.decode("utf-8", errors="replace")
        lines = text.splitlines(keepends=True)
        self._partial_buffer = ""

        complete_lines: List[str] = []
        for ln in lines:
            if ln.endswith("\n") or ln.endswith("\r"):
                complete_lines.append(ln.rstrip("\r\n"))
            else:
                # Wait for the remainder of the line to be flushed
                self._partial_buffer = ln

        for raw_line in complete_lines:
            if self._stop_event.is_set():
                return
            event = parse_client_log_line(raw_line)
            if event is not None:
                try:
                    self._on_event(event)
                except Exception:
                    pass
