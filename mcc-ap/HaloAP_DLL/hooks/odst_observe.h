#pragma once
#include "../pipe_client.h"

// Halo 3: ODST OBSERVE-ONLY hook set (PLAN 8.ODST.O; docs/research/odst-base-hooks.md, docs/stage-reports/phase8-odst-O.md).
// Logs mission load / map reset / revert / restart / quit / game won / level advance / chapter title / shell messages / actor deaths and
// erases / gp store sets / beacons / audio logs / mission segments from halo3odst.dll as pipe messages
//   ODST: ev=<name> n=<seq> tid=<thread> k=v ...
// and changes nothing in the game: no lock, no check, no effect. Hooks exist only while halo3odst.dll is loaded and observe_logging is on.
// Each hook is independent: a missing or ambiguous signature turns off that hook only.
namespace haloap {
    // Called by the worker loop every ~100 ms. Cheap (GetModuleHandle compare) except when halo3odst.dll appears, changes or every ~2 s.
    void OdstTick(PipeClient* pipe);
    // True while halo3odst.dll is the loaded game module.
    bool OdstLoaded();
    // Removes the hooks (when halo3odst.dll is still the module we hooked). Call before the pipe is freed.
    void UninstallOdstObserve();
}  // namespace haloap
