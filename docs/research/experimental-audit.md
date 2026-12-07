# What is "experimental" about Halo 2, Halo 3, ODST (audit 2026-12-07, read-only)

Gate: `generate_early.py:53-59` raises OptionError for `g.experimental` games (`games.py:34-37`, all three True) unless slot_data passthrough (UT) or `HALOAP_EXPERIMENTAL=1`. Options are also hidden from the template (`mcc_options.py:9`).
**Orchestrator "Where we are" table is wrong for H2 and ODST** (it says H2 Locking "yes", ODST "partial"): the code says otherwise, see the rows below. Fix it with the flag work.

## Halo 2: observe-only, NOT playable as an AP game (verdict: furthest from leaving the flag)
| Item | State | Source |
|---|---|---|
| apworld | regions, 14 pool missions, chapters, skull items + 8 (15 with option) skull locations | `phase8-h2-6-apworld.md`, `phase8-h2-9b-skulls.md:37` |
| DLL locking | none: "Observe only", every detour calls the original | `h2_observe.cpp:10-13` |
| Completion / chapter checks | DLL sends no MISSION_COMPLETE / CHAPTER / MISSION_LOAD (grep: none in h2_observe.cpp); launcher only logs `H2:` lines | `ap_bridge.cpp:385-389`, `PLAN.md:67` (8.H2.7c open) |
| Skulls | claim/apply hooks log only; no check, no forcing | `phase8-h2-9b-skulls.md:37`, `PLAN.md:67-69` (8.H2.9c after R1-R3) |
| Effects | built (F3a/F3b, QA GO), sheet `playtest/PLAYTEST-h2-effects-2026-11-29.md`; no result report found | `phase8-fx-F3a-qa.md`, `F3b-qa` |
| DeathLink | built DL5b, not playtested | `dl5b-halo2.md`, `halo2-expert/SKILL.md:9` |
| UT | passthrough skips the gate; not tested with the real UT client | `generate_early.py:54`, `PLAN.md:93` |
| Hide-locked UI | none (8.UI open; H2 rows skip the CE allocator filter) | `PLAN.md:78-86`, `halo2-expert/SKILL.md:16` |
| Co-op | observe-only co-op session played 2026-11-27 (logs identical); shared-slot design not built | `PLAN.md:87`, `QUESTIONS.md #18`, `playtest/coop-h2-2026-11-27/` |
| Playtested | observe sessions + co-op (base hooks seen). Locking/checks/DL never | `docs/COOP-H2.md:3-4` ("no checks yet") |
| Open bugs/limits | 07a Gravemind chapters 2-4 excluded (`phase8-h2-6-apworld.md:92`); co-op dedupe of double `complete`/skull lines (`PLAN.md:87`) | |
**Exit criteria:** (1) 8.H2.7c: H2 mission lock (Access items) + MISSION_LOAD/COMPLETE/CHAPTER sending + launcher H2 goal handling (launcher side exists: `game_progress.cpp:195-199`); full gate + Opus QA (T2). (2) User playtest: locked mission refused, one mission's chapters+complete reach server, final mission goal (H3 B3 sheet is the template). (3) Skull decision: either 8.H2.9c checks+forcing, or ship with skull locations suppressed (they are unreachable today). (4) Co-op: hold/guard (QUESTIONS #18) or document unsupported. (5) Bump `required_client_version` + `killsanity_version` (`PLAN.md:91`). Gate message "Halo 2 only observes in the game for now" is **accurate** today.

## Halo 3: locking + completion + chapters done and playtested (verdict: closest; mostly docs/gate-text work)
| Item | State | Source |
|---|---|---|
| apworld | 9-mission pool, chapters (24), final option, goal modes | `phase8-h3-B1.md`, ADR-007 |
| Locking | `change_immediate` pre-hook, NULL on queued path; D7 fail-closed; D9 menu after win | `h3_observe.cpp:21-22`, `phase8-h3-B2.md`, ADR-007 D9 |
| Checks | MISSION_COMPLETE (game_won), CHAPTER; no kills, skulls, effects | `h3_observe.cpp:305-336`, `halo3-expert/SKILL.md:8-10`, `PLAN.md:52` (8.H3.K) |
| Playtested | B3 PASS 2026-12-03: refusal, chapters, completion, revert no-count, reload x6 | `stage-reports/playtest-2026-12-03-h3-locking.md` |
| Not playtested | D9 with an UNLOCKED next mission (`:16`, `:35`); non-queued `quit` lock path never seen (`PLAYTEST.md` step 6); final mission/goal on a real run; multi-game goal with H3; observe_logging=0 step 7; DeathLink (DL5c built) | same + `dl5c-halo3-odst.md` |
| Hide-locked UI | none; list logs `0 allocs`, needs own row-builder research (8.UI) | `playtest-...h3-locking.md:25-27`, `PLAN.md:78-86` |
| Co-op | unplayed, DL held in co-op | `QUESTIONS #32e` |
| Other limits | effects: no H3 cells so no effect slot is generated with H3 on (ADR-006 completeness rule, `ADR-007` goal para); UT untested with real client | `PLAN.md:93` |
**Exit criteria (smallest):** (1) one short user run: win a mission whose NEXT mission is unlocked (D9), plus finish the final "Halo (Halo 3)" and see the goal on a local room; (2) DL5 all-games sheet for H3 (or ship H3 with DeathLink documented untested; `PLAYTEST.md` DeathLink section); (3) decide that locked missions staying visible (8.UI) is acceptable for release, else wait for 8.UI; (4) bump required_client_version/killsanity_version. ADR-007 D6 ("stays experimental until B3 passes") is **already satisfied**; the remaining reason is breadth, not B3. Gate message "no launcher or DLL side yet" is **false**: replace with e.g. "Halo 3 has missions, locking, completion and chapter checks only (no kill checks, skulls or effects yet; some paths untested)".

