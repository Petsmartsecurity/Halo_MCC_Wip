# Item effects, phase B research (PLAN 6.E-B): native spawn, ammo, overshield/camo, shields-down hold, absent weapons, sound cue

Build: halo1.dll `2025.08.16.178512.1-Release` (image base 0x180000000; every address is an RVA). Maps read with `rb` only (`tools/h1/maplib.py` + a scratch closure walker). No game run, no repo code changed, nothing written to MCC.
Confidence: **V** = verified in the decompile / bytes / map data, **H** = hypothesis from code shape, **R** = needs the running game, **U** = unknown.
Builds on `docs/research/item-effects.md` (call it "A"). Ghidra project copy used read-only (`re-projects/halo1` was locked by another session).

Object frames. The engine has two numbering conventions for the same object data, both seen in the decompile. **Pool-absolute** = `DAT_182d9cdf8 (pool) + off(handle) + X` where `off` = `*(i32*)(DAT_181c42248 + *(i32*)(DAT_181c42248+0x34) + 8 + (handle&0xffff)*0xc)`.
**P-frame** = the pointer returned by `0xb389a4(handle, type_mask)` = `pool + 0x34 + off` (null if wrong type; mask 3 = unit, 4 = weapon). **This document uses the P-frame** (P = pool-absolute - 0x34); A's `+0xD4` etc. are pool-absolute. Table:

| Field | P-frame | pool-abs (A) | Source |
|---|---|---|---|
| object tag id (u32) | +0x00 | +0x34 | 0xb9c... readers `*(P)` then `0xa9b648` |
| object type (i16) | +0x70 | +0xA4 | 0xb9d188 |
| max shield / max health (f32) | +0x98 / +0x94 | +0xCC / +0xC8 | 0xc58540 |
| health fraction / shield (f32) | +0x9C / +0xA0 | +0xD0 / +0xD4 | 0xc58540, 0xc57e94 (V) |
| **shield stun (recharge delay) ticks (i16)** | **+0xC0** | +0xF4 | 0xb9d188, 0xba01f8 (V) |
| flags (u16): 0x04 dead, 0x10 overshield active, 0x1000 shield recharging | +0xC2 | +0xF6 | 0xb9d188, 0xb9dc40 |
| unit: current weapon slot (u8, 0xFF none) | +0x2D5 | +0x309 | 0xb08ebc, 0xb08f3c |
| unit: weapon handles [4] (u32) | +0x2D8 | +0x30C | 0xb08f3c, 0xb0d7a8 |
| unit: grenade counts [4] (u8) | +0x2FC | +0x330 | 0xad0174 (V, `+= profile+0x50+i`) |
| unit: camo flags (u32), bit 2 = camo on | +0x1D4 | +0x208 | 0xad68b0, 0xb21d0c |
| weapon: **reserve rounds (u16) / loaded rounds (u16)** | **+0x286 / +0x28A** | +0x2BA / +0x2BE | 0xad3a8c (V: writes both after `object_new`; fallbacks `&DAT_286/&DAT_28a` confirm the frame) |
| player datum (stride 0xC20): unit handle (u32) | +0x64 | | 0xb21e34 |
| player datum: powerup timers (u16): camo / full-spectrum | +0xD0 / +0xD2 | | 0xad66c4 |
Tick rate = **30.0/s** (V, `DAT_181813170`).

## 0. Answers in one screen

1. **Spawn / thread (V code, R behaviour).** Native `0xb21e84(entries, n)` spawns tag ids 1.5 world units ahead of player 0 at +0.8 z; it works for any tag id. Nobody should call natives from the pipe thread or the frame hook: the game logic runs
   in HS threads inside the sim tick (V that console strings become HS threads, A 1.1) and the frame function `0x96480` is the shell loop (it hands input to a different engine object, `DAT_182e3b9a0->vtable[0x30]`, V 0xaf8f24), so a frame-hook call races the simulation (H).
   **Recommended mechanism: an "HS gateway".** Detour the evaluate function of a cheat we never use (`cheat_spawn_warthog`, 0xb1b950, 27 bytes: `0xb21a54(); 0xacbfac(param_2, 0)`), post `HS: (cheat_spawn_warthog)` through the existing vtable-9 path, and run our native ops inside the detour: they run synchronously on the engine's own console path (**corrected, QA M1: this is NOT the per-tick HS update**; see 1.3), i.e. exactly as safe as the in-game dev console's cheats and as phase A's posts, not safer. It needs one MinHook detour resolved from the HS function table (QA M2) and no change to the post path.
   Zero-hook variant for spawns only: write one 16-byte entry (tag id at +0xC) into the **globals cheat lists** (weapons count/ptr at globals+0x14C/+0x150, powerups at +0x158/+0x15C; `DAT_181c55c60` = globals tag data) and post `(cheat_all_weapons)`: with a non-empty list it spawns exactly our entry (0xb21794 -> 0xb21e84). No ammo control, so only a stepping stone.
