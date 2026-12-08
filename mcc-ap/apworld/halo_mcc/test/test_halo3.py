"""Halo 3 in the apworld (ADR-007, step 8.H3.B1): frozen ids, no collision with any other block, H3-only / CE+H3 / CE+H2+H3
generation (fill, beatable, accessibility full and minimal, several seeds), goal_mode with three games, slot_data keys, the
HALOAP_EXPERIMENTAL gate, the data package only grows (test_ce_regression / test_h2_regression cover the other games)."""
import os
import unittest

from BaseClasses import CollectionState, ItemClassification
from Options import OptionError

from .bases import MCCTestBase
from .test_halo2 import gen, Common
from ..data.halo3_location_data import H3_CHAPTERS, H3_MISSIONS
from ..data.levels import LEVEL_DATA
from ..mcc_options import EXPERIMENTAL_ENV, H3FinalMission

H3_NAMES = list(H3_MISSIONS)
CE_NAMES = [n for n, d in LEVEL_DATA.items() if d.game == "CE"]
H2_NAMES = [n for n, d in LEVEL_DATA.items() if d.game == "H2"]
H3_ONLY = {"ce_enabled": False, "h3_enabled": True}
CE_H3 = {"ce_enabled": True, "h3_enabled": True}
ALL3 = {"ce_enabled": True, "h2_enabled": True, "h3_enabled": True}
ONE = {"goal_mode": "one_final"}

# ADR-007 d1, hand-frozen: released ids never move. mission -> Access item / Complete location id (B = 300000 + 1000*n)
FROZEN_MISSIONS = {
    "Sierra 117": 302000, "Crows Nest": 303000, "Tsavo Highway": 304000, "The Storm": 305000, "Floodgate": 306000,
    "The Ark": 307000, "The Covenant": 308000, "Cortana": 309000, "Halo (Halo 3)": 310000,
}
# chapter location name -> id (B + 10 + k, k in title order, frozen by K_ORDER in tools/h3/build_missions.py)
FROZEN_CHAPTERS = {
    "Sierra 117 - Walk It Off": 302011, "Sierra 117 - Charlie Foxtrot": 302012, "Sierra 117 - Quid Pro Quo": 302013,
    "Crows Nest - Know Your Role...": 303011, "Crows Nest - Gift with Purchase": 303012,
    "Crows Nest - Last One Out, Get the Lights": 303013,
    "Tsavo Highway - Full Contact Safari": 304011, "Tsavo Highway - The Broken Path": 304012,
    "The Storm - Ghost Town": 305011, "The Storm - Judgment": 305012,
    "Floodgate - It Followed Me Home": 306011, "Floodgate - Shadow of Intent": 306012,
    "Floodgate - Infinite Devil Machine": 306013,
    "The Ark - Installation 00": 307011, "The Ark - Forward Unto Dawn": 307012, "The Ark - Real Men Don't Read Maps": 307013,
    "The Covenant - Trident": 308011, "The Covenant - If You Want it Done Right...": 308012,
    "The Covenant - Journey's End": 308013, "The Covenant - Revelation": 308014,
    "Cortana - Rampant": 309011, "Cortana - Nor Hell a Fury...": 309012,
    "Halo (Halo 3) - Full Circle": 310011, "Halo (Halo 3) - The Way the World Ends": 310012,
}


def playthrough_reaches_all(mw):
    """Sphere sweep from the start with the items fill really placed: every location must come into reach (accessibility full)."""
    state = CollectionState(mw)
    pending = [l for l in mw.get_locations(1)]
    progress = True
    while progress:
        progress = False
        for loc in list(pending):
            if loc.can_reach(state):
                pending.remove(loc)
                if loc.item:
                    state.collect(loc.item, True, loc)
                progress = True
    return not pending, mw.has_beaten_game(state)


