# Stage report: spike sniper rifle in a10 (PLAN 6.E-B spike, QUESTIONS #17)

Offline only; no DLL code, no game launch, MCC install read-only (Ghidra on a scratchpad copy of `re-projects/halo1`; all processes it started have exited). Details and sources: `docs/research/spike-sniper-a10.md`.

## Delivered
- `tools/h1/tag_closure.py` (closure walker + memory-span model + donor comparison), `tools/h1/merge_model.py` (in-memory dry merge), `tools/h1/check_merge.py` (independent verifier), `tests/test_h1_tag_merge.py` (11 tests: synthetic maps, 5 mutation tests, real-map checks that skip without MCC), `data/h1/spike_sniper_a10_deps.json` (generated, 73 KB, no game bytes).
- Findings: donor-independent closure (all 5 donors identical, a30 chosen), 86 tags to copy / 87 reused, 343 KB appended, 49 MiB free; merge verified by the independent checker (0 errors; 6 pre-existing a10 unresolved ids reported, not caused by us); all 13 absent-weapon cells also pass offline.
- Static engine findings (V, halo1.dll): hook point `0xa9b7d4` entry; exactly three things to change (`*block`, `block+0xC`, `DAT_181c34fb0`); every per-class pass (sound, weapon, bitmap, network index) iterates the live table, so appended tags are covered automatically; the **only** DLL-side replication is model vertex/index buffers (26 parts, 486 KB + 22 KB).

## Recommendation: GO for the in-game step, staged
- **Stage A (GO now):** hook `0xa9b7d4`, apply a generated plan, alias the 3 `mod2` deps to existing a10 models. Proves table growth + all automatic passes + spawn + HUD + sound + damage. 4-6 days incl. Opus QA (T2 review mandatory: injected memory writes). P(works) ~70 %.
- **Stage B (decide after A):** real geometry via supplement buffers. Needs ~1 day of static RE first (`0x209b70` vtable, lock/unlock slots, `0xb7f3e4` free path). 4-7 days. P(works) ~55-60 % given A.
- Kill criteria: A crashes at load in a way the checker/plan cannot explain after 2 days of bring-up, or the unload path (`0xb7f06c`) corrupts a second load -> NO-GO, fall back to phase B fallback lists.

## Updated odds/effort (phase B had: 3-5 weeks, ~40 %)
- Remaining for sniper-in-a10 fully working (A+B): **~1.5-2.5 weeks, ~45-50 %**; functional with placeholder model (A only): ~70 %. The offline half (tool, verification, plan model; the largest unknown "per-class init") is done and mapped, which is where the odds improved (40 -> ~50 %); the GPU buffer step is what remains of the original risk.
- Generalising to all 13 missing cells (sniper x5, shotgun x5, rocket x3): tool already passes all 13 offline. Per extra cell ~0.5-1 day (plan generation, plan hash into gate, playtest note); total **~1-1.5 weeks after the sniper works**, same hook, same DLL code (plan data only). Constraints hold on every map: free room >= 47.5 MiB, tag count limit (0x2800 net table) far from reached.

## Gates
`unit-tests` shows 2 failures in `tests/test_effect_ids_agree.py` (`native:sniper_drop`, arbitrary text in commands) that come from uncommitted effect-table work by another session, unrelated to this step (my tests: 11/11 pass; `python -W error::SyntaxWarning` clean). Other gates not re-run (no mod/DLL change).

## Open items for the next step
Pattern + `ce_symbols`/hardcoded-offset registration for `0xa9b7d4`, `0xb7ed0c`, `0xa9df94`, `0xa9dfe4`, `0xae790`, `0xae830`, `0xae750`, `0x209b70`, `0xa9b35c` (RIP/prologue-anchored, never hard-coded); plan emitter (`--emit-plan`) from `merge_model` (copy ranges + patches + fingerprint); decision on save-compat policy (doc 4.5).
