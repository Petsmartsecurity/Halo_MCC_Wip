# QA 8.H2.7b: Halo 2 observe-only build (DLL working tree + launcher f930f3e)

Reviewer: QA subagent, 2026-11-22. **Verdict: GO for the first in-game session, with the `Telemetry` seed (skullsanity off), after repackaging DLL and launcher together.**
Counts: Blocker 0, Major 1 (does not apply to the Telemetry seed), Minor 8, Nit 9. Fix m1 (game tick) first if possible: it is the one gap that makes session data ambiguous.

Method: own disassembly of `halo2.dll` (VS `dumpbin /disasm`, whole .text, instead of Ghidra) and of the MCC exe's chapter-tab function; **a scratch harness** that links the real `h2_observe.cpp` + `pattern_scan.cpp`
+ vendored MinHook against a real mapped copy of `halo2.dll` (`LoadLibraryEx DONT_RESOLVE_DLL_REFERENCES`, no DllMain, fake pipe) and runs attach, detours, unload, reload; compiled-code listing (`/FAs`); 13 mutations of a scratch `h2_observe.cpp`;
`tools/run-gates.ps1` (14/14 PASS, 124 s). Not done: no game run, no AP server, no real MCC thread load, no real halo2 DllMain, launcher bridge (`ap_bridge.cpp`) only read.

## Major
**M1. "Changes nothing in Halo 2" is not true for seeds with skullsanity on (pre-existing CE code, `dllmain.cpp` `ApplyForcedSkulls()` each loop, `skull_hook.cpp:459-492`).**
The forced-skull writer rewrites MCC's skull bitmask every ~2 s unless `g_inMission`; `g_inMission` is set only by the CE hooks, and is forced false when halo1.dll unloads, so it runs during Halo 2 missions too.
With tier 1-3 that writes a game state value while H2 is played (ADR-004 decision 5). Not checked: whether halo2.dll reads that mask live. Tier 0 returns at once, so the Telemetry seed (`skullsanity: "off"`) is safe.
Fix: skip the call while halo2.dll is loaded and halo1.dll is not (one condition in the loop), or track H2 in-mission from game_start. Until then: do not run the H2 build on a skullsanity seed.

## Minor
- **m1. No game tick, so checkpoint reverts are invisible.** Dying and auto-reverting uses 0x67a950/0x6affd0 directly: no shell message, no game_start, no load (7a QA M2). The same actor handle can then die again, and after a restore a *different* actor can reuse handle+salt; nothing in `died`/`title`/`complete` tells the two runs apart.
  `h2-kill-path.md` section 11 asked for the tick on every record. Cheap and safe: `game_time_get` = 0x706860 (`48 8B 05 <rip> 8B 40 08 C3`, variable 0x15FE008, tick at +8), reached from the already verified `unit_die` match: `E8` at +0x12F (0x8f6bbf) -> 0x706860. Resolve like the other anchors (check E8, then the opcodes
  `48 8B 05 .. 8B 40 08 C3`, target inside the image), null-check, SEH read, add `tick=` to every event. A tick that goes backwards within one game_start = revert. Add it to the gate.
- **m2. Reattach after a foreign prologue change orphans the working hooks** (`h2_observe.cpp` `CheckIntegrity` -> `ForgetModule` -> `Attach`). Harness: overwrite one target's first byte; result `on=- off=<all six>:none`, act/kill/load/reset = 0, while the other five functions still start with E9 and their detours still run.
  From then on every death is `kind=unknown` with `unit=- bad=1`, starts are `kind=other`, and `UninstallH2Observe` removes nothing (g_on is false). No crash. Only happens if something else patches these functions.
  Fix: in CheckIntegrity, when the identity is unchanged and at least one target still starts with E9, drop only the changed hooks and keep anchors; do a full re-attach only when ALL prologues are pristine (that is what a reload looks like).
