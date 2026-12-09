from .data.levels import LEVEL_DATA
from rule_builder.rules import *
from .data.skulls import GAME_SKULLS
from .items import H2_SKULL_SCORING, REACH_SKULL_SCORING
from .locations import REACH_MISSION_SKULL_RUNS
from .data.reach_skull_data import REACH_SKULL_RUNS
from .data.skulls import NON_SCORING
from .games import ODST_HUB
from .data.halo3odst_location_data import ODST_BEACONS, ODST_AUDIO_LOGS
from .mcc_options import SkullSanity

missions = [
        "The Pillar of Autumn",
        "Halo (CE)",
        "Truth and Reconciliation",
        "The Silent Cartographer",
        "Assault on the Control Room",
        "343 Guilty Spark",
        "The Library",
        "Two Betrayals",
        "Keyes",
        "The Maw",
    ]

def set_rules(world):
    # a game's final mission needs the Access item of every other mission of that game
    others = world.pools
    finals = world.finals
    for level, data in LEVEL_DATA.items():
        if data.game not in world.enabled_games():
            continue
        if level != finals[data.game]:
            entrance = world.multiworld.get_entrance(f"Menu -> {level}", world.player)
            required_item = f"{level} Access"
            #entrance.access_rule = lambda state, item=required_item, p=world.player: state.has(item, p)
            world.set_rule(entrance, Has(required_item))
        else:
            entrance = world.multiworld.get_entrance(f"Menu -> {level}", world.player)
            world.set_rule(entrance, HasAll(*[f"{m} Access" for m in others[data.game]]))


    # skull logic is CE-only
    if world.options.ce_enabled and world.options.skullsanity.value == SkullSanity.option_all:
        for level, data in LEVEL_DATA.items():
            if level == world.finals["CE"]:
                continue

            if data.game == "CE":
                rule = HasFromListUnique(*world.ceskulls, count = world.options.skulls_required.value)
                location = world.get_location(f"{level} Complete")
                world.set_rule(location, rule)

    # Halo 2 skull logic (QUESTIONS #16 Q3, mirrors CE): with h2_skullsanity all, a Halo 2 mission's completion needs
    # h2_skulls_required of the scoring skull items
    if world.options.h2_enabled and world.options.h2_skullsanity.value == SkullSanity.option_all:
        for level, data in LEVEL_DATA.items():
            if data.game == "H2" and level != world.finals["H2"]:
                world.set_rule(world.get_location(f"{level} Complete"),
                               HasFromListUnique(*H2_SKULL_SCORING, count=world.options.h2_skulls_required.value))

    if world.options.reach_enabled:
        set_reach_rules(world)

    if world.options.odst_enabled:
        set_odst_rules(world)


def set_reach_rules(world):
    """Halo: Reach skull logic (QUESTIONS #23, #28 B, #30). With reach_skullsanity all, a Reach mission's completion needs reach_skulls_required of the
    scoring skull items (the final mission included only through its entrance, like CE / H2). A skull-run check needs the skull's item iff the tier locks
    the skull off (non_scoring / all: the four 1.00x skulls; inverted: all 14), the Access of its mission (per-mission modes: the mission's region) or of
    any non-final Reach mission (any_mission: placed in Menu), and, under tier all, the same required-skulls count as the completion it rides on."""
    tier = world.options.reach_skullsanity.value
    required = world.options.reach_skulls_required.value
    count_rule = HasFromListUnique(*REACH_SKULL_SCORING, count=required) if tier == SkullSanity.option_all and required else None
    if tier == SkullSanity.option_all:
        for level, data in LEVEL_DATA.items():
            if data.game == "REACH" and level != world.finals["REACH"]:
                world.set_rule(world.get_location(f"{level} Complete"), HasFromListUnique(*REACH_SKULL_SCORING, count=required))

    def locked_off(skull):
        return tier == SkullSanity.option_inverted or (tier >= SkullSanity.option_non_scoring and skull in NON_SCORING)

    def rule_for(skull, base):
        rule = base
        if locked_off(skull):
            rule = Has(f"{skull} Skull (Halo Reach)") if rule is None else rule & Has(f"{skull} Skull (Halo Reach)")
        if count_rule is not None:
            rule = count_rule if rule is None else rule & count_rule
        return rule

    runs = world.options.reach_skull_run_checks.value
    if runs == 1:
        access = HasAny(*[f"{m} Access" for m in world.pools["REACH"]])
        for name, (_i, _id, skull) in REACH_SKULL_RUNS.items():
            world.set_rule(world.get_location(name), rule_for(skull, access))
    elif runs in (2, 3):
        for name, (level, _id, skull, scoring) in REACH_MISSION_SKULL_RUNS.items():
            if runs == 3 or scoring:
                # the final mission's own win is gated by its entrance; only the other missions carry the required-skulls count
                if level == world.finals["REACH"]:
                    loc_rule = Has(f"{skull} Skull (Halo Reach)") if locked_off(skull) else None
                else:
                    loc_rule = rule_for(skull, None)
                if loc_rule is not None:
                    world.set_rule(world.get_location(name), loc_rule)


def _gate(world, level):
    """What 'this mission is open' means for ODST logic: its Access item, or (the game's final mission holds no Access item)
    its entrance being reachable."""
    if level == world.finals["ODST"]:
        return CanReachEntrance(f"Menu -> {level}")
    return Has(f"{level} Access")


def set_odst_rules(world):
    """ODST hub-and-spoke logic (QUESTIONS #19 = C, #14, #20). Every mission is entered from MCC mission select, so each has its own
    entrance rule above; the hub's own exit and the extra checks need more:
    - Mombasa Streets has no Complete location (QUESTIONS #19 = C); the hub exit adds no check and no rule, Data Hive and Coastal Highway
      are gated only by their own Access items (each is entered from mission select).
    - A beacon check needs its flashback (the later beacon veto never lights a locked flashback's beacon).
    - A Mombasa Streets audio log needs the flashback it belongs to (conservative: the logs are unlocked as that flashback is done);
      the Data Hive log needs only Data Hive."""
    if world.options.odst_beacon_checks:
        for name in ODST_BEACONS:
            flashback = name[name.index("(") + 1:-1]
            world.set_rule(world.get_location(name), _gate(world, flashback))
    if world.options.odst_audio_log_checks:
        for name, (level, _id) in ODST_AUDIO_LOGS.items():
            if level == ODST_HUB:
                flashback = name[name.index("(") + 1:name.rindex(" ")]
                world.set_rule(world.get_location(name), _gate(world, flashback))
