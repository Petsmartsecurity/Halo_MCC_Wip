"""Halo: Reach skulls (PLAN 8.REACH.SK3, QUESTIONS #23 / #28 B / #30): 14 skull items 96000 + MCC bit, the skull-run checks (any_mission 600101..600114, the per-mission
modes B + 100 + i), reach_skullsanity tiers, logic, slot_data and the client version. Everything is behind reach_enabled (HALOAP_EXPERIMENTAL); CE / H2 / H3 / ODST
seeds are covered by their golden tests (byte-identical with Reach off)."""
import unittest
from unittest import mock

from BaseClasses import CollectionState, ItemClassification, LocationProgressType

from .bases import MCCTestBase
from .test_halo2 import gen
from .test_reach import REACH_ONLY, CE_REACH, FROZEN_MISSIONS
from ..data.haloreach_location_data import REACH_MISSIONS
from ..data.reach_skull_data import REACH_SKULL_ITEMS, REACH_SKULL_NAMES, REACH_SKULL_RUNS
from ..data.skulls import GAME_SKULLS, NON_SCORING, NON_SCORING_SKULLS, REACH_SKULL_RUNS_OK
from ..generate_early import REACH_CLIENT_VERSION, REACH_SKULLS_CLIENT_VERSION
from ..items import REACH_SKULL_NONSCORING, REACH_SKULL_SCORING
from .. import locations
from ..locations import REACH_MISSION_SKULL_RUNS

# FROZEN (released ids only grow): item id -> name, run-check location id -> name
FROZEN_ITEMS = {
    96002: "Bandana Skull (Halo Reach)", 96003: "Black Eye Skull (Halo Reach)", 96004: "Blind Skull (Halo Reach)", 96007: "Catch Skull (Halo Reach)",
    96008: "Cowbell Skull (Halo Reach)", 96011: "Famine Skull (Halo Reach)", 96013: "Fog Skull (Halo Reach)",
    96016: "Grunt Birthday Party Skull (Halo Reach)", 96018: "Iron Skull (Halo Reach)", 96019: "IWHBYD Skull (Halo Reach)",
    96023: "Mythic Skull (Halo Reach)", 96034: "Thunderstorm Skull (Halo Reach)", 96035: "Tilt Skull (Halo Reach)", 96036: "Tough Luck Skull (Halo Reach)",
}
FROZEN_RUNS = {
    600101: "Skull Run - Bandana (Halo Reach)", 600102: "Skull Run - Black Eye (Halo Reach)", 600103: "Skull Run - Blind (Halo Reach)",
    600104: "Skull Run - Catch (Halo Reach)", 600105: "Skull Run - Cowbell (Halo Reach)", 600106: "Skull Run - Famine (Halo Reach)",
    600107: "Skull Run - Fog (Halo Reach)", 600108: "Skull Run - Grunt Birthday Party (Halo Reach)", 600109: "Skull Run - Iron (Halo Reach)",
    600110: "Skull Run - IWHBYD (Halo Reach)", 600111: "Skull Run - Mythic (Halo Reach)", 600112: "Skull Run - Thunderstorm (Halo Reach)",
    600113: "Skull Run - Tilt (Halo Reach)", 600114: "Skull Run - Tough Luck (Halo Reach)",
}
NS = {"Bandana", "Cowbell", "Grunt Birthday Party", "IWHBYD"}
TIERS = ("off", "non_scoring", "all", "inverted")


def skull_items(names):
    return [n for n in names if n in REACH_SKULL_ITEMS]


def locs_of(mw):
    return {l.name: l for l in mw.get_locations(1)}


