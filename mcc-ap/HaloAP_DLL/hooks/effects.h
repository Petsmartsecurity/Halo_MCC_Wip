#pragma once
#include "../pipe_client.h"

namespace haloap {
    // CE effect items (ADR-005, phase A: HaloScript string channel only, no new hook).
    //
    // PostHaloScript (shell_level_load.cpp) posts "HS: <cmd>" through the engine object's vtable slot 9 ORIGINAL function.
    // Thread: the push is a lock-free SList push and the string is evaluated by the engine's own frame pump
    // (docs/research/item-effects.md 1.1, "thread" row), so the worker thread may post.

    // Pipe thread: "EFFECT: <id> <index>" from the launcher. Queues it (duplicates are ignored) or answers
    // "EFFECT_SKIPPED: <id> <index>" when it can never apply (unknown id / queue full) so the launcher stops re-sending it.
    void EffectsOnMessage(PipeClient* pipe, const std::string& message);

    // Worker thread, every 100 ms: applies what the gate allows, expires timed effects.
    void EffectsTick(PipeClient* pipe);

    // Mission state as the effects see it: true when a mission load starts (also restarts the settle clock), false at
    // teardown / mission complete / quit / halo1 unload. The skull hook's flag is not used: shell message 0x1 clears it
    // and it is unknown whether MCC also sends 0x1 on a plain unpause.
    void EffectsSetInMission(bool inMission);

    // Lock-free: a CE mission is live (the unit_death detour asks it for DeathLink).
    bool EffectsCeLive();
    // Lock-free: a Halo 2 campaign mission is live (the unit_die detour asks it for DeathLink).
    bool EffectsH2Live();

    // halo1.dll is being unloaded or reloaded: forget the timed-skull restore records and write nothing (QA M1).
    void EffectsOnHalo1Gone();

    // ---- Halo 2 (F3a, ADR-006 3/7; the H2 detours in h2_observe.cpp call these) ------------------------------------------------
    // A campaign mission is live (true; `mapCode` = its cache-header name) or nothing is (false: complete, teardown, main menu, multiplayer).
    // Starts the settle clock like a CE mission load. Takes the effects lock, so a post in flight finishes first and none starts after.
    void EffectsSetH2InMission(bool inMission, const char* mapCode);
    // Shell message 3 (revert to checkpoint) or 4 (restart) was seen: the undo of the H2 timed effects is re-posted (QA E0 M1). Lock-free.
    void EffectsOnH2Revert();
    // halo2.dll is gone or replaced (the observer forgot it): the H2 mission flag and the revert / tick state are cleared. Posts nothing.
    void EffectsOnH2Gone();
}
