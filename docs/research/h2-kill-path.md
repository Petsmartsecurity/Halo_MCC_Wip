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
- **It is NOT kill-only (V)**: seven call paths reach it outside `unit_die` (the erase family, section 5.2), then the unit is deleted. Same trap as CE
  (ADR-003). Positive discriminator for a real death (H): `actor_died` fires while a `unit_die` (0x8f6a90) frame for **the same unit** (`actor+0x18 == unit_die.param_1`)
  is on the stack. R to confirm.
- **Script kills are NOT reliably invisible to `actor_died` (QA M2, corrected)**: `ai_kill`/`ai_kill_silent` (0x624990) always set the unit kill flag, but
  detach the actor (`actor_delete(actor,1)`) only when `skip_detach == 0`. With `skip_detach == 1` (the currently updating actor, plus three engine callers) the actor survives,
  the unit dies later through `unit_die` and the death **does reach `actor_died`**. `unit_kill` (script) never touches the actor and also reaches it.
- **The unit kill flag `+0x10a & 0x60` is NOT a script-kill marker (QA M1, corrected)**: it is also set by engine paths (seat-exit 0x93bb30, delayed-death timer 0x8fedd0,
  per-tick unit check 0x6a2d80, `biped_ragdoll` script 0x92a530, AI engine callers of 0x624990). Treat it as telemetry only. A script-kill decision must be positive
  (detour the script evaluators), section 5.3.
- **Actor -> origin (V)**: actor datum is 0x8a0 B (array global 0x1a79298). `+0x30` = *current* squad handle, `+0x38` = starting-location **name**
  stringid, `+0x54` = character tag handle, `+0x24` = team (short), `+0x18` = unit object handle. Unit object: `+0x3e8` = current squad,
  `+0x3f0` = starting-location name stringid (copy of the same value), `+0x130` = actor handle.
- **Migration is real (V)**: `ai_migrate` (eval 0x786780 -> 0x619e40 -> 0x619c50) rewrites `actor+0x30` and `unit+0x3e8` to the destination squad.
  **No origin squad is stored on the actor or unit** (only the current squad and the starting-location name, which is generic such as `grunt0`:
  across the 15 campaign maps only 0-67% of the names are unique, see section 6). So the origin must be captured at spawn, and spawn is NOT one function
  (QA M4: `ai_attach`, `ai_attach_units`, transforms and swarm code create actors elsewhere, section 6), or identity is (character, starting-location name, current squad), best-effort.
- Squad index at runtime = scenario squad index (H: `squad_place` 0x637000 indexes the tag block with the same index it uses for the runtime array; R to confirm).
  Runtime squads are 0x98 B; living count is `squad+0xa`, which `ai_living_count` reads (V).
- Mission identity: scenario tag pointer global 0xe6f768 (V as the scenario tag base). A readable map name field was not found statically (open, section 8).
  `game_won` = eval 0x7899b0 -> 0x6a7ad0 (V).

## 2. HaloScript table (V)
Entry format as in `docs/research/h2-scoping.md` 4.3: `[ret type][0][parser 0x781560][evaluate]` after the name pointer.
Table scanned read-only with a Python PE parser (name string -> pointer -> entry); evaluate RVAs confirmed:

| Script fn | Evaluate | Calls | Meaning (V from decompile) |
|---|---|---|---|
| `ai_kill` | 0x786500 | 0x618c00 | for each actor of the ai_index: `0x624990(actor, silent=0, skip_detach=(actor==current actor 0xe238c0))`; when skip_detach=1 the actor is NOT deleted (QA M2) |
| `ai_kill_silent` | 0x786530 | 0x618c60 | same, silent=1 (flag 0x40) |
| `ai_erase` | 0x786560 | 0x618cc0 | for each actor: `actor_died(0x624b20)` then object delete (0x8d4d10), clears the squad's unit list |
| `ai_erase_all` | 0x786590 | 0x618f50 | same for every actor |
| `ai_living_count` | 0x786b50 | 0x619b10 -> 0x6198e0(idx, mode 0) | sum of squad `+0xa` |
| `ai_living_fraction` / `ai_strength` / `ai_swarm_count` / `ai_nonswarm_count` / `ai_spawn_count` | 0x786b90 / 0x786bd0 / 0x786c10 / 0x786c50 / 0x786d40 | 0x6198e0 modes | modes: 0 = `+0xa`, 1 = `+0xc`, 2 = `+0xa - +0xc` |
| `ai_migrate` | 0x786780 | 0x619e40 -> 0x619c50 | move all actors of src ai_index into destination squad |
| `ai_place` | 0x7863a0 / 0x7863d0 | 0x618890 -> 0x637000 | spawn squad (or one starting location) |
| `unit_kill` | 0x784fe0 | 0x8faf30 | `unit+0x10a |= 0x20` + `0x8dc760` (mark for update); no actor change |
| `unit_kill_silent` | 0x785010 | 0x8fafd0 | flag 0x40 |
| `ai_attach` / `ai_attach_units` | 0x7862e0 / 0x786310 | 0x618360 / 0x618450 -> 0x6210a0 | create an actor for an existing unit (no starting location, QA M4) |
| `biped_ragdoll` | 0x78a270 | 0x92a530 | `unit+0x10a |= 0x40` (so 0x40 is not only "silent kill") |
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

