# QA (T2, read-only): PLAN 8.H3.2 Halo 3 observe-only build (mcc-ap c93facf, root 33ccbda)

Reviewer: Opus QA subagent, 2026-11-25. Reviewed: `mcc-ap/HaloAP_DLL/hooks/h3_observe.{h,cpp}`, `h3_observe_logic.h`, the `dllmain.cpp` / launcher
(`ap_bridge.cpp`, `telemetry_log.*`) deltas, `mcc-ap/tests/test_h3_observe.cpp`, `test_pipe_protocol.cpp` delta, `tests/test_h3_observe.py`,
`tools/h3/summarize_telemetry.py`, `docs/PLAYTEST.md` H3 section. Re-verified independently against the installed `halo3/halo3.dll`
(own Python scan of the mapped image, file opened `rb`; Ghidra 12.2 `re-projects/halo3` `-noanalysis -readOnly`). No game launch, no write to
the install, nothing in `easyanticheat/`. Scratch scripts in the session scratchpad only (`qa_h3*.py`, `dec1.txt`).
Gates: `tools/run-gates.ps1` **21 PASS, 0 FAIL** (unit-tests, hook-patterns, h2-symbols, mod-build, native-tests, apworld-tests, ...).

## Verdict
**GO for packaging into the friends release** (DLL and launcher repackaged together through `tools/package-release.ps1`).
Blocker 0, Major 0, minor 5, nit 4. m1 is the only item that can change what a friend sees in Halo 3; it is a one-line check in the first session
(or a one-condition fix) and does not block packaging. Everything else is telemetry quality.

