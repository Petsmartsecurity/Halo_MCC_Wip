# Phase 8 H2.3 - Halo 2 AI enumeration

Output: `data/halo2/actors.json` (generator `tools/h2/enum_actors.py`, test `tests/test_h2_enum.py`, offset self-check `tools/h2/xmldef.py`).
Regenerate: `python -I tools/h2/enum_actors.py "<MCC>/halo2/h2_maps_win64_dx11" data/halo2/actors.json` (about 5 s; byte-identical, golden-tested).
Offline only; maps opened read-only one at a time.

## Per-mission table (generated from the JSON)
Counts are squad-declared `Normal Difficulty Count` / `Insane (legendary) Difficulty Count`; "Hostile" columns sum only squads classed hostile.
| Map | Squads | Hostile | Friendly | Other | Unknown | Locations | Hostile normal | Hostile legendary | All normal | All legendary |
|---|---|---|---|---|---|---|---|---|---|---|
| 00a_introduction | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 01a_tutorial | 6 | 0 | 5 | 0 | 1 | 27 | 0 | 0 | 17 | 17 |
| 01b_spacestation | 117 | 89 | 28 | 0 | 0 | 297 | 149 | 158 | 183 | 187 |
| 03a_oldmombasa | 132 | 95 | 35 | 0 | 2 | 376 | 269 | 275 | 353 | 359 |
| 03b_newmombasa | 93 | 64 | 27 | 0 | 2 | 234 | 142 | 144 | 209 | 211 |
| 04a_gasgiant | 146 | 106 | 26 | 12 | 2 | 352 | 237 | 237 | 322 | 322 |
| 04b_floodlab | 149 | 116 | 13 | 17 | 3 | 730 | 624 | 624 | 712 | 712 |
| 05a_deltaapproach | 197 | 181 | 16 | 0 | 0 | 620 | 522 | 522 | 564 | 564 |
| 05b_deltatowers | 157 | 147 | 10 | 0 | 0 | 554 | 380 | 380 | 404 | 404 |
| 06a_sentinelwalls | 113 | 72 | 11 | 28 | 2 | 557 | 218 | 222 | 295 | 301 |
| 06b_floodzone | 170 | 83 | 29 | 36 | 22 | 560 | 242 | 242 | 394 | 396 |
| 07a_highcharity | 252 | 216 | 17 | 0 | 19 | 752 | 438 | 447 | 465 | 474 |
| 07b_forerunnership | 78 | 77 | 1 | 0 | 0 | 291 | 277 | 277 | 278 | 278 |
| 08a_deltacliffs | 85 | 55 | 29 | 0 | 1 | 226 | 144 | 144 | 212 | 212 |
| 08b_deltacontrol | 112 | 64 | 41 | 2 | 5 | 273 | 155 | 157 | 254 | 254 |
| **Total** | **1807** | **1365** | **288** | **95** | **59** | **5849** | **3797** | **3829** | **4662** | **4691** |

Hostile total: **1,365 squads** (orchestrator fix: 08b humans are allies, 6 squads moved to friendly; breakdown below predates it) (472 prophet-team, 454 covenant, 261 flood, 159 heretic, 15 covenant+prophet mixes on Chief maps, 10 human on Arbiter maps),
Summed hostile actor counts are in the table. Of these, 1,342 have >=1 starting location and a count >0; 11 have counts but no locations; 16 have locations but counts 0
(script-spawned or unused); 13 have no locations (separators like `--- NEW CITY ---` and script-spawned squads; each carries the note "no starting locations").
42 hostile squads have different normal vs legendary counts. "Other" = 95 (94 sentinel + 1 mixed friendly/hostile squad in an Arbiter map).

