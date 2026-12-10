"""Halo 3: ODST in the apworld (ADR-007, step 8.ODST.A): frozen ids, no collision with any block, ODST-only / with CE, H2, H3 generation
(fill, beatable, accessibility full and minimal, several seeds), hub-and-spoke logic (QUESTIONS #19 = C: no hub Complete), beacon and audio-log
options (QUESTIONS #14), goal_mode with four games, slot_data keys only with ODST on, the HALOAP_EXPERIMENTAL gate."""
import os
import unittest

from BaseClasses import CollectionState, ItemClassification
from Options import OptionError

from .bases import MCCTestBase
from .test_halo2 import gen, Common
from .test_halo3 import playthrough_reaches_all
from ..data.halo3odst_location_data import (ODST_AUDIO_LOGS, ODST_BEACONS, ODST_CHAPTERS, ODST_MISSIONS,
                                              ODST_NO_COMPLETE)
from ..data.levels import LEVEL_DATA
from ..games import ODST_FLASHBACKS, ODST_HUB
from ..mcc_options import EXPERIMENTAL_ENV, OdstFinalMission

ODST_NAMES = list(ODST_MISSIONS)
NAMES = {g: [n for n, d in LEVEL_DATA.items() if d.game == g] for g in ("CE", "H2", "H3", "ODST")}
ODST_ONLY = {"ce_enabled": False, "odst_enabled": True}
CE_ODST = {"ce_enabled": True, "odst_enabled": True}
ALL4 = {"ce_enabled": True, "h2_enabled": True, "h3_enabled": True, "odst_enabled": True}
EXTRAS = {"odst_beacon_checks": True, "odst_audio_log_checks": True}
ONE = {"goal_mode": "one_final"}

# ADR-007 d1, hand-frozen: released ids never move. B = 500000 + 1000*n (MCC order; n=1 Prepare to Drop and n=11 Epilogue have none)
# Access item ids; the hub's 502000 is ALSO a reserved location-id gap (Q19 = C: no hub Complete location, never reused)
FROZEN_MISSIONS = {
    "Mombasa Streets": 502000, "Tayari Plaza": 503000, "Uplift Reserve": 504000, "Kizingo Boulevard": 505000, "ONI Alpha Site": 506000,
    "NMPD HQ": 507000, "Kikowani Station": 508000, "Data Hive": 509000, "Coastal Highway": 510000,
}
# beacon k = hub + 800 + k (hub order); audio log j of hub scene i = hub + 800 + 10*i + j; Data Hive log j = B + 810 + j
FROZEN_BEACONS = {f"Mombasa Streets - Beacon ({n})": 502800 + k for k, n in enumerate(
    ["Tayari Plaza", "Uplift Reserve", "Kizingo Boulevard", "ONI Alpha Site", "NMPD HQ", "Kikowani Station"], 1)}
FROZEN_LOGS = {f"Mombasa Streets - Audio Log ({n} {j})": 502800 + 10 * i + j
               for i, (n, count) in enumerate([("Uplift Reserve", 6), ("Kizingo Boulevard", 6), ("ONI Alpha Site", 6),
                                               ("NMPD HQ", 6), ("Kikowani Station", 5)], 1) for j in range(1, count + 1)}
FROZEN_LOGS["Data Hive - Audio Log 1"] = 509811


