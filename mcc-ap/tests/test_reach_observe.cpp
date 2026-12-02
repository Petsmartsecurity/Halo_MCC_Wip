// Plain C++ tests for the pure logic of the Halo: Reach observe hooks (hooks/reach_observe_logic.h). No framework; exit code != 0 on failure.
#define NOMINMAX
#include "hooks/reach_observe_logic.h"

#include <cstdio>
#include <cstring>

using namespace haloap;

static int g_checks = 0;
static int g_failures = 0;
#define CHECK(cond) do { ++g_checks; if (!(cond)) { ++g_failures; \
    std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); } } while (0)

static void TestMsg() {
    reach::Msg m("won", 3, 99);
    m.Add("first=%d src=%s", 1, "script");
    CHECK(std::strcmp(m.Finish(), "REACH: ev=won n=3 tid=99 first=1 src=script") == 0);
}

static void TestMapSet() {
    // the 12 campaign ids (data/reach/missions.json legacy_map_id); Firefight maps (7000+, 7500, 10080) are not in it
    const int ids[] = { 5005, 5010, 5020, 5030, 5035, 5045, 5050, 5052, 5060, 5070, 5075, 5080 };
    for (int id : ids) CHECK(reach::IsCampaignMapId(id));
    static_assert(sizeof(reach::kCampaignMaps) / sizeof(int) == 12, "12 campaign maps");
    CHECK(!reach::IsCampaignMapId(7000) && !reach::IsCampaignMapId(7110) && !reach::IsCampaignMapId(7500) && !reach::IsCampaignMapId(10080));
    CHECK(!reach::IsCampaignMapId(-1) && !reach::IsCampaignMapId(0) && !reach::IsCampaignMapId(5011));
}

static void TestFirefightGate() {
    // campaign: both map ids in the set, gtype 3, mode 1
    CHECK(reach::DecideGate(5010, 5010, 3, 1).ok());
    // a Firefight map fails the primary gate even when gtype says 3 (the type value 4 = survival is only H)
    CHECK(!reach::DecideGate(7000, 7000, 3, 1).ok());
    CHECK(!reach::DecideGate(7110, 7110, 3, 1).map);
    // one of the two map sources disagreeing or unreadable fails
    CHECK(!reach::DecideGate(5010, 7000, 3, 1).ok());
    CHECK(!reach::DecideGate(5010, -1, 3, 1).ok());
    CHECK(!reach::DecideGate(-1, 5010, 3, 1).ok());
    // secondary gate: ==3, never "!= 4"
    CHECK(!reach::DecideGate(5010, 5010, 4, 1).ok() && !reach::DecideGate(5010, 5010, 4, 1).gtype);
    CHECK(!reach::DecideGate(5010, 5010, 2, 1).ok());   // multiplayer type values
    CHECK(!reach::DecideGate(5010, 5010, -1, 1).ok());  // unreadable is not campaign
    CHECK(!reach::DecideGate(5010, 5010, 3, 4).ok());   // menu mode
    CHECK(!reach::DecideGate(5010, 5010, 3, 2).mode);
}

static void TestWonSource() {
    const uintptr_t base = uintptr_t(0x7ff600000000ull), scriptRet = base + 0x1B0851;
    CHECK(reach::ClassifyWonSrc(scriptRet, scriptRet, base) == reach::WonSrc::Script);
    CHECK(reach::ClassifyWonSrc(base + 0x355F1, scriptRet, base) == reach::WonSrc::ForcedEnd);
    CHECK(reach::ClassifyWonSrc(base + 0x18D128, scriptRet, base) == reach::WonSrc::NetSync);
    CHECK(reach::ClassifyWonSrc(base + 0x3A4097, scriptRet, base) == reach::WonSrc::Packet);
    CHECK(reach::ClassifyWonSrc(base + 0x7BAD0, scriptRet, base) == reach::WonSrc::Ending);
    CHECK(reach::ClassifyWonSrc(base + 0x1234, scriptRet, base) == reach::WonSrc::Other);
    // an unverified script link (0) never claims a script source, even for return address 0
    CHECK(reach::ClassifyWonSrc(0, 0, base) == reach::WonSrc::Other);
    CHECK(reach::ClassifyWonSrc(base + 0x1B0851, 0, base) == reach::WonSrc::Other);
    CHECK(reach::ClassifyWonSrc(base + 0x355F1, scriptRet, 0) == reach::WonSrc::Other);  // no base: labels unavailable
    CHECK(std::strcmp(reach::WonSrcName(reach::WonSrc::Script), "script") == 0 && std::strcmp(reach::WonSrcName(reach::WonSrc::ForcedEnd), "forced") == 0);
}

