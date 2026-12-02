# QA 8.REACH.R1: Reach base-hooks research (T2, Opus), 2026-12-02
Reviewed: `docs/research/reach-base-hooks.md`, `docs/QUESTIONS.md` #26 (uncommitted), against the ODST R1 QA lessons, ADR-007 and LESSONS 2026-12-02.
Re-verified read-only: `sigscan` (rb) of all 18 lines; `ghidra_query` decompiles of 0x59330, 0x1b0810, 0x35538, 0x3ac338, 0x57174, 0x56c3c, 0xa411c,
0x16bd8, 0x16658, 0x1b45b4, 0x44fc94, 0x58d0c, 0x58eec, 0xa2d50, 0xa3ffc, 0x33a88; XrefsTo 0x56c3c, 0x263eabf, 0x44fc94; a disp32 scan of `.text` for
0x1EAB8; script scans of all 12 campaign maps + 4 Firefight maps with `tools/reach/build_missions.Scenario` (read-only).

**Verified OK:** 18/18 signatures hit once at the stated RVA (44 tokens, `chapter_title_eval` 83). `game_start` has exactly the two callers
(0xa3155 / 0xa2c8e). `change_update` and `return_to_menu` ignore `change_immediate`'s result; `checkpoint_apply` uses it. The pump 0x33a88 calls revert,
then restart, then the game-end handler 0x35538 (flag 0x263eabf). The won evaluate gates on globals-valid and `G[0x1eab8]==0`. The impl is a no-op once
the byte is set. Title evaluate ABI is `(short CX, u32 EDX, bool R8B)`. Game type `G+0x14e8`: 1..2 "mglo", 3 "campaign", 4 "survival" (0x3ac338).
Completion: every one of the 12 maps has exactly two `game_won` nodes: the uncalled static `end_mission` (dead), and one live mission-end script.
Hook/pattern counts fit (10/16, 17/24).

## Major
**M1. The completion rule counts a forced game end as a mission completion (sections 1.4, 5, 11.3).** The rule "first `game_won_impl` with `first=1` while
`gtype==3`" does not filter by source. The game-end handler 0x35538 runs from the pump when 0x263eabf is set. It calls `revert(0)` (ret 0x35587),
then `game_won_impl` if `G[0x1eab8]==0`, then writes win time `G[0x1eabc]=0`. So it produces `first=1` with `src=0x355f1`.
0x263eabf has three writers: 0x44fc94, 0x3a3ee4 and 0x40a008. 0x44fc94 sets it in **single-player campaign**: its `mode==1 && !0x58d0c` branch
(0x58d0c = "more than one player", V) does this when a session member state is non-zero. So a session-driven end (cause unknown, R) would send
MISSION_COMPLETE for an unfinished mission.
Fix (doc + observe build):
- State completion as `first=1 && src==script (ret 0x1b0851)` for solo/host. The co-op guest's `0x18d128` stays R (checklist 14).
- Never count 0x355f1, 0x3a4097 or 0x7bad0.
- Log `G[0x1eabc]` **after** the original call: 0 = forced end; the script path stores a time.
- Checklist 8: quitting to the menu and pausing to end the game must show no `won` line, or only `src=0x355f1`; record which.

## Minor
- m1 Section 5 table drops m50: The Package ends via `starport_objective_control` [1, live] (V). The "10 story maps" claim still holds. Also mark `end_mission` [3] as dead.
- m2 Clearing the won byte at each start is **V**, not R: `game_start` -> 0x56c3c (@0xa4164) -> 0x57174 (@0x56def) writes `G[0x1eab8]=0`, `G[0x1eac0]=0` (0x57219 `88 9F B8 EA 01 00`), on both fresh load and reset.
- m3 Firefight: the scenario campaign id is NOT a discriminator. ff10_prototype and ff45_corvette have campaign 1 with map ids 7000/7110; ff_unearthed 7500; cex_ff_halo 10080 (V offline).
- m3 (cont.) Stronger static check: make the map-id set {5005..5080, 12 ids} on both opts+0x40 and scn+0x10 the **primary** gate. It is V and the Firefight maps are separate files. Keep `gtype==3` as the second gate: `==3`, never `!=4`, because "firefight" also exists as a separate engine name next to `survival_game_engine` in the string-id table at 0x9bd8f8 (H). "4 = MCC Firefight" stays H until checklist 5.
- m4 Chapters: the second `chud_show_screen_chapter_title` argument is a literal string_id 0 (V: m10/m45/m70, type-9 node, value 0), not R.
- m4 (cont.) 0x1b45b4 stores only when 0x865e8 returns non-NULL, so an evaluate pass with unresolved args leaves the store stale and logs `changed=0`. Expect two or more lines per call.
- m4 (cont.) The dedupe rule is sound if written as: emit when `post != pre && post != 0`, once per (load, map, sid). Re-sending after a revert/restart is harmless (AP locations are idempotent).
- m5 Lock/checkpoint: `checkpoint_apply` calls `change_immediate` only when globals are invalid or 0x58360(current opts, ckpt opts) is false (V). An in-mission revert therefore never reaches the lock or `game_start`, so not locking that path is safe for reverts.
- m5 (cont.) Its other callers (0x1735c, 0x16888, 0x171a0c: resume/join, U) can load another map. The lock step therefore also needs a check at `start kind=load` (H3 "load, then quit"). Add an MCC Resume/Continue start to checklist 3, logging `change src=ckpt` + map.
- m6 Revert/restart hooks are safe: game thread, called from the pump only (+ handler). Prologues carry no rel32 in the first 5 bytes; `game_won_impl` has a RIP `mov` at +4, which MinHook relocates. A failed revert sets 0x263eab8, and restart runs in the **same** pump tick: expect `revert` -> `restart` -> `start kind=reset` together.
- m7 Section 3.1 has 18 lines, but the plan counts 17 patterns: say `engine_slot2_start` is info-only (not scanned) or count it.
- m8 `game_won_impl` writes a 16-bit 1 at 0x1EAB8, so it also clears 0x1EAB9 (the lost byte, written by 0x59ec1). Log both bytes pre and post.
- m9 Title detour: forward the return register too (declare a u64 return, not void); ODST m2 rule.
- m10 Checklist 1/12 (`[nav] Button` Reach label, CE->Reach->CE->Reach round trip with repeated install lines) is complete and matches LESSONS 2026-12-02.

## QUESTIONS #26
Default ON under `observe_logging` is sensible. The build is log-only, and the hooks install only when `haloreach.dll` loads. A signature miss only logs "not found", and the observe session needs it on. No change.

## Verdict: GO-with-fixes
No blocker: the observe build is log-only, and every hook identity, ABI and signature checks out. Before building:
- fix the completion rule and add the post-call `G[0x1eabc]` + `src` fields (M1);
- make the map-id set the primary Firefight gate (m3);
- fix the m50 row and the won-clear tag (m1/m2);
- add the Resume row to checklist 3 and the quit/forced-end expectation to checklist 8.
