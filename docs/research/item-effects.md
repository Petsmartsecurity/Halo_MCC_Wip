# Item effects (good items and traps instead of plain filler) - research, CE first

Build: halo1.dll `2025.08.16.178512.1-Release` (image base 0x180000000, all addresses are RVAs). Maps: `halo1/maps/*.map` read with `tools/h1/maplib.py`.
Confidence: **V** = verified in the decompile/bytes/map data, **H** = hypothesis from code shape, **R** = needs the running game, **U** = unknown.
Reproduce: `tools/shared/ghidra_query.ps1 -Name halo1 -Program halo1.dll -ScriptArgs <rva>[,<rva>]` (decompile + callees + callers), `-Script XrefsTo.java` for references.
Nothing here was run in the game. No code was changed.

## 0. Answer in one screen

1. **The DLL can run HaloScript on CE. V statically.** `engine vtable[9]` (0x955c0) pushes `_strdup(str)` with type 0xFFFFFFFF and a "string" flag onto an `SList`; the per-frame pump (0x94590) pops it, and if it
   starts with `"HS: "` calls the console evaluator `0xb21470(str+4)`. The existing `shell_level_load.cpp` already finds the engine object and vtable[9]. The comment "level load" in that file is wrong (see 1.1).
2. **HS functions exist and are real (not the "unsupported" stub) for:** `object_set_shield`, `unit_set_current_vitality`, `unit_set_maximum_vitality`, `physics_set_gravity`, `game_speed`, `damage_object`, `damage_new`, `effect_new`, `player_add_equipment`,
   `cheat_*` functions, six `cheat_*` boolean globals (all read by the engine), `object_create*` (scenario names only), `player0_look_invert_pitch`, `unit_impervious`, `object_set_scale`. **CE HS has no way to hand a unit an arbitrary weapon** (no `unit_add_weapon`,
   no `unit_add_equipment`; strings absent) and **no arbitrary-tag object create**.
3. **Native engine functions fill that gap (all located and decompiled, V):** `spawn_in_front_of_player(entries,n)` 0xb21e84 (what `cheat_all_weapons` uses), `object_placement_data_new` 0xb35ebc + `object_new` 0xb35f80,
   `weapon_for_unit(profile_dep, unit)` 0xad3a8c (creates a weapon with explicit loaded/reserve ammo), `unit_add_weapon(unit, weapon, mode)` 0xb08f3c, `unit_clear_weapons` 0xb08ebc, tag table walk (0xa9b43c/0xa9b25c). Calling them needs one new hook (engine tick, to run on the game thread).
4. **Weapon availability is per map** (section 2.3): pistol (magnum), assault rifle, plasma pistol, plasma rifle, needler, frag + plasma grenades, health pack, AR/pistol/needler ammo exist in all 10 maps. Sniper: a30 a50 b40 c40 d20. Shotgun: c10 c20 c40 d20 d40.
   Over shield pickup: a10 a50 b30 c10 c20 d20 d40. Camo pickup: a50 b30 b40 c10 d20. **CE campaign maps have an empty cheat powerup list and an empty cheat weapon list**, so `cheat_all_powerups` does nothing and `cheat_all_weapons` falls back to every `weap` tag (junk: turret guns).
5. **Recommended first CE set** (section 4.4): phase A needs zero new hooks (only the existing vtable[9]), phase B adds one tick hook and the native spawn/weapon calls. The launcher must persist an "effects applied" cursor, because it replays every item to the DLL on every (re)connect (section 3.5; this is the main correctness risk).

## 1. Mechanism for CE

### 1.1 The "HS: " string channel (V)
| Step | Where | Evidence |
|---|---|---|
| Engine object global | `DAT_182e3b8c0` = RVA **0x2e3b8c0** | the pump reads it (0x94590), and `shell_level_load.cpp` finds the same global by scanning `CreateGameEngine` (docs/research/h2-base-hooks.md 3.1 gives 0x2e3b8c0 for halo1) |
| vtable | data at 0x17f1578; slot 3 = 0x93ce0 (data ref 0x17f1590), **slot 9 = 0x955c0** (data ref 0x17f15c0 = base + 9*8) | `XrefsTo 0x955c0`, `0x93ce0` |
| slot 9 `(engine, const char*)` | 0x955c0: `InterlockedPopEntrySList(engine+0x440)`, `*(u32*)(node+0x18)=0xFFFFFFFF`, `*(u8*)(node+0x1c)=1`, `node+8 = _strdup(str)`, `InterlockedPushEntrySList(engine+0x430, node)` | decompile 0x955c0 |
| consumer | pump **0x94590** (no args; flushes `engine+0x420` and `+0x430` SLists, reverses, switch on `node+0x18`). `default:` (also reached by 0xFFFFFFFF) with the string flag: `strncmp(s,"MPBOT: ",7)`, else `strncmp(s,"HS: ",4)==0` -> **`FUN_180b21470(s+4)`**. Strings at 0x17f0948 ("MPBOT: ") and 0x17f0950 ("HS: ") are referenced only by 0x94590 (`XrefsTo`). After use the node's string is `free`d and the node returned to `engine+0x440`. | decompile 0x94590 lines `default:` |
| thread | pump is called first thing by **0x96480** (per-frame engine update), itself called by **0x879b0** (the frame function: it calls 0x96480, then the UI update 0x1ac130 ...). Same table pointers appear as data at 0x3c174f8/0x19bb010. SList push/pop are lock-free, so **calling vtable[9] from any thread (the pipe thread) is safe** and the string is evaluated on the engine's frame thread. | `XrefsTo 0x94590, 0x96480`; decompile 0x879b0 |
| evaluator `0xb21470(const char*) -> bool` | `0xb21278` trims at `;` (comment), strips whitespace, and if the text is not `(`-wrapped decides: first token not a global -> wrap `"(%s)"`; global with value -> `"(set %s)"`; two top-level forms -> `"(begin %s)"`. Max 0x400 chars. `0xbf86e4` compiles it (**uses the last 0x400 bytes of the scenario's "script string data" as scratch**, or a malloc'd buffer if `DAT_181b860a8 == -1`). On success `0xacad70(expr)`: if `*DAT_181c403b0 != 0` (hs runtime up) creates a type-2 HS thread (`0xacb7bc(2,-1)`) and starts it (`0xacbdc0`). On compile error `0xb20cdc` prints to the console. Return value true = compiled and started. The caller `0xba9a3c` is the dev-console input line, so this is the normal console path. | decompile 0xb21470, 0xb21278, 0xacad70, 0xbf86e4, 0xba9a3c |
| scratch is safe | each of the 10 maps ends its script string data with **exactly 1025 zero bytes** of slack (size 11,975-33,418, last nonzero byte at size-1025). The console scratch (last 1024 bytes) therefore never overwrites a string. | `maps` read, `strdata.py` |

