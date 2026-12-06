// Plain C++ tests for the launcher's DeathLink policy (ADR-008): send/receive verdicts, own-echo filter, 3 s gap, cause text.
#include "deathlink_policy.h"

#include <cstdio>
#include <string>

using namespace haloap;

static int g_checks = 0;
static int g_failures = 0;
#define CHECK(cond) do { ++g_checks; if (!(cond)) { ++g_failures; \
    std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); } } while (0)

static BounceInfo Foreign(double time, const char* id = "ffffffffffffffff") {
    BounceInfo b;
    b.hasDeathLinkTag = true;
    b.timeIsNumber = true;
    b.time = time;
    b.source = "Friend";
    b.cause = "Friend died";
    b.haloapId = id;
    return b;
}

static void TestSend() {
    DeathlinkPolicy p("00000000000000aa");
    CHECK(p.OnDeathReport(false, true, 100.0) == SendVerdict::Off);           // option off: nothing, and no cooldown started
    CHECK(p.OnDeathReport(true, false, 100.0) == SendVerdict::Offline);       // not slot-connected: dropped, never queued
    CHECK(p.OnDeathReport(true, true, 100.0) == SendVerdict::Send);
    CHECK(p.OnDeathReport(true, true, 102.9) == SendVerdict::Cooldown);       // 3 s gap
    CHECK(p.OnDeathReport(true, true, 103.0) == SendVerdict::Send);
    CHECK(std::string(SendVerdictReason(SendVerdict::Offline)) == "offline");
    CHECK(std::string(SendVerdictReason(SendVerdict::Off)) == "off");
}

static void TestOffAndOfflineStartNoCooldown() {
    DeathlinkPolicy p("1");
    CHECK(p.OnDeathReport(false, true, 10.0) == SendVerdict::Off);
    CHECK(p.OnDeathReport(true, false, 10.5) == SendVerdict::Offline);
    CHECK(p.OnDeathReport(true, true, 10.6) == SendVerdict::Send);            // the drops above did not start the gap
}

static void TestReceive() {
    DeathlinkPolicy p("00000000000000aa");
    BounceInfo none = Foreign(5.0);
    none.hasDeathLinkTag = false;
    CHECK(p.OnBounce(none, true, 1.0) == RecvVerdict::NotDeathLink);
    CHECK(p.OnBounce(Foreign(5.0), false, 1.0) == RecvVerdict::Off);          // tag present but our option is off
    BounceInfo bad = Foreign(5.0);
    bad.timeIsNumber = false;
    CHECK(p.OnBounce(bad, true, 1.0) == RecvVerdict::BadTime);
    CHECK(p.OnBounce(Foreign(5.0), true, 1.0) == RecvVerdict::Forward);
    CHECK(p.OnBounce(Foreign(6.0), true, 3.9) == RecvVerdict::Cooldown);      // 3 s gap from the last event
    CHECK(p.OnBounce(Foreign(7.0), true, 4.0) == RecvVerdict::Forward);
    // five in two seconds = one
    DeathlinkPolicy q("1");
    int fwd = 0;
    for (int i = 0; i < 5; ++i) fwd += q.OnBounce(Foreign(10.0 + i), true, 50.0 + i * 0.4) == RecvVerdict::Forward;
    CHECK(fwd == 1);
}

static void TestEchoFilter() {
    DeathlinkPolicy p("00000000000000aa");
    // own run id
    CHECK(p.OnBounce(Foreign(9.0, "00000000000000aa"), true, 1.0) == RecvVerdict::OwnEcho);
    // own time (a client that dropped the extra key can't be ours, but the sent time is the second guard)
    CHECK(p.OnDeathReport(true, true, 20.0) == SendVerdict::Send);
    p.NoteSent(1234.5);
    BounceInfo e = Foreign(1234.5);
    CHECK(p.OnBounce(e, true, 30.0) == RecvVerdict::OwnEcho);
    CHECK(p.OnBounce(Foreign(1234.6), true, 30.0) == RecvVerdict::Forward);   // a foreign id with another time is real
    // an echo never starts the cooldown
    DeathlinkPolicy q("1");
    CHECK(q.OnBounce(Foreign(1.0, "1"), true, 5.0) == RecvVerdict::OwnEcho);
    CHECK(q.OnBounce(Foreign(2.0), true, 5.1) == RecvVerdict::Forward);
    // a second launcher on the same slot has another id: its death is forwarded (QUESTIONS #29 g)
    DeathlinkPolicy r("00000000000000bb");
    CHECK(r.OnBounce(Foreign(3.0, "00000000000000aa"), true, 1.0) == RecvVerdict::Forward);
    // the sent time is forgotten with the connection (the clock anchor changes on reconnect)
    p.OnDisconnect();
    CHECK(p.OnBounce(Foreign(1234.5), true, 99.0) == RecvVerdict::Forward);
    // an empty run id never matches an empty haloap_id
    DeathlinkPolicy z("");
    BounceInfo noid = Foreign(4.0, "");
    CHECK(z.OnBounce(noid, true, 1.0) == RecvVerdict::Forward);
}

