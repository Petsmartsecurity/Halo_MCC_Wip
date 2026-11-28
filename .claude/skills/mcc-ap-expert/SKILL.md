---
name: mcc-ap-expert
description: Expert on the MCC-AP mod codebase (spencer2585/MCC-AP, forked at Claude Root/halo-ap/mcc-ap): the injected HaloAP_DLL (MinHook detours, pattern scans), the HaloAP_launcher (AP client via apclientpp, named-pipe server), the xinput proxy loader, the pipe message protocol, location ID maps, building with MSVC and packaging releases. Use when adding a hook, a check type, or a pipe message, or when diagnosing a crash or a lost check.
---

# MCC-AP mod expert

Fork: `mcc-ap/`, a folder of the single project repo (Petsmartsecurity/Halo_MCC_Wip, branch main; the fork's history was merged in with git subtree on 2026-11-28). Upstream is spencer2585/MCC-AP; to take upstream changes use `git subtree pull --prefix=mcc-ap https://github.com/spencer2585/MCC-AP master` (user's OK first). Upstream ref: `upstream/MCC-AP`.

## Architecture (verified by reading source, upstream 3a5a530, v1.2.2)
- `proxy_xinput1_3_DLL/` — fake xinput1_3.dll the launcher stages into the game so MCC loads the mod.
- `HaloAP_DLL/` — runs inside `MCC-Win64-Shipping.exe`. `dllmain.cpp` worker thread: MinHook init, connects
  to pipe `\\.\pipe\HaloAP`, waits for `halo1.dll`, installs hooks, then polls every 2 s for halo1.dll reload or
  engine-object change and reinstalls hooks. Only Halo CE hooks exist today.
- Hooks find targets by byte pattern (`pattern_scan.cpp`, first match wins, module-scoped) plus a few hard-coded
  offsets (e.g. `kCurrentMissionNameOffset = 0x1BE9C80` in halo1.dll) that break on any game update.
- `HaloAP_launcher/` — console app: AP connection (`ap_bridge.cpp`), pipe server, stages/cleans mod files.
  Location maps in `Data/mission_map.h`, `Data/chapter_map.h`.

## Pipe protocol (DLL -> launcher)
`HELLO: ...`, `MISSION_LOAD: path='levels\x\x'`, `MISSION_COMPLETE: <code>`, `CHAPTER:<idx>`,
`LOCATION_CHECKED: <id>` (generic, used by skulls — reuse it for kill checks; no launcher change needed).
Launcher -> DLL: `ITEM_RECIVED: <id>` (sic), `COMPLETED:<i,..>`, `FINAL_MISSION:<i>`, `SKULLSANITY: <n>`.

## Launcher behaviour after Phase 2 (fork)
- Checks go into `PendingChecks`, persisted per server+slot as `haloap_pending_<hash>.txt` next to
  `haloap_config.txt`. They leave only when the server reports them checked. On connect, IDs that aren't
  slot locations are dropped. The pipe thread only queues; the Poll thread owns `m_client` (sends, GOAL).
- All parsing is in `pipe_protocol.{h,cpp}` (std::optional, never throws), unit-tested in `mcc-ap/tests/`.
- `load_level_solo` hook removed (ADR-002). New signatures: `tools/shared/ghidra_sig.ps1`.

## Known risks (see LESSONS.md for details)
- Every signature is now unique in its module (PLAN 2.3 done); the gate has no exceptions left.
  Hard-coded RVAs are tracked in `data/hardcoded_offsets.json`. Generated thunks (e.g. the 81 Scaleform
  binding functions) can't be told apart by bytes alone, so use a name table or a caller instead.
  Run `python -I tools/shared/check_hooks.py mcc-ap <MCC dir>` after any MCC update or hook change.

## Rules for new hooks
1. Pattern must match exactly once in its module (hook-symbols gate). Prefer patterns over offsets;
   if an offset is unavoidable, derive it from a pattern (RIP-relative operand), never hard-code.
2. Detours call the original first or last as the existing hooks do, never skip it, and never block:
   send with `SendAsync` only.
3. All game-memory reads in a detour go through `__try/__except` or validated pointers (see skull_hook).
4. Every new message type gets a parser unit test on the launcher side.

## Build
Requires Visual Studio 2022 (MSVC v143, Windows SDK) — `MCC AP.slnx`. Not installed on this machine yet
(open decision for the user). Until then, C++ changes are reviewed, never "verified".

## Peers
See `../halo-ap-orchestrator/ROSTER.md`. Lessons: `LESSONS.md` here.
