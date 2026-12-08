# 8.H3.K (T2): Halo 3 kill checks - stage report, 2026-12-07

Goal: H3 milestone kill checks end to end (data -> apworld -> launcher -> DLL), generated only under `HALOAP_EXPERIMENTAL=1`. ADR: `docs/decisions/ADR-010-h3-kill-checks.md`. Spec: `docs/research/kills-all-games.md`. **Not playtested.**

## Built
1. **Data** (all generated, `--check` in gate `generated`): `data/halo3/kill_catalog.json` (`tools/h3/build_catalog.py`, gate `h3-catalog`; 9 missions with a `kill_counts` entry, no ids: milestone-only game), apworld `halo3_kill_data.py`
   (`gen_apworld_kills.py`), launcher `Data/h3_kill_map.h` (`gen_launcher_kills.py`, a thin wrapper; the shared engine gained `GameSpec.dll_hostile`, CE output byte-identical), DLL `shared/h3_hostile.h` (`gen_shared_hostile.py`).
   Basis = `scan_basis(Normal hostile)` (70%), Heroic = Normal, Legendary = `kill_ids.basis_for` (Normal basis scaled down by Legendary/Normal map count where Legendary has fewer enemies, then `max` with `scan_basis(legendary est)`). REGISTRY rows added.
2. **Apworld**: `KILL_GAMES["H3"] = (3, 11)`, `KILL_DATA["H3"]`; 2,948 H3 ids in the data package (max 1,031,100,354 < 2^31; CE's 5,035 unchanged: sha256 golden still passes). Species and infection off for H3. `PROGRESSION_SAFE_CAP.get(mission, basis)` (no KeyError).
   Seeds with H3 + kills require launcher 1.2.14 (`H3_KILLS_CLIENT_VERSION`; launcher sends 1.2.14). New `test/test_h3_kills.py` (CE+H3 both on, exact ids/regions/blocks, difficulties, version gate, synthetic second game via registry patch); `h3_golden.json`: only the 6 `ce_h3/skulls_kills` cases recaptured.
3. **Launcher**: `KILL:`/`ERASE:` optional `game=` key (CE lines unchanged = game 1); `KillTracker` ignores events of another game than the loaded mission; `MissionKillTable.dllHostile`; `APBridge` registers `AllKillTables()` (CE + H3) and derives the game via
   `GameProgress::KillGameOfCode` (the hard-coded `kGameCe` is gone); `GameOfLocation` knows ODST (5) / Reach (6). Native tests: parser (`game`, round trip of the DLL format), H3 tables/ids, counting, a synthetic pipe-log replay (MISSION_LOAD text -> tracker -> SetConfig).
4. **DLL**: `h3_observe.cpp` `DetourDied` / `DetourDelete` send `KILL` / `ERASE` with `game=3`; rules in the new gen3 header `hooks/gen3_kill_logic.h` (native `test_gen3_kill.cpp`, 57 checks), reusable by ODST / Reach with their own row table. New unhooked anchor `kEraseWorkerPattern` (0x560aa8, call +0x47;
   `check_hooks` spec + baseline updated). No new hook (still 10 of 16).

## Hostility decision (ADR-010 s6)
Primary: actor team actor+0x20 (field V by decompile of `actor_set_team` 0x55e6a0 / `actor_create`; that it is the scenario team enum: **H**). Second signal: character tag index actor+0x5c (**H**). Both must be in the mission's generated sets (same rule/data as the catalog counts);
salt, readability, scripted-kill flags all checked; every unknown = not counted, logged (`kc=<why>`, `team=`). Squad index is sent but not used (migration). Runtime `ai_allegiance` flips are not tracked (under-count, safe).

## Needs the in-game playtest
One H3 Normal run (Sierra 117 or Crows Nest) + one Legendary: `died ... kc=count` vs `kc=team|char` on grunts / brutes / Flood / marines / the Arbiter; do Elite allies show `team=3`; counted kills >= ~59% of the scan; `kind=unit_die` vs script deaths; ERASE lines (`worker=1`) around `ai_erase` scenes.
If `team` is not the enum nothing counts (visible, safe): fix the mask first.

## Open risks
- team enum / char index meaning are H, not R; zero counts is the failure mode (safe), a wrong-but-plausible team value is the unsafe one (the second signal and `kc=` logs narrow it).
- ERASE only from the AI erase worker is stricter than H2's "all erases" (QUESTIONS #11) and CE's hook; some squad-despawn callers may reach the worker (over-count only eases milestones). Deviation chosen because creation-failure / re-attach erases would count living actors.
- Flood forms made by transformation, scripted `unit_kill` of hostiles, co-op double kills: R. Legendary basis is the provisional rule. Data package: H3 ids are now frozen once released (append-only golden in `test_killsanity`).

## Gates
`-Fast`: all PASS (unit-tests, fingerprint, hook-symbols, hook-callers, offsets, command gates, h1-catalog, h3-catalog, generated 17 files, apworld-tests 380 OK). Full (no -Fast): all PASS, adds release-package, mod-build, native-tests. The release-package step passed (no dist lock).

## Release note (1.2.14)
A Halo 3 seed generated with kills (`h3_enabled` and `kill_milestone_interval > 0`) before 8.H3.K has no H3 kill locations; the same options now add them (all excluded / filler-only until the H3 kill playtest). Experimental seeds only: regenerate them, and a Universal Tracker slot passthrough of an old H3+kills seed regenerates differently from the real seed. Needs launcher 1.2.14.
