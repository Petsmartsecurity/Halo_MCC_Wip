#include "pipe_protocol.h"

#include <charconv>
#include <system_error>
#include <utility>
#include <vector>

namespace haloap {

    namespace {
        bool IsWs(char c) { return c == ' ' || c == '\t' || c == '\r' || c == '\n'; }

        std::string_view Trim(std::string_view s) {
            while (!s.empty() && IsWs(s.front())) s.remove_prefix(1);
            while (!s.empty() && IsWs(s.back())) s.remove_suffix(1);
            return s;
        }

        // Returns the text after `prefix`, or nullopt if message does not start with it.
        std::optional<std::string_view> AfterPrefix(std::string_view message, std::string_view prefix) {
            if (message.substr(0, prefix.size()) != prefix) return std::nullopt;
            return message.substr(prefix.size());
        }
    }

    std::optional<int64_t> ParsePositiveInt64(std::string_view text) {
        text = Trim(text);
        if (text.empty()) return std::nullopt;
        int64_t value = 0;
        const char* first = text.data();
        const char* last = text.data() + text.size();
        auto res = std::from_chars(first, last, value, 10);
        if (res.ec != std::errc() || res.ptr != last) return std::nullopt;
        if (value <= 0) return std::nullopt;
        return value;
    }

    std::optional<int64_t> ParseLocationChecked(std::string_view message) {
        auto rest = AfterPrefix(message, "LOCATION_CHECKED: ");
        if (!rest) return std::nullopt;
        return ParsePositiveInt64(*rest);
    }

    std::optional<std::string> ParseMissionComplete(std::string_view message) {
        auto rest = AfterPrefix(message, "MISSION_COMPLETE: ");
        if (!rest) return std::nullopt;
        std::string_view code = Trim(*rest);
        if (code.empty() || code.size() > 32) return std::nullopt;
        for (char c : code) {
            if (c <= ' ' || c >= 0x7f) return std::nullopt;
        }
        return std::string(code);
    }

    std::optional<std::string> ParseMissionLoad(std::string_view message) {
        auto rest = AfterPrefix(message, "MISSION_LOAD: ");
        if (!rest) return std::nullopt;
        // Halo 3: ...levels\solo\<code>\<code> ; ODST: ...levels\atlas\<code>\<code> ; Halo 2: ...scenarios\solo\<code>\<code> ;
        // CE: ...levels\<code>\... . The specific markers come first: the CE marker is a prefix of both Halo 3-engine ones.
        static constexpr std::string_view kMarkers[] = { "levels\\solo\\", "levels\\atlas\\", "scenarios\\solo\\", "levels\\" };
        std::string_view marker;
        size_t pos = std::string_view::npos;
        for (std::string_view m : kMarkers) {
            pos = rest->find(m);
            if (pos != std::string_view::npos) { marker = m; break; }
        }
        if (pos == std::string_view::npos) return std::nullopt;
        size_t start = pos + marker.size();
        size_t end = rest->find('\\', start);
        if (end == std::string_view::npos || end == start) return std::nullopt;
        return std::string(rest->substr(start, end - start));
    }

    namespace {
        // Decimal (optionally '-'), or 0x-prefixed hex. Whole token must be consumed.
        bool ParseNum(std::string_view t, int64_t& out) {
            if (t.empty()) return false;
            bool neg = false;
            if (t.front() == '-') { neg = true; t.remove_prefix(1); }
            int base = 10;
            if (t.size() > 2 && t[0] == '0' && (t[1] == 'x' || t[1] == 'X')) {
                if (neg) return false;
                base = 16;
                t.remove_prefix(2);
            }
            if (t.empty()) return false;
            uint64_t v = 0;
            auto res = std::from_chars(t.data(), t.data() + t.size(), v, base);
            if (res.ec != std::errc() || res.ptr != t.data() + t.size()) return false;
            if (v > static_cast<uint64_t>(INT64_MAX)) return false;
            out = neg ? -static_cast<int64_t>(v) : static_cast<int64_t>(v);
            return true;
        }
    }

