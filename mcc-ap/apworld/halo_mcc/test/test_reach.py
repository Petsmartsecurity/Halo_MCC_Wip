"""Halo: Reach in the apworld (ADR-007, step 8.REACH.A): frozen ids (missions and chapters only: no skull, kill or effect ids yet), no collision
with any block, Reach-only / with the other games (fill, beatable, accessibility full and minimal, several seeds), goal_mode with five games,
slot_data keys only with Reach on, the HALOAP_EXPERIMENTAL gate (and its Reach message)."""
import os
import unittest

from BaseClasses import CollectionState, ItemClassification
from Options import OptionError

from .bases import MCCTestBase
from .test_halo2 import gen, Common
from .test_halo3 import playthrough_reaches_all
from .test_reach_kills import reach_expected
from ..data.haloreach_location_data import REACH_CHAPTERS, REACH_MISSIONS
from ..data.levels import LEVEL_DATA
from ..data.reach_skull_data import REACH_SKULL_RUNS
from ..items import CE_EFFECT_ITEMS, EFFECT_SUPPORT
from ..games import GAMES
from ..mcc_options import EXPERIMENTAL_ENV, ReachFinalMission

REACH_NAMES = list(REACH_MISSIONS)
REACH_EFFECTS = {i[0] for i in CE_EFFECT_ITEMS if "REACH" in EFFECT_SUPPORT[i[1]]}   # 8.REACH.FX: the slots Reach has cells for (test_effects pins which)
NAMES = {g: [n for n, d in LEVEL_DATA.items() if d.game == g] for g in ("CE", "H2", "H3", "ODST", "REACH")}
REACH_ONLY = {"ce_enabled": False, "reach_enabled": True}
CE_REACH = {"ce_enabled": True, "reach_enabled": True}
ALL5 = {"ce_enabled": True, "h2_enabled": True, "h3_enabled": True, "odst_enabled": True, "reach_enabled": True}
RANDOM_FINALS = {f"{g}_final_mission": "random_choice" for g in ("ce", "h2", "h3", "odst", "reach")}
ONE = {"goal_mode": "one_final"}

# ADR-007 d1, hand-frozen: released ids never move. B = 600000 + 1000*n (MCC order; n=1 Noble Actual, 11 Credits and 12 Lone Wolf have none:
# QUESTIONS #22 A). Access item and Complete location share B.
FROZEN_MISSIONS = {
    "Winter Contingency": 602000, "ONI Sword Base": 603000, "Nightfall": 604000, "Tip of the Spear": 605000, "Long Night of Solace": 606000,
    "Exodus": 607000, "New Alexandria": 608000, "The Package": 609000, "The Pillar of Autumn (Reach)": 610000,
}
# chapter k = B + 10 + k, k from the frozen K_ORDER (tools/reach/build_missions.py); The Pillar of Autumn's k=3 (Shipbreaker, ct_wall) is a
# reserved gap (its scripts are never started), Long Night of Solace's duplicate ct_corvette_alt is one chapter (QUESTIONS #23)
FROZEN_CHAPTERS = {
    "Winter Contingency - NOBLE Team": 602011,
    "Winter Contingency - Rebels Don\u2019t Leave Plasma Burns...": 602012,
    "Winter Contingency - Skeleton Crew": 602013,
    "ONI Sword Base - The Best Defense...": 603011,
    "ONI Sword Base - Get the Hell Off My Lawn!": 603012,
    "ONI Sword Base - Minimum Safe Distance": 603013,
    "ONI Sword Base - Office of Naval Intelligence": 603014,
    "Nightfall - ...Too Quiet": 604011,
    "Nightfall - Let Sleeping Dogs Lie": 604012,
    "Nightfall - I'll Just Leave This Here...": 604013,
    "Tip of the Spear - Tempest Perimeter": 605011,
    "Tip of the Spear - Hand Over Fist": 605012,
    "Tip of the Spear - The Spire": 605013,
    "Long Night of Solace - First Floor: Aliens, Beaches, Secret Launch Stations": 606011,
    "Long Night of Solace - Operation: Upper Cut": 606012,
    "Long Night of Solace - And the Horse You Flew In On...": 606013,
    "Exodus - The Devil His Due": 607011,
    "Exodus - Too Close to the Sun": 607012,
    "Exodus - I Should Have Become a Watchmaker": 607013,
    "New Alexandria - Fly by Night": 608011,
    "New Alexandria - Last One Out... Turn Out the Lights": 608012,
    "The Package - Torch and Burn": 609011,
    "The Package - Latchkey": 609012,
    "The Package - This Cave is Not a Natural Formation": 609013,
    "The Pillar of Autumn (Reach) - Once More unto the Breach": 610011,
    "The Pillar of Autumn (Reach) - This Town Isn't Big Enough": 610012,
    "The Pillar of Autumn (Reach) - Keyes": 610014,
}


