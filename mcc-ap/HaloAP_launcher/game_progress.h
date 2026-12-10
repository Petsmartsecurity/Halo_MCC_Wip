#pragma once
// Per-game mission / goal logic (ADR-004 decisions 3 and 7, ADR-007 for Halo 3). Pure: no AP client, no I/O. Not thread-safe; the owner
// (APBridge, m_progressMutex) locks. Mission codes pick the game: CE codes (a10), H2 codes (03a_oldmombasa) and H3 codes (010_jungle)
// never collide.
#include <nlohmann/json.hpp>

#include <cstdint>
#include <optional>
#include <set>
#include <string>
#include <vector>

namespace haloap {

    // Reach has mission rows, goal and release logic since 8.REACH.B (ADR-007 Reach addendum), ODST since 8.ODST.B (ADR-007 ODST B addendum).
    enum class Game { CE, H2, H3, Odst, Reach };
    inline const char* GameTag(Game g) { return g == Game::CE ? "CE" : g == Game::H2 ? "H2" : g == Game::H3 ? "H3" : g == Game::Odst ? "ODST" : "REACH"; }  // also the pending-file GOAL:<tag>
    constexpr Game kGames[] = { Game::CE, Game::H2, Game::H3, Game::Odst, Game::Reach };  // fixed order: goal draws, releases

    // index: CE 0..9 (campaign order); H2 n = 2..15, H3 n = 2..10, ODST n = 3..10 (n = 2 is the hub: only a final, never a location) and Reach n = 2..10 (MCC order; H2 n = 1 The Heretic and H3 n = 1 Arrival / n = 11 Epilogue are
    // cutscenes, never a check).
    struct MissionRef { Game game; int index; int64_t id; const char* name; };
    struct ChapterRef { int64_t id; const char* name; };

    // slot_data "goal_mode" (PLAN 6.G, QUESTIONS #13). A seed without the key is PerGame. Any other value than 0 / 1 is Unknown
    // (a newer apworld): the goal is then unreachable and nothing is auto-sent, rather than guessed.
    enum class GoalMode { PerGame, OneFinal, Unknown };

    // What FlushPending does about the goal, for the flags set so far and the server's missing locations (pure, see Decide).
    struct GoalDecision {
        bool sendGoal = false;
        std::vector<int64_t> release;  // missing locations of finished games, to send now (per_game with several games only)
    };

    class GameProgress {
    public:
        // Mission lookups (static tables). Unknown code / non-mission location = nullopt.
        static std::optional<MissionRef> ByCode(const std::string& code);
        static std::optional<MissionRef> ByLocation(int64_t id);  // a mission-completion location (CE or H2)
        static bool IsH2Code(const std::string& code);
        // Any Halo 3 campaign code, including the cutscene-class Arrival / Epilogue (known, but never a check).
        static bool IsH3Code(const std::string& code);
        // H3 chapter location for (mission code, title index); unused titles (objectives, The Storm's idx 1) give nullopt.
        static std::optional<ChapterRef> H3Chapter(const std::string& code, int titleIndex);
        // Any Halo 3: ODST campaign map code (c100, h100, sc100.., l200, l300, c200), including the always-open Prepare to Drop / hub / Epilogue.
        static bool IsOdstCode(const std::string& code);
        // The hub beacon k (1..6) location id (hub B + 800 + k), or nullopt for any other k.
        static std::optional<int64_t> OdstBeacon(int k);
        // Any Halo: Reach campaign map code (m10 ...), including the always-open Noble Actual / Credits / Lone Wolf (known, never a check).
        static bool IsReachCode(const std::string& code);
        // Reach chapter location for (mission code, chapter string id VALUE); unknown pairs (Shipbreaker, Lone Wolf, a new build) give nullopt.
        static std::optional<ChapterRef> ReachChapter(const std::string& code, uint32_t sid);
        // H2 chapter location for (mission code, title index); 03b's title indices 0,1,2 all give chapter 1.
        static std::optional<ChapterRef> H2Chapter(const std::string& code, int titleIndex);

