#pragma once
// Pure logic of DeathLink in the game (ADR-008). No game memory, no Windows, no clock of its own (the caller passes `nowMs`), so
// mcc-ap/tests/test_deathlink_logic.cpp can drive it with a fake clock.
//
//  - State: the received side. ONE pending kill (a further DeathLink while one is pending, in cooldown or while the player is dead is
//    dropped); gates decide when the kill is posted; held at most kTtlMs from receipt, then dropped; outside a mission dropped at once.
//    NOT thread-safe: deathlink.cpp locks it (a leaf mutex).
//  - EchoToken: lock-free (the unit_death detour runs on the game thread and must not block). Armed for kArmMs after a kill post: the
//    next player death inside the window is the one we caused, consumed and never reported.
//  - DecideSend: the send side's rules for a unit death of the local player (the table in docs/research/deathlink.md section 2.1).
#include <atomic>
#include <cstdint>
#include <optional>
#include <string_view>

namespace haloap {
namespace dl {

    constexpr uint64_t kTtlMs = 10000;       // a received DeathLink is held at most this long from receipt
    constexpr uint64_t kCooldownMs = 5000;   // after a kill post or a player death: no new kill, no new report
    constexpr uint64_t kArmMs = 5000;        // the echo window after a kill post
    constexpr uint64_t kRetryMs = 2000;      // after a failed post
    constexpr uint64_t kSettleMs = 8000;     // after a mission load (same as fx::kSettleMs)
    constexpr uint64_t kDeadWindowMs = 5000; // a Bounce this soon after the player died: "already dead"

    // The one line the console evaluates on the game thread: kills only a player with health > 0 (so alive / unit exists is decided
    // there, not by a worker-thread read). Every name is re-checked against halo1.dll by the `effect-commands` gate.
    constexpr const char* kCeKillLine =
        "(if (> (unit_get_health (unit (list_get (players) 0))) 0) (unit_kill (unit (list_get (players) 0))))";

    // launcher -> DLL "DEATHLINK: <seq>": seq in [1, 999999999], plain decimal, nothing else.
    inline std::optional<uint32_t> ParseMessage(std::string_view m) {
        constexpr std::string_view p = "DEATHLINK: ";
        if (m.substr(0, p.size()) != p) return std::nullopt;
        m.remove_prefix(p.size());
        if (m.empty() || m.size() > 9) return std::nullopt;
        uint32_t v = 0;
        for (char c : m) {
            if (c < '0' || c > '9') return std::nullopt;
            v = v * 10 + static_cast<uint32_t>(c - '0');
        }
        if (v == 0) return std::nullopt;
        return v;
    }

    enum class LiveGame { None, Ce, Other };  // None = no mission live (menu, between missions); Other = H2 / H3 (no DeathLink yet)

    struct TickIn {
        LiveGame game = LiveGame::None;
        bool canPost = false;       // the engine can take a HaloScript post
        int cutscene = -1;          // 1 = cutscene, 0 = none, -1 = unreadable (held, fail closed)
        bool invulnerable = false;  // an Invulnerable timer is running
        bool coopHold = false;
        uint64_t lastPlayerDeathMs = 0;  // when the local player last died (0 = never): a kill held across a death is dropped
    };

    enum class Act { None, Post, Drop };
    struct Event {
        Act act = Act::None;
        uint32_t seq = 0;
        const char* reason = "";    // Drop: why; None with a seq: the gate that holds it
    };

    enum class Receive { Accepted, Pending, Cooldown, Dead };

    class State {
    public:
        // `lastPlayerDeathMs` = when the local player last died (0 = never).
        Receive OnReceive(uint32_t seq, uint64_t now, uint64_t lastPlayerDeathMs) {
            if (m_has) return Receive::Pending;
            if (m_haveCooldown && now < m_cooldownUntil) return Receive::Cooldown;
            if (lastPlayerDeathMs && now >= lastPlayerDeathMs && now - lastPlayerDeathMs < kDeadWindowMs) return Receive::Dead;
            m_has = true;
            m_seq = seq;
            m_receivedMs = now;
            m_retryAt = 0;
            return Receive::Accepted;
        }

        void OnMissionLoad(uint64_t now) { m_enteredMs = now; m_wasLive = true; }  // the load hook made the mission live at this moment

        bool HasPending() const { return m_has; }

        // Call every tick. Post: the caller posts kCeKillLine, then calls OnPosted or OnPostFailed. Drop: the pending kill is gone.
        // None with a seq: held (reason = the gate).
        Event Poll(uint64_t now, const TickIn& in) {
            const bool live = in.game != LiveGame::None;
            if (live && !m_wasLive) m_enteredMs = now;
            m_wasLive = live;
            if (!m_has) return {};
            if (in.game == LiveGame::None) return Drop("not_in_mission");
            if (in.game == LiveGame::Other) return Drop("game");
            if (now - m_receivedMs > kTtlMs) return Drop("ttl");
            // the player died after the Bounce arrived (naturally, or a revert since): the kill is moot and must not hit the revived player
            if (in.lastPlayerDeathMs > m_receivedMs) return Drop("died");
            if (now < m_retryAt) return { Act::None, m_seq, "retry" };
            if (now - m_enteredMs < kSettleMs) return { Act::None, m_seq, "settle" };
            if (!in.canPost) return { Act::None, m_seq, "engine" };
            if (in.cutscene != 0) return { Act::None, m_seq, in.cutscene < 0 ? "cutscene_unreadable" : "cutscene" };
            if (in.invulnerable) return { Act::None, m_seq, "invulnerable" };
            if (in.coopHold) return { Act::None, m_seq, "coop" };
            return { Act::Post, m_seq, "" };
        }