## Independently verified (tried to disprove, held)
| Claim | Evidence (own scan / decompile) |
|---|---|
| 16 signatures unique, at the intended functions | exec sections only (`.text`, as `SafeScan`): start 0x12f778, change_immediate 0x12e6d8, revert 0xb35ac, restart 0xb3740, won 0xf053c, title 0x189114, shell 0xb3e8, actor_died 0x560bfc, actor_delete 0x55f2f0; anchors reset_map 0x12e1dc, change_update 0x12e584, ckpt 0x9e99c, menu 0x12f640, difficulty 0xeff14, unit_die 0x354f70, ai_kill worker 0x560b2c. 1 hit each. |
| Return-address classification | `main_game_start` has exactly 2 E8/E9 refs (0x12ea5e -> ret **0x12ea63** load, 0x12e482 -> ret **0x12e487** reset), no absolute pointer ref; the code's offsets 0x386/0x2A6 land on those E8s. `change_immediate` has exactly 3 callers = update+0x13A (0x12e6be), ckpt+0x8F (0x9ea2b), menu+0x5C (0x12f69c): `src=other` cannot occur from a direct call. |
| Kill vs script kill vs erase | `actor_died` has exactly 2 callers: unit_die+0x358 (0x3552c8) and ai_kill worker+0xA8 (0x560bd4). `actor_delete` has 8 calls + 1 tail `jmp` (0x5610dd, inside actor_died = the died=1 path); 7 of the 8 calls set `xor edx,edx` right before (died=0), the erase wrapper 0x560aa8 also zeroes EDX before 0x560aef. So erase = died 0, never routed through actor_died; DetourDelete skips died != 0. |
| ABI / return values | No caller reads a volatile register after any of the 9 calls without reloading it: start/change callers `test al,al` (bool kept, detour returns the original's AL), won callers `xor edx,edx` / jmp to an epilogue, actor_died callers `or [rdi+168],-1` / `cmp ebx,-1`, revert/restart `cmp/mov [rip],dil`, title `xor edx,edx; mov ecx,ebx`, delete callers reload from non-volatile regs. Ghidra: `game_won` impl is `void(void)`. Title `(ushort, float)`: XMM1 passed through by the typed detour. Shell slot reached only through the vtable (0x761b58 = 0x761b40+0x18). |
| Original called exactly once | Every detour path calls `Orig` once with the received arguments (Delete: 3 return paths, each one call). Detours whose original runs first (start, won, died, delete-erase) do work after it; the callers do not depend on RAX (row above). |
| Difficulty not stale (cf. CE QA 5.5 M1) | `diff` is read from the options **argument** before the original (load = the caller's new options; reset = the copy of G+0x10, i.e. the running load). `gdiff` is read after. Launcher `difficulty` field comes from the first ` diff=` token; ` gdiff=` cannot match it. |
| Struct reads | TLS: `_tls_index` from difficulty impl `8B 0D` -> 0xa39f9c; scenario ptr main_game_start+0x24 `48 8B 05` -> 0xa46a08. Actor path re-read from the erase wrapper bytes: `mov rax,[tls+idx*8]; mov r9,[rax+8]; imul rax,r8,0xaa0; add rax,[r9+0x48]`, index = `movzx r8d,cx`: block+8 / header+0x48 / stride 0xaa0 / low-16 index confirmed. Salt at element+0 is still R (the engine path above does not check it; the code flags `salt=bad` and still logs the handle). |
| No game-memory writes | Code read: no store through a game pointer anywhere; Python gate `test_observe_only_shape` also enforces it. All reads under `__try` (TLS, G, actor, options, scenario, PE headers, call-site scan); no `__try` function owns a destructor-bearing object. |
| Install / uninstall | Same lifecycle as the QA'd H2 set: unpinned scan, identity re-check, pin only around create+enable, `g_orig` stored before enable, failed enable removes the hook, retries at 2 s / 10 s for missing ones only, `DropChanged` vs `Full`, unload -> `UninstallH3Observe` (identity-checked) + `ForgetModule`, `g_orig`/`g_target` never nulled. DLL shutdown calls it before the pipe is freed. |
| won dedupe | Pre-read `G[0xfb80]` (set unconditionally by the impl after `game_globals_valid`, V in Ghidra): `first=1` only when it was 0, repeats logged up to 4. |
| CE / H2 untouched | Only CE-visible change: skull writer now also skipped while `halo3.dll` is loaded and `halo1.dll` is not (`dllmain.cpp:520`); with halo1 loaded it runs as before, so CE cannot lose skull forcing. H3Tick is a `GetModuleHandle` compare when H3 is absent. Every CE hook resolves its module as `halo1.dll` by name (grep), none can bind to halo3.dll. |
| Launcher pass-through | `H3: ` handled at `ap_bridge.cpp:214` by prefix after `MISSION_COMPLETE:`/`H2: ` (also prefix tests); it only calls `TelemetryLog::H3` and returns: no check, lock, goal, kill tracker. Test pins the JSON line. |

## minor
- **m1. The CE mission-select filter can hide Halo 3 missions** (`mission_select_block.cpp:582-599`, pre-existing, but it contradicts "the build changes nothing in Halo 3").
  The exe-level filter runs on every mission list screen (`screenId > 18`) and hides item `n` when CE mission `n` is locked; it re-runs unfiltered only for
  `<= 8` or `> 20` `handleArrayMessage` allocs. 11 H3 missions at the assumed 2 allocs each = 22, so unfiltered **if MCC lists all 11** (Arrival and Epilogue included)
  and the 2-per-item rule holds (both H). Scenario: MCC lists 10 entries (or 1 per item differs) -> 20 allocs -> a friend on a seed with locked CE missions cannot pick some
  Halo 3 missions. Check in the first session: the H3 list shows all 11 and the DLL console prints `... not the CE mission list, re-running unfiltered`. Robust fix: filter only while
  CE is the selected game (or skip the filter while halo2/halo3.dll is loaded and halo1.dll is not, like the skull writer).
- **m2. Summary `loads` counts checkpoint continues twice** (`summarize_telemetry.py:93, 110`). A continue logs `change src=checkpoint` then `start kind=load`
  (same return address, QA 8.H3.1 m3); the summariser adds it to `checkpoint_continues` **and** to `loads` and the difficulty histogram. Fix: remember a pending
  `src=checkpoint` per file and book the next `start kind=load` as the continue only.
- **m3. Summary erase totals stop at 400 per start** (`summarize_telemetry.py:141` vs `EraseLogDue`): after the first 400 only every 50th erase is a line, and the
  summariser counts lines, not `cnt=`. A big despawn (Flood, 100_citadel) is under-reported up to 50x. Fix: report `max(cnt)` per start next to the per-character sample.
  Same shape for shell `rep=` (lines counted, repeat counts ignored): label the shell section "lines".
- **m4. Actor element read is not bounds-checked against the array's capacity** (`h3_observe_logic.h` `DataElement`, `h3_observe.cpp:350`). A wrong handle or layout reads
  `data + idx*0xaa0` up to ~174 MB past the base: SEH catches a fault, but a mapped page yields plausible garbage (only `salt=bad` tells). Telemetry only, no crash; read the
  header's maximum count once the Gen3 header layout is confirmed, or cap `idx` at a sane bound (e.g. 2048).
- **m5. Stale MinHook entries can outlive halo3.dll** (`H3Tick` unload path, same class as H2 QA n1). Hooks of an unmapped halo3.dll cannot be removed and stay "enabled" in
  MinHook's shared table; at MCC exit `MH_Uninitialize` writes their backup bytes back to those addresses, and a later hook of **another** game created at the very same
  address would take the `ALREADY_CREATED` path. Needs an exact address coincidence (or shutdown with halo3 unloaded and something else mapped there); shutdown normally
  never reaches it (ExitProcess). Note only; if ever relevant, mark entries as orphaned instead of re-using them.

## nit
- n1. `start` with `map=-1` / menu starts would show as `map_-1` mission blocks (`summarize_telemetry.py:87`); harmless, label as menu.
- n2. `kOptsZoneSet` (+0x148) and `kOptsInsertion` (+0x15E) are not pinned by bytes or by the 8.H3.1 QA (only +0x3c/+0x40/+0x44/+0x15c are V); fine as raw telemetry, say so in telemetry-format.md.
- n3. `SendAsync(m.Finish())` builds a `std::string` on the game thread (heap + mutex), same as H2; `bad_alloc` would unwind through game frames. Accepted for observe.
- n4. Stage report says "20 PASS"; this run had 21 (gate list grew). Cosmetic.

## Session questions this build can answer / cannot
Answerable: install state per hook, load vs reset vs continue (via `change src`), difficulty order (Easy + Legendary starts), revert/restart/quit/win counts, title order,
kills vs script kills vs erases per character, actor layout (salt), shell ids. Not answerable: team per actor (not logged, derived from character tag), checkpoint
death-revert tick (no tick field; reverts via the revert handler are logged), slot 9 strings. These are listed R items in the stage report; none blocks the session.

## Conditions for GO
1. Package DLL and launcher together through `tools/package-release.ps1` (neutral paths). 2. In the first H3 session confirm the m1 check (all 11 missions listed,
"re-running unfiltered" printed) before friends play H3 on seeds with CE locks. 3. m2/m3 before reading the first session's numbers (or read loads/erases with those caveats).
