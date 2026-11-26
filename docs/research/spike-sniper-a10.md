# Spike: sniper rifle in a10 by load-time tag merge (PLAN 6.E-B, QUESTIONS #17)

Scope: ONE map (a10), ONE weapon (`weapons\sniper rifle\sniper rifle`), offline only. No DLL code, no game launch, nothing written to the MCC install.
Build: halo1.dll `2025.08.16.178512.1-Release` (RVAs below). Confidence: **V** verified (decompile/bytes/map data/test), **H** hypothesis from code shape, **R** needs the running game, **U** unknown.
Builds on `item-effects-phase-b.md` section 4 and `item-effects.md` 2.3. Tools (`tools/h1/tag_closure.py`, `merge_model.py`, `check_merge.py`, `tests/test_h1_tag_merge.py`, `data/h1/spike_sniper_a10_deps.json`) were removed from the tree; they live at git tag `spike-sniper-a10` (`git show spike-sniper-a10:tools/h1/tag_closure.py`).

## 1. Dependency closure (V, tool + test)

Walk = every `TagDependency`, bare `TagID`, reflexive and internal raw-data block of every tag, exact Invader layouts (`tagdef`/`defs/`, 75 classes). Two corrections to the phase-B walker: inline sub-structs and `count>1` arrays are now walked, and the sound permutation field `cache tag index` (a small index, = 1, zeroed by the engine at 0xa9b8c0) is no longer mistaken for a tag id (it had pulled `sky\space` and 20 other bogus tags in).

**Donor choice.** All five maps that have the sniper (a30 a50 b40 c40 d20) give a **byte-identical copy set**: 249 tags in the full closure, 86 to copy, 87 reused, 0 bitmaps with in-map pixels, same model data (content digest over dependency-by-name, pointers and per-map model offsets masked; model vertex/index bytes hashed). So the donor does not matter for content. **a30** is the pick: smallest file (42.8 MB; the runtime reads ~0.8 MB of it by offset), first mission that has the gun, and a fixed single donor keeps the plan deterministic.

| Action | Tags | Notes |
|---|---|---|
| reuse (same class+name already in a10, content equal by shallow digest: 87/87) | 87 | 42 `part`, 15 `bitm`, 14 `snd!`, 11 `deca`, 3 `pphy`, `wphi`, `foot` (material effects) |
| copy | **86** | `weap` 1, `proj` 1, `eqip` 1 (sniper rifle ammo), `jpt!` 4, `effe` 32, `wphi` 1, `mod2` 3, `antr` 2, `coll` 2, `soso` 5, `sotr` 1, `schi` 2, `sgla` 1, `bitm` 17, `snd!` 8, `ligh` 1, `cont` 1, `part` 2, `deca` 1 |
| reached only through reused tags | 76 | never copied, a10's own copies carry them |

Sizes of the 86 (all from the tool): structs 125,050 B + internal raw data 91,516 B (animation frames, etc.); appended region in the merged model **343,010 B** (122,656 B of it is the relocated tag table incl. the 3,747 old entries). External, **not copied**: bitmap pixels 3,825,320 B in `bitmaps.map`, sound samples 320,868 B (external flag, `sounds_*.fsb` banks), model vertices 486,472 B + indices 22,418 B (26 parts of 3 `mod2`) that live in the donor's model-data region. Verified that external locators are map-independent: for every bitmap shared by name between a10 and a30 (346) the pixel offsets are identical; same for 1,194 shared sounds (V).

## 2. Offline dry merge (V)

`merge_model.plan_and_build(dst, src, root)` builds, in memory only, a10's tag-data block (read at 0x50000000 exactly as MCC loads it, `*(u32*)block == 0x50000028`) followed by the appended region at 0x50a2e900..0x50a82b90:

