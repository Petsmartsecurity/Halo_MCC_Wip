# ADR-010: Halo 3 kill checks (hostility rule, data, pipe shape)

Status: accepted for generation and local testing (2026-12-07, step 8.H3.K); the DLL rule is **not playtested** (needs one H3 session, see the stage report). Extends ADR-009 (identity) and ADR-003 (CE counting);
amends ADR-009 s5 (the pipe line gets a game field). H3 stays experimental: its kill checks exist only in a seed with `h3_enabled`, which needs `HALOAP_EXPERIMENTAL=1`.
Confidence labels: **V** read in disassembly / decompile / data (cited), **H** inferred from code shape, **R** needs runtime telemetry.

## Decisions
1. **Locations.** Milestones only (`kill_milestone_interval`, the shared six `kill_*` options; species and infection are off for H3: kills-all-games.md s4 items 2-3). Ids `1_000_000_000 + 3*10^7 + (100 + mission_no)*10^4 + k`,
   `mission_no` = MCC order 1..11 (Arrival 1, Sierra 117 2 ... Halo 10, Epilogue 11); only the 9 missions with hostile AI have checks. All below 2^31 (max `1_032_119_999`, infection block not used). CE ids are unchanged (goldens).
2. **Basis.** No measured run exists, so Normal basis = `scan_basis(hostile Normal count)` = 70% of `data/halo3/actors.json` `normal_hostile`; Heroic = Normal; Legendary = `kill_ids.basis_for`: the Normal basis, scaled down by Legendary/Normal map count when Legendary has fewer enemies (never up; e.g. Sierra 117: 262 not 263), then the larger of that and `scan_basis(legendary_hostile_est)`
   via `kill_ids.basis_for` with no measured value (kills-all-games.md s4 item 8). Progression cap: no CE-style frozen cap exists for H3, so `PROGRESSION_SAFE_CAP.get(mission, basis)`: the basis alone (<= 50% of 70% of the scan). Data: `data/halo3/kill_catalog.json`
   (`tools/h3/build_catalog.py`, gate `h3-catalog`), apworld `halo3_kill_data.py`, launcher `Data/h3_kill_map.h`, DLL `shared/h3_hostile.h` (all generated, gate `generated`).
2b. **Progression (QA M1/m2, 2026-12-07).** Until the first H3 kill playtest passes, every H3 kill milestone is `EXCLUDED` (filler only; never progression or useful): `kill_ids.KILL_PROGRESSION_OK = {"CE"}`, applied in `locations.py`. Add `"H3"` there after the playtest. The ids and the data package are unchanged.
3. **Launcher version.** A seed with Halo 3 and `kill_milestone_interval > 0` requires launcher 1.2.14 (`H3_KILLS_CLIENT_VERSION`): an older launcher would connect and never send an H3 kill.
4. **Pipe line.** `KILL:` / `ERASE:` get an optional `game=<digit>` key (digits of ADR-009; 4 rejected). A line without it is a CE line (game 1), so CE is byte-compatible. The tracker ignores an event whose game is not the loaded mission's game
   (`KillTracker::OnEvent`), and `ap_bridge` derives the digit from the mission code (`GameProgress::KillGameOfCode`: CE 1, H2 2, H3 3, anything else 0 = no table). H3 tables carry `dllHostile = true`: the DLL already decided hostility, the launcher
   counts each actor handle once per run. gen3 field use: `ah` actor handle, `unit`, `enc -1`, `sq` squad index (actor+0x30 & 0xFFFF), `pl -1`, `var` character tag handle (actor+0x5c), `fl` actor team (actor+0x20), `ekf 0`, counters -1.
   `GameProgress::GameOfLocation` now names ODST (5) and Reach (6) owners (`Game::Odst/Reach`, never in `kGames`).
