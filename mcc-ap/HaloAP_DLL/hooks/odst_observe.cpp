#include "odst_observe.h"
#include "odst_observe_logic.h"
#include "gen3_lock_logic.h"
#include "module_observer.h"
#include "gen3_post.h"
#include "deathlink.h"
#include "gen3_live_logic.h"
#include "../item_handler.h"
#include "shared/odst_map.h"
#include <intrin.h>
#include <atomic>
#include <cstdio>
#include <cstdint>
#include <cstring>

// Verified against halo3odst.dll (build in data/build_fingerprint.json) by tools/shared/check_hooks.py (gate: hook-symbols).
// Evidence: docs/research/odst-base-hooks.md and its QA docs/stage-reports/phase8-odst-R1-qa.md, data/odst/odst_base_hooks.json.
// 8.ODST.O (observe) + 8.ODST.B (ADR-007 ODST B addendum): every detour reads, formats, queues one telemetry line and calls the original
// exactly once with every argument it was given, returning the original's value, EXCEPT the change_immediate lock: a locked campaign load on
// the queued path calls the original once with NULL instead (the engine's own return to the menu; D5/D7/D9). Nothing is written to game memory.
// Checks for the launcher (MISSION_LOAD / MISSION_COMPLETE / ODST_BEACON) leave only for a seed that plays ODST, from an unlocked load, with
// surv == 0 (never Firefight). No quit sequence is injected on a non-queued locked load (log only, QUESTIONS #41 a). Every start / change / won / level_advance line carries `surv=` (Firefight is mode 1
// on the campaign maps with the survival flag G[0x173], QA R1 M2).
namespace haloap {

    namespace {
        // ---- signatures (function prologues, address operands wildcarded; identical to data/odst/odst_base_hooks.json or, for the
        // six that hit both games unchanged, to h3_observe.cpp) ----
        // main_game_start(game_options*) -> bool: post-hook. The last four tokens make it ODST-only (QA R1 m7).
        const char* kStartPattern =
            "4C 8B DC 55 56 57 41 54 41 55 41 56 41 57 48 81 EC 80 00 00 00 49 C7 43 88 FE FF FF FF 49 89 5B 18 48 8B F9 48 8B 05 ? "
            "? ? ? 44 0F B7 40 74";
        // main_game_change_immediate(game_options* or NULL) -> bool: every load / quit-to-menu goes through it (same bytes as Halo 3).
        const char* kChangePattern =
            "48 8B C4 57 41 54 41 55 41 56 41 57 48 83 EC 60 48 C7 40 A8 FE FF FF FF 48 89 58 08 48 89 68 18 48 89 70 20 "
            "48 8B F9 33 DB E8 ? ? ? ? 89 84";
        // revert_handler(): checkpoint revert request consumer.
        const char* kRevertPattern =
            "48 8B C4 48 89 58 08 48 89 70 10 48 89 78 18 55 41 54 41 56 48 8B EC 48 81 EC 80 00 00 00 0F B6 0D ? ? ? ? 0F 29 70 "
            "D8 0F 29 78";
        // restart_handler(): restart-mission request consumer (same bytes as Halo 3).
        const char* kRestartPattern =
            "40 53 48 83 EC 20 E8 ? ? ? ? 84 C0 74 ? E8 ? ? ? ? 84 C0 75 ? 48 83 3D ? ? ? ? 00 74 ? 38 05 ? ? ? ? 75 ? 38 05 "
            "? ? ? ?";
        // game_won evaluate (short fn, u32 thread, bool init): the Epilogue's end_mission and Firefight only; NOT the completion source.
        const char* kWonPattern =
            "48 89 5C 24 08 48 89 74 24 10 48 89 7C 24 18 41 56 48 81 EC 40 01 00 00 8B FA E8 ? ? ? ? 33 F6 84 C0 0F 84 ? ? ? "
            "? 8B 0D ? ? ? ? 65";
        // cinematic_set_title impl(ushort index, float duration): chapter title.
        const char* kTitlePattern =
            "8B 15 ? ? ? ? 45 33 C0 65 48 8B 04 25 58 00 00 00 41 B9 A8 00 00 00 4C 8B 14 D0 4F 8B 0C 11 49 0F BF C0 48 8D 14 40 "
            "66 41 83 7C";
        // engine slot 3 (engine, int msg, void* ctx): host shell messages, MCC thread (same bytes as Halo 3).
        const char* kShellPattern =
            "48 89 5C 24 08 48 89 74 24 10 57 48 83 EC 20 48 8B F1 49 8B F8 48 81 C1 40 04 00 00 8B DA FF 15 ? ? ? ? 48 8B "
            "D0 48 85 C0 74 ? 48 83 60 10";
        // actor_died(actor handle): real deaths (from unit_die) and ai_kill actor kills.
        const char* kDiedPattern =
            "89 4C ? ? 53 55 56 57 41 54 41 55 41 56 41 57 48 83 EC 38 8B 15 ? ? ? ? 65 48 8B 04 25 58 00 00 00 41 B8 08 00 00 "
            "00 0F 29 74";
        // actor_delete(actor handle, died): died == 0 is an erase / despawn (same bytes as Halo 3).
        const char* kDeletePattern =
            "88 54 24 10 55 53 56 57 41 54 41 55 41 56 41 57 48 8B EC 48 83 EC 48 44 8B 05 ? ? ? ? 41 83 C9 FF";
        // game_level_advance impl(int level id): THE mission completion of every campaign map (QA R1 M1).
        const char* kLevelAdvancePattern =
            "48 89 5C 24 08 55 56 57 41 54 41 55 41 56 41 57 48 8D 6C 24 90 48 81 EC 70 01 00 00 8B D9 E8 ? ? ? ? 45 33 FF 84 C0 "
            "0F 84 ? ? ? ? 65";
        // gp_bit_set(u32* store, int id, char val) -> bool (AL): every write of the game-progress store.
        const char* kGpBitPattern =
            "48 89 5C ? ? 48 89 74 ? ? 57 48 83 EC 20 8B C2 48 8B F9 8B C8 BA 01 00 00 00 41 8A F0 32 DB E8 ? ? ? ? 4C 63 C8 "
            "41 83 F9 FF";
        // gp_notify_beacon_found impl(int id 0x4ed..0x4f2).
        const char* kBeaconPattern =
            "48 89 5C 24 08 48 89 74 24 10 57 48 83 EC 50 81 E9 ED 04 00 00 74 ? 83 E9 01 74 ? 83 E9 01 74 ? 83 E9 01 74 ? 83 E9 "
            "01 74 ? 83";
        // gp_notify_audio_log_accessed impl(short log id).
        const char* kAudioPattern =
            "48 89 5C 24 08 48 89 74 24 10 57 48 83 EC 50 48 8B 3D ? ? ? ? 0F B7 F1 48 85 FF 0F 84 ? ? ? ? 8B 15 ? ? ? ? "
            "65 48 8B 04";
        // data_mine_set_mission_segment impl(const char* name).
        const char* kSegmentPattern =
            "4C 8B DC 49 89 5B 08 55 56 57 41 54 41 55 41 56 41 57 48 83 EC 50 4C 8B 35 ? ? ? ? 4C 8B C9 4D 85 F6 0F 84 ? ? ? "
            "? 8B 0D ? ? ? ? 49";
        // ---- not hooked: anchors only ----
        // main_game_reset_map(char): its call to main_game_start is the map-reset return address.
        const char* kResetMapPattern =
            "40 55 57 41 55 41 56 41 57 48 8D AC 24 A0 05 FF FF B8 60 FB 00 00 E8 ? ? ? ? 48 2B E0 48 C7 44 24 58 FE FF FF FF 48 "
            "89 9C 24 A0";
        // main_game_change_update(): per-frame queue consumer (same bytes as Halo 3).
        const char* kUpdatePattern =
            "40 56 48 83 EC 20 80 3D ? ? ? ? 00 0F 84 ? ? ? ? E8 ? ? ? ? 84 C0 0F 85 ? ? ? ? E8 ? ? ? ? 84 C0 74 ? BA 04 00 "
            "00 00 48 8D";
        // checkpoint_options_apply(): a checkpoint "continue" into other options calls change_immediate from here.
        const char* kCkptPattern =
            "48 8B C4 48 89 ? ? 48 89 ? ? 48 89 ? ? 48 89 ? ? 41 56 48 83 EC 20 BF 01 00 00 00 48 8D 99 30 01 00 00 40 88 B9 "
            "31 01 00 00";
        // main_game_return_to_menu(): builds a mode-3 options block and calls change_immediate.
        const char* kMenuPattern =
            "40 53 B8 90 FA 00 00 E8 ? ? ? ? 48 2B E0 48 C7 44 24 20 FE FF FF FF E8 ? ? ? ? 8B D8 89 84 24 A0 FA 00 00 E8 ? "
            "? ? ? 33";
        // game_difficulty_get_real_impl(): its first instruction loads the DLL's own _tls_index; never hooked.
        const char* kDiffPattern =
            "8B 0D ? ? ? ? 65 48 8B 04 25 58 00 00 00 BA 40 00 00 00 48 8B 04 C8 48 8B 0C 02 B8 01 00 00 00 38 41 10 75 ? 0F B7 "
            "81 6C 01 00";
        // unit_die(uint unit, ?, char): its call to actor_died is the kill discriminator; HOOKED since DL5c (ADR-008): the player's death.
        const char* kUnitDiePattern =
            "48 89 5C ? ? 44 88 44 ? ? 55 56 57 41 54 41 55 41 56 41 57 48 81 EC B0 01 00 00 44 8B 0D ? ? ? ? 41 B7 01 65 48 "
            "8B 04 25 58";
        // ai_kill's per-actor worker: only its call to actor_died is used (script-kill discriminator; same bytes as Halo 3).
        const char* kAiKillPattern =
            "48 89 5C ? ? 48 89 6C ? ? 48 89 74 ? ? 57 48 83 EC 20 44 8B 0D ? ? ? ? 40 8A FA 65 48 8B 04 25 58 00 00 00 41 "
            "8A E8";
        // gp_boolean_set impl: its call to gp_bit_set is what a script `gp_boolean_set` reaches (script / init discriminator).
        const char* kGpSetPattern =
            "48 89 5C ? ? 57 48 83 EC 20 8D 81 09 FB FF FF 8A DA 8B F9 83 F8 23 0F 87 ? ? ? ? 48 8D 0D ? ? ? ? 48 98 44 8B "
            "84 ? ? ? ? ? 4C";