static void TestSharedCooldown() {
    DeathlinkPolicy p("1");
    CHECK(p.OnBounce(Foreign(1.0), true, 10.0) == RecvVerdict::Forward);
    CHECK(p.OnDeathReport(true, true, 11.0) == SendVerdict::Cooldown);        // the death our received kill causes is not echoed
    CHECK(p.OnDeathReport(true, true, 13.0) == SendVerdict::Send);
    CHECK(p.OnBounce(Foreign(2.0), true, 14.0) == RecvVerdict::Cooldown);
}

static void TestTexts() {
    CHECK(DeathCause("Alice", "a10", "ce") == "Alice died in a10 (Halo CE)");
    CHECK(DeathCause("Alice", "", "ce") == "Alice died (Halo CE)");
    CHECK(DeathCause("Bob", "03a_oldmombasa", "h2") == "Bob died in 03a_oldmombasa (Halo 2)");
    CHECK(DeathCause("Bob", "m", "h3").find("Bob") == 0);                     // the cause names the player (AP convention)
    // DL5: every game has its own name; an unknown token never reads as Halo CE
    CHECK(DeathCause("DLTestA", "01_jungle", "h3") == "DLTestA died in 01_jungle (Halo 3)");
    CHECK(DeathCause("DLTestA", "h100", "odst") == "DLTestA died in h100 (Halo 3: ODST)");
    CHECK(DeathCause("DLTestA", "m10", "reach") == "DLTestA died in m10 (Halo: Reach)");
    CHECK(DeathCause("DLTestA", "", "reach") == "DLTestA died (Halo: Reach)");
    CHECK(DeathCause("DLTestA", "x", "h4") == "DLTestA died in x (Halo)");
    CHECK(DeathCause("DLTestA", "x", "") == "DLTestA died in x (Halo)");
    CHECK(std::string(DeathGameName("ce")) == "Halo CE" && std::string(DeathGameName("h2")) == "Halo 2");
    CHECK(std::string(DeathGameName("h3")) == "Halo 3" && std::string(DeathGameName("odst")) == "Halo 3: ODST");
    CHECK(std::string(DeathGameName("reach")) == "Halo: Reach");
    CHECK(MakeRunId(0) == "0000000000000000");
    CHECK(MakeRunId(0xdeadbeef01234567ull) == "deadbeef01234567");
    CHECK(MakeRunId(0xffffffffffffffffull).size() == 16);
}

static void TestAmnestyInPolicy() {
    DeathlinkPolicy p("1");
    p.Amnesty().Bind("", 3);
    CHECK(p.OnDeathReport(true, false, 1.0) == SendVerdict::Offline);         // offline-dropped: NOT counted
    CHECK(p.OnDeathReport(false, true, 1.0) == SendVerdict::Off);             // option off: not counted
    CHECK(p.Amnesty().Count() == 0);
    CHECK(p.OnDeathReport(true, true, 10.0) == SendVerdict::Amnesty);
    CHECK(p.LastAmnesty().count == 1 && p.LastAmnesty().of == 3);
    CHECK(p.OnDeathReport(true, true, 10.5) == SendVerdict::Amnesty);         // a held death starts no cooldown
    CHECK(p.LastAmnesty().count == 2);
    CHECK(p.OnBounce(Foreign(1.0), true, 10.6) == RecvVerdict::Forward);      // so a received DeathLink right after still works
    CHECK(p.OnDeathReport(true, true, 11.0) == SendVerdict::Cooldown);        // the death our received kill causes: not counted
    CHECK(p.Amnesty().Count() == 2);
    CHECK(p.OnDeathReport(true, true, 20.0) == SendVerdict::Send);            // the 3rd counted death sends
    CHECK(p.LastAmnesty().count == 3 && p.LastAmnesty().of == 3);
    CHECK(p.Amnesty().Count() == 0);                                          // reset on send
    CHECK(p.OnDeathReport(true, true, 30.0) == SendVerdict::Amnesty);         // a new cycle
    CHECK(std::string(SendVerdictReason(SendVerdict::Amnesty)) == "amnesty");
    DeathlinkPolicy q("2");                                                   // default threshold 1: every death sends, as before
    CHECK(q.OnDeathReport(true, true, 1.0) == SendVerdict::Send);
    CHECK(q.OnDeathReport(true, true, 5.0) == SendVerdict::Send);
}

