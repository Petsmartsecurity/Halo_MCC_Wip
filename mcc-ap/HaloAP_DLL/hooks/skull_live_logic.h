#pragma once
// Pure logic of the timed skulls (ADR-006 6, docs/research/timed-skulls.md, QA phase8-fx-F2a-qa.md M1..M3). No game memory, no Windows:
// mcc-ap/tests/test_skull_live.cpp drives it with a fake byte array. NOT thread-safe: the owner (effects.cpp) holds its mutex.
//
// A `skull:<name>` cell writes ONE byte of the engine's active-skull array (CE: one byte per engine skull id) from the worker
// thread, and `skull:<name>:off` (the cell's undo) puts the player's own state back. The record rules:
//  - the prior byte is read only after the game-start skull apply fired for THIS mission start (M2): until then the item waits
//    (NotReady), because that apply only ever SETS bytes, so an earlier read could miss a skull the player owns;
//  - a byte that is already set when we look is the player's own (menu skull, skullsanity forced skull): ack, no record, nothing
//    to restore, and `:off` never writes for it (M3), so an owned skull is never switched off;
//  - a second apply of the same skull while our record is live stores 1 again WITHOUT reading (the read would see our own 1 and
//    lose the undo; a reset may also have cleared the byte, QA m2). The queue's merge rule (ADR-006 5) already folded pending ones;
//  - `:off`, mission teardown / complete / quit, and a new mission load (restart, QA m3) write the prior byte back, but only for a
//    record created in the same module instance; with no record `:off` writes nothing (M3: the deferred next-mission undo, or an
//    undo of an Owned apply);
//  - the module going away (unload / reload) drops every record and writes nothing (M1): the memory is gone or reused.
#include <array>
#include <atomic>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <string_view>

namespace haloap {
namespace fx {

    constexpr int kCeSkullArraySize = 0x20;  // CE engine skull ids (research 0.1): reset 0xb22438 zeroes 0x20 bytes
    constexpr int kH2SkullArraySize = 0x23;  // H2 engine skull ids 0..34 (research 0.1): skull_active_query refuses id >= 0x23
    constexpr int kReachSkullArraySize = 41; // Reach engine skull ids 0..40 = the bits of the skull mask (skull_enable refuses id >= 0x29, reach-effects.md 5)

    // name = the cell text after "skull:", ceIndex = byte offset in the CE active array (= storage RVA - array RVA), hsSuffix = the
    // engine's own global `debug_ice_cream_flavor_status_<hsSuffix>` (the gate ties it to the array). One row per line: the gate
    // check_effect_natives.py parses them with a regex.
    struct SkullDef { const char* name; int ceIndex; const char* hsSuffix; };
    constexpr SkullDef kSkulls[] = {
        { "bandana", 14, "bandanna" },
        { "grunt_birthday_party", 11, "grunt_birthday_party" },
        { "famine", 4, "famine" },
        { "black_eye", 10, "black_eye" },
        { "catch", 20, "catch" },
        { "blind", 17, "blind" },
    };
    constexpr size_t kSkullCount = sizeof(kSkulls) / sizeof(kSkulls[0]);

    // Halo 2 (F3b): same names, the second field is the H2 engine skull id = byte offset in the H2 active array (storage RVA - array RVA of
    // the engine's own `debug_ice_cream_flavor_status_<suffix>` global; the gate h2-effect-commands ties each row to it). Tilt is absent in
    // both games. Same one-row-per-line shape as kSkulls (the gate parses it with the same regex).
    constexpr SkullDef kH2Skulls[] = {
        { "bandana", 15, "bandanna" },
        { "grunt_birthday_party", 1, "grunt_birthday_party" },
        { "famine", 4, "famine" },
        { "black_eye", 8, "black_eye" },
        { "catch", 9, "catch" },
        { "blind", 6, "blind" },
    };
    constexpr size_t kH2SkullCount = sizeof(kH2Skulls) / sizeof(kH2Skulls[0]);

