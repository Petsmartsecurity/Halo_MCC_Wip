# Halo 3: ODST (MCC) Archipelago design and scoping - step 8.ODST.0

Date 2026-11-24. Read-only on the MCC install (files opened `rb`/mmap read-only), no downloads, no network, nothing under `mcc-ap/`, `docs/PLAN.md`, `docs/QUESTIONS.md`
or other agents' files was edited. The Halo 3 reader `tools/h3/maplib.py` (other agent) is imported, not modified.
Confidence tags as in `h2-scoping.md`: **V** = verified by script/bytes on the installed files (query given), **P** = public source (cited file:line in
`upstream/`, GPL-3.0 read-only references, nothing copied), **H** = inferred from data shape, **R** = needs the running game, **U** = not looked at.
Build: `halo3odst.dll` 11,496,920 B, PE timestamp 1755378226, maps build string `May 16 2023 11:44:41` (= "ODST U8", P `upstream/Reclaimer/.../Common/Enums.cs:265`).
Artefacts: `data/odst/missions.json`, `data/odst/actors.json`, `tools/odst/{build_missions,enum_actors,dll_scope}.py`, `tests/test_odst_missions.py`.

## 1. Summary
- **ODST is the same engine family as Halo 3 and is far easier to read than Halo 2.** All 11 campaign maps are `daeh` v13, uncompressed, and open with `tools/h3/maplib.py`
  unchanged (V, 11/11 maps: tags, scenario, blocks, locale). Differences from Halo 3: header `+0xC` is 517 (H3: 514), build string, `stringid` index bits 17 (maplib docstring),
  a different `matg` locale offset is NOT needed (both use `matg+24`, P `Reclaimer.Blam/Blam/MccHalo3/CacheFileU6.cs:~100`). Same section-table layout (maplib auto-picks 1228/1244).
- **A "mission" is not one thing in ODST.** MCC lists 11 entries (V `Halo3ODST.json`): the cinematic drop, the **Mombasa Streets hub** (Rookie, night, open world), six
  **flashback levels** reached from hub beacons, two more Rookie levels, and the epilogue. The campaign graph is a hub-and-spoke, not a line (section 3).
- **The engine already keeps a persistent campaign-progress store ("gp_" variables) with exactly the things we need as checks** (V, strings in `halo3odst.dll` `.rdata`
  0x7d92d8..0x7d97xx and script calls in every map): `gp_<mission>_complete` per mission, `gp_<level>_terminal_NN_complete` x30 (the audio logs), `gp_current_scene`,
  plus script events `gp_notify_beacon_found(sc1x0)` x6 and `gp_notify_audio_log_accessed`. A few script-function hooks give base support without reverse engineering a
  mission-state structure (section 5).
- **Base support is shared with Halo 3 in everything except the hub rules.** The script-function table, evaluate stubs and `CreateGameEngine` export are the same shape (V
  section 7); no Halo 2 signature transfers (V, 14 of 14 miss). Do Halo 3 first or together; ODST-only work is the hub/flashback handling and ~8 extra script functions.
- **Minimum to make ODST playable in AP** = apworld ODST levels (9 pool missions) + observe-only DLL (load, `game_won`, level advance) + locking + completion checks
  (steps 8.ODST.4-6). Beacons, audio logs and mission segments are cheap add-ons on the same hooks. Kill checks follow H3's kill path (8.ODST.8+).

