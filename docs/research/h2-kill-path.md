# Halo 2 (MCC) kill path - static RE of halo2.dll (step 8.H2.4)

Binary: `halo2/halo2.dll`, timestamp 2025-08-16 (same build as `data/build_fingerprint.json`), image base 0x180000000, size 15,807,960.
All addresses are RVAs (Ghidra address minus 0x180000000). Ghidra 12.2, project `re-projects/halo2`, `-noanalysis -readOnly` queries only.
No game process, no write to the install. Confidence: **V** = read directly in decompile/disassembly (cited), **H** = inferred from code shape,
**R** = needs runtime telemetry, **U** = not looked at.
Reproduce any line with `tools/shared/ghidra_query.ps1 -Name halo2 -Program halo2.dll -ScriptArgs <rva>[,<rva>...]` (add `-Script XrefsTo.java`
for callers). Names below (`actor_died`, ...) are ours; the DLL is stripped.

## 1. Summary
- **Hook point: `actor_died` = 0x624b20 (V)**. It is the H2 twin of CE `actor_died` (0xc040cc): it rolls the dropped weapon/grenade from the actor's
  character definition, bumps a per-actor-slot counter, then calls `actor_delete(actor, died=1)` (0x623490), which unlinks the actor from its squad
  and frees the actor datum. Argument: actor datum handle in ECX.
- **It is NOT kill-only (V)**: the erase paths also call it (`ai_erase` impl 0x618cc0, `ai_erase_all` impl 0x618f50, 0x6248f0, 0x611200, the
  garbage-collect loop 0x6570d0), then delete the unit. Same trap as CE (ADR-003). Positive discriminator for a real death: be inside
  `unit_die` (0x8f6a90) when `actor_died` fires (the only caller on the unit-death path). Needs R confirmation.
- **Script kills (V)**: `ai_kill`/`ai_kill_silent` (0x624990) set the unit kill flag (`unit+0x10a |= 0x20` / `0x40`) and then call `actor_delete(actor,1)`
  directly, so the victim is actor-less when it dies and **never reaches `actor_died`** (same as CE). `unit_kill` (0x8faf30) only sets
  `unit+0x10a |= 0x20`; the actor survives, so those deaths DO reach `actor_died` through `unit_die`. They are recognisable by the kill-flag bits
  (H/R).
- **Actor -> origin (V)**: actor datum is 0x8a0 B (array global 0x1a79298). `+0x30` = *current* squad handle, `+0x38` = starting-location **name**
  stringid, `+0x54` = character tag handle, `+0x24` = team (short), `+0x18` = unit object handle. Unit object: `+0x3e8` = current squad,
  `+0x3f0` = starting-location name stringid (copy of the same value), `+0x130` = actor handle.
- **Migration is real (V)**: `ai_migrate` (eval 0x786780 -> 0x619e40 -> 0x619c50) rewrites `actor+0x30` and `unit+0x3e8` to the destination squad.
  **No origin squad is stored on the actor or unit** (only the current squad and the starting-location name, which is generic such as `grunt0`:
  across 14 campaign maps only ~20-60% of the names are unique, see section 6). So the origin must be captured at spawn (hook the spawn function),
  or identity must be (character tag, starting-location name, current squad) and treated as best-effort.
- Squad index at runtime = scenario squad index (V: `squad_place` 0x637000 indexes the tag block with the same index it uses for the runtime array).
  Runtime squads are 0x98 B; living count is `squad+0xa`, which `ai_living_count` reads (V).
- Mission identity: scenario tag pointer global 0xe6f768 (V as the scenario tag base). A readable map name field was not found statically (open, section 8).
  `game_won` = eval 0x7899b0 -> 0x6a7ad0 (V).

## 2. HaloScript table (V)
Entry format as in `docs/research/h2-scoping.md` 4.3: `[ret type][0][parser 0x781560][evaluate]` after the name pointer.
Table scanned read-only with a Python PE parser (name string -> pointer -> entry); evaluate RVAs confirmed:

