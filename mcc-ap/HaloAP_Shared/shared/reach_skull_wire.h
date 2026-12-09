#pragma once
// Halo: Reach skull wire format and launcher switches (PLAN 8.REACH.SK4), shared by the launcher and the DLL. Header-only and pure so
// mcc-ap/tests/test_reach_skull.cpp can run it on plain values.
//   launcher -> DLL  "REACH_SKULLS:<tier>,<runMode>"       slot_data reach_skullsanity (0..3) and reach_skull_run_checks (0..3); sent with the lock state
//   launcher -> DLL  "REACH_SKULL_SWITCH: <force>,<runs>"  haloap_config.txt reach_skull_force (0 off, 1 on, 2 log only: compute and log, write nothing)
//                                                          and reach_skull_runchecks (0 / 1): the no-regenerate kill switch for the unconfirmed bit table
//   DLL -> launcher  "REACH_SKULL_RUN:<map code>:<i,j,..>" the run-check indices (1..14) whose skull was on at the start and still on at a pool win
// Items need no message of their own: ITEM_RECIVED 96000 + MCC bit.
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

namespace haloap {

    constexpr const char* kReachSkullsPrefix = "REACH_SKULLS:";
    constexpr const char* kReachSkullSwitchPrefix = "REACH_SKULL_SWITCH: ";
    constexpr const char* kReachSkullRunPrefix = "REACH_SKULL_RUN:";
    constexpr const char* kReachSkullForceKey = "reach_skull_force";
    constexpr const char* kReachSkullRunKey = "reach_skull_runchecks";

    inline std::string ReachSkullsMessage(int tier, int runMode) { return std::string(kReachSkullsPrefix) + std::to_string(tier) + "," + std::to_string(runMode); }
    // "<tier>,<runMode>": tier 0..3, runMode 0..3, nothing else (a malformed line changes nothing).
    inline bool ParseReachSkulls(const char* msg, int* tier, int* runMode) {
        const size_t n = std::strlen(kReachSkullsPrefix);
        if (!msg || std::strncmp(msg, kReachSkullsPrefix, n) != 0) return false;
        const char* p = msg + n;
        if (*p < '0' || *p > '3' || p[1] != ',' || p[2] < '0' || p[2] > '3' || p[3] != 0) return false;
        *tier = *p - '0';
        *runMode = p[2] - '0';
        return true;
    }

    inline std::string ReachSkullSwitchMessage(int force, int runs) { return std::string(kReachSkullSwitchPrefix) + std::to_string(force) + "," + std::to_string(runs); }
    // "<force 0..2>,<runs 0..1>"
    inline bool ParseReachSkullSwitch(const char* msg, int* force, int* runs) {
        const size_t n = std::strlen(kReachSkullSwitchPrefix);
        if (!msg || std::strncmp(msg, kReachSkullSwitchPrefix, n) != 0) return false;
        const char* p = msg + n;
        if (*p < '0' || *p > '2' || p[1] != ',' || (p[2] != '0' && p[2] != '1') || p[3] != 0) return false;
        *force = *p - '0';
        *runs = p[2] - '0';
        return true;
    }

    // One `key=value` integer of haloap_config.txt (line 1 is the game directory and is never read). Last line wins. A missing key gives `def`; a present but junk value (`0 # off`, `off`, `7`, empty) gives `bad`, the SAFE value of a kill switch (QA m2),
    // and sets *junk when given so the caller can warn.
    inline int ParseConfigInt(const std::string& fileText, const char* key, int def, int lo, int hi, int bad, bool* junk = nullptr) {
        if (junk) *junk = false;
        int value = def;
        size_t pos = 0;
        bool first = true;
        while (pos <= fileText.size()) {
            size_t nl = fileText.find('\n', pos);
            if (nl == std::string::npos) nl = fileText.size();
            std::string line = fileText.substr(pos, nl - pos);
            pos = nl + 1;
            if (first) { first = false; continue; }
            size_t b = 0;
            while (b < line.size() && std::isspace(static_cast<unsigned char>(line[b]))) b++;
            line = line.substr(b);
            const size_t eq = line.find('=');
            if (eq == std::string::npos) continue;
            std::string k = line.substr(0, eq);
            while (!k.empty() && std::isspace(static_cast<unsigned char>(k.back()))) k.pop_back();
            if (k != key) continue;
            std::string v = line.substr(eq + 1);
            size_t vb = 0, ve = v.size();
            while (vb < ve && std::isspace(static_cast<unsigned char>(v[vb]))) vb++;
            while (ve > vb && std::isspace(static_cast<unsigned char>(v[ve - 1]))) ve--;
            v = v.substr(vb, ve - vb);
            if (v.size() == 1 && v[0] >= '0' && v[0] <= '9' && v[0] - '0' >= lo && v[0] - '0' <= hi) { value = v[0] - '0'; if (junk) *junk = false; }
            else { value = bad; if (junk) *junk = true; }
        }
        return value;
    }

    // DLL -> launcher, stack only (it runs inside a game detour). `idx[0..n)` = run-check indices 1..14 (the generated kReachSkulls table), ascending.
    // Returns false (buf untouched beyond cap) when it does not fit; the longest line is 16 + 16 + 14 * 3 characters.
    inline bool ReachSkullRunLine(char* buf, size_t cap, const char* code, const int* idx, int n) {
        if (!buf || !cap || !code || !idx || n < 1 || n > 14) return false;
        size_t len = 0;
        auto put = [&](const char* s) { for (; *s; s++) { if (len + 1 >= cap) return false; buf[len++] = *s; } return true; };
        if (!put(kReachSkullRunPrefix) || !put(code) || !put(":")) { buf[0] = 0; return false; }
        for (int i = 0; i < n; i++) {
            char t[8];
            std::snprintf(t, sizeof(t), i ? ",%d" : "%d", idx[i]);
            if (!put(t)) { buf[0] = 0; return false; }
        }
        buf[len] = 0;
        return true;
    }
    struct ReachSkullRun { std::string code; std::vector<int> indices; };
    // "REACH_SKULL_RUN:m10:2,9": a code of [a-z0-9_] (1..16 chars), then 1..14 distinct-or-not indices in 1..14; anything else is rejected whole.
    inline bool ParseReachSkullRun(const std::string& msg, ReachSkullRun* out) {
        const size_t n = std::strlen(kReachSkullRunPrefix);
        if (msg.compare(0, n, kReachSkullRunPrefix) != 0) return false;
        const size_t colon = msg.find(':', n);
        if (colon == std::string::npos || colon == n || colon - n > 16) return false;
        for (size_t i = n; i < colon; i++) {
            const char c = msg[i];
            if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_')) return false;
        }
        std::vector<int> idx;
        int cur = 0;
        bool have = false;
        for (size_t i = colon + 1; i <= msg.size(); i++) {
            const char c = i < msg.size() ? msg[i] : ',';
            if (c >= '0' && c <= '9') {
                if (cur > 99) return false;
                cur = cur * 10 + (c - '0');
                have = true;
            } else if (c == ',') {
                if (!have || cur < 1 || cur > 14) return false;
                idx.push_back(cur);
                cur = 0;
                have = false;
            } else {
                return false;
            }
            if (idx.size() > 14) return false;
        }
        if (idx.empty()) return false;
        out->code = msg.substr(n, colon - n);
        out->indices = std::move(idx);
        return true;
    }

}  // namespace haloap