- **m3. A scan that fails once is final for the module's life.** The worker can see halo2.dll while the loader is still working on it; `SafeCount` then reports "ambiguous" on an unreadable page, or finds 0 hits, and nothing rescans until the identity changes. Fix: if any item is off, retry the not-installed ones a few times (for example at 2 s and 10 s), skipping installed targets.
- **m4. The pin covers the whole scan.** Measured attach time: 385 ms (first), 513-697 ms (reload) on an idle machine; more in the game. While pinned, an MCC `FreeLibrary` does not unload: a following `LoadLibrary` would get the old instance with its old globals, and the real DETACH then runs on our worker. Also all `printf`s run while pinned:
  a text selection in the DLL console (QuickEdit) blocks them and holds the pin with no limit. I agree pinning is needed around MinHook (it reads/patches without SEH; unpinned is worse). Fix: scan and print unpinned (reads are under SEH; wrap the PE-header reads of `FindUniquePatternInModule` too), re-check identity, pin only around create+enable (a few ms each).
- **m5. Completion state can go to the DLL out of order (`ap_bridge.cpp:18-34`, CE regression, small window).** The old code held `m_checkedMutex` from read to send. Now pipe thread (`SendLocation`) and poll thread (`OnLocationChecked`, `OnSlotConnected`) copy, build and send without a common lock, so an older `COMPLETED:`/`FINAL_MISSION:` can be sent last and stays until the next change.
  Worst case: the final mission stays locked until the next check or reconnect. Fix: a dedicated `m_sendStateMutex` held across copy + build + send (taken first, never inside the others).
- **m6. Seed change in one launcher run still carries items** (commit title says no state is carried): `m_itemBuffer` is never cleared, so `ReplayBufferedItems` re-sends the old seed's items, `m_skullsanityTier` keeps the old value if the key is missing, and the DLL's own `ItemHandler` is never reset. Pre-existing; `m_checkedLocations.clear`, `Bind` clear, goal flags and kill history are right.
  Fix: clear `m_itemBuffer` where `m_checkedLocations` is cleared (items arrive after slot connect); the DLL needs a reset message or a restart note.
- **m7. The `h2-symbols` gate does not cover what it looks like it covers.** Mutations that FAIL as they should (8): pattern byte, pattern swapped to another function, RIP opcode, RIP offset, kill ret, load ret, renamed pattern, RipLoad written in another number format. Mutations that PASS (5): detour table entry, `kPatText` order, `kHdrName`, `kActorUnit`, `kActorSize` (struct offsets),
  (a byte widened to `?` while still unique also passes, which is fine). A missing baseline file also exits 0. I checked the mapping by running it (harness: shell/title/complete/died arrive with the right event; install RVAs equal the baseline).
  Fix: compare `kActorSize` with the imul in `kDiedPattern`, `kGDifficulty`/`kGMode` with the bytes of `kDifficultyPattern`, pin enum/`kPatText`/`kDetours` order with a source check, and fail on a missing baseline unless `--write`.
- **m8. User-facing instructions are missing.** `docs/PLAYTEST.md` is CE only, `docs/telemetry-format.md` does not list the H2 events/fields (only the stage report does). Before the session: what to play, use the Telemetry seed, expect `[h2] hook ... installed` x6 in the DLL console, and the copy target for the files.

