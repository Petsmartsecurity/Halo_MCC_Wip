# 8.ODST.A - Halo 3: ODST in the apworld (T2, ADR-007 d1/d4)

Status: built; `tools/run-gates.ps1 -Fast` (SKIP_REQUIREMENTS_UPDATE=1) result in the hand-off. Nothing committed. No DLL/launcher/ADR/odst-base-hooks change.

## Order followed
1. `test/h3_snapshot.py` + `h3_golden.json` (90 cases: H3-only, CE+H3, CE+H2+H3 x per_game/one_final x fixed/random finals + 3 extras, 6 seeds,
   whole snapshot incl. slot_data) captured BEFORE any change; re-capture was byte-identical. `test_h3_regression.py` compares + data package only grows.
2. ODST row, then tests. `ce_golden`, `h2_golden`, `h3_golden` pass unchanged.

## What changed
- `games.py`: row `ODST` (`odst_enabled`, `odst_final_mission`, random 12, first value 2, EXPERIMENTAL), `ODST_HUB`, `ODST_FLASHBACKS`. Game digit 5, ids 502000..510000
  (`500000+1000n`; n=1 Prepare to Drop and n=11 Epilogue are cutscene-class: no ids). Checked: no collision with any existing block (test).
- Generator: `tools/shared/apworld_missions_gen.py` tolerates ODST json (`sub_type` cinematic = cutscene, no chapters) and `GameSpec.extras`; wrapper
  `tools/odst/gen_apworld_missions.py` -> `data/halo3odst_location_data.py` (9 missions, 6 beacons, 30 audio logs). Gate `odst-missions` in `generated`; H2/H3 output byte-identical.
- IDs: beacon `hub+800+k`; hub audio log `hub+800+10*i+j`; Data Hive log `509811`. Literal frozen tables in `test_odst.py` (order = json order).
- Options `odst_enabled`, `odst_final_mission` (default Coastal Highway), `odst_beacon_checks`, `odst_audio_log_checks` (both off). OptionError without HALOAP_EXPERIMENTAL=1.
- Logic (QUESTIONS #19 default A): Mombasa Streets Complete = hub exit, needs all six flashback gates. Beacon k / hub log need that flashback's gate; Data Hive log needs
  Data Hive. A gate is the Access item, or the entrance when that flashback is the final (finals hold no Access item). Hub as final: no Complete, still valid.
- Hub never the starting mission (filter leaves other games' draws unchanged). goal_mode one_final draws over [CE,H2,H3,ODST] in order.
- slot_data: `odst_enabled`, `odst_final_mission`, `odst_beacon_checks`, `odst_audio_log_checks` only with ODST on. UT passthrough has the three toggles.
- Effects: no ODST cells, so `effect_pool` is empty with ODST on (filler only).

## Tests
`test_odst.py` (36): frozen ids/no collision/unique names, ODST-only 30 seeds x full+minimal (full: sphere sweep reaches all), every fixed final with extras,
with CE/H2/H3 (30 seeds), 4-game one_final draw (80 seeds), hub/flashback as final, hub-exit and beacon/log logic by removing one Access item, slot keys, env gate.
`test_h3_regression.py`, UT regen cases (odst_only, all_four_one_final), `test_gen_apworld_missions.py` ODST spec.

## Decisions logged (docs/QUESTIONS.md #20, default applied, awaiting user)
Beacon/log toggles off; log/beacon need their flashback; segments (72) not built; hub never starts; id scheme above (design's 810/820/830 cannot hold 29 logs).

## For QA / later
Launcher/DLL side (8.ODST.B): slot keys above, beacon ids 0x4ed..0x4f2 -> k = id-0x4ed+1, hub exit 0x4f4 -> `Mombasa Streets Complete`. Segment checks need frozen k-order first.

## Follow-up: QUESTIONS #19 = C (2026-12-02)
- Hub (Mombasa Streets) has no Complete location. Generator `tools/odst/gen_apworld_missions.py` now emits `ODST_NO_COMPLETE` (hub, 502000); `locations.py` skips it in the data package and in `create_locations`. Hub Access item and region kept. Pool of Complete locations = 8 (7 with a non-hub final). Id 502000 is a reserved location gap, never reused; every other id unchanged.
- Logic: the only rule that existed for the hub Complete (all six flashback gates) is removed from `rules.py`. Beacon/log rules unchanged; Data Hive and Coastal Highway are gated only by their own Access items (each entered from mission select), so nothing else depended on the hub exit.
- #20 d (hub never starts) still holds, more strongly: the hub's only checks are options-gated beacons/logs needing flashback Access items.
- `test_odst.py`: frozen-id test expects the gap; the hub-Complete test is now "hub has no Complete location"; counts and one_final/hub-final tests updated. `ce_golden`/`h2_golden`/`h3_golden` unchanged.
- 8.ODST.B: the DLL's hub exit id 0x4f4 must NOT map to a location (ignore it); the "hub exit -> `Mombasa Streets Complete`" line above is superseded.
- Hub as the FINAL mission (option value 2 or random_choice): no logic change was needed. The goal is `CanReachEntrance("Menu -> <final>")`, and a final's entrance requires the Access item of every other ODST mission (`world.pools`), which includes all six flashbacks (stricter than vanilla: also Data Hive and Coastal Highway). New tests (`TestHubFinalAndGate`) check fixed final 2 (full and minimal) and random_choice seeds that draw the hub: removing any one flashback Access item (including a precollected start) makes `has_beaten_game` false, all of them make it true, `can_beat_game` and `playthrough_reaches_all` hold, and no hub Complete location exists. `OdstFinalMission` docstring updated.
