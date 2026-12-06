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

## Still open for Reach observe
Mission-list row count (12 expected), a restart and a quit, the CE -> Reach -> CE -> Reach round trip.
