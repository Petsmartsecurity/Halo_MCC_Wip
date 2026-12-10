#include "game_progress.h"
#include "data/h2_map.h"
#include "shared/h3_map.h"
#include "shared/odst_map.h"
#include "shared/reach_map.h"
#include "shared/reach_skull_map.h"
#include "shared/reach_skull_wire.h"

#include <algorithm>

namespace haloap {

    namespace {
        struct CeRow { const char* code; const char* name; int64_t id; };  // name = apworld final_mission value
        constexpr CeRow kCe[10] = {
            {"a10", "The Pillar of Autumn", 101000}, {"a30", "Halo (CE)", 102000},
            {"a50", "The Truth and Reconciliation", 103000}, {"b30", "The Silent Cartographer", 104000},
            {"b40", "Assault on the Control Room", 105000}, {"c10", "343 Guilty Spark", 106000},
            {"c20", "The Library", 107000}, {"c40", "Two Betrayals", 108000},
            {"d20", "Keyes", 109000}, {"d40", "The Maw", 110000},
        };

        // Reads slot_data[key] as bool/int; missing or other types = fallback. Never operator[].
        bool Flag(const nlohmann::json& d, const char* key, bool fallback) {
            if (!d.is_object()) return fallback;
            auto it = d.find(key);
            if (it == d.end()) return fallback;
            if (it->is_boolean()) return it->get<bool>();
            if (it->is_number_integer()) return it->get<int64_t>() != 0;
            return fallback;
        }
        std::optional<std::string> Str(const nlohmann::json& d, const char* key) {
            if (!d.is_object()) return std::nullopt;
            auto it = d.find(key);
            if (it == d.end() || !it->is_string()) return std::nullopt;
            return it->get<std::string>();
        }
        // slot_data int: missing or not an integer = fallback.
        int64_t Int(const nlohmann::json& d, const char* key, int64_t fallback) {
            if (!d.is_object()) return fallback;
            auto it = d.find(key);
            if (it == d.end() || !it->is_number_integer()) return fallback;
            return it->get<int64_t>();
        }
        std::string Join(const std::set<int>& v) {
            std::string s;
            for (int i : v) { if (!s.empty()) s += ","; s += std::to_string(i); }
            return s;
        }
    }

    std::optional<MissionRef> GameProgress::ByCode(const std::string& code) {
        for (int i = 0; i < 10; ++i)
            if (code == kCe[i].code) return MissionRef{ Game::CE, i, kCe[i].id, kCe[i].name };
        for (const auto& m : kH2Missions)
            if (code == m.code) return MissionRef{ Game::H2, m.n, m.id, m.name };
        for (const auto& m : kH3Missions)
            if (!m.cutscene && code == m.code) return MissionRef{ Game::H3, m.n, m.id, m.name };
        for (const auto& m : kOdstMissions)
            if (m.n >= 2 && m.n <= 10 && code == m.code) return MissionRef{ Game::Odst, m.n, m.id, m.name };   // the hub (n = 2) has id 0: no location, only a possible final
        for (const auto& m : kReachMissions)
            if (!m.cutscene && code == m.code) return MissionRef{ Game::Reach, m.n, m.id, m.name };
        return std::nullopt;
    }

    std::optional<MissionRef> GameProgress::ByLocation(int64_t id) {
        for (int i = 0; i < 10; ++i)
            if (id == kCe[i].id) return MissionRef{ Game::CE, i, id, kCe[i].name };
        for (const auto& m : kH2Missions)
            if (id == m.id) return MissionRef{ Game::H2, m.n, id, m.name };
        for (const auto& m : kH3Missions)
            if (!m.cutscene && id == m.id) return MissionRef{ Game::H3, m.n, id, m.name };
        for (const auto& m : kOdstMissions)
            if (!m.cutscene && id == m.id) return MissionRef{ Game::Odst, m.n, id, m.name };
        for (const auto& m : kReachMissions)
            if (!m.cutscene && id == m.id) return MissionRef{ Game::Reach, m.n, id, m.name };
        return std::nullopt;
    }

