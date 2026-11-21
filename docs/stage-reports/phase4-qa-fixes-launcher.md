# Phase 4.1 QA fixes: launcher/analysis half

Done (not committed): M1 launcher part, M2, m4, m5, m6, m7. Native tests 124 checks 0 failed; python unittest 37 OK.

- New `HaloAP_Shared/shared/ai_event_format.h` (`haloap::kAiEventFormat`, `%s: ah=.. unit=.. ... el=%d et=%d tid=%lu`). Orchestrator wires the DLL to it. Launcher TUs include it via `shared/` (HaloAP_Shared is already on the vcxproj include path; `tools/build-native-tests.ps1` now has `/I mcc-ap\HaloAP_Shared`).
- `AiEvent`/`ParseAiEvent`: 13 keys (ah, unit, enc, sq, pl, var, fl, ekf, living, total, el, et, tid), all required once, any order. Test snprintf's the shared format and parses it back (m5).
- `TelemetryLog(dir, build="", launcherVersion=kVersion)`: `session` line written once first when the file is created (replaces the old unused `Session()`); every line has `gen` (incremented by `MissionLoad`); death/erase carry `ah, unit, ekf, el, et`; `Pipe(bool)`; `Rejected()` counted per mission and written as `"rejected":N` on `mission_end`.
- `APBridge`: `SetStateDir(dir, buildTag="")`; `NotePipeState(bool)`; HELLO message -> pipe connected (HandleDllMessage still returns false for it as before); `Stop()` -> pipe disconnected; parse failure of KILL/ERASE -> `Rejected()`; `m_mission` cleared on unparseable MISSION_LOAD and after MISSION_COMPLETE logging (m7).
- reachability.py: only catalog-squad deaths count; encounter `seen` iff a catalog-squad death has `el==0 and et>0`, else `partial` if any such death; species from catalog-squad deaths only; deaths deduped by (file, gen, ah) for milestones; `fold` now returns kills as `{mission: {raw, unique}}` and the CLI prints `raw/unique`; mission `untested` if a `pipe disconnected` falls between its mission_load and mission_end in the same file. Tests rewritten (old "only squad 0 had deaths -> seen" now asserts `partial`).
- docs/telemetry-format.md rewritten to match actual output.

Notes / simplest-safe choices:
- Build tag is NOT wired: `main.cpp` (out of scope) knows `gameRoot` and could pass the first word of `gameRoot\build_tag.txt` as `apBridge.SetStateDir(dir, tag)`; until then `session.build` is `""`.
- Pipe "disconnected" is only emitted at launcher shutdown (`APBridge::Stop`) because PipeServer exposes no callback and `pipe_server.*`/`main.cpp` were out of scope. `main.cpp` could call `apBridge.NotePipeState(false)` when `pipe.IsConnected()` drops. Consequence: a mission quit by closing MCC mid-mission (no mission_end) is marked `untested` by reachability.
- Unknown whether checkpoint reverts reissue actor handles; both raw and unique counts are reported, milestones use unique.
