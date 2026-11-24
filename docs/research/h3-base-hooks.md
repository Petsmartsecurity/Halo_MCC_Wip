# Halo 3 (MCC) base hooks - static RE of halo3.dll for mission load, difficulty, revert/restart/quit, mission complete, chapter title, engine channel (step 8.H3.1)

Binary `halo3/halo3.dll`, 11,127,768 B, PE timestamp 2025-08-16 (`data/build_fingerprint.json`), image base 0x180000000. All addresses are RVAs. Ghidra 12.2, project `re-projects/halo3`, `-noanalysis -readOnly`
queries only. No game process, no write to the install, no network. Names (`main_game_start`, ...) are ours (the DLL is stripped; the names follow the Halo engine's public function names where the
decompile matches, and every such match is stated as evidence, not assumed). Companion docs: `h3-kill-path.md` (actor_died 0x560bfc, game_won 0xf053c, title 0x189114), `h3-scoping.md`, model: `h2-base-hooks.md`.
Confidence: **V** = read directly in decompile / disassembly / file bytes (evidence named), **H** = inferred from code shape, **R** = needs the running game, **U** = not looked at.
Machine-checked facts (signatures, RIP anchors, call sites, scenario ids) live in `data/halo3/h3_base_hooks.json` and `tests/test_h3_base_hooks.py` (skips without MCC).

Queries used (scratch Ghidra scripts are not in the repo, as for H2): decompile = `tools/shared/ghidra_query.ps1 -Name halo3 -Program halo3.dll -ScriptArgs 0x<rva>` (Decompile.java aborts at the first function
that calls an import: query such functions one per call); XrefsTo = `-Script XrefsTo.java`; "range refs" = a scratch script that lists references into an address range (used to find every reader of the MCC settings
struct); string search with xrefs; PE parsing in Python (`pe.py` in the scratchpad); signatures = `tools/shared/ghidra_sig.ps1` + `tools/shared/sigscan.py`.

## 1. Summary (answers 1-5)
1. **Mission load.** All campaign loads funnel through `main_game_change` **0x12e4fc** `(game_options*)` (queue; copies 0xfb60 bytes, V) -> per-frame `main_game_change_update` 0x12e584 -> **`main_game_change_immediate` 0x12e6d8** `(game_options*)`
   -> `main_game_load_map` 0x12eef0 (opens/validates the map, V) -> **`main_game_start` 0x12f778** `bool (game_options* RCX)`. Best single hook = **`main_game_start` post-hook, classified by return address (V, direct callers = exactly two):
   return `0x12ea63` (inside change_immediate) = **fresh load**; return `0x12e487` (inside `main_game_reset_map` 0x12e1dc) = **map reset** (restart mission, revert with no usable checkpoint, script `map_reset`).**
   A normal same-map checkpoint revert reaches neither (section 5). Under MCC a mode-3 (main menu) or NULL `change_immediate` returns early and never reaches `main_game_start` (V).
2. **Mission code.** `game_options+0x3c` = campaign id (1), `+0x40` = **MCC legacy map id** (3005..3130; V: the constants 0xc26/0xc30 = 3110/3120 are compared in 0x12eef0 and all 11 scenario tags carry campaign 1 + the same ids, test-checked);
   `+0x44` = char[0x104] level path (R: expected `levels\solo\<code>\<code>`). Independent sources: the runtime scenario tag (`*(0xa46a08)`: `+8` campaign id, `+0xC` map id) and the cache header copy (name `+0xC0`, scenario path `+0xE0`, V on disk).
3. **Difficulty.** `game_options+0x15c` (short) = `game_globals+0x16c`; read by `game_difficulty_get_real` impl 0xeff14. Order **0 easy, 1 normal, 2 heroic, 3 legendary** (V: the engine's enum-name table `{easy, normal, heroic, legendary}` at 0x89ccb8;
   the value-to-table-index link is H, R to confirm on a known difficulty). `game_difficulty_get` (script) returns max(1, value) so easy reads as 1 to scripts.
4. **Revert / restart / quit.** Revert = flag word 0x20b96aa -> `revert_handler` 0xb35ac ("checkpoint load"); restart = flag 0x20b96a8 -> `restart_handler` 0xb3740 -> `main_game_reset_map`; quit-to-menu = `change_immediate(NULL or mode 3)` -> host event 10.
   The already-found hooks fit: `actor_died` 0x560bfc, `game_won` impl 0xf053c (+ host event 2), `cinematic_set_title` impl 0x189114 (section 6). **Correction to the kill-path doc:** "game state byte G+0x10" is the *game mode* byte of the options copy (1 campaign, 2 multiplayer, 3 menu).
5. **Engine channel.** `CreateGameEngine` 0xc2ec builds a **real (non-wrapper) 0x460-byte engine object, the halo1.dll layout** (V): vtable 0x761b40, slot 1 = 0xb2dc (init), slot 2 = 0xb340 (start: stores the MCC host interface, copies the 0x2bf30-byte settings,
   creates the game thread), **slot 3 = 0xb3e8 `(engine, int msg, void* ctx)` shell message push**, **slot 9 = 0xbf68 `(engine, const char*)` string push**, consumed by pump 0xb468 (`"HS: <expr>"` runs a HaloScript expression, V). The CE vtable technique works unchanged;
   hooking the two functions by signature also works. For locking: refuse a load by intercepting `main_game_change` 0x12e4fc / `main_game_change_immediate` 0x12e6d8 (section 7). All of 7's refusal behaviour is R.
6. **Signatures:** 26 functions, all unique at 48 tokens (V, `tests/test_h3_base_hooks.py`), 6 RIP anchors, 5 call sites (section 8).

