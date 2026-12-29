# Skill: Scrum Master & Architecture Contract (`scrum_master`)

## Mission
Define and guard the technical contract, sprint backlog, and Definition of Done (DoD) for **PoE 2 Farm Hub** so that Research, Backend, Frontend, and QA integrate seamlessly on the first pass with zero mismatches.

## Responsibilities
1. Produce `poe2_farm_hub/ARCHITECTURE.md` defining:
   - Exact directory layout & file ownership (no overlapping edits between parallel agents).
   - Exact JSON schema for each farming mechanic (`id`, `name`, `tagline`, `icon`, `accent`, `rank_base`, `div_per_hour_range`, `budget_tier`, `build_profile`, `unlock_bosses`, `atlas_main_nodes`, `atlas_mechanic_tree`, `tablets_guide`, `tower_setup`, `waystone_t15_t16`, `valuable_drops`, `step_by_step_strategy`, `quick_checklist`, `calc_defaults`).
   - Exact REST API contract (`/api/health`, `/api/hub`, `/api/mechanic/<id>`, `/api/economy/refresh`, `/api/temple/state`, `/api/temple/action`, `/api/temple/recommend`).
   - Performance & UX budget: startup < 0.5s, API latency < 20ms, 60fps smooth scroll on 1366x768 & 1080p@150% DPI, zero clipped content.
2. Perform final sprint audit after QA completes to verify every user requirement is satisfied.
