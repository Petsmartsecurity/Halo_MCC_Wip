# QA: Item effects phase A (2026-11-24)

Scope: mcc-ap 2dddd24 (DLL effects, launcher cursor, apworld) and halo-ap 1505b1c (ADR-005, gate `effect-commands`, playtest seed).
Method: own halo1.dll reads (Ghidra `re-projects/halo1`, `-noanalysis -readOnly`; raw bytes `rb`), code review, apworld tests, native tests rebuilt in scratch,
an adversarial queue test and gate mutations in scratch (`...\scratchpad\qafx`). No game run, no MCC writes, no repo edits besides this file.

**Verdict: GO for a supervised in-game effects test session** on the throwaway `Effects` slot, with the added checklist items at the end.
No blocker. Four Majors are correctness/robustness gaps the session should observe or that are cheap to fix first (M3 is the one I would fix before the session).

## Verified (V = decompile/bytes)
| Claim | Result | Evidence |
|---|---|---|
| slot 9 = 0x955c0 is a lock-free post | V | `InterlockedPopEntrySList(+0x440)`; if NULL it returns silently; node+0x18=0xFFFFFFFF, +0x1c=1, `_strdup`, `InterlockedPushEntrySList(+0x430)`. Only data refs (vtables 0x17f15c0, 0x3c17450); no direct callers in halo1. |
| HS line processed by pump on frame thread | V | pump 0x94590 `default:` -> `strncmp "HS: "` -> 0xb21470; pump called first in 0x96480 (per-frame). |
| Invalid command | V | 0xb21470: compile fails (`-1`) -> 0xb20cdc console print, no crash; >=0x400 chars rejected. Compiled but hs runtime down (`*DAT_181c403b0==0`) -> 0xacad70 returns -1 **silently**. |
| Argument types (entry +0x30 = count, +0x32 = type list; used by every evaluator via `acc870(..., entry+0x30, entry+0x32)`) | V, all match | `players` () -> 0x17 object_list; `list_get` (0x17, 7 short) -> 0x25 object; `unit` (cast parser 0xbf8194 parses 1 arg as 0x25) -> 0x26 unit; `object_set_shield` (0x25, 6 real); `unit_set_current_vitality` (0x26, 6, 6); `physics_set_gravity` (6); `game_speed` (6); `physics_constants_reset` (). Globals `cheat_deathless_player` / `cheat_infinite_ammo`: type 5 boolean at 0x1c421a8 / 0x1c421aa. |
| Dead / no player | V safe | `(players)` empty -> `list_get` -1; 0xc57e94 and 0xc58540 both return on handle -1; 0xc58540 also refuses dead (`+0xF6 & 4`). |
| `physics_constants_reset` restores exactly | V | 0xb19e48 bytes `48 8b 05 .. c7 00 c9 a5 69 3b`: writes 0x3b69a5c9 (0.0035652) = the init value (0xbc0a4c) = `physics_set_gravity 1.0` (const 0x194f020 = 0.0035652). |
| `game_speed` does not leak into the next map | V | game-time init 0xab0744 sets +0x18 = 1.0f on every new map (5 map-load callers). |
| Values non-lethal | mostly | see M1, m4 (gravity and fall damage). |

## Blocker
None.

## Major
**M1. Gravity and game speed live in game state: a checkpoint taken during the effect brings it back permanently after a revert.** (H, strong)
Both globals are allocated by the bump allocator 0xacd75c (base `DAT_182b259c0`, 0xaae97c game init): `DAT_182ea87a8` (gravity, 0xbc0a4c) and `DAT_182e9fd68` (game time, speed at +0x18, 0xab06e4).
CE checkpoints save and restore that block. Sequence: Slow Motion / Heavy / Moon Gravity active, auto-checkpoint, timer undo, death -> revert restores 0.5 speed or 2.0/0.4 gravity with no timer left;
it stays for the rest of the mission (speed resets on the next map, V; gravity has no per-map reset found, so it may carry into the next mission if the engine object survives, R).
The ADR only covers the opposite direction ("lost on revert"). Cheat flags are in .data (0x1c421a8), not game state, so they are unaffected.
Fix: after the settle on every mission entry post `(game_speed 1)` and `(physics_constants_reset)` unconditionally, and while no timer of the `speed` / `gravity` group is active re-post the group's undo every ~20 s (idempotent, no gap accounting). Test in game (checklist 2).

