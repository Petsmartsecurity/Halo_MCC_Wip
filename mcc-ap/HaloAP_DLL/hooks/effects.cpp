#include "effects.h"
#include "effect_queue.h"
#include "effect_native.h"
#include "skull_live.h"
#include "h2_skull_live.h"
#include "reach_skull_live.h"
#include "shell_level_load.h"
#include "h2_observe.h"
#include "h2_observe_logic.h"
#include "deathlink.h"
#include "gen3_post.h"
#include <windows.h>
#include <cstdio>
#include <atomic>
#include <cstring>
#include <map>
#include <mutex>

namespace haloap {
    namespace {
        // One lock covers the queue, the in-mission flag AND the post itself: the 0xD teardown detour calls
        // EffectsSetInMission(false) before the original, so a teardown waits for a post in flight and no post starts after it
        // (QA M3). Only SendAsync (a queue push) runs under it.
        std::mutex g_mutex;
        fx::EffectQueue g_queue;
        // The game whose hooks last reported "in mission" (None = no mission). CE and H2 each clear only their own report, so a late CE
        // unload can never end a Halo 2 mission (ADR-006 3).
        fx::Game g_game = fx::Game::None;
        std::atomic<bool> g_h2Live{ false };  // g_game == H2, readable without the lock
        std::atomic<bool> g_ceLive{ false };  // g_game == Ce, readable without the lock (the unit_death detour, DeathLink)
        std::atomic<bool> g_reachLive{ false };  // g_game == Reach, readable without the lock (the post-channel probe runs before the lock is taken)
        char g_reachMap[16] = {};     // mission code of the live Reach mission (GroupBlockedOnMap: m45 sets gravity itself)
        bool g_reachDead = false;     // the local player died (unit_die hook): applies wait for the revert / restart / next load, or kReachDeadMaxMs
        uint64_t g_reachDeadMs = 0;
        bool g_reachReassertLogged = false;  // Reach re-asserts are logged once per mission (m5: console noise every 10 s after one Moon Gravity)
        bool g_reachHoldLogged = false;  // the "held: ..." line was printed for the current hold reason
        std::atomic<bool> g_reachRevert{ false };  // the pump's revert / restart ran (set lock-free by the observer's detours)
        constexpr uint64_t kReachDeadMaxMs = 15000;
        void PublishLive() {   // g_mutex held (or the lone caller): the lock-free mirrors of g_game
            g_ceLive.store(g_game == fx::Game::Ce);
            g_h2Live.store(g_game == fx::Game::H2);
            g_reachLive.store(g_game == fx::Game::Reach);
        }
        uint32_t g_seenDeathSeq = 0;          // DeathLinkPlayerDeathSeq() as of the last tick
        bool g_loadPending = false;  // a mission load happened since the last tick: restart the queue's settle clock
        char g_h2Map[32] = {};       // mission code of the live H2 mission (GroupBlockedOnMap)
        h2::TickWatch g_h2Tick;      // checkpoint-revert detector (QA E0 M1); reset at every H2 mission boundary
        bool g_coopLogged = false;   // the co-op hold line was printed for this mission
        std::atomic<bool> g_h2Revert{ false };  // shell msg 3 / 4 seen (set lock-free by the shell detour)

        // Native items (phase B): at most one op in flight (request slot -> gateway detour -> result), polled every tick.
        struct Inflight { bool active = false; fx::Action action; uint64_t startMs = 0; fx::Op op = fx::Op::None; };
        Inflight g_inflight;
        std::map<long, int> g_failCount;        // per AP item index: hard failures (not deferrals) so far
        uint64_t g_lastDeferLogMs = 0;
        bool g_workerThreadLogged = false;
        // Timed skulls (ADR-006 6): the restore records. Guarded by g_mutex like the queue. A record dies with its module instance.
        fx::SkullBook g_skulls;
        SkullLiveMem g_skullMem;
        fx::H2SkullBook g_h2Skulls;  // Halo 2 (F3b): same rules, its own array and records (a record dies with its module instance)
        H2SkullMem g_h2SkullMem;
        fx::ReachSkullBook g_reachSkulls;  // Reach (FX.R2): same rules; the mask is the observer's maintained copy, a change is one HaloScript post (reach_skull_live.h)
        ReachSkullMem g_reachSkullMem;
        constexpr int kMaxHardFailures = 5;     // a native op that keeps failing is given up (EFFECT_SKIPPED) instead of retried forever
        constexpr uint64_t kDeferLogMs = 15000; // the queue retries a deferred op every 2 s: log it rarely

