// Plain C++ tests for the CE effect queue (hooks/effect_queue.h, ADR-005): hold rules, rate limit, timers, mission change.
#include "hooks/effect_queue.h"

#include <cstdio>
#include <string_view>

using namespace haloap::fx;

static int g_checks = 0;
static int g_failures = 0;
#define CHECK(cond) do { ++g_checks; if (!(cond)) { ++g_failures; \
    std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); } } while (0)

static Gate Playing() { Gate g; g.inMission = true; g.engineReady = true; g.game = Game::Ce; return g; }

int main() {
    // message parser
    CHECK(ParseEffectMessage("EFFECT: 81001 5")->first == 81001);
    CHECK(ParseEffectMessage("EFFECT: 81001 5")->second == 5);
    CHECK(!ParseEffectMessage("EFFECT: 81001"));
    CHECK(!ParseEffectMessage("EFFECT: 81001 5 7"));
    CHECK(!ParseEffectMessage("EFFECT: 81001 -1"));
    CHECK(!ParseEffectMessage("EFFECT: x 1"));
    CHECK(!ParseEffectMessage("EFFECT:81001 1"));
    CHECK(!ParseEffectMessage("EFFECT: 99999999999 1"));
    CHECK(!ParseEffectMessage("ITEM_RECIVED: 81001 1"));

    // table sanity (ADR-006): unique slots, one cell per (slot, game), every slot has a CE cell for now, timed slots have undo + group
    // in every cell, one-shots have neither
    for (size_t i = 0; i < kSlotCount; i++) {
        const SlotDef& sl = kSlots[i];
        for (size_t j = i + 1; j < kSlotCount; j++) CHECK(sl.id != kSlots[j].id);
        CHECK(sl.id >= 81000 && sl.id < 82000);
        CHECK(sl.durationMs == 0 || sl.group[0]);
        CHECK(FindCell(sl.id, Game::Ce) != nullptr);
        const bool h2Slot = sl.id == 81001 || sl.id == 81011 || sl.id == 81013 || sl.id == 81101 ||   // F3a: the four HaloScript H2 cells
                            sl.id == 81012 || sl.id == 81014 || sl.id == 81108 || sl.id == 81109 || sl.id == 81110 || sl.id == 81112;  // F3b: the six skull cells
        CHECK((FindCell(sl.id, Game::H2) != nullptr) == h2Slot);
        const bool reachSlot = sl.id == 81001 || sl.id == 81011 || sl.id == 81013 || sl.id == 81101 ||   // FX.R1: Tier A (HaloScript through the gen3 post channel)
                               sl.id == 81012 || sl.id == 81014 || sl.id == 81108 || sl.id == 81109 || sl.id == 81110 || sl.id == 81112;   // FX.R2: the six timed skulls
        CHECK((FindCell(sl.id, Game::Reach) != nullptr) == reachSlot);
    }
    for (size_t i = 0; i < kCellCount; i++) {
        const CellDef& c = kCells[i];
        const SlotDef* sl = FindSlot(c.id);
        CHECK(sl != nullptr && c.game != Game::None);
        for (size_t j = i + 1; j < kCellCount; j++) CHECK(!(c.id == kCells[j].id && c.game == kCells[j].game));
        const bool skull = std::string_view(c.apply).substr(0, 6) == "skull:";  // F2b: timed skulls (cells checked in test_skull_live.cpp)
        CHECK(c.apply[0] == '(' || std::string_view(c.apply).substr(0, 7) == "native:" || skull);  // phase B rows run native ops
        if (c.apply[0] == 'n') CHECK(sl && sl->durationMs == 0 && !c.undo[0]);  // native cells are one-shots
        if (sl && sl->durationMs > 0) CHECK(c.undo[0] == '(' || (skull && c.undo[0] == 's'));
        else CHECK(!c.undo[0]);
    }

    // add: duplicates, unknown ids, capacity
    {
        EffectQueue q;
        CHECK(q.Add(81001, 1) == Enqueue::Queued);
        CHECK(q.Add(81001, 1) == Enqueue::Duplicate);
        CHECK(q.Add(81011, 1) == Enqueue::Duplicate);  // the index identifies the item
        CHECK(q.Add(12345, 2) == Enqueue::UnknownId);
        CHECK(q.Add(81002, 3) == Enqueue::UnknownId);                  // retired (QA M2): no command, never generated
        // (the 64 limit can no longer be reached with 15 slots: a second index of a pending slot merges, see below)
        for (int i = 10; i < 10 + 63; i++) CHECK(q.Add(81001, i) == Enqueue::Merged);
        CHECK(q.Pending() == 1);
    }

    // held while not in a mission or engine not ready; applied after the settle delay; never twice
    {
        EffectQueue q;
        q.Add(81001, 1);
        Gate menu;
        CHECK(q.Tick(1000, menu).empty());
        Gate noEngine = Playing(); noEngine.engineReady = false;
        CHECK(q.Tick(2000, noEngine).empty());
        CHECK(q.Tick(3000, Playing()).empty());                       // in a mission since 2000 (engine not ready then): settling
        CHECK(q.Tick(2000 + kSettleMs - 1, Playing()).empty());
        auto a = q.Tick(2000 + kSettleMs, Playing());
        CHECK(a.size() == 1 && a[0].kind == Action::Apply && a[0].id == 81001 && a[0].index == 1);
        CHECK(!a.empty() && a[0].command == FindCell(81001, Game::Ce)->apply);
        CHECK(q.Tick(2000 + kSettleMs + 100, Playing()).empty());
        CHECK(q.Pending() == 0);
        CHECK(q.Add(81001, 1) == Enqueue::AlreadyApplied);            // applied once, never again after a re-send (caller re-acks)
    }

    // dead / cutscene hold the apply (not the timer expiry)
    {
        EffectQueue q;
        q.Add(81001, 1);
        q.Tick(0, Playing());
        Gate dead = Playing(); dead.alive = false;
        CHECK(q.Tick(20000, dead).empty());
        Gate cs = Playing(); cs.cutscene = true;
        CHECK(q.Tick(21000, cs).empty());
        CHECK(q.Pending() == 1);
        CHECK(q.Tick(22000, Playing()).size() == 1);
    }

    // rate limit: one effect per 10 s
    {
        EffectQueue q;
        q.Tick(0, Playing());
        q.Add(81001, 1); q.Add(81011, 2); q.Add(81013, 3);
        uint64_t t = kSettleMs;
        CHECK(q.Tick(t, Playing()).size() == 1);
        CHECK(q.Tick(t + kMinGapMs - 1, Playing()).empty());
        auto a = q.Tick(t + kMinGapMs, Playing());
        CHECK(a.size() == 1 && a[0].index == 2);                      // FIFO
        CHECK(q.Tick(t + 2 * kMinGapMs, Playing())[0].index == 3);
    }

    // traps wait longer after a load; a good item behind them may go first
    {
        EffectQueue q;
        q.Tick(0, Playing());
        q.Add(81101, 1);   // trap
        q.Add(81012, 2);   // good
        auto a = q.Tick(kSettleMs, Playing());
        CHECK(a.size() == 1 && a[0].index == 2);
        static_assert(kSettleMs + kMinGapMs >= kTrapSettleMs, "test timing");
        auto b = q.Tick(kSettleMs + kMinGapMs, Playing());
        CHECK(b.size() == 1 && b[0].index == 1);
        EffectQueue r;                                                 // only a trap queued: held until the trap settle
        r.Tick(0, Playing());
        r.Add(81101, 1);
        CHECK(r.Tick(kTrapSettleMs - 1, Playing()).empty());
        CHECK(r.Tick(kTrapSettleMs, Playing()).size() == 1);
    }

    // timed effect: undo at expiry, undo not blocked by the rate limit
    {
        EffectQueue q;
        q.Tick(0, Playing());
        q.Add(81012, 1);
        auto a = q.Tick(kSettleMs, Playing());
        CHECK(a.size() == 1 && q.ActiveTimers() == 1);
        CHECK(q.Tick(kSettleMs + 29999, Playing()).empty());
        q.Add(81001, 2);
        auto u = q.Tick(kSettleMs + 30000, Playing());
        CHECK(u.size() == 2 && u[0].kind == Action::Undo && u[0].command == "skull:bandana:off");
        CHECK(u[1].kind == Action::Apply);
        CHECK(q.ActiveTimers() == 0);
        CHECK(q.Tick(kSettleMs + 60000, Playing()).empty());          // the undo is sent once
    }

    // same group replaces: moon gravity then heavy gravity -> one timer, the later one, one undo
    {
        EffectQueue q;
        q.Tick(0, Playing());
        q.Add(81013, 1); q.Add(81104, 2);
        CHECK(q.Tick(kSettleMs, Playing()).size() == 1);               // moon at 8000 (expires 38000 if kept)
        uint64_t t2 = kSettleMs + kMinGapMs;                           // heavy at 18000 (expires 38000 too: pick distinct)
        CHECK(q.Tick(t2, Playing()).size() == 1 && q.ActiveTimers() == 1);
        CHECK(q.Tick(t2 + 19999, Playing()).empty());
        auto u = q.Tick(t2 + 20000, Playing());
        CHECK(u.size() == 1 && u[0].command == "(physics_constants_reset)" && u[0].kind == Action::Undo);
        auto re = q.Tick(t2 + 30000, Playing());                       // QA M1: neutral state is re-asserted while nothing runs
        CHECK(re.size() == 1 && re[0].kind == Action::Reassert && re[0].command == "(physics_constants_reset)");
        CHECK(q.Tick(t2 + 30000 + kReassertMs - 1, Playing()).empty());
        CHECK(q.Tick(t2 + 30000 + kReassertMs, Playing()).size() == 1);
    }

    // QA M1: re-assert only after a gravity/speed effect, only for that mission, once more in the next mission
    {
        EffectQueue q;
        q.Tick(0, Playing());
        for (uint64_t t = kSettleMs; t < kSettleMs + 60000; t += 1000) {  // no state effect ever: nothing is re-asserted
            CHECK(q.Tick(t, Playing()).empty());
        }
        EffectQueue s;
        s.Tick(0, Playing());
        s.Add(81105, 1);                                                // slow motion, trap, 15 s
        uint64_t t = kTrapSettleMs;
        CHECK(s.Tick(t, Playing()).size() == 1);
        CHECK(s.Tick(t + 14999, Playing()).empty());                    // while active: nothing
        auto u = s.Tick(t + 15000, Playing());
        CHECK(u.size() == 1 && u[0].kind == Action::Undo && u[0].command == "(game_speed 1)");
        CHECK(s.Tick(t + 15000 + kReassertMs - 1, Playing()).empty());
        auto re = s.Tick(t + 15000 + kReassertMs, Playing());
        CHECK(re.size() == 1 && re[0].kind == Action::Reassert && re[0].command == "(game_speed 1)");
        s.OnMissionLoad(t + 40000);                                     // next mission: stops, then one cleanup after the settle
        CHECK(s.Tick(t + 40000 + 1000, Playing()).empty());
        auto c = s.Tick(t + 40000 + kSettleMs, Playing());
        CHECK(c.size() == 1 && c[0].kind == Action::Cleanup && c[0].command == "(game_speed 1)");
        CHECK(s.Tick(t + 40000 + kSettleMs + 3 * kReassertMs, Playing()).empty());  // not re-asserted again in that mission
        CHECK(s.Tick(0 + 1, Gate()).empty());                           // never in the menu
    }

    // QA m1/m2: a failed post changes nothing: apply is retried (front of the queue, gap not consumed), an undo is kept
    {
        EffectQueue q;
        q.Tick(0, Playing());
        q.Add(81012, 1); q.Add(81001, 2);
        auto a = q.Tick(kSettleMs, Playing());
        CHECK(a.size() == 1 && q.ActiveTimers() == 1);
        q.Failed(a[0], kSettleMs);
        CHECK(q.ActiveTimers() == 0 && q.Pending() == 2 && !q.Applied(1));
        CHECK(q.Tick(kSettleMs + kRetryMs - 1, Playing()).empty());
        auto b = q.Tick(kSettleMs + kRetryMs, Playing());
        CHECK(b.size() == 1 && b[0].index == 1);                        // same item again, still first, no 10 s gap wait
        q.Tick(kSettleMs + kRetryMs, Playing());
        auto e = q.Tick(kSettleMs + kRetryMs + 30000, Playing());
        CHECK(e.size() >= 1 && e[0].kind == Action::Undo);
        q.Failed(e[0], kSettleMs + kRetryMs + 30000);                   // undo failed: kept and re-sent
        CHECK(q.DeferredUndos() == 1);
        auto again = q.Tick(kSettleMs + kRetryMs + 30000 + kRetryMs, Playing());
        bool found = false;
        for (auto& x : again) if (x.kind == Action::Cleanup && x.command == "skull:bandana:off") found = true;
        CHECK(found);
    }

    // leaving the mission voids the timers; the undo runs once in the next mission after the settle delay
    {
        EffectQueue q;
        q.Tick(0, Playing());
        q.Add(81105, 1);
        q.Tick(kTrapSettleMs, Playing());
        CHECK(q.ActiveTimers() == 1);
        Gate menu;
        CHECK(q.Tick(kTrapSettleMs + 1000, menu).empty());
        CHECK(q.ActiveTimers() == 0 && q.DeferredUndos() == 1);
        CHECK(q.Tick(kTrapSettleMs + 60000, menu).empty());           // nothing while in the menu, no stale expiry
        uint64_t n = kTrapSettleMs + 70000;
        CHECK(q.Tick(n, Playing()).empty());
        auto c = q.Tick(n + kSettleMs, Playing());
        CHECK(c.size() == 1 && c[0].kind == Action::Cleanup && c[0].command == "(game_speed 1)");
        CHECK(q.Tick(n + kSettleMs + 100, Playing()).empty());
    }

    // a reload while still "in mission" (restart): timers void, settle restarts, pending stays queued
    {
        EffectQueue q;
        q.Tick(0, Playing());
        q.Add(81011, 1);
        q.Tick(kSettleMs, Playing());
        q.Add(81001, 2);
        q.OnMissionLoad(kSettleMs + 1000);
        CHECK(q.ActiveTimers() == 0 && q.DeferredUndos() == 1 && q.Pending() == 1);
        CHECK(q.Tick(kSettleMs + 2000, Playing()).empty());
        auto a = q.Tick(kSettleMs + kMinGapMs, Playing());
        CHECK(a.size() == 2 && a[0].kind == Action::Cleanup && a[1].kind == Action::Apply);
    }

    // clock skew across threads must not look like "long ago"
    {
        EffectQueue q;
        q.OnMissionLoad(5000);
        q.Add(81001, 1);
        CHECK(q.Tick(4990, Playing()).empty());
    }

    // ADR-006 5 merge: a pending slot absorbs new indexes; one-shots collapse, the merged index is accounted for (acked by the caller)
    {
        EffectQueue q;
        q.Tick(0, Playing());
        CHECK(q.Add(81001, 1) == Enqueue::Queued);
        CHECK(q.Add(81001, 2) == Enqueue::Merged);
        CHECK(q.Add(81001, 3) == Enqueue::Merged);
        CHECK(q.Add(81011, 4) == Enqueue::Queued);                     // another slot does not merge
        CHECK(q.Pending() == 2 && q.Applied(2) && q.Applied(3) && !q.Applied(1));
        CHECK(q.Add(81001, 2) == Enqueue::AlreadyApplied);             // a re-send of a merged index is re-acked, never queued
        auto a = q.Tick(kSettleMs, Playing());
        CHECK(a.size() == 1 && a[0].index == 1 && a[0].id == 81001);
        CHECK(q.Tick(kSettleMs + kMinGapMs, Playing())[0].id == 81011);
        CHECK(q.Tick(kSettleMs + 2 * kMinGapMs, Playing()).empty() && q.Pending() == 0);  // 81001 applied once for three items
        CHECK(q.Add(81001, 5) == Enqueue::Queued);                     // applied, no longer pending: a new one queues again
    }
    // merge of timed effects: durations add, capped at 3x the base (81012 = 30 s -> 90 s)
    {
        EffectQueue q;
        q.Tick(0, Playing());
        q.Add(81012, 1);
        CHECK(q.Add(81012, 2) == Enqueue::Merged);                     // 60 s
        CHECK(q.Add(81012, 3) == Enqueue::Merged);                     // 90 s
        CHECK(q.Add(81012, 4) == Enqueue::Merged);                     // capped at 90 s
        auto a = q.Tick(kSettleMs, Playing());
        CHECK(a.size() == 1 && a[0].durationMs == 90000 && q.ActiveTimers() == 1);
        CHECK(q.Tick(kSettleMs + 89999, Playing()).empty());
        auto u = q.Tick(kSettleMs + 90000, Playing());
        CHECK(u.size() == 1 && u[0].kind == Action::Undo);
        EffectQueue r;                                                 // a failed post keeps the merged duration
        r.Tick(0, Playing());
        r.Add(81012, 1); r.Add(81012, 2);
        auto f = r.Tick(kSettleMs, Playing());
        r.Failed(f[0], kSettleMs);
        auto g = r.Tick(kSettleMs + kRetryMs, Playing());
        CHECK(g.size() == 1 && g[0].durationMs == 60000);
        EffectQueue one;                                               // a single one keeps the base duration
        one.Tick(0, Playing());
        one.Add(81012, 1);
        CHECK(one.Tick(kSettleMs, Playing())[0].durationMs == 30000);
    }

    // ADR-006 3: the cell of the live game; no cell = held, never applied in another game, never dropped
    {
        EffectQueue q;
        q.Tick(0, Playing());
        q.Add(81003, 1);                                               // Sniper Rifle Drop: a CE-only slot
        Gate h2 = Playing(); h2.game = Game::H2;
        Gate none = Playing(); none.game = Game::None;
        CHECK(q.Tick(kSettleMs, h2).empty() && q.Tick(kSettleMs + 1000, none).empty());
        CHECK(q.Pending() == 1 && !q.Applied(1));
        CHECK(q.Tick(kSettleMs + 2000, Playing()).size() == 1);        // back in CE: applied
    }

    // ADR-006 7 placeholder: coopHold holds everything, including expiry; released, it all resumes
    {
        EffectQueue q;
        q.Tick(0, Playing());
        q.Add(81012, 1);
        Gate coop = Playing(); coop.coopHold = true;
        CHECK(q.Tick(kSettleMs, coop).empty() && q.Pending() == 1);
        CHECK(q.Tick(kSettleMs + 1, Playing()).size() == 1);
        CHECK(q.Tick(kSettleMs + 1 + 30000, coop).empty() && q.ActiveTimers() == 1);  // the undo waits too
        CHECK(q.Tick(kSettleMs + 1 + 30001, Playing())[0].kind == Action::Undo);
        CHECK(!Gate().coopHold && Gate().game == Game::None);        // defaults
    }

    // QA F1 M1: a deferred undo / re-assert belongs to the game that applied it: never posted in another game's mission
    {
        EffectQueue q;
        q.Tick(0, Playing());
        q.Add(81013, 1);                                               // moon gravity (CE)
        CHECK(q.Tick(kSettleMs, Playing()).size() == 1);
        q.OnMissionLoad(kSettleMs + 1000);                             // mission change: timer void, CE reset deferred
        Gate h2 = Playing(); h2.game = Game::H2;
        for (uint64_t t = kSettleMs + 1000; t < kSettleMs + 1000 + 3 * kSettleMs; t += 1000) CHECK(q.Tick(t, h2).empty());
        CHECK(q.DeferredUndos() == 1);                                 // still held
        Gate none = Playing(); none.game = Game::None;
        CHECK(q.Tick(kSettleMs + 1000 + 4 * kSettleMs, none).empty());
        auto c = q.Tick(kSettleMs + 1000 + 4 * kSettleMs + 1, Playing());  // CE again: the reset goes out
        CHECK(c.size() == 1 && c[0].kind == Action::Cleanup && c[0].command == "(physics_constants_reset)" && c[0].game == Game::Ce);
    }
    // a trap merges like any slot (the merged index is accounted for)
    {
        EffectQueue q;
        q.Tick(0, Playing());
        CHECK(q.Add(81101, 1) == Enqueue::Queued && q.Add(81101, 2) == Enqueue::Merged && q.Pending() == 1);
        CHECK(q.Add(81101, 2) == Enqueue::AlreadyApplied);
    }
    // QA F1 m1: an index queued while its slot's op is in flight, then the op is deferred: one entry, both indexes accounted for
    {
        EffectQueue q;
        q.Tick(0, Playing());
        q.Add(81009, 1);
        auto a = q.Tick(kSettleMs, Playing());                         // grenade pack, native, in flight
        CHECK(a.size() == 1 && q.Pending() == 0);
        CHECK(q.Add(81009, 2) == Enqueue::Queued);                     // arrives meanwhile
        q.Failed(a[0], kSettleMs + 100);                               // deferred
        CHECK(q.Pending() == 1 && q.Applied(1) && !q.Applied(2));
        auto acks = q.TakeFoldedAcks();
        CHECK(acks.size() == 1 && acks[0].first == 81009 && acks[0].second == 1 && q.TakeFoldedAcks().empty());
        auto b = q.Tick(kSettleMs + 100 + kRetryMs, Playing());
        CHECK(b.size() == 1 && b[0].index == 2);
        CHECK(q.Tick(kSettleMs + 100 + kRetryMs + kMinGapMs, Playing()).empty());  // one Grenade Pack, not two
    }

    // ---- F3a: Halo 2 cells ------------------------------------------------------------------------------------------------
    auto H2Playing = [](const char* map = "03a_oldmombasa") { Gate g; g.inMission = true; g.engineReady = true; g.game = Game::H2; g.map = map; return g; };
    // every H2 cell is HaloScript, ends in the table's own text, and a timed one has an undo
    for (size_t i = 0; i < kCellCount; i++) {
        if (kCells[i].game != Game::H2 || std::string_view(kCells[i].apply).substr(0, 6) == "skull:") continue;  // skull cells: test_skull_live.cpp
        CHECK(kCells[i].apply[0] == '(' && std::string_view(kCells[i].apply).find(';') == std::string_view::npos);
        const SlotDef* sl = FindSlot(kCells[i].id);
        CHECK(sl && ((sl->durationMs > 0) == (kCells[i].undo[0] == '(')));
    }
    // dispatch: the H2 cell applies in an H2 mission (target all players where the command allows), the CE text never does
    {
        EffectQueue q;
        q.Tick(0, H2Playing());
        q.Add(81011, 1);
        auto a = q.Tick(kSettleMs, H2Playing());
        CHECK(a.size() == 1 && a[0].game == Game::H2 && a[0].command == "(object_cannot_take_damage (players))" && a[0].group == "deathless");
        auto u = q.Tick(kSettleMs + 20000, H2Playing());
        CHECK(u.size() == 1 && u[0].kind == Action::Undo && u[0].command == "(object_can_take_damage (players))" && u[0].game == Game::H2);
    }
    // QA F3a M1: an H2 mission change (quit / complete) during Invulnerable keeps its undo: posted once in the next H2 mission, after the settle
    {
        EffectQueue q;
        q.Tick(0, H2Playing());
        q.Add(81011, 1);
        CHECK(q.Tick(kSettleMs, H2Playing()).size() == 1);
        Gate none = H2Playing(); none.inMission = false; none.game = Game::None;   // quit to the menu
        CHECK(q.Tick(kSettleMs + 3000, none).empty());
        CHECK(q.ActiveTimers() == 0 && q.DeferredUndos() == 1);
        const uint64_t t0 = kSettleMs + 10000;                           // Resume: a new H2 mission
        q.OnMissionLoad(t0);
        CHECK(q.Tick(t0, H2Playing()).empty());
        CHECK(q.Tick(t0 + kSettleMs - 1, H2Playing()).empty());
        auto u = q.Tick(t0 + kSettleMs, H2Playing());
        CHECK(u.size() == 1 && u[0].kind == Action::Cleanup && u[0].command == "(object_can_take_damage (players))" && u[0].game == Game::H2);
        CHECK(q.DeferredUndos() == 0 && q.Tick(t0 + 2 * kSettleMs, H2Playing()).empty());   // once
        // an effect whose window already ended is deferred too (a checkpoint taken inside the window can be resumed)
        EffectQueue e;
        e.Tick(0, H2Playing());
        e.Add(81011, 1);
        e.Tick(kSettleMs, H2Playing());
        CHECK(e.Tick(kSettleMs + 20000, H2Playing()).size() == 1);      // undo at expiry
        e.OnMissionLoad(kSettleMs + 21000);
        CHECK(e.DeferredUndos() == 1);
        // a CE mission does not post it; it waits for H2
        CHECK(e.Tick(kSettleMs + 21000 + kSettleMs, Playing()).empty() && e.DeferredUndos() == 1);
    }
    // QA F3a m3: no tick anchor = reverts invisible = timed H2 cells are held, one-shots still go
    {
        EffectQueue q;
        q.Tick(0, H2Playing());
        q.Add(81011, 1);
        q.Add(81001, 2);
        Gate g = H2Playing(); g.noTick = true;
        auto a = q.Tick(kSettleMs, g);
        CHECK(a.size() == 1 && a[0].id == 81001 && q.Pending() == 1);
        CHECK(q.Tick(kSettleMs + kMinGapMs, g).empty());
        CHECK(q.Tick(kSettleMs + kMinGapMs + 1, H2Playing()).size() == 1);
    }

    // gravity: H2 cells run, but never in the two maps whose scenario sets gravity (held, not dropped); undo/cleanup/re-assert blocked too
    {
        CHECK(GroupBlockedOnMap(Game::H2, "gravity", "01b_spacestation") && GroupBlockedOnMap(Game::H2, "gravity", "04b_floodlab"));
        CHECK(!GroupBlockedOnMap(Game::H2, "gravity", "03a_oldmombasa") && !GroupBlockedOnMap(Game::H2, "deathless", "01b_spacestation"));
        CHECK(!GroupBlockedOnMap(Game::Ce, "gravity", "01b_spacestation") && !GroupBlockedOnMap(Game::H2, "gravity", ""));
        CHECK(!GroupBlockedOnMap(Game::H2, "gravity", "01b_spacestation_x"));
        EffectQueue q;
        q.Tick(0, H2Playing("01b_spacestation"));
        q.Add(81013, 1);
        q.Add(81011, 2);
        auto a = q.Tick(kSettleMs, H2Playing("01b_spacestation"));       // gravity skipped, the next item goes
        CHECK(a.size() == 1 && a[0].id == 81011 && q.Pending() == 1);
        auto b = q.Tick(kSettleMs + 100 + kMinGapMs, H2Playing("03a_oldmombasa"));  // another mission: gravity applies
        CHECK(b.size() >= 1 && b.back().id == 81013 && b.back().command == "(physics_set_gravity 0.4)");
        // a re-assert (state group) and a cleanup never go out on a blocked map
        EffectQueue r;
        r.Tick(0, H2Playing());
        r.Add(81013, 1);
        CHECK(r.Tick(kSettleMs, H2Playing()).size() == 1);
        auto u = r.Tick(kSettleMs + 30000, H2Playing());
        CHECK(u.size() == 1 && u[0].kind == Action::Undo);
        CHECK(r.Tick(kSettleMs + 30000 + kReassertMs, H2Playing()).size() == 1);   // periodic re-assert on a normal map (unreliable-detection fallback)
        CHECK(r.Tick(kSettleMs + 30000 + 2 * kReassertMs, H2Playing("04b_floodlab")).empty());
        r.OnMissionLoad(kSettleMs + 30000 + 2 * kReassertMs + 1);       // gravity is a state group: its reset is deferred to the next mission
        CHECK(r.DeferredUndos() == 1);
        const uint64_t t0 = kSettleMs + 30000 + 2 * kReassertMs + 1;
        CHECK(r.Tick(t0 + kSettleMs, H2Playing("04b_floodlab")).empty() && r.DeferredUndos() == 1);
        CHECK(r.Tick(t0 + kSettleMs + 1, H2Playing("03b_newmombasa")).size() == 1);
    }
    // QA E0 M1: a checkpoint revert re-posts the undo of every H2 timed effect applied in this mission instance, once, after a settle
    {
        EffectQueue q;
        q.Tick(0, H2Playing());
        q.Add(81011, 1);
        q.Add(81013, 2);
        CHECK(q.Tick(kSettleMs, H2Playing()).size() == 1);              // invulnerable on
        auto g = q.Tick(kSettleMs + kMinGapMs, H2Playing());
        CHECK(g.size() == 1 && g[0].id == 81013);                       // gravity on
        const uint64_t tr = kSettleMs + kMinGapMs + 25000;              // 20 s window of deathless is over (undone), gravity still active
        auto e = q.Tick(tr, H2Playing());
        CHECK(e.size() == 1 && e[0].kind == Action::Undo && e[0].command == "(object_can_take_damage (players))");
        q.OnRevert(tr + 100, Game::H2);                                  // die and revert: the checkpoint brings both back
        CHECK(q.ActiveTimers() == 0);                                    // the running gravity timer ends with the re-post
        CHECK(q.Tick(tr + 100 + kRevertSettleMs - 1, H2Playing()).empty());
        auto r = q.Tick(tr + 100 + kRevertSettleMs, H2Playing());
        CHECK(r.size() == 2);
        bool dmg = false, grav = false;
        for (auto& x : r) {
            CHECK(x.kind == Action::Cleanup && x.game == Game::H2);
            dmg = dmg || x.command == "(object_can_take_damage (players))";
            grav = grav || x.command == "(physics_constants_reset)";
        }
        CHECK(dmg && grav);
        CHECK(q.Tick(tr + 100 + kRevertSettleMs + 100, H2Playing()).empty());   // once
        q.OnRevert(tr + 5000, Game::H2);                                 // a second revert: the effects are known over, but the undo is cheap and idempotent
        CHECK(q.Tick(tr + 5000 + kRevertSettleMs, H2Playing()).size() == 2);
        // a new mission instance forgets them (nothing of the old mission can come back)
        q.OnRevert(tr + 9000, Game::H2);
        q.OnMissionLoad(tr + 9001);
        for (uint64_t t = tr + 9001; t < tr + 9001 + 60000; t += 1000) {
            for (auto& x : q.Tick(t, H2Playing())) CHECK(x.kind == Action::Cleanup);   // only the deferred undos (M1) of the old instance
        }
        // a revert in a game with nothing applied posts nothing; a CE revert does not touch H2 records
        EffectQueue n;
        n.Tick(0, H2Playing());
        n.OnRevert(1000, Game::H2);
        CHECK(n.Tick(kSettleMs + 5000, H2Playing()).empty());
    }
    // a revert undo is posted on the right map only and waits for the co-op hold / failed posts like any command
    {
        EffectQueue q;
        q.Tick(0, H2Playing());
        q.Add(81011, 1);
        CHECK(q.Tick(kSettleMs, H2Playing()).size() == 1);
        q.OnRevert(kSettleMs + 100, Game::H2);
        Gate coop = H2Playing(); coop.coopHold = true;
        CHECK(q.Tick(kSettleMs + 100 + kRevertSettleMs, coop).empty());
        auto r = q.Tick(kSettleMs + 100 + kRevertSettleMs + 1, H2Playing());
        CHECK(r.size() == 1);
        q.Failed(r[0], kSettleMs + 5000);                                // pool low: kept, retried after kRetryMs
        CHECK(q.DeferredUndos() == 1 && q.Tick(kSettleMs + 5000 + kRetryMs - 1, H2Playing()).empty());
        CHECK(q.Tick(kSettleMs + 5000 + kRetryMs, H2Playing()).size() == 1);
    }
    // co-op hold: nothing of H2 applies, no timer runs; the item stays queued
    {
        EffectQueue q;
        q.Tick(0, H2Playing());
        q.Add(81001, 1);
        Gate coop = H2Playing(); coop.coopHold = true;
        for (uint64_t t = 0; t < 60000; t += 1000) CHECK(q.Tick(t, coop).empty());
        CHECK(q.Pending() == 1);
        CHECK(q.Tick(61000, H2Playing()).size() == 1);
    }
    // Medkit / Shields Down H2 text
    {
        CHECK(std::string_view(FindCell(81001, Game::H2)->apply) == FindCell(81001, Game::Ce)->apply);
        CHECK(std::string_view(FindCell(81101, Game::H2)->apply).find("object_set_shield_stun") != std::string_view::npos);  // QA m9: the stun is part of it
        CHECK(std::string_view(FindCell(81101, Game::H2)->apply).find("object_set_shield (list_get (players) 0) 0") != std::string_view::npos);
    }

    // ---- 8.REACH.FX FX.R1: Reach cells (HaloScript through the gen3 post channel) ----------------------------------------------------
    auto ReachPlaying = [](const char* map = "m10") { Gate g; g.inMission = true; g.engineReady = true; g.game = Game::Reach; g.map = map; return g; };
    {
        // every Reach cell: guarded (a co-op game does nothing, QUESTIONS #38 c), no `set`, no native, printable ASCII without ';', one statement per undo
        const std::string_view guard = "(if (not (game_is_cooperative)) ";
        int reachCells = 0;
        for (size_t i = 0; i < kCellCount; i++) {
            if (kCells[i].game != Game::Reach) continue;
            reachCells++;
            if (std::string_view(kCells[i].apply).substr(0, 6) == "skull:") continue;   // skull cells: test_skull_live.cpp (the posted line is built from kReachSkullLine)
            std::string_view parts[4];
            const size_t n = SplitStatements(kCells[i].apply, parts, 4);
            CHECK(n >= 1 && n <= 2);
            for (size_t k = 0; k < n; k++) CHECK(parts[k].substr(0, guard.size()) == guard && parts[k].back() == ')' && parts[k].find("cheat_") == std::string_view::npos && parts[k].size() < 200);
            if (kCells[i].undo[0]) CHECK(std::string_view(kCells[i].undo).find('|') == std::string_view::npos && std::string_view(kCells[i].undo).substr(0, guard.size()) == guard);
            CHECK(std::string_view(kCells[i].apply).find(';') == std::string_view::npos);
        }
        CHECK(reachCells == 10);                                                  // four HaloScript slots + six timed skulls
        CHECK(FindCell(81003, Game::Reach) == nullptr && FindCell(81007, Game::Reach) == nullptr && FindCell(81104, Game::Reach) == nullptr);  // weapon drops, overshield, retired slots: none
        std::string_view out[3];
        CHECK(SplitStatements("(a)|(b)", out, 3) == 2 && out[0] == "(a)" && out[1] == "(b)");
        CHECK(SplitStatements("(a)", out, 3) == 1 && out[0] == "(a)");
        CHECK(SplitStatements("", out, 3) == 0 && SplitStatements("(a)||(b)|", out, 3) == 2);
        CHECK(SplitStatements("(a)|(b)|(c)", out, 2) == 0);                       // more pieces than room: nothing is posted
    }
    // dispatch: the Reach cell applies in a Reach mission (and only that text); a CE-only slot has no Reach cell and stays held
    {
        EffectQueue q;
        q.Tick(0, ReachPlaying());
        q.Add(81003, 1);                                                          // Sniper Rifle Drop: no Reach cell
        q.Add(81001, 2);
        auto a = q.Tick(kSettleMs, ReachPlaying());
        CHECK(a.size() == 1 && a[0].id == 81001 && a[0].game == Game::Reach && a[0].command == FindCell(81001, Game::Reach)->apply);
        CHECK(a[0].command != FindCell(81001, Game::Ce)->apply && a[0].command.find("game_is_cooperative") != std::string::npos);
        CHECK(q.Pending() == 1);                                                  // the drop waits (held, never dropped)
        CHECK(q.Tick(kSettleMs + kMinGapMs, ReachPlaying()).empty() && q.Pending() == 1);
        CHECK(q.Tick(kSettleMs + kMinGapMs, Playing()).size() == 1);              // a CE mission applies it
    }
    // never outside a Reach campaign mission: no mission (Firefight / menu / after the win), no verified channel, or a dead player = nothing, and nothing is lost
    {
        EffectQueue q;
        q.Add(81001, 1);
        Gate off = ReachPlaying(); off.inMission = false; off.game = Game::None;
        for (uint64_t t = 0; t < 60000; t += 500) CHECK(q.Tick(t, off).empty());
        q.Tick(60000, ReachPlaying());                                            // the campaign mission starts
        Gate noChannel = ReachPlaying(); noChannel.engineReady = false;
        for (uint64_t t = 60000; t < 90000; t += 500) CHECK(q.Tick(t, noChannel).empty());   // fail closed: the post channel is not verified
        Gate dead = ReachPlaying(); dead.alive = false;
        for (uint64_t t = 90000; t < 100000; t += 500) CHECK(q.Tick(t, dead).empty());      // the alive gate (unit_die hook)
        CHECK(q.Pending() == 1);
        auto a = q.Tick(100000, ReachPlaying());
        CHECK(a.size() == 1 && a[0].kind == Action::Apply && q.Pending() == 0);
        // a Reach item is never applied while another game is live
        EffectQueue r;
        r.Add(81011, 1);
        r.Tick(0, Playing());
        CHECK(r.Tick(kSettleMs, Playing()).size() == 1 && r.Pending() == 0);     // CE applies it with the CE cell (cheat_deathless_player), not the Reach one
        EffectQueue s;
        s.Tick(0, ReachPlaying());
        s.Add(81011, 1);
        auto b = s.Tick(kSettleMs, ReachPlaying());
        CHECK(b.size() == 1 && b[0].game == Game::Reach && b[0].command.find("object_cannot_take_damage") != std::string::npos && b[0].command.find("cheat_") == std::string::npos);
    }
    // Invulnerable: timed in Reach, undo at expiry, the group is "deathless" (DeathLink holds while it runs, the death ends it)
    {
        EffectQueue q;
        q.Tick(0, ReachPlaying());
        q.Add(81011, 1);
        auto a = q.Tick(kSettleMs, ReachPlaying());
        CHECK(a.size() == 1 && a[0].group == "deathless" && q.GroupActive("deathless"));
        auto u = q.Tick(kSettleMs + 20000, ReachPlaying());
        CHECK(u.size() == 1 && u[0].kind == Action::Undo && u[0].game == Game::Reach && u[0].command == "(if (not (game_is_cooperative)) (object_can_take_damage (players)))");
    }
    // Shields Down: one trap, two statements (the shield, then the stun), acked as a trap, 15 s settle
    {
        EffectQueue q;
        q.Tick(0, ReachPlaying());
        q.Add(81101, 1);
        CHECK(q.Tick(kTrapSettleMs - 1, ReachPlaying()).empty());
        auto a = q.Tick(kTrapSettleMs, ReachPlaying());
        CHECK(a.size() == 1 && a[0].id == 81101);
        std::string_view parts[4];
        CHECK(SplitStatements(a[0].command, parts, 4) == 2);
        CHECK(parts[0].find("object_set_shield (list_get (players) 0) 0") != std::string_view::npos && parts[1].find("object_set_shield_stun (list_get (players) 0) 5") != std::string_view::npos);
        CHECK(FindSlot(81101)->trap && FindSlot(81101)->durationMs == 0);
    }
    // gravity: held in m45 (its scenario sets gravity: 7 calls), applies anywhere else; undo / re-assert / cleanup are blocked there too
    {
        CHECK(GroupBlockedOnMap(Game::Reach, "gravity", "m45") && !GroupBlockedOnMap(Game::Reach, "gravity", "m10") && !GroupBlockedOnMap(Game::Reach, "deathless", "m45"));
        CHECK(GroupBlockedOnMap(Game::Reach, "gravity", "")  /* m7: unknown map fails closed */ && !GroupBlockedOnMap(Game::Reach, "gravity", "m45_x") && !GroupBlockedOnMap(Game::Ce, "gravity", "m45"));
        CHECK(!GroupBlockedOnMap(Game::H2, "gravity", "m45") && !GroupBlockedOnMap(Game::Reach, "gravity", "01b_spacestation"));   // each game has its own list
        EffectQueue q;
        q.Tick(0, ReachPlaying("m45"));
        q.Add(81013, 1);
        q.Add(81001, 2);
        auto a = q.Tick(kSettleMs, ReachPlaying("m45"));                          // gravity skipped, the next item goes
        CHECK(a.size() == 1 && a[0].id == 81001 && q.Pending() == 1);
        CHECK(q.Tick(kSettleMs + 2 * kMinGapMs, ReachPlaying("m45")).empty() && q.Pending() == 1);   // still held there
        auto b = q.Tick(kSettleMs + 3 * kMinGapMs, ReachPlaying("m50"));          // another mission: it applies
        CHECK(b.size() >= 1 && b.back().id == 81013 && b.back().command == "(if (not (game_is_cooperative)) (physics_set_gravity 0.4))");
    }
    // a checkpoint revert / restart re-posts the undo of the Reach timed effects applied in this mission instance, once, after the settle
    {
        EffectQueue q;
        q.Tick(0, ReachPlaying());
        q.Add(81011, 1);
        q.Add(81013, 2);
        CHECK(q.Tick(kSettleMs, ReachPlaying()).size() == 1);
        auto g = q.Tick(kSettleMs + kMinGapMs, ReachPlaying());
        CHECK(g.size() == 1 && g[0].id == 81013);
        const uint64_t tr = kSettleMs + kMinGapMs + 5000;                         // both effects still running: the player dies and the game reverts
        q.OnRevert(tr, Game::Reach);
        CHECK(q.ActiveTimers() == 0);
        CHECK(q.Tick(tr + kRevertSettleMs - 1, ReachPlaying()).empty());
        auto r = q.Tick(tr + kRevertSettleMs, ReachPlaying());
        CHECK(r.size() == 2);
        bool dmg = false, grav = false;
        for (auto& x : r) {
            CHECK(x.kind == Action::Cleanup && x.game == Game::Reach);
            dmg = dmg || x.command == "(if (not (game_is_cooperative)) (object_can_take_damage (players)))";
            grav = grav || x.command == "(if (not (game_is_cooperative)) (physics_constants_reset))";
        }
        CHECK(dmg && grav);
        CHECK(q.Tick(tr + kRevertSettleMs + 100, ReachPlaying()).empty());       // once
        q.OnRevert(tr + 9000, Game::H2);                                          // another game's revert touches nothing of Reach
        CHECK(q.Tick(tr + 9000 + kRevertSettleMs, ReachPlaying()).empty());
        // a mission change (win, quit, a new load) defers the undo to the next REACH mission: a CE mission never gets it
        EffectQueue m;
        m.Tick(0, ReachPlaying());
        m.Add(81011, 1);
        CHECK(m.Tick(kSettleMs, ReachPlaying()).size() == 1);
        Gate none = ReachPlaying(); none.inMission = false; none.game = Game::None;
        CHECK(m.Tick(kSettleMs + 3000, none).empty() && m.ActiveTimers() == 0 && m.DeferredUndos() == 1);
        const uint64_t t0 = kSettleMs + 10000;
        m.OnMissionLoad(t0);
        CHECK(m.Tick(t0, Playing()).empty());                                     // a CE mission starts ...
        CHECK(m.Tick(t0 + kSettleMs, Playing()).empty() && m.DeferredUndos() == 1);   // ... and does not get the Reach undo: it waits
        m.Tick(t0 + kSettleMs + 100, none);
        const uint64_t t1 = t0 + kSettleMs + 1000;
        m.OnMissionLoad(t1);                                                      // the next Reach mission
        CHECK(m.Tick(t1, ReachPlaying()).empty());
        auto d = m.Tick(t1 + kSettleMs, ReachPlaying());
        CHECK(d.size() == 1 && d[0].kind == Action::Cleanup && d[0].game == Game::Reach && m.DeferredUndos() == 0);
        // a failed post is retried, and nothing is lost
        EffectQueue f;
        f.Tick(0, ReachPlaying());
        f.Add(81001, 1);
        auto p = f.Tick(kSettleMs, ReachPlaying());
        CHECK(p.size() == 1);
        f.Failed(p[0], kSettleMs + 10);                                            // the channel dropped between the probe and the post
        CHECK(f.Pending() == 1 && f.Tick(kSettleMs + 10 + kRetryMs - 1, ReachPlaying()).empty());
        CHECK(f.Tick(kSettleMs + 10 + kRetryMs, ReachPlaying()).size() == 1);
    }

    // DeathLink (ADR-008): GroupActive / EndGroup
    {
        EffectQueue q;
        q.Tick(0, Playing());                                           // enters the mission at t=0
        CHECK(!q.GroupActive("deathless"));
        q.EndGroup("deathless");                                        // nothing active: a no-op
        CHECK(q.DeferredUndos() == 0);
        q.Add(81011, 1);                                                 // Invulnerable: 20 s timer in group "deathless"
        auto acts = q.Tick(kSettleMs, Playing());
        CHECK(acts.size() == 1 && acts[0].id == 81011);
        CHECK(q.GroupActive("deathless"));
        CHECK(!q.GroupActive("gravity"));
        q.EndGroup("deathless");                                        // the player died: the timer ends
        CHECK(!q.GroupActive("deathless"));
        CHECK(q.ActiveTimers() == 0);
        CHECK(q.DeferredUndos() == 1);                                  // its neutral command still runs once, in a playable window
        auto next = q.Tick(kSettleMs + 100, Playing());                 // not at the original expiry: no early / duplicate undo
        bool undo = false;
        for (const auto& a2 : next) if (a2.kind == Action::Cleanup && a2.command == "(set cheat_deathless_player false)") undo = true;
        CHECK(undo);
        CHECK(q.DeferredUndos() == 0);
        CHECK(q.Tick(kSettleMs + 30000, Playing()).empty());            // the expiry never fires a second undo
        // a new Invulnerable after the death is accepted normally and is active again
        q.Add(81011, 2);
        CHECK(q.Tick(kSettleMs + 40000, Playing()).size() == 1);
        CHECK(q.GroupActive("deathless"));
        // a mission change clears it too (existing rule), so the group is not active afterwards
        q.OnMissionLoad(kSettleMs + 41000);
        CHECK(!q.GroupActive("deathless"));
    }

    std::printf("effects tests: %d checks, %d failed\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