class TestFrozenIds(MCCTestBase):
    def test_literal_tables(self):
        self.assertEqual({k: v[2] for k, v in ODST_MISSIONS.items()}, FROZEN_MISSIONS)
        self.assertEqual({k: v[1] for k, v in ODST_BEACONS.items()}, FROZEN_BEACONS)
        self.assertEqual({k: v[1] for k, v in ODST_AUDIO_LOGS.items()}, FROZEN_LOGS)
        self.assertEqual((len(FROZEN_BEACONS), len(FROZEN_LOGS), len(ODST_CHAPTERS)), (6, 30, 0))
        for name, (n, _code, base) in ODST_MISSIONS.items():
            self.assertEqual(base, 500000 + 1000 * n)
            self.assertNotRegex(name, "Access|Skull|Complete")
        self.assertNotIn("Prepare to Drop Complete", self.world.location_name_to_id)      # cutscene-class, no id
        self.assertNotIn("Epilogue Access", self.world.item_name_to_id)
        self.assertEqual((ODST_HUB, len(ODST_FLASHBACKS)), ("Mombasa Streets", 6))
        self.assertEqual(ODST_NO_COMPLETE, {"Mombasa Streets": ("Mombasa Streets", 502000)})

    def test_datapackage_ids(self):
        items, locs = self.world.item_name_to_id, self.world.location_name_to_id
        for name, base in FROZEN_MISSIONS.items():
            self.assertEqual(items[f"{name} Access"], base)
            if name == ODST_HUB:
                self.assertNotIn(f"{name} Complete", locs)      # Q19 = C; id 502000 is a reserved gap
                self.assertNotIn(base, locs.values())
            else:
                self.assertEqual(locs[f"{name} Complete"], base)
        for name, loc_id in {**FROZEN_BEACONS, **FROZEN_LOGS}.items():
            self.assertEqual(locs[name], loc_id)       # always in the data package, whatever the options

    def test_no_collision_with_any_block(self):
        items, locs = self.world.item_name_to_id, self.world.location_name_to_id
        self.assertEqual(len(set(items.values())), len(items))
        self.assertEqual(len(set(locs.values())), len(locs))
        mine = set(FROZEN_MISSIONS.values()) | set(FROZEN_BEACONS.values()) | set(FROZEN_LOGS.values())
        self.assertEqual(len(mine), 9 + 6 + 30)       # 9 Access ids (8 are also Complete ids; the hub's is a gap)
        self.assertTrue(all(500000 < i < 512000 for i in mine))
        others = [v for k, v in {**items, **locs}.items() if v not in mine]
        self.assertFalse([v for v in others if 500000 <= v < 512000])
        self.assertEqual(len({n for n in {**items, **locs} if n.startswith("Mombasa")} & {n for n in items}), 1)

    def test_names_unique_across_games(self):
        flat = [n for names in NAMES.values() for n in names]
        self.assertEqual(len(flat), len(set(flat)))

    def test_final_option_matches_mission_order(self):
        for name, value in OdstFinalMission.options.items():
            if name != "random_choice":
                self.assertEqual(ODST_NAMES[value - 2].lower().replace(" ", "_"), name)
        self.assertEqual(OdstFinalMission.options["random_choice"], 12)
        self.assertEqual(OdstFinalMission.default, OdstFinalMission.options["coastal_highway"])


class Without:
    def without(self, name):
        """A state holding every Access item except `name` (the precollected starting mission is removed if it is that one)."""
        st = CollectionState(self.multiworld)
        for m in ODST_NAMES:
            item = self.world.create_item(f"{m} Access")
            if m == name:
                if m == self.world.starting_mission:
                    st.remove(item)
            else:
                st.collect(item, True)
        return st


class TestOdstOnlyDefaults(Without, Common, MCCTestBase):
    options = {**ODST_ONLY, "skullsanity": "all", "kill_milestone_interval": 25, "effect_items": True}

    def test_content(self):
        self.assertEqual(set(self.locs()), {f"{m} Complete" for m in ODST_NAMES if m not in ("Coastal Highway", ODST_HUB)})   # beacons/logs off; 8 pool - final = 7
        self.assertEqual({r.name for r in self.multiworld.get_regions(self.player)}, {"Menu", *ODST_NAMES})
        for n in self.pool():
            self.assertTrue(n == "filler" or n.endswith(" Access"), n)      # no ODST effect cells: filler only
        want = {f"{m} Access" for m in ODST_NAMES if m not in ("Coastal Highway", self.world.starting_mission)}
        self.assertEqual({n for n in self.pool() if n != "filler"}, want)

    def test_slot_data(self):
        slot = self.world.fill_slot_data()
        self.assertEqual((slot["ce_enabled"], slot["h2_enabled"], slot["odst_enabled"]), (0, 0, 1))
        self.assertNotIn("h3_enabled", slot)
        self.assertEqual((slot["odst_final_mission"], slot["odst_beacon_checks"], slot["odst_audio_log_checks"]),
                         ("Coastal Highway", 0, 0))
        self.assertEqual((slot["final_mission"], slot["effect_items"], slot["skullsanity"]), ("", 0, 0))
        self.assertNotEqual(self.world.starting_mission, ODST_HUB)
        self.assertIn(self.world.starting_mission, ODST_NAMES[:-1])

    def test_access_items_progression(self):
        for m in ODST_NAMES:
            self.assertEqual(self.world.create_item(f"{m} Access").classification, ItemClassification.progression)

    def test_goal_needs_every_other_access(self):
        access = [i for i in self.multiworld.itempool if i.name.endswith(" Access")]
        self.assertFalse(self.multiworld.has_beaten_game(CollectionState(self.multiworld)))
        for skip in access:
            st = CollectionState(self.multiworld)
            for i in access:
                if i is not skip:
                    st.collect(i, True)
            self.assertFalse(st.can_reach_region("Coastal Highway", self.player), skip.name)
        st = CollectionState(self.multiworld)
        for i in access:
            st.collect(i, True)
        self.assertTrue(self.multiworld.has_beaten_game(st))

    def test_hub_has_no_complete_location(self):                  # QUESTIONS #19 = C
        self.assertNotIn("Mombasa Streets Complete", self.locs())
        self.assertEqual(list(self.world.get_region(ODST_HUB).locations), [])      # beacons/logs are off
        self.assertEqual(len([n for n in self.world.location_name_to_id if n.endswith(" Complete") and n[:-9] in ODST_NAMES]), 8)


