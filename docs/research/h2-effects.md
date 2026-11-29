# Halo 2 effect items, phase A - static research (step 8.H2.E0)

Binary: `halo2/halo2.dll` (build in `data/build_fingerprint.json`, image base 0x180000000, all addresses are RVAs). Ghidra project `re-projects/halo2`, read-only queries.
Nothing was run in the game; no source in `mcc-ap/` was changed; maps and DLLs were opened `rb` only. Scope (user 2026-11-28): phase A only = 81001 Medkit, 81011 Invulnerable (20 s),
81012 Infinite Ammo (30 s), 81013 Moon Gravity (30 s), 81101 Shields Down. Effect items are shared across games (same ids), held while the running game cannot apply them; H2 co-op = host only; CE must not change.

Tags: **V** verified (cited offset, decompile, bytes, tool output), **H** hypothesis from code shape or names, **R** needs the running game.
Source key: **QD** `tools/shared/ghidra_query.ps1 -Name halo2 -Program halo2.dll -ScriptArgs <rva>` (decompile), **QX** same with `-Script XrefsTo.java`, **QS** `ghidra_sig.ps1` + `sigscan.py`,
**QP** read-only Python over the DLL bytes (recipe in section 9), **QM** read-only `tools/h2/maplib.py` + `build_missions.Scenario` script-node scan of the 15 campaign maps,
**QL** `playtest/coop-h2-2026-11-27/*.jsonl`, **DOC** `docs/research/h2-base-hooks.md` (QA list at its top wins).

## 0. Answer in one screen
1. **Post path: yes, and simpler than CE.** `shell_string_cmd` 0x3ae20 `(this, const char*)` never reads `this` (V, QD 0x3ae20): it pops a node from a static free list, `_strdup`s the string, pushes it on a static work list.
   No engine object is needed; resolve 0x3ae20 by signature (unique, V QS) and call it with `this = nullptr`. Lock-free, safe from our worker thread (V). The pump 0x3a3c0 consumes it on the frame path 0x67a220 -> 0x3cab0 (V), the game thread (H, R).
   The free list has only 32 nodes (V), shared with MCC's own shell messages: a post into an empty list is silently lost (V; cannot be detected from the caller).
2. **Commands: 3 of the 5 items map 1:1** (81001, 81013, and 81101 in its CE phase-A form). **81011 does not** (`cheat_deathless_player` exists as a name but has no engine storage in H2: V) - substitute found: `object_cannot_take_damage` / `object_can_take_damage`.
   **81012 has no HaloScript path in H2** (`cheat_infinite_ammo` unbound, no ammo function: V) - stays CE-only until a native exists (phase B). CE gate layout is wrong for H2 (count at +0x38, types at +0x3A, not +0x30/+0x32).
3. **Queue gating:** every signal exists in `h2_observe` (game_start, level_complete, shell 0xD, unload); the queue logic is pure but bound to the CE table, the CE post function and the CE in-mission setters.
4. **Co-op host detection:** the two coop logs cannot decide it (every simulation event is byte-identical on both machines: V QL). Statically: `*(u8*)(*0xe80a78 + 0xC)` = game-simulation type, host = 3 (sync server), guest = 2 (sync client) (V code, H enum names, R value). One extra log field decides it (section 5).
   **Blocker-grade risk (R):** the guest runs the same deterministic simulation, so a host-only state change may desync the guest.
5. **Checkpoints:** gravity is checkpointed state in H2 as in CE (V allocation in the saved game-state block, H restore); the cheat flags and `game_speed` do not exist as engine state in H2 (V), object flags and vitality are checkpointed (H).

## 1. Post path

