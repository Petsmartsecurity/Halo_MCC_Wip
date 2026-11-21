# Cross-expert lessons (promoted by the orchestrator)

- 2026-11-21 — Never key a check on something the engine picks at random at runtime (from halo1-expert).
  Applies to every game expert.
- 2026-11-21 — "Hostile team" is not "killable": check for invulnerable story characters (from halo1-expert).
- 2026-11-21 — A hook signature must be unique in its module; first-match-wins hides ambiguity (from mcc-ap-expert).
- 2026-11-21 — Derive identity/hostility from the full data path (per-location overrides), not the first field
  that looks right (halo1-expert, QA M1). Expect the same trap in H2+ squads.
- 2026-11-21 — A gate must be scoped exactly like the code it protects (QA M2: pattern counts summed across modules
  could PASS a pattern missing from its real module). Every new gate gets a test that makes it FAIL.
