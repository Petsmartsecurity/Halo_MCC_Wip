// Plain C++ tests for DeathLink in the game (hooks/deathlink_logic.h, ADR-008) with a fake clock: the received side's gates and
// one-pending rule, the echo token, the send rules, the message parser and the fixed kill line.
#include "hooks/deathlink_logic.h"

#include <cstdio>
#include <string>

using namespace haloap::dl;

static int g_checks = 0;
static int g_failures = 0;
#define CHECK(cond) do { ++g_checks; if (!(cond)) { ++g_failures; \
    std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); } } while (0)

static TickIn Open() {
    TickIn t;
    t.game = LiveGame::Ce;
    t.canPost = true;
    t.cutscene = 0;
    return t;
}

static void TestParse() {
    CHECK(ParseMessage("DEATHLINK: 1") == 1u);
    CHECK(ParseMessage("DEATHLINK: 999999999") == 999999999u);
    CHECK(!ParseMessage("DEATHLINK: 0"));
    CHECK(!ParseMessage("DEATHLINK: -3"));
    CHECK(!ParseMessage("DEATHLINK: 1 "));
    CHECK(!ParseMessage("DEATHLINK: 0x1"));
    CHECK(!ParseMessage("DEATHLINK: 1000000000"));
    CHECK(!ParseMessage("DEATHLINK:1"));
    CHECK(!ParseMessage("DEATHLINK: "));
    CHECK(!ParseMessage("DEATHLINK_DONE: 1 applied"));
    CHECK(!ParseMessage("EFFECT: 81001 1"));
}

static void TestKillLine() {
    const std::string l = kCeKillLine;
    // the self-checking line: a dead player / no unit does nothing, decided on the game thread; the `effect-commands` gate type-checks it
    CHECK(l.find("(if (> (unit_get_health (unit (list_get (players) 0))) 0) (unit_kill (unit (list_get (players) 0))))") == 0);
    CHECK(l == "(if (> (unit_get_health (unit (list_get (players) 0))) 0) (unit_kill (unit (list_get (players) 0))))");
    int depth = 0;
    for (char c : l) { depth += c == '('; depth -= c == ')'; CHECK(depth >= 0); }
    CHECK(depth == 0);
}

static void TestPostFlow() {
    State s;
    s.OnMissionLoad(0);                    // the load hook runs before the kill arrives (a load after the receipt drops it: TestEpoch)
    CHECK(s.OnReceive(7, 1000, 0, LiveGame::Ce) == Receive::Accepted);
    // settle: held until 8 s after the load
    Event e = s.Poll(1000, Open());
    CHECK(e.act == Act::None && e.seq == 7 && std::string(e.reason) == "settle");
    e = s.Poll(kSettleMs - 1, Open());
    CHECK(e.act == Act::None && std::string(e.reason) == "settle");
    e = s.Poll(kSettleMs, Open());
    CHECK(e.act == Act::Post && e.seq == 7);
    CHECK(s.HasPending());                 // still pending until the caller reports the post
    CHECK(s.OnPosted(kSettleMs) == 7);
    CHECK(!s.HasPending());
    CHECK(s.Poll(kSettleMs + 100, Open()).act == Act::None);   // fire-once: no second post
}

static void TestGates() {
    struct Case { const char* name; void (*f)(TickIn&); };
    const Case cases[] = {
        { "engine", [](TickIn& t) { t.canPost = false; } },
        { "cutscene", [](TickIn& t) { t.cutscene = 1; } },
        { "cutscene_unreadable", [](TickIn& t) { t.cutscene = -1; } },   // fail closed
        { "invulnerable", [](TickIn& t) { t.invulnerable = true; } },
        { "coop", [](TickIn& t) { t.coopHold = true; } },
    };
    for (const Case& c : cases) {
        State s;
        s.OnMissionLoad(0);
        CHECK(s.OnReceive(1, 20000, 0, LiveGame::Ce) == Receive::Accepted);
        TickIn in = Open();
        c.f(in);
        Event e = s.Poll(20100, in);
        CHECK(e.act == Act::None && std::string(e.reason) == c.name);
        // the gate opens inside the TTL: the kill goes
        e = s.Poll(25000, Open());
        CHECK(e.act == Act::Post);
    }
}

