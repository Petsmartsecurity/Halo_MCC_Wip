from BaseClasses import Item, ItemClassification
from .data.constants import *
from .data.levels import LEVEL_DATA, LevelData
from .data.skulls import GAME_SKULLS, NON_SCORING, NON_SCORING_SKULLS
from .data.halo2_skull_data import H2_SKULL_ITEMS, H2_SKULL_NAMES
from .data.reach_skull_data import REACH_SKULL_ITEMS, REACH_SKULL_NAMES
from .mcc_options import SkullSanity

# Ordered list of CE skull disabler items (non-PERM_DISABLED CE skulls, alphabetical)
CE_SKULL_DISABLERS: list[str] = [*GAME_SKULLS["ce"], *NON_SCORING_SKULLS["ce"]]


# Halo 2 skull items (QUESTIONS #16): one per engine skull, id 92000 + MCC bit, "<Skull> Skull (Halo 2)". Same tiers as CE:
# scoring skulls (not in NON_SCORING) come with "all"/"inverted", 1.00x skulls with every tier above off.
H2_SKULL_SCORING: list[str] = [f"{n} Skull (Halo 2)" for n in H2_SKULL_NAMES if n not in NON_SCORING]
H2_SKULL_NONSCORING: list[str] = [f"{n} Skull (Halo 2)" for n in H2_SKULL_NAMES if n in NON_SCORING]

# Halo: Reach skull items (QUESTIONS #23, #28): one per pool skull, id 96000 + MCC bit, "<Skull> Skull (Halo Reach)". Same tiers as CE / H2.
# Scoring skulls are always progression (they gate completion with reach_skullsanity all, and the run checks with inverted); the four 1.00x skulls are
# progression only while skull-run checks exist and the tier locks them (they then gate those locations), else useful.
REACH_SKULL_SCORING: list[str] = [f"{n} Skull (Halo Reach)" for n in REACH_SKULL_NAMES if n not in NON_SCORING]
REACH_SKULL_NONSCORING: list[str] = [f"{n} Skull (Halo Reach)" for n in REACH_SKULL_NAMES if n in NON_SCORING]

