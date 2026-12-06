#pragma once
#include "../pipe_client.h"

// Halo 2 hook set (ADR-004 decision 5; docs/stage-reports/phase8-h2-7b-dll.md).
// Logs mission load / complete / chapter title / shell messages / actor deaths from halo2.dll as pipe messages
//   H2: ev=<name> n=<seq> tid=<thread> k=v ...
// and changes nothing in the game. Each hook is independent: a missing or ambiguous signature turns off that hook only.
// F3a (ADR-006, QA phase8-h2-E0-qa.md): the same detours also tell the effects layer when a campaign mission is live, and the module
// exposes the HaloScript post of the shell string-command function (still no game-state write by the hooks themselves).
namespace haloap {
    // Called by the worker loop every ~100 ms. Cheap (GetModuleHandle compare) except when halo2.dll appears,
    // changes or every ~2 s (identity + hook-prologue check).
    void H2Tick(PipeClient* pipe);
    // Removes the hooks (when halo2.dll is still the module we hooked). Call before the pipe is freed.
    void UninstallH2Observe();

    // ---- effect items (worker thread; hooks/effects.cpp) -----------------------------------------------------------
    // The shell string-command function and its free list resolved, and halo2.dll is still the module they came from.
    bool H2EngineReady();
    // H2EngineReady() and the free list holds at least h2::kMinFreeNodes nodes (QA E0 M2: a post into an empty list vanishes).
    bool H2CanPost();
    // Posts "HS: <command>" (module pinned, SEH, depth re-checked). false = nothing was posted (not ready, pool low, bad command).
    bool H2PostHaloScript(const char* command);
    // Reads of the game's own state for the effects gate (SEH; false = unreadable).
    bool H2ReadTick(int* tick);
    bool H2TickAnchored();  // the game-tick anchor resolved (no anchor = reverts invisible: timed cells held, QA F3a m3)
    // The cutscene byte [*cinematic var + 10]: 1 = cutscene, 0 = none, -1 = unreadable (not anchored, module changed, fault): callers fail closed.
    // pin = false only on the game thread inside a halo2 detour.
    int H2CutsceneState(bool pin = true);
    bool H2CoopHold();  // true while the game is co-op, and when the globals block cannot be read (QA E0 M3)
}  // namespace haloap
