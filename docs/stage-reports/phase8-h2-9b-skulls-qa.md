# QA (T2, read-only): PLAN 8.H2.9b Halo 2 skulls (fork f5cdf41, root ee519df)

Reviewed the full diff of both commits against `docs/research/h2-skulls.md`, my 8.H2.9 QA (M1/M2), QUESTIONS #16 and the stage report.
Re-verified against the installed `halo2/halo2.dll` read-only: `tools/shared/sigscan.py` (opens `rb`) for the four new signatures, and Ghidra 12.2
`re-projects/halo2` with `-noanalysis -readOnly` (own query script, session scratchpad `qa9b/`: a.in/a.out, b.in/b.out). `tools/run-gates.ps1`: **20/20 PASS**
(incl. mod-build, native-tests, apworld-tests, h2-symbols 23 symbols, hook-patterns). No game launch, no write to the install, no code edited.

## Verdict
**GO for packaging a playtest build** (observe-only H2 skull session). **0 Blocker, 0 Major**, 7 minor. M1 and M2 of 8.H2.9 are correctly addressed for the
observe build (both IWHBYD paths are logged and told apart; the active array is logged before/after 0x38a00). 8.H2.9c stays gated on the session telemetry.

## DLL hooks (h2_observe.cpp): confirmed
| Check | Evidence |
|---|---|
| Signatures unique, at the stated RVA | sigscan on the install: skull_claim 0x6ef410, claim_notify 0x6bd860, skull_apply_opts 0x38a00, skull_active_query 0x6eef70, one hit each. |
| Callers / return values unused | XrefsTo: 0x6ef410 one call (0x78b644; next insn `xor edx,edx`, rax ignored); 0x6bd860 two calls 0x6ef506 / 0x73de59 (both followed by `lea rcx,[rsp+28]`, al ignored); 0x38a00 one call 0x39dd9 (followed by `lea rcx`). Other refs are .pdata/unwind DATA. |
| Calling convention / args | 0x6ef410 uses ecx only (`movsxd rsi,ecx`); 0x6bd860 uses ecx (player) and edx (n, `movsxd rbx,edx`) only, returns `mov al,1` / `xor al,al`, so `bool(int,int)` is exact; 0x38a00 uses rcx only (`mov rbx,[rcx+0x48]`). Detours pass the same args, return the original's bool unchanged, call the original first and exactly once. |
| MinHook prologues | 0x6ef410 `push rsi; sub rsp,50` (6 B), 0x6bd860 `push rbx/rsi/rdi; sub rsp,30` (8 B), 0x38a00 `push rbx; sub rsp,20` (6 B); no RIP operands; no branch into the first bytes (flow scan for 0x6bd860/0x6ef410; 0x38a00 has only forward branches). 0x38a00 ends in a tail `jmp 0x6ef3c0`; under the trampoline that returns to the detour correctly. xmm6 spill in 0x6ef410 stays 16-aligned (detour calls with a normal frame). |
| claimRet / path split | skull_claim+0xF6 = `E8 -> 0x6bd860`, return 0x6ef50b; event handler call 0x73de59, return 0x73de5e (decompile: type-4 event, `head`/`head_sp` at the 03a position, `claim_notify(player,5)` per local player). Classified by return address; claimRet 0 => `notify_unknown` (fail closed). |
| Active array read | 0x6eef9d `lea rdi,[0x180000000]` (= image base), 0x6eefc3 `0F B6 84 3B F0 25 5F 01` = +0x53, disp 0x15f25f0; `ResolveImageRel` checks the 4 opcode bytes and `0 < disp`, `disp+35 <= SizeOfImage`; every read (35 bytes, settings+0x48) is under `__try`. Nothing in the diff writes game memory. |
| Lifecycle | New hooks join the existing per-hook install (not all-or-nothing): a missing/ambiguous pattern leaves that hook off and is reported in the install line (`off=name:none|ambig`) and console; derived values are committed before any jump exists (pinned path); `ForgetModule` clears claimRet/skullArr; uninstall removes all 9 in reverse; `Incomplete()` includes the two new anchors so the bounded 2 s / 10 s retry covers them. Message size: install line with 9 names ~230 of 400 bytes. |
| Thread safety | Same plumbing as the other H2 detours: stack `h2::Msg`, atomic seq, `SendAsync` only, atomics read relaxed (benign: worst case a line says `notify_unknown` during a retry window). Nested emit (claim_notify inside skull_claim) is fine. |

