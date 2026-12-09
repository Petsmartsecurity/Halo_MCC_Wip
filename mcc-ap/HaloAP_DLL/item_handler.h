#pragma once

#include <set>
#include <mutex>
#include <cstdint>

namespace haloap {

    // The apworld's plain "filler" item (items.py get_item_name_to_id): received, changes nothing.
    constexpr int kFillerItemId = 1;
    inline bool IsFillerItem(int itemID) { return itemID == kFillerItemId; }

    class ItemHandler {
    public:
        // Call when an item is received from the AP server.
        //Handles mission unlock items and skull disabler items.
        // itemID is the AP item ID — translated internally to mission index.
        void addItem(int itemID);

        // Check if a mission (by mission index 0-9) is unlocked/allowed.
        bool isMissionAllowed(int missionId) const;

        // Get the number of currently unlocked missions.
        int getUnlockedCount() const;
        
        void setMissionCompletions(const bool completed[10]);
        
        void setFinalMission(int idx);

    private:
        mutable std::mutex m_mutex;
        std::set<int> m_unlockedMissions;
        bool m_missionCompleted[10] = {};
        int m_finalMission = 9;  // -1 = no CE final

        // Translate AP item ID to mission index (0-9).
        // Returns -1 if the item is not a mission unlock.
        int translateItemToMission(int itemID) const;
        
        //Translate AP item ID to skull disabler index (0-20, matching
        //CE_SKULL_DISABLERS in items.py). Returns -1 if not a skull disabler.
        int translateItemToSkullDisabler(int itemID) const;
    };

    // Global singleton instance.
    ItemHandler& GetItemHandler();

    // What the launcher reported for the Halo 2..Reach campaigns (Access items, completions, finals; hooks/gen3_lock_logic.h). Halo 3 is
    // the first reader (ADR-007); CE keeps ItemHandler. Survives module reloads: it lives outside any game module.
    namespace gen3 { class MissionAccess; }
    gen3::MissionAccess& GetMissionAccess();

    // Halo: Reach skull state (8.REACH.SK4): the launcher's tier / run mode / switch and the received Reach skull items (96000 + MCC bit), recorded
    // whenever they arrive whatever game is loaded and never shared with CE's skull mask (QA 8.REACH.SK0 M2).
    namespace reachskull { class ReachSkulls; }
    reachskull::ReachSkulls& GetReachSkulls();

}  // namespace haloap