| Script fn | Evaluate | Calls | Meaning (V from decompile) |
|---|---|---|---|
| `ai_kill` | 0x786500 | 0x618c00 | for each actor of the ai_index: `0x624990(actor, silent=0, skip_detach=(actor==current))` |
| `ai_kill_silent` | 0x786530 | 0x618c60 | same, silent=1 (flag 0x40) |
| `ai_erase` | 0x786560 | 0x618cc0 | for each actor: `actor_died(0x624b20)` then object delete (0x8d4d10), clears the squad's unit list |
| `ai_erase_all` | 0x786590 | 0x618f50 | same for every actor |
| `ai_living_count` | 0x786b50 | 0x619b10 -> 0x6198e0(idx, mode 0) | sum of squad `+0xa` |
| `ai_living_fraction` / `ai_strength` / `ai_swarm_count` / `ai_nonswarm_count` / `ai_spawn_count` | 0x786b90 / 0x786bd0 / 0x786c10 / 0x786c50 / 0x786d40 | 0x6198e0 modes | modes: 0 = `+0xa`, 1 = `+0xc`, 2 = `+0xa - +0xc` |
| `ai_migrate` | 0x786780 | 0x619e40 -> 0x619c50 | move all actors of src ai_index into destination squad |
| `ai_place` | 0x7863a0 / 0x7863d0 | 0x618890 -> 0x637000 | spawn squad (or one starting location) |
| `unit_kill` | 0x784fe0 | 0x8faf30 | `unit+0x10a |= 0x20` + `0x8dc760` (mark for update); no actor change |
| `unit_kill_silent` | 0x785010 | 0x8fafd0 | flag 0x40 |
| `game_won` | 0x7899b0 | 0x6a7ad0 | see section 8 |

Excerpt (`ghidra_query -ScriptArgs 0x786500,0x786b50`): `FUN_180618c00(*puVar1); FUN_1806f9f50(param_2,0);` and `FUN_180619b10(*puVar2)`.
Excerpt (0x8faf30): `*(ushort *)(lVar1 + 0x10a) = *(ushort *)(lVar1 + 0x10a) | 0x20; FUN_1808dc760(param_1);`

## 3. ai_index (V, from 0x617fc0, 0x6198e0, 0x617db0, 0x618890)
`ai_index`: bits 30-31 kind, `0xFFFFFFFF` none.
| kind | meaning | low bits |
|---|---|---|
| 0 | squad | `& 0xffff` = squad index (the check `param < 0x40000000`) |
| 1 | squad group | `& 0xffff` = squad group index; expanded through the runtime group tree (below) |
| 2 | one actor | `& 0xffff` = actor datum index (`0x617db0` -> `0x67b470(actor_array, idx)`) |
| 3 | one starting location | bits 16-29 = squad index, low short = starting-location index; `0x617db0` walks the squad's actor list and picks the actor with `actor+0x38 ==` the tag location's name stringid |
There is no "encounter" level in H2 (CE had encounter/squad/platoon).

## 4. Runtime structures (offsets in bytes)
Every datum array is `{.. +0x48 = offset to element 0 (0 = null)}`; element = `arr + *(arr+0x48) + (handle & 0xffff) * stride`. Handles are `salt<<16 | index`.

| Global (RVA) | What | Stride |
|---|---|---|
| 0x1a79258 | AI globals; byte +1 = AI active (every AI function early-outs on it, V) | - |
| 0x1a79298 | **actors** | **0x8a0** |
| 0x1e92340 | **squads** (index = scenario squad index, H) | **0x98** |
| 0x1e92348 | **squad groups** (runtime tree) | 0x38 |
| 0x1a792e8 | swarms (Flood infection form groups; actor `+0x1c`) | 0x34 |
| 0x18b7398 | object header table (resolve with 0x8d7000) | 0xc |
| 0xe6f768 | scenario tag (squads block count +0x160 / offset +0x164, stride 0x74, matches `scnr` squads at +0x160; palettes characters +0x178/+0x17c, V from 0x617db0/0x639c70) | - |
| 0x15e4b30 / 0x15e4b38 | tag instance table (16 B entries, +8 = offset) / tag data base | 0x10 |
| 0xe80a78 | game globals (game mode +8, running +0x1808, game-won +0x1818) | - |
| 0xe238c0 | actor currently being updated (set in the per-tick actor loop 0x625120) | - |

**Actor (0x8a0 B)**, V unless noted:
| Off | Field | Evidence |
|---|---|---|
| +0x07 | byte: 1 = swarm actor (no unit, uses +0x1c) | 0x639800 adds it into squad `+0xc` |
| +0x09 | byte: awake/active, counted in AI globals +0x36a | 0x623490 tail |
| +0x18 | unit object handle | 0x6210a0 writes it; 0x624b20 reads it |
| +0x1c | swarm handle (for swarm actors) | 0x624990 |
| +0x20 | next actor in the squad's list | 0x63a5a0 (unlink loop), 0x6180d0 iterator |
| +0x24 | team (short), copied from the squad tag team (+0x24 of the tag squad) or unit default | 0x6228d0 call in 0x6210a0 (H on source) |
| +0x30 | **current squad handle** (-1 when detached) | 0x63a380 writes `(int)(short)squad`; 0x63a5a0 clears |
| +0x34 | pending/previous squad (-1 none) | 0x63a380 sets -1; 0x625840 and 0x619c50 set/compare it |
| +0x38 | **starting-location name stringid** | 0x639c70 `*(actor+0x38) = *(uint*)startloc`; matched back in 0x617db0 |
| +0x54 | **character tag handle** | 0x620a30 `*(int*)(actor+0x54) = param_1`; 0x623490 walks the tag's parent chain from it |
| +0x88 | short state, used as `==4`/`>2` gates in 0x624b20 | H |

