# PLAN 8.FX F3a: Halo 2 effects, wiring + HaloScript cells (T2, Opus QA next)

Scope: H2 HaloScript cells 81001 / 81011 / 81013 / 81101 only (no H2 skulls or natives: F3b). Spec: ADR-006 (amendment 2026-11-29), QA `phase8-h2-E0-qa.md`. Nothing committed.

## Built
- Post (QA M2, m6, m7): `shell_string_cmd` 0x3ae20 anchor (`kShellStringCmdPattern`, unique) + free list from its RIP `lea` (0x1ab0400, `.data`, 16-aligned). `H2PostHaloScript`: pin + SEH, `QueryDepthSList >= 16` else no post (no ack, 2 s retry), <= 2 posts per tick, never outside the in-mission gate. Anchors/symbols in `check_hooks` SPECS + `data/halo2/h2_symbols.json`.
- In mission: `DetourGameStart` (mode 1 + one of the 15 codes) sets, `complete`, shell 2/0xD and a non-campaign start clear; `ClearAnchors` (module forgotten, before any new hook exists: lesson 2026-11-29) clears the H2 state. `g_game` replaces the CE bool; each game clears only its own report.
- Co-op (M3): `coopHold = G+0x2C8 != 0 || globals unreadable`; `sim=` `coop=` logged at game_start and complete. `sim` is never a gate.
- Revert (M1): "game time globals" is a game_state_malloc block (Ghidra 0x7068d0), so a revert restores an earlier tick. `TickWatch` (tick backwards) + shell msg 3/4 -> `OnRevert`: after 2 s the undo of every H2 timed effect applied in this mission instance is re-posted once. Gravity also keeps the CE periodic re-assert and deferred reset (fallback if the tick check is wrong). 01b / 04b: no gravity apply, undo, cleanup or re-assert (m8).
- H2 mission change drops timers with no undo (research 2.4), except the gravity state group.
- Cells: Medkit (same text as CE, player 0), Invulnerable `object_cannot_take_damage (players)` (option text notes m4/m5), Moon Gravity 0.4, Shields Down = `(begin shield 0 + stun 5)` (m9: the stun is required for parity with CE; `begin` compile is R). Medkit and Shields Down take one object: player 0 only.
- Gate `h2-effect-commands` (+0x38/+0x3A, flags recorded: begin/unit = 2, rejects stub evaluators and `set`), baseline `data/halo2/effect_commands.json`. `EFFECT_SUPPORT` gets "H2" for the four ids; a CE+H2 or H2-only seed gets exactly those; CE-only unchanged (ce_golden untouched).

## Tests
Native: `test_effects.cpp` (H2 dispatch, per-game timers, 01b/04b hold + cleanup, revert once / twice / mission change / failed post / co-op), `test_h2_observe.cpp` (depth, budget, HS line, co-op, mission start, TickWatch). Python: `test_h2_effect_commands.py` (gate mutations, codes == missions.json), apworld `test_effects.py` updated.

## Runtime checks (user playtest)
Solo: 1 Medkit while hurt (no compile error line); 2 Invulnerable: grenade/melee/fall no damage, kill volumes, undo after 20 s; 3 console accepts `begin` (Shields Down: shield 0 + no recharge ~5 s); 4 Moon Gravity 30 s + reset, and none in Cairo / The Oracle (log "held"); 5 die after a checkpoint taken during Invulnerable / Moon Gravity: log "checkpoint revert seen (tick went back)" and the effect is gone ~2 s later; also try menu Revert (msg 3); 6 `[effects]` line "Halo 2 mission live: <code>" after each load, none at the main menu; 7 return to the MCC menu and start CE / H2 again: effects still work (no stale flag).
Co-op (two machines, both logs): `sim=` / `coop=1` at game_start on both; no effect applies on either (log "H2 post held" absent, items stay queued); then the user decides how to enable it.

## Decisions / residual
- A post under the effects lock pins halo2.dll; if MCC unloads it in that microsecond window our Release runs the unload with the lock held (m7 as specified).
- observe_logging=0 disables H2 effects (no hooks, no mission signal).
- `G+0x2C8` width is read as a byte (H); a wider value with a zero low byte would read as solo.

## QA fixes (phase8-fx-F3a-qa.md)
- M1: `VoidTimers` defers the undo of every H2 timed effect (running or ended) applied in the instance to the next H2 mission, once (gravity and invulnerable). Native tests: quit during Invulnerable then Resume, ended window, CE mission does not post it. Residual (ADR + option text): MCC restart with such a save.
- m2: Pin comment corrected (post holds the lock; only an unload with no teardown message can reach it). m3: `Gate.noTick`, timed H2 cells held without the tick anchor (test). m4: observe_logging=0 also disables H2 effects, said in FRIENDS-SETUP, COOP-H2, PLAYTEST, option text, ADR. m5: one `[effects] held: Halo 2 co-op` line per mission. m6: `sim` logged as int32. m1: option text says undo is re-posted after each revert/Resume.
- Not changed: m7 (game-thread lock wait, same as CE), m8, m9.
- Runtime check added: Invulnerable, wait for a checkpoint, Save and Quit, Resume: damage works again (~8 s after load; log shows a cleanup line). Co-op: the `held: Halo 2 co-op` line appears once with items queued.
