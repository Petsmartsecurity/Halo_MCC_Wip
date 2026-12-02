# PLAN 8.REACH.O: Halo: Reach observe-only build (T2)

Status: built; full gate (`tools/run-gates.ps1`, no `-Fast`, SKIP_REQUIREMENTS_UPDATE=1) all 13 gates PASS (unit-tests, hook-symbols 110 signatures / 105 symbols, hardcoded-offsets, mod-build, native-tests, release-package, apworld-tests). Nothing committed.
**Not run in the game** (hard rule): every runtime claim is R until the Reach observe session (`docs/PLAYTEST.md`, "Halo Reach observe-only session"). Opus QA of the diff pending.

## What was built
- `mcc-ap/HaloAP_DLL/hooks/reach_observe.{h,cpp}` + `reach_observe_logic.h`: one `obs::ModuleObserver` for `haloreach.dll` (stale-entry recreate, retries, reload-safe install order from `module_observer`; no raw `MH_CreateHook`, no own thread). 10 hooks (`game_start`, `change_immediate`, `revert`, `restart`, `game_won_impl`, `title`, `shell_msg`, `actor_died`, `actor_delete`, `segment`) + 8 anchor patterns = 18 of 24 (research counted 17: the 8th, the won evaluate 0x1b0810, is the script-path anchor that gives ret 0x1b0851; `engine_slot2_start` stays info-only in the json).
- Detours forward every register and return the original's value (revert, restart, won, title, segment, delete: four-register pass-through; the title detour returns rax, QA R1 m9). No lock, no check, no `MISSION_*`/`CHAPTER:` message, no write; `observe_logging=0` removes the hooks.
- `won`: won/lost bytes read before the call, win time `G[0x1eabc]` and bytes after (QA M1); `src` by return address (script = derived 0x1b0851, forced/net/packet/ending by RVA label); `counts=1` only for first + script + campaign gate. Gate = map-id set of the 12 ids on options and scenario (primary) + `gtype==3` + mode 1, never `!=4`. Every game-thread line carries `gtype mode g11 gmap scn`.
- `title`: store before/after, `changed`, `chapter=1` once per (load, map, sid) when changed to non-zero (`ChapterSet`, reset at `start kind=load` and in `ClearAnchors`). `revert`/`restart`/`start kind=reset` are separate lines to be correlated (m6).
- Gate: `check_hooks.py` gets `SPECS['reach_observe.cpp']` (18-row table, 8 call sites, caller counts start=2 / won=5, struct constants byte-checked against `REACH_BODY`: kActorSize, kGWon, kGWinTime, kGMode, kGActive, kTlsGlobals, kGWonMark, kChapterStore, kTlsChapter, kGDifficulty, kGType) and `target_module()` knows `haloreach.dll`. New `data/reach/reach_base_hooks.json` (18 research signatures + `won_evaluate`, `game_difficulty_get`, `game_type_reader`, all unique at their RVA) and `reach_symbols.json`. `--write` skipped every other baseline (`git diff --stat data/` shows only `data/reach`, two new files).
- Launcher: `REACH: ` -> `TelemetryLog::Reach` -> `{"ev":"reach",...}` (no `diff=` token on purpose: the difficulty order is R). `dllmain.cpp`: tick + uninstall (the forced-skull writer already skips `haloreach.dll`).
- `tools/reach/summarize_telemetry.py` (Firefight apart; completion only `src=script counts=1`; flags forced ends), REGISTRY row, `docs/telemetry-format.md` `reach` section, PLAYTEST "Halo Reach observe-only session" (checklist 1-14, `dist\HaloAP-release`, any local test room).

## Tests
Native `mcc-ap/tests/test_reach_observe.cpp` (completion gate, Firefight gate, chapter dedupe, won-source classifier, quit, shared helpers) + a `reach` line in `test_pipe_protocol.cpp`; `tests/test_reach_base_hooks.py` (source = json = baseline, observe-only shape, before/after reads, wiring, installed DLL: signatures, anchors, call sites, the five `game_won_impl` callers, scenario ids of all 12 maps); 24 `check_hooks` mutation cases + `target_module` tests; `tests/test_reach_telemetry_summary.py` (7).

## Decisions / R items
- No new QUESTIONS entry: #26 (default on) covers it. The extra `won_evaluate` anchor and `change src=checkpoint` (the shared H3 name, not `ckpt`) are small, noted here.
- R for the session: `gtype==3` on a real Firefight start (H), the scenario-pointer global holds the scenario tag (H), `diffO` order, actor character field, whether `segment` runs in MCC, thread ids, co-op guest `src=net`.
- Not done by design: lock, checks, D9, Reach mission table/`Traits` row (8.REACH.B).

## QA fixes (phase8-reach-O-qa.md, GO-with-fixes)
- m1 mutation cases: added `kDiedFromUnitDieCall`, so the claim of 24 reach cases is now true. m2 summariser pops `pending_ckpt` on a Firefight start (test: a continue request before a 7000 start leaves the next m30 fresh load a load). m3 a start with unreadable options is flagged as an anomaly (test).
- m4 `title` carries `gate=` (map-id set + gtype 3 + mode 1) next to `chapter=`. m5 `segment` and `erase` lines now carry `AddCommon` (gtype mode g11 gmap scn). m6 telemetry-format `reach` row reworded (no `diff=` token). m7 research doc `src=ckpt` -> `src=checkpoint`. m8 comment in `DetourStart` (noted only).
