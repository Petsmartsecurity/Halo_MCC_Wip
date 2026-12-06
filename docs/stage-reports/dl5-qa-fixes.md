# DL5 QA fixes (2026-12-06; QA: `docs/stage-reports/dl5-qa.md`, GO-with-fixes)

All four majors and all eight minors fixed. No commit; no write into the MCC install. Full gate (no -Fast) all PASS, `package-release.ps1` + `release_pack.py check` ok (see the end).

## Majors
- **M1 observe_logging=0 no longer silently disables DeathLink.** New launcher -> DLL pipe line `DEATHLINK_SEED: <0|1>` (`DeathlinkSeedMessage` / `ParseDeathlinkSeed`, `ParseSeedMessage` in the DLL): sent when the slot connects with `death_link` on, again on every DLL `HELLO`, and `0` when the socket drops. `DeathLinkSeedOn()` (atomic) is the `keepWhenLoggingOff` predicate of the Halo 2, ODST and Reach observers and `SeedOn() || DeathLinkSeedOn()` for Halo 3 (telemetry lines stay silenced). Launcher `CapsWatch`: with `death_link` on, 20 s after the first mission load of a DLL start with no `DEATHLINK_CAPS` from any game, it prints "DeathLink is on but the game reported no DeathLink support ..." once (telemetry `send unavailable no_caps`). FRIENDS-SETUP line 89 and PLAYTEST say so. Tests: native (`ParseSeedMessage`, `ParseDeathlinkSeed`, `CapsWatch`), Python (every observer's spec has the keep callback).
- **M2 unreadable flag fails closed.** `DecideSend` returns new `SendRule::Unreadable` (`rule=unreadable`, logged, never sent) for `ekf == 0xFF` in every game (CE included); `EchoToken::Consume` now consumes an unreadable death while the token is armed, so our own kill can never come back as a fresh death if the flag read fails. Native tests for both (armed / not armed / window over).
- **M3 Lone Wolf is fail safe, not a claim.** Reach `m70_bonus` (map 5080, `kLoneWolfMap`): a death that would be sent is held `kLoneWolfHoldMs` (10 s, `HeldDeath` in `deathlink_logic.h`, polled by `DeathLinkTick`) and sent only if the same Reach mission is still live and the mission epoch (the gen3 load counter) has not moved; ended / won / quit / reloaded / reverted inside the window drops it (console `held Lone Wolf death dropped`). Echo / lastDeath bookkeeping still happen at the death. Consequence, documented: a death followed by a revert / restart / quit within 10 s is dropped, so in practice only a player who stays on the death screen sends. Comments and dl5d report no longer claim the ending is a scripted `unit_kill` (H, R-G3-7). QUESTIONS #32(c) text and default updated; PLAYTEST has the step. Native `TestHeldDeath`, Python source test.
- **M4 cutscene text.** FRIENDS-SETUP 6b now says: CE and Halo 2 never kill in a cutscene; Halo 3 / ODST / Reach cannot see cutscenes, a DeathLink can land in one and a death in one is sent (#32 a, being measured).

## Minors
- **m1** `check_hook_callers.py` also walks each hooked target's ENTRY for a hidden R10 / R11 input (`analyse_entry`, FAIL on a read before a write). All 61 targets pass; Python test with a synthetic failing and passing entry.
- **m2** threading note on `DeathLinkReportCaps` (`deathlink.h`): worker thread only.
- **m3** attach-late applies the Load gate: ODST `mode == 1 && surv == 0`, Reach `GateOf(...).ok()`, H3 unchanged (locked check).
- **m4** FRIENDS-SETUP 6b: DeathLink acts in whichever installed game you play, not only the seed's.
- **m5** gen3 has no pool-depth check: documented here and in PLAYTEST ("rule=unreadable / `not_observed` with a live player" is the sign); no code change (one post per 5 s).
- **m6** `H2CutsceneState(false)` no longer calls `GetModuleHandleA` on the game thread.
- **m7** the gen3 live-state transitions are the pure `Gen3Live` class (`gen3_live_logic.h`), used by H3 / ODST / Reach; native `test_gen3_live` (Load / Reset / won / change / shell / attach / detach, Firefight never live, no revive after a win).
- **m8** PLAYTEST: receive at load + 5 s on a long load, and post-then-quit within a second (R-G3-3).

## Not changed / open
Reach apworld enable option and its 1.2.13 rule; every R-check; Opus re-QA of these fixes.
