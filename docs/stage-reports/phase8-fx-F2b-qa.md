# QA (T2, read-only): PLAN 8.FX F2b timed skulls, CE cells

Scope: the working-tree diff and the new `hooks/skull_live*`, `tests/test_skull_live.cpp`. Checked against ADR-006 6, `research/timed-skulls.md`, QA F2a M1-M4.
Tools: Ghidra `re-projects/halo1` (`-noanalysis -readOnly`: Decompile 0x835e0 / 0xac49b8 / 0xac3db8 / 0xac4ba0 / 0xac5810 / 0xac3f50 / 0xaaee78 / 0xab3fac, XrefsTo, DumpSig).
I ran the gates `effect-natives`, `effect-commands` and `hook-symbols`, which read the DLL only, and all three PASS. Tests: repo 194 OK, apworld 215 OK (1 skipped), native tests all OK (skull_live 103 checks).
`ce_golden`: 96 cases, only the 18 `effects_*` cases changed, and the datapackage is unchanged. Nothing was written to the install and MCC was not launched.

## Verdict: **GO**. 0 Blocker, 0 Major, 8 minor. I suggest fixing m1 and m2 before the playtest build: both are small.

## The 0x835e0 hook (checked first): SAFE
- **Prototype.** `void FUN_1800835e0(void)`. It is a leaf function that reads only globals: the mode `[0x2b406cc]==1` and the MCC mask `[0x2b40708]`. It takes no register, stack or XMM arguments and has no return value.
- **Only caller.** 0xac49b8 calls it at 0xac4a5f (`test al,al; jz; call 835e0; call ab3fac; call aaef78`). That caller has `sub rsp,0x20`, so the shadow space exists. After the call it uses only rbx, rdi and sil, which are non-volatile. 0xab3fac is `void(void)`, so nothing reads rax or the scratch registers that the detour changes.
- **Effect of the 4-argument pass-through.** The detour forwards rcx/rdx/r8/r9 garbage that the original ignores, and can spill it only into the caller's home space. The detour is safe as written. A `void(*)()` typedef would only make this clearer (m4).
- **Trampoline.** The first instruction is `83 3D disp32 01` (7 bytes, RIP-relative with an imm8), which MinHook relocates. Nothing branches back into bytes 0-4.
- **Called on every mission start.** `DetourBeginMissionLoad` only stores the pending load (p4 goes to 0x1b7b914). The main frame then runs 0xac5810, which reads the pending path and 0x1b7b914, then 0xac49b8, then the map load 0xaaee78, and on success 0x835e0. So the order is always `MarkMissionLoad` < apply. The apply also runs when the mode is not 1, because the counter still ticks, so no item waits for nothing. 0x835e0 also runs from 0xac3db8 (`levels\ui\ui`) and 0xac4ba0 (m2).
- **Thread.** The apply runs on the engine frame thread. The worker is the monitor thread (`EffectsTick`), and teardown restores run on MCC's thread under `g_mutex`. The post-observer bumps the counter with `acq_rel` after the original, and `StartSeen` loads it with acquire, so the worker's `Read` sees the bytes the apply wrote. There is no lock in the detour and nothing blocks (mcc-ap-expert rule 2). M2 is fixed.

## Other checks (all hold)
- **Write path.** The array RVA 0x1c421b8 is resolved through `lea rsi` = image base, then fit-in-image and writable non-exec section checks. The store is `InterlockedExchange8` under SEH. The module identity is checked again right before each write, and the first write is logged with the thread, array, module and off-switch (m4/m6 of F2a).
- **M1 (unload).** `EffectsOnHalo1Gone` runs before `UninstallSkullLive` zeroes the instance (`dllmain.cpp:84-85`), and the later `EffectsSetInMission(false)` (`dllmain.cpp:452`) finds no records. Nothing is written.
- **M2 and M3 rules.** Implemented in `SkullBook`:
  - prior is read only after `StartSeen`;
  - an already-set byte is Owned: no record, and `:off` does nothing for it;
  - `:off`, `RestoreAll` and the deferred Cleanup write only for a record of the same instance.
- **Owned and forced skulls.** skull_hook writes only the MCC mask. 0x835e0 copies it into the array, so a menu skull or a forced skull reads as Owned. A locked skull (forced off) goes back to 0.
- **Merge.** A second apply of the same skull while ours is live stores 1 again without reading the byte (F2a m2). The queue replaces the group timer, and `skull_*` groups are not state groups, so nothing re-asserts.
- **Mission change.** The restore runs at load, teardown, complete (`mission_complete.cpp:69`, before `game_won`) and quit. The cleanup ordered before the next mission's apply is a no-op.
- **Ids.** These agree across `effect_table.h`, `items.py` `CE_EFFECT_ITEMS` / `EFFECT_SUPPORT`, the tests and the ADR amendment: 81014, 81108, 81109, 81110 (30 s), 81112 (20 s). 81111 is not built. The kSkulls indexes equal the `debug_ice_cream_flavor_status_*` storage minus the array RVA, and the gate pins them. The bit map matches 0x835e0.
- **M4 (co-op hold).** The risk is recorded in ADR-006 6 and in comments, and no H2 cell exists.

## minor
- **m1.** A start-apply can be missed on a reinstall of the same module, so the skull items wait until the next load.
  - `InstallImpl` resets both counters (`skull_live.cpp:113-114`).
  - Skull-live is uninstalled first and installed last (`dllmain.cpp:79,85`), so the hook is off for the whole re-scan during an engine-object reinstall (`dllmain.cpp:473-478`).
  - Fix: keep the counters across a same-module reinstall, and install skull-live before the mission-load hook.
  - Playtest: a second CE session in one MCC run.
- **m2.** The `levels\ui\ui` start (0xac3f50 -> 0xac3db8 -> 0xac49b8) also calls 0x835e0. If MCC loads ui between `BeginMissionLoad` and the level, the ui apply would count as this start's, which reopens the M2 hole.
  - Fix: log the apply count since the load at the first write. If it is ever >1, skip ui starts in the observer (the map path is at options+0x3c).
- **m3.** That "Restart Mission" reaches 0x835e0 is not shown statically (only the pending-load path 0xac5810 is). If it does not, items wait until the next load. Playtest check 5 should also watch for "waits for the game-start skull apply" after a restart.
- **m4.** Declare `DetourSkullStart` as `void()` with a comment citing this proof. The 4-argument form is safe today, but a future copy of it may not be.
- **m5.** There is no real module pin. The `GetModuleHandleA` compare (`skull_live.cpp:164,172`) is check-then-use and passes for a same-base reload. `g_array` is re-read after the check and can be nulled by `UninstallSkullLive` on the monitor thread while a teardown thread is writing; SEH catches it, but it is untidy. Snapshot `g_array` once. Harmless today because the teardown restore precedes unload.
- **m6.** The engine-object reinstall (`dllmain.cpp:476` -> `:84`) drops records while halo1.dll stays mapped. A skull set without a seen teardown then stays on, and is later read as Owned. On that path, restore when the module is unchanged instead of dropping.
- **m7.** `SkullBook::Undo` clears the record before writing (`skull_live_logic.h`, Undo). A `WriteFailed` therefore leaves the skull on with no retry. Keep the record until the write succeeds, or log it loudly.
- **m8.** In `kPatSkullQuery` the SIB byte of the final load is a wildcard (`8A 84 ? ...`), and the gate checks only `8A 84`. Pin `33` (`[rbx+rsi]`) so the image-base assumption is checked end to end.