2. **Ammo (V).** Held weapon = `*(u32*)(P_unit + 0x2D8 + 4*slot)`, `slot = *(u8*)(P_unit+0x2D5)`; refill = write `P_w+0x286 = reserve max`, `P_w+0x28A = loaded max`, both from the weapon tag `magazines[0]` (tag +0x4F0 reflexive; element +8 "rounds reserved maximum" (excludes loaded), +10 "rounds loaded maximum"; Invader comment V). No HS path exists.
3. **Overshield and camo need no tag at all (V).** `0xb9dc40(unit)` is the engine's own overshield start (sets flag P+0xC2 |= 0x10, clears stun ticks); the per-tick `0xb9d188` then ramps the shield +1/30 per tick to **3.0** and afterwards decays it **0.00074/tick (1/1350) down to 1.0, about 90 s** from full. `0xad66c4(player_handle, 0, ticks)` is the engine's own camo start (unit flag +0x1D4 |= 2, player timer +0xD0 += ticks; ticks = seconds*30, the eqip uses 30 s = 900). Works on all 10 maps, where the eqip route would work on 7 (overshield) and 5 (camo).
4. **Absent weapons.** Honest verdict: **no safe runtime injection; a load-time tag merge is the only route that could work and I rate it a multi-week, ~40 % project.** Not recommended before the fallback path ships. Evidence: section 4. Cheap and real alternative: fallback lists (4.5), plus an optional 1-2 day "clone spike".
5. **Notice (V + R).** Sound: native `0xb32f00(sound_tag_id, -1, 1.0f)` (2D); candidate tags present by name in all 10 maps, e.g. `sound\sfx\ui\pickup_health`, `sound\sfx\ui\shield_charge`, `sound\sfx\weapons\weapon_pickup_ammo\pistol_ammo`. **None is in any map's scenario `references` block (V), so the HS `sound_impulse_start` route fails to compile in every map; go native.**
   Text: HS `hud_set_help_text` takes a *message name of that map's* hud-message tag, so there is no universal name; use the native `0xad9d48(index)` after rewriting the text of one message in memory (every map has a message with at least 23 characters). Overshield and camo also get the engine's own screen flash (`0xad61a4`, `0xad6258`).
6. **Shields Down hold (new item, V).** Shield recharge starts only when `i16 P+0xC0 == 0`; every tick `0xb9d188` decrements it while the shield is below max. Damage sets it to `int(stun_time * 30)` (0xba01f8). So the trap is: `P+0xA0 = 0.0` and `P+0xC0 = ticks` (e.g. 150 = 5 s; max 32767), from the gateway. No damage tag, no HS tag argument.

## 1. Spawning an object next to the player

### 1.1 Candidates
| Path | Needs | Verdict |
|---|---|---|
| HS `object_create*` (0xb19488/0xb19514/0xb1955c) | scenario object **name** (type 0x2b parser 0xbfba2c) | unusable (no names for our tags) |
| HS `cheat_all_weapons` / `cheat_all_powerups` | globals lists +0x14C / +0x158 (empty in all 10 maps, A 2.3) | usable only after writing a list entry; no ammo control |
| **native `0xb21e84(entries, n)`** | pointer to `n` 16-byte entries, tag id at +0xC (i32, -1 skipped), called on the sim thread | V decompile (468 bytes): `0xb21e34` -> player handle (-1 = none), `0xb37de0(unit,&pos)`, `0xb37f98(unit,&fwd,&up)`, per entry `0xb35ebc(buf, tag, -1)` then position `buf+0x1C/+0x20/+0x24 = pos + 1.5*(cos, sin)(heading) , +0.8`, `0xb35f80(buf)`. For n entries the heading fans out over 2*pi/n (max step 0.3927 rad). Returns void. |
| **own placement: `0xb35ebc(buf, tag, owner=-1)` + `0xb35f80(buf)` -> handle** | zeroed buffer >= 0x8C bytes (`memset(buf+8, 0, 0x84)`) | V: same calls as above; `0xb35f80` returns the new object handle (-1 on failure; `0xad3a8c` tests it). Needed when we want the handle (ammo). |
| `0xad3a8c(dep, unit)` + `0xb08f3c(unit, weapon, mode)` | `dep` = 0x14+ bytes: tag id at +0xC, loaded u16 at +0x10, reserve u16 at +0x12 | V: creates the weapon (owner = unit, position irrelevant), writes `+0x286 = reserve`, `+0x28A = loaded`, returns handle. `0xb08f3c` modes: 0 free slot, 2 free slot + make current, 3 clear then current (V 0xb08f3c/0xad0174). It refuses (returns 0) if the unit lacks animations for the weapon label or no free slot; `0xad0174` then deletes the weapon with `0xb367c4`. |
Recommendation: **drop it on the ground in front of the player** (own placement + ammo write), not into the inventory. Reason: the two-weapon rule is enforced by the pickup code (not by `0xb08f3c`, H), so adding a third weapon natively could create a state the game never produces; a dropped weapon uses the normal pickup. "Weapon Drop" is also what the items are called. Mode 3 (replace everything) stays the trap's tool (Plasma Pistol Swap).

