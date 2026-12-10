# Combined playtest 2026-12-10: Halo 3 (kills + release checks) and Halo: Reach (locking, kills, effects, skulls)

One seed (roles A-C: two slots) plus a separate ODST seed (role D, its own server), four roles. Replaces the separate sheets `PLAYTEST-h3-kills-2026-12-08.md`,
`PLAYTEST-h3-release-2026-12-07.md` and `PLAYTEST-reach-2026-12-10.md` (they stay as the detailed reference).
Nothing here can harm an MCC install; the usual failure is a feature that silently does nothing - the logs show why.

| Role | Slot | Time | What it settles |
|---|---|---|---|
| **A - Halo 3** | `H3Test` | 45-60 min | H3 kill counting; H3 final open, chapters, back-to-menu after a win, goal (H3 leaves "experimental") |
| **B - Reach core** | `ReachTest` | 45-60 min | Reach locking, chapters, win/menu, kill counting, the first effects |
| **C - Reach skulls** | `ReachTest` | 20-30 min | which skull is which bit (unlocks skull forcing and skull-run checks) |
| **D - ODST** | `ODSTTest` | 45-60 min | ODST locking, completion, the return to the hub, beacon checks (own seed + server, see role D) |

- **One tester:** do A, then B, then C (close the launcher between A and B: a launcher is connected to one slot).
- **Two testers:** one takes A, the other B then C. **Three:** one role each.
- Every tester runs **their own local server** with the same seed zip and only connects to the slot of their role.
  The servers are independent; items you need come from `/send` in your own server window.

## Setup (every tester, once)
What you need: the tester kit (`HaloAP-playtest-kit-2026-12-10.zip`: the HaloAP package, the seed, this sheet, the log
collector), MCC on Steam, and an Archipelago install to host (`ArchipelagoServer.exe`). Unzip the kit anywhere.
1. **Server:** start `ArchipelagoServer.exe` on `seed\AP_*.zip` from the kit (Archipelago Launcher: "Host"), or in the repo
   follow `docs/GUIDE-local-playtest-server.md` step 3 with `seed-combined-2026-12-10` (role D: `seed-odst-2026-12-10`, a second server instance on its own). It listens on port 38281.
2. **Config (roles B and C only):** open `HaloAP-release\haloap_config.txt` (create it by running the launcher once) and add a
   line below the folder path - role B: `reach_skull_force=0` (play with your own skulls); role C: `reach_skull_force=2` (log only).
3. **Launcher:** `HaloAP-release\HaloAP_launcher.exe`, server `ws://localhost:38281`, slot `H3Test` (A) or `ReachTest` (B, C); role D: `ODSTTest` against its own server.
   It starts MCC. Keep the small HaloAP console window visible; never type in it.
4. Give yourself an item: type in the **server** window `/send <slot> <item name>`.

## Role A - Halo 3 (slot H3Test)
Sierra 117 is the FINAL mission in this slot and every other Halo 3 mission is already yours.
1. Start **Sierra 117** on Normal. It must start (not be refused).
2. Play it to the end. Watch the server window: a check at each chapter title (`H3Test sent ... (Sierra 117 - ...)`) and kill checks
   `Sierra 117 - 5 Kills`, `- 10 Kills`, ... Note roughly how many enemies you had killed at the first kill check, the last
   kill check you got, and whether a Marine death ever sent one (it must not).
3. At the win: MCC goes back to the mission list and does **not** roll into Crows Nest. The server shows
   `H3Test (Team #1) has completed their goal.` (note how long after the win).
4. If time: **Crows Nest** (Legendary if you like) for more kill numbers; quit to the menu whenever you want.

## Role B - Reach core (slot ReachTest, `reach_skull_force=0`)
The Pillar of Autumn is the final; seven missions are yours; **Long Night of Solace is deliberately locked**.
1. Pick **Long Night of Solace** in MCC's Reach list: it must not start (back to the menu).
2. Play **Winter Contingency** on Normal to the end: chapter checks at the title cards, kill checks (`Winter Contingency - 5 Kills`, ...;
   none for Marines / Noble team deaths), the mission check at the win, then MCC returns to the menu (no roll into ONI Sword Base).
3. **Effects - Medkit first:** in any unlocked mission get hurt, then `/send ReachTest Effect: Medkit`: shields + health refill.
   If nothing happens, stop the effects part (the log says why). Then one at a time: `Effect: Invulnerable (20 s)`,
   `Trap: Shields Down`, `Effect: Moon Gravity (30 s)`: each starts, then ends on its own. Die once during Invulnerable:
   it should be gone after the checkpoint reload. Random timed-skull items may also arrive: note any skull that turns on and whether it turns off.
4. If time: **Nightfall** on Normal (its last kill check needs ~125 counted kills: tells us if the Reach kill numbers are right).
5. `/send ReachTest Long Night of Solace Access`, then start it: now it loads.

