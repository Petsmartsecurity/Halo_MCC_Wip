# Phase 8 H2.7b DLL half: Halo 2 observe-only hooks

Not run in game, no AP connection, nothing committed. The DLL only logs; nothing in Halo 2 is changed, locked or checked.
Gates: `tools/run-gates.ps1` all PASS (new: `h2-symbols`; `hook-patterns` now attributes `h2_observe.cpp` to halo2.dll).

## Done
1. `hooks/h2_observe.{h,cpp}` + pure `hooks/h2_observe_logic.h` (vcxproj + filters). Six independent hooks: game_start 0x6a6170 (post),
   game_start_for_map 0x37080 (return value), level_complete_notify 0x356e0 (pre), cinematic_set_title_impl 0x6f5280 (pre),
   shell_message 0x3a2d0 (msg id only, ctx never read), actor_died 0x624b20 (read, then original, then message).
   The original is called exactly once and never inside `__try`; SEH only around our reads; no statics for buffers (messages are
   400-byte stack objects); originals and targets are never nulled on uninstall; game threads only do a bounded `snprintf` + `SendAsync`.
2. `FindUniquePatternInModule` (executable sections only, counts to 2, `memchr` on the first concrete byte, byte mask instead of
   `vector<bool>`, SEH around the section scan: unreadable = "ambiguous" = fail closed). `CountMatches` is the pure part.
3. `dllmain.cpp`: `H2Tick` runs inside every 100 ms sleep slice (and `UninstallH2Observe` first in `UninstallAllHooks`, before the pipe is freed).
   CE paths and the 2 s cadence are unchanged.
4. `FINAL_MISSION:-1` -> `ItemHandler` final = -1 (no CE mission is the final one; default 9 stays only until a message arrives).
   `H2_COMPLETED:` / `H2_FINAL:` print one line and return.
5. `mission_select_block.cpp`: `totalAllocs > 20` re-runs unfiltered, next to `<= 8`.
6. Tooling: `check_mod_patterns.target_module` (halo2 by `GetModuleHandle*("halo2.dll")`, also the Ex form; tests dir skipped, it holds
   byte-looking scan inputs), `tools/h2/h2_symbols.py` + `data/halo2/h2_symbols.json` + gate `h2-symbols` + REGISTRY row,
   `tests/test_h2_symbols.py` (6 tests incl. mutations), `tests/test_check_mod_patterns.py`, `mcc-ap/tests/test_h2_observe.cpp` (108 checks,
   wired into `build-native-tests.ps1`).

## Design choices
- **No hard-coded RVAs.** Header pointer = `cache_file_load_finish`+0x11, game globals = `game_difficulty_get_real_impl`+0, actor array =
  `actor_died`+13 (opcode bytes checked, target must lie inside the image, else that anchor is off and its fields log `-`, the hook stays on).
  Offline gate resolves 0x15e4b50 / 0xe80a78 / 0x1a79298, all in `.data`.
- **Return-address discriminators, resolved not hard-coded.** kill = `unit_die` match + 0x124, only if `unit_die`+0x11F is an `E8` to the
  `actor_died` match (else every death logs `kind=unknown`, never kill). load = `game_start_for_map`+0xE (E8 at +9 to the `game_start` match).
  reset = the other direct caller of `game_start`, found by an `E8 rel32` scan of the executable sections; only accepted when `game_start`
  has exactly 2 callers (gate checks it too). Gate output: killRet 0x8f6bb4, loadRet 0x3708e, resetRet 0x34cbe (equal to QA M2/M5).