### 1.2 Calling convention and arguments (all `__fastcall` x64)
- Player handle: `u32 0xb21e34()` (V). Player datum pointer: `0xbbb8d0(DAT_181c40480, handle)` (V use in 0xad66c4); unit handle = `*(u32*)(player+0x64)`. Unit pointer: `0xb389a4(unit, 3)`.
- Tag id by name: `0xa9b43c(iter)` walks tags (iter: `+8 u16 cursor`, `+0xC out id`, `+0x10 class fourcc filter`, `-1` for any; stack object 0x18 bytes initialised like 0xa9ae28 does: cursor 0, id -1, class), `0xa9b25c(index)` -> name; or read the tag array directly (global `DAT_181c34fb0`, stride 0x20, id at +0xC, name pointer at +0x10, translate pointers by `(ptr - DAT_182ea3410) + DAT_182d9ce10`; V 0xa9b648). The tag id is `(salt<<16)|index` (entry +0xC); `0xa9b4bc` checks it against the table.
- Spawn at the player: replicate the body of 0xb21e84 for n = 1 (about 25 lines). Constants: distance 1.5 (`DAT_181859c60`), z +0.8 (`DAT_18180f9c8`), heading `atan2f(fwd.x, fwd.y)` as in the original (V: `atan2f(local_128, fStack_124)`; keep the arg order).