## 2. Install facts (V unless noted)
| Item | Value |
|---|---|
| Module | `<MCC>/halo3odst/halo3odst.dll`, exports `CreateDataAccess`, `CreateGameEngine`, `SetLibrarySettings` (H3 same three; H2 has two more), base 0x180000000, entry 0x65fdb0, SizeOfImage 0x4797000 |
| Sections (RVA/vsize) | `.text` 0x1000/0x74c18c, `.rdata` 0x74e000/0x190590, `.data` 0x8df000/0x3e509f4, `.pdata` 0x4730000, `_RDATA` 0x4773000, `.rsrc`, `.reloc` (`tools/odst/dll_scope.py`) |
| Campaign maps | `c100 h100 sc100 sc110 sc120 sc130 sc140 sc150 l200 l300 c200` in `halo3odst/maps/` (119 MB .. 462 MB each), plus `campaign.map`, `shared.map` (97 MB). `maplib` cannot open `campaign.map`/`shared.map` ("cannot locate the section table", harmless: they hold no scenario) |
| MCC order and ids | `data/BuiltInData/Halo3ODST.json` `CampaignMaps` (P-free, game data): 1 c100 4100 Prepare to Drop, 2 h100 5000 Mombasa Streets, 3 sc100 6100 Tayari Plaza, 4 sc110 6110 Uplift Reserve, 5 sc120 6120 Kizingo Boulevard, 6 sc130 6130 ONI Alpha Site, 7 sc140 6140 NMPD HQ, 8 sc150 6150 Kikowani Station, 9 l200 5200 Data Hive, 10 l300 5300 Coastal Highway, 11 c200 4200 Epilogue. NB the order is not file-name order and differs from play order |
| Firefight | `FirefightMaps` in the same JSON uses h100/sc100..sc140/l200/l300 with insertion points (no FF on c100, sc150, c200). Out of scope |
| Careerdb | `data/careerdb/*.xml` holds service-record/playlist data; no ODST mission list there (`missionplaylistdb.xml` not searched further: U) |
| Cache | magic `daeh`, version 13, header +8 = file size (uncompressed), +0xC = 517, scenario path at +0xE0 (`levels\atlas\h100\h100`; note path root is `atlas`, Halo 3 is `solo`), 0x4000-byte header (P `R/MccHalo3/CacheFileU6.cs:56`) |
| Layout source | `upstream/Assembly/src/Assembly/Plugins/ODSTMCC/scnr.xml` (squads :3719 0x6C B, squad groups :3712 0x28 B, zones :4306, scripts :4607 0x34 B, titles :4997 0x28 B, script expressions :5156 0x18 B, character palette :4476), `char.xml:12`, `bipd.xml:393` |
| Differences from Halo 3 | build year (ODST U8 vs H3 U14), `Halo3MCC` vs `ODSTMCC` plugin sets (scnr baseSize 0x7FC), stringid bits, scenario path root. Everything `maplib` needs is identical (V) |

## 3. What a "mission" is in ODST (V from scripts; R for the engine side)
Data: `data/odst/missions.json` (built by `tools/odst/build_missions.py`, golden test `tests/test_odst_missions.py`).

| n | code | MCC name | scnr sub type | squads | `game_won` calls | next-level args in scripts | named segments | notes |
|---|---|---|---|---|---|---|---|---|
| 1 | c100 | Prepare to Drop | cinematic | 0 | 1 | `game_level_advance "h100"` | 0 | no enemies; Rookie drop sequence |
| 2 | h100 | Mombasa Streets | **hub** | 369 | 2 | `game_level_advance "l200"` x2; 6 x `gp_notify_beacon_found` (sc100..sc150) | 18 | 29 of the 30 audio logs |
| 3 | sc100 | Tayari Plaza | scene | 231 | 2 | (none; ends with `end_mission` -> `game_won`) | 5 | Buck |
| 4 | sc110 | Uplift Reserve | scene | 283 | 2 | | 4 | Dutch |
| 5 | sc120 | Kizingo Boulevard | scene | 274 | 2 | | 5 | Mickey |
| 6 | sc130 | ONI Alpha Site | scene | 471 | 2 | | 4 | Dutch |
| 7 | sc140 | NMPD HQ | scene | 266 | 2 | | 8 | Romeo |
| 8 | sc150 | Kikowani Station | scene | 123 | 1 | | 4 | Buck |
| 9 | l200 | Data Hive | level | 127 | 2 | | 8 | Rookie; 1 audio log |
| 10 | l300 | Coastal Highway | level | 324 | 2 | `prepare_game_level "c200"` | 16 | Dutch/Rookie |
| 11 | c200 | Epilogue | cinematic | 14 | 1 | | 0 | short |
(squad/title counts from the scenario; character names in the title cards, e.g. "BUCK" / "Tayari Plaza" / "Immediately after drop", are the first three entries of each map's Cutscene Titles block,
English from the `matg` locale table.)

