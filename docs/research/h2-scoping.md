# Halo 2 (MCC) scoping research - step 8.H2.0

Date 2026-11-21. Read-only: no mod changes, no downloads, MCC install opened `rb` only (game was running, not touched).
Build: halo2.dll sha256 `de65b4f4...1946`, size 15,807,960 (`data/build_fingerprint.json`), build tag 2025.08.16.178512.1.
Confidence tags: **V** = verified by script/bytes on the installed files, **P** = public source (cited), **E** = empirical
(structure matches on all 15 maps but no public definition read), **U** = unverified.
Scratch scripts (not in repo): `<scratchpad>/h2img.py` (decompress), `h2tags.py` (tag index), `dll*.py` (PE/strings).

## 1. Summary
- **H2 is a two-project job.** The upstream mod has zero H2 support (all hooks, item/location tables and slot_data are CE-only; only the
  ID scheme and skull list reserve H2). Kill checks need (A) H2 base support first (mission load/complete/chapter hooks, mission
  unlock gating, apworld regions/items) and (B) the kill side. Phase 8 decision "who does A" is now unavoidable for H2.
- **H2 MCC maps are readable offline.** Every campaign map is `daeh` v13, a 0x380-byte header, then 256 KiB zlib chunks, then a chunk table
  at EOF (V). After decompression the tag index and tag names are plain (V, 15/15 maps reconstruct to exactly the size in header +8).
- **The scenario tag is readable with no external definitions for our purpose (E).** `scnr` reflexives are `{count,u32 offset}`; squad groups
  (+0x158, 36 B), squads (+0x160, 116 B) and zones (+0x168, 56 B) sit at the same scenario offsets in all 15 maps with valid names:
  1,807 squads, 612 squad groups, 301 zones campaign-wide (not yet filtered to hostile). Full field layouts still need a public/H2EK source.
- **halo2.dll has the same script-function table shape as CE** (V): `ai_kill`, `ai_living_count`, `ai_erase`, `unit_kill`, `game_won`,
  `object_destroy`, `cinematic_set_title` all present with evaluate-function RVAs (table below). Exports match halo1.dll (`CreateGameEngine`).
  Runtime AI arrays / death function have not been located (needs Ghidra, ~11+ min analysis, step 8.H2.4).
- **Identity hypothesis:** (mission, squad index) again, optionally keyed by squad name (names are unique-looking, e.g. `e1_mars_inf0`);
  H2 has `squad groups` as a parent and no "encounter" level. Whether H2 picks a random subset of starting locations like CE is U.

## 2. Task 1 - Base-support work list (upstream CE inventory)
Upstream paths are under `upstream/MCC-AP/`; the fork `mcc-ap/` differs only by killsanity additions (below). G = game-agnostic (reusable
as is), P = parameterisable (same logic, new constants/patterns), C = CE-only (needs an H2-specific implementation).

