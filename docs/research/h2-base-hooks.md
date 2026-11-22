# Halo 2 (MCC) base hooks - static RE of halo2.dll for mission load, mission complete, chapter title, shell (step 8.H2.7a)

Binary: `halo2/halo2.dll`, timestamp 2025-08-16 (build in `data/build_fingerprint.json`), image base 0x180000000. All addresses are RVAs.
Ghidra 12.2, project `re-projects/halo2`, `-noanalysis -readOnly` queries only. No game process, no write to the install, no network.
Names (`game_start_for_map`, ...) are ours; the DLL is stripped.
Confidence: **V** = read directly in decompile/disassembly/file bytes (query given), **H** = inferred from code shape, **R** = needs the running
game, **U** = not looked at. Style and tags follow `docs/research/h2-kill-path.md`; the QA lessons of `docs/stage-reports/phase8-h2-4-qa.md`
(no claim beyond the evidence, tabulate callers, quote conditions) were applied.

## QA corrections (2026-11-22, AUTHORITATIVE: where this list and the text below disagree, this list wins)
Source and evidence: `docs/stage-reports/phase8-h2-7a-qa.md`. Targets, signatures and RIP anchors below were all re-verified.
- M1 `game_options+0xA8` has several shapes: log only, never parse or filter on it. Mission code = cache header name `hdr+0xB0`;
  cross-check with `+0xA4` (legacy id). Filter = mode 1 and a name in the 15-map table.
- M2 Primary load hook = `game_start` 0x6a6170 (post). Return address 0x3708e = load, 0x34cbe = map reset (restart mission, revert with no
  checkpoint); 0x37080 sees loads only. A normal checkpoint revert reaches neither.
- M3 Shell messages: 3 = revert to checkpoint, 4 = restart mission. 2 and 0xD are NOT identical (id kept in 0xe210ec, 16 readers).
- M4 Reload: key on module identity plus "target still starts with 0xE9", never on the engine object; handle MH_ERROR_ALREADY_CREATED.
- M5 Kill vs erase = return address of `actor_died`: the call inside `unit_die` (+0x11f, return +0x124) is a kill, the other seven
  direct calls are erases. No stack of unit handles is needed.
- m1 the 4x per-player callback in game_won is compiled out; +0x1818 can be rewritten by a checkpoint restore. m3 G (0xe80a78) is stale
  at entry of game_start / 0x37080, valid after; the header is already the new map at entry. m4 null-check G. m6 validate data arrays
  (+0x2C == 0x64407440, +0x24 element size, +0x20 max, element salt). m8 detours must be re-entrant: no static buffers.

## 0. Query vocabulary (every V below names one of these)
- **QD `<rvas>`** = `powershell -File tools/shared/ghidra_query.ps1 -Name halo2 -Program halo2.dll -ScriptArgs '<rva>[,<rva>]'` (decompile + callees + callers).
  Pass the args as one quoted string. **Decompile.java aborts at the first function that calls an import** (EXTERNAL address, e.g. 0x3ae20, 0x39ce0 callers):
  its `C|` lines are printed but the CALLS/CALLERS and every later function in the list are lost. Query such functions one per call
  (found while writing this doc, see halo2-expert LESSONS 2026-11-22).
- **QX `<rvas>`** = same with `-Script XrefsTo.java` (who references a function or global).
- **QS** = `powershell -File tools/shared/ghidra_sig.ps1 -Binary "<MCC>/halo2/halo2.dll" -Rvas 0x37080,... -Count 32`, then `python -I tools/shared/sigscan.py <dll> "<sig>"`.
- **QP** = read-only Python over the DLL bytes: PE sections/exports, qwords at an RVA, RIP-relative arithmetic (`target = ins_rva + len + disp32`).
  Scratch scripts (not in the repo): `<scratchpad>/re/pe.py`, `s1..s28.py`.
- **QM `<map>`** = read-only `tools/h2/maplib.py` (`H2Map`) on a campaign map: scripts block scnr+0x1B8 (0x28 B), expressions scnr+0x238 (0x14 B),
  string data dataref scnr+0x1B0 `{size, offset from index start}`, cutscene titles scnr+0x1F0 (0x24 B).
- Header offsets used here are the ones already verified for the maps in halo2-expert SKILL.md.
- Scratch Ghidra scripts `Dis.java` / `Dec.java` (robust decompile that survives imports) live in the scratchpad; nothing was added to `tools/`.

## 1. Summary (answers 1-7 in one screen)
1. **Mission load.** `game_start_for_map` **0x37080** `bool (game_options* RCX)` is the best single hook: called only by `main_game_load` 0x35030 after the map
   file has been opened and validated (V). `game_options+0` = game mode (1 campaign, 2 multiplayer, 3 menu), `+0xA4` = int MCC legacy map id (1, 101, 105, 301 ... 805, same as
   `Halo2.json` `LegacyMapId`), `+0xA8` = UTF-16 level path/name (260 wchar), `+0x2BE` = campaign difficulty (short). The mission code is the last path component.
   Independent second source: the **cache header of the loaded scenario** is read raw (0x380 B) into a BSS global; `name` at +0xB0 (char[32], e.g. `03a_oldmombasa`) and
   scenario path at +0xD0, pointer in global 0x15e4b50, resolved from the first RIP operand of `cache_file_load_finish` 0x6c9970 (`mov rbx,[rip+x]` at +0x11). No hard-coded RVA.
2. **Mission complete.** `game_won` script eval 0x7899b0 -> `game_won_impl` 0x6a7ad0 (called by the script evaluator and by a replicated "game-global-event" handler 0x87e0a0,
   so it can run more than once per level). The payload runs exactly once per `game_start` (flag `globals+0x1818`, V) and ends in `level_complete_notify` **0x356e0**,
   whose only caller is 0x6a7ad0. All 15 campaign maps call `game_won` (table in 2.4); no map uses `game_lost`; no other script function ends a level.
