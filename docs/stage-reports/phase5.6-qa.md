# Phase 5.6 QA: count kills by hostile actor variant

Scope: project `e771559` and fork `mcc-ap` `702b51e` only. I made no code edits. Telemetry figures come from my own
scripts over `data/h1/telemetry/*.jsonl` (3 files: 1173 deaths, 75 erases, 5 missions: a10, a30, a50, b30, b40).

**Verdict: no Blockers.** The rule is implemented the same way in C++ (`kill_tracker.cpp`) and in Python
(`reachability.fold`). The generated sets match the generator. My own replay reproduces every pinned number exactly:
a10 133, a30 166, a50 305, b30 144, b40 279. Each mission was played once (one gen each), so the aggregate count is also
the single-run count. Nothing the old rule counted is lost: 0 events counted under the old rule are not counted under the
new one.

Counts: Blocker 0, Major 1, Minor 6, Nit 5.

## Evidence checked (no finding)
- **Tag-index stability.** This holds for the current build.
  - All 1248 death/erase events have `var_handle == ((idx + 0xE174) << 16) | idx` with `idx == variant`. That is the
    standard CE tag datum ID built from the map's tag-table index (see also `docs/research/h1-kill-path.md:31`: variant
    tag handle at actor +0x4C; and `docs/stage-reports/phase4-qa.md:61`).
  - All logged variants exist in `variant_teams.json` for their mission (0 unknown).
  - `variant_teams.json` keys are a subset of `variants.json` keys, which were derived independently. Only null-unit
    vehicle actvs are missing from the team list, and by design.
- **Multiple teams per variant.** Not possible: actv -> unit -> one default team. `test_kill_ids_agree` asserts that
  name -> team equals `actors.json` `actor_teams`.
- **Encounter override.** Asserted over all encounters. Only d20 enc 49 overrides, and it goes hostile -> hostile. OK.
- **Variant set includes "major" promotions.** The set is built from all actv tags, not the palette, so it includes the
  "major" variants that difficulty promotion produces. These do occur at runtime: a10 logs `grunt major plasma pistol`
  deaths and erases. A palette-based list would have missed them. Good.
- **Monitor and Flood infection forms.** `monitor`, `monitor_no_light` and both `flood_infection` / `flood_infection nopop`
  are excluded (species = path part 1). Flood combat forms and carriers count.
- **Scripted kills.** Kill flag `ekf` 0x20 drops 20 hostile scripted deaths. `ekf` 0x40 keeps 5 silent kills. `ekf` 0xFF
  is handled the same in C++ and Python.
- **Thread safety.** Unchanged. `ap_bridge.cpp` is not in the diff, and `OnEvent` still runs under `m_killMutex`. The
  species lookup still keys on the variant, now behind the hostile gate.
- **Checkpoint revert.** Dedupe by `ah` works. 116 same-handle re-deaths within a gen (b40 86, a50 20, a30 10) are
  absorbed, so reverts do not inflate counts.

## Major

### M1: the CE map tag table is now load-bearing for all milestones, but it is not fingerprinted
- **Where:** `tools/shared/build_fingerprint.py:15-17` (H2 maps only), `tools/h1/variant_index.py:20` (`variant_teams.json`
  is rewritten only if the optional 3rd argument is passed), `kill_tracker.cpp:28`.
- **Before 5.6:** a tag-index shift broke only species checks.
- **Now:** every milestone depends on `var & 0xFFFF` matching the indices taken from the installed `halo1/maps/*.map`.
  An unknown variant is silently dropped.
- **Failure scenario:**
  1. An MCC patch rebuilds `a30.map`, for example appending or reordering tags.
  2. The halo1 DLL hash may not change, so `build-fingerprint` passes.
  3. The actv indices shift, so every a30 kill is an "unknown variant".
  4. 0 milestones fire. No gate or log line says why.
  5. In a multiworld this looks like an unbeatable seed.
- **Fix options:**
  - Add the CE campaign maps (size + sha256) to `build_fingerprint.py`, like the H2 maps.
  - And/or add a gate that regenerates `variant_teams.json` from `$Mcc\halo1\maps` and diffs it.
  - Optionally, have the launcher log the first unknown variant per mission.

## Minor

### m1: the "nothing hostile is silently dropped" test can never fail
- **Where:** `tests/test_kill_by_actor.py:35-42`.
- **Problem:** the condition `t is None or t[1] not in HOSTILE or species in UNCOUNTABLE` is exactly the complement of
  `hostile_variants()`. A variant missing from `variant_teams.json` (`t is None`) passes too, and that is exactly the M1
  failure mode.
