# Fix: HaloAP_launcher.exe crash on every exit

## Symptom
Windows Application log (2026-12-03 23:49:33, 2026-12-04 01:02:27): ucrtbase.dll, 0xc0000409, P9=7
(FAST_FAIL_FATAL_APP_EXIT = abort/std::terminate), ~3 s after the pipe `disconnected` telemetry line.
Also on the Enter-to-quit path.

## Root cause
`mcc-ap/HaloAP_launcher/main.cpp` (pre-fix) line 128: `std::thread apPollThread(...)` is a local of `main`.
The shutdown block (pre-fix lines 385-392) did `pipe.Stop(); apShutdown.store(true); monitorThread.join(); apBridge.Stop(); return 0;`
and never joined `apPollThread` (it was joined only on the early-error returns, lines 146/160/210/...).
Returning from `main` destroyed a joinable `std::thread`, which calls `std::terminate` -> `abort()`.
The ~3 s delay = the 2 s "let MCC release files" sleep (line 331) plus file cleanup, after the monitor saw the pipe drop.
Both exit paths (MCC exit, Enter) reach the same block, so both crashed. Secondary defect in the same block: `apBridge.Stop()`
destroyed the websocket client (`m_client.reset()`) while the poll thread could still be inside `m_client->poll()`.
The crash happened after cleanup of the DLL files and after telemetry lines were flushed (telemetry flushes per line), so no data was lost, only the exit code/WER entry.

## Fix
- New `mcc-ap/HaloAP_launcher/scoped_thread.h` (`haloap::ScopedThread`): joins in its destructor, idempotent `Join()`.
- `main.cpp`: `apPollThread` is now a `ScopedThread`; shutdown order is now `pipe.Stop()` (joins pipe thread, cancels overlapped I/O via the shutdown event + CancelIoEx, already correct) -> `apShutdown`/`gameExited` set -> join monitor -> `apPollThread.Join()` -> `apBridge.Stop()` -> `return 0`. Early-error returns keep working (their explicit joins are now idempotent, and the destructor covers any missed path).
- No behaviour change while running.
- Test `mcc-ap/tests/test_scoped_thread.cpp` wired into `tools/build-native-tests.ps1`; header added to `HaloAP_launcher.vcxproj`.

## Confidence
High (~90%) that this is the cause: it is the only joinable std::thread alive at return from main on the normal path, and the timing matches. The pipe server, telemetry writer and bridge have no other thread/terminate hazards that I found (PipeServer::Stop joins its thread and cancels I/O; telemetry is a flushed ofstream).

## Not verifiable without MCC
- Real MCC exit and Enter-quit runs, and that the Application log stays clean.
- `inputThread` is still detached and blocked in `std::cin.get()` on the MCC-exit path; it only touches an atomic that outlives it in practice but is technically a stack reference at process exit. Left as is (no crash evidence); if a hang at exit is ever seen, make it cancellable.

## Gate
Full `tools/run-gates.ps1` (no -Fast): all 13 PASS (a first run failed mod-build on a compile error in my first draft, ScopedThread lacked join/joinable; fixed, re-run clean). Repackaged with `tools/package-release.ps1`; `release_pack.py check dist/HaloAP-release` = ok.
