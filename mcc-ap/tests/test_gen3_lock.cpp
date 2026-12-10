// Plain C++ tests for the Halo 3 lock / completion / chapter rules (hooks/gen3_lock_logic.h, hooks/mission_select_logic.h; ADR-007, user D5 / D7,
// QA 8.H3.B0 M2 / M3). No framework; exit code != 0 on failure. Pure values only: no game memory, no hooks.
#define NOMINMAX
#include "hooks/gen3_lock_logic.h"
#include "hooks/mission_select_logic.h"
#include "item_handler.h"
#include "shared/h3_map.h"
#include "shared/odst_map.h"
#include "shared/reach_map.h"

#include <cstdio>
#include <cstring>
#include <string>

using namespace haloap;
using gen3::Action;
using gen3::Why;
using h3::ChangeSrc;
using h3::StartKind;

static int g_checks = 0;
static int g_failures = 0;
#define CHECK(cond) do { ++g_checks; if (!(cond)) { ++g_failures; \
    std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); } } while (0)

static const gen3::Traits kT = { "H3", 3, 1, "levels\\solo\\", kH3Missions, sizeof(kH3Missions) / sizeof(kH3Missions[0]) };

// Map ids of the table (3005 Arrival .. 3130 Epilogue)
enum : int { Arrival = 3005, Sierra = 3010, CrowsNest = 3020, Tsavo = 3030, Storm = 3040, Floodgate = 3050, Ark = 3070, Covenant = 3100,
             Cortana = 3110, Halo = 3120, Epilogue = 3130 };

static gen3::ChangeIn Load(int map, ChangeSrc src, int mode = 1, int camp = 1) {
    gen3::ChangeIn in;
    in.readable = true; in.mode = mode; in.camp = camp; in.map = map; in.src = src;
    return in;
}
static gen3::ChangeIn Quit() { gen3::ChangeIn in; in.optsNull = true; in.src = ChangeSrc::Queue; return in; }

// A seed the launcher reported: Sierra 117 and The Ark unlocked, Halo (n=10) the final.
static void Report(gen3::MissionAccess& a, int final = 10) {
    CHECK(a.AddItem(302000));
    CHECK(a.AddItem(307000));
    a.SetCompleted(3, {});
    a.SetFinal(3, final);
}

static void TestTable() {
    int pool = 0, cut = 0;
    for (const auto& r : kH3Missions) (r.cutscene ? cut : pool)++;
    CHECK(pool == 9 && cut == 2 && sizeof(kH3Missions) / sizeof(kH3Missions[0]) == 11);
    CHECK(gen3::FindByMap(kT, Sierra)->n == 2 && std::strcmp(gen3::FindByMap(kT, Halo)->code, "120_halo") == 0);
    CHECK(gen3::FindByMap(kT, Arrival)->cutscene && gen3::FindByMap(kT, Epilogue)->cutscene && !gen3::FindByMap(kT, Sierra)->cutscene);
    CHECK(!gen3::FindByMap(kT, 0) && !gen3::FindByMap(kT, -1) && !gen3::FindByMap(kT, 3015) && !gen3::FindByMap(kT, 1010));
    CHECK(gen3::FindByN(kT, 10)->mapId == Halo && !gen3::FindByN(kT, 12) && !gen3::FindByN(kT, 0));
    char buf[160];
    gen3::FormatMissionLoad(buf, sizeof(buf), kT, *gen3::FindByMap(kT, Sierra), 3);
    CHECK(std::strcmp(buf, "MISSION_LOAD: path='levels\\solo\\010_jungle\\010_jungle' diff=3") == 0);
    gen3::FormatMissionLoad(buf, sizeof(buf), kT, *gen3::FindByMap(kT, Arrival), 9);   // out of range: -1, as the launcher reads it
    CHECK(std::strcmp(buf, "MISSION_LOAD: path='levels\\solo\\005_intro\\005_intro' diff=-1") == 0);
    gen3::FormatMissionLoad(buf, sizeof(buf), kT, *gen3::FindByMap(kT, Halo), 0);
    CHECK(std::strcmp(buf, "MISSION_LOAD: path='levels\\solo\\120_halo\\120_halo' diff=0") == 0);
}

