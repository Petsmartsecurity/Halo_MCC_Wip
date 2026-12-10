# QA 8.ODST.B (T2, Opus): ODST locking, completion, beacons, goal (commit dbf7091)

Scope: `git diff c30bbc8..dbf7091` without `HaloAP_launcher/thirdparty/` and goldens. Read: stage report, ADR-007 ODST B addendum,
QUESTIONS #41, `odst-base-hooks.md`, R1 QA, 12-04 observe report + telemetry (`haloap_telemetry_20261204-000505.jsonl`),
`gen3_lock_logic.h`, `odst_observe(.cpp|_logic.h)`, launcher / apworld diffs, native + Python tests. Bars: H3 B2 QA, Reach B QA.

## Verdict: GO-with-fixes

No blocker. The lock is fail-safe: every check needs `SeedOn()` + a sent `MISSION_LOAD` for the same map + an unlocked load +
`surv==0`, and NULL is used only on the verified queued path. Two Majors, both about the ODST hub, should be fixed before the
ODST playtest because they decide what the playtest can show (M1 is the #41 e default; M2 is a goal that can fire out of logic).

Counts: **B 0 / M 2 / m 7**. Gate re-run by QA: `run-gates.ps1 -Fast` all PASS (apworld-tests OK); native tests not re-run (full gate is the author's).

## Evidence check (item 1)
Spot-checked against the 12-04 telemetry, all match: `change src=queue ret=14f20c` for sc100 (n=3, 45), h100 (n=56), hub -> sc100
(n=123), sc100 -> h100 (n=228), sc110 (n=246); queued quit `mode=3 path=mainmenu` (n=41); `queue=1` install; shell 0/0xD/1
(n=38-40) and 0/0xD (n=48-49); `beacon id=4ed` (n=120), `level_advance id=4ed map=5000 n=1` (n=122), `level_advance id=529
map=6100 n=1` (n=227) followed by the hub load and segment `h100_post_sc100` (n=232). V/H/U labels are honest.
H used to change behaviour: exactly one, **NULL on the queued path returns to the menu on halo3odst.dll** (H). Acceptable: it rests on
V static evidence (`change_update` itself calls `change_immediate(NULL)` for a queued return to menu, research s5) plus identical
bytes to H3 where it is runtime-proven; playtest step 1 exercises it first. U facts (0x4F4 at runtime, engine+0xC30 consumer) change
nothing in the game (hub goal only reports; no injection).

## Majors

### M1. D9 refuses the flashback -> hub return (QUESTIONS #41 e): fix = exempt the hub from D9
- Where: `mcc-ap/HaloAP_DLL/hooks/gen3_lock_logic.h:192` (`afterWin && src==Queue` -> Null for any row, hub included), armed from
  `odst_observe.cpp:554`. Test `test_gen3_lock.cpp` TestOdstLock asserts the refusal (`OnChange(Hub) == AfterWin`).
- Failure scenario: after every flashback win the queued `change map=5000` (V, n=228 is exactly this load) is NULLed. The player
  lands in the MCC menu and never sees `h100_post_scXXX`. ODST's campaign spine is the hub: beacons 2..6 only appear as the hub
  advances, and the hub exit 0x4F4 (the hub-final goal) is only reachable at the end of that progression. Whether picking Mombasa
  Streets from the menu restores the post-flashback state is **U**: hub progress is the gp store MCC passes in the options
  (`opts+0xF960` -> `G+0xFA74`, V), and 12-04 shows MCC did carry it into a later menu load (sc110 n=247-254: init sets 0x51c,
  0x51d, 0x521 = sc100 complete, 0x4f7..0x4fb), but that was AFTER the hub return had loaded and the player quit from it. Nobody
  knows whether MCC commits the store at the `level_advance` host notify or only from the next level's options, nor whether a
  menu-started hub honours it (`gp_h100_from_mainmenu` 0x6a2 exists, so the hub treats menu entry specially). Worst case: hub
  progress is lost after each flashback, beacon checks 2..6 and the hub-final goal become unreachable in a normal playthrough.
- What D9 protects in H3: it is a user UX rule (2026-12-02, "after a win, always back to the menu", CE `g_quitAfterComplete` parity)
  so the auto-advance never carries the player into the next linear mission. It is not a lock: the auto-advance into a LOCKED
  mission is already refused by the ordinary Locked rule. For ODST's flashback -> hub return none of that applies: the hub is
  always open (never a check, never locked), the next move out of the hub is a beacon -> flashback load that goes through the normal
  lock (`Evaluate` on the queued path, NULL when locked), and the completion was already sent before the return. Skipping D9 there
  opens nothing that is not already open from the menu. It keeps D9 where it still means something: l200 -> l300 and l300 -> c200
  (Epilogue, H3/Reach parity).
- **Recommendation: skip D9 when the queued next load is the hub.** Smallest change:
  1. `gen3::Traits`: add a defaulted last member `int d9OpenMap = -1;` (aggregate init of the H3/Reach rows stays valid).
  2. `Evaluate` line 192: `else if (afterWin && in.src == h3::ChangeSrc::Queue && in.map != t.d9OpenMap) {...}` (row is known here;
     the Allow leaves `afterWin` set, `OnStart(Load)` clears it as today).
  3. `odst_observe.cpp:182`: append `odst::kHubMap` to `kTraits`.
  4. Tests: replace the `AfterWin` assert with `Allow` for the hub; keep `AfterWin` for Data Hive -> Coastal and Coastal -> Epilogue;
     after the allowed hub return a beacon -> locked flashback is still `Null/Locked`. ADR-007 ODST B addendum 3 + #41 e text, stage
     report risk line and playtest step 3 ("returns to the hub, `h100_post_scXXX` segment").
  This needs the user's OK only because it amends a user decision (D9) for one game; as QA I recommend it as the default.

### M2. Hub-final goal is not gated by AP progress: can fire out of logic
- Where: `mcc-ap/HaloAP_DLL/hooks/odst_observe.cpp:563-571` (hubGoal = hub exit, once, SeedOn, not suppressed, hub MISSION_LOAD sent,
  FinalN == 2) and launcher `ap_bridge.cpp` MISSION_COMPLETE -> `OnMissionComplete` (FinalIndex only).
- Failure scenario: a pool final opens only when every other pool mission is completed (`MissionAccess::Allowed`), but the hub is
  never locked, so the hub-final goal has no AP gate at all. The in-game exit to Data Hive is gated only by the game's own gp store,
  which MCC keeps in the profile across sessions (V: n=247-254). A player whose profile already has ODST progress (or who plays
  flashbacks from the menu with a later-fixed M1) can walk out of the hub and send the goal before holding the items the apworld
  requires ("victory needs all six flashback Access items and every other ODST Access item", `mcc_options.py:278`).
- Fix: in the hubGoal condition also require every pool row of the ODST table (other than the final, i.e. all 8) completed per the
  launcher, the same rule as a pool final. Add `bool MissionAccess::AllPoolCompleted(const Traits&) const` (loop like `Allowed`'s
  final branch) and test it in `TestOdstRow` (hub final, 7 of 8 completed = false, 8 = true). Print `[odst] hub exit before every
  ODST mission is complete: no goal` otherwise. This also answers #41 b: keep the hub as an allowed final (no RNG / golden change),
  but only with this gate and M1, and with `level_advance id=4f4 map=5000` as a required playtest line.

## Minors (one line each)
- m1 `odst_observe.cpp:554-571,610-611`: the arm / hub-goal / beacon-send predicates are inline in detours and untested; extract
  them as pure functions in `odst_observe_logic.h` (inputs: map, id, once, surv, seedOn, suppressed, sentMap, allowed, finalN) and
  unit-test them (the Reach B bar did this for its chapter gate). Missing tests = finding.
- m2 No test asserts that `ParseOdstBeacon` rejects `0`, `7`, `10`, `-1`, `1x` and that the launcher drops `ODST_BEACON` when
  `odst_beacon_checks` is off or before Configure (`OdstBeaconChecks()` false is tested, the handler path is not).
- m3 `compat.h:8` comment lists 1.2.18 between 1.2.15 and 1.2.16: put it last (cosmetic, the history reads as a chain).
- m4 Late attach (`odst_observe.cpp:829`): `locked` omits `ag.mode == 1` (the DeathLink line has it); add it for symmetry (a
  non-campaign mode on an ODST map row is not expected, so no live failure).
- m5 `game_progress.cpp` early-completion map `id = m.id ? m.id : 1` is dead-looking (ODST early completions are never stored);
  drop the branch or comment that `1` can never be in `m_early`.
- m6 D9 still arms on a completion from a let-through locked load (`OnWon` sets `afterWin` before the `m_lockedLoad` test); harmless
  (it only refuses the next queued load) but note it in the addendum, or gate `arm` with `!g_gate.Suppressed()` for clarity.
- m7 Playtest step 3/6 should record the gp init lines of the next menu load after a refused return (and after a hub return, once M1
  is in), so the "does MCC keep hub progress" U becomes V either way.

## Checked and fine
- NULL only on `src==Queue` (`Evaluate` 191); checkpoint / other paths log `lock_quit injected=0` and call the original unchanged;
  `TakeQuit` is never consumed on ODST (no injection). Quit (`opts==NULL` or mode 3) and BadOpts return before any lock and clear
  `afterWin`. Firefight: `excluded = s.ok && s.surv != 0` -> NotCampaign before the row lookup, `SendLoadCheck` and `arm` and the
  beacon all require `surv==0`; tests cover Firefight on Uplift / Kikowani / hub. Hub, c100, c200: always open (Cutscene), tested.
- Completion: first `level_advance` per Load (counter reset only on `kind=load`, so a revert cannot re-arm), pool row only (hub's
  0x4ED entry and c100's 0x529 map to no location), `w.send` excludes a locked load, and `g_sentMap == map` means MISSION_COMPLETE
  only after MISSION_LOAD for that map was actually sent (late attach and a pre-connect load send nothing). Revert / quit never
  call 0x10b560 (V, 12-04).
- Beacon: hub only, unlocked hub load, `surv==0`, `Allowed(flashback)` (stricter than the apworld `_gate` for a final flashback:
  completion of every other pool mission vs their Access items; never out of logic), launcher re-checks `Wants(Odst)` and
  `odst_beacon_checks`. Duplicate beacon sends on a second entry are idempotent on the server.
- Launcher: `kGames` order CE, H2, H3, Odst, Reach; `Wants(Odst)` false until Configure; `EnabledCount` includes ODST; per_game
  CE+ODST never sends GOAL after CE alone, one_final both ways, four-game per_game, release of ODST ids only: tested.
  `OdstDllMessages` only after Configure, `ODST_OFF:` for non-ODST seeds; pipe_client parses all three lines into
  `MissionAccess` (mutex). All shared state touched by the new code is atomics or under `m_mutex` / `m_progressMutex`.
- Version gate: `ODST_CLIENT_VERSION` raised only under `on["ODST"]`; tests prove non-ODST seeds (default, H3, H2+DL) stay below
  1.2.18. Generated `odst_map.h` matches the apworld ids (gate `shared-odstmap`, `test_gen_odst_map.py`).

## #41 (e) recommendation
Exempt the hub from D9 (`Traits::d9OpenMap = 5000`, one condition in `Evaluate`, tests flipped): the flashback -> hub return
loads, D9 stays for Data Hive -> Coastal Highway -> Epilogue. It removes no lock (every exit from the hub is a lock-checked queued
load) and it restores the hub progression that beacon checks and the hub-final goal depend on. Needs the user's OK as an
amendment to D9.

## QA-fix addendum (2026-12-09, Sonnet executor; code commit 9e25269, playtest prep in the next commit)
- **M1 / #41 e (user: "Yes, skip it", 2026-12-09):** `gen3::Traits::d9OpenMap` (default -1; only the ODST row sets 5000); `Evaluate` skips the D9 refusal when `in.map == d9OpenMap`.
  Tests: hub return `Allow`, then hub -> locked flashback still `Null`; Data Hive -> Coastal and Coastal -> Epilogue still `AfterWin`; H3 / Reach rows `-1`.
  ADR-007 ODST B addendum 3 and QUESTIONS #41 (e) updated to "built".
- **M2:** `MissionAccess::AllPoolCompleted(Traits)` (false until the launcher reported On; every pool row completed); the hub exit sends the goal only then,
  else `[odst] hub exit before every ODST mission is complete: no goal`. Tests: 7 of 8 false, 8 true, off / unreported false.
- **m1** fixed: `ArmAfterWin`, `DecideHubGoal`, `BeaconSendDue` in `odst_observe_logic.h`, 20 new checks in `test_odst_observe.cpp` (`test_odst_base_hooks.py` source pins updated).
- **m2** partly: `ParseOdstBeacon` rejects `10`, `1x`, `7` now tested (`0`, `-1` already were); the handler's `Wants(Odst) && OdstBeaconChecks()` was already covered by `test_game_progress`, the bridge handler itself is a one-line use of those two tested pieces and has no unit harness, so no handler test.
- **m3, m4, m5** fixed (compat.h order; late attach tests `mode == 1`; dead `? : 1` branch removed, `id = m.id`).
- **m6** not changed: D9 still arms on a completion from a let-through locked load; it only refuses the next queued load and the locked load already quits to the menu. Noted in the ADR addendum.
- **m7** done in the playtest sheet (role D lists the gp / init lines to record after a refused return and after a hub return).