- **Failure scenario:** the telemetry contains an index the map data lacks. The test stays green.
- **Fix:** assert `t is not None` (true today: 0 unknown), or compare against `variants.json`.

### m2: reachability species status still uses the old squad gate, but its docstring says otherwise
- **Where:** `tools/h1/reachability.py:107` (`species_killed` is only filled inside `if counted and key in cat_squads`)
  versus the docstring at `:11-12`, which says species "use `counted_kills`".
- **Problem:** the launcher now grants a species for a hostile-variant kill in any squad.
- **Failure scenario:** a species seen only in migration squads, for example hunters dying after `ai_migrate` in a future
  log. `reachability.json` says `not_seen` while the launcher would grant the check. Reachability then under-reports.
- **Current data:** it makes no difference today. I re-derived every species status by the launcher rule: 0 differ.
- **Fix:** add to `species_killed` in the `cuniq` branch.

### m3: the ADR, the C++ comments and a test state a false "-1/-1 hunters" fact
- **Where:**
  - `docs/decisions/ADR-003-ce-kill-detection.md:43` ("some actors have enc/sq = -1 (a50 `hunters`)")
  - `mcc-ap/tests/test_kill_tracker.cpp:122`
  - `kill_tracker.cpp:22`, `kill_tracker.h:27`
  - `.claude/skills/halo1-expert/LESSONS.md` (5.6 entry)
- **What the data shows:**
  - All 4 a50 hunter deaths have real squads: `covenant_area5/hunters` 21/20 and `hangar_cov_first_floor/hunters_l` 7/36,
    and both are catalog squads.
  - Across all logs, the only enc/sq = -1 events are 7 human `marine_armored` erases (a50 5, a30 2).
  - No hostile -1/-1 event exists. The whole fix comes from migration into 0-start squads: a10 +11, a30 +79, a50 +96,
    b30 +4, b40 +50.
- **Failure scenario:** a later agent "tests" the -1 path against hunters, or builds origin tracking on that premise.
- **Fix:** correct the text. The -1 handling itself is harmless and should stay.

### m4: the C++ and Python rules are separate implementations, and nothing replays real telemetry through the C++ one
- **Where:** `tests/test_kill_by_actor.py:1` claims "the same rule as the launcher's KillTracker", but it calls
  `reachability.fold`. `test_kill_tracker.cpp` uses only the synthetic `Small()` table plus 4 variant spot checks
  (`TestRealA10Table`).
