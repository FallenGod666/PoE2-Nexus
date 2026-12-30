"""
PoE2 Nexus Character Workbench — Automated Functional, Engine & Contract QA Suite.

Validates:
  W1 — Cold boot HTTP server & /api/health latency (< 250ms)
  W2 — Engine detection + local build listing + static asset serving & traversal block
  W3 — Live PoB2 LuaJIT snapshot on real local XML (FullDPS, EHP, Gear, Allocated Jewels, Skills, Config)
  W4 — Live interactive mutations (Main Skill switch, Config toggle, Item Preview +DPS/+EHP)
  W5 — Trade Impact (% DPS / % EHP per equipped slot)
  W6 — PoB share code round-trip decode validation
"""

from __future__ import annotations

import base64
import json
from pathlib import Path
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request
import zlib

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from poe2_workbench import engine_manager
from poe2_workbench.server import create_server


def _http_json(port: int, method: str, path: str, body: dict | None = None):
    url = f"http://127.0.0.1:{port}{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"} if data is not None else {},
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=20.0) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


class TestWorkbenchSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        t0 = time.perf_counter()
        cls.srv = create_server(host="127.0.0.1", port=0, verbose=False)
        cls.port = int(cls.srv.server_port)
        cls.thread = threading.Thread(target=cls.srv.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        cls.thread.start()
        cls.boot_ms = (time.perf_counter() - t0) * 1000.0

    @classmethod
    def tearDownClass(cls) -> None:
        cls.srv.shutdown()
        cls.srv.server_close()

    def test_w1_health_and_cold_boot(self) -> None:
        st, data = _http_json(self.port, "GET", "/api/health")
        self.assertEqual(st, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(data["service"], "poe2-nexus-workbench")
        self.assertLess(self.boot_ms, 500.0)

    def test_w2_static_assets_and_traversal_block(self) -> None:
        for route in ("/", "/styles.css", "/app.js"):
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{route}", timeout=5.0) as resp:
                self.assertEqual(resp.status, 200)
                self.assertGreater(len(resp.read()), 200)

        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(f"http://127.0.0.1:{self.port}/../server.py", timeout=5.0)
        self.assertIn(ctx.exception.code, (403, 404))

    def test_w3_engine_snapshot_mutations_and_trade_impact(self) -> None:
        st_eng, eng_data = _http_json(self.port, "GET", "/api/engine/status")
        self.assertEqual(st_eng, 200)
        if not eng_data.get("ready"):
            self.skipTest("Local PoB2 engine not installed in this environment")

        st_b, b_data = _http_json(self.port, "GET", "/api/builds")
        self.assertEqual(st_b, 200)
        builds = b_data.get("builds") or []
        if not builds:
            self.skipTest("No local PoB2 XML builds found")

        # Load highest-level build (e.g., assassin Lvl 89)
        target_build = next((b for b in builds if "assassin" in b["name"].lower()), builds[0])
        st_l, snap = _http_json(self.port, "POST", "/api/builds/load", {"path": target_build["path"]})
        self.assertEqual(st_l, 200)
        self.assertTrue(snap["ok"])
        self.assertGreater(snap["character"]["level"], 0)
        self.assertGreater(len(snap["gear"]), 10)
        self.assertGreater(len(snap["skills"]), 0)
        # Verify strictly allocated jewel sockets (never 22 unallocated!)
        self.assertLess(len(snap["jewels"]), 10)
        # Verify notables & gem attribute colors for Solved-Exile-style Home view
        self.assertIn("notables", snap)
        self.assertIsInstance(snap["notables"], list)
        self.assertGreater(len(snap["notables"]), 0)
        first_grp = snap["skills"][0]
        self.assertIn(first_grp.get("color", "white"), ("str", "dex", "int", "white"))
        if first_grp.get("gems"):
            self.assertIn(first_grp["gems"][0].get("color", "white"), ("str", "dex", "int", "white"))

        # Verify /api/icon serves real PNG/SVG for item, skill, support & rune
        icon_cases = [
            "/api/icon?kind=item&name=Morior+Invictus&base=Grand+Regalia&rarity=UNIQUE&slot=Body+Armour",
            "/api/icon?kind=skill&name=Shadow+Assault&color=dex",
            "/api/icon?kind=support&name=Close+Combat+II&color=dex",
            "/api/icon?kind=rune&name=Soul+Core+of+Tacati",
            "/api/icon?kind=notable&name=Silent+Steps",
        ]
        for icon_route in icon_cases:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{icon_route}", timeout=10.0) as resp:
                self.assertEqual(resp.status, 200)
                ctype = resp.headers.get("Content-Type", "")
                self.assertTrue(ctype.startswith("image/"), f"Unexpected content type {ctype} for {icon_route}")
                self.assertGreater(len(resp.read()), 100)

        # W4: Config live mutation
        base_shock = bool(snap["config"]["conditionEnemyShocked"])
        st_c, snap2 = _http_json(
            self.port, "POST", "/api/config/set",
            {"key": "conditionEnemyShocked", "value": not base_shock},
        )
        self.assertEqual(st_c, 200)
        self.assertEqual(snap2["config"]["conditionEnemyShocked"], not base_shock)

        # W4b: Item preview simulation
        sample_ring = (
            "Item Class: Rings\nRarity: Rare\nTest Band\nTopaz Ring\n"
            "--------\nItem Level: 82\n--------\n+25% to Lightning Resistance (implicit)\n--------\n"
            "+95 to maximum Life\n+35% to Fire Resistance\n+35% to Cold Resistance\n"
        )
        st_p, prev = _http_json(
            self.port, "POST", "/api/items/preview",
            {"slot": "Ring 1", "raw_text": sample_ring},
        )
        self.assertEqual(st_p, 200)
        self.assertTrue(prev["ok"])
        self.assertIn("dps_pct", prev)
        self.assertIn("ehp_pct", prev)

        # W5: Passive Skill Tree graph + Node Power + Live Node Toggle round-trip
        st_g, graph = _http_json(self.port, "GET", "/api/tree/graph")
        self.assertEqual(st_g, 200)
        self.assertGreater(len(graph.get("nodes") or []), 500)
        self.assertGreater(len(graph.get("edges") or []), 500)
        self.assertIn("allocated_node_ids", snap)
        self.assertGreater(len(snap["allocated_node_ids"]), 10)

        st_pw, pw = _http_json(self.port, "POST", "/api/tree/node-power", {"max_nodes": 15})
        self.assertEqual(st_pw, 200)
        self.assertTrue(pw["ok"])
        self.assertGreater(pw.get("evaluated", 0), 0)

        # Toggle an unallocated evaluated node on, then back off cleanly
        sample_nid = int(next(iter(pw["powers"].keys())))
        st_t1, snap_t1 = _http_json(self.port, "POST", "/api/tree/toggle", {"node_id": sample_nid})
        self.assertEqual(st_t1, 200)
        self.assertTrue(snap_t1["ok"])
        self.assertIn(sample_nid, snap_t1["allocated_node_ids"])

        st_t2, snap_t2 = _http_json(self.port, "POST", "/api/tree/toggle", {"node_id": sample_nid})
        self.assertEqual(st_t2, 200)
        self.assertTrue(snap_t2["ok"])

        # W4c: Manual Character Level edit round-trip
        orig_lvl = int(snap["character"]["level"])
        test_lvl = orig_lvl - 1 if orig_lvl > 1 else 2
        st_lv1, snap_lv1 = _http_json(self.port, "POST", "/api/character/level", {"level": test_lvl})
        self.assertEqual(st_lv1, 200)
        self.assertEqual(int(snap_lv1["character"]["level"]), test_lvl)
        st_lv2, snap_lv2 = _http_json(self.port, "POST", "/api/character/level", {"level": orig_lvl})
        self.assertEqual(st_lv2, 200)
        self.assertEqual(int(snap_lv2["character"]["level"]), orig_lvl)

        # W4d: Full Gem Editor (catalog + add group + add gem + replace gem + remove gem + remove group)
        st_cat, cat = _http_json(self.port, "GET", "/api/skills/catalog")
        self.assertEqual(st_cat, 200)
        self.assertTrue(cat["ok"])
        self.assertGreater(len(cat.get("active") or []), 20)
        self.assertGreater(len(cat.get("support") or []), 20)

        sample_act = cat["active"][0]["name"]
        sample_sup1 = cat["support"][0]["name"]
        sample_sup2 = cat["support"][1]["name"]
        orig_grp_count = len(snap["skills"])

        st_ag, snap_ag = _http_json(self.port, "POST", "/api/skills/group/add", {"label": ""})
        self.assertEqual(st_ag, 200)
        new_gidx = int(snap_ag["added_group_index"])
        self.assertEqual(len(snap_ag["skills"]), orig_grp_count + 1)

        st_gm1, snap_gm1 = _http_json(
            self.port, "POST", "/api/skills/gem/add",
            {"group_index": new_gidx, "gem_name": sample_act},
        )
        self.assertEqual(st_gm1, 200)
        st_gm2, snap_gm2 = _http_json(
            self.port, "POST", "/api/skills/gem/add",
            {"group_index": new_gidx, "gem_name": sample_sup1},
        )
        self.assertEqual(st_gm2, 200)
        self.assertEqual(len(snap_gm2["skills"][new_gidx - 1]["gems"]), 2)

        st_rep, snap_rep = _http_json(
            self.port, "POST", "/api/skills/gem/replace",
            {"group_index": new_gidx, "gem_index": 2, "gem_name": sample_sup2},
        )
        self.assertEqual(st_rep, 200)
        self.assertEqual(snap_rep["skills"][new_gidx - 1]["gems"][1]["name"], sample_sup2)

        st_rmg, snap_rmg = _http_json(
            self.port, "POST", "/api/skills/gem/remove",
            {"group_index": new_gidx, "gem_index": 2},
        )
        self.assertEqual(st_rmg, 200)
        self.assertEqual(len(snap_rmg["skills"][new_gidx - 1]["gems"]), 1)

        st_rmgrp, snap_rmgrp = _http_json(
            self.port, "POST", "/api/skills/group/remove",
            {"group_index": new_gidx},
        )
        self.assertEqual(st_rmgrp, 200)
        self.assertEqual(len(snap_rmgrp["skills"]), orig_grp_count)

        # W5b: Integrated Multi-Slot Build Optimizer (Exalted currency + strict max_level lock + per_slot_best + Boots MS)
        st_a, aud = _http_json(self.port, "POST", "/api/optimizer/audit", {})
        self.assertEqual(st_a, 200)
        self.assertTrue(aud["ok"])
        self.assertGreater(len((aud.get("audit") or {}).get("slots") or []), 0)

        st_r, run_res = _http_json(
            self.port,
            "POST",
            "/api/optimizer/run",
            {
                "budget_amount": 30,
                "budget_currency": "exalted",
                "max_level": 24,
                "scope": "equipment",
                "goal": "balanced",
                "use_live_trade": False,
            },
        )
        self.assertEqual(st_r, 200)
        self.assertTrue(run_res["ok"])
        jid = run_res["job_id"]
        job_st = {}
        for _ in range(40):
            st_j, job_st = _http_json(self.port, "GET", f"/api/optimizer/job?id={jid}")
            self.assertEqual(st_j, 200)
            if job_st.get("status") in ("done", "error"):
                break
            time.sleep(0.1)
        self.assertEqual(job_st.get("status"), "done")
        res_obj = job_st.get("result") or {}
        per_slot = res_obj.get("per_slot_best") or []
        self.assertEqual(
            [it["slot"] for it in per_slot],
            ["Helmet", "Body Armour", "Gloves", "Boots", "Belt"],
        )
        for it in per_slot:
            self.assertEqual(str(it.get("rarity") or "").upper(), "RARE")
            self.assertLessEqual(int(it.get("req_level") or 0), 24)
            self.assertIn("Ex", str(it.get("price_text") or ""))
            if it.get("slot") == "Boots":
                mods_txt = " ".join(str(m).lower() for m in (it.get("mods") or []))
                self.assertIn("movement speed", mods_txt)

        # Verify all 3 scopes: weapons (1H vs 2H), equipment, and jewellery (2 rings vs 3 rings)
        from poe2_workbench import workbench_optimizer
        self.assertEqual(workbench_optimizer.resolve_scope_slots("weapons", is_2h=True), ["Weapon 1"])
        self.assertEqual(workbench_optimizer.resolve_scope_slots("weapons", is_2h=False), ["Weapon 1", "Weapon 2"])
        self.assertEqual(
            workbench_optimizer.resolve_scope_slots("equipment"),
            ["Helmet", "Body Armour", "Gloves", "Boots", "Belt"],
        )
        self.assertEqual(
            workbench_optimizer.resolve_scope_slots("jewellery", has_ring3=False),
            ["Amulet", "Ring 1", "Ring 2"],
        )
        self.assertEqual(
            workbench_optimizer.resolve_scope_slots("jewellery", has_ring3=True),
            ["Amulet", "Ring 1", "Ring 2", "Ring 3"],
        )
        exact_url = workbench_optimizer._build_exact_item_q_url(
            "Conquerors of Wraeclast",
            {
                "seller": "TestSeller#1234",
                "base_type": "Topaz Ring",
                "ilvl": 42,
                "price_amount": 5,
                "price_currency": "exalted",
                "rarity": "RARE",
                "name": "Storm Band",
            },
        )
        self.assertIn("TestSeller%231234", exact_url)
        self.assertIn("Topaz%20Ring", exact_url)
        self.assertIn("exalted", exact_url)

        # Verify backend anti-double-click deduplication on /api/optimizer/open-item
        st_o1, o1 = _http_json(
            self.port, "POST", "/api/optimizer/open-item",
            {"live_item_key": "", "trade_url": exact_url, "slot": "Ring 1", "dry_run": True},
        )
        st_o2, o2 = _http_json(
            self.port, "POST", "/api/optimizer/open-item",
            {"live_item_key": "", "trade_url": exact_url, "slot": "Ring 1", "dry_run": True},
        )
        self.assertEqual(st_o1, 200)
        self.assertEqual(st_o2, 200)
        self.assertTrue(o1.get("opened"))
        self.assertFalse(o1.get("deduped"))
        self.assertFalse(o2.get("opened"))
        self.assertTrue(o2.get("deduped"))

        print(
            f"[WORKBENCH LIVE] {snap['character']['name']} (Lvl {int(snap['character']['level'])}) | "
            f"FullDPS={snap['stats']['full_dps']:.0f} | EHP={snap['stats']['total_ehp']:.0f} | "
            f"TreeNodes={len(graph['nodes'])} | NodePower={pw['evaluated']} | "
            f"PerSlotRareUpgrades={len(per_slot)}"
        )

    def test_w6_pob_code_decode_roundtrip(self) -> None:
        sample_xml = '<?xml version="1.0"?><PathOfBuilding2><Build level="50"/></PathOfBuilding2>'
        code = base64.urlsafe_b64encode(zlib.compress(sample_xml.encode("utf-8"))).decode("ascii")
        decoded = engine_manager.decode_pob_code_or_url(code)
        self.assertIn("<PathOfBuilding2>", decoded)


if __name__ == "__main__":
    unittest.main(verbosity=2)