    bool GameProgress::IsH2Code(const std::string& code) {
        auto m = ByCode(code);
        return (m && m->game == Game::H2) || code == "00a_introduction";  // the cutscene has no row but is still H2
    }

    bool GameProgress::IsH3Code(const std::string& code) {
        for (const auto& m : kH3Missions)
            if (code == m.code) return true;
        return false;
    }

    bool GameProgress::IsOdstCode(const std::string& code) {
        for (const auto& m : kOdstMissions)
            if (code == m.code) return true;
        return false;
    }

    std::optional<int64_t> GameProgress::OdstBeacon(int k) {
        for (const auto& b : kOdstBeacons)
            if (b.k == k) return b.id;
        return std::nullopt;
    }

    bool GameProgress::IsReachCode(const std::string& code) {
        for (const auto& m : kReachMissions)
            if (code == m.code) return true;
        return false;
    }

    std::optional<ChapterRef> GameProgress::ReachChapter(const std::string& code, uint32_t sid) {
        for (const auto& c : kReachChapters)
            if (c.sid == sid && code == c.code) return ChapterRef{ c.id, c.name };
        return std::nullopt;
    }

    std::optional<ChapterRef> GameProgress::H3Chapter(const std::string& code, int titleIndex) {
        for (const auto& c : kH3Chapters)
            if (c.titleIndex == titleIndex && code == c.code) return ChapterRef{ c.id, c.name };
        return std::nullopt;
    }

    std::optional<ChapterRef> GameProgress::H2Chapter(const std::string& code, int titleIndex) {
        for (const auto& c : kH2Chapters)
            if (c.titleIndex == titleIndex && code == c.code) return ChapterRef{ c.id, c.name };
        return std::nullopt;
    }

    std::optional<Game> GameProgress::GameOfLocation(int64_t id) {
        constexpr int64_t kKillBase = 1'000'000'000, kKillGame = 10'000'000;
        int64_t g = 0;
        if (id >= 100'000 && id < 700'000) g = id / 100'000;
        else if (id >= kKillBase + kKillGame && id < kKillBase + 7 * kKillGame) g = (id - kKillBase) / kKillGame;
        if (g == 1) return Game::CE;
        if (g == 2) return Game::H2;
        if (g == 3) return Game::H3;
        if (g == 5) return Game::Odst;
        if (g == 6) return Game::Reach;
        return std::nullopt;
    }

    int GameProgress::KillGameOfCode(const std::string& code) {
        if (code.empty()) return 0;
        if (IsH2Code(code)) return 2;
        if (IsH3Code(code)) return 3;
        if (IsReachCode(code)) return 6;   // all 12 campaign codes are known; only the nine pool missions have kill rows, Lone Wolf has none (8.REACH.K)
        auto m = ByCode(code);
        return m && m->game == Game::CE ? 1 : 0;
    }

    std::optional<Game> GameProgress::GoalGame() const {
        if (!m_configured || m_mode != GoalMode::OneFinal) return std::nullopt;
        if (EnabledCount() == 1) {                             // one game: it is the goal game, whatever goal_game says
            for (Game g : kGames) if (Enabled(g)) return g;
        }
        for (Game g : kGames)
            if (Enabled(g) && m_goalGame == GameTag(g)) return g;
        return std::nullopt;                                   // several on and no valid goal_game (or none on): no goal
    }

    int GameProgress::FinalIndex(Game g) const {
        if (!Enabled(g)) return -1;
        if (m_mode == GoalMode::Unknown) return -1;
        if (m_mode == GoalMode::OneFinal && GoalGame() != g) return -1;  // an ordinary mission in this seed
        if (g == Game::CE) {
            for (int i = 0; i < 10; ++i) if (m_ceFinal == kCe[i].name) return i;
        } else if (g == Game::H2) {
            for (const auto& m : kH2Missions) if (m_h2Final == m.name) return m.n;
        } else if (g == Game::H3) {
            for (const auto& m : kH3Missions) if (!m.cutscene && m_h3Final == m.name) return m.n;
        } else if (g == Game::Odst) {
            for (const auto& m : kOdstMissions) if (m.n >= 2 && m.n <= 10 && m_odstFinal == m.name) return m.n;   // the hub can be the final (its exit is the goal)
        } else if (g == Game::Reach) {
            for (const auto& m : kReachMissions) if (!m.cutscene && m_reachFinal == m.name) return m.n;
        }
        return -1;
    }

