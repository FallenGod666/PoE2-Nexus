"""
PoE2 Nexus Lab — Comprehensive Automated QA & Release Certification Suite (Q1–Q8).

Owned exclusively by QA, Performance & Release Verifier (`qa_performance_engineer`).
Runs cleanly with `.venv\\Scripts\\python.exe poe2_v3_lab\\test_v3_lab.py` (or `-m unittest`)
with zero live internet dependency and zero PoE 2 game client required.

Certifies all 8 Quality Gates:
- Q1: Cold Boot & Health Latency (< 500ms, isolated temp state, service == "poe2-v3-lab")
- Q2: Pilar 1 Build Discovery & Audit (< 100ms, Demo + synthetic XML, sync to CopilotEngine)
- Q3: Pilar 1 Multi-Slot Knapsack Mathematical Proof (direct domino solver + E2E HTTP job)
- Q4: Pilar 2 Client.txt Watcher & Log Parser (EN/PT-BR, spoof rejection, EOF tail, truncation)
- Q5: Pilar 2 Clipboard Triage (Waystone RUN/REROLL + Currency price check & drop logging)
- Q6: Pilar 2 All 7 1-Click Simulation Triggers
- Q7: True SSE Live Streaming (/api/copilot/stream < 1.0s) & Atomic Persistence across reload + Reset
- Q8: Frontend Integrity, Node syntax checks, CSS/CDN audit, Contract Alignment, Launcher Smoke & Isolation
"""

from __future__ import annotations

import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, Dict, List, Optional, Tuple
import unittest
import urllib.error
import urllib.request

LAB_DIR = Path(__file__).resolve().parent
REPO_ROOT = LAB_DIR.parent

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from poe2_v3_lab import budget_optimizer  # noqa: E402
from poe2_v3_lab import client_log_watcher  # noqa: E402
from poe2_v3_lab import copilot_engine  # noqa: E402
from poe2_v3_lab import server as lab_server  # noqa: E402


# Collected performance metrics printed at end of suite
METRICS: Dict[str, Any] = {}


def _http_request(
    host: str,
    port: int,
    method: str,
    path: str,
    body: Optional[Any] = None,
    raw_body: Optional[bytes] = None,
    timeout: float = 5.0,
) -> Tuple[int, Dict[str, str], bytes]:
    """Low-level HTTP/1.1 client that preserves raw path (for traversal tests) and non-2xx statuses."""
    conn = http.client.HTTPConnection(host, port, timeout=timeout)
    try:
        headers: Dict[str, str] = {}
        payload: Optional[bytes] = None
        if raw_body is not None:
            payload = raw_body
            headers["Content-Type"] = "application/json"
            headers["Content-Length"] = str(len(payload))
        elif body is not None:
            payload = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
            headers["Content-Length"] = str(len(payload))
        conn.request(method, path, body=payload, headers=headers)
        resp = conn.getresponse()
        data = resp.read()
        resp_headers = {k.lower(): v for k, v in resp.getheaders()}
        return resp.status, resp_headers, data
    finally:
        conn.close()


def _http_json(
    host: str,
    port: int,
    method: str,
    path: str,
    body: Optional[Any] = None,
    raw_body: Optional[bytes] = None,
    timeout: float = 5.0,
) -> Tuple[int, Dict[str, str], Any]:
    status, headers, data = _http_request(host, port, method, path, body=body, raw_body=raw_body, timeout=timeout)
    parsed = json.loads(data.decode("utf-8")) if data else None
    return status, headers, parsed


def _read_sse_event(resp: http.client.HTTPResponse, timeout_sec: float = 2.0) -> Optional[Tuple[str, str]]:
    """Read one complete SSE frame (`event: ...\\ndata: ...\\n\\n`) from an open HTTPResponse."""
    event_name = "message"
    data_lines: List[str] = []
    deadline = time.monotonic() + timeout_sec
    sock = getattr(resp, "fp", None)
    if sock is not None and hasattr(sock, "raw") and hasattr(sock.raw, "_sock"):
        try:
            sock.raw._sock.settimeout(timeout_sec)
        except Exception:
            pass

    while time.monotonic() < deadline:
        raw_line = resp.readline()
        if not raw_line:
            return None
        line = raw_line.decode("utf-8", errors="replace").rstrip("\r\n")
        if line == "":
            if data_lines:
                return event_name, "\n".join(data_lines)
            continue
        if line.startswith(":"):
            # keepalive comment
            continue
        if line.startswith("event:"):
            event_name = line[len("event:"):].strip()
        elif line.startswith("data:"):
            data_lines.append(line[len("data:"):].strip())
    return None


def _start_isolated_server(
    state_path: Path,
    copilot: Optional[copilot_engine.CopilotEngine] = None,
) -> Tuple[lab_server.V3LabHTTPServer, threading.Thread, int]:
    eng = copilot if copilot is not None else copilot_engine.CopilotEngine()
    srv = lab_server.create_server(
        host="127.0.0.1",
        port=0,
        state_path=state_path,
        auto_refresh_economy=False,
        copilot=eng,
        verbose=False,
    )
    port = int(srv.server_port)
    thr = threading.Thread(
        target=srv.serve_forever,
        kwargs={"poll_interval": 0.05},
        daemon=True,
    )
    thr.start()
    return srv, thr, port


def _stop_server(srv: lab_server.V3LabHTTPServer, thr: threading.Thread) -> None:
    try:
        if hasattr(srv, "copilot") and srv.copilot is not None:
            srv.copilot.stop_watching()
    except Exception:
        pass
    srv.shutdown()
    srv.server_close()
    thr.join(timeout=2.0)


SYNTHETIC_POB2_XML = """<?xml version="1.0" encoding="UTF-8"?>
<PathOfBuilding2>
  <Build level="88" className="Ranger" ascendClassName="Deadeye" mainSocketGroup="1">
    <PlayerStat stat="FullDPS" value="185000"/>
    <PlayerStat stat="TotalEHP" value="24500"/>
    <PlayerStat stat="Life" value="2420"/>
    <PlayerStat stat="EnergyShield" value="480"/>
    <PlayerStat stat="Spirit" value="130"/>
    <PlayerStat stat="FireResist" value="75"/>
    <PlayerStat stat="ColdResist" value="76"/>
    <PlayerStat stat="LightningResist" value="64"/>
    <PlayerStat stat="ChaosResist" value="-10"/>
    <PlayerStat stat="Str" value="72"/>
    <PlayerStat stat="Dex" value="218"/>
    <PlayerStat stat="Int" value="84"/>
    <PlayerStat stat="PhysicalMaximumHitTaken" value="8200"/>
    <PlayerStat stat="FireMaximumHitTaken" value="16500"/>
    <PlayerStat stat="ColdMaximumHitTaken" value="16800"/>
    <PlayerStat stat="LightningMaximumHitTaken" value="10400"/>
    <PlayerStat stat="ChaosMaximumHitTaken" value="2950"/>
  </Build>
  <Skills activeSkillSet="1">
    <SkillSet id="1">
      <Skill enabled="true" label="Lightning Arrow">
        <Gem nameSpec="Lightning Arrow" enabled="true"/>
      </Skill>
    </SkillSet>
  </Skills>
  <Items activeItemSet="1">
    <Item id="1">
Rarity: RARE
Storm Visor
Viper Cap
Evasion: 210
+48 to maximum Life
+22% to Fire Resistance
    </Item>
    <Item id="2">
Rarity: RARE
Gale Treads
Lizardscale Boots
Evasion: 195
+20% increased Movement Speed
+35 to maximum Life
+18% to Cold Resistance
    </Item>
    <ItemSet id="1">
      <Slot name="Helmet" itemId="1"/>
      <Slot name="Boots" itemId="2"/>
    </ItemSet>
  </Items>
</PathOfBuilding2>
"""


