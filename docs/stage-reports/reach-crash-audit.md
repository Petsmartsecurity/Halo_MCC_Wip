# Reach crash audit (2026-12-06): does HaloAP corrupt memory while Reach runs?

Scope: `mcc-ap/HaloAP_DLL/hooks/reach_observe.cpp` (+ `reach_observe_logic.h`, `odst_observe_logic.h`, `h3_observe_logic.h`),
`hooks/module_observer*`, the console tee (`console_log*`, forced include), compared with `hooks/odst_observe.cpp`. Read-only audit;
no code changed. Crash facts: `docs/stage-reports/playtest-2026-12-05-reach-nightfall-crash.md`.

Method: source read, plus read-only byte dumps of `haloreach/haloreach.dll` (sha256 738dd2d2..., the fingerprinted build) at every
direct call site of every hooked function, and `dumpbin /disasm` of our own `mcc-ap/x64/Release/HaloAP.dll` + PDB. Scratch scripts
only (session scratchpad), nothing in the repo or the MCC install written.

**Verdict: hypothesis CONFIRMED, with a concrete mechanism.** The Reach `game_won` hook targets the *impl* 0x59330, a small function
called directly. haloreach.dll was built with whole-program register allocation: two of its callers keep live values in the
**volatile register R10** across the call, because the compiler knows 0x59330 never touches R10. Our C++ detour does
touch R10, so both callers continue with garbage in R10. One passes it to the HaloScript engine as a thread handle, and the other
uses it as a pointer for a 4-byte write of zero. Both paths ran right before the two crashes.

---

## Findings, ranked by likelihood of causing these crashes

### F1. DetourWon clobbers R10; the script-path caller then calls `hs_return(garbage thread, 0)`. Explains crash 1. Confidence: HIGH

- Our code: `reach_observe.cpp:33-34` (kWonPattern = the impl, `game_won_impl` 0x59330), `:353` (Fn4), `:442-469` (DetourWon).
  `DetourWon` runs the original at `:446` and then does a lot more work: `ReadGlobals`, `GateOf`, `Msg::Add` (vsnprintf),
  `Send` -> `PipeClient::SendAsync` (std::string heap alloc/free, mutex, condition variable). All of it is legal x64 ABI code that
  freely overwrites R10/R11. Confirmed in our binary: `HaloAP.dll` (mcc-ap/x64/Release, PDB symbols) Reach `DetourWon` at RVA 0x1DA70
  calls the original at 0x1DAF0 and then writes r10d at 0x1DBB4/0x1DBB7 (`mov r10d,r15d; cmovne r10d,[rsp+6Ch]`) and
  0x1DE93/0x1DE9A, before the CRT/ntdll calls in Add/SendAsync/free.
- Game side, the `game_won` script evaluate 0x1b0810 (bytes verified):
  ```
  1b0814  mov  r10d, edx          ; HS thread handle kept in VOLATILE r10
  1b0817  call 0x586c4            ; globals_valid (does not touch r10)
  ...
  1b084c  call 0x59330            ; game_won_impl  <-- our detour runs here
  1b0851  xor  edx, edx
  1b0853  mov  ecx, r10d          ; reads r10 after the call
  1b085a  jmp  0x85de0            ; hs_return(thread = ecx, value = 0)
  ```
- `hs_return` 0x85de0 looks the thread up through 0x85754: `index = handle & 0x7FFF`, element = array + index*0x52C, bit 15 picks
  one of two arrays. It does **no salt check and no bounds check**. A garbage handle therefore resolves to an arbitrary "thread" up to
  ~42 MB past the HS thread array. hs_return then reads that "thread's" frame and type words and writes the return value through them.
  This is a wild read/write in the game's own memory. Meanwhile the real calling thread does not get its return that tick.
