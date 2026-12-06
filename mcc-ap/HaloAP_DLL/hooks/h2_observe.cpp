#include "h2_observe.h"
#include "h2_observe_logic.h"
#include "effects.h"
#include "h2_skull_live.h"
#include "module_observer.h"
#include "deathlink.h"
#include "player_reads_logic.h"
#include <intrin.h>
#include <atomic>
#include <cstdio>
#include <cstdint>
#include <cstring>

// Verified against halo2.dll (build in data/build_fingerprint.json) by tools/shared/check_hooks.py (gate: hook-symbols).
// Evidence: docs/research/h2-base-hooks.md (QA corrections
// at its top win), docs/research/h2-kill-path.md 5.4/10, docs/stage-reports/phase8-h2-7a-qa.md, phase8-h2-7b-qa.md.
// Observe only: every detour reads, formats, queues a message and calls the original exactly once. (DL5b: the unit_die detour also reports
// the local player's death to DeathLink, BEFORE the original, reads only, and still calls the original exactly once with all five arguments.)
namespace haloap {

    namespace {
        // ---- signatures (whole function prologues, address operands wildcarded) ---------------------------------
        // game_start(game_options*): post-hook; the primary load/reset event.
        const char* kGameStartPattern =
            "48 89 5C 24 08 48 89 74 24 10 57 48 83 EC 20 48 8B F1 E8 ? ? ? ? 48 83 3D ? ? ? ? 00 74 ? 80 3D ? ? ? ? "
            "00 74 ? E8 ? ? ? ? 84 C0 75 ? FF 15 ? ? ? ? E8 ? ? ? ? 48 8B";
        // game_start_for_map(game_options*) -> bool: its first call is game_start (load return address anchor).
        const char* kStartForMapPattern =
            "40 53 48 83 EC 20 48 8B D9 E8 ? ? ? ? E8 ? ? ? ? E8 ? ? ? ? E8 ? ? ? ? 48 8B D3 48 8B C8 E8 ? ? ? ? 0F "
            "B7 8B B0 02 00 00 E8 ? ? ? ? 84 C0 74 ? E8 ? ? ? ? E8 ? ?";
        // level_complete_notify(): once per game start in a campaign.
        const char* kCompletePattern =
            "48 83 EC 28 C6 05 ? ? ? ? 01 E8 ? ? ? ? 48 83 3D ? ? ? ? 00 74 ? E8 ? ? ? ? 84 C0 75 ? 48 83 C4 28 48 FF "
            "25 ? ? ? ? 48 83 C4 28 C3";
        // cinematic_set_title_impl(ushort index): chapter title.
        const char* kTitlePattern =
            "40 57 48 83 EC 20 48 8B 05 ? ? ? ? 0F B7 F9 48 85 C0 74 ? FF D0 84 C0 74 ? 48 8B 15 ? ? ? ? EB ? 48 8B "
            "15 ? ? ? ? 48 85 D2 74 ? 80 7A 0A 00 75 ? 48 89 5C 24 30 33 C0 0F 1F 00";
        // shell_message(int msg, void* ctx): host messages; ctx is never read here.
        const char* kShellPattern =
            "48 89 5C ? ? 57 48 83 EC 20 8D 41 FA 48 8B FA 8B D9 83 F8 01 77 ? E8 ? ? ? ? 84 C0 75 ? 83 FB 06 75 ? 38 "
            "05 ? ? ? ? 74 ? E8 ? ? ? ? 80 3D ? ? ? ? 00 0F 85 ? ? ? ? E8";
        // actor_died(actor handle): pins the actor size 0x8A0 (imul at the end) and the actor array load at +13.
        const char* kDiedPattern =
            "40 56 41 54 41 55 48 81 EC A0 00 00 00 48 8B 05 ? ? ? ? 45 33 E4 44 0F 29 54 24 30 48 89 BC 24 90 00 00 "
            "00 44 0F 29 5C 24 20 48 8B 50 48 44 8B E9 4C 8D 04 02 48 85 D2 75 ? 45 8B C4 41 0F B7 CD 48 69 F1 A0 08 "
            "00 00";
        // skull_claim(uint n): hs ice_cream_flavor_stock(n), n = engine skull id 0..14 (PLAN 8.H2.9, docs/research/h2-skulls.md 3).
        const char* kSkullClaimPattern =
            "40 56 48 83 EC 50 48 63 F1 83 FE 0E 0F 87 ? ? ? ? 48 89 5C 24 60 48 89 7C 24 68 4C 89 74 24 70 0F 29 74 24 "
            "40 E8 ? ? ? ? 33 FF 4C 8D 35 ? ? ? ?";
        // claim_notify(player, n) -> bool: the MCC host unlock call. Two callers: skull_claim (script path, never for n 5) and the
        // event handler 0x73dd30 (IWHBYD, QA 8.H2.9 M1): the return address tells them apart.
        const char* kClaimNotifyPattern =
            "40 53 56 57 48 83 EC 30 48 63 DA 8B F9 E8 ? ? ? ? 48 8B F0 48 85 C0 0F 84 ? ? ? ? 4C 8B 00 48 8B C8 41 FF 50 50";
        // skull_apply_opts(settings*): applies the MCC skull mask (u64 at +0x48) to the engine at level start. Observed only.
        const char* kSkullApplyPattern =
            "40 53 48 83 EC 20 48 8B 59 48 F6 C3 01 74 0C B2 01 B9 0D 00 00 00 E8 ? ? ? ? F6 C3 02 74 0C B2 01 B9 02 00 "
            "00 00 E8 ? ? ? ?";
        // SetActiveSkulls(this, list<int>*) 0x523a0: MCC's managed HaloMng.SetActiveSkulls: skull_reset, then skull_set_active(id,1) per list
        // element. Takes exactly two register arguments (rdx = the list reference is moved to rdi at once; r8 / r9 are never set before
        // its calls, F3b Ghidra), returns nothing. Post-observer for the timed-skull start gate (h2_skull_live.h); the original runs
        // exactly once with both arguments passed through.
        const char* kSetSkullsPattern =
            "40 57 48 83 EC 50 48 C7 44 24 20 FE FF FF FF 48 89 5C 24 60 48 89 74 24 68 48 8B FA E8 ? ? ? ? 33 F6 8B DE 48 8B 07 48 8B "
            "08 39 59 08 7E ? 8B D3 E8 ? ? ? ?";
        // skull_active_query(id): not hooked; only its image-relative `movzx eax,[rbx+rdi+disp32]` locates the active array.
        const char* kSkullQueryPattern =
            "48 89 5C 24 08 57 48 83 EC 20 48 63 D9 83 FB 22 77 54 E8 ? ? ? ? 84 C0 75 0F 48 8B 05 ? ? ? ?";
        // unit_die(uint unit, int dmg_type, vec*, byte, char): its calls to actor_died (kill discriminator) and game_time_get (tick) are used;
        // HOOKED since DL5b (ADR-008): the player's death, which never reaches actor_died (the player has no actor).
        const char* kUnitDiePattern =
            "48 8B C4 48 89 58 08 48 89 70 10 48 89 78 18 55 41 54 41 55 41 56 41 57 48 8D 68 98 48 81 EC 40 01 00 00 "
            "0F 29 70 C8 41 0F B6 D9 48 8B 05 ? ? ? ? 49 8B F8 8B F1 44 8B FA 48 8B 48 48 48 85 C9 74 ? 4C 8D 14 01 EB "
            "? 45 33 D2 0F B7 CE 4C 8D 34 49 4B 8D 0C B2 E8 ? ? ? ? 4C 8B E8 80 B8 AA 00 00 00 00 77 ? 44 0F B6 CB 4C "
            "8B C7";
        // `players` list builder (0x7b8170): its first `mov rcx,[rip+d]` (+0xF) is the players data array pointer. Anchor only, never hooked.
        const char* kPlayersPattern =
            "48 89 5C 24 08 57 48 83 EC 20 E8 ? ? ? ? 48 8B 0D ? ? ? ? BA FF FF FF FF 8B F8 E8 ? ? ? ? 8B D8 83 F8 FF 74 ? 0F 1F 80 00 "
            "00 00 00 48 8B 0D ? ? ? ? 48 8B 51 48 48 85 D2 74 ? 4C 8D 04 0A EB ? 45 33 C0 0F B7 D3";
        // cinematic_start evaluate impl (0x6f5420): its `mov rax,[rip+d]` (+0x18) is the cinematic state pointer; byte +10 = 1 inside a
        // cutscene (it sets it, cinematic_stop clears it). Anchor only, never hooked.
        const char* kCinematicPattern =
            "40 53 48 83 EC 30 E8 ? ? ? ? 84 C0 74 ? E8 ? ? ? ? 84 C0 74 ? 48 8B 05 ? ? ? ? 48 85 C0 74 ? 80 78 0A 00 74 ? E8 ? ? ? ? B1 "
            "01 E8 ? ? ? ? B1 01 E8 ? ? ? ? 33 C9 E8 ? ? ? ?";
        // cache_file_load_finish(): its first RIP load is the pointer to the current cache header.
        const char* kCachePattern =
            "40 55 57 48 83 EC 48 48 89 5C 24 60 48 8D 4C 24 68 48 8B 1D ? ? ? ? BD FF FF FF FF 48 89 74 24 70 40 32 "
            "F6 4C 89 64 24 40 4C 89 74 24 38 E8 ? ? ? ? 81 3B 64 61 65 68 44 8D 75 02 75 ?";
        // game_difficulty_get_real_impl(): loads the game globals pointer at +0, reads +8 (mode) and +0x2C6 (difficulty).
        const char* kDifficultyPattern =
            "48 8B 05 ? ? ? ? 83 78 08 01 75 ? 0F B7 80 C6 02 00 00 C3 B8 01 00 00 00 C3";

