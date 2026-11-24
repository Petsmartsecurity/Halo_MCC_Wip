# Halo 3 (MCC) scoping research - step 8.H3.0

Date 2026-11-24. Offline only: no game process, no mod changes, no downloads, MCC install opened `rb` only.
Build: halo3.dll sha256 `b209d845...efb63`, size 11,127,768 (`data/build_fingerprint.json`), PE timestamp 1755377148 (2025-08-16), maps built "Dec 21 2023 22:31:37".
Confidence tags: **V** = verified by script/bytes on the installed files or by decompile (cited), **P** = public source (file:line cited, read-only GPL-3.0 clones
`upstream/Reclaimer`, `upstream/Assembly`; nothing copied), **H** = inferred from code shape, **R** = needs runtime telemetry, **U** = unverified.
Reproduce data: `python -I tools/h3/enum_actors.py <halo3/maps> data/halo3/actors.json`, `python -I tools/h3/build_missions.py <MCC> data/halo3/missions.json`;
tests `tests/test_h3_maplib.py`, `test_h3_enum.py`, `test_h3_missions.py` (skip without MCC). Companion: `docs/research/h3-kill-path.md`.

## 1. Summary
- **H3 maps are easier than H2 offline.** `daeh` v13, 16 KiB header, **not compressed** (file size == header +8, V on all 11): mmap and read in place
  (largest 593 MB; the reader never loads a map into memory). Tag index, tag names, string ids, locale text all resolve (V).
- **The scenario layout is public and matches.** Assembly `Halo3MCC/scnr.xml` offsets reproduce on all 11 maps (squad groups +0x378, squads +0x384, zones +0x390,
  character palette +0x3A8; 12-byte tag blocks). Data: **1,769 squads, 2,109 fire teams, 5,984 starting locations** over the 10 gameplay maps (+ 005_intro 1 squad, 130_epilogue 0).
- **H3 difference that matters for kills: a squad owns FIRE TEAMS** (cells), and the starting locations live inside them. The squad has no actor counts; the fire team has ONE
  "Normal Difficulty Count" (how many of its locations spawn on Normal). Easy/Heroic/Legendary scaling is not stored in the scenario (U; R). Locations carry Place-On
  difficulty flags (easy/normal/heroic/legendary), fire teams too.
- **Hostility is derivable from data, per mission.** The mission init script (`mission_*`, startup type) calls `ai_allegiance` and sets who is allied with the player
  (V, 10 maps): e.g. in 010_jungle covenant(3)+human(2) are allied with the player (the Arbiter is on team covenant), in 030_outskirts only human. Enemy = default hostile
  teams minus those allies. Dynamic flips later in missions (hundreds of `ai_allegiance` calls in non-init scripts: 100_citadel 53, 120_halo 32, 070_waste 22) are recorded in
  `actors.json` `allegiance_calls` but not applied (U).
- **Script table in halo3.dll has the CE/H2 shape** (V): `ai_kill`, `ai_erase`, `unit_kill`, `game_won`, `cinematic_set_title`, `ai_allegiance` ... with evaluate RVAs (kill-path doc).
- **Runtime differs sharply from H2: every game array is reached through thread-local storage** (`ThreadLocalStoragePointer` + `_tls_index`, V), not fixed globals. Hooks must either
  read the same TLS slots or take handles from hooked-function arguments. Good news: the kill chain is the H2 shape: `unit_die` (0x354f70) -> **`actor_died` (0x560bfc)** -> `actor_delete(actor, died=1)` (0x55f2f0), all with unique signatures (V).
- **Scope verdict:** same two-project job as H2 (base support A + kill side B), but B is cheaper (public layout, uncompressed maps, same hook shape) and A is as big as H2's.
  Missions: 11 menu entries; 24 chapters found with real titles (e.g. "Walk It Off").