3. **Engine object.** The CE technique **does** find a global (0x1e8cfa0, V by emulating the exact scan on the file bytes) but H2's `CreateGameEngine` builds a 0x40-byte
   **forwarding wrapper** (vtable 0xbe3480) whose slots tail-call a lazily created inner engine at `wrapper+0x28`. Slot 3 and slot 9 still mean the same as in halo1.dll
   (shell message queue push; string command push), but the real functions are **0x3a2d0** `(int msg ECX, void* ctx RDX)` and **0x3ae20** `(this RCX, const char* RDX)`,
   free functions reachable by signature. Message ids: same pump, 0 pause, 1 resume, 2 and 0xD both set the exit flag.
4. **Chapter title.** `cinematic_set_title` eval 0x7898d0 -> `cinematic_set_title_impl` **0x6f5280** `void (ushort title_index CX)`. The index is the index into the scenario
   "Cutscene Titles" block (scnr+0x1F0): V for all 15 maps (argument values match the block order). `cinematic_set_title_delayed` (0x6f5310) exists but **no campaign map uses it**.
5. **Difficulty.** `*(short*)(*(0xe80a78) + 0x2c6)` (`game_difficulty_get_real_impl` 0x6a5e70 reads it; the globals block holds a copy of the `game_options`, so it equals
   `game_options+0x2BE`). Value meaning 0..3 = easy..legendary is H (default 1 = normal in `game_options_new` 0x6a69a0). R to confirm.
6. **Signatures.** 13 signatures, all unique at the target RVA (section 7). Calling convention, size and thread notes in section 7.
7. **Runtime checklist** for the observe-only build: section 9.

## 2. Mission load

### 2.1 The call chain (V)
```
MCC -> engine slot 2 (inner 0x53e90): memcpy(settings 0x2bf30 B -> 0x1a840a0) [0x39ce0]; CreateThread("h2a2_main", 0x533a0); thread "initial_loading_screen"
h2a2_main (game thread) ... main loop 0x67a220 -> 0x34ed0 / 0x34ba0 / ... -> main_game_load(game_options*) 0x35030
main_game_load 0x35030(opts):
    0x35b60(opts)   open the map file: wide opts+0xa8 -> UTF-8 -> 0x678090 -> 0x6c9900 -> 0x67bdf0 (header read) -> 0x6c9970 (validate + load tags)
    0x37080(opts)   game_start_for_map: 0x6a6170(opts) game_globals_new, init, start; returns bool
```
Queries: QD 35030 (callees list includes 0x35b60, 0x37080), QD 35b60 (`WideCharToMultiByte(0xfde9, opts+0xa8, ...)`, `0x678090`), QD 678090,6c9900,6c9970,67bdf0, QX 37080 (one caller: 0x35030 @0x3533f), QX 35b60.
Other callers of `main_game_load` (QX 35030): 0x34ba0, 0x34ed0, 0x36e00, 0x6afa20 (saved-game load, prints "loaded '%s'"), 0x38e30, 0x396c0, 0x893ed0, 0x39960 and itself (recursion for the
mainmenu fallback `L"scenarios\\ui\\mainmenu\\mainmenu"`, V in 0x35030/0x34ba0/0x36e00/0x38e30). `main_game_load(NULL)` also exists (0x396c0, 0x39960, 0x34ed0).

