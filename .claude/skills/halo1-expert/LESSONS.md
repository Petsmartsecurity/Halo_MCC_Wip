# halo1-expert lessons

## 2026-11-21 — Per-enemy IDs are not stable in CE
- Symptom: squads list more starting locations than actors they spawn (e.g. c10: 2,938 locations, 1,136 actors).
- Root cause: the engine picks a subset of starting locations per spawn, count scaled by difficulty.
- Fix: design check identity at squad/encounter level (docs/decisions/ADR-001).
- Rule: never key a check on something the engine chooses at random at runtime.

## 2026-11-21 — Encounter team is not hostility
- Symptom: every encounter reports team "default by unit".
- Root cause: CE defers team to the biped's default team.
- Fix: resolve actor_variant -> biped -> default team (enum_actors.py).
- Rule: resolve hostility from the unit, not from the encounter.

## 2026-11-21 — "Hostile" doesn't mean "killable" (343 Guilty Spark)
- Symptom: the first catalog had "first monitor kill" checks in c10/c20/d40.
- Root cause: the Monitor's biped is on the sentinel team, but he's invulnerable.
- Fix: `UNKILLABLE = {'monitor'}` in tools/h1/build_catalog.py + regression test.
- Rule: every new species/actor class gets a sanity check that it can be killed. Telemetry has the final say.

## 2026-11-21 — Squad actor isn't the whole story (QA M1)
- Symptom: Opus QA found 43 hostile squads (121 Normal enemies) and 4 whole encounters missing from the catalog.
- Root cause: 910 squads have no squad-level actor; their actors come from per-starting-location overrides.
- Fix: `effective_actors()` in build_catalog.py (overrides + squad actor) + regression tests.
- Rule: derive a squad's actors from every location, never from one field.
