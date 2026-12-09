# 8.REACH.K (T2): Halo: Reach milestone kill checks - stage report, 2026-12-09

Goal: Reach milestone kill checks end to end (data -> apworld -> launcher -> DLL), experimental (`HALOAP_EXPERIMENTAL=1`). ADR: `docs/decisions/ADR-010-h3-kill-checks.md` Amendment 1. Spec: `docs/research/kills-all-games.md`. **Not playtested.** QUESTIONS #37.

## Built
1. **Data** (generated, `--check` in gate `generated`; gate `reach-catalog`): `data/reach/kill_catalog.json` (`tools/reach/build_catalog.py`; nine pool missions, mission_no 2..10, Lone Wolf none), apworld `haloreach_kill_data.py`, launcher `Data/reach_kill_map.h` (12 codes, basis 0 for Noble Actual / Credits / Lone Wolf, `dllHostile`), DLL `shared/reach_hostile.h` (per-mission hostile SQUAD list). Basis = 70% scan of `normal_hostile` (crew-less excluded, #27; designer cells only), Heroic = Normal, Legendary = `basis_for`.
2. **Apworld**: `KILL_GAMES["REACH"] = (6, 12)`, `KILL_DATA["REACH"]`; milestones only; Reach NOT in `KILL_PROGRESSION_OK` (all excluded); launcher 1.2.17 (`REACH_KILLS_CLIENT_VERSION`) only with `reach_enabled` + kills. Max id 1,061,129,999 < 2^31; CE and H3 ids byte-identical (test with CE+H3+Reach). Tests `test_reach_kills.py`; `test_reach.py` content test updated.
3. **Launcher**: `AllKillTables` has Reach; `KillGameOfCode` returns 6 for the 12 Reach codes; version 1.2.17. Native tests: tables, counting, a synthetic replay with the real DLL line shapes (MISSION_LOAD `path=... diff=`, KILL/ERASE `game=6 fl=0x00 var=0`).
4. **DLL**: `reach_observe.cpp` `DetourDied` / `DetourDelete` send KILL / ERASE (game=6) via `gen3_kill_logic.h`; `Gen3HostileRow` gained an optional squad list (`nSquads > 0` selects the squad rule; H3 unchanged). New unhooked anchor `kEraseWorkerPattern` (0x6aa324, call +0x47 -> actor_delete, ret 0x6aa370; hook-symbols baseline + spec updated). Hooks still 12 of 16. Original called once per path, argument registers forwarded, every read SEH-guarded, no store to game memory, `game_won` untouched. `ev=actorlo` logs record bytes +0x08..+0x4F for the first 80 kills / erases per load.

## Hostility decision
Squad index (actor+0x3C & 0xFFFF) in the mission's generated hostile-squad list. Evidence: 12-06 telemetry (193 deaths, 251 erases) - every `sq=` is a `sq_cov_*` / friendly squad index of actors.json (m30 168 hostile / 4 friendly / 1 other deaths). Team and character offsets of a Reach actor are U (H3's 0x20 / 0x5c do not carry over), so they are not used. Unknown = not counted (`kc=norow|unreadable|squadunk|squad|script|flags|not_sent`).

## Playtest must confirm
- `kc=count` on hostile squads, `kc=squad` on marines / friendlies / allied Elites; counted kills >= ~59% of the scan on one full Normal mission (e.g. Nightfall, basis 294) and one Legendary; no counts in Lone Wolf or Firefight.
- `kind=kill` vs scripted deaths (`kc=script`), ERASE lines `worker=1` around scripted despawns; whether Phantom / Banshee crew placeholder actors die and count; squad migration effects.
- From `ev=actorlo`: find the team and character fields (correlate with `sq`) so a second signal can be added; then lift `KILL_PROGRESSION_OK` with "REACH".
- Co-op: both players' launchers count their own machine (untested, #31).

## Risks
Top: squad-list rule is the only signal; a hostile actor moved by `ai_migrate` into another squad, or friendly actors placed in hostile squads, would mis-count (over-count only eases milestones; all are filler-only until the playtest). ERASE worker has 13 callers incl. squad despawn paths (R).

## Gates
`-Fast` and the full gate (unit-tests, hook-symbols, hook-callers, reach-catalog, generated 24, release-package, mod-build, native-tests, apworld-tests) all PASS; `package-release.ps1` + `release_pack.py check distHaloAP-release` ok (launcher 1.2.17).

## Release note (1.2.17)
A Reach seed made before 8.REACH.K with kills on has no Reach kill locations; the same options now add them (all excluded / filler-only). Experimental seeds only; regenerate. Needs launcher 1.2.17.
