# Ponytail audit: whole halo-ap project (2026-11-26)

Read-only audit following `upstream/ponytail/skills/ponytail-audit/SKILL.md`. Scope: the fork diff
`git -C mcc-ap diff upstream/master..HEAD` (branch `feature/killsanity`, 32 commits) and the root repo (tools, tests,
data generators, gates, docs process). No code was changed.

**What this repo does:** A fork of the MCC Archipelago mod that turns enemy kills (and skulls, effect items) into
Archipelago checks, plus the reverse-engineering tools, generated data and tests behind it. The mod is a DLL injected into
MCC, a launcher that talks to the AP server, and an apworld (Python) that builds seeds. Load assumed: one player per MCC
process, a handful of friends in a multiworld; the real cost driver is the agent process, not runtime load.

## Where the "40,000 lines" actually are

| Part | Lines | Hand-written product code? |
|---|---:|---|
| `HaloAP_launcher/thirdparty/zlib` (vendored zlib 1.3.2) | 21,135 | No. Third-party, needed (see finding 8). |
| `apworld/halo_mcc/test/ce_golden.json` | 7,454 | No. Test data; 4,100 lines are 96 snapshots, 3,351 the old data package. |
| Generated tables (apworld `data/*`, launcher `Data/*.h`) | ~1,130 | No. Checked by 7 `--check` gates. |
| C++ (DLL hooks, launcher) | ~5,990 | Yes. ~475 of it is an h2/h3 copy (finding 2). |
| apworld Python | ~890 | Yes. |
| Tests (C++ 2,070 + apworld 1,560) | ~3,630 | Yes. |
| Root `tools/` (py, ps1, java) | 5,754 | Yes. ~990 is parked weapon-merge tooling (finding 6). |
| Root `tests/` | 3,006 | Yes. |
| `tools/h1/defs/*.json` (Invader tag definitions) | 31,860 | No. A copy of upstream Invader (finding 9). |
| `data/` | ~500,000 | No. Generated research output (4 `actors.json` = 430k lines, 10 MB, 4.3 MB `.git` total). |

So the real product code is about **6,900 lines** (C++ + apworld), with ~3,600 lines of tests on it, plus ~8,800 lines
of tools and tool tests in the root repo. That is not bloated for an injected multi-game mod with its own RE toolchain.
The number looks big because two vendored trees and one golden file are counted as if they were code. The real savings
are in duplication that is about to be copied three more times (ODST, Reach, H4) and in the agent process.

## Findings

### Must fix

1. **CE skull forcing writes the MCC-wide skull mask while ODST, Reach or Halo 4 runs** (`mcc-ap/HaloAP_DLL/dllmain.cpp:520`, `hooks/skull_hook.cpp:459-492`)
   - **What this is:** Each worker loop, `ApplyForcedSkulls()` writes the CE seed's forced skull bits into a skull bitmask that lives in the MCC exe (`ResolveSkullBitmask` scans `GetModuleHandleA(nullptr)`), so it is shared by every game.
   - **Problem:** The guard is a deny-list: `currentHalo1 || (!halo2.dll && !H3Loaded())`. It was extended once for H2 (QA 8.H2.7b M1) and once for H3, but ODST, Reach and H4 are not on it. Case: CE seed with skullsanity forcing a skull, the player opens Reach in the same MCC session: the mask is rewritten while Reach loads, and the "in mission" guard is CE-only, so it never stops it.
   - **Fix:** Turn the deny-list into an allow-list in one line: `if (currentHalo1 || !AnyOtherGameLoaded()) ApplyForcedSkulls();` where the helper checks the five other game DLL names (`halo2`, `halo3`, `halo3odst`, `haloreach`, `halo4`). Add the case to the next DLL review.
   - **If we skip it:** A friend who opens another MCC game during a CE session gets skulls changed in that game, and every new game observer has to remember this line (two already needed a QA catch to add it).

### Should fix

