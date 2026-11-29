# QA 8.FX F3a: Halo 2 effects, wiring + HaloScript cells (T2 Opus review)

Scope: working-tree diff (20 files) plus 4 new files (`effect_commands.json`, `check_effect_commands.py`, `test_h2_effect_commands.py`, F3a report). Nothing was run in MCC and no source was edited.
Run: repo unittest 202 OK; apworld 215 OK (1 skip); native-tests build+run OK (effects 1056 checks); `build-mod.ps1` OK (DLL compiles);
`h2-effect-commands` 0 problems / 11 entries; `check_hooks` 0 errors (68 sigs, `kFreeListFromShellStringCmd` -> 0x1ab0400). Gate mutation on a scratch copy
(`object_set_shield_stun (players)`, `physics_set_gravity 0.4 1`) fails with both errors.
**Re-verified in Ghidra (V):**
- 0x3ae20 pops 0x1ab0400, strdups, pushes 0x1ab03f0, and silently drops the line when the pool is empty.
- Pump 0x3a3c0: `HS: ` -> 0x6e17c0(str+4, 1), then frees and pushes the node back to 0x1ab0400. The depth check reads the right list.
- 0x6a6320 = `G+8 == 1 && (char)G[0x2C8]` with G = 0xe80a78 (= `kGlobalsFromDifficulty`), so the byte read and the global are right.
- 0x7068d0 = `game_state_malloc("game time globals")` -> 0x15fe008 (= `kTimeFromGameTime`), so a revert restores the tick.
- 0x93fde0 (unit_set_current_vitality) clamps to max, so Medkit 9999 is safe. 0x6e17c0 cuts at `;` and sends a line starting with `(` to the compiler (`begin` is still R, check 3).

## Blocker
None.

## Major
**M1 Quit or resume during Invulnerable leaves the player permanently invulnerable (QA E0 M1 is only closed inside one mission instance).**
Leaving the mission (shell 2/0xD at `h2_observe.cpp:476`, or complete at `:434`) sets `g_game = None`, and the next `Tick` calls `VoidTimers` (`effect_queue.h:173`).
For H2, `VoidTimers` defers only the state-group undo (`effect_queue.h:259`). It also clears `m_touched` / `m_revert` (`:266`), and every `EffectsSetH2InMission` resets the TickWatch (`effects.cpp:75`).
A checkpoint (or Save and Quit) taken during the 20 s window keeps the 0x80 damage flag in the saved object datum (QA E0 M1). MCC "Resume" is then `game_start kind=load`.
On that load the tick-back detector was reset and no msg 3 is sent. Nothing posts `object_can_take_damage` in the new mission instance, and no periodic fallback exists for this group.
Gravity is covered inside one session (state-group cleanup + re-assert). It is still stuck after an MCC restart.
"Datums are new per mission" holds for complete -> next map. It does not hold for a restored save of the same map.
Fix: in `VoidTimers`, also defer the H2 undo of the `invulnerable` group (one cleanup after the next H2 settle, like gravity). Accept the m5 trade-off at mission start.
Write the MCC-restart residual (both groups) into the ADR amendment and the option text. Add a runtime check: "Invulnerable, wait for a checkpoint, Save and Quit, Resume: damage works".

## Minor
- m1 `OnRevert` never trims `m_touched` (`effect_queue.h:128-137`): every later revert in the mission re-posts `(object_can_take_damage (players))`, which can clear scripted protection long after the 20 s window. Document it in the option text and the m5 note, or limit it to reverts within N s of the apply.
- m2 Unload race (m7): low risk. A normal unload is preceded by 2/0xD/complete, which take `g_mutex` (`effects.cpp:74`), so no post is in flight. The worst case needs an unload with no teardown message inside a ~µs window, and then it only self-deadlocks if halo2's DllMain detach calls a hooked function. The `Pin` comment "no lock of ours held" (`module_observer.h:25`) is now false for the post path: fix it, or pin and post outside `g_mutex`.
- m3 `H2EngineReady` (`h2_observe.cpp:683`) does not require `g_tickVar`. Without the tick anchor, death reverts go unseen and Invulnerable has no fallback, so hold timed H2 cells when tick is missing.
- m4 `observe_logging=0` silently disables H2 effects: items wait forever, which is acceptable. FRIENDS-SETUP.md:89, COOP-H2.md:59 and PLAYTEST.md:58 still describe it as "logging only", so add one sentence there and in the EffectItems text.
- m5 Under `coopHold`, `Tick` returns before dispatch, so no `[effects]` line ever says the hold is active (the F3a check "'H2 post held' absent" proves nothing). Print a one-time "held: Halo 2 co-op" line.
- m6 `sim` is read as a byte (`h2_observe.cpp:262`) but 0x6a6420 compares an int. It is only logged, but log it as int32 so check 7 sees the real value.
- m7 The H2 game-thread detours (game_start, complete, shell 2/0xD) now block on `g_mutex`, which the worker holds across printf and pipe sends. A console in QuickEdit selection can stall the H2 game thread (same as CE; new for H2).
- m8 The pending loop's `continue` on `GroupBlockedOnMap` is fine. A budget-failed Apply that replaced a running same-group timer erases it (`Failed`) and leaves the old effect with no undo until the retry posts. This was pre-existing; the 2-per-tick budget makes it more frequent.
- m9 Shields Down: the stun converts its argument with 0x706710 (seconds to ticks, H), so `5` = 5 s. `begin` through the console and the parity are runtime check 3. Traps are acked before the post, so a failed `begin` loses the trap silently.

## Checked OK
- Post path: anchor plus RIP `lea` at +0xA, 16-alignment, depth >= 16 checked twice (`H2CanPost` + `CallShellStringCmd` under SEH), at most 2 posts per tick, and checks before the trap ack. A failed post means no ack and a 2 s retry.
- In-mission: `IsMissionStart` (mode 1 + 15 codes; main menu mode 3 and MP clear). The flag is cleared before the original in complete and on shell 2/0xD. `ClearAnchors` -> `EffectsOnH2Gone` runs before the next attach (lesson 2026-11-29).
- CE path is equivalent: `g_game` is Ce/None, and the new cross-game check never fires CE-only. `ce_golden` is untouched.
- Co-op hold is fail-closed (unreadable globals or anchor missing = hold) and evaluated before `Tick`, so applies, undos and re-asserts are all held.
- Revert detection: pause = same tick; a `map_reset` / restart false positive is wiped by `OnMissionLoad` -> `VoidTimers` before the settle (lock order verified); tick wrap ~2 years.
  The msg 3 path posting early is backed up by tick-back. 01b/04b block gravity apply, undo, cleanup, revert and re-assert.
- Cells: types match +0x38/+0x3A (objlist 0x1F for `(players)`, object 0x32 via `list_get`, unit 0x33 via `unit` cast); begin/unit flags 2 recorded.
  `EFFECT_SUPPORT` H2 = exactly the four ids; CE+H2 and H2-only seeds get the intersection; ids test is per game.

## Verdict: GO-with-fixes
Fix M1 before the F4 playtest (small: one condition in `VoidTimers` plus a test), and m3/m5 alongside it. m2 (comment), m4 (docs) and m6 can ride along. The rest are notes.
