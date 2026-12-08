#include "h3_observe.h"
#include "h3_observe_logic.h"
#include "gen3_lock_logic.h"
#include "module_observer.h"
#include "gen3_post.h"
#include "deathlink.h"
#include "gen3_live_logic.h"
#include "gen3_kill_logic.h"
#include "player_reads_logic.h"
#include "../item_handler.h"
#include "shared/h3_map.h"
#include "shared/h3_hostile.h"
#include "shared/ai_event_format.h"
#include <intrin.h>
#include <atomic>
#include <cstdio>
#include <cstdint>
#include <cstring>

// Verified against halo3.dll (build in data/build_fingerprint.json) by tools/shared/check_hooks.py (gate: hook-symbols).
// Evidence: docs/research/h3-base-hooks.md, h3-kill-path.md,
// data/halo3/h3_base_hooks.json, docs/stage-reports/phase8-h3-1-base-hooks-qa.md.
// Observe plus the Halo 3 lock and checks (8.H3.B2, ADR-007): every detour reads, formats, queues a message and calls the original
// exactly once, except main_game_change_immediate, which is called with NULL (the engine's own return to the menu) for a locked
// campaign load on the queued path (user D5; the rule is hooks/gen3_lock_logic.h). Checks sent to the launcher: MISSION_LOAD:,
// MISSION_COMPLETE:, CHAPTER: (never from a locked load, never before the launcher reported the seed: D7).
namespace haloap {

    namespace {
        // ---- signatures (function prologues, address operands wildcarded; identical to data/halo3/h3_base_hooks.json) ----
        // main_game_start(game_options*) -> bool: post-hook; the primary load / map-reset event.
        const char* kStartPattern =
            "4C 8B DC 55 56 57 41 54 41 55 41 56 41 57 48 81 EC 80 00 00 00 49 C7 43 88 FE FF FF FF 49 89 5B 18 48 8B F9 "
            "48 8B 05 ? ? ? ? 44 0F B7 40 58";
        // main_game_change_immediate(game_options* or NULL) -> bool: every load / quit-to-menu goes through it.
        const char* kChangePattern =
            "48 8B C4 57 41 54 41 55 41 56 41 57 48 83 EC 60 48 C7 40 A8 FE FF FF FF 48 89 58 08 48 89 68 18 48 89 70 20 "
            "48 8B F9 33 DB E8 ? ? ? ? 89 84";
        // revert_handler(): checkpoint revert request consumer.
        const char* kRevertPattern =
            "48 8B C4 48 89 ? ? 48 89 ? ? 48 89 ? ? 55 41 55 41 56 48 8B EC 48 83 EC 70 0F B6 0D ? ? ? ? 0F 29 ? ? E8 ? ? ? ? "
            "65 48 8B 04 25";
        // restart_handler(): restart-mission request consumer.
        const char* kRestartPattern =
            "40 53 48 83 EC 20 E8 ? ? ? ? 84 C0 74 ? E8 ? ? ? ? 84 C0 75 ? 48 83 3D ? ? ? ? 00 74 ? 38 05 ? ? ? ? 75 ? 38 05 "
            "? ? ? ?";
        // game_won impl(): sets the level-won byte G[0xfb80]; no once-only guard of its own.
        const char* kWonPattern =
            "48 89 5C ? ? 48 89 74 ? ? 57 48 83 EC 20 E8 ? ? ? ? 33 FF 84 C0 0F 84 ? ? ? ? 8B 0D ? ? ? ? 65 48 8B 04 25 58 "
            "00 00 00 BE 48 00";
        // cinematic_set_title impl(ushort index, float duration): chapter title. A RIP-relative load sits inside the 5 patched
        // bytes (QA 8.H3.1 m4); MinHook relocates it.
        const char* kTitlePattern =
            "48 83 EC 28 8B 15 ? ? ? ? 45 33 C0 65 48 8B 04 25 58 00 00 00 41 B9 A8 00 00 00 48 8B 04 D0 4D 8B 0C 01 49 0F "
            "BF C0 48 8D 14 40 66 41 83 7C";
        // engine slot 3 (engine, int msg, void* ctx): host shell messages. Runs on an MCC thread: no game TLS, ctx never read.
        const char* kShellPattern =
            "48 89 5C 24 08 48 89 74 24 10 57 48 83 EC 20 48 8B F1 49 8B F8 48 81 C1 40 04 00 00 8B DA FF 15 ? ? ? ? 48 8B "
            "D0 48 85 C0 74 ? 48 83 60 10";
        // actor_died(actor handle): real deaths (from unit_die) and ai_kill actor kills.
        const char* kDiedPattern =
            "89 4C ? ? 53 55 56 57 41 54 41 55 41 56 41 57 48 83 EC 38 8B 15 ? ? ? ? 65 48 8B 04 25 58 00 00 00 41 B8 08 00 "
            "00 00 0F 29 7C ? ? 44 8B";
        // actor_delete(actor handle, died): died == 0 is an erase / despawn; died == 1 comes from actor_died only.
        const char* kDeletePattern =
            "88 54 24 10 55 53 56 57 41 54 41 55 41 56 41 57 48 8B EC 48 83 EC 48 44 8B 05 ? ? ? ? 41 83 C9 FF";
        // actor erase worker(actor handle, silent): the erase path of ai_erase / ai_erase_all (0x574530, 0x1e7270) and a few squad paths; it calls
        // actor_delete(actor, 0) at +0x47. An actor_delete(died=0) whose return address is that call is the ERASE line's source (8.H3.K, ADR-010); not hooked.
        const char* kEraseWorkerPattern =
            "48 89 5C ? ? 48 89 74 ? ? 57 48 83 EC 20 44 8B 05 ? ? ? ? 40 8A F2 65 48 8B 04 25 58 00 00 00 33 D2 41 B9 08";
        // ---- not hooked: anchors only ----
        // main_game_reset_map(char): its call to main_game_start is the map-reset return address.
        const char* kResetMapPattern =
            "40 55 57 41 54 41 56 41 57 48 8D AC 24 80 04 FF FF B8 80 FC 00 00 E8 ? ? ? ? 48 2B E0 48 C7 44 24 58 FE FF FF "
            "FF 48 89 9C 24 C0 FC 00 00 48";
        // main_game_change_update(): per-frame queue consumer (queued loads, the next mission after a win).
        const char* kUpdatePattern =
            "40 56 48 83 EC 20 80 3D ? ? ? ? 00 0F 84 ? ? ? ? E8 ? ? ? ? 84 C0 0F 85 ? ? ? ? E8 ? ? ? ? 84 C0 74 ? BA 04 00 "
            "00 00 48 8D";
        // checkpoint_options_apply(): a checkpoint "continue" into other options calls change_immediate from here.
        const char* kCkptPattern =
            "48 8B C4 48 89 ? ? 48 89 ? ? 48 89 ? ? 48 89 ? ? 41 56 48 83 EC 20 BF 01 00 00 00 48 8D 99 38 01 00 00 40 88 B9 "
            "39 01 00 00 4D 8B F1 C6";
        // main_game_return_to_menu(): builds a mode-3 options block and calls change_immediate.
        const char* kMenuPattern =
            "40 53 B8 90 FB 00 00 E8 ? ? ? ? 48 2B E0 48 C7 44 24 20 FE FF FF FF E8 ? ? ? ? 8B D8 89 84 24 A0 FB 00 00 E8 ? "
            "? ? ? 33 C9 E8 ? ?";
        // game_difficulty_get_real_impl(): its first instruction loads the DLL's own _tls_index; never hooked.
        const char* kDiffPattern =
            "8B 0D ? ? ? ? 65 48 8B 04 25 58 00 00 00 BA 48 00 00 00 48 8B 04 C8 48 8B 0C 02 B8 01 00 00 00 38 41 10 75 ? 0F "
            "B7 81 6C 01 00 00 C3 CC CC";
        // unit_die(uint unit, short dmg_type, vec*, ?, char): its call to actor_died is the kill discriminator; HOOKED since DL5c (ADR-008): the
        // player's death, which never reaches actor_died (the player has no actor).
        const char* kUnitDiePattern =
            "48 89 5C 24 10 48 89 6C 24 18 48 89 74 24 20 57 41 54 41 55 41 56 41 57 48 81 EC C0 01 00 00 44 8B 15 ? ? ? ?";
        // ai_kill's per-actor worker: only its call to actor_died is used (script-kill discriminator); not hooked.
        const char* kAiKillPattern =
            "48 89 5C ? ? 48 89 6C ? ? 48 89 74 ? ? 57 48 83 EC 20 44 8B 0D ? ? ? ? 40 8A FA 65 48 8B 04 25 58 00 00 00 41 "
            "8A E8";

