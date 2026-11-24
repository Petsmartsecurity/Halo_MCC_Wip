# Halo 3 (MCC) kill path - static RE of halo3.dll (step 8.H3.0, part 5)

Binary `halo3/halo3.dll` sha256 `b209d845...efb63`, size 11,127,768, PE timestamp 2025-08-16, image base 0x180000000. All addresses are RVAs. Ghidra 12.2, project `re-projects/halo3`
(`tools/shared/ghidra_analyze.ps1 -Name halo3`, 4 min), queries `-noanalysis -readOnly`. No game process, no write to the install. Names (`actor_died`, ...) are ours; the DLL is stripped.
Confidence: **V** read in decompile/disassembly (cited), **H** inferred from code shape, **R** needs runtime telemetry, **U** not looked at.
Reproduce: `tools/shared/ghidra_query.ps1 -Name halo3 -Program halo3.dll -ScriptArgs <rva>[,<rva>...]` (add `-Script XrefsTo.java` for callers); signatures: `tools/shared/ghidra_sig.ps1` + `tools/shared/sigscan.py`.
Static-only: this doc is the H3 twin of `h2-kill-path.md`; it has NOT had a QA pass or runtime confirmation.

## 1. Summary
- **Hook point: `actor_died` = 0x560bfc (V).** It rolls the dropped-item/grenade logic of the dying actor and ends with `actor_delete(actor, died=1)` (0x55f2f0, arg 1 at 0x560bfc tail). Argument: actor datum handle (ECX).
  Same architecture as H2 `actor_died` 0x624b20.
- **Real deaths reach it through `unit_die` (0x354f70, V):** `unit_die` copies the actor's squad handle into the unit (`unit+0x2b0 = squad`), calls `actor_died(unit+0x168)` and clears `unit+0x168` (decompile lines at 0x3552c8).
  Positive discriminator for a kill (H): `actor_died` runs while a `unit_die` frame for the same unit is on the stack.
- **It is NOT kill-only (V):** `ai_kill`/`ai_kill_silent` also reach `actor_died` directly (section 3, when `skip_detach` is 0). `ai_erase`/`ai_erase_all` and the other erase/despawn paths use **`actor_delete(actor, died=0)`** (0x55f2f0 via 0x560aa8,
  0x55e314, 0x5ad830, 0x56f468, 0x5bc2d8, 0x5c1678) and never reach `actor_died`. So erase = delete with died=0, kill = actor_died; a hook on `actor_delete` with `died==1` is the alternative (both unique, section 5).
- **Runtime state is thread-local (V):** every function loads `ThreadLocalStoragePointer[_tls_index]` and indexes it (`+8` actors, `+0x38` object headers, `+0x50` squads, `+0x78` swarms(H), `+0x30` AI globals, `+0x48` game globals).
  There is no fixed array global as in H2 (0x1a79298). Hooks should take the actor handle from the argument and resolve through the TLS slot taken from the function's own prologue.
- **Layout differs from H2:** actor stride **0xaa0** (H2 0x8a0), squad stride **0xb0** (H2 0x98), object header table stride 0x18.
- **Script table:** same entry shape (V): `[ret type][name*][0][parser 0x1e1bac][evaluate]`. Parser is the same RVA for every entry (0x1e1bac).

## 2. HaloScript table (V; table scanned read-only with a Python PE parser: name string -> pointer -> entry)
| Script fn | Entry (RVA) | Evaluate | Calls | Meaning (V from decompile) |
|---|---|---|---|---|
| `ai_kill` | 0x7e9768 | 0x1e71f0 | 0x577c98(ai_index, 0) | for each actor of the ai_index (iterator 0x57391c/0x5739c8): `0x560b2c(actor, silent=0, skip_detach = actor == current actor [0x8c0f20])` |
| `ai_kill_silent` | 0x7e9638 | 0x1e721c | 0x577c98(ai_index, 1) | silent=1 (flag 0x80 instead of 0x40) |
| `ai_erase` | 0x7e9688 | 0x1e7248 | 0x574530 | per actor: `0x560aa8(actor, 0)` (erase), except the current actor: sets `actor+0xd=1` for later; then walks squads and deletes their object lists |
| `ai_erase_all` | 0x7e96d8 | 0x1e7270 | 0x560aa8 for every actor | iterator over all actors (guarded by `AI globals byte +1` = AI active) |
| `ai_place` (2 overloads) | 0x7e98f8 / 0x7e9948 | 0x1e7050 / 0x1e7080 | 0x577aa4(squad ai_index) | spawn (H) |
| `ai_living_count` | 0x7e88e8 | 0x1e7cc4 | 0x574d48(ai_index,0,0,0) -> i16 | |
| `ai_spawn_count` | 0x7e8668 | 0x1e7f30 | (H) | |
| `ai_allegiance` | 0x7e9288 | 0x1e75ac | (not decompiled) | 2 team args (V by data: arguments are team enum values) |
| `unit_kill` | 0x7ebbb8 | 0x1e4d94 | 0x34d520(unit) | `unit_header+0x110 |= 0x40` + `0x340c58` (mark); no actor change |
| `unit_kill_silent` | 0x7ebc08 | 0x1e4dbc | 0x34d568 | (H: flag 0x80) |
| `object_destroy` | 0x7ee4e8 | 0x1e2d58 | (not decompiled) | |
| `game_won` | 0x7df708 | 0x1f2f7c | **0xf053c** | sets game-globals byte `+0xfb80 = 1`, then state switch on globals byte `+0x10` (1 = campaign end sequence; 2 = 0xf0770) |
| `game_lost` | 0x7df748 | 0x1f2f98 | - | |
| `cinematic_set_title` | 0x7e0658 | 0x1f20d4 | **0x189114(title i16, time)** | stores title index in the first free of 4 per-thread slots `{i16 idx, ...}` (stride 6) |
| `game_difficulty_get` / `_real` | 0x7e25a8 / 0x7e25e8 | 0x1f0fcc / 0x1f1008 | 0xeff14 -> short | returns `max(1, 0xeff14())`-style value (V shape; semantics H) |
| `switch_zone_set` | 0x7e1948 | 0x1f1bb8 | - | |