| Fact | Evidence |
|---|---|
| Outer slot 9 = 0x54710 `rcx=[rcx+0x28]; jmp [[rcx]+0x48]` -> inner 0x3ae20. Slot 3 = 0x54630 -> 0x3a2d0. | V DOC 3.2 |
| 0x3ae20: `ListEntry = InterlockedPopEntrySList(&0x1ab0400); [node+0x10]=0xFFFFFFFF; [node+0x14]=1; [node+0x18]=_strdup(param_2); InterlockedPushEntrySList(&0x1ab03f0, node)`. `param_1` unused. If the pop returns null it returns silently. | V QD 0x3ae20 |
| Free list `0x1ab0400` is filled with exactly 0x20 = 32 static nodes by 0x3a110 (called from outer slot 1 0x54550 and 0x3abc0). | V QD 0x3a110, QX 0x3a110 |
| Pump 0x3a3c0: flushes holding list 0x1ab03e0, else work list 0x1ab03f0; reverses (oldest first); processes ONE message per call and re-pushes the rest on 0x1ab03e0 (FIFO preserved); `default:` + string flag: `strncmp "MPBOT: "`, else `strncmp "HS: "` -> `0x6e17c0(str+4, 1)`; then `free(str)` and returns the node to 0x1ab0400. | V QD 0x3a3c0 |
| `0x6e17c0` is the dev-console evaluator: copies <= 0x400 chars, cuts at `;`, wraps `(%s)` or `(set %s)` when the first token is a global name (table at 0xe06560, count 1086), compiles, starts a script thread via 0x6fa300. No network call in it. | V QD 0x6e17c0 |
| Pump callers: 0x3cab0 @0x3cb58 (+ data refs). 0x3cab0 is called from 0x67a220 @0x67a3fd, the per-frame main loop (it also calls 0x34ed0 and 0x6bf940). | V QX 0x3a3c0, 0x3cab0, 0x67a220, 0x34ed0 |
| Thread: the frame path is the game thread ("h2a2_main", H); in QL the hs-evaluated `skull`/`complete` events and `game_start` share one tid (host 35780, guest 10108) while `shell` events come from MCC's UI thread (host 13880, guest 46992), so posts from the UI side are consumed on the game thread. | H, QL; R: log `GetCurrentThreadId()` at the first post and in a probe command's result |
| What `h2_observe` captures today: header ptr 0x15e4b50, game globals G (0xe80a78), actor array, time globals, kill/load/reset/claim return addresses, skull array. **No engine object and no 0x3ae20.** `shell_string_cmd` is in DOC 7 as "log only" but is not a pattern in `h2_observe.cpp`. | V `h2_observe.cpp:116-130` (P_* list, anchors) |
| Not needed: the CE `CreateGameEngine` scan (0x54771 -> global 0x1e8cfa0 = the wrapper object). The wrapper's inner object lives in a lazily created global; bypassing it is strictly less state to go stale. | V DOC 3.1/3.2 |

**Verdict:** add `shell_string_cmd` as an anchor-only pattern (like `unit_die`, not hooked) and publish an atomic function pointer; `PostHaloScript` for H2 = `snprintf("HS: %s")` into a 0x400+8 buffer, then `fn(nullptr, buf)`.
No MinHook is needed, so the "call the original, never the detour" caveat of CE does not apply (if 0x3ae20 is ever hooked, call the trampoline). Clear the pointer when halo2.dll changes (ClearAnchors), and post only under the same mutex discipline as CE (M3).

Update-proof signature (V, unique, the hit equals 0x3ae20; QS):
```
shell_string_cmd|0x3ae20|48 89 5C 24 08 57 48 83 EC 20 48 8D 0D ? ? ? ? 48 8B FA FF 15 ? ? ? ? 48 8B D8 48 85 C0 74 ? 48 8B CF C7 40 08 FF FF FF FF C6 40 0C 01 FF 15 ? ? ? ? 48 8B D3 48 8D 0D ? ? ? ?
```
(the full 64-token form is in DOC 7). Only this one is needed for posting. Two optional extras for the host check (section 5), both unique (V QS):
```
is_not_client|0x6a6420|48 8B 05 ? ? ? ? B2 01 0F B6 48 0C 80 E9 02 0F B6 C2 F6 C1 FD B9 00 00 00 00 0F 44 C1 C3
session_is_ready_head|0x863e40|80 3D ? ? ? ? 00 74 ? 48 8B 0D ? ? ? ? 83 B9 A8 90 00 00 00 0F 85 ? ? ? ? 32 C0 C3
```
`check_hooks` SPECS and `data/halo2/*_symbols.json` need the new pattern (`--write` after a verified MCC build).

## 2. Commands

### 2.1 Script table layout: CE gate offsets are wrong for H2 (V QP, all 899 entries)
Function pointer table 0xe048e8 (899 qwords) -> entries in .rdata. Entry: `+0x00 u16 return type`, `+0x08 name*`, `+0x10 u64 0`, `+0x18 parser`, `+0x20 evaluate`, `+0x38 u16 arg count`, `+0x3A u16[count] arg types`.
| Check | Result |
|---|---|
| count at +0x38 / types at +0x3A | 899/899 entries have count <= 8 (histogram 0:207, 1:358, 2:200, 3:64, 4:46, 5:14, 6:5, 7:3, 8:2); parser and evaluate are code in 899/899 |
| CE rule (`p1,p2` = the two qwords after `name*`, count +0x30, types +0x32) | fails for 899/899 (the extra zero qword at +0x10 shifts everything by 8). Count 3-arg `unit_set_current_vitality` reads `03 00 33 00 06 00 06 00` at +0x38, not +0x30 |
| Duplicate names | 19 names have 2-3 entries (overloads: `ai_place`, `cs_go_to`, `unit_exit_vehicle` ...); 878 distinct names. None are used by phase A |
| Special forms | `set`, `begin`, `if`, `cond` are NOT table entries in H2 (compiler special forms); `sleep`, `sleep_until`, `wake` are. The H2 gate must special-case `set` |
| H2 type ids used (V by the signatures above): void 4, boolean 5, real 6, short 7, ai 0x13 (`ai_kill`), object_list 0x1F (`players` returns it), object 0x32, unit 0x33 (the `unit` cast entry returns 0x33). CE: object 0x25, unit 0x26 |

