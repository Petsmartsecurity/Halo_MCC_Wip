# Playtest: Halo: Reach, first full run (locking, chapters, kills, skulls, effects) - Thursday 2026-12-10

> Folded into `PLAYTEST-combined-2026-12-10.md` (one seed, roles A/B/C). Use that sheet to play; this one stays as the detailed reference.

Everything Reach-side was built this week with no in-game run yet, so this session mainly answers "does it work at all".
Nothing here can break your MCC install; the worst case is a feature that silently does nothing (send me the log).
Order = priority: if you only have an hour, do Parts 1-3. Detailed per-feature lists (only if you want more):
`playtest/PLAYTEST-reach-locking-2026-12-08.md`, `docs/stage-reports/phase8-reach-{SK,K,FX}.md`.

## Setup (how-to: `docs/GUIDE-local-playtest-server.md`)
- Seed: `playtest/seed-reach-thursday/` (slot **ReachTest**). Launcher: `dist\HaloAP-release\HaloAP_launcher.exe` (needs the
  newest build; `IncompatibleVersion` = tell me).
- Before starting, open `dist\HaloAP-release\haloap_config.txt` and add these two lines under the folder path:

  ```
  reach_skull_force=2
  reach_skull_runchecks=1
  ```
  (`2` = the skull lock only logs what it would do; we switch to `1` in Part 4.)
- Server window: the guide's step 3 with `seed-reach-thursday`. Keep the HaloAP DLL console visible; never type in it.
- To give yourself an item, type in the server window: `/send ReachTest <item name>` (names below).

## Part 1 - locking, completion, chapters (about 30 min)
1. In MCC's Reach list pick **Long Night of Solace** (locked: you don't own its Access). Expect: it does not start, back to the menu.
2. Play **Winter Contingency** on Normal to the end. Expect: a chapter check at each chapter title card in the server window
   (`ReachTest sent ... (Winter Contingency - ...)`), then `Winter Contingency` complete, then MCC goes back to the menu
   (it must NOT roll into ONI Sword Base).
3. Note anything odd. If nothing was refused in step 1, look for a console line saying a `change_immediate ... caller ... not verified`.

## Part 2 - kill checks (during Part 1 and one more mission)
4. While playing, the server window shows `Winter Contingency - 5 Kills`, `- 10 Kills`, ... as you kill enemies. Note roughly how
   many enemies you had killed at the first one, and the last kill check you got. Marines dying must never send one.
5. If you have time: **Nightfall** on Normal (the mission with measured numbers: its last check needs ~125 counted kills).
   Kill checks hold filler only for now, so missing ones cost nothing.

## Part 3 - effects (10 min, any unlocked mission, Medkit FIRST)
6. Get hurt, then `/send ReachTest Effect: Medkit`. Expect shields + health refill and a console line `[effects] applied 81001`.
   If the console says `post channel ...` or `held: Reach post channel not verified`, stop Part 3 and send me that line.
7. Then one at a time: `Effect: Invulnerable (20 s)`, `Trap: Shields Down` (shield empty ~5 s), `Effect: Moon Gravity (30 s)`.
   Each should start and then end on its own. Die once during Invulnerable or Moon Gravity: it should be gone after the reload.
8. Timed skulls arrive as random items too; note any that switch a skull on and whether it goes off again (also after a checkpoint reload).
   Not in Lone Wolf: a timed skull ending there may also switch off a skull the mission script set itself (accepted, #40 c).

## Part 4 - skulls (20 min; this settles which bit is which skull)
9. With `reach_skull_force=2` still set: start any unlocked mission with **no** skulls in MCC's skull menu, quit to the menu; then once
   with **only Iron** on, once with **only Cowbell** on, once with **only Black Eye** on (start the mission, wait for control, quit to menu).
   More single-skull starts = better (all 14 is ideal, any subset helps). Tell me which skull each start had.
10. Only after I confirm the table from your log (or if you want to try anyway): set `reach_skull_force=1`, restart the launcher, start a
    mission: the ten scoring skulls should be forced ON (you don't own their items yet). `/send ReachTest Iron Skull (Halo Reach)`, start
    again: Iron is now yours to choose. If skulls look wrong, set `reach_skull_force=0` and restart the launcher: everything goes back to normal.
11. Skull-run check: win a short mission with one skull on that you own (e.g. after `/send ... Cowbell Skull (Halo Reach)`, turn Cowbell on
    in the menu). Expect a `Skull run` check in the server window.
12. Back in the menu afterwards, MCC's skull menu must show your own picks, not the forced set.

## When done
Quit MCC from its menu, then the launcher, then Ctrl+C the server (guide step 5). Tell me per Part what you saw (rough is fine) and
which skulls were on in each Part 4 start. I read `%LOCALAPPDATA%\HaloAP\haloap_dll_<time>.log`, the telemetry in `dist\HaloAP-release`
and the server output myself. Afterwards set `reach_skull_force` back to `0` or remove the two lines.
