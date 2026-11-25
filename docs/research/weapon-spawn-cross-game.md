# Weapon spawning for weapons a map lacks: does the CE tag-merge idea carry to Halo 2 / 3 / ODST (Reach, Halo 4 briefly)?

Read-only desk study, 2026-11-25. No code, no game launch, nothing written to the MCC install. Inputs: `docs/research/spike-sniper-a10.md`, `docs/research/item-effects-phase-b.md` (sections 4.1-4.6), the h2/h3/odst scoping docs, `tools/h2/maplib.py`, `tools/h3/maplib.py` run on the installed maps (opened `rb` / mmap read-only; scratch scripts and raw output in the session scratchpad, not in the repo).
Confidence: **V** = measured on the installed files, **P** = from project docs (already verified there), **H** = hypothesis from engine shape / public knowledge of the cache formats, **U** = unknown, **R** = needs the running game.

## 1. What each map already indexes (V)

Method: every campaign map's tag index (`tags` list, class + name). Weapon = class `weap`, exact names below; powerups = class `eqip`.
Names: sniper `objects\weapons\rifle\sniper_rifle\sniper_rifle`, shotgun `...\rifle\shotgun\shotgun`, rocket `...\support_high\rocket_launcher\rocket_launcher`, magnum `...\pistol\magnum\magnum`. H2 powerups `objects\powerups\over_shield\over_shield` and `...\active_camouflage\active_camouflage`. H3/ODST have no overshield pickup at all (no such `eqip` in any map); camo equivalent = `objects\equipment\invisibility_equipment\invisibility_equipment`. S/G/R/M = sniper/shotgun/rocket/magnum, Y = in the index.

### Halo 2 (15 campaign maps, `halo2/h2_maps_win64_dx11`)
| Map | S | G | R | M | OS | camo |
|---|---|---|---|---|---|---|
| 00a_introduction | - | - | - | - | - | - |
| 01a_tutorial | Y | Y | Y | - | - | - |
| 01b_spacestation | - | Y | - | Y | - | - |
| 03a_oldmombasa | Y | - | Y | Y | - | - |
| 03b_newmombasa | Y | Y | Y | - | - | - |
| 04a_gasgiant | - | - | - | - | - | - |
| 04b_floodlab | - | - | - | - | - | - |
| 05a_deltaapproach | Y | Y | Y | Y | - | - |
| 05b_deltatowers | Y | Y | Y | Y | - | - |
| 06a_sentinelwalls | - | Y | Y | Y | - | - |
| 06b_floodzone | Y | Y | Y | - | - | - |
| 07a_highcharity | - | - | - | - | - | - |
| 07b_forerunnership | Y | Y | Y | Y | - | - |
| 08a_deltacliffs | - | Y | Y | - | - | - |
| 08b_deltacontrol | - | Y | - | - | - | - |
| **native** | **7/15** | **10/15** | **9/15** | **6/15** | **0/15** | **0/15** |

32 of 60 weapon cells native (CE: 27/40). Four maps (00a, 04a, 04b, 07a) have none of S/G/R. Fallback pool when absent (examples, V): 04b has needler, plasma pistol, beam rifle, carbine, plasma rifle, flak cannon; 00a only SMG + vehicle guns (the intro is not a real loadout map). Overshield and camo exist only in `single_player_shared.map` / `shared.map` indexes, never in a campaign map, so H2 powerups have no native fallback at all and would need CE-style direct unit-state writes (section 3 of item-effects-phase-b; unproven in halo2.dll).

### Halo 3 (11 maps in `halo3/maps`)
| Map | S | G | R | M | camo |
|---|---|---|---|---|---|
| 005_intro | - | - | - | Y | - |
| 010_jungle | Y | Y | Y | Y | - |
| 020_base | - | Y | - | Y | Y |
| 030_outskirts | Y | Y | - | Y | - |
| 040_voi | Y | Y | Y | Y | - |
| 050_floodvoi | Y | Y | Y | Y | Y |
| 070_waste | Y | - | Y | Y | Y |
| 100_citadel | - | Y | Y | Y | Y |
| 110_hc | Y | Y | Y | Y | Y |
| 120_halo | Y | Y | Y | Y | - |
| 130_epilogue | - | - | - | - | - |
| **native** | **7/11** | **8/11** | **7/11** | **10/11** | **5/11** |

32 of 44 weapon cells native. `invincibility_equipment` and `regenerator_equipment` are indexed in 11/11 (names only; their gameplay is not checked).

### Halo 3: ODST (11 maps in `halo3odst/maps`; open with `H3Map(path, index_bits=17)`)
| Map | S | G | R | M | camo |
|---|---|---|---|---|---|
| c100 (cinematic drop) | - | - | - | - | - |
| c200 (Coastal Highway) | - | - | - | - | - |
| h100, L200, l300, sc100, sc110, sc120, sc130, sc140 (9 maps) | Y | Y | Y | Y | Y |
| sc150 | - | Y | Y | - | - |
| **native** | **8/11** | **9/11** | **9/11** | **8/11** | **8/11** |

