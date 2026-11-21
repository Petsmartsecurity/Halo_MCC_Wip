# Phase 5.4: player-chosen kill options (ADR-001 Amendment A)

Gate: `tools/run-gates.ps1` all 11 PASS (unit-tests 52, h1-catalog "1839 live checks, 237 retired", native-tests 124 + 76 checks, apworld-tests 63).
Nothing committed in either repo.

## Changes by file
Catalog / tools
- `tools/h1/build_catalog.py`: removed THRESHOLDS; no `milestone` entries generated (old `<m>/ms/<t>` become `retired`, IDs kept). New per-mission `<m>/counts` = `{kind:'kill_counts', mission, normal, legendary}` (same hostile filter as before; legendary sums `insane`). `NO_ID_KINDS` makes id/block checks, ID allocation, retirement and dump sorting skip it.
- `data/h1/kill_catalog.json`: regenerated (10 counts entries, milestones retired).
- `tools/shared/check_catalog.py` (gate script, minimal): head-vs-now ID comparison and the live/retired tally skip entries without an `id`.
- `tools/h1/reachability.py`: skips `kill_counts` explicitly (retired already skipped).
- `tools/h1/gen_apworld_kills.py`: species only in `CE_KILL_DATA`, plus new `CE_KILL_COUNTS = {mission name: (mission_no, normal, legendary)}`.
- `tools/h1/gen_launcher_kills.py`: per-mission `mission_no`, no milestone lists.

apworld (`mcc-ap/apworld/halo_mcc/`)
- `mcc_options.py`: `killsanity` replaced by `kill_milestone_interval` (0..100, def 0), `kill_milestone_max_percent` (10..90, def 50), `kill_difficulty` (normal/legendary), `kill_species_checks` (toggle), with player docstrings.
- `data/kill_ids.py` (new, hand-written, stdlib only): `milestone_id`, `milestone_name`, `milestone_cap`, `datapackage_max_k`, `milestone_ks`.
- `locations.py`: data package = species + every milestone k=1..datapackage_max_k per mission, option independent. `create_locations` makes multiples of N up to floor(count*pct/100) per `kill_difficulty`; species only when the toggle is on.
- `__init__.py`: slot data `kill_milestone_interval`, `kill_species_checks` (0/1); `killsanity` removed.
- `data/halo_ce_kill_data.py`: regenerated (species + counts, 66 lines instead of thousands).
- `test/test_killsanity.py`: rewritten (off; interval 0 ignores other options; 25/50/normal exact multiples per mission and region; 25/50/legendary; species only; interval 1 at 90% legendary; interval 100; data package independence, unique IDs, int32).

Launcher (`mcc-ap/HaloAP_launcher/`)
- `kill_tracker.{h,cpp}`: `MissionKillTable` = `{missionNo, squads, species, variants}`; `MilestoneId(missionNo, count)` constexpr formula. `SetConfig(interval, species)` (interval clamped 0..100). Tracker always tracks per-mission peak count and species-seen; emits only after SetConfig. Per counted kill with count c: `interval>0 && c%interval==0` -> milestone; species if enabled. De-dup by handle, scripted-kill (0x20 on deaths) and erase rules unchanged. `SetConfig` returns everything earned from history (all missions' peaks + species seen) and restarts the emitted set, so a reconnect to a different seed is re-evaluated.
- `Data/kill_map.h`: regenerated (mission_no, no milestones).
- `ap_bridge.{h,cpp}`: reads `kill_milestone_interval` / `kill_species_checks` from slot_data (missing = 0/off); `m_killsanity` and `m_killEarned` removed. New `m_slotLocations` (server checked + missing, stored on connect). `SendKillChecks` sends only IDs that are slot locations. Thread rules documented in `ap_bridge.h`: pipe thread feeds the tracker (never touches m_client); poll thread reads m_client in OnSlotConnected, then under `m_killMutex` stores slot locations, calls SetConfig and sends. Lock order m_killMutex -> m_pendingMutex.
- `pending_checks.h`: comment wording only.
- `mcc-ap/tests/test_kill_tracker.cpp`: rewritten (formula, interval 25 emits 25/50/75, interval 1, 0, default, clamp to 100, species off/on, ignored events, dedupe, erase, mission switch resets count, SetConfig after kills, real a10 table). `test_pipe_protocol.cpp`: comment only.

Tests (repo `tests/`): `test_kill_ids_agree.py` rewritten: species IDs catalog == apworld == launcher; milestones: apworld formula equals the spec formula for every k=1..datapackage_max_k per mission (unique, int32, no collision with catalog IDs), launcher formula constants parsed from `kill_tracker.h` equal `kill_ids.py`, launcher mission_no order, catalog counts == `CE_KILL_COUNTS`, old milestones retired and absent from generated tables. Also updated `test_build_catalog`, `test_gen_apworld_kills`, `test_gen_launcher_kills`, `test_reachability`.

Other: `playtest/players/telemetry.yaml` (4 options), `docs/PLAYTEST.md` note. Expert LESSONS/SKILL not changed (no fact they state changed; the "killsanity" branch name is unrelated). The playtest seed/package were not regenerated.

## Design choices / deviations
- Milestones are a formula + per-mission counts, not literal lines; `kill_ids.py` is the single apworld-side formula.
- Data package cap uses `floor(max(normal, legendary) * 90 / 100)`, not `legendary*90/100` as the ADR says. Legendary has FEWER hostile enemies than Normal in a30 (164 vs 175) and a50 (415 vs 420), so with kill_difficulty normal + 90% the spec's cap would ask for names missing from the data package. Same for the test "legendary >= normal": it is asserted only on missions where legendary >= normal. ADR text should be amended.
- No cap in the launcher (per spec); slot-location filtering is what enforces the seed's cap.
- Retired `milestone` entries stay in the catalog; `check_catalog` "live" tally now ignores entries without an ID.

## Concerns
- ADR-001 Amendment A wording on the data package cap (above) needs a fix by the orchestrator.
- Not exercised against a real server (no slot handshake per standing rule); the bridge logic is covered only by build + tracker unit tests. `get_checked_locations()/get_missing_locations()` are read inside OnSlotConnected as the existing Reconcile code already does.
- Interval 1 at 90% Legendary creates up to ~3,000 milestone locations across 10 missions; generation passed, but fill/filler pool size is the player's choice.