## Halo 3: ODST: observe-only (verdict: apworld exists, nothing locks or checks; B not started)
| Item | State | Source |
|---|---|---|
| apworld | 8 pool missions (hub has no Complete, #19=C), final, optional beacon (6) / audio-log (30) checks, Access gating | `phase8-odst-A.md:11-17`, `QUESTIONS #19,#20`, `halo3odst-expert/SKILL.md:28` |
| DLL | 14 log-only hooks + level_advance + DL unit_die; "Nothing is locked, checked or written" | `odst_observe.cpp:14-17`, `ap_bridge.cpp:395-399` |
| Locking / completion | none. Needs hub-exit id 0x4F4 -> no location, level_advance -> MISSION_COMPLETE, gen3_lock_logic row | `halo3odst-expert/SKILL.md:29-30,38-39`, ADR-007 ODST addendum |
| Skulls / effects / kills | not started; beacons/audio logs/segments are options but never sent | `QUESTIONS #14,#20c` |
| Playtested | observe PASS 2026-12-04: 14 hooks, hub->flashback->hub, chapters, revert/quit. Audio logs and Firefight NOT seen; menu row count not recorded | `stage-reports/playtest-2026-12-04-odst-observe.md:8-20` |
| Open limits | 15 of 16 hook slots used (`kMaxHooks`, `LESSONS.md`); hide-locked UI (0 allocs); DL5c unplayed; chapters 6 flashbacks' k-order | `halo3odst-expert/SKILL.md:23,38-39` |
**Exit criteria:** 8.ODST.B (T2, full gate, Opus QA): lock via `change_immediate` + hub/beacon vetoes (design D2 `odst-ap-design.md:211`), completion from level_advance, chapter sending, launcher `ODST_*` messages and `GameProgress` ODST (digit 5 is "reserved" in `game_progress.h:48`; no ODST code in `game_progress.cpp`); user playtest like H3 B3 (+ audio logs, beacon checks if the options stay); decide Firefight/segments stay out; bump versions. Gate message "Halo 3: ODST has no launcher or DLL side yet" is **partly stale** (observer exists; locking/checks do not): say "ODST only observes (no locking or checks yet)".

## Places that say experimental / observe-only (update when each flag drops)
- Code: `generate_early.py:55-57` (three stale messages), `games.py:22,34-37` (comment + flags), `mcc_options.py:7,9` (comment, `_H2_VISIBILITY` used by all three; rename per `phase8-h3-B1-qa.md:37`), docstrings `:166-167,174,197,218,229` (H2), `:240-241,248` (H3), `:266-267,274,294,301` (ODST; "not in the launcher or the game DLL yet" is false for H3). `:310` (effects) is a separate flag.
- Docs: `README.md:6` (Reach "observe only so far"), `docs/FRIENDS-SETUP.md:4-5,64,90,130`, `playtest/multiworld-all-games/Halo.yaml:4-7,10`, `docs/PLAN.md:12` (says H3 observe-only: stale), `:91`, `docs/PLAYTEST.md:192,229,255` (+ observe-only headings `:64,103,121,163`), `docs/COOP-H2.md:3-4`, `docs/telemetry-format.md:20-22,75-101` (observe-only wording; keep for ODST/H2 until B), ADR-005 `:3`, ADR-007 `:23,27` (D6), `docs/research/h3-base-support.md:53,190`.
- Skills: `.claude/skills/halo-ap-orchestrator/SKILL.md:58-60` (wrong H2/ODST rows), `halo2-expert/SKILL.md:8,99-100`, `halo3-expert/SKILL.md:9`, `halo3odst-expert/SKILL.md:8`, `mcc-ap-expert/SKILL.md:26,62`.
- Not changing: `dox2/` is a stale copy (not audited); `docs/stage-reports/*` are history.
- Tests/env: `test/__init__.py` sets `HALOAP_EXPERIMENTAL=1` and `test_release.py` clears it (`phase6-release.md:16`); a flag drop per game needs the release test updated.

## Order suggestion
H3 first (2 small playtest items + text), then ODST B, then H2 7c+9c (biggest: no sending at all). Until then consider one gate message each, as above.