## Role C - Reach skulls (slot ReachTest, `reach_skull_force=2`)
1. Start any unlocked Reach mission with **no** skulls on (MCC's skull menu), wait until you have control, quit to the menu.
2. Repeat with exactly **one** skull on each time - at least Iron, Cowbell, Black Eye; all 14 is ideal (Bandanna, Black Eye, Blind,
   Catch, Cowbell, Famine, Fog, Grunt Birthday Party, Iron, IWHBYD, Mythic, Thunderstorm, Tilt, Tough Luck).
   **Write down the order of the skulls you used** - the log is read against that list.
3. Optional (only if you want to try the lock before I confirm the table): set `reach_skull_force=1`, restart the launcher, start a
   mission: ten skulls are forced ON. `/send ReachTest Iron Skull (Halo Reach)` and start again: Iron is now yours to choose.
   Win a short mission with a skull you own on (e.g. after `/send ReachTest Cowbell Skull (Halo Reach)`): a `Skull run` check appears.
   If anything looks wrong: `reach_skull_force=0`, restart the launcher. Back in the menu, MCC's skull menu must show your own picks.

## Role D - ODST (slot ODSTTest, its own seed: `seed-odst\AP_*.zip`, slot file `slots\odsttest.yaml`)
Own server: host the **seed-odst** zip (not the combined one), connect the launcher to slot `ODSTTest`. Coastal Highway is the final (it needs
every other mission done, so no goal this time). Open: Mombasa Streets (the hub), Tayari Plaza, Uplift Reserve, Kizingo Boulevard.
**Locked on purpose:** ONI Alpha Site, NMPD HQ, Kikowani Station, Data Hive. Beacon checks are on. Play on Normal, not Firefight until step 7.
1. **Locked flashback refused:** in MCC's ODST list pick **ONI Alpha Site**: it must not start; you land back in the MCC menu (the first
   proof that the "NULL = back to the menu" path works on ODST). Note whether anything flashes on screen first.
2. **Hub:** start **Mombasa Streets** (Rookie hub). Walk to the first beacon (Tayari Plaza) and enter it. Server window: the
   `Tayari Plaza` flashback starts and a beacon check is sent (`ODSTTest sent ... (Mombasa Streets - ... Beacon ...)`).
   Enter a beacon of a **locked** flashback (ONI Alpha Site) if you can reach it: the flashback must be refused and no check sent.
3. **Unlocked flashback completes -> back in the hub:** finish **Tayari Plaza** (or Uplift Reserve). Server: the `Complete` check for it.
   Then the game must load **Mombasa Streets again** (you are in the hub, not at the MCC menu). Hub progress should be kept: the next
   beacon is available. Play one more flashback the same way (Uplift Reserve) to see the second return.
4. **Locked path after a hub return:** from the hub, enter a locked flashback's beacon: refused (menu); an unlocked one still starts.
5. **Revert / quit sends nothing:** in a flashback, use Revert Mission (and once Quit to menu) before the win: no `Complete` check, no extra
   beacon checks.
6. **`/send` then retry:** `/send ODSTTest ONI Alpha Site Access` (server window), then start ONI Alpha Site from the hub or the menu: it loads.
7. **Firefight untouched:** start an ODST Firefight match (any map, including a locked mission's map): it starts and nothing is sent.
8. **Checkpoint resume into a locked mission = log only:** with a locked mission's checkpoint (e.g. after step 6, use `/send` only for
   the mission to be unlocked; for a locked one you cannot have a checkpoint unless you played it earlier). If you have one, resume it
   from the MCC menu: it may load (we do not inject a quit on ODST); the DLL log must say `lock_quit injected=0` and **no check may be sent**
   from that load. Skip if you have no such checkpoint.
9. **Hub-final guard (optional):** in the hub, if you can reach the hub exit to Data Hive, note whether a `[odst] hub exit before every
   ODST mission is complete` line appears; in this seed the hub is not the final, so no goal is expected.

**What to look for in the DLL log (`haloap_dll_<time>.log`, grep `[odst]` and `ODST:`):** `[odst] mission complete: sc100` after a win; `[odst] beacon <k> (sc1x0)`
once per beacon sent (none for a locked flashback); `ev=change src=queue ...` with `lock=null why=locked` (refused), `lock=allow why=cutscene` (hub): after a flashback win the
hub load must show `lock=allow why=cutscene`, not `lock=null why=afterwin`; `level_advance id=529 ... n=1 once=1 sent=1` for Tayari Plaza; the gp init lines
(`ev=gp`, `ev=init`) of the next MCC menu load after a **refused** return (step 1 / 4) and after a **hub return** (step 3): they tell whether MCC keeps the hub
progress (QA m7); `lock_quit injected=0` on any non-queued locked load. Any `lock=null` for the **hub** after a win is a bug: report it.

## When done (every tester)
1. Quit MCC from its menu, close the launcher, close (or Ctrl+C) the server.
2. Run the log collector from the kit folder (PowerShell):

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\collect-playtest-logs.ps1 -Tester <your name>
   ```
   It zips the logs from the last 12 hours onto your Desktop (`HaloAP-playtest-logs-<name>-<time>.zip`) and prints what it found.
3. Send that zip plus a few lines: your role, what you saw per step (rough is fine), and for role C the skull order.
4. Remove the `reach_skull_force` line from `haloap_config.txt` again.

## Where the logs are (the collector gathers all three; all are written automatically)
| Log | Where | Written by |
|---|---|---|
| HaloAP console log (every hook line, effects, kills `kc=` reasons) | `%LOCALAPPDATA%\HaloAP\haloap_dll_<time>.log`, one per MCC start | the DLL inside MCC |
| Telemetry (deaths, loads, chapters, skull masks; machine-readable) | `haloap_telemetry_<time>.jsonl` next to `HaloAP_launcher.exe` | the launcher |
| Server log (every check sent, goal, `/send`) | installed Archipelago: `C:\ProgramData\Archipelago\logs\Server_<time>.txt`; repo: `.toolchain\ap-run\logs\` | the AP server |
The launcher's own console text is not saved to a file; what matters from it is also in the telemetry and server log.
