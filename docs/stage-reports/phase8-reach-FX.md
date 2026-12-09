# 8.REACH.FX (R0 T1, R1 T2, R2 T2): Halo: Reach effect items - stage report, 2026-12-09

Goal: apply the existing effect slots in Halo: Reach (experimental, `HALOAP_EXPERIMENTAL=1`). Research + defaults: `docs/research/reach-effects.md`, QUESTIONS #38 / #40. ADR-006 amendment 2026-12-09.
**Nothing here has run in the game.** The gen3 post channel itself (`Gen3PostHaloScript`) has also never run in a game (DeathLink R-G3-3 still open): effects are its first caller, so Medkit is the first thing to try.

## Built
- **FX.R0 (d560b30)** gate `reach-effect-commands` (`tools/reach/check_effect_commands.py`, baseline `data/reach/effect_commands.json`, `tests/test_reach_effect_commands.py`, in `tools/run-gates.ps1`): each Reach cell statement must be exactly
  `(if (not (game_is_cooperative)) (...))` and resolve in haloreach.dll's script table (one non-stub entry, flags, arity, types DERIVED per game: unit 0x48 / object 0x47 / object_list 0x20 / skull enum 0x44; deny list; no `set`); skull rows tied to the engine's 41-name skull table
  (position = engine id) and `data/reach/skulls.json`. 18 mutation tests.
- **FX.R1** Tier A cells in `effect_table.h` (`Game::Reach`): 81001 Medkit, 81011 Invulnerable (20 s, `object_cannot_take_damage (players)`), 81013 Moon Gravity (30 s, held in m45), 81101 Shields Down (shield 0, then the 5 s stun as TWO posts: cell statements are joined by `|`).
  `effects.cpp`: `EffectsSetReachInMission` (driven by the observer's campaign run gate = the DeathLink live state, so never Firefight / menu / after the win), `EffectsOnReachRevert` (revert + restart detours), `EffectsOnReachGone`; the post channel is probed with `Gen3CanPost` before the lock
  (fail closed: unverified = nothing posted, nothing consumed, one "held" line); alive gate from `DeathLinkPlayerDeathSeq` (15 s or revert / restart / load); `PostReach` posts each statement through `Gen3PostHaloScript`; EVERY Reach post is logged (`applied` / `undo` / `cleanup` / `reassert`, `POST FAILED`).
  `effect_queue.h`: Reach in the `m_touched` revert rule, `SplitStatements`, `GroupBlockedOnMap` for Reach (m45). apworld: `EFFECT_SUPPORT` + `"REACH"` for the four slots, option text, tests (`TestReachSeeds`: CE+Reach / Reach-only / CE+H2+Reach seeds contain only the four; pool = intersection).
  Native tests: `test_effects.cpp` +Reach cases (table, dispatch, never outside a Reach mission / unverified channel / dead player, m45, revert, mission change, failed post).