**M2. "Recharged Shields" probably gives a huge overshield, not a refill.** (V arithmetic, H field meaning)
0xc57e94 bytes: `shield_frac(+0xD4) = min(max(arg,0),1.0) * [+0xCC]`. In 0xc58540 the same +0xCC is the divisor for an absolute shield value, i.e. the absolute max shield (cyborg: 75).
So `(object_set_shield P 1)` likely writes 75.0 into a 0..1(3 with overshield) fraction. Non-lethal (a big buff), but not what item 81002 says. `0` (Shields Down) is exact.
Fix: confirm in game first (checklist 1). If confirmed: `(object_set_shield P <1/max_shield>)` with the map-verified max (0.01333 for 75), or move 81002 to phase B (native write). Same caution for any future `object_set_shield` value other than 0.

**M3. Engine teardown / halo1 unload race: the post can touch freed memory or unloaded code.**
`EffectsTick` runs 20 times (2 s) between the worker's halo1-module / engine-object checks (dllmain 518-524), and posts after releasing `g_mutex` (effects.cpp 329-335).
(a) 0xD teardown on the game thread between the gate decision and `original(engine, buf)`: SList push into an engine object being torn down.
(b) halo1.dll unloaded without a preceding 0xD (crash-quit path, MCC changing game): `*g_engineGlobal` reads unloaded .data and the MinHook trampoline jumps into unloaded code -> MCC crash.
`UninstallShellLevelLoadHook` nulls `g_original`/`g_engineGlobal`, but only on the worker's 2 s check. Low probability (needs a pending or expiring effect in that window), consequence is a game crash.
Fix (small): hold `g_mutex` across `PostHaloScript` (the 0xD detour already calls `EffectsSetInMission(false)` before the original, so teardown then waits for an in-flight post);
in `PostHaloScript` require `GetModuleHandleA("halo1.dll") == module captured at install` and `*g_engineGlobal == engine captured at install`.

**M4. Exactly-once breaks when an ack is lost; the gap is wider than "a crash between applied and ack".**
`EFFECT_APPLIED` is sent only if `pipe->IsConnected()` at apply time (effects.cpp 333); a later re-send of that index is a `Duplicate` and is silently ignored (effects.cpp 312; reproduced in scratch `adv.cpp` case 1).
The item stays in flight in `haloap_effects_*.txt`; the next MCC run (fresh DLL) applies it again. Triggers: launcher closed or crashed while MCC keeps running and the DLL drains its queue; `SendAsync` dropping a line.
Also: the launcher replays in-flight items only once (main.cpp 284, first DLL connect), not on a DLL re-HELLO, so the comment "on every (re)connect" is not true.
Fix: the DLL keeps an `applied` index set; a Duplicate of an applied index re-sends `EFFECT_APPLIED`; on pipe (re)connect the DLL re-sends acks for applied-but-unacked indices; the launcher replays in-flight on HELLO too.