        // RIP-relative operand inside a matched function: offset of the instruction, opcode bytes (opLen of them), disp32 follows
        // the opcode, instruction length = opLen + 4 (+ 0 for these loads / stores).
        struct RipOp { size_t offset; uint8_t op[3]; size_t opLen; };
        constexpr RipOp kTlsIndexOp = { 0x0, { 0x8B, 0x0D, 0x00 }, 2 };   // difficulty impl: mov ecx,[_tls_index]
        constexpr RipOp kScnPtrOp   = { 0x24, { 0x48, 0x8B, 0x05 }, 3 };  // main_game_start: mov rax,[scenario tag pointer]

        // Call-site facts: (function start + offset) = E8 rel32 to the stated callee. Checked at install, fail closed; re-verified
        // offline by tests/test_h3_observe.py.
        constexpr size_t kStartFromChangeCall = 0x386;  // main_game_change_immediate -> main_game_start   (fresh load)
        constexpr size_t kStartFromResetCall = 0x2A6;   // main_game_reset_map -> main_game_start          (map reset)
        constexpr size_t kChangeFromUpdateCall = 0x13A; // main_game_change_update -> change_immediate     (queued change)
        constexpr size_t kChangeFromCkptCall = 0x8F;    // checkpoint_options_apply -> change_immediate
        constexpr size_t kChangeFromMenuCall = 0x5C;    // main_game_return_to_menu -> change_immediate
        constexpr size_t kDiedFromUnitDieCall = 0x358;  // unit_die -> actor_died          (real death)
        constexpr size_t kDiedFromAiKillCall = 0xA8;    // ai_kill actor worker -> actor_died (script kill)
        constexpr size_t kDeleteFromEraseCall = 0x47;   // actor erase worker -> actor_delete(actor, 0)   (V: disassembly of 0x560aa8, 0x560aef)
        constexpr size_t kCallLen = 5;
        constexpr size_t kStartCallSites = 2;           // main_game_start has exactly two direct callers

        // Struct fields read (V in the research docs; pinned by tests/test_h3_observe.py where the bytes allow).
        constexpr int kOptsMode = 0x00, kOptsCampaign = 0x3C, kOptsMapId = 0x40, kOptsPath = 0x44, kOptsPathChars = 0x104,
                      kOptsZoneSet = 0x148, kOptsDifficulty = 0x15C, kOptsInsertion = 0x15E;
        constexpr int kTlsGlobals = 0x48, kTlsActors = 0x08, kDataArrayElems = 0x48;
        constexpr int kGMode = 0x10, kGDifficulty = 0x16C, kGActive = 0xFB70, kGWon = 0xFB80;
        constexpr int kScnCampaign = 0x08, kScnMapId = 0x0C;
        // kActorTeam: actor+0x20, i16, written by actor_set_team 0x55e6a0 from squad+0x24 / the character table / unit+0x174 (V decompile); that it is the
        // scenario team enum (default 0 .. unused15) is H, checked by the first playtest (ADR-010).
        constexpr int kActorTeam = 0x20;
        constexpr int kActorUnit = 0x14, kActorSquad = 0x30, kActorChar = 0x5C, kActorSubA = 0x6C, kActorState = 0x300, kActorSubState = 0x302;
        constexpr uint32_t kActorSize = 0xAA0;
        constexpr uint32_t kWonRepeatLogCap = 4;

        // ---- hook table (order of enum, kPatName, kPatText and kDetours must agree: tests/test_h3_observe.py checks the source) ----
        enum Pat { P_START, P_CHANGE, P_REVERT, P_RESTART, P_WON, P_TITLE, P_SHELL, P_DIED, P_DELETE, P_UNIT_DIE,
                   P_RESET_MAP, P_UPDATE, P_CKPT, P_MENU, P_DIFF, P_AI_KILL, P_ERASE, P_COUNT };
        constexpr int kHookCount = P_RESET_MAP;  // the first ten patterns are hook targets (unit_die since DL5c: the player's death)
        const char* const kPatName[P_COUNT] = { "game_start", "change_immediate", "revert", "restart", "game_won", "title",
                                                "shell_msg", "actor_died", "actor_delete", "unit_die", "reset_map", "change_update",
                                                "checkpoint_apply", "return_to_menu", "difficulty", "ai_kill", "erase_worker" };
        const char** const kPatText[P_COUNT] = { &kStartPattern, &kChangePattern, &kRevertPattern, &kRestartPattern, &kWonPattern,
                                                 &kTitlePattern, &kShellPattern, &kDiedPattern, &kDeletePattern, &kUnitDiePattern,
                                                 &kResetMapPattern, &kUpdatePattern, &kCkptPattern, &kMenuPattern, &kDiffPattern,
                                                 &kAiKillPattern, &kEraseWorkerPattern };

