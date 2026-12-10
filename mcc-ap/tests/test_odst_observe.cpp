// Plain C++ tests for the pure logic of the Halo 3: ODST observe hooks (hooks/odst_observe_logic.h). No framework; exit code != 0 on failure.
#define NOMINMAX
#include "hooks/odst_observe_logic.h"

#include <cstdio>
#include <cstring>

using namespace haloap;

static int g_checks = 0;
static int g_failures = 0;
#define CHECK(cond) do { ++g_checks; if (!(cond)) { ++g_failures; \
    std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); } } while (0)

static void TestMsg() {
    odst::Msg m("level_advance", 3, 99);
    m.Add("id=%x map=%d", 0x529, 6100);
    CHECK(std::strcmp(m.Finish(), "ODST: ev=level_advance n=3 tid=99 id=529 map=6100") == 0);
}

static void TestSurvivalGate() {
    CHECK(odst::IsCampaignRun(0));
    CHECK(!odst::IsCampaignRun(1));   // Firefight: mode 1 with the survival flag
    CHECK(!odst::IsCampaignRun(-1));  // unreadable is not campaign
}

static void TestAdvance() {
    // first call of a load, campaign: counts
    odst::AdvanceInfo a = odst::DecideAdvance(0, 0, 6100, 0x529);
    CHECK(a.n == 1 && a.once && !a.hub);
    // second call of the same load never counts again
    a = odst::DecideAdvance(1, 0, 6100, 0x529);
    CHECK(a.n == 2 && !a.once);
    // Firefight and unreadable never count
    CHECK(!odst::DecideAdvance(0, 1, 6100, 0x529).once);
    CHECK(!odst::DecideAdvance(0, -1, 6100, 0x529).once);
    // Mombasa Streets Complete = id 0x4f4 inside h100 only
    CHECK(odst::DecideAdvance(0, 0, 5000, 0x4F4).hub);
    CHECK(!odst::DecideAdvance(0, 0, 5000, 0x4F5).hub);
    CHECK(!odst::DecideAdvance(0, 0, 6100, 0x4F4).hub);
}

static void TestIds() {
    CHECK(odst::IsBeaconId(0x4ED) && odst::IsBeaconId(0x4F2) && !odst::IsBeaconId(0x4EC) && !odst::IsBeaconId(0x4F3));
    CHECK(odst::IsTerminalId(0x4FD) && odst::IsTerminalId(0x51A) && !odst::IsTerminalId(0x4FC) && !odst::IsTerminalId(0x51B));
}

static void TestGp() {
    CHECK(odst::ClassifyGp(10, 10) == odst::GpSrc::Script);
    CHECK(odst::ClassifyGp(11, 10) == odst::GpSrc::Other);
    CHECK(odst::ClassifyGp(0, 0) == odst::GpSrc::Other);  // unverified link: never claimed as a script set
    CHECK(std::strcmp(odst::GpSrcName(odst::GpSrc::Script), "script") == 0);
    // val 0 never logged; script sets always; other callers thinned
    CHECK(!odst::GpLogDue(odst::GpSrc::Script, 0, 1));
    CHECK(odst::GpLogDue(odst::GpSrc::Script, 1, 100000));
    CHECK(odst::GpLogDue(odst::GpSrc::Other, 1, 1) && odst::GpLogDue(odst::GpSrc::Other, 1, odst::kGpOtherFirst));
    CHECK(!odst::GpLogDue(odst::GpSrc::Other, 1, odst::kGpOtherFirst + 1));
    CHECK(odst::GpLogDue(odst::GpSrc::Other, 1, odst::kGpOtherEvery * 2));
    CHECK(!odst::GpLogDue(odst::GpSrc::Other, 0, 1));
}

static void TestSegment() {
    char out[64];
    CHECK(odst::SanitizeSegment("h100_post_sc100", out, sizeof(out)) == 15 && std::strcmp(out, "h100_post_sc100") == 0);
    CHECK(odst::SanitizeSegment("a b\x01", out, sizeof(out)) == 4 && std::strcmp(out, "a_b_") == 0);
    CHECK(odst::SanitizeSegment(nullptr, out, sizeof(out)) == 0 && out[0] == 0);
    char longs[100];
    std::memset(longs, 'x', sizeof(longs) - 1);
    longs[sizeof(longs) - 1] = 0;
    CHECK(odst::SanitizeSegment(longs, out, sizeof(out)) == odst::kSegmentChars);  // bounded to 40
    char small[4];
    CHECK(odst::SanitizeSegment("abcdef", small, sizeof(small)) == 3);             // cap respected
}

static void TestStoreWords() {
    uint32_t w[odst::kGpStoreDwords] = {};
    char out[160];
    CHECK(odst::FormatStoreWords(w, odst::kGpStoreDwords, 12, out, sizeof(out)) == 0 && std::strcmp(out, "-") == 0);
    w[0] = 0x80000001u; w[5] = 0xAB;
    CHECK(odst::FormatStoreWords(w, odst::kGpStoreDwords, 12, out, sizeof(out)) == 2 && std::strcmp(out, "0:80000001,5:ab") == 0);
    for (size_t i = 0; i < odst::kGpStoreDwords; i++) w[i] = 1;
    CHECK(odst::FormatStoreWords(w, odst::kGpStoreDwords, 3, out, sizeof(out)) == 32 && std::strcmp(out, "0:1,1:1,2:1") == 0);  // bounded, total still counted
    char tiny[6];
    odst::FormatStoreWords(w, odst::kGpStoreDwords, 12, tiny, sizeof(tiny));
    CHECK(std::strlen(tiny) < sizeof(tiny));
}

