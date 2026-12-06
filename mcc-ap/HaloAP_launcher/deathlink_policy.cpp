#include "deathlink_policy.h"

namespace haloap {

    SendVerdict DeathlinkPolicy::OnDeathReport(bool optionOn, bool slotConnected, double now) {
        if (!optionOn) return SendVerdict::Off;
        if (!slotConnected) return SendVerdict::Offline;
        if (InCooldown(now)) return SendVerdict::Cooldown;
        m_lastAmnesty = m_amnesty.OnCountedDeath();
        if (!m_lastAmnesty.send) return SendVerdict::Amnesty;
        m_haveEvent = true;
        m_lastEvent = now;
        return SendVerdict::Send;
    }

    RecvVerdict DeathlinkPolicy::OnBounce(const BounceInfo& b, bool optionOn, double now) {
        if (!b.hasDeathLinkTag) return RecvVerdict::NotDeathLink;
        if (!optionOn) return RecvVerdict::Off;
        if (!b.timeIsNumber) return RecvVerdict::BadTime;
        // Own echo: the server sends a Bounce back to its sender. Either guard is enough (the shared co-op slot has one slot name
        // on two PCs, so the name is no guard; the run id tells the PCs apart, the time catches a client that drops the extra key).
        if (!m_runId.empty() && b.haloapId == m_runId) return RecvVerdict::OwnEcho;
        if (m_haveSent && b.time == m_sentTime) return RecvVerdict::OwnEcho;
        if (InCooldown(now)) return RecvVerdict::Cooldown;
        m_haveEvent = true;
        m_lastEvent = now;
        return RecvVerdict::Forward;
    }

    const char* SendVerdictReason(SendVerdict v) {
        switch (v) {
        case SendVerdict::Send: return "sent";
        case SendVerdict::Off: return "off";
        case SendVerdict::Offline: return "offline";
        case SendVerdict::Cooldown: return "cooldown";
        case SendVerdict::Amnesty: return "amnesty";
        }
        return "unknown";
    }

    const char* RecvVerdictReason(RecvVerdict v) {
        switch (v) {
        case RecvVerdict::Forward: return "forwarded";
        case RecvVerdict::NotDeathLink: return "not_deathlink";
        case RecvVerdict::Off: return "off";
        case RecvVerdict::BadTime: return "bad_time";
        case RecvVerdict::OwnEcho: return "own_echo";
        case RecvVerdict::Cooldown: return "cooldown";
        }
        return "unknown";
    }

    std::string MakeRunId(uint64_t bits) {
        static const char hex[] = "0123456789abcdef";
        std::string s(16, '0');
        for (int i = 15; i >= 0; --i) { s[i] = hex[bits & 0xF]; bits >>= 4; }
        return s;
    }

    std::string DeathCause(const std::string& slot, const std::string& mission, const std::string& game) {
        const char* name = game == "h2" ? "Halo 2" : game == "h3" ? "Halo 3" : "Halo CE";
        std::string s = slot + " died";
        if (!mission.empty()) s += " in " + mission;
        return s + " (" + name + ")";
    }

}  // namespace haloap
