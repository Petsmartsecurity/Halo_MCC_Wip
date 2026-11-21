# archipelago-expert lessons

## 2026-11-21 — Inferred ID scheme was wrong-shaped
- Symptom: ADR-001 first put kill checks at mission offset +100..999.
- Root cause: inferred from C++ literals; the apworld's constants.py says the last 3 digits are type(2)+index(1)
  and upstream plans more types.
- Fix: kill checks moved to a dedicated range (ADR-001 §3).
- Rule: read the apworld's constants before allocating any ID.

## 2026-11-21 — Upstream apworld bugs (code read; to be proven by AP tests)
- `locations.py:13` data package name is `"{level} Complete "` (trailing space), but `:30` creates
  `"{level} Complete"`, so the names don't match.
- `MCCItem.game` / `MCCLocation.game` = `"Halo Master Chief Collection"` != world game `"Halo The Master Chief Collection"`.
- `__init__.py:46` `get_filler_item_name` drops the return value (returns None).
- Fix: open — fix in the fork with a WorldTestBase test each; offer upstream PR (needs user OK).
- Rule: run AP's generic world tests on any apworld before building on it.
