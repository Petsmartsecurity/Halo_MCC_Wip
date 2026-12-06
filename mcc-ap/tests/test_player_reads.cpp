// Plain C++ tests for hooks/player_reads_logic.h (ADR-008 DL5): the players-array walk of each game's layout and the gen3 object-flag read,
// on fake memory laid out like the games' (offsets from docs/research/deathlink-all-games.md; the real layouts are re-proven against the
// installed DLLs by tests/test_deathlink_hooks.py).
#include "hooks/player_reads_logic.h"

#include <cstdio>
#include <cstring>
#include <vector>

using namespace haloap::pr;

static int g_checks = 0;
static int g_failures = 0;
#define CHECK(cond) do { ++g_checks; if (!(cond)) { ++g_failures; \
    std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); } } while (0)

template <class T> static void Put(std::vector<uint8_t>& b, size_t off, T v) { std::memcpy(b.data() + off, &v, sizeof(T)); }

// One fake array: header 0x100 bytes, bitmap, data. `units[i]` = unit handle of element i (kNoUnit = none), `used` bit mask.
struct Fake {
    std::vector<uint8_t> mem;
    const uint8_t* arr() const { return mem.data(); }
};

static Fake Build(const PlayerLayout& l, uint32_t used, const uint32_t* units, int n, uint32_t count) {
    Fake f;
    const size_t bitmapAt = 0x100, dataAt = 0x200;
    f.mem.assign(dataAt + static_cast<size_t>(l.stride) * 16 + 64, 0);
    if (l.sizeBytes == 8) Put<uint64_t>(f.mem, l.sizeOff, l.stride); else Put<uint32_t>(f.mem, l.sizeOff, l.stride);
    Put<int32_t>(f.mem, l.countOff, static_cast<int32_t>(count));
    if (l.relative) {
        Put<int64_t>(f.mem, l.dataOff, static_cast<int64_t>(dataAt));
        Put<int64_t>(f.mem, l.bitmapOff, static_cast<int64_t>(bitmapAt));
    } else {
        Put<uintptr_t>(f.mem, l.dataOff, reinterpret_cast<uintptr_t>(f.mem.data() + dataAt));
        Put<uintptr_t>(f.mem, l.bitmapOff, reinterpret_cast<uintptr_t>(f.mem.data() + bitmapAt));
    }
    Put<uint32_t>(f.mem, bitmapAt, used);
    for (int i = 0; i < n; i++) Put<uint32_t>(f.mem, dataAt + static_cast<size_t>(i) * l.stride + l.unitOff, units[i]);
    return f;
}