        // ---- state ---------------------------------------------------------------------------------------------
        // Anchors written by the worker thread (obs::ModuleObserver commits them before a hook is enabled), read by detours.
        std::atomic<uintptr_t> g_tlsVar{ 0 }, g_scnVar{ 0 };  // addresses of the game's _tls_index and scenario-tag pointer variables
        // absolute return addresses (0 = unknown)
        std::atomic<uintptr_t> g_loadRet{ 0 }, g_resetRet{ 0 }, g_queueRet{ 0 }, g_ckptRet{ 0 }, g_menuRet{ 0 },
                               g_killRet{ 0 }, g_aiKillRet{ 0 }, g_eraseRet{ 0 };
        std::atomic<int32_t> g_lastShell{ INT32_MIN };
        std::atomic<uint32_t> g_shellRep{ 0 };
        std::atomic<uint32_t> g_wonRep{ 0 };
        std::atomic<uint32_t> g_eraseCount{ 0 };
        std::atomic<uint32_t> g_killsSent{ 0 }, g_erasesSent{ 0 };   // kill-check lines sent since attach (the install line / logs)

        // Halo 3 lock and checks (hooks/gen3_lock_logic.h). All of it is reset at attach and detach (ClearAnchors): a flag left over from
        // the previous halo3.dll would act on the next mission.
        const gen3::Traits kTraits = { h3::kTag, 3, 1, "levels\\solo\\", kH3Missions, sizeof(kH3Missions) / sizeof(kH3Missions[0]) };
        gen3::LoadGate g_gate;
        std::atomic<void*> g_engine{ nullptr };      // the engine object, from the first slot-3 message (the quit sequence needs it)
        std::atomic<int> g_curMap{ -1 };             // map id of the last load this module saw start; -1 = none (attach-late, nothing yet)
        std::atomic<int> g_sentMap{ -1 };
        // DeathLink (DL5c): is the running load a campaign mission this game plays, and was it won (deaths after game_won are ignored until the next load)
        dl::Gen3Live g_dl;
        void DlLive(bool live) { DeathLinkSetLive(dl::LiveGame::H3, live); }            // map id MISSION_LOAD was sent for: no other check is sent for any other map

        // The shared lifecycle (module watch, scan, install, retries, integrity, reattach, uninstall, line numbering, send).
        extern obs::ModuleObserver g_obs;

        // ---- SEH helpers: plain C functions, no objects with destructors ----------------------------------------
        // The RIP-relative operand at fn+offset must carry the expected opcode; returns the address of the variable it refers to,
        // or 0 (fail closed) when the bytes differ or the target is outside the module image.
        uintptr_t ResolveRip(const uint8_t* fn, const RipOp& r, uintptr_t base, uintptr_t size) {
            if (!fn) return 0;
            __try {
                const uint8_t* ins = fn + r.offset;
                if (memcmp(ins, r.op, r.opLen) != 0) return 0;
                int32_t disp;
                memcpy(&disp, ins + r.opLen, sizeof(disp));
                auto target = reinterpret_cast<uintptr_t>(ins + r.opLen + 4 + disp);
                return (target >= base && target < base + size) ? target : 0;
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
                return 0;
            }
        }

        // fn+off is `E8 rel32` to `callee`: returns the return address (fn+off+5), else 0.
        uintptr_t VerifiedRet(const uint8_t* fn, size_t off, const uint8_t* callee) {
            if (!fn || !callee || !obs::CallAtTargets(fn + off, callee)) return 0;
            return reinterpret_cast<uintptr_t>(fn + off + kCallLen);
        }

        // ---- reads done inside the detours (all under SEH; never writes) --------------------------------------------
        // This thread's TLS block of halo3.dll: tls[_tls_index]. Only valid on a game thread (the MCC-owned shell thread has none).
        bool TlsBlock(const uint8_t** block) {
            uintptr_t var = g_tlsVar.load(std::memory_order_relaxed);
            if (!var) return false;
            __try {
                uint32_t idx = *reinterpret_cast<const uint32_t*>(var);
                auto tls = reinterpret_cast<void* const*>(__readgsqword(0x58));
                if (!tls) return false;
                *block = static_cast<const uint8_t*>(tls[idx]);
                return *block != nullptr;
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
                return false;
            }
        }

        struct StartInfo {
            bool ok = false;
            int mode = -1, camp = -1, map = -1, zs = -1, diff = -1, ins = -1;
            char path[40] = {};
        };
        void ReadStart(const uint8_t* opts, StartInfo* out) {
            if (!opts) return;
            __try {
                out->mode = *(opts + kOptsMode);
                out->camp = *reinterpret_cast<const int32_t*>(opts + kOptsCampaign);
                out->map = *reinterpret_cast<const int32_t*>(opts + kOptsMapId);
                out->zs = *reinterpret_cast<const int16_t*>(opts + kOptsZoneSet);
                out->diff = *reinterpret_cast<const int16_t*>(opts + kOptsDifficulty);
                out->ins = *reinterpret_cast<const int16_t*>(opts + kOptsInsertion);
                char p[kOptsPathChars + 1];
                int n = 0;
                for (; n < kOptsPathChars; n++) {
                    p[n] = *reinterpret_cast<const char*>(opts + kOptsPath + n);
                    if (!p[n]) break;
                }
                p[n] = 0;
                h3::SanitizePathTail(p, static_cast<size_t>(n), out->path, sizeof(out->path));
                out->ok = true;
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
            }
        }

        struct GInfo {
            bool ok = false;
            int mode = -1, diff = -1, active = -1, won = -1;
        };
        void ReadGlobals(GInfo* out) {
            const uint8_t* block;
            if (!TlsBlock(&block)) return;
            __try {
                const uint8_t* g = *reinterpret_cast<const uint8_t* const*>(block + kTlsGlobals);
                if (!g) return;
                out->mode = *(g + kGMode);
                out->diff = *reinterpret_cast<const int16_t*>(g + kGDifficulty);
                out->active = *(g + kGActive);
                out->won = *(g + kGWon);
                out->ok = true;
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
            }
        }

        // The loaded scenario tag's campaign / map id (the second, independent identity source).
        bool ReadScenario(int* camp, int* map) {
            uintptr_t var = g_scnVar.load(std::memory_order_relaxed);
            if (!var) return false;
            __try {
                const uint8_t* s = *reinterpret_cast<const uint8_t* const*>(var);
                if (!s) return false;
                *camp = *reinterpret_cast<const int32_t*>(s + kScnCampaign);
                *map = *reinterpret_cast<const int32_t*>(s + kScnMapId);
                return true;
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
                return false;
            }
        }

