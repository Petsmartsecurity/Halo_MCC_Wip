// Plain C++ tests for GameProgress (per-game mission / goal logic) and the generated Halo 2 tables.
#include "game_progress.h"
#include "kill_tracker.h"
#include "data/h2_map.h"
#include "data/h2_skull_map.h"
#include "data/kill_map.h"
#include "kill_tables.h"
#include "pipe_protocol.h"
#include "shared/ai_event_format.h"
#include "data/mission_map.h"
#include "shared/h3_map.h"
#include "shared/odst_map.h"
#include "shared/reach_map.h"
#include "shared/reach_skull_map.h"
#include "shared/reach_skull_wire.h"

#include <cstdio>

using namespace haloap;
using nlohmann::json;

static int g_checks = 0;
static int g_failures = 0;
#define CHECK(cond) do { ++g_checks; if (!(cond)) { ++g_failures; \
    std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); } } while (0)

using Msgs = std::vector<std::string>;
using Flags = std::set<std::string>;

static void TestTables() {
    // CE ids agree with the old mission map; every CE code resolves to index order a10..d40
    for (const auto& [code, id] : GetMissionIdMap()) {
        auto m = GameProgress::ByCode(code);
        CHECK(m && m->game == Game::CE && m->id == id && GameProgress::ByLocation(id)->index == m->index);
    }
    CHECK(GameProgress::ByCode("a10")->index == 0 && GameProgress::ByCode("d40")->index == 9);
    CHECK(GameProgress::ByCode("d40")->id == 110000);
    // H2: 14 missions n = 2..15, The Heretic is never a check
    static_assert(sizeof(kH2Missions) / sizeof(kH2Missions[0]) == 14);
    auto g = GameProgress::ByCode("08b_deltacontrol");
    CHECK(g && g->game == Game::H2 && g->index == 15 && g->id == 215000);
    CHECK(!GameProgress::ByCode("00a_introduction"));
    CHECK(GameProgress::IsH2Code("00a_introduction") && GameProgress::IsH2Code("03a_oldmombasa"));
    CHECK(!GameProgress::IsH2Code("a10") && !GameProgress::IsH2Code("") && !GameProgress::IsH2Code("zzz"));
    CHECK(!GameProgress::ByLocation(201000) && !GameProgress::ByLocation(101011) && !GameProgress::ByLocation(216000));
    CHECK(GameProgress::ByLocation(205000)->index == 5);
    // chapters: (code, title index) -> id; 03b's title 0,1,2 are one chapter
    CHECK(GameProgress::H2Chapter("01a_tutorial", 0)->id == 202011);
    CHECK(GameProgress::H2Chapter("03b_newmombasa", 0)->id == 205011);
    CHECK(GameProgress::H2Chapter("03b_newmombasa", 1)->id == 205011);
    CHECK(GameProgress::H2Chapter("03b_newmombasa", 2)->id == 205011);
    CHECK(GameProgress::H2Chapter("03b_newmombasa", 3)->id == 205012);
    CHECK(GameProgress::H2Chapter("03b_newmombasa", 4)->id == 205013);
    CHECK(!GameProgress::H2Chapter("03b_newmombasa", 5));
    CHECK(!GameProgress::H2Chapter("05b_deltatowers", 2));      // excluded title
    CHECK(!GameProgress::H2Chapter("00a_introduction", 0));
    CHECK(!GameProgress::H2Chapter("a10", 0));
}

static void TestOldSeedAndCeOnly() {
    GameProgress p;  // before slot connect: today's defaults
    CHECK(!p.Configured() && p.Wants(Game::CE) && p.Wants(Game::H2));
    Msgs def = p.DllMessages({});
    CHECK(def == (Msgs{ "COMPLETED:", "FINAL_MISSION:9" }));
    CHECK(!p.GoalReached({ "CE" }));  // never before the config is known

    // old seed: no ce_enabled key, only final_mission
    GameProgress o;
    o.Configure(json{ {"final_mission", "Keyes"}, {"skullsanity", 1} });
    CHECK(o.Enabled(Game::CE) && !o.Enabled(Game::H2));
    CHECK(o.DllMessages({ 101000, 103000, 109000, 1010010000LL }) == (Msgs{ "COMPLETED:0,2,8", "FINAL_MISSION:8" }));
    CHECK(!o.GoalReached({}) && o.GoalReached({ "CE" }) && !o.GoalReached({ "H2" }));
    // old seed with no final at all: The Maw, as before; empty / null slot data likewise
    GameProgress o2;
    o2.Configure(json::object());
    CHECK(o2.DllMessages({})[1] == "FINAL_MISSION:9");
    GameProgress o3;
    o3.Configure(json());
    CHECK(o3.DllMessages({})[1] == "FINAL_MISSION:9" && o3.Enabled(Game::CE));
    // old seed with an unknown final name: none (no operator[] insert of index 0)
    GameProgress o4;
    o4.Configure(json{ {"final_mission", "Pillar"} });
    CHECK(o4.DllMessages({})[1] == "FINAL_MISSION:-1" && !o4.GoalReached({ "CE" }));
    CHECK(!o4.OnMissionComplete(*GameProgress::ByCode("a10")));  // The Pillar of Autumn is not the goal

    // CE-only seed from the new apworld: byte-identical CE lines, no H2 lines
    GameProgress c;
    c.Configure(json{ {"ce_enabled", 1}, {"h2_enabled", 0}, {"final_mission", "The Maw"}, {"h2_final_mission", ""} });
    CHECK(c.DllMessages({ 102000 }) == (Msgs{ "COMPLETED:1", "FINAL_MISSION:9" }));
    CHECK(!c.OnMissionComplete(*GameProgress::ByCode("d20")));
    CHECK(c.OnMissionComplete(*GameProgress::ByCode("d40")) == Game::CE);
    CHECK(c.GoalReached({ "CE" }));
    // CE on with a missing / empty final (new seed) = none: goal unreachable
    GameProgress n;
    n.Configure(json{ {"ce_enabled", 1} });
    CHECK(n.DllMessages({})[1] == "FINAL_MISSION:-1" && !n.GoalReached({ "CE" }));
    CHECK(!n.OnMissionComplete(*GameProgress::ByCode("d40")));
}

static void TestH2() {
    // H2 only: FINAL_MISSION:-1 for the DLL, H2 lines present, CE completions ignored
    GameProgress h;
    h.Configure(json{ {"ce_enabled", 0}, {"h2_enabled", 1}, {"final_mission", ""}, {"h2_final_mission", "The Great Journey"} });
    CHECK(!h.Enabled(Game::CE) && h.Enabled(Game::H2) && !h.Wants(Game::CE));
    CHECK(h.DllMessages({ 202000, 215000, 212000, 205011 }) ==
        (Msgs{ "COMPLETED:", "FINAL_MISSION:-1", "H2_COMPLETED:2,12,15", "H2_FINAL:15" }));
    CHECK(!h.OnMissionComplete(*GameProgress::ByCode("d40")));              // CE final of a CE-off seed: nothing
    CHECK(!h.OnMissionComplete(*GameProgress::ByCode("07a_highcharity")));
    CHECK(h.OnMissionComplete(*GameProgress::ByCode("08b_deltacontrol")) == Game::H2);
    CHECK(h.GoalReached({ "H2" }) && !h.GoalReached({ "CE" }) && !h.GoalReached({}));
    CHECK(h.GoalReached({ "CE", "H2" }));  // a stray CE flag does not matter

    // both games: goal only when both finals are done
    GameProgress b;
    b.Configure(json{ {"ce_enabled", 1}, {"h2_enabled", 1}, {"final_mission", "The Maw"}, {"h2_final_mission", "High Charity"} });
    CHECK(b.DllMessages({ 110000, 214000 }) ==
        (Msgs{ "COMPLETED:9", "FINAL_MISSION:9", "H2_COMPLETED:14", "H2_FINAL:14" }));
    CHECK(b.OnMissionComplete(*GameProgress::ByCode("d40")) == Game::CE);
    CHECK(!b.GoalReached({ "CE" }) && !b.GoalReached({ "H2" }) && b.GoalReached({ "CE", "H2" }));
    CHECK(b.OnMissionComplete(*GameProgress::ByCode("07b_forerunnership")) == Game::H2);
    CHECK(!b.OnMissionComplete(*GameProgress::ByCode("08b_deltacontrol")));  // not this seed's H2 final

    // H2 on with an unknown / Heretic / empty final: none, H2_FINAL:0, goal unreachable even if CE is done
    for (const char* name : { "", "The Heretic", "Nope" }) {
        GameProgress u;
        u.Configure(json{ {"ce_enabled", 1}, {"h2_enabled", 1}, {"final_mission", "The Maw"}, {"h2_final_mission", name} });
        CHECK(u.DllMessages({})[3] == "H2_FINAL:0" && !u.GoalReached({ "CE", "H2" }));
    }
    // booleans and wrong types
    GameProgress t;
    t.Configure(json{ {"ce_enabled", false}, {"h2_enabled", true}, {"h2_final_mission", "Regret"}, {"final_mission", 5} });
    CHECK(!t.Enabled(Game::CE) && t.Enabled(Game::H2) && t.DllMessages({})[3] == "H2_FINAL:9");
    // both games off: no goal
    GameProgress z;
    z.Configure(json{ {"ce_enabled", 0}, {"h2_enabled", 0} });
    CHECK(!z.GoalReached({ "CE", "H2" }));
}