        void Skipped(PipeClient* pipe, int id, long index, const char* why) {
            printf("[effects] skipped %d (index %ld): %s\n", id, index, why);
            if (pipe && pipe->IsConnected()) pipe->SendAsync("EFFECT_SKIPPED: " + std::to_string(id) + " " + std::to_string(index));
        }

        void Ack(PipeClient* pipe, int id, long index) {
            if (pipe && pipe->IsConnected()) pipe->SendAsync("EFFECT_APPLIED: " + std::to_string(id) + " " + std::to_string(index));
        }
    }

    namespace {
        // g_mutex held. Put every skull we switched on back (QA m3/m5: also at a mission load, so a restart without a teardown does
        // not carry it into the new start). Writes nothing for a record of a module that is gone (M1).
        void RestoreSkulls(const char* why) {
            const int n = g_skulls.RestoreAll(g_skullMem);
            if (n) printf("[effects] %s: %d skull(s) restored\n", why, n);
            g_skulls.DropAll();
        }
        // The same for Halo 2. Called at every H2 mission load / end: an H2 restart reaches game_start again without a teardown, so the
        // skulls we switched on are put back there too (a prior-0 skull is not in the mission's own mask, so the write is safe).
        void RestoreH2Skulls(const char* why) {
            const int n = g_h2Skulls.RestoreAll(g_h2SkullMem);
            if (n) printf("[effects] %s: %d Halo 2 skull(s) restored\n", why, n);
            g_h2Skulls.DropAll();
        }
    }

    void EffectsSetInMission(bool inMission) {
        std::lock_guard<std::mutex> lock(g_mutex);
        RestoreSkulls(inMission ? "mission load" : "mission end");
        if (inMission) {
            g_loadPending = true;
            g_game = fx::Game::Ce;
        } else if (g_game == fx::Game::Ce) {
            g_game = fx::Game::None;
        }
        PublishLive();
    }

    bool EffectsCeLive() { return g_ceLive.load(); }
    bool EffectsH2Live() { return g_h2Live.load(); }

    void EffectsSetH2InMission(bool inMission, const char* mapCode) {
        std::lock_guard<std::mutex> lock(g_mutex);
        RestoreH2Skulls(inMission ? "Halo 2 mission load" : "Halo 2 mission end");
        g_h2Tick.Reset();
        g_coopLogged = false;
        g_h2Revert.store(false, std::memory_order_relaxed);
        if (inMission) {
            g_loadPending = true;
            g_game = fx::Game::H2;
            snprintf(g_h2Map, sizeof(g_h2Map), "%s", mapCode ? mapCode : "");
            printf("[effects] Halo 2 mission live: %s\n", g_h2Map);
        } else if (g_game == fx::Game::H2) {
            g_game = fx::Game::None;
            g_h2Map[0] = 0;
        }
        PublishLive();
    }

    void EffectsOnH2Revert() {
        g_h2Revert.store(true, std::memory_order_relaxed);
    }