## Minor
- **m1. Acked as applied when nothing happened.** `EFFECT_APPLIED` is sent even when `PostHaloScript` returns false (`POST FAILED`), when slot 9's free pool is empty (0x955c0 drops silently), when the hs runtime is not up (0xacad70 -1), or for a Medkit on a dead unit. Good items can be lost silently. Fix: no ack on `!ok` (re-queue); phase B: read `*DAT_181c403b0` and the player unit before applying.
- **m2. Failed undo is not retried.** An `Undo`/`Cleanup` with `!ok` is dropped; deathless or infinite ammo could stay on. Fix: put it back into `m_cleanup` on failure.
- **m3. Queue full -> `EFFECT_SKIPPED` -> launcher drops the item forever.** Contradicts "held, never dropped" (QUESTIONS #15). Reachable on a first connect with >64 unapplied effects. Fix: answer nothing on Full (launcher keeps it in flight) or raise the cap; skip only unknown ids.
- **m4. "Traps never kill you by themselves" is not guaranteed for gravity.** Heavy Gravity (2x) raises impact speed from any drop by ~1.4x; Moon Gravity ending in mid-air after a 2.5x jump gives a fall at ~1.6x normal landing speed. CE fall damage can kill. Fix: word the option text as "rarely lethal", or undo gravity only when grounded (phase B), or cap Moon Gravity at 0.6.
- **m5. Gate `effect-commands` checks names only.** Scratch mutations: wrong arity/type `(object_set_shield (unit ...) 1 2 3)`, `(set cheat_infinite_ammo 0.5)`, unbalanced `(game_speed 0.5`, and lethal `(unit_kill ...)` all PASS; renamed function and renamed global FAIL (good). Fix: read count/type list at entry +0x30/+0x32 and the global type, type-check literals and nested return types, check paren balance, keep a deny list (`unit_kill`, `damage_*`, `cheat_teleport*`, `game_revert`, `player_enable_input`).
- **m6. Paused game: wall-clock timers.** Timers and the 10 s gap run in real time; HS threads do not run while paused, so an apply and its undo posted during a pause both execute at unpause (0 s effect). Intro cinematics (a10) also burn timed effects. Accept for phase A; note in PLAYTEST.
- **m7. Settle is measured from BeginMissionLoad, not from "player exists".** A long load can eat the 8 s/15 s; whether the pump runs during the loading screen is R. See m1 for the silent loss. Phase B gate fixes it.
- **m8. No client-version gate for effect seeds.** An older launcher treats 81xxx as ordinary items (`ITEM_RECIVED`), the DLL ignores them: benign but silent. Consider bumping the required client / a `slot_data` version key when the option is on.

## Nit
- n1. Telemetry writes an `effect` line even for a duplicate ack (`known == false`); skip it.
- n2. `m_sendToDll` (blocking pipe write, `m_sendMutex`) runs under `m_effectMutex`; not a deadlock today (no reverse order found) but contradicts the "leaf lock" comment.
- n3. Medkit (`... 9999 9999`) clamps an active overshield down to 1.0; Shields Down writes the fraction directly, so recharge starts without the depletion delay (trap is mild).
- n4. ADR-005 decision 4 / effect_cursor.h say in-flight items are re-sent "on every DLL connect": only once per launcher run (M4).
- n5. `cheat_infinite_ammo`: whether it also applies to AI is R (readers 0xafbe54, 0xb0a268, 0xb77628 not checked for a player test).

## Areas checked and OK
- Thread safety of the post itself: SList push/pop are interlocked (x64 sequence-counted, ABA-safe); `_strdup` and the pump's `free` are the same CRT; evaluation is on the frame thread. Calling the saved trampoline (not `vtable[9]`) avoids fake `SHELL_LEVEL_LOAD` lines.
- `(unit (list_get (players) 0))` parses as written; `set` is a special form (parser 0xbf7698); command texts start with `(` so the console wrapper (0xb21278) passes them through unchanged.
- Queue: in-mission set at BeginMissionLoad, cleared at 0xD (before the original), mission complete, locked-mission quit and halo1 unload; held forever when never in a mission (scratch case 5); deferred undo posted 8 s into the next mission (case 4); no undo posted outside a mission; group replace; order kept except traps during their settle.
- Launcher cursor: AP `NetworkItem.index` (position in the slot's ReceivedItems, stable across reconnects); replays `<= cursor` filtered; items received before the DLL connects are kept in flight and replayed at DLL connect; new seed/slot = new file (FNV of seed+slot); tmp+rename save; torn file never re-opens an index; index -1 ignored.
- apworld: option off draws no random number and the 78 old golden cases are byte-identical; `test_effects` + `test_ce_regression`: 19 tests OK. Effect ids 81001..81105 do not collide with filler 1, skulls 90001..90023, Access 100000+/200000+ (kill checks are locations, 1e9+). Never progression; replaces filler only; trap draw `random()*100 < pct` gives exact 0/100 extremes; data package only grows (names in the static table regardless of the option); `slot_data.effect_items` 0/1, CE off -> 0.
- Native: `test_effects` 173/0 and `test_effect_cursor` 43/0 rebuilt in scratch; gate `effect-commands` PASS on the real table.

## Add to the PLAYTEST effects checklist (before calling the session done)
1. Recharged Shields at full shield and at half: does the shield bar overflow / become near-invulnerable (M2)?
2. During Slow Motion or Heavy Gravity, wait for a checkpoint, let the timer end, then die/revert: does the effect come back and stay (M1)? Then quit and start another mission: gravity normal?
3. Quit to the MCC menu while a timed effect runs; restart the mission: undo appears ~8 s in, nothing posted in the menu, no crash (M3).
4. Close the launcher while effects are still queued in the DLL, let one apply, restart everything: does it apply twice (M4)?
5. Pause for 20 s during Invulnerable; note whether the effect is gone at unpause (m6).
