# 6.R CE multiworld-ready (2026-11-24)

Local only: nothing published, no commit, dist/HaloAP-playtest untouched, no AP connection. `tools/run-gates.ps1`: all PASS.

## Done
1. **Measured basis.** `data/h1/run_counts.json` / `tools/h1/run_counts.py` did not exist yet, so I wrote `tools/h1/kill_basis.py` (name differs on purpose)
   -> `data/h1/kill_basis.json` (gate `kill-basis`, tests `tests/test_kill_basis.py`). Per run (file, gen), complete = `mission_end` won, basis = max over
   complete runs, never a union. Normal: a10 133, a30 166, a50 305, b30 144, b40 384 (union was 663), c10 169, c20 484, c40 381, d20 356, d40 185.
   Generated into `halo_ce_kill_data.py` (`CE_KILL_BASIS`) and `Data/kill_map.h` (two trailing ints per mission). Heroic = Normal basis; Legendary = Normal basis
   scaled down where the map has fewer Legendary enemies (a30, a50), never up: provisional, stated in the `kill_difficulty` docstring.
2. **Options.** `kill_milestone_interval` 0..100; `kill_milestone_max_percent` 10..80 default 80; new `kill_milestone_progression_percent` 0..80 default 50
   (above it EXCLUDED, rationale in docstring); `kill_difficulty` gains `heroic`. Data package = every old name/ID plus 80% of the basis (only grew; old golden datapackage still enforced).
3. **Infection forms.** `kill_infection_interval` 0..100, cap 80% of swarm basis (c20 872, c40 240, d20 270, d40 349; c10 none), always EXCLUDED, IDs
   `(200 + mission_no)*10_000 + k` (ADR-001 Amendment B), slot_data key, launcher `KillTracker::OnSwarm` + `FeedSwarm` (unique unit handle, ekf & 0x20 skipped).
   Tests: C++ (123 checks), `tests/test_kill_ids_agree.py` (formula, disjoint blocks, basis apworld == launcher == json).
4. **Halo 2 gate.** `h2_enabled` raises OptionError unless `HALOAP_EXPERIMENTAL=1`; options hidden from the template; tests set the variable (`test/__init__.py`), `test_release.py` clears it.
5. **Multiworld QA** (`test/test_multiworld.py`): 2/3/4 slots with ChecksFinder, APQuest, Bumper Stickers, Yacht Dice, two Halo slots, 7 kill-option variants, full + minimal,
   30+ seeds: always filled, beatable, fully accessible under full. Also generated a real 2-slot game with the packaged `.apworld` in a scratch AP copy.
6. **Release package.** `tools/package-release.ps1` -> `dist/HaloAP-release/` (launcher, HaloAP.dll, bink2w64.dll, OpenSSL DLLs, `halo_mcc.apworld`, `HaloMCC-template.yaml`, `FRIENDS-SETUP.md`).
   Neutral build via `mcc-ap/Directory.Build.props` (`/PDBALTPATH:%_PDB%`, `/d1trimfile`; only with `/p:HaloApNeutral=true`, built in a %TEMP% copy). The old build had the user path in the PDB string
   and in wide `thirdparty` strings: both gone; `tools/release_pack.py check` (gate `release-package`) scans for user folders/name. Launcher `kVersion` 1.2.3-killsanity.1; apworld manifest
   world_version 1.2.10 (AP's `tuplize_version` only takes three integers, so "1.2.3-killsanity.1" cannot be used there).
7. PLAN 6.R entry, ADR-001 Amendment B, LESSONS (archipelago-expert, mcc-ap-expert), gates updated.

## CE golden (`test/ce_golden.json`) changes, deliberate
48 cases (8 non-kill option sets x 6 seeds) are byte-identical to the old golden. Re-captured:
- `kills_25` and `kills_legendary_species` (items, locs, n_items, n_locs, placed differ; slot, logic probes, rng, start/final identical): the cap is now a percent of the measured
  per-run basis instead of the map count (a10 133 vs 143, b40 384 vs 499 ...), and the "excluded" split follows `kill_milestone_progression_percent`; fewer milestone locations, so fewer filler items.
- `kills_25_max90` removed, replaced by `kills_25_max80` (90 is out of range now); new `kills_every_kill` and `kills_prog20_heroic` (infection checks, species) added.
The old data-package golden is unchanged and still enforced.

## Not done / unverified
- Heroic/Legendary basis (no telemetry; needs the 5.5 difficulty field). c10 has no swarm data (no infection checks there).
- In-game soak with kill + infection checks (user, 6.3); archipelago.gg hosting of a custom apworld is unverified (no network), stated as such in FRIENDS-SETUP.
- The anti-cheat/online-play remark and "locked missions are not selectable" in FRIENDS-SETUP come from the launcher source and upstream docs, not from a run here.

## After QA (2026-11-24, fixes for `phase6-release-qa.md`)
- **B1** `compat.{h,cpp}` `NormalizeServerAddress` (pure, `mcc-ap/tests/test_compat.cpp`): a typed scheme is kept; loopback without scheme gets `ws://`; anything else is passed
  without a scheme so apclientpp tries wss then ws (vendored `thirdparty/apclientpp/apclient.hpp:163-182` sets `_tryWSS` only for a scheme-less URI; `onerror` flips wss<->ws at 1672-1690).
  FRIENDS-SETUP: `ws://host:38281` for a self-hosted server, plain `archipelago.gg:<port>` for the site.
- **M1** `kill_milestone_progression_percent` is 10..50 (default 50), and progression is also cut at `PROGRESSION_SAFE_CAP` (study section 5: 80% of min(per-squad min, observed)); tests: range,
  50% of every basis is within the cap, the cap binds when lowered. The golden did not change (default behaviour identical).
- **M2** `required_client_version` (1, 2, 10); the launcher sends it in Connect (upstream's 1.2.0 is refused with IncompatibleVersion: `MultiServer.py` `minver > args['version']`, around line 1975).
  slot_data `killsanity_version` = 1; the launcher warns when missing or newer. `tests/test_compat_versions.py` ties launcher constants, apworld and slot_data together.
  Not run against a live server (no AP connections): the refusal rule is read from MultiServer.py, not exercised.
- **Minors** kill_difficulty text reworded (no "reachable on any difficulty" claim); AP 0.6.9 in the doc; remove other halo_mcc apworlds + `requires:` in the snippet; log line text
  (`[ap] kill check queued (a slot location, not yet sent)`); hint_cost / release_mode advice; Text Client; no DeathLink, no co-op; connect-before-play; telemetry files; licences section; nits
  (kill_basis docstring, `.empty()` test). Not changed: the swarm ekf 0xFF difference (zero effect in the data), template BOM, `ap_bridge.h` thread comment.
- Package rebuilt, `tools/run-gates.ps1`: 16/16 PASS.
