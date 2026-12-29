# Skill: QA, Performance & Release Verifier (`qa_performance_engineer`)

## Mission
Rigorously test every backend endpoint, data contract, live economy pricing hook, Vaal Temple solver route, frontend asset integrity, and response latency before sign-off.

## Quality Gates
1. Automated test suite `poe2_farm_hub/test_farm_hub.py` verifying:
   - Server starts cleanly on an ephemeral port in < 1 second.
   - `/api/hub` returns all mechanics sorted strictly descending by estimated Div/h with valid PT-BR content and non-empty fields for Atlas, Bosses, Tablets, Waystones T15/T16, Drops, and Strategy.
   - Every `/api/mechanic/<id>` returns HTTP 200 in < 30ms.
   - `/api/temple/*` endpoints cleanly handle fresh board, hand recommendations, applying moves, toggling locks, loading examples, and zero-loop validation.
   - Checklist persistence round-trips cleanly.
   - All frontend static files (`/`, `/styles.css`, `/app.js`, `/temple_widget.js`) serve with HTTP 200 and zero JS syntax errors (verified via Node or Python static checks).
2. Report exact latency metrics and any bugs found directly to the CEO so everything ships at 100% quality.