### 2.2 `game_options` fields we need (offsets from the struct start; the struct is 0x1800 bytes)
| Off | Field | Evidence |
|---|---|---|
| +0x00 | int game mode: 1 campaign, 2 multiplayer, 3 menu/UI shell | V: `game_options_new` 0x6a69a0 writes `*p = 1`; 0x35030/0x34ba0 force 3 for the mainmenu options; 0x35030 branches on 1/2/3. QD 6a69a0,35030 |
| +0xA4 | int MCC legacy map id (1, 101, 105, 301, 305, 401, 405, 501, 505, 601, 605, 701, 705, 801, 805) | V: 0x39ce0 stores `0x6ed9b0(settings+0x10)` at 0x1a7fe14 = struct 0x1a7fd70 + 0xa4; 0x6ed9b0 returns field +0 of the table below. QD 39ce0,6ed9b0 |
| +0xA8 | UTF-16 level path or name, 260 wchar | V: 0x35b60 feeds it to `WideCharToMultiByte`; 0x39ce0 writes 0x1a7fe18 = struct + 0xa8 from `0x6ed9e0(idx)` (short name); the menu literal is a full path. QD 35b60,39ce0 |
| +0x2BE | short campaign difficulty | H: `game_options_new` sets it to 1; 0x39ce0 copies a settings short into it; globals+0x2c6 (= +0x2BE + 8) is what `game_difficulty_get_real_impl` returns (V, section 6). Value meaning R |
Mission code = text after the last `\` of +0xA8 (0x6ed9e0 does the same with `strrchr(path,'\\')+1`, V: QD 73d640).
**Map table (V, QP)**: `.rdata` 0xb16980..0xb16d40, 40 entries x 0x18 B `{u32 legacy map id, u32 internal index, char* path (scenarios\...), char* other}`. Campaign rows:
index 29 00a id 1 | 30 01a 101 | 31 01b 105 | 32 03a 301 | 33 03b 305 | 34 04a 401 | 35 04b 405 | 36 05a 501 | 37 05b 505 | 38 06a 601 | 39 06b 605 | 40 07a 701 | 41 08a 705 | 42 07b 801 | 43 08b 805.
The ids and the 07a/08a/07b/08b order equal `data/BuiltInData/Halo2.json` (`CampaignMaps`). The table is reachable from `map_idx_to_name` 0x6ed9e0 by its two `lea` operands
(`lea rdx,[end]` at +6, `lea rcx,[start]` at +0xd), so no RVA need be hard-coded.

### 2.3 Cache header global: a readable current-map-name field (V code, R content)
- `0x67bdf0(path, &out, ..)` reads **0x380 bytes of the .map file unchanged** into BSS 0xe70db8 (`FUN_180736db0(handle, &DAT_180e70db8, 0x380, ...)`), stores `&0xe70db8` in `*out`; its caller `0x6c9900`
  passes `&DAT_1815e4b50`, so **global 0x15e4b50 = pointer to the current scenario cache header**. `0x6c9970` (`cache_file_load_finish`, no args, returns bool) then checks `[0]=='head'` (bytes `64 61 65 68`),
  `[0xdf]=='toof'`, version `[1]==13`, and sets the scenario tag pointers 0xe6f768 / 0xe6f790. `0x67bd10` zeroes the header on unload. QD 67bdf0,6c9900,6c9970,67bd10; QX 15e4b50.
- On disk, `+0xB0` (char[32]) is the map name and `+0xD0` (char[256]) the scenario path for **all 15 campaign maps and all MP maps** (V, QP over `h2_maps_win64_dx11/*.map`: e.g.
  `03a_oldmombasa` / `scenarios\solo\03a_oldmombasa\03a_oldmombasa`; `mainmenu`, `shared`, `single_player_shared` too). Shared and mainmenu headers use other globals (0xe714e0, 0xe71868, 0xe71158, V in 0x67cce0).
- **RIP anchor (V, QP)**: `cache_file_load_finish` 0x6c9970 starts `push rbp; push rdi; sub rsp,0x48; mov [rsp+60h],rbx; lea rcx,[rsp+68h]; mov rbx,[rip+disp32]` and the `mov` at +0x11 resolves to 0x15e4b50.
  Runtime read: `hdr = *(char**)(dll + anchor)`; if `hdr && *(u32*)hdr == 0x68656164` then `name = hdr + 0xB0`. Read inside try/except.
- R: that the header still holds the name while the mission runs (it is memset only on failure/unload), and that the CE-style 2 s monitor loop sees it.

### 2.4 When does it fire (what is V and what needs the game)
| Scenario | Reaches 0x35030 / 0x37080? | Conf. |
|---|---|---|
| New campaign mission from the MCC menu (also initial load of the first mission) | yes: settings -> `main_game_load(opts)` on the game thread | H (the call chain to 0x35030 from the MCC settings struct is not traced end to end; 0x39ce0 writes a static `game_options` at 0x1a7fd70 and other callers build options) , R |
| Main menu / UI shell load | yes, mode 3, path `scenarios\ui\mainmenu\mainmenu` | V (literal), so filter on mode == 1 and `\solo\` |
| Multiplayer map | yes, mode 2 | V (0x35030 `iVar3 == 2` branch) |
| Next mission after `game_won` | `0x34ed0` sees `DAT_181a7cc51` (set by 0x356e0) and either calls `main_game_load(&0x1a7cc60)` or hands control to the host; MCC's own mission chain decides | H, R |
| Revert / restart from checkpoint | saved-game load 0x6afa20 calls `main_game_load` only when `0x6a60c0()` (game globals valid) is false; otherwise 0x6a6600 restores state without reloading the map | H, R (revert may NOT fire a load) |
| Restart mission / rally point (insertion point) | not traced | U, R |
| Co-op / split screen | one game instance per machine; not traced | U, R |
Expectation for dedupe: one event per mission start; the launcher must still tolerate repeats (as it does for CE).

### 2.5 Recommendation
Hook `game_start_for_map` 0x37080 (signature section 7): in the detour read `opts` (mode, map id, wide path, difficulty) before calling the original, call the original, then
send `MISSION_LOAD: path='scenarios\solo\<code>\<code>'` only when `mode == 1` and the original returned true. Cross-check the code with the cache header name (2.3) and log both on
mismatch. `game_start` 0x6a6170 (called by 0x37080 and by 0x34ba0) is the alternative if only the post-state is needed.

## 3. Engine object, vtable slots 3 and 9, message ids

### 3.1 The CE technique on halo2.dll (V by emulation)
`CreateGameEngine` = export RVA **0x54730** (V, QP exports). The CE scan (`48 89 /r` with `modrm & 0xC7 == 0x05`, 1024 bytes, last hit wins) finds exactly one hit: `0x54771 mov [rip+d],rax` -> global
**0x1e8cfa0** (QP; halo1.dll gives 0x2e3b8c0). H2's function is tiny: `operator new(0x40)` (0x769f0), vtable 0xbe3480 at `[obj]`, `[obj+8..+0x30]=0`, `*out = obj`, `global = obj`, returns 0x46.
The scan has no stop condition; the following functions at 0x54790.. contain no further `mov [rip],r64` within 1024 B, but a future build could add one: **stop at the first hit** (0x54771 is 0x41 bytes in).

### 3.2 It is a forwarding wrapper (V)
Outer object (0x40 B): `+0 vtable`, `+8,+0x10,+0x18,+0x20` = init args stored by slot 1 (0x54550: host callback pointers, `"halo2\\"` base path), `+0x28` = **inner engine** created lazily by `0x544a0(this, id)`:
`id - 0x1d <= 0xe` (internal map index 29..43 = the 15 campaign levels) -> inner A (vtable 0xbe3300, 0x18 B, singleton global 0x1e8cfe0); otherwise inner B (vtable 0xbe1c00, 16 B, global 0x1e8cd28), H that B serves
multiplayer/UI. Outer slots (V, QD 54650,54550,545c0,54680,546c0; QP + Dis for the thunks):
| Slot | Outer fn | What it does |
|---|---|---|
| 0 | 0x54650 | calls inner slot 0, zeroes `+0x28/+0x30` and the global 0x1e8cfa0 (teardown) |
| 1 | 0x54550 | stores 4 init args, base path `halo2\` (CE slot 1 does the same with `halo1\`) |
| 2 | 0x545c0 | `0x544a0(this, settings+0x10)` picks the inner engine, then inner slot 1 (args) and inner slot 2. Inner A slot 2 = 0x53e90: starts thread **"h2a2_main"** (0x533a0) and "initial_loading_screen", `memcpy` of the 0x2bf30-byte settings (0x39ce0) |
| 3 | 0x54630 | **shell message**: `rcx=[rcx+0x28]; if rcx: jmp [[rcx]+0x18]` (no register shuffle, 17 B) |
| 4 | 0x54680 | `0x544a0(this, 0x1f)` then inner slot 4 (0x540e0: reads `game.cfg`, preload flags, allocates the 0x12d0138-byte pregame object) |
| 5 | 0x546c0 | `0x544a0(this, edx)` then inner slot 5 `(u32 map index, u8)` (0x54350: stores index at inner+8, looks up the level, sets flag `pregame+0x12d0130`) |
| 6 | 0x54700 | tail-call inner slot 6 (0x54460: unload, index = -1) |
| 7, 8 | 0x30cc0 | `ret` stubs |
| 9 | 0x54710 | **string command**: `rcx=[rcx+0x28]; jmp [[rcx]+0x48]` (no null test) -> 0x3ae20 |
| 10 | 0x30ce0 | returns 0 |
| 11 | 0x564e0 | scalar-deleting destructor of a base class (vtable 0xbe34f8) |
| 12 | 0x30ca0 | returns 0 |
Slots 13+ run on into another table (13 = ret stub, 14 = 0x54d20 forwarding to `[this+0x10]`'s vtable+0x18); the slot count of the first vtable is U and irrelevant here.
Inner A vtable (0xbe3300): 0 0x54060 (join "h2a2_main" thread), 1 0x53ca0 (stash host, set 3 data callbacks, load mopp.dll / mss64.dll), 2 0x53e90, 3 **0x53ff0**, 4 0x540e0, 5 0x54350, 6 0x54460, 9 **0x3ae20**.

### 3.3 Slot 3 and slot 9 versus halo1.dll (V, QD halo1: 93ce0, 955c0, 938c0, 939d0; QD halo2: 3a2d0, 3ae20, 53ff0 via Dis)
| | halo1.dll | halo2.dll |
|---|---|---|
| slot 3 | 0x93ce0 `(engine, int msg, void* ctx)`: msgs 6/7 special, else pop from free list `engine+0x440`, store msg, copy ctx (0x12 = 16 bytes, 0x13 and 0x10/0x11 = one pointer) and push on `engine+0x430` | **0x3a2d0 `(int msg, void* ctx)`**: byte-for-byte the same switch (6/7 special, 0x10/0x11/0x13 pointer, 0x12 16 B), lists are globals 0x1ab0400 (free) / 0x1ab03f0 (work). Reached only through inner slot 3 (0x53ff0 shuffles `ecx=edx, rdx=r8` and logs msgs 0xE and 5 into a ring) and the other inner engine's 0x3ae10 (QX 3a2d0: callers 0x3ae15, 0x5404f). No internal callers |
| slot 9 | 0x955c0 `(engine, const char*)`: type `0xFFFFFFFF`, flag byte 1, `_strdup`, push | **0x3ae20 `(this, const char*)`** identical; vtable data refs only (QX 3ae20: 0xbe3348, 0xbe1c48) |
| consumer | pump in halo1 (not read here) | pump **0x3a3c0** (V, QD 3a3c0): `default:` with the string flag: `strncmp "MPBOT: "`, else `"HS: "` -> `0x6e17c0(str+4)` (run a HaloScript command line). Strings at 0xbe1b68/0xbe1b5c; same literals exist in halo1.dll (0x17f0948/0x17f0950) |
**Consequence (H, R):** slot 9 is "post a console/HaloScript string" (`HS: ...`), not "load level path"; the CE doc comment calling it level load was a guess. Whether MCC ever calls it in H2 is R
(the CE telemetry shows what it received in CE; the H2 hook should only log it).
Where the pump handles ids (V, QD 3a3c0): **0** pause (`0x6d07d0`, flag 0x1e8cd34=1), **1** resume (flag=0), **2 and 0xD identical**: set exit request `DAT_181e8cd23=1`, record the id in 0xe210ec;
3/4 UI actions, 5 flag 0xe210d4, 8/9 flags, 0xA/0xB host info replies, 0xE host call, 0x10-0x13 profile pointers, 0x15, 0x17, 0x1A. So the CE quit sequence (pause 0, teardown 0xD, resume 1)
maps onto real handlers (H that it quits the mission cleanly: R; it is not used in the observe-only build).

### 3.4 What to hook for "shell command" in H2
Do not walk the engine object. Hook **`shell_message` 0x3a2d0** `(int msg ECX, void* ctx RDX)` by signature (section 7): it sees every host message from both inner engines and needs no vtable read
(so no wait for the engine object). If the CE code is to be reused unchanged, hooking outer `vtable[3]` = 0x54630 also works (same `(this, msg, ctx)` register layout) but the
thunk is 17 bytes and returns early when `+0x28` is null.

## 4. Mission complete

### 4.1 `game_won` end to end (V)
- Script: `game_won` is entry 549 of the script function table (pointer table at 0xe048e8, 899 entries; V QP): eval **0x7899b0** = `{ 0x6a7ad0(); return void }` (QD 7899b0). XrefsTo 0x6a7ad0 (QX): the eval **and 0x87e0a0 @0x87e141**.
  0x87e0a0 is a handler for a "game-global-event" packet (`switch(game-global-event-type)`: 0 -> 0x88b3f0, 1 -> 0x6a71b0(5), **2 -> game_won**, 3, 4, 5, 6, 8; caller 0x88a5a0): H the replicated co-op/network path. So 0x6a7ad0 can be entered by script or by an event.
- `0x6a7ad0` (QD 6a7ad0): `if (0x30ca0()) { print "You won!"; return }` (0x30ca0 is a `return 0` stub in this module, V); `if (globals && globals[+0x1808] (game running)) { was = globals[+0x1818]; globals[+0x1818] = 1;`
  `if (globals[+8] == 1 /*campaign*/) { if (was == 0) { if (globals[+0xac] != -1) { 4x per-player callback(i, map id +0xac, difficulty +0x2c6); 0x67aba0() } 0x356e0(); return } } else if (mode == 2 && !globals[+0x1810]) {...} }`.
  So in a campaign the **payload runs once**: a second call sees `was != 0` and does nothing. The flag is cleared only by `game_start` 0x6a6170 (V: the store to `+0x1818` at 0x6a6214 sits in 0x6a6170; the other two stores, 0x6a7b15/0x6a7b1b, are in `game_won` itself; QP instruction-bytes scan `18 18 00 00`).
- `0x356e0` `level_complete_notify` (QD 356e0, QX 356e0 = only caller 0x6a7ad0 @0x6a7b7c): `DAT_181a7cc51 = 1` (consumed by the main loop 0x34ed0, which runs `0x370e0(8)` and clears it);
  `0x6bb8b0()` (calls the host interface object returned by 0x385f0: host vtable +0x18 with 2, UI object vtable +0x488 and +0x470); then `(*DAT_180e80a58)()` = internal 0x60a20 (UI cleanup, V from 0x69730's store).
  **How MCC learns the level is done is H**: the host calls inside 0x6bb8b0 are the candidate (not identified by name). CE's trick (intercept the next shell message and replace it by pause/0xD/resume) is R for H2.
- **Fires exactly once?** Per `game_start`, yes by the flag (V). The function entry may be called repeatedly (06b has several call sites, scripts may loop): hook 0x356e0 for a once-only event, or hook 0x6a7ad0 and read `globals+0x1818` before the original (not recommended: needs the globals anchor). R: one event per mission in play.

### 4.2 Reading the mission at completion time
At `game_won` the game globals hold a copy of `game_options` (`game_start` 0x6a6170: `memcpy(globals+8, opts, 0x1800)`, V QD 6a6170): map id `*(int*)(G+0xac)`, wide path `G+0xb0`, difficulty `*(short*)(G+0x2c6)`, mode `*(int*)(G+8)`.
`G = *(0xe80a78)`, resolved from the first RIP operand of `game_difficulty_get_real_impl` 0x6a5e70 (`mov rax,[rip+d]` at +0, V QP = 0xe80a78). The header name (2.3) works too and is simpler (ASCII).

### 4.3 Do all 15 missions call `game_won`; does any mission end without it? (V, QM, `h2_script_scan.json`)
Method: for each map, read the script expression nodes (type 0x14 B; function-call nodes have value type `function_name` 2 and carry the callee name as an offset into the script string data), walked the tree of every script root (group nodes: first child in the value field, siblings via next),
counted call nodes by name. Sanity: shared library scripts show the same call sets in all maps (`cinematic_skip_stop` -> `game_revert`, `end_segment` -> `map_reset`). Function indexes were not used, the names were.
| Map | scripts | game_won nodes (raw/reachable) | game_won called from (script, type) |
|---|---|---|---|
| 00a_introduction | 165 | 1/1 | `(fade_out` (startup; the name reads that way in the string data) |
| 01a_tutorial | 77 | 2/2 | mission_01a (startup) |
| 01b_spacestation | 420 | 1/1 | mission_spacestation (startup) |
| 03a_oldmombasa | 420 | 1/1 | mission_start (dormant) |
| 03b_newmombasa | 445 | 1/1 | mission_start (dormant) |
| 04a_gasgiant | 423 | 1/1 | arm_02_entry_win (dormant) |
| 04b_floodlab | 401 | 1/1 | hangar_secondtime_start (dormant) |
| 05a_deltaapproach | 380 | 1/1 | tower1_start (dormant) |
| 05b_deltatowers | 328 | 2/2 | temple_center_start, temple_entry_retreat (dormant; two alternative endings, both woken by script references) |
| 06a_sentinelwalls | 398 | 1/1 | you_win (dormant) |
| 06b_floodzone | 306 | 7/7 | mission_floodzone (dormant) + 6 static `tele_*` scripts that **no node references** (dead or console-only, V) |
| 07a_highcharity | 459 | 1/1 | sc_maus_exit (dormant) |
| 07b_forerunnership | 258 | 1/1 | mission_start (dormant) |
| 08a_deltacliffs | 236 | 1/1 | mission_start (dormant) |
| 08b_deltacontrol | 552 | 2/2 | mission_start (dormant) and x09 (static, called from cinematic_epilogue) |
Result: every campaign map contains a reachable `game_won`; `game_lost` has 0 uses in all 15; `game_revert` (1, in `cinematic_skip_stop`) and `map_reset` (1 in `end_segment`; 06a has a second one in `tele_insertion`) are not level ends.
`map_reset` eval is 0x6f9e90 = `mov ecx,edx; xor edx,edx; jmp 0x6f9f50` (the shared "unsupported function, return void" stub that dozens of script functions use, V QP/Dis), so it ends nothing in MCC.
`game_save_and_quit` is also 0x6f9e90 and unused. **No map ends without `game_won`** by script. What is not covered (U): an engine-driven end (all players dead is `game_lost` territory, not a completion), the host forcing the next level, and
whether the in-game final cutscene of 08b ends through `x09` or `mission_start` (both call it, either way one payload).
Fail path for contrast: `game_lost` eval 0x7899d0 -> 0x6a6470, `game_revert` eval 0x789a00 -> 0x67a960 sets two revert-request flags (0xe70d7d, 0xe70d82); the consumer was not traced (U).

## 5. Chapter title
- `cinematic_set_title` is entry 543 of the function table; eval **0x7898d0** `{ args = 0x6f9e60(); 0x6f5280(*(short*)args); return void }` (QD 7898d0,6f9e60). `cinematic_set_title_delayed` entry 544, eval 0x789900 -> `0x6f5310(short idx, int ticks)`.
  QX 6f5280: the **only** caller is 0x7898d0; QX 6f5310: only 0x789900.
- `cinematic_set_title_impl` **0x6f5280** `void (ushort index CX)` (QD 6f5280, 141 B): `if ((cb != 0 && cb()) || state == 0 || state[+10] == 0) { find first of 4 slots at state+0xe+4*i with value -1; slot = index; timer(+0x10) = -0x706710(0) }`.
  So a title is queued unless `state[+10] != 0` and no callback overrides, i.e. **the function can be entered without the title being shown** (R: the CE hook also fires on call).
- **Title index** = index into the scenario "Cutscene Titles" block (scnr+0x1F0, 0x24 B, name stringId at +0): V (QM): the `cutscene_title` (0x10) argument node of every `cinematic_set_title` call holds the index and its name; table:
  00a: cinematic_title0, cinematic_title1 | 01a: title_1 | 01b: title_1st, title_bay2, title_dck, title_gun, (title_gun_alt never called) | 03a: title0..2 | 03b: title0_normal, title0_heroic, title0_legendary (3 calls selected by difficulty, so only one fires), title1, title2 |
  04a: title_1, title_2 | 04b, 05a: title_1..3 | 05b: title_1, title_2, title_2alt, title_3 | 06a: title_1..3, cinematic_title0 (index 3, call node 971 early in the map) | 06b, 07a, 07b: title_1..4 | 08a, 08b: title0..2.
  Calls per map equal block size except 01b (4 calls, 5 titles); no `cinematic_set_title_delayed` call exists in any map. For ADR-004 "chapter k": use the **index as sent**, and treat 00a and 06a `cinematic_title0` as non-chapter (cinematic captions, 00a is not in the pool).
- Difference to CE: CE's `CinematicSetTitle(uint16 index, float duration)` is `(index CX, XMM1)`; H2's impl takes the index only (the delayed variant takes ticks). Signature section 7.

## 6. Difficulty (V code, R values)
- `game_difficulty_get_real` eval 0x789030 -> `0x6a5e70`: `if (*(int*)(G+8) == 1) return *(short*)(G+0x2c6); else return 1`. `game_difficulty_get` eval 0x789000 -> `0x6a5e90`: same but `max(1, value)` (easy reads as 1 to scripts).
  `G = *(0xe80a78)` (QD 6a5e70,6a5e90, QX e80a78 lists 57 readers). H2 callers of 0x6a5e70 are AI/unit code (15).
- `G+0x2c6` is `game_options+0x2BE` because `game_start` copies `opts` to `G+8` (V, 2.2). Source of the value: MCC settings short at 0x1a840d4 (`settings+0x34`) copied by 0x39ce0 (V code; H that the MCC value is the difficulty).
- 0..3 = easy, normal, heroic, legendary: H (default 1 in `game_options_new`; 03b script names `title0_normal/_heroic/_legendary`, and the map scripts `difficulty_normal/_heroic/_legendary` at 03a). R: log the value on a known difficulty.
- Telemetry plan (CE step 5.5): read it at `game_start_for_map` (opts+0x2BE) and at `game_won` (G+0x2c6); log both, send the first.

## 7. Hook table, signatures, safety
Signatures: first 64 tokens (or the whole function when shorter) of `tools/shared/ghidra_sig.ps1 -Count 32` output; every operand that carries an address (RIP disp32, rel32 call/jump, imports) is `?`.
Checked with `tools/shared/sigscan.py` logic (`scan(data, sig)` over the whole file): **each hits exactly once and the hit equals the target RVA** (script s23/s25). They are NOT added to any hook-pattern file.
The shorter rows (<= 42 tokens, 0x6a5e70/0x6a5e90/0x6ed9e0) are whole tiny functions; hook author should treat them as anchors only.

| Role | RVA | ABI (x64 MS) | Size | Prologue relocatable? | Thread | Hook? |
|---|---|---|---|---|---|---|
| `game_start_for_map` (mission load, primary) | 0x37080 | `bool(game_options* RCX)` | 87 B | `push rbx; sub rsp,20h; mov rbx,rcx; call` (4+... bytes, call rel32 is relocated by MinHook) yes | game thread (H: "h2a2_main", R) | yes |
| `game_start` (alt) | 0x6a6170 | `void(game_options* RCX)` | 247 B | `mov [rsp+8],rbx` first (5 B) yes | game thread (H) | optional |
| `main_game_load` (telemetry) | 0x35030 | `bool(game_options* RCX)` (NULL allowed) | 1498 B, `__chkstk` | yes; **recursive and re-entrant**: guard with a depth counter | game thread (H) | telemetry only |
| `cache_file_load_finish` (header anchor) | 0x6c9970 | `bool()` | 1055 B | yes | game thread (H) | anchor; optional post-hook |
| `level_complete_notify` (mission complete, primary) | 0x356e0 | `void()` | 51 B | `sub rsp,28h; mov byte [rip+d],1` (RIP-relative within the first 11 B, MinHook patches the displacement) yes | game thread (H) | yes |
| `game_won_impl` (telemetry) | 0x6a7ad0 | `void()` | 241 B | `sub rsp,28h; call rel32` yes | script thread or event handler (H) | telemetry only (many calls) |
| `shell_message` | 0x3a2d0 | `void(int msg ECX, void* ctx RDX)` | 240 B | `mov [rsp+8],rbx` yes | **host/MCC threads** (the engine slot is called by MCC; R which) | yes |
| `shell_string_cmd` | 0x3ae20 | `void(void* this RCX, const char* RDX)` | 85 B | `mov [rsp+8],rbx; push rdi; sub rsp,20h; lea rcx,[rip]` yes (RIP lea relocated) | host threads | log only |
| `cinematic_set_title_impl` (chapter) | 0x6f5280 | `void(ushort idx CX)` | 141 B | `push rdi; sub rsp,20h; mov rax,[rip]` yes | script thread (H) | yes |
| `cinematic_set_title_delayed_impl` | 0x6f5310 | `void(ushort idx CX, int ticks EDX)` | 83 B | yes | script thread | log only (unused in all maps) |
| `game_difficulty_get_real_impl` | 0x6a5e70 | `short()` | 27 B | tiny, **do not hook**: use as `G` anchor | many | anchor |
| `game_difficulty_get_impl` | 0x6a5e90 | `short()` | 42 B | tiny, do not hook | many | none |
| `map_idx_to_name` | 0x6ed9e0 | `const char*(int idx ECX)` | 76 B | tiny | game thread | anchor for the map table |
| `CreateGameEngine` | 0x54730 | `int(void** out RCX)` export | 86 B | export, resolve by name | MCC thread | not needed (info only) |
Rules inherited from ADR-004 and `mcc-ap-expert`: always call the original; `SendAsync` only; wrap every game-memory read in `__try/__except`; install only if the signature matches once, log and turn off that hook otherwise.
All data globals (0x15e4b50 header pointer, 0xe80a78 game globals, 0xb16980 map table, 0x1e8cfa0 engine global) are resolved from the RIP-relative operand of a signed function, never hard-coded:
- header ptr: `mov rbx,[rip+d]` at `cache_file_load_finish`+0x11 (disp at +0x14, next ip +0x18). Verified by arithmetic: 0x15e4b50.
- game globals: `mov rax,[rip+d]` at `game_difficulty_get_real_impl`+0 (disp at +3, ip +7): 0xe80a78.
- engine global: the single `mov [rip+d],rax` at `CreateGameEngine`+0x41: 0x1e8cfa0.
- map table: two `lea` in `map_idx_to_name` (+6: end, +0xd: start): 0xb16d40, 0xb16980.

Signature lines (`name|rva|tokens|wildcards|hits|signature`):
```
game_start_for_map|0x37080|64|31|['0x37080']|40 53 48 83 EC 20 48 8B D9 E8 ? ? ? ? E8 ? ? ? ? E8 ? ? ? ? E8 ? ? ? ? 48 8B D3 48 8B C8 E8 ? ? ? ? 0F B7 8B B0 02 00 00 E8 ? ? ? ? 84 C0 74 ? E8 ? ? ? ? E8 ? ?
game_start|0x6a6170|64|27|['0x6a6170']|48 89 5C 24 08 48 89 74 24 10 57 48 83 EC 20 48 8B F1 E8 ? ? ? ? 48 83 3D ? ? ? ? 00 74 ? 80 3D ? ? ? ? 00 74 ? E8 ? ? ? ? 84 C0 75 ? FF 15 ? ? ? ? E8 ? ? ? ? 48 8B
main_game_load|0x35030|64|12|['0x35030']|48 89 5C 24 08 48 89 74 24 10 57 B8 30 18 00 00 E8 ? ? ? ? 48 2B E0 48 8B F9 48 85 C9 74 ? 8B 09 8D 41 FF 83 F8 01 76 ? 83 F9 03 75 ? 83 BF 20 0A 00 00 07 75 ? C6 05 ? ? ? ? 01 EB
cache_file_load_finish|0x6c9970|64|9|['0x6c9970']|40 55 57 48 83 EC 48 48 89 5C 24 60 48 8D 4C 24 68 48 8B 1D ? ? ? ? BD FF FF FF FF 48 89 74 24 70 40 32 F6 4C 89 64 24 40 4C 89 74 24 38 E8 ? ? ? ? 81 3B 64 61 65 68 44 8D 75 02 75 ?
level_complete_notify|0x356e0|51|22|['0x356e0']|48 83 EC 28 C6 05 ? ? ? ? 01 E8 ? ? ? ? 48 83 3D ? ? ? ? 00 74 ? E8 ? ? ? ? 84 C0 75 ? 48 83 C4 28 48 FF 25 ? ? ? ? 48 83 C4 28 C3
game_won_impl|0x6a7ad0|64|27|['0x6a7ad0']|48 83 EC 28 E8 ? ? ? ? 84 C0 74 ? 48 8D 0D ? ? ? ? 48 83 C4 28 E9 ? ? ? ? 48 89 5C ? ? 48 8B 1D ? ? ? ? 48 85 DB 0F 84 ? ? ? ? 80 BB 08 18 00 00 00 0F 84 ? ? ? ? 8B
shell_message|0x3a2d0|64|26|['0x3a2d0']|48 89 5C ? ? 57 48 83 EC 20 8D 41 FA 48 8B FA 8B D9 83 F8 01 77 ? E8 ? ? ? ? 84 C0 75 ? 83 FB 06 75 ? 38 05 ? ? ? ? 74 ? E8 ? ? ? ? 80 3D ? ? ? ? 00 0F 85 ? ? ? ? E8
shell_string_cmd|0x3ae20|64|17|['0x3ae20']|48 89 5C 24 08 57 48 83 EC 20 48 8D 0D ? ? ? ? 48 8B FA FF 15 ? ? ? ? 48 8B D8 48 85 C0 74 ? 48 8B CF C7 40 08 FF FF FF FF C6 40 0C 01 FF 15 ? ? ? ? 48 8B D3 48 8D 0D ? ? ? ?
cinematic_set_title_impl|0x6f5280|64|17|['0x6f5280']|40 57 48 83 EC 20 48 8B 05 ? ? ? ? 0F B7 F9 48 85 C0 74 ? FF D0 84 C0 74 ? 48 8B 15 ? ? ? ? EB ? 48 8B 15 ? ? ? ? 48 85 D2 74 ? 80 7A 0A 00 75 ? 48 89 5C 24 30 33 C0 0F 1F 00
cinematic_set_title_delayed_impl|0x6f5310|64|11|['0x6f5310']|40 53 48 83 EC 20 48 8B 15 ? ? ? ? 33 C0 90 48 0F BF D8 66 83 7C 9A 0E FF 74 ? 66 FF C0 66 83 F8 04 7C ? 48 83 C4 20 5B C3 66 83 F8 04 7D ? 0F 28 C1 66 89 4C 9A 0E E8 ? ? ? ? 48 8B
game_difficulty_get_real_impl|0x6a5e70|27|5|['0x6a5e70']|48 8B 05 ? ? ? ? 83 78 08 01 75 ? 0F B7 80 C6 02 00 00 C3 B8 01 00 00 00 C3
game_difficulty_get_impl|0x6a5e90|42|5|['0x6a5e90']|48 8B 0D ? ? ? ? B8 01 00 00 00 39 41 08 75 ? 0F B7 89 C6 02 00 00 66 3B C8 66 0F 4F C1 C3 8B C8 66 3B C8 66 0F 4F C1 C3
CreateGameEngine|0x54730|64|11|['0x54730']|40 53 48 83 EC 20 48 8B D9 B9 40 00 00 00 E8 ? ? ? ? 33 D2 48 85 C0 74 ? 48 8D 0D ? ? ? ? 48 89 50 08 48 89 ? 48 89 50 10 48 89 50 18 48 89 50 20 48 89 50 28 48 89 50 30 EB ? 48 8B
map_idx_to_name|0x6ed9e0|42|12|['0x6ed9e0']|48 83 EC 28 8B C1 48 8D 15 ? ? ? ? 48 8D 0D ? ? ? ? 3B 41 04 74 15 48 83 C1 18 48 3B CA 75 F2 48 8D 05 ? ? ? ? 48
```

## 8. Doubt pass (what I tried to disprove)
1. "slot 9 is level load (CE doc)": decompiled both pumps; the default branch only recognises `MPBOT: ` and `HS: ` prefixes. Not a level path (H that CE's slot 9 is the same; CE telemetry would settle it). Marked H, R.
2. "vtable[3] in H2 is the shell function": false, it is a 17-byte forwarding thunk and the real implementation has a different signature `(msg, ctx)` and is reached only through two thunks (QX 3a2d0). Updated the recommendation.
3. "the CE scan finds the engine global": it finds one candidate and I emulated it on both modules; but the global holds the wrapper, the inner engine is another global (0x1e8cfe0) created later. The CE `vtable[9]` read at install time works only because the outer thunk exists from the start.
4. "game_won fires exactly once": false for the function (two callers, scripts can loop), true for the payload (flag +0x1818, cleared only in `game_start`).
5. "every mission ends with game_won": counted by name, not by function index (the pointer-table index space was not needed); tele_* scripts in 06b have no references so they are not an alternate end. Not excluded: ends that never run scripts (U).
6. "game_options+0xA8 is a full path": false for MCC-initiated loads: 0x39ce0 writes the short name (`0x6ed9e0` strips the directory), the menu literal is a full path. Both are handled by "text after the last backslash".
7. "`+0x2BE` is the difficulty": the chain (settings short -> options -> `G+0x2c6` -> `game_difficulty_get_real`) is V; that the MCC settings short is the difficulty and its enum order are H/R.
8. "revert reloads the map": not shown; the saved-game path has a branch that avoids `main_game_load` when the game is already running (H).
9. Weakest claims: thread identities (H), host notification at completion (H), coverage of rally-point/restart/co-op (U), game_options field +0x2BE meaning (H).

## 9. What must be confirmed in the running game (observe-only build, ADR-004 decision 5)
Log everything with `[h2]` prefix and thread id; change nothing (no quit, no lock, no checks).
1. **Install**: all 7 hooks (0x37080, 0x356e0, 0x3a2d0, 0x6f5280, optional 0x3ae20 / 0x35030 / 0x6a7ad0) install; anchors resolve (header ptr non-null with `head`, G non-null, map table 40 rows).
2. **0x37080 args**: for a campaign start log mode, map id, wide path, `+0x2BE`; expect mode 1, id from the table, short name or full path, difficulty 0..3. Does a main-menu entry log mode 3?
3. **Header name** at +0xB0 equals the code from (2) at `game_start_for_map` return and at `game_won`; also after revert and after "restart mission".
4. **Event counts per scenario**: initial MCC launch, new mission from the menu, revert (die), restart from checkpoint/rally point, level select -> insertion point, quit to menu and reload, 2-player co-op: how many 0x37080 / 0x35030 calls each?
5. **0x356e0 and 0x6a7ad0**: one 0x356e0 per mission; 0x6a7ad0 entry count; thread ids; value of `G+0x1818` before/after; does MCC advance to the next mission by itself afterwards (then the CE "block the next load" trick has a target)?
6. **Final mission** 08b: does the ending call 0x356e0 and what follows (credits, menu)?
7. **0x6f5280**: title index sequence per mission vs the table in section 5 (including whether titles are dropped because `state[+10] != 0`); confirm no 0x6f5310 call in a full playthrough of one mission.
8. **Shell messages**: log msg ids and caller thread for a whole session; which ids appear at pause, resume, quit-to-menu, mission end; is slot 9 (0x3ae20) ever called and with what string?
9. **Difficulty**: start on each of the four difficulties and log opts+0x2BE and `G+0x2c6` (confirms the enum and that both agree).
10. **Threads**: `GetCurrentThreadId` for 0x37080, 0x356e0, 0x6f5280, 0x3a2d0; compare with the thread named "h2a2_main" (name resolved with `GetThreadDescription`).
11. **halo2.dll reload**: leaving H2 for the main menu and re-entering: do the signatures re-resolve, do the globals move (module base changes), is the engine wrapper re-created.
12. **Classic vs Anniversary graphics** and **MP maps**: same events (mode 2 must be ignored).
