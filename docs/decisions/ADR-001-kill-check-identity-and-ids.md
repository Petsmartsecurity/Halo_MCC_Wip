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

## Amendment B (2026-11-24, PLAN 6.R): measured basis, 80% cap, infection forms
Decided by the user 2026-11-24 for the multiworld release. Supersedes the option ranges of Amendment A where they differ; IDs of
Amendment A are unchanged and the data package only grows.

**Measured basis.** The cap of a milestone is a percent of what the game really produces in one run, not of the enemies placed
in the map. `data/h1/kill_basis.json` (tools/h1/kill_basis.py, gate `kill-basis`) folds the telemetry per RUN (one
mission_load = (file, gen)): `counted` = distinct actor handles counted by the launcher's rule (ADR-003 am. 2), `swarm` =
distinct infection-form unit handles, `complete` = a `mission_end` with reason `won`. Basis = the largest figure over COMPLETE
runs; an unfinished run never lowers it, and runs are never unioned (b40 spans two sessions: union 663, real complete run 384).
Generated into the apworld (`CE_KILL_BASIS`, gate `apworld-killdata`) and the launcher (`kill_map.h`, gate `launcher-killmap`).
Basis per mission (Normal): a10 133, a30 166, a50 305, b30 144, b40 384, c10 169, c20 484, c40 381, d20 356, d40 185.
- Normal and Heroic use the Normal basis. Legendary: no telemetry, so the Normal basis scaled by Legendary/Normal map count where
  Legendary has fewer enemies (a30, a50 by the map counts), never scaled up. Both rules are PROVISIONAL and say so in the
  `kill_difficulty` docstring. (Heroic is new: choice 2; `normal` 0 and `legendary` 1 keep their values.)

**Options.** `kill_milestone_interval` 0..100 (1 = every kill); `kill_milestone_max_percent` 10..80, default 80 (was 10..90,
default 50); `kill_milestone_progression_percent` 0..80, default 50: milestones above it are EXCLUDED locations (filler only),
because the per-run count restarts each run and a player who skips sections could strand a progression item (this was the fixed
SAFE_PERCENT = 50 of QA 5.4 M1, now an option). `kill_infection_interval` 0..100, default 0.

**Data package.** Every milestone k up to max(Amendment A's floor(90% of the larger map count), floor(80% of the basis)), so no
published name or ID disappears; every infection k up to floor(80% of the swarm basis) for missions with swarm data.

**Infection forms (Flood swarm deaths).** Their own block, so no collision with species (`mission_no`) or milestones (`100 + mission_no`):
`id = 1_000_000_000 + game*10_000_000 + (200 + mission_no)*10_000 + k`, k = 1..9999 (max CE ~1.0121e9, below Halo 2's
1_020_000_000 base). Names `"<Mission> - <k> Infection Form(s)"`. Only missions with swarm data have checks (swarm basis > 0):
c20 872, c40 240, d20 270, d40 349; c10 (343 Guilty Spark) was logged before PLAN 5.7 and has none. The cap is 80% of the swarm
basis; infection locations are ALWAYS EXCLUDED (filler only), because swarm numbers swing with play style. slot_data
`kill_infection_interval`. Launcher: the SWARM pipe message feeds `KillTracker::OnSwarm`: unique unit handle per run, scripted
unit_kill (`ekf & 0x20`) excluded, mission needs `swarmMax > 0`, id emitted when `count % interval == 0`, filtered to the slot's
locations like every kill ID. `tests/test_kill_ids_agree.py` checks formula, blocks, basis and the launcher table agree.

**After QA (2026-11-24, `docs/stage-reports/phase6-release-qa.md`).** `kill_milestone_progression_percent` is 10..50 (was 0..80; one measured run per mission cannot
justify more), and a milestone is never progression above `PROGRESSION_SAFE_CAP` (80% of min(lowest static per-squad count over all difficulties, observed),
`docs/research/h1-per-enemy-checks.md` section 5). `required_client_version` is (1, 2, 10) and our launcher sends it in Connect, so an upstream launcher (1.2.0) is
refused by the server; slot_data `killsanity_version` = 1 lets the launcher warn about a seed it does not know. The launcher no longer forces `wss://` on addresses
without a scheme (apclientpp then tries wss and falls back to ws).