static void TestDecode() {
    int d = 0, n = 0;
    CHECK(gen3::MissionAccess::Decode(302000, &d, &n) && d == 3 && n == 2);
    CHECK(gen3::MissionAccess::Decode(310000, &d, &n) && d == 3 && n == 10);
    CHECK(gen3::MissionAccess::Decode(202000, &d, &n) && d == 2 && n == 2);        // H2 ids decode too (8.H2.7c reuses the table)
    CHECK(gen3::MissionAccess::Decode(399000, &d, &n) && d == 3 && n == 99);
    CHECK(gen3::MissionAccess::Decode(500000 + 2000, &d, &n) && d == 5 && n == 2);  // ODST digit 5
    CHECK(!gen3::MissionAccess::Decode(101000, &d, &n));        // CE keeps its own handler
    CHECK(!gen3::MissionAccess::Decode(92000, &d, &n));         // QA B0 m1: H2 "Anger Skull" has id % 1000 == 0 but is below 100000
    CHECK(!gen3::MissionAccess::Decode(90001, &d, &n) && !gen3::MissionAccess::Decode(81001, &d, &n));
    CHECK(!gen3::MissionAccess::Decode(302011, &d, &n));        // a chapter location id is not an item
    CHECK(!gen3::MissionAccess::Decode(300000, &d, &n));        // n = 0
    CHECK(!gen3::MissionAccess::Decode(700000, &d, &n) && !gen3::MissionAccess::Decode(0, &d, &n) && !gen3::MissionAccess::Decode(-3000, &d, &n));
    CHECK(!gen3::MissionAccess::Decode(1'030'000'000LL, &d, &n));   // a kill id
    gen3::MissionAccess a;
    CHECK(a.AddItem(305000) && !a.AddItem(92000) && !a.AddItem(101000));
}

static void TestFailClosed() {
    gen3::MissionAccess a;   // the launcher has said nothing yet (D7)
    CHECK(a.State(3) == gen3::Report::Unknown);
    for (int n = 2; n <= 10; n++) CHECK(!a.Allowed(kT, n));          // every pool mission is locked
    CHECK(a.Allowed(kT, 1) && a.Allowed(kT, 11));                     // Arrival / Epilogue are always playable (D1)
    CHECK(a.Allowed(kT, 12) && a.Allowed(kT, 0));                     // not in the table: not ours to lock
    // items alone do not report: the Access item arrived, the launcher has not said it is done
    a.AddItem(302000);
    CHECK(!a.Allowed(kT, 2));
    a.SetCompleted(3, { 2 });
    CHECK(!a.Allowed(kT, 2) && a.State(3) == gen3::Report::Unknown);  // completions are not the report mark either
    a.SetFinal(3, 10);
    CHECK(a.State(3) == gen3::Report::On && a.Allowed(kT, 2) && !a.Allowed(kT, 3));
    // the seed has no Halo 3: nothing locked
    gen3::MissionAccess off;
    off.SetOff(3);
    CHECK(off.State(3) == gen3::Report::Off);
    for (int n = 1; n <= 11; n++) CHECK(off.Allowed(kT, n));
    // other games' reports do not report Halo 3
    gen3::MissionAccess h2;
    h2.SetFinal(2, 15);
    h2.SetOff(5);
    CHECK(h2.State(3) == gen3::Report::Unknown && !h2.Allowed(kT, 2));
    CHECK(h2.State(2) == gen3::Report::On && h2.State(5) == gen3::Report::Off);
    gen3::MissionAccess bad;   // out-of-range digits never index past the arrays
    bad.SetFinal(0, 1); bad.SetFinal(7, 1); bad.SetOff(-1); bad.SetCompleted(9, { 1 });
    CHECK(bad.State(0) == gen3::Report::Unknown && bad.State(7) == gen3::Report::Unknown);
}

static void TestAllowed() {
    gen3::MissionAccess a;
    Report(a);
    CHECK(a.Allowed(kT, 2) && a.Allowed(kT, 7));                 // items received
    for (int n : { 3, 4, 5, 6, 8, 9 }) CHECK(!a.Allowed(kT, n)); // no item
    CHECK(!a.Allowed(kT, 10));                                   // the final: others not completed
    CHECK(a.Allowed(kT, 1) && a.Allowed(kT, 11));
    // the final opens when every OTHER pool mission is completed (QA B0 m2: Arrival / Epilogue do not count, the final itself neither)
    a.SetCompleted(3, { 2, 3, 4, 5, 6, 7, 8 });
    CHECK(!a.Allowed(kT, 10));                                   // 9 (Cortana) missing
    a.SetCompleted(3, { 2, 3, 4, 5, 6, 7, 8, 9 });
    CHECK(a.Allowed(kT, 10));
    a.SetCompleted(3, { 2, 3, 4, 5, 6, 7, 8, 9, 10, 1, 11 });
    CHECK(a.Allowed(kT, 10));
    a.SetCompleted(3, { 2, 3, 4, 5, 6, 7, 8, 1, 11 });           // cutscenes completed do not stand in for Cortana
    CHECK(!a.Allowed(kT, 10));
    // the final's own item does not unlock it (it has none in a real seed, but a stray one must not)
    a.AddItem(310000);
    CHECK(!a.Allowed(kT, 10));
    // a final with n = 0 (the goal is another game's): every pool mission is ordinary and needs its item
    gen3::MissionAccess none;
    none.AddItem(310000);
    none.SetCompleted(3, { 2, 3, 4, 5, 6, 7, 8, 9 });
    none.SetFinal(3, 0);
    CHECK(none.Allowed(kT, 10) && !none.Allowed(kT, 9));
    // a different final (Cortana): Halo is an ordinary mission needing its item
    gen3::MissionAccess c;
    c.AddItem(302000);
    c.SetFinal(3, 9);
    CHECK(!c.Allowed(kT, 10) && !c.Allowed(kT, 9));
    c.SetCompleted(3, { 2, 3, 4, 5, 6, 7, 8, 10 });
    CHECK(c.Allowed(kT, 9));
    // items only ever add; a repeated item is harmless
    c.AddItem(302000);
    CHECK(c.Allowed(kT, 2));
}

static void TestEvaluate() {
    gen3::MissionAccess a;   // fail closed: nothing reported
    // queued load of a locked / unreported mission -> NULL (native on that path, QA M3)
    auto o = gen3::Evaluate(Load(Sierra, ChangeSrc::Queue), kT, a, false);
    CHECK(o.action == Action::Null && o.locked && o.why == Why::LockedUnreported && o.n == 2);
    // the same request by checkpoint_options_apply / any other caller: NULL there means "start failed" to MCC, so the load finishes and quits
    o = gen3::Evaluate(Load(Sierra, ChangeSrc::Checkpoint), kT, a, false);
    CHECK(o.action == Action::QuitAfterLoad && o.locked);
    o = gen3::Evaluate(Load(Sierra, ChangeSrc::Other), kT, a, false);
    CHECK(o.action == Action::QuitAfterLoad && o.locked);
    o = gen3::Evaluate(Load(Sierra, ChangeSrc::Menu), kT, a, false);   // a campaign load never comes from return_to_menu; unverified = quit
    CHECK(o.action == Action::QuitAfterLoad);
    // never block the quit-to-menu request, a multiplayer / menu mode, another campaign, an unknown map, an unreadable block
    o = gen3::Evaluate(Quit(), kT, a, true);
    CHECK(o.action == Action::Allow && o.why == Why::Quit && !o.locked);
    o = gen3::Evaluate(Load(-1, ChangeSrc::Queue, 3, -1), kT, a, true);
    CHECK(o.action == Action::Allow && o.why == Why::Quit);
    o = gen3::Evaluate(Load(Sierra, ChangeSrc::Queue, 2, 1), kT, a, false);
    CHECK(o.action == Action::Allow && o.why == Why::NotCampaign);
    o = gen3::Evaluate(Load(Sierra, ChangeSrc::Queue, 1, 2), kT, a, false);   // another campaign id with the same map number
    CHECK(o.action == Action::Allow && o.why == Why::NotCampaign);
    o = gen3::Evaluate(Load(3999, ChangeSrc::Queue), kT, a, false);
    CHECK(o.action == Action::Allow && o.why == Why::UnknownMap && o.n == 0);
    gen3::ChangeIn unreadable;
    unreadable.src = ChangeSrc::Queue;
    o = gen3::Evaluate(unreadable, kT, a, false);
    CHECK(o.action == Action::Allow && o.why == Why::BadOpts);
    // cutscene-class missions are never locked
    o = gen3::Evaluate(Load(Arrival, ChangeSrc::Queue), kT, a, false);
    CHECK(o.action == Action::Allow && o.why == Why::Cutscene && !o.locked && o.n == 1);
    o = gen3::Evaluate(Load(Epilogue, ChangeSrc::Checkpoint), kT, a, false);
    CHECK(o.action == Action::Allow && o.why == Why::Cutscene);
    // after the launcher reported
    Report(a);
    o = gen3::Evaluate(Load(Sierra, ChangeSrc::Queue), kT, a, false);
    CHECK(o.action == Action::Allow && o.why == Why::Unlocked && !o.locked);
    o = gen3::Evaluate(Load(CrowsNest, ChangeSrc::Queue), kT, a, false);
    CHECK(o.action == Action::Null && o.why == Why::Locked && o.locked);
    o = gen3::Evaluate(Load(Halo, ChangeSrc::Checkpoint), kT, a, false);   // the final, others not completed
    CHECK(o.action == Action::QuitAfterLoad && o.why == Why::Locked);
    // quit after complete: only the native queued path is nulled; a lock reason wins the label
    o = gen3::Evaluate(Load(Sierra, ChangeSrc::Queue), kT, a, true);
    CHECK(o.action == Action::Null && o.why == Why::AfterWin && !o.locked);
    o = gen3::Evaluate(Load(Sierra, ChangeSrc::Checkpoint), kT, a, true);
    CHECK(o.action == Action::Allow && o.why == Why::Unlocked);            // unverified path: not touched
    o = gen3::Evaluate(Load(CrowsNest, ChangeSrc::Queue), kT, a, true);
    CHECK(o.action == Action::Null && o.why == Why::Locked && o.locked);
    o = gen3::Evaluate(Load(Epilogue, ChangeSrc::Queue), kT, a, true);     // what follows 120_halo: also refused after a win
    CHECK(o.action == Action::Null && o.why == Why::AfterWin);
    // a seed without Halo 3: nothing is locked, nothing is nulled by the lock
    gen3::MissionAccess off;
    off.SetOff(3);
    o = gen3::Evaluate(Load(Halo, ChangeSrc::Queue), kT, off, false);
    CHECK(o.action == Action::Allow && o.why == Why::SeedOff && !o.locked);
    CHECK(std::strcmp(gen3::ActionName(Action::Null), "null") == 0 && std::strcmp(gen3::ActionName(Action::QuitAfterLoad), "quit") == 0);
    CHECK(std::strcmp(gen3::WhyName(Why::LockedUnreported), "unreported") == 0 && std::strcmp(gen3::WhyName(Why::AfterWin), "afterwin") == 0);
}

// ---- the per-load state machine ----------------------------------------------------------------------------------------------------------------
static void TestFailClosedSession() {
    gen3::MissionAccess a;
    gen3::LoadGate g;
    // before the launcher reported: a queued load of any pool mission is refused, a locked start through another path quits and sends nothing
    CHECK(g.OnChange(Load(Sierra, ChangeSrc::Queue), kT, a).action == Action::Null);
    CHECK(!g.QuitPending());
    CHECK(g.OnChange(Load(Sierra, ChangeSrc::Checkpoint), kT, a).action == Action::QuitAfterLoad);
    CHECK(g.OnStart(StartKind::Load));                                 // suppressed: the locked load was let through
    CHECK(g.Suppressed() && g.QuitPending());
    auto w = g.OnWon(0, true);                                         // even a win there sends nothing
    CHECK(w.first && !w.send);
    CHECK(g.TakeQuit(5000) && g.TakeQuit(1ull << 40) && !g.TakeQuit(1ull << 41) && !g.QuitPending());   // at most two tries (QA m2)
    // MCC itself tears the game down before our injection: no second quit
    g.OnChange(Load(Sierra, ChangeSrc::Checkpoint), kT, a);
    g.OnStart(StartKind::Load);
    CHECK(g.QuitPending());
    g.NoteShell(5); CHECK(g.QuitPending());
    g.NoteShell(0xD); CHECK(!g.QuitPending());
    // a later unlocked load clears the suppression
    Report(a);
    g.OnChange(Load(Sierra, ChangeSrc::Queue), kT, a);
    CHECK(!g.OnStart(StartKind::Load) && !g.Suppressed());
}

static void TestUnlockedSession() {
    gen3::MissionAccess a;
    Report(a);
    gen3::LoadGate g;
    CHECK(g.OnChange(Load(Sierra, ChangeSrc::Queue), kT, a).action == Action::Allow);
    CHECK(!g.OnStart(StartKind::Load));                                // MISSION_LOAD may be sent
    // the win: once per start by the engine's own byte
    auto w = g.OnWon(0, true);
    CHECK(w.first && w.send && g.AfterWin());
    w = g.OnWon(1, true);
    CHECK(!w.first && !w.send);
    w = g.OnWon(1, true);
    CHECK(!w.first && !w.send);
    // restart (reset start) clears the byte: a second win sends again, harmless to the idempotent AP side
    g.OnStart(StartKind::Reset);
    CHECK(!g.AfterWin());
    w = g.OnWon(0, true);
    CHECK(w.first && w.send);
    // what follows the win (queued next map) is refused once, then the gate is clear
    auto o = g.OnChange(Load(Ark, ChangeSrc::Queue), kT, a);
    CHECK(o.action == Action::Null && o.why == Why::AfterWin && !g.AfterWin());
    o = g.OnChange(Load(Ark, ChangeSrc::Queue), kT, a);
    CHECK(o.action == Action::Allow && o.why == Why::Unlocked);
    // quit-to-menu after the win: the flag is dropped, the next mission is not refused for it
    g.OnStart(StartKind::Load);
    g.OnWon(0, true);
    CHECK(g.AfterWin());
    CHECK(g.OnChange(Quit(), kT, a).why == Why::Quit && !g.AfterWin());
    CHECK(g.OnChange(Load(Sierra, ChangeSrc::Queue), kT, a).action == Action::Allow);
    // the next fresh load clears a leftover flag (the player restarted from the menu without a queued change)
    g.OnStart(StartKind::Load);
    g.OnWon(0, true);
    g.OnStart(StartKind::Load);
    CHECK(!g.AfterWin());
    // a win that does not arm: a cutscene mission, or a seed that does not play Halo 3 (arm = false)
    g.OnStart(StartKind::Load);
    w = g.OnWon(0, false);
    CHECK(w.first && !w.send && !g.AfterWin());
    CHECK(g.OnChange(Load(Sierra, ChangeSrc::Queue), kT, a).action == Action::Allow);
}

static void TestWonLatch() {
    gen3::LoadGate g;
    g.OnStart(StartKind::Load);
    // the engine byte unreadable (< 0): our own latch makes it once per start
    auto w = g.OnWon(-1, true);
    CHECK(w.first && w.send);
    w = g.OnWon(-1, true);
    CHECK(!w.first && !w.send);
    g.OnStart(StartKind::Reset);
    w = g.OnWon(-1, true);
    CHECK(w.first && w.send);
    // the engine says "first" (byte 0) even after our latch: engine truth wins (a revert restored the byte)
    w = g.OnWon(0, true);
    CHECK(w.first && w.send);
    // a byte of any other value is never first
    CHECK(!g.OnWon(2, true).first && !g.OnWon(255, true).first);
}

static void TestUnclassifiedStart() {
    // without the return-address anchors every start is "other": a start right after a locked change still counts as its load
    gen3::MissionAccess a;
    gen3::LoadGate g;
    g.OnChange(Load(Sierra, ChangeSrc::Other), kT, a);
    CHECK(g.OnStart(StartKind::Other) && g.QuitPending());
    // an unclassified start with nothing pending changes nothing
    gen3::LoadGate h;
    CHECK(!h.OnStart(StartKind::Other) && !h.QuitPending());
    // a reset start inside a locked load keeps it suppressed (the same load); a fresh unlocked load clears it
    CHECK(g.OnStart(StartKind::Reset));
    Report(a);
    g.OnChange(Load(Sierra, ChangeSrc::Queue), kT, a);
    CHECK(!g.OnStart(StartKind::Load));
    // the lock flag belongs to one change: a locked change followed by an allowed one forgets the lock
    gen3::MissionAccess b;
    Report(b);
    gen3::LoadGate k;
    k.OnChange(Load(CrowsNest, ChangeSrc::Checkpoint), kT, b);     // locked, quit-after-load
    k.OnChange(Load(Sierra, ChangeSrc::Queue), kT, b);             // the player picked something else
    CHECK(!k.OnStart(StartKind::Load) && !k.QuitPending());
}

static void TestReloadReset() {
    gen3::MissionAccess a;
    gen3::LoadGate g;
    g.OnChange(Load(Sierra, ChangeSrc::Checkpoint), kT, a);
    g.OnStart(StartKind::Load);
    Report(a);
    g.OnWon(0, true);
    g.OnChange(Load(Ark, ChangeSrc::Checkpoint), kT, a);          // pending lock of a load that never started
    CHECK(g.Suppressed() && g.QuitPending() && g.AfterWin());
    g.Reset();                                                     // detach / attach (ClearAnchors)
    CHECK(!g.Suppressed() && !g.QuitPending() && !g.AfterWin());
    CHECK(!g.OnStart(StartKind::Load) && !g.QuitPending());        // the old pending lock is gone too
    CHECK(g.OnWon(0, true).send);                                  // the won latch is gone
    // the access table is NOT part of the gate: it survives a reload (it lives outside the module)
    CHECK(a.State(3) == gen3::Report::On && a.Allowed(kT, 2));
    // attach-late (QA m5): a locked mission already running is marked locked and quits; an allowed one is left alone
    gen3::LoadGate l;
    l.OnAttachLate(true);
    CHECK(l.Suppressed() && l.QuitPending());
    gen3::LoadGate m;
    m.OnAttachLate(false);
    CHECK(!m.Suppressed() && !m.QuitPending());
}

static void TestHelpers() {
    CHECK(gen3::ParseNumberList("2,7,10") == (std::set<int>{ 2, 7, 10 }));
    CHECK(gen3::ParseNumberList("").empty() && gen3::ParseNumberList(nullptr).empty());
    CHECK(gen3::ParseNumberList("0,100,-3,x,5y,,7") == (std::set<int>{ 7 }));   // junk is skipped: a bad message can only lock more
    CHECK(gen3::ParseNumberList("99999999999999999999,3") == (std::set<int>{ 3 }));
    CHECK(gen3::ParseNumberList("1,1,1") == (std::set<int>{ 1 }));
    CHECK(gen3::ShellMayInject(5) && gen3::ShellMayInject(0x13) && gen3::ShellMayInject(23));
    CHECK(!gen3::ShellMayInject(0) && !gen3::ShellMayInject(1) && !gen3::ShellMayInject(0xD));
    CHECK(!gen3::ShellMayInject(2) && !gen3::ShellMayInject(3) && !gen3::ShellMayInject(4));   // QA B2 m5: not after exit / revert / restart
}

static void TestMissionSelectGate() {
    CHECK(!IsNonCeGameLabel("HALO: COMBAT EVOLVED ANNIVERSARY") && !IsNonCeGameLabel("Halo: Combat Evolved") && !IsNonCeGameLabel("HALO CE"));
    CHECK(IsNonCeGameLabel("HALO 2: ANNIVERSARY") && IsNonCeGameLabel("HALO 3") && IsNonCeGameLabel("halo 3") && IsNonCeGameLabel("HALO 3: ODST"));
    // real MCC labels (playtest): "HALO 3 ODST" is non-CE, "HALO: CE ANNIVERSARY" is CE
    CHECK(IsNonCeGameLabel("HALO 3 ODST") && !IsNonCeGameLabel("HALO: CE ANNIVERSARY"));
    // the apworld's plain filler (item id 1) is a known no-op, not an unknown item
    CHECK(IsFillerItem(1) && !IsFillerItem(0) && !IsFillerItem(101000) && !IsFillerItem(90001));
    CHECK(IsNonCeGameLabel("HALO: REACH") && IsNonCeGameLabel("HALO 4") && IsNonCeGameLabel("Halo Reach"));
    CHECK(!IsNonCeGameLabel("CROSS-GAME") && !IsNonCeGameLabel("") && !IsNonCeGameLabel(nullptr) && !IsNonCeGameLabel("QUICKSTART"));
    // an unknown label keeps today's behaviour: the filter runs (CE must never lose its locks to a label surprise)
    CHECK(!IsNonCeGameLabel("HALO") && !IsNonCeGameLabel("CAMPAIGN"));
    char longLabel[200];
    std::memset(longLabel, 'A', sizeof(longLabel));
    longLabel[199] = 0;
    CHECK(!IsNonCeGameLabel(longLabel));                                // bounded read
    CHECK(CeFilterMayRun(19, false) && CeFilterMayRun(25, false));      // CE list: as before
    CHECK(!CeFilterMayRun(14, false) && !CeFilterMayRun(18, false));    // screens up to 18 never were the mission list
    CHECK(!CeFilterMayRun(19, true) && !CeFilterMayRun(30, true));      // another game selected: never filtered
}

// The observed win path (user session 2026-12-02): revert (end-of-mission, not a death) -> shell 5 -> won -> IMMEDIATELY a queued change to the
// next map. The check of the finished mission must already be out, and the auto-advance is refused the same way as a locked menu load.
static void TestWinIntoNextMission() {
    gen3::MissionAccess a;
    Report(a);                                            // Sierra 117 unlocked, Crows Nest (3020) locked
    gen3::LoadGate g;
    g.OnChange(Load(Sierra, ChangeSrc::Queue), kT, a);
    CHECK(!g.OnStart(StartKind::Load));
    auto w = g.OnWon(0, true);                            // DetourWon: MISSION_COMPLETE goes out here, before any change
    CHECK(w.first && w.send);
    auto o = g.OnChange(Load(CrowsNest, ChangeSrc::Queue), kT, a);
    CHECK(o.action == Action::Null && o.locked && o.why == Why::Locked);   // locked next mission: refused (native return to the menu)
    CHECK(!g.AfterWin());                                 // consumed: the player's next menu load is judged on its own
    CHECK(g.OnChange(Load(CrowsNest, ChangeSrc::Queue), kT, a).action == Action::Null);   // still locked
    // an unlocked next mission is refused too (quit after complete, CE precedent); the check was already sent
    gen3::LoadGate h;
    h.OnChange(Load(Sierra, ChangeSrc::Queue), kT, a);
    h.OnStart(StartKind::Load);
    CHECK(h.OnWon(0, true).send);
    o = h.OnChange(Load(Ark, ChangeSrc::Queue), kT, a);
    CHECK(o.action == Action::Null && o.why == Why::AfterWin && !o.locked);
    // before the launcher reported, the same auto-advance is refused (fail closed) and the completion was never sent from a locked load
    gen3::MissionAccess none;
    gen3::LoadGate k;
    k.OnChange(Load(Sierra, ChangeSrc::Checkpoint), kT, none);
    CHECK(k.OnStart(StartKind::Load));
    CHECK(!k.OnWon(0, true).send);
}

// QA B2 m1 / m2 / m9: the quit deadline exists whenever the pending flag does; the injection waits for it and is retried once.
static void TestQuitTiming() {
    gen3::MissionAccess a;
    gen3::LoadGate g;
    g.OnChange(Load(Sierra, ChangeSrc::Checkpoint), kT, a);
    CHECK(g.OnStart(StartKind::Load, 10000) && g.QuitPending());
    CHECK(!g.TakeQuit(10000) && !g.TakeQuit(10000 + gen3::kQuitSettleMs - 1));     // never at once, whatever the worker reads
    CHECK(g.QuitPending());                                                        // a too-early ask changes nothing
    CHECK(g.TakeQuit(10000 + gen3::kQuitSettleMs));                                // first injection
    CHECK(g.QuitPending() && !g.TakeQuit(10000 + gen3::kQuitSettleMs + 1));        // still in the mission: pending, retry later
    CHECK(g.TakeQuit(10000 + gen3::kQuitSettleMs + gen3::kQuitRetryMs));          // the one retry
    CHECK(!g.QuitPending() && !g.TakeQuit(1ull << 40));                            // never a third
    // the engine quits by itself in between: no retry
    gen3::LoadGate h;
    h.OnChange(Load(Sierra, ChangeSrc::Checkpoint), kT, a);
    h.OnStart(StartKind::Load, 0);
    CHECK(h.TakeQuit(gen3::kQuitSettleMs));
    h.OnChange(Quit(), kT, a);
    CHECK(!h.QuitPending() && !h.TakeQuit(1ull << 40));
    // attach-late arms the same way
    gen3::LoadGate l;
    l.OnAttachLate(true, 500);
    CHECK(!l.TakeQuit(500) && l.TakeQuit(500 + gen3::kQuitSettleMs));
    // a fresh locked load re-arms the tries
    gen3::LoadGate m;
    m.OnChange(Load(Sierra, ChangeSrc::Checkpoint), kT, a);
    m.OnStart(StartKind::Load, 0); m.TakeQuit(gen3::kQuitSettleMs); m.TakeQuit(1ull << 40);
    m.OnChange(Load(Sierra, ChangeSrc::Checkpoint), kT, a);
    m.OnStart(StartKind::Load, 100000);
    CHECK(m.QuitPending() && !m.TakeQuit(100000) && m.TakeQuit(100000 + gen3::kQuitSettleMs));
}

// D9 (user 2026-12-02): after the FIRST win in a pool mission the auto-advance is always refused (back to the menu), whatever follows: an
// unlocked mission, a locked one, the Epilogue. The completion check goes first. Only the native queued path is touched.
static void TestD9AlwaysMenuAfterWin() {
    gen3::MissionAccess a;
    Report(a);
    a.AddItem(303000);                                    // Crows Nest unlocked too
    for (int next : { CrowsNest, Ark, Halo, Epilogue, Arrival }) {
        gen3::LoadGate g;
        g.OnChange(Load(Sierra, ChangeSrc::Queue), kT, a);
        g.OnStart(StartKind::Load);
        CHECK(g.OnWon(0, true).send);                     // completion first
        auto o = g.OnChange(Load(next, ChangeSrc::Queue), kT, a);
        CHECK(o.action == Action::Null);
        CHECK(!g.AfterWin());                             // one refusal per win: the player's next menu pick is judged on its own
    }
    gen3::LoadGate g;
    g.OnChange(Load(Sierra, ChangeSrc::Queue), kT, a);
    g.OnStart(StartKind::Load);
    g.OnWon(0, true);
    g.OnWon(1, true);                                     // a repeated call is not a new win and changes nothing
    CHECK(g.OnChange(Load(CrowsNest, ChangeSrc::Queue), kT, a).why == Why::AfterWin);
    CHECK(g.OnChange(Load(CrowsNest, ChangeSrc::Queue), kT, a).action == Action::Allow);
    // a cutscene win (Arrival) or a seed without Halo 3 never arms it
    gen3::LoadGate c;
    c.OnStart(StartKind::Load);
    c.OnWon(0, false);
    CHECK(c.OnChange(Load(Sierra, ChangeSrc::Queue), kT, a).action == Action::Allow);
}

// ---- Halo: Reach row (8.REACH.B, ADR-007 Reach addendum): the same rules on digit 6 / map ids 5005..5080 ----
static const gen3::Traits kR = { "REACH", 6, 1, "levels\\solo\\", kReachMissions, sizeof(kReachMissions) / sizeof(kReachMissions[0]) };
enum : int { NobleActual = 5005, Winter = 5010, Sword = 5020, Nightfall = 5030, Tip = 5035, Pillar = 5070, Credits = 5075, LoneWolf = 5080, ReachFirefight = 7010 };

static void TestReachRow() {
    char buf[160];
    gen3::FormatMissionLoad(buf, sizeof(buf), kR, *gen3::FindByMap(kR, Winter), 2);
    CHECK(std::strcmp(buf, "MISSION_LOAD: path='levels\\solo\\m10\\m10' diff=2") == 0);
    gen3::FormatMissionLoad(buf, sizeof(buf), kR, *gen3::FindByMap(kR, LoneWolf), 3);
    CHECK(std::strcmp(buf, "MISSION_LOAD: path='levels\\solo\\m70_bonus\\m70_bonus' diff=3") == 0);
    CHECK(gen3::FindByN(kR, 10)->mapId == Pillar && gen3::FindByN(kR, 12)->mapId == LoneWolf && !gen3::FindByN(kR, 13));
    int pool = 0;
    for (const auto& r : kReachMissions) pool += gen3::IsPool(r) ? 1 : 0;
    CHECK(pool == 9);
    int d = 0, n = 0;
    CHECK(gen3::MissionAccess::Decode(610000, &d, &n) && d == 6 && n == 10);

    gen3::MissionAccess a;
    CHECK(!a.Allowed(kR, 2) && a.Allowed(kR, 1) && a.Allowed(kR, 11) && a.Allowed(kR, 12));   // fail closed; always-open maps never locked
    CHECK(a.AddItem(602000));
    a.SetCompleted(6, {});
    a.SetFinal(6, 10);
    CHECK(a.Allowed(kR, 2) && !a.Allowed(kR, 3) && !a.Allowed(kR, 10) && a.Allowed(kR, 12));
    a.SetCompleted(6, { 2, 3, 4, 5, 6, 7, 8, 9 });
    CHECK(a.Allowed(kR, 10));                              // the final opens when every other pool mission is complete (Lone Wolf is not one)
    gen3::MissionAccess h3a;                               // another game's state never leaks across digits
    h3a.AddItem(302000); h3a.SetFinal(3, 10);
    CHECK(h3a.State(6) == gen3::Report::Unknown && !h3a.Allowed(kR, 2));
    gen3::MissionAccess off;
    off.SetOff(6);
    CHECK(off.Allowed(kR, 2) && off.Allowed(kR, 10));
}

static void TestReachLock() {
    gen3::MissionAccess a;
    a.AddItem(602000);
    a.SetCompleted(6, {});
    a.SetFinal(6, 10);
    // queued path (MCC mission start: ret a2e6a): locked = NULL; unlocked = allow; always-open maps = allow
    auto o = gen3::Evaluate(Load(Sword, ChangeSrc::Queue), kR, a, false);
    CHECK(o.action == Action::Null && o.locked && o.why == Why::Locked && o.n == 3);
    CHECK(gen3::Evaluate(Load(Winter, ChangeSrc::Queue), kR, a, false).action == Action::Allow);
    for (int m : { NobleActual, Credits, LoneWolf }) CHECK(gen3::Evaluate(Load(m, ChangeSrc::Queue), kR, a, false).why == Why::Cutscene);
    // checkpoint path: never NULL (its result is used), load then quit
    CHECK(gen3::Evaluate(Load(Sword, ChangeSrc::Checkpoint), kR, a, false).action == Action::QuitAfterLoad);
    // Firefight / multiplayer / another game's campaign id: untouched
    CHECK(gen3::Evaluate(Load(ReachFirefight, ChangeSrc::Queue), kR, a, false).why == Why::UnknownMap);
    CHECK(gen3::Evaluate(Load(Sword, ChangeSrc::Queue, 1, 2), kR, a, false).why == Why::NotCampaign);
    CHECK(gen3::Evaluate(Load(Sword, ChangeSrc::Queue, 2, 1), kR, a, false).action == Action::Allow);
    CHECK(gen3::Evaluate(Quit(), kR, a, false).why == Why::Quit);
    // unreported seed: every pool map locked, always-open maps open (D7)
    gen3::MissionAccess none;
    CHECK(gen3::Evaluate(Load(Winter, ChangeSrc::Queue), kR, none, false).why == Why::LockedUnreported);
    CHECK(gen3::Evaluate(Load(LoneWolf, ChangeSrc::Queue), kR, none, false).action == Action::Allow);
    // D9: after the first win in a pool map the queued advance is refused (Winter -> Sword is unlocked here, still refused); Lone Wolf / Credits wins never arm
    gen3::LoadGate g;
    g.OnChange(Load(Winter, ChangeSrc::Queue), kR, a);
    g.OnStart(StartKind::Load);
    CHECK(g.OnWon(0, true).send);
    a.AddItem(603000);
    CHECK(g.OnChange(Load(Sword, ChangeSrc::Queue), kR, a).why == Why::AfterWin);
    gen3::LoadGate w;
    w.OnChange(Load(LoneWolf, ChangeSrc::Queue), kR, a);
    w.OnStart(StartKind::Load);
    CHECK(!w.OnWon(0, false).send);
    CHECK(w.OnChange(Load(Winter, ChangeSrc::Queue), kR, a).action == Action::Allow);
    // a locked load that was let through sends nothing (D7)
    gen3::LoadGate l;
    l.OnChange(Load(Nightfall, ChangeSrc::Checkpoint), kR, a);
    CHECK(l.OnStart(StartKind::Load, 0) && l.Suppressed() && !l.OnWon(0, true).send);
}

// ---- Halo 3: ODST row (8.ODST.B, ADR-007 ODST B addendum): digit 5, map ids 4100..6150, hub always open, Firefight untouched ----
static const gen3::Traits kO = { "ODST", 5, 1, "levels\\atlas\\", kOdstMissions, sizeof(kOdstMissions) / sizeof(kOdstMissions[0]), 5000 };
enum : int { PrepareToDrop = 4100, Hub = 5000, Tayari = 6100, Uplift = 6110, Kikowani = 6150, DataHive = 5200, Coastal = 5300, OdstEpilogue = 4200 };

static gen3::ChangeIn OLoad(int map, ChangeSrc src, int surv = 0) {
    gen3::ChangeIn in = Load(map, src);
    in.excluded = surv != 0;   // what DetourChange sets for the survival flag
    return in;
}

static void TestOdstRow() {
    char buf[160];
    gen3::FormatMissionLoad(buf, sizeof(buf), kO, *gen3::FindByMap(kO, Tayari), 3);
    CHECK(std::strcmp(buf, "MISSION_LOAD: path='levels\\atlas\\sc100\\sc100' diff=3") == 0);
    gen3::FormatMissionLoad(buf, sizeof(buf), kO, *gen3::FindByMap(kO, Hub), 0);
    CHECK(std::strcmp(buf, "MISSION_LOAD: path='levels\\atlas\\h100\\h100' diff=0") == 0);
    int pool = 0;
    for (const auto& r : kOdstMissions) pool += gen3::IsPool(r) ? 1 : 0;
    CHECK(pool == 8 && gen3::FindByN(kO, 2)->mapId == Hub && !gen3::FindByN(kO, 12));
    int d = 0, n = 0;
    CHECK(gen3::MissionAccess::Decode(504000, &d, &n) && d == 5 && n == 4);

    gen3::MissionAccess a;
    CHECK(!a.Allowed(kO, 3) && a.Allowed(kO, 1) && a.Allowed(kO, 2) && a.Allowed(kO, 11));   // fail closed; hub and cutscenes never locked
    CHECK(a.AddItem(503000) && a.AddItem(502000));                                          // the hub's Access item changes nothing
    a.SetCompleted(5, {});
    a.SetFinal(5, 10);
    CHECK(a.FinalN(5) == 10 && a.FinalN(6) == 0);
    CHECK(a.Allowed(kO, 3) && !a.Allowed(kO, 4) && !a.Allowed(kO, 10) && a.Allowed(kO, 2));
    a.SetCompleted(5, { 3, 4, 5, 6, 7, 8, 9 });
    CHECK(a.Allowed(kO, 10));                              // the final opens when every other POOL mission is complete (the hub is not one)
    gen3::MissionAccess off;
    off.SetOff(5);
    CHECK(off.Allowed(kO, 3) && off.Allowed(kO, 10));
    gen3::MissionAccess hf;                                // the hub as the final: nothing else becomes the final, the hub stays open
    hf.SetCompleted(5, {});
    hf.SetFinal(5, 2);
    CHECK(hf.Allowed(kO, 2) && !hf.Allowed(kO, 3) && !hf.Allowed(kO, 10));
    // the hub-final goal gate (QA ODST B M2): every one of the 8 pool missions completed; unreported / off = false
    gen3::MissionAccess ap;
    CHECK(!ap.AllPoolCompleted(kO));
    ap.SetFinal(5, 2);
    ap.SetCompleted(5, { 3, 4, 5, 6, 7, 8, 9 });                       // 7 of 8
    CHECK(!ap.AllPoolCompleted(kO));
    ap.SetCompleted(5, { 3, 4, 5, 6, 7, 8, 9, 10 });
    CHECK(ap.AllPoolCompleted(kO));
    gen3::MissionAccess apOff;
    apOff.SetOff(5);
    CHECK(!apOff.AllPoolCompleted(kO));
}

static void TestOdstLock() {
    gen3::MissionAccess a;
    a.AddItem(503000);
    a.SetCompleted(5, {});
    a.SetFinal(5, 10);
    // queued path (every ODST load, V in the 12-04 telemetry): hub -> locked flashback = NULL; unlocked = allow; hub / cutscenes = allow
    auto o = gen3::Evaluate(OLoad(Uplift, ChangeSrc::Queue), kO, a, false);
    CHECK(o.action == Action::Null && o.locked && o.why == Why::Locked && o.n == 4);
    CHECK(gen3::Evaluate(OLoad(Tayari, ChangeSrc::Queue), kO, a, false).action == Action::Allow);
    for (int m : { PrepareToDrop, Hub, OdstEpilogue }) CHECK(gen3::Evaluate(OLoad(m, ChangeSrc::Queue), kO, a, false).why == Why::Cutscene);
    CHECK(gen3::Evaluate(OLoad(Coastal, ChangeSrc::Queue), kO, a, false).action == Action::Null);   // the final stays shut
    // checkpoint path: never NULL; the load finishes and nothing is injected (DLL: log only)
    CHECK(gen3::Evaluate(OLoad(Uplift, ChangeSrc::Checkpoint), kO, a, false).action == Action::QuitAfterLoad);
    // Firefight (mode 1 on the campaign maps, survival flag) and other campaigns / modes: untouched, whatever is locked
    for (int m : { Uplift, Kikowani, Hub }) CHECK(gen3::Evaluate(OLoad(m, ChangeSrc::Queue, 1), kO, a, false).why == Why::NotCampaign);
    CHECK(gen3::Evaluate(OLoad(Uplift, ChangeSrc::Queue, 1), kO, a, false).action == Action::Allow);
    CHECK(gen3::Evaluate(Load(Uplift, ChangeSrc::Queue, 1, 2), kO, a, false).why == Why::NotCampaign);
    CHECK(gen3::Evaluate(OLoad(1234, ChangeSrc::Queue), kO, a, false).why == Why::UnknownMap);
    CHECK(gen3::Evaluate(Quit(), kO, a, false).why == Why::Quit);
    // a mode-3 "mainmenu" options block (the queued quit MCC sends): readable, mode 3 -> a quit, never locked
    CHECK(gen3::Evaluate(Load(-1, ChangeSrc::Queue, 3, -1), kO, a, false).why == Why::Quit);
    // unreported seed: every pool map locked, hub and cutscenes open (D7)
    gen3::MissionAccess none;
    CHECK(gen3::Evaluate(OLoad(Tayari, ChangeSrc::Queue), kO, none, false).why == Why::LockedUnreported);
    CHECK(gen3::Evaluate(OLoad(Hub, ChangeSrc::Queue), kO, none, false).action == Action::Allow);
    // D9: the first level_advance in a pool map arms it (OnWon(0, true)); the queued return load is refused even when unlocked; the hub never arms
    gen3::LoadGate g;
    g.OnChange(OLoad(Tayari, ChangeSrc::Queue), kO, a);
    g.OnStart(StartKind::Load);
    CHECK(g.OnWon(0, true).send);
    // user 2026-12-09 (#41 e): the flashback -> hub return is exempt from D9 and loads; the hub never stays armed
    CHECK(g.OnChange(OLoad(Hub, ChangeSrc::Queue), kO, a).action == Action::Allow);
    g.OnStart(StartKind::Load);
    CHECK(g.OnChange(OLoad(Uplift, ChangeSrc::Queue), kO, a).action == Action::Null);   // the next exit from the hub is still lock-checked
    CHECK(g.OnChange(OLoad(Tayari, ChangeSrc::Queue), kO, a).action == Action::Allow);
    // D9 stays for the other ODST paths: Data Hive -> Coastal Highway -> Epilogue
    gen3::MissionAccess all;
    all.SetOff(5);                                                       // everything open: only D9 can refuse
    gen3::LoadGate dh;
    dh.OnChange(OLoad(DataHive, ChangeSrc::Queue), kO, a);
    dh.OnStart(StartKind::Load);
    dh.OnWon(0, true);
    CHECK(dh.OnChange(OLoad(Coastal, ChangeSrc::Queue), kO, all).why == Why::AfterWin);
    gen3::LoadGate co;
    co.OnWon(0, true);
    CHECK(co.OnChange(OLoad(OdstEpilogue, ChangeSrc::Queue), kO, all).why == Why::AfterWin);
    CHECK(kT.d9OpenMap == -1 && kR.d9OpenMap == -1);                    // H3 / Reach rows have no exemption
    gen3::LoadGate h;
    h.OnChange(OLoad(Hub, ChangeSrc::Queue), kO, a);
    h.OnStart(StartKind::Load);
    CHECK(!h.OnWon(0, false).send);                                       // the hub's flashback entry is no completion
    CHECK(h.OnChange(OLoad(Tayari, ChangeSrc::Queue), kO, a).action == Action::Allow);
    // a later level_advance of the same load (n > 1: was = 1) never sends or re-arms
    gen3::LoadGate r;
    r.OnChange(OLoad(Tayari, ChangeSrc::Queue), kO, a);
    r.OnStart(StartKind::Load);
    CHECK(!r.OnWon(1, true).send && !r.AfterWin());
    // a locked load that was let through sends nothing (D7)
    gen3::LoadGate l;
    l.OnChange(OLoad(Uplift, ChangeSrc::Checkpoint), kO, a);
    CHECK(l.OnStart(StartKind::Load, 0) && l.Suppressed() && !l.OnWon(0, true).send);
}

int main() {
    TestOdstRow();
    TestOdstLock();
    TestReachRow();
    TestReachLock();
    TestTable();
    TestDecode();
    TestFailClosed();
    TestAllowed();
    TestEvaluate();
    TestFailClosedSession();
    TestUnlockedSession();
    TestWonLatch();
    TestWinIntoNextMission();
    TestQuitTiming();
    TestD9AlwaysMenuAfterWin();
    TestUnclassifiedStart();
    TestReloadReset();
    TestHelpers();
    TestMissionSelectGate();
    std::printf("gen3_lock: %d checks, %d failed\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
