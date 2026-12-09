from BaseClasses import ItemClassification, Location, LocationProgressType

from .data.halo_ce_location_data import CE_LOCATION_DATA
from .data.halo2_location_data import H2_CHAPTERS
from .data.halo3_location_data import H3_CHAPTERS
from .data.halo3odst_location_data import ODST_BEACONS, ODST_AUDIO_LOGS, ODST_NO_COMPLETE
from .data.haloreach_location_data import REACH_CHAPTERS, REACH_MISSIONS
from .data.reach_skull_data import REACH_SKULL_RUNS, REACH_SKULL_ITEMS
from .games import GAMES
from .data.halo2_skull_data import H2_SKULLS
from .data.halo_ce_kill_data import CE_KILL_DATA, CE_KILL_COUNTS, CE_KILL_BASIS, CE_KILL_BASIS_LEGENDARY
from .data.halo3_kill_data import H3_KILL_DATA, H3_KILL_COUNTS, H3_KILL_BASIS, H3_KILL_BASIS_LEGENDARY
from .data.haloreach_kill_data import REACH_KILL_DATA, REACH_KILL_COUNTS, REACH_KILL_BASIS, REACH_KILL_BASIS_LEGENDARY
from .data.kill_ids import (basis_for, datapackage_milestone_max_k, infection_id, infection_ks, infection_name, KILL_GAMES,
                            milestone_cap, milestone_id, PROGRESSION_SAFE_CAP, KILL_PROGRESSION_OK, milestone_ks, milestone_name, MAX_PERCENT)
from .data.levels import LEVEL_DATA
from .data.skulls import REACH_SKULL_RUNS_OK

# Per-game kill data (ADR-009), keyed like kill_ids.KILL_GAMES: (species table, {mission: (no, normal, legendary)},
# {mission: (no, basis, swarm)}, {mission: legendary basis}). A new game is a row in both tables; CE and H3 (milestones only: no species,
# no infection; 8.H3.K, ADR-010) have data. H3 locations exist only in a seed with h3_enabled, which needs HALOAP_EXPERIMENTAL=1.
KILL_DATA = {"CE": (CE_KILL_DATA, CE_KILL_COUNTS, CE_KILL_BASIS, CE_KILL_BASIS_LEGENDARY),
             "H3": (H3_KILL_DATA, H3_KILL_COUNTS, H3_KILL_BASIS, H3_KILL_BASIS_LEGENDARY),
             "REACH": (REACH_KILL_DATA, REACH_KILL_COUNTS, REACH_KILL_BASIS, REACH_KILL_BASIS_LEGENDARY)}   # Reach: milestones only, 8.REACH.K, all excluded until its kill playtest

# Halo: Reach skull-run checks (QUESTIONS #28 B / #30): any_mission = REACH_SKULL_RUNS (ids 600101..600114); the per-mission modes (append-only, never
# the default) get B + 100 + i in each pool mission's block, i = the skull's index 1..14.
def _scoring_of(skull):
    return REACH_SKULL_ITEMS[f"{skull} Skull (Halo Reach)"][3]


REACH_MISSION_SKULL_RUNS: dict[str, tuple[str, int, str, bool]] = {
    f"{mission} - Skull Run - {skull}": (mission, base + 100 + i, skull, _scoring_of(skull))
    for mission, (_n, _code, base) in REACH_MISSIONS.items() for (_name, (i, _id, skull)) in REACH_SKULL_RUNS.items()
}


#create our own location object that gets everything from the base location object and change game
class MCCLocation(Location):
    game = "Halo The Master Chief Collection"