        // shell_string_cmd(this, const char*) (QA E0, research h2-effects 1): pushes a copy of the string on the work list the frame pump
        // runs through the dev-console evaluator ("HS: " prefix). Never hooked and called with this = nullptr (it never reads it). Its first
        // `lea rcx` (+0xA) is the free list the node is popped from (32 static nodes, shared with MCC's own shell messages).
        const char* kShellStringCmdPattern =
            "48 89 5C 24 08 57 48 83 EC 20 48 8D 0D ? ? ? ? 48 8B FA FF 15 ? ? ? ? 48 8B D8 48 85 C0 74 ? 48 8B CF C7 40 08 FF FF FF "
            "FF C6 40 0C 01 FF 15 ? ? ? ? 48 8B D3 48 8D 0D ? ? ? ?";

        // The engine-start function 0x39ce0 (sole caller of skull_apply_opts): its first `lea rbx,[blob]` is MCC's saved settings blob, memcpy'd
        // there (size pinned: mov r8d,0x2bf30); the saved skull mask is the u64 at blob + kApplyMaskOffset. Anchor only, never hooked.
        const char* kSettingsPattern =
            "40 53 48 81 EC 30 03 00 00 48 8B D1 48 8D 1D ? ? ? ? 48 8B CB 41 B8 30 BF 02 00 E8";

        // RIP-relative loads inside the matched functions: (offset from function start, first 3 opcode bytes).
        struct RipLoad { size_t offset; uint8_t op[3]; };
        constexpr RipLoad kHdrFromCache         = { 0x11, { 0x48, 0x8B, 0x1D } };  // mov rbx,[cache header ptr]
        constexpr RipLoad kGlobalsFromDifficulty = { 0x0, { 0x48, 0x8B, 0x05 } };  // mov rax,[game globals]
        constexpr RipLoad kActorsFromDied       = { 0xD, { 0x48, 0x8B, 0x05 } };   // mov rax,[actor data array]
        // game_time_get (reached from unit_die, no signature): mov rax,[time globals]; mov eax,[rax+8]; ret
        constexpr RipLoad kTimeFromGameTime     = { 0x0, { 0x48, 0x8B, 0x05 } };
        // shell_string_cmd: lea rcx,[free list] (the SList the pop reads; QueryDepthSList takes its address)
        constexpr RipLoad kFreeListFromShellStringCmd = { 0xA, { 0x48, 0x8D, 0x0D } };
        // settings start function: lea rbx,[saved settings blob]
        constexpr RipLoad kBlobFromSettings = { 0xC, { 0x48, 0x8D, 0x1D } };
        // DL5b: the players array pointer (players list builder +0xF), the object-header array pointer (unit_die +0x2B) and the cinematic state
        // pointer (cinematic_start +0x18)
        constexpr RipLoad kPlayersFromPlayers = { 0xF, { 0x48, 0x8B, 0x0D } };
        constexpr RipLoad kObjTableFromUnitDie = { 0x2B, { 0x48, 0x8B, 0x05 } };
        constexpr RipLoad kCinFromCinematic = { 0x18, { 0x48, 0x8B, 0x05 } };
        constexpr size_t kUnitDieObjCallOffset = 0x57;    // E8 rel32 -> object_get_body(header*) inside unit_die: `mov edx,[rcx+8]; mov rcx,[pool]; jmp`
        constexpr uint8_t kObjBodyHead[6] = { 0x8B, 0x51, 0x08, 0x48, 0x8B, 0x0D };
        constexpr uint8_t kTimeTail[4] = { 0x8B, 0x40, 0x08, 0xC3 };  // at offset 7; the 0x08 is kTimeTickOffset

        // Call-site facts (checked at install, fail closed; re-verified offline by the gate).
        constexpr size_t kUnitDieCallOffset = 0x11F;      // E8 rel32 -> actor_died inside unit_die
        constexpr size_t kUnitDieKillRetOffset = 0x124;   // its return address = the kill discriminator
        constexpr size_t kUnitDieTimeCallOffset = 0x12F;  // E8 rel32 -> game_time_get inside unit_die (tick anchor)
        constexpr size_t kStartCallOffset = 9;            // E8 rel32 -> game_start inside game_start_for_map
        constexpr size_t kStartRetOffset = 0xE;           // its return address = "load"
        constexpr size_t kGameStartCallSites = 2;
        // Skulls (docs/research/h2-skulls.md, QA 8.H2.9). skull_claim+0xF6 = E8 rel32 -> claim_notify (return = script path);
        // claim_notify has exactly two direct callers (that one and the IWHBYD event handler).
        constexpr size_t kSkullNotifyCallOffset = 0xF6;
        constexpr size_t kSkullNotifyRetOffset = 0xFB;
        constexpr size_t kClaimNotifyCallSites = 2;
        constexpr size_t kSkullClaimCallSites = 1;   // skull_claim: only the hs evaluator calls it, so it sees every script pickup
        constexpr size_t kSkullApplyCallSites = 1;   // skull_apply_opts: only the level-start path
        constexpr size_t kSetSkullsCallSites = 1;    // SetActiveSkulls: only its managed-dispatch wrapper 0x5c2f0
        // skull_active_query+0x53: 0F B6 84 3B <disp32> = movzx eax,[rbx+rdi+disp32], rdi = image base: disp32 is the active array RVA.
        constexpr size_t kSkullArrOpOffset = 0x53;
        constexpr size_t kSkullArrDispOffset = 0x57;
        constexpr uint8_t kSkullArrOp[4] = { 0x0F, 0xB6, 0x84, 0x3B };
        constexpr int kSkullCount = 35;      // ids 0..34: pinned by `cmp ebx,0x22; ja` in kSkullQueryPattern
        constexpr int kApplyMaskOffset = 0x48;  // settings+0x48 u64: pinned by `mov rbx,[rcx+0x48]` in kSkullApplyPattern         // game_start has exactly two direct callers (load, reset)

