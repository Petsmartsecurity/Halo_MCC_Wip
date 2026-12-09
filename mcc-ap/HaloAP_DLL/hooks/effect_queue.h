#pragma once
// Pure logic of the effect queue (ADR-005, ADR-006). No game memory, no Windows, no clock of its own (the caller passes
// `nowMs`), so mcc-ap/tests/test_effects.cpp can drive it with a fake clock. NOT thread-safe: the owner (effects.cpp) locks.
//
// Rules (QUESTIONS #15 defaults, research 3.1/3.2): an effect is HELD, never dropped, until it can apply; at most one
// effect per kMinGapMs; nothing while not in a mission, dead or in a cutscene (phase A can only observe "in mission": the
// engine reads for dead/cinematic need the phase B frame hook, so those two gate fields stay at their permissive value);
// a settle delay after a mission load (the load hook fires before the scenario and the HS runtime are up); traps wait
// longer after a load; timed effects get their undo command at expiry; a mission change drops the timers and defers the undo
// commands to the next mission (undoing something that is not active is harmless: set false / physics_constants_reset /
// game_speed 1), so a stale timer can never fire into a different mission.
// Gravity and game speed live in checkpointed game state (QA M1): a checkpoint taken while one is active brings it back after a
// revert with no timer left. So once an effect of such a group (kStateGroups) has run, its neutral command is re-posted every
// kReassertMs whenever no effect of that group is active, and once in every following mission (idempotent).
// ADR-006: the queue holds game-neutral slots; Tick picks the cell of the game the Gate reports (an item with no cell for it
// stays held), a new index for a slot that is already pending MERGES into it (one-shots collapse, timed durations add up to 3x
// the base; the merged index counts as applied and the caller acks it), and Gate::coopHold holds everything.
// Undo/cleanup/re-assert commands belong to the game whose cell produced them and are only posted while that game is live
// (QA F1 M1): the neutral CE gravity command never goes into an H2 mission; it waits for the next CE mission.
// H2 (F3a, QA E0 + F3a M1): a mission change defers the undo of every H2 timed effect applied in that instance (running or over) to
// the next H2 mission, once: a checkpoint / save taken during the effect comes back on Resume with no revert signal. The cost is one
// `object_can_take_damage` that can clear a scenario's own protection at mission start. Gravity effects, their undo, cleanup
// and re-assert never run in the two maps whose scenario sets gravity itself (GroupBlockedOnMap). A checkpoint revert (OnRevert) restores
// state captured earlier, so every H2 timed effect applied in this mission instance gets its undo re-posted once after a short settle.
// Reach (FX.R1) follows the H2 rules for the revert / mission-change undo and for gravity (m45 sets it itself); the Gate's alive flag is real
// for Reach (a player death holds every apply until the revert / restart / next load, or 15 s). A Reach cell may hold several statements
// joined by '|' (SplitStatements): the effects layer posts them one after the other.
#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <deque>
#include <map>
#include <optional>
#include <set>
#include <string>
#include <tuple>
#include <string_view>
#include <utility>
#include <vector>

#include "effect_table.h"

namespace haloap {
namespace fx {

    constexpr uint64_t kMinGapMs = 10000;          // QUESTIONS #15: at most one effect per 10 s
    constexpr uint64_t kSettleMs = 8000;           // after a mission load: scenario + hs runtime + player unit must exist
    constexpr uint64_t kTrapSettleMs = 15000;      // traps: research 3.1.6 "never within 10 s of a mission load" (+ settle margin)
    constexpr size_t kQueueMax = 64;               // research 3.2 (a full queue is not an error: the launcher keeps the item in flight)
    constexpr uint64_t kReassertMs = 10000;        // QA M1: neutral gravity / speed re-asserted while nothing of that group runs
    constexpr uint64_t kRetryMs = 2000;            // after a failed post
    constexpr uint64_t kRevertSettleMs = 2000;     // after a checkpoint revert is seen: the restored state must be in place before the undo
    constexpr const char* kStateGroups[] = { "gravity", "speed" };

