# Phase 3 QA: Halo CE kill path (Opus review, 2026-11-21)

Scope: `docs/research/h1-kill-path.md`, `docs/decisions/ADR-003-ce-kill-detection.md`. All claims were checked again
in Ghidra (`re-projects/halo1`, read-only) and with `sigscan.py` on the installed `halo1.dll`. Nothing outside this
report was edited. RVAs below are image-relative. "obj" means the object base (`pool + header.offset`). The
decompiler's `puVar8` in 0xb04564 is obj+0x34.

**Verdict: the ADR is not ready to accept.** One blocker: squad and platoon are swapped. Three majors: the encounter
field is a handle, `ai_kill` behaves differently than the doc says, and `squad +2` means something else. Each has a
cheap fix, and the hook point (actor_died 0xc040cc) is the right choice.

## Claims

| # | Claim | Result |
|---|---|---|
| 1 | 0xc040cc = actor_died, a real death | **CONFIRMED (stronger than the doc says)** |
| 2 | 0xc044c8 = "actor_delete, delete without death, not a kill" | **REFUTED** |
| 3 | Callers of 0xc040cc: 0xb04564, 0xc03ea8, plus unknown 0xb04990; DATA xref 0x3cad330 | **CONFIRMED / explained** |
| 4 | Erased actors go through actor_died; the guard on 0xc03ea8 is sound | **CONFIRMED** |
| 5 | `ai_kill` deaths reach 0xb04564 -> 0xc040cc (R item) | **REFUTED (static)** |
| 6 | actor +0x28 = encounter index (int) | **REFUTED in part**: it is a datum handle |
| 7 | actor +0x30 = squad, +0x2E = platoon; 0x0C array = squads, 0x20 array = platoons | **REFUTED: swapped** (blocker) |
| 8 | `squad +2` = actors spawned so far | **REFUTED in part**: it is assigned minus non-death removals |
| 9 | actor +0x4C = actor_variant; encounter element 0x58 | **CONFIRMED** |
| 10 | Signatures unique, wildcards = relocatable bytes, actor global resolvable | **CONFIRMED** |
| 11 | Threading / safety of a detour | **UNCERTAIN** (no static red flags) |

### 1. 0xc040cc is a real death: CONFIRMED
The unit death handler 0xb04564 has a `param_2` "feign" flag. It calls actor_died only when `param_2 == 0`:
```
if (param_2 == '\0') { ...
  if (puVar8[0x70] != -1) {              // obj+0x1F4 = actor handle
    *(u16*)(puVar8+0xc6)  = actor->+0x28;  // obj+0x34C = last encounter (low 16)
    *(u16*)(+0x31a)       = actor->+0x2E;  // obj+0x34E = last squad (see 7)
    FUN_180c040cc();  puVar8[0x70] = -1; }
  if (puVar8[0x72] != -1) FUN_180c044c8(swarm_actor, unit);   // obj+0x1FC
```
- Caller 0xb02f58 (unit damage aftermath, `param_8 == 1` = died) has a **feign-death** branch. It sets obj+0xF6 flags
  `|= 0x4004`, arms a timer at obj+0x438 and calls `b04564(unit, 1)`, so **no actor_died** is called then.
- Caller 0xafbe54 (unit_update) counts that timer down. When it reaches 0: `if (health obj+0xD0 <= 0.0)
  b04564(unit,0,..)`, which is the real death. Otherwise the unit plays `"stand"` and gets up again (flags `&= 0xbffb`).
- So feigning or reviving units (Flood combat forms, for example) fire actor_died only on their final death. This is
  the behaviour we want.
- Caller 0xb03cd4 is the players-table path (0xad31a8, element 0xC20, +100 = unit). It is the player's own death.
  Players have no actor, so it never reaches 0xc040cc for enemies.

What 0xc040cc does: it rolls the dropped-weapon ammo from variant +0x1D8..+0x1E2, then `c033a8(actor, 1)`
(detach: encounter removal 0xbdf9c4, unit unlink 0xc03084, datum delete), then `be12a4(enc)` recount. It does **not**
check health itself, so "real death" is a property of its callers.

