---
name: halo-ap-orchestrator
description: Orchestrates the Halo MCC Archipelago killsanity fork in Claude Root/halo-ap. Use at the start or end of any work session or plan step on this project, when deciding which expert (archipelago, mcc-ap, halo1..halo4) should handle a task, before writing any new script (check the shared-tool registry first), and when running gates or recording cross-expert lessons.
---

# Halo AP orchestrator

Project root: `C:/Users/jwmew/Claude Root/halo-ap`. Read `CLAUDE.md` there first, then `docs/PLAN.md`.

## Roles (from the user's standing model)
- Orchestrator (main session): owns the plan, briefs executors, reads diffs personally before accepting.
- Executors: `Agent` with `model: "sonnet"`, briefed with: the plan step id, the expert skill(s) to read,
  the tools from the registry to reuse, the done-criteria. Executors return <=5 lines. A stage report
  (`docs/stage-reports/<step>.md`, <=40 lines) only for T2 steps; T1 steps put the summary in the commit message.
- QA tiers (ponytail audit 2026-11-26: all 5 blockers and ~46 majors in 23 reviews came from the T2 kinds below;
  the follow-on steps found none):
  - **T2, Opus QA:** reverse-engineering claims before they are hooked; the first code of its kind injected into a
    game (a new hook, native call or memory write); launcher / AP protocol / slot_data / location or item ID changes;
    anything that ships to friends for the first time.
  - **T1, no Opus:** follow-on edits to an already-reviewed mechanism (data rows, retiring an item, doc/test fixes,
    a QA fix of one or two lines, refactors whose output is byte-identical and covered by tests): gates + orchestrator
    diff read.
  - QA reports: Blocker/Major in full; each minor one line.
- Briefs and diffs: exclude vendored code (`HaloAP_launcher/thirdparty/`) and golden JSON from what agents read.
- Experts: see `ROSTER.md`. Every expert follows `LESSONS-PROTOCOL.md`.

## Shared tools: reuse before you build
Registry: `tools/shared/REGISTRY.md`. Before an expert writes a script, check the registry. If a script is
general (works for >1 game or is game-agnostic), it goes in `tools/shared/` with a test in `tests/` and a
registry row; game-specific code goes in `tools/<game>/`. When a game expert builds something another game
could reuse, the orchestrator promotes it to `tools/shared/` and notes it in each game expert's SKILL.md.

## Gate (every plan step)
`powershell -File tools/run-gates.ps1` — one line per gate. Per change / commit: `-Fast` (skips mod-build, native-tests,
release-package). The full set: before every push, and after any change to the C++ launcher/DLL or the packaging
(user 2026-11-28). A step is done only when its gates pass (fast, or full if it touched C++/packaging), the
orchestrator has read the diff, and (T2) the stage report exists. New logic ships with a test (ponytail rule).

## Throughput rules (user 2026-12-09, after the Reach build took far too long)
- **Full gate once per step, at its end** (after the last C++ commit of that step, before package-release), not after every
  commit; `-Fast` after each commit. This still satisfies the "full gate after any C++ change" rule above.
- **Fold QA fixes into the next step's executor**: one brief = "fix QA findings of step N (commit), then build step N+1
  (commit)". Only a NO-GO, or the last step before a playtest/push, gets a separate fix pass.
- **Playtest before stacking guesses**: do not start a step whose design rests on R/H facts that a pending user playtest
  will settle (bit tables, hostility fields, unproven post channels). Prepare the sheet and stop there.
- **Hang guard in every brief**: a gate/test with no progress for 15 min -> stop and report (never wait for hours). The
  apworld tests take ~30 s; `tools/run-ap-tests.ps1` sets `SKIP_REQUIREMENTS_UPDATE` (its absence hung runs for hours).
- Keep briefs pointed: name the exact docs/sections to read instead of whole folders.

## Engineering skills to apply (read the SKILL.md, don't paraphrase)
- `upstream/ponytail/skills/ponytail/SKILL.md` — smallest complete change; `ponytail-review` for change review.
- `C:/Users/jwmew/Claude Root/skill-repos/agent-skills/skills/`: `source-driven-development` (RE claims need
  a source: a file offset, a disassembly, a log), `debugging-and-error-recovery`, `test-driven-development`,
  `incremental-implementation`, `doubt-driven-development` (for every "it works" about game memory),
  `documentation-and-adrs` (decisions -> `docs/decisions/`), `git-workflow-and-versioning`.

## Hard safety rules (repeat them in every executor brief)
1. Never write into the MCC install directory by hand. Only the mod's launcher stages/cleans its files.
2. Map files and game DLLs are read-only inputs. Tools open them `rb` only.
3. Never send an AP `Connect` as a real player's slot to test a server. Use a local test room with throwaway slots.
4. `upstream/` is read-only reference. All mod changes happen in `mcc-ap/`, committed in the one project repo.
5. Nothing is pushed, published, or PR'd upstream without the user's explicit OK.
6. EasyAntiCheat: the mod only runs with MCC launched anti-cheat-off. Never touch `easyanticheat/`.

## Where we are (2026-12-06; a fresh session should read this, not old transcripts)
| Game | apworld | Locking | Checks | DeathLink | Playtested |
|---|---|---|---|---|---|
| CE | yes | yes (+ hidden locked rows) | missions/chapters/kills/skulls, effects | yes | yes (DeathLink full PASS) |
| H2 | experimental (apworld has missions/chapters/skulls) | **no** (observe-only DLL; 8.H2.7c) | **none sent** | built DL5b | observe yes; DL no |
| H3 | experimental | yes (change_immediate NULL, D9 menu after win) | missions | built DL5c | B3 PASS 12-03; DL no |
| ODST | experimental (apworld has missions, beacons) | built 8.ODST.B 12-09 (unplaytested, QA pending; hub always open) | missions (8) + beacons (option); no chapters / audio logs | built DL5c | observe PASS 12-04; locking no |
| Reach | experimental (8.REACH.A, ids 602000+) | built 8.REACH.B 12-08 (unplaytested, QA pending) | missions + chapters | built DL5d | observe PASS 12-06 after won-hook fix |
| H4 | none | - | - | - | stub expert only |
Next, in order (user picks): all-games DeathLink playtest (`playtest/PLAYTEST-next-session.md`, seed `playtest/seed-deathlink-all`)
-> 8.REACH.A/B -> 8.UI shared hide-locked-missions -> push the local commits (user's OK). Open questions: `docs/QUESTIONS.md`
(#31 Reach co-op completion, #32 DL5 defaults, #41 ODST B defaults). Build/release/room how-to: `mcc-ap-expert`.