#map all locations to their id
def get_location_name_to_id():
    location_map = {
        **{f"{level} Complete": data.offset for level, data in LEVEL_DATA.items() if level not in ODST_NO_COMPLETE},   # ODST hub: none (QUESTIONS #19 = C)
        **{f"{data.level} - {name}": data.id for name, data in CE_LOCATION_DATA.items() if data.type == "Chapter"},
        **{f"{data.level} - {name}": data.id for name, data in CE_LOCATION_DATA.items() if data.type == "Skull"},
        **{name: loc_id for name, (_, loc_id) in H2_CHAPTERS.items()},
        **{name: loc_id for name, (_, loc_id, _l) in H2_SKULLS.items()},
        **{name: loc_id for name, (_, loc_id) in H3_CHAPTERS.items()},
        **{name: loc_id for name, (_, loc_id) in ODST_BEACONS.items()},
        **{name: loc_id for name, (_, loc_id) in ODST_AUDIO_LOGS.items()},
        **{name: loc_id for name, (_, loc_id) in REACH_CHAPTERS.items()},
        **{name: loc_id for name, (_i, loc_id, _s) in REACH_SKULL_RUNS.items()},
        **{name: loc_id for name, (_m, loc_id, _s, _sc) in REACH_MISSION_SKULL_RUNS.items()},
        # always present: the data package must not depend on options
        # species checks, and every milestone k = 1..max for every mission (the largest any option combination can ask for)
        **{name: kill_id for species, _, _, _ in KILL_DATA.values() for name, (_, _, kill_id) in species.items()},
        **{milestone_name(level, k): milestone_id(mission_no, k, KILL_GAMES[code].digit)
           for code, (_, counts, basis, legendary) in KILL_DATA.items()
           for level, (mission_no, normal, insane) in counts.items()
           for k in range(1, datapackage_milestone_max_k(normal, insane, basis[level][1], legendary[level]) + 1)},
        # infection-form checks (ADR-001 Amendment B): every k any seed can ask for, in missions with swarm data
        **{infection_name(level, k): infection_id(mission_no, k, KILL_GAMES[code].digit)
           for code, (_, _, basis, _) in KILL_DATA.items()
           for level, (mission_no, _measured, swarm) in basis.items()
           for k in range(1, milestone_cap(swarm, MAX_PERCENT) + 1)},
    }
    return location_map

