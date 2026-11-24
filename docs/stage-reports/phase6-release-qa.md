# QA 6.R: Halo CE multiworld-ready (2026-11-24)

Reviewed: mcc-ap `d64f858`, halo-ap `817d098`, `phase6-release.md`, `FRIENDS-SETUP.md`, ADR-001 (A, B), `dist/HaloAP-release/`,
`h1-per-enemy-checks.md` (sections 2, 4, 5), `kill_basis.py/json`, telemetry, `telemetry-format.md`, QUESTIONS.
No repo edits besides this file, no game run, no MCC writes, no network/AP connections, no commit.

**Verdict: NO-GO as packaged, GO after B1 (a one-line doc fix) and M1 + M2 (small changes, or the stated workarounds).**
The generator side is solid; the problems are how a friend connects, a seed option that can put progression
behind a count we have measured only once, and nothing stopping a friend from using the wrong launcher.

## What I ran (scratch `%TEMP%\...\scratchpad\qa6r`, a copy of `.toolchain/ap-run` without the `worlds/halo_mcc` junction; the real one is untouched)
- The packaged `halo_mcc.apworld` placed in the scratch `custom_worlds/`, AP 0.6.9, `HALOAP_EXPERIMENTAL` unset.
- The template YAML as shipped, plus ChecksFinder: generated OK (so the UTF-8 BOM is harmless).
- A 30-run fuzz with 1 to 3 Halo slots and 0 to 3 of ChecksFinder/APQuest/Yacht Dice: 59 Halo slot configs, covering interval 0/1/2/5/13/25/50/99/100,
  max 10/33/50/80, progression 0/1/25/50/79/80, every difficulty, infection 0/1/3/50/100, species on/off, all four skullsanity modes,
  random/fixed finals, full/minimal, and progression balancing 0/50/99. **30/30 generated, all beatable.** Extreme cases: interval 1 + infection 1 + prog 80 + legendary;
  interval 1 + prog 0 in a solo slot (every kill location EXCLUDED); interval 100 + max 10.
- In-process placement check (`Main.main`) on the two extreme runs: no progression on an infection check, and no progression above
  `progression_percent` of the cap. **Progression did land at k/basis = 0.795** with prog 80 (see M1).
- Data package (loaded from the zip): 4,749 locations, unique IDs, max 1,012,100,279 < 2^31, below H2's 1,020,000,000. Blocks are disjoint: species
  1001-1010 (local 9003-9013), milestones 1101-1110, infection 1207-1210. All 3,311 location and 34 item names/IDs from the previous golden
  (`HEAD~1`) are unchanged. Upstream IDs (101000-215013) are unchanged.
- H2 gate: `h2_enabled: true`, `ce_enabled: false` + `h2_enabled`, and an `h2_enabled` set through a YAML `triggers:` block all fail with the OptionError.
  `test/` is not in the zip, so its `setdefault("HALOAP_EXPERIMENTAL")` cannot leak. Gate holds.
- Binary scan (my own scanner, ASCII + UTF-16) of all 7 binaries: no user name or user folder. PDB strings are bare file names. The OpenSSL DLLs
  carry `D:\CFILES\Projects\WinSSL\...`, which is the third-party builder's path, not ours. The apworld matches `mcc-ap/apworld/halo_mcc`
  byte for byte apart from the manifest.
- `tests/` unittest: 158 OK. `release_pack.py check`: ok. `kill_basis.py --check`: ok.

## Blocker
**B1. Remote friends cannot connect to a local server if they follow FRIENDS-SETUP.** Section 5 says to give friends `host:38281`, and section 6 says to type
`host:port`. `main.cpp:53-60` adds `wss://` to any address without a scheme unless it contains `localhost` or `127.0.0.1`. `ArchipelagoServer`
has no TLS by default. Because the scheme is now explicit, apclientpp's wss-to-ws fallback is off (`apclient.hpp:163-182`: `_tryWSS`
is only set when the URI has no scheme). So the TLS handshake fails, and the launcher gives up after 10 s ("Could not connect"). This is
inherited from upstream (`0aa791c`), but the new doc sends every remote friend into it. archipelago.gg (wss) and the host's own PC (localhost) are not affected.
Fix (doc, now): "type `ws://<host>:38281` (with `ws://`); for archipelago.gg type `archipelago.gg:<port>`". Better (launcher): pass a scheme-less
address to `APClient` unchanged so its own wss-then-ws fallback runs.