## Player-relative hostility (revised after orchestrator review)
Hostility depends on who the player is. **Hero is not derivable from map data**: `matg.xml:1066-1109` Player Representation (Third Person Unit +0xB0) is one global list shared by all maps,
and the scenario (`scnr.xml:1118` Player Starting Profile, `:1133` Player Starting Locations) has no hero field (only MP team designators). So an explicit table (source **U**, our campaign knowledge),
pinned by a test and recorded as `player_hero`/`player_team` per mission in the JSON: Arbiter = 04a_gasgiant, 04b_floodlab, 06a_sentinelwalls, 06b_floodzone, 08a_deltacliffs, 08b_deltacontrol (player_team `covenant`); Chief = the rest (`human`).
Resolved team of a starting location = squad Team (scnr Squads +0x24) if not `default`, else Default Team (+0xC0) of the effective character's unit (location char idx +0x20 if >=0, else squad char idx +0x36) via char Unit (+0xC) | Creature (+0x14) | Parent (+0x4); else the vehicle's.
- Chief missions: hostile = covenant, prophet, flood, heretic; friendly = human, player.
- Arbiter missions: hostile = heretic, prophet, flood, human; friendly = covenant, player.
- other = sentinel (94 squads, recorded, catalog decision later) and unusedN; unknown = unresolved (59 squads, each with a note; 13 of them have counts>0 and no character in the scenario).
A squad is hostile/friendly only if all its locations agree, else `other` + note `mixed`. Flood and sentinels are kept with their team as-is.
Tests: Arbiter table pinned; 01b covenant hostile and `1st_hum_johnson` friendly; 04a has friendly covenant squads and all heretic squads hostile; no covenant-hostile in Arbiter maps, no human-hostile in Chief maps.

## Field sources (all file:line also in enum_actors.py)
Assembly `src/Assembly/Plugins/Halo2MCC/`: scnr.xml 1608-1611 squad groups; 1613-1722 squads (flags 1615, team 1631, parent group 1649, normal/insane 1651/1652,
vehicle/character/zone 1662-1664, locations 1675); 1676-1718 starting locations; zones 1726; character palette 1827; vehicle palette 412; char.xml 10-12 (Parent/Unit/Creature), 21+28 (General Properties Type = species);
bipd.xml:252, vehi.xml:252, crea.xml:287 Default Team +0xC0. Reclaimer: `Common/TagReference.cs:30-40` (8 B reference = class, id). Reclaimer has no squad/char definitions, so only the reference layout is a cross-check.
Self-check: every block used has declared elementSize == computed extent with no overlaps (squad groups 36, squads 116, locations 100, zones 56, palettes 8/40, char 0x104), and all our constants equal the XML offsets (test).
Real-data evidence that offsets are right: 01b squad 0 `1st_hum_johnson` -> character `marine_johnson_dress`, team human via bipd; location/variant stringids all resolve with matching length (17,547/17,547).

## Open questions / needs Mod Tools cross-check (U)
1. The hero table and the team sets are our assumptions (allegiances change at runtime via `ai_allegiance`; e.g. 06b/08x may have scripted flips, brutes vs elites in 08x). Needs scripts or telemetry; official definitions to confirm.
2. Sentinel squads (94): relation to the player not determinable offline; recorded as `other`.
3. Confirm with the official tag definitions: Squads +0x2C/+0x2E meaning ("initial number" on normal/insane; heroic = midway), the team enum order, MCC StringId layout (length<<24 | index), char `General Properties` Type enum, whether the squad `Respawn Enabled` flag (bit 7) implies more spawns than the count.
4. Whether the count is lower than the number of starting locations that can spawn (CE sampled locations); per-location chars here are mostly squad-level, so per-enemy identity is still unproven.
5. 59 squads have no character/vehicle (13 with counts>0): spawned by script or placeholders. Weapons (palette indices), firing positions, orders and zone contents are not enumerated.
6. Stored-chunk discrepancy from 8.H2.1 still open: 06b/07a/08a stored chunk bytes not independently verified; their counts and names matched the maplib EXPECT.
