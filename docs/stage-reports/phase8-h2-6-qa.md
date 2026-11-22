# Phase 8 H2.6a/b QA (missions table + apworld)

Verdict: **no Blocker.** The apworld diff is sound and the script-reachability claim holds. M1 and M2 must be fixed
before anyone plays an H2-enabled seed, M3 before the first H2 seed is released.
Counts: 0 Blocker, 3 Major, 5 Minor, 6 Nit. Scratch scripts: `<scratchpad>/qa6` (replay.py, mut.py, fill.py, scan.py, dec.py,
anc.py, wk.py, last.py, live5.py). Ran: apworld tests 105 OK, root H2 tests 10 OK, `build_missions.py --check` OK.

## Major

**M1. An H2-enabled seed on today's launcher sends GOAL for the wrong mission.**
- Static reading, not run. `ap_bridge.cpp:413` is `m_finalMission = MISSION_NAME_TO_INDEX[slotData["final_mission"]]`.
  With CE off the new value is `""`; `unordered_map::operator[]` inserts 0, which is The Pillar of Autumn.
  `FINAL_MISSION:0` goes to the DLL, and completing Pillar of Autumn runs `SetGoalReached` + GOAL (persisted, resent on
  every connect). With both games on, completing only the CE final sends GOAL (`ap_bridge.cpp:206-213`).
- `test_halo2.py` pins `slot["final_mission"] == ""`. `required_client_version` is unchanged, so an old launcher connects.
- Fix: (a) launcher step: use `.find()`, treat `""`/unknown as "no CE final" (-1; the DLL already ignores idx < 0, but its
  own default is 9, so it needs an explicit "none"), and gate GOAL on per-game flags (ADR-004 Consequences).
  (b) Until that ships, stop H2 seeds reaching an old launcher: raise `required_client_version`, or make `h2_enabled`
  raise `OptionError` behind a dev switch.

**M2. `skullsanity` is sent unchanged with CE off, so skulls are forced with no items to release them.**
- `fill_slot_data` sends `skullsanity` = 2 for an H2-only "all" seed (pinned by `TestH2Only.test_final_and_slot_data`), but
  no skull item exists. The launcher sends `SKULLSANITY: 2`; `SetSkullsanityTier` sets `g_forcedOnMask = kScoringOnly`, and
  `ApplyForcedSkulls` writes a bitmap resolved from the exe, documented as "shared pointer chain, all games"
  (`data/skulls.py`). Scoring skulls would stay on for the whole seed. Whether halo2.dll obeys those bits is unverified.
- Tier 1 (default) and 3 only force skulls off, which is harmless.
- With both games and tier 2 the same bits are on in Halo 2 missions too, while H2 logic has no skull rule; those items do exist.
- Fix: `"skullsanity": value if ce_enabled else 0` (CE-only output unchanged); change the test. Record both-games + "all" as
  an open question for the observe-only H2 run.

**M3. Nothing enforces "chapter numbers are append-only" (ADR-004 decision 1).**
- `build_missions.py` numbers k by a running counter over non-excluded titles in title-index order. 05b is
  `[(ti0,k1),(ti1,k2),(ti2,None),(ti3,k3)]`: un-excluding ti2 "Pressure" makes it 209013 and moves the released 209013
  ("Sorry, Were You in the Middle of Something?") to 209014. 01b ti4 and 07a ti1-3 are tail entries and would be safe.
- All checks are self-consistent after a regenerate: the golden, the `h2-missions` gate and `ks == 1..n` all pass. CE golden's
  data package holds no H2 id. `test_chapters` even *requires* k to follow title-index order, the wrong invariant.
- Report line "append-only: they would become k=2..4" is true for 07a only, by luck of order.
- Smallest enforcement (about 10 lines, no git needed):
  1. In `build_missions.py`, a frozen table `K_ORDER = {'05b_deltatowers': [0, 1, 3], ...}` (title indices in k order).
     Number titles in `K_ORDER` by their position there; a new non-excluded title gets the next k after it. A title in
     `K_ORDER` that is now excluded raises.
  2. In the tests, a literal dict of the 14 missions + 40 chapters `{id: name}` as of the first release, asserting
     `H2_*[name] == id` for each. New entries are only ever added. This also freezes location names (a
     renamed location is as breaking as a renumbered one) and catches a mission-order change in MCC's `Halo2.json`.
  A check against `git show HEAD:` is weaker: it skips on a fresh repo and forgets after two commits.

