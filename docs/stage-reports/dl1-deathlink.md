# DL1: DeathLink for Halo CE (T2, built 2026-12-03)

Spec: `docs/decisions/ADR-008-deathlink.md`, `docs/research/deathlink.md`, QA `dl0-deathlink-qa.md` (M1 option (i), M2 probe guards, m1-m11 followed). Not committed. CE only; H2/H3 untouched (DLL answers `dropped game`).

## What was built
- **apworld:** `death_link: DeathLink` (AP's toggle, default off); slot_data `death_link: 1` only when on; instance `required_client_version = (1,2,11)` set in `generate_early` only on DeathLink seeds (class value stays 1.2.10); UT `PASSTHROUGH_OPTIONS` + COMBO `ce_deathlink`. `ce/h2/h3_golden.json` untouched (no case added).
- **launcher:** `deathlink_policy.{h,cpp}` (pure: 3 s gap, own-echo by `haloap_id` or sent `time`, offline/off drops, cause text); `ap_bridge`: `ConnectUpdate` adds tag `DeathLink` in `OnSlotConnected` (after slot_data; cleared on disconnect/Stop), `DEATH:` -> one pending report -> Bounce on the poll thread (`{time: server time, source, cause, haloap_id}`), `OnBounced` -> `DEATHLINK: <seq>`; `compat.h` 1.2.11; telemetry `ev:"deathlink"` (documented).
- **pipe:** `DEATH:`, `DEATHLINK:`, `DEATHLINK_DONE:`, `DEATHLINK_CAPS:` strictly parsed (`pipe_protocol`), DLL side `dl::ParseMessage`.
- **DLL:** `deathlink_logic.h` (pure `State`, lock-free `EchoToken`, `DecideSend`); `deathlink.cpp` glue; `unit_death` detour reports player 0's death (read before the original, `ekf & 0x20` not sent, 0x40 sent, feign/erase/cutscene/not-in-mission/5 s cooldown excluded); receive = the self-checking HaloScript line posted from `EffectsTick` under the effects lock (no worker game calls), gates: in mission, settle 8 s, engine can post, cutscene (one SEH-guarded pinned byte read, fail closed), Invulnerable (`EffectQueue::GroupActive`), co-op; one pending, TTL 10 s, echo token 5 s; `EndGroup("deathless")` on player death; `DEATHLINK_CAPS`. No game memory written.
- **tools:** `effect-commands` gate also checks `kCeKillLine` against halo1.dll (`check_deathlink`, `if`/`>` forms, unit_kill only behind the health guard; baseline gained `if`, `unit_get_health`, `unit_kill`); `tools/shared/ap_deathlink_probe.py` (loopback + `DLTest*` guards, exit 2) + REGISTRY row.
- **docs:** FRIENDS-SETUP 6b + item 7, PLAYTEST DeathLink section (checklist 1-13), telemetry-format, ADR-008 amendments, QUESTIONS #29 note.

## Tests added
`test_deathlink.py` (apworld: off invisible, on key/version, UT regen, YAML), `test_deathlink_policy.cpp` (37), `test_deathlink_logic.cpp` (198, fake clock: gates, one-pending, TTL, load screen, echo window, send rules), `test_pipe_protocol.cpp` (DEATH/DEATHLINK/DONE/CAPS strict parsers + telemetry line), `test_effects.cpp` (GroupActive/EndGroup), `tests/test_deathlink_commands.py` (gate on the live DLL, mutated lines rejected), `tests/test_ap_deathlink_probe.py` (guards), `test_compat_versions.py`/`test_compat.cpp` updated for 1.2.11.

## Deviations / for QA to look at
1. `DEATHLINK_CAPS recv` = natives resolved, not "post channel ready" (that moves; the per-kill `engine` gate handles it).
2. "Dead" for a received DeathLink = within 5 s of the last player death (CE has no revive signal).
3. `EndGroup` runs on every player death even with DeathLink off (the effect is lost on death anyway, #15).
4. The detour calls `NativePlayerUnit` (engine `playerHandle`/`datum` under SEH, game thread) on every unit death; `NativeCutsceneState` pins halo1 around its read, also from the detour.
5. Nothing was run in the game (R1-R5 open until the user playtest, PLAYTEST.md "DeathLink session").

## Gate
Full `tools/run-gates.ps1` (SKIP_REQUIREMENTS_UPDATE=1, no -Fast): all 13 gates PASS (unit-tests, effect-commands incl. the DeathLink line, release-package, mod-build, native-tests, apworld-tests, ...). Goldens: no diff.

## QA fixes (docs/stage-reports/dl1-deathlink-qa.md, GO-with-fixes; gate "13 gates", the executor's earlier "14" was wrong)
- m1 PLAYTEST step 1 rewritten: only `death_link: false` on A gives "A does not die"; `--no-tag` only affects B receiving. Probe commands use `127.0.0.1` (m8).
- m2 `State::Poll` drops a pending kill as `died` when `lastPlayerDeathMs > receivedMs`; test `TestKillHeldAcrossDeathIsDropped`.
- m3 `EchoToken::Consume(now, ekf)` only swallows a death with `ekf & 0x20` (our `unit_kill`); a real death in the window is reported; test `TestEchoScopedToOurKill`.
- m4 caps are re-sent when the pipe reconnects (`DeathLinkTick` sees the false->true transition).
- m5, m7 ADR-008 amendments (between-mission load screen = dropped at once; `playerHandle` vs `list_get 0` for co-op).
- m6 the detour looks the player up once (`DeathLinkOnUnitDeath` trusts the caller) and reads the cutscene byte without the loader pin (`NativeCutsceneState(false)`).