## apworld: confirmed
- CE-only seeds unchanged: `ce_golden`/`test_ce_regression` pass; slot_data keys added only with `h2_enabled`; no RNG drawn by the new code (locations/items are deterministic).
- Data package append-only (15 location names, 35 item names added, nothing removed or renamed); option-independent (test). IDs: locations 202021..215021 (B+21, 204022 for Blind) do not touch chapters B+11..B+15 or Complete; items 92000..92037 are disjoint from CE disablers 90001..90023, effects 8g001.., access offsets (>= 100000) and filler 1; uniqueness asserted by test. Frozen literal tables in both test files.
- Generation: H2-only all tiers worst case 49 items vs 62 locations; tests generate 24 H2-only and 20 CE+H2 seeds and check sphere-order beatability. Skull locations sit in their mission region (Access-gated), so `all` + `h2_skulls_required` up to 17 stays fillable.
- **`h2_skulls_required` vs QUESTIONS #16 Q3 ("all tier mirrors CE"): fits.** CE's `all` tier is items + a `skulls_required` gate on every non-final Complete (`rules.py`); the H2 rule is the same shape (non-final H2 Completes, `HasFromListUnique` over the 17 scoring H2 items, default 8 like CE). A separate option is the least surprising mirror (CE's range is 0..14 over a different pool, and reusing it would couple the two games). It is still a new user-visible option the user did not name: record it in QUESTIONS #16 as "assumed, confirm" (see m6).

## minor
- **m1** `h2_observe.cpp:575,588` + `h2_observe_logic.h` Msg header: skull lines carry `n=` twice (`n=<seq> ... path=claim n=<engine id>`). `summarize_telemetry.py:21` special-cases it, but any other `k=v` dict parser of h2 lines (or a future one) silently takes the skull id as the sequence or vice versa. Rename the field (`id=` or `sk=`) in 8.H2.9c before anything depends on it.
- **m2** `h2_observe_logic.h:127` `ClassifyClaim`: every return address other than claimRet is labelled `notify_event`. Today the gate pins exactly 2 callers, but at runtime a third caller (new MCC build, gate not re-run) would be reported as the IWHBYD event. Classify `event` only when ret lies in 0x73dd30 (e.g. match `E8 -> claim_notify` at ret-5 inside a second derived site) and otherwise `notify_other`.
- **m3** `h2_observe.cpp:379` `ResolveImageRel` assumes `rdi == image base` without checking the `lea rdi,[rip+x]` at skull_active_query+0x2D (gate does not check it either; it checks only that the result lies in .data). A build that changes the base register would read the wrong (but mapped, read-only) bytes and give misleading `pre=/act=`. Add the `48 8D 3D rel32 -> base` check to the DLL and to h2_symbols.py.
- **m4** `h2_observe.cpp:101`: the moved comment `// game_start has exactly two direct callers (load, reset)` now trails `kApplyMaskOffset`, and `kGameStartCallSites` lost it. Cosmetic.
- **m5** `summarize_telemetry.py:80` flags "claim without its host notify" whenever no `notify_script` line exists, also when the claim_notify hook is off (`off=claim_notify:...` in the install line) or claimRet was unverified (`notify_unknown`). Read the latest install line (and accept `notify_unknown`) before raising it, or the session read-out will show false alarms.
- **m6** `mcc_options.py:224` `H2SkullsRequired`: assumed option (see above). Log it in QUESTIONS #16 for the user; no code change needed unless they prefer reusing `skulls_required`.
- **m7** `test_h2_skulls.py:188-193` `test_h2_options_draw_no_random_numbers` compares `mw.random`, which AP consumes only when the world is created (`AutoWorld.py:365` seeds `world.random` from it); draws on `world.random` in create_items/rules would not be detected. Compare `a.worlds[1].random.random()` (and toggle `h2_skullsanity` too).

## Notes (no action for 9b)
- The 8 default skull locations exist in every H2 seed but the launcher sends no H2 check yet; already true for H2 chapters/completes (H2 is observe-only behind HALOAP_EXPERIMENTAL), so no new risk for the playtest.
- For 8.H2.9c: source 204021 from whichever path the session shows on pickup; forced-off still needs `skull_set_active(id,0)` after 0x38a00 (8.H2.9 M2) unless `pre=` stays empty across starts.
