# 8.H3.B1 - Halo 3 in the apworld (T2, ADR-007 D1-D7)

Status: built, `tools/run-gates.ps1 -Fast` all PASS (env SKIP_REQUIREMENTS_UPDATE=1). Nothing committed. No DLL/launcher change (B2).

## Order followed
1. **QA M1 first.** `test/h2_snapshot.py` + `test/h2_golden.json` (126 cases: H2-only and CE+H2 x per_game/one_final x fixed/random finals
   x h2_skullsanity 0/2, plus 5 extra combos, 6 seeds; whole snapshot incl. slot_data) captured from the code BEFORE any change
   (re-capture is byte-identical) and `test/test_h2_regression.py` (snapshots equal + data package only grows).
2. Halo 3 game, then tests. After the refactor `ce_golden` and `h2_golden` pass unchanged.

## What changed
- `games.py`: per-game registry (CE, H2, H3 rows). `world.finals` / `world.pools` dicts; the old names (`final_mission`,
  `h2_final_mission`, `h3_final_mission`, `missions`, ...) are read-only properties. `generate_early`, `goal`, `items`,
  `locations`, `rules`, `enabled_games` iterate it. ODST later = one `GAMES` row, `LEVEL_DATA` rows, generated data.
- Options `h3_enabled` (EXPERIMENTAL: OptionError without HALOAP_EXPERIMENTAL=1, hidden otherwise) and `h3_final_mission`
  (values = MCC n 2..10, default 10, random_choice 12; m4 commented). No starting-mission option: per ADR-007 d3 the existing draw
  gets H3's pool appended last.
- goal_mode: `one_final` draws `random.choice(enabled games)` in order [CE,H2,H3]; with CE+H2 it is today's draw, one game draws nothing.
- slot_data: `h3_enabled`, `h3_final_mission` only when H3 is on (QA m3), so every older seed's slot is unchanged. UT passthrough has `h3_enabled`.
- Data: `data/halo3_location_data.py` generated from `data/halo3/missions.json`. 9 pool missions (302000..310000), 24 chapters
  (B+10+k), 8 Complete + 24 chapter = 32 locations. Arrival/Epilogue have no ids. Last mission is "Halo (Halo 3)" (D2).
  `tools/h3/build_missions.py`: `K_ORDER` frozen (literal), `NAME_OVERRIDE`; `missions.json` regenerated (only the name moved).
- Generator: logic lifted to `tools/shared/apworld_missions_gen.py` (registry rule); `tools/h2/` and `tools/h3/gen_apworld_missions.py`
  are thin wrappers (H2 output byte-identical). New gate `h3-missions` in the `generated` gate. REGISTRY.md updated.
- Effects: H3 has no effect cells, so `effect_pool` is empty with H3 on (filler only; tested). No skull/kill items or checks for H3.

## Tests
`test_halo3.py` (33): literal frozen id tables, no collision with any block, H3-only / CE+H3 / CE+H2+H3 x 30 seeds x accessibility
full+minimal (fill, beatable, sphere sweep reaches all), 3-game goal and one_final draw over 60 seeds, experimental gate, H3-off slot
has no h3 keys. UT regen cases for H3 added. `tests/test_gen_apworld_missions.py` (H3 spec), `tests/test_h3_missions.py` (K_ORDER, name).
Totals: apworld 256 tests OK; repo unit tests OK.

## For QA / later
- Not done by design: DLL, launcher, kill ids, skull items (B2+). Seeds with `h3_enabled` stay behind HALOAP_EXPERIMENTAL until B3.
- The B1-pre summariser fixes (m2, m3 of the 8.H3.2 QA) were not part of this step.
- Data-package ids/names only grow (h2_golden/ce_golden datapackage check); H3 ids 302000..310012 collide with nothing.