| # | Piece | What it does | Where | Class | H2 work |
|---|---|---|---|---|---|
| B1 | Module wait / monitor loop | waits for `halo1.dll`, installs hooks, polls every 2 s for module reload and engine-object change, reinstalls | HaloAP_DLL/dllmain.cpp:59-98 (Install/Uninstall), :385-404, :419-470 | P | add `halo2.dll` module path; run H1 and H2 hook sets per loaded module (MCC loads one game DLL at a time - U) |
| B2 | `mission_complete` hook | pattern for `game_won` victory handler (31 B prologue), reads current mission name from fixed RVA `kCurrentMissionNameOffset=0x1BE9C80`, sends `MISSION_COMPLETE: <code>`, sets quit flag | hooks/mission_complete.cpp:13-18, :36-39, :61 | C | new signature for H2 `game_won` (eval fn RVA 0x7899b0, see 4.3) + find H2 current-scenario string (no hard-coded RVA; derive from a pattern) |
| B3 | `mission_load` hook | pattern for BeginMissionLoad (`40 55 56 57 41 54...B8 50 12 00 00 E8`), 5-arg fn, parses `levels\<code>\` , sets in-mission, queues quit if locked, sends `MISSION_LOAD: path='..'` | hooks/mission_load.cpp:18-19 (pattern), :23-32 (code->index table), :75-105 | C | find H2 equivalent; H2 path form is `scenarios\solo\<code>\<code>` (V: strings at halo2.dll .rdata 0xb15700.., 0xb16da8 ..); new code->index table (15 maps, 0..14) |
| B4 | `mission_id_lookup` hook | pattern `40 53 48 83 EC 20 4C 8B 05 ...`, maps path to mission id (logging only; send is commented out) | hooks/mission_id_lookup.cpp:11-12 | C (optional) | can be dropped for H2 |
| B5 | `chapter_title` hook | pattern on `cinematic_set_title(u16 idx, float)`, sends `CHAPTER:<idx>` | hooks/chapter_title.cpp:11-12, :18-26 | C | H2 string exists (`cinematic_set_title` @ .rdata 0xb2a108); locate eval fn from table; map title index per mission (H2 has far fewer titled chapters per mission - U) |
| B6 | `shell_level_load` vtable hook | `CreateGameEngine` export -> scan 1024 B for last `mov [rip+d32],r64` -> engine global -> vtable[9] = level-load fn (logging; also exposes `GetEngineObject()`) | hooks/shell_level_load.cpp:108-166 | P | H2 DLL exports `CreateGameEngine` (V); slot indices unverified (U), re-derive |
| B7 | `shell_command` vtable hook (slot 3) | on `g_quitAfterComplete` / `g_quitLockedMission` replaces the next shell command with pause(0)/teardown(0xD)/resume(1) to return to menu; sets in-mission | hooks/shell_command.cpp:93-129, :35-68 | P | same mechanism if H2 engine object has the same vtable layout (U); message ids need H2 verification |
| B8 | `skull` hook (`OnSkullClaimed`) | finds the string `OnSkullClaimed(` then the handler via LEA, hooks it, maps skull id -> location id (16 entries), sends `LOCATION_CHECKED` | hooks/skull_hook.cpp:250-340, :92-93 | C | string `OnSkullClaimed` is NOT in halo2.dll (V, 0 hits); H2 skull pickup (terminal/skull in-world) mechanism unknown (U). Skull checks can be left out of the first H2 release |
| B9 | Skull forcing bitmask | pointer chain to MCC's global skull bitmask (lobby only), `ApplyForcedSkulls` each tick | hooks/skull_hook.cpp:25-90, :122-134, :470 | G (MCC-wide bitmap per `data/skulls.py` header) / C for bit values | H2A skull bits already listed in apworld `skulls.py` (`_H2A`); needs bit values; optional for first H2 release |
| B10 | Mission-select UI block (UE4) | patterns in `MCC-Win64-Shipping.exe`: FName->string, GUObjectArray ref, chapter tab setup, item allocator, menu nav, skull set-enabled; greys/locks missions, collapses Quickstart/Playlists | hooks/mission_select_block.cpp:24-52 (patterns), :550-700 | G for the engine plumbing, **C** for which screen is the mission list (item counts 20 allocs/10 missions at :596) | per-game screen identification (H2 has 15 campaign levels incl. cutscene maps; locking UI must handle that). Largest unknown of base support |
| B11 | `ItemHandler` | AP item id -> mission index (`CE_OFFSET=100000`, `offset%1000==0`, 10 missions), skull disabler (`90000+i+1`, 23); final-mission rule (all others completed) | item_handler.cpp:21-35 (consts), :86-111 (translate) | P | constants per game; MISSION_COUNT=10 hard-coded in arrays (item_handler.h:30-31, ap_bridge.cpp:14-17) -> must become per-game |
| B12 | Pipe client/protocol | DLL->launcher: `HELLO`, `MISSION_LOAD`, `MISSION_COMPLETE`, `CHAPTER`, `LOCATION_CHECKED`, (fork) `KILL`/`ERASE` + `ai_event_format.h`; launcher->DLL: `ITEM_RECIVED` (sic), `COMPLETED:`, `FINAL_MISSION:`, `SKULLSANITY:` | HaloAP_DLL/pipe_client.cpp:225-228 (parse), launcher ap_bridge.cpp:52-84, :139-205 | G | add a `GAME:` hello field or per-game module tag so launcher picks the table (MISSION_LOAD path already differs) |
| B13 | Launcher tables | mission code -> location base (101000..110000), chapter map `"a10:0"->101011`, 10-entry arrays, slot_data keys (`final_mission`, `skullsanity`, fork: `kill_milestone_interval`, `kill_species_checks`) | HaloAP_launcher/Data/mission_map.h:12-24, Data/chapter_map.h, ap_bridge.cpp:14-45, :281-288 | C (data) / G (logic) | H2 tables, 15 codes (`00a..08b`), final mission rule |
| B14 | apworld data | `constants.py` ID scheme: `game digit` 2 = H2 already reserved (:1-9), `levels.py` LEVEL_DATA (10 CE missions), `halo_ce_location_data.py` chapters/skulls, `skulls.py` (`_H2A` list already present, `_H2ANS=[]`), `items.py` (access items, skull disablers), `regions.py` (Menu -> level), `rules.py`, `mcc_options.py` (`ce_enabled`, `ce_final_mission`, `skullsanity`) | mcc-ap/apworld/halo_mcc/data/*.py, items.py, regions.py, rules.py, locations.py:27-60 | P/C | `h2_enabled`/`h2_final_mission` options; H2 levels (offset `200000+1000*n`, up to 15 missions -> n up to 15 still fits `TT` blocks), H2 chapters/skulls (U data source); all functions currently hard-code `CE_*` (e.g. rules.py `data.game == "CE"`, items.py `CE_SKULL_DISABLERS`) so a refactor to per-game tables comes first (upstream planning.md "1.3.0 refactor to support multiple games") |
| B15 | Proxy loader | fake `xinput1_3.dll` | proxy_xinput1_3_DLL/proxy_xinput.cpp | G | none |
| B16 | Fork killsanity, launcher side | `kill_tracker.{h,cpp}`, `Data/kill_map.h` (CE catalog), telemetry log, `KILL`/`ERASE` parser, milestone/species IDs `1_000_000_000 + game*10_000_000 + (100+mission)*10_000 + k` | mcc-ap/HaloAP_launcher/*, ADR-001 Amendment A | G for tracker/ID formula (game digit already a parameter) / C for catalog tables | feed H2 catalog; ID block already allows `game=2` (max id ~1.02e9 fits int32) |

Pipe messages summary: all DLL->launcher messages are text lines; only `LOCATION_CHECKED` is already generic. H2 can reuse every message
type; the launcher must know which game a `MISSION_LOAD`/`MISSION_COMPLETE` belongs to.

## 3. Task 1b - Kill-side work list

| # | Piece | Needed for H2 | CE precedent | Status |
|---|---|---|---|---|
| K1 | Read-only map reader | zlib-chunk decompress, tag index, tag names, scenario locate (design in 4.1) | tools/h1/maplib.py | prototype works in scratch (V); needs `tools/h2/maplib.py` + golden test |
| K2 | Scenario layout (squad groups, squads, starting locations, zones, character palette, actor/character -> unit -> team) | public definition of fields (E gives offsets of 3 blocks only) | Invader JSON defs (`tools/h1/defs`) | needs source (H2EK tag defs / Reclaimer / Assembly plugin; see Sources) |
| K3 | Hostility resolution | squad team + character -> unit -> default team (H2 `char` tags: 17-29 per campaign map, V counts) | enum_actors.py | U (layout) |
| K4 | AI enumeration | `data/h2/actors.json` per mission: squads, starting-location counts, per-difficulty counts | data/h1/actors.json | blocked by K2 |
| K5 | Catalog + ID block | `build_catalog.py` generalised (promotion rule in REGISTRY.md) -> `data/h2/kill_catalog.json`, new ADR | tools/h1/build_catalog.py | blocked by K4 |
| K6 | Runtime locate | find H2 equivalents of actor death (`actor_died`), actor erase, AI counters, actor/squad tables, scenario pointer | docs/research/h1-kill-path.md (Ghidra) | Ghidra project for halo2 not built; script table entry points known (4.3) |
| K7 | Kill hook + signature | unique patterns checked by `check_mod_patterns`; reuse `kill_hook.cpp` structure with H2 layout constants | mcc-ap/HaloAP_DLL/hooks/kill_hook.cpp:13-31 (patterns) | blocked by K6 |
| K8 | Telemetry + reachability | playthrough logs per mission (user plays), fold into reachability | tools/h1/reachability.py | reusable after K7 |
| K9 | Unkillable / uncountable species | H2 specials: Gravemind-type, Prophets, cutscene-only AI, Flood infection forms, sentinels etc. | `UNCOUNTABLE` set | U; telemetry decides |
| K10 | H2-specific wrinkles | Classic vs Anniversary renderer toggling (same sim - U), cutscene maps `00a`, `01a` (0 and 6 squads), co-op/legendary | - | U |

## 4. Task 2 - Install facts (V unless noted)
Path: `D:/Games/steamapps/common/Halo The Master Chief Collection/halo2/`. Campaign maps in `h2_maps_win64_dx11/` (15 files, 00a..08b,
file dates 2023-07-16). Other content there: MP maps, `shared.map` 27.9 MB, `single_player_shared.map` 44.8 MB, `mainmenu.map`,
`sounds_*.dat`, `textures.dat`.

### 4.1 Cache file format (campaign maps)
| Offset | Field | Evidence |
|---|---|---|
| +0x00 | `daeh` (reversed `head`) | all 15 |
| +0x04 | u32 version = 13 | all 15 (P: Vista was 8 per Iron_Forge whitepaper, so MCC differs) |
| +0x08 | u32 **decompressed total size** (header + body) | 15/15 equals reconstructed image length |
| +0x0C | u32 = 0x201 | constant; meaning U |
| +0x10, +0x14 | u32 offset, u32 size of the tag-index+tag-data region in the **decompressed** image; offset+size = +0x08 | e.g. 00a: 0x1273c80 + 0x1464000 = 0x26d7c80. Vista has indexOffset at +16 and metaStart at +20 (P: xboxdevwiki Halo_2) but semantics differ here |
| +0x1C | u32 0x007a0009 (two u16, meaning U); +0x20 u32 tag count (00a: 3735 = 0xe97) | tag count equals index entries |
| +0x24/+0x28/+0x2C | tag-name buffer offset / size / name-offset table offset (u32 offset per tag) | decodes all 3735 names in 00a, e.g. `scenarios\solo\00a_introduction\00a_introduction` |
| +0x30/+0x34/+0x38/+0x3C | string-id count / string buffer off / size / string offset table off | structure matches; use U |
| +0xB0 | map name (32 B); +0xD0 scenario path (256 B) | readable ASCII |
| +0x2F0..+0x314 | chunk info: 0x380 (first chunk offset), 0x40000 (chunk size, +0x308), chunk-table file offset (+0x310), chunk count (+0x314 = 0x9c = 156 on 00a) | 00a: 0x174d180, 156 matches table |
| +0x37C | `toof` (reversed `foot`); header length is 0x380 | all |
| 0x380.. | **compressed body**: back-to-back zlib streams (RFC1950, CMF/FLG `28 15`), each inflates to 0x40000 B (last shorter), starts 0x80-aligned with zero padding | decoded 156/156 on 00a; all 15 maps reconstruct |
| EOF table | array of `{i32 compressed_size, u32 file_offset}`; **negative size = stored (uncompressed) chunk of |size| bytes** | 06b, 07a, 08a each have exactly 1 stored chunk; table entry counts 143..607 |

Per map (file size = compressed; decompressed from header +8; chunks from table):

| Map | File bytes | Decompressed | Chunks | squad groups / squads / zones (E) |
|---|---|---|---|---|
| 00a_introduction | 24,434,304 | 40,729,728 | 156 | 0 / 0 / 0 |
| 01a_tutorial | 21,893,120 | 37,431,424 (0x23b2080) | 143 | 0 / 6 / 2 |
| 01b_spacestation | 64,859,904 | 100,789,248 (0x641e800) | 401 | 60 / 117 / 11 |
| 03a_oldmombasa | 69,460,608 | 0x6ae0a00 | 428 | 48 / 132 / 14 |
| 03b_newmombasa | 63,345,408 | 0x630a580 | 397 | 41 / 93 / 11 |
| 04a_gasgiant | 49,160,448 | 0x4f4a180 | 318 | 36 / 146 / 57 |
| 04b_floodlab | 62,174,208 | 0x5f6b000 | 382 | 38 / 149 / 23 |
| 05a_deltaapproach | 55,910,400 | 0x5891700 | 355 | 46 / 197 / 15 |
| 05b_deltatowers | 50,299,008 | 0x4d8aa80 | 311 | 36 / 157 / 24 |
| 06a_sentinelwalls | 71,202,048 | 0x6a04c00 | 425 | 27 / 113 / 27 |
| 06b_floodzone | 70,980,096 | 0x69c1980 | 424 (1 stored) | 81 / 170 / 23 |
| 07a_highcharity | 104,168,192 | 0x9783480 | 607 (1 stored) | 52 / 252 / 20 |
| 07b_forerunnership | 58,982,528 | 0x56e6280 | 348 | 33 / 78 / 25 |
| 08a_deltacliffs | 54,238,720 | 0x4f79200 | 318 (1 stored) | 38 / 85 / 11 |
| 08b_deltacontrol | 73,227,904 | 0x6f02080 | 445 | 57 / 112 / 18 |

(Squads 1,807 total. Squad names validate 1,795/1,807 as `[A-Za-z0-9_ ]`; the rest are probably names with other characters, not parse errors - U.)

### 4.2 Tag index (in the decompressed image, at region offset = header +0x10)
`{u32 groups_off=0x20, u32 group_count=120, u32 tags_off, u32 scenario_id, u32 globals_id, u32 crc, u32 tag_count, 'sgat'(tags)}`.
Group table: 12 B per group (`group, parent, grandparent`, 4CCs stored reversed). Tag entry 16 B: `{group 4CC (reversed), u32 id (u16 index | u16 salt 0xe175+idx), u32 offset, u32 size}`;
**offsets are relative to the region start (the index header), not a memory address** (V: scnr offset+size encloses every reflexive offset
in it). Scenario id in the index header equals the `scnr` entry id on 00a/03a (0xe17a0004). Same layout as the Vista index
header (P: xboxdevwiki Halo_2 "Index Header" - groups of 12 B, tag instances 16 B).
Scenario tag: `{count u32, offset u32}` reflexives, offsets relative to the same region base (V). Tag references are `{group 4CC, id}` (first scnr field
`psbs`+0xFFFFFFFF = null sbsp ref). 03a scnr tag: offset 0x34650, size 896,516.

### 4.3 halo2.dll
Size 15,807,960; PE64 x86-64, timestamp 1755377906 (2025-08-16), ImageBase 0x180000000, entry RVA 0x983d3c, SizeOfImage 0x2a38000.
Sections (RVA / raw / size): `.text` 0x1000 / 0x400 / 0xb04893; `.rdata` 0xb06000 / 0xb04e00 / 0x2f113c; `.data` 0xdf8000 / 0xdf6000 / 0x77000;
`.pdata` 0x2994000 / 0xe6d000 / 0x89238; `.rsrc` 0x2a1e000; `.reloc` 0x2a1f000. Exports: `CreateDataAccess`, `CreateGameEngine`, `SetLibrarySettings`,
`apGpfSetExceptionInfo`, `apShowErrorDllCall` (same family as halo1.dll, V `CreateGameEngine` string in both).
RVA = file offset - raw + va. Strings (exact, NUL-terminated), file offset / RVA:

| String | File off | RVA | Notes |
|---|---|---|---|
| `ai_kill` | 0xb22c28 | 0xb23e28 | script table entry at name-ptr 0xb23de8..; evaluate fn RVA **0x786500** |
| `ai_kill_silent` | 0xb22c78 | 0xb23e78 | |
| `ai_erase` / `ai_erase_all` | 0xb22cd8 / 0xb22d30 | 0xb23ed8 / 0xb23f30 | |
| `ai_place` | 0xb229f8 | 0xb23bf8 | 2 table entries (overloads) |
| `ai_living_count` | 0xb237a8 | 0xb249a8 | eval **0x786b50**; also `ai_living_fraction` 0xb24a08, `ai_strength` 0xb24a68, `ai_spawn_count` 0xb24ca8, `ai_actors` 0xb24b88 |
| `unit_kill` / `unit_kill_silent` | 0xb20488 / 0xb204e8 | 0xb21688 / 0xb216e8 | eval **0x784fe0** |
| `object_destroy` | 0xb33048 | 0xb34248 | also `object_destroy_containing/_all/_type_mask` at 0xb1dc20.. |
| `game_won` / `game_lost` | 0xb29170 / 0xb291c8 | 0xb2a370 / 0xb2a3c8 | `game_won` eval **0x7899b0** |
| `cinematic_set_title` | 0xb28f08 | 0xb2a108 | |
| `ai_current_squad` | 0xb38b30 | 0xb39d30 | |
| `this is not a valid ai squad or squad group` | 0xb1be18 | 0xb1d018 | error text of the ai-index decoder (squad or squad group, no encounter) |
| `ai_teleport_to_starting_location_if_outside_bsp`, `ai_vehicle_get_from_starting_location` | 0xb23378 / 0xb23ce8 | 0xb24578 / 0xb24ee8 | "starting location" vocabulary confirmed |
| `scenarios\solo\<map>\<map>` (15) | 0xb14500 .. | 0xb15700 .. | level path table, one per campaign map |
| `h2_maps_win64_dx11\` (and xbox1/dx9/win32 variants) | 0xb14630 | 0xb15830 | |
| `force_campaign_maps_unlocked` | 0xb3a498 | 0xb3b698 | MCC debug flag name, may help level gating (U) |
| `OnSkullClaimed` | none | none | **absent**; H2 skull path differs from CE |

Script function table entry format (V by dump): `[u64 return type][name*][0][parser = 0x781560][evaluate fn][...]`, i.e. name pointer at entry+8, evaluate
at entry+0x20; entry stride varies (arg lists inline). Evaluate stubs start `40 53 48 83 EC 20 8B DA E8 ...` (resolve ai handle,
then call). Parser/evaluate roles are inferred from the CE doc (h1-kill-path.md section 1) - **U for semantics until Ghidra confirms**.
Return types seen: 4 (void) for kill/won, 7 for `ai_living_count`.

## 5. Task 3 - Sources & candidate downloads
No download was made; only pages were read. The orchestrator must ask the user before any item with a size.

| # | Source | URL | License | What it gives | Approx. size | Status |
|---|---|---|---|---|---|---|
| S1 | **Halo 2 Mod Tools - MCC** (H2EK; includes Guerilla, Sapien, Tool, Standalone, zipped campaign `tags.zip` + level scripts) | Steam app 1613450 per learn.microsoft.com/en-us/halo-master-chief-collection/general/overview-tools | MCC EULA; "as-is"; requires owning Halo 2 on Steam | **Ground truth for the scenario tag**: Guerilla shows every field of squads/starting locations/zones/characters; tags.zip holds original campaign scenario tags and HaloScript source. Usable as a read-only reference (we would not redistribute) | not stated by any source found (U; likely several GB incl. tags.zip) | ask user; only after they own it; would live outside the project or in `upstream/` ref only if user OKs |
| S2 | Gravemind2401/Reclaimer | github.com/Gravemind2401/Reclaimer (search result listed as Oragani fork) | GPL-3.0 | C# map reader; README lists ".map files from Halo MCC PC"; may contain H2 MCC header/compression + tag definitions | repo small (<50 MB est., U) | clone/read-only candidate |
| S3 | XboxChaos/Assembly | github.com/XboxChaos/Assembly (also Lord-Zedd fork, archived) | GPL-3.0 | Plugin XML tag layouts for Halo 2 Vista (U whether MCC differs); the Vista scnr plugin gives squad/zone/starting-location field names | small (U) | clone candidate; pages read did not list plugin folder paths |
| S4 | Iron_Forge Halo 2 map whitepaper (mirrored on xboxdevwiki) | xboxdevwiki.net/Halo_2 | community, no license stated | Vista header (2048 B, v8), index header, 12 B group / 16 B tag entries, raw-offset top-2-bit file select | read online, no download | **read, used above** |
| S5 | Halo Waypoint / Microsoft Learn MCC modding docs | learn.microsoft.com/en-us/halo-master-chief-collection/ ; halowaypoint.com/news/halo-2-and-halo-3-mod-tools-release | Microsoft docs | confirms tag/scenario/Sapien AI-squad concepts, tool scope | read online | **read** |
| S6 | digsite/h2 (Digsite content shipped with the kits) | github.com/digsite/h2 | "NOT open source", MCC EULA only | multiplayer-oriented content; not the campaign scenario | small | not useful, skip |
| S7 | Project-Cartographer/H2Codez | github.com/Project-Cartographer/H2Codez | U | H2 Vista tool patches; may contain Vista tag struct headers (U) | small | optional |
| S8 | Snaacky/mccbounce | github.com/Snaacky/mccbounce | U | H2 Classic trainer; only precedent found for touching H2 in MCC; no AI/mission code | tiny | skip |
| S9 | Sigmmma/HaloKSY | github.com/Sigmmma/HaloKSY | GPL-3.0 | Kaitai defs, `h1` only | small | not H2 |
| S10 | Blamite (Elaztek) | hub.elaztek.com | all rights reserved | is its own engine, plugin format copied from Assembly; not an H2 MCC reader | - | not relevant |
| S11 | WeMod / GamePressure trainers | wemod.com, gamepressure.com | closed | health/shield only; require EAC disabled | - | nothing for AI/kill state |

Findings on prior art: no public mod, trainer or Cheat Engine table touching H2 MCC AI or mission state was found (searches 2026-11-21).
Official H2EK definitions are **usable as a read-only reference** (Guerilla displays them; `tags.zip` gives real scenario tags to diff against
our extracted offsets) but note licensing: use for our private research, don't copy definitions into the repo without the user's OK.
Both Blamite/Reclaimer/Assembly claims of H2 MCC support are **unverified** (pages read did not state it).

## 6. Task 4 - Identity hypothesis
- **Unit of AI placement in H2 (E, from the installed maps):** scenario has top-level blocks `squad groups` (36 B, name[32] + 4 B; e.g. `marines`, `covenant`,
  `e1_mars`, `e1_cov`, `e1_cov_inf0`), `squads` (116 B, name[32] first; the sample squad has a `{count,offset}` pair at element +0x48 whose counts (1,2,1,3,4,...) look like a starting-locations block) and `zones` (56 B, name[32], e.g.
  `e1_atrium_building`, `e2_hunter_area`). Names are designer-readable and encode the encounter group (`e1_` ... `e5_`). Vocabulary in the DLL ("squad", "squad group", "starting location",
  "zone") confirms the model (V strings); there is no "encounter" in the ai-index error text.
- **Likely stable identity:** `(mission, squad name)` with the squad index as a cross-check, analogous to CE `(mission, encounter, squad)` where the squad index is the stable thing.
  Names make an MCC update that reshuffles the scenario detectable and diff-able, better than CE's pure indices. A parent `squad group` rollup (e.g. `e1_cov`) is the natural
  "encounter" replacement for a wipe-the-group check. Both are **U** until K2 fixes the layout.
- **Per-enemy identity:** unlikely to be stable if H2 also samples from more starting locations than the difficulty count (the sample squads show difficulty-count fields like 0x10001/0x20002/0x30003 and 1-4 locations; U).
  Same rule as CE (ADR-001): never key a check on what the engine chooses at run time.
- **Runtime:** H2 `ai_current_squad` and the squad-or-squad-group decoder suggest the runtime stores squad index and squad-group index on the actor (U; CE stored encounter/squad/platoon).

## 7. Risks
1. **No public tag definition read yet** - offsets in 4.1/4.2/6 are empirical. A wrong field (hostility, difficulty counts) would poison the catalog. Mitigation: S1/S2/S3, golden tests, QA diff.
2. **Base support is the larger scope** (B2/B3/B5/B7/B10 all new signatures + UI lock screen); upstream plans H2 itself (Docs/planning.md "Expansions: Halo 2"); we risk duplicating or conflicting with them. Needs the user decision already deferred in PLAN Phase 8.
3. **MCC module lifecycle** - upstream's monitor assumes one game DLL; confirm that `halo2.dll` loads/unloads and `CreateGameEngine` vtable layout is shared (U).
4. **H2 campaign mission set is not 10 linear levels**: 15 maps incl. `00a` cutscene map, `01a_tutorial`, `03a/03b`, `04a/04b`; AP "mission" granularity (per map or per game level) and the final-mission rule need a decision. `00a` has 0 squads, `01a` 6.
5. **Classic vs Anniversary** share the same cache (the install has a single dx11 campaign map set; `h2_maps_win64_dx9` etc. are other variants only named in strings) - good, but renderer-independence of AI is U.
6. **Stored/odd chunks** (06b/07a/08a) already handled; future MCC updates might change chunk size or add compression (golden test must pin header +0x308, +0x0C).
7. **EAC**: nothing in this research touches `easyanticheat/`; the hook approach still depends on the same CE-era injection path, and public H2 trainers also tell users to disable EAC (P: mccbounce README via search), so the CE EAC-off workflow applies; we never touch `easyanticheat/`.
8. **Licensing**: Reclaimer/Assembly are GPL-3.0 - reading is fine; copying code into our (unlicensed?) repo is not without a decision.

## 8. Proposed Phase 8 H2 step breakdown
Tier T1 = gates + orchestrator diff read; T2 = T1 + Opus QA. "Done when" must be scriptable.

| Id | Step | Done when (scripted) | Tier |
|---|---|---|---|
| 8.H2.0 | Scoping (this doc) | file exists; gates pass | T1 |
| 8.H2.1 | `tools/h2/maplib.py` read-only reader (header, chunk table, decompress, tag index, tag names, reflexive read) + register in REGISTRY.md | unit tests: 15/15 maps reconstruct to header +8 size, tag count == header +0x20, scnr found once, path string == header +0xD0; fingerprint covers `halo2/*.map` hashes | T2 |
| 8.H2.2 | Decide + document scenario layout source (user approves S1/S2/S3 download), vendor definitions into `tools/h2/defs/` with a self-check (declared vs computed sizes, like `tagdef.py`) | `tests/test_h2_defs.py` passes; squad(116 B)/group(36 B)/zone(56 B) sizes match definitions; bundled provenance + license note | T2 |
| 8.H2.3 | `tools/h2/enum_actors.py` -> `data/h2/actors.json` (squads, groups, starting locations, difficulty counts, resolved team via `char`->unit) + golden test | JSON regenerates byte-identically; per-map counts match the table in 4.1; every squad has team resolved or flagged | T2 |
| 8.H2.4 | Ghidra analysis of halo2.dll (`re-projects/halo2`), recover `ai_kill`/`unit_kill`/`game_won`/`ai_living_count` bodies from eval RVAs in 4.3, then actor-died/erase equivalents and runtime actor/squad arrays; write `docs/research/h2-kill-path.md` | doc lists RVAs with V/H/R confidence; `ghidra_query.ps1` reproduces each cited line; candidate signatures unique via `sigscan.py` | T2 |
| 8.H2.5 | **Decision step (user)**: who implements H2 base support (we vs upstream), mission granularity, final-mission rule, skull/terminal scope; write ADR-004 | ADR exists with status accepted; `docs/QUESTIONS.md` updated | T1 |
| 8.H2.6 | Base support: apworld per-game refactor + H2 levels/regions/items/options (no chapters/skulls yet) | `tools/run-ap-tests.ps1` gate + new H2 generation tests pass (all options, seeds); data-package IDs unique vs CE | T2 |
| 8.H2.7 | Base support: DLL signatures for mission load/complete/chapter + launcher H2 tables + shell-command quit hook, behind `halo2.dll` presence | `check_mod_patterns` reports every H2 signature UNIQUE; native tests + pipe parser tests pass; `mod-build` gate PASS; (in-game proof = user) | T2 |
| 8.H2.8 | Mission-select lock UI for H2 (B10) | pattern gate PASS; user playtest checklist in `docs/PLAYTEST.md` | T2 |
| 8.H2.9 | Kill hook (K7) + telemetry mode, same pipe format (`ai_event_format.h`) with a `game` field | pattern gate unique; telemetry unit test replays a synthetic log through the launcher parser | T2 |
| 8.H2.10 | User telemetry playthroughs, `tools/h2/reachability.py` | every catalog row tagged seen/not_seen/excluded | T1 |
| 8.H2.11 | H2 catalog + ADR-005 (identity) + apworld/launcher kill tables (`gen_*_kills.py` generalised) | `h2-catalog` gate: fresh and append-only; ID-agreement test across apworld/launcher/catalog | T2 |
| 8.H2.12 | QA: full diff review vs upstream; regression list incl. CE | Opus QA report with 0 blockers; all gates PASS | T2 |

Recommended order: 8.H2.1 -> 8.H2.2 -> 8.H2.3 and 8.H2.4 in parallel -> 8.H2.5 decision -> 8.H2.6/7/9.
Steps 8.H2.1-8.H2.4 need no game process and don't depend on the base-support decision.

## 9. Recommended downloads to ask the user for
1. **Halo 2 Mod Tools - MCC** (Steam tools entry, app 1613450, free with Halo 2 ownership; size unknown) - highest value (K2).
2. **Gravemind2401/Reclaimer** source (git clone, read-only, GPL-3.0) - public H2 MCC header/definitions check (S2).
3. **XboxChaos/Assembly** source (git clone, read-only, GPL-3.0) - H2 Vista scnr plugin XML (S3).
Optional: H2Codez (S7).

## 10. Downloads made (user OK 2026-11-21)
- `upstream/Reclaimer` (GPL-3.0, shallow clone of master @ 4b4a04e, 7 MB, read-only reference).
  `Reclaimer.Blam/Blam/Common/CacheFactory.cs` has an MCC H2 path (`Halo2.MccCompressedCacheStream`, line 107).
- `upstream/Assembly` (GPL-3.0, shallow clone of dev @ fd14ef3, 124 MB, read-only reference).
  **Confirms section 4's empirical scenario offsets:** `src/Assembly/Plugins/Halo2MCC/scnr.xml` lines 1608/1613/1726:
  Squad Groups +0x158 size 0x24 (36), Squads +0x160 size 0x74 (116), Zones +0x168 size 0x38 (56); Squads have a nested
  Starting Locations block at +0x48, size 0x64. Status: V (two independent sources).
- Halo 2 Mod Tools - MCC: the user installs from Steam (Library -> Tools). Not yet installed.
- Licence note: both repos are GPL-3.0. We read them as references and write our own reader; no code is copied into
  `tools/` or `mcc-ap/` (the plugin XML is data we cite by file:line, not vendor).
