#pragma once
// Pure logic of the Halo 2 observe-only hook set (hooks/h2_observe.cpp): no game memory, no MinHook, no Windows,
// so mcc-ap/tests/test_h2_observe.cpp can run it on fake buffers.
#include "module_observer_logic.h"
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace haloap {
namespace h2 {

    constexpr uint32_t kHeaderMagic = 0x68656164;  // 'head' (as the first dword of a cache file header)

    // ---- message building (shared builder, hooks/module_observer_logic.h) -----------------------------------------
    using obs::kMsgMax;
    constexpr const char* kTag = "H2";  // line prefix: "H2: ev=<name> n=<u> tid=<u> k=v ..."

    class Msg : public obs::Msg {
    public:
        Msg(const char* ev, uint32_t n, uint32_t tid) : obs::Msg(kTag, ev, n, tid) {}
    };

    // ---- sanitising -------------------------------------------------------------------------------------------
    inline char SafeChar(unsigned c) { return (c >= 0x21 && c <= 0x7E) ? static_cast<char>(c) : '_'; }

    // Copies at most srcMax chars (stops at NUL) into out[cap], replacing everything outside 0x21..0x7E (space too)
    // with '_'. Returns the length written; out is always terminated.
    inline size_t SanitizeAscii(const char* src, size_t srcMax, char* out, size_t cap) {
        if (!cap) return 0;
        size_t n = 0;
        for (; src && n < srcMax && n + 1 < cap && src[n]; n++) out[n] = SafeChar(static_cast<unsigned char>(src[n]));
        out[n] = 0;
        return n;
    }

    // Last path component of a UTF-16 string (separator '\\' or '/'), sanitised; non-ASCII becomes '_'.
    // maxChars bounds the read (the field is 260 wchar).
    inline size_t SanitizeWidePathTail(const uint16_t* w, size_t maxChars, char* out, size_t cap) {
        if (!cap) return 0;
        out[0] = 0;
        if (!w) return 0;
        size_t len = 0, tail = 0;
        while (len < maxChars && w[len]) {
            if (w[len] == '\\' || w[len] == '/') tail = len + 1;
            len++;
        }
        size_t n = 0;
        for (size_t i = tail; i < len && n + 1 < cap; i++) out[n++] = SafeChar(w[i]);
        out[n] = 0;
        return n;
    }

    // Mission code from the cache header name field (char[32]): 1..31 printable ASCII chars (0x21..0x7E) and a NUL
    // inside the field. Returns false (out = "") if not.
    inline bool ValidCode(const char* name32, char* out /* >= 32 */) {
        out[0] = 0;
        if (!name32) return false;
        size_t n = 0;
        while (n < 32 && name32[n]) {
            auto c = static_cast<unsigned char>(name32[n]);
            if (c < 0x21 || c > 0x7E) return false;
            n++;
        }
        if (n == 0 || n > 31) return false;
        memcpy(out, name32, n);
        out[n] = 0;
        return true;
    }

    // ---- classification ---------------------------------------------------------------------------------------
    // Addresses are absolute return addresses; 0 = "unknown / not resolved".
    enum class StartKind { Load, Reset, Other };
    inline StartKind ClassifyStart(uintptr_t ret, uintptr_t loadRet, uintptr_t resetRet) {
        if (loadRet && ret == loadRet) return StartKind::Load;
        if (resetRet && ret == resetRet) return StartKind::Reset;
        return StartKind::Other;
    }
    inline const char* StartKindName(StartKind k) {
        return k == StartKind::Load ? "load" : k == StartKind::Reset ? "reset" : "other";
    }

    // QA 8.H2.7a M5: actor_died called from inside unit_die = kill, any other call site = erase.
    // killRet == 0 means the unit_die/actor_died link could not be verified: never claim a kill.
    enum class DeathKind { Kill, Erase, Unknown };
    inline DeathKind ClassifyDeath(uintptr_t ret, uintptr_t killRet) {
        if (!killRet) return DeathKind::Unknown;
        return ret == killRet ? DeathKind::Kill : DeathKind::Erase;
    }
    inline const char* DeathKindName(DeathKind k) {
        return k == DeathKind::Kill ? "kill" : k == DeathKind::Erase ? "erase" : "unknown";
    }

    // Skulls (PLAN 8.H2.9b). claim_notify is reached from skull_claim (script path: ret == claimRet) and from the IWHBYD event
    // handler (QA 8.H2.9 M1: any other caller). claimRet == 0 means the skull_claim -> claim_notify link is unverified.
    enum class ClaimPath { Script, Event, Unknown };
    inline ClaimPath ClassifyClaim(uintptr_t ret, uintptr_t claimRet) {
        if (!claimRet) return ClaimPath::Unknown;
        return ret == claimRet ? ClaimPath::Script : ClaimPath::Event;
    }
    inline const char* ClaimPathName(ClaimPath p) {
        return p == ClaimPath::Script ? "notify_script" : p == ClaimPath::Event ? "notify_event" : "notify_unknown";
    }

    // Bit i of the result is set when arr[i] != 0 (the engine's skull-active byte array); count <= 64. Read only.
    inline uint64_t ActiveMask(const uint8_t* arr, int count) {
        uint64_t m = 0;
        for (int i = 0; i < count && i < 64; i++)
            if (arr[i]) m |= (1ULL << i);
        return m;
    }

    // Lifecycle helpers shared with the other observers (hooks/module_observer_logic.h).
    using obs::Reattach;
    using obs::DecideReattach;
    using obs::kShellRepeatEvery;
    using obs::ShellRepeatDue;
    using obs::CallTargets;
    using obs::FindCallSites;

    // ---- data arrays (QA 8.H2.7a m6) --------------------------------------------------------------------------
    // Header: name[32], +0x20 max count, +0x24 element size, +0x2C signature, +0x48 offset of element 0.
    // Element: +0 salt (u16) == handle >> 16. The caller wraps this in SEH when `arr` is game memory.
    constexpr uint32_t kDatumSignature = 0x64407440;
    constexpr size_t kDatumMaxOff = 0x20, kDatumSizeOff = 0x24, kDatumSigOff = 0x2C, kDatumDataOff = 0x48;

    inline const uint8_t* DatumElement(const uint8_t* arr, uint32_t handle, uint32_t elemSize) {
        if (!arr || handle == 0xFFFFFFFFu) return nullptr;
        uint32_t sig, size;
        int32_t maxCount, dataOff;
        memcpy(&sig, arr + kDatumSigOff, 4);
        memcpy(&size, arr + kDatumSizeOff, 4);
        memcpy(&maxCount, arr + kDatumMaxOff, 4);
        memcpy(&dataOff, arr + kDatumDataOff, 4);
        if (sig != kDatumSignature || size != elemSize) return nullptr;
        uint32_t idx = handle & 0xFFFF;
        if (maxCount <= 0 || idx >= static_cast<uint32_t>(maxCount)) return nullptr;
        if (dataOff <= 0 || dataOff > 0x10000000) return nullptr;  // 0 = no data
        const uint8_t* e = arr + dataOff + static_cast<size_t>(idx) * elemSize;
        uint16_t salt;
        memcpy(&salt, e, 2);
        if (salt != (handle >> 16)) return nullptr;
        return e;
    }

    // ---- effect items (F3a; docs/research/h2-effects.md, QA phase8-h2-E0-qa.md) -------------------------------------
    // HaloScript post: shell_string_cmd 0x3ae20 pops a node from a 32-node free list (static, shared with MCC's own shell messages) and
    // returns silently when it is empty. A post therefore needs depth >= kMinFreeNodes (half the pool stays for MCC, QA M2), and the
    // effects layer never posts more than kMaxPostsPerTick lines per worker tick.
    constexpr int kMinFreeNodes = 16;
    constexpr int kMaxPostsPerTick = 2;
    inline bool DepthOk(int depth) { return depth >= kMinFreeNodes; }  // -1 = unreadable: no post
    inline bool PostBudgetLeft(int postedThisTick) { return postedThisTick < kMaxPostsPerTick; }

    // "HS: <cmd>" into buf (cap >= 8). false: no command, too long (the console evaluator takes 0x400 chars) or a character the
    // evaluator would treat specially (';' cuts the line, control characters). out is always terminated.
    constexpr size_t kHsLineMax = 0x400 + 8;
    inline bool FormatHsLine(const char* cmd, char* out, size_t cap) {
        if (!cap) return false;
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

    // Co-op hold (QA M3): every effect is held on both machines while the game is a co-op game; an unreadable game-globals block
    // holds too (fail closed). `sim` (G+0xC) is logged only: its meaning is a hypothesis, so it is never a gate.
    inline bool CoopHold(bool readOk, int coop) { return !readOk || coop != 0; }

    // The 15 campaign cache-header names (data/halo2/missions.json; tests/test_effect_ids_agree.py ties the two). Only these are "in a mission".
    constexpr const char* kCampaignCodes[] = {
        "00a_introduction", "01a_tutorial", "01b_spacestation", "03a_oldmombasa", "03b_newmombasa", "04a_gasgiant", "04b_floodlab",
        "05a_deltaapproach", "05b_deltatowers", "06a_sentinelwalls", "06b_floodzone", "07a_highcharity", "08a_deltacliffs",
        "07b_forerunnership", "08b_deltacontrol" };
    constexpr int kModeCampaign = 1;  // game_options +0 (research h2-base-hooks 1): 1 campaign, 2 multiplayer, 3 main menu
    inline bool IsCampaignCode(const char* code) {
        if (!code) return false;
        for (const char* c : kCampaignCodes) if (strcmp(code, c) == 0) return true;
        return false;
    }
    // game_start finished: is a campaign mission now live? (never the main menu, multiplayer or an unreadable start)
    inline bool IsMissionStart(int mode, const char* code) { return mode == kModeCampaign && IsCampaignCode(code); }

    // Checkpoint revert detector (QA M1): the game time lives in the saved game-state block ("game time globals" is a
    // game_state_malloc allocation, 0x7068d0), so a revert restores an earlier tick. A tick that goes backwards between two worker
    // reads is a revert. Reset at every mission boundary (a new mission also starts at a low tick).
    class TickWatch {
    public:
        void Reset() { m_have = false; }
        bool Update(int tick) {
            const bool back = m_have && tick < m_last;
            m_last = tick;
            m_have = true;
            return back;
        }
    private:
        bool m_have = false;
        int m_last = 0;
    };

}  // namespace h2
}  // namespace haloap