    void EffectsSetReachInMission(bool inMission, const char* mapCode) {
        std::lock_guard<std::mutex> lock(g_mutex);
        g_reachRevert.store(false, std::memory_order_relaxed);
        g_reachDead = false;
        g_reachHoldLogged = false;
        g_reachReassertLogged = false;
        // A new Reach start (game_start re-applies the options mask) or the end of the mission: a timed skull cannot outlive it, so the records are DROPPED without a
        // write. A restore post from inside a load / quit detour would be racy (it could reach the pump after the next game_start and switch off a skull of the new
        // start); the timer's own `:off` still restores while the mission runs.
        if (g_reachSkulls.Records()) printf("[effects] Reach: %d timed skull record(s) dropped (the next start resets the skull mask)\n", g_reachSkulls.Records());
        g_reachSkulls.DropAll();
        if (inMission) {
            g_loadPending = true;
            g_game = fx::Game::Reach;
            snprintf(g_reachMap, sizeof(g_reachMap), "%s", mapCode ? mapCode : "");
            printf("[effects] Reach mission live: %s\n", g_reachMap[0] ? g_reachMap : "?");
        } else if (g_game == fx::Game::Reach) {
            g_game = fx::Game::None;
            g_reachMap[0] = 0;
            printf("[effects] Reach mission over: no Reach effect posts until the next campaign mission\n");
        }
        PublishLive();
    }

    void EffectsOnReachRevert() {
        g_reachRevert.store(true, std::memory_order_relaxed);
    }

    void EffectsOnReachGone() {
        std::lock_guard<std::mutex> lock(g_mutex);
        g_reachSkulls.DropAll();   // the module is gone: write nothing
        g_reachRevert.store(false, std::memory_order_relaxed);
        g_reachDead = false;
        if (g_game == fx::Game::Reach) g_game = fx::Game::None;
        g_reachMap[0] = 0;
        PublishLive();
    }

    void EffectsOnH2Gone() {
        std::lock_guard<std::mutex> lock(g_mutex);
        g_h2Skulls.DropAll();  // M1: the module (and its array) is gone: drop the records, write nothing (its identity is already 0)
        g_h2Tick.Reset();
        g_h2Revert.store(false, std::memory_order_relaxed);
        if (g_game == fx::Game::H2) g_game = fx::Game::None;
        g_h2Map[0] = 0;
        g_h2Live.store(g_game == fx::Game::H2);
    }

    void EffectsOnHalo1Gone() {
        std::lock_guard<std::mutex> lock(g_mutex);
        g_skulls.DropAll();  // M1: the array went with the module: drop the records, write nothing
    }

    void EffectsOnMessage(PipeClient* pipe, const std::string& message) {
        auto parsed = fx::ParseEffectMessage(message);
        if (!parsed) {
            printf("[effects] malformed message ignored: %.80s\n", message.c_str());
            return;
        }
        auto [id, index] = *parsed;
        std::lock_guard<std::mutex> lock(g_mutex);
        switch (g_queue.Add(id, index)) {
        case fx::Enqueue::Queued: printf("[effects] queued %d (index %ld)\n", id, index); break;
        case fx::Enqueue::Merged:  // folded into a pending slot (ADR-006 5): accounted for, so acked like an applied item
            printf("[effects] merged %d (index %ld) into the pending one\n", id, index);
            Ack(pipe, id, index);
            break;
        case fx::Enqueue::Duplicate: break;  // still queued: the launcher re-sends unconfirmed items
        case fx::Enqueue::AlreadyApplied: Ack(pipe, id, index); break;  // its ack may have been lost (QA M4)
        case fx::Enqueue::UnknownId: Skipped(pipe, id, index, "unknown effect id (DLL older than the seed?)"); break;
        case fx::Enqueue::Full:  // not an error and not a skip: the launcher keeps it in flight and offers it again later (QA m3)
            printf("[effects] queue full, %d (index %ld) stays with the launcher\n", id, index);
            break;
        }
    }

