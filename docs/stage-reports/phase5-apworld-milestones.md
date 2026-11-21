# Phase 5.2 (first slice): apworld killsanity milestones + species

## Changes
- `tools/h1/gen_apworld_kills.py`: catalog -> `mcc-ap/apworld/halo_mcc/data/halo_ce_kill_data.py` (`CE_KILL_DATA`, name -> (mission, kind, id)); non-retired milestone + species only; sorted/deterministic; `--check` exits 1 on drift. Mission names are read from `levels.py` (LEVEL_DATA order maps to a10..d40). Names: `<Mission> - 25 kills`, `<Mission> - First Grunt Kill`.
- `mcc_options.py`: `Killsanity` Choice (off=0 default, milestones=1), registered in `MCCOptions`.
- `locations.py`: kill names always in `location_name_to_id`; created in the mission region only when milestones (and CE enabled). The goal mission has no "Complete" but its entrance is gated by all other Access items, so its kill locations are reachable once those are held (tested).
- `__init__.py`: `killsanity` in slot_data.
- `items.py` untouched: `create_filler` uses unfilled-location count (created before items), so counts balance (tested).
- Tests: `halo_mcc/test/test_killsanity.py` (milestones world base + id/region/count/reachability/slot_data checks, plus an off-case), `tests/test_gen_apworld_kills.py`.
- `tools/run-gates.ps1`: `apworld-killdata` gate after h1-catalog.

## Results
- Generated kill locations: 97 (45 milestone + 52 species).
- AP tests: 35 OK (19 existing + 16 new, including inherited WorldTestBase tests).
- Gates: all 10 PASS (unit-tests, build-fingerprint, hook-patterns, hardcoded-offsets, ce-symbols, h1-catalog, apworld-killdata, mod-build, native-tests, apworld-tests).
- Local seed with `killsanity: milestones` (telemetry.yaml copy, temp dir): generated OK.

## Open issues
- Species with underscores in the catalog (none currently) would be title-cased with spaces.
- `rules.py` has an unused `missions` list with "Truth and Reconciliation" (upstream naming mismatch); untouched.
- The launcher/DLL need to read `killsanity` from slot_data (5.3).
