#pragma once
// Row types of the generated Halo 3-engine mission tables (shared/h3_map.h now, ODST's table later). Used by the launcher
// (GameProgress) and by the DLL (lock / completion logic), so both read one table.
#include <cstdint>

namespace haloap {

    // n = MCC order 1..; mapId = the engine's map id in the game options (Halo 3: 3005..3130); cutscene = always playable and never a check
    // (id 0); id = the Access item and the "<mission> Complete" location (ADR-007 d1).
    struct Gen3MissionRow { const char* code; int n; int mapId; bool cutscene; int64_t id; const char* name; };
    struct Gen3ChapterRow { const char* code; int titleIndex; int64_t id; const char* name; };
    // Reach keys a chapter by (map code, string id VALUE), not a title index; the value differs per map (ADR-007 Reach addendum).
    struct Gen3SidChapterRow { const char* code; uint32_t sid; int64_t id; const char* name; };
    // ODST hub beacon k (1..6, engine beacon id 0x4ED + k - 1): the flashback it opens and its beacon check location id (ADR-007 ODST B addendum).
    struct Gen3BeaconRow { int k; const char* code; int64_t id; };
    // Kill hostility of one mission (8.H3.K, ADR-010; the DLL's hooks/gen3_kill_logic.h): mapId as in Gen3MissionRow; teamMask = bit t set when
    // scenario team t is hostile to the player in this mission; chars = tag indices (low 16 bits of the character tag handle) of the characters
    // its hostile squads place. A mission without a row has no countable kills.
    // Reach (8.REACH.K, ADR-010 Reach amendment) decides by SQUAD: `squads` = the scenario squad indices (actor+0x3C, low 16 bits) of the mission's hostile squads
    // and teamMask / chars are unused (0 / nullptr); a row with nSquads > 0 uses the squad rule, every other row (H3, ODST) the team + character rule.
    struct Gen3HostileRow { int mapId; uint16_t teamMask; const uint16_t* chars; int nChars; const uint16_t* squads = nullptr; int nSquads = 0; };

}  // namespace haloap