        struct ActorInfo {
            bool ok = false, saltOk = false;
            uint32_t unit = 0xFFFFFFFF, squad = 0xFFFFFFFF, ch = 0, suba = 0;
            int state = -1, sub = -1, team = -1;
        };
        void ReadActor(uint32_t handle, ActorInfo* out) {
            if (handle == 0xFFFFFFFFu) return;
            const uint8_t* block;
            if (!TlsBlock(&block)) return;
            __try {
                const uint8_t* hdr = *reinterpret_cast<const uint8_t* const*>(block + kTlsActors);
                if (!hdr) return;
                const uint8_t* data = *reinterpret_cast<const uint8_t* const*>(hdr + kDataArrayElems);
                const uint8_t* a = h3::DataElement(data, handle, kActorSize, &out->saltOk);
                if (!a) return;
                out->unit = *reinterpret_cast<const uint32_t*>(a + kActorUnit);
                out->squad = *reinterpret_cast<const uint32_t*>(a + kActorSquad);
                out->ch = *reinterpret_cast<const uint32_t*>(a + kActorChar);
                out->suba = *reinterpret_cast<const uint32_t*>(a + kActorSubA);
                out->state = *reinterpret_cast<const int16_t*>(a + kActorState);
                out->sub = *reinterpret_cast<const int16_t*>(a + kActorSubState);
                out->team = *reinterpret_cast<const int16_t*>(a + kActorTeam);
                out->ok = true;
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
                out->ok = false;
            }
        }

        // ---- message plumbing (a bounded snprintf and SendAsync, nothing else) -------------------------------------
        obs::Msg NewMsg(const char* ev) { return g_obs.NewMsg(ev); }
        void Send(obs::Msg& m) { g_obs.Send(m); }
        void AddRet(obs::Msg& m, const char* key, uintptr_t addr) { g_obs.AddRet(m, key, addr); }

        void AddScenario(obs::Msg& m) {
            int c, id;
            if (ReadScenario(&c, &id)) m.Add("scn=%d/%d", c, id);
            else m.Add("scn=-");
        }

        template <class Fn>
        Fn Orig(int idx) { return reinterpret_cast<Fn>(g_obs.Orig(idx)); }

        // ---- checks for the launcher (MISSION_LOAD / MISSION_COMPLETE / CHAPTER) ------------------------------------------------
        // Only for a seed that plays Halo 3 (the launcher reported On), only from an unlocked load, and only for the map whose
        // MISSION_LOAD was sent: the launcher tags CHAPTER / COMPLETE with the last MISSION_LOAD, so a title from a load it never heard
        // of (attached late, locked) must not go out with a stale mission.
        bool SeedOn() { return GetMissionAccess().State(kTraits.digit) == gen3::Report::On; }

        // The map the game is running now: the scenario tag (independent of the options), else the load this module saw start.
        int CurrentMap() {
            int c, id;
            if (ReadScenario(&c, &id) && c == kTraits.campaign) return id;
            return g_curMap.load(std::memory_order_relaxed);
        }

        void SendLoadCheck(const StartInfo& s, bool suppressed) {
            if (suppressed || !s.ok || s.camp != kTraits.campaign || !SeedOn()) return;
            const Gen3MissionRow* row = gen3::FindByMap(kTraits, s.map);
            if (!row) return;
            char buf[160];
            gen3::FormatMissionLoad(buf, sizeof(buf), kTraits, *row, s.diff);
            if (g_obs.SendRaw(buf)) g_sentMap.store(s.map, std::memory_order_relaxed);
        }

        void SendCompleteCheck(const Gen3MissionRow& row) {
            char buf[64];
            snprintf(buf, sizeof(buf), "MISSION_COMPLETE: %s", row.code);
            g_obs.SendRaw(buf);
        }

        void SendChapterCheck(unsigned idx) {
            char buf[32];
            snprintf(buf, sizeof(buf), "CHAPTER:%u", idx);
            g_obs.SendRaw(buf);
        }

        // The CE-proven quit sequence (pause, teardown, resume) through engine slot 3's ORIGINAL (never our own detour). SEH: the engine
        // object can be gone if the module is being unloaded; a fault just means "not injected".
        bool CallQuitSequence(void (*fn)(void*, int, void*), void* engine) {
            __try {
                fn(engine, 0x0, nullptr);
                fn(engine, 0xD, nullptr);
                fn(engine, 0x1, nullptr);
                return true;
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
                return false;
            }
        }

        // ---- kill checks for the launcher (KILL: / ERASE: lines, 8.H3.K, ADR-010) ---------------------------------------------
        // The rules are hooks/gen3_kill_logic.h (native-tested). Only for a seed that plays Halo 3, only from an unlocked load, and only for the map whose
        // MISSION_LOAD was sent (the launcher tags every event with its last MISSION_LOAD). `kill` = a unit_die death, false = an erase-worker erase.
        // Returns the verdict for the caller's log line; sends the line when it is Count. Reads only; everything unknown means "not counted".
        gen3kill::Why CountActor(bool kill, uint32_t handle, const ActorInfo& a, uint32_t unitFlagsEkf) {
            if (!SeedOn() || g_gate.Suppressed()) return gen3kill::Why::NoRow;
            const int map = CurrentMap();
            if (map < 0 || g_sentMap.load(std::memory_order_relaxed) != map) return gen3kill::Why::NoRow;
            const Gen3HostileRow* row = gen3kill::FindRow(kH3Hostile, sizeof(kH3Hostile) / sizeof(kH3Hostile[0]), map);
            gen3kill::Actor ga;
            ga.ok = a.ok; ga.saltOk = a.saltOk; ga.unit = a.unit; ga.squad = a.squad; ga.ch = a.ch; ga.team = a.team;
            const gen3kill::Why why = gen3kill::Decide(row, ga, kill, unitFlagsEkf);
            if (why != gen3kill::Why::Count) return why;
            char buf[256];
            const int n = gen3kill::FormatLine(buf, sizeof(buf), kill, kTraits.digit, handle, ga, GetCurrentThreadId());
            if (n <= 0 || static_cast<size_t>(n) >= sizeof(buf) || !g_obs.SendRaw(buf)) return gen3kill::Why::Unreadable;   // never count what was not sent
            (kill ? g_killsSent : g_erasesSent).fetch_add(1, std::memory_order_relaxed);
            return why;
        }

