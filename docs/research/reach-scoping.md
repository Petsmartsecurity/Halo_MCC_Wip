# Halo: Reach (MCC) scoping research - step 8.REACH.0

Date 2026-12-02. Read-only: MCC install files opened `rb`/mmap only, no game process, no downloads, nothing under `mcc-ap/`, `upstream/`, `tools/run-gates.ps1`, `tools/shared/check_hooks.py` edited. One new artefact outside this doc: Ghidra project `re-projects/reach` (`tools/shared/ghidra_analyze.ps1 -Name reach`, 5 min, exit 0; gitignored). Scratch scripts lived in the session scratch folder (not kept); every number below is reproducible from the recipes in section 3.
Template: `h3-scoping.md`, `h3-kill-path.md`, `odst-ap-design.md`, ADR-007. Tags: **V** verified on the installed files/decompile (source given), **P** public source (file:line, read-only GPL clones `upstream/Reclaimer`, `upstream/Assembly`; nothing copied), **H** inferred, **R** needs the running game, **U** not verified.
Build: `haloreach.dll` 13,229,016 B, sha256 `738dd2d2...b0894` (= `data/build_fingerprint.json`), PE timestamp 1755377633 (2025-08-16), image base 0x180000000, entry 0x7888c4; maps built "Jun 21 2023 15:35:31" = Reclaimer `MccHaloReachU13` (P `Common/Enums.cs`, `[BuildString("Jun 21 2023 15:35:31", "U13")]`).

