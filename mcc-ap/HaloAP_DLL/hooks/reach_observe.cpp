#include "reach_observe.h"
#include "reach_observe_logic.h"
#include "reach_skull_logic.h"
#include "gen3_lock_logic.h"
#include "module_observer.h"
#include "gen3_post.h"
#include "deathlink.h"
#include "effects.h"
#include "reach_skull_live.h"
#include "gen3_live_logic.h"
#include "gen3_kill_logic.h"
#include "player_reads_logic.h"
#include "../item_handler.h"
#include "shared/reach_map.h"
#include "shared/reach_hostile.h"
#include <intrin.h>
#include <atomic>
#include <cstdio>
#include <cstdint>
#include <cstring>

// Verified against haloreach.dll (build in data/build_fingerprint.json) by tools/shared/check_hooks.py (gate: hook-symbols).
// Evidence: docs/research/reach-base-hooks.md and its QA docs/stage-reports/phase8-reach-R1-qa.md, data/reach/reach_base_hooks.json.
// 8.REACH.O (observe) + 8.REACH.B (ADR-007 Reach addendum): every detour reads, formats, queues one telemetry line and calls the original
// exactly once with every argument it was given, returning the original's value, EXCEPT the change_immediate lock: a locked campaign load on
// the queued path calls the original once with NULL instead (the engine's own return to the menu; D5/D7/D9). Nothing is written to game memory.
// Checks for the launcher (MISSION_LOAD / MISSION_COMPLETE / REACH_CHAPTER) leave only for a seed that plays Reach, from an unlocked load of
// a pool map, and only under the Reach RunGate (campaign map id + game type 3 + mode 1): Firefight / multiplayer are untouched.
namespace haloap {

    namespace {
        // ---- signatures (function prologues, address operands wildcarded; identical to data/reach/reach_base_hooks.json) ----
        // game_start(game_options*) -> bool: post-hook.
        const char* kStartPattern =
            "48 8B C4 57 41 55 41 56 48 81 EC 80 00 00 00 48 C7 40 A8 FE FF FF FF 48 89 58 10 48 89 68 18 48 89 70 20 48 8B F9 48 81 C1 48 01 00";
        // change_immediate(game_options* or NULL) -> bool: every load / quit-to-menu goes through it.
        const char* kChangePattern =
            "48 8B C4 57 41 54 41 57 48 83 EC 60 48 C7 40 B8 FE FF FF FF 48 89 58 08 48 89 70 20 48 8B F9 33 DB E8 ? ? ? ? 89 84 24 88 00 00";
        // revert (checkpoint_load, void(uint flags ECX)): called from the pending-request pump and from the game-end handler.
        const char* kRevertPattern =
            "48 89 5C 24 08 48 89 6C 24 10 57 B8 50 EC 02 00 E8 ? ? ? ? 48 2B E0 48 8B 05 ? ? ? ? 48 33 C4 48 89 84 24 48 EC 02 00 80 3D";
        // restart (void()): restart-mission request consumer (pump only).
        const char* kRestartPattern =
            "40 53 48 83 EC 20 E8 ? ? ? ? 84 C0 74 ? E8 ? ? ? ? 84 C0 75 ? 83 C9 FF E8 ? ? ? ? 8A 15 ? ? ? ? 8A 0D ? ? ? ?";
        // game_won script EVALUATE (short fn CX, u32 HS thread handle EDX, bool R8B): HOOKED. It is reached only through the HS function table
        // (an indirect call, so the full x64 ABI holds for the detour). NOT the impl 0x59330: that is called directly and two of its callers
        // keep live values in volatile R10 across the call (docs/stage-reports/reach-crash-audit.md F1/F2; gate: hook-callers).
        const char* kWonPattern =
            "48 83 EC 28 44 8B D2 E8 ? ? ? ? 84 C0 74 ? 8B 0D ? ? ? ? 65 48 8B 04 25 58 00 00 00 BA 48 00 00 00 48 8B 04 C8 48 8B 0C 02 "
            "80 B9 B8 EA 01 00 00 75 ? C6 81 C0 EA 01 00 01 E8 ? ? ? ?";
        // chud_show_screen_chapter_title evaluate (short fn CX, u32 args EDX, bool R8B): the store at [TLS+0x5B0]+0x16C.
        const char* kTitlePattern =
            "40 53 48 83 EC 20 48 0F BF C1 8B DA 45 8A C8 48 8D 0D ? ? ? ? 48 8B ? C1 0F B7 51 38 4C 8D 41 3A 8B CB E8 ? ? ? ? 48 85 C0 74 ? "
            "8B 15 ? ? ? ? 8B 00 65 48 8B 0C 25 58 00 00 00 41 B8 B0 05 00 00 48 8B 0C D1 4A 8B 14 01 8B CB 89 82 6C 01";
        // engine slot 3 (engine, int msg, void* ctx): host shell messages, MCC thread.
        const char* kShellPattern =
            "48 89 5C 24 08 48 89 74 24 10 57 48 83 EC 20 48 8B F1 49 8B F8 48 81 C1 40 0C 00 00 8B DA FF 15 ? ? ? ? 48 8B D0 33 C9 F0 09 0C";
        // actor_died(actor handle): real deaths (from unit_die) and ai_kill actor kills.
        const char* kDiedPattern =
            "48 8B C4 48 89 ? ? 48 89 ? ? 48 89 ? ? 55 41 54 41 55 41 56 41 57 48 8D ? 24 80 48 81 EC 80 01 00 00 0F 29 ? ? 44 0F 29 ?";
        // actor_delete(actor handle, died): died == 0 is an erase / despawn.
        const char* kDeletePattern =
            "88 54 ? ? 89 4C ? ? 55 53 56 57 41 54 41 55 41 56 41 57 48 8B EC 48 83 EC 58 44 8B 05 ? ? ? ? 41 83 C9 FF 65 48 8B 04 25 58";
        // data_mine_set_mission_segment impl(const char* name).
        const char* kSegmentPattern =
            "4C 8B DC 49 89 5B 10 49 89 6B 18 49 89 73 20 57 41 54 41 55 41 56 41 57 48 83 EC 70 48 8B 05 ? ? ? ? 48 33 C4 48 89 44 24 68 4C";
        // hs `skull_enable(skull, bool)` EVALUATE (short fn CX, u32 args EDX, bool R8B): HOOKED log-only (SK2 F3: before / after of the skull mask). Reached only
        // through the HS function table, so the full x64 ABI holds for the detour.
        const char* kSkullEnablePattern =
            "40 53 48 83 EC 20 48 0F BF C1 8B DA 45 8A C8 48 8D 0D ? ? ? ? 48 8B 0C C1 0F B7 51 38 4C 8D 41 3A 8B CB E8 ? ? ? ? 4C 8B C0 48 85 C0 74 ? "
            "83 38 28 41 BB C8 EA 01 00";
        // ---- not hooked: anchors only ----
        // actor erase worker(actor handle, silent): the erase path of ai_erase / ai_erase_all (13 direct callers, hs evaluates 0x1b7ef8 / 0x1b7fd0 among them); it calls
        // actor_delete(actor, 0) at +0x47, return address 0x6aa370 = the `src=6aa370` of the observe telemetry. NOT hooked (small, directly called: the R10 lesson); its call site
        // is only the ERASE line's source (8.REACH.K, ADR-010 Reach amendment).
        const char* kEraseWorkerPattern =
            "48 89 5C ? ? 48 89 74 ? ? 57 48 83 EC 20 44 8B 05 ? ? ? ? 40 8A F2 65 48 8B 04 25 58 00 00 00 33 D2 41 B9 08 00 00 00 4A 8B";
        // skull_apply(game_options*) (anchor, SK4): its bytes at +0xBD (`mov rax,[rbp+0x1D8]; mov [rdi+0x1EAC8],rax`) pin the options -> globals skull layout the lock writes.
        const char* kSkullApplyPattern =
            "48 8B C4 48 89 58 08 48 89 68 10 48 89 70 18 48 89 78 20 41 54 41 56 41 57 48 83 EC 20 8B 15 ? ? ? ? 48 8B E9 65 48 8B 04 25 58 00 00 00 "
            "41 B8 A0 EA 01 00 41 BF 48 00 00 00";
        // reset_map(char, char): its call to game_start is the map-reset return address; also holds the scenario tag pointer load.
        const char* kResetMapPattern =
            "40 55 41 56 41 57 48 8D AC 24 F0 15 FE FF B8 10 EB 01 00 E8 ? ? ? ? 48 2B E0 48 C7 44 24 60 FE FF FF FF 48 89 9C 24 30 EB 01 00";
        // change_update(): per-frame queue consumer; calls change_immediate ignoring the result.
        const char* kUpdatePattern =
            "40 56 48 83 EC 20 80 3D ? ? ? ? 00 0F 84 ? ? ? ? 48 8B 0D ? ? ? ? 48 85 C9 74 ? 48 8B 01 FF 50 50 48 8B C8 48 8B 10 FF";
        // checkpoint_apply(): a checkpoint "continue" into other options calls change_immediate from here (its result IS used).
        const char* kCkptPattern =
            "48 8B C4 48 89 ? ? 48 89 ? ? 48 89 ? ? 48 89 ? ? 41 56 48 83 EC 20 C6 81 FA 02 00 00 00 48 8D 99 30 01 00 00 BF 01 00 00 00";
        // return_to_menu(): builds a mode-4 options block and calls change_immediate.
        const char* kMenuPattern =
            "40 53 B8 E0 EA 01 00 E8 ? ? ? ? 48 2B E0 48 C7 44 24 28 FE FF FF FF 48 8B 05 ? ? ? ? 48 33 C4 48 89 84 24 D0 EA 01 00 E8 ?";
        // globals_valid(): its first instruction loads the DLL's own _tls_index; never hooked.
        const char* kGlobalsPattern =
            "8B 0D ? ? ? ? 33 D2 65 48 8B 04 25 58 00 00 00 41 B8 48 00 00 00 48 8B 04 C8 49 8B 0C 00 48 85 C9 74 ? 38 91 B0 EA 01 00 74 ?";
        // unit_die(): only its call to actor_died is used (kill discriminator).
        const char* kUnitDiePattern =
            "48 89 5C ? ? 55 56 57 41 54 41 55 41 56 41 57 48 81 EC 80 00 00 00 0F 29 74 ? ? 48 8B 05 ? ? ? ? 48 33 C4 48 89 44 ? ? 65";
        // ai_kill's per-actor worker: only its call to actor_died is used (script-kill discriminator).
        const char* kAiKillPattern =
            "48 89 5C ? ? 48 89 6C ? ? 48 89 74 ? ? 57 41 56 41 57 48 83 EC 30 44 8B 15 ? ? ? ? 45 8A F9 65 48 8B 04 25 58 00 00 00 41";
        // game_won_impl (void()): NOT hooked, anchor only (struct-constant byte checks, caller count). Five direct callers.
        const char* kWonImplPattern =
            "48 83 EC 28 8B 0D ? ? ? ? 45 33 C9 65 48 8B 04 25 58 00 00 00 41 B8 48 00 00 00 48 8B 04 C8 4D 8B 04 00 45 38 88 B8 EA 01 00 75";
        // RIP-relative operand inside a matched function (see odst_observe.cpp).
        struct RipOp { size_t offset; uint8_t op[3]; size_t opLen; };
        constexpr RipOp kTlsIndexOp = { 0x0, { 0x8B, 0x0D, 0x00 }, 2 };    // globals_valid: mov ecx,[_tls_index]
        constexpr RipOp kScnPtrOp   = { 0x106, { 0x48, 0x8B, 0x35 }, 3 };  // reset_map: mov rsi,[scenario tag pointer]