class TestOdstExtras(Without, Common, MCCTestBase):
    options = {**ODST_ONLY, **EXTRAS}

    def test_locations(self):
        locs = self.locs()
        self.assertEqual(set(locs) - {f"{m} Complete" for m in ODST_NAMES if m != ODST_HUB}, set(FROZEN_BEACONS) | set(FROZEN_LOGS))
        for name, loc_id in {**FROZEN_BEACONS, **FROZEN_LOGS}.items():
            want = "Data Hive" if name.startswith("Data Hive") else "Mombasa Streets"
            self.assertEqual((locs[name].parent_region.name, locs[name].address), (want, loc_id))
        self.assertEqual(self.world.fill_slot_data()["odst_beacon_checks"], 1)

    def test_logic(self):
        locs = self.locs()
        every = {m: self.world.create_item(f"{m} Access") for m in ODST_NAMES}
        for name in (*FROZEN_BEACONS, *(n for n in FROZEN_LOGS if n.startswith("Mombasa"))):
            flashback = name[name.index("(") + 1:].rstrip(")")
            flashback = flashback.rsplit(" ", 1)[0] if "Audio" in name else flashback
            self.assertIn(flashback, ODST_FLASHBACKS)
            st = self.without(flashback)
            self.assertFalse(locs[name].can_reach(st), name)
            st.collect(every[flashback], True)
            self.assertTrue(locs[name].can_reach(st), name)
        st = self.without("Data Hive")
        self.assertFalse(locs["Data Hive - Audio Log 1"].can_reach(st))
        st.collect(every["Data Hive"], True)
        self.assertTrue(locs["Data Hive - Audio Log 1"].can_reach(st))


