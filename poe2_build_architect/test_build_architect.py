"""
PoE 2 Build Architect — Full 8-Gate QA Certification Suite (G1–G8).

Verifies:
  G1: Cold boot & /api/health latency (< 500ms) + service metadata
  G2: Official PoB2 tree.json projection integrity & gzip payload (< 400KB)
  G3: 100% mathematical graph connectivity across ALL curated builds x 6 milestones (Lvl 15..100)
  G4: /api/classes, /api/builds filtering, /api/build/<id> schema completeness + 404
  G5: PoB2 XML export -> re-import -> compare diff round-trip + local PoB2 discovery
  G6: Atomic architect_state.json persistence across server restarts
  G7: Frontend static routes, path-traversal block, node --check, CSS scrollability, JS<->API alignment
  G8: Standalone launcher smoke test (run_architect.py --no-browser --port 0)
"""

from __future__ import annotations

import gzip
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

ARCHITECT_DIR = Path(__file__).resolve().parent
REPO_ROOT = ARCHITECT_DIR.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from poe2_build_architect.server import create_server
from poe2_build_architect.tree_loader import get_tree_loader

METRICS: dict[str, object] = {}


def _http_req(
    port: int,
    path: str,
    method: str = "GET",
    body: dict | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 10.0,
) -> tuple[int, dict[str, str], bytes]:
    url = f"http://127.0.0.1:{port}{path}"
    req_headers = dict(headers or {})
    data_bytes = None
    if body is not None:
        data_bytes = json.dumps(body).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data_bytes, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, {k.lower(): v for k, v in exc.headers.items()}, exc.read()