### 2.2 External globals are a second table, and the cheat flags are unbound (V QP, QD 0x6f98b0 / 0x6f9120)
Pointer array 0xe06560 (1086 entries; `DAT_180b342f0` = 1086, V QD 0x6e17c0) -> `{name*, u32 type, storage ptr at +0x10}` (stride 0x18). **Only 86 of 1086 have a storage pointer**
(skulls `debug_ice_cream_flavor_status_*`, `ai_*`, render/light debug). All of `cheat_deathless_player`, `cheat_infinite_ammo`, `cheat_jetpack`, `cheat_medusa`, `cheat_omnipotent`, `cheat_bottomless_clip`, `cheat_valhalla`, `cheat_super_jump`, `cheat_controller`,
`cheat_chevy`, `cheat_bump_possession`, `cheat_reflexive_damage_effects` and `game_speed` have storage ptr = 0.
`0x6f98b0` (script global -> engine variable) writes `**(ptr+0x10) = value` only if the pointer is non-null, `0x6f9120` (engine -> script) reads it only if non-null (V QD, called by the global get/set evaluators 0x6f8690 and 0x6f9b20).
**So `(set cheat_deathless_player true)` stores into the script-side array only; nothing in the engine can read it (V code; H that no engine code reads the script array by name; R: confirm no effect in game).**
CE's equivalent flags were bound (research item-effects 2.2). This is the finding that breaks the CE command text for 81011 and 81012.

### 2.3 Per-command table (CE text -> H2)
`stub` = evaluator 0x6f9e90 (`mov ecx,edx; xor edx,edx; jmp 0x6f9f50`: store a void/0 result, do nothing). 285 of the 878 names share it (all `cheat_all_*`, `cheat_active_camouflage*`, `hud_show_*`, `game_coop_players`, `game_multiplayer`, `game_difficulty` ...). None of the commands below is a stub (V QP).

| CE command (item) | H2 entry (idx, eval) | Arity / types | Verdict |
|---|---|---|---|
| `unit_set_current_vitality` (81001) | 212, 0x785860 | 3: unit 0x33, real, real | **1:1.** Impl 0x93fde0: converts absolute to fractions `min(value/max,1)` for health (+0xE4 max, +0xEC cur) and shield (+0xE8 max, +0xF0 cur); skips the object when `(*(u8*)(obj+0x10A) >> 2) & 1` (dead, H). 9999 9999 = full health and shield, no overshield (V QD 0x93fde0) |
| `unit` cast, `list_get`, `players` (81001, 81101) | 5 (0x6f8550, parser 0x782bf0), 18 (0x78bf60), 9 (0x78bd70) | cast ret 0x33; `list_get` (0x1F, 7) ret 0x32; `players` () ret 0x1F | **1:1** |
| `set cheat_deathless_player` / undo (81011) | global, type 5, storage 0 | - | **no effect in H2** (2.2) |
| `object_cannot_take_damage` / `object_can_take_damage` (81011 substitute) | 71 (0x7841e0) / 72 (0x784210) | 1: object_list 0x1F | **H2 equivalent.** Impl 0x90eaa0: for each listed object `+0x10A |= 0x80`, and for each child with `(+4 >> 0x1A)&1` the same; the undo clears it (V QD 0x7841e0, 0x90eaa0). That the flag blocks all damage is H; scenarios use both functions (QM: 121 / 45 call nodes over the 15 maps, e.g. cutscene protection), which is the strongest evidence of intent. Alternative: `unit_impervious` (230, 0x785c40, args (0x1F, bool)): sets unit `+0x138 |= 0x80000` (V QD 0x93fab0); meaning H |
| `set cheat_infinite_ammo` / undo (81012) | global, type 5, storage 0 | - | **no effect; no H2 substitute.** No HS function touches ammo (name scan: only `hud_show_ammo`, a stub; `unit_add_equipment` 0x785cc0 is a loadout reset, not infinite ammo). MCC game-variant traits (`halo_game_settings_traits_weapons_infinite_ammo*` strings exist) are a native job -> phase B |
| `physics_set_gravity` (81013) | 109, 0x784a50 | 1: real | **1:1.** `*DAT_181652740 = arg * 4.17126` (constant at 0xb1bbe4); `1.0` is the normal value (V QD 0x761430, QP) |
| `physics_constants_reset` (81013 undo) | 108, 0x784a30 | 0 | **1:1.** Re-initialises the 0x1C-byte block: gravity from 0xb1bbe4 or from a host (MCC) callback via `0x6a8360` vtable +0x130 (H), then 1.0 / 0x3a902de0 / the constants at 0xdfcb08 (V QD 0x7613a0) |
| `object_set_shield` (81101 CE phase-A form) | 88, 0x784560 | 2: object 0x32, real | **1:1 for 0.** Impl 0x7b7ad0: `+0xF0 = clamp01(frac) * (+0xE8 max)`. Zero is exact (V QD 0x7b7ad0). Same CE M2 caveat: `1` would write max shield into a 0..1 fraction field (0x93fde0 stores fractions in the same field), so never use non-zero values |
| `object_set_shield_stun` (81101 stun, optional) | 89, 0x7845a0 | 2: object, real | exists; seconds (converted by 0x706710, H); the CE native uses 150 ticks (5 s). Stun has no CE phase-A text, so this is an addition. R |
| `game_speed` (81105, not in phase A) | global, storage 0 | - | would not work in H2 (no engine variable); for the record |

