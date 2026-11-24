# Halo CE: can every enemy be a check? (research, no mod changes)

Question (user): "each and every enemy has a check ... explore what it looks like. If impossible because the game randomizes
each level slightly, keep the kill-count slider (every 100 down to every single kill), up to 80% of what is possible, ideally
set by what the game really creates in a playthrough at that difficulty."

Confidence: **V** verified (disassembly/decompile or map data), **M** measured in telemetry, **H** hypothesis, **R** needs a runtime check.
Telemetry = `data/h1/telemetry/*.jsonl`: 10 CE missions, all on Normal, one user, 19 mission loads (11 with AI events).
Per-run figures below match `data/h1/kill_basis.json` (same rule as reachability.py / KillTracker).

## Answer in five lines
1. **Per-enemy identity is impossible.** Which starting location (and so which per-location actor override) a spawn uses is drawn from the
   game's global LCG at spawn time, and 69 of 111 squads that two b40 runs both fought spawned a different variant mix (M). Actor handles
   differ between fresh runs (24 of 447 equal, M). They only repeat after a checkpoint revert of the same run (M).
2. **The NUMBER of spawns per squad is deterministic** per place event: Easy = Normal count, Heroic = (normal+insane)/2, Legendary = insane (V).
   There is no respawn in the shipped campaign (all `respawn total` = 0, no encounter has `respawn enabled`) (V). But the number of place events
   is script- and route-dependent, scripts migrate actors between squads, and Flood levels create actors at runtime (`ai_spawn_actor`, corpse takeover).
3. **A per-run, per-mission total is therefore not fixed**: observed 59-98% of the static Normal count in 8 missions, 112-150% in the
   Flood-heavy c20 and d20 (M). A fixed list of "enemy #k" locations would be unreachable for some routes.
4. **Recommendation:** keep kill-count milestones (the fallback) as the supported mode, cap = 80% of a measured-and-static floor (table in section 5), slider
   already exists (`kill_milestone_interval` 0..100). Optional later: a "squad kill ladder" (a) for squads with clean provenance, EXCLUDED so it can never block a seed.
5. No telemetry exists for Heroic/Legendary; engine rule says counts differ per squad by up to +-50%, so the cap must use the per-squad minimum over difficulties.

## 1. How CE decides what spawns

### 1.1 Encounter placement (V, Ghidra `re-projects/halo1`)
`FUN_180be0d54` @ **0xbe0d54** `encounter_place(enc, platoon_or_-1, squad_or_-1)` is the single funnel (`ai_place` script 0xbfce6c calls it,
and so does `0xbdf0f0`, the level-start pass that places every encounter whose tag flag `not initially created` (bit 0) is clear).
For each selected squad it computes a count from the squad tag and the global difficulty `*(short*)(DAT_182d91330+0x158)`:

```
d = difficulty
d in {0,1}  (Easy, Normal)  -> count = squad.normal_diff_count   (tag +0x7C)
d == 2      (Heroic)        -> count = (normal_diff_count + insane_diff_count) / 2   (C signed int division, tag +0x7C, +0x7E)
d == 3      (Legendary)     -> count = insane_diff_count          (tag +0x7E)
```
then calls `FUN_180be272c` @ **0xbe272c** `spawn_one(enc, squad, delay)` that many times. No co-op/player-count term appears (V: none in 0xbe0d54). The
mapping 0..3 = Easy/Normal/Heroic/Legendary is H (only mapping consistent with the three-way split). The squad's `major upgrade` (normal/few/many/none/all)
only changes variant upgrades, not counts.

