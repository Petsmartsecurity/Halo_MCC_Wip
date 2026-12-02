#include "skull_live.h"
#include "../minhook/MinHook.h"
#include "../pattern_scan.h"
#include <windows.h>
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include "module_observer.h"

// Timed skulls for Halo CE (ADR-006 6). Research docs/research/timed-skulls.md, QA docs/stage-reports/phase8-fx-F2a-qa.md.
// Everything is found by unique signature in halo1.dll (build 2025.08.16.178512.1); tools/h1/check_effect_natives.py (gate
// `effect-natives`) re-resolves both and pins the array RVA, and checks every skull name against the engine's own
// `debug_ice_cream_flavor_status_<name>` globals, so an MCC update that moves anything fails the gate instead of the game.
//
// Co-op: coopHold (effect_queue.h Gate) is still never set, so a skull is written in a co-op game as well. CE co-op is not
// supported by this mod; the H2 co-op hold is F3 (QA M4).

namespace haloap {
    namespace {
        // 0xb220a8: the skull query (id <= 0x1f). Its last load is `mov al,[rbx+rsi+disp32]`, rsi = the image base: disp32 = the
        // active array's RVA (QA F2a "CE anchor"). Its first compare is `cmp qword [rip+x],0`: the query's own off-switch (m6).
        const char* kPatSkullQuery =
            "48 89 5C 24 08 56 48 83 EC 20 83 F9 1F 77 ? 48 83 3D ? ? ? ? 00 75 ? 48 63 D9 48 8D 35 ? ? ? ? 48 8B CB 48 03 C9 "
            "80 BC ? ? ? ? ? 00 74 ? 80 3D ? ? ? ? 00 75 ? E8 ? ? ? ? 84 C0 74 ? 8A 84 ? ? ? ? ?";
        // 0x835e0: the game-start apply of MCC's skull mask (sets array bytes, never clears). Only called from the start function.
        const char* kPatSkullStart =
            "83 3D ? ? ? ? 01 C7 05 ? ? ? ? 00 00 00 00 0F 85 ? ? ? ? 48 8B 0D ? ? ? ? BA 01 00 00 00 0F B6 05 ? ? ? ? F6 C1 01 0F 45 C2 "
            "F6 C1 02 88 05";
        constexpr int kSkullPatLen = 76;       // tokens of kPatSkullQuery; the disp32 of the final load is its last 4 bytes
        constexpr int kSkullLeaOff = 28;       // lea rsi,[rip+disp32] (48 8D 35): must land on the image base
        constexpr int kSkullGateOff = 15;      // cmp qword ptr [rip+disp32],0 (48 83 3D ... 00): the query's off-switch, logged only

        std::atomic<uint64_t> g_instance{ 0 };       // 0 = no skull support right now; a new value for every successful install
        uint64_t g_instanceCounter = 0;
        std::atomic<bool> g_attempted{ false };
        HMODULE g_module = nullptr;
        volatile uint8_t* g_array = nullptr;
        const volatile uint64_t* g_gate = nullptr;
        void* g_startTarget = nullptr;
        fx::StartGate g_gateStart;                   // game-start applies after a campaign load (QA M2, F2b m2); kept across a same-module reinstall
        bool g_writeLogged = false;

        // 0x835e0 is `void f(void)` (QA F2b: leaf, reads only globals, one caller 0xac49b8 that keeps nothing in volatile registers).
        typedef void (*StartFn)();
        StartFn g_origStart = nullptr;

        // Post-observer: the original runs first, then the apply counts as fired (if a campaign load armed the gate).
        void DetourSkullStart() {
            if (g_origStart) g_origStart();
            g_gateStart.OnApply();
        }

        // Plain C helpers (no objects with destructors) so __try is allowed.
        bool ReadByteSeh(const volatile uint8_t* p, uint8_t* out) {
            __try { *out = *p; return true; } __except (EXCEPTION_EXECUTE_HANDLER) { return false; }
        }
        bool WriteByteSeh(volatile uint8_t* p, uint8_t v) {
            __try { InterlockedExchange8(reinterpret_cast<volatile CHAR*>(p), static_cast<CHAR>(v)); return true; }
            __except (EXCEPTION_EXECUTE_HANDLER) { return false; }
        }
        bool ReadQwordSeh(const volatile uint64_t* p, uint64_t* out) {
            __try { *out = *p; return true; } __except (EXCEPTION_EXECUTE_HANDLER) { return false; }
        }