static void TestRaw() {
    uint32_t w[odst::kActorRawDwords] = { 1, 0xFFFFFFFFu, 0, 0x10, 0, 0, 0, 0xAB };
    char out[96];
    odst::FormatRaw(w, odst::kActorRawDwords, out, sizeof(out));
    CHECK(std::strcmp(out, "1,ffffffff,0,10,0,0,0,ab") == 0);
    char tiny[5];
    odst::FormatRaw(w, odst::kActorRawDwords, tiny, sizeof(tiny));
    CHECK(std::strlen(tiny) < sizeof(tiny));
}

static void TestSharedH3Helpers() {
    // the ODST set rides on the H3 logic: spot-check that the shared names behave the same
    CHECK(odst::ClassifyStart(0x100, 0x100, 0x200) == odst::StartKind::Load);
    CHECK(odst::ClassifyChangeSrc(1, 1, 2, 3) == odst::ChangeSrc::Queue);
    CHECK(odst::ClassifyDeath(10, 10, 20) == odst::DeathKind::Kill && odst::ClassifyDeath(0, 0, 0) == odst::DeathKind::Unknown);
    CHECK(odst::DecideWon(0, 0, 4).first && !odst::DecideWon(1, 4, 4).log);
    CHECK(odst::IsQuit(true, 1) && odst::IsQuit(false, 3) && !odst::IsQuit(false, 1));
}

static void TestSendPredicates() {
    using odst::HubGoal;
    // arm (D9): pool row, first call, seed on
    CHECK(odst::ArmAfterWin(true, true, true) && !odst::ArmAfterWin(false, true, true) && !odst::ArmAfterWin(true, false, true) && !odst::ArmAfterWin(true, true, false));
    // hub goal: every condition needed; the pool gate decides Send vs Premature
    CHECK(odst::DecideHubGoal(true, true, true, false, true, true, true, true) == HubGoal::Send);
    CHECK(odst::DecideHubGoal(true, true, true, false, true, true, true, false) == HubGoal::Premature);   // 7 of 8 done: no goal
    CHECK(odst::DecideHubGoal(false, true, true, false, true, true, true, true) == HubGoal::No);          // not the hub exit id
    CHECK(odst::DecideHubGoal(true, false, true, false, true, true, true, true) == HubGoal::No);          // not the first call / Firefight
    CHECK(odst::DecideHubGoal(true, true, false, false, true, true, true, true) == HubGoal::No);          // seed off
    CHECK(odst::DecideHubGoal(true, true, true, true, true, true, true, true) == HubGoal::No);            // locked load
    CHECK(odst::DecideHubGoal(true, true, true, false, false, true, true, true) == HubGoal::No);          // not the hub row
    CHECK(odst::DecideHubGoal(true, true, true, false, true, false, true, true) == HubGoal::No);          // MISSION_LOAD never sent
    CHECK(odst::DecideHubGoal(true, true, true, false, true, true, false, true) == HubGoal::No);          // the hub is not this seed's final
    // beacon: hub only, readable globals, campaign (surv 0), seed on, unlocked load that sent its load, flashback allowed
    CHECK(odst::BeaconSendDue(true, odst::kHubMap, true, 0, true, false, true, true));
    CHECK(!odst::BeaconSendDue(false, odst::kHubMap, true, 0, true, false, true, true));   // unknown beacon id
    CHECK(!odst::BeaconSendDue(true, 6100, true, 0, true, false, true, true));            // not the hub
    CHECK(!odst::BeaconSendDue(true, odst::kHubMap, false, 0, true, false, true, true));  // globals unreadable
    CHECK(!odst::BeaconSendDue(true, odst::kHubMap, true, 1, true, false, true, true));   // Firefight
    CHECK(!odst::BeaconSendDue(true, odst::kHubMap, true, -1, true, false, true, true));
    CHECK(!odst::BeaconSendDue(true, odst::kHubMap, true, 0, false, false, true, true));  // seed off
    CHECK(!odst::BeaconSendDue(true, odst::kHubMap, true, 0, true, true, true, true));    // suppressed (locked load)
    CHECK(!odst::BeaconSendDue(true, odst::kHubMap, true, 0, true, false, false, true));  // MISSION_LOAD not sent
    CHECK(!odst::BeaconSendDue(true, odst::kHubMap, true, 0, true, false, true, false));  // flashback locked
}

int main() {
    TestMsg();
    TestSurvivalGate();
    TestAdvance();
    TestIds();
    TestGp();
    TestSegment();
    TestStoreWords();
    TestRaw();
    TestSharedH3Helpers();
    TestSendPredicates();
    std::printf("test_odst_observe: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}
