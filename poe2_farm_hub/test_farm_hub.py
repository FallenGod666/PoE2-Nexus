"""
PoE 2 Farm Hub — Automated QA, Performance & Contract Verification Suite.

Tests all 8 Quality Gates defined in `ARCHITECTURE.md` plus deep frontend<->backend
field-name, DOM ID, CSS scrollability, and JS syntax audits.

Run with:
    .venv\\Scripts\\python.exe poe2_farm_hub\\test_farm_hub.py
"""

from __future__ import annotations

import http.client
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, Dict, List, Optional, Set, Tuple
import urllib.error

HUB_DIR = Path(__file__).resolve().parent
REPO_ROOT = HUB_DIR.parent
WEB_DIR = HUB_DIR / "web"
VAAL_DIR = REPO_ROOT / "vaal_temple_builder"

if str(HUB_DIR) not in sys.path:
    sys.path.insert(0, str(HUB_DIR))

import economy_live  # noqa: E402
import mechanics_data  # noqa: E402
import server as hub_server  # noqa: E402

CANONICAL_IDS = (
    "ritual",
    "abyss",
    "breach",
    "delirium",
    "vaal_temple",
    "tablets_boss_rush",
    "expedition",
    "trials",
)

VALID_BUDGET_TIERS = {"low", "mid", "high"}
VALID_PRIORITIES = {"Obrigatório", "Recomendado"}
VALID_POINTS_TIERS = {
    "2 pts",
    "4 pts",
    "6 pts",
    "8 pts",
    "Fase 1 (Início)",
    "Fase 2 (Core)",
    "Fase 3 (Endgame)",
    "Fase 4 (Max)",
}
VALID_ACTIONS_PT = {"Vender na hora", "Guardar/Craftar", "Usar no Farm"}
EXPECTED_BOSS_STAGES = ["0 → 2 pts", "2 → 4 pts", "4 → 6 pts", "6 → 8 pts"]


class QARunner:
    def __init__(self) -> None:
        self.results: List[Tuple[str, bool, str]] = []
        self.defects: List[str] = []
        self.metrics: Dict[str, Any] = {}

    def record(self, gate_name: str, passed: bool, summary: str) -> None:
        self.results.append((gate_name, passed, summary))
        tag = "PASS" if passed else "FAIL"
        print(f"[{tag}] {gate_name}: {summary}")

    def defect(self, msg: str) -> None:
        self.defects.append(msg)
        print(f"  [DEFECT] {msg}")


