# QA 8.H3.B2 - Halo 3 lock, completion and chapter checks (DLL + launcher)

Reviewer: Opus T2, 2026-12-02. Read-only; MCC not launched; no source edited. Scope: working-tree diff + untracked B2 files.
Re-verified: Ghidra `halo3` decompile of 0x12e584 (queued path) and 0x12e6d8 (`change_immediate`); telemetry `haloap_telemetry_20261202-005128.jsonl`
(7 `change` lines, all `src=queue`: the checkpoint/other path has never been seen); CE quit (`shell_command.cpp:40-70`); launcher state push (`ap_bridge.cpp:20-36,75-98,594`).
Tests run: `run-gates.ps1 -Fast` (SKIP_REQUIREMENTS_UPDATE=1) all PASS incl. `generated` (10 files, `shared-h3map`) and `apworld-tests`; `build-native-tests.ps1` OK,
`test_gen3_lock` 175/0, `test_game_progress` 291/0, `test_pipe_protocol` 190/0, `test_h3_observe` 53/0.

## Confirmed (V)
- **Block, no escape hatch (D5):** no `h3_lock_mode`; `Evaluate` (`gen3_lock_logic.h:165-182`) gives Null on the queued path and QuitAfterLoad elsewhere. Only `observe_logging=0` removes the lock (see m3).
- **NULL on the queued path is safe (M3):** 0x12e584 is `void`, calls `FUN_18012e6d8(puVar3)` and ignores the result; it passes NULL itself when `DAT_1821a159f` is set.
  With a host present, NULL goes to `FUN_180009c88(0,0)` (host event 10) and skips the load; nothing reads the result. Menu loads also use this path
  (`change src=queue ret=12e6c3`, 0x12e6be+5), so a menu pick of a locked mission is nulled, not quit. What MCC shows stays R (PLAYTEST step 1).
- **No events from a locked load (M2):** `OnStart` sets the lock flag inside the change (start is called from `change_immediate`), MISSION_LOAD/COMPLETE/CHAPTER
  all check `Suppressed()`, `SeedOn()` and `g_sentMap == map` (`h3_observe.cpp:367,459,483`). Kills are not built yet. Nothing can be earned during the 1.5 s settle.
- **Fail closed (D7):** `Allowed` returns false for pool missions while `Report::Unknown`; Arrival/Epilogue are never locked. The launcher sends nothing before Configure
  and `H3_OFF:` for CE-only, H2-only and old seeds (`game_progress.cpp` `H3DllMessages`; tests at `test_game_progress.cpp:347-358`). `Wants(H3)` is false before
  config and H3 is kept out of `m_early`. `MissionAccess` lives outside the module and `LoadGate` is reset in `ClearAnchors` on attach and detach, so it survives reloads.
- Once-only: the engine byte decides, our latch is the fallback, Restart re-arms it, and the AP side ignores repeats. Chapters B+10+k agree with B1
  (`h3_map.h`, Storm idx 1 excluded, `test_gen_h3_map` vs the apworld). `ParseMissionLoad` checks the specific markers first. `GameOfLocation` handles digit 3 and the kill range.
  Releasing for CE+H3 and H2+H3 is tested (m9). CE/H2 `DllMessages` and the goldens are unchanged.

## Blocker / Major
None in code.

## User decision needed (report plainly) - U1 the win path ALWAYS refuses the auto-advance
`LoadGate::OnWon` arms `m_afterWin` on every first win of a pool mission in an On seed (`gen3_lock_logic.h:224-229`). `Evaluate` then nulls the next *queued*
change whatever it is: locked (`why=locked`), unlocked (`why=afterwin`) or the cutscene Epilogue after 120_halo (`why=afterwin`, `gen3_lock_logic.h:180`;
tested at `test_gen3_lock.cpp:185-193,374-380`). So after winning Sierra 117 with Crows Nest unlocked, the player is still sent back to the MCC menu, and
Epilogue never auto-plays after Halo. Winning Arrival does not arm it. The completion is sent first, inside the win detour (before the advance), so no check is lost.
This matches CE (`g_quitAfterComplete` always replaces the next "load next mission", `shell_command.cpp:43-53`) and ODST plan item 9. It is written in the
B2 report ("Decisions"), PLAYTEST step 4 and test comments, but the ADR as-built (line 39) only says "locked next mission or quit-after-complete". QA B0 m10 asked to
**confirm with the user**, and ADR D5 records no answer. Ask: keep "always back to menu after a win" (CE parity), or refuse only a locked next mission
(a one-line change: drop the `afterWin` branch and let `Evaluate`'s lock rule decide)? Record the answer as D9.

## Minor
- m1 Race: `OnStart` sets `m_quitPending` before `g_quitAt` is stored (`h3_observe.cpp:367-368`; same at 663 after `OnAttachLate`). The worker tick can read the stale/0 `g_quitAt` and inject at once, inside `change_immediate`. Set the deadline before the pending flag (or have `OnStart` return the deadline).
- m2 QuitAfterLoad path is untested in game (telemetry shows only `src=queue`). It injects from the worker thread (research: slot 3 = lock-free SLIST push, H) or after the original message in the shell detour (`:537`); CE replaces the message instead. If the pump ignores it, `TakeQuit` has already fired: no retry and no log of "still in mission" (checks stay suppressed). B3 step 6 must report it; consider one retry.
- m3 `observe_logging=0` silently removes the lock AND every H3 check for an `h3_enabled` seed. Documented only; the launcher should warn when the seed has H3 on and observe is off.
- m4 No version gate: an older launcher never sends `H3_FINAL:`/`H3_OFF:`, so every H3 pool mission stays locked (fail-closed, correct). The only hint is `[h3] blocked ... (unreported)`; mention it in PLAYTEST troubleshooting.
- m5 `ShellMayInject` allows injection after msg 2/3/4 (exit request/revert/restart). Restrict it to plain messages, or rely on the tick only.
- m6 The CE filter gate (QA m1) also turns the filter off on Halo 2's list now (`IsNonCeGameLabel` "HALO 2"). This is an improvement, but CE/H2 behaviour changes: add it to PLAYTEST step 2.
- m7 Attach-late with the mission allowed sends no MISSION_LOAD, so a mission continued that way gives no checks until the next load. Documented in code; add it to PLAYTEST.
- m8 Access items in `MissionAccess` only accumulate (no reset when the launcher re-sends). Same as CE ItemHandler; fine while there is one launcher per MCC session.
- m9 `test_h3_observe.py` wiring tests are source greps. The gating rules themselves are well covered by pure native tests; the detour order (flag before deadline, m1) is not.

## Verdict
**GO-with-fixes.** Fix m1 (two-line reorder) before packaging. Put U1 to the user before B3; whichever way they answer, record it as D9 in ADR-007.
m2-m7 in PLAYTEST/notes for B3. Nothing blocks the B3 playtest once m1 is fixed.
