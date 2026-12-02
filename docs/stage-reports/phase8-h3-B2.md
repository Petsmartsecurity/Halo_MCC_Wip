# 8.H3.B2 - Halo 3 lock, completion and chapter checks (DLL + launcher) (T2, ADR-007 D5/D7)

Status: built, full gate `tools/run-gates.ps1` (SKIP_REQUIREMENTS_UPDATE=1, no -Fast) all 13 gates PASS. Nothing committed, MCC untouched, no AP connect. Opus QA pending.

## Built
- **One table.** `tools/h3/gen_shared_missions.py` -> `HaloAP_Shared/shared/h3_map.h` (11 missions with map id + cutscene flag, 24 chapter rows), gate `shared-h3map`, `tests/test_gen_h3_map.py` (literal rows, agrees with the apworld data). Row types `shared/gen3_rows.h`.
- **Rules as data** `hooks/gen3_lock_logic.h` (pure; `Traits` row = game, ODST later = another row): `MissionAccess` (keyed by id digit, QA m1 decode, final counts only other pool missions), `Evaluate`, `LoadGate` (lock flag per load, once-only win, quit-after-complete, quit pending, reset).
- **DLL** (`h3_observe.cpp`, `pipe_client.cpp`, `item_handler.*`, `module_observer.*`): lock at the `main_game_change_immediate` pre-hook. Queued path (return address) -> original called with NULL (QA M3); checkpoint/other path -> load finishes, marked locked, quit sequence via slot-3 original (tick or next MCC message, 1.5 s settle). Fail closed (D7): Unknown = every pool mission locked until `H3_FINAL:`/`H3_OFF:`. Locked load: no MISSION_LOAD/COMPLETE/CHAPTER (M2). Checks only if the launcher reported On, the load is unlocked and `MISSION_LOAD` went out for that map (a stale `m_mission` can never tag a chapter). Attach-late check (m5), reset in `ClearAnchors` (attach and detach), all hooks via the existing observer (no raw MinHook). `SendRaw` added to the observer.
- **Win path (coordinator facts):** `MISSION_COMPLETE` leaves inside the win detour, before the queued auto-advance; that change is then refused (`why=afterwin`, or `why=locked`) by NULL, same as a menu load. Armed by pool wins of an On seed only. The `revert` lines around a win are not read as deaths by anything here (note for kill/effects steps: an end-of-mission `revert ret=b22c0` precedes `won`).
- **Launcher:** `ParseMissionLoad` (`levels\solo\`, `levels\atlas\` before `levels\`), `GameProgress` H3 (tables, `H3Chapter`, `IsH3Code`, `GameOfLocation` digit 3 + kill range, goal/one_final/release over 3 games, `Wants(H3)` false until configured), `H3DllMessages` (`H3_COMPLETED:`, `H3_FINAL:`, `H3_OFF:`; CE/H2 `DllMessages` byte-identical), bridge handling of H3 complete/chapter/cutscene codes.
- **Minors:** m1 CE filter gate (`hooks/mission_select_logic.h`: skipped only when the last game button clearly names another game, unknown label keeps today's filter), m2/m3 summariser (continue booked once, erase totals by running `cnt`, shell lines vs repeats, lock/sent/late fields), m4 actor index cap 2048.

## Tests (all new behaviours)
Native `test_gen3_lock.cpp` (175: id decode, fail closed, final rule, `Evaluate` truth table by return address, event suppression, once-only win + latch, win-into-next-mission, unclassified start, reload reset, attach-late, filter gate), `test_game_progress.cpp` (+H3, 3-game goal/release), `test_pipe_protocol.cpp` (H3/ODST paths), `test_h3_observe.cpp` (cap). Python: `test_gen_h3_map`, `test_h3_observe` source wiring, `test_h3_telemetry_summary`. `ce_golden`/`h2_golden`, CE/H2 launcher vectors unchanged.

## Decisions / deviations to review
- No `h3_lock_mode` knob: block always (D5). `observe_logging=0` no longer removes the Halo 3 lock (see QA fixes).
- `H3_OFF:` is new beyond the ADR: without it a CE-only seed would lock Halo 3 forever under D7.
- Quit-after-complete refuses the next map even when unlocked (CE precedent, QA m10), not after a cutscene win: recorded as user decision D9 in ADR-007.
- Not done: Halo 3 mission-list UI filter (ADR optional step), kills, skulls, effects.

## B3 playtest checks (full list in `docs/PLAYTEST.md`, "Halo 3 lock and checks session")
1 locked mission refused before connect and after (MCC shows? R); 2 unlocked plays, CE list filter still works, H3 list shows 11; 3 MISSION_LOAD, chapters, completion in launcher/server;
4 win path: completion before the advance, auto-advance refused, what MCC shows (R); 5 **win into a locked next mission**: expect the same return to the menu, no Crows Nest load screen, check already sent;
6 non-queued locked load: quit sequence returns to the menu (R, untested `quit` mode); 7 reload x3: no ALREADY_CREATED, no stale flags; 8 summariser shows lock lines. Also watch 120_halo/Epilogue (what follows).

## QA fixes (docs/stage-reports/phase8-h3-B2-qa.md, GO-with-fixes)
- **D9** recorded in ADR-007 and above: after a first pool win the auto-advance is always refused (completion first); `TestD9AlwaysMenuAfterWin` keeps it (unlocked, locked, Epilogue, Arrival next; repeated win; cutscene win does not arm).
- **m1** the quit deadline now lives inside `LoadGate::ArmQuit` and is stored before the pending flag (`g_quitAt` is gone); `TakeQuit(now)` reads the flag, then the deadline. `TestQuitTiming` checks it is never due before 1.5 s (also attach-late).
- **m3** `observe_logging=0` keeps the Halo 3 hooks for a seed that reported On (`ObserverSpec::keepWhenLoggingOff`, `obs::ObserverWanted`); it only silences telemetry (`Send`), `SendRaw` checks are untouched. A seed with `H3_OFF:` behaves as before. FRIENDS-SETUP and PLAYTEST text updated; native `TestObserverWanted` + source tests.
- **m2** quit tried at most twice (second after 4 s) unless the engine quits itself first (a Quit change clears it); **m5** injection only after plain shell messages (not 0-4, 0xD); **m4** PLAYTEST troubleshooting for an old launcher; **m6** Halo 2 list also loses the CE filter (PLAYTEST step 2); **m7** attach-late sends no checks (PLAYTEST); **m9** ordering is now in pure logic and native-tested. m8 (items only accumulate, as CE) left as noted.
- **Quit path in B3:** PLAYTEST step 6 says plainly that `src=checkpoint` has never been seen, tells how to try it (Continue / resume) and what to report if no menu path reaches it.
