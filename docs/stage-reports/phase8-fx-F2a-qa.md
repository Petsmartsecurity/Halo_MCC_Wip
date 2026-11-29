# QA (T2, read-only): PLAN 8.FX F2a timed skulls research (`docs/research/timed-skulls.md`)

I re-checked the claims against the installed `halo1.dll` / `halo2.dll`. Tools: Ghidra `re-projects/halo1|halo2` (`-noanalysis -readOnly`, Decompile/XrefsTo), `sigscan.py`, and PE byte reads opened `rb`. No game launch, no write to the install, no source edited. Scratch outputs (not in the repo): session scratchpad `f2aqa/` (`ce_dec*.txt`, `h2_dec.txt`, `ce_x.txt`, `h2_x*.txt`).

## Verdict: **GO-with-fixes** for F2b (CE first). 0 Blocker, 4 Major, 8 minor. H2 cells wait until H2 has its in-mission / co-op wiring (M4, m7).

## Confirmed (I tried to disprove each one and it held)
- **Arrays.** CE `0x1c421b8`: zeroed `< 0x20` by 0xb22438, read by 0xb220a8 (`id < 0x20`). H2 `0x15f25f0`: read by 0x6eef70 (`id < 0x23`). Both sit in the zero-fill part of `.data` (CE `.data` 0x1b75000 raw 0x60200; H2 0xdf8000 raw 0x77000), so they are DLL image memory, not the game-state heap.
- **Writers.** XrefsTo on all 32 CE bytes: the only writers are 0x835e0 (sets only) and 0xb22438 (zero). H2 writers: 0x6ef3c0, plus 0x6efc80 as a bulk zero.
- **Start-up apply.** 0x835e0's only caller is 0xac49b8. It does `if (mode==1)`, then sets bits only. The bit->byte map matches the research for all six skulls (2->idx14, 16->11, 11->4, 3->10, 7->20, 4->17). Bit 35 (Tilt) is absent from 0x835e0, from `skull_hook.cpp`, and from H2 0x38a00 (prior QA).
- **Thread safety of a raw 1-byte write.** The store is single-byte, so it cannot tear. Readers decompiled so far keep no cached copy. Change sync runs every frame in both games: H2 0x6ef960 from 0x67a220, CE 0xb22468 from 0xac29c0, a main-loop-shaped function (timer/Sleep locals). So a raw write fires the per-skull callbacks on the game thread on the next frame, as the engine's own writes do. The H2 HS setter 0x6f98b0 is a plain `**(u8**)(entry+0x10)=v` with no callback, so a raw write skips nothing that `set` does. The CE setter was not decompiled (H, as stated).
- **CE anchor.** Both CE patterns are unique (`sigscan`: 0xb220a8, 0x835e0). The bytes at 0xb220a8+0x45 are `8A 84 33 B8 21 C4 01`, where `lea rsi` resolves to the image base, so the disp32 is the RVA 0x1c421b8.
- **Readers (`mov ecx,imm` before each call, from the DLL bytes).** All match the research:
  - CE: GBP 0x803a3 = 11; Famine 0xb09e4a = 4; Black Eye 0xb9d24a / 0xad64a1 / 0xb0c862 = 10; Catch 0xc0437a / 0xc4768c / 0xcdf7e4 / 0xcdfb57 = 20; Blind 0xada1ec / 0xb12d41 / 0xb2751b / 0xb275f8 = 17.
  - H2: Famine 0x8eb135 / 0x624f62 / 0x624fdf = 4; Black Eye 0x90e453 / 0x910d43 / 0x6a0d82 = 8; Catch 0x5f5a47 / 0x5f5a91 / 0x5f5d1f / 0x5f5d61 / 0x624e67 = 9; Blind 0x8290ad = 6, and 0x818230 = `lea ecx,[r12+6]` with r12=0.
