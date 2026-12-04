# Next play session: Halo 3 locking + ODST observe + Reach observe (prepared while you were away)

One session covers all three; do them in any order and stop whenever. Build: `dist\HaloAP-release` (rebuilt with Halo 3
locking 8.H3.B2, the CE reload fix, the ODST observe build 8.ODST.O and the Reach observe build 8.REACH.O). Telemetry goes to the newest `dist\HaloAP-release\haloap_telemetry_*.jsonl`.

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

## Part 3: Halo Reach observe (as long as you like; nothing is locked or checked in Reach)
Follow `docs/PLAYTEST.md` section "Halo Reach observe-only session" with the same build and server. Most useful: the
`[reach] hook ... installed` lines; the `[nav] Button:` line when you open Reach (its exact label matters for the mission filter);
one mission played to the end (completion must come from the win script); a chapter title or two; revert/restart/quit once; and
a CE -> Reach -> CE -> Reach round trip through the MCC menu (hooks re-install, no `ALREADY_CREATED`). Optional: one Firefight round.

## Part 4: DeathLink in CE (separate room; about 20 min)
Seed `playtest/seed-deathlink/AP_54324302837424848447.zip` (two CE slots `DLTestA`, `DLTestB`, both `death_link: true`). Ask
Claude to start its server on **port 38283** (38282 is the Halo 3 room). You play `DLTestA` with the launcher
(`ws://localhost:38283`); Claude or you run the probe as `DLTestB`:
`python -I tools\shared\ap_deathlink_probe.py 127.0.0.1:38283 DLTestB` (type `send` + Enter to kill A; `quit` to leave).
Follow `docs/PLAYTEST.md` "DeathLink session" with port 38283 in place of 38282. Most important: one death of yours shows up at
the probe exactly once (and a revert / quit / restart never does), and a `send` from the probe kills you once, also in a Warthog.

Part 1 (Halo 3 locking) PASSED 2026-12-03 (`docs/stage-reports/playtest-2026-12-03-h3-locking.md`). The build now also writes
the DLL console to `%LOCALAPPDATA%\HaloAP\haloap_dll_<time>.log` (rebuilt 2026-12-03 23:58).

## Afterwards
Quit MCC from its menu, then the launcher, and tell Claude you're done: no paste needed. Claude reads the DLL log, the telemetry
and the server log, and folds ODST with `tools/odst/summarize_telemetry.py`. If the DLL log is missing, paste the console as before.
