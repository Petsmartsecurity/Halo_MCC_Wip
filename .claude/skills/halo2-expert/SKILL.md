---
name: halo2-expert
description: Halo 2 (MCC) engine and data expert for the halo-ap killsanity fork. Use for anything about halo2/halo2.dll, its cache files in halo2/h2_maps_win64_dx11, its AI placement data (squads, spawn points), runtime AI tables, kill-detection hooks, and porting Halo CE killsanity techniques to Halo 2. Not yet supported by the MCC-AP mod itself.
---

# Halo 2 expert

Status: **scoped (8.H2.0, 2026-11-21)**; full report `docs/research/h2-scoping.md`. The mod supports only Halo CE today. Nothing below is verified unless marked.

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

## Hypotheses to test first (unverified)
- (unverified) H2 replaced CE encounters with squads + starting locations + zones; the squad is likely the stable unit again.
- (V, 2026-11-21) scnr squad groups +0x158/0x24, squads +0x160/0x74 (starting locations +0x48/0x64), zones +0x168/0x38: empirical survey + upstream/Assembly Plugins/Halo2MCC/scnr.xml:1608-1726.
- (unverified) Classic and Anniversary graphics share one simulation in halo2.dll; checks must not depend on the renderer.
- No hook pattern from halo1.dll transfers; each must be re-found in this module and pass check_mod_patterns.

## How to start (when the plan reaches this game)
1. Read `../halo1-expert/SKILL.md` + LESSONS (the CE approach and its pitfalls).
2. (done 8.H2.1) read-only cache reader `tools/h2/maplib.py`, golden-tested, registered.
3. Enumerate hostile AI per mission into `data/halo2/actors.json`; decide the stable identity unit.
4. Only then look for runtime kill hooks.

## Peers
`../halo-ap-orchestrator/ROSTER.md`. Lessons in `LESSONS.md`.
