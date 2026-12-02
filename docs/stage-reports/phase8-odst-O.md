# PLAN 8.ODST.O: Halo 3: ODST observe-only build (T2)

Status: built; full gate (`tools/run-gates.ps1`, no `-Fast`, SKIP_REQUIREMENTS_UPDATE=1) all PASS on the pre-doc tree: unit-tests, hook-symbols (92 signatures, 83 symbols), mod-build, native-tests, release-package, apworld-tests.
**Not run in the game** (hard rule): every runtime claim is R until the observe session (`docs/PLAYTEST.md`, "Halo 3: ODST observe-only session"). Opus QA of the diff pending.

## What was built
- `mcc-ap/HaloAP_DLL/hooks/odst_observe.{h,cpp}` + `odst_observe_logic.h`: one `obs::ModuleObserver` for `halo3odst.dll` (reload safety, stale-entry recreate and retries come from `module_observer`; no raw `MH_CreateHook`, no own thread). 14 hooks (the H3 nine + `level_advance` 0x10b560, `gp_bit_set` 0x1c8164, `beacon_found` 0x1c8b9c, `audio_log` 0x1c8cbc, `segment` 0x1430f0) and 8 anchor patterns = 22 of 24 (research planned 7 anchors; the 8th, `gp_boolean_set` 0x1c7f38, gives the verified script-set return address 0x1c80bf, call offset **0x182**: the research text said +0x82, a typo, the ret it names is right).
- Detours forward every register and return the original's value (Won, LevelAdvance, GpBitSet, Beacon, Audio, Segment, Delete: four-register pass-through returning rax; Start/Change/Title/Shell/Died/Revert/Restart as in H3). No lock, no check, no `MISSION_*` message, no write.
- Log fields per the research section 7: `surv=` on start/change/won/level_advance (+ `osurv`), `level_advance` id/map/surv/`n`/`once`/`hub`/`prep`, `won` first/was/mode/surv/prep/map, `gpstore` line after each start (opts+0xF960, non-zero dwords), `gp` (src script|other, thinned), `beacon`, `audio` (raw short), `segment` (<= 40 chars, SEH), actor `raw=` dwords +0x54..+0x70 and state words +0x2FC/+0x2FE. Completion = `level_advance`, not `game_won`.
- The ODST `game_start` signature carries the 4 extra tokens (QA R1 m7), so it no longer also hits halo3.dll.
- Shared layer: ODST rides on the H3 logic (`odst::` re-exports `h3::` helpers); there is no ODST mission table or lock row because nothing is locked yet.
- Gate wiring: `tools/shared/check_hooks.py` `target_module()` recognises `halo3odst.dll`; `SPECS['odst_observe.cpp']` (baseline `data/odst/odst_symbols.json`, facts `data/odst/odst_base_hooks.json`); the H3 struct-constant check now runs for any spec with `facts_json` (all six ODST constants verified against code bytes).
- Launcher: `ODST: ` pipe lines -> `TelemetryLog::Odst` -> `{"ev":"odst",...}` (same `ObserveLine` as H2/H3). Gated by `observe_logging` like H3's telemetry; off removes the hooks (no `keepWhenLoggingOff`). `dllmain.cpp`: tick + uninstall; the forced-skull writer already skips `halo3odst.dll`.
- `tools/odst/summarize_telemetry.py` (loads the H3 summariser's grammar by path; Firefight kept apart; flags a win outside c200 and a second `level_advance`); REGISTRY row; `docs/telemetry-format.md` `odst` section; PLAYTEST section from the checklist.

## Tests
- Native `mcc-ap/tests/test_odst_observe.cpp` (39 checks: message, survival gate, once rule, hub id, gp thinning, segment sanitising, store/raw formatting); `test_pipe_protocol.cpp` gains an `odst` line check.
- Python: `test_odst_base_hooks.py` (source = json = baseline, observe-only shape, forwarding, surv on gated lines, reset list, wiring; installed: all 30 signatures unique at RVA, anchors/call sites, 11 maps' scenario ids), `test_odst_telemetry_summary.py` (7), 12 new `check_hooks` mutation cases + `target_module` tests.

## Decisions / R items for QA and the session
1. QUESTIONS #21 (default applied): ODST observe is on by default like H2/H3.
2. R: whether `gp_bit_set`'s real prototype is `bool(u32*, int, char)` (assumed from the QA m3 note); the pass-through is exact either way. Whether `data_mine_set_mission_segment` runs under MCC at all. Actor `ch` (+0x58) is H; the `raw=` dwords settle it. `gdiff`/`diff` order, thread ids, MCC's reaction on the queued path: checklist 3, 4, 12.
3. Not done here (by design): lock, checks, D9 arming, the veto hooks, the ODST mission table and `Traits` row.

## QA fixes (phase8-odst-O-qa.md, GO-with-fixes)
- m1 duplicate `halo3odst` regex line removed; m2 blank line inside the telemetry-format events table removed; m3 research `+0x82` -> `+0x182` (and `src=init` -> `src=other` in checklist 5, m6); m4 two comments now cite the real tests; m5 PLAYTEST "both" -> "all three"; m6 PLAYTEST step 8b = checklist 15 (kills, no `salt=bad`).
- m7 summariser: a `surv=1` start and its deaths/erases are booked as `firefight_starts/kills/erases` only (no campaign load, difficulty or kill); test extended.
- m8 gate pins the survival flag: json function `game_survival_flag` 0x10ad98 (`cmp byte [rcx+0x163],0` byte-checked), `kGSurvival == kGMode + kOptsSurvival`, both added to `data/odst/odst_symbols.json`; mutation tests for 0x163 / 0x173.
- `check_hooks.py --write` now skips baselines whose content is unchanged (no key-order churn on CE files; none was touched). m9 accepted as is.