## 2. Install facts (V)
Root `D:/Games/steamapps/common/Halo The Master Chief Collection/halo3/`: `halo3.dll`, `maps/` (campaign + MP + `campaign.map`, `shared.map`, fonts, info), `fmod`, game variants etc.
Campaign maps (all `daeh` v13, flags u32 +0x0C = 0x202, build string "Dec 21 2023 22:31:37"):

| Map | MCC name | file bytes | tags | squad groups | squads | zones | fire teams | locations |
|---|---|---|---|---|---|---|---|---|
| 005_intro | Arrival | 145,989,632 | 6,690 | 68 | 1 | 1 | 2 | 3 |
| 010_jungle | Sierra 117 | 416,419,840 | 14,592 | 68 | 185 | 10 | 247 | 620 |
| 020_base | Crow's Nest | 451,112,960 | 16,641 | 45 | 188 | 12 | 210 | 570 |
| 030_outskirts | Tsavo Highway | 438,575,104 | 14,536 | 60 | 171 | 18 | 187 | 500 |
| 040_voi | The Storm | 477,306,880 | 17,454 | 35 | 162 | 11 | 202 | 572 |
| 050_floodvoi | Floodgate | 456,687,616 | 16,074 | 39 | 93 | 9 | 130 | 589 |
| 070_waste | The Ark | 550,481,920 | 17,665 | 118 | 323 | 32 | 389 | 714 |
| 100_citadel | The Covenant | 592,760,832 | 17,621 | 37 | 250 | 18 | 302 | 769 |
| 110_hc | Cortana | 276,144,128 | 9,943 | 43 | 134 | 10 | 175 | 778 |
| 120_halo | Halo | 438,636,544 | 13,900 | 19 | 262 | 11 | 267 | 872 |
| 130_epilogue | Epilogue | 153,108,480 | 5,981 | 0 | 0 | 0 | 0 | 0 |

