"""Effect items (ADR-005): released ids are frozen by hand, the option is off by default (ce_golden proves the old pool is
byte-identical), filler is the only thing replaced, traps follow trap_percentage, and the data package only grows."""
import contextlib
import io
import unittest

from BaseClasses import ItemClassification

from .bases import MCCTestBase
from .ce_snapshot import build

# Frozen by hand: id -> (name, classification). Append only; never edit a line.
FROZEN = {
    81001: ("Effect: Medkit", ItemClassification.filler),
    81002: ("Effect: Recharged Shields", ItemClassification.filler),
    81003: ("Effect: Sniper Rifle Drop", ItemClassification.filler),
    81004: ("Effect: Shotgun Drop", ItemClassification.filler),
    81005: ("Effect: Magnum Drop", ItemClassification.filler),
    81006: ("Effect: Rocket Launcher Drop", ItemClassification.filler),
    81007: ("Effect: Overshield", ItemClassification.filler),
    81008: ("Effect: Active Camo", ItemClassification.filler),
    81009: ("Effect: Grenade Pack", ItemClassification.filler),
    81010: ("Effect: Ammo Refill", ItemClassification.filler),
    81011: ("Effect: Invulnerable (20 s)", ItemClassification.filler),
    81012: ("Effect: Infinite Ammo (30 s)", ItemClassification.filler),
    81013: ("Effect: Moon Gravity (30 s)", ItemClassification.filler),
    81014: ("Effect: Grunt Birthday Party (30 s)", ItemClassification.filler),
    81101: ("Trap: Shields Down", ItemClassification.trap),
    81104: ("Trap: Heavy Gravity (20 s)", ItemClassification.trap),
    81105: ("Trap: Slow Motion (15 s)", ItemClassification.trap),
    81108: ("Trap: Famine (30 s)", ItemClassification.trap),
    81109: ("Trap: Black Eye (30 s)", ItemClassification.trap),
    81110: ("Trap: Catch (30 s)", ItemClassification.trap),
    81112: ("Trap: Blind (20 s)", ItemClassification.trap),
}


def pool(options, seed=1):
    with contextlib.redirect_stdout(io.StringIO()):
        mw = build(options, seed)
    return mw, [i for i in mw.itempool if i.player == 1]


class TestEffectItems(MCCTestBase):
    def test_frozen_ids_names_classes(self):
        table = self.world.item_name_to_id
        for item_id, (name, cls) in FROZEN.items():
            self.assertEqual(table.get(name), item_id, name)
            self.assertEqual(self.world.create_item(name).classification, cls, name)
            self.assertEqual(self.world.create_item(name).code, item_id, name)
        self.assertEqual({k for k in table if k.startswith(("Effect:", "Trap:"))}, {n for n, _ in FROZEN.values()})
        self.assertIn(81002, FROZEN)  # retired but still in the data package
        self.assertTrue(all(81000 <= i < 82000 for i in FROZEN))
        self.assertEqual(len(set(table.values())), len(table), "item ids must be unique")

    def test_default_off_pool_has_no_effects(self):
        self.assertEqual(self.world.options.effect_items.value, 0)
        self.assertEqual(self.world.fill_slot_data()["effect_items"], 0)
        self.assertEqual({i.name for i in self.multiworld.itempool if i.name.startswith(("Effect:", "Trap:"))}, set())
        self.assertEqual(self.world.get_filler_item_name(), "filler")


class TestPhaseBItems(unittest.TestCase):
    def test_all_phase_b_items_are_generated_and_weapons_are_rarer(self):
        from .. import items
        weights = {name: w for name, _, _, w in items.CE_EFFECT_ITEMS}
        for name in ("Effect: Sniper Rifle Drop", "Effect: Shotgun Drop", "Effect: Rocket Launcher Drop"):
            self.assertLess(weights[name], weights["Effect: Medkit"], name)  # power weapons are rarer than the Medkit
        seen = set()
        for seed in range(1, 9):
            _, got = pool({"effect_items": True, "trap_percentage": 0, "kill_milestone_interval": 10}, seed=seed)
            seen |= {i.name for i in got}
        for item_id in (81003, 81004, 81005, 81006, 81007, 81008, 81009, 81010):
            self.assertIn(FROZEN[item_id][0], seen)
        self.assertEqual({i[2] for i in items.CE_EFFECT_ITEMS if not i[0].startswith("Trap:")}, {ItemClassification.filler})

    def test_off_means_off(self):
        _, got = pool({}, seed=3)
        self.assertEqual({i.name for i in got if i.name.startswith(("Effect:", "Trap:"))}, set())


