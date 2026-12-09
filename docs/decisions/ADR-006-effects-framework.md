# ADR-006: Cross-game effects framework

Status: accepted (user 2026-11-28). Extends ADR-005 (CE effects) and replaces its "CE only" scope. Research: `docs/research/h2-effects.md`,
QA `docs/stage-reports/phase8-h2-E0-qa.md`.

## Decisions
1. **Slots, not per-game items.** An effect item is a game-neutral SLOT ("Medkit", "Infinite Ammo"): one AP item id, one name, applied in
   whichever game is in a mission when it is due. The ids stay `81xxx` (ADR-005 numbering; the "1" is historical, the block is now
   shared): good k 1..99, traps k 101..199, append-only, never renumbered. No per-game copies of an item.
2. **One table, a column per game.** `HaloAP_DLL/hooks/effect_table.h` splits into slot rows `{id, name, trap, durationMs, group}` and
   implementation cells `{id, game, apply, undo}` (game = `ce` | `h2` | later `h3` ...). A cell is a HaloScript line, `native:<op>` of
   that game's native layer, or `skull:<name>` (decision 6). Same outcome, game-appropriate means: e.g. Medkit = CE health pack /
   vitality, H2 = shields + health. Weapon drop cells use that game's per-map fallback chain (CE: ADR-005 phase B 6).
3. **Dispatch in the DLL.** When an effect is due, the DLL picks the cell of the game whose hooks report "in mission". No cell for
   that game: the item stays held (it never applies in the wrong game). The launcher does not route by game.
4. **Completeness rule (generation).** A slot is put in a seed only if every game enabled in that slot has a cell for it. The apworld
   reads support from a Python mirror (`EFFECT_SUPPORT`), and a test ties it to the DLL table cell by cell. So a held item always has a
   game in the slot that can apply it. `effect_items` stops being CE-only: it is effective when the support set for the enabled games
   is non-empty. A CE-only seed (and every `ce_golden` case) stays byte-identical.
5. **No backlog flood.** While held, an effect whose slot is already pending MERGES into it: one-shots collapse (5 Grenade Packs held
   = 1 applied), timed effects add their duration to the pending one (capped at 3x the base duration). A merged index is acked as
   applied at merge time (it is accounted for), so it is never re-sent. Accepted consequence (QA F1 m3): if the primary
   index is later skipped (unsupported / repeated native failure) or the process restarts, the merged ones are lost, not re-sent. The ADR-005 10 s gap, settle delays and the 64 limit stay.
