# QA (T2): observer merge, MH_ForgetHook, observe_logging switch

Reviewer: Opus, 2026-11-26, read-only on code. Fork 803571c (mcc-ap), root 4900b88. No game run, no harness against a mapped DLL.

**Verdict: GO for packaging to friends.** Blocker 0, Major 0, minor 4, nit 2.

## What was checked
- Line-by-line diff of `module_observer.cpp` against the pre-merge `h2_observe.cpp` / `h3_observe.cpp` (803571c^): scan, derive into a
  pending copy, identity re-check, pin only around create/enable, commit before any jump, `sameBuild` / ALREADY_CREATED / kStaleBuild,
  per-hook rollback (`MH_RemoveHook` on enable failure), report text, `install` fields, 2 s / 10 s retries, 20-slice integrity cadence,
  DropChanged / Full reattach, attach / replaced / unload messages. Same order, same console text, same telemetry text.
- Emit format: `obs::Msg` is the old builder with the tag as a `%s`; H2 `tick=` comes from `decorate` in the same position; H3 has none.
  `h2::Msg` / `h3::Msg` add no members (no slicing issue). test_module_observer pins both headers and truncation; test_h2/h3 unchanged.
- Intended differences, all safe: H2 unload now goes through RemoveHooks (pin fails because `GetModuleHandleExA` returns null or another
  handle, so no memory is touched) then forgets; H3 unload no longer nulls/restores the pipe pointer around the uninstall; Uninstall
  clears anchors (7b r3).
- `MH_ForgetHook`: under MinHook's own spin lock, checks `g_hHeap`, `FindHookEntry` + `DeleteHookEntry` only; never reads or writes the
  target, never frees the trampoline. Called only from `ForgetModule`, i.e. after RemoveHooks removed what it could under a pin with an
  identity match. MinHook's freeze/IP fix-up iterates the table, so dropped entries also stop it from touching the dead image.
  `MH_Uninitialize` (worker shutdown, normally not reached because MCC exits via ExitProcess) now runs to completion and frees all
  buffers, including the leaked slots; a leaked slot only belongs to an image that is gone, so nothing live calls through it.
- Off switch: atomic flag set from the pipe thread, read by the worker; when off, `Tick` returns before presence handling, and an
  attached observer does pinned RemoveHooks + ForgetModule (the same reviewed removal path as Uninstall, MinHook freezes threads).
  Window: hooks can exist from a Halo 2/3 load until ~500 ms after the pipe connects; they are observe-only and their lines go to the
  telemetry log only (`ap_bridge.cpp`: H2/H3 lines have no other effect). Harmless.
- CE: no CE hook file, `dllmain.cpp` or skull logic changed; the only DLL-side additions are the `OBSERVE: ` handler (sets the flag) and
  the observers. Pipe is length-prefixed, so the exact-match parser is right.
- Config: `ParseObserveLogging` skips line 1, last line wins, unknown values keep on, CR/blanks trimmed, empty file safe;
  `ConfigGameDir` strips CR; `ReplaceConfigGameDir` keeps settings (old one-line files work). Binary I/O, no size issue.

## minor
- m1. DropChanged sets `m_on[i]=false` without `MH_ForgetHook`, so a hook dropped for a foreign patch keeps an enabled MinHook entry; the m5 class (later different build at the same base gets kStaleBuild; `MH_Uninitialize` writes backup bytes) survives for that one rare path. Same as pre-merge; one-line fix: forget it there.
- m2. If `MH_RemoveHook` ever fails while pinned and identity matches, the entry is forgotten with the jump still live; at a later `MH_Uninitialize` its trampoline is freed. Practically unreachable (pinned VirtualProtect does not fail; shutdown is ExitProcess); note only.
- m3. PLAYTEST.md says "no Halo 2 / Halo 3 hook is ever installed" when off; with an early Halo 2/3 load hooks can exist briefly before `OBSERVE: 0` arrives (stage report already says so). Reword to "removed within ~100 ms of the setting arriving".
- m4. When off, a removal prints the console line but sends no `unload`/`hookdrop` telemetry event; the log just stops after `install`. Fine for friends; summarisers should not expect an end event.

- nits: n1 `g_pending` is file-scope per game (fine: worker thread only); n2 first H2/H3 session should show the same `[h2]`/`[h3]` install lines (no harness rerun here).

Gates: `tools/run-gates.ps1` 21 PASS, 0 FAIL (native-tests incl. test_module_observer). Before packaging: rebuild dist/ so DLL and launcher ship as a pair.
