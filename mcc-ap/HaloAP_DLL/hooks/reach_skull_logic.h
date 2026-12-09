#pragma once
// Pure logic of the Halo: Reach skull lock and skull-run checks (PLAN 8.REACH.SK4, docs/research/reach-skulls.md 2.3 / 3 / 3b, QA 8.REACH.SK0 M1-M3):
// no game memory, no MinHook, no Windows, so mcc-ap/tests/test_reach_skull.cpp can run every rule on plain values.
//   - the per-game item mask `ReachSkulls` (QA M2): recorded whenever ITEM_RECIVED 96000 + MCC bit arrives, whatever game is loaded, never shared
//     with CE's g_unlockedMask; read on the game thread (atomics);
//   - the force masks of each tier (engine skull ids), the options gate (QA M1: reads game_options, never the game globals) and the run-check rule
//     (skull k counts when its engine bit is set in S & W: on at the start AND still on at the win; QA M3).
// The engine bit of each skull comes from the generated shared/reach_skull_map.h and is H until the observe session (R1/R2): every write is
// fail-safe (validated, read back) and switched by the launcher (reach_skull_force), see reach_observe.cpp.
#include "shared/reach_skull_map.h"
#include "shared/reach_skull_wire.h"

#include <atomic>
#include <cstdint>

namespace haloap {
namespace reachskull {

    enum Tier { kOff = 0, kNonScoring = 1, kAll = 2, kInverted = 3 };
    enum ForceMode { kForceOff = 0, kForceOn = 1, kForceLogOnly = 2 };

    constexpr int kEngineIds = 41;    // engine skull ids 0..40 (research 1.1); a mask with a bit above 40 is not a skull mask
    constexpr int kMaxRunIndices = kReachSkullCount;   // run-check indices 1..14 per win
    constexpr int kMaxMccBit = 37;    // the 14 pool skulls' MCC bits are <= 36 (Tough Luck); ids above are not ours

    inline const ReachSkullRow* ByMccBit(int bit) {
        for (const auto& r : kReachSkulls) if (r.mccBit == bit) return &r;
        return nullptr;
    }
    inline const ReachSkullRow* ByEngine(int id) {
        for (const auto& r : kReachSkulls) if (r.engine == id) return &r;
        return nullptr;
    }
    inline const ReachSkullRow* ByIndex(int index) {
        for (const auto& r : kReachSkulls) if (r.index == index) return &r;
        return nullptr;
    }
    // ITEM_RECIVED id -> MCC bit, -1 when it is not a Reach skull item (a pool skull's id only: Boots Off The Ground and unknown bits are not items).
    inline int ItemToMccBit(int64_t itemId) {
        const int64_t bit = itemId - kReachSkullItemBase;
        return bit >= 0 && bit <= kMaxMccBit && ByMccBit(static_cast<int>(bit)) ? static_cast<int>(bit) : -1;
    }

    // What the launcher said and what has been received. All members atomic: the pipe thread writes, the game thread reads (QA m7).
    class ReachSkulls {
    public:
        void AddItem(int mccBit) { m_items.fetch_or(1ull << mccBit); }
        uint64_t Items() const { return m_items.load(); }
        void SetSeed(int tier, int runMode) {
            m_runMode.store(runMode);
            m_tier.store(tier);
            m_reported.store(true);
        }
        void SetSwitch(int force, int runs) { m_force.store(force); m_runs.store(runs); }
        bool Reported() const { return m_reported.load(); }
        int Tier() const { return m_tier.load(); }
        int RunMode() const { return m_runMode.load(); }
        int Force() const { return m_force.load(); }
        bool RunChecksOn() const { return m_reported.load() && m_runMode.load() != 0 && m_runs.load() != 0; }
        // The seed changed under a running game (the launcher reports Reach off): nothing is forced or checked until it reports again.
        void Clear() { m_reported.store(false); m_tier.store(0); m_runMode.store(0); }

    private:
        std::atomic<uint64_t> m_items{ 0 };
        std::atomic<int> m_tier{ 0 }, m_runMode{ 0 }, m_force{ kForceOn }, m_runs{ 1 };
        std::atomic<bool> m_reported{ false };
    };

    // The skulls a tier locks (engine-id masks): `on` = forced ON, `off` = forced OFF, each minus the skulls whose item was received (an item lifts that
    // skull's lock: the player's own menu choice stands). non_scoring: the four 1.00x skulls off; all: scoring on + 1.00x off; inverted: all 14 off.
    struct ForceMasks { uint64_t on = 0, off = 0; };
    inline ForceMasks MasksFor(int tier, uint64_t itemsMcc) {
        ForceMasks m;
        if (tier < kNonScoring || tier > kInverted) return m;
        for (const auto& r : kReachSkulls) {
            if (itemsMcc & (1ull << r.mccBit)) continue;
            const uint64_t bit = 1ull << r.engine;
            if (tier == kInverted || !r.scoring) m.off |= bit;
            else if (tier == kAll) m.on |= bit;
        }
        return m;
    }
    inline uint64_t Apply(uint64_t cur, const ForceMasks& m) { return (cur | m.on) & ~m.off; }
    // A skull set only ever carries engine ids 0..40; anything above means the field is not what we think it is (R1 wrong): do not write.
    inline bool PlausibleMask(uint64_t m) { return (m >> kEngineIds) == 0; }