class HttpClient:
    """Fast persistent HTTP/1.1 client for accurate local latency measurement."""

    def __init__(self, host: str, port: int, timeout: float = 10.0) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        self._conn = http.client.HTTPConnection(host, port, timeout=timeout)

    def close(self) -> None:
        try:
            self._conn.close()
        except Exception:
            pass

    def request(
        self,
        method: str,
        path: str,
        json_body: Optional[Any] = None,
        raw_body: Optional[bytes] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> Tuple[int, Dict[str, str], bytes, float]:
        hdrs: Dict[str, str] = {"Connection": "keep-alive"}
        body_bytes: Optional[bytes] = raw_body
        if json_body is not None:
            body_bytes = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
        if headers:
            hdrs.update(headers)

        t0 = time.perf_counter()
        try:
            self._conn.request(method, path, body=body_bytes, headers=hdrs)
            resp = self._conn.getresponse()
            data = resp.read()
        except Exception:
            # Reconnect once if keep-alive connection was closed
            self.close()
            self._conn = http.client.HTTPConnection(self.host, self.port, timeout=self.timeout)
            t0 = time.perf_counter()
            self._conn.request(method, path, body=body_bytes, headers=hdrs)
            resp = self._conn.getresponse()
            data = resp.read()
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        resp_headers = {k.lower(): v for k, v in resp.getheaders()}
        return resp.status, resp_headers, data, elapsed_ms

    def get_json(self, path: str) -> Tuple[int, dict, float]:
        status, hdrs, data, ms = self.request("GET", path)
        parsed = json.loads(data.decode("utf-8")) if data else {}
        return status, parsed, ms

    def post_json(self, path: str, payload: Any) -> Tuple[int, dict, float]:
        status, hdrs, data, ms = self.request("POST", path, json_body=payload)
        parsed = json.loads(data.decode("utf-8")) if data else {}
        return status, parsed, ms


def _start_test_server(
    progress_path: Path,
    auto_refresh_economy: bool = False,
) -> Tuple[hub_server.FarmHubHTTPServer, threading.Thread]:
    srv = hub_server.create_server(
        host="127.0.0.1",
        port=0,
        auto_refresh_economy=auto_refresh_economy,
        progress_path=progress_path,
        verbose=False,
    )
    th = threading.Thread(
        target=srv.serve_forever,
        kwargs={"poll_interval": 0.05},
        name="qa-test-http",
        daemon=True,
    )
    th.start()
    return srv, th


def _stop_test_server(srv: hub_server.FarmHubHTTPServer, th: threading.Thread) -> None:
    srv.shutdown()
    srv.server_close()
    th.join(timeout=2.0)


def _is_non_empty_str(val: Any) -> bool:
    return isinstance(val, str) and bool(val.strip())


def _validate_mechanic_schema(mech: dict, qa: QARunner, prefix: str = "") -> List[str]:
    errors: List[str] = []
    mid = mech.get("id", "<missing>")
    tag = f"{prefix}{mid}"

    for k in ("id", "name", "subtitle", "icon", "accent_color", "category_tag", "budget_label", "why_profitable_pt"):
        if not _is_non_empty_str(mech.get(k)):
            errors.append(f"{tag}.{k} missing/empty")

    for k in ("base_div_per_hour", "div_per_hour_min", "div_per_hour_max", "live_div_per_hour"):
        v = mech.get(k)
        if not isinstance(v, (int, float)) or isinstance(v, bool) or v <= 0:
            errors.append(f"{tag}.{k} invalid ({v!r})")
    if (
        isinstance(mech.get("div_per_hour_min"), (int, float))
        and isinstance(mech.get("div_per_hour_max"), (int, float))
        and mech["div_per_hour_max"] < mech["div_per_hour_min"]
    ):
        errors.append(f"{tag}.div_per_hour_max < div_per_hour_min")

    if mech.get("budget_tier") not in VALID_BUDGET_TIERS:
        errors.append(f"{tag}.budget_tier invalid ({mech.get('budget_tier')!r})")

    inv = mech.get("investment_per_10_maps_div")
    if not isinstance(inv, (int, float)) or isinstance(inv, bool) or inv < 0:
        errors.append(f"{tag}.investment_per_10_maps_div invalid ({inv!r})")

    bp = mech.get("build_profile")
    if not isinstance(bp, dict):
        errors.append(f"{tag}.build_profile not dict")
    else:
        for rk in ("clear_rating", "boss_rating", "tank_rating"):
            rv = bp.get(rk)
            if not isinstance(rv, int) or isinstance(rv, bool) or not (1 <= rv <= 5):
                errors.append(f"{tag}.build_profile.{rk} invalid ({rv!r})")
        if not _is_non_empty_str(bp.get("ideal_builds_pt")):
            errors.append(f"{tag}.build_profile.ideal_builds_pt empty")

    bosses = mech.get("unlock_bosses")
    if not isinstance(bosses, list) or len(bosses) != 4:
        errors.append(f"{tag}.unlock_bosses expected 4 items, got {len(bosses) if isinstance(bosses, list) else type(bosses)}")
    else:
        for idx, b in enumerate(bosses):
            for bk in ("stage", "boss_name", "how_to_find", "tip_pt"):
                if not isinstance(b, dict) or not _is_non_empty_str(b.get(bk)):
                    errors.append(f"{tag}.unlock_bosses[{idx}].{bk} empty")

    main_tree = mech.get("atlas_main_tree")
    if not isinstance(main_tree, list) or len(main_tree) == 0:
        errors.append(f"{tag}.atlas_main_tree empty")
    else:
        for idx, node in enumerate(main_tree):
            if not isinstance(node, dict):
                errors.append(f"{tag}.atlas_main_tree[{idx}] not dict")
                continue
            if not _is_non_empty_str(node.get("node_name")):
                errors.append(f"{tag}.atlas_main_tree[{idx}].node_name empty")
            if node.get("priority") not in VALID_PRIORITIES:
                errors.append(f"{tag}.atlas_main_tree[{idx}].priority invalid ({node.get('priority')!r})")
            if not _is_non_empty_str(node.get("effect_pt")):
                errors.append(f"{tag}.atlas_main_tree[{idx}].effect_pt empty")

    mech_tree = mech.get("atlas_mechanic_tree")
    if not isinstance(mech_tree, list) or len(mech_tree) == 0:
        errors.append(f"{tag}.atlas_mechanic_tree empty")
    else:
        for idx, node in enumerate(mech_tree):
            if not isinstance(node, dict):
                errors.append(f"{tag}.atlas_mechanic_tree[{idx}] not dict")
                continue
            if node.get("points_tier") not in VALID_POINTS_TIERS:
                errors.append(f"{tag}.atlas_mechanic_tree[{idx}].points_tier invalid ({node.get('points_tier')!r})")
            if not _is_non_empty_str(node.get("node_name")):
                errors.append(f"{tag}.atlas_mechanic_tree[{idx}].node_name empty")
            if not _is_non_empty_str(node.get("effect_pt")):
                errors.append(f"{tag}.atlas_mechanic_tree[{idx}].effect_pt empty")

    tg = mech.get("tablets_guide")
    if not isinstance(tg, dict):
        errors.append(f"{tag}.tablets_guide not dict")
    else:
        for tk in ("tablet_type", "quantity_needed", "buying_tip_pt"):
            if not _is_non_empty_str(tg.get(tk)):
                errors.append(f"{tag}.tablets_guide.{tk} empty")
        for lk in ("prefix_mods", "suffix_mods", "avoid_mods"):
            lv = tg.get(lk)
            if not isinstance(lv, list) or len(lv) == 0 or not all(_is_non_empty_str(x) for x in lv):
                errors.append(f"{tag}.tablets_guide.{lk} invalid/empty")

    ts = mech.get("tower_setup")
    if not isinstance(ts, dict):
        errors.append(f"{tag}.tower_setup not dict")
    else:
        for tk in ("overlap_target", "pro_tip_pt"):
            if not _is_non_empty_str(ts.get(tk)):
                errors.append(f"{tag}.tower_setup.{tk} empty")
        for lk in ("ideal_biomes", "positioning_steps_pt"):
            lv = ts.get(lk)
            if not isinstance(lv, list) or len(lv) == 0 or not all(_is_non_empty_str(x) for x in lv):
                errors.append(f"{tag}.tower_setup.{lk} invalid/empty")

    ws = mech.get("waystone_t15_t16")
    if not isinstance(ws, dict):
        errors.append(f"{tag}.waystone_t15_t16 not dict")
    else:
        for tk in ("recommended_tier", "distilled_anoint"):
            if not _is_non_empty_str(ws.get(tk)):
                errors.append(f"{tag}.waystone_t15_t16.{tk} empty")
        for lk in ("craft_steps_pt", "good_mods", "deadly_mods"):
            lv = ws.get(lk)
            if not isinstance(lv, list) or len(lv) == 0 or not all(_is_non_empty_str(x) for x in lv):
                errors.append(f"{tag}.waystone_t15_t16.{lk} invalid/empty")

    drops = mech.get("valuable_drops")
    if not isinstance(drops, list) or len(drops) == 0:
        errors.append(f"{tag}.valuable_drops empty")
    else:
        for idx, d in enumerate(drops):
            if not isinstance(d, dict):
                errors.append(f"{tag}.valuable_drops[{idx}] not dict")
                continue
            for dk in ("item_name", "poe_ninja_name", "category", "estimated_price_text", "drop_source_pt"):
                if not _is_non_empty_str(d.get(dk)):
                    errors.append(f"{tag}.valuable_drops[{idx}].{dk} empty")
            if d.get("action_pt") not in VALID_ACTIONS_PT:
                errors.append(f"{tag}.valuable_drops[{idx}].action_pt invalid ({d.get('action_pt')!r})")
            for pk in ("live_chaos", "live_divine"):
                pv = d.get(pk)
                if pv is not None and (not isinstance(pv, (int, float)) or isinstance(pv, bool)):
                    errors.append(f"{tag}.valuable_drops[{idx}].{pk} invalid ({pv!r})")

    steps = mech.get("step_by_step_strategy")
    if not isinstance(steps, list) or len(steps) < 4:
        errors.append(f"{tag}.step_by_step_strategy expected >=4 steps, got {len(steps) if isinstance(steps, list) else type(steps)}")
    else:
        for idx, st in enumerate(steps):
            if not isinstance(st, dict):
                errors.append(f"{tag}.step_by_step_strategy[{idx}] not dict")
                continue
            if st.get("step") != idx + 1:
                errors.append(f"{tag}.step_by_step_strategy[{idx}].step expected {idx + 1}, got {st.get('step')!r}")
            if not _is_non_empty_str(st.get("title_pt")):
                errors.append(f"{tag}.step_by_step_strategy[{idx}].title_pt empty")
            if not _is_non_empty_str(st.get("detail_pt")):
                errors.append(f"{tag}.step_by_step_strategy[{idx}].detail_pt empty")

    cl = mech.get("quick_checklist")
    if not isinstance(cl, list) or len(cl) == 0:
        errors.append(f"{tag}.quick_checklist empty")
    else:
        seen_ids: Set[str] = set()
        for idx, item in enumerate(cl):
            if not isinstance(item, dict):
                errors.append(f"{tag}.quick_checklist[{idx}] not dict")
                continue
            cid = item.get("id")
            if not _is_non_empty_str(cid):
                errors.append(f"{tag}.quick_checklist[{idx}].id empty")
            elif cid in seen_ids:
                errors.append(f"{tag}.quick_checklist duplicate id {cid!r}")
            else:
                seen_ids.add(cid)
            if not _is_non_empty_str(item.get("label_pt")):
                errors.append(f"{tag}.quick_checklist[{idx}].label_pt empty")

    cd = mech.get("calc_defaults")
    if not isinstance(cd, dict):
        errors.append(f"{tag}.calc_defaults not dict")
    else:
        for ck in ("maps_count", "expected_gross_div", "avg_minutes_per_map"):
            cv = cd.get(ck)
            if not isinstance(cv, (int, float)) or isinstance(cv, bool) or cv <= 0:
                errors.append(f"{tag}.calc_defaults.{ck} must be > 0, got {cv!r}")
        for ck in ("tablet_cost_div", "waystone_cost_div"):
            cv = cd.get(ck)
            if not isinstance(cv, (int, float)) or isinstance(cv, bool) or cv < 0:
                errors.append(f"{tag}.calc_defaults.{ck} must be >= 0, got {cv!r}")

    htw = mech.get("has_temple_widget")
    expected_htw = (mid == "vaal_temple")
    if htw is not expected_htw:
        errors.append(f"{tag}.has_temple_widget={htw!r}, expected {expected_htw!r}")

    return errors


# ==============================================================================
# GATE 1 — Cold Startup Time (< 500ms in clean temp dir with no cache)
# ==============================================================================
def run_gate_1(qa: QARunner, tmp_dir: Path) -> None:
    gate = "Gate 1 (Cold Startup)"
    orig_mgr = economy_live._DEFAULT_MANAGER
    clean_cache = tmp_dir / "cold_economy_cache.json"
    clean_progress = tmp_dir / "cold_user_progress.json"
    assert not clean_cache.exists() and not clean_progress.exists()

    srv = None
    th = None
    client = None
    try:
        t0 = time.perf_counter()
        economy_live._DEFAULT_MANAGER = economy_live.EconomyLiveManager(cache_path=clean_cache)
        # Note: auto_refresh_economy=True mirrors real startup (must NOT block!)
        # We monkeypatch _http_get_json during Gate 1 so background thread cannot interfere or leak network timing
        orig_http = economy_live._http_get_json
        economy_live._http_get_json = lambda url, timeout=3.5: (_ for _ in ()).throw(
            urllib.error.URLError("cold-start-isolated")
        )
        try:
            srv, th = _start_test_server(progress_path=clean_progress, auto_refresh_economy=True)
            client = HttpClient("127.0.0.1", srv.server_port)
            status, body, req_ms = client.get_json("/api/health")
            cold_ms = (time.perf_counter() - t0) * 1000.0
        finally:
            economy_live._http_get_json = orig_http

        errs = []
        if status != 200:
            errs.append(f"HTTP {status} != 200")
        if body.get("ok") is not True:
            errs.append(f"ok={body.get('ok')!r}")
        if body.get("mechanic_count") != 8:
            errs.append(f"mechanic_count={body.get('mechanic_count')!r}")
        if body.get("economy_status") not in ("live", "cached", "baseline"):
            errs.append(f"economy_status={body.get('economy_status')!r}")
        if not _is_non_empty_str(body.get("league")):
            errs.append(f"league={body.get('league')!r}")
        if cold_ms >= 500.0:
            errs.append(f"cold_startup_ms={cold_ms:.2f}ms >= 500ms budget")

        qa.metrics["gate1_cold_startup_ms"] = round(cold_ms, 2)
        qa.metrics["gate1_health_req_ms"] = round(req_ms, 2)

        for e in errs:
            qa.defect(f"{gate}: {e}")
        qa.record(
            gate,
            len(errs) == 0,
            f"Cold boot + /api/health = {cold_ms:.2f}ms (budget < 500ms), health req = {req_ms:.2f}ms, status={body.get('economy_status')}",
        )
    finally:
        if client:
            client.close()
        if srv and th:
            _stop_test_server(srv, th)
        economy_live._DEFAULT_MANAGER = orig_mgr


# ==============================================================================
# GATE 2 — Schema & Meta Completeness
# ==============================================================================
def run_gate_2(qa: QARunner, client: HttpClient) -> dict:
    gate = "Gate 2 (Schema & Meta Completeness)"
    status, hub, ms = client.get_json("/api/hub")
    qa.metrics["gate2_hub_ms"] = round(ms, 2)

    errs: List[str] = []
    if status != 200:
        errs.append(f"/api/hub returned HTTP {status}")

    for rk in ("league", "economy_updated_at", "economy_source"):
        if not _is_non_empty_str(hub.get(rk)):
            errs.append(f"/api/hub.{rk} empty ({hub.get(rk)!r})")
    if not isinstance(hub.get("divine_to_chaos"), (int, float)) or hub["divine_to_chaos"] <= 0:
        errs.append(f"/api/hub.divine_to_chaos invalid ({hub.get('divine_to_chaos')!r})")
    if not isinstance(hub.get("user_progress"), dict):
        errs.append("/api/hub.user_progress missing")

    mechs = hub.get("mechanics", [])
    if not isinstance(mechs, list) or len(mechs) != 8:
        errs.append(f"expected 8 mechanics, got {len(mechs) if isinstance(mechs, list) else type(mechs)}")
    else:
        got_ids = [m.get("id") for m in mechs]
        if set(got_ids) != set(CANONICAL_IDS):
            errs.append(f"mechanic IDs mismatch: got {got_ids!r}, expected {CANONICAL_IDS!r}")

        # Verify strict descending sort by live_div_per_hour (tie-break base_div_per_hour desc, id asc)
        live_vals = [m.get("live_div_per_hour") for m in mechs]
        for i in range(len(mechs) - 1):
            a, b = mechs[i], mechs[i + 1]
            key_a = (-float(a["live_div_per_hour"]), -float(a["base_div_per_hour"]), str(a["id"]))
            key_b = (-float(b["live_div_per_hour"]), -float(b["base_div_per_hour"]), str(b["id"]))
            if key_a > key_b:
                errs.append(
                    f"sort order violation at index {i}: {a['id']}({a['live_div_per_hour']}) before {b['id']}({b['live_div_per_hour']})"
                )

        # Validate every mechanic's Section 2.2 & 2.3 schema
        for m in mechs:
            errs.extend(_validate_mechanic_schema(m, qa))

    # Also verify research_meta.json exists, is valid JSON, and covers all 8 canonical mechanics
    meta_path = HUB_DIR / "research_meta.json"
    if not meta_path.exists():
        errs.append("research_meta.json missing")
    else:
        raw_meta = json.loads(meta_path.read_text(encoding="utf-8"))
        raw_mechs = raw_meta.get("mechanics", []) if isinstance(raw_meta, dict) else []
        if len(raw_mechs) != 8:
            errs.append(f"research_meta.json has {len(raw_mechs)} mechanics, expected 8")
        else:
            raw_ids = {
                mechanics_data.MECHANIC_ID_ALIASES.get(str(rm.get("id", "")).strip().lower(), str(rm.get("id", "")).strip().lower())
                for rm in raw_mechs
                if isinstance(rm, dict)
            }
            if raw_ids != set(CANONICAL_IDS):
                errs.append(f"research_meta.json canonical IDs mismatch: {sorted(raw_ids)}")

    for e in errs:
        qa.defect(f"{gate}: {e}")

    ranking_preview = ", ".join(f"{m['id']}={m['live_div_per_hour']}" for m in mechs) if isinstance(mechs, list) else ""
    qa.record(
        gate,
        len(errs) == 0,
        f"8/8 canonical mechanics valid & sorted DESC ({ranking_preview}) in {ms:.2f}ms",
    )
    return hub


# ==============================================================================
# GATE 3 — Detail Endpoint & Latency (< 30ms) + 404 JSON
# ==============================================================================
def run_gate_3(qa: QARunner, client: HttpClient) -> Dict[str, dict]:
    gate = "Gate 3 (Detail Endpoint & Latency)"
    errs: List[str] = []
    latencies: Dict[str, float] = {}
    details: Dict[str, dict] = {}

    for mid in CANONICAL_IDS:
        status, body, ms = client.get_json(f"/api/mechanic/{mid}")
        latencies[mid] = round(ms, 2)
        details[mid] = body
        if status != 200:
            errs.append(f"GET /api/mechanic/{mid} -> HTTP {status}")
        if ms >= 30.0:
            errs.append(f"GET /api/mechanic/{mid} took {ms:.2f}ms >= 30ms budget")
        if body.get("id") != mid:
            errs.append(f"GET /api/mechanic/{mid} returned id={body.get('id')!r}")
        if not isinstance(body.get("checklist_state"), dict):
            errs.append(f"GET /api/mechanic/{mid} missing checklist_state dict")
        if not isinstance(body.get("divine_to_chaos"), (int, float)) or body["divine_to_chaos"] <= 0:
            errs.append(f"GET /api/mechanic/{mid} missing/invalid divine_to_chaos")
        if not _is_non_empty_str(body.get("economy_source")):
            errs.append(f"GET /api/mechanic/{mid} missing economy_source")

    # 404 check
    st_404, body_404, ms_404 = client.get_json("/api/mechanic/does_not_exist")
    if st_404 != 404:
        errs.append(f"GET /api/mechanic/does_not_exist returned HTTP {st_404}, expected 404")
    if body_404.get("ok") is not False or body_404.get("error") != "mechanic_not_found":
        errs.append(f"404 JSON payload mismatch: {body_404!r}")

    vals = list(latencies.values())
    mn, avg, mx = min(vals), sum(vals) / len(vals), max(vals)
    qa.metrics["gate3_detail_ms"] = {
        "min": round(mn, 2),
        "avg": round(avg, 2),
        "max": round(mx, 2),
        "per_mechanic": latencies,
        "not_found_404_ms": round(ms_404, 2),
    }

    for e in errs:
        qa.defect(f"{gate}: {e}")
    qa.record(
        gate,
        len(errs) == 0,
        f"8/8 mechanics HTTP 200 + 404 JSON OK | latency min={mn:.2f}ms avg={avg:.2f}ms max={mx:.2f}ms (budget < 30ms)",
    )
    return details


# ==============================================================================
# GATE 4 — Checklist Persistence Round-Trip (incl. restart + HTTP 400 invalid)
# ==============================================================================
def run_gate_4(qa: QARunner, client: HttpClient, progress_path: Path, hub_payload: dict) -> None:
    gate = "Gate 4 (Checklist Persistence)"
    errs: List[str] = []

    ritual = next(m for m in hub_payload["mechanics"] if m["id"] == "ritual")
    item_1 = ritual["quick_checklist"][0]["id"]
    item_2 = ritual["quick_checklist"][1]["id"]

    # Toggle true
    st, res, ms1 = client.post_json(
        "/api/progress/checklist",
        {"mechanic_id": "ritual", "item_id": item_1, "checked": True},
    )
    if st != 200 or res.get("ok") is not True or res.get("checked") is not True:
        errs.append(f"POST checklist true failed: HTTP {st} {res!r}")
    if res.get("checklist_state", {}).get(item_1) is not True:
        errs.append(f"checklist_state missing {item_1}=True in POST response")

    # Verify in GET /api/mechanic/ritual and GET /api/hub
    _, m_after_true, _ = client.get_json("/api/mechanic/ritual")
    _, h_after_true, _ = client.get_json("/api/hub")
    if m_after_true.get("checklist_state", {}).get(item_1) is not True:
        errs.append("GET /api/mechanic/ritual did not reflect checked=True")
    if h_after_true.get("user_progress", {}).get("checklists", {}).get("ritual", {}).get(item_1) is not True:
        errs.append("GET /api/hub did not reflect checked=True")

    # Toggle false
    st, res, ms2 = client.post_json(
        "/api/progress/checklist",
        {"mechanic_id": "ritual", "item_id": item_1, "checked": False},
    )
    if st != 200 or res.get("checked") is not False or res.get("checklist_state", {}).get(item_1) is not False:
        errs.append(f"POST checklist false failed: HTTP {st} {res!r}")

    _, m_after_false, _ = client.get_json("/api/mechanic/ritual")
    _, h_after_false, _ = client.get_json("/api/hub")
    if m_after_false.get("checklist_state", {}).get(item_1) is not False:
        errs.append("GET /api/mechanic/ritual did not reflect checked=False")
    if h_after_false.get("user_progress", {}).get("checklists", {}).get("ritual", {}).get(item_1) is not False:
        errs.append("GET /api/hub did not reflect checked=False")

    # Set item_2 = True and verify disk persistence across a FRESH server instance
    st, _, _ = client.post_json(
        "/api/progress/checklist",
        {"mechanic_id": "ritual", "item_id": item_2, "checked": True},
    )
    if st != 200:
        errs.append(f"POST checklist item_2 failed: HTTP {st}")
    if not progress_path.exists():
        errs.append("user_progress.json was not written to disk")

    srv2, th2 = _start_test_server(progress_path=progress_path, auto_refresh_economy=False)
    c2 = HttpClient("127.0.0.1", srv2.server_port)
    try:
        _, m_reloaded, _ = c2.get_json("/api/mechanic/ritual")
        _, h_reloaded, _ = c2.get_json("/api/hub")
        if m_reloaded.get("checklist_state", {}).get(item_1) is not False:
            errs.append("Fresh server did not reload item_1=False")
        if m_reloaded.get("checklist_state", {}).get(item_2) is not True:
            errs.append("Fresh server did not reload item_2=True")
        if h_reloaded.get("user_progress", {}).get("checklists", {}).get("ritual", {}).get(item_2) is not True:
            errs.append("Fresh server /api/hub did not reload item_2=True")
    finally:
        c2.close()
        _stop_test_server(srv2, th2)

    # Invalid payload checks (must return HTTP 400)
    bad_payloads = [
        {"mechanic_id": "nonexistent", "item_id": "x_1", "checked": True},
        {"mechanic_id": "ritual", "item_id": "", "checked": True},
        {"mechanic_id": "ritual", "item_id": "ritual_1", "checked": "yes"},
        {"item_id": "ritual_1", "checked": True},
    ]
    for bp in bad_payloads:
        st_bad, body_bad, _ = client.post_json("/api/progress/checklist", bp)
        if st_bad != 400 or body_bad.get("ok") is not False:
            errs.append(f"Invalid checklist payload {bp!r} returned HTTP {st_bad} {body_bad!r}, expected 400")

    # Malformed JSON body check
    st_raw, _, raw_bytes, _ = client.request(
        "POST", "/api/progress/checklist", raw_body=b"{not-json", headers={"Content-Type": "application/json"}
    )
    if st_raw != 400:
        errs.append(f"Malformed JSON returned HTTP {st_raw}, expected 400")

    qa.metrics["gate4_checklist_post_ms"] = [round(ms1, 2), round(ms2, 2)]
    for e in errs:
        qa.defect(f"{gate}: {e}")
    qa.record(
        gate,
        len(errs) == 0,
        f"True/False toggle + /api/mechanic + /api/hub + fresh-server disk reload + 400 invalid checks OK ({ms1:.2f}ms / {ms2:.2f}ms)",
    )


# ==============================================================================
# GATE 5 — Economy Refresh Resilience (live + offline fallback, never 500)
# ==============================================================================
def run_gate_5(qa: QARunner, client: HttpClient, tmp_dir: Path) -> None:
    gate = "Gate 5 (Economy Refresh Resilience)"
    errs: List[str] = []

    orig_mgr = economy_live._DEFAULT_MANAGER
    orig_http = economy_live._http_get_json
    test_cache = tmp_dir / "gate5_economy_cache.json"

    try:
        # Sub-test A: Real refresh attempt (uses isolated cache path so repo economy_cache.json is untouched)
        economy_live._DEFAULT_MANAGER = economy_live.EconomyLiveManager(cache_path=test_cache)
        st_live, body_live, ms_live = client.post_json("/api/economy/refresh", {})
        if st_live != 200:
            errs.append(f"Live refresh returned HTTP {st_live}")
        if body_live.get("ok") is not True:
            errs.append(f"Live refresh ok={body_live.get('ok')!r}")
        if not isinstance(body_live.get("divine_to_chaos"), (int, float)) or body_live["divine_to_chaos"] <= 0:
            errs.append(f"Live refresh divine_to_chaos invalid: {body_live.get('divine_to_chaos')!r}")
        for k in ("league", "economy_status", "economy_source", "economy_updated_at"):
            if not _is_non_empty_str(body_live.get(k)):
                errs.append(f"Live refresh missing/empty {k}: {body_live.get(k)!r}")
        if not isinstance(body_live.get("priced_items_count"), int) or body_live["priced_items_count"] < 0:
            errs.append(f"Live refresh priced_items_count invalid: {body_live.get('priced_items_count')!r}")

        # Sub-test B: Simulated offline / network failure resilience (never HTTP 500!)
        economy_live._DEFAULT_MANAGER = economy_live.EconomyLiveManager(cache_path=tmp_dir / "offline_cache.json")
        economy_live._http_get_json = lambda url, timeout=3.5: (_ for _ in ()).throw(
            urllib.error.URLError("simulated network outage")
        )
        st_off, body_off, ms_off = client.post_json("/api/economy/refresh", {})
        if st_off != 200:
            errs.append(f"Offline refresh returned HTTP {st_off}, expected 200")
        if body_off.get("ok") is not True:
            errs.append(f"Offline refresh ok={body_off.get('ok')!r}")
        if not isinstance(body_off.get("divine_to_chaos"), (int, float)) or body_off["divine_to_chaos"] <= 0:
            errs.append(f"Offline refresh divine_to_chaos invalid: {body_off.get('divine_to_chaos')!r}")
        for k in ("league", "economy_status", "economy_source", "economy_updated_at"):
            if not _is_non_empty_str(body_off.get(k)):
                errs.append(f"Offline refresh missing/empty {k}")

        qa.metrics["gate5_refresh"] = {
            "live_ms": round(ms_live, 2),
            "live_status": body_live.get("economy_status"),
            "live_source": body_live.get("economy_source"),
            "live_divine_to_chaos": body_live.get("divine_to_chaos"),
            "live_priced_items": body_live.get("priced_items_count"),
            "offline_ms": round(ms_off, 2),
            "offline_status": body_off.get("economy_status"),
        }
    finally:
        economy_live._http_get_json = orig_http
        economy_live._DEFAULT_MANAGER = orig_mgr

    for e in errs:
        qa.defect(f"{gate}: {e}")
    qa.record(
        gate,
        len(errs) == 0,
        f"Live HTTP 200 ({body_live.get('economy_status')}, 1 Div={body_live.get('divine_to_chaos')}c, {body_live.get('priced_items_count')} items, {ms_live:.0f}ms) + Offline fallback HTTP 200 ({body_off.get('economy_status')}, {ms_off:.2f}ms)",
    )


# ==============================================================================
# GATE 6 — Vaal Temple Full Workflow & Latency (< 30ms)
# ==============================================================================
def run_gate_6(qa: QARunner, client: HttpClient) -> dict:
    gate = "Gate 6 (Vaal Temple Full Workflow & Latency)"
    errs: List[str] = []
    timings: Dict[str, float] = {}

    def _check_temple_payload(label: str, st: int, body: dict, ms: float) -> None:
        timings[label] = round(ms, 2)
        if st != 200:
            errs.append(f"{label}: HTTP {st} != 200 ({body!r})")
            return
        if body.get("ok") is not True:
            errs.append(f"{label}: ok != True")
        if body.get("grid_size") != 9:
            errs.append(f"{label}: grid_size={body.get('grid_size')!r}")
        if ms >= 30.0:
            errs.append(f"{label}: latency {ms:.2f}ms >= 30ms budget")
        cells = body.get("analysis", {}).get("cells", {})
        if not isinstance(cells, dict) or not cells:
            errs.append(f"{label}: analysis.cells empty")
        else:
            for k in cells.keys():
                if not re.match(r"^[0-8],[0-8]$", str(k)):
                    errs.append(f"{label}: cell key {k!r} is not 'r,c' format")
                    break
            if "8,4" not in cells:
                errs.append(f"{label}: entrance '8,4' missing from analysis.cells")

    # 0. GET /api/temple/state
    st, state_body, ms = client.get_json("/api/temple/state")
    _check_temple_payload("GET /api/temple/state", st, state_body, ms)

    # 1. reset
    st, b_reset, ms = client.post_json("/api/temple/action", {"action": "reset"})
    _check_temple_payload("action:reset", st, b_reset, ms)
    reset_cells = b_reset.get("analysis", {}).get("cells", {})
    if len(reset_cells) != 3:
        errs.append(f"action:reset expected 3 special starter cells (entrance/architect/atziri), got {len(reset_cells)}")
    if b_reset.get("analysis", {}).get("total_rooms") != 0:
        errs.append(f"action:reset expected 0 non-special rooms, got {b_reset.get('analysis', {}).get('total_rooms')}")

    # 2. set_mode
    st, b_mode_fast, ms = client.post_json("/api/temple/action", {"action": "set_mode", "mode": "fast_route"})
    _check_temple_payload("action:set_mode(fast_route)", st, b_mode_fast, ms)
    if b_mode_fast.get("mode") != "fast_route":
        errs.append(f"action:set_mode failed: mode={b_mode_fast.get('mode')!r}")

    st, b_mode_snake, ms = client.post_json("/api/temple/action", {"action": "set_mode", "mode": "endgame_snake"})
    _check_temple_payload("action:set_mode(endgame_snake)", st, b_mode_snake, ms)
    if b_mode_snake.get("mode") != "endgame_snake":
        errs.append(f"action:set_mode(endgame_snake) failed: mode={b_mode_snake.get('mode')!r}")

    # 3. set_hand
    st, b_hand, ms = client.post_json(
        "/api/temple/action", {"action": "set_hand", "hand": ["spymaster", "garrison", "armoury"]}
    )
    _check_temple_payload("action:set_hand", st, b_hand, ms)
    if b_hand.get("hand") != ["spymaster", "garrison", "armoury"]:
        errs.append(f"action:set_hand mismatch: {b_hand.get('hand')!r}")
    if not b_hand.get("recommendations"):
        errs.append("action:set_hand produced 0 recommendations")

    # 4. apply_rec
    top_rec = b_hand["recommendations"][0]
    st, b_apply, ms = client.post_json("/api/temple/action", {"action": "apply_rec", "rank": 1})
    _check_temple_payload("action:apply_rec", st, b_apply, ms)
    rec_key = f"{top_rec['r']},{top_rec['c']}"
    if rec_key not in b_apply.get("analysis", {}).get("cells", {}):
        errs.append(f"action:apply_rec did not place tile at {rec_key}")
    if len(b_apply.get("hand", [])) != 2:
        errs.append(f"action:apply_rec expected hand length 2, got {len(b_apply.get('hand', []))}")

    # 5. set_tile
    st, b_set, ms = client.post_json(
        "/api/temple/action", {"action": "set_tile", "r": 7, "c": 4, "room_id": "armoury"}
    )
    _check_temple_payload("action:set_tile", st, b_set, ms)
    if b_set.get("analysis", {}).get("cells", {}).get("7,4", {}).get("room_id") != "armoury":
        errs.append("action:set_tile did not place armoury at 7,4")

    # 6. toggle_lock
    st, b_lock, ms = client.post_json("/api/temple/action", {"action": "toggle_lock", "r": 7, "c": 4})
    _check_temple_payload("action:toggle_lock", st, b_lock, ms)
    if b_lock.get("analysis", {}).get("cells", {}).get("7,4", {}).get("locked") is not True:
        errs.append("action:toggle_lock did not lock 7,4")

    # 7. remove_tile
    st, b_rem, ms = client.post_json("/api/temple/action", {"action": "remove_tile", "r": 7, "c": 4})
    _check_temple_payload("action:remove_tile", st, b_rem, ms)
    if "7,4" in b_rem.get("analysis", {}).get("cells", {}):
        errs.append("action:remove_tile did not remove 7,4")

    # 8. example_fast
    st, b_fast, ms = client.post_json("/api/temple/action", {"action": "example_fast"})
    _check_temple_payload("action:example_fast", st, b_fast, ms)
    if b_fast.get("mode") != "fast_route":
        errs.append(f"action:example_fast mode={b_fast.get('mode')!r}")
    if b_fast.get("analysis", {}).get("atziri_unlocked") is not True:
        errs.append("action:example_fast expected atziri_unlocked == True")

    # 9. example_snake
    st, b_snake, ms = client.post_json("/api/temple/action", {"action": "example_snake"})
    _check_temple_payload("action:example_snake", st, b_snake, ms)
    sa = b_snake.get("analysis", {})
    if b_snake.get("mode") != "endgame_snake":
        errs.append(f"action:example_snake mode={b_snake.get('mode')!r}")
    if sa.get("loop_count") != 0:
        errs.append(f"action:example_snake loop_count={sa.get('loop_count')} != 0")
    if sa.get("box_2x2_count") != 0:
        errs.append(f"action:example_snake box_2x2_count={sa.get('box_2x2_count')} != 0")
    if sa.get("atziri_unlocked") is not True:
        errs.append(f"action:example_snake atziri_unlocked={sa.get('atziri_unlocked')!r} != True")
    if (sa.get("t3_count") or 0) < 10:
        errs.append(f"action:example_snake t3_count={sa.get('t3_count')} < 10")

    # 10. POST /api/temple/recommend
    st, b_rec, ms = client.post_json(
        "/api/temple/recommend",
        {"hand": ["spymaster", "garrison", "armoury"], "mode": "endgame_snake"},
    )
    _check_temple_payload("POST /api/temple/recommend", st, b_rec, ms)

    # Error handling: invalid actions -> 400
    for bad in (
        {"action": "unknown_op"},
        {"action": "set_tile", "r": 99, "c": 0, "room_id": "armoury"},
        {"action": "set_tile", "r": 4, "c": 4, "room_id": "invalid_room"},
        {"action": "set_mode", "mode": "invalid_mode"},
    ):
        st_b, body_b, _ = client.post_json("/api/temple/action", bad)
        if st_b != 400 or body_b.get("ok") is not False:
            errs.append(f"Invalid temple action {bad!r} returned HTTP {st_b} {body_b!r}, expected 400")

    vals = list(timings.values())
    mn, avg, mx = min(vals), sum(vals) / len(vals), max(vals)
    qa.metrics["gate6_temple_ms"] = {
        "min": round(mn, 2),
        "avg": round(avg, 2),
        "max": round(mx, 2),
        "per_op": timings,
        "example_snake_stats": {
            "loop_count": sa.get("loop_count"),
            "box_2x2_count": sa.get("box_2x2_count"),
            "atziri_unlocked": sa.get("atziri_unlocked"),
            "t3_count": sa.get("t3_count"),
            "total_rooms": sa.get("total_rooms"),
            "total_score": sa.get("total_score"),
        },
    }

    for e in errs:
        qa.defect(f"{gate}: {e}")
    qa.record(
        gate,
        len(errs) == 0,
        f"All 9 actions + /state + /recommend OK | example_snake: loops={sa.get('loop_count')}, box2x2={sa.get('box_2x2_count')}, atziri={sa.get('atziri_unlocked')}, T3={sa.get('t3_count')} | latency min={mn:.2f}ms avg={avg:.2f}ms max={mx:.2f}ms",
    )
    return b_snake


# ==============================================================================
# GATE 7 — Frontend Assets, JS Syntax, CSS Scrollability & Contract Alignment
# ==============================================================================
def run_gate_7(
    qa: QARunner,
    client: HttpClient,
    hub_payload: dict,
    detail_payloads: Dict[str, dict],
    temple_payload: dict,
) -> None:
    gate = "Gate 7 (Frontend Assets, Syntax, CSS & Contract Alignment)"
    errs: List[str] = []

    # 7.1 Static routes & exact Content-Types
    expected_assets = [
        ("/", "text/html; charset=utf-8"),
        ("/?popout=temple", "text/html; charset=utf-8"),
        ("/styles.css", "text/css; charset=utf-8"),
        ("/app.js", "application/javascript; charset=utf-8"),
        ("/temple_widget.js", "application/javascript; charset=utf-8"),
    ]
    asset_bodies: Dict[str, str] = {}
    asset_ms: Dict[str, float] = {}
    for route, expected_ct in expected_assets:
        st, hdrs, raw, ms = client.request("GET", route)
        asset_ms[route] = round(ms, 2)
        if st != 200:
            errs.append(f"GET {route} returned HTTP {st}")
        ct = hdrs.get("content-type", "")
        if ct != expected_ct:
            errs.append(f"GET {route} Content-Type={ct!r}, expected {expected_ct!r}")
        if not raw:
            errs.append(f"GET {route} returned empty body")
        if hdrs.get("cache-control") != "no-cache":
            errs.append(f"GET {route} Cache-Control={hdrs.get('cache-control')!r}, expected 'no-cache'")
        asset_bodies[route] = raw.decode("utf-8", errors="replace")

    # 7.2 Path traversal protection
    for trav in ("/../server.py", "/%2e%2e/server.py", "/..%5cserver.py", "/web/../server.py"):
        st, _, raw, _ = client.request("GET", trav)
        if st not in (403, 404):
            errs.append(f"Path traversal {trav!r} returned HTTP {st}, expected 403/404")
        if b"ThreadingHTTPServer" in raw:
            errs.append(f"Path traversal {trav!r} leaked server.py source!")

    # 7.3 JS syntax validation via node --check
    node_exe = shutil.which("node")
    node_checked = False
    if node_exe:
        node_checked = True
        for js_file in (WEB_DIR / "app.js", WEB_DIR / "temple_widget.js"):
            proc = subprocess.run(
                [node_exe, "--check", str(js_file)],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if proc.returncode != 0:
                errs.append(f"node --check failed on {js_file.name}: {proc.stderr.strip()}")

    # 7.4 CSS scrollability audit (zero `height: 100vh` / `overflow: hidden` scroll traps on html/body)
    css_text = asset_bodies.get("/styles.css", "")
    # Strip CSS comments before checking rules
    css_no_comments = re.sub(r"/\*.*?\*/", "", css_text, flags=re.DOTALL)
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", css_no_comments):
        selector = m.group(1).strip()
        body = m.group(2)
        selectors = [s.strip().lower() for s in selector.split(",")]
        if any(s in ("html", "body", "html, body") or s.startswith("body.") for s in selectors):
            # Ignore descendant selectors like `body.popout-mode .top-bar`
            root_only = [s for s in selectors if " " not in s and ">" not in s]
            if root_only:
                if re.search(r"(?<![a-z-])height\s*:\s*100vh\b", body, re.IGNORECASE):
                    errs.append(f"CSS scroll trap: `{selector}` sets `height: 100vh`")
                if re.search(r"(?<![a-z-])overflow(?:-y)?\s*:\s*hidden\b", body, re.IGNORECASE):
                    errs.append(f"CSS scroll trap: `{selector}` sets `overflow(-y): hidden`")

    if re.search(r"backdrop-filter\s*:", css_no_comments, re.IGNORECASE):
        errs.append("CSS uses backdrop-filter (avoid for 60fps scroll performance)")

    # 7.5 HTML DOM IDs referenced by app.js exist in index.html (static shell IDs)
    html_text = asset_bodies.get("/", "")
    app_js = asset_bodies.get("/app.js", "")
    temple_js = asset_bodies.get("/temple_widget.js", "")

    html_ids = set(re.findall(r'\bid=["\']([^"\']+)["\']', html_text))
    # Dynamic IDs injected inside app.js innerHTML templates
    js_dynamic_ids = set(re.findall(r'\bid=["\']([^"\']+)["\']', app_js))
    known_ids = html_ids | js_dynamic_ids
    for ref_id in sorted(set(re.findall(r"getElementById\(['\"]([^'\"]+)['\"]\)", app_js))):
        if ref_id not in known_ids:
            errs.append(f"app.js references getElementById('{ref_id}') not found in index.html or JS templates")

    # 7.6 Deep Frontend <-> Backend JSON field-name contract audit!
    sample_mech = hub_payload["mechanics"][0]
    sample_detail = detail_payloads["ritual"]

    # Check app.js fields accessed on /api/hub, /api/mechanic/<id>, /api/economy/refresh, /api/progress/checklist
    hub_expected_keys = {
        "league", "divine_to_chaos", "economy_updated_at", "economy_source",
        "mechanics", "user_progress",
    }
    missing_hub = hub_expected_keys - set(hub_payload.keys())
    if missing_hub:
        errs.append(f"Backend /api/hub missing keys expected by app.js: {sorted(missing_hub)}")

    # Extract every field app.js reads on mechanic (`m.<field>`, `mech.<field>`, `top.<field>`)
    mech_keys_actual = set(sample_mech.keys()) | set(sample_detail.keys())
    app_mech_refs = set(re.findall(r"\b(?:m|mech|top)\.([a-z][a-z0-9_]+)\b", app_js))
    # Ignore JS built-ins / non-mechanic variables
    js_ignore = {"id", "length", "map", "filter", "forEach", "slice", "find", "some", "toLowerCase", "toFixed"}
    for field in sorted(app_mech_refs - js_ignore):
        if field not in mech_keys_actual:
            errs.append(f"Contract mismatch: app.js accesses mechanic.{field}, NOT in backend payload")

    # Check nested object fields used by app.js
    nested_checks = [
        ("build_profile", sample_mech["build_profile"], {"clear_rating", "boss_rating", "tank_rating", "ideal_builds_pt"}),
        ("unlock_bosses[0]", sample_mech["unlock_bosses"][0], {"stage", "boss_name", "how_to_find", "tip_pt"}),
        ("atlas_main_tree[0]", sample_mech["atlas_main_tree"][0], {"node_name", "priority", "effect_pt"}),
        ("atlas_mechanic_tree[0]", sample_mech["atlas_mechanic_tree"][0], {"points_tier", "node_name", "effect_pt"}),
        ("tablets_guide", sample_mech["tablets_guide"], {"tablet_type", "quantity_needed", "prefix_mods", "suffix_mods", "avoid_mods", "buying_tip_pt"}),
        ("tower_setup", sample_mech["tower_setup"], {"overlap_target", "ideal_biomes", "positioning_steps_pt", "pro_tip_pt"}),
        ("waystone_t15_t16", sample_mech["waystone_t15_t16"], {"recommended_tier", "craft_steps_pt", "distilled_anoint", "good_mods", "deadly_mods"}),
        ("valuable_drops[0]", sample_mech["valuable_drops"][0], {"item_name", "poe_ninja_name", "category", "estimated_price_text", "live_chaos", "live_divine", "action_pt", "drop_source_pt"}),
        ("step_by_step_strategy[0]", sample_mech["step_by_step_strategy"][0], {"step", "title_pt", "detail_pt"}),
        ("quick_checklist[0]", sample_mech["quick_checklist"][0], {"id", "label_pt"}),
        ("calc_defaults", sample_mech["calc_defaults"], {"maps_count", "tablet_cost_div", "waystone_cost_div", "expected_gross_div", "avg_minutes_per_map"}),
    ]
    for label, obj, req_fields in nested_checks:
        missing = req_fields - set(obj.keys())
        if missing:
            errs.append(f"Contract mismatch in {label}: missing {sorted(missing)}")

    # Check temple_widget.js fields against actual /api/temple/state payload
    t_analysis = temple_payload["analysis"]
    sample_cell = next(iter(t_analysis["cells"].values()))
    sample_room = temple_payload["rooms_catalog"][0]

    temple_nested_checks = [
        ("temple root", temple_payload, {"ok", "grid_size", "mode", "hand", "board", "analysis", "blueprint", "recommendations", "rooms_catalog"}),
        ("temple.analysis", t_analysis, {
            "cells", "architect_connected", "architect_distance", "royal_access_connected",
            "atziri_unlocked", "atziri_distance", "t3_count", "total_rooms", "total_score",
            "loop_count", "box_2x2_count", "recommended_locks", "warnings",
        }),
        ("temple.analysis.cells[k]", sample_cell, {
            "r", "c", "coord_label", "room_id", "tier", "display_name", "connected",
            "powered", "locked", "in_loop", "in_box_2x2", "destab_risk",
            "recommend_lock", "lock_reason", "conversion_name",
        }),
        ("temple.rooms_catalog[0]", sample_room, {
            "id", "name", "short_name", "icon", "family", "color", "border_color",
            "description", "requires_power", "is_special", "is_placeable_in_hand",
        }),
    ]
    for label, obj, req_fields in temple_nested_checks:
        missing = req_fields - set(obj.keys())
        if missing:
            errs.append(f"Temple contract mismatch in {label}: missing {sorted(missing)}")

    # Extract every `cell.<field>`, `a.<field>`, `rec.<field>`, `bp.<field>`, `spec.<field>` from temple_widget.js
    dom_elem_props = {"type", "dataset", "className", "setAttribute", "innerHTML", "style", "title"}
    temple_checks_vars = [
        ("cell", set(sample_cell.keys()), js_ignore | dom_elem_props),
        ("a", set(t_analysis.keys()), js_ignore),
        ("spec", set(sample_room.keys()), js_ignore),
    ]
    if temple_payload.get("recommendations"):
        temple_checks_vars.append(("rec", set(temple_payload["recommendations"][0].keys()), js_ignore))
    if temple_payload.get("blueprint"):
        temple_checks_vars.append(("bp", set(temple_payload["blueprint"][0].keys()), js_ignore))

    for var_name, actual_keys, ignore_set in temple_checks_vars:
        refs = set(re.findall(rf"\b{var_name}\.([a-z][a-z0-9_]+)\b", temple_js))
        for field in sorted(refs - ignore_set):
            if field not in actual_keys:
                errs.append(f"Temple contract mismatch: temple_widget.js reads `{var_name}.{field}`, NOT in backend payload")

    # Verify every action sent by temple_widget.js is supported by server.py
    sent_actions = set(re.findall(r"action:\s*['\"]([a-z_]+)['\"]", temple_js))
    supported_actions = {
        "set_tile", "remove_tile", "toggle_lock", "set_mode", "set_hand",
        "apply_rec", "reset", "example_fast", "example_snake",
    }
    unknown_sent = sent_actions - supported_actions
    if unknown_sent:
        errs.append(f"temple_widget.js sends unsupported actions: {sorted(unknown_sent)}")

    # Verify Pop-Out window size / query param consistency
    if "/?popout=temple" not in temple_js or "params.get('popout') === 'temple'" not in app_js:
        errs.append("Pop-Out query param `/?popout=temple` mismatch between temple_widget.js and app.js")

    qa.metrics["gate7_assets"] = {
        "asset_ms": asset_ms,
        "node_checked": node_checked,
        "app_mech_fields_verified": len(app_mech_refs),
        "temple_actions_verified": sorted(sent_actions),
    }

    for e in errs:
        qa.defect(f"{gate}: {e}")
    qa.record(
        gate,
        len(errs) == 0,
        f"5/5 static routes HTTP 200 + traversal blocked + node --check={'OK' if node_checked else 'skipped'} + CSS scroll-safe + 100% frontend<->backend contract match",
    )


# ==============================================================================
# GATE 8 — File Hygiene Check
# ==============================================================================
def run_gate_8(qa: QARunner, vaal_snapshot_before: Dict[str, Tuple[int, float]]) -> None:
    gate = "Gate 8 (File Hygiene)"
    errs: List[str] = []

    # 8.1 Verify required poe2_farm_hub files exist
    required_files = [
        HUB_DIR / "ARCHITECTURE.md",
        HUB_DIR / "research_meta.json",
        HUB_DIR / "economy_live.py",
        HUB_DIR / "mechanics_data.py",
        HUB_DIR / "server.py",
        HUB_DIR / "run_hub.py",
        HUB_DIR / "Abrir_PoE2_Farm_Hub.bat",
        HUB_DIR / "test_farm_hub.py",
        WEB_DIR / "index.html",
        WEB_DIR / "styles.css",
        WEB_DIR / "app.js",
        WEB_DIR / "temple_widget.js",
    ]
    for f in required_files:
        if not f.exists():
            errs.append(f"Missing required project file: {f.relative_to(REPO_ROOT)}")

    # 8.2 Verify vaal_temple_builder/ was NOT modified
    if not VAAL_DIR.exists():
        errs.append("vaal_temple_builder/ directory missing")
    else:
        allowed_vaal_files = {
            "Abrir_Templo_Vaal.bat",
            "run_builder.py",
            "temple_app.py",
            "temple_engine.py",
            "temple_rules.py",
            "temple_state.json",
            "test_temple_engine.py",
        }
        actual_vaal_files = {p.name for p in VAAL_DIR.iterdir() if p.is_file()}
        unexpected_vaal = actual_vaal_files - allowed_vaal_files
        if unexpected_vaal:
            errs.append(f"Unexpected files added to vaal_temple_builder/: {sorted(unexpected_vaal)}")

        vaal_snapshot_after = {
            p.name: (p.stat().st_size, p.stat().st_mtime)
            for p in VAAL_DIR.iterdir()
            if p.is_file()
        }
        if vaal_snapshot_after != vaal_snapshot_before:
            errs.append("vaal_temple_builder/ files were mutated during test execution!")

    # 8.3 Verify no stray Farm Hub files leaked into repo root
    stray_root_names = {"farm_hub.py", "user_progress.json", "economy_cache.json", "research_meta.json"}
    for name in stray_root_names:
        if (REPO_ROOT / name).exists():
            errs.append(f"Stray file at repo root: {name}")

    for e in errs:
        qa.defect(f"{gate}: {e}")
    qa.record(
        gate,
        len(errs) == 0,
        f"All {len(required_files)} required files present under poe2_farm_hub/ and vaal_temple_builder/ untouched",
    )


def main() -> int:
    print("=" * 76)
    print("PoE 2 Farm Hub — Automated QA & Performance Test Suite (8 Quality Gates)")
    print("=" * 76)

    qa = QARunner()
    vaal_snapshot_before = {
        p.name: (p.stat().st_size, p.stat().st_mtime)
        for p in VAAL_DIR.iterdir()
        if p.is_file()
    } if VAAL_DIR.exists() else {}

    with tempfile.TemporaryDirectory(prefix="poe2_farm_hub_qa_") as tmp_str:
        tmp_dir = Path(tmp_str)

        # Gate 1 runs in its own completely clean cold-start server
        run_gate_1(qa, tmp_dir)

        # Main shared test server for Gates 2, 3, 4, 5, 6, 7 (isolated progress file!)
        progress_path = tmp_dir / "user_progress.json"
        srv, th = _start_test_server(progress_path=progress_path, auto_refresh_economy=False)
        client = HttpClient("127.0.0.1", srv.server_port)
        try:
            hub_payload = run_gate_2(qa, client)
            detail_payloads = run_gate_3(qa, client)
            run_gate_4(qa, client, progress_path, hub_payload)
            run_gate_5(qa, client, tmp_dir)
            temple_payload = run_gate_6(qa, client)
            run_gate_7(qa, client, hub_payload, detail_payloads, temple_payload)
        finally:
            client.close()
            _stop_test_server(srv, th)

        run_gate_8(qa, vaal_snapshot_before)

    passed_count = sum(1 for _, ok, _ in qa.results if ok)
    total_count = len(qa.results)
    print("-" * 76)
    print(f"SUMMARY: {passed_count}/{total_count} Gates PASSED | {len(qa.defects)} Defects Found")
    print("METRICS JSON:")
    print(json.dumps(qa.metrics, indent=2, ensure_ascii=False))
    print("=" * 76)
    return 0 if passed_count == total_count else 1


if __name__ == "__main__":
    raise SystemExit(main())