    struct Gate {
        bool inMission = false;
        bool engineReady = false;   // engine object + original slot-9 function resolved
        bool alive = true;          // CE / H2: phase A cannot read it, callers leave it true. Reach: false from a player death (unit_die hook) until the revert / restart / next load
        bool cutscene = false;      // phase A cannot read it: callers leave it false
        Game game = Game::None;     // the game whose hooks report "in mission" (ADR-006 3)
        bool coopHold = false;      // ADR-006 7 / QA E0 M3: holds everything while true. Set by the effects layer while the H2 game is co-op (or its state is
                                    // unreadable); CE co-op is unsupported by the mod and leaves it unset (QA F2a M4)
        bool noTick = false;        // H2: the game-tick anchor is missing, so a death revert cannot be seen: timed H2 cells are held (QA F3a m3)
        const char* map = "";       // mission code of the live H2 / Reach mission ("" = unknown / CE): GroupBlockedOnMap
    };

    struct Action {
        enum Kind { Apply, Undo, Cleanup, Reassert } kind;
        int id = 0;                 // item id (Apply) or the id whose undo this is
        long index = -1;            // AP item index (Apply only)
        int durationMs = 0;         // Apply: the (merged) duration this application runs for
        std::string command;        // HaloScript, without "HS: "
        Game game = Game::None;     // the game this command belongs to (its cell's game)
        std::string group;          // the slot's undo group ("" = none)
    };

    enum class Enqueue { Queued, Merged, Duplicate, AlreadyApplied, UnknownId, Full };  // Merged: the caller acks it like an applied item

    // "EFFECT: <id> <index>" -> (id, index). Strict: two non-negative decimal integers, nothing else.
    inline std::optional<std::pair<int, long>> ParseEffectMessage(std::string_view m) {
        constexpr std::string_view p = "EFFECT: ";
        if (m.substr(0, p.size()) != p) return std::nullopt;
        m.remove_prefix(p.size());
        auto num = [&m](long long& out) {
            size_t n = 0;
            long long v = 0;
            while (n < m.size() && m[n] >= '0' && m[n] <= '9' && n < 10) v = v * 10 + (m[n++] - '0');
            if (n == 0 || (n < m.size() && m[n] != ' ' && m[n] != '\0')) return false;
            out = v;
            m.remove_prefix(n);
            return true;
        };
        long long id = 0, idx = 0;
        if (!num(id)) return std::nullopt;
        if (m.empty() || m.front() != ' ') return std::nullopt;
        m.remove_prefix(1);
        if (!num(idx) || !m.empty() || id > 0x7FFFFFFF || idx > 0x7FFFFFFF) return std::nullopt;
        return std::make_pair(static_cast<int>(id), static_cast<long>(idx));
    }

    // A cell's text split at '|' into the statements to post, in order (Reach: Shields Down = the shield, then the stun; QUESTIONS #38 b). Empty pieces
    // are skipped; returns how many were stored (at most `cap`), 0 for an empty text or when there are more than `cap` pieces (the caller posts nothing).
    inline size_t SplitStatements(std::string_view cmd, std::string_view* out, size_t cap) {
        size_t n = 0;
        while (!cmd.empty()) {
            const size_t bar = cmd.find('|');
            const std::string_view piece = cmd.substr(0, bar);
            if (!piece.empty()) {
                if (n == cap) return 0;
                out[n++] = piece;
            }
            if (bar == std::string_view::npos) break;
            cmd.remove_prefix(bar + 1);
        }
        return n;
    }

