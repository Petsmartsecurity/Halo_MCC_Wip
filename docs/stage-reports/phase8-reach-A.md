# Stage report 8.REACH.A: apworld Reach row (T2, experimental, unreleased)

## What changed
- `games.py`: `GameDef("REACH", "reach_enabled", "reach_final_mission", 13, 2, ...)`, experimental, appended LAST (older seeds' draws unchanged).
- `data/haloreach_location_data.py`: GENERATED from `data/reach/missions.json` by `tools/reach/gen_apworld_missions.py` (thin wrapper over
  `tools/shared/apworld_missions_gen.py`, `--check`); new gate row `reach-missions` in `tools/run-gates.ps1 $generated`; REGISTRY.md updated.
- Shared generator now also skips missions with `pool: false` (Reach: Noble Actual, Credits, Lone Wolf = QUESTIONS #22 A). No other game's output changed.
- `data/levels.py`: 9 `LEVEL_DATA` rows (game "REACH"). `locations.py`: 27 chapter locations (always on, QUESTIONS #23; the final keeps its chapters like H3).
- `mcc_options.py`: `reach_enabled` (Toggle, hidden unless HALOAP_EXPERIMENTAL=1) and `reach_final_mission` (Choice, default The Pillar of Autumn,
  values = MCC n 2..10, random_choice = 13), registered LAST in `MCCOptions` (older options keep their roll order).
- `generate_early.py`: experimental message for REACH ("Reach only has observe and DeathLink support in the game; no mission locking or checks yet"),
  `reach_enabled` in the UT passthrough. `__init__.py`: slot_data `reach_enabled`/`reach_final_mission` only with Reach on; `reach_*` properties.
- Regions, rules, items, goal: no per-game code (registry only). No skulls, kills or effects for Reach.
- Rename: Reach m70 is "The Pillar of Autumn (Reach)" (`tools/reach/build_missions.py` NAME_OVERRIDE, missions.json regenerated, golden test updated),
  because mission names are unique across games and CE already owns "The Pillar of Autumn" (same pattern as "Halo (Halo 3)").

## Ids (ADR-007, digit 6)
Access item and Complete location: 602000..610000 step 1000 (9 missions, MCC n 2..10). Chapters B+10+k: 602011..610014 (27). Gap: Pillar k=3
(Shipbreaker `ct_wall`, scripts never started). Duplicate `ct_corvette_alt` = one chapter. Noble Actual / Credits / Lone Wolf: no ids.
Chapter text keeps MCC's curly apostrophe in "Rebels Don\u2019t Leave Plasma Burns...".

## Tests
- `test_reach.py` (new, models test_odst.py): frozen mission and chapter tables, no id collision, names unique across games, registry order, option
  order/default/random, Reach-only defaults and goal, many seeds full/minimal, each fixed final, with CE/all five games, one_final with five games,
  gate + message, no Reach keys/locations in older seeds.
- `test_odst_regression.py` + `odst_snapshot.py` + `odst_golden.json` (new): 42 ODST seeds captured BEFORE the change; all byte-identical after;
  CE/H2/H3 goldens (`test_ce/h2/h3_regression`) still pass; data package only grows.
- `tests/test_gen_reach_missions.py` (generator, `--check`, drift).

## Open points
- Chapter list stays provisional until the Reach observe session (scoping section 10): chapter ids freeze for release only after it.
- Reach chapters do not exist for Lone Wolf (`ct_hill`) in this step; a later QUESTIONS #22 B/C answer would add ids under n=12.
- `reach_enabled` does not yet raise the launcher requirement (ALLGAMES_DL rule already applies via DeathLink); no slot_data compat change.
- Skulls (QUESTIONS #28 B) and kills/effects are later steps; B (launcher) must add the ADR-007 Reach addendum first.