## 2. Mission load chain (V unless marked)
```
MCC -> engine slot 2 (0xb340): memcpy(settings 0x2bf30 B -> 0xb18870); host iface -> 0xa3cab8; CreateThread(0xa120)   [game thread, no name]
game thread 0xa120 -> 0x8d74 init, 0x9bc4, loop 0xb2d40 { pump 0xb468 ; 0xb2538 -> 0xb2250 pending requests ; ... }
session start (0x46014, reached from 0x4531c / 0x4b190): game_options_new 0xef66c -> fill (+0x3c, +0x40, +0x44, +0x15c, +0x15e ...) -> main_game_change 0x12e4fc(&opts)
main_game_change 0x12e4fc:  memcpy(queue 0x21a15a8, opts, 0xfb60); [0x21a159f = (opts==NULL)]; [0x21a159e = 1]
main_game_change_update 0x12e584 (called from 0xb2250 every frame): if 0x21a159e: 0x12e6d8(NULL if 0x21a159f else &queue)
main_game_change_immediate 0x12e6d8(opts): ... host != NULL and (opts==NULL or opts->mode==3) -> 0x9c88(0,0) [host event 10] and return;
        else: memset scratch, log "loading %s" (opts+0x44), 0x12eef0(opts) load map, 0x12f778(opts) start, log "loaded %s",
              log "map loaded", host->vtbl[+0x18](host, 1)   [after a successful start]
main_game_load_map 0x12eef0(opts): 0x10f748 classify path, ..., 0x9b970(opts+0x3c, opts+0x40, opts+0x44) [validates campaign/map id against the loaded scenario tag],
        strncpy(0x21a1498, opts+0x44, 0x104)   [current map path], then the zone-set / insertion handling
main_game_start 0x12f778(opts): 0xee828 (game_globals_new: memcpy(G+0x10, opts, 0xfb60)), ... zone set from opts+0x148, ... log "game start"
```
Evidence: decompile of 0x12e4fc, 0x12e584 (calls `0x12e6d8(puVar3)` at 0x12e6be), 0x12e6d8 (strings "loading %s" / "loaded %s" / "map loaded" / "load-failed %s" / "main_game_change_immediate() failed"), 0x12eef0, 0x12f778, 0xee828, 0x46014 (`ef66c` at 0x46761, `12e4fc` at 0x46bd5/0x46be1). The string
"main_game_reset_map couldn't restart the game!" (0x793c38) names 0x12e1dc; "main_game_change_immediate() failed" (0x793cb8) names 0x12e6d8. The MCC front-end -> session (0x46014) leg is H (not traced end to end); R.