2. **Halo 2 and Halo 3 observers are ~475 identical lines; ODST, Reach and H4 would copy them again** (`mcc-ap/HaloAP_DLL/hooks/h2_observe.cpp` 934 lines, `h3_observe.cpp` 869 lines)
   - **What this is:** Each observer finds a game DLL, scans signatures, pins the module, installs MinHook detours, watches prologues, re-attaches after a reload and sends pipe messages.
   - **Problem:** The module lifecycle is copy-paste. Measured: `ReadIdentity`, `CheckPrologues`, `AppendName`, `Attach` 100 % equal; `CallSitesInModule` 96 %, `CreateAndEnable` 92 %, `Send` 90 %, `Pass` (112 lines) and `CheckIntegrity` differ only in the DLL name, log prefix and the list of derived anchors. QA fixes already drifted: the stale-MinHook explanation in `CreateAndEnable` and the retry comment in `CheckIntegrity` exist only in the H2 copy. The H2 QA finding m2/m3 class (reattach, scan retry) and the H3 QA m5 (stale MinHook entries) are the same bug class reviewed twice.
   - **Fix:** One `hooks/module_observer.h/.cpp` holding identity, pin, scan pass, `CreateAndEnable`, prologue check, reattach and `ForgetModule`, parameterised by DLL name, pattern table, detour table and two callbacks (`ComputeDerived`, `Commit`). Each game file keeps only its signatures, offsets and detours. Do it before the ODST observer; one T2 QA on the refactor (it is injected code), with the existing `test_h2_observe.cpp` / `test_h3_observe.cpp` and both symbol checks unchanged as the safety net.
   - **If we skip it:** About -400 lines now and about -450 per future game avoided (~1,750 lines by H4); every lifecycle fix has to be made and reviewed up to five times.

3. **Three different ways to check hook symbols offline** (`tools/h1/ce_symbols.py` 97 + test, `tools/h2/h2_symbols.py` 304 + `tests/test_h2_symbols.py` 124, `tests/test_h3_observe.py` 160)
   - **What this is:** Each parses the C++ source (patterns, RIP loads, call-site offsets, hook table order) and checks it against the installed DLL.
   - **Problem:** H2 does it in a gate script with a hard-coded `TABLE` and a baseline JSON; H3 does it as a unit test with its own `PATTERNS`/`ENUM`/`NAMES`/`DETOURS` lists; CE has a third script. Same rules, three implementations, and the next three games will each add another.
   - **Fix:** After finding 2, the source tables (`enum Pat`, `kPatName`, `kPatText`, `kDetours`, `RipLoad`, `k*Offset`) have one shape, so one `tools/shared/check_observer.py <source.cpp> <game.dll>` can read them straight from the source. Keep the per-game baselines as data.
   - **If we skip it:** About -300 lines now and ~250 per game avoided; one more place where a gate "looks like it covers" something it does not (QA 8.H2.7b m7).

4. **The H2/H3 observe hooks are on for every friend, even on CE-only seeds** (`hooks/h2_observe.cpp` `H2Tick`, `hooks/h3_observe.cpp:818` `H3Tick`, called unconditionally from `dllmain.cpp:527-528`)
   - **What this is:** Whenever `halo2.dll` or `halo3.dll` loads, about 25 detours are installed to log telemetry.
   - **Problem:** The friends release ships them on (QA 8.H3.2 "GO for packaging into the friends release"). A friend who only plays a CE seed gains nothing from them but carries their risk: QA 8.H2.7b measured a 385-697 ms pin window around reloads and logged reattach/stale-entry edge cases. Today there is no switch to turn them off.
   - **Fix:** Install observers only when telemetry is wanted: the launcher already has a telemetry mode, so pass one `OBSERVE:1` pipe flag (or reuse `HALOAP_TELEMETRY`) and return early from `H2Tick`/`H3Tick` without it. Turn them on per game when that game gets real checks.
   - **If we skip it:** A future MCC patch that breaks an observer assumption crashes or slows Halo 2/3 for friends who never asked for telemetry.

5. **`ce_golden.json` is 7,454 lines because it is pretty-printed** (`mcc-ap/apworld/halo_mcc/test/ce_golden.json`, writer `ce_snapshot.py:120`)
   - **What this is:** The proof that a CE-only seed is unchanged: 96 snapshots (16 option sets x 6 seeds) plus the old data package.
   - **Problem:** `json.dumps(indent=1)` puts each mission name and hash on its own line, so a 16-case re-capture shows as a 1,000-line diff that reviewers and QA agents page through.
   - **Fix:** Write each case on one line (`{"default/1": {...}}` per line, same keys, same values) and keep the data package one entry per line. Add `ce_golden.json -diff linguist-generated` to `mcc-ap/.gitattributes`. The test reads it with `json.loads` and does not change.
   - **If we skip it:** About -4,000 lines in the diff now, and every golden re-capture keeps costing review tokens.

6. **Parked weapon-merge tooling still runs in every gate** (`tools/h1/tag_closure.py` 405, `tools/h1/merge_model.py` 171, `tools/h1/check_merge.py` 195, `tests/test_h1_tag_merge.py` 215, `data/h1/spike_sniper_a10_deps.json` 2,711)
   - **What this is:** The offline spike for merging a sniper rifle into a10 (PLAN "Deferred": stages A and B deferred until kill checks work in every game).
   - **Problem:** Nothing outside the spike uses it (grep: only each other, the test, REGISTRY.md and the spike docs), but its test runs in `unit-tests` on every gate, and every reader of the registry sees it.
   - **Fix:** Tag the commit (`git tag spike-sniper-a10 d82dc7a`), delete the four files and the JSON, leave one REGISTRY.md line pointing at the tag.
   - **If we skip it:** About -990 lines of code and tests and -2,711 lines of data stay, for a feature that is months away.