34 of 44 weapon cells native. The nine "full" maps each index 53-59 `weap` tags. Only three maps lack things: c100 (no weapons at all, 0 `weap`), c200 (4 `weap`, SMG-class only), sc150 (28 `weap`, no sniper/magnum/camo). c100 is a cinematic and c200 is a short vehicle/SMG level, so the real gaps are 3 maps.

### Reach and Halo 4
Not surveyed: neither is readable by the existing maplibs (`cannot locate the section table` on m10 and m10_crash; V), and there is no project reader or expert data. Only the headers are known (V): `daeh` v13, uncompressed (size == header +8), a `campaign.map` and `shared.map` beside the missions, Reach build `Jun 21 2023`, H4 `023 17:35:22`. Sizes: Reach missions 37-496 MB, H4 missions 52-859 MB.

## 2. Do the shared/resource maps make tags available to every map? (V where marked)

- **Halo 2: no.** `single_player_shared.map` (10,262 tags) and `shared.map` (23,131) are full cache files with their own tag index and scenario (`scenarios\shared\single_player_shared`, `...\shared`). A campaign map's index is **self-contained**: in 01b only 29 of 10,132 entries are stubs (`size == 0`: effects, damage effects, `pmov`, `pphy`, `mulg`, `colo`; all also present in the shared maps by name) and they are the *only* tag data that sits outside the map body; no offset has the Vista shared-file selector bits set; 01b's own magnum (1,484 B), BSP, bitmaps, sounds are in its index. 7,253 of the 10,103 sized tags in 01b also exist by (class, name) in `single_player_shared`, but with different ids (4 equal), i.e. each map carries its own copy. 2,981 tags of `single_player_shared` (including overshield, camo, sniper, rocket, shotgun) are not in 01b's index. So the shared maps hold *data for tags the campaign map already indexes* (and a handful of stubs); they do not inject extra tags. Whether the engine ever opens them at runtime is U, but it cannot be a source of absent weapons.
- **Halo 3 and ODST: no.** `campaign.map` (71 MB H3, 232 MB ODST) and `shared.map` (936 MB H3, 98 MB ODST) have **tag count 0 and no scenario** in the header (V: `+0x20 == 0`, scenario field is just `maps\campaign.map`). They are pure resource stores (H: bitmap/render-model/sound/animation resource pages). Every campaign map's tag index points wholly into its own file (V: 0 of 17,664 tags in 070_waste and 0 of 14,591 in 010_jungle resolve outside the file). Each map also carries class `zone` and `play` (resource gestalt / layout; V present in 070_waste and h100; absent in H2 and CE), which is where per-tag resource locations (own map vs `shared.map` vs `campaign.map`) live (H).
- Net: in H2/H3/ODST, as in CE (item-effects-phase-b 4.2), **no shared map supplies a missing weapon**. The only candidate donors are the other campaign maps.

## 3. Engine comparison and what the CE merge would need

CE recap (P, spike-sniper-a10): one 80 MiB block, whole tag region read at load, 32-bit virtual pointers translated at every use, tag table at a pointer in the block header, 47+ MiB free below the BSPs, no streamed resources for weapons except bitmap pixels (`bitmaps.map`), sounds (by name) and model vertex/index (read once from the map at load). The merge needs: closure walk, new table, rebase fixups, header patch (3 words), and the one hard part, model buffers (stage A aliases models to existing ones, stage B uploads donor geometry). The CE spike rates this GO-staged but still unproven in-game (R).

### Halo 2 (closest to CE; H for engine behaviour, V for file layout)
- File: `daeh` v13, zlib chunks of 0x40000 B decompressed into a whole image whose tag index region is contiguous (V, h2-scoping). Offsets relative to the index start, tag ids `u16 index | u16 salt` (V). There is no `zone`/`play` resource gestalt class (V: absent in 01b), so tag data is a flat in-memory region like CE, not a streamed resource system. Bitmap pixels and sounds are expected to be external (`textures.dat`, `sounds_*.dat` sit beside the maps; V that the files exist, H that tags reference them by offset).
- Closure walk needs exact H2 tag layouts. `tools/h2/xmldef.py` reads Assembly Halo2MCC plugins (squad/char/bipd/vehi only); a full walker needs `weap proj eqip jpt! effe mode/hlmt/coll/phmo jmad shad bitm snd! lsnd ...` plugin XML (available under `upstream/Assembly` read-only, H that the MCC plugins exist for all of these, U for layout changes). H2 object graph is deeper than CE's (`hlmt` model -> render `mode`, `coll`, `phmo`, `jmad`; shaders via `shad`/`spas`), so a bigger closure per weapon (CE sniper: 245 tags).
- Engine-side (all U, ~2-4 weeks RE in halo2.dll): where the decompressed image is mapped and how pointers are stored/translated in MCC (the mask is 0 in the cache header, V, but the in-memory form is not read); the tag table consumers; per-class post-load passes (render model upload, `bitm` registration, `jmad` animation graph, `snd!` lookup in the `.dat` banks); model data location. No halo2.dll tag-loader analysis exists yet (only kill-path, base hooks, skulls).
- Reusable: closure/diff/dry-merge/checker methodology (`merge_model`, `check_merge` shape), the donor-selection and "free room" arithmetic, the plan-file design, fingerprint refuse-to-merge. Engine-specific: everything in the DLL hook and every field layout.
- Effort 5-8 weeks, odds ~25 % (no CE-like head start: no loader RE, no walker defs; but flat layout means the CE design could map across). Lower than CE's ~40 %.

