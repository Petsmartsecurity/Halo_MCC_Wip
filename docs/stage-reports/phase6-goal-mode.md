# PLAN 6.G: `goal_mode` (QUESTIONS #13)

## What changed
apworld (`mcc-ap/apworld/halo_mcc`)
- New option `goal_mode` (`per_game` = 0 default, `one_final` = 1), player docstring in `mcc_options.py`. Hidden from the template together with the
  Halo 2 options (`_H2_VISIBILITY`), since it only matters with two games.
- `generate_early.py`: both finals are still chosen by `ce_final_mission` / `h2_final_mission`. Only with `one_final`: with two games one goal game is drawn
  (`world.random.choice(["CE","H2"])`, the only RNG use, after the finals and before the starting mission); with one game that game is the goal and nothing is drawn.
  The non-goal game's final is demoted: `world.final_mission` / `h2_final_mission` = `""` and the mission is put back into `world.missions` / `h2_missions`.
  Every existing consumer (regions, rules, items, locations, goal) already treats "" as "no final", so the demoted final gets an Access item, a
  "Complete" location and an ordinary entrance rule, and the goal rule is only the goal game's final. No new code in those files.
- slot_data: `goal_mode` (0/1) and `goal_game` ("" in per_game; "CE"/"H2" in one_final). In one_final the non-goal game's `final_mission` key is "".
  A seed without `goal_mode` = per_game.
- No new IDs: every mission already has "<m> Access" (item) and "<m> Complete" (location) in the data package (`LEVEL_DATA`). Data package unchanged.

Launcher (`mcc-ap/HaloAP_launcher`)
- `game_progress.{h,cpp}`: `GoalMode {PerGame, OneFinal, Unknown}`, `GameOfLocation(id)`, `Decide(flags, missing) -> {sendGoal, release}`.
  `FinalIndex` is -1 for a game whose final is not the goal (so the DLL gets `FINAL_MISSION:-1` and unlocks it by its Access item, and its completion
  never sets a GOAL flag). `goal_mode` other than 0/1 = Unknown: no goal, no release, no DLL final (never guessed).
- `ap_bridge.cpp` `FlushPending` (poll thread, after slot connect only): the goal block now calls `Decide` with the server's missing set
  (`m_client->get_missing_locations()`), sends the release list with `LocationChecks` (dedupe through `m_inFlight`), then GOAL if `sendGoal`.
  `m_goalRequested` is already set on every final completion and on every slot connect, so a reconnect or a new seed re-evaluates.
- `pending_checks` unchanged: the existing `GOAL:<game>` flags are the "this game's final is beaten" record (persisted per seed+slot, cleared on a seed change).

## Behaviour
- per_game, two games: game A's final beaten and B not -> every location the server still lists as missing whose ID belongs to A is sent. Both beaten -> GOAL only
  (server release policy does the rest). No auto-send once GOAL is reached.
- per_game / one_final with ONE game enabled: no release, GOAL exactly as before (byte-identical `Decide` result, CE golden unchanged).
- one_final, two games: only the goal game's final sets a flag and sends GOAL; the other final is an ordinary mission with a normal "Complete" check; no release.
- Idempotence: the source of truth is the server's missing list. A reconnect asks again and sends only what the server still lacks; the same call twice with the same
  input gives the same answer; in-session duplicates are skipped by `m_inFlight` until the server echo. Nothing is sent before the slot is connected.

## ID ranges used (`GameProgress::GameOfLocation`)
- Mission / chapter / skull locations: game g owns `g*100000 .. g*100000+99999` (CE 100000..199999, H2 200000..299999; ADR-004: H2 `200000 + 1000n`).
- Kill milestone / species / infection: `1'000'000'000 + g*10'000'000 .. +9'999'999` (CE 1'010'000'000..1'019'999'999, H2 1'020'000'000..; ADR-001 Amendments A/B,
  infection block `(200 + mission)*10^4` is inside the game's block).
- g = 3..6 (H3, H4, ODST, Reach) are reserved and return "no game" until they get a `Game` enum value. Items (80000+, 90000+) are below 100000 and never locations.

## Tests
- Native: `mcc-ap/tests/test_game_progress.cpp` +3 functions (ID ownership incl. boundaries and agreement with `MilestoneId`/`InfectionId`; per_game / old seed / single game /
  one_final one game; one_final both games for each goal game, bad or missing goal_game, unknown mode, wrong type, pre-config). 134 checks, 0 failed.
- apworld: new `test/test_goal_mode.py`: CE-only `one_final` == `per_game` snapshot for every CE_SNAPSHOT case x 3 seeds (items, locations, logic probes, RNG, fill; only
  `goal_mode`/`goal_game` differ); same for H2-only; both games one_final over 40 seeds x option mixes (goal game varies, demoted final has Access + Complete, filled, beatable,
  accessibility-full via `get_all_state`); only the goal game's items win, the other game's items never do; per_game over 20 seeds; default per_game slot_data.
- `test_ce_regression.py`: the two new slot keys added to `NEW_SLOT_KEYS` and asserted `(0, "")`. `ce_golden.json` is untouched and passes.

## Gate
`powershell -File tools/run-gates.ps1`: all 17 gates PASS (unit-tests, mod-build, native-tests, apworld-tests included; release-package PASS on the existing dist).

## Open risks
- An older launcher (before 6.G) reading a `one_final` two-game seed: the non-goal final key is "" (no goal for that game), so it can never send GOAL early, but it would
  also never send GOAL for the real goal. Halo 2 is experimental-only and not in release seeds, so no shipped seed exists; `required_client_version` / `killsanity_version`
  were NOT bumped on purpose (that would change CE-only golden slot_data and force friends to re-download). Bump both when Halo 2 ships.
- Auto-send relies on `get_missing_locations()` being current. apclientpp updates it from the server echo (`receive_own_locations` is on) and RoomUpdate, so a location
  checked by another player's release is not resent.
- A game's remaining checks are sent only while another enabled game is unfinished; if the launcher dies between the final and the flush the flag is persisted and
  the release is redone on the next connect, but once every game is finished only GOAL is sent (server release policy covers the rest, as specified).
- Not exercised against a live server (no real-slot Connect allowed); the logic is covered by the pure tests, the AP network call is the one existing `LocationChecks`.
- T2 QA (Opus) still to run on the diff.
