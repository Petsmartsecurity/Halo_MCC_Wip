"""Halo 3 kill checks in the apworld (8.H3.K, ADR-009 / ADR-010): milestone checks only (species and infection are off for H3), basis = the scan
basis, ids in the H3 digit block and below 2^31, CE ids unchanged next to them, the launcher version gate, and (QA 8.KILL.0 m4) a synthetic
second kill game proving the registry works for any game: ids carry its digit, creation honours its enabled flag, no CE-only table is needed."""
import unittest
from unittest import mock

from BaseClasses import LocationProgressType

from .bases import MCCTestBase
from .test_halo2 import gen, Common
from .test_killsanity import expected_milestones as ce_expected_milestones
from .. import locations
from ..data.halo3_kill_data import H3_KILL_BASIS, H3_KILL_COUNTS
from ..data.halo3_location_data import H3_MISSIONS
from ..data.kill_ids import (GAME_H2, GAME_H3, KILL_GAMES, KillGame, PROGRESSION_SAFE_CAP, KILL_PROGRESSION_OK, basis_for, milestone_cap, milestone_id,
                             milestone_ks, milestone_name)
from ..data.levels import LEVEL_DATA
from ..generate_early import H3_KILLS_CLIENT_VERSION

INT32_MAX = 2**31 - 1
H3_ONLY = {"ce_enabled": False, "h3_enabled": True}
CE_H3 = {"ce_enabled": True, "h3_enabled": True}
H2_NAMES = [n for n, d in LEVEL_DATA.items() if d.game == "H2"]


def h3_expected(interval, percent=50, difficulty="normal"):
    """{name: id} the options should create for Halo 3 (the same rule as the CE helper in test_killsanity, H3 tables)."""
    out = {}
    for level, (no, normal, legendary) in H3_KILL_COUNTS.items():
        count = basis_for(difficulty, normal, legendary, H3_KILL_BASIS[level][1], 0)
        for k in milestone_ks(count, interval, percent):
            out[milestone_name(level, k)] = milestone_id(no, k, GAME_H3)
    return out


def milestones(mw, player, levels):
    return {l.name: l for l in mw.get_locations(player)
            if l.name.endswith((" Kill", " Kills")) and " - First " not in l.name and l.name.rsplit(" - ", 1)[0] in levels}