- Fit with crash 1: the Nightfall line `won first=1 src=script ret=1b0851` is exactly this call. About 14 s later MCC died *inside the HS
  return/type-cast path*: the top frame +0x85eb2 is inside `hs_return` 0x85de0, and the fault 0x86ca6 is the cast table
  `haloreach+0xc1b040[(int16)type*0x59 + 4]` with garbage type 0x9b14. That is the signature of a corrupted HS frame or value type.
  There is no HaloAP frame on that stack because the corruption happened 14 s earlier. Winter Contingency survived the same path. That
  fits too: the damage depends on whatever value ntdll/CRT happened to leave in R10, so it is non-deterministic.
- Fix: never hook the impl with a C++ detour. Either (a) hook the `game_won` **evaluate** 0x1b0810 instead. It is reached only by an
  indirect call through the HS function table, so the full ABI applies, the same as ODST's `game_won` hook and Reach's own `title` hook.
  Every call to the evaluate is the script path, so no return-address classification is needed. The cost is that the forced, net, packet
  and ending callers are no longer logged. Or (b) put an asm thunk in front of the C++ handler that saves every volatile GPR and XMM0-5
  at entry and restores all of them except RAX before returning. Interim step: drop P_WON from the Reach hook set (it is observe-only).

### F2. Same clobber at the forced-end caller: `and dword [garbage_r10 + 0x1EABC], 0`. Best candidate for crash 2. Confidence: MEDIUM-HIGH

- Game side, the game-end handler 0x35538 (bytes verified):
  ```
  355d9  mov  r10d, 48h
  355df  mov  r10, [r10+rax]                ; r10 = game globals G (volatile)
  355e3  cmp  byte [r10+1EAB8h], 0 ; jne skip
  355ec  call 0x59330                       ; our detour (ret 0x355f1 = src=forced)
  355f1  and  dword ptr [r10+1EABCh], 0     ; 4-byte ZERO WRITE through the clobbered r10
  ```
  Each time our detour is entered from this site, the game then zeroes 4 bytes at (whatever R10 our code left) + 0x1EABC. At return
  R10 usually holds a leftover from RtlFreeHeap/ntdll (the last thing DetourWon does is free the std::string). That is often a heap
  address, so the write most likely lands in the CRT/process heap (block data or heap metadata). If it were unmapped, MCC would have
  died at once at haloreach+0x355f1. That was not seen, so the write landed somewhere mapped.
- Fit with crash 2: session 2 logged `won src=forced lost=1` (m20 restart/quit), then quit to the menu, then re-started m20. MCC then
  died in **ntdll+0x55ccb, a heap routine, on a D3D11/NVIDIA render thread** while reading a bad address (0xc24e3f50). That is the
  classic delayed symptom of earlier heap corruption, detected by whichever thread next touches the damaged block. It is not proven:
  we have no R10 value from the dump. But it is the only write path from our side, it ran just before the crash, and it matches.
- Fix: the same as F1. Hooking the evaluate removes this caller from our hook entirely.

### F3. Latent same-class risk in every other "direct-call" hook (all games). Confidence for these crashes: LOW; as a defect: MEDIUM

- The class: any C++ detour on a function that is reached by direct `call rel32`, in a binary built with whole-program optimization,
  can break callers that keep values in volatile registers across the call. That covers a register (`R8-R11`, `RCX`, `RDX`) or XMM1-5.
- Checked for Reach (the first instructions after each return address; full liveness was not traced):
  game_start (0xa2c93, 0xa315a), change_immediate (0xa2e6a, 0x16c6c, 0xa406b), revert (0x33b51, 0x35587), restart (0x33bc7),
  segment (0x1b5b8a), actor_died (0x489f72, 0x6aa461) and all 9 actor_delete sites: **no read of a volatile register before it is
  written**. game_won_impl's other callers 0x7bad0, 0x18d128 and 0x3a4097 are clean too. Only 0x1b0851 and 0x355f1 (F1, F2) are
  affected. These targets are large functions that call much else, so the compiler cannot assume they preserve volatiles. 0x59330
  is a tiny leaf-like function, which is why it is the one that broke.
