"""
Leitura visual (OCR nativo do Windows 10/11) + Consulta instantânea de preços (poe.ninja)
para telas do Path of Exile 2 onde Ctrl+C não funciona (ex.: livro 'Runeshape Combinations',
recompensas de liga, tooltips sem cópia) e itens de economia/moedas/runas/gemas uncut.

- 100% externo (apenas captura de imagem da tela + Windows.Media.Ocr nativo)
- Zero dependências pesadas extras (não requer Tesseract nem pacotes pip adicionais)
- Worker PowerShell WinRT persistente em background (~70-150ms por OCR após aquecido)
"""

import ctypes
from ctypes import wintypes
import difflib
import json
import os
import re
import subprocess
import tempfile
import threading
import time

try:
    from PIL import Image, ImageGrab
except ImportError:
    Image = None
    ImageGrab = None

try:
    from poe2_economy import fetch_league_economy, load_economy_cache, save_economy_cache
except ImportError:
    from execution.poe2_economy import fetch_league_economy, load_economy_cache, save_economy_cache


# Script PowerShell persistente que usa o Windows.Media.Ocr nativo do Windows 10/11
_PS_OCR_LOOP_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding  = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]
function Await-WinRT($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    return $netTask.Result
}
[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime] | Out-Null
[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime] | Out-Null
[Windows.Foundation.IAsyncOperation`1,Windows.Foundation,ContentType=WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.BitmapDecoder,Windows.Foundation,ContentType=WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.SoftwareBitmap,Windows.Foundation,ContentType=WindowsRuntime] | Out-Null
[Windows.Globalization.Language,Windows.Globalization,ContentType=WindowsRuntime] | Out-Null

$ocrEngine = $null
try {
    $enLang = New-Object Windows.Globalization.Language("en-US")
    if ([Windows.Media.Ocr.OcrEngine]::IsLanguageSupported($enLang)) {
        $ocrEngine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($enLang)
    }
} catch {}
if ($null -eq $ocrEngine) {
    $ocrEngine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
}
if ($null -eq $ocrEngine) {
    [Console]::Out.WriteLine('{"ok":false,"error":"Windows OCR engine indisponivel"}')
    [Console]::Out.Flush()
    exit 1
}

[Console]::Out.WriteLine('{"ready":true}')
[Console]::Out.Flush()

while ($true) {
    $imgPath = [Console]::In.ReadLine()
    if ($null -eq $imgPath -or $imgPath -eq '__QUIT__') { break }
    $imgPath = $imgPath.Trim()
    if (-not $imgPath) { continue }
    try {
        $file = Await-WinRT ([Windows.Storage.StorageFile]::GetFileFromPathAsync($imgPath)) ([Windows.Storage.StorageFile])
        $stream = Await-WinRT ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
        try {
            $decoder = Await-WinRT ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
            $bitmap = Await-WinRT ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
            $result = Await-WinRT ($ocrEngine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
            $linesOut = @()
            foreach ($line in $result.Lines) {
                $minX = 999999.0; $minY = 999999.0; $maxX = 0.0; $maxY = 0.0
                foreach ($w in $line.Words) {
                    $r = $w.BoundingRect
                    if ($r.X -lt $minX) { $minX = [double]$r.X }
                    if ($r.Y -lt $minY) { $minY = [double]$r.Y }
                    if (($r.X + $r.Width) -gt $maxX) { $maxX = [double]($r.X + $r.Width) }
                    if (($r.Y + $r.Height) -gt $maxY) { $maxY = [double]($r.Y + $r.Height) }
                }
                if ($minX -gt 900000) { $minX = 0; $minY = 0 }
                $linesOut += @{
                    text = [string]$line.Text
                    x    = [int][math]::Round($minX)
                    y    = [int][math]::Round($minY)
                    w    = [int][math]::Round([math]::Max(0.0, $maxX - $minX))
                    h    = [int][math]::Round([math]::Max(0.0, $maxY - $minY))
                }
            }
            $payload = @{ ok = $true; lines = $linesOut } | ConvertTo-Json -Compress -Depth 4
            [Console]::Out.WriteLine($payload)
            [Console]::Out.Flush()
        } finally {
            $stream.Dispose()
        }
    } catch {
        $errObj = @{ ok = $false; error = $_.Exception.Message } | ConvertTo-Json -Compress
        [Console]::Out.WriteLine($errObj)
        [Console]::Out.Flush()
    }
}
"""

_CREATE_NO_WINDOW = 0x08000000


class _WinOcrWorker:
    """Mantém 1 processo PowerShell oculto aquecido para executar Windows.Media.Ocr em ~80-150ms."""

    def __init__(self):
        self._lock = threading.Lock()
        self._proc = None
        self._ready = False

    def _ensure_started(self):
        if self._proc is not None and self._proc.poll() is None and self._ready:
            return True
        self._kill_proc()
        try:
            startupinfo = None
            if hasattr(subprocess, "STARTUPINFO"):
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                startupinfo.wShowWindow = 0
            self._proc = subprocess.Popen(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-NonInteractive",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-Command",
                    _PS_OCR_LOOP_SCRIPT,
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=_CREATE_NO_WINDOW if os.name == "nt" else 0,
                startupinfo=startupinfo,
            )
            ready_line = self._proc.stdout.readline()
            if ready_line:
                data = json.loads(ready_line.strip())
                if data.get("ready"):
                    self._ready = True
                    return True
        except Exception:
            pass
        self._kill_proc()
        return False

    def _kill_proc(self):
        if self._proc is not None:
            try:
                if self._proc.stdin:
                    self._proc.stdin.write("__QUIT__\n")
                    self._proc.stdin.flush()
            except Exception:
                pass
            try:
                self._proc.terminate()
            except Exception:
                pass
        self._proc = None
        self._ready = False

    def recognize_image_file(self, image_path):
        """Retorna lista de dicts `{'text', 'x', 'y', 'w', 'h'}` para uma imagem no disco."""
        if not image_path or not os.path.isfile(image_path):
            return []
        with self._lock:
            for _attempt in range(2):
                if not self._ensure_started():
                    return []
                try:
                    self._proc.stdin.write(os.path.abspath(image_path) + "\n")
                    self._proc.stdin.flush()
                    out_line = self._proc.stdout.readline()
                    if not out_line:
                        self._kill_proc()
                        continue
                    data = json.loads(out_line.strip())
                    if data.get("ok"):
                        lines = data.get("lines") or []
                        if isinstance(lines, dict):
                            lines = [lines]
                        return lines
                    return []
                except Exception:
                    self._kill_proc()
            return []

    def shutdown(self):
        with self._lock:
            self._kill_proc()


_OCR_WORKER = _WinOcrWorker()
_ECONOMY_MEM_LOCK = threading.Lock()
_ECONOMY_MEM_CACHE = None  # dict retornado por poe2_economy
_ECONOMY_INDEX_CACHE = None  # (fetched_at, index_dict)
_ECONOMY_TTL_SEC = 1800.0  # 30 minutos


def shutdown_ocr_worker():
    _OCR_WORKER.shutdown()


def get_economy_snapshot(force_refresh=False, league=None):
    """
    Carrega o catálogo de economia (poe.ninja + poe2scout) em memória (<1ms).
    Atualiza automaticamente em background/sync se não existir cache, se estiver com >30min
    ou se ainda não incluir a nova categoria `uncutgems`.
    """
    global _ECONOMY_MEM_CACHE, _ECONOMY_INDEX_CACHE

    with _ECONOMY_MEM_LOCK:
        eco = _ECONOMY_MEM_CACHE
        if eco is None:
            eco = load_economy_cache()
            if eco:
                _ECONOMY_MEM_CACHE = eco

        now = time.time()
        needs_refresh = force_refresh or (eco is None)
        if eco is not None and not needs_refresh:
            fetched_at = float(eco.get("fetched_at") or 0.0)
            has_uncut = any((it.get("category_id") == "uncutgems") for it in (eco.get("craft_items") or []))
            if (now - fetched_at) > _ECONOMY_TTL_SEC or not has_uncut:
                needs_refresh = True

    if needs_refresh:
        try:
            target_league = league or (eco.get("league") if isinstance(eco, dict) else None)
            fresh = fetch_league_economy(league_name=target_league, save_cache=True)
            if fresh and fresh.get("craft_items"):
                with _ECONOMY_MEM_LOCK:
                    _ECONOMY_MEM_CACHE = fresh
                    _ECONOMY_INDEX_CACHE = None
                    eco = fresh
        except Exception:
            pass

    return eco


def _normalize_item_key(text):
    """Normaliza nome de item para comparação tolerante a OCR (minúsculas, espaços limpos)."""
    s = (text or "").strip().lower()
    s = s.replace("’", "'").replace("`", "'").replace("´", "'")
    s = re.sub(r"[^a-z0-9'()+\-\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _build_economy_index(eco):
    """Constrói índice rápido em memória `{norm_name: entry}` para lookup em 0ms."""
    global _ECONOMY_INDEX_CACHE
    if not isinstance(eco, dict):
        return {}
    sig = (eco.get("fetched_at"), len(eco.get("craft_items") or []), len(eco.get("unique_items") or []))
    with _ECONOMY_MEM_LOCK:
        if _ECONOMY_INDEX_CACHE and _ECONOMY_INDEX_CACHE[0] == sig:
            return _ECONOMY_INDEX_CACHE[1]

    div_ex = float(eco.get("divine_price_ex") or 300.0)
    chaos_ex = float(eco.get("chaos_price_ex") or 12.0)
    by_norm = {}

    for it in eco.get("craft_items") or []:
        name = (it.get("name") or it.get("base_type") or "").strip()
        if not name:
            continue
        k = _normalize_item_key(name)
        ex_v = float(it.get("exalted_value") or 0.0)
        div_v = float(it.get("divine_value") or (ex_v / div_ex if div_ex > 0 else 0.0))
        entry = {
            "name": name,
            "category_id": it.get("category_id") or "currency",
            "category_label": it.get("category_label") or "Economia",
            "exalted_value": ex_v,
            "chaos_value": (ex_v / chaos_ex) if chaos_ex > 0 else 0.0,
            "divine_value": div_v,
            "price_source": it.get("price_source") or "poe.ninja",
            "is_unique": False,
        }
        prev = by_norm.get(k)
        if prev is None or entry["exalted_value"] > prev["exalted_value"]:
            by_norm[k] = entry

    # Adiciona Uniques (sem sobrescrever craft/moedas homônimas)
    for it in eco.get("unique_items") or []:
        name = (it.get("name") or "").strip()
        if not name:
            continue
        k = _normalize_item_key(name)
        if k in by_norm:
            continue
        ex_v = float(it.get("exalted_value") or 0.0)
        div_v = float(it.get("divine_value") or (ex_v / div_ex if div_ex > 0 else 0.0))
        by_norm[k] = {
            "name": name,
            "category_id": it.get("category_id") or "unique",
            "category_label": f"Único ({it.get('category_label') or 'Item'})",
            "exalted_value": ex_v,
            "chaos_value": (ex_v / chaos_ex) if chaos_ex > 0 else 0.0,
            "divine_value": div_v,
            "price_source": it.get("price_source") or "poe2scout",
            "is_unique": True,
        }

    # Garante Exalted Orb / Divine Orb / Chaos Orb sempre presentes no índice
    by_norm.setdefault("exalted orb", {
        "name": "Exalted Orb", "category_id": "currency", "category_label": "Moedas",
        "exalted_value": 1.0, "chaos_value": 1.0 / chaos_ex if chaos_ex > 0 else 0.0,
        "divine_value": 1.0 / div_ex if div_ex > 0 else 0.0, "price_source": "poe.ninja", "is_unique": False,
    })
    by_norm.setdefault("chaos orb", {
        "name": "Chaos Orb", "category_id": "currency", "category_label": "Moedas",
        "exalted_value": chaos_ex, "chaos_value": 1.0,
        "divine_value": chaos_ex / div_ex if div_ex > 0 else 0.0, "price_source": "poe.ninja", "is_unique": False,
    })
    by_norm.setdefault("divine orb", {
        "name": "Divine Orb", "category_id": "currency", "category_label": "Moedas",
        "exalted_value": div_ex, "chaos_value": div_ex / chaos_ex if chaos_ex > 0 else 0.0,
        "divine_value": 1.0, "price_source": "poe.ninja", "is_unique": False,
    })

    index = {
        "by_norm": by_norm,
        "keys": list(by_norm.keys()),
        "craft_keys": [k for k, v in by_norm.items() if not v.get("is_unique")],
        "league": eco.get("league") or "Conquerors of Wraeclast",
        "divine_price_ex": div_ex,
        "chaos_price_ex": chaos_ex,
    }
    with _ECONOMY_MEM_LOCK:
        _ECONOMY_INDEX_CACHE = (sig, index)
    return index


def format_economy_price(ex_value, divine_ex=300.0, chaos_ex=12.0):
    """Formata um valor em Exalted de forma super legível (Div / Chaos / Ex)."""
    ex = float(ex_value or 0.0)
    if ex <= 0:
        return "< 0.1 Ex"
    if divine_ex > 0 and ex >= divine_ex * 0.90:
        div = ex / divine_ex
        return f"{div:.2f} Div ({ex:,.0f} Ex)"
    if chaos_ex > 0 and ex >= chaos_ex * 0.85:
        ch = ex / chaos_ex
        if ch >= 10:
            return f"{ch:.0f} Chaos ({ex:.0f} Ex)"
        return f"{ch:.1f} Chaos ({ex:.1f} Ex)"
    if ex >= 10:
        return f"{ex:.0f} Ex"
    if ex >= 1.0:
        return f"{ex:.1f} Ex"
    return f"{ex:.2f} Ex"


def price_tier_color(ex_value, divine_ex=300.0, chaos_ex=12.0):
    """Retorna cor de destaque conforme o valor do item."""
    ex = float(ex_value or 0.0)
    if divine_ex > 0 and ex >= divine_ex * 0.90:
        return "#facc15"  # Ouro (Divine+)
    if chaos_ex > 0 and ex >= chaos_ex * 2.0:
        return "#34d399"  # Esmeralda (2+ Chaos)
    if ex >= 3.0:
        return "#38bdf8"  # Azul claro (3+ Ex)
    return "#94a3b8"      # Neutro (baixo valor)


def _match_name_in_index(raw_name, index, prefer_craft=True, min_ratio=0.78):
    """Casa um nome (exato ou vindo de OCR com pequenos ruídos) no catálogo da economia."""
    if not raw_name or not index:
        return None
    by_norm = index["by_norm"]
    norm = _normalize_item_key(raw_name)
    if len(norm) < 4:
        return None

    # 1. Match exato direto
    if norm in by_norm:
        return by_norm[norm]

    # Corrige ruídos clássicos de OCR em PoE 2
    repaired = norm
    repaired = re.sub(r"\bku?ne\b", "rune", repaired)
    repaired = re.sub(r"\bleve[1li]\b", "level", repaired)
    repaired = re.sub(r"\b(level)\s+(\d{1,2})\b", r"level \2", repaired)
    # Ex: "uncut skill gem level 19" -> "uncut skill gem (level 19)"
    m_uncut = re.match(r"^(uncut\s+(?:skill|spirit|support)\s+gem)\s*\(?level\s*(\d{1,2})\)?$", repaired)
    if m_uncut:
        cand_uncut = f"{m_uncut.group(1)} (level {m_uncut.group(2)})"
        if cand_uncut in by_norm:
            return by_norm[cand_uncut]
    if repaired in by_norm:
        return by_norm[repaired]

    # 2. Match fuzzy (prioriza craft_keys para Runeshape / Currency / Runes / Gems)
    pool = index["craft_keys"] if prefer_craft else index["keys"]
    best_key = None
    best_score = 0.0

    # Verifica também se uma chave do catálogo está contida inteira na linha OCR (ex: texto extra nas pontas)
    for k in pool:
        if len(k) >= 7 and (k == repaired or (f" {k} " in f" {repaired} ")):
            # Se ambos mencionam "level N", os níveis têm que bater!
            lvl_in = re.findall(r"level\s*(\d+)", repaired)
            lvl_k = re.findall(r"level\s*(\d+)", k)
            if lvl_in and lvl_k and lvl_in != lvl_k:
                continue
            if len(k) > len(best_key or ""):
                best_key = k
                best_score = 0.99

    if best_key:
        return by_norm[best_key]

    matches = difflib.get_close_matches(repaired, pool, n=3, cutoff=min_ratio)
    if not matches and prefer_craft:
        matches = difflib.get_close_matches(repaired, index["keys"], n=3, cutoff=max(0.84, min_ratio))

    lvl_in = re.findall(r"level\s*(\d+)", repaired)
    for m_key in matches:
        lvl_m = re.findall(r"level\s*(\d+)", m_key)
        if lvl_in and lvl_m and lvl_in != lvl_m:
            continue
        score = difflib.SequenceMatcher(None, repaired, m_key).ratio()
        # Evita falso positivo em palavras muito curtas
        if len(m_key) < 6 and score < 0.92:
            continue
        if score > best_score:
            best_score = score
            best_key = m_key

    return by_norm[best_key] if best_key else None


# Padrão de linha com quantidade do livro Runeshape Combinations: "3x Greater Orb of Augmentation", "1x Warding Rune..."
# Nota: Windows OCR frequentemente lê "1x" como "lx", "Ix" ou "|x" na fonte serifada do PoE2!
_QTY_ROW_RE = re.compile(r"^\s*([0-9]{1,3}|[lI|])\s*[xX×]\s+(.+?)\s*$")


def _parse_qty_prefix(line_text):
    """Se a linha começa com `Nx Nome` (ou `lx Nome` do OCR), retorna `(qty, nome_limpo)`."""
    m = _QTY_ROW_RE.match(line_text or "")
    if not m:
        return None, (line_text or "").strip()
    raw_q = m.group(1)
    qty = 1 if raw_q in ("l", "I", "|") else max(1, int(raw_q))
    return qty, m.group(2).strip()


# Classes de itens não-equipáveis que NÃO devem ir para o comparador PoB2, mas SIM para consulta de preço!
_ECONOMY_ITEM_CLASSES = {
    "stackable currency",
    "currency",
    "socketable",
    "runes",
    "soul cores",
    "omen",
    "omens",
    "skill gems",
    "support gems",
    "spirit gems",
    "uncut skill gems",
    "uncut spirit gems",
    "uncut support gems",
    "map fragments",
    "pinnacle keys",
    "vault keys",
    "expedition logbooks",
    "misc map items",
    "idols",
    "talismans",
}


def lookup_clipboard_economy_item(raw_item_text, eco=None):
    """
    Se o texto copiado via Ctrl+C for uma Moeda, Runa, Soul Core, Omen, Gema Uncut ou Fragmento
    (ou seja, item de economia que o PoB2 não equipa), retorna o card de valor de mercado ao vivo!
    Retorna None para equipamentos (Armas, Armaduras, Anéis, Joias, Waystones) para que sigam no PoB2.
    """
    if not raw_item_text or not raw_item_text.strip():
        return None
    lines = [ln.strip() for ln in raw_item_text.splitlines() if ln.strip()]
    if len(lines) < 2:
        return None

    item_class = ""
    rarity = ""
    stack_qty = 1
    gem_level = 0
    name_candidates = []

    for i, ln in enumerate(lines):
        low = ln.lower()
        if low.startswith("item class:"):
            item_class = ln.split(":", 1)[1].strip().lower()
        elif low.startswith("rarity:"):
            rarity = ln.split(":", 1)[1].strip().lower()
            # As 1-2 linhas logo após Rarity: são o nome do item
            for j in range(i + 1, min(len(lines), i + 3)):
                if lines[j].startswith("--------"):
                    break
                name_candidates.append(lines[j])
        elif low.startswith("stack size:"):
            m = re.search(r"(\d+)", ln)
            if m:
                stack_qty = max(1, int(m.group(1)))
        elif low.startswith("level:") or low.startswith("gem level:"):
            m = re.search(r"(\d+)", ln)
            if m:
                gem_level = int(m.group(1))

    is_eco_class = (
        item_class in _ECONOMY_ITEM_CLASSES
        or rarity == "currency"
        or ("currency" in item_class)
        or ("socketable" in item_class)
        or ("rune" in item_class)
        or ("omen" in item_class)
        or ("uncut" in item_class)
        or ("fragment" in item_class)
    )
    if not is_eco_class or not name_candidates:
        return None

    eco_data = eco if isinstance(eco, dict) else get_economy_snapshot()
    if not eco_data:
        return None
    index = _build_economy_index(eco_data)

    raw_name = name_candidates[0]
    lookup_names = [raw_name]
    if "uncut" in raw_name.lower() and gem_level > 0 and "(level" not in raw_name.lower():
        lookup_names.insert(0, f"{raw_name} (Level {gem_level})")

    matched = None
    for cand in lookup_names:
        matched = _match_name_in_index(cand, index, prefer_craft=True, min_ratio=0.84)
        if matched:
            break

    if not matched:
        return None

    div_ex = index["divine_price_ex"]
    chaos_ex = index["chaos_price_ex"]
    unit_ex = float(matched["exalted_value"])
    total_ex = unit_ex * stack_qty

    return {
        "ok": True,
        "mode": "single",
        "source_kind": "clipboard",
        "title": matched["name"],
        "subtitle": f"{matched['category_label']}  •  Liga: {index['league']}",
        "league": index["league"],
        "divine_price_ex": div_ex,
        "chaos_price_ex": chaos_ex,
        "items": [
            {
                "name": matched["name"],
                "category_label": matched["category_label"],
                "qty": stack_qty,
                "unit_ex": unit_ex,
                "total_ex": total_ex,
                "unit_display": format_economy_price(unit_ex, div_ex, chaos_ex),
                "total_display": format_economy_price(total_ex, div_ex, chaos_ex),
                "color": price_tier_color(total_ex, div_ex, chaos_ex),
                "under_cursor": True,
                "price_source": matched["price_source"],
            }
        ],
    }


def analyze_ocr_lines_for_economy(ocr_lines, cursor_rel=None, eco=None):
    """
    Analisa as linhas retornadas pelo OCR da tela do PoE2 e extrai:
      - Modo 'list' (ex: livro 'Runeshape Combinations'): TODOS os itens `Nx Nome` ranqueados
        do mais valioso para o mais barato, destacando qual está sob o mouse e a melhor escolha!
      - Modo 'single' (ex: tooltip único sob o mouse sem Ctrl+C): o item mais próximo do cursor.
    """
    if not ocr_lines:
        return None
    eco_data = eco if isinstance(eco, dict) else get_economy_snapshot()
    if not eco_data:
        return None
    index = _build_economy_index(eco_data)
    div_ex = index["divine_price_ex"]
    chaos_ex = index["chaos_price_ex"]

    is_runeshape_ui = any("runeshape" in (ln.get("text") or "").lower() for ln in ocr_lines)

    # 1. Tenta detectar linhas no formato de lista `Nx Nome do Item` (Runeshape Combinations!)
    list_hits = []
    seen_list_keys = set()
    for ln in ocr_lines:
        txt = (ln.get("text") or "").strip()
        qty, cand_name = _parse_qty_prefix(txt)
        if qty is None:
            continue
        matched = _match_name_in_index(cand_name, index, prefer_craft=True, min_ratio=0.76)
        if not matched:
            continue
        dedupe_k = (matched["name"].lower(), qty)
        if dedupe_k in seen_list_keys:
            continue
        seen_list_keys.add(dedupe_k)

        ly = int(ln.get("y") or 0)
        lh = int(ln.get("h") or 20)
        lx = int(ln.get("x") or 0)
        lw = int(ln.get("w") or 200)
        under_cursor = False
        if cursor_rel is not None:
            cx, cy = cursor_rel
            if (ly - 14) <= cy <= (ly + lh + 14) and (lx - 180) <= cx <= (lx + lw + 120):
                under_cursor = True

        unit_ex = float(matched["exalted_value"])
        total_ex = unit_ex * qty
        list_hits.append({
            "name": matched["name"],
            "category_label": matched["category_label"],
            "qty": qty,
            "unit_ex": unit_ex,
            "total_ex": total_ex,
            "unit_display": format_economy_price(unit_ex, div_ex, chaos_ex),
            "total_display": format_economy_price(total_ex, div_ex, chaos_ex),
            "color": price_tier_color(total_ex, div_ex, chaos_ex),
            "under_cursor": under_cursor,
            "price_source": matched["price_source"],
            "y": ly,
        })

    # Também captura o item do tooltip aberto (ex: "GREATER ORB OF AUGMENTATION" no canto direito do Runeshape)
    tooltip_hits = []
    for ln in ocr_lines:
        txt = (ln.get("text") or "").strip()
        if len(txt) < 5 or _QTY_ROW_RE.match(txt):
            continue
        low = txt.lower()
        # Ignora linhas de UI/HUD genéricas
        if any(skip in low for skip in ("runeshape", "minimum modifier", "left click", "pob2", "nenhum item", "passe o cursor")):
            continue
        matched = _match_name_in_index(txt, index, prefer_craft=True, min_ratio=0.84)
        if not matched:
            continue
        lx = int(ln.get("x") or 0)
        ly = int(ln.get("y") or 0)
        lw = int(ln.get("w") or 100)
        lh = int(ln.get("h") or 20)
        dist = 999999.0
        if cursor_rel is not None:
            cx, cy = cursor_rel
            dist = ((lx + lw * 0.5 - cx) ** 2 + (ly + lh * 0.5 - cy) ** 2) ** 0.5
        tooltip_hits.append((dist, matched, ln))

    # Se o item do tooltip aberto já corresponde a uma linha da lista, marca `under_cursor = True` nela!
    if list_hits and tooltip_hits:
        tooltip_hits.sort(key=lambda t: t[0])
        top_tt_name = tooltip_hits[0][1]["name"].lower()
        found_in_list = False
        for it in list_hits:
            if it["name"].lower() == top_tt_name:
                it["under_cursor"] = True
                found_in_list = True
                break
        if not found_in_list and (is_runeshape_ui or len(list_hits) >= 2):
            m_tt = tooltip_hits[0][1]
            unit_ex = float(m_tt["exalted_value"])
            list_hits.append({
                "name": m_tt["name"],
                "category_label": m_tt["category_label"],
                "qty": 1,
                "unit_ex": unit_ex,
                "total_ex": unit_ex,
                "unit_display": format_economy_price(unit_ex, div_ex, chaos_ex),
                "total_display": format_economy_price(unit_ex, div_ex, chaos_ex),
                "color": price_tier_color(unit_ex, div_ex, chaos_ex),
                "under_cursor": True,
                "price_source": m_tt["price_source"],
                "y": 0,
            })

    if len(list_hits) >= 2 or (is_runeshape_ui and len(list_hits) >= 1):
        list_hits.sort(key=lambda x: x["total_ex"], reverse=True)
        return {
            "ok": True,
            "mode": "list",
            "source_kind": "ocr",
            "title": "📖 RUNESHAPE COMBINATIONS" if is_runeshape_ui else "💰 RECOMPENSAS NA TELA",
            "subtitle": f"Ranking ao vivo (poe.ninja)  •  1 Div ≈ {div_ex:.0f} Ex  |  1 Chaos ≈ {chaos_ex:.0f} Ex",
            "league": index["league"],
            "divine_price_ex": div_ex,
            "chaos_price_ex": chaos_ex,
            "items": list_hits[:10],
        }

    # 2. Fallback: item único lido do tooltip sob/próximo ao cursor
    if tooltip_hits:
        tooltip_hits.sort(key=lambda t: t[0])
        _dist, m_best, _ln = tooltip_hits[0]
        unit_ex = float(m_best["exalted_value"])
        return {
            "ok": True,
            "mode": "single",
            "source_kind": "ocr",
            "title": m_best["name"],
            "subtitle": f"{m_best['category_label']} (OCR Visual)  •  Liga: {index['league']}",
            "league": index["league"],
            "divine_price_ex": div_ex,
            "chaos_price_ex": chaos_ex,
            "items": [
                {
                    "name": m_best["name"],
                    "category_label": m_best["category_label"],
                    "qty": 1,
                    "unit_ex": unit_ex,
                    "total_ex": unit_ex,
                    "unit_display": format_economy_price(unit_ex, div_ex, chaos_ex),
                    "total_display": format_economy_price(unit_ex, div_ex, chaos_ex),
                    "color": price_tier_color(unit_ex, div_ex, chaos_ex),
                    "under_cursor": True,
                    "price_source": m_best["price_source"],
                }
            ],
        }

    if list_hits:
        it = list_hits[0]
        return {
            "ok": True,
            "mode": "single",
            "source_kind": "ocr",
            "title": it["name"],
            "subtitle": f"{it['category_label']} (OCR Visual)  •  Liga: {index['league']}",
            "league": index["league"],
            "divine_price_ex": div_ex,
            "chaos_price_ex": chaos_ex,
            "items": [it],
        }

    return None


def _get_monitor_rect_for_point(cursor_pos=None):
    """Retorna `(left, top, width, height)` do monitor onde `cursor_pos` está (suporta multi-monitor Win32)."""
    if os.name == "nt":
        try:
            class _MONITORINFO(ctypes.Structure):
                _fields_ = [
                    ("cbSize", wintypes.DWORD),
                    ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT),
                    ("dwFlags", wintypes.DWORD),
                ]

            pt = wintypes.POINT(int(cursor_pos[0]), int(cursor_pos[1])) if cursor_pos else wintypes.POINT(0, 0)
            # MONITOR_DEFAULTTONEAREST = 2
            hmon = ctypes.windll.user32.MonitorFromPoint(pt, 2)
            if hmon:
                mi = _MONITORINFO()
                mi.cbSize = ctypes.sizeof(_MONITORINFO)
                if ctypes.windll.user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                    r = mi.rcMonitor
                    w = int(r.right - r.left)
                    h = int(r.bottom - r.top)
                    if w > 0 and h > 0:
                        return int(r.left), int(r.top), w, h
        except Exception:
            pass
    try:
        sw = int(ctypes.windll.user32.GetSystemMetrics(0))
        sh = int(ctypes.windll.user32.GetSystemMetrics(1))
        if sw > 0 and sh > 0:
            return 0, 0, sw, sh
    except Exception:
        pass
    return 0, 0, 1920, 1080


def scan_screen_for_economy_prices(cursor_pos=None, eco=None):
    """
    Captura o monitor ativo onde o cursor está (via PIL.ImageGrab — 100% nativo, sem `mss`)
    e roda Windows.Media.Ocr para identificar recompensas (ex: Runeshape Combinations)
    ou tooltips sem Ctrl+C.
    """
    if ImageGrab is None:
        return None
    tmp_path = None
    try:
        mon_l, mon_t, mon_w, mon_h = _get_monitor_rect_for_point(cursor_pos)
        # Recorta margens extremas (topo 2% / base 10% HUD) para acelerar o OCR mantendo tooltips no topo
        crop_top = int(mon_h * 0.02)
        crop_h = max(200, int(mon_h * 0.88))
        bbox = (mon_l, mon_t + crop_top, mon_l + mon_w, mon_t + crop_top + crop_h)

        try:
            img = ImageGrab.grab(bbox=bbox, all_screens=True)
        except TypeError:
            img = ImageGrab.grab(bbox=bbox)

        fd, tmp_path = tempfile.mkstemp(prefix="poe2_ocr_", suffix=".png")
        os.close(fd)
        try:
            if img.mode != "RGB":
                rgb = img.convert("RGB")
                rgb.save(tmp_path, format="PNG")
                rgb.close()
            else:
                img.save(tmp_path, format="PNG")
        finally:
            try:
                img.close()
            except Exception:
                pass

        ocr_lines = _OCR_WORKER.recognize_image_file(tmp_path)
        cursor_rel = None
        if cursor_pos is not None:
            cursor_rel = (cursor_pos[0] - bbox[0], cursor_pos[1] - bbox[1])
        return analyze_ocr_lines_for_economy(ocr_lines, cursor_rel=cursor_rel, eco=eco)
    except Exception:
        return None
    finally:
        if tmp_path and os.path.isfile(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
