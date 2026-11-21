# Phase 4.1 QA: kill/erase telemetry build (Opus review, 2026-11-21)

Scope: uncommitted diff in `mcc-ap/` (kill_hook.{h,cpp}, dllmain.cpp wiring, pipe_protocol ParseAiEvent,
telemetry_log.*, ap_bridge.cpp, tests/test_pipe_protocol.cpp), plus `tools/h1/ce_symbols.py`,
`tests/test_ce_symbols.py`, `tools/h1/reachability.py`. I edited nothing except this report.

Method: I disassembled 0xc040cc, 0xc03ea8 and 0xbfd308 again with `ghidra_sig.ps1` and decompiled the two hooked
functions with `ghidra_query.ps1`. I ran the ce-symbols gate (0 errors, 7 symbols, matches the baseline) and
`test_ce_symbols.py` (3 tests OK). I did not rebuild the native tests, because that writes build output into the repo.
I read MinHook's `MH_RemoveHook` path to check the claims about it.

**Verdict: no blocker.** The hook is unlikely to crash or corrupt MCC, and every offset that Phase 3 QA corrected is
correct. Three majors make the Phase 4 data weaker or misleading. Fix them before the playtest, not after it.

## Verified correct (no action)

**Signatures and RIP resolution**
- The RIP offsets match the disassembly:
  - actor_died+0x18 `48 8B 05` (0xc040e4)
  - count+0x29 `48 8B 0D` (0xbfd331)
  - count+0x5B `48 8B 05` (0xbfd363)
  - count+0x97 `48 03 15` (0xbfd39f)
- All four are 7-byte instructions, so `ins + 7 + disp` is right.
- The resolved globals match research section 3 and Phase 3 QA #7: actors 0x2a06e68, scenario 0x1c55c78,
  encounters 0x29e0810, squads (the 0x20-element array) 0x29e0820.

**Detour signatures**
- Ghidra types both functions as returning void: `void c040cc(uint)` and `void c03ea8(ulonglong, char)`.
- The caller at 0xc03ee8 does not read EAX after the call.
- Passing a uint64 for the char flag is harmless. The full RDX is forwarded unchanged and the original reads only DL
  (`mov bpl,dl`).
- Neither prologue saves a third argument. actor_erase uses R8 and R9 as scratch.

