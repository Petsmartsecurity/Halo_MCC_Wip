# Halo 3 observe session (8.H3.B3 prerequisite), 2026-12-02

**Goal:** confirm the Halo 3 hooks see the right events before locking and checks are built (research `h3-base-support.md` 5.1).
Nothing is locked, nothing is sent for Halo 3; events only go to the telemetry log and the DLL console.

**Setup:** server already running in the Terminal tab "AP server Effects". Launcher: `dist\HaloAP-release\HaloAP_launcher.exe`,
server `ws://localhost:38281`, slot **Effects**, password: Enter. Do **not** type in the launcher window (Enter quits it).
Keep the **HaloAP DLL console** visible, but don't select text in it while playing (selecting pauses the game). At the very end
(before quitting MCC) select all of it and paste it to me, or tell me the lines asked for below.

## Steps
1. In MCC choose **Halo 3**. Count the missions in the list (11 expected). Note any missing or extra rows.
2. In the DLL console, look for the `[h3] hook ... installed` lines (9 expected) and any line saying *not found*, *ambiguous* or *failed*.
   Also note any `[nav] Button:` lines and a `not the CE mission list, re-running unfiltered` line if one appears.
3. **Sierra 117 on Easy:** load it, play until the first chapter title, then **Pause -> Revert to last checkpoint**, then **die once**
   (respawn at a checkpoint), then **Restart Mission** from the pause menu, then quit to the Halo 3 mission list.
4. **Sierra 117 again on Legendary** (just load in and play ~1 minute), then quit.
5. **Finish one short mission completely** (any you like: Sierra 117 is fine), and note what loads after the win.
6. **Go back to the MCC main menu** (leave Halo 3), then pick Halo 3 again and load any mission: the `[h3] hook ... installed` lines
   should appear again with no warnings.
7. If you have time: load a few other missions briefly (each one's first chapter title is useful).

## What to send me
- The mission count from step 1 and anything odd in the list.
- The DLL console text (select all at the end, before quitting MCC), especially `[h3]`, `[nav]` and any `salt=bad` lines.
- Quit MCC from its menu, then the launcher. I read the telemetry log `dist\HaloAP-release\haloap_telemetry_*.jsonl` myself.
