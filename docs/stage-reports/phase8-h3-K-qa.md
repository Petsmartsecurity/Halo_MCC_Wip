# 8.H3.K QA (T2, Opus) - commit ab060dc (diff vs a8662cd), 2026-12-07

Scope: `git diff a8662cd ab060dc` (51 files): DLL `h3_observe.cpp`, `hooks/gen3_kill_logic.h`, shared `h3_hostile.h` / `gen3_rows.h` / `ai_event_format.h`;
launcher `pipe_protocol`, `kill_tracker`, `kill_tables.h`, `Data/h3_kill_map.h`, `game_progress`, `ap_bridge`, `compat.h`; apworld `kill_ids`, `locations`,
`generate_early`, `halo3_kill_data.py`, tests, `h3_golden.json`; generators `tools/h3/*`, `tools/shared/gen_launcher_kills.py`. ADR-010, ADR-009, stage report,
`docs/research/h3-kill-path.md`, `kills-all-games.md`, 8.KILL.0 QA minors. Read-only (no code edited, MCC install untouched, no AP Connect).

## Verdict: GO-with-fixes (1 must-fix, a config/doc change outside the diff; the code itself has no blocker)

## Independent checks run
1. `tools/run-gates.ps1 -Fast`: all PASS at ab060dc (unit-tests, fingerprint, hook-symbols, hook-callers, offsets, 3 command gates, effect-natives,
   h1-catalog, h3-catalog, generated 17 files, apworld-tests OK skipped=1).
2. `tools/build-native-tests.ps1` (fresh build 22:15): all OK; `test_gen3_kill` 57/0, `test_kill_tracker` 184/0, `test_game_progress` 385/0,
   `test_pipe_protocol` 290/0, `test_compat` 17/0, `test_h3_observe` 53/0.
3. Mission numbering 1..11 agrees in all three places: `shared/h3_map.h` (n 1..11, map ids 3005..3130), `Data/h3_kill_map.h` (005_intro 1 .. 130_epilogue 11),
   `halo3_kill_data.py` (Sierra 117 2 .. Halo 10); the 9 `kH3Hostile` rows use the same map ids (3010..3120), Arrival / Epilogue have none.
   Launcher bases (263/209/155/...) equal `H3_KILL_BASIS`.
4. Hostility data re-derived from `data/halo3/actors.json`: every hostile-class squad is on `prophet` / `covenant` (030 only) / `flood` / `guilty` (120);
   masks 0x1D0 / 0x1D8 (030) / 0xD0 (070, 100: guilty allied) follow `HOSTILE - startup allies` (+ the ELITE_UNCERTAIN drop); teams 0..2 never set.
5. `h3_golden.json`: exactly the 6 cases with `h3_enabled` and `kill_milestone_interval > 0` exist (`ce_h3/skulls_kills/*`) and only those were
   recaptured (locs hash identical across the 6, items differ by seed: the new kill locations add filler). The `datapackage` section was not recaptured,
   which is correct: `test_h3_regression` only requires the package to grow.

## DLL review (h3_observe.cpp + gen3_kill_logic.h)
- Original called exactly once on every path: `DetourDied` (one call, reads before it), `DetourDelete` (died!=0 early return, non-worker-and-not-due
  early return, else one call). No early return before the original in either detour.
- Every read is under SEH: `ReadActor` (index capped by `kDataIndexCap`, salt compared, null header/data), `TlsBlock`, `ReadScenario`,
  `pr::SafeObjectFlags`. The actor and unit flags are read before the original frees them; `CountActor` after it uses only the copied `ActorInfo`
  and globals. No store into game memory was added.
- ai_kill excluded: only `DeathKind::Kill` (return address == verified unit_die call +0x358) reaches `CountActor`; unverified anchors (0) send nothing.
  ERASE only when `ret == g_eraseRet` (verified worker call +0x47) and `g_eraseRet != 0`.
- Hostility fail-safe: `Decide` returns Count only at the end; salt, team range 0..15, team mask, character list and (KILL) ekf 0x20 / 0xFF all reject.
  Team read as i16 so -32768..-1 and >= 16 are `TeamUnknown`.
