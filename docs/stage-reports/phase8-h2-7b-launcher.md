# Phase 8 H2.7b launcher half

Closes QA 8.H2.6 M1 on the launcher side. DLL not touched (another step). Not run in game, no AP connection: logic is native-tested only.

## Done
1. **`H2: ` pass-through.** `TelemetryLog::H2` writes `{"ev":"h2","t","gen","msg"}` (2 KB cap at a character boundary, invalid UTF-8 -> U+FFFD, control chars escaped). No other effect. `docs/telemetry-format.md` updated; `reachability.py` already ignores unknown `ev` (test added).
2. **`Data/h2_map.h`** from `tools/h2/gen_launcher_missions.py` (`--check`, gate `launcher-h2map`, `.gitattributes` eol=lf). Mission code -> {n, id, name} (14, no 00a); (code, title_index) -> chapter id, 03b title 0/1/2 -> 205011. `tests/test_gen_launcher_missions.py` re-reads the header and compares every id and name with `halo2_location_data.py`.
3. **`game_progress.{h,cpp}`** (pure, native-tested, 70 checks). Config from slot_data via `.find`: missing `ce_enabled` = old seed = CE on, final from `final_mission` (default The Maw). Otherwise "", missing, unknown, or disabled game = no final. Goal = every enabled game has a final and its flag is set; a game with no final makes the goal unreachable. Finals completed before the slot connected are remembered by id and turned into flags at `Configure`.
   - `PendingChecks`: `GOAL:CE` / `GOAL:H2`; a legacy `GOAL` line reads as CE (the next save rewrites it). `ReconcileResult.sendGoal` removed; the bridge evaluates in `FlushPending` and `m_goalRequested` is set on every connect (idempotent resend kept).
   - `ParseMissionLoad` also accepts `scenarios\solo\<code>\...`. H2 MISSION_COMPLETE / CHAPTER map through the tables. 00a is "unknown mission code", never a check.
   - Kill tracker: `OnMissionLoad("")` for H2 codes; test with the real CE tables shows nothing counted.
   - Events of a game that is off in the seed are dropped after the config is known (H2 completions/chapters in a CE-only seed, CE completions in an H2-only seed).
4. **DLL messages.** CE `COMPLETED:` / `FINAL_MISSION:<i>` byte-identical for CE seeds. CE off or no CE final: `FINAL_MISSION:-1`. With H2 on: `H2_COMPLETED:<n,..>` and `H2_FINAL:<n>` (0 = none). The current DLL (`pipe_client.cpp` HandleMessage) falls through to `printf("[pipe <- injector] ...")` for both: verified by reading.
5. Removed `COMPLETION_LOCATIONS`, `MISSION_NAME_TO_INDEX`, `MISSION_CODE_TO_INDEX`, the global `m_finalMission`.

## Locks (ap_bridge.h comment)
Goal state is two parts, never held together: flags in `m_pending` under `m_pendingMutex`; config + early completions in `m_progress` under the new `m_progressMutex`. Pipe thread: `OnMissionComplete` (progress lock), then `SetGoalReached` (pending lock), then `m_goalRequested`. Poll thread: `Configure` (progress), flags under pending, and GOAL sent from copies of both in `FlushPending`. `SendCompletionState` copies `m_checkedLocations` first, then builds messages under the progress lock, then sends with no lock held.

## DLL half must handle
- `FINAL_MISSION:-1` is ignored by `setFinalMission` (idx < 0) and its default stays 9, so a CE-off seed still has "final = Maw" inside the DLL. The DLL needs an explicit "no CE final".
- `H2_COMPLETED:` / `H2_FINAL:` are new; unused until H2 locking exists.

## Open / noted
- Pre-existing: `PendingChecks::Bind` merges in-memory queued IDs and (now) goal flags into the new seed's file on a reconnect to a different seed in one launcher run. Not changed.
- An H2 seed with no known final (unknown name) never sends GOAL; logged only through the `FINAL_MISSION:-1` / `H2_FINAL:0` lines.
- Native tests cover `GameProgress`, parsers, pending file, telemetry; `ap_bridge.cpp` itself only compiles (mod-build gate), its wiring is read-verified, not run.