        // The post succeeded: fire-once. Returns the seq (the caller arms the echo token for it).
        uint32_t OnPosted(uint64_t now) {
            const uint32_t s = m_seq;
            m_has = false;
            m_haveCooldown = true;
            m_cooldownUntil = now + kCooldownMs;
            return s;
        }

        void OnPostFailed(uint64_t now) { m_retryAt = now + kRetryMs; }

    private:
        Event Drop(const char* why) {
            const uint32_t s = m_seq;
            m_has = false;
            return { Act::Drop, s, why };
        }
        bool m_has = false;
        uint32_t m_seq = 0;
        uint64_t m_receivedMs = 0, m_retryAt = 0, m_enteredMs = 0, m_cooldownUntil = 0;
        bool m_haveCooldown = false, m_wasLive = false;
    };

    // Armed by the worker when it posts the kill; consumed by the unit_death detour; expired by the worker. All lock-free.
    class EchoToken {
    public:
        void Arm(uint32_t seq, uint64_t now) {
            m_seq.store(seq, std::memory_order_relaxed);
            m_until.store(now + kArmMs, std::memory_order_release);
        }
        // Game thread: this player death is the echo of our kill? Only a death with the scripted-kill flag (`ekf & 0x20`, which our
        // `unit_kill` sets) can be: a real death inside the window is NOT swallowed (it stays armed and is reported). Returns the seq
        // (and clears the arm) or 0.
        uint32_t Consume(uint64_t now, uint32_t ekf) {
            if (ekf == 0xFF || !(ekf & 0x20)) return 0;
            uint64_t u = m_until.load(std::memory_order_acquire);
            if (u == 0 || now > u) return 0;
            if (!m_until.compare_exchange_strong(u, 0, std::memory_order_acq_rel)) return 0;
            return m_seq.load(std::memory_order_relaxed);
        }
        // Worker: the window ended with no death. Returns the seq once ("kill not observed"), else 0.
        uint32_t Expire(uint64_t now) {
            uint64_t u = m_until.load(std::memory_order_acquire);
            if (u == 0 || now <= u) return 0;
            if (!m_until.compare_exchange_strong(u, 0, std::memory_order_acq_rel)) return 0;
            return m_seq.load(std::memory_order_relaxed);
        }
        bool Armed() const { return m_until.load(std::memory_order_acquire) != 0; }
        void Clear() { m_until.store(0, std::memory_order_release); }
    private:
        std::atomic<uint64_t> m_until{ 0 };
        std::atomic<uint32_t> m_seq{ 0 };
    };

    // ---- send side ---------------------------------------------------------------------------------------------------------
    struct DeathSeen {
        bool isPlayer = false;     // the unit is player 0's unit
        bool feign = false;        // unit_death's feign flag: not a death
        bool inErase = false;      // inside actor_erase: a removal
        bool inMission = false;    // a CE mission is live
        int cutscene = -1;         // 1 / 0 / -1 unreadable (unreadable: not sent, fail closed)
        uint32_t ekf = 0xFF;       // obj+0xF6 & 0x60; 0xFF = unreadable
        uint64_t now = 0;
        uint64_t lastSentMs = 0;   // 0 = none yet
    };
    enum class SendRule { Send, NotPlayer, Feign, Erase, NotInMission, Cutscene, Scripted, Cooldown };

    // Order matters only for the log text. 0x20 = `unit_kill` (a mission script, and our own DeathLink kill); 0x40 is sent (QA m1).
    inline SendRule DecideSend(const DeathSeen& d) {
        if (!d.isPlayer) return SendRule::NotPlayer;
        if (d.feign) return SendRule::Feign;
        if (d.inErase) return SendRule::Erase;
        if (!d.inMission) return SendRule::NotInMission;
        if (d.cutscene != 0) return SendRule::Cutscene;
        if (d.ekf != 0xFF && (d.ekf & 0x20)) return SendRule::Scripted;
        if (d.lastSentMs && d.now >= d.lastSentMs && d.now - d.lastSentMs < kCooldownMs) return SendRule::Cooldown;
        return SendRule::Send;
    }

    inline const char* SendRuleName(SendRule r) {
        switch (r) {
        case SendRule::Send: return "send";
        case SendRule::NotPlayer: return "not_player";
        case SendRule::Feign: return "feign";
        case SendRule::Erase: return "erase";
        case SendRule::NotInMission: return "not_in_mission";
        case SendRule::Cutscene: return "cutscene";
        case SendRule::Scripted: return "scripted";
        case SendRule::Cooldown: return "cooldown";
        }
        return "unknown";
    }

}  // namespace dl
}  // namespace haloap