### Halo 3 / ODST (H3-family; streamed resources)
- File: uncompressed, tag data section mapped at a 64-bit virtual base (070_waste: `0x1c5580000`, tag section 0x17180000 + 178 MB), six partitions (V: partition table), pointers stored `>>2`, tag entries `{i16 class, i16 salt, u32 ptr>>2}` (V). The tag structs themselves are in-file and in memory like CE, so a table + struct merge is plausible. But model geometry, bitmap pixels, sound and animation data are **resources** addressed through `zone`/`play` tag tables and loaded/streamed by the resource system (H: IO from the map, `shared.map`, `campaign.map`, per zone set). A merged weapon's resources would need entries in the resource gestalt tables, resource-handle fix-up and an I/O source for the donor map's resource pages; its tag also has to belong to an active zone set to be resident (H). This replaces CE's one hard part (model buffers) with a harder, engine-wide one.
- Other H3-only risks: 64-bit virtual partitions with fixed per-partition sizes (no known free room, U), tag-prediction / zone-set loading of object tags, per-class runtime state (object type tables, weapon `weap` runtime tag data), and in ODST the hub's streaming. Layout defs exist for scnr/char/bipd/vehi only (Assembly Halo3MCC/ODSTMCC plugins read-only); the plugins for the full weapon closure exist upstream (H).
- Reusable: same as H2, plus `tools/h3/maplib.py` (tag index, block reader, tag-by-id) which already works on both H3 and ODST.
- Effort 8-14 weeks, odds ~10 % for ODST/H3 (resource system RE; no precedent that a runtime tag can be given resources). ODST is the same engine; one solution serves both, but its marginal value is tiny (3 weak maps).

### Reach / Halo 4 (briefly)
Same `daeh` v13 container family with `campaign.map`/`shared.map`, but later builds with a changed header (existing reader fails) and, for H4, a different tag/resource system (H). Larger, more streamed, no readers, no layouts, no project RE at all. Merging is not scoped; treat as NO until a base-support port exists. Odds < 5 %, effort not estimable (U).

## 4. Native coverage with fallbacks, bottom line

| Game | weapon cells native (S/G/R/M) | camo | overshield | maps with a real gap | verdict on in-memory merge |
|---|---|---|---|---|---|
| CE (P) | 27/40 | native path exists | native path exists | 13 cells (a10 worst) | spike GO-staged, ~40 % |
| Halo 2 | 32/60 (S 7, G 10, R 9, M 6) | 0/15 | 0/15 | 28 cells; 00a, 04a, 04b, 07a have none of S/G/R | possible in principle; 5-8 wk, ~25 %; not before CE ships |
| Halo 3 | 32/44 (S 7, G 8, R 7, M 10) | 5/11 equipment | none exists in game | 12 cells (005, 130 are not weapon maps) | not worth it: 8-14 wk, ~10 % |
| ODST | 34/44 (S 8, G 9, R 9, M 8) | 8/11 | none exists | 10 cells, all in c100/c200/sc150 | not worth it: gaps are three non-sandbox maps |
| Reach / H4 | not surveyed | - | - | - | out of scope, no reader |

Bottom line:
1. **The CE merge idea transfers as a method only.** Closure walk, donor choice, plan file, independent checker, "grow the table + rebase + patch header" and the refuse-on-fingerprint rule are reusable; the offsets, layouts, loader hooks and especially model/resource handling are engine-specific and have to be re-derived per game.
2. **H2 is the only other game where the merge is structurally CE-like** (flat in-memory tag region, no resource gestalt), but it has the worst native coverage (powerups 0/15, weapons 32/60) and no loader RE or walker defs yet. Revisit it only after the CE a10 spike proves table growth + model buffers in-game, then spend one RE spike on the halo2.dll tag loader before any commitment.
3. **H3 and ODST should not use in-memory merging.** The streamed zone/resource system makes it a research project, and ODST already indexes nearly every weapon in 9 of its 11 maps. Cheap alternatives that do work everywhere: fallback pools generated from the index (`tools/h2|h3` readers produce them), native state writes for powerups (H2/H3 equivalents of item-effects section 3, each needs RE), and for H3 simply skipping "Overshield" (no game concept).
4. Suggested next data step (not done here): generate per-map fallback tables for H2/H3/ODST with the same recipe as `tools/h1/build_effects.py`, including the three H2 maps with no S/G/R and the ODST c100/c200/sc150 cases, so the effects design for those games is data-ready regardless of the merge decision.
