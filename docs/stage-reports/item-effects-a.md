# Item effects, CE phase A (2026-11-24)

Local only: nothing committed, no dist/, no game run, no AP connection. ADR-005 has the decisions.

## Done
- apworld: `effect_items` (default off), `trap_percentage` (default 20); 7 items (81001, 81011-81013, 81101, 81104, 81105), slot_data `effect_items`. 81103 left out (uncapped damage can kill; no health read in phase A).
- `ce_golden`: the 78 existing cases are byte-identical (option off draws no randomness); 18 new cases for the option on; frozen id/name/class table in `test_effects.py`.
- Launcher: `effect_cursor.{h,cpp}` (cursor + in-flight file per seed+slot), `EFFECT: <id> <index>` out, `EFFECT_APPLIED/SKIPPED` in, telemetry `ev: effect`. Mission/skull items unchanged.
- DLL: `effect_table.h` (the one command table), `effect_queue.h` (pure logic), `effects.cpp`, `PostHaloScript` (slot 9 original), pipe handler, hooks for the in-mission flag.
- Gate `effect-commands` (tools/h1/check_effect_commands.py, baseline data/h1/effect_commands.json): all 11 script names resolve in halo1.dll; a bogus name, a non-function head and `(set <function>)` are rejected (tested).
- Native tests: `test_effects.cpp` (173 checks), `test_effect_cursor.cpp` (43). Python: `tests/test_effect_ids_agree.py`.
- Playtest variant: `playtest/players-effects/effects.yaml`, `tools/playtest-seed.ps1 -Effects` (generated a seed to check the YAML; not served).

## Verified statically
Names exist in the script table; table agrees with apworld and launcher; queue rules (hold, 10 s gap, settle, undo, group replace, mission change, duplicates); cursor persistence and replay filtering; builds (mod-build); AP generation and fill with the option on.

## Needs the game (all R)
- That `HS:` posts compile and run from our thread on this MCC build; no `POST FAILED` / console errors.
- Exact effect: `unit_set_current_vitality` 9999, `object_set_shield` on `(list_get (players) 0)`, deathless / infinite ammo flags, `physics_constants_reset` undoing gravity, `game_speed` side effects.
- The in-mission flag: BeginMissionLoad fires before the scenario is up; 8 s / 15 s settle is a guess. Whether teardown 0xD fires on every exit. Dead/cutscene are not detected (phase A): an effect during them is lost or harmless.
- Whether cheat flags and gravity survive a checkpoint revert / mission change (undo is re-sent once in the next mission either way).
- A crash between applying and the ack reaching the launcher can repeat one effect.

## After QA (fixes for item-effects-a-qa.md; local, not committed)
- **M1** gravity/speed neutral re-assert (10 s while idle after use, once per later mission); queue tests added (native effects test now 251 checks). ADR-005 explains the rule.
- **M2** Recharged Shields retired (id/name kept in the data package, never generated; DLL row removed, 7 effects remain); Shields Down and Medkit values kept (clamped, no overshield).
- **M3** post under the effects mutex (teardown waits), halo1.dll module and engine object re-checked in `PostHaloScript`.
- **M4/m1-m3** traps acked before the post, good effects after; failed apply retried, failed undo kept, DLL re-acks applied duplicates, a full queue no longer skips; launcher telemetry skips repeated acks, pipe write outside the effect lock.
- **m5** gate: s-expression parse, arity and types from the script table, cheat-flag-only `set`, deny list; mutation tests in `tests/test_effect_ids_agree.py`.
- **Found while recapturing the golden:** good effects classified `useful` made fill fail ("Not enough filler items for excluded locations": kill locations above the progression percent are EXCLUDED). Good effects are now `filler`; the 18 effect golden cases were recaptured, the 78 old ones are unchanged.
- PLAYTEST "Effects test" has the 5 QA checklist items. Not done: m4 wording only, m6/m7/m8 (phase B / later).
- Still needs the game: M1 (does the neutral re-assert hold across a revert), M3 (menu quit with a timer running), and everything in the list above.