MCC order and ids: `data/BuiltInData/Halo3.json` "CampaignMaps" (V): LegacyMapId 3005,3010,3020,3030,3040,3050,3070,3100,3110,3120,3130 -> `_map_id_halo3_{arrival,sierra_117,crows_nest,tsavo_highway,the_storm,floodgate,the_ark,the_covenant,cortana,halo,epilogue}`
(order = file-name order here, unlike H2). `careerdb/missionplaylistdb.xml` `<Halo3>` lists the same 11 maps per playlist with skull lists (skulls are out of scope). 005_intro (Arrival) and
130_epilogue are cutscene-class (<=1 squad; 005's titles are never shown by a live script).

### 2.1 Cache file format (P: Reclaimer MccHalo3/CacheFileU6.cs; V on all maps)
| Offset | Field | Source / evidence |
|---|---|---|
| +0x00 | `daeh`, u32 version 13, u32 file size (= file length), u32 flags 0x202 | V |
| +0x10 | u32 tag-data address (section 2) ; +0x14 u32 virtual size | CacheFileU6.cs:63-67 |
| +0x20 | u32 file(tag-name) count; +0x24/+0x28/+0x2C name table ptr / size / index ptr (section-0 addresses) | :69-79 |
| +0x30 | u32 string count; +0x34/+0x38/+0x3C string table ptr / size / index ptr | :81-91 |
| +0x40/+0x44 | string namespace count, table ptr | :93-97 |
| +0xA0 | build string (32 B); +0xE0 scenario path (256 B) | :99-105 |
| +0x2E0 | u64 virtual base address | :107-108 |
| +0x2E8 | u64 tag index pointer (virtual address) | :110-111 |
| +0x300 | 6 x {u64 address, u64 size} partitions (contiguous; sum == section-2 size) | :113-114, PartitionTable64.cs:39-47 (V) |
| +0x4CC/+0x4DC | section-offset table (4 x u32) / section table (4 x {u32 addr,u32 size}); at +0x4AC/+0x4BC in older builds. Installed layout = first pair; the reader picks the pair whose section 0 lands on file offset 0x4000 | :116-126 |
| 0x4000.. | section 0 (strings, name table), section 2 = tag data, section 3 = locale data | file offset = (address + sectionOffset[i]) mod 2^32 (SectionAddressTranslator.cs:10) |

Tag data translation: file offset = virtual pointer - virtualBase + fileOffset(section 2) (TagAddressTranslator.cs:8,15). Tag index (72 B): class count @0, class ptr64 @8, tag count @16, tag ptr64 @24;
class entry 16 B (class id big-endian 4CC), tag entry 8 B `{i16 class, i16 salt, u32 meta pointer >> 2}` (CacheFile.cs, PointerExpander.cs:14). Tag block = 12 B `{i32 count, u32 pointer>>2, 4 B}` (TagBlock.cs:8).
Tag reference = 16 B `{4CC, 0, 0, id}`, tag index = low 16 bits of id (TagReference.cs:14). String id = `namespace(8) << 16 | index(16)` with namespace starts from the map's own namespace table (StringIdTranslator.cs:50-92);
verified (squad location names `arbiter`, `johnson`, `mar_01`). Locale: matg tag +24 (builds >= U12; +464 before) holds 12 x 80 B language records `{count, size, indices addr, strings addr}`; entries `{stringid, offset}` at **section-3**
addresses; language 0 = English (V: "Walk It Off").
`campaign.map` / `shared.map` / `mainmenu` use a different header layout (our reader raises "cannot locate the section table"): not needed.

### 2.2 halo3.dll (V)
PE64 x86-64, ImageBase 0x180000000, entry RVA 0x60bc10, SizeOfImage 0x4768000. Sections (RVA/raw/size): `.text` 0x1000/0x400/0x6f8200, `.rdata` 0x6fa000/0x6f8600/0x1a0600, `.data` 0x89b000/0x898c00/0x19f000 (virtual 0x3e6a714),
`.pdata` 0x4706000, `_RDATA` 0x4746000, `.rsrc`, `.reloc`. Exports: `CreateDataAccess`, `CreateGameEngine`, `SetLibrarySettings` (same family as halo1/halo2; no `apGpf*` exports). Level path strings (`levels\solo\...`) are NOT in the DLL (the scenario path is read from the map header); `%smaps\` builder at 0xa6160, `levels\ui\mainmenu\mainmenu` at 0x769070. No `OnSkullClaimed` string (skull hook differs, as H2). `force_campaign_maps_unlocked` not present (H2 had it).
Script strings (file RVA): `ai_kill` 0x7f1e48, `ai_erase` 0x7f1ea8, `unit_kill` 0x7f1308, `game_won` 0x7f4b08, `cinematic_set_title` 0x7f4380, `ai_allegiance` 0x7f2000, `ai_living_count` 0x7f21c8, `game_difficulty_get` 0x7f3908.

## 3. AI placement and identity (V unless noted)
Scenario block layout (A = upstream/Assembly Plugins/Halo3MCC; re-checked by `tests/test_h3_enum.py::XmlLayout`):
- Squad group 0x28 B (scnr.xml:3437): name[32], parent i16 @0x20, initial objective @0x24. Squad 0x40 B (:3444): name[32], flags @0x20, **team u16 @0x24**, parent group @0x26, zone @0x28, trigger @0x2A, **fire-teams block @0x30** (0x60 B each, :3477).
- Fire team: place-on flags @0, **normal difficulty count i16 @4**, major-upgrade enum @6, character palette idx @8, weapons @0xA/0xC, vehicle palette idx @0x12, placement script @0x18, **starting locations block @0x54** (0x88 B each, :3604).
- Starting location: place-on flags @0 (easy/normal/heroic/legendary), name stringid @4 (`starting_locations_0`, `arbiter`, ...), position @8, flags @0x24, character override idx @0x28 (-1 = fire team's), vehicle @0x30, seat @0x32, swarm count @0x36, actor variant stringid @0x38.
- Character palette (16 B tag refs) -> `char` tag: Unit @0x14 / Creature @0x24 / Parent @0x4; `bipd`/`crea`/`vehi` Default Team u16 @0xFC (bipd.xml:321). Species in char General Properties @0x6C, Type @+4 (25 values).
- Teams enum (scnr.xml:3454): default 0, player 1, human 2, covenant 3, flood 4, sentinel 5, heretic 6, prophet 7, guilty 8 (+unused). Most grunts/jackals/brutes carry unit team **prophet (7)**; elites/Arbiter (`dervish`) carry **covenant (3)**; flood 4.

**Resolution rule** (implemented, `enum_actors.RULE`): squad team if not default, else effective character's unit team, else vehicle's. Class: friendly = {player, human} U teams allied with the player by the `mission_*` startup script's `ai_allegiance`; hostile = {covenant, prophet, flood, heretic, guilty} minus allies; otherwise other; no team = unknown.
Per mission (V from the init scripts): allied = jungle/base/voi/floodvoi/hc: covenant+human; outskirts: human only; waste/citadel: covenant+guilty+human+sentinel; halo: covenant+human+sentinel; intro: covenant+human.
Results (hostile/friendly/other/unknown squads; hostile actors on Easy/Normal/Legendary by our estimate = sum over active fire teams of min(normal count, eligible locations)):

| Map | groups | squads | fire teams | locations | H/F/O/U squads | est. hostile actors E/N/L |
|---|---|---|---|---|---|---|
| 010_jungle | 68 | 185 | 247 | 620 | 147/31/0/7 | 373/376/375 |
| 020_base | 45 | 188 | 210 | 570 | 120/63/0/5 | 252/299/273 |
| 030_outskirts | 60 | 171 | 187 | 500 | 97/74/0/0 | 208/222/216 |
| 040_voi | 35 | 162 | 202 | 572 | 101/56/0/5 | 317/328/317 |
| 050_floodvoi | 39 | 93 | 130 | 589 | 72/20/0/1 | 255/255/255 |
| 070_waste | 118 | 323 | 389 | 714 | 206/112/0/5 | 449/479/473 |
| 100_citadel | 37 | 250 | 302 | 769 | 171/78/0/1 | 482/460/483 |
| 110_hc | 43 | 134 | 175 | 778 | 108/1/0/25 | 431/444/431 |
| 120_halo | 19 | 262 | 267 | 872 | 217/32/0/13 | 388/394/392 |

**Doubts (listed, not hidden):** (1) Easy/Heroic/Legendary counts are an estimate (R: telemetry). (2) The placed-actor count at Normal is "pick N of the locations": which locations are picked at run time is engine-chosen (random?) so
**no per-actor identity** - same rule as CE ADR-001. Identity = (map, squad index, squad name), with fire-team index as a sub-key. (3) Squads named `=====` / `dummy_squad` / `*_inf_spawned` have no character in the scenario (unknown; 62 squads): script/spawner-placed (110_hc Flood spawners, 25).
(4) Mid-mission allegiance changes (Arbiter betrayals, 070_waste/100_citadel/120_halo cinematic scripts) flip some squads; their static class may be wrong for a sub-encounter. (5) `sentinel` allied only where the init script says so (070/100/120): in 120_halo the sentinels are enemies in play, so the startup allegiance is probably undone by a later script - **U, verify before cataloging sentinel kills**. (6) Elites in 050/100 are friendly by init allegiance (V) but some may be hostile by dynamic scripts (U). (7) Co-op avatars share the player team (U). (8) Flood forms spawn by transformation (infection -> combat form) that creates actors outside `ai_place` (R; same QA M4 issue as H2).

## 4. Task 1 - Base-support work list (upstream CE inventory B1-B16, see `docs/research/h2-scoping.md` section 2)
G = reusable, P = parameterisable, C = new H3 implementation.

| # | Piece | H3 situation | Class | H3 work |
|---|---|---|---|---|
| B1 | Module wait / monitor loop | `halo3.dll` exports `CreateGameEngine` (V) like halo1/2 | P | add module path; H2 decisions (ADR-004 d6) apply: one DLL, per-game hook sets |
| B2 | `mission_complete` | `game_won` eval 0x1f2f7c -> **0xf053c** (V): sets a "won" byte at TLS slot 0x48 object +0xfb80 and drives the end-of-level state; mission name source unknown | C | hook 0xf053c (unique sig, section 5); mission name: derive from the scenario path the engine holds (R) |
| B3 | `mission_load` | no `levels\solo\` strings (V). Map path builder 0xa6160 (`%smaps\`), 6 callers; the real load entry not yet identified | C | locate with Ghidra (callers of 0xa6160, `mainmenu` handler 0xdac08) then confirm the scenario path argument (H) |
| B4 | `mission_id_lookup` | optional | - | drop |
| B5 | `chapter_title` | `cinematic_set_title` eval 0x1f20d4 -> **0x189114(title i16, ...)**: stores the title index in a 4-slot per-thread table (V) | C | hook 0x189114; map title index -> chapter k via `data/halo3/missions.json`. H3 chapters appear in the MCC UI and are `title_N` entries (24 found) |
| B6 | `shell_level_load` vtable hook | `CreateGameEngine` export present (V); vtable slots U | P | re-derive slot indices |
| B7 | `shell_command` quit | same mechanism if the engine object matches (U) | P | verify |
| B8/B9 | skulls | no `OnSkullClaimed`; skulls out of scope for the first release | - | defer (ADR decision) |
| B10 | mission-select UI block (UE4) | UE4 exe plumbing G; which screen = H3 campaign list is new; 11 entries (incl. Arrival/Epilogue) | C | largest unknown, as H2 |
| B11 | `ItemHandler` | per-game tables (refactor shared with H2) | P | `game digit` 3 = H3 in the reserved ID scheme (U: check `constants.py`) |
| B12 | pipe protocol | game by mission code: `010_jungle` form is unique | G | none |
| B13 | launcher tables | `gen_launcher_missions` pattern from `data/halo3/missions.json` | C/G | new generator |
| B14 | apworld data | `halo3_location_data.py` from missions.json; regions/rules per-game | P/C | follows the H2 refactor |
| B15 | proxy loader | none | G | none |
| B16 | fork killsanity launcher side | tracker generic; catalog + `game=3` ID block | G/C | catalog from actors.json |

## 5. Task 1b - Kill-side work list
| # | Piece | H3 status |
|---|---|---|
| K1 | read-only reader | **done** `tools/h3/maplib.py` (V, tested on 11 maps) |
| K2 | scenario layout | **done**: public Assembly XML matches (V); `tools/h3/enum_actors.py` self-checks against it in `test_h3_enum.py` |
| K3 | hostility | **done as data**: team resolution + mission init allegiances; doubts in section 3 |
| K4 | `data/halo3/actors.json` | **done**, golden test regenerates byte-identically |
| K5 | catalog + ID block | open: ADR for H3 identity (squad name + fire-team?) and `game=3` block; catalog generalisation (promotion rule) |
| K6 | runtime locate | **done statically**: `actor_died` 0x560bfc, `actor_delete` 0x55f2f0, `unit_die` 0x354f70, ai_kill/erase paths (kill-path doc). Runtime structures (TLS slots, stride 0xaa0 actors) partially mapped |
| K7 | hook + signature | signatures unique (V, section 3 of kill-path); H3-specific layout constants to confirm at runtime (R) |
| K8 | telemetry + reachability | needs user playthroughs (R) |
| K9 | uncountable species | Flood infection/carrier forms (transformation), monitor/Guilty Spark, Cortana/Arbiter squads, scarab (giant), sentinel allegiance (U) |
| K10 | wrinkles | **no** Classic/Anniversary split for H3; co-op; Legendary; 005/130 are cutscene maps; squads placed with `ai_place` of whole groups |

## 6. Risks
1. **TLS-based runtime state**: no fixed array globals to anchor on; hooks that read arrays need the TLS slot index (a per-DLL constant) - find it from a unique function, never hard-code.
2. **Mission load/complete/name hooks not yet located** (only `game_won` and chapter title are): B3 needs Ghidra follow-up before 8.H3.x DLL work.
3. Allegiance and difficulty scaling are partially script/engine state (section 3); the catalog must be conservative (only squads whose class is stable across the mission) or use telemetry.
4. Maps are 140-590 MB: tools mmap; any future "scan all maps" tooling must not read whole files into memory.
5. MCC update risk: header section table offsets already vary by build (reader auto-detects); locale offset +24 vs +464 varies; `build_fingerprint` should hash `halo3/maps/*.map` (not done: shared file, orchestrator decision).
6. Licensing: Reclaimer/Assembly are GPL-3.0; used as read-only references, cited file:line, no code copied.
7. No EAC contact in this research.

## 7. Proposed Phase 8 H3 step table
| Id | Step | Done when (scripted) | Tier |
|---|---|---|---|
| 8.H3.0 | Scoping (this doc, maplib, actors.json, missions.json, kill-path static RE) | files exist; gates pass | T1 |
| 8.H3.1 | `h3_symbols.py` (re-resolve the kill-path signatures + call-site facts on halo3.dll, like `h2_symbols.py`) + gate | gate PASS; signatures unique | T2 |
| 8.H3.2 | Ghidra follow-up: mission load/level path, game start, difficulty global, mission-name source, TLS slot table; extend `h3-kill-path.md` | doc lists RVAs with V/H/R; `ghidra_query` reproduces | T2 |
| 8.H3.3 | **Decision (user)**: ADR-006 H3 base support (mission = MCC menu entry n=1..11, 005/130 cutscene or not, final mission, scope) | ADR accepted | T1 |
| 8.H3.4 | apworld per-game data from `missions.json` (+ generator, `--check` gate) | gen tests + apworld tests pass | T2 |
| 8.H3.5 | DLL observe-only build (mission load/complete/chapter + kill events from `actor_died`) behind `halo3.dll` presence, pipe format with game field | `check_mod_patterns` UNIQUE; native tests; user playtest | T2 |
| 8.H3.6 | User telemetry playthroughs (all missions, 2 difficulties), `reachability.py` generalised | each catalog row seen/not_seen/excluded | T1 |
| 8.H3.7 | H3 kill catalog + identity ADR + apworld/launcher kill tables | `h3-catalog` gate fresh/append-only; ID agreement test | T2 |
| 8.H3.8 | Locking UI + enable checks | playtest checklist | T2 |
| 8.H3.9 | QA vs upstream diff, regression list incl. CE/H2 | Opus QA 0 blockers | T2 |

Steps 8.H3.1-8.H3.2 need no game process.

## 8. Downloads / sources
No downloads. Existing read-only clones used: `upstream/Reclaimer` (MccHalo3/CacheFileU6.cs, CacheFile.cs, PointerExpander.cs, Common/Gen3/*, Common/TagBlock.cs, TagReference.cs, StringIdTranslator.cs, Gen3/LocaleIndex.cs),
`upstream/Assembly` (Plugins/Halo3MCC/scnr.xml, char.xml, bipd.xml). The Halo 3 Mod Tools (MCC) would give ground truth for fire-team count semantics (Easy/Heroic/Legendary); user decision, not needed to proceed.
ODST: same header family (`daeh` v13, build "May 16 2023"); `H3Map(path, index_bits=17)` opens `halo3odst/maps/{c100,c200,L200,...}.map` (V: tag counts read); scenario block offsets differ (squads block at 0x384 reads 0 there): the ODST agent owns its own offsets.
