#include "deathlink_amnesty.h"

#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <system_error>

namespace haloap {

    std::string AmnestyFileName(const std::string& seed, const std::string& slot) {
        uint64_t h = 1469598103934665603ULL;  // FNV-1a 64 over "seed\nslot", as PendingFileName
        auto mix = [&h](unsigned char c) { h ^= c; h *= 1099511628211ULL; };
        for (unsigned char c : seed) mix(c);
        mix('\n');
        for (unsigned char c : slot) mix(c);
        char buf[48];
        std::snprintf(buf, sizeof(buf), "haloap_amnesty_%016llx.txt", static_cast<unsigned long long>(h));
        return buf;
    }

    int ClampAmnesty(long long raw) {
        if (raw < kAmnestyMin) return kAmnestyMin;
        if (raw > kAmnestyMax) return kAmnestyMax;
        return static_cast<int>(raw);
    }

    AmnestyCounter::AmnestyCounter(std::string path) : m_path(std::move(path)) { Load(); }

    void AmnestyCounter::Bind(const std::string& path, int threshold) {
        m_threshold = ClampAmnesty(threshold);
        if (path == m_path) return;
        m_path = path;
        m_count = 0;
        Load();
    }

    void AmnestyCounter::Load() {
        m_count = 0;
        if (m_path.empty()) return;
        std::ifstream f(m_path);
        std::string key;
        long long v = 0;
        if (f && (f >> key >> v) && key == "COUNT" && v >= 0 && v <= 1000000) m_count = static_cast<int>(v);  // garbage = 0
    }

    AmnestyCounter::Result AmnestyCounter::OnCountedDeath() {
        Result r;
        r.of = m_threshold;
        if (m_threshold <= 1) { r.send = true; r.count = 1; return r; }
        ++m_count;
        if (m_count >= m_threshold) {   // >= : a saved count above a lowered threshold sends at once
            r.send = true;
            r.count = m_threshold;
            m_count = 0;
        } else {
            r.send = false;
            r.count = m_count;
        }
        Save();
        return r;
    }

    bool AmnestyCounter::Save() const {
        if (m_path.empty()) return true;
        const std::string tmp = m_path + ".tmp";
        bool ok = false;
        {
            std::ofstream f(tmp, std::ios::trunc);
            if (f.is_open()) {
                f << "COUNT " << m_count << "\n";
                f.flush();
                ok = static_cast<bool>(f);
            }
        }
        if (ok) {
            std::error_code ec;
            std::filesystem::rename(tmp, m_path, ec);
            if (ec) { std::filesystem::remove(tmp, ec); ok = false; }
        }
        return ok;
    }

}  // namespace haloap
