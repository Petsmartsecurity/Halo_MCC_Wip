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

int main() {
    TestSend();
    TestOffAndOfflineStartNoCooldown();
    TestReceive();
    TestEchoFilter();
    TestSharedCooldown();
    TestTexts();
    TestAmnestyInPolicy();
    std::printf("test_deathlink_policy: %d checks, %d failed\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
