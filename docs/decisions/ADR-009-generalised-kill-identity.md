# ADR-009: Generalised kill identity (one formula for every game)

Status: accepted (2026-12-07, step 8.KILL.0). Extends ADR-001 (+ Amendments A, B), which stays the CE rationale. Plan: `docs/research/kills-all-games.md`.

## Context
Kill checks exist for Halo CE only. Kill checks for H2, H3, ODST and Reach (not H4) are planned as data rows (8.H3.K, 8.H2.K, 8.ODST.K, 8.REACH.K). ADR-001 already fixed the id formula with a game digit (CE = 1) but
the apworld (`kill_ids.py`, `locations.py`) and the launcher (`kill_tracker.{h,cpp}`, `tools/h1/gen_launcher_kills.py`) hard-code CE.

## Decision
1. **Id formula, unchanged for CE:** milestone `1_000_000_000 + game*10^7 + (100 + mission_no)*10^4 + k`, infection form `... + (200 + mission_no)*10^4 + k`, `k = 1..9999`; species / squad blocks use the `mission_no` block (ADR-001 s3).
2. **Game digits:** CE 1, H2 2, H3 3, H4 4 (reserved, never allocated), ODST 5, Reach 6. These are also the digits `GameProgress::GameOfLocation` reads.
3. **Mission range per game** (`mission_no` is the campaign position, 1-based): CE 1-10, H2 1-15, H3 1-11, ODST 1-11, Reach 1-12. Worst cases: milestones `1_021_159_999` (H2) and `1_061_129_999` (Reach), infection forms `1_022_159_999` and `1_062_129_999`: every id is below 2^31 (8.KILL.0 QA m1).
   A range is registered when the game gets kill data; an id for a game or mission outside its registered range raises (`kill_ids._check`).
4. **One set of options** for every enabled game: the six `kill_*` options (`kill_milestone_interval`, `kill_milestone_max_percent`, `kill_milestone_progression_percent`, `kill_difficulty`, `kill_infection_interval`, `kill_species_checks`). No per-game duplicates;
   a game's own basis (counts, measured runs) differs, the options do not. A game with no data for an option (e.g. no species list) simply creates nothing for it.
5. **Where the game lives:** apworld `kill_ids.KILL_GAMES` (code -> digit, max mission) + `locations.KILL_DATA` (code -> that game's tables); the data package lists every game's kill ids, seed creation loops over the enabled games.
   Launcher: `KillTracker` takes `GameKillTables` (game digit -> mission code -> table); `MilestoneId/InfectionId(game, mission_no, count)`; peaks are keyed by (game, mission_no). One generator, `tools/shared/gen_launcher_kills.py`, builds a game's table file from a `GameSpec` + catalog; per-game wrappers stay thin.
6. **Data package is append-only** (ADR-001 Amendment A) per game; a game's ids never change once released. CE output is byte-identical to before this ADR (golden tests `tests/test_kill_ids_golden.py`, `test_killsanity.test_ce_kill_golden`, native `TestIdFormula`).

## Consequences
- A new game's kill checks need: its catalog + generated data module, a `KILL_GAMES` and `KILL_DATA` row, a launcher table file and its `GameKillTables` entry in `APBridge`, the mission-load call with the game digit. Not part of this ADR: the KILL/ERASE pipe line shape with a `game` field (8.H3.K), DLL hooks, hostility rules.
- `PROGRESSION_SAFE_CAP` is a CE-only table keyed by mission name; a game without a row is capped by its own basis (`PROGRESSION_SAFE_CAP.get(level, count)`, ADR-010), and a game not in `KILL_PROGRESSION_OK` has all its milestones EXCLUDED until its first kill playtest passes (8.H3.K QA M1/m2).
- `GameProgress::GameOfLocation` routes by the digit: CE / H2 / H3 since 8.KILL.0, ODST (5) and Reach (6) since 8.H3.K (`Game::Odst/Reach`, not in `kGames`: no mission rows or goal logic), so friends' pending-check files need no change.
- 8.H3.K (ADR-010) added the optional `game=` key to the KILL/ERASE line, the `dllHostile` table flag and the per-game game-from-mission-code derivation in `APBridge`.
