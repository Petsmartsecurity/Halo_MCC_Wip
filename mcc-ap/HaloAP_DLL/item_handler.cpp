#include "item_handler.h"
#include "hooks/skull_hook.h"
#include "hooks/gen3_lock_logic.h"
#include "hooks/reach_skull_logic.h"
#include <cstdio>

namespace haloap {

    namespace {
        // CE mission unlock item IDs:
        //   Pillar of Autumn = 101000
        //   Halo             = 102000
        //   Truth & Recon    = 103000
        //   Silent Carto     = 104000
        //   Assault on CR    = 105000
        //   343 Guilty Spark = 106000
        //   The Library      = 107000
        //   Two Betrayals    = 108000
        //   Keyes            = 109000
        //   The Maw          = 110000
        constexpr int CE_OFFSET = 100000;
        constexpr int CE_SKULL_OFFSET = 90000;
        constexpr int MISSION_COUNT = 10;
        constexpr int SKULL_DISABLER_COUNT = 23;
    }
    
    bool m_missionCompleted[10] = {};

    void ItemHandler::addItem(int itemID) {
        if (IsFillerItem(itemID)) {
            printf("[items] filler received\n");
            return;
        }

        // Mission Item Handler
        int missionId = translateItemToMission(itemID);
        if (missionId >= 0) {
            std::lock_guard<std::mutex> lock(m_mutex);
            if (m_unlockedMissions.insert(missionId).second) {
                printf("[items] Mission %d unlocked (AP item %d)\n", missionId, itemID);
            }
            return;
        }
        
        int disablerIdx = translateItemToSkullDisabler(itemID);
        if (disablerIdx >= 0)
        {
            printf("[items] Skull disabler idx %d received (AP item %d)\n", disablerIdx, itemID);
            haloap::UnlockSkull(disablerIdx);
            printf("[[items] UnlockSkull returned\n");
            return;
        }
        
        // Halo: Reach skull item (96000 + MCC bit): its own mask, recorded in any loaded game (QA 8.REACH.SK0 M2)
        {
            const int bit = reachskull::ItemToMccBit(itemID);
            if (bit >= 0)
            {
                GetReachSkulls().AddItem(bit);
                printf("[items] Reach skull item received: MCC bit %d (AP item %d)\n", bit, itemID);
                return;
            }
        }

        // Access item of a Halo 2..Reach campaign mission (Halo 3: 302000..310000): kept for the lock (ADR-007), not a CE item.
        if (GetMissionAccess().AddItem(itemID))
        {
            printf("[items] Mission access item %d recorded\n", itemID);
            return;
        }

        printf("[items] Unknown item received: %d\n", itemID);
    }
    
    void ItemHandler::setFinalMission(int idx)
    {
        std::lock_guard<std::mutex> lock(m_mutex);
        // idx < 0 = no CE final (CE off in the seed, or none known): no CE mission is then treated as the final one.
        if (idx < MISSION_COUNT)
        {
            m_finalMission = idx < 0 ? -1 : idx;
            printf("[items] Final mission set to %d\n", m_finalMission);
        }
    }

    void ItemHandler::setMissionCompletions(const bool completed[10]) {
        std::lock_guard<std::mutex> lock(m_mutex);
        for (int i = 0; i < 10; i++)
            m_missionCompleted[i] = completed[i];
    }
    
    bool ItemHandler::isMissionAllowed(int missionId) const {
        std::lock_guard<std::mutex> lock(m_mutex);
        
        if (missionId < 0 || missionId >= 10)
            return true;
    
        // Final Mission unlocked when all 9 others are completed
        if (missionId == m_finalMission) {
            for (int i = 0; i < 10; i++)
            {
                if (i == m_finalMission) continue;
                if (!m_missionCompleted[i]) return false;
            }
            return true;
        }
    
        // All other missions: unlocked via AP items
        return m_unlockedMissions.count(missionId) > 0;
    }

    int ItemHandler::getUnlockedCount() const {
        std::lock_guard<std::mutex> lock(m_mutex);
        return static_cast<int>(m_unlockedMissions.size());
    }

    ItemHandler& GetItemHandler() {
        static ItemHandler instance;
        return instance;
    }

    gen3::MissionAccess& GetMissionAccess() {
        static gen3::MissionAccess instance;
        return instance;
    }

    reachskull::ReachSkulls& GetReachSkulls() {
        static reachskull::ReachSkulls instance;
        return instance;
    }
    
    int ItemHandler::translateItemToMission(int itemID) const {
        int offset = itemID - CE_OFFSET;
        if (offset < 1000 || offset > 10000) return -1;
        if (offset % 1000 != 0) return -1;
        return (offset / 1000) - 1;
    }
    
    int ItemHandler::translateItemToSkullDisabler(int itemID) const
    {
        int idx = itemID - CE_SKULL_OFFSET - 1;
        if (idx <0 || idx >= SKULL_DISABLER_COUNT) return -1;
        return idx;
    }
    
    

}  // namespace haloap