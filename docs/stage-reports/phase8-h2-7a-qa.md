# QA 8.H2.7a: Halo 2 base hooks (docs/research/h2-base-hooks.md, phase8-h2-7a-base-hooks.md)

Reviewer: QA subagent, 2026-11-22. Method: own Ghidra queries on `re-projects/halo2` (`-noanalysis -readOnly`, one process at a time; own script
`Q.java` in the scratchpad = decompile + xrefs + bytes, because `Decompile.java` aborts on imports), raw byte reads of `halo2.dll`
(sha256 de65b4f4...f171946, 15,807,960 B, open `rb`), a rescan of every signature with `tools/shared/sigscan.py`, and a rel32/qword-pointer scan of `.text`/file for
every hook target. No game run. "QD x" below = decompile of RVA x, "QX x" = xrefs. No MCC write, no network, no commit.
Not re-checked: the script-node counts of section 4.3 and the halo1.dll side of 3.3.

**Counts: Blocker 0, Major 5, Minor 8, Nit 5.** Hook targets and all signatures hold. What does not hold is the meaning around them: which loads
reach 0x37080, what `+0xA8` contains, the shell message ids, and the reload story.

## Major

**M1. `game_options+0xA8` is not "a short name": the evidence is from a path that never reaches the load. Filter `\solo\` + "text after the last backslash" (2.2, 2.4, 2.5, doubt 6) must not be built.**
- 0x39ce0 does not store the short name. After formatting it (`%S`, .rdata 0xbe1ae4) it calls `0x6c8dd0(tmp, 0x1a7fe18, 0x104)` @0x3a004; QD 6c8dd0: `swprintf(out, L"%S%s%s%s", base(0xe210d8), dir(0x6c93c0), name, L".map")`,
  dir for index 2 (byte 0xdfb500 = 2) = `h2_maps_win64_dx11\`. That is a file path such as `halo2\h2_maps_win64_dx11\<name>.map` (a `ugc://` name goes through the host instead). It has no `\solo\`, and its last component carries `.map`.