static void TestLayouts() {
    const PlayerLayout all[] = { kH2Players, kH3Players, kOdstPlayers, kReachPlayers };
    for (const PlayerLayout& l : all) {
        uint32_t u = 0;
        const uint32_t one[] = { 0xE1A40021u };
        Fake a = Build(l, 0x1, one, 1, 1);
        CHECK(FirstPlayerUnit(a.arr(), l, &u) && u == 0xE1A40021u);
        // element 0 not in use, element 1 in use: the first IN-USE element
        const uint32_t two[] = { 0x11111111u, 0x22220002u };
        Fake b = Build(l, 0x2, two, 2, 2);
        CHECK(FirstPlayerUnit(b.arr(), l, &u) && u == 0x22220002u);
        // a used element without a unit (-1) is skipped, the next one with a unit wins (the `players` list rule)
        const uint32_t nu[] = { kNoUnit, 0x33330003u };
        Fake c = Build(l, 0x3, nu, 2, 2);
        CHECK(FirstPlayerUnit(c.arr(), l, &u) && u == 0x33330003u);
        // nobody has a unit / nothing in use / count 0 / wrong element size / no data: no answer
        const uint32_t none[] = { kNoUnit };
        Fake d = Build(l, 0x1, none, 1, 1);
        CHECK(!FirstPlayerUnit(d.arr(), l, &u));
        Fake e = Build(l, 0x0, one, 1, 1);
        CHECK(!FirstPlayerUnit(e.arr(), l, &u));
        Fake f0 = Build(l, 0x1, one, 1, 0);
        CHECK(!FirstPlayerUnit(f0.arr(), l, &u));
        Fake g = Build(l, 0x1, one, 1, 1);
        if (l.sizeBytes == 8) Put<uint64_t>(g.mem, l.sizeOff, l.stride + 8); else Put<uint32_t>(g.mem, l.sizeOff, l.stride + 8);
        CHECK(!FirstPlayerUnit(g.arr(), l, &u));
        Fake h = Build(l, 0x1, one, 1, 1);
        if (l.relative) Put<int64_t>(h.mem, l.dataOff, 0); else Put<uintptr_t>(h.mem, l.dataOff, 0);
        CHECK(!FirstPlayerUnit(h.arr(), l, &u));
        CHECK(!FirstPlayerUnit(nullptr, l, &u));
        // the count is capped: a huge count never reads past kMaxPlayers elements (element 20 would be outside the fake data)
        Fake big = Build(l, 0x0, one, 1, 100000);
        CHECK(!FirstPlayerUnit(big.arr(), l, &u));
        // in-use count: one player = 1, two = 2 (co-op), mismatch / null = -1
        Fake one1 = Build(l, 0x1, one, 1, 1);
        CHECK(InUseCount(one1.arr(), l) == 1 && SafeInUseCount(one1.arr(), l) == 1);
        const uint32_t pair[] = { 0x1u, 0x2u };
        Fake co = Build(l, 0x3, pair, 2, 2);
        CHECK(InUseCount(co.arr(), l) == 2);
        CHECK(InUseCount(nullptr, l) == -1 && SafeInUseCount(reinterpret_cast<const uint8_t*>(0x10), l) == -1);
        CHECK(InUseCount(g.arr(), l) == -1);
        // safe wrapper: an unreadable pointer is false, not a crash
        CHECK(!SafeFirstPlayerUnit(reinterpret_cast<const uint8_t*>(0x10), l, &u));
    }
    // layouts as the research states them
    CHECK(kH2Players.stride == 0x224 && kH2Players.unitOff == 0x2C && kH2Players.relative);
    CHECK(kH3Players.stride == 0x2F8 && kOdstPlayers.stride == 0x418 && kReachPlayers.stride == 0x490 && kH3Players.unitOff == 0x28);
    CHECK(kReachPlayers.countOff == 0x44 && kReachPlayers.dataOff == 0x50 && kReachPlayers.bitmapOff == 0x58 && kReachPlayers.sizeBytes == 8);
}

static void TestObjectFlags() {
    const ObjectLayout all[] = { kH3Objects, kOdstObjects, kReachObjects };
    for (const ObjectLayout& l : all) {
        // tls block -> array -> header table (absolute) -> entries of 0x18 with the object pointer at +0x10 -> flag word
        std::vector<uint8_t> tls(0x100, 0), arr(0x100, 0), hdr(0x18 * 8 + 0x10, 0), obj(0x200, 0);
        Put<uintptr_t>(tls, l.tlsOff, reinterpret_cast<uintptr_t>(arr.data()));
        Put<uintptr_t>(arr, l.dataOff, reinterpret_cast<uintptr_t>(hdr.data()));
        Put<uintptr_t>(hdr, kObjEntryOff + 3 * kObjEntrySize, reinterpret_cast<uintptr_t>(obj.data()));
        Put<uint32_t>(obj, l.flagsOff, 0x00800044u);
        uint32_t fl = 0;
        CHECK(SafeObjectFlags(tls.data(), l, 0xABCD0003u, &fl) && fl == 0x00800044u);       // index = low 16 bits, salt ignored
        CHECK(!SafeObjectFlags(tls.data(), l, 0x00000004u, &fl));                          // entry 4 has no object
        CHECK(!SafeObjectFlags(tls.data(), l, 0xFFFFFFFFu, &fl));
        CHECK(!SafeObjectFlags(nullptr, l, 3, &fl));
        Put<uintptr_t>(tls, l.tlsOff, 0);
        CHECK(!SafeObjectFlags(tls.data(), l, 3, &fl));
    }
    CHECK(kH3Objects.flagsOff == 0x110 && kOdstObjects.flagsOff == 0x104 && kReachObjects.flagsOff == 0x138);
    CHECK(kH3Objects.tlsOff == 0x38 && kOdstObjects.tlsOff == 0x20 && kReachObjects.tlsOff == 0x10 && kReachObjects.dataOff == 0x50);
    // the TLS array of players
    std::vector<uint8_t> tls(0x40, 0), arr(8, 0);
    Put<uintptr_t>(tls, kReachPlayersTls, reinterpret_cast<uintptr_t>(arr.data()));
    CHECK(SafePlayersArray(tls.data(), kReachPlayersTls) == arr.data() && SafePlayersArray(nullptr, 0x10) == nullptr);
}

int main() {
    TestLayouts();
    TestObjectFlags();
    std::printf("test_player_reads: %d checks, %d failed\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
