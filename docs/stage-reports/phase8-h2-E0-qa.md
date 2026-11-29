# QA 8.H2.E0: H2 effect items, phase A research (`docs/research/h2-effects.md`), T2 Opus review

Re-verified read-only (Ghidra `-readOnly` QD/QX, `sigscan.py`, `rb` Python on halo2.dll and the 15 maps). Nothing was run in MCC, and no source was edited.
**Re-verified V:** 0x3ae20 (never reads `this`; pop 0x1ab0400 / `_strdup` / push 0x1ab03f0; returns silently on null). Pool init 0x3a110 runs once (guard byte 0x1ab0410), so a re-init cannot race a post.
Signatures `shell_string_cmd`, `is_not_client`, `session_is_ready_head` are unique (0x3ae20, 0x6a6420, 0x863e40). The pump 0x3a3c0 handles one message per call, FIFO, then the `HS: ` branch to 0x6e17c0(str+4,1).
Table: count histogram 899/899 matches; +0x38 count, +0x3A types; every arg type in 2.3 is right. Storage ptr 0 for all 12 `cheat_*` and `game_speed`; 86/1086 bound. Bodies of 0x6a6420/6440/62e0/6310/6320 as quoted. Gravity set/reset/alloc (0x761430/0x7613a0/0x761360).

## Major
**M1 Death reverts are invisible, so the section 6 rule leaves gravity and invulnerability stuck.** Base-hooks QA M2: a normal checkpoint revert reaches neither `game_start` path. Shell msg 3 is only MCC's menu "Revert".
A single-player death revert is engine-internal and posts no shell message (only 0x3a2d0 producers are host callers, QX 3a2d0: 0x3ae15, 0x5404f).
Physics constants are game state (V 0x761360 -> `game_state_malloc` 0x6afc70). The 0x80 damage flag lives in the object datum (H, in the same block). So a checkpoint taken during 81013/81011, followed by a death, restores moon gravity or **permanent invulnerability** with no timer.
The doc drops CE's periodic re-assert (QA M1) and relies on msg 3/4, which misses the common case.
Fix (E2): add a revert signal. Candidate: game time going backwards between two worker ticks (`tick` is already read; R that game time is checkpointed).
Or keep the CE periodic gravity re-assert, but not in 01b/04b. After any revert, post `object_can_take_damage` once for the unit we flagged. Add "die after a checkpoint taken during the effect" to runtime check 6.

**M2 "A post into an empty list cannot be detected" is wrong, and the pool is MCC's too.** `shell_message` 0x3a2d0 pops the same free list 0x1ab0400 and also returns silently when it is empty (V QD 0x3a2d0).
Exhaustion therefore drops MCC's own pause/resume/0xD/revert messages as well as ours. A dropped good effect is still acked by the CE "ack after post" path, so the item is lost.
Detectable: the free-list address is the RIP `lea rcx` at sig +0xA. `QueryDepthSList` on it before the call is a cheap read.
Fix (E2): `H2CanPost` requires depth >= 16, which reserves half the pool for MCC. Below that, count it as a failed post (2 s retry, no ack). Never post more than 2 lines per tick.

**M3 Co-op host-only is very likely a desync; section 5's E2 rule would ship it before check 7.** The reasoning is sound: 1514/1514 simulation lines are byte-identical on host and guest, which points to lockstep (H). The out-of-sync strings exist.
The HS path does not replicate (0x6e17c0 has no network call, V). The rule "apply when `sim` not 2/4" still applies effects on the co-op host. `G+0xC` is V only as code shape (0x6a6420 = value not in {2,4}).
The value mapping in MCC co-op (3/5 host, 2/4 guest; or both the same) is H. **Use it only as a log line, not as a gate.** This conflicts with the user's host-only decision, because host-only may be impossible to do safely.
Fix (E2): if `G+0x2C8` (co-op) is set, HOLD every effect on both machines by default. Log `sim=`/`coop=` at `game_start` and `complete`. Return to the user after check 7.
Minimum runtime check: one co-op session with both logs. Confirm `sim` differs by role. Host posts Moon Gravity (jumps are visibly different on the guest) and Medkit while hurt. Watch 60 s for an out-of-sync message or disconnect, and compare the host player on both screens.

## Minor
- m1 Node offsets in section 1 are 8 too high: type +0x8, flag +0xC, string +0x10 (bytes `C7 40 08 FF FF FF FF C6 40 0C 01`). It only matters if E2 does its own push.
- m2 Entry +0x10 is a flags field, not always 0: 0 for 851, 1 for 42, 2 for 6 (`sleep`, `wake`, `unit`, `cs_*` ...). The shared gate profile must not assert 0.
- m3 "Cheat flags are not engine state" (0.5, 6) is overstated. Unbound engine cheat bytes exist at 0x15f2880..87: 0x90fb40 reads 2880/2881 as a player death clamp to 0, and 0x8e4570.. weapon code reads 2883. No code writers were found. These are phase B candidates for 81011/81012; fix the wording.
- m4 81011 is stronger than H: damage 0x90fb40 zeroes damage when `(char)obj[0x10A] < 0`, and 0x90b4f0 skips such objects (V). Scenarios pass objects to the object_list arg (`ai_get_object` 15x, `ai_vehicle_get_from_starting_location` 7x), so `(list_get (players) 0)` compiles (V static). Kill volumes are still R. The semantics differ from CE deathless (no damage at all); say so in the option text.
- m5 Scenarios also toggle the player inside a mission: `(object_cannot_take_damage (players))` 23x, `(object_can_take_damage (players))` 19x. Our undo can clear a scenario's protection during our 20 s window. Accept it and log it; the 2.4 rule does not cover this case.
- m6 The pump has a second caller 0x6bf940 @0x6bf980, a possible loading path. 0x6e17c0 dereferences `DAT_1815f2160` (set once, by 0x6e3330) with no null test. Keep the in-mission gate as the only way to post, and never post during settle.
- m7 Unload is detected by polling. Wrap the call in the existing `Pin` (`GetModuleHandleExA` == the expected module) plus SEH. That closes the CE M3 analogue. FIFO already makes a post made before 0xD run before teardown.
- m8 `physics_constants_reset` rewrites the whole 0x1C block, and its gravity can come from the MCC callback (vtable +0x130). The 01b/04b hold is right; document that undo is more than gravity.
- m9 The CE 81101 is now a native op (150-tick stun). The H2 `object_set_shield X 0` without the stun is weaker. Decide whether the stun line is required, not "optional".
- m10 `(list_get (players) 0)` being the host's player is still R. Under the M3 hold it is moot for co-op until check 7.

## Verdict: GO-with-fixes for E1-E3
E1 (apworld support sets, H2-only pool without 81012/81003..81010) can start now. E2 needs M1, M2 and M3 in its brief, with M3 as the default co-op HOLD. E3 as proposed.
Runtime checks 2, 6 (with a death revert), 7 and 10 must pass before effects are on by default.