        // The unit object's kill flags of a dying actor, normalised like the DeathLink send (0 not scripted, 0x20 scripted unit_kill, 0xFF unreadable).
        uint32_t UnitKillFlags(const ActorInfo& a) {
            const uint8_t* block = nullptr;
            uint32_t flags = 0;
            const bool ok = a.ok && a.unit != 0xFFFFFFFFu && TlsBlock(&block) && pr::SafeObjectFlags(block, pr::kH3Objects, a.unit, &flags);
            return dl::NormalizeKillFlags(dl::LiveGame::H3, flags, ok);
        }

        // ---- detours -------------------------------------------------------------------------------------------
        typedef bool (*StartFn)(void*);
        typedef bool (*ChangeFn)(void*);
        typedef void (*VoidFn)();
        typedef void (*TitleFn)(uint16_t, float);
        typedef void (*ShellFn)(void*, int, void*);
        typedef void (*DiedFn)(uint32_t);
        typedef uint64_t (*DeleteFn)(uint64_t, uint64_t, uint64_t, uint64_t);

        // Post-hook: the options pointer is the load being started (its difficulty is read from the argument, never from the
        // game globals that still hold the previous load's value until the original has run: QA phase5.5 M1).
        bool DetourStart(void* opts) {
            const uintptr_t ret = reinterpret_cast<uintptr_t>(_ReturnAddress());
            StartInfo s;
            ReadStart(static_cast<const uint8_t*>(opts), &s);  // before: the original must not be able to change what we report
            const bool r = Orig<StartFn>(P_START)(opts);
            h3::StartKind kind = h3::ClassifyStart(ret, g_loadRet.load(std::memory_order_relaxed), g_resetRet.load(std::memory_order_relaxed));
            if (kind != h3::StartKind::Other) g_eraseCount.store(0, std::memory_order_relaxed);
            // The lock flag of this load (set by DetourChange) is consumed here: true = a locked load that was let through (quit mode).
            const bool suppressed = g_gate.OnStart(kind, GetTickCount64());   // arms the quit with its deadline already stored (QA B2 m1)
            if (kind != h3::StartKind::Other) {   // DeathLink live state: a Load decides it, a Reset (revert / restart) keeps it
                const bool gate = !suppressed && s.ok && s.mode == 1 && s.camp == kTraits.campaign && gen3::FindByMap(kTraits, s.map) != nullptr;
                DlLive(g_dl.OnStart(kind == h3::StartKind::Load, gate) && !suppressed);
            }
            if (kind == h3::StartKind::Load) {
                g_curMap.store(s.ok ? s.map : -1, std::memory_order_relaxed);
                g_sentMap.store(-1, std::memory_order_relaxed);
                SendLoadCheck(s, suppressed);
            }
            GInfo g;
            ReadGlobals(&g);
            obs::Msg m = NewMsg("start");
            m.Add("kind=%s ok=%d", h3::StartKindName(kind), r ? 1 : 0);
            if (suppressed) m.Add("sup=1");
            AddRet(m, "ret", ret);
            if (s.ok) m.Add("mode=%d camp=%d map=%d diff=%d zs=%d ins=%d", s.mode, s.camp, s.map, s.diff, s.zs, s.ins);
            else m.Add("mode=- camp=- map=- diff=- zs=- ins=-");
            m.Add("gdiff=%d gmode=%d", g.ok ? g.diff : -1, g.ok ? g.mode : -1);
            AddScenario(m);
            m.Add("path=%s", s.path[0] ? s.path : "-");
            Send(m);
            return r;
        }

        // Pre-hook of every load / quit-to-menu: logs the request (and its caller) before the engine acts on it.
        bool DetourChange(void* opts) {
            const uintptr_t ret = reinterpret_cast<uintptr_t>(_ReturnAddress());
            StartInfo s;
            ReadStart(static_cast<const uint8_t*>(opts), &s);
            h3::ChangeSrc src = h3::ClassifyChangeSrc(ret, g_queueRet.load(std::memory_order_relaxed),
                                                      g_ckptRet.load(std::memory_order_relaxed), g_menuRet.load(std::memory_order_relaxed));
            // The lock rule (user D5 / D7, QA B0 M3): decided here, logged with the line, acted on below.
            gen3::ChangeIn in;
            in.optsNull = opts == nullptr;
            in.readable = s.ok;
            in.mode = s.mode; in.camp = s.camp; in.map = s.map;
            in.src = src;
            const gen3::ChangeOut out = g_gate.OnChange(in, kTraits, GetMissionAccess());
            DlLive(g_dl.OnChange());   // every load request ends the running mission for DeathLink (the Start that follows decides the next)
            obs::Msg m = NewMsg("change");
            m.Add("src=%s", h3::ChangeSrcName(src));
            AddRet(m, "ret", ret);
            if (!opts) m.Add("null=1 quit=1");
            else if (s.ok) {
                m.Add("mode=%d camp=%d map=%d diff=%d", s.mode, s.camp, s.map, s.diff);
                if (h3::IsQuit(false, s.mode)) m.Add("quit=1");
                m.Add("path=%s", s.path[0] ? s.path : "-");
            } else m.Add("mode=- bad=1");
            if (out.n) m.Add("lock=%s why=%s n=%d", gen3::ActionName(out.action), gen3::WhyName(out.why), out.n);
            Send(m);
            if (out.action == gen3::Action::Null) {
                printf("[h3] blocked: mission %d (%s), the load is refused and MCC goes back to its menu\n", out.n, gen3::WhyName(out.why));
                return Orig<ChangeFn>(P_CHANGE)(nullptr);  // the engine's own return to the menu: native on the queued path
            }
            if (out.action == gen3::Action::QuitAfterLoad)
                printf("[h3] locked mission %d (%s) on a path where NULL is not safe: the load finishes, then it quits to the menu\n", out.n, gen3::WhyName(out.why));
            return Orig<ChangeFn>(P_CHANGE)(opts);
        }

        void SendSignal(const char* ev, uintptr_t ret) {
            GInfo g;
            ReadGlobals(&g);
            obs::Msg m = NewMsg(ev);
            AddRet(m, "ret", ret);
            m.Add("gdiff=%d gmode=%d", g.ok ? g.diff : -1, g.ok ? g.mode : -1);
            AddScenario(m);
            Send(m);
        }

        // Revert also runs for the game_revert of a skipped cutscene: log only.
        void DetourRevert() {
            SendSignal("revert", reinterpret_cast<uintptr_t>(_ReturnAddress()));
            Orig<VoidFn>(P_REVERT)();
        }

        void DetourRestart() {
            SendSignal("restart", reinterpret_cast<uintptr_t>(_ReturnAddress()));
            Orig<VoidFn>(P_RESTART)();
        }

