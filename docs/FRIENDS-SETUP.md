# Halo CE with kill checks: setup for a shared multiworld

Release label: 1.2.3-killsanity.1 (the apworld manifest says 1.2.10: Archipelago only accepts three plain numbers there).
This is a fork of spencer2585's MCC-AP mod; everything in it that is not about kill checks is theirs. **Halo CE only** (DeathLink also covers the experimental Halo 2 / Halo 3 / ODST / Reach support, section 6b).
Halo 2, Halo 3, ODST and Reach are experimental: a seed with them only generates when the host sets `HALOAP_EXPERIMENTAL=1`. ODST (launcher 1.2.18 or newer) locks flashbacks, Data Hive and Coastal Highway (Mombasa Streets, the hub, is always open) and sends mission checks and, if the seed enables them, hub beacon checks; like Halo 3 and Reach it refuses every locked mission until the launcher has reported the seed. Reach (launcher 1.2.15 or newer) locks missions and sends mission and chapter checks; with kill milestones on it also sends Reach kill checks (launcher 1.2.17; the milestones hold filler only, never another player's progression item, until the Reach kill playtest passes; Lone Wolf and Firefight have none); with Reach skull items or skull-run checks in the seed (the default has the 14 skull-run checks on) it needs launcher 1.2.16: the skull lock rewrites the skull set of each Reach mission start, and a skull-run check is earned by winning a mission with that skull on from the start. If the skull lock misbehaves, add `reach_skull_force=0` (off) or `2` (log only) and/or `reach_skull_runchecks=0` on a line below the folder path in `haloap_config.txt` (no new seed needed). The file is read once when the launcher starts: restart the launcher after editing it, and use a plain digit alone on the line (`reach_skull_force=0`, no comment after it: a value the launcher cannot read counts as 0 = off and is warned about). The 14 skull-run checks hold filler only (never another player's progression item) until the skull table is confirmed by a playtest. Note for Halo 3 and Reach: without the launcher connected to a seed that includes the game (or with a launcher older than 1.2.15 for Reach) the DLL cannot know what you own, so it **refuses every campaign mission** of that game until the launcher reports; start the launcher first. A Reach mission that is locked but loads anyway (a checkpoint resume) is not quit for you: it plays but sends no checks; quit it yourself.
"Every supported game" in this guide means Halo CE, Halo 2, Halo 3, ODST and Reach: **Halo 4 is not supported.**

What was checked and what was not (read this first):

