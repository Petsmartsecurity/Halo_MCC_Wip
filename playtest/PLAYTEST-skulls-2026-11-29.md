# CE timed-skull playtest (8.FX F2b), 2026-11-29

Server: local, already running in the Terminal tab "AP server Effects" (seed `playtest/seed-effects/AP_05479576708496762777.zip`).
Launcher: `dist\HaloAP-release\HaloAP_launcher.exe` (rebuilt 2026-11-29). Server `ws://localhost:38281`, slot **Effects**, password: Enter.
All missions are unlocked, skullsanity is off, difficulty Normal is fine. Keep the HaloAP DLL console window visible: most checks read it.

**Sending an effect:** click into the "AP server Effects" tab and type (exact names, one per line):
```
/send Effects Trap: Blind (20 s)
/send Effects Trap: Black Eye (30 s)
/send Effects Trap: Famine (30 s)
/send Effects Trap: Catch (30 s)
/send Effects Effect: Grunt Birthday Party (30 s)
/send Effects Effect: Infinite Ammo (30 s)
```
Effects wait ~8 s after a mission loads (15 s for traps) and come at most one per 10 s.

## Checks (tick each, note anything odd)
1. **Infinite Ammo (R1):** send it, fire continuously for 30 s. Does the magazine stay full? (The research predicts NO in CE.)
   Tell me yes/no: it decides whether CE Infinite Ammo switches to the Bandana skull.
2. **Each skull, one at a time** (wait for the previous to expire):
   - Blind: HUD and weapon disappear for 20 s, then come back.
   - Black Eye: shields only recharge by melee kills for 30 s.
   - Famine: weapons you pick up have less ammo for 30 s.
   - Catch: enemies throw far more grenades for 30 s.
   - Grunt Birthday Party: a Grunt headshot pops confetti for 30 s.
   DLL console should show `[skull-live] first write` once, then `[effects] applied` per item, and the restore at expiry.
3. **Owned skull:** quit to the menu, turn **Blind on** in MCC's skull menu, start a mission, send Blind. After 20 s the HUD must STAY off
   (console says "already on"). Turn Blind off again in the menu afterwards.
4. (Needs a skullsanity seed: skipped today.)
5. **Mission end during a skull:** send Catch, then within 30 s quit to the menu (or restart the mission). The next start must have no Catch
   (console: `skull(s) restored`). After a Restart, also watch for "waits for the game-start skull apply" holding an item forever.
6. **Death revert:** send Black Eye, die and revert to the checkpoint inside the 30 s. Does Black Eye persist, vanish, or outlast its timer?
7. **Scoring/pickups:** finish a short stretch with a skull active: the score/end screen behaves normally.

## When done
Quit MCC from its menu first, then the launcher. Tell me the results (or paste the DLL console). Your telemetry log is the newest
`haloap_telemetry_*.jsonl` in `dist\HaloAP-release`. I stop the server afterwards.