class TestTimedSkulls(unittest.TestCase):
    """F2b (ADR-006 6): the five CE skull slots. Golden-style: the old effect-free seeds are covered by ce_golden; these pin the new pool."""
    NEW = {81014: ("Effect: Grunt Birthday Party (30 s)", ItemClassification.filler),
           81108: ("Trap: Famine (30 s)", ItemClassification.trap), 81109: ("Trap: Black Eye (30 s)", ItemClassification.trap),
           81110: ("Trap: Catch (30 s)", ItemClassification.trap), 81112: ("Trap: Blind (20 s)", ItemClassification.trap)}

    def test_rows_support_and_no_tilt(self):
        from .. import items
        rows = {i[1]: (i[0], i[2]) for i in items.CE_EFFECT_ITEMS}
        for item_id, want in self.NEW.items():
            self.assertEqual(rows[item_id], want)
            self.assertEqual(items.EFFECT_SUPPORT[item_id], {"CE", "H2", "REACH"})   # F3b + FX.R2: the H2 and Reach skull cells exist (Tilt: none)
            self.assertEqual(items.EFFECT_BY_NAME[want[0]], (item_id, want[1]))
        self.assertNotIn(81111, rows)                                 # Tilt exists in neither CE nor H2
        self.assertNotIn(81111, items.EFFECT_SUPPORT)
        self.assertFalse([n for n in items.EFFECT_BY_NAME if "Tilt" in n])
        self.assertEqual(rows[81012][0], "Effect: Infinite Ammo (30 s)")  # 81012 unchanged (still cheat_infinite_ammo until playtest R1)

    def test_pool_with_effect_items_on_contains_them_off_does_not(self):
        seen = set()
        for seed in range(1, 9):
            _, got = pool({"effect_items": True, "kill_milestone_interval": 10, "trap_percentage": 50}, seed=seed)
            seen |= {i.name for i in got}
        self.assertLessEqual({n for n, _ in self.NEW.values()}, seen)
        _, off = pool({}, seed=1)
        self.assertEqual({i.name for i in off if i.name.startswith(("Effect:", "Trap:"))}, set())

    def test_traps_only_and_good_only_pools(self):
        _, traps = pool({"effect_items": True, "trap_percentage": 100, "kill_milestone_interval": 10}, seed=5)
        names = {i.name for i in traps if i.name.startswith(("Effect:", "Trap:"))}
        self.assertTrue(names and all(n.startswith("Trap:") for n in names))
        self.assertTrue({"Trap: Famine (30 s)", "Trap: Blind (20 s)"} <= names or len(names) >= 3)
        _, good = pool({"effect_items": True, "trap_percentage": 0, "kill_milestone_interval": 10}, seed=5)
        self.assertTrue(all(i.classification == ItemClassification.filler for i in good if i.name.startswith(("Effect:", "Trap:"))))

    def test_ce_golden_of_the_effect_free_cases_unchanged(self):
        # with effect_items off every golden case but effects_* is byte-identical (checked by test_ce_regression); here: the draw
        # function takes the no-RNG path
        from .. import items

        class W:
            options = type("O", (), {"effect_items": 0})()

            def enabled_games(self):
                return ["CE"]
        self.assertEqual(items.get_filler_item_name(W()), "filler")


H2_SLOTS = {"Effect: Medkit", "Effect: Invulnerable (20 s)", "Effect: Moon Gravity (30 s)", "Trap: Shields Down",
            "Effect: Infinite Ammo (30 s)", "Effect: Grunt Birthday Party (30 s)", "Trap: Famine (30 s)", "Trap: Black Eye (30 s)",
            "Trap: Catch (30 s)", "Trap: Blind (20 s)"}   # F3b: + the six timed-skull slots


REACH_SLOTS = H2_SLOTS   # FX.R1 + FX.R2: the four HaloScript slots and the six timed skulls (the same ten as Halo 2)


