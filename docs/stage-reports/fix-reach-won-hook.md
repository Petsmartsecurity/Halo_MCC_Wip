# Fix: Reach game_won hook moved to the script evaluate + new gate `hook-callers` (2026-12-06)

Follows `docs/stage-reports/reach-crash-audit.md` (F1/F2: the Reach `game_won_impl` 0x59330 detour clobbers R10, which two direct callers
keep live across the call). Nothing committed or pushed; the MCC install and `easyanticheat/` were not touched (DLLs read `rb` only).

## 1. What changed in the Reach hook

- `reach_observe.cpp`: `kWonPattern` is now the `game_won` script EVALUATE (0x1b0810, reached only through the HS function table, the same
  shape as ODST's `game_won`). The impl pattern moved to `kWonImplPattern` (`P_WON_IMPL`, last slot, NOT hooked: anchor for the struct-constant
  byte checks, the five-direct-callers count and the evaluate -> impl call-site pin `kWonFromEvalCall`). `kWonEvalPattern` / `P_WON_EVAL` are gone.
  `DetourWon` reads won / lost before and the bytes + win time after the original, as before. The once-per-load counters, `rep` thinning and the
  `counts=1` rule (first call + campaign gate) are unchanged.
- `src` is `script` for every call of the evaluate (`ClassifyWonSrc(bool linkVerified)`: `other` only if the evaluate -> impl link was not
  verified at attach, so the `wonscript` install flag and the "link not verified" console line keep their meaning). `ForcedEnd/NetSync/Packet/Ending`
  and the `kRva*` labels were removed from `reach_observe_logic.h`; the forced-end / net / packet / ending callers are no longer observed
  (forced ends never counted).
- `tools/shared/check_hooks.py` (Reach spec): table order (`P_WON` = evaluate, `P_WON_IMPL` last, `won_impl`), body checks moved to the right
  function (`kGWon/kGWinTime/kGMode` on the impl, `kGWonMark` on the evaluate), `calls` / `callers` entries renamed. Baseline
  `data/reach/reach_symbols.json` re-recorded: `kWonPattern 0x1b0810`, new `kWonImplPattern 0x59330`, `kWonEvalPattern` removed. So the
  `hook-symbols` gate covers the new hook.
- Tests: `tests/test_reach_base_hooks.py` (pattern map, new assertion that the hooked evaluate has NO direct caller and that the impl keeps its five
  labelled callers), `mcc-ap/tests/test_reach_observe.cpp` (ClassifyWonSrc / DecideCompletion). `data/reach/reach_base_hooks.json` note updated.
- Docs: `docs/research/reach-base-hooks.md` (hook table row, hook set, checklist 6 and 8), `docs/telemetry-format.md` (`won` event), `docs/PLAYTEST.md`
  (completion step), ADR-007 (addendum 2026-12-06), `tools/reach/summarize_telemetry.py` docstring. The summariser still understands
  `src=forced` lines so the recorded crash sessions stay readable; new sessions will not produce them.

## 2. The gate `hook-callers`

Files: `tools/shared/check_hook_callers.py` (targets, call-site search, report), `tools/shared/x64_liveness.py` (decoder + walk),
`tests/test_x64_liveness.py`. Registered in `tools/run-gates.ps1` (runs in `-Fast` too, about 15 s; prints `SKIP` if MCC is not installed) and in
`tools/shared/REGISTRY.md`.

- Targets (same sources as `check_hooks.py`): every detour row of the SPECS tables (H2, H3, ODST, Reach), the CE per-feature hooks (`chapter_title`,
  `kill_hook` x3, `mission_complete`, `mission_id_lookup`, `mission_load`, `skull_live` start apply), the CE effects gateway evaluate
  (`data/h1/effect_natives.json`) and the CE `OnSkullClaimed` handler, derived offline exactly as `skull_hook.cpp` does. 53 hooked targets.