**Squad (0x98 B)**: +0 salt; +2 flags (0x80 placed, 0x100 recount-dirty); +8 short **members** (alive + dead, not decremented on death, decremented on erase/migrate-away:
0x63a5a0 `if (param_2==0) sq[+8]--`); **+0xa short living** (what `ai_living_count` returns); +0xc short living swarm; +0x10 float strength;
+0x24 short spawned-so-far (incremented by 0x637000 per spawned actor); +0x68 first actor handle; +0x70 first unit object handle (chained by object `+0x3ec`);
+0x74 short next squad in the group; +0x76 byte team. Recount = 0x639800 (V: sets +0xa/+0xc/+0x10/+0x16, divides strength by +8).
**Squad group (0x38 B)**: +4 first child group, +8 first squad, +0xc next sibling, +0x10 parent (0x63b8f0/0x63b970 iterator, V). The scenario tag groups are 36 B and its
squad element has `Parent Squad Group Index` at +0x26 (assembly XML), so the runtime tree is built from them (U: builder not read).

**Unit object fields** (object body via 0x8d7000): +0x10a ushort flags (**0x20 kill, 0x40 silent kill**, set by 0x8faf30 / 0x8fafd0 / 0x624990 / the delayed-death timer in 0x8fedd0);
+0x130 actor handle; +0x13c short team; +0x26e short = actor `+0x30` low half, stored by `unit_die` just before it calls `actor_died` (V, 0x8f6a90: `*(short*)(unit+0x26e) = *(short*)(actor+0x30)`);
+0x3e8 **squad handle** (updated by 0x637b20 on migrate); +0x3ec next unit of the squad; **+0x3f0 starting-location name stringid** (written at spawn in 0x637000: `*(uint*)(obj+0x3f0) = *startloc`);
+0x310/0x312/0x314/0x318 = last damage record (category short, countdown ticks, float amount, **damage-owner object handle**), consumed and cleared by 0x8fedd0 after a short delay.

### How `ai_living_count` counts (V)
`0x786b50` -> `0x619b10` -> `0x6198e0(ai_index, mode 0)`: kind 0 = one squad, kind 1 = every squad under the group via the iterator, kind 2/3 = 1 if the actor exists. The result is `sum(squad+0xa)`.
`+0xa` is recomputed by `0x639800` (the dirty flag `|= 0x100` is set whenever an actor is attached/detached; the callers are the squad update functions 0x636d40/0x637d70/0x6380d0, and `ai_kill` calls it directly).
A dead actor's unit leaves `+0xa` only on the next recount (H on timing, R).

## 5. Death, erase and scripted-kill paths
```
damage:   0x90e2e0 -> 0x8f5bf0 apply damage ----(killing blow, param_2[4]&1)----> 0x8f6a90 unit_die(unit, dmg_type, vec, ..)
timer/script/other: 0x91ac10 / 0x92a500 -> 0x8fb760 (death event; flag 0x1 -> 0x8f6a90(unit,-1,0,1,0))
unit_die 0x8f6a90: if (unit+0x130 != -1) { unit+0x26e = actor.+0x30; **0x624b20 actor_died(actor)**; unit+0x130 = -1 }
actor_died 0x624b20: (weapon/grenade drop from character, squad-slot counter, ...) -> 0x623490 actor_delete(actor, 1)
actor_delete 0x623490: behaviour teardown callbacks, 0x63a5a0 unlink from squad (members +8 NOT decremented when param=1), 0x67b4a0 free actor datum
erase:    0x786560 ai_erase -> 0x618cc0 ; 0x786590 ai_erase_all -> 0x618f50 ; 0x6248f0 ; 0x611200 ; 0x6570d0 (distance garbage collect)
          each: 0x624b20 actor_died(actor) ; then object delete (0x8d4d10 / 0x8d4f50)        <-- looks like a kill unless guarded
script:   ai_kill -> 0x618c00 -> 0x624990(actor,silent,skip) : unit+0x10a |= 0x20/0x40 ; 0x623490(actor,1) ; 0x639800(squad)   (no actor_died)
          unit_kill -> 0x8faf30 : unit+0x10a |= 0x20 only (actor stays; death reaches actor_died through unit_die)
```
Evidence excerpts:
- `0x8f6a90`: `if (*(uint *)(lVar5 + 0x130) != 0xffffffff) { ... *(undefined2 *)(lVar5 + 0x26e) = *(undefined2 *)(... * 0x8a0 + 0x30 + lVar11); FUN_180624b20(); *(undefined4 *)(lVar5 + 0x130) = 0xffffffff; }` (V).
- `0x624b20` ends with `FUN_180623490(param_1,1);` (V); callers: `0x6570d0 0x8f6a90 0x625120 0x6248f0 0x611200 0x618cc0 0x618f50` (XrefsTo, V).
- `0x624990`: sets `+0x10a |= 0x20` (silent: `0x40`) on the unit, then `FUN_180623490(param_1,1)` (V).
- `actor_delete(actor, param_2)`: `param_2` is "died": it only changes bookkeeping (`+8` members kept, dead counters in DAT_181a79620). Callers with `0` are silent deletions (create failure 0x6210a0, 0x606f50, 0x613400, 0x618580, 0x6185d0, 0x662790); `1` from 0x624b20 and 0x624990 (V).