Findings that shape the design:
1. **Hub-and-spoke.** `h100` wakes six `scXXX_beacon_listen` scripts (one per flashback); each calls `pda_activate_beacon` and waits for the beacon device group
   `dg_beacon_scXXX` to reach 1.0 (V decompile via `tools/odst/` scratch decompiler, scripts `h100_beacon_activation`, `sc100_beacon_listen`). The hub is the only place
   the six flashbacks are entered in the normal campaign. When `h100`'s final beacon work is done, `l150_mission` calls `game_level_advance "l200"` (V).
2. **Flashbacks end with `end_mission` -> `game_won`** (V, `end_mission` in every sc map). There is no scripted return to the hub: the engine (the large ODST-only `game_won`
   handler, section 7) picks the next map from the progress store. How a flashback returns to the hub and what `game_won` writes is **R/needs Ghidra** (8.ODST.2).
3. **Progress store.** Scripts read and write named booleans/integers: `gp_boolean_set 'gp_sc100_complete' true`, `gp_integer_set 'gp_current_scene' 100`,
   `gp_boolean_get 'gp_c100_complete'` (V, `test_scXXX_complete` scripts). `h100_beacon_activation` wakes a beacon only while that level's `gp_scXXX_complete` is false
   and gates beacons 3..6 on earlier scenes; `gp_h100_from_mainmenu` is the MCC mission-select flag (V). The DLL holds the full name table (V: 47 `gp_*_complete` names,
   incl. `gp_tr_*` tutorial flags and 30 terminal flags).
4. **Audio logs.** 30 in total (V): 29 `arg_scXXX_NN` scripts in the hub (sc110..sc150) + `arg_l200_01` in Data Hive; the DLL's flags are `gp_sc110_terminal_01..06_complete` ...
   `gp_sc150_terminal_01..05_complete`, `gp_l200_terminal_01_complete` (24 + 5 + 1 = 30). The in-game event is `gp_notify_audio_log_accessed` (hub script, variable argument).
5. **Chapter analogue.** ODST has no chapter cards; the nearest stable, named, ordered progress markers are `data_mine_set_mission_segment("name")` calls (V, 72 distinct names
   over 9 missions, in `missions.json` `mission_segments`; e.g. sc100 `sc100_01_enc_training01`..`_05`, hub `l100_000_intro` .. `l100_040_beacon_room`, `h100_post_sc100..150`). The title cards
   ("New INTEL data!", "Cooperative Checkpoint Unlocked") are generic and not used. R: confirm the function still runs in MCC (the table entry exists, V).
6. **Skulls.** `skulls.py` already has `_ODST` and `_ODSTNS=[]`. No skull pickup object or script exists in any ODST campaign map (V by tag-name search: no `skull` scenery/weapon/equipment tags,
   only UI assets); how ODST skulls are earned in MCC is not in the maps (U). Out of the first release, as for H2.

## 4. Archipelago design for ODST
Follows ADR-004 (H2) wherever the engine allows; deviations are marked.

### 4.1 Mission granularity and pool (proposal D1)
- **Mission = one MCC menu entry**, numbered 1..11 in MCC order, `B = 500000 + 1000*n` (ID scheme `constants.py` game digit 5; `B` is both the `<mission> Access` item and the `<mission> Complete` location).
- **Cinematics are not in the pool** (like The Heretic, ADR-004 decision 2): n=1 Prepare to Drop (0 squads, nothing to do) and n=11 Epilogue (cutscene bookend) are always playable, no
  Access item, no checks, n reserved. **Pool = 9 missions**: Mombasa Streets, the six flashbacks, Data Hive, Coastal Highway.
- **Final mission**: option `odst_enabled` (default off), `odst_final_mission` (default **Coastal Highway**, or random of the 9); same rule as CE/H2: it opens once every other pool
  mission is complete; with several games on, the goal needs every enabled game's final mission. Starting mission is drawn from all enabled games' non-final missions (existing code).