static void TestTtl() {
    State s;
    s.OnMissionLoad(0);
    CHECK(s.OnReceive(3, 20000, 0, LiveGame::Ce) == Receive::Accepted);
    TickIn in = Open();
    in.invulnerable = true;                          // held the whole time
    CHECK(s.Poll(20000 + kTtlMs, in).act == Act::None);        // exactly 10 s: still held
    Event e = s.Poll(20000 + kTtlMs + 1, in);
    CHECK(e.act == Act::Drop && e.seq == 3 && std::string(e.reason) == "ttl");
    CHECK(!s.HasPending());
    // after the invulnerable expires, a NEW DeathLink kills
    CHECK(s.OnReceive(4, 31000, 0, LiveGame::Ce) == Receive::Accepted);
    CHECK(s.Poll(31100, Open()).act == Act::Post);
}

static void TestOutsideMission() {
    State s;
    CHECK(s.OnReceive(1, 100, 0, LiveGame::Ce) == Receive::Accepted);
    Event e = s.Poll(100, TickIn{});                 // menu / between missions: dropped at once
    CHECK(e.act == Act::Drop && std::string(e.reason) == "not_in_mission");
    // (DL5a-c: a live game without a receive path answered `game`; since DL5d every game has one, `Poll` keeps the branch as a guard)
}

static void TestReceivePathTable() {
    CHECK(HasReceivePath(LiveGame::Ce));
    CHECK(!HasReceivePath(LiveGame::None));
    CHECK(HasReceivePath(LiveGame::H2));                                   // DL5b
    CHECK(HasReceivePath(LiveGame::H3) && HasReceivePath(LiveGame::Odst));     // DL5c
    CHECK(HasReceivePath(LiveGame::Reach));                                    // DL5d: every game has one now
    // a game that has a path is posted to: simulate DL5b by checking the Post branch for CE only (the table is the one switch)
    State s;
    s.OnMissionLoad(0);
    CHECK(s.OnReceive(1, 20000, 0, LiveGame::Ce) == Receive::Accepted);
    CHECK(s.Poll(20000, Open()).act == Act::Post);
    // every game with a receive path posts after the settle time, in its own game
    for (LiveGame g : { LiveGame::H2, LiveGame::H3, LiveGame::Odst, LiveGame::Reach }) {
        State t;
        TickIn in = Open();
        in.game = g;
        t.OnMissionLoad(0);
        CHECK(t.OnReceive(3, 20000, 0, g) == Receive::Accepted);
        CHECK(t.Poll(20100, in).act == Act::Post);
    }
}

static void TestGameTokensAndLines() {
    CHECK(std::string(GameToken(LiveGame::Ce)) == "ce" && std::string(GameToken(LiveGame::H2)) == "h2");
    CHECK(std::string(GameToken(LiveGame::H3)) == "h3" && std::string(GameToken(LiveGame::Odst)) == "odst");
    CHECK(std::string(GameToken(LiveGame::Reach)) == "reach" && std::string(GameToken(LiveGame::None)).empty());
    CHECK(KillLine(LiveGame::None) == nullptr);
    CHECK(std::string(KillLine(LiveGame::Ce)) == kCeKillLine);
    for (LiveGame g : { LiveGame::H2, LiveGame::H3, LiveGame::Odst, LiveGame::Reach }) CHECK(std::string(KillLine(g)) == kGenKillLine);
    // the shared line: self-checking (health) and co-op safe; the `deathlink-commands` gate type-checks it against every game's table
    const std::string l = kGenKillLine;
    CHECK(l == "(if (and (not (game_is_cooperative)) (> (unit_get_health (unit (list_get (players) 0))) 0)) (unit_kill (unit (list_get (players) 0))))");
    int depth = 0;
    for (char c : l) { depth += c == '('; depth -= c == ')'; CHECK(depth >= 0); }
    CHECK(depth == 0);
    CHECK(l.size() < 0x400 && l.find(';') == std::string::npos);
    CHECK(l.find("unit_kill") > l.find("unit_get_health") && l.find("unit_kill") == l.rfind("unit_kill"));  // unit_kill once, behind the check
}