        // RIP-relative operand inside a matched function (see h3_observe.cpp).
        struct RipOp { size_t offset; uint8_t op[3]; size_t opLen; };
        constexpr RipOp kTlsIndexOp = { 0x0, { 0x8B, 0x0D, 0x00 }, 2 };   // difficulty impl: mov ecx,[_tls_index]
        constexpr RipOp kScnPtrOp   = { 0x24, { 0x48, 0x8B, 0x05 }, 3 };  // main_game_start: mov rax,[scenario tag pointer]

        // Call-site facts: (function start + offset) = E8 rel32 to the stated callee. Checked at install, fail closed.
        constexpr size_t kStartFromChangeCall = 0x494;  // main_game_change_immediate -> main_game_start   (fresh load)
        constexpr size_t kStartFromResetCall = 0x2C8;   // main_game_reset_map -> main_game_start          (map reset)
        constexpr size_t kChangeFromUpdateCall = 0x183; // main_game_change_update -> change_immediate     (queued change)
        constexpr size_t kChangeFromCkptCall = 0x8F;    // checkpoint_options_apply -> change_immediate
        constexpr size_t kChangeFromMenuCall = 0x5C;    // main_game_return_to_menu -> change_immediate
        constexpr size_t kDiedFromUnitDieCall = 0x34F;  // unit_die -> actor_died          (real death)
        constexpr size_t kDiedFromAiKillCall = 0xA8;    // ai_kill actor worker -> actor_died (script kill)
        constexpr size_t kGpFromSetCall = 0x182;        // gp_boolean_set impl -> gp_bit_set (a script set; ret 0x1c80bf)
        constexpr size_t kCallLen = 5;
        constexpr size_t kStartCallSites = 2;           // main_game_start has exactly two direct callers