        // Call-site facts: (function start + offset) = E8 rel32 to the stated callee. Checked at install, fail closed.
        constexpr size_t kStartFromChangeCall = 0x2D5;   // change_immediate -> game_start   (fresh load)
        constexpr size_t kStartFromResetCall = 0x20E;    // reset_map -> game_start          (map reset)
        constexpr size_t kChangeFromUpdateCall = 0x115;  // change_update -> change_immediate (queued change)
        constexpr size_t kChangeFromCkptCall = 0x8F;     // checkpoint_apply -> change_immediate
        constexpr size_t kChangeFromMenuCall = 0x6A;     // return_to_menu -> change_immediate
        constexpr size_t kDiedFromUnitDieCall = 0x4C1;   // unit_die -> actor_died          (real death)
        constexpr size_t kDiedFromAiKillCall = 0xB4;     // ai_kill actor worker -> actor_died (script kill)
        constexpr size_t kDeleteFromEraseCall = 0x47;    // actor erase worker -> actor_delete(actor, 0)   (V: disassembly of 0x6aa324; ret 0x6aa370)
        constexpr size_t kWonFromEvalCall = 0x3C;        // game_won evaluate (hooked) -> game_won_impl: pins that the evaluate is the impl's script wrapper
        constexpr size_t kCallLen = 5;
        constexpr size_t kStartCallSites = 2;            // game_start has exactly two direct callers
        constexpr size_t kWonCallSites = 5;              // game_won_impl has five direct callers (script evaluate, forced end, net, packet, ending); none is hooked any more

        // Struct fields read (V in the research doc; pinned by the hook-symbols gate and tests/test_reach_base_hooks.py where the bytes allow).
        constexpr int kOptsMode = 0x00, kOptsCampaign = 0x3C, kOptsMapId = 0x40, kOptsPath = 0x44, kOptsPathChars = 0x104,
                      kOptsZoneSet = 0x148, kOptsRawA = 0x14C, kOptsRawB = 0x1D0, kOptsDifficulty = 0x1D4;
        constexpr int kRawADwords = 2, kRawBDwords = 7;  // opts +0x14C..+0x150 and +0x1D0..+0x1E8, logged raw (insertion point / difficulty layout is R)
        constexpr int kTlsGlobals = 0x48, kTlsActors = 0x08, kDataArrayElems = 0x50, kTlsChapter = 0x5B0, kChapterStore = 0x16C;
        // Skull mask (reach-skulls.md 2.1 / 2.3): options + 0x1D8 is assigned into G + 0x1EAC8 by skull_apply (the memcpy also leaves a copy at G + 0x1E8); the options
        // game type at +0x14D8 becomes G + 0x14E8 through the same memcpy. kSkullApplyStoreOff = the `48 8B 85 D8 01 00 00 48 89 87 C8 EA 01 00` load / store inside skull_apply.
        constexpr int kOptsSkull = 0x1D8, kOptsGType = 0x14D8, kGSkull = 0x1EAC8, kGSkullCopy = 0x1E8;
        constexpr size_t kSkullApplyStoreOff = 0xBD;
        constexpr uint8_t kSkullApplyStore[] = { 0x48, 0x8B, 0x85, 0xD8, 0x01, 0x00, 0x00, 0x48, 0x89, 0x87, 0xC8, 0xEA, 0x01, 0x00 };
        constexpr int kGMode = 0x10, kGMode2 = 0x11, kGType = 0x14E8, kGOpts = 0x10, kGDifficulty = 0x1E4, kGActive = 0x1EAB0, kGWon = 0x1EAB8,
                      kGLost = 0x1EAB9, kGWinTime = 0x1EABC, kGWonMark = 0x1EAC0;
        constexpr int kScnCampaign = 0x0C, kScnMapId = 0x10;
        constexpr int kCampaignId = 1;
        constexpr int kCampaignIdLock = kCampaignId;
        constexpr int kActorUnit = 0x1C, kActorSquad = 0x3C, kActorRaw = 0x54, kActorFlags = 0x06;
        constexpr uint32_t kActorSize = 0xD00;
        constexpr int kActorLoOff = 0x08, kActorLoDwords = 18;   // +0x08..+0x4F (U fields: team, character)
        constexpr uint32_t kWonRepeatLogCap = 4;

        // ---- hook table (order of enum, kPatName, kPatText and kDetours must agree: the hook-symbols gate and tests/test_reach_base_hooks.py check the source) ----
        enum Pat { P_START, P_CHANGE, P_REVERT, P_RESTART, P_WON, P_TITLE, P_SHELL, P_DIED, P_DELETE, P_SEGMENT, P_UNIT_DIE, P_SKULL_ENABLE,
                   P_RESET_MAP, P_UPDATE, P_CKPT, P_MENU, P_GLOBALS, P_AI_KILL, P_WON_IMPL, P_SKULL_APPLY, P_ERASE, P_COUNT };
        constexpr int kHookCount = P_RESET_MAP;  // the first twelve patterns are hook targets (unit_die since DL5d: the player's death; skull_enable since SK2)
        const char* const kPatName[P_COUNT] = { "game_start", "change_immediate", "revert", "restart", "game_won", "title",
                                                "shell_msg", "actor_died", "actor_delete", "segment", "unit_die", "skull_enable", "reset_map", "change_update",
                                                "checkpoint_apply", "return_to_menu", "globals_valid", "ai_kill",
                                                "won_impl", "skull_apply", "erase_worker" };
        const char** const kPatText[P_COUNT] = { &kStartPattern, &kChangePattern, &kRevertPattern, &kRestartPattern, &kWonPattern,
                                                 &kTitlePattern, &kShellPattern, &kDiedPattern, &kDeletePattern, &kSegmentPattern, &kUnitDiePattern,
                                                 &kSkullEnablePattern, &kResetMapPattern, &kUpdatePattern, &kCkptPattern, &kMenuPattern, &kGlobalsPattern,
                                                 &kAiKillPattern, &kWonImplPattern, &kSkullApplyPattern, &kEraseWorkerPattern };
        static_assert(P_COUNT <= obs::kMaxPatterns && kHookCount <= obs::kMaxHooks, "observer caps");