        // Struct fields read (V in the research docs; the signatures pin the actor size and the G/header loads).
        constexpr int kOptsMode = 0x00, kOptsMapId = 0xA4, kOptsPath = 0xA8, kOptsDifficulty = 0x2BE, kOptsPathChars = 260;
        constexpr int kHdrName = 0xB0;
        constexpr int kGMode = 0x08, kGMapId = 0xAC, kGDifficulty = 0x2C6, kGRunning = 0x1808, kGWon = 0x1818;
        // QA E0 M3 / research h2-effects 5: G+0xC = game-simulation type (logged only), G+0x2C8 = co-op flag (the hold). 0x6a6320 reads both.
        constexpr int kGSim = 0x0C, kGCoop = 0x2C8;
        constexpr int kTimeTickOffset = 0x08;
        constexpr size_t kObjHeaderSize = 0xC, kObjFlagsOffset = 0x10A, kObjHdrData = 0x48;   // object header array: 12-byte entries; flag word u16 at +0x10a (bit 0x20 = unit_kill)
        constexpr int kCinByte = 10;
        constexpr int kActorUnit = 0x18, kActorTeam = 0x24, kActorSquad = 0x30, kActorPrevSquad = 0x34,
                      kActorStartLoc = 0x38, kActorChar = 0x54, kActorB7 = 0x07, kActorBd = 0x0D;
        constexpr uint32_t kActorSize = 0x8A0;

        // ---- hook table (order of enum, kPatName, kPatText and kDetours must agree: the gate checks the source) -----
        enum Pat { P_GAME_START, P_START_FOR_MAP, P_COMPLETE, P_TITLE, P_SHELL, P_DIED, P_SKULL_CLAIM, P_CLAIM_NOTIFY, P_SKULL_APPLY, P_SET_SKULLS,
                   P_UNIT_DIE, P_CACHE, P_DIFF, P_SKULL_QUERY, P_SHELL_CMD, P_SETTINGS, P_PLAYERS, P_CINEMATIC, P_COUNT };
        constexpr int kHookCount = P_CACHE;  // the first eleven patterns are hook targets (unit_die since DL5b)
        const char* const kPatName[P_COUNT] = { "game_start", "game_start_for_map", "level_complete", "cinematic_title",
                                                "shell_message", "actor_died", "skull_claim", "claim_notify", "skull_apply_opts",
                                                "set_active_skulls", "unit_die", "cache_finish", "difficulty", "skull_active_query",
                                                "shell_string_cmd", "settings_start", "players_list", "cinematic_start" };
        const char** const kPatText[P_COUNT] = { &kGameStartPattern, &kStartForMapPattern, &kCompletePattern, &kTitlePattern,
                                                 &kShellPattern, &kDiedPattern, &kSkullClaimPattern, &kClaimNotifyPattern,
                                                 &kSkullApplyPattern, &kSetSkullsPattern, &kUnitDiePattern, &kCachePattern, &kDifficultyPattern,
                                                 &kSkullQueryPattern, &kShellStringCmdPattern, &kSettingsPattern, &kPlayersPattern, &kCinematicPattern };

        // ---- state ---------------------------------------------------------------------------------------------
        // Anchors written by the worker thread (obs::ModuleObserver commits them before a hook is enabled), read by detours.
        // addresses of the game's pointer variables (header, game globals, actor array, time globals)
        std::atomic<uintptr_t> g_hdrVar{ 0 }, g_gVar{ 0 }, g_actVar{ 0 }, g_tickVar{ 0 };
        std::atomic<uintptr_t> g_loadRet{ 0 }, g_resetRet{ 0 }, g_killRet{ 0 };  // absolute return addresses (0 = unknown)
        std::atomic<uintptr_t> g_claimRet{ 0 };   // return address inside skull_claim after its claim_notify call (script path)
        std::atomic<uintptr_t> g_skullArr{ 0 };   // address of the engine's skull-active byte array (35 bytes), 0 = unknown
        // effect post (F3a): the function, its free list, and the module they were resolved in (identity re-checked before every call)
        std::atomic<uintptr_t> g_postFn{ 0 }, g_freeList{ 0 }, g_postMod{ 0 };
        // DeathLink (DL5b): players array pointer var, object header array pointer var, object-body function, cinematic state pointer var, module
        std::atomic<uintptr_t> g_plrVar{ 0 }, g_objVar{ 0 }, g_objFn{ 0 }, g_cinVar{ 0 }, g_dlMod{ 0 };
        std::atomic<uintptr_t> g_settingsBlob{ 0 };  // MCC saved settings blob (the saved skull mask sits at +kApplyMaskOffset); 0 = unresolved
        std::atomic<uintptr_t> g_skullMod{ 0 };   // module the (writable) skull array was resolved in; 0 = timed skulls unsupported
        // shell coalescing (exactness not required: atomics only)
        std::atomic<int32_t> g_lastShell{ INT32_MIN };
        std::atomic<uint32_t> g_shellRep{ 0 };

        // The shared lifecycle (module watch, scan, install, retries, integrity, reattach, uninstall, line numbering, send).
        extern obs::ModuleObserver g_obs;

        // ---- SEH helpers: plain C functions, no objects with destructors ---------------------------------------
        // The RIP-relative load at fn+off must carry the expected opcode; returns the address of the variable it
        // reads, or 0 (fail closed) when the bytes differ or the target is outside the module image.
        uintptr_t ResolveRip(const uint8_t* fn, const RipLoad& load, uintptr_t base, uintptr_t size) {
            if (!fn) return 0;
            __try {
                const uint8_t* ins = fn + load.offset;
                if (memcmp(ins, load.op, 3) != 0) return 0;
                int32_t disp;
                memcpy(&disp, ins + 3, sizeof(disp));
                auto target = reinterpret_cast<uintptr_t>(ins + 7 + disp);
                return (target >= base && target < base + size) ? target : 0;
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
                return 0;
            }
        }

        // game_time_get: unit_die+0x12F must be E8 to a function that is exactly `mov rax,[rip+d]; mov eax,[rax+8]; ret`.
        // Returns the address of the time-globals variable, or 0.
        uintptr_t ResolveTickVar(const uint8_t* unitDie, uintptr_t base, uintptr_t size) {
            if (!unitDie) return 0;
            const uint8_t* fn = nullptr;
            __try {
                const uint8_t* site = unitDie + kUnitDieTimeCallOffset;
                if (site[0] != 0xE8) return 0;
                int32_t rel;
                memcpy(&rel, site + 1, sizeof(rel));
                fn = site + 5 + rel;
                if (memcmp(fn + 7, kTimeTail, sizeof(kTimeTail)) != 0) return 0;
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
                return 0;
            }
            return ResolveRip(fn, kTimeFromGameTime, base, size);
        }