`ai_kill` call detail: `0x560b2c(actor, silent, skip_detach)`: sets the unit header flag (`+0x110 |= 0x40`, or `0x80` when silent) and marks it for update (0x340c58); if the unit is a vehicle (`actor+7 != 0`) it calls 0x5bc110 instead; **then, only if
`skip_detach == 0`, calls `0x560bfc` (actor_died) and `0x566610(squad)`** (V, lines at 0x560bd4). With `skip_detach == 1` the actor survives and the unit's later `unit_die` reaches `actor_died`. Same logic as H2 (QA M2).

## 3. Kill/erase decision table (V from callers of 0x55f2f0, XrefsTo)
`actor_delete` 0x55f2f0 `(actor, died)`: notifies actor behaviours, clears squad links, deletes props/orders, frees the actor datum; **if `died != 0`** and the squad handle (`actor+0x30`) is valid it bumps a per-squad/per-character kill counter
(the block at the end of the decompile touching `(squad+0x60/0x62)` tables) before `FUN_18055e808` and the datum free. Callers:
| Caller | died | Meaning (H) |
|---|---|---|
| 0x560bfc `actor_died` | **1** | real death / `ai_kill` detach |
| 0x560aa8 erase | 0 | `ai_erase`, `ai_erase_all` (then deletes the unit object 0x342ed8) |
| 0x55c4e0 (actor create) | 0 | creation failure |
| 0x55e314 (attach unit to actor) | 0 | replacing an existing actor |
| 0x56f468, 0x5ad830 (x2), 0x5bc2d8, 0x5c1678 | 0 | squad despawn / vehicle seat reassignments / migration (H) |
| data reference 0x4734b9c | - | RUNTIME_FUNCTION unwind data (not code) |
So **a kill is exactly an `actor_delete` with died=1 / an `actor_died` entry**; every other path is died=0 (erase family). Unlike H2, a script `ai_kill` (not `ai_kill_silent`-detached current actor) reaches it too: telemetry should
tell script kills apart by the call stack (frame of 0x560b2c / the script evaluator 0x1e71f0) before counting them (R: decide whether script kills count).

## 4. Runtime structures (offsets in bytes; V where read in decompile, H otherwise)
Datum arrays are reached as `tls[slot]` then `[+0x48]` = element base; element = base + (handle & 0xffff) * stride. Handles `salt<<16 | index`.
| TLS slot (`tls+`) | What | Stride |
|---|---|---|
| +0x08 | **actors** | **0xaa0** |
| +0x38 | object header table (`+0x10 + idx*0x18` -> object pointer) | 0x18 |
| +0x50 | **squads** (H: index = scenario squad index) | 0xb0 |
| +0x78 | (H) swarms | 0x188 |
| +0x30 | AI globals; byte +1 = AI active (V: every AI function early-outs on it) | - |
| +0x48 | game globals; byte +0x10 = game state, +0xfb70 active flag, +0xfb80 level-won flag (V from 0xf053c/0xefea0) | - |
| +0xa8 | cinematic title slots (4 x 6 B) | 6 |
Actor fields (V from decompile of 0x560b2c, 0x55f2f0, 0x560bfc, 0x55e314): `+0x14` unit object handle, `+0x18` second handle used for vehicle-class actors (`+7 != 0`), `+0x30` squad handle (low 16 bits = squad index, H),
`+0x5c` character tag handle (passed to 0x5abb6c/0x5aca3c; H), `+0x300/+0x302` actor state/substate, `+0x10` weight (float). Unit object: `+0x110` flags (|0x40 kill, |0x80 silent kill), `+0x168` **actor handle** (cleared by `unit_die`),
`+0x2b0` last squad (written by `unit_die` before `actor_died`). `actor+0x30` squad/handle vs starting-location name: **not found yet** (H2 stored the location name stringid at actor +0x38 and unit +0x3f0; the equivalent for H3 is open, R/next step). The global `0x8c0f20` is the *currently updating actor handle* (V: compared in 0x577c98/0x574530).
Mission identity: scenario tag pointer global and game-load entry **not located** (open; 8.H3.2).

