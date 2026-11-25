# ADR-005: Effect items (Halo CE, phase A)

Status: accepted for phase A; EXPERIMENTAL, off by default. Source research: `docs/research/item-effects.md`. Defaults from QUESTIONS #15
(non-lethal traps; an effect that cannot apply is held until it can; lost on revert; no vehicles; at most one effect per 10 s).

## Decisions
1. **IDs.** `80000 + game*1000 + k`; CE = 81001..81999, good k 1..99, traps k 101..199. Phase A: 81001 Medkit, 81011 Invulnerable (20 s),
   81012 Infinite Ammo (30 s), 81013 Moon Gravity (30 s), 81101 Shields Down, 81104 Heavy Gravity (20 s), 81105 Slow Motion (15 s). Frozen by hand in
   `test/test_effects.py`; the data package only grows. Classifications filler / trap, never progression (good effects are `filler`, not `useful`: kill locations above the progression percentage are EXCLUDED and accept only filler/trap, and a useful pool made fill fail). Plain `filler` (id 1) stays.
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
   removes it. Index -1 is ignored. A new seed = a new file. Lost-ack policy (After QA M4): traps are acked BEFORE the post (at most once), good effects after a successful post (at least once); the DLL also re-acks a duplicate of an applied index. In-flight items are re-sent when the DLL first connects in a launcher run, not on a later re-HELLO.
5. **Safety rules** (`effect_queue.h`, native-tested with a fake clock). Held, never dropped, until: in a mission (own flag: set at mission load, cleared at teardown 0xD, mission complete, quit,
   halo1 unload; NOT the skull flag, because shell message 0x1 clears that one and may also be a plain unpause), engine ready, 8 s after a mission load (15 s for traps), 10 s since the last effect,
   queue max 64. Timed effects: undo command at expiry; same group replaces (gravity), so an old undo never cuts a newer effect short; on mission change timers are dropped and their undo
   runs once in the next mission (harmless if nothing was active). Effects are lost on revert (not detectable in phase A). Phase A cannot read "dead" or "cutscene" (needs phase B natives):
   the Gate fields exist and stay permissive; an effect posted while dead does nothing (vitality refuses dead units) and a trap there is harmless.
6. **Telemetry.** Launcher writes `{"ev":"effect","mission":..,"item":..,"index":..,"result":"applied"|"skipped"}`; the DLL logs every effect in its console.

## Consequences
Everything about feel (does `game_speed` break audio, does `physics_constants_reset` clear it, does the deathless flag survive a checkpoint) needs the game: see the stage report.

## After QA (docs/stage-reports/item-effects-a-qa.md)
- **M1 gravity / speed persist in checkpoints.** They are checkpointed game state, so a checkpoint taken during the effect restores it after a revert with no timer left.
  Rule (least intrusive, queue-tested): only after an effect of the group `gravity` or `speed` has run in this mission, its neutral command (`physics_constants_reset` / `game_speed 1`) is
  re-posted every 10 s while no effect of that group is active, and once in every later mission (also after the timer ended). Seeds without such an effect never post it. Cost: a scripted slow-motion
  could be overridden within 10 s after one of our effects. Unproven in the game (checklist 2).
- **M2 shields.** `object_set_shield` writes `frac * max shield` into a 0..1 fraction (1 gives about 75): no value is safely full across maps, so 81002 Recharged Shields is RETIRED (id and name stay in the data package,
  never generated, no DLL command). Shields Down (0) is exact. Medkit `9999 9999` goes through the clamp (fraction at most 1.0): no overshield; it does lower an active overshield to normal.
- **M3 teardown race.** The post runs under the effects mutex, which the 0xD teardown detour takes first (`EffectsSetInMission(false)`); `PostHaloScript` also requires the halo1.dll module and engine object captured at install to be current.
- **M4/m1-m3 retry and ack.** A failed post is never acked: the apply goes back to the front of the queue (retry after 2 s, the 10 s gap not consumed), a failed undo is kept and re-sent. A full queue (64) stays silent so the launcher keeps the item in flight.
- **m5 gate.** `effect-commands` parses each command as an s-expression, checks paren balance, argument count and types from the script table entry (count at +0x30, type list at +0x32), allows only `(set cheat_<flag> true|false)`, and rejects a deny list (kill, damage, revert, teleport, input, AI, other cheats).
- Not done: m4 (gravity can make a fall more dangerous; the option text now says so), m6/m7 (wall-clock timers, settle from load start; phase B), m8 (client version gate for effect seeds).

