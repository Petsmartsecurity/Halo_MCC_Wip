# QA 8.REACH.2 - Reach actors and missions data (Opus QA, 2026-12-02)

Scope: uncommitted `tools/reach/{enum_actors,build_missions}.py`, `data/reach/{actors,missions}.json`, `tests/test_reach_{enum,missions}.py`, gate lines, REGISTRY, QUESTIONS #25. Maps read-only through `tools/reach/maplib.py`; nothing written outside this file.

## Verdict: GO-with-fixes (0 Blocker, 1 Major, 5 Minor)

## Major
**M1 Scan basis designer vs designer+templated is left "U/R" but the maps settle it statically.** Report ("Open (R/K): designer vs
templated spawn basis") and `_meta.fields` ("the true figure lies between the columns") leave 8.REACH.K to choose. Independent recount
over all hostile squads on the 10 gameplay maps: every squad that has templated cells has designer cells too, and the templated block is
an exact copy (cell name, Normal count, difficulty flags, characters, vehicle): m10 71/71, m20 45/45, m30 121/121, m35 88/88, m45 38/38,
m50 97/97, m52 138/138, m60 183/183, m70 29/29, m70_bonus 15/15 identical; 0 templated-only squads; per-squad max(designer, templated) =
designer on every map. So `designer_templated` double-counts (m52 508 = 2 x 254, m60 952 vs 488) and would inflate the 70% scan basis
1.2-2x into unreachable milestones. Fix: state in `_meta`, the report and reach-scoping section 2 that the scan basis is `normal_hostile`
(= designer, and `legendary_hostile_est` likewise) and that templated cells duplicate designer cells (keep the column only as a cross-check,
or add a test asserting the identity so a future map change is caught). The R question shrinks to "does the engine spawn a cell twice" (no evidence).

## Minor
- m1 "28 chapter checks" includes Lone Wolf `ct_hill` (k=1) although `pool: false` gives it no locations under #22 A: 27 in-pool chapter locations; say "28 k-assigned, 27 locations under (A)" in the report/#25a.
- m2 Null-crew vehicles are hostile by the amended rule and are a large share on some maps (Normal designer: m45 133 of 317 = space_phantom 40, space_banshee 42, seraph 21, beam_turret 12, tuning_fork 11; m70 phantom 18; m20 phantom 12). Phantoms/turrets are often unkillable or leave: record as the main input to the "vehicle crew kill semantics" R item for 8.REACH.K.
- m3 Squads with unresolvable characters (palette entry with a null tag) stay `unknown` and uncounted: m30 `sq_cov_ovr_banshees` (2), m45 `sq_cov_fin_hunters0` (2, Covenant by name/group). Small (<=0.6%); note in the report rather than guess.
- m4 Character Type entries carry their own difficulty flags and Chance (scnr.xml Character Type +0x0/+0xE); team resolution ignores them. No effect found (no conflicts), but say so in `RULE`.
- m5 `mule` (m30) and `reach_moa` (m10, team default) squads are `other`, not hostile: correct per the rule, worth one line in the report since Mules do attack.

## Checks passed
1. Hostility: no squad's explicit team disagrees with its characters' class on any map. Noble team (spartan_carter/kat/jun/emile/jorge), troopers/ODSTs/militia, civilians, Falcons/Pelicans/Warthogs with `null_human_*` crews are friendly; Covenant infantry via unit team, Brutes via unit (covenant), Banshee/Phantom/Wraith/Shade crews `null_cov_*` hostile. Script allegiance scan (all 10 maps): only `ai_allegiance`/`_break`/`_broken` between human and player (the betrayal mechanic); no Covenant/human flip, so static classes hold.
2. Per-difficulty: cell flags bits 0-3 Easy..Legendary match scnr.xml; Reach cells have only a Normal count (no insane count), so `legendary_hostile_est` = flag-filtered designer is the right static figure; scaling stays U as reported.
3. Chapters: 29 titles, 28 k-assigned; `ct_wall` verified: `tit_wall` (static) is called only from dormant `f_wall_title_control`, whose only reference in m70 is the argument of `sleep_forever` in `f_wall_kill_scripts` (no wake, no call). `ct_corvette_alt` shares the live script `show_chapter_title_corvette` and text with `ct_corvette`: excluded as a variant, listed in `variants`. `pool: false` for m05, m70_a, m70_bonus with notes. Names match #22; curly quotes stored as `’`.
4. `--check` against the install: actors ok, missions ok (rc 0 both). Reach tests 13/13 OK. `run-gates.ps1 -Fast`: all PASS (generated: 13 up to date).
5. `git status`/`git diff --stat data/`: only `data/reach/` (untracked) changes; H2/H3/ODST data and shared tools untouched.
