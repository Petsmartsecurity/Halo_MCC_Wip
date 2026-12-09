# Halo 3 release playtest (experimental exit), 2026-12-07

> Folded into `PLAYTEST-combined-2026-12-10.md` (one seed, roles A/B/C). Use that sheet to play; this one stays as the detailed reference.

Why: the audit (`docs/research/experimental-audit.md`) found two Halo 3 paths never played: winning a mission whose NEXT
mission is unlocked (rule D9: always back to the menu), and finishing the game's final mission (the goal). This is about
20 minutes: one run of Sierra 117.

**Setup**
- Server (local, throwaway slot **H3Release**, no password): run in a PowerShell window and leave it open:
  ```powershell
  $env:SKIP_REQUIREMENTS_UPDATE='1'; cd "C:\Users\jwmew\Claude Root\halo-ap\.toolchain\ap-run"; ..\ap-venv\Scripts\python.exe MultiServer.py (Get-ChildItem ..\..\playtest\seed-h3-release\AP_*.zip | Select-Object -Last 1).FullName --host localhost --port 38281
  ```
- Launcher: `dist\HaloAP-release\HaloAP_launcher.exe`, connect to `ws://localhost:38281`, slot `H3Release`.
- In this seed **Sierra 117 is the final mission**. You start with every other Halo 3 mission, so the final is open at once.

## Checks
1. **Final is open:** in MCC's Halo 3 mission list, start **Sierra 117**. Expected: it starts (not refused).
2. **Chapters:** the server window shows a check at each chapter title (`H3Release sent ... (Sierra 117 - ...)`).
3. **Win -> menu, not the next mission (D9):** finish Sierra 117. Expected: MCC goes back to the mission list and does
   **not** start Crows Nest, even though you own Crows Nest.
4. **Goal:** right after the win the server window shows `H3Release (Team #1) has completed their goal.`
   Note how long after the win it appeared.
5. **Nothing else breaks:** start Crows Nest from the list; it loads (it is owned). Quit to the menu after the first chapter check.

When done: quit MCC from its menu, then the launcher, then Ctrl+C the server. Tell me the result of 1-5 (pass / what you saw);
I read the DLL log (`%LOCALAPPDATA%\HaloAP\haloap_dll_<stamp>.log`) and the server output myself.

If all five pass, Halo 3 meets the audit's exit list except DeathLink (built, unplayed: `playtest/PLAYTEST-next-session.md`) and
the hide-locked-missions UI (8.UI); you then decide whether Halo 3 leaves `HALOAP_EXPERIMENTAL` with those two documented.
