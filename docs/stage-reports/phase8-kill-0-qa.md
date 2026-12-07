# 8.KILL.0 QA (T2, Opus) - commit 9b0654f, 2026-12-07

Scope: `git show 9b0654f` (apworld `kill_ids.py`, `locations.py`, launcher `kill_tracker.{h,cpp}`, `ap_bridge.cpp`, shared/h1 generator, tests),
ADR-009, spec `docs/research/kills-all-games.md` s2-s3, stage report `phase8-kill-0.md`. Read-only; gates not re-run (orchestrator's job).

## Verdict: GO (no blocker, no major; minors below are doc/test follow-ups, none changes CE output)

## Independent checks run (scratch trees via `git archive` of 9b0654f~1 and 9b0654f; ap-venv python)
1. **Goldens are genuine pre-refactor values.** The committed `tests/test_kill_ids_golden.py` copied unchanged onto the PARENT tree
   (`kill_ids.py` + `halo_ce_kill_data.py` of 9b0654f~1): 3/3 pass (5,035 ids, sha256 `3339...a58a`, spot ids, formula sums). Also passes on HEAD.
   The native `TestIdFormula` sums are the same constants, so they are pre-refactor values too.
2. **Data package identical.** `get_location_name_to_id()` parent vs HEAD: same 5,035 kill entries AND the whole map identical
   including insertion order (sha of the item list equal).
3. **Seed creation identical for every option combo.** Fake-world sweep of `create_locations` on both trees: 5,184 combos
   (CE on/off x other games on/off x interval {0,1,3,7,25,100} x max% {10,33,80} x progression% {10,25,50} x difficulty
   {normal,legendary,heroic} x infection {0,1,5,100} x species {0,1}); 2,540,688 locations; the (region, name, id, progress_type)
   log in creation order hashes identically. Moving the `kill_*` option reads out of the `if gameSettings["CE"]` block has no side effect.
4. **`Data/kill_map.h` byte-identical** (parent vs HEAD `cmp`), and both generators `--check` OK, also under `python -I` as the gate runs it.
5. Focused tests on the HEAD tree: `test_kill_ids_agree`, `test_gen_launcher_kills`, `test_kill_ids_golden`: 24/24 OK.

## Launcher review (point 3)
- Call sites: ctor + MISSION_COMPLETE reset + MISSION_LOAD all pass `kGameCe`; no other `KillTracker`/`MilestoneId`/`InfectionId`
  users (DLL does not include `kill_tracker.h`). Only CE tables are registered, so no (game, code) can mis-route; ODST/Reach codes
  (c100/h100/sc1xx/l*, m05..m70*) never collide with CE's a10..d40 and fall to "no table" exactly as before.
- De-dup (`m_emitted`), species set, `ResetHistory`, `SetConfig` replay order (milestones then infection, per code in map order),
  erase/scripted-kill (0x20) and infection paths: logic unchanged; with one game the replay loop is the old loop.
- Peaks keyed (game, mission_no); `TestGameKeyed` proves CE m1 and H3 x1 (both mission_no 1) keep separate peaks.
- Persistence/restart: peaks were and are in-memory; PendingChecks stores ids, which are unchanged.
- `kGameCe` int64 -> int: only use is inside `MilestoneId/InfectionId`, which cast `game` to int64 before multiplying; map key is int. Safe.

## ID ranges (point 5)
All kill ids are >= 1,010,000,000: disjoint from missions/chapters/skulls (100000..699999), effects/items (80000+game*1000, 9xxxx).
Per game, blocks n (species, <= 15), 100+n, 200+n (<= 215) x 1e4 stay below the 1e7 game stride. True maxima: H2 infection
1,022,159,999, Reach infection 1,062,129,999: < 2^31 (2,147,483,647).

## Minor (one line each)
- m1 ADR-009 s3 / spec s2: "worst cases 1_021_159_999 (H2) and 1_061_129_999 (Reach)" are the milestone maxima; the infection block is higher (1_022_159_999 / 1_062_129_999). Still < 2^31; fix the numbers.
- m2 ADR-009 Consequences: "GameOfLocation already routes by the digit" is only true for CE/H2/H3; `game_progress.cpp:94-99` returns nullopt for digits 5/6 (no ODST/Reach `Game` enum), so per-game release of ODST/Reach kill ids needs a `Game` entry first - say so in the ADR (pre-existing gap, not this commit's).
- m3 `ap_bridge.cpp:478` still hard-codes `kGameCe` with the IsH2/IsH3 -> "" guard; when 8.H3.K registers an H3 table, H3 kills would be silently untracked unless this line derives the game from the code (e.g. `GameProgress::ByCode(m_mission)->game` -> digit). Fail-safe, not a mis-route; note it in 8.H3.K's brief (ADR lists it).
- m4 Apworld has no positive game-dimension test: only `test_game_digits_agree`'s ValueError cases. Add a test that monkeypatches a synthetic second `KILL_GAMES`/`KILL_DATA` row and checks ids carry its digit and creation honours its enabled flag (would also expose the `PROGRESSION_SAFE_CAP[level]` KeyError a new game hits).
- m5 Spec "done when" asks `test_kill_ids_agree` "extended to all games"; it checks digits only. A python check of the non-CE formula values (as native `TestGameKeyed` does: 1021159999, 1061129999, 1032119999, 1052110001) closes it.
- m6 Species ids from `KILL_DATA` are not checked to sit in their game's digit/mission block (`_check` covers milestone/infection only); add an assert when a second game lands.
- m7 `tools/shared/gen_launcher_kills.py:62` renders the CE path "tools/h1/kill_basis.py" into every game's header comment; make it a `GameSpec` field when the second game is added.
- m8 `tests/test_gen_launcher_kills.py` synthetic species id 1030120001 sits in block 12 although the mission is no 2 (ADR block would be 1030020001); cosmetic, test data only.
- m9 Stage report: "15/15 PASS ... 4 command gates" - run-gates has 3 command gates (effect, h2-effect, deathlink), which is what makes 15; and the h1 wrapper is 28 lines, not 25.
- m10 `ap_bridge.cpp:476` comment "a Halo 2 mission has no kill table" is now redundant with the game-keyed lookup; refresh when m3 is done.

## Stage report claims
True: goldens pin pre-refactor values (re-run on parent); KILL_DATA/KILL_GAMES loops; creation order unchanged (verified all combos);
`halo_ce_kill_data.py` untouched; kill_map.h byte-identical; generator promotion + REGISTRY row; native `TestGameKeyed` is a real
two-game test. Wording slips only (m9). "Goldens written before the refactor" is a chronology claim I cannot see in one commit, but
its substance (they hold against the parent code) is verified.