        // Struct fields read (V in the research doc; pinned by the hook-symbols gate and tests/test_odst_base_hooks.py where the bytes allow).
        constexpr int kOptsMode = 0x00, kOptsCampaign = 0x3C, kOptsMapId = 0x40, kOptsPath = 0x44, kOptsPathChars = 0x104,
                      kOptsZoneSet = 0x148, kOptsDifficulty = 0x15C, kOptsSurvival = 0x163, kOptsInsertion = 0x15E, kOptsGpStore = 0xF960;
        constexpr int kTlsGlobals = 0x40, kTlsActors = 0x08, kDataArrayElems = 0x48;
        constexpr int kGMode = 0x10, kGDifficulty = 0x16C, kGSurvival = 0x173, kGActive = 0xFAF4, kGWon = 0xFB04, kGPrep = 0xFA70;
        constexpr int kScnCampaign = 0x08, kScnMapId = 0x0C;
        constexpr int kCampaignId = 1;
        constexpr int kActorUnit = 0x14, kActorSquad = 0x30, kActorChar = 0x58, kActorRaw = 0x54, kActorState = 0x2FC, kActorSubState = 0x2FE;
        constexpr uint32_t kActorSize = 0xAB0;
        constexpr uint32_t kWonRepeatLogCap = 4;
        constexpr size_t kStoreEntries = 12;  // non-zero gp store dwords listed on the gpstore line (the line carries the total)

        // ---- hook table (order of enum, kPatName, kPatText and kDetours must agree: the hook-symbols gate and tests/test_odst_base_hooks.py check the source) ----
        enum Pat { P_START, P_CHANGE, P_REVERT, P_RESTART, P_WON, P_TITLE, P_SHELL, P_DIED, P_DELETE,
                   P_LEVEL_ADVANCE, P_GP_BIT, P_BEACON, P_AUDIO, P_SEGMENT, P_UNIT_DIE,
                   P_RESET_MAP, P_UPDATE, P_CKPT, P_MENU, P_DIFF, P_AI_KILL, P_GP_SET, P_COUNT };
        constexpr int kHookCount = P_RESET_MAP;  // the first fifteen patterns are hook targets (unit_die since DL5c: the player's death)
        const char* const kPatName[P_COUNT] = { "game_start", "change_immediate", "revert", "restart", "game_won", "title",
                                                "shell_msg", "actor_died", "actor_delete", "level_advance", "gp_bit_set",
                                                "beacon_found", "audio_log", "segment", "unit_die", "reset_map", "change_update",
                                                "checkpoint_apply", "return_to_menu", "difficulty", "ai_kill",
                                                "gp_boolean_set" };
        const char** const kPatText[P_COUNT] = { &kStartPattern, &kChangePattern, &kRevertPattern, &kRestartPattern, &kWonPattern,
                                                 &kTitlePattern, &kShellPattern, &kDiedPattern, &kDeletePattern, &kLevelAdvancePattern,
                                                 &kGpBitPattern, &kBeaconPattern, &kAudioPattern, &kSegmentPattern, &kUnitDiePattern,
                                                 &kResetMapPattern, &kUpdatePattern, &kCkptPattern, &kMenuPattern, &kDiffPattern,
                                                 &kAiKillPattern, &kGpSetPattern };
        static_assert(P_COUNT <= obs::kMaxPatterns && kHookCount <= obs::kMaxHooks, "observer caps");

        // ---- state ---------------------------------------------------------------------------------------------
        // Anchors written by the worker thread (obs::ModuleObserver commits them before a hook is enabled), read by detours.
        std::atomic<uintptr_t> g_tlsVar{ 0 }, g_scnVar{ 0 };  // addresses of the game's _tls_index and scenario-tag pointer variables
        std::atomic<uintptr_t> g_loadRet{ 0 }, g_resetRet{ 0 }, g_queueRet{ 0 }, g_ckptRet{ 0 }, g_menuRet{ 0 },
                               g_killRet{ 0 }, g_aiKillRet{ 0 }, g_gpScriptRet{ 0 };
        std::atomic<int32_t> g_lastShell{ INT32_MIN };
        std::atomic<uint32_t> g_shellRep{ 0 };
        std::atomic<uint32_t> g_wonRep{ 0 };
        std::atomic<uint32_t> g_eraseCount{ 0 };
        // Per-load counters (reset at a fresh load in DetourStart and at attach / detach in ClearAnchors).
        std::atomic<uint32_t> g_advanceCalls{ 0 };  // game_level_advance calls since the load started (the once rule's n)
        std::atomic<uint32_t> g_gpOther{ 0 };       // non-script gp_bit_set calls since the load started
        // DeathLink (DL5c): is the running load a campaign mission (hub and flashbacks, never Firefight), and was it left (level_advance / game_won)
        dl::Gen3Live g_dl;
        void DlLive(bool live) { DeathLinkSetLive(dl::LiveGame::Odst, live); }
        std::atomic<int> g_curMap{ -1 };            // map id of the last load this module saw start; -1 = none

