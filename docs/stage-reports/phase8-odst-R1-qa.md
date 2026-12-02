# QA 8.ODST.R1: ODST base-hooks research (T2, Opus), 2026-12-02
Reviewed: `docs/research/odst-base-hooks.md`, `docs/QUESTIONS.md` #19, against the H3 code and docs. Re-verified read-only: `sigscan` (rb) of the 25 lines,
`ghidra_query` decompiles/XrefsTo of 0x2267d4, 0x10b560, 0x1c8b9c, 0x1c8164, 0x1430f0, 0x14f228, 0x14f084, 0x109a20, 0x10ad98, 0x150f0c, 0x5ab420,
0x399750, 0x5ab350, 0x1ba4e8, plus script scans with `tools/odst/build_missions.Scenario.calls()` (calls attributed to the next script root in post-order).

**Verified OK:** 25/25 signatures hit once at the stated RVA. Call offsets 0x183 / 0x8F / 0x5C / 0x34F / 0xA8 match XrefsTo. `change_update` 0x14f084 ignores
`change_immediate`'s result and passes NULL itself when 0x21e0c8a is set, so NULL on the queued path is native (same as H3 0x12e584). TLS slot 0x40,
won byte 0xFB04, active byte 0xFAF4, actor stride 0xAB0, state words +0x2FC/+0x2FE, options size 0xFA60 (memcpy in 0x109a20) and the title ABI
(ushort CX, float XMM1) all check out. The beacon switch 0x4ed..0x4f2 and the level id table of 0x10b560 match the map scripts (beacon and
`prepare_game_level` args sc100..sc150 = 0x4ed..0x4f2; l200 = 0x4f4 from h100 `l150_mission`; terminal enum 0x4fd..0x51a). 0x10b560 has one caller,
the evaluate 0x2267ac. Hook count: 14 of 16 hooks and 21 of 24 patterns (the caps). `check_hooks.target_module()` gap confirmed: `"halo3\.dll"` misses `halo3odst.dll`.

## Major
**M1. Campaign missions end through `game_level_advance`, not `game_won`, so the main check source in sections 1.4, 5, 6.1, 6.2 row 1 and checklist 7/9 is wrong.**
Script evidence: every pool map leaves through the shared `f_end_scene`. Callers: sc100 `sc100_end_scene`, sc110 `f_unit_in_vehicle_type` (x4),
sc120 `level_end`, sc130 `level_exit`, sc140 `sc140_end_scene`, sc150 `leaving_sc150`, L200 `leaving_underground`, l300 `highway_end`.
`f_end_scene` runs, in order (sc100 nodes 2292..2370, lines 703-747): `game_award_level_complete_achievements`, `game_level_prepare(scene_name)`,
the outro, `gp_boolean_set(scene_boolean, 1)`, `gp_boolean_set(gp_l100_complete, 1)`, `game_level_advance(scene_name)`. It has **no `game_won`**.
The only campaign `game_won` is in `end_mission` (prints "end mission!", line 684), and only c200 `start` calls it (node 4114). The other `game_won` is
Firefight's `survival_end_game`. So in the campaign the `won` hook would fire for the Epilogue and Firefight only. The l300 claim
"`prepare c200` then `game_won`" is also wrong: l300 ends through `highway_end` -> `f_end_scene`.
Fix before the build:
- The doc says the completion source for all 9 pool missions is 0x10b560, keyed by (current map, id = next level).
- `G[0xFB04]` does not guard this path (0x10b560 never sets it), so the doc names a once-per-load rule for `level_advance` (per-load first call).
- D9 arming moves to `level_advance`.
- Checklist 7/9 expects `level_advance id=<next> map=<current>` at each mission end and asks whether `won` appears at all.
- The observe build logs a per-load call count `n=` on `level_advance`.
- Q19's premise ("the hub has no `game_won`") holds for every mission. Reword it; the option itself stands.

