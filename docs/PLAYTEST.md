# Phase 4 playtest: Halo CE telemetry

**Goal:** play each Halo CE mission once with the telemetry build. It records every enemy death and erase so we
can confirm which kill checks actually fire. It uses a throwaway local game, so nothing touches anyone's real
multiworld.

**Note (Phase 5.4):** the playtest seed now has kill checks on (`kill_milestone_interval: 25`, 50% cap on Normal
counts, plus the "First <enemy> Kill" species checks), so kill checks WILL be sent to the local throwaway server
while you play. That is expected; the telemetry recording is unchanged.

**Note (PLAN 5.6):** the packaged launcher now counts kills by the actor's variant (hostile enemy types), not by the
squad it dies in, so kills of migrated actors (a30 and a50 were missing about half) now count. Seed IDs are unchanged,
so the existing seed still works; just restart with the rebuilt `dist/HaloAP-playtest/`.

**Time:** about 30-60 minutes per mission, 10 missions on Normal. Any order and any number of sittings is fine.
Legendary afterwards is optional (QUESTIONS.md #6).

## One-time setup (already done by Claude)
- Mod built and packaged in `dist/HaloAP-playtest/` (rebuild: `tools/package-playtest.ps1`).
- Local seed for slot `Telemetry`, every mission unlocked, in `playtest/seed/` (new seed: `tools/playtest-seed.ps1`).

## Each session
**Shortcut:** double-click `Start-Playtest.cmd` in the project folder. It starts the server in its own window (only if
one isn't already running), waits until it's up, then starts the launcher; continue at step 2's prompts. Progress is
kept in the seed's `.apsave`, so a restarted server picks up where you left off.

1. Start the local server (leave the window open):
   ```powershell
   powershell -NoProfile -File "C:\Users\jwmew\Claude Root\halo-ap\tools\playtest-server.ps1"
   ```
2. Run `dist\HaloAP-playtest\HaloAP_launcher.exe`. When asked, enter:
   server `localhost:38281`, slot `Telemetry`, no password. On first run it asks for the MCC folder:
   `D:\Games\steamapps\common\Halo The Master Chief Collection`.
3. Let the launcher start MCC (anti-cheat off, as with the normal mod). Play Halo CE missions normally.
   Kill everything you reasonably can; it's fine to skip enemies, die, or reload checkpoints.
4. **Quit MCC from the game menu before closing the launcher.** The launcher restores your game files when MCC quits
   (same rule as the normal mod, `upstream/MCC-AP/Docs/setup.md`).
5. Copy every `haloap_telemetry_*.jsonl` from the `dist\HaloAP-playtest` folder to `data\h1\telemetry\`,
   or just tell Claude "playtest files are ready".

## What Claude does with it
`tools/h1/reachability.py` folds the logs into `data/h1/reachability.json`, which tags every catalog check `seen`,
`partial` or `not_seen`. It also confirms the open runtime questions in `docs/research/h1-kill-path.md`: one
death per kill, vehicle drivers, Flood, co-op.

## Things to glance at while playing (from QA)
- The `HaloAP Dll Console` window should print `[hook] (kill) installed` after each mission loads. If it says
  `Kill hook not installed` (with an MH_ error), restart MCC through the launcher; nothing is being recorded.
- Reverting to a checkpoint is fine; the analysis de-duplicates by actor and mission load.

## If something goes wrong
- The game won't start, or stays modded after a crash: verify the files in Steam (Halo MCC -> Properties ->
  Installed Files -> Verify integrity), as the upstream setup guide says.
- The DLL console shows `Kill hook not installed`: the telemetry won't record. Send Claude the console text.