## Nit
- n1. `ReadIdentity` after a base-changed reload: MinHook entries at the old base stay enabled; `MH_Uninitialize` then stops at the first of them (harness: returns 10, MEMORY_PROTECT) and, if other code is mapped there, would write 5 bytes into it. Shutdown only; the worker's shutdown path does not run on a normal game exit anyway (ExitProcess kills the worker before DLL_PROCESS_DETACH).
- n2. Use-after-free window: a detour that loaded `g_pipe` before `UninstallH2Observe` nulls it can call `SendAsync` on a freed client; `MH_RemoveHook` frees trampolines while `DetourGameStart`/`DetourStartForMap` can be about to call them. Same class as the CE hooks, same unreachable path as n1. If it ever becomes reachable: leak the PipeClient.
- n3. `died`, `game_start`, `load_result` are post-hooks: a crash inside the original loses the line that would explain it. Consider a `died` pre-message only if a session crashes there.
- n4. `shell` could log `ret` (both call sites are tail `jmp`, so `_ReturnAddress()` is the host caller): free, answers "who posts it" (section 9.8). Thread names (9.10) are not logged; `GetThreadDescription(GetCurrentThread())` once per new tid would do it.
- n5. Shell rate is unknown. If MCC posts per frame, each message is an alloc + lock + pipe write + flushed JSONL line + launcher console line. Cheap guard: after N identical ids in a row, send only a count.
- n6. A blocked launcher console (text selection) stops the pipe reader; the DLL queue then grows (not bounded). H2 volume is low, same as CE.
- n7. A CE-era build reading a file with `GOAL:CE` drops the flag (downgrade only).
- n8. `test_h2_symbols` 25 s of 124 s gate time: acceptable; resolving only the mutated symbol in the five mutation tests would cut most of it.
- n9. `run-gates.ps1` h1-catalog line lost its column alignment.

## 1. ABI: verified against the bytes
| Target | Callers (whole-.text search) | After the call | Result |
|---|---|---|---|
| 0x6a6170 game_start(RCX) | 2 calls: 0x34cb9, 0x37089 | next: call 0x6a5db0 (takes nothing), RAX unused (ends in tail jmp 0x6d330) | void ok; no volatile-register reliance |
| 0x37080 (RCX) -> AL | 1 call 0x3533f | `test al,al`, then `mov rcx,rdi` | bool ok; compiled detour keeps AL (`movzx ebp,al` ... `movzx eax,bpl`) |
| 0x356e0 () | 1 tail jmp 0x6a7b7c | caller frames 0x7899bd / 0x87e146 reload registers | `_ReturnAddress()` = 0x7899bd (script) or 0x87e146 (event), as the QA doc says |
| 0x6f5280 (CX) | 1 call 0x7898e5 | `xor edx,edx; mov ecx,ebx` | zero-extended u16, ok |
| 0x3a2d0 (ECX, RDX) | 2 tail jmps 0x3ae15, 0x5404f (both only shift `this` away) | returns to the host | RAX passes through (original is the last call; only the cookie check follows) |
| 0x624b20 (ECX) | 8 calls, the list in 7a-QA M5 is complete; no jmp, no lea | every site re-reads from non-volatile registers (EBX/ESI/EDI/R13/R14) | ok |
No XMM or stack parameters. Interprocedural register reliance (LTCG callers using RCX/RDX/R8-R11/XMM0-5 after the call without reloading): none at any of the 14 sites. Patched 5 bytes: whole instructions, no branch into them. The load return address is in the original body (trampoline moves 6 bytes; call is at +9). `unit_die` is not hooked, so 0x8f6bb4 is exact.
Field widths: mode is read by the game as dword (`mov eax,[rdi]`), +0xA4 dword, +0x2C6 word, +0x1808/+0x1818 byte: match. Control Flow Guard is off in halo2.dll.
## 2. SEH, stack, locks
`__try` functions hold no object with a destructor (`SafeCount` takes pointers; a fault in `CountMatches` leaks one vector at most). Detour frames are at most 592 B plus `ReadStart` about 600 B; no `_chkstk`, no statics; Msg and all buffers local. Originals are never inside `__try`. Game threads take one short mutex and allocate one string; no `printf`.
Not-connected: nothing is queued (counted in `drop`). Freeze window: MinHook allocates/snapshots before suspending and frees its private heap after resuming, and the worker holds no lock a frozen thread could own: no deadlock, also when the frozen thread holds the loader lock.
## 3. MinHook lifecycle (harness, real bytes)
| Case | Result |
|---|---|
| first attach | 6/6 hooks E9, all anchors 1, RVAs equal the baseline |
| idle | no tick over 1 ms (25 ticks, includes one integrity check) |
| unload seen, reload same base | `unload`, ALREADY_CREATED -> remove -> create works, 6/6 E9, detours fire |
| reload same base between polls | found by the prologue check within 2 s, `reattach`, 6/6 |
| reload at another base | 6/6; old entries stale (n1) |
| foreign patch of one target | degraded, no crash (m2) |
GetModuleHandle race: patching before DllMain finishes is harmless (code pages are mapped and relocated; no branch into the patches); a half-mapped module fails closed (m3).
## 4. dllmain / select block / ItemHandler
- H2Tick only in the sleep slices; CE cadence unchanged (one late poll of 0.4-0.7 s per H2 load). CE `retry 10 x 500 ms` delays H2Tick by up to 5 s, only with CE loaded.
- `> 20` branch: **no double populate**: the exe function (0x50bdc0) calls the list's vtable +0x70 (right before the add slot +0x78) first, the same as on the existing `<= 8` path (H: it is the clear). The `$CHOOSE_MISSION` branch (hash 0x6FDD6E37) allocates `handleArrayMessage` once per mission in its loop and nowhere else in that branch;
  the second per-item alloc (20 for 10 missions) is the upstream comment, not re-derived, so "CE = 20, H2 = 30" is H. Rally-point items use another type (`populateTrallyPoint`), so rally lists should stay at or below 8 counted allocs and unfiltered (R). Watch in the session: H2 mission list shows all 15, CE list still hides locked ones, rally points all there; DLL console prints the alloc count.