6. **Timed skulls** (`skull:<name>`) switch a skull on for the slot's duration in the live game, then restore the skull to the
   player's own state (skullsanity / forced skulls): an owned skull is never switched off. New slots: 81014 Grunt Birthday Party
   (good, harmless), traps 81108 Famine, 81109 Black Eye, 81110 Catch, 81111 Tilt, 81112 Blind. 81012 Infinite Ammo gets an H2 cell
   `skull:bandana` (CE keeps `cheat_infinite_ammo`). Whether a skull toggled mid-mission takes effect at once is R (playtest).
   Amendment 2026-11-29 (F2b, CE built): 81111 Tilt is NOT built (the skull exists in neither CE nor H2; add it with the first game that
   has it). CE 81012 stays `cheat_infinite_ammo` until playtest check R1 (CE overwrites it from the Bandana byte, so `skull:bandana`
   may be the real fix). Restore rule (QA F2a M1-M3): the prior byte is read only after the game-start skull apply of THIS start; an
   already-set byte is the player's own and is never switched off; `:off` writes only for a record we made; teardown / complete /
   quit / next load restore; module unload drops the records and writes nothing. CE co-op `coopHold` stays unset (CE co-op is
   unsupported by the mod; the H2 hold is F3, QA M4).
   Amendment 2026-11-29 (F3b, H2 built): the six slots (81012, 81014, 81108-81110, 81112) have H2 cells `skull:<name>` = a 1-byte write
   into halo2.dll's 35-byte active array (ids: bandana 15, grunt party 1, famine 4, black eye 8, catch 9, blind 6; Tilt absent). Same
   restore rules, one shared pure book (`SkullBookT<N>`). The H2 start gate is NOT the CE one: `skull_apply_opts` 0x38a00 runs once per
   engine launch (session telemetry: one `ev=skull_apply` before the first `game_start`, none at a mission start / restart), so the
   gate counts applies of 0x38a00 AND `SetActiveSkulls` 0x523a0 (MCC's per-selection call, observed since F3b) after a campaign
   `game_start`, and falls back to "5 s after the campaign start with no apply in flight". The queue waits 8 s after a load before it
   applies anything, so the effective rule is "8 s after the load, no apply in flight"; an owned skull is additionally recognised from MCC's
   saved skull mask (settings blob + 0x48, F3b QA m1) so a late SetActiveSkulls can never lead us to switch it off. R: whether
   MCC calls SetActiveSkulls before or after `game_start` (the `skull_set` lines answer it). H2 co-op: the queue's hold covers skull cells.
7. **Co-op: every player benefits** (user). Cells target all players where the command allows (`(players)` as an object_list). Because
   H2 co-op runs a lockstep sim on both PCs and HaloScript does not replicate (QA M3), the DLL HOLDS every effect while the game is a
   co-op/network game until the co-op runtime check shows a safe way (likely: both launchers apply the same effect to all players);
   `sim=` / `coop=` are logged at game_start and complete. Solo is unaffected.

## Build steps (PLAN 8.FX)
- F1 framework: table split, dispatch by live game, merge rule, completeness test + apworld support mirror; CE column = today's rows
  (CE behaviour unchanged except merging). T2 (launcher/DLL protocol + item/slot logic).
- F2 timed skulls: `skull:` cells for CE (skull_hook mask) and H2 (`skull_set_active`), restore rule, new slots 81014, 81108-81112. T2.
- F3 H2 phase A cells (HaloScript: 81001, 81011 via `object_cannot_take_damage`, 81013, 81101) with QA E0 fixes M1 (death-revert
  signal), M2 (free-list depth >= 16 before a post), M3 (co-op hold). T2.
- F4 user playtest: local server `/send <slot> <item>`; runtime checks from h2-effects.md (2, 6 with a death revert, 7, 10).
- Later: H2 natives (drops, overshield, camo, grenades, ammo; 81012 CE-style), Disarmed / Plasma Pistol Swap / Live Grenade per game.

## Amendment 2026-11-29 (F3a, H2 HaloScript cells built)
H2 cells for 81001, 81011, 81013, 81101 (HaloScript through shell_string_cmd 0x3ae20; free list depth >= 16, at most 2 posts per worker tick,
module pinned + SEH). H2 in-mission comes from the h2_observe detours (campaign mode + one of the 15 codes). Co-op HOLD is on whenever
`G+0x2C8` is set or unreadable (`sim` is logged only). Checkpoint reverts: game tick going backwards, or shell msg 3/4, re-posts the undo of
every H2 timed effect applied in this mission instance; gravity keeps CE's periodic re-assert and deferred reset, none of it in 01b / 04b;
an H2 mission change defers the undo of every H2 timed effect applied in that instance to the next H2 mission (QA F3a M1: a save taken during the effect comes back on Resume). Residual: after an MCC restart with such a save nothing remembers the effect (both groups). Medkit and Shields Down hit player 0 only (their commands take one object).
Shields Down includes the 5 s stun (`begin` form; runtime check 3).

## Amendment 2026-12-09 (8.REACH.FX FX.R1, Reach HaloScript cells built; docs/research/reach-effects.md, QUESTIONS #38 / #40)
Reach is the third game with cells (`Game::Reach`): 81001, 81011, 81013, 81101 as HaloScript posted through the shared gen3 post channel (`Gen3PostHaloScript`, ADR-008 DL5a; no
new hook). Rules specific to Reach: (1) EVERY statement is `(if (not (game_is_cooperative)) <call>)` (co-op is unsupported: the item is consumed silently); (2) a cell may hold several
statements joined by `|`, posted one after the other (Shields Down = the shield, then the stun; this replaces the unproven `begin` of the H2 cell, #38 b); (3) the live-mission signal is the
observer's campaign run gate (the one DeathLink uses), so nothing is posted in Firefight, a menu or after the win; (4) the engine side is a fail-closed probe (`Gen3CanPost`: engine
seen, module unchanged, unique anchor, `vtable[9] == anchor`) before every tick's applies; (5) a player death (the `unit_die` hook) holds every apply until the revert / restart /
next load or 15 s, so a Medkit is not consumed on a dead unit; (6) the revert / restart detours re-post the undo of the timed effects applied in this mission instance (H2 rule);
(7) gravity is held in m45 (`kReachGravityConflictMaps`). The apworld mirror gained `"REACH"` for the four slots; decision 4 (completeness) is unchanged, so a CE + Reach seed gets exactly
those four slots until more cells exist. Gate: `reach-effect-commands` (`tools/reach/check_effect_commands.py`, types derived per game from the script table).

Amendment 2026-12-09 (FX.R2, Reach timed skulls built): the six skull slots have Reach cells `skull:<name>` (`kReachTimedSkulls`: engine id = bit of the skull mask = position in the engine's 41-name table, HS identifier
`skull_<name>`). The mask lives in TLS-resident game globals, so the worker cannot read or write it: the book works on the observer's copy (S = the mask right after `game_start`, live = S + every `skull_enable` the hook
sees) and a change is one guarded post `(skull_enable <skull> true|false)`. Owned = a bit of S, never switched on again or off; fail closed without an observed start, a readable mask, a published module identity or a verified channel.
Mission end / next start DROP the records without a write (the start re-applies the options mask; a restore post from inside a load detour is racy); the timer's `:off` restores in-mission. QUESTIONS #40.
