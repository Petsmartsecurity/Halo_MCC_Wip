from .data.levels import LEVEL_DATA
from rule_builder.rules import *
from .data.skulls import GAME_SKULLS
from .items import H2_SKULL_SCORING
from .games import ODST_HUB, ODST_FLASHBACKS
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

    if world.options.odst_enabled:
        set_odst_rules(world)


def _gate(world, level):
    """What 'this mission is open' means for ODST logic: its Access item, or (the game's final mission holds no Access item)
    its entrance being reachable."""
    if level == world.finals["ODST"]:
        return CanReachEntrance(f"Menu -> {level}")
    return Has(f"{level} Access")


def set_odst_rules(world):
    """ODST hub-and-spoke logic (QUESTIONS #19 default A, #14, #20). Every mission is entered from MCC mission select, so each has its own
    entrance rule above; the hub's own exit and the extra checks need more:
    - Mombasa Streets Complete = the hub exit (game_level_advance to Data Hive), which vanilla reaches only after all six flashbacks:
      it needs all six flashback gates.
    - A beacon check needs its flashback (the later beacon veto never lights a locked flashback's beacon).
    - A Mombasa Streets audio log needs the flashback it belongs to (conservative: the logs are unlocked as that flashback is done);
      the Data Hive log needs only Data Hive."""
    if ODST_HUB != world.finals["ODST"]:
        world.set_rule(world.get_location(f"{ODST_HUB} Complete"), And(*[_gate(world, m) for m in ODST_FLASHBACKS]))
    if world.options.odst_beacon_checks:
        for name in ODST_BEACONS:
            flashback = name[name.index("(") + 1:-1]
            world.set_rule(world.get_location(name), _gate(world, flashback))
    if world.options.odst_audio_log_checks:
        for name, (level, _id) in ODST_AUDIO_LOGS.items():
            if level == ODST_HUB:
                flashback = name[name.index("(") + 1:name.rindex(" ")]
                world.set_rule(world.get_location(name), _gate(world, flashback))