- The branch matters for the Telemetry seed: The Maw (index 9) is locked until the other nine are done, and the filter would have hidden H2 entry 9.
- `FINAL_MISSION:-1`: all readers handle -1; `H2_COMPLETED:` cannot be taken for `COMPLETED:` (prefix test at 0). Values 0..9 and >= 10 behave as before.
## 5. Launcher
- Lock rules hold: m_progressMutex and m_pendingMutex are never nested; m_killMutex -> m_checkedMutex/m_pendingMutex order kept; GOAL only on the poll thread, request re-raised on each connect, not consumed while disconnected.
- Goal across reconnects and seeds: early finals are kept until the first Configure, then become flags after Bind; same-path Bind keeps memory; other-path Bind drops pending/confirmed/goals (already saved in the old file). Legacy `GOAL` reads as `GOAL:CE`. Old seeds (no `ce_enabled`) keep The Maw default. Old unknown final name used to become index 0 (bug), now none.
- CE messages: same text, same order (`COMPLETED:`, then `FINAL_MISSION:`), H2 lines only with H2 on. m5 is the one regression.
- `H2:` lines: telemetry only, valid JSON, <= 399 chars against the 4096 pipe limit; kill tracker and `gen` untouched. An old launcher with the new DLL would only print them: package both.
## 7. Can the session answer the open questions?
| Question | Answerable |
|---|---|
| base-hooks 9.1 install, 9.2/9.9 options + difficulty, 9.3 code vs header, 9.6 final mission, 9.11 reload, 9.12 MP/menu mode | yes |
| 9.4 counts per scenario | yes for load/reset/pause-menu revert (shell 3); **death revert: no (m1)** |
| 9.5 one `complete` per mission, what follows | yes (0x6a7ad0 entry count: no) |
| 9.7 title order | yes; dropped titles and 0x6f5310: no |
| 9.8 shell ids | yes (slot 9 string: no); caller n4 |
| 9.10 threads | ids yes, names no (n4) |
| kill-path 11.1 actor fields, kill/erase source, swarm flag, 11.7 character handle | yes; unit kill flags and damage owner (R2, R3): no, deliberately build 2 |
| 11.2-11.5, 11.9 (unit_die nesting, evaluators, spawn/migrate, direct delete) | no, deliberately build 2 |
## Conditions for GO
1. Telemetry seed (skullsanity off) or M1 fixed. 2. Repackage DLL and launcher together (dist/ still holds the old pair; this review changed nothing there). 3. m8 notes for the user. 4. Strongly recommended, small: m1, m5. The rest can follow the session.

