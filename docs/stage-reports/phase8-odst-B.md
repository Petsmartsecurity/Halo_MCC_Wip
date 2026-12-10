# Stage report 8.ODST.B: ODST locking, completion, beacons, goal (T2, experimental, unplaytested)

## Built
- **ADR-007 ODST B addendum** (written first; V/H/U per fact with telemetry line / log / file sources). Mirrors Halo 3 / Reach B, with the Reach QA bar (#33 c).
- **Table** `tools/odst/gen_shared_missions.py` -> `HaloAP_Shared/shared/odst_map.h` (11 maps, ids 4100..6150; hub + Prepare to Drop + Epilogue always-open id 0; 6 `Gen3BeaconRow`); gate `shared-odstmap`, `tests/test_gen_odst_map.py` (also vs the apworld data), REGISTRY row.
- **DLL** (`odst_observe.cpp`, no new hook/pattern, 15 of 16): `gen3::Traits` row (digit 5, `levels\atlas\`); `change_immediate` pre-hook = `LoadGate::OnChange` (queued path: original called once with NULL; other paths: marked locked, **log only, nothing injected**, QUESTIONS #41 a); Firefight (survival flag) left alone via the new `ChangeIn.excluded`; `game_start` post-hook sends `MISSION_LOAD`; `level_advance` pre-hook sends `MISSION_COMPLETE` (first call per load, pool map, surv 0, unlocked) and arms D9; hub exit 0x4F4 sends `MISSION_COMPLETE: h100` only when the hub is the reported final; `beacon_found` sends `ODST_BEACON:<k>` (hub, unlocked load, flashback Access held). Fail closed until `ODST_FINAL:` / `ODST_OFF:`. `pipe_client.cpp` parses `ODST_COMPLETED/FINAL/OFF`; `MissionAccess::FinalN`.
- **Launcher 1.2.18**: `Game::Odst` in `kGames` (goal, per_game, one_final, release), `Wants(Odst)` false until configured, `OdstDllMessages`, `IsOdstCode`, `OdstBeacon`, hub = id-0 row (final only, no location), `ODST_BEACON` handler (needs slot_data `odst_beacon_checks`).
- **Apworld**: `ODST_CLIENT_VERSION` (1,2,18) only with `odst_enabled`; gate message and option doc updated ("locking + checks built, not playtested"). slot_data unchanged (goldens untouched).

## Tests
Native: ODST row/lock/D9/hub/Firefight (`test_gen3_lock` 272 checks), goal incl. **CE+ODST per_game never sends GOAL after CE alone**, one_final, release, early completions, hub final, beacons (`test_game_progress`), `ParseOdstBeacon` + atlas paths (`test_pipe_protocol`), version 18 (`test_compat`). Python: map generator, version chain, apworld version + gate text (`test_odst.py`). Gates: see the commit message / final report.

## Left out (H/U, QUESTIONS #41)
Quit injection on a non-queued locked load (consumer of engine+0xC30 unread, U); chapter checks (none in the apworld); audio-log checks (hook never fired 12-04); kill/skull/effects. Hub-as-final goal rests on id 0x4F4 never seen at runtime (V static, U runtime).

## Confidence
V: all loads are `src=queue ret=14f20c` and the queue anchor verifies; sc100 end = `level_advance id=529 n=1`; hub entry `id=4ed`; `beacon id=4ed` before it; no level_advance on revert/quit. H: NULL on the queued path returns to the menu on halo3odst (same bytes as H3, proven there); the other 7 pool maps end like sc100; beacon ids 0x4EE..0x4F2. R: everything in game.

## Playtest steps (seed with ODST, beacon checks on, one flashback Access item given, `HALOAP_EXPERIMENTAL=1`)
1. Pick Mombasa Streets from the MCC menu: loads (always open); console `[odst]` shows `MISSION_LOAD`. Pick a LOCKED flashback: back to the menu (`change lock=null why=locked`).
2. Walk to the beacon of the unlocked flashback: `ODST_BEACON` sent, flashback loads. A beacon of a locked flashback: refused load, no beacon check.
3. Finish the flashback: `MISSION_COMPLETE` -> location; the player returns to the hub (D9 exempt for the hub since the QA fix pass, #41 e). Revert / quit: no check.
4. Continue from a checkpoint into a locked mission, or start it before the launcher connects: loads, console says nothing injected, no checks (#41 a); quit by hand.
5. Firefight on any campaign map: untouched, `sent` absent. Repeat with Data Hive / Coastal Highway (final needs all other pools complete).
6. Hub-final seed: exit the hub (id 0x4F4 line) and see the goal flag (#41 b). CE -> ODST -> CE round trip: no stale lock state.

## Risks
Top: (fixed in the QA pass: the hub return is no longer refused, #41 e); the DLL is not Opus-QA'd (T2); ODST-without-AP play refuses every pool mission (D7, like H3/Reach).