- **Mission code** = cache header name (+0xB0) when the header starts with `head`; 1..31 chars of 0x21..0x7E else `code=?` (`-` = no header).
  `+0xA8` is only logged (tail after the last `\`, sanitised, 39 chars max). Actor reads go through the m6 datum check (signature 0x64407440,
  element size 0x8A0, index < max, salt) before any field read.
- **Reload (M4).** Identity = HMODULE + TimeDateStamp + SizeOfImage. Per 100 ms: only `GetModuleHandleA` compared with the attached module.
  Per ~2 s: identity re-read and "every enabled target starts with E9 (or EB)", both under SEH. Module gone: forget the hooks, **no memory
  access**. New/other module: attach (scan only the not-installed state; a pristine prologue is what makes the scan valid). A hook that failed
  to resolve is not rescanned until the identity changes. `MH_ERROR_ALREADY_CREATED` (read in `minhook/src/hook.c` 658; `MH_RemoveHook` 685-705 keeps the
  entry when `EnableHookLL` cannot `VirtualProtect`): `MH_RemoveHook` then create, only when the module is mapped, pinned and the stamp+size
  equal the last attach. Entries left behind by an unmapped module (or one that came back at another base) leak a few bytes; MinHook offers no way around it.
- **Pin.** `GetModuleHandleExA(0, ...)` (refcount +1) for scan + install and for uninstall, released by `FreeLibrary` afterwards. The module cannot
  vanish under a scan or a patch (MinHook reads the target without SEH). Cost: an MCC `FreeLibrary` during that window only drops its count, and
  the real unload then happens inside our `FreeLibrary`, on the worker thread, running halo2's `DllMain(DETACH)` there. No lock of ours is held, and
  it is outside MinHook's freeze window (pin/unpin never run inside `MH_EnableHook`). Window = one scan of 9 signatures (est. well under a second). Not held between ticks, so MCC's own unload is not blocked.
- Install blocks the worker loop for the scan time (CE hooks are checked ~every 2 s, so a CE poll can be late by that much, once per H2 load).
- `drop=<n>` is cheap and included: messages not sent because the pipe was not connected are counted and reported on the next one. `n` gaps show other loss.

## Message format (`H2: ev=<name> n=<seq> tid=<thread id> ...`, <= 399 chars, printable ASCII, values without spaces)
| ev | Fields | Thread / time |
|---|---|---|
| attach | base, stamp, size (hex) | worker, when halo2.dll seen |
| install | on=<hooks>, off=<hook:none\|ambig\|hookfail,...>, hdr g act kill load reset (0/1 anchors) | worker |
| game_start | kind=load\|reset\|other, ret=<RVA hex or ext>, mode, map (+0xA4), diff (+0x2BE), code, wpath | game thread, after original |
| load_result | ok=0\|1, code | game thread, after original |
| complete | code, mode, mapid, diff, run, won (G+8, +0xAC, +0x2C6, +0x1808, +0x1818), ret | game thread, before original |
| title | idx, code | script thread, before original |
| shell | msg (decimal) | host threads, before original |
| died | kind=kill\|erase\|unknown, src=<ret RVA hex>, code, ah, unit, team, squad, fsq, loc, ch, b7, bd, diff (or `unit=- bad=1`) | game thread, after original |
| unload / replaced / reattach | none | worker |
Any message may end with `drop=<n>`. Mode/G fields print `-` when the read failed or G is null.

## Unverified (no game run)
- All thread claims, which threads call `shell_message`, and whether `SendAsync` allocation in a host thread is harmless there.
- That MCC reaches `0x356e0`/`0x6f5280` as the static analysis says; whether the header name is already the new map at `game_start` entry (m3 says yes) and
  whether `G` fields are valid after `game_start` (post-hook read).
- The reload path (ALREADY_CREATED -> RemoveHook -> Create, E9 check, pin/unload ordering) is read-verified against `hook.c`, not exercised.
- `ItemHandler -1` and the select-block `> 20` branch: compiled, not run (no native test; DLL files are not in the native test build). The `> 20` branch also
  re-runs for any non-CE screen with more than 20 allocs; Halo 2 has 15 missions (30 allocs per the CE ratio, not checked in game).
- `kill` correctness (does a kill always go through `unit_die`?) is the R of kill-path 5.4; this build only logs the return address.
- 25 s extra in the unit-test gate (`test_h2_symbols` re-scans the 15 MB dll six times).

## After QA (phase8-h2-7b-qa.md; gates all PASS)
- **m1 tick.** Every event carries `tick=<int>` (or `tick=-`) right after tid. Anchor: `E8` at unit_die+0x12F -> game_time_get, whose bytes must be
  `48 8B 05 <rip> 8B 40 08 C3`; variable inside the image; null-checked SEH read of +8. Gate resolves tickFn 0x706860, var 0x15fe008 (baseline).
- **m2.** `DecideReattach` (pure, native-tested): identity changed or no prologue intact = full re-attach; some intact = drop only the changed hooks
  (`ev=hookdrop dropped=...`), anchors and return addresses kept.
- **m3.** One pass function; retries of what is still missing at ~2 s and ~10 s after attach (`ev=install pass=1|2`). Resolved signatures (installed ones included) are never rescanned; derived anchors are only filled where still 0.
- **m4.** Scan and all printing run unpinned (SEH incl. the PE header walk in `FindUniquePatternInModule` and the call-site scan); identity re-read after the scan and again inside the pin; the pin covers only MinHook create/enable (no printf inside); anchors are committed only after the pinned identity check.
- **m7/n8.** Gate also pins kActorSize (imul in kDiedPattern), kGMode/kGDifficulty (kDifficultyPattern bytes), kTimeTickOffset (tail), the enum/kPatName/kPatText/kDetours order and each detour's `Orig<>(P_x)` index; a missing baseline fails unless `--write`. 17 mutation tests share one scan cache.
- **n4/n5.** `shell` logs `ret`; same id repeated: first sent, then one line per 64 repeats (`rep=<repeats so far>`), the count is flushed (`flush=1`) when the id changes.

| ev | Fields (after `ev n tid tick`) |
|---|---|
| attach | base, stamp, size |
| install | pass=0\|1\|2, on, off, hdr g act tick kill load reset |
| game_start | kind, ret, mode, map, diff, code, wpath |
| load_result | ok, code |
| complete | code, mode, mapid, diff, run, won, ret |
| title | idx, code |
| shell | msg, ret (first of a run); `msg rep` every 64th repeat; `msg rep flush=1` on id change |
| died | kind, src, code, ah, unit team squad fsq loc ch b7 bd (or `unit=- bad=1`), diff |
| hookdrop / reattach / unload / replaced | dropped=<names> (hookdrop only) |
Not done / unverified: m5, m6, m8, M1 (outside these files). The retry/hookdrop/pin changes are compiled and decision-tested, not run against a mapped halo2.dll.
