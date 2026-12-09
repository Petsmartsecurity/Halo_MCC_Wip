# 8.REACH.SK2-SK4 QA (T2, Opus): Reach skull items, skull lock, skull-run checks (466babf vs 390a147)

Read-only. Read: the diff (vendored thirdparty and goldens excluded), reach-skulls.md, SK0 QA, QUESTIONS #23/#28/#30/#35, commit 288c144, the B reports.
I also read the haloreach.dll bytes myself (read-only) and ran `run-gates.ps1 -Fast` (result below).

## Verified
- **The game-memory write** (`reach_observe.cpp` WriteSkullMask / ForceSkulls / DetourStart):
  - It is the only store: one aligned u64 at `opts+0x1D8`, made BEFORE the original, under SEH, then read back. A wrong read-back puts the old value back.
  - The original is called once. Registers are forwarded unchanged.
  - The gate reads only the OPTIONS (SK0 M1 fixed): mode 1, campaign 1, a pool map the player may play, `opts+0x14D8 == 3`. It never reads G.
  - Firefight and MP fail two gates (map and game type).
  - A reset passes a stack copy: `reset_map+0x20E` = `lea rcx,[rsp+0x68]; call game_start`, which I checked in the DLL bytes. So "never a write to G" holds on both start paths.
  - The layout bytes (`skull_apply+0xBD`) are checked at attach. Every attach clears the result, so a failed check means no write (fails closed).
  - The `skull_enable` detour only logs. It is reached only through the HS table (callers_of = []), so the full x64 ABI holds.
- **Kill switches:**
  - `force=0`: Decide returns before anything is read or written.
  - `force=2`: the mask is computed and logged, never written.
  - `runchecks=0`: `RunChecksOn()` is false, so no REACH_SKULL_RUN is sent.
  - If the launcher never reports (old launcher), the status is `unreported` and nothing is written.
- **Start-and-win rule:**
  - S is G+0x1EAC8 taken after every game_start; W is taken at the first script win. The rule is S & W.
  - A reset copies the options again, so a skull switched on in G mid-mission (a trap) is never in S.
  - A run line goes out only with a MISSION_COMPLETE that was sent (pool mission, unlocked, first win, script source). Lone Wolf, Credits, Noble Actual and locked loads never send one.
- **IDs:**
  - Items are 96002..96036 (96000 + MCC bit). They do not collide with CE 90001..90023, H2 92xxx, H3 93xxx, effects 8xxxx, the filler item, or access/location ids.
  - Run checks are 600101..600114 (below the first Reach mission block, 601000) and B+101..B+114 per mission (above chapters B+11..B+14).
  - apworld (`reach_skull_data.py`), shared header and launcher (`ReachSkullRunIds`) agree, all generated from `skulls.json`. Pinned by `tests/test_reach_skulls.py`, `test_game_progress.cpp`, `test_reach_skull.cpp` and `test_reach.py`.
  - `GameOfLocation` maps all of them to Reach. Boots Off The Ground has no row, no item and no run check, and Apply leaves engine bit 40 alone.
- **SK0 M2:** the per-game atomic mask is filled whatever game is loaded. It is checked before CE/Access handling, and the CE disabler range cannot catch 96xxx.
- **288c144 unchanged:** `dllmain.cpp` and `skull_hook.cpp` are not in the diff, and a test pins `!GetModuleHandleA("haloreach.dll")`. The Reach lock only touches haloreach's own options block, so it cannot leak into CE/H2 or another game.
- **Launcher 1.2.16** is required only with `reach_skullsanity` or run checks on. A seed made before the skull options, or one tracked by Universal Tracker (UT), is forced to 0/0 (`generate_early.py`).
- **Goldens:** slot_data keys are written only with Reach on, and no golden file changed in the diff.
- **Tests are meaningful:** Decide, gate, masks, S&W, wire and config parsing all have negative cases. apworld tiers, logic, 36-seed beatable and RNG-neutral are covered, plus source pins on the write.

