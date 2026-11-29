#pragma once
#include "skull_live_logic.h"
#include <cstdint>

namespace haloap {
    // Timed skulls, Halo 2 (ADR-006 6, F3b; docs/research/timed-skulls.md): a 1-byte write into halo2.dll's 35-byte active-skull array.
    // The array address comes from h2_observe.cpp's anchors (the image-relative load inside skull_active_query, pinned by the gate
    // hook-symbols; the names are tied to it by h2-effect-commands). This file owns the start gate and the `Mem` of fx::H2SkullBook.
    // Thread model: the publish / forget calls run on the worker thread inside the observer's Commit / ClearAnchors (before any hook of
    // a module exists / after the last one is gone); the mark / apply calls run on game threads inside the detours (atomics only, no
    // printf); Avail / Read / Write / StartSeen run on the effects thread under its mutex.

    // Commit: the array and module of the halo2.dll the hooks are installed in (0 = not resolved: skull cells are then skipped). The
    // module's identity value is assigned once per module, so a retry pass over the same module keeps the restore records.
    // maskAddr = the saved MCC skull mask (settings blob + 0x48), 0 = not resolved: ownership then rests on the array byte alone.
    void H2SkullPublish(uintptr_t arrayAddr, uintptr_t module, uintptr_t maskAddr);
    // ClearAnchors (unload / replace / re-attach): the identity value goes to 0 FIRST, so no write can pass the identity check from here
    // on (M1), then the start gate is reset. Must run before the hooks of the next module exist (playtest lesson 2026-11-29: an
    // install-time reset that runs after a hook armed the gate disarms it for the whole mission).
    void H2SkullForget();

    // DetourGameStart (post-original): a start happened; campaign = a campaign mission, never the main menu (QA F2b m2). Arms the gate.
    void H2SkullMarkStart(bool campaign);
    // The detours of skull_apply_opts 0x38a00 and SetActiveSkulls 0x523a0 wrap their original in this scope (RAII: the end runs on every way
    // out, F3b QA m2). Only an apply that ends after an armed start makes the gate "seen"; one still in flight holds the gate shut (its
    // skull_reset can show 0), but never longer than fx::kInflightStaleMs.
    struct H2SkullApplyScope {
        H2SkullApplyScope();
        ~H2SkullApplyScope();
        H2SkullApplyScope(const H2SkullApplyScope&) = delete;
        H2SkullApplyScope& operator=(const H2SkullApplyScope&) = delete;
    };

    // For the telemetry lines of the two detours.
    uint64_t H2SkullArmedApplies();

    // The effects.cpp side of fx::H2SkullBook's `Mem` (reads / writes under SEH, the module identity re-checked before a write).
    class H2SkullMem {
    public:
        fx::SkullAvail Avail() const;
        uint64_t Instance() const;  // 0 = no module; a new value for every module
        bool StartSeen() const;     // an apply fired after this campaign start, or the start has settled with none in flight
        bool Read(int index, uint8_t* out) const;
        bool Write(int index, uint8_t value) const;
        bool MaskOwns(int index) const;  // the saved MCC selection contains this skull (fx::H2MaskOwns); false when unreadable / unresolved
    };
}