class TestGenerationMatrix(unittest.TestCase):
    def check(self, mw, seed):
        w = mw.worlds[1]
        self.assertFalse([l for l in mw.get_locations(1) if l.item is None], seed)
        self.assertTrue(mw.has_beaten_game(mw.get_all_state()), seed)
        self.assertTrue(mw.can_beat_game(CollectionState(mw)), seed)
        return w

    def test_odst_only_many_seeds(self):
        finals, starts = set(), set()
        for seed in range(1, 31):
            for access in ("full", "minimal"):
                extras = {"odst_beacon_checks": bool(seed % 2), "odst_audio_log_checks": bool(seed % 3)}
                mw = gen({**ODST_ONLY, **extras, "odst_final_mission": "random_choice" if seed % 2 else "coastal_highway",
                          "accessibility": access}, seed)
                w = self.check(mw, seed)
                finals.add(w.odst_final_mission)
                starts.add(w.starting_mission)
                self.assertIn(w.odst_final_mission, ODST_NAMES)
                self.assertIn(w.starting_mission, [m for m in ODST_NAMES if m not in (w.odst_final_mission, ODST_HUB)])
                if access == "full":
                    self.assertEqual(playthrough_reaches_all(mw), (True, True), seed)
        self.assertGreater(len(finals), 4)
        self.assertNotIn(ODST_HUB, starts)

    def test_each_fixed_final_with_everything(self):
        for value in range(2, 11):
            mw = gen({**ODST_ONLY, **EXTRAS, "odst_final_mission": value, "accessibility": "full"}, value)
            final = ODST_NAMES[value - 2]
            self.assertEqual(mw.worlds[1].odst_final_mission, final)
            self.assertNotIn(f"{final} Complete", {l.name for l in mw.get_locations(1)})
            self.check(mw, value)
            self.assertEqual(playthrough_reaches_all(mw), (True, True), final)

    def test_with_other_games(self):
        starts = set()
        for seed in range(1, 31):
            for access in ("full", "minimal"):
                games = (CE_ODST, {**ALL4, "ce_enabled": False}, ALL4)[seed % 3]
                mw = gen({**games, **EXTRAS, "ce_final_mission": "random_choice", "h2_final_mission": "random_choice",
                          "h3_final_mission": "random_choice", "odst_final_mission": "random_choice",
                          "skullsanity": ("off", "all")[seed % 2], "effect_items": bool(seed % 2), "accessibility": access}, seed)
                w = self.check(mw, seed)
                self.assertTrue(w.odst_final_mission)
                self.assertNotEqual(w.starting_mission, ODST_HUB)
                starts.add(next(g for g, names in NAMES.items() if w.starting_mission in names))
                if access == "full":
                    self.assertEqual(playthrough_reaches_all(mw), (True, True), seed)
                slot = w.fill_slot_data()
                self.assertEqual((slot["odst_enabled"], slot["effect_items"]), (1, 0))
        self.assertEqual(starts, {"CE", "H2", "H3", "ODST"})


class TestOneFinalFourGames(unittest.TestCase):
    def test_draw(self):
        goal_games = set()
        for seed in range(1, 81):
            mw = gen({**ALL4, **ONE, **EXTRAS, "ce_final_mission": "random_choice", "h2_final_mission": "random_choice",
                      "h3_final_mission": "random_choice", "odst_final_mission": "random_choice"}, seed)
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
                self.assertNotIn("Mombasa Streets Complete", allnames)
                for m in (n for names in NAMES.values() for n in names):
                    if m != goal and m != ODST_HUB:
                        self.assertIn(f"{m} Complete", allnames, m)
                        self.assertIn(f"{m} Access", pool, m)
                slot = w.fill_slot_data()
                self.assertEqual(slot["goal_game"], w.goal_game)
                self.assertEqual(slot["odst_final_mission"], goal if w.goal_game == "ODST" else "")
                self.assertTrue(mw.can_beat_game(CollectionState(mw)))
                self.assertEqual(playthrough_reaches_all(mw), (True, True))
        self.assertEqual(goal_games, {"CE", "H2", "H3", "ODST"})

    def test_single_game_draws_nothing(self):
        a = gen(ODST_ONLY, 5, fill=False).worlds[1]
        b = gen({**ODST_ONLY, **ONE}, 5, fill=False).worlds[1]
        self.assertEqual((a.goal_game, b.goal_game), ("", "ODST"))
        self.assertEqual((a.starting_mission, a.odst_final_mission), (b.starting_mission, b.odst_final_mission))