        // Lock and checks (hooks/gen3_lock_logic.h, ADR-007 ODST B addendum). Reset at attach and detach (ClearAnchors).
        const gen3::Traits kTraits = { odst::kTag, 5, kCampaignId, "levels\\atlas\\", kOdstMissions, sizeof(kOdstMissions) / sizeof(kOdstMissions[0]), odst::kHubMap };
        gen3::LoadGate g_gate;
        std::atomic<int> g_sentMap{ -1 };           // map id whose MISSION_LOAD was sent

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
        // This thread's TLS block of halo3odst.dll: tls[_tls_index]. Only valid on a game thread (the MCC-owned shell thread has none).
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
            int mode = -1, camp = -1, map = -1, zs = -1, diff = -1, ins = -1, surv = -1;
            char path[40] = {};
            uint32_t store[odst::kGpStoreDwords] = {};
            bool storeOk = false;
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
                out->surv = *(opts + kOptsSurvival);
                char p[kOptsPathChars + 1];
                int n = 0;
                for (; n < kOptsPathChars; n++) {
                    p[n] = *reinterpret_cast<const char*>(opts + kOptsPath + n);
                    if (!p[n]) break;
                }
                p[n] = 0;
                odst::SanitizePathTail(p, static_cast<size_t>(n), out->path, sizeof(out->path));
                out->ok = true;
                memcpy(out->store, opts + kOptsGpStore, sizeof(out->store));
                out->storeOk = true;
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
            }
        }

        struct GInfo {
            bool ok = false;
            int mode = -1, diff = -1, active = -1, won = -1, surv = -1;
            int64_t prep = -1;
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
                out->surv = *(g + kGSurvival);
                out->prep = *reinterpret_cast<const uint32_t*>(g + kGPrep);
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

        // A C string of the game (<= kSegmentChars + 1 bytes read), sanitised into out.
        bool ReadSegmentName(const char* s, char* out, size_t cap) {
            char raw[odst::kSegmentChars + 1] = {};
            __try {
                if (!s) return false;
                for (size_t i = 0; i < odst::kSegmentChars; i++) {
                    raw[i] = s[i];
                    if (!raw[i]) break;
                }
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
                return false;
            }
            odst::SanitizeSegment(raw, out, cap);
            return true;
        }

        struct ActorInfo {
            bool ok = false, saltOk = false;
            uint32_t unit = 0xFFFFFFFF, squad = 0xFFFFFFFF, ch = 0;
            uint32_t raw[odst::kActorRawDwords] = {};
            int state = -1, sub = -1;
        };
        void ReadActor(uint32_t handle, ActorInfo* out) {
            if (handle == 0xFFFFFFFFu) return;
            const uint8_t* block;
            if (!TlsBlock(&block)) return;
            __try {
                const uint8_t* hdr = *reinterpret_cast<const uint8_t* const*>(block + kTlsActors);
                if (!hdr) return;
                const uint8_t* data = *reinterpret_cast<const uint8_t* const*>(hdr + kDataArrayElems);
                const uint8_t* a = odst::DataElement(data, handle, kActorSize, &out->saltOk);
                if (!a) return;
                out->unit = *reinterpret_cast<const uint32_t*>(a + kActorUnit);
                out->squad = *reinterpret_cast<const uint32_t*>(a + kActorSquad);
                out->ch = *reinterpret_cast<const uint32_t*>(a + kActorChar);
                memcpy(out->raw, a + kActorRaw, sizeof(out->raw));
                out->state = *reinterpret_cast<const int16_t*>(a + kActorState);
                out->sub = *reinterpret_cast<const int16_t*>(a + kActorSubState);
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

        // The map the game is running now: the scenario tag (independent of the options), else the load this module saw start.
        int CurrentMap() {
            int c, id;
            if (ReadScenario(&c, &id) && c == kCampaignId) return id;
            return g_curMap.load(std::memory_order_relaxed);
        }

        // ---- checks for the launcher (MISSION_LOAD / MISSION_COMPLETE / ODST_BEACON) -------------------------------------------------
        bool SeedOn() { return GetMissionAccess().State(kTraits.digit) == gen3::Report::On; }

        void SendLoadCheck(const StartInfo& s, bool suppressed) {
            if (suppressed || !s.ok || s.mode != 1 || s.camp != kTraits.campaign || !odst::IsCampaignRun(s.surv) || !SeedOn()) return;
            const Gen3MissionRow* row = gen3::FindByMap(kTraits, s.map);
            if (!row) return;
            char buf[160];
            gen3::FormatMissionLoad(buf, sizeof(buf), kTraits, *row, s.diff);
            if (g_obs.SendRaw(buf)) g_sentMap.store(s.map, std::memory_order_relaxed);
        }

        void SendCompleteCheck(const char* code) {
            char buf[64];
            snprintf(buf, sizeof(buf), "MISSION_COMPLETE: %s", code);
            g_obs.SendRaw(buf);
        }

        // The beacon k (1..6) of an engine beacon id, and the flashback row it opens; null when the id is not a beacon.
        const Gen3MissionRow* BeaconFlashback(uint32_t id, int* k) {
            if (!odst::IsBeaconId(id)) return nullptr;
            *k = static_cast<int>(id - odst::kBeaconFirst) + 1;
            for (const auto& b : kOdstBeacons) {
                if (b.k != *k) continue;
                for (size_t i = 0; i < kTraits.rowCount; i++)
                    if (strcmp(kTraits.rows[i].code, b.code) == 0) return &kTraits.rows[i];
            }
            return nullptr;
        }

        // ---- detours -------------------------------------------------------------------------------------------
        typedef bool (*StartFn)(void*);
        typedef bool (*ChangeFn)(void*);
        typedef void (*VoidFn)();
        typedef void (*TitleFn)(uint16_t, float);
        typedef void (*ShellFn)(void*, int, void*);
        typedef void (*DiedFn)(uint32_t);
        // Four integer argument registers in, rax out: forwards every register of a function whose exact prototype is not pinned (script
        // evaluates, the gp / beacon / audio / segment impls, actor_delete). A void function simply returns whatever rax held.
        typedef uint64_t (*Fn4)(uint64_t, uint64_t, uint64_t, uint64_t);

        // Post-hook: the options pointer is the load being started (its difficulty is read from the argument, never from the
        // game globals that still hold the previous load's value until the original has run).
        bool DetourStart(void* opts) {
            const uintptr_t ret = reinterpret_cast<uintptr_t>(_ReturnAddress());
            StartInfo s;
            ReadStart(static_cast<const uint8_t*>(opts), &s);  // before: the original must not be able to change what we report
            const bool r = Orig<StartFn>(P_START)(opts);
            odst::StartKind kind = odst::ClassifyStart(ret, g_loadRet.load(std::memory_order_relaxed), g_resetRet.load(std::memory_order_relaxed));
            if (kind != odst::StartKind::Other) g_eraseCount.store(0, std::memory_order_relaxed);
            // The lock flag of this load (set by DetourChange) is consumed here: true = a locked load that was let through (log only).
            const bool suppressed = g_gate.OnStart(static_cast<h3::StartKind>(kind), GetTickCount64());
            if (kind != odst::StartKind::Other) {   // DeathLink live state: a Load decides it, a Reset (revert / restart) keeps it
                DlLive(g_dl.OnStart(kind == odst::StartKind::Load, s.ok && s.mode == 1 && s.camp == kCampaignId && s.surv == 0) && !suppressed);   // Firefight is mode 1 with surv != 0 (QA R1 M2)
            }
            if (kind == odst::StartKind::Load) {
                g_sentMap.store(-1, std::memory_order_relaxed);
                g_curMap.store(s.ok ? s.map : -1, std::memory_order_relaxed);
                g_advanceCalls.store(0, std::memory_order_relaxed);  // the once rule counts per load
                g_gpOther.store(0, std::memory_order_relaxed);
            }
            GInfo g;
            ReadGlobals(&g);
            if (kind == odst::StartKind::Load) SendLoadCheck(s, suppressed);
            obs::Msg m = NewMsg("start");
            m.Add("kind=%s ok=%d", odst::StartKindName(kind), r ? 1 : 0);
            if (suppressed) m.Add("sup=1");
            AddRet(m, "ret", ret);
            if (s.ok) m.Add("mode=%d camp=%d map=%d diff=%d zs=%d ins=%d osurv=%d", s.mode, s.camp, s.map, s.diff, s.zs, s.ins, s.surv);
            else m.Add("mode=- camp=- map=- diff=- zs=- ins=- osurv=-");
            m.Add("gdiff=%d gmode=%d surv=%d", g.ok ? g.diff : -1, g.ok ? g.mode : -1, g.ok ? g.surv : -1);
            AddScenario(m);
            m.Add("path=%s", s.path[0] ? s.path : "-");
            Send(m);
            if (s.storeOk) {   // the game-progress store that arrives with the options (QA R1 m6): hub progress as MCC supplies it
                char words[120];
                const uint32_t nz = odst::FormatStoreWords(s.store, odst::kGpStoreDwords, kStoreEntries, words, sizeof(words));
                obs::Msg gm = NewMsg("gpstore");
                gm.Add("kind=%s map=%d nz=%u w=%s", odst::StartKindName(kind), s.map, nz, words);
                Send(gm);
            }
            return r;
        }

        // Pre-hook of every load / quit-to-menu: logs the request (and its caller) before the engine acts on it.
        bool DetourChange(void* opts) {
            const uintptr_t ret = reinterpret_cast<uintptr_t>(_ReturnAddress());
            StartInfo s;
            ReadStart(static_cast<const uint8_t*>(opts), &s);
            odst::ChangeSrc src = odst::ClassifyChangeSrc(ret, g_queueRet.load(std::memory_order_relaxed),
                                                          g_ckptRet.load(std::memory_order_relaxed), g_menuRet.load(std::memory_order_relaxed));
            // The lock rule (ADR-007 D5/D7/D9): decided here, logged with the line, acted on below. Firefight (survival flag) is left alone.
            gen3::ChangeIn in;
            in.optsNull = opts == nullptr;
            in.readable = s.ok;
            in.excluded = s.ok && s.surv != 0;
            in.mode = s.mode; in.camp = s.camp; in.map = s.map;
            in.src = src;
            const gen3::ChangeOut out = g_gate.OnChange(in, kTraits, GetMissionAccess());
            DlLive(g_dl.OnChange());   // every load request ends the running mission for DeathLink (the Start that follows decides the next)
            obs::Msg m = NewMsg("change");
            m.Add("src=%s", odst::ChangeSrcName(src));
            AddRet(m, "ret", ret);
            if (!opts) m.Add("null=1 quit=1");
            else if (s.ok) {
                m.Add("mode=%d camp=%d map=%d diff=%d surv=%d", s.mode, s.camp, s.map, s.diff, s.surv);
                if (odst::IsQuit(false, s.mode)) m.Add("quit=1");
                m.Add("path=%s", s.path[0] ? s.path : "-");
            } else m.Add("mode=- bad=1");
            if (out.n) m.Add("lock=%s why=%s n=%d", gen3::ActionName(out.action), gen3::WhyName(out.why), out.n);
            Send(m);
            if (out.action == gen3::Action::Null) {
                printf("[odst] blocked: mission %d (%s), the load is refused and MCC goes back to its menu\n", out.n, gen3::WhyName(out.why));
                return Orig<ChangeFn>(P_CHANGE)(nullptr);  // the engine's own return to the menu: native on the queued path
            }
            if (out.action == gen3::Action::QuitAfterLoad) {
                // Not the queued path: NULL is not safe and no quit sequence is injected on ODST (QUESTIONS #41 a): the load finishes, marked locked, no checks.
                printf("[odst] locked mission %d (%s) on a path where NULL is not safe: nothing is injected and no check is sent; quit to the menu by hand\n", out.n, gen3::WhyName(out.why));
                obs::Msg q = NewMsg("lock_quit");
                q.Add("via=change ok=0 injected=0 n=%d", out.n);
                Send(q);
            }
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

        void DetourRevert() {
            SendSignal("revert", reinterpret_cast<uintptr_t>(_ReturnAddress()));
            Orig<VoidFn>(P_REVERT)();
        }

        void DetourRestart() {
            SendSignal("restart", reinterpret_cast<uintptr_t>(_ReturnAddress()));
            Orig<VoidFn>(P_RESTART)();
        }

        // The game_won evaluate (short fn RCX, u32 thread EDX, bool init R8B; QA R1 m2): in the campaign only the Epilogue's end_mission
        // and Firefight reach it, so it is NOT the completion source (that is level_advance). The level-won byte G[0xFB04] read BEFORE the
        // call tells the first call of a start from the repeats. All argument registers are forwarded, the result returned.
        uint64_t DetourWon(uint64_t a1, uint64_t a2, uint64_t a3, uint64_t a4) {
            const uintptr_t ret = reinterpret_cast<uintptr_t>(_ReturnAddress());
            GInfo g;
            ReadGlobals(&g);  // before: the original sets G[0xFB04]
            const int map = CurrentMap();
            const uint64_t r = Orig<Fn4>(P_WON)(a1, a2, a3, a4);
            const int was = g.ok ? g.won : -1;
            const uint32_t rep = was == 0 ? 0 : g_wonRep.load(std::memory_order_relaxed);
            const odst::WonDecision d = odst::DecideWon(was, rep, kWonRepeatLogCap);
            if (d.first) g_wonRep.store(0, std::memory_order_relaxed);
            else g_wonRep.fetch_add(1, std::memory_order_relaxed);
            if (d.first) DlLive(g_dl.OnWon());
            if (!d.log) return r;
            obs::Msg m = NewMsg("won");
            m.Add("first=%d was=%d", d.first ? 1 : 0, was);
            if (!d.first) m.Add("rep=%u", rep + 1);
            m.Add("mode=%d surv=%d gdiff=%d prep=%lld map=%d", g.ok ? g.mode : -1, g.ok ? g.surv : -1, g.ok ? g.diff : -1,
                  static_cast<long long>(g.prep), map);
            m.Add("fn=%u", static_cast<unsigned>(static_cast<uint16_t>(a1)));
            AddRet(m, "ret", ret);
            AddScenario(m);
            Send(m);
            return r;
        }

        // game_level_advance(int id ECX): the mission completion of every campaign map (QA R1 M1). Pre-hook: the line is out before the
        // engine queues the next load. `n` counts the calls since the load started; once=1 marks the call a later check would count.
        uint64_t DetourLevelAdvance(uint64_t a1, uint64_t a2, uint64_t a3, uint64_t a4) {
            const uintptr_t ret = reinterpret_cast<uintptr_t>(_ReturnAddress());
            const uint32_t id = static_cast<uint32_t>(a1);
            GInfo g;
            ReadGlobals(&g);
            const int map = CurrentMap();
            DlLive(g_dl.OnWon());   // a mission / hub exit: deaths after it (and the revert that may follow) are not sent until the next load
            const uint32_t before = g_advanceCalls.fetch_add(1, std::memory_order_relaxed);
            const odst::AdvanceInfo adv = odst::DecideAdvance(before, g.ok ? g.surv : -1, map, id);
            // Completion (ADR-007 ODST B addendum 3): the first call of a load, outside Firefight, in a pool map of a seed that plays ODST:
            // MISSION_COMPLETE (never from a locked load; the hub and cutscene rows never) and quit-after-complete (D9) is armed.
            const Gen3MissionRow* arow = gen3::FindByMap(kTraits, map);
            const bool arm = odst::ArmAfterWin(arow && gen3::IsPool(*arow), adv.once, SeedOn());
            const gen3::LoadGate::WonOut w = g_gate.OnWon(adv.once ? 0 : 1, arm);
            bool sent = false;
            if (w.send && g_sentMap.load(std::memory_order_relaxed) == map) {
                SendCompleteCheck(arow->code);
                sent = true;
                printf("[odst] mission complete: %s\n", arow->code);
            }
            // The hub exit (0x4F4 in h100) is no location (#19 C); it is the goal only when the launcher reported the hub as this seed's final.
            bool hubGoal = false;
            if (arow) {
                const odst::HubGoal hg = odst::DecideHubGoal(adv.hub, adv.once, SeedOn(), g_gate.Suppressed(), !arow->id,
                                                             g_sentMap.load(std::memory_order_relaxed) == map,
                                                             GetMissionAccess().FinalN(kTraits.digit) == arow->n,
                                                             GetMissionAccess().AllPoolCompleted(kTraits));
                if (hg == odst::HubGoal::Send) {
                    SendCompleteCheck(arow->code);
                    hubGoal = true;
                    printf("[odst] hub exit: Mombasa Streets is this seed's final mission\n");
                } else if (hg == odst::HubGoal::Premature) {
                    printf("[odst] hub exit before every ODST mission is complete: no goal\n");
                }
            }
            obs::Msg m = NewMsg("level_advance");
            m.Add("id=%x map=%d surv=%d n=%u once=%d hub=%d prep=%lld", id, map, g.ok ? g.surv : -1, adv.n, adv.once ? 1 : 0,
                  adv.hub ? 1 : 0, static_cast<long long>(g.prep));
            if (arm) m.Add("sent=%d%s", sent ? 1 : 0, g_gate.Suppressed() ? " sup=1" : "");
            if (hubGoal) m.Add("hubgoal=1");
            AddRet(m, "ret", ret);
            AddScenario(m);
            Send(m);
            return Orig<Fn4>(P_LEVEL_ADVANCE)(a1, a2, a3, a4);
        }

        // gp_bit_set(store RCX, id EDX, val R8B) -> AL: returns the original's value untouched (QA R1 m3). Script sets (value != 0) are
        // all logged; the init callers are thinned (odst::GpLogDue); the mission-select marker id 0x6a2 is always worth a line.
        uint64_t DetourGpBitSet(uint64_t a1, uint64_t a2, uint64_t a3, uint64_t a4) {
            const uintptr_t ret = reinterpret_cast<uintptr_t>(_ReturnAddress());
            const uint32_t id = static_cast<uint32_t>(a2);
            const int val = static_cast<uint8_t>(a3);
            const odst::GpSrc src = odst::ClassifyGp(ret, g_gpScriptRet.load(std::memory_order_relaxed));
            const uint32_t other = src == odst::GpSrc::Other ? g_gpOther.fetch_add(1, std::memory_order_relaxed) + 1 : g_gpOther.load(std::memory_order_relaxed);
            if (odst::GpLogDue(src, val, other) || (val != 0 && id == odst::kGpFromMainMenu)) {
                obs::Msg m = NewMsg("gp");
                m.Add("id=%x val=%d src=%s", id, val, odst::GpSrcName(src));
                if (src == odst::GpSrc::Other) m.Add("cnt=%u", other);
                AddRet(m, "ret", ret);
                m.Add("map=%d", CurrentMap());
                Send(m);
            }
            return Orig<Fn4>(P_GP_BIT)(a1, a2, a3, a4);
        }

        // gp_notify_beacon_found(int id ECX): 0x4ed..0x4f2 = sc100..sc150, called at the hub-to-flashback transition (QA R1 m11).
        uint64_t DetourBeacon(uint64_t a1, uint64_t a2, uint64_t a3, uint64_t a4) {
            const uint32_t id = static_cast<uint32_t>(a1);
            const int map = CurrentMap();
            // Beacon check (ADR-007 ODST B addendum 5): in the hub, from an unlocked load, outside Firefight, only when the flashback it opens
            // is unlocked (the apworld rule: a beacon check needs that flashback's Access item; a refused flashback sends nothing).
            int k = 0;
            const Gen3MissionRow* fb = BeaconFlashback(id, &k);
            GInfo g;
            ReadGlobals(&g);
            const bool send = odst::BeaconSendDue(fb != nullptr, map, g.ok, g.ok ? g.surv : -1, SeedOn(), g_gate.Suppressed(),
                                                  g_sentMap.load(std::memory_order_relaxed) == map, fb && GetMissionAccess().Allowed(kTraits, fb->n));
            bool sent = false;
            if (send) {
                char buf[32];
                snprintf(buf, sizeof(buf), "ODST_BEACON:%d", k);
                sent = g_obs.SendRaw(buf);
                printf("[odst] beacon %d (%s)\n", k, fb->code);
            }
            obs::Msg m = NewMsg("beacon");
            m.Add("id=%x known=%d map=%d", id, odst::IsBeaconId(id) ? 1 : 0, map);
            if (send) m.Add("sent=%d", sent ? 1 : 0);
            Send(m);
            return Orig<Fn4>(P_BEACON)(a1, a2, a3, a4);
        }

        // gp_notify_audio_log_accessed(short CX): one generic call per map; the raw short is logged (the runtime id).
        uint64_t DetourAudio(uint64_t a1, uint64_t a2, uint64_t a3, uint64_t a4) {
            obs::Msg m = NewMsg("audio");
            m.Add("raw=%u map=%d", static_cast<unsigned>(static_cast<uint16_t>(a1)), CurrentMap());
            Send(m);
            return Orig<Fn4>(P_AUDIO)(a1, a2, a3, a4);
        }

        // data_mine_set_mission_segment(const char* RCX): the name is a pointer into the map's script string table (read under SEH).
        uint64_t DetourSegment(uint64_t a1, uint64_t a2, uint64_t a3, uint64_t a4) {
            char name[odst::kSegmentChars + 1];
            const bool ok = ReadSegmentName(reinterpret_cast<const char*>(a1), name, sizeof(name));
            obs::Msg m = NewMsg("segment");
            m.Add("name=%s map=%d", ok && name[0] ? name : "-", CurrentMap());
            Send(m);
            return Orig<Fn4>(P_SEGMENT)(a1, a2, a3, a4);
        }

        void DetourTitle(uint16_t idx, float dur) {
            obs::Msg m = NewMsg("title");
            m.Add("idx=%u dur=%.2f map=%d", static_cast<unsigned>(idx), static_cast<double>(dur), CurrentMap());
            AddScenario(m);
            Send(m);
            Orig<TitleFn>(P_TITLE)(idx, dur);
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
            Gen3NoteEngine(gen3post::Game::Odst, engine);  // the DeathLink post channel (DL5a); a compare unless it changed
            if (dl::Gen3Live::EndsMission(msg)) DlLive(g_dl.OnShell(msg));     // host: mission over / quit to the menu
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
                if (odst::ShellRepeatDue(c)) SendShell(msg, ret, c, false);
            }
            Orig<ShellFn>(P_SHELL)(engine, msg, ctx);
        }

        void AddActor(obs::Msg& m, uint32_t handle, const ActorInfo& a) {
            m.Add("ah=%x", handle);
            if (a.ok) {
                char raw[96];
                odst::FormatRaw(a.raw, odst::kActorRawDwords, raw, sizeof(raw));
                m.Add("unit=%x sq=%x ch=%x st=%d/%d%s raw=%s", a.unit, a.squad, a.ch, a.state, a.sub, a.saltOk ? "" : " salt=bad", raw);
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
            Orig<DiedFn>(P_DIED)(handle);
            odst::DeathKind kind = odst::ClassifyDeath(ret, g_killRet.load(std::memory_order_relaxed), g_aiKillRet.load(std::memory_order_relaxed));
            obs::Msg m = NewMsg("died");
            m.Add("kind=%s", odst::DeathKindName(kind));
            AddRet(m, "src", ret);
            AddActor(m, handle, a);
            m.Add("gdiff=%d", g.ok ? g.diff : -1);
            AddScenario(m);
            Send(m);
        }

        // All four argument registers are passed through untouched; only died == 0 (an erase / despawn) is reported.
        uint64_t DetourDelete(uint64_t a1, uint64_t a2, uint64_t a3, uint64_t a4) {
            const uintptr_t ret = reinterpret_cast<uintptr_t>(_ReturnAddress());
            if (static_cast<uint8_t>(a2) != 0) return Orig<Fn4>(P_DELETE)(a1, a2, a3, a4);
            const uint32_t handle = static_cast<uint32_t>(a1);
            const uint32_t count = g_eraseCount.fetch_add(1, std::memory_order_relaxed) + 1;
            if (!odst::EraseLogDue(count)) return Orig<Fn4>(P_DELETE)(a1, a2, a3, a4);
            ActorInfo a;
            ReadActor(handle, &a);  // before: the original frees the actor
            const uint64_t r = Orig<Fn4>(P_DELETE)(a1, a2, a3, a4);
            obs::Msg m = NewMsg("erase");
            AddRet(m, "src", ret);
            AddActor(m, handle, a);
            m.Add("cnt=%u", count);
            Send(m);
            return r;
        }

        typedef uint64_t (*UnitDieFn)(uint64_t, uint64_t, uint64_t, uint64_t, uint64_t);
        // unit_die: a pre-hook; the local player's death is reported (reads only), then every argument goes to the original exactly once and its
        // result is returned unchanged.
        uint64_t DetourUnitDie(uint64_t unit, uint64_t a2, uint64_t a3, uint64_t a4, uint64_t a5) {
            const uint8_t* block;
            if (TlsBlock(&block)) DeathLinkGen3UnitDie(g_obs.Pipe(), dl::LiveGame::Odst, block, static_cast<uint32_t>(unit));
            return Orig<UnitDieFn>(P_UNIT_DIE)(unit, a2, a3, a4, a5);
        }

        void* const kDetours[kHookCount] = { reinterpret_cast<void*>(DetourStart), reinterpret_cast<void*>(DetourChange),
                                             reinterpret_cast<void*>(DetourRevert), reinterpret_cast<void*>(DetourRestart),
                                             reinterpret_cast<void*>(DetourWon), reinterpret_cast<void*>(DetourTitle),
                                             reinterpret_cast<void*>(DetourShell), reinterpret_cast<void*>(DetourDied),
                                             reinterpret_cast<void*>(DetourDelete), reinterpret_cast<void*>(DetourLevelAdvance),
                                             reinterpret_cast<void*>(DetourGpBitSet), reinterpret_cast<void*>(DetourBeacon),
                                             reinterpret_cast<void*>(DetourAudio), reinterpret_cast<void*>(DetourSegment),
                                             reinterpret_cast<void*>(DetourUnitDie) };

        // ---- anchors and the observer description (worker thread only) -------------------------------------------
        // Derived anchors are computed into a pending copy (seeded from the published ones) and published by Commit,
        // pinned and before any jump exists.
        struct Derived {
            uintptr_t tlsVar = 0, scnVar = 0, loadRet = 0, resetRet = 0, queueRet = 0, ckptRet = 0, menuRet = 0, killRet = 0, aiKillRet = 0,
                      gpScriptRet = 0;
        };

        void ComputeDerived(HMODULE h, const obs::ModId& id, const uint8_t* const* a, Derived* d, char* notes, size_t noteCap) {
            if (!d->tlsVar) d->tlsVar = ResolveRip(a[P_DIFF], kTlsIndexOp, id.base, id.size);
            if (!d->scnVar) d->scnVar = ResolveRip(a[P_START], kScnPtrOp, id.base, id.size);
            if (!d->killRet) d->killRet = VerifiedRet(a[P_UNIT_DIE], kDiedFromUnitDieCall, a[P_DIED]);
            if (!d->aiKillRet) d->aiKillRet = VerifiedRet(a[P_AI_KILL], kDiedFromAiKillCall, a[P_DIED]);
            if (!d->queueRet) d->queueRet = VerifiedRet(a[P_UPDATE], kChangeFromUpdateCall, a[P_CHANGE]);
            if (!d->ckptRet) d->ckptRet = VerifiedRet(a[P_CKPT], kChangeFromCkptCall, a[P_CHANGE]);
            if (!d->menuRet) d->menuRet = VerifiedRet(a[P_MENU], kChangeFromMenuCall, a[P_CHANGE]);
            if (!d->gpScriptRet) d->gpScriptRet = VerifiedRet(a[P_GP_SET], kGpFromSetCall, a[P_GP_BIT]);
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
            d.ckptRet = g_ckptRet; d.menuRet = g_menuRet; d.killRet = g_killRet; d.aiKillRet = g_aiKillRet; d.gpScriptRet = g_gpScriptRet;
            ComputeDerived(c.h, c.id, c.addr, &d, c.notes, c.noteCap);
        }

        void Commit() {
            const Derived& d = g_pending;
            g_tlsVar = d.tlsVar; g_scnVar = d.scnVar; g_loadRet = d.loadRet; g_resetRet = d.resetRet; g_queueRet = d.queueRet;
            g_ckptRet = d.ckptRet; g_menuRet = d.menuRet; g_killRet = d.killRet; g_aiKillRet = d.aiKillRet; g_gpScriptRet = d.gpScriptRet;
        }

        // Every per-load flag and counter, at attach and at detach: a value left over from the previous halo3odst.dll must not leak into the
        // next one (MCC reloads the game DLL on every return to its menu; ADR-007 d8).
        void ClearAnchors() {
            g_gate.Reset();  // per-load flags, attach and detach (ADR-007 d8): the lock state of the old module must not outlive it
            g_sentMap = -1;
            g_curMap = -1; g_advanceCalls = 0; g_gpOther = 0; g_eraseCount = 0;
            Gen3ClearEngine(gen3post::Game::Odst);
            DlLive(g_dl.Reset());
            g_wonRep = 0; g_lastShell = INT32_MIN; g_shellRep = 0;
            g_tlsVar = 0; g_scnVar = 0;
            g_loadRet = 0; g_resetRet = 0; g_queueRet = 0; g_ckptRet = 0; g_menuRet = 0; g_killRet = 0; g_aiKillRet = 0; g_gpScriptRet = 0;
        }

        bool AnchorsMissing() {
            return !g_tlsVar.load() || !g_scnVar.load() || !g_loadRet.load() || !g_resetRet.load() || !g_queueRet.load() ||
                   !g_ckptRet.load() || !g_menuRet.load() || !g_killRet.load() || !g_aiKillRet.load() || !g_gpScriptRet.load();
        }

        void Report() {
            if (!g_tlsVar.load()) printf("[odst] _tls_index not resolved: no game-globals / actor reads (gdiff=-, unit=-)\n");
            if (!g_loadRet.load()) printf("[odst] main_game_start callers not verified: starts are reported as kind=other\n");
            if (!g_killRet.load()) printf("[odst] unit_die -> actor_died link not verified: deaths are reported as kind=unknown\n");
            if (!g_queueRet.load()) printf("[odst] change_update -> change_immediate link not verified: a locked mission is NOT refused on the menu path (it loads, marked locked, no checks)\n");
            if (!g_ckptRet.load()) printf("[odst] checkpoint_apply anchor not verified: a checkpoint resume is classified as other\n");
            if (!g_menuRet.load()) printf("[odst] return_to_menu anchor not verified: a menu quit is classified as other\n");
            if (!g_gpScriptRet.load()) printf("[odst] gp_boolean_set -> gp_bit_set link not verified: every gp set is reported as src=other\n");
        }

        // The module can attach (100 ms poll) after a mission already started: the scenario tag then says which map is running.
        void InstallFields(obs::Msg& ins) {
            int c, id;
            if (g_curMap.load() == -1 && ReadScenario(&c, &id) && c == kCampaignId) {
                g_curMap = id;
                GInfo ag;   // attached after the mission started: the same gate as a Load (QA m3: never Firefight)
                ReadGlobals(&ag);
                // attached after the mission started: the lock rule runs now. A locked pool map is marked locked (log only); an allowed one
                // sends no MISSION_LOAD, so no check leaves for it either.
                const Gen3MissionRow* lrow = gen3::FindByMap(kTraits, id);
                const bool locked = lrow && gen3::IsPool(*lrow) && ag.ok && ag.mode == 1 && ag.surv == 0 && !GetMissionAccess().Allowed(kTraits, lrow->n);
                DlLive(g_dl.OnAttachLate(ag.ok && ag.mode == 1 && ag.surv == 0 && !locked));
                if (lrow) g_gate.OnAttachLate(locked, GetTickCount64());
                ins.Add("late=1 map=%d lock=%d", id, locked ? 1 : 0);
            }
            ins.Add("tls=%d scn=%d load=%d reset=%d queue=%d ckpt=%d menu=%d kill=%d aikill=%d gpset=%d", g_tlsVar.load() ? 1 : 0,
                    g_scnVar.load() ? 1 : 0, g_loadRet.load() ? 1 : 0, g_resetRet.load() ? 1 : 0, g_queueRet.load() ? 1 : 0,
                    g_ckptRet.load() ? 1 : 0, g_menuRet.load() ? 1 : 0, g_killRet.load() ? 1 : 0, g_aiKillRet.load() ? 1 : 0,
                    g_gpScriptRet.load() ? 1 : 0);
            const bool tlsOk = g_tlsVar.load() != 0;   // DEATHLINK_CAPS for ODST (flushed by the next tick)
            DeathLinkReportCaps(nullptr, dl::LiveGame::Odst, tlsOk, tlsOk, tlsOk ? "ok" : "no_tls_index");
        }

        // observe_logging=0 must not silently switch DeathLink off (QA M1): while the launcher says the seed has death_link on, the hooks stay.
        // observe_logging=0 must not switch off the lock or the checks of a seed that plays ODST, nor DeathLink.
        bool KeepWhenLoggingOff() { return SeedOn() || DeathLinkSeedOn(); }
        const obs::ObserverSpec kSpec = { odst::kTag, "odst", "halo3odst.dll", P_COUNT, kHookCount, kPatName, kPatText, kDetours,
                                          nullptr, Derive, Commit, ClearAnchors, AnchorsMissing, Report, InstallFields, KeepWhenLoggingOff };
        obs::ModuleObserver g_obs(kSpec);
    }  // namespace

    bool OdstLoaded() { return GetModuleHandleA("halo3odst.dll") != nullptr; }

    void OdstTick(PipeClient* pipe) {
        HMODULE cur = GetModuleHandleA("halo3odst.dll");  // no refcount: a compare only
        g_obs.Tick(pipe, cur);
    }

    void UninstallOdstObserve() {
        g_obs.Uninstall();
    }

}  // namespace haloap
