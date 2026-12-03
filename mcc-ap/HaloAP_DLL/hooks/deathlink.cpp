#include "deathlink.h"
#include "deathlink_logic.h"
#include "effect_native.h"
#include "effects.h"
#include "shell_level_load.h"
#include <windows.h>
#include <atomic>
#include <cstdio>
#include <mutex>

namespace haloap {
    namespace {
        // Leaf lock (the pipe thread takes only this one; the effects worker takes it while holding the effects lock).
        std::mutex g_dlMutex;
        dl::State g_state;
        dl::EchoToken g_echo;
        std::atomic<uint32_t> g_playerDeathSeq{ 0 };
        std::atomic<uint64_t> g_lastDeathMs{ 0 };
        std::atomic<uint64_t> g_lastSentMs{ 0 };
        const char* g_lastHold = "";
        uint32_t g_lastHoldSeq = 0;
        int g_lastCapsSend = -1, g_lastCapsRecv = -1;
        bool g_unitDeathHooked = false;
        bool g_wasConnected = false;

        void SendCaps(PipeClient* pipe) {
            const bool readable = NativePlayerReadable();
            const int send = g_unitDeathHooked && readable ? 1 : 0;
            const int recv = readable ? 1 : 0;
            if (send == g_lastCapsSend && recv == g_lastCapsRecv) return;
            if (!pipe || !pipe->IsConnected()) return;
            g_lastCapsSend = send;
            g_lastCapsRecv = recv;
            const char* why = !readable ? "no_player_natives" : !g_unitDeathHooked ? "no_unit_death_hook" : "ok";
            printf("[deathlink] caps: send=%d recv=%d why=%s\n", send, recv, why);
            char buf[96];
            snprintf(buf, sizeof(buf), "DEATHLINK_CAPS: send=%d recv=%d why=%s", send, recv, why);
            pipe->SendAsync(buf);
        }

        void Done(PipeClient* pipe, uint32_t seq, const char* result, const char* reason = nullptr) {
            if (!pipe || !pipe->IsConnected()) return;
            std::string m = "DEATHLINK_DONE: " + std::to_string(seq) + " " + result;
            if (reason) m += std::string(" ") + reason;
            pipe->SendAsync(m);
        }
    }

    void DeathLinkOnMessage(PipeClient* pipe, const std::string& message) {
        auto seq = dl::ParseMessage(message);
        if (!seq) {
            printf("[deathlink] malformed message ignored: %.60s\n", message.c_str());
            return;
        }
        const uint64_t now = GetTickCount64();
        dl::Receive r;
        {
            std::lock_guard<std::mutex> lock(g_dlMutex);
            r = g_state.OnReceive(*seq, now, g_lastDeathMs.load());
        }
        switch (r) {
        case dl::Receive::Accepted: printf("[deathlink] received %u, pending\n", *seq); break;
        case dl::Receive::Pending: printf("[deathlink] %u dropped: one kill is already pending\n", *seq); Done(pipe, *seq, "dropped", "pending"); break;
        case dl::Receive::Cooldown: printf("[deathlink] %u dropped: cooldown\n", *seq); Done(pipe, *seq, "dropped", "cooldown"); break;
        case dl::Receive::Dead: printf("[deathlink] %u dropped: the player just died\n", *seq); Done(pipe, *seq, "dropped", "dead"); break;
        }
    }

    void DeathLinkOnMissionLoad(uint64_t nowMs) {
        std::lock_guard<std::mutex> lock(g_dlMutex);
        g_state.OnMissionLoad(nowMs);
    }