5. **What counts (DLL, `hooks/gen3_kill_logic.h`, shared by ODST/Reach later).**
   - KILL: an `actor_died` whose return address is the verified `unit_die` call (V, `kDiedFromUnitDieCall`); `ai_kill` deaths and unverified sources are never sent (QUESTIONS #5/#9/#11; CE rule: script kills do not count).
     The unit's kill flags (object+0x110, the DeathLink reader `pr::SafeObjectFlags`, ScriptMask 0x40 H3) must read as "not scripted": scripted `unit_kill` (0x20) and unreadable (0xFF) do not count.
   - ERASE: an `actor_delete(died=0)` whose return address is the **AI erase worker** 0x560aa8 (call at +0x47, V disassembly; callers include `ai_erase` / `ai_erase_all` via 0x574530 / 0x1e7270, V XrefsTo). The other `died=0` callers
     (creation failure 0x55c4e0, re-attach 0x55e314, despawn / seat / migration 0x56f468 0x5ad830 0x5bc2d8 0x5c1678) are NOT counted: they would count living, re-homed or never-placed actors. Hostile erases count like CE (QUESTIONS #9).
     Some squad despawn paths also reach the worker (R: callers 0x5610e4, 0x56f8e0, 0x56ceec ...); whether that inflates counts is a playtest question (the basis is 70% of the scan, so over-counting only makes the milestones easier, never impossible).
   - Dedupe per actor handle per run in the launcher (existing). Ally kills of hostiles count (ADR-001 s6).
6. **Hostility (the decision).** Candidates and what is known:
   | Signal | Evidence | Verdict |
   |---|---|---|
   | actor **team**, actor+0x20 i16 | V: `actor_set_team` 0x55e6a0 writes it (and mirrors it to unit+0x174); `actor_create` 0x55c4e0 passes squad+0x24 (the scenario squad team, V: scnr squad team is at +0x24), else a character-type table, else unit+0x174. That it is the scenario team enum (default 0, player 1, human 2, covenant 3, flood 4, sentinel 5, heretic 6, prophet 7, guilty 8): **H** | primary |
   | **character** tag handle, actor+0x5c (low 16 bits = tag index) | V: read by `actor_died` (0x5aca3c arg) and the actor record; that it equals the scenario character-palette tag index of `actors.json`: **H** | second, independent signal |
   | squad index actor+0x30 -> catalog squad class | V field; breaks on migration (script moves actors into other squads, CE ADR-003 am. 2) | logged only (`sq`), not used |
   | `ai_allegiance` runtime relation table | not located; mid-mission flips are U (h3-scoping s3) | not used |
   Rule: an actor counts iff its datum salt matches, its team is in 0..15 and in the mission's hostile team mask, **and** its character tag index is in the mission's hostile character list, **and** (KILL) the kill flags are readable and not scripted.
   Every other outcome is "not counted" (`NoRow, Unreadable, TeamUnknown, TeamNotHostile, CharNotHostile, Scripted, FlagsUnreadable`): hostility is never defaulted. The mask / list are generated from the same data and rule as the catalog
   (`tools/h3/enum_actors.py` HOSTILE minus the teams the mission's startup script allies with the player; the two maps with script-driven covenant Elites drop covenant): so the catalog counts and the DLL agree by construction (tested).
   Known limits (U/R): runtime allegiance flips (Arbiter betrayal, 070/100/120) are not tracked, so covenant-team units that turn hostile later are not counted (under-count, safe); Flood forms created by transformation use a character that may not be in the
   palette (under-count); engine team numbers beyond the scenario enum are rejected.
7. **Logging for the playtest.** Every `died` / `erase` log line now carries `team=` and, for counted-class events, `kc=<why>` (+ `ekf=`); the install line adds `erase=`. One H3 session shows which signal rejected what.

## Alternatives rejected
- Launcher-side filtering by character (CE style): needs the tag table in the launcher and splits one decision over two processes; the DLL has the live team.
- Counting every `actor_died` and filtering in the launcher by squad class: breaks on migration and counts friendlies' deaths if the class table is wrong.
- Counting every `died=0` delete: includes creation failures and re-attach (never real despawns).

## Consequences / playtest to confirm
Needs one H3 session (Normal, Sierra 117 or Crows Nest, then one Legendary): `kc=count` vs `kc=team|char` on grunts / elites / marines / the Arbiter; counted vs scan (>= 59% of the scan for a complete mission, kills-all-games.md s3); `kind=unit_die` vs script deaths; whether the Elite
allies show `team=3` in a mission that allies covenant. If `team` is not the enum, nothing counts (visible as `kc=team` on hostile-looking actors) and the first fix is the mask, not the rule.
