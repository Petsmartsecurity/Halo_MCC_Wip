# Playtest 2026-12-05: Reach observe (Nightfall) + MCC crash after the win

Sources: telemetry `dist/HaloAP-release/haloap_telemetry_20261205-234040.jsonl`, DLL log
`%LOCALAPPDATA%\HaloAP\haloap_dll_20261205-234035.log`, Windows Application log, crash dump
`%LOCALAPPDATA%\CrashDumps\MCC-Win64-Shipping.exe.50048.dmp` (parsed with a minidump reader in the session scratchpad).

## Reach observe: what worked
- Nightfall (m30, map 5030, Normal) loaded; segments m30_01..m30_06 logged; 2 reverts (no completion from either).
- Chapter titles: three real chapters (`changed=1`, store e3c, e3d, e3e); the second call of each title (post=0) is filtered, as designed.
- Completion: `won first=1 src=script counts=1 ret=1b0851 time=60`, i.e. from the win script, exactly the path ADR-007 uses.
- The launcher did NOT crash when MCC died (no HaloAP_launcher fault in the Application log): the exit fix (2de2d8c) held on the pipe-drop path.

## The crash
- 2026-12-06 00:02:40, ~14 s after the won line: `mcc-win64-shipping.exe` access violation 0xc0000005 in `haloreach.dll+0x86ca6`
  (build stamp 68a0efe1), read of 0x7ffe75b60000.
- Faulting instruction `mov rax,[rdx+rcx*8]` then `call rax`: rdx = haloreach+0xc1b040 (a function-pointer table), index
  rcx = (int16)r8w * 0x59 + 4 = (int16)0x9b14 * 89 + 4, i.e. negative. Shape of a HaloScript type-cast / dispatch table
  indexed by a value type, with a garbage type word 0x9b14.
- Faulting thread stack (8000 qwords scanned): 17 haloreach.dll frames (top: +85eb2, +85a51, +80030, +850d9, +577ef),
  kernel32/KERNELBASE, and **no HaloAP.dll frame**. The crash did not happen inside one of our detours.
- Our Reach hooks are observe-only (reads under SEH, every register forwarded); none of the hooked RVAs (a411c, a2e80, 16658,
  35464, 59330, 1b45b4, f1bc, 6aa488, 6a8828, db578) is on the crashing stack.

## Verdict
Not proven either way. Nothing points at HaloAP, but an earlier side effect cannot be ruled out from one dump.
Discriminating test: finish Nightfall (or any Reach mission) again with the Reach hooks off (`observe_logging=0` in
`dist/HaloAP-release/haloap_config.txt`, which removes the Reach observer entirely) or without the launcher. Crash again = a
vanilla MCC/Reach bug; no crash = ours, then bisect the hooks (title evaluate and won are the script-side ones).
Also worth a second Reach mission to the end with hooks on: one crash on Nightfall may be mission-specific.

## Second session (2026-12-06, telemetry `haloap_telemetry_20261206-000649.jsonl`)
- User: Reach list shows **12 missions** (as expected). Winter Contingency (m10, Heroic) to the end: `won src=script counts=1`,
  no crash; the game auto-advanced to ONI Sword Base (m20) after the ending (change src=queue 74 s after the win).
- m20 restart/quit: `revert ret=35587 flags=0` + `won src=forced lost=1 counts=0` (the forced end path, correctly NOT a
  completion), then quit to the menu.
- Then, starting **ONI Sword Base again** from the menu (user correction 2026-12-06; first draft said Tip of the Spear): MCC crashed (00:32:10) **before** our change hook logged the load.
  Fault: `ntdll.dll+0x55ccb` (heap), read 0xc24e3f50, on a render thread: 14 d3d11.dll + 94 nvwgf2umx.dll (NVIDIA driver)
  frames, no haloreach and **no HaloAP.dll frame** (dump `MCC-Win64-Shipping.exe.28956.dmp`).
- No common mission: Nightfall's ending cinematic, then re-starting m20 from the menu. Two different places (Reach's script
  engine, the GPU driver's heap), neither with a HaloAP frame. Both after ~20-25 min of Reach in one MCC run. Heap corruption
  would explain both; so would a driver / MCC fault. The ODST session (same build, ~1 h) did not crash.

## Next discriminating tests (in order)
1. `observe_logging=0` (Reach hooks off): play Reach for ~30 min with a few mission loads / restarts / quits. A crash = not ours.
2. If no crash with hooks off: hooks back on, same routine, and bisect the hooks if it crashes.
3. Independent of the user: code audit of the Reach observer + the new console tee for out-of-bounds writes (Msg formatting,
   FormatRaw, ReadSegmentName, chapter dedupe set).

## Still open for Reach observe
The CE -> Reach -> CE -> Reach round trip.

## Retest after the fix (2026-12-06, build e9a55fa, telemetry `haloap_telemetry_20261206-121648.jsonl`): PASS
- Nightfall on Legendary to the end, 12 reverts on the way: exactly one `won first=1 src=script counts=1` (now from the HS
  evaluate, ret 0x85a51 = the HS dispatcher), **no crash**; auto-advance to Tip of the Spear (m35).
- Tip of the Spear: restart (`restart` + `start kind=reset`), quit (forced end `revert ret=35587`, no won line, as designed now),
  start again, quit; Long Night of Solace (m45) start + quit. No crash.
- Windows Application log: no MCC fault and **no HaloAP_launcher fault** after the normal exit: the launcher exit fix
  (2de2d8c) is confirmed on a real MCC quit. No new crash dumps.
- Not covered: the CE -> Reach -> CE -> Reach round trip.
