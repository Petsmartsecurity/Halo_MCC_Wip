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

    // The two kill lines. CE keeps its shipped line (CE has no co-op test: the DLL's own H2-style hold is not needed there). Halo 2, Halo 3,
    // ODST and Reach (ADR-008 DL5) use the same self-checking shape plus a co-op test, so a two-player game never runs the kill (held in-line,
    // on the game thread, in every game). Every name is re-checked per game against that game's script table by the `deathlink-commands` gate
    // (tools/shared/check_deathlink_commands.py), which also pins the shape: unit_kill only behind the health check.
    constexpr const char* kGenKillLine =
        "(if (and (not (game_is_cooperative)) (> (unit_get_health (unit (list_get (players) 0))) 0)) (unit_kill (unit (list_get (players) 0))))";

    // None = no mission live (menu, between missions). One id per supported game: the pipe token, the kill line, the scripted-kill mask and
    // whether a received kill has a path into that game's engine all hang off it.
    enum class LiveGame { None, Ce, H2, H3, Odst, Reach };
    constexpr int kGameCount = 6;   // the enum's size (array bound for per-game state)

    constexpr const char* GameToken(LiveGame g) {   // the pipe token of DEATH: / DEATHLINK_CAPS: ("" = None)
        switch (g) {
        case LiveGame::Ce: return "ce";
        case LiveGame::H2: return "h2";
        case LiveGame::H3: return "h3";
        case LiveGame::Odst: return "odst";
        case LiveGame::Reach: return "reach";
        case LiveGame::None: break;
        }
        return "";
    }

    // Does a received kill have a way into this game's engine? Flip a game to true in the step that builds its receive path (DL5b H2,
    // DL5c H3 / ODST, DL5d Reach). A live game without one answers `dropped game` (as H2 did before), never a kill.
    constexpr bool HasReceivePath(LiveGame g) {   // DL5b Halo 2 (H2PostHaloScript), DL5c Halo 3 / ODST and DL5d Reach (the gen3 post channel): every game
        return g != LiveGame::None;
    }

    // The line the console evaluates for a game (nullptr = None).
    constexpr const char* KillLine(LiveGame g) {
        return g == LiveGame::None ? nullptr : g == LiveGame::Ce ? kCeKillLine : kGenKillLine;
    }

    // The scripted-kill bit of each game's object flag word (unit_kill sets it; docs/research/deathlink-all-games.md 1.2). CE's byte
    // is already pre-masked by its own detour (obj+0xF6 & 0x60); the others are read as the whole word.
    constexpr uint32_t ScriptMask(LiveGame g) {
        switch (g) {
        case LiveGame::Ce: return 0x20;
        case LiveGame::H2: return 0x20;
        case LiveGame::H3: return 0x40;
        case LiveGame::Odst: return 0x40;
        case LiveGame::Reach: return 0x20;
        case LiveGame::None: break;
        }
        return 0;
    }
    // A game's flag word -> the CE `ekf` the echo token, DecideSend and the pipe understand: 0x20 = scripted (unit_kill), 0 = not, 0xFF =
    // unreadable. So the pure logic, the DEATH: line and the launcher need no per-game rule. (Other bits, e.g. H3's silent 0x80, are not
    // the scripted-kill bit and are only logged raw by the caller.)
    constexpr uint32_t NormalizeKillFlags(LiveGame g, uint32_t flagWord, bool readable) {
        return !readable ? 0xFFu : (flagWord & ScriptMask(g)) ? 0x20u : 0u;
    }

    // The game a DeathLink tick runs for: the effects module's (CE, H2) when it has one, else the one a gen3 observer reported live.
    constexpr LiveGame ResolveLive(LiveGame effectsGame, LiveGame gen3Game) {
        return effectsGame != LiveGame::None ? effectsGame : gen3Game;
    }

    // The cutscene state (1 / 0 / -1 unreadable) of a game that has NO native reader yet. CE reads its own byte (NativeCutsceneState), so it
    // never asks. H2 reads its own guarded byte (H2CutsceneState), so it never asks; -1 here only for a game with neither. Halo 3 / ODST / Reach: there is no worker-readable signal and no HS query (research section 6), so QUESTIONS #32 (a) default:
    // accepted, "not a cutscene", measured by R-G3-5 first; DL5e adds cinematic hooks only if the playtest shows a problem.
    constexpr int CutsceneWithoutNative(LiveGame g) {
        return (g == LiveGame::H3 || g == LiveGame::Odst || g == LiveGame::Reach) ? 0 : -1;
    }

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
        // `lastPlayerDeathMs` = when the local player last died (0 = never). `game` = the live game at receipt: with the mission epoch it is
        // stamped on the kill, and Poll drops the kill as `game_changed` / `mission_changed` when either moved (a kill received before a
        // load or a game switch must never fire in the next mission or game).
        Receive OnReceive(uint32_t seq, uint64_t now, uint64_t lastPlayerDeathMs, LiveGame game) {
            if (m_has) return Receive::Pending;
            if (m_haveCooldown && now < m_cooldownUntil) return Receive::Cooldown;
            if (lastPlayerDeathMs && now >= lastPlayerDeathMs && now - lastPlayerDeathMs < kDeadWindowMs) return Receive::Dead;
            m_has = true;
            m_seq = seq;
            m_receivedMs = now;
            m_retryAt = 0;
            m_recvGame = game;
            m_recvEpoch = m_epoch;
            return Receive::Accepted;
        }

        // The load hook made the mission live at this moment: restarts the settle clock and bumps the mission epoch.
        void OnMissionLoad(uint64_t now) { m_enteredMs = now; m_wasLive = true; ++m_epoch; }
        uint32_t Epoch() const { return m_epoch; }

        bool HasPending() const { return m_has; }

        // Call every tick. Post: the caller posts KillLine(game), then calls OnPosted or OnPostFailed. Drop: the pending kill is gone.
        // None with a seq: held (reason = the gate).
        Event Poll(uint64_t now, const TickIn& in) {
            const bool live = in.game != LiveGame::None;
            if (live && !m_wasLive) { m_enteredMs = now; ++m_epoch; }   // a mission went live without a load report: a new mission all the same
            m_wasLive = live;
            if (!m_has) return {};
            if (in.game == LiveGame::None) return Drop("not_in_mission");
            if (in.game != m_recvGame) return Drop("game_changed");        // received in another game (or in a menu): never applied here
            if (m_recvEpoch != m_epoch) return Drop("mission_changed");    // a load / restart since receipt
            if (!HasReceivePath(in.game)) return Drop("game");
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
        LiveGame m_recvGame = LiveGame::None;
        uint32_t m_epoch = 0, m_recvEpoch = 0;
    };

    // Armed by the worker when it posts the kill; consumed by the unit_death detour; expired by the worker. All lock-free.
    class EchoToken {
    public:
        void Arm(uint32_t seq, uint64_t now) {
            m_seq.store(seq, std::memory_order_relaxed);
            m_until.store(now + kArmMs, std::memory_order_release);
        }
        // Game thread: this player death is the echo of our kill? Only a death with the scripted-kill flag (`ekf & 0x20`, which our
        // `unit_kill` sets) can be: a real death inside the window is NOT swallowed (it stays armed and is reported). An UNREADABLE flag
        // word (0xFF) inside the window is consumed too (QA M2): if the read fails at runtime, our own kill must never come back as a fresh
        // death (two players would re-kill each other); the cost is that a real death with an unreadable flag inside the 5 s window after a
        // post is not reported, and an unreadable death outside it is never sent at all (DecideSend: Unreadable). Returns the seq (and
        // clears the arm) or 0.
        uint32_t Consume(uint64_t now, uint32_t ekf) {
            if (ekf != 0xFF && !(ekf & 0x20)) return 0;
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

    // ---- DeathLink seed signal (QA M1) -----------------------------------------------------------------------------------------
    // launcher -> DLL "DEATHLINK_SEED: <0|1>": this seed has death_link on. While 1 the game observers keep their hooks even with
    // observe_logging=0 (the hooks are DeathLink's send and live-state source); telemetry lines stay silenced.
    inline std::optional<bool> ParseSeedMessage(std::string_view m) {
        constexpr std::string_view p = "DEATHLINK_SEED: ";
        if (m.substr(0, p.size()) != p) return std::nullopt;
        m.remove_prefix(p.size());
        if (m == "1") return true;
        if (m == "0") return false;
        return std::nullopt;
    }

    // ---- a death held before it is sent (Reach Lone Wolf, QUESTIONS #32 c) ------------------------------------------------------
    // Lone Wolf's own ending is most likely a real damage death that happens BEFORE the mission ends (H, not V). So a player death there is
    // held for kLoneWolfHoldMs and sent only if the same mission is still running when the window ends: if the mission ends, is won, is
    // quit or reloads inside the window the death is dropped. One held death at a time (a second death inside the window replaces nothing:
    // the send cooldown / amnesty rules treat it as the same death).
    constexpr uint64_t kLoneWolfHoldMs = 10000;
    class HeldDeath {
    public:
        enum class Verdict { None, Send, Drop };
        bool Active() const { return m_active; }
        // `epoch` identifies the running mission (the gen3 load counter): a load changes it.
        bool Hold(uint64_t now, uint32_t unit, uint32_t ekf, uint32_t epoch, uint64_t windowMs) {
            if (m_active) return false;
            m_active = true; m_unit = unit; m_ekf = ekf; m_epoch = epoch; m_due = now + windowMs;
            return true;
        }
        // Every tick: `stillLive` = the same game's mission is live now, `epoch` = the current mission epoch.
        Verdict Poll(uint64_t now, bool stillLive, uint32_t epoch) {
            if (!m_active) return Verdict::None;
            if (!stillLive || epoch != m_epoch) { m_active = false; return Verdict::Drop; }
            if (now < m_due) return Verdict::None;
            m_active = false;
            return Verdict::Send;
        }
        void Clear() { m_active = false; }
        uint32_t Unit() const { return m_unit; }
        uint32_t Ekf() const { return m_ekf; }
    private:
        bool m_active = false;
        uint32_t m_unit = 0, m_ekf = 0, m_epoch = 0;
        uint64_t m_due = 0;
    };

    // ---- send side ---------------------------------------------------------------------------------------------------------
    struct DeathSeen {
        bool isPlayer = false;     // the unit is player 0's unit
        bool feign = false;        // unit_death's feign flag: not a death
        bool inErase = false;      // inside actor_erase: a removal
        bool inMission = false;    // a mission of this game is live
        bool coop = false;         // a co-op game (Halo 2: the lockstep sim; every game: deaths of a shared run are not sent): never sent
        int cutscene = -1;         // 1 / 0 / -1 unreadable (unreadable: not sent, fail closed)
        uint32_t ekf = 0xFF;       // obj+0xF6 & 0x60; 0xFF = unreadable
        uint64_t now = 0;
        uint64_t lastSentMs = 0;   // 0 = none yet
    };
    enum class SendRule { Send, NotPlayer, Feign, Erase, NotInMission, Coop, Cutscene, Unreadable, Scripted, Cooldown };

    // Order matters only for the log text. 0x20 = `unit_kill` (a mission script, and our own DeathLink kill); 0x40 is sent (QA m1).
    inline SendRule DecideSend(const DeathSeen& d) {
        if (!d.isPlayer) return SendRule::NotPlayer;
        if (d.feign) return SendRule::Feign;
        if (d.inErase) return SendRule::Erase;
        if (!d.inMission) return SendRule::NotInMission;
        if (d.coop) return SendRule::Coop;
        if (d.cutscene != 0) return SendRule::Cutscene;
        if (d.ekf != 0xFF && (d.ekf & 0x20)) return SendRule::Scripted;
        if (d.ekf == 0xFF) return SendRule::Unreadable;   // fail closed (QA M2): a death whose scripted-kill flag cannot be read is never sent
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
        case SendRule::Coop: return "coop";
        case SendRule::Cutscene: return "cutscene";
        case SendRule::Unreadable: return "unreadable";
        case SendRule::Scripted: return "scripted";
        case SendRule::Cooldown: return "cooldown";
        }
        return "unknown";
    }

}  // namespace dl
}  // namespace haloap
