import os

from Options import OptionError

from .mcc_options import EXPERIMENTAL_ENV, GoalMode

from .games import GAMES, ODST_HUB
from .data.skulls import *

# slot_data key -> option name, for the options a seed's slot_data carries (Universal Tracker regen, see _apply_passthrough)
PASSTHROUGH_OPTIONS = {
    "skullsanity": "skullsanity", "kill_milestone_interval": "kill_milestone_interval",
    "kill_milestone_max_percent": "kill_milestone_max_percent",
    "kill_milestone_progression_percent": "kill_milestone_progression_percent", "kill_difficulty": "kill_difficulty",
    "kill_infection_interval": "kill_infection_interval", "kill_species_checks": "kill_species_checks",
    "skulls_required": "skulls_required", "ce_enabled": "ce_enabled", "h2_enabled": "h2_enabled",
    "goal_mode": "goal_mode", "effect_items": "effect_items", "trap_percentage": "trap_percentage",
    "h3_enabled": "h3_enabled", "odst_enabled": "odst_enabled", "reach_enabled": "reach_enabled",
    "odst_beacon_checks": "odst_beacon_checks", "odst_audio_log_checks": "odst_audio_log_checks", "h2_skullsanity": "h2_skullsanity", "h2_legendary_skulls": "h2_legendary_skulls", "h2_skulls_required": "h2_skulls_required",
    "reach_skullsanity": "reach_skullsanity", "reach_skulls_required": "reach_skulls_required", "reach_skull_run_checks": "reach_skull_run_checks",
    "death_link": "death_link", "death_link_amnesty": "death_link_amnesty",
}


DEATHLINK_CLIENT_VERSION = (1, 2, 11)   # first launcher with DeathLink (HaloAP_launcher/compat.h)
AMNESTY_CLIENT_VERSION = (1, 2, 12)     # first launcher that counts DeathLink amnesty (older ones would send every death)
ALLGAMES_DL_CLIENT_VERSION = (1, 2, 13)  # first launcher whose pipe accepts DeathLink reports from Halo 2 / 3 / ODST / Reach (ADR-008 DL5)
H3_KILLS_CLIENT_VERSION = (1, 2, 14)     # first launcher that tracks Halo 3 kill checks (game-keyed KILL lines, ADR-010); older ones connect and never send one
REACH_KILLS_CLIENT_VERSION = (1, 2, 17)  # first launcher that tracks Halo: Reach kill checks (game=6 KILL / ERASE lines, ADR-010 Reach amendment); only with reach_enabled and kill_milestone_interval > 0
REACH_SKULLS_CLIENT_VERSION = (1, 2, 16)  # first launcher that forwards Reach skull items, the skull set, and sends skull-run checks (8.REACH.SK4); only with reach_skullsanity or reach_skull_run_checks on
ODST_CLIENT_VERSION = (1, 2, 18)         # first launcher that locks / checks Halo 3: ODST (ODST_* lines, ODST_BEACON, goal counts the ODST final; ADR-007 ODST B addendum); only with odst_enabled
REACH_CLIENT_VERSION = (1, 2, 15)        # first launcher that locks / checks Halo: Reach (REACH_* lines, REACH_CHAPTER, goal counts the Reach final; ADR-007 Reach addendum)


def passthrough_slot_data(world):
    """Universal Tracker regenerates a slot with multiworld.re_gen_passthrough[game] = the slot_data of the real seed (and default
    options if no YAML). None outside UT."""
    return getattr(world.multiworld, "re_gen_passthrough", {}).get(world.game) or None