**Unit object fields** (object body via 0x8d7000): +0x10a ushort flags (**0x20 kill request, 0x40 silent/other**; setters: section 5.3; NOT script-only);
+0x130 actor handle; +0x13c short team; +0x26e short = actor `+0x30` low half, stored by `unit_die` just before it calls `actor_died` (V, 0x8f6a90: `*(short*)(unit+0x26e) = *(short*)(actor+0x30)`);
+0x3e8 **squad handle** (updated by 0x637b20 on migrate); +0x3ec next unit of the squad; **+0x3f0 starting-location name stringid** (written at spawn in 0x637000: `*(uint*)(obj+0x3f0) = *startloc`);
+0x310/0x312/0x314/0x318 = last damage record (category short, countdown ticks, float amount, **damage-owner object handle**), consumed and cleared by 0x8fedd0 after a short delay.

### How `ai_living_count` counts (V)
`0x786b50` -> `0x619b10` -> `0x6198e0(ai_index, mode 0)`: kind 0 = one squad, kind 1 = every squad under the group via the iterator, kind 2/3 = 1 if the actor exists. The result is `sum(squad+0xa)`.
`+0xa` is recomputed by `0x639800` (the dirty flag `|= 0x100` is set whenever an actor is attached/detached; the callers are the squad update functions 0x636d40/0x637d70/0x6380d0, and `ai_kill` calls it directly).
A dead actor's unit leaves `+0xa` only on the next recount (H on timing, R).

## 5. Death, erase and scripted-kill paths
### 5.1 Death path (V)
```
damage:   0x90e2e0 -> 0x8f5bf0 apply damage ----(killing blow, param_2[4]&1)----> 0x8f6a90 unit_die(unit, dmg_type, vec, ..)
timer/script/other: 0x91ac10 / 0x92a500 -> 0x8fb760 (death event; flag 0x1 -> 0x8f6a90(unit,-1,0,1,0))
unit_die 0x8f6a90: if (unit+0x130 != -1) { unit+0x26e = actor.+0x30; 0x624b20 actor_died(actor); unit+0x130 = -1 }
actor_died 0x624b20: (weapon/grenade drop from character, squad-slot counter, ...) -> 0x623490 actor_delete(actor, 1)
actor_delete 0x623490: behaviour teardown callbacks, 0x63a5a0 unlink from squad (members +8 NOT decremented when param=1), 0x67b4a0 free actor datum
```
- `unit_die` callers: only 0x8f5bf0 and 0x8fb760 (XrefsTo, re-verified by QA).
- `0x8f6a90`: `if (*(uint *)(lVar5 + 0x130) != 0xffffffff) { ... *(undefined2 *)(lVar5 + 0x26e) = *(undefined2 *)(... * 0x8a0 + 0x30 + lVar11); FUN_180624b20(); *(undefined4 *)(lVar5 + 0x130) = 0xffffffff; }` (V).
- `actor_delete(actor, param_2)`: `param_2` only changes bookkeeping (members `+8` kept; dead counters in DAT_181a79620). It is NOT a kill/erase switch: `actor_died` passes 1 for erases too. Callers with `0` are silent deletions (create failure 0x6210a0, 0x606f50, 0x613400, 0x618580, 0x6185d0, 0x662790); `1` from 0x624b20 and 0x624990 (V).

### 5.2 Erase family: every `actor_died` call outside `unit_die` (QA M3 corrected, seven paths)
XrefsTo 0x624b20: `0x611200 0x618cc0 0x618f50 0x6248f0 0x625120 (x2: @0x62540c, @0x625497) 0x6570d0 0x8f6a90` (re-run; the extra DATA refs are .pdata). Each of the non-`unit_die` ones calls
`actor_died` and then deletes the unit (0x8d4d10 / 0x8d4f50) or the swarm (0x662580):