class TestFrozenIds(MCCTestBase):
    def test_literal_tables(self):
        self.assertEqual({k: v[2] for k, v in REACH_MISSIONS.items()}, FROZEN_MISSIONS)
        self.assertEqual({k: v[1] for k, v in REACH_CHAPTERS.items()}, FROZEN_CHAPTERS)
        self.assertEqual((len(REACH_MISSIONS), len(REACH_CHAPTERS)), (9, 27))
        for name, (n, _code, base) in REACH_MISSIONS.items():
            self.assertEqual(base, 600000 + 1000 * n)
            self.assertNotRegex(name, "Access|Skull|Complete")
        for name, (mission, loc_id) in REACH_CHAPTERS.items():
            self.assertTrue(name.startswith(mission + " - "))
            self.assertEqual(loc_id // 1000, REACH_MISSIONS[mission][2] // 1000)
        for gone in ("Noble Actual", "Credits", "Lone Wolf"):          # cutscene-class / always open: no ids (QUESTIONS #22 A)
            self.assertNotIn(f"{gone} Complete", self.world.location_name_to_id)
            self.assertNotIn(f"{gone} Access", self.world.item_name_to_id)

    def test_datapackage_ids(self):
        items, locs = self.world.item_name_to_id, self.world.location_name_to_id
        for name, base in FROZEN_MISSIONS.items():
            self.assertEqual((items[f"{name} Access"], locs[f"{name} Complete"]), (base, base))
        for name, loc_id in FROZEN_CHAPTERS.items():
            self.assertEqual(locs[name], loc_id)       # always in the data package, whatever the options

    def test_no_collision_with_any_block(self):
        items, locs = self.world.item_name_to_id, self.world.location_name_to_id
        self.assertEqual(len(set(items.values())), len(items))
        self.assertEqual(len(set(locs.values())), len(locs))
        mine = set(FROZEN_MISSIONS.values()) | set(FROZEN_CHAPTERS.values())
        self.assertEqual(len(mine), 9 + 27)
        self.assertTrue(all(600000 < i < 611000 for i in mine))
        # 8.REACH.SK3: the 14 any_mission skull-run ids (600101..600114) and the per-mission B + 100 + i ids belong to Reach too (test_reach_skulls pins them)
        mine |= {v for _i, v, _s in REACH_SKULL_RUNS.values()} | {b + 100 + i for b in FROZEN_MISSIONS.values() for i in range(1, 15)}
        others = [v for v in (*items.values(), *locs.values()) if v not in mine]
        self.assertFalse([v for v in others if 600000 <= v < 612000])

    def test_names_unique_across_games(self):
        flat = [n for names in NAMES.values() for n in names]
        self.assertEqual(len(flat), len(set(flat)))
        self.assertIn("The Pillar of Autumn", NAMES["CE"])           # why Reach's is "(Reach)"
        self.assertEqual(NAMES["REACH"][-1], "The Pillar of Autumn (Reach)")

    def test_registry_row_is_last(self):
        self.assertEqual([g.code for g in GAMES], ["CE", "H2", "H3", "ODST", "REACH"])
        self.assertTrue(GAMES[-1].experimental)

    def test_final_option_matches_mission_order(self):
        for name, value in ReachFinalMission.options.items():
            if name != "random_choice":
                self.assertEqual(REACH_NAMES[value - 2].lower().replace(" (reach)", "").replace(" ", "_"), name)
        self.assertEqual(ReachFinalMission.options["random_choice"], 13)
        self.assertEqual(ReachFinalMission.default, ReachFinalMission.options["the_pillar_of_autumn"])


class TestReachOnlyDefaults(Common, MCCTestBase):
    options = {**REACH_ONLY, "skullsanity": "all", "kill_milestone_interval": 25, "effect_items": True}

    def test_content(self):
        pillar = "The Pillar of Autumn (Reach)"
        self.assertEqual(set(self.locs()), {f"{m} Complete" for m in REACH_NAMES if m != pillar}
                         | {c for c, (m, _) in REACH_CHAPTERS.items()}      # the final's chapters stay, like H3
                         | set(REACH_SKULL_RUNS)                                 # reach_skull_run_checks defaults to any_mission (QUESTIONS #30)
                         | set(reach_expected(25, 80)))                          # kill milestones (8.REACH.K, interval 25, default max percent 80); no species / infection
        self.assertEqual({r.name for r in self.multiworld.get_regions(self.player)}, {"Menu", *REACH_NAMES})
        for n in self.pool():
            self.assertTrue(n == "filler" or n.endswith(" Access") or n in REACH_EFFECTS, n)   # no Reach skulls (kill milestones are locations, not items); effects only the Reach ones
        want = {f"{m} Access" for m in REACH_NAMES if m not in (pillar, self.world.starting_mission)}
        self.assertEqual({n for n in self.pool() if n != "filler" and n not in REACH_EFFECTS}, want)
        self.assertTrue([n for n in self.pool() if n in REACH_EFFECTS])      # effect_items is on: the filler became Reach-capable effects (8.REACH.FX)

    def test_slot_data(self):
        slot = self.world.fill_slot_data()
        self.assertEqual((slot["ce_enabled"], slot["h2_enabled"], slot["reach_enabled"]), (0, 0, 1))
        self.assertEqual(slot["reach_final_mission"], "The Pillar of Autumn (Reach)")
        self.assertEqual((slot["final_mission"], slot["effect_items"], slot["skullsanity"]), ("", 1, 0))   # effect_items 1: Reach has effect cells since 8.REACH.FX
        self.assertFalse([k for k in slot if k.startswith(("h3", "odst"))])
        self.assertIn(self.world.starting_mission, REACH_NAMES[:-1])

    def test_access_items_progression(self):
        for m in REACH_NAMES:
            self.assertEqual(self.world.create_item(f"{m} Access").classification, ItemClassification.progression)

    def test_goal_needs_every_other_access(self):
        access = [i for i in self.multiworld.itempool if i.name.endswith(" Access")]
        self.assertFalse(self.multiworld.has_beaten_game(CollectionState(self.multiworld)))
        for skip in access:
            st = CollectionState(self.multiworld)
            for i in access:
                if i is not skip:
                    st.collect(i, True)
            self.assertFalse(st.can_reach_region("The Pillar of Autumn (Reach)", self.player), skip.name)
        st = CollectionState(self.multiworld)
        for i in access:
            st.collect(i, True)
        self.assertTrue(self.multiworld.has_beaten_game(st))


class TestGenerationMatrix(unittest.TestCase):
    def check(self, mw, seed):
        w = mw.worlds[1]
        self.assertFalse([l for l in mw.get_locations(1) if l.item is None], seed)
        self.assertTrue(mw.has_beaten_game(mw.get_all_state()), seed)
        self.assertTrue(mw.can_beat_game(CollectionState(mw)), seed)
        return w

    def test_reach_only_many_seeds(self):
        finals, starts = set(), set()
        for seed in range(1, 31):
            for access in ("full", "minimal"):
                mw = gen({**REACH_ONLY, "reach_final_mission": "random_choice" if seed % 2 else "the_pillar_of_autumn",
                          "accessibility": access}, seed)
                w = self.check(mw, seed)
                finals.add(w.reach_final_mission)
                starts.add(w.starting_mission)
                self.assertIn(w.reach_final_mission, REACH_NAMES)
                self.assertIn(w.starting_mission, [m for m in REACH_NAMES if m != w.reach_final_mission])
                if access == "full":
                    self.assertEqual(playthrough_reaches_all(mw), (True, True), seed)
        self.assertGreater(len(finals), 4)
        self.assertGreater(len(starts), 4)

    def test_each_fixed_final(self):
        for value in range(2, 11):
            mw = gen({**REACH_ONLY, "reach_final_mission": value, "accessibility": "full"}, value)
            final = REACH_NAMES[value - 2]
            self.assertEqual(mw.worlds[1].reach_final_mission, final)
            names = {l.name for l in mw.get_locations(1)}
            self.assertNotIn(f"{final} Complete", names)
            self.assertTrue({c for c, (m, _) in REACH_CHAPTERS.items() if m == final} <= names)
            self.check(mw, value)
            self.assertEqual(playthrough_reaches_all(mw), (True, True), final)

    def test_with_other_games(self):
        starts = set()
        for seed in range(1, 31):
            for access in ("full", "minimal"):
                games = (CE_REACH, {**ALL5, "ce_enabled": False}, ALL5)[seed % 3]
                mw = gen({**games, **RANDOM_FINALS, "skullsanity": ("off", "all")[seed % 2], "effect_items": bool(seed % 2),
                          "accessibility": access}, seed)
                w = self.check(mw, seed)
                self.assertTrue(w.reach_final_mission)
                starts.add(next(g for g, names in NAMES.items() if w.starting_mission in names))
                if access == "full":
                    self.assertEqual(playthrough_reaches_all(mw), (True, True), seed)
                slot = w.fill_slot_data()
                # effects are on only when EVERY enabled game has a cell (ADR-006 4): CE + Reach does, the mixes with Halo 3 / ODST do not
                # derived from the enabled games, not from the seed arithmetic: no Halo 3 / ODST in the mix
                every_game_has_cells = not (games.get("h3_enabled") or games.get("odst_enabled"))
                self.assertEqual((slot["reach_enabled"], slot["effect_items"]), (1, int(bool(seed % 2) and every_game_has_cells)))
        self.assertEqual(starts, set(NAMES))


class TestOneFinalFiveGames(unittest.TestCase):
    def test_draw(self):
        goal_games = set()
        for seed in range(1, 81):
            mw = gen({**ALL5, **ONE, **RANDOM_FINALS}, seed)
            w = mw.worlds[1]
            goal_games.add(w.goal_game)
            with self.subTest(seed=seed, goal=w.goal_game):
                goal = w.finals[w.goal_game]
                self.assertIn(goal, NAMES[w.goal_game])
                for code in NAMES:
                    if code != w.goal_game:
                        self.assertEqual((w.finals[code], w.pools[code]), ("", NAMES[code]))
                allnames = {l.name for l in mw.get_locations(1)}
                pool = [i.name for i in mw.itempool] + [i.name for i in mw.precollected_items[1]]
                self.assertNotIn(f"{goal} Complete", allnames)
                for m in REACH_NAMES:
                    if m != goal:
                        self.assertIn(f"{m} Complete", allnames, m)
                        self.assertIn(f"{m} Access", pool, m)
                slot = w.fill_slot_data()
                self.assertEqual(slot["goal_game"], w.goal_game)
                self.assertEqual(slot["reach_final_mission"], goal if w.goal_game == "REACH" else "")
                self.assertTrue(mw.can_beat_game(CollectionState(mw)))
                self.assertEqual(playthrough_reaches_all(mw), (True, True))
        self.assertEqual(goal_games, {"CE", "H2", "H3", "ODST", "REACH"})

    def test_single_game_draws_nothing(self):
        a = gen(REACH_ONLY, 5, fill=False).worlds[1]
        b = gen({**REACH_ONLY, **ONE}, 5, fill=False).worlds[1]
        self.assertEqual((a.goal_game, b.goal_game), ("", "REACH"))
        self.assertEqual((a.starting_mission, a.reach_final_mission), (b.starting_mission, b.reach_final_mission))


class TestGate(unittest.TestCase):
    def test_needs_the_env(self):
        saved = os.environ.pop(EXPERIMENTAL_ENV, None)
        try:
            with self.assertRaises(OptionError) as cm:
                gen(REACH_ONLY, 1, fill=False)
            self.assertIn("Reach has mission locking, completion and chapter checks, skull items, skull-run checks and DeathLink, but it is not playtested yet", str(cm.exception))
            gen({}, 1, fill=False)
        finally:
            if saved is not None:
                os.environ[EXPERIMENTAL_ENV] = saved

    def test_client_version_only_with_reach(self):
        """8.REACH.B: a seed that plays Reach needs launcher 1.2.15 (REACH_* lines, goal counts the Reach final); every other seed keeps its rule."""
        from ..generate_early import REACH_CLIENT_VERSION
        self.assertEqual(REACH_CLIENT_VERSION, (1, 2, 15))
        off = {**REACH_ONLY, "reach_skull_run_checks": "off"}   # the default has skull-run checks on, which need 1.2.16 (test_reach_skulls)
        self.assertEqual(gen(off, 1, fill=False).worlds[1].required_client_version, REACH_CLIENT_VERSION)
        self.assertEqual(gen({**off, "death_link": True}, 1, fill=False).worlds[1].required_client_version, REACH_CLIENT_VERSION)
        for opts in ({}, {"h3_enabled": True}, {"odst_enabled": True}, {"h2_enabled": True, "death_link": True}):
            self.assertLess(gen(opts, 1, fill=False).worlds[1].required_client_version, REACH_CLIENT_VERSION, opts)

    def test_no_reach_in_older_seeds(self):
        for opts in ({}, {"h2_enabled": True}, {"h3_enabled": True}, {"odst_enabled": True}):
            mw = gen(opts, 3, fill=False)
            w = mw.worlds[1]
            self.assertFalse([k for k in w.fill_slot_data() if k.startswith("reach")])
            self.assertEqual((w.reach_final_mission, w.reach_missions), ("", []))
            self.assertFalse([l for l in mw.get_locations(1) if l.name in REACH_CHAPTERS or l.address and 600000 < l.address < 612000])