    class EffectQueue {
    public:
        // The launcher re-sends everything it has not seen applied after each (re)connect, so an index already queued or
        // applied in this process is a Duplicate (ignored; the first copy is still in flight or done).
        Enqueue Add(int id, long index) {
            const SlotDef* slot = FindSlot(id);
            if (!slot) return Enqueue::UnknownId;
            if (m_applied.count(index)) return Enqueue::AlreadyApplied;  // its ack may have been lost: the caller re-acks
            if (m_seen.count(index)) return Enqueue::Duplicate;
            for (auto& p : m_pending) {  // ADR-006 5: the slot is already waiting: fold this one into it (no backlog flood)
                if (p.id != id) continue;
                if (slot->durationMs > 0) p.durationMs = (std::min)(p.durationMs + slot->durationMs, 3 * slot->durationMs);  // (parens: windows.h defines min)
                m_seen.insert(index);
                m_applied.insert(index);  // accounted for: a re-send is AlreadyApplied (re-acked), never queued again
                return Enqueue::Merged;
            }
            if (m_pending.size() >= kQueueMax) return Enqueue::Full;
            m_seen.insert(index);
            m_pending.push_back({ id, index, slot->durationMs });
            return Enqueue::Queued;
        }

        // A mission was (re)loaded: timers are dropped, their undo commands run once in the next playable window, and
        // the settle clock restarts. Pending effects stay queued.
        void OnMissionLoad(uint64_t nowMs) {
            VoidTimers();
            m_enteredMs = nowMs;
        }

        // A checkpoint revert (or restart) was seen in `game`'s mission (QA E0 M1): the engine state is back to an earlier moment, which can
        // contain an effect whose window is over (or whose timer we hold). Every timed effect of that game applied in THIS mission instance
        // gets its undo posted once, kRevertSettleMs from now; a still-running timer ends with it. H2 and Reach are wired (CE re-asserts).
        void OnRevert(uint64_t nowMs, Game game) {
            for (const auto& [key, undo] : m_touched) {
                if (key.first != game) continue;
                m_revert.insert({ game, undo, key.second });
                auto act = m_active.find(key.second);
                if (act != m_active.end() && act->second.game == game) m_active.erase(act);
                auto st = m_state.find(key);  // the undo below is the neutral post: the periodic re-assert starts after it
                if (st != m_state.end()) st->second.nextMs = nowMs + kRevertSettleMs + kReassertMs;
            }
            if (!m_revert.empty()) m_revertAtMs = nowMs + kRevertSettleMs;
        }

        // The post of `a` failed (engine/module not ready, free pool empty ...): nothing happened, so undo the bookkeeping and
        // try again after kRetryMs. An apply goes back to the FRONT of the queue; a failed undo/cleanup is kept (QA m1/m2).
        // hold = the item cannot go (not ready) but nothing was posted: no global retry pause and it goes to the BACK, so the items behind it are
        // not blocked (QA 8.REACH.FX m1: a Reach skull can be NotReady for a whole mission).
        void Failed(const Action& a, uint64_t nowMs, bool hold = false) {
            if (!hold) m_retryAtMs = nowMs + kRetryMs;
            if (a.kind == Action::Apply) {
                const SlotDef* d = FindSlot(a.id);
                if (d && d->durationMs > 0) {
                    auto it = m_active.find(d->group);
                    if (it != m_active.end() && it->second.id == a.id) m_active.erase(it);
                }
                bool folded = false;
                for (auto& p : m_pending) {  // QA F1 m1: a same-slot index queued while this one was in flight: one entry, not two
                    if (p.id != a.id) continue;
                    if (d && d->durationMs > 0) p.durationMs = (std::min)(p.durationMs + a.durationMs, 3 * d->durationMs);
                    m_foldedAcks.push_back({ a.id, a.index });  // accounted for (stays in m_applied): the caller acks it
                    folded = true;
                    break;
                }
                if (!folded) {
                    m_applied.erase(a.index);
                    if (hold) m_pending.push_back({ a.id, a.index, a.durationMs });
                    else m_pending.push_front({ a.id, a.index, a.durationMs });
                }
                m_hasApplied = m_hadApplied;
                m_lastApplyMs = m_prevApplyMs;
            } else if (a.kind == Action::Undo || a.kind == Action::Cleanup) {
                m_cleanup.insert({ a.game, a.command, a.group });
            }
        }

