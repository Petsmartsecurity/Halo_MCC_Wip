# ADR-001: What a "kill check" is, and how it gets a permanent ID

Status: accepted (2026-11-21). Revisit if telemetry contradicts the facts below.

## Context
- Halo CE squads spawn a difficulty-scaled number of actors drawn from a larger set of starting locations
  (`data/h1/actors.json`; e.g. c10 has 2,938 starting locations for 1,136 actors on Normal). Any single
  enemy's identity is chosen by the engine at runtime, so it can't be a stable check.
- Hostile totals in CE: 394 encounters, 1,626 squads, 5,115 enemies on Normal (counting per-location actor
  overrides; corrected 2026-11-21 after QA M1). After excluding the invulnerable Monitor: 388 / 1,591.
- Existing location IDs per mission `B = 100000 + 1000*n` (n = 1..10): `B+0` mission, `B+1T` chapters,
  `B+2T` skulls (type*10 + index). Upstream reserves the rest of each block for future types.

## Decision
1. **Identity = (mission, encounter index, squad index)** from the scenario tag. Names are stored next to the
   indices, and the golden test (all 10 missions) fails if they change, which is how we catch an MCC update that reshuffles a
   scenario.
2. **Three check kinds, picked by a YAML option (`killsanity`)**:
   - `encounters`: one check when every hostile squad in an encounter that spawned has been wiped (~390).
   - `squads`: one check per hostile squad wiped (~1,580; needs a lot of filler items).
   - `milestones`: per-mission kill-count checks (e.g. 10/25/50/100 kills) plus "first kill of
     <species>" per mission. These need no reachability data, so they're the safest first release.
   Default `off`. Only `milestones` ships until telemetry (PLAN phase 4) proves encounter reachability.
3. **ID range (revised 2026-11-21 after reading the apworld's `data/constants.py`)**: upstream packs each
   mission's last three digits as `TT` type + `N` index (10 slots per type), and its roadmap will use more types.
   So kill checks live in a range of their own:
   `id = 1_000_000_000 + game*10_000_000 + mission_no*10_000 + local`, where game 1 = CE (upstream's game
   digit) and mission_no is 1..10 (upstream's numbering). `local`: `0..999` encounters (sequential, like squads; revised after QA M5),
   `1000..8999` squads (sequential), `9000..9999` milestones/species. The max ID (~1.07e9) fits in a signed
   32-bit int, which matters because the DLL formats IDs with `%d`.
4. **IDs are append-only.** `tools/h1/build_catalog.py` loads the committed `data/h1/kill_catalog.json`; the `h1-catalog` gate enforces this against git HEAD and
   never renumbers an existing key. A new key gets the next free ID; a key that disappears is kept and
   marked `retired`.
5. **Kill credit: on kill.** Decided by the user 2026-11-21. A check is sent the moment the kill happens.
   Reverting to a checkpoint doesn't take it back, because AP checks can't be un-sent. No
   `killsanity_commit` option.
6. Kills by allies, vehicles and the environment count when the victim is hostile. "Player-only" credit
   needs the damage-owner field and is deferred.

## Consequences
- Encounter/squad modes depend on a reachability list built from real playthrough logs. Without it,
  generation could produce seeds that can't be finished.
- The launcher must queue checks while disconnected (mcc-ap-expert LESSONS, 2026-11-21).
