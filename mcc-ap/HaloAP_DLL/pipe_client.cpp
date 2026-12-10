#include "pipe_client.h"
#include "item_handler.h"
#include "hooks/skull_hook.h"
#include "hooks/effects.h"
#include "hooks/deathlink.h"
#include "hooks/module_observer.h"
#include "hooks/gen3_lock_logic.h"
#include "hooks/reach_skull_logic.h"
#include "shared/observe_setting.h"
#include "shared/common.h"
#include <cstdio>
#include <vector>
#include <cstdint>

PipeClient::PipeClient() = default;

PipeClient::~PipeClient()
{
    Stop();
}

bool PipeClient::Connect()
{
    m_shutdownEvent = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    if (!m_shutdownEvent)
    {
        printf("[pipe] CreateEvent failed: %lu\n", GetLastError());
        return false;
    }

    m_pipe = CreateFileW(
        haloap::kPipeName,
        GENERIC_READ | GENERIC_WRITE,
        0,
        nullptr,
        OPEN_EXISTING,
        FILE_FLAG_OVERLAPPED, // <-- async
        nullptr
    );

    if (m_pipe == INVALID_HANDLE_VALUE)
    {
        printf("[pipe] CreateFile failed: %lu\n", GetLastError());
        CloseHandle(m_shutdownEvent);
        m_shutdownEvent = nullptr;
        return false;
    }

    m_connected.store(true);
    m_thread = std::thread(&PipeClient::ReaderThreadMain, this);
    m_senderThread = std::thread(&PipeClient::SenderThreadMain, this);
    return true;
}

void PipeClient::Stop()
{
    if (m_shutdown.exchange(true))
    {
        return;
    }
    m_connected.store(false);

    if (m_shutdownEvent)
    {
        SetEvent(m_shutdownEvent);
    }
    m_sendQueueCv.notify_all();

    if (m_thread.joinable())
    {
        m_thread.join();
    }

    if (m_senderThread.joinable())
    {
        m_senderThread.join();
    }

    if (m_pipe != INVALID_HANDLE_VALUE)
    {
        CloseHandle(m_pipe);
        m_pipe = INVALID_HANDLE_VALUE;
    }

    if (m_shutdownEvent)
    {
        CloseHandle(m_shutdownEvent);
        m_shutdownEvent = nullptr;
    }
}

bool PipeClient::Send(const std::string& message)
{
    if (!m_connected.load() || m_pipe == INVALID_HANDLE_VALUE)
    {
        return false;
    }

    uint32_t length = static_cast<uint32_t>(message.size());

    auto writeExact = [this](const void* data, DWORD size) -> bool
    {
        HANDLE ev = CreateEventW(nullptr, TRUE, FALSE, nullptr);
        if (!ev) return false;

        OVERLAPPED ov = {};
        ov.hEvent = ev;

        DWORD written = 0;
        BOOL ok = WriteFile(m_pipe, data, size, &written, &ov);
        DWORD err = GetLastError();

        if (!ok && err != ERROR_IO_PENDING)
        {
            CloseHandle(ev);
            return false;
        }

        HANDLE waits[] = {ov.hEvent, m_shutdownEvent};
        DWORD result = WaitForMultipleObjects(2, waits, FALSE, INFINITE);

        if (result == WAIT_OBJECT_0 + 1)
        {
            CancelIoEx(m_pipe, &ov);
            WaitForSingleObject(ov.hEvent, INFINITE);
            CloseHandle(ev);
            return false;
        }

        if (!GetOverlappedResult(m_pipe, &ov, &written, FALSE) || written != size)
        {
            CloseHandle(ev);
            return false;
        }

        CloseHandle(ev);
        return true;
    };

    if (!writeExact(&length, sizeof(length))) return false;
    if (!writeExact(message.data(), length)) return false;
    return true;
}

bool PipeClient::ReadExact(void* buffer, DWORD size)
{
    char* p = static_cast<char*>(buffer);
    DWORD totalRead = 0;

    while (totalRead < size)
    {
        HANDLE ev = CreateEventW(nullptr, TRUE, FALSE, nullptr);
        if (!ev) return false;

        OVERLAPPED ov = {};
        ov.hEvent = ev;

        DWORD chunk = 0;
        BOOL ok = ReadFile(m_pipe, p + totalRead, size - totalRead, &chunk, &ov);
        DWORD err = GetLastError();

        if (!ok && err != ERROR_IO_PENDING)
        {
            CloseHandle(ev);
            return false;
        }

        HANDLE waits[] = {ov.hEvent, m_shutdownEvent};
        DWORD result = WaitForMultipleObjects(2, waits, FALSE, INFINITE);

        if (result == WAIT_OBJECT_0 + 1)
        {
            CancelIoEx(m_pipe, &ov);
            WaitForSingleObject(ov.hEvent, INFINITE);
            CloseHandle(ev);
            return false;
        }

        if (!GetOverlappedResult(m_pipe, &ov, &chunk, FALSE) || chunk == 0)
        {
            CloseHandle(ev);
            return false;
        }

        totalRead += chunk;
        CloseHandle(ev);
    }

    return true;
}