        // A win (the function has no once-only guard of its own, two callers): the engine's level-won byte read BEFORE the call is the
        // once-per-start truth. A pool mission of a seed that plays Halo 3 sends MISSION_COMPLETE (never from a locked load) and arms
        // quit-after-complete: the next queued load is refused like a locked one (ADR-007 d5). What follows a win is logged (change
        // lines with lock=null why=afterwin) because it was not seen in the observe session.
        void DetourWon() {
            const uintptr_t ret = reinterpret_cast<uintptr_t>(_ReturnAddress());
            GInfo g;
            ReadGlobals(&g);  // before: the original sets G[0xfb80]
            const int map = CurrentMap();
            Orig<VoidFn>(P_WON)();
            const int was = g.ok ? g.won : -1;
            const Gen3MissionRow* row = gen3::FindByMap(kTraits, map);
            const bool arm = row && gen3::IsPool(*row) && SeedOn();
            const gen3::LoadGate::WonOut w = g_gate.OnWon(was, arm);
            bool sent = false;
            if (w.send && g_sentMap.load(std::memory_order_relaxed) == map) {
                SendCompleteCheck(*row);
                sent = true;
                printf("[h3] mission complete: %s\n", row->code);
            }
            const uint32_t rep = was == 0 ? 0 : g_wonRep.load(std::memory_order_relaxed);
            const h3::WonDecision d = h3::DecideWon(was, rep, kWonRepeatLogCap);
            if (d.first) g_wonRep.store(0, std::memory_order_relaxed);
            else g_wonRep.fetch_add(1, std::memory_order_relaxed);
            if (d.first) DlLive(g_dl.OnWon());   // deaths after game_won (and the revert that follows) are not sent
            if (!d.log) return;
            obs::Msg m = NewMsg("won");
            m.Add("first=%d was=%d", d.first ? 1 : 0, was);
            if (w.first && arm) m.Add("sent=%d%s", sent ? 1 : 0, g_gate.Suppressed() ? " sup=1" : "");
            if (!d.first) m.Add("rep=%u", rep + 1);
            m.Add("mode=%d gdiff=%d", g.ok ? g.mode : -1, g.ok ? g.diff : -1);
            AddRet(m, "ret", ret);
            AddScenario(m);
            Send(m);
        }

        void DetourTitle(uint16_t idx, float dur) {
            const int map = CurrentMap();
            const Gen3MissionRow* row = gen3::FindByMap(kTraits, map);
            const bool suppressed = g_gate.Suppressed();
            const bool send = !suppressed && row && gen3::IsPool(*row) && SeedOn() && g_sentMap.load(std::memory_order_relaxed) == map;
            obs::Msg m = NewMsg("title");
            m.Add("idx=%u dur=%.2f", static_cast<unsigned>(idx), static_cast<double>(dur));
            if (suppressed) m.Add("sup=1");
            AddScenario(m);
            Send(m);
            if (send) SendChapterCheck(idx);   // the launcher maps (mission, idx) to a chapter location; the title is not yet shown here
            Orig<TitleFn>(P_TITLE)(idx, dur);
        }

        // Quits a locked load that was let through: the sequence goes through engine slot 3's original, from the worker tick or, when
        // the engine object is only known from the next MCC message, from that message (R: B3 checks it returns MCC to its menu).
        void InjectQuit(const char* via) {
            void* engine = g_engine.load(std::memory_order_acquire);
            if (!engine) return;
            ShellFn fn = Orig<ShellFn>(P_SHELL);
            if (!fn || !g_gate.TakeQuit(GetTickCount64())) return;   // due only after the settle time; a second try after kQuitRetryMs if the engine did not quit
            const bool ok = CallQuitSequence(fn, engine);
            obs::Msg m = NewMsg("lock_quit");
            m.Add("via=%s ok=%d", via, ok ? 1 : 0);
            Send(m);
            printf("[h3] locked mission: quit sequence sent (%s, %s)\n", via, ok ? "ok" : "failed");
        }

        void SendShell(int msg, uintptr_t ret, uint32_t rep, bool flush) {
            obs::Msg m = NewMsg("shell");
            m.Add("msg=%d", msg);
            if (ret) AddRet(m, "ret", ret);
            if (rep) m.Add("rep=%u", rep);
            if (flush) m.Add("flush=1");
            Send(m);
        }

        // Engine slot 3 runs on an MCC thread: no game TLS here, and ctx is never touched (it is an MCC-owned pointer for
        // ids 0x10-0x13 / 0x18; QA 8.H3.1 m5). Coalescing as in the Halo 2 set; pause (0/1), UI (2-4), quit (0xD) are never coalesced.
        void DetourShell(void* engine, int msg, void* ctx) {
            const uintptr_t ret = reinterpret_cast<uintptr_t>(_ReturnAddress());
            const bool always = msg == 0 || msg == 1 || msg == 2 || msg == 3 || msg == 4 || msg == 0xD;
            if (dl::Gen3Live::EndsMission(msg)) DlLive(g_dl.OnShell(msg));   // host: mission over / quit to the menu
            g_engine.store(engine, std::memory_order_release);
            Gen3NoteEngine(gen3post::Game::H3, engine);  // the DeathLink post channel (DL5a); a compare unless it changed
            g_gate.NoteShell(msg);  // MCC's own teardown makes a pending quit redundant
            int32_t prev = g_lastShell.exchange(msg, std::memory_order_relaxed);
            if (always) {
                uint32_t rep = g_shellRep.exchange(0, std::memory_order_relaxed);
                if (rep && prev != INT32_MIN && prev != msg) SendShell(prev, 0, rep, true);
                SendShell(msg, ret, 0, false);
            } else if (prev != msg) {
                uint32_t rep = g_shellRep.exchange(0, std::memory_order_relaxed);
                if (rep && prev != INT32_MIN) SendShell(prev, 0, rep, true);
                SendShell(msg, ret, 0, false);
            } else {
                uint32_t c = g_shellRep.fetch_add(1, std::memory_order_relaxed) + 1;
                if (h3::ShellRepeatDue(c)) SendShell(msg, ret, c, false);
            }
            Orig<ShellFn>(P_SHELL)(engine, msg, ctx);
            if (gen3::ShellMayInject(msg) && g_gate.QuitPending()) InjectQuit("shell");
        }

        void AddActor(obs::Msg& m, uint32_t handle, const ActorInfo& a) {
            m.Add("ah=%x", handle);
            if (a.ok) {
                m.Add("unit=%x sq=%x ch=%x sub=%x st=%d/%d team=%d%s", a.unit, a.squad, a.ch, a.suba, a.state, a.sub, a.team, a.saltOk ? "" : " salt=bad");
            } else {
                m.Add("unit=- bad=1");
            }
        }

