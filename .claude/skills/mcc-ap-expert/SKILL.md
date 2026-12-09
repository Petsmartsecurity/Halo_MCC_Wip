---
name: mcc-ap-expert
description: Expert on the halo-ap AP build itself - the MCC-AP fork at Claude Root/halo-ap/mcc-ap: the injected HaloAP_DLL (MinHook detours, pattern scans, per-game observers, effects, DeathLink, console log), the HaloAP_launcher (AP client via apclientpp, pipe server, pending checks, telemetry, DeathLink amnesty), the apworld halo_mcc (options, ids, version gates), gates, building with MSVC, packaging releases, generating seeds and running local test rooms. Use when adding a hook, check type, option or pipe message, cutting a release, running a playtest room, or diagnosing a crash or a lost check.
---

# MCC-AP build expert (launcher + DLL + apworld)

Fork `mcc-ap/` = folder of the single repo (Petsmartsecurity/Halo_MCC_Wip, branch main; subtree of spencer2585/MCC-AP since
2026-11-28; upstream pull = `git subtree pull --prefix=mcc-ap https://github.com/spencer2585/MCC-AP master`, user's OK first).
Game-specific facts live in the per-game experts (`halo1/2/3/3odst/reach-expert`); AP protocol in `archipelago-expert`.

## Layout
- `HaloAP_DLL/` inside `MCC-Win64-Shipping.exe` (loaded by `proxy_xinput1_3_DLL`). `dllmain.cpp` worker: MinHook, pipe
  `\\.\pipe\HaloAP`, polls modules every 2 s, (re)installs hooks per loaded game. `hooks/`: CE (kill_hook, mission_*, chapter_title,
  skull, effects*), `h2_observe*`, `h2_skull_live`, `h3_observe*`, `odst_observe*`, `reach_observe*`, shared gen3 layer
  (`gen3_lock_logic.h`, `gen3_live_logic.h`, `gen3_post.*` = HS post via engine vtable slot 9, `module_observer*`, 16-hook cap
  `kMaxHooks`), `deathlink*`. Pure logic lives in `*_logic.h` headers so native tests cover it.
- `console_log.{h,cpp}` + `console_log_fi.h` (forced include `/FI`, `#define printf HaloAP_Printf`): every DLL console line is
  teed to `%LOCALAPPDATA%\HaloAP\haloap_dll_<stamp>.log` (hh:mm:ss.mmm stamps, 64 MB cap). Ask the user for that file, not a paste.
- `HaloAP_launcher/`: `ap_bridge` (apclientpp; Poll thread owns `m_client`), `pipe_server`/`pipe_protocol` (never throws, unit
  tested), `pending_checks` (`haloap_pending_<hash>.txt` per server+slot; drop only when server confirms), `kill_tracker`,
  `effect_cursor`, `game_progress`, `deathlink_policy`, `deathlink_amnesty` (`haloap_amnesty_<hash>.txt`), `telemetry_log`
  (`dist/HaloAP-release/haloap_telemetry_*.jsonl`), `compat` (version handshake). Exit: `haloap::ScopedThread` joins
  `apPollThread`; a `SignalOnExit` guard covers early `return 1` paths (fix for the exit crash, 2026-12-05).
- `apworld/halo_mcc/`: `mcc_options.py`, `generate_early.py` (launcher-version requirements), `data/*_location_data.py`
  (id = game digit scheme: CE 1, H2 2, H3 3, ODST 5 ...), `halo2_skull_data.py`. Non-CE games are behind `HALOAP_EXPERIMENTAL=1`.

## Pipe protocol
DLL -> launcher: `HELLO`, `MISSION_LOAD`, `MISSION_COMPLETE`, `CHAPTER`, `LOCATION_CHECKED: <id>`, `H2:/H3:/ODST:/REACH: ev=...`
telemetry lines, DeathLink death lines. Launcher -> DLL: `ITEM_RECIVED` (sic), `COMPLETED`, `FINAL_MISSION`, `SKULLSANITY`,
lock lists, `DEATHLINK_SEED` (keeps DeathLink hooks installed even with `observe_logging=0`), DeathLink kill requests.
`KILL:` / `ERASE:` lines carry an optional `game=<digit>` key (CE lines have none = game 1; ADR-010); the launcher derives the game from the mission code. Every new message gets a parser unit test.

## DeathLink (ADR-008 + DL4/DL5 addenda; research `docs/research/deathlink-all-games.md`)
One system across all games: one amnesty counter (`death_link_amnesty` 1..20, N deaths per send, persisted per seed+slot,
offline-dropped deaths not counted). Send = per-game `unit_die` pre-hook (CE own path; H2 0x8f6a90, H3 0x354f70, ODST 0x399750,
Reach 0x489aac); unreadable kill flag (0xFF) never sends. Receive = self-checking HS `unit_kill` line (H2 `H2PostHaloScript`,
gen3 post channel); pending kill dropped on game/mission epoch change. Co-op held. Reach Lone Wolf 10 s hold.
Version rules: launcher >= 1.2.11 for DeathLink, >= 1.2.12 if amnesty > 1, >= 1.2.13 if any non-CE game is on with DeathLink.
Status: CE playtested PASS (send/receive/burst/amnesty/vehicle); H2/H3/ODST/Reach built + QA'd, NOT playtested.

## Effects: ADR-005 (items) / ADR-006 (framework: effect table, queue, native calls, cursor). Gates `effect-commands`,
`h2-effect-commands`, `reach-effect-commands`, `effect-natives`.

## Gates (`powershell -File tools/run-gates.ps1 [-Fast]`)
unit-tests, build-fingerprint, hook-symbols, **hook-callers** (`tools/shared/check_hook_callers.py` + `x64_liveness.py`, ~31 s:
no detour may clobber a volatile register a caller keeps live; walks callers/callees, covers MCC exe hooks too), hardcoded-offsets,
effect-commands, h2-effect-commands, reach-effect-commands, deathlink-commands, effect-natives, h1-catalog, generated, apworld-tests; full adds mod-build,
native-tests, release-package. `-Fast` per change; full before any push and after C++/packaging changes. Use
`SKIP_REQUIREMENTS_UPDATE=1`.

## Hook rules
1. Pattern unique in its module, or derived from one (RIP operand); hard-coded RVAs only via `data/hardcoded_offsets.json`.
2. **Never C++-detour a small directly-called function** (Reach R10 crash); prefer HS-table evaluates / indirect entries;
   `check_hook_callers.py --extra <rva>` before designing.
3. Call the original, never block (SendAsync), guard memory reads (`__try`).

## Release + playtest flow
- Build: VS 2022 (MSVC v143) `MCC AP.slnx` (installed; mod-build gate builds it). Package: `tools/package-release.ps1` (the
  release-package gate only CHECKS, it does not repackage), then `release_pack.py check`. User launches
  `dist/HaloAP-release/HaloAP_launcher.exe`.
- Seeds: `.toolchain/ap-run` Generate.py with `HALOAP_EXPERIMENTAL=1` (`worlds/halo_mcc` is a junction to the apworld); slot yamls
  in `playtest/players-*`, outputs `playtest/seed-*`. Rooms: `upstream/Archipelago` MultiServer, **start one at a time**
  (concurrent starts race on host.yaml). DeathLink probe only on localhost with `DLTest*` slots; never Connect as a real slot.
- Crashes: dumps in `%LOCALAPPDATA%\CrashDumps`; parse with a scratch minidump reader (exception record, registers, stack scan for
  module+offset) and match against hook RVAs. No HaloAP frame on the stack does not clear us (R10 lesson).

## Open (2026-12-06)
All-games DeathLink playtest (seed `playtest/seed-deathlink-all`, slots `players-deathlink-all`); 8.UI shared hide-locked-missions
filter (non-CE lists log `0 allocs`); 8.REACH.A apworld row; many local commits unpushed (push needs the user's OK).

## Peers
`../halo-ap-orchestrator/ROSTER.md`. Lessons: `LESSONS.md`.