**Scripted vs normal death**
- `ai_kill`/`ai_kill_silent`: never reach `actor_died` (V). Not counted, matches CE/QUESTIONS #5.
- `unit_kill`: reaches `actor_died` via `unit_die`. At that moment `unit+0x10a & 0x60` should still be set (H: the bits are cleared nowhere on the path I read; R to confirm). Treat `& 0x60` as "scripted", the same policy as CE (ADR-003: a scripted `unit_kill` death does not count).
- Erase: reaches `actor_died` outside `unit_die`. Recommended guard (H, simplest and fail-closed): detour `unit_die` (0x8f6a90) to set a thread-local flag around the original call; report KILL only when `actor_died` fires with the flag set, otherwise ERASE. Alternative (CE style): count depth in the five erase callers; more hooks, less robust.
- A swarm actor (`actor+7 != 0`, Flood infection forms) dies member by member; 0x662790 / swarm functions (U) are not on the `actor_died` path. Treat infection forms as uncountable unless telemetry shows otherwise (same as CE `UNCOUNTABLE`).
- The player has no actor (`unit+0x130 == -1`), so a player death never reaches `actor_died` (H).

**Killer / damage owner (H, R)**: not available at `actor_died`. `0x8f5bf0` (damage application) gets a damage struct whose `+0x10` is the responsible object handle; it stores it as `unit+0x318` with `+0x310` category, `+0x312` countdown, `+0x314` amount (V in 0x8f5bf0/0x8fedd0). The record is cleared when the countdown expires (0x8fedd0), so it is only valid shortly after the hit. To get "player vs AI" credit: either read `unit+0x318` inside `actor_died` and resolve it (is it a player's unit? player table not located, U), or detour 0x8f5bf0 and keep our own per-unit "last attacker". Not decided; needs telemetry.

## 6. Squad migration and identity (the question from CE `ai_migrate`)
- **Runtime migration exists (V)**: `ai_migrate` evaluates `0x619e40(src, dst)` -> `0x619c50`: for every actor of `src` it calls `0x625840(actor, dst)` (unlink from old squad, relink to `dst`, new `+0x30`), then `0x637b20(unit, dst)` for the units (new `+0x3e8`), and fixes pending `+0x34` references. Other callers of `0x625840`: 0x6063e0, 0x606a20, 0x63b660 (U what scripts trigger them). `0x63a380(actor, squad, flag)` is the shared attach.
- **What is preserved across migration (V)**: character (`actor+0x54`), starting-location name stringid (`actor+0x38`, `unit+0x3f0`), team, unit.
- **What is NOT kept (V by absence)**: the origin squad index. A search for stores to the actor/unit fields shows no second squad slot except the transient `+0x34`. Starting-location names are generic and repeat (`grunt0`, `elite1`): per mission, unique names / total names in `data/halo2/actors.json` = 00a 0/0, 01a 3/11, 01b 2/13, 03a 12/42, 03b 36/54, 04a 31/64, 04b 26/91, 05a 21/46, 05b 18/42, 06a 11/38, 06b 30/57, 07a 27/58, 07b 10/37, 08a 10/25, 08b 20/42, so the name alone cannot recover the origin squad.
- **Consequence**: key a check on `(mission, origin squad)` only if the origin is captured at spawn. Candidate: detour `squad_spawn_actor` 0x639c70 (args: squad idx in CX, starting-location idx in DX; returns the actor handle) and store `actor handle -> (squad idx, location idx)` in a side table; then look the handle up in the `actor_died` hook (actor handle is the argument). Same-squad unit lookups through the object are no better because `+0x3e8` also moves. Without the spawn hook, use (character, location name, current squad) and accept errors after `ai_migrate`; how often campaign scripts call `ai_migrate` is U (cannot read the map scripts here).
- **Squad group of an actor**: not stored; derive from the (origin) squad's tag `+0x26` parent group index and the group chain already in `data/halo2/actors.json`.
- **Actor variant**: the *starting location* stores `actor variant` stringid (+0x30) and `vehicle variant` (+0x34/+0x44); the runtime actor does not keep the variant stringid at a field I could find (character is kept). Variant-level identity (e.g. `minor_crz`) therefore also needs the spawn hook or the location name lookup. U on whether the variant is applied to the unit's tags and remembered on the unit.

## 7. Hook candidates and signatures
Signatures produced with `tools/shared/ghidra_sig.ps1 -Binary <halo2.dll> -Rvas <list> -Count 32`, truncated to the first 40 tokens (or up to the `imul 0x8a0` actor-size constant when it occurs within 90 tokens), then checked with `tools/shared/sigscan.py` against the DLL (unique, hit RVA equals target). Not added to any hook-pattern file.
Re-check: `python -I tools/shared/sigscan.py "<halo2.dll>" "<sig>"`.

| Role | RVA | Conf. | Signature (tokens) | Unique |
|---|---|---|---|---|
| **actor_died (primary hook)** | 0x624b20 | V (path) / R (kill-only) | `40 56 41 54 41 55 48 81 EC A0 00 00 00 48 8B 05 ? ? ? ? 45 33 E4 44 0F 29 54 24 30 48 89 BC 24 90 00 00 00 44 0F 29 5C 24 20 48 8B 50 48 44 8B E9 4C 8D 04 02 48 85 D2 75 ? 45 8B C4 41 0F B7 CD 48 69 F1 A0 08 00 00` (73, pins actor size 0x8a0) | yes |
| unit_die (kill vs erase guard) | 0x8f6a90 | V | first 40 tokens, full string in section 10 | yes |
| actor_delete(actor, died) | 0x623490 | V | `48 89 5C 24 10 48 89 6C 24 18 48 89 74 24 20 57 41 54 41 55 41 56 41 57 48 83 EC 60 48 8B 05 ? ? ? ? 33 F6 8B E9 44 0F B6 EA 48 8B 48 48 4C 8D 04 01 48 85 C9 75 ? 44 8B C6 0F B7 CD 0F B7 DE 4C 69 E1 A0 08 00 00` (72) | yes |
| squad_spawn_actor (origin capture) | 0x639c70 | V | `48 8B C4 57 41 54 41 55 41 56 41 57 48 81 EC 00 01 00 00 41 BE FF FF FF ...` (40) | yes |
| actor_create | 0x6210a0 | V | `40 56 57 41 54 41 55 48 83 EC 38 33 FF 45 8B E1 8B F2 44 8B E9 48 89 7C 24 2.. ` (40) | yes |
| squad_place (ai_place impl) | 0x637000 | V | `44 88 4C 24 20 66 89 54 24 10 89 4C 24 08 55 56 57 48 8D AC 24 70 FB FF FF 48 ...` (40) | yes |
| actor_migrate | 0x625840 | V | `48 89 5C ? ? 48 89 74 ? ? 57 48 83 EC 20 48 8B 05 ? ? ? ? 0F B7 F2 8B D9 48 ...` (54) | yes |
| squad_attach_actor | 0x63a380 | V | `44 88 44 ? ? 53 41 54 41 55 48 83 EC 40 48 8B 05 ? ? ? ? 41 0F B6 D8 4..` (40) | yes |
| squad_detach_actor | 0x63a5a0 | V | `48 89 74 ? ? 57 48 8B 05 ? ? ? ? 0F B6 F2 8B F9 80 78 01 00 0F 84 ? ? ? ...` (68) | yes |
| ai_kill_actor (scripted kill) | 0x624990 | V | `41 56 41 57 48 83 EC 28 48 8B 05 ? ? ? ? 48 89 5C ? ? 48 89 6C ? ? 0F B6 EA ...` (75) | yes |
| ai_erase impl | 0x618cc0 | V | `83 F9 FF 0F 84 ? ? ? ? 48 8B C4 56 48 81 EC 90 00 00 00 48 89 58 08 48 8D 5...` (40) | yes |
| ai_erase_all impl | 0x618f50 | V | `48 83 EC 48 48 8B 05 ? ? ? ? 80 78 01 00 0F 84 ? ? ? ? 48 8B 15 ? ? ? ? ...` (40) | yes |
| actor_erase_one | 0x6248f0 | V | `48 89 5C 24 08 48 89 74 24 10 57 48 83 EC 20 48 8B 05 ? ? ? ? 0F B6 F2 8B ...` (55) | yes |
| squad_recount | 0x639800 | V | `89 4C ? ? 53 55 56 57 48 83 EC 38 4C 8B 05 ? ? ? ? 33 F6 4C 89 6C ? ? 4C 89 ...` (40) | yes |
| game_won impl | 0x6a7ad0 | V | `48 83 EC 28 E8 ? ? ? ? 84 C0 74 ? 48 8D 0D ? ? ? ? 48 83 C4 28 E9 ? ? ? ? 4..` (40) | yes |
| unit death event (timer/script path) | 0x8fb760 | V | `48 89 5C 24 08 48 89 6C 24 10 48 89 74 24 18 48 89 7C 24 20 41 56 48 83 EC 30 48 8B 05 ? ? ? ? 33 F6 8B ...` (40) | yes |
Note: the table abbreviates the long signatures with `...` for readability; the **full signature strings** (exactly what was scan-verified) are in section 10 (machine-readable block).
`game_won` eval stub 0x7899b0 is too small for a unique signature (its first 40 tokens hit 3 functions); hook `game_won impl` 0x6a7ad0, or find the script entry by name.
Hooking notes: `actor_died` has the actor handle in ECX (stripped decompile `FUN_180624b20(uint)`); all signatures start inside prologues so a 14-byte absolute-jump detour can be placed; `unit_die` has 5 args (`uint unit, int dmg_type, vec*, byte, char`). Read the actor fields (`+0x30`, `+0x38`, `+0x54`, `+0x24`, `+0x18`) BEFORE calling the original: it frees the actor. The squad/actor/object arrays can be resolved at runtime from the RIP-relative operands inside the matched functions (e.g. `mov rax,[0x1a79298]` at the start of `actor_died`), no hard-coded data RVAs.

## 8. Mission load, mission identity, game_won
- **Scenario tag pointer**: global 0xe6f768 (V as scenario tag base: 0x617db0/0x637000 read the squads block at `+0x160/+0x164` through it). Level path strings: table at RVA 0xdfb4f0 (`scenarios\solo\00a_introduction\...`, 15 entries) is used by the streaming/audio weighting function 0x6c8f30 only (V), not a mission selector.
- **No readable "current map name" field was found statically (open).** Candidates: game globals 0xe80a78 (mode `+8` (1 = campaign, V from 0x6a5d40), difficulty-like short at `+0x2c6` (H), running flag `+0x1808`). Mission identity can instead be derived from the scenario tag content: squad count at `*(0xe6f768)+0x160` plus the first squad names, compared with `data/halo2/actors.json` (offline-checkable on all 15 maps; R to confirm the pointer is populated before the first AI tick).
- **game_won**: eval 0x7899b0 -> `0x6a7ad0`: `if (game globals +0x1808) { first = (+0x1818 == 0); +0x1818 = 1; if mode == 1 (campaign) && first { four per-player indirect callbacks; 0x67aba0; 0x356e0 } else if mode == 2 { +0x1810 = 1; timestamp } }`. `0x356e0` sets `DAT_181a7cc51 = 1`, calls 0x6bb8b0 and the engine-to-host callback pointer at 0xe80a58 (H: this is what tells MCC the level is complete). It fires whenever a script calls `game_won` (the mission-end checks in the map scripts), once per mission.
- Mission load/unload: `0x6a5f00` (V) clears `+0x1808`/`+1` and runs the 0x49 subsystem dispose callbacks; `0x6a5f70` and the init counterpart (U) bracket the AI tables (AI globals +1 flag turns the AI hooks off). Not a mission-name source.

## 9. Open questions / what needs runtime telemetry
1. **R**: `actor_died` fires exactly once per real death (headshot, grenade, vehicle, fall, Flood combat form, melee/assassination), and the `unit_die` guard classifies it. Log (actor handle, +0x30, +0x38 name, +0x54 char, `unit+0x10a`, in-`unit_die`?) per call.
2. **R**: `unit_kill` of an AI unit: does `actor_died` fire and is `unit+0x10a & 0x20` set at that time? (decides scripted-vs-normal rule).
3. **R**: killer/damage owner: `unit+0x318` valid at death? player vs AI resolution (player table U).
4. **R**: how often `ai_migrate` (and 0x6063e0/0x606a20/0x63b660 migrations) happen in the 15 maps, and whether the spawn-hook side table is enough; verify `actor+0x30` after a migration.
5. **R**: Flood infection form (swarm) deaths: not on the `actor_died` path; confirm and decide `UNCOUNTABLE`.
6. **R**: allies (marines, Spec Ops) have actors too: team filter `actor+0x24` vs the static hostile class in `actors.json`; co-op/split-screen clients (replicated deaths).
7. **U**: squad-group runtime tree builder (0x63b8f0 iterates it; construction not read), actor variant storage, "mission name" source, `game_won` callback target (indirect call lost in the decompile).
8. **U**: whether runtime squad index equals scenario squad index on every map (H from `squad_place`; confirm by logging squad `+0x24` spawn counts against `actors.json`).
9. Vehicle-mounted actors (Ghost/Banshee drivers): the unit object is the actor's `+0x18`; a vehicle kill with the driver alive reaches `unit_die` of the vehicle (no actor, U) while the driver dies through its own unit (R).
10. Anniversary vs classic graphics share this simulation (H, single module); R by running both.

## 10. Verification log and machine-readable signatures
- Decompile queries used (all `-noanalysis -readOnly`): 0x786500,0x786b50 | 0x618c00,0x619b10,0x784fe0,0x7899b0 | 0x617fc0,0x6180d0,0x624990,0x6198e0,0x8faf30,0x6a7ad0 | 0x623490 | 0x6210a0,0x606f50,0x613400,0x618580,0x6185d0,0x624b20,0x662790 | 0x8f6a90,0x625120,0x6248f0,0x620620,0x6207f0,0x63a5a0 | 0x63a140,0x63a380,0x63a690,0x639800,0x619b00.. | 0x786780,0x7863a0,0x786590 | 0x619e40,0x618890,0x91ac10,0x92a500 | 0x619c50 | 0x637000 | 0x625840,0x637b20,0x639c70,0x637be0 | 0x621ab0 | 0x620a30 | 0x8dc760 | 0x8fedd0 | 0x8f5bf0,0x8fb760,0x618cc0,0x618f50 | 0x63b8f0,0x63b970,0x617db0 | game globals getters 0x6a5bb0.. | XrefsTo 0x623490,0x624990,0x8dc760,0x8f6a90,0x624b20,0x6248f0,0x622ad0.
- Script table scan: Python PE parser (name string -> RVA -> pointer in `.rdata` -> entry), eval RVAs printed for 20 names.
- Structure offsets cross-checked against `upstream/Assembly/src/Assembly/Plugins/Halo2MCC/scnr.xml` (squad `+0x26` parent group, `+0x2c/+0x2e` counts, `+0x34` vehicle, `+0x36` character, `+0x48` locations `elementSize 0x64`, location `+0` Name stringId, `+0x20` character, `+0x30` actor variant) which agree with the reads in 0x637000/0x639c70 (V).
- Doubt pass (what I tried to disprove): (a) "0x623490 param 1 means kill" - false, erase also passes 1 via actor_died; fixed in the doc. (b) "+0x3e8 is the origin squad" - false, 0x637b20 rewrites it on migrate. (c) "+0x30 could be the squad index only" - it is a handle (`(int)(short)squad` stored, salt dropped), so mask `& 0xffff`. (d) `ai_kill` victims reach `actor_died` - false by 0x624990. Remaining weakest claims: the `unit_die` discriminator (H), killer record (H), and the flag-clear timing (R).

Full verified signatures (one per line, `name|rva|tokens|hits|pinsActorSize`):
```
actor_died|0x624b20|73|['0x624b20']|True|40 56 41 54 41 55 48 81 EC A0 00 00 00 48 8B 05 ? ? ? ? 45 33 E4 44 0F 29 54 24 30 48 89 BC 24 90 00 00 00 44 0F 29 5C 24 20 48 8B 50 48 44 8B E9 4C 8D 04 02 48 85 D2 75 ? 45 8B C4 41 0F B7 CD 48 69 F1 A0 08 00 00
actor_delete|0x623490|72|['0x623490']|True|48 89 5C 24 10 48 89 6C 24 18 48 89 74 24 20 57 41 54 41 55 41 56 41 57 48 83 EC 60 48 8B 05 ? ? ? ? 33 F6 8B E9 44 0F B6 EA 48 8B 48 48 4C 8D 04 01 48 85 C9 75 ? 44 8B C6 0F B7 CD 0F B7 DE 4C 69 E1 A0 08 00 00
unit_die|0x8f6a90|40|['0x8f6a90']|False|48 8B C4 48 89 58 08 48 89 70 10 48 89 78 18 55 41 54 41 55 41 56 41 57 48 8D 68 98 48 81 EC 40 01 00 00 0F 29 70 C8 41
squad_spawn_actor|0x639c70|40|['0x639c70']|False|48 8B C4 57 41 54 41 55 41 56 41 57 48 81 EC 00 01 00 00 41 BE FF FF FF FF 45 0F B6 E9 45 8B F8 0F B7 FA 44 0F B7 E1 66
actor_create|0x6210a0|40|['0x6210a0']|False|40 56 57 41 54 41 55 48 83 EC 38 33 FF 45 8B E1 8B F2 44 8B E9 48 89 7C 24 28 41 83 F9 FF 74 ? 48 8B 05 ? ? ? ? 4C
squad_place|0x637000|40|['0x637000']|False|44 88 4C 24 20 66 89 54 24 10 89 4C 24 08 55 56 57 48 8D AC 24 70 FB FF FF 48 81 EC 90 05 00 00 48 8B 05 ? ? ? ? 41
actor_migrate|0x625840|54|['0x625840']|True|48 89 5C ? ? 48 89 74 ? ? 57 48 83 EC 20 48 8B 05 ? ? ? ? 0F B7 F2 8B D9 48 8B 48 48 48 85 C9 74 ? 48 8D 14 01 EB ? 33 D2 0F B7 CB 48 69 F9 A0 08 00 00
squad_attach_actor|0x63a380|40|['0x63a380']|False|44 88 44 ? ? 53 41 54 41 55 48 83 EC 40 48 8B 05 ? ? ? ? 41 0F B6 D8 44 0F B7 EA 44 8B E1 80 78 01 00 0F 84 ? ?
squad_detach_actor|0x63a5a0|68|['0x63a5a0']|True|48 89 74 ? ? 57 48 8B 05 ? ? ? ? 0F B6 F2 8B F9 80 78 01 00 0F 84 ? ? ? ? 4C 8B 15 ? ? ? ? 48 89 5C ? ? 4D 8B 42 48 4D 85 C0 74 ? 4F 8D 0C 10 EB ? 45 33 C9 0F B7 CF 48 69 D9 A0 08 00 00
ai_erase_impl|0x618cc0|40|['0x618cc0']|False|83 F9 FF 0F 84 ? ? ? ? 48 8B C4 56 48 81 EC 90 00 00 00 48 89 58 08 48 8D 50 B8 48 89 68 10 8B F1 48 89 78 18 E8 ?
ai_erase_all_impl|0x618f50|40|['0x618f50']|False|48 83 EC 48 48 8B 05 ? ? ? ? 80 78 01 00 0F 84 ? ? ? ? 48 8B 15 ? ? ? ? 48 8D 4C 24 28 48 89 5C 24 50 E8 ?
actor_erase_one|0x6248f0|55|['0x6248f0']|True|48 89 5C 24 08 48 89 74 24 10 57 48 83 EC 20 48 8B 05 ? ? ? ? 0F B6 F2 8B D1 4C 8B 40 48 4D 85 C0 74 ? 4D 8D 0C 00 EB ? 45 33 C9 0F B7 CA 48 69 C1 A0 08 00 00
ai_kill_actor|0x624990|75|['0x624990']|True|41 56 41 57 48 83 EC 28 48 8B 05 ? ? ? ? 48 89 5C ? ? 48 89 6C ? ? 0F B6 EA 48 89 74 ? ? 33 F6 4C 8B 48 48 4C 89 64 ? ? 45 0F B6 E0 44 8B F9 4D 85 C9 74 ? 4C 03 C8 EB ? 4C 8B CE 41 0F B7 CF 48 69 D9 A0 08 00 00
game_won_impl|0x6a7ad0|40|['0x6a7ad0']|False|48 83 EC 28 E8 ? ? ? ? 84 C0 74 ? 48 8D 0D ? ? ? ? 48 83 C4 28 E9 ? ? ? ? 48 89 5C ? ? 48 8B 1D ? ? ?
squad_recount|0x639800|40|['0x639800']|False|89 4C ? ? 53 55 56 57 48 83 EC 38 4C 8B 05 ? ? ? ? 33 F6 4C 89 6C ? ? 4C 89 7C ? ? 0F 29 74 ? ? 49 8B 40 48
unit_death_event|0x8fb760|40|['0x8fb760']|False|48 89 5C 24 08 48 89 6C 24 10 48 89 74 24 18 48 89 7C 24 20 41 56 48 83 EC 30 48 8B 05 ? ? ? ? 33 F6 8B F9 48 8B EA
```
