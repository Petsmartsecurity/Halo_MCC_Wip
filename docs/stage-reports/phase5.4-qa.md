# Phase 5.4 QA: player-chosen kill options (ADR-001 Amendment A)

Reviewer: Opus QA. Scope: uncommitted diff in the project root and in `mcc-ap/`. Review only; nothing edited.
Gates: `tools/run-gates.ps1` all 11 PASS (h1-catalog "1839 live checks, 237 retired", native-tests, apworld-tests OK).

**Result: 0 blocker, 1 major, 5 minor, 1 nit.**

## Major

### M1. Kill counts include Flood infection forms from mixed squads, so high-percent milestones can be unreachable
- Evidence: `tools/h1/build_catalog.py:52-53` adds the whole squad count (`s['normal']`, `s['insane']`) when ANY
  effective actor is countable. Squads that mix countable actors with `flood_infection` (in `UNCOUNTABLE`, never seen
  by the kill hook, Phase 3 QA #2) are counted in full. Recomputed from `data/h1/actors.json` with the same filter:
  - d20 (Keyes): 332 Normal, of which 29 come from mixed squads (`enc7_1_flood/sacrifices` 5, `enc4_8/infs` 24).
  - d40 (The Maw): 337 Normal, 63 from mixed squads (`enc2_5_flood/sacrifices` 10, `enc5_1_flood/n01` 19,
    `enc6_1_flood/fodder1` 10, ...).
  - The other 8 missions have no mixed squads; a10 143/148, a30 175/164 match the catalog exactly.
- Impact: ADR-001 Amendment A says infection forms are excluded and "every milestone is reachable in one run".
  On d40 at `kill_milestone_max_percent: 90` (Normal) the cap is 303 while at most ~274 enemies are countable even
  if every one is killed (d20: cap 298 vs ~303 countable, i.e. 98% of them, before scripted unit_kill deaths and
  never-spawned squads). Milestone locations are ordinary locations in the mission region
  (`apworld/halo_mcc/locations.py:62`), so fill can put a mission Access item there: unbeatable seed.
  `TestInterval1Max` passes because the test only checks logic, not real reachability.
- Fix: count only the countable share of a mixed squad (as `per_species` already does: `s['normal'] * len(acts) /
  len(effective_actors(s))`, floored per mission), regenerate catalog/apworld data; add a test that d40's count drops.
  Independently, consider marking milestones above ~50% of the count `LocationProgressType.EXCLUDED` (or capping the
  option lower) until PLAN 4.3 reachability data exists: 90% leaves a 10% margin for scripted kills, skipped
  encounters and normal_zero/never-spawned squads, which the counts do not model.

## Minor

### m1. Data race on the global `m_mission` from the poll thread
- Evidence: `mcc-ap/HaloAP_launcher/ap_bridge.cpp:49` (file-scope `std::string m_mission`), written by the pipe thread
  at `:225` with no lock; `SendKillChecks` (`:81`) now also runs on the poll thread (from `OnSlotConnected`, `:452`)
  and reads it for the log line. Before this change the poll-thread path called `SendLocation` directly and never
  read `m_mission`. Codes are 3 chars (SSO), so a crash is unlikely, but it is UB.
- Fix: drop `m_mission` from that log line (or log the tracker's own mission), or pass a "from SetConfig" flag.

### m2. Kill history carries across seeds in one launcher process
- Evidence: `kill_tracker.cpp:33,43,58-66`: `m_peak` / `m_speciesSeen` are never reset; `SetConfig` re-emits them for
  whatever slot connects next. Milestone/species IDs are a formula/catalog ID, identical in every seed, so play done
  under seed A (or offline before any connect) is credited to seed B on a different-seed reconnect. Same behaviour as
  the old `m_killEarned`, and the implementer documents it as intended, but the spec does not say so.
- Fix: either document it in the ADR as intended, or remember the seed in the bridge and clear tracker history when
  `get_seed()` changes after a previous connect.

### m3. Full re-emission on every reconnect
- Evidence: `SetConfig` clears `m_emitted` (`kill_tracker.cpp`), so each slot connect re-emits every earned ID;
  `SendLocation` (`ap_bridge.cpp:296-321`) logs "already pending or confirmed" per ID, and for each new ID calls
  `SendCompletionState` (2 pipe writes) while `m_killMutex` is held. With interval 1 that is hundreds of log lines /
  pipe writes per connect, blocking the pipe thread's `FeedKillTracker` meanwhile. Correct (dedupe by PendingChecks),
  just noisy.
- Fix: in `SendKillChecks`, skip IDs already in `m_checkedLocations`/pending silently, and call
  `SendCompletionState` once after the batch (kill IDs never change completion state anyway).

### m4. Playtest config changed outside spec scope and doesn't match the shipped seed
- Evidence: `playtest/players/telemetry.yaml` (+4 lines, kill checks ON) and `docs/PLAYTEST.md` note "kill checks
  WILL be sent", but the stage report says the playtest seed/package was not regenerated, so the current seed has no
  `kill_milestone_interval` slot key and the launcher sends no kill checks.
- Fix: either regenerate the playtest seed in a separate approved step, or revert both files and leave the note for
  when the seed is regenerated.

### m5. `test_kill_ids_agree.py` checks the launcher formula only partially
- Evidence: `tests/test_kill_ids_agree.py` `launcher_formula()` parses constants and checks body substrings, then
  recomputes the formula in Python; a mutation of the tail (e.g. `... * 10000LL + count + 1`) passes it. It is caught
  by native literal checks (`mcc-ap/tests/test_kill_tracker.cpp:44-45,203`), so drift is covered overall. The module
  docstring still says `1..floor(legendary*90/100)` (the code uses `datapackage_max_k`, max of both counts).
- Fix: also assert the body regex ends in `+ count`, and update the docstring.

## Nit
- `SendKillChecks` log prints the current run's `Count()` for IDs re-emitted by `SetConfig` from other missions.

## Verified OK (with evidence)
1. Threading: pipe thread only touches tracker under `m_killMutex` (`ap_bridge.cpp:89,185,231`); `m_client` read only
   in `OnSlotConnected` on the poll thread (`:446-447`), outside `m_killMutex`. `m_killMutex` is never taken while
   holding `m_pendingMutex`/`m_checkedMutex`; order is kill -> pending, kill -> checked only. Before SetConfig the
   tracker emits nothing (interval 0, species off), so nothing reaches the pending file pre-connect; after connect,
   `SendKillChecks` filters to `m_slotLocations` (checked + missing) before `SendLocation`, so non-slot IDs are never
   persisted. Kills before connect survive via `m_peak`/`m_speciesSeen` and `SetConfig`. Same-seed reconnect:
   duplicates absorbed by `PendingChecks::Add` (confirmed set filled by Reconcile first). Per-run counting, dedupe,
   erase and 0x20 scripted rules untouched (diff touches only milestone/species emission).
2. IDs: milestone range 1,011,010,001..1,011,109,999 (int32-safe), disjoint from catalog blocks (max 1,010,109,999)
   and upstream IDs (< 200,000); data package option-independent (`locations.py` get_location_name_to_id); launcher
   `MilestoneId` == `kill_ids.milestone_id` (constants + native literal checks).
3. Generation: filler path (`items.py create_filler`) sizes to unfilled locations, so ~3,200 milestones generate
   (`TestInterval1Max`); regions/access unchanged (kill locations in mission region); slot_data
   `kill_milestone_interval` int, `kill_species_checks` `int(bool(...))` match launcher `is_number_integer` reads;
   orchestrator fix `min(normal, insane)` present (`locations.py:62`).
4. Catalog: append-only gate still meaningful (rebuild-equality + HEAD key/ID check; `kill_counts` skipped only for
   the ID compare); retired milestone IDs remain in `used`, so never reallocated; a10/a30 counts match actors.json.
5. Scope: only m4 is outside the spec.
