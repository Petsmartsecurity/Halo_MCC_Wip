# Phase 8 step 8.H3.1 - Halo 3 base hooks (static RE, offline)

## Built
- `docs/research/h3-base-hooks.md`: mission load funnel (`main_game_change` 0x12e4fc -> `main_game_change_immediate` 0x12e6d8 -> `main_game_load_map` 0x12eef0 -> `main_game_start` 0x12f778), load vs map-reset by return address (0x12ea63 / 0x12e487),
  `game_options` layout (mode, campaign id, MCC map id, path, zone set, difficulty), mission identity sources, difficulty, revert/restart/quit flags and handlers, `game_won`/title/kill-path fit, CE-style engine object + pump + host interface, locking options, 26 signatures, 6 RIP anchors, runtime checklist. Every claim tagged V/H/R.
- `data/halo3/h3_base_hooks.json` + `tests/test_h3_base_hooks.py` (5 tests; skip without MCC): signatures unique at RVA, anchors, call sites, scenario campaign/map ids == `missions.json` legacy ids, header name field.
- halo3-expert SKILL/LESSONS notes; PLAN 8.H3.0/8.H3.1 ticked.

## Key findings
- Load = `main_game_start` post-hook; direct callers are exactly 2 (load ret 0x12ea63, map reset ret 0x12e487). Same-map checkpoint revert reaches neither (H from code, R).
- Mission id = `opts+0x40` (3005..3130, V against all 11 scenario tags); difficulty `opts+0x15c` = `G+0x16c`, order easy/normal/heroic/legendary (name table V, value link H).
- Engine object is the halo1 layout (not an H2-style wrapper): CE vtable slots 3 (0xb3e8) and 9 (0xbf68) apply; `"HS: "` strings run HaloScript.
- Corrects kill-path doc: `G+0x10` is the options game mode byte. `game_won` has no once-only guard; dedupe with `G[0xfb80]`.
- Every map calls `map_reset` once (shared `end_segment`), so a map reset is not always a user restart.

## Not done / needs runtime (R)
Path string content in `opts+0x44`; MCC front-end -> session start leg; difficulty live values; revert/restart/quit sequences; thread identities; whether MCC survives `change_immediate(NULL)` (locking); header copy persistence. No DLL code, no QA pass (T1 research; Opus QA suggested before 8.H3.5).
Scratch Ghidra scripts (Dec/Dis/RangeRefs) stay in the scratchpad, as for H2.