### 2. 0xc044c8 is not "delete without death": REFUTED
```
FUN_180c0316c(actor, unit);               // remove ONE unit from the swarm actor, actor+0x14 -= 1
if (*(short*)(actor+0x14) == 0) { enc = actor+0x28; c033a8(actor,1); if (enc!=-1) be12a4(enc); }
```
It is "swarm member removed". On the death path (0xb04564 and 0xb04990), every Flood infection-form or swarm unit
that dies goes through it. It is a real kill, but only per unit, and the actor goes away with its last member. Its
third caller, 0xbce76c (the object-deleted notifier, reached via 0xc72ca8 <- 0xb3b6d0), is **not** a kill. A
c044c8 hook would therefore need caller discrimination. A better option is to count swarm kills at 0xb04564 with
`param_2 == 0 && obj+0x1FC != -1`.

### 3. Other callers and the DATA xref: CONFIRMED / explained
- **0xb04990** is a near-copy of 0xb04564, called only from 0xb02358 <- 0xaf0868. 0xb02358 decodes a message and maps
  network IDs through `PTR_DAT_181bbd508+0x40`, then calls `b02628` and `b04990`. It is the **network-replicated unit
  death** (co-op/MP client side). It is a real death. On a co-op client the unit probably has no actor (AI runs on
  the host), so it would not fire there. This is a runtime question (R).
- The DATA xrefs 0x3cad318 / 0x3cad330 / 0x3cad33c sit in `.pdata` (the exception directory 0x3c0b000+0x13e9e4).
  They are the RUNTIME_FUNCTION entries for c03ea8, c040cc and c044c8 (begin/end/unwind). They are not function
  pointers. Every code reference is a direct CALL, with no jumps and no vtables.

### 4. Erase guard: CONFIRMED sound
All six call sites of 0xc03ea8 are cleanup, never damage:

| Caller | What it is | Reaches c040cc? |
|---|---|---|
| 0xbccaec | ai_erase implementation (from 0xbfcf1c, 0xb1bd00 and the GC path 0xbcce50) | yes (non-swarm) |
| 0xbcce50 | object **garbage collection** under memory pressure (0xb3c818: `"garbage collection %scritical"`, `"removing objects: %s"`, `"encounterless-actor %s"`) | yes |
| 0xbccbe8 | GC of swarms, `(flags&5)==1` | no (swarm branch) |
| 0xc04520 | per-tick AI pass, erases actors with flag +6 & 0x20 | no: the only setter of 0x20 is 0xc02b14, and only for swarm actors (`flags&1`) without a cluster |
| 0xc04b2c | swarm with no cluster (`flags&1 && +0x1C==-1`) | no |

- A real death cannot go through 0xc03ea8. Death detaches the actor synchronously (obj+0x1F4 = -1 inside
  0xb04564), and erase deletes the live unit object (0xb367c4 / 0xb365d4+0xb3b6d0).
- No recursion was found. After `c03ea8 -> c040cc -> c033a8`, object deletion reaches 0xbce76c with the actor
  already unlinked, so it is a no-op.
- The guard is **required**, not optional. GC can erase live enemies in the middle of a fight, and without the
  guard those would count as kills.

### 5. `ai_kill`: REFUTED statically (affects QUESTIONS #5)
`ai_kill` -> 0xbfceb4 -> `c03f58(actor, silent, 0)`:
```
*kill_flags(obj+0xF6) |= silent ? 0x40 : 0x20;
if (param_3 != 0) return;               // flag only
FUN_180c03084(actor);                   // obj+0x1F4 = -1  (unit forgets its actor)
... c033a8(actor,1); be12a4(enc);       // actor detached + recount NOW
```
- When the unit later dies, 0xb04564 finds obj+0x1F4 == -1, so **script `ai_kill` victims never reach
  actor_died**. That matches the default "script kills don't count", at no cost.
- The exceptions do count as kills, because they only set the flag and the actor is still attached when the unit dies:
  - `unit_kill` (0xb1a828, flag only)
  - 0xccfdd4, `c03f58(a,0,1)`: AI perception of a prop, gated on global `DAT_181c421ae`. It looks like a
    debug or cheat switch (UNCERTAIN).
- 0xbce928 (encounter data reload / AI reset) also uses `c03f58(...,0,0)`, so it is not counted.

### 6. actor +0x28 is an encounter datum handle: REFUTED in part (major)
- 0xc01b48 builds it as `(encounter_elem.salt(+0) << 16) | index`, and 0xbdfb54 stores it unchanged at +0x28.
- Every consumer masks it (`& 0xffff` in be12a4 and bdf9c4, a `ushort` read in c04b2c).
- The hook must use `enc = *(u32*)(a+0x28)`, `idx = enc & 0xFFFF`, and treat `-1` as none. Comparing the raw value
  with the catalog's encounter index will fail.