- **Names** in the apworld: `Prepare to Drop` etc. as in `missions.json` (must not contain "Access", "Skull", "Complete": `create_item_with_data` parses names, checked by the H2 generator; ODST names are clean).

### 4.2 Locks when the hub is open-world (proposal D2) - the real risk
The hub is itself one mission, but it contains the doors to six others. Three layers, strongest first; only the first is required for correctness:
1. **Mission-load gate** (same as CE/H2): on map load of a locked mission, send `MISSION_LOAD`, quit to menu (CE fallback). Works for mission-select starts. For a flashback entered from the hub
   this ejects the player from the hub run, which is acceptable only as a last resort (R: what the engine does after a forced return from a half-played hub).
2. **Beacon veto (soft lock, preferred)**: hook `pda_activate_beacon` (script-function evaluate; V present, ODST-only) and do nothing for a locked mission's beacon (flag `fl_beacon_scXXX`, first argument
   after the player is the cutscene-flag index 1..6 = sc100..sc150, V args in `missions.json` derivation). The beacon never lights, so `scXXX_beacon_listen` never completes. Locked flashbacks then simply cannot be
   entered from the hub. Hypothesis (H): the beacon markers are purely this call. Needs Ghidra + a runtime check.
3. **Level-advance veto**: hook `game_level_advance`/`game_level_prepare`/`prepare_game_level` (V present, ODST-only) for hub->`l200` and `l300`->`c200`, and for the scene transition `game_level_advance(scene_name)`.
   Refuse (or redirect to the hub) when the target is locked. R.
Also possible and attractive: **write the progress store** (`gp_scXXX_complete`) so the hub's own logic treats a mission as already done/not yet available. Hypothesis (H, needs the `gp_boolean_get/set` storage
located in Ghidra): it would make locks look native, but it also risks corrupting the player's real campaign progress and the data-mine/achievement paths; keep read-only (observe) first.
- Flashback order in the hub is not free in vanilla: beacons 3..6 require earlier scenes (`gp_current_scene` 110/120/130/140, `should_beacon_be_active`, V). AP access items must not be able to deadlock this:
  a flashback whose Access item is held but whose hub prerequisites are not met would be unreachable from the hub, though still reachable from MCC mission select. Logic should therefore treat **mission select as the
  entry** (region `Menu -> mission`, as for CE/H2), and the hub order only as a convenience; this is exactly how `gp_h100_from_mainmenu` is set (V name), but R: does a mission-select start of sc130 skip the prerequisites.

### 4.3 Completion
- **Mission complete** = the engine's `game_won` for that map (all 11 maps call it, V). For the hub the normal exit is `game_level_advance "l200"`, not `game_won` (the hub's two `game_won` calls are in
  Firefight `survival_end_game` and the shared `end_mission`, V), so **Mombasa Streets Complete = `game_level_advance("l200")` fired from h100** (H; alternatively the progress flag `gp_h100_complete`, V name present). R.
- Data Hive completes via `game_won`; Coastal Highway via `prepare_game_level "c200"` then `game_won` (V).

### 4.4 Location types (first-release scope proposal D3)
| Type | Source | Count | ID |
|---|---|---|---|
| Mission complete | `game_won` / hub advance | 9 | `B` |
| Beacon found | `gp_notify_beacon_found(scXXX)` in h100 | 6 (V) | `B_hub + 800 + k`, k = 1..6 in beacon order |
| Audio log | `gp_notify_audio_log_accessed` / terminal flags | 30 (V; hub 29, Data Hive 1) | hub `B + 810/820/830 + j`, Data Hive `B_l200 + 810` |
| Mission segment ("chapter") | `data_mine_set_mission_segment` | 72 over 9 missions (V; hub 18, l300 16 exceed one type block of 9) | type 01 k=1..9, overflow type 84 k=0..9 |
Type numbers 80..89 are proposed as ODST-only so they cannot collide with upstream's future types (01 chapter, 02 skull are used; 03+ unknown); ID shape `5 MM TT N` is kept. Segment order (k) must be hand-frozen
like H2's `K_ORDER` (QA 8.H2.6 M3) at first release: it is generated today in script-expression order, which is NOT frozen. Items: access item per pool mission (`B`), no skull items yet.
Total base locations 9 + 6 + 30 + 72 = 117; the apworld location count stays small and kill checks are a separate option block (ADR-001 section 3).