class TestTables(unittest.TestCase):
    def test_frozen_ids(self):
        self.assertEqual({v[0]: k for k, v in REACH_SKULL_ITEMS.items()}, FROZEN_ITEMS)
        self.assertEqual({v[1]: k for k, v in REACH_SKULL_RUNS.items()}, FROZEN_RUNS)
        self.assertEqual((len(REACH_SKULL_ITEMS), len(REACH_SKULL_RUNS)), (14, 14))
        self.assertEqual(len(REACH_MISSION_SKULL_RUNS), 9 * 14)
        for name, (item_id, bit, engine, _s) in REACH_SKULL_ITEMS.items():
            self.assertEqual(item_id, 96000 + bit)
            self.assertTrue(name.endswith(" Skull (Halo Reach)"))
            self.assertNotRegex(name, "Access|Complete")
            self.assertTrue(0 <= engine < 41)
        for name, (i, loc_id, skull) in REACH_SKULL_RUNS.items():
            self.assertEqual(loc_id, 600100 + i)
            self.assertEqual(name, f"Skull Run - {skull} (Halo Reach)")
            self.assertEqual(REACH_SKULL_NAMES[i - 1], skull)            # index = careerdb menu order
        # the per-mission modes: B + 100 + i, one block per pool mission
        for name, (mission, loc_id, skull, scoring) in REACH_MISSION_SKULL_RUNS.items():
            i = REACH_SKULL_NAMES.index(skull) + 1
            self.assertEqual(loc_id, FROZEN_MISSIONS[mission] + 100 + i)
            self.assertEqual(name, f"{mission} - Skull Run - {skull}")
            self.assertEqual(scoring, skull not in NON_SCORING)

    def test_skulls_py_reach_rows(self):
        # the 8.REACH.SK0 finding: `_REACH` was a copy of `_H4` (Acrophobia, no Bandana/Boots handling); now the 14 pool skulls of careerdb
        self.assertEqual(GAME_SKULLS["reach"], REACH_SKULL_NAMES)
        self.assertNotIn("Acrophobia", GAME_SKULLS["reach"])
        self.assertEqual(set(NON_SCORING_SKULLS["reach"]), NS)
        self.assertTrue(NS <= NON_SCORING)
        self.assertEqual(sorted(REACH_SKULL_SCORING + REACH_SKULL_NONSCORING), sorted(REACH_SKULL_ITEMS))
        self.assertEqual((len(REACH_SKULL_SCORING), len(REACH_SKULL_NONSCORING)), (10, 4))
        for name, (_i, _b, _e, scoring) in REACH_SKULL_ITEMS.items():
            self.assertEqual(scoring, name[:-len(" Skull (Halo Reach)")] not in NON_SCORING, name)
        # engine ids are unique (the DLL's bit table is generated from the same json)
        self.assertEqual(len({v[2] for v in REACH_SKULL_ITEMS.values()}), 14)


class TestDataPackage(MCCTestBase):
    def test_option_independent_and_collision_free(self):
        names, items = self.world.location_name_to_id, self.world.item_name_to_id
        for name, (item_id, *_rest) in REACH_SKULL_ITEMS.items():
            self.assertEqual(items[name], item_id)
        for name, (_i, loc_id, _s) in REACH_SKULL_RUNS.items():
            self.assertEqual(names[name], loc_id)
        for name, (_m, loc_id, _s, _sc) in REACH_MISSION_SKULL_RUNS.items():
            self.assertEqual(names[name], loc_id)
        self.assertEqual(len(set(items.values())), len(items))
        self.assertEqual(len(set(names.values())), len(names))
        # the other games' skull items are untouched
        self.assertEqual((items["Anger Skull"], items["Iron Skull (Halo 2)"], items["Iron Skull (Halo Reach)"]), (90001, 92018, 96018))
        self.assertTrue(all(96000 <= v < 96038 for k, v in items.items() if k.endswith("(Halo Reach)")))

    def test_item_classification_default(self):
        # default options: run checks (any_mission) on, tier off: the scoring four-and-ten are progression only where something needs them
        for name in REACH_SKULL_SCORING:
            self.assertEqual(self.world.create_item(name).classification, ItemClassification.progression)