## 1. Summary
- **Reach is the H3/ODST family with three read-side deltas, not a new problem.** Maps are `daeh` v13, uncompressed (file size == header +8, V on all 12 campaign maps), but the header is **40 KiB (0xA000), not 16 KiB**, and tag/block/dataref pointers are expanded with **+0x50000000** (P `MccHaloReach/PointerExpander.cs`; V by reproduction). `tools/h3/maplib.py` therefore refuses Reach ("cannot locate the section table", V) and needs two profile parameters, nothing else (section 3).
- **The scenario layout is public and matches** (Assembly `ReachMCC/scnr.xml`, V on all maps): squads +0x398 (0x6C B) with **Designer Cells** (+0x54, normal count, character-type block), Templated Cells (+0x60), Spawn Points (+0x3C); no fire teams. Character palette, scripts, expressions, chapters all read (section 4-5). `char.xml` is missing from `Plugins/ReachMCC`; the older `Plugins/Reach/char.xml` layout (Unit @0x14) holds on the MCC maps (V).
- **Hostility is the easiest of any game:** every enemy infantry character (elite, grunt, jackal, skirmisher, brute, drone "bugger", engineer, hunter) resolves to unit team **Covenant (3)**; the Covenant vehicle crews (`null_cov_*`, 137 squads: Banshees, Phantoms) have unit team 0 and are classed by name (section 4, QA M1); humans/Spartans to Human (2). No Flood, no Sentinel. The only allegiance call in every mission init is human<->player (V, 11 maps; m52 repeats it 20 times in reinforcement scripts). Palette entries: 180 resolve to Covenant, 54 to Human; the 36 `null_*`/`reach_moa` entries and the vehicle squads are handled by the section 4 rule.
- **Chapters are not `cinematic_set_title`.** Reach shows its chapter cards through the script `f_hud_chapter(string_id)` -> `chud_show_screen_chapter_title`; 29 distinct chapter titles on 10 maps (V, English text from the map locale: "NOBLE Team", "Skeleton Crew", ...). The engine function stores the string id in a CHUD global; hook shape differs from H3 (section 6).
- **Kill chain is the H3 shape** (V decompile): `unit_die` 0x489aac -> **`actor_died` 0x6aa488** -> `actor_delete(actor, died=1)` 0x6a8828; `ai_kill` reaches `actor_died` from 0x6aa3a8; every other `actor_delete` caller passes died=0. State is thread-local (TLS) as in H3, with different slot numbers/strides. **No H3 signature transfers** (1 of 26 hit; section 6.4).
- **Mission list:** MCC json has 12 entries (10 story, `m70_a` credits, `m70_bonus` Lone Wolf). Pool proposal: 9 story missions (m10..m70); Noble Actual (0 squads), credits (0 squads) cutscene-class; Lone Wolf (77 squads) is a decision (QUESTIONS #22).
- **PLAN item-2 warning (CE mission-select filter):** the B2 selected-game gate already covers Reach if MCC's Reach button label contains "REACH" (section 8). Residual risk is the unverified label only.
- Scope verdict: base support is a third table/row on the shared layer (apworld row, `Traits` row, generated map table, observer `SPECS` entry) plus one fresh static-RE pass on `haloreach.dll` (signatures, load funnel, options layout, TLS slots). Kill side is cheaper than H3 (simple hostility, same chain).

## 2. Install facts (V)
Root `D:/Games/steamapps/common/Halo The Master Chief Collection/haloreach/`: `haloreach.dll` (13,229,016 B), `maps/` (campaign + MP + Firefight + `campaign.map`, `shared.map`, fonts, info), `fmod`, `game_variants`, `map_variants`, `waves`. Exports `CreateDataAccess`, `CreateGameEngine`, `SetLibrarySettings` (same three as halo3/odst).
PE sections (RVA/vsize): `.text` 0x1000/0x91cd0c, `.rdata` 0x91e000/0x1db214, `.data` 0xafa000/0x4359ab0, `.pdata` 0x4e54000, `_RDATA` 0x4eaa000, `.rsrc`, `.reloc`; SizeOfImage 0x4eda000 (`tools/odst/dll_scope.py <dll>`). A TLS directory exists (callback at 0x18091f800, Ghidra log).
Level path strings are **not** in the DLL (only `levels\shared\shared\shared`, `levels\shared\shared\campaign`, `levels\ui\mainmenu\mainmenu`, `%smaps\`, `%s%s.map`; V); the scenario path comes from the map header (`levels\solo\m10\m10`), as H3.

MCC order, ids and names: `data/BuiltInData/HaloReach.json` `CampaignMaps` (V), `careerdb/missionplaylistdb.xml` `<HaloReach>` MRR_P1 lists the same 12 (V; its skull list has 13 skull ids: black_eye, blind, catch, cowbell, famine, fog, grunt_birthday_party, iron, iwhbyd, mythic, thunderstorm, tilt, tough_luck; skulls out of scope).

| n | map | LegacyMapId | MCC id -> proposed display name | bytes | tags | squad groups | squads | zones | palette | spawn pts | designer cells | est. hostile actors, designer / designer+templated | squad class H/F/O/U |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | m05 | 5005 | noble_actual "Noble Actual" | 173,477,888 | 8,813 | 34 | 0 | 0 | 0 | 0 | 0 | 0 | cutscene-class |
| 2 | m10 | 5010 | winter_contingency "Winter Contingency" | 421,261,312 | 16,385 | 40 | 120 | 12 | 26 | 142 | 136 | 214 / 391 | 87/28/5/0 |
| 3 | m20 | 5020 | oni_sword_base "ONI Sword Base" | 350,150,656 | 17,356 | 86 | 145 | 11 | 28 | 176 | 177 | 226 / 332 | 106/39/0/0 |
| 4 | m30 | 5030 | nightfall "Nightfall" | 341,307,392 | 14,664 | 115 | 163 | 10 | 22 | 213 | 225 | 421 / 759 | 152/6/3/2 |
| 5 | m35 | 5035 | tip_of_the_spear "Tip of the Spear" | 403,775,488 | 17,440 | 67 | 156 | 6 | 27 | 181 | 177 | 290 / 502 | 126/30/0/0 |
| 6 | m45 | 5045 | long_night_of_solace "Long Night of Solace" | 495,976,448 | 17,754 | 90 | 174 | 12 | 26 | 395 | 206 | 317 / 408 | 117/47/0/10 |
| 7 | m50 | 5050 | exodus "Exodus" | 409,841,664 | 16,858 | 94 | 245 | 13 | 29 | 403 | 264 | 297 / 506 | 157/88/0/0 |
| 8 | m52 | 5052 | new_alexandria "New Alexandria" | 361,455,616 | 16,165 | 40 | 196 | 12 | 25 | 343 | 202 | 254 / 508 | 138/57/0/1 |
| 9 | m60 | 5060 | the_package "The Package" | 462,856,192 | 19,369 | 46 | 239 | 10 | 27 | 176 | 302 | 488 / 952 | 198/27/0/14 |
| 10 | m70 | 5070 | the_pillar_of_autumn "The Pillar of Autumn" | 418,091,008 | 17,343 | 72 | 157 | 15 | 40 | 200 | 204 | 284 / 346 | 121/29/0/7 |
| 11 | m70_a | 5075 | ..._credits "Credits" | 37,330,944 | 4,335 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | cutscene-class |
| 12 | m70_bonus | 5080 | lone_wolf "Lone Wolf" | 148,185,088 | 12,314 | 13 | 77 | 2 | 24 | 165 | 77 | 205 / 242 | 77/0/0/0 |

Columns from the patched reader (section 3), population = the 10 gameplay maps (1,672 squads). Class uses the amended rule of section 4 (`null_cov_*` = Covenant). "est. hostile actors" = sum over hostile squads of cell Normal Difficulty Count (difficulty flags 0 = all, U), for Designer Cells alone and for Designer + Templated Cells. **Both blocks carry counts** (m10, all squads: 268 designer, 198 templated); **8.REACH.2 QA settled it statically (V):** templated cells are exact copies of the designer cells (name, count, difficulty flags, characters, vehicle) on every gameplay map and no squad is templated-only, so the designer+templated column double-counts. **The scan basis is the designer figure** (`normal_hostile` in `data/reach/actors.json`, which additionally excludes crew-less vehicle/turret cells, QUESTIONS #27); the other column is a cross-check only. Counts are upper bounds, not spawn counts. The first draft said templated cells hold count 0: wrong (QA M1 recount).
Auto-title-casing of MCC ids gives "Oni Sword Base", "Tip Of The Spear", "Long Night Of Solace", "The Pillar Of Autumn": the display names above need a `NAME_OVERRIDE` (QUESTIONS #22).
MCC menu count: the PLAN says "Reach's 10"; the json/playlist have 12 maps (10 story + credits + Lone Wolf). Which of them the UI lists is U (R: the observe run's `Chapter tab setup ... N allocs` line).

## 3. Map format and `maplib` (V unless noted)
| Item | Reach MCC | H3 (maplib today) | Source |
|---|---|---|---|
| magic / version / size | `daeh`, 13, size == file length; flags u32 +0xC = 0x206 | 0x202 | V (12 maps) |
| header length | **0xA000** (section 0 file offset) | 0x4000 | P `MccHaloReach/CacheFileU8.cs` `[FixedSize(40960)]`; V: section 0 lands at 0xA000 |
| section tables | offsets 1228 / 1244 (build >= U10), addresses `+` offset wrap mod 2^32 | same pair | P CacheFileU8.cs; V |
| header fields | tag data +16, file/string tables +32..+68, build +160, scenario +224, virtual base +736 (0x1c5290000 on m10), index ptr +744, partitions +768 | same | P/V |
| **tag pointer expansion** | `(u32 << 2) + 0x50000000` (tags, tag blocks, dataref pointers) | `u32 << 2` | P `MccHaloReach/PointerExpander.cs`; V (blocks/palette/scripts only read correctly with it) |
| tag block / tag ref | 12 B / 16 B (id at +0xC) | same | V |
| stringid | `index_bits=16` resolves `chapter_01`, `ct_courtyard`, `tr_look` | 16 | V |
| locale | `matg` +24 (>= U13), 12 x 80 B language records, English = 0, section-3 addresses; text is **UTF-8** (`Don't` = e2 80 99) | same offset; H3 decodes latin1 | P CacheFileU8.cs; V |
| `campaign.map` / `shared.map` | other layout (flags/offset 0), not needed | same | V |

Reproduction (no file kept): copy `tools/h3/maplib.py`, set `HEADER_LEN = 0xA000`, add 0x50000000 to the three `<< 2` expansions (tag index entry, `block`, `block_at`), then `H3Map(path).scnr()` finds `levels\solo\m10\m10`; tag counts above, `H3Map.find('char')` etc. work.
**Required change to the shared reader (8.REACH.1(a)):** two constructor parameters, `header_len=0x4000` and `ptr_magic=0`, plus a UTF-8 option for locale text. Existing H3/ODST output must stay byte-identical (golden tests `test_h3_maplib.py`, `test_h3_enum.py`, `test_odst_missions.py`).

## 4. Scenario layout, AI placement and identity
Offsets (P Assembly `Plugins/ReachMCC/scnr.xml`; V by block counts on 11 maps; scnr baseSize 0x858):
| Block | scnr offset | element | Notes |
|---|---|---|---|
| Squad Groups | +0x38C | 0x28 | name[32], parent i16 +0x20 |
| Squads | +0x398 | 0x6C | name[32], flags u32 +0x20 (bit 4 "Initially Placed", bit 7 "Squad Is Runtime"), **team i16 +0x24** (enum: default 0, player 1, human 2, covenant 3, brute 4, mule 5, spare 6, covenant player 7), parent group +0x26, initial zone +0x28; **Spawn Formations +0x30 (0x54)**, **Spawn Points +0x3C (0x7C)**, wave filter +0x48, squad template name/tag +0x4C/+0x50, **Designer Cells +0x54 (0x6C)**, **Templated Cells +0x60 (0x6C)** |
| Cell | in squad | 0x6C | name stringid +0, difficulty flags u16 +4, **Normal Difficulty Count i16 +0x10**, Character Type block +0x14 (0x10 B: difficulty u16, character palette index i16 +0xC, chance +0xE), weapons/equipment blocks, vehicle type +0x46 |
| Spawn Point | in squad | 0x7C | difficulty flags +0, name stringid +0xC, cell index i16 +0x10, position +0x14, flags +0x30, **character type index i16 +0x32**, weapon/vehicle indexes, swarm count +0x40, actor variant +0x44 |
| Zones | +0x3A4 | 0x40 | |
| Character Palette | +0x3EC | 0x10 | tag refs to `char` |
| Script strings dataref / Scripts / Expressions | +0x41C / +0x430 (0x18) / +0x504 (0x18) | | section 5 |
| Cutscene Titles | +0x484 | 0x30 | name stringid +0 (objective/prompt texts, **not** the chapter cards) |
Character -> team (V on m10 and the 10 maps): `char` +0x14 Unit tag ref -> `bipd` Default Team u16 **+0x16C** (P `ReachMCC/bipd.xml`); characters without a Unit (`grunt_heavy`, `elite_ultra`, ...) inherit through Parent Character (+0x4). Counts: palette entries resolve to team 3 (180: brute, bugger, elite, engineer, grunt, hunter, jackal, skirmisher variants), team 2 (54: Spartans, troopers, civilians), team 0 (36: `null_*` flying/default units, `reach_moa`), team 5 (2: `mule`), unresolved 2. Explicit squad team: 1,279 default, 292 covenant, 71 human, 29 player, 1 mule.
**Differences from H3 that matter:** (a) cells (Designer/Templated) instead of fire teams with starting locations; the placeable actors are spawn points + cell counts; (b) `Squad Is Runtime`, spawn formations, squad templates (`sqtm`) and wave filters are Firefight/script machinery that H3 lacks; (c) **no squad is "Initially Placed"** in any campaign map (V, 0 of 1,672 gameplay-map squads) - every squad is `ai_place`d by script (171 `ai_place` calls in m10 alone), the ODST/H3 situation; (d) designer vs templated cells: 88 of 120 m10 squads carry both; which set the engine spawns from is U/R.
**Identity (H):** (map, squad index, squad name) with cell index as sub-key, ADR-001 style, "pick N of the spawn points" engine-chosen -> no per-actor identity. Death-time squad identity: actor +0x3c squad handle (V from `actor_delete`), the location-name equivalent of H2's actor +0x38 is open (R/next step).
**Hostility rule (H, amended after QA M1).** The first draft ("squad team, else the characters' unit team; team 0 = other") left **137 default-team squads** that use `null_cov_flying` / `null_cov_default` (Banshees, Phantoms, forks, shades; e.g. m10 `outpost_banshees`, m20 `sq_return_phantom_1`) as "other", because the `null` unit's Default Team is 0 (V: 36 palette entries resolve to 0: `null_cov_*`, `null_human_*`, `reach_moa`). Evidence that the tag name carries the side: the palette has the paired names `null_cov_default/flying/flying_space` and `null_human_default/flying/flying_space`, i.e. side-specific vehicle-crew placeholders (V names), and the 137 squads are the ones that sit in Covenant encounters (H; the live team of such actors is R). Rule: character team = unit Default Team, except **`null_cov_*` -> 3 and `null_human_*` -> 2 by tag name** (parent chain as before); `reach_moa` stays 0 (ambient). Squad class: explicit squad team if not default; else over its characters (designer cells, templated cells, spawn points): **hostile if any character is team 3 or 4**, friendly if any is 1 or 2 and none hostile, other = {0, 5, 6, 7}, unknown = no character resolves. V recount on the 10 gameplay maps: the 137 squads become hostile (m10 2, m20 8, m30 1, m35 4, m45 10, m50 30, m52 36, m60 22, m70 18, m70_bonus 6), and **no default-team squad mixes Covenant and human characters** (0 of 1,672), so "any hostile" equals "majority" and mixed squads such as `grunt` + `null_cov_flying` are unambiguous. 35 squads with no resolvable character stay unknown. R for the observe sheet (and K): log the live team of vehicle pilot/passenger actors; whether killing the pilot, the vehicle, or both counts is a K decision. Other doubts: team 7 "covenant player" / 5 "mule" U; `ai_allegiance_break` can turn humans hostile (m10 `witnesses_player_kills`); civilians/Marines (team 2) are never counted; m52 flips human/player 20 times in reinforcement scripts (U); no Flood in Reach. **This rule is what 8.REACH.2 implements.**

## 5. Missions, chapters and scripts (V)
Script walker (H3 `Scenario` shape, adapted): Scripts block +0x430, **0x18 B** `{stringid name, type i16 +4, return i16 +6, root datum +8, params block +0xC}` (H3: 0x34 B with a char[32] name); expressions +0x504, 0x18 B `{salt, opcode, value type u16 +4, node type u16 +6, next datum +8, string offset +0xC, value +0x10}` = the same node shape as H3 (types 8 group, 9 function name, **10 script call: its value is a child to walk, H3's walk followed only 8**); script strings dataref +0x41C with ptr at +0xC (+0x50000000). Scripts per map: m10 853, expressions 41,314; function names resolve (`ai_place` 171, `game_won` 2, ...).
Per-mission facts from the scripts (owner script and type in brackets; 0 = startup, 1 = dormant/wake, 3 = static):
| map | `game_won` callers | `ai_allegiance` | segments (`data_mine_set_mission_segment`) | insertion points unlocked |
|---|---|---|---|---|
| m05 | `end_mission`, `m05` [0] | human<->player [m05] | 1 | 0 |
| m10 | `end_mission`, `outpost_int_start` [1] | [m10] | 5 | 2 (+ coop resume) |
| m20 | `end_mission`, `f_roof_main` | [swordbase] | 7 | 2 |
| m30 | `end_mission`, `recon` [0] | [recon_allegiances] | 7 | 2 |
| m35 | `end_mission`, `enc_spire` | [m35_startup] | 9 | 2 |
| m45 | `end_mission`, `space` [0] | [space] | 11 | 2 |
| m50 | `end_mission`, `starport_objective_control` | [manassas] | 9 | 2 |
| m52 | `end_mission`, `m52_cin_end` | 20 calls | 1 | 0 |
| m60 | `end_mission`, `m60_cin_end` | [m60_mission] | 13 | 2 |
| m70 | `end_mission`, `f_cannon_cruiser` | [package] | 10 | 2 |
| m70_a | `end_mission`, `credits` [0] | none | 1 | 0 |
| m70_bonus | `end_mission`, `f_hill_objective_control` | [sundance] | 1 | 0 |
Each non-cutscene map ends through its own `game_won` plus the shared `end_mission` (H: the generic `f_end_mission` erases all AI first, `ai_erase_all`).
**Chapters (V):** `f_hud_chapter(string_id)` calls in reachable scripts (owners: `chapter_0N_start`, `tit_*`, `title_*`, `ct_title_act*`, `show_chapter_title_*`; all type 1/3 woken scripts; reachability of every one is H):
| map | chapter string ids -> English text (locale) |
|---|---|
| m10 | chapter_01 NOBLE Team; chapter_02 Rebels Don't Leave Plasma Burns...; chapter_03 Skeleton Crew |
| m20 | ct_courtyard The Best Defense...; ct_valley Get the Hell Off My Lawn!; ct_return Minimum Safe Distance; ct_sword Office of Naval Intelligence |
| m30 | ct_quiet ...Too Quiet; ct_mule Let Sleeping Dogs Lie; ct_settlement I'll Just Leave This Here... |
| m35 | chapter_01 Tempest Perimeter; chapter_02 Hand Over Fist; chapter_03 The Spire |
| m45 | ct_beach First Floor: Aliens, Beaches, Secret Launch Stations; ct_wafer Operation: Upper Cut; ct_corvette and ct_corvette_alt: both "And the Horse You Flew In On..." (duplicate: one chapter or two, U) |
| m50 | ct_act1 The Devil His Due; ct_act2 Too Close to the Sun; ct_act3 I Should Have Become a Watchmaker |
| m52 | ct_start Fly by Night; ct_final Last One Out... Turn Out the Lights |
| m60 | ct_start Torch and Burn; ct_courtyard Latchkey; ct_ice_cave This Cave is Not a Natural Formation |
| m70 | ct_dirtroad Once More unto the Breach; ct_blockade This Town Isn't Big Enough; ct_wall Shipbreaker; ct_platform Keyes |
| m70_bonus | ct_hill There'll be Another Time... |
29 distinct titles (30 string ids), max 4 per mission (fits the ADR-007 `B+10+k`, k 1..9). The scenario's own `Cutscene Titles` block holds prompts/objective texts ("DEFEND COURTYARD") and `cinematic_set_title` cinematic captions, not the chapter cards. A 4th `f_hud_chapter` node without a string argument exists in m10 (`f_end_mission_ai`; a script reference, U). The stringid *value* differs per map (m10 `chapter_01` = 0xdd60); the key must be (map, string name), frozen like H3's `K_ORDER` (append-only). `f_hud_chapter` also exists as a script, so insertion-point restarts can replay a title (dedupe on the AP side, as H3).
Cutscene-class (always playable, no checks, as Arrival/Epilogue/The Heretic): m05 Noble Actual (0 squads, 2 `ai_place` calls only), m70_a Credits (0 squads). Lone Wolf is the open one (QUESTIONS #22).
Proposed ids (ADR-007 scheme, digit 6, already reserved in `constants.py:4`): mission n = MCC order 1..12, `B = 600000 + 1000*n` (Access item and `<mission> Complete` location), chapter `B+10+k`, `B+21/22` skulls reserved, kill ids `1_000_000_000 + 6*10^7 + (100+n)*10^4 + k` (max 1,061,129,999 < 2^31).

## 6. `haloreach.dll`
### 6.1 Script-function table (V, `tools/odst/dll_scope.py`)
The "entry (rdata RVA)" column is the **name-pointer field**; the entry starts 8 bytes earlier (the per-function pointer array at 0xa28d40 points at entry = RVA - 8, e.g. `game_won` entry 0xa143a0). Account for this in R1/FX.
Same entry shape as H2/H3/ODST: `[u64 return type][name*][0][parser 0x180198f2c][evaluate][0][0][arg descriptor]`; one parser RVA for all entries (H3 0x1e1bac). Evaluate takes `(short fn_index, u32 args handle, bool)`: args resolved by `0x865e8(handle, argc = table[idx]+0x38, descriptor = table[idx]+0x3a, flag)` and released by `0x85de0`; the per-function table pointer array is at RVA 0xa28d40.
| Function | entry (rdata RVA) | evaluate | impl it reaches (V decompile) |
|---|---|---|---|
| `game_won` | 0xa143a8 | 0x1b0810 | checks `0x586c4()` and `G[0x1eab8]==0`, sets `G[0x1eac0]=1`, calls **`game_won_impl` 0x59330** (sets `G[0x1eab8]=1`, win time `G[0x1eabc]`; G = TLS slot +0x48; mode byte `G+0x10`); 0x59330 also has 4 other callers (0x35538, 0x7ba58, 0x18cf9c, 0x3a3ee4: classify before using it as the lock/complete point, H) |
| `game_lost` | 0xa14358 | 0x1b0860 | |
| `ai_kill` / `ai_kill_silent` | 0xa209e8 / 0xa20998 | 0x1a16e4 / 0x1a1730 | `0x6c2d28(ai ref, silent, skip)` -> per actor `0x6aa3a8(actor, silent, flag, is-current-actor)` |
| `ai_erase` / `ai_erase_all` | 0xa20728 / 0xa20868 | 0x1a17c8 / 0x1a18a0 | per actor `0x6aa324(actor, 0)` -> `actor_delete(actor, 0)` + unit delete |
| `ai_place` | 0xa20e98, 0xa20ee8 | 0x1a116c | |
| `ai_living_count` | 0xa1fac8 | 0x1a2678 | |
| `unit_kill` / `_silent` | 0xa23858 / 0xa23808 | 0x19dd8c / 0x19dde8 | `0x47caa8(unit, 0, 1, 2, 0)`: `unit+0x138 \|= 0x20` (0x60 silent), mark 0x46c854 |
| `object_destroy` | 0xa27068 | 0x19a738 | |
| `cinematic_set_title` | 0xa15668 | 0x1af610 | `0xd388c(title i16, 0)` (cinematic captions, not chapters) |
| `chud_show_screen_chapter_title` | 0xa102d8 | 0x1b45b4 | writes the string id (u32) to `[TLS+0x5b0] + 0x16c` (**inlined store; no impl function**) |
| `chud_show_cinematic_title` | 0xa08e18 | 0x1b7bb0 | |
| `data_mine_set_mission_segment` | 0xa0ccc8 | 0x1b5b4c | `0x1990a0(str)` -> `0xdb578` |
| `game_insertion_point_unlock` | 0xa140c8 | 0x1b09bc | range check `< 0xc`, mode byte |
| `game_difficulty_get` | 0xa18678 | 0x1ad53c | `max(1, 0x58afc())` (difficulty getter = H3 `game_difficulty_get_real_impl`) |
| `ai_allegiance` / `_break` | 0xa20328 / 0xa200a8 | 0x1a1d84 / 0x1a1e20 | |
| `game_level_advance`, `game_level_prepare` | absent | | Reach has no ODST-style hub |

### 6.2 Kill chain (V decompile + XrefsTo; names are ours)
| Function | RVA | Role |
|---|---|---|
| `unit_die` (H) | 0x489aac `(unit handle, ?, char)` | unit death handler (callers 0x47d855, 0x4886f3, vtable data 0x4e7e744); calls `actor_died` at 0x489f6d |
| **`actor_died`** | **0x6aa488** `(actor handle)` | drops grenades/equipment (RNG at `[TLS+0x658]`), ends with `actor_delete(actor, 1)` at 0x6aa99b; **only 2 callers**: 0x489f6d (`unit_die`) and 0x6aa45c (`ai_kill` per-actor `0x6aa3a8`, only when its 4th arg, "is the currently updating actor", is 0) |
| **`actor_delete`** | **0x6a8828** `(actor, died)` | notifies behaviours, clears squad links, frees the datum; `died != 0` bumps the per-squad/character kill counter (end of the decompile). Callers: 0x6aa488 (died=1); 0x6aa324 erase, 0x6a5480, 0x6a7930, 0x71c5d4 (x2), 0x72eb34, 0x721fd0, 0x6923cc (died=0 in decompile text) |
| `ai_kill` worker / per actor | 0x6c2d28 / 0x6aa3a8 | |
| `ai_erase` per actor | 0x6aa324 | |
So **kill = `actor_died` entry (`actor_delete` with died=1), erase = `actor_delete(died=0)`**: the H3 discrimination (h3-kill-path section 3) carries over unchanged; script `ai_kill` is separated by the `0x6aa3a8` frame as in H3 (R: confirm in telemetry). Caveat (QA m9): `0x6aa3a8` with its 4th argument non-zero only sets the unit kill flag and does not call `actor_died`; that script kill later surfaces through `unit_die` 0x489f6d and is indistinguishable by return address (H3 had the same case): add to the R1/K telemetry list.
### 6.3 Runtime state: thread-local, not fixed globals (V)
Every function loads `ThreadLocalStoragePointer[_tls_index]` (`_tls_index` global at RVA 0xc17b18, a RIP-relative operand in signatures). Slots: **+0x08 actors** (element base at `[slot+0x50]`, stride **0xd00**; H3 0xaa0), **+0x10 object headers** (stride 0x18; H3 slot +0x38), **+0x40 squads** (stride 0xec; H3 +0x50, 0xb0), +0x30 AI globals (byte +1 = AI active), **+0x48 game globals** (`+0x10` mode, `+0x1eab8` won, `+0x1eac8` flag bits; H3 +0xfb80), +0x658 RNG, +0x5b0 CHUD. Actor fields: **+0x1c unit handle**, +0x24 second handle (vehicle-class, flag bit 2 of +6), **+0x3c squad handle**, behaviour stack +0x2a0; unit object: +0x138 flags (|0x20 kill, |0x60 silent kill), +0x34a/+0x34b weapon handles. These differ from H3 everywhere; they must be re-derived per hook, never copied (H3 numbers live in `h3_symbols.json`).
### 6.4 Signatures and what does not transfer (V: `sigscan.py`, installed build, first unique prefix)
| Function | RVA | Signature (RIP operands wildcarded) |
|---|---|---|
| `actor_died` | 0x6aa488 | `48 8B C4 48 89 58 10 48 89 70 18 48 89 78 20 55 41 54 41 55 41 56 41 57 48 8D 6C 24 80 48 81 EC 80 01 00 00 0F 29 70 C8 44` |
| `actor_delete` | 0x6a8828 | `88 54 24 10 89 4C 24 08 55 53 56 57` (12 tokens: lengthen in R1) |
| `unit_die` | 0x489aac | `48 89 5C 24 18 55 56 57 41 54 41 55 41 56 41 57 48 81 EC 80 00 00 00 0F 29 74 24 70 48 8B 05 ? ? ? ? 48 33 C4 48 89 44 24 60 65` |
| `ai_kill` per actor | 0x6aa3a8 | `48 89 5C 24 08 48 89 6C 24 10 48 89 74 24 18 57 41 56 41 57 48 83 EC 30 44 8B 15` |
| `game_won_impl` | 0x59330 | `48 83 EC 28 8B 0D ? ? ? ? 45 33 C9` (13 tokens: lengthen) |
| cache header magic compare | 0xcdb5b | `81 39 64 61 65 68` (unique here, also in halo3/odst: the cross-game cache-loader anchor) |
H3 signature replay (`data/halo3/h3_base_hooks.json`, 26 entries): **1 of 26 matches** (`engine_slot2_start`, at 0xf118), i.e. only plumbing; the H3 table does not transfer. Load funnel (H): `main_game_load_map` 0xa364c (string xref `main_game_load_map failed for '%s'` 0xa39b9; options struct +0x3c / +0x40 / +0x44 path like H3, difficulty +0x1e0 U) <- 0xa2e80 (load/start, callers 0x16c67, 0xa2e65 in 0xa2d50, 0xa4066 in 0xa3ffc); not yet classified as `main_game_start` / `change_immediate`.

## 7. What the shared layer reuses (ADR-007)
| Piece | Reach |
|---|---|
| ADR-007 ids/pool/goal/locking/D7/D9 rules | reuse as written: digit 6, n = MCC order, `Complete`/`Access` = `B`, chapter `B+10+k`, cutscene-class missions always open, fail-closed (D7), always back to the menu after a win (D9) |
| `games.py` registry | one row `GameDef("REACH", "reach_enabled", "reach_final_mission", random_value, 2, "reach_final_mission", "reach_enabled", True)`; option value = MCC n (2..10 story; Lone Wolf n=12 is outside that range: see #22); generated `haloreach_location_data.py`; `LEVEL_DATA` rows; append LAST to `GAMES` |
| `tools/shared/apworld_missions_gen.py` | thin `tools/reach/gen_apworld_missions.py` wrapper (as ODST) |
| `gen3_lock_logic.h` `Traits` + `MissionAccess` | `Decode` already accepts digits 2..6, `SetFinal/SetCompleted/SetOff` digits 1..6 (V `gen3_lock_logic.h:62-100`); needs a Reach `Traits` row + generated `reach_map.h` (code, n, map id 5005..5080, cutscene flag, id, name) + chapter rows keyed by (code, string name) instead of title index; launcher `GameProgress` table-driven, new `REACH_COMPLETED/FINAL/OFF` lines, `ParseMissionLoad`/`GameOfLocation` learn `levels\solo\m10\m10` |
| `module_observer` + `check_hooks.py SPECS` | one `ModuleObserver` for `haloreach.dll`, one `SPECS` entry and `data/reach/reach_symbols.json`; hook set in 9 (R1 chooses exact set) |
| `tools/h3/maplib.py`, `Scenario`, `enum_actors`, `build_missions` | maplib: 2 params (section 3). Scenario/enum: new layout tables (squad/cell layout, script block shape, chapter source), shared walker; section 10 |
| D7/launcher fail-closed, `observe_logging` switch | unchanged |
| MCC reload (QA m7) | **every** `haloreach.dll` hook (observe, B lock, K, FX), not only O, installs through `ModuleObserver` and its stale-entry (MH_ForgetHook) path (mcc-ap-expert LESSONS 2026-12-02); `kMaxHooks = 16` in `module_observer.h`, so observe + lock + kill + FX may approach it (budget in R1) |
Not reusable: the H3 signatures/offsets/TLS slots, `cinematic_set_title_impl` chapter hook (Reach: evaluate 0x1b45b4 or the stored string id), the title-index chapter key, the fire-team enumerator, Flood/sentinel/allegiance-class logic.

## 8. PLAN item 2: the CE mission-select filter and Reach's 10 missions
Facts: `mission_select_block.cpp:607` re-runs the list unfiltered only when `totalAllocs <= 8 || > 20`; 10 missions = 20 allocs (2 per item) = **not** re-run, so without a gate the CE index-based filter would hide Reach entries by index (V code read; "2 allocs per item" per the in-file comment, H for Reach's UI). With MCC listing 11 or 12 Reach entries (json has 12) it would exceed 20 and be re-run anyway (R: count unknown).
**Covered already by the H3 B2 gate:** `mission_select_logic.h` `IsNonCeGameLabel` matches the token `"REACH"` (also `HALO 2/3/4`, `ODST`), `DetourMenuNav` stores it when the last navigated game button is a game title (`mission_select_block.cpp:485`), and `CeFilterMayRun(screenId, lastGameIsNonCe)` returns false for it (`:590`); the native test checks `"HALO: REACH"` and `"Halo Reach"` (`tests/test_gen3_lock.cpp:348`). What is NOT verified (U): the real label MCC puts on the Reach button (string id `HALOREACH` exists in `BuiltInData/Frontend.json`, its text is localised and not in the install files I read). Needed from the first Reach observe session: the `[nav] Button: '...'` line and the `... (CE mission filter off)` console line (the H3 observe sheet already asks for `[nav]` lines). If the label does not contain "REACH" the filter stays on: add the exact label to `kTokens` (a T1 change with its test) before any Reach seed is played. **QA m2:** the fix must also change `IsGameTitle` (`mission_select_block.cpp:437`), a case-sensitive `strstr(label, "HALO")`: a label like "Halo Reach" never reaches `IsNonCeGameLabel` (the `"Halo Reach"` check in `test_gen3_lock.cpp:348` does not exercise that path) and `g_lastGameIsNonCe` keeps the previous game's value. So the fallback is `IsGameTitle` (case-insensitive) + `kTokens`, not `kTokens` alone. The observe sheet must capture `[hook] Navigating to game: ... (CE mission filter off)`. Counts: 12 entries = 24 allocs and 11 = 22 re-run unfiltered anyway; only exactly 10 (20 allocs) needs the gate. A Reach mission-list UI lock is a separate optional step (like H3's B4, mechanism shared, list index table per game).

## 9. Risks and open points
1. Reach engine is an older/different revision than H3: no signature or struct number transfers; the load funnel (`main_game_start` / `change_immediate` analogues, the options layout, the TLS slot numbers) is a fresh R1 pass (T2, same method as odst-base-hooks).
2. `game_won_impl` 0x59330 has 4 non-script callers; `game_won` evaluate pre-read of `G[0x1eab8]` is the once-per-start guard, but win vs Firefight/other callers is H until classified (Reach Firefight is on other map files, mode byte as ODST, U).
3. Chapters need (map, string name) keys, UTF-8 text, a frozen k order, and a rule for `ct_corvette_alt`; whether `f_hud_chapter` replays on insertion-point restarts/reverts is R.
4. Designer vs templated cells (88 of 120 m10 squads have both) and squad-template counts: the scan basis for kill checks needs the real spawn behaviour (R, telemetry), exactly as H3's Easy/Heroic/Legendary counts.
5. Hostile class: team 5 `mule` and team 7 semantics, `ai_allegiance_break` turning humans hostile, civilians/Marines (team 2) are never counted; m52 allegiance churn (20 calls) U.
6. MCC menu count and Lone Wolf/Credits availability/unlock state U (R). Lone Wolf is forced-difficulty in vanilla (H, unverified); a forced difficulty would affect the difficulty-aware basis.
7. Reach skulls/Legendary-only items and Firefight are out of scope; the DLL has no `OnSkullClaimed`-style string checked (U).
8. Licensing as H3: Reclaimer/Assembly GPL-3.0 read-only references, no code copied; no EAC contact.
9. Maps are 37-496 MB: tools must mmap.

## 10. Plan (same shape as PLAN item 3; T2 = Opus QA, T1 = gates + diff read)
Order: 1, 2, R1, **O, A**, B, K, FX (QA m6: the observe session confirms the menu count, Lone Wolf availability and that `f_hud_chapter` fires per chapter, including `ct_corvette_alt`, before the apworld row freezes Complete/chapter ids; if A is built earlier it stays unreleased/experimental until O's session). The gate `HALOAP_EXPERIMENTAL=1` applies to the Reach row as for H2/H3/ODST.
Order after the ODST work (QUESTIONS #19/#20 defaults stand) and without disturbing any open playtest.
| Id | Step | Done when (scripted) | Tier |
|---|---|---|---|
| 8.REACH.1 | **Lift shared tool parts (PLAN item 1 / ponytail finding 10)**, byte-identical for H2/H3/ODST: (a) `tools/shared/gen3_maplib.py` = the H3 reader with `header_len` + `ptr_magic` parameters, `tools/h3/maplib.py` becomes a thin wrapper; (b) `tools/shared/scnr_script_walk.py`: block layout dataclass (`scripts offset/size/name kind`, `exprs`, `strings`), the group/call/script-call node walk (follow value for node types 8 and 10), `calls()`, `owners()`, `allegiances()`, locale `english()` (+ utf-8 flag); (c) `tools/shared/missions_common.py`: `strip_line_comments`, `campaign(mcc, json)`, `display_name(prefix, overrides)`, K_ORDER freeze/assign, `to_json`, the `--check` CLI; (d) `tools/shared/actors_common.py`: team-enum/hostility class tables, `char_info` parent chain, `RULE` text, JSON assembly. Per-game files keep only layout tables. Registry rows updated | every golden fed by maplib/enum/missions output unchanged (`test_h2_*`, `test_h3_*`, `test_odst_*`, `test_gen_apworld_missions`, `test_gen_h3_map`, `test_gen_apworld_kills`); no diff in `data/halo2|halo3|odst` | T1 |
| 8.REACH.2 | Reach data: `tools/reach/build_missions.py` (12 maps, `f_hud_chapter` chapters, frozen `K_ORDER` keyed by string name, `NAME_OVERRIDE`), `tools/reach/enum_actors.py` (squads/cells/spawn points, hostility rule section 4), `data/reach/missions.json`, `actors.json`, golden + maplib tests (skip without MCC), `tools/reach/gen_shared_missions.py` -> `HaloAP_Shared/shared/reach_map.h` (gate `shared-reachmap`) | tests + `--check`; counts in section 2 reproduced; registry rows | T1 |
| 8.REACH.R1 | Static RE of `haloreach.dll` (Ghidra project exists): load funnel (`main_game_start`, `change_immediate`, queued-path caller, options layout, difficulty, map id, path), `game_won_impl` caller classification, TLS slot numbers from prologues, chapter-title evaluate hook point and argument read, segment/insertion-point functions, lengthened unique signatures + call-site/anchor facts -> `docs/research/reach-base-hooks.md`, `data/reach/reach_symbols.json` | every RVA reproducible with `ghidra_query.ps1`; `sigscan` unique | T2 |
| 8.REACH.O | Observe build: `ModuleObserver` spec for `haloreach.dll` (mission start/load, `game_won_impl` + `G[0x1eab8]` pre-read, chapter evaluate, segment, `actor_died`, optional `unit_die`/`actor_delete` for telemetry), `SPECS` entry in `check_hooks.py` + symbols json, `reach_observe_logic.h`, native tests; playtest sheet incl. a **CE -> Reach -> CE -> Reach menu round trip** (QA m7: hooks reinstall, no stale-entry or duplicate lines; the same hook-install path serves every later Reach hook) and (log `[nav] Button`, `[hook] Navigating to game`, allocs count, map ids, chapter string names, kill/erase counts, difficulty) | `hook-symbols`, `native-tests`, `mod-build` full gate; user session | T2 |
| 8.REACH.A | apworld Reach row: `GameDef("REACH", ...)` (experimental), `haloreach_location_data.py` from `data/reach/missions.json` via the shared generator (+ `--check` gate `reach-missions`), `LEVEL_DATA` rows, options `reach_enabled` / `reach_final_mission` (default The Pillar of Autumn, random among story missions), frozen id table test, CE/H2/H3/ODST seeds byte-identical | `run-ap-tests` + new `test_reach.py`; stays unreleased until O's session confirms the chapter list | T2 |
| 8.REACH.B | **First an ADR-007 Reach addendum (QA m8):** Reach chapters are keyed by (map, string name) and the stringid *value* differs per map (m10 `chapter_01` = 0xdd60), so the pipe line is not `CHAPTER:<idx>` and `reach_map.h` needs per-map chapter value rows (or the launcher receives the string name); a protocol change is T2. Then locking + completion + chapters: Reach `Traits` row, `reach_map.h`, launcher `GameProgress`/pipe tags/`ParseMissionLoad`/`GameOfLocation`, block-from-first-build rule per ADR-007 D5/D7/D9 at the queued path found in R1, `H3`-style `REACH_COMPLETED/FINAL/OFF`; add `kTokens` fix if the label is not "REACH"; optional Reach mission-list UI lock later | full gate; user playtest sheet | T2 |
| 8.REACH.K | Kills: hook `actor_died` (kill) / `actor_delete(died)` (erase) per R1, scan basis from `actors.json` (70% of the hostile scan, ADR-001 amendment), `kill_ids` per-game range for digit 6, catalog + identity ADR (squad name + cell), apworld/launcher kill tables; telemetry to settle designer-vs-templated cells and script-kill discrimination | catalog gate fresh/append-only, id-agreement test | T2 |
| 8.REACH.FX | Effects column for Reach (ADR-006): `check_effect_commands` equivalent on the Reach script table (table shape section 6.1), per-game cells; completeness rule keeps slots out of mixed seeds until implemented | gate | T2 |

## 11. Sources
Reclaimer (read-only): `Reclaimer.Blam/Blam/MccHaloReach/CacheFileU8.cs` (header offsets, 40 KiB, locale offset), `PointerExpander.cs` (0x50000000), `Common/Enums.cs` (U13 build string), `Common/Gen3/TagAddressTranslator.cs`, `SectionAddressTranslator.cs`. Assembly (read-only): `Plugins/ReachMCC/scnr.xml` (squads :4346, groups :4339, zones :4914, palette :5133, script strings :5283, scripts :5284, expressions :5881, titles :5689), `bipd.xml:399` (Default Team), `Plugins/Reach/char.xml:13-15` (Unit/Creature refs), `Plugins/Reach/sqtm.xml`. Install: `data/BuiltInData/HaloReach.json`, `data/careerdb/missionplaylistdb.xml`, `data/BuiltInData/Frontend.json`. Fork: `mcc-ap/HaloAP_DLL/hooks/mission_select_logic.h`, `mission_select_block.cpp`, `gen3_lock_logic.h`, `mcc-ap/apworld/halo_mcc/games.py`, `data/constants.py`. No downloads.