7. **Gates that run the same check twice, and one slow gate** (`tools/run-gates.ps1`)
   - **What this is:** 21 gates; measured: `unit-tests` 71-89 s, `hook-patterns` 44 s, `apworld-tests` 19 s, `h2-symbols` 4 s, plus `mod-build` and `native-tests` (MSVC, not timed: they write build output).
   - **Problem:** `ce-symbols` and `h2-symbols` run as gates and again inside `unit-tests` (`test_ce_symbols.test_real_source_resolves_cleanly` 5.2 s, `test_h2_symbols` against the real DLL). Seven gates are the same "regenerate with `--check`" pattern on one line each. `hook-patterns` rescans all 7 binaries in Python each run although `build-fingerprint` already proves they did not change.
   - **Fix:** Drop the real-DLL run from the two gates or from the tests (keep one). Fold the 7 `--check` lines into one `generated` gate that loops a small table. Cache `hook-patterns` results by (binary sha from `data/build_fingerprint.json`, signature).
   - **If we skip it:** About 1 minute per gate run and 7 gate lines; no safety lost either way.

8. **Vendored zlib is needed; stop counting it** (`mcc-ap/HaloAP_launcher/thirdparty/zlib`, 21,135 lines, commit 2fb322f)
   - **What this is:** zlib 1.3.2 sources, hash-recorded in `VENDORED.txt`. Upstream's `HaloAP_launcher.vcxproj` already compiles them but upstream never committed them.
   - **Problem:** It cannot be dropped: websocketpp's permessage-deflate needs it, and `thirdparty/apclientpp/apclient.hpp:80-85` warns "Archipelago will require compression in the future" when `WSWRAP_NO_COMPRESSION` is set. vcpkg/NuGet would add a package manager to a build that has none. The only cost is that it fills every diff and line count.
   - **Fix:** Add `HaloAP_launcher/thirdparty/** linguist-vendored -diff` to `mcc-ap/.gitattributes` and review with `git diff upstream/master..HEAD -- . ':!*/thirdparty/*' ':!*ce_golden.json'`. For an upstream PR, send it as its own commit ("add missing zlib sources"). A git submodule of madler/zlib at v1.3.2 in the same path also works with no vcxproj change, but upstream vendors asio/websocketpp directly, so vendoring matches their style.
   - **If we skip it:** Nothing breaks; QA briefs and "how big is this" questions keep counting 21k lines that are not ours.

### Nice to have

9. **Invader tag definitions copied without their license** (`tools/h1/defs/`, 84 files, 31,860 lines)
   - **What this is:** The Invader HEK definition JSONs `tagdef.py` reads; content-identical (line endings differ) to `upstream/invader/src/tag/hek/definition/` at Invader commit 20a2301.
   - **Problem:** No source or license note travels with the copy (Invader is GPL-3.0); `upstream/` is gitignored, so the copy is needed for a clean clone, but it reads as 32k lines of our tooling.
   - **Fix:** Add `tools/h1/defs/SOURCE.txt` (Invader URL, commit 20a2301, license) and mark the folder `linguist-vendored`. Do this before the root repo is ever shared.
   - **If we skip it:** Fine while the repo is private; a license problem the day it is published.

10. **Per-game Python RE tools are starting to copy each other** (`tools/h2/enum_actors.py` vs `tools/h3/enum_actors.py`: 129 shared lines; `tools/h2/build_missions.py` vs `tools/h3/build_missions.py`: 146 shared lines)
    - **What this is:** Cache-file walkers that list AI and missions per game.
    - **Problem:** The generic parts (tag walk, datum arrays, mission JSON writing) are re-typed per game; ODST already imports H3 code by file path (`tools/odst/enum_actors.py:19`).
    - **Fix:** When Reach starts, move the shared parts to `tools/shared/` (the orchestrator rule already says so); do not refactor H2/H3 just for this.
    - **If we skip it:** About -250 lines now, ~200 per game avoided.

Left out: about 96 open minor items already listed in the QA reports (most are recorded and accepted there).

## Process: where the money goes and what to cut

### What the QA passes actually caught

23 Opus QA reports in `docs/stage-reports/*-qa.md` (263 KB). Totals: **5 blockers, ~46 majors, ~96+ minors.**

