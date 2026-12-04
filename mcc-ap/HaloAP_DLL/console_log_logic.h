#pragma once
// Pure part of the DLL console tee (console_log.cpp): where the log may live and how a line is stamped. No Windows calls.
#include <cstddef>
#include <cstdio>
#include <string>

namespace haloap {

    inline std::string LogNormalizePath(const std::string& p) {
        std::string s;
        for (char c : p) {
            if (c == '/') c = '\\';
            if (c >= 'A' && c <= 'Z') c = static_cast<char>(c - 'A' + 'a');
            if (c == '\\' && !s.empty() && s.back() == '\\') continue;
            s.push_back(c);
        }
        while (!s.empty() && s.back() == '\\') s.pop_back();
        return s;
    }

    // Parent of a normalized path ("" when none).
    inline std::string LogParentDir(const std::string& p) {
        size_t i = p.find_last_of('\\');
        return i == std::string::npos ? std::string() : p.substr(0, i);
    }

    inline bool LogPathUnder(const std::string& path, const std::string& root) {
        if (root.empty() || path.size() < root.size()) return false;
        if (path.compare(0, root.size(), root) != 0) return false;
        return path.size() == root.size() || path[root.size()] == '\\';
    }

    // True when the folder the DLL was loaded from is part of the MCC install (we never write there). The DLL runs inside
    // <root>\MCC\Binaries\Win64\MCC-Win64-Shipping.exe, so the install root is three folders above the host exe's folder;
    // the Steam / Store folder names are a second net in case that layout changes.
    inline bool LogDirInsideMccInstall(const std::string& dllDir, const std::string& hostExeDir) {
        std::string d = LogNormalizePath(dllDir);
        std::string h = LogNormalizePath(hostExeDir);
        if (d.empty()) return true;  // unknown: do not write beside it
        std::string root = LogParentDir(LogParentDir(LogParentDir(h)));
        if (!h.empty() && LogPathUnder(d, h)) return true;
        if (LogPathUnder(d, root) && root.find('\\') != std::string::npos) return true;
        if (d.find("\\halo the master chief collection") != std::string::npos) return true;
        if (d.find("\\windowsapps\\") != std::string::npos) return true;
        return false;
    }

    // "hh:mm:ss.mmm " prefix.
    inline std::string LogStamp(int h, int m, int s, int ms) {
        char b[24];
        std::snprintf(b, sizeof(b), "%02d:%02d:%02d.%03d ", h, m, s, ms);
        return b;
    }

}  // namespace haloap
