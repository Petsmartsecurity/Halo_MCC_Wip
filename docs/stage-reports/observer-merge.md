# Observer merge + observe_logging switch (ponytail audit findings 2 and 4)

Executor report, 2026-11-26. Behaviour-preserving refactor of the Halo 2 / Halo 3 observe hooks plus an off switch.

## What changed (mcc-ap, branch feature/killsanity)
- New `HaloAP_DLL/hooks/module_observer.{h,cpp}`: `obs::ModuleObserver` owns module watch (attach / replaced / unloaded), unique signature
  scan, pinned MinHook create+enable with rollback, 2 s / 10 s retries, ~2 s integrity check (DropChanged / Full reattach), uninstall,
  `n=` sequence numbers, drop counter, `SendAsync`, RVA formatting. `module_observer_logic.h` holds the pure parts (line builder,
  `DecideReattach`, `ClassifyPresence`, `RetryDue`, `IntegrityDue`, `AppendName`, call-site scan).
- `h2_observe.cpp` 934 -> 608 lines, `h3_observe.cpp` 869 -> 545. They keep signatures, offsets, anchors, detours, the Derived/anchor
  computation and what each line says; they describe themselves to the engine with one `ObserverSpec` (callbacks: decorate, derive, commit,
  clear, missing, report, installFields). `h2::Msg` / `h3::Msg` are thin classes over `obs::Msg` with tag "H2"/"H3": line format unchanged
  (tests pin it). Tables (`enum Pat`, `kPatName`, `kPatText`, `kDetours`, `RipLoad`, `k*Offset`) stay in the game files, so `h2_symbols.py`,
  `test_h3_observe.py`, `check_mod_patterns.py` needed no change (the files still contain `GetModuleHandleA("halo2.dll")` / `"halo3.dll"`).
- QA 8.H3.2 m5 (both games): new `MH_ForgetHook` in the vendored MinHook (30 lines, marked as a HaloAP addition) drops an entry without
  touching memory and leaves the trampoline allocated. `ForgetModule` now forgets every installed hook, so an unload, replace or full reattach
  no longer leaves "enabled" entries for an unmapped image (they made `MH_Uninitialize` stop and could write old bytes into a later mapping at
  that address, and the stale-build path kept hooks off). Before, H2 never tried to remove on unload and H3's removal could never pin.
  `Uninstall` also clears the anchors now (QA 7b r3).
- Off switch: `observe_logging=0` below the game path in `haloap_config.txt`. Launcher reads it (`shared/observe_setting.h`, also used by
  the DLL), prints the state, sends `OBSERVE: 0|1` after the pipe connects; `pipe_client.cpp` sets `obs::SetObserveLogging`. Off: `Tick`
  never attaches, and removes hooks if a late message arrives. Default on (also with an old launcher that sends nothing).
  `SaveGameDir` no longer drops setting lines; `LoadSavedGameDir` strips a CR so a Notepad CRLF file does not put `\r` in the path.
- Docs: FRIENDS-SETUP.md section 6 (one sentence), PLAYTEST.md new section "Switching the Halo 2 / Halo 3 observe logging off".

## Tests and gates
- New `mcc-ap/tests/test_module_observer.cpp` (80 checks): line bytes for H2/H3 incl. truncation, reattach/presence/retry/integrity
  decisions, call-site scan, `AppendName`, setting wire format and config parsing (CRLF, typos, last wins, line 1 never a setting), game-dir
  save keeps settings, and `MH_ForgetHook` against a real VirtualAlloc'd page that is freed (RemoveHook fails with MEMORY_PROTECT, Forget
  succeeds, a new mapping at the same address can be hooked, `MH_Uninitialize` returns OK).
- Only root-repo change outside docs: one added line in `tools/build-native-tests.ps1` to build that test (links the vendored MinHook C files,
  so that line uses /W3 without /WX). Existing tests untouched: test_h2_observe 128, test_h3_observe 49 checks green.
- `tools/run-gates.ps1`: 21 PASS, 0 FAIL.

## Not verified
- No game run and no scratch harness against a mapped halo2.dll / halo3.dll (the QA harness of 7b/8.H3.2 was not rebuilt). The engine
  code is a transcription of the QA'd passes; the first H2 / H3 session should show the same `[h2]` / `[h3]` install lines and `install`
  events as before. A T2 QA on this injected-code refactor is advisable (harness: attach, unload, reload, foreign patch, forced scan failure).
- Race: with default-on, an old launcher or a very early Halo 2 load can install hooks before `OBSERVE: 0` arrives; the next tick removes them.
- Halo 2 unload now takes the new retire path (real removal only if identity still matches, else forget).
