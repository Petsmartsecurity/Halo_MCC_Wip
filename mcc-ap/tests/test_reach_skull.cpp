// Plain C++ tests for the Halo: Reach skull lock and run checks (hooks/reach_skull_logic.h, shared/reach_skull_wire.h, generated shared/reach_skull_map.h).
// No framework; exit code != 0 on failure. The memory-touching part (WriteSkullMask, the layout check) lives in reach_observe.cpp and is pinned by
// tests/test_reach_base_hooks.py (source rules) and the hook-symbols gate (bytes).
#define NOMINMAX
#include "hooks/reach_skull_logic.h"

#include <cstdio>
#include <cstring>
#include <string>

using namespace haloap;
using namespace haloap::reachskull;

static int g_checks = 0;
static int g_failures = 0;
#define CHECK(cond) do { ++g_checks; if (!(cond)) { ++g_failures; \
    std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); } } while (0)

static uint64_t E(int engine) { return 1ull << engine; }
static uint64_t M(int bit) { return 1ull << bit; }

static void TestTable() {
    static_assert(kReachSkullCount == 14, "14 pool skulls");
    for (int i = 0; i < kReachSkullCount; i++) {
        CHECK(kReachSkulls[i].index == i + 1);
        CHECK(kReachSkulls[i].runId == kReachSkullRunBase + i + 1);
        for (int j = i + 1; j < kReachSkullCount; j++)
            CHECK(kReachSkulls[i].mccBit != kReachSkulls[j].mccBit && kReachSkulls[i].engine != kReachSkulls[j].engine);
    }
    int scoring = 0;
    for (const auto& r : kReachSkulls) { if (r.scoring) scoring++; CHECK(r.engine >= 0 && r.engine < kEngineIds && r.mccBit <= kMaxMccBit); }
    CHECK(scoring == 10);
    // research table kReachSkullBits {2:18, 3:1, 4:10, 7:3, 8:11, 11:5, 13:4, 16:12, 18:0, 19:13, 23:8, 34:6, 35:7, 36:2} (H until the observe session)
    const int pairs[][2] = { {2,18}, {3,1}, {4,10}, {7,3}, {8,11}, {11,5}, {13,4}, {16,12}, {18,0}, {19,13}, {23,8}, {34,6}, {35,7}, {36,2} };
    for (const auto& p : pairs) { const ReachSkullRow* r = ByMccBit(p[0]); CHECK(r && r->engine == p[1] && ByEngine(p[1]) == r); }
    CHECK(!ByMccBit(0) && !ByMccBit(37) && !ByEngine(40) && !ByEngine(9));   // Anger, Acrophobia, Boots Off The Ground, `assassin`: none is a pool skull
    // the four non-scoring: Bandana (2), Cowbell (8), Grunt Birthday Party (16), IWHBYD (19)
    for (int b : { 2, 8, 16, 19 }) CHECK(!ByMccBit(b)->scoring);
    CHECK(ByMccBit(4)->scoring);   // Blind is scoring in careerdb
}

static void TestItems() {
    CHECK(ItemToMccBit(96018) == 18 && ItemToMccBit(96002) == 2 && ItemToMccBit(96036) == 36);
    CHECK(ItemToMccBit(96000) == -1 && ItemToMccBit(96037) == -1 && ItemToMccBit(95999) == -1 && ItemToMccBit(90018) == -1);   // not a pool skull / CE / H2
    CHECK(ItemToMccBit(92018) == -1 && ItemToMccBit(602000) == -1 && ItemToMccBit(-1) == -1 && ItemToMccBit(96038) == -1);
    ReachSkulls s;
    CHECK(s.Items() == 0 && !s.Reported() && !s.RunChecksOn() && s.Force() == kForceOn);
    s.AddItem(18); s.AddItem(8); s.AddItem(18);
    CHECK(s.Items() == (M(18) | M(8)));
    s.SetSeed(2, 1);
    CHECK(s.Reported() && s.Tier() == 2 && s.RunMode() == 1 && s.RunChecksOn());
    s.SetSwitch(1, 0);
    CHECK(!s.RunChecksOn());   // the launcher switch reach_skull_runchecks=0
    s.SetSwitch(0, 1);
    CHECK(s.RunChecksOn() && s.Force() == kForceOff);
    s.Clear();
    CHECK(!s.Reported() && !s.RunChecksOn() && s.Tier() == 0);
    CHECK(s.Items() == (M(18) | M(8)));   // received items outlive a seed change (the DLL has no reset message, like the CE mask)
}