    std::optional<AiEvent> ParseAiEvent(std::string_view message) {
        AiEvent e{};
        std::string_view rest;
        if (auto r = AfterPrefix(message, "KILL: ")) { e.kill = true; rest = *r; }
        else if (auto r2 = AfterPrefix(message, "ERASE: ")) { e.kill = false; rest = *r2; }
        else return std::nullopt;
        rest = Trim(rest);

        constexpr int N = 14;   // the 13 required keys + the optional "game" (index 13)
        static const std::string_view keys[N] = { "ah", "unit", "enc", "sq", "pl", "var", "fl", "ekf",
            "living", "total", "el", "et", "tid", "game" };
        int64_t vals[N] = {};
        bool seen[N] = {};
        while (!rest.empty()) {
            size_t sp = rest.find(' ');
            std::string_view tok = rest.substr(0, sp);
            rest = (sp == std::string_view::npos) ? std::string_view() : rest.substr(sp + 1);
            if (tok.empty()) return std::nullopt;  // double space
            size_t eq = tok.find('=');
            if (eq == std::string_view::npos) return std::nullopt;
            std::string_view key = tok.substr(0, eq);
            int idx = -1;
            for (int i = 0; i < N; ++i) if (keys[i] == key) idx = i;
            if (idx < 0 || seen[idx]) return std::nullopt;
            if (!ParseNum(tok.substr(eq + 1), vals[idx])) return std::nullopt;
            seen[idx] = true;
        }
        for (int i = 0; i < 13; ++i) if (!seen[i]) return std::nullopt;   // "game" is optional

        auto idRange = [](int64_t v) { return v >= -1 && v <= 65535; };
        auto cntRange = [](int64_t v) { return v >= -1 && v <= 32767; };
        auto u32 = [](int64_t v) { return v >= 0 && v <= 0xFFFFFFFFll; };
        if (!u32(vals[0]) || !u32(vals[1])) return std::nullopt;
        if (!idRange(vals[2]) || !idRange(vals[3]) || !idRange(vals[4])) return std::nullopt;
        if (!u32(vals[5])) return std::nullopt;
        if (vals[6] < 0 || vals[6] > 0xFF || vals[7] < 0 || vals[7] > 0xFF) return std::nullopt;
        if (!cntRange(vals[8]) || !cntRange(vals[9]) || !cntRange(vals[10]) || !cntRange(vals[11])) return std::nullopt;
        if (!u32(vals[12])) return std::nullopt;
        e.ah = static_cast<uint32_t>(vals[0]);
        e.unit = static_cast<uint32_t>(vals[1]);
        e.enc = static_cast<int>(vals[2]);
        e.sq = static_cast<int>(vals[3]);
        e.pl = static_cast<int>(vals[4]);
        e.var = static_cast<uint32_t>(vals[5]);
        e.flags = static_cast<uint32_t>(vals[6]);
        e.ekf = static_cast<uint32_t>(vals[7]);
        e.living = static_cast<int>(vals[8]);
        e.total = static_cast<int>(vals[9]);
        e.el = static_cast<int>(vals[10]);
        e.et = static_cast<int>(vals[11]);
        e.tid = static_cast<uint32_t>(vals[12]);
        if (seen[13]) {
            if (vals[13] < 1 || vals[13] > 6 || vals[13] == 4) return std::nullopt;   // the digits of ADR-009 (4 = Halo 4: reserved)
            e.game = static_cast<int>(vals[13]);
        }
        return e;
    }

    std::optional<SwarmEvent> ParseSwarmEvent(std::string_view message) {
        auto rest = AfterPrefix(message, "SWARM: ");
        if (!rest) return std::nullopt;
        std::string_view r = Trim(*rest);
        constexpr int N = 8;
        static const std::string_view keys[N] = { "ah", "unit", "enc", "sq", "var", "ekf", "members", "tid" };
        int64_t vals[N] = {};
        bool seen[N] = {};
        while (!r.empty()) {
            size_t sp = r.find(' ');
            std::string_view tok = r.substr(0, sp);
            r = (sp == std::string_view::npos) ? std::string_view() : r.substr(sp + 1);
            if (tok.empty()) return std::nullopt;  // double space
            size_t eq = tok.find('=');
            if (eq == std::string_view::npos) return std::nullopt;
            std::string_view key = tok.substr(0, eq);
            int idx = -1;
            for (int i = 0; i < N; ++i) if (keys[i] == key) idx = i;
            if (idx < 0 || seen[idx]) return std::nullopt;
            if (!ParseNum(tok.substr(eq + 1), vals[idx])) return std::nullopt;
            seen[idx] = true;
        }
        for (bool s : seen) if (!s) return std::nullopt;
        auto u32 = [](int64_t v) { return v >= 0 && v <= 0xFFFFFFFFll; };
        if (!u32(vals[0]) || !u32(vals[1]) || !u32(vals[4]) || !u32(vals[7])) return std::nullopt;
        if (vals[2] < -1 || vals[2] > 65535 || vals[3] < -1 || vals[3] > 65535) return std::nullopt;
        if (vals[5] < 0 || vals[5] > 0xFF) return std::nullopt;
        if (vals[6] < -1 || vals[6] > 32767) return std::nullopt;
        SwarmEvent e{};
        e.ah = static_cast<uint32_t>(vals[0]);
        e.unit = static_cast<uint32_t>(vals[1]);
        e.enc = static_cast<int>(vals[2]);
        e.sq = static_cast<int>(vals[3]);
        e.var = static_cast<uint32_t>(vals[4]);
        e.ekf = static_cast<uint32_t>(vals[5]);
        e.members = static_cast<int>(vals[6]);
        e.tid = static_cast<uint32_t>(vals[7]);
        return e;
    }

