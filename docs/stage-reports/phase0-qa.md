# Phase 0 QA review (Opus, read-only)

Date: 2026-11-21. Method: doubt-driven: every claim was re-derived independently, nothing was taken from the docs.
Tools were run with `python -I`. The MCC install was opened read-only. Scratch scripts are outside the repo.

**Counts: 0 blocker, 6 major, 14 minor.**

Note: `build_catalog.py`, `test_build_catalog.py`, `enum_actors.py`, `tagdef.py`, `check_mod_patterns.py`,
`actors.json` and `kill_catalog.json` were rewritten at 00:20:42 while this review was running (the ID scheme moved
to `1_000_000_000 + ...`). The findings below are against the files as they stood after that write. My first
`run-gates.ps1` run hit that write mid-way and reported `FAIL unit-tests FAILED (errors=1)`. Three reruns afterwards
were all PASS. Do not run gates while another agent is writing to the repo.

## Verified correct (no action needed)
- **Map parsing.** I wrote my own parser with hard-coded CE offsets and no use of tagdef: header +0x10 tag data,
  base = tag_array_ptr-0x28 (0x50000000), scenario actor palette @0x420, encounters @0x42C, encounter 176 B,
  squad 232 B, starting location 28 B, actv `unit` dep @0x14 with tag id at +12, unit default team @0x180.
  Its output matches `data/h1/actors.json` field-for-field on **all 10 maps**: palette, actor_teams, encounter
  names/teams, squad name/actor/normal/insane/starting_locations/loc_actor_overrides.
- **Palette element.** 16 B (one TagDependency). Tag id at +12 (fourcc, path ptr, path size, id) is correct.
- **Starting location +24.** tagdef computes `actor type` at 24: position 12, facing 4, cluster 2, seq 1,
  flags bitfield8 1, return/initial state 2+2. The total of 28 matches the declared size.
- **Enum width logic** (`tagdef.py:29-32`). No enum in defs declares `width`, so every enum is 2 B. All 140
  bitfields declare 8/16/32. `Defs().check()` returns `[]` for all 361 structs. Line 30 is redundant but correct.
- **Invader defs.** `tools/h1/defs/*.json` (84 files) are semantically identical to `upstream/invader` @20a2301.
  The only differences are line endings.
- **Biped team.** Resolved as `Unit.default team` at offset 384 (Object 380 + unit flags 4) via `actv.unit`.
  An independent read gives the same result. Only 1 of 506 encounters overrides `team index` (4 = flood), and its
  actors agree with it.
- **Catalog.** `build(actors, {}) == build(actors, catalog) == catalog` (idempotent). It has 2,049 unique IDs in
  1,010,010,001..1,010,109,011, all below 2^31. Mission numbering matches upstream `mission_map.h` and apworld
  `data/constants.py`.
- **Other games' SKILL "Verified" header claims** (`daeh`, u32 at +4 = 13 for H2/H3/ODST/Reach/H4): confirmed on
  sample maps.
- **archipelago-expert claims** (slot_data `final_mission`/`skullsanity`, `required_client_version (1,2,0)`,
  `minimum_ap_version 0.6.7`, `world_version 1.2.1`, apworld imported at `mcc-ap/apworld/halo_mcc`, fork commit
  d21e223 on top of 3a5a530): confirmed.
- **run-gates.** A python gate that exits non-zero shows FAIL and makes the script exit non-zero. I tested this
  with a harness (exit 2 with two failing gates).

## Major

### M1. Hostile squads that get their actor only from starting-location overrides are dropped
`tools/h1/build_catalog.py:21-23, 32-34`. Hostility and species come only from `s['actor']`, the squad-level
`actor type`. In 910 squads that field is -1 (None), and 47 of those get their actors purely through the
per-location `actor type` override.
- **Evidence:** 43 such squads have count > 0 and hostile override actors. That is 121 Normal enemies, with no
  squad check and no milestone credit.
- **4 whole hostile encounters have no check:** c20 `enc4_5`, d20 `enc6_4_cov`, d40 `enc2_5_flood`,
  d40 `enc2_7_flood`.
- **Species:** `floodcombat_human` is missing as a species check in c10, c20, d20 and d40.
- **True hostile totals:** 394 encounters, 1,626 squads, 5,115 Normal enemies. The docs say 390 / 1,583 / 4,994.
- **Effect:** milestones under-count, which is the safe direction. Squads/encounters mode is incomplete, and any
  Phase 3/5 runtime tally that mirrors this rule will be wrong.
