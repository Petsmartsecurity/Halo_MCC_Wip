// Plain C++ tests for the gen3 kill rules (hooks/gen3_kill_logic.h, 8.H3.K, ADR-010) and the generated Halo 3 hostility table. No framework.
#include "hooks/gen3_kill_logic.h"
#include "shared/h3_hostile.h"
#include "shared/h3_map.h"
#include "shared/reach_hostile.h"
#include "shared/reach_map.h"
#include "shared/ai_event_format.h"

#include <cstdio>
#include <initializer_list>
#include <cstring>

using namespace haloap;
using namespace haloap::gen3kill;

static int g_checks = 0;
static int g_failures = 0;
#define CHECK(cond) do { ++g_checks; if (!(cond)) { ++g_failures; \
    std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); } } while (0)

static const uint16_t kChars[] = { 100, 200, 65535 };
static const Gen3HostileRow kRow = { 3010, 0x00D0 /* teams 4, 6, 7 */, kChars, 3 };

static Actor Good() {
    Actor a;
    a.ok = true; a.saltOk = true; a.unit = 0x1234; a.squad = 0xABCD0007u; a.team = 7;
    a.ch = 0xBEEF0000u | 200;   // the upper half of the tag handle is ignored: tag index 200 is in the row
    return a;
}

static void TestDecide() {
    CHECK(Decide(&kRow, Good(), true, 0) == Why::Count);
    CHECK(Decide(&kRow, Good(), false, 0xFF) == Why::Count);           // an erase ignores the kill flags, like CE
    CHECK(Decide(nullptr, Good(), true, 0) == Why::NoRow);
    Actor a = Good(); a.ok = false;
    CHECK(Decide(&kRow, a, true, 0) == Why::Unreadable);
    a = Good(); a.saltOk = false;
    CHECK(Decide(&kRow, a, true, 0) == Why::Unreadable);                // a bad salt is never counted
    for (int team : { -1, 16, 99, -32768 }) { a = Good(); a.team = team; CHECK(Decide(&kRow, a, true, 0) == Why::TeamUnknown); }
    for (int team : { 0, 1, 2, 3, 5, 8, 15 }) { a = Good(); a.team = team; CHECK(Decide(&kRow, a, true, 0) == Why::TeamNotHostile); }
    for (int team : { 4, 6, 7 }) { a = Good(); a.team = team; CHECK(Decide(&kRow, a, true, 0) == Why::Count); }
    a = Good(); a.ch = 0x00010000u | 201;
    CHECK(Decide(&kRow, a, true, 0) == Why::CharNotHostile);            // right team, character not placed by a hostile squad
    a = Good(); a.ch = 65535;
    CHECK(Decide(&kRow, a, true, 0) == Why::Count);                     // the whole 16 bits are compared
    CHECK(Decide(&kRow, Good(), true, 0x20) == Why::Scripted);          // scripted unit_kill
    CHECK(Decide(&kRow, Good(), true, 0xFF) == Why::FlagsUnreadable);   // unreadable flags: never default to counting
    const Gen3HostileRow empty = { 3010, 0xFFFF, nullptr, 0 };
    CHECK(Decide(&empty, Good(), true, 0) == Why::CharNotHostile);      // no character list: nothing counts
    CHECK(std::strcmp(WhyName(Why::Count), "count") == 0 && std::strcmp(WhyName(Why::FlagsUnreadable), "flags") == 0);
    CHECK(std::strcmp(WhyName(Why::NotSent), "not_sent") == 0);   // QA m3: a failed pipe send has its own reason
}