    namespace {
        // g_mutex held. Result of the op in flight, or its timeout.
        void PollNative(PipeClient* pipe, uint64_t now) {
            if (!g_inflight.active) return;
            const fx::Action a = g_inflight.action;
            fx::Result r;
            const char* why = "";
            if (NativeSlot().Peek() == fx::OpSlot::Idle) {
                // QA item-effects-b M1: the slot was reset under us (hooks reinstalled, e.g. quit to the menu with an op in
                // flight). Without this, g_inflight stays active forever and every later effect is held until MCC restarts.
                // Held and retried; a good effect may repeat once (at least once), as with a lost post.
                g_inflight.active = false;
                printf("[effects] %d (%s): native slot was reset while in flight, retrying\n", a.id, fx::OpLabel(g_inflight.op));
                g_queue.Failed(a, now);
                return;
            }
            if (NativeSlot().Take(&r, &why)) {
                g_inflight.active = false;
                switch (r) {
                case fx::Result::Applied:
                    printf("[effects] applied %d (native %s)\n", a.id, fx::OpLabel(g_inflight.op));
                    g_failCount.erase(a.index);
                    Ack(pipe, a.id, a.index);
                    break;
                case fx::Result::Deferred:  // the world is not ready (no unit, dead, cutscene, vehicle ...): held, never dropped
                    if (now - g_lastDeferLogMs >= kDeferLogMs || g_lastDeferLogMs == 0) {
                        printf("[effects] %d (%s) waits: %s\n", a.id, fx::OpLabel(g_inflight.op), why);
                        g_lastDeferLogMs = now;
                    }
                    g_queue.Failed(a, now);
                    break;
                case fx::Result::Unsupported:
                    Skipped(pipe, a.id, a.index, why);
                    break;
                case fx::Result::Failed:
                    printf("[effects] %d (%s) FAILED: %s\n", a.id, fx::OpLabel(g_inflight.op), why);
                    if (++g_failCount[a.index] >= kMaxHardFailures) Skipped(pipe, a.id, a.index, "native op keeps failing");
                    else g_queue.Failed(a, now);
                    break;
                }
            } else if (fx::OpTimedOut(now, g_inflight.startMs) && NativeSlot().Cancel()) {
                // never started: the post was lost (hs runtime down, compile error, teardown). Held and retried.
                g_inflight.active = false;
                printf("[effects] %d (%s): the gateway did not run within %d ms, retrying\n", a.id, fx::OpLabel(g_inflight.op),
                       static_cast<int>(fx::kOpTimeoutMs));
                g_queue.Failed(a, now);
            }
        }

        // g_mutex held. Starts a native apply: request slot + the one HS line that makes the engine call our gateway.
        void StartNative(PipeClient* pipe, const fx::Action& a, uint64_t now) {
            const fx::Op op = fx::OpFromCommand(a.command);
            if (op == fx::Op::None) { Skipped(pipe, a.id, a.index, "unknown native op (DLL older than the seed?)"); return; }
            if (!NativeInstallAttempted()) { g_queue.Failed(a, now); return; }  // halo1 hooks are being (re)installed: try again
            if (!NativeOpAvailable(op)) { Skipped(pipe, a.id, a.index, "this MCC build lacks a native this item needs"); return; }
            if (g_inflight.active || !NativeSlot().Request(op)) { g_queue.Failed(a, now); return; }
            if (!g_workerThreadLogged) { g_workerThreadLogged = true; printf("[effects] worker thread %lu posts the gateway\n", GetCurrentThreadId()); }
            if (!PostHaloScript(kGatewayCommand)) {
                NativeSlot().Cancel();
                printf("[effects] POST FAILED %d (retry in %d ms): HS: %s\n", a.id, static_cast<int>(fx::kRetryMs), kGatewayCommand);
                g_queue.Failed(a, now);
                return;
            }
            g_inflight = { true, a, now, op };
        }
    }