class TestOff(MCCTestBase):
    """Reach with the defaults: skullsanity off, any_mission run checks on (QUESTIONS #30): no skull items, 14 locations in Menu."""
    options = REACH_ONLY

    def test_locations_and_items(self):
        locs = locs_of(self.multiworld)
        self.assertEqual({n for n in locs if n.startswith("Skull Run")}, set(REACH_SKULL_RUNS))
        self.assertFalse(skull_items(i.name for i in self.multiworld.itempool))
        self.assertTrue(all(locs[n].parent_region.name == "Menu" for n in REACH_SKULL_RUNS))
        slot = self.world.fill_slot_data()
        self.assertEqual((slot["reach_skullsanity"], slot["reach_skull_run_checks"], slot["reach_skulls_required"]), (0, 1, 5))

    def test_free_with_any_pool_mission(self):
        # tier off: no skull item is needed; the Access of any non-final Reach mission opens every any_mission check (the start mission is precollected)
        st = CollectionState(self.multiworld)
        for n in REACH_SKULL_RUNS:
            self.assertTrue(locs_of(self.multiworld)[n].can_reach(st), n)
        self.assertEqual(self.world.required_client_version, REACH_SKULLS_CLIENT_VERSION)


class TestRunModes(unittest.TestCase):
    def count(self, mode):
        mw = gen({**REACH_ONLY, "reach_skull_run_checks": mode}, 4, fill=False)
        return {n for n in locs_of(mw) if "Skull Run" in n}, mw

    def test_counts_and_places(self):
        none, _ = self.count("off")
        self.assertEqual(len(none), 0)
        anym, _ = self.count("any_mission")
        self.assertEqual(anym, set(REACH_SKULL_RUNS))
        scoring, mw = self.count("per_mission_scoring")
        self.assertEqual(len(scoring), 90)
        self.assertFalse([n for n in scoring if n.split(" - Skull Run - ")[1] in NS])
        allp, mw = self.count("per_mission_all")
        self.assertEqual(len(allp), 126)
        locs = locs_of(mw)
        for name, (mission, loc_id, _s, _sc) in REACH_MISSION_SKULL_RUNS.items():
            self.assertEqual((locs[name].parent_region.name, locs[name].address), (mission, loc_id))

    def test_per_mission_needs_that_missions_access(self):
        mw = gen({**REACH_ONLY, "reach_skull_run_checks": "per_mission_all"}, 4, fill=False)
        w = mw.worlds[1]
        other = next(m for m in REACH_MISSIONS if m not in (w.starting_mission, w.reach_final_mission))
        loc = locs_of(mw)[f"{other} - Skull Run - Iron"]
        st = CollectionState(mw)
        self.assertFalse(loc.can_reach(st))
        st.collect(mw.create_item(f"{other} Access", 1), True)
        self.assertTrue(loc.can_reach(st))

    def test_client_version_follows_the_skull_options(self):
        v = lambda opts: gen({**REACH_ONLY, **opts}, 2, fill=False).worlds[1].required_client_version
        self.assertEqual(v({"reach_skull_run_checks": "off"}), REACH_CLIENT_VERSION)
        self.assertEqual(v({"reach_skull_run_checks": "off", "reach_skullsanity": "non_scoring"}), REACH_SKULLS_CLIENT_VERSION)
        self.assertEqual(v({"reach_skull_run_checks": "any_mission"}), REACH_SKULLS_CLIENT_VERSION)
        self.assertEqual(v({"reach_skull_run_checks": "off", "death_link": True}), max(REACH_CLIENT_VERSION, (1, 2, 13)))
        # skull options without Reach change nothing
        self.assertLess(gen({"reach_skullsanity": "all"}, 2, fill=False).worlds[1].required_client_version, REACH_CLIENT_VERSION)