    std::vector<Game> GameProgress::Configure(const nlohmann::json& d) {
        const bool oldSeed = !(d.is_object() && d.find("ce_enabled") != d.end());
        m_ce = Flag(d, "ce_enabled", true);
        m_h2 = Flag(d, "h2_enabled", false);
        m_h3 = Flag(d, "h3_enabled", false);
        m_odst = Flag(d, "odst_enabled", false);
        m_odstBeacons = Flag(d, "odst_beacon_checks", false);
        m_reach = Flag(d, "reach_enabled", false);
        m_ceFinal = Str(d, "final_mission").value_or(oldSeed ? "The Maw" : "");
        m_h2Final = Str(d, "h2_final_mission").value_or("");
        m_h3Final = Str(d, "h3_final_mission").value_or("");
        m_odstFinal = Str(d, "odst_final_mission").value_or("");
        m_reachFinal = Str(d, "reach_final_mission").value_or("");
        m_reachSkullKnown = d.is_object() && d.find("reach_skullsanity") != d.end();
        m_reachSkullTier = static_cast<int>(std::clamp<int64_t>(Int(d, "reach_skullsanity", 0), 0, 3));
        m_reachRunMode = static_cast<int>(std::clamp<int64_t>(Int(d, "reach_skull_run_checks", 0), 0, 3));
        // A missing goal_mode (a seed from before 6.G) is per_game. m_mode is set before FinalIndex is used below.
        const int64_t mode = Int(d, "goal_mode", 0);
        m_mode = mode == 0 ? GoalMode::PerGame : mode == 1 ? GoalMode::OneFinal : GoalMode::Unknown;
        m_goalGame = Str(d, "goal_game").value_or("");
        m_configured = true;
        std::vector<Game> done;
        for (Game g : kGames) {
            int f = FinalIndex(g);
            if (f < 0) continue;
            int64_t id = kCe[0].id;
            if (g == Game::CE) id = kCe[f].id;
            else if (g == Game::H2) { for (const auto& m : kH2Missions) if (m.n == f) id = m.id; }
            else if (g == Game::H3) { for (const auto& m : kH3Missions) if (m.n == f) id = m.id; }
            else if (g == Game::Odst) { for (const auto& m : kOdstMissions) if (m.n == f) id = m.id; }   // early completions are never kept for ODST (below), so m_early never holds an ODST id; the hub (id 0) is no final-with-location
            else { for (const auto& m : kReachMissions) if (m.n == f) id = m.id; }
            if (m_early.count(id)) done.push_back(g);
        }
        m_early.clear();
        return done;
    }

    std::optional<Game> GameProgress::OnMissionComplete(const MissionRef& m) {
        if (!m_configured) { if (m.game != Game::H3 && m.game != Game::Odst && m.game != Game::Reach) m_early.insert(m.id); return std::nullopt; }  // H3 / ODST / Reach are dropped before the config is known
        if (FinalIndex(m.game) == m.index) return m.game;
        return std::nullopt;
    }

    bool GameProgress::GoalReached(const std::set<std::string>& flags) const {
        if (!m_configured || EnabledCount() == 0 || m_mode == GoalMode::Unknown) return false;
        if (m_mode == GoalMode::OneFinal) {
            auto g = GoalGame();
            return g && FinalIndex(*g) >= 0 && flags.count(GameTag(*g)) != 0;
        }
        for (Game g : kGames) {
            if (!Enabled(g)) continue;
            if (FinalIndex(g) < 0 || !flags.count(GameTag(g))) return false;
        }
        return true;
    }