void PipeClient::ReaderThreadMain()
{
    while (!m_shutdown.load())
    {
        uint32_t length = 0;
        if (!ReadExact(&length, sizeof(length)))
        {
            if (!m_shutdown.load())
            {
                printf("[pipe] length read failed\n");
            }
            break;
        }

        if (length == 0 || length > haloap::kMaxMessageSize)
        {
            printf("[pipe] bad message length: %u\n", length);
            break;
        }

        std::vector<char> body(length);
        if (!ReadExact(body.data(), length))
        {
            if (!m_shutdown.load())
            {
                printf("[pipe] body read failed\n");
            }
            break;
        }

        std::string message(body.data(), length);
        HandleMessage(message);
    }

    m_connected.store(false);
}

void PipeClient::HandleMessage(const std::string& message)
{
    const std::string itemPrefix = "ITEM_RECIVED: ";
    const std::string completedPrefix = "COMPLETED:";
    const std::string finalMissionPrefix = "FINAL_MISSION:";
    const std::string skullsanityPrefix = "SKULLSANITY: ";

    if (message.rfind(itemPrefix, 0) == 0)
    {
        int itemID = std::atoi(message.c_str() + itemPrefix.size());
        printf("[pipe] Item received: %d\n", itemID);
        haloap::GetItemHandler().addItem(itemID);
        return;
    }

    if (message.rfind("EFFECT: ", 0) == 0)
    {
        haloap::EffectsOnMessage(this, message);
        return;
    }

    if (message.rfind("DEATHLINK: ", 0) == 0)
    {
        haloap::DeathLinkOnMessage(this, message);
        return;
    }

    if (message.rfind("DEATHLINK_SEED: ", 0) == 0)
    {
        haloap::DeathLinkOnSeed(message);
        return;
    }

    if (message.rfind(completedPrefix, 0) == 0)
    {
        bool completed[10] = {};  // 10 CE missions; was [9] while indices 0..9 are written and read (stack overwrite)
        std::string data = message.substr(completedPrefix.size());
        if (!data.empty())
        {
            size_t pos = 0;
            while (pos < data.size())
            {
                size_t comma = data.find(',', pos);
                if (comma == std::string::npos) comma = data.size();
                int idx = std::atoi(data.substr(pos, comma - pos).c_str());
                if (idx >= 0 && idx < 10) completed[idx] = true;
                pos = comma + 1;
            }
        }
        haloap::GetItemHandler().setMissionCompletions(completed);
        int count = 0;
        for (int i = 0; i < 10; i++) if (completed[i]) count++;
        printf("[pipe] Mission completions updated: %d/9\n", count);
        return;
    }

    if (message.rfind(finalMissionPrefix, 0) == 0)
    {
        int idx = std::atoi(message.c_str() + finalMissionPrefix.size());
        haloap::GetItemHandler().setFinalMission(idx);
        printf("[pipe] Final Mission set to index %d\n", idx);
        return;
    }

    // Halo 3 lock state (ADR-007 D7): until one of these arrives every Halo 3 pool mission counts as locked.
    if (message.rfind("H3_COMPLETED:", 0) == 0)
    {
        auto done = haloap::gen3::ParseNumberList(message.c_str() + 13);
        haloap::GetMissionAccess().SetCompleted(3, done);
        printf("[pipe] Halo 3 completions updated: %zu\n", done.size());
        return;
    }

    if (message.rfind("H3_FINAL:", 0) == 0)
    {
        int n = std::atoi(message.c_str() + 9);
        haloap::GetMissionAccess().SetFinal(3, n);
        printf("[pipe] Halo 3 final mission set to %d (0 = none); Halo 3 lock is now live\n", n);
        return;
    }

    if (message.rfind("H3_OFF:", 0) == 0)
    {
        haloap::GetMissionAccess().SetOff(3);
        printf("[pipe] Halo 3 is not in this seed: no Halo 3 lock, no Halo 3 checks\n");
        return;
    }

    // Halo: Reach lock state (ADR-007 Reach addendum): same contract as Halo 3, digit 6.
    if (message.rfind("REACH_COMPLETED:", 0) == 0)
    {
        auto done = haloap::gen3::ParseNumberList(message.c_str() + 16);
        haloap::GetMissionAccess().SetCompleted(6, done);
        printf("[pipe] Reach completions updated: %zu\n", done.size());
        return;
    }

    if (message.rfind("REACH_FINAL:", 0) == 0)
    {
        int n = std::atoi(message.c_str() + 12);
        haloap::GetMissionAccess().SetFinal(6, n);
        printf("[pipe] Reach final mission set to %d (0 = none); Reach lock is now live\n", n);
        return;
    }

    if (message.rfind("REACH_OFF:", 0) == 0)
    {
        haloap::GetMissionAccess().SetOff(6);
        haloap::GetReachSkulls().Clear();   // no Reach skull lock or run checks until a Reach seed reports again
        printf("[pipe] Reach is not in this seed: no Reach lock, no Reach checks\n");
        return;
    }

    // Halo: Reach skulls (8.REACH.SK4): the seed's tier / run-check mode, and the launcher's kill switch (haloap_config.txt reach_skull_force / reach_skull_runchecks)
    if (message.rfind(haloap::kReachSkullsPrefix, 0) == 0)
    {
        int tier = 0, run = 0;
        if (haloap::ParseReachSkulls(message.c_str(), &tier, &run))
        {
            haloap::GetReachSkulls().SetSeed(tier, run);
            printf("[pipe] Reach skulls: tier %d, run checks %d\n", tier, run);
        }
        else
        {
            printf("[pipe] bad REACH_SKULLS message ignored: %s\n", message.c_str());
        }
        return;
    }

    if (message.rfind(haloap::kReachSkullSwitchPrefix, 0) == 0)
    {
        int force = 1, runs = 1;
        if (haloap::ParseReachSkullSwitch(message.c_str(), &force, &runs))
        {
            haloap::GetReachSkulls().SetSwitch(force, runs);
            printf("[pipe] Reach skull switch: force %d (0 off, 1 on, 2 log only), run checks %d\n", force, runs);
        }
        else
        {
            printf("[pipe] bad REACH_SKULL_SWITCH message ignored: %s\n", message.c_str());
        }
        return;
    }

    // Halo 3: ODST lock state (ADR-007 ODST B addendum): same contract as Halo 3, digit 5.
    if (message.rfind("ODST_COMPLETED:", 0) == 0)
    {
        auto done = haloap::gen3::ParseNumberList(message.c_str() + 15);
        haloap::GetMissionAccess().SetCompleted(5, done);
        printf("[pipe] ODST completions updated: %zu\n", done.size());
        return;
    }

    if (message.rfind("ODST_FINAL:", 0) == 0)
    {
        int n = std::atoi(message.c_str() + 11);
        haloap::GetMissionAccess().SetFinal(5, n);
        printf("[pipe] ODST final mission set to %d (0 = none); ODST lock is now live\n", n);
        return;
    }

    if (message.rfind("ODST_OFF:", 0) == 0)
    {
        haloap::GetMissionAccess().SetOff(5);
        printf("[pipe] ODST is not in this seed: no ODST lock, no ODST checks\n");
        return;
    }

    if (message.rfind("H2_COMPLETED:", 0) == 0 || message.rfind("H2_FINAL:", 0) == 0)
    {
        // Halo 2 locking does not exist yet (observe-only build): accepted and ignored.
        printf("[pipe] H2 progress message ignored (no H2 locking yet)\n");
        return;
    }

    if (message.rfind(haloap::kObserveMessagePrefix, 0) == 0)
    {
        // Launcher setting `observe_logging` (docs/FRIENDS-SETUP.md): off = the Halo 2 / Halo 3 observers never install hooks.
        bool on = true;
        if (haloap::ParseObserveMessage(message.c_str(), &on))
        {
            haloap::obs::SetObserveLogging(on);
            printf("[pipe] Observe logging (Halo 2 / Halo 3 telemetry hooks): %s\n", on ? "on" : "off");
        }
        else
        {
            printf("[pipe] bad OBSERVE message ignored: %s\n", message.c_str());
        }
        return;
    }

    if (message.rfind(skullsanityPrefix, 0) == 0)
    {
        int tier = std::atoi(message.c_str() + skullsanityPrefix.size());
        printf("[pipe] Skullsanity tier: %d\n", tier);
        haloap::SetSkullsanityTier(tier);
        return;
    }

    printf("[pipe <- injector] %s\n", message.c_str());
}

void PipeClient::SendAsync(const std::string& message)
{
    if (m_shutdown.load()) return;
    {
        std::lock_guard<std::mutex> lock(m_sendQueueMutex);
        m_sendQueue.push_back(message);
    }
    m_sendQueueCv.notify_one();
}

void PipeClient::SenderThreadMain()
{
    while (!m_shutdown.load())
    {
        std::string msg;
        {
            std::unique_lock<std::mutex> lock(m_sendQueueMutex);
            m_sendQueueCv.wait(lock, [this]()
            {
                return !m_sendQueue.empty() || m_shutdown.load();
            });
            if (m_shutdown.load()) break;
            msg = std::move(m_sendQueue.front());
            m_sendQueue.pop_front();
        }

        // Send using the same overlapped I/O as before.
        // Reuse the existing Send() logic.
        Send(msg);
    }
}
