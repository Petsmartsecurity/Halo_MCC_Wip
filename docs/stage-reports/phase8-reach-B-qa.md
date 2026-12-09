# QA 8.REACH.B: Reach locking, completion, chapters, goal (Opus T2, commit a6ba767 vs 1dd4e14)

**Verdict: GO-with-fixes.** 1 M, 8 m. The DLL is a faithful copy of the playtested Halo 3 lock (same `gen3::LoadGate`/`Evaluate`, same call
shapes). It adds no hook or pattern, and the impl 0x59330 is not hooked. The chapter key, launcher goal and apworld gate are right. The one must-fix
is the evidence behind the injected quit sequence, which is the step's top risk.

Gates: `run-gates.ps1 -Fast` all PASS (including hook-callers 0 FAIL / 0 WARN, generated 18 up to date, apworld-tests OK). Native tests rebuilt and run: gen3_lock 237/0, game_progress 463/0, pipe_protocol 299/0, compat 17/0,
reach_observe 122/0 (all native tests OK).

## Checked and correct
- **Original called exactly once, no register clobber.** `DetourChange` (reach_observe.cpp:460-491) has two `Orig` calls on mutually exclusive
  paths: NULL on `Action::Null`, opts otherwise. Every other detour is unchanged in shape. No new hook. `game_won` is still the indirectly-called
  script evaluate 0x1b0810, so the R10-clobbering impl pattern is not reintroduced. The new work in `change_immediate` (a mutex in
  `GetMissionAccess`, `printf`) is the same as H3's on the same `hook-callers`-cleared function. All game reads go through the existing SEH
  helpers. No store to game memory.
- **Firefight / MP untouched.** `Evaluate` needs mode 1, campaign 1 and a map id in the 12-row table. Reach ff maps are 7000+ (V,
  reach-base-hooks.md:12). Sends also need the RunGate (gtype 3).
- **Fail closed (D7).** Unknown means every pool map is locked: queued gives NULL, attach-late quits. `Wants(Reach)` is false until configured,
  and pre-config Reach completions are dropped, not kept. `SeedOn()` (Report::On) gates every send, and a locked load sends nothing.
- **D9.** Armed only by the first `counts=1` win in a pool map of an On seed; refusal only on the queued path.
- **Cutscene / Lone Wolf.** Noble Actual, Credits and Lone Wolf are rows with id 0: never locked, no completion, no chapter, no D9 arm.
- **Shipbreaker** (m70 sid 3594) has no row; the launcher logs it as "not a chapter check".
- **Chapter key.** `reach_map.h` rows equal `data/reach/missions.json` per map (generator plus the `shared-reachmap` gate). The ids are
  base+10+k (m20 k=3 sid 39337 gives 603013, m70 Keyes gives 610014). No sid repeats across maps, and the launcher keys on (code, sid) anyway. The DLL
  sends only when `g_sentMap == map`, and the launcher resolves against `m_mission` from that same MISSION_LOAD, so no chapter can be credited to
  another map. `test_agrees_with_apworld` covers ids and names: 27 ids, 28 rows with the ct_corvette_alt variant.
- **Launcher.** Reach is in `kGames`, and per_game needs every enabled game's final (tested for CE+Reach and CE+H3+Reach). one_final counts Reach
  only as goal game, and release gives only 6xxxxx. `REACH_FINAL` names match the apworld `REACH_MISSIONS` names exactly (all ASCII). Prefix
  lengths in `pipe_client.cpp` (16/12) are right. `REACH_CHAPTER:` does not collide with the `REACH: ` telemetry prefix. Access items 602000..610000
  decode as digit 6.
- **Apworld.** Ids are unchanged (location data untouched; 602000..610014). The experimental gate is kept. 1.2.15 is required only with
  `reach_enabled` (tested both ways). slot_data is unchanged, so the other games' goldens are byte-identical (no golden in the diff).