## 5. Signatures (V: `tools/shared/sigscan.py` against the installed halo3.dll, one match each)
| Function | RVA | Signature (RIP-relative operands wildcarded) |
|---|---|---|
| `actor_died` | 0x560bfc | `89 4C 24 08 53 55 56 57 41 54 41 55 41 56 41 57 48 83 EC 38 8B 15 ? ? ? ? 65 48 8B 04 25 58 00 00 00 41 B8 08 00 00 00 0F 29 7C 24 20 44 8B F9` (the shorter prefix also matches 0x356ebc: use this length) |
| `actor_delete` | 0x55f2f0 | `88 54 24 10 55 53 56 57 41 54 41 55 41 56 41 57 48 8B EC 48 83 EC 48 44 8B 05 ? ? ? ? 41 83 C9 FF` |
| `unit_die` | 0x354f70 | `48 89 5C 24 10 48 89 6C 24 18 48 89 74 24 20 57 41 54 41 55 41 56 41 57 48 81 EC C0 01 00 00 44 8B 15 ? ? ? ?` |
| `ai_kill` worker | 0x577c98 | `83 F9 FF 74 ? 53 48 83 EC 70 8A DA 48 8D 54 24 20 E8 ? ? ? ? EB ? 8B 4C 24 20 8A D3` |
| actor kill (per actor) | 0x560b2c | `48 89 5C ? ? 48 89 6C ? ? 48 89 74 ? ? 57 48 83 EC 20 44 8B 0D ? ? ? ? 40 8A FA 65 48 8B 04 25 58 00 00 00 41 8A E8` |
| actor erase | 0x560aa8 | `48 89 5C ? ? 48 89 74 ? ? 57 48 83 EC 20 44 8B 05 ? ? ? ? 40 8A F2 65 48 8B 04 25 58 00 00 00 33 D2 41 B9 08` |
| `game_won` impl | 0xf053c | `48 89 5C ? ? 48 89 74 ? ? 57 48 83 EC 20 E8 ? ? ? ? 33 FF 84 C0 0F 84 ? ? ? ? 8B 0D ? ? ? ? 65 48 8B 04 25 58 00 00 00 BE 48` |
| `cinematic_set_title` impl | 0x189114 | `48 83 EC 28 8B 15 ? ? ? ? 45 33 C0 65 48 8B 04 25 58 00 00 00 41 B9 A8 00 00 00` (prefix from ghidra_sig; uniqueness not yet scanned) |
`8B 15/44 8B 05 ? ? ? ?` is the `_tls_index` load (a RIP-relative operand), so the signatures are stable across rebuilds that keep the prologue shape. None of these has been added to `mcc-ap` (no hook code written; kill hooks stay out of scope until 8.H3.5).

## 6. Differences from H2 (summary)
| Topic | H2 | H3 |
|---|---|---|
| Arrays | fixed globals (0x1a79298 ...) | TLS slots (+8 actors, +0x50 squads, +0x38 objects) |
| actor / squad stride | 0x8a0 / 0x98 | 0xaa0 / 0xb0 |
| actor_died | 0x624b20 (separate from unit_die) | 0x560bfc, called from `unit_die` 0x354f70 and `ai_kill` worker 0x560b2c |
| erase | actor_died + delete | `actor_delete(died=0)` (no actor_died at all) - cleaner discrimination |
| script table | parser 0x781560 | parser 0x1e1bac, entries same shape |
| map load | `scenarios\solo\<code>` strings in dll | no level strings in dll (path comes from the map header); loader not yet located |
| squad data | squad -> locations | squad -> fire teams -> locations, one normal count per fire team |

## 7. Open (next step 8.H3.2)
1. Level load / game start / mission name source, difficulty global, the TLS slot numbers resolved from a prologue (the decompiles show them as `ThreadLocalStoragePointer` offsets; confirm with the register used in `8B 15` loads).
2. Starting-location name / squad index on the actor (needed for identity at runtime; H2 had `actor+0x38`): inspect `actor_create` 0x55c4e0 (callers 0x55d32c, 0x59b04c...) and `0x55e6a0` which sets the actor field the 0x55c4e0 `param_4` handle feeds.
3. Flood transformation spawns (0x356ebc? has the same prologue family as actor_died; H: another callee of unit death) and Phantom/Banshee passengers.
4. Runtime confirmation: one telemetry session (`actor_died` count vs squads killed), per `h2-base-hooks.md` method.