        // unit_die+0x57 must be E8 to the object-body lookup `mov edx,[rcx+8]; mov rcx,[rip+d]; jmp`: returns its address, or 0.
        uintptr_t ResolveObjFn(const uint8_t* unitDie) {
            if (!unitDie) return 0;
            __try {
                const uint8_t* site = unitDie + kUnitDieObjCallOffset;
                if (site[0] != 0xE8) return 0;
                int32_t rel;
                memcpy(&rel, site + 1, sizeof(rel));
                const uint8_t* fn = site + 5 + rel;
                if (memcmp(fn, kObjBodyHead, sizeof(kObjBodyHead)) != 0) return 0;
                return reinterpret_cast<uintptr_t>(fn);
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
                return 0;
            }
        }

        // ---- reads done inside the detours (all under SEH) -------------------------------------------------------
        struct StartInfo {
            bool ok = false;
            int mode = -1, map = -1, diff = -1;
            char wpath[40] = {};
        };
        void ReadStart(const uint8_t* opts, StartInfo* out) {
            if (!opts) return;
            __try {
                out->mode = *reinterpret_cast<const int32_t*>(opts + kOptsMode);
                out->map = *reinterpret_cast<const int32_t*>(opts + kOptsMapId);
                out->diff = *reinterpret_cast<const int16_t*>(opts + kOptsDifficulty);
                uint16_t w[kOptsPathChars + 1];
                int n = 0;
                for (; n < kOptsPathChars; n++) {
                    w[n] = *reinterpret_cast<const uint16_t*>(opts + kOptsPath + 2 * n);
                    if (!w[n]) break;
                }
                w[n] = 0;
                h2::SanitizeWidePathTail(w, static_cast<size_t>(n), out->wpath, sizeof(out->wpath));
                out->ok = true;
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
            }
        }

        enum CodeState { CODE_NONE, CODE_BAD, CODE_OK };
        // Mission code = cache header name (hdr+0xB0), only when the header carries its 'head' magic.
        CodeState ReadCode(char out[32]) {
            out[0] = 0;
            uintptr_t var = g_hdrVar.load(std::memory_order_relaxed);
            if (!var) return CODE_NONE;
            __try {
                const uint8_t* hdr = *reinterpret_cast<const uint8_t* const*>(var);
                if (!hdr) return CODE_NONE;
                if (*reinterpret_cast<const uint32_t*>(hdr) != h2::kHeaderMagic) return CODE_NONE;
                return h2::ValidCode(reinterpret_cast<const char*>(hdr) + kHdrName, out) ? CODE_OK : CODE_BAD;
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
                return CODE_NONE;
            }
        }

        // Game tick (QA 7b m1): a tick that goes backwards within one game_start = a checkpoint revert.
        bool ReadTick(int* out) {
            uintptr_t var = g_tickVar.load(std::memory_order_relaxed);
            if (!var) return false;
            __try {
                const uint8_t* t = *reinterpret_cast<const uint8_t* const*>(var);
                if (!t) return false;
                *out = *reinterpret_cast<const int32_t*>(t + kTimeTickOffset);
                return true;
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
                return false;
            }
        }

        struct GInfo {
            bool ok = false;
            int mode = -1, mapid = -1, diff = -1, running = -1, won = -1, sim = -1, coop = -1;
        };
        void ReadGlobals(GInfo* out) {
            uintptr_t var = g_gVar.load(std::memory_order_relaxed);
            if (!var) return;
            __try {
                const uint8_t* g = *reinterpret_cast<const uint8_t* const*>(var);
                if (!g) return;
                out->mode = *reinterpret_cast<const int32_t*>(g + kGMode);
                out->mapid = *reinterpret_cast<const int32_t*>(g + kGMapId);
                out->diff = *reinterpret_cast<const int16_t*>(g + kGDifficulty);
                out->running = *(g + kGRunning);
                out->won = *(g + kGWon);
                out->sim = *reinterpret_cast<const int32_t*>(g + kGSim);  // 0x6a6420 compares an int (QA F3a m6)
                out->coop = *(g + kGCoop);
                out->ok = true;
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
            }
        }

        struct ActorInfo {
            bool ok = false;
            uint32_t unit = 0xFFFFFFFF, loc = 0, ch = 0;
            int team = -1, squad = -1, fsq = -1, b7 = -1, bd = -1;
        };
        void ReadActor(uint32_t handle, ActorInfo* out) {
            uintptr_t var = g_actVar.load(std::memory_order_relaxed);
            if (!var) return;
            __try {
                const uint8_t* arr = *reinterpret_cast<const uint8_t* const*>(var);
                const uint8_t* a = h2::DatumElement(arr, handle, kActorSize);  // m6: signature, size, index, salt
                if (!a) return;
                out->unit = *reinterpret_cast<const uint32_t*>(a + kActorUnit);
                out->team = *reinterpret_cast<const int16_t*>(a + kActorTeam);
                out->squad = *reinterpret_cast<const int32_t*>(a + kActorSquad);
                out->fsq = *reinterpret_cast<const int32_t*>(a + kActorPrevSquad);
                out->loc = *reinterpret_cast<const uint32_t*>(a + kActorStartLoc);
                out->ch = *reinterpret_cast<const uint32_t*>(a + kActorChar);
                out->b7 = *(a + kActorB7);
                out->bd = *(a + kActorBd);
                out->ok = true;
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
                out->ok = false;
            }
        }

        // ---- DeathLink reads (DL5b; all under SEH, never a write) -------------------------------------------------------
        // Player 0's unit (the first in-use element of the players array with a unit), false = none / unreadable.
        bool ReadPlayerUnit(uint32_t* unit) {
            uintptr_t var = g_plrVar.load(std::memory_order_relaxed);
            if (!var) return false;
            const uint8_t* arr;
            __try {
                arr = *reinterpret_cast<const uint8_t* const*>(var);
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
                return false;
            }
            return pr::SafeFirstPlayerUnit(arr, pr::kH2Players, unit);
        }

        typedef const uint8_t* (*ObjBodyFn)(const uint8_t* header);
        // The flag word (u16 at +0x10a) of object `handle`, through the game's own object-body lookup (a pure pointer lookup; game thread only).
        bool ReadObjFlags(uint32_t handle, uint16_t* flags) {
            uintptr_t var = g_objVar.load(std::memory_order_relaxed), fn = g_objFn.load(std::memory_order_relaxed);
            if (!var || !fn || handle == 0xFFFFFFFFu) return false;
            __try {
                const uint8_t* arr = *reinterpret_cast<const uint8_t* const*>(var);
                if (!arr) return false;
                const int64_t off = *reinterpret_cast<const int64_t*>(arr + kObjHdrData);
                if (off <= 0 || off > 0x10000000) return false;
                const uint8_t* hdr = arr + off + static_cast<size_t>(handle & 0xFFFF) * kObjHeaderSize;
                const uint8_t* obj = reinterpret_cast<ObjBodyFn>(fn)(hdr);
                if (!obj) return false;
                *flags = *reinterpret_cast<const uint16_t*>(obj + kObjFlagsOffset);
                return true;
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
                return false;
            }
        }

        // [*cin + 10]: 1 inside a cutscene. -1 = unreadable.
        int ReadCinByte() {
            uintptr_t var = g_cinVar.load(std::memory_order_relaxed);
            if (!var) return -1;
            __try {
                const uint8_t* c = *reinterpret_cast<const uint8_t* const*>(var);
                if (!c) return -1;
                return *(c + kCinByte) ? 1 : 0;
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
                return -1;
            }
        }