- **Fix:** derive the effective actor set per squad. Use the overrides where present, otherwise the squad actor;
  when overrides cover only some locations, use both. Use that set for hostility and species. Add a regression
  test with a squad whose `actor=None` and whose overrides are hostile.

### M2. The hook-pattern gate counts hits across all 7 modules, but each hook scans exactly one
`tools/shared/check_mod_patterns.py:22-25`. `status = 'OK' if sum(hit.values()) == 1`. Hooks call
`FindPatternInModule(halo1, ...)` or `(exe, ...)`.
- **False PASS case:** a halo1 pattern that vanishes from halo1.dll after an update but appears once in, say,
  halo2.dll reports `OK`, and the gate exits 0.
- **Same blind spot in reverse:** `mission_complete` reports AMBIGUOUS only because it also hits halo3/odst/h4.
  The count that matters (halo1: 2) is mixed in with those.
- **Fix:** infer each file's target module from the `FindPatternInModule(<var>` / `GetModuleHandleA("x.dll")`
  calls in the same file (or keep an explicit map). Require ==1 in that module, and FAIL on 0 in that module
  even when other modules hit.

### M3. The pattern gate cannot see some of the game-dependent code
The regex only finds space-separated hex string literals. Two kinds of dependency are invisible to it:
- **Byte-array signature.** `mcc-ap/HaloAP_DLL/hooks/skull_hook.cpp:163-187` uses a 50-byte
  `{0xBA, 0xE8, ...}` plus `"xxxxx..."` mask signature against the exe. It is never checked.
- **Hard-coded RVAs.** None are checked: `dllmain.cpp:105` `GUOBJECTARRAY_OFFSET = 0x3E389B0`,
  `dllmain.cpp:108` `FNAME_TOSTRING_OFFSET`, and `hooks/mission_complete.cpp:18`
  `kCurrentMissionNameOffset = 0x1BE9C80` (halo1).
- **Mitigation today:** `build-fingerprint` catches a binary change only until someone re-baselines with
  `--write`. After that, nothing re-validates these.
- **Fix:** add an extractor for the `{0x..}` + mask form. Keep a manifest of hard-coded offsets per module, tied to
  the fingerprint, which must be hand-re-verified before `--write` is allowed. The mcc-ap-expert rule 1 already
  forbids new ones.

### M4. Nothing enforces "append-only"
ADR-001 §4 says build_catalog "loads the **committed** `data/h1/kill_catalog.json`". But the halo-ap repo has
**no commits** (`git log`: "branch 'main' does not have any commits yet"), and `data/` is untracked.
- No gate compares the catalog to a prior version. Deleting the file and rerunning silently produces fresh IDs.
  That is exactly what happened today when the ID scheme changed. It was fine pre-release, but nothing would stop
  it post-release.
- **Fix:** commit `data/h1/kill_catalog.json`. Add a gate that asserts two things:
  - `build(actors, catalog) == catalog`.
  - Every key in the HEAD version of the catalog keeps its ID: no key removed, only `retired` added.

### M5. Encounter IDs come from the encounter index, so any encounter insert or reorder crashes the build
`build_catalog.py:57-58`. `new_id = base + lo + entry['encounter']`.
- **What happens:** after a shift, the new key wants the ID still held by the retired old key, and the build
  raises.
- **Reproduced:** inserting one encounter at a10 index 0 raises
  `ValueError: ID block encounter full or collision for a10/enc/9/crossfire_anti`.
- **Assessment:** no ID is reused, which is safe. But it contradicts ADR §4 ("A new key gets the next free ID"),
  and catalog regeneration stops working after any MCC scenario change.
- **Fix:** allocate encounter IDs sequentially in 0..999 like squads, and keep `encounter` as data. Or document
  the crash as an intentional tripwire and add a test for it.

### M6. The identity golden test covers 1 of 10 missions and encounter names only
`tests/test_h1_enum.py:23-26` compares a10 encounter names with `actors.json`. ADR §1 says "the golden test fails
if they change" as if it covered every mission.
- **Not covered:** squad names, squad order, and the other 9 maps. A reshuffle in c20 would pass every gate.
- **Fix:** compare `dump()` of all 10 maps against `actors.json` (encounter + squad names and indices). Skip it
  when MCC is absent, as today.