- Call sites: every `E8 rel32` in the executable sections whose target is the hook target. `E9 rel32` to a target is a tail jump: the host
  function is located (nearest `CC` padding run that follows a ret/jump) and the host's direct callers are analysed instead.
- Walk: from each return address, both sides of every conditional branch, short direct jumps followed, stop at ret / call / far or indirect jump /
  hlt / int3. Tracked: RCX RDX R8 R9 R10 R11 XMM1-5 (RAX / XMM0 = the return value). A tracked register READ before it is written = FAIL
  (zero idioms and 32-bit writes count as writes; a low-byte write only covers later low-byte reads). Undecodable bytes or a walk budget of 4000
  instructions = WARN (counted in the last line, never a silent PASS). Targets with no direct caller = indirect only, exempt.
- Decoder: stdlib, prefixes / REX / one-byte map / 0F map incl. SSE-SSE4 / 0F38 / 0F3A / VEX; EVEX and 3DNow = unknown. Validated by a linear sweep from
  ~130k call targets in each of haloreach.dll, halo3.dll and halo1.dll: 19-31 undecodable instructions per DLL (0.02%), all data / jump-table bytes.
- Limits: a callee that reads a volatile register as a custom-convention argument is not seen (the walk stops at the call); flags are not tracked;
  the host-function finder is a padding heuristic (a wrong host would only change which callers are checked, and it is validated on every site below).
- Tests: hand-made byte strings for the decoder and the walk, the two real Reach sequences (`1b0851: xor edx,edx; mov ecx,r10d; ...; jmp` and
  `355f1: and dword [r10+1EABCh],0; ...; ret`, both FAIL on r10), and with MCC present: the old target 0x59330 fails at exactly the two crash
  sites (call at 0x1b084c and 0x355ec, `r10 read`), every current hook target has 0 FAIL, Reach hooks 0x1b0810 and not 0x59330.
  `check_hook_callers.py <src> <mcc> haloreach:0x59330` reproduces it from the command line.

## 3. Results over every game (current hooks)

0 FAIL, 0 WARN. 53 hooked targets, 8 indirect-only (exempt), 201 direct call sites checked.

| Game | Targets | PASS (direct sites) | Indirect only | FAIL | WARN |
|---|---|---|---|---|---|
| CE (halo1.dll) | 10: cinematic_set_title, actor_died, actor_erase, unit_death, game_won, mission_id_lookup, mission_load, skull_start_apply, gateway_evaluate, OnSkullClaimed | 8 | gateway_evaluate, OnSkullClaimed | 0 | 0 |
| H2 (halo2.dll) | 10: game_start, game_start_for_map, level_complete, cinematic_title, shell_message, actor_died, skull_claim, claim_notify, skull_apply_opts, set_active_skulls | 10 | 0 | 0 | 0 |
| H3 (halo3.dll) | 9: game_start, change_immediate, revert, restart, game_won, title, shell_msg, actor_died, actor_delete | 8 | shell_msg | 0 | 0 |
| ODST (halo3odst.dll) | 14: ... game_won, shell_msg (indirect), level_advance, gp_bit_set (72 sites), beacon_found, audio_log, segment | 12 | game_won, shell_msg | 0 | 0 |
| Reach (haloreach.dll) | 10: game_start, change_immediate, revert, restart, game_won (evaluate), title, shell_msg, actor_died, actor_delete, segment | 7 | game_won, title, shell_msg | 0 | 0 |

Last gate line: `0 FAIL, 0 WARN; 53 hooked targets (8 indirect-only), 201 direct call sites checked`.

Flags raised on the way and how they were resolved:

1. First run, before the decoder tracked sub-registers: CE `actor_erase` call at 0xbcced5 flagged r10 / rcx reads at 0xbccf68 / 0xbccf6b. Manual
   reading: `41 b2 01 mov r10b,1` and `0f 9c c1 setl cl` write the low bytes, then `mov al,r10b` and `mov [rsi],cl` read only those bytes. A
   false positive; the walk now tracks low-byte writes and low-byte reads separately. No hook change.