        // Call every 100-250 ms from the worker thread. Returns the commands to post now, in order.
        std::vector<Action> Tick(uint64_t nowMs, const Gate& g) {
            std::vector<Action> out;
            if (g.inMission && !m_wasIn) m_enteredMs = nowMs;  // entered a mission: settle clock
            if (!g.inMission && m_wasIn) VoidTimers();  // left it: this mission's timers are void
            m_wasIn = g.inMission;
            if (!g.inMission || !g.engineReady || g.coopHold) return out;  // hold everything (timers cannot run: they are void outside)

            for (auto it = m_active.begin(); it != m_active.end();) {  // expiry first: an undo is never delayed by the gap
                if (nowMs >= it->second.expireMs) {
                    out.push_back({ Action::Undo, it->second.id, -1, 0, it->second.undo, it->second.game, it->first });
                    auto st = m_state.find({ it->second.game, it->first });
                    if (st != m_state.end()) st->second.nextMs = nowMs + kReassertMs;  // the undo itself is the first neutral post
                    it = m_active.erase(it);
                } else ++it;
            }
            if (Since(nowMs, m_enteredMs) < kSettleMs) return out;
            if (nowMs >= m_retryAtMs) {
                for (auto c = m_cleanup.begin(); c != m_cleanup.end();) {  // only the live game's; the rest waits for its game
                    const auto& [game, cmd, group] = *c;
                    if (game != g.game || GroupBlockedOnMap(game, group.c_str(), g.map)) { ++c; continue; }
                    out.push_back({ Action::Cleanup, 0, -1, 0, cmd, game, group });
                    c = m_cleanup.erase(c);
                }
                if (nowMs >= m_revertAtMs) {  // after a checkpoint revert: the undo of every timed effect applied in this mission instance
                    for (auto c = m_revert.begin(); c != m_revert.end();) {
                        const auto& [game, cmd, group] = *c;
                        if (game != g.game) { ++c; continue; }
                        if (!GroupBlockedOnMap(game, group.c_str(), g.map)) out.push_back({ Action::Cleanup, 0, -1, 0, cmd, game, group });
                        c = m_revert.erase(c);
                    }
                }
            }
            for (auto& [key, st] : m_state) {  // QA M1: keep neutral while no effect of the group runs
                if (key.first != g.game || !st.touched || m_active.count(key.second) || nowMs < st.nextMs || nowMs < m_retryAtMs) continue;
                if (GroupBlockedOnMap(key.first, key.second.c_str(), g.map)) continue;
                out.push_back({ Action::Reassert, 0, -1, 0, st.undo, key.first, key.second });
                st.nextMs = nowMs + kReassertMs;
            }

            if (nowMs < m_retryAtMs) return out;
            if (!g.alive || g.cutscene || (m_hasApplied && Since(nowMs, m_lastApplyMs) < kMinGapMs)) return out;
            for (auto it = m_pending.begin(); it != m_pending.end(); ++it) {  // first item that may go now; order otherwise kept
                const SlotDef* d = FindSlot(it->id);
                const CellDef* c = FindCell(it->id, g.game);
                if (!c) continue;  // no cell for the live game: held (ADR-006 3)
                if (g.noTick && g.game == Game::H2 && d->durationMs > 0) continue;  // QA F3a m3
                if (GroupBlockedOnMap(g.game, d->group, g.map)) continue;  // the scenario owns gravity here: held until another mission
                if (d->trap && Since(nowMs, m_enteredMs) < kTrapSettleMs) continue;
                out.push_back({ Action::Apply, it->id, it->index, it->durationMs, c->apply, g.game, d->group });
                if (it->durationMs > 0 && c->undo[0]) {
                    // same group: the new effect replaces the old timer (its undo would end the new one early)
                    m_active[d->group] = { it->id, nowMs + static_cast<uint64_t>(it->durationMs), c->undo, g.game };
                    if (g.game == Game::H2 || g.game == Game::Reach) m_touched[{ g.game, d->group }] = c->undo;  // revert rule: applied in this mission instance
                }
                if (IsStateGroup(d->group)) {
                    auto& st = m_state[{ g.game, d->group }];
                    st.undo = c->undo;
                    st.touched = true;
                    st.everTouched = true;
                    st.nextMs = nowMs + kReassertMs;
                }
                m_applied.insert(it->index);
                m_hadApplied = m_hasApplied;
                m_prevApplyMs = m_lastApplyMs;
                m_lastApplyMs = nowMs;
                m_hasApplied = true;
                m_pending.erase(it);
                break;
            }
            return out;
        }

