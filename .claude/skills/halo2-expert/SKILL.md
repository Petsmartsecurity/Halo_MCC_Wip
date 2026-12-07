---
name: halo2-expert
description: Halo 2 (MCC) engine and data expert for the halo-ap killsanity fork. Use for anything about halo2/halo2.dll, its cache files in halo2/h2_maps_win64_dx11, its AI placement data (squads, spawn points), runtime AI tables, kill-detection hooks, and porting Halo CE killsanity techniques to Halo 2. Not yet supported by the MCC-AP mod itself.
---

# Halo 2 expert

Status (2026-12-06): **H2 is a supported game (experimental flag `h2_enabled`)**: base support, mission locking, skulls (8.H2.9b),
DeathLink (DL5b, built, not yet playtested). The history below is chronological; later sections override earlier "not yet" notes.
Read `docs/research/h2-*.md`, ADR-004/005, `docs/stage-reports/phase8-h2-*.md`, `dl5b-halo2.md`.

## Current state (2026-12-06)
- **DeathLink send** = `unit_die` 0x8f6a90 pre-hook (player unit; scripted-kill flag guard; unreadable flag = never sent).
  **Receive** = `H2PostHaloScript` with the self-checking line
  `(if (> (unit_get_health (unit (list_get (players) 0))) 0) (unit_kill ...))`; a pending kill is dropped on a game/mission switch.
- 8.H2.8 (hide locked missions) is absorbed into the shared 8.UI task (one filter for all games); H2 rows do not pass through the
  CE allocator filter.
- Hook safety: run `tools/shared/check_hook_callers.py` for any new detour (R10 lesson, `../haloreach-expert`).
- Playtest slots grant H2 missions with `<Mission> Access` items in `start_inventory` (see `playtest/players-deathlink-all/`).

## Verified (2026-11-21, read-only survey of the install)
- Module: `<MCC>/halo2/halo2.dll`; maps in `<MCC>/halo2/h2_maps_win64_dx11` (header magic `daeh`, u32 at +4 = 13; meaning per game unverified).
- Campaign maps present: 00a_introduction, 01a_tutorial, 01b_spacestation, 03a_oldmombasa, 03b_newmombasa, 04a_gasgiant, 04b_floodlab, 05a_deltaapproach, 05b_deltatowers, 06a_sentinelwalls, 06b_floodzone, 07a_highcharity, 07b_forerunnership, 08a_deltacliffs, 08b_deltacontrol
- Baseline hash in `data/build_fingerprint.json`.

## Verified 2026-11-21 (8.H2.0, read-only on the install; details and offsets in docs/research/h2-scoping.md)
- Campaign map = `daeh` v13, header 0x380 B (`toof` footer at +0x37C), header +8 = decompressed size (15/15 maps), body = back-to-back
  zlib streams (CMF/FLG `28 15`) of 0x40000 B each starting at 0x380, 0x80-aligned. Chunk table at EOF: `{i32 comp_size, u32 file_offset}`;
  negative size = stored chunk (06b, 07a, 08a have one). Source: scripts decompress all 15 maps to exactly the header size.
- Tag index at decompressed offset = header +0x10: `{groups_off 0x20, group_count 120, tags_off, scenario_id, globals_id, crc, tag_count, 'sgat'}`;
  tag entry 16 B `{group4cc reversed, id, offset, size}`, offsets relative to the index start. Names: header +0x24 buffer, +0x2C u32 offset table.
  Matches the Vista layout in xboxdevwiki.net/Halo_2 (index header, 12 B groups, 16 B tags).
- Scenario reflexives are `{u32 count, u32 offset}` (offset relative to the index start). Empirical (E, no public def read): squad groups at scnr+0x158
  (36 B), squads +0x160 (116 B), zones +0x168 (56 B), same on all 15 maps; 1,807 squads total.
- halo2.dll: script table entries `[ret][name*][0][parser 0x781560][evaluate]`; evaluate RVAs ai_kill 0x786500, ai_living_count 0x786b50,
  unit_kill 0x784fe0, game_won 0x7899b0. No `OnSkullClaimed` string. Exports like halo1.dll (`CreateGameEngine`). Level paths `scenarios\solo\<m>\<m>`.
- Not found: any public mod/trainer for H2 MCC AI or mission state. Public tag definitions for MCC H2 not yet read (Halo 2 Mod Tools tags.zip, Reclaimer, Assembly).

## Verified 2026-11-22 (8.H2.1, `tools/h2/maplib.py`, tests/test_h2_maplib.py, 15/15 maps)
- Reader API: `H2Map(path)` -> `.image`, `.tags` (cls/id/off/size/name), `.find(cls,name)`, `.scnr()`, `.reflexive(tag,off)`, `.elements(tag,off,size)`, `.cstr(abs)`. Tag/reflexive offsets are relative to header +0x10 (index start); mask at +0x2D0 is 0.
- Header offsets cross-checked vs upstream/Reclaimer `Halo2/Config/CacheFile.config.cs:66-90` (MccHalo2U1): index +0x10/+0x14, flags +0x1C, tag count +0x20, name table +0x24/+0x2C, scenario path +0xD0, chunk size/table/count +0x308/+0x310/+0x314.
- Tests assert: image size == header+8, tag count == header+0x20, one scnr whose name == header+0xD0, squad groups/squads/zones counts per map, 1,807 squads. Campaign maps are fingerprinted (`h2map:*`).
- Discrepancy (U): Reclaimer `MccCompressedCacheStream.cs:56` adds 2 to a stored chunk's address; on 06b the next chunk starts at offset+|size| so we read stored data at offset with no skip.

