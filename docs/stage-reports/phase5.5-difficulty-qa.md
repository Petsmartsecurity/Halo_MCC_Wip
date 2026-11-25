# QA: PLAN 5.5 difficulty in telemetry (T2)

Reviewed: fork `436c23e` (mcc-ap), root `0e16b2d`, report `phase5.5-difficulty.md`. Read-only against halo1.dll
(build 2025.08.16.178512.1, opened `rb`; Ghidra project queried `-readOnly`). Gates: all 21 PASS. `reachability.py`
re-run on the committed logs: output byte-identical; `--difficulty legendary` gives 1839 `untested` (no Legendary logs).

## Verdict
- **Playtest: GO after the M1 one-line fix** (or GO as-is only if the first `mission_load` of every session is treated as unlabeled when the logs come back).
- **Friends release: NO-GO until M1 is fixed.** Friends play Heroic/Legendary without saying so; the label as built is wrong exactly when the difficulty changes.

## Verified (static, read-only)
- Signature `48 8B 05 ? ? ? ? 41 0F B7 F9 0F B7 88 58 01 00 00 ...`: 1 hit, RVA 0xbe0e65. RIP operand resolves to RVA 0x2d91330 (`.data`, inside SizeOfImage 0x3d82000). The pointer is stored at one site only (0xaae996). The DLL's bounds check and `__try` read are correct and never write.
- `+0x158` holds the difficulty short. Two code paths write it: 0xacdb5f (inside 0xacdad0, the savegame/core-load path) and a setter at 0xaafc14 that nothing calls.
- Value meanings 0..3: I tried to disprove them and could not. BeginMissionLoad (0x66df0) guards with `(ushort)p4 < 4` before storing the pending difficulty. encounter_place splits the values 0/1 | 2 | 3. Every engine setter of the pending value uses the same `< 4` guard. The names stay H until a Heroic/Legendary log is seen (as the report says).

## Major
**M1. The CE read happens before the load and returns the previous game's difficulty.** `HaloAP_DLL/hooks/mission_load.cpp:141-151`.
- BeginMissionLoad does not load the map. It stores `p4` into the pending-difficulty global 0x1b7b914 (0x670ca). It then calls 0xac3374, which only copies the map path to 0x2b23745 and sets the change-pending flag 0x2b23744.
- The game's main frame does the load later: 0xac29c0 -> 0xac2830 -> main_game_change 0xac4c80, the only caller of 0xac4c80. That function reads 0x1b7b914 into the new game options (`local_1dd0`, options +0x148, which lines up with globals +0x158) and then initializes the new map (0xac4ba0 -> 0xac49b8).
- So when the original returns, `globals+0x158` still holds the previous map's value. On the first load of a session it holds whatever the block held at start (probably 0, logged as `easy`).
- Scenario A: a friend plays a30 on Normal, then starts a50 on Legendary. a50 is logged `normal`. `kill_basis.py` takes the max of complete Normal runs, so a Legendary count raises the Normal `basis`, and milestones can become unreachable on Normal after the next regeneration.
- Scenario B: the first Normal mission of every session is logged `easy` and drops out of the Normal fold.
- Fix (one line, no signature needed): log `p4`, which is the value the engine itself uses: `uint16_t d = (uint16_t)p4; diff = d < 4 ? d : -1`. Or read 0x1b7b914. With `p4`, MISSION_LOAD can go back to being sent BEFORE the original, which removes the ordering change completely. Keep the globals read only as a cross-check, if at all.
- After the fix, update the difficulty.h comment, the stage report "Where the value lives" and R(2), and the PLAN 5.5 line.

## Ordering change (MISSION_LOAD now after the original): no defect found
- No consumer depends on the order:
  - KillTracker reset/dedupe: `ap_bridge.cpp:255-259`
  - `m_mission` tagging: `ap_bridge.cpp:250`
  - telemetry `gen`: `telemetry_log.cpp:107`
  - CHAPTER lookup: `ap_bridge.cpp:287-301`
  - pending checks / `SendLocation`, game_progress (only MISSION_COMPLETE)
  - effects: the launcher keys nothing on MISSION_LOAD. In the DLL, `SetInMission`/`EffectsSetInMission(true)` are still set before the original (`mission_load.cpp:128-129`)
  - locked-mission quit flag: still after the send
- The new map loads only in the main frame after BeginMissionLoad returns, so kills, swarm deaths, chapter titles or skulls of the NEW load cannot come before its MISSION_LOAD. The kill hook (`kill_hook.cpp`) has no in-mission gate.
- Events sent while the original runs come from the previous map. They are now tagged with the previous run and gen, which is more accurate than before. Any teardown erases happen in main_game_change, which is after MISSION_LOAD under either ordering.
- A revert or restart resets the per-run count the same way as before. H2 shell coalescing is a separate path and is unaffected.
- With the M1 fix (send before the original), all of this goes back to the old behavior anyway.

## minor
- **m1** `tools/h1/difficulty.py:26-30` with `tools/h1/reachability.py:76-86`. In one file, a Normal run whose pipe dropped (a second HELLO) followed by a run on another difficulty: filtering removes the later events. The drop then looks like the log's last word, so the mission becomes partial data instead of `untested`. This needs a reconnect and a difficulty switch in the same launcher session. Fix: decide `pending_drop` on the unfiltered stream, or document the rule.
- **m2** `HaloAP_Shared/shared/difficulty.h:49` uses `ParseDiffToken` with `rfind`. On an H2 `game_start` line, a `wpath=` value containing ` diff=` would be parsed instead of the real field. This is theoretical, and the H2 `diff=` values (game_difficulty_get_real +0x2C6) parse correctly.
- **m3** The stage report says "nothing else depended on the order". That is true, but the stated reason for moving the send (fresh globals) does not hold (M1).

## Checked and fine
- The Python folding: no field means Normal; `basis`/`swarm_basis` use the Normal group only; `by_difficulty` uses complete runs only; runs carry `difficulty` only when logged; the committed `kill_basis.json`/`reachability.json` numbers are unchanged (gates plus a re-run).
- `TelemetryLog::MissionLoad`/`H2` field emission (unknown value = raw number, unreadable = no field) and its tests.
- An old DLL works with the new launcher (`ParseDiffToken` returns -1, so no field is written).
