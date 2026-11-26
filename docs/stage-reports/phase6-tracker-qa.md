# QA: phase 6 tracker (Universal Tracker support)

Reviewed: fork 8cc0416 (mcc-ap/apworld), root db6b74a, docs/stage-reports/phase6-tracker.md. Read-only on code.
Gates: `tools/run-gates.ps1` all PASS (apworld-tests 205 OK, skipped=1: the pre-existing `test_release` skip because
`test/__init__.py:4` sets HALOAP_EXPERIMENTAL=1).

**Verdict: GO for the friends release.** 0 Blocker, 0 Major, 4 minor.

## (1) UT contract and RNG independence

Contract matches the upstream pattern (marioland2/jakanddaxter/osrs set options from `re_gen_passthrough` in generate_early;
messenger: `interpret_slot_data` staticmethod returning slot_data). UT source is not local, so whether UT reuses the room's seed
is unverified; the implementation does not depend on it, because every RNG result that shapes locations/regions/rules is
overridden from slot_data.

Every RNG draw (grep `random` over the apworld; regions.py, locations.py, rules.py, goal.py draw nothing):

| Draw | Where | Affects logic? | Regen with a different seed |
|---|---|---|---|
| CE final (ce_final_mission = random_choice) | generate_early.py:70 | yes (final location, missions) | overridden by slot `final_mission` (:100) |
| H2 final (random_choice) | generate_early.py:81 | yes | overridden by `h2_final_mission` (:101) |
| goal_game (one_final, both games) | generate_early.py:90 | yes (goal, demoted final) | overridden by `goal_game` (:102); missions rebuilt :103-104 |
| starting_mission | generate_early.py:110 | yes (precollected Access) | overridden by `starting_mission` (:111-112) |
| CE skull selection | generate_early.py:114-121 | no RNG (fixed list from GAME_SKULLS) | n/a |
| H2 skull choices | items.py / locations.py | no RNG (option tiers only) | n/a |
| effect/trap filler | items.py:80-81 | no (filler/trap classification only) | differs; harmless for tracking |

Kill locations (interval, max %, progression %, difficulty, infection, species) are pure functions of options, all now in
slot_data. Probe (scratch, different seed): CE skullsanity off, H2 non_scoring, both off+inverted one_final with random finals,
low kill cap: locations, regions, exits, per-state reachability and beaten flag identical in all 12 runs.

## (2) slot_data coverage

All 18 options are carried or derivable: 16 in PASSTHROUGH_OPTIONS; `ce_final_mission` / `h2_final_mission` are replaced by the
resolved mission names. `skullsanity` is forced 0 with CE off and `effect_items` is `effects_enabled()`; both are only read
behind `ce_enabled`, so the round trip is exact. H2 keys are only written with Halo 2 on, which is fine because their options
are only read with h2 on. Common options (start_inventory, exclude_locations) are not regenerated; UT gets start inventory from
the server and excluded progress type does not change reachability.

## (3) CE-only non-UT seeds

Without passthrough the new code is a no-op except six appended slot keys. ce_golden.json untouched; `test_snapshots` OK with
the new keys whitelisted and value-asserted (test_ce_regression.py:15-37). No new RNG draw outside UT.

## (4) Launcher

`ap_bridge.cpp:494-557` and `GameProgress::Configure` (game_progress.cpp:104-126) read named keys only (`final_mission`,
`h2_final_mission`, `ce_enabled`, `h2_enabled`, `goal_mode`, `goal_game`, `skullsanity`, `effect_items`, `killsanity_version`,
`kill_*_interval`, `kill_species_checks`). None of the seven new names appears anywhere in HaloAP_launcher or HaloAP_DLL; unknown
keys are ignored. `killsanity_version` correctly unchanged (additive keys, compat.h).

## (5) Test quality

`test_regen_matches` regenerates with seed+1000 and default options (UT's no-YAML path) with the experimental env removed, over
9 combos x 3 seeds, comparing locations/IDs/regions/exits/non-effect pool/precollected and 5 CollectionStates. This proves seed
independence. Gaps below.

## Findings

Blocker: none. Major: none.

minor
- m1 `generate_early.py:97-99` comment and the stage report claim the RNG stream is identical to the original when UT reuses the
  seed. False when a final is random_choice: `ce_final_mission`/`h2_final_mission` are not passed through, so the regen (default
  fixed finals) skips the draws at :70/:81 and every later draw shifts. Probe, same seed 11, `ce_final_mission: random_choice,
  effect_items: true`: logic identical, effect filler pool different (also `both` + H2 random, seeds 5 and 11). Impact: none on
  tracking (fillers are not logic). Fix: correct the comment/report, or note the same-seed claim holds only for fixed finals.
- m2 `test_universal_tracker.py:113-119` `test_same_seed_regen_pool_identical` passes only because no combo has a random final
  AND effect_items (the m1 case). The test asserts a property that is not generally true; narrow its docstring or drop it.
- m3 `test_universal_tracker.py:121-128` old-seed test asserts only `final_mission`. Scenario: a seed made before 8cc0416 with a
  non-default `kill_milestone_max_percent`/`kill_difficulty`/`skulls_required` tracks with defaults (wrong kill locations / skull
  goal count), and its starting mission is re-drawn, so UT's state precollects a wrong extra Access item (one mission shown
  reachable early). Acceptable as only pre-release test seeds exist; document "regenerate seeds made before UT support".
- m4 `test_universal_tracker.py:79-80` setUp sets HALOAP_EXPERIMENTAL=1 with no tearDown restore (harmless today because
  `test/__init__.py:4` already sets it, but it is a leak if that line changes). Also CE skullsanity `off` and H2 `non_scoring`
  tiers are not in COMBOS (probe shows they pass).

Untested: the real Universal Tracker client (not installed; no download done).