2. Tail jumps (E9) to a hook target, first reported as WARN: CE `cinematic_set_title` (host 0xac659c, a `xorps xmm1,xmm1; jmp` stub), CE
   `mission_id_lookup` (a bare `jmp` thunk at 0xaf588c), H2 `level_complete` (host 0x6a7ad0), H2 `shell_message` (hosts 0x3ae10, 0x53ff0),
   H3 `actor_delete` (inside `actor_died` 0x560bfc) and ODST `actor_delete` (inside `actor_died` 0x5ab420). Resolved automatically by analysing
   the hosts' direct callers: the hosts without direct callers are indirect only, the others pass (H2 `level_complete` host: callers 0x7899b8,
   0x87e141; H3 / ODST: callers of `actor_died`, already analysed).
3. CE `unit_death` call at 0xafc9ff: walk budget (600) reached; passes with the 4000 budget.

No hook other than the Reach `game_won` needed a fix; in particular the H3 hooks (`game_start`, `change_immediate`, `revert`, `restart`, `game_won`, `title`,
`actor_died`, `actor_delete`) have no caller that reads a volatile register after the call. No thunk was needed, so no MASM was added.
(If a future hook is flagged and has no indirectly-called entry, the fallback is a MASM x64 thunk saving RCX RDX R8-R11 and XMM0-5 around the C++ detour and
restoring all but RAX / XMM0; not written because nothing needs it.)

## 4. Full gate and release package

`powershell -File tools/run-gates.ps1` (full, no -Fast): every gate PASS (unit-tests, build-fingerprint, hook-symbols, hook-callers, hardcoded-offsets, effect-commands,
h2-effect-commands, effect-natives, h1-catalog, generated, release-package, mod-build, native-tests, apworld-tests). Then `tools/package-release.ps1`
(`packaged: dist/HaloAP-release`) and `python -I tools/release_pack.py check dist/HaloAP-release` -> `release-package: ok`.

## 5. Not verified at runtime

- No MCC run was done: the new Reach `won` hook has not been exercised in game. Needed: finish a Reach mission and check one `won first=1 src=script counts=1`
  line with `time` not 0 (note `ret` is now an HS-table caller, not 0x1b0851), `install` with `wonscript=1`, and a restart / quit to the menu (the
  former forced-end path: expect no crash and no `won` line from 0x355f1).
- The detour for the evaluate forwards RCX/RDX/R8/R9 and returns RAX, but the evaluate's own volatile-register contract with the HS dispatcher is
  assumed to be the standard ABI (it is reached by an indirect call; verified for the prologue bytes only).
- The gate cannot see custom-convention arguments of a callee or indirect callers' register use (see Limits). It proves "no direct caller reads a
  volatile after the call", not that a hooked function is safe in every respect.
- Crash 2 (heap corruption on the render thread) is explained by F2 but still unproven until a Reach session with the fix runs.

## QA fixes (2026-12-06, after `fix-reach-won-hook-qa.md`, verdict GO-with-fixes)

Only the gate, its decoder, tests and docs changed; no DLL / launcher source, so no repackage.

