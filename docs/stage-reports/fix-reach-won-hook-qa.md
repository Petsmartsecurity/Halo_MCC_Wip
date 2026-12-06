# QA: Reach `game_won` hook moved to the script evaluate + gate `hook-callers` (2026-12-06)

Reviewer: QA subagent (read-only on code; this report is the only file written). Reviewed the uncommitted diff (`git diff`, `git status`) against
`docs/stage-reports/fix-reach-won-hook.md` and `reach-crash-audit.md` F1/F2. The game DLLs and the MCC exe were read `rb` only, and scratch scripts
were kept in the session scratchpad (`.../scratchpad/qa/*.py`). No MCC runtime was used. The full gate and the native tests were not re-run;
I ran `check_hook_callers.py`, `check_hooks.py`, `test_x64_liveness.py` and `test_reach_*.py`.

## Verdict: **GO-with-fixes**

The Reach fix is correct and safe to playtest. The fixes below are for the gate: its PASS holds for today's hooks only because I checked further
by hand. Its design misses two classes of the exact bug it was built for, and it does not cover the MCC exe hooks.

Counts: **0 blockers, 3 majors, 8 minors.**

## 1. The new Reach hook (evaluate 0x1b0810): verified OK

- **Reached only indirectly.** In haloreach.dll the only reference to 0x1b0810 is the absolute pointer at `.rdata` 0xa143c0. That is an HS
  function-table entry: the name pointer reads `"game_won"`, the parser is 0x198f2c and the layout matches the `chud_show_screen_chapter_title` entry at
  0xa102f0. A byte-by-byte scan of the executable sections found no rel32 reference (E8, E9, 0F 8x, lea) and no rel8 jump to it at any offset.
  The impl 0x59330 has exactly its 5 E8 callers (0x355ec, 0x7bacb, 0x18d123, 0x1b084c, 0x3a4092).
- **Prototype and forwarding.** `DetourWon(a1..a4)` (`reach_observe.cpp:444`) forwards through `Orig<Fn4>` and returns the original's RAX. This is the
  same shape as `DetourTitle` (`:477`, same HS table, already exercised in Reach sessions) and as ODST `DetourWon` (`odst_observe.cpp:440`).
  The prologue `48 83 EC 28 | 44 8B D2` gives MinHook 7 relocatable bytes with no relative operand. The evaluate keeps EDX in R10 across its
  own impl call (`1b0814`/`1b0853`), and the detour now sits outside that range, so the original runs untouched.
- **Reads, gate and counting.** `pre` is read before the original and `post` after. `ClassifyWonSrc(linkVerified)` (`reach_observe_logic.h:68`)
  and `DecideCompletion` (`counts = first && Script && gate`) are unchanged in meaning. `rep` thinning is unchanged.
- **0x59330 is never hooked.** `kHookCount = P_RESET_MAP` (=10, `reach_observe.cpp:113`) and `P_WON_IMPL` is index 17. `ModuleObserver` creates,
  forgets and removes hooks for `i < hookCount` only (`module_observer.cpp:192-195, 275-290`). After a same-base reload, `ForgetModule` clears
  the addresses and pass 0 rescans the fresh image. No path ever gives 0x59330 a MinHook entry. `VerifiedRet(a[P_WON], 0x3C, a[P_WON_IMPL])` (`:615`)
  reads +0x3C, which MinHook does not patch.
- **Gates.** `hook-callers` gives `0 FAIL, 0 WARN; 53 hooked targets (8 indirect-only), 201 direct call sites`. `hook-symbols` has 0 errors.
  `test_x64_liveness` (19 tests) and `test_reach_*` (51 tests) all pass.

## 2. Liveness decoder and gate soundness

Adversarial cases run through `x64_liveness.analyse` (scratch `adv.py`):

- **Handled correctly:**
  - an 8-bit or 16-bit write followed by a 32/64-bit read: FAIL;
  - a 32-bit write zero-extends: PASS;
  - the taken side of a jcc reads: FAIL;
  - `setne r10b; movzx eax,r10b`: PASS, but the `movzx ...,r10w` form: FAIL;
  - a `mov ch` write followed by an `ecx` read: FAIL;
  - `cmov`, `xchg`, `jrcxz` and `rep movsb`: read;
  - EVEX: WARN;
  - walk budget hit: WARN.
- **Unknown opcodes and the budget never produce a silent PASS.**
- **Re-check of the walk's exits.** I re-walked all 200 E8 sites and recorded how each path ends: 308 calls, 69 rets and 6 far jumps. None ended
  at an indirect jump, an out-of-section jcc, an unknown opcode or the budget.

### M1. A walk ends at the next `call` or tail `jmp` and counts as PASS: two false-negative classes of the F1/F2 bug