**M2. `G[0x10]==1` does not exclude Firefight (sections 3, 6.2, 7; checklist 13).** Evidence:
- 0x10ad98 = `opts valid && mode==1 && opts[0x163]`.
- In the won evaluate 0x2267d4, mode 1 with 0x10ad98 true jumps to 0x10bdc0 (the mode-2 path) after it has already set `G[0xFB04]=1`.
- The segment impl 0x1430f0 maps mode 1 to telemetry type 5 when `G[0x173]` (= opts+0x163) is set.
- `change_update` skips the level-completed handlers when 0x10ad98 is true.
- Firefight is mode 1 with a survival flag, and it runs on the campaign map files (h100, sc100..sc140, l200, l300; odst-ap-design), so the map-id rows match.
- Effect: a later check build would send `MISSION_LOAD`/`MISSION_COMPLETE` for Firefight, or lock Firefight loads.

Fix: read and log `surv=G[0x173]` (and `opts+0x163` in `change`) on start/change/won/level_advance, gate every arm or lock on `surv==0`, and rewrite checklist 13 to expect `mode=1 surv=1`.

## Minor
- m1 `G[0xFB04]` cleared at start is **V**, not H: 0x150f0c -> 0x1095b4 (@0x109834) -> 0x109a20 writes `G[0xfb04]=0` (bytes `44 88 B3 04 FB 00 00` at 0x109aec, the same shape as H3 0xeeb21).
- m2 The won evaluate is an HS evaluate `(short fn RCX, u32 thread EDX, bool init R8B)`. EDX is the HS thread index, not a "ret slot". A pass-through detour should forward all three (rule: preserve everything).
- m3 `gp_bit_set` returns bool in AL, and the detour must return the original's value. The init callers 0xef97c/0xef8d4 are called from `change_immediate` (0x14f67a/0x14f6b4) on the game thread, about 70 sets per load.
- m4 `gp_h100_from_mainmenu` = **0x6a2** (V, h100 static `test_from_mainmenu`), not "unknown". Section 6.2 and checklist 5 can name it.
- m5 h100's literal `gp_scXXX_complete` (0x521..0x526) sets are only in static `test_*` scripts. The real set is `scene_boolean` in each flashback's `f_end_scene`, not `h100_post_scXXX` (section 6.1 is wrong). The literal terminal sets (h100 `test_arg_all`, L200 `sc_arg_test_29/30`) are test-only too. Real pickups go through `f_arg_accessed` with `terminal_boolean`, so the id is known only at runtime (R).
- m6 The gp store comes in with `game_options`: 0x109a20 copies G+0xF970..0xF9EF (opts+0xF960, 0x80 B) to G+0xFA74 at every start, so MCC supplies hub progress. Log it in `change`/`start` (answers checklist 5/8 and whether Q19's exit is reachable under D9).
- m7 The ODST `main_game_start` signature (44 tokens) also hits halo3.dll once. Per-module scanning makes this safe, but appending `0F B7 40 74` would make it ODST-only.
- m8 Actor char field: `unit_die` passes actor+0x58 to a definition lookup (0x5ef944) and tests flag bit 10. Upgrade +0x58 from U to H; keep logging the raw dwords.
- m9 Headroom: the 14 hooks plus the planned `pda_activate_beacon` veto and the optional `main_game_change` log fill the 16-hook cap exactly. Say so in section 7.
- m10 Section 3's won pseudo-code drops the `mode==1 && 0x10ad98 -> 0x10bdc0` branch (part of M2).
- m11 Checklist 10: beacon_found is called from `h100_transition_to_scene`, i.e. at the hub-to-flashback transition. Expect it at entry, not at pickup.

## Q19 and decisions
Default (A) is sensible and safe: over-strict logic cannot strand a seed. The hub exit is h100 `l150_mission` -> `game_level_advance(l200)`.
The six-flashback gate in vanilla is H (`h100_all_scenes_completed`), to be checked against m6.
Not logged anywhere yet (record them in an ADR-007 ODST addendum, not as user questions):
- (1) ODST mission completion = `level_advance`, with its once rule (M1).
- (2) Firefight exclusion via the survival flag (M2).

## Verdict: GO-with-fixes
No blocker: the observe build is log-only and already hooks 0x10b560 and `game_won`. Before building:
- correct the research doc for M1/M2;
- add the `surv`, `n=` (level_advance) and gp-store (m6) log fields;
- rewrite checklist 7/9/13 as above;
- apply m2/m3 in the detour prototypes.