static void TestEarlyCompletions() {
    // finals completed before the slot connected still count once the config says they were the finals
    GameProgress p;
    CHECK(!p.OnMissionComplete(*GameProgress::ByCode("d40")));
    CHECK(!p.OnMissionComplete(*GameProgress::ByCode("08b_deltacontrol")));
    CHECK(!p.OnMissionComplete(*GameProgress::ByCode("a10")));
    auto done = p.Configure(json{ {"ce_enabled", 1}, {"h2_enabled", 1}, {"final_mission", "The Maw"},
                                  {"h2_final_mission", "The Great Journey"} });
    CHECK(done.size() == 2 && done[0] == Game::CE && done[1] == Game::H2);
    GameProgress q;   // a different config: only what is a final there counts
    q.OnMissionComplete(*GameProgress::ByCode("d40"));
    q.OnMissionComplete(*GameProgress::ByCode("08b_deltacontrol"));
    done = q.Configure(json{ {"ce_enabled", 0}, {"h2_enabled", 1}, {"h2_final_mission", "The Great Journey"} });
    CHECK(done.size() == 1 && done[0] == Game::H2);
    CHECK(q.Configure(json::object()).empty());  // history was consumed
}

static void TestKillTrackerIgnoresH2() {
    KillTracker k(GameKillTables{ { kGameCe, GetKillTables() } });
    k.SetConfig(1, true);
    AiEvent e{};
    e.kill = true; e.ah = 1; e.var = 0xE0000000u | 2419; e.living = 0; e.total = 1; e.el = 1; e.et = 1;
    k.OnMissionLoad(kGameCe, "a10");
    CHECK(!k.OnEvent(e).empty());
    // what the bridge does for an H2 mission: tracker reset with an empty code, nothing counts
    const std::string h2 = "03a_oldmombasa";
    k.OnMissionLoad(kGameCe, GameProgress::IsH2Code(h2) ? "" : h2);
    e.ah = 2;
    CHECK(k.OnEvent(e).empty() && k.Count() == 0);
    k.OnMissionLoad(kGameCe, h2);  // even handed the code directly: no CE table
    CHECK(k.OnEvent(e).empty() && k.Count() == 0);
}

