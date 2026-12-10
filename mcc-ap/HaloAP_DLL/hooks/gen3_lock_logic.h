#pragma once
// Mission access, lock decision and per-load event gating for the Halo 3-engine games: Halo 3, ODST and Reach (ADR-007 d5/d6, QA 8.H3.B0 M2/M3, user D5/D7).
// Pure: no game memory, no MinHook, no Windows, so mcc-ap/tests/test_gen3_lock.cpp runs every rule on plain values. Written as data +
// rules, not as Halo 3 code: a game is a Traits row (digit, campaign id, path prefix, mission table); Halo 3 is the first row, Reach
// the second user (ODST still observe-only). Reach does not inject the quit sequence (QUESTIONS #33 c); see reach_observe.cpp.
//
// The rules, in the order the detours use them:
//  1. MissionAccess keeps what the launcher reported (Access items, completed missions, the final, or "this seed has no Halo 3").
//     Until the launcher has reported, EVERY pool mission counts as locked (fail closed, D7). Arrival / Epilogue (cutscene class) are
//     never locked and never a check (ADR-007 d2).
//  2. LoadGate::OnChange runs at the pre-hook of main_game_change_immediate for every load request. A campaign load of a locked pool
//     mission is BLOCKED (D5): by calling the original with NULL on the queued path (return address 0x12e6d8's caller 0x12e584, where
//     NULL is the engine's own return-to-menu, QA M3), and on every other path by letting the load finish, marking it locked, and
//     quitting to the menu with the CE-proven pause / teardown / resume sequence (QuitAfterLoad).
//  3. A locked load never sends a check event (D7, QA M2): MISSION_LOAD, MISSION_COMPLETE and CHAPTER are suppressed for the whole load.
//  4. After a win in a pool mission the next queued load is nulled too (quit after complete, ADR-007 d5); never armed by a cutscene win.
//     Traits::d9OpenMap exempts one map (ODST's hub: the flashback -> hub return loads; every exit from it is lock-checked).
#include "h3_observe_logic.h"
#include "shared/gen3_rows.h"

#include <atomic>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <mutex>
#include <set>

namespace haloap {
namespace gen3 {

    // ---- per-game data -------------------------------------------------------------------------------------------------------
    struct Traits {
        const char* tag;             // "H3"
        int digit;                   // the game digit of its ids: Access item / Complete location = digit * 100000 + 1000 * n
        int campaign;                // game_options campaign id of a campaign load (Halo 3: 1)
        const char* pathPrefix;      // MISSION_LOAD path up to the code: levels\solo\ (ODST: levels\atlas\)
        const Gen3MissionRow* rows;  // every campaign mission, MCC order
        size_t rowCount;
        int d9OpenMap = -1;          // a map the queued load after a win may enter (D9 skipped): ODST's hub (user 2026-12-09, #41 e); -1 = none
    };

    inline const Gen3MissionRow* FindByMap(const Traits& t, int mapId) {
        for (size_t i = 0; i < t.rowCount; i++)
            if (t.rows[i].mapId == mapId) return &t.rows[i];
        return nullptr;
    }
    inline const Gen3MissionRow* FindByN(const Traits& t, int n) {
        for (size_t i = 0; i < t.rowCount; i++)
            if (t.rows[i].n == n) return &t.rows[i];
        return nullptr;
    }
    inline bool IsPool(const Gen3MissionRow& r) { return !r.cutscene; }

    // "MISSION_LOAD: path='levels\solo\010_jungle\010_jungle' diff=<n>" (the launcher's ParseMissionLoad / ParseDiffToken read it).
    inline int FormatMissionLoad(char* buf, size_t cap, const Traits& t, const Gen3MissionRow& r, int diff) {
        return snprintf(buf, cap, "MISSION_LOAD: path='%s%s\\%s' diff=%d", t.pathPrefix, r.code, r.code, diff >= 0 && diff < 4 ? diff : -1);
    }

    // ---- what the launcher reported ------------------------------------------------------------------------------------------------
    enum class Report { Unknown, Off, On };

