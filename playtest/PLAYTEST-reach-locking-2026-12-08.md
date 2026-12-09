# Halo: Reach locking, completion and chapters playtest (8.REACH.B), 2026-12-08

**Setup:** a throwaway local AP server and a Reach-only slot (see `playtest/PLAYTEST-h3-locking-2026-12-02.md` for the how-to; pick a free port).
Launcher: `dist\HaloAP-release\HaloAP_launcher.exe` (1.2.15). Start the launcher before MCC. Keep the HaloAP DLL console visible; never type in it.
Status: **unplaytested**. Nothing here is proven in game yet. Paste the DLL console afterwards; the telemetry shows every shell id (`shell` lines).
Note (QUESTIONS #33 option c): the DLL never injects a quit on Reach. A locked mission that loads anyway plays but sends no checks; quit by hand.

## Checks
1. **Locked mission refused (queued path):** pick a LOCKED Reach mission from MCC's list. Expected: it does not start, MCC returns to its menu,
   the console shows `change lock=null why=locked`. An unlocked one loads: `MISSION_LOAD` and the `[ap]` map line appear.
2. **Win + D9:** finish an owned mission. Expected: `MISSION_COMPLETE` and the location in the launcher, then MCC's auto-advance is refused
   (`why=afterwin`) and you land on the menu. After the FINAL mission the advance to Credits (m70_a) is refused as well (QA m1: D9 also covers
   always-open rows; Halo 3 Epilogue parity). Note what MCC shows.
3. **Chapters:** on each map you own, every chapter card sends `REACH_CHAPTER:<sid>` and the launcher names it (27 chapters; Shipbreaker is not a check
   and may never show). Check the sid of all NINE story maps equals the table row (only 2 of 9 seen in observe).
4. **Resume into a locked mission (checkpoint path):** with a mission locked, load it through MCC's Continue/checkpoint path if possible.
   Expected (option c): the load finishes, console says `nothing is injected`, telemetry `lock_quit injected=0`, no `MISSION_LOAD`, no chapter, no
   completion, no crash. Quit by hand. Also record what MCC sends on its own quit (shell ids 0, 0xD, 1?): it decides whether #33 (a) can return.
5. **Late attach into a locked mission (QA M1 / m4):** start MCC and a Reach mission that is NOT yours before the launcher/DLL has the slot (or start
   the launcher after the mission is running). Expected: `attach late=1 ... lock=1`, state locked, nothing injected, no checks. Repeat with a mission
   that IS yours: no lock, but no `MISSION_LOAD` (attach-late sends none), so its checks do not leave until you reload it.
6. **Unknown state (fail closed, D7):** start Reach with no launcher connected to a seed with Reach (or launcher older than 1.2.15): every pool
   mission is refused (queued) or marked locked. This is intended (D7); confirm it recovers once the launcher reports.
7. **`observe_logging=0` with a Reach seed:** add `observe_logging=0` to `haloap_config.txt`. Expected: locking and checks still work (hooks kept).
8. **Firefight / MP untouched:** load a Reach Firefight map: telemetry `sent=0`, no lock line, no check.
9. **Lone Wolf and Credits** open with no lock and no check; after a Lone Wolf win MCC's next map is not refused (#34).
10. **CE -> Reach -> CE round trip:** hooks reinstall, no stale lock state. CE+Reach `per_game`: GOAL only after both finals.
11. **Missing anchors:** the console prints a line for any of the three change_immediate callers (queued / checkpoint / menu) that did not verify;
    note any such line (a missing queued anchor makes every locked load take the log-only path, i.e. nothing is refused).

When done: quit MCC from its menu, then the launcher.