static void TestRows() {
    CHECK(FindRow(kH3Hostile, sizeof(kH3Hostile) / sizeof(kH3Hostile[0]), 3010) != nullptr);
    CHECK(FindRow(kH3Hostile, sizeof(kH3Hostile) / sizeof(kH3Hostile[0]), 3005) == nullptr);   // Arrival: no hostile AI
    CHECK(FindRow(kH3Hostile, sizeof(kH3Hostile) / sizeof(kH3Hostile[0]), 3130) == nullptr);   // Epilogue
    CHECK(FindRow(kH3Hostile, sizeof(kH3Hostile) / sizeof(kH3Hostile[0]), -1) == nullptr);
    CHECK(FindRow(nullptr, 3, 3010) == nullptr);
    // every row is a campaign mission of shared/h3_map.h, never a cutscene; team 0 (default), 1 (player), 2 (human) are never hostile
    for (const Gen3HostileRow& r : kH3Hostile) {
        bool found = false;
        for (const Gen3MissionRow& m : kH3Missions) if (m.mapId == r.mapId) { found = !m.cutscene; }
        CHECK(found);
        CHECK((r.teamMask & 0x0007u) == 0 && r.teamMask != 0 && r.nChars > 0 && r.chars != nullptr);
    }
    // Sierra 117: prophet (7) and flood (4) hostile, covenant (3: the Arbiter's side) not; Tsavo Highway: covenant hostile
    const Gen3HostileRow* jungle = FindRow(kH3Hostile, sizeof(kH3Hostile) / sizeof(kH3Hostile[0]), 3010);
    CHECK(jungle && (jungle->teamMask >> 7 & 1) && (jungle->teamMask >> 4 & 1) && !(jungle->teamMask >> 3 & 1));
    const Gen3HostileRow* tsavo = FindRow(kH3Hostile, sizeof(kH3Hostile) / sizeof(kH3Hostile[0]), 3030);
    CHECK(tsavo && (tsavo->teamMask >> 3 & 1));
}

static void TestLine() {
    char buf[256];
    Actor a = Good();
    int n = FormatLine(buf, sizeof(buf), true, 3, 0xE1A40021u, a, 77);
    CHECK(n > 0 && n < static_cast<int>(sizeof(buf)));
    CHECK(std::strcmp(buf, "KILL: game=3 ah=0xe1a40021 unit=0x00001234 enc=-1 sq=7 pl=-1 var=0xbeef00c8 fl=0x07 ekf=0x00 living=-1 total=-1 el=-1 et=-1 tid=77") == 0);   // the low 16 bits of 0xABCD0007
    n = FormatLine(buf, sizeof(buf), false, 3, 5, a, 1);
    CHECK(n > 0 && std::strncmp(buf, "ERASE: game=3 ah=0x00000005", 27) == 0);
    a.squad = kNoHandle;
    FormatLine(buf, sizeof(buf), true, 3, 5, a, 1);
    CHECK(std::strstr(buf, " sq=-1 ") != nullptr);
    CHECK(FormatLine(buf, 20, true, 3, 5, a, 1) >= 20);   // truncation is detectable: the caller sends nothing
    // the shared format string and this helper agree (the launcher's ParseAiEvent reads kAiEventFormatGame)
    char viaFormat[256];
    std::snprintf(viaFormat, sizeof(viaFormat), kAiEventFormatGame, "KILL", 3, 0xE1A40021u, 0x1234u, -1, 7, -1, 0xBEEF00C8u, 7u, 0u, -1, -1, -1, -1, 77ul);
    char viaHelper[256];
    FormatLine(viaHelper, sizeof(viaHelper), true, 3, 0xE1A40021u, Good(), 77);
    CHECK(std::strcmp(viaFormat, viaHelper) == 0);
}

// ---- the Reach squad rule (8.REACH.K, ADR-010 Reach amendment) ----
static const uint16_t kSquads[] = { 5, 70, 65535 };
static const Gen3HostileRow kSqRow = { 5010, 0, nullptr, 0, kSquads, 3 };

static Actor ReachActor(uint32_t squadHandle) {
    Actor a;
    a.ok = true; a.saltOk = true; a.unit = 0xE302008Eu; a.squad = squadHandle;   // Reach: no readable team / character: team stays -1, ch 0
    return a;
}

