#include "deathlink.h"
#include "deathlink_logic.h"
#include "effect_native.h"
#include "effects.h"
#include "gen3_post.h"
#include "h2_observe.h"
#include "player_reads_logic.h"
#include "shell_level_load.h"
#include <windows.h>
#include <atomic>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <string>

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
        bool g_unitDeathHooked = false;
        bool g_wasConnected = false;

        // The live game as of the last tick (the pipe thread stamps a received kill with it) and the gen3 observers' live game / load counter.
        std::atomic<int> g_liveGame{ static_cast<int>(dl::LiveGame::None) };
        std::atomic<int> g_gen3Live{ static_cast<int>(dl::LiveGame::None) };
        std::atomic<uint32_t> g_gen3Loads{ 0 };
        std::atomic<bool> g_seedOn{ false };      // the launcher's DEATHLINK_SEED: this seed has death_link on (QA M1)
        // A player death held before it is sent (Reach Lone Wolf, QA M3): a leaf mutex held for a few instructions, never across a call.
        std::mutex g_heldMutex;
        dl::HeldDeath g_held;
        uint32_t g_seenGen3Loads = 0;   // worker thread only

        dl::LiveGame AsGame(int v) { return static_cast<dl::LiveGame>(v); }
        bool IsGen3(dl::LiveGame g) { return g == dl::LiveGame::H3 || g == dl::LiveGame::Odst || g == dl::LiveGame::Reach; }
        gen3post::Game Gen3Of(dl::LiveGame g) {
            return g == dl::LiveGame::H3 ? gen3post::Game::H3 : g == dl::LiveGame::Odst ? gen3post::Game::Odst : gen3post::Game::Reach;
        }

        // DEATHLINK_CAPS per game (ADR-008 DL5): remembered, sent when changed, again after a pipe reconnect. Worker thread only.
        struct CapsState { bool known = false, sent = false; int send = 0, recv = 0; char why[32] = {}; };
        CapsState g_caps[dl::kGameCount];

        void FlushCaps(PipeClient* pipe) {
            if (!pipe || !pipe->IsConnected()) return;
            for (int i = 0; i < dl::kGameCount; i++) {
                CapsState& c = g_caps[i];
                if (!c.known || c.sent) continue;
                c.sent = true;
                const char* game = dl::GameToken(AsGame(i));
                printf("[deathlink] caps: game=%s send=%d recv=%d why=%s\n", game, c.send, c.recv, c.why);
                char buf[128];
                snprintf(buf, sizeof(buf), "DEATHLINK_CAPS: send=%d recv=%d why=%s game=%s", c.send, c.recv, c.why, game);
                pipe->SendAsync(buf);
            }
        }

        void SetCaps(dl::LiveGame game, bool send, bool recv, const char* why) {
            if (game == dl::LiveGame::None) return;
            CapsState& c = g_caps[static_cast<int>(game)];
            char w[sizeof(c.why)];
            snprintf(w, sizeof(w), "%s", why ? why : "unknown");
            if (c.known && c.send == (send ? 1 : 0) && c.recv == (recv ? 1 : 0) && strcmp(c.why, w) == 0) return;   // unchanged: nothing to say
            c.known = true;
            c.sent = false;
            c.send = send ? 1 : 0;
            c.recv = recv ? 1 : 0;
            snprintf(c.why, sizeof(c.why), "%s", w);
        }

        // Is `game`'s mission live right now, for the player-death detour (game thread, lock-free)?
        bool IsLive(dl::LiveGame game) {
            if (game == dl::LiveGame::Ce) return EffectsCeLive();
            if (IsGen3(game)) return AsGame(g_gen3Live.load()) == game;
            if (game == dl::LiveGame::H2) return EffectsH2Live();
            return false;
        }

        // The receive channel of the live game. Only called for a game with dl::HasReceivePath.
        bool CanPostFor(dl::LiveGame game) {
            if (game == dl::LiveGame::Ce) return CanPostHaloScript();
            if (game == dl::LiveGame::H2) return H2CanPost();
            if (IsGen3(game)) return Gen3CanPost(Gen3Of(game));
            return false;
        }
        bool PostFor(dl::LiveGame game, const char* line) {
            if (game == dl::LiveGame::Ce) return PostHaloScript(line);
            if (game == dl::LiveGame::H2) return H2PostHaloScript(line);
            if (IsGen3(game)) return Gen3PostHaloScript(Gen3Of(game), line);
            return false;
        }
        void SendDeathLine(PipeClient* pipe, dl::LiveGame game, uint32_t unit, uint32_t ekf, uint64_t now) {
            g_lastSentMs.store(now);
            char buf[96];
            snprintf(buf, sizeof(buf), "DEATH: game=%s unit=0x%08x ekf=0x%02x tick=%u", dl::GameToken(game), unit, ekf & 0xFF, static_cast<unsigned>(now));
            pipe->SendAsync(buf);
        }

        int CutsceneFor(dl::LiveGame game, bool pin) {
            if (game == dl::LiveGame::Ce) return NativeCutsceneState(pin);
            if (game == dl::LiveGame::H2) return H2CutsceneState(pin);
            return dl::CutsceneWithoutNative(game);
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
            r = g_state.OnReceive(*seq, now, g_lastDeathMs.load(), AsGame(g_liveGame.load()));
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

    void DeathLinkSetLive(dl::LiveGame game, bool live) {
        if (!IsGen3(game)) return;   // CE and H2 are the effects module's
        if (live) {
            g_gen3Live.store(static_cast<int>(game));
            g_gen3Loads.fetch_add(1);   // a load (also a restart / revert): the worker moves the pending kill's mission epoch
        } else {
            int expect = static_cast<int>(game);   // only the game that is live may end it (a late unload of another game must not)
            g_gen3Live.compare_exchange_strong(expect, static_cast<int>(dl::LiveGame::None));
        }
    }

    void DeathLinkTick(PipeClient* pipe, uint64_t now, dl::LiveGame effectsGame, bool invulnerable, bool coopHold) {
        if (const uint32_t s = g_echo.Expire(now)) {
            printf("[deathlink] kill %u not observed (no player death within the window)\n", s);
            Done(pipe, s, "not_observed");
        }
        const dl::LiveGame game = dl::ResolveLive(effectsGame, AsGame(g_gen3Live.load()));
        g_liveGame.store(static_cast<int>(game));
        if (const uint32_t loads = g_gen3Loads.load(); loads != g_seenGen3Loads) {
            g_seenGen3Loads = loads;
            DeathLinkOnMissionLoad(now);   // a gen3 mission load: the settle clock and the mission epoch
        }
        {   // a held Lone Wolf death: sent when the window ends with the same mission still running, dropped when it ended / won / quit / reloaded
            uint32_t hu = 0, he = 0;
            dl::HeldDeath::Verdict hv;
            {
                std::lock_guard<std::mutex> lock(g_heldMutex);
                hu = g_held.Unit(); he = g_held.Ekf();
                hv = g_held.Poll(now, AsGame(g_gen3Live.load()) == dl::LiveGame::Reach, g_gen3Loads.load());
            }
            if (hv == dl::HeldDeath::Verdict::Drop) printf("[deathlink] held Lone Wolf death dropped: the mission ended, was won, quit or reloaded inside the window\n");
            else if (hv == dl::HeldDeath::Verdict::Send) {
                if (pipe && pipe->IsConnected()) { printf("[deathlink] held Lone Wolf death sent\n"); SendDeathLine(pipe, dl::LiveGame::Reach, hu, he, now); }
            }
        }
        dl::TickIn in;
        in.game = game;
        in.invulnerable = invulnerable;
        in.coopHold = coopHold;
        in.lastPlayerDeathMs = g_lastDeathMs.load();
        if (pipe && pipe->IsConnected()) {        // a pipe reconnect: the launcher's HELLO forgot our capabilities, say them again
            if (!g_wasConnected) for (CapsState& c : g_caps) c.sent = false;
            g_wasConnected = true;
            FlushCaps(pipe);
        } else {
            g_wasConnected = false;
        }
        std::lock_guard<std::mutex> lock(g_dlMutex);
        if (g_state.HasPending() && dl::HasReceivePath(game)) {
            in.canPost = CanPostFor(game);
            in.cutscene = CutsceneFor(game, true);  // only read while a kill waits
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
        const char* line = dl::KillLine(game);   // Poll returns Post only for a game with a receive path, so a line exists
        if (!line || !PostFor(game, line)) {
            g_state.OnPostFailed(now);
            printf("[deathlink] POST FAILED %u (retry in %d ms)\n", ev.seq, static_cast<int>(dl::kRetryMs));
            return;
        }
        const uint32_t seq = g_state.OnPosted(now);
        g_echo.Arm(seq, now);  // one arm per post
        g_lastHoldSeq = 0;
        printf("[deathlink] kill %u posted (%s): HS: %s\n", seq, dl::GameToken(game), line);
        Done(pipe, seq, "posted");
    }

    void DeathLinkOnUnitDeath(PipeClient* pipe, dl::LiveGame game, uint32_t unit, uint32_t ekf, bool feign, bool inErase, bool coop, uint64_t holdMs) {
        // the caller (the player-death detour) has already checked that `unit` is the player's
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
                printf("[deathlink] ev=player_death src=deathlink game=%s ekf=0x%02x kill %u observed\n", dl::GameToken(game), ekf & 0xFF, s);
                Done(pipe, s, "applied");
                return;
            }
        }
        d.inMission = IsLive(game);
        d.coop = coop;
        d.cutscene = CutsceneFor(game, false);  // on the game thread the game module is loaded: no loader pin
        d.ekf = ekf;
        d.now = now;
        d.lastSentMs = g_lastSentMs.load();
        const dl::SendRule rule = dl::DecideSend(d);
        printf("[deathlink] ev=player_death src=game ekf=0x%02x rule=%s game=%s\n", ekf & 0xFF, dl::SendRuleName(rule), dl::GameToken(game));
        if (rule != dl::SendRule::Send) return;
        if (!pipe || !pipe->IsConnected()) return;
        if (holdMs) {   // Lone Wolf: sent only if the same mission is still running when the window ends (DeathLinkTick)
            bool held;
            { std::lock_guard<std::mutex> lock(g_heldMutex); held = g_held.Hold(now, unit, ekf, g_gen3Loads.load(), holdMs); }
            printf("[deathlink] death held %llu ms (Lone Wolf): sent only if the mission is still running then%s\n", static_cast<unsigned long long>(holdMs),
                   held ? "" : " (one is already held)");
            return;
        }
        SendDeathLine(pipe, game, unit, ekf, now);
    }

    bool DeathLinkSeedOn() { return g_seedOn.load(); }

    void DeathLinkOnSeed(const std::string& message) {
        const auto v = dl::ParseSeedMessage(message);
        if (!v) { printf("[deathlink] malformed seed message ignored: %.60s\n", message.c_str()); return; }
        if (g_seedOn.exchange(*v) != *v) printf("[deathlink] seed has DeathLink %s: the game hooks are %s with observe_logging=0\n", *v ? "on" : "off", *v ? "kept" : "optional");
    }

    void DeathLinkGen3UnitDie(PipeClient* pipe, dl::LiveGame game, const uint8_t* tls, uint32_t unit, uint64_t holdMs) {
        const pr::PlayerLayout* pl;
        const pr::ObjectLayout* ol;
        size_t playersTls;
        switch (game) {
        case dl::LiveGame::H3: pl = &pr::kH3Players; ol = &pr::kH3Objects; playersTls = pr::kH3PlayersTls; break;
        case dl::LiveGame::Odst: pl = &pr::kOdstPlayers; ol = &pr::kOdstObjects; playersTls = pr::kOdstPlayersTls; break;
        case dl::LiveGame::Reach: pl = &pr::kReachPlayers; ol = &pr::kReachObjects; playersTls = pr::kReachPlayersTls; break;
        default: return;
        }
        const uint8_t* arr = pr::SafePlayersArray(tls, playersTls);
        uint32_t pu;
        if (!pr::SafeFirstPlayerUnit(arr, *pl, &pu) || pu != unit) return;   // not the local player's unit (or nothing readable): nothing to say
        uint32_t flags = 0;
        const bool ok = pr::SafeObjectFlags(tls, *ol, unit, &flags);
        const int players = pr::SafeInUseCount(arr, *pl);
        const bool coop = players != 1;                                     // two or more player elements, or unreadable: a co-op game is never sent
        const uint32_t ekf = dl::NormalizeKillFlags(game, flags, ok);
        printf("[deathlink] player_die game=%s unit=%08x flags=%s%x players=%d\n", dl::GameToken(game), unit, ok ? "" : "-", ok ? flags : 0u, players);
        DeathLinkOnUnitDeath(pipe, game, unit, ekf, false, false, coop, holdMs);
    }

    uint32_t DeathLinkPlayerDeathSeq() { return g_playerDeathSeq.load(); }

    void DeathLinkReportCaps(PipeClient* pipe, dl::LiveGame game, bool send, bool recv, const char* why) {
        SetCaps(game, send, recv, why);
        FlushCaps(pipe);
    }

    void DeathLinkSendCaps(PipeClient* pipe, bool unitDeathHooked) {
        g_unitDeathHooked = unitDeathHooked;
        const bool readable = NativePlayerReadable();
        const char* why = !readable ? "no_player_natives" : !g_unitDeathHooked ? "no_unit_death_hook" : "ok";
        g_caps[static_cast<int>(dl::LiveGame::Ce)].known = false;   // a new install may change them: say them again even if equal
        DeathLinkReportCaps(pipe, dl::LiveGame::Ce, g_unitDeathHooked && readable, readable, why);
    }
}