## Minor

**m1. Goal/final logic under skullsanity=all is weaker than the game (pre-existing upstream, kept as is).**
- `item_handler.cpp:70-81` opens the final when the other 9 are COMPLETED. Logic only needs their Access items, but each
  `X Complete` needs `skulls_required` skulls. 420 fuzzed generations (below): final "in logic" before all Completes in 43 tier-all
  sphere states; 9 accessibility=minimal + tier-all slots where some Complete is never in logic although "beatable".
- It never fails fill and is not a hard lock: missions can be completed with skulls on, just out of logic.
- New effect: with both games, H2 Access items (or other slots' items) on CE-final chapters inherit the weak rule.
  For H2, Complete has no extra rule, so "all Access" equals "all Complete": **exact**.
- Fix (deliberate; changes CE seeds and the golden): under tier all, AND the same `HasFromListUnique` rule onto the CE final.

**m2. The CE golden is genuine but has holes.**
- Genuine: HEAD `apworld/halo_mcc` from `git archive` into a scratch AP tree, golden replayed there: **60/60 identical** (two
  random hash seeds), and its data package equals HEAD's exactly (3,311 locations + items). New code: 60/60.
- Mutations of the new code (scratch): 9 of the 11 that change CE output are caught: final drops one mission, skulls_required+1,
  extra RNG draw, skull classification, real rule on kill locations, skull rule on inverted tier, slot skullsanity, dropping
  the final's chapters, `h2_enabled` default on. **Missed:** (a) completion condition replaced by "always True":
  `test_ce_regression` passes (only CE+H2 tests catch it); (b) `SAFE_PERCENT` 50 -> 60: no case has
  `kill_milestone_max_percent` > 50, so the EXCLUDED progress type is never in the hash (I did not run `test_killsanity` on this one).
- Fix: record `mw.has_beaten_game(st)` in each probe; add a case with interval 25, percent 90. Recapture from HEAD
  (702b51e) the way I did.
- The capture script is not committed and fill hashes depend on the Archipelago version, so the golden cannot be legitimately
  regenerated after an AP upgrade. Add a small `--write` and the source commit id to the JSON.

**m3. Generated `halo2_location_data.py` fails its own gate on a CRLF checkout.**
- `mcc-ap/.gitattributes` is `* text=auto` and `core.autocrlf=true`, so a fresh clone or a branch switch writes CRLF (hence
  the "LF will be replaced by CRLF" warnings). I ran `--check` on a CRLF copy: `DRIFT`; `test_committed_output_current` also
  compares bytes. Same pre-existing flaw for `halo_ce_kill_data.py`. Root files are fine (`eol=lf`).
- Fix: in `mcc-ap/.gitattributes`, `apworld/halo_mcc/data/halo2_location_data.py text eol=lf` (and the kill data), or
  compare with CRLF normalised.

**m4. Any `type-9 / value-type-10` node counts as a wake.**
- `sleep_forever <script>` has the same argument type and is common (03a, 04a/b, 05a/b). A title whose only reference is
  `sleep_forever` would be called used. No such title today: I traced every k title and each has a real `wake` from a live chain.
- Fix: count only arguments whose function name is `wake`, plus script calls.

**m5. The variant rule merges any two titles shown by the same script.**
- Only 03b hits it, correctly. A script showing two titles in sequence would silently lose a chapter.
- Fix: whitelist 03b, else raise.

## Nit
- n1. `K_ORDER` aside, `title_scripts` does not treat command scripts (type 5) as entry points, nor follow
  `cs_run_command_script` (value type 0x15). Result-neutral today (item 4), but add type 5 to `SCRIPT_AUTO` to keep the claim honest.
- n2. `tools/run-gates.ps1` also re-spaces the untouched `launcher-killmap` line. No gate is weakened.
- n3. `levels.py` now has mixed line endings in the working tree (git normalises on commit).
- n4. 03b's location is named after the Normal title; Heroic/Legendary players see another. Note it in player docs.
- n5. `rules.py` `missions` list is dead code (pre-existing).
- n6. `print("creating entrance...")` noise now grows by 14 lines per H2 slot (pre-existing).

## 1. Fill and logic evidence
Solo: 120 seeds each CE-only / H2-only / both, plus 60 multiworlds of 2-4 slots with mixed games; options random:
skullsanity 4 tiers, skulls_required {0,3,8,13,14}, every final value + random, accessibility full/minimal, kill intervals.
**0 exceptions, 420/420 filled and beatable, 0 unreachable locations in any accessibility=full slot.** H2-only never has an unreachable
Complete. CE off creates no CE region/item/skull/kill. ID and name uniqueness OK. `set_rules` per-game finals correct.

## 4. Script reachability (07a Gravemind, 05b Pressure): the claim is RIGHT
Checked independently over the decompressed images (maplib, `rb`):
- `chapter_thanks/grudge/graves` (07a, script indices 216-218) and `05b_title1_alt` (109): **zero** nodes reference them,
  searching all nodes, owned or not: wake/script args (vt 0x0A), script calls (type 10), cs args (vt 0x15).
  The live siblings `chapter_job` and `05b_title1` are found by the same search (woken by `mission_highcharity`, `gondola_01_start`).
- Not "woken by value that isn't an index": on all 15 maps every vt-0x0A argument (3,745) has value == index of the script its
  string names (0 mismatches, 0 null), and every `wake` argument is a literal (9, 0x0A) node. No computed wakes exist.
- By name: each suspect name occurs **once** in the whole image, its own script-table entry (siblings occur 2x: entry +
  string data). Placement script, order Entry Script, trigger Exit Condition and AI Script Reference fields all store the name
  beside the index, so none refers to them; a scan of scnr name+index fields gave no hit on the suspect indices. halo2.dll
  contains none of the three names I searched (`chapter_thanks`, `chapter_grudge`, `title1_alt`; ASCII and UTF-16).
- All `cinematic_set_title` nodes are owned by a script; vt 0x10 nodes appear only under `cinematic_set_title`. Script types in both
  maps: startup 1, dormant, static, command; no continuous or stub. Node types are 8/9/10/13 plus freed 0xBABA slots.
- Recomputing with command scripts live, and with command + static scripts live, gives an **identical** used/dead table on all 15 maps.
- Bodies are plain (fade, set title, sleep); `mission_highcharity` wakes `chapter_job` and 12 encounters, never these. 07a also has other
  orphans (`objective_phantom_clear`, `sc_garden_a_tram_reminder`, ...), consistent with cut content.
- Left open: only an engine path outside scripts. Title-event telemetry from the observe-only build is still the right confirmation.

## 5. Can every k chapter be obtained?
Yes, statically. For each of the 40 k titles I decompiled the title script and every ancestor to a startup script:
- **No `if` on difficulty or co-op anywhere on a live wake path.** The only condition is `(if (> (player_count) 0) (start))`; the
  `(if (not <global>))` ones are in unreached `test_*` statics. Inside title scripts the only branch is 03b (legendary / heroic / else),
  one title per difficulty including Easy, so the DLL must map title_index 0, 1, 2 to k=1.
- No title script is a `sleep_forever` target. Encounter killers (`sleep_gondola_01`, `sleep_temple_ent`, ...) run from
  `mission` and unreached `teleport_*` statics; I did not decompile `mission`'s order, so one firing before its title during a
  sequence break is untested.
- Every wake follows an ordinary trigger volume, device or cutscene. Sequence breaks or a mid-mission start can skip one; the mission can be replayed.

## 6. Tests, gates, determinism
`missions.json` regenerates byte-identically; `gen_apworld_missions` output is order-stable, LF, ASCII. `h2-missions` checks
apworld vs JSON only; JSON vs maps is `test_h2_missions.Golden` (skips without MCC). No existing gate or test was weakened. No test
covers multiworld or accessibility=minimal; add one 2-slot (H2-only + CE tier all) fill.

Side effect of this review: my first scratch replay let pyximport rebuild `_speedups` in `C:\Users\jwmew\.pyxbld`; the link
failed (the .pyd was locked) and that file was not replaced. I then removed the .pyx from the scratch copies. Repo and MCC untouched.