        // ---- state ---------------------------------------------------------------------------------------------
        // Anchors written by the worker thread (obs::ModuleObserver commits them before a hook is enabled), read by detours.
        std::atomic<uintptr_t> g_tlsVar{ 0 }, g_scnVar{ 0 }, g_base{ 0 };  // addresses of the game's _tls_index / scenario-tag pointer variables; module base
        std::atomic<uintptr_t> g_loadRet{ 0 }, g_resetRet{ 0 }, g_queueRet{ 0 }, g_ckptRet{ 0 }, g_menuRet{ 0 },
                               g_killRet{ 0 }, g_aiKillRet{ 0 }, g_wonScriptRet{ 0 }, g_eraseRet{ 0 };
        std::atomic<uint32_t> g_killsSent{ 0 }, g_erasesSent{ 0 }, g_loSent{ 0 };   // kill-check lines sent / raw-layout lines logged since the load started
        std::atomic<int32_t> g_lastShell{ INT32_MIN };
        std::atomic<uint32_t> g_shellRep{ 0 };
        std::atomic<uint32_t> g_wonRep{ 0 };
        std::atomic<uint32_t> g_eraseCount{ 0 };
        // Per-load counters (reset at a fresh load in DetourStart and at attach / detach in ClearAnchors).
        // DeathLink (DL5d): is the running load a campaign run (the RunGate), and was it won (deaths after game_won are ignored until the next load)
        dl::Gen3Live g_dl;
        std::atomic<uint32_t> g_wonCalls{ 0 };    // game_won_impl calls since the load started
        std::atomic<uint32_t> g_titleCalls{ 0 };  // chapter-title evaluates since the load started
        std::atomic<int> g_curMap{ -1 };          // map id of the last load this module saw start; -1 = none
        const char* MapCodeOf(int id) {
            for (const auto& r : kReachMissions) if (r.mapId == id) return r.code;
            return nullptr;
        }
        // The live state of a Reach CAMPAIGN mission (the run gate: campaign map, game type, mode; false after the win, a load request, a quit, a detach). DeathLink
        // and the effects (8.REACH.FX) both follow it, so no effect is ever posted in Firefight or a menu. g_curMap is set before the first call of a load.
        void DlLive(bool live) {
            DeathLinkSetLive(dl::LiveGame::Reach, live);
            EffectsSetReachInMission(live, live ? MapCodeOf(g_curMap.load(std::memory_order_relaxed)) : nullptr);
        }
        reach::ChapterSet g_chapters;             // (map, sid) chapters already marked due in this load

        // Lock and checks (hooks/gen3_lock_logic.h, ADR-007 Reach addendum). Reset at attach and detach (ClearAnchors).
        const gen3::Traits kTraits = { reach::kTag, 6, kCampaignIdLock, "levels\\solo\\", kReachMissions, sizeof(kReachMissions) / sizeof(kReachMissions[0]) };
        gen3::LoadGate g_gate;
        std::atomic<void*> g_engine{ nullptr };   // the engine object, from the first slot-3 message (kept for diagnostics; no quit is injected)
        std::atomic<int> g_sentMap{ -1 };         // map id whose MISSION_LOAD was sent
        // Skulls (SK4): S = the skull mask G+0x1EAC8 read right after the original game_start of the running start (any kind, re-taken on a map reset),
        // for the run-check rule S & W; and whether the skull_apply bytes pinned the options -> globals layout at attach (the lock never writes without it).
        std::atomic<uint64_t> g_skullStart{ 0 };
        std::atomic<bool> g_skullStartOk{ false }, g_skullLayoutOk{ false };
        std::atomic<bool> g_lockWrote{ false };   // the lock wrote (and read back) the mask of the CURRENT start; re-decided on every start (QA m1)

        // The shared lifecycle (module watch, scan, install, retries, integrity, reattach, uninstall, line numbering, send).
        extern obs::ModuleObserver g_obs;

        // ---- SEH helpers: plain C functions, no objects with destructors ----------------------------------------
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
        // This thread's TLS block of haloreach.dll: tls[_tls_index]. Only valid on a game thread (the MCC-owned shell thread has none).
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
            int mode = -1, camp = -1, map = -1, zs = -1, diff = -1, gtype = -1;   // gtype = options +0x14D8 (becomes G + 0x14E8): the lock's own gate (QA M1)
            char path[40] = {};
            uint32_t rawA[kRawADwords] = {}, rawB[kRawBDwords] = {};
        };
        void ReadStart(const uint8_t* opts, StartInfo* out) {
            if (!opts) return;
            __try {
                out->mode = *(opts + kOptsMode);
                out->camp = *reinterpret_cast<const int32_t*>(opts + kOptsCampaign);
                out->map = *reinterpret_cast<const int32_t*>(opts + kOptsMapId);
                out->zs = *reinterpret_cast<const int32_t*>(opts + kOptsZoneSet);
                out->diff = *reinterpret_cast<const int8_t*>(opts + kOptsDifficulty);
                out->gtype = *reinterpret_cast<const int32_t*>(opts + kOptsGType);
                char p[kOptsPathChars + 1];
                int n = 0;
                for (; n < kOptsPathChars; n++) {
                    p[n] = *reinterpret_cast<const char*>(opts + kOptsPath + n);
                    if (!p[n]) break;
                }
                p[n] = 0;
                reach::SanitizePathTail(p, static_cast<size_t>(n), out->path, sizeof(out->path));
                memcpy(out->rawA, opts + kOptsRawA, sizeof(out->rawA));
                memcpy(out->rawB, opts + kOptsRawB, sizeof(out->rawB));
                out->ok = true;
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
            }
        }

