# Cross-expert lessons (promoted by the orchestrator)

- 2026-11-21 — Never key a check on something the engine picks at random at runtime (from halo1-expert).
  Applies to every game expert.
- 2026-11-21 — "Hostile team" is not "killable": check for invulnerable story characters (from halo1-expert).
- 2026-11-21 — A hook signature must be unique in its module; first-match-wins hides ambiguity (from mcc-ap-expert).
- 2026-11-21 — Derive identity/hostility from the full data path (per-location overrides), not the first field
  that looks right (halo1-expert, QA M1). Expect the same trap in H2+ squads.
- 2026-11-21 — A gate must be scoped exactly like the code it protects (QA M2: pattern counts summed across modules
  could PASS a pattern missing from its real module). Every new gate gets a test that makes it FAIL.
- 2026-11-21 — Key any persisted per-game state by **seed** (and slot), never by server address; addresses and
  slot names repeat across seeds (Phase 2 QA B1). Applies to every future game's client state.
- 2026-11-21 — Generated/template functions (e.g. 81 Scaleform thunks) can't be told apart by update-proof bytes;
  find them through a name table or a unique caller (ADR-002). Applies to every game expert.
- 2026-11-21 — Label runtime structures from the code that builds them from tag data, not from consumers (halo1-expert,
  Phase 3 QA). Every game expert doing RE should follow this.
- 2026-12-06 — Hook functions that are reached indirectly (HS table, vtable, callback), or put a register-saving thunk in front of them: a C++ detour clobbers every volatile register, and a whole-program-optimised caller may keep a live value in R10/R11/XMM across a direct `call` (Reach `game_won_impl` 0x59330: HS corruption and a wild write). Gate `hook-callers` (`tools/shared/check_hook_callers.py`) walks every direct caller of every hooked function in every game DLL and the exe. Applies to every game expert (from the Reach crash audit).
