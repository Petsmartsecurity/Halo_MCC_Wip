// ScopedThread: destruction of a still-running thread must join, not std::terminate (launcher exit crash).
#include "scoped_thread.h"
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>

using haloap::ScopedThread;

static int g_fail = 0;
#define CHECK(c) do { if (!(c)) { std::printf("FAIL line %d: %s\n", __LINE__, #c); g_fail++; } } while (0)

int main() {
    std::atomic<bool> stop{ false };
    std::atomic<bool> finished{ false };
    {
        ScopedThread t([&] {
            while (!stop.load()) std::this_thread::sleep_for(std::chrono::milliseconds(5));
            std::this_thread::sleep_for(std::chrono::milliseconds(20));
            finished.store(true);
        });
        CHECK(t.Joinable());
        stop.store(true);
        // falls out of scope still joinable: must join (a bare std::thread would abort here)
    }
    CHECK(finished.load());

    // Explicit Join is idempotent and the destructor after it is a no-op.
    std::atomic<int> runs{ 0 };
    {
        ScopedThread t([&] { runs++; });
        t.Join();
        CHECK(!t.Joinable());
        t.Join();
        CHECK(runs.load() == 1);
    }

    // Move assignment joins the thread it replaces.
    std::atomic<bool> first{ false };
    {
        ScopedThread t([&] { std::this_thread::sleep_for(std::chrono::milliseconds(30)); first.store(true); });
        t = ScopedThread([] {});
        CHECK(first.load());
    }

    // Default constructed is safe.
    { ScopedThread t; CHECK(!t.Joinable()); }

    if (g_fail) { std::printf("test_scoped_thread: %d failure(s)\n", g_fail); return 1; }
    std::printf("test_scoped_thread: all passed\n");
    return 0;
}
