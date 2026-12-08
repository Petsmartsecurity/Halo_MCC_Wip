#include "kill_tracker.h"

#include <cstring>
#include <utility>

namespace haloap {

    KillTracker::KillTracker(GameKillTables tables) : m_tables(std::move(tables)) {}

    void KillTracker::OnMissionLoad(int game, const std::string& code) {
        m_seen.clear();
        m_seenSwarm.clear();
        m_cur = nullptr;
        m_curGame = game;
        auto g = m_tables.find(game);
        if (g == m_tables.end()) return;
        auto it = g->second.find(code);
        if (it != g->second.end()) m_cur = &it->second;
    }

    std::vector<int64_t> KillTracker::OnEvent(const AiEvent& ev) {
        std::vector<int64_t> earned;
        if (!m_cur) return earned;
        if (ev.game != m_curGame) return earned;  // a stale or foreign-game line (ADR-010): never counted against another game's mission
        // ERASE (a script despawning a hostile actor) counts as a kill, by the user's choice (QUESTIONS #9, ADR-003).
        // A scripted unit_kill (death with unit kill flag 0x20) still does not count.
        if (ev.kill && ev.ekf != 0xFF && (ev.ekf & 0x20)) return earned;
        // Counted by actor variant, not squad: migrated actors sit in empty destination squads or have enc/sq = -1.
        const int variant = static_cast<int>(ev.var & 0xFFFF);
        bool hostile = m_cur->dllHostile;  // H3: the DLL only sends events whose actor it resolved as hostile
        for (int hv : m_cur->hostileVariants) {
            if (hv == variant) { hostile = true; break; }
        }
        if (!hostile) return earned;  // friendly, uncountable or unknown variant
        if (!m_seen.insert(ev.ah).second) return earned;  // same actor already counted this run

        auto emit = [&](int64_t id) {
            if (m_emitted.insert(id).second) earned.push_back(id);
        };
        int count = Count();
        int& peak = m_peak[{ m_curGame, m_cur->missionNo }];
        if (count > peak) peak = count;
        if (m_interval > 0 && count % m_interval == 0 && count <= kMaxMilestoneCount) {
            emit(MilestoneId(m_curGame, m_cur->missionNo, count));
        }
        for (const auto& v : m_cur->variants) {
            if (v.variant != variant) continue;
            for (const auto& s : m_cur->species) {
                if (std::strcmp(s.species, v.species) != 0) continue;
                m_speciesSeen.insert(s.id);  // remembered even while species checks are off/unknown
                if (m_species) emit(s.id);
            }
            break;
        }
        return earned;
    }

    std::vector<int64_t> KillTracker::OnSwarm(const SwarmEvent& ev) {
        std::vector<int64_t> earned;
        if (!m_cur || m_cur->swarmMax <= 0) return earned;
        if (ev.ekf != 0xFF && (ev.ekf & 0x20)) return earned;  // scripted unit_kill, like CE kills
        if (!m_seenSwarm.insert(ev.unit).second) return earned;  // same form already counted this run
        const int count = SwarmCount();
        int& peak = m_swarmPeak[{ m_curGame, m_cur->missionNo }];
        if (count > peak) peak = count;
        if (m_infection > 0 && count % m_infection == 0 && count <= kMaxMilestoneCount) {
            int64_t id = InfectionId(m_curGame, m_cur->missionNo, count);
            if (m_emitted.insert(id).second) earned.push_back(id);
        }
        return earned;
    }

    std::vector<int64_t> KillTracker::SetConfig(int interval, bool species, int infection) {
        m_interval = interval < 0 ? 0 : (interval > 100 ? 100 : interval);
        m_infection = infection < 0 ? 0 : (infection > 100 ? 100 : infection);
        m_species = species;
        m_emitted.clear();
        std::vector<int64_t> earned;
        // milestones first, then infection forms; per game, per mission code (the order the CE-only tracker used)
        auto replay = [&](int every, const std::map<MissionKey, int>& peaks, int64_t (*id)(int, int, int)) {
            if (every <= 0) return;
            for (const auto& [game, missions] : m_tables) {
                for (const auto& [code, table] : missions) {
                    auto it = peaks.find({ game, table.missionNo });
                    if (it == peaks.end()) continue;
                    for (int k = every; k <= it->second && k <= kMaxMilestoneCount; k += every) {
                        if (m_emitted.insert(id(game, table.missionNo, k)).second) earned.push_back(id(game, table.missionNo, k));
                    }
                }
            }
        };
        replay(m_interval, m_peak, MilestoneId);
        replay(m_infection, m_swarmPeak, InfectionId);
        if (m_species) {
            for (int64_t id : m_speciesSeen) {
                if (m_emitted.insert(id).second) earned.push_back(id);
            }
        }
        return earned;
    }

}  // namespace haloap