## Major
**M1. `kill_milestone_progression_percent` (range 0..80) can put progression at 80 % of a figure measured once.** Each basis is ONE complete run
by one player (n = 1 per mission: `kill_basis.json`). At 80, progression may sit at 80 % of that run (demonstrated: 0.795). In five missions,
80 % of the observed run is above the study's safe cap (section 5: 80 % of min(per-squad static min over difficulties, observed)): c20 387 vs
248, d20 284 vs 251, a30 132 vs 109, a10 106 vs 100, c40 304 vs 303. c20 387 is even above the static per-squad min (311). It depends on Flood
corpse takeover and `ai_spawn_actor` extras, which vary with play style. A friend who rushes (The Maw, Silent Cartographer) or plays Heroic/Legendary
(fewer enemies in some squads) can strand a progression item, and the per-run reset means partial runs do not add up.
At the default 50 every mission is below the study's cap (closest: c20 242 vs 248). The default is safe; the range is not.
Fix: take the progression cut from min(prog % of basis, study safe cap), i.e. 80 % of min(per-squad min, observed). Or cap the option at 50 and
say why. Keep EXCLUDED milestones on the observed basis if you like: they cannot strand progression.

**M2. No compatibility check between the seed and the launcher.** The game name is identical to upstream's, the server accepts any client, and
slot_data has no version/feature key. A friend who runs the upstream launcher (or an older killsanity build) on a kill seed connects fine,
plays, and never sends a kill or infection check. Up to 50 % of the milestones can hold progression for everybody, so the multiworld stalls silently.
Fix: add `"client_features": ["kills-v2"]` (or a min client version) to slot_data. The launcher should refuse or loudly warn when it sees a feature it
lacks, and warn when slot_data has kill keys it does not know. FRIENDS-SETUP: "everyone uses the launcher from this folder; its title must read
`HaloAP Launcher v1.2.3-killsanity.1`".