| Step type | QA reports | Blockers | Majors | Worst catch (what it would have cost) |
|---|---|---:|---:|---|
| Static RE claims (phase3, h2-4, h2-7a, h2-9, effects-b-research, h3-1) | 6 | 2 | 20 | phase3 B1 squad/platoon swapped: the append-only ID scheme would have been built on the wrong field, i.e. a renumbering after release. h2-7a M1-M5: wrong field meanings, each a wasted playtest session. |
| First injected code / game writes (phase4, effects-a, effects-b, shields-down, 5.5, 5.7, h2-7b, h3-2) | 8 | 1 | 11 | shields-down B1: the trap became a silent no-op and was consumed. 5.5 M1: every difficulty label wrong when it changes. h2-7b M1: CE skull writes in Halo 2 (same class as finding 1). |
| Launcher / apworld / release (phase0, phase2, 5.4, 5.6, 6.G, 6.R, tracker, h2-6, h2-9b) | 9 | 2 | 15 | phase2 B1: one seed's checks replayed into the next seed on the same server (corrupts a friend's multiworld). h2-6 M1: GOAL sent for the wrong game. 6.R B1: friends could not connect. |

Trend: the last six QA passes on follow-on steps (5.7, 6.G, tracker, h2-9b, h3-1, h3-2) found **0 blockers and 0 majors**,
only minors. The expensive catches all came from (a) RE claims before code is built on them, (b) the first code of a new
kind that runs inside the game or changes IDs/protocol, and (c) the first version of cross-seed state in the launcher.
QA is clearly worth it for those. For follow-on steps that repeat an already-reviewed pattern, it has stopped paying.

### Lighter process that keeps the safety (ranked by payoff)

1. **Tier QA by step type, not by "risky".** Keep Opus QA for: RE research before it is built on, the first injected
   code of a new kind (new hook class, any game memory write), ID/protocol/slot_data changes, and the release package.
   Use the orchestrator's own diff read with the `ponytail-review` skill for: observe-only builds that follow an approved
   research QA, apworld options covered by the golden and agreement tests, generators, docs, packaging repeats.
   On this history that drops ~6-8 of 23 Opus passes (the zero-major ones), roughly 1-2 M tokens, and loses no blocker
   or major. The one major it would have risked (h2-7b M1) is exactly what finding 1 turns into code.
2. **Cap QA output.** Blockers and majors in full; minors one line each, max 10. Reports today average 11 KB (phase3
   QA 232 lines). Halving them saves ~130 KB that later briefs and sessions re-read.
3. **Stage reports only for T2 steps.** For T1, the commit message plus one PLAN line is the report. That is ~half of
   the 55 stage reports (384 KB), each also costing an executor write and an orchestrator read.
4. **Trim `docs/PLAN.md` (18.7 KB) to status + open items.** It is read at every session start and in every brief;
   done phases with QA history inline cost ~4-5k tokens per read. Move finished-phase detail behind a link to the
   stage reports; keep one line per done step. Target ~5 KB: ~3.5k tokens saved per read, ~10 reads per step.
5. **Two gate levels.** "Fast" while iterating: `unit-tests` plus the gates for the area touched (~2 min). "Full" 21
   gates once before commit/package (~5-6 min). The gates are scripted and cheap in tokens; keep all of them, just not
   on every edit. Finding 7 trims ~1 min off the full run.
6. **Point executors and QA at a filtered diff.** `git diff upstream/master..HEAD -- . ':!*/thirdparty/*' ':!*ce_golden.json'`
   and the per-game facts JSON (`data/halo3/h3_base_hooks.json` style) instead of whole research docs (379 KB). The
   research docs stay as evidence; briefs cite sections.
7. **Do findings 2 and 3 before ODST.** After that, a new game's observer is signatures + detours + one table for the
   shared checker, which is small enough that a T1 review plus one T2 QA on the first game-memory read is enough.

## Verdict

Healthy for its size; the product code is ~6,900 lines, not 40,000. Fix 1 now (one line), then do 2 and 3 before the
next game observer: that is where the code would otherwise grow by ~1,750 lines. Cut Opus QA on follow-on steps; keep it
on RE claims, first-of-kind injected code and ID/protocol changes, where it caught all 5 blockers.

Lean: -5,940 lines of code/tests/test data possible now (2: -400, 3: -300, 5: -4,000, 6: -990, 10: -250), about
-1,750 more avoided by H4, plus -2,711 lines of parked data; 21,135 (zlib) + 31,860 (Invader defs) leave the counts with
`.gitattributes` only. -0 dependencies (zlib is required).

Not checked: `mod-build` and `native-tests` were not run (they write build output); the 4 `actors.json` generators were
not re-run; `ap_bridge.cpp`, `effect_native.cpp`, `mission_select_block.cpp` and the research docs were read only where a
finding pointed; token costs of past agent runs are estimates (no usage logs were read). Gates timed here: `unit-tests`
(230 tests OK), `hook-patterns` (0 failing), `h2-symbols` (0 errors), apworld tests (19 s).
