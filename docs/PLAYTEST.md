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

## Switching the Halo 2 / Halo 3 / ODST / Reach observe logging off
The Halo 2, Halo 3, ODST and Reach observe hooks are on by default (that is what writes the `H2:` / `H3:` / `ODST:` / `REACH:` telemetry lines). `observe_logging=0` also removes the ODST and Reach hooks (they have no lock to keep), unless the seed has `death_link` on (then every game hook stays, only telemetry stops). To turn all of them off, add a
line `observe_logging=0` below the MCC folder path in `haloap_config.txt` (next to the launcher; `1`, `on` or no line = on). Off also disables Halo 2 effect items (they need the same hooks; items just wait). The launcher
prints `Halo 2 / Halo 3 observe logging: on|off` after the DLL connects and tells the DLL; when off, the Halo 2 / Halo 3 hooks are removed
within a tick of the DLL hearing it (a game loaded before the launcher connects may have them, and log a line or two, for that moment) and are not installed again (the DLL console shows `[pipe] Observe logging ...: off`). The CE hooks are not affected.
**Exception (Halo 3 lock, 8.H3.B2):** in a seed that plays Halo 3 the Halo 3 hooks stay installed with logging off, because they lock missions and send the checks;
only the `H3:` telemetry lines stop. Halo 2 behaves as described (removed).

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

## Halo 3: ODST observe-only session (PLAN 8.ODST.O)
**Goal:** answer the research checklist (`docs/research/odst-base-hooks.md` section 8) from one session. Nothing is locked, checked or sent, and the build changes nothing in ODST. Events only go into the
telemetry file (`ev":"odst"`). CE, Halo 2 and Halo 3 keep working as before. Use the `Telemetry` seed, `Start-Playtest.cmd`, Halo 3: ODST from the MCC menu.

1. Within a few seconds of ODST loading, the `HaloAP Dll Console` shows 14 `[odst] hook ... installed` lines (any "not found", "ambiguous", "failed" or "not verified" line: copy it). Don't select text in that window while playing.
2. Menu: note whether the ODST list shows 11 rows (names, order) and whether the mission-select filter reacts (checklist 1).
3. Start Easy once and Legendary once (any mission): `diff` vs `gdiff` (4). Start from the menu and also "continue" an old save (3).
4. **Hub from the menu** (Mombasa Streets): walk around, find a beacon but do not need to finish (5, 10). Note whether the loading was a fresh start or a continue.
5. **Flashback from the hub** (beacon -> one of the six): play to the end. Note what loads next, the hub or the menu (6, 7). Then do one flashback **from mission select, not the hub** (8).
6. Finish Mombasa Streets (needs all six flashbacks in vanilla; if the menu lets you, note how) and Data Hive / Coastal Highway if you get there; the Epilogue is the only expected `won` (9).
7. In a flashback pick up 2-3 audio logs (include one in sc150 and the Data Hive one if possible) and note which; die and revert once, restart once from the pause menu, quit to the menu once (10, 11, 12).
8. Optional: one Firefight round: expect `start mode=1 surv=1` on a campaign map and nothing counted as campaign (13).
8b. In a hub night patrol (or any fight) kill a few enemies: the `died` / `erase` lines should show no `salt=bad` and give the raw actor dwords (15).
9. **Return to the MCC menu and start another game or ODST again** (CE or Halo 3 in between is fine): the `[odst] hook installed` lines should repeat with no stale-hook warning (14). Note roughly how long from the DLL appearing to the first start (16).
10. Quit MCC from the game menu before closing the launcher. Send the newest `haloap_telemetry_*.jsonl` in `dist\HaloAP-playtest`. Claude folds them with `python -I tools/odst/summarize_telemetry.py <file> [<file> ...]`
    and reads, per map: loads / resets / continues, `level_advance` (id, `n`, `once`, `hub`), wins, gp sets and store words, beacons, audio shorts, segment names, kills, and the anomalies list.