**Not gated (V):** between slot 9 and `0xb21470` there is no devmode or cheat check. Console gating in retail CE lives in the console UI (ba9a3c's callers), not in this path. U: MCC's own UI layer may refuse to open the console, irrelevant here.
**What it cannot do (V):** no result channel (a compile failure only prints). Modes: needs the hs runtime (`*DAT_181c403b0`) and, for non-scratch compile, a loaded scenario; in the main menu there is no scenario (H: `DAT_181b860a8 == -1` branch compiles, but object lookups fail).
**When processed (V/H):** every frame including menus; the evaluation itself is an HS thread that runs inside the game tick, so it does not execute while the game is paused (R: whether the first evaluation is immediate or on the next hs update; both are fine).
**Caveat for the existing hook (V):** `DetourShellLevelLoad` wraps vtable[9] and sends a `SHELL_LEVEL_LOAD` pipe line for every call. Our own HS posts must call the saved original (`g_original`), not `vtable[9]` again, or they flood the launcher with fake "level loads". MCC never calls slot 9 itself in CE as far as the existing logs show (U; no `SHELL_LEVEL_LOAD` line is in any stored telemetry, only the diagnostic hook prints it).

### 1.2 Can we call the evaluator directly? (V code, R behaviour)
`0xb21470` (63 bytes of logic, `bool(const char*)`) can be called from a detour on the engine thread. Advantage: it returns whether the command compiled (tag name missing, bad type), which the string channel cannot report. Cost: one more signature to pin (check_mod_patterns gate). Recommended for phase B; phase A uses the string channel.

### 1.3 Native alternatives (V decompile, R behaviour)
Everything below is plain code in halo1.dll. Run them from a detour on the frame function (0x96480 or the pump 0x94590), never from the pipe thread.
| Function | RVA | Signature (V) | Notes |
|---|---|---|---|
| local player lookup | 0xb21e34 | `u32 first_player_with_unit()` iterates the players array (`DAT_181c40480`, stride 0xC20); returns the player datum handle, -1 if none; skips players whose `+0x64` (unit handle) is -1 | "in mission and alive" test: result != -1 |
| spawn in arc in front of player | **0xb21e84** | `void(entry* tags, i16 count)`, entry stride 0x10, tag id at +0xC; gets the player's unit via `*(player+0x64)`, positions with `atan2f/cosf/sinf` around the facing, builds placement data and spawns | this is how `cheat_all_weapons/all_powerups/all_vehicles` work. Works for **any tag id** (weapon, equipment, projectile). |
| placement + create | 0xb35ebc, 0xb35f80 | `placement_data_new(buf, tag_id, owner_handle)` (0x84-byte memset at +8, position at +0x1C/+0x20/+0x24, facing at +0x40..), `u32 object_new(buf)` (adjusts for `DAT_182b236e0`, calls 0xb35fd4) | used by ~25 callers (weapon fire, spawn, cheats) |
| give weapon w/ ammo | 0xad3a8c | `u32 weapon_for_unit(const u8* dep, u32 unit)`; `dep` is a profile weapon block: tag id at +0xC, **loaded u16 at +0x10, reserve u16 at +0x12**; writes them into weapon obj +0x2be / +0x2ba | returns weapon handle or -1 |
| attach weapon | 0xb08f3c | `bool unit_add_weapon(u32 unit, u32 weapon, i16 mode)`; mode 0 = add to a free slot, 1/2 = also make it current (2 = ready/hold), **3 = clear all weapons first (0xb08ebc) then set as current** | `player_add_equipment` (0xad0174) calls it as reset -> 0xb08ebc, then mode 2 |
| clear weapons | 0xb08ebc | `void unit_clear_weapons(u32 unit)` | |
| delete object | 0xb367c4 | `void object_delete(u32 handle)` | |
| shield/health set | 0xc58540 | `void unit_set_current_vitality(u32 unit, float health_abs, float shield_abs)`; no-op if `obj+0xF6 & 4` (H: dead); fraction = abs/max (+0xC8 max health, +0xCC max shield, written to +0xD0 / +0xD4), clamped to 1.0 | |
| shield fraction set | 0xc57e94 | `void object_set_shield(u32 obj, float frac)`: `obj+0xD4 = clamp(frac,0,1) * obj+0xCC` | the one-line "shields to zero" |
| tag walk | 0xa9b43c, 0xa9b25c | `i32 tag_next(iter*)` (iter: +8 u16 cursor, +0xC out id, +0x10 class filter, -1 = any), `char* tag_name(i16 index)`; tag table `DAT_181c34fb0` (stride 0x20: class, parent, grandparent, id at +0xC, name ptr at +0x10) | resolves "weapons\sniper rifle\sniper rifle" -> id at runtime; same layout as `maplib` |

### 1.4 Mechanism ranking
1. HS string channel for everything HS can do (phase A). Needs nothing new in the DLL except an exported `PostHaloScript(const char*)`.
2. Frame-hook + natives for item spawning, weapon swap and the live grenade (phase B).
3. Not recommended: poking object memory fields directly (overshield via obj+0xD4 > max, grenade counts at unit +0x2FC[4]) except as a documented fallback; fields are V from decompile but not re-verified in play.

## 2. Effects: HS function / native, status

### 2.1 HS functions found in the function table (V, table walk 449 entries; entries share the parser 0xbfbc30)
Shared-stub check: **32 functions evaluate to 0xaccf44** (`cheats_load`, `sound_cache_flush`, `profile_*`, `debug_memory*`, `ai_debug_*`, `time_code_*`, `map_name` ...) = the "unsupported" no-op stub; 6 share 0xb18d60 (`log_print`, `breakpoint`, `ai_select`, `core_save_name`, ...); a few pairs. **None of the functions used below is in a shared-stub group.**
| Function | Eval RVA | Args (type ids from the entry) | Real? |
|---|---|---|---|
| `object_set_shield` | 0xb1977c | object(0x25), real | V -> 0xc57e94 |
| `unit_set_current_vitality` | 0xb1ae88 | unit(0x26), real health, real shield (absolute values) | V -> 0xc58540 |
| `unit_set_maximum_vitality` | 0xb1adc8 | unit, real, real | V (not decompiled) |
| `units_set_current_vitality` | 0xb1aee8 | unit list | V by table only |
| `physics_set_gravity` | 0xb19e60 | real | V: `*DAT_182ea87a8 = arg * const(0x18194f020)`; `physics_constants_reset` 0xb19e48 undoes it |
| `game_speed` | 0xb20054 | real | V: `*(DAT_182e9fd68+0x18) = arg` (R: effect and side effects) |
| `damage_object` | 0xb19a1c | damage tag, object | V -> 0xc58310 -> 0xb9ea28 (damage a unit); tag-name arg works without scenario names |
| `damage_new` / `effect_new` | 0xb199d4 / 0xb1992c | tag, **cutscene flag** | V real; needs a scenario cutscene flag, so useless for us |
| `player_add_equipment` | 0xb1db54 | unit, **starting profile (scenario)**, bool reset | V -> 0xad0174; profiles come from the scenario (`player starting profile` @ +0x348), 2-5 per map, names in 2.3 |
| `object_create` / `_anew` / `_containing` | 0xb19488 / 0xb19514 / 0xb1955c | **scenario object name** | V real; no tag-based version |
| `object_destroy` | 0xb194d0 | object | V |
| `object_teleport` | 0xb196d0 | object, flag | V (cutscene flag) |
| `object_set_scale` | 0xb1a290 | object, real, ticks | V by table |
| `unit_impervious` | 0xb1b3b4 | unit, bool | V -> 0xc587a4 |
| `unit_kill` / `unit_set_enterable_by_player` / `unit_enter_vehicle` / `unit_exit_vehicle` | | | V present |
| `unit_get_health` / `unit_get_shield` / `unit_get_total_grenade_count` / `unit_has_weapon` | 0xb1b1cc / 0xb1b218 / 0xb1b264 / 0xb1b2b4 | | V present, fractions for health/shield |
| `player0_look_invert_pitch` | | bool | V present (R: whether it persists into the player profile; do not use until checked) |
| `cheat_all_weapons` | 0xb1ffc4 | - | V -> 0xb21794: globals weapon list (+0x14C), **else every `weap` tag** (see 2.3) -> spawn arc |
| `cheat_all_powerups` | 0xb1b934 | - | V -> 0xb2186c: globals "cheat powerups" list (+0x158); **empty in all 10 maps** -> does nothing |
| `cheat_spawn_warthog` | 0xb1b950 | - | V: finds a multiplayer-info vehicle whose name contains "warthog", spawns it |
| `cheat_active_camouflage` | 0xb1b988 | - | V -> 0xb21d0c: sets player unit `+0x394 = 1.0` (camo) and flags `+0x208 |= 2` (**no timer, no off switch** in this function) |
| `cheat_give_some_gun` / `cheat_all_chars` | 0xb1ffe0 / 0xb20018 | - | V present, not analysed |
| `cheat_teleport_to_camera` | 0xb1b96c | - | present (do not use) |
| `cheats_load` | 0xaccf44 | - | **stub** |
| `game_save` / `game_revert` / `game_safe_to_save` / `checkpoint_save` | 0xb1e15c / 0xb1e1d4 / 0xb1e098 / 0xb1fe20 | | V real (not needed) |
| `unit` (object -> unit cast) | 0xaca610 | | V (entry 0x1890660); needed to write `(unit (list_get (players) 0))` |
| `players`, `list_get`, `local_players` | 0xb192d4 / 0xb19844 / 0xb192b8 | | V |
`sleep`, `begin`, `set`, `if`... exist with their own parsers (0xbf7ea8, 0xbf7024, 0xbf7698) (V entries), so multi-step commands with `(sleep n)` inside one console thread are possible (R).

### 2.2 `cheat_*` booleans (V)
Globals (type 5 entries, value at `0x1c421a8..b1`): `cheat_deathless_player` 0x1c421a8 (read by 0xb9d9e0, 0xb9ea28, 0xb9fbd0 = damage/shield-depletion code), `cheat_jetpack` 0x1c421a9 (read by 0xa97cf4, 0xbb4c44, 0xbb5618), `cheat_infinite_ammo` 0x1c421aa (read by 0xafbe54, 0xb0a268, 0xb77628 ... = weapon fire), `cheat_medusa` 0x1c421ae (0xccfdd4), `cheat_omnipotent` 0x1c421af (0xb9ea28), `cheat_bottomless_clip` 0x1c421b1 (0xb77628, 0xb78de8). **All are consumed by engine code, so setting them has an effect.**
They are **written by 0x85190, 0x8b3b0, 0x89f00, 0xaae97c** (V from XrefsTo; H: scenario/mission start resets). So a cheat does not survive a mission load or (H) a revert, which is what we want for a timed effect, and the DLL must still send the "off" command at the end of the timer (and R: whether the writers also run on checkpoint revert).
Set syntax: `(set cheat_infinite_ammo true)` (the console wrapper turns `cheat_infinite_ammo true` into the same).

### 2.3 Per-map availability (V, `maps` read; `maps.json` in scratch)
Missions (index order of `item_handler.cpp`): a10 Pillar of Autumn, a30 Halo, a50 Truth and Reconciliation, b30 Silent Cartographer, b40 Assault on the Control Room, c10 343 Guilty Spark, c20 The Library, c40 Two Betrayals, d20 Keyes, d40 The Maw.
| Tag | Maps with the tag | Initial / reserve max / loaded max |
|---|---|---|
| `weapons\pistol\pistol` (magnum) | all 10 | 60 / 120 / 12 |
| `weapons\assault rifle\assault rifle` | all 10 | 240 / 600 / 60 |
| `weapons\plasma pistol\plasma pistol` | all 10 | battery (0) |
| `weapons\plasma rifle\plasma rifle` | all 10 | battery (0) |
| `weapons\needler\needler` | a30 a50 b30 b40 c10 c20 c40 d20 d40 (not a10) | 80 / 80 / 20 |
| `weapons\sniper rifle\sniper rifle` | a30 a50 b40 c40 d20 | 12 / 24 / 4 |
| `weapons\shotgun\shotgun` | c10 c20 c40 d20 d40 | 24 / 60 / 12 |
| `weapons\rocket launcher\rocket launcher` | b30 b40 c10 c20 c40 d20 d40 | 4 / 8 / 2 |
| `weapons\flamethrower\flamethrower` | c20 d20 | 300 / 600 / 100 |
| `weapons\energy sword\energy sword` | a50 b30 b40 c40 | - |
| `weapons\fuel rod gun\fuel rod` | c40 d20 d40 | |
| eqip `powerups\health pack` | all 10 | |
| eqip `powerups\over shield` | a10 a50 b30 c10 c20 d20 d40 | |
| eqip `powerups\active camouflage` | a50 b30 b40 c10 d20 | |
| eqip `powerups\double speed` | b30 only | |
| eqip `weapons\frag grenade\frag grenade`, `weapons\plasma grenade\plasma grenade` (also `proj` of the same name) | all 10 | |
| eqip ammo: `assault rifle ammo`, `pistol ammo` | all 10; `needler ammo` all but a10; `sniper rifle ammo` a30 a50 b40 c40 d20; `shotgun ammo` b30 c10 c20 c40 d20 d40; `rocket launcher ammo` b30 b40 c10 c20 c40 d20 d40; `flamethrower ammo` c20 d20 | |
Real weapon tags in `weap` that `cheat_all_weapons` would spawn in the fallback include `characters\sentinel\sentinel`, `vehicles\banshee\banshee gun`, `vehicles\warthog\warthog gun`, ... (V): **do not use `cheat_all_weapons`**. A weapon whose tag is not in the running map **cannot be spawned** (no tag, nothing to load); effects need a fallback list per slot (section 4.3).
Scenario starting profiles (for `player_add_equipment`, V): a10 `player0_starting_profile, a10_coop_profile, player1_starting_profile, bridge0_profile, bridge1_profile`; a30 `player0_starting_profile, a30_coop_profile`; a50 `a50_starting_profile, coop_starting_profile, a50_starting_profile`; b30 `player0_..., b30_coop_profile`; b40 `b40_starting_profile, coop_...`; c10 `c10_starting_profile, c10_coop_profile`; c20 `'', '', easy_start`; c40 `b40_starting_profile, coop_...`; d20, d40 two unnamed. A profile can only replace the player's loadout with what the level designers defined (good for a "reset to the level's starting kit" effect, not for a specific gun). U: contents of each profile not dumped (offsets known: weapon dep at +0x28 and +0x3C, grenades +0x50..+0x53).

### 2.4 Effect by effect
| Effect | Mechanism | Status |
|---|---|---|
| **Sniper (full) / shotgun / magnum / needler / rocket / plasma rifle next to the player** | native `0xb21e84` with one fabricated entry (tag id from the tag walk). Ammo: a spawned weapon uses the tag's *initial* ammo (sniper 12 total). "Fully loaded" = create via `0xad3a8c` with loaded=max, reserve=reserved max and drop/attach, or give the ammo pickup too | spawn V (code), ammo-on-spawn H, R in game. Only if the tag exists in the map |
| **Weapon directly in inventory** | `0xad3a8c(dep{tag,loaded,reserve}, unit)` then `0xb08f3c(unit, weapon, 0 or 2)` (this is `player_add_equipment`'s own sequence) | V code, R |
| **Over shield** | spawn eqip `powerups\over shield` in front (player touches it). Fallback where absent: full shield (`object_set_shield 1`) or H: write obj+0xD4 = 3.0 * max shield (overshield is shield above max) | spawn V code, R pickup; fallback H |
| **Camo (timed)** | eqip pickup where present (30 s native timer); or `cheat_active_camouflage` (permanent until the unit is hurt? R) | pickup V code; cheat has no off, so only as "until revert" |
| **Health pack / medkit** | eqip `powerups\health pack` (all maps) or HS `(unit_set_current_vitality (unit (list_get (players) 0)) 9999 9999)` (clamps to full) | V |
| **Grenades** | eqip frag/plasma (all maps) via spawn | V code |
| **Invulnerable / one-hit-kill / jetpack / infinite ammo, N seconds** | `(set cheat_deathless_player true)` ... `false` after N s (timer in DLL) | V the flags are consumed; R for feel; jetpack and medusa are chaotic: leave out of the first set |
| **Low gravity / heavy gravity, N seconds** | `(physics_set_gravity 0.4)` / `2.0`, then `(physics_constants_reset)` | V |
| **Shields to zero** | `(object_set_shield (list_get (players) 0) 0)` | V code; R the HUD |
| **Health to 1 shot** | native `0xc58540(unit, 1.0, current)` or HS `(unit_set_current_vitality (unit ...) 1 0)`; absolute units, so health 1 of ~75 | V; high risk (see section 3) |
| **Gun turned into a plasma pistol** | native: `0xb08ebc(unit)`, `0xad3a8c({plasma pistol tag, 0, 0}, unit)`, `0xb08f3c(unit, w, 2)` (or mode 3). A plasma pistol has no ammo, so it is a pure downgrade; in all 10 maps | V code, R behaviour of mode and of held weapon |
| **Live grenade at the feet, full fuse** | native: placement of a `proj` tag at the unit's position with a small downward velocity: **plasma** `weapons\plasma grenade\plasma grenade` (tag: fuse 2.0 s, starts "when at rest", arming 0, V from the map) is the clean one; **frag** (arming 1.5 s, timer 0.5 s, starts "after first bounce", V) needs a bounce, so give it a velocity (R). Both exist in all 10 maps. H that `object_new` of a `proj` tag creates a working projectile (it is the same path weapon fire uses). Fallback with no fuse: `(damage_object "weapons\frag grenade\explosion" (list_get (players) 0))` (tag exists in all maps, V; instant, no object) | H/R |
| **Slow motion / fast** | `(game_speed 0.5)` / `(game_speed 1)` | V code, R side effects (audio, timers, AP kill telemetry) |
| **Skull traps (Blind, Famine, Fog ...)** | existing `skull_hook.cpp` forced masks for N minutes | needs a "timed force" API; the mod already owns it. R |
| **Spawn hostile AI near the player** | `ai_place` needs a scenario encounter name; actor creation from a tag was not located | U |
| **Disarm** | `0xb08ebc(unit)` | V code, R |
| **Invert look / freeze input** | `player0_look_invert_pitch`, `player_enable_input` | present; leave out (may persist or soft-lock) |

## 3. Safety

### 3.1 When an effect may be applied
All of these are test-and-defer (never drop the item, never apply while unsafe):
1. **In a mission (V/H):** `GetPlayer0Unit()`: `0xb21e34 != -1` (a player with a unit handle exists). The existing `SetInMission` flag is also true after the mission load hook, but it is set false only on shell messages 0x1/0xD and the existing `g_quitLockedMission` path; use the engine's own player table as the truth.
2. **Alive:** unit object `+0xF6 & 4 == 0` (H: dead flag; 0xc58540 refuses to touch units with it set). Also check unit health fraction (+0xD0) > 0.
3. **Not in a cinematic:** `*(u8*)(*DAT_182ea0208 + 10) == 0`. V: `cinematic_start` (0xac62b0) sets it to 1, the frame function 0x879b0 reads it. (`DAT_182ea0208` is a pointer variable; read it as a pointer, then +10.)
4. **Not loading / not paused:** do not run natives while the shell has paused the game (shell messages 0 pause / 1 resume are already observed by the existing shell-command hook), and wait one second after a mission load (the scenario and HS runtime are up, the player's unit exists).
5. **Not in a vehicle (traps and spawns):** unit's vehicle field was not located (U); skip the check initially and accept that a weapon spawn in a vehicle is harmless and a plasma swap just changes the infantry weapons. Vehicle seat check can be added once the offset is known.
6. **Traps only:** at most one trap per 20 s, never within 10 s of a mission load or a checkpoint, never if shield and health are both already below 25 % (so traps cannot chain into a death spiral), and a trap is always deferred, not dropped.
Good items have no such guard except 1-3.

### 3.2 Queueing
The DLL keeps a bounded FIFO (64) of pending effects. Each frame the tick hook (phase B) or a 250 ms timer (phase A, string channel) tries the head: apply -> `EFFECT_ACK ok`; unavailable in this map -> substitute from the fallback list -> still none -> `EFFECT_ACK skipped` (the launcher marks it consumed and logs it; a skipped good item is the cost of a map without the tag). Not in mission -> keep. Effects survive the player being in the menu or between missions because the launcher also holds them (3.5).

### 3.3 Checkpoint interaction
An effect applied after the last checkpoint is **lost when the game reverts** (spawned objects, weapons, vitality all are part of the saved game state; H). Cheats and the timed booleans reset anyway (written by the mission-start code, 2.2). Decision needed from the user (QUESTIONS #14 candidate): accept the loss (simple, honest, makes traps escapable by dying: abuse), or re-apply "persistent" good effects after a revert. Recommended: **accept, document it, and do not apply a trap within 10 s before a likely save**. R: how to detect a revert (the mission-load hook does not fire on revert in observed telemetry? U; `game_revert` 0xac360c sets flags only).

### 3.4 Abuse and failure cases
- A trap that an ally sends in bulk (AP `!admin`/send-item loops): rate limit and cap queued traps (e.g. drop to 10 queued, newest kept; log). A seed option `effects_cooldown_seconds`.
- Death by trap (live grenade while at 10 % health): trap guard 3.1.6; the player can still die, that is the point of a trap, but it must not make a checkpoint unwinnable: no health-to-1 trap in the first set.
- Weapon loss traps in boss/cutscene fights: swap only touches the *player's* weapons; the old weapon is deleted in `unit_clear_weapons`, so a mission-critical weapon (none in CE) is not at risk, but the player loses ammo. Option: drop the old weapon on the ground instead (U: no drop function located; `0xb0935c` looks like the drop path, not decompiled).
- Co-op: `player1`: all effects target player 0 only (the first player with a unit); co-op is not supported by the mod today.
- Anti-cheat: off by user statement; `cheat_*` globals do not require it, but if MCC re-enabled EAC the `HS:` path and the writes would be the red flags. Out of scope.
- Console-scratch write (1.1) is the only game-memory write of the HS path and is safe by construction (V, 1025-byte zero slack in all 10 maps); native paths in phase B write only through the engine's own functions.

### 3.5 Idempotency: the launcher replays every item (V, important)
`APBridge::ConnectSlot(... 0b111 ...)` makes the server resend the **entire** item list on every connect (apclientpp `set_items_received_handler`, items carry `index`). `APBridge::OnItemsReceived` buffers them all and `ReplayBufferedItems()` re-sends every one to the DLL as `ITEM_RECIVED: <id>` whenever the DLL connects. Mission/skull items are idempotent sets; **effect items are not**. Without a cursor every reconnect or DLL restart would replay all past effects (a stream of grenades). Required design:
- The launcher records the highest **applied item index** per seed+slot (same keying as `haloap_pending_<hash>.txt`, e.g. `haloap_effects_<hash>.txt`), advanced only by `EFFECT_ACK`.
- Effect ids are filtered out of `ReplayBufferedItems`; they are sent as `EFFECT: <index> <item id>` once, in index order, only for `index > cursor`.
- `NetworkItem.index` is -1 for starting inventory and non-synced items (apclientpp.hpp:283): effect items must never be started-inventory (apworld never precollects them); treat index -1 as "apply once, no cursor", logged.
- Persist the pending (not yet ack'd) queue so a crash does not lose a good item; cursor only moves forward.

## 4. Design

### 4.1 Item IDs
Existing blocks (V, `data/constants.py`, `items.py`, ADR-001/004): item `1` plain filler; `90001..90023` skull disablers (`SKULL_OFFSET 90000`); mission Access items = mission offset (`100000 + 1000n` CE, `200000 + 1000n` H2); locations separately `1e9 + ...` (kill checks). Items and locations are separate id namespaces in AP, but we keep them apart anyway.
**Proposal: effect items `80000 + game*1000 + k`** (game digit as in `constants.py`: 1 CE, 2 H2, 3 H3, 4 H4, 5 ODST, 6 Reach; k = 1..99 good/useful, 101..199 traps, 201..299 reserved). CE: 81001..81099 good, 81101..81199 traps. Block 80000..89999 is free in every file read. Item 1 stays for the "empty filler" so old seeds remain valid; names are append-only after the first release (same rule as the lessons).
Names like `"Effect: Full Shields"`, `"Trap: Plasma Pistol"` keep trap/good grouping obvious in the player's log.

### 4.2 CE item table (first proposal)
| k | Name | Classification | Phase | Mechanism |
|---|---|---|---|---|
| 81001 | Medkit (full health and shield) | useful | A | `unit_set_current_vitality 9999 9999` |
| 81002 | Recharged Shields | filler | A | `object_set_shield ... 1` |
| 81003 | Sniper Rifle Drop | useful | B | spawn, fallback list [sniper, rocket, shotgun, needler] |
| 81004 | Shotgun Drop | useful | B | [shotgun, needler, plasma rifle] |
| 81005 | Magnum Drop | useful | B | pistol (all maps) + pistol ammo |
| 81006 | Rocket Launcher Drop | useful | B | [rocket, fuel rod, plasma rifle] |
| 81007 | Over Shield | useful | B | eqip, fallback medkit |
| 81008 | Active Camo | useful | B | eqip, fallback shields |
| 81009 | Grenade Pack | filler | B | frag + plasma eqip |
| 81010 | Ammo Drop | filler | B | ammo eqip matching the held weapon (H: weapon tag via unit +0x2D5 slot) or AR/pistol ammo |
| 81011 | Invulnerable (20 s) | useful | A | `cheat_deathless_player` timed |
| 81012 | Infinite Ammo (30 s) | useful | A | `cheat_infinite_ammo` timed |
| 81013 | Moon Gravity (30 s) | filler | A | `physics_set_gravity 0.4` timed |
| 81101 | Trap: Shields Down | trap | A | `damage_object` 10-point `weaponsssault rifleullet` hit (restarts the recharge delay), then `object_set_shield 0` (playtest 2026-11-25; ADR-005) |
| 81102 | Trap: Plasma Pistol | trap | B | clear weapons, give plasma pistol |
| 81103 | Trap: Live Grenade | trap | B | plasma grenade proj at feet (fallback `damage_object` explosion, phase A) |
| 81104 | Trap: Heavy Gravity (20 s) | trap | A | `physics_set_gravity 2.0` timed |
| 81105 | Trap: Slow Motion (15 s) | trap | A (R) | `game_speed 0.5` |
| 81106 | Trap: Disarmed | trap | B | clear weapons, give pistol with 1 clip (or frag only) |
| 81107 | Trap: Skull (60 s) | trap | A/B | forced Blind or Famine via skull_hook (needs timed API) |
Plain filler `"filler"` (id 1) stays as the "nothing happens" item so a seed can still be mostly empty.

### 4.3 Effect definitions
Each effect is data, not code: `{id, name, class, tags: [[candidates...]], kind, params}` in a generated CE table (`data/h1/effects.json`) built by a script that checks every candidate tag against `maps` (so the table always matches the installed build, like the kill catalog); a golden test pins it. Fallback lists per slot are tried in order against the running map's tag table.

### 4.4 Apworld
- `items.py`: add a `CE_EFFECT_ITEMS` ordered table (name, id, classification, game) and put them in `item_name_to_id`; `ItemClassification.useful` for good, `.trap` for traps, `.filler` for fillers. They replace plain `"filler"` in `create_filler`, they are **not** progression and never gate a mission.
- `create_filler` rolls with `world.random`: trap with probability `trap_percentage`; else a good/filler effect from the enabled list, weighted. `get_filler_item_name` returns a random effect name (the base class uses it for `create_filler`).
- Options (`mcc_options.py`): `effect_items` Toggle (default on, off = old behaviour), `trap_percentage` Range 0-100 (default 25), `effect_traps` OptionSet of enabled trap names (default all that are verified in play), `effect_good` OptionSet, `effect_cooldown_seconds` Range 5-120 (default 20), plus a per-game filter via `ce_enabled`. They must be added to `fill_slot_data` (`effect_items`, `trap_percentage`... the launcher mostly needs `effect_items` and `effect_cooldown`).
- Tests: item names/ids unique, ids in the block, trap fraction within tolerance over seeds, `effect_items=0` produces the old pool, datapackage test (the one that already exists) covers the new names.

### 4.5 Pipe messages
Launcher -> DLL: `EFFECT: <seq> <item_id>` (seq = AP item index; the DLL treats an equal or lower seq it already acked as a duplicate and acks it again without applying). Optional `EFFECT_CFG: cooldown=20 traps=1`.
DLL -> launcher: `EFFECT_ACK: <seq> ok|skipped|deferred` (deferred is informational, not ack). `ITEM_RECIVED` keeps its meaning for non-effect items; the launcher filters effect ids out of `ReplayBufferedItems`. Parser in `pipe_protocol.{h,cpp}` with unit tests, as the rules in mcc-ap-expert require.

### 4.6 Placeholder table for the other games (TBD, not filled by me)
| Game | DLL status | Mechanism hint (V from docs/research/h2-base-hooks.md 3.3) | Good items | Traps |
|---|---|---|---|---|
| Halo 2 | observe-only | halo2.dll pump 0x3a3c0 handles `"HS: "` -> `0x6e17c0`; slot 9 = outer vtable 0x54710 -> inner 0x3ae20 (R: whether MCC ever calls it) | TBD | TBD |
| Halo 3 | no DLL | unknown; H3 uses a different tag/script system (`data/halo3` exists) | TBD | TBD |
| ODST | no DLL | unknown | TBD | TBD |
| Reach | no DLL | unknown | TBD | TBD |
| Halo 4 | no DLL | unknown | TBD | TBD |
Questions per game (same for each): (1) which 3-5 "good" effects do you want (weapon/vehicle spawns? health? ammo? timers like camo or infinite ammo)? (2) which 3-5 traps (loadout swap, shields/health, a live grenade, gravity/speed, skulls, enemy spawn)? (3) is a trap that can kill you from full health acceptable or must traps stay non-lethal? (4) should an effect item that cannot be applied in the current mission (missing weapon/powerup) be skipped, queued for a mission that has it, or replaced by a fallback? (5) share effect items across games or per-game item lists (one `effect_items` toggle per game)? (6) what happens on death/revert: lost, or re-applied (persistent good effects)? (7) are vehicle spawns wanted (Warthog `cheat_spawn_warthog` exists in CE)? (8) cap on how many effects per minute?
Halo 2 extra: is the HS path allowed to be probed in the observe-only build (log what `vtable[9]` receives before ever posting)? Halo 3/ODST/Reach/4: needs an RE pass first (separate research task), because no hook exists yet.

### 4.7 Recommended first CE set
Phase A (no new hook, string channel only, items 81001, 81002, 81011-81013, 81101, 81104, 81105 + the `damage_object` explosion as the grenade trap fallback): **7 effects, all HS, all V that the function exists and is real**, R on feel. Phase B (one frame hook + natives): 81003-81010, 81102, 81103, 81106: the user's headline examples (sniper drop, shotgun, over shield, magnum, plasma-pistol trap, live grenade trap). Ship A first because it needs only the vtable path that already works in playtests; B is the part with real engine risk.

## 5. Minimal implementation plan (not implemented)
Files:
- `mcc-ap/HaloAP_DLL/hooks/shell_level_load.{h,cpp}`: export `bool PostHaloScript(const char*)` that calls `g_original(engineObj, "HS: ...")` (not the detour), returns false if no engine object. Fix the "level load" comment and stop logging our own posts.
- NEW `hooks/effects.{h,cpp}`: queue, availability gate (3.1), effect table (generated header from `data/h1/effects.json`), timers for timed effects (revert commands), phase B natives behind `kFramePattern`.
- NEW (phase B) `hooks/frame_tick.{h,cpp}`: MinHook on `0x96480` (unique signature from `tools/shared/ghidra_sig.ps1`), runs the effects queue before calling the original. Or hook the pump `0x94590`. Add to `data/hardcoded_offsets.json` only if an RVA remains; prefer patterns. New globals (`DAT_181c40480` players, `DAT_182ea0208` cinematic, `DAT_181c34fb0` tag table) must be derived RIP-relative from a pattern, as `ce_symbols.json` does.
- `pipe_client.cpp`: handle `EFFECT:`; send `EFFECT_ACK:`.
- Launcher: `pipe_protocol.{h,cpp}` (parse EFFECT_ACK), `pending_checks`-like `effect_queue.{h,cpp}` with the cursor file, `ap_bridge.cpp` (filter effect ids from replay, send `EFFECT:`), tests in `mcc-ap/tests/`.
- Apworld: `items.py`, `mcc_options.py`, `__init__.py` (slot_data), tests under `apworld/halo_mcc/test/`.
- `tools/h1/build_effects.py` (candidate tag lists vs maps -> `data/h1/effects.json`, plus the per-map availability table), `tools/h1/gen_launcher_effects.py`, a golden test; extend `ce_symbols.py` for the new signatures (gate `ce-symbols`/`hook-patterns` stay the guard).
Tests: native test for the queue/gate logic (cooldown, deferral, dedupe by seq), launcher test for cursor persistence and replay filtering, apworld tests for ids/classification/trap percentage, `check_mod_patterns` for new patterns.
Gate: `powershell -File tools/run-gates.ps1` all PASS, then a playtest checklist (below). ADR needed: "ADR-005 effect items" (IDs, cursor, trap rules, revert policy).
Playtest checklist (R items): vtable[9] `HS: (print "x")` appears in the console log; `object_set_shield` zero visibly; `unit_set_current_vitality 9999 9999` heals; timed cheat flags on/off; `physics_set_gravity`; spawn sniper in a30; plasma pistol swap in a10; plasma grenade at feet detonates in 2 s; frag needs a bounce; effects after a revert; reconnect does not replay.

## 6. What I tried to disprove
- "HS: might be stubbed in MCC release": the evaluator 0xb21470 and its compile/run chain are real code; the stub group is 0xaccf44 (32 entries) and none of ours are in it. V.
- "cheat_all_weapons would give a sniper": its list is empty, so it spawns every `weap` tag in the map (V 0xb21794). Use native tag-specific spawn.
- "The cheat flags may be dead code": all six have read references in damage/fire/physics code. V.
- "Console scratch could clobber script strings": checked all 10 maps, 1025 zero bytes slack. V.
- "Items are applied once": false, the launcher replays everything on every DLL connect; 3.5.
- "Frag grenade at feet will explode": tag says the timer starts after the first bounce; at rest it may sit forever. Use plasma, or give the frag a velocity. R.
- Not verified at all: the weapon replace modes of `0xb08f3c`, projectile spawn via `object_new`, which thread the frame function runs on (H: the game thread), revert behaviour.

## 7. Artifacts
Scratch (not in repo): `C:\Users\jwmew\AppData\Local\Temp\claude\1d01ebd84adc61dd\f4a7c1ba-bc10-4186-b16d-315f68b0a8da\scratchpad\items` (table.json = the 449-entry HS function table with eval RVAs, maps.json = per-map tags, decompile dumps impl*.txt).

### 2.5 Small damage for Shields Down (2026-11-25)
V (maps): `jpt!` tags common to all 10 maps: 31. Nonzero damage minimum is 10 (`weaponsssault rifleullet`: 10..10, radius 0, aoe 0, no stun/side effect/acceleration, flags 0). Others are zero-damage, bigger, area (grenades, melee radius 0.5) or stunning (plasma). V (code): `damage_object` 0xb19a1c -> 0xc58310 -> 0xb9ea28 rolls the tag's damage range (+0x1d4/+0x1d8, scale 1) on the object; no owner. H: shield absorbs first, body after (standard CE; not read in 0xb9ea28). Player cyborg collision model: shield 75, body 75, stun time 6.0 s, recharge time 4.0 s (V tag values; H which one gates the delay). R: whether `object_set_shield` after the hit keeps the delay.
