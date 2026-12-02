# 8.ODST.A QA (T2, Opus) - Halo 3: ODST in the apworld

Scope: uncommitted apworld changes, `tools/odst/gen_apworld_missions.py`, `tools/shared/apworld_missions_gen.py`, ODST data, gate `odst-missions`,
`REGISTRY.md`, QUESTIONS #20. DLL/C++/check_hooks/telemetry changes ignored (concurrent 8.ODST observe build). Read-only; nothing committed.

## Runs
- Repo `python -I -m unittest discover -s tests -q`: 231 tests OK.
- apworld `tools/run-ap-tests.ps1` (SKIP_REQUIREMENTS_UPDATE=1): 300 tests OK (1 skipped).
- Generator `--check`: odst / h3 / h2 location data all up to date (H2/H3 output byte-identical after the shared-generator change).
- **Golden provenance re-verified:** HEAD's `halo_mcc` (git archive) in a scratch copy of the AP worktree, `h3_snapshot` re-captured:
  all 90 cases and the data package equal to the committed-to-be `h3_golden.json`. `ce_golden.json`/`h2_golden.json` unmodified (git status).
- ID sweep (live data package): 5235 locations / 122 items, all unique; 5xxxxx holds exactly 45 locations (9 missions + 6 beacons + 30 logs,
  502000..510000) and 9 Access items; no ODST name outside 5xxxxx; no other block touched.

## Findings by focus
1. Existing seeds: unchanged (golden above; `test_h3_regression` + datapackage-only-grows pass). The hub filter in the start draw
   (`generate_early.py:89`) removes nothing from non-ODST lists, so older RNG streams are intact (proven by the goldens).
2. IDs: 1:1 to the DLL sources in odst-base-hooks.md section 6: `missions.json` beacons_found = sc100..sc150 so beacon k = id-0x4ed+1;
   audio_log_scripts order arg_sc110_01..arg_sc150_05 = terminal ids 0x4fd..0x519, i.e. `0x4fd + 6*(i-1) + (j-1)` -> `502800+10i+j`;
   arg_l200_01 = 0x51a -> 509811; hub exit 0x4f4 in h100 -> 502000. Pool missions' level_advance -> their `B`.
3. Logic: hub Complete = And of six flashback gates (`rules.py:78-79`); beacon/log gated per flashback (`rules.py:80-88`); a final flashback
   uses `CanReachEntrance` (location rule, no indirect condition needed); final entrance still needs every other ODST Access, no cycle.
   Hub never starts; default final Coastal Highway (value 10); one_final draws over enabled games in registry order; EXPERIMENTAL refusal
   without HALOAP_EXPERIMENTAL=1 and `Visibility.spoiler` (hidden from the template); slot_data ODST keys only with ODST on.
   Generation matrix (ODST-only 30 seeds full/minimal, every fixed final, with CE/H2/H3, 80-seed 4-game draw) passes.
4. Registry: the shared layer is a row plus data (`games.py:37`, `levels.py:60-64`; items.py untouched, Access items/entrances/finals/goal
   all row-driven). ODST-only parts are isolated as ADR-007 intends: `set_odst_rules`, the beacon/log block in `locations.py:72-78`,
   the slot_data block, and one hub filter in the shared start draw. Acceptable; no ODST branch inside shared H2/H3 paths.

## Blocker
None.

## Major
None.

## Minor
- m1 QUESTIONS #20 (b) calls the per-flashback log/beacon rule "conservative", but hub terminal/beacon availability vs. the gp store (are hub areas sequential, e.g. sc150 logs needing earlier flashbacks done?) is unverified (R); confirm in observe checklist item 10 before turning the toggles on by default.
- m2 `rules.py:81,86` recover the flashback by parsing the location name (`(`...`)`/`rindex(" ")`); a (mission, flashback) column in the generated tables would be sturdier.
- m3 Log index i (1 = Uplift Reserve) differs from beacon k (1 = Tayari Plaza); document the `0x4fd + 6*(i-1) + (j-1)` mapping for 8.ODST.B.
- m4 Stale comments: `generate_early.py:50` goal_game ("CE"/"H2"/"H3") and `generate_early.py:86` "registry order (CE, H2, H3)".
- m5 `data/h1/ce_symbols.json` key reorder is in the working tree but not part of this step (likely the concurrent DLL agent); keep it out of the 8.ODST.A commit.
- m6 With ODST on, `effect_pool` is empty for every game combination (ADR-006 4 by design); say so in the odst_enabled docstring so CE+ODST players are not surprised.

## Verdict
**GO** (minors are follow-ups; none blocks the commit of 8.ODST.A).
