#pragma once
#include "../pipe_client.h"
#include "module_observer_logic.h"
#include <windows.h>
#include <atomic>
#include <cstddef>
#include <cstdint>

// Shared plumbing of the observe-only hook sets (Halo 2: h2_observe.cpp, Halo 3: h3_observe.cpp; later ODST / Reach / H4):
// module load / unload / replace detection, unique signature resolution, MinHook install with partial-install rollback,
// bounded retries, integrity check, re-attach, clean uninstall, telemetry sequence numbers and the pipe send.
// A game file owns its signature table, anchors, detours and what each line says; it describes them in an ObserverSpec.
// Lessons kept here (QA 8.H2.7b m2-m5/n1, 8.H3.2 m5): scan and print unpinned under SEH, pin only around MinHook
// create/enable/remove, originals and targets are never nulled, stale MinHook entries of an unmapped image are forgotten
// (MH_ForgetHook) instead of outliving it.
namespace haloap {
namespace obs {

    constexpr int kMaxPatterns = 24;
    constexpr int kMaxHooks = 16;

    // Holds a loader reference on the game DLL for the scope. Used ONLY around MinHook create/enable/remove (MinHook
    // reads and patches without SEH) and the H2 effect post (one short call, SEH inside). Scans and prints run unpinned under SEH (QA 8.H2.7b m4). MCC's own FreeLibrary
    // during the pin only drops its count; the real unload then happens in our destructor, on the worker thread,
    // outside MinHook's freeze window. (The H2 effect post holds the effects lock while pinned: a normal unload is preceded by a
    // teardown message that takes the same lock, so only an unload with no teardown inside the call can reach it, QA F3a m2.)
    struct Pin {
        HMODULE h = nullptr;
        bool Acquire(const char* dll, HMODULE expect) {
            if (!GetModuleHandleExA(0, dll, &h) || h != expect) {
                Release();
                return false;
            }
            return true;
        }
        void Release() {
            if (h) { FreeLibrary(h); h = nullptr; }
        }
        ~Pin() { Release(); }
    };
    // (moved here from module_observer.cpp in F3a: the H2 effect post pins the module around its call too, QA E0 m7)

    // The one MH_CreateHook for every halo1.dll target (CE hooks, kill, effects, skull, shell vtable slots). Same as MH_CreateHook,
    // plus: on MH_ERROR_ALREADY_CREATED (MCC unloaded halo1.dll for another game and mapped it again at the same base, so the old
    // entries were never restored) and the same halo1 build as at the previous install, the stale entry is removed and the hook
    // created again; another build refuses with the original status and a console line. Returns an MH_STATUS (int, 0 = MH_OK).
    // Worker / monitor thread only. `what` names the hook in the console line.
    int CreateHalo1Hook(void* target, void* detour, void** original, const char* what);

    // The switch for the whole feature (launcher config `observe_logging`, default on). Off = no observer installs a hook,
    // and a running one removes its hooks at the next tick.
    void SetObserveLogging(bool on);
    bool ObserveLoggingEnabled();

    // Worker-thread helpers for the games' derive callbacks (all under SEH).
    bool CallAtTargets(const uint8_t* site, const uint8_t* target);  // E8 rel32 at `site` reaches `target`
    // All E8 rel32 call sites to `target` in the executable sections; returns the count (may exceed cap).
    size_t CallSitesInModule(HMODULE h, const uint8_t* target, const uint8_t** out, size_t cap);

    struct DeriveCtx {
        HMODULE h;
        const ModId& id;
        const uint8_t* const* addr;  // resolved signature addresses by pattern index (null = not resolved)
        char* notes;                 // append " ... " sentences to print once ([tag] <notes>)
        size_t noteCap;
    };

    struct ObserverSpec {
        const char* tag;      // telemetry line prefix, "H2"
        const char* logTag;   // console prefix, "h2" -> "[h2] ..."
        const char* dllName;  // "halo2.dll"
        int patCount;         // all signatures (hook targets first, then anchors)
        int hookCount;        // the first hookCount patterns are hook targets
        const char* const* patName;
        const char** const* patText;  // patText[i] points at the signature string of pattern i
        void* const* detours;         // detours[i] for hook i
        // ---- game callbacks (worker thread only) ----
        void (*decorate)(Msg&);              // optional: fields added to every line (H2: tick=)
        void (*derive)(const DeriveCtx&);    // fill still-unknown anchors into the game's pending copy (seeded from the committed ones)
        void (*commit)();                    // publish the pending anchors (called before any jump exists)
        void (*clearAnchors)();              // zero the published anchors
        bool (*anchorsMissing)();            // any published anchor still 0
        void (*report)();                    // console warnings for missing anchors
        void (*installFields)(Msg&);         // anchor flags appended to the "install" line
        bool (*keepWhenLoggingOff)();        // optional: true = the hooks do more than log (lock / checks), so observe_logging=0 must not remove them
    };

    class ModuleObserver {
    public:
        explicit ModuleObserver(const ObserverSpec& spec) : m_spec(spec) {}

        // Worker loop, every ~100 ms. `cur` = GetModuleHandleA(<dll>) (no refcount). Does nothing but a compare when idle.
        void Tick(PipeClient* pipe, HMODULE cur);
        // Removes the hooks when the module is still the one we hooked, forgets them when it is gone. Call before the pipe is freed.
        void Uninstall();

        // Game threads (detours): one bounded line, a SendAsync, nothing else.
        Msg NewMsg(const char* ev);
        void Send(Msg& m);
        // A raw launcher message (MISSION_LOAD: / MISSION_COMPLETE: / CHAPTER:, not a telemetry line) through the same queue, so it keeps
        // its order relative to the telemetry lines. false = the pipe is down (counted in the next line's drop=).
        bool SendRaw(const char* line);
        void AddRet(Msg& m, const char* key, uintptr_t addr);  // module-relative RVA, or "ext"
        void* Orig(int idx) const { return m_orig[idx].load(std::memory_order_acquire); }
        PipeClient* Pipe() const { return m_pipe.load(std::memory_order_acquire); }   // the pipe the detours report on (DeathLink)

    private:
        bool Pass(HMODULE h, int pass);
        void Attach(HMODULE h);
        void CheckIntegrity();
        void RemoveHooks();
        void ForgetModule();
        bool Incomplete() const;
        int CreateAndEnable(int idx, void* target, bool sameBuild);
        void CheckPrologues(bool* intact, int* enabled, int* intactCount) const;

        const ObserverSpec& m_spec;

        // Detour side. Originals and targets are NEVER nulled after uninstall: a game thread still inside a detour must
        // always reach the original (QA 8.H2.7b m1).
        std::atomic<void*> m_orig[kMaxHooks] = {};
        void* m_target[kMaxHooks] = {};
        bool m_on[kMaxHooks] = {};
        std::atomic<PipeClient*> m_pipe{ nullptr };
        std::atomic<uint32_t> m_seq{ 0 };
        std::atomic<uint32_t> m_dropped{ 0 };
        std::atomic<uintptr_t> m_base{ 0 };
        std::atomic<uintptr_t> m_size{ 0 };

        // Worker thread only:
        HMODULE m_mod = nullptr;  // module we attached to (identity below); nullptr = not attached
        ModId m_id;
        int m_tickCount = 0;
        bool m_pinFailPrinted = false;
        const uint8_t* m_addr[kMaxPatterns] = {};
        int m_hits[kMaxPatterns] = {};
        int m_retryStage = 0;  // 0: none yet, 1: ~2 s retry done, 2: ~10 s retry done
        ULONGLONG m_attachTick = 0;
    };

}  // namespace obs
}  // namespace haloap
