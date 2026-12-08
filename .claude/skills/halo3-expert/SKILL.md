---
name: halo3-expert
description: Halo 3 (MCC) engine and data expert for the halo-ap killsanity fork. Use for anything about halo3/halo3.dll, its cache files in halo3/maps, its AI placement data (squads, spawn points), runtime AI tables, kill-detection hooks, and porting Halo CE killsanity techniques to Halo 3. Not yet supported by the MCC-AP mod itself.
---

# Halo 3 expert

Status (2026-12-06): **base support + mission locking built and playtested (B3 PASSED 2026-12-03); DeathLink built (DL5c, not
yet playtested).** apworld row exists (experimental, `h3_enabled`, needs `HALOAP_EXPERIMENTAL=1` to generate). Kill checks (milestones only,
experimental, built 2026-12-07, ADR-010, NOT playtested); effects/skulls for H3 not started. Older history below (8.H3.0/1 scoping) is still accurate for offsets. Read first:
`docs/research/h3-scoping.md`, `h3-kill-path.md`, `h3-base-hooks.md`, `docs/decisions/ADR-007-h3-odst-base-support.md`,
`docs/stage-reports/phase8-h3-*.md`, `playtest-2026-12-03-h3-locking.md`, `dl5c-halo3-odst.md`.

## Current state (2026-12-06)
- Observer `mcc-ap/HaloAP_DLL/hooks/h3_observe.cpp` on the shared gen3 layer (`gen3_lock_logic.h`, `gen3_post.*`,
  `module_observer*`), shared with ODST (`../halo3odst-expert`).