static void TestSquadRule() {
    CHECK(Decide(&kSqRow, ReachActor(0x1000005u), true, 0) == Why::Count);         // squad 5 (the handle's high half is ignored)
    CHECK(Decide(&kSqRow, ReachActor(0xABCD0046u), true, 0) == Why::Count);        // 0x46 = 70
    CHECK(Decide(&kSqRow, ReachActor(0x0001FFFFu), true, 0) == Why::Count);        // the whole 16 bits are compared (65535)
    CHECK(Decide(&kSqRow, ReachActor(0x0000006u), true, 0) == Why::SquadNotHostile);   // a friendly / other squad
    CHECK(Decide(&kSqRow, ReachActor(0x0000000u), true, 0) == Why::SquadNotHostile);   // squad 0 is a real index, not "none"
    CHECK(Decide(&kSqRow, ReachActor(kNoHandle), true, 0) == Why::SquadUnknown);       // no squad (-1): never counted
    CHECK(Decide(&kSqRow, ReachActor(5), false, 0xFF) == Why::Count);                  // an erase ignores the kill flags
    CHECK(Decide(&kSqRow, ReachActor(5), true, 0x20) == Why::Scripted && Decide(&kSqRow, ReachActor(5), true, 0xFF) == Why::FlagsUnreadable);
    Actor a = ReachActor(5); a.ok = false;
    CHECK(Decide(&kSqRow, a, true, 0) == Why::Unreadable);
    a = ReachActor(5); a.saltOk = false;
    CHECK(Decide(&kSqRow, a, true, 0) == Why::Unreadable);                              // a bad salt is never counted, whatever the squad says
    CHECK(Decide(nullptr, ReachActor(5), true, 0) == Why::NoRow);
    a = ReachActor(5); a.team = 7; a.ch = 200;
    CHECK(Decide(&kSqRow, a, true, 0) == Why::Count);                                   // team / character are not read by the squad rule
    const Gen3HostileRow none = { 5010, 0, nullptr, 0, nullptr, 0 };                   // no squads and no teams: the H3 rule runs and nothing counts
    CHECK(Decide(&none, ReachActor(5), true, 0) == Why::TeamUnknown);
    CHECK(std::strcmp(WhyName(Why::SquadNotHostile), "squad") == 0 && std::strcmp(WhyName(Why::SquadUnknown), "squadunk") == 0);
    CHECK(SquadInRow(kSqRow, 70) && !SquadInRow(kSqRow, 71) && !SquadInRow(none, 5));
    // the line the DLL sends for a Reach kill: game 6, no team (fl 0xff = unknown), no character (var 0)
    char buf[256];
    const int n = FormatLine(buf, sizeof(buf), true, 6, 0xE3630002u, ReachActor(0xE3000046u), 15556);
    CHECK(n > 0 && n < static_cast<int>(sizeof(buf)));
    CHECK(std::strcmp(buf, "KILL: game=6 ah=0xe3630002 unit=0xe302008e enc=-1 sq=70 pl=-1 var=0x00000000 fl=0xff ekf=0x00 living=-1 total=-1 el=-1 et=-1 tid=15556") == 0);
}

static void TestReachRows() {
    const size_t n = sizeof(kReachHostile) / sizeof(kReachHostile[0]);
    int cnt = 0;
    for (const Gen3HostileRow& r : kReachHostile) { (void)r; ++cnt; }
    CHECK(cnt == 9);   // the nine pool missions; Noble Actual, Credits and Lone Wolf (5080) have no row
    for (int map : { 5005, 5075, 5080, 5000, -1 }) CHECK(FindRow(kReachHostile, n, map) == nullptr);
    for (const Gen3HostileRow& r : kReachHostile) {
        bool pool = false;
        for (const Gen3MissionRow& m : kReachMissions) if (m.mapId == r.mapId) pool = !m.cutscene;
        CHECK(pool);   // a row is always a pool mission (never an always-open one)
        CHECK(r.squads != nullptr && r.nSquads > 0 && r.teamMask == 0 && r.chars == nullptr && r.nChars == 0);
        for (int i = 1; i < r.nSquads; i++) CHECK(r.squads[i - 1] < r.squads[i]);   // sorted and unique
    }
    CHECK(FindRow(kReachHostile, n, 5030) != nullptr && FindRow(kReachHostile, n, 5030)->nSquads > 100);   // Nightfall
    // Nightfall real telemetry (12-06): squad 0x3e (sq_cov_ovr_high_elites0), 0xa, 0xb, 0xc, 0x3f, 0x8c are hostile; 0x?? friendlies / other are not
    const Gen3HostileRow* m30 = FindRow(kReachHostile, n, 5030);
    for (uint32_t sq : { 0x3eu, 0xau, 0xbu, 0xcu, 0x3fu, 0x8cu, 0x70u }) CHECK(SquadInRow(*m30, sq));
    // the converse (12-05 + 12-06 telemetry): friendly sq_unsc_pmp_militia* (98, 115) and wildlife sq_amb_pmp_moas0 (126) are NOT hostile
    for (uint32_t sq : { 98u, 115u, 126u }) CHECK(!SquadInRow(*m30, sq));
}

static void TestSkipLog() {
    CHECK(SkipLogDue(1) && SkipLogDue(kSkipLogFirst) && !SkipLogDue(kSkipLogFirst + 1) && SkipLogDue(kSkipLogFirst + kSkipLogEvery - kSkipLogFirst % kSkipLogEvery));
}

int main() {
    TestDecide();
    TestRows();
    TestLine();
    TestSquadRule();
    TestReachRows();
    TestSkipLog();
    std::printf("%d checks, %d failures\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}