class TestH3Milestones(Common, MCCTestBase):
    options = {**H3_ONLY, "kill_milestone_interval": 25, "kill_milestone_max_percent": 50, "kill_species_checks": True,
               "kill_infection_interval": 5}

    def test_exact_milestones(self):
        got = milestones(self.multiworld, self.player, set(H3_MISSIONS))
        self.assertEqual({n: l.address for n, l in got.items()}, h3_expected(25, 50))
        self.assertTrue(got)
        for level in H3_MISSIONS:   # the goal mission's kill checks exist too (it has no "Complete" location)
            self.assertTrue(any(n.startswith(level + " - ") for n in got), level)

    def test_in_their_mission_region_and_block(self):
        for name, loc in milestones(self.multiworld, self.player, set(H3_MISSIONS)).items():
            level = name.rsplit(" - ", 1)[0]
            self.assertEqual(loc.parent_region.name, level)
            self.assertEqual(loc.address // 10_000 % 1000, 100 + H3_MISSIONS[level][0], name)   # the (100 + mission_no) block
            self.assertEqual(loc.address // 10_000_000 % 10, 3, name)                            # game digit 3
            self.assertLess(loc.address, INT32_MAX)

    def test_species_and_infection_are_off_for_h3(self):
        # both options are on in this seed: Halo 3 has neither a species table nor swarm data, so nothing of either kind exists
        self.assertFalse([n for n in self.locs() if "Infection Form" in n or " - First " in n])
        self.assertFalse([l for l in self.locs().values() if l.address and l.address // 10_000 % 1000 >= 200])
        slot = self.world.fill_slot_data()
        self.assertEqual((slot["kill_milestone_interval"], slot["kill_species_checks"], slot["kill_infection_interval"]), (25, 1, 5))

    def test_every_h3_kill_milestone_is_excluded_until_the_playtest(self):
        # 8.H3.K QA M1/m2: no H3 kill playtest has passed, so none of its milestones may hold progression or useful items
        self.assertEqual(KILL_PROGRESSION_OK, {"CE"})
        got = milestones(self.multiworld, self.player, set(H3_MISSIONS))
        self.assertTrue(got)
        for name, loc in got.items():
            self.assertEqual(loc.progress_type, LocationProgressType.EXCLUDED, name)

    def test_progression_cap_without_a_ce_entry(self):
        # no PROGRESSION_SAFE_CAP row for an H3 mission: with the game lifted the cap is the basis' own progression percent, not a KeyError
        prog = self.world.options.kill_milestone_progression_percent.value
        self.assertFalse(set(PROGRESSION_SAFE_CAP) & set(H3_MISSIONS))
        with mock.patch.object(locations, "KILL_PROGRESSION_OK", {"CE", "H3"}):
            mw = gen({**H3_ONLY, "kill_milestone_interval": 25, "kill_milestone_max_percent": 50}, 1, fill=False)
        for name, loc in milestones(mw, 1, set(H3_MISSIONS)).items():
            level, k = name.rsplit(" - ", 1)[0], int(name.rsplit(" - ", 1)[1].split()[0])
            count = basis_for("normal", H3_KILL_COUNTS[level][1], H3_KILL_COUNTS[level][2], H3_KILL_BASIS[level][1], 0)
            excluded = k > milestone_cap(count, prog)
            self.assertEqual(loc.progress_type == LocationProgressType.EXCLUDED, excluded, name)
        # the scan basis already is 70% of the map scan: progression never asks for more than 35% of it
        for level, (no, normal, _legendary) in H3_KILL_COUNTS.items():
            self.assertLessEqual(milestone_cap(H3_KILL_BASIS[level][1], prog), normal * 35 // 100 + 1, level)

    def test_item_pool_matches_locations(self):
        self.assertEqual(len(self.pool()), len(self.multiworld.get_unfilled_locations(self.player)))


class TestH3Difficulty(unittest.TestCase):
    def test_legendary_and_heroic(self):
        for difficulty in ("normal", "heroic", "legendary"):
            mw = gen({**H3_ONLY, "kill_milestone_interval": 10, "kill_milestone_max_percent": 80, "kill_difficulty": difficulty}, 7, fill=False)
            got = milestones(mw, 1, set(H3_MISSIONS))
            self.assertEqual({n: l.address for n, l in got.items()}, h3_expected(10, 80, difficulty), difficulty)
        # Heroic takes the Normal figure; Legendary is max(Normal basis, scan_basis(Legendary)) (kills-all-games.md section 4 item 8)
        self.assertEqual(h3_expected(10, 80, "heroic"), h3_expected(10, 80, "normal"))
        for level, (no, normal, legendary) in H3_KILL_COUNTS.items():
            self.assertGreaterEqual(basis_for("legendary", normal, legendary, H3_KILL_BASIS[level][1], 0), H3_KILL_BASIS[level][1] * min(1, legendary / normal) - 1)

    def test_off_creates_nothing_and_option_independent_datapackage(self):
        mw = gen({**H3_ONLY, "kill_milestone_interval": 0}, 3, fill=False)
        self.assertFalse(milestones(mw, 1, set(H3_MISSIONS)))
        world = mw.worlds[1]
        every = {milestone_name(level, k): milestone_id(no, k, GAME_H3) for level, (no, normal, leg) in H3_KILL_COUNTS.items()
                 for k in range(1, milestone_cap(max(normal, leg), 90) + 1)}
        self.assertTrue(every.items() <= world.location_name_to_id.items())   # every k any option can ask for is in the data package


class TestCeAndH3Kills(unittest.TestCase):
    """CE and H3 kill checks both on: CE's set is exactly what CE-only creates, H3's what H3-only creates, ids never collide."""
    OPTS = {"kill_milestone_interval": 25, "kill_milestone_max_percent": 50, "kill_species_checks": True, "kill_infection_interval": 20}

    def test_both_games_both_kill_sets(self):
        for seed in (1, 2, 3):
            for access in ("full", "minimal"):
                mw = gen({**CE_H3, **self.OPTS, "accessibility": access}, seed)
                ce_levels = {n for n, d in LEVEL_DATA.items() if d.game == "CE"}
                ce = {l.name: l.address for l in milestones(mw, 1, ce_levels).values()}
                h3 = {l.name: l.address for l in milestones(mw, 1, set(H3_MISSIONS)).values()}
                self.assertEqual(ce, ce_expected_milestones(25, 50), (seed, access))     # CE: exactly the CE-only expectation
                self.assertEqual(h3, h3_expected(25, 50), (seed, access))
                everything = [l for l in mw.get_locations(1) if l.address]
                ids = [l.address for l in everything]
                self.assertEqual(len(ids), len(set(ids)), "location ids collide")
                self.assertEqual(len({l.name for l in everything}), len(everything), "location names collide")
                self.assertLess(max(ids), INT32_MAX)
                self.assertFalse(set(ce.values()) & set(h3.values()))
                # CE species / infection checks exist (CE data), none belongs to H3's block
                self.assertTrue([l for l in everything if "Infection Form" in l.name])
                self.assertFalse([l for l in everything if l.address // 10_000_000 % 10 == 3 and l.address // 10_000 % 1000 >= 200])
                self.assertTrue(all(l.item is not None for l in mw.get_locations(1)), "fill must place everything")

    def test_ce_progression_is_unchanged_with_h3_on(self):
        ce_levels = {n for n, d in LEVEL_DATA.items() if d.game == "CE"}
        kinds = lambda mw: {n: l.progress_type for n, l in milestones(mw, 1, ce_levels).items()}
        opts = {"kill_milestone_interval": 25, "kill_milestone_max_percent": 50, "kill_milestone_progression_percent": 50}
        ce_only, both = kinds(gen(opts, 4, fill=False)), kinds(gen({**CE_H3, **opts}, 4, fill=False))
        self.assertEqual(ce_only, both)
        self.assertIn(LocationProgressType.DEFAULT, set(ce_only.values()))   # CE can still hold progression

    def test_ce_ids_are_byte_identical_with_h3_on(self):
        ce_only = gen({"kill_milestone_interval": 25, "kill_species_checks": True, "kill_infection_interval": 20}, 5, fill=False)
        both = gen({**CE_H3, "kill_milestone_interval": 25, "kill_species_checks": True, "kill_infection_interval": 20}, 5, fill=False)
        kill = lambda mw: {l.name: l.address for l in mw.get_locations(1) if l.address and l.address >= 1_000_000_000 and l.address < 1_020_000_000}
        self.assertEqual(kill(ce_only), kill(both))
        self.assertTrue(kill(ce_only))

    def test_client_version_gate(self):
        needs = gen({**H3_ONLY, "kill_milestone_interval": 25}, 1, fill=False).worlds[1].required_client_version
        self.assertEqual(needs, H3_KILLS_CLIENT_VERSION)
        self.assertEqual(H3_KILLS_CLIENT_VERSION, (1, 2, 14))
        for opts in ({**H3_ONLY}, {**H3_ONLY, "kill_milestone_interval": 0}, {"kill_milestone_interval": 25}):   # no H3 kills: no new requirement
            self.assertLess(gen(opts, 1, fill=False).worlds[1].required_client_version, H3_KILLS_CLIENT_VERSION, opts)


class TestSyntheticSecondGame(unittest.TestCase):
    """8.KILL.0 QA m4: a registry row for another game (here Halo 2, whose data is synthetic) creates its checks with its own digit when the game is
    enabled, nothing when it is not, and needs no PROGRESSION_SAFE_CAP row (the KeyError a second game used to hit)."""
    def setUp(self):
        self.level = H2_NAMES[0]    # a playable H2 mission of LEVEL_DATA
        self.kill_games = {**KILL_GAMES, "H2": KillGame(GAME_H2, 15)}
        self.kill_data = {**locations.KILL_DATA, "H2": ({}, {self.level: (2, 100, 120)}, {self.level: (2, 70, 0)}, {self.level: 0})}

    def test_enabled_creates_with_its_digit_disabled_creates_nothing(self):
        with mock.patch.dict(KILL_GAMES, self.kill_games), mock.patch.dict(locations.KILL_DATA, self.kill_data):
            on = gen({"ce_enabled": False, "h2_enabled": True, "kill_milestone_interval": 10, "kill_milestone_max_percent": 50}, 1, fill=False)
            got = milestones(on, 1, {self.level})
            self.assertEqual({n: l.address for n, l in got.items()},
                             {milestone_name(self.level, k): milestone_id(2, k, GAME_H2) for k in milestone_ks(70, 10, 50)})
            self.assertEqual({l.address // 10_000_000 % 10 for l in got.values()}, {2})
            self.assertTrue(all(l.parent_region.name == self.level for l in got.values()))
            off = gen({"ce_enabled": True, "h2_enabled": False, "kill_milestone_interval": 10}, 1, fill=False)
            self.assertFalse(milestones(off, 1, {self.level}))                                  # the game is not in this seed
            self.assertTrue(milestones(off, 1, {n for n, d in LEVEL_DATA.items() if d.game == "CE"}))
            self.assertNotIn(self.level, PROGRESSION_SAFE_CAP)                                    # no CE-only row exists, creation did not need one

    def test_registry_rejects_an_unregistered_game(self):
        from ..data import kill_ids
        with self.assertRaises(ValueError):
            kill_ids.milestone_id(1, 1, GAME_H2)       # H2 has no kill row in the real registry
        with mock.patch.dict(KILL_GAMES, self.kill_games):
            self.assertEqual(kill_ids.milestone_id(15, 9999, GAME_H2), 1_021_159_999)
            with self.assertRaises(ValueError):
                kill_ids.milestone_id(16, 1, GAME_H2)


if __name__ == "__main__":
    unittest.main()
