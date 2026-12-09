#include "reach_skull_live.h"
#include "gen3_post.h"
#include <windows.h>
#include <atomic>
#include <cstdio>

// Timed skulls for Halo: Reach (FX.R2). See reach_skull_live.h. No signature, hook or game write of its own: everything it knows comes from the observer's
// detours, and the only action is one HaloScript post per skull change.
namespace haloap {
    namespace {
        fx::InstanceCounter g_id;                // 0 = no skull support right now; a new value for every module published
        std::atomic<bool> g_startOk{ false };    // a start of this module was observed and S read
        std::atomic<uint64_t> g_start{ 0 };      // S
        std::atomic<bool> g_liveOk{ false };
        std::atomic<uint64_t> g_live{ 0 };       // the live mask as last seen by the observer
        std::atomic<bool> g_postLogged{ false };
    }

    void ReachSkullPublish(uintptr_t module) {
        if (!module || g_id.Now() != 0) return;   // a retry pass over the same module keeps the records valid
        g_postLogged.store(false, std::memory_order_relaxed);
        g_id.Publish();   // no printing here: the observer calls this while it holds the module pinned
    }

    void ReachSkullForget() {
        g_id.Forget();   // first: from here no write passes the identity check
        g_startOk.store(false, std::memory_order_release);
        g_liveOk.store(false, std::memory_order_release);
        g_start.store(0, std::memory_order_relaxed);
        g_live.store(0, std::memory_order_relaxed);
    }

    void ReachSkullNoteStart(bool ok, uint64_t mask) {
        g_start.store(ok ? mask : 0, std::memory_order_relaxed);
        g_live.store(ok ? mask : 0, std::memory_order_relaxed);
        g_liveOk.store(ok, std::memory_order_release);
        g_startOk.store(ok, std::memory_order_release);
    }

    void ReachSkullNoteEnable(bool ok, uint64_t mask) {
        if (ok) g_live.store(mask, std::memory_order_relaxed);
        g_liveOk.store(ok, std::memory_order_release);
    }

    fx::SkullAvail ReachSkullMem::Avail() const { return g_id.Now() != 0 ? fx::SkullAvail::Ready : fx::SkullAvail::NotYet; }
    uint64_t ReachSkullMem::Instance() const { return g_id.Now(); }
    bool ReachSkullMem::StartSeen() const { return g_startOk.load(std::memory_order_acquire); }

    bool ReachSkullMem::Read(int index, uint8_t* out) const {
        if (index < 0 || index >= fx::kReachSkullArraySize || !g_liveOk.load(std::memory_order_acquire)) return false;
        *out = static_cast<uint8_t>((g_live.load(std::memory_order_relaxed) >> index) & 1);
        return true;
    }

    bool ReachSkullMem::MaskOwns(int index) const {
        if (index < 0 || index >= fx::kReachSkullArraySize || !g_startOk.load(std::memory_order_acquire)) return false;
        return ((g_start.load(std::memory_order_relaxed) >> index) & 1) != 0;
    }

    bool ReachSkullMem::Write(int index, uint8_t value) const {
        const uint64_t snap = g_id.Now();   // the identity of the module this write was decided for
        if (snap == 0 || !g_startOk.load(std::memory_order_acquire)) return false;
        char line[160];
        if (!fx::ReachSkullStatement(index, value != 0, line, sizeof(line))) return false;
        if (!g_id.Matches(snap)) return false;   // a reload was observed meanwhile
        const bool ok = Gen3PostHaloScript(gen3post::Game::Reach, line);   // re-checks module identity, anchor and vtable[9]; under SEH
        if (!g_postLogged.exchange(true) || !ok) {
            printf("[reach-skull] post %s on thread %lu: HS: %s\n", ok ? "ok" : "FAILED", GetCurrentThreadId(), line);
        }
        return ok;
    }
}