**Field reads**
- Encounter is `+0x28 & 0xFFFF`, with -1 meaning none (QA #6).
- Squad is `s16 +0x2E` and platoon is `s16 +0x30` (QA #7).
- The squad record is `squads + (s16)(enc+4 + sq) * 0x20`, with +0x16 total and +0x18 living. The bound check
  against enc+6 and the encounter count at scenario+0x42C both mirror 0xbfd381 and 0xbfd353.
- Actor data is read before the original call, while the datum is still live. The squad record is read after it, once
  the recount in 0xbe12a4 has run.

**Erase guard**
- The guard is a depth counter, as QA asked.
- Install order is erase hook first. Uninstall order is died hook first.

**Memory safety**
- Every game-memory dereference is inside `__try`, including `*g_actorsVar`.
- No C++ object with a destructor shares a function with `__try`.
- `thread_local int` is constant-initialised, so it uses the static TLS template. Since Vista the loader allocates
  TLS for threads that existed before a `LoadLibrary`'d DLL loads, and `DisableThreadLibraryCalls` does not affect
  this.

**Pipe and launcher**
- The longest possible message is about 105 characters, which fits the 192-byte buffer.
- `%lu` with a DWORD is correct on Win64.
- Every DLL send goes through `SendAsync`. That keeps the order KILL, then MISSION_LOAD, and there is no concurrent
  framing.
- ParseAiEvent accepts exactly the DLL format: hex widths, a negative -1, and any key order.
- TelemetryLog writes the death line and its squad line under one lock, flushes each line, and escapes JSON
  correctly.
- `variant` = `var & 0xFFFF` is the tag index, which matches `variant_index.py`.

## Major

**M1. The hook does not log the fields that ADR-003 and Phase 3 QA asked for, so the R items cannot be answered.**
- Where: `kill_hook.cpp:62-67` (ActorInfo), `kill_hook.cpp:89-104` (ReadActor).
- Evidence: ADR-003's Decision says to read the "unit handle (+0x10)". Phase 3 QA asked for these as well:
  - the actor handle
  - the unit kill flags at obj+0xF6 (0x20/0x40)
  - the killer candidate at obj+0x424
  - encounter living (+0x28) and total (+0x18)
  - a per-map-load generation number

  None of them is read or sent.
- Effects on the data:
  - Research section 6 says "telemetry logs obj+0xF6 & 0x60 to measure it". As built, it cannot: a script
    `unit_kill` death looks exactly like a player kill.
  - "One death per actor" (QA #11, R items) is unverifiable without the actor handle. Checkpoint reverts bring dead
    actors back to die again, which inflates the kill counts.
  - There is no encounter living count, so encounter clears are guessed (see M2).
  - The `fl` byte is the actor flags at +6. Its bit 0 (swarm) is always 0 here, because actor_erase skips actor_died
    for swarm actors (0xc03edd) and the swarm death path 0xc044c8 is not hooked. So `swarm` in the log is always
    `false` and carries no information.
- Fix:
  - Send `ah=0x%08x` (the full actor handle) and `unit=0x%08x` (+0x10) from the hook.
  - Send `ekf=0x%02x`: the unit's obj+0xF6 & 0x60, read through the object table as 0xc0414d..0xc04164 does, under
    `__try`.
  - Send `el=%d et=%d` (encounter +0x28 / +0x18), read after the original returns.
  - Have the launcher add a `gen` counter that increments on every MISSION_LOAD.
  - Extend ParseAiEvent and its tests to match.

**M2. `reachability.py` overstates two check kinds.**
- Milestones: `reachability.py:39-41` counts every `death`. That includes allied marines and Keyes, since
  `variants.json` maps ally species too. The catalog's milestones count hostile kills only (`build_catalog.py:33`).
- Fix for milestones: count a death only if its (mission, enc, sq) is a catalog squad, or its variant species is
  hostile.
- Encounters: `reachability.py:75-76` marks an encounter `seen` once every squad *that had a death* was wiped.
  Squads that were alive but never engaged are ignored, so skipping half an encounter still reads as "cleared".
  `tests/test_reachability.py` asserts this behaviour ("only squad 0 had deaths").
- Fix for encounters: judge them on the encounter living count from M1 (`el == 0 && et > 0` after a death). Until
  then, report `partial` whenever any catalog squad of the encounter has no wipe.

**M3. The signatures do not pin the field offsets, although the comments say they do.**
- Where: `kill_hook.cpp:8-11` and `kill_hook.cpp:23-24`.
- Evidence:
  - kAiCountPattern ends at 0xbfd36a, which is after the squads load's own bytes begin but before the uses below. The
    `+0x06`, `+0x04`, `shl 5`, `+0x16` and `+0x18` uses sit at 0xbfd381..0xbfd3cb, and the squads load at +0x97 is
    checked only by its 3 opcode bytes. So the claim "Pins ... enc+6 squad count, enc+4 first squad" is false.
  - kActorDiedPattern ends at `4C 63 58 34`, before `41 8B 4B 4C` (+0x4C) and `45 8B 7B 28` (+0x28).
  - Actor +0x2E and +0x30 are pinned nowhere.
- Risk: after an MCC update the sizes could stay the same while a field moves. The hook would then silently log
  wrong squad numbers. There would be no crash, because the reads are guarded.
- Fix:
  - Extend kAiCountPattern through 0xbfd3cf. From the dump, that adds:
    `41 C1 EB 10 48 63 50 34 48 03 C1 48 03 D0 B8 FF 00 00 00 66 44 23 D8 66 44 3B 5A 06 0F 8D ? ? ? ? 0F B7 42 04
    66 41 03 C3 0F BF CF 48 0F BF D0 48 C1 E2 05 48 03 15 ? ? ? ?` and the `+0x1A/+0x18/+0x16` reads.
  - Extend kActorDiedPattern through `45 8B 7B 28` (wildcard the call rel32).
  - Re-run `sigscan` to confirm both are still unique, then re-write the baseline.
  - For +0x2E/+0x30, add a third signature on 0xbdfb54 (where they are written) to ce_symbols, or state in the
    comment that they are unpinned.

## Minor

**m1. Uninstall clears the original-function pointers that a running detour may still call.**
- Where: `kill_hook.cpp:216-217`, `kill_hook.cpp:143` and `kill_hook.cpp:152`.
- Uninstall sets `g_origDied` and `g_origErase` to nullptr, and both detours do `if (g_orig) g_orig(...)`.
- If a game thread is inside a detour during a reinstall (engine-object change, `dllmain.cpp:460-466`), it can skip
  the original actor_died. The actor is then never detached, and the game holds a dangling actor for a dead unit.
  The window is tiny.
- Fix: do not clear the original pointers on uninstall, and call them unconditionally. MinHook's trampoline-reuse
  window is inherent to MinHook and also exists for the other hooks.

**m2. MinHook can keep a stale entry when halo1.dll is already gone, and the cause is never logged.**
- Applies to all hooks; it predates this change.
- If halo1.dll has already been unloaded when `UninstallHalo1Hooks` runs (`dllmain.cpp:436-437`), `MH_DisableHook`
  fails its VirtualProtect. `MH_RemoveHook` then keeps the entry.
- On a reload at the same base address, `MH_CreateHook` returns `MH_ERROR_ALREADY_CREATED`, and the kill hook stays
  off for the rest of the session. The "Kill hook not installed" line appears, but the cause does not.
- Fix: print the `MH_STATUS` in `Hook()` (`kill_hook.cpp:156-167`). Also say in the playtest checklist that this line
  means a restart is needed.

**m3. Shutdown deletes the pipe object before removing the hooks.**
- Where: `dllmain.cpp:520-527`; predates this change.
- On a FreeLibrary eject, a game thread can reach `Report` and use the freed `PipeClient`. The kill hook is by far the
  most frequent caller.
- This does not happen on a normal process exit, because the other threads are already dead then.
- Fix: call `UninstallAllHooks()` before `g_pipe->Stop(); delete g_pipe`.

**m4. Events are silently dropped while the pipe is down, which can mislabel a mission.**
- Where: `kill_hook.cpp:132`.
- The DLL connects once, 5 s after start, and never reconnects.
- If the launcher restarts, or the pipe breaks mid-mission, the mission's checks show as `partial` or `not_seen`
  instead of `untested`.
- Fix: have the launcher write `{"ev":"pipe","state":"connected|disconnected"}` lines. reachability.py should then
  mark a mission `untested` if a disconnect falls between its `mission_load` and its `mission_end`.

**m5. A ParseAiEvent rejection throws away the whole event.**
- Where: `pipe_protocol.cpp` range checks.
- One garbage s16 (sq, pl, living or total < -1) drops the entire event, with only a single stderr line.
- No test feeds the parser the DLL's own `snprintf` format string, so the two can drift apart.
- Fix: put the format string in a header shared by the DLL and the tests (or copy it into a test with a comment
  naming `kill_hook.cpp:134`). Count rejected events and log the count in telemetry.

**m6. `docs/telemetry-format.md` no longer matches the output.**
- `spawned` is the squad total, which is alive + dead + erased (QA #8). It is not the number ever spawned.
- `pl`, `var_handle` and `tid` are written but not documented.
- `session` is never written (noted in the phase 4 report). As a result the logs carry no MCC build tag, and data
  from two builds cannot be told apart.
- `swarm` is always false (see M1).
- Fix: update the doc. Write `session` with the launcher version and the `build_fingerprint` tag at TelemetryLog
  creation.

**m7. The mission name is never cleared.**
- Where: `ap_bridge.cpp` MISSION_LOAD handling.
- `m_mission` is not cleared on MISSION_COMPLETE, and it is not replaced when a MISSION_LOAD fails to parse. Events
  between a mission end and the next valid load are tagged with the previous mission.
- The risk is low because the CE UI map has no AI.
- Fix: set `m_mission = ""` when parsing fails.

**m8. ce_symbols can skip a RipLoad without reporting it.**
- Where: `ce_symbols.py:51-54`.
- A RipLoad whose name lacks a `From<Died|Cnt|Erase>` suffix, or that the regex misses, is skipped silently.
- The baseline comparison and the test's `len(out) == 7` catch this today.
- Fix: make it an error when the number of loads parsed differs from the number of `constexpr RipLoad` lines.

## Phase 4 playtest checklist
- Confirm `[hook] (kill) installed` appears after every mission load. The engine-object reinstall runs often.
- Until M1 lands, treat these as unreliable: milestone totals (allies are counted, and reverts duplicate deaths), the
  encounter `seen` status, and anything about `unit_kill` or swarm deaths.

## Re-review (delta only, 2026-11-21)

I checked the rewritten `kill_hook.cpp`, `HaloAP_Shared/shared/ai_event_format.h`, the dllmain shutdown order, the
launcher's 13-key parser and its wiring (`ap_bridge`, `main.cpp`), `reachability.py` and the `ce_symbols`
rebaseline. To do so I ran the ce-symbols gate again (0 errors, 9 symbols, matches the baseline) and the python
unittest suite (OK). I also decompiled actor_kill (0xc03f58) again.

**Verdict: all majors and minors are closed, and nothing blocks the playtest.**

| Item | Status | Evidence |
|---|---|---|
| M1 fields | **Closed** | `ah`, `unit` (+0x10), `ekf`, and `el`/`et` (enc +0x28/+0x18, read after the original returns) are sent. The launcher adds `gen`. |
| M1 object-table read | **Correct** | It matches 0xc03f58 exactly: `hdr = [0x1c42248]`, `off = *(i32*)(hdr + *(i32*)(hdr+0x34) + 8 + (unit&0xFFFF)*0xC)`, `flags = *(u16*)([0x2d9cdf8] + off + 0xF6)`, with `off == -1` meaning no object. `\|= 0x20` is a kill and `0x40` is silent, so `& 0x60` is right. The script `unit_kill` offset agrees: +0xC2 from obj+0x34 is obj+0xF6. The RIP loads at died+0x58 (`4C 8B 35`, 0xc04124) and died+0x62 (`48 8B 3D`, 0xc0412e) match the disassembly. |
| M2 | **Closed** | Only catalog-squad deaths count. An encounter is `seen` only when `el==0 && et>0` after one of those deaths. Milestones are deduplicated by (file, gen, ah), which also covers checkpoint reverts that reuse a handle. |
| M3 | **Closed** | The patterns are 0x69 and 0xC7 bytes, and their bytes match my earlier dump. They now cover +0x28 and +0x4C (died), and enc+4/+6, `shl 5`, the squads load at +0x97 and +0x16/+0x18/+0x1A (count). The header comment now lists accurately what is pinned and what is not. |
| m1 | **Closed** | The original pointers are never cleared and are always called. MinHook writes the new trampoline on reinstall, and `g_pipe` is copied once. |
| m2 | **Closed** | `MH_STATUS` and its text are logged. |
| m3 | **Closed** | `UninstallAllHooks()` now runs before `g_pipe->Stop()/delete`. |
| m4-m8 | **Closed** | Pipe state lines, a rejected count per mission, the shared format string tested with snprintf round-trip, the doc rewrite, `m_mission` cleared, and the ce_symbols count check are all in. |

**Crash and corruption risk in the new code: none found.**
- `UnitKillFlags` runs inside `ReadActor`'s `__try`, and SEH covers the callee frame.
- `ok` is set before the kill-flag read, so a fault there still reports with `ekf=0xff`. That is the intended
  sentinel, and it cannot be confused with real values (0, 0x20, 0x40 or 0x60).
- `ReadCounts`' `__except` keeps any `el`/`et` already read and sets the rest to -1. That is harmless.
- The address globals are not cleared after uninstall. Only a detour already in flight can see them, and every
  dereference of them is inside `__try`.

**Format agreement: OK.**
- The DLL passes 14 arguments in key order (`%s`, ah, unit, enc, sq, pl, var, fl, ekf, living, total, el, et, tid).
- The types match the conversions: `%08x` takes u32, `%02x` takes `&0xFF`, `%lu` takes a DWORD.
- The worst-case message is about 165 characters, under the 256-byte buffer.
- The parser's ranges accept every value the DLL can produce except garbage s16 values below -1. Those are now
  counted as `rejected`.

**New minors (none block the playtest):**
- n1. `APBridge::m_pipeUp` (`ap_bridge.h`) is a plain bool written from two threads: the pipe thread on HELLO, and
  the monitor thread or `Stop()`. That is a data race, and it can produce a duplicate `pipe` line. Fix: make it
  `std::atomic<bool>`, or take the telemetry lock.
- n2. `reachability.py` does not use `ekf`. Squads emptied by script `unit_kill` (`ekf=0x20`) will show as `seen`.
  That is true for reachability, but Phase 5 should decide whether those checks should be granted automatically.
  Report `ekf != 0` deaths separately in the playtest summary.
- n3. Runtime questions for the playtest:
  - whether obj+0xF6 still holds 0x20 when actor_died runs for a `unit_kill` death;
  - whether `ah` values repeat after a checkpoint revert. The milestone count relies on this; the launcher reports
    raw and unique counts side by side.
