#pragma once
// Kill counting for the Halo 3-engine games (8.H3.K, ADR-010): pure logic, no game memory, no Windows, so mcc-ap/tests/test_gen3_kill.cpp runs it
// on fake data. H3 uses it now; ODST and Reach reuse it with their own generated hostility table (the row type is shared/gen3_rows.h).
//
// The DLL decides hostility (CE did it in the launcher by actor variant; gen3 actors have no variant): an actor counts as an enemy kill
// when ALL of these hold, and EVERY unknown makes it not count (never default to hostile):
//   1. the mission has a hostility row (the map is a campaign map with hostile AI) and the seed is on / the launcher knows the load (caller);
//   2. the actor record was read and its datum salt matched its handle;
//   3. the actor's team (actor+0x20, i16) is in 0..15 and its bit is set in the row's teamMask;
//   4. the actor's character tag index (actor+0x5c & 0xFFFF) is in the row's character list (a second, independent plausibility signal);
//   5. a KILL (not an ERASE) was a real death: the caller passes only unit_die-sourced deaths here (ai_kill is never sent), and the unit's kill
//      flags say it was not scripted (ekf 0x20 = scripted unit_kill, 0xFF = unreadable: neither counts).
// Reach (8.REACH.K) replaces 3 + 4 by ONE signal, the squad rule: a row with `squads` counts an actor iff its squad index (actor+0x3C & 0xFFFF) is in the row's
// hostile-squad list (the Reach actor's team and character offsets are U, the squad handle is V from telemetry); a squad handle of -1 or an index outside the list
// never counts. Everything else (1, 2, 5) is unchanged.
// An ERASE counts under 1-4 only; the caller passes only erases that come from the AI erase worker (ai_erase / ai_erase_all), not the engine's
// own despawn / re-attach / creation-failure paths.
#include "shared/gen3_rows.h"

#include <cstddef>
#include <cstdint>
#include <cstdio>

namespace haloap {
namespace gen3kill {

    constexpr int kTeamMax = 16;                 // the scenario team enum has 16 values (default .. unused15)
    constexpr uint32_t kNoHandle = 0xFFFFFFFFu;

    // What the caller read of the dying actor (all under SEH): ok = the record was read, saltOk = its datum salt matched the handle.
    struct Actor {
        bool ok = false, saltOk = false;
        uint32_t unit = kNoHandle, squad = kNoHandle, ch = 0;
        int team = -1;                           // actor+0x20 as read; -1 = unreadable
    };

    enum class Why { Count, NoRow, Unreadable, TeamUnknown, TeamNotHostile, CharNotHostile, Scripted, FlagsUnreadable, NotSent, SquadUnknown, SquadNotHostile };   // NotSent: the verdict was Count but the pipe send failed

    inline const char* WhyName(Why w) {
        switch (w) {
        case Why::Count: return "count";
        case Why::NoRow: return "norow";
        case Why::Unreadable: return "unreadable";
        case Why::TeamUnknown: return "teamunk";
        case Why::TeamNotHostile: return "team";
        case Why::CharNotHostile: return "char";
        case Why::Scripted: return "script";
        case Why::FlagsUnreadable: return "flags";
        case Why::NotSent: return "not_sent";
        case Why::SquadUnknown: return "squadunk";
        case Why::SquadNotHostile: return "squad";
        }
        return "?";
    }

    inline const Gen3HostileRow* FindRow(const Gen3HostileRow* rows, size_t n, int mapId) {
        if (!rows) return nullptr;
        for (size_t i = 0; i < n; i++)
            if (rows[i].mapId == mapId) return &rows[i];
        return nullptr;
    }

    inline bool CharInRow(const Gen3HostileRow& row, uint32_t charHandle) {
        if (!row.chars) return false;
        const uint16_t idx = static_cast<uint16_t>(charHandle & 0xFFFF);
        for (int i = 0; i < row.nChars; i++)
            if (row.chars[i] == idx) return true;
        return false;
    }

    inline bool SquadInRow(const Gen3HostileRow& row, uint32_t squadHandle) {
        if (!row.squads) return false;
        const uint16_t idx = static_cast<uint16_t>(squadHandle & 0xFFFF);
        for (int i = 0; i < row.nSquads; i++)
            if (row.squads[i] == idx) return true;
        return false;
    }

    // `kill` = a unit_die death (KILL line), false = an erase-worker erase (ERASE line). `ekf` = the unit's normalised kill flags
    // (dl::NormalizeKillFlags: 0 not scripted, 0x20 scripted unit_kill, 0xFF unreadable); ignored for an erase, like CE.
    inline Why Decide(const Gen3HostileRow* row, const Actor& a, bool kill, uint32_t ekf) {
        if (!row) return Why::NoRow;
        if (!a.ok || !a.saltOk) return Why::Unreadable;
        if (row->nSquads > 0) {   // the Reach squad rule (see the header comment)
            if (a.squad == kNoHandle) return Why::SquadUnknown;
            if (!SquadInRow(*row, a.squad)) return Why::SquadNotHostile;
        } else {
            if (a.team < 0 || a.team >= kTeamMax) return Why::TeamUnknown;
            if (!(row->teamMask >> a.team & 1u)) return Why::TeamNotHostile;
            if (!CharInRow(*row, a.ch)) return Why::CharNotHostile;
        }
        if (kill) {
            if (ekf == 0xFFu) return Why::FlagsUnreadable;
            if (ekf & 0x20u) return Why::Scripted;
        }
        return Why::Count;
    }

    // The pipe line of a counted event (shared/ai_event_format.h kAiEventFormatGame; the launcher parses it with ParseAiEvent). `game` is the id digit
    // (H3 = 3). Returns snprintf's value; the caller sends the buffer only when it is < cap.
    inline int FormatLine(char* buf, size_t cap, bool kill, int game, uint32_t handle, const Actor& a, unsigned long tid) {
        const int sq = a.squad == kNoHandle ? -1 : static_cast<int>(a.squad & 0xFFFF);
        return snprintf(buf, cap, "%s: game=%d ah=0x%08x unit=0x%08x enc=-1 sq=%d pl=-1 var=0x%08x fl=0x%02x ekf=0x%02x living=-1 total=-1 el=-1 et=-1 tid=%lu",
                        kill ? "KILL" : "ERASE", game, handle, a.unit, sq, a.ch, a.team < 0 ? 0xFFu : static_cast<unsigned>(a.team) & 0xFFu, 0u, tid);   // Reach has no team field (-1): fl 0xFF = unknown (never a real team 0)
    }

    // Skip lines (an actor that did not count) are logged one by one for the first kSkipLogFirst of a load, then every kSkipLogEvery-th.
    constexpr uint32_t kSkipLogFirst = 120, kSkipLogEvery = 25;
    inline bool SkipLogDue(uint32_t count) { return count <= kSkipLogFirst || count % kSkipLogEvery == 0; }

}  // namespace gen3kill
}  // namespace haloap