static void TestScriptMaskNormalisation() {
    CHECK(ScriptMask(LiveGame::H2) == 0x20 && ScriptMask(LiveGame::H3) == 0x40 && ScriptMask(LiveGame::Odst) == 0x40);
    CHECK(ScriptMask(LiveGame::Reach) == 0x20 && ScriptMask(LiveGame::Ce) == 0x20 && ScriptMask(LiveGame::None) == 0);
    // H3 / ODST: unit_kill = 0x40 (the dead bit 0x4 and 0x80 silent are not it)
    CHECK(NormalizeKillFlags(LiveGame::H3, 0x44, true) == 0x20);
    CHECK(NormalizeKillFlags(LiveGame::Odst, 0x40, true) == 0x20);
    CHECK(NormalizeKillFlags(LiveGame::H3, 0x04, true) == 0 && NormalizeKillFlags(LiveGame::H3, 0x20, true) == 0);
    CHECK(NormalizeKillFlags(LiveGame::H3, 0x84, true) == 0);                  // silent kill alone: not the unit_kill bit
    // H2 / Reach: 0x20
    CHECK(NormalizeKillFlags(LiveGame::H2, 0x24, true) == 0x20 && NormalizeKillFlags(LiveGame::H2, 0x40, true) == 0);
    CHECK(NormalizeKillFlags(LiveGame::Reach, 0x800020, true) == 0x20 && NormalizeKillFlags(LiveGame::Reach, 0x800004, true) == 0);
    CHECK(NormalizeKillFlags(LiveGame::Reach, 0x60, true) == 0x20);           // the silent form carries 0x20 too
    // unreadable stays 0xFF in every game (DecideSend sends, the echo token consumes nothing)
    for (LiveGame g : { LiveGame::Ce, LiveGame::H2, LiveGame::H3, LiveGame::Odst, LiveGame::Reach }) CHECK(NormalizeKillFlags(g, 0x20, false) == 0xFF);
    // the normalised value drives the existing echo token and send rules unchanged
    EchoToken t;
    t.Arm(8, 1000);
    CHECK(t.Consume(1500, NormalizeKillFlags(LiveGame::H3, 0x04, true)) == 0);     // a real H3 death inside the window is reported
    CHECK(t.Consume(1600, NormalizeKillFlags(LiveGame::H3, 0x44, true)) == 8);     // our scripted kill is consumed
    DeathSeen d;
    d.isPlayer = true; d.inMission = true; d.cutscene = 0; d.now = 100000;
    d.ekf = NormalizeKillFlags(LiveGame::Reach, 0x800024, true);
    CHECK(DecideSend(d) == SendRule::Scripted);
    d.ekf = NormalizeKillFlags(LiveGame::Reach, 0x000004, true);
    CHECK(DecideSend(d) == SendRule::Send);
}