        bool InWritableData(HMODULE h, const void* p, size_t len) {
            auto dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(h);
            auto nt = reinterpret_cast<const IMAGE_NT_HEADERS*>(reinterpret_cast<const uint8_t*>(h) + dos->e_lfanew);
            auto sec = IMAGE_FIRST_SECTION(nt);
            const uint8_t* b = static_cast<const uint8_t*>(p);
            for (unsigned i = 0; i < nt->FileHeader.NumberOfSections; i++) {
                const uint8_t* s = reinterpret_cast<const uint8_t*>(h) + sec[i].VirtualAddress;
                const uint32_t chars = sec[i].Characteristics;
                if ((chars & IMAGE_SCN_MEM_WRITE) && !(chars & IMAGE_SCN_MEM_EXECUTE) && b >= s && b + len <= s + sec[i].Misc.VirtualSize) return true;
            }
            return false;
        }

        const uint8_t* Find(HMODULE h, const char* pat, const char* name) {
            int hits = 0;
            const uint8_t* p = static_cast<const uint8_t*>(FindUniquePatternInModule(h, pat, &hits));
            if (!p) printf("[skull-live] signature %s: %s\n", name, hits ? "ambiguous (2+ matches)" : "not found");
            return p;
        }
    }

    static bool InstallImpl() {
        if (g_instance.load() != 0) return true;
        HMODULE h = GetModuleHandleA("halo1.dll");
        if (!h) return false;
        const uint8_t* q = Find(h, kPatSkullQuery, "SkullQuery");
        const uint8_t* st = Find(h, kPatSkullStart, "SkullStart");
        if (!q || !st) { printf("[skull-live] signatures missing: timed skulls are off this session\n"); return false; }
        auto dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(h);
        auto nt = reinterpret_cast<const IMAGE_NT_HEADERS*>(reinterpret_cast<const uint8_t*>(h) + dos->e_lfanew);
        // lea rsi must be the image base (the array is addressed image-relative), and the final load must be a movzx from [rbx+rsi+disp]
        if (q[kSkullLeaOff] != 0x48 || q[kSkullLeaOff + 1] != 0x8D || q[kSkullLeaOff + 2] != 0x35) { printf("[skull-live] lea rsi not where expected\n"); return false; }
        int32_t leaDisp;
        std::memcpy(&leaDisp, q + kSkullLeaOff + 3, 4);
        if (q + kSkullLeaOff + 7 + leaDisp != reinterpret_cast<const uint8_t*>(h)) { printf("[skull-live] lea rsi is not the image base\n"); return false; }
        uint32_t arrRva;
        std::memcpy(&arrRva, q + kSkullPatLen - 4, 4);
        if (!fx::ArrayFitsImage(arrRva, nt->OptionalHeader.SizeOfImage)) { printf("[skull-live] array rva %x outside the image\n", arrRva); return false; }
        volatile uint8_t* arr = reinterpret_cast<volatile uint8_t*>(reinterpret_cast<uint8_t*>(h) + arrRva);
        if (!InWritableData(h, const_cast<const uint8_t*>(arr), fx::kCeSkullArraySize)) { printf("[skull-live] array %x is not in a writable data section\n", arrRva); return false; }
        // the query's off-switch global (log only)
        const uint64_t* gate = nullptr;
        if (q[kSkullGateOff] == 0x48 && q[kSkullGateOff + 1] == 0x83 && q[kSkullGateOff + 2] == 0x3D) {
            int32_t gd;
            std::memcpy(&gd, q + kSkullGateOff + 3, 4);
            gate = reinterpret_cast<const uint64_t*>(q + kSkullGateOff + 8 + gd);
        }
        g_gateStart.OnLoad(false);  // a fresh module: nothing seen yet (a same-module reinstall never gets here, F2b m1)
        if (obs::CreateHalo1Hook(const_cast<uint8_t*>(st), reinterpret_cast<void*>(DetourSkullStart), reinterpret_cast<void**>(&g_origStart), "skull-live") != MH_OK ||
            MH_EnableHook(const_cast<uint8_t*>(st)) != MH_OK) {
            printf("[skull-live] MinHook failed on the start apply: timed skulls are off this session\n");
            MH_RemoveHook(const_cast<uint8_t*>(st));
            g_origStart = nullptr;
            return false;
        }
        g_startTarget = const_cast<uint8_t*>(st);
        g_module = h;
        g_array = arr;
        g_gate = gate;
        g_writeLogged = false;
        g_instance.store(++g_instanceCounter, std::memory_order_release);
        printf("[skull-live] array %p (rva %x), start apply %p, module %p, instance %llu\n", const_cast<uint8_t*>(arr), arrRva, st, h,
               static_cast<unsigned long long>(g_instanceCounter));
        return true;
    }