class TestEffectPool(unittest.TestCase):
    def test_retired_is_never_generated(self):
        seen = set()
        for seed in range(1, 6):
            _, items = pool({"effect_items": True, "kill_milestone_interval": 10}, seed=seed)
            seen |= {i.name for i in items}
        retired = {81002, 81104, 81105}  # 81104 / 81105 dropped by the user (QUESTIONS #15, 2026-11-24)
        for i in retired:
            self.assertNotIn(FROZEN[i][0], seen)
        self.assertEqual(seen & {n for n, _ in FROZEN.values()}, {n for i, (n, _) in FROZEN.items() if i not in retired})

    def test_on_replaces_only_filler(self):
        _, off = pool({})
        mw, on = pool({"effect_items": True})
        self.assertEqual(len(on), len(off))
        keep = lambda items: sorted(i.name for i in items if i.name != "filler" and not i.name.startswith(("Effect:", "Trap:")))
        self.assertEqual(keep(on), keep(off))
        self.assertEqual([i.name for i in on if i.name == "filler"], [])
        self.assertEqual(mw.worlds[1].fill_slot_data()["effect_items"], 1)
        self.assertEqual(len([i for i in on if i.name.startswith(("Effect:", "Trap:"))]), len([i for i in off if i.name == "filler"]))

    def test_trap_percentage_extremes_and_rate(self):
        _, none = pool({"effect_items": True, "trap_percentage": 0, "kill_milestone_interval": 10}, seed=7)
        self.assertEqual([i for i in none if i.classification == ItemClassification.trap], [])
        _, allt = pool({"effect_items": True, "trap_percentage": 100, "kill_milestone_interval": 10}, seed=7)
        effects = [i for i in allt if i.name.startswith(("Effect:", "Trap:"))]
        self.assertTrue(effects and all(i.classification == ItemClassification.trap for i in effects))
        n = t = 0
        for seed in range(1, 9):
            _, items = pool({"effect_items": True, "trap_percentage": 30, "kill_milestone_interval": 10}, seed=seed)
            eff = [i for i in items if i.name.startswith(("Effect:", "Trap:"))]
            n += len(eff)
            t += sum(1 for i in eff if i.classification == ItemClassification.trap)
        self.assertGreater(n, 400)
        self.assertAlmostEqual(t / n, 0.30, delta=0.06)

    def test_never_progression_and_ce_off_means_none(self):
        _, items = pool({"effect_items": True, "kill_milestone_interval": 10})
        self.assertTrue(all(i.classification != ItemClassification.progression for i in items if i.name.startswith(("Effect:", "Trap:"))))
        mw, items = pool({"effect_items": True, "ce_enabled": False, "h2_enabled": True, "trap_percentage": 50, "kill_milestone_interval": 10})
        got = {i.name for i in items if i.name.startswith(("Effect:", "Trap:"))}
        self.assertTrue(got and got <= H2_SLOTS)                       # F3a: an H2-only seed gets the four HaloScript slots only
        self.assertEqual(mw.worlds[1].fill_slot_data()["effect_items"], 1)


class TestReachSeeds(unittest.TestCase):
    """A real generation with Reach on (8.REACH.FX FX.R1): the effect pool is the intersection, nothing Reach cannot apply is placed."""

    def effects(self, options, seeds=range(1, 7)):
        seen, ids = set(), set()
        for seed in seeds:
            mw, got = pool({"effect_items": True, "kill_milestone_interval": 10, "trap_percentage": 50, **options}, seed=seed)
            seen |= {i.name for i in got if i.name.startswith(("Effect:", "Trap:"))}
            self.assertEqual(mw.worlds[1].fill_slot_data()["effect_items"], 1)
        return seen

    def test_ce_plus_reach_gets_only_what_both_can_apply(self):
        seen = self.effects({"ce_enabled": True, "reach_enabled": True})
        self.assertTrue(seen)
        self.assertLessEqual(seen, REACH_SLOTS)                                    # no CE weapon drop / grenade / ammo / overshield / camo
        self.assertEqual(seen & REACH_SLOTS, REACH_SLOTS)                          # and all four do show up over a few seeds

    def test_reach_only_and_ce_h2_reach(self):
        self.assertLessEqual(self.effects({"ce_enabled": False, "reach_enabled": True}), REACH_SLOTS)
        self.assertLessEqual(self.effects({"ce_enabled": True, "h2_enabled": True, "reach_enabled": True}, seeds=range(1, 4)), REACH_SLOTS)

    def test_effects_off_means_none_with_reach(self):
        _, got = pool({"ce_enabled": True, "reach_enabled": True, "kill_milestone_interval": 10}, seed=1)
        self.assertEqual({i.name for i in got if i.name.startswith(("Effect:", "Trap:"))}, set())


