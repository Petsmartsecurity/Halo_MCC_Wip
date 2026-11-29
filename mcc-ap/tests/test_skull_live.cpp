// Plain C++ tests for the timed skulls (hooks/skull_live_logic.h, ADR-006 6, QA phase8-fx-F2a-qa.md M1..M3): command parsing, the
// table cells, and the restore rule against a fake skull array.
#include "hooks/effect_queue.h"
#include "hooks/skull_live_logic.h"

#include <cstdio>
#include <cstring>
#include <string>
#include <string_view>

using namespace haloap::fx;

static int g_checks = 0;
static int g_failures = 0;
#define CHECK(cond) do { ++g_checks; if (!(cond)) { ++g_failures; \
    std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); } } while (0)

// A fake module: the array, the module instance, the game-start-apply flag, and a log of every write.
struct FakeMem {
    uint8_t arr[kCeSkullArraySize] = {};
    SkullAvail avail = SkullAvail::Ready;
    uint64_t instance = 1;
    bool startSeen = true;
    bool readOk = true, writeOk = true;
    int writes = 0;
    SkullAvail Avail() const { return avail; }
    uint64_t Instance() const { return avail == SkullAvail::Ready ? instance : 0; }
    bool StartSeen() const { return startSeen; }
    bool Read(int i, uint8_t* out) const { if (!readOk) return false; *out = arr[i]; return true; }
    bool Write(int i, uint8_t v) {
        if (!writeOk || avail != SkullAvail::Ready) return false;  // the real one refuses once the module identity is gone (M1)
        arr[i] = v; writes++; return true;
    }
    // the engine's game-start apply: sets bytes, never clears
    void StartApply(int idx) { arr[idx] = 1; startSeen = true; }
};

static int Idx(const char* name) { return ParseSkullCommand(std::string("skull:") + name).index; }