- Gating: `SeedOn()`, not suppressed (locked load), `g_sentMap == CurrentMap()` (the launcher saw this map's MISSION_LOAD). A failed send is not counted.
- Threading: all shared state is atomics; sends go through the existing `g_obs.SendRaw` used by MISSION_LOAD / COMPLETE from the same detours.
- Line format: `FormatLine` text == `kAiEventFormatGame` (tested), parsed by `ParseAiEvent` (round trip tested); `fl` = team & 0xFF in 0..0xFF, `sq` <= 65535.

## Launcher review
- CE lines without `game=` parse as game 1 (old test strings unchanged, new tests added); `game=` 0/4/7/dup/non-number rejected.
- `KillGameOfCode`: H2 / H3 code lists, else CE `ByCode`; ODST/Reach/unknown 0 (no table). Codes of the three games cannot collide. The kill tracker
  drops an event whose game differs from the loaded mission's; dedupe per actor handle per run (`m_seen`), `m_emitted` once per milestone id; only
  slot locations are sent (`SendKillChecks`). MISSION_LOAD is only sent on a real Load (not revert/restart), so a revert keeps the count and replayed
  handles are not re-counted.
- `GameOfLocation` now names ODST/Reach; `Wants/Enabled` return false for them; they are not in `kGames`, so goal / release loops are unchanged.
- Version 1.2.14 sent; apworld requires it only when `h3_enabled` and `kill_milestone_interval > 0` (`generate_early.py:54`, tested both ways).

## Apworld review
- `KILL_GAMES["H3"] = (3, 11)`; 2,948 H3 ids, max 1,031,100,354 < 2^31; CE 5,035 ids hash unchanged (both goldens + `test_ce_ids_are_byte_identical_with_h3_on`).
- H3 species table empty and swarm basis 0: no species / infection locations even with both options on (tested). H3 locations need `h3_enabled`, which
  needs `HALOAP_EXPERIMENTAL=1` (or a slot passthrough).
- Basis: Normal = Heroic = `scan_basis(normal_hostile)`; Legendary via `basis_for` with no measured run (see m1 for the doc wording).

## 8.KILL.0 QA minors the brief required
- m3 `ap_bridge` digit from the mission code: FIXED (`ap_bridge.cpp:479`, `GameProgress::KillGameOfCode`, native `TestKillGameOfCode` + log replay).
- `PROGRESSION_SAFE_CAP` per game: FIXED (`locations.py:128` `.get(level, count)`; tested by `test_progression_cap_without_a_ce_entry` and the synthetic game).
- m2 ODST/Reach in `GameOfLocation`: FIXED (`game_progress.cpp:99-100`, tested incl. kill-id ranges).
- m4 second-kill-game apworld test: FIXED (`test_h3_kills.py` `TestSyntheticSecondGame`, plus real CE+H3 `TestCeAndH3Kills`).
- Also done: m1 (ADR-009 s3 numbers), m5 (`test_non_ce_formula_values`), m7 (`GameSpec.basis_comment`), m10 (comment). m6 deferred (H3 has no species).

## Must fix
- **M1** `playtest/multiworld-all-games/Halo.yaml:15-17,51-57` - the friends' multiworld slot (CE + H3, `kill_milestone_interval: 10`,
  `progression_percent: 50`, `kill_difficulty: legendary`) still says "Kill checks exist only for CE today; the kill_* options below change nothing in
  the other games". After this commit, regenerating it creates ~H3 kill milestones in all 9 H3 missions, half of them able to hold progression, on a
  DLL hostility rule that is H (not playtested; the ADR's own failure mode is "nothing counts"), and requires launcher 1.2.14. A host following the file
  would put other players' items behind checks that may never fire. Fix: update the comment and the description; for this slot either keep H3 kills
  out until the H3 kill playtest passes (no per-game option exists, so e.g. note it and accept, or set progression for H3 kills to excluded, see m2),
  and mention the 1.2.14 launcher requirement.

## Minor
- m1 ADR-010 s2 / stage report "Legendary = max(Normal basis, scan_basis(legendary est))": `kill_ids.basis_for` first scales the Normal basis down by
  legendary/normal map count when Legendary has fewer enemies (e.g. Sierra 117: 262, not 263; 6 of 9 missions). Code is the CE rule and the test
  (`test_h3_kills.py:93`) matches the code; fix the wording.
- m2 Design follow-up: until the first H3 kill playtest, consider marking all H3 kill milestones EXCLUDED (`locations.py:128`, game != CE) so an
  experimental seed can never lock progression behind an unverified rule; lift it with the playtest.
- m3 `h3_observe.cpp:382` a failed `SendRaw` returns `Why::Unreadable`, so the log says `kc=unreadable` for a pipe failure; add a `NotSent` reason
  (only affects the playtest diagnosis).
- m4 `telemetry_log.cpp:131-133` for a gen3 event `flags` is the actor team, but telemetry writes `"swarm": flags & 1` (team 7 prophet -> swarm true)
  and does not record `game`; any later H3 basis measurement from telemetry would misread it. Record `game` and `team`, skip `swarm` for game != 1.
- m5 `tests/test_h3_kills.py:210-212` `test_no_store_through_game_pointers_was_added` is vacuous: the loop variable `needle` is unused and only
  `gen3_kill_logic.h` is checked for `const_cast`; it never looks at `h3_observe.cpp`.
- m6 ADR-009 Consequences: "a game that adds kills adds its own entries" to `PROGRESSION_SAFE_CAP` is now stale (H3 uses the `.get` fallback).
- m7 `test_game_progress.cpp` `TestSyntheticLogReplay` feeds `MISSION_LOAD: levels\solo\...` while the DLL sends `MISSION_LOAD: path='levels\solo\...' diff=N`
  (`gen3_lock_logic.h:54`); the parser takes both, but the "what the DLL sends" replay should use the real shape.
- m8 Slot passthrough (Universal Tracker regeneration, `generate_early.py:37`): an H3 seed generated before 8.H3.K with kills on now regenerates with H3 kill
  locations the real seed lacks. Experimental seeds only; mention in the release notes.
- m9 `player_reads_logic.h:135` `SafeObjectFlags` (pre-existing, now on the kill path) checks neither the object salt nor an index cap; SEH prevents a crash
  and the unit is alive at `actor_died`, so the worst case is a wrong `ekf` on a stale handle. Low.

## Stage report claims
True: 9 hostile missions, 2,948 ids / max 1,031,100,354, CE unchanged, 6 golden cases only, version gate, game-keyed tracker, erase-worker anchor
(0x560aa8 +0x47 matches h3-kill-path.md), no new hook, 57 gen3 checks. Wording slip m1 (Legendary rule).


## Addendum (fixes) - commit 27d2c15 (8.H3.K QA fixes), 2026-12-07
- M1 -> fixed: `playtest/multiworld-all-games/Halo.yaml` comments now say H3 kill milestones exist when H3 is on, are filler-only until the H3 kill playtest, and need launcher 1.2.14 (option values unchanged; regenerated locally with `HALOAP_EXPERIMENTAL=1`: generates, nothing committed).
- m2 -> fixed (this is what makes M1 safe): `kill_ids.KILL_PROGRESSION_OK = {"CE"}`; `locations.py` marks every milestone of a game outside it EXCLUDED. Lift by adding "H3" after the playtest. Tests: all H3 milestones excluded, CE progress types identical with H3 on, the old cap test runs with H3 lifted. CE ids/goldens unchanged; `h3_golden.json`: only the 6 `ce_h3/skulls_kills` cases recaptured (same locations, different fill because the H3 kill locations are now excluded); the data package and all other cases are the old capture.
- m1 -> fixed: Legendary basis wording in ADR-010 s2 and the stage report follows `kill_ids.basis_for`.
- m3 -> fixed: `Why::NotSent` (`kc=not_sent`) for a failed `SendRaw` (`gen3_kill_logic.h`, `h3_observe.cpp`; native check in `test_gen3_kill.cpp`).
- m4 -> fixed: `telemetry_log.cpp` records `game` and `team` instead of `swarm` for game != 1 (CE line unchanged; `test_pipe_protocol.cpp` TestTelemetry).
- m5 -> fixed: `test_no_store_through_game_pointers_was_added` checks both `h3_observe.cpp` and `gen3_kill_logic.h` (const_cast and stores through a dereferenced cast).
- m6 -> fixed: ADR-009 Consequences line on `PROGRESSION_SAFE_CAP`.
- m7 -> fixed: `TestSyntheticLogReplay` uses `MISSION_LOAD: path='levels\solo\...' diff=N` for the H3 missions.
- m8 -> fixed: release note in `phase8-h3-K.md` (1.2.14): pre-8.H3.K H3+kills experimental seeds regenerate differently.
- m9 -> accepted (pre-existing, SEH-guarded, worst case a wrong `ekf` on a stale handle).