### 4.5 Kill-check ID block (ADR-001 formula, game = 5)
`id = 1_000_000_000 + 5*10_000_000 + (100 + mission_no)*10_000 + k`, k = 1..9999, mission_no = n (1..11) -> range 1,051,010,001 .. 1,051,119,999 (fits int32; no overlap with CE game 1 or H2/H3 digits).
Needed generalisation: `kill_ids.py` validates mission_no 1..10 and `GAME_CE`; it needs a per-game range (shared with H2/H3 work). The launcher mirror `kill_tracker.h MilestoneId` likewise.
Species-first-kill and squad/encounter ids reuse the ADR-001 types per game.

### 4.6 Options (YAML)
`odst_enabled` (off), `odst_final_mission`, plus the shared kill options later. Slot data additions (launcher): `odst_final_mission` (string like `final_mission`, `""` = off).
The 8.H2.6 M1 lesson applies: an ODST seed must not be generated for play until the launcher keys the goal per game (ADR-004 consequences), otherwise a CE-only launcher misreads the final mission.

## 5. Hook strategy (what base support needs from `halo3odst.dll`)
Everything below is a script-function evaluate target or the function behind it (V names/RVAs in section 7). Almost all events arrive through the script VM, which is stable across MCC builds
(only RVAs move), so signatures anchor on the impl functions the evaluate stubs call (like H2's `cinematic_set_title_impl`).
| Need | Mechanism | Shared with H3? |
|---|---|---|
| Mission load (which map, difficulty) | cache header loader (`cmp [rcx],'daeh'` appears once in halo3odst.dll, V 0x1a0005, and once in halo3.dll, V 0x171509) or `game_start_for_map`-like function; mission code = header name | H3 yes (same code), re-derive RVA |
| Mission complete | `game_won` evaluate 0x2267d4 -> large ODST `game_won` handler; hub uses `game_level_advance "l200"` | handler differs (ODST-only); H3's simple one is a stub that calls `game_won_impl` |
| Next level / hub switch | `game_level_advance` 0x2267ac, `game_level_prepare` 0x22ba68, `prepare_game_level` 0x22ba90 (ODST only; absent in halo3.dll, V) | ODST-only |
| Beacon found | `gp_notify_beacon_found` 0x22b8c0 | ODST-only |
| Audio log | `gp_notify_audio_log_accessed` 0x22b8e8 | ODST-only |
| Mission segment | `data_mine_set_mission_segment` 0x229004 (H3 has it too, 0x1f501c) | yes |
| Shell command to quit to menu | `CreateGameEngine` vtable slots 3/9 (shell message / string command) | H3 yes; layout unconfirmed (R) |
| Mission-select UI lock | UE4 screen in `MCC-Win64-Shipping.exe` (B10); ODST list has 11 rows | shared mechanism, per-game screen |
Nothing in this table touches `easyanticheat/`; the EAC-off workflow of CE applies.

## 6. Kill-side facts from the data (actors.json)
`data/odst/actors.json` (golden: regenerate with `tools/odst/enum_actors.py --check`). Per map: squad groups, squads, per-squad character list, resolved team (squad team or character -> unit -> default team),
actor counts per difficulty (cells normal count + single locations; flags 0 = all difficulties, U), hostile/friendly class.
- Squads are **never "Initially Placed"** (flag bit 4 clear on all 2,420 ODST squads, V): every ODST squad is placed by `ai_place`-style scripts, like H3. The CE "starting location count" identity does not apply; (map, squad index/name)
  with telemetry reachability is the first hypothesis (as in `h2-scoping.md` section 6).
- Teams: nearly all enemy characters resolve to unit default team **`prophet` (7)**, Engineers to `covenant` (3), marines/police `human`. 3 palette entries have no unit (Flood infection form etc.).
  The player-vs-team hostility table is not read (U); treat Covenant/Prophet as hostile, Human/Player as friendly. A few stray `flood` squads exist in the palette of sc100..sc140/l300 (1-6 per map): data left from Halo 3, probably never placed (U).
- Normal-difficulty hostile actor counts (sum over cells; an upper bound, many squads are alternates): h100 1,603; sc100 859; sc110 999; sc120 1,132; sc130 1,820; sc140 1,025; sc150 327; l200 461; l300 1,203; c200 17.
  Species (single-character squads, normal): Grunt 711 (+heavy 463, ultra 320), Brute 309 (+stalker 137, pilot 86, jump-pack 65, captain 27, chieftain 11, bodyguard 4), Jackal 172 (+sniper 158), Drone ("bugger") 68 + pupa 48,
  Engineer 128, Hunter 10, Scarab 4.
- **Hub caveat (R):** `h100` has 369 squads placed by encounter scripts (`h100_enc_*`, `enc_l150_*`, night patrols). Whether the hub respawns or re-places squads (so a kill check could be farmed or unreachable) needs telemetry; plan a cap / exclusion rule.
- Engineers are non-aggressive and killable (Covenant side): count them as hostile for kill credit unless telemetry shows they behave like H3 Huragok (U).

## 7. `halo3odst.dll` static scoping (V, `tools/odst/dll_scope.py`)
Script function table entry (same format as halo2.dll/halo3.dll): `[u64 return type][name*][0][parser][evaluate fn][0][0][arg descriptor]`, name pointer at entry+8, evaluate at entry+0x20.
Parser: ODST 0x2143b0 (all entries), H3 0x1e1bac. Evaluate RVAs (ODST | H3):
| Function | table entry (rdata RVA) | ODST evaluate | H3 evaluate |
|---|---|---|---|
| game_won | 0x82aef8 | 0x2267d4 | 0x1f2f7c |
| game_lost | 0x82aea8 | 0x226950 | 0x1f2f98 |
| ai_kill / ai_kill_silent | 0x835e08 / 0x835be8 | 0x21a21c / 0x21a248 | 0x1e71f0 / 0x1e721c |
| ai_erase / ai_erase_all | 0x835b98 / 0x835cd8 | 0x21a274 / 0x21a29c | 0x1e7248 / 0x1e7270 |
| ai_place | 0x836088, 0x8361c8 | 0x219dc4 | 0x1e7050 |
| ai_living_count | 0x834f88 | 0x21ad7c | 0x1e7cc4 |
| unit_kill | 0x838568 | 0x217b58 | 0x1e4d94 |
| object_destroy | 0x83b348 | 0x215578 | 0x1e2d58 |
| cinematic_set_title | 0x82bde8 | 0x225b04 | 0x1f20d4 |
| data_mine_set_mission_segment | 0x8258a8 | 0x229004 | 0x1f501c |
| game_insertion_point_unlock | 0x82ace8 | 0x226a7c | 0x1f30a0 |
| game_level_advance | 0x82b138 | 0x2267ac | absent |
| game_level_prepare / prepare_game_level | 0x820f78 / 0x820f28 | 0x22ba68 / 0x22ba90 | absent |
| gp_notify_beacon_found | 0x8210b8 | 0x22b8c0 | absent |
| gp_notify_audio_log_accessed | 0x821068 | 0x22b8e8 | absent |
| pda_activate_beacon (2 overloads) | 0x820c68, 0x820ed8 | 0x22bb30 | absent |
| player_check_for_location_achievement | 0x8219d8 | 0x22b3f8 | absent |
| achievement_grant_to_player / game_award_level_complete_achievements | 0x82add8 / 0x821a28 | 0x226ad4 / 0x22b3dc | 0x1f317c / 0x1f7440 |
Do the Halo 3 findings transfer? (V by byte compare of the evaluate stubs, scratch `cmp.py`):
- **Stubs: yes.** ai_kill, ai_erase, ai_place, ai_living_count, unit_kill, object_destroy, cinematic_set_title: 31-34 of the first 40 bytes identical to halo3.dll; only the rel32 call target differs
  (`40 53 48 83 EC 20 8B DA E8 rel32 48 85 C0 74 ..`). `game_lost` 16/40. The shape is the same as halo2.dll's (`h2-scoping.md` 4.3).
- **`game_won`: no.** ODST's evaluate is a different, larger function (prologue saves rbx/rsi/rdi/r14 and takes a 0x140-byte frame): this is the campaign progression handler (H: writes the progress store,
  chooses the next map). It is the single most important function for ODST base support (8.ODST.2).