    GoalDecision GameProgress::Decide(const std::set<std::string>& flags, const std::set<int64_t>& missing, bool releaseAllowed) const {
        GoalDecision d;
        d.sendGoal = GoalReached(flags);
        if (d.sendGoal || !releaseAllowed || !m_configured || m_mode != GoalMode::PerGame || EnabledCount() < 2) return d;
        for (Game g : kGames) {
            if (FinalIndex(g) < 0 || !flags.count(GameTag(g))) continue;  // this game's final is not beaten (yet)
            for (int64_t id : missing)
                if (GameOfLocation(id) == g) d.release.push_back(id);
        }
        return d;
    }

    std::vector<std::string> GameProgress::H3DllMessages(const std::set<int64_t>& checked) const {
        if (!m_configured) return {};
        if (!m_h3) return { "H3_OFF:" };
        std::set<int> done;
        for (const auto& m : kH3Missions) if (!m.cutscene && checked.count(m.id)) done.insert(m.n);
        return { "H3_COMPLETED:" + Join(done), "H3_FINAL:" + std::to_string(std::max(0, FinalIndex(Game::H3))) };
    }

    std::vector<std::string> GameProgress::OdstDllMessages(const std::set<int64_t>& checked) const {
        if (!m_configured) return {};
        if (!m_odst) return { "ODST_OFF:" };
        std::set<int> done;
        for (const auto& m : kOdstMissions) if (!m.cutscene && checked.count(m.id)) done.insert(m.n);
        return { "ODST_COMPLETED:" + Join(done), "ODST_FINAL:" + std::to_string(std::max(0, FinalIndex(Game::Odst))) };
    }

    std::vector<std::string> GameProgress::ReachDllMessages(const std::set<int64_t>& checked) const {
        if (!m_configured) return {};
        if (!m_reach) return { "REACH_OFF:" };
        std::set<int> done;
        for (const auto& m : kReachMissions) if (!m.cutscene && checked.count(m.id)) done.insert(m.n);
        std::vector<std::string> out;
        if (m_reachSkullKnown) out.push_back(ReachSkullsMessage(m_reachSkullTier, m_reachRunMode));   // before the lock goes live
        out.push_back("REACH_COMPLETED:" + Join(done));
        out.push_back("REACH_FINAL:" + std::to_string(std::max(0, FinalIndex(Game::Reach))));
        return out;
    }

    std::vector<int64_t> GameProgress::ReachSkullRunIds(const std::string& missionCode, const std::vector<int>& indices) const {
        std::vector<int64_t> out;
        if (!m_reach || m_reachRunMode < 1) return out;
        const auto mission = ByCode(missionCode);
        if (!mission || mission->game != Game::Reach) return out;
        for (int i : indices) {
            const ReachSkullRow* row = nullptr;
            for (const auto& r : kReachSkulls) if (r.index == i) row = &r;
            if (!row) continue;
            int64_t id = 0;
            if (m_reachRunMode == 1) id = row->runId;
            else if (m_reachRunMode == 3 || row->scoring) id = mission->id + 100 + row->index;
            if (id && std::find(out.begin(), out.end(), id) == out.end()) out.push_back(id);
        }
        return out;
    }

    std::vector<std::string> GameProgress::DllMessages(const std::set<int64_t>& checked) const {
        std::set<int> ce, h2;
        for (int i = 0; i < 10; ++i) if (checked.count(kCe[i].id)) ce.insert(i);
        for (const auto& m : kH2Missions) if (checked.count(m.id)) h2.insert(m.n);
        std::vector<std::string> out = { "COMPLETED:" + Join(ce), "FINAL_MISSION:" + std::to_string(FinalIndex(Game::CE)) };
        if (m_h2) {
            out.push_back("H2_COMPLETED:" + Join(h2));
            out.push_back("H2_FINAL:" + std::to_string(std::max(0, FinalIndex(Game::H2))));
        }
        return out;
    }

}  // namespace haloap