    // Halo: Reach (FX.R2): the second field is the engine skull id = the bit of the skull mask = the position of the identifier in the engine's 41-entry skull
    // name table (the gate reach-effect-commands ties each row to the table and to data/reach/skulls.json); the third is the HaloScript enum identifier of that
    // skull (note the engine's own spellings: skull_bandanna with two n, skull_birthday_party). Tilt exists in Reach (7) but is not built (QUESTIONS #38 e).
    // Same one-row-per-line shape as kSkulls (the gate parses it with the same regex).
    constexpr SkullDef kReachTimedSkulls[] = {
        { "bandana", 18, "skull_bandanna" },
        { "grunt_birthday_party", 12, "skull_birthday_party" },
        { "famine", 5, "skull_famine" },
        { "black_eye", 1, "skull_black_eye" },
        { "catch", 3, "skull_catch" },
        { "blind", 10, "skull_blind" },
    };
    constexpr size_t kReachSkullCount = sizeof(kReachTimedSkulls) / sizeof(kReachTimedSkulls[0]);
    // The one line a Reach skull change posts (the first %s = the identifier, the second = true / false). Guarded like every Reach statement: a co-op game does nothing.
    constexpr const char* kReachSkullLine = "(if (not (game_is_cooperative)) (skull_enable %s %s))";
    // The statement for engine skull id `engineId` on / off into out; false (out empty) for an id that is not a Reach timed skull or when it does not fit.
    inline bool ReachSkullStatement(int engineId, bool on, char* out, size_t cap) {
        if (!out || !cap) return false;
        out[0] = 0;
        const char* ident = nullptr;
        for (const auto& s : kReachTimedSkulls) if (s.ceIndex == engineId) ident = s.hsSuffix;
        if (!ident) return false;
        const char* args[2] = { ident, on ? "true" : "false" };
        size_t n = 0, a = 0;
        for (const char* f = kReachSkullLine; *f; f++) {
            const char* put = f;
            size_t len = 1;
            if (f[0] == '%' && f[1] == 's' && a < 2) {
                put = args[a];
                len = 0;
                while (put[len]) len++;
                a++;
                f++;
            }
            if (n + len + 1 > cap) { out[0] = 0; return false; }
            for (size_t i = 0; i < len; i++) out[n++] = put[i];
        }
        out[n] = 0;
        return a == 2;
    }

    // The MCC skull mask bit that 0x38a00 (skull_apply_opts) maps to each H2 engine id above: { engine id, mask bit }. Tied to
    // data/halo2/skulls.json (the frozen catalog) by tests/test_h2_effect_commands.py. One row per line.
    struct SkullBit { int id; int bit; };
    constexpr SkullBit kH2SkullBits[] = {
        { 15, 2 },
        { 1, 16 },
        { 4, 11 },
        { 8, 3 },
        { 9, 7 },
        { 6, 4 },
    };
    // true = the player's saved MCC selection (settings+0x48) contains this engine skull: it is theirs, whatever the array says now.
    inline bool H2MaskOwns(uint64_t mask, int engineId) {
        for (const auto& b : kH2SkullBits) if (b.id == engineId) return ((mask >> b.bit) & 1) != 0;
        return false;
    }

    constexpr std::string_view kSkullPrefix = "skull:";
    constexpr std::string_view kSkullOffSuffix = ":off";

    inline bool IsSkullCommand(std::string_view cmd) { return cmd.substr(0, kSkullPrefix.size()) == kSkullPrefix; }

    struct SkullCmd {
        bool valid = false;   // a known skull name
        bool off = false;     // "skull:<name>:off"
        int index = -1;       // CE array index
    };
    enum class SkullGame { Ce, H2, Reach };
    // The game picks the table and the array bound (the CE call sites keep the one-argument form).
    inline SkullCmd ParseSkullCommandFor(std::string_view cmd, SkullGame game) {
        SkullCmd r;
        if (!IsSkullCommand(cmd)) return r;
        cmd.remove_prefix(kSkullPrefix.size());
        if (cmd.size() > kSkullOffSuffix.size() && cmd.substr(cmd.size() - kSkullOffSuffix.size()) == kSkullOffSuffix) {
            r.off = true;
            cmd.remove_suffix(kSkullOffSuffix.size());
        }
        const SkullDef* rows = game == SkullGame::Reach ? kReachTimedSkulls : game == SkullGame::H2 ? kH2Skulls : kSkulls;
        const size_t n = game == SkullGame::Reach ? kReachSkullCount : game == SkullGame::H2 ? kH2SkullCount : kSkullCount;
        const int bound = game == SkullGame::Reach ? kReachSkullArraySize : game == SkullGame::H2 ? kH2SkullArraySize : kCeSkullArraySize;
        for (size_t i = 0; i < n; i++) {
            if (cmd == rows[i].name) {
                if (rows[i].ceIndex < 0 || rows[i].ceIndex >= bound) return r;  // never an index outside the array
                r.valid = true;
                r.index = rows[i].ceIndex;
                return r;
            }
        }
        return r;
    }
    inline SkullCmd ParseSkullCommandFor(std::string_view cmd, bool h2) { return ParseSkullCommandFor(cmd, h2 ? SkullGame::H2 : SkullGame::Ce); }
    inline SkullCmd ParseSkullCommand(std::string_view cmd) { return ParseSkullCommandFor(cmd, SkullGame::Ce); }