    class MissionAccess {
    public:
        // An Access item id of a Halo 2..Reach campaign mission: digit 2..6, id a multiple of 1000, n 1..99 (QA B0 m1: H2's skull
        // item 92000 is below 100000 and is not one). CE (digit 1) keeps its own ItemHandler and is never decoded here.
        static bool Decode(int64_t id, int* digit, int* n) {
            if (id < 200000 || id >= 700000 || id % 1000 != 0) return false;
            int d = static_cast<int>(id / 100000), k = static_cast<int>((id % 100000) / 1000);
            if (k < 1) return false;
            *digit = d;
            *n = k;
            return true;
        }
        bool AddItem(int64_t id) {
            int d, n;
            if (!Decode(id, &d, &n)) return false;
            std::lock_guard<std::mutex> lock(m_mutex);
            m_unlocked[d].insert(n);
            return true;
        }
        void SetCompleted(int digit, const std::set<int>& ns) {
            if (digit < 1 || digit > 6) return;
            std::lock_guard<std::mutex> lock(m_mutex);
            m_completed[digit] = ns;
        }
        // The final's n (0 = none). Also the "launcher has reported" mark: the launcher sends it after the completed list.
        void SetFinal(int digit, int n) {
            if (digit < 1 || digit > 6) return;
            std::lock_guard<std::mutex> lock(m_mutex);
            m_final[digit] = n < 0 ? 0 : n;
            m_report[digit] = Report::On;
        }
        // The seed has no such game: nothing of it is locked or checked.
        void SetOff(int digit) {
            if (digit < 1 || digit > 6) return;
            std::lock_guard<std::mutex> lock(m_mutex);
            m_report[digit] = Report::Off;
        }
        // Has every pool mission of this game been completed? (ODST hub-final goal gate, QA ODST B M2.) False until the launcher reported On.
        bool AllPoolCompleted(const Traits& t) const {
            std::lock_guard<std::mutex> lock(m_mutex);
            const int d = t.digit;
            if (d < 1 || d > 6 || m_report[d] != Report::On) return false;
            for (size_t i = 0; i < t.rowCount; i++)
                if (IsPool(t.rows[i]) && !m_completed[d].count(t.rows[i].n)) return false;
            return true;
        }
        // The final's n the launcher reported (0 = none / unreported).
        int FinalN(int digit) const {
            if (digit < 1 || digit > 6) return 0;
            std::lock_guard<std::mutex> lock(m_mutex);
            return m_final[digit];
        }
        Report State(int digit) const {
            if (digit < 1 || digit > 6) return Report::Unknown;
            std::lock_guard<std::mutex> lock(m_mutex);
            return m_report[digit];
        }
        // May mission n of this game be played? Cutscene-class and unknown missions: yes. Pool missions: no until the launcher has reported
        // (D7); then Off = yes, the final = every OTHER pool mission completed (QA B0 m2), any other = its Access item was received.
        bool Allowed(const Traits& t, int n) const {
            const Gen3MissionRow* row = FindByN(t, n);
            if (!row || !IsPool(*row)) return true;
            std::lock_guard<std::mutex> lock(m_mutex);
            const int d = t.digit;
            if (d < 1 || d > 6 || m_report[d] == Report::Unknown) return false;
            if (m_report[d] == Report::Off) return true;
            if (n == m_final[d]) {
                for (size_t i = 0; i < t.rowCount; i++) {
                    const Gen3MissionRow& r = t.rows[i];
                    if (!IsPool(r) || r.n == n) continue;
                    if (!m_completed[d].count(r.n)) return false;
                }
                return true;
            }
            return m_unlocked[d].count(n) != 0;
        }

    private:
        mutable std::mutex m_mutex;
        std::set<int> m_unlocked[7];
        std::set<int> m_completed[7];
        int m_final[7] = {};
        Report m_report[7] = {};
    };

    // The quit sequence waits kQuitSettleMs after the load started (QA B2 m1: the deadline is stored BEFORE the pending flag), and is
    // tried at most kQuitTries times, kQuitRetryMs apart, until the engine itself goes to the menu (a Quit change clears it, QA B2 m2).
    constexpr uint64_t kQuitSettleMs = 1500, kQuitRetryMs = 4000;
    constexpr int kQuitTries = 2;

    // ---- the lock decision -------------------------------------------------------------------------------------------------------------
    enum class Action { Allow, Null, QuitAfterLoad };
    enum class Why { Quit, BadOpts, NotCampaign, UnknownMap, Cutscene, SeedOff, Unlocked, Locked, LockedUnreported, AfterWin };

