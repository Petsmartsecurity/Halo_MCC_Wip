#pragma once
// Pure part of the CE mission-select filter gate (hooks/mission_select_block.cpp; QA 8.H3.2 m1, ADR-007 d5b).
// The filter hides CE missions by list index, so it must not run on another game's list: if MCC lists 10 entries for Halo 3 (it lists
// 11 today), or for any later game, the CE locks would hide that game's missions. The gate only skips the filter when the last game
// button the player navigated to is clearly another game; an unknown label keeps today's behaviour (filter runs).
#include <cctype>
#include <cstddef>

namespace haloap {

    // MCC's game buttons read like "HALO: COMBAT EVOLVED ANNIVERSARY", "HALO 2: ANNIVERSARY", "HALO 3", "HALO 3: ODST", "HALO: REACH",
    // "HALO 4" (matched case-insensitively). True only for a label that names Halo 2, 3, 4, ODST or Reach.
    inline bool IsNonCeGameLabel(const char* label) {
        if (!label) return false;
        char up[64] = {};
        size_t n = 0;
        for (; label[n] && n + 1 < sizeof(up); n++) up[n] = static_cast<char>(std::toupper(static_cast<unsigned char>(label[n])));
        static const char* const kTokens[] = { "HALO 2", "HALO 3", "HALO 4", "REACH", "ODST" };
        for (const char* t : kTokens) {
            size_t tl = 0;
            while (t[tl]) tl++;
            for (size_t i = 0; i + tl <= n; i++) {
                size_t k = 0;
                while (k < tl && up[i + k] == t[k]) k++;
                if (k == tl) return true;
            }
        }
        return false;
    }

    // Does the CE list filter run for a screen? screenId > 18 = a campaign list candidate (as before); another game selected = never.
    inline bool CeFilterMayRun(int screenId, bool lastGameIsNonCe) { return screenId > 18 && !lastGameIsNonCe; }

}  // namespace haloap