    // ---- environment the book works against (the real one: skull_live.cpp; the tests: a fake array) -----------------------
    enum class SkullAvail { NotYet, Unsupported, Ready };  // NotYet: the install pass has not run; Unsupported: array unresolved

    enum class SkullApply {
        Applied,      // we set it: a record exists, the timer's `:off` will put it back
        Owned,        // it was already on (player's own): ack, nothing to restore
        NotReady,     // module not installed yet / no game-start apply seen for this start / byte unreadable: held, retried
        Unsupported,  // this build cannot do skulls (array not resolved): skip the item
        Failed,       // the store failed: retried
    };
    enum class SkullUndo { NoRecord, Restored, Dropped, WriteFailed, Cleared };  // Cleared: a record-less off posted (post-channel games only)

    // Mem: Avail() -> SkullAvail, Instance() -> uint64_t (0 = none; changes whenever the module changes), StartSeen() -> bool,
    // Read(int index, uint8_t* out) -> bool, Write(int index, uint8_t value) -> bool (the real one re-checks the module identity).
    // N = the game's array size: the CE book is `SkullBook`, the Halo 2 one `H2SkullBook` (same rules, a different bound).
    template <int N> class SkullBookT {
    public:
        // Optional Mem::MaskOwns(index): the game's saved skull selection contains the skull (H2, F3b QA m1). A late SetActiveSkulls can
        // set an owned skull after our prior read, so an owned skull is never touched, whatever the byte said when we looked.
        template <class Mem> static bool MaskOwns(Mem& m, int index) {
            if constexpr (requires { m.MaskOwns(index); }) return m.MaskOwns(index);
            else return false;
        }

        template <class Mem> SkullApply Apply(Mem& m, int index) {
            if (index < 0 || index >= N) return SkullApply::Unsupported;
            const SkullAvail av = m.Avail();
            if (av == SkullAvail::Unsupported) return SkullApply::Unsupported;
            if (av != SkullAvail::Ready || m.Instance() == 0) return SkullApply::NotReady;
            Rec& r = m_rec[index];
            if (r.weSet && r.instance != m.Instance()) r = Rec{};  // a record of another module instance is dead (M1)
            if (!r.weSet && MaskOwns(m, index)) return SkullApply::Owned;  // the saved selection has it: ack, no record, nothing to restore
            if (!m.StartSeen()) return SkullApply::NotReady;       // M2: the game-start apply has not run for this start yet
            if (r.weSet) return m.Write(index, 1) ? SkullApply::Applied : SkullApply::Failed;  // no re-read (m2)
            uint8_t cur = 0;
            if (!m.Read(index, &cur)) return SkullApply::NotReady;
            if (cur != 0) return SkullApply::Owned;
            if (!m.Write(index, 1)) return SkullApply::Failed;
            r.weSet = true;
            r.prior = cur;
            r.instance = m.Instance();
            return SkullApply::Applied;
        }

        // Optional Mem::kPostChannel (Reach): the skull is changed by a post, and a checkpoint revert / Resume can bring a skull back that our
        // timer already switched off (QA 8.REACH.FX M1; the mask is in checkpointed game globals). So there a record-less `:off` posts `false`
        // for a skull that is not the player's own (idempotent), and a failed post keeps the record (m3: the caller retries).
        template <class Mem> static constexpr bool PostChannel() {
            if constexpr (requires { Mem::kPostChannel; }) return Mem::kPostChannel;
            else return false;
        }

        // `skull:<name>:off`: restore our own change; nothing when we did not make one (M3), except on a post channel (see above).
        template <class Mem> SkullUndo Undo(Mem& m, int index) {
            if (index < 0 || index >= N) return SkullUndo::NoRecord;
            Rec r = m_rec[index];
            m_rec[index] = Rec{};
            if (!r.weSet) {
                if constexpr (PostChannel<Mem>()) {
                    if (m.Avail() == SkullAvail::Ready && m.Instance() != 0 && m.StartSeen() && !MaskOwns(m, index))
                        return m.Write(index, 0) ? SkullUndo::Cleared : SkullUndo::WriteFailed;
                }
                return SkullUndo::NoRecord;
            }
            if (m.Avail() != SkullAvail::Ready || r.instance != m.Instance()) return SkullUndo::Dropped;
            if (MaskOwns(m, index)) return SkullUndo::Dropped;  // it turned out to be the player's own: never switch it off
            if (m.Write(index, r.prior)) return SkullUndo::Restored;
            if constexpr (PostChannel<Mem>()) m_rec[index] = r;   // m3: a failed post keeps the record, the retry finds it
            return SkullUndo::WriteFailed;
        }

        // Mission teardown / complete / quit / the next mission load: put every changed skull back (records of another module
        // instance are dropped without a write). Returns how many bytes were written.
        template <class Mem> int RestoreAll(Mem& m) {
            int n = 0;
            for (int i = 0; i < N; i++) {
                if (!m_rec[i].weSet) continue;
                if (Undo(m, i) == SkullUndo::Restored) n++;
            }
            return n;
        }

        // The module is gone (unload / reload): forget everything, write nothing (M1).
        void DropAll() { m_rec.fill(Rec{}); }

        bool Has(int index) const { return index >= 0 && index < N && m_rec[index].weSet; }
        int Records() const { int n = 0; for (const auto& r : m_rec) n += r.weSet ? 1 : 0; return n; }

    private:
        struct Rec { bool weSet = false; uint8_t prior = 0; uint64_t instance = 0; };
        std::array<Rec, N> m_rec{};
    };
    using SkullBook = SkullBookT<kCeSkullArraySize>;
    using H2SkullBook = SkullBookT<kH2SkullArraySize>;
    using ReachSkullBook = SkullBookT<kReachSkullArraySize>;   // Reach: one bit of the skull mask per index (reach_skull_live.h)