- **Signatures: no.** The 14 H2 signatures of `h2-base-hooks.md` section 7 all miss on both halo3.dll and halo3odst.dll (V, scratch `t15.py`); the other agent's H3 signature doc did not exist at the time of writing, so
  no H3 signature could be replayed. When it lands, run `tools/shared/sigscan.py` on halo3odst.dll with each and record hit/miss in 8.ODST.2.
- **One cross-game anchor:** the cache-header magic compare `cmp dword [rcx],'daeh'` (`81 39 64 61 65 68`) is unique in both DLLs (ODST 0x1a0005, H3 0x171509), the likely cache loader (H, cf. H2's `cache_file_load_finish`).
Ghidra: `re-projects/odst` analysed (4 min, exit 0). First decompile (V, `ghidra_query.ps1 -Name odst -Program halo3odst.dll -Script Decompile.java -ScriptArgs 0x2267d4,0x2267ac`):
- `game_won` evaluate 0x2267d4 (378 B) is itself the handler, not a thin stub: it sets a flag in the per-thread game state (+0xfb04), branches on a mode byte at state+0x10 (1 = campaign path: several
  helpers 0x10b170, 0x15a66c, 0x157b00, 0x15cc7c with a global at 0xab39e0), then calls the shared script-return helper 0x123b68. The progression logic lives in the helpers (8.ODST.2 to follow them).
- `game_level_advance` evaluate 0x2267ac (40 B): resolves the argument with 0x124910 and calls `FUN_18010b560(value)` (the level-advance impl, H), then 0x123b68. That impl is the hook/veto point for 4.2 layer 3.
## 8. Step table (Phase 8 ODST), tier T1 = gates + diff read, T2 = + Opus QA
S = shared with Halo 3 (do H3 first or together; ODST only adds the delta), O = ODST-only. "Base" = needed for a playable ODST seed, "Kill" = kill checks.
| Id | Step | Done when (scripted) | S/O | Tier | Layer |
|---|---|---|---|---|---|
| 8.ODST.0 | Scoping, data pass, this doc | files exist; `tests/test_odst_missions.py`; gates pass | O | T1 | - |
| 8.ODST.1 | Decisions D1-D5 (section 9) + ADR-005 (ODST base support) | ADR accepted; QUESTIONS rows answered | O | T1 | Base |
| 8.ODST.2 | Ghidra static RE of halo3odst.dll: `game_won` handler, `game_level_advance`/prepare, `gp_boolean_get/set` storage, `pda_activate_beacon`, `gp_notify_*`, segment impl, cache-header loader, engine vtable; `docs/research/odst-base-hooks.md` with signatures unique via sigscan | each cited line reproducible with `ghidra_query.ps1`; signatures hit once | S (loader, vtable, segment impl) + O (rest) | T2 | Base |
| 8.ODST.3 | apworld: generalise per-game tables if H3 has not already (levels/items/rules/options keyed by a games registry); `tools/odst/gen_apworld_missions.py` -> `data/odst_location_data.py` (+`--check` gate), frozen id table test, `odst_enabled`/`odst_final_mission` | `run-ap-tests` + new ODST generation tests; id uniqueness vs CE/H2/H3; CE-only seeds unchanged | S (refactor) + O (data) | T2 | Base |
| 8.ODST.4 | Launcher + DLL multi-game: ODST mission code table (11 codes), per-game goal flag, pipe messages carry the game by code (ADR-004 decision 7; ODST codes `h100`, `sc1x0`, `l200` do not collide with CE `a10` or H2 `03a_...`) | native tests + pipe parser tests; `mod-build` gate; fixes the 8.H2.6 M1 class of bug for ODST | S | T2 | Base |
| 8.ODST.5 | Observe-only ODST build: log mission load, `game_won`, level advance, beacons, audio logs, segments, `gp_*` writes; no quit/lock/check | hook-pattern gate unique; user session checklist in `docs/PLAYTEST.md` | S (framework) + O (hooks) | T2 | Base |
| 8.ODST.6 | After the session: turn on locking (4.2 layers 1 then 2/3) and completion/beacon/audio-log/segment checks; freeze segment k table | gates + QA; user playtest | O | T2 | Base |
| 8.ODST.7 | Mission-select UI lock for the ODST list (11 rows) | pattern gate; playtest | S (mechanism) | T2 | Base (optional) |
| 8.ODST.8 | Kill hook for the H3 engine family (`actor_died` etc.), then ODST layout constants and the hub cap rule; telemetry mode | pattern unique; synthetic-log replay test | S then O | T2 | Kill |
| 8.ODST.9 | User telemetry playthroughs (hub first), `reachability` | every catalog row seen/not_seen/excluded | O | T1 | Kill |
| 8.ODST.10 | Catalog + identity ADR + `kill_ids` per-game generalisation (game 5) + apworld/launcher kill tables | catalog gate; id-agreement test | S + O | T2 | Kill |
| 8.ODST.11 | QA of the whole ODST diff + regression (CE, H2, H3) | Opus QA 0 blockers | - | T2 | - |
**Minimum playable ODST (base support) = 8.ODST.1 -> .6** (7 optional). 8.ODST.3/.4/.5 are almost entirely the same work as H3's; if Halo 3 base support lands first they shrink to data tables and the ~8 ODST-only hooks.
Recommended order: H3 8.H3.x base steps and 8.ODST.2 in parallel (both static, no game), decisions, then 3-6.

## 9. Proposed questions for the user (not recorded in QUESTIONS.md; yours to add)
Only real choices; each has a default.
- **D1 Pool.** Exclude the two cinematic entries (Prepare to Drop, Epilogue) from the pool as always-open, check-less missions (like The Heretic); pool = 9. Default: yes.
- **D2 Hub locking.** Lock flashbacks at mission-load (CE-style fallback) first and add the hub beacon/level-advance vetoes after the observe-only session. Default: yes (vetoes only if the session confirms the beacon call is the whole beacon).
- **D3 First-release checks.** Mission complete (9) + beacons (6) + audio logs (30) + mission segments (72, 9 per type block + overflow type). Default: all four; segments are the weakest (telemetry function).
- **D4 Final mission.** Default Coastal Highway (or random among the 9); Epilogue plays after it unchecked. Default: Coastal Highway.
- **D5 Order with Halo 3.** Build Halo 3 base support first and ODST on top (shared refactor, one launcher change). Default: H3 first.
- (Not a decision) ODST skulls and Firefight: out of scope for the first release.

## 10. Risks
1. **Return path of flashbacks is engine-driven and unread** (`game_won` handler); the hub veto designs rest on it. Mitigation: 8.ODST.2 plus the observe-only session.
2. **The progress store persists** (saves/mission select): reading it is safe, writing it may corrupt a real campaign. Observe-first.
3. **Segments are not guaranteed to fire in MCC** (a telemetry function); beacons/audio logs/`game_won` are gameplay-critical and far safer.
4. **Hub kills** (369 script-placed squads, 1,603 hostile actors on Normal) may repeat or be unreachable; cap/exclude after telemetry.
5. **Upstream ID drift:** types 80..89 and game digit 5 are ours; upstream's refactor ("1.3.0 multiple games") may allocate differently. Same stance as ADR-004.
6. **Licensing:** Assembly/Reclaimer are GPL-3.0, read as references only; the scenario offsets above are data cited by file:line; no code was copied.
7. **`maplib` limits:** `campaign.map`/`shared.map` do not open (section table), irrelevant for campaign data but relevant if shared tags (e.g. character/unit defaults) are ever needed from `shared.map`.