class TestBuildArchitectQualityGates(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmpdir = tempfile.TemporaryDirectory(prefix="poe2_arch_qa_")
        cls._state_path = Path(cls._tmpdir.name) / "architect_state.json"

        t0 = time.perf_counter()
        cls.srv = create_server(
            host="127.0.0.1",
            port=0,
            state_path=cls._state_path,
            auto_refresh=False,
        )
        cls.port = cls.srv.server_address[1]
        cls._thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls._thread.start()

        status, _, raw = _http_req(cls.port, "/api/health")
        cls._cold_boot_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        cls._first_health = (status, json.loads(raw.decode("utf-8")))
        METRICS["G1_cold_boot_health_ms"] = cls._cold_boot_ms

    @classmethod
    def tearDownClass(cls) -> None:
        try:
            cls.srv.shutdown()
            cls.srv.server_close()
        finally:
            cls._tmpdir.cleanup()

    # ------------------------------------------------------------------
    # G1: Cold Boot & Health Latency
    # ------------------------------------------------------------------
    def test_g1_cold_boot_and_health_latency(self) -> None:
        status, payload = self._first_health
        self.assertEqual(status, 200)
        self.assertTrue(payload.get("ok"))
        self.assertEqual(payload.get("service"), "poe2-build-architect")
        self.assertLess(self._cold_boot_ms, 500.0, f"Cold boot too slow: {self._cold_boot_ms}ms")
        self.assertGreaterEqual(int(payload.get("build_count", 0)), 15)
        self.assertGreaterEqual(int(payload.get("node_count", 0)), 250)

        t0 = time.perf_counter()
        st2, _, _ = _http_req(self.port, "/api/health")
        warm_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        METRICS["G1_warm_health_ms"] = warm_ms
        METRICS["G1_node_count"] = payload.get("node_count")
        METRICS["G1_build_count"] = payload.get("build_count")
        self.assertEqual(st2, 200)
        self.assertLess(warm_ms, 30.0)

    # ------------------------------------------------------------------
    # G2: Official Passive Tree Graph & Gzip Payload
    # ------------------------------------------------------------------
    def test_g2_tree_graph_integrity_and_gzip(self) -> None:
        t0 = time.perf_counter()
        status, hdrs, raw = _http_req(
            self.port,
            "/api/tree/graph?class=Druid",
            headers={"Accept-Encoding": "gzip"},
        )
        ms = round((time.perf_counter() - t0) * 1000.0, 2)
        self.assertEqual(status, 200)
        self.assertEqual(hdrs.get("content-encoding"), "gzip")
        gz_kb = round(len(raw) / 1024.0, 1)
        METRICS["G2_tree_gzip_kb"] = gz_kb
        METRICS["G2_tree_fetch_ms"] = ms
        self.assertLess(gz_kb, 400.0, f"Gzipped tree too big: {gz_kb} KB")

        graph = json.loads(gzip.decompress(raw).decode("utf-8"))
        nodes = graph.get("nodes", [])
        edges = graph.get("edges", [])
        self.assertGreaterEqual(len(nodes), 4500 if graph.get("source") == "pob2_local" else 250)
        self.assertGreaterEqual(len(edges), 5000 if graph.get("source") == "pob2_local" else 250)

        by_id = {}
        for row in nodes:
            nid, x, y, name, ntype, asc, stats = row
            self.assertTrue(math.isfinite(x) and math.isfinite(y), f"Non-finite coords on node {nid}")
            by_id[int(nid)] = row

        # Verify exact Druid / Shaman / Oracle starts & switchable node 18465
        self.assertEqual(int(graph["class_starts"]["Druid"]), 61525)
        self.assertEqual(int(graph["asc_starts"]["Shaman"]), 35535)
        self.assertEqual(int(graph["asc_starts"]["Oracle"]), 42761)
        if 18465 in by_id:
            self.assertEqual(by_id[18465][3], "Primal Spirit")

    # ------------------------------------------------------------------
    # G3: 100% Mathematical Graph Connectivity Across ALL Curated Builds
    # ------------------------------------------------------------------
    def test_g3_all_builds_100pct_mathematically_connected(self) -> None:
        st, _, raw = _http_req(self.port, "/api/builds")
        self.assertEqual(st, 200)
        builds = json.loads(raw.decode("utf-8"))["builds"]
        self.assertGreaterEqual(len(builds), 15)

        loader = get_tree_loader()
        checked_milestones = 0
        for card in builds:
            bid = card["id"]
            st_d, _, raw_d = _http_req(self.port, f"/api/build/{bid}")
            self.assertEqual(st_d, 200, f"Failed fetching build {bid}")
            b = json.loads(raw_d.decode("utf-8"))["build"]

            prev_main: set[int] = set()
            prev_asc: set[int] = set()
            for lvl in (15, 30, 50, 70, 85, 100):
                ms = b["milestones"][str(lvl)]
                main_ids = [int(x) for x in ms["node_ids"]]
                asc_ids = [int(x) for x in ms["ascendancy_node_ids"]]
                is_ok = loader.verify_connected(
                    b["class_name"],
                    main_ids,
                    b["ascendancy"],
                    asc_ids,
                )
                self.assertTrue(
                    is_ok,
                    f"Disconnected graph in {bid} @ Lvl {lvl}",
                )
                self.assertTrue(
                    prev_main.issubset(set(main_ids)),
                    f"Non-monotonic main tree in {bid} @ Lvl {lvl}",
                )
                self.assertTrue(
                    prev_asc.issubset(set(asc_ids)),
                    f"Non-monotonic asc tree in {bid} @ Lvl {lvl}",
                )
                prev_main = set(main_ids)
                prev_asc = set(asc_ids)
                checked_milestones += 1

            # Verify full 8 ascendancy points at Lvl 100
            self.assertEqual(
                b["milestones"]["100"]["asc_point_count"],
                8,
                f"Expected 8 asc points at Lvl 100 in {bid}",
            )

        METRICS["G3_builds_connected_verified"] = len(builds)
        METRICS["G3_milestones_verified"] = checked_milestones

    # ------------------------------------------------------------------
    # G4: Classes, Filtering, Druid Flagships & Schema Completeness
    # ------------------------------------------------------------------
    def test_g4_classes_filtering_and_schema_completeness(self) -> None:
        st, _, raw = _http_req(self.port, "/api/classes")
        self.assertEqual(st, 200)
        cls_data = json.loads(raw.decode("utf-8"))
        self.assertGreaterEqual(len(cls_data["classes"]), 10)
        self.assertIn("live_pulse", cls_data)

        # Druid filter -> 5 curated builds (Shaman + Oracle)
        st_dr, _, raw_dr = _http_req(self.port, "/api/builds?class=Druid")
        self.assertEqual(st_dr, 200)
        druid_builds = json.loads(raw_dr.decode("utf-8"))["builds"]
        self.assertGreaterEqual(len(druid_builds), 5)
        druid_ids = {b["id"] for b in druid_builds}
        self.assertIn("druid_shaman_wyvern", druid_ids)
        self.assertIn("druid_oracle_wyvern_crit", druid_ids)

        # Ascendancy filter
        st_sh, _, raw_sh = _http_req(self.port, "/api/builds?class=Druid&ascendancy=Shaman")
        self.assertEqual(st_sh, 200)
        sh_builds = json.loads(raw_sh.decode("utf-8"))["builds"]
        self.assertTrue(all(b["ascendancy"] == "Shaman" for b in sh_builds))

        # Off-meta filter
        st_om, _, raw_om = _http_req(self.port, "/api/builds?meta=Off-Meta")
        self.assertEqual(st_om, 200)
        om_builds = json.loads(raw_om.decode("utf-8"))["builds"]
        self.assertGreaterEqual(len(om_builds), 2)

        # Deep schema check on flagship Druid Shaman Wyvern
        st_wy, _, raw_wy = _http_req(self.port, "/api/build/druid_shaman_wyvern")
        self.assertEqual(st_wy, 200)
        wy = json.loads(raw_wy.decode("utf-8"))["build"]
        for key in (
            "title", "tier", "meta_tag", "difficulty_t15", "difficulty_pinnacle",
            "estimated_cost_div", "summary_pt", "pros", "cons", "milestones",
            "skill_gems", "synergy_deep_dive", "gear_items", "ascendancy_order",
        ):
            self.assertTrue(wy.get(key), f"Missing or empty key {key} on druid_shaman_wyvern")
        self.assertTrue(any("Flame Breath" in g["active_gem"] for g in wy["skill_gems"]))
        self.assertTrue(any("https://www.pathofexile.com/trade2/" in it.get("trade_url", "") for it in wy["gear_items"]))

        # Unknown build -> 404
        st_404, _, _ = _http_req(self.port, "/api/build/does_not_exist_xyz")
        self.assertEqual(st_404, 404)

    # ------------------------------------------------------------------
    # G5: PoB2 XML Export -> Import -> Compare Round-Trip
    # ------------------------------------------------------------------
    def test_g5_pob2_xml_export_import_compare_roundtrip(self) -> None:
        # Export Lvl 50 and Lvl 100 XML
        st50, hdr50, xml50_bytes = _http_req(self.port, "/api/build/druid_shaman_wyvern/export-xml?level=50")
        self.assertEqual(st50, 200)
        self.assertIn("xml", hdr50.get("content-type", ""))
        xml50 = xml50_bytes.decode("utf-8")
        self.assertIn("<PathOfBuilding2>", xml50)
        self.assertIn('className="Druid"', xml50)

        st100, _, xml100_bytes = _http_req(self.port, "/api/build/druid_shaman_wyvern/export-xml?level=100")
        self.assertEqual(st100, 200)
        xml100 = xml100_bytes.decode("utf-8")

        # Compare Lvl 50 XML against Lvl 100 guide -> partial match with next_points!
        st_cmp, _, raw_cmp = _http_req(
            self.port,
            "/api/pob/compare",
            method="POST",
            body={"build_id": "druid_shaman_wyvern", "xml_text": xml50, "target_level": 100},
        )
        self.assertEqual(st_cmp, 200)
        diff = json.loads(raw_cmp.decode("utf-8"))["diff"]
        self.assertGreater(diff["match_pct"], 20.0)
        self.assertLess(diff["match_pct"], 100.0)
        self.assertGreater(len(diff["allocated_matched"]), 10)
        self.assertGreater(len(diff["next_points"]), 5)
        METRICS["G5_compare_lvl50_vs_100_match_pct"] = diff["match_pct"]

        # Import Lvl 100 XML as custom interactive build guide
        st_imp, _, raw_imp = _http_req(
            self.port,
            "/api/pob/import",
            method="POST",
            body={"xml_text": xml100, "title": "QA Imported Wyvern"},
        )
        self.assertEqual(st_imp, 200)
        imp_build = json.loads(raw_imp.decode("utf-8"))["build"]
        self.assertTrue(imp_build["is_custom"])
        self.assertEqual(imp_build["class_name"], "Druid")
        self.assertIn("100", imp_build["milestones"])

        # Local PoB2 builds discovery endpoint
        st_loc, _, raw_loc = _http_req(self.port, "/api/pob/local-builds")
        self.assertEqual(st_loc, 200)
        loc_data = json.loads(raw_loc.decode("utf-8"))
        self.assertIn("builds", loc_data)

    # ------------------------------------------------------------------
    # G6: Atomic State Persistence Across Server Restarts
    # ------------------------------------------------------------------
    def test_g6_atomic_state_persistence_across_restart(self) -> None:
        st_p, _, _ = _http_req(
            self.port,
            "/api/progress",
            method="POST",
            body={
                "active_build_id": "druid_oracle_wyvern_crit",
                "current_level": 70,
                "checked_milestones": {
                    "druid_oracle_wyvern_crit": ["15:0", "30:1"],
                },
            },
        )
        self.assertEqual(st_p, 200)
        self.assertTrue(self._state_path.exists())

        # Boot a second fresh server reading the same state file
        srv2 = create_server(host="127.0.0.1", port=0, state_path=self._state_path, auto_refresh=False)
        port2 = srv2.server_address[1]
        th2 = threading.Thread(target=srv2.serve_forever, daemon=True)
        th2.start()
        try:
            st_g, _, raw_g = _http_req(port2, "/api/progress")
            self.assertEqual(st_g, 200)
            prog = json.loads(raw_g.decode("utf-8"))["state"]
            self.assertEqual(prog["active_build_id"], "druid_oracle_wyvern_crit")
            self.assertEqual(prog["current_level"], 70)
            self.assertIn("15:0", prog["checked_milestones"].get("druid_oracle_wyvern_crit", []))
        finally:
            srv2.shutdown()
            srv2.server_close()

    # ------------------------------------------------------------------
    # G7: Frontend Assets, Path Traversal, node --check & CSS Audit
    # ------------------------------------------------------------------
    def test_g7_frontend_assets_syntax_scroll_and_traversal(self) -> None:
        for route, expected_ct in (
            ("/", "text/html"),
            ("/styles.css", "text/css"),
            ("/app.js", "javascript"),
            ("/tree_canvas.js", "javascript"),
        ):
            st, hdrs, raw = _http_req(self.port, route)
            self.assertEqual(st, 200, f"Static route {route} failed")
            self.assertIn(expected_ct, hdrs.get("content-type", ""))
            self.assertGreater(len(raw), 500)

        # Path traversal protection
        for bad in ("/../server.py", "/%2e%2e/server.py"):
            st, _, _ = _http_req(self.port, bad)
            self.assertIn(st, (403, 404), f"Traversal not blocked for {bad}: {st}")

        # JS syntax verification with node --check (if node installed)
        node_bin = shutil.which("node")
        if node_bin:
            for js_file in ("app.js", "tree_canvas.js"):
                res = subprocess.run(
                    [node_bin, "--check", str(ARCHITECT_DIR / "web" / js_file)],
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(res.returncode, 0, f"node --check failed for {js_file}: {res.stderr}")

        # CSS scrollability & zero-CDN audit
        css = (ARCHITECT_DIR / "web" / "styles.css").read_text(encoding="utf-8")
        html = (ARCHITECT_DIR / "web" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("backdrop-filter", css)
        self.assertNotIn("100vh", css)
        self.assertIsNone(re.search(r"https?://", html))
        self.assertIsNone(re.search(r"https?://", css))

    # ------------------------------------------------------------------
    # G9: PoB2 1.0 Gem Compatibility, 3x10-Slot Twink Sets & Mobalytics/Maxroll
    # ------------------------------------------------------------------
    def test_g9_gems_twink_sets_and_external_guides(self) -> None:
        from poe2_build_architect import builds_catalog as bc
        from poe2_build_architect import gem_validator as gv
        from poe2_build_architect import server as arch_srv
        from execution import app_paths

        # 1. Default profile build URL migrated to Mobalytics
        self.assertEqual(app_paths.DEFAULT_BUILD_URL, "https://mobalytics.gg/poe-2/builds")
        self.assertIn("mobalytics.gg", arch_srv.ALLOWED_EXTERNAL_HOSTS)
        self.assertIn("maxroll.gg", arch_srv.ALLOWED_EXTERNAL_HOSTS)

        # 2. All 34 builds carry valid twink_archetype, mobalytics_url, maxroll_url
        all_cards = bc.list_builds()
        self.assertGreaterEqual(len(all_cards), 34)
        all_details = []
        for card in all_cards:
            self.assertIn(card["twink_archetype"], ("caster", "archer", "melee"))
            self.assertTrue(card["mobalytics_url"].startswith("https://mobalytics.gg/poe-2/builds"))
            self.assertTrue(card["maxroll_url"].startswith("https://maxroll.gg/poe2/"))
            detail = bc.get_build_detail(card["id"])
            self.assertIsNotNone(detail)
            # Every build must include a valid <=250-char PoE 2 Vendor Regex & SSF leveling blueprint
            lg = detail.get("leveling_guide") or {}
            vreg = str(lg.get("vendor_regex") or "")
            self.assertTrue(vreg, f"{card['id']} missing vendor_regex")
            self.assertLessEqual(len(vreg), 250, f"{card['id']} vendor_regex exceeds PoE 2 250-char limit ({len(vreg)})")
            parts = re.findall(r'"([^"]+)"', vreg)
            self.assertGreaterEqual(len(parts), 3, f"{card['id']} vendor_regex must contain rarity, stats & slots clauses")
            for p in parts:
                re.compile(p, re.IGNORECASE | re.MULTILINE)
            self.assertGreaterEqual(len(lg.get("ssf_slots") or []), 4, f"{card['id']} needs >=4 SSF leveling slots")
            all_details.append(detail)

        # Verify Entangle Vendor Regex matches real PoE 2 vendor tooltips
        ent_detail = bc.get_build_detail("druid_oracle_plant_caster")
        ent_parts = re.findall(r'"([^"]+)"', ent_detail["leveling_guide"]["vendor_regex"])
        sample_wand = "Item Class: Wands\nRarity: Magic\n+2 to Level of all Physical Spell Skills\n"
        sample_boots = "Item Class: Boots\nRarity: Rare\n20% increased Movement Speed\n"
        for tooltip in (sample_wand, sample_boots):
            for clause in ent_parts:
                self.assertIsNotNone(
                    re.search(clause, tooltip, re.IGNORECASE | re.MULTILINE),
                    f"Entangle regex clause {clause!r} failed to match tooltip:\n{tooltip}",
                )
        METRICS["G9_vendor_regex_builds_verified"] = len(all_details)

        # 3. GET /api/twink-sets returns all 3 complete 10-slot PoE 2 1.0 Twink Sets
        st, _, raw = _http_req(self.port, "/api/twink-sets")
        self.assertEqual(st, 200)
        payload = json.loads(raw.decode("utf-8"))
        self.assertTrue(payload.get("ok"))
        tsets = payload.get("twink_sets") or {}
        self.assertEqual(set(tsets.keys()), {"caster", "archer", "melee"})
        for arch, aset in tsets.items():
            items = aset.get("items") or []
            self.assertEqual(len(items), 10, f"Twink set {arch} must have all 10 slots, got {len(items)}")
            for it in items:
                self.assertLessEqual(int(it.get("req_lvl", 99)), 16, f"{it.get('name')} req_lvl > 16")
                self.assertTrue(it.get("replace_when_pt"), f"{it.get('name')} missing Act 3/4 replace guidance")
                self.assertIsInstance(it.get("trade_query"), dict)
                self.assertIn("query", it["trade_query"])
                self.assertTrue(str(it.get("trade_url", "")).startswith("https://www.pathofexile.com/trade2/search/poe2/"))

        # 4. Exact PoB2 1.0 Gem-Support Compatibility Gate (when local PoB2 data is installed)
        validator = gv.PoB2GemValidator()
        if validator.available:
            # Regression guard: Entangle + Spell Echo MUST be rejected; Entangle + Unleash MUST pass
            bad_errs = validator.validate_link_group("Entangle", ["Spell Echo"])
            self.assertTrue(bad_errs, "Validator must reject Entangle + Spell Echo!")
            ok_errs = validator.validate_link_group(
                "Entangle",
                ["Accelerated Growth", "Magnified Area II", "Considered Casting", "Unleash", "Atalui's Bloodletting"],
            )
            self.assertEqual(ok_errs, [], f"Valid Entangle setup flagged: {ok_errs}")

            issues = validator.audit_builds(all_details)
            METRICS["G9_pob2_gem_audit_issues"] = len(issues)
            self.assertEqual(issues, [], f"Found PoB2 1.0 gem/support issues: {issues[:10]}")

            # Validate ALL 6 gem_progression stages (204+ stages, 640+ link groups) against PoB2 1.0!
            from poe2_build_architect import gem_progression as gp
            prog_issues = []
            prog_stages = 0
            prog_groups = 0
            for detail in all_details:
                gprog = detail.get("gem_progression") or {}
                self.assertEqual(set(gprog.keys()), {"15", "30", "50", "70", "85", "100"})
                for lvl_k, st_obj in gprog.items():
                    prog_stages += 1
                    lvl_i = int(lvl_k)
                    links = st_obj.get("links") or []
                    self.assertTrue(links, f"{detail['id']} gem_progression[{lvl_k}] has no links!")
                    self.assertTrue(st_obj.get("step_by_step_pt"), f"{detail['id']} gem_progression[{lvl_k}] missing steps!")
                    for lk in links:
                        prog_groups += 1
                        if lvl_i < 70:
                            for s in lk.get("supports") or []:
                                self.assertNotIn(s, gp.LINEAGE_SUPPORTS, f"Lineage {s} too early in {detail['id']} Lvl {lvl_k}")
                        for gname, reason in validator.validate_link_group(lk["active_gem"], lk.get("supports") or []):
                            prog_issues.append((detail["id"], lvl_k, lk["active_gem"], gname, reason))
            self.assertEqual(prog_issues, [], f"Gem progression issues: {prog_issues[:10]}")
            METRICS["G9_gem_prog_stages_verified"] = prog_stages
            METRICS["G9_gem_prog_groups_verified"] = prog_groups

            # Semantic 1.0 Prose Guard: ensure zero outdated pre-1.0 skill/support names remain in catalog/twink/regex/progression prose
            stale_terms = (
                "Cast on Shock",
                "Galvanic Shards",
                "Shockburst Rounds",
                "Poisonous Concoction",
                "Martial Tempo",
                "Primal Armament",
                "Scattershot",
                "Flammability",
            )
            for fname in ("builds_catalog.py", "builds_catalog_extended.py", "twink_sets.py", "leveling_regex.py", "gem_progression.py"):
                ftxt = (ARCHITECT_DIR / fname).read_text(encoding="utf-8")
                for sterm in stale_terms:
                    self.assertFalse(sterm in ftxt, f"Stale pre-1.0 term {sterm!r} found in {fname}!")
                # Grim Feast must never be mentioned in twink_sets or leveling_regex (Minion-only in 1.0!)
                if fname in ("twink_sets.py", "leveling_regex.py"):
                    self.assertFalse("Grim Feast" in ftxt, f"Grim Feast (Minion-only in 1.0) found in {fname}!")
            # Regression check: Grim Feast on a non-Minion build MUST be flagged by validator
            gf_errs = validator.audit_builds([{
                "id": "test_non_minion_es",
                "title": "ES Caster",
                "skill_gems": [{"group": "Spirit", "active_gem": "Grim Feast", "supports": ["Clarity I"], "notes_pt": ""}],
            }])
            self.assertTrue(any("SEMANTIC_1_0_REWORK" in x["reason"] for x in gf_errs))

            # Also verify every Twink Unique name exists in local PoB2 Data/Uniques/*.lua
            uniques_dir = validator.data_dir / "Uniques"
            unique_names = set()
            for up in uniques_dir.glob("*.lua"):
                txt = up.read_text(encoding="utf-8", errors="ignore")
                for blk in re.findall(r"\[\[(.*?)\]\]", txt, re.S):
                    lines = [ln.strip() for ln in blk.strip().splitlines() if ln.strip()]
                    if lines:
                        unique_names.add(lines[0])
            for arch, aset in tsets.items():
                for it in aset["items"]:
                    self.assertIn(it["name"], unique_names, f"Twink item {it['name']} ({arch}) not found in PoB2 1.0 Uniques!")
            METRICS["G9_twink_uniques_verified"] = sum(len(s["items"]) for s in tsets.values())

    # ------------------------------------------------------------------
    # G8: Standalone Launcher Smoke Test
    # ------------------------------------------------------------------
    def test_g8_launcher_smoke_test(self) -> None:
        t0 = time.perf_counter()
        proc = subprocess.Popen(
            [sys.executable, str(ARCHITECT_DIR / "run_architect.py"), "--no-browser", "--port", "0"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            ready_line = ""
            deadline = time.perf_counter() + 6.0
            while time.perf_counter() < deadline:
                line = proc.stdout.readline() if proc.stdout else ""
                if line:
                    if "http://127.0.0.1:" in line:
                        ready_line = line.strip()
                        break
                elif proc.poll() is not None:
                    break
            smoke_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            METRICS["G8_launcher_smoke_ms"] = smoke_ms
            self.assertTrue(ready_line, f"Launcher did not print ready URL (rc={proc.poll()})")
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()


if __name__ == "__main__":
    t_suite = time.perf_counter()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestBuildArchitectQualityGates)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    total_ms = round((time.perf_counter() - t_suite) * 1000.0, 1)
    print("\n" + "=" * 72)
    print(f"PoE 2 Build Architect QA Metrics (Total suite: {total_ms}ms)")
    print("=" * 72)
    for k in sorted(METRICS):
        print(f"  {k}: {METRICS[k]}")
    print("=" * 72)
    sys.exit(0 if result.wasSuccessful() else 1)