`x64_liveness.py:645-651`: a far or indirect `jmp`, `call`, `ret` or `stop` ends the path, and any register still pending is treated as clean.
Under whole-program register allocation, the same mechanism that caused F1/F2, this misses two cases:

- **(a) Live across later calls.** A caller can keep R10 live across the hooked call and then across later calls to small functions it knows leave
  R10 alone, and read it only after those calls. The walk stops at the first such call.
- **(b) Argument passed on without rewriting.** A caller can pass RCX, RDX, R8 or R9, left over from before the hooked call, as an argument to the next
  `call` or tail `jmp` without writing it again.

Continuing through calls is precise, not just conservative. A read of a volatile register after `call X`, with no write in between, means the compiler
relies on X preserving it.

What the checks show today:

- **(a)** Scratch `thru.py` keeps pending registers through calls and recognises the `or r,-1` and `sbb r,r` idioms. It finds 0 hits on every
  current target. The only hits are the old impl's two crash sites (0x355f1, 0x1b0853).
- **(b)** Scratch `probe.py` walks into the direct target of each call or far jump with the still-pending argument registers, keeping the low-byte
  state. It found 11 candidates, all benign:
  - home-space spills (`mov [rsp/rax+20h],r9` at H3 0xb3f47, ODST 0xc18b7 and CE 0x4898a; `mov [rsp+8],rcx` at CE 0x683e0);
  - `or r9d,-1` at 0x6a884a, 0x55f30e, 0x5a991a and 0xb05cdf.

So today's PASS holds, but the gate would not catch either case next time.

**Fix:**
- keep pending registers pending through a `call` (fall through to the next instruction);
- at a direct call or tail jump, walk into the target with the pending RCX, RDX, R8 and R9 (plus the low-byte state), or treat them as reads;
- make an indirect `jmp` a WARN;
- recognise the idioms in m1 first, so this does not create noise.

### m1. Idiom false positives (noisy, not unsafe)

- `83 /1 ib FF` (`or r,-1`) is treated as a read (`:218-224`).
- `sbb r,r` and `sub`-style idioms other than `xor`/`sub` are treated as reads (`:176-202`).
- D2/D3 shift by CL adds a full RCX read even after a `mov cl,...` byte write (`:279-280`; it should use `reads8`).

These produced all 31 FAILs on the exe allocator (see M2), each confirmed by hand (for example exe 0x452782 `mov cl,r13b; shl r13b,cl`).

### m2. Merging writes counted as full writes; one length bug

- `movss`/`movsd` reg-reg (`_put((0x10,))`, `:50`), `cvtsi2ss`/`sd` (`:53`) and `sqrtss`/`cvtss2sd` (`:54`) keep the destination's upper
  lanes, but the decoder counts them as full writes.
- `bsf`/`bsr` leave the destination unchanged when the source is 0, but count as writes.
- `66 68 iw` (push imm16) is decoded with a 4-byte immediate (`:209-210`), which throws later decoding off. Adversarial `66 68 34 12 4c 89 d0`
  gives PASS where FAIL is expected.

All of these are rare in MSVC scalar code.

### m3. XMM0 is never tracked; RAX is untracked for void hooks

`x64_liveness.py:18-20`. The detours return the original's RAX, but the C++ code after the original can clobber XMM0, and for a
non-float hook XMM0 is not a return value. A scratch walk tracking XMM0 found 0 XMM0 reads at the 200 sites; the RAX reads all follow functions
that return a value. Track XMM0 for hooks that do not return a float.

### m4. jcc targets outside the section are dropped silently

`:641-644`. They should be a WARN. There are 0 cases today.

### m5. Docstring does not match behaviour

`check_hook_callers.py:10` says a tail jump is a WARN ("not analysed"). In fact an E9 that jumps to a target is analysed through its host
function's callers, and a far `jmp` reached during a walk ends silently as PASS.

### m6. Gate SKIP condition is too coarse

`run-gates.ps1:40` skips the whole gate when `haloreach.dll` is missing, even though the script handles partial installs (it checks `halo1` too).
Let the script decide when to SKIP.

### Exempt targets: verified

The 8 exempt targets really have no direct caller (rel32 and rel8 scan at every offset):

- CE `gateway_evaluate` 0xb1b950: `.rdata` table pointer.
- CE `OnSkullClaimed` 0x63640: only `lea rcx,[rip+x]` at 0x5f502 and 0x63885 (callback registration).
- H3 `shell_msg` 0xb3e8: vtable.
- ODST `game_won` 0x2267d4: HS table.
- ODST `shell_msg` 0xb9f8: vtable.
- Reach `game_won` 0x1b0810: HS table.
- Reach `title` 0x1b45b4: HS table.
- Reach `shell_msg` 0xf1bc: vtable 0x985e88.

