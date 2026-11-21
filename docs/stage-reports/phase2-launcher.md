# Phase 2 (2.1, 2.2) launcher report

## What changed
- `mcc-ap/HaloAP_launcher/pipe_protocol.h/.cpp` (new): pure parsers `ParsePositiveInt64`, `ParseLocationChecked`,
  `ParseMissionComplete`, `ParseMissionLoad`, `ParseChapter`. They use `std::from_chars`, reject trailing junk,
  IDs <= 0, overflow, empty input, and return `std::nullopt` instead of throwing. Each takes the full message line and checks its own prefix.
- `mcc-ap/HaloAP_launcher/pending_checks.h/.cpp` (new): `PendingChecks` (pending set, confirmed set, Load/Save/Add/Confirm)
  and `PendingFileName(uri, slot)`.
- `ap_bridge.cpp`:
  - `HandleDllMessage` now calls the parsers. Malformed messages are logged and ignored, and the message still returns true.
  - `SendLocation` only queues: it adds to the pending set (persisted) and sets `m_flushRequested`.
  - `FlushPending` (new, poll thread) sends all pending IDs that are not in flight.
  - `OnLocationChecked` (new, registered via `set_location_checked_handler`) confirms IDs, updates `m_checkedLocations`
    and re-sends the completion state if a completion location is new.
  - `OnSlotConnected` confirms `get_checked_locations()`, flushes the rest, and re-requests GOAL if the final-mission location is still pending.
  - `OnSocketDisconnected` clears the in-flight set.
  - `Start` loads the pending file. `Poll` calls `FlushPending` when a flag is set.
- `ap_bridge.h`: `SetStateDir`, new members. `m_sentLocations` and its mutex are removed.
- `main.cpp`: `SetStateDir(<exe dir>)` before `Start`, the same directory `GetConfigPath()` uses.
- vcxproj and filters: the two new .cpp files and two .h files are added.
- Tests and gates: `mcc-ap/tests/test_pipe_protocol.cpp`, `tools/build-native-tests.ps1`, a `native-tests` line in `tools/run-gates.ps1`.

## Design decisions
- **Pending file**: `<launcher exe dir>\haloap_pending_<fnv1a64(uri\nslot) as 16 hex>.txt`, one int64 per line. It is written to
  `<name>.tmp` and then `std::filesystem::rename`d over the target (replaces on Windows). The file is saved on every Add or Confirm that changes the set.
- **Confirmation**: an ID leaves the pending set only when the server reports it, either in `get_checked_locations()` at slot connect or in a
  location-checked callback (RoomUpdate). Confirmed IDs are remembered in memory so they are never re-queued.
  If the server echo never arrives, the ID stays pending and is re-sent on the next slot connect, and the server de-dupes.
- **Threads**: the pipe thread (`HandleDllMessage` -> `SendLocation`) never touches `m_client`. It only takes `m_pendingMutex`,
  `m_checkedMutex` and the atomic flags. All `LocationChecks` and `StatusUpdate` calls happen on the poll thread
  (`Poll`, `OnSlotConnected`). The in-flight set is only used on the poll thread, so it needs no lock.
  The cost is up to about 50 ms of send latency. The old code called `m_client` directly from the pipe thread, which was a latent race.
- **GOAL**: now set as a flag and sent by the poll thread once connected. It survives a restart because the final mission's location stays pending.
- `m_finalMission` is now `std::atomic<int>`. `MISSION_CODE_TO_INDEX` uses `find`, not `operator[]`, so the pipe thread can no longer insert into it.
- `m_checkedLocations` is updated when the check is queued (the local state is true even offline), where it used to be updated on send.

## Tests
`mcc-ap/tests/test_pipe_protocol.cpp` has 67 checks: valid and malformed input for each of the 4 message parsers (abc, empty, trailing junk, negative, zero,
+sign, overflow, missing `levels\`, bad prefix, control chars, out-of-range chapter) and `PendingChecks`
(queue while disconnected, duplicate and invalid IDs, confirm removes and blocks re-add, persistence round-trip with no leftover .tmp,
corrupt lines ignored, filename safety and stability).
Prove-fail: a temporary wrong CHECK gave `native-tests: 68 checks, 1 failed`, exit 1. It was then removed.

## Gate output
```
PASS   unit-tests           OK
PASS   build-fingerprint    unchanged (2025.08.16.178512.1-Release)
PASS   hook-patterns        0 failing signature(s)
PASS   hardcoded-offsets    0 error(s); 5 tracked offsets, build 2025.08.16.178512.1-Release
PASS   h1-catalog           0 error(s); 2076 live checks, 0 retired
PASS   mod-build            built: HaloAP.dll, HaloAP_launcher.exe, Bink2w64.dll
PASS   native-tests         native-tests: build + run OK
PASS   apworld-tests        OK
```

## Not verified / limits
- No live or local AP server was used, so the end-to-end flow is untested (that is PLAN 6.2). Not exercised: the RoomUpdate echo to the sender,
  the slot-connect flush, GOAL after restart.
  The assumption is that the AP server broadcasts RoomUpdate `checked_locations` to the sending client too.
  If it does not, entries only clear at the next slot connect, which is safe but means they are re-sent each reconnect.
- `APBridge` itself (as opposed to the pure classes) has no unit test, because it depends on apclientpp.
- The pending file is plain text in the launcher directory and is not cleaned up for old seeds.
- `Save` failure (e.g. read-only dir) is silent apart from the in-memory set still working; there is no log line for it.
- The `.filters` file has a different name from the vcxproj (`HaloAP_Injector.vcxproj.filters`), a pre-existing mismatch; it was edited as instructed.
- Nothing is committed.

## Orchestrator review + QA follow-up (2026-11-21)
- Orchestrator review: added `RetainOnly` (drop IDs that aren't slot locations).
- Opus QA (`phase2-qa.md`): 1 blocker, 2 major, 7 minor, plus 2 pre-existing. All addressed except m6 (DumpSig reloc
  coverage, fails safe, logged in REGISTRY):
  - B1: seed-keyed pending file bound at slot connect; `set_receive_own_locations(true)`.
  - M1: goal is a persisted `GOAL` flag, resent on every connect.
  - M2: `PendingChecks::Reconcile` + 7 scenario tests; a mutation of the goal path made 2 checks fail.
  - m3: one-time warning when the pending file can't be written. m5: unique temp names. m7: docstring + pattern
    report regenerated.
  - P1: `completed[9]` -> `[10]` (stack overwrite in the DLL). P2: send mutex in PipeServer.
- Native tests: 81 checks pass. Gates 8/8 PASS.
- Not verified: live server behaviour (echo timing, reconnect). That's PLAN 6.2 (local MultiServer, throwaway slots).
