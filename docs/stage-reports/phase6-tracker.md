# Phase 6 tracker: Universal Tracker support

UT contract (read from upstream/Archipelago, worlds/messenger/__init__.py and test/test_universal_tracker.py; no UT source local):
`ut_can_gen_without_yaml = True`; `interpret_slot_data(slot_data)` staticmethod returns slot_data; UT sets
`multiworld.re_gen_passthrough = {game: slot_data}` before generation and the world reads it in generate_early.

Changes (mcc-ap/apworld/halo_mcc): `generate_early.py` applies every option from slot_data, then overrides the RNG-derived choices
(finals, goal_game, missions, starting_mission). The original draws still run and are discarded, so the RNG stream (and a
CE-only seed without UT) is unchanged. The h2 experimental gate is skipped for passthrough. New slot keys (append-only):
starting_mission, kill_milestone_max_percent, kill_milestone_progression_percent, kill_difficulty, skulls_required,
trap_percentage, and h2_skulls_required (only with Halo 2 on). ce_golden whitelist + value asserts updated; ce_golden.json untouched.

Tests: test/test_universal_tracker.py: 9 option combos x 3 seeds regenerated (default options + different seed, as UT does):
same locations/IDs/regions/exits/item pool/precollected, per-location and per-region access in 5 CollectionStates, beaten flag;
same-seed regen is identical including effect fillers; an old slot_data without the new keys still regenerates.

Untested: real Universal Tracker client (not installed locally); seeds made before this change track with option defaults for
the new keys (the starting mission is then re-drawn).