        // Which game a location ID belongs to (ADR-001 / ADR-004 ID scheme), or nullopt for an ID of no known game.
        // Game digit g = 1 CE, 2 H2, 3 H3, 5 ODST, 6 Reach (4 = H4 is reserved and gives nullopt):
        //   mission / chapter / skull locations   g*100000 .. g*100000 + 99999      (CE 100000..199999, H2 200000..299999, H3 300000..)
        //   kill milestones, species, infection   1'000'000'000 + g*10'000'000 .. + 9'999'999   (CE 1'010'000'000..1'019'999'999)
        // Item IDs (skull disablers 90000+, effects 80000+) are below 100000 and never locations.
        static std::optional<Game> GameOfLocation(int64_t id);

        // The kill-id game digit (ADR-009: CE 1, H2 2, H3 3) of a campaign mission code, for KillTracker::OnMissionLoad; 0 = a code of no game that has
        // kill tables (ODST / Reach codes, "", unknown): nothing is tracked.
        static int KillGameOfCode(const std::string& code);

        // Slot settings from slot_data (every key read with .find). Missing `ce_enabled` = old seed = CE on with its
        // final from `final_mission` (default The Maw, as before). Otherwise a final that is "", missing or unknown, or
        // belongs to a disabled game, is "none". Returns the games whose final mission was completed before this call
        // (completions seen while the config was unknown); that history is then dropped.
        std::vector<Game> Configure(const nlohmann::json& slotData);
        bool Configured() const { return m_configured; }
        // False only when the config is known and the game is off: its events are then ignored. Halo 3 is the other way round
        // (ADR-007 D7, QA B0 M2): until the config is known it is not wanted, so nothing is earned before the seed is.
        bool Wants(Game g) const { return g == Game::H3 || g == Game::Odst || g == Game::Reach ? (m_configured && Enabled(g)) : (!m_configured || Enabled(g)); }
        bool Enabled(Game g) const { return g == Game::CE ? m_ce : g == Game::H2 ? m_h2 : g == Game::H3 ? m_h3 : g == Game::Odst ? m_odst : m_reach; }
        // slot_data odst_beacon_checks: the six hub beacon locations exist in this seed (ODST on and the option set).
        bool OdstBeaconChecks() const { return m_odst && m_odstBeacons; }
        GoalMode Mode() const { return m_mode; }

        // A mission was completed. Returns the game when it was that game's final mission (config known, game on).
        std::optional<Game> OnMissionComplete(const MissionRef& m);

        // Goal: configured, at least one game on, and
        //  - per_game: every enabled game has a final mission whose flag is in `flags` (GameTag values). A game with
        //    no final makes the goal unreachable.
        //  - one_final: the goal game's flag is in `flags`. Another game's final mission is an ordinary mission: it is
        //    no final here (FinalIndex -1), so it never sets a flag and never counts. The goal game is slot_data
        //    "goal_game"; with one game enabled that game; with several and a missing / unknown / disabled goal_game: none.
        bool GoalReached(const std::set<std::string>& flags) const;

        // What to do now: sendGoal = GoalReached. release = (per_game, two or more games enabled, goal not yet reached)
        // every server-missing location whose game's final mission is flagged. A single enabled game never releases,
        // so a one-game seed behaves exactly as before 6.G. Idempotent: the same flags + missing give the same answer,
        // and a location the server already has is not in `missing`.
        // releaseAllowed: the host's room permits a manual release now (ReleaseAllowed below). When false, release is
        // always empty: the user chose to respect the host's release setting (QUESTIONS #13, 2026-11-24); the remaining
        // checks then stay open to collect, and GOAL is unaffected.
        GoalDecision Decide(const std::set<std::string>& flags, const std::set<int64_t>& missing, bool releaseAllowed) const;