static void TestResolveLiveAndCutscene() {
    CHECK(ResolveLive(LiveGame::Ce, LiveGame::H3) == LiveGame::Ce);          // the effects module's game wins
    CHECK(ResolveLive(LiveGame::H2, LiveGame::None) == LiveGame::H2);
    CHECK(ResolveLive(LiveGame::None, LiveGame::Odst) == LiveGame::Odst);
    CHECK(ResolveLive(LiveGame::None, LiveGame::None) == LiveGame::None);
    CHECK(CutsceneWithoutNative(LiveGame::H2) == -1);                         // H2 reads its own byte; the fallback is fail closed
    CHECK(CutsceneWithoutNative(LiveGame::H3) == 0 && CutsceneWithoutNative(LiveGame::Odst) == 0 && CutsceneWithoutNative(LiveGame::Reach) == 0);
    CHECK(CutsceneWithoutNative(LiveGame::None) == -1);
}

static void TestEpoch() {
    // a kill received in a mission, then a load (restart / next mission): never fires in the next mission
    State s;
    s.OnMissionLoad(0);
    CHECK(s.OnReceive(1, 20000, 0, LiveGame::Ce) == Receive::Accepted);
    CHECK(s.Poll(20000, Open()).act == Act::Post);                            // unchanged: would post
    s.OnMissionLoad(20500);
    Event e = s.Poll(20600, Open());
    CHECK(e.act == Act::Drop && e.seq == 1 && std::string(e.reason) == "mission_changed");
    CHECK(!s.HasPending());
    CHECK(s.OnReceive(2, 20700, 0, LiveGame::Ce) == Receive::Accepted);       // the next one is stamped with the new epoch
    CHECK(s.Poll(28600, Open()).act == Act::Post);

    // a kill received in one game while another is live now: game_changed (CE -> Halo 2, no gap tick in between)
    State g;
    g.OnMissionLoad(0);
    CHECK(g.OnReceive(5, 20000, 0, LiveGame::Ce) == Receive::Accepted);
    TickIn h2 = Open();
    h2.game = LiveGame::H2;
    e = g.Poll(20100, h2);
    CHECK(e.act == Act::Drop && e.seq == 5 && std::string(e.reason) == "game_changed");

    // the same across every pair of games
    const LiveGame all[] = { LiveGame::Ce, LiveGame::H2, LiveGame::H3, LiveGame::Odst, LiveGame::Reach };
    for (LiveGame a : all) for (LiveGame b : all) {
        if (a == b) continue;
        State t;
        TickIn in = Open();
        in.game = a;
        t.Poll(0, in);
        CHECK(t.OnReceive(9, 100, 0, a) == Receive::Accepted);
        in.game = b;
        e = t.Poll(200, in);
        CHECK(e.act == Act::Drop && std::string(e.reason) == "game_changed");
    }

    // received in a menu (None), then a mission goes live before the next poll: not applied there
    State m;
    CHECK(m.OnReceive(3, 100, 0, LiveGame::None) == Receive::Accepted);
    e = m.Poll(150, Open());
    CHECK(e.act == Act::Drop && std::string(e.reason) == "game_changed");

    // a mission that went live without a load report (None -> live seen by Poll) is a new mission: the epoch moves
    State n;
    n.Poll(0, Open());
    const uint32_t before = n.Epoch();
    n.Poll(10, TickIn{});
    n.Poll(20, Open());
    CHECK(n.Epoch() == before + 1);
    // a kill pending across None is dropped at the None tick (not_in_mission), as before
    State q;
    q.OnMissionLoad(0);
    CHECK(q.OnReceive(4, 100, 0, LiveGame::Ce) == Receive::Accepted);
    CHECK(std::string(q.Poll(120, TickIn{}).reason) == "not_in_mission");
}

static void TestLoadScreenCountsAsMission() {
    State s;
    s.OnMissionLoad(50000);                          // g_game is set by the load hook: the load screen is "in mission"
    CHECK(s.OnReceive(1, 50100, 0, LiveGame::Ce) == Receive::Accepted);
    Event e = s.Poll(50200, Open());
    CHECK(e.act == Act::None && std::string(e.reason) == "settle");
    CHECK(s.Poll(50000 + kSettleMs, Open()).act == Act::Post);   // within 10 s of receipt: fires when the settle gate opens
}