- ODST hooks 0x10b560 (level_advance) and the gp/beacon/audio impls by direct call. One spot check: the level_advance caller 0x2267c5
  uses only EBX, so it is clean. Not exhaustive.
- Fix: add a gate (for example `tools/shared/check_hook_callers.py`) that disassembles every direct call site of every hooked target
  in every game DLL and fails if the code after the return reads a volatile register (other than RAX/XMM0) before writing it. Prefer
  hooking script evaluates (indirect) over impls.

### F4. MCC-menu code calls UE4 `ProcessEvent(SetVisibility)` from a fresh non-game thread. Confidence for these crashes: LOW

- `hooks/mission_select_block.cpp:348-411` (CollapseGameModeButtons) is run by `CollapseThread` (`:417-429`), which `DetourMenuNav`
  starts with `CreateThread` (`:493`) on each navigation to a "HALO..." game button. It walks GUObjectArray without the UObject lock
  and calls `ProcessEvent` (`:401`) off the game thread. UE4 is not thread-safe there: this can race Slate, the allocator and the
  renderer. That is a real hazard. But it is not Reach-specific, it ran in every earlier CE/H2/H3/ODST session, and it fires on
  game-button navigation, not on mission start. It is listed because crash 2 was a render-thread heap fault. Fix later: post the
  collapse to the game thread (or hook a game-thread tick) instead of `CreateThread`.

### F5. Skull mask write at the menu (`skull_hook.cpp:460-492`, called from `dllmain.cpp:536-539`). Confidence: LOW

- This writes MCC's skull bitmask (`*bitmask = updated`) when no game DLL is loaded and the skullsanity tier is non-zero. It is a single
  aligned 8-byte write to a resolved global and runs for every game. It is not a heap or script corruption path. Listed only because it is
  the only other write into game/MCC memory on the paths that ran.

---

## What Reach does that ODST does not (point 4)

- **ODST hooks the `game_won` script evaluate** (`odst_observe.cpp:37-38, 440-446`; an indirect call through the HS table, so the full
  ABI applies). **Reach hooks the impl** 0x59330 (`reach_observe.cpp:32-34`), whose direct callers rely on R10. This is the one
  difference that turns an observe-only hook into a memory corrupter, and it shows up **only on Reach**. Every other Reach detour
  matches the ODST shape and its callers are clean (F3).
- Reach's `title` hooks an HS evaluate (`reach_observe.cpp:475-496`), where ODST's hooks a C function `(u16, float)`. Through an
  indirect call this is safe: arguments CX/EDX/R8B are forwarded, the return is RAX, and the evaluate does not depend on volatile
  registers on entry (prologue `40 53 48 83 EC 20 48 0F BF C1 8B DA 45 8A C8` verified). Calling it from a C++ frame does not upset
  the HS engine: it keeps its own stack inside the thread datum, and evaluates simply return (no longjmp or fiber switch).
- Reach's `revert` forwards Fn4 where ODST's is `void()`. It is harmless: `void(uint flags ECX)` per research, with no stack or XMM arguments.

## Ruled out (with evidence)

- **Buffer overruns in our formatting**: `obs::Msg::Add` (`module_observer_logic.h:23-34`) clamps with `kMsgMax - m_len` and
  never writes past `m_buf[399]`. `FormatRaw` (`odst_observe_logic.h:111-120`): `a[48]` for 2 dwords (needs at most 18), `b[96]` for 7
  (at most 63), `raw[96]` for 8 (at most 71) (`reach_observe.cpp:383-385, 544-545`). `FormatU32` (`reach_observe_logic.h:130-134`): `pb/qb[12]`,
  at most 9. `ReadSegmentName` (`reach_observe.cpp:269-283`): `raw[41]`, at most 40 written, zero-initialised. `SanitizeSegment` checks
  `n + 1 < cap`. `ReadStart` `p[0x105]` loop `< 0x104` then `p[n]=0` (`:194-200`). `SanitizePathTail` checks `n + 1 < cap` with
  `path[40]` (`h3_observe_logic.h:31-44`). `ComputeDerived` notes `snprintf(notes+strlen, cap-strlen)` (`reach_observe.cpp:621`).
