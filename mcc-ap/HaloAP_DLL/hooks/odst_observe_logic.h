#pragma once
// Pure logic of the Halo 3: ODST observe-only hook set (hooks/odst_observe.cpp): no game memory, no MinHook, no Windows, so
// mcc-ap/tests/test_odst_observe.cpp can run it on fake buffers. The H3 helpers (path tail, change source, death kinds, erase thinning,
// data-array element) are reused as they are: ODST is the same engine family (ADR-007 ODST addendum).
#include "h3_observe_logic.h"

namespace haloap {
namespace odst {

    using h3::SanitizePathTail;
    using h3::ChangeSrc;
    using h3::ClassifyChangeSrc;
    using h3::ChangeSrcName;
    using h3::IsQuit;
    using h3::DeathKind;
    using h3::ClassifyDeath;
    using h3::DeathKindName;
    using h3::DecideWon;
    using h3::WonDecision;
    using h3::EraseLogDue;
    using h3::DataElement;
    using h3::StartKind;
    using h3::ClassifyStart;
    using h3::StartKindName;
    using h3::ShellRepeatDue;
    using h3::SafeChar;
    using h3::SanitizeAscii;

    constexpr const char* kTag = "ODST";  // line prefix: "ODST: ev=<name> n=<u> tid=<u> k=v ..."

    class Msg : public obs::Msg {
    public:
        Msg(const char* ev, uint32_t n, uint32_t tid) : obs::Msg(kTag, ev, n, tid) {}
    };

    // ---- ODST facts (docs/research/odst-base-hooks.md section 5/6) -----------------------------------------------------
    constexpr int kHubMap = 5000;             // h100 Mombasa Streets: options map id
    constexpr uint32_t kHubExitId = 0x4F4;    // game_level_advance(l200) from h100's l150_mission = "Mombasa Streets Complete"
    constexpr uint32_t kBeaconFirst = 0x4ED;  // gp_notify_beacon_found ids 0x4ed..0x4f2 = sc100..sc150
    constexpr uint32_t kBeaconLast = 0x4F2;
    constexpr uint32_t kGpTerminalFirst = 0x4FD;  // audio-log terminals gp_sc1x0_terminal_NN .. gp_l200_terminal_01
    constexpr uint32_t kGpTerminalLast = 0x51A;
    constexpr uint32_t kGpFromMainMenu = 0x6A2;   // gp_h100_from_mainmenu (the mission-select marker)

    // Firefight is game mode 1 on the campaign maps with the survival flag set (QA R1 M2): every ODST gate needs surv == 0.
    // surv < 0 = unreadable: unknown is not "campaign".
    inline bool IsCampaignRun(int surv) { return surv == 0; }

    // Mission completion = game_level_advance (QA R1 M1). `n` is the per-load call count INCLUDING this call (reset at start kind=load):
    // only the first call of a load counts (`once`), only outside Firefight; `hub` = Mombasa Streets Complete (id 0x4f4 inside h100).
    struct AdvanceInfo { uint32_t n; bool once; bool hub; };
    inline AdvanceInfo DecideAdvance(uint32_t callsBefore, int surv, int map, uint32_t id) {
        AdvanceInfo a;
        a.n = callsBefore + 1;
        a.once = a.n == 1 && IsCampaignRun(surv);
        a.hub = map == kHubMap && id == kHubExitId;
        return a;
    }

    inline bool IsBeaconId(uint32_t id) { return id >= kBeaconFirst && id <= kBeaconLast; }
    inline bool IsTerminalId(uint32_t id) { return id >= kGpTerminalFirst && id <= kGpTerminalLast; }

    // ---- send / arm predicates of the lock detours (QA ODST B m1: pure, so the tests cover them) --------------------------------------------
    // Quit-after-complete (D9) arms on the first level_advance of a load in a pool map of a seed that plays ODST (Firefight: once is false).
    inline bool ArmAfterWin(bool poolRow, bool once, bool seedOn) { return poolRow && once && seedOn; }

