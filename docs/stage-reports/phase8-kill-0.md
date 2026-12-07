# 8.KILL.0 (T2): generalised kill identity - stage report, 2026-12-07

Goal: make the CE kill machinery game-parametric so H3/H2/ODST/Reach are data rows; CE output byte-identical. Spec: `docs/research/kills-all-games.md` s2/s3. ADR: `docs/decisions/ADR-009-generalised-kill-identity.md`.

## Done (golden tests first)
1. Goldens written and passing BEFORE any refactor: `tests/test_kill_ids_golden.py` (sha256 over all 5,035 CE kill names+ids = 47 species, 3,604 milestones, 1,384 infection; spot ids; sums over mission 1..10 x k 1..9999),
   `test_killsanity.test_ce_kill_golden` (same digest from the world's `location_name_to_id`), native `TestIdFormula` (same sums through `MilestoneId/InfectionId`).
2. Apworld: `kill_ids.py` gets `game` (default CE) on `milestone_id/infection_id`, `GAME_*` digits, `KILL_GAMES = {"CE": KillGame(1, 10)}` (range check raises for an unregistered game or mission);
   `locations.py` has `KILL_DATA = {"CE": ...}` and both the data package and seed creation loop over it (creation only for enabled games). Creation order unchanged. `halo_ce_kill_data.py` untouched.
3. Launcher: `GameKillTables` (game -> mission code -> table); `KillTracker::OnMissionLoad(game, code)`, peaks keyed (game, mission_no); `MilestoneId/InfectionId(game, mission_no, count)`; game constants CE/H2/H3/ODST/Reach.
   `APBridge` passes `kGameCe` (ctor + 2 mission-load sites). Generated `Data/kill_map.h` is byte-identical (CE keeps `GetKillTables()`).
4. Promoted `tools/h1/gen_launcher_kills.py` -> `tools/shared/gen_launcher_kills.py` (`GameSpec`, `build/render/main`); h1 file is a 25-line CE wrapper (campaign, header, hostile-variant rule). REGISTRY row added.
5. Tests: `test_gen_launcher_kills.py` (+ synthetic second game, wrapper == shared engine == committed `kill_map.h`), `test_kill_ids_agree.py` (new formula shape, `test_game_digits_agree`), native `TestGameKeyed` (synthetic 2-game table: same mission_no in two games counts and replays separately).

## Not done on purpose
No H2/H3/ODST/Reach data, hooks, DLL code, pipe/KILL line change, options change. `PROGRESSION_SAFE_CAP` stays a CE table (ADR-009 notes it).

## Gate
Full `tools/run-gates.ps1` (SKIP_REQUIREMENTS_UPDATE=1): 15/15 PASS (unit-tests, build-fingerprint, hook-symbols, hook-callers, hardcoded-offsets, 4 command gates, effect-natives, h1-catalog, generated, release-package, mod-build, native-tests, apworld-tests). First run caught two slips (a missed native call site, a bad escape in a new apworld test); both fixed.
