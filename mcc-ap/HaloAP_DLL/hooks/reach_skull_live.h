#pragma once
#include "skull_live_logic.h"
#include <cstdint>

namespace haloap {
    // Timed skulls, Halo: Reach (8.REACH.FX FX.R2, ADR-006 6; docs/research/reach-effects.md 5): a skull is switched on / off by posting the HaloScript
    // `(if (not (game_is_cooperative)) (skull_enable skull_x true|false))` through the gen3 post channel. The engine's skull mask lives in TLS-resident
    // game globals (G + the mask offset), so the worker thread can neither read nor write it: the mask this file works with is MAINTAINED from what the
    // observer sees on the game thread (reach_observe.cpp): S = the mask right after the original game_start of the running start (everything the player
    // owns: the MCC menu set and the skull lock), and the live mask = S, updated with the "after" value of every skull_enable the engine runs (our own
    // posts and scripted toggles such as Lone Wolf's Iron). Fail closed: a skull is applied only with a verified post channel, an observed start and a
    // readable mask; an owned skull (a bit of S) is never switched on again or off.
    // Thread model: Note* run on game threads (atomics only, no printf); Publish / Forget on the worker thread inside the observer's Commit / ClearAnchors;
    // the Mem methods run on the effects thread under its mutex.

    // Commit: the haloreach.dll the hooks are installed in has everything the skull reads need (TLS index, skull layout verified). The module's identity
    // value is assigned once per module, so a retry pass keeps the records valid.
    void ReachSkullPublish(uintptr_t module);
    // ClearAnchors (unload / replace / re-attach): the identity goes to 0 FIRST (no write passes the identity check from here on), the start state is cleared.
    void ReachSkullForget();
    // DetourStart, after the original game_start returned: S and the live mask. ok = the globals were readable.
    void ReachSkullNoteStart(bool ok, uint64_t mask);
    // DetourSkullEnable, after the original: the live mask after a skull_enable (ok = readable).
    void ReachSkullNoteEnable(bool ok, uint64_t mask);

    // The effects.cpp side of fx::ReachSkullBook's `Mem`.
    class ReachSkullMem {
    public:
        static constexpr bool kPostChannel = true;   // a record-less `:off` posts false for a non-owned skull; a failed post keeps the record (QA M1, m3)
        fx::SkullAvail Avail() const;       // Ready once Publish ran for the live module, else NotYet (never Unsupported: items are held, not skipped)
        uint64_t Instance() const;          // 0 = no module; a new value for every module
        bool StartSeen() const;             // a start of this module was observed and its mask read
        bool Read(int index, uint8_t* out) const;   // bit `index` of the live mask; false when unreadable
        bool Write(int index, uint8_t value) const; // posts the skull_enable line; true = posted (not yet evaluated: the hook's after-value confirms)
        bool MaskOwns(int index) const;     // bit `index` of S: the player's own skull (menu set / skull lock)
    };
}