### 2.1 `game_options` (0xfb60 bytes; offsets from the struct start; `game_globals G = *(*(gs:[0x58] + _tls_index*8) + 0x48)`, TLS slot 0x48, holds the copy at **G+0x10**, so field = G offset - 0x10)
| Off (opts / G) | Field | Evidence |
|---|---|---|
| +0x00 / G+0x10 | byte **game mode**: 1 campaign, 2 multiplayer, 3 main menu / UI | V: `game_difficulty_get_real` impl tests `G[0x10]==1`; 0x12e6d8 tests `*opts==3`; 0xee828 tests `G[0x10]==2` for the MP block; 0x12eef0 `opts+0x3c==1` |
| +0x01 | game simulation (0 none, 1 local, 2 sync-client, 3 sync-server, 4 dist-client, 5 dist-server) | V: name table 0x76ddd0 indexed by `opts[1]` in 0xee828 ("game_simulation" log) |
| +0x04 | u16 ticks per second (default 0x3c) | V: `game_options_new` writes `param_1[2] = 0x3c` |
| +0x3c / G+0x4c | int **campaign id** (1 = Halo 3 campaign) | V: 0x12eef0 `*(int*)(opts+0x3c)==1`; 0x9b970 compares it with `scnr+8`; all 11 maps carry 1 (test) |
| +0x40 / G+0x50 | int **MCC legacy map id** (3005 .. 3130) | V: 0x12eef0 compares with 0xc30 (3120 = 120_halo) and 0xc26 (3110 = 110_hc); 0x9b970 vs `scnr+0xC`; maps carry 3005..3130 (test) |
| +0x44 / G+0x54 | char[0x104] level path (strncpy'd to 0x21a1498 after a successful load) | V: strncpy 0x104 in 0x12eef0, log "loading %s" uses `opts+0x44`; content R |
| +0x148 / G+0x158 | short **zone set** index (clamped to `[0, scnr.zonesets-1]`) | V: 0x12f778 clamps with `*(short*)(scnr+0x58)-1` (scnr+0x58 = "Zone Sets" block count, `Halo3MCC/scnr.xml` offset 0x58, 0x28 B elements) |
| +0x150 | byte playback (none/local/network-server/network-client) | V: name table 0x76bb88, "game_playback" log |
| +0x15c / G+0x16c | short **campaign difficulty** | V: `game_difficulty_get_real` impl 0xeff14 returns `*(short*)(G+0x16c)` when mode==1 else 1; `game_options_equal` 0xefbe0 compares `*(short*)(+0x15c)` when mode==1 |
| +0x15e | short campaign insertion point id (source of +0x148 via a table in 0x46014) | H: 0x12eef0 copies it to 0x18466ab48; 0x46014 writes `local_fa60 = table[local_fa4a]` |
Other 0xfb60-byte copies of the same struct exist: queue 0x21a15a8, and the checkpoint/saved-game state (`0xfcf0` bytes, options at +0x138 of it, 0x9e99c).

### 2.2 Call sites of the funnel functions (V; `data/halo3/h3_base_hooks.json`, test-checked)
| Callee | Caller (call site) -> return address | Meaning |
|---|---|---|
| `main_game_start` 0x12f778 | 0x12e6d8 +0x386 -> **0x12ea63** | **fresh load** (the only call in change_immediate) |
| `main_game_start` 0x12f778 | 0x12e1dc +0x2a6 -> **0x12e487** | **map reset** (`main_game_reset_map`) |
| `main_game_change_immediate` 0x12e6d8 | 0x12e584 +0x13a -> 0x12e6c3 | queued change (menu / session start / next level after `game_won`) |
| | 0x9e99c +0x8f -> 0x9ea30 | checkpoint apply where the saved options differ from the running ones (H: "continue" into another map/difficulty) |
| | 0x12f640 +0x5c -> 0x12f6a1 | unload and go back to the menu (`main_game_return_to_menu`, builds a mode-3 options block with 0x12f9f4; H) |
`main_game_start` has no other direct caller (XrefsTo 0x12f778: the two above + an unwind-data reference). `main_game_load_map` 0x12eef0's only caller is 0x12e6d8.

### 2.3 What is a fresh load, what is not (decision table)
| Event | Path (V = decompiled) | `main_game_start` seen? | Verdict |
|---|---|---|---|
| New mission from the MCC menu, first load, "continue" | session start 0x46014 -> 0x12e4fc -> 0x12e584 -> 0x12e6d8 -> 0x12f778 | yes, ret 0x12ea63 | LOAD (path to 0x46014 is H, R) |
| Next mission after `game_won` | 0xf053c sets `0x21a159d`; 0x12e584 -> 0x12ebc4 ("level completed": asks the host `vtbl+0x80` for the next map, builds options, calls 0x12e4fc) -> same chain | yes, ret 0x12ea63 | LOAD (the engine, not MCC, queues the next map after asking the host) |
| Quit to menu / error | `0x12e6d8(NULL)` or mode 3 -> `0x9c88(0,0)` -> host event 10, early return | **no** | none |
| Checkpoint revert, same map (player died, `game_revert`, event type 3) | `0xb35ac` -> `0x9e278` -> `0x9e99c`: if `game_options_equal(G+0x10, saved+0x138)` skip the change; state restored by `0x9eac0` | **no** | revert (hook `revert_handler`) |
| Revert with no valid checkpoint / failed apply | `0x9e278` sets flag 0x20b96a8 -> `restart_handler` 0xb3740 -> `0x12e1dc` | yes, ret **0x12e487** | map reset |
| Restart mission (event type 4, flag 0x20b96a8) | `restart_handler` 0xb3740 -> `0x12e1dc(DAT_1820b96a9)` | yes, ret 0x12e487 | map reset |
| Script `map_reset` | eval 0x1f1ba4 = `mov word [0x20b96a8],1` (same flag) | yes, ret 0x12e487 | map reset; **every campaign map calls `map_reset` once, from the shared script `end_segment`** (section 6.3), so a map reset can happen in normal play (R: when) |
| Level switch inside a mission (zone sets) | `0x9c23c` (switch zone set), not a map load | no | none |
**Rule for the observe-only build:** send `MISSION_LOAD` on `main_game_start` post-hook when ret == 0x12ea63, mode == 1 and the original returned true; on ret == 0x12e487 only log (`MAP_RESET`), never re-send MISSION_LOAD
(the launcher already tolerates repeats, but a map reset is not a new mission). (The two return RVAs are computed from the call sites, never hard-coded in the DLL: take them from the two direct callers' call-site scan, as `h2_symbols.py` does.)
Re-entrancy: `main_game_change_immediate` can be re-entered through error paths (0x12f640 -> 0x12e6d8, guarded by byte 0x1846b7670); hooks must be re-entrant (no static buffers).

## 3. Mission identity (three independent sources; log all, send the first)
1. **options (hook argument)**: `opts+0x40` int map id -> mission via `data/halo3/missions.json` (`legacy_map_id`; same ids as `data/BuiltInData/Halo3.json`, V by table + maps). Mode must be 1 and `opts+0x3c == 1`. Path `opts+0x44` is R.
2. **Runtime scenario tag**: `scnr = *(u64*)(dll + 0xa46a08)` (global written by the map loader 0xa6538 as `tag_base + ptr*4`, V decompile; the RIP anchor is the first `mov rax,[rip]` of `main_game_start` at +0x24 = bytes `48 8B 05`, V arithmetic).
   `*(int*)(scnr+8)` = campaign id, `*(int*)(scnr+0xC)` = map id (V: 0x9b970 compares them with `opts+0x3c/+0x40`; `Halo3MCC/scnr.xml` "Campaign ID" 0x8 / "Map ID" 0xC; all 11 maps read 1 and 3005..3130, test). Valid after `main_game_load_map`; null when no map (0x9b970 zeroes it on a mismatch).
3. **Cache header copy**: the loader copies a **0x4000-byte header** to `0x20a9058` and validates it in 0xa619c (`daeh`, version 13, footer `foot` at +0x3ffc, engine byte +0xC == 2, tag size, scenario type short +0x18 < 6, name char[32] at **+0xC0**, scenario path at **+0xE0**):
   V on disk for all 11 maps (name `010_jungle`, path `levels\solo\010_jungle\010_jungle`; test checks the name field). Whether `0x20a9058` still holds the current map's header while the mission runs is R (it is a scratch buffer; the per-map slot copy lives in the 0x4018-byte slot table at 0x20ba428, slot index in `0x21266a8`, H).
4. Also `0x21a1498` = copy of the path string of the last successful load (V strncpy in 0x12eef0).
Recommended pipe form: build `MISSION_LOAD: path='levels\solo\<code>\<code>'` from source 1's table lookup (like H2's mission code), log source 2/3 beside it, mismatch -> log only.

## 4. Difficulty
- `game_difficulty_get_real` script eval 0x1f1008 -> `0xeff14` (46 B): `G = *(*(gs:[0x58]+_tls_index*8)+0x48); return G[0x10]==1 ? *(short*)(G+0x16c) : 1` (V, bytes `8B 0D ?; 65 48 8B 04 25 58 00 00 00; BA 48 00 00 00; 48 8B 04 C8; 48 8B 0C 02; B8 01 00 00 00; 38 41 10; 75 ?; 0F B7 81 6C 01 00 00; C3`).
  `game_difficulty_get` eval 0x1f0fcc: `v = 0xeff14(); if (v < 2) v = 1;` (V: easy reads as 1 to scripts; the real getter returns the raw value). 51 callers of 0xeff14 (AI/spawn code) - none sampled for scaling tables (U).
- Enum order: the engine's script-enum name table `{4 entries -> 0x89ccb8: "easy","normal","heroic","legendary"}` is referenced from a parser enum definition (0x76e728, V: qword table at 0x89ccb8 -> 0x76ba98/0x76baa0/0x76babc/0x76bac8). So **0 easy, 1 normal, 2 heroic, 3 legendary** (H: index = stored value; the scenario fire teams' place-on bits use the same order, `h3-scoping.md` section 3).
- `game_options_new` default difficulty = 0 (struct is memset then fields set; the field at +0x15c is written by session start, V in 0x46014 as `local_fa4c`; the source value is the MCC session setting, R).
- Read it at `main_game_start` (opts+0x15c, post-hook) and cross-check `G+0x16c` at `game_won` (G via TLS). R: log it on each of the four difficulties (checklist item 4).

