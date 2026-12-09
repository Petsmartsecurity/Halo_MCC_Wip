#pragma once
// Every game's generated kill tables, registered by game digit (ADR-009). One place so APBridge and the native tests build the same set.
#include "data/kill_map.h"
#include "data/h3_kill_map.h"
#include "data/reach_kill_map.h"
#include "kill_tracker.h"

namespace haloap {

    inline GameKillTables AllKillTables() {
        // H3 and Reach: milestones only, DLL-decided hostility (ADR-010 + its Reach amendment)
        return GameKillTables{ { kGameCe, GetKillTables() }, { kGameH3, GetH3KillTables() }, { kGameReach, GetReachKillTables() } };
    }

}  // namespace haloap