- **Already covered:** the shared data is pinned (`test_kill_ids_agree` checks header == `bc.hostile_variants`).
- **Not covered:** the logic is not shared. Dedupe key, mission source (`OnMissionLoad` vs the event's `mission` field)
  and the `ekf` rules are each written twice.
- **Failure scenario:** someone changes the C++ dedupe (for example to key on unit), and the Python replay still says 166.
- **Fix:** a native test that loads a compact fixture extracted from the logs (`variant`, `ah`, `ekf`, `kind` per mission
  gen) and checks the same 5 numbers.

### m5: no telemetry exists for c10-d40, so the Flood, Sentinel and mixed-Covenant sets are untested
- **Where:** `Data/kill_map.h` c10 to d40 entries.
- **Untested sets:** 25 / 22 / 40 / 36 / 28 hostile variants.
- **Failure scenarios:**
  - A combat form that reanimates as a new actor handle would count twice.
  - A sentinel-launcher squad with a large `respawn_total` inflates counts.
  - An `ai_erase` burst at a bsp switch (for example c40, d40) counts every erased Flood/Covenant actor.
  These inflate counts rather than block progress, but no one has measured them.
- **Also:** QUESTIONS #8 is explicitly pending c10 telemetry.
- **Fix:** treat c10 as a required playtest before trusting the flood-mission milestone caps. Record the hostile erase
  share per mission.

### m6: handle reuse after a revert under-counts (pre-existing, now quantified)
- **Where:** `kill_tracker.cpp:29` (dedupe on `ah` for the whole mission run).
- **Data:** of the 116 repeated handles within a gen, 20 have a different variant and about 8 have a different squad and
  unit (b40 most). Those are different actors that got a restored handle after a checkpoint revert, and they are dropped.
- **Failure scenario:**
  1. The player dies in b40 and the game reverts to before a wave spawned.
  2. The wave re-places with the same handles but other variants.
  3. Those kills are not counted.
- **Impact:** the error is conservative (fewer kills), and this behaviour is unchanged by 5.6. Document it in
  `telemetry-format.md`, or key the dedupe on (ah, unit) if a re-killed restored actor should still count once.

## Over-counting risks (item 2): measured, accepted by QUESTIONS #9
- **Erases.** 35 hostile erases are counted in total (about 3% of 1133 hostile counted events): a10 10, a30 20, a50 5,
  b30 2. Of these, 12 are new under 5.6, because the old rule already counted erases in catalog squads:
  - a30 `lz_search/search_low` ×7: a script cleaning up a search party the player left behind
  - a50 `hangar_cov_third_floor/marines_in_r` ×4 and `grav_hall_cleanup` ×1
  These look like script cleanup rather than cinematics. #9 says they count, so this is by design.
- **Cutscene actors.** No cutscene AI erase is visible. CE cinematics use objects, not actors, and `captain_ingame` (a50)
  is human and excluded.
- **Dropship gunners.** The `cd gun turret gunner` actv (covenant team) is in 7 missions' hostile sets. It is in no
  encounter palette, and 0 events were logged for it. See n2.
- **Re-placed actors.** An actor erased and then re-placed gets a new salt, and so a new handle, and counts again (by
  design, per #9). No erase -> death handle repeats were seen.

## Milestone reachability (item 5)
- **Context.** `kill_counts` totals come from source squads with the countable share only. Migration does not change
  them, so the fix only raises observed counts toward them.
- **Observed counts versus min(Normal, Legendary)** (run difficulty unknown, QUESTIONS #6):

| mission | counted / min(Normal, Legendary) | share |
|---|---|---|
| a10 | 133/143 | 93% |
| a30 | 166/164 | 101% |
| a50 | 305/415 | 73% |
| b30 | 144/165 | 87% |
| b40 | 279/499 | 56% |

- **Minor (folded into m5, b40 margin).** Under the old rule b40 was 230/499 = 46%, which broke the 50% "progression-safe"
  rule. It is now 56%, which is thin for one run by one player. Keep `SAFE_PERCENT = 50`
  (`apworld/halo_mcc/locations.py:7, 67-70`) and do not raise it until more runs exist. Counted kills can go above the
  totals (respawns, script placements in 0-count squads, ally kills), but that only makes milestones easier. The
  EXCLUDED >50% rule is still sensible.

## Nits
- **n1.** `build_catalog.py:6` excludes c10 `marine_suicidal` (team `unused6`) as non-hostile, but this crazy marine does
  attack the player. It is 1 actor from a 0-count, script-placed squad (`int_b_crazy_marine`), so excluding it is fine.
  Mention it in ADR-003 amendment 2 so it reads as a decision.
- **n2.** The `cd gun turret gunner` variants are in the hostile sets but in no palette, with 0 events logged. They are
  harmless. If a script ever `ai_erase`s gunners as a dropship leaves, each would count as a kill. Watch for it in d20/c40
  telemetry.
- **n3.** `kill_tracker.h:22`: the `squads` vector is shipped but unused. That is fine, but `kill_map.h` carries dead data
  until origin tracking lands.
- **n4.** `docs/stage-reports/phase5.6-kill-by-actor.md:32` says "Nothing committed", but both commits exist.
- **n5.** `test_kill_tracker.cpp` `Small()` lists variant 12 (warthog) as a hostile countable variant. It is a fixture
  only, but real generation never marks vehicles hostile (null-unit actvs are omitted), so the fixture is slightly
  misleading.

## Gates (`powershell -File tools/run-gates.ps1`)
```
PASS   unit-tests           OK
PASS   build-fingerprint    unchanged (2025.08.16.178512.1-Release)
PASS   hook-patterns        0 failing signature(s)
PASS   hardcoded-offsets    0 error(s); 5 tracked offsets, build 2025.08.16.178512.1-Release
PASS   ce-symbols           0 error(s); resolved 9 symbols
PASS   h1-catalog           0 error(s); 1839 live checks, 237 retired
PASS   apworld-killdata     ok: halo_ce_kill_data.py up to date
PASS   launcher-killmap     ok: kill_map.h up to date
PASS   mod-build            built: HaloAP.dll, HaloAP_launcher.exe, Bink2w64.dll
PASS   native-tests         native-tests: build + run OK
PASS   apworld-tests        OK
```