## Minor
- **m1. `kill_difficulty` text is wrong.** It says "normal: reachable on any difficulty" (template, docstring, FRIENDS-SETUP 7), but a30/a50 have fewer enemies on Legendary.
  That is the reason `legendary` scales down, and Amendment A's min(Normal, Legendary) was dropped. "Heroic spawns more enemies than Normal"
  contradicts the study: the per-squad min over difficulties is 2,911 < Normal 3,026, and Heroic is the floor of the average. Safe today only because progression stops at 50 %.
  Fix: use one conservative basis for every choice (observed × min over difficulties of static_d/static_normal, or the study's per-squad min), then
  either drop the option or reword it as "no effect yet".
- **m2. AP version mismatch.** FRIENDS-SETUP says 0.6.7 or newer; the template has `requires: version: 0.6.9`, which makes Generate fail on 0.6.7/0.6.8. Say 0.6.9.
- **m3. Same game name as upstream.** AP loads the highest `world_version` when two apworlds share a game (`worlds/__init__.py` load order). Ours (1.2.10)
  beats upstream's current 1.2.1, but if a generator keeps another copy and upstream bumps its version, the kill options become "not a valid option name"
  warnings and the seed silently has no kill checks. Also, the "simple start" YAML snippet has no `requires:`. Fix: tell the generator to delete other
  `halo_mcc*.apworld` files, keep `requires: game: ...: 1.2.10` in the snippet, and check the Generate log.
- **m4. FRIENDS-SETUP 8 is wrong about the log line.** `[ap] kill check earned` is printed only AFTER the slot-location and already-checked filters (`ap_bridge.cpp:44-52`),
  so "a line but nothing in the client means it is not a location of your slot" cannot happen. Reword: no line = not counted, not a slot location
  (above the cap or the option is off), or already sent.
- **m5. The multiworld size is under-documented.** Interval 1 + infection 1 is about 3,550 locations for one slot. The default `hint_cost` 10 % then means about 355
  points per hint, and the EXCLUDED milestones above static counts (c20, d20) may never be reached. The host should set `release_mode`/`collect_mode`
  (goal or auto) and a lower `hint_cost`. Put this in section 5.
- **m6. Hints and chat need the AP Text Client.** The launcher has no chat/command input, so `!hint`/`!release` need AP's Text Client on the same slot. "A player
  who only plays does not need Archipelago" should mention this.
- **m7. No DeathLink, no co-op.** The launcher sends no tags, and client-side co-op deaths are not hooked (study section 3). State both in FRIENDS-SETUP.
- **m8. The launcher must reach the server within 10 s before it starts MCC.** You cannot start offline. Section 6.6 covers only losing the connection later; add one line.
- **m9. Licensing.** There is no license/notice file in the package. The upstream repo has no LICENSE, and OpenSSL 3 (Apache-2.0) wants its license text shipped with the DLLs. Fine for
  a private session with friends, but coordinate with upstream before anything is public (PLAN Phase 7 already says so).

## Nit
- `kill_basis.py` docstring: "a real run of ~450" for b40; the data and every doc say 384.
- `ap_bridge.h:130-139`: the thread-rule comment does not mention `FeedSwarm` (it does follow the rule: pipe thread, under `m_killMutex`).
- `test_kill_tracker.cpp`: `CHECK((FeedSwarm(k,1,10) == Ids{...}) == false)` passes for any wrong output. Use `.empty()`.
- `kill_basis.py` counts swarm `ekf` 0xFF as scripted (excluded), while the launcher counts it (`ev.ekf != 0xFF`). No 0xFF swarm lines exist in the data (1,875 × 0x00, 27 × 0x20), so the effect is zero today.
- The template starts with a UTF-8 BOM (AP parses it; some editors show it).
- Friends' launchers write `haloap_telemetry_*.jsonl` and pending files next to the exe. Mention it so nobody is surprised, and ask them to send the logs back (they would give the Heroic/Legendary data).

## Launcher review (item 2): OK
`OnSwarm`: counts each unit handle once per run (cleared in `OnMissionLoad`), skips `ekf & 0x20`, skips missions with `swarmMax 0` (c10), keeps the peak
when not configured, and `SetConfig` replays it. `ResetHistory` clears `m_swarmPeak` when the seed changes. Every emitted ID goes through `SendKillChecks`
(slot locations only, already-checked skipped). Locking: `FeedSwarm` takes `m_killMutex` on the pipe thread, and the order `m_killMutex -> m_checkedMutex/m_pendingMutex`
holds. A seed without `kill_infection_interval` gets 0, so old seeds behave as before. Reconnect and item replay are unchanged.
The native tests are meaningful (formula, dedupe, scripted kills, no-data mission, pre-connect replay, reset), apart from the nit above.

## Measured basis (item 3)
- Run splitting is correct: key (file, gen), `gen` increments only on `mission_load` and not on a revert (telemetry-format). Complete = `mission_end` won. Runs are
  never unioned, and partial runs never lower the basis. b40: the 279 partial run (quit) is discarded, 384 is the complete run, and the union of 663 is unused. Correct.
- Mid-mission starts cannot be detected (no load flag). For b40 the cross-run squad match (87/111 equal counts) suggests the 384 run began at the start. Any
  mid-mission start would make the basis lower, which is the safe direction.
- The weakness is n = 1 per mission, one player's route on Normal. The study notes the player did not clear everything (c10 61 %, d40 59 % of static),
  and Flood missions exceed static (c20 484 vs 322).
- **Which rule is safer for friends:** the study's 80 % of min(per-squad static min over difficulties, observed). It is bounded by the observed run, and the
  per-squad min is a count no difficulty can go below. That protects Heroic/Legendary without telemetry and does not lean on Flood extras.
  The shipped rule (observed, Normal for Heroic, map-total ratio for Legendary) is equivalent for EXCLUDED checks but unsafe for progression above 50 % (M1).
  With the default 50 the shipped rule is within the study's caps, so it can ship for friends if the progression range is capped (M1 fix).

## For the first session (item 5)
Do B1, M1 (or tell everyone `kill_milestone_progression_percent` stays at 50 or lower), M2 (or verify every friend's launcher banner), m2 and m4-m8 doc lines.
Suggested settings for friends: interval 10-25, progression 50 or lower, infection 0 or 25+, release/collect on goal.