    // The hub exit as the seed's goal: first call, hub exit id, seed on, load not suppressed, the hub's MISSION_LOAD was sent, the hub is the
    // reported final; then every pool mission must be completed (QA ODST B M2).
    enum class HubGoal { No, Premature, Send };
    inline HubGoal DecideHubGoal(bool hubExit, bool once, bool seedOn, bool suppressed, bool hubRow, bool sentThisMap, bool hubIsFinal, bool allPoolDone) {
        if (!(hubExit && once && seedOn && !suppressed && hubRow && sentThisMap && hubIsFinal)) return HubGoal::No;
        return allPoolDone ? HubGoal::Send : HubGoal::Premature;
    }

    // A beacon check leaves only in the hub, outside Firefight, from an unlocked load that sent its MISSION_LOAD, for an unlocked flashback.
    inline bool BeaconSendDue(bool knownBeacon, int map, bool globalsOk, int surv, bool seedOn, bool suppressed, bool sentThisMap, bool flashbackAllowed) {
        return knownBeacon && map == kHubMap && globalsOk && IsCampaignRun(surv) && seedOn && !suppressed && sentThisMap && flashbackAllowed;
    }

    // gp_bit_set (the store setter) is called about 70 times per load by the init code and by every script gp_boolean_set. A script set
    // (return address == the verified gp_boolean_set call) with value != 0 is always logged; the other callers: the first kGpOtherFirst per
    // load, then every kGpOtherEvery-th (the line carries the running count). val == 0 is never logged (QA R1 m3: only val=1 matters).
    constexpr uint32_t kGpOtherFirst = 8, kGpOtherEvery = 32;
    enum class GpSrc { Script, Other };
    inline GpSrc ClassifyGp(uintptr_t ret, uintptr_t scriptRet) { return scriptRet && ret == scriptRet ? GpSrc::Script : GpSrc::Other; }
    inline const char* GpSrcName(GpSrc s) { return s == GpSrc::Script ? "script" : "other"; }
    // otherCount = the running count of non-script sets INCLUDING this one.
    inline bool GpLogDue(GpSrc src, int val, uint32_t otherCount) {
        if (val == 0) return false;
        if (src == GpSrc::Script) return true;
        return otherCount <= kGpOtherFirst || otherCount % kGpOtherEvery == 0;
    }

    // Segment names (data_mine_set_mission_segment): a C string in the map's script string table, <= 40 chars, sanitised.
    constexpr size_t kSegmentChars = 40;
    inline size_t SanitizeSegment(const char* s, char* out, size_t cap) {
        if (!cap) return 0;
        out[0] = 0;
        if (!s) return 0;
        size_t n = 0;
        while (n < kSegmentChars && n + 1 < cap && s[n]) { out[n] = SafeChar(static_cast<unsigned char>(s[n])); n++; }
        out[n] = 0;
        return n;
    }

    // The gp store words that arrive with the options (opts + 0xF960, 0x80 bytes = 32 dwords): "idx:hex" of the non-zero dwords, at most
    // `maxEntries` of them; returns the number of non-zero dwords in all (a fully zero store prints "-").
    constexpr size_t kGpStoreDwords = 32;
    inline uint32_t FormatStoreWords(const uint32_t* words, size_t count, size_t maxEntries, char* out, size_t cap) {
        if (!cap) return 0;
        out[0] = 0;
        uint32_t nz = 0;
        size_t len = 0;
        for (size_t i = 0; i < count; i++) {
            if (!words[i]) continue;
            nz++;
            if (nz > maxEntries) continue;
            int r = snprintf(out + len, cap - len, "%s%zu:%x", len ? "," : "", i, words[i]);
            if (r < 0 || static_cast<size_t>(r) >= cap - len) { out[len] = 0; break; }
            len += static_cast<size_t>(r);
        }
        if (!len && cap > 1) { out[0] = '-'; out[1] = 0; }
        return nz;
    }

    // Raw dwords of an actor (offsets +0x54..+0x70, eight of them) as hex, comma separated: settles the character / sub-A layout (R).
    constexpr size_t kActorRawDwords = 8;
    inline void FormatRaw(const uint32_t* words, size_t count, char* out, size_t cap) {
        if (!cap) return;
        out[0] = 0;
        size_t len = 0;
        for (size_t i = 0; i < count; i++) {
            int r = snprintf(out + len, cap - len, "%s%x", i ? "," : "", words[i]);
            if (r < 0 || static_cast<size_t>(r) >= cap - len) { out[len] = 0; return; }
            len += static_cast<size_t>(r);
        }
    }

}  // namespace odst
}  // namespace haloap
