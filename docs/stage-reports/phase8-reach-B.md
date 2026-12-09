# Stage report 8.REACH.B: Reach locking, completion, chapters, goal (T2, experimental, unplaytested)

## Built
- **ADR-007 Reach addendum** (decisions 1-6). Chapter pipe shape: new line `REACH_CHAPTER:<sid>` (decimal string-id VALUE = what the chapter-title store holds), resolved by the launcher through generated rows (map code, sid) in `reach_map.h`. Reused `CHAPTER:<idx>` rejected (cap 999, wrong key); sending the string name rejected (no engine string read needed).
- **Generated table** `tools/reach/gen_shared_missions.py` -> `HaloAP_Shared/shared/reach_map.h` (12 maps, 28 chapter rows incl. the `ct_corvette_alt` variant; ASCII-folded names; gate `shared-reachmap`, `tests/test_gen_reach_map.py`, REGISTRY row). Always-open rows: Noble Actual, Credits, Lone Wolf (#22 A).
- **DLL** (`reach_observe.cpp`, no new patterns/hooks, 11 of 16): `gen3::Traits` row (digit 6); `change_immediate` pre-hook runs `LoadGate::OnChange` (queued path a2e6a: original called once with NULL; other paths: load finishes, marked locked, log only (QA M1: no quit injected, #33 c)); `game_start` post-hook sends `MISSION_LOAD` (unlocked, RunGate ok, seed On); `game_won` evaluate detour sends `MISSION_COMPLETE` after the original, arms D9 (`why=afterwin`); title detour sends `REACH_CHAPTER` (due, RunGate, unlocked, pool map, load sent); fail closed until `REACH_FINAL/OFF`; `observe_logging=0` keeps hooks on a Reach seed; late attach runs the rule. `pipe_client.cpp` parses `REACH_COMPLETED/FINAL/OFF`. Firefight/MP = map ids outside the table plus the RunGate = untouched. Writes: none to game memory and, after QA M1, no engine call at all besides the original hooks.
- **Launcher** (1.2.15): `Game::Reach` in `kGames` (goal, per_game, one_final, release), `Wants(Reach)` false until configured, `ReachDllMessages`, `IsReachCode`, `ReachChapter`, `ParseReachChapter`, REACH_CHAPTER handler, cutscene-class log line.
- **Apworld**: `REACH_CLIENT_VERSION = (1, 2, 15)` required only when `reach_enabled`; experimental message and option doc say what works (locking, mission + chapter checks, DeathLink; no kills/skulls/effects). slot_data unchanged (already carries `reach_enabled`/`reach_final_mission`), so CE/H2/H3/ODST goldens are byte-identical.

## Tests
Native: Reach rows/lock/D9/always-open/Firefight-untouched (`test_gen3_lock`), goal incl. **CE+Reach per_game never sends GOAL after CE alone** (A-QA m1), one_final, release, early completions, chapters per map, REACH_* messages (`test_game_progress`), `ParseReachChapter` + Reach MISSION_LOAD (`test_pipe_protocol`), version 15 (`test_compat`). Python: map generator, version chain (`test_compat_versions`), apworld gate + version (`test_reach`).

Gates (after the QA fixes, 2026-12-08): `run-gates.ps1 -Fast` all PASS; full gate (mod-build, native-tests, release-package) all PASS; `release_pack.py check dist\HaloAP-release` ok.

## Confidence
V: chapter key and store value (observe telemetry: e3c/e3d/e3e, a72b), camp=1, queued ret a2e6a, win via script evaluate with `counts=1`, table ids = apworld ids (test). V: the slot-3 consumer is the pump 0xf26c and ids 0/1 are pause/resume (reach-base-hooks s12); H: the effect of 0xD (flag pair 0x2a0b2dc/d), so nothing is injected; every map's title value equals its sid (2 of 9 maps seen). R: everything in game.

## The playtest must confirm
1. MCC menu pick of a LOCKED mission returns to the menu (`change lock=null why=locked`), an unlocked one loads and logs `MISSION_LOAD` + `[ap]` map line.
2. A win sends `MISSION_COMPLETE`, then MCC's auto-advance is refused (`why=afterwin`) and the launcher shows the location.
3. Chapter cards on each map send `REACH_CHAPTER:<sid>` and the launcher names the chapter (all 27; Shipbreaker is excluded and may never show).
4. Resume/continue into a locked mission (checkpoint path): the load finishes, the console says nothing is injected, no checks leave, no crash (QUESTIONS #33 option c); record what MCC sends on its own quit (shell ids).
4b. **Late attach into a locked mission** (mission started before the slot/launcher connects, or REACH_FINAL arriving late): marked locked, nothing injected, no checks (QA M1).
5. Lone Wolf and Credits open with no lock and no check; after a Lone Wolf win MCC's next map is not refused (#34).
6. CE -> Reach -> CE round trip: hooks reinstall, no stale lock state; Firefight untouched; CE+Reach per_game: GOAL only after both finals.

## Risks
Top: a non-queued locked load (resume, late attach) plays on without checks and is not quit (#33 c); the queued path refuses it. Others: co-op guest completion is not observed (#31 default a); a launcher older than 1.2.15 is refused only if the seed has Reach; the m1 goal gap remains for ODST (8.ODST.B); the DLL is not Opus-QA'd (T2: needs QA before it goes to friends).
