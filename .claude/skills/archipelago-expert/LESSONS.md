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
- Confirmed 2026-11-21 by running the world: 9 'Complete' names missing from the data package, game string wrong on
  every item/location, filler returns None. 4 new tests failed first, then passed after the fixes.
- Fix: fork commit on feature/killsanity (`apworld/halo_mcc/test/test_datapackage.py` + 3 one-line fixes).
  Upstream PR is still open and needs the user's OK.
- Rule: run AP's generic world tests on any apworld before building on it.

## 2026-11-21 — Unpacked .apworld != source folder
- Symptom: AP `test_world_manifest.test_no_container_version` failed for our world (1 of 385 generic tests).
- Root cause: I imported the *packaged* release; the packager adds `version`/`compatible_version` to
  archipelago.json, and a source world must not define them. Not an upstream bug.
- Fix: removed both fields (fork commit "Vendor zlib 1.3.2 ...").
- Rule: when importing an .apworld as source, strip packager-added fields; always run AP's generic tests too.

## 2026-11-21 — Retired catalog checks leave the data package
- Note: gen_apworld_kills.py emits only live checks, so retiring removes a location name from the data package.
  Harmless before the first release. After a release, keep retired names in location_name_to_id (and never create
  them), so old seeds' data packages stay valid.
- Rule: once published, data package entries are append-only too.
