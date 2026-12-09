# 8.REACH.K QA (T2, Opus) - Reach milestone kill checks, commit 2eec724 (diff vs 857e128), 2026-12-09

## Verdict: GO-with-fixes (0 Blocker, 1 Major, 7 minor). Nothing must change in code before the playtest. The Major is about the data and docs, not the DLL.
Every Reach milestone is EXCLUDED (filler only), so no finding can strand another player's item. The DLL changes are read-only, fail-safe and follow the H3 twin exactly.

## Independent checks run
- `tools/run-gates.ps1 -Fast`: all PASS (hook-symbols 116 signatures, hook-callers 0 FAIL, reach-catalog, generated 24, apworld-tests OK skipped=1).
- **Hostility claim (V) re-derived from the raw 12-05/12-06 telemetry** (`dist/HaloAP-release/haloap_telemetry_2026120[56]-*.jsonl`, 471 died, 418 erase): every `sq=`
  was mapped against `data/reach/actors.json`. The squad NAMES confirm the index: hostile deaths land on `sq_cov_*` / `barn_grunts*` / `meadow_skirms*`; the
  non-hostile deaths are `sq_unsc_pmp_militia*` (friendly), `*_moa*` (wildlife, class other) and `sq_hill_falcon_0x` (Tip of the Spear Falcon crash, friendly);
  worker erases of non-hostile squads are `spartan_carter/kat/jorge/emile`, `*_witnesses_*` and `intro_falcon_*` (cutscene cleanup). A wrong or shifted index would not
  produce name-consistent sides. This also rules out the weak "93% of m30 squads are hostile anyway" reading. **The V label is justified.** The upper 16 bits of
  `sq` are 0 in every line (index only, no salt). The scenario squad block is static, so the index is stable per map.
- Non-worker erase paths: 0x692535 = `sq_cov_clf_airtraffic0` (97), `*_ds` / `*_fork*` / `*_banshees` / `*_seraphs` (dropships and crew-less vehicles); 0x6a563a = Phantoms.
  Not counting them is right.
- Exit code of `tools/run-ap-tests.ps1`: the same pattern (`'' | & python ... 2>&1 | Select-String ...; exit $LASTEXITCODE`) was replayed with a stub that reads stdin and
  exits 3 / 0. It returned 3 / 0 and did not hang (stdin gets EOF). The semantics are unchanged.
- The 857e128 addendum claims (M1 `REACH_SKULL_RUNS_OK=False` -> all run locations EXCLUDED, m1 `FilterRunIndices`, m2 junk-config = 0 + warning, m7 single
  `Force()` read) all match the code.

## DLL review (`reach_observe.cpp`, `gen3_kill_logic.h`)
- Original once per path: `DetourDied` makes one `Orig` call, and all reads (`ReadActor`, `ReadGlobals`, `UnitKillFlags`) run before it. `DetourDelete` makes three calls on three exclusive paths
  (died!=0, not-worker-and-not-due, main). Argument registers are forwarded untouched. No new hook (12 of 16) and 21 of 24 patterns. The erase worker is an anchor only (the R10 lesson);
  `VerifiedRet(+0x47 -> actor_delete)` failing means `g_eraseRet=0`, which means no ERASE is sent.
- Every new read is under SEH: `ReadActor` (index cap, salt) memcpy of +0x08..+0x4F inside the 0xD00 record, and `pr::SafeObjectFlags`. Nothing is stored to game memory.
- ai_kill is excluded: only `DeathKind::Kill` (verified unit_die return) reaches `CountActor`.
- Squad rule fail-safe: -1 -> `squadunk`, not in list -> `squad`, bad salt / unreadable -> `unreadable`, ekf 0x20/0xFF -> `script`/`flags`, send failure -> `not_sent`.
- Gating: `SeedOn()`, not suppressed, and `g_sentMap == CurrentMap()`. Lone Wolf (5080) has no row, so `norow` even if its MISSION_LOAD was sent. Firefight / MP never send
  MISSION_LOAD (camp gate).
- `ev=actorlo`: at most 80 lines per load (`g_loSent` reset on Load and on attach), about 250 chars (< kMsgMax 400), only after a counted-path death or worker erase. Bounded,
  with no perf or crash risk.
- `AnchorsMissing` now includes `g_eraseRet`. If the pattern ever misses, the observer only retries passes 1/2 and prints the Report line. Harmless.

## Apworld / launcher / data
- Basis per #27: `normal_hostile` == `hostile_by_difficulty.normal.designer_actors` (crew-less excluded) on all nine missions. Templated cells are never added
  (`templated_duplicates_designer` True everywhere), so there is no double counting. The hostile-squad list uses the same `class` + non-crew-less rule (tested both ways).
- Ids: 2,222 Reach ids in 1_060_000_000..1_069_999_999, max formula 1,061,129,999 < 2^31. The CE and H3 digests are unchanged and `test_ce_and_h3_ids_are_byte_identical_with_reach_on`
  passes. `KILL_PROGRESSION_OK == {"CE"}` (tested). Every Reach milestone is EXCLUDED (tested, and the lifted case is tested too).
- 1.2.17 gate: inside the `reach_enabled` branch and only with `kill_milestone_interval > 0` (default 0). Tested: kills off / Reach off / H3-only stay lower.
- Mission numbering is the same in the catalog `mission_no` (2..10), `REACH_MISSIONS[n]`, the launcher `CAMPAIGN` index+1 and the DLL map ids 5010..5070. The generators raise on drift
  and the tests cross-check. `KillGameOfCode` returns 6 for all 12 codes. The tracker drops foreign-game lines and dedupes per handle.