static void TestCompletion() {
    const reach::RunGate camp = reach::DecideGate(5010, 5010, 3, 1);
    const reach::RunGate ff = reach::DecideGate(7000, 7000, 4, 1);
    // the one completion: first call, script path, campaign gate
    CHECK(reach::DecideCompletion(0, reach::WonSrc::Script, camp).counts);
    // never from the forced game-end handler (win time 0), the net sync, the packet handler or the MP ending (QA R1 M1)
    CHECK(!reach::DecideCompletion(0, reach::WonSrc::ForcedEnd, camp).counts);
    CHECK(!reach::DecideCompletion(0, reach::WonSrc::NetSync, camp).counts);
    CHECK(!reach::DecideCompletion(0, reach::WonSrc::Packet, camp).counts);
    CHECK(!reach::DecideCompletion(0, reach::WonSrc::Ending, camp).counts);
    CHECK(!reach::DecideCompletion(0, reach::WonSrc::Other, camp).counts);
    // a second call (the won byte already set) or an unreadable byte never counts
    CHECK(!reach::DecideCompletion(1, reach::WonSrc::Script, camp).counts && !reach::DecideCompletion(1, reach::WonSrc::Script, camp).first);
    CHECK(!reach::DecideCompletion(-1, reach::WonSrc::Script, camp).counts);
    // Firefight never counts, even from the script path
    CHECK(!reach::DecideCompletion(0, reach::WonSrc::Script, ff).counts && reach::DecideCompletion(0, reach::WonSrc::Script, ff).first);
}

static void TestChapterDedupe() {
    // changed to a non-zero id only
    CHECK(reach::ChapterChanged(true, 0, true, 0xDD60));
    CHECK(!reach::ChapterChanged(true, 0xDD60, true, 0xDD60));  // unresolved pass: store stale
    CHECK(!reach::ChapterChanged(true, 0xDD60, true, 0));       // the second pass passes id 0: store ends at 0
    CHECK(!reach::ChapterChanged(false, 0, true, 5) && !reach::ChapterChanged(true, 0, false, 5));
    reach::ChapterSet s;
    CHECK(s.Insert(5010, 0xDD60));        // first sighting in this load
    CHECK(!s.Insert(5010, 0xDD60));       // repeat after a revert / restart in the same load
    CHECK(s.Insert(5010, 0xDD61));        // another chapter
    CHECK(s.Insert(5020, 0xDD60));        // same id on another map
    CHECK(s.Count() == 3);
    s.Clear();                            // a fresh load
    CHECK(s.Count() == 0 && s.Insert(5010, 0xDD60));
    // sid 0 and map 0 still make a valid (non-empty) key
    reach::ChapterSet z;
    CHECK(z.Insert(0, 0) && !z.Insert(0, 0));
    // a full set never hides a chapter
    reach::ChapterSet f;
    for (uint32_t i = 0; i < reach::ChapterSet::kCap; i++) CHECK(f.Insert(5010, 100 + i));
    CHECK(f.Insert(5010, 9999) && f.Insert(5010, 9999));
}

static void TestQuitAndFormat() {
    CHECK(reach::IsQuit(true, 1) && reach::IsQuit(false, 4) && !reach::IsQuit(false, 1) && !reach::IsQuit(false, 3));
    char b[12];
    reach::FormatU32(true, 0xDD60, b, sizeof(b));
    CHECK(std::strcmp(b, "dd60") == 0);
    reach::FormatU32(false, 5, b, sizeof(b));
    CHECK(std::strcmp(b, "-") == 0);
    char tiny[3];
    reach::FormatU32(true, 0xFFFFFFFFu, tiny, sizeof(tiny));
    CHECK(std::strlen(tiny) < sizeof(tiny));
}

static void TestSharedHelpers() {
    // the Reach set rides on the H3 / ODST logic: spot-check the shared names behave the same
    CHECK(reach::ClassifyStart(0x100, 0x100, 0x200) == reach::StartKind::Load);
    CHECK(reach::ClassifyChangeSrc(1, 1, 2, 3) == reach::ChangeSrc::Queue);
    CHECK(reach::ClassifyDeath(10, 10, 20) == reach::DeathKind::Kill && reach::ClassifyDeath(0, 0, 0) == reach::DeathKind::Unknown);
    CHECK(reach::DecideWon(0, 0, 4).first && !reach::DecideWon(1, 4, 4).log);
    char out[64];
    CHECK(reach::SanitizeSegment("m10_start", out, sizeof(out)) == 9 && std::strcmp(out, "m10_start") == 0);
    uint32_t w[reach::kActorRawDwords] = { 1, 0xFFFFFFFFu, 0, 0x10, 0, 0, 0, 0xAB };
    char raw[96];
    reach::FormatRaw(w, reach::kActorRawDwords, raw, sizeof(raw));
    CHECK(std::strcmp(raw, "1,ffffffff,0,10,0,0,0,ab") == 0);
    // the DataElement stride check at Reach's 0xD00: salt = handle >> 16, index capped
    static uint8_t arr[0xD00 * 3] = {};
    arr[0xD00] = 0x34; arr[0xD01] = 0x12;
    bool salt = false;
    const uint8_t* e = reach::DataElement(arr, 0x12340001u, 0xD00, &salt);
    CHECK(e == arr + 0xD00 && salt);
    CHECK(reach::DataElement(arr, 0x1234FFFFu, 0xD00, &salt) == nullptr);
}

int main() {
    TestMsg();
    TestMapSet();
    TestFirefightGate();
    TestWonSource();
    TestCompletion();
    TestChapterDedupe();
    TestQuitAndFormat();
    TestSharedHelpers();
    std::printf("test_reach_observe: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}
