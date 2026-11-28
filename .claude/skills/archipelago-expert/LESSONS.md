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

## 2026-11-22 - AP scratch copies let pyximport write outside the project
- Symptom: a QA replay in a scratch Archipelago tree made pyximport try to rebuild `_speedups` in the user's home `.pyxbld`
  (link failed, the .pyd was not replaced, but temp files were left outside the project).
- Root cause: `_speedups.pyx` in the scratch tree was newer than the cached build.
- Fix: the reviewer removed the .pyx from its scratch copies.
- Rule: run AP code in `.toolchain/ap-run`; a scratch AP copy must delete `_speedups.pyx` and `intset.h` before any import.

## 2026-11-22 - Released IDs need a literal freeze, not a regenerate-and-compare
- Symptom: chapter numbers came from a running counter; every gate would still pass after a renumber (QA 8.H2.6 M3).
- Root cause: generator, generated file and golden were all regenerated together.
- Fix: `K_ORDER` in tools/h2/build_missions.py + a literal id -> name table in tests/test_h2_missions.py.
- Rule: anything released gets a hand-frozen table that only grows.

## 2026-11-24 - A cap must come from what a run produces, not from the map; world_version is three integers
- Symptom: the kill-count cap used the enemies placed in the map (a10 143 vs 133 really counted; b40 telemetry union 663 vs a real
  complete run of 384), and the planned release label "1.2.3-killsanity.1" cannot be a manifest world_version.
- Root cause: map counts include squads that never spawn on a route; a union of two sessions double counts; AP's
  `tuplize_version` does `int()` on each dot-separated piece, so no suffix is allowed.
- Fix: PLAN 6.R: per-run measured basis (tools/h1/kill_basis.py, complete runs only), apworld manifest 1.2.10, label kept in docs.
- Rule: derive any "reachable in one run" figure per run and per complete run, never as a union; check manifest strings against AP's parser.

## 2026-11-24 - Generate.py waits for Enter on any error
- Symptom: a scripted `Generate.py` call hung for 10 minutes with 0 CPU after a YAML error ("Press enter to close.").
- Fix: run it with `< /dev/null` and `-u`, output to a log file. A YAML for a game also needs its own (even empty) option section.
- Rule: never run AP entry points interactively from a script; redirect stdin.

## 2026-11-24 - New option on a released world: prove "off" with the old golden, add new cases only
- Rule: with a new option off, draw no random numbers (get_filler_item_name returns "filler" before touching world.random); add golden cases for the option on instead of re-capturing, and check the old cases are byte-identical.

## 2026-11-27 - test against a released Archipelago, not main
- The run tree was upstream main (`__version__` 0.6.9, unreleased). The generated YAML template said `requires: version: 0.6.9` and the friends guide told players to install a version that does not exist (latest release: 0.6.8). Rule: pin `.toolchain/ap-run` to the newest release tag (`gh api repos/ArchipelagoMW/Archipelago/releases`), run the apworld tests there, and never quote a version number from the dev tree to players.