### 1.3 Thread
**Corrected after QA M1 (V):** the posted line runs synchronously: frame function 0x96480 -> pump 0x94590 -> 0xb21470 (compile) -> 0xacad70 (new HS thread) -> 0xacbb84 (runs it to completion) -> our evaluate. The per-tick HS update is a different path (game tick 0xaaf7d0 -> 0xacac10 -> 0xacbb84). Whether the two share a thread is not proven statically (0x89f00 takes critical section 0x1ba3ab8, the frame path does not); the gateway is therefore as safe as the dev console and phase A, and the first build logs `GetCurrentThreadId()` in the detour and in the worker. The earlier claim "R: this is the simulation thread" is withdrawn. The return protocol is `0xacbfac(thread, 0)` for void (V on 0xb1b950/0xb1b988), reached by a tail `jmp` in the evaluate; the detour resolves it from that jmp and always calls it (QA M2: the HS loop re-enters the evaluate while the thread's stack depth is non-zero).
Gateway design (matches the existing rules): MinHook on `0xb1b950` with a pattern from `ghidra_sig.ps1` (27 bytes, two calls: a fixed prologue + `E8 rel32` x2 is too short for uniqueness, so sign the 4 bytes before it or the table pointer; the gate `hook-patterns` decides, R). The detour pops one op from a lock-free queue the effect code filled, runs it under `__try/__except`, calls `0xacbfac(param_2, 0)` itself (resolve the address from the original's second call target at install), and never calls the original (so no warthog). All ops below run there; `Gate` (alive, cutscene) fields of `effect_queue.h` become readable (unit flags P+0xC2 & 4; cinematic: `*(u8*)(*DAT_182ea0208 + 10)`, A 3.1.3).
Alternatives: (a) hook the pump 0x94590 (same thread as the console compile, not the sim; H racy), (b) hook 0x96480 (shell loop; H racy). Both are worse than the gateway because the HS thread is already the engine's own safe point.
Return value channel: the detour can write the result (handle, success) into a DLL global and the existing pipe thread acks, which also fixes QA m1 (compile errors are no longer a silent loss: no compile happens for the native ops; the only HS text is the fixed `(cheat_spawn_warthog)`).

## 2. Ammo refill

Weapon rounds (V, 0xad3a8c): `u16 P_w+0x286` = reserve, `u16 P_w+0x28A` = loaded. Max values per weapon come from the weapon tag (V, defs `WeaponMagazine`, 112-byte elements): `magazines` at weapon tag +0x4F0 (count u32, ptr u32 -> translate), element: +4 rounds recharged (i16), +6 rounds total initial (includes loaded), **+8 rounds reserved maximum (excludes loaded)**, **+10 rounds loaded maximum**. Table (A 2.3, from the maps; initial / reserve max / loaded max): pistol 60/120/12, AR 240/600/60, needler 80/80/20, sniper 12/24/4, shotgun 24/60/12, rocket 4/8/2, flamethrower 300/600/100.
Procedure (gateway op `AmmoRefill`): player -> unit -> slot -> weapon handle (skip if slot 0xFF or handle -1) -> `0xb389a4(weapon, 4)` -> tag data `0xa9b648((i16)*(u32*)P_w)` -> magazine[0] maxima -> write both fields. Energy weapons (plasma pistol / rifle) have no ammo rounds; their battery/heat fields were **not located (U)**: the op should refill only when `magazines.count > 0` and acknowledge `skipped` otherwise (or also top up every other carried weapon: loop the 4 slots; recommended, because "Ammo Drop" while holding the plasma pistol would otherwise do nothing). R: that writing +0x286 (not another mirror) updates the HUD number; the engine's own 0xad3a8c uses exactly these two fields, so it should.
Per-weapon maximum is read from the tag at run time, so it follows the installed build with no table. Grenades: `P_unit+0x2FC[0..3]` u8 (frag, plasma, ...; V 0xad0174); cap from the globals grenade table (`GlobalsGrenade.maximum count`, U not read) - cap at 12 in the interim, R.
Rejected: the eqip ammo pickups (`powerups\<weapon> ammo`) exist for the held weapon only where the weapon exists and add the tag's pickup amount, not a full refill; HS has no ammo function; `cheat_infinite_ammo` is already a timed effect.

## 3. Overshield, camo, and Shields Down hold

### 3.1 Overshield (V)
`0xb9dc40(unit_handle) -> bool`: if shield (P+0xA0) <= 1.0: flags |= 0x10, if shield == 0.0 set it to 0.01 (`0x3c23d70a`), `P+0xC0 = 0`, if the unit has a (+0x1B2) block flag it, `0xc09fac(unit, 0x80)` (network/update mark); returns false (and does nothing) if the shield is already above 1.0. Then per tick in `0xb9d188` (V): flag 0x10 set -> shield += 1/30 per tick (`DAT_18194f150 = 0.0333`) until 3.0, then the flag clears. Above 1.0 with the flag clear (and `DAT_182e9f820 != 0`, in game): shield -= 0.00074074 (1/1350) per tick down to 1.0 (so 3.0 -> 1.0 takes 2700 ticks = 90 s). **That is what happens "when the powerup expires": a slow decay to the normal 1.0; there is no hard timer.** The pickup itself (0xad638c, type 2) does `0xb9dc40`, then `0xad61a4(player)` for the screen flash (`0xbab2b8` with fixed colour constants), then deletes the eqip.
So: op `Overshield` = `0xb9dc40(unit)`; if it returned true also `0xad61a4(player_handle)`; if false (already overshielded) -> reset the shield to 3.0 by writing `P+0xA0 = 3.0` (H; harmless: the decay branch handles it) or skip; I recommend the write so a second overshield item still does something.
Medkit interaction (A QA M2): `0xc58540` clamps the shield fraction to <= 1.0, so a Medkit during an overshield cuts it. Keep, document.

### 3.2 Active camo (V code, R expiry)
`0xad66c4(player_handle, kind, ticks) -> bool` (kind 0 camo, 1 full spectrum): kind 0 first refuses (returns 0) when the unit is missing or its camo flag `P_unit+0x1D4 & 2` is already set (V), so a second camo while one runs does nothing; if `player+0xD0 == 0` it calls `0xad68b0(player, 0)` (unit +0x1D4 |= 2), else `0xad692c` (|= 4); then `player+0xD0 += ticks`, returns 1. The eqip pickup (0xad638c, types 3/4) calls it with `eqip +0x30C (powerup time, 30.0 s) * 30`; the camo ding/regrowth fields are on the weapon tag (+0x4CC/+0x4D0, `active camo ding/regrowth rate`, V defs).
Op `Camo(seconds)` = `0xad66c4(player, 0, seconds*30)` then `0xad6258(player)` for the flash. **R: the expiry** (the per-tick decrement of +0xD0 and clearing of unit flag bit 2 was not located; its existence is H because the eqip is documented as 30 s and the timer field exists). The HS fallback `cheat_active_camouflage` has no off switch (A 2.1), so do not use it.

### 3.3 Shields Down with a hold (new item, V)
V from `0xb9d188` (per-tick vitality update for every unit) and `0xba01f8` (shield damage):
- Recharge is entered only when `shield < max` **and** `i16 P+0xC0 == 0`. While `P+0xC0 != 0` and (object role +0x38 in {0,3}, i.e. the authoritative copy) the tick does `P+0xC0 -= 1` and nothing else.
- Damage that reaches the shield sets `P+0xC0 = (i16)(collision-model stun time * 30.0)` when the hit is >= the model's threshold (+0x108) or the shield reached 0 (0xba01f8 lines at the end; value factor `DAT_181813170 = 30.0` verified). The cyborg model's stun time is 6.0 s (A 2.5) = 180 ticks (H that this is the field behind that tag value).
- So the native trap = write shield `P+0xA0 = 0.0` and `P+0xC0 = N` (i16). N = 150 gives 5 s without recharge; `unit_set_current_vitality`'s native `0xc58540(unit, health_abs, shield_abs)` also works for the shield (it takes absolute values and fractions them), but it does not touch `+0xC0`, so write the field directly. Also clear flag bit 0x1000 (recharging) and 0x10 (overshield) so an active overshield does not re-fill the shield: `P+0xC2 &= ~0x1010`.
- Health untouched. Dead units: skip when `P+0xC2 & 4`. In a vehicle the player's unit is the biped inside; the write still applies (the vehicle has its own shield, not the effect's target: R).
- R: HUD shows the empty shield bar and the "shield depleted" sound plays naturally on the next tick? (`0xc58540` calls `0xb9db90` on a shield transition to 0; the direct write skips that callback. For fidelity call `0xb9db90(unit)` (V 0xc58540: "if shield was > 0 and new <= 0 then `0xb9db90`") after the write, which is the engine's own "shield depleted" hook (sound/flash), R.)
- The previous damage-hit design (QA B1) is dropped. All of this is tag-free, so it works on all 10 maps and cannot trip the scenario `references` rule.

## 4. Weapons absent from a map

Facts (V unless marked):
- **Tag data memory.** `0x839b0` allocates `DAT_182d9ce10 = VirtualAlloc(0, 0x5000000, MEM_COMMIT|MEM_RESERVE, PAGE_READWRITE)` (80 MiB); `DAT_182d9ce20 = base + 0x4000000`. The loader reads the map's tag data (`header+0x10` offset, `header+0x14` size, size must be <= 0x4000000 or the header is rejected, 0xa9b574) into the start of that block with one `0x92830(file_offset, size, dest)` call (0xa9ae28), and BSP data from `scenario.structure bsps[i]` (file offset, size, **virtual address**) to its own address by the same function (0xa9b158). Pointers inside tag data stay as 32-bit virtual addresses (`0x50000000 + offset`) and are translated at every use: `(ptr - DAT_182ea3410) + DAT_182d9ce10` (about 700 functions do this inline), so the block can live anywhere.
- **Free room.** Tag data is 7.2-12.8 MiB; the BSPs sit at the top of the first 64 MiB (lowest BSP address 0x53aae800..0x53c60000). **Free space between tag data end and the first BSP is 47.9-51.8 MiB in every map** (a10 49.3, a30 48.4, a50 48.2, b30 48.8, b40 48.0, c10 47.9, c20 51.8, c40 48.3, d20 48.4, d40 48.9). A full sniper closure is about 3.7 MB. So memory is not the constraint.
- **Tag table.** `*(u32*)block` = tag array pointer (virtual), count at `DAT_182b22f50+0xC`, global `DAT_181c34fb0` = translated array (stride 0x20: class fourcc +0, parent classes +4/+8, **id +0xC**, name ptr +0x10, **data ptr +0x14**, +0x18 "resource-loaded" flag, 0 on every campaign tag, V all 10 maps). `0xa9b4bc(id)` validates `id == entry.id` and `(i16)id < count`. 28 functions read `DAT_181c34fb0` live, so growing the table (move it into free room, bump count, update the two globals and the first dword) is mechanically simple. **U/R:** other cached pointers into the old array, and per-class state built at load.
- **What lives outside the tag data and how it is found.** Bitmap pixels: 745 of 804 bitmap data blocks in a30 (772 of 1,017 in c10) have the `external` flag and sit in `bitmaps.map` (V; the 59 internal ones read the *current* map file). Sound samples: all 6,714 (a30) permutations carry `samples.external = 1`; MCC ships no `sounds.map` next to the campaign maps (only `maps/custom_edition/sounds.map`), its audio goes through `halo1/sound/pc/*.lst.bin` + FMOD, so how a sound tag's samples are located is **U**. Model vertex/index data and BSP data are read from the map file at fixed offsets (V for BSP; H for models).
- **Resource-map loader that already exists** (`0xb805b0`, called per tag whose entry +0x18 is non-zero, class switch `bitm`, `font`, `hmt `, `snd!`, `ustr`): the engine can append tag data of these five classes from a separate file into the block. It is the engine's own "tag body from another file" feature, but only for those classes (no `weap`, `proj`, `mod2`, `effe`...), and no campaign tag uses it (all +0x18 = 0). So (b) MCC's shared resource maps cannot supply a weapon.

### 4.1 (a) Merge another map's tags into the running tag data
Dependency closure of the priority weapons (walked with the Invader defs over the real maps; all instances of one weapon have the same closure, V):
| Weapon | tags in closure | struct bytes | raw-data bytes | classes (examples) |
|---|---|---|---|---|
| sniper rifle | 245 | 205,046 | 3.42 M | 74 bitm, 44 part, 37 snd!, 34 effe, 14 pphy, 13 deca, 5 soso, 4 jpt!, 3 mod2, 2 antr, 2 coll, 3 wphi, proj, eqip |
| shotgun | 244 | | 3.34 M | |
| rocket launcher | 197 | | 3.06 M | |
| pistol (magnum) | 252 | | 3.74 M | |
Of those, **missing from a destination map that lacks the weapon** (same class + name not present): sniper into a10/b30/c10/c20/d40: 85-89 tags (17-18 bitmaps, 7-8 sounds, 3 gbx models, 2 collision models, 2 animations, 32 effects, 5 model shaders ...) = ~125 KB of structs + ~1.1 MB of raw data; shotgun into a10/a30/a50/b30/b40: 77-85 tags; rocket into a10/a30/a50: 63-64 tags. The rest is shared by name with the destination (common effects, bullet damage, pickups).
What a merge must do, in order:
1. Read the source map (read-only, from disk) and walk the closure with exact struct layouts (we have them: `tools/h1/tagdef.py` + defs for 70+ classes; the walker I used is ~100 lines; needs every class in the closure, including `mod2`'s `geometries` and shader chains; V that all classes in these closures have defs).
2. Remap **dependency tag ids** to the destination ids (reuse an existing destination tag with the same class and name, else append) and **rebase every internal pointer** (reflexive pointers, name pointers, raw-data pointers) to the new location. Raw data that points into the source map file (59 internal bitmaps, model geometry, sounds) must be re-pointed or re-read: **the engine reads such data from the destination map file at the stored offset, not from our source file (V for bitmaps: offsets are file offsets; H for models)**, so each must be copied into memory and the pointer switched, which only works where the engine reads from the in-memory pointer and not from the file by offset (U per class).
3. Insert before any per-class initialisation, i.e. right after the tag-data read inside `0xa9ae28` (so engine start-up code that walks the tag table sees them), or the new tags never get their derived state (gbx model vertex buffers, bitmap textures, shader compilation, sound registration). Every one of those init passes is unmapped (U). The few I saw: `0xa9b7d4` (post-read pass: scenario fix, `0xb805b0` resource loads, `0xa9b8c0`/`0xa9b994`/`0xabd744` lightmap/BSP fix-ups); `0xba5fac` loops the scenario palettes to "predict" resources for `weap`/etc. classes (mask 0x240) — tags outside the palettes were never predicted and `cheat_all_weapons` still spawns them (H that this works in the shipped game: the cheat exists).
4. Make it deterministic per map (same merge every load) so checkpoints keep valid ids; and sign/refuse on a build mismatch like the rest of the mod.
Where it can break (all R/U): per-class GPU/sound resources for appended tags; the scratch-string area of the HS compiler (unchanged); save-game/ checkpoint tables that record tag ids/counts; network/replay code that hashes the tag table; any code that assumed `tag_count` fixed at map load. A bad merge crashes MCC at mission load.
**Runtime injection after the level is running (the literal "load a tag into the running table")**: strictly harder than the load-time merge (the init passes have already run and cannot be re-run for one tag without touching every class's globals). **Verdict: not feasible as a normal feature.**
**Verdict for the load-time merge: feasible in principle (memory, table and pointer arithmetic are all fine), unproven in every engine-side respect. Effort: tool 1-1.5 weeks, DLL hook + class-by-class bring-up with crashes 1-3 weeks, Opus QA each round: 3-5 weeks total, ~40 % chance it works for models/sounds without further reverse engineering. Do a 2-day feasibility spike first (below) before committing.**

### 4.2 (b) MCC shared/resource maps
`bitmaps.map` (178 MiB), `loc.map`, `ui.map` hold only bitmap / sound / font / text / UI tags; weapons are not in them. Not an option (V by class list of `0xb805b0`).

### 4.3 (c) "Hidden cache under the map"
A map only holds the tags it was built with and we never write map files, so a hidden cache could only be a list of tags **already in the map**, i.e. exactly the native-presence table in 4.5. Nothing is gained over fallbacks. (A cache inside our own memory block is the merge in 4.1.)

### 4.4 (d') Excluded: a patched copy of the map
Redirecting the load to a modified copy of the `.map` (written elsewhere) would be the least risky engine-wise, but it writes 40-108 MB map files per mission (derived from game data), which the project's rule forbids ("we never write map files"); I list it only so nobody re-proposes it silently.

### 4.5 (d) Fallback-only coverage
Priority weapons in the tag array of each map (V, `maps` read; magnum = `weapons\pistol\pistol`):
| Map | sniper | shotgun | rocket | magnum | Other power weapons present (fallback pool) | Over shield eqip | Camo eqip |
|---|---|---|---|---|---|---|---|
| a10 | - | - | - | yes | none (AR, plasma pistol, plasma rifle only) | yes | - |
| a30 | yes | - | - | yes | needler | - | - |
| a50 | yes | - | - | yes | energy sword, fuel rod gun, needler | yes | yes |
| b30 | - | - | yes | yes | energy sword, fuel rod, needler | yes | yes |
| b40 | yes | - | yes | yes | energy sword, fuel rod, needler | - | yes |
| c10 | - | yes | yes | yes | needler | yes | yes |
| c20 | - | yes | yes | yes | flamethrower, needler | yes | - |
| c40 | yes | yes | yes | yes | energy sword, fuel rod x2, needler | - | - |
| d20 | yes | yes | yes | yes | flamethrower, fuel rod x2, needler | yes | yes |
| d40 | - | yes | yes | yes | fuel rod x2, needler | yes | - |
Present: sniper 5/10, shotgun 5/10, rocket 7/10, magnum 10/10 = 27 of 40 weapon cells native; **13 cells fall back**: sniper in a10 b30 c10 c20 d40, shotgun in a10 a30 a50 b30 b40, rocket in a10 a30 a50. Over shield eqip 7/10, camo eqip 5/10, but **both are available on 10/10 through the native paths in section 3, which removes powerups from the problem entirely.** Ammo (section 2) is 10/10.
Fallback rule (recommended, data-driven from `maps`): sniper -> [sniper, rocket, shotgun, fuel rod, needler, plasma rifle]; shotgun -> [shotgun, needler, plasma rifle]; rocket -> [rocket, fuel rod, plasma rifle]; magnum always. a10 is the weak map (only magnum + AR + plasma): Sniper/Shotgun/Rocket Drop there resolve to the plasma rifle, which the user will see as a downgrade; the notice must say what was dropped ("Plasma Rifle (no Sniper here)"). The user's stated intent is the net-new weapon, so this is a compromise to confirm (Q1 below).

### 4.6 (e) Spike worth doing: clone-in-place
Cheaper experiment than the merge: make a **new weapon tag in memory by cloning one the map has** (e.g. clone the pistol or AR tag struct + its `magazines`/`triggers`, change the numbers: rounds, zoom levels, fire rate), re-pointing only the weapon's own reflexives into free room and **reusing every dependency by id** (model, projectile, sounds, effects) from the cloned source. Needs only the table growth (4.1 "Tag table") and no per-class init because no new model/bitmap/sound is introduced. A "sniper" clone would look and sound like the donor gun but behave like a sniper (zoom, 1 round, damage via the donor projectile's damage... the damage lives on the projectile tag, so also clone the projectile). Effort 2-3 days after the gateway; R for object creation from a runtime-added `weap` tag (`0xa9b4bc` validation, object type tables keyed by tag index). Success tells us whether the table growth part of 4.1 is safe before investing in the tool.

## 5. Sound cue and on-screen text

### 5.1 Sound (V code; R audible)
- Native: `void 0xb32f00(i32 sound_tag_id, i32 object_handle, f32 gain)` = the body of `sound_impulse_start` (V: eval 0xb1e340 passes `(tag, object, real)` to it). `object_handle == -1` -> `0xb32e70(tag, gain)` (2D, not positional); gain clamped 0..1. It first loads the sound (`0xabd57c(tag)`), checks the sound tag's flag byte, and stamps the tag's "last played" fields (+0x90/+0x94).
- Sound tags present **by name in all 10 maps** (191 common `snd!` names, V): `sound\sfx\ui\pickup_health`, `sound\sfx\ui\shield_charge`, `sound\sfx\ui\shield_depleted`, `sound\sfx\ui\shield_hit`, `sound\sfx\ui\forward`, `sound\sfx\ui\cursor`, `sound\sfx\weapons\weapon_pickup_ammo\pistol_ammo`, `...\ar_ammo`, `...\grenade_ammo`, `sound\sfx\weapons\weapon_anims\pistol_ready`.
- Suggested cues (fits the item): weapon / ammo drop -> `weapon_pickup_ammo\pistol_ammo`; overshield -> `ui\shield_charge`; Shields Down trap -> `ui\shield_depleted` (the engine plays it itself if we call `0xb9db90`, so skip ours); medkit -> `ui\pickup_health`; camo -> `ui\forward`. All are the game's own pickup sounds, so they are discreet and familiar.
- **HS route is closed (V, QA B1 rule):** `sound_impulse_start` arg 1 has type 0x18 -> parser 0xbfafe8 -> scenario `references` block only. Checked all 10 maps: **no scenario references any of these sounds** (the only references of class `snd!` are level-specific dialogue/music; e.g. a10 has 175, a30 38; none of the ten candidate tags). Use the native.
- R: that 2D playback works with `object=-1` while the MCC audio device is up; that tag-id-by-array (not references) is accepted by `0xabd57c`.

### 5.2 On-screen text
Options, all native or tag-free HS:
1. **Help text** `void 0xad9d48(i16 message_index)` (V): sets `*(i32*)(DAT_182d91638 + 0x1168) = index` if the help-text flag `*(u8*)(DAT_182ea3270+1)` is set and the scenario has a hud-messages tag (`scenario+0x5A0 != -1`). The index is into that map's own `hmt ` tag (`levels\<map>\hud messages`). HS `hud_set_help_text` takes a message **name** (type 0x16, parser 0xbfbb64 -> 0xbfb354 over that tag; V) — so no universal name; all 10 maps have 3-31 messages, none in common.
2. **Make our own message** by rewriting the UTF-16 text of one existing message in the in-memory `hmt` text blob (data ptr at tag +0x00..: size, flags, ..., pointer; messages: name +0, start index into text blob +0x20 (u16), 64-byte elements at tag +0x20 reflexive). Constraint: new text must fit the old text length. Longest existing slot per map (characters incl. terminator, V): a10 101 (`tutorial_looking_choose_2`), a30 139 (`dia_search1`), a50 53 (`obj_rescue`), b30 47 (`dia_override`), b40 49 (`obj_chasm1`), c10 23 (`obj_find`), c20 52 (`obj_hold`), c40 48 (`dia_2`), d20 65 (`obj_jump`), d40 74 (`obj_retract`). **The weakest map (c10) still fits 22 characters**, enough for "Sniper Rifle Drop", "Overshield", "Camo (30 s)", "Shields Down!". Save the original characters and restore them after the notice (script-triggered messages with that name would otherwise show our text). Then `0xad9d48(index)`, and after ~4 s `HS: (hud_clear_messages)` (no arguments, so allowed by the references rule; V present, 0xb1f3d0).
3. Free engine feedback without any text: overshield/camo flashes (`0xad61a4`/`0xad6258`), `hud_blink_shield` (0xb1f260, bool arg, no tag), `hud_help_flash_restart` (0xb1e920), `player_effect_start` (two reals: rumble/shake). `print` (type 0x9 string) only reaches the console (A 1.1), not the HUD.
4. Not available: `cinematic_set_title` (type 0xe = scenario cutscene titles, per map), `display_scenario_help`/`hud_set_objective_text` (same message-name resolution).
Recommended notice = sound (5.1) + help text via the rewritten message (5.2.2) + the engine's own flash for overshield/camo. R: the visual style of a help message vs an objective message (`0xad9dcc` is the objective variant); pick by looking.

## 6. HS routes in this design and the scenario-`references` rule
| Command | Tag-typed argument? | Safe in all 10 maps? |
|---|---|---|
| `(cheat_spawn_warthog)` (gateway trigger) | none | yes |
| `(hud_clear_messages)`, `(hud_blink_shield true)` | none | yes |
| `(cheat_all_weapons)` with our globals entry (4.1 note) | none at compile time (list is runtime data) | yes |
| `sound_impulse_start`, `damage_object`, `effect_new`, `object_create` | tag/name argument | **no** (QA B1) -> native |
| `hud_set_help_text <name>` | message name, per map | only with the per-map name; native index instead |
Everything else in B is native and tag-by-id, so the references block never enters. The gate `effect-commands` stays valid for the remaining HS rows; a future check should assert the same condition (tag in `scenario.references`) for any new HS tag argument.

## 7. Risks and open points
- R: gateway really runs on the sim thread and re-entrancy: a second console post while an op runs (the queue is drained one op per HS evaluation).
- R: gateway trigger blocked if the engine evaluates `cheat_spawn_warthog` only with cheats enabled (A: no devmode gate in the HS path, V; the function itself is not gated).
- U: battery weapon fields; grenade maxima; camo expiry function; whether the +0xC0 stun write needs `0xc09fac(unit, 0x80)` (network update mark) for the HUD to refresh the shield bar (add it, harmless).
- Saves: effects are lost on revert (QUESTIONS #15). An injected/dropped weapon is a normal object and obeys that.
- Anti-regression: add the new RVAs (0xb1b950 gateway, 0xb21e34, 0xb389a4, 0xb35ebc, 0xb35f80, 0xb9dc40, 0xad66c4, 0xad61a4, 0xad6258, 0xb32f00, 0xad9d48, 0xa9b648, 0xbbb8d0) as RIP-anchored patterns in `ce_symbols.py` (project rule), not hard-coded.

## 8. Plan and effort (estimates, engineering days incl. QA rounds)
| Step | Content | Days |
|---|---|---|
| B1 | Gateway hook + op queue + readback fields (alive, cinematic) + ack path | 2-3 |
| B2 | Ammo refill, Overshield (3.1), Camo (3.2), Shields Down hold (3.3) natives | 2 |
| B3 | Weapon Drop (own placement + ammo write) with the fallback table generated from `maps` (`tools/h1/build_effects.py` extended) | 2 |
| B4 | Notice: sound + rewritten help text + clear | 1-2 |
| B5 | Playtest checklist and fixes (R items) | 2-3 |
| Spike | 4.6 clone-in-place | 2-3 (optional) |
| Merge | 4.1 load-time merge | 15-25 (only if the user insists; after the spike) |
Opus QA per phase as per the orchestration model; the gateway and the memory writes are "injected into the game process", so T2 review is mandatory.

## 9. Artifacts
Scratch (not in repo): `C:\Users\jwmew\AppData\Local\Temp\claude\1d01ebd84adc61dd\f4a7c1ba-bc10-4186-b16d-315f68b0a8da\scratchpad\b` (`clos.py` closure walker, `inj.py` per-map missing-tag counts, `hmt.py` hud message dump, `ext.py` external-resource stats, Ghidra dumps `tag*.txt`, `sh*.txt`, `pw*.txt`, `hud*.txt`; copy of the Ghidra project in `proj/`).