static void TestOnePending() {
    State s;
    s.OnMissionLoad(0);
    CHECK(s.OnReceive(1, 20000, 0, LiveGame::Ce) == Receive::Accepted);
    for (uint32_t i = 2; i <= 5; i++) CHECK(s.OnReceive(i, 20000 + i * 100, 0, LiveGame::Ce) == Receive::Pending);   // five in two seconds = one
    CHECK(s.Poll(21000, Open()).seq == 1);
    s.OnPosted(21000);
    CHECK(s.OnReceive(6, 21500, 0, LiveGame::Ce) == Receive::Cooldown);                // 5 s after the post
    CHECK(s.OnReceive(7, 21000 + kCooldownMs - 1, 0, LiveGame::Ce) == Receive::Cooldown);
    CHECK(s.OnReceive(8, 21000 + kCooldownMs, 0, LiveGame::Ce) == Receive::Accepted);
}

static void TestDead() {
    State s;
    CHECK(s.OnReceive(1, 30000, 28000, LiveGame::Ce) == Receive::Dead);                // the player died 2 s ago
    CHECK(s.OnReceive(2, 28000 + kDeadWindowMs, 28000, LiveGame::Ce) == Receive::Accepted);
    State t;
    CHECK(t.OnReceive(1, 100, 0, LiveGame::Ce) == Receive::Accepted);                  // never died
}

static void TestPostFailed() {
    State s;
    s.OnMissionLoad(0);
    s.OnReceive(1, 20000, 0, LiveGame::Ce);
    CHECK(s.Poll(20000, Open()).act == Act::Post);
    s.OnPostFailed(20000);
    CHECK(s.HasPending());
    Event e = s.Poll(20000 + kRetryMs - 1, Open());
    CHECK(e.act == Act::None && std::string(e.reason) == "retry");
    CHECK(s.Poll(20000 + kRetryMs, Open()).act == Act::Post);            // the normal 2 s retry, until the TTL
    s.OnPostFailed(26000);
    CHECK(s.Poll(20000 + kTtlMs + 1, Open()).act == Act::Drop);
}

static void TestEnteredFromNone() {
    State s;
    CHECK(s.Poll(0, TickIn{}).act == Act::None);                         // no mission yet
    CHECK(s.Poll(40000, Open()).act == Act::None);                       // enters a mission here (nothing pending)
    CHECK(s.OnReceive(1, 41000, 0, LiveGame::Ce) == Receive::Accepted);
    Event e = s.Poll(41000, Open());
    CHECK(e.act == Act::None && std::string(e.reason) == "settle");      // the settle clock restarted when the mission went live
    CHECK(s.Poll(40000 + kSettleMs, Open()).act == Act::Post);
}

static void TestEchoToken() {
    EchoToken t;
    CHECK(t.Consume(100, 0x20) == 0 && t.Expire(100) == 0 && !t.Armed());
    t.Arm(9, 1000);
    CHECK(t.Armed());
    CHECK(t.Consume(1000 + kArmMs, 0x20) == 9);                                // exactly one death is consumed
    CHECK(t.Consume(1000 + kArmMs, 0x20) == 0);
    CHECK(!t.Armed());
    CHECK(t.Expire(99999) == 0);                                         // consumed: no "not observed"
    t.Arm(10, 2000);
    CHECK(t.Expire(2000 + kArmMs) == 0);                                 // still inside the window
    CHECK(t.Expire(2000 + kArmMs + 1) == 10);                            // window over, no death: "not observed", once
    CHECK(t.Expire(2000 + kArmMs + 2) == 0);
    CHECK(t.Consume(2000 + kArmMs + 3, 0x20) == 0);
    t.Arm(11, 3000);
    CHECK(t.Consume(3000 + kArmMs + 1, 0x20) == 0);                            // a death after the window is a real one
    t.Arm(12, 4000);
    t.Clear();
    CHECK(!t.Armed());
}