        // image-relative `movzx eax,[rbx+rdi+disp32]` (rdi = module base): returns base + disp32, or 0 (fail closed) when the
        // opcode bytes differ or the target is outside the image.
        uintptr_t ResolveImageRel(const uint8_t* fn, uintptr_t base, uintptr_t size) {
            if (!fn) return 0;
            __try {
                if (memcmp(fn + kSkullArrOpOffset, kSkullArrOp, sizeof(kSkullArrOp)) != 0) return 0;
                int32_t disp;
                memcpy(&disp, fn + kSkullArrDispOffset, sizeof(disp));
                if (disp <= 0 || static_cast<uint32_t>(disp) + kSkullCount > size) return 0;
                return base + static_cast<uint32_t>(disp);
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
                return 0;
            }
        }

        // The 35 array bytes are committed read-write memory (a .data page): VirtualQuery, no write.
        bool SkullArrayWritable(uintptr_t arr) {
            MEMORY_BASIC_INFORMATION mbi;
            if (!VirtualQuery(reinterpret_cast<void*>(arr), &mbi, sizeof(mbi))) return false;
            const DWORD rw = PAGE_READWRITE | PAGE_WRITECOPY | PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY;
            return mbi.State == MEM_COMMIT && (mbi.Protect & rw) && !(mbi.Protect & PAGE_GUARD) &&
                   arr + kSkullCount <= reinterpret_cast<uintptr_t>(mbi.BaseAddress) + mbi.RegionSize;
        }

        // Read-only snapshot of the engine's active skulls as a bit mask over engine ids (bit id set = active byte != 0).
        // false = array unknown or unreadable. Never writes.
        bool ReadActiveSkulls(uint64_t* out) {
            uintptr_t var = g_skullArr.load(std::memory_order_relaxed);
            if (!var) return false;
            __try {
                *out = h2::ActiveMask(reinterpret_cast<const uint8_t*>(var), kSkullCount);
                return true;
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
                return false;
            }
        }

        // The MCC skull bit mask the engine is about to be given (settings+0x48).
        bool ReadMccMask(const uint8_t* settings, uint64_t* out) {
            if (!settings) return false;
            __try {
                *out = *reinterpret_cast<const uint64_t*>(settings + kApplyMaskOffset);
                return true;
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
                return false;
            }
        }

        // ---- effect post (F3a). Plain C functions: no object with a destructor may share a function with __try -------------
        // Free-list depth, -1 when unreadable. QueryDepthSList reads the 16-byte SLIST_HEADER.
        int ReadFreeDepth(uintptr_t list) {
            if (!list || (list & 0xF)) return -1;
            __try {
                return static_cast<int>(QueryDepthSList(reinterpret_cast<PSLIST_HEADER>(list)));
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
                return -1;
            }
        }

        typedef void (*ShellStringCmdFn)(void*, const char*);
        // The depth check and the call, under SEH, with the module pinned by the caller. this = nullptr: the function never reads it.
        bool CallShellStringCmd(uintptr_t fn, uintptr_t list, const char* line) {
            __try {
                if (!h2::DepthOk(static_cast<int>(QueryDepthSList(reinterpret_cast<PSLIST_HEADER>(list))))) return false;
                reinterpret_cast<ShellStringCmdFn>(fn)(nullptr, line);
                return true;
            }
            __except (EXCEPTION_EXECUTE_HANDLER) {
                return false;
            }
        }

        // ---- message plumbing (game threads: a bounded snprintf and SendAsync, nothing else) --------------------
        obs::Msg NewMsg(const char* ev) { return g_obs.NewMsg(ev); }
        void Send(obs::Msg& m) { g_obs.Send(m); }
        void AddRet(obs::Msg& m, const char* key, uintptr_t addr) { g_obs.AddRet(m, key, addr); }

        void AddCode(obs::Msg& m) {
            char code[32];
            CodeState cs = ReadCode(code);
            m.Add("code=%s", cs == CODE_OK ? code : cs == CODE_BAD ? "?" : "-");
        }

        template <class Fn>
        Fn Orig(int idx) { return reinterpret_cast<Fn>(g_obs.Orig(idx)); }

        // ---- detours -------------------------------------------------------------------------------------------
        typedef void (*GameStartFn)(void*);
        typedef bool (*StartForMapFn)(void*);
        typedef void (*CompleteFn)();
        typedef void (*TitleFn)(uint16_t);
        typedef void (*ShellFn)(int, void*);
        typedef void (*DiedFn)(uint32_t);
        typedef void (*SkullClaimFn)(uint32_t);
        typedef bool (*ClaimNotifyFn)(int, int);
        typedef void (*SkullApplyFn)(void*);
        typedef void (*SetSkullsFn)(void*, void*);

        void DetourGameStart(void* opts) {
            const uintptr_t ret = reinterpret_cast<uintptr_t>(_ReturnAddress());
            Orig<GameStartFn>(P_GAME_START)(opts);  // post-hook: G is valid and the header is the new map afterwards
            StartInfo s;
            ReadStart(static_cast<const uint8_t*>(opts), &s);
            h2::StartKind kind = h2::ClassifyStart(ret, g_loadRet.load(std::memory_order_relaxed),
                                                   g_resetRet.load(std::memory_order_relaxed));
            obs::Msg m = NewMsg("game_start");
            m.Add("kind=%s", h2::StartKindName(kind));
            AddRet(m, "ret", ret);
            if (s.ok) m.Add("mode=%d map=%d diff=%d", s.mode, s.map, s.diff);
            else m.Add("mode=- map=- diff=-");
            AddCode(m);
            m.Add("wpath=%s", s.wpath[0] ? s.wpath : "-");
            GInfo g;
            ReadGlobals(&g);  // valid after the original (research h2-base-hooks m3)
            m.Add("sim=%d coop=%d", g.ok ? g.sim : -1, g.ok ? g.coop : -1);  // QA E0 M3: the co-op decision log
            Send(m);
            // Effects: a campaign mission is live now (never the main menu / multiplayer), or nothing is (QA E0: the one place H2 sets it).
            char code[32];
            const bool codeOk = ReadCode(code) == CODE_OK;
            const bool campaign = h2::IsMissionStart(s.ok ? s.mode : -1, codeOk ? code : "");
            H2SkullMarkStart(campaign);  // arms (or, for the main menu, disarms) the timed-skull start gate; before the effects state changes
            if (campaign) EffectsSetH2InMission(true, code);
            else EffectsSetH2InMission(false, "");
        }

        bool DetourStartForMap(void* opts) {
            bool r = Orig<StartForMapFn>(P_START_FOR_MAP)(opts);
            obs::Msg m = NewMsg("load_result");
            m.Add("ok=%d", r ? 1 : 0);
            AddCode(m);
            Send(m);
            return r;
        }

        void DetourComplete() {
            const uintptr_t ret = reinterpret_cast<uintptr_t>(_ReturnAddress());
            GInfo g;
            ReadGlobals(&g);
            obs::Msg m = NewMsg("complete");
            AddCode(m);
            if (g.ok) m.Add("mode=%d mapid=%d diff=%d run=%d won=%d", g.mode, g.mapid, g.diff, g.running, g.won);
            else m.Add("mode=- mapid=- diff=- run=- won=-");
            m.Add("sim=%d coop=%d", g.ok ? g.sim : -1, g.ok ? g.coop : -1);  // QA E0 M3
            AddRet(m, "ret", ret);
            Send(m);
            EffectsSetH2InMission(false, "");  // before the original, like the CE teardown: no post starts after it (idempotent: can fire twice)
            Orig<CompleteFn>(P_COMPLETE)();
        }

        void DetourTitle(uint16_t idx) {
            obs::Msg m = NewMsg("title");
            m.Add("idx=%u", static_cast<unsigned>(idx));
            AddCode(m);
            Send(m);
            Orig<TitleFn>(P_TITLE)(idx);
        }

