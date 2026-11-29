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

    constexpr std::string_view kSkullPrefix = "skull:";
    constexpr std::string_view kSkullOffSuffix = ":off";

    inline bool IsSkullCommand(std::string_view cmd) { return cmd.substr(0, kSkullPrefix.size()) == kSkullPrefix; }

    struct SkullCmd {
        bool valid = false;   // a known skull name
        bool off = false;     // "skull:<name>:off"
        int index = -1;       // CE array index
    };
    inline SkullCmd ParseSkullCommand(std::string_view cmd) {
        SkullCmd r;
        if (!IsSkullCommand(cmd)) return r;
        cmd.remove_prefix(kSkullPrefix.size());
        if (cmd.size() > kSkullOffSuffix.size() && cmd.substr(cmd.size() - kSkullOffSuffix.size()) == kSkullOffSuffix) {
            r.off = true;
            cmd.remove_suffix(kSkullOffSuffix.size());
        }
        for (const auto& s : kSkulls) {
            if (cmd == s.name) {
                if (s.ceIndex < 0 || s.ceIndex >= kCeSkullArraySize) return r;  // never an index outside the array
                r.valid = true;
                r.index = s.ceIndex;
                return r;
            }
        }
        return r;
    }

    // ---- environment the book works against (the real one: skull_live.cpp; the tests: a fake array) -----------------------
    enum class SkullAvail { NotYet, Unsupported, Ready };  // NotYet: the install pass has not run; Unsupported: array unresolved

    enum class SkullApply {
        Applied,      // we set it: a record exists, the timer's `:off` will put it back
        Owned,        // it was already on (player's own): ack, nothing to restore
        NotReady,     // module not installed yet / no game-start apply seen for this start / byte unreadable: held, retried
        Unsupported,  // this build cannot do skulls (array not resolved): skip the item
        Failed,       // the store failed: retried
    };
    enum class SkullUndo { NoRecord, Restored, Dropped, WriteFailed };

    // Mem: Avail() -> SkullAvail, Instance() -> uint64_t (0 = none; changes whenever the module changes), StartSeen() -> bool,
    // Read(int index, uint8_t* out) -> bool, Write(int index, uint8_t value) -> bool (the real one re-checks the module identity).
    class SkullBook {
    public:
        template <class Mem> SkullApply Apply(Mem& m, int index) {
            if (index < 0 || index >= kCeSkullArraySize) return SkullApply::Unsupported;
            const SkullAvail av = m.Avail();
            if (av == SkullAvail::Unsupported) return SkullApply::Unsupported;
            if (av != SkullAvail::Ready || m.Instance() == 0) return SkullApply::NotReady;
            Rec& r = m_rec[index];
            if (r.weSet && r.instance != m.Instance()) r = Rec{};  // a record of another module instance is dead (M1)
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

        // `skull:<name>:off`: restore our own change; nothing when we did not make one (M3).
        template <class Mem> SkullUndo Undo(Mem& m, int index) {
            if (index < 0 || index >= kCeSkullArraySize) return SkullUndo::NoRecord;
            Rec r = m_rec[index];
            m_rec[index] = Rec{};
            if (!r.weSet) return SkullUndo::NoRecord;
            if (m.Avail() != SkullAvail::Ready || r.instance != m.Instance()) return SkullUndo::Dropped;
            return m.Write(index, r.prior) ? SkullUndo::Restored : SkullUndo::WriteFailed;
        }

        // Mission teardown / complete / quit / the next mission load: put every changed skull back (records of another module
        // instance are dropped without a write). Returns how many bytes were written.
        template <class Mem> int RestoreAll(Mem& m) {
            int n = 0;
            for (int i = 0; i < kCeSkullArraySize; i++) {
                if (!m_rec[i].weSet) continue;
                if (Undo(m, i) == SkullUndo::Restored) n++;
            }
            return n;
        }

        // The module is gone (unload / reload): forget everything, write nothing (M1).
        void DropAll() { m_rec.fill(Rec{}); }

        bool Has(int index) const { return index >= 0 && index < kCeSkullArraySize && m_rec[index].weSet; }
        int Records() const { int n = 0; for (const auto& r : m_rec) n += r.weSet ? 1 : 0; return n; }

    private:
        struct Rec { bool weSet = false; uint8_t prior = 0; uint64_t instance = 0; };
        std::array<Rec, kCeSkullArraySize> m_rec{};
    };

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
        uint64_t Count() const { return m_count.load(std::memory_order_acquire); }      // applies since the last campaign load (log: >1 = suspicious)
        uint64_t Ignored() const { return m_ignored.load(std::memory_order_relaxed); }  // applies outside a campaign load (the menu start)
    private:
        std::atomic<bool> m_armed{ false };
        std::atomic<uint64_t> m_count{ 0 };
        std::atomic<uint64_t> m_ignored{ 0 };
    };

    // A signature-resolved byte address must lie inside the active array that the module's own code names; the pure part of that
    // check (skull_live.cpp does the memory part): the array has to fit inside the image and lie in a data section.
    inline bool ArrayFitsImage(uint64_t arrayRva, uint64_t imageSize) {
        return arrayRva != 0 && arrayRva + kCeSkullArraySize <= imageSize;
    }

}  // namespace fx
}  // namespace haloap