        void DetourDied(uint32_t handle) {
            const uintptr_t ret = reinterpret_cast<uintptr_t>(_ReturnAddress());
            ActorInfo a;
            ReadActor(handle, &a);  // before: the original frees the actor
            GInfo g;
            ReadGlobals(&g);
            const uint32_t ekf = UnitKillFlags(a);  // before: the original frees the actor and its unit
            Orig<DiedFn>(P_DIED)(handle);
            h3::DeathKind kind = h3::ClassifyDeath(ret, g_killRet.load(std::memory_order_relaxed), g_aiKillRet.load(std::memory_order_relaxed));
            // Only a real death (unit_die, verified return address) can count; ai_kill and unverified sources never do (QUESTIONS #5/#9/#11, ADR-010).
            gen3kill::Why why = gen3kill::Why::NoRow;
            if (kind == h3::DeathKind::Kill) why = CountActor(true, handle, a, ekf);
            obs::Msg m = NewMsg("died");
            m.Add("kind=%s", h3::DeathKindName(kind));
            if (kind == h3::DeathKind::Kill) m.Add("kc=%s ekf=%02x", gen3kill::WhyName(why), ekf);
            AddRet(m, "src", ret);
            AddActor(m, handle, a);
            m.Add("gdiff=%d", g.ok ? g.diff : -1);
            AddScenario(m);
            Send(m);
        }

        // All four argument registers are passed through untouched; only died == 0 (an erase / despawn) is reported.
        uint64_t DetourDelete(uint64_t a1, uint64_t a2, uint64_t a3, uint64_t a4) {
            const uintptr_t ret = reinterpret_cast<uintptr_t>(_ReturnAddress());
            if (static_cast<uint8_t>(a2) != 0) return Orig<DeleteFn>(P_DELETE)(a1, a2, a3, a4);
            const uint32_t handle = static_cast<uint32_t>(a1);
            const uint32_t count = g_eraseCount.fetch_add(1, std::memory_order_relaxed) + 1;
            // only the erase worker's call counts (ai_erase / ai_erase_all; not creation failure, re-attach, despawn or migration): ADR-010
            const uintptr_t eraseRet = g_eraseRet.load(std::memory_order_relaxed);
            const bool fromWorker = eraseRet != 0 && ret == eraseRet;
            if (!fromWorker && !h3::EraseLogDue(count)) return Orig<DeleteFn>(P_DELETE)(a1, a2, a3, a4);
            ActorInfo a;
            ReadActor(handle, &a);  // before: the original frees the actor
            const uint64_t r = Orig<DeleteFn>(P_DELETE)(a1, a2, a3, a4);
            gen3kill::Why why = gen3kill::Why::NoRow;
            if (fromWorker) why = CountActor(false, handle, a, 0);
            if (!h3::EraseLogDue(count) && why != gen3kill::Why::Count) return r;
            obs::Msg m = NewMsg("erase");
            AddRet(m, "src", ret);
            AddActor(m, handle, a);
            if (fromWorker) m.Add("worker=1 kc=%s", gen3kill::WhyName(why));
            m.Add("cnt=%u", count);
            Send(m);
            return r;
        }

        typedef uint64_t (*UnitDieFn)(uint64_t, uint64_t, uint64_t, uint64_t, uint64_t);
        // unit_die: a pre-hook; the local player's death is reported (reads only), then all five arguments go to the original exactly once and
        // its result is returned unchanged.
        uint64_t DetourUnitDie(uint64_t unit, uint64_t a2, uint64_t a3, uint64_t a4, uint64_t a5) {
            const uint8_t* block;
            if (TlsBlock(&block)) DeathLinkGen3UnitDie(g_obs.Pipe(), dl::LiveGame::H3, block, static_cast<uint32_t>(unit));
            return Orig<UnitDieFn>(P_UNIT_DIE)(unit, a2, a3, a4, a5);
        }

        void* const kDetours[kHookCount] = { reinterpret_cast<void*>(DetourStart), reinterpret_cast<void*>(DetourChange),
                                             reinterpret_cast<void*>(DetourRevert), reinterpret_cast<void*>(DetourRestart),
                                             reinterpret_cast<void*>(DetourWon), reinterpret_cast<void*>(DetourTitle),
                                             reinterpret_cast<void*>(DetourShell), reinterpret_cast<void*>(DetourDied),
                                             reinterpret_cast<void*>(DetourDelete), reinterpret_cast<void*>(DetourUnitDie) };

        // ---- anchors and the observer description (worker thread only) -------------------------------------------
        // Derived anchors are computed into a pending copy (seeded from the published ones) and published by Commit,
        // pinned and before any jump exists.
        struct Derived {
            uintptr_t tlsVar = 0, scnVar = 0, loadRet = 0, resetRet = 0, queueRet = 0, ckptRet = 0, menuRet = 0, killRet = 0, aiKillRet = 0, eraseRet = 0;
        };

        // Fills only the fields that are still 0, from the resolved signature addresses (installed targets included: every
        // anchor sits beyond the 5 patched bytes, or in an unhooked function). Everything under SEH; nothing is committed here.
        void ComputeDerived(HMODULE h, const obs::ModId& id, const uint8_t* const* a, Derived* d, char* notes, size_t noteCap) {
            if (!d->tlsVar) d->tlsVar = ResolveRip(a[P_DIFF], kTlsIndexOp, id.base, id.size);
            if (!d->scnVar) d->scnVar = ResolveRip(a[P_START], kScnPtrOp, id.base, id.size);
            if (!d->killRet) d->killRet = VerifiedRet(a[P_UNIT_DIE], kDiedFromUnitDieCall, a[P_DIED]);
            if (!d->aiKillRet) d->aiKillRet = VerifiedRet(a[P_AI_KILL], kDiedFromAiKillCall, a[P_DIED]);
            if (!d->eraseRet) d->eraseRet = VerifiedRet(a[P_ERASE], kDeleteFromEraseCall, a[P_DELETE]);
            if (!d->queueRet) d->queueRet = VerifiedRet(a[P_UPDATE], kChangeFromUpdateCall, a[P_CHANGE]);
            if (!d->ckptRet) d->ckptRet = VerifiedRet(a[P_CKPT], kChangeFromCkptCall, a[P_CHANGE]);
            if (!d->menuRet) d->menuRet = VerifiedRet(a[P_MENU], kChangeFromMenuCall, a[P_CHANGE]);
            // main_game_start has exactly two direct callers: change_immediate (load) and reset_map (reset), both at the stated offsets.
            if (!d->loadRet && a[P_CHANGE] && a[P_RESET_MAP] && a[P_START]) {
                const uint8_t* sites[4] = {};
                size_t n = obs::CallSitesInModule(h, a[P_START], sites, 4);
                uintptr_t l = VerifiedRet(a[P_CHANGE], kStartFromChangeCall, a[P_START]);
                uintptr_t r = VerifiedRet(a[P_RESET_MAP], kStartFromResetCall, a[P_START]);
                if (n == kStartCallSites && l && r) { d->loadRet = l; d->resetRet = r; }
                else snprintf(notes + strlen(notes), noteCap - strlen(notes), "main_game_start has %zu direct callers (expected %zu) or the call offsets differ: starts not classified. ", n, kStartCallSites);
            }
        }