**Count: 3 of 5 phase A items map 1:1 (81001, 81013, 81101); 81011 maps to a different command pair (found); 81012 has none.** Of the 9 distinct HS names the CE phase A texts use, 7 functions are 1:1 and 2 are the dead cheat globals.

### 2.4 Scenario interplay (V QM, 15 campaign maps)
- Scenario scripts call `object_cannot_take_damage` 121x and `object_can_take_damage` 45x in all 15 maps, `unit_impervious` 15x (04b, 06b, 08b). Our timed undo `(object_can_take_damage ...)` or the CE-style "cleanup undo once in the next mission" can clear a protection the scenario set on purpose (H). Rule for E2: an H2 undo runs only for an effect applied in THIS mission instance; mission change drops the timer without posting an undo (object datums are new per mission, H).
- `physics_set_gravity` is called by scenarios in `01b_spacestation` (0.75 / 1.0 in `dck_mission`, `lvr_mission`, `elv_mission`) and `04b_floodlab` (-4.0 / 1.0 in `dogfight_secondtime_start`, `bottling_secondtime_start`). `physics_constants_reset` would override the scenario's value. Rule: hold gravity effects (do not apply) in those two maps, or accept (R). Table candidate `kGravityConflictMaps`.

### 2.5 Plan (not built): H2 `effect-commands` gate
- Promote the CE tool: lift `Image` (PE helpers), `parse_sexpr`, `type_check`, `tokens`, `DENY` into `tools/shared/effect_commands.py` (REGISTRY promotion rule) parameterised by a `Profile`:
  `entry layout` (CE: count +0x30, types +0x32, code pointers at name*+8/+16; H2: count +0x38, types +0x3A, parser +0x18, evaluate +0x20), `type ids` (CE 0x25/0x26; H2 0x32/0x33, plus the implicit object->object_list conversion H2 needs for `(object_cannot_take_damage (list_get (players) 0))`, R), `special forms` (CE `unit`, `set`; H2 `unit`, `set`, `begin`),
  `global table` (CE: entries share the function table; H2: pointer array 0xe06560 with `{name*, type, storage}`) and the deny list.
- New H2-only rule that would have caught 2.2: `(set <global> v)` requires the global to have a non-null storage pointer; also reject any call head whose evaluate is the stub 0x6f9e90.
- Thin wrappers `tools/h1/check_effect_commands.py` (unchanged CLI and output; `data/h1/effect_commands.json` must stay byte-identical, `tests/test_effect_ids_agree.py` keeps importing it from `tools/h1`) and `tools/h2/check_effect_commands.py`; baseline `data/h2/effect_commands.json`; new row in `tools/run-gates.ps1` (`h2-effect-commands`); table rows read from the same `effect_table.h` with a per-game column (section 8).
- Tests: the existing bad-name tests re-run against the H2 profile; a golden for the 899-entry layout (count histogram above); the `cheat_*` null-storage case as a must-fail fixture.

## 3. Queue gating (what E2 can reuse)