- For stock maps the name in that branch is even empty: @0x39fc7 `call 0x6d3080` (returns the LEGACY id, QD: case 0x1d -> 1, 0x20 -> 0x12d ...), @0x39fce `call 0x6ed9e0`, which compares the INTERNAL index (`3B 41 04` cmp eax,[rcx+4]); no row has internal index 301, so it returns "".
- And the static struct 0x1a7fd70 is not consumed for the load: its only getter 0x38670 is used by 0x6a6510 <- 0x34ad0 (and 0x6ba990), and 0x34ad0 returns before that whenever `DAT_181a22fc8()` != 0; that pointer is 0x38e30 (set in 0x39ce0), which returns 1 or 0x1801 (al=1) always.
- Real chain (V): `0x894550 -> 0x893ed0` builds the options from the session: mode 1 iff session difficulty != -1 (else 2), `+0xA4 = 0x6d3080(map id struct)` (legacy id, so the doc's meaning of +0xA4 is right), `+0xA8` = session string (session+0x49b4), `+0x2BE` = session+0x6bcc (QD 86dee0). Then `main_game_load` @0x894501 (solo) or deferred `0x34e40` (co-op) -> 0x34ed0.
  Engine-driven next mission: 0x35720 (M2) writes `+0xA4 = 0x6d3080(..)`, `+0xA8` = the table's full path (`0x6aec10()+8`, e.g. `scenarios\solo\X\X`). So `+0xA8` has at least three shapes; the session shape is R.
- The engine's own normaliser 0x67d700 takes the last path component AND cuts at `.` (0xbe2478 = ".").
Correction: mission code = cache header name `hdr+0xB0` (verified on disk: 15/15 campaign maps equal the file name). Cross-check with `+0xA4` through the 40-row table (ids confirmed: 705 = 08a, 801 = 07b). Use `+0xA8` for logging only. Filter = `mode == 1` and name in the 15-entry table.

**M2. 0x37080 is not hit by "restart mission" / map reset, and the revert row is wrong (2.4, 2.5, stage report result 1).**
- Map reset: flag 0xe70d7c (set by 0x67a8d0, QX: 0x6a72a0, 0x803dd0, 0x6affd0, 0x87e0a0 case 4, 0x5c2e0) -> per-frame 0x679d50 -> 0x67a8e0 -> **0x34ba0**, which does `game_dispose 0x6a5f00; game_start 0x6a6170(copy of current options) @0x34cb9; 0x6a5db0; 0x6a5de0; 0x678630; 0x6a71c0`. It never calls 0x37080 or 0x35030 (0x35030 only in its failure branch, mainmenu).
  Doc 2.1 lists 0x34ba0 only as "another caller of main_game_load". Scan of `.text` for rel32 targets: 0x37080 has exactly one call (0x3533f); 0x6a6170 exactly two (0x34cb9, 0x37089); no pointer to either.
- Revert to checkpoint: `game_revert` 0x67a960 / 0x67a950 set 0xe70d7d -> 0x679d50 -> **0x6affd0**: restore in memory via 0x76af90 when the checkpoint matches (0x6a6600: same map, mode, difficulty), no 0x35030/0x6a6170; with no valid checkpoint it calls 0x67a8d0 (= map reset). 0x6afa20, cited by the doc, is the by-name core load (flag 0xe70d3b, `"loaded '%s'"`), not revert.
- Resume from an MCC save: 0x35030 -> 0x37080 and then 0x6b03c0 restores the saved state (only if `0x15e40e8` != 0 or 0x7fe920()). So 0x37080 fires, then the state jumps.
- Next mission: 0x356e0 sets 0x1a7cc51 -> 0x34ed0 -> 0x35720 asks the host (`0x38cc0`: host vtable+0x80), sets the session map (0x863010) or 0x1a7cc60 -> 0x35030 -> 0x37080. V for the code; whether MCC answers with a next map is R.
- Main menu: 0x38e30 loads `mainmenu` (mode 3) at session start, so a mode-3 0x37080 (and game_start) precedes each H2 session. Menu "returns" with the host present use `main_game_load(NULL)` or end the thread, no 0x37080. MP: mode 2 through the same 0x893ed0.
- Coverage table to put in the doc: first load / next mission / resume / co-op / rally point (any start goes through 0x893ed0; how a rally point is selected is U): 0x37080 + 0x6a6170. Restart mission / death under Iron / revert without checkpoint: **0x6a6170 only**. Revert: neither.
Correction: primary hook = **`game_start` 0x6a6170** (post-hook; log `_ReturnAddress()`: 0x3708e = load, 0x34cbe = map reset), with 0x37080 kept as telemetry for the success return. Only a 0x37080 success means the load succeeded (0x678630 can still fail after game_start).

**M3. Shell message ids: "3/4 UI actions" (V) and "2 and 0xD identical" (V) are false.**
- QD 3a3c0 case 3 -> `0x87e260(3)`, case 4 -> `0x87e260(4)` (or 0x862710(1) when settings flag byte 0x1a840a1 & 0x40). 0x87e260 sends "game-global-event-type" 3/4; the receiver 0x87e0a0 case 3 -> 0x67a950 (revert), case 4 -> 0x67a8d0 (map reset). Offline variant: DAT_1818a8dec |= 2 / 1 -> 0x87e200 -> the same. So **msg 3 = revert to checkpoint, msg 4 = restart mission**: exactly the markers section 2.4 leaves U.
- 2 vs 0xD: the case body is shared but stores the id in 0xe210ec, which has 16 readers. 0x3cab0 branches on it (2 -> 0x1e8cd25, 0xD -> 0x1e8ce88, with different conditions: 0xD also takes the `0x810520` path) and 0x35030/0x35610/0x396c0/... suppress the end-reason code 0x1e8ce9c when it is 2. They are not identical; do not swap them in the later lock step (CE uses 0xD).
Correction: fix 3.3 and the summary; add msgs 3, 4, 2, 0xD to checklist 8.

**M4. Reload handling: the CE monitor pattern breaks with vendored MinHook; nothing in the doc covers it (checklist 11 only asks).**
- `mcc-ap/HaloAP_DLL/minhook/src/hook.c:406`: EnableHookLL returns MH_ERROR_MEMORY_PROTECT on unmapped memory and leaves `isEnabled`; `MH_RemoveHook` (:685-705) then keeps the entry; a later `MH_CreateHook` at the same base returns MH_ERROR_ALREADY_CREATED (:658). Uninstall has already nulled `g_hookTarget`, so the hooks stay off for the process lifetime when the module returns at the same base.
- A same-base reload between two 2 s polls is invisible to the HMODULE compare. The H2 engine global 0x1e8cfa0 is written by CreateGameEngine (0x54771) and zeroed by slot 0 (0x54671), so it changes per engine object, not per module, and a heap pointer can repeat. With signature hooks on free functions H2 does not need it at all.
Correction: key = (HMODULE, TimeDateStamp/SizeOfImage) AND "first byte of every installed target is still 0xE9" (read under SEH). On mismatch: keep target list, on ALREADY_CREATED call MH_RemoveHook first (only when the module is mapped and the stamp equals), then create. Ignore engine-object changes; do not reinstall everything on them (that is a CE vtable need). Also do not scan for a signature while its hook is installed (its prologue is overwritten; prologue-first sigs then return no match).

**M5. Kill guard and erase tagging can be one hook; the kill-path design (3 to 8 detours) is not needed, and 3 of its 7 erase sources have no signature.**
- Kill-path section 10 has no signature for 0x611200, 0x6570d0, 0x625120 (sources 3, 4, 5, 7).
- All eight calls to actor_died are direct `E8` (rel32 scan of `.text`: 0x6112ed 0x618d45 0x61901b 0x624933 0x62540c 0x625497 0x6572cf 0x8f6baf; no E9, no pointer). So `_ReturnAddress()` in the actor_died detour is an exact source tag, including "inside unit_die for THIS unit" (0x8f6baf passes `unit+0x130`), with no stack of unit handles and no false positive from nested deaths:
  return RVA 0x8f6bb4 = KILL; 0x618d4a ai_erase; 0x619020 ai_erase_all; 0x62549c deferred ai_erase; 0x625411 swarm cleanup; 0x6572d4 GC; 0x624938 via 0x6248f0; 0x6112f2 engine.
  Resolve KILL without hard-coding: `unit_die` signature match + 0x11f must be `E8` rel32 to the actor_died match; kill return = match + 0x124. Other returns: log raw RVA, class = ERASE.
Correction: record this in h2-kill-path 5.4 as the preferred guard (unit_die stack stays a fallback).

## Minor
- **m1.** 4.1 "4x per-player callback(i, map id, difficulty)": @0x6a7b50 is `call 0x30cc0` = `C2 00 00` (ret stub). It is compiled out, so it tells MCC nothing. "cleared only by game_start (V)" is too strong: G is allocated by `0x6afc70("game globals",0,0x18f8)` from the game-state buffer (0x1815a3d70), which checkpoint restore and resume rewrite wholesale. Per game_start still V; after a restore H. 
- **m2.** 4.1 co-op: event 2 (0x87e0a0 @0x87e141) runs game_won on every machine that receives it; per process still one 0x356e0. MP never reaches 0x356e0 (mode 2 branch @0x6a7b81). 0x356e0 has exactly one reference, the tail `E9` @0x6a7b7c, so its `_ReturnAddress()` is 0x7899bd (script) or 0x87e146 (event): log it.
- **m3.** Which source at completion/kill time: header = static BSS (pointer is NULL or 0xe70db8; 0x67bdf0 zeroes the pointer first, 0x6c9dd0 sets it 0 and wipes the header on unload), filled by 0x35b60 BEFORE 0x37080/0x6a6170, so it is the new map at hook entry, not stale. G is stale at entry of 0x37080/0x6a6170 (memcpy happens inside) and valid after. Safest: header name for identity, `G+8 == 1 && G+0x1808` as the filter (null-check G: 0x6a5ec0 sets it 0). Read both on the game thread only; a monitor thread can see a half-written header during load.
  Cache the code at game_start and compare at complete/kill; log on mismatch.
- **m4.** Difficulty: 0x6a5e70 itself does not null-check G. Our read must (G != 0, `G+8 == 1`). Values: settings+0x34 goes through 0x8001c0 which clamps to 0..3 (so range V); the order easy..legendary is H. Say so in section 6; the 0x1a840d4 -> 0x39ce0 provenance is the dead path of M1, the live one is session+0x6bcc.
- **m5.** `FindPatternInModule` (pattern_scan.cpp) returns the FIRST match, so "install only if it matches once" (ADR-004/section 7) cannot be met with it. Needs a count-to-2 variant for H2.
- **m6.** Data-array validation is available and the docs do not use it. QD 67afa0/67b1d0: array header `name[32]`, +0x20 max, +0x24 element size, +0x2C = 0x64407440, +0x48 data offset, +0x50 bit vector; element +0 = salt short. Reader must check +0x2C, +0x24 == 0x8a0, `(h & 0xffff) < +0x20`, element salt == `h >> 16`.
- **m7.** Object body (only if unit fields are logged): 0x8d7000(hdr) = 0x76b320(pool 0x18b7360, hdr+8) = `((pool+0x57) & ~0xF) + off`, 0 if off == -1. Header stride 0xC, table 0x18b7398 (`mov rax,[rip]` at unit_die+0x2b confirmed). Pool anchor = inside 0x8d7000, reached by the call at unit_die+0x57. Not in the docs.
- **m8.** Thread claims: h2a2_main (created in 0x53e90, entry 0x533a0) runs the main loop, but 0x67a220 is also called from 0x520f0 (under a critical section), 0x515e0, 0x50300 and 0x67a130, so assume nothing. Detours must be re-entrant (no static buffers; the CE static `buffer[64]` pattern must not be copied).

## Nit
- n1. "13 signatures" (1.6, stage report): the list has 14 lines.
- n2. 4.1: 0x6a7b15 is the disp32 of a load (`0F B6 8B 18 18 00 00` @0x6a7b12), not a store.
- n3. 0x37080 prologue: MinHook moves `40 53 48 83 EC 20` (6 B), the call is not relocated. Same conclusion.
- n4. 3.2: inner vtables have 11 slots (slot 11 of 0xbe3300 / 0xbe1c00 is not a code pointer), so wrapper slots 11+ are another table.
- n5. 3.3 "byte-for-byte the same switch": not shown (halo1 uses object fields, halo2 globals); say "same cases".

## Verified as claimed
- Signatures: 14/14 base + 16/16 kill-path hit exactly once at the target RVA, whole tokens, start at the Ghidra function entry. No hook target has a branch or reference into its bytes 1..19 (exception: 0x6f5310 +0x10 loop head, outside the 5 patched bytes).
  First-instruction lengths: 37080 6 B, 6a6170 5, 356e0 11 (RIP disp + imm8, HDE handles it), 3a2d0 5, 6f5280 6, 35030 5, 624b20 6 (40 56/41 54/41 55), 8f6a90 7, 618cc0 9 (Jcc rel32, MinHook converts). None is a thunk or folded function; callers single-purpose (0x6f5280: one call @0x7898e5).
- RIP anchors decoded from bytes: 0x6c9981 `48 8B 1D C8 B1 F1 00` -> 0x15e4b50; 0x6a5e70 `48 8B 05 01 AC 7D 00` -> 0xe80a78; 0x6ed9e6/0x6ed9ed -> 0xb16d40/0xb16980; 0x624b2d `48 8B 05 64 47 45 01` -> 0x1a79298.
- Engine wrapper: CreateGameEngine 0x54730, one scan hit 0x54771 -> 0x1e8cfa0; vtable 0xbe3480 slots 0..10 and both inner vtables as listed; 0x54630 is the 17-byte forwarder. 0x3a2d0 switch and pump as described except M3. Both callers of 0x3a2d0 are tail `E9` (0x3ae15, 0x5404f).
  Read-only detour on 0x3a2d0 is safe: 5-byte prologue, no engine lock held, lock-free list. Do not read ctx except for ids 0x10/0x11/0x13 (8 B) and 0x12 (16 B). 0x3ae20 also safe (strdup in original; log with a bounded copy).
- Chapter 0x6f5280: `ushort` in CX (`movzx ecx,word[rax]` @0x7898e2, `movzx edi,cx`), one caller. State is in the checkpointed "cinematic globals", so a revert can replay a title: dedupe by (mission, index).

## Recommended minimal set, first observe-only build
| Hook | Read | Guard |
|---|---|---|
| game_start 0x6a6170 (post) | `_ReturnAddress`, opts mode/+0xA4/+0x2BE/+0xA8 (log), header name | opts non-null; SEH around reads only |
| game_start_for_map 0x37080 (telemetry) | return value | never wrap the original call in `__try` |
| level_complete_notify 0x356e0 (pre) | `_ReturnAddress`, header name, G+8/+0xac/+0x2c6 | G null check |
| cinematic_set_title_impl 0x6f5280 | CX | none |
| shell_message 0x3a2d0 | msg id, thread id | no ctx deref for other ids |
| actor_died 0x624b20 (pre, then original) | `_ReturnAddress`, actor +0x18 +0x24 +0x30 +0x34 +0x38 +0x54 +7 +0xd | m6 checks + SEH, read before the original |

Leave out of build 1: unit_die (5 args, the last on the stack; safe to detour but made redundant by M5), actor_create 0x6210a0 (5 args; returns -1 after an internal actor_delete, so use the return value only), squad_attach_actor 0x63a380 (safe, 3 args; fires on migrate too, callers 0x6210a0 0x6101f0 0x61b0c0 0x625840), all erase-family detours.
Add squad_attach_actor (ECX actor, DX squad, R8B flag; no unit read) in build 2 if origin capture is needed.

## Safe to build on
1. All 14 + 16 signatures and the RIP anchors. 2. Header name (0x15e4b50 anchor, +0xB0) as mission identity. 3. `+0xA4` legacy id, mode at +0, difficulty +0x2BE / G+0x2c6 (0..3).
4. 0x356e0 once per game start in campaign only. 5. 0x6f5280 (CX index). 6. 0x3a2d0 as the host-message tap (3 revert, 4 restart, 0xD/2 quit).
7. actor_died + return address as the kill/erase discriminator. Not safe: `+0xA8` parsing, 0x37080 as the only load event, engine-object keyed reinstall, `FindPatternInModule` uniqueness.
