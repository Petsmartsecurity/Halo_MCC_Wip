# QA 8.H2.4: static RE of the Halo 2 kill path (commit 90cb770)

Reviewer: QA subagent, 2026-11-22. Scope: `docs/research/h2-kill-path.md`, `.claude/skills/halo2-expert/{SKILL,LESSONS}.md`.
Method: I re-ran the queries myself and did not take the doc's word for anything. `tools/shared/ghidra_query.ps1 -Name halo2 -Program halo2.dll`
(Decompile + XrefsTo, `-noanalysis -readOnly`) against `re-projects/halo2`. I rescanned all 16 signatures with `tools/shared/sigscan.py`
and read raw bytes of `halo2.dll` (open `rb` only) to check call-site register setup and pointer tables. Nothing was written
to the install, the research doc or the code.
Note for re-runs: pass `-ScriptArgs` as a quoted string from inside PowerShell (`& ./tools/shared/ghidra_query.ps1 ... -ScriptArgs '624b20,...'`).
`powershell -File ... -ScriptArgs 0x624b20,...` turns the args into decimal numbers and silently returns "0 functions".

**Counts: Blocker 0 · Major 6 · Minor 6 · Nit 3.**

The main design holds: hook `actor_died` 0x624b20 and decide kill vs erase by "inside `unit_die` 0x8f6a90". All 16 signatures are
unique at their target RVA. The struct writes the doc cites are real. The problems are the claims about scripted kills and the kill
flag, the completeness of the erase and spawn path lists, and the step from character handle to `actors.json`.

## What re-verified (no finding)
- XrefsTo 0x624b20: `0x611200 0x618cc0 0x618f50 0x6248f0 0x625120(x2: @0x62540c, @0x625497) 0x6570d0 0x8f6a90`. The other data refs
  are .pdata/chained-unwind entries (0xda1a40 holds `20 4b 62 00 3d 4b 62 00 ...` = RUNTIME_FUNCTION), not indirect callers.
- `unit_die` 0x8f6a90 callers are only 0x8f5bf0 (damage) and 0x8fb760 (death event). The cited code is exact:
  `if (*(uint*)(unit+0x130) != -1) { unit+0x26e = actor[+0x30]; FUN_180624b20(); unit+0x130 = -1; }`.
- `actor_died` ends in `FUN_180623490(param_1,1)`. Arg in ECX (`44 8B E9` in the prologue). Its first `48 8B 05` at +13 resolves to
  0x1a79298. That is a `.data` pointer in the uninitialised tail (VirtualSize 0x1b9b384 vs raw 0x77000), so it must be
  RIP-resolved at runtime, as the doc says.
- Field writes: `actor+0x54 = character` (0x620a30), `actor+0x38 = *startloc` (0x639c70 tail), `actor+0x30 = (int)(short)squad`
  (0x63a380), `unit+0x3e8 = dst` (0x637b20), and `unit+0x3e8/0x3ec` are used as squad/next in ai_erase 0x618cc0. Migration
  0x619c50 -> 0x625840 / 0x637b20 is confirmed.
- No double fire found on normal paths: `actor_delete` frees the datum, so later erase loops cannot see it. `unit_die` clears
  `+0x130` after the call (but see m1).
- Signatures: 16/16 unique, and each hit RVA equals its target (rescan output below). No imm64 or image-relative SIB disp32 forms
  appear (the REGISTRY known limit). RIP disp32 and rel8/rel32 branches are wildcarded.

## Major

**M1: the unit kill flag `+0x10a & 0x20/0x40` is not script-only, so "& 0x60 = scripted, don't count" would drop real deaths.**
Doc §5 "Scripted vs normal death", §1 bullet 3, §9 #2.
Evidence: XrefsTo 0x8faf30 (`unit_kill`): `0x6a2d80 @0x6a2f5e`, `0x784fe0 @0x784ff4` (script), `0x93bb30 @0x93bc54`.
- 0x93bb30 is a seat-exit routine (velocity added at unit+0x88..0x90, `FUN_18093a490(unit, ..)`), and it calls
  `if (param_3) FUN_1808faf30(param_1)`. Its callers are 0x937540, 0x937610 and 0x936dc0 (H: the boarding/eject paths).
- 0x8fedd0 delayed death: `if (((byte)uVar7 >> 2 & 1) == 0) { unit+0x10a = uVar7 | 0x20; FUN_1808dc760(unit); }` when the
  `unit+0x208` countdown expires. The doc's own §4 lists this setter but never reconciles it with §5.
