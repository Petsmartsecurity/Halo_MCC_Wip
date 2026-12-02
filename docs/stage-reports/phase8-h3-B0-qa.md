# QA 8.H3.B0 - Halo 3 base support design (shared with ODST)

Reviewer: Opus T2, 2026-12-01. Read-only, nothing launched, no source edited. Scope: `docs/research/h3-base-support.md`, DRAFT ADR-007.
Re-verified independently: Ghidra `halo3` XrefsTo/Decompile of 0x12e6d8, 0x12e4fc, 0x12e584, 0x9e99c, 0x12f640, 0x9c88, 0xf053c, 0x189114;
offline replay of all 26 `h3_base_hooks.json` signatures against `halo3.dll` and `halo3odst.dll` (`rb`, scratch script over `sigscan.py`);
apworld `generate_early.py`, `items.py`, `__init__.py`, tests; DLL `item_handler.cpp`, `pipe_client.cpp`, `mission_load.cpp`; launcher `pipe_protocol.cpp`, `game_progress.*`, `ap_bridge.cpp`.

## Confirmed (V)
- IDs: H3 301000..311xxx (complete B, chapters B+11..B+14 max, skull locs B+21..) collide with nothing: CE 1xxxxx, H2 2xxxxx, CE skulls 90001.., H2 skulls 92000..92034, effects 81xxx, kills >= 1e9. 24 chapters (3+3+2+2+3+3+4+2+2), Storm idx 1 excluded, matches `missions.json`.
- One_final draw: with CE+H2 the list `["CE","H2"]` is today's list, so `random.choice` consumes and returns the same; one-game seeds draw nothing; H3 appended last to the start candidates; H3-off = no extra RNG. Correct.
- Lock funnel: 0x12e6d8 has exactly 3 code callers (0x9e99c @0x9ea2b, 0x12e584 @0x12e6be, 0x12f640 @0x12f69c) + one pdata ref, no vtable ref; 0x12e4fc has 7 (queue, drained by 0x12e584). Dropping the 7-caller classification is right.
- F1 (ItemHandler CE-only, ids 101000..110000), F2 (`H2_COMPLETED`/`H2_FINAL` ignored by `pipe_client.cpp:278`), F3 (`ParseMissionLoad` hits `levels\` first -> code `solo`), F4: all reproduced.
- F5 reproduced exactly: 11/26 unique in ODST, the same 11; all game-state signatures miss. "Only plumbing is shared; ODST = traits + data + re-found game-state hooks" is the right conclusion.
- `game_won_impl` 2 callers (0x1c840, 0x1f2f7c), `cinematic_set_title_impl` 2 (0x1f20d4, 0x1f2100): matches the once-only analysis.

## Major
**M1 (B1) - The H2-only and CE+H2 "byte-identical" claim has no test.** `ce_golden.json` covers CE-only only (10 combos x 6 seeds,
`test_ce_regression.py`). `test_goal_mode.test_rng_only_used_with_two_games` asserts `goal_game in (CE,H2)`, not the value; `test_halo2.py`
pins rules, not fill/RNG. The B1 registry refactor rewrites `create_items`/`rules`/`goal` iteration (`finals = (a,b)` tuples, `LEVEL_DATA`
order), exactly what can reorder the pool silently. Fix (B1-pre, before any refactor): capture `h2_golden.json` with `ce_snapshot.snapshot`
from current code for H2-only and CE+H2 x {per_game, one_final} x {fixed, random finals} x {h2_skullsanity 0/2} x several seeds; B1 Done-when
= ce_golden + h2_golden unchanged. Then the claim is testable as asked.

**M2 (B2) - Checks can be earned in locked H3 missions.** (a) Fail-open: the design locks nothing until the access table is filled. Before
the AP connect the launcher is unconfigured, `Wants()` returns true (`game_progress.h:55`) and `SendLocation` persists to the pending file
(`ap_bridge.cpp:183-191,337`), so a locked H3 mission played before connecting yields real Complete/Chapter checks later. CE is the opposite
(empty unlocked set = everything locked, `item_handler.cpp:66-84`). (b) `quit` mode lets the locked load finish; CE sends `MISSION_LOAD` even
for a locked load (`mission_load.cpp:139-166`) and an H3 first chapter title can fire before the injected quit, so a `CHAPTER` leaks.
(c) `log` mode sends everything by design. Fix: the DLL records the lock decision per load and suppresses `MISSION_COMPLETE`/`CHAPTER`
(and later kills) for a locked load (`lock=suppressed` telemetry); lock only after the launcher said H3 is on (`H3_FINAL` sent only when
`h3_enabled`, as H2), and the launcher drops H3 events while unconfigured (`Wants(H3)` false until Configure). Native tests for both.
The "what happens to H3 before the launcher connects" rule is user-visible: make it **D7**.

**M3 (B2.4) - `null` is safe on one path and not on the other; key the action by caller.** Decompile: with a host present,
`change_immediate(NULL or mode 3)` calls 0x9c88(0,0) = host event 10 (the engine's own return-to-host, the path `main_game_return_to_menu`
0x12f640 takes with its mode-3 options) and **returns 0**. Callers: 0x12e584 (queued next map) ignores the result and itself passes NULL
when `DAT_1821a159f` is set, so `null` there is native (V); `checkpoint_options_apply` 0x9e99c (session start from MCC and checkpoint continue;
its callers 0x9f204, 0x9e278, 0x9e4a8, 0x1ce468) returns 0 = "start failed" to MCC (H: error dialog / stuck load screen). So: quit-after-complete
(always the 0x12e584 path) -> `null`; locked start via 0x9e99c -> `quit` (or `null` only after the probe). Tag the pre-hook with its return address
(as `main_game_start` already does with 0x12ea63/0x12e487) and log it in the observe/probe build.

## Minor
- m1 `MissionAccess` decode must require digit 1..6 and id >= 100000: H2 "Anger Skull" item 92000 has `id%1000==0` (digit 0, n 92).
- m2 DLL final-unlock rule must count only pool missions (exclude n=1/11), matching `rules.py` `HasAll(Access of other pool missions)`.
- m3 New slot keys `h3_enabled`/`h3_final_mission`: either emit only when H3 on (as `h2_skullsanity`) or add them to `NEW_SLOT_KEYS` in `test_ce_regression.py`; say which.
- m4 `h3_final_mission` random = 12 (skips 11 = Epilogue) differs from H2's max+1 rule; comment it in the option class.
- m5 Install race: observer attaches on the 100 ms poll (`dllmain.cpp:404`) after every reload (F6); add an attach-late check (map already loaded at attach -> log `attach_late`, apply the lock rule) and measure item 11 on every reload, not only the first.
- m6 Observe must-shows (5.1): add (a) time from `start` to the first `title` (M2b window), (b) caller/return address of each `change` (M3); item 3 must say which of `opts+0x3c`/`+0x40` is the map id (decompile uses +0x40 != -1 then passes +0x3c).
- m7 D2 should also cover "Crows Nest" (no apostrophe, from `map_id`), since names freeze at first release.
- m8 B2.2: keep `Gen3Game` traits to what H3 needs; leave ODST extension-hook fields until 8.ODST.2 (ponytail smallest change).
- m9 Launcher `Decide` hardcodes `m_ce && m_h2` (`game_progress.cpp:149`); B2.1 test must cover CE+H3 and H2+H3 release, not only all three.
- m10 Quit-after-complete always kicks to menu even when the next mission is unlocked (CE precedent); confirm with the user as part of D5 or keep and document it.

## Decisions (item 5)
D1-D6 are correctly user decisions. Add D7 (pre-connect H3 behaviour, M2). D5 and the lock-path split (M3) are engineering once the probe runs.

## Verdict
- **B1 (apworld): GO-with-fixes** - M1 (h2_golden captured before the refactor), m3, m4, m7 (with D2).
- **B2 (launcher + DLL): GO-with-fixes** - M2 and M3 written into ADR-007 d5/d6 before B2.3/B2.4; m1, m2, m5, m8, m9 in the build; B2.4 `quit`/`null` stay behind the observe session (5.1 + m6) and the probe. B2.1-B2.3 may start once ADR-007 is amended.
