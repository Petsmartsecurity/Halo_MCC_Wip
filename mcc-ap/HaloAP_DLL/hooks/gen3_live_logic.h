#pragma once
// The DeathLink "is a mission of this game live" state machine of one gen3 observer (Halo 3, ODST, Reach; ADR-008 DL5c / DL5d, QA m7), pure so
// mcc-ap/tests/test_gen3_live.cpp can drive every transition. The detours (game threads, the MCC shell thread, the worker) call the events and
// hand the returned value to DeathLinkSetLive.
//
//  - A start of kind Load decides whether the run is a campaign run (the game's own gate: map / mode / survival) and clears "won".
//  - A start of kind Reset (revert, restart) keeps the decision, but never makes a won run live again (deaths after the end, and the revert that
//    follows it, are not sent until the next Load).
//  - Every load request (change_immediate), a won / level end, a host shell message 2 / 0xD (mission over, quit) and attach / detach end it.
//  - Attached after the mission started: live iff the same gate says campaign.
#include <atomic>

namespace haloap {
namespace dl {

    class Gen3Live {
    public:
        // Each returns the live state to publish.
        bool OnStart(bool isLoad, bool campaignGate) {
            if (isLoad) { m_campaign.store(campaignGate); m_won.store(false); }
            return Compute();
        }
        bool OnChange() { return false; }
        bool OnWon() { m_won.store(true); return false; }
        bool OnShell(int msg) { (void)msg; return false; }   // the caller only forwards msg 2 / 0xD (host: mission over / quit)
        bool OnAttachLate(bool campaignGate) { m_campaign.store(campaignGate); m_won.store(false); return Compute(); }
        bool Reset() { m_campaign.store(false); m_won.store(false); return false; }
        bool Campaign() const { return m_campaign.load(); }
        bool Won() const { return m_won.load(); }
        // Is `msg` one of the host messages that end a mission?
        static constexpr bool EndsMission(int msg) { return msg == 2 || msg == 0xD; }

    private:
        bool Compute() const { return m_campaign.load() && !m_won.load(); }
        std::atomic<bool> m_campaign{ false }, m_won{ false };
    };

}  // namespace dl
}  // namespace haloap