static void TestGameOfLocation() {
    CHECK(GameProgress::GameOfLocation(101000) == Game::CE && GameProgress::GameOfLocation(110011) == Game::CE);
    CHECK(GameProgress::GameOfLocation(199999) == Game::CE && GameProgress::GameOfLocation(100000) == Game::CE);
    CHECK(GameProgress::GameOfLocation(202000) == Game::H2 && GameProgress::GameOfLocation(215013) == Game::H2);
    CHECK(GameProgress::GameOfLocation(299999) == Game::H2);
    CHECK(GameProgress::GameOfLocation(300000) == Game::H3 && GameProgress::GameOfLocation(310012) == Game::H3 && GameProgress::GameOfLocation(399999) == Game::H3);
    CHECK(!GameProgress::GameOfLocation(400000) && !GameProgress::GameOfLocation(499999) && !GameProgress::GameOfLocation(700000));  // H4 reserved
    CHECK(GameProgress::GameOfLocation(500000) == Game::Odst && GameProgress::GameOfLocation(599999) == Game::Odst);        // ODST (8.H3.K)
    CHECK(GameProgress::GameOfLocation(602000) == Game::Reach && GameProgress::GameOfLocation(699999) == Game::Reach);      // Reach
    CHECK(!GameProgress::GameOfLocation(90001) && !GameProgress::GameOfLocation(81001) && !GameProgress::GameOfLocation(1));  // items
    CHECK(!GameProgress::GameOfLocation(0) && !GameProgress::GameOfLocation(-5));
    // kill / species / infection IDs: 1e9 + game*1e7 + (100|200 + mission)*1e4 + k
    CHECK(GameProgress::GameOfLocation(1010010000LL + 1) == Game::CE);        // kill milestone, mission 1
    CHECK(GameProgress::GameOfLocation(1'010'000'000LL) == Game::CE && GameProgress::GameOfLocation(1'019'999'999LL) == Game::CE);
    CHECK(GameProgress::GameOfLocation(1'020'000'000LL) == Game::H2 && GameProgress::GameOfLocation(1'029'999'999LL) == Game::H2);
    CHECK(!GameProgress::GameOfLocation(1'000'000'000LL) && !GameProgress::GameOfLocation(1'009'999'999LL));
    CHECK(GameProgress::GameOfLocation(1'030'000'000LL) == Game::H3 && GameProgress::GameOfLocation(1'039'999'999LL) == Game::H3);
    CHECK(!GameProgress::GameOfLocation(1'040'000'000LL) && !GameProgress::GameOfLocation(1'049'999'999LL));   // H4 reserved
    CHECK(GameProgress::GameOfLocation(1'050'000'000LL) == Game::Odst && GameProgress::GameOfLocation(1'059'999'999LL) == Game::Odst);
    CHECK(GameProgress::GameOfLocation(1'060'000'000LL) == Game::Reach && GameProgress::GameOfLocation(1'069'999'999LL) == Game::Reach);
    CHECK(!GameProgress::GameOfLocation(1'070'000'000LL));
    CHECK(GameProgress::GameOfLocation(MilestoneId(kGameH3, 2, 25)) == Game::H3 && GameProgress::GameOfLocation(MilestoneId(kGameOdst, 11, 9999)) == Game::Odst);
    CHECK(GameProgress::GameOfLocation(InfectionId(kGameReach, 12, 9999)) == Game::Reach);
    // an old / CE-only seed never enables ODST or Reach
    GameProgress p;
    p.Configure(json::object());
    CHECK(!p.Enabled(Game::Odst) && !p.Enabled(Game::Reach) && !p.Wants(Game::Odst) && !p.Wants(Game::Reach));
    CHECK(std::string(GameTag(Game::Odst)) == "ODST" && std::string(GameTag(Game::Reach)) == "REACH");
    // agrees with the real kill IDs the launcher produces
    CHECK(GameProgress::GameOfLocation(MilestoneId(kGameCe, 10, 7)) == Game::CE && GameProgress::GameOfLocation(InfectionId(kGameCe, 3, 2)) == Game::CE);
}

// 8.H3.K: the game digit the bridge hands the kill tracker comes from the mission code (ap_bridge.cpp MISSION_LOAD), not a constant.
static void TestKillGameOfCode() {
    CHECK(GameProgress::KillGameOfCode("a10") == kGameCe && GameProgress::KillGameOfCode("d40") == kGameCe);
    CHECK(GameProgress::KillGameOfCode("03a_oldmombasa") == kGameH2 && GameProgress::KillGameOfCode("00a_introduction") == kGameH2);
    CHECK(GameProgress::KillGameOfCode("010_jungle") == kGameH3 && GameProgress::KillGameOfCode("120_halo") == kGameH3);
    CHECK(GameProgress::KillGameOfCode("005_intro") == kGameH3 && GameProgress::KillGameOfCode("130_epilogue") == kGameH3);   // known, no kills
    for (const char* other : { "", "h100", "sc110", "nope", "A10", "m", "m1", "m70_b" }) CHECK(GameProgress::KillGameOfCode(other) == 0);
    // every H3 code the kill table knows is an H3 code, and every CE / H3 table code maps to its own game
    for (const auto& kv : GetKillTables()) CHECK(GameProgress::KillGameOfCode(kv.first) == kGameCe);
    for (const auto& kv : GetH3KillTables()) CHECK(GameProgress::KillGameOfCode(kv.first) == kGameH3);
    // 8.REACH.K: every Reach code is Reach (the 12 campaign codes; Noble Actual / Credits / Lone Wolf have a table row with no basis), and the table codes map to Reach
    for (const char* code : { "m05", "m10", "m20", "m30", "m35", "m45", "m50", "m52", "m60", "m70", "m70_a", "m70_bonus" }) CHECK(GameProgress::KillGameOfCode(code) == kGameReach);
    for (const auto& kv : GetReachKillTables()) CHECK(GameProgress::KillGameOfCode(kv.first) == kGameReach);
    CHECK(GetReachKillTables().size() == 12);
}

// 8.H3.K: a synthetic pipe log (what the DLL sends, as text) replayed through the launcher's real path: ParseMissionLoad -> game from code ->
// KillTracker::OnMissionLoad -> ParseAiEvent -> OnEvent -> SetConfig replay. Mirrors ap_bridge.cpp HandleDllMessage without the AP client.
static void TestSyntheticLogReplay() {
    KillTracker k(AllKillTables());
    auto load = [&](const std::string& line) {
        auto code = ParseMissionLoad(line);
        CHECK(code.has_value());
        k.OnMissionLoad(GameProgress::KillGameOfCode(code.value_or("")), code.value_or(""));
    };
    std::vector<int64_t> got;
    auto feed = [&](const std::string& line) {
        auto ev = ParseAiEvent(line);
        CHECK(ev.has_value());
        if (ev) for (int64_t id : k.OnEvent(*ev)) got.push_back(id);
    };
    auto kill = [](const char* word, int game, uint32_t ah, int sq) {
        char buf[256];
        snprintf(buf, sizeof(buf), kAiEventFormatGame, word, game, ah, 0x1000u + ah, -1, sq, -1, 0x2539u, 7u, 0u, -1, -1, -1, -1, 4242ul);
        return std::string(buf);
    };
    k.SetConfig(10, true, 5);   // the seed's options arrive first: milestone every 10, species and infection on (H3 has neither)
    load("MISSION_LOAD: path='levels\\solo\\010_jungle\\010_jungle' diff=2");   // the DLL real line shape (gen3_lock_logic.h:54)
    for (uint32_t i = 1; i <= 25; ++i) feed(kill(i % 5 == 0 ? "ERASE" : "KILL", 3, 0xE1000000u | i, static_cast<int>(i)));
    CHECK((got == std::vector<int64_t>{ MilestoneId(kGameH3, 2, 10), MilestoneId(kGameH3, 2, 20) }));
    CHECK(k.Count() == 25);
    got.clear();
    feed(kill("KILL", 3, 0xE1000001u, 1));                              // the same actor again (a revert replays a death): once
    feed("KILL: ah=0xe1990001 unit=0x1 enc=1 sq=1 pl=0 var=0xe0000000 fl=0x00 ekf=0x00 living=0 total=1 el=1 et=1 tid=1");   // a CE-shaped line (game 1) in an H3 mission
    CHECK(got.empty() && k.Count() == 25);
    // a mission of another game: Halo 2 has no kill table, nothing counts, and the line is still well formed
    load("MISSION_LOAD: scenarios\\solo\\03a_oldmombasa\\03a_oldmombasa");
    feed(kill("KILL", 3, 0xE1000500u, 1));
    CHECK(got.empty() && k.Count() == 0);
    // back to a CE mission: the CE tables still run (variant filtered); a game=3 line is ignored there
    load("MISSION_LOAD: levels\\a10\\a10");
    feed(kill("KILL", 3, 0xE1000600u, 1));
    CHECK(got.empty() && k.Count() == 0);
    // Halo 3 again, a new run: the count restarts; milestones are re-earned from the peak by SetConfig only (de-dup is the caller's)
    load("MISSION_LOAD: path='levels\\solo\\030_outskirts\\030_outskirts' diff=2");
    for (uint32_t i = 1; i <= 10; ++i) feed(kill("KILL", 3, 0xE1000700u | i, 2));
    CHECK((got == std::vector<int64_t>{ MilestoneId(kGameH3, 4, 10) }));
    got.clear();
    std::vector<int64_t> replay = k.SetConfig(10, false, 0);
    CHECK((replay == std::vector<int64_t>{ MilestoneId(kGameH3, 2, 10), MilestoneId(kGameH3, 2, 20), MilestoneId(kGameH3, 4, 10) }));
    // every emitted id is an H3 location id the launcher routes to Halo 3
    for (int64_t id : replay) CHECK(GameProgress::GameOfLocation(id) == Game::H3 && id < 2147483647LL);
}

static const std::set<int64_t> kMissing = { 101000, 102011, 1'010'110'005LL, 202000, 215011, 1'020'110'001LL, 1, 300001 };

static json Both(int mode, const char* goalGame = nullptr) {
    json j = { {"ce_enabled", 1}, {"h2_enabled", 1}, {"final_mission", "The Maw"}, {"h2_final_mission", "The Great Journey"} };
    if (mode >= 0) j["goal_mode"] = mode;
    if (goalGame) j["goal_game"] = goalGame;
    if (goalGame && mode == 1) { (std::string(goalGame) == "CE" ? j["h2_final_mission"] : j["final_mission"]) = ""; }
    return j;
}

static void TestGoalModes() {
    // per_game, both games: the first final releases that game's missing locations only; GOAL when both are flagged
    for (int mode : { -1, 0 }) {   // -1 = key absent (older seed)
        GameProgress p;
        p.Configure(Both(mode));
        CHECK(p.Mode() == GoalMode::PerGame);
        auto d = p.Decide({}, kMissing, true);
        CHECK(!d.sendGoal && d.release.empty());
        d = p.Decide({ "CE" }, kMissing, true);
        CHECK(!d.sendGoal && d.release == (std::vector<int64_t>{ 101000, 102011, 1'010'110'005LL }));
        d = p.Decide({ "H2" }, kMissing, true);
        CHECK(!d.sendGoal && d.release == (std::vector<int64_t>{ 202000, 215011, 1'020'110'001LL }));
        d = p.Decide({ "CE", "H2" }, kMissing, true);
        CHECK(d.sendGoal && d.release.empty());
        // idempotent: nothing missing = nothing to send; same input = same answer
        CHECK(p.Decide({ "CE" }, {}, true).release.empty());
        CHECK(p.Decide({ "CE" }, kMissing, true).release == p.Decide({ "CE" }, kMissing, true).release);
    }
    // the host's release setting is respected (QUESTIONS #13): not allowed = nothing released, GOAL unaffected
    {
        GameProgress p;
        p.Configure(Both(0));
        CHECK(p.Decide({ "CE" }, kMissing, false).release.empty() && !p.Decide({ "CE" }, kMissing, false).sendGoal);
        CHECK(p.Decide({ "CE", "H2" }, kMissing, false).sendGoal);
        CHECK(!p.Decide({ "CE" }, kMissing, true).release.empty());
        // permission values (apclientpp Permission): DISABLED 0, ENABLED 1, GOAL 2, AUTO 6, AUTO_ENABLED 7, unknown
        CHECK(!GameProgress::ReleaseAllowed(0) && GameProgress::ReleaseAllowed(1) && !GameProgress::ReleaseAllowed(2));
        CHECK(!GameProgress::ReleaseAllowed(6) && GameProgress::ReleaseAllowed(7) && !GameProgress::ReleaseAllowed(std::nullopt));
    }
    // per_game, one game: never releases, GOAL exactly as before
    GameProgress c;
    c.Configure(json{ {"ce_enabled", 1}, {"h2_enabled", 0}, {"final_mission", "The Maw"}, {"h2_final_mission", ""}, {"goal_mode", 0} });
    CHECK(c.Decide({}, kMissing, true).release.empty() && !c.Decide({}, kMissing, true).sendGoal);
    auto cd = c.Decide({ "CE" }, kMissing, true);
    CHECK(cd.sendGoal && cd.release.empty());
    GameProgress old;   // old seed, no keys at all
    old.Configure(json{ {"final_mission", "Keyes"} });
    CHECK(old.Decide({ "CE" }, kMissing, true).sendGoal && old.Decide({ "CE" }, kMissing, true).release.empty());
    GameProgress h;
    h.Configure(json{ {"ce_enabled", 0}, {"h2_enabled", 1}, {"h2_final_mission", "Regret"}, {"goal_mode", 0} });
    CHECK(h.Decide({ "H2" }, kMissing, true).sendGoal && h.Decide({ "H2" }, kMissing, true).release.empty());
    // one_final, one game: identical to per_game with one game (even if goal_game is absent or wrong)
    for (const char* gg : { (const char*)nullptr, "CE", "H2" }) {
        GameProgress o;
        json j = { {"ce_enabled", 1}, {"h2_enabled", 0}, {"final_mission", "The Maw"}, {"h2_final_mission", ""}, {"goal_mode", 1} };
        if (gg) j["goal_game"] = gg;
        o.Configure(j);
        CHECK(o.DllMessages({}) == (Msgs{ "COMPLETED:", "FINAL_MISSION:9" }));
        auto od = o.Decide({}, kMissing, true);
        CHECK(!od.sendGoal && od.release.empty());
        od = o.Decide({ "CE" }, kMissing, true);
        CHECK(od.sendGoal && od.release.empty());
        CHECK(o.OnMissionComplete(*GameProgress::ByCode("d40")) == Game::CE);
    }
}

static void TestOneFinal() {
    // CE is the goal game: the Maw wins; the Halo 2 final is an ordinary mission (no flag, no release, no DLL final)
    GameProgress ce;
    ce.Configure(Both(1, "CE"));
    CHECK(ce.Mode() == GoalMode::OneFinal);
    CHECK(ce.OnMissionComplete(*GameProgress::ByCode("d40")) == Game::CE);
    CHECK(!ce.OnMissionComplete(*GameProgress::ByCode("08b_deltacontrol")));
    CHECK(ce.DllMessages({ 215000 }) == (Msgs{ "COMPLETED:", "FINAL_MISSION:9", "H2_COMPLETED:15", "H2_FINAL:0" }));
    CHECK(!ce.GoalReached({}) && !ce.GoalReached({ "H2" }) && ce.GoalReached({ "CE" }));
    auto d = ce.Decide({ "H2" }, kMissing, true);       // a stray H2 flag changes nothing
    CHECK(!d.sendGoal && d.release.empty());
    d = ce.Decide({ "CE" }, kMissing, true);            // winning sends GOAL only, never a release
    CHECK(d.sendGoal && d.release.empty());
    // H2 is the goal game: the Maw is ordinary (DLL gets FINAL_MISSION:-1 so it unlocks by its item)
    GameProgress h2;
    h2.Configure(Both(1, "H2"));
    CHECK(!h2.OnMissionComplete(*GameProgress::ByCode("d40")));
    CHECK(h2.OnMissionComplete(*GameProgress::ByCode("08b_deltacontrol")) == Game::H2);
    CHECK(h2.DllMessages({})[1] == "FINAL_MISSION:-1" && h2.DllMessages({})[3] == "H2_FINAL:15");
    CHECK(!h2.GoalReached({ "CE" }) && h2.GoalReached({ "H2" }) && !h2.GoalReached({ "CE" }));
    CHECK(h2.Decide({ "CE" }, kMissing, true).release.empty());
    // even if slot_data still named both finals, the non-goal game's final does not count
    json both = Both(1, "H2");
    both["final_mission"] = "The Maw";
    GameProgress h2b;
    h2b.Configure(both);
    CHECK(!h2b.OnMissionComplete(*GameProgress::ByCode("d40")) && h2b.DllMessages({})[1] == "FINAL_MISSION:-1");
    // both games on, goal_game missing / wrong / names a disabled game: unreachable, nothing released
    for (json j : { Both(1), Both(1, "XX"), Both(1, "") }) {
        GameProgress u;
        u.Configure(j);
        CHECK(!u.GoalReached({ "CE", "H2" }) && !u.Decide({ "CE", "H2" }, kMissing, true).sendGoal && u.Decide({ "CE" }, kMissing, true).release.empty());
    }
    GameProgress off;
    off.Configure(json{ {"ce_enabled", 1}, {"h2_enabled", 0}, {"final_mission", "The Maw"}, {"goal_mode", 1}, {"goal_game", "H2"} });
    CHECK(off.GoalReached({ "CE" }));  // one game on: that game is the goal game
    // an unknown (newer) goal_mode: no goal, no release, no DLL final
    GameProgress nw;
    nw.Configure(Both(2));
    CHECK(nw.Mode() == GoalMode::Unknown && !nw.GoalReached({ "CE", "H2" }) && nw.Decide({ "CE" }, kMissing, true).release.empty());
    CHECK(nw.DllMessages({})[1] == "FINAL_MISSION:-1");
    GameProgress wt;   // wrong type = missing = per_game
    wt.Configure(json{ {"ce_enabled", 1}, {"final_mission", "The Maw"}, {"goal_mode", "one_final"} });
    CHECK(wt.Mode() == GoalMode::PerGame && wt.GoalReached({ "CE" }));
    // before the config is known nothing is decided
    GameProgress un;
    CHECK(!un.Decide({ "CE", "H2" }, kMissing, true).sendGoal && un.Decide({ "CE" }, kMissing, true).release.empty());
}

// Generated Halo 2 skull table (8.H2.9b): 15 rows indexed by engine skull id, ids in their mission's block, item id = base + bit.
static void TestH2Skulls() {
    static_assert(sizeof(kH2Skulls) / sizeof(kH2Skulls[0]) == 15);
    static_assert(kH2SkullItemBase == 92000);
    int legendary = 0;
    for (int n = 0; n < 15; n++) {
        const H2SkullRow& r = kH2Skulls[n];
        bool found = false;
        for (const H2MissionRow& m : kH2Missions) {
            int64_t off = r.locationId - m.id;
            if (off == 21 || off == 22) found = true;
        }
        CHECK(found);
        CHECK(r.bit >= 0 && r.bit <= 37);
        legendary += r.legendaryOnly ? 1 : 0;
        CHECK(GameProgress::GameOfLocation(r.locationId) == Game::H2);
    }
    CHECK(legendary == 7);
    CHECK(kH2Skulls[5].locationId == 204021 && kH2Skulls[6].locationId == 204022);   // Outskirts has two
    CHECK(kH2SkullItemBase + kH2Skulls[13].bit == 92000);                            // Anger = bit 0
}

// Halo 3 (ADR-007, 8.H3.B2): tables, the lock-state lines for the DLL, goal modes with three games, fail-closed gating of events.
static void TestH3() {
    static_assert(sizeof(kH3Missions) / sizeof(kH3Missions[0]) == 11);
    static_assert(sizeof(kH3Chapters) / sizeof(kH3Chapters[0]) == 24);
    auto m = GameProgress::ByCode("010_jungle");
    CHECK(m && m->game == Game::H3 && m->index == 2 && m->id == 302000 && std::string(m->name) == "Sierra 117");
    CHECK(GameProgress::ByCode("120_halo")->id == 310000 && std::string(GameProgress::ByCode("120_halo")->name) == "Halo (Halo 3)");
    CHECK(!GameProgress::ByCode("005_intro") && !GameProgress::ByCode("130_epilogue"));       // cutscenes: never a check
    CHECK(GameProgress::IsH3Code("005_intro") && GameProgress::IsH3Code("130_epilogue") && GameProgress::IsH3Code("110_hc"));
    CHECK(!GameProgress::IsH3Code("a10") && !GameProgress::IsH3Code("03a_oldmombasa") && !GameProgress::IsH3Code("") && !GameProgress::IsH3Code("solo"));
    CHECK(!GameProgress::IsH2Code("010_jungle") && GameProgress::ByLocation(305000)->game == Game::H3 && GameProgress::ByLocation(305000)->index == 5);
    CHECK(!GameProgress::ByLocation(301000) && !GameProgress::ByLocation(311000) && !GameProgress::ByLocation(305011));
    CHECK(GameProgress::H3Chapter("010_jungle", 0)->id == 302011 && GameProgress::H3Chapter("010_jungle", 2)->id == 302013);
    CHECK(!GameProgress::H3Chapter("010_jungle", 3));                                         // an objective, not a title
    CHECK(GameProgress::H3Chapter("040_voi", 0)->id == 305011 && !GameProgress::H3Chapter("040_voi", 1) && GameProgress::H3Chapter("040_voi", 2)->id == 305012);
    CHECK(GameProgress::H3Chapter("100_citadel", 3)->id == 308014);
    CHECK(!GameProgress::H3Chapter("005_intro", 0) && !GameProgress::H3Chapter("a10", 0) && !GameProgress::H3Chapter("03a_oldmombasa", 0));
    // every chapter row belongs to a pool mission and sits in that mission's id block
    for (const auto& c : kH3Chapters) {
        auto mm = GameProgress::ByCode(c.code);
        CHECK(mm && c.id / 1000 == mm->id / 1000 && c.id % 1000 >= 11);
    }
    // the table's cutscene rows have id 0, pool rows are 300000 + 1000 n
    for (const auto& r : kH3Missions) CHECK(r.cutscene ? r.id == 0 : r.id == 300000 + 1000 * r.n);

    // before the config is known nothing H3 is wanted and the DLL hears nothing (it stays locked: D7)
    GameProgress p;
    CHECK(!p.Wants(Game::H3) && p.H3DllMessages({ 302000 }).empty());
    CHECK(!p.OnMissionComplete(*GameProgress::ByCode("120_halo")));
    // CE-only and CE+H2 seeds: H3 off, the DLL is told so (it then does not lock H3); CE / H2 lines are the old ones
    GameProgress c;
    c.Configure(json{ {"ce_enabled", 1}, {"h2_enabled", 0}, {"final_mission", "The Maw"} });
    CHECK(!c.Enabled(Game::H3) && !c.Wants(Game::H3) && c.H3DllMessages({ 302000 }) == (Msgs{ "H3_OFF:" }));
    CHECK(c.DllMessages({ 102000 }) == (Msgs{ "COMPLETED:1", "FINAL_MISSION:9" }));
    GameProgress old;   // an old seed (no keys)
    old.Configure(json{ {"final_mission", "Keyes"} });
    CHECK(!old.Wants(Game::H3) && old.H3DllMessages({}) == (Msgs{ "H3_OFF:" }));
    // H3 only
    GameProgress h;
    h.Configure(json{ {"ce_enabled", 0}, {"h2_enabled", 0}, {"h3_enabled", 1}, {"final_mission", ""}, {"h3_final_mission", "Halo (Halo 3)"} });
    CHECK(h.Enabled(Game::H3) && h.Wants(Game::H3) && !h.Wants(Game::CE) && !h.Wants(Game::H2));
    CHECK(h.H3DllMessages({ 302000, 307000, 310000, 303011, 102000, 215000 }) == (Msgs{ "H3_COMPLETED:2,7,10", "H3_FINAL:10" }));
    CHECK(h.H3DllMessages({}) == (Msgs{ "H3_COMPLETED:", "H3_FINAL:10" }));
    CHECK(h.DllMessages({})[1] == "FINAL_MISSION:-1");
    CHECK(!h.OnMissionComplete(*GameProgress::ByCode("070_waste")));
    CHECK(h.OnMissionComplete(*GameProgress::ByCode("120_halo")) == Game::H3);
    CHECK(h.GoalReached({ "H3" }) && !h.GoalReached({ "CE" }) && !h.GoalReached({}));
    CHECK(h.Decide({ "H3" }, kMissing, true).sendGoal && h.Decide({ "H3" }, kMissing, true).release.empty());   // one game never releases
    // the final's name: "Halo" (CE's name) or an empty / unknown one is no final (goal unreachable, H3_FINAL:0)
    for (const char* name : { "", "Halo", "Arrival", "Epilogue", "Nope" }) {
        GameProgress u;
        u.Configure(json{ {"ce_enabled", 0}, {"h3_enabled", 1}, {"h3_final_mission", name} });
        CHECK(u.H3DllMessages({})[1] == "H3_FINAL:0" && !u.GoalReached({ "H3" }));
    }
    GameProgress mis;   // h3_enabled with no final key at all
    mis.Configure(json{ {"ce_enabled", 0}, {"h3_enabled", true} });
    CHECK(mis.H3DllMessages({})[1] == "H3_FINAL:0");

    // all three games, per_game: GOAL needs every final; a finished game releases its own missing checks only
    json all = { {"ce_enabled", 1}, {"h2_enabled", 1}, {"h3_enabled", 1}, {"final_mission", "The Maw"}, {"h2_final_mission", "The Great Journey"},
                 {"h3_final_mission", "Halo (Halo 3)"} };
    GameProgress t;
    t.Configure(all);
    CHECK(t.Mode() == GoalMode::PerGame);
    CHECK(!t.Decide({ "CE", "H2" }, kMissing, true).sendGoal && t.Decide({ "CE", "H2", "H3" }, kMissing, true).sendGoal);
    CHECK(t.Decide({ "H3" }, kMissing, true).release == (std::vector<int64_t>{ 300001 }));
    CHECK(t.Decide({ "H3" }, kMissing, false).release.empty());                                  // the host's release setting
    CHECK(t.Decide({ "CE", "H3" }, kMissing, true).release == (std::vector<int64_t>{ 101000, 102011, 1'010'110'005LL, 300001 }));
    // two games CE + H3 release as well (the old rule was CE + H2 only)
    GameProgress ch;
    ch.Configure(json{ {"ce_enabled", 1}, {"h3_enabled", 1}, {"final_mission", "The Maw"}, {"h3_final_mission", "Halo (Halo 3)"} });
    CHECK(ch.Decide({ "H3" }, kMissing, true).release == (std::vector<int64_t>{ 300001 }) && !ch.Decide({ "H3" }, kMissing, true).sendGoal);
    CHECK(ch.Decide({ "CE", "H3" }, kMissing, true).sendGoal);
    GameProgress h2h3;
    h2h3.Configure(json{ {"ce_enabled", 0}, {"h2_enabled", 1}, {"h3_enabled", 1}, {"h2_final_mission", "Regret"}, {"h3_final_mission", "Cortana"} });
    CHECK(h2h3.Decide({ "H2" }, kMissing, true).release == (std::vector<int64_t>{ 202000, 215011, 1'020'110'001LL }));
    CHECK(h2h3.Decide({ "H2", "H3" }, kMissing, true).sendGoal);
    // one_final over three games: only the goal game's final is a final; the others are ordinary (FINAL 0 / -1 for the DLL)
    for (const char* gg : { "CE", "H2", "H3" }) {
        json j = all;
        j["goal_mode"] = 1;
        j["goal_game"] = gg;
        GameProgress o;
        o.Configure(j);
        CHECK(o.Mode() == GoalMode::OneFinal);
        const bool ce = std::string(gg) == "CE", h2 = std::string(gg) == "H2", h3 = std::string(gg) == "H3";
        CHECK((o.OnMissionComplete(*GameProgress::ByCode("d40")) == Game::CE) == ce);
        CHECK((o.OnMissionComplete(*GameProgress::ByCode("08b_deltacontrol")) == Game::H2) == h2);
        CHECK((o.OnMissionComplete(*GameProgress::ByCode("120_halo")) == Game::H3) == h3);
        CHECK(o.H3DllMessages({})[1] == (h3 ? "H3_FINAL:10" : "H3_FINAL:0"));
        CHECK(o.GoalReached({ gg }) && !o.GoalReached({}));
        CHECK(o.Decide({ gg }, kMissing, true).release.empty() && o.Decide({ gg }, kMissing, true).sendGoal);
    }
    for (json j : { json(all), json(all) }) {   // goal_game missing / unknown with several games: no goal at all
        j["goal_mode"] = 1;
        GameProgress u;
        u.Configure(j);
        CHECK(!u.GoalReached({ "CE", "H2", "H3" }) && !u.Decide({ "H3" }, kMissing, true).sendGoal);
        j["goal_game"] = "H4";
        GameProgress u2;
        u2.Configure(j);
        CHECK(!u2.GoalReached({ "CE", "H2", "H3" }));
    }
    // H3 goal game that is not enabled (disabled game named): no goal
    GameProgress dis;
    dis.Configure(json{ {"ce_enabled", 1}, {"h2_enabled", 1}, {"h3_enabled", 0}, {"goal_mode", 1}, {"goal_game", "H3"}, {"final_mission", "The Maw"}, {"h2_final_mission", "Regret"} });
    CHECK(!dis.GoalReached({ "CE", "H2", "H3" }));
    // early finals: a CE / H2 final done before the config is known is kept, an H3 one is dropped (not wanted yet)
    GameProgress e;
    e.OnMissionComplete(*GameProgress::ByCode("d40"));
    e.OnMissionComplete(*GameProgress::ByCode("120_halo"));
    auto done = e.Configure(all);
    CHECK(done.size() == 1 && done[0] == Game::CE);
}

// 8.REACH.K: a synthetic Reach pipe log with the REAL DLL line shapes (MISSION_LOAD from gen3_lock_logic.h:54, KILL / ERASE from gen3_kill_logic.h FormatLine
// with game=6, fl 0xff and var 0 because Reach has no readable team / character) replayed through the launcher's real path.
static void TestReachLogReplay() {
    KillTracker k(AllKillTables());
    std::vector<int64_t> got;
    auto load = [&](const std::string& line) {
        auto code = ParseMissionLoad(line);
        CHECK(code.has_value());
        k.OnMissionLoad(GameProgress::KillGameOfCode(code.value_or("")), code.value_or(""));
    };
    auto feed = [&](const std::string& line) {
        auto ev = ParseAiEvent(line);
        CHECK(ev.has_value());
        if (ev) for (int64_t id : k.OnEvent(*ev)) got.push_back(id);
    };
    auto line = [](const char* word, uint32_t ah, int sq) {   // exactly what gen3kill::FormatLine writes for a Reach actor (team -1 -> fl 0xff, ch 0)
        char buf[256];
        snprintf(buf, sizeof(buf), "%s: game=6 ah=0x%08x unit=0xe302008e enc=-1 sq=%d pl=-1 var=0x00000000 fl=0xff ekf=0x00 living=-1 total=-1 el=-1 et=-1 tid=15556", word, ah, sq);
        return std::string(buf);
    };
    k.SetConfig(10, true, 5);
    load("MISSION_LOAD: path='levels\\solo\\m30\\m30' diff=2");
    for (uint32_t i = 1; i <= 25; ++i) feed(line(i % 5 == 0 ? "ERASE" : "KILL", 0xE3000000u | i, 62));
    CHECK((got == std::vector<int64_t>{ MilestoneId(kGameReach, 4, 10), MilestoneId(kGameReach, 4, 20) }));
    CHECK(k.Count() == 25);
    got.clear();
    feed(line("KILL", 0xE3000001u, 62));   // the same actor again (a revert replays a death): once
    feed("KILL: game=3 ah=0xe3000999 unit=0x1 enc=-1 sq=1 pl=-1 var=0x00000000 fl=0x00 ekf=0x00 living=-1 total=-1 el=-1 et=-1 tid=1");   // an H3 line in a Reach mission
    CHECK(got.empty() && k.Count() == 25);
    // Lone Wolf: the DLL never sends there; if a line did arrive, the table has basis 0 and the location does not exist in any seed, so nothing is emitted
    load("MISSION_LOAD: path='levels\\solo\\m70_bonus\\m70_bonus' diff=2");
    CHECK(k.Count() == 0);
    got.clear();
    feed(line("KILL", 0xE3000A01u, 62));   // a stray Lone Wolf line: nothing is emitted (basis 0, no location)
    CHECK(got.empty());
    // a second Reach mission: its own peak; every emitted id is a Reach location the launcher routes to Reach
    load("MISSION_LOAD: path='levels\\solo\\m10\\m10' diff=2");
    for (uint32_t i = 1; i <= 10; ++i) feed(line("KILL", 0xE3000700u | i, 5));
    CHECK((got == std::vector<int64_t>{ MilestoneId(kGameReach, 2, 10) }));
    got.clear();
    std::vector<int64_t> replay = k.SetConfig(10, false, 0);
    CHECK((replay == std::vector<int64_t>{ MilestoneId(kGameReach, 2, 10), MilestoneId(kGameReach, 4, 10), MilestoneId(kGameReach, 4, 20) }));
    for (int64_t id : replay) CHECK(GameProgress::GameOfLocation(id) == Game::Reach && id < 2147483647LL);
}

// 8.REACH.B: Halo: Reach rows, the REACH_* lines, chapters by (map, string id value), and the goal counting the Reach final (A-QA m1).
static void TestReach() {
    static_assert(sizeof(kReachMissions) / sizeof(kReachMissions[0]) == 12);
    for (const auto& r : kReachMissions) CHECK(r.cutscene ? r.id == 0 : r.id == 600000 + 1000 * r.n);
    CHECK(GameProgress::ByCode("m10")->game == Game::Reach && GameProgress::ByCode("m10")->id == 602000);
    CHECK(GameProgress::ByLocation(610000)->index == 10 && GameProgress::ByLocation(610000)->game == Game::Reach);
    for (const char* code : { "m05", "m70_a", "m70_bonus" }) CHECK(!GameProgress::ByCode(code) && GameProgress::IsReachCode(code));   // always open, never a check
    CHECK(!GameProgress::IsReachCode("a10") && !GameProgress::IsReachCode("010_jungle") && !GameProgress::IsReachCode(""));
    CHECK(GameProgress::KillGameOfCode("m10") == kGameReach && GameProgress::KillGameOfCode("m70_bonus") == kGameReach);   // 8.REACH.K: Reach kill tables exist (Lone Wolf: row without basis)
    // chapters: the key is (code, sid); the same sid value on another map is no chapter
    CHECK(GameProgress::ReachChapter("m30", 0xe3c)->id == 604011 && GameProgress::ReachChapter("m35", 0xa72b)->id == 605011);
    CHECK(!GameProgress::ReachChapter("m10", 0xa72b) && !GameProgress::ReachChapter("m70", 3594) && !GameProgress::ReachChapter("m70_bonus", 25307));
    CHECK(GameProgress::ReachChapter("m45", 3994)->id == GameProgress::ReachChapter("m45", 3993)->id);
    for (const auto& c : kReachChapters) {
        auto mm = GameProgress::ByCode(c.code);
        CHECK(mm && c.id / 1000 == mm->id / 1000 && c.id % 1000 >= 11);
    }
    // before the config: nothing is wanted, the DLL hears nothing; a completion is dropped, not kept
    GameProgress p;
    CHECK(!p.Wants(Game::Reach) && p.ReachDllMessages({ 602000 }).empty());
    CHECK(!p.OnMissionComplete(*GameProgress::ByCode("m70")));
    // CE-only / old seeds: REACH_OFF
    GameProgress c;
    c.Configure(json{ {"ce_enabled", 1}, {"final_mission", "The Maw"} });
    CHECK(!c.Enabled(Game::Reach) && !c.Wants(Game::Reach) && c.ReachDllMessages({ 602000 }) == (Msgs{ "REACH_OFF:" }));
    CHECK(c.DllMessages({ 102000 }) == (Msgs{ "COMPLETED:1", "FINAL_MISSION:9" }) && c.H3DllMessages({}) == (Msgs{ "H3_OFF:" }));
    // Reach only
    GameProgress r;
    r.Configure(json{ {"ce_enabled", 0}, {"reach_enabled", 1}, {"final_mission", ""}, {"reach_final_mission", "The Pillar of Autumn (Reach)"} });
    CHECK(r.Wants(Game::Reach) && !r.Wants(Game::CE) && !r.Wants(Game::H3));
    CHECK(r.ReachDllMessages({ 602000, 607000, 610000, 602011, 102000 }) == (Msgs{ "REACH_COMPLETED:2,7,10", "REACH_FINAL:10" }));
    CHECK(!r.OnMissionComplete(*GameProgress::ByCode("m50")) && r.OnMissionComplete(*GameProgress::ByCode("m70")) == Game::Reach);
    CHECK(r.GoalReached({ "REACH" }) && !r.GoalReached({ "CE" }) && !r.GoalReached({}));
    for (const char* name : { "", "The Pillar of Autumn", "Noble Actual", "Credits", "Lone Wolf", "Nope" }) {   // CE's name, cutscene-class maps, junk: no final
        GameProgress u;
        u.Configure(json{ {"ce_enabled", 0}, {"reach_enabled", 1}, {"reach_final_mission", name} });
        CHECK(u.ReachDllMessages({})[1] == "REACH_FINAL:0" && !u.GoalReached({ "REACH" }));
    }
    // THE done-criterion (A-QA m1): CE + Reach per_game never sends GOAL after CE alone
    json both = { {"ce_enabled", 1}, {"reach_enabled", 1}, {"final_mission", "The Maw"}, {"reach_final_mission", "The Pillar of Autumn (Reach)"} };
    GameProgress b;
    b.Configure(both);
    CHECK(b.Mode() == GoalMode::PerGame);
    CHECK(!b.GoalReached({ "CE" }) && !b.Decide({ "CE" }, kMissing, true).sendGoal);
    CHECK(!b.GoalReached({ "REACH" }) && b.GoalReached({ "CE", "REACH" }) && b.Decide({ "CE", "REACH" }, kMissing, true).sendGoal);
    CHECK(!b.Decide({ "CE" }, kMissing, false).sendGoal);
    // the finished game releases only its own missing checks (Reach ids 6xxxxx)
    const std::set<int64_t> miss = { 101000, 604011, 1'060'110'001LL };
    CHECK(b.Decide({ "REACH" }, miss, true).release == (std::vector<int64_t>{ 604011, 1'060'110'001LL }));
    CHECK(b.Decide({ "CE" }, miss, true).release == (std::vector<int64_t>{ 101000 }));
    // an early (pre-config) CE final survives; a Reach one does not (D7)
    GameProgress e;
    e.OnMissionComplete(*GameProgress::ByCode("d40"));
    e.OnMissionComplete(*GameProgress::ByCode("m70"));
    auto done = e.Configure(both);
    CHECK(done == (std::vector<Game>{ Game::CE }));
    // one_final: the Reach final counts only when Reach is the goal game
    for (const char* gg : { "CE", "REACH" }) {
        json j = both;
        j["goal_mode"] = 1;
        j["goal_game"] = gg;
        GameProgress o;
        o.Configure(j);
        const bool reach = std::string(gg) == "REACH";
        CHECK((o.OnMissionComplete(*GameProgress::ByCode("m70")) == Game::Reach) == reach);
        CHECK(o.ReachDllMessages({})[1] == (reach ? "REACH_FINAL:10" : "REACH_FINAL:0"));
        CHECK(o.GoalReached({ gg }) && !o.GoalReached({}));
    }
    // CE + H3 + Reach, per_game: every final
    json three = { {"ce_enabled", 1}, {"h3_enabled", 1}, {"reach_enabled", 1}, {"final_mission", "The Maw"}, {"h3_final_mission", "Halo (Halo 3)"},
                   {"reach_final_mission", "The Pillar of Autumn (Reach)"} };
    GameProgress t;
    t.Configure(three);
    CHECK(!t.GoalReached({ "CE", "H3" }) && !t.GoalReached({ "CE", "REACH" }) && t.GoalReached({ "CE", "H3", "REACH" }));
}

// 8.ODST.B: ODST rows, hub = a final only, beacons, lock lines, and THE done-criterion: CE + ODST per_game never sends GOAL after CE alone.
static void TestOdst() {
    static_assert(sizeof(kOdstMissions) / sizeof(kOdstMissions[0]) == 11);
    for (const auto& r : kOdstMissions) CHECK(r.cutscene ? r.id == 0 : r.id == 500000 + 1000 * r.n);
    CHECK(GameProgress::ByCode("sc100")->game == Game::Odst && GameProgress::ByCode("sc100")->id == 503000);
    CHECK(GameProgress::ByLocation(510000)->index == 10 && GameProgress::ByLocation(510000)->game == Game::Odst);
    CHECK(!GameProgress::ByLocation(502000) && !GameProgress::ByLocation(0));                    // the hub's id is a gap: no location
    CHECK(GameProgress::ByCode("h100")->id == 0 && GameProgress::ByCode("h100")->index == 2);   // a final only
    for (const char* code : { "c100", "c200" }) CHECK(!GameProgress::ByCode(code) && GameProgress::IsOdstCode(code));
    CHECK(GameProgress::IsOdstCode("h100") && GameProgress::IsOdstCode("l300") && !GameProgress::IsOdstCode("a10") && !GameProgress::IsOdstCode("m10") && !GameProgress::IsOdstCode(""));
    CHECK(GameProgress::KillGameOfCode("sc100") == 0 && GameProgress::KillGameOfCode("h100") == 0);   // no ODST kill tables yet
    CHECK(GameProgress::OdstBeacon(1) == 502801 && GameProgress::OdstBeacon(6) == 502806 && !GameProgress::OdstBeacon(0) && !GameProgress::OdstBeacon(7));
    // before the config: nothing wanted, the DLL hears nothing, a completion is dropped (D7)
    GameProgress p;
    CHECK(!p.Wants(Game::Odst) && p.OdstDllMessages({ 503000 }).empty());
    CHECK(!p.OnMissionComplete(*GameProgress::ByCode("l300")));
    // CE-only seed: ODST_OFF
    GameProgress c;
    c.Configure(json{ {"ce_enabled", 1}, {"final_mission", "The Maw"} });
    CHECK(!c.Enabled(Game::Odst) && !c.Wants(Game::Odst) && c.OdstDllMessages({ 503000 }) == (Msgs{ "ODST_OFF:" }) && !c.OdstBeaconChecks());
    // ODST only; beacon checks are the slot_data option
    GameProgress o;
    o.Configure(json{ {"ce_enabled", 0}, {"odst_enabled", 1}, {"final_mission", ""}, {"odst_final_mission", "Coastal Highway"}, {"odst_beacon_checks", 1} });
    CHECK(o.Wants(Game::Odst) && !o.Wants(Game::CE) && !o.Wants(Game::Reach) && o.OdstBeaconChecks());
    CHECK(o.OdstDllMessages({ 503000, 509000, 510000, 502801, 101000 }) == (Msgs{ "ODST_COMPLETED:3,9,10", "ODST_FINAL:10" }));
    CHECK(!o.OnMissionComplete(*GameProgress::ByCode("l200")) && o.OnMissionComplete(*GameProgress::ByCode("l300")) == Game::Odst);
    CHECK(!o.OnMissionComplete(*GameProgress::ByCode("h100")));                                  // the hub exit is no final here
    CHECK(o.GoalReached({ "ODST" }) && !o.GoalReached({ "CE" }) && !o.GoalReached({}));
    GameProgress nb;
    nb.Configure(json{ {"ce_enabled", 0}, {"odst_enabled", 1}, {"odst_final_mission", "Coastal Highway"} });
    CHECK(!nb.OdstBeaconChecks());
    // hub as the final: its exit completes the goal, still no location
    GameProgress hf;
    hf.Configure(json{ {"ce_enabled", 0}, {"odst_enabled", 1}, {"odst_final_mission", "Mombasa Streets"} });
    CHECK(hf.OdstDllMessages({})[1] == "ODST_FINAL:2" && hf.OnMissionComplete(*GameProgress::ByCode("h100")) == Game::Odst && hf.GoalReached({ "ODST" }));
    for (const char* name : { "", "The Maw", "Prepare to Drop", "Epilogue", "Nope" }) {   // CE's name, cutscene-class maps, junk: no final
        GameProgress u;
        u.Configure(json{ {"ce_enabled", 0}, {"odst_enabled", 1}, {"odst_final_mission", name} });
        CHECK(u.OdstDllMessages({})[1] == "ODST_FINAL:0" && !u.GoalReached({ "ODST" }));
    }
    // THE done-criterion (PLAN, Reach A-QA m1): CE + ODST per_game never sends GOAL after CE alone
    json both = { {"ce_enabled", 1}, {"odst_enabled", 1}, {"final_mission", "The Maw"}, {"odst_final_mission", "Coastal Highway"} };
    GameProgress b;
    b.Configure(both);
    CHECK(b.Mode() == GoalMode::PerGame);
    CHECK(!b.GoalReached({ "CE" }) && !b.Decide({ "CE" }, kMissing, true).sendGoal);
    CHECK(!b.GoalReached({ "ODST" }) && b.GoalReached({ "CE", "ODST" }) && b.Decide({ "CE", "ODST" }, kMissing, true).sendGoal);
    CHECK(!b.Decide({ "CE" }, kMissing, false).sendGoal);
    // the finished game releases only its own missing checks (ODST ids 5xxxxx)
    const std::set<int64_t> miss = { 101000, 504000, 502801, 1'050'110'001LL };
    CHECK(b.Decide({ "ODST" }, miss, true).release == (std::vector<int64_t>{ 502801, 504000, 1'050'110'001LL }));
    CHECK(b.Decide({ "CE" }, miss, true).release == (std::vector<int64_t>{ 101000 }));
    // an early (pre-config) CE final survives; an ODST one does not (D7)
    GameProgress e;
    e.OnMissionComplete(*GameProgress::ByCode("d40"));
    e.OnMissionComplete(*GameProgress::ByCode("l300"));
    CHECK(e.Configure(both) == (std::vector<Game>{ Game::CE }));
    // one_final: the ODST final counts only when ODST is the goal game
    for (const char* gg : { "CE", "ODST" }) {
        json j = both;
        j["goal_mode"] = 1;
        j["goal_game"] = gg;
        GameProgress one;
        one.Configure(j);
        const bool odst = std::string(gg) == "ODST";
        CHECK((one.OnMissionComplete(*GameProgress::ByCode("l300")) == Game::Odst) == odst);
        CHECK(one.OdstDllMessages({})[1] == (odst ? "ODST_FINAL:10" : "ODST_FINAL:0"));
        CHECK(one.GoalReached({ gg }) && !one.GoalReached({}));
    }
    // CE + H3 + ODST + Reach, per_game: every final
    json four = { {"ce_enabled", 1}, {"h3_enabled", 1}, {"odst_enabled", 1}, {"reach_enabled", 1}, {"final_mission", "The Maw"}, {"h3_final_mission", "Halo (Halo 3)"},
                  {"odst_final_mission", "Coastal Highway"}, {"reach_final_mission", "The Pillar of Autumn (Reach)"} };
    GameProgress t;
    t.Configure(four);
    CHECK(!t.GoalReached({ "CE", "H3", "REACH" }) && !t.GoalReached({ "CE", "ODST", "REACH" }) && t.GoalReached({ "CE", "H3", "ODST", "REACH" }));
}

// 8.REACH.SK4: REACH_SKULLS before the lock lines only for a seed that carries the keys; run-check ids per mode (QUESTIONS #28 B / #30).
static void TestReachSkulls() {
    json base = { {"ce_enabled", 0}, {"reach_enabled", 1}, {"final_mission", ""}, {"reach_final_mission", "The Pillar of Autumn (Reach)"} };
    // an older Reach seed (no skull keys): exactly the two lines of before, no run checks
    GameProgress old;
    old.Configure(base);
    CHECK(old.ReachDllMessages({ 602000 }) == (Msgs{ "REACH_COMPLETED:2", "REACH_FINAL:10" }) && old.ReachSkullRunMode() == 0);
    CHECK(old.ReachSkullRunIds("m10", { 9 }).empty());
    // a seed with the keys: the tier line comes first (the DLL knows the tier before the lock goes live)
    json k = base; k["reach_skullsanity"] = 2; k["reach_skull_run_checks"] = 1;
    GameProgress a;
    a.Configure(k);
    CHECK(a.ReachDllMessages({ 602000 }) == (Msgs{ "REACH_SKULLS:2,1", "REACH_COMPLETED:2", "REACH_FINAL:10" }));
    k["reach_skullsanity"] = 0; k["reach_skull_run_checks"] = 0;
    GameProgress z;
    z.Configure(k);
    CHECK(z.ReachDllMessages({})[0] == "REACH_SKULLS:0,0" && z.ReachSkullRunIds("m10", { 9 }).empty());   // off seeds still reset a DLL that held an older tier
    // junk values clamp (a newer apworld cannot push the DLL out of range)
    k["reach_skullsanity"] = 9; k["reach_skull_run_checks"] = -3;
    GameProgress j;
    j.Configure(k);
    CHECK(j.ReachDllMessages({})[0] == "REACH_SKULLS:3,0");
    // CE-only seed: Reach off, no run ids, REACH_OFF
    GameProgress ce;
    ce.Configure(json{ {"ce_enabled", 1}, {"final_mission", "The Maw"}, {"reach_skullsanity", 2}, {"reach_skull_run_checks", 1} });
    CHECK(ce.ReachDllMessages({}) == (Msgs{ "REACH_OFF:" }) && ce.ReachSkullRunMode() == 0 && ce.ReachSkullRunIds("m10", { 9 }).empty());
    // any_mission: 600100 + i, the same id whichever pool mission was won; duplicates collapse
    json m1 = base; m1["reach_skullsanity"] = 0; m1["reach_skull_run_checks"] = 1;
    GameProgress p1;
    p1.Configure(m1);
    CHECK(p1.ReachSkullRunIds("m10", { 9, 5 }) == (std::vector<int64_t>{ 600109, 600105 }));
    CHECK(p1.ReachSkullRunIds("m70", { 9, 9 }) == (std::vector<int64_t>{ 600109 }));
    // never from an always-open or unknown map, never an index outside 1..14
    for (const char* code : { "m05", "m70_a", "m70_bonus", "a10", "03a_oldmombasa", "" }) CHECK(p1.ReachSkullRunIds(code, { 9 }).empty());
    CHECK(p1.ReachSkullRunIds("m10", { 0, 15, -1, 99 }).empty());
    // per_mission_scoring: scoring skulls only (Iron index 9, Cowbell index 5 is not), id = mission id + 100 + i
    json m2 = base; m2["reach_skull_run_checks"] = 2; m2["reach_skullsanity"] = 1;
    GameProgress p2;
    p2.Configure(m2);
    CHECK(p2.ReachSkullRunIds("m20", { 9, 5, 2 }) == (std::vector<int64_t>{ 603109, 603102 }));
    // per_mission_all: every skull
    json m3 = base; m3["reach_skull_run_checks"] = 3; m3["reach_skullsanity"] = 3;
    GameProgress p3;
    p3.Configure(m3);
    CHECK(p3.ReachSkullRunIds("m20", { 9, 5, 2 }) == (std::vector<int64_t>{ 603109, 603105, 603102 }));
    CHECK(p3.ReachSkullRunIds("m70", { 14 }) == (std::vector<int64_t>{ 610114 }));
    // the generated table agrees with the launcher's owner-of-id rule: every run id belongs to Reach
    for (const auto& r : kReachSkulls) CHECK(GameProgress::GameOfLocation(r.runId) == Game::Reach);
    CHECK(GameProgress::GameOfLocation(610114) == Game::Reach && GameProgress::GameOfLocation(603109) == Game::Reach);
}

int main() {
    TestReachSkulls();
    TestOdst();
    TestReach();
    TestH2Skulls();
    TestTables();
    TestOldSeedAndCeOnly();
    TestH2();
    TestEarlyCompletions();
    TestKillTrackerIgnoresH2();
    TestGameOfLocation();
    TestKillGameOfCode();
    TestSyntheticLogReplay();
    TestReachLogReplay();
    TestGoalModes();
    TestOneFinal();
    TestH3();
    std::printf("game_progress: %d checks, %d failed\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
