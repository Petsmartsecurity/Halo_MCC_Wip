# PLAN 8.FX F3b QA: Halo 2 timed-skull cells (Opus T2 review)

Scope: uncommitted diff + `h2_skull_live.{h,cpp}`, executor report `phase8-fx-F3b.md`. Read-only; Ghidra re-checked on halo2.dll.

## Gates and tests (all green)
- repo unit 204 OK; apworld 215 OK (1 skip); native tests OK (skull live 206, effects 1185); `build-mod` compiles (HaloAP.dll).
- hook-symbols 0 errors (69 sigs, `kSetSkullsPattern` 0x523a0, 1 caller); h2-effect-commands 10 H2 cells (6 skull) 0 problems;
  effect-commands / effect-natives 0 problems. Golden files untouched. EFFECT_SUPPORT gains "H2" for exactly 81012/81014/81108/81109/81110/81112 (no 81111).

## RE re-verified (Ghidra)
- 0x523a0: `push rdi; sub rsp,50h; mov [rsp+20h],-2 (EH state); mov rdi,rdx; call skull_reset 0x6efc80; ... rcx <- [[rdi]]`. `this` (rcx) is never
  read, r8/r9 are dead (the decompiler's `param_3/4` go to 0x8e4e0, which is a 2-arg `vector[i]` getter), no XMM, void; caller 0x5c2f0 ignores rax.
  The 2-arg pass-through is exact.
- Only caller 0x5c2f0 (`if (param_2 == 1)`), reached only by a computed call in 0x4e5d0 through PTR 0xe244b8 (the Saber `HaloMng` binding registered by 0x55080).
  Thread and timing cannot be derived statically.
- skull_reset 0x6efc80 has no other code caller (its other xrefs are .pdata / chained-unwind .rdata at 0xdaf984). So nothing zeroes 0x15f25f0 on a restart,
  revert or mission change; only a fresh module does (the DLL reloads on menu return).
- 0x38a00 (sole caller 0x39ce0, engine launch: memcpy of MCC settings to 0x1a840a0, then apply `*(u64*)(blob+0x48)`) sets only, never resets. Its bit-to-id map
  gives the six rows: Bandana bit2->15, Black Eye 3->8, Blind 4->6, Catch 7->9, Famine 11->4, GBP 16->1. h2-effect-commands ties each to
  `debug_ice_cream_flavor_status_*` storage = 0x15f25f0+id (.data). All agree with the research.
- Telemetry (coop A/B 11-27, release 11-28 173415, playtest 11-25): `skull_apply` fires once per module on a launch thread (tid differs from game_start),
  1.5-2.1 s before the `mainmenu` game_start and 26-47 s before the first campaign game_start. It does not fire for the 4 later missions in one module (coop)
  or for a `kind=reset` restart (11-25). mask=0 in every session, so no data shows how the player's selected skulls arrive.

## Gate deviation verdict: ACCEPT (keep the fallback, do not hold)
- Static evidence says the player's MCC skull selection is in the array before any campaign arm (0x38a00 at launch), and no restart, revert or mission change
  clears it. A prior read at "armed + 5 s" therefore sees the player's skulls. Holding instead would make every H2 skull item wait forever if MCC never
  calls SetActiveSkulls in a campaign, which is plausible for a Saber-script binding.
- The fallback decides almost every apply: the queue's 8 s post-load wait is longer than 5 s, so the "seen" path matters only for a SetActiveSkulls in flight.
- Residual risk: only a SetActiveSkulls that lands AFTER our write (reset, then the player's list). Our byte is wiped (the trap ends silently). If that list
  includes the same skull and the prior read was 0, expiry writes 0 and switches the player's skull off. This needs all three: an unproven late call, a
  selected skull, and the same trap. Estimate: well under 1 per session; mild impact (no crash, one skull off until the next mission load). See m1.

## Blocker
None.

## Major
None.

## Minor
- m1 (recommended before friends' release): harden ownership against a late SetActiveSkulls. In `Apply`/`Undo`, count a skull as Owned when its bit is set in
  MCC's persisted mask (0x1a840a0+0x48, written by 0x39ce0's memcpy; new anchor + bit->id map from 0x38a00). Also confirm `skull_set` vs `game_start` order in
  playtest check 1, with a skull selected in MCC (mask != 0).
- m2: h2_observe.cpp:579-581 / :561-563: `H2SkullApplyBegin/End` are not exception-safe. If the original unwinds (0x523a0 has an EH frame), `g_inflight` stays >0 and
  H2 skulls wait for the module's lifetime. This fails safe; an RAII guard costs nothing.
- m3: skull_live_logic.h:190-196 / ADR amendment overstate the "seen" path (fallback 5 s < queue wait 8 s). Say the effective rule is "8 s after load, no apply in flight".
- m4: h2_skull_live.cpp:24 / :59: `Avail()` returns Unsupported after a pass-0 Commit without `skullMod`, so an item applied before the 2 s / 10 s retry is
  Skipped for good. Install precedes missions by minutes, so this is theoretical.
- m5: h2_skull_live.cpp:73,83: module identity is the base from `GetModuleHandleA` (inherited from CE). Telemetry shows halo2.dll reloading at the SAME base
  (0x7ffec8900000), so a write racing a reload would pass. This is mitigated because writes happen only while `g_game==H2`, which quit and complete clear first. Note only.
- m6: data/h1/ce_symbols.json: key reorder only (kAiCountPattern), no value change. Spurious diff: drop it or say why.
- m7: tools/h1/check_effect_commands.py:303 counts H2 skull rows ("12 skull" for 6 CE cells). Count CE rows only.

## Checked, no finding
SkullBookT<N> (CE alias identical, bounds per N, `:off` only for weSet, merge rewrite without re-read, instance-dead records); unload = identity 0 first, then
DropAll, nothing written; install order (Publish before hooks exist, Forget before the next module's hooks, no gate reset at install, retry Commit keeps
records); restore at H2 load/end/complete/shell 2/0xD; revert undo via the queue; co-op hold covers skull cells (test); writable-section VirtualQuery; SEH byte r/w.

## Verdict: GO-with-fixes (0 Blocker, 0 Major, 7 Minor; m1 + m2 before the H2 playtest sign-off).