class TestCompletenessRule(unittest.TestCase):
    """ADR-006 4: a slot is generated only if every enabled game supports it; effects are on only when that set is non-empty."""

    class FakeWorld:
        def __init__(self, games, effect_items=1):
            self._games = games
            self.options = type("O", (), {"effect_items": effect_items})()

        def enabled_games(self):
            return self._games

    def test_ce_only_pool_is_the_whole_ce_table(self):
        from .. import items
        w = self.FakeWorld(["CE"])
        self.assertEqual(items.effect_pool(w), items.CE_EFFECT_ITEMS)
        self.assertTrue(items.effects_enabled(w))
        self.assertFalse(items.effects_enabled(self.FakeWorld(["CE"], effect_items=0)))

    def test_every_pooled_slot_has_a_support_entry(self):
        from .. import items
        self.assertLessEqual({i[1] for i in items.CE_EFFECT_ITEMS}, set(items.EFFECT_SUPPORT))

    def test_a_game_without_cells_empties_the_pool(self):
        from .. import items
        w = self.FakeWorld([])                                       # no game: nothing
        self.assertEqual(items.effect_pool(w), [])
        self.assertFalse(items.effects_enabled(w))
        for games in (["H2"], ["CE", "H2"]):                         # F3a + F3b: exactly the slots the DLL has an H2 cell for
            w = self.FakeWorld(games)
            self.assertEqual({i[1] for i in items.effect_pool(w)}, {81001, 81011, 81013, 81101, 81012, 81014, 81108, 81109, 81110, 81112}, games)
            self.assertTrue(items.effects_enabled(w), games)
        for games in (["H3"], ["ODST"], ["CE", "H3"], ["CE", "ODST"]):   # no effect cells for these games: the whole seed has none
            self.assertEqual(items.effect_pool(self.FakeWorld(games)), [], games)
            self.assertFalse(items.effects_enabled(self.FakeWorld(games)), games)

    def test_reach_pool_is_the_intersection(self):
        # 8.REACH.FX (ADR-006 4, QUESTIONS #38 d): Reach has cells for the four HaloScript slots + the six timed skulls; every mix with Reach keeps exactly those
        from .. import items
        for games in (["REACH"], ["CE", "REACH"], ["CE", "H2", "REACH"], ["H2", "REACH"]):
            w = self.FakeWorld(games)
            self.assertEqual({i[1] for i in items.effect_pool(w)}, {81001, 81011, 81013, 81101, 81012, 81014, 81108, 81109, 81110, 81112}, games)
            self.assertTrue(items.effects_enabled(w), games)
        self.assertEqual(items.effect_pool(self.FakeWorld(["CE", "REACH", "H3"])), [])    # a game with no cells empties it, Reach or not
        self.assertEqual({i[1] for i in items.effect_pool(self.FakeWorld(["CE"]))}, {i[1] for i in items.CE_EFFECT_ITEMS})   # CE alone: untouched

    def test_support_of_both_games_keeps_only_shared_slots(self):
        from .. import items
        saved = dict(items.EFFECT_SUPPORT)
        try:
            items.EFFECT_SUPPORT[81001] = {"CE", "H2"}
            items.EFFECT_SUPPORT[81011] = {"CE", "H2"}
            items.EFFECT_SUPPORT[81013] = {"CE"}
            items.EFFECT_SUPPORT[81101] = {"CE"}
            for k in (81012, 81014, 81108, 81109, 81110, 81112):
                items.EFFECT_SUPPORT[k] = {"CE"}
            w = self.FakeWorld(["CE", "H2"])
            self.assertEqual({i[1] for i in items.effect_pool(w)}, {81001, 81011})
            self.assertTrue(items.effects_enabled(w))
            self.assertEqual({i[1] for i in items.effect_pool(self.FakeWorld(["CE"]))}, {i[1] for i in items.CE_EFFECT_ITEMS})
        finally:
            items.EFFECT_SUPPORT.clear()
            items.EFFECT_SUPPORT.update(saved)

    def test_filler_draw_never_swaps_kinds(self):
        # QA F1 m2: the chosen kind (by trap_percentage) is empty for the enabled games -> plain "filler", never the other kind
        import random
        from .. import items
        saved = dict(items.EFFECT_SUPPORT)
        try:
            for traps_supported, pct, want in ((False, 100, {"filler"}), (False, 0, {"Effect: Medkit", "Effect: Sniper Rifle Drop"}),
                                               (True, 0, {"filler"}), (True, 100, {"Trap: Shields Down"})):
                for k in list(items.EFFECT_SUPPORT):
                    both = k in (81001, 81003) if not traps_supported else k == 81101
                    items.EFFECT_SUPPORT[k] = {"CE", "H2"} if both else {"CE"}
                w = self.FakeWorld(["CE", "H2"])
                w.random = random.Random(1)
                w.options.trap_percentage = type("T", (), {"value": pct})()
                for _ in range(20):
                    self.assertIn(items.get_filler_item_name(w), want, (traps_supported, pct))
        finally:
            items.EFFECT_SUPPORT.clear()
            items.EFFECT_SUPPORT.update(saved)
