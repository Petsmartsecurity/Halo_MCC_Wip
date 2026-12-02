# Halo 2 effects playtest (8.FX F3a + F3b), 2026-11-29

Same setup as the CE skull test: server already running in the Terminal tab "AP server Effects" (slot **Effects**,
`ws://localhost:38281`, password: Enter). Launcher: `dist\HaloAP-release\HaloAP_launcher.exe` (repackaged with the H2 effects build).
Play **Halo 2 solo** (any mission except where noted). The slot is a CE seed: that is fine, `/send` delivers any effect and the DLL
applies it in whichever game is running. Type `/send` lines ONLY in the server tab, never in the launcher window (Enter there quits).
Keep the HaloAP DLL console visible. Effects wait ~8 s after a load (traps 15 s), one per 10 s.

```
/send Effects Effect: Medkit
/send Effects Effect: Invulnerable (20 s)
/send Effects Effect: Moon Gravity (30 s)
/send Effects Trap: Shields Down
/send Effects Effect: Infinite Ammo (30 s)
/send Effects Effect: Grunt Birthday Party (30 s)
/send Effects Trap: Famine (30 s)
/send Effects Trap: Black Eye (30 s)
/send Effects Trap: Catch (30 s)
/send Effects Trap: Blind (20 s)
```

## Checks
1. **Mission signal:** after each load the console says `Halo 2 mission live: <code>`; nothing at the main menu.
2. **Medkit** while hurt: health/shields full, no compile-error line in the console.
3. **Invulnerable:** grenades / melee / falls do no damage for 20 s, damage works again after.
4. **Shields Down:** shields empty and do not recharge for ~5 s. (If nothing happens, the console rejected `begin`: tell me.)
5. **Moon Gravity:** floaty jumps for 30 s, then normal. In Cairo Station or The Oracle it must NOT apply (console says held).
6. **Skulls:** each one visible for its window and gone after (Infinite Ammo = reserve ammo stays full; Blind = HUD off).
7. **Owned skull:** pick a skull (e.g. Blind) in MCC's skull menu before starting, send that trap: it stays on after the timer.
8. **Death revert:** send Invulnerable (or Moon Gravity), wait for a checkpoint, die: console `checkpoint revert seen`, effect gone ~2 s later.
9. **Save and Quit during Invulnerable**, then Resume: damage works again ~8 s after the load (console shows a cleanup line).
10. **Back to the MCC menu** and start Halo 2 again: effects still apply.

Co-op (later, two machines): every effect must be HELD on both (console `held: Halo 2 co-op` once per mission); send me both logs.

When done: quit MCC from its menu, then the launcher. Send me the results (or paste the DLL console).