static void TestEchoScopedToOurKill() {
    EchoToken t;
    t.Arm(5, 1000);
    CHECK(t.Consume(2000, 0x00) == 0);                 // a real death (no scripted flag) inside the window is NOT swallowed
    CHECK(t.Consume(2000, 0x40) == 0);
    CHECK(t.Armed());                                  // still armed for the death our kill really causes
    CHECK(t.Consume(2500, 0x20) == 5);                 // our unit_kill carries 0x20
    CHECK(!t.Armed());
    // QA M2: an UNREADABLE flag word inside the window is consumed as the echo (a failing flag read must never turn our kill into a fresh
    // death that bounces back); outside the window or when not armed nothing is consumed
    EchoToken u;
    CHECK(u.Consume(100, 0xFF) == 0);                  // not armed
    u.Arm(6, 1000);
    CHECK(u.Consume(1000 + kArmMs + 1, 0xFF) == 0);    // window over
    u.Arm(7, 9000);
    CHECK(u.Consume(9500, 0xFF) == 7 && !u.Armed());
}

static void TestKillHeldAcrossDeathIsDropped() {
    State s;
    s.OnMissionLoad(0);
    CHECK(s.OnReceive(1, 20000, 0, LiveGame::Ce) == Receive::Accepted);
    TickIn in = Open();
    in.invulnerable = true;                            // held ...
    CHECK(s.Poll(21000, in).act == Act::None);
    in.lastPlayerDeathMs = 22000;                      // ... the player dies naturally (and reverts) meanwhile
    in.invulnerable = false;
    Event e = s.Poll(25000, in);
    CHECK(e.act == Act::Drop && std::string(e.reason) == "died");   // never posted at the revived player
    CHECK(!s.HasPending());
    // a death BEFORE the receipt does not drop it (that is the "dead" window of OnReceive)
    State t;
    t.OnMissionLoad(0);
    CHECK(t.OnReceive(2, 30000, 0, LiveGame::Ce) == Receive::Accepted);
    TickIn in2 = Open();
    in2.lastPlayerDeathMs = 29000;
    CHECK(t.Poll(30100, in2).act == Act::Post);
}


static void TestSeedMessage() {
    CHECK(ParseSeedMessage("DEATHLINK_SEED: 1") == true);
    CHECK(ParseSeedMessage("DEATHLINK_SEED: 0") == false);
    CHECK(!ParseSeedMessage("DEATHLINK_SEED: 2") && !ParseSeedMessage("DEATHLINK_SEED: ") && !ParseSeedMessage("DEATHLINK_SEED: 1 "));
    CHECK(!ParseSeedMessage("DEATHLINK_SEED:1") && !ParseSeedMessage("DEATHLINK: 1") && !ParseSeedMessage(""));
    CHECK(!ParseMessage("DEATHLINK_SEED: 1"));                          // never read as a kill
}

static void TestHeldDeath() {
    HeldDeath h;
    CHECK(!h.Active() && h.Poll(0, true, 1) == HeldDeath::Verdict::None);
    CHECK(h.Hold(1000, 0xAB, 0x00, 4, kLoneWolfHoldMs) && h.Active());
    CHECK(!h.Hold(1100, 0xCD, 0x00, 4, kLoneWolfHoldMs));                       // one at a time
    CHECK(h.Poll(1000 + kLoneWolfHoldMs - 1, true, 4) == HeldDeath::Verdict::None);   // inside the window, still the same mission: waits
    CHECK(h.Poll(1000 + kLoneWolfHoldMs, true, 4) == HeldDeath::Verdict::Send);       // window over, same mission: send
    CHECK(h.Unit() == 0xAB && !h.Active());
    CHECK(h.Poll(99999, true, 4) == HeldDeath::Verdict::None);                  // once
    // the mission ends / is won / quit (not live any more) inside the window: dropped, never sent
    h.Hold(2000, 1, 0, 4, kLoneWolfHoldMs);
    CHECK(h.Poll(5000, false, 4) == HeldDeath::Verdict::Drop && !h.Active());
    CHECK(h.Poll(2000 + kLoneWolfHoldMs, true, 4) == HeldDeath::Verdict::None);
    // a load / restart / revert (another epoch) inside the window: dropped
    h.Hold(3000, 1, 0, 4, kLoneWolfHoldMs);
    CHECK(h.Poll(4000, true, 5) == HeldDeath::Verdict::Drop);
    // a dropped or sent one frees the slot
    CHECK(h.Hold(20000, 2, 0x20, 6, 500) && h.Ekf() == 0x20);
    h.Clear();
    CHECK(!h.Active());
}