## Minor
1. **Stale exit code can produce a false PASS.** `tools/run-gates.ps1:6-7` reads `$LASTEXITCODE` after
   `& $cmd`. If a command isn't found or the scriptblock throws, the previous gate's exit code is reused. My harness
   showed `PASS nocmd-after-ok ... CommandNotFoundException`. Fix: set `$global:LASTEXITCODE = 1` before each gate,
   and wrap the call in try/catch, treating a catch as FAIL.
2. **False claim about load_level_solo.** `.claude/skills/mcc-ap-expert/SKILL.md:68` says `load_level_solo` has
   "3 matches". The real count is **81** in halo1.dll. The checker's `limit=3` (`check_mod_patterns.py:22`) caps
   every count, so the reported "3" is an artifact. Fix: use limit ~100 for reporting and correct the skill text.
   PLAN 2.3 should know it's 81, not 3.
3. **Wrong team list.** `halo1-expert/SKILL.md:19` "Teams seen: ... human, player". `player` never occurs, and
   `unused6` does (`characters\marine_suicidal`, c10). The tools treat `unused6` as non-hostile, which is probably
   right but is undocumented.
4. **Three different totals across docs.** `halo1-expert/SKILL.md:23` and ADR Context say 390 / 1,583 / 4,994.
   The catalog has 384 / 1,572 (monitor excluded). The real figure with overrides is 394 / 1,626 / 5,115 (see M1).
   Pick one definition and state it.
5. **Stale comment.** `build_catalog.py:58` says "max 76 seen". c20 has 81 encounters, so the max index is 80
   (catalog max is also 80).
6. **Fingerprint misses removed modules.** `tools/shared/build_fingerprint.py:24` only iterates keys in the current
   fingerprint, so a module that disappears from the install (present in the baseline, now missing) is not reported
   as CHANGED. Fix: iterate `set(fp) | set(old)`.
7. **Squads that never spawn on Normal still become checks.** `build_catalog.py:22`: `max(normal, insane) > 0`
   admits 27 hostile squads with `normal == 0`. These spawn nothing on Easy/Normal, so "wiped" is undefined there.
   Flag them in the catalog for the reachability phase.
8. **Invalid escape in a test.** `tests/test_build_catalog.py:49`: `'characters\monitor\monitor'` is a non-raw
   string with the invalid escape `\m`. It's a SyntaxWarning on 3.12+ and will be an error in a future Python.
   Use a raw string or `\\`.
9. **A test is weaker than its name.** `test_append_only_never_renumbers` (`test_build_catalog.py:23-30`): the
   insert shifts `e0.g` from index 0 to 1, so its key changes, it is retired and it gets a new ID. The assertion
   skips retired keys, so it only checks keys that didn't move. Add explicit assertions: the retired ID stays
   reserved, and the moved squad's new ID is different from its old one.
10. **No check on IDs carried over from the old catalog.** `build()` doesn't validate that IDs from `old` are in
    the current scheme's blocks. An old 101xxx catalog would be carried forward forever. Add an assertion.
11. **Disk scan differs from runtime scan.** `sigscan.py` scans raw section bytes on disk. The runtime
    `FindPatternInModule` (`pattern_scan.cpp`) scans all of `SizeOfImage` in memory, including headers and
    initialised .data, and takes the first match. Unique on disk doesn't prove the first match in memory. Also, an
    all-wildcard signature raises `StopIteration` at `sigscan.py:22`.
12. **Pattern extraction gaps.** `check_mod_patterns.py:8,20`:
    - Patterns with fewer than 6 tokens are silently skipped.
    - A comment between split literal lines (`"aa bb " // x` newline `"cc"`) defeats the join, so a shorter prefix
      would be checked instead. Neither occurs in the current sources.
13. **Unclosed files and platform encoding in tagdef.** `tagdef.py:16` `json.load(open(p))` never closes its files,
    which floods gate stderr with ResourceWarnings. It also decodes with the platform default (cp1252), which is
    the same encoding trap as LESSONS-PROTOCOL.md:22. Use `json.loads(p.read_text(encoding='utf-8'))`.
14. **PLAN contradicts itself.** `docs/PLAN.md:17` still marks Phase 1 "⛔ needs user approval". Line 72 says it is
    approved, and 1.3 (release assets, apworld import) is already on disk.
