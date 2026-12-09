# Playtest: Halo 3 kill checks (8.H3.K), first run

> Folded into `PLAYTEST-combined-2026-12-10.md` (one seed, roles A/B/C). Use that sheet to play; this one stays as the detailed reference.

What this tests: the mod counts Halo 3 enemy kills and sends a kill check every 5 kills. The rule that decides "this was an
enemy" is a best guess from the game files (ADR-010); if the guess is wrong, **no kill checks arrive at all**. That is the
main thing to find out. Until this passes, Halo 3 kill checks are filler-only in every seed.

## Setup
- Seed: `playtest/seed-h3-kills/` (slot **H3Kills**, local throwaway, no password). Needs the 1.2.14 build in
  `dist\HaloAP-release` (rebuilt by the full gate).
- Server: run in a PowerShell window and leave it open:

  ```powershell
  $env:SKIP_REQUIREMENTS_UPDATE='1'; cd "C:\Users\jwmew\Claude Root\halo-ap\.toolchain\ap-run"; ..\ap-venv\Scripts\python.exe MultiServer.py (Get-ChildItem ..\..\playtest\seed-h3-kills\AP_*.zip | Select-Object -Last 1).FullName --host localhost --port 38281
  ```
- Launcher: `dist\HaloAP-release\HaloAP_launcher.exe`, connect to `ws://localhost:38281`, slot `H3Kills`.

## Runs
1. **Sierra 117 on Normal**, start to finish. Kill normally; let the Marines fight too.
2. If you have time: **Crows Nest on Legendary** (or any mission with Flood: Floodgate).

## What to note (rough is fine)
1. **Do checks arrive?** The server window shows `H3Kills sent ... (Sierra 117 - 5 Kills)` and so on. Roughly how many
   enemies had you killed when the first one came?
2. **How many kill checks** by the end of the mission (the server window or the launcher's list).
3. Anything that looked wrong: a check after killing a Marine, many checks at once, or none for a long fight.
4. Did the game stutter or crash at a kill? (it should not; every read is guarded)

## When done
Quit MCC from its menu, then the launcher, then Ctrl+C the server. Tell me 1-4. I read the DLL log
(`%LOCALAPPDATA%\HaloAP\haloap_dll_<stamp>.log`, the `died ... kc=` lines say why each death counted or not) and the
server output myself.

## Pass
Kill checks arrive during Sierra 117, none for Marine deaths, and the total is in line with the kills you made
(the last check needs about 55% of the enemies the map can spawn). Then Halo 3 kill checks may hold progression.