    namespace {
        // g_mutex held. A `skull:<name>` apply or its `skull:<name>:off` (QA M2/M3: the book decides what is ours to restore). Same code
        // for both games; `game` only picks the table, the log text and the "start apply" wording.
        template <class Book, class Mem>
        void HandleSkull(PipeClient* pipe, const fx::Action& a, uint64_t now, Book& book, Mem& mem, fx::SkullGame game) {
            const fx::SkullCmd c = fx::ParseSkullCommandFor(a.command, game);
            if (!c.valid) {
                if (a.kind == fx::Action::Apply) Skipped(pipe, a.id, a.index, "unknown skull (DLL older than the seed?)");
                return;
            }
            if (a.kind != fx::Action::Apply) {  // expiry, or the deferred next-mission undo: restores only what we set, else nothing
                const auto u = book.Undo(mem, c.index);
                if (u != fx::SkullUndo::NoRecord) printf("[effects] undo %d: skull %s (%s)\n", a.id, a.command.c_str(), u == fx::SkullUndo::Restored ? "restored" : u == fx::SkullUndo::WriteFailed ? "WRITE FAILED (skull may stay on)" : "dropped");
                if (u == fx::SkullUndo::WriteFailed && game == fx::SkullGame::Reach) g_queue.Failed(a, now);   // m3: the post failed, the record is kept: retry
                return;
            }
            switch (book.Apply(mem, c.index)) {
            case fx::SkullApply::Applied:
                printf("[effects] applied %d: %s\n", a.id, a.command.c_str());
                g_failCount.erase(a.index);
                Ack(pipe, a.id, a.index);
                break;
            case fx::SkullApply::Owned:  // the player's own skull: nothing to restore, so its timer's `:off` writes nothing (M3)
                printf("[effects] %d: skull already on (the player's own), left alone\n", a.id);
                Ack(pipe, a.id, a.index);
                break;
            case fx::SkullApply::NotReady:  // module not ready or no game-start apply seen yet for this start (M2): held
                if (now - g_lastDeferLogMs >= kDeferLogMs || g_lastDeferLogMs == 0) {
                    printf("[effects] %d (%s) waits for the game-start skull apply\n", a.id, a.command.c_str());
                    g_lastDeferLogMs = now;
                }
                g_queue.Failed(a, now, game == fx::SkullGame::Reach);   // Reach: hold without blocking the other effects (QA m1)
                break;
            case fx::SkullApply::Unsupported:
                Skipped(pipe, a.id, a.index, "this MCC build has no timed-skull support (signature missing)");
                break;
            case fx::SkullApply::Failed:
                printf("[effects] %d (%s) FAILED: skull byte not written\n", a.id, a.command.c_str());
                if (++g_failCount[a.index] >= kMaxHardFailures) Skipped(pipe, a.id, a.index, "skull write keeps failing");
                else g_queue.Failed(a, now);
                break;
            }
        }
    }

    namespace {
        constexpr int kReachPostsPerTick = 3;
        // Reach: every statement of a cell, one post each, in order (all must go; a partial post is retried whole: the lines are idempotent). The caller holds
        // g_mutex and has checked that a Reach mission is live. Gen3PostHaloScript re-checks module identity, the unique anchor and vtable[9] on every call.
        bool PostReach(const std::string& command) {
            std::string_view parts[4];
            const size_t n = fx::SplitStatements(command, parts, 4);
            if (n == 0) return false;
            for (size_t i = 0; i < n; i++) {
                const std::string one(parts[i]);
                if (!Gen3PostHaloScript(gen3post::Game::Reach, one.c_str())) return false;
            }
            return true;
        }
    }