- **ChapterSet** (`reach_observe_logic.h:104-123`): fixed `std::atomic<uint64_t>[64]`, CAS insert, a full set returns true without
  writing. Clear from the worker races only on dedupe, never on memory.
- **Writes into game memory from reach_observe.cpp**: none. Every game read is under `__try` (TlsBlock, ReadStart, ReadGlobals,
  ReadScenario, ReadChapterStore, ReadSegmentName, ReadActor, ResolveRip, CallAtTargets). `DataElement` bounds the index.
- **Argument forwarding / prototypes** (against `docs/research/reach-base-hooks.md` section 3): start/change `bool(opts*)`, shell
  `void(engine, int, ctx)`, died `void(u32)`. revert, restart, segment, delete and title all take at most 4 integer arguments, none on the
  stack and none in XMM. The prologues read only their stated argument registers (bytes checked for title, won impl and segment).
  Return values pass through in RAX. MinHook prologue copies: each first-5-byte span ends on an instruction boundary, and the won impl's
  RIP-relative `mov ecx,[rip+x]` is relocated by MinHook (trampoline within 2 GB).
- **Trampoline use-after-free / reattach races**: ForgetModule uses `MH_ForgetHook` (`minhook/src/hook.c:727-749`; it drops the entry
  without freeing the trampoline or writing memory). `m_orig` is never nulled (`module_observer.h:118-120`). Real `MH_RemoveHook` runs
  only under a pin with matching identity (`module_observer.cpp:204-216`), i.e. on the observe_logging off-switch or at shutdown, not on
  the unload/reload that MCC does at every menu return. Pass 0 rescans, and patched prologues cannot match a signature, so there is no
  double hook. Residual (not relevant here): a detour already past its decision but before `Orig()` during an off-switch removal would
  call a freed trampoline slot.
- **Pipe lifetime**: `g_pipe` is deleted only at worker shutdown, after `UninstallAllHooks` (`dllmain.cpp:557-564`). SendAsync is
  mutex-protected (`pipe_client.cpp:344-352`). The queue is unbounded but is not corrupted.
- **Console tee** (`console_log.cpp`, `console_log_fi.h`): two-pass vsnprintf sizing with `va_copy` is correct (`console_log.cpp:66-87`,
  `HaloAP_Printf`). There is no recursion (the tee itself uses fwrite, not printf). `<cstdio>`
  is included before `#define printf`, so no CRT declaration is rewritten, and a bad `std::printf` would fail to compile. No Reach detour
  calls printf (only the worker's `Report`/`Pass` do), so the tee mutex is never taken on the Reach game thread. MinHook freeze
  windows never print (`module_observer.cpp:272`). It ran in the ODST session without a crash. Not a factor.
- **Thread safety of the detours**: game-thread and MCC-thread detours touch only relaxed atomics, stack Msg objects and the
  SendAsync queue. Anchors are committed before any jump exists (`module_observer.cpp:284`).

## Suggested next steps

1. Fix F1/F2: move the Reach won hook to the evaluate 0x1b0810 (new signature = `kWonEvalPattern`, already scanned), or disable
   P_WON now. Rebuild, run the full gate, and replay a Reach mission to its end plus a restart/quit (forced end). Expect no crash.
2. Add the F3 call-site gate for all games' direct-call hooks (CE kill/skull/effects hooks included).
3. The `observe_logging=0` test in the playtest report is still a valid control, but it is no longer needed to decide "ours or MCC's".