    inline const char* ActionName(Action a) { return a == Action::Allow ? "allow" : a == Action::Null ? "null" : "quit"; }
    inline const char* WhyName(Why w) {
        switch (w) {
        case Why::Quit: return "quit";
        case Why::BadOpts: return "badopts";
        case Why::NotCampaign: return "notcampaign";
        case Why::UnknownMap: return "unknownmap";
        case Why::Cutscene: return "cutscene";
        case Why::SeedOff: return "seedoff";
        case Why::Unlocked: return "unlocked";
        case Why::Locked: return "locked";
        case Why::LockedUnreported: return "unreported";
        case Why::AfterWin: return "afterwin";
        }
        return "?";
    }

    struct ChangeIn {
        bool optsNull = false;   // the quit-to-menu request
        bool readable = false;   // the options block could be read
        bool excluded = false;   // a run the lock must leave alone although it is mode 1 / campaign 1 (ODST Firefight: survival flag set)
        int mode = -1, camp = -1, map = -1;
        h3::ChangeSrc src = h3::ChangeSrc::Other;
    };
    struct ChangeOut {
        Action action = Action::Allow;
        Why why = Why::BadOpts;
        int n = 0;               // the mission's n when it is a known campaign map, else 0
        bool locked = false;     // the lock rule said no (whatever the action)
    };

    // Pure rule: what to do with this load request. `afterWin` = a pool mission was won and its queued next load has not come yet.
    inline ChangeOut Evaluate(const ChangeIn& in, const Traits& t, const MissionAccess& a, bool afterWin) {
        ChangeOut o;
        if (in.optsNull || (in.readable && h3::IsQuit(false, in.mode))) { o.why = Why::Quit; return o; }
        if (!in.readable) { o.why = Why::BadOpts; return o; }
        if (in.excluded || in.mode != 1 || in.camp != t.campaign) { o.why = Why::NotCampaign; return o; }
        const Gen3MissionRow* row = FindByMap(t, in.map);
        if (!row) { o.why = Why::UnknownMap; return o; }
        o.n = row->n;
        const Report st = a.State(t.digit);
        if (!IsPool(*row)) o.why = Why::Cutscene;
        else if (st == Report::Off) o.why = Why::SeedOff;
        else if (!a.Allowed(t, row->n)) { o.locked = true; o.why = st == Report::Unknown ? Why::LockedUnreported : Why::Locked; }
        else o.why = Why::Unlocked;
        // Null only where it is native: the queued path (QA M3). Any other path lets the load finish and quits after it.
        if (o.locked) o.action = in.src == h3::ChangeSrc::Queue ? Action::Null : Action::QuitAfterLoad;
        else if (afterWin && in.src == h3::ChangeSrc::Queue && in.map != t.d9OpenMap) { o.action = Action::Null; o.why = Why::AfterWin; }
        return o;
    }

    // ---- per-load state ----------------------------------------------------------------------------------------------------------------
    // One per game module. Everything is reset at attach and detach (a flag left set across an unload would act on the next mission).
    // The detours run on game threads, the shell detour on an MCC thread, the quit injection on the worker thread: all atomics.
    class LoadGate {
    public:
        void Reset() {
            m_pendingLocked = false; m_lockedLoad = false; m_afterWin = false; m_wonSent = false; m_quitPending = false;
            m_quitAt = 0; m_quitTries = 0;
        }

        // Pre-hook of every load request: the decision, and the flags it implies.
        ChangeOut OnChange(const ChangeIn& in, const Traits& t, const MissionAccess& a) {
            ChangeOut o = Evaluate(in, t, a, m_afterWin.load());
            m_pendingLocked = o.action == Action::QuitAfterLoad;     // consumed by the start of this load
            if (o.why == Why::Quit) { m_afterWin = false; m_quitPending = false; }  // the engine is going to the menu by itself
            else if (o.action == Action::Null) m_afterWin = false;   // the auto-advance after a win was refused (locked or quit-after-complete)
            return o;
        }