- The same applies to the actor_died argument, an actor handle: use `& 0xFFFF` times 0x66C.

### 7. Squad and platoon are swapped: REFUTED (blocker)
Evidence from 0xbe07c8 (runtime init from the scenario tag) and the Invader `ScenarioEncounter` layout (squads
reflexive at +0x80 with 232-byte elements, platoons at +0x8C with 172-byte elements):
- enc+4/+6 (first/count) come from tag+0x80 (count) and are filled from the `tag+0x84 ptr + i*0xE8` elements. So
  the **0x20-element array `DAT_1829e0820` holds the SQUADS**.
- enc+8/+10 come from tag+0x8C and are filled from `tag+0x90 ptr + i*0xAC` (172 bytes = ScenarioPlatoon). So the
  **0x0C-element array `DAT_1829e0818` holds the PLATOONS**.
- 0xbdfb54 (add actor to encounter):
  ```
  sVar7 = *(short*)(squads_tag + param_3*0xe8 + 0x22);   // ScenarioSquad.platoon (Invader: +0x22)
  if (sVar7 < 0 || sVar7 >= tag+0x8c count) sVar7 = -1;
  actor+0x2E = param_3;  actor+0x28 = handle;  actor+0x30 = sVar7;
  ```

So **actor +0x2E = squad index** (matching the catalog's squad index), and **actor +0x30 = platoon** (often -1).

| Field | Correct location |
|---|---|
| Squad runtime record | `DAT_1829e0820 + (enc.+4 + squad)*0x20`: +0x16 total, +0x18 living, +0x1A swarm living, +0x1C strength |
| Platoon runtime record | `DAT_1829e0818 + (enc.+8 + platoon)*0x0C`: +2 total, +4 living, +6 swarm living, +8 strength |

- be12a4 agrees: it always adds to the 0x20 record (every actor has a squad) and adds to the 0x0C record only if
  `+0x30 != -1`.
- The ADR as written would key events by **platoon**, and "squad wiped" would test platoon living. Fix
  h1-kill-path.md sections 3 and 6 and ADR-003.
- The section 2 ai_index "kind" labels are probably swapped as well. 0xbfd308 kind 1 indexes the 0x0C (platoon)
  array and kind 2 the 0x20 (squad) array. UNCERTAIN: confirm in the name parser 0xbfbc30.

### 8. "spawned" count: REFUTED in part
- The totals (squad rec +0x16, platoon rec +2, encounter +0x18) go **up** in 0xbdfb54 (actor joins).
- They go **down** in 0xbdf9c4 only when `param_2 == 0`. `c033a8` passes DL straight through (verified in the
  disassembly: no write to DL before `CALL bdf9c4` at 0xc033df).

| Removal path | `param_2` | Total after removal |
|---|---|---|
| Death (c040cc), ai_kill (c03f58), erase (c03ea8), swarm emptied (c044c8) | 1 | kept |
| Object deleted (0xbce76c), failed create (0xc01b48), migration callers (0xbfefe8, 0xbff050, 0xc04988) | 0, presumably | decremented |

- So total = alive + dead + erased in that squad. It serves as the strength divisor; it is not "ever spawned".
  `total > 0 && living == 0` is still a fair "squad cleared" test.
- Caveat: a squad whose last living member is **erased** (GC) or **migrated** out gets no death event, so it is
  never judged. Reachability should treat those as can-miss.

### 9. +0x4C variant and encounter element 0x58: CONFIRMED
- c040cc calls `a9b648(actor+0x4C)` (tag get) and reads the variant fields at +0x1D4..+0x1E2.
- The encounter element is 0x58 everywhere: c04b2c, be12a4, bdfb54.
- Encounter +0x28 is living, +0x2A swarm living, +0x18 total (see 8).

### 10. Signatures: CONFIRMED
`sigscan.scan` on the installed DLL:

| Function | Pattern | Matches | Minimum unique prefix | Global from RIP-relative operand |
|---|---|---|---|---|
| actor_died | 45 tokens | 1 (0xc040cc) | 32 | `mov rax,[rip+X]` at **+0x18** (rel32 at +0x1B, next IP +0x1F), resolves to 0x2a06e68 |
| actor_erase | 57 tokens (the doc's "29" is the minimum prefix) | 1 (0xc03ea8) | 29 | `mov rax,[rip+X]` at **+0x14** (rel32 at +0x17, next IP +0x1B), resolves to 0x2a06e68 |

- No base-relocation entries fall inside either span. The only wildcards are the RIP-relative disp32 bytes, and
  those are exactly the bytes that change between builds.
- `imul ...,0x66C`, `+0x34` and `+0x4C` / `+6 & 1` are kept fixed, so a layout change fails closed. Good.
- Both prologues start with a clean 5-byte `mov [rsp+n],rbx`, which MinHook can patch.
- A "body-only" variant (starting at the `mov rax`) is also unique: 0xc040e4 and 0xc03ebc. Keep it as a fallback in
  case another mod has already patched the prologue.

### 11. Threading: UNCERTAIN
- Every path into 0xc040cc is simulation code: unit damage 0xb02f58, unit_update 0xafbe54, the network death
  message 0xb02358, and the AI update 0xbcc888 <- 0xaaf7d0 (callers 0xab0d10, 0xc678fc, 0xc879b0, 0xc67330 look like
  tick drivers).
- No locks are taken in c040cc or its direct callees, and there is no recursion into c040cc.
- Map teardown kills actors through `bce928 -> c03f58` and wipes the arrays with memset (0xbdf008), so actor_died
  does not fire in bulk on unload.
- Which OS thread runs all this cannot be proven statically.

## New findings, ranked
1. **BLOCKER**: squad and platoon are swapped (7). Use actor +0x2E for the squad and the 0x20-element array
   (+0x16/+0x18) for squad counts. Fix the research doc tables, section 6 and ADR-003.
2. **MAJOR**: actor +0x28 is a datum handle (6). Mask it with `& 0xFFFF`.
3. **MAJOR**: `ai_kill` victims bypass actor_died (5). This is good for QUESTIONS #5, but `unit_kill` and the
   0xccfdd4 path still count. Telemetry should log obj+0xF6 & 0x60 to tell them apart.
4. **MAJOR**: Flood infection forms (swarms) never hit c040cc, and c044c8 is ambiguous (2). Decide whether to count
   them via 0xb04564 or exclude the species.
5. **MINOR**: the "spawned" semantics (8). Erase or migration can make a squad un-wipeable.
6. **MINOR**: unit "last encounter/squad" are kept in the unit at obj+0x34C / obj+0x34E (written just before
   c040cc). They are a free cross-check.
7. **MINOR**: a player-credit lead. 0xb02f58 gets the damage record `int* p`:

   | Field | Content |
   |---|---|
   | p[3] | owner player index (looked up in the players table 0x1c40480) |
   | p[4] | owner object |
   | *p | damage effect tag |

   It calls 0xbce3ec(unit, p[4], ...) for AI death notification and 0xb03e10 for kill credit. For delayed (feign)
   deaths, unit_update replays 0xbce3ec from obj+0x41C/+0x420/+0x424. obj+0x424 = last damage-owner object (H).
8. **MINOR**: the doc's "unit +0x70*4" is relative to obj+0x34. The absolute offsets are obj+0x1F4 (actor) and
   obj+0x1FC (swarm actor).

## Suggestions for the Phase 4 telemetry hook
- Hook **0xc040cc** and **0xc03ea8** as the ADR says, but keep a thread-local **depth counter** for the erase guard,
  not a bool.
- In the actor_died detour, before calling the original, read under `__try`:

  | Value | Read |
  |---|---|
  | actor handle | `h & 0xFFFF` -> element |
  | `enc` | `(u32 @+0x28) & 0xFFFF` |
  | `squad` | `s16 @+0x2E` |
  | `platoon` | `s16 @+0x30` |
  | variant | `+0x4C` |
  | flags | `+6` |
  | unit handle | `+0x10` |
  | unit kill flags | `obj+0xF6` (0x20/0x40) |
  | killer candidate | `obj+0x424` |
  | thread | `GetCurrentThreadId()` |

  After the original returns, read the squad record (0x20 array) +0x16/+0x18 and the encounter +0x18/+0x28.
- Also log (read-only, log only):
  - every 0xb04564 call with `param_2` and obj+0x1FC, to measure swarm deaths and feign deaths;
  - 0xc03f58 entries (`ai_kill`), to confirm finding 5 at runtime.
- Log the map name and a per-map-load generation number with each event, and drop queued events when a map loads.
- Mark these as R in the doc: co-op client behaviour (0xb04990), vehicle-driver deaths, and Flood reanimation
  (feign path). Telemetry should show one death per actor.