def generate_early(world):
    slot = passthrough_slot_data(world)
    if slot:
        # every option comes from the real seed's slot_data; keys an older seed lacks keep the option default
        for key, name in PASSTHROUGH_OPTIONS.items():
            if key in slot:
                getattr(world.options, name).value = int(slot[key])
        if slot.get("reach_enabled") and "reach_skull_run_checks" not in slot:
            # a Reach seed from before the skull options: its locations had no skull-run checks, whatever the option default is now
            world.options.reach_skullsanity.value = 0
            world.options.reach_skull_run_checks.value = 0
    on = {g.code: bool(getattr(world.options, g.enabled).value) for g in GAMES}
    if world.options.death_link:
        # ADR-008: only DeathLink seeds need a launcher that sends the tag and kills the player; every other seed keeps the class value
        world.required_client_version = DEATHLINK_CLIENT_VERSION
        if world.options.death_link_amnesty.value > 1:
            # ADR-008 addendum (DL4): an older launcher ignores the option and would send every death
            world.required_client_version = AMNESTY_CLIENT_VERSION
        if any(v for code, v in on.items() if code != "CE"):
            # ADR-008 addendum (DL5): a 1.2.11 / 1.2.12 launcher would connect and send the tag but never see a death or a kill in the
            # other games, so the player would believe DeathLink is on. Needs the newest of the rules above (this one is the highest).
            world.required_client_version = max(world.required_client_version, ALLGAMES_DL_CLIENT_VERSION)
    if on["H3"] and world.options.kill_milestone_interval.value > 0:
        world.required_client_version = max(world.required_client_version, H3_KILLS_CLIENT_VERSION)
    if on["ODST"]:
        world.required_client_version = max(world.required_client_version, ODST_CLIENT_VERSION)
    if on["REACH"]:
        world.required_client_version = max(world.required_client_version, REACH_CLIENT_VERSION)
        if world.options.reach_skullsanity.value or world.options.reach_skull_run_checks.value:
            world.required_client_version = max(world.required_client_version, REACH_SKULLS_CLIENT_VERSION)
        if world.options.kill_milestone_interval.value > 0:
            world.required_client_version = max(world.required_client_version, REACH_KILLS_CLIENT_VERSION)
    for g in GAMES:
        if g.experimental and on[g.code] and not slot and os.environ.get(EXPERIMENTAL_ENV) != "1":
            what = {"H2": "Halo 2 only observes in the game for now",
                    "H3": "Halo 3 has mission locking, completion and chapter checks, but its final-mission goal is not playtested yet",
                    "ODST": "Halo 3: ODST has mission locking (flashbacks, Data Hive, Coastal Highway), completion checks, optional beacon checks and DeathLink, but it is not playtested yet; no chapter, audio-log, kill or effect checks",
                    "REACH": "Reach has mission locking, completion and chapter checks, skull items, skull-run checks and DeathLink, but it is not playtested yet and its skull bit table is unconfirmed; kill checks (milestones, filler-only until the Reach kill playtest) but no effect checks"}[g.code]
            raise OptionError(f"{world.player_name}: {g.enabled} is experimental ({what}) and "
                              f"is not available in release seeds; remove it, or set {EXPERIMENTAL_ENV}=1 to generate a test seed")
    if not any(on.values()):
        raise OptionError(f"{world.player_name}: enable at least one game (ce_enabled, h2_enabled, h3_enabled, odst_enabled or reach_enabled)")

    # "" = that game is off; slot_data and the rules use these (world.finals / world.pools, see games.py)
    world.finals = {g.code: "" for g in GAMES}
    world.pools = {g.code: [] for g in GAMES}
    world.goal_game = ""   # "" = per_game; one_final: the game whose final mission is the only goal ("CE" / "H2" / "H3" / "ODST" / "Reach")
    every: dict[str, list[str]] = {}

    for g in GAMES:
        if not on[g.code]:
            continue
        every[g.code] = g.pool()
        choice = getattr(world.options, g.final)
        # QA 8.H3.B0 m4: H3's random value is 12, not max+1 = 11: option 11 would be Epilogue, a cutscene that is never a mission
        if choice == g.random_value:
            world.finals[g.code] = world.random.choice(every[g.code])
        else:
            world.finals[g.code] = every[g.code][choice.value - g.first_value]
        world.pools[g.code] = [m for m in every[g.code] if m != world.finals[g.code]]

    # goal_mode (PLAN 6.G). per_game changes nothing here. one_final: with two or more games one final is drawn (the only RNG use of
    # this option: a single-game seed draws nothing, so it stays identical to per_game; with CE+H2 the list is today's
    # ["CE", "H2"]); the other games' final missions become ordinary missions: world.finals[game] "" (no final of that game),
    # the mission listed with the rest.
    if world.options.goal_mode == GoalMode.option_one_final:
        enabled = [g.code for g in GAMES if on[g.code]]
        world.goal_game = world.random.choice(enabled) if len(enabled) > 1 else enabled[0]
        for code in enabled:
            if code != world.goal_game:
                world.finals[code] = ""
                world.pools[code] = every[code]
    if slot:
        # RNG-derived choices come from the seed. The draws above and below still run (their results are discarded) so the
        # RNG stream, hence the filler draws, is identical to the original generation when UT reuses its seed.
        for g in GAMES:
            world.finals[g.code] = slot.get(g.final_key, "") if on[g.code] else ""
            world.pools[g.code] = [m for m in every.get(g.code, []) if m != world.finals[g.code]]
        world.goal_game = slot.get("goal_game", "")
    if world.finals["CE"]:
        print("final Mission: " + world.finals["CE"])  # after goal_mode, which may demote it (QA 6.G minor)

    # every enabled game's non-final missions, in registry order (CE, H2, H3): the starting mission is drawn from all of them
    # (the ODST hub never starts a seed: its only checks need flashback Access items, so a lone-ODST sphere 0 would be empty; the
    # filter changes no other game's list, hence no older seed's draw)
    candidates = [m for g in GAMES for m in world.pools[g.code] if m != ODST_HUB]
    world.starting_mission = world.random.choice(candidates)
    if slot and slot.get("starting_mission"):
        world.starting_mission = slot["starting_mission"]

    ce = on["CE"]
    if world.options.skullsanity.value >=2 and ce:
        skull_list = []
        for i in GAME_SKULLS["ce"]:
            i = f"{i} Skull"
            if i not in skull_list:
                skull_list.append(i)

        world.ceskulls = [i for i in skull_list]