        void SendShell(int msg, uintptr_t ret, uint32_t rep, bool flush) {
            obs::Msg m = NewMsg("shell");
            m.Add("msg=%d", msg);
            if (ret) AddRet(m, "ret", ret);
            if (rep) m.Add("rep=%u", rep);
            if (flush) m.Add("flush=1");
            Send(m);
        }

        void DetourShell(int msg, void* ctx) {
            const uintptr_t ret = reinterpret_cast<uintptr_t>(_ReturnAddress());  // both call sites are tail jumps: the host caller
            // ctx is deliberately not touched (QA: only ids 0x10-0x13 are safe to read).
            // Coalescing: the first of a run is sent, then one line per 64 repeats (rep = repeats so far), and the count is
            // flushed when the id changes. Atomics only; a race can lose or duplicate a line, never block.
            // Pause, quit, revert and restart are the ids the session must see one by one (QA 7b r1): never coalesced.
            const bool always = msg == 0 || msg == 2 || msg == 3 || msg == 4 || msg == 0xD;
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
                if (h2::ShellRepeatDue(c)) SendShell(msg, ret, c, false);
            }
            // Effects: 2 / 0xD set the engine's exit request (no post may follow); 3 = revert to checkpoint, 4 = restart (QA E0 M1).
            if (msg == 2 || msg == 0xD) EffectsSetH2InMission(false, "");
            else if (msg == 3 || msg == 4) EffectsOnH2Revert();
            Orig<ShellFn>(P_SHELL)(msg, ctx);
        }

        void DetourDied(uint32_t handle) {
            const uintptr_t ret = reinterpret_cast<uintptr_t>(_ReturnAddress());
            ActorInfo a;
            ReadActor(handle, &a);  // before: the original frees the actor
            GInfo g;
            ReadGlobals(&g);
            Orig<DiedFn>(P_DIED)(handle);
            h2::DeathKind kind = h2::ClassifyDeath(ret, g_killRet.load(std::memory_order_relaxed));
            obs::Msg m = NewMsg("died");
            m.Add("kind=%s", h2::DeathKindName(kind));
            AddRet(m, "src", ret);
            AddCode(m);
            m.Add("ah=%x", handle);
            if (a.ok) {
                m.Add("unit=%x team=%d squad=%d fsq=%d loc=%x ch=%x b7=%d bd=%d", a.unit, a.team, a.squad, a.fsq, a.loc,
                      a.ch, a.b7, a.bd);
            } else {
                m.Add("unit=- bad=1");
            }
            m.Add("diff=%d", g.ok ? g.diff : -1);
            Send(m);
        }

        // Skull observers (PLAN 8.H2.9b). Each calls the original FIRST and exactly once, then reads/formats/sends: nothing here
        // writes game memory or changes an argument or return value. Forcing skulls is 8.H2.9c.
        void DetourSkullClaim(uint32_t n) {
            const uintptr_t ret = reinterpret_cast<uintptr_t>(_ReturnAddress());
            Orig<SkullClaimFn>(P_SKULL_CLAIM)(n);
            GInfo g;
            ReadGlobals(&g);
            obs::Msg m = NewMsg("skull");
            m.Add("path=claim n=%u", n);
            AddRet(m, "src", ret);
            AddCode(m);
            m.Add("diff=%d", g.ok ? g.diff : -1);
            Send(m);
        }

        bool DetourClaimNotify(int player, int n) {
            const uintptr_t ret = reinterpret_cast<uintptr_t>(_ReturnAddress());
            bool r = Orig<ClaimNotifyFn>(P_CLAIM_NOTIFY)(player, n);
            GInfo g;
            ReadGlobals(&g);
            obs::Msg m = NewMsg("skull");
            m.Add("path=%s n=%d plr=%d", h2::ClaimPathName(h2::ClassifyClaim(ret, g_claimRet.load(std::memory_order_relaxed))), n, player);
            AddRet(m, "src", ret);
            AddCode(m);
            m.Add("diff=%d", g.ok ? g.diff : -1);
            Send(m);
            return r;
        }

        // pre = the active array before the original (stale state from the previous start: QA M2), mask = what MCC hands the
        // engine, act = the array after.
        void DetourSkullApply(void* settings) {
            uint64_t pre = 0, act = 0, mask = 0;
            const bool havePre = ReadActiveSkulls(&pre);
            const bool haveMask = ReadMccMask(static_cast<const uint8_t*>(settings), &mask);
            {
                H2SkullApplyScope scope;  // exception-safe in-flight bracket (F3b QA m2)
                Orig<SkullApplyFn>(P_SKULL_APPLY)(settings);
            }
            const bool haveAct = ReadActiveSkulls(&act);
            GInfo g;
            ReadGlobals(&g);
            obs::Msg m = NewMsg("skull_apply");
            if (haveMask) m.Add("mask=%llx", static_cast<unsigned long long>(mask)); else m.Add("mask=-");
            if (havePre) m.Add("pre=%llx", static_cast<unsigned long long>(pre)); else m.Add("pre=-");
            if (haveAct) m.Add("act=%llx", static_cast<unsigned long long>(act)); else m.Add("act=-");
            m.Add("mode=%d diff=%d", g.ok ? g.mode : -1, g.ok ? g.diff : -1);
            AddCode(m);
            Send(m);
        }

        // SetActiveSkulls: observe like the apply (original first, exactly once, both arguments passed on), plus the gate bracket.
        void DetourSetSkulls(void* self, void* list) {
            uint64_t pre = 0, act = 0;
            const bool havePre = ReadActiveSkulls(&pre);
            {
                H2SkullApplyScope scope;
                Orig<SetSkullsFn>(P_SET_SKULLS)(self, list);
            }
            const bool haveAct = ReadActiveSkulls(&act);
            obs::Msg m = NewMsg("skull_set");
            if (havePre) m.Add("pre=%llx", static_cast<unsigned long long>(pre)); else m.Add("pre=-");
            if (haveAct) m.Add("act=%llx", static_cast<unsigned long long>(act)); else m.Add("act=-");
            m.Add("armed=%llu", static_cast<unsigned long long>(H2SkullArmedApplies()));
            AddCode(m);
            Send(m);
        }

        typedef uint64_t (*UnitDieFn)(uint64_t, uint64_t, uint64_t, uint64_t, uint64_t);

        // The local player's death (DL5b), BEFORE the original: reads only, then reports through deathlink.cpp (a SendAsync, never blocks).
        void ReportPlayerDeath(uint32_t unit, int32_t dmg) {
            uint32_t pu;
            if (!ReadPlayerUnit(&pu) || pu != unit) return;
            uint16_t fl = 0;
            const bool ok = ReadObjFlags(unit, &fl);
            GInfo g;
            ReadGlobals(&g);
            const bool coop = h2::CoopHold(g.ok, g.ok ? g.coop : -1);   // a co-op game (or unreadable): deaths are not sent (research 2)
            const uint32_t ekf = dl::NormalizeKillFlags(dl::LiveGame::H2, fl, ok);
            obs::Msg m = NewMsg("player_die");
            m.Add("unit=%x dmg=%d flags=%s%x coop=%d", unit, dmg, ok ? "" : "-", ok ? fl : 0u, coop ? 1 : 0);
            AddCode(m);
            Send(m);
            DeathLinkOnUnitDeath(g_obs.Pipe(), dl::LiveGame::H2, unit, ekf, false, false, coop);
        }

        // unit_die: all five arguments (the fifth is a stack argument) pass straight through to the original, exactly once; its result is returned
        // unchanged (a pre-hook: nothing is read from the unit after the original).
        uint64_t DetourUnitDie(uint64_t unit, uint64_t dmg, uint64_t vec, uint64_t b, uint64_t c) {
            ReportPlayerDeath(static_cast<uint32_t>(unit), static_cast<int32_t>(dmg));
            return Orig<UnitDieFn>(P_UNIT_DIE)(unit, dmg, vec, b, c);
        }

