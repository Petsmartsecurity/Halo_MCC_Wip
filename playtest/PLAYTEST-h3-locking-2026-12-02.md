# Halo 3 locking playtest (8.H3.B3), 2026-12-02

**Setup:** new server for this test in the Terminal tab "AP server H3": **`ws://localhost:38282`** (note the port), slot **H3Test**,
password: Enter. Launcher: `dist\HaloAP-release\HaloAP_launcher.exe` (rebuilt today: Halo 3 locking + the CE reload fix).
The slot is Halo 3 only. You own **Sierra 117** and **The Storm**; every other Halo 3 mission is locked.
Keep the HaloAP DLL console visible; don't select text in it while playing. Never type in the launcher window.

## Checks
1. **Locked mission refused:** pick **Crows Nest** (locked) from the mission list. Expected: it does not start; MCC stays on / returns to
   the menu, no crash. Note exactly what MCC shows (an error message? nothing? back to the list?).
2. **Fail-closed at startup:** right after MCC starts, before the console shows the Halo 3 items, try to start Sierra 117 quickly.
   Expected: refused while items are unknown; a few seconds later it starts normally. (Skip if it's hard to be that fast.)
3. **Owned mission plays:** start **Sierra 117**. The server tab should show the chapter checks as you reach each chapter title
   (`H3Test sent ... (Sierra 117 - ...)`).
4. **Completion + back to menu (D9):** finish Sierra 117. Expected: the server shows the completion check, then MCC goes back to the
   mission list instead of starting Crows Nest.
5. **The Storm** (owned): load it briefly; first chapter check arrives.
6. **Reload + CE hooks:** return to the MCC main menu, open Halo CE, then come back to Halo 3. The DLL console should show no
   `MH_CreateHook failed` / `ALREADY_CREATED` lines; if a line says `replaced a stale MinHook entry ... ok`, that is the fix working.
   Then start Sierra 117 again: still unlocked, still works.
7. (Can't be forced from the menu) If a mission ever loads from a checkpoint and the console says the H3 lock injected a quit, note it.

When done: quit MCC from its menu, then the launcher. Paste the DLL console here; I read the telemetry and the server log myself.