# Classification: good effects are `filler`, not `useful`: kill locations above kill_milestone_progression_percent are EXCLUDED and
# only accept filler/trap, so a pool of `useful` effects made generation fail ("Not enough filler items for excluded locations").
# Effect items (ADR-005, docs/research/item-effects.md 4.1/4.2): ids 80000 + game*1000 + k (CE = 81000..81999), good k 1..99,
# traps k 101..199. Append-only once released: never renumber or rename. Gaps are intended (81102 Plasma Pistol Swap, 81103 Live Grenade,
# 81106 Disarmed and 81107 Skull Trap are phase B items not built yet). The DLL runs the matching HaloScript or native op (hooks/effect_table.h; tests/test_effect_ids_agree.py ties
# the two). Weight = relative chance among the good items (or among the traps) when filler is replaced.
# Retired before release use (ADR-005 After QA M2): keeps its id and name in the data package (append-only) but is never generated
# and the DLL has no command for it. `object_set_shield` writes frac * max shield into a 0..1 fraction, so no value is safely "full".
# Heavy Gravity and Slow Motion: dropped by the user (QUESTIONS #15, 2026-11-24). Retired the same way; the DLL keeps their rows so
# a seed generated before this change still applies them.
CE_EFFECT_RETIRED: dict[str, tuple[int, ItemClassification]] = {
    "Effect: Recharged Shields": (81002, ItemClassification.filler),
    "Trap: Heavy Gravity (20 s)": (81104, ItemClassification.trap),
    "Trap: Slow Motion (15 s)": (81105, ItemClassification.trap),
}
CE_EFFECT_ITEMS: list[tuple[str, int, ItemClassification, int]] = [
    ("Effect: Medkit", 81001, ItemClassification.filler, 3),
    ("Effect: Invulnerable (20 s)", 81011, ItemClassification.filler, 2),
    ("Effect: Infinite Ammo (30 s)", 81012, ItemClassification.filler, 2),
    ("Effect: Moon Gravity (30 s)", 81013, ItemClassification.filler, 2),
    # phase B (native ops through the DLL's gateway, ADR-005): weapon drops land on the ground next to the player with full ammo and
    # fall back to a similar weapon on maps that lack the wanted one (the DLL logs what dropped); the power weapons are rarer
    ("Effect: Sniper Rifle Drop", 81003, ItemClassification.filler, 1),
    ("Effect: Shotgun Drop", 81004, ItemClassification.filler, 1),
    ("Effect: Magnum Drop", 81005, ItemClassification.filler, 2),
    ("Effect: Rocket Launcher Drop", 81006, ItemClassification.filler, 1),
    ("Effect: Overshield", 81007, ItemClassification.filler, 2),
    ("Effect: Active Camo", 81008, ItemClassification.filler, 2),
    ("Effect: Grenade Pack", 81009, ItemClassification.filler, 3),
    ("Effect: Ammo Refill", 81010, ItemClassification.filler, 3),
    ("Trap: Shields Down", 81101, ItemClassification.trap, 3),
    # F2b (ADR-006 6): timed skulls, a one-byte write into the live game's skull array; the skull goes back to the player's own state.
    # 81111 Tilt is not built (the skull exists in neither CE nor H2).
    ("Effect: Grunt Birthday Party (30 s)", 81014, ItemClassification.filler, 1),
    ("Trap: Famine (30 s)", 81108, ItemClassification.trap, 2),
    ("Trap: Black Eye (30 s)", 81109, ItemClassification.trap, 2),
    ("Trap: Catch (30 s)", 81110, ItemClassification.trap, 2),
    ("Trap: Blind (20 s)", 81112, ItemClassification.trap, 2),
]
# Which games can apply each effect slot (ADR-006 4): a Python mirror of the DLL's cell table (hooks/effect_table.h kCells), tied to it
# cell by cell by tests/test_effect_ids_agree.py. One line per slot (the test reads it with a regex). 81104 / 81105 are retired but the
# DLL still has their cells, so they are listed. Add "H2" here only together with the H2 cell in the DLL (F3a: 81001, 81011, 81013, 81101; F3b: the six timed-skull slots).
# Same for "REACH" (8.REACH.FX FX.R1: the four HaloScript slots 81001, 81011, 81013, 81101; FX.R2: the six timed-skull slots). Completeness (ADR-006 4): a CE + Reach seed gets
# exactly the slots both can apply, so CE's weapon drops, grenades, ammo, overshield and camo drop out of a seed that enables Reach.
EFFECT_SUPPORT: dict[int, set[str]] = {
    81001: {"CE", "H2", "REACH"},
    81003: {"CE"},
    81004: {"CE"},
    81005: {"CE"},
    81006: {"CE"},
    81007: {"CE"},
    81008: {"CE"},
    81009: {"CE"},
    81010: {"CE"},
    81011: {"CE", "H2", "REACH"},
    81012: {"CE", "H2", "REACH"},
    81013: {"CE", "H2", "REACH"},
    81014: {"CE", "H2", "REACH"},
    81101: {"CE", "H2", "REACH"},
    81108: {"CE", "H2", "REACH"},
    81109: {"CE", "H2", "REACH"},
    81110: {"CE", "H2", "REACH"},
    81112: {"CE", "H2", "REACH"},
    81104: {"CE"},
    81105: {"CE"},
}
EFFECT_BY_NAME = {**CE_EFFECT_RETIRED, **{name: (item_id, cls) for name, item_id, cls, _ in CE_EFFECT_ITEMS}}


def effect_pool(world) -> list[tuple[str, int, ItemClassification, int]]:
    # ADR-006 4: a slot is generated only if EVERY enabled game can apply it, so a held item always has a game that can apply it
    games = set(world.enabled_games())
    if not games:
        return []
    return [i for i in CE_EFFECT_ITEMS if games <= EFFECT_SUPPORT.get(i[1], set())]


def effects_enabled(world) -> bool:
    return bool(world.options.effect_items) and bool(effect_pool(world))


# create our own item object that has the game set correctly, everything else is the same as the base item object
class MCCItem(Item):
    game = "Halo The Master Chief Collection"


# this is what maps items to their ID
def get_item_name_to_id():
    item_table = {
        "filler": 1,
        **{f"{level} Access": data.offset for level, data in LEVEL_DATA.items()},
        **{f"{skull} Skull": SKULL_OFFSET + i + 1 for i, skull in enumerate(CE_SKULL_DISABLERS)},
        **{name: item_id for name, (item_id, _) in EFFECT_BY_NAME.items()},
        **{name: item_id for name, (item_id, _b, _n) in H2_SKULL_ITEMS.items()},
        **{name: item_id for name, (item_id, _b, _e, _s) in REACH_SKULL_ITEMS.items()},
    }
    return item_table


