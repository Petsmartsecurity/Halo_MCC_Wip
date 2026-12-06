#pragma once
// Reads of the local player's unit and of an object's kill-flag word, for the DeathLink send detours of Halo 2, Halo 3, ODST and Reach
// (ADR-008 DL5, docs/research/deathlink-all-games.md sections 2-5). Plain memory reads under SEH, no game call, no write: the detour runs
// on the game thread BEFORE the original unit_die. Pure of Windows headers except the MSVC __try, so mcc-ap/tests/test_player_reads.cpp can
// run them on fake memory.
//
// The players data array (all four games): header +count bound, +used-bitmap (bit i = element i in use), +element 0, +element size; the
// element's unit handle (-1 = no unit). `(list_get (players) 0)` is the first IN-USE element whose unit != -1 (V: the `players` evaluators
// 0x78bd70 / 0x1e218c / 0x214990 / 0x199634 iterate exactly so), and that is the unit this returns.
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace haloap {
namespace pr {

    struct PlayerLayout {
        bool relative;      // header pointers are offsets from the array (Halo 2) rather than absolute pointers (gen3)
        size_t sizeOff;     // element size
        int sizeBytes;      // 4 or 8
        size_t countOff;    // int: the highest used index + 1 (the iteration bound)
        size_t dataOff;     // pointer / offset of element 0
        size_t bitmapOff;   // pointer / offset of the in-use bitmap
        uint32_t stride;    // expected element size: a mismatch fails closed
        size_t unitOff;     // element: the player's unit handle
    };

    constexpr uint32_t kMaxPlayers = 16;   // the iteration never looks past this many elements

    constexpr uint32_t kNoUnit = 0xFFFFFFFFu;

    // Halo 2: global array pointer, offsets. Stride 0x224, unit +0x2c (V: evaluate 0x78bd70 / iterator 0x67b360).
    constexpr PlayerLayout kH2Players = { true, 0x24, 4, 0x3C, 0x48, 0x50, 0x224, 0x2C };
    // Halo 3 / ODST: array = tls[0x10], absolute pointers. Stride 0x2f8 / 0x418, unit +0x28 (V: 0x1e218c / 0x214990).
    constexpr PlayerLayout kH3Players = { false, 0x24, 4, 0x3C, 0x48, 0x50, 0x2F8, 0x28 };
    constexpr PlayerLayout kOdstPlayers = { false, 0x24, 4, 0x3C, 0x48, 0x50, 0x418, 0x28 };
    // Reach: array = tls[0x18]; element size is a 64-bit field at +0x20, count +0x44, data +0x50, bitmap +0x58. Stride 0x490, unit +0x28.
    constexpr PlayerLayout kReachPlayers = { false, 0x20, 8, 0x44, 0x50, 0x58, 0x490, 0x28 };

    inline bool ReadPtrField(const uint8_t* arr, size_t off, bool relative, const uint8_t** out) {
        if (relative) {
            int64_t rel;
            std::memcpy(&rel, arr + off, sizeof(rel));
            if (rel <= 0 || rel > 0x10000000) return false;   // 0 = no data
            *out = arr + rel;
        } else {
            uintptr_t p;
            std::memcpy(&p, arr + off, sizeof(p));
            if (!p) return false;
            *out = reinterpret_cast<const uint8_t*>(p);
        }
        return true;
    }

    // The unit of the first in-use player element that has one. false = no player unit (or a layout that does not match: fail closed).
    // `arr` is game memory: the CALLER wraps this in SEH (SafeFirstPlayerUnit below).
    inline bool FirstPlayerUnit(const uint8_t* arr, const PlayerLayout& l, uint32_t* unit) {
        if (!arr) return false;
        uint64_t size = 0;
        if (l.sizeBytes == 8) std::memcpy(&size, arr + l.sizeOff, 8);
        else { uint32_t s32; std::memcpy(&s32, arr + l.sizeOff, 4); size = s32; }
        if (size != l.stride) return false;
        int32_t count;
        std::memcpy(&count, arr + l.countOff, 4);
        if (count <= 0) return false;
        if (static_cast<uint32_t>(count) > kMaxPlayers) count = static_cast<int32_t>(kMaxPlayers);
        const uint8_t* data;
        const uint8_t* bitmap;
        if (!ReadPtrField(arr, l.dataOff, l.relative, &data) || !ReadPtrField(arr, l.bitmapOff, l.relative, &bitmap)) return false;
        for (int32_t i = 0; i < count; i++) {
            uint32_t word;
            std::memcpy(&word, bitmap + (i >> 5) * 4, 4);
            if (!((word >> (i & 31)) & 1)) continue;
            uint32_t u;
            std::memcpy(&u, data + static_cast<size_t>(i) * l.stride + l.unitOff, 4);
            if (u != kNoUnit) { *unit = u; return true; }
        }
        return false;
    }

    // How many player elements are in use (a co-op game has more than one). -1 = unreadable / layout mismatch (fail closed).
    inline int InUseCount(const uint8_t* arr, const PlayerLayout& l) {
        if (!arr) return -1;
        uint64_t size = 0;
        if (l.sizeBytes == 8) std::memcpy(&size, arr + l.sizeOff, 8);
        else { uint32_t s32; std::memcpy(&s32, arr + l.sizeOff, 4); size = s32; }
        if (size != l.stride) return -1;
        int32_t count;
        std::memcpy(&count, arr + l.countOff, 4);
        if (count < 0) return -1;
        if (static_cast<uint32_t>(count) > kMaxPlayers) count = static_cast<int32_t>(kMaxPlayers);
        const uint8_t* bitmap;
        if (!ReadPtrField(arr, l.bitmapOff, l.relative, &bitmap)) return -1;
        int n = 0;
        for (int32_t i = 0; i < count; i++) {
            uint32_t word;
            std::memcpy(&word, bitmap + (i >> 5) * 4, 4);
            n += (word >> (i & 31)) & 1;
        }
        return n;
    }

    inline int SafeInUseCount(const uint8_t* arr, const PlayerLayout& l) {
        __try {
            return InUseCount(arr, l);
        }
        __except (1) {
            return -1;
        }
    }

    inline bool SafeFirstPlayerUnit(const uint8_t* arr, const PlayerLayout& l, uint32_t* unit) {
        __try {
            return FirstPlayerUnit(arr, l, unit);
        }
        __except (1) {
            return false;
        }
    }

    // gen3 object access: tls[objTls] -> pointer to a data array whose element-0 pointer (absolute, at dataOff) points at 0x18-byte entries
    // { ..., +0x10 = the object pointer } (V: unit_die and unit_kill of each game use exactly this expression).
    struct ObjectLayout {
        size_t tlsOff;      // slot in the game's TLS block holding the object header array
        size_t dataOff;     // 0x48 (H3, ODST) / 0x50 (Reach)
        size_t flagsOff;    // the object's flag word (u32): scripted kill = ScriptMask
    };
    constexpr size_t kObjEntryOff = 0x10, kObjEntrySize = 0x18;
    constexpr ObjectLayout kH3Objects = { 0x38, 0x48, 0x110 };
    constexpr ObjectLayout kOdstObjects = { 0x20, 0x48, 0x104 };
    constexpr ObjectLayout kReachObjects = { 0x10, 0x50, 0x138 };
    constexpr size_t kH3PlayersTls = 0x10, kOdstPlayersTls = 0x10, kReachPlayersTls = 0x18;

    // The flag word of object `handle` (u32; index = low 16 bits). false = unreadable. `tls` is the game's TLS block (game thread only).
    inline bool SafeObjectFlags(const uint8_t* tls, const ObjectLayout& l, uint32_t handle, uint32_t* flags) {
        __try {
            if (!tls || handle == kNoUnit) return false;
            const uint8_t* arr = *reinterpret_cast<const uint8_t* const*>(tls + l.tlsOff);
            if (!arr) return false;
            const uint8_t* hdr = *reinterpret_cast<const uint8_t* const*>(arr + l.dataOff);
            if (!hdr) return false;
            const uint8_t* obj = *reinterpret_cast<const uint8_t* const*>(hdr + kObjEntryOff + static_cast<size_t>(handle & 0xFFFF) * kObjEntrySize);
            if (!obj) return false;
            *flags = *reinterpret_cast<const uint32_t*>(obj + l.flagsOff);
            return true;
        }
        __except (1) {
            return false;
        }
    }

    // The players array pointer of a gen3 game: tls[playersTls].
    inline const uint8_t* SafePlayersArray(const uint8_t* tls, size_t playersTls) {
        __try {
            return tls ? *reinterpret_cast<const uint8_t* const*>(tls + playersTls) : nullptr;
        }
        __except (1) {
            return nullptr;
        }
    }

}  // namespace pr
}  // namespace haloap