| Signal `effect_queue.h` needs (CE source) | H2 source | Evidence |
|---|---|---|
| In-mission SET + mission-load time (`mission_load.cpp:129`) | `DetourGameStart` (post-hook of `game_start` 0x6a6170) when `mode == 1` (G+8) and `code` is one of the 15 maps; `kind` load / reset / other all count. The settle clock restarts here (`OnMissionLoad`). `load_result` (0x37080) is the same moment | V `h2_observe.cpp` DetourGameStart; QL: `game_start kind=load mode=1 map=105 code=01b_spacestation`, `mode=3 code=mainmenu` first |
| In-mission CLEAR: mission complete (`mission_complete.cpp:69`) | `DetourComplete` (`level_complete_notify` 0x356e0). Can fire twice per mission (01b, 03b in QL: a second `complete` ~75 ms later) - idempotent | V QL |
| CLEAR: quit / teardown (`shell_command.cpp:76`, msg 0xD) | `DetourShell` msg 0xD (and 2: same exit flag, DOC 3.3). QL ends with `shell msg=13` right before `unload` | V QL, DOC |
| CLEAR: `game_start` with `mode != 1` (main menu mode 3, MP mode 2) | `DetourGameStart` | V QL (`mode=3`) |
| CLEAR: module unload (`dllmain.cpp:448`) | `ModuleObserver` emits `ev=unload`; hook ClearAnchors / ForgetModule to clear the flag | V QL (`unload` x2) |
| Engine ready (`CanPostHaloScript`) | `shell_string_cmd` anchor resolved AND the observer installed for the current module | new |
| Revert / restart (CE: "lost on revert, not detectable") | shell msg 3 = revert, 4 = restart (DOC QA M3), always sent one by one; `game_start kind=reset` for restart | V DOC; R: none occurred in QL |
| Alive / cutscene | not available in phase A (as CE). Possible cheap extra: `tick` (game time, already on every H2 line) must advance between two ticks of the worker; R whether it freezes in pause and cutscenes | H |

Pause: MCC sends msg 0 / 1 around menus (QL: many pairs from the UI thread). Whether a posted line runs while paused is R (the pump still runs per frame, H; the HS thread runs inside the sim tick, H).

**Is the queue logic game-agnostic?** The class is: pure, fake-clock tested, no game memory. It is bound to CE in four places that E2 must open up:
1. `#include "effect_table.h"` and `FindEffect()` / `GroupUndo()` (one CE command per row);
2. `kStateGroups = {gravity, speed}` and the cleanup set `m_cleanup` holds raw command strings with no game tag (a CE undo would be posted into an H2 mission and vice versa);
3. `effects.cpp`: `CanPostHaloScript`, `PostHaloScript`, the CE native gateway (`StartNative`), and `g_inMission` driven only by CE hooks;
4. `Add()` answers `UnknownId` -> the DLL sends `EFFECT_SKIPPED` and the launcher drops the item. Under "shared, held" an id that the running game cannot apply must stay queued with no ack; only a truly unknown id is skipped.
Also: the 64-item cap counts held items, so held non-applicable items can block applicable ones from entering; `Tick` already skips to the first item that may go (like the trap settle rule), so it needs only "skip items with no command for the active game" plus a cap that counts per game or a larger cap.

## 4. Support matrix of the phase A set (E1 input)

| id | CE | H2 apply / undo | H2 status |
|---|---|---|---|
| 81001 Medkit | `(unit_set_current_vitality (unit (list_get (players) 0)) 9999 9999)` | same text | supported (R: which player is index 0 on the host) |
| 81011 Invulnerable 20 s | `(set cheat_deathless_player true/false)` | `(object_cannot_take_damage X)` / `(object_can_take_damage X)`, X = `(list_get (players) 0)` (host only) or `(players)` | supported with the substitute (H semantics, R); scenario clash 2.4 |
| 81012 Infinite Ammo 30 s | `(set cheat_infinite_ammo ...)` | none | **CE-only** until a native exists; in an H2-only seed it must not be generated |
| 81013 Moon Gravity 30 s | `(physics_set_gravity 0.4)` / `(physics_constants_reset)` | same text | supported; hold in 01b_spacestation and 04b_floodlab (2.4); checkpoint rule section 6 |
| 81101 Shields Down (trap) | native `shields_down` (empty shield + 5 s stun) | `(object_set_shield X 0)` then optional `(object_set_shield_stun X 5)`; two posts (FIFO, V) or one `(begin ...)` (R: the console compiles `begin`) | supported; stun is an addition (R) |
Items 81003..81010 (native drops, overshield, camo, grenades, ammo) are CE-only (phase B); an H2-only seed must not generate them, and in a CE+H2 seed they wait while H2 runs.

## 5. Co-op host detection