    // "Has the game-start skull apply fired for THIS campaign mission start?" (QA F2a M2, F2b m2). The apply function also runs for the
    // main-menu start (`levels\ui\ui`), which must not count: OnLoad(campaign) is called at every mission load (campaign = the path is a
    // campaign mission), and only an apply after a campaign load counts. Atomics: the load detour and the apply run on engine threads,
    // the worker reads. Survives a same-module reinstall because the owner keeps the object (F2b m1).
    class StartGate {
    public:
        void OnLoad(bool campaign) {
            m_count.store(0, std::memory_order_relaxed);
            m_armed.store(campaign, std::memory_order_release);
        }
        void OnApply() {
            if (m_armed.load(std::memory_order_acquire)) m_count.fetch_add(1, std::memory_order_acq_rel);
            else m_ignored.fetch_add(1, std::memory_order_relaxed);
        }
        bool Seen() const { return m_count.load(std::memory_order_acquire) > 0; }
        bool Armed() const { return m_armed.load(std::memory_order_acquire); }  // a campaign start is the current one (H2 settle fallback)
        uint64_t Count() const { return m_count.load(std::memory_order_acquire); }      // applies since the last campaign load (log: >1 = suspicious)
        uint64_t Ignored() const { return m_ignored.load(std::memory_order_relaxed); }  // applies outside a campaign load (the menu start)
    private:
        std::atomic<bool> m_armed{ false };
        std::atomic<uint64_t> m_count{ 0 };
        std::atomic<uint64_t> m_ignored{ 0 };
    };

    // A signature-resolved byte address must lie inside the active array that the module's own code names; the pure part of that
    // check (skull_live.cpp does the memory part): the array has to fit inside the image and lie in a data section.
    inline bool ArrayFitsImage(uint64_t arrayRva, uint64_t imageSize, int arraySize = kCeSkullArraySize) {
        return arrayRva != 0 && arrayRva + static_cast<uint64_t>(arraySize) <= imageSize;
    }

