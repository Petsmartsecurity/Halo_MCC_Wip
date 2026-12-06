#include "gen3_post.h"
#include "module_observer.h"
#include "../pattern_scan.h"
#include <windows.h>
#include <atomic>
#include <cstdio>
#include <mutex>

namespace haloap {
    namespace {
        using gen3post::Game;
        using gen3post::Verdict;

        struct Seen {
            std::atomic<uintptr_t> engine{ 0 };
            std::atomic<uintptr_t> mod{ 0 };   // base of the game module when the engine was seen
        };
        Seen g_seen[gen3post::kGameCount];

        std::mutex g_mutex;                                   // the anchor cache and the last printed verdict
        gen3post::AnchorCache g_anchor[gen3post::kGameCount];
        int g_lastVerdict[gen3post::kGameCount] = { -1, -1, -1 };

        int Idx(Game g) { return static_cast<int>(g); }

        // vtable[9] of the engine object, SEH-guarded (plain C: no objects with destructors). 0 / 0 when unreadable.
        void ReadSlot(uintptr_t engine, uintptr_t* vtable, uintptr_t* slot) {
            *vtable = 0;
            *slot = 0;
            __try {
                const uintptr_t vt = *reinterpret_cast<const uintptr_t*>(engine);
                if (!vt) return;
                *vtable = vt;
                *slot = *reinterpret_cast<const uintptr_t*>(vt + gen3post::kSlotOffset);
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
                *vtable = 0;
                *slot = 0;
            }
        }

        typedef void (*PostFn)(void* engine, const char* line);
        bool CallSlot(uintptr_t fn, uintptr_t engine, const char* line) {
            __try {
                reinterpret_cast<PostFn>(fn)(reinterpret_cast<void*>(engine), line);
                return true;
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
                return false;
            }
        }

        // Every check of a post. With the verdict Ok, *fn / *engine are the call and `pin` holds the module.
        Verdict Evaluate(Game game, obs::Pin& pin, uintptr_t* fn, uintptr_t* engine) {
            const gen3post::Spec& spec = gen3post::SpecOf(game);
            Seen& s = g_seen[Idx(game)];
            const uintptr_t eng = s.engine.load(std::memory_order_acquire);
            const uintptr_t seenIn = s.mod.load(std::memory_order_acquire);
            const uintptr_t live = reinterpret_cast<uintptr_t>(GetModuleHandleA(spec.dll));   // no refcount: a compare
            if (!eng) return Verdict::NoEngine;
            if (!live || seenIn != live) return Verdict::ModuleChanged;
            if (!pin.Acquire(spec.dll, reinterpret_cast<HMODULE>(live))) return Verdict::ModuleChanged;
            uintptr_t anchor;
            {
                std::lock_guard<std::mutex> lock(g_mutex);
                gen3post::AnchorCache& c = g_anchor[Idx(game)];
                if (c.Need(live)) {
                    int hits = 0;
                    void* p = FindUniquePatternInModule(reinterpret_cast<HMODULE>(live), spec.anchor, &hits);
                    c.Set(live, hits == 1 ? reinterpret_cast<uintptr_t>(p) : 0);
                    printf("[gen3post] %s: slot-9 anchor %s (base+0x%zx)\n", spec.dll, hits == 1 ? "found" : "NOT found / ambiguous",
                           hits == 1 ? reinterpret_cast<uintptr_t>(p) - live : static_cast<size_t>(0));
                }
                anchor = c.Addr(live);
            }
            uintptr_t vtable, slot;
            ReadSlot(eng, &vtable, &slot);
            const Verdict v = gen3post::Check(eng, seenIn, live, anchor, vtable, slot);
            if (v == Verdict::Ok) { *fn = slot; *engine = eng; }
            return v;
        }

        void Note(Game game, Verdict v) {
            std::lock_guard<std::mutex> lock(g_mutex);
            int& last = g_lastVerdict[Idx(game)];
            if (last == static_cast<int>(v)) return;
            last = static_cast<int>(v);
            printf("[gen3post] %s: post channel %s\n", gen3post::SpecOf(game).dll, gen3post::VerdictName(v));
        }
    }

    void Gen3NoteEngine(Game game, void* engine) {
        Seen& s = g_seen[Idx(game)];
        const uintptr_t e = reinterpret_cast<uintptr_t>(engine);
        if (s.engine.load(std::memory_order_relaxed) == e && s.mod.load(std::memory_order_relaxed)) return;
        s.mod.store(reinterpret_cast<uintptr_t>(GetModuleHandleA(gen3post::SpecOf(game).dll)), std::memory_order_release);
        s.engine.store(e, std::memory_order_release);
    }

    void Gen3ClearEngine(Game game) {
        Seen& s = g_seen[Idx(game)];
        s.engine.store(0, std::memory_order_release);
        s.mod.store(0, std::memory_order_release);
        std::lock_guard<std::mutex> lock(g_mutex);
        g_anchor[Idx(game)].Reset();
        g_lastVerdict[Idx(game)] = -1;
    }

    bool Gen3CanPost(Game game) {
        obs::Pin pin;
        uintptr_t fn = 0, engine = 0;
        const Verdict v = Evaluate(game, pin, &fn, &engine);
        Note(game, v);
        return v == Verdict::Ok;
    }

    bool Gen3PostHaloScript(Game game, const char* command) {
        char line[gen3post::kLineMax];
        if (!gen3post::FormatLine(command, line, sizeof(line))) return false;
        obs::Pin pin;   // the module cannot unload between the checks and the end of the call
        uintptr_t fn = 0, engine = 0;
        const Verdict v = Evaluate(game, pin, &fn, &engine);
        Note(game, v);
        if (v != Verdict::Ok) return false;
        return CallSlot(fn, engine, line);
    }
}
