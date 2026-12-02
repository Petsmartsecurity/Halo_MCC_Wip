# QA 8.REACH.0 - Halo Reach scoping (T2, Opus)

Scope: `docs/research/reach-scoping.md`, `docs/QUESTIONS.md` #22/#23 (uncommitted). Read-only: maps/DLL opened `rb`, scratch
copy of maplib in the session scratch folder (maplib untouched), `ghidra_query.ps1 -Name reach` (Decompile/XrefsTo), `sigscan.py`.

## Independently reproduced (all match the doc)
- Map format: maplib copy with `HEADER_LEN=0xA000` and `+0x50000000` on the tag-index and both block expansions: section 0 lands at
  0xA000 on all 12 maps, `scnr()` = `levels\solo\<code>\<code>`; per-map groups/squads/zones/palette/spawn points/designer cells
  reproduce the section-2 table exactly (m10 40/120/12/26/142/136 ... m70_bonus 13/77/2/24/165/77); "Initially Placed" = 0 everywhere.
- Palette -> team (char +0x14 Unit -> bipd +0x16C, parent chain +0x4): every Covenant enemy character = 3, humans/Spartans = 2,
  `null_*` + `reach_moa` = 0, `mule` = 5. (See M1 for what this does not cover.)
- Chapters: `f_hud_chapter` script-call groups (node type 10, not 8) give 30 string ids / 29 titles on 10 maps, the doc's list exactly.
- Kill chain: XrefsTo `actor_died` 0x6aa488 = callers 0x489f6d (`unit_die`) and 0x6aa45c only; `actor_delete` 0x6a8828 called with 1 only
  from 0x6aa99b, all 8 other call sites decompile to `(x,0)`; `unit_die` callers 0x47d855/0x4886f3; `game_won_impl` 0x59330 has the
  5 callers listed. Actor stride 0xd00 at TLS+0x08, squad stride 0xec at TLS+0x40, `G=TLS+0x48` `+0x1eab8/+0x1eac0`, chapter store
  `[TLS+0x5b0]+0x16c`. Signatures for 0x6aa488, 0x6a8828, 0x489aac, 0x59330, 0xcdb5b are unique (sigscan).
- Script table: parser 0x198f2c, evaluates as listed (game_won, ai_kill, ai_erase, unit_kill, chapter title, cinematic title).
- Gate/reuse: `IsNonCeGameLabel` has "REACH"; `MissionAccess::Decode` digits 2..6, `SetFinal/SetCompleted/SetOff` 1..6; constants.py:4
  reserves 6 = Reach; `ModuleObserver` already forgets stale MinHook entries on same-base reloads (module_observer.h:12-14).

## Blocker
None.

## Major
**M1 - "every enemy resolves to Covenant 3" misses the Covenant vehicle squads; the proposed hostility rule would class them "other".**
137 campaign squads with squad team = default (0) carry `null_cov_flying` / `null_cov_default` characters (Banshees, Phantoms, forks,
shades: e.g. m10 `outpost_banshees` = only `null_cov_flying`; m20 `sq_return_phantom_1` = `null_cov_default`+`null_cov_flying`), plus
69 with explicit team 3. Rule section 4 ("squad team if not default, else its characters' unit team"; team 0 = other) makes the 137
non-hostile, and is undefined for mixed squads (`grunt`+`null_cov_flying`, 15+ seen). This feeds 8.REACH.2 `actors.json`, the scan
basis (70% rule) and K's hostile classification. Fix before 8.REACH.2 (not needed for 8.REACH.1): amend section 4 and the rule:
`null_cov_*` = Covenant (3), `null_human_*` = Human (2) by name/parent, or decide per cell; mixed squad = hostile if any cell character
is hostile; mark the runtime team of vehicle actors as R for the observe sheet; recount the "est. hostile actors" column.

## Minor
- m1 Script-table "entry (rdata RVA)" values are the name-pointer field, entry start = RVA-8 (the per-function pointer array 0xa28d40 points at RVA-8, e.g. index 1090 = game_won); say so before R1/FX reuse the table.
- m2 B2 gate: `IsGameTitle` (mission_select_block.cpp:437) is a case-sensitive `strstr("HALO")`, so "Halo Reach" never reaches `IsNonCeGameLabel` (the `"Halo Reach"` test at test_gen3_lock.cpp:348 does not cover the real path) and the flag keeps the previous game's value; the observe sheet must capture `[hook] Navigating to game: ... (CE mission filter off)`, and the fallback fix is IsGameTitle + kTokens, not kTokens alone. 12 listed entries (24 allocs) would re-run unfiltered anyway; 10 or 11 (20/22 allocs: 22 is safe too) need the gate.
- m3 Section 3 says the maplib parameters are "8.REACH.2"; the plan puts them in 8.REACH.1(a): one place.
- m4 8.REACH.1 done criteria should list every golden fed by maplib/enum/missions output: add `test_gen_h3_map.py`, `test_gen_apworld_kills.py`.
- m5 Totals: campaign squads are 1,672 (not 1,771 in "0 of 1,771"); "1,630 of 1,779" and "3,170 of 3,195 cells" do not tie to the table (designer cells 1,970): state the population or drop.
- m6 Order: 8.REACH.A freezes chapter/Complete locations before 8.REACH.O confirms the menu count, Lone Wolf availability and that `f_hud_chapter` fires per chapter (incl. `ct_corvette_alt`); keep A unreleased/experimental until O's session, or run O first (H3/ODST order).
- m7 Reload: the plan says "MCC reload handling unchanged"; make it explicit that every haloreach.dll hook (B lock, K, FX, not only O) installs through `ModuleObserver`/the stale-entry helper (mcc-ap-expert LESSONS 2026-12-02), add a CE->Reach->CE->Reach menu round trip to the observe sheet, and note `kMaxHooks = 16` (observe + lock + kill may approach it).
- m8 Chapter protocol: Reach chapters are keyed by (map, string name) and the stringid value differs per map, so the pipe line/`reach_map.h` needs per-map value rows (not `CHAPTER:<idx>`); record it as an ADR-007 Reach addendum before 8.REACH.A/B (protocol change = T2).
- m9 `ai_kill` per actor (0x6aa3a8) with arg4 != 0 sets the unit kill flag and does not call `actor_died`; that script kill later surfaces through `unit_die` 0x489f6d, indistinguishable by return address: add to the R list (H3 had the same case).
- m10 QUESTIONS #23: skulls-out default should cite #13 (user: "never drop anything Archipelago players expect"; H2 skulls shipped in the first release) so the user decides knowingly; #22 should say whether Lone Wolf (always open, "no checks") still gets kill checks in K.

## Verdict
**GO-with-fixes for 8.REACH.1** (a byte-identical refactor; nothing in it depends on M1). M1 must be fixed in the scoping doc before
8.REACH.2; m2/m6/m7/m8 before 8.REACH.O/A/B; the rest are doc edits.
