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

    const char* DeathGameName(const std::string& game) {
        if (game == "ce") return "Halo CE";
        if (game == "h2") return "Halo 2";
        if (game == "h3") return "Halo 3";
        if (game == "odst") return "Halo 3: ODST";
        if (game == "reach") return "Halo: Reach";
        return "Halo";   // an unknown token must not be shown as another game (the pipe parser admits only the five above)
    }

    std::vector<CapsNotice> CapsNotices(const std::string& game, const GameCaps& caps) {
        std::vector<CapsNotice> out;
        const std::string where = game.empty() ? "this game" : DeathGameName(game);
        const std::string why = " (" + caps.why + ")";
        if (!caps.send) out.push_back({ "send", "DeathLink send unavailable in " + where + why + ": your deaths will not be sent" });
        if (!caps.recv) out.push_back({ "recv", "DeathLink receive unavailable in " + where + why + ": you will not be killed" });
        return out;
    }

    std::string DeathCause(const std::string& slot, const std::string& mission, const std::string& game) {
        std::string s = slot + " died";
        if (!mission.empty()) s += " in " + mission;
        return s + " (" + DeathGameName(game) + ")";
    }

}  // namespace haloap