        // The game globals G = *(TLS + 0x48). Every field stays at its -1 sentinel when unreadable.
        struct GInfo {
            bool ok = false;
            int mode = -1, g11 = -1, gtype = -1, diff = -1, active = -1, won = -1, lost = -1, optsMap = -1;
            uint32_t winTime = 0;
            bool skullOk = false;
            uint64_t skull = 0, gcopy = 0;   // G+0x1EAC8 (the engine's active skulls) and the memcpy's second copy G+0x1E8 (QA SK0 m2)
        };
        void ReadGlobals(GInfo* out) {
            const uint8_t* block;
            if (!TlsBlock(&block)) return;
            __try {
                const uint8_t* g = *reinterpret_cast<const uint8_t* const*>(block + kTlsGlobals);
                if (!g) return;
                out->mode = *(g + kGMode);
                out->g11 = *(g + kGMode2);
                out->gtype = *reinterpret_cast<const int32_t*>(g + kGType);
                out->diff = *reinterpret_cast<const int8_t*>(g + kGDifficulty);
                out->active = *(g + kGActive);
                out->won = *(g + kGWon);
                out->lost = *(g + kGLost);
                out->winTime = *reinterpret_cast<const uint32_t*>(g + kGWinTime);
                out->optsMap = *reinterpret_cast<const int32_t*>(g + kGOpts + kOptsMapId);
                out->skull = *reinterpret_cast<const uint64_t*>(g + kGSkull);
                out->gcopy = *reinterpret_cast<const uint64_t*>(g + kGSkullCopy);
                out->skullOk = true;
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

        // The chapter-title store: *(u32*)(*(TLS+0x5B0) + 0x16C), written by the evaluate when its argument resolves.
        bool ReadChapterStore(uint32_t* out) {
            const uint8_t* block;
            if (!TlsBlock(&block)) return false;
            __try {
                const uint8_t* chud = *reinterpret_cast<const uint8_t* const*>(block + kTlsChapter);
                if (!chud) return false;
                *out = *reinterpret_cast<const uint32_t*>(chud + kChapterStore);
                return true;
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
                return false;
            }
        }

        // A C string of the game (<= kSegmentChars + 1 bytes read), sanitised into out.
        bool ReadSegmentName(const char* s, char* out, size_t cap) {
            char raw[reach::kSegmentChars + 1] = {};
            __try {
                if (!s) return false;
                for (size_t i = 0; i < reach::kSegmentChars; i++) {
                    raw[i] = s[i];
                    if (!raw[i]) break;
                }
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
                return false;
            }
            reach::SanitizeSegment(raw, out, cap);
            return true;
        }

        struct ActorInfo {
            bool ok = false, saltOk = false;
            uint32_t unit = 0xFFFFFFFF, squad = 0xFFFFFFFF;
            uint32_t raw[reach::kActorRawDwords] = {};
            uint32_t lo[kActorLoDwords] = {};   // +0x08..+0x4F: where the team / character fields hide (U), logged by `ev=actorlo` for the playtest
            int flags = -1;
        };
        void ReadActor(uint32_t handle, ActorInfo* out) {
            if (handle == 0xFFFFFFFFu) return;
            const uint8_t* block;
            if (!TlsBlock(&block)) return;
            __try {
                const uint8_t* hdr = *reinterpret_cast<const uint8_t* const*>(block + kTlsActors);
                if (!hdr) return;
                const uint8_t* data = *reinterpret_cast<const uint8_t* const*>(hdr + kDataArrayElems);
                const uint8_t* a = reach::DataElement(data, handle, kActorSize, &out->saltOk);
                if (!a) return;
                out->unit = *reinterpret_cast<const uint32_t*>(a + kActorUnit);
                out->squad = *reinterpret_cast<const uint32_t*>(a + kActorSquad);
                memcpy(out->raw, a + kActorRaw, sizeof(out->raw));
                memcpy(out->lo, a + kActorLoOff, sizeof(out->lo));
                out->flags = *(a + kActorFlags);
                out->ok = true;
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
                out->ok = false;
            }
        }

        // ---- the skull lock (SK4; the ONLY write to game memory in this file) -------------------------------------------------
        // The write: one aligned u64 into the options block the load is about to start with (`options + 0x1D8`, the value skull_apply assigns to the engine's
        // active skulls), BEFORE the original game_start runs, read back, restored if the read-back differs. Never a write to G, never an engine call.
        bool WriteSkullMask(void* opts, uint64_t value) {
            if (!opts) return false;
            __try {
                volatile uint64_t* p = reinterpret_cast<volatile uint64_t*>(static_cast<uint8_t*>(opts) + kOptsSkull);
                const uint64_t before = *p;
                *p = value;
                if (*p == value) return true;
                *p = before;
                return false;
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
                return false;
            }
        }

        // The bytes of skull_apply at +0xBD must be the `mov rax,[rbp+0x1D8]; mov [rdi+0x1EAC8],rax` of the researched build (reach-skulls.md 2.1).
        bool VerifySkullLayout(const uint8_t* applyFn) {
            if (!applyFn) return false;
            __try {
                return memcmp(applyFn + kSkullApplyStoreOff, kSkullApplyStore, sizeof(kSkullApplyStore)) == 0;
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
                return false;
            }
        }

        struct SkullForce {
            reachskull::ForceStatus status = reachskull::ForceStatus::NotAttempted;
            uint64_t before = 0, after = 0;   // the menu's set and the set the load starts with
        };
        uint64_t SkullOpts(const StartInfo& s) { return static_cast<uint64_t>(s.rawB[2]) | (static_cast<uint64_t>(s.rawB[3]) << 32); }   // options +0x1D8 = rawB dwords 2, 3

        // Decided from the OPTIONS only (QA M1: G still holds the previous game before the original runs), for pool missions the player may play;
        // fail-safe: every doubt leaves the options untouched and is logged (status).
        SkullForce ForceSkulls(void* opts, const StartInfo& s) {
            SkullForce f;
            const Gen3MissionRow* row = s.ok ? gen3::FindByMap(kTraits, s.map) : nullptr;
            const bool pool = row && gen3::IsPool(*row) && GetMissionAccess().Allowed(kTraits, row->n);
            const reachskull::OptsGate gate = { s.ok, s.mode, s.camp, pool, s.gtype };
            f.before = s.ok ? SkullOpts(s) : 0;
            f.status = reachskull::Decide(GetReachSkulls(), g_skullLayoutOk.load(std::memory_order_relaxed), gate, s.ok, f.before, &f.after);
            if (f.status == reachskull::ForceStatus::Written && !WriteSkullMask(opts, f.after)) f.status = reachskull::ForceStatus::WriteFailed;
            return f;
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

        // The fields every game-thread line carries (research section 9): game type, mode bytes, options map id, scenario map id.
        void AddCommon(obs::Msg& m, const GInfo& g) {
            m.Add("gtype=%d mode=%d g11=%d gmap=%d", g.ok ? g.gtype : -1, g.ok ? g.mode : -1, g.ok ? g.g11 : -1, g.ok ? g.optsMap : -1);
            AddScenario(m);
        }

        // F4: the engine's active skull mask G+0x1EAC8 on a line (hex, or "-" when G is unreadable).
        void AddSkull(obs::Msg& m, const GInfo& g) {
            char b[20];
            reach::FormatU64(g.skullOk, g.skull, b, sizeof(b));
            m.Add("gskull=%s", b);
        }

        // The map-id gate (primary) and the game type / mode (secondary): the verdict a later check would use.
        reach::RunGate GateOf(const GInfo& g) {
            int c = -1, scn = -1;
            ReadScenario(&c, &scn);
            return reach::DecideGate(g.ok ? g.optsMap : -1, c == kCampaignId ? scn : -1, g.ok ? g.gtype : -1, g.ok ? g.mode : -1);
        }

        template <class Fn>
        Fn Orig(int idx) { return reinterpret_cast<Fn>(g_obs.Orig(idx)); }

        // The map the game is running now: the scenario tag (independent of the options), else the load this module saw start.
        int CurrentMap() {
            int c, id;
            if (ReadScenario(&c, &id) && c == kCampaignId) return id;
            return g_curMap.load(std::memory_order_relaxed);
        }

        // ---- checks for the launcher (MISSION_LOAD / MISSION_COMPLETE / REACH_CHAPTER) -----------------------------------------------
        // Only for a seed that plays Reach (the launcher reported On), only from an unlocked load, only under the Reach RunGate, and only for the
        // map whose MISSION_LOAD was sent: the launcher tags CHAPTER / COMPLETE with the last MISSION_LOAD.
        bool SeedOn() { return GetMissionAccess().State(kTraits.digit) == gen3::Report::On; }

        void SendLoadCheck(const StartInfo& s, bool suppressed, bool gateOk) {
            if (suppressed || !gateOk || !s.ok || s.camp != kTraits.campaign || !SeedOn()) return;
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

        bool SendChapterCheck(uint32_t sid) {
            char buf[40];
            snprintf(buf, sizeof(buf), "REACH_CHAPTER:%u", sid);
            return g_obs.SendRaw(buf);
        }

        // REACH_SKULL_RUN:<map code>:<indices>: the skulls on at the start and still on at a pool win (SK4); the launcher maps them to the seed's run-check locations.
        bool SendSkullRunCheck(const Gen3MissionRow& row, const int* idx, int n) {
            char line[96];
            return ReachSkullRunLine(line, sizeof(line), row.code, idx, n) && g_obs.SendRaw(line);
        }

        // ---- kill checks for the launcher (KILL: / ERASE: lines, 8.REACH.K, ADR-010 Reach amendment) ----------------------------------------
        // Rules: hooks/gen3_kill_logic.h (native-tested) with the generated squad table shared/reach_hostile.h. Only for a seed that plays Reach, only from an unlocked
        // load, only for the map whose MISSION_LOAD was sent; Lone Wolf and Firefight have no row / no MISSION_LOAD, so they never count. `kill` = a unit_die death,
        // false = an erase-worker erase. Reads only; everything unknown means "not counted".
        gen3kill::Why CountActor(bool kill, uint32_t handle, const ActorInfo& a, uint32_t unitFlagsEkf) {
            if (!SeedOn() || g_gate.Suppressed()) return gen3kill::Why::NoRow;
            const int map = CurrentMap();
            if (map < 0 || g_sentMap.load(std::memory_order_relaxed) != map) return gen3kill::Why::NoRow;
            const Gen3HostileRow* row = gen3kill::FindRow(kReachHostile, sizeof(kReachHostile) / sizeof(kReachHostile[0]), map);
            gen3kill::Actor ga;   // Reach: the squad handle is the one decision field; team stays -1 and the character 0 (both U)
            ga.ok = a.ok; ga.saltOk = a.saltOk; ga.unit = a.unit; ga.squad = a.squad;
            const gen3kill::Why why = gen3kill::Decide(row, ga, kill, unitFlagsEkf);
            if (why != gen3kill::Why::Count) return why;
            char buf[256];
            const int n = gen3kill::FormatLine(buf, sizeof(buf), kill, kTraits.digit, handle, ga, GetCurrentThreadId());
            if (n <= 0 || static_cast<size_t>(n) >= sizeof(buf) || !g_obs.SendRaw(buf)) return gen3kill::Why::NotSent;   // never count what was not sent
            (kill ? g_killsSent : g_erasesSent).fetch_add(1, std::memory_order_relaxed);
            return why;
        }

        // The unit object's kill flags of a dying actor, normalised like the DeathLink send (0 not scripted, 0x20 scripted unit_kill, 0xFF unreadable).
        uint32_t UnitKillFlags(const ActorInfo& a) {
            const uint8_t* block = nullptr;
            uint32_t flags = 0;
            const bool ok = a.ok && a.unit != 0xFFFFFFFFu && TlsBlock(&block) && pr::SafeObjectFlags(block, pr::kReachObjects, a.unit, &flags);
            return dl::NormalizeKillFlags(dl::LiveGame::Reach, flags, ok);
        }

        // ev=actorlo: the first kLoMax actors of a load, record bytes +0x08..+0x4F, so the playtest can find the team / character fields by correlating with `sq`.
        constexpr uint32_t kLoMax = 80;
        void LogActorLo(const char* what, uint32_t handle, const ActorInfo& a) {
            if (!a.ok || g_loSent.fetch_add(1, std::memory_order_relaxed) >= kLoMax) return;
            char lo[200];
            reach::FormatRaw(a.lo, kActorLoDwords, lo, sizeof(lo));
            obs::Msg m = NewMsg("actorlo");
            m.Add("what=%s ah=%x sq=%x lo=%s", what, handle, a.squad, lo);
            Send(m);
        }

        // ---- detours -------------------------------------------------------------------------------------------
        typedef bool (*StartFn)(void*);
        typedef bool (*ChangeFn)(void*);
        typedef void (*ShellFn)(void*, int, void*);
        typedef void (*DiedFn)(uint32_t);
        // Four integer argument registers in, rax out: forwards every register of a function whose exact prototype is not pinned
        // (script evaluates, revert / restart / won impl, the segment impl, actor_delete). A void function simply returns whatever rax held.
        typedef uint64_t (*Fn4)(uint64_t, uint64_t, uint64_t, uint64_t);

        // Post-hook: the options pointer is the load being started (its difficulty is read from the argument, never from the
        // game globals that still hold the previous load's value until the original has run).
        bool DetourStart(void* opts) {
            const uintptr_t ret = reinterpret_cast<uintptr_t>(_ReturnAddress());
            StartInfo s;
            ReadStart(static_cast<const uint8_t*>(opts), &s);  // before: the original must not be able to change what we report
            // The skull lock (SK4, QA M1): decided from the options and written BEFORE the original (skull_apply copies options+0x1D8 into G+0x1EAC8). Fail-safe.
            const SkullForce sf = ForceSkulls(opts, s);
            GInfo gpre;
            ReadGlobals(&gpre);  // F2: G still holds the previous game here (a load) or this game's own state (a reset)
            const bool r = Orig<StartFn>(P_START)(opts);
            // Note (QA m8): the per-load counters below reset after the original returned; harmless unless a title or won fires inside game_start.
            reach::StartKind kind = reach::ClassifyStart(ret, g_loadRet.load(std::memory_order_relaxed), g_resetRet.load(std::memory_order_relaxed));
            if (kind != reach::StartKind::Other) g_eraseCount.store(0, std::memory_order_relaxed);
            // The lock flag of this load (set by DetourChange) is consumed here: true = a locked load that was let through (quit path).
            const bool suppressed = g_gate.OnStart(static_cast<h3::StartKind>(kind), GetTickCount64());
            if (kind == reach::StartKind::Load) {
                g_curMap.store(s.ok ? s.map : -1, std::memory_order_relaxed);
                g_sentMap.store(-1, std::memory_order_relaxed);
                g_wonCalls.store(0, std::memory_order_relaxed);   // the per-load counters and the chapter dedupe restart
                g_titleCalls.store(0, std::memory_order_relaxed);
                g_loSent.store(0, std::memory_order_relaxed);
                g_wonRep.store(0, std::memory_order_relaxed);
                g_chapters.Clear();
            }
            GInfo g;
            ReadGlobals(&g);
            g_skullStart.store(g.skullOk ? g.skull : 0, std::memory_order_relaxed);   // S of the run-check rule: re-taken on every start, a map reset included
            g_skullStartOk.store(g.skullOk, std::memory_order_relaxed);
            ReachSkullNoteStart(g.skullOk, g.skull);   // the timed skulls' S and live mask (FX.R2): what the player owns right after game_start
            g_lockWrote.store(sf.status == reachskull::ForceStatus::Written, std::memory_order_relaxed);
            if (kind != reach::StartKind::Other) {   // DeathLink live state: a Load decides it (the run gate: campaign map, game type, mode), a Reset keeps it
                DlLive(g_dl.OnStart(kind == reach::StartKind::Load, GateOf(g).ok()) && !suppressed);
            }
            if (kind == reach::StartKind::Load) SendLoadCheck(s, suppressed, GateOf(g).ok());
            obs::Msg m = NewMsg("start");
            m.Add("kind=%s ok=%d", reach::StartKindName(kind), r ? 1 : 0);
            if (suppressed) m.Add("sup=1");
            AddRet(m, "ret", ret);
            if (s.ok) m.Add("mode=%d camp=%d map=%d zs=%d diffO=%d", s.mode, s.camp, s.map, s.zs, s.diff);
            else m.Add("mode=- camp=- map=- zs=- diffO=-");
            m.Add("diffG=%d", g.ok ? g.diff : -1);
            AddCommon(m, g);
            m.Add("path=%s", s.path[0] ? s.path : "-");
            if (s.ok) {
                char a[48], b[96];
                reach::FormatRaw(s.rawA, kRawADwords, a, sizeof(a));
                reach::FormatRaw(s.rawB, kRawBDwords, b, sizeof(b));
                m.Add("rawA=%s rawB=%s", a, b);
            }
            Send(m);
            {   // SK2 F1 / F2 / F2b and the lock outcome, on a line of their own (the start line is near the message cap)
                char o[20], n[20], pre[20], post[20], cp[20];
                reach::FormatU64(s.ok, SkullOpts(s), o, sizeof(o));
                reach::FormatU64(s.ok && (sf.status == reachskull::ForceStatus::Written || sf.status == reachskull::ForceStatus::LogOnly), sf.after, n, sizeof(n));
                reach::FormatU64(gpre.skullOk, gpre.skull, pre, sizeof(pre));
                reach::FormatU64(g.skullOk, g.skull, post, sizeof(post));
                reach::FormatU64(g.skullOk, g.gcopy, cp, sizeof(cp));
                obs::Msg k = NewMsg("skullstart");
                k.Add("kind=%s map=%d force=%s tier=%d items=%llx layout=%d", reach::StartKindName(kind), s.ok ? s.map : -1, reachskull::ForceStatusName(sf.status),
                      GetReachSkulls().Tier(), static_cast<unsigned long long>(GetReachSkulls().Items()), g_skullLayoutOk.load() ? 1 : 0);
                k.Add("skullopts=%s skull_new=%s gskull_pre=%s gskull_post=%s gcopy=%s", o, n, pre, post, cp);
                Send(k);
            }
            return r;
        }

        // Pre-hook of every load / quit-to-menu: logs the request (and its caller) before the engine acts on it.
        bool DetourChange(void* opts) {
            const uintptr_t ret = reinterpret_cast<uintptr_t>(_ReturnAddress());
            StartInfo s;
            ReadStart(static_cast<const uint8_t*>(opts), &s);
            reach::ChangeSrc src = reach::ClassifyChangeSrc(ret, g_queueRet.load(std::memory_order_relaxed),
                                                            g_ckptRet.load(std::memory_order_relaxed), g_menuRet.load(std::memory_order_relaxed));
            // The lock rule (ADR-007 D5/D7/D9): decided here, logged with the line, acted on below.
            gen3::ChangeIn in;
            in.optsNull = opts == nullptr;
            in.readable = s.ok;
            in.mode = s.mode; in.camp = s.camp; in.map = s.map;
            in.src = src;
            const gen3::ChangeOut out = g_gate.OnChange(in, kTraits, GetMissionAccess());
            DlLive(g_dl.OnChange());   // every load request ends the running mission for DeathLink (the Start that follows decides the next)
            GInfo gc;
            ReadGlobals(&gc);   // F4: does the skull mask survive the load / quit (G is only valid on a game thread: "-" otherwise)
            obs::Msg m = NewMsg("change");
            m.Add("src=%s", reach::ChangeSrcName(src));
            AddSkull(m, gc);
            AddRet(m, "ret", ret);
            if (!opts) m.Add("null=1 quit=1");
            else if (s.ok) {
                m.Add("mode=%d camp=%d map=%d diffO=%d", s.mode, s.camp, s.map, s.diff);  // not diff=: the telemetry file would label an unproven order
                if (reach::IsQuit(false, s.mode)) m.Add("quit=1");
                m.Add("path=%s", s.path[0] ? s.path : "-");
            } else m.Add("mode=- bad=1");
            if (out.n) m.Add("lock=%s why=%s n=%d", gen3::ActionName(out.action), gen3::WhyName(out.why), out.n);
            Send(m);
            if (out.action == gen3::Action::Null) {
                printf("[reach] blocked: mission %d (%s), the load is refused and MCC goes back to its menu\n", out.n, gen3::WhyName(out.why));
                return Orig<ChangeFn>(P_CHANGE)(nullptr);  // the engine's own return to the menu: native on the queued path
            }
            if (out.action == gen3::Action::QuitAfterLoad)
                printf("[reach] locked mission %d (%s) on a path where NULL is not safe: the load finishes, no quit is injected (log only, #33 c), it sends no checks\n", out.n, gen3::WhyName(out.why));
            return Orig<ChangeFn>(P_CHANGE)(opts);
        }

        // After the original revert / restart returned (QA 8.REACH.FX M1): the mask may have been restored from a checkpoint. Refresh the timed skulls' live copy
        // and log it, so the playtest answers "is G checkpointed" (R4) directly. The queue's undo of this mission's timed skulls follows kRevertSettleMs later.
        void AfterRevertSkulls(const char* what) {
            GInfo g;
            ReadGlobals(&g);
            ReachSkullNoteEnable(g.skullOk, g.skull);
            obs::Msg m = NewMsg(what);
            AddSkull(m, g);
            Send(m);
        }

        // revert(uint flags ECX): ret 0x33b51 = the pump's real revert, 0x35587 = the game-end handler (flags 0). All registers forwarded.
        uint64_t DetourRevert(uint64_t a1, uint64_t a2, uint64_t a3, uint64_t a4) {
            const uintptr_t ret = reinterpret_cast<uintptr_t>(_ReturnAddress());
            GInfo g;
            ReadGlobals(&g);
            EffectsOnReachRevert();   // the effects re-post the undo of this mission's timed effects (and the dead-player hold ends)
            obs::Msg m = NewMsg("revert");
            AddRet(m, "ret", ret);
            m.Add("flags=%x diffG=%d", static_cast<uint32_t>(a1), g.ok ? g.diff : -1);
            AddSkull(m, g);
            AddCommon(m, g);
            Send(m);
            const uint64_t r = Orig<Fn4>(P_REVERT)(a1, a2, a3, a4);
            AfterRevertSkulls("revert-after");
            return r;
        }

        // restart(): a failed revert sets the restart flags and restart runs in the same pump tick (revert -> restart -> start kind=reset).
        uint64_t DetourRestart(uint64_t a1, uint64_t a2, uint64_t a3, uint64_t a4) {
            const uintptr_t ret = reinterpret_cast<uintptr_t>(_ReturnAddress());
            GInfo g;
            ReadGlobals(&g);
            EffectsOnReachRevert();
            obs::Msg m = NewMsg("restart");
            AddRet(m, "ret", ret);
            m.Add("diffG=%d", g.ok ? g.diff : -1);
            AddSkull(m, g);
            AddCommon(m, g);
            Send(m);
            const uint64_t r = Orig<Fn4>(P_RESTART)(a1, a2, a3, a4);
            AfterRevertSkulls("restart-after");
            return r;
        }

        // game_won script EVALUATE (hooked since 2026-12-06; was the impl 0x59330, whose direct callers keep live values in R10: crash audit F1/F2).
        // Every call of the evaluate is the script path, so the forced end (win time 0) / net / packet / ending callers are no longer seen.
        // The impl is once-per-start guarded by G[0x1eab8]. The won / lost bytes are read BEFORE the call (the impl writes a word that
        // also clears the lost byte); the win time G[0x1eabc] and the bytes AFTER. `counts=1` marks the one call a later check would send:
        // first, campaign gate (src=script whenever the evaluate -> impl link was verified at attach). All argument registers are forwarded.
        uint64_t DetourWon(uint64_t a1, uint64_t a2, uint64_t a3, uint64_t a4) {
            const uintptr_t ret = reinterpret_cast<uintptr_t>(_ReturnAddress());
            GInfo pre;
            ReadGlobals(&pre);  // before: the original sets the won byte and the win time
            const uint64_t r = Orig<Fn4>(P_WON)(a1, a2, a3, a4);
            GInfo post;
            ReadGlobals(&post);
            const reach::WonSrc src = reach::ClassifyWonSrc(g_wonScriptRet.load(std::memory_order_relaxed) != 0);
            const reach::RunGate gate = GateOf(pre);
            const reach::Completion c = reach::DecideCompletion(pre.ok ? pre.won : -1, src, gate);
            const uint32_t n = g_wonCalls.fetch_add(1, std::memory_order_relaxed) + 1;
            const uint32_t rep = c.first ? 0 : g_wonRep.load(std::memory_order_relaxed);
            const reach::WonDecision d = reach::DecideWon(pre.ok ? pre.won : -1, rep, kWonRepeatLogCap);
            if (d.first) g_wonRep.store(0, std::memory_order_relaxed);
            else g_wonRep.fetch_add(1, std::memory_order_relaxed);
            if (d.first) DlLive(g_dl.OnWon());   // the end of the run (Lone Wolf's scripted end too): nothing after it is sent
            // Completion (ADR-007 Reach addendum): the first call, from the script path, under the RunGate, in a pool map of a seed that plays
            // Reach: MISSION_COMPLETE (never from a locked load) and quit-after-complete (D9) is armed. Always-open maps (Lone Wolf, Credits)
            // never arm and never send.
            const int wmap = CurrentMap();
            const Gen3MissionRow* wrow = gen3::FindByMap(kTraits, wmap);
            const bool arm = wrow && gen3::IsPool(*wrow) && SeedOn() && c.counts;
            const gen3::LoadGate::WonOut w = g_gate.OnWon(pre.ok ? pre.won : -1, arm);
            bool sent = false;
            if (w.send && g_sentMap.load(std::memory_order_relaxed) == wmap) {
                SendCompleteCheck(*wrow);
                sent = true;
                printf("[reach] mission complete: %s\n", wrow->code);
            }
            // Skull-run checks (QUESTIONS #28 B / #30, QA M3): with the MISSION_COMPLETE of a pool win, the skulls on at the start AND still on now.
            int runIdx[reachskull::kMaxRunIndices];
            int runN = 0;
            bool runSent = false;
            if (c.first) {
                const uint64_t S = g_skullStart.load(std::memory_order_relaxed);
                const bool ok = g_skullStartOk.load(std::memory_order_relaxed) && pre.skullOk;
                if (ok) runN = reachskull::RunIndices(S, pre.skull, runIdx);
                // QA m1: when the lock did not write / verify this start (force 0 or 2, layout, unreadable, write failed, unreported), a skull the tier locks off
                // without its item may be on by the player's own menu choice: that check is out of logic, so it is dropped here.
                runN = reachskull::FilterRunIndices(GetReachSkulls().Tier(), GetReachSkulls().Items(), g_lockWrote.load(std::memory_order_relaxed), runIdx, runN);
                if (sent && ok && runN > 0 && GetReachSkulls().RunChecksOn()) {
                    runSent = SendSkullRunCheck(*wrow, runIdx, runN);
                }
                char sb[20], wb[20], ab[20], rb[64] = "-";
                reach::FormatU64(g_skullStartOk.load(), S, sb, sizeof(sb));   // F4b
                reach::FormatU64(pre.skullOk, pre.skull, wb, sizeof(wb));
                reach::FormatU64(ok, S & pre.skull, ab, sizeof(ab));
                for (int i = 0, len = 0; i < runN && len < 56; i++) len += snprintf(rb + len, sizeof(rb) - len, i ? ",%d" : "%d", runIdx[i]);
                obs::Msg k = NewMsg("skullwin");
                k.Add("map=%d counts=%d sent=%d run=%s runsent=%d on=%d", wmap, c.counts ? 1 : 0, sent ? 1 : 0, rb, runSent ? 1 : 0,
                      GetReachSkulls().RunChecksOn() ? 1 : 0);
                k.Add("skull_start=%s skull_win=%s skull_and=%s diffG=%d gtype=%d", sb, wb, ab, pre.ok ? pre.diff : -1, pre.ok ? pre.gtype : -1);
                Send(k);
            }
            if (!d.log) return r;
            obs::Msg m = NewMsg("won");
            m.Add("first=%d was=%d lost=%d src=%s counts=%d", c.first ? 1 : 0, pre.ok ? pre.won : -1, pre.ok ? pre.lost : -1,
                  reach::WonSrcName(src), c.counts ? 1 : 0);
            if (w.first && arm) m.Add("sent=%d%s", sent ? 1 : 0, g_gate.Suppressed() ? " sup=1" : "");
            if (!d.first) m.Add("rep=%u", rep + 1);
            AddRet(m, "ret", ret);
            m.Add("after=%d lostA=%d time=%u", post.ok ? post.won : -1, post.ok ? post.lost : -1, post.ok ? post.winTime : 0);
            AddSkull(m, pre);
            m.Add("n=%u mapgate=%d gtype3=%d mode1=%d map=%d diffG=%d", n, gate.map ? 1 : 0, gate.gtype ? 1 : 0, gate.mode ? 1 : 0,
                  CurrentMap(), pre.ok ? pre.diff : -1);
            AddCommon(m, pre);
            Send(m);
            return r;
        }

        // The chapter-title evaluate (short fn CX, u32 args EDX, bool R8B): forwards every register and returns the original's rax.
        // The store before and after tells a pass that resolved its argument (changed=1) from one that did not or that passed id 0
        // (the second call of f_hud_chapter). chapter=1 marks the call a later check would send: changed to a non-zero id, once per
        // (load, map, sid).
        uint64_t DetourTitle(uint64_t a1, uint64_t a2, uint64_t a3, uint64_t a4) {
            uint32_t pre = 0, post = 0;
            const bool preOk = ReadChapterStore(&pre);
            const uint64_t r = Orig<Fn4>(P_TITLE)(a1, a2, a3, a4);
            const bool postOk = ReadChapterStore(&post);
            const int map = CurrentMap();
            const uint32_t n = g_titleCalls.fetch_add(1, std::memory_order_relaxed) + 1;
            const bool changed = reach::ChapterChanged(preOk, pre, postOk, post);
            const bool due = changed && g_chapters.Insert(map, post);
            char pb[12], qb[12];
            reach::FormatU32(preOk, pre, pb, sizeof(pb));
            reach::FormatU32(postOk, post, qb, sizeof(qb));
            GInfo g;
            ReadGlobals(&g);
            obs::Msg m = NewMsg("title");
            const reach::RunGate gate = GateOf(g);
            const Gen3MissionRow* trow = gen3::FindByMap(kTraits, map);
            const bool suppressed = g_gate.Suppressed();
            const bool send = due && gate.ok() && !suppressed && trow && gen3::IsPool(*trow) && SeedOn() &&
                              g_sentMap.load(std::memory_order_relaxed) == map;
            const bool sent = send && SendChapterCheck(post);
            if (suppressed) m.Add("sup=1");
            if (send) m.Add("sent=%d", sent ? 1 : 0);
            m.Add("pre=%s post=%s changed=%d chapter=%d gate=%d n=%u map=%d fn=%u arg=%x", pb, qb, changed ? 1 : 0, due ? 1 : 0,
                  gate.ok() ? 1 : 0, n, map, static_cast<unsigned>(static_cast<uint16_t>(a1)), static_cast<uint32_t>(a2));
            AddCommon(m, g);
            Send(m);
            return r;
        }

        // data_mine_set_mission_segment(const char* RCX): the name is a pointer into the map's script string table (read under SEH).
        uint64_t DetourSegment(uint64_t a1, uint64_t a2, uint64_t a3, uint64_t a4) {
            char name[reach::kSegmentChars + 1];
            const bool ok = ReadSegmentName(reinterpret_cast<const char*>(a1), name, sizeof(name));
            GInfo g;
            ReadGlobals(&g);
            obs::Msg m = NewMsg("segment");
            m.Add("name=%s map=%d", ok && name[0] ? name : "-", CurrentMap());
            AddCommon(m, g);
            Send(m);
            return Orig<Fn4>(P_SEGMENT)(a1, a2, a3, a4);
        }

        // QA M1 / QUESTIONS #33 option (c): a locked load that was let through (checkpoint resume, late attach, launcher state not yet sent,
        // queued anchor not verified) is NOT quit. The slot-3 ids 0 / 0xD / 1 were only statically read on haloreach.dll (pause/resume V, 0xD
        // effect H: reach-base-hooks.md section 12), so nothing is injected; the load is marked locked (no checks leave it) and logged.
        void InjectQuit(const char* via) {
            if (!g_gate.TakeQuit(GetTickCount64())) return;
            obs::Msg m = NewMsg("lock_quit");
            m.Add("via=%s ok=0 injected=0", via);
            Send(m);
            printf("[reach] locked mission on a path where NULL is not safe (%s): nothing is injected; it plays but sends no checks. Quit to the menu by hand\n", via);
        }

        void SendShell(int msg, uintptr_t ret, uint32_t rep, bool flush) {
            obs::Msg m = NewMsg("shell");
            m.Add("msg=%d", msg);
            if (ret) AddRet(m, "ret", ret);
            if (rep) m.Add("rep=%u", rep);
            if (flush) m.Add("flush=1");
            Send(m);
        }

        // Engine slot 3 runs on an MCC thread: no game TLS here, and ctx is never touched (an MCC-owned pointer for ids 0x10-0x13 / 0x18).
        // Coalescing as in the Halo 3 set; pause (0/1), UI (2-4), quit (0xD) are never coalesced.
        void DetourShell(void* engine, int msg, void* ctx) {
            const uintptr_t ret = reinterpret_cast<uintptr_t>(_ReturnAddress());
            const bool always = msg == 0 || msg == 1 || msg == 2 || msg == 3 || msg == 4 || msg == 0xD;
            Gen3NoteEngine(gen3post::Game::Reach, engine);  // the DeathLink post channel (DL5a); a compare unless it changed
            g_engine.store(engine, std::memory_order_release);
            g_gate.NoteShell(msg);  // MCC's own teardown makes a pending quit redundant
            if (dl::Gen3Live::EndsMission(msg)) DlLive(g_dl.OnShell(msg));      // host: mission over / quit to the menu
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
                if (reach::ShellRepeatDue(c)) SendShell(msg, ret, c, false);
            }
            Orig<ShellFn>(P_SHELL)(engine, msg, ctx);
            if (gen3::ShellMayInject(msg) && g_gate.QuitPending()) InjectQuit("shell");
        }

        void AddActor(obs::Msg& m, uint32_t handle, const ActorInfo& a) {
            m.Add("ah=%x", handle);
            if (a.ok) {
                char raw[96];
                reach::FormatRaw(a.raw, reach::kActorRawDwords, raw, sizeof(raw));
                m.Add("unit=%x sq=%x fl=%x%s raw=%s", a.unit, a.squad, a.flags, a.saltOk ? "" : " salt=bad", raw);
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
            reach::DeathKind kind = reach::ClassifyDeath(ret, g_killRet.load(std::memory_order_relaxed), g_aiKillRet.load(std::memory_order_relaxed));
            // Only a real death (unit_die, verified return address) can count; ai_kill and unverified sources never do (QUESTIONS #5/#9/#11, ADR-010).
            gen3kill::Why why = gen3kill::Why::NoRow;
            if (kind == reach::DeathKind::Kill) why = CountActor(true, handle, a, ekf);
            obs::Msg m = NewMsg("died");
            m.Add("kind=%s", reach::DeathKindName(kind));
            if (kind == reach::DeathKind::Kill) m.Add("kc=%s ekf=%02x", gen3kill::WhyName(why), ekf);
            AddRet(m, "src", ret);
            AddActor(m, handle, a);
            m.Add("diffG=%d", g.ok ? g.diff : -1);
            AddCommon(m, g);
            Send(m);
            if (kind == reach::DeathKind::Kill) LogActorLo("died", handle, a);
        }

        // All four argument registers are passed through untouched; only died == 0 (an erase / despawn) is reported.
        uint64_t DetourDelete(uint64_t a1, uint64_t a2, uint64_t a3, uint64_t a4) {
            const uintptr_t ret = reinterpret_cast<uintptr_t>(_ReturnAddress());
            if (static_cast<uint8_t>(a2) != 0) return Orig<Fn4>(P_DELETE)(a1, a2, a3, a4);
            const uint32_t handle = static_cast<uint32_t>(a1);
            const uint32_t count = g_eraseCount.fetch_add(1, std::memory_order_relaxed) + 1;
            // only the erase worker's call counts (ai_erase / ai_erase_all; not despawn, re-attach, creation failure or migration): ADR-010 Reach amendment
            const uintptr_t eraseRet = g_eraseRet.load(std::memory_order_relaxed);
            const bool fromWorker = eraseRet != 0 && ret == eraseRet;
            const bool logDue = reach::EraseLogDue(count);
            if (!fromWorker && !logDue) return Orig<Fn4>(P_DELETE)(a1, a2, a3, a4);
            ActorInfo a;
            ReadActor(handle, &a);  // before: the original frees the actor
            const uint64_t r = Orig<Fn4>(P_DELETE)(a1, a2, a3, a4);
            gen3kill::Why why = gen3kill::Why::NoRow;
            if (fromWorker) why = CountActor(false, handle, a, 0);
            if (!logDue && why != gen3kill::Why::Count) return r;
            GInfo g;
            ReadGlobals(&g);
            obs::Msg m = NewMsg("erase");
            AddRet(m, "src", ret);
            AddActor(m, handle, a);
            if (fromWorker) m.Add("worker=1 kc=%s", gen3kill::WhyName(why));
            m.Add("cnt=%u", count);
            AddCommon(m, g);
            Send(m);
            if (fromWorker) LogActorLo("erase", handle, a);
            return r;
        }

        typedef uint64_t (*UnitDieFn)(uint64_t, uint64_t, uint64_t, uint64_t, uint64_t);
        // unit_die: a pre-hook; the local player's death is reported (reads only), then every argument goes to the original exactly once and its
        // result is returned unchanged. Lone Wolf (m70_bonus, QA M3): whether its ending is a scripted unit_kill or a real damage death is NOT
        // known (H, R-G3-7), so a death there is held for dl::kLoneWolfHoldMs and sent only if the same mission is still running then.
        uint64_t DetourUnitDie(uint64_t unit, uint64_t a2, uint64_t a3, uint64_t a4, uint64_t a5) {
            const uint8_t* block;
            if (TlsBlock(&block)) DeathLinkGen3UnitDie(g_obs.Pipe(), dl::LiveGame::Reach, block, static_cast<uint32_t>(unit),
                                                          CurrentMap() == reach::kLoneWolfMap ? dl::kLoneWolfHoldMs : 0);
            return Orig<UnitDieFn>(P_UNIT_DIE)(unit, a2, a3, a4, a5);
        }

        // hs skull_enable(skull, bool) evaluate (SK2 F3, log only): the mask before and after, so `before ^ after` is the bit that changed. Every register is forwarded.
        uint64_t DetourSkullEnable(uint64_t a1, uint64_t a2, uint64_t a3, uint64_t a4) {
            GInfo pre;
            ReadGlobals(&pre);
            const uint64_t r = Orig<Fn4>(P_SKULL_ENABLE)(a1, a2, a3, a4);
            GInfo post;
            ReadGlobals(&post);
            char bb[20], ab[20];
            reach::FormatU64(pre.skullOk, pre.skull, bb, sizeof(bb));
            reach::FormatU64(post.skullOk, post.skull, ab, sizeof(ab));
            ReachSkullNoteEnable(post.skullOk, post.skull);   // FX.R2: the live mask the timed skulls read (our own skull_enable posts and scripted toggles)
            obs::Msg m = NewMsg("skull_enable");
            m.Add("fn=%u before=%s after=%s map=%d", static_cast<unsigned>(static_cast<uint16_t>(a1)), bb, ab, CurrentMap());
            AddCommon(m, post.ok ? post : pre);
            Send(m);
            return r;
        }

        void* const kDetours[kHookCount] = { reinterpret_cast<void*>(DetourStart), reinterpret_cast<void*>(DetourChange),
                                             reinterpret_cast<void*>(DetourRevert), reinterpret_cast<void*>(DetourRestart),
                                             reinterpret_cast<void*>(DetourWon), reinterpret_cast<void*>(DetourTitle),
                                             reinterpret_cast<void*>(DetourShell), reinterpret_cast<void*>(DetourDied),
                                             reinterpret_cast<void*>(DetourDelete), reinterpret_cast<void*>(DetourSegment),
                                             reinterpret_cast<void*>(DetourUnitDie), reinterpret_cast<void*>(DetourSkullEnable) };

        // ---- anchors and the observer description (worker thread only) -------------------------------------------
        // Derived anchors are computed into a pending copy (seeded from the published ones) and published by Commit,
        // pinned and before any jump exists.
        struct Derived {
            uintptr_t tlsVar = 0, scnVar = 0, base = 0, loadRet = 0, resetRet = 0, queueRet = 0, ckptRet = 0, menuRet = 0, killRet = 0,
                      aiKillRet = 0, wonScriptRet = 0, eraseRet = 0;
            bool skullLayoutOk = false;
        };

        void ComputeDerived(HMODULE h, const obs::ModId& id, const uint8_t* const* a, Derived* d, char* notes, size_t noteCap) {
            d->base = id.base;
            if (!d->tlsVar) d->tlsVar = ResolveRip(a[P_GLOBALS], kTlsIndexOp, id.base, id.size);
            if (!d->scnVar) d->scnVar = ResolveRip(a[P_RESET_MAP], kScnPtrOp, id.base, id.size);
            if (!d->killRet) d->killRet = VerifiedRet(a[P_UNIT_DIE], kDiedFromUnitDieCall, a[P_DIED]);
            if (!d->aiKillRet) d->aiKillRet = VerifiedRet(a[P_AI_KILL], kDiedFromAiKillCall, a[P_DIED]);
            if (!d->queueRet) d->queueRet = VerifiedRet(a[P_UPDATE], kChangeFromUpdateCall, a[P_CHANGE]);
            if (!d->ckptRet) d->ckptRet = VerifiedRet(a[P_CKPT], kChangeFromCkptCall, a[P_CHANGE]);
            if (!d->menuRet) d->menuRet = VerifiedRet(a[P_MENU], kChangeFromMenuCall, a[P_CHANGE]);
            if (!d->wonScriptRet) d->wonScriptRet = VerifiedRet(a[P_WON], kWonFromEvalCall, a[P_WON_IMPL]);
            if (!d->eraseRet) d->eraseRet = VerifiedRet(a[P_ERASE], kDeleteFromEraseCall, a[P_DELETE]);
            if (!d->skullLayoutOk) d->skullLayoutOk = VerifySkullLayout(a[P_SKULL_APPLY]);
            // game_start has exactly two direct callers: change_immediate (load) and reset_map (reset), both at the stated offsets.
            if (!d->loadRet && a[P_CHANGE] && a[P_RESET_MAP] && a[P_START]) {
                const uint8_t* sites[4] = {};
                size_t n = obs::CallSitesInModule(h, a[P_START], sites, 4);
                uintptr_t l = VerifiedRet(a[P_CHANGE], kStartFromChangeCall, a[P_START]);
                uintptr_t r = VerifiedRet(a[P_RESET_MAP], kStartFromResetCall, a[P_START]);
                if (n == kStartCallSites && l && r) { d->loadRet = l; d->resetRet = r; }
                else snprintf(notes + strlen(notes), noteCap - strlen(notes), "game_start has %zu direct callers (expected %zu) or the call offsets differ: starts not classified. ", n, kStartCallSites);
            }
        }

        Derived g_pending;

        void Derive(const obs::DeriveCtx& c) {
            Derived& d = g_pending;
            d.tlsVar = g_tlsVar; d.scnVar = g_scnVar; d.base = g_base; d.loadRet = g_loadRet; d.resetRet = g_resetRet; d.queueRet = g_queueRet;
            d.ckptRet = g_ckptRet; d.menuRet = g_menuRet; d.killRet = g_killRet; d.aiKillRet = g_aiKillRet; d.wonScriptRet = g_wonScriptRet; d.eraseRet = g_eraseRet;
            d.skullLayoutOk = g_skullLayoutOk;
            ComputeDerived(c.h, c.id, c.addr, &d, c.notes, c.noteCap);
        }

        void Commit() {
            const Derived& d = g_pending;
            g_tlsVar = d.tlsVar; g_scnVar = d.scnVar; g_base = d.base; g_loadRet = d.loadRet; g_resetRet = d.resetRet; g_queueRet = d.queueRet;
            g_ckptRet = d.ckptRet; g_menuRet = d.menuRet; g_killRet = d.killRet; g_aiKillRet = d.aiKillRet; g_wonScriptRet = d.wonScriptRet; g_eraseRet = d.eraseRet;
            g_skullLayoutOk = d.skullLayoutOk;
            if (d.skullLayoutOk && d.tlsVar) ReachSkullPublish(d.base);   // FX.R2: the skull mask reads are verified for this module (once per module)
        }

        // Every per-load flag and counter, at attach and at detach: a value left over from the previous haloreach.dll must not leak into the
        // next one (MCC reloads the game DLL on every return to its menu; ADR-007 d8).
        void ClearAnchors() {
            ReachSkullForget();   // first: from here no timed-skull post passes the identity check (FX.R2)
            g_gate.Reset();  // per-load flags, attach and detach (ADR-007 d8): the lock state of the old module must not outlive it
            g_engine = nullptr; g_sentMap = -1;
            g_curMap = -1; g_wonCalls = 0; g_titleCalls = 0; g_eraseCount = 0; g_chapters.Clear();
            Gen3ClearEngine(gen3post::Game::Reach);
            DlLive(g_dl.Reset());
            EffectsOnReachGone();   // the effects forget the module (mission flag, dead flag, skull records) and post nothing
            g_wonRep = 0; g_lastShell = INT32_MIN; g_shellRep = 0;
            g_skullStart = 0; g_skullStartOk = false; g_skullLayoutOk = false; g_lockWrote = false;   // the lock and the run checks fail closed until the next attach verifies the layout
            g_tlsVar = 0; g_scnVar = 0; g_base = 0;
            g_loadRet = 0; g_resetRet = 0; g_queueRet = 0; g_ckptRet = 0; g_menuRet = 0; g_killRet = 0; g_aiKillRet = 0; g_wonScriptRet = 0; g_eraseRet = 0;
            g_killsSent = 0; g_erasesSent = 0; g_loSent = 0;
        }

        bool AnchorsMissing() {
            return !g_tlsVar.load() || !g_scnVar.load() || !g_loadRet.load() || !g_resetRet.load() || !g_queueRet.load() ||
                   !g_ckptRet.load() || !g_menuRet.load() || !g_killRet.load() || !g_aiKillRet.load() || !g_wonScriptRet.load() || !g_eraseRet.load();
        }

        void Report() {
            if (!g_tlsVar.load()) printf("[reach] _tls_index not resolved: no game-globals / actor / chapter reads (gtype=-, unit=-, pre=-)\n");
            if (!g_loadRet.load()) printf("[reach] game_start callers not verified: starts are reported as kind=other\n");
            if (!g_killRet.load()) printf("[reach] unit_die -> actor_died link not verified: deaths are reported as kind=unknown\n");
            if (!g_queueRet.load()) printf("[reach] change_immediate queued caller (0xa2e6a) not verified: every locked load takes the non-queued path (log only, not refused)\n");
            if (!g_ckptRet.load()) printf("[reach] change_immediate checkpoint caller (0x16c6c) not verified: a resume is reported as src=other\n");
            if (!g_menuRet.load()) printf("[reach] change_immediate menu caller (0xa406b) not verified: a return to the menu is reported as src=other\n");
            if (!g_eraseRet.load()) printf("[reach] erase worker -> actor_delete link not verified: no ERASE kill check is sent\n");
            if (!g_wonScriptRet.load()) printf("[reach] game_won evaluate -> game_won_impl link not verified: no won line is claimed as src=script\n");
            if (!g_skullLayoutOk.load()) printf("[reach] skull_apply layout (options+0x1D8 -> G+0x1EAC8) not verified: the skull lock writes nothing\n");
        }

        // The module can attach (100 ms poll) after a mission already started: the scenario tag then says which map is running.
        void InstallFields(obs::Msg& ins) {
            int c, id;
            if (g_curMap.load() == -1 && ReadScenario(&c, &id) && c == kCampaignId) {
                g_curMap = id;
                GInfo ag;   // attached after the mission started: the same run gate as a Load (QA m3)
                ReadGlobals(&ag);
                // attached after the mission started: the lock rule runs now. A locked pool map is marked locked (log only, no quit injected, #33 c);
                // an allowed one sends no MISSION_LOAD, so no check leaves for it either.
                const Gen3MissionRow* lrow = gen3::FindByMap(kTraits, id);
                const bool locked = lrow && gen3::IsPool(*lrow) && !GetMissionAccess().Allowed(kTraits, lrow->n);
                DlLive(g_dl.OnAttachLate(GateOf(ag).ok() && !locked));
                if (lrow) g_gate.OnAttachLate(locked, GetTickCount64());
                ins.Add("late=1 map=%d lock=%d", id, locked ? 1 : 0);
            }
            ins.Add("tls=%d scn=%d load=%d reset=%d queue=%d ckpt=%d menu=%d kill=%d aikill=%d wonscript=%d erase=%d", g_tlsVar.load() ? 1 : 0,
                    g_scnVar.load() ? 1 : 0, g_loadRet.load() ? 1 : 0, g_resetRet.load() ? 1 : 0, g_queueRet.load() ? 1 : 0,
                    g_ckptRet.load() ? 1 : 0, g_menuRet.load() ? 1 : 0, g_killRet.load() ? 1 : 0, g_aiKillRet.load() ? 1 : 0,
                    g_wonScriptRet.load() ? 1 : 0, g_eraseRet.load() ? 1 : 0);
            ins.Add("skulllayout=%d skullforce=%d", g_skullLayoutOk.load() ? 1 : 0, GetReachSkulls().Force());
            const bool tlsOk = g_tlsVar.load() != 0;   // DEATHLINK_CAPS for Reach (flushed by the next tick)
            DeathLinkReportCaps(nullptr, dl::LiveGame::Reach, tlsOk, tlsOk, tlsOk ? "ok" : "no_tls_index");
        }

        // observe_logging=0 must not silently switch DeathLink off (QA M1): while the launcher says the seed has death_link on, the hooks stay.
        // observe_logging=0 must not switch off the lock or the checks of a seed that plays Reach, nor DeathLink (QA M1).
        bool KeepWhenLoggingOff() { return SeedOn() || DeathLinkSeedOn(); }
        const obs::ObserverSpec kSpec = { reach::kTag, "reach", "haloreach.dll", P_COUNT, kHookCount, kPatName, kPatText, kDetours,
                                          nullptr, Derive, Commit, ClearAnchors, AnchorsMissing, Report, InstallFields, KeepWhenLoggingOff };
        obs::ModuleObserver g_obs(kSpec);
    }  // namespace

    bool ReachLoaded() { return GetModuleHandleA("haloreach.dll") != nullptr; }

    void ReachTick(PipeClient* pipe) {
        HMODULE cur = GetModuleHandleA("haloreach.dll");  // no refcount: a compare only
        g_obs.Tick(pipe, cur);
        if (cur && g_gate.QuitPending()) InjectQuit("tick");  // a locked load that was let through is only logged (worker thread, #33 c)
    }

    void UninstallReachObserve() {
        g_obs.Uninstall();
    }

}  // namespace haloap
