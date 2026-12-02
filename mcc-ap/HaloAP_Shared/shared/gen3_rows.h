#pragma once
// Row types of the generated Halo 3-engine mission tables (shared/h3_map.h now, ODST's table later). Used by the launcher
// (GameProgress) and by the DLL (lock / completion logic), so both read one table.
#include <cstdint>

namespace haloap {

    // n = MCC order 1..; mapId = the engine's map id in the game options (Halo 3: 3005..3130); cutscene = always playable and never a check
    // (id 0); id = the Access item and the "<mission> Complete" location (ADR-007 d1).
    struct Gen3MissionRow { const char* code; int n; int mapId; bool cutscene; int64_t id; const char* name; };
    struct Gen3ChapterRow { const char* code; int titleIndex; int64_t id; const char* name; };

}  // namespace haloap
