#pragma once
// Pure logic of the Halo: Reach observe-only hook set (hooks/reach_observe.cpp): no game memory, no MinHook, no Windows, so
// mcc-ap/tests/test_reach_observe.cpp can run it on fake buffers. The H3/ODST helpers (path tail, change source, death kinds, erase
// thinning, data-array element, segment / raw-dword formatting) are reused as they are (same engine family, ADR-007).
#include "odst_observe_logic.h"
#include <atomic>

namespace haloap {
namespace reach {

    using odst::SanitizePathTail;
    using odst::ChangeSrc;
    using odst::ClassifyChangeSrc;
    using odst::ChangeSrcName;
    using odst::DeathKind;
    using odst::ClassifyDeath;
    using odst::DeathKindName;
    using odst::DecideWon;
    using odst::WonDecision;
    using odst::EraseLogDue;
    using odst::DataElement;
    using odst::StartKind;
    using odst::ClassifyStart;
    using odst::StartKindName;
    using odst::ShellRepeatDue;
    using odst::SafeChar;
    using odst::SanitizeAscii;
    using odst::SanitizeSegment;
    using odst::kSegmentChars;
    using odst::FormatRaw;
    using odst::kActorRawDwords;

    constexpr const char* kTag = "REACH";  // line prefix: "REACH: ev=<name> n=<u> tid=<u> k=v ..."

    class Msg : public obs::Msg {
    public:
        Msg(const char* ev, uint32_t n, uint32_t tid) : obs::Msg(kTag, ev, n, tid) {}
    };

    // ---- Reach facts (docs/research/reach-base-hooks.md sections 1.5 / 2 / 5) -----------------------------------------------
    // The primary Firefight gate: the 12 campaign map ids (LegacyMapId, data/reach/missions.json). Firefight and Lone Wolf-style
    // extras live in separate map files with ids 7000+ (QA R1 m3), so this set is the exact "campaign" test.
    constexpr int kCampaignMaps[] = { 5005, 5010, 5020, 5030, 5035, 5045, 5050, 5052, 5060, 5070, 5075, 5080 };
    constexpr int kLoneWolfMap = 5080;   // m70_bonus (data/reach/missions.json legacy_map_id): a campaign-gate map; DeathLink holds its deaths (QA M3)
    constexpr int kGModeCampaign = 1;  // G[0x10] == 1
    constexpr int kGTypeCampaign = 3;  // *(int*)(G+0x14e8): 3 campaign (never `!= 4`: 4 = survival is H until a Firefight start is logged)

    inline bool IsCampaignMapId(int id) {
        for (int m : kCampaignMaps) if (m == id) return true;
        return false;
    }

    // Every arm / lock / check of the later steps needs this; the observe build only logs both halves. Unreadable (negative
    // sentinel) values are never "campaign". `optsMap` = options +0x40 (G+0x50), `scnMap` = scenario tag +0x10.
    struct RunGate { bool map; bool gtype; bool mode; bool ok() const { return map && gtype && mode; } };
    inline RunGate DecideGate(int optsMap, int scnMap, int gtype, int mode) {
        RunGate g;
        g.map = IsCampaignMapId(optsMap) && IsCampaignMapId(scnMap);
        g.gtype = gtype == kGTypeCampaign;
        g.mode = mode == kGModeCampaign;
        return g;
    }

    // The hooked function is the game_won script EVALUATE (0x1b0810), reached only through the HS function table, so every call is the
    // script path (the impl 0x59330 has five direct callers and is no longer hooked: its callers keep live values in R10, crash audit
    // F1/F2). The forced game-end handler, the net sync, the packet handler and the MP ending call the impl directly and are not seen.
    // `linkVerified` = the evaluate's call to the impl was verified at attach (0 = not verified: nothing is claimed as script).
    enum class WonSrc { Script, Other };
    inline WonSrc ClassifyWonSrc(bool linkVerified) { return linkVerified ? WonSrc::Script : WonSrc::Other; }
    inline const char* WonSrcName(WonSrc s) { return s == WonSrc::Script ? "script" : "other"; }
    // `was` = G[0x1eab8] read BEFORE the call (the impl is a no-op when it is set); < 0 = unreadable.
    // counts = the one call a later check would send: first, from the script path, on a campaign run.
    struct Completion { bool first; bool counts; };
    inline Completion DecideCompletion(int was, WonSrc src, const RunGate& gate) {
        Completion c;
        c.first = was == 0;
        c.counts = c.first && src == WonSrc::Script && gate.ok();
        return c;
    }

    // Chapter titles: the evaluate 0x1b45b4 runs at least twice per chapter card (the second pass passes string id 0), and a pass with
    // an unresolved argument leaves the store stale (changed=0). A chapter is due when the store changed to a non-zero id.
    inline bool ChapterChanged(bool preOk, uint32_t pre, bool postOk, uint32_t post) { return preOk && postOk && post != pre && post != 0; }

    // Once per (load, map, sid): a fixed set of recent keys, reset at every fresh load. Game-thread insert, worker-thread clear.
    class ChapterSet {
    public:
        static constexpr int kCap = 64;
        // true = this (map, sid) is new in this load (and is now remembered). A full set reports true (never hides a chapter).
        bool Insert(int map, uint32_t sid) {
            const uint64_t key = kUsed | (static_cast<uint64_t>(static_cast<uint32_t>(map)) << 32) | sid;
            for (int i = 0; i < kCap; i++) {
                uint64_t cur = m_keys[i].load(std::memory_order_relaxed);
                if (cur == key) return false;
                if (cur == 0 && m_keys[i].compare_exchange_strong(cur, key, std::memory_order_relaxed)) return true;
                if (cur == key) return false;  // another thread inserted the same key into this slot first
            }
            return true;
        }
        void Clear() { for (auto& k : m_keys) k.store(0, std::memory_order_relaxed); }
        int Count() const { int n = 0; for (const auto& k : m_keys) if (k.load(std::memory_order_relaxed)) n++; return n; }
    private:
        static constexpr uint64_t kUsed = 1ull << 63;  // map ids are small, so bit 63 marks a used slot (0 = empty)
        std::atomic<uint64_t> m_keys[kCap] = {};
    };

    // game_options.mode 4 = the MCC menu (V, research 2): a NULL options pointer or mode 4 makes change_immediate return to the menu.
    constexpr int kModeMenu = 4;
    inline bool IsQuit(bool optsNull, int mode) { return optsNull || mode == kModeMenu; }

    // Same for a u64 skull mask (SK2 telemetry): the hex value, or "-" when unreadable.
    inline void FormatU64(bool ok, uint64_t v, char* out, size_t cap) {
        if (!cap) return;
        if (ok) snprintf(out, cap, "%llx", static_cast<unsigned long long>(v));
        else snprintf(out, cap, "-");
    }

    // "k=v" helper for a u32 that may be unreadable: prints the hex value, or "-".
    inline void FormatU32(bool ok, uint32_t v, char* out, size_t cap) {
        if (!cap) return;
        if (ok) snprintf(out, cap, "%x", v);
        else snprintf(out, cap, "-");
    }

}  // namespace reach
}  // namespace haloap
