# Playtest 2026-12-04: ODST observe (Part 2 of PLAYTEST-next-session) + first DLL log

Sources: `%LOCALAPPDATA%\HaloAP\haloap_dll_20261204-000500.log` (646 lines, the new console tee: works, no paste needed),
`dist/HaloAP-release/haloap_telemetry_20261204-000505.jsonl`, `tools/odst/summarize_telemetry.py`. User closed MCC from its
menu at the end. Reach: menu only. DeathLink: not played.

## ODST results
| Item | Evidence | Result |
|---|---|---|
| 14 ODST hooks install, re-install after menu round trips | install pass 0 x6, `re-attaching` on identity change | PASS |
| Hub walk to a beacon | h100 Legendary, segments intro -> beacon_room, `beacon id=4ed` | PASS |
| Flashback from the hub | `level_advance id=4ed` in h100 -> sc100 (Tayari Plaza) loads | PASS |
| Flashback end -> back to the hub | sc100 `level_advance id=529` -> h100 segment `h100_post_sc100` | PASS: completion comes from level_advance, as designed |
| Hub never counts as a completion (#19) | h100's level_advance is the flashback entry; hub exit id 0x4ED must map to no location (ODST B) | data as expected |
| Chapter titles | sc100 idx 0,1,2 (twice), h100 0,1,2, sc110 0,1,2 | PASS |
| Revert / quit | 7 reverts, 4 quits: no level_advance from either | PASS |
| sc110 (Uplift Reserve) loads from the menu | load Legendary, quit | PASS |
| Audio logs | no `audio_log` lines | NOT SEEN (none picked up?) |
| Firefight | not played | - |
| Mission list row count | not recorded (UI only) | ask the user |

Summariser anomaly "gp before any start line": 2 gp lines at the main menu (src=other); harmless.

## New finding: the launcher crashes every time MCC exits
Windows Application log: `HaloAP_launcher.exe` fault 0xc0000409 in ucrtbase.dll (P9=7, fast-fail = `abort()`), at
2026-12-03 23:49:33 and 2026-12-04 01:02:27, each ~3 s after the DLL pipe disconnects on a normal MCC quit. Same signature
as the earlier CE crash on the launcher's Enter-to-quit path. Likely `std::terminate` at shutdown (a joinable `std::thread`
destroyed, or an exception escaping a thread). Telemetry and the DLL log are flushed before it, so no data is lost, but the
launcher should exit cleanly. Plan item: fix the launcher shutdown path (C++, full gate).
