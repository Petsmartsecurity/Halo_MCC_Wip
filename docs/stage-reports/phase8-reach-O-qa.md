# QA 8.REACH.O: Reach observe build (Opus T2 review), 2026-12-02

Scope: uncommitted working tree minus `dox2/`, `playtest/seed*` (reach_observe.{h,cpp}, reach_observe_logic.h, dllmain, vcxproj(.filters), launcher
`REACH:` routing, check_hooks.py, data/reach/reach_base_hooks.json + reach_symbols.json, tools/reach/summarize_telemetry.py, tests, docs).
Ran: reach/check_hooks unit tests (46 OK), `run-gates.ps1 -Fast` all PASS (hook-symbols 110 sigs / 105 symbols), full gate (no -Fast, SKIP_REQUIREMENTS_UPDATE=1) all 13 PASS (mod-build, native-tests, release-package incl.).
Ghidra (`ghidra_query.ps1 -Name reach`) decompiled 0x6a8828, 0x16658, 0x35464, 0xdb578, 0x1b0810, 0x1b45b4, 0x6aa488, 0x59330, 0xa411c, 0xa2e80; XrefsTo 0x59330.

## Blocker
None.

## Major
None.

## Checked and OK
- Prototypes (Ghidra): `game_start` `bool(longlong)`, `change_immediate` `bool(char*)` (AL returned, typed `bool(void*)`); `revert` `void(uint)`,
  `restart` `void()`, `game_won_impl` `void()`, `segment` `void(byte*)`, `actor_delete` `void(uint,char)`, title evaluate `void(short,u32,bool)`;
  `actor_died` `void(uint)`, `shell_msg` `(engine,int,void*)`. All <= 4 integer args, no stack / XMM args, so `Fn4` (RCX/RDX/R8/R9 in, RAX out) is
  exact and each original is called once; the title detour returns the original's RAX (R1 m9 done).
- Script-path anchor: 0x1b0810 = `if globals_valid && G[0x1eab8]==0 { G[0x1eac0]=1; game_won_impl(); }`. Pattern byte count puts `E8` at +0x3C;
  XrefsTo gives the call at 0x1b084c, so ret 0x1b0851 is exact, and `VerifiedRet` requires that E8 to target the hooked impl (fails closed to
  `wonscript=0`, nothing claimed as script). Sound. The 5 impl callers (0x355ec/0x7bacb/0x18d123/0x1b084c/0x3a4092) match `kWonCallSites`
  and the RVA labels (+5). `counts` = `first && src==script && gate.ok()`: the forced end 0x355f1 can never count.
- Gate: map-id set on BOTH opts (G+0x50) and scenario +0x10 (primary), `gtype==3` and `mode==1` (never `!=4`); unreadable = not campaign.
  `won` carries `mapgate/gtype3/mode1`; every other game-thread line except `erase`/`segment` carries `gtype mode g11 gmap scn`.
- Chapters: `post!=pre && post!=0`, then `ChapterSet::Insert(map, sid)`, cleared at `start kind=load` and in `ClearAnchors`; full set never hides.
- Reads: TLS block, G, scenario, chapter store, actor, segment string, opts all under `__try`; shell thread reads nothing (ctx untouched).
  No store through a game pointer; no MISSION_/CHAPTER:/lock path. `keepWhenLoggingOff=nullptr` (observe_logging=0 removes hooks).
- Reload: single `obs::ModuleObserver` (stale-entry recreate, anchors committed before enable, install order from the shared lifecycle);
  `ClearAnchors` resets every per-load counter and the chapter set; tick + uninstall wired in dllmain; skull writer already skips haloreach.dll.
- Deviations: `diffO`/`diffG` instead of `diff=` is correct: `ParseDiffToken` keys on `" diff="` (HaloAP_Shared/shared/difficulty.h:49), so no
  unproven `difficulty` field is written. `src=checkpoint` is the shared `ChangeSrcName` (h3_observe_logic.h:57) and PLAYTEST, telemetry-format
  and the summariser all use it consistently. Both acceptable.
- check_hooks: `target_module` haloreach branch (+2 tests), SPECS entry (18-row table, 8 call sites, caller counts 2/5, REACH_BODY 11 consts incl.
  `mov_r8d`/`cmp_r8` encodings), ODST still uses the H3_BODY default. Launcher `REACH: ` -> `TelemetryLog::Reach` only, pipe test covers it.
- PLAYTEST Reach section covers checklist 1-14 (incl. `[nav] Button` Reach label, CE->Reach->CE->Reach round trip, Resume `src=checkpoint`,
  forced-end expectation). `git diff --stat data/` empty (only two new untracked data/reach files); CE/H2/H3/ODST code paths untouched.

## Minor
- m1 tests/test_check_hooks.py:101-123: 23 reach mutation cases, not 24 as phase8-reach-O.md says; none for kChangeFrom*/kDiedFrom* offsets (gate checks them anyway). Fix the count or add one.
- m2 summarize_telemetry.py:105/129: a `change src=checkpoint` before a Firefight start leaves `pending_ckpt` set (the FF branch `continue`s before the pop), so the next campaign fresh load is booked as a continue. Pop it in the FF branch too.
- m3 summarize_telemetry.py:93: a start with unreadable opts (`map=-`) is silently booked as Firefight; flag it as an anomaly instead.
- m4 reach_observe.cpp:482/489: `chapter=1` is not gated (the `won` line has `counts` with the gate); add `gate=` or document `chapter=1` as pre-gate.
- m5 reach_observe.cpp:497-504, 565-580: `segment` and `erase` lines carry no `gtype`/`gmap` (stage report says every game-thread line does). Add `AddCommon` or fix the claim.
- m6 docs/telemetry-format.md:23: the `reach` table row says `difficulty` comes from a ` diff=<n>` token; there is none by design (as the section below says). Reword.
- m7 docs/research/reach-base-hooks.md:109,144,151: still say `src=ckpt`; align with the shipped `src=checkpoint`.
- m8 reach_observe.cpp:361-370: per-load counters / chapter set are reset after the original `game_start` returns; harmless unless a title or won fires inside it (same as ODST). Note only.

## Verdict: GO-with-fixes
No blocker/major. The minors are summariser bookkeeping and doc wording; none affects the observe session's raw telemetry.