static void TestSendRules() {
    DeathSeen d;
    d.isPlayer = true; d.inMission = true; d.cutscene = 0; d.ekf = 0x00; d.now = 100000;
    CHECK(DecideSend(d) == SendRule::Send);
    DeathSeen x = d; x.isPlayer = false;
    CHECK(DecideSend(x) == SendRule::NotPlayer);
    x = d; x.feign = true;
    CHECK(DecideSend(x) == SendRule::Feign);
    x = d; x.inErase = true;
    CHECK(DecideSend(x) == SendRule::Erase);
    x = d; x.inMission = false;
    CHECK(DecideSend(x) == SendRule::NotInMission);
    x = d; x.coop = true;                                                // co-op: never sent (DL5b, H2 lockstep)
    CHECK(DecideSend(x) == SendRule::Coop);
    CHECK(std::string(SendRuleName(SendRule::Coop)) == "coop");
    x = d; x.coop = true; x.inMission = false;                           // not in a mission wins (first failing rule)
    CHECK(DecideSend(x) == SendRule::NotInMission);
    x = d; x.cutscene = 1;
    CHECK(DecideSend(x) == SendRule::Cutscene);
    x = d; x.cutscene = -1;                                              // unreadable: fail closed
    CHECK(DecideSend(x) == SendRule::Cutscene);
    x = d; x.ekf = 0x20;                                                 // unit_kill: a mission script (and our own kill)
    CHECK(DecideSend(x) == SendRule::Scripted);
    x = d; x.ekf = 0x60;
    CHECK(DecideSend(x) == SendRule::Scripted);
    x = d; x.ekf = 0x40;                                                 // 0x40 is sent (QA m1)
    CHECK(DecideSend(x) == SendRule::Send);
    x = d; x.ekf = 0xFF;                                                 // unreadable flags: NEVER sent (QA M2, fail closed)
    CHECK(DecideSend(x) == SendRule::Unreadable);
    CHECK(std::string(SendRuleName(SendRule::Unreadable)) == "unreadable");
    x = d; x.lastSentMs = 98000;
    CHECK(DecideSend(x) == SendRule::Cooldown);
    x.lastSentMs = 100000 - kCooldownMs;
    CHECK(DecideSend(x) == SendRule::Send);
    CHECK(std::string(SendRuleName(SendRule::Scripted)) == "scripted");
}

int main() {
    TestParse();
    TestKillLine();
    TestPostFlow();
    TestGates();
    TestTtl();
    TestOutsideMission();
    TestReceivePathTable();
    TestGameTokensAndLines();
    TestScriptMaskNormalisation();
    TestResolveLiveAndCutscene();
    TestEpoch();
    TestLoadScreenCountsAsMission();
    TestOnePending();
    TestDead();
    TestPostFailed();
    TestEnteredFromNone();
    TestEchoToken();
    TestEchoScopedToOurKill();
    TestKillHeldAcrossDeathIsDropped();
    TestSendRules();
    TestSeedMessage();
    TestHeldDeath();
    std::printf("test_deathlink_logic: %d checks, %d failed\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