static void TestMasks() {
    const uint64_t ns = E(18) | E(11) | E(12) | E(13);                       // Bandana, Cowbell, GBP, IWHBYD
    const uint64_t sc = E(1) | E(10) | E(3) | E(5) | E(4) | E(0) | E(8) | E(6) | E(7) | E(2);   // the ten scoring
    CHECK(MasksFor(kOff, 0).on == 0 && MasksFor(kOff, 0).off == 0 && MasksFor(9, 0).off == 0 && MasksFor(-1, 0).on == 0);
    CHECK(MasksFor(kNonScoring, 0).on == 0 && MasksFor(kNonScoring, 0).off == ns);
    CHECK(MasksFor(kAll, 0).on == sc && MasksFor(kAll, 0).off == ns);
    CHECK(MasksFor(kInverted, 0).on == 0 && MasksFor(kInverted, 0).off == (ns | sc));
    // an item lifts exactly that skull's lock (the player's menu pick stands)
    CHECK(MasksFor(kAll, M(18)).on == (sc & ~E(0)) && MasksFor(kAll, M(18)).off == ns);   // Iron (MCC 18, engine 0): not forced on any more
    CHECK(MasksFor(kAll, M(8)).off == (ns & ~E(11)));                                       // Cowbell
    CHECK(MasksFor(kInverted, M(8) | M(18)).off == ((ns | sc) & ~E(11) & ~E(0)));
    CHECK(MasksFor(kInverted, ~0ull).off == 0 && MasksFor(kAll, ~0ull).on == 0);
    // items of other games' bits (MCC bit 0 Anger, 37 Acrophobia) change nothing
    CHECK(MasksFor(kAll, M(0) | M(37)).on == sc);
    // Apply: sets and clears our bits, leaves every other bit (engine 20 boom, Boots Off The Ground 40) alone
    const ForceMasks all = MasksFor(kAll, 0);
    const uint64_t menu = E(18) | E(20) | E(40) | E(9);
    CHECK(Apply(menu, all) == (sc | E(20) | E(40) | E(9)));
    CHECK(Apply(0, MasksFor(kOff, 0)) == 0 && Apply(menu, MasksFor(kOff, 0)) == menu);
    CHECK(Apply(~0ull, MasksFor(kInverted, 0)) == (~0ull & ~(ns | sc)));
    CHECK(PlausibleMask(0) && PlausibleMask((1ull << 41) - 1) && !PlausibleMask(1ull << 41) && !PlausibleMask(~0ull));
}

static OptsGate Campaign(bool pool = true) { return { true, 1, 1, pool, 3 }; }

