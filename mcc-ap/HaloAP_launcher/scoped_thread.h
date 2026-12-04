#pragma once

#include <thread>
#include <utility>

namespace haloap {

// std::thread that joins in its destructor instead of calling std::terminate.
// A plain std::thread destroyed while joinable aborts the process (launcher exit crash,
// docs/stage-reports/fix-launcher-exit-crash.md). Join() is idempotent.
// The owner must still signal the thread to stop before it is destroyed or joined.
class ScopedThread {
public:
    ScopedThread() = default;
    template <class F, class... Args>
    explicit ScopedThread(F&& f, Args&&... args)
        : m_thread(std::forward<F>(f), std::forward<Args>(args)...) {}
    ScopedThread(ScopedThread&&) = default;
    ScopedThread& operator=(ScopedThread&& other) noexcept {
        if (this != &other) {
            Join();
            m_thread = std::move(other.m_thread);
        }
        return *this;
    }
    ScopedThread(const ScopedThread&) = delete;
    ScopedThread& operator=(const ScopedThread&) = delete;
    ~ScopedThread() { Join(); }

    bool Joinable() const { return m_thread.joinable(); }
    // std::thread-style spellings so existing call sites keep working.
    bool joinable() const { return Joinable(); }
    void join() { Join(); }
    void Join() {
        if (m_thread.joinable()) m_thread.join();
    }

private:
    std::thread m_thread;
};

}  // namespace haloap
