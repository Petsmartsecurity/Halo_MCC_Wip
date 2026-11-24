# Halo CE with kill checks: setup for a shared multiworld

Release label: 1.2.3-killsanity.1 (the apworld manifest says 1.2.10: Archipelago only accepts three plain numbers there).
This is a fork of spencer2585's MCC-AP mod; everything in it that is not about kill checks is theirs. **Halo CE only.**
Halo 2 is experimental and cannot be selected.

What was checked and what was not (read this first):

| Verified here (local, no network) | Not verified yet |
|---|---|
| The apworld loads in Archipelago 0.6.9, generates alone and in multiworlds with other games (2 to 4 slots, many seeds, accessibility full and minimal, every kill option), always fills and is beatable. | Playing a kill-check seed end to end in the game with friends (the user's in-game soak test, PLAN 6.3, comes first). |
| The launcher counts kills / infection forms from recorded game logs (offline tests) and queues checks while disconnected. | Archipelago versions other than 0.6.9 (the apworld asks for 0.6.7 or newer). |
| The hooks match MCC build 2025.08.16.178512.1. | Any other MCC build: an MCC update can silently break the mod. If kills stop registering, that is the first suspect. |
| | Whether archipelago.gg accepts and hosts a seed made with this apworld (see "Hosting"). |

## 1. What everyone needs
- Halo: The Master Chief Collection (Steam, or Windows Store / Game Pass) with Halo CE installed. Windows 10/11, 64-bit.
- [Archipelago](https://github.com/ArchipelagoMW/Archipelago/releases) 0.6.7 or newer (0.6.9 tested), needed to generate the game
  and, for the host, to run a local server. A player who only plays does not need Archipelago installed: the launcher
  has its own client.
- This folder (`HaloAP-release`).

## 2. Install the apworld (the person who generates, normally one person)
1. Copy `halo_mcc.apworld` into Archipelago's `custom_worlds` folder (or double-click it; the Archipelago Launcher
   installs it there).
2. Restart the Archipelago Launcher if it was open. "Halo The Master Chief Collection" must show up in the YAML templates.

## 3. Your YAML (every player of the game)
1. Copy `HaloMCC-template.yaml`, change `name:` to your slot name (16 characters at most), and set your options.
   The file explains each option. The kill options:
   - `kill_milestone_interval`: a check every N kills in a mission (0 = off, 1 = every single kill).
   - `kill_milestone_max_percent` (default and maximum 80): the highest milestone is this percent of the kills a normal
     run of the mission really produces (measured on Normal).
   - `kill_milestone_progression_percent` (default 50): milestones above this percent are filler-only (see section 7).
   - `kill_infection_interval`: a check every N Flood infection forms in the missions that have recorded data.
   - `kill_species_checks`: "First Elite Kill" and so on.
   - `kill_difficulty`: `normal` is the measured one; `heroic` and `legendary` are provisional (see the template).
   A simple start:
   ```yaml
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
  Friends outside your network need that port forwarded to your PC (or a VPN / tunnel); give them your address as `host:38281`.
- **archipelago.gg (not verified):** the site's "Generate Game" page only knows the worlds installed on its own server, so
  a custom apworld will not generate there. Generating locally and uploading the finished zip under "Host Game" is the
  usual way to host a game that was made locally. We have not tried it with this world and cannot from here (no network),
  so treat it as unknown. If it fails, use the local server.

## 6. Playing (every player)
1. Put `HaloAP_launcher.exe`, `HaloAP.dll`, `bink2w64.dll`, `libssl-3-x64.dll` and `libcrypto-3-x64.dll` together in one
   folder of your own (do not mix them with another version of the mod).
2. Run `HaloAP_launcher.exe`. It asks, in order: server address (`host:port`), slot name (your `name:` from the YAML),
   a password if the room has one, and on the first run the MCC folder.
   - Steam: right-click Halo MCC in your library, Manage, Browse local files; copy that folder path.
   - Windows Store / Game Pass: usually `C:/XboxGames/Halo- The Master Chief Collection/content`.
   - To change it later, edit or delete `haloap_config.txt` next to the launcher.
3. The launcher copies the mod into the MCC folder and starts MCC with **anti-cheat off** (it does that itself on Steam; on
   the Windows Store version it asks you to start MCC from the Start menu with anti-cheat off). Because anti-cheat is off,
   you cannot play online matchmaking in that session: quit MCC and start it normally for that.
4. Choose Halo CE and play. Locked missions are not selectable until you receive their access item.
5. **Quit MCC from its menu before closing the launcher.** Quitting the game tells the launcher to remove the mod files and
   restore your vanilla game. If you close the launcher window first, the mod stays in your game folder and MCC will not
   start normally. Fix: Steam: Halo MCC, Properties, Installed Files, Verify integrity. Windows Store: Windows Settings,
   Apps, Halo MCC, Advanced options, Repair.
6. If the launcher loses the connection, play on: checks are saved on disk (per seed and slot) and sent when it reconnects.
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
- Heroic and Legendary are not measured; they use the Normal numbers (Legendary a little lower in two missions).
  Play any difficulty; the checks are the same.

## 8. If something goes wrong
- "Kill hook not installed" in the HaloAP DLL console window: the mod could not match this MCC build. Kills and
  kill checks are off for the session; missions, chapters and skulls still work. Restart MCC through the launcher once;
  if it repeats, MCC was updated past what this mod knows.
- Kills do not seem to count: the launcher prints `[ap] kill check earned: <id>` for each one. No such line means the
  kill was not counted (friendly, scripted, already counted); a line but nothing in the client means it is not a
  location of your slot (above the seed's cap, or the option is off).
- Wrong or missing checks after switching to a new seed: use the new seed's server and slot; the launcher keeps its saved
  checks per seed.