        void* const kDetours[kHookCount] = { reinterpret_cast<void*>(DetourGameStart),
                                             reinterpret_cast<void*>(DetourStartForMap),
                                             reinterpret_cast<void*>(DetourComplete), reinterpret_cast<void*>(DetourTitle),
                                             reinterpret_cast<void*>(DetourShell), reinterpret_cast<void*>(DetourDied),
                                             reinterpret_cast<void*>(DetourSkullClaim),
                                             reinterpret_cast<void*>(DetourClaimNotify),
                                             reinterpret_cast<void*>(DetourSkullApply),
                                             reinterpret_cast<void*>(DetourSetSkulls),
                                             reinterpret_cast<void*>(DetourUnitDie) };

        // ---- anchors and the observer description (worker thread only) -------------------------------------------
        // Derived anchors are computed into a pending copy (seeded from the published ones) and published by Commit,
        // pinned and before any jump exists.
        struct Derived {
            uintptr_t hdrVar = 0, gVar = 0, actVar = 0, tickVar = 0, killRet = 0, loadRet = 0, resetRet = 0, claimRet = 0, skullArr = 0;
            uintptr_t postFn = 0, freeList = 0, postMod = 0, skullMod = 0, settingsBlob = 0;
            uintptr_t plrVar = 0, objVar = 0, objFn = 0, cinVar = 0, dlMod = 0;   // DL5b
        };

        // Fills only the fields that are still 0, from the resolved signature addresses (installed targets included:
        // the anchors sit beyond the 5 patched bytes). Everything under SEH; nothing is committed here.
        void ComputeDerived(HMODULE h, const obs::ModId& id, const uint8_t* const* a, Derived* d, char* notes, size_t noteCap) {
            if (!d->hdrVar) d->hdrVar = ResolveRip(a[P_CACHE], kHdrFromCache, id.base, id.size);
            if (!d->gVar) d->gVar = ResolveRip(a[P_DIFF], kGlobalsFromDifficulty, id.base, id.size);
            if (!d->actVar) d->actVar = ResolveRip(a[P_DIED], kActorsFromDied, id.base, id.size);
            if (!d->tickVar) d->tickVar = ResolveTickVar(a[P_UNIT_DIE], id.base, id.size);
            // Kill discriminator (M5): unit_die must contain E8 -> actor_died at +0x11F.
            if (!d->killRet && a[P_UNIT_DIE] && a[P_DIED] &&
                obs::CallAtTargets(a[P_UNIT_DIE] + kUnitDieCallOffset, a[P_DIED])) {
                d->killRet = reinterpret_cast<uintptr_t>(a[P_UNIT_DIE]) + kUnitDieKillRetOffset;
            }
            // Skull script path: skull_claim must contain E8 -> claim_notify at +0xF6; its return address marks the script caller.
            if (!d->claimRet && a[P_SKULL_CLAIM] && a[P_CLAIM_NOTIFY] &&
                obs::CallAtTargets(a[P_SKULL_CLAIM] + kSkullNotifyCallOffset, a[P_CLAIM_NOTIFY])) {
                d->claimRet = reinterpret_cast<uintptr_t>(a[P_SKULL_CLAIM]) + kSkullNotifyRetOffset;
            }
            if (!d->plrVar) d->plrVar = ResolveRip(a[P_PLAYERS], kPlayersFromPlayers, id.base, id.size);
            if (!d->objVar) d->objVar = ResolveRip(a[P_UNIT_DIE], kObjTableFromUnitDie, id.base, id.size);
            if (!d->objFn) d->objFn = ResolveObjFn(a[P_UNIT_DIE]);
            if (!d->cinVar) d->cinVar = ResolveRip(a[P_CINEMATIC], kCinFromCinematic, id.base, id.size);
            d->dlMod = reinterpret_cast<uintptr_t>(h);
            if (!d->skullArr) d->skullArr = ResolveImageRel(a[P_SKULL_QUERY], id.base, id.size);
            if (!d->settingsBlob) d->settingsBlob = ResolveRip(a[P_SETTINGS], kBlobFromSettings, id.base, id.size);
            // Timed skulls write the array: it must be committed, writable memory of this very module (the gate pins .data).
            if (!d->skullMod && d->skullArr && SkullArrayWritable(d->skullArr)) d->skullMod = reinterpret_cast<uintptr_t>(h);
            // Effect post: the function (anchor only, never hooked) and the free list its first `lea rcx` loads (16-aligned SLIST_HEADER).
            if (!d->freeList) {
                const uintptr_t fl = ResolveRip(a[P_SHELL_CMD], kFreeListFromShellStringCmd, id.base, id.size);
                if (fl && !(fl & 0xF)) {
                    d->freeList = fl;
                    d->postFn = reinterpret_cast<uintptr_t>(a[P_SHELL_CMD]);
                    d->postMod = reinterpret_cast<uintptr_t>(h);
                }
            }
            // Load return address: game_start_for_map's first call is game_start. Reset = the other caller of game_start.
            if (!d->loadRet && a[P_START_FOR_MAP] && a[P_GAME_START] &&
                obs::CallAtTargets(a[P_START_FOR_MAP] + kStartCallOffset, a[P_GAME_START])) {
                d->loadRet = reinterpret_cast<uintptr_t>(a[P_START_FOR_MAP]) + kStartRetOffset;
            }
            if (d->loadRet && !d->resetRet) {
                const uint8_t* loadSite = a[P_START_FOR_MAP] + kStartCallOffset;
                const uint8_t* sites[4] = {};
                size_t n = obs::CallSitesInModule(h, a[P_GAME_START], sites, 4);
                if (n == kGameStartCallSites) {
                    for (size_t k = 0; k < n; k++)
                        if (sites[k] != loadSite) d->resetRet = reinterpret_cast<uintptr_t>(sites[k]) + 5;
                } else {
                    snprintf(notes + strlen(notes), noteCap - strlen(notes), "game_start has %zu direct callers (expected %zu): reset not classified. ", n, kGameStartCallSites);
                }
            }
        }

        Derived g_pending;

        void Decorate(obs::Msg& m) {
            int tick;
            if (ReadTick(&tick)) m.Add("tick=%d", tick);
            else m.Add("tick=-");
        }

        void Derive(const obs::DeriveCtx& c) {
            Derived& d = g_pending;
            d.hdrVar = g_hdrVar; d.gVar = g_gVar; d.actVar = g_actVar; d.tickVar = g_tickVar;
            d.killRet = g_killRet; d.loadRet = g_loadRet; d.resetRet = g_resetRet; d.claimRet = g_claimRet; d.skullArr = g_skullArr;
            d.postFn = g_postFn; d.freeList = g_freeList; d.postMod = g_postMod; d.skullMod = g_skullMod; d.settingsBlob = g_settingsBlob;
            d.plrVar = g_plrVar; d.objVar = g_objVar; d.objFn = g_objFn; d.cinVar = g_cinVar; d.dlMod = g_dlMod;
            ComputeDerived(c.h, c.id, c.addr, &d, c.notes, c.noteCap);
        }