## Major
**M1. Skull-run locations can hold progression while the mapping they depend on is H, and they are on by default.**
- `locations.py:98-112` adds the 14 (or 90/126) run locations as normal locations. `mcc_options.py` `ReachSkullRunChecks.default = 1`.
- Which skull a check belongs to comes entirely from the engine-bit table (R1/R2, H until the observe session).
- If a pool skull's real engine id differs from the table, enabling that skull sets a bit that maps to no row. Its check can then never be sent: an unobtainable location that may hold another player's progression item.
- The documented escape, `reach_skull_runchecks=0`, makes it worse: it strands EVERY item placed in those locations (only a release/collect frees them). The stage report presents that switch as the safe fallback.
- The project already has the fix pattern: H3 kill milestones are `LocationProgressType.EXCLUDED` until their playtest (`KILL_PROGRESSION_OK`, 8.H3.K QA M1).
- **Fix:**
  - Mark every Reach skull-run location EXCLUDED until a `REACH_SKULL_RUNS_OK` flag is set after R1/R2 are confirmed. The four non-scoring items' classification can stay as it is.
  - Keep any_mission as the default (user, #30). With EXCLUDED it carries no multiworld risk.
  - Reword the stage report's Risks section and #35(d): `runchecks=0` strands whatever is in those locations.
  - Without the EXCLUDED change, the default should be `off`.
- **Answer to the default question:** defaulting run checks on is acceptable only with EXCLUDED. Seeds need HALOAP_EXPERIMENTAL anyway, but they are real multiworld seeds.

## Minor
- m1 `reach_observe.cpp` DetourWon (~L646-660): when the lock did not write (force 0/2, layout/unreadable/unreported, write fail), run checks still send skulls the tier locks off without the item. These are out-of-logic checks. Fix: drop indices that are `locked_off && !item` in the DLL.
- m2 `reach_skull_wire.h` ParseConfigInt: a junk value (`reach_skull_force=0 # off`, `off`) silently falls back to 1 (ON). For a kill switch, junk should fall back to the safe value, or at least print a warning (the launcher does print the result).
- m3 `main.cpp:304-311`: the switch is read once, when the DLL connects. Changing haloap_config.txt needs a launcher restart. Say so in the stage report and FRIENDS-SETUP.
- m4 Co-op: the guest's DLL also forces its own options on game_start. With different slots or items, host and guest could start with different skull sets (desync risk; G may be fixed later by the 0x10d7e0 net delta). Add a check to playtest step 5, or skip the write on a guest.
- m5 Nothing is restored after the original by design. The forced value stays in the persistent queue copy 0x27cd400 (R9). Add an R step: after a forced start, a menu-launched Firefight and another Reach mission log `skullopts` equal to the menu set. The MCC skull menu should be unchanged after returning (R5).
- m6 `items.py` create_item_with_data: under `inverted` with run checks off, the ten scoring items are progression but gate nothing. Harmless, but it skews fill. Make them useful there.
- m7 `reach_skull_logic.h` Decide reads `Force()` twice. A switch arriving between the two reads can write under mode 2. Read it once into a local.

## Gates
`run-gates.ps1 -Fast` at 466babf: all PASS (exit 0), including hook-symbols, hook-callers (62 hooked targets, 0 FAIL), generated (21 files current) and apworld-tests (OK, skipped=1). The full gate was not run: this review was read-only.

## Verdict
**GO-with-fixes.** The write path is minimal, gated on the options, fail-safe, switchable and well pinned. CE/H2 forcing and the goldens are untouched.
Fix M1 (EXCLUDED run locations until the bit table is confirmed) before any seed is shared. The minors can follow, or wait for the Thursday session.


## Addendum (fixes) - 8.REACH.SK QA fixes, 2026-12-08 (solo build; QUESTIONS #36)
- **M1 -> fixed.** Every skull-run location (any_mission, per_mission_scoring, per_mission_all) is `LocationProgressType.EXCLUDED` until the one named flag `REACH_SKULL_RUNS_OK` (`apworld/halo_mcc/data/skulls.py`, False) is set after the observe session confirms R1/R2. any_mission stays the default (#30). Tests: all three modes excluded; with the flag patched True the default progress type returns; CE/H2/H3/ODST goldens unchanged (the Reach locations only exist with `reach_enabled`). The stage report's Risks section and #35(d) now say `reach_skull_runchecks=0` strands nothing new only because nothing but filler sits there; it frees nothing already placed.
- **m1 -> fixed.** `reachskull::FilterRunIndices` (`reach_skull_logic.h`): when the lock did not write and verify this start (`g_lockWrote`, set from `ForceStatus::Written` on EVERY game_start, so a map reset re-decides it), the run indices of skulls the tier locks off without their item are dropped before `REACH_SKULL_RUN` is sent. Tier off and a written lock keep everything. Native `TestFilterRunIndices` (non_scoring -> 10 left, inverted -> 0, inverted + one item -> 1, all -> 10, tier off / written -> 14).
- **m2 -> fixed.** `ParseConfigInt(..., def, lo, hi, bad, &junk)`: a missing key gives the default (1), a present value that is not a single in-range digit (`0 # off`, `off`, `7`, empty) gives `bad` = 0 (OFF) for both switches, and the launcher prints a WARNING line. Native tests for 8 junk shapes, last-line-wins, line 1 never a setting.
- **m3 -> fixed (documented).** The switch is read once when the DLL connects: the launcher start line, `FRIENDS-SETUP.md`, the `reach_skullsanity` option text and the playtest sheet all say to restart the launcher after editing `haloap_config.txt`.
- **m4 -> accepted with a playtest step.** The DLL has no readable co-op signal at game_start (the DeathLink co-op test is an HS expression, not available there), so the guest still writes its own mask from its own items. Playtest step 5 now compares host and guest `skull_new`; if they differ the guest sets `reach_skull_force=0`.
- **m5 -> playtest step 6.** After a forced start return to the menu (MCC skull menu = the player's set), then a menu-launched Firefight and another Reach mission: `skullopts` equal to the menu set; the reset recipe (force=0, restart the launcher, re-pick) is written down.
- **m6 -> fixed.** `items.py`: the ten scoring skull items are progression only under tier `all` or when run checks need them; under `inverted` with run checks off they are `useful`. Test `test_scoring_items_under_inverted_without_run_checks_are_useful`.
- **m7 -> fixed.** `Decide` reads `Force()` once into a local; a source pin test (`tests/test_reach_skulls.py`) keeps it at one read.
- Gates: see the commit message.