    std::optional<int> ParseChapter(std::string_view message) {
        auto rest = AfterPrefix(message, "CHAPTER:");
        if (!rest) return std::nullopt;
        std::string_view t = Trim(*rest);
        if (t.empty()) return std::nullopt;
        int value = 0;
        auto res = std::from_chars(t.data(), t.data() + t.size(), value, 10);
        if (res.ec != std::errc() || res.ptr != t.data() + t.size()) return std::nullopt;
        if (value < 0 || value > 999) return std::nullopt;
        return value;
    }

    std::optional<int> ParseOdstBeacon(std::string_view message) {
        auto rest = AfterPrefix(message, "ODST_BEACON:");
        if (!rest) return std::nullopt;
        std::string_view t = Trim(*rest);
        if (t.size() != 1 || t[0] < '1' || t[0] > '6') return std::nullopt;
        return t[0] - '0';
    }

    std::optional<uint32_t> ParseReachChapter(std::string_view message) {
        auto rest = AfterPrefix(message, "REACH_CHAPTER:");
        if (!rest) return std::nullopt;
        std::string_view t = Trim(*rest);
        if (t.empty() || t.size() > 10) return std::nullopt;
        uint64_t v = 0;
        auto res = std::from_chars(t.data(), t.data() + t.size(), v, 10);
        if (res.ec != std::errc() || res.ptr != t.data() + t.size()) return std::nullopt;
        if (v < 1 || v > 0xFFFFFFFFull) return std::nullopt;
        return static_cast<uint32_t>(v);
    }

    std::optional<EffectDone> ParseEffectDone(std::string_view message) {
        bool applied = true;
        auto rest = AfterPrefix(message, "EFFECT_APPLIED: ");
        if (!rest) { rest = AfterPrefix(message, "EFFECT_SKIPPED: "); applied = false; }
        if (!rest) return std::nullopt;
        size_t sp = rest->find(' ');
        if (sp == std::string_view::npos) return std::nullopt;
        auto id = ParsePositiveInt64(rest->substr(0, sp));
        std::string_view tail = rest->substr(sp + 1);
        if (!id || tail.empty() || tail.front() == ' ' || tail.size() > 10) return std::nullopt;
        long long idx = 0;
        for (char c : tail) {
            if (c < '0' || c > '9') return std::nullopt;
            idx = idx * 10 + (c - '0');
        }
        if (idx > 0x7FFFFFFF || *id > 0x7FFFFFFF) return std::nullopt;
        return EffectDone{ *id, static_cast<int>(idx), applied };
    }

    namespace {
        // "key=value key=value ..." -> pairs; false on an empty token, a missing '=', or an empty key/value (a double space, a trailing space).
        bool SplitKv(std::string_view r, std::vector<std::pair<std::string_view, std::string_view>>& out) {
            while (!r.empty()) {
                size_t sp = r.find(' ');
                std::string_view tok = r.substr(0, sp);
                r = (sp == std::string_view::npos) ? std::string_view() : r.substr(sp + 1);
                if (sp != std::string_view::npos && r.empty()) return false;  // trailing space
                size_t eq = tok.find('=');
                if (eq == std::string_view::npos || eq == 0 || eq + 1 == tok.size()) return false;
                out.emplace_back(tok.substr(0, eq), tok.substr(eq + 1));
            }
            return true;
        }

        // [a-z0-9_]{1,24}
        bool IsToken(std::string_view t) {
            if (t.empty() || t.size() > 24) return false;
            for (char c : t) if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_')) return false;
            return true;
        }

        // Plain decimal digits only, 1..9 chars, value > 0.
        bool ParseSeq(std::string_view t, uint32_t& out) {
            if (t.empty() || t.size() > 9) return false;
            uint32_t v = 0;
            for (char c : t) {
                if (c < '0' || c > '9') return false;
                v = v * 10 + static_cast<uint32_t>(c - '0');
            }
            if (v == 0) return false;
            out = v;
            return true;
        }
    }