    // Halo 2 start gate (F3b). 0x38a00 (the skull apply the CE rules were written for) runs ONCE per engine launch in H2 (session telemetry:
    // one `ev=skull_apply` before the first `game_start`, none at a mission start or restart), and MCC's per-mission selection, if it comes
    // at all, reaches the engine through `SetActiveSkulls` 0x523a0, whose timing against `game_start` is not known (R). So the rule is the
    // StartGate's (an apply after a campaign start arm counts, the main menu never) plus the settle fallback: armed and kH2StartSettleMs
    // passed with no apply in flight. The queue waits kSettleMs (8 s) after a mission load before it applies anything, which is longer,
    // so the EFFECTIVE rule is "8 s after the load, and no apply in flight"; the apply-seen path only matters before that. Ownership is
    // additionally protected by the saved-mask check (H2MaskOwns, F3b QA m1).
    constexpr uint64_t kH2StartSettleMs = 5000;
    inline bool StartSettled(bool armed, uint64_t armedMs, uint64_t nowMs, uint64_t settleMs = kH2StartSettleMs) {
        return armed && nowMs >= armedMs && nowMs - armedMs >= settleMs;
    }

    // Applies in flight (0x38a00 / SetActiveSkulls between Begin and End). Exception-safe through Guard, and stale-proof: a count that is
    // somehow stuck above 0 stops holding the gate shut kStaleMs after the last Begin (F3b QA m2).
    constexpr uint64_t kInflightStaleMs = 10000;
    class InflightCounter {
    public:
        void Begin(uint64_t nowMs) { m_lastBeginMs.store(nowMs, std::memory_order_relaxed); m_n.fetch_add(1, std::memory_order_acq_rel); }
        void End() { m_n.fetch_sub(1, std::memory_order_acq_rel); }
        void Reset() { m_n.store(0, std::memory_order_relaxed); }
        int Count() const { return m_n.load(std::memory_order_acquire); }
        bool Busy(uint64_t nowMs) const {
            return Count() > 0 && nowMs - m_lastBeginMs.load(std::memory_order_relaxed) < kInflightStaleMs;
        }
        struct Guard {  // RAII: End runs on every way out of the scope (return, C++ exception unwinding)
            Guard(InflightCounter& c, uint64_t nowMs, StartGate* g = nullptr) : m_c(c), m_g(g) { c.Begin(nowMs); }
            ~Guard() { if (m_g) m_g->OnApply(); m_c.End(); }
            Guard(const Guard&) = delete;
            Guard& operator=(const Guard&) = delete;
        private:
            InflightCounter& m_c;
            StartGate* m_g;
        };
    private:
        std::atomic<int> m_n{ 0 };
        std::atomic<uint64_t> m_lastBeginMs{ 0 };
    };

    // The module's identity for writes: a counter bumped on every publish (a new or reloaded module, even at the same base address, gets a
    // new value) and zeroed on every observed unload (F3b QA m5). A snapshot taken before a write must still match right before the store.
    class InstanceCounter {
    public:
        uint64_t Publish() { const uint64_t v = ++m_counter; m_now.store(v, std::memory_order_release); return v; }
        void Forget() { m_now.store(0, std::memory_order_release); }
        uint64_t Now() const { return m_now.load(std::memory_order_acquire); }
        bool Matches(uint64_t snap) const { return snap != 0 && snap == Now(); }
    private:
        uint64_t m_counter = 0;  // worker thread only (Publish)
        std::atomic<uint64_t> m_now{ 0 };
    };

    // Availability while the observer is still installing (F3b QA m4): a Commit without the array does not mean "unsupported" until the
    // observer's retry passes (about 2 s and 10 s after attach) have had their chance; until then the item waits.
    constexpr uint64_t kUnsupportedGraceMs = 30000;
    inline SkullAvail AvailFor(bool ready, bool attempted, uint64_t attemptMs, uint64_t nowMs) {
        if (ready) return SkullAvail::Ready;
        if (!attempted) return SkullAvail::NotYet;
        return nowMs >= attemptMs && nowMs - attemptMs >= kUnsupportedGraceMs ? SkullAvail::Unsupported : SkullAvail::NotYet;
    }

}  // namespace fx
}  // namespace haloap