class TestFrozenIds(MCCTestBase):
    def test_literal_tables(self):
        self.assertEqual({k: v[2] for k, v in H3_MISSIONS.items()}, FROZEN_MISSIONS)
        self.assertEqual({k: v[1] for k, v in H3_CHAPTERS.items()}, FROZEN_CHAPTERS)
        self.assertEqual(len(H3_MISSIONS), 9)
        self.assertEqual(len(H3_CHAPTERS), 24)
        for name, (n, _code, base) in H3_MISSIONS.items():
            self.assertEqual(base, 300000 + 1000 * n)
            self.assertNotRegex(name, "Access|Skull|Complete")
        self.assertEqual(H3_NAMES[-1], "Halo (Halo 3)")          # D2
        self.assertNotIn("Arrival Complete", self.world.location_name_to_id)      # D1: cutscene-class, no id
        self.assertNotIn("Epilogue Access", self.world.item_name_to_id)

    def test_datapackage_ids(self):
        items, locs = self.world.item_name_to_id, self.world.location_name_to_id
        for name, base in FROZEN_MISSIONS.items():
            self.assertEqual(items[f"{name} Access"], base)
            self.assertEqual(locs[f"{name} Complete"], base)
        for name, loc_id in FROZEN_CHAPTERS.items():
            self.assertEqual(locs[name], loc_id)

    def test_no_collision_with_any_block(self):
        items, locs = self.world.item_name_to_id, self.world.location_name_to_id
        self.assertEqual(len(set(items.values())), len(items))
        self.assertEqual(len(set(locs.values())), len(locs))
        h3_items = {v for k, v in items.items() if k[:-7] in FROZEN_MISSIONS and k.endswith(" Access")}
        h3_locs = {v for k, v in locs.items() if k in FROZEN_CHAPTERS or k[:-9] in FROZEN_MISSIONS and k.endswith(" Complete")}
        self.assertEqual((len(h3_items), len(h3_locs)), (9, 9 + 24))
        self.assertTrue(all(300000 < i < 312000 for i in h3_items | h3_locs))
        self.assertFalse(h3_items & {v for k, v in items.items() if v not in h3_items})
        self.assertFalse(h3_locs & {v for k, v in locs.items() if v not in h3_locs})
        # the blocks H3 must stay out of: CE 1xxxxx, H2 2xxxxx, skulls 9xxxx, effects 8xxxx, kills >= 1e9
        others = [v for k, v in {**items, **locs}.items() if v not in h3_items | h3_locs]
        self.assertFalse([v for v in others if 300000 <= v < 312000])

    def test_final_option_matches_mission_order(self):
        for name, value in H3FinalMission.options.items():
            if name != "random_choice":
                self.assertEqual(H3_NAMES[value - 2].lower().replace(" (halo 3)", "").replace(" ", "_"), name)
        self.assertEqual(H3FinalMission.options["random_choice"], 12)        # m4: 11 would be the Epilogue
        self.assertEqual(H3FinalMission.default, H3FinalMission.options["halo"])


class TestH3Only(Common, MCCTestBase):
    options = {**H3_ONLY, "skullsanity": "all", "kill_milestone_interval": 25, "effect_items": True}

    def test_only_h3_content(self):
        # 8.H3.K: kill milestones (kill_milestone_interval 25 above) are Halo 3's own now; everything else is as before
        all_locs = self.locs()
        kills = {n for n in all_locs if n.endswith((" Kill", " Kills"))}
        self.assertTrue(kills and all(n.rsplit(" - ", 1)[0] in H3_NAMES for n in kills))
        locs = {n: l for n, l in all_locs.items() if n not in kills}
        want = {f"{m} Complete" for m in H3_NAMES if m != "Halo (Halo 3)"} | set(H3_CHAPTERS)
        self.assertEqual(set(locs), want)                       # 8 Complete + 24 chapters = 32
        self.assertEqual(len(locs), 32)
        self.assertEqual({r.name for r in self.multiworld.get_regions(self.player)}, {"Menu", *H3_NAMES})
        for n in self.pool():
            self.assertTrue(n == "filler" or n.endswith(" Access"), n)         # effects: filler only with H3 (ADR-006)
        want_access = {f"{m} Access" for m in H3_NAMES if m not in ("Halo (Halo 3)", self.world.starting_mission)}
        self.assertEqual({n for n in self.pool() if n != "filler"}, want_access)

    def test_slot_data(self):
        slot = self.world.fill_slot_data()
        self.assertEqual((slot["ce_enabled"], slot["h2_enabled"], slot["h3_enabled"]), (0, 0, 1))
        self.assertEqual((slot["final_mission"], slot["h2_final_mission"], slot["h3_final_mission"]), ("", "", "Halo (Halo 3)"))
        self.assertEqual((slot["effect_items"], slot["skullsanity"]), (0, 0))
        self.assertEqual(self.world.h3_final_mission, "Halo (Halo 3)")
        self.assertIn(self.world.starting_mission, H3_NAMES[:-1])

    def test_chapters_in_their_missions(self):
        for name, (mission, loc_id) in H3_CHAPTERS.items():
            loc = self.locs()[name]
            self.assertEqual((loc.parent_region.name, loc.address), (mission, loc_id))

    def test_access_items_progression(self):
        for m in H3_NAMES:
            self.assertEqual(self.world.create_item(f"{m} Access").classification, ItemClassification.progression)

    def test_goal_needs_every_other_access(self):
        final = "Halo (Halo 3)"
        access = [i for i in self.multiworld.itempool if i.name.endswith(" Access")]
        self.assertFalse(self.multiworld.has_beaten_game(CollectionState(self.multiworld)))
        for skip in access:
            st = CollectionState(self.multiworld)
            for i in access:
                if i is not skip:
                    st.collect(i, True)
            self.assertFalse(st.can_reach_region(final, self.player), skip.name)
        st = CollectionState(self.multiworld)
        for i in access:
            st.collect(i, True)
        self.assertTrue(self.multiworld.has_beaten_game(st))