    void EffectsTick(PipeClient* pipe) {
        const uint64_t now = GetTickCount64();
        // The Reach post channel is probed BEFORE the effects lock: its first call scans haloreach.dll for the slot-9 anchor, and a game-thread detour
        // (EffectsSetReachInMission) must not wait for that. Fail closed: anything but a verified channel is "not ready" (nothing is posted or consumed).
        const bool reachChannel = g_reachLive.load() && Gen3CanPost(gen3post::Game::Reach);
        std::lock_guard<std::mutex> lock(g_mutex);
        if (g_loadPending) { g_queue.OnMissionLoad(now); DeathLinkOnMissionLoad(now); g_loadPending = false; }
        // The player died (the unit_death detour bumped the counter): an Invulnerable timer is over with the death (effects are lost on
        // death, QUESTIONS #15). Without this a stale timer would hold DeathLink for up to its remaining 20 s after the revert.
        if (const uint32_t ds = DeathLinkPlayerDeathSeq(); ds != g_seenDeathSeq) {
            g_seenDeathSeq = ds;
            if (g_game == fx::Game::Reach) {   // the unit_die hook saw the player die: nothing is applied (or consumed) until the revert / restart / next load
                g_reachDead = true;
                g_reachDeadMs = now;
                g_reachHoldLogged = false;
            }
            if (g_queue.GroupActive("deathless")) {
                g_queue.EndGroup("deathless");
                printf("[effects] the player died: the Invulnerable timer ends\n");
            }
        }
        PollNative(pipe, now);
        for (auto [id, index] : g_queue.TakeFoldedAcks()) Ack(pipe, id, index);  // folded by a failed apply (QA F1 m1)
        fx::Gate gate;
        gate.game = g_game;
        gate.inMission = g_game != fx::Game::None;
        if (g_game == fx::Game::H2) {
            gate.engineReady = H2EngineReady();
            gate.coopHold = H2CoopHold();  // QA E0 M3: held on both machines while co-op (or unreadable)
            gate.map = g_h2Map;
            gate.noTick = !H2TickAnchored();
            if (gate.coopHold && !g_coopLogged && g_queue.Pending() > 0) {  // QA F3a m5: say once per mission that the hold is why nothing happens
                g_coopLogged = true;
                printf("[effects] held: Halo 2 co-op (or game state unreadable); %zu item(s) wait\n", g_queue.Pending());
            }
            int tick;  // QA E0 M1: game time going backwards = a checkpoint revert (also shell msg 3 / 4)
            const bool backwards = H2ReadTick(&tick) && g_h2Tick.Update(tick);
            if (backwards || g_h2Revert.exchange(false, std::memory_order_relaxed)) {
                printf("[effects] Halo 2 checkpoint revert seen (%s): undo of this mission's timed effects follows\n", backwards ? "tick went back" : "shell message");
                g_queue.OnRevert(now, fx::Game::H2);
            }
        } else if (g_game == fx::Game::Reach) {
            gate.engineReady = reachChannel;
            gate.map = g_reachMap;
            if (g_reachRevert.exchange(false, std::memory_order_relaxed)) {   // the pump's revert / restart: the undo of this mission's timed effects follows
                printf("[effects] Reach revert / restart seen: undo of this mission's timed effects follows\n");
                g_queue.OnRevert(now, fx::Game::Reach);
                g_reachDead = false;
                g_reachHoldLogged = false;
            }
            if (g_reachDead && now - g_reachDeadMs >= kReachDeadMaxMs) {
                printf("[effects] Reach: the dead-player hold ends (%d s without a revert)\n", static_cast<int>(kReachDeadMaxMs / 1000));
                g_reachDead = false;
                g_reachHoldLogged = false;
            }
            gate.alive = !g_reachDead;
            // say once per reason why items wait (the playtest reads this): the post channel is not verified, or the player is dead
            if ((!gate.engineReady || !gate.alive) && !g_reachHoldLogged && g_queue.Pending() > 0) {
                g_reachHoldLogged = true;
                printf("[effects] held: Reach %s; %zu item(s) wait\n", !gate.engineReady ? "post channel not verified" : "player is dead", g_queue.Pending());
            }
        } else {
            gate.engineReady = CanPostHaloScript();  // CE (or no mission: the queue holds anyway)
        }
        // DeathLink (ADR-008): own state, own gates; never goes through the effect queue or its gap. Same lock as the post.
        DeathLinkTick(pipe, now, g_game == fx::Game::Ce ? dl::LiveGame::Ce : g_game == fx::Game::H2 ? dl::LiveGame::H2 : dl::LiveGame::None,
                      g_queue.GroupActive("deathless"), gate.coopHold);
        int h2Posts = 0, reachPosts = 0;
        for (const auto& a : g_queue.Tick(now, gate)) {
            if (a.kind != fx::Action::Apply && a.game != gate.game) {  // an undo of the other game: waits for its game (QA F1 M1)
                if (a.kind != fx::Action::Reassert) g_queue.Failed(a, now);
                continue;
            }
            if (a.game == fx::Game::H2) {
                // Native ops: none for H2 yet. A skull cell is a byte write, never a post: no budget, no free list (F3b).
                if (fx::IsNativeCommand(a.command)) { Skipped(pipe, a.id, a.index, "no Halo 2 native support yet"); continue; }
                if (fx::IsSkullCommand(a.command)) { HandleSkull(pipe, a, now, g_h2Skulls, g_h2SkullMem, fx::SkullGame::H2); continue; }
                // Budget and free-list depth BEFORE the trap ack (QA E0 M2).
                if (!h2::PostBudgetLeft(h2Posts) || !H2CanPost()) {
                    if (now - g_lastDeferLogMs >= kDeferLogMs || g_lastDeferLogMs == 0) {
                        printf("[effects] H2 post held (%s)\n", h2::PostBudgetLeft(h2Posts) ? "free list low or engine not ready" : "2 posts this tick");
                        g_lastDeferLogMs = now;
                    }
                    g_queue.Failed(a, now);
                    continue;
                }
                h2Posts++;
            }
            if (a.game == fx::Game::Reach) {
                // Never outside a live Reach campaign mission: the queue only produces Reach actions while the gate says Reach, this is the second lock on that door.
                if (g_game != fx::Game::Reach) { g_queue.Failed(a, now); continue; }
                // Per-tick post cap (QA m4: slot 9 drops a post silently when its free list is empty): the rest waits for a later tick (a reassert is re-issued anyway).
                if (reachPosts >= kReachPostsPerTick) { if (a.kind != fx::Action::Reassert) g_queue.Failed(a, now); continue; }
                reachPosts++;
                if (fx::IsNativeCommand(a.command)) { Skipped(pipe, a.id, a.index, "no Reach native support yet"); continue; }
                // A skull cell is a mask change by HaloScript post (the book decides: owned = left alone, ours = restored by the timer's `:off`); it posts at most one
                // line per tick, only with a verified channel (the queue's gate), and logs it (reach_skull_live.cpp).
                if (fx::IsSkullCommand(a.command)) { HandleSkull(pipe, a, now, g_reachSkulls, g_reachSkullMem, fx::SkullGame::Reach); continue; }
            }
            if (a.kind == fx::Action::Apply && fx::IsNativeCommand(a.command)) {  // acked by PollNative once the op really ran
                StartNative(pipe, a, now);
                continue;
            }
            if (fx::IsSkullCommand(a.command)) {  // never HaloScript: a byte write (Apply) or the restore (Undo / Cleanup)
                HandleSkull(pipe, a, now, g_skulls, g_skullMem, fx::SkullGame::Ce);
                continue;
            }
            const fx::SlotDef* d = a.kind == fx::Action::Apply ? fx::FindSlot(a.id) : nullptr;
            // At most once for traps (QA M4): the launcher marks it applied before the post, so a lost ack or a restart can never
            // repeat a trap. Good effects are acked after a successful post (at least once).
            if (d && d->trap) Ack(pipe, a.id, a.index);
            bool ok = a.game == fx::Game::H2 ? H2PostHaloScript(a.command.c_str())
                    : a.game == fx::Game::Reach ? PostReach(a.command) : PostHaloScript(a.command.c_str());
            if (!ok) {
                printf("[effects] POST FAILED %d (retry in %d ms): HS: %s\n", a.id, static_cast<int>(fx::kRetryMs), a.command.c_str());
                g_queue.Failed(a, now);
                continue;
            }
            const bool logIt = a.kind != fx::Action::Reassert || (a.game == fx::Game::Reach && !g_reachReassertLogged);
            if (a.kind == fx::Action::Reassert && a.game == fx::Game::Reach) g_reachReassertLogged = true;
            if (logIt) {   // every Reach post is logged (the first gen3 effect posts: the playtest reads them), re-asserts once per mission
                const char* what = a.kind == fx::Action::Apply ? "applied" : a.kind == fx::Action::Undo ? "undo" : a.kind == fx::Action::Reassert ? "reassert" : "cleanup";
                printf("[effects] %s %d: HS: %s\n", what, a.id, a.command.c_str());
            }
            if (d && !d->trap) Ack(pipe, a.id, a.index);
        }
    }
}