## Major
- **M1 The existing telemetry already shows the 70% scan basis is too high for Nightfall. The stage report and #37 frame ">= ~59% of the scan" as something still to
  confirm, but the data to judge it was on disk.** I replayed the DLL rule (hostile-squad list + `kind=kill` + worker erases + per-handle dedupe) over the two
  complete Nightfall runs from a fresh load:
  - 12-05 Normal: 122 kills + 34 erases = **156 = 37% of scan 420 / 53% of basis 294**;
  - 12-06 Legendary: 139 + 42 = **181 = 43% of scan / 62% of the Legendary basis 293**.

  (Winter Contingency Heroic, 12-06: 152 + 4 = 156 = 74% of scan, so it is fine.) With `kill_milestone_max_percent` 80 (the default) the Nightfall Normal cap is
  k = 235, so the top ~3 milestones at interval 25 (or ~8 at interval 10) are unreachable for a normal player. Nightfall is a stealth-heavy mission, and the observe
  log may have dropped lines, so this is H, but it is direct evidence against kills-all-games.md s3's 59% rule for Reach. The impact today is nil for progression (all EXCLUDED).
  It is visible to the player as never-collectable checks, and it **must be resolved before "REACH" goes into `KILL_PROGRESSION_OK`**.
  Fix (docs, no code needed now):
  - record these numbers in `phase8-reach-K.md` "Playtest must confirm", ADR-010 Amendment 1 s7 and #37;
  - make the playtest's pass bar per mission (measured basis replaces the scan for any mission under 59%);
  - optionally ship a measured Nightfall basis (~156 Normal) via `REACH_KILL_BASIS` now that one complete run exists.

## Minor
- m1 `reach_observe.cpp:9-12,15-16`: `gen3_kill_logic.h`, `player_reads_logic.h` and `shared/reach_hostile.h` are each included twice (harmless with `#pragma once`; remove).
- m2 `gen3_kill_logic.h:104` + `telemetry_log.cpp:134`: a Reach KILL line sends `fl=0x00`, so launcher telemetry records `"team":0` for every Reach kill, which looks like a real
  team 0. Send 0xFF for an unknown team, or skip `team` for game 6, so a later basis measurement is not misread.
- m3 `tests/test_reach_kills.py:434-437` / `test_gen3_kill.cpp` TestReachRows: the telemetry check is 7 hand-picked hostile indices. Add the converse (the friendly
  indices 98/115 `sq_unsc_pmp_militia*` and 126 `sq_amb_pmp_moas0` are NOT in the m30 list) so a class-rule regression that turns friendlies hostile is caught.
- m4 Stage report "Hostility decision" cites "193 deaths, 251 erases ... m30 168/4/1". The 12-05 + 12-06 files hold 471 died / 418 erase (m30 290 hostile / 5 friendly / 2 other).
  Name the session or use the full figures.
- m5 Worker erases of hostile squads are a sizeable share of the count (Nightfall 34-42 of 156-181, about 22%). These are script cleanups of enemies the player
  never fought. The ADR calls it "over-count only eases", which is true, but it also hides how low the real kill share is (M1). Report kills and erases separately in the playtest sheet.
- m6 `test_game_progress.cpp` TestReachLogReplay comment says a Lone Wolf line "emits nothing". The test only checks `Count()==0` after the load and feeds no line there.
  Either feed one, or reword. The real protection is that no m70_bonus location exists.
- m7 `docs/stage-reports/phase8-reach-K.md` Risks: add that 0x692535 also carries a few hostile infantry erases (m45 `sq_cov_bch_rocks_grunts0/jackals0`, 8 events).
  They are not counted, so this is under-count only.

## Stage report claims
True: nine pool missions / Lone Wolf none, the basis rule, ids and goldens, the version gate, anchor 0x6aa324 +0x47 (hook-symbols / hook-callers PASS), 12 of 16 hooks, the original once,
SEH, no stores, `game_won` untouched, the bounded `ev=actorlo`. Not borne out: the ">= ~59%" expectation for Nightfall (M1).

## Addendum (fixes), 2026-12-09
- **M1 fixed (data + docs).** Nightfall replay numbers recorded in `phase8-reach-K.md`, ADR-010 Amendment 1 (s2, s4, s7) and QUESTIONS #37. `data/reach/kill_basis.json` (+ `tools/reach/kill_basis.py`) feeds both generators through the same mechanism as CE's measured basis (`REACH_KILL_BASIS` / `REACH_KILL_BASIS_LEGENDARY` -> `basis_for`; the launcher table; gate `generated`): Nightfall Normal 156, Legendary 181. New QUESTIONS #39: the other eight missions (no measured run) are scaled by the Nightfall ratio (Normal 156/420, Legendary 181/419; provisional, default applied): Normal basis 78 / 78 / 99 / 68 / 99 / 72 / 167 / 90 (m10..m70), Legendary 91 / 91 / 116 / 85 / 116 / 84 / 195 / 105. Ids unchanged (the data-package max-k still comes from the scan). Playtest bar per mission in the stage report. Tests updated (basis, ratio, never above the old scan basis).
- m1 fixed (duplicate includes removed). m2 fixed: a Reach line sends `fl=0xff` (unknown team) and launcher telemetry writes `"team":-1` for it, never a fake team 0 (native tests updated). m3 fixed: `TestReachRows` asserts squads 98 / 115 / 126 are not in the m30 list. m4 fixed (stage report cites both sessions' totals). m5 accepted with reason: kills (`ev=died kind=kill`) and erases (`ev=erase`) are already separate events; the stage report now requires the playtest to report them separately. m6 fixed: the Lone Wolf test feeds a stray line and checks nothing is emitted. m7 documented (stage report Risks, ADR s4): the 0x692535 hostile infantry erases are not counted (under-count only), accepted.