        void Commit() {
            const Derived& d = g_pending;
            g_hdrVar = d.hdrVar; g_gVar = d.gVar; g_actVar = d.actVar; g_tickVar = d.tickVar;
            g_killRet = d.killRet; g_loadRet = d.loadRet; g_resetRet = d.resetRet;
            g_claimRet = d.claimRet; g_skullArr = d.skullArr;
            g_postFn = d.postFn; g_freeList = d.freeList; g_postMod = d.postMod;
            g_skullMod = d.skullMod; g_settingsBlob = d.settingsBlob;
            g_plrVar = d.plrVar; g_objVar = d.objVar; g_objFn = d.objFn; g_cinVar = d.cinVar; g_dlMod = d.dlMod;
            H2SkullPublish(d.skullMod ? d.skullArr : 0, d.skullMod, d.settingsBlob ? d.settingsBlob + kApplyMaskOffset : 0);
        }

        // Runs whenever the module is forgotten (unload, replace, re-attach, shutdown): BEFORE any hook of the next module exists, so the
        // effects reset below can never wipe a mission flag a new hook just set (lesson 2026-11-29: MCC reloads game DLLs on every
        // return to its menu, so an install-time reset must come before the hooks that can arm it).
        void ClearAnchors() {
            g_hdrVar = 0; g_gVar = 0; g_actVar = 0; g_tickVar = 0;
            g_loadRet = 0; g_resetRet = 0; g_killRet = 0; g_claimRet = 0; g_skullArr = 0;
            g_postFn = 0; g_freeList = 0; g_postMod = 0; g_skullMod = 0; g_settingsBlob = 0;
            g_plrVar = 0; g_objVar = 0; g_objFn = 0; g_cinVar = 0; g_dlMod = 0;
            H2SkullForget();  // identity to 0 first, gate reset: before any hook of the next module exists
            EffectsOnH2Gone();
        }

        bool AnchorsMissing() {
            return !g_hdrVar.load() || !g_gVar.load() || !g_actVar.load() || !g_tickVar.load() || !g_killRet.load() ||
                   !g_loadRet.load() || !g_resetRet.load() || !g_claimRet.load() || !g_skullArr.load() || !g_postFn.load() ||
                   !g_freeList.load() || !g_skullMod.load() || !g_plrVar.load() || !g_objVar.load() || !g_objFn.load() || !g_cinVar.load();
        }

        void Report() {
            if (!g_killRet.load()) printf("[h2] unit_die -> actor_died link not verified: deaths are reported as kind=unknown\n");
            if (!g_loadRet.load()) printf("[h2] game_start_for_map -> game_start link not verified: starts are reported as kind=other\n");
            if (!g_tickVar.load()) printf("[h2] game_time_get not verified: events carry tick=-\n");
            if (!g_claimRet.load()) printf("[h2] skull_claim -> claim_notify link not verified: claim_notify lines are path=notify_unknown\n");
            if (!g_skullArr.load()) printf("[h2] skull active array not verified: skull_apply lines carry pre=- act=-\n");
            if (!g_settingsBlob.load()) printf("[h2] saved skull mask not verified: skull ownership is read from the active array only\n");
            if (!g_skullMod.load()) printf("[h2] skull active array not writable / not verified: timed skull items are skipped\n");
            if (!g_plrVar.load() || !g_objVar.load() || !g_objFn.load()) printf("[h2] players / object anchors not verified: DeathLink send is off\n");
            if (!g_cinVar.load()) printf("[h2] cinematic state not verified: DeathLink receive is off (cutscene unreadable)\n");
            if (!g_postFn.load() || !g_freeList.load()) printf("[h2] shell_string_cmd / its free list not verified: Halo 2 effect items are held\n");
        }

        void InstallFields(obs::Msg& ins) {
            ins.Add("hdr=%d g=%d act=%d tick=%d kill=%d load=%d reset=%d", g_hdrVar.load() ? 1 : 0, g_gVar.load() ? 1 : 0,
                    g_actVar.load() ? 1 : 0, g_tickVar.load() ? 1 : 0, g_killRet.load() ? 1 : 0, g_loadRet.load() ? 1 : 0,
                    g_resetRet.load() ? 1 : 0);
            ins.Add("claim=%d skarr=%d post=%d", g_claimRet.load() ? 1 : 0, g_skullArr.load() ? 1 : 0, g_postFn.load() && g_freeList.load() ? 1 : 0);
            ins.Add("plr=%d obj=%d objfn=%d cin=%d", g_plrVar.load() ? 1 : 0, g_objVar.load() ? 1 : 0, g_objFn.load() ? 1 : 0, g_cinVar.load() ? 1 : 0);
            // DEATHLINK_CAPS for Halo 2 (the pipe flushes it on the next tick). Send needs the player / object anchors, receive the post channel and the cutscene byte.
            const bool sendOk = g_plrVar.load() && g_objVar.load() && g_objFn.load();
            const bool recvOk = g_postFn.load() && g_freeList.load() && g_cinVar.load();
            DeathLinkReportCaps(nullptr, dl::LiveGame::H2, sendOk, recvOk,
                                !sendOk ? "no_player_anchors" : !g_cinVar.load() ? "no_cutscene_anchor" : !recvOk ? "no_post_channel" : "ok");
        }

        // observe_logging=0 must not silently switch DeathLink off (QA M1): while the launcher says the seed has death_link on, the hooks stay.
        bool KeepWhenLoggingOff() { return DeathLinkSeedOn(); }
        const obs::ObserverSpec kSpec = { h2::kTag, "h2", "halo2.dll", P_COUNT, kHookCount, kPatName, kPatText, kDetours,
                                          Decorate, Derive, Commit, ClearAnchors, AnchorsMissing, Report, InstallFields, KeepWhenLoggingOff };
        obs::ModuleObserver g_obs(kSpec);
    }  // namespace

    void H2Tick(PipeClient* pipe) {
        g_obs.Tick(pipe, GetModuleHandleA("halo2.dll"));  // no refcount: a compare only
    }

    void UninstallH2Observe() {
        g_obs.Uninstall();
    }

    // ---- effect items ---------------------------------------------------------------------------------------------
    bool H2EngineReady() {
        const uintptr_t mod = g_postMod.load(std::memory_order_acquire);
        return mod && g_postFn.load() && g_freeList.load() && reinterpret_cast<uintptr_t>(GetModuleHandleA("halo2.dll")) == mod;
    }

    bool H2CanPost() {
        return H2EngineReady() && h2::DepthOk(ReadFreeDepth(g_freeList.load()));
    }

    bool H2PostHaloScript(const char* command) {
        const uintptr_t fn = g_postFn.load(), list = g_freeList.load(), mod = g_postMod.load();
        char line[h2::kHsLineMax];
        if (!fn || !list || !mod || !h2::FormatHsLine(command, line, sizeof(line))) return false;
        obs::Pin pin;  // QA E0 m7: the module cannot unload between the identity check and the end of the call
        if (!pin.Acquire("halo2.dll", reinterpret_cast<HMODULE>(mod))) return false;
        return CallShellStringCmd(fn, list, line);
    }

    bool H2TickAnchored() { return g_tickVar.load() != 0; }

    bool H2ReadTick(int* tick) {
        return tick && ReadTick(tick);
    }

    int H2CutsceneState(bool pin) {
        const uintptr_t mod = g_dlMod.load(std::memory_order_acquire);
        if (!mod) return -1;
        obs::Pin p;
        if (pin) {
            if (!p.Acquire("halo2.dll", reinterpret_cast<HMODULE>(mod))) return -1;
        }   // pin = false: on the game thread inside a halo2 detour the module cannot unload while its own code runs (QA m6): no loader call
        return ReadCinByte();
    }

    bool H2CoopHold() {
        GInfo g;
        ReadGlobals(&g);
        return h2::CoopHold(g.ok, g.ok ? g.coop : -1);
    }

}  // namespace haloap