        // Post-hook of main_game_start. A fresh load consumes the lock flag (an unclassified start right after a locked change counts
        // as the load too: without the anchors reset and load are indistinguishable and a leak is the worse error). Returns true while
        // the current load is a locked one: no check event may leave.
        bool OnStart(h3::StartKind kind, uint64_t nowMs = 0) {
            const bool fresh = kind == h3::StartKind::Load || (kind == h3::StartKind::Other && m_pendingLocked.load());
            if (fresh) {
                m_afterWin = false;
                m_wonSent = false;
                const bool locked = m_pendingLocked.exchange(false);
                m_lockedLoad = locked;
                if (locked) ArmQuit(nowMs);
            } else if (kind == h3::StartKind::Reset) {
                m_afterWin = false;
                m_wonSent = false;
            }
            return m_lockedLoad.load();
        }

        // game_won: `was` = the engine's own level-won byte before the call (< 0 unreadable). first = the engine says this is the first
        // call of this start (an unreadable byte falls back to our own latch). arm = this win is a pool mission of a seed that plays the
        // game: only then it arms quit-after-complete and may send MISSION_COMPLETE (and never from a locked load).
        struct WonOut { bool first; bool send; };
        WonOut OnWon(int was, bool arm) {
            const bool first = was == 0 || (was < 0 && !m_wonSent.load());
            if (first) m_wonSent = true;
            if (first && arm) m_afterWin = true;
            return { first, first && arm && !m_lockedLoad.load() };
        }

        bool Suppressed() const { return m_lockedLoad.load(); }
        bool AfterWin() const { return m_afterWin.load(); }
        bool QuitPending() const { return m_quitPending.load(); }
        // true when the quit sequence is due now: pending, deadline reached. Each true is one injection; after kQuitTries the pending flag is
        // dropped, before that it stays set (retry kQuitRetryMs later) until MCC / the engine quits to the menu by itself (OnChange Quit).
        bool TakeQuit(uint64_t nowMs = UINT64_MAX) {
            if (!m_quitPending.load()) return false;              // pending first, then the deadline: the writer stores them in reverse
            if (nowMs < m_quitAt.load()) return false;
            if (++m_quitTries >= kQuitTries) m_quitPending = false;
            else m_quitAt = nowMs + kQuitRetryMs;
            return true;
        }
        // A shell message from MCC itself: its own teardown (0xD) makes our quit redundant.
        void NoteShell(int msg) { if (msg == 0xD) m_quitPending = false; }
        // The module attached while a mission was already loaded (m5): no change was seen, so the rule runs now. A locked mission is
        // marked locked and quits after the fact; any attach-late load sends no event of its own (the caller keeps no MISSION_LOAD).
        void OnAttachLate(bool locked, uint64_t nowMs = 0) {
            m_lockedLoad = locked;
            if (locked) ArmQuit(nowMs);
        }

    private:
        // QA B2 m1: the deadline is stored first, the pending flag second (release), so a reader that sees the flag sees a deadline.
        void ArmQuit(uint64_t nowMs) {
            m_quitTries = 0;
            m_quitAt.store(nowMs + kQuitSettleMs, std::memory_order_relaxed);
            m_quitPending.store(true, std::memory_order_release);
        }
        std::atomic<bool> m_pendingLocked{ false }, m_lockedLoad{ false }, m_afterWin{ false }, m_wonSent{ false }, m_quitPending{ false };
        std::atomic<uint64_t> m_quitAt{ 0 };
        std::atomic<int> m_quitTries{ 0 };
    };

    // The launcher's "H3_COMPLETED:2,7,10" list (after the prefix): mission numbers 1..99; empty, junk, zero and out-of-range entries are
    // skipped, so a malformed message can only lock more, never unlock.
    inline std::set<int> ParseNumberList(const char* text) {
        std::set<int> out;
        int cur = 0;
        bool have = false, bad = false;
        for (const char* p = text ? text : ""; ; p++) {
            const char c = *p;
            if (c >= '0' && c <= '9') {
                have = true;
                if (cur < 1000) cur = cur * 10 + (c - '0');
            } else if (c == ',' || c == 0) {
                if (have && !bad && cur >= 1 && cur <= 99) out.insert(cur);
                cur = 0; have = false; bad = false;
                if (c == 0) break;
            } else {
                bad = true;
            }
        }
        return out;
    }

    // Which shell messages may carry the fallback quit injection: plain ones only (QA B2 m5), never the pause pair, UI / exit (2), revert (3),
    // restart (4) or the teardown itself.
    inline bool ShellMayInject(int msg) { return msg != 0 && msg != 1 && msg != 2 && msg != 3 && msg != 4 && msg != 0xD; }

}  // namespace gen3
}  // namespace haloap
