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

## Amendment A (2026-11-21, QUESTIONS #7): player-chosen kill checks
Replaces the single `killsanity` choice and the fixed 10/25/50/100/200/400 thresholds.

**Options** (apworld `mcc_options.py`; all default to "no kill checks"):
- `kill_milestone_interval` Range 0..100, default 0. A milestone every N counted kills in a mission (N, 2N, 3N...).
  0 = no milestone checks.
- `kill_milestone_max_percent` Range 10..90, default 50. The highest milestone is at most this percent of the
  mission's hostile enemy count (`floor(count * pct / 100)`), so every milestone is reachable in one run.
- `kill_difficulty` Choice `normal` (0, default) / `legendary` (1). Which enemy count the cap uses: `normal` =
  min(Normal, Legendary) count (reachable on any difficulty; corrected after implementation found a30 and a50 have
  fewer enemies on Legendary: 164 vs 175, 415 vs 420) or the Legendary (`insane`) count (only reachable if you play
  on Legendary). Heroic players should pick `normal` until telemetry shows Heroic's counts.
- `kill_species_checks` Toggle, default off. "First <species> kill" per mission (the existing species checks).
- Squad / encounter toggles come after reachability (PLAN 4.3); not added until they can be filled safely.

**Counted kill** = ADR-003 (death or erase in a hostile catalog squad, not scripted unit_kill, unique actor handle
per mission load). Flood infection forms are excluded from the counts.

**IDs.** A milestone's identity is (mission, kill count k), so any interval maps onto the same IDs:
`id = 1_000_000_000 + game*10_000_000 + (100 + mission_no)*10_000 + k`, k = 1..9999 (CE max ~1.0111e9, fits int32).
The data package holds every k from 1 to `floor(max(normal, legendary) * 90 / 100)` per mission (the largest any option
combination can ask for); a seed creates only the multiples of N up to its cap. Names: `"<Mission> - <k> Kills"`
(`"1 Kill"` for k = 1). The old threshold milestone IDs (local 9000..) are retired, not reused. Species IDs are
unchanged. Milestone IDs are a formula, so they are stable by construction; the catalog keeps per-mission
`normal`/`legendary` hostile counts (`<mission>/counts`) and the ID-agreement test checks the apworld, launcher and
formula agree for every k.

**Launcher.** slot_data carries `kill_milestone_interval` and `kill_species_checks`. On each counted kill with
count c: if N > 0 and c % N == 0, earn `milestone_id(mission, c)`; species as before. No cap in the launcher: an
ID beyond the seed's cap isn't a location in the slot. Earned IDs are only queued/sent if they are slot locations
(the server's missing + checked sets); kills earned before the slot connects are filtered the same way at connect
(as `PendingChecks::Reconcile` already does for queued IDs).

## Consequences
- Encounter/squad modes depend on a reachability list built from real playthrough logs. Without it,
  generation could produce seeds that can't be finished.
- The launcher must queue checks while disconnected (mcc-ap-expert LESSONS, 2026-11-21).