# gives us the name of a filler item
def get_filler_item_name(world):
    if not effects_enabled(world):
        return "filler"  # no random draw: a seed without effect_items keeps its exact RNG stream (ce_golden)
    avail = effect_pool(world)
    traps = [i for i in avail if i[2] == ItemClassification.trap]
    good = [i for i in avail if i[2] != ItemClassification.trap]
    pool = traps if world.random.random() * 100 < world.options.trap_percentage.value else good
    if not pool:
        return "filler"  # the chosen kind is not supported by every enabled game: never swap kinds (trap_percentage 0 = no traps)
    return world.random.choices([i[0] for i in pool], weights=[i[3] for i in pool])[0]


# fill unfilled locations with filler from this world
def create_filler(world, filled_locations):
    fillerpool: list[Item] = []
    unfilled_locations = world.multiworld.get_unfilled_locations(world.player)
    needed_items = len(unfilled_locations) - filled_locations
    for i in range(needed_items):
        fillerpool.append(create_item_with_data(world, get_filler_item_name(world)))

    return fillerpool


# create all items for the world
def create_items(world):
    itempool: list[Item] = []
    finals = world.finals.values()
    for level, data in LEVEL_DATA.items():
        if data.game not in world.enabled_games():
            continue
        if level not in finals:
            if level == world.starting_mission:
                world.multiworld.push_precollected(create_item_with_data(world, f"{level} Access"))
            else:
                itempool.append(create_item_with_data(world, f"{level} Access"))

    # skull items are CE-only
    # if option has all skulls on
    if world.options.ce_enabled and world.options.skullsanity >= 2:
        for skull in GAME_SKULLS["ce"]:
            itempool.append(create_item_with_data(world, f"{skull} Skull"))

    # if option has only non-scoring skulls on
    if world.options.ce_enabled and world.options.skullsanity >= 1:
        for skull in NON_SCORING_SKULLS["ce"]:
            itempool.append(create_item_with_data(world, f"{skull} Skull"))

    # Halo 2 skull items (separate from CE's, QUESTIONS #16)
    if world.options.h2_enabled and world.options.h2_skullsanity >= 2:
        for name in H2_SKULL_SCORING:
            itempool.append(create_item_with_data(world, name))
    if world.options.h2_enabled and world.options.h2_skullsanity >= 1:
        for name in H2_SKULL_NONSCORING:
            itempool.append(create_item_with_data(world, name))

    # Halo: Reach skull items (separate from CE's and Halo 2's)
    if world.options.reach_enabled and world.options.reach_skullsanity >= 2:
        for name in REACH_SKULL_SCORING:
            itempool.append(create_item_with_data(world, name))
    if world.options.reach_enabled and world.options.reach_skullsanity >= 1:
        for name in REACH_SKULL_NONSCORING:
            itempool.append(create_item_with_data(world, name))

    itempool.extend(create_filler(world, len(itempool)))

    world.multiworld.itempool += itempool


# creates a single item with its classification and ID
def create_item_with_data(world, name):
    if name in EFFECT_BY_NAME:
        item_id, classification = EFFECT_BY_NAME[name]
        return MCCItem(name, classification, item_id, world.player)
    if name in H2_SKULL_ITEMS:
        item_id = H2_SKULL_ITEMS[name][0]
        scoring = name in H2_SKULL_SCORING
        return MCCItem(name, ItemClassification.progression if scoring else ItemClassification.useful, item_id, world.player)
    if name in REACH_SKULL_ITEMS:
        item_id = REACH_SKULL_ITEMS[name][0]
        gates_runs = world.options.reach_skull_run_checks.value != 0 and world.options.reach_skullsanity.value >= 1
        # QA m6: a scoring item gates something only under tier all (completion count) or when run checks need it (non_scoring / inverted); else it is useful
        scoring_gates = not (world.options.reach_skullsanity.value == 3 and not gates_runs)   # only inverted without run checks leaves them gating nothing
        progression = scoring_gates if name in REACH_SKULL_SCORING else gates_runs
        return MCCItem(name, ItemClassification.progression if progression else ItemClassification.useful, item_id, world.player)
    if "Access" in name:
        classification = ItemClassification.progression
        real_name = name.replace(" Access", "")
        level_data = LEVEL_DATA[real_name]
        item_id = level_data.offset
    elif "Skull" in name:
        skull = name[:-len(" Skull"):]
        # Non-scoring skulls and Catch are marked useful rather than progression.
        # CE has exactly 13 scoring skull disablers matching the 13 skull locations;
        if skull in NON_SCORING:
            classification = ItemClassification.useful
        else:
            classification = ItemClassification.progression
        return MCCItem(name, classification, SKULL_OFFSET + CE_SKULL_DISABLERS.index(skull) + 1, world.player)

    else:
        classification = ItemClassification.filler
        item_id = 1

    return MCCItem(name, classification, item_id, world.player)