        // DeathLink (ADR-008): is a timed effect of this undo group running (e.g. "deathless" = Invulnerable)?
        bool GroupActive(const std::string& group) const { return m_active.count(group) != 0; }
        // The player died: a timed effect of this group is over (the effect is lost with the death, QUESTIONS #15). Its timer ends and its
        // neutral command is queued once for the next playable window (like a mission change would), so a stale timer neither blocks
        // DeathLink nor leaves the effect on. No-op when the group is not active.
        void EndGroup(const std::string& group) {
            auto it = m_active.find(group);
            if (it == m_active.end()) return;
            m_cleanup.insert({ it->second.game, it->second.undo, group });
            m_active.erase(it);
        }

        size_t Pending() const { return m_pending.size(); }
        size_t ActiveTimers() const { return m_active.size(); }
        size_t DeferredUndos() const { return m_cleanup.size(); }
        // Indexes folded into a pending entry by Failed() (QA F1 m1): the caller acks them like applied ones, once.
        std::vector<std::pair<int, long>> TakeFoldedAcks() { return std::exchange(m_foldedAcks, {}); }
        bool Applied(long index) const { return m_applied.count(index) != 0; }

    private:
        // The clock is read on two threads (worker tick, mission-load hook): a start a few ms "in the future" counts as 0
        static uint64_t Since(uint64_t now, uint64_t then) { return now >= then ? now - then : 0; }
        static bool IsStateGroup(const std::string& g) {
            for (const char* s : kStateGroups) if (g == s) return true;
            return false;
        }
        // Mission change: running timers end (their undo is deferred to the next playable window), the per-mission re-assert
        // stops, and every state group that was ever used gets its neutral command once in the next mission.
        void VoidTimers() {
            for (auto& [group, a] : m_active) m_cleanup.insert({ a.game, a.undo, group });
            m_active.clear();
            // QA F3a M1: an H2 effect applied in this instance may sit in a checkpoint / save (running or ended), and MCC "Resume" loads it back
            // as a fresh game_start with no revert signal: its undo runs once in the next H2 mission (idempotent, like gravity)
            for (auto& [key, undo] : m_touched) m_cleanup.insert({ key.first, undo, key.second });
            for (auto& [key, st] : m_state) {
                if (st.everTouched) m_cleanup.insert({ key.first, st.undo, key.second });
                st.touched = false;
            }
            m_touched.clear();  // a new mission instance: nothing of the old one can come back
            m_revert.clear();
        }
        struct Item { int id; long index; int durationMs; };
        struct State { bool touched = false, everTouched = false; uint64_t nextMs = 0; std::string undo; };
        std::map<std::pair<Game, std::string>, State> m_state;  // (game, group)
        std::vector<std::pair<int, long>> m_foldedAcks;
        std::set<long> m_applied;
        uint64_t m_retryAtMs = 0;
        uint64_t m_prevApplyMs = 0;
        bool m_hadApplied = false;
        struct Active { int id; uint64_t expireMs; std::string undo; Game game; };
        std::deque<Item> m_pending;
        std::set<long> m_seen;
        std::map<std::string, Active> m_active;
        using Undo = std::tuple<Game, std::string, std::string>;  // (game, command, group)
        std::set<Undo> m_cleanup;
        std::set<Undo> m_revert;                                  // posted once at m_revertAtMs (OnRevert)
        std::map<std::pair<Game, std::string>, std::string> m_touched;  // H2 / Reach timed groups applied in this mission instance -> their undo
        uint64_t m_revertAtMs = 0;
        uint64_t m_enteredMs = 0;
        uint64_t m_lastApplyMs = 0;
        bool m_hasApplied = false;
        bool m_wasIn = false;
    };

}  // namespace fx
}  // namespace haloap