- **CE 0x85190 (item 3).** It ends with `cheat_infinite_ammo(0x1c421aa) = gate ? Bandana(0x1c421c6) : 0`, an unconditional store with no other path. The only writers of 0x1c421aa are 0x853b5 and 0x8b441. Is the evidence enough? Strong H, not V. 0x85190 is reached only through vtables (0x17f1448, 0x19b97a0), and 0x8b3b0 has no code or data ref, so how often it runs is not shown statically. It does copy per-player input buffers and decrement a counter every call, which looks like a per-frame update. The 2026-11-25 effects test (QUESTIONS #15) logged "applied" only and never confirmed infinite ammo by eye. **Decision: plan the switch, but flip the CE 81012 cell only after the playtest check R1** (research 7.1), exactly as the doc proposes.
- **Revert (item 4).** The arrays are image `.data`, so the checkpoint heap does not hold them (strong H). If a revert did restore them, the worst cases are: the skull ends early (harmless), or the skull comes back with no timer (the same failure mode as gravity, ADR-005 M1). Playtest check R6 covers this. It is acceptable because a re-assert would be cheap to add later.

## Major
**M1. "Restore at DLL unload" would write into an unmapped or reused image.** Both games detect an unload by polling after the fact:
- `dllmain.cpp:430-448`: `GetModuleHandleA` changes, then `EffectsSetInMission(false)`.
- `module_observer.cpp:148, 355-367`: "Unloaded / Replaced", "a reload between two polls".

If `SkullRestoreAll` is hooked into these paths, which is what research 3 and 6 propose ("`ForgetModule`, `UninstallAllHooks`, before the pointer is cleared"), the write lands on a freed or re-mapped address. SEH only hides the access violation; a remapped page gets silently corrupted. A reload at the same base also makes `prior` meaningless.
**Fix:** on unload or replace, **drop the records and write nothing**, because the state dies with the module. Write only while the module is mapped with the recorded base and identity, re-checked right before each write. Add a native test for it.

**M2. The `prior` read can happen before the game-start apply, which switches an owned skull OFF.** The CE in-mission flag is raised in `DetourBeginMissionLoad` (`mission_load.cpp:129`, before the load). `engineReady` is `CanPostHaloScript()`, which only means "engine object resolved". A `skull:` command never goes through the HS runtime, so only the 8 s / 15 s settle delay orders it against 0xac49b8 -> 0x835e0. On a slow load the sequence is:
1. We read 0, record `prior = 0` and write 1.
2. 0x835e0 sets the owned bit, which is already 1, so nothing visible changes.
3. At expiry we write `prior` 0, and the skull the player picked is gone. This breaks ADR-006 6.

H2 has a second ordering risk. `SetActiveSkulls` 0x523a0 (skull_reset, then set the list, then sync) is reachable from MCC's managed dispatch (0x4e5d0 COMPUTED_CALL -> 0x5c2f0), and when MCC calls it is unknown.
**Fix:** read `prior` only after a start-apply seen for **this** game start. For CE, post-observe 0x835e0 or 0xac49b8 (the unique pattern already exists). For H2, use the existing 0x38a00 observe detour. Until that signal arrives, hold the item as `Unavailable`.

**M3. The queue emits skull undos that the record logic does not own.**
- `EffectQueue::Tick` arms the timer whenever `durationMs>0 && undo[0]`, before the caller learns the result is "Owned".
- `VoidTimers` defers every undo to the *next* mission of the same game as a Cleanup (`effect_queue.h`).

So `skull:<name>:off` arrives after expiry of an Owned apply, and again in the next mission, after the research has already restored the skull at teardown. That next mission's own mask may have the skull ON. A naive `:off` that writes 0 switches it off.
**Fix (state in the F2b brief, test it):** `:off` writes `prior` only if a `weSet` record exists for the same module instance and game start, and is a no-op otherwise. Research 6 says "effect_queue.h unchanged", which is only safe with this rule.

**M4. The co-op hold the research relies on does not exist.** `Gate::coopHold` is commented "placeholder ... nothing sets it yet" (`effect_queue.h`), and `effects.cpp` never sets it. Research 4 and the brief treat it as existing. A skull byte is a simulation input. In H2 it is a lockstep desync risk (h2-effects 5). The CE co-op model is unknown (R), and today's CE HS effects are equally unheld in CE co-op.
**Fix:** before any H2 `skull:` cell, F2b or F3 must set `coopHold` from a real `coop=`/`sim=` read. For CE, either do the same or record the accepted risk in ADR-006 7.

## minor
- m1. Research 0 says "nothing writes the array mid-mission (V)". For H2, also list `SetActiveSkulls` 0x523a0 (MCC-callable, timing R) and 0x68fd00 (multiplayer only).
- m2. An apply while `weSet` should still store 1 without re-reading `prior`: a reset (CE restart, H2 `SetActiveSkulls`) may have cleared the byte, and "extend only" would then silently do nothing.
- m3. A CE restart raises `EffectsSetInMission(true)` without a preceding `false`, so the teardown restore does not run. The skull stays on through the new settle window until the deferred Cleanup. Also restore at `OnMissionLoad`.
- m4. Do the store as a volatile or `InterlockedExchange8` write under SEH, and log the array base and module identity at the first write (R11).
- m5. The CE reset 0xb22438 has no direct code caller (only a pdata reference), so whether CE zeroes the array per start is unknown. That makes the teardown restore mandatory for CE too, not just tidy.
- m6. Both query gates (CE `[0x182e9f820]`, H2 `0x15f2890`, record byte + `0xaafe7c` / `0x6a6320`) can make a set skull read as 0. Log both at apply time so a "did nothing" playtest result can be explained.
- m7. H2 gaps (already in research 6, keep them): `gate.game` is hard-coded to `Ce`; there is no H2 `EffectsSetInMission` and no H2 `g_skullArr` accessor; the undo of every `skull:` cell must be non-empty; `check_effect_commands.py` must route `skull:` rows to the name table, never to the HS name check.
- m8. Scoring and achievements are R. Restore at mission complete (`game_won` hook) before the score screen, and compare against a run with no timed skull (R8). The research says Bandana has "11 sites" but lists 10.