## Must fix
**M1. The quit sequence on Reach has a weaker RE basis than the docs claim, and its failure is not contained by SEH.**
(reach_observe.cpp:391-402, 617-627, 661, 836; QUESTIONS.md #33; ADR-007 Reach addendum 3; phase8-reach-B.md:14)

- **What is known.** For Reach, only the push side is verified: slot 3 0xf1bc pops engine+0xC40 and pushes onto +0xC30
  (reach-base-hooks.md:49). Nothing in the Reach docs says what the consumer of +0xC30 does with ids 0, 0xD and 1. Halo 3 had that check (H3-1 QA
  m6: "0xD in campaign sets 0x2d42564/5 exit requested").
- **What SEH covers.** `CallQuitSequence` SEH only covers the three pushes. The ids are acted on later, by the game thread's pump, outside any guard.
  A different meaning for 0xD (or 0/1) on Reach would be an unguarded game-state action, not a caught fault. So #33's "worst case is a no-op or a
  menu return" is not supported.
- **When it runs.** Not only on a checkpoint resume. It also runs on (a) any attach-late into a pool map while the state is Unknown or locked,
  for example a mission started before the slot connects, or REACH_FINAL arriving with `observe_logging=0`; and (b) every locked menu pick if the
  `queueRet` anchor failed to verify, because `src` falls to Other.
- **Fix, before the playtest, no code change needed if confirmed.**
  1. Statically find the Reach consumer of engine+0xC30 (the frame pump or the slot-2 loop) and confirm 0 / 1 / 0xD = pause / resume / exit.
     Record the address and evidence in reach-base-hooks.md and correct the #33 wording.
  2. If it cannot be confirmed, apply #33 option (c): log only, no injection, until the playtest shows MCC's own quit emits 0, 0xD, 1 on Reach.
     The telemetry already logs every shell id.
  3. Either way, add attach-late into a locked mission to the playtest list.

## Minor
- m1 gen3_lock_logic.h `Evaluate` (afterWin branch) / reach_observe.cpp:540: D9 refuses Credits (m70_a) after the final, because the queued advance
  after a pool win is nulled even for always-open rows. This is ADR D9 parity (H3 Epilogue), but it contradicts "always-open: never locked" in the
  addendum. Document it and add it to playtest item 2.
- m2 reach_observe.cpp:793-798 `Report()`: missing `queueRet` / `ckptRet` / `menuRet` anchors print nothing. A missing `queueRet` silently routes
  every locked load to the unproven QuitAfterLoad path (M1b). Add a console line.
- m3 phase8-reach-B.md "Tests": add the gate results (fast and full), which the T2 report should state.
- m4 No Reach-B PLAYTEST sheet exists yet (#33 requires one). It should also cover: attach-late and Unknown state; `observe_logging=0` with a Reach
  seed; credits after the final (m1); a Firefight load `sent=0`; and sids on all nine maps.
- m5 Behaviour change: with this DLL, Reach campaign play without an AP connection (or with a launcher older than 1.2.15) refuses every pool
  mission, because no `REACH_OFF:` ever arrives (D7, same as H3). Put it in the release notes.
- m6 game_progress.h:113 `EnabledCount` / `GoalGame`: ODST is still outside `kGames`, so ODST+Reach one_final with goal_game=ODST never sends
  GOAL, and per_game ignores ODST (known, deferred to 8.ODST.B; listed in Risks).
- m7 QUESTIONS #31 said "decide when Reach B is built". B is built and the default (a) host-only stays. Ask the user now, in the B summary.
- m8 Comment drift: gen3_lock_logic.h:1-17 says Halo 3 only ("ODST adds its own later"), and generate_early.py:73 lists goal_game "CE"/"H2"/"H3".


## Addendum (fixes) 2026-12-08 (executor; local commit, not pushed)
**M1: resolved as log-only (#33 option c), the injection is removed.** Static RE (Ghidra `reach` project, read-only; evidence in `reach-base-hooks.md` s12): the
consumer of engine+0xC30 is the frame pump **0xf26c** (flush +0xc20 / +0xc30, FIFO, dispatch on `entry+8`). **Id 0 = pause** (sets `DAT_180c1a0e2`, bit 0x200 of
`TLS+0xa0 -> +2`) and **id 1 = resume** are V. **Id 0xD is NOT confirmed**: in a campaign (`TLS+0x48 -> +0x10 == 1`) it ends at `_DAT_182a0b2dc = 0x101`
(the same shape as H3's 0x2d42564/5 "exit requested"), but no reader of that flag pair (0x2c703c, 0x5c7b0, 0xb2594, 0x353a08) turns it into
`change_immediate(NULL)`; the co-op branches call other functions. So the V bar was not met. `reach_observe.cpp`: `CallQuitSequence` deleted;
`InjectQuit` only logs (`lock_quit via=.. ok=0 injected=0` and a console line) in every non-queued case (checkpoint resume, late attach into a locked mission, launcher
state not yet sent, queued anchor unverified); the load stays marked locked (no MISSION_LOAD / COMPLETE / CHAPTER). The queued menu-path lock (NULL) is unchanged.
ADR-007 Reach addendum item 7 and QUESTIONS #33 (closed, option c) record it. "Late attach into a locked mission" is added to the stage report playtest list (item 4b)
and the new sheet `playtest/PLAYTEST-reach-locking-2026-12-08.md` (item 5). New tool: `tools/shared/ghidra/ScanDisp.java` (operand/displacement scan; copy in `tools/reach/ghidra/`).

Minors:
- **m1** documented (ADR item 7, playtest item 2): D9 refuses Credits after the final; Epilogue parity.
- **m2** fixed: `Report()` prints a line for each missing `queueRet` / `ckptRet` / `menuRet` anchor.
- **m3** fixed: gate results added to `phase8-reach-B.md` Tests.
- **m4** fixed: `playtest/PLAYTEST-reach-locking-2026-12-08.md` (attach-late and Unknown state, `observe_logging=0`, credits after the final, Firefight `sent=0`, sids on all nine maps).
- **m5** fixed: `docs/FRIENDS-SETUP.md` (shipped in dist) says Halo 3 / Reach refuse every mission until the launcher reports, and that Reach needs 1.2.15; also drops "Reach cannot be selected yet".
- **m6** accepted: ODST is outside `kGames` until 8.ODST.B (already in the Risks list); no code change.
- **m7** done: QUESTIONS #31 now says the decision is asked in the Reach B summary; default (a) stays.
- **m8** fixed: `gen3_lock_logic.h` header (Halo 3, ODST, Reach; no quit injection on Reach) and `generate_early.py:73` goal_game list.