The E9 tail-jump host handling was checked on the reported hosts and is fine.

## 3. Hook enumeration

Every `MH_CreateHook` / `CreateHalo1Hook` / `ObserverSpec` hook was compared with the gate's targets:

- **Covered:**
  - the H2, H3, ODST and Reach SPECS tables;
  - CE `chapter_title`, `kill_hook` x3 (`Hook()` at `kill_hook.cpp:293`), `mission_complete`, `mission_id_lookup`, `mission_load` and
    `skull_live` start;
  - `effect_native` gateway and `skull_hook` `OnSkullClaimed`.
- **Not in the gate but verified indirect-only:** CE `shell_command` vtable slot 3 (0x93ce0) and `shell_level_load` slot 9 (0x955c0). I found them
  through the `CreateGameEngine` (0x95a70) vtable at 0x17f1578. Each has only its vtable pointer as a reference.

### M2. The MCC exe hooks are not in the gate

`mission_select_block.cpp:572, 663, 681, 698, 710` hook functions in `MCC-Win64-Shipping.exe`. `GAME_DLL` (`check_hook_callers.py:21`) has no
`exe` entry. Yet the stage report says "every hook" and the ADR addendum says "Rule for all games". The exe targets, run through the gate's own
`check_module` (scratch `exe.py`):

- `kChapterTabPattern` 0x50bdc0: 5 direct sites, PASS.
- `kAllocatorPattern` 0x88dc6c: **1058 direct sites, 31 FAIL.** All 31 are m1 idioms (`41 83 c8 ff`, `83 ca ff`, `48 1b d2`, `48 83 c9 ff`, and
  shift by CL after a byte write). With the idioms recognised and walking through calls (`thru_exe.py`), 0 real hits remain.
- `kMenuNavPattern` 0xadda74 and `kSkullSetEnabledPattern` 0x8a4c8c: indirect only.
- Add-item (vtable `0x78/8`): resolved at runtime, not checked offline.

So nothing is live today, but the allocator is the hottest direct-call hook in the project, and it is unguarded.

**Fix:** add an `exe` entry, after m1, or list the exe hooks as explicit exemptions with the evidence above. Also list the CE vtable hooks as exempt.

## 4. Docs, tests and telemetry consistency

### M3. Co-op guest completion is no longer observed, and the consequence is not recorded

`reach-base-hooks.md:47` and `:123` say a co-op guest's completion is expected to arrive through the net sync 0x18d128 (checklist 14, H).
With the hook on the evaluate, the observe build cannot answer checklist 14. A later Reach completion check would never fire on a co-op guest.

The ADR-007 addendum and the stage report only say that the net callers are "no longer observed". Record a decision in `QUESTIONS.md` / `PLAN.md`
(co-op out of scope, or a later register-saving thunk on the impl, or an observation point that does not clobber registers) and add a playtest note.
This is a decision only; no code change is needed now.

### m7. Stale docs

- `docs/PLAYTEST.md:151` step 7 still expects "only `src=forced` (`ret=355f1`) with `time=0`". New sessions cannot produce that.
- `docs/research/reach-base-hooks.md:11` (fact 4: "Hook the impl ... classify by return address") is stale.
- `:123` ("completion = ... src==script (ret 0x1b0851)" and "classify by `ret`") is stale.
- `:144` (the `won` field list with `src` by ret, including net/ending/packet/forced) is stale.

`telemetry-format.md`, the summariser docstring, `PLAYTEST.md` step 5 and `reach-base-hooks.md` rows 6 and 8 are updated and consistent.
The summariser still handles `src=forced` for old files (`summarize_telemetry.py:157-159`). That is correct and harmless.

### m8. Test fixture and ADR placement

- `tests/test_reach_telemetry_summary.py:31-41` only has old-format `won` lines (`ret=1b0851`, `src=forced`). Add one new-format line
  (an HS-dispatcher `ret`, `src=script`) so the summariser is pinned against what new sessions will produce.
- The cross-game rule "hook indirectly-called entries or thunk them" lives in an addendum to ADR-007 (H3/ODST). Consider a short ADR of its own
  or a LESSONS entry, so future hooks in any game find it.

## Residual risk (unchanged from the stage report)

The new hook has not run in MCC. The playtest must confirm:

- one `won first=1 src=script counts=1` line with `time` not 0;
- `wonscript=1` in the `install` line;
- no crash and no `won` line on restart or quit to the menu.

Crash 2 (render-thread heap corruption) is explained by F2 but stays unproven until such a session runs.