- **M1 (calls were a clean end).** `x64_liveness.analyse` now continues THROUGH every call: a call clobbers all volatiles, so a later read of a
  register never rewritten since the hooked call is a FAIL (R10 / XMM live across a later call). `xmm0` is the callee's return value, so a call
  writes it; `xmm0` is otherwise tracked now (a detour returns RAX only: a float result read after the hooked call is lost; QA m3). At a direct call
  or tail jump the pending argument registers (RCX RDX R8 R9 XMM1-3) are walked into the target (2 levels, 200 instructions per callee, cached): a read
  before any conditional branch = FAIL, a read after a branch = WARN (the callee's path is unknown), a raw spill `mov [rsp/rax/r11+x], reg` is the
  home-space store of an unused argument and is ignored. Indirect calls / jumps through a register or table with RCX pending = WARN; indirect through
  `[rip+x]` (an import) is clean; RDX / R8 / R9 / XMM at an indirect callee are not checked (arity unknown; documented limit). A jcc or jump target
  outside the executable sections, an unfollowable far jump with arguments pending, a scalar write that merges into a volatile xmm and an exhausted
  walk budget are WARN (QA m4). Tests: R10 live across a later call, rewritten-before-read, xmm across a call, call result in xmm0, argument passed to
  the next call (FAIL), argument written first, home-space spill, tail jump into a reader, indirect call with RCX pending, IAT call.
- **M2 (exe hooks and idioms).** The MCC exe is in the gate: `mission_select_block.cpp` `chapter_tab_setup` (5 sites), `alloc_item` (1058 sites),
  `menu_nav` and `skull_set_enabled` (indirect only); the add-item hook (vtable resolved at run time) and the CE `shell_command` / `shell_level_load`
  vtable slots are printed as EXEMPT lines with their evidence (QA section 3). The decoder now treats `or r,-1`, `and r,0`, `sbb r,r` as writes, a shift
  by CL as a read of CL only (low-byte reads / writes are tracked separately), and `66 68 iw` has its 2-byte immediate (QA m1, m2). Scalar
  `movss/movsd r,r`, `cvtsi2ss/sd`, `sqrtss`, `cvtss2sd` keep the destination's upper lanes: a WARN if the register is still pending (not a clean
  write). `bsf/bsr` are left as writes (Intel: undefined when the source is 0). Manual verdict on the allocator (the 31 FAILs): all were these idioms
  (`mov cl,r13b; shl r13b,cl`, `or edx,-1`, `sbb rdx,rdx`); after the fixes and with calls followed, `alloc_item` has 0 FAIL / 0 WARN, and a first
  version of the argument walk raised 6 FAILs on it that were home-space spills through R11 (`mov [r11+20h],r9`) or reads after a branch in a
  dispatcher callee (`lea eax,[rdx-64h]` at 0x22c8e4, reached only for another character code), now the WARN class "read after a branch".
- **M3 (co-op guest completion).** No code change: `docs/QUESTIONS.md` #31 (default: decide when Reach B is built; guest completion follows the
  co-op work, #18).
- **Minors.** m1/m2/m3/m4 as above; m5 docstring rewritten; m6 `run-gates.ps1` always calls the gate (the script prints SKIP itself when no MCC
  module exists); m7 stale docs fixed (`PLAYTEST.md` step 7, `reach-base-hooks.md` fact 4, the `won` field list, the completion rule and the co-op
  note); m8 new-format `won` line in `tests/test_reach_telemetry_summary.py`, and a LESSONS-shared entry for the rule "hook indirectly-called
  entries or thunk them" (the ADR-007 addendum stays).

Gate result now: `0 FAIL, 0 WARN; 57 hooked targets (10 indirect-only), 1265 direct call sites checked` (the earlier figures in section 3 were
for the shallower walk: 53 targets, 201 sites; the added 4 are the exe hooks). The old impl 0x59330 still FAILs at exactly the two crash sites. The
callee walks are bounded (the last line counts them: about 226k bounded walks, almost all inside the exe allocator's 1058 sites x later calls), so
"argument consumed deeper than 200 instructions inside a callee" and "indirect callee arity" remain the stated limits. Runtime of the gate: about 30 s.
Full gate (`powershell -File tools/run-gates.ps1`, no -Fast): every gate PASS (unit-tests, build-fingerprint, hook-symbols, hook-callers, hardcoded-offsets, effect-commands, h2-effect-commands, effect-natives, h1-catalog, generated, release-package, mod-build, native-tests, apworld-tests).
