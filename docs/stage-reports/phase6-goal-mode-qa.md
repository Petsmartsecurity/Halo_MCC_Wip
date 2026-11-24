# T2 QA: PLAN 6.G `goal_mode` (fork commit c6bab41)

Reviewer: Opus T2, read-only. Inputs: `git show c6bab41`, `docs/stage-reports/phase6-goal-mode.md`, apworld consumers of
`final_mission` (regions/rules/items/locations/goal), launcher `ap_bridge.cpp` FlushPending/OnSlotConnected/OnLocationChecked,
DLL `item_handler.cpp` final gating, vendored apclientpp. Gates re-run: see "Gate" at the end.

## Verdict: GO (0 Blocker, 0 Major, 6 minor)

The change does what QUESTIONS #13 asks, keeps CE-only seeds byte-identical, and the launcher side is pure, tested and
conservative (unknown input = no goal / no release). The minors are documentation, tracking and test-strength items; none
blocks the step.

## Checks requested

1. **CE-only seeds unchanged** - OK. `generate_early.py:66-73` only runs with `one_final`; one game draws no random number
   (`:67` picks without RNG), and `candidates` (`:76`) is `world.missions + world.h2_missions`, the same order as the old
   `candidates +=` sequence, so per_game two-game seeds are unchanged too. `ce_golden.json` untouched; `test_ce_regression`
   only adds the two keys to `NEW_SLOT_KEYS` and asserts `(0, "")`. `test_goal_mode` proves one_final == per_game for every
   CE_SNAPSHOT case x 3 seeds and H2-only x 4 seeds (items, locations, logic probes, fill).
2. **one_final logic** - OK. Every consumer compares names against the finals (`items.py:79`, `locations.py:40`, `rules.py:22-26`,
   `goal.py:5`); `""` never equals a level, so the demoted final gets an Access item, a Complete location and `Has(Access)`.
   `goal.py` filters out `""`, so the completion rule is only the goal final. Skull rule `rules.py:39`: with `final_mission == ""`
   the demoted CE final's Complete location gets the skull rule like any other CE mission, which is sane (the location now
   exists); with CE as goal it is skipped as before. Kill checks in the demoted final's region follow its Access item.
   Launcher: `FinalIndex` returns -1 for the non-goal game (`game_progress.cpp:95`), so `OnMissionComplete` never flags it and
   `SendLocation` sends its ordinary Complete ID; the DLL gets `FINAL_MISSION:-1` (`item_handler.cpp:56`) and unlocks The Maw by
   its Access item (`translateItemToMission` accepts offset 10000 -> index 9). 40-seed test covers beatable + full accessibility.
3. **Launcher auto-send** - OK. `GameOfLocation` (`game_progress.cpp:74-82`) matches the ID scheme: CE/H2 mission, chapter, skull
   IDs in `g*100000..+99999` (H2 `200000+1000n`), kill/species/infection in `1e9+g*1e7..+9'999'999` (`kill_ids.py:18-27`,
   infection `(200+m)*1e4 < 1e7`); H3..Reach and item IDs -> nullopt. Only IDs from the slot's own `missing_locations`
   (apclientpp `apclient.hpp:1493`, set from Connected before the slot handler; updated by echo `:1589` because
   receive_own_locations is on) are sent, so another slot's or another game's locations cannot be sent. Runs only on the poll
   thread after the `m_slotConnected` check (`ap_bridge.cpp:360`); `m_inFlight` is poll-thread-only and cleared on disconnect
   (`:435`) and slot connect (`:448`), so an unechoed release is recomputed from the server's list on reconnect; a seed change
   rebinds the per-seed `GOAL:` flags. `m_progressMutex` is held only around `Decide` (no nested class mutex). A server whose
   Connected lacks `missing_locations` yields an empty set: nothing released, GOAL logic unaffected.
4. **Compatibility** - new launcher / old seed: missing `goal_mode` -> PerGame (`:111`), tested. Old (6.R) launcher / new seed:
   CE-only and per_game seeds are fine; a one_final two-game seed can never send GOAL (see m2). Not bumping
   `required_client_version` is acceptable while `h2_enabled` raises `OptionError` without `HALOAP_EXPERIMENTAL=1`
   (`generate_early.py:16`): no release seed can be one_final with two games, and one_final with one game is identical.
   Upstream launchers (<1.2.10, the `MISSION_NAME_TO_INDEX[""]` bug) are already refused by `required_client_version (1,2,10)`.