| Verified here (local, no network) | Not verified yet |
|---|---|
| The apworld loads in Archipelago 0.6.8, generates alone and in multiworlds with other games (2 to 4 slots, many seeds, accessibility full and minimal, every kill option), always fills and is beatable. | Playing a kill-check seed end to end in the game with friends (the user's in-game soak test, PLAN 6.3, comes first). |
| The launcher counts kills / infection forms from recorded game logs (offline tests) and queues checks while disconnected. | Archipelago versions other than 0.6.8 (the apworld itself asks for 0.6.7 or newer; the template asks for 0.6.8). |
| The hooks match MCC build 2025.08.16.178512.1. | Any other MCC build: an MCC update can silently break the mod. If kills stop registering, that is the first suspect. |
| | Whether archipelago.gg accepts and hosts a seed made with this apworld (see "Hosting"). |

## 1. What everyone needs
- Halo: The Master Chief Collection (Steam, or Windows Store / Game Pass) with Halo CE installed. Windows 10/11, 64-bit.
- [Archipelago](https://github.com/ArchipelagoMW/Archipelago/releases) **0.6.8** (the version tested; the YAML template requires it), needed
  to generate the game and, for the host, to run a local server. A player who only plays does not need Archipelago installed for the
  game itself: the launcher has its own client. It has no chat box, so to use `!hint` or `!release` (or just to read the chat) run
  Archipelago's **Text Client** on the same slot.
- **Everyone uses the launcher from this folder.** Its first line must read `HaloAP Launcher v1.2.3-killsanity.1`. The upstream
  MCC-AP launcher (or an older build of this one) cannot play a kill seed: the server refuses it at connect ("IncompatibleVersion"),
  because this apworld requires client version 1.2.10.
- This folder (`HaloAP-release`).

## 2. Install the apworld (the person who generates, normally one person)
0. **Remove any other Halo MCC apworld** first (upstream's `halo_mcc.apworld`, an older copy of this one, a `halo_mcc` folder in
   `worlds`). Both use the same game name; if two are present Archipelago loads one of them and, with the wrong one, the kill options
   are "not a valid option name" warnings and the seed silently has no kill checks. After generating, check the Generate log shows no such warning.
1. Copy `halo_mcc.apworld` into Archipelago's `custom_worlds` folder (or double-click it; the Archipelago Launcher
   installs it there).
2. Restart the Archipelago Launcher if it was open. "Halo The Master Chief Collection" must show up in the YAML templates.

## 3. Your YAML (every player of the game)
1. Copy `HaloMCC-template.yaml`, change `name:` to your slot name (16 characters at most), and set your options.
   The file explains each option. The kill options:
   - `kill_milestone_interval`: a check every N kills in a mission (0 = off, 1 = every single kill).
   - `kill_milestone_max_percent` (default and maximum 80): the highest milestone is this percent of the kills a normal
     run of the mission really produces (measured on Normal).
   - `kill_milestone_progression_percent` (10 to 50, default 50): milestones above this percent are filler-only (see section 7).
   - `kill_infection_interval`: a check every N Flood infection forms in the missions that have recorded data.
   - `kill_species_checks`: "First Elite Kill" and so on.
   - `kill_difficulty`: Normal is measured; Legendary is measured for Halo, 343 Guilty Spark, The Library and Keyes and provisional elsewhere; Heroic is provisional (see the template).
   A simple start:
   ```yaml
   requires:
     version: 0.6.8
     game:
       Halo The Master Chief Collection: 1.2.10
   Halo The Master Chief Collection:
     kill_milestone_interval: 25
     kill_species_checks: true
   ```
2. Send the YAML to whoever generates.

Check the numbers: with `kill_milestone_interval: 1` a seed has about 2,160 milestone locations in Halo CE alone, and
`25` gives about 80. Pick what your friends are happy to play: every location needs an item from somebody's world.

## 4. Generating
The generator collects every player's YAML, puts them in Archipelago's `Players` folder, runs `ArchipelagoGenerate.exe`
(or "Generate" in the Launcher) and gets a `.zip` from the `output` folder. That zip is the game.
The options are checked at generation: an out-of-range value or an experimental option stops it with a clear message.

## 5. Hosting
- **Local server (verified method):** run `ArchipelagoServer.exe` (Launcher: "Host") on the generated zip. Default port 38281.
  Friends outside your network need that port forwarded to your PC (or a VPN / tunnel). Tell them to type the address **with the
  scheme: `ws://<your address>:38281`**. A self-hosted server has no TLS, and without `ws://` the launcher would try an encrypted
  connection first. (Technical note: with no scheme the client library tries `wss://` and then `ws://`, apclient.hpp lines 163-182 and
  1672-1690, so the plain form usually works after a delay, but `ws://` is the safe one.) The launcher must reach the server before
  it starts MCC, so the server has to be running first.
- **Hints and release:** one slot with interval 1 and infection 1 has about 3,550 locations, so the default `hint_cost` of 10 percent is
  about 355 points per hint. Set a lower `hint_cost` and `release_mode` / `collect_mode` (for example `goal`) in the server options if you use big seeds.
  Some high milestones (and all infection checks) can never hold progression, so some may never be reached: that is why `release` matters.
- **archipelago.gg (not verified; if it works, friends type the plain form `archipelago.gg:<port>`):** the site's "Generate Game" page only knows the worlds installed on its own server, so
  a custom apworld will not generate there. Generating locally and uploading the finished zip under "Host Game" is the
  usual way to host a game that was made locally. We have not tried it with this world and cannot from here (no network),
  so treat it as unknown. If it fails, use the local server.

## 6. Playing (every player)
1. Put `HaloAP_launcher.exe`, `HaloAP.dll`, `bink2w64.dll`, `libssl-3-x64.dll` and `libcrypto-3-x64.dll` together in one
   folder of your own (do not mix them with another version of the mod).
2. Run `HaloAP_launcher.exe`. It asks, in order: server address (a scheme you type is kept: `ws://host:38281` for a self-hosted server,
   plain `archipelago.gg:<port>` for archipelago.gg), slot name (your `name:` from the YAML),
   a password if the room has one, and on the first run the MCC folder.
   - Steam: right-click Halo MCC in your library, Manage, Browse local files; copy that folder path.
   - Windows Store / Game Pass: usually `C:/XboxGames/Halo- The Master Chief Collection/content`.
   - To change it later, edit or delete `haloap_config.txt` next to the launcher.
   - Halo 2 and Halo 3 write extra telemetry lines (`H2:` / `H3:`) by default; to switch that off add a line `observe_logging=0` below the folder path in `haloap_config.txt`. Note: this also turns off Halo 2 effect items (they need the same hooks), so they wait forever. It does NOT turn off the Halo 3 lock or Halo 3 checks of a seed that plays Halo 3 (those hooks stay; only the `H3:` telemetry lines stop). A seed without Halo 3 has no Halo 3 hooks when it is off. **DeathLink is exempt:** while your seed has `death_link` on, the launcher tells the game side and the Halo 2 / Halo 3 / ODST / Reach hooks stay, only the telemetry lines stop (launcher 1.2.13 and newer).
3. The launcher copies the mod into the MCC folder and starts MCC with **anti-cheat off** (it does that itself on Steam; on
   the Windows Store version it asks you to start MCC from the Start menu with anti-cheat off). The launcher connects to the server
   **before** it starts MCC (about 10 seconds to succeed), so you cannot start the game offline. Because anti-cheat is off,
   you cannot play online matchmaking in that session: quit MCC and start it normally for that.
4. Choose Halo CE and play. Locked missions are not selectable until you receive their access item.
5. **Quit MCC from its menu before closing the launcher.** Quitting the game tells the launcher to remove the mod files and
   restore your vanilla game. If you close the launcher window first, the mod stays in your game folder and MCC will not
   start normally. Fix: Steam: Halo MCC, Properties, Installed Files, Verify integrity. Windows Store: Windows Settings,
   Apps, Halo MCC, Advanced options, Repair.
6. The launcher writes `haloap_pending_*.txt` (unsent checks) and `haloap_telemetry_*.jsonl` (a log of kills and missions) next to itself.
   The telemetry is what lets us measure Heroic and Legendary: please send those files back after a session. You do not need
   to say which difficulty you played: the log records it on every mission start.
7. No co-op: kills in a second player's co-op game are not hooked. Play solo. DeathLink works in solo play of every supported game, and is held in co-op (see section 6b).
8. If the launcher loses the connection, play on: checks are saved on disk (per seed and slot) and sent when it reconnects.
   Run the launcher again with the same server and slot to resume.

## 7. What kill checks are
- A **kill** is the death of a hostile Covenant, Flood combat form or Sentinel, whoever killed it (you, marines, vehicles,
  the environment). Enemies a mission script removes (erases) count; deaths a script causes on purpose do not. Each enemy
  counts once, and friendly characters never count. The Monitor does not count (invulnerable).
- A **milestone** is "N kills in this mission". The count restarts every time the mission starts or is restarted from the
  menu; reverting to a checkpoint keeps it. Checks are sent the moment they happen; nothing is taken back.
- The highest milestone is at most 80 percent of what a complete Normal playthrough really produced when we measured it
  (not the number of enemies placed in the map, which is higher because many only appear on some routes).
  Counts in a complete Normal run: Pillar of Autumn 133, Halo 166, Truth and Reconciliation 305, Silent Cartographer 144,
  Assault on the Control Room 384, 343 Guilty Spark 169, The Library 484, Two Betrayals 381, Keyes 356, The Maw 185.
- **Safety rule:** milestones above `kill_milestone_progression_percent` (50 by default) of that count are real checks but
  can only hold filler, never an item somebody needs. A player who skips a section can end a run below the count, and
  nobody should be stuck because of that.
- **Infection forms** (the small Flood swarm) are counted separately. Only Library, Two Betrayals, Keyes and The Maw have
  recorded data; 343 Guilty Spark has none yet and gets no infection checks. These checks are always filler-only.
- **Species checks** ("First Grunt Kill") are one check per enemy type per mission.
- Legendary is measured for four missions (one complete run each, 2026-11-28): Halo 158, 343 Guilty Spark 235,
  The Library 871, Keyes 543 (the Flood missions give far more kills than on Normal). The other Legendary missions use the
  larger of the Normal number (a little lower in two missions) and 70 percent of the enemies placed on Legendary: every run
  measured so far produced at least 59 percent of what is placed. Heroic uses the Normal numbers. A player who skips
  sections may end a run below the count, which is why milestones above `kill_milestone_progression_percent` never hold
  progression (it also cannot be set above 50).

- **Effect items (experimental, off by default):** `effect_items: true` in your YAML replaces filler with effects (Medkit, Invulnerable,
  Infinite Ammo, Moon Gravity, weapon drops, Overshield, Active Camo, Grenade Pack, Ammo Refill) and the Shields Down trap
  (`trap_percentage`); a pickup sound plays when one lands. Not yet tested in a long session; leave it off for a first multiworld. See ADR-005.
## 6b. DeathLink (every supported game, solo only, off by default)
Archipelago's standard `death_link: true` option (one per slot, put it in your YAML next to the other options). When it is on, your death in a
campaign mission (Halo CE, Halo 2, Halo 3, Halo 3: ODST, Halo: Reach) is sent to every other DeathLink player of the room, and theirs kills you,
whichever game each of you is playing. Needs launcher **1.2.11 or newer**, **1.2.13 or newer** when your seed enables Halo 2, Halo 3 or ODST: the
server refuses an older launcher on such a seed (other seeds are unaffected). Co-op games send and receive nothing (a second local player is not supported).
- What counts: any real death of your character in a campaign mission of any of those games (enemy fire, a fall, a vehicle, a grenade, a lethal trap item). Reverting to
  a checkpoint, restarting, quitting, finishing the mission and deaths a mission script causes on purpose are not sent; a death whose cause the game cannot tell apart (an unreadable flag) is not sent either.
- **Cutscenes:** in Halo CE and Halo 2 a DeathLink never kills you in a cutscene (it waits, up to 10 seconds). In Halo 3, ODST and Reach the game gives the mod no way to see a cutscene, so a DeathLink **can land during a cutscene or cinematic** (what happens then is still being measured), and a death inside one is sent like any other.
- **Halo: Reach, Lone Wolf:** a death there is held for 10 seconds and sent only if the mission is still running when the time is up (its ending may be a real death, which must not be sent); dying and restarting or quitting within 10 seconds sends nothing.
- DeathLink acts in whichever installed game you play, not only the ones your seed enables.
- When it kills you: only in a campaign mission, 8 seconds or more after a mission start, never during an active Invulnerable
  item. A DeathLink that has to wait is dropped after 10 seconds; one that arrives outside a mission (menu, between missions) is dropped at once.
  Several at once are one death, and there is a few seconds pause after each. Nothing is saved or replayed after a reconnect.
- You see who died in the launcher console (`[ap] DeathLink from <slot>: <slot> died in a10 (Halo CE)`, or Halo 2 / Halo 3 / Halo 3: ODST / Halo: Reach); there is no in-game message yet.
- If the launcher prints `DeathLink send unavailable in <game>`, the game side could not hook the death: you still get killed, but your deaths are not sent.
- A DeathLink queued in one game or mission is dropped when you switch game or load another mission (it never kills you in the next one). The amnesty count is shared by all games.
- With one shared co-op slot on two PCs, each PC's death kills the other PC's player.
- **DeathLink amnesty:** `death_link_amnesty: 3` (1 to 20, default 1) means only every 3rd death of yours sends a DeathLink (deaths 1 and 2 send nothing, the 3rd
  sends and the count starts over); you still receive every DeathLink others send. Needs launcher **1.2.12 or newer** when above 1. The launcher prints
  `DeathLink amnesty: 2/3 (not sent)` per death and keeps the count in a small file next to its other saved files, so it survives a restart. A death you
  could not send (offline) or the death a received DeathLink causes does not count.

## Tracking
Optional: install the **Universal Tracker** client (FarrakKilhn's, from the Archipelago launcher's Components list or its GitHub
release) and keep `halo_mcc.apworld` in your `custom_worlds` folder. Connect it to your slot like any text client: it rebuilds your
world from the slot data the server sends (no YAML needed) and shows which locations are reachable with the items you have.
The apworld supports this from the build with the "starting_mission ... trap_percentage" slot keys (older seeds track with
the defaults for those). Tracking is read-only and independent of the launcher.

## 8. If something goes wrong
- "Kill hook not installed" in the HaloAP DLL console window: the mod could not match this MCC build. Kills and
  kill checks are off for the session; missions, chapters and skulls still work. Restart MCC through the launcher once;
  if it repeats, MCC was updated past what this mod knows.
- When you report a problem, send the newest `haloap_dll_*.log` (a copy of everything the DLL console printed, with times) instead of pasting the console. It is in `%LOCALAPPDATA%\HaloAP\` (the DLL's first log line gives the exact path).
- Kills do not seem to count: for each new check the launcher prints `[ap] kill check queued (a slot location, not yet sent): <id>`.
  No such line means the kill gave no check: not counted (friendly, scripted), not a location of your slot (above the seed's cap, or the
  option is off), or already sent. A `WARNING: this seed has no killsanity_version` line means the seed was not made with this apworld.
- Wrong or missing checks after switching to a new seed: use the new seed's server and slot; the launcher keeps its saved
  checks per seed.

## 9. Licences
This package contains the MCC-AP mod by spencer2585 and barretg (the upstream repository has no licence file, so it is shared here
for a private session only; coordinate with the authors before anything public), our changes, and the OpenSSL 3 DLLs
(`libssl-3-x64.dll`, `libcrypto-3-x64.dll`, Apache License 2.0, https://www.openssl.org/source/license.html). Halo and MCC belong to
Microsoft / 343 Industries.