    void DeathLinkTick(PipeClient* pipe, uint64_t now, bool ceLive, bool otherLive, bool invulnerable, bool coopHold) {
        if (const uint32_t s = g_echo.Expire(now)) {
            printf("[deathlink] kill %u not observed (no player death within the window)\n", s);
            Done(pipe, s, "not_observed");
        }
        dl::TickIn in;
        in.game = ceLive ? dl::LiveGame::Ce : otherLive ? dl::LiveGame::Other : dl::LiveGame::None;
        in.invulnerable = invulnerable;
        in.coopHold = coopHold;
        in.lastPlayerDeathMs = g_lastDeathMs.load();
        if (pipe && pipe->IsConnected()) {        // a pipe reconnect: the launcher's HELLO forgot our capabilities, say them again
            if (!g_wasConnected) { g_lastCapsSend = g_lastCapsRecv = -1; SendCaps(pipe); }
            g_wasConnected = true;
        } else {
            g_wasConnected = false;
        }
        std::lock_guard<std::mutex> lock(g_dlMutex);
        if (g_state.HasPending() && in.game == dl::LiveGame::Ce) {
            in.canPost = CanPostHaloScript();
            in.cutscene = NativeCutsceneState();  // only read while a kill waits
        }
        const dl::Event ev = g_state.Poll(now, in);
        switch (ev.act) {
        case dl::Act::None:
            if (ev.seq && (ev.seq != g_lastHoldSeq || std::string(ev.reason) != g_lastHold)) {
                g_lastHoldSeq = ev.seq;
                g_lastHold = ev.reason;
                printf("[deathlink] kill %u held: %s\n", ev.seq, ev.reason);
            }
            return;
        case dl::Act::Drop:
            printf("[deathlink] kill %u dropped: %s\n", ev.seq, ev.reason);
            Done(pipe, ev.seq, "dropped", ev.reason);
            g_lastHoldSeq = 0;
            return;
        case dl::Act::Post:
            break;
        }
        if (!PostHaloScript(dl::kCeKillLine)) {
            g_state.OnPostFailed(now);
            printf("[deathlink] POST FAILED %u (retry in %d ms)\n", ev.seq, static_cast<int>(dl::kRetryMs));
            return;
        }
        const uint32_t seq = g_state.OnPosted(now);
        g_echo.Arm(seq, now);  // one arm per post
        g_lastHoldSeq = 0;
        printf("[deathlink] kill %u posted: HS: %s\n", seq, dl::kCeKillLine);
        Done(pipe, seq, "posted");
    }

    void DeathLinkOnUnitDeath(PipeClient* pipe, uint32_t unit, uint32_t ekf, bool feign, bool inErase) {
        // the caller (the unit_death detour) has already checked that `unit` is the player's
        const uint64_t now = GetTickCount64();
        dl::DeathSeen d;
        d.isPlayer = true;
        d.feign = feign;
        d.inErase = inErase;
        if (!feign) {
            g_lastDeathMs.store(now);
            g_playerDeathSeq.fetch_add(1);
        }
        if (!feign) {
            if (const uint32_t s = g_echo.Consume(now, ekf)) {  // the death our own kill caused: never reported
                printf("[deathlink] ev=player_death src=deathlink ekf=0x%02x kill %u observed\n", ekf & 0xFF, s);
                Done(pipe, s, "applied");
                return;
            }
        }
        d.inMission = EffectsCeLive();
        d.cutscene = NativeCutsceneState(false);  // on the game thread halo1 is loaded: no loader pin
        d.ekf = ekf;
        d.now = now;
        d.lastSentMs = g_lastSentMs.load();
        const dl::SendRule rule = dl::DecideSend(d);
        printf("[deathlink] ev=player_death src=game ekf=0x%02x rule=%s\n", ekf & 0xFF, dl::SendRuleName(rule));
        if (rule != dl::SendRule::Send) return;
        if (!pipe || !pipe->IsConnected()) return;
        g_lastSentMs.store(now);
        char buf[96];
        snprintf(buf, sizeof(buf), "DEATH: game=ce unit=0x%08x ekf=0x%02x tick=%u", unit, ekf & 0xFF, static_cast<unsigned>(now));
        pipe->SendAsync(buf);
    }

    uint32_t DeathLinkPlayerDeathSeq() { return g_playerDeathSeq.load(); }

    void DeathLinkSendCaps(PipeClient* pipe, bool unitDeathHooked) {
        g_unitDeathHooked = unitDeathHooked;
        g_lastCapsSend = g_lastCapsRecv = -1;  // a new install may change them
        SendCaps(pipe);
    }
}
