# Phase 5.7 QA: log-only swarm (Flood infection-form) deaths

Reviewed: mcc-ap `324d28f` (kill_hook.cpp, ai_event_format.h, pipe_protocol, telemetry_log, ap_bridge, native tests),
root `e5c5f93` (reachability.py, ce_symbols.py/json, tests, docs), `phase5.7-swarm.md`, `h1-kill-path.md` section 7.
Independent evidence: Ghidra decompiles of 0xb04564, 0xc044c8, 0xc0316c, 0xbce76c, 0xc02e48, 0xc03f58, 0xc03ea8,
0xc033a8, 0xb391f0, 0xb03cd4, 0xbfceb4, 0xccfdd4, 0xbce928; Ghidra disassembly of the three call sites; raw-byte scan of
halo1.dll (`scratchpad/qa57/sig.py`). No game run, no MCC writes, no repo edits besides this file.

## Verdict: GO for The Library

No Blocker, no Major. The detour cannot change game behaviour (reads only, arguments forwarded unchanged, standard ABI,
installed fail-closed), and CE kill counting is unchanged. The Minor items only affect the accuracy of the log-only data.

## Verified (no finding)

1. **ABI of 0xb04564.** `void(u32 unit /*ecx*/, char feign /*dl*/, u32* /*r8*/, u64 /*r9*/)`. Prologue saves rbx/rbp/rsi
   in home space and pushes rdi, r12-r15; `MOV R14,R9; MOV EDI,ECX; MOV R15,R8; TEST DL,DL` at fn+0x3B/+0x3E/+0x48/+0x61;
   no read of `[rsp+0x28+]` (no stack args); no XMM read before write (the only XMM use is the feign branch's `XORPS`/`MOVSS`
   loads). Returns void.
   Callers (raw rel32 scan of .text: exactly 3 `E8` and no `E9`/`Jcc` to 0xb04564; the only other reference is its .pdata
   entry at 0x3ca2644; no absolute pointer to it anywhere):
   - 0xafc9ff: `XOR EDX,EDX`; after it reloads `RSI` from the headers global and uses only rbx/r12/r14/xmm12 (non-volatile).
   - 0xb03c2e: `MOV DL,[RSP+0x50]` (upper rdx bits not set) -> feign can be nonzero here and **only dl is meaningful**, so
     `(feign & 0xFF) == 0` is the correct test (and the original's own `TEST DL,DL`). After the call: `CMP [RBX+4],EDI`, r12b/r14b.
   - 0xb03d53: `XOR EDX,EDX`; after the call: `[RBX+0x58]`, rbp/rsi/edi.
   No caller uses rax or any volatile register after the call. Forwarding four `uint64_t` through an MSVC x64 function passes
   rcx/rdx/r8/r9 bit-exact (upper garbage included), and the detour preserves the non-volatiles (xmm6-15 too) per ABI.
2. **Re-entrancy.** The detour keeps everything on its stack (`SwarmInfo` is POD), reads globals only, sends after the
   original returns and holds no lock across the call. A nested unit_death (vehicle/riders via 0xb07e54/0xb082d8) or the
   KILL from actor_died inside the original just interleaves lines (inner first). `t_eraseDepth` is thread_local and
   unchanged; for swarms it is in fact redundant: actor_erase (0xc03ea8) unlinks every member (`0xc0316c` sets obj+0x1FC=-1)
   before deleting it, so an erased swarm never reaches the detour with a swarm actor.
3. **obj+0x1FC at entry.** The game's `rbx` is `pool + 0x34 + dataOffset`; `[rbx+0x1C8]` = obj+0x1FC, `[rbx+0x1C0]` =
   obj+0x1F4 (decoded from the bytes). Between entry and the swarm branch the original runs only 0xb391f0 (object list,
   obj+0x44/+0x100), 0xad2178 (obj+0x22C) and actor_died for obj+0x1F4; none writes +0x1FC, and a unit cannot have both an
   actor and a swarm actor (0xc02e48 detaches the actor before linking; 0xc027ec unlinks the swarm before attaching).
   The `feign != 0` branch never touches +0x1FC. A unit that dies twice sees -1 the second time (no double line).
   Member count `actor+0x14`: `+= 1` in 0xc02e48, `-= 1` in 0xc0316c, tested `== 0` in 0xc044c8 (V).
4. **Non-death paths with obj+0x1FC != -1:** object deletion goes 0xc72ca8 -> 0xbce76c -> 0xc044c8 directly (never
   unit_death); ai_erase unlinks first (above); script `ai_kill` (0xbfceb4 -> actor_kill(...,0)) unlinks every member
   (0xc03f58 swarm branch calls 0xc0316c when param_3 == 0) **before** the units die, so script-killed infection forms produce
   **no** SWARM line (consistent with KillTracker excluding scripted kills). The only path that flags members and leaves them
   linked is 0xccfdd4 -> actor_kill(...,0,1); those units would log with `ekf=0x20` when they die (see m1).
5. **Signature.** 314 bytes, exactly one hit at 0xb04564 (own scan + hook-patterns gate), starts at the function entry
   (`48 89 5C 24 08`, a 5-byte non-RIP instruction: clean MinHook trampoline). RIP anchors decoded from the bytes:
   fn+0x1C `48 8B 35` -> 0x1c42248 (headers), fn+0x26 `48 8B 1D` -> 0x2d9cdf8 (pool), fn+0xFC `48 8B 05` -> 0x2a06e68
   (actors, in the swarm branch; fn+0xAB is the actor-branch copy of the same load). All equal actor_died's. Fails closed:
   no match or any global mismatch -> swarm hook not installed, kill hook untouched; `Hook()` removes on enable failure.
6. **Install/uninstall.** Installed after erase+died (so actor_died is already detoured when unit_death can call it);
   removed first. MH_EnableHook/DisableHook freeze other threads and fix up IPs in the patched bytes, so a game thread
   inside 0xb04564 is safe.
7. **Launcher.** `ParseSwarmEvent`: all 8 keys exactly once, no extras, no double spaces, ranges checked (native tests
   cover them). ap_bridge routes `SWARM: ` to `TelemetryLog::Swarm` / `Rejected` only and returns; `ParseAiEvent` rejects
   SWARM lines (tested), so nothing reaches KillTracker, locations or goal.
8. **CE kill counting is unchanged.** `UnitKillFlags` was refactored onto `ObjectData` with identical reads and fallbacks
   (0xFF), still inside ReadActor's `__try`; DetourActorDied/Erase are unchanged; the new detour calls the original with the
   same registers, so actor_died runs exactly as before.
9. **Tools and gates (run here):** unit-tests 126 OK (the b40 663 / c10 169 re-baseline is in the root commit),
   hook-patterns 0 failing, ce-symbols 0 errors / 13 symbols, native-tests OK. Mutations on a scratch copy of kill_hook.cpp:
   actors anchor -> fn+0x88 (`48 8B 35`) FAIL "differs from kActorsFromDied"; pattern byte `C8`->`CC` MISSING + FAIL 0 matches;
   pool anchor opcode changed FAIL "expected ... at fn+0x26"; pattern renamed -> ce_symbols exits 1 with a KeyError (n2).
   Actors anchor -> fn+0xAB passes (it is the same global: benign).
10. **Volume.** Non-swarm unit deaths pay one header lookup and one read. A swarm death adds one `snprintf` and a queued
    `std::string` (mutex push, sender thread does the I/O); the launcher echoes `[pipe <- dll] SWARM: ...` per line like
    KILL. Hundreds per mission, even bursts of dozens per frame, are negligible.

## Minor

- **m1 `_swarm_kills` does not look at `ekf`.** counted_kills drops scripted `unit_kill` (`ekf & 0x20`); `swarm_kills()`
  counts every line. Script `ai_kill` gives no swarm line (verified 4), but the 0xccfdd4 path can give `ekf=0x20` lines.
  Fix: skip `ekf` 0x20 in `swarm_kills()` (or report it as its own count) so a later Flood check copies the right rule;
  add a test.
- **m2 committed `data/h1/reachability.json` is stale.** It has no `_swarm_kills` key; regenerating with the committed
  tool adds `"_swarm_kills": {}` (diffed in scratch). Fix: re-run reachability.py and commit.
- **m3 unverified semantics to add to the R list:** (7) does an infection form that *successfully infects a corpse*
  (consumed, body becomes a combat form) go through unit_death with feign 0? If so it logs as a swarm "death". Compare
  swarm lines with combat-form spawns in the playtest; (8) any `ekf != 0` swarm lines and their source.

## Nit

- n1 Docs disagree with the code: research doc table says "one 0x6D-byte ... signature" and "the 2 RIP loads"; it is
  314 bytes and 3 loads. PLAYTEST.md says `SWARM:` lines appear in the **DLL** console; the DLL never prints them, the
  launcher console does (`[pipe <- dll] SWARM: ...`).
- n2 `ce_symbols.py` crashes (KeyError) instead of printing FAIL when a pattern named in FUNCS is missing from the source.
  Still exits non-zero, so the gate fails closed.
- n3 `Hook()` logs failures as `(kill)` also for unit_death; pass the tag or log `(swarm)`.
- n4 phase5.7-swarm.md "Gates: unit-tests FAIL (b40 279 vs 663)" is out of date: the root commit re-baselined it, and
  unit-tests now pass.
- n5 (existing, not new) `MH_RemoveHook` frees trampolines while a game thread could still be inside a detour; it only
  runs at DLL shutdown. Same as the existing kill hooks.

## For the Library playtest

Check R1-R6 from the research doc plus m3. Expect `[hook] (swarm) installed: unit_death=...` in the DLL console;
if it says "not installed", KILL/ERASE still work and only swarm lines are missing.
