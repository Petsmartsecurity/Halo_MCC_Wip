# Halo 2 co-op with the mod: setup for two players

**What this is:** two players play Halo 2 co-op in MCC while the mod records what happens (missions, chapters, deaths,
skulls). Halo 2 has **no checks yet**: nothing is unlocked or sent. The point is the two log files, which show how the mod
sees co-op (for example, whether an enemy's death shows up on both PCs). The seeds below only exist so the launcher has a
server to connect to; nobody plays them.

**Untested:** co-op with the mod has never been run. With anti-cheat off, MCC should only let you play with others who also
have it off, which is what this setup does. If the invite fails, see "If something goes wrong".

## What each player gets
| Player | Seed file | Slot name |
|---|---|---|
| Player A (hosts the co-op game) | `CoopA/AP_82574265448884537424.zip` | `CoopA` |
| Player B (joins) | `CoopB/AP_84590548324191519446.zip` | `CoopB` |

Plus the `HaloAP-release` folder (the launcher and mod), the same for both.

## Steps (both players, on your own PC)
1. **Install Archipelago 0.6.8** from https://github.com/ArchipelagoMW/Archipelago/releases (only once). It is only used to run
   a small local server; you do not need to install anything else into it.
2. **Copy `HaloAP-release`** to a folder of your own, for example `Documents\HaloAP`. Keep all its files together.
3. **Start your server:** open the Archipelago Launcher, click **Host**, pick **your** seed zip (A: `CoopA`, B: `CoopB`).
   Leave that window open. It should say `Hosting game at localhost:38281`.
4. **Start the mod:** run `HaloAP_launcher.exe` from your `HaloAP-release` folder. Its first line must read
   `HaloAP Launcher v1.2.3-killsanity.1`. When it asks:
   - server: `ws://localhost:38281`
   - slot: your slot name (`CoopA` or `CoopB`)
   - password: press Enter (none)
   - MCC folder (first time only): Steam, right-click Halo MCC, Manage, Browse local files, copy that path.
5. The launcher starts MCC **with anti-cheat off** (it does this itself on Steam). Two console windows stay open: the launcher
   and the `HaloAP Dll Console`. Leave both alone, and don't select text in them while playing (that pauses them).

## Playing co-op
6. **Player A:** in MCC, set up a Halo 2 campaign game (mission and difficulty) and invite Player B from MCC's friends list /
   roster. **Player B:** accept the invite.
7. When Halo 2 loads, each `HaloAP Dll Console` should show nine `[h2] hook ... installed` lines. If any line says
   "not found", "ambiguous" or "failed", take a screenshot.
8. Play normally. Useful things to do once each, if you can:
   - one of you dies and you go back to a checkpoint;
   - restart the mission from the pause menu;
   - pick up a skull (each mission has one; Outskirts has two);
   - finish a mission.
   Roughly remember when, and who did it.

## Finishing
9. **Quit MCC from its own menu first** (both players). Then close the launcher, then the server window. If you close the
   launcher first, the mod stays in your game folder and MCC won't start normally (fix below).
10. **Send the log:** in your `HaloAP-release` folder there is a new `haloap_telemetry_<date-time>.jsonl`. Rename it to start
    with your name (for example `playerB_haloap_telemetry_....jsonl`) and send it to Player A.

## If something goes wrong
- **The invite doesn't arrive or fails:** both of you must have started MCC through the launcher (anti-cheat off). If it still
  fails, try inviting from the other side, or through the Steam overlay. If co-op with anti-cheat off doesn't work at all,
  tell Player A: that is useful to know too.
- **The launcher says it can't connect:** the server window from step 3 must be open first, and the address must be exactly
  `ws://localhost:38281`.
- **MCC won't start normally later:** Steam, Halo MCC, Properties, Installed Files, **Verify integrity of game files**.
- **Turn the logging off** (if you ever want to play with the mod but no logs): add a line `observe_logging=0` below the
  folder path in `haloap_config.txt` next to the launcher. This also turns off Halo 2 effect items (same hooks).
- Stay in Halo 2 (or Halo 3) for this. CE co-op isn't supported by the mod.