class TestHubFinalAndGate(unittest.TestCase):
    def test_hub_as_final_and_flashback_as_final(self):
        for final in ("mombasa_streets", "tayari_plaza", "kikowani_station"):
            mw = gen({**ODST_ONLY, **EXTRAS, "odst_final_mission": final, "accessibility": "full"}, 7)
            w = mw.worlds[1]
            names = {l.name for l in mw.get_locations(1)}
            self.assertNotIn("Mombasa Streets Complete", names)
            self.assertTrue(mw.can_beat_game(CollectionState(mw)))
            self.assertEqual(playthrough_reaches_all(mw), (True, True), final)

    def check_hub_final_victory(self, mw, label):
        """Hub as the goal: the goal is the hub exit, which vanilla reaches only after all six beacons (each loads its flashback,
        which the lock refuses without that flashback's Access item), so victory needs all six flashback Access items."""
        w = mw.worlds[1]
        self.assertEqual(w.odst_final_mission, ODST_HUB, label)
        self.assertNotIn("Mombasa Streets Complete", {l.name for l in mw.get_locations(1)})       # Q19 = C
        access = [i for i in mw.itempool if i.name.endswith(" Access")] + [i for i in mw.precollected_items[1] if i.name.endswith(" Access")]
        self.assertEqual({i.name for i in access} & {f"{m} Access" for m in ODST_FLASHBACKS}, {f"{m} Access" for m in ODST_FLASHBACKS}, label)
        for skip in ODST_FLASHBACKS:
            st = CollectionState(mw)
            for i in access:
                if i.name != f"{skip} Access":
                    st.collect(i, True)
                elif i in mw.precollected_items[1]:
                    st.remove(i)                  # the starting mission is precollected: take it back out
            self.assertFalse(mw.has_beaten_game(st), (label, skip))
        st = CollectionState(mw)
        for i in access:
            st.collect(i, True)
        self.assertTrue(mw.has_beaten_game(st), label)
        self.assertTrue(mw.can_beat_game(CollectionState(mw)), label)
        self.assertEqual(playthrough_reaches_all(mw), (True, True), label)

    def test_hub_final_victory_needs_all_six_flashbacks(self):
        for access in ("full", "minimal"):
            mw = gen({**ODST_ONLY, **EXTRAS, "odst_final_mission": 2, "accessibility": access}, 11)
            self.check_hub_final_victory(mw, f"fixed/{access}")

    def test_hub_final_victory_via_random_choice(self):
        found = 0
        for seed in range(1, 120):
            mw = gen({**ODST_ONLY, **EXTRAS, "odst_final_mission": "random_choice", "accessibility": "full"}, seed)
            if mw.worlds[1].odst_final_mission == ODST_HUB:
                self.check_hub_final_victory(mw, f"random/{seed}")
                found += 1
        self.assertGreater(found, 0)

    def test_needs_the_env(self):
        saved = os.environ.pop(EXPERIMENTAL_ENV, None)
        try:
            with self.assertRaises(OptionError):
                gen(ODST_ONLY, 1, fill=False)
            gen({}, 1, fill=False)
        finally:
            if saved is not None:
                os.environ[EXPERIMENTAL_ENV] = saved

    def test_no_odst_in_older_seeds(self):
        for opts in ({}, {"h2_enabled": True}, {"h3_enabled": True}):
            mw = gen(opts, 3, fill=False)
            w = mw.worlds[1]
            slot = w.fill_slot_data()
            self.assertFalse([k for k in slot if k.startswith("odst")])
            self.assertEqual((w.odst_final_mission, w.odst_missions), ("", []))
            self.assertFalse([l for l in mw.get_locations(1) if l.name in ODST_BEACONS or l.name in ODST_AUDIO_LOGS or l.address and 500000 < l.address < 512000])


class TestClientVersion(unittest.TestCase):
    def test_client_version_only_with_odst(self):
        """8.ODST.B: a seed that plays ODST needs launcher 1.2.18 (ODST_* lines, ODST_BEACON, goal counts the ODST final); every other seed keeps its rule."""
        from ..generate_early import ODST_CLIENT_VERSION
        self.assertEqual(ODST_CLIENT_VERSION, (1, 2, 18))
        self.assertEqual(gen(ODST_ONLY, 1, fill=False).worlds[1].required_client_version, ODST_CLIENT_VERSION)
        self.assertEqual(gen({**ODST_ONLY, "death_link": True}, 1, fill=False).worlds[1].required_client_version, ODST_CLIENT_VERSION)
        for opts in ({}, {"h3_enabled": True}, {"h2_enabled": True, "death_link": True}):
            self.assertLess(gen(opts, 1, fill=False).worlds[1].required_client_version, ODST_CLIENT_VERSION, opts)

    def test_gate_message_says_what_is_built(self):
        saved = os.environ.pop(EXPERIMENTAL_ENV, None)
        try:
            with self.assertRaises(OptionError) as cm:
                gen(ODST_ONLY, 1, fill=False)
            self.assertIn("mission locking", str(cm.exception))
            self.assertIn("not playtested yet", str(cm.exception))
            self.assertNotIn("only observes", str(cm.exception))
        finally:
            if saved is not None:
                os.environ[EXPERIMENTAL_ENV] = saved
