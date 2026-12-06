#pragma once
// Pure logic of the gen3 HaloScript post channel (ADR-008 DL5, docs/research/deathlink-all-games.md 1.4): Halo 3, Halo 3: ODST and
// Halo: Reach. No game memory, no Windows, so mcc-ap/tests/test_gen3_post.cpp can run it on fake values.
//
// The channel: the engine object's vtable slot 9 is the engine's generic "post a string to the frame pump" function (V: halo3.dll 0xbf68 and
// halo3odst.dll 0xc61c are byte-identical, Reach's is 0x10008 and does the same job). A string "HS: <line>" posted through it is evaluated
// by the engine's own console pump on the game thread, exactly as CE's PostHaloScript does with CE's slot 9 (shell_level_load.cpp). The
// slot is NOT hooked in gen3 (the observers hook slot 3, the shell), so vtable[9] is the original and nothing can recurse.
//
// Safety shape (fail closed): the engine object comes from the observers' slot-3 detour; before a post its vtable[9] must equal the address
// of the anchor signature found in the live module (unique match), and the module must still be the one the engine was seen in.
#include <cstddef>
#include <cstdint>

namespace haloap {
namespace gen3post {

    enum class Game { H3 = 0, Odst = 1, Reach = 2 };
    constexpr int kGameCount = 3;

    constexpr size_t kSlot = 9;                     // vtable index of the string push
    constexpr size_t kSlotOffset = kSlot * 8;       // = 0x48

    struct Spec {
        const char* dll;        // module name
        uint32_t vtableRva;     // the engine object's vtable in the module (V; tests/test_gen3_post.py checks slot 9 points at the anchor)
        uint32_t anchorRva;     // the slot-9 function
        const char* anchor;     // its signature: unique in the module (tests/test_gen3_post.py)
    };

    // H3 and ODST share one body (the same 0x440 / 0x430 SList offsets); Reach's differs (0xC40 / 0xC30, aligned alloc).
    constexpr const char* kH3OdstAnchor =
        "48 89 5C 24 08 48 89 74 24 10 57 48 83 EC 20 48 8B F9 48 8B F2 48 81 C1 40 04 00 00 FF 15 ? ? ? ? 48 8B D8 48 85 C0 74 ? "
        "83 48 08 FF 48 8B CE C6 40 0C 01 FF 15 ? ? ? ? 48 8D 8F 30 04 00 00 48 8B D3 48 89 43 10";
    constexpr const char* kReachAnchor =
        "48 85 D2 0F 84 ? ? ? ? 48 8B C4 48 89 58 08 48 89 68 10 48 89 70 18 48 89 78 20 41 56 48 83 EC 20 80 3A 00 48 8B EA 4C 8B F1 "
        "74 ? 48 81 C1 40 0C 00 00 FF 15 ? ? ? ? 48 8B F0";

    constexpr Spec kSpecs[kGameCount] = {
        { "halo3.dll",     0x761b40, 0x0bf68, kH3OdstAnchor },
        { "halo3odst.dll", 0x7b5c50, 0x0c61c, kH3OdstAnchor },
        { "haloreach.dll", 0x985e70, 0x10008, kReachAnchor },
    };
    constexpr const Spec& SpecOf(Game g) { return kSpecs[static_cast<int>(g)]; }

    // "HS: <cmd>" into out (cap >= 8), same rules as the H2 / CE channels: non-empty, printable ASCII only, no ';' (it would cut the line),
    // the console evaluator takes at most 0x400 characters. out is always terminated, empty on false.
    constexpr size_t kLineMax = 0x400 + 8;
    inline bool FormatLine(const char* cmd, char* out, size_t cap) {
        if (!out || !cap) return false;
        out[0] = 0;
        if (!cmd || !cmd[0] || cap < 8) return false;
        size_t n = 0;
        out[n++] = 'H'; out[n++] = 'S'; out[n++] = ':'; out[n++] = ' ';
        for (const char* c = cmd; *c; c++) {
            const unsigned char u = static_cast<unsigned char>(*c);
            if (u < 0x20 || u > 0x7E || u == ';' || n + 5 >= cap || n >= 4 + 0x400) { out[0] = 0; return false; }
            out[n++] = *c;
        }
        out[n] = 0;
        return true;
    }

    // Why a post is refused (the first failing check wins; Ok = the call may be made).
    enum class Verdict { Ok, NoEngine, ModuleChanged, NoAnchor, NoVtable, SlotMismatch };
    inline const char* VerdictName(Verdict v) {
        switch (v) {
        case Verdict::Ok: return "ok";
        case Verdict::NoEngine: return "no_engine";
        case Verdict::ModuleChanged: return "module_changed";
        case Verdict::NoAnchor: return "no_anchor";
        case Verdict::NoVtable: return "no_vtable";
        case Verdict::SlotMismatch: return "slot_mismatch";
        }
        return "unknown";
    }

    // engine: the object the observer's slot-3 detour saw (0 = none yet). seenIn / liveModule: the module base the engine was seen in and the base
    // of the module loaded now (they must be equal and non-zero). anchorAddr: the unique match of the signature in the live module (0 = not
    // found / ambiguous). vtable / slot: the engine's vtable pointer and its slot-9 entry as read under SEH (0 = unreadable).
    inline Verdict Check(uintptr_t engine, uintptr_t seenIn, uintptr_t liveModule, uintptr_t anchorAddr, uintptr_t vtable, uintptr_t slot) {
        if (!engine) return Verdict::NoEngine;
        if (!liveModule || seenIn != liveModule) return Verdict::ModuleChanged;
        if (!anchorAddr) return Verdict::NoAnchor;
        if (!vtable) return Verdict::NoVtable;
        if (slot != anchorAddr) return Verdict::SlotMismatch;
        return Verdict::Ok;
    }

    // The anchor is looked up once per module instance (a scan of the executable sections): remembers the answer for a module base, a different
    // base asks again. A failed lookup is remembered too (0), so a missing anchor does not rescan on every tick.
    class AnchorCache {
    public:
        bool Need(uintptr_t moduleBase) const { return !m_done || m_base != moduleBase; }
        void Set(uintptr_t moduleBase, uintptr_t addr) { m_done = true; m_base = moduleBase; m_addr = addr; }
        uintptr_t Addr(uintptr_t moduleBase) const { return m_done && m_base == moduleBase ? m_addr : 0; }
        void Reset() { m_done = false; m_base = 0; m_addr = 0; }
    private:
        bool m_done = false;
        uintptr_t m_base = 0, m_addr = 0;
    };

}  // namespace gen3post
}  // namespace haloap
