#include "h2_skull_live.h"
#include "skull_live.h"
#include <windows.h>
#include <atomic>
#include <cstdint>
#include <cstdio>

// Timed skulls for Halo 2 (F3b). See h2_skull_live.h. Everything the engine side needs is in h2_observe.cpp's anchors; this file adds
// no signature of its own.
namespace haloap {
    namespace {
        fx::InstanceCounter g_id;                 // 0 = no skull support right now; a new value for every module published, even at the same base
        std::atomic<bool> g_attempted{ false };   // a Commit ran for the current module
        std::atomic<uint64_t> g_attemptMs{ 0 };   // when the first Commit of this module ran (the Unsupported grace period starts here, QA m4)
        std::atomic<uintptr_t> g_mask{ 0 };       // address of the saved MCC skull mask, 0 = unresolved
        std::atomic<uintptr_t> g_array{ 0 };
        std::atomic<uintptr_t> g_module{ 0 };
        fx::StartGate g_gate;                     // survives nothing but the module: reset in H2SkullForget only
        std::atomic<uint64_t> g_armedMs{ 0 };
        fx::InflightCounter g_inflight;           // applies (0x38a00 / SetActiveSkulls) inside their detour
        std::atomic<bool> g_writeLogged{ false };
    }

    void H2SkullPublish(uintptr_t arrayAddr, uintptr_t module, uintptr_t maskAddr) {
        if (!g_attempted.exchange(true, std::memory_order_acq_rel)) g_attemptMs.store(GetTickCount64(), std::memory_order_relaxed);
        if (!arrayAddr || !module) return;
        if (g_id.Now() != 0) return;  // a retry pass over the same module: keep the records valid
        g_array.store(arrayAddr, std::memory_order_release);
        g_module.store(module, std::memory_order_release);
        g_mask.store(maskAddr, std::memory_order_release);
        g_writeLogged.store(false, std::memory_order_relaxed);
        const uint64_t inst = g_id.Publish();
        printf("[h2-skull] array %p, saved mask %p%s, module %p, instance %llu\n", reinterpret_cast<void*>(arrayAddr), reinterpret_cast<void*>(maskAddr),
               maskAddr ? "" : " (unresolved: ownership from the array byte only)", reinterpret_cast<void*>(module), static_cast<unsigned long long>(inst));
    }

    void H2SkullForget() {
        g_id.Forget();  // first (M1): from here no write passes the identity check
        g_attempted.store(false, std::memory_order_release);
        g_attemptMs.store(0, std::memory_order_relaxed);
        g_mask.store(0, std::memory_order_release);
        g_array.store(0, std::memory_order_release);
        g_module.store(0, std::memory_order_release);
        g_gate.OnLoad(false);
        g_armedMs.store(0, std::memory_order_relaxed);
        g_inflight.Reset();
    }

    void H2SkullMarkStart(bool campaign) {
        g_armedMs.store(GetTickCount64(), std::memory_order_relaxed);
        g_gate.OnLoad(campaign);
    }

    // The scope counts the apply after the original returns (only after a campaign arm: menu / engine-launch applies are ignored) and
    // always leaves the in-flight count, also when the original unwinds (QA m2). On an unwind it still counts as an apply: the engine
    // may have reset the array, which is what the gate guards against.
    H2SkullApplyScope::H2SkullApplyScope() { g_inflight.Begin(GetTickCount64()); }
    H2SkullApplyScope::~H2SkullApplyScope() { g_gate.OnApply(); g_inflight.End(); }
    uint64_t H2SkullArmedApplies() { return g_gate.Count(); }

    fx::SkullAvail H2SkullMem::Avail() const {
        if (g_id.Now() != 0) return fx::SkullAvail::Ready;
        return fx::AvailFor(false, g_attempted.load(std::memory_order_acquire), g_attemptMs.load(std::memory_order_relaxed), GetTickCount64());
    }
    uint64_t H2SkullMem::Instance() const { return g_id.Now(); }

    bool H2SkullMem::StartSeen() const {
        if (g_inflight.Busy(GetTickCount64())) return false;
        if (g_gate.Seen()) return true;
        return fx::StartSettled(g_gate.Armed(), g_armedMs.load(std::memory_order_relaxed), GetTickCount64());
    }

    namespace {
        // Plain C helper (no object with a destructor) so __try is allowed.
        bool ReadQwordSeh(const volatile uint64_t* p, uint64_t* out) {
            __try { *out = *p; return true; } __except (EXCEPTION_EXECUTE_HANDLER) { return false; }
        }
    }

    bool H2SkullMem::Read(int index, uint8_t* out) const {
        const uint64_t snap = g_id.Now();
        if (index < 0 || index >= fx::kH2SkullArraySize || snap == 0) return false;
        const uintptr_t arr = g_array.load(std::memory_order_acquire);  // one snapshot (F2b m5)
        const uintptr_t mod = g_module.load(std::memory_order_acquire);
        if (!arr || !mod || reinterpret_cast<uintptr_t>(GetModuleHandleA("halo2.dll")) != mod || !g_id.Matches(snap)) return false;
        return SkullReadByte(reinterpret_cast<const volatile uint8_t*>(arr) + index, out);
    }

    bool H2SkullMem::Write(int index, uint8_t value) const {
        const uint64_t snap = g_id.Now();  // the identity of the module this write was decided for (a reload at the same base differs)
        if (index < 0 || index >= fx::kH2SkullArraySize || snap == 0) return false;
        const uintptr_t arr = g_array.load(std::memory_order_acquire);
        const uintptr_t mod = g_module.load(std::memory_order_acquire);
        if (!arr || !mod) return false;
        // checked right before the store: the base is still mapped (a cheap extra) and, the real identity, no unload / reload was observed (M1, QA m5)
        if (reinterpret_cast<uintptr_t>(GetModuleHandleA("halo2.dll")) != mod || !g_id.Matches(snap)) return false;
        if (!g_writeLogged.exchange(true)) {
            printf("[h2-skull] first write on thread %lu: array %p module %p, applies since the campaign start %llu, armed %llu ms ago, apply in flight %d\n",
                   GetCurrentThreadId(), reinterpret_cast<void*>(arr), reinterpret_cast<void*>(mod),
                   static_cast<unsigned long long>(g_gate.Count()), static_cast<unsigned long long>(GetTickCount64() - g_armedMs.load(std::memory_order_relaxed)),
                   g_inflight.Count());
        }
        return SkullWriteByte(reinterpret_cast<volatile uint8_t*>(arr) + index, value);
    }

    bool H2SkullMem::MaskOwns(int index) const {
        const uint64_t snap = g_id.Now();
        const uintptr_t mask = g_mask.load(std::memory_order_acquire);
        const uintptr_t mod = g_module.load(std::memory_order_acquire);
        if (snap == 0 || !mask || !mod || reinterpret_cast<uintptr_t>(GetModuleHandleA("halo2.dll")) != mod || !g_id.Matches(snap)) return false;
        uint64_t m = 0;
        if (!ReadQwordSeh(reinterpret_cast<const volatile uint64_t*>(mask), &m)) return false;
        return fx::H2MaskOwns(m, index);
    }
}
