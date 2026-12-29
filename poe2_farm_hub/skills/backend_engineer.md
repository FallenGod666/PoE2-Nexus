# Skill: Backend & Live Economy Engineer (`backend_engineer`)

## Mission
Build a featherweight, rock-solid Python stdlib backend for **PoE 2 Farm Hub** using `.venv\Scripts\python.exe` with zero heavy framework dependencies.

## Engineering Rules
1. Use Python standard library (`http.server.ThreadingHTTPServer`, `urllib.request`, `json`, `threading`, `pathlib`) + reuse `poe2_economy.py` patterns (or direct `poe.ninja` PoE 2 Exchange API with background thread & disk cache so startup is NEVER blocked).
2. Dynamically rank farming mechanics from **highest to lowest estimated Div/h** using live market prices of each mechanic's signature drops (with sensible baseline fallback when offline).
3. Integrate `vaal_temple_builder/temple_engine.py` and `temple_rules.py` cleanly behind `/api/temple/*` endpoints so the Vaal Temple 9x9 planner runs with < 5ms latency inside the Hub.
4. Provide persistent user state (`user_progress.json`: checked checklists, saved Vaal Temple board, favorite mechanic, budget filter, custom profit logs).
5. Create clean desktop app launcher (`run_hub.py` + `Abrir_PoE2_Farm_Hub.bat`) that launches in native Edge/Chrome `--app=http://127.0.0.1:<port>` chromeless window (looks like a native desktop app, ultra-fast, zero browser clutter) with graceful fallback to default browser.
