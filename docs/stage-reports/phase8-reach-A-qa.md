# QA 8.REACH.A: apworld Reach row (T2, Opus, read-only review of the uncommitted tree)

Verdict: **GO.** No blocker, no major. The minors are doc/comment/test fixes (T1); m1 belongs in the stage report's open points and in 8.REACH.B's done-criteria.

## What was checked (and how)
1. **Ids unchanged, no collision.** Built the data package from `git archive HEAD` and from the working tree side by side (scratch import of
   `items.get_item_name_to_id` / `locations.get_location_name_to_id`): items 122 -> 131, locations 5234 -> 5270, **0 changed** old names/ids,
   9 + 36 added, added range 602000..610014, no duplicate id inside either table, no added id equal to any old one. Reach skull-run ids
   600101..600114 (#30) and skull items 96000+ (SK) stay free.
2. **Seeds without Reach byte-identical.** Ran the 42 `odst_golden.json` cases against the **HEAD** apworld (old `MCCWorld` registered in
   place of the new one): 0 mismatches, golden data package == HEAD's, `source_commit 79483b0 (pre-Reach)`. So the golden really is
   pre-change, and `test_odst_regression` passes on the new tree. `test_ce/h2/h3_regression`, `test_release`, `test_datapackage` pass
   (focused run). Roll order: the new options default to fixed values (`from_any(default)`, no RNG), `GAMES` row is last so
   `candidates` and the one_final `enabled` list are unchanged, `pools["REACH"]` is `[]` when off, slot_data keys only with Reach on.
3. **Chapter list / rename.** `haloreach_location_data.py` == `data/reach/missions.json` (`--check` ok); `build_missions.py --check`
   against the install ok. 9 missions n 2..10; 27 chapters = 30 string ids - `ct_corvette_alt` (duplicate, #23) - `ct_wall` (Shipbreaker,
   statically unreachable, k=3 gap -> 610013 unused, Keyes 610014) - `ct_hill` (Lone Wolf, `pool: false`, #22 A). m70 is
   "The Pillar of Autumn (Reach)"; no other consumer of `missions.json` uses the name (telemetry summariser, base-hook tests pass).
4. **Shared generator.** No H2/H3/ODST `missions.json` has a `pool` key, so `m.get('pool') is False` is never true there; h2/h3/odst
   `--check` all "up to date".
5. **create_item / names / goal.** "X Access" -> `replace(" Access", "")` works for "(Reach)"; no Reach mission name contains
   Access/Skull/Complete (generator + test guard). Names unique across games. Reach-only: goal = Pillar entrance = HasAll of the 8 other
   Access items (test removes each one); one_final with five games draws REACH (80 seeds). Effects/skulls/kills inert with Reach on.
6. **Gate.** `generate_early` refuses Reach without `HALOAP_EXPERIMENTAL=1` (UT passthrough bypasses, as for H2/H3/ODST); both options
   use `_H2_VISIBILITY` (no template bit in release). UT regen with Reach (Reach-only, CE+Reach one_final, all five + DeathLink; 5 seeds
   each) matches finals/pools/start/slot_data/logic shape. Reach + DeathLink requires 1.2.13 (via the `code != "CE"` rule).
7. **Stage report.** True except the "registered LAST in MCCOptions" claim (m2) and the open point on the client version (m3).
8. **Launcher.** Unknown slot_data keys are read with `find`, never `operator[]`: an old launcher ignores `reach_*`. Reach Access ids
   decode as digit 6 in `gen3_lock_logic.h` (stored, nothing locks). See m1 for the goal.

## Minors
- m1 Launcher goal ignores Reach (and ODST): `game_progress.h:17` `kGames` = CE/H2/H3, so `GoalReached` (`game_progress.cpp:159-170`) sends GOAL in a CE+Reach per_game test seed when only CE's final is beaten, and never in a Reach-only seed; one_final fails closed. Experimental-only and pre-existing with ODST; add to the stage report's open points and to 8.REACH.B's done-criteria.
- m2 `mcc_options.py:431` comment and the stage report say the Reach options are "last"; they sit before `death_link`/`death_link_amnesty`. RNG-neutral (defaults never roll), but fix the wording or move the two fields after `death_link_amnesty`.
- m3 `mcc_options.py:435` "Reach joins the rule when it gets an enabled option" is stale: it joins now (`generate_early.py` `code != "CE"`); the report's open point should say Reach + DeathLink already needs 1.2.13. No test pins it: add one to `test_reach.py`.
- m4 `generate_early.py:67` goal_game comment still lists only "CE" / "H2" / "H3".
- m5 `test_release.py` template-visibility test checks only `h2_enabled`; add `reach_enabled`/`reach_final_mission` (and an env="0" refusal case like H2's).
- m6 `test_universal_tracker.py` COMBOS has no Reach case (QA ran one ad hoc: passes); add one.
- m7 First non-ASCII name in the data package (U+2019 in "Rebels Don’t Leave Plasma Burns..."): fine for AP, but 8.REACH.B must emit it safely if it generates C++ name strings (`/utf-8` or escapes), and `!hint` users must type the curly apostrophe (fuzzy match helps).