If ODST crashes or hangs: say where you were and the last `[odst]` line. The ODST hooks only exist while `halo3odst.dll` is loaded.

## Halo Reach observe-only session (PLAN 8.REACH.O)
**Goal:** answer the research checklist (`docs/research/reach-base-hooks.md` section 10) from one session. Nothing is locked, checked or sent, and the build changes nothing in Reach (the forced-skull writer is off while `haloreach.dll` is loaded).
Events only go into the telemetry file (`"ev":"reach"`). CE, Halo 2, Halo 3 and ODST keep working as before. Setup: the current `dist\HaloAP-release` folder (copy it somewhere, run `HaloAP_launcher.exe`), connected to **any local test room**
with a throwaway slot (never a real player's slot); every mission may stay unlocked, since nothing is locked or checked. Then choose Halo: Reach in the MCC menu. Telemetry lands as `haloap_telemetry_*.jsonl` next to the launcher.

1. **MCC menu (before any mission):** in the `HaloAP Dll Console` note the `[nav] Button: '...'` lines while you move the selection from Halo CE to Halo: Reach (copy the Reach one exactly), the `... (CE mission filter off)` line, the `Chapter tab setup ... N allocs` line, and how many mission rows Reach shows (12 expected: are Credits and Lone Wolf listed, and locked?) (checklist 1).
2. Within a few seconds of Reach loading, the console shows 10 `[reach] hook ... installed` lines and no "not found", "ambiguous", "failed" or "not verified" line (copy any). The `install` line must show every anchor flag as 1 (`wonscript=1` included) (2). Don't select text in that window while playing.
3. Start two missions from the MCC menu on **Easy** and **Legendary** (any two; Legendary only briefly is enough): `diffO` vs `diffG` and the raw words answer the difficulty question (4). Use one fresh start and one **Resume / Continue** of an old save (3): the Continue should show `change src=checkpoint` with the map.
4. **Firefight:** start one Firefight round on any Firefight map (5): expect `gtype`, `mode`, `g11` of that start and a map id of 7000 or more, and no campaign counting. Campaign starts must read `gtype=3 mode=1`.
5. **Completions (the key one):** finish 2-3 missions: one that ends from a wake script (for example Winter Contingency), one that ends from a startup script (for example Nightfall), and The Pillar of Autumn if you get there (6). Expect exactly one `won first=1 src=script` (`counts=1`; `ret` is now an HS-table caller, not 0x1b0851) with `time` not 0, then the next `change` / `start` and who asked for it (queue ret, map, `null`, `quit`). Note what MCC shows next (next mission, or the menu).
6. Noble Actual and the Credits level (`m70_a`): note whether `won` fires at all. Lone Wolf if listed: does it fire, and the `diffG` (7).
7. **Death, revert, restart, quit** (8): die and let the checkpoint reload (`revert ret=33b51`); a failed revert if you can make one (the lines `revert` -> `restart` -> `start kind=reset` should appear together); Pause -> Restart mission; quit to the menu (`change quit=1`, shell id 13); and **Pause -> end game / quit mid-mission**: expect no `won` line (the forced-end caller 0x355f1 is no longer observed since 2026-12-06, so `src=forced` can not appear) and no crash. Tell what you did and what MCC showed.
8. **Chapters** (9): in 2 missions note each chapter card on screen, then the `title` lines: both calls of one card (`pre`, `post`, `changed`; the second call passes id 0), repeats after a revert / restart / insertion-point start (and the alternate corvette start in Long Night of Solace). `chapter=1` should appear once per card per load.
9. Let one mission run long enough for its segment names: `segment name=...` lines (5-13 per map) tell us whether segment checks are possible at all in MCC (10).
10. **Kills** (11): fight a few encounters, including a Banshee or Phantom crew if you meet one. The `died` / `erase` lines must show no `salt=bad`; `raw=` carries the actor dwords the kill logic will be built on.
11. **Return to the MCC menu and start another game, then Reach again** (CE -> Reach -> CE -> Reach, loading one mission each time) (12): the `[reach] hook installed` lines should repeat each time with no stale-hook or duplicate warning, the `attach` sequence restarts, the base address may change, and the next game must not crash. Note roughly how long from the DLL appearing to the first `start` and whether first load differs from a menu return (13).
12. Optional: co-op host and guest (14): `won src=` on the guest (expected `net`, `ret=18d128`), chapters and segments on both.
13. Quit MCC from the game menu before closing the launcher. Send the newest `haloap_telemetry_*.jsonl` (each friend sends theirs) plus the newest `haloap_dll_*.log` from `%LOCALAPPDATA%\HaloAP\` (every DLL console line, timestamped; no more copying from the console window). Claude folds them with `python -I tools/reach/summarize_telemetry.py <file> [<file> ...]`
    and reads, per map: loads / resets / continues, difficulty fields, `won` source and win time (only `script` with `counts=1` is a completion), chapter titles due, segments, kills, a separate Firefight block, and the anomalies list.

If Reach crashes or hangs: say where you were and the last `[reach]` line. The Reach hooks only exist while `haloreach.dll` is loaded.

## Halo 3 lock and checks session (8.H3.B3, ADR-007; build 8.H3.B2)
**Goal:** the first Halo 3 build that REFUSES a locked mission and sends checks. Local throwaway room only, seed with `HALOAP_EXPERIMENTAL=1`
and `h3_enabled` (never a friend's real slot). Expectations (R = never seen running; report what MCC actually shows):
1. **Before the launcher connects** (launcher running, not yet on the slot): pick any Halo 3 mission 2..10 from the list. Expected: refused, MCC
   returns to its menu (R: what does it show? a message, a stuck load screen?), console `[h3] blocked: mission n (unreported)`. Arrival and Epilogue still load.
   Troubleshooting: if EVERY mission 2..10 is refused even after connecting, the launcher is older than this build (it never sends `H3_FINAL:`/`H3_OFF:`; the
   console only says `blocked ... (unreported)`). Use the launcher of the same package.
2. **Locked mission after connecting:** pick a mission whose Access item you do not have. Same refusal, `lock=null why=locked`. Then the CE list: Halo CE
   missions still hide as before, Halo 3's list shows all 11 (console `CE mission filter off` after clicking Halo 3). The gate also switches the CE filter off on
   Halo 2's list now (it was only ever meant for CE): check that Halo 2's mission list is complete and nothing else changed there.
3. **Unlocked mission:** loads and plays; `MISSION_LOAD` line in the launcher console, chapter titles send `CHAPTER:` and the launcher logs `H3 chapter ... ` (the
   first title of a map right after load), a wrong or missing mission never gets a chapter.
4. **Win path:** finish Sierra 117 (user sequence: revert, shell 5, won, then MCC queues the next map at once). Expected: `MISSION_COMPLETE: 010_jungle`
   in the launcher BEFORE the next load, the location checked on the server, then the auto-advance is refused (`lock=null why=afterwin`, or `why=locked` when the
   next mission is locked) and MCC goes back to its menu. R: what MCC shows for a refused auto-advance; do the credits / next-mission loading screen flash?
   Also finish 120_halo (what follows? the goal, once all other missions are done) and watch Epilogue. **D9 (user): after a first win in a pool mission MCC ALWAYS goes
   back to its menu** (unlocked next mission, locked one, Epilogue); the check is out first. Winning Arrival does not do this.
5. **Win into a locked next mission** (give yourself Sierra 117 only): expected the same refusal, never the Crows Nest load screen; completion check already out.
6. **Locked load through a non-queued path (the `quit` mode, never run in game):** all 7 loads seen so far (menu picks, win auto-advance) were `src=queue`; the other
   path (`checkpoint_options_apply`, a checkpoint "continue") has never been seen and may not be reachable from the menu at all. Try it once: with a mission started and
   left, give yourself no item for it and use MCC's Continue / resume-from-checkpoint on it (any entry that is not a fresh pick from the mission list). If the
   telemetry shows `change src=checkpoint ... lock=quit`, expect the load to finish, `quit sequence sent` (a second try after 4 s if you are still in the
   mission), MCC back at its menu, no check sent (R: if it hangs or you stay in the mission, say so). If no such menu path exists the telemetry will simply never show
   `src=checkpoint`: then say that plainly in the report; the code path stays untested and only the pure logic tests cover it.
   Also: continuing a mission the DLL attached to late (`late=1` on the install line) sends no checks until the next load (no MISSION_LOAD was seen).
7. **observe_logging=0 with this seed:** add `observe_logging=0` to `haloap_config.txt`, restart: the lock and checks still work (steps 2-4), the `H3:` telemetry lines are gone.
8. **Reload:** return to the MCC menu and load another mission three times in a row: hooks reinstall with no `ALREADY_CREATED`, no stale lock (a refused load
   does not refuse the next unlocked one), states reset (the Access items stay).
9. Telemetry: `python -I tools/h3/summarize_telemetry.py <jsonl>` lists lock decisions, injections, suppressed events and any win not sent.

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

## DeathLink session (DL1, Halo CE, ADR-008, EXPERIMENTAL)
**Goal:** prove send and receive of DeathLink in CE with two throwaway slots, and answer the open runtime checks R1-R5 (`docs/research/deathlink.md` section 9).
**Safety (both enforced by the probe, exit 2):** the probe only connects to `localhost` / `127.0.0.1` / `::1` and only as a slot starting `DLTest`. Never use a friend's slot or room.
**Setup:** a local room (port 38282 as for the H3 sheet) with two slots of Halo The Master Chief Collection, CE only: `DLTestA` and `DLTestB`, both `death_link: true`
(CE is released, so no experimental flag is needed). You play A with the launcher (server `localhost:38282`, slot `DLTestA`, launcher 1.2.11+).
B is driven by the probe: `python -I tools\shared\ap_deathlink_probe.py 127.0.0.1:38282 DLTestB` (type `send` + Enter to send a DeathLink, `quit` to leave;
`--no-tag` = the option-off variant; `--send-after 12` sends once after 12 s). Read: the launcher console, A's telemetry (`"ev":"deathlink"`), the DLL console (`[deathlink]`), the probe output.
1. **Option off:** generate A with `death_link` false (the only way to test it: AP routes a Bounce by the RECEIVER's tags, so A would still die if A has the tag, whatever the probe's tag). The launcher prints `death_link = 0` and no `DeathLink tag added`; the probe sends and A does not die; A dies by hand: the probe stays silent, telemetry `send dropped off`. Probe `--no-tag` (B without the tag) only means B does not receive A's deaths: A's death with `death_link` on still reaches the room, B just does not see it.
2. **On:** the launcher prints `DeathLink tag added`; the DLL console prints `[deathlink] caps: send=1 recv=1 why=ok` (and the launcher prints no `unavailable`).
3. **Send:** die once in a10: exactly one `BOUNCED` at the probe (source `DLTestA`, cause `DLTestA died in a10 (Halo CE)`, a `time` near the server time, a `haloap_id`).
4. **False-positive sweep, each must give 0 Bounces:** checkpoint revert after the death (no second send), quit to menu, restart mission, load another mission, mission complete, the a10 intro cutscene (R5 stays open until step 7b), entering a vehicle, paused for over 30 s, `game_save`.
5. **Real-death sweep, each exactly 1 Bounce:** grenade, fall, vehicle explosion, melee, being splattered, dying in a Warthog / Ghost, plasma overload. Write down every death's `ekf` from the DLL line `[deathlink] ev=player_death ... ekf=0x..`: any `ekf != 0x00` goes in the result (0x20 = scripted, not sent; 0x40 is sent).
6. **Receive:** with A alive in a mission, 10 s in, the probe sends: A dies, the probe sees **0** new Bounces (echo / loop check), the DLL prints `kill N posted` then `ev=player_death src=deathlink`, telemetry `recv applied`, A reverts normally. Repeat with A **in a Warthog** (R2).
7. **Timing:** the probe sends (a) during a mission load screen: A dies once the 8 s settle gate opens if that is within 10 s of receipt, else nothing; (b) in a cutscene (a10 intro, **R5**): write down whether the kill fires inside it, after it, or is dropped; (c) at the main menu and between missions: dropped at once (`DEATHLINK_DONE dropped not_in_mission`), no death later.
8. **Burst:** the probe sends `send` five times in 2 s: one death.
9. **Already dead:** the probe sends while A is dead and waiting for the revert: dropped (`dead` or `cooldown`), no second death after the revert.
10. **Invulnerable:** `/send DLTestA "Effect: Invulnerable (20 s)"` from the server console: the DeathLink is held (`kill N held: invulnerable`), A lives, dropped at 10 s; after the effect ends a new one kills. After a CE death plus revert during an Invulnerable timer the console prints `the player died: the Invulnerable timer ends` and a DeathLink is no longer held. Note R3 (does `unit_kill` bypass deathless) only if cheap.
11. **Offline:** restart the server while A lives; A dies while offline: no Bounce on reconnect, telemetry `send dropped offline`; the probe's later `send` still works.
12. Kill checks still count in the same session (milestones unchanged) and the `death` lines still have no player unit.
13. **Regression:** the same seed without DeathLink behaves as before (all gates, a CE kill check).
14. **Amnesty (DL4, launcher 1.2.12+):** generate A with `death_link: true` and `death_link_amnesty: 3` (a fresh seed; the launcher prints `DeathLink amnesty = 3 (0/3 deaths counted so far)`). Die once in a10: the console prints `DeathLink amnesty: 1/3 (not sent)`, telemetry `send held amnesty` with `amnesty:1,amnesty_of:3`, the probe sees **0** Bounces. **Restart the launcher** (and reconnect), die again: the connect line says `1/3 deaths counted so far`, the death prints `2/3 (not sent)`, still 0 Bounces (the count survived). Die a third time: `3/3 -> sent`, the probe sees exactly **1** Bounce, and the next death is `1/3` again (reset on send). Receive check: with the count at 2/3, the probe sends a DeathLink: A is killed, the console still says `2/3` afterwards (a received-DeathLink kill does not advance the counter) and the probe sees 0 Bounces. Offline: with the count at 1/3 stop the server and die: no count change (`dropped offline`). A seed with amnesty 1 (or an older seed) behaves as step 3 (every death sends, no amnesty lines).
Record: R1 (every real death reaches `unit_death` exactly once; revert / restart / quit / complete never do; the multiplayer kill path is silent in the campaign), R2 (the kill works on foot and in a vehicle, nothing happens for a dead player), R3, R4 (informational), R5 (cutscene).

## DeathLink, every game (DL5, ADR-008, EXPERIMENTAL, launcher 1.2.13+)
**Goal:** prove DeathLink send and receive in Halo 2, Halo 3, ODST and Reach (CE is the DL1 sheet above) and answer the R-checks of `docs/research/deathlink-all-games.md` section 8.
Same safety and setup as the CE sheet: a local room, two throwaway slots (`DLTestA` played, `DLTestB` driven by `tools\sharedp_deathlink_probe.py`), both `death_link: true`,
the game under test enabled in A's YAML (H2 / H3 / ODST need `HALOAP_EXPERIMENTAL=1` to generate), launcher 1.2.13, `observe_logging` left on. One game at a time unless a step says so.
**For EVERY game (H2, H3, ODST, Reach), in a solo campaign mission:**
1. **Caps:** on attach the DLL prints `[deathlink] caps: game=<h2|h3|odst|reach> send=1 recv=1 why=ok`; the launcher prints no `unavailable`. (`[gen3post] ... slot-9 anchor found` appears with the first post.)
2. **Send:** die to an enemy: exactly one Bounce at the probe, cause `DLTestA died in <mission> (<game name>)`; the DLL line `[deathlink] ev=player_death src=game ekf=0x00 rule=send game=<token>` and the `player_die` line (flags / players=1) are the R-x-1 / R-x-2 record. Also die to a fall, a vehicle, a grenade (each exactly 1).
3. **Nothing sent (0 Bounces):** checkpoint revert after a death, restart, quit to menu, finish the mission (and the revert / death after the win), load another mission, a scripted death (`rule=scripted`).
4. **Receive:** 10 s into the mission the probe sends: A dies once, no Bounce comes back (echo loop), `kill N posted (<game>)` then `ev=player_death src=deathlink`, telemetry `recv applied`. **First gen3 post (H3 / ODST / Reach): note any `[gen3post]` verdict other than `ok` and any console script error (R-G3-3 / R-G3-4).**
5. **Dropped:** the probe sends in the menu or between missions: dropped at once; 5 s after a load: held, then fires after the 8 s settle; during a cutscene (H2 held; gen3 outcome is the R-G3-5 record: revert, stuck or ignored).
6. **Burst:** five sends in 2 s = one death. **Already dead:** a send while dead = dropped, no second death after the revert.
7. **Co-op:** (if you can) a two-player co-op game sends nothing and is not killed (`rule=coop`, `kill held: coop`).
**Cross-game amnesty and switching (one seed with two enabled games, `death_link_amnesty: 3`):**
8. Die once in Halo 2, once in Halo CE: the launcher prints `DeathLink amnesty: 1/3` then `2/3 (not sent)`; die a third time in any game: `3/3 -> sent`, one Bounce, then `1/3` again. A kill the probe sends does not advance the count.
9. **Queued kill then game switch:** make a kill wait (probe sends while an Invulnerable item runs, or during the settle time) and quit to the menu / start another game or mission before it fires: `DEATHLINK_DONE ... dropped game_changed|mission_changed|not_in_mission`; the new mission is not killed.
**Game specific:**
- **Halo 2:** an Arbiter mission (player 0 is the Arbiter: death sends); a cutscene receive is held until it ends.
- **Halo 3:** a death in a vehicle sends once; a cinematic death and a receive during an in-engine cutscene (R-G3-5 record).
- **ODST:** a death in the hub (Mombasa Streets, as the Rookie) sends and receives; a flashback death sends; entering / leaving a flashback (`level_advance`) sends nothing; Firefight is never live.
- **Reach:** a campaign death sends at once. **Lone Wolf** (`m70_bonus`, QA M3): a death is held 10 s (`death held 10000 ms (Lone Wolf)`) and sent only if the mission is still running when it ends (`held Lone Wolf death sent`); die and quit / restart / let the game end within 10 s: `held Lone Wolf death dropped`, 0 Bounces. Record the `player_die` flags word of the ending (scripted `unit_kill` 0x20 or a real death) and whether a `won` line or a load follows it, and how long after the death (R-G3-7); the credits map (m70_a) is live but has no combat.
**observe_logging=0 (QA M1):** with `death_link` on, add `observe_logging=0` to `haloap_config.txt`, restart: every step above still works (the hooks stay, only the telemetry lines stop), `[deathlink] seed has DeathLink on` appears in the game console. With `death_link` off the hooks are gone as before.
**No-caps warning:** break the hooks on purpose (not needed in normal tests): if a mission loads and no game reports caps for 20 s with `death_link` on, the launcher prints `DeathLink is on but the game reported no DeathLink support`.
**Extra gen3 checks:** receive at load + 5 s on a long load screen (R-G3 m8: the kill may post while loading and end `not_observed`); post, then quit within the same second (R-G3-3: a line queued before a quit, H3 / ODST); an `unreadable` `rule=` on any real death means the flag read failed in that game (record it; nothing was sent).

## If something goes wrong
- The game won't start, or stays modded after a crash: verify the files in Steam (Halo MCC -> Properties ->
  Installed Files -> Verify integrity), as the upstream setup guide says.
- The DLL console shows `Kill hook not installed`: the telemetry won't record. Send Claude the console text.