class TestV3LabQualityGates(unittest.TestCase):
    """Certifies all 8 Quality Gates (Q1–Q8) of PoE2 Nexus Lab."""

    # ------------------------------------------------------------------
    # Q1 — Cold Boot & Health Latency
    # ------------------------------------------------------------------
    def test_q1_cold_boot_and_health_latency(self) -> None:
        self.assertEqual(lab_server.DEFAULT_PORT, 8780, "v3.0 Lab must default to port 8780 (isolated from Farm Hub 8765)")
        with tempfile.TemporaryDirectory(prefix="poe2_v3_q1_") as td:
            state_path = Path(td) / "lab_state.json"
            t0 = time.perf_counter()
            srv, thr, port = _start_isolated_server(state_path)
            try:
                status, headers, data = _http_json("127.0.0.1", port, "GET", "/api/health")
                boot_ms = (time.perf_counter() - t0) * 1000.0
                METRICS["Q1_cold_boot_health_ms"] = round(boot_ms, 2)

                self.assertEqual(status, 200)
                self.assertIn("application/json", headers.get("content-type", ""))
                self.assertIsInstance(data, dict)
                self.assertTrue(data["ok"])
                self.assertEqual(data["service"], "poe2-v3-lab")
                self.assertEqual(data["port"], port)
                self.assertIn(data["economy_status"], ("live", "cached", "baseline"))
                self.assertLess(boot_ms, 500.0, f"Cold boot + health took {boot_ms:.1f}ms (budget < 500ms)")

                # Warm health latency check
                t1 = time.perf_counter()
                st2, _, _ = _http_json("127.0.0.1", port, "GET", "/api/health")
                warm_ms = (time.perf_counter() - t1) * 1000.0
                METRICS["Q1_warm_health_ms"] = round(warm_ms, 2)
                self.assertEqual(st2, 200)
            finally:
                _stop_server(srv, thr)

    # ------------------------------------------------------------------
    # Q2 — Pilar 1 Build Discovery & Audit (+ Sync to CopilotEngine)
    # ------------------------------------------------------------------
    def test_q2_build_discovery_audit_and_copilot_sync(self) -> None:
        with tempfile.TemporaryDirectory(prefix="poe2_v3_q2_") as td:
            state_path = Path(td) / "lab_state.json"
            srv, thr, port = _start_isolated_server(state_path)
            try:
                # 1. GET /api/optimizer/builds
                status, _, bdata = _http_json("127.0.0.1", port, "GET", "/api/optimizer/builds")
                self.assertEqual(status, 200)
                self.assertTrue(bdata["ok"])
                builds = bdata["builds"]
                self.assertIsInstance(builds, list)
                self.assertGreaterEqual(len(builds), 1)
                demo_entries = [b for b in builds if b.get("is_demo") is True]
                self.assertEqual(len(demo_entries), 1)
                self.assertEqual(demo_entries[0]["path"], budget_optimizer.DEMO_BUILD_PATH)
                METRICS["Q2_builds_discovered"] = len(builds)

                # 2. POST /api/optimizer/audit (Demo build) < 100ms
                t0 = time.perf_counter()
                st_a, _, adata = _http_json(
                    "127.0.0.1",
                    port,
                    "POST",
                    "/api/optimizer/audit",
                    body={"build_path": budget_optimizer.DEMO_BUILD_PATH},
                )
                demo_audit_ms = (time.perf_counter() - t0) * 1000.0
                METRICS["Q2_demo_audit_ms"] = round(demo_audit_ms, 2)

                self.assertEqual(st_a, 200)
                self.assertTrue(adata["ok"])
                self.assertLess(demo_audit_ms, 100.0, f"Demo audit took {demo_audit_ms:.1f}ms (budget < 100ms)")

                audit = adata["audit"]
                self.assertGreater(audit["full_dps"], 0)
                self.assertGreater(audit["ehp"], 0)
                self.assertGreater(audit["life"], 0)
                self.assertGreater(audit["spirit"], 0)
                for rk in ("fire", "cold", "lightning", "chaos"):
                    self.assertIn(rk, audit["resistances"])
                for ak in ("str", "dex", "int"):
                    self.assertIn(ak, audit["attributes"])
                    self.assertGreater(audit["attributes"][ak], 0)
                for mk in ("phys", "fire", "cold", "lightning", "chaos"):
                    self.assertIn(mk, audit["max_hits"])
                    self.assertGreater(audit["max_hits"][mk], 0)
                self.assertIsInstance(audit["slots"], list)
                self.assertGreaterEqual(len(audit["slots"]), 6)
                for slot in audit["slots"]:
                    self.assertIn("slot", slot)
                    self.assertIn("weakness_score", slot)
                    self.assertGreaterEqual(slot["weakness_score"], 0)
                    self.assertLessEqual(slot["weakness_score"], 100)
                    self.assertIsInstance(slot["bottleneck_tags"], list)

                # 3. Synthetic real PoB2 XML audit + verify active_build_defenses sync to CopilotEngine
                xml_path = Path(td) / "Deadeye_LA_88.xml"
                xml_path.write_text(SYNTHETIC_POB2_XML, encoding="utf-8")

                t1 = time.perf_counter()
                st_x, _, xdata = _http_json(
                    "127.0.0.1",
                    port,
                    "POST",
                    "/api/optimizer/audit",
                    body={"build_path": str(xml_path)},
                )
                xml_audit_ms = (time.perf_counter() - t1) * 1000.0
                METRICS["Q2_xml_audit_ms"] = round(xml_audit_ms, 2)

                self.assertEqual(st_x, 200)
                self.assertLess(xml_audit_ms, 100.0, f"XML audit took {xml_audit_ms:.1f}ms (budget < 100ms)")
                xaudit = xdata["audit"]
                self.assertFalse(xaudit["is_demo"])
                self.assertEqual(xaudit["level"], 88)
                self.assertEqual(xaudit["life"], 2420)
                self.assertEqual(xaudit["spirit"], 130)
                self.assertEqual(xaudit["resistances"]["lightning"], 64)
                self.assertEqual(xaudit["resistances"]["chaos"], -10)
                self.assertEqual(xaudit["attributes"]["dex"], 218)

                # Verify sync to CopilotEngine via GET /api/copilot/state
                st_cp, _, cpdata = _http_json("127.0.0.1", port, "GET", "/api/copilot/state")
                self.assertEqual(st_cp, 200)
                defenses = cpdata["state"]["active_build_defenses"]
                self.assertEqual(defenses["life"], 2420)
                self.assertEqual(defenses["es"], 480)
                self.assertEqual(defenses["resistances"]["lightning"], 64)
                self.assertEqual(defenses["resistances"]["chaos"], -10)
                self.assertEqual(defenses["max_hits"]["chaos"], 2950)

                # 4. Missing file -> 404
                st_404, _, _ = _http_json(
                    "127.0.0.1",
                    port,
                    "POST",
                    "/api/optimizer/audit",
                    body={"build_path": str(Path(td) / "does_not_exist.xml")},
                )
                self.assertEqual(st_404, 404)
            finally:
                _stop_server(srv, thr)

    # ------------------------------------------------------------------
    # Q3 — Pilar 1 Multi-Slot Knapsack Mathematical Proof
    # ------------------------------------------------------------------
    def test_q3_multi_slot_knapsack_proof_and_http_e2e(self) -> None:
        # Part 1: Direct mathematical proof of domino-effect constraint solving
        synthetic_audit = {
            "build_path": "synthetic_math_proof",
            "is_demo": True,
            "name": "Math Proof Build",
            "class_name": "Assassin",
            "level": 85,
            "main_skill": "Blade of Night",
            "full_dps": 150000.0,
            "ehp": 20000.0,
            "life": 2200,
            "es": 600,
            "spirit": 120,
            "resistances": {"fire": 75, "cold": 78, "lightning": 78, "chaos": 10},
            "attributes": {"str": 100, "dex": 160, "int": 100},
            "max_hits": {"phys": 7500, "fire": 15000, "cold": 15500, "lightning": 15500, "chaos": 4000},
            "slots": [],
        }

        glass_cannon_ring = {
            "item_name": "Blood Spiral",
            "base_type": "Breach Ring",
            "price_div": 3.5,
            "dps_delta_pct": 28.0,
            "ehp_delta_pct": -2.0,
            "life_delta": 0,
            "es_delta": 0,
            "res_deltas": {"fire": -22, "cold": 0, "lightning": 0, "chaos": 0},
            "attr_deltas": {"str": 0, "dex": 10, "int": 0},
            "spirit_delta": 0,
            "mods": ["+28% DPS", "-22% Fire Res vs equipped"],
        }

        fire_rescue_boots = {
            "item_name": "Ember Striders",
            "base_type": "Sekhema Sandals",
            "price_div": 2.0,
            "dps_delta_pct": 2.5,
            "ehp_delta_pct": 6.0,
            "life_delta": 65,
            "es_delta": 0,
            "res_deltas": {"fire": 28, "cold": 4, "lightning": 0, "chaos": 0},
            "attr_deltas": {"str": 0, "dex": 0, "int": 0},
            "spirit_delta": 0,
            "mods": ["+28% Fire Res", "+65 maximum Life", "+30% Movement Speed"],
        }

        # 1a. High-DPS Ring ALONE drops Fire Res from 75% -> 53%: MUST be rejected alone!
        cart_ring_only = budget_optimizer.solve_multi_slot_cart(
            audit=synthetic_audit,
            candidates_by_slot={"Ring 1": [glass_cannon_ring]},
            budget_div=6.0,
            goal="dps",
            min_ele_res=75,
            min_chaos_res=0,
            keep_attributes=True,
            keep_spirit=True,
        )
        self.assertTrue(cart_ring_only["constraints_ok"])
        self.assertEqual(
            len(cart_ring_only["items"]),
            0,
            "High-DPS Ring dropping Fire Res below 75% MUST be rejected when no partner slot rescues Fire Res!",
        )
        self.assertGreaterEqual(cart_ring_only["after_stats"]["resistances"]["fire"], 75)

        # 1b. With Fire-Res Boots available, solver MUST automatically pair Ring 1 + Boots!
        t_solve = time.perf_counter()
        cart_paired = budget_optimizer.solve_multi_slot_cart(
            audit=synthetic_audit,
            candidates_by_slot={
                "Ring 1": [glass_cannon_ring],
                "Boots": [fire_rescue_boots],
            },
            budget_div=6.0,
            goal="dps",
            min_ele_res=75,
            min_chaos_res=0,
            keep_attributes=True,
            keep_spirit=True,
        )
        solve_ms = (time.perf_counter() - t_solve) * 1000.0
        METRICS["Q3_direct_knapsack_ms"] = round(solve_ms, 2)

        self.assertTrue(cart_paired["constraints_ok"])
        paired_slots = {it["slot"] for it in cart_paired["items"]}
        self.assertEqual(
            paired_slots,
            {"Ring 1", "Boots"},
            f"Solver must pair Ring 1 + Boots to rescue Fire Res; got {paired_slots}",
        )
        self.assertEqual(cart_paired["after_stats"]["resistances"]["fire"], 81)
        self.assertGreaterEqual(cart_paired["after_stats"]["resistances"]["fire"], 75)
        self.assertLessEqual(cart_paired["total_cost_div"], 6.0)
        self.assertGreater(cart_paired["net_dps_pct"], 25.0)

        # Part 2: End-to-End HTTP POST /api/optimizer/run (9 Div instant mode) -> poll job
        with tempfile.TemporaryDirectory(prefix="poe2_v3_q3_") as td:
            state_path = Path(td) / "lab_state.json"
            srv, thr, port = _start_isolated_server(state_path)
            try:
                budget = 9.0
                t_run = time.perf_counter()
                st_run, _, rdata = _http_json(
                    "127.0.0.1",
                    port,
                    "POST",
                    "/api/optimizer/run",
                    body={
                        "build_path": budget_optimizer.DEMO_BUILD_PATH,
                        "budget_div": budget,
                        "goal": "balanced",
                        "slots": "auto",
                        "min_ele_res": 75,
                        "min_chaos_res": 0,
                        "keep_attributes": True,
                        "keep_spirit": True,
                        "use_live_trade": False,
                    },
                )
                self.assertEqual(st_run, 202)
                self.assertTrue(rdata["ok"])
                job_id = rdata["job_id"]
                self.assertTrue(job_id)

                job: Dict[str, Any] = {}
                deadline = time.monotonic() + 3.0
                while time.monotonic() < deadline:
                    st_j, _, jdata = _http_json("127.0.0.1", port, "GET", f"/api/optimizer/job/{job_id}")
                    self.assertEqual(st_j, 200)
                    job = jdata["job"]
                    if job.get("status") in ("done", "error"):
                        break
                    time.sleep(0.02)

                job_ms = (time.perf_counter() - t_run) * 1000.0
                METRICS["Q3_http_optimizer_job_ms"] = round(job_ms, 2)

                self.assertEqual(job.get("status"), "done", f"Optimizer job did not complete cleanly: {job}")
                self.assertLess(job_ms, 1500.0)
                result = job["result"]
                best = result["best_cart"]

                self.assertTrue(best["constraints_ok"], f"Best cart constraints_ok=False: {best['constraint_summary_pt']}")
                self.assertLessEqual(best["total_cost_div"], budget + 1e-6)
                self.assertGreater(best["net_dps_pct"], 0.0)
                self.assertGreaterEqual(len(best["items"]), 2)
                self.assertGreaterEqual(best["after_stats"]["resistances"]["fire"], 75)
                self.assertGreaterEqual(best["after_stats"]["resistances"]["cold"], 75)
                self.assertGreaterEqual(best["after_stats"]["resistances"]["lightning"], 75)
                self.assertGreaterEqual(best["after_stats"]["resistances"]["chaos"], 0)
                self.assertGreaterEqual(best["after_stats"]["spirit"], best["before_stats"]["spirit"])

                for item in best["items"]:
                    self.assertTrue(item.get("trade_url", "").startswith("https://"))
                    self.assertTrue(item.get("whisper"))
                    bvc = item.get("buy_vs_craft")
                    self.assertIsInstance(bvc, dict)
                    self.assertIn(bvc["verdict"], ("COMPRAR", "CRAFTAR"))
                    self.assertGreater(bvc["craft_est_div"], 0)
                    self.assertTrue(bvc["reason_pt"])

                self.assertIsInstance(result["alternative_carts"], list)
                self.assertGreaterEqual(len(result["alternative_carts"]), 1)
                self.assertIsInstance(result["buy_vs_craft_tips"], list)
                self.assertGreaterEqual(len(result["buy_vs_craft_tips"]), 1)

                METRICS["Q3_best_cart_items"] = len(best["items"])
                METRICS["Q3_best_cart_cost_div"] = best["total_cost_div"]
                METRICS["Q3_best_cart_net_dps_pct"] = best["net_dps_pct"]

                # Unknown job ID -> 404
                st_nf, _, _ = _http_json("127.0.0.1", port, "GET", "/api/optimizer/job/nonexistent-job-id")
                self.assertEqual(st_nf, 404)

                # Invalid JSON -> 400
                st_bad, _, _ = _http_request("127.0.0.1", port, "POST", "/api/optimizer/run", raw_body=b"{invalid json")
                self.assertEqual(st_bad, 400)
            finally:
                _stop_server(srv, thr)

    # ------------------------------------------------------------------
    # Q4 — Pilar 2 Client.txt Watcher & Log Parser
    # ------------------------------------------------------------------
    def test_q4_client_txt_parser_and_watcher(self) -> None:
        p = client_log_watcher.parse_client_log_line

        # 1. EN zone enter (Map, Hideout, Town)
        ev_map = p("2026/12/26 21:10:01 123456 cff [INFO Client 9999] : You have entered Savannah.")
        self.assertIsNotNone(ev_map)
        self.assertEqual(ev_map["type"], "zone_enter")
        self.assertEqual(ev_map["zone_name"], "Savannah")
        self.assertEqual(ev_map["zone_type"], "MAP")

        ev_ho = p("2026/12/26 21:14:22 123456 cff [INFO Client 9999] : You have entered Dreadnought Hideout.")
        self.assertIsNotNone(ev_ho)
        self.assertEqual(ev_ho["zone_type"], "HIDEOUT")

        ev_town = p("2026/12/26 21:15:00 123456 cff [INFO Client 9999] : You have entered Ziggurat Encampment.")
        self.assertIsNotNone(ev_town)
        self.assertEqual(ev_town["zone_type"], "TOWN")

        # 2. PT-BR zone enter (Map & Hideout)
        ev_pt_map = p("2026/12/26 21:16:00 123456 cff [INFO Client 9999] : Você entrou em Sandspit.")
        self.assertIsNotNone(ev_pt_map)
        self.assertEqual(ev_pt_map["type"], "zone_enter")
        self.assertEqual(ev_pt_map["zone_name"], "Sandspit")
        self.assertEqual(ev_pt_map["zone_type"], "MAP")

        ev_pt_ho = p("2026/12/26 21:17:00 123456 cff [INFO Client 9999] : Você entrou no Refúgio do Encouraçado.")
        self.assertIsNotNone(ev_pt_ho)
        self.assertEqual(ev_pt_ho["type"], "zone_enter")
        self.assertEqual(ev_pt_ho["zone_type"], "HIDEOUT")

        # 3. Death EN & PT-BR
        ev_dead_en = p("2026/12/26 21:18:00 123456 cff [INFO Client 9999] : BladeOfNight has been slain.")
        self.assertIsNotNone(ev_dead_en)
        self.assertEqual(ev_dead_en["type"], "death")
        self.assertEqual(ev_dead_en["character"], "BladeOfNight")

        ev_dead_pt = p("2026/12/26 21:18:10 123456 cff [INFO Client 9999] : BladeOfNight foi morto.")
        self.assertIsNotNone(ev_dead_pt)
        self.assertEqual(ev_dead_pt["type"], "death")
        self.assertEqual(ev_dead_pt["character"], "BladeOfNight")

        # 4. Incoming @From Trade Whisper (EN + PT-BR)
        ev_wh = p(
            "2026/12/26 21:19:00 123456 cff [INFO Client 9999] @From <GUILD>FastFlipper: "
            "Hi, I would like to buy your Omen of Whittling listed for 45 Chaos Orb in Conquerors of Wraeclast"
        )
        self.assertIsNotNone(ev_wh)
        self.assertEqual(ev_wh["type"], "whisper")
        self.assertEqual(ev_wh["player"], "FastFlipper")
        self.assertEqual(ev_wh["item_name"], "Omen of Whittling")
        self.assertAlmostEqual(ev_wh["offer_amount"], 45.0)
        self.assertEqual(ev_wh["offer_currency"], "Chaos Orb")

        ev_wh_pt = p(
            "2026/12/26 21:19:10 123456 cff [INFO Client 9999] @De CompradorBR: "
            "Olá, eu gostaria de comprar seu Divine Orb listado por 105 Chaos Orb na liga Conquerors"
        )
        self.assertIsNotNone(ev_wh_pt)
        self.assertEqual(ev_wh_pt["type"], "whisper")
        self.assertEqual(ev_wh_pt["player"], "CompradorBR")
        self.assertEqual(ev_wh_pt["item_name"], "Divine Orb")
        self.assertAlmostEqual(ev_wh_pt["offer_amount"], 105.0)

        # 5. Chat-spoof rejection!
        self.assertIsNone(p("2026/12/26 21:20:00 123 cff [INFO Client 9999] #TrollUser: BladeOfNight has been slain."))
        self.assertIsNone(p("2026/12/26 21:20:01 123 cff [INFO Client 9999] $TradeSpam: You have entered Savannah."))
        self.assertIsNone(p("2026/12/26 21:20:02 123 cff [INFO Client 9999] @From Troll: You have entered Savannah."))
        self.assertIsNone(p("2026/12/26 21:20:03 123 cff [INFO Client 9999] @To Buyer: Hi, I would like to buy your Divine Orb listed for 1 Chaos Orb"))
        self.assertIsNone(p("2026/12/26 21:20:04 123 cff [INFO Client 9999] %PartyMate: Exile has been slain."))

        # 6. Real temp Client.txt tailing from EOF + new line detection + truncation/rotation
        with tempfile.TemporaryDirectory(prefix="poe2_v3_q4_") as td:
            log_file = Path(td) / "Client.txt"
            log_file.write_text(
                "2026/12/26 20:00:00 100 aaa [INFO Client 1] : You have entered Old Historical Map.\n"
                "2026/12/26 20:01:00 101 aaa [INFO Client 1] : OldChar has been slain.\n",
                encoding="utf-8",
            )

            received: List[dict] = []
            ev_signal = threading.Event()

            def _on_ev(ev: dict) -> None:
                received.append(ev)
                ev_signal.set()

            watcher = client_log_watcher.ClientLogWatcher(on_event=_on_ev, poll_interval=0.05)
            started, resolved = watcher.start(str(log_file))
            try:
                self.assertTrue(started)
                self.assertEqual(resolved, str(log_file))
                self.assertTrue(watcher.is_running)

                # Wait briefly to confirm pre-existing lines are NOT replayed
                time.sleep(0.18)
                self.assertEqual(len(received), 0, "Watcher must seek to EOF and NOT replay historical lines!")

                # Append 3 new live lines
                t_append = time.perf_counter()
                with open(log_file, "a", encoding="utf-8") as fh:
                    fh.write("2026/12/26 22:00:01 200 bbb [INFO Client 2] : You have entered Blooming Field.\n")
                    fh.write("2026/12/26 22:01:05 201 bbb [INFO Client 2] : BladeOfNight has been slain.\n")
                    fh.write(
                        "2026/12/26 22:02:10 202 bbb [INFO Client 2] @From TraderX: "
                        "Hi, I would like to buy your An Audience with the King listed for 3 Divine Orb in Conquerors\n"
                    )
                    fh.flush()

                deadline = time.monotonic() + 1.0
                while len(received) < 3 and time.monotonic() < deadline:
                    time.sleep(0.02)
                tail_ms = (time.perf_counter() - t_append) * 1000.0
                METRICS["Q4_watcher_tail_ms"] = round(tail_ms, 2)

                self.assertEqual(len(received), 3, f"Expected 3 tailed events, got {received}")
                self.assertEqual([e["type"] for e in received], ["zone_enter", "death", "whisper"])
                self.assertEqual(received[0]["zone_name"], "Blooming Field")

                # Truncation / log rotation (`size < offset` -> seek 0)
                t_rot = time.perf_counter()
                log_file.write_text(
                    "2026/12/26 22:05:00 300 ccc [INFO Client 3] : You have entered Dreadnought Hideout.\n",
                    encoding="utf-8",
                )
                deadline = time.monotonic() + 1.0
                while len(received) < 4 and time.monotonic() < deadline:
                    time.sleep(0.02)
                rot_ms = (time.perf_counter() - t_rot) * 1000.0
                METRICS["Q4_watcher_rotation_ms"] = round(rot_ms, 2)

                self.assertEqual(len(received), 4, "Watcher must handle log truncation/rotation cleanly!")
                self.assertEqual(received[3]["type"], "zone_enter")
                self.assertEqual(received[3]["zone_type"], "HIDEOUT")
            finally:
                watcher.stop()
                self.assertFalse(watcher.is_running)

    # ------------------------------------------------------------------
    # Q5 — Pilar 2 Clipboard Triage (Waystone + Currency) & Drop Pricing
    # ------------------------------------------------------------------
    def test_q5_clipboard_triage_and_drop_pricing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="poe2_v3_q5_") as td:
            state_path = Path(td) / "lab_state.json"
            srv, thr, port = _start_isolated_server(state_path)
            try:
                # 1. Deadly Waystone -> REROLL + exact deadly mods
                deadly_ws = (
                    "Item Class: Waystones\n"
                    "Rarity: Rare\n"
                    "Blighted Chasm\n"
                    "Waystone (Tier 15)\n"
                    "--------\n"
                    "Waystone Tier: 15\n"
                    "--------\n"
                    "Players have -12% to all Maximum Resistances\n"
                    "Monster Damage Penetrates 15% Elemental Resistances\n"
                    "Monsters gain 40% of their Physical Damage as Extra Chaos Damage\n"
                )
                st1, _, d1 = _http_json("127.0.0.1", port, "POST", "/api/copilot/clipboard", body={"text": deadly_ws})
                self.assertEqual(st1, 200)
                self.assertTrue(d1["ok"])
                self.assertEqual(d1["kind"], "waystone")
                ws_bad = d1["waystone"]
                self.assertEqual(ws_bad["verdict"], "REROLL")
                self.assertGreaterEqual(len(ws_bad["deadly_mods"]), 2)
                deadly_joined = " ".join(m["mod"].lower() for m in ws_bad["deadly_mods"])
                self.assertIn("maximum resistances", deadly_joined)
                self.assertIn("penetrates", deadly_joined)

                # 2. Safe Waystone -> RUN
                safe_ws = (
                    "Item Class: Waystones\n"
                    "Rarity: Rare\n"
                    "Gilded Grove\n"
                    "Waystone (Tier 15)\n"
                    "--------\n"
                    "Waystone Tier: 15\n"
                    "--------\n"
                    "32% increased Quantity of Items found in this Area\n"
                    "24% increased Pack Size\n"
                    "45% increased Gold found in this Area\n"
                    "Area contains 3 additional Packs of Monsters\n"
                )
                st2, _, d2 = _http_json("127.0.0.1", port, "POST", "/api/copilot/clipboard", body={"text": safe_ws})
                self.assertEqual(st2, 200)
                self.assertEqual(d2["kind"], "waystone")
                ws_ok = d2["waystone"]
                self.assertEqual(ws_ok["verdict"], "RUN")
                self.assertEqual(len(ws_ok["deadly_mods"]), 0)

                # 3. Currency clipboard ("Divine Orb" & "Omen of Whittling")
                for item_text in ("Divine Orb", "Omen of Whittling"):
                    st_c, _, dc = _http_json(
                        "127.0.0.1",
                        port,
                        "POST",
                        "/api/copilot/clipboard",
                        body={"text": item_text},
                    )
                    self.assertEqual(st_c, 200)
                    self.assertEqual(dc["kind"], "price_check")
                    pc = dc["price_check"]
                    self.assertTrue(pc["found"], f"Expected price found for {item_text}")
                    self.assertGreater(pc["divine"], 0)
                    self.assertGreater(pc["chaos"], 0)
                    self.assertIn("ready_drop_payload", pc)
                    self.assertEqual(pc["ready_drop_payload"]["item_name"].lower(), item_text.lower())
                    self.assertGreater(pc["ready_drop_payload"]["value_div"], 0)

                # 4. Break-even color transitions via POST /api/copilot/drop (crimson -> gold -> emerald)
                _http_json(
                    "127.0.0.1",
                    port,
                    "POST",
                    "/api/copilot/config",
                    body={"mechanic_id": "ritual", "target_maps": 10, "investment_div": 4.0, "target_map_seconds": 240},
                )
                _, _, dr1 = _http_json("127.0.0.1", port, "POST", "/api/copilot/drop", body={"item_name": "Divine Orb", "quantity": 1})
                self.assertEqual(dr1["state"]["session"]["break_even_status"], "crimson")  # 1/4 = 25%

                _, _, dr2 = _http_json("127.0.0.1", port, "POST", "/api/copilot/drop", body={"item_name": "Divine Orb", "quantity": 2})
                self.assertEqual(dr2["state"]["session"]["break_even_status"], "gold")  # 3/4 = 75%

                _, _, dr3 = _http_json("127.0.0.1", port, "POST", "/api/copilot/drop", body={"item_name": "Divine Orb", "quantity": 2})
                self.assertEqual(dr3["state"]["session"]["break_even_status"], "emerald")  # 5/4 = 125%
                self.assertGreater(dr3["state"]["session"]["net_div"], 0)
            finally:
                _stop_server(srv, thr)

    # ------------------------------------------------------------------
    # Q6 — Pilar 2 All 7 1-Click Simulation Triggers
    # ------------------------------------------------------------------
    def test_q6_all_seven_simulation_triggers(self) -> None:
        with tempfile.TemporaryDirectory(prefix="poe2_v3_q6_") as td:
            state_path = Path(td) / "lab_state.json"
            srv, thr, port = _start_isolated_server(state_path)
            try:
                _http_json("127.0.0.1", port, "POST", "/api/copilot/reset", body={})
                _http_json(
                    "127.0.0.1",
                    port,
                    "POST",
                    "/api/copilot/config",
                    body={"mechanic_id": "ritual", "target_maps": 20, "investment_div": 5.0, "target_map_seconds": 240},
                )

                # 1. enter_map
                st1, _, r1 = _http_json("127.0.0.1", port, "POST", "/api/copilot/simulate", body={"event_type": "enter_map"})
                self.assertEqual(st1, 200)
                self.assertEqual(r1["state"]["watcher"]["zone_type"], "MAP")
                self.assertFalse(r1["state"]["watcher"]["bot_should_pause"])
                self.assertEqual(r1["state"]["session"]["maps_run"], 1)

                # 2. enter_hideout
                st2, _, r2 = _http_json("127.0.0.1", port, "POST", "/api/copilot/simulate", body={"event_type": "enter_hideout"})
                self.assertEqual(st2, 200)
                self.assertEqual(r2["state"]["watcher"]["zone_type"], "HIDEOUT")
                self.assertTrue(r2["state"]["watcher"]["bot_should_pause"])

                # 3. drop_jackpot
                st3, _, r3 = _http_json("127.0.0.1", port, "POST", "/api/copilot/simulate", body={"event_type": "drop_jackpot"})
                self.assertEqual(st3, 200)
                s3 = r3["state"]["session"]
                self.assertEqual(len(s3["drops_log"]), 1)
                self.assertGreater(s3["gross_div"], 0.0)
                self.assertGreater(s3["break_even_pct"], 0.0)

                # 4. death_oneshot
                st4, _, r4 = _http_json("127.0.0.1", port, "POST", "/api/copilot/simulate", body={"event_type": "death_oneshot"})
                self.assertEqual(st4, 200)
                autopsies = r4["state"]["death_autopsies"]
                self.assertEqual(len(autopsies), 1)
                self.assertTrue(autopsies[0]["likely_cause_pt"])
                self.assertTrue(autopsies[0]["recommendation_pt"])
                self.assertTrue(autopsies[0]["weakest_defense"])

                # 5. whisper_scam
                st5, _, r5 = _http_json("127.0.0.1", port, "POST", "/api/copilot/simulate", body={"event_type": "whisper_scam"})
                self.assertEqual(st5, 200)
                w5 = r5["state"]["whisper_alerts"]
                self.assertGreaterEqual(len(w5), 1)
                self.assertEqual(w5[0]["verdict"], "SCAM_ALERT")
                self.assertLess(w5[0]["ratio_pct"], 50.0)

                # 6. whisper_fair
                st6, _, r6 = _http_json("127.0.0.1", port, "POST", "/api/copilot/simulate", body={"event_type": "whisper_fair"})
                self.assertEqual(st6, 200)
                w6 = r6["state"]["whisper_alerts"]
                self.assertEqual(w6[0]["verdict"], "FAIR")

                # 7. waystone_deadly
                st7, _, r7 = _http_json("127.0.0.1", port, "POST", "/api/copilot/simulate", body={"event_type": "waystone_deadly"})
                self.assertEqual(st7, 200)
                ws7 = r7["state"]["last_waystone"]
                self.assertIsNotNone(ws7)
                self.assertEqual(ws7["verdict"], "REROLL")
                self.assertGreaterEqual(len(ws7["deadly_mods"]), 1)

                # Unknown trigger -> 400
                st_bad, _, _ = _http_json("127.0.0.1", port, "POST", "/api/copilot/simulate", body={"event_type": "unknown_trigger"})
                self.assertEqual(st_bad, 400)
            finally:
                _stop_server(srv, thr)

    # ------------------------------------------------------------------
    # Q7 — True SSE Live Streaming & Atomic Persistence + Reset
    # ------------------------------------------------------------------
    def test_q7_sse_live_streaming_and_atomic_persistence(self) -> None:
        with tempfile.TemporaryDirectory(prefix="poe2_v3_q7_") as td:
            state_path = Path(td) / "lab_state.json"
            srv, thr, port = _start_isolated_server(state_path)
            try:
                # 1. Connect live SSE stream
                sse_conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3.0)
                try:
                    sse_conn.request("GET", "/api/copilot/stream", headers={"Accept": "text/event-stream"})
                    sse_resp = sse_conn.getresponse()
                    self.assertEqual(sse_resp.status, 200)
                    ctype = (sse_resp.getheader("Content-Type") or "").lower()
                    self.assertIn("text/event-stream", ctype)

                    # Read initial state frame
                    ev0 = _read_sse_event(sse_resp, timeout_sec=1.5)
                    self.assertIsNotNone(ev0, "SSE must immediately emit initial event: state frame")
                    assert ev0 is not None
                    ev0_name, ev0_data = ev0
                    self.assertEqual(ev0_name, "state")
                    init_state = json.loads(ev0_data)
                    init_drops = len(init_state["session"]["drops_log"])

                    # Trigger drop_jackpot from another thread and time live SSE push
                    post_status_holder: List[int] = []
                    t_trigger_holder: List[float] = []

                    def _trigger_drop() -> None:
                        time.sleep(0.05)
                        t_trigger_holder.append(time.perf_counter())
                        st, _, _ = _http_json(
                            "127.0.0.1",
                            port,
                            "POST",
                            "/api/copilot/simulate",
                            body={"event_type": "drop_jackpot"},
                        )
                        post_status_holder.append(st)

                    t_post = threading.Thread(target=_trigger_drop, daemon=True)
                    t_post.start()

                    pushed_state: Optional[dict] = None
                    deadline = time.monotonic() + 1.5
                    while time.monotonic() < deadline:
                        ev_next = _read_sse_event(sse_resp, timeout_sec=1.0)
                        if ev_next is None:
                            break
                        name, payload = ev_next
                        if name == "state":
                            cand = json.loads(payload)
                            if len(cand["session"]["drops_log"]) > init_drops:
                                pushed_state = cand
                                break
                    t_received = time.perf_counter()
                    t_post.join(timeout=2.0)

                    self.assertEqual(post_status_holder, [200])
                    self.assertIsNotNone(pushed_state, "SSE stream did not push updated drop_jackpot state!")
                    assert pushed_state is not None
                    sse_latency_ms = (t_received - t_trigger_holder[0]) * 1000.0
                    METRICS["Q7_sse_push_latency_ms"] = round(sse_latency_ms, 2)
                    self.assertLess(sse_latency_ms, 1000.0, f"SSE push took {sse_latency_ms:.1f}ms (budget < 1000ms)")
                    self.assertEqual(len(pushed_state["session"]["drops_log"]), init_drops + 1)
                    self.assertGreater(pushed_state["session"]["gross_div"], 0.0)
                finally:
                    sse_conn.close()

                # 2. Configure + simulate map + verify atomic lab_state.json written on disk
                _http_json(
                    "127.0.0.1",
                    port,
                    "POST",
                    "/api/copilot/config",
                    body={"mechanic_id": "breach", "target_maps": 15, "investment_div": 7.5, "target_map_seconds": 180},
                )
                _http_json("127.0.0.1", port, "POST", "/api/copilot/simulate", body={"event_type": "enter_map"})
                _, _, before_reload = _http_json("127.0.0.1", port, "GET", "/api/copilot/state")

                self.assertTrue(state_path.is_file(), "lab_state.json must be persisted atomically on mutations")
                raw_disk = json.loads(state_path.read_text(encoding="utf-8"))
                self.assertIsInstance(raw_disk, dict)
            finally:
                _stop_server(srv, thr)

            # 3. Reload into a BRAND NEW CopilotEngine + server using the SAME lab_state.json
            srv2, thr2, port2 = _start_isolated_server(state_path, copilot=copilot_engine.CopilotEngine())
            try:
                st_r, _, after_reload = _http_json("127.0.0.1", port2, "GET", "/api/copilot/state")
                self.assertEqual(st_r, 200)
                s_before = before_reload["state"]["session"]
                s_after = after_reload["state"]["session"]

                # Session config MUST persist
                self.assertEqual(s_after["mechanic_id"], "breach")
                self.assertEqual(s_after["target_maps"], 15)
                self.assertAlmostEqual(s_after["investment_div"], 7.5, places=2)
                self.assertEqual(s_after["target_map_seconds"], 180)

                # Session progress (drops_log, gross_div, maps_run) MUST ALSO persist across reload!
                self.assertEqual(
                    len(s_after["drops_log"]),
                    len(s_before["drops_log"]),
                    f"DEFECT: lab_state.json reload lost drops_log! before={len(s_before['drops_log'])}, after={len(s_after['drops_log'])}",
                )
                self.assertAlmostEqual(
                    s_after["gross_div"],
                    s_before["gross_div"],
                    places=2,
                    msg=f"DEFECT: lab_state.json reload lost gross_div! before={s_before['gross_div']}, after={s_after['gross_div']}",
                )
                self.assertEqual(
                    s_after["maps_run"],
                    s_before["maps_run"],
                    f"DEFECT: lab_state.json reload lost maps_run! before={s_before['maps_run']}, after={s_after['maps_run']}",
                )

                # 4. POST /api/copilot/reset clears session cleanly
                st_rst, _, rst_data = _http_json("127.0.0.1", port2, "POST", "/api/copilot/reset", body={})
                self.assertEqual(st_rst, 200)
                s_rst = rst_data["state"]["session"]
                self.assertEqual(s_rst["maps_run"], 0)
                self.assertEqual(s_rst["gross_div"], 0.0)
                self.assertEqual(s_rst["drops_log"], [])
                self.assertEqual(rst_data["state"]["death_autopsies"], [])
                self.assertEqual(rst_data["state"]["whisper_alerts"], [])
                self.assertIsNone(rst_data["state"]["last_waystone"])
            finally:
                _stop_server(srv2, thr2)

    # ------------------------------------------------------------------
    # Q8 — Frontend Integrity, Contract Alignment, Launcher Smoke & Isolation
    # ------------------------------------------------------------------
    def test_q8_frontend_integrity_contract_launcher_and_isolation(self) -> None:
        web_dir = LAB_DIR / "web"

        # 1. Static serving, Content-Types, Cache-Control, and Path Traversal block
        with tempfile.TemporaryDirectory(prefix="poe2_v3_q8_") as td:
            state_path = Path(td) / "lab_state.json"
            srv, thr, port = _start_isolated_server(state_path)
            try:
                expected_assets = [
                    ("/", "text/html"),
                    ("/?popout=copilot", "text/html"),
                    ("/styles.css", "text/css"),
                    ("/app.js", "application/javascript"),
                    ("/optimizer_view.js", "application/javascript"),
                    ("/copilot_view.js", "application/javascript"),
                ]
                for route, expected_ct in expected_assets:
                    st, hdrs, body = _http_request("127.0.0.1", port, "GET", route)
                    self.assertEqual(st, 200, f"Static asset {route} returned HTTP {st}")
                    self.assertIn(expected_ct, hdrs.get("content-type", "").lower(), f"Bad Content-Type for {route}")
                    self.assertIn("no-store", hdrs.get("cache-control", "").lower(), f"Missing Cache-Control for {route}")
                    self.assertGreater(len(body), 100, f"Empty body for {route}")

                # Path traversal must be blocked (403 or 404)
                for evil_path in ("/../server.py", "/%2e%2e/server.py", "/..%2fserver.py", "/..\\server.py"):
                    st_e, _, _ = _http_request("127.0.0.1", port, "GET", evil_path)
                    self.assertIn(st_e, (403, 404), f"Path traversal {evil_path} was NOT blocked (got HTTP {st_e})")
            finally:
                _stop_server(srv, thr)

        # 2. Node syntax check (`node --check`) on all 3 JS modules
        for js_name in ("app.js", "optimizer_view.js", "copilot_view.js"):
            js_path = web_dir / js_name
            proc = subprocess.run(
                ["node", "--check", str(js_path)],
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(proc.returncode, 0, f"node --check failed on {js_name}: {proc.stderr}")

        # 3. CSS scrollability audit (zero `overflow: hidden` / `100vh` traps) & Zero CDN audit
        css_text = (web_dir / "styles.css").read_text(encoding="utf-8")
        self.assertIsNone(
            re.search(r"overflow\s*:\s*hidden", css_text, re.IGNORECASE),
            "styles.css must have ZERO `overflow: hidden` traps!",
        )
        self.assertIsNone(
            re.search(r"\b100vh\b", css_text, re.IGNORECASE),
            "styles.css must have ZERO `100vh` viewport lock traps!",
        )

        cdn_pattern = re.compile(
            r"(?:cdn\.|cdnjs\.|unpkg\.com|jsdelivr\.net|fonts\.googleapis\.com|fonts\.gstatic\.com|"
            r"<script[^>]+src=[\"']https?://|<link[^>]+href=[\"']https?://)",
            re.IGNORECASE,
        )
        for asset_file in web_dir.iterdir():
            if asset_file.is_file():
                txt = asset_file.read_text(encoding="utf-8")
                self.assertIsNone(
                    cdn_pattern.search(txt),
                    f"External CDN reference found in {asset_file.name}",
                )

        # 4. Frontend -> Backend API contract alignment
        server_src = (LAB_DIR / "server.py").read_text(encoding="utf-8")
        js_api_paths: set[str] = set()
        for js_name in ("app.js", "optimizer_view.js", "copilot_view.js"):
            js_src = (web_dir / js_name).read_text(encoding="utf-8")
            for m in re.finditer(r"['\"`](/api/[a-z0-9_/\-]+)", js_src):
                js_api_paths.add(m.group(1))
        self.assertGreaterEqual(len(js_api_paths), 10)
        for api_path in sorted(js_api_paths):
            self.assertIn(
                api_path,
                server_src,
                f"Frontend calls {api_path} which is missing from server.py!",
            )
        METRICS["Q8_js_api_endpoints_verified"] = len(js_api_paths)

        # 5. Smoke test `run_v3_lab.py --no-browser --port 0`
        t_smoke = time.perf_counter()
        proc = subprocess.Popen(
            [sys.executable, str(LAB_DIR / "run_v3_lab.py"), "--no-browser", "--port", "0"],
            cwd=str(REPO_ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            ready_url: Optional[str] = None
            deadline = time.monotonic() + 5.0
            assert proc.stdout is not None
            while time.monotonic() < deadline:
                line = proc.stdout.readline()
                if not line:
                    if proc.poll() is not None:
                        break
                    time.sleep(0.02)
                    continue
                m = re.search(r"http://127\.0\.0\.1:(\d+)/", line)
                if m:
                    ready_url = m.group(0)
                    smoke_port = int(m.group(1))
                    break

            self.assertIsNotNone(ready_url, f"run_v3_lab.py did not print ready URL (rc={proc.poll()})")
            st_s, _, h_s = _http_json("127.0.0.1", smoke_port, "GET", "/api/health")
            smoke_ms = (time.perf_counter() - t_smoke) * 1000.0
            METRICS["Q8_launcher_smoke_ms"] = round(smoke_ms, 2)
            self.assertEqual(st_s, 200)
            self.assertEqual(h_s["service"], "poe2-v3-lab")
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2.0)

        # 6. v3.0 Integration Asset Hygiene Check: required web assets + bridge exist cleanly,
        #    and zero runtime state (`lab_state.json`) or `__pycache__` leaks inside `web/`.
        web_dir = LAB_DIR / "web"
        self.assertTrue(web_dir.is_dir(), f"Missing web assets directory: {web_dir}")

        required_web_assets = (
            "index.html",
            "app.js",
            "optimizer_view.js",
            "copilot_view.js",
            "styles.css",
        )
        for asset_name in required_web_assets:
            asset_path = web_dir / asset_name
            self.assertTrue(asset_path.is_file(), f"Missing v3.0 web asset: {asset_path}")
            self.assertGreater(asset_path.stat().st_size, 0, f"Empty v3.0 web asset: {asset_path}")

        self.assertTrue(
            (LAB_DIR / "__init__.py").is_file(),
            f"Missing package marker: {LAB_DIR / '__init__.py'}",
        )
        bridge_path = REPO_ROOT / "execution" / "v3_lab_bridge.py"
        self.assertTrue(bridge_path.is_file(), f"Missing v3.0 bridge: {bridge_path}")

        leaked_web_files: List[str] = []
        for child in web_dir.rglob("*"):
            rel_str = str(child.relative_to(web_dir)).replace("\\", "/")
            if (
                "__pycache__" in child.parts
                or child.suffix == ".pyc"
                or child.name == "lab_state.json"
                or child.name.startswith("lab_state.json.tmp")
            ):
                leaked_web_files.append(rel_str)
        self.assertEqual(
            leaked_web_files,
            [],
            f"ASSET HYGIENE VIOLATION: runtime/cache files leaked into poe2_v3_lab/web/: {leaked_web_files}",
        )


def _run_suite() -> int:
    t_total = time.perf_counter()
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromTestCase(TestV3LabQualityGates)
    runner = unittest.TextTestRunner(verbosity=2)
    res = runner.run(suite)
    total_ms = (time.perf_counter() - t_total) * 1000.0
    print("\n" + "=" * 72)
    print(f"PoE2 Nexus Lab QA Metrics (Total suite: {total_ms:.1f}ms)")
    print("=" * 72)
    for k, v in sorted(METRICS.items()):
        print(f"  {k}: {v}")
    print("=" * 72)
    return 0 if res.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(_run_suite())