static void TestDecide() {
    ReachSkulls s;
    uint64_t out = 0xDEAD;
    // not reported yet: nothing is written, whatever the options
    CHECK(Decide(s, true, Campaign(), true, 0, &out) == ForceStatus::NotReported && out == 0xDEAD);
    s.SetSeed(kAll, 1);
    CHECK(Decide(s, true, Campaign(), true, E(18), &out) == ForceStatus::Written);
    CHECK(out == Apply(E(18), MasksFor(kAll, 0)));
    // QA M1: the gate reads the options. Firefight options (a map outside the pool, game type 4 survival, a menu mode, campaign id 0) are never written,
    // whatever the globals of the PREVIOUS game said (they are not an input at all)
    out = 0xDEAD;
    CHECK(Decide(s, true, Campaign(false), true, 0, &out) == ForceStatus::NotAttempted && out == 0xDEAD);   // Lone Wolf / Credits / Noble Actual / Firefight map
    CHECK(Decide(s, true, { true, 1, 1, true, 4 }, true, 0, &out) == ForceStatus::NotAttempted);
    CHECK(Decide(s, true, { true, 4, 1, true, 3 }, true, 0, &out) == ForceStatus::NotAttempted);
    CHECK(Decide(s, true, { true, 1, 0, true, 3 }, true, 0, &out) == ForceStatus::NotAttempted);
    CHECK(Decide(s, true, { false, 1, 1, true, 3 }, true, 0, &out) == ForceStatus::NotAttempted);
    CHECK(out == 0xDEAD);
    // fail-safe: an unverified layout, an unreadable or implausible mask write nothing
    CHECK(Decide(s, false, Campaign(), true, 0, &out) == ForceStatus::LayoutUnverified && out == 0xDEAD);
    CHECK(Decide(s, true, Campaign(), false, 0, &out) == ForceStatus::Unreadable && out == 0xDEAD);
    CHECK(Decide(s, true, Campaign(), true, 1ull << 50, &out) == ForceStatus::Implausible && out == 0xDEAD);
    // the kill switch: off writes nothing, log only computes
    s.SetSwitch(kForceOff, 1);
    CHECK(Decide(s, true, Campaign(), true, 0, &out) == ForceStatus::NotAttempted && out == 0xDEAD);
    s.SetSwitch(kForceLogOnly, 1);
    CHECK(Decide(s, true, Campaign(), true, 0, &out) == ForceStatus::LogOnly && out == MasksFor(kAll, 0).on);
    // tier off: nothing
    out = 0xDEAD;
    s.SetSwitch(kForceOn, 1);
    s.SetSeed(kOff, 1);
    CHECK(Decide(s, true, Campaign(), true, E(18), &out) == ForceStatus::NotAttempted && out == 0xDEAD);
    // an item received in another game's session still counts here (the mask is per game, recorded any time)
    s.SetSeed(kInverted, 1);
    s.AddItem(18);
    CHECK(Decide(s, true, Campaign(), true, E(0) | E(18), &out) == ForceStatus::Written);
    CHECK((out & E(0)) != 0 && (out & E(18)) == 0);   // Iron kept (item), Bandana cleared (no item)
    CHECK(std::strcmp(ForceStatusName(ForceStatus::Implausible), "implausible") == 0);
}

static void TestFilterRunIndices() {
    // QA m1: a lock that did not write drops the skulls the tier locks off without their item; a written lock or an unlocked tier keeps everything
    int idx[kMaxRunIndices];
    auto fill = [&](int* o) { for (int i = 0; i < 14; i++) o[i] = i + 1; return 14; };
    int n = fill(idx);
    CHECK(FilterRunIndices(kNonScoring, 0, true, idx, n) == 14);                   // wrote: unchanged
    CHECK(FilterRunIndices(kOff, 0, false, idx, n) == 14);                         // tier off: nothing is locked
    n = fill(idx);
    const int nsLeft = FilterRunIndices(kNonScoring, 0, false, idx, n);            // the four 1.00x skulls dropped
    CHECK(nsLeft == 10);
    for (int i = 0; i < nsLeft; i++) CHECK(ByIndex(idx[i]) && ByIndex(idx[i])->scoring);
    n = fill(idx);
    CHECK(FilterRunIndices(kInverted, 0, false, idx, n) == 0);                     // inverted: all 14 are locked off
    n = fill(idx);
    const uint64_t bandana = 1ull << 2;                                            // item for MCC bit 2 (Bandana) lifts its lock
    const int inv = FilterRunIndices(kInverted, bandana, false, idx, n);
    CHECK(inv == 1 && idx[0] == 1 && ByIndex(1)->mccBit == 2);
    n = fill(idx);
    CHECK(FilterRunIndices(kAll, 0, false, idx, n) == 10);                         // all: the 1.00x four are off, scoring are forced ON (not dropped)
    int none[1] = { 0 };
    CHECK(FilterRunIndices(kInverted, 0, false, none, 0) == 0);
}

