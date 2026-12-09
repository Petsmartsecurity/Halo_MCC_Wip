from worlds.AutoWorld import World
from .webWorld import MCCWeb
from .mcc_options import MCCOptions
from .games import GAMES
from . import regions, locations, items, rules, generate_early, goal
from typing import Any

KILLSANITY_VERSION = 1  # slot_data feature level; the launcher warns about a seed newer than it supports (compat.h)

class MCCWorld(World):
    """
    yipee
    """

    game = "Halo The Master Chief Collection"
    options_dataclass = MCCOptions
    options: MCCOptions
    # Raised from upstream's (1, 2, 0): upstream's launcher sends 1.2.0 and is refused by the server (IncompatibleVersion), because it
    # would connect to a kill seed and never send a kill check. Our launcher sends this version (HaloAP_launcher/compat.h).
    required_client_version = (1, 2, 10)
    web = MCCWeb()

    #connects item names to their ID
    item_name_to_id = items.get_item_name_to_id()
    ##same thing as items but for locations
    location_name_to_id = locations.get_location_name_to_id()
    starting_mission:str
    finals: dict[str, str]        # game code -> final mission, "" when the game is off or its final is not a goal (one_final); games.py
    pools: dict[str, list[str]]   # game code -> non-final missions (every mission when the game's final is not a goal: one_final)
    goal_game:str            # one_final: "CE" / "H2" / "H3" / "ODST" / "REACH", the game whose final mission is the goal; "" = per_game

    # the pre-registry names, kept read-only for slot_data and the tests
    final_mission = property(lambda self: self.finals["CE"])
    h2_final_mission = property(lambda self: self.finals["H2"])
    h3_final_mission = property(lambda self: self.finals["H3"])
    odst_final_mission = property(lambda self: self.finals["ODST"])
    missions = property(lambda self: self.pools["CE"])
    h2_missions = property(lambda self: self.pools["H2"])
    h3_missions = property(lambda self: self.pools["H3"])
    odst_missions = property(lambda self: self.pools["ODST"])
    reach_final_mission = property(lambda self: self.finals["REACH"])
    reach_missions = property(lambda self: self.pools["REACH"])
    ceskulls: list[str] = []

    #creates all logic for locations, entrances, and goal
    def set_rules(self):
        rules.set_rules(self)
        goal.set_goal(self)

    #create regions and place locations inside the regions
    def create_regions(self):
        regions.create_regions(self)
        locations.create_locations(self)

    #creates all items
    def create_items(self):
        items.create_items(self)

    #creates one item with needed information
    def create_item(self, name: str):
        return items.create_item_with_data(self, name)

    #get the name of a filler item, used to fill unfilled locations
    def get_filler_item_name(self):
        return items.get_filler_item_name(self)

    # Universal Tracker (FarrakKilhn): regenerate this slot from its slot_data without the player's YAML
    ut_can_gen_without_yaml = True

    @staticmethod
    def interpret_slot_data(slot_data: dict[str, Any]) -> dict[str, Any]:
        return slot_data   # generate_early reads it back from multiworld.re_gen_passthrough

    def generate_early(self):
        generate_early.generate_early(self)

    def enabled_games(self) -> list[str]:
        """Game codes in LEVEL_DATA (CE, H2, H3, ODST, REACH) that this slot plays, registry order."""
        return [g.code for g in GAMES if getattr(self.options, g.enabled)]

    def fill_slot_data(self) -> dict[str, Any]:
        data = self._slot_data()
        if self.options.h2_enabled:
            # only with Halo 2 on, so a CE-only seed's slot_data is exactly what it was (ce_golden)
            data["h2_skullsanity"] = self.options.h2_skullsanity.value
            data["h2_legendary_skulls"] = int(bool(self.options.h2_legendary_skulls.value))
            data["h2_skulls_required"] = self.options.h2_skulls_required.value
        if self.options.h3_enabled:
            # likewise only with Halo 3 on: H3-off seeds' slot_data stays exactly what it was (h2_golden / ce_golden); a seed
            # without these keys reads as Halo 3 off. h3_final_mission "" = its final is not the goal (one_final)
            data["h3_enabled"] = 1
            data["h3_final_mission"] = self.h3_final_mission
        if self.options.odst_enabled:
            # likewise only with ODST on (every older seed's slot_data is unchanged); "" = its final is not the goal (one_final)
            data["odst_enabled"] = 1
            data["odst_final_mission"] = self.odst_final_mission
            data["odst_beacon_checks"] = int(bool(self.options.odst_beacon_checks.value))
            data["odst_audio_log_checks"] = int(bool(self.options.odst_audio_log_checks.value))
        if self.options.reach_enabled:
            # likewise only with Reach on (8.REACH.A); "" = its final is not the goal (one_final)
            data["reach_enabled"] = 1
            data["reach_final_mission"] = self.reach_final_mission
            # skull items / skull-run checks (8.REACH.SK3): only with Reach on, so every other seed's slot_data is unchanged (the goldens)
            data["reach_skullsanity"] = self.options.reach_skullsanity.value
            data["reach_skulls_required"] = self.options.reach_skulls_required.value
            data["reach_skull_run_checks"] = self.options.reach_skull_run_checks.value
        if self.options.death_link:
            # likewise only with DeathLink on (ADR-008), so every other seed's slot_data stays exactly what it was (the goldens)
            data["death_link"] = 1
            if self.options.death_link_amnesty.value > 1:
                # DL4: only above 1, so a plain DeathLink seed's slot_data is unchanged; a launcher reads a missing key as 1
                data["death_link_amnesty"] = self.options.death_link_amnesty.value
        return data

    def _slot_data(self) -> dict[str, Any]:
        return {
            "final_mission": self.final_mission,
            # skull items are CE-only: with CE off the launcher must not force skulls nothing can release (QA 8.H2.6 M2)
            "skullsanity": self.options.skullsanity.value if self.options.ce_enabled else 0,
            "kill_milestone_interval": self.options.kill_milestone_interval.value,
            "killsanity_version": KILLSANITY_VERSION,
            "kill_infection_interval": self.options.kill_infection_interval.value,
            "kill_species_checks": int(bool(self.options.kill_species_checks.value)),
            "ce_enabled": int(bool(self.options.ce_enabled.value)),
            "h2_enabled": int(bool(self.options.h2_enabled.value)),
            "h2_final_mission": self.h2_final_mission,
            "effect_items": int(items.effects_enabled(self)),
            # goal_mode (PLAN 6.G): 0 per_game, 1 one_final. A seed without the key is per_game. one_final: goal_game is the
            # game whose final mission wins ("CE" / "H2"); the other game's final_mission key is "" (it is an ordinary mission).
            "goal_mode": self.options.goal_mode.value,
            "goal_game": self.goal_game,
            # Universal Tracker (every option / draw the rules depend on; append-only)
            "starting_mission": self.starting_mission,
            "kill_milestone_max_percent": self.options.kill_milestone_max_percent.value,
            "kill_milestone_progression_percent": self.options.kill_milestone_progression_percent.value,
            "kill_difficulty": self.options.kill_difficulty.value,
            "skulls_required": self.options.skulls_required.value,
            "trap_percentage": self.options.trap_percentage.value,
        }