#pragma once
// DeathLink decisions of the launcher (ADR-008), pure and dependency-free so they are unit-tested (tests/test_deathlink_policy.cpp):
// when a death report from the game may become a Bounce, when an incoming Bounce may reach the game, own-echo filtering, the
// 3 s rate limit and the cause text. No queue, no persistence: a death is never buffered or replayed.
#include <cstdint>
#include <string>

namespace haloap {

    constexpr double kDeathlinkGapSeconds = 3.0;  // no DeathLink event (sent or received) within this of the last one

    enum class SendVerdict { Send, Off, Offline, Cooldown };
    enum class RecvVerdict { Forward, NotDeathLink, Off, BadTime, OwnEcho, Cooldown };

    // The parts of an incoming Bounced packet the policy looks at (the bridge extracts them from the JSON).
    struct BounceInfo {
        bool hasDeathLinkTag{ false };
        bool timeIsNumber{ false };
        double time{ 0.0 };
        std::string source, cause, haloapId;
    };

    class DeathlinkPolicy {
    public:
        // `runId` = random per launcher run (MakeRunId); it rides in our Bounce's data so we recognise our own echo.
        explicit DeathlinkPolicy(std::string runId) : m_runId(std::move(runId)) {}

        const std::string& RunId() const { return m_runId; }

        // A death report from the game. `now` = monotonic seconds. Send also starts the cooldown.
        SendVerdict OnDeathReport(bool optionOn, bool slotConnected, double now);
        // Remember the `time` field of the Bounce we sent (the server echoes it back to us, other clients' `time` differs).
        void NoteSent(double serverTime) { m_sentTime = serverTime; m_haveSent = true; }
        // An incoming Bounced packet. Forward starts the cooldown.
        RecvVerdict OnBounce(const BounceInfo& b, bool optionOn, double now);
        // A reconnect forgets nothing that matters but the sent time of the old connection (the clock anchor changes).
        void OnDisconnect() { m_haveSent = false; }

    private:
        bool InCooldown(double now) const { return m_haveEvent && now - m_lastEvent < kDeathlinkGapSeconds; }
        std::string m_runId;
        bool m_haveEvent{ false };
        double m_lastEvent{ 0.0 };
        bool m_haveSent{ false };
        double m_sentTime{ 0.0 };
    };

    const char* SendVerdictReason(SendVerdict v);  // telemetry `reason` token
    const char* RecvVerdictReason(RecvVerdict v);

    // 16 lowercase hex digits.
    std::string MakeRunId(uint64_t randomBits);
    // "<slot> died in <mission> (Halo CE)"; "<slot> died (Halo CE)" without a mission. `game` = ce / h2 / h3.
    std::string DeathCause(const std::string& slot, const std::string& mission, const std::string& game);

}  // namespace haloap
