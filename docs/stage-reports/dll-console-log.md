# Stage report: DLL console tee

## What changed
- New `mcc-ap/HaloAP_DLL/console_log.{h,cpp}`: `HaloAP_Printf` writes each line to the console (unchanged) and to
  `haloap_dll_<YYYYMMDD-HHMMSS>.log`, each file line prefixed `hh:mm:ss.mmm` (local time, for telemetry correlation).
  Mutex-guarded (several threads print), flushed after every call, 64 MB cap (one final "[log] size cap" line, then console only).
  Open failure = console only, never throws. Opened once at the top of `WorkerMain` (before the banner), closed before console teardown.
- Routing: `console_log_fi.h` is MSVC forced-included (`<ForcedIncludeFiles>` in all four HaloAP_DLL configs). It includes `<cstdio>` first
  and then `#define printf HaloAP_Printf`, C++ only (the vendored minhook C files are untouched). All ~274 call sites unchanged.
  The native tests do not use the forced include, so they and system headers are unaffected. The DLL uses only `printf` (no puts / cout / wprintf).
- Pure rules in `console_log_logic.h` (folder policy, stamp), tested by new `mcc-ap/tests/test_console_log.cpp` (added to `tools/build-native-tests.ps1`).
- Polish: item id 1 = known filler no-op (`[items] filler received`, `IsFillerItem` in `item_handler.h`); typo "recieved" fixed;
  `mission_select_logic.h` comment now says "HALO: CE ANNIVERSARY" / "HALO 3 ODST"; tests added in `test_gen3_lock.cpp`.
- Docs: FRIENDS-SETUP.md and PLAYTEST.md now point at the log file instead of pasting the console.

## Where the file lands
The launcher copies `HaloAP.dll` into `<MCC>\MCC\Binaries\Win64` and the bink2w64 proxy loads it from there, so the DLL's own folder is
inside the MCC install. By the rule "never write into the MCC install", the log therefore falls back to `%LOCALAPPDATA%\HaloAP\` in a real run
(the first log line prints the full path). It lands beside the DLL only when the DLL is loaded from outside the install (dev/test).

## Gate
See the result line in the orchestrator reply.
