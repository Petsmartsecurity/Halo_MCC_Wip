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

## 2026-11-21 — Squad and platoon were swapped in the first RE pass (Phase 3 QA blocker)
- Symptom: I read ai_index kind 1 as "squad" and so took actor +0x30 / the 0x0C array as the squad.
- Root cause: I labelled the ai_index kinds by guess. The runtime init (0xbe07c8) copies tag squads (+0x80, 0xE8 B)
  into the 0x20 array and tag platoons (+0x8C, 0xAC B) into the 0x0C array.
- Fix: research doc + ADR-003 + this skill corrected. Squad = actor +0x2E, squad record = 0x20 array.
- Rule: label a runtime structure only from the code that *builds* it from tag data (whose layout we have),
  never from how a consumer happens to switch on it.

## 2026-11-21 — A check the hook can't observe = an unbeatable seed (Flood infection forms)
- Symptom: the apworld got "First Flood Infection Kill" checks, and milestone thresholds counted infection forms.
- Root cause: swarm actors die through 0xc044c8, never actor_died (Phase 3 QA #2). The catalog only knew killability,
  not observability.
- Fix: `UNCOUNTABLE = UNKILLABLE | {'flood_infection'}` in build_catalog.py, a regression test, and 198 checks retired
  via the append-only mechanism (no ID changed).
- Rule: a check may only depend on events the hook demonstrably sees. When the hook's coverage changes, re-derive the
  catalog.
## 2026-11-22 — Count kills by actor variant, not by the squad it dies in (PLAN 5.6)
- Symptom: run 2 telemetry: only 87 of 166 real a30 hostile kills (and 209 of ~305 in a50) were counted.
- Root cause: CE scripts migrate actors (`ai_migrate`) into empty "destination" squads (0 starting locations/counts) and
  some actors report enc/sq = -1. The (enc, sq) in a death/erase is the squad AT DEATH TIME, not where it spawned, so
  a catalog-squad gate drops them. Kill-count totals (`<m>/counts`) come from source squads and were fine.
- Fix: count by actor variant (tag index) being hostile + countable per map data; encounters set a non-default team in
  only one place (d20 enc 49, hostile -> hostile), so the actor's default team suffices (asserted in a test).
- Rule: never attribute a kill to a squad/encounter from death-time fields; squad/encounter checks need origin tracking
  (handle -> spawn squad) first. Replay real telemetry through any new counting rule before shipping it.

## 2026-11-25 - HS tag arguments resolve only through the scenario `references` block (effects, QA B1)
- Shields Down was changed to `(damage_object "<jpt! tag>" ...)`. The tag existed in all 10 maps' tag arrays, and the gate
  checked exactly that, but the in-mission HS compiler (parser 0xbfafe8 for types 0x18..0x1f: sound .. object_definition,
  incl. damage) only searches scenario +0x4b4 `references`. The tag was in none of them, so the whole `begin` failed to
  compile: a silent no-op, and the trap was consumed (acked before the post).
- Rule: any HS argument that names a tag must be in that map's scenario `references` block; check that condition in the
  gate, not "tag present in the map". Effects that need arbitrary tags go native (phase B).

## 2026-11-25 - Not every `TagID` field is a tag id (tag merge spike)
- Symptom: the first sniper closure reached sky/ui tags and differed per donor map.
- Root cause: sound permutation `cache tag index` holds the small index 1 (the engine zeroes it in 0xa9b8c0), and a walker that treats every TagID as a reference follows it to tag 1.
- Fix: `NON_REF_TAGIDS` in `tools/h1/tag_closure.py`; closure is now identical across all five donors and the digest check proves it.
- Rule: a closure/digest must be compared across independent sources (other maps) before trusting its size; a map-dependent result means the walker follows junk.
