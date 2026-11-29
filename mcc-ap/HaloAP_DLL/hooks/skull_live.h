#pragma once
#include "skull_live_logic.h"

namespace haloap {
    // Timed skulls, CE (ADR-006 6, docs/research/timed-skulls.md): a 1-byte write into halo1.dll's active-skull array. The array
    // address and the game-start apply function both come from unique signatures (gate effect-natives); a missing one leaves
    // every `skull:` item answered EFFECT_SKIPPED. The records themselves live in effects.cpp (a fx::SkullBook).

    // halo1.dll loaded: resolve the array, hook the start apply (a post-observer). False = no skull items this session.
    bool InstallSkullLive();
    // halo1.dll going away or being reinstalled. If the SAME module is still mapped (an engine-object reinstall) nothing happens: the hook,
    // the start-apply state and the restore records stay (QA F2b m1/m6) and false is returned. Otherwise the module identity is
    // invalidated (nothing is ever written after this, QA M1), the hook is removed and true is returned: the caller then drops the records.
    bool UninstallSkullLive();

    // The effects.cpp side of fx::SkullBook's `Mem` (all reads / writes under SEH, the module identity re-checked before a write).
    class SkullLiveMem {
    public:
        fx::SkullAvail Avail() const;
        uint64_t Instance() const;      // 0 = not installed; a new value for every install
        bool StartSeen() const;         // the game-start skull apply fired since the last MarkMissionLoad (QA M2)
        bool Read(int index, uint8_t* out) const;
        bool Write(int index, uint8_t value) const;
    };

    // The SEH-guarded single-byte access both games' Mem classes use (CE here, Halo 2 in h2_skull_live.cpp): plain C, false = fault.
    bool SkullReadByte(const volatile uint8_t* p, uint8_t* out);
    bool SkullWriteByte(volatile uint8_t* p, uint8_t value);  // InterlockedExchange8: one byte, cannot tear

    // A mission load begins (DetourBeginMissionLoad): the apply seen so far no longer counts; the next one is this start's, but only
    // when `campaign` (the path is a campaign mission): the main-menu start also runs the apply and is ignored (QA F2b m2).
    void SkullLiveMarkMissionLoad(bool campaign);
}