static void TestRunIndices() {
    int idx[kMaxRunIndices];
    // Iron (engine 0, index 9) and Cowbell (engine 11, index 5) on at the start; only Iron still on at the win: S & W = Iron
    CHECK(RunIndices(E(0) | E(11), E(0), idx) == 1 && idx[0] == 9);
    // a skull switched on mid-mission (W only, e.g. a timed skull trap) never counts; neither does one cleared before the win (S only)
    CHECK(RunIndices(0, E(0) | E(11), idx) == 0);
    CHECK(RunIndices(E(0) | E(11), 0, idx) == 0);
    // ascending index order, whatever the engine order
    const int n = RunIndices(E(13) | E(18) | E(1), E(13) | E(18) | E(1) | E(20), idx);   // IWHBYD (10), Bandana (1), Black Eye (2); engine 20 is not a pool skull
    CHECK(n == 3 && idx[0] == 1 && idx[1] == 2 && idx[2] == 10);
    // bits that are no pool skull (engine 9 assassin, 40 Boots Off The Ground) are ignored
    CHECK(RunIndices(E(9) | E(40), E(9) | E(40), idx) == 0);
    int all[kMaxRunIndices];
    uint64_t every = 0;
    for (const auto& r : kReachSkulls) every |= E(r.engine);
    CHECK(RunIndices(every, every, all) == 14 && all[0] == 1 && all[13] == 14);
}

