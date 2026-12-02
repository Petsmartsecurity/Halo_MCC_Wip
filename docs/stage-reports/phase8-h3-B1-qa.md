# QA 8.H3.B1 - Halo 3 in the apworld

Reviewer: Opus T2, 2026-12-02. Read-only: no source edited, MCC not launched, install only read (`maplib` opens `rb` + `ACCESS_READ`).
Scope: working-tree diff + untracked files vs HEAD 8e1be29, against ADR-007 D1-D7, B0 QA (M1, m3, m4, m7), executor report `phase8-h3-B1.md`.

## Verified independently
- **M1 / existing seeds.** Exported HEAD's apworld (`git archive`) into a scratch copy of `.toolchain/ap-run` and ran the new
  `h2_snapshot.py` against it: the output is **byte-identical** to the committed `h2_golden.json`, so the golden was taken from pre-refactor code.
  126 cases = H2-only and CE+H2 x per_game/one_final x fixed/random finals x h2_skullsanity 0/2 x 6 seeds, plus 5 extra combos (legendary,
  kills+effects, CE skulls all, finals early). The snapshot covers pool, precollected, locations, logic probes, RNG next value, fill, full slot_data
  and beatable. `ce_golden.json` / `test_ce_regression.py` are unchanged and pass. The data-package checks (h2/ce goldens) pass: the package only grows.
- **IDs.** H3 = 302000..310000 (n=2..10), chapters B+10+k = 302011..310012, 24 total (3+3+2+2+3+3+4+2+2), Storm skips idx 1. No overlap with
  CE 1xxxxx, H2 2xxxxx, skulls 9xxxx, effects 8xxxx or kills >= 1e9. No Arrival/Epilogue ids. The last mission is "Halo (Halo 3)" (D2). `K_ORDER` is a
  literal and equals the k values already in HEAD's `missions.json`. The literal id tables are in `test_halo3.py`.
- **missions.json.** The only changes are the D2 name and the rule text. `build_missions.py <MCC> missions.json --check` against the install
  -> `ok: up to date`, so the file is reproducible. `NAME_OVERRIDE` is the right place for the rename (generated data, not hand-edited).
- **Generator lift.** HEAD's `tools/h2/gen_apworld_missions.py` regenerated `halo2_location_data.py` byte-identical (cmp). Both `--check` gates (h2/h3) are ok.
- **Goal / options.** one_final draws `random.choice(enabled)` over [CE,H2,H3] in that order; with CE+H2 the list is `["CE","H2"]` as before, and a
  single game draws nothing. Starting candidates are in registry order (H3 last). The finals rule is `HasAll` over that game's pool. A game that is
  not the goal under one_final gets final "" and all its missions in the pool. Turning on `h3_enabled` raises OptionError unless the env var is
  set (bypassed only for a UT slot). Its visibility is `spoiler` when the var is unset, so the template hides it. Slot keys `h3_enabled` and
  `h3_final_mission` are written only with H3 on (m3). Random = 12 has a comment (m4). The UT passthrough has `h3_enabled`, and the regen
  test covers 4 H3 combos and compares `finals`/`pools`. `effect_pool` is empty with H3 on (ADR-006).
- **Regions/rules/fill.** H3 regions and entrances come from LEVEL_DATA. Chapters sit in their own mission's region. The generation matrix
  (H3-only, CE+H3, all three x 30 seeds x accessibility full/minimal, each fixed final) fills, is beatable, and the sphere sweep reaches every location.
- **Tests run.** Repo `unittest`: 210 OK. apworld: 256 OK (1 skip). `run-gates.ps1 -Fast`: all PASS (generated: 9 files up to date).

## Blocker / Major
None.

## Minor
- m1 `games.py` is close to "row plus data", but three places still name games: `generate_early.py:39` (the `what` message dict, KeyError for a
  new code: make it a `GameDef` field), `locations.py:25` and `:63-66` (per-game chapter blocks), and the option classes. ODST = row + data + ~4 lines. Acceptable.
- m2 The ADR-007 d4 path `tools/shared/gen_apworld_missions.py` is built as `tools/shared/apworld_missions_gen.py`. Align the ADR text when it is accepted.
- m3 B0 m7 is still open: "Crows Nest" (no apostrophe) is now pinned in the frozen tables and `tests/test_h3_missions.py`. Get an explicit user OK
  before release, since names freeze (D2 only covered "Halo").
- m4 The H3 options reuse `_H2_VISIBILITY` (`mcc_options.py:243,251`). It behaves correctly but reads as H2-only; rename it `_EXPERIMENTAL_VISIBILITY` at some point.
- m5 UT edge: a UT run *with a YAML* that sets `h3_enabled: true` against an H3-off seed keeps H3 on, because the slot has no key to override it. This is
  the same class of edge as the other emit-only-when-on keys and is not reachable for release seeds (experimental). Note it only.
- m6 Nothing gates `data/halo3/missions.json` against the install (manual `--check` only, as for H2). Fine while the maps are frozen at build 2025.08.16.

## Verdict
**GO** for 8.H3.B1. The minors are optional; m3 needs a user answer before H3 leaves experimental (B3). Nothing committed.
