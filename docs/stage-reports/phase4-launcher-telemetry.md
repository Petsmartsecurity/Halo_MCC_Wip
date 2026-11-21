# Phase 4.1 launcher half: KILL/ERASE parsing + telemetry log

Changed (all under mcc-ap/HaloAP_launcher unless noted):
- pipe_protocol.h/.cpp: `AiEvent`, `ParseAiEvent` (KILL/ERASE; all 8 keys exactly once, any order, decimal or 0x hex; rejects unknown prefix, missing/duplicate/unknown keys, bad numbers, double spaces, range errors).
- telemetry_log.h/.cpp (new): `TelemetryLog` (lazy open of `haloap_telemetry_<yyyymmdd-hhmmss>.jsonl`, mutex, flush per line, never throws, one stderr message then disabled on failure), `JsonString` escaper. Death/Erase write the event line then a `squad` line. Fields: death/erase = mission, enc, sq, pl, variant (var & 0xFFFF), swarm (fl & 1), var_handle, tid. `t` = ms since TelemetryLog construction (not first write).
- ap_bridge.h/.cpp: `SetStateDir` creates the TelemetryLog; MISSION_LOAD -> MissionLoad, MISSION_COMPLETE -> MissionEnd("won") (before mission-map lookup, so unmapped codes are logged too), KILL/ERASE -> Death/Erase with `m_mission` ("" if unknown). No AP checks sent for KILL/ERASE.
- HaloAP_launcher.vcxproj, HaloAP_Injector.vcxproj.filters: added telemetry_log.cpp/.h.
- tools/build-native-tests.ps1: added telemetry_log.cpp to the compile list.
- mcc-ap/tests/test_pipe_protocol.cpp: TestAiEvent (valid KILL/ERASE + 20 malformed cases), TestTelemetry (exact JSON output vs temp-dir file with t normalised, escaping, lazy creation, unopenable dir).

Notes / shortcuts:
- Telemetry is always on in this build (no config flag).
- `Session()` exists but nothing in the launcher calls it yet (the DLL/launcher does not send build/dll version over the pipe). Left unwired.
- mission_end "quit" is not produced (no pipe message for it); `difficulty`/`scripted` omitted.
- Native test output prints one expected stderr line (`[telemetry] cannot open ...`) from the unopenable-dir test; PowerShell shows it as a NativeCommandError but exit is 0.

Gates (run-gates.ps1): all PASS (unit-tests, build-fingerprint, hook-patterns, hardcoded-offsets, h1-catalog, mod-build, native-tests 111 checks 0 failed, apworld-tests). mod-build compiled the launcher including ap_bridge changes.