class TestGenerationMatrix(unittest.TestCase):
    def check(self, mw, seed):
        w = mw.worlds[1]
        self.assertFalse([l for l in mw.get_locations(1) if l.item is None], seed)
        self.assertTrue(mw.has_beaten_game(mw.get_all_state()), seed)
        self.assertTrue(mw.can_beat_game(CollectionState(mw)), seed)       # with the items fill really placed
        return w

    def test_h3_only_many_seeds(self):
        finals = set()
        for seed in range(1, 31):
            for access in ("full", "minimal"):
                opts = {**H3_ONLY, "h3_final_mission": "random_choice" if seed % 2 else "halo", "accessibility": access}
                mw = gen(opts, seed)
                w = self.check(mw, seed)
                finals.add(w.h3_final_mission)
                self.assertIn(w.h3_final_mission, H3_NAMES)
                self.assertIn(w.starting_mission, [m for m in H3_NAMES if m != w.h3_final_mission])
                self.assertEqual((w.final_mission, w.h2_final_mission), ("", ""))
                if access == "full":
                    self.assertEqual(playthrough_reaches_all(mw), (True, True), seed)
        self.assertGreater(len(finals), 4)

    def test_each_fixed_final(self):
        for value in range(2, 11):
            mw = gen({**H3_ONLY, "h3_final_mission": value}, value)
            self.assertEqual(mw.worlds[1].h3_final_mission, H3_NAMES[value - 2])
            self.assertNotIn(f"{H3_NAMES[value - 2]} Complete", {l.name for l in mw.get_locations(1)})
            self.check(mw, value)

    def test_ce_plus_h3(self):
        starts = set()
        for seed in range(1, 31):
            for access in ("full", "minimal"):
                mw = gen({**CE_H3, "ce_final_mission": "random_choice", "h3_final_mission": "random_choice",
                          "skullsanity": ("off", "non_scoring", "all", "inverted")[seed % 4], "accessibility": access}, seed)
                w = self.check(mw, seed)
                self.assertIn(w.final_mission, CE_NAMES)
                self.assertIn(w.h3_final_mission, H3_NAMES)
                self.assertIn(w.starting_mission,
                              [m for m in CE_NAMES + H3_NAMES if m not in (w.final_mission, w.h3_final_mission)])
                starts.add(w.starting_mission in H3_NAMES)
                if access == "full":
                    self.assertEqual(playthrough_reaches_all(mw), (True, True), seed)
        self.assertEqual(starts, {True, False})

    def test_all_three_games(self):
        starts = set()
        for seed in range(1, 31):
            for access in ("full", "minimal"):
                mw = gen({**ALL3, "ce_final_mission": "random_choice", "h2_final_mission": "random_choice",
                          "h3_final_mission": "random_choice", "h2_skullsanity": ("off", "all")[seed % 2],
                          "kill_milestone_interval": 25 if seed % 3 == 0 else 0, "effect_items": bool(seed % 2),
                          "accessibility": access}, seed)
                w = self.check(mw, seed)
                finals = (w.final_mission, w.h2_final_mission, w.h3_final_mission)
                self.assertTrue(all(finals))
                starts.add(next(g for g, names in (("CE", CE_NAMES), ("H2", H2_NAMES), ("H3", H3_NAMES))
                                if w.starting_mission in names))
                if access == "full":
                    self.assertEqual(playthrough_reaches_all(mw), (True, True), seed)
                slot = w.fill_slot_data()
                self.assertEqual((slot["ce_enabled"], slot["h2_enabled"], slot["h3_enabled"]), (1, 1, 1))
                self.assertEqual(slot["h3_final_mission"], w.h3_final_mission)
                self.assertEqual(slot["effect_items"], 0)          # H3 has no effect cells yet: every slot dropped
        self.assertEqual(starts, {"CE", "H2", "H3"})