**What the logs show (V QL).** `coopA_host` and `coopB_guest` each have 1542 `h2` lines (two different MCC processes, different module bases and tids). After removing `n=` and `tid=`, all 1514 simulation lines
(`died` 1468, `title` 25, `game_start` 6, `load_result` 6, `complete` 6, `skull` 3) are byte-identical on both machines: same actor handles, ticks, squads, characters, and the same two player handles (`plr=-328204288`, `-328138751`) in the skull events.
Both ran the game scripts (`complete ret=7899bd` = the script evaluator path on both, not the 0x87e0a0 event path). So **the guest runs the full deterministic simulation (a synchronous / lockstep game, H)**, and the existing lines carry nothing that differs by role. The only differences are local UI events (`shell` pause/resume counts and ticks).
Strings in halo2.dll support lockstep with a checker: `synchronous-update`, `synchronous-actions`, `out-of-sync`, `out-of-sync-determinism-failure`, `determinism-verification-exists` (V QP); the `determinism_debug_manager_*` script functions are stubs (V).

**Static discriminators.**
| Candidate | Evidence | Verdict |
|---|---|---|
| `G+0xC` byte (G = `*0xe80a78`, the game-globals pointer h2_observe already resolves) = game simulation type | `0x6a6440` returns `(G[0xC]-2) < 2` (value 2 or 3); `0x6a6420` returns `G[0xC]` not in {2,4}; `0x6a62e0` `G[0xC] != 4`; `0x6a6310` `G[8]==1`, `0x6a6320` (`game_is_cooperative`) `G[8]==1 && G[0x2C8]` (V QD) | Host = 3 (sync server) or 5 (distributed server), guest = 2 or 4, local = 0 / 1. The enum names are H (matches Halo 2's `game_simulation` ordering: none, local, synchronous_client, synchronous_server, distributed_client, distributed_server); the engine's own "am I authoritative" test is exactly `0x6a6420` (V) |
| Event broadcast | `0x87e260(type)` (sender of the replicated "game-global-event", incl. type 3 revert / 4 restart from the pump): builds and sends a packet when `(!(G[0x2C2]!=0) && !0x6a6440()) \|\| 0x6a6420()`, else only sets local flags `0x1818a8dec \|= 1/2/4` (V QD 0x87e260). Receiver 0x87e0a0 (typed packet reader, `game_won` = type 2) | consistent: clients receive, host/local send |
| Session leader | `0x863e40`: `*0xe14ff0 != 0 && session[0x90A8] != 0 && 0x37e60(session) && session[0x8EC8] == session[0x8C]` where session = `*0x180e15048` (V QD 0x863e40, 0x37e60, 0x863870). The restart branch of the pump runs `0x862710(1)` only when this is true (V QD 0x3a3c0), so it reads as "local machine is the session leader" (H) | second source, needs one more signature |
| `game_won` event path | host and guest both ran the script path | does not discriminate |

**Verdict:** statically determinable to the extent of `G+0xC`, but the enum meaning is H and no log has the byte. **The runtime line that decides it:** add `sim=%d coop=%d` (`G[0xC]`, `G[0x2C8]`) to the existing `game_start` and `complete` lines
(observe-only; `ReadGlobals` already reads G; the lines already go to telemetry) and, optionally, `lead=%d` from `0x863e40`'s session test. Expected: host `sim=3` (or 5), guest `sim=2` (or 4), `coop=1` on both, `lead=1` on the host only.
E2 rule: apply only when `mode == 1` and `sim` is not 2 or 4 (the engine's own `0x6a6420`); in the guest the effects stay queued and unacked.

**Desync risk (R, the main one).** In a lockstep sim a script run on one machine only changes that machine's state: health, shields, damage flags and gravity are all simulation inputs the guest does not receive. Possible outcomes: silent divergence (host protected, guest sim lets the host die), a determinism failure message, or nothing visible
for short effects. Nothing in the HS console path replicates (V QD 0x6e17c0). This must be checked first in the playtest (check 7); if it fails, the fall-back is to hold effects while `sim` is 3/5 and `G[0x2C8]` (co-op) is set, i.e. apply only in single player.

## 6. Checkpoints

| State | H2 | Evidence |
|---|---|---|
| Gravity | **checkpointed.** `physics_set_gravity` writes `*DAT_181652740`; that block is `game_state_malloc("physics constants", 0x1C)` (0x761360 -> 0x6afc70), a bump allocation inside the 0x3FE000-byte game-state block `DAT_1815a3d70` (0x6af7e0). The checkpoint writer 0x6b0260 copies the 0x1930 header and passes the whole block to the host (`vtable+0x28(host, block, 0x3FE000)`) | V allocation and writer (QD 0x761360, 0x6afc70, 0x6af7e0, 0x6b0260); H restore on revert; R in game |
| Cheat flags | not engine state at all (2.2) | V |
| `game_speed` | no engine variable (storage 0), unusable | V |
| Object flags (`+0x10A |= 0x80`, unit `+0x138`), vitality (`+0xEC/+0xF0`) | live in object datum data, H part of the same block (object array `DAT_1818b7398`; allocator not traced) | H, R |
Consequences (same shape as ADR-005 After QA M1): a checkpoint taken while Moon Gravity or Invulnerable runs can come back after a revert with no timer. Proposed E2 rule: after a revert (shell msg 3) or restart (msg 4, `game_start kind=reset`), if an H2 timed effect of group gravity or invulnerable
ran in this mission, post its neutral command once after the settle time (gravity: `physics_constants_reset`; invulnerable: `object_can_take_damage` only for the object we flagged, never a blanket re-assert every 10 s, because scenarios use the flag, 2.4). The CE periodic re-assert is not copied to H2.

## 7. Doubt pass (what I tried to disprove)
1. "H2 reads the cheat globals like CE": disproved by the null storage pointers (2.2). I did check that the table walk is right: `ai_current_actor` / skull flags show live pointers into .data (0x181a79290 and 0x1815f25f0 match the earlier skull research).
2. "The CE gate would just work on halo2.dll": it returns nothing for 899/899 entries (2.1).
3. "0x3ae20 needs the engine object": `param_1` is never read; the only globals touched are the three SList headers (V).
4. "Outer slot 9 is the only entry": it is not even needed; but `0x3ae20` is also reachable only through the vtable, so a later MCC update could inline it (signature gate catches that).
5. "The guest is passive": disproved by QL (identical actor events), which is why the host-only rule is risky.
6. Not examined: the revert/restore function of the game-state block; the object allocator; the exact meaning of `G+0x2C2` (a short; affects the broadcast condition only); the HS type conversion object -> object_list; whether `(list_get (players) 0)` is the host's player in co-op.

## 8. Proposed build split

**E1 apworld** (`mcc-ap/apworld/halo_mcc/`, tests, ADR amendment)
- `effects_enabled`: `effect_items and (ce_enabled or h2_enabled)`. Add a per-item support set (`{"ce"}` / `{"ce","h2"}`) next to `CE_EFFECT_ITEMS`; the filler pool is the items supported by at least one enabled game. A CE-enabled seed keeps the full pool and consumes no extra random draw (ce_golden byte-identical); an H2-only seed gets 81001, 81011, 81013, 81101 (81012 and 81003..81010 excluded).
- Ids and names unchanged (81xxx stays the shared range; launcher range is unchanged). Option text: no longer "only Halo CE"; say which items work in which game and that unsupported ones wait. slot_data `effect_items` unchanged; do not add keys for CE-only seeds (UT passthrough is append-only).
- `tests/test_effect_ids_agree.py` and the apworld tests: add the support set, an H2-only golden, and a CE golden unchanged check. ADR-005 amendment ("shared effects, per-game command column, host-only in co-op").

**E2 DLL** (`mcc-ap/HaloAP_DLL/hooks/`, native tests, gate)
1. `h2_observe.cpp/.h`: new anchor-only pattern `shell_string_cmd` (kPatName/kPatText/enum, ComputeDerived, ClearAnchors, AnchorsMissing, InstallFields), `bool H2CanPost()`, `bool H2PostHaloScript(const char*)` (snprintf `HS: ` into 0x408 bytes, SEH around the call), `ReadSim()` (G+0xC, G+0x2C8). Add `sim=` / `coop=` to the `game_start` and `complete` lines (this alone is the co-op decision log).
2. Effects layer: `enum class Game { CE, H2 }`; `EffectsSetInMission(Game, bool)`; the four H2 call sites of section 3; per-game `Post` / `CanPost` / `IsAuthority` (H2: `sim` not 2 or 4); the queue's `Gate` gets `game`.
3. `effect_table.h`: keep the CE columns untouched, append per-game variant rows (H2 apply, H2 undo, H2 duration, `nullptr` = not supported in H2); one row per id, so tests/gates still agree on ids. `Add()` accepts any known id; `Tick` skips items with no command for the active game; `m_cleanup` entries carry their game; `kGravityConflictMaps` for 01b/04b; H2 undo only for effects applied in the current mission instance (2.4); the revert rule of section 6.
4. Do not ack or skip held items; ack only after a successful post; trap-ack policy as CE.
5. Gate `h2-effect-commands` (2.5), `check_hooks` SPECS + `data/halo2` symbols, native tests: `test_effects.cpp` (game switch, per-game cleanup, hold, cap) and `test_h2_observe.cpp` (`IsAuthority`, `sim` parsing). CE tests and `ce_golden` unchanged.

**E3 launcher** (`mcc-ap/HaloAP_launcher/`)
- Little to change: id range 81000..81999, cursor, in-flight list, `EFFECT:` / `EFFECT_APPLIED:` / `EFFECT_SKIPPED:` stay. Needed: never let an item sit as "skipped" for being game-inapplicable (DLL side), telemetry `effect` events gain a `game` field (`ce` / `h2`) and a `held` count in the periodic summary if cheap; the existing "in-flight re-sent when the DLL first connects in a launcher run" already covers MCC restarts.
- Check: `effect_items` slot_data on in an H2-only seed makes `m_effectsEnabled` true today (the parse is game-independent, V ap_bridge.cpp:498); no launcher gate on `ce_enabled` exists. Add a protocol/version note so an old DLL (CE only) answering `EFFECT_SKIPPED` for H2-seeded ids is visible in the log.
- `tools/h2/summarize_telemetry.py`: fold `sim` and the new effect lines.

## 9. Runtime checks for the user's playtest
Use the E2 build with `sim=` / `coop=` logging; in a probe build (env flag, off by default) the DLL may post the probe lines below on a key press or a timer in an H2 mission (the dev console is not needed).
1. **Single player, post path:** after taking damage, post Medkit. Expect full health and shield, no compile error line, post thread id logged, effect visible within a few frames. (R: V claims of section 1.)
2. **Dead flags:** probe `(set cheat_deathless_player true)` and `(set cheat_infinite_ammo true)`: expect no change (confirms 2.2). Probe the substitute `(object_cannot_take_damage (list_get (players) 0))`: no damage from grenades, melee, plasma, a fall; check kill volumes; then `(object_can_take_damage ...)` restores. Also try the `(players)` form and `unit_impervious`.
3. **Compile forms:** does the console accept `(object_cannot_take_damage (list_get (players) 0))` (object -> object_list) and `(begin (object_set_shield X 0) (object_set_shield_stun X 5))`?
4. **Gravity:** 0.4 for 30 s then reset; in `01b_spacestation` and `04b_floodlab` see whether reset breaks the scenario's own gravity (2.4).
5. **Shields down:** shield 0 exact, recharge delay with and without the stun line.
6. **Checkpoint:** start Moon Gravity and Invulnerable, let a checkpoint save, die; does the effect return after the revert with no timer? Log `shell msg=3/4` and `game_start kind` on revert and restart (none seen in QL).
7. **Co-op (decides the host-only rule):** two machines, both logs: `game_start`/`complete` carry `sim=` (expect 3 or 5 host, 2 or 4 guest, `coop=1`). Host applies Medkit while hurt, then Invulnerable: does the guest's view of the host stay consistent (health bar, damage, death)? any out-of-sync message, rubber-banding or kick? Is `(list_get (players) 0)` the host's player?
8. **Pause and menus:** post while paused / in the pause menu; does the effect apply on resume, and does `tick` stop? Does `game_time` stall in cutscenes (a cheap "playable" gate)?
9. **Mission edges:** the in-mission flag flips at `game_start mode=1`, `complete`, msg 0xD, main-menu `game_start mode=3`, `unload`; an effect queued during the 8 s settle is applied after it, not during the next mission's loading.
10. **Free-list exhaustion:** (probe) post 40 lines in a burst and count how many ran (the pool is 32 nodes, V); expect the extra ones to vanish silently, so the effect layer must never burst.
11. **Shared items:** a CE+H2 seed: hold a CE-only item (e.g. Sniper Rifle Drop) while in H2, then apply it after switching to CE; no `EFFECT_SKIPPED` for it, cursor and in-flight list survive an MCC restart.

## 10. Reproduction recipe (QP)
Scratch scripts (not in the repo) read `halo2.dll` with `open(...,'rb')`: parse the PE section table (RVA <-> file offset), read 899 qwords at RVA 0xe048e8, entry = qword - 0x180000000, then `u16` at entry+0, `u64` at +8/+0x18/+0x20, `u16` at +0x38, `u16[n]` at +0x3A, name = C string at the name pointer.
Globals: 1086 qwords at 0xe06560, each -> `{u64 name*, u32 type, u64 storage}` (storage at +0x10). Script-node scan: `tools/h2/build_missions.Scenario(path).scripts()`, call nodes (`nd[3] == NODE_CALL`) named by `S(nd[5])`, over the 15 campaign maps (read only).
