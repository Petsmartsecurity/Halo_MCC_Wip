// Plain C++ tests for the DeathLink amnesty counter (ADR-008 addendum, DL4): threshold logic, clamping, file name, persistence.
#include "deathlink_amnesty.h"

#include <cstdio>
#include <filesystem>
#include <fstream>
#include <string>

using namespace haloap;

static int g_checks = 0;
static int g_failures = 0;
#define CHECK(cond) do { ++g_checks; if (!(cond)) { ++g_failures; \
    std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); } } while (0)

static void TestThresholdOne() {
    AmnestyCounter c;                                   // memory only, default threshold 1
    for (int i = 0; i < 5; ++i) {
        auto r = c.OnCountedDeath();
        CHECK(r.send && r.of == 1);
    }
    CHECK(c.Count() == 0);
}

static void TestThresholdThree() {
    AmnestyCounter c;
    c.Bind("", 3);
    auto r = c.OnCountedDeath();
    CHECK(!r.send && r.count == 1 && r.of == 3);
    r = c.OnCountedDeath();
    CHECK(!r.send && r.count == 2 && r.of == 3);
    r = c.OnCountedDeath();
    CHECK(r.send && r.count == 3 && r.of == 3);         // death 3 sends...
    CHECK(c.Count() == 0);                              // ...and the counter resets
    r = c.OnCountedDeath();
    CHECK(!r.send && r.count == 1);
}

static void TestClamp() {
    CHECK(ClampAmnesty(-5) == 1);
    CHECK(ClampAmnesty(0) == 1);
    CHECK(ClampAmnesty(1) == 1);
    CHECK(ClampAmnesty(20) == 20);
    CHECK(ClampAmnesty(21) == 20);
    CHECK(ClampAmnesty(1000000000000LL) == 20);
    AmnestyCounter c;
    c.Bind("", 99);
    CHECK(c.Threshold() == 20);
}

static void TestFileName() {
    const std::string a = AmnestyFileName("seedA", "Slot");
    CHECK(a == AmnestyFileName("seedA", "Slot"));
    CHECK(a != AmnestyFileName("seedB", "Slot"));       // keyed by seed
    CHECK(a != AmnestyFileName("seedA", "Other"));      // and by slot
    CHECK(a.rfind("haloap_amnesty_", 0) == 0 && a.size() == std::string("haloap_amnesty_").size() + 16 + 4);
    CHECK(a.find('/') == std::string::npos && a.find('\\') == std::string::npos);
}

static void TestPersistence() {
    const auto dir = std::filesystem::temp_directory_path();
    const std::string path = (dir / AmnestyFileName("test-seed", "AmnestySlot")).string();
    std::filesystem::remove(path);
    {
        AmnestyCounter c;
        c.Bind(path, 3);
        CHECK(c.Count() == 0);
        CHECK(!c.OnCountedDeath().send);                // death 1, saved
        CHECK(std::filesystem::exists(path));
    }
    {
        AmnestyCounter c;                               // "launcher restart": a new object reads the file
        c.Bind(path, 3);
        CHECK(c.Count() == 1);
        auto r = c.OnCountedDeath();
        CHECK(!r.send && r.count == 2);
    }
    {
        AmnestyCounter c;
        c.Bind(path, 3);
        CHECK(c.Count() == 2);
        CHECK(c.OnCountedDeath().send);                 // the 3rd death after the restart sends and resets (also on disk)
    }
    {
        AmnestyCounter c;
        c.Bind(path, 3);
        CHECK(c.Count() == 0);
        c.OnCountedDeath();
        c.Bind(path, 3);                                // same path again keeps the in-memory count
        CHECK(c.Count() == 1);
        c.Bind((dir / AmnestyFileName("test-seed", "OtherSlot")).string(), 3);   // another seed + slot starts at 0
        CHECK(c.Count() == 0);
    }
    {   // a threshold lowered below the saved count sends at once; garbage reads as 0
        { std::ofstream f(path, std::ios::trunc); f << "COUNT 2\n"; }
        AmnestyCounter c;
        c.Bind(path, 2);
        CHECK(c.OnCountedDeath().send);
        { std::ofstream f(path, std::ios::trunc); f << "garbage\n"; }
        AmnestyCounter d;
        d.Bind(path, 3);
        CHECK(d.Count() == 0);
        { std::ofstream f(path, std::ios::trunc); f << "COUNT -4\n"; }
        AmnestyCounter e;
        e.Bind(path, 3);
        CHECK(e.Count() == 0);
    }
    std::filesystem::remove(path);
    std::filesystem::remove((dir / AmnestyFileName("test-seed", "OtherSlot")));
}

int main() {
    TestThresholdOne();
    TestThresholdThree();
    TestClamp();
    TestFileName();
    TestPersistence();
    std::printf("test_deathlink_amnesty: %d checks, %d failed\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