static void TestWire() {
    int tier = -1, run = -1, force = -1, runs = -1;
    CHECK(ParseReachSkulls("REACH_SKULLS:2,1", &tier, &run) && tier == 2 && run == 1);
    CHECK(ParseReachSkulls(ReachSkullsMessage(3, 3).c_str(), &tier, &run) && tier == 3 && run == 3);
    for (const char* bad : { "REACH_SKULLS:", "REACH_SKULLS:4,1", "REACH_SKULLS:1,4", "REACH_SKULLS:1,1,", "REACH_SKULLS:1;1", "REACH_SKULLS:11,1", "REACH_SKULLS: 1,1", "REACH_SKULLZ:1,1", "" }) {
        tier = 7; run = 7;
        CHECK(!ParseReachSkulls(bad, &tier, &run) && tier == 7 && run == 7);
    }
    CHECK(ParseReachSkullSwitch("REACH_SKULL_SWITCH: 2,0", &force, &runs) && force == 2 && runs == 0);
    CHECK(ParseReachSkullSwitch(ReachSkullSwitchMessage(0, 1).c_str(), &force, &runs) && force == 0 && runs == 1);
    CHECK(!ParseReachSkullSwitch("REACH_SKULL_SWITCH: 3,0", &force, &runs) && !ParseReachSkullSwitch("REACH_SKULL_SWITCH: 1,2", &force, &runs) &&
          !ParseReachSkullSwitch("REACH_SKULL_SWITCH: 1", &force, &runs) && !ParseReachSkullSwitch("REACH_SKULL_SWITCH:1,1", &force, &runs));
    // haloap_config.txt: line 1 is the game directory; last line wins; a missing key gives the default, a present junk / out-of-range value the SAFE value (QA m2)
    bool junk = true;
    CHECK(ParseConfigInt("C:\\Games\\MCC\r\nreach_skull_force=0\r\n", kReachSkullForceKey, 1, 0, 2, 0, &junk) == 0 && !junk);
    CHECK(ParseConfigInt("C:\\Games\\MCC\nreach_skull_force = 2 \nobserve_logging=0\n", kReachSkullForceKey, 1, 0, 2, 0) == 2);
    CHECK(ParseConfigInt("dir\nreach_skull_force=0\nreach_skull_force=1\n", kReachSkullForceKey, 1, 0, 2, 0) == 1);
    for (const char* v : { "7", "x", "off", "0 # off", "", "01", "-1", "1.0" }) {
        junk = false;
        CHECK(ParseConfigInt(std::string("dir\nreach_skull_force=") + v + "\n", kReachSkullForceKey, 1, 0, 2, 0, &junk) == 0 && junk);
    }
    junk = true;
    CHECK(ParseConfigInt("dir\nreach_skull_force=x\nreach_skull_force=2\n", kReachSkullForceKey, 1, 0, 2, 0, &junk) == 2 && !junk);   // the last line wins, junk cleared
    CHECK(ParseConfigInt("reach_skull_force=0\n", kReachSkullForceKey, 1, 0, 2, 0) == 1);   // line 1 is never a setting
    CHECK(ParseConfigInt("dir\nobserve_logging=0\n", kReachSkullForceKey, 1, 0, 2, 0, &junk) == 1 && !junk);   // missing key: the default
    CHECK(ParseConfigInt("dir\nreach_skull_runchecks=0\n", kReachSkullRunKey, 1, 0, 1, 0) == 0 && ParseConfigInt("", kReachSkullRunKey, 1, 0, 1, 0) == 1);
    CHECK(ParseConfigInt("dir\nreach_skull_runchecks=2\n", kReachSkullRunKey, 1, 0, 1, 0) == 0);
    // run line round trip (the DLL builds it on the stack, the launcher parses it)
    char buf[96];
    const int idx[] = { 1, 9, 14 };
    CHECK(ReachSkullRunLine(buf, sizeof(buf), "m10", idx, 3) && std::strcmp(buf, "REACH_SKULL_RUN:m10:1,9,14") == 0);
    ReachSkullRun r;
    CHECK(ParseReachSkullRun(buf, &r) && r.code == "m10" && r.indices == (std::vector<int>{ 1, 9, 14 }));
    CHECK(ParseReachSkullRun("REACH_SKULL_RUN:m70_bonus:5", &r) && r.code == "m70_bonus" && r.indices.size() == 1 && r.indices[0] == 5);
    for (const char* bad : { "REACH_SKULL_RUN:", "REACH_SKULL_RUN:m10", "REACH_SKULL_RUN:m10:", "REACH_SKULL_RUN:m10:0", "REACH_SKULL_RUN:m10:15", "REACH_SKULL_RUN::3",
                             "REACH_SKULL_RUN:M10:3", "REACH_SKULL_RUN:m10:3,", "REACH_SKULL_RUN:m10:,3", "REACH_SKULL_RUN:m10:3x", "REACH_SKULL_RUN:m10:100",
                             "REACH_SKULL_RUN:m10:1,2,3,4,5,6,7,8,9,10,11,12,13,14,1", "REACH_SKULL_RUN:averyveryverylongcode:3", "X" }) {
        CHECK(!ParseReachSkullRun(bad, &r));
    }
    CHECK(!ReachSkullRunLine(buf, 10, "m10", idx, 3) && !ReachSkullRunLine(buf, sizeof(buf), "m10", idx, 0) && !ReachSkullRunLine(buf, sizeof(buf), nullptr, idx, 3));
}

int main() {
    TestTable();
    TestItems();
    TestMasks();
    TestDecide();
    TestRunIndices();
    TestFilterRunIndices();
    TestWire();
    if (g_failures) { std::printf("test_reach_skull: %d of %d checks FAILED\n", g_failures, g_checks); return 1; }
    std::printf("test_reach_skull: %d checks OK\n", g_checks);
    return 0;
}
