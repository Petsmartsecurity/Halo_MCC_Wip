#include "console_log.h"
#include "console_log_logic.h"
#include <cstdarg>
#include <cstdio>
#include <mutex>
#include <string>
#include <vector>

namespace
{
    std::mutex g_mutex;
    FILE* g_file = nullptr;
    bool g_atLineStart = true;
    unsigned long long g_written = 0;
    bool g_capped = false;
    constexpr unsigned long long kMaxBytes = 64ull * 1024 * 1024;

    std::string Narrow(const wchar_t* w)
    {
        std::string s;
        for (; *w; ++w) s.push_back(*w < 128 ? static_cast<char>(*w) : '?');
        return s;
    }

    std::wstring DirOf(const std::wstring& path)
    {
        size_t i = path.find_last_of(L"\\/");
        return i == std::wstring::npos ? std::wstring() : path.substr(0, i);
    }

    bool EnsureDir(const std::wstring& dir)
    {
        if (CreateDirectoryW(dir.c_str(), nullptr)) return true;
        return GetLastError() == ERROR_ALREADY_EXISTS;
    }

    // Caller holds g_mutex. Writes `s` to the file, stamping each line start.
    void WriteFile_(const std::string& s)
    {
        if (!g_file || g_capped) return;
        SYSTEMTIME t;
        GetLocalTime(&t);
        std::string out;
        for (char c : s)
        {
            if (g_atLineStart)
            {
                out += haloap::LogStamp(t.wHour, t.wMinute, t.wSecond, t.wMilliseconds);
                g_atLineStart = false;
            }
            out.push_back(c);
            if (c == '\n') g_atLineStart = true;
        }
        g_written += out.size();
        if (g_written > kMaxBytes)
        {
            g_capped = true;
            out += haloap::LogStamp(t.wHour, t.wMinute, t.wSecond, t.wMilliseconds);
            out += "[log] size cap (64 MB) reached; further lines go to the console only\n";
        }
        fwrite(out.data(), 1, out.size(), g_file);
        fflush(g_file);
    }
}

int HaloAP_Printf(const char* fmt, ...)
{
    std::vector<char> buf(512);
    va_list ap;
    va_start(ap, fmt);
    va_list ap2;
    va_copy(ap2, ap);
    int n = vsnprintf(buf.data(), buf.size(), fmt, ap);
    if (n >= static_cast<int>(buf.size()))
    {
        buf.resize(static_cast<size_t>(n) + 1);
        vsnprintf(buf.data(), buf.size(), fmt, ap2);
    }
    va_end(ap2);
    va_end(ap);
    if (n < 0) return n;

    std::lock_guard<std::mutex> lock(g_mutex);
    fwrite(buf.data(), 1, static_cast<size_t>(n), stdout);
    WriteFile_(std::string(buf.data(), static_cast<size_t>(n)));
    return n;
}

void HaloAP_LogOpen(HMODULE self)
{
    try
    {
        std::lock_guard<std::mutex> lock(g_mutex);
        if (g_file) return;

        wchar_t modPath[MAX_PATH * 2] = {};
        wchar_t exePath[MAX_PATH * 2] = {};
        GetModuleFileNameW(self, modPath, MAX_PATH * 2);
        GetModuleFileNameW(nullptr, exePath, MAX_PATH * 2);
        std::wstring dir = DirOf(modPath);

        // HaloAP.dll is copied by the launcher into <MCC>\Binaries\Win64 and loaded from there by the bink2w64 proxy, so in a
        // real run this falls back to %LOCALAPPDATA%\HaloAP\. We never write into the MCC install.
        if (dir.empty() || haloap::LogDirInsideMccInstall(Narrow(dir.c_str()), Narrow(DirOf(exePath).c_str())))
        {
            wchar_t la[MAX_PATH * 2] = {};
            DWORD len = GetEnvironmentVariableW(L"LOCALAPPDATA", la, MAX_PATH * 2);
            if (len == 0 || len >= MAX_PATH * 2) return;
            dir = std::wstring(la) + L"\\HaloAP";
            if (!EnsureDir(dir)) return;
        }

        SYSTEMTIME t;
        GetLocalTime(&t);
        wchar_t name[64];
        swprintf(name, 64, L"haloap_dll_%04d%02d%02d-%02d%02d%02d.log", t.wYear, t.wMonth, t.wDay, t.wHour, t.wMinute, t.wSecond);
        std::wstring full = dir + L"\\" + name;
        FILE* f = nullptr;
        if (_wfopen_s(&f, full.c_str(), L"ab") != 0 || !f) return;
        g_file = f;
        g_atLineStart = true;
        g_written = 0;
        g_capped = false;
        WriteFile_("[log] " + Narrow(full.c_str()) + "\n");
    }
    catch (...)
    {
        // console-only
    }
}

void HaloAP_LogClose()
{
    std::lock_guard<std::mutex> lock(g_mutex);
    if (g_file)
    {
        fclose(g_file);
        g_file = nullptr;
    }
}
