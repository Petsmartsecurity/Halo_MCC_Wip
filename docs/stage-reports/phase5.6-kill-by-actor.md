# Phase 5.6: count kills by actor, not by current squad

Rule and rationale: ADR-003 amendment 2. A death/erase counts iff its actor variant is a hostile countable variant of
the mission (team from map data, species not monitor/flood_infection), unscripted, deduped by actor handle per run.

## Before / after (unique counted kills, real telemetry)
| mission | before (squad-gated) | after (by variant) | log |
|---|---|---|---|
| a30 | 87 | 166 | run 2 |
| a50 | 209 | 305 | run 2 |
| b30 | 140 | 144 | run 2 |
| a10 | 122 | 133 | run 1b (115753) |
| b40 | 230 | 279 | run 1b (115753) |

Discrepancy vs the orchestrator's expected numbers: a30 166 and b30 144 match exactly; a50 is 305 (expected 306) and
a10 is 133 (expected 137). Every other death/erase in those logs is a human-team variant (crewman, marine,
marine_armored, captain_ingame; 19 unique actors in a10, 25 in a50 incl. a captain_ingame erase), none of them in a hostile
catalog squad, so the rule excludes them by design. I could not reproduce 137/306 under any reading where those are
dropped; the expected values may have included a few human actors. Tests pin the observed numbers.

## Findings
- Encounter team override: only d20 encounter 49 (`enc7_0`, team flood) sets a non-default team; covenant + flood actors
  -> flood is hostile -> hostile. No flip; asserted in `tests/test_kill_by_actor.py`.
- Species checks already keyed on variant; unchanged. Milestone/species IDs unchanged (seed not regenerated).
- Per-squad `seen` in reachability.json is the death-time squad (documented in the reachability header and telemetry-format.md).

## Changes
Generators: `enum_actors.variant_teams`, `variant_index.py` (+ `data/h1/variant_teams.json`), `build_catalog.hostile_variants`,
`gen_launcher_kills.py` (5th field, extra input arg; gate updated in `tools/run-gates.ps1`). Launcher: `kill_tracker.{h,cpp}`.
Tests: native (migration squad, -1/-1, friendly in hostile squad, flood_infection, erase, scripted), `test_kill_by_actor.py`,
`test_kill_ids_agree.py`, `test_reachability.py`, `test_gen_launcher_kills.py`. `reachability.json` gains `_counted_kills`.
Gates: all PASS. Playtest package rebuilt in `dist/HaloAP-playtest/`. Nothing committed.