- **Locking**: hook on `change_immediate` 0x12e6d8; a locked mission returns NULL = MCC refuses the load (user saw "Crow's Nest did
  not start", which is correct). After a win the game goes back to the menu (decision D9) instead of auto-advancing into a locked map.
- **Completion** = `game_won` (HS evaluate path, passes hook-callers). Every hook passes `tools/shared/check_hook_callers.py`
  (the R10 lesson, see `../haloreach-expert`).
- **DeathLink**: send = `unit_die` 0x354f70 pre-hook (player unit, scripted-kill flag guard); receive = self-checking HS line
  posted via the gen3 post channel (engine vtable slot 9). Cutscenes are invisible on gen3 (#32a).
- **Kill checks (8.H3.K, ADR-010, built not playtested)**: DLL `h3_observe.cpp` sends `KILL:` / `ERASE:` lines with `game=3`
  (rules `hooks/gen3_kill_logic.h`, table `shared/h3_hostile.h`): actor team actor+0x20 (V field, H meaning) AND character tag index actor+0x5c
  (H) must be hostile for the mission; KILL only from the verified `unit_die` call with unscripted kill flags; ERASE only from the AI erase worker
  0x560aa8 (call +0x47). Everything unknown = not counted. Basis = scan basis (70%). Check the `kc=` / `team=` fields of the `died` / `erase` log lines.
- MCC menu label exactly `HALO 3`. Hide-locked-missions (8.UI): H3 list logs `0 allocs` in the CE allocator filter, so H3 needs
  its own row-builder research.
- apworld ids: game digit 3 (`mcc-ap/apworld/halo_mcc/data/halo3_location_data.py`).

## Verified (2026-11-21, read-only survey of the install)
- Module: `<MCC>/halo3/halo3.dll`; maps in `<MCC>/halo3/maps` (header magic `daeh`, u32 at +4 = 13; meaning per game unverified).
- Campaign maps present: 005_intro, 010_jungle, 020_base, 030_outskirts, 040_voi, 050_floodvoi, 070_waste, 100_citadel, 110_hc, 120_halo, 130_epilogue
- Baseline hash in `data/build_fingerprint.json`.

## Verified 2026-11-24 (8.H3.0, offline; `tools/h3/*`, `tests/test_h3_*.py`, data in `data/halo3/`)
- Maps: `daeh` v13, 16 KiB header, **uncompressed** (file size == header +8), tag data in place (mmap, up to 593 MB). 11 campaign maps; MCC order from `data/BuiltInData/Halo3.json` (005_intro Arrival ... 130_epilogue). `campaign.map`/`shared.map` have another header layout (reader refuses). ODST maps open with `H3Map(path, index_bits=17)`.
- Reader `tools/h3/maplib.py` (thin wrapper over `tools/shared/gen3_maplib.py` since 8.REACH.1; Reach = `tools/reach/maplib.py`; script walk/locale in `tools/shared/scnr_script_walk.py`, mission helpers in `missions_common.py`): virtual address -> file offset = ptr - virtualBase + (section2 addr + sectionOffset[2]); tag entry `{i16 class,i16 salt,u32 ptr>>2}`; block 12 B `{count, ptr>>2, 4}`; tag ref 16 B `{4CC,0,0,id}` (index = id & 0xFFFF); stringid = ns<<16|index with namespace starts from header +0x40/+0x44. Source upstream/Reclaimer MccHalo3/CacheFileU6.cs.
- scnr (Assembly Halo3MCC): squad groups +0x378 (0x28 B), squads +0x384 (0x40 B), zones +0x390, character palette +0x3A8, vehicle palette +0xF0, cutscene titles +0x440 (0x28 B), scripts +0x3EC (0x34 B), script expressions +0x49C (0x18 B), script strings dataref +0x3D8 (ptr>>2 at +0xC).
  A squad has FIRE TEAMS (+0x30, 0x60 B) with place-on flags, ONE normal difficulty count (+4), char idx (+8), and the starting locations block (+0x54, 0x88 B, place-on flags per difficulty). 1,769 squads / 2,111 fire teams / 5,987 locations. Other difficulties' counts are not in the scenario (U).
- Hostility: from the `mission_*` startup script's `ai_allegiance` calls (covenant = Arbiter's elites is allied in most missions; outskirts only human). Default unit teams: grunts/jackals/brutes prophet(7), elites/Arbiter covenant(3), flood 4. Details/doubts in h3-scoping section 3.
- Chapters: scenario cutscene titles named `title_N` + English text from the map's matg locale (matg+24, section-3 addresses); 24 chapters over 9 maps (e.g. "Walk It Off"); `obj_N` titles are objectives.
- halo3.dll: script table `[ret][name*][0][parser 0x1e1bac][evaluate]`; `actor_died` 0x560bfc (called by `unit_die` 0x354f70 and the ai_kill actor path 0x560b2c), `actor_delete(actor, died)` 0x55f2f0, erase = died 0; arrays via thread-local storage (actor stride 0xaa0, squad 0xb0); `game_won` impl 0xf053c; `cinematic_set_title` impl 0x189114. Unique signatures in h3-kill-path section 5. No level strings and no `OnSkullClaimed` in the dll.

## Verified 2026-11-24 (8.H3.1, `docs/research/h3-base-hooks.md`)
- Load funnel: `main_game_start` 0x12f778 (callers: load ret 0x12ea63, map reset ret 0x12e487); `game_options` +0x3c campaign 1, +0x40 MCC map id 3005..3130, +0x44 path, +0x15c difficulty; engine object = halo1 layout (slots 3 0xb3e8, 9 0xbf68); 26 signatures in `data/halo3/h3_base_hooks.json`.

## Hypotheses to test first (unverified)
- (unverified) Scripts place many squads dynamically (ai_place); reachability needs telemetry.
- No hook pattern from halo1.dll transfers; each must be re-found in this module and pass check_hooks.

## How to start (when the plan reaches this game)
1. (done 8.H3.0) cache reader `tools/h3/maplib.py`, actors `data/halo3/actors.json`, missions `data/halo3/missions.json`.
2. Next (8.H3.1-2): `h3_symbols.py` gate, find mission load / mission name / difficulty / actor squad-and-location identity; then ADR for H3 base support.

## Peers
`../halo-ap-orchestrator/ROSTER.md`. Lessons in `LESSONS.md`.
