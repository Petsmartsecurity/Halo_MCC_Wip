# Phase 8 step 8.H3.0 - Halo 3 (MCC) scoping research (offline)

## Built
- `tools/h3/maplib.py` (stdlib, mmap, `rb`): generic over H3-engine MCC caches (halo3 + odst via `index_bits`); section-table auto-detect, tag index/names, stringids, locale-free block/ref helpers.
- `tools/h3/enum_actors.py` -> `data/halo3/actors.json` (1,769 squads, fire teams, locations, team via char->unit, hostility from mission-init `ai_allegiance`, per-difficulty candidate counts) + `tests/test_h3_enum.py` (XML offset check, byte-identical regeneration).
- `tools/h3/build_missions.py` -> `data/halo3/missions.json` (11 missions, 24 chapters from cutscene titles + live-script scan + English locale text; K_ORDER empty until an ADR) + `tests/test_h3_missions.py`.
- `tests/test_h3_maplib.py`: golden counts on all 11 campaign maps (tags, groups, squads, zones, fire teams, locations; skips without MCC).
- Ghidra project `re-projects/halo3` (4 min); static kill path, script table, unique signatures: `docs/research/h3-kill-path.md`.
- Docs: `docs/research/h3-scoping.md` (install facts, format, AI placement, base + kill work lists, risks, step table 8.H3.1-9), halo3-expert SKILL verified section + LESSONS, REGISTRY rows.

## Not done / open
- Mission load/start, mission-name source, difficulty global, actor starting-location identity not located (8.H3.2). No QA pass (Opus) yet; kill-path doc is static-only.
- Fire-team count semantics on Easy/Heroic/Legendary are an estimate (U); sentinel/elite allegiance doubts listed in h3-scoping section 3.
- `build_fingerprint.py` does not hash `halo3/maps/*.map` yet (shared tool, left to the orchestrator). Nothing in mcc-ap/apworld/PLAN touched.
