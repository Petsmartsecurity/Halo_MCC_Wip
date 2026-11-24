# ADR-005: Effect items (Halo CE, phase A)

Status: accepted for phase A; EXPERIMENTAL, off by default. Source research: `docs/research/item-effects.md`. Defaults from QUESTIONS #15
(non-lethal traps; an effect that cannot apply is held until it can; lost on revert; no vehicles; at most one effect per 10 s).

## Decisions
1. **IDs.** `80000 + game*1000 + k`; CE = 81001..81999, good k 1..99, traps k 101..199. Phase A: 81001 Medkit, 81002 Recharged Shields, 81011 Invulnerable (20 s),
   81012 Infinite Ammo (30 s), 81013 Moon Gravity (30 s), 81101 Shields Down, 81104 Heavy Gravity (20 s), 81105 Slow Motion (15 s). Frozen by hand in
   `test/test_effects.py`; the data package only grows. Classifications useful / filler / trap, never progression. Plain `filler` (id 1) stays.
   81103 (explosion trap) is NOT built: `damage_object` damage is not capped and phase A cannot read health, so it could kill (research 3.1.6). Phase B ids are reserved.
2. **Options.** `effect_items` (Toggle, default off) replaces filler only, CE only; `trap_percentage` 0..100 (default 20) is the chance a replaced filler is a trap.
   With the option off no random number is drawn and the pool is unchanged: the 78 old `ce_golden` cases are byte-identical; 18 new cases cover the option on.
   slot_data key `effect_items` (0/1).
3. **Mechanism.** The DLL posts `HS: <command>` through vtable slot 9 of the CE engine object, calling the ORIGINAL function (not the level-load detour); the engine's frame pump
   evaluates it; the push is lock-free so the worker thread may post (research 1.1). One table, `HaloAP_DLL/hooks/effect_table.h`: id, apply and undo command, duration, undo group,
   trap flag. Gate `effect-commands` checks every HaloScript name against halo1.dll's script table (name string + pointer from a table entry; call heads must be functions,
   `(set x ..)` targets must not be) and pins the result in `data/h1/effect_commands.json`; `tests/test_effect_ids_agree.py` ties table, apworld and launcher range together.
4. **Idempotency.** AP replays every item on every connect. The launcher keeps per seed+slot `haloap_effects_<hash>.txt`: a cursor (highest AP item index taken over) plus the in-flight list
   (taken over, not yet reported applied). Effect items are never put in the replay buffer and never sent as `ITEM_RECIVED`. A new index goes to the DLL as `EFFECT: <id> <index>`;
   on every DLL connect the in-flight items are re-sent (the DLL ignores an index it already has); `EFFECT_APPLIED: <id> <index>` (or `EFFECT_SKIPPED:` for unknown id / full queue)
   removes it. Index -1 is ignored. A new seed = a new file. Known gap: a crash between "applied" and the launcher receiving the ack can repeat one effect.
5. **Safety rules** (`effect_queue.h`, native-tested with a fake clock). Held, never dropped, until: in a mission (own flag: set at mission load, cleared at teardown 0xD, mission complete, quit,
   halo1 unload; NOT the skull flag, because shell message 0x1 clears that one and may also be a plain unpause), engine ready, 8 s after a mission load (15 s for traps), 10 s since the last effect,
   queue max 64. Timed effects: undo command at expiry; same group replaces (gravity), so an old undo never cuts a newer effect short; on mission change timers are dropped and their undo
   runs once in the next mission (harmless if nothing was active). Effects are lost on revert (not detectable in phase A). Phase A cannot read "dead" or "cutscene" (needs phase B natives):
   the Gate fields exist and stay permissive; an effect posted while dead does nothing (vitality refuses dead units) and a trap there is harmless.
6. **Telemetry.** Launcher writes `{"ev":"effect","mission":..,"item":..,"index":..,"result":"applied"|"skipped"}`; the DLL logs every effect in its console.

## Consequences
Everything about feel (does `game_speed` break audio, does `physics_constants_reset` clear it, does the deathless flag survive a checkpoint) needs the game: see the stage report.