        // The room's "release" permission (RoomInfo/RoomUpdate permissions; bit 1 = ENABLED, manual use any time).
        // A game finishing is not the slot's goal, so only ENABLED / AUTO_ENABLED allow it; GOAL-only, AUTO, DISABLED,
        // or an unknown permission (nullopt) do not.
        static bool ReleaseAllowed(std::optional<int> permission) { return permission && (*permission & 1) != 0; }

        // Launcher -> DLL state: COMPLETED:, FINAL_MISSION: (-1 = none), and, only when H2 is on, H2_COMPLETED:
        // (mission numbers) and H2_FINAL: (0 = none). CE lines are byte-identical to the old launcher for CE seeds.
        std::vector<std::string> DllMessages(const std::set<int64_t>& checked) const;
        // Halo 3 state for the DLL's lock (ADR-007 D7): H3_COMPLETED:<ns> then H3_FINAL:<n or 0> when H3 is on, H3_OFF: when the config
        // is known and H3 is off (the DLL locks every pool mission until it hears one of the two), nothing before the config is known.
        // Kept apart from DllMessages so every CE / H2 seed's lines stay byte-identical.
        std::vector<std::string> H3DllMessages(const std::set<int64_t>& checked) const;
        // The same for Halo 3: ODST (digit 5): ODST_COMPLETED:<ns> then ODST_FINAL:<n or 0> when ODST is on, ODST_OFF: when the config is known and it is off.
        std::vector<std::string> OdstDllMessages(const std::set<int64_t>& checked) const;
        // The same for Halo: Reach (digit 6): REACH_COMPLETED:<ns> then REACH_FINAL:<n or 0> when Reach is on, REACH_OFF: when the config is known and it is off.
        // A seed made by an apworld with Reach skulls (slot_data has reach_skullsanity) also gets REACH_SKULLS:<tier>,<run mode> first (8.REACH.SK4): the DLL's
        // skull lock tier and the run-check mode; an older Reach seed gets exactly the two lines above.
        std::vector<std::string> ReachDllMessages(const std::set<int64_t>& checked) const;
        // Location ids to send for a won Reach pool mission with these skulls on at the start and still on at the win (run-check indices 1..14, DLL line
        // REACH_SKULL_RUN): any_mission (1) = 600100 + i; per_mission_scoring (2) = scoring skulls only, per_mission_all (3) = every skull, both at
        // mission id + 100 + i (QUESTIONS #30, reach-skulls.md 3b). Empty when Reach is off, the mode is off, or the code is not a Reach pool mission.
        std::vector<int64_t> ReachSkullRunIds(const std::string& missionCode, const std::vector<int>& indices) const;
        int ReachSkullRunMode() const { return m_reach ? m_reachRunMode : 0; }

    private:
        int FinalIndex(Game g) const;  // CE index / H2 n / H3 n, or -1 = none (also -1 for a game whose final is not the goal, one_final)
        int EnabledCount() const { return (m_ce ? 1 : 0) + (m_h2 ? 1 : 0) + (m_h3 ? 1 : 0) + (m_odst ? 1 : 0) + (m_reach ? 1 : 0); }
        std::optional<Game> GoalGame() const;  // one_final only
        bool m_configured{ false };
        GoalMode m_mode{ GoalMode::PerGame };
        std::string m_goalGame;
        bool m_ce{ true };
        bool m_h2{ false };
        bool m_h3{ false };
        bool m_odst{ false };
        bool m_odstBeacons{ false };
        bool m_reach{ false };
        std::string m_ceFinal{ "The Maw" };
        std::string m_h2Final;
        std::string m_h3Final;
        std::string m_odstFinal;
        std::string m_reachFinal;
        bool m_reachSkullKnown{ false };  // slot_data has reach_skullsanity (an apworld with Reach skulls)
        int m_reachSkullTier{ 0 };        // 0 off, 1 non_scoring, 2 all, 3 inverted
        int m_reachRunMode{ 0 };          // 0 off, 1 any_mission, 2 per_mission_scoring, 3 per_mission_all
        std::set<int64_t> m_early;  // completions before Configure
    };

}  // namespace haloap