- Engine callers of 0x624990 (see M2) set 0x20 (0x6258f0, 0x645f90) or 0x40 (0x644990).
Failure scenario: the player board-kills a Ghost or Banshee driver, or an AI unit dies through the 0x208 delayed-death timer.
`actor_died` fires inside `unit_die` with `0x20` set, the "scripted" rule discards it, and a real kill goes uncounted.
CE ADR-003 used the same rule, but these engine setters are not shown to exist in CE.
Fix: make the scripted decision positively. Detour the script evaluators 0x784fe0/0x785010 (or 0x8faf30 with return address
0x784ff4) and record the unit handle as script-killed. Keep `& 0x60` only as telemetry. Add R item: log `unit+0x10a` for
boarding kills and delayed deaths.

**M2: "ai_kill never reaches actor_died" (stated V in §1, §5 and SKILL.md "Verified") is false whenever `skip_detach=1`.**
0x624990: `if ((param_3 == '\0') && (FUN_180623490(param_1,1), ...))`. With param_3 != 0 the actor is NOT deleted. Only the unit
is flagged and marked for update, so the unit later dies through 0x8fb760 -> `unit_die` -> `actor_died`.
Call-site bytes (raw read):
- ai_kill 0x618c40: `3B 0D .. 41 0F 94 C0 33 D2 E8`, so `r8b = (actor == current actor 0xe238c0)`. The doc's own §2 says this.
- 0x6258f0 @0x62600c (the per-tick actor update): `41 B0 01 33 D2 ... E8`, so (actor, 0, 1). Condition:
  `actor+0x229 && actor+0x22c countdown <= 0 && FUN_1806eef70(0x1f) && FUN_1806efdf0(unit tag)` (H: a skull or feature-gated timed self-kill;
  0x6eef70 is also called with 4 and 9 in `actor_died`'s drop code).
- 0x645f90 @0x6460bb: `41 B0 01 33 D2 8B CD E8`, so (actor, 0, 1). The caller is 0x647740 (7 callers, U).
- 0x644990 @0x644d77: `41 B0 01 41 8B CC 41 0F B6 D0 E8`, so (actor, silent=1, skip=1). It is referenced only from the `.data` table
  0xe6c5a8 (H: a behaviour/action table). It also creates a new actor (calls 0x621ab0), so it looks like a transform.
- 0x613950 ("*** AI Reset ***" string) @0x6139f8: `45 33 C0 33 D2 E8`, so (actor, 0, 0). AI reset kills every actor without
  `actor_died`. This caller is undocumented.
Failure scenario: an implementer relies on "ai_kill victims are actor-less", so the hook never sees them. In fact `ai_kill` on
the currently updating actor, and three engine paths, reach `actor_died` inside `unit_die`. They are classified only by the M1 flag
rule, which is itself unsound.
Fix: correct §1/§5 and SKILL.md. List all six callers of 0x624990 with their (silent, skip) values. Mark 0x6258f0/0x645f90/0x644990 R.

**M3: the erase-path list is incomplete. 0x625120 calls `actor_died` twice outside `unit_die`, and the "CE-style" alternative would misclassify those calls.**
Doc §1 bullet 2, §5 erase line, SKILL.md. 0x625120 appears in the §5 XrefsTo excerpt but in none of the lists.
- @0x625497: `if (actor+0xd != 0) { FUN_180624b20(actor); FUN_1808d4d10(unit) | FUN_180662580(swarm) }`.
  `actor+0xd` is set by ai_erase 0x618cc0: `if ((int)local_40 == DAT_180e238c0) *(lVar4 + 0xd) = 1;`. So ai_erase of the
  currently updating actor (for example, an actor's own command script erasing its squad) is deferred to the next tick.
- @0x62540c: a swarm actor (`+7 != 0`) whose swarm `+0x1c == -1` is cleaned up through `actor_died`.
Failure scenario: the doc offers "count depth in the five erase callers" as an alternative. Under that scheme, a deferred
ai_erase runs at depth 0 and is reported as a KILL. The `unit_die` guard is safe here, but only by luck of design.
Fix: list 7 call paths (0x625120 x2). State that only the `unit_die` guard is acceptable, or add 0x625120 to the depth set.

**M4: capturing origin at `squad_spawn_actor` 0x639c70 misses every actor created outside `squad_place`.**
Doc §6 "Consequence", §7, SKILL.md. 0x639c70 has one caller (0x637000). But actor creation 0x621ab0 / 0x6210a0 has other callers:
- 0x6210a0 <- 0x618360 <- eval 0x7862e0 = **`ai_attach`**; 0x618450 <- 0x786310 = **`ai_attach_units`** (names resolved from the
  script table at .rdata 0xb22850 / 0xb228b0); 0x606f50; 0x6224a0 <- 0x664140 (swarm code).
- 0x621ab0 <- 0x622660 (<- unit code 0x92aa60), 0x6644a0 (<- 0x613cc0), 0x644990 (transform, M2).
These actors have no side-table entry, and `actor+0x38` is written only by 0x639c70, so their starting-location name is unset (U on
its value). Failure scenario: a scripted `ai_attach_units` squad, or a transformed or reanimated actor, dies. The `actor_died` lookup
misses, and a squad check or a per-handle dedupe keyed on the side table either drops the kill or mis-attributes it.
Fix: capture at the common sink instead (a post-hook on 0x620a30 or 0x6210a0, plus `squad_attach_actor` 0x63a380 the first time per
handle), or record a "no origin" sentinel explicitly. Document what 0x639c70's R8 (object handle, used with 0x8d6570) and R9 mean.

**M5: the character tag handle `actor+0x54` cannot be mapped to `actors.json` as the data stands.**
§1, §6 "Actor variant", SKILL.md. 0x639c70 passes `*(palette + charIdx*8 + 4)` (the tag datum of the scenario character palette
entry) to 0x621ab0, which stores it at `+0x54` (0x620a30: `*(int*)(actor+0x54) = param_1`). So `+0x54` is a tag datum handle
(salt|tag index). `data/halo2/actors.json` `characters[]` holds `{index (palette), name (tag path), species, team, unit}` and no
datum or tag index. Failure scenario: the CE amendment-2 rule ("count by actor identity in the mission's hostile set") cannot be
evaluated at runtime, because there is no handle -> character/team table, and palette index != tag index. Swapping in the
starting-location name would be unsafe (the doc shows it is non-unique).
Fix: have `enum_actors.py` emit each palette entry's tag datum (and tag index), or the per-map tag index of every `char` tag, and
add a golden test. R: log `+0x54` against `actors.json`. Also note that `+0x54` is the *effective* character (location override,
else squad), which matches `locations[].character`.

**M6: the doc ignores the CE "count ERASE" policy, and its erase paths include engine garbage collection.**
ADR-003 amendment 1 and 2 count hostile `erase` events as kills. phase5.6-qa already flagged "ai_erase burst at a bsp switch counts
every erased actor". H2 erase paths mix the following:
- Script erases: 0x618cc0 and 0x618f50, plus the deferred one in 0x625120.
- Engine cleanup: 0x6570d0 (distance/visibility GC, caller 0x6569d0), and 0x611200 / 0x611510 -> 0x6110d0 / 0x6248f0, which are
  entries of a function table at .rdata 0xb5c648 (`{0x180611200, 8}, {0x180611370}, {0x180611510}` next to 0x8d04f0/0x8d0610
  object jobs). Ghidra XrefsTo shows only .pdata for 0x611200, which hides this.
- Swarm cleanup at 0x625120 @0x62540c.
Failure scenario: H2 inherits "count hostile ERASE" from the CE launcher. Then every Covenant or Flood actor garbage-collected at a
zone switch or by distance becomes a free check.
Fix: report the erase *source* (script vs GC vs swarm) from the hook. Have the launcher decide per source in a new ADR amendment
before H2 counting is built.

## Minor

- **m1: make the `unit_die` guard specific to its own unit, and dedupe by actor handle** (§5 "Recommended guard"). A thread-local bool is
  true for anything that runs inside `unit_die`. That includes nested `unit_die` calls (riders, `FUN_1808fa520`, `FUN_18093b750`,
  the `DAT_1818b9430` callback) and anything those callbacks erase. Better: KILL iff the guard is active AND `actor+0x18 ==` the
  `unit_die` param_1 (use a stack of unit handles, not a bool). `unit+0x130` is cleared only after `actor_died` returns, so keep the
  per-handle dedupe from ADR-003 amendment 2. Failure: an erase triggered inside a vehicle's `unit_die` is reported as a KILL.
- **m2: `actor+0x30` can be -1 at death.** 0x625120 detaches an actor whose `+0x3e` (BSP) no longer matches:
  `actor+0x34 = actor+0x30; FUN_18063a5a0(actor,0)`. `actor_migrate` 0x625840 defers when `FUN_180622d10` fails (`actor+0x34 = dst`,
  no attach). The doc calls `+0x34` "transient" and does not cover these writers. Failure: the H2 analogue of CE enc/sq = -1, where
  squad-keyed logic drops the death. Use `+0x34` as a fallback and log both.
- **m3: two signatures are prologue-only with no wildcards** (`unit_die` 0x8f6a90 wild=0, `squad_spawn_actor` 0x639c70 wild=0; others are
  40-token prologue cuts). The gate proves "exactly one hit", not "the right function". After an update that changes these frames,
  another function with the same save order and frame size could match uniquely and be hooked silently. Anchor them on body
  features: for `unit_die`, the `imul ..,0x8a0` followed by the `+0x26e` store; for spawn, the `imul 0x74` / `imul 0x64`. Or add a
  post-match check that the matched function contains the `call actor_died` rel32 (0x8f6baf).
- **m4: confidence labels disagree.** "runtime squad index = scenario squad index" is V in §1, H in the §4 table and U in §9 #8. Use
  H in all three places.
- **m5: no runtime extraction anchor for the other globals.** Squads 0x1e92340, the object header table 0x18b7398, scenario 0xe6f768
  and the current actor 0xe238c0 are all `.data` BSS pointers (not on disk). The doc gives an anchor only for the actor array.
  Name which signed function and operand index resolves each one (for example `unit_die`'s first `mov rax,[rip]` for 0x18b7398),
  or the hook will hard-code RVAs and fail the `hardcoded-offsets` gate.
- **m6: not traced: an AI unit deleted directly** (`object_destroy`, vehicle cleanup) while its actor is alive. `actor_died` has no
  object-delete caller, so what happens to the actor (silent `actor_delete(…,0)` via 0x618580/0x6185d0/0x606f50?) is U. Add it to §9.

## Nit
- n1: the §7 table truncates tokens mid-byte (`2..`, `4..`, `5...`). Show whole tokens or "(see §10)" only.
- n2: §6 spawn args list CX/DX only. The function is `(ushort squad, short loc, int obj /*R8*/, char flag /*R9*/)` and returns
  `0xffffffff` on failure; the hook must handle a -1 return.
- n3: the SKILL.md heading says "Verified" but contains the M2 error and the incomplete erase list. Mark the scripted-kill and
  erase-path bullets H until fixed.

## Signature rescan (`python sigscan.scan` over every line of the doc's §10 block)
```
actor_died 0x624b20 73 ['0x624b20'] OK wild=5      actor_delete 0x623490 72 ['0x623490'] OK wild=5
unit_die 0x8f6a90 40 ['0x8f6a90'] OK wild=0        squad_spawn_actor 0x639c70 40 ['0x639c70'] OK wild=0
actor_create 0x6210a0 40 ['0x6210a0'] OK wild=5    squad_place 0x637000 40 ['0x637000'] OK wild=4
actor_migrate 0x625840 54 ['0x625840'] OK wild=10  squad_attach_actor 0x63a380 40 ['0x63a380'] OK wild=8
squad_detach_actor 0x63a5a0 68 ['0x63a5a0'] OK wild=18  ai_erase_impl 0x618cc0 40 ['0x618cc0'] OK wild=5
ai_erase_all_impl 0x618f50 40 ['0x618f50'] OK wild=13   actor_erase_one 0x6248f0 55 ['0x6248f0'] OK wild=6
ai_kill_actor 0x624990 75 ['0x624990'] OK wild=14  game_won_impl 0x6a7ad0 40 ['0x6a7ad0'] OK wild=18
squad_recount 0x639800 40 ['0x639800'] OK wild=12  unit_death_event 0x8fb760 40 ['0x8fb760'] OK wild=4
```

## Queries run (all `-noanalysis -readOnly`)
- XrefsTo: 624b20, 623490, 8f6a90, 624990, 639c70, 625840, 6248f0, 618cc0, 618f50, 611200, 6570d0, 621ab0, 6210a0, 620a30, 8faf30,
  8fafd0, 637000, 618360, 618450, 622660, 6644a0, 6224a0, 644990.
- Decompile: 624b20, 8f6a90, 625120, 624990, 6258f0, 613950, 644990, 645f90 | 6248f0, 6110d0, 611510, 611200, 6570d0, 639c70, 618cc0,
  6fa240, 647740 | 8fedd0, 8faf30, 8fb760, 8dc760, 618c00 | 6a2d80, 93bb30, 8f5bf0 | 622660, 6644a0, 618360, 618450, 6224a0 |
  619c50, 637b20, 625840, 63a380, 620a30.
- Raw reads of halo2.dll: call-site bytes at 0x618c28, 0x618c88, 0x625ff8, 0x6460a0, 0x644d60, 0x6139e0; unwind data at 0xda1a40;
  RIP targets at 0x624b20+13, 0x623490+28, 0x624990+8, 0x6248f0+15; absolute pointers to 0x611200 (.rdata 0xb5c648) and 0x644990
  (.data 0xe6c5a8); script-table names for 0x7862e0, 0x786310, 0x786500, 0x786560, 0x784fe0, 0x785010.
