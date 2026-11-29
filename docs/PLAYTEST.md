# Phase 4 playtest: Halo CE telemetry

**Goal:** play each Halo CE mission once with the telemetry build. It records every enemy death and erase so we
can confirm which kill checks actually fire. It uses a throwaway local game, so nothing touches anyone's real
multiworld.

**Note (Phase 5.4):** the playtest seed now has kill checks on (`kill_milestone_interval: 25`, 50% cap on Normal
counts, plus the "First <enemy> Kill" species checks), so kill checks WILL be sent to the local throwaway server
while you play. That is expected; the telemetry recording is unchanged.

**Note (PLAN 5.7):** in Flood missions (for example The Library)
expect `swarm` lines (infection forms dying) in the telemetry file and `SWARM:` lines in the DLL console; they are log-only and
change no checks.

**Note (PLAN 5.6):** the packaged launcher now counts kills by the actor's variant (hostile enemy types), not by the
squad it dies in, so kills of migrated actors (a30 and a50 were missing about half) now count. Seed IDs are unchanged,
so the existing seed still works; just restart with the rebuilt `dist/HaloAP-playtest/`.

**Time:** about 30-60 minutes per mission, 10 missions on Normal. Any order and any number of sittings is fine.
Legendary afterwards is optional (QUESTIONS.md #6). The telemetry now records the difficulty itself (PLAN 5.5), so a
Legendary session needs no label: its log is folded separately from the Normal runs.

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

## Switching the Halo 2 / Halo 3 observe logging off
The Halo 2 and Halo 3 observe hooks are on by default (that is what writes the `H2:` / `H3:` telemetry lines). To turn both off, add a
line `observe_logging=0` below the MCC folder path in `haloap_config.txt` (next to the launcher; `1`, `on` or no line = on). Off also disables Halo 2 effect items (they need the same hooks; items just wait). The launcher
prints `Halo 2 / Halo 3 observe logging: on|off` after the DLL connects and tells the DLL; when off, the Halo 2 / Halo 3 hooks are removed
within a tick of the DLL hearing it (a game loaded before the launcher connects may have them, and log a line or two, for that moment) and are not installed again (the DLL console shows `[pipe] Observe logging ...: off`). The CE hooks are not affected.

## Halo 2 observe-only session (PLAN 8.H2.7b)
**Goal:** confirm the Halo 2 hooks see the right events. Nothing is locked, no check is sent, no goal is sent for Halo 2;
the events only go into the telemetry file. CE keeps working as before with the same build and the same seed.

1. Start as usual (`Start-Playtest.cmd`, same `Telemetry` seed; its skulls are off, which this build needs).
2. Choose Halo 2 (classic or Anniversary graphics, either is fine). **All 15 missions should be listed**; if one is
   missing, note which.
3. In the `HaloAP Dll Console` you should see nine `[h2] hook ... installed` lines within a few seconds of Halo 2 loading
   (the last three are `skull_claim`, `claim_notify`, `skull_apply_opts`).
   Any `[h2]` line with "not found", "ambiguous" or "failed" is useful: copy it. Don't select text in that window while
   playing (Windows pauses the program while text is selected).
4. Play, in any order, what you have time for. One mission is already useful. **Cairo Station on Normal** is the best
   first one: plenty of enemies, allies and all four chapter titles. While playing, do each of these once and
   remember roughly when:
   - die and respawn at a checkpoint,
   - Pause -> Revert to last checkpoint,
   - Pause -> Restart mission (early on),
   - finish the mission, let it go on to the next one, then quit to the menu.
   If you have time: start a mission from a rally point, and start one on Legendary just long enough to load.
5. **Skulls (PLAN 8.H2.9b, observe-only: nothing is checked or forced).** Pick up a few hidden skulls, in any order, and
   note which: the 8 you can get on any difficulty are Blind (Outskirts), Grunt Birthday Party (The Arbiter, walk into the
   birthday area), Famine (The Oracle), Envy (Delta Halo), Assassins (Regret), Mythic (Sacred Icon), Sputnik (Quarantine
   Zone), Anger (Gravemind). The 7 Legendary-only ones appear only on Legendary: That's Just... Wrong (The Armory), Thunderstorm
   (Cairo Station), IWHBYD (Outskirts), Catch (Metropolis), Ghost (Uprising), Iron (High Charity), Black Eye (The Great Journey).
   **Include IWHBYD if you can** (Outskirts on Legendary; the research puts it there, not in Delta Halo): it is the one skull with a second unlock path
   (the log must show which path fires, and whether on pickup or when the skull spawns). Even one easy skull is useful.
   Also note, once, which skulls the MCC skull menu lists for Halo 2 and the score multiplier of each (a screenshot is fine).
   Start the NEXT mission with a skull already switched on in the MCC menu if you can, then start another without it.
   **What success looks like** (`python -I tools/h2/summarize_telemetry.py <the jsonl>` prints it): every skull you picked up
   shows `claim` + `notify_script` with the right mission code (IWHBYD may show only `notify_event`, or both, either
   answers the question); nothing appears for skulls you did not pick up; `skull_apply` lines appear at mission starts with
   the MCC mask you chose in `mask=` and the same skulls in `act=`; `pre=` is empty unless a skull was left on from the
   previous mission (that is the stale-state question). Any `[h2]` console line mentioning a skull signature is useful to copy.
6. Quit MCC from the game menu before closing the launcher. Tell Claude "Halo 2 playtest files are ready"; the file is the
   newest `haloap_telemetry_*.jsonl` in `dist\HaloAP-playtest`.

If Halo 2 crashes or hangs: say where you were and what was the last `[h2]` line. CE playtests are safe to continue; the
Halo 2 hooks only exist while Halo 2 is loaded.

## Halo 3 observe-only session (PLAN 8.H3.2)
**Goal:** confirm the Halo 3 hooks see the right events. Nothing is locked or checked, no goal is sent, and the build changes
nothing in Halo 3 (the forced-skull writer is also off while Halo 3 is loaded). Events only go into the telemetry file.
CE and Halo 2 keep working as before.

1. Start as usual (`Start-Playtest.cmd`, the `Telemetry` seed), choose Halo 3, play whatever you like. One mission is already useful.
2. In the `HaloAP Dll Console` you should see nine `[h3] hook ... installed` lines within a few seconds of Halo 3 loading. Any `[h3]` line
   with "not found", "ambiguous" or "failed" is useful: copy it. Don't select text in that window while playing.
3. Do each of these once and remember roughly when: die and respawn at a checkpoint; Pause -> Revert; Pause -> Restart mission;
   finish a mission and let the next one load; quit to the menu. A Legendary start (even briefly) and one start on Easy answer the
   difficulty-order question. Fighting a few enemies, including Flood and anything that gets erased/despawned, fills the kill lines.
4. Quit MCC from the game menu before closing the launcher. Send the newest `haloap_telemetry_*.jsonl` in `dist\HaloAP-playtest` (each
   friend sends theirs). Claude folds them with `python -I tools/h3/summarize_telemetry.py <file> [<file> ...]`: per mission it lists
   loads / resets / checkpoint continues, difficulty, reverts, restarts, quits, wins, chapter titles, kills / script kills / erases per
   character, and a list of anomalies (for example difficulty or scenario id disagreeing with the load, hooks that did not install).

If Halo 3 crashes or hangs: say where you were and the last `[h3]` line. The Halo 3 hooks only exist while Halo 3 is loaded.

## Effects test (ADR-005, EXPERIMENTAL)
**Goal:** see whether the effect items act on the game. Not part of the telemetry playthrough; use the separate slot.
1. `powershell -NoProfile -File tools\playtest-seed.ps1 -Effects` (once), then `tools\playtest-server.ps1 -Effects` (leave open). The seed is slot `Effects`
   (`playtest/players-effects/effects.yaml`: `effect_items: true`, `trap_percentage: 40`, all missions unlocked, a kill check every 10 kills so many filler items become effects).
2. Launcher: server `localhost:38281`, slot `Effects`. Effect items sit in the kill-check locations (every 10 kills); they arrive as you kill things. To get one at once, send it from the server window console of this throwaway seed.
3. Watch: the DLL console prints `[effects] queued ...` then `[effects] applied <id>: HS: (...)` and, at expiry, `undo`. The launcher prints `[ap] effect applied`.
   Nothing may apply in the menu or in the first 8 s of a mission (15 s for traps); never two within 10 s.
4. Check by eye: Medkit heals, Shields Down empties the shield, Invulnerable 20 s (no damage), Infinite Ammo 30 s, Moon/Heavy Gravity change jumps then end,
   Slow Motion 15 s then normal speed (audio ok?). Quit MCC and restart the launcher mid-run: past effects must NOT repeat (`haloap_effects_*.txt` next to the launcher).
5. QA session checklist (docs/stage-reports/item-effects-a-qa.md):
   - Medkit at full and at half health/shield: no overshield bar (Recharged Shields is retired). Shields Down: the shield empties and recharges normally.
   - During Slow Motion or Heavy Gravity wait for a checkpoint, let the timer end, then die and revert: does the effect come back and stay? Quit and start another mission: is gravity normal? (the DLL re-posts the neutral value every 10 s)
   - Quit to the MCC menu while a timed effect runs, restart the mission: the undo appears about 8 s in, nothing is posted in the menu, no crash.
   - Close the launcher while effects are still queued in the DLL, let one apply, restart everything: a good effect may repeat, a trap must not.
   - Pause for 20 s during Invulnerable: note whether the effect is already gone at unpause (timers run in real time).
6. Report: any `(POST FAILED)`, a compile error in the game console, an effect that never ends, effects firing in a loading screen.

### Effects test, phase B items (native ops, ADR-005 "Phase B")
Everything below runs inside the DLL's gateway (a detour of the `cheat_spawn_warthog` evaluate, triggered by the posted line `HS: (cheat_spawn_warthog)`), with no HaloScript tag
arguments. **First, on the DLL console at game start:** `[effects-native] gateway at ..., op mask 3fe, sound cue on`. Any `signature ... not found` or `op ... disabled` line means that
item will answer `EFFECT_SKIPPED` (the launcher prints it); a failed gateway disables all of them. On the first native item the console prints the worker thread id and the thread the
gateway runs on (QA M1: compare them, write both in the report). Typing `cheat_spawn_warthog` in the dev console now does nothing (we skip the original on purpose).
What each item should look like (each also plays a short UI sound: pickup chime for good items, the shield-depleted sound for the trap):
- **Sniper Rifle / Shotgun / Rocket Launcher / Magnum Drop:** the weapon lies on the ground about 1.5 units in front of you (check it is in FRONT, not behind or sideways: research m4), full
  ammo after you pick it up (sniper 4/24, shotgun 12/60, rocket 2/8, magnum 12/120). The console prints `[effects] drop: <op> -> "weapons\..."`; a line ending `(fallback: ...)` means the map has no
  such weapon (e.g. a rocket launcher or plasma rifle instead of a sniper on a10). It must never be a hunter fuel rod or an energy sword. In a vehicle the drop waits until you are on foot.
- **Ammo Refill:** your held weapon gets full reserve and magazine (HUD numbers jump); with the plasma pistol / rifle the battery bar should refill (unverified, note it). No weapon held: waits.
- **Grenade Pack:** +2 frag and +2 plasma, never above 4 each (HUD).
- **Overshield:** the shield bar fills to a blue overshield (3x) and drains back to normal in about 90 s; a second one while it runs refills it.
- **Active Camo:** invisible for 30 s (the HUD shows the camo bar); a second one while it runs waits until the first ends (log line `waits: camo already active`).
- **Shields Down (trap):** the shield is empty and stays empty for 5 s (no recharge, no overshield), then recharges as usual. Health is untouched.
Not applied while dead, in a cutscene, or (drops, ammo, grenades) in a vehicle: the console prints `waits: <reason>` (at most every 15 s) and the item goes through when the world allows.
Known gaps: nothing holds an effect while the game is **paused** (pause menu: the item may apply then); there is no on-screen text, only the sound (the hud text rewrite was rejected in QA B1).
Phase B checklist (R items from the research): drop heading and ground contact; ammo HUD numbers; battery refill; overshield decay; camo expiry at 30 s; Shields Down HUD bar and whether the
engine plays its own depleted sound on top of ours; `GetCurrentThreadId` of the gateway vs the worker; a mission restart (checkpoint revert) with an item in flight; two items back to back (10 s gap);
quit to the menu with an item queued (nothing posted, no crash).

## If something goes wrong
- The game won't start, or stays modded after a crash: verify the files in Steam (Halo MCC -> Properties ->
  Installed Files -> Verify integrity), as the upstream setup guide says.
- The DLL console shows `Kill hook not installed`: the telemetry won't record. Send Claude the console text.
