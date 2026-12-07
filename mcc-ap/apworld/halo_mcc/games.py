"""The per-game registry (ADR-007 d4): one row per Halo game the apworld knows. Regions, rules, items, locations, goal and
generate_early iterate this instead of naming a game; adding ODST is a row here, a generated data module and its LEVEL_DATA rows.

world.finals[code] is the game's final mission ("" = the game is off, or its final is not a goal under one_final);
world.pools[code] is its non-final missions (every mission when its final is not a goal). The pre-registry attribute names
(final_mission, h2_final_mission, missions, h2_missions, ...) stay as read-only properties on MCCWorld."""
from dataclasses import dataclass

from .data.levels import LEVEL_DATA
from .data.halo3odst_location_data import ODST_MISSIONS


@dataclass(frozen=True)
class GameDef:
    code: str           # the LevelData.game value, also the goal_game value
    enabled: str        # option name: is the game in this slot
    final: str          # option name: the final mission choice
    random_value: int   # that option's random_choice value
    first_value: int    # that option's value for the first pool mission (value - first_value = index in the pool)
    final_key: str      # slot_data key of the final mission
    enabled_key: str    # slot_data key of the enabled flag
    experimental: bool  # needs HALOAP_EXPERIMENTAL=1 until its DLL side ships (generate_early)

    def pool(self) -> list[str]:
        """Every playable (non-cutscene) mission of the game, MCC order."""
        return [name for name, data in LEVEL_DATA.items() if data.game == self.code]


# Order matters: it is the order of the goal's And(), of the starting-mission candidates (new games are appended LAST so an older
# seed's draw is unchanged) and of the one_final goal_game draw.
GAMES: tuple[GameDef, ...] = (
    GameDef("CE", "ce_enabled", "ce_final_mission", 11, 1, "final_mission", "ce_enabled", False),
    GameDef("H2", "h2_enabled", "h2_final_mission", 16, 2, "h2_final_mission", "h2_enabled", True),
    # Halo 3 (ADR-007): option value = the mission's MCC number n (2..10; 1 Arrival and 11 Epilogue are cutscenes, never missions)
    GameDef("H3", "h3_enabled", "h3_final_mission", 12, 2, "h3_final_mission", "h3_enabled", True),
    # Halo 3: ODST (ADR-007 d1, 8.ODST.A): same value scheme as H3 (MCC n 2..10; Prepare to Drop n=1 and Epilogue n=11 are cutscenes)
    GameDef("ODST", "odst_enabled", "odst_final_mission", 12, 2, "odst_final_mission", "odst_enabled", True),
    # Halo: Reach (8.REACH.A): option value = the mission's MCC n (2..10 = the nine story missions; 1 Noble Actual, 11 Credits and 12 Lone Wolf are never
    # missions), so random_choice is 13 (not 11 or 12, which are not missions either: QA 8.H3.B0 m4)
    GameDef("REACH", "reach_enabled", "reach_final_mission", 13, 2, "reach_final_mission", "reach_enabled", True),
)
# ODST's hub-and-spoke shape (odst-ap-design.md section 3): Mombasa Streets (map h100) reaches six flashbacks (maps sc100..sc150)
ODST_HUB = next(n for n, (_, code, _id) in ODST_MISSIONS.items() if code == "h100")
ODST_FLASHBACKS = [n for n, (_, code, _id) in ODST_MISSIONS.items() if code.startswith("sc")]
GAME_BY_CODE = {g.code: g for g in GAMES}