| # | Call site | Source | Notes |
|---|---|---|---|
| 1 | 0x618cc0 (`ai_erase`, eval 0x786560) | **script** | for the currently updating actor (`actor == DAT_180e238c0`) it only sets `actor+0xd = 1` (deferred, see #3) |
| 2 | 0x618f50 (`ai_erase_all`, eval 0x786590) | **script** | all actors |
| 3 | 0x625120 @0x625497 (per-tick actor loop) | **script, deferred** | `if (actor+0xd != 0) { actor_died(actor); delete unit/swarm }`: the deferred half of #1 (V) |
| 4 | 0x625120 @0x62540c | **engine cleanup** | swarm actor (`+7 != 0`) whose swarm handle `+0x1c == -1` (V code, H meaning) |
| 5 | 0x6570d0 (caller 0x6569d0) | **engine GC** | distance/visibility based despawn of actors (H from the distance test `< DAT_180c32b24`); clears per-squad unit list |
| 6 | 0x6248f0 (callers 0x6110d0, 0x611510) | **engine** | actor-only erase helper; both callers are entries of a function table at .rdata 0xb5c648 (QA M6; H: object/zone cleanup jobs) |
| 7 | 0x611200 | **engine** | erases actors of swarm-group blocks (iterates DAT_181a792e8); also in the table above (H) |
Consequence: a depth counter on "the erase callers" would classify #3 (runs at depth 0, QA M3) as a kill. Only the **`unit_die`-frame guard** is acceptable, or the depth set must include all of #1-#7.

### 5.3 Scripted kills, the kill flag, and `ai_kill`
Callers of `ai_kill_actor` 0x624990 (XrefsTo + decompile; the 3rd arg is `skip_detach`, from the call-site register setup; the three skip=1 values were read from the raw bytes by QA, the decompile shows them for 0x6258f0/0x645f90):
| Caller | (silent, skip_detach) | Meaning |
|---|---|---|
| 0x618c00 (`ai_kill` script) | (0, actor==current) | script |
| 0x618c60 (`ai_kill_silent` script) | (1, actor==current) | script |
| 0x613950 (string "*** AI Reset ***", via 0x6fa240) | (0, 0) | engine reset: detaches, no `actor_died` (QA m-extra) |
| 0x6258f0 @0x62600c (per-tick) | (0, **1**) | engine timed self-kill: `actor+0x229 && actor+0x22c <= 0 && FUN_1806eef70(0x1f) && FUN_1806efdf0(unit tag)` (H: feature/skull-gated); actor survives, unit dies later -> `actor_died` |
| 0x645f90 @0x6460bb (caller 0x647740) | (0, **1**) | engine, conditional on behaviour flags (U) |
| 0x644990 @0x644d77 | (**1**, **1**) | engine "transform" behaviour (it also spawns a new actor through 0x621ab0), referenced from table .data 0xe6c5a8 (H) |
So `ai_kill` victims reach `actor_died` when `skip_detach==1` (V from the code `if (param_3 == 0 && actor_delete(actor,1))`). For `skip_detach==0` the actor is deleted first; `actor_delete` calls 0x622ad0, which clears the unit-to-actor link (H, call site seen at 0x623816, body not read), so the later unit death does not call `actor_died` (H, R). The SKILL.md claim "ai_kill never reaches actor_died" was wrong as stated and is corrected.

Setters of `unit+0x10a` bits 0x20/0x40 (all found by an instruction scan of `[reg+0x10a]` writes, plus XrefsTo):
| Setter | Bits | Reached from |
|---|---|---|
| 0x8faf30 `unit_kill` | 0x20 | script eval 0x784fe0; **seat-exit 0x93bb30** (callers 0x937540, 0x937610, 0x936dc0: boarding/eject kills); **0x6a2d80** (engine per-tick check: counter at `+0x21c` vs a threshold, H out-of-world/stuck units; caller 0x6a72a0); plus a vtable data ref at .rdata 0x2a0087c (indirect callers not enumerable, R) |
| 0x8fafd0 `unit_kill_silent` | 0x40 | script eval 0x785010; vtable ref 0x2a00894 |
| 0x8faf80 | OR with a computed mask | caller 0x69d100 (U); vtable ref 0x2a00888 |
| 0x624990 | 0x20 / 0x40 | the six callers above |
| 0x8fedd0 delayed death | 0x20 | countdown `unit+0x208` expiry (caller 0x8fdda0), only if `(flags>>2)&1 == 0` |
| 0x92a530 | 0x40 | script `biped_ragdoll` (eval 0x78a270) |
| 0x615b50 | 0x20 / 0x40 | AI function with DATA refs only (0x5fb750, 0x615570, U) |
| others seen writing the word | misc bits | 0x8fedd0, 0x911820, 0x910780, 0x90fb40.. (not 0x20/0x40, U) |
Therefore **the flag cannot separate script from engine/normal deaths** (board-kills, delayed-death, out-of-world kills, ragdoll). Policy (H, needs the user's decision with section 5.5):
- Do not use `unit+0x10a` as the scripted marker. Log it only (telemetry).
- If scripted `unit_kill`/`ai_kill` exclusion is wanted, detour the script evaluators 0x784fe0 / 0x785010 / 0x786500 / 0x786530 (or `unit_kill` 0x8faf30 filtered on return address 0x784ff4) and push the unit/actor handle into a "script-killed" set consulted by the `actor_died` hook. The current actor-update special case (`skip_detach=1` for the running actor) is covered because the evaluator runs first.

### 5.4 Kill vs erase guard
Detour `unit_die` 0x8f6a90 and keep a **stack of unit handles** (not a bool; QA m1). `actor_died(actor)` is a KILL iff the stack is non-empty and `actor+0x18 == top` (or any entry, for rider chains: log both), otherwise an ERASE with a source tag from section 5.2.
Reasons: `unit_die` nests (riders via 0x1808fa520, 0x18093b750, the `DAT_1818b9430` callback), and anything those erase would otherwise be a false KILL. Keep the per-actor-handle dedupe (ADR-003 amendment 2): `unit+0x130` is cleared only after `actor_died` returns.
`actor+0x30` can be `-1` at death (QA m2): 0x625120 detaches an actor whose BSP no longer matches (`actor+0x34 = actor+0x30; 0x63a5a0(actor,0)`), and `actor_migrate` 0x625840 defers when 0x622d10 fails (`+0x34 = dst`, no attach). Read both `+0x30` and `+0x34` and log both; the fallback squad is `+0x34`, or `unit+0x26e` / `unit+0x3e8`.

**Preferred guard (QA 8.H2.7a M5, replaces the unit-handle stack):** all eight `actor_died` callers are direct `E8` calls, so its return address
is an exact source tag. Return RVA 0x8f6bb4 (`unit_die` match + 0x124; check `E8` to the match at +0x11f) = kill; 0x618d4a ai_erase; 0x619020
ai_erase_all; 0x62549c deferred ai_erase; 0x625411 swarm cleanup; 0x6572d4 GC; 0x624938 via 0x6248f0; 0x6112f2 engine.

### 5.5 Erase policy: what should count (needs the user's decision)
CE: ADR-003 amendment 1 counts `ERASE` events of hostile catalog squads as kills (QUESTIONS #9), and phase5.6-qa already flagged that a script `ai_erase` burst counts every erased actor.
H2 differs: the erase family mixes script and engine garbage collection (5.2). Counting every erase would turn each distance/zone GC (#5, #6, #7) and swarm cleanup (#4) into free checks.
Proposal (**not decided**):
1. KILL = `actor_died` inside a `unit_die` frame for that unit (5.4), minus the script set if the user wants scripted kills excluded (5.3).
2. ERASE sources: tag the event with the call site id (1 `ai_erase`, 2 `ai_erase_all`, 3 deferred ai_erase, 4 swarm cleanup, 5 GC, 6/7 engine cleanup), which the hook can know by hooking those functions too (depth stack of source ids; sigs in section 7).
3. Count only source **1/2/3 (script erases)** of hostile actors, mirroring CE amendment 1 (a mission script deliberately erasing a squad is how CE credited them), and **never** sources 4-7.
4. Rate-limit/ de-duplicate by actor handle; log everything in telemetry for the first H2 run so the policy can be tightened.
Open: whether scripted erases should count at all in H2 (the user chose yes for CE); whether bsp-switch script erase bursts (QA phase5.6) should be capped.

## 6. Squad migration and identity (the question from CE `ai_migrate`)
- **Runtime migration exists (V)**: `ai_migrate` evaluates `0x619e40(src, dst)` -> `0x619c50`: for every actor of `src` it calls `0x625840(actor, dst)` (unlink from old squad, relink to `dst`, new `+0x30`), then `0x637b20(unit, dst)` for the units (new `+0x3e8`), and fixes pending `+0x34` references. Other callers of `0x625840`: 0x6063e0, 0x606a20, 0x63b660 (U what scripts trigger them). `0x63a380(actor, squad, flag)` is the shared attach.
- **What is preserved across migration (V)**: character (`actor+0x54`), starting-location name stringid (`actor+0x38`, `unit+0x3f0`), team, unit.
- **What is NOT kept (V by absence)**: the origin squad index. A search for stores to the actor/unit fields shows no second squad slot except the transient `+0x34`. Starting-location names are generic and repeat (`grunt0`, `elite1`): per mission, unique names / total names in `data/halo2/actors.json` = 00a 0/0, 01a 3/11, 01b 2/13, 03a 12/42, 03b 36/54, 04a 31/64, 04b 26/91, 05a 21/46, 05b 18/42, 06a 11/38, 06b 30/57, 07a 27/58, 07b 10/37, 08a 10/25, 08b 20/42, so the name alone cannot recover the origin squad.
- **Consequence**: key a check on `(mission, origin squad)` only if the origin is captured at spawn. `squad_spawn_actor` 0x639c70 is **only the `ai_place`/squad_place path** (QA M4): its one caller is 0x637000. Actors are also created by
  `ai_attach` (0x7862e0 -> 0x618360 -> 0x6210a0) and `ai_attach_units` (0x786310 -> 0x618450 -> 0x6210a0), the swarm code (0x664140 -> 0x6224a0 -> 0x6210a0), the unit code (0x92aa60 -> 0x622660 -> 0x621ab0), 0x613cc0 -> 0x6644a0 -> 0x621ab0, the transform behaviour 0x644990 -> 0x621ab0, and 0x606f50 -> 0x6210a0. Those actors never get `actor+0x38` (only 0x639c70 writes it; value U/zero) and have no side-table entry.
  Capture at the common sink instead: a post-hook of `actor_create` 0x6210a0 (returns the actor handle; args unit, swarm, character tag, squad) and, for the first attach per handle, `squad_attach_actor` 0x63a380 (squad known there). Record `{actor handle -> origin squad (low 16 bits), source: place | attach | attach_units | transform | swarm | other}`; add the starting-location index for the `squad_place` source from 0x639c70. Actors with no entry get an explicit "no origin" sentinel and are never matched to a squad check.
  `squad_spawn_actor` signature: `(ushort squad /*CX*/, short loc /*DX*/, int obj /*R8*/, char flag /*R9*/)`, returns the actor handle or 0xffffffff on failure (the hook must handle -1, QA n2). R8 is the object handle used with 0x8d6570 (e.g. a vehicle to board; H). Same-squad unit lookups through the object are no better because `+0x3e8` also moves. Without the hook, use (character, location name, current squad) and accept errors after `ai_migrate`; how often campaign scripts call it is U.
- **Squad group of an actor**: not stored; derive from the (origin) squad's tag `+0x26` parent group index and the group chain already in `data/halo2/actors.json`.
- **`actor+0x54` -> `actors.json` character (QA M5)**: `+0x54` is a **tag datum handle** (salt<<16 | tag index): 0x639c70 passes `*(palette + charIdx*8 + 4)` (the `id` half of the scenario character palette tag reference) to 0x621ab0, which stores it (0x620a30). It is the *effective* character (location override, else the squad's), matching `locations[].character` in `actors.json`. It is NOT the palette index. Offline resolution (verified by script on 03a and 08b): in `H2Map.tags` (maplib) `id & 0xffff == position in the tag list` for all 9167 / 8919 tags, so `handle & 0xffff` indexes `H2Map.tags`, whose `name` is the tag path that `actors.json` `characters[].name` stores (e.g. `objects\characters\elite\ai\elite`). The runtime tag table uses the same index (`(handle & 0xffff) * 0x10`, V in 0x620a30/0x624b20) (H that the runtime table order equals the file order; R to confirm by logging).
  Missing piece: `actors.json` does not carry the tag index/id. A follow-up (not done here, out of scope for static RE) is to have `enum_actors.py` emit `tag_index` per character (and per palette entry) with a golden test, or to resolve names at launcher time from `H2Map.tags`. The launcher can then map `actor+0x54 & 0xffff -> name -> species/team/hostile class`.
- **Actor variant**: the *starting location* stores `actor variant` stringid (+0x30) and `vehicle variant` (+0x34/+0x44); the runtime actor does not keep the variant stringid at a field I could find (character is kept). Variant-level identity (e.g. `minor_crz`) therefore also needs the spawn hook or the location name lookup. U on whether the variant is applied to the unit's tags and remembered on the unit.

## 7. Hook candidates and signatures
Signatures produced with `tools/shared/ghidra_sig.ps1 -Binary <halo2.dll> -Rvas <list> -Count 32`, truncated to the first 40 tokens (or up to the `imul 0x8a0` actor-size constant when it occurs within 90 tokens), then checked with `tools/shared/sigscan.py` against the DLL (unique, hit RVA equals target). Not added to any hook-pattern file.
Re-check: `python -I tools/shared/sigscan.py "<halo2.dll>" "<sig>"`.

| Role | RVA | Conf. | Signature (tokens) | Unique |
|---|---|---|---|---|
| **actor_died (primary hook)** | 0x624b20 | V (path) / R (kill-only) | `40 56 41 54 41 55 48 81 EC A0 00 00 00 48 8B 05 ? ? ? ? 45 33 E4 44 0F 29 54 24 30 48 89 BC 24 90 00 00 00 44 0F 29 5C 24 20 48 8B 50 48 44 8B E9 4C 8D 04 02 48 85 D2 75 ? 45 8B C4 41 0F B7 CD 48 69 F1 A0 08 00 00` (73, pins actor size 0x8a0) | yes |
| unit_die (kill vs erase guard) | 0x8f6a90 | V | full 32-instruction signature (111 tokens, 11 wildcards, includes the `cmp byte [rax+0xaa],0` object check; QA m3), section 10 | yes |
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
Note (QA n1): rows that end in `...` or a truncated token are abbreviations; **the full signature strings, whole tokens, exactly what was scan-verified, are in section 10** and are the only authoritative form.
QA m3 changes: `unit_die` 0x8f6a90 and `squad_spawn_actor` 0x639c70 were prologue-only (0 wildcards). Section 10 now gives their full 32-instruction signatures (111 and 120 tokens; 11 / 19 wildcards; unique; the first embeds the object check `80 B8 AA 00 00 00 00`, the second the scenario `+0x164` load `49 63 83 64 01 00 00`). Hook code should additionally assert that the matched `unit_die` contains `call actor_died` (rel32 to the `actor_died` match, at +0x11f: 0x8f6baf).
**Extraction anchors for data globals (QA m5)**: all are `.data`/BSS pointers (not on disk), so resolve them at runtime from RIP-relative operands of already-signed functions, never hard-coded: actor array 0x1a79298 = the `mov rax,[rip]` at `actor_died`+13 (V, QA re-verified); AI globals 0x1a79258 = `mov rax,[rip]` at `actor_delete`+28 (QA); object header table 0x18b7398 = the `mov rax,[rip]` at `unit_die`+0x2b (H: followed by `[rax+0x48]` datum-array access and the 0x8d7000 resolver); `squad_spawn_actor` has RIP loads at +0x31 and +0x34 (targets expected: scenario 0xe6f768 / squads 0x1e92340, U until the hook author pins them with the INS lines of `ghidra_sig`); current-actor 0xe238c0 appears as a compare operand in 0x618c00/0x618cc0 (R8 setup at 0x618c28), pin from `ai_erase_impl`. None may be a hard-coded RVA (hardcoded-offsets gate).
`game_won` eval stub 0x7899b0 is too small for a unique signature (its first 40 tokens hit 3 functions); hook `game_won impl` 0x6a7ad0, or find the script entry by name.
Hooking notes: `actor_died` has the actor handle in ECX (stripped decompile `FUN_180624b20(uint)`); all signatures start inside prologues so a 14-byte absolute-jump detour can be placed; `unit_die` has 5 args (`uint unit, int dmg_type, vec*, byte, char`). Read the actor fields (`+0x30`, `+0x38`, `+0x54`, `+0x24`, `+0x18`) BEFORE calling the original: it frees the actor. The squad/actor/object arrays can be resolved at runtime from the RIP-relative operands inside the matched functions (e.g. `mov rax,[0x1a79298]` at the start of `actor_died`), no hard-coded data RVAs.

## 8. Mission load, mission identity, game_won
- **Scenario tag pointer**: global 0xe6f768 (V as scenario tag base: 0x617db0/0x637000 read the squads block at `+0x160/+0x164` through it). Level path strings: table at RVA 0xdfb4f0 (`scenarios\solo\00a_introduction\...`, 15 entries) is used by the streaming/audio weighting function 0x6c8f30 only (V), not a mission selector.
- **No readable "current map name" field was found statically (open).** Candidates: game globals 0xe80a78 (mode `+8` (1 = campaign, V from 0x6a5d40), difficulty-like short at `+0x2c6` (H), running flag `+0x1808`). Mission identity can instead be derived from the scenario tag content: squad count at `*(0xe6f768)+0x160` plus the first squad names, compared with `data/halo2/actors.json` (offline-checkable on all 15 maps; R to confirm the pointer is populated before the first AI tick).
- **game_won**: eval 0x7899b0 -> `0x6a7ad0`: `if (game globals +0x1808) { first = (+0x1818 == 0); +0x1818 = 1; if mode == 1 (campaign) && first { four per-player indirect callbacks; 0x67aba0; 0x356e0 } else if mode == 2 { +0x1810 = 1; timestamp } }`. `0x356e0` sets `DAT_181a7cc51 = 1`, calls 0x6bb8b0 and the engine-to-host callback pointer at 0xe80a58 (H: this is what tells MCC the level is complete). It fires whenever a script calls `game_won` (the mission-end checks in the map scripts), once per mission.
- Mission load/unload: `0x6a5f00` (V) clears `+0x1808`/`+1` and runs the 0x49 subsystem dispose callbacks; `0x6a5f70` and the init counterpart (U) bracket the AI tables (AI globals +1 flag turns the AI hooks off). Not a mission-name source.

## 9. Open questions / what needs runtime telemetry
1. **R**: `actor_died` fires exactly once per real death (headshot, grenade, vehicle, fall, Flood combat form, melee/assassination), and the `unit_die` guard classifies it. Log (actor handle, +0x30, +0x38 name, +0x54 char, `unit+0x10a`, in-`unit_die`?) per call.
2. **R**: `unit_kill` of an AI unit: does `actor_died` fire and what is `unit+0x10a` at that time? (the flag is no longer the scripted rule, see 5.3; this is telemetry).
3. **R**: killer/damage owner: `unit+0x318` valid at death? player vs AI resolution (player table U).
4. **R**: how often `ai_migrate` (and 0x6063e0/0x606a20/0x63b660 migrations) happen in the 15 maps, and whether the spawn-hook side table is enough; verify `actor+0x30` after a migration.
5. **R**: Flood infection form (swarm) deaths: not on the `actor_died` path; confirm and decide `UNCOUNTABLE`.
6. **R**: allies (marines, Spec Ops) have actors too: team filter `actor+0x24` vs the static hostile class in `actors.json`; co-op/split-screen clients (replicated deaths).
7. **U**: squad-group runtime tree builder (0x63b8f0 iterates it; construction not read), actor variant storage, "mission name" source, `game_won` callback target (indirect call lost in the decompile).
8. **H**: whether runtime squad index equals scenario squad index on every map (H from `squad_place`; confirm by logging squad `+0x24` spawn counts against `actors.json`).
9. Vehicle-mounted actors (Ghost/Banshee drivers): the unit object is the actor's `+0x18`; a vehicle kill with the driver alive reaches `unit_die` of the vehicle (no actor, U) while the driver dies through its own unit (R).
10. Anniversary vs classic graphics share this simulation (H, single module); R by running both.
11. **U** (QA m6): an AI unit deleted directly (`object_destroy`, vehicle cleanup, 0x8d4d10 from non-AI code) while its actor is alive: no `actor_died` caller is on that path; the actor is presumably cleaned silently (`actor_delete(..,0)` via 0x618580/0x6185d0/0x606f50) or by the 0x625120 tick. Log it.
12. **R**: the six `ai_kill_actor` callers and the other kill-flag setters (5.3); the vtable-indirect `unit_kill` callers (.rdata 0x2a0087c/0x2a00888/0x2a00894).

## 10. Verification log and machine-readable signatures
- Decompile queries used (all `-noanalysis -readOnly`): 0x786500,0x786b50 | 0x618c00,0x619b10,0x784fe0,0x7899b0 | 0x617fc0,0x6180d0,0x624990,0x6198e0,0x8faf30,0x6a7ad0 | 0x623490 | 0x6210a0,0x606f50,0x613400,0x618580,0x6185d0,0x624b20,0x662790 | 0x8f6a90,0x625120,0x6248f0,0x620620,0x6207f0,0x63a5a0 | 0x63a140,0x63a380,0x63a690,0x639800,0x619b00.. | 0x786780,0x7863a0,0x786590 | 0x619e40,0x618890,0x91ac10,0x92a500 | 0x619c50 | 0x637000 | 0x625840,0x637b20,0x639c70,0x637be0 | 0x621ab0 | 0x620a30 | 0x8dc760 | 0x8fedd0 | 0x8f5bf0,0x8fb760,0x618cc0,0x618f50 | 0x63b8f0,0x63b970,0x617db0 | game globals getters 0x6a5bb0.. | XrefsTo 0x623490,0x624990,0x8dc760,0x8f6a90,0x624b20,0x6248f0,0x622ad0.
- Script table scan: Python PE parser (name string -> RVA -> pointer in `.rdata` -> entry), eval RVAs printed for 20 names.
- Structure offsets cross-checked against `upstream/Assembly/src/Assembly/Plugins/Halo2MCC/scnr.xml` (squad `+0x26` parent group, `+0x2c/+0x2e` counts, `+0x34` vehicle, `+0x36` character, `+0x48` locations `elementSize 0x64`, location `+0` Name stringId, `+0x20` character, `+0x30` actor variant) which agree with the reads in 0x637000/0x639c70 (V).
- Doubt pass (what I tried to disprove): (a) "0x623490 param 1 means kill" - false, erase also passes 1 via actor_died; fixed in the doc. (b) "+0x3e8 is the origin squad" - false, 0x637b20 rewrites it on migrate. (c) "+0x30 could be the squad index only" - it is a handle (`(int)(short)squad` stored, salt dropped), so mask `& 0xffff`. (d) `ai_kill` victims reach `actor_died` - false by 0x624990. Remaining weakest claims: the `unit_die` discriminator (H), killer record (H), and the flag-clear timing (R).

Full verified signatures (one per line, `name|rva|tokens|hits|pinsActorSize`):
```
actor_died|0x624b20|73|['0x624b20']|True|40 56 41 54 41 55 48 81 EC A0 00 00 00 48 8B 05 ? ? ? ? 45 33 E4 44 0F 29 54 24 30 48 89 BC 24 90 00 00 00 44 0F 29 5C 24 20 48 8B 50 48 44 8B E9 4C 8D 04 02 48 85 D2 75 ? 45 8B C4 41 0F B7 CD 48 69 F1 A0 08 00 00
actor_delete|0x623490|72|['0x623490']|True|48 89 5C 24 10 48 89 6C 24 18 48 89 74 24 20 57 41 54 41 55 41 56 41 57 48 83 EC 60 48 8B 05 ? ? ? ? 33 F6 8B E9 44 0F B6 EA 48 8B 48 48 4C 8D 04 01 48 85 C9 75 ? 44 8B C6 0F B7 CD 0F B7 DE 4C 69 E1 A0 08 00 00
unit_die|0x8f6a90|111|['0x8f6a90']|False|48 8B C4 48 89 58 08 48 89 70 10 48 89 78 18 55 41 54 41 55 41 56 41 57 48 8D 68 98 48 81 EC 40 01 00 00 0F 29 70 C8 41 0F B6 D9 48 8B 05 ? ? ? ? 49 8B F8 8B F1 44 8B FA 48 8B 48 48 48 85 C9 74 ? 4C 8D 14 01 EB ? 45 33 D2 0F B7 CE 4C 8D 34 49 4B 8D 0C B2 E8 ? ? ? ? 4C 8B E8 80 B8 AA 00 00 00 00 77 ? 44 0F B6 CB 4C 8B C7
squad_spawn_actor|0x639c70|120|['0x639c70']|False|48 8B C4 57 41 54 41 55 41 56 41 57 48 81 EC 00 01 00 00 41 BE FF FF FF FF 45 0F B6 E9 45 8B F8 0F B7 FA 44 0F B7 E1 66 41 3B D6 0F 84 ? ? ? ? 4C 8B 1D ? ? ? ? 4C 8B 0D ? ? ? ? 48 89 58 08 33 DB 48 89 68 10 44 8B D3 48 8B 2D ? ? ? ? 48 89 70 18 49 63 83 64 01 00 00 41 3B C6 74 ? 85 C0 79 ? 44 8B D0 41 0F BA F2 1F 4C 03 D5 EB ? 4D 8D 14 01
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


## 11. Proposed telemetry for H2 (the first H2 telemetry DLL must log)
One record per event, game tick + mission id candidate (scenario squad count + first squad name) on every line:
1. **actor_died hook (0x624b20)**: actor handle, `actor+0x30`, `+0x34`, `+0x38`, `+0x54 & 0xffff`, `+0x24`, `+0x18`, `+7`, `+0xd`; the unit's `+0x10a`, `+0x13c`, `+0x26e`, `+0x3e8`, `+0x3f0`, `+0x318/0x310/0x312`; guard state (unit-handle stack depth/top); return address (identifies which of the 7 callers; settles 5.2 sources). Settles: kill-only guard (R1), flag state at death (R2), killer record (R3), `actor+0x30 == -1` frequency (m2).
2. **unit_die (0x8f6a90) entry/exit**: unit handle, param_2 (damage type or -1), caller (0x8f5bf0 vs 0x8fb760), nesting depth. Settles nested-unit_die behaviour (m1) and the death-event path.
3. **Erase family**: log entry of 0x618cc0, 0x618f50, 0x6248f0, 0x611200, 0x6570d0, 0x625120's two calls with squad/actor counts; flags a burst (count per tick). Settles script-vs-engine sources and bsp-switch bursts (5.5).
4. **Script evaluators** 0x784fe0, 0x785010, 0x786500, 0x786530, 0x786560, 0x786590, 0x786780, 0x7862e0, 0x786310, 0x78a270: unit/ai_index argument, tick; and `ai_kill_actor` 0x624990 args (silent, skip) with its caller. Settles M1/M2 and gives the positive script set.
5. **Spawn sinks**: post-hook of 0x6210a0 (actor handle, unit, character tag, squad), 0x639c70 (squad, loc, return), 0x63a380 (actor, squad, flag), 0x625840/0x619c50 (migrations: src, dst, count). Settles origin capture coverage (M4) and migration frequency (R4); also verify `squad index == scenario index` by comparing `squad+0x24` spawn counts to `actors.json`.
6. **Mission identity**: at first AI tick log `*(0xe6f768)+0x160` (squad count), the first and last squad names (tag `name[32]` at element +0), and game globals 0xe80a78 `+8`, `+0xc`, `+0x2c6`; at `game_won` (0x6a7ad0) log the same. Settles mission-id source (open item) and the `game_won` fire count.
7. **Character mapping**: log `actor+0x54` (full handle) once per distinct value plus `&0xffff`; the offline check compares `H2Map.tags[handle & 0xffff].name` against `actors.json` characters (M5 / tag-table order).
8. **Swarm**: log actor `+7 != 0` deaths and the swarm functions 0x662580 / 0x662790 to settle `UNCOUNTABLE` for infection forms.
9. **Direct unit deletion**: hook `object delete` 0x8d4d10 for units with `+0x130 != -1` (m6).
10. **Co-op/split-screen**: repeat 1-3 in a 2-player campaign session (R6).
Everything is read-only plus a queue push, same constraint as the CE DLL (ADR-003).

## 12. QA response (docs/stage-reports/phase8-h2-4-qa.md, commit 90cb770)
Each finding was re-checked with `ghidra_query` / XrefsTo (`-noanalysis`) and a read-only scan of the DLL; none disputed.
| Id | Verdict | What changed |
|---|---|---|
| M1 flag not script-only | Agree (re-verified: 0x8faf30 callers 0x6a2d80, 0x784fe0, 0x93bb30; 0x8fedd0 delay setter; plus found 0x8faf80/0x69d100, 0x92a530 = `biped_ragdoll`, 0x615b50, vtable refs) | section 1, 5.3 setter table, policy: flag is telemetry only, positive script detour; SKILL.md |
| M2 ai_kill with skip_detach=1 | Agree; I misread `if (param_3 == 0 && ...)` | sections 1, 2, 5.3 caller table (6 callers incl. 0x613950 AI Reset), SKILL.md claim reworded, LESSONS entry |
| M3 0x625120 + deferred ai_erase | Agree (0x625120 @0x625497 `actor+0xd`, set by 0x618cc0; @0x62540c swarm cleanup) | section 5.2 table (7 paths), guard conclusion; "depth in erase callers" alternative rejected |
| M4 spawn capture too narrow | Agree (callers of 0x6210a0/0x621ab0 re-listed; names resolved: ai_attach 0x7862e0, ai_attach_units 0x786310) | section 6: capture at `actor_create`/`squad_attach_actor`, source tag and "no origin" sentinel; n2 args added |
| M5 actor+0x54 mapping | Agree; resolved offline-feasible: `tag id & 0xffff` == `H2Map.tags` position (checked on 03a, 08b), name join to `actors.json`; missing piece is a tag index in actors.json (follow-up, not done) | section 6 |
| M6 erase policy | Agree | section 5.2 sources, 5.5 policy proposal (needs the user's decision) |
| m1 guard specificity | Agree | section 5.4 stack of unit handles + per-handle dedupe |
| m2 `actor+0x30` = -1 | Agree | section 5.4 (+0x34 fallback, log both) |
| m3 prologue-only sigs | Agree | section 7 note, section 10 full 111/120-token sigs for unit_die and squad_spawn_actor (uniqueness re-checked: one hit each) |
| m4 confidence labels | Agree | H in sections 1, 4, 9 |
| m5 extraction anchors | Agree (anchors given for what could be verified; the rest marked U for the hook author) | section 7 |
| m6 direct unit delete | Agree, left U | section 9 #11, telemetry 9 |
| n1 truncated tokens | Agree | section 7 note: section 10 is authoritative |
| n2 spawn args/-1 return | Agree | section 6 |
| n3 SKILL.md heading | Agree | SKILL.md bullets re-marked H, heading adjusted |