class TestTiers(unittest.TestCase):
    def pool(self, tier, extra=None):
        mw = gen({**REACH_ONLY, "reach_skullsanity": tier, **(extra or {})}, 11, fill=False)
        return mw, sorted(skull_items(i.name for i in mw.itempool))

    def test_pools(self):
        self.assertEqual(self.pool("off")[1], [])
        self.assertEqual(self.pool("non_scoring")[1], sorted(REACH_SKULL_NONSCORING))
        self.assertEqual(self.pool("all")[1], sorted(REACH_SKULL_ITEMS))
        self.assertEqual(self.pool("inverted")[1], sorted(REACH_SKULL_ITEMS))

    def test_classification(self):
        for runs, tier, gates in (("any_mission", "non_scoring", True), ("off", "non_scoring", False), ("any_mission", "off", False)):
            mw = gen({**REACH_ONLY, "reach_skullsanity": tier, "reach_skull_run_checks": runs}, 3, fill=False)
            w = mw.worlds[1]
            for name in REACH_SKULL_NONSCORING:
                want = ItemClassification.progression if gates else ItemClassification.useful
                self.assertEqual(w.create_item(name).classification, want, (runs, tier, name))
            for name in REACH_SKULL_SCORING:
                self.assertEqual(w.create_item(name).classification, ItemClassification.progression)

    def test_scoring_items_under_inverted_without_run_checks_are_useful(self):
        # QA m6: inverted + no run checks: the ten scoring items gate nothing, so they must not skew the fill; with run checks (or tier all) they gate
        for runs, tier, want in (("off", "inverted", ItemClassification.useful), ("any_mission", "inverted", ItemClassification.progression),
                                 ("off", "all", ItemClassification.progression)):
            w = gen({**REACH_ONLY, "reach_skullsanity": tier, "reach_skull_run_checks": runs}, 3, fill=False).worlds[1]
            for name in REACH_SKULL_SCORING:
                self.assertEqual(w.create_item(name).classification, want, (runs, tier, name))

    def test_run_checks_are_excluded_until_the_bit_table_is_confirmed(self):
        # QA M1: every skull-run location (any_mission default and the per-mission modes) is EXCLUDED; the switch is one named flag
        self.assertFalse(REACH_SKULL_RUNS_OK)
        for runs in ("any_mission", "per_mission_scoring", "per_mission_all"):
            mw = gen({**REACH_ONLY, "reach_skull_run_checks": runs}, 5, fill=False)
            got = [l for n, l in locs_of(mw).items() if " - Skull Run - " in n or n.startswith("Skull Run")]
            self.assertTrue(got, runs)
            for loc in got:
                self.assertEqual(loc.progress_type, LocationProgressType.EXCLUDED, (runs, loc.name))
        # lifting the flag restores default progress types (the chapter / mission locations never changed)
        with mock.patch.object(locations, "REACH_SKULL_RUNS_OK", True):
            mw = gen({**REACH_ONLY}, 5, fill=False)
            for n in REACH_SKULL_RUNS:
                self.assertEqual(locs_of(mw)[n].progress_type, LocationProgressType.DEFAULT, n)

    def test_all_gates_completion_not_the_final(self):
        mw, _ = self.pool("all", {"reach_skulls_required": 5})
        w = mw.worlds[1]
        start = w.starting_mission
        loc = locs_of(mw)[f"{start} Complete"]
        self.assertFalse(loc.can_reach(CollectionState(mw)))
        have = [i for i in mw.itempool if i.name in REACH_SKULL_SCORING]
        st = CollectionState(mw)
        for i in have[:5]:
            st.collect(i, True)
        self.assertTrue(loc.can_reach(st))
        st = CollectionState(mw)
        for i in have[:4]:
            st.collect(i, True)
        self.assertFalse(loc.can_reach(st))

    def test_non_all_tiers_leave_completion_open(self):
        for tier in ("off", "non_scoring", "inverted"):
            mw, _ = self.pool(tier)
            start = mw.worlds[1].starting_mission
            self.assertTrue(locs_of(mw)[f"{start} Complete"].can_reach(CollectionState(mw)), tier)


