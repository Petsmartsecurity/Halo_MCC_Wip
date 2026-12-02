# Next play session: Halo 3 locking + ODST observe (prepared while you were away)

One session covers both. Build: `dist\HaloAP-release` (rebuilt 2026-12-02 with Halo 3 locking 8.H3.B2, the CE reload fix and
the ODST observe build 8.ODST.O). Telemetry goes to the newest `dist\HaloAP-release\haloap_telemetry_*.jsonl`.

**Server:** the Halo 3 test room. If the Terminal tab "AP server H3" is still running, use it; otherwise ask Claude to start it
(seed `playtest/seed-h3/AP_43676956537644212703.zip`, port 38282). Connect: **`ws://localhost:38282`**, slot **H3Test**, password Enter.
You own Sierra 117 and The Storm; every other Halo 3 mission is locked. Never type in the launcher window (Enter quits it).

## Part 1: Halo 3 locking (about 20 min)
Follow `playtest/PLAYTEST-h3-locking-2026-12-02.md` (locked Crows Nest refused, Sierra 117 chapter checks, finish it -> back to menu,
The Storm, return to the MCC menu + CE + Halo 3 again with no `ALREADY_CREATED`). Full expectations: `docs/PLAYTEST.md`
"Halo 3 lock and checks session".

## Part 2: ODST observe (as long as you like; nothing is locked or checked in ODST)
Follow `docs/PLAYTEST.md` section "Halo 3: ODST observe-only session" with these substitutions: use this build and this
server/slot (not the Telemetry seed / Start-Playtest.cmd), and the telemetry is in `dist\HaloAP-release`.
Most useful, in order: the 14 `[odst] hook ... installed` lines; the mission list (11 rows?); one hub walk to a beacon; one
flashback played to the end from the hub (what loads next?); a couple of audio logs; die/revert/restart/quit once; return to the
MCC menu and come back (hooks re-install). Optional: one Firefight round.

## Afterwards
Quit MCC from its menu, then the launcher. Paste the DLL console here; Claude reads the telemetry, the server log, and folds ODST
with `tools/odst/summarize_telemetry.py`.