    // The options gate (QA M1): read from the `game_options` the load is about to start, never from the globals G (which still hold the previous
    // game before the original game_start runs). A pool campaign mission (Noble Actual, Credits and Lone Wolf are always open and never forced),
    // mode 1, campaign id 1, game type 3 (opts + 0x14D8, becomes G + 0x14E8 through the memcpy). Any miss = options untouched.
    struct OptsGate { bool readable; int mode; int camp; bool poolMap; int gtype; };
    constexpr int kModeCampaign = 1, kCampaign = 1, kGTypeCampaign = 3;
    inline bool GateOpen(const OptsGate& g) {
        return g.readable && g.mode == kModeCampaign && g.camp == kCampaign && g.poolMap && g.gtype == kGTypeCampaign;
    }

    enum class ForceStatus { NotAttempted, Written, LogOnly, Unreadable, Implausible, LayoutUnverified, WriteFailed, NotReported };
    inline const char* ForceStatusName(ForceStatus s) {
        switch (s) {
        case ForceStatus::NotAttempted: return "none";
        case ForceStatus::Written: return "written";
        case ForceStatus::LogOnly: return "logonly";
        case ForceStatus::Unreadable: return "unreadable";
        case ForceStatus::Implausible: return "implausible";
        case ForceStatus::LayoutUnverified: return "layout";
        case ForceStatus::WriteFailed: return "writefail";
        case ForceStatus::NotReported: return "unreported";
        }
        return "?";
    }

    // What to do for one start, before any memory is touched. `mask` / `readOk` = the menu's u64 at options+0x1D8. Returns the status to act on:
    // Written = the caller may write `*out`; LogOnly = compute and log; everything else = leave the options alone (and log why).
    inline ForceStatus Decide(const ReachSkulls& st, bool layoutOk, const OptsGate& gate, bool readOk, uint64_t mask, uint64_t* out) {
        if (!GateOpen(gate)) return ForceStatus::NotAttempted;
        const int force = st.Force();   // read ONCE (QA m7): the launcher's switch may arrive between two reads, which must never turn mode 2 into a write
        if (force == kForceOff) return ForceStatus::NotAttempted;
        if (!st.Reported()) return ForceStatus::NotReported;
        const int tier = st.Tier();
        if (tier < kNonScoring || tier > kInverted) return ForceStatus::NotAttempted;
        if (!layoutOk) return ForceStatus::LayoutUnverified;
        if (!readOk) return ForceStatus::Unreadable;
        if (!PlausibleMask(mask)) return ForceStatus::Implausible;
        *out = Apply(mask, MasksFor(tier, st.Items()));
        return force == kForceLogOnly ? ForceStatus::LogOnly : ForceStatus::Written;
    }

    // QA m1: run indices out of logic. When the lock did NOT write this start (`lockWrote` false) and the tier locks skulls off, a skull that the tier locks off
    // without its item may still be on by the player's own menu choice: its check needs the item, so it is dropped. A written lock, or a tier that locks nothing, keeps all.
    // `idx[0..n)` is compacted in place; returns the new count.
    inline int FilterRunIndices(int tier, uint64_t itemsMcc, bool lockWrote, int* idx, int n) {
        if (lockWrote || tier < kNonScoring || tier > kInverted) return n;
        const uint64_t off = MasksFor(tier, itemsMcc).off;
        int w = 0;
        for (int i = 0; i < n; i++) {
            const ReachSkullRow* r = ByIndex(idx[i]);
            if (r && !(off & (1ull << r->engine))) idx[w++] = idx[i];
        }
        return w;
    }

    // The run-check rule (3b): skull k counts when its engine bit is set in S & W (on at the start AND still on at the win). Writes the run-check indices
    // (1..14, ascending) into out[kReachSkullCount] and returns how many.
    inline int RunIndices(uint64_t start, uint64_t win, int* out) {
        int n = 0;
        const uint64_t both = start & win;
        for (int i = 1; i <= kReachSkullCount; i++) {
            const ReachSkullRow* r = ByIndex(i);
            if (r && (both & (1ull << r->engine))) out[n++] = i;
        }
        return n;
    }

}  // namespace reachskull
}  // namespace haloap