5. **QA 8.H2.6 M1 lesson** - OK. `final_mission ""` is resolved by a name loop (`game_progress.cpp:97`), never `operator[]`;
   one_final adds a mode guard before it. Test `TestOneFinal` checks `d40` is not a goal and `FINAL_MISSION:-1` when H2 is goal,
   including slot_data that still names The Maw.
6. **Test quality** - good overall (pure `Decide` tests incl. idempotence, unknown mode, bad goal_game, pre-config; apworld
   snapshot equality and multi-seed beatability). Gaps in m4/m5.

## Findings

### m1 (minor) per_game "remaining checks sent" only holds for the first-finished game
`game_progress.cpp:150` - `Decide` returns early when `sendGoal`, so the last game's remaining checks are left to the server's
`release_mode`. Scenario: host sets `release_mode: disabled` (or `enabled`, manual); CE final beaten -> all missing CE checks
are force-sent; H2 final beaten later -> GOAL only, H2's remaining checks stay unsent. The option docstring
(`mcc_options.py:223-225`) promises every finished game's checks are sent. Either also release the last game before GOAL
(server dedupes, harmless) or reword the docstring.

### m2 (minor) Old-launcher / one_final seed failure is silent and the version bump is not tracked
`__init__.py:19` (`required_client_version` unchanged) + 6.R launcher: a one_final two-game seed has the non-goal final `""`,
so the old launcher's per-game goal needs a final for every enabled game and never sends GOAL, with no warning. Acceptable now
(H2 experimental-gated), but the "bump required_client_version / killsanity_version when H2 ships" note lives only in the stage
report; `docs/PLAN.md` has no entry. Add it to the H2 ship checklist.

### m3 (minor) Forced release ignores the host's release policy and is undocumented to hosts
`ap_bridge.cpp:392-397` - per_game sends a finished game's missing locations with `LocationChecks`, which the server accepts
regardless of `release_mode`. That is the requested behaviour, but a host who disabled release will see items released anyway.
Mention it in the option docstring / player docs (it is "as if you had collected them" today, not "even if the host disabled release").

### m4 (minor) Wrong-typed `goal_mode` is guessed as per_game, contrary to the header comment
`game_progress.cpp:34-39,111` + `game_progress.h:22-23` ("Any other value than 0 / 1 is Unknown ... rather than guessed").
`"goal_mode": "one_final"` (string) or `1.0` falls back to 0 = PerGame (and the test `wt` asserts this). Scenario: a future/other
apworld emitting a non-int mode on a two-game seed would trigger per-game releases. Not reachable with this apworld
(`Choice.value` is int); make present-but-non-integer = Unknown, or fix the comment.

### m5 (minor) `test_rng_only_used_with_two_games` does not test RNG use
`test/test_goal_mode.py` - it only asserts `goal_game` values; RNG neutrality for one game is really proven by the snapshot
equality tests. Rename or assert e.g. `starting_mission` differs/aligns as expected. Also no test exercises the `FlushPending`
glue (m_inFlight dedupe of the release list); acceptable as glue, noted.

### m6 (minor) Cosmetic: generation log prints a demoted final
`generate_early.py:53` prints `final Mission: <CE final>` before the one_final demotion, so an H2-goal seed logs The Maw as final.
Move the print after `:73` or print the goal.

## Notes (no action)
- one_final draws the goal game 50/50 and uses that game's configured final; equivalent to "one final drawn from the enabled
  games' finals". The goal final needs only its own game's Access items; the other game's missions are optional pool content.
  If the user wanted the one final gated on all games' missions, that is a design change, not a defect.
- The DLL still gates a per_game CE final by "all other missions completed" (`item_handler.cpp:73-80`) while the apworld rule is
  "all other Access items" - pre-existing, unchanged by 6.G.

## Gate
Re-run by the reviewer 2026-11-24: `powershell -File tools/run-gates.ps1` -> 17/17 PASS (unit-tests, mod-build, native-tests,
apworld-tests "OK (skipped=1)", release-package and the data gates included). No files changed by the reviewer except this report.