    bool SkullReadByte(const volatile uint8_t* p, uint8_t* out) { return ReadByteSeh(p, out); }
    bool SkullWriteByte(volatile uint8_t* p, uint8_t value) { return WriteByteSeh(p, value); }

    bool InstallSkullLive() {  // idempotent: a live same-module install is kept (InstallImpl returns at once)
        const bool ok = InstallImpl();
        g_attempted.store(true, std::memory_order_release);
        return ok;
    }

    bool UninstallSkullLive() {
        // Same module still mapped (engine-object reinstall): keep everything, so no start-apply is missed during the re-scan and the
        // records of a running effect stay restorable (QA F2b m1, m6). A same-base reload within one poll cannot be told apart (m5).
        if (g_instance.load(std::memory_order_acquire) != 0 && g_module && GetModuleHandleA("halo1.dll") == g_module) return false;
        g_instance.store(0, std::memory_order_release);  // first: from here no write can pass the identity check (M1)
        g_attempted.store(false, std::memory_order_release);
        if (g_startTarget) {
            MH_DisableHook(g_startTarget);
            MH_RemoveHook(g_startTarget);
        }
        g_startTarget = nullptr;
        g_origStart = nullptr;
        g_array = nullptr;
        g_gate = nullptr;
        g_module = nullptr;
        return true;
    }

    void SkullLiveMarkMissionLoad(bool campaign) {
        g_gateStart.OnLoad(campaign);
        printf("[skull-live] mission load (%s): start-apply gate %s, %llu apply(s) ignored so far (menu starts)\n", campaign ? "campaign" : "not a campaign mission",
               campaign ? "armed" : "off", static_cast<unsigned long long>(g_gateStart.Ignored()));
    }

    fx::SkullAvail SkullLiveMem::Avail() const {
        if (g_instance.load(std::memory_order_acquire) != 0) return fx::SkullAvail::Ready;
        return g_attempted.load(std::memory_order_acquire) ? fx::SkullAvail::Unsupported : fx::SkullAvail::NotYet;
    }
    uint64_t SkullLiveMem::Instance() const { return g_instance.load(std::memory_order_acquire); }
    bool SkullLiveMem::StartSeen() const { return g_gateStart.Seen(); }

    bool SkullLiveMem::Read(int index, uint8_t* out) const {
        volatile uint8_t* const arr = g_array;  // one snapshot: an uninstall on another thread may null it (F2b m5)
        if (index < 0 || index >= fx::kCeSkullArraySize || g_instance.load() == 0 || !arr) return false;
        if (GetModuleHandleA("halo1.dll") != g_module) return false;
        return ReadByteSeh(arr + index, out);
    }

    bool SkullLiveMem::Write(int index, uint8_t value) const {
        const uint64_t inst = g_instance.load(std::memory_order_acquire);
        volatile uint8_t* const arr = g_array;  // one snapshot (F2b m5)
        if (index < 0 || index >= fx::kCeSkullArraySize || inst == 0 || !arr) return false;
        // identity re-checked right before the store: the module must still be the mapped one we resolved (M1)
        if (GetModuleHandleA("halo1.dll") != g_module) return false;
        if (!g_writeLogged) {
            g_writeLogged = true;
            uint64_t gateVal = 0;
            const bool gateOk = g_gate && ReadQwordSeh(g_gate, &gateVal);
            printf("[skull-live] first write on thread %lu: array %p module %p, query off-switch %s%llx, start applies since the load %llu\n", GetCurrentThreadId(),
                   const_cast<uint8_t*>(arr), g_module, gateOk ? "" : "unreadable ", static_cast<unsigned long long>(gateVal),
                   static_cast<unsigned long long>(g_gateStart.Count()));
        }
        return WriteByteSeh(arr + index, value);
    }
}