#create locations and place them in their region
def create_locations(world):
    gameSettings = {g.code: bool(getattr(world.options, g.enabled)) for g in GAMES}
    finals = world.finals.values()
    for level, data in LEVEL_DATA.items():
        if gameSettings[data.game]:
            if level not in finals and level not in ODST_NO_COMPLETE:
                region = world.get_region(level)
                location = MCCLocation(world.player, f"{level} Complete", data.offset, region)
                region.locations.append(location)

    if gameSettings["H2"]:
        # the final mission has chapters too, like CE
        for name, (level, loc_id) in H2_CHAPTERS.items():
            region = world.get_region(level)
            region.locations.append(MCCLocation(world.player, name, loc_id, region))
        # hidden skulls (QUESTIONS #16): the 7 Legendary-only ones exist only with h2_legendary_skulls (no RNG here)
        for name, (level, loc_id, legendary_only) in H2_SKULLS.items():
            if legendary_only and not world.options.h2_legendary_skulls:
                continue
            region = world.get_region(level)
            region.locations.append(MCCLocation(world.player, name, loc_id, region))

    if gameSettings["H3"]:
        # chapter checks are always on (ADR-007 D4); the final mission has chapters too. No skull checks yet; its kill milestones come from KILL_DATA below.
        for name, (level, loc_id) in H3_CHAPTERS.items():
            region = world.get_region(level)
            region.locations.append(MCCLocation(world.player, name, loc_id, region))

    if gameSettings["REACH"]:
        # chapter checks are always on (QUESTIONS #23); the final mission has chapters too. No kill checks yet.
        for name, (level, loc_id) in REACH_CHAPTERS.items():
            region = world.get_region(level)
            region.locations.append(MCCLocation(world.player, name, loc_id, region))
        # skull-run checks (#28 B / #30): any_mission lives in Menu (rules.py: any pool mission's Access); per-mission modes in each mission's region
        runs = world.options.reach_skull_run_checks.value
        run_locs = []
        if runs == 1:
            region = world.get_region("Menu")
            for name, (_i, loc_id, _s) in REACH_SKULL_RUNS.items():
                run_locs.append(MCCLocation(world.player, name, loc_id, region))
        elif runs in (2, 3):
            for name, (level, loc_id, _s, scoring) in REACH_MISSION_SKULL_RUNS.items():
                if runs == 3 or scoring:
                    run_locs.append(MCCLocation(world.player, name, loc_id, world.get_region(level)))
        for loc in run_locs:
            # QA M1: until the skull bit table is confirmed (REACH_SKULL_RUNS_OK) a run check may be unsendable, so it holds filler only
            if not REACH_SKULL_RUNS_OK:
                loc.progress_type = LocationProgressType.EXCLUDED
            loc.parent_region.locations.append(loc)

    if gameSettings["ODST"]:
        # beacons and audio logs are YAML options (QUESTIONS #14, default off); no segment checks yet (QUESTIONS #20)
        for enabled, table in ((world.options.odst_beacon_checks, ODST_BEACONS), (world.options.odst_audio_log_checks, ODST_AUDIO_LOGS)):
            if enabled:
                for name, (level, loc_id) in table.items():
                    region = world.get_region(level)
                    region.locations.append(MCCLocation(world.player, name, loc_id, region))

    if gameSettings["CE"]:
        for location, data in CE_LOCATION_DATA.items():
            if data.type == "Chapter":
                region = world.get_region(data.level)
                location = MCCLocation(world.player, f"{data.level} - {location}" ,data.id, region)
                region.locations.append(location)

            if data.type == "Skull":
                region = world.get_region(data.level)
                location = MCCLocation(world.player, f"{data.level} - {location}", data.id, region)
                region.locations.append(location)

    # kill checks live in their mission's region, so they follow that mission's access
    # (the goal mission has no "Complete" location, but its kill checks are still created)
    interval = world.options.kill_milestone_interval.value
    percent = world.options.kill_milestone_max_percent.value
    progression = world.options.kill_milestone_progression_percent.value
    difficulty = world.options.kill_difficulty.current_key
    infection = world.options.kill_infection_interval.value
    for code, (species, counts, basis, legendary) in KILL_DATA.items():
        if not gameSettings[code]:
            continue
        digit = KILL_GAMES[code].digit
        for level, (mission_no, normal, insane) in counts.items():
            region = world.get_region(level)
            # the measured per-run count of this mission (kill_basis.json; Legendary measured where a complete run
            # exists); see kill_ids.basis_for for the provisional Heroic / Legendary rules
            count = basis_for(difficulty, normal, insane, basis[level][1], legendary[level])
            for k in milestone_ks(count, interval, percent):
                loc = MCCLocation(world.player, milestone_name(level, k), milestone_id(mission_no, k, digit), region)
                # The per-mission count restarts every run, and a player who skips sections ends below the measured
                # count, so milestones above `progression` percent hold no progression (filler only; QA 5.4 M1)
                if k > min(milestone_cap(count, progression), PROGRESSION_SAFE_CAP.get(level, count)):  # a game without a frozen CE cap is capped by its basis alone (ADR-010)
                    loc.progress_type = LocationProgressType.EXCLUDED
                # a game not yet in KILL_PROGRESSION_OK (no passed kill playtest) never holds progression nor useful items (8.H3.K QA M1/m2)
                if code not in KILL_PROGRESSION_OK:
                    loc.progress_type = LocationProgressType.EXCLUDED
                region.locations.append(loc)
            # Flood infection forms: only missions with swarm data; never progression (the numbers vary with play style)
            for k in infection_ks(basis[level][2], infection):
                loc = MCCLocation(world.player, infection_name(level, k), infection_id(mission_no, k, digit), region)
                loc.progress_type = LocationProgressType.EXCLUDED
                region.locations.append(loc)
        if world.options.kill_species_checks.value:
            for name, (level, _, kill_id) in species.items():
                region = world.get_region(level)
                region.locations.append(MCCLocation(world.player, name, kill_id, region))