## Phase B (native ops through a gateway; 2026-11-25)
Sources: `docs/research/item-effects-phase-b.md`, QA `docs/stage-reports/item-effects-b-research-qa.md`, QUESTIONS #17. Build report: `docs/stage-reports/item-effects-b.md`.
1. **New items** (append-only ids/names): 81003 Sniper Rifle Drop, 81004 Shotgun Drop, 81005 Magnum Drop, 81006 Rocket Launcher Drop, 81007 Overshield, 81008 Active Camo, 81009 Grenade Pack, 81010 Ammo Refill
   (all `filler`, weights: power weapons 1, magnum / overshield / camo 2, ammo / grenades 3). 81101 Shields Down keeps its id, name and trap class; it is now a native op (empty shield, stun ticks 150 = 5 s, no recharge).
   Not built yet (ids stay reserved): 81102 Plasma Pistol Swap, 81103 Live Grenade, 81106 Disarmed, 81107 Skull Trap.
2. **Mechanism = the gateway.** The table rows say `native:<op>`. The worker thread fills a lock-free request slot (`effect_native_logic.h`: Idle / Requested / Running / Done) and posts the fixed line
   `HS: (cheat_spawn_warthog)`; a MinHook detour of that function's evaluate runs the op and answers through the slot. The evaluate is resolved from the HS function table entry (name string -> table entry ->
   evaluate pointer), then verified: its 27-byte body must be `call <0xb21a54>` + `jmp <0xacbfac>` with both targets equal to unique signatures. The gate `effect-natives` reproduces this offline and pins the RVAs (`data/h1/effect_natives.json`).
3. **Exception to mcc-ap rule 2 ("detours call the original").** The gateway never calls the original warthog spawn: it exists only to carry our op, and running it would spawn a warthog at every item. The detour instead always pops the HS
   stack (`0xacbfac(thread, 0)`, after the guarded part, never inside `__try`; QA M2), because the engine re-enters the evaluate while the thread's stack depth is non-zero. Typing `cheat_spawn_warthog` in the dev console therefore does nothing.
   The detour takes no lock (the 0xD teardown detour takes the effects mutex on the same thread) and calls no pipe function.
4. **Thread (QA M1, corrected).** The posted line runs synchronously on the engine's console path, not in the per-tick HS update; the risk level equals the dev console's and phase A's. The first build logs the thread ids of the gateway and the worker.
5. **Validation (QA M3).** Every op first checks: cutscene flag (`*(*global + 10)`), player handle, player datum, unit handle, object lookup with the unit class mask, object type = biped, not dead, and (drops, ammo, grenades) not attached to a parent (vehicle).
   Failing any = `Deferred`: the queue's existing retry (2 s, the 10 s gap not consumed) holds the item. Weapon handles are looked up with the weapon mask; the ammo path reads the weapon tag's magazine count (0 = skipped, never read through a null pointer);
   the sound tag and weapon tags are found by exact name inside their class (`snd!` / `weap`) through the engine's own tag iterator. Nothing is written into tag data. Reads and writes run under SEH; an exception fails the op (retried, given up after 5 hard failures).
6. **Drops (QA M4, QUESTIONS #17).** On the ground 1.5 units in front of the player (own placement `0xb35ebc` + `0xb35f80`, owner -1), then full ammo. The weapon comes from an exact-name chain of player weapons present in the loaded map (sniper: sniper, rocket, shotgun, fuel rod, needler, plasma rifle, assault rifle; shotgun: shotgun, needler,
   plasma rifle, assault rifle; rocket: rocket, fuel rod, plasma rifle, assault rifle; magnum: pistol, assault rifle). Never `hunter fuel rod` or `energy sword`. The DLL logs what dropped (`NativeLastDropName()` is kept for the future notice).
7. **Notice.** Sound cue only (`0xb32f00`, 2D, tag `sound\sfx\ui\pickup_health` or, for the trap, `shield_depleted`, both in all 10 maps). The hud text rewrite is NO-GO (QA B1); the sound is optional (a missing signature only turns the cue off).
8. **Acks.** Native items are acked after the op ran (applied), also traps: the gateway can defer, so "before the post" no longer means "before it happened". A repeated Shields Down after a crash between op and ack is harmless. A build without a needed native answers `EFFECT_SKIPPED` once the install pass has run.
9. **Known gaps.** Not held while paused (no pause flag found; the pump keeps running in the pause menu), no on-screen text, no vehicle handling for overshield / camo / shields down (they apply to the biped), energy battery refill and the drop heading are unverified in the game.