## Re-check of the fixes (mcc-ap ffd2ef9, root e50807a), 2026-11-22
**Verdict: GO for the first Halo 2 session** (Telemetry seed, DLL and launcher repackaged together into `dist/HaloAP-playtest/` first). Every finding of the first review is fixed or answered. New: Minor 2, Nit 2, none blocking.
Method: scratch harness rebuilt with the new `h2_observe.cpp`/`pattern_scan.cpp`/MinHook against the mapped halo2.dll copy. The fake time-globals pointer was set to 4242, and the shell_message IAT (SList pop/push) was pointed at counters, so its original ran to the end.
Also 11 gate mutations re-run, launcher delta read, `test_h2_symbols` timed. Gates: the coordinator's run (14/14), not repeated here.

| Item | Harness / review result |
|---|---|
| attach + m1 tick | 6/6 E9, anchors hdr g act tick kill load reset = 1; events carry `tick=4242` (read through the resolved 0x15FE008 + 8) |
| unload, same-base reload, between-poll reload, other base | all 6/6 again, same events as before (`unload`/`reattach`/`attach`+`install`) |
| m2 foreign patch of level_complete | `hookdrop dropped=level_complete`; title and shell detours keep working, with tick and anchors; uninstall restores the other five (`48 40 c3 40 48 40`, the foreign byte left alone) |
| m3 forced first-scan failure (page made NOACCESS during attach) | pass 0: all `ambig`, nothing installed, anchors 0, no crash; restored, then at ~2 s `install pass=1`: 6/6 and every anchor |
| m4 pin only around MinHook | module unloaded by another thread 30 ms into the scan: `changed while scanning; will retry`, no fault, no hooks; then `unload` path. Scan + prints are unpinned (code read: the pin holds create/enable only, no printf inside) |
| n5 shell coalescing, 8 threads x 20 000 calls | 160 000 originals ran (push = pop = 160 000), no crash, 13 724 lines (ids flapping between threads defeat the coalescing, as expected) |
| m5 `m_sendStateMutex` | taken first and only in `SendCompletionState`; callers hold no lock (SendLocation path with m_killMutex uses notifyDll=false; ReplayBufferedItems now drops the item lock first, which also removes the old item -> checked lock nesting). No inversion found |
| m6 item buffer | cleared on seed change under m_checkedMutex -> m_itemBufferMutex (no reverse order anywhere); the DLL keeps what it already got (documented) |
| M1 skull forcing | `if (currentHalo1 || !GetModuleHandleA("halo2.dll"))`: correct if MCC unloads halo1.dll when Halo 2 starts (R) |
| m7 gate | now FAIL as claimed: detour order, kPatText order, Orig index, kActorSize, kGDifficulty, tick call offset, missing baseline. Still PASS (no byte anchor): kHdrName, actor field offsets, G run/won, opts offsets. `test_h2_symbols` 25 s -> 11 s |
| m8 PLAYTEST | Halo 2 section present and matches the build |

### New Minor
- **r1. Coalescing hides repeated meaningful shell ids.** Sequence 1,3,3,3,4 gives `msg=3` then `msg=3 rep=2 flush=1`: the 2nd and 3rd revert/restart have no own line and no tick (`DetourShell`). The session plan asks for revert and restart, possibly twice in a row. Also the open count of the last run is never flushed.
  Fix: never coalesce 2, 3, 4, 0xD (or send the first 8 of each run).
- **r2. M1 depends on halo1.dll being unloaded while Halo 2 runs.** If MCC keeps it loaded, skull forcing still runs in Halo 2 for skullsanity seeds. Harmless for the Telemetry seed. In the session, note whether the DLL console prints `[monitor] halo1.dll unloaded` after picking Halo 2.

### New Nit
- **r3.** `UninstallH2Observe` leaves the anchors and `g_addr` set, and a later pass 0 starts from them (`Derived d` copies the g_ values). After uninstall that would keep stale anchors. Only reachable after shutdown. Fix: call `ForgetModule()` in uninstall.
- **r4.** The `install` and `attach` lines carry `tick=-` (the time globals are not set yet at attach). This is expected; read it as "no tick yet", not as an error.