    bool IsDeathGame(std::string_view token) {
        return token == "ce" || token == "h2" || token == "h3" || token == "odst" || token == "reach";
    }

    std::optional<DeathReport> ParseDeathReport(std::string_view message) {
        auto rest = AfterPrefix(message, "DEATH: ");
        if (!rest) return std::nullopt;
        std::vector<std::pair<std::string_view, std::string_view>> kv;
        if (!SplitKv(*rest, kv) || kv.size() != 4) return std::nullopt;
        DeathReport r{};
        bool game = false, unit = false, ekf = false, tick = false;
        for (auto& [k, v] : kv) {
            int64_t n = 0;
            if (k == "game" && !game) {
                if (!IsDeathGame(v)) return std::nullopt;
                r.game = std::string(v);
                game = true;
            } else if (k == "unit" && !unit) {
                if (!ParseNum(v, n) || n < 0 || n > 0xFFFFFFFFll) return std::nullopt;
                r.unit = static_cast<uint32_t>(n);
                unit = true;
            } else if (k == "ekf" && !ekf) {
                if (!ParseNum(v, n) || n < 0 || n > 0xFF) return std::nullopt;
                r.ekf = static_cast<uint32_t>(n);
                ekf = true;
            } else if (k == "tick" && !tick) {
                if (!ParseNum(v, n) || n < 0 || n > 0xFFFFFFFFll) return std::nullopt;
                r.tick = static_cast<uint32_t>(n);
                tick = true;
            } else {
                return std::nullopt;  // unknown or repeated key
            }
        }
        return r;
    }

    std::optional<DeathlinkDone> ParseDeathlinkDone(std::string_view message) {
        auto rest = AfterPrefix(message, "DEATHLINK_DONE: ");
        if (!rest) return std::nullopt;
        size_t a = rest->find(' ');
        if (a == std::string_view::npos) return std::nullopt;
        DeathlinkDone d{};
        if (!ParseSeq(rest->substr(0, a), d.seq)) return std::nullopt;
        std::string_view tail = rest->substr(a + 1);
        size_t b = tail.find(' ');
        std::string_view result = tail.substr(0, b);
        std::string_view reason = (b == std::string_view::npos) ? std::string_view() : tail.substr(b + 1);
        if (result != "posted" && result != "applied" && result != "not_observed" && result != "dropped") return std::nullopt;
        if (result == "dropped") {
            if (!IsToken(reason)) return std::nullopt;
        } else if (b != std::string_view::npos) {
            return std::nullopt;
        }
        d.result = std::string(result);
        d.reason = std::string(reason);
        return d;
    }

    std::optional<DeathlinkCaps> ParseDeathlinkCaps(std::string_view message) {
        auto rest = AfterPrefix(message, "DEATHLINK_CAPS: ");
        if (!rest) return std::nullopt;
        std::vector<std::pair<std::string_view, std::string_view>> kv;
        if (!SplitKv(*rest, kv) || (kv.size() != 3 && kv.size() != 4)) return std::nullopt;
        DeathlinkCaps c{};
        bool send = false, recv = false, why = false, game = false;
        for (auto& [k, v] : kv) {
            if (k == "send" && !send && (v == "0" || v == "1")) { c.send = v == "1"; send = true; }
            else if (k == "recv" && !recv && (v == "0" || v == "1")) { c.recv = v == "1"; recv = true; }
            else if (k == "why" && !why && IsToken(v)) { c.why = std::string(v); why = true; }
            else if (k == "game" && !game && IsDeathGame(v)) { c.game = std::string(v); game = true; }
            else return std::nullopt;
        }
        if (!send || !recv || !why) return std::nullopt;   // a 4-key line must still carry all three of the old keys (no key twice, game not instead of one)
        return c;
    }

    std::string DeathlinkSeedMessage(bool on) { return on ? "DEATHLINK_SEED: 1" : "DEATHLINK_SEED: 0"; }

    std::optional<bool> ParseDeathlinkSeed(std::string_view message) {
        auto rest = AfterPrefix(message, "DEATHLINK_SEED: ");
        if (!rest) return std::nullopt;
        if (*rest == "1") return true;
        if (*rest == "0") return false;
        return std::nullopt;
    }

    std::string DeathlinkMessage(uint32_t seq) { return "DEATHLINK: " + std::to_string(seq); }

    std::optional<uint32_t> ParseDeathlinkMessage(std::string_view message) {
        auto rest = AfterPrefix(message, "DEATHLINK: ");
        if (!rest) return std::nullopt;
        uint32_t seq = 0;
        if (!ParseSeq(*rest, seq)) return std::nullopt;
        return seq;
    }

}  // namespace haloap