        Derived g_pending;

        void Derive(const obs::DeriveCtx& c) {
            Derived& d = g_pending;
            d.tlsVar = g_tlsVar; d.scnVar = g_scnVar; d.loadRet = g_loadRet; d.resetRet = g_resetRet; d.queueRet = g_queueRet;
            d.ckptRet = g_ckptRet; d.menuRet = g_menuRet; d.killRet = g_killRet; d.aiKillRet = g_aiKillRet; d.eraseRet = g_eraseRet;
            ComputeDerived(c.h, c.id, c.addr, &d, c.notes, c.noteCap);
        }

        void Commit() {
            const Derived& d = g_pending;
            g_tlsVar = d.tlsVar; g_scnVar = d.scnVar; g_loadRet = d.loadRet; g_resetRet = d.resetRet; g_queueRet = d.queueRet;
            g_ckptRet = d.ckptRet; g_menuRet = d.menuRet; g_killRet = d.killRet; g_aiKillRet = d.aiKillRet; g_eraseRet = d.eraseRet;
        }

        void ClearAnchors() {
            g_gate.Reset();  // per-load flags, attach and detach (ADR-007 d8): the lock state of the old module must not outlive it
            g_engine = nullptr; g_curMap = -1; g_sentMap = -1;
            Gen3ClearEngine(gen3post::Game::H3);
            DlLive(g_dl.Reset());
            g_wonRep = 0; g_lastShell = INT32_MIN; g_shellRep = 0;
            g_tlsVar = 0; g_scnVar = 0;
            g_loadRet = 0; g_resetRet = 0; g_queueRet = 0; g_ckptRet = 0; g_menuRet = 0; g_killRet = 0; g_aiKillRet = 0; g_eraseRet = 0;
            g_killsSent = 0; g_erasesSent = 0; g_eraseCount = 0;
        }

        bool AnchorsMissing() {
            return !g_tlsVar.load() || !g_scnVar.load() || !g_loadRet.load() || !g_resetRet.load() || !g_queueRet.load() ||
                   !g_ckptRet.load() || !g_menuRet.load() || !g_killRet.load() || !g_aiKillRet.load() || !g_eraseRet.load();
        }

        void Report() {
            if (!g_tlsVar.load()) printf("[h3] _tls_index not resolved: no game-globals / actor reads (gdiff=-, unit=-)\n");
            if (!g_loadRet.load()) printf("[h3] main_game_start callers not verified: starts are reported as kind=other\n");
            if (!g_killRet.load()) printf("[h3] unit_die -> actor_died link not verified: deaths are reported as kind=unknown, no kill check is sent\n");
            if (!g_eraseRet.load()) printf("[h3] erase worker -> actor_delete link not verified: no ERASE kill check is sent\n");
        }

        // QA B0 m5: the module can attach (100 ms poll) after a mission already started (continue / quickstart). No change was seen, so the
        // rule runs now on the scenario tag: a locked mission is marked locked (no events, quit after the fact); an allowed one sends
        // no MISSION_LOAD, so no check leaves for it either. Logged as late=1 on the install line.
        void CheckAttachLate(obs::Msg& ins) {
            int c, id;
            if (g_curMap.load() != -1 || !ReadScenario(&c, &id) || c != kTraits.campaign) return;
            const Gen3MissionRow* row = gen3::FindByMap(kTraits, id);
            if (!row) return;
            g_curMap = id;
            const bool locked = gen3::IsPool(*row) && !GetMissionAccess().Allowed(kTraits, row->n);
            DlLive(g_dl.OnAttachLate(!locked));   // attached after the mission started: it is live now unless a lock quits it
            g_gate.OnAttachLate(locked, GetTickCount64());
            ins.Add("late=1 map=%d lock=%d", id, locked ? 1 : 0);
        }

        void InstallFields(obs::Msg& ins) {
            CheckAttachLate(ins);
            ins.Add("tls=%d scn=%d load=%d reset=%d queue=%d ckpt=%d menu=%d kill=%d aikill=%d erase=%d", g_tlsVar.load() ? 1 : 0,
                    g_scnVar.load() ? 1 : 0, g_loadRet.load() ? 1 : 0, g_resetRet.load() ? 1 : 0, g_queueRet.load() ? 1 : 0,
                    g_ckptRet.load() ? 1 : 0, g_menuRet.load() ? 1 : 0, g_killRet.load() ? 1 : 0, g_aiKillRet.load() ? 1 : 0, g_eraseRet.load() ? 1 : 0);
            // DEATHLINK_CAPS for Halo 3 (flushed by the next tick): send needs the TLS index (player reads); the post channel is verified per post.
            const bool tlsOk = g_tlsVar.load() != 0;
            DeathLinkReportCaps(nullptr, dl::LiveGame::H3, tlsOk, tlsOk, tlsOk ? "ok" : "no_tls_index");
        }

        // observe_logging=0 must not switch off the lock or the checks of a seed that plays Halo 3 (the launcher reported On; QA B2 m3).
        // For a seed without Halo 3 (H3_OFF) or before the report, nothing changes: the hooks are not installed.
        bool KeepWhenLoggingOff() { return SeedOn() || DeathLinkSeedOn(); }   // the lock / checks of a Halo 3 seed, or DeathLink (QA M1)

        const obs::ObserverSpec kSpec = { h3::kTag, "h3", "halo3.dll", P_COUNT, kHookCount, kPatName, kPatText, kDetours,
                                          nullptr, Derive, Commit, ClearAnchors, AnchorsMissing, Report, InstallFields, KeepWhenLoggingOff };
        obs::ModuleObserver g_obs(kSpec);
    }  // namespace

    bool H3Loaded() { return GetModuleHandleA("halo3.dll") != nullptr; }

    void H3Tick(PipeClient* pipe) {
        HMODULE cur = GetModuleHandleA("halo3.dll");  // no refcount: a compare only
        g_obs.Tick(pipe, cur);
        if (cur && g_gate.QuitPending()) InjectQuit("tick");  // a locked load that was let through quits to the menu (worker thread)
    }

    void UninstallH3Observe() {
        g_obs.Uninstall();
    }

}  // namespace haloap
