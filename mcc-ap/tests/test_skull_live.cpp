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
        int skullCells = 0, h2Cells = 0, reachCells = 0;
        for (size_t i = 0; i < kCellCount; i++) {
            const CellDef& c = kCells[i];
            if (!IsSkullCommand(c.apply)) continue;
            (c.game == Game::H2 ? h2Cells : c.game == Game::Reach ? reachCells : skullCells)++;
            const SlotDef* sl = FindSlot(c.id);
            const SkullGame sg = c.game == Game::H2 ? SkullGame::H2 : c.game == Game::Reach ? SkullGame::Reach : SkullGame::Ce;
            auto ap = ParseSkullCommandFor(c.apply, sg), un = ParseSkullCommandFor(c.undo, sg);
            CHECK(c.game == Game::Ce || c.game == Game::H2 || c.game == Game::Reach);
            CHECK(ap.valid && !ap.off && un.valid && un.off && ap.index == un.index);
            CHECK(sl && sl->durationMs > 0 && sl->group[0] && std::string(sl->group).rfind("skull_", 0) == 0);  // research finding 3
            CHECK(sl && std::string("skull:") + (sl->group + 6) == c.apply);  // group = skull_<name>: skulls never replace each other
        }
        CHECK(h2Cells == 6);     // F3b: the same six slots (Tilt absent), each a valid H2 row
        CHECK(skullCells == 6);  // 81012 Infinite Ammo = Bandana since playtest R1 (2026-11-29)
        CHECK(reachCells == 6);  // FX.R2: the same six slots in Halo: Reach (Tilt exists there but is not built)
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

    // ---- 8.REACH.FX FX.R2: Halo: Reach timed skulls (the mask is the observer's copy; a change is a HaloScript post, confirmed later by the skull_enable hook) ----
    {
        // table: engine id = bit of the mask (data/reach/skulls.json, tied by the gate), HS identifiers are the engine's spellings, no Tilt, every id inside the mask
        CHECK(ParseSkullCommandFor("skull:famine", SkullGame::Reach).index == 5 && ParseSkullCommandFor("skull:black_eye:off", SkullGame::Reach).index == 1);
        CHECK(ParseSkullCommandFor("skull:bandana", SkullGame::Reach).index == 18 && ParseSkullCommandFor("skull:grunt_birthday_party", SkullGame::Reach).index == 12);
        CHECK(ParseSkullCommandFor("skull:catch", SkullGame::Reach).index == 3 && ParseSkullCommandFor("skull:blind", SkullGame::Reach).index == 10);
        CHECK(ParseSkullCommandFor("skull:blind:off", SkullGame::Reach).off && !ParseSkullCommandFor("skull:tilt", SkullGame::Reach).valid);
        CHECK(ParseSkullCommandFor("skull:famine", SkullGame::Reach).index != ParseSkullCommandFor("skull:famine", SkullGame::Ce).index);   // each game has its own table
        for (size_t i = 0; i < kReachSkullCount; i++) {
            CHECK(kReachTimedSkulls[i].ceIndex >= 0 && kReachTimedSkulls[i].ceIndex < kReachSkullArraySize && kReachTimedSkulls[i].ceIndex != 7);
            CHECK(std::string(kReachTimedSkulls[i].hsSuffix).rfind("skull_", 0) == 0);
            for (size_t j = i + 1; j < kReachSkullCount; j++) CHECK(kReachTimedSkulls[i].ceIndex != kReachTimedSkulls[j].ceIndex && std::strcmp(kReachTimedSkulls[i].name, kReachTimedSkulls[j].name) != 0);
        }
        static_assert(kReachSkullCount == 6 && kReachSkullArraySize == 41, "six timed skulls in a 41-bit mask");
        // the posted statement
        char b[160];
        CHECK(ReachSkullStatement(5, true, b, sizeof(b)) && std::string(b) == "(if (not (game_is_cooperative)) (skull_enable skull_famine true))");
        CHECK(ReachSkullStatement(18, false, b, sizeof(b)) && std::string(b) == "(if (not (game_is_cooperative)) (skull_enable skull_bandanna false))");
        CHECK(ReachSkullStatement(12, true, b, sizeof(b)) && std::string(b).find("skull_birthday_party true") != std::string::npos);
        CHECK(!ReachSkullStatement(7, true, b, sizeof(b)) && b[0] == 0);                    // Tilt: not built
        CHECK(!ReachSkullStatement(40, true, b, sizeof(b)) && !ReachSkullStatement(-1, true, b, sizeof(b)));
        CHECK(!ReachSkullStatement(5, true, b, 20) && b[0] == 0 && !ReachSkullStatement(5, true, nullptr, 0));   // does not fit: nothing
        CHECK(std::string(kReachSkullLine).find("game_is_cooperative") != std::string::npos);                    // co-op does nothing (QUESTIONS #38 c)
        // Reach cells: a timed slot with its own `:off`, group skull_<name>
        for (int id : { 81012, 81014, 81108, 81109, 81110, 81112 }) {
            const CellDef* c = FindCell(id, Game::Reach);
            CHECK(c && IsSkullCommand(c->apply) && std::string(c->undo) == std::string(c->apply) + ":off");
        }
        // an environment like Reach's: S (start mask) and the live mask; a post changes the live mask only when the hook reports it (Pump)
        struct ReachFake {
            uint64_t start = 0, live = 0;
            bool startOk = true, liveOk = true, postOk = true;
            enum { kPostChannel = 1 };
            SkullAvail avail = SkullAvail::Ready;
            uint64_t instance = 1;
            std::vector<std::pair<int, int>> pending;     // posted, not yet evaluated
            int posts = 0;
            SkullAvail Avail() const { return avail; }
            uint64_t Instance() const { return avail == SkullAvail::Ready ? instance : 0; }
            bool StartSeen() const { return startOk; }
            bool Read(int i, uint8_t* out) const { if (!liveOk) return false; *out = static_cast<uint8_t>((live >> i) & 1); return true; }
            bool MaskOwns(int i) const { return startOk && ((start >> i) & 1) != 0; }
            bool Write(int i, uint8_t v) {
                if (!postOk || avail != SkullAvail::Ready || !startOk) return false;
                pending.push_back({ i, v });
                posts++;
                return true;
            }
            void Pump() {   // the engine evaluates the lines and the skull_enable hook reports the new mask
                for (auto& p : pending) live = p.second ? (live | (1ull << p.first)) : (live & ~(1ull << p.first));
                pending.clear();
            }
        };
        const int fam = 5, blind = 10, band = 18;
        {   // apply -> one post; the mask changes when the hook sees it; the timer's :off posts the restore; nothing else is written
            ReachFake m; ReachSkullBook k;
            CHECK(k.Apply(m, fam) == SkullApply::Applied && m.posts == 1 && k.Has(fam) && m.live == 0);   // posted, not yet on
            m.Pump();
            CHECK(((m.live >> fam) & 1) == 1);
            CHECK(k.Undo(m, fam) == SkullUndo::Restored && m.posts == 2 && !k.Has(fam));
            m.Pump();
            CHECK(m.live == 0 && m.start == 0);
        }
        {   // an owned skull (a bit of S: the MCC menu set or the skull lock) is never posted on or off, however the live mask moves
            ReachFake m; ReachSkullBook k;
            m.start = 1ull << blind; m.live = m.start;
            CHECK(k.Apply(m, blind) == SkullApply::Owned && m.posts == 0 && !k.Has(blind));
            CHECK(k.Undo(m, blind) == SkullUndo::NoRecord && m.posts == 0);
            CHECK(k.RestoreAll(m) == 0 && m.posts == 0);
            m.live = 0;                                                           // a script switched it off meanwhile: still the player's own
            CHECK(k.Apply(m, blind) == SkullApply::Owned && m.posts == 0);
            // the live mask says it is on but S does not (a script turned it on before we looked): treated as owned too, nothing is posted
            ReachFake s; ReachSkullBook j;
            s.live = 1ull << band;   // (QA M1 accepted cost: the later record-less :off does switch such a script-set skull off, as #40 c allows)
            CHECK(j.Apply(s, band) == SkullApply::Owned && s.posts == 0 && j.Undo(s, band) == SkullUndo::Cleared && s.posts == 1);
        }
        {   // fail closed: no observed start, an unreadable mask, a module that is not ready: nothing is posted and nothing is recorded
            ReachFake m; ReachSkullBook k;
            m.startOk = false;
            CHECK(k.Apply(m, fam) == SkullApply::NotReady && m.posts == 0 && !k.Has(fam));
            m.startOk = true; m.liveOk = false;
            CHECK(k.Apply(m, fam) == SkullApply::NotReady && m.posts == 0);
            m.liveOk = true; m.avail = SkullAvail::NotYet;
            CHECK(k.Apply(m, fam) == SkullApply::NotReady && m.posts == 0);
            m.avail = SkullAvail::Ready;
            CHECK(k.Apply(m, 99) == SkullApply::Unsupported && k.Apply(m, -1) == SkullApply::Unsupported && m.posts == 0);   // outside the mask
            m.postOk = false;                                                       // the channel refuses: Failed, no record
            CHECK(k.Apply(m, fam) == SkullApply::Failed && !k.Has(fam) && m.posts == 0);
            m.postOk = true;
            CHECK(k.Apply(m, fam) == SkullApply::Applied && k.Has(fam));            // retried later: works
        }
        {   // a second apply while ours posts again without reading (the unread live bit would be our own 1), keeps the prior; one undo restores
            ReachFake m; ReachSkullBook k;
            CHECK(k.Apply(m, fam) == SkullApply::Applied);
            m.Pump();
            m.liveOk = false;                                                       // a read would fail: it must not read
            CHECK(k.Apply(m, fam) == SkullApply::Applied && k.Records() == 1 && m.posts == 2);
            m.liveOk = true;
            CHECK(k.Undo(m, fam) == SkullUndo::Restored && k.Records() == 0);
            m.Pump();
            CHECK(m.live == 0);
        }
        {   // mission end / next start: the records are DROPPED, nothing is written (the start re-applies the options mask); a later `:off` finds no record
            ReachFake m; ReachSkullBook k;
            CHECK(k.Apply(m, fam) == SkullApply::Applied && k.Apply(m, band) == SkullApply::Applied && k.Records() == 2);
            m.Pump();
            const int posts = m.posts;
            k.DropAll();
            CHECK(k.Records() == 0 && m.posts == posts);
            CHECK(k.Undo(m, fam) == SkullUndo::Cleared && m.posts == posts + 1);   // no record, not owned: a record-less off posts false (QA M1)
            CHECK(k.Undo(m, band) == SkullUndo::Cleared && m.posts == posts + 2);
            m.start = 1ull << band;
            CHECK(k.Undo(m, band) == SkullUndo::NoRecord && m.posts == posts + 2);  // owned: never touched
            m.start = 0;
            // RestoreAll (the CE / H2 teardown) would restore both: used only when the module is still the same
            m.live = 0;                                                             // (the next start reset the mask)
            CHECK(k.Apply(m, fam) == SkullApply::Applied && k.Apply(m, band) == SkullApply::Applied);
            CHECK(k.RestoreAll(m) == 2);
        }
        {   // a module reload at the same address: the record of the old instance is never restored into the new one
            ReachFake m; ReachSkullBook k;
            CHECK(k.Apply(m, fam) == SkullApply::Applied);
            const int posts = m.posts;
            m.instance = 2;
            CHECK(k.Undo(m, fam) == SkullUndo::Dropped && m.posts == posts);
            m.avail = SkullAvail::NotYet;                                           // unload: also nothing
            CHECK(k.Apply(m, band) == SkullApply::NotReady);
        }
        {   // QA M1: a checkpoint revert brought a skull back after our timer switched it off: the record-less :off posts false; an owned skull is left alone
            ReachFake m; ReachSkullBook k;
            CHECK(k.Apply(m, blind) == SkullApply::Applied);
            m.Pump();
            CHECK(k.Undo(m, blind) == SkullUndo::Restored);          // the timer's :off
            m.Pump();
            CHECK(m.live == 0 && !k.Has(blind));
            m.live = 1ull << blind;                                  // the revert restored the mask of the checkpoint
            const int posts = m.posts;
            CHECK(k.Undo(m, blind) == SkullUndo::Cleared && m.posts == posts + 1);   // the queue's revert undo
            m.Pump();
            CHECK(m.live == 0);
            ReachFake o; ReachSkullBook j;
            o.start = 1ull << blind; o.live = o.start;
            CHECK(j.Undo(o, blind) == SkullUndo::NoRecord && o.posts == 0);
            ReachFake n; ReachSkullBook i;                           // fail closed: no start / module / a failing channel
            n.startOk = false;
            CHECK(i.Undo(n, blind) == SkullUndo::NoRecord && n.posts == 0);
            n.startOk = true; n.postOk = false;
            CHECK(i.Undo(n, blind) == SkullUndo::WriteFailed);       // the caller retries through the queue
        }
        {   // QA m3: a failed post of a record-based :off keeps the record, the retry restores
            ReachFake m; ReachSkullBook k;
            CHECK(k.Apply(m, fam) == SkullApply::Applied);
            m.Pump();
            m.postOk = false;
            CHECK(k.Undo(m, fam) == SkullUndo::WriteFailed && k.Has(fam));
            m.postOk = true;
            CHECK(k.Undo(m, fam) == SkullUndo::Restored && !k.Has(fam));
        }
        {   // QA m1: a held (not ready) item goes to the back and does not pause the queue: another effect behind it can apply on the next tick
            EffectQueue q;
            Gate g; g.inMission = true; g.engineReady = true; g.game = Game::Reach; g.map = "m10";
            q.Tick(0, g);
            q.Add(81108, 1);   // Famine (skull)
            q.Add(81001, 2);   // a plain Reach cell
            auto a = q.Tick(kTrapSettleMs, g);
            CHECK(a.size() == 1 && a[0].command == "skull:famine");
            q.Failed(a[0], kTrapSettleMs, true);                     // NotReady: held
            auto b2 = q.Tick(kTrapSettleMs + 100, g);                // no 2 s pause
            CHECK(b2.size() == 1 && b2[0].id == 81001);
        }
        // queue: a Reach skull slot is timed (group skull_<name>), its undo is the `:off` of the same skull, a second same-slot item merges, m45 does not block it
        {
            EffectQueue q;
            Gate g; g.inMission = true; g.engineReady = true; g.game = Game::Reach; g.map = "m45";
            q.Tick(0, g);
            q.Add(81108, 1);
            auto a = q.Tick(kTrapSettleMs, g);
            CHECK(a.size() == 1 && a[0].game == Game::Reach && a[0].command == "skull:famine" && a[0].group == "skull_famine" && q.GroupActive("skull_famine"));
            auto u = q.Tick(kTrapSettleMs + 30000, g);
            CHECK(u.size() == 1 && u[0].kind == Action::Undo && u[0].command == "skull:famine:off" && u[0].game == Game::Reach);
            // the undo of a Reach skull is not produced for another game's gate
            q.Add(81014, 2);
            auto p = q.Tick(kTrapSettleMs + 30000 + kMinGapMs, g);
            CHECK(p.size() == 1 && p[0].command == "skull:grunt_birthday_party");
        }
    }

    std::printf("skull live tests: %d checks, %d failed\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