- new table = 3,747 old entries verbatim + 86 new (class, parent classes copied; id = continued salt sequence with low word = index; name ptr; data ptr; +0x18/+0x1C = 0, the "resource-loaded" flag stays 0 like every campaign tag);
- names, then per tag every span (root struct, each reflexive array, each internal raw blob), 16-byte aligned; 409 spans;
- fixups rewritten: 323 pointers (rebased to the new VA), 414 dependencies and 65 bare tag ids (remapped: reused -> a10's id, copied -> new id);
- header patches only: `*(u32*)block` (table VA) and `block+0xC` (count). The old table and every other a10 byte stay untouched;
- model parts (26): `vertex offset`, `triangle offset`, `triangle offset 2` rewritten to offsets inside two **supplement buffers** (see 3.3) instead of the donor's file offsets.

Free room after the merge: **49.0 MiB** below the lowest BSP (0x53b7d800, a10's 9 BSPs sit at 0x53b7d800..0x53f0a000+).

**Independent checker** `check_merge.py` shares no walking code with the builder (own field iteration over the merged bytes, only the fourcc->struct name table is shared). It re-reads the merged block from the table and checks: id low word = index, no duplicate id or (class,name), names/data pointers in block, every `TagDependency`/`TagID` resolves to a live entry whose class (or parent class) equals the field's class, every reflexive/raw pointer lands in the block and, for new tags, inside the appended region (never old data, never the old table), no allocation overlaps, the appended region stays below the first BSP, and a10's original bytes differ only at the two declared header words. Result: **0 errors** for sniper -> a10 from any donor; it reports 6 *pre-existing* unresolved ids that a10 itself has (4 `child scenario` ids, 2 stencil-bitmap ids; not caused by the merge). Mutation tests prove the checker fails on: bad dependency id, wrong dependency class, pointer into old data, pointer outside the block, modified destination byte.

**Generalisation, same tools (V, offline):** all 13 absent-weapon cells merge with 0 checker errors (donor = smallest file with the weapon): sniper -> a10 b30 c10 c20 d40 (85-89 new tags, 298-346 KB), shotgun -> a10 a30 a50 b30 b40 (77-85 tags, 291-307 KB, 189-197 KB vertices), rocket -> a10 a30 a50 (63-64 tags, 299-302 KB, 354 KB vertices). Free room after merge >= 47.5 MiB everywhere (c10 worst).

## 3. What CE does at load beyond copying (static, V unless marked)

### 3.1 The load sequence (0xb70f1c -> 0xa9ae28)
`0xaaee78` (game start) -> `0xb70f1c` -> `0xa9ae28` (tag load) then `0xab3558` (per-class post pass) -> `0xb2a704` -> bitmap preload loop `0xb525e4`. Inside `0xa9ae28`:
1. header validation (0xa9b574: tag size <= 0x4000000), `0x92830(file_off, size, block)` reads the tag data into the 80 MiB block (`DAT_182d9ce10`);
2. globals: `DAT_182b22f50 = block`, `DAT_182ea3400 = *block - 0x28`, `DAT_182ea3410 = 0x50000000` (if `*block == 0x50000028`, else `*block - 0x28`), **`DAT_181c34fb0 = (*block - base) + blockptr` (translated table)**, `DAT_182b22730 = 1`;
3. **`0xa9b7d4(block, size)`**: post-read pass (3.2); sole caller is 0xa9ae28@0xa9af80;
4. **`0xb7ed0c(block)`**: model buffers + bitmap runtime slots (3.3);
5. tag-name sanity loop (names non-empty, < 0x100 chars, no `"<>|`), then returns `block[1]` = scenario id.
Then `0xb70f1c` looks up `globals\globals` by name (0xa9b35c) and loads BSP 0 (0xb71cd4 -> 0xa9b158 reads BSP data to its own virtual address; all BSP addresses are >= 0x53b7d800 on a10, so the appended region is safe).

### 3.2 Table consumers (V)
Count is read live from `block+0xC` (0xa9b43c iterator, 0xa9b4bc validation, 0xa9b288, 0xa9b35c, 0x831d0), the table through `DAT_181c34fb0` (28 functions), data through `(ptr - DAT_182ea3410) + DAT_182d9ce10`. `DAT_182ea3400/3408` have no readers besides the loader/unloader (0xa9b0d0). Therefore the merge must change exactly: `*(u32*)block`, `block+0xC`, `DAT_181c34fb0`; **not** `DAT_182ea3410` (it is 0x50000000 and is never recomputed after load). Unload `0xa9b0d0` resets all of them and frees model/bitmap handles by walking the same table (0xb7f06c).

### 3.3 Per-class work, and whether it picks up appended tags
Because every pass iterates the live table with `0xa9b43c(class filter)` (parent classes match too), **anything that runs after the hook sees the new tags with no extra code**. Static inventory:

| Pass (RVA) | When | Classes | What | New tags covered if merge precedes it |
|---|---|---|---|---|
| `0xa9b7d4` | tag load | `scnr` (+0x480 -> +0x34 = 0x38), flagged resource tags, `snd!` | resource-map append only for table entries with +0x18 != 0 (`0xb805b0`: bitm/font/hmt/snd!/ustr; none in campaign maps); `0xa9b8c0` zeroes sound permutation `+0x34` (`cache tag index`); `0xa9b994`/`0xabd744` only if `DAT_182b22748 == 0x261` (CEA) or header flag, registers sounds in a cache (H not taken for version-13 maps) | yes (hook must be at its entry) |
| `0xb7f2f8` + `0xb7ed0c` | tag load | `mod2`, `mode`, `bitm` | per part: `+0x5c = +0x64 (vertex offset)`, `+0x4c = +0x50 (triangle offset 2)`, clear `+0x64/+0x50`; read vertex region (header+0x14, size header+0x1C) and index region (size header+0x20-0x1C) **from the a10 file** into two buffer objects (`0xae790` type 1, `0xae830` type 2 -> `0x209b70`), then per part `+0x64 = handle(vbuf)` (0xa9df94), `+0x5c += vbuf base`, `+0x50 = handle(ibuf)`, `+0x4c += ibuf base`; per bitmap data block zero `+0x28..0x30` | bitm yes; **mod2: handled but with the a10 buffers, whose contents do not contain donor geometry** |
| `0xab3558` | after `0xb70f1c` | `weap` (0xab32e8), `vehi`, `bitm`, `mod2`, `unit`, `effe`, `deca` | weapon pass: for **every** `weap` tag `0xaf5e90` sets runtime `+0x26 = weapon type` (`0xaf5cf4`, from first trigger -> projectile -> damage effect), and name-based trigger-flag patches (sniper/pistol/plasma rifle triggers get flag 0x10000; rocket/plasma_cannon/rwarthog clear 0x2000 set 0x8000, etc.); bitmap/model/unit/effect/decal name-based fix-ups | yes, **the new sniper gets the same patch as a native one** (by name) |
| `0xc6d408` (from 0xb7c498) | game init | `weap proj eqip obje jpt! effe lsnd snd!` | sorted tag-index table for network replication, allocated for the live count, refuses if total >= 0x2800; a10 has 1,843 of these, +47 is fine | yes if it runs after the merge (R: order) |
| lazy readers | on use | all | bitmap pixels by (external flag, offset) from `bitmaps.map`; sounds by **name** (`0xabd57c`, global name tables built from `halo1/sound/pc/*.lst.bin` + FSB banks; `sound\sfx\weapons\sniper rifle\fire` and `sniper_10x_zoom` are listed there) | yes (H/R) |

Everything else about the sniper (weapon/projectile/damage/effect/animation/collision tags) is read straight from tag memory by id when used; no per-tag state is built at load. So the **only** thing the DLL must replicate is model geometry. Sound and bitmap bytes are resolved by name/offset in global stores (V for offsets equal across maps, H that the engine accepts a tag it never saw at startup, R).

## 4. In-game design (not implemented)

### 4.1 Hook points
- **H1: detour `0xa9b7d4` at entry** (single caller, runs after step 2/globals and before every pass in 3.3; signature to be derived with `ghidra_sig.ps1`, unique-in-module gate). Only when the map is a10 (current map name from the header copy `DAT_182b22744 +0x20`, or the scenario tag name) and the build fingerprint matches the plan.
- **H2: after `0xb7ed0c` returns** (detour 0xb7ed0c and act after the original; or a second inline hook at the call at 0xa9ae28). Creates the supplement buffers and re-points the 26 new parts.
- No HS, no tick thread: both run on the loader thread inside the scenario load.

### 4.2 What the DLL writes (H1)
A **merge plan** file generated offline by the tool (no game bytes): `copy[] = (dstVA, donorFileOffset, len)` (409 ranges), `patch[] = (dstVA, u32)` (802 fixups + 78 part-offset words), the 86 new table entries, header patches, supplement sizes, plus map/donor sha256 and build fingerprint (refuse on mismatch). Runtime steps, in order:
1. open `<maps>/a30.map` read-only (FILE_SHARE_READ|WRITE), memcpy the ranges to `B + (dstVA - 0x50000000)` where `B = DAT_182d9ce10`; zero the rest of the appended region first (the block is a one-time VirtualAlloc and holds stale bytes from earlier maps);
2. apply the patches; write the table (old 3,747 entries + new);
3. `*(u32*)B = newTableVA; *(u32*)(B+0xC) = 3833; DAT_181c34fb0 = B + (newTableVA - 0x50000000)`;
4. call the original `0xa9b7d4(block, size)` (size unchanged; the appended-bytes return value is only for flagged resource tags, none in campaign).
All pointer writes go through `__try/__except`; a size/limit check against the lowest BSP address (read from the scenario) is done by the plan generator, not at runtime.

### 4.3 Models (H2) and the staged plan
The engine uploads model data in one read per buffer straight from the **a10 file** at header offsets, so geometry for 26 new parts cannot ride along there. After the original `0xb7ed0c`, per new part: `0xa9dfe4(&part+0x64)`, `0xa9dfe4(&part+0x50)` (release the a10-buffer handles the pass just gave it), create two buffers with `0xae790(486,472)` / `0xae830(22,440)` (`0x209b70(DAT_182e3c0a8, 1|2, 0, size, 0)`), lock with `0xae750` (returns base index, lock pointer through the out parameter, vtable +0x18), memcpy donor vertex/index ranges, unlock (vtable +0x28, as 0xb7ed0c does), then `0xa9df94(&part+0x64, vbuf)`, `+0x5c = vertexOffset + base(vbuf)`, `0xa9df94(&part+0x50, ibuf)`, `+0x4c = triOffset + base(ibuf)`. **U/R:** exact lock/unlock vtable slots, whether `0xb7f3e4` (called from unload 0xb7f06c) frees buffers by list (then extra buffers are freed for free) or by the two globals `DAT_182ea74c8/74c0` (then they leak or crash on unload), vertex/index base units. This needs ~1 day more static RE (0x209b70 vtable, 0xb7f3e4) before coding.

**Staged plan:** *Stage A* = merge everything but alias the 3 `mod2` dependencies (weapon world model, fp model, ammo pickup) to existing a10 models (e.g. assault rifle) in the plan; no GPU work, proves table growth, post passes, HUD, sounds, damage, zoom, spawn. *Stage B* = real geometry (4.3). The plan generator emits both variants from the same tool.

### 4.4 Spawning (phase B)
Look the id up by name in the merged table (`0xa9b35c('weap', name)`), then use phase B's native weapon-drop path (gateway op on the game thread, `object_new` by tag id at the player; the item-effects `Weapon Drop` fallback table simply gains "sniper available in a10"). It uses no HS tag arguments, so the scenario `references` rule (QA B1) does not apply. Ammo: the copied `eqip` sniper ammo tag exists; magazine maxima come from the copied weapon tag (12 / 24 / 4 per 2.3 table).

### 4.5 Revert and reload
Every call of `0xa9ae28` (new game, restart, level load, reload from a save) re-reads the map and re-runs H1/H2, with the same plan, so ids are identical each time. A death-revert that restores the in-memory game state without reloading tags keeps the merged tables (H: 0xa9b0d0 is the only unloader and is not on the revert path; R to confirm). Saves: a save with a sniper in inventory references tag id >= 3,747; loading it **without** the mod is invalid (document: keep the mod enabled, or strip merged weapons on save).

### 4.6 Risks
1. Model buffers (4.3) unproven. Highest risk, effort contained to one function.
2. Anything sized from the tag count before our hook (global init at MCC start, `0xc6d408` order): R. a10 is 1,843/10,240 for the net table, fine.
3. Sound/bitmap resolution of tags the startup cache never saw (names exist globally; a sound class check `0xabd57c` accepts by name): R.
4. Hook uniqueness and a game update changing `0xa9b7d4`/`0xb7ed0c` layouts: pattern gate plus plan fingerprint refuse-to-merge.
5. Save compatibility (4.5) and multiplayer: never merge outside campaign a10; refuse when `game-options` is netgame (R which flag).
6. A bad merge crashes at mission load (no soft failure): the plan is verified offline by `check_merge.py` in the gate; the DLL logs plan hash + counts and refuses on any mismatch.
7. Anti-cheat: unchanged (mod already runs anti-cheat-off).

## 5. Decision data
See `docs/stage-reports/spike-sniper-a10.md` for GO/NO-GO and the updated odds/effort.

## 6. Reproduce
`python -I tools/h1/tag_closure.py "<MCC>/halo1/maps" --out data/h1/spike_sniper_a10_deps.json` (about 40 s); `python -I -m unittest discover -s tests -p test_h1_tag_merge.py`. Ghidra scratch dumps (not in repo) are in the session scratchpad `sp/`.
