# QA 8.ODST.O: ODST observe build (Opus T2 review)

Scope: working-tree diff minus apworld (committed) and the concurrent Reach work (`reach-scoping.md`, `tools/reach/`).
Ran: unit tests (260 OK), `run-gates.ps1 -Fast` all PASS (hook-symbols 92 sigs / 83 symbols), full gate all PASS.
Ghidra (`ghidra_query.ps1 -Name odst`) decompiled every forwarding target; call site checked from the installed DLL (read `rb`).

## Blocker
None.

## Major
None.

## Checked and OK
- Prototypes (Ghidra): `game_won` 0x2267d4 `void(fn, thread)`: evaluate-style handler, reads no HS arguments and ends in
  `0x123b68(thread,0)`. The detour reads G before the call, calls the original once with RCX/RDX/R8/R9 and returns RAX, so the
  HS stack is untouched and the detour adds no re-entrancy. `level_advance` 0x10b560 `void(int)`, `gp_bit_set` 0x1c8164
  `bool(longlong,int,char)` (its AL is returned via RAX), beacon `void(int)`, audio `void(short)`, segment `void(byte*)`,
  `actor_delete` `void(uint,char)`. All take <= 4 integer arguments: no stack and no XMM arguments, so `Fn4` is exact.
  Title (float) keeps its exact `(uint16,float)` typedef.
- `gp_boolean_set` offset: 0x1c7f38+0x182 = `E8 A5 00 00 00` -> 0x1c8164 (ret 0x1c80bf). **0x182 is correct**; the research's
  "+0x82" (odst-base-hooks.md:135) is a typo (+0x82 is mid-instruction). The json callsite and the gate already say 0x182.
- Every anchor/call-site/ret matches `odst_base_hooks.json` (0x14f6c1, 0x14ef85, 0x14f20c, 0xab4d4, 0x150e35, 0x399aa4,
  0x5ab3fd). Struct consts kGWon/kGDifficulty/kTlsGlobals/kGMode/kGActive/kActorSize are byte-checked by the gate (now
  generic on `facts_json`), and the mutation tests cover them.
- SEH: every game read (TLS block via `gs:[0x58]`, slot +0x40, opts, scenario, actor, segment string) is in `__try`.
  No store goes through a game pointer, and no MISSION_/lock/check path exists (pinned by `test_odst_base_hooks.py`).
- `surv=` is logged on start (plus osurv), change, won and level_advance, as QA R1 M2 requires.
  `observe_logging=0` removes the hooks (`keepWhenLoggingOff=nullptr`).
- Reload safety: all hooks go through `obs::ModuleObserver` (shared stale-entry recreate and PE identity; no raw
  `MH_CreateHook`). Anchors are committed before enable. `ClearAnchors` resets every per-load counter.
  Tick and uninstall are wired in `dllmain.cpp`.
- Gate: `target_module` maps `"halo3odst.dll"` to halo3odst, and `"halo3\.dll"` cannot match it. SPECS entry and baseline are
  in place, and the mutation cases cover offsets, consts, signature, table order and a swapped Orig.
- Launcher: the `ODST: ` prefix goes to `TelemetryLog::Odst` only (no gen change); the native pipe test covers it.
- CE/H2/H3: the only changes in their paths are the shared `facts_json` generalisation and the added tick/uninstall calls.
  The gate re-verifies the H3 constants unchanged.
- PLAYTEST ODST section covers checklist items 1-14 and 16: completion via level_advance (5/6/9), Firefight `surv=1` (8),
  beacons and audio logs (4/7), hub exit (6), reload (9). Item 15 is not asked: see m6.

## Minor
- m1 `check_hooks.py:110-111`: the `halo3odst` regex line is duplicated. Delete one.
- m2 `docs/telemetry-format.md:21`: a blank line was inserted inside the events table, so the `h3`/`odst`/`effect` rows no longer render as a table. Remove it.
- m3 `docs/research/odst-base-hooks.md:135`: "+0x82 call" should read "+0x182 call".
- m4 `odst_observe.cpp:127,139`: the comments cite `tests/test_odst_observe.py`, which does not exist. The tests are `tests/test_odst_base_hooks.py` and `mcc-ap/tests/test_odst_observe.cpp`.
- m5 `PLAYTEST.md:57`: "To turn both off" should now read "all three".
- m6 PLAYTEST ODST steps: add checklist 15 (kill a hub night patrol; actor lines, no `salt=bad`). Research item 5 says `src=init`, but the code logs `src=other`: align the wording.
- m7 Summariser: a `start surv=1` (Firefight) still counts as a campaign `loads`/difficulty and its kills count as campaign kills. The docstring says it is "never counted as campaign". Book it under Firefight only.
- m8 The gate does not byte-check `kGSurvival` 0x173, `kOptsSurvival` 0x163, `kGPrep` or `kOptsGpStore`. Fine for observe, but pin 0x173/0x163 (e.g. in 0x10ad98 / the segment impl) before the `surv==0` gate is used by locks/checks.
- m9 `DetourChange`'s `bad=1` path has no `surv=` (opts unreadable). Acceptable; the summariser treats a missing value as unknown.

## `data/h1/ce_symbols.json`
The only change is a key reorder (`kAiCountPattern` after `kActorErasePattern`): same keys, same values. It comes from running
`check_hooks.py --write`, which rewrites every baseline in source order. The gate compares dicts, so it is harmless.
**Revert it** (`git checkout data/h1/ce_symbols.json`) to keep this step free of CE files.

## Verdict: GO-with-fixes
The minors are docs/cosmetic plus one summariser booking fix (m7); none blocks the observe session.
Full gate (no -Fast, SKIP_REQUIREMENTS_UPDATE=1): all 13 gates PASS (mod-build, native-tests, release-package included).