int main() {
    // ---- command parsing -------------------------------------------------------------------------------------------------
    {
        auto a = ParseSkullCommand("skull:famine");
        CHECK(a.valid && !a.off && a.index == 4);
        auto b = ParseSkullCommand("skull:famine:off");
        CHECK(b.valid && b.off && b.index == 4);
        CHECK(ParseSkullCommand("skull:blind").index == 17 && ParseSkullCommand("skull:black_eye:off").index == 10);
        CHECK(!ParseSkullCommand("skull:tilt").valid);                // absent in CE and H2
        CHECK(!ParseSkullCommand("skull:").valid && !ParseSkullCommand("skull::off").valid && !ParseSkullCommand("skull:famine:on").valid);
        CHECK(!ParseSkullCommand("skull:famine:off:off").valid && !ParseSkullCommand("(set cheat_x true)").valid);
        CHECK(!ParseSkullCommand("native:famine").valid && !ParseSkullCommand("Skull:famine").valid);
        CHECK(IsSkullCommand("skull:x") && !IsSkullCommand("native:x") && !IsSkullCommand("(skull:x)"));
        for (const auto& s : kSkulls) CHECK(s.ceIndex >= 0 && s.ceIndex < kCeSkullArraySize);  // never a write outside the array
        for (size_t i = 0; i < kSkullCount; i++)
            for (size_t j = i + 1; j < kSkullCount; j++) CHECK(kSkulls[i].ceIndex != kSkulls[j].ceIndex && std::strcmp(kSkulls[i].name, kSkulls[j].name) != 0);
        CHECK(ArrayFitsImage(0x1c421b8, 0x2f00000) && !ArrayFitsImage(0, 0x2f00000) && !ArrayFitsImage(0x2eFFFF0, 0x2f00000));
    }

    // ---- the table: every skull cell parses, has a non-empty undo that is its own ":off", and a per-skull group ------------
    {
        int skullCells = 0, h2Cells = 0;
        for (size_t i = 0; i < kCellCount; i++) {
            const CellDef& c = kCells[i];
            if (!IsSkullCommand(c.apply)) continue;
            (c.game == Game::H2 ? h2Cells : skullCells)++;
            const SlotDef* sl = FindSlot(c.id);
            const bool h2 = c.game == Game::H2;
            auto ap = ParseSkullCommandFor(c.apply, h2), un = ParseSkullCommandFor(c.undo, h2);
            CHECK(c.game == Game::Ce || c.game == Game::H2);
            CHECK(ap.valid && !ap.off && un.valid && un.off && ap.index == un.index);
            CHECK(sl && sl->durationMs > 0 && sl->group[0] && std::string(sl->group).rfind("skull_", 0) == 0);  // research finding 3
            CHECK(sl && std::string("skull:") + (sl->group + 6) == c.apply);  // group = skull_<name>: skulls never replace each other
        }
        CHECK(h2Cells == 6);     // F3b: the same six slots (Tilt absent), each a valid H2 row
        CHECK(skullCells == 6);  // 81012 Infinite Ammo = Bandana since playtest R1 (2026-11-29)
        CHECK(FindSlot(81111) == nullptr);                               // Tilt: absent in CE and H2
        CHECK(FindCell(81012, Game::Ce) && IsSkullCommand(FindCell(81012, Game::Ce)->apply));   // Bandana since playtest R1 (2026-11-29)
        CHECK(FindSlot(81014) && !FindSlot(81014)->trap && FindSlot(81014)->durationMs == 30000);
        CHECK(FindSlot(81108) && FindSlot(81108)->trap && FindSlot(81108)->durationMs == 30000);
        CHECK(FindSlot(81109) && FindSlot(81109)->trap && FindSlot(81109)->durationMs == 30000);
        CHECK(FindSlot(81110) && FindSlot(81110)->trap && FindSlot(81110)->durationMs == 30000);
        CHECK(FindSlot(81112) && FindSlot(81112)->trap && FindSlot(81112)->durationMs == 20000);
    }

    // ---- restore rule ------------------------------------------------------------------------------------------------------
    const int kFamine = Idx("famine"), kBlind = Idx("blind");
    {   // prior 0: set, then restored at expiry
        FakeMem m; SkullBook b;
        CHECK(b.Apply(m, kFamine) == SkullApply::Applied && m.arr[kFamine] == 1 && b.Has(kFamine));
        CHECK(b.Undo(m, kFamine) == SkullUndo::Restored && m.arr[kFamine] == 0 && !b.Has(kFamine));
    }
    {   // an owned skull (byte already 1, e.g. an MCC menu skull) is never written and never switched off (M3)
        FakeMem m; SkullBook b;
        m.arr[kBlind] = 1;
        CHECK(b.Apply(m, kBlind) == SkullApply::Owned && m.writes == 0 && !b.Has(kBlind));
        CHECK(b.Undo(m, kBlind) == SkullUndo::NoRecord && m.arr[kBlind] == 1 && m.writes == 0);
        CHECK(b.RestoreAll(m) == 0 && m.arr[kBlind] == 1 && m.writes == 0);
    }
    {   // M2: before the game-start apply fires, nothing is read or written; after it, an owned skull is seen as owned
        FakeMem m; SkullBook b;
        m.startSeen = false;
        CHECK(b.Apply(m, kBlind) == SkullApply::NotReady && m.writes == 0 && !b.Has(kBlind));
        m.StartApply(kBlind);                                            // MCC's mask turns Blind on at the start
        CHECK(b.Apply(m, kBlind) == SkullApply::Owned && m.arr[kBlind] == 1);
        CHECK(b.Undo(m, kBlind) == SkullUndo::NoRecord && m.arr[kBlind] == 1);  // the old bug: Blind went off at expiry
    }
    {   // M3: `:off` with no record writes nothing (deferred next-mission undo; undo of an Owned apply)
        FakeMem m; SkullBook b;
        m.arr[kFamine] = 1;                                              // the next mission's own mask has it on
        CHECK(b.Undo(m, kFamine) == SkullUndo::NoRecord && m.arr[kFamine] == 1 && m.writes == 0);
    }
    {   // second apply while ours: stores 1 without re-reading, keeps the prior (m2); a reset that cleared the byte is healed
        FakeMem m; SkullBook b;
        CHECK(b.Apply(m, kFamine) == SkullApply::Applied);
        m.arr[kFamine] = 0;                                              // a restart / reset cleared it
        m.readOk = false;                                                // a re-read would fail: it must not read
        CHECK(b.Apply(m, kFamine) == SkullApply::Applied && m.arr[kFamine] == 1 && b.Records() == 1);
        CHECK(b.Undo(m, kFamine) == SkullUndo::Restored && m.arr[kFamine] == 0);
        m.readOk = true;
        CHECK(b.Apply(m, kFamine) == SkullApply::Applied);               // a fresh apply after the undo works again
        CHECK(b.Apply(m, kFamine) == SkullApply::Applied);               // and the "owned" misread of our own 1 never happens
        CHECK(b.Undo(m, kFamine) == SkullUndo::Restored && m.arr[kFamine] == 0);
    }
    {   // mission change / complete / quit: RestoreAll writes every prior back; the deferred `:off` of the next mission is then a no-op
        FakeMem m; SkullBook b;
        CHECK(b.Apply(m, kFamine) == SkullApply::Applied && b.Apply(m, kBlind) == SkullApply::Applied && b.Records() == 2);
        CHECK(b.RestoreAll(m) == 2 && m.arr[kFamine] == 0 && m.arr[kBlind] == 0 && b.Records() == 0);
        m.arr[kFamine] = 1;                                              // next mission: the player's own Famine
        CHECK(b.Undo(m, kFamine) == SkullUndo::NoRecord && m.arr[kFamine] == 1);
        CHECK(b.RestoreAll(m) == 0);
    }
    {   // M1: the module goes away: records dropped, NOTHING written (the memory is gone or reused)
        FakeMem m; SkullBook b;
        CHECK(b.Apply(m, kFamine) == SkullApply::Applied);
        const int before = m.writes;
        m.avail = SkullAvail::NotYet;                                    // UninstallSkullLive: instance 0
        CHECK(b.RestoreAll(m) == 0 && m.writes == before && b.Records() == 0);
        m.avail = SkullAvail::Ready; m.arr[kFamine] = 1;                 // the module is back (reloaded): fresh array
        CHECK(b.Undo(m, kFamine) == SkullUndo::NoRecord && m.arr[kFamine] == 1);
    }
    {   // M1: a reload at the same address is a NEW instance: the old record is never used for a write
        FakeMem m; SkullBook b;
        CHECK(b.Apply(m, kFamine) == SkullApply::Applied);
        m.instance = 2; m.arr[kFamine] = 1;                              // reloaded; the new image's byte is 1 (its own state)
        const int before = m.writes;
        CHECK(b.Undo(m, kFamine) == SkullUndo::Dropped && m.writes == before && m.arr[kFamine] == 1);
        CHECK(b.Apply(m, kBlind) == SkullApply::Applied);
        m.instance = 3; m.arr[kBlind] = 0;                               // the third image starts with its own clean array
        CHECK(b.Apply(m, kBlind) == SkullApply::Applied && b.Records() == 1);  // stale record cleared, read afresh
        CHECK(b.RestoreAll(m) == 1);
    }
    {   // DropAll (EffectsOnHalo1Gone): forgets everything, writes nothing
        FakeMem m; SkullBook b;
        b.Apply(m, kFamine); b.Apply(m, kBlind);
        const int before = m.writes;
        b.DropAll();
        CHECK(b.Records() == 0 && m.writes == before && b.RestoreAll(m) == 0 && m.writes == before);
    }
    {   // availability: not installed yet = held, signature missing = skipped; out-of-range index refused; failures reported
        FakeMem m; SkullBook b;
        m.avail = SkullAvail::NotYet;
        CHECK(b.Apply(m, kFamine) == SkullApply::NotReady);
        m.avail = SkullAvail::Unsupported;
        CHECK(b.Apply(m, kFamine) == SkullApply::Unsupported);
        m.avail = SkullAvail::Ready;
        CHECK(b.Apply(m, -1) == SkullApply::Unsupported && b.Apply(m, kCeSkullArraySize) == SkullApply::Unsupported && m.writes == 0);
        CHECK(b.Undo(m, 99) == SkullUndo::NoRecord && b.RestoreAll(m) == 0);
        m.readOk = false;
        CHECK(b.Apply(m, kFamine) == SkullApply::NotReady && !b.Has(kFamine));
        m.readOk = true; m.writeOk = false;
        CHECK(b.Apply(m, kFamine) == SkullApply::Failed && !b.Has(kFamine) && m.arr[kFamine] == 0);
        m.writeOk = true;
        CHECK(b.Apply(m, kFamine) == SkullApply::Applied);
        m.writeOk = false;
        CHECK(b.Undo(m, kFamine) == SkullUndo::WriteFailed && !b.Has(kFamine));  // the record is gone either way (no endless retry)
    }

    // ---- start-apply gate (F2b m1/m2): the menu start must not count; a same-module reinstall keeps the state -------------------------
    {
        StartGate g;
        CHECK(!g.Seen() && g.Count() == 0);
        g.OnApply();                                                     // an apply with no campaign load before it (the main menu start)
        CHECK(!g.Seen() && g.Ignored() == 1);
        g.OnLoad(false);                                                 // the load is the ui level: not a campaign mission
        g.OnApply();
        CHECK(!g.Seen() && g.Ignored() == 2);
        g.OnLoad(true);                                                  // a campaign load arms it; nothing seen until its apply
        CHECK(!g.Seen());
        g.OnApply();
        CHECK(g.Seen() && g.Count() == 1 && g.Ignored() == 2);
        g.OnApply();                                                     // a second apply in one start is counted (logged: >1 is suspicious)
        CHECK(g.Seen() && g.Count() == 2);
        // a same-module reinstall does not touch the gate (the owner keeps the object): the seen state survives
        CHECK(g.Seen());
        g.OnLoad(true);                                                  // the next campaign load: the old apply no longer counts
        CHECK(!g.Seen() && g.Count() == 0);
        g.OnLoad(false);                                                 // quitting to the menu disarms it again
        g.OnApply();
        CHECK(!g.Seen());
        // with the book: an apply needs the gate, a menu apply cannot make an owned-looking read happen early
        FakeMem m; SkullBook b;
        StartGate g2;
        g2.OnLoad(true);
        m.startSeen = g2.Seen();
        CHECK(b.Apply(m, Idx("blind")) == SkullApply::NotReady);
        g2.OnApply(); m.startSeen = g2.Seen();
        CHECK(b.Apply(m, Idx("blind")) == SkullApply::Applied);
    }

    // ---- with the queue: a skull command is never HaloScript; an owned apply's timer undo is harmless; same skull merges -----
    {
        EffectQueue q;
        Gate g; g.inMission = true; g.engineReady = true; g.game = Game::Ce;
        q.Tick(0, g);
        q.Add(81108, 1);                                                 // Famine trap
        auto a = q.Tick(kTrapSettleMs, g);
        CHECK(a.size() == 1 && a[0].kind == Action::Apply && IsSkullCommand(a[0].command) && a[0].durationMs == 30000);
        CHECK(q.ActiveTimers() == 1);                                    // the undo is non-empty, so the timer exists
        auto u = q.Tick(kTrapSettleMs + 30000, g);
        CHECK(u.size() == 1 && u[0].kind == Action::Undo && u[0].command == "skull:famine:off");
        // two of the same skull while held merge (ADR-006 5) into one apply with the added duration, capped at 3x
        EffectQueue q2;
        q2.Tick(0, g);
        CHECK(q2.Add(81110, 1) == Enqueue::Queued && q2.Add(81110, 2) == Enqueue::Merged && q2.Add(81110, 3) == Enqueue::Merged && q2.Add(81110, 4) == Enqueue::Merged);
        auto m2 = q2.Tick(kTrapSettleMs, g);
        CHECK(m2.size() == 1 && m2[0].durationMs == 90000);
        // a mission change voids the timer; the undo is deferred to the next mission (and is a no-op there: no record, see above)
        EffectQueue q3;
        q3.Tick(0, g);
        q3.Add(81014, 1);
        CHECK(q3.Tick(kSettleMs, g).size() == 1);
        q3.OnMissionLoad(kSettleMs + 1000);
        CHECK(q3.DeferredUndos() == 1);
        auto c = q3.Tick(kSettleMs + 1000 + kSettleMs, g);
        CHECK(c.size() == 1 && c[0].kind == Action::Cleanup && c[0].command == "skull:grunt_birthday_party:off");
        // a different skull never replaces another's timer
        EffectQueue q4;
        q4.Tick(0, g);
        q4.Add(81108, 1);
        q4.Tick(kTrapSettleMs, g);
        q4.Add(81112, 2);
        q4.Tick(kTrapSettleMs + kMinGapMs, g);
        CHECK(q4.ActiveTimers() == 2);
    }

    // ---- Halo 2 (F3b) -------------------------------------------------------------------------------------------------------
    {
        // parse: the H2 table, ids from the research (bandana 15, grunt party 1, famine 4, black eye 8, catch 9, blind 6)
        CHECK(ParseSkullCommandFor("skull:bandana", true).index == 15 && ParseSkullCommandFor("skull:bandana", false).index == 14);
        CHECK(ParseSkullCommandFor("skull:grunt_birthday_party", true).index == 1 && ParseSkullCommandFor("skull:famine:off", true).off);
        CHECK(ParseSkullCommandFor("skull:black_eye", true).index == 8 && ParseSkullCommandFor("skull:catch", true).index == 9);
        CHECK(ParseSkullCommandFor("skull:blind", true).index == 6 && !ParseSkullCommandFor("skull:tilt", true).valid);
        CHECK(ParseSkullCommand("skull:blind").index == 17);               // the one-argument CE form is unchanged
        static_assert(kH2SkullCount == kSkullCount, "same six skulls in both games");
        for (size_t i = 0; i < kH2SkullCount; i++) {
            CHECK(kH2Skulls[i].ceIndex >= 0 && kH2Skulls[i].ceIndex < kH2SkullArraySize);
            CHECK(std::strcmp(kH2Skulls[i].name, kSkulls[i].name) == 0 && std::strcmp(kH2Skulls[i].hsSuffix, kSkulls[i].hsSuffix) == 0);  // same names/globals
            for (size_t j = i + 1; j < kH2SkullCount; j++) CHECK(kH2Skulls[i].ceIndex != kH2Skulls[j].ceIndex);
        }
        CHECK(ArrayFitsImage(0x15f25f0, 0x2000000, kH2SkullArraySize) && !ArrayFitsImage(0x1FFFFF0, 0x2000000, kH2SkullArraySize));
        CHECK(ArrayFitsImage(0x1FFFFE0, 0x2000000) && !ArrayFitsImage(0x1FFFFE0, 0x2000000, kH2SkullArraySize));                       // the CE default (0x20) still fits where H2 (0x23) does not

        // the book with a 0x23-byte fake array; an index >= 0x23 is refused, 0x20..0x22 are legal for H2 only
        struct H2Mem : FakeMem { uint8_t arr2[kH2SkullArraySize] = {};
            bool Read(int i, uint8_t* out) const { *out = arr2[i]; return true; }
            bool Write(int i, uint8_t v) { if (avail != SkullAvail::Ready) return false; arr2[i] = v; writes++; return true; } } m;
        H2SkullBook b;
        CHECK(b.Apply(m, kH2SkullArraySize) == SkullApply::Unsupported && b.Apply(m, -1) == SkullApply::Unsupported);
        CHECK(b.Apply(m, 0x22) == SkullApply::Applied && m.arr2[0x22] == 1 && b.Has(0x22));   // CE's book would refuse 0x22
        CHECK(b.Undo(m, 0x22) == SkullUndo::Restored && m.arr2[0x22] == 0);
        SkullBook ce;
        CHECK(ce.Apply(m, 0x22) == SkullApply::Unsupported);
        // owned skull never written / never switched off; apply, merge without re-read, off restores
        m.arr2[6] = 1;
        CHECK(b.Apply(m, 6) == SkullApply::Owned && m.writes == 2 && !b.Has(6));
        CHECK(b.Undo(m, 6) == SkullUndo::NoRecord && m.arr2[6] == 1);
        CHECK(b.Apply(m, 15) == SkullApply::Applied && b.Apply(m, 15) == SkullApply::Applied && b.Records() == 1);
        m.arr2[15] = 0;                                                    // a SetActiveSkulls reset cleared it: re-stored, record kept (m2)
        CHECK(b.Apply(m, 15) == SkullApply::Applied && m.arr2[15] == 1);
        CHECK(b.RestoreAll(m) == 1 && m.arr2[15] == 0 && b.Records() == 0);
        // unload: records dropped, nothing written; a new module instance kills an old record
        CHECK(b.Apply(m, 4) == SkullApply::Applied);
        const int w = m.writes;
        b.DropAll();
        CHECK(m.writes == w && m.arr2[4] == 1 && b.Undo(m, 4) == SkullUndo::NoRecord && m.writes == w);
        m.arr2[4] = 0;
        CHECK(b.Apply(m, 4) == SkullApply::Applied);
        m.instance = 2;                                                    // halo2.dll reloaded: the record is dead, the next apply starts fresh
        CHECK(b.Undo(m, 4) == SkullUndo::Dropped);
        // prior byte read only after a start apply
        H2SkullBook b2;
        m.startSeen = false; m.arr2[8] = 1;
        CHECK(b2.Apply(m, 8) == SkullApply::NotReady && m.arr2[8] == 1);
        m.startSeen = true;
        CHECK(b2.Apply(m, 8) == SkullApply::Owned);
        m.avail = SkullAvail::Unsupported;
        CHECK(b2.Apply(m, 8) == SkullApply::Unsupported);
        m.avail = SkullAvail::NotYet;
        CHECK(b2.Apply(m, 9) == SkullApply::NotReady);
    }

    // ---- the Halo 2 start gate: menu / engine-launch applies never count; settle fallback; arm resets ------------------------
    {
        StartGate g;
        g.OnApply();                                                       // engine launch: 0x38a00 runs once before any game_start
        CHECK(!g.Seen() && g.Ignored() == 1 && !g.Armed());
        g.OnLoad(false);                                                   // main-menu start
        g.OnApply();
        CHECK(!g.Seen() && !g.Armed());
        g.OnLoad(true);                                                    // campaign start arms
        CHECK(g.Armed() && !g.Seen());
        g.OnApply();
        CHECK(g.Seen() && g.Count() == 1);
        g.OnLoad(true);                                                    // restart: needs a new apply (or the settle)
        CHECK(!g.Seen());
        g.OnLoad(false);
        CHECK(!g.Armed());
        // the settle fallback: only an armed start, only after the delay, never with the clock going backwards
        CHECK(!StartSettled(false, 1000, 100000) && !StartSettled(true, 1000, 5999) && StartSettled(true, 1000, 6000));
        CHECK(!StartSettled(true, 10000, 9000) && StartSettled(true, 1000, 2000, 1000));
        static_assert(kH2StartSettleMs < kSettleMs, "the queue waits longer than the settle fallback");
    }

    // ---- with the queue (H2): a skull cell is returned with game H2, never as HaloScript to post; undo after a revert ---------
    {
        EffectQueue q;
        Gate g; g.inMission = true; g.engineReady = true; g.game = Game::H2; g.map = "03a_oldmombasa";
        q.Tick(0, g);
        q.Add(81012, 1);
        auto a = q.Tick(kSettleMs, g);
        CHECK(a.size() == 1 && a[0].game == Game::H2 && a[0].command == "skull:bandana" && a[0].durationMs == 30000);
        auto u = q.Tick(kSettleMs + 30000, g);
        CHECK(u.size() == 1 && u[0].kind == Action::Undo && u[0].game == Game::H2 && u[0].command == "skull:bandana:off");
        g.coopHold = true;                                                 // co-op: nothing is applied (ADR-006 7), skulls included
        EffectQueue qc;
        qc.Tick(0, g);
        qc.Add(81108, 1);
        CHECK(qc.Tick(kTrapSettleMs + 1000, g).empty());
        g.coopHold = false;
        CHECK(qc.Tick(kTrapSettleMs + 2000, g).size() == 1);
    }

    // ---- F3b QA fixes: m1 saved-mask ownership, m2 in-flight guard, m4 availability grace, m5 instance counter -----------------
    {
        // m1: a Mem with MaskOwns; the book treats a masked skull as Owned in Apply and never writes in Undo
        struct MaskMem : FakeMem {
            uint8_t arr2[kH2SkullArraySize] = {};
            uint64_t mask = 0;
            bool Read(int i, uint8_t* out) const { *out = arr2[i]; return true; }
            bool Write(int i, uint8_t v) { arr2[i] = v; writes++; return true; }
            bool MaskOwns(int i) const { return H2MaskOwns(mask, i); }
        } m;
        CHECK(H2MaskOwns(1ull << 2, 15) && !H2MaskOwns(1ull << 2, 6) && H2MaskOwns(1ull << 16, 1) && H2MaskOwns(1ull << 11, 4));
        CHECK(H2MaskOwns(1ull << 3, 8) && H2MaskOwns(1ull << 7, 9) && H2MaskOwns(1ull << 4, 6) && !H2MaskOwns(~0ull, 14));
        for (const auto& s : kH2Skulls) {                                     // every cell skull has exactly one mask row, bits distinct
            int rows = 0;
            for (const auto& b : kH2SkullBits) rows += b.id == s.ceIndex;
            CHECK(rows == 1);
        }
        H2SkullBook b;
        m.mask = 1ull << 6;                                                    // MCC saved "Famine"? bit 6 is not one of ours: nothing owned
        CHECK(b.Apply(m, 4) == SkullApply::Applied && b.Has(4));
        m.mask = 1ull << 11;                                                   // a late SetActiveSkulls shows the skull is the player's own
        const int w = m.writes;
        CHECK(b.Undo(m, 4) == SkullUndo::Dropped && m.writes == w && m.arr2[4] == 1);   // never switched off
        m.arr2[6] = 0; m.mask = 1ull << 4;                                     // Blind in the saved selection but the byte reads 0 (reset in flight)
        CHECK(b.Apply(m, 6) == SkullApply::Owned && m.arr2[6] == 0 && !b.Has(6));
        m.startSeen = false;                                                   // owned needs no start apply
        CHECK(b.Apply(m, 6) == SkullApply::Owned);
        SkullBook ce;                                                          // a Mem without MaskOwns (CE) is unchanged
        FakeMem cm;
        CHECK(ce.Apply(cm, 4) == SkullApply::Applied);

        // m2: the in-flight counter is released on every way out, and a stuck count goes stale
        InflightCounter c;
        StartGate g;
        g.OnLoad(true);
        { InflightCounter::Guard a(c, 1000, &g); CHECK(c.Count() == 1 && c.Busy(1500)); }
        CHECK(c.Count() == 0 && !c.Busy(1500) && g.Seen());
        try { InflightCounter::Guard a(c, 2000, &g); throw 1; } catch (int) {}
        CHECK(c.Count() == 0 && !c.Busy(2000));                                // unwound: released
        c.Begin(5000);                                                         // leaked on purpose (an unwind the guard never saw)
        CHECK(c.Busy(5000 + kInflightStaleMs - 1) && !c.Busy(5000 + kInflightStaleMs));
        c.Reset();
        CHECK(!c.Busy(5000));

        // m4: not Unsupported until the observer's retries had their grace period
        CHECK(AvailFor(true, true, 0, 0) == SkullAvail::Ready && AvailFor(false, false, 0, 99999) == SkullAvail::NotYet);
        CHECK(AvailFor(false, true, 1000, 1000) == SkullAvail::NotYet && AvailFor(false, true, 1000, 1000 + kUnsupportedGraceMs - 1) == SkullAvail::NotYet);
        CHECK(AvailFor(false, true, 1000, 1000 + kUnsupportedGraceMs) == SkullAvail::Unsupported);
        static_assert(kUnsupportedGraceMs > 10000, "longer than the observer's 10 s retry");

        // m5: a reload at the SAME base still gets a new identity; a snapshot of the old one never matches again
        InstanceCounter id;
        CHECK(id.Now() == 0 && !id.Matches(0));
        const uint64_t first = id.Publish();
        CHECK(first != 0 && id.Matches(first));
        id.Forget();
        CHECK(!id.Matches(first) && id.Now() == 0);
        const uint64_t second = id.Publish();                                  // same base address, new module instance
        CHECK(second != first && !id.Matches(first) && id.Matches(second));
        // the book: a record made under the first instance is dead under the second
        struct IdMem : FakeMem { InstanceCounter* c; uint8_t a2[kH2SkullArraySize] = {};
            uint64_t Instance() const { return c->Now(); }
            bool Read(int i, uint8_t* out) const { *out = a2[i]; return true; }
            bool Write(int i, uint8_t v) { if (!c->Now()) return false; a2[i] = v; return true; } } im;
        InstanceCounter ic;
        im.c = &ic;
        ic.Publish();
        H2SkullBook ib;
        CHECK(ib.Apply(im, 4) == SkullApply::Applied);
        ic.Forget();
        ic.Publish();
        CHECK(ib.Undo(im, 4) == SkullUndo::Dropped && im.a2[4] == 1);          // never restored into the new module
    }

    std::printf("skull live tests: %d checks, %d failed\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