## 5. Revert, restart, quit signals (V from flag writers via XrefsTo)
Request flags (all in .data): `0x20b96a8` byte = **restart mission**, `0x20b96a9` byte (arg of reset_map), `0x20b96aa` byte = **checkpoint revert** with `0x20b96ab` option bits, `0x20b96af` = request revert (promoted in 0xb2250: sets `0x20b96aa=1`, `0x20b96ab=4`).
| Source | Writes | Evidence |
|---|---|---|
| script `game_revert` (only call: shared script `cinematic_skip_stop`) | eval **0x1f2fc0**: `mov word [0x20b96aa], 0xc01` | V disassembly + XrefsTo (write at 0x1f2fc2) |
| script `map_reset` (only call: shared script `end_segment`) | eval **0x1f1ba4**: `mov word [0x20b96a8], 1` | V disassembly (write at 0x1f1ba6) |
| script `game_save_and_quit` | eval 0x1065f4 = "unsupported function" stub (`mov ecx,edx; xor edx,edx; jmp 0x105858`), as in H2; no map calls it | V disassembly + scan |
| all players dead | `0xf12d0`: when the death countdown `G+0xfb74` reaches 0: `0x20b96aa = 0x101` (revert), or `0x20b96a8 = 1` for the non-checkpoint mode | V decompile |
| network/game-event packet handler `0x1c840` (H2's "game-global-event" analog) | type 2 -> `game_won` impl 0xf053c; **3 -> `0x20b96aa = 0x201` (revert)**; **4 -> `0x20b96a8 = 1` (restart)**; 0 -> 0x3af14, 1 -> 0xf0224(5), 5 -> flag 0x20b96ae, 6/7/8 misc | V decompile |
Consumers (`pending_requests` 0xb2250, once per frame after the change-queue update): `if (0x20b96aa) revert_handler 0xb35ac; if (0x20b96a8) restart_handler 0xb3740` (V). `revert_handler` logs "checkpoint load" and calls `0x9e278(opts bits)`; if that fails it sets `0x20b96a8 = 1`. `0x12e6d8` clears all of these flags on every load (V).
- **Revert hook:** post-hook `revert_handler` 0xb35ac (no args, void; V sig). It also runs for the `game_revert` of `cinematic_skip_stop`, so a skipped cutscene is a "revert" too: log only.
- **Restart hook:** `main_game_reset_map` 0x12e1dc `(char keep_seed)` or `restart_handler` 0xb3740; the `main_game_start` ret address already separates it.
- **Quit to menu:** two signals, both H: `change_immediate(NULL/mode 3)` early-return (pre-hook of 0x12e6d8: `opts == NULL || opts->mode == 3`), and host event 10 through 0x9c88. The shell pump message **0xD** in a campaign sets bytes `0x2d42564/0x2d42565` (= 1, "exit requested", read by `restart_handler` and 0xf3710, V) and
  otherwise calls `0x12e68` (menu transition); 0 = pause, 1 = resume, 6/7 = pause-like, which the pump turns into host event 3/4. Message-id table: section 7.2. R: log message ids during quit.

## 6. Mission complete, chapter title, kill path: do they fit?
### 6.1 `game_won` impl 0xf053c (V decompile; same RVA as the kill-path doc)
`if (game_globals_valid()) { G[0xfb80] = 1; if (G[0x10]==1 /*campaign*/) { ...; host->vtbl[+0x18](host, 2) /*level complete event*/; 0x21a159d = 1 /*level-completed request*/; host->vtbl[+0x50]()->vtbl[+0x488](.,1) } else if (G[0x10]==2) 0xf0770() }`.
Callers: eval 0x1f2f7c (script `game_won`) and the event handler 0x1c840 (type 2). **Not once-only by itself**: there is no "was" test, so entries repeat if scripts loop; dedupe with the byte `G[0xfb80]`, which is **cleared at every `game_start`** (V: 0xee828 `puVar15[0xfb80] = 0`) and
set by the first call: read it in a pre-hook (`was = G[0xfb80]`), call the original, send `MISSION_COMPLETE` only when `was == 0` and mode == 1. (The H2 doc used `+0x1818` the same way.) Alternative single event: the consumer `0x12ebc4` (once per `0x21a159d`, H) which builds the next level.
The host is told through `vtbl+0x18(host, 2)`; the engine then picks the next map itself (0x12ebc4 asks `host->vtbl+0x80`), so **the CE "block the next load" trick has a target: `main_game_change` 0x12e4fc called from 0x12ebc4 (+0x2ed)** (H).
### 6.2 `cinematic_set_title` impl 0x189114 (V, kill-path doc) fits: `void (ushort title_index CX, float duration XMM1)`; slot table in TLS +0xa8; index = index into scenario "Cutscene Titles" (scnr+0x440, `missions.json` chapters). Same arguments as CE (index + duration).
No map calls the `_delayed` variant (scan, 6.3).
### 6.3 Script scan, all 11 maps (V, `Scenario.scripts()` call nodes by name; reproduced by a scratch script)
| Map | game_won | game_lost | game_revert | map_reset | game_save_and_quit | cinematic_set_title | _delayed | game_difficulty_get / _real |
|---|---|---|---|---|---|---|---|---|
| 005_intro | 1 | 0 | 1 | 1 | 0 | 0 | 0 | 7 / 5 |
| 010_jungle | 1 | 0 | 1 | 1 | 0 | 4 | 0 | 59 / 5 |
| 020_base | 1 | 0 | 1 | 1 | 0 | 3 | 0 | 3 / 16 |
| 030_outskirts | 1 | 0 | 1 | 1 | 0 | 3 | 0 | 7 / 45 |
| 040_voi | 1 | 0 | 1 | 1 | 0 | 4 | 0 | 3 / 6 |
| 050_floodvoi | 1 | 0 | 1 | 1 | 0 | 3 | 0 | 6 / 5 |
| 070_waste | 1 | 0 | 1 | 1 | 0 | 3 | 0 | 4 / 9 |
| 100_citadel | 1 | 0 | 1 | 1 | 0 | 4 | 0 | 23 / 7 |
| 110_hc | 1 | 0 | 1 | 1 | 0 | 2 | 0 | 10 / 5 |
| 120_halo | 1 | 0 | 1 | 1 | 0 | 2 | 0 | 29 / 22 |
| 130_epilogue | 1 | 0 | 1 | 1 | 0 | 0 | 0 | 4 / 5 |
Every map: the single `game_won` is in the shared script `end_mission` (type 3, called by the mission scripts), `game_revert` only in `cinematic_skip_stop`, `map_reset` only in `end_segment`; no `game_lost`, no `game_save_and_quit`. 005_intro and 130_epilogue also end with `game_won` (cutscene-class maps; their MCC menu entries remain an ADR question, h3-scoping).
(`end_mission` / `end_segment` are the shared library scripts; which mission script reaches them and how `end_segment`'s `map_reset` behaves in play is R.)
### 6.4 `actor_died` 0x560bfc (kill path) vs the new findings
The signature in the kill-path doc and the 48-token one here both hit once (V). It runs on the game thread (H: same thread as 0x12f778's callers; all of 0xb2d40's loop is on the thread created by engine slot 2). `ai_kill`/erase discrimination in the kill-path doc is unchanged. Two cross-checks added here:
(1) the actor array and `G` come from the same TLS block (`gs:[0x58] + _tls_index*8`; `_tls_index` global = **0xa39f9c**, V from the first RIP operand of both 0xeff14 and 0xefea0); (2) kills during a map reset / revert: a revert restores state through 0x9eac0 and does not call `actor_died` for the restored actors (H); the map reset re-places actors through `main_game_start` (R: whether `actor_delete(died=1)` runs during the teardown of `main_game_reset_map` - count `actor_died` between a MAP_RESET and the next start in the telemetry session).

## 7. Engine object, host interface, channel for locking
### 7.1 Engine object (V decompile of `CreateGameEngine` 0xc2ec and the vtable at 0x761b40)
`aligned_malloc(0x460, 0x20)`; `+0 vtable 0x761b40`, `+8 = 0`, `+0xc = 1.0f`, 0x20 entries x 0x20 B from `+0x20` (a node pool), three SLIST headers at `+0x420` (work, H), `+0x430` (message queue consumed by the pump), `+0x440` (free list), `+0x470` byte = 1.
`*out = obj; [0xa3ca90] = obj; return 0x46`. **The CE scan finds it**: the first `mov [rip+d], reg` (`48 89 /r` with `modrm & 0xC7 == 5`) in the function is at +0xc4 (`48 89 3D`), target **0xa3ca90** (V by arithmetic). Compare halo1.dll: same sizes and SLIST offsets (halo1 slot 3 = 0x93ce0 pops `engine+0x440`, pushes `engine+0x430`).
| Slot | Fn | Signature of the call | Role |
|---|---|---|---|
| 0 | 0xbf50 | dtor (reads/clears 0xa3ca90) | teardown |
| 1 | 0xb2dc | `(this, a2, a3, a4, a5)` | finds the MCC window (EnumWindows), stores host callbacks `0xa3cab0 = a2`, `0xa3caa0 = a5`, `0xa3caa8 = a4` |
| 2 | 0xb340 | `(this, host*, settings*)` | `memcpy(0xb18870, settings, 0x2bf30)`, **`0xa3cab8 = host*`** (MCC host interface), flags, `CreateThread(stack 4 MB, 0xa120)` = the game thread |
| **3** | **0xb3e8** | `(this, int msg, void* ctx)` | pops `+0x440`, stores msg (+0x08) / ctx (+0x10; 0x12 = 16 B copy; 0x13, 0x18 and 0x10/0x11 = one pointer), pushes `+0x430` |
| 4-8 | 0x8a70 | stubs | |
| **9** | **0xbf68** | `(this, const char*)` | pops `+0x440`, msg = -1, string flag (+0xc) = 1, `_strdup`, pushes `+0x430` |
| 10 | 0x9bc0 | `return 0` | |
### 7.2 Pump 0xb468 (V decompile; once per loop iteration from 0xb2d40)
Flushes `+0x420`, then `+0x430`; reverses; handles one message per iteration. Ids: **0** pause, **1** resume, **2** (UI action), **3/4** UI actions via 0x1c6bc(3/4), **5** host info reply (frame-rate setting 60/120/180/240), **6/7** pause-like (host event 3/4), **8/9** flags 0x20b9771, **0xA/0xB** host data replies (save game info etc.),
0xC, **0xD** quit request (campaign: sets 0x2d42564/5 = 1; else 0x12e68), **0xE** host call (video size), 0x10-0x13/0x18 pointer messages (profile data). Default branch with the string flag: `strncmp(s, "MPBOT: ", 7)` (0x761b30), else `strncmp(s, "HS: ", 4)` (0x761b38) -> `0x102a08(.., s+4)` compiles and runs a HaloScript expression (V; same as H2).
So the CE slot-3 pause/quit sequence has real handlers; slot 9 is **not** a level loader (H, as in H2; the CE doc comment was a guess). R: which ids MCC actually sends (log them, observe-only).
### 7.3 Host interface (`*(0xa3cab8)`, an MCC-owned object; vtable offsets seen, V as call sites)
`+0x18 notify(int code, ...)`: **1** map loaded (end of change_immediate), **2** level won (0xf053c), **3/4** pause/resume (pump 6/7), **10** end/failure (0x9c88: stores error code 0xa3cad0 / text 0xa3cac8 first), no-arg call at shutdown (0x9014); `+0x20 (code, text)` game thread exit (0xa120); `+0x50 -> sub-interface (+0x488, +0x4a8, +0x4b0)` UI;
`+0x58/+0x60` save-game info; `+0x80` **next level query** (0x12ebc4); `+0xf0`, `+0x100` frame-limit settings; `+0x1a0(host, 1)` map header validation fallback (0xa619c). Roles H (read from arguments only); the DLL does not need this object, but it is where MCC learns about loads and wins.
### 7.4 Refusing a locked mission load (design options; all R, none tested)
| Option | Mechanism | Pros / risk |
|---|---|---|
| A. Pre-hook `main_game_change` 0x12e4fc | if `opts && opts->mode==1 && opts->campaign==1 && locked(opts->map_id)`: call the original with **NULL** (queues "return to menu": `0x21a159f=1`) | earliest point; catches session start and the next-level queue of 0x12ebc4. Risk: NULL with host present -> change_immediate(NULL) -> host event 10 (error code 0): MCC may show a generic ended-game state (R) |
| B. Pre-hook `main_game_change_immediate` 0x12e6d8 | same substitution of NULL | catches every path incl. 0x9e99c and 0x12f640; the queue buffer is already filled (harmless) |
| C. Post-hook `main_game_start` returns false | engine takes the "load-failed" path (0x12f640 / error message "main_game_change_immediate() failed", code 0xb) | works late, shows an error to the user, loads the map first (cost, memory) - not recommended |
| D. Shell channel: `HS: ` string | `game_won`, `game_revert`... as script text | cannot stop a load; useful only to test (R) |
Recommended first try: **B** with `opts == NULL` substitution, log-only until a playtest shows MCC's reaction. The front-end mission-select lock (8.H3.8) remains the primary lock; the DLL check is the backstop, same as H2.

## 8. Hook table, signatures, safety
Signatures: first 48 tokens of `tools/shared/ghidra_sig.ps1 -Count 32` output, RIP/rel32 operands wildcarded; each hits exactly once and at the target (V, `tests/test_h3_base_hooks.py`, `data/halo3/h3_base_hooks.json`). Not added to any hook-pattern file (no DLL code in this step).
Calling convention for all: x64 MS; thread = the game thread of engine slot 2 unless noted (H, R: log `GetCurrentThreadId` and compare with the thread created by 0xb340).

| Role | RVA | ABI | Hook? |
|---|---|---|---|
| `main_game_start` (load / map reset) | 0x12f778 | `bool (game_options* RCX)`; post-hook, classify by return address | **yes (primary)** |
| `main_game_change_immediate` | 0x12e6d8 | `bool (game_options* RCX or NULL)`; recursive via error paths; re-entrant detour | log / lock point |
| `main_game_change` | 0x12e4fc | `void (game_options* RCX or NULL)` | log / lock point; the next-level queue |
| `main_game_reset_map` | 0x12e1dc | `void (char RCX)`, large stack frame (0xfc80 B, `__chkstk`) | log only |
| `main_game_load_map` | 0x12eef0 | `bool (game_options* RCX)` | none (anchor: `strncpy` -> 0x21a1498) |
| `scenario_load_check` | 0x9b970 | `bool (int campaign ECX, int map EDX, const char* R8)` | none |
| `game_won_impl` | 0xf053c | `void ()`; read `G[0xfb80]` before the original | **yes** |
| `cinematic_set_title_impl` | 0x189114 | `void (ushort CX, float XMM1)` | **yes** |
| `engine_slot3_shell_msg` | 0xb3e8 | `void (engine RCX, int msg EDX, void* ctx R8)`; host/MCC thread (R) | yes (replaces CE vtable[3] hook) |
| `engine_slot9_string` | 0xbf68 | `void (engine RCX, const char* RDX)` | log only |
| `shell_pump` | 0xb468 | `void (undefined8* RCX)` (1 arg, unused) | none (reference) |
| `revert_handler` | 0xb35ac | `void ()` | log (post) |
| `restart_handler` | 0xb3740 | `void ()` | log |
| `actor_died` | 0x560bfc | `void (actor handle ECX)` | per kill-path doc |
| `game_difficulty_get_real_impl` | 0xeff14 | `short ()`, 46 B | **do not hook**; anchor for `_tls_index` (0xa39f9c) |
| `game_globals_valid` | 0xefea0 | `bool ()` | none; second `_tls_index` anchor |
| `game_options_new`, `game_options_equal`, `checkpoint_options_apply`, `main_game_change_update`, `pending_requests`, `cache_header_load`, `game_event_packet_handler`, `main_game_return_to_menu`, `engine_slot2_start`, `CreateGameEngine` | see json | | reference / anchors |

Data anchors (all derived from a signed function's RIP operand, never hard-coded; V arithmetic, `data/halo3/h3_base_hooks.json` `anchors`):
| Anchor | Function + offset | Operand bytes | Target RVA |
|---|---|---|---|
| `_tls_index` | `game_difficulty_get_real_impl` +0 | `8B 0D disp32` | 0xa39f9c |
| scenario tag pointer | `main_game_start` +0x24 | `48 8B 05 disp32` | 0xa46a08 |
| engine global | `CreateGameEngine` +0xc4 (first `mov [rip],r64`) | `48 89 3D disp32` | 0xa3ca90 |
| MCC host interface | `engine_slot2_start` +0x36 | `48 89 1D disp32` | 0xa3cab8 |
| current map path (0x104 B) | `main_game_load_map` +0x1da | `48 8D 0D disp32` | 0x21a1498 |
| cache header scratch (0x4000 B) | `cache_header_load` +0xc3 | `48 8D 0D disp32` | 0x20a9058 |
Game globals from a hook thread: `tls = *(void***)(gs:[0x58]); G = *(char**)((char*)tls[tls_index] + 0x48)` (V: `65 48 8B 04 25 58 00 00 00; BA 48 00 00 00; 48 8B 04 C8; 48 8B 0C 02`). Validate `G != NULL`, `G[0xfb70] != 0` and `G[0] == 0` like `game_globals_valid` 0xefea0 (V) before reading.
(`_tls_index` is the **DLL's own** TLS index; the DLL's detours run inside the game thread so the TLS block is that thread's. Do not read it from the mod's worker thread.)

Signature lines (`name|rva|wildcards|signature`, 48 tokens or fewer where noted by the list; full set in the json):
```
main_game_start|0x12f778|4C 8B DC 55 56 57 41 54 41 55 41 56 41 57 48 81 EC 80 00 00 00 49 C7 43 88 FE FF FF FF 49 89 5B 18 48 8B F9 48 8B 05 ? ? ? ? 44 0F B7 40 58
main_game_change_immediate|0x12e6d8|48 8B C4 57 41 54 41 55 41 56 41 57 48 83 EC 60 48 C7 40 A8 FE FF FF FF 48 89 58 08 48 89 68 18 48 89 70 20 48 8B F9 33 DB E8 ? ? ? ? 89 84
main_game_change|0x12e4fc|40 53 48 83 EC 20 48 8B D9 48 85 C9 74 ? 48 8B D1 41 B8 60 FB 00 00 48 8D 0D ? ? ? ? E8 ? ? ? ? 48 85 DB C6 05 ? ? ? ? 01 0F 94 05
main_game_reset_map|0x12e1dc|40 55 57 41 54 41 56 41 57 48 8D AC 24 80 04 FF FF B8 80 FC 00 00 E8 ? ? ? ? 48 2B E0 48 C7 44 24 58 FE FF FF FF 48 89 9C 24 C0 FC 00 00 48
main_game_load_map|0x12eef0|48 89 5C 24 08 48 89 6C 24 10 48 89 74 24 18 57 41 56 41 57 48 83 EC 40 48 8D 79 44 48 8B D9 45 33 FF 48 8B D7 83 C9 FF 45 8A F7 41 8A EF E8 ?
game_won_impl|0xf053c|48 89 5C ? ? 48 89 74 ? ? 57 48 83 EC 20 E8 ? ? ? ? 33 FF 84 C0 0F 84 ? ? ? ? 8B 0D ? ? ? ? 65 48 8B 04 25 58 00 00 00 BE 48 00
cinematic_set_title_impl|0x189114|48 83 EC 28 8B 15 ? ? ? ? 45 33 C0 65 48 8B 04 25 58 00 00 00 41 B9 A8 00 00 00 48 8B 04 D0 4D 8B 0C 01 49 0F BF C0 48 8D 14 40 66 41 83 7C
engine_slot3_shell_msg|0xb3e8|48 89 5C 24 08 48 89 74 24 10 57 48 83 EC 20 48 8B F1 49 8B F8 48 81 C1 40 04 00 00 8B DA FF 15 ? ? ? ? 48 8B D0 48 85 C0 74 ? 48 83 60 10
engine_slot9_string|0xbf68|48 89 5C 24 08 48 89 74 24 10 57 48 83 EC 20 48 8B F9 48 8B F2 48 81 C1 40 04 00 00 FF 15 ? ? ? ? 48 8B D8 48 85 C0 74 ? 83 48 08 FF 48 8B
CreateGameEngine|0xc2ec|48 8B C4 48 89 58 08 48 89 68 10 48 89 70 18 48 89 78 20 41 56 48 83 EC 20 4C 8B F1 BA 20 00 00 00 B9 60 04 00 00 FF 15 ? ? ? ? 48 8B F8 33
revert_handler|0xb35ac|48 8B C4 48 89 ? ? 48 89 ? ? 48 89 ? ? 55 41 55 41 56 48 8B EC 48 83 EC 70 0F B6 0D ? ? ? ? 0F 29 ? ? E8 ? ? ? ? 65 48 8B 04 25
restart_handler|0xb3740|40 53 48 83 EC 20 E8 ? ? ? ? 84 C0 74 ? E8 ? ? ? ? 84 C0 75 ? 48 83 3D ? ? ? ? 00 74 ? 38 05 ? ? ? ? 75 ? 38 05 ? ? ? ?
actor_died|0x560bfc|89 4C ? ? 53 55 56 57 41 54 41 55 41 56 41 57 48 83 EC 38 8B 15 ? ? ? ? 65 48 8B 04 25 58 00 00 00 41 B8 08 00 00 00 0F 29 7C ? ? 44 8B
game_difficulty_get_real_impl|0xeff14|8B 0D ? ? ? ? 65 48 8B 04 25 58 00 00 00 BA 48 00 00 00 48 8B 04 C8 48 8B 0C 02 B8 01 00 00 00 38 41 10 75 ? 0F B7 81 6C 01 00 00 C3 CC CC
```
(The remaining 12 signatures - `scenario_load_check`, `game_globals_valid`, `game_options_new/_equal`, `checkpoint_options_apply`, `main_game_change_update`, `pending_requests`, `cache_header_load`, `game_event_packet_handler`, `main_game_return_to_menu`, `engine_slot2_start`, `shell_pump` - are in the json.)
`game_difficulty_get_real_impl`'s 48 tokens run into the next function after the `CC CC` padding; it is the anchor, not a hook, so a layout change there only costs the anchor, but keep it separate from hook patterns.
Rules inherited from ADR-004 / `mcc-ap-expert`: always call the original, `SendAsync` only, every game-memory read in `__try/__except`, install a hook only when its signature matches exactly once, re-entrant detours, no static buffers.

## 9. Doubt pass (what I tried to disprove)
1. "`main_game_start` has one meaning": false, two direct callers (load vs map reset); a normal revert hits neither. Return addresses computed from the call sites, tested.
2. "`+0x40` is the legacy map id": the evidence is two constants (3110/3120) compared in 0x12eef0 plus the equality check against `scnr+0xC` in 0x9b970, and the 11 scenario tags; the *runtime value in MCC loads* (e.g. is it ever -1/-2: 0x9b970 accepts `param_2 == -2`/-1 as wildcards) is R.
3. "`G+0x10` is the game state" (kill-path doc): it is the options' game mode byte; corrected. `G[0xfb70]` is the active flag (0xefea0).
4. "game_won runs once": false for the function (two callers, no guard in the function); the payload guard is `G[0xfb80]` (set by the function, cleared by `game_start`) - V by decompile/xref text, behaviour R.
5. "mission code from the path": the path string content is R; the id is V. The header copy at 0x20a9058 may be a scratch buffer reused by later loads (shared/campaign maps): do not rely on it after the load; prefer the id table.
6. "slot 9 loads a level": no, it only queues text (`HS:` runs script, `MPBOT:` ignored). Same as H2.
7. "revert never reloads": H. `0x9e99c` calls `change_immediate` when the saved options differ from the running ones (not expected for a same-map revert); R: log both hooks on a real death.
8. "map reset = user restart": false, `end_segment` calls `map_reset` in every map (script scan); the launcher must treat a map reset after a load as the same mission.
9. Weakest claims: thread identities (H), the MCC front-end -> 0x46014 leg (H), difficulty value mapping (H), host event numbers' meanings except 1/2/10 (H), all of 7.4 (R).

## 10. What must be confirmed in the running game (observe-only build, like `h2-base-hooks.md` section 9)
Log everything with an `[h3]` prefix and thread id; change nothing (no quit, no lock, no checks).
1. **Install**: all hooks install; anchors resolve (`_tls_index`, scenario ptr non-null after a load, engine global, host interface).
2. **`main_game_start`** (post-hook): return RVA 0x12ea63 vs 0x12e487 on: first launch of a mission, next mission after a win, restart from pause, die+revert (expect neither), `game_revert` via skipping a cutscene, second load of the same mission.
   Log mode, `+0x3c`, `+0x40`, `+0x44` (path text), `+0x148`, `+0x15c`, `+0x15e` and the result.
3. **Identity**: `scnr+8/+0xC`, header copy name at `0x20a9058+0xC0` and `0x21a1498` vs the options at load time and again at `game_won`.
4. **Difficulty**: start on all four; log `+0x15c` and `G+0x16c` (confirms the order and that the two agree).
5. **`game_won_impl` 0xf053c**: entry count per mission, `G[0xfb80]` before/after, host event 2, whether MCC loads the next mission (`main_game_change` call and its `+0x40`), final mission 120_halo / epilogue 130 behaviour and what follows.
6. **`cinematic_set_title_impl`**: index sequence vs `missions.json`, durations, whether titles fire during a map reset.
7. **Revert/restart**: `revert_handler`, `restart_handler`, `main_game_reset_map` sequences for death, the pause-menu restart, `end_segment`'s `map_reset` (when it happens in each map).
8. **Shell**: message ids and caller thread across a session (pause, resume, quit to menu, mission end); is slot 9 ever called, with what text.
9. **Quit**: sequence of `change_immediate(NULL)`, host events, pump 0xD.
10. **Locking probe (only after the above, separate approval)**: whether `main_game_change_immediate(NULL)` for a locked id returns MCC to its menu cleanly (7.4 B).
11. **Threads**: `GetCurrentThreadId` in 0x12f778, 0xf053c, 0x189114, 0xb3e8, 0x560bfc vs the thread created at 0xb340 (and whether `actor_died` runs on a worker thread).
12. **halo3.dll reload** (leave H3, return): signatures re-resolve, globals move with the module base, engine object re-created.