Total hostile countable enemies per squad-definition (this repo's per-squad hostile share of the tag counts; Easy = Normal):

| mission | Normal (=Easy) | Heroic | Legendary | per-squad min over difficulties |
|---|---|---|---|---|
| a10 | 143 | 128 | 148 | 125 |
| a30 | 175 | 150 | 164 | 137 |
| a50 | 420 | 410 | 415 | 406 |
| b30 | 165 | 171 | 209 | 157 |
| b40 | 499 | 529 | 601 | 494 |
| c10 | 283 | 301 | 355 | 278 |
| c20 | 322 | 360 | 443 | 311 |
| c40 | 390 | 404 | 475 | 379 |
| d20 | 316 | 333 | 378 | 314 |
| d40 | 313 | 326 | 370 | 310 |
| total | 3,026 | 3,112 | 3,558 | 2,911 |

Heroic is not between Normal and Legendary per mission (a10: 128 < 143, a30: 150 < 175) because 18 (a10) / 25 (a30) squads have `insane < normal`.
Totals exclude Flood infection forms (swarm actors) and the Monitor. Squad counts are small ints; the per-mission figure uses the repo's mixed-squad share.

### 1.2 Starting-location choice (V + M)
`FUN_180be0a3c` @ **0xbe0a3c** `pick_location(enc, squad)` keeps two per-squad bitsets (runtime squad record, 0x20 B). It picks uniformly at random among
locations not yet used, first from the first set (locations with the `required` flag, 9-70 per mission), then from the rest; when all are used the set refills (`memset`),
so a count larger than the location count reuses locations. The RNG is the **game's shared LCG** `DAT_182ea74f8 = x*0x19660d + 0x3c6ef35f`, advanced by every other
random consumer, so which locations spawn depends on everything that happened before. A location with an actor-type override picks that variant: the variant
mix of a squad is therefore random too (a squad with `normal < starting_locations` uses a random subset: 48-200 hostile squads per mission, 20-70% of them).
Only squads with `normal >= starting_locations` use every location (9-90 per mission).
A checkpoint revert restores the RNG state with the rest of the game state (M: same actor handle, unit handle and variant re-die after a revert, 63 of 388 handles in c40).

### 1.3 Respawn (V data, H code)
Squad fields `respawn min/max actors`, `respawn total`, `respawn delay`: **all zero in all 10 maps** except two squads (b30, d20) with min/max actors set and total 0. No encounter has the
`respawn enabled` flag. The respawn tick `0xbe2b30` loops only while the runtime squad budget (record +0xc, initialised from `respawn total`, H) is > 0, and `spawn_one`'s sibling `0xbe28f0` decrements it
when the tag value is > 0. So the engine does not respawn campaign enemies. (Checked with `enum_actors.py` offsets 0x84/0x86/0x88 of the squad.)

### 1.4 What scripts do (V parse of each map's script syntax + string tables)
Call-site counts per map (function-name nodes of the compiled scripts, read-only parse of the scenario tag):

| mission | ai_place | ai_spawn_actor | ai_migrate | ai_erase(+_all) | ai_kill | begin_random | game_difficulty_get (+_real) | ai_attach |
|---|---|---|---|---|---|---|---|---|
| a10 | 71 | 0 | 12 | 8 | 7 | 0 | 7 (+12) | 0 |
| a30 | 44 | 0 | 61 | 2 (+3) | 1 | 12 | 7 | 1 |
| a50 | 245 | 0 | 76 | 6 (+3) | 1 (+5 silent) | 42 | 40 | 24 |
| b30 | 30 | 0 | 14 | 4 | 11 | 0 | 0 | 0 |
| b40 | 266 | 0 | 74 | 6 (+1) | 0 (+1 silent) | 26 | 12 (+1) | 0 |
| c10 | 180 | 0 | 14 | 8 (+8) | 0 | 0 | 6 (+1) | 1 |
| c20 | 86 | **49** | 6 | 68 | 6 | 0 | 4 (+1) | 0 |
| c40 | 77 | 2 | 5 | 46 | 1 | 0 | 13 | 0 |
| d20 | 95 | **19** | 6 | 52 | 1 | 1 | 7 | 0 |
| d40 | 119 | 12 | 0 | 0 | 26 | 7 | 9 (+6) | 0 |

- **Spawning is script-driven, not "from the load".** The level-start pass places only encounters without `not initially created`; 37 of a10's 39 encounters, 21/22 of a30, 32/33 of a50, 74/75 of b40, 37/39 c10, 78/81 c20, 66/67 c40, 61/62 d20, 55/56 d40 carry that flag (V) and are placed by `ai_place` when a script condition fires, so the player's route and timing decide which exist.
- `ai_spawn_actor` (`0xbfcf6c` -> `0xbe28f0`) adds one actor to a squad regardless of difficulty counts (targets: `replacements`, `leapers`, `combats`, `carriers`, `squada..d` in the Flood maps). Together with infection-form takeover of corpses this is why Flood missions produce MORE counted kills than the tag counts (c20 484 vs 322, d20 356 vs 316).
- `ai_migrate` (src, dst): moves living actors from a squad or platoon to another squad. The scripts name 17 destination squads in a10, 41 in a30, 58 in a50 and 33 in b40; many of them have no starting locations of their own. Squad flag `automatic migration` (bit 5) is set on 653 of b40's 985 squads, 204 of a50's 530, 93 of a30's 179.
- `ai_erase`/`ai_erase_all`: despawn (counted as a kill by QUESTIONS #9 if the actor was hostile). `ai_kill` victims never reach actor_died (ADR-003).
- `begin_random` only randomises which branch executes (a30 12, a50 42, b40 26, d40 7 sites); `random_range` appears in a10, a50, b40, c10.
- **Difficulty-gated placement** exists, small: `game_difficulty_get` sits under an `if`/`cond` at 6-40 sites per map; ai_place calls inside such blocks (upper bound, the block may hold both branches) target
  a50 `gravity_pad_covenant/*` (14 squads: commanders, stealth elites, hunters, jackals), b40 `a2_top_cov/hunters` and `c_bridge/hunter_c`, c20 `enc7_1`, c40 `e40_a/pilot_b` and `e50_b/eli_maj_pilot_c`, d20 `enc3_0_flood/combats`, d40 `enc6_5_cov/fuel_rod_grunts`. Plus 8 squads with `normal==0<insane` (a10 2, a30 1, a50 4, b40 6, c10 9...) and 8 with `insane==0<normal`.

### 1.5 Is the set and number deterministic for a given difficulty and route?
- **Number per place event: yes** (section 1.1; same for every player).
- **Which place events happen: no, route/time dependent** (flags above; observed 10-50% of squads never touched in a run).
- **Which locations/variants: no** (shared-RNG).
- **Which squad an enemy dies in: no** (migration, automatic migration).
- Same run replayed after a checkpoint revert: yes (RNG and datum arrays restored, handles equal; M).

## 2. Telemetry, per run (M)

A run = one `mission_load` of one file. Counted kill = hostile countable variant, death or erase, not scripted unit_kill, unique actor handle (ADR-003 am. 2).
"Squad" columns use the death-time (enc, sq) and the hostile Normal count of that squad; `dest` = squads with 0 hostile Normal count (migration targets) and their kills.

| run (file, gen) | mission | counted | Normal count | squads exact | fewer | more | dest squads / kills | kills in exact squads | complete |
|---|---|---|---|---|---|---|---|---|---|
| 115753 g1 | a10 | 133 | 143 | 49 | 5 | 3 | 4 / 11 | 98 (74%) | yes |
| 115753 g4 | b40 | 279 | 499 | 95 | 18 | 4 | 18 / 50 | 183 (66%) | **no, quit** (no mission_end) |
| 223644 g1 | a30 | 166 | 175 | 32 | 5 | 1 | 20 / 79 | 72 (43%) | yes |
| 223644 g3 | a50 | 305 | 420 | 103 | 7 | 7 | 17 / 96 | 176 (58%) | yes |
| 223644 g5 | b30 | 144 | 165 | 63 | 1 | 1 | 2 / 4 | 134 (93%) | yes |
| 173143 g1 | b40 | 384 | 499 | 153 | 6 | 4 | 18 / 43 | 313 (82%) | yes |
| 173143 g3 | c10 | 169 | 283 | 49 | 2 | 3 | 2 / 6 | 153 (91%) | yes |
| 215643 g1 | c20 | 484 | 322 | 52 | 11 | **36** | 5 / 24 | 167 (35%) | yes |
| 215643 g3 | c40 | 381 | 390 | 172 | 9 | 8 | 3 / 14 | 313 (82%) | yes |
| 215643 g5 | d20 | 356 | 316 | 62 | 7 | **26** | 0 / 0 (+1 squad enc/sq -1, 3 kills) | 176 (49%) | yes |
| 215643 g7 | d40 | 185 | 313 | 42 | 10 | 9 | 1 / 4 | 109 (59%) | yes |

Runs with no AI events (menu restarts, 0 counted, incomplete): 115753 g2 and g3 (a30), 223644 g2 (a50), g4 (b30), 173143 g2 (c10), 215643 g2 (c40), g4 (d20), g6 (d40). File 110231 has no mission. None of the runs was detected as started mid-mission; telemetry has no "continue/loaded save" signal, so a mid-mission start cannot be told from a normal start (R: needs a game-load flag).

Identity that holds exactly in every run: `counted = Normal_count - D + S`, where D = hostile slots in squads that saw fewer kills than spawn slots (incl. squads never touched) and S = kills beyond a squad's slots (kills in migration targets, enc/sq -1, over-full squads):

| run | D (missing) | of which never-touched squads (squads / slots) | S (surplus) |
|---|---|---|---|
| a10 | 30 | 14 / 24 | 20 |
| b40 (partial) | 277 | 143 / 256 | 57 |
| a30 | 91 | 28 / 78 | 82 |
| a50 | 221 | 127 / 213 | 106 |
| b30 | 26 | 14 / 25 | 5 |
| b40 | 168 | 97 / 156 | 53 |
| c10 | 123 | 61 / 120 | 9 |
| c20 | 84 | 23 / 72 | 246 |
| c40 | 38 | 16 / 22 | 29 |
| d20 | 72 | 32 / 49 | 112 |
| d40 | 173 | 56 / 149 | 45 |

**How much is migration?** Static upper bound (hostile Normal count sitting in squads that a script `ai_migrate`s from, a platoon of one, or that carry the automatic-migration flag): a30 134 of 175 (77%), a50 287 of 420 (68%), b40 260 of 499 (52%), a10 9 of 143, b30 6 of 165, c10 4 of 283, c20 59 of 322 (also 41 slots in `ai_spawn_actor` targets), c40 27 of 390, d20 31 of 316, d40 20 of 313 (12 spawn_actor).
Observed: in a30 the surplus S=82 is within the deficit D=91, in a50 S=106 vs D=221, in b40 S=53 vs D=168, a10 S=20 vs D=30, so for the non-Flood missions the "more"/destination kills are explained by migration up to the observed deficit (**M, consistent, not proven**: a hook is needed to say which squad each came from).
In c20 (S=246 vs D=84), d20 (112 vs 72) and d40 (45 vs 173) S exceeds what migration can move: extra actors come from `ai_spawn_actor` and Flood corpse takeover (the extra kills are 218 of 222 in squads that define a Flood type in c20, 95 of 109 in d20; species: floodcombat_human 83, floodcombat elite 107, floodcarrier 71 in c20) (M).
Infection forms (swarm lines, excluded from counts) are another 872 (c20), 240 (c40), 270 (d20), 349 (d40) unique units in complete runs; c10 ran before swarm logging.

**Cannot be told without a spawn hook:** which squad an actor spawned in; whether a squad's missing slots were never placed (script not fired), placed but never killed (player left), or migrated out and killed elsewhere; how many place events a squad had (2x spawn vs respawn); the ordinal of a kill within its origin squad; whether a mid-mission continue happened.

**Cross-run determinism (b40, two sessions, M):** 111 squads with kills in both runs; 87 have the same kill count, 24 differ (the first run was incomplete); only 42 of 111 have the same variant multiset; 24 of 447 distinct actor handles are equal. Stable: counts. Unstable: variant mix, handles, route.

## 3. Options for "a check per enemy"

Hooks that exist today: `actor_died 0xc040cc`, `actor_erase 0xc03ea8`, `unit_death 0xb04564` (swarm). New hook candidates, all read-only: **`spawn_one 0xbe272c`** (enc, squad, location index in; its callee `0xc0218c` returns the actor handle, -1 on failure) or **`0xc0218c`** (also reached from `0xbce5a8`, a second creation path, V caller list), and `encounter_place 0xbe0d54` (place events, difficulty-resolved count at hand).
Identity needs an `ah -> (enc, sq, ordinal)` table in the DLL, written at creation and read at death. After a checkpoint revert actor handles repeat, so the table must tolerate re-creation (keep the first mapping; do not use a monotonically growing counter as the ordinal).

| # | Check | Identity | Locations (Normal / Heroic / Legendary) | Breaks on | New hook | Unbeatable-seed risk |
|---|---|---|---|---|---|---|
| a | "squad X, kill #k" (k = 1..count) | (mission, enc, sq, k) = kill index within the ORIGIN squad | 3,026 / 3,112 / 3,558; use 2,911 (per-squad min) to be safe on all | squads never placed (10-50% per run), migration (needs origin), >1 place event or `ai_spawn_actor` (more kills than k), Heroic where count < Normal, co-op client deaths | origin map via 0xc0218c/0xbe272c | High if mandatory; low if EXCLUDED (below) |
| b | one per starting location | (mission, enc, sq, loc) | 10,129 starting locations in total (all squads, 296-2,938 per mission) | RNG picks a subset when count < locations: a given location spawns only sometimes | location index at 0xbe0a3c | **Unusable** except squads with count >= locations (about 30%) |
| c | per squad wiped | (mission, enc, sq) (existing catalog IDs, 1,591 squads) | 1,591 (25 never spawn on Normal) | migration (a squad emptied by migration "wipes" without a kill; a destination squad has no check), never-placed squads | origin tracking, plus migration-aware "all spawned from X dead" | Medium; also needs reachability per route |
| d | kill milestones: every N counted kills, up to cap | (mission, k) | caps in section 5, 1,960 at N = 1 | nothing but total count; infection forms excluded; Flood levels give more kills than the tag counts (fine, cap is a floor) | none | Lowest: the cap is under what a run proved reachable |

Details on (a). Semantics "the k-th hostile that spawned from squad S has died" is **not** per-enemy identity; it is a per-squad ladder that is stable under the random location/variant choice because the count per place event is deterministic (V). It is feasible for **clean squads** only: squads that are not migration sources, destinations or `ai_spawn_actor` targets (hostile Normal mass in such squads: a10 134 of 143, a30 41 of 175, a50 133 of 420, b30 159 of 165, b40 239 of 499, c10 279 of 283, c20 263 of 322, c40 363 of 390, d20 285 of 316, d40 293 of 313 = 1,789 of 3,026, 59%). Even for those, a squad's slots exist only if a script places it on the player's route: per run 10-50% of squads were never touched (table above), so locations would be route-dependent. AP handles that only if such locations are `LocationProgressType.EXCLUDED` (holds only filler, `BaseClasses.py:1506`), which removes the unbeatable-seed risk but also means they never gate progression. Even then Heroic/Legendary have no telemetry; the count k per squad would have to be generated for the minimum over difficulties.

Co-op: the spawn path is host-side; the client death path `0xb04990` is not hooked (already a known gap), so (a)/(c) would miss client-owned deaths while (d) just counts fewer.

## 4. Verdict on per-enemy checks
- **Fully per-enemy: not feasible.** No stable enemy identity (shared-RNG location and variant choice); spawn counts and which encounters spawn are route-dependent; scripts migrate and add actors.
- **Partially feasible:** the per-squad kill ladder (a), limited to clean squads (59% of Normal enemy mass, 1,789 slots), EXCLUDED-only, needs the origin hook plus difficulty-aware generation. Cost/benefit is poor next to (d): +1 hook on the spawn path, a per-difficulty YAML choice, still route-dependent.
- **Recommended now:** (d), already built (ADR-001 amendment A). The only change is the cap (section 5). A squad-ladder mode can follow after an origin hook proves itself in telemetry (log `ah -> enc, sq` at creation next playthrough and replay).

## 5. Fallback: counted kills per run, and a cap at 80%

Source: `data/h1/kill_basis.json` (tool `tools/h1/kill_basis.py`, gate `kill-basis`, written by another stage: it already holds the per-run list `{file, gen, counted, complete}`, so a second generator `run_counts.py` was NOT added). Runs, with the reasons the sections above give for the incomplete ones, are in section 2's table.
`complete` there = a `mission_end` of reason `won`. Basis = largest complete run. b40's 279-kill run is partial (quit; the 384 run is the basis; their union (663) must never be used: it would double count two sessions).

| mission | basis (observed complete run, Normal) | static Normal | static per-squad min (all difficulties) | cap now (ADR-001 A: 80% of min(Normal, Legendary)) | 80% of observed | **proposed cap = 80% of min(per-squad min, observed)** |
|---|---|---|---|---|---|---|
| a10 | 133 | 143 | 125 | 114 | 106 | **100** |
| a30 | 166 | 175 | 137 | 131 | 132 | **109** |
| a50 | 305 | 420 | 406 | 332 | 244 | **244** |
| b30 | 144 | 165 | 157 | 132 | 115 | **115** |
| b40 | 384 | 499 | 494 | 399 | 307 | **307** |
| c10 | 169 | 283 | 278 | 226 | 135 | **135** |
| c20 | 484 | 322 | 311 | 257 | 387 | **248** |
| c40 | 381 | 390 | 379 | 312 | 304 | **303** |
| d20 | 356 | 316 | 314 | 252 | 284 | **251** |
| d40 | 185 | 313 | 310 | 249 | 148 | **148** |
| sum | 2,707 | 3,026 | 2,911 | 2,404 | 2,162 | **1,960** |

Why this rule: the per-squad minimum is the only static count that no difficulty can fall below (Easy = Normal, Heroic = floor of the average, Legendary = insane), so it protects Heroic/Legendary
players where we have no telemetry; the observed complete run is evidence that Normal really produces that many counted kills along a normal route (it is a floor, the user did not clear every encounter: c10 reached 61%
of its static count, d40 59%, a50 73%). In Flood levels observed > static (c20 484, d20 356, c40 381): the static min is the binding number there.
At the proposed 80% caps: interval 1 = 1,960 checks, 5 = ~392, 10 = ~196, 100 = ~18 (one or two per mission). The existing options already express this (`kill_milestone_interval` 0..100, `kill_milestone_max_percent`); a change is to set the max percent range to 10..80 and the denominator to `min(per-squad min over difficulties, observed basis)` instead of `min(Normal, Legendary)`.
Kill-IDs are unaffected: `milestone_id(mission, k)` stays a formula, and the data package must keep holding k up to the largest cap any option can ask.

Flags for the cap table: c10, d40 and a50 have the largest gap between observed and static (the user may not have cleared all encounters; re-measure after a clear-everything run to lift the cap); Heroic and Legendary: no telemetry (all logs say Normal; the log has no difficulty field, PLAN 5.5).

## 6. What would make this better (next playthrough)
1. Log a `spawn` line from `0xc0218c`/`0xbe272c`: `{ah, enc, sq, loc, t}`. Then re-run section 2 with real origin: exact migration counts, per-squad place events, route coverage.
2. Log the difficulty (`*(short*)(DAT_182d91330+0x158)`) in `mission_load` so Heroic and Legendary logs can be told apart.
3. Log a game-load/continue flag (to detect mid-mission starts) and the RNG state at `mission_load` (R: does the level start with a fixed seed? the cross-run data suggests not).
4. One clear-everything Normal run of c10, d40, a50, b40 to raise the observed floor.

## Reproduce
- Engine: `tools/shared/ghidra_query.ps1 -Name halo1 -Program halo1.dll -ScriptArgs 0xbe0d54:0xbe272c:0xbe0a3c:0xbe28f0:0xbe2b30:0xc0218c:0xbdf0f0:0xbfce6c` (use `:` not `,`; one headless run at a time, the project locks).
- Map data: `tools/h1/enum_actors.py` (read-only) for `normal`, `insane`, `respawn_total`, starting locations; squad tag offsets from `tagdef.py`: normal 0x7C, insane 0x7E, major upgrade 0x80, respawn min/max/total 0x84/0x86/0x88, respawn delay 0x8C, flags 0x28, starting locations 0xD0.
- Scripts: scenario `script syntax data` (20-byte nodes after a 56-byte table header, `function name` nodes have `string offset` into `script string data`); analysis scripts in the session scratchpad (`...\scratchpad\perenemy`), not committed.
- Telemetry numbers: `python -I tools/h1/kill_basis.py data/h1/telemetry data/h1/variant_teams.json <out>` for run counts; the squad tables come from the same events with `actors.json` hostile shares.