## Verified 2026-11-22 (8.H2.3, `tools/h2/enum_actors.py` -> `data/halo2/actors.json`, tests/test_h2_enum.py)
- 1,807 squads, 5,849 starting locations; field offsets from upstream/Assembly Halo2MCC scnr.xml/char.xml/bipd|vehi|crea.xml (file:line in enum_actors.py), re-checked by test against the XML; element sizes 36/116/100/56/8/40 match computed extents exactly (`tools/h2/xmldef.py`).
- Squad: flags +0x20, team +0x24, parent group +0x26, normal/insane counts +0x2C/+0x2E, vehicle idx +0x34, character idx +0x36, zone +0x38, locations +0x48. Location: char idx +0x20 (-1 = squad's), vehicle +0x28, seat +0x2A, swarm +0x2E, actor/vehicle variant stringids +0x30/+0x34. Palettes: characters scnr+0x178 (tagRef 8 B), vehicles +0x78 (0x28 B).
- TagReference in MCC H2 = {u32 class, u32 id} (8 B). StringId = u8 length << 24 | u24 index into the header string table (header +0x30 count, +0x34 buffer, +0x3C offset table); all 17,547 location stringids resolve with matching length.
- Squad team is "default" for almost all squads: team comes from char -> Unit(+0xC) (or Creature +0x14) -> bipd/vehi/crea Default Team (+0xC0). Team names seen: covenant (elite/grunt/hunter), prophet (brute/jackal/bugger/prophet), heretic, flood, human, player (dervish), sentinel.
- (U) Hostility class is a static rule relative to the mission's hero (Arbiter maps 04a/04b/06a/06b/08a/08b: covenant friendly, human hostile except 08b The Great Journey where Johnson/Miranda/Marines are allies; Chief maps: covenant hostile). The hero is NOT in map data (matg Player Representation is global; scnr has no hero field), so it is a pinned table. 1,365 hostile squads.

## 2026-11-22 (8.H2.4 Ghidra static RE of halo2.dll, revised after QA; details, offsets, signatures in docs/research/h2-kill-path.md)
Confidence tags: V = read in decompile, H = inferred, R = needs runtime telemetry.
- (V) Kill hook candidate `actor_died` RVA 0x624b20 (arg actor handle; ends in `actor_delete(actor,1)` 0x623490). (V) it is also called by seven erase-family paths (ai_erase 0x618cc0, ai_erase_all 0x618f50, 0x625120 x2 incl. deferred ai_erase via actor+0xd, 0x6248f0, 0x611200, GC 0x6570d0), so it is not kill-only. (H, R) kill discriminator = a `unit_die` 0x8f6a90 frame for the same unit (stack of unit handles).
- (V) `ai_kill` (0x624990) detaches the actor only when skip_detach==0; with skip_detach==1 (current actor, engine callers 0x6258f0/0x645f90/0x644990) the actor survives and the death reaches `actor_died`. Earlier "ai_kill never reaches actor_died" was wrong.
- (V) `unit+0x10a & 0x20/0x40` is set by script AND engine paths (seat-exit 0x93bb30, delayed death 0x8fedd0, 0x6a2d80, biped_ragdoll, ai engine callers): not a scripted-kill marker. Positive script detours needed.
- (V) Actor 0x8a0 B (array 0x1a79298): +0x18 unit, +0x20 next in squad, +0x24 team, +0x30 current squad handle (can be -1 at death, then +0x34), +0x38 starting-location name stringid (set only by squad_place 0x639c70), +0x54 character tag datum handle (`& 0xffff` == `H2Map.tags` position, name joins to actors.json characters; actors.json lacks the tag index). Squad 0x98 B (0x1e92340): +8 members, +0xa living (ai_living_count), +0x68 first actor. Unit object: +0x130 actor, +0x3e8 squad, +0x3f0 start-loc name. Squad groups = runtime tree (0x1e92348, 0x38 B).
- (V) `ai_migrate` rewrites actor+0x30 and unit+0x3e8 (0x619c50 -> 0x625840/0x637b20). No origin squad stored; start-loc names are generic. (H) Origin capture must sit at actor_create 0x6210a0 / squad_attach_actor 0x63a380, not only 0x639c70 (ai_attach, ai_attach_units, transforms, swarms create actors elsewhere).
- (V) ai_index kinds: 0 squad, 1 squad group, 2 actor, 3 starting location. (H) runtime squad index == scenario squad index.
- Mission name field not found statically; scenario tag pointer 0xe6f768 (V). game_won = 0x7899b0 -> 0x6a7ad0 (V).
- Erase policy for H2 (script erases vs engine GC) is undecided and needs the user (doc 5.5). Telemetry list: doc section 11.

## Hypotheses to test first (unverified)
- (unverified) H2 replaced CE encounters with squads + starting locations + zones; the squad is likely the stable unit again.
- (V, 2026-11-21) scnr squad groups +0x158/0x24, squads +0x160/0x74 (starting locations +0x48/0x64), zones +0x168/0x38: empirical survey + upstream/Assembly Plugins/Halo2MCC/scnr.xml:1608-1726.
- (unverified) Classic and Anniversary graphics share one simulation in halo2.dll; checks must not depend on the renderer.
- No hook pattern from halo1.dll transfers; each must be re-found in this module and pass check_hooks.

## How to start (when the plan reaches this game)
1. Read `../halo1-expert/SKILL.md` + LESSONS (the CE approach and its pitfalls).
2. (done 8.H2.1) read-only cache reader `tools/h2/maplib.py`, golden-tested, registered.
3. (done 8.H2.3) `data/halo2/actors.json`; stable identity unit still to decide (ADR-005).
4. Only then look for runtime kill hooks.

## Peers
`../halo-ap-orchestrator/ROSTER.md`. Lessons in `LESSONS.md`.

## 2026-11-22 (8.H2.7a base hooks; details in docs/research/h2-base-hooks.md)
- (V) Mission load: `game_start_for_map` 0x37080 `bool(game_options*)`; opts +0 mode (1 campaign), +0xA4 legacy map id, +0xA8 UTF-16 name/path, +0x2BE difficulty (H). Cache header of the loaded map is raw in BSS (ptr global 0x15e4b50, name +0xB0, path +0xD0); anchor = RIP operand at 0x6c9970+0x11. Map id table 0xb16980 (0x18 B rows) equals Halo2.json.
- (V) `game_won` 0x6a7ad0 can be entered twice (script + event 0x87e0a0) but the payload runs once per game start (globals+0x1818); hook 0x356e0 for a once-only event. All 15 maps call game_won; game_lost unused.
- (V) halo2 `CreateGameEngine` object is a forwarding wrapper (global 0x1e8cfa0); real shell funcs: 0x3a2d0 `(msg, ctx)`, 0x3ae20 (string; `HS: `/`MPBOT: `, not level load, H).
- (V) chapter: 0x6f5280 `(ushort idx)`, idx = Cutscene Titles block index; delayed variant unused. Difficulty: `*(short*)(*0xe80a78+0x2c6)`.
- Everything about thread, revert/restart/co-op behaviour and MCC completion notification is R; see the doc checklist.

## 2026-11-22 (8.H2.5-8.H2.7b: base support, observe-only build; ADR-004)
- Missions/chapters: `data/halo2/missions.json` (tools/h2/build_missions.py): MCC order from `data/BuiltInData/Halo2.json`, 40 chapter
  titles (scnr+0x1F0, English text via scnr+0x200 unic -> matg+0x190 string table), chapter k frozen in `K_ORDER` (append only).
- Runtime (static + QA, NOT yet seen in game): load/reset = post-hook `game_start` 0x6a6170 classified by return address; complete =
  0x356e0; title = 0x6f5280 (CX = cutscene title index); shell 0x3a2d0 (3 revert, 4 restart); kill vs erase = `actor_died` return
  address (unit_die+0x124 = kill); tick = game_time_get via unit_die+0x12F. Mission code = cache header name (+0xB0).
- Observe-only DLL `mcc-ap/HaloAP_DLL/hooks/h2_observe.cpp` sends `H2: ev=...` lines; the launcher writes them to the telemetry JSONL as
  ev "h2" and does nothing else. Gate `hook-symbols` re-resolves every signature/anchor offline.

## 2026-11-24 (8.H2.9 skulls; docs/research/h2-skulls.md)
- (V) 15 hidden skulls = weapon `ball\head_sp` placements + hs `ice_cream_flavor_stock(n)` -> `skull_claim` 0x6ef410 (n = engine id 0..14); MCC mask applied by 0x38a00 -> `skull_set_active` 0x6ef3c0, array 0x15f25f0. 7 Legendary-only.

## 2026-11-24 (8.H2.9b skulls built; docs/stage-reports/phase8-h2-9b-skulls.md)
- Data: `tools/h2/build_skulls.py` (frozen table) -> `data/halo2/skulls.json` -> apworld `halo2_skull_data.py`, launcher `Data/h2_skull_map.h`. Locations `B+21/22`, items `92000+MCC bit` named `<Skull> Skull (Halo 2)`.
- apworld options (all behind HALOAP_EXPERIMENTAL): `h2_skullsanity` (CE tiers), `h2_legendary_skulls` (default off = the 7 Legendary-only checks do not exist), `h2_skulls_required`; slot_data keys only when H2 is on.
- DLL (observe-only, in h2_observe.cpp): `skull_claim`, `claim_notify` (path by return address), `skull_apply_opts` (+ `skull_active_query` only to locate the active array from its image-relative `movzx` disp32). Lines `ev=skull`, `ev=skull_apply`; `tools/h2/summarize_telemetry.py` folds them.