// DL5: one amnesty counter and one policy for every game (the counter is keyed by seed + slot, never by game)
static void TestCrossGameAmnesty() {
    DeathlinkPolicy p("1");
    p.Amnesty().Bind("", 3);
    // the report of any game goes through the same OnDeathReport: CE, then Halo 3, then ODST = 3 counted deaths = one send
    CHECK(p.OnDeathReport(true, true, 10.0) == SendVerdict::Amnesty);   // "CE" death
    CHECK(p.LastAmnesty().count == 1);
    CHECK(p.OnDeathReport(true, true, 20.0) == SendVerdict::Amnesty);   // "Halo 3" death
    CHECK(p.LastAmnesty().count == 2);
    CHECK(p.OnDeathReport(true, true, 30.0) == SendVerdict::Send);      // "ODST" death: the 3rd
    CHECK(p.LastAmnesty().count == 3 && p.LastAmnesty().of == 3 && p.Amnesty().Count() == 0);
    // the cooldown is shared across games too: a received DeathLink in Reach, then the death its kill causes (any game) is not counted
    CHECK(p.OnBounce(Foreign(7.0), true, 40.0) == RecvVerdict::Forward);
    CHECK(p.OnDeathReport(true, true, 41.0) == SendVerdict::Cooldown);
    CHECK(p.Amnesty().Count() == 0);
    CHECK(p.OnDeathReport(true, true, 50.0) == SendVerdict::Amnesty);
    // and the sent Bounce carries the game of the death that sent it (the cause text), whichever game the earlier deaths were in
    CHECK(DeathCause("DLTestA", "h100", "odst").find("ODST") != std::string::npos);
}

static void TestCapsWatch() {
    CapsWatch w;
    CHECK(!w.ShouldWarn(100.0, true, false));                              // no mission yet: nothing to say
    w.OnMissionLoad(100.0);
    CHECK(!w.ShouldWarn(100.0 + kCapsWaitSeconds - 0.1, true, false));     // still waiting
    CHECK(!w.ShouldWarn(130.0, false, false));                             // option off: never
    CHECK(!w.ShouldWarn(130.0, true, true));                               // some game reported: fine
    CHECK(w.ShouldWarn(130.0, true, false));                               // due
    CHECK(!w.ShouldWarn(200.0, true, false));                              // once
    w.OnHello();                                                           // the DLL restarted: armed again, a new first load
    CHECK(!w.ShouldWarn(300.0, true, false));
    w.OnMissionLoad(300.0);
    w.OnMissionLoad(310.0);                                                // the FIRST load counts
    CHECK(!w.ShouldWarn(319.0, true, false) && w.ShouldWarn(320.5, true, false));
}

static void TestCapsBook() {
    CapsBook b;
    CHECK(b.All().empty() && b.Find("ce") == nullptr);
    b.Set("ce", GameCaps{ true, true, "ok" });
    b.Set("odst", GameCaps{ false, true, "no_unit_die_hook" });
    CHECK(b.All().size() == 2);
    CHECK(b.Find("ce") && b.Find("ce")->send && b.Find("odst") && !b.Find("odst")->send);        // a CE report never hides an ODST one
    b.Set("odst", GameCaps{ true, true, "ok" });                                                     // a later report of the same game replaces it
    CHECK(b.All().size() == 2 && b.Find("odst")->send);
    b.Set("", GameCaps{ true, false, "old_dll" });                                                   // a 3-key report (no game)
    CHECK(b.All().size() == 3 && b.Find("") && !b.Find("")->recv);
    b.Clear();                                                                                       // a restarted DLL (HELLO)
    CHECK(b.All().empty());
    // the console lines name the game and only the unavailable halves
    CHECK(CapsNotices("ce", GameCaps{ true, true, "ok" }).empty());
    auto n = CapsNotices("h3", GameCaps{ false, true, "no_unit_die_hook" });
    CHECK(n.size() == 1 && std::string(n[0].dir) == "send");
    CHECK(n[0].text == "DeathLink send unavailable in Halo 3 (no_unit_die_hook): your deaths will not be sent");
    auto m = CapsNotices("reach", GameCaps{ true, false, "no_engine" });
    CHECK(m.size() == 1 && std::string(m[0].dir) == "recv");
    CHECK(m[0].text == "DeathLink receive unavailable in Halo: Reach (no_engine): you will not be killed");
    auto both = CapsNotices("", GameCaps{ false, false, "x" });                                      // old 3-key DLL: "this game"
    CHECK(both.size() == 2 && both[0].text.find("in this game (x)") != std::string::npos);
}

int main() {
    TestSend();
    TestOffAndOfflineStartNoCooldown();
    TestReceive();
    TestEchoFilter();
    TestSharedCooldown();
    TestTexts();
    TestAmnestyInPolicy();
    TestCrossGameAmnesty();
    TestCapsBook();
    TestCapsWatch();
    std::printf("test_deathlink_policy: %d checks, %d failed\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