class TestThreeGameGoal(MCCTestBase):
    options = dict(ALL3)

    def test_each_game_has_its_own_final(self):
        w = self.world
        self.assertEqual((w.final_mission, w.h2_final_mission, w.h3_final_mission),
                         ("The Maw", "The Great Journey", "Halo (Halo 3)"))
        self.assertEqual(w.pools["H3"], H3_NAMES[:-1])
        self.assertEqual(w.enabled_games(), ["CE", "H2", "H3"])

    def test_goal_needs_all_three_finals(self):
        mw = self.multiworld
        access = [i for i in mw.itempool if i.name.endswith(" Access")]
        by_game = {g: [i for i in access if i.name[:-7] in names] for g, names in
                   (("CE", CE_NAMES), ("H2", H2_NAMES), ("H3", H3_NAMES))}
        for missing in by_game:
            st = CollectionState(mw)
            for g, items in by_game.items():
                if g != missing:
                    for i in items:
                        st.collect(i, True)
            self.assertFalse(mw.has_beaten_game(st), missing)
        st = CollectionState(mw)
        for items in by_game.values():
            for i in items:
                st.collect(i, True)
        self.assertTrue(mw.has_beaten_game(st))


class TestOneFinalThreeGames(unittest.TestCase):
    def test_draw_over_three_games(self):
        goal_games = set()
        for seed in range(1, 61):
            mw = gen({**ALL3, **ONE, "ce_final_mission": "random_choice", "h2_final_mission": "random_choice",
                      "h3_final_mission": "random_choice"}, seed)
            w = mw.worlds[1]
            goal_games.add(w.goal_game)
            names = {"CE": CE_NAMES, "H2": H2_NAMES, "H3": H3_NAMES}
            with self.subTest(seed=seed, goal=w.goal_game):
                goal = w.finals[w.goal_game]
                self.assertIn(goal, names[w.goal_game])
                for code in names:
                    if code != w.goal_game:
                        self.assertEqual((w.finals[code], w.pools[code]), ("", names[code]))
                allnames = {l.name for l in mw.get_locations(1)}
                pool = [i.name for i in mw.itempool] + [i.name for i in mw.precollected_items[1]]
                self.assertNotIn(f"{goal} Complete", allnames)
                for m in CE_NAMES + H2_NAMES + H3_NAMES:
                    if m != goal:
                        self.assertIn(f"{m} Complete", allnames, m)
                        self.assertIn(f"{m} Access", pool, m)
                slot = w.fill_slot_data()
                self.assertEqual((slot["goal_mode"], slot["goal_game"]), (1, w.goal_game))
                self.assertEqual(slot["h3_final_mission"], goal if w.goal_game == "H3" else "")
                self.assertTrue(mw.can_beat_game(CollectionState(mw)))
                self.assertEqual(playthrough_reaches_all(mw), (True, True))
        self.assertEqual(goal_games, {"CE", "H2", "H3"})

    def test_single_game_draws_nothing(self):
        a = gen(H3_ONLY, 5, fill=False).worlds[1]
        b = gen({**H3_ONLY, **ONE}, 5, fill=False).worlds[1]
        self.assertEqual((a.goal_game, b.goal_game), ("", "H3"))
        self.assertEqual((a.starting_mission, a.h3_final_mission), (b.starting_mission, b.h3_final_mission))


class TestExperimentalGate(unittest.TestCase):
    def test_h3_needs_the_env(self):
        saved = os.environ.pop(EXPERIMENTAL_ENV, None)
        try:
            with self.assertRaises(OptionError):
                gen(H3_ONLY, 1, fill=False)
            gen({}, 1, fill=False)                              # CE-only is unaffected
        finally:
            if saved is not None:
                os.environ[EXPERIMENTAL_ENV] = saved


class TestH3Off(unittest.TestCase):
    def test_no_h3_in_older_seeds(self):
        for opts in ({}, {"h2_enabled": True}):
            mw = gen(opts, 3, fill=False)
            w = mw.worlds[1]
            slot = w.fill_slot_data()
            self.assertNotIn("h3_enabled", slot)
            self.assertNotIn("h3_final_mission", slot)
            self.assertEqual((w.h3_final_mission, w.h3_missions), ("", []))
            self.assertFalse([l for l in mw.get_locations(1) if l.name in H3_CHAPTERS or "Halo (Halo 3)" in l.name])
