#pragma once
#include "../pipe_client.h"

// Halo: Reach OBSERVE-ONLY hook set (PLAN 8.REACH.O; docs/research/reach-base-hooks.md, docs/stage-reports/phase8-reach-O.md).
// Logs mission load / map reset / revert / restart / quit / game won (with its source) / chapter title (before and after) / shell
// messages / actor deaths and erases / mission segments from haloreach.dll as pipe messages
//   REACH: ev=<name> n=<seq> tid=<thread> k=v ...
// and changes nothing in the game: no lock, no check, no effect. Hooks exist only while haloreach.dll is loaded and observe_logging is on.
// Each hook is independent: a missing or ambiguous signature turns off that hook only.
namespace haloap {
    // Called by the worker loop every ~100 ms. Cheap (GetModuleHandle compare) except when haloreach.dll appears, changes or every ~2 s.
    void ReachTick(PipeClient* pipe);
    // True while haloreach.dll is the loaded game module.
    bool ReachLoaded();
    // Removes the hooks (when haloreach.dll is still the module we hooked). Call before the pipe is freed.
    void UninstallReachObserve();
}  // namespace haloap