class TestRunLogic(unittest.TestCase):
    def reach(self, tier, skull, collect=(), extra=None):
        mw = gen({**REACH_ONLY, "reach_skullsanity": tier, **(extra or {})}, 7, fill=False)
        st = CollectionState(mw)
        for n in collect:
            st.collect(mw.create_item(n, 1), True)
        return locs_of(mw)[f"Skull Run - {skull} (Halo Reach)"].can_reach(st), mw, st

    def test_off_tier_is_free(self):
        for skull in REACH_SKULL_NAMES:
            self.assertTrue(self.reach("off", skull)[0], skull)

    def test_non_scoring_locks_only_the_four(self):
        for skull in REACH_SKULL_NAMES:
            ok, mw, st = self.reach("non_scoring", skull)
            self.assertEqual(ok, skull not in NS, skull)
            if skull in NS:
                st.collect(mw.create_item(f"{skull} Skull (Halo Reach)", 1), True)
                self.assertTrue(locs_of(mw)[f"Skull Run - {skull} (Halo Reach)"].can_reach(st), skull)

    def test_inverted_locks_all(self):
        for skull in REACH_SKULL_NAMES:
            ok, mw, st = self.reach("inverted", skull)
            self.assertFalse(ok, skull)
            st.collect(mw.create_item(f"{skull} Skull (Halo Reach)", 1), True)
            self.assertTrue(locs_of(mw)[f"Skull Run - {skull} (Halo Reach)"].can_reach(st), skull)

    def test_all_tier_needs_the_required_count_too(self):
        # scoring skulls are forced ON (free); the win they ride on needs reach_skulls_required scoring items; the 1.00x ones also need their own
        extra = {"reach_skulls_required": 3}
        self.assertFalse(self.reach("all", "Iron", extra=extra)[0])
        ok, mw, st = self.reach("all", "Iron", REACH_SKULL_SCORING[:3], extra)
        self.assertTrue(ok)
        ok, mw, st = self.reach("all", "Cowbell", REACH_SKULL_SCORING[:3], extra)
        self.assertFalse(ok)
        st.collect(mw.create_item("Cowbell Skull (Halo Reach)", 1), True)
        self.assertTrue(locs_of(mw)["Skull Run - Cowbell (Halo Reach)"].can_reach(st))


class TestBeatable(unittest.TestCase):
    def test_reach_only_over_seeds(self):
        runs = ("off", "any_mission", "per_mission_scoring", "per_mission_all")
        for seed in range(1, 25):
            mw = gen({**REACH_ONLY, "reach_final_mission": "random_choice", "reach_skullsanity": TIERS[seed % 4],
                      "reach_skull_run_checks": runs[(seed // 4) % 4], "reach_skulls_required": 2 + seed % 9}, seed)
            self.assertTrue(mw.has_beaten_game(mw.get_all_state()), seed)
            self.assertFalse([l for l in mw.get_locations(1) if l.item is None], seed)
            self.assertTrue(mw.can_beat_game(CollectionState(mw)), seed)

    def test_with_other_games_over_seeds(self):
        for seed in range(1, 13):
            mw = gen({**CE_REACH, "ce_final_mission": "random_choice", "reach_final_mission": "random_choice", "skullsanity": TIERS[seed % 4],
                      "reach_skullsanity": TIERS[(seed + 1) % 4], "reach_skull_run_checks": "per_mission_all" if seed % 3 == 0 else "any_mission"}, seed)
            self.assertTrue(mw.can_beat_game(CollectionState(mw)), seed)
            ce = [i.name for i in mw.itempool if i.name.endswith(" Skull")]
            reach = [i.name for i in mw.itempool if i.name.endswith(" Skull (Halo Reach)")]
            self.assertEqual(len(reach), len(set(reach)))
            self.assertTrue(set(ce).isdisjoint(reach))

    def test_skull_options_draw_no_random_numbers(self):
        """The same seed with and without the Reach skull options consumes the RNG identically up to fill."""
        a = gen({**REACH_ONLY, "reach_skull_run_checks": "off"}, 9, fill=False)
        b = gen({**REACH_ONLY, "reach_skull_run_checks": "per_mission_all", "reach_skullsanity": "inverted"}, 9, fill=False)
        self.assertEqual(a.worlds[1].starting_mission, b.worlds[1].starting_mission)
        self.assertEqual(a.random.random(), b.random.random())

    def test_other_games_carry_no_reach_skull_things(self):
        for opts in ({}, {"h2_enabled": True}, {"h3_enabled": True}, {"odst_enabled": True}):
            mw = gen({**opts, "reach_skullsanity": "all", "reach_skull_run_checks": "per_mission_all"}, 5, fill=False)   # reach off: the options do nothing
            names = {l.name for l in mw.get_locations(1)} | {i.name for i in mw.itempool}
            self.assertFalse([n for n in names if "(Halo Reach)" in n or "Skull Run" in n])
            self.assertFalse([k for k in mw.worlds[1].fill_slot_data() if k.startswith("reach")])


if __name__ == "__main__":
    unittest.main()
