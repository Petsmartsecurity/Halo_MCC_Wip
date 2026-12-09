"""Halo: Reach kill checks in the apworld (8.REACH.K, ADR-009 / ADR-010 Reach amendment): milestone checks only (species and infection are off), basis = the scan
basis (crew-less placeholders excluded: QUESTIONS #27), ids in the Reach digit block (6) and below 2^31, CE and H3 ids unchanged next to them, EVERY Reach kill
milestone excluded until the Reach kill playtest (KILL_PROGRESSION_OK), and the launcher version gate (1.2.17, only with reach_enabled + kills)."""
import unittest
from unittest import mock

from BaseClasses import LocationProgressType

from .test_halo2 import gen
from .test_h3_kills import h3_expected, milestones
from .test_killsanity import expected_milestones as ce_expected_milestones
from .. import locations
from ..data.haloreach_kill_data import REACH_KILL_BASIS, REACH_KILL_COUNTS, REACH_KILL_DATA, REACH_KILL_BASIS_LEGENDARY
from ..data.haloreach_location_data import REACH_MISSIONS
from ..data.halo3_location_data import H3_MISSIONS
from ..data.kill_ids import (GAME_CE, GAME_H3, GAME_REACH, KILL_GAMES, KILL_PROGRESSION_OK, PROGRESSION_SAFE_CAP, basis_for, milestone_cap, milestone_id,
                             milestone_ks, milestone_name, scan_basis)
from ..data.levels import LEVEL_DATA
from ..generate_early import H3_KILLS_CLIENT_VERSION, REACH_CLIENT_VERSION, REACH_KILLS_CLIENT_VERSION, REACH_SKULLS_CLIENT_VERSION

INT32_MAX = 2**31 - 1
REACH_ONLY = {"ce_enabled": False, "reach_enabled": True}
CE_H3_REACH = {"ce_enabled": True, "h3_enabled": True, "reach_enabled": True}
REACH_LEVELS = set(REACH_MISSIONS)


def reach_expected(interval, percent=50, difficulty="normal"):
    """{name: id} the options should create for Reach (the CE / H3 helper rule with the Reach tables)."""
    out = {}
    for level, (no, normal, legendary) in REACH_KILL_COUNTS.items():
        count = basis_for(difficulty, normal, legendary, REACH_KILL_BASIS[level][1], REACH_KILL_BASIS_LEGENDARY[level])
        for k in milestone_ks(count, interval, percent):
            out[milestone_name(level, k)] = milestone_id(no, k, GAME_REACH)
    return out


class TestTables(unittest.TestCase):
    def test_registry_row_and_missions(self):
        self.assertEqual((KILL_GAMES["REACH"].digit, KILL_GAMES["REACH"].max_mission), (6, 12))
        self.assertEqual(REACH_KILL_DATA, {})
        self.assertEqual(set(REACH_KILL_COUNTS), REACH_LEVELS)   # the nine pool missions; Lone Wolf (m70_bonus) has no kill checks
        self.assertEqual(len(REACH_KILL_COUNTS), 9)
        for name, (no, normal, legendary) in REACH_KILL_COUNTS.items():
            self.assertEqual(no, REACH_MISSIONS[name][0], name)   # mission_no == the MCC n of the Access item
            if name == "Nightfall":   # the one measured run (12-05 Normal 156, 12-06 Legendary 181; QA M1)
                self.assertEqual((REACH_KILL_BASIS[name], REACH_KILL_BASIS_LEGENDARY[name]), ((no, 156, 0), 181))
            else:                     # provisional: the scan count scaled by the Nightfall counted/scan ratio (QUESTIONS #39)
                self.assertEqual(REACH_KILL_BASIS[name], (no, normal * 156 // 420, 0), name)
                self.assertEqual(REACH_KILL_BASIS_LEGENDARY[name], legendary * 181 // 419, name)
            self.assertLessEqual(REACH_KILL_BASIS[name][1], scan_basis(normal))   # never above the old scan basis: every milestone stays reachable

    def test_heroic_is_normal_and_legendary_rule(self):
        for name, (no, normal, legendary) in REACH_KILL_COUNTS.items():
            basis = REACH_KILL_BASIS[name][1]
            self.assertEqual(basis_for("heroic", normal, legendary, basis, 0), basis_for("normal", normal, legendary, basis, 0))
            self.assertEqual(basis_for("legendary", normal, legendary, basis, REACH_KILL_BASIS_LEGENDARY[name]), REACH_KILL_BASIS_LEGENDARY[name])
            self.assertEqual(basis_for("legendary", normal, legendary, basis, 0),   # the unmeasured fallback rule is unchanged
                             max(basis * legendary // normal if legendary < normal else basis, scan_basis(legendary)))

    def test_every_reach_id_is_in_range(self):
        seen = set()
        top_id = 0
        for name, (no, normal, legendary) in REACH_KILL_COUNTS.items():
            for k in (1, 2, 9999):
                mid = milestone_id(no, k, GAME_REACH)
                self.assertEqual(mid, 1_060_000_000 + (100 + no) * 10_000 + k)
                self.assertNotIn(mid, seen)
                seen.add(mid)
                top_id = max(top_id, mid)
        self.assertLess(milestone_id(12, 9999, GAME_REACH), INT32_MAX)   # 1_061_129_999
        self.assertEqual(milestone_id(12, 9999, GAME_REACH), 1_061_129_999)
        self.assertGreater(min(seen), milestone_id(11, 9999, GAME_H3))   # above every H3 id
        self.assertEqual(KILL_PROGRESSION_OK, {"CE"})                    # Reach is not lifted: no kill playtest yet

    def test_generator_reproduces_the_module(self):
        import importlib.util, pathlib, json
        root = pathlib.Path(__file__).resolve().parents[4]
        spec = importlib.util.spec_from_file_location("reach_gen_apworld_kills_t", root / "tools/reach/gen_apworld_kills.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        cat = json.loads((root / "data/reach/kill_catalog.json").read_text(encoding="utf-8"))
        data = root / "mcc-ap/apworld/halo_mcc/data"
        self.assertEqual(mod.render(*mod.build(cat, mod.mission_names(data / "haloreach_location_data.py"),
                                          json.loads((root / "data/reach/kill_basis.json").read_text(encoding="utf-8")))),
                         (data / "haloreach_kill_data.py").read_bytes())


class TestReachMilestones(unittest.TestCase):
    OPTS = {"kill_milestone_interval": 25, "kill_milestone_max_percent": 50, "kill_species_checks": True, "kill_infection_interval": 5}

    def setUp(self):
        self.mw = gen({**REACH_ONLY, **self.OPTS}, 1, fill=False)

    def test_exact_milestones_regions_and_blocks(self):
        got = milestones(self.mw, 1, REACH_LEVELS)
        self.assertEqual({n: l.address for n, l in got.items()}, reach_expected(25, 50))
        self.assertTrue(got)
        for level in REACH_LEVELS:   # the goal mission's kill checks exist too
            self.assertTrue(any(n.startswith(level + " - ") for n in got), level)
        for name, loc in got.items():
            level = name.rsplit(" - ", 1)[0]
            self.assertEqual(loc.parent_region.name, level)
            self.assertEqual(loc.address // 10_000 % 1000, 100 + REACH_MISSIONS[level][0], name)
            self.assertEqual(loc.address // 10_000_000 % 10, 6, name)
            self.assertLess(loc.address, INT32_MAX)

    def test_species_and_infection_are_off(self):
        locs = {l.name: l for l in self.mw.get_locations(1) if l.address}
        self.assertFalse([n for n, l in locs.items() if "Infection Form" in n or (l.address >= 1_000_000_000 and " - First " in n)])
        self.assertFalse([l for l in locs.values() if l.address >= 1_000_000_000 and l.address // 10_000 % 1000 >= 200])   # no infection block

    def test_every_reach_milestone_is_excluded_until_the_playtest(self):
        got = milestones(self.mw, 1, REACH_LEVELS)
        self.assertTrue(got)
        for name, loc in got.items():
            self.assertEqual(loc.progress_type, LocationProgressType.EXCLUDED, name)
        # lifted: the CE cap rule applies (no PROGRESSION_SAFE_CAP row for a Reach mission: the basis' own progression percent)
        self.assertFalse(set(PROGRESSION_SAFE_CAP) & REACH_LEVELS)
        with mock.patch.object(locations, "KILL_PROGRESSION_OK", {"CE", "REACH"}):
            mw = gen({**REACH_ONLY, "kill_milestone_interval": 25, "kill_milestone_max_percent": 50}, 1, fill=False)
        prog = mw.worlds[1].options.kill_milestone_progression_percent.value
        for name, loc in milestones(mw, 1, REACH_LEVELS).items():
            level, k = name.rsplit(" - ", 1)[0], int(name.rsplit(" - ", 1)[1].split()[0])
            count = basis_for("normal", REACH_KILL_COUNTS[level][1], REACH_KILL_COUNTS[level][2], REACH_KILL_BASIS[level][1], 0)
            self.assertEqual(loc.progress_type == LocationProgressType.EXCLUDED, k > milestone_cap(count, prog), name)

    def test_off_creates_nothing_and_the_data_package_is_option_independent(self):
        mw = gen({**REACH_ONLY, "kill_milestone_interval": 0}, 3, fill=False)
        self.assertFalse(milestones(mw, 1, REACH_LEVELS))
        every = {milestone_name(level, k): milestone_id(no, k, GAME_REACH) for level, (no, normal, leg) in REACH_KILL_COUNTS.items()
                 for k in range(1, milestone_cap(max(normal, leg), 90) + 1)}
        self.assertTrue(every.items() <= mw.worlds[1].location_name_to_id.items())

    def test_difficulty(self):
        for difficulty in ("normal", "heroic", "legendary"):
            mw = gen({**REACH_ONLY, "kill_milestone_interval": 10, "kill_milestone_max_percent": 80, "kill_difficulty": difficulty}, 7, fill=False)
            self.assertEqual({n: l.address for n, l in milestones(mw, 1, REACH_LEVELS).items()}, reach_expected(10, 80, difficulty), difficulty)

    def test_item_pool_matches_locations(self):
        mw = gen({**REACH_ONLY, **self.OPTS}, 2)   # filled: every location holds an item
        self.assertTrue(all(l.item is not None for l in mw.get_locations(1)))


class TestAllThreeGames(unittest.TestCase):
    OPTS = {"kill_milestone_interval": 25, "kill_milestone_max_percent": 50, "kill_species_checks": True, "kill_infection_interval": 20}

    def test_ce_h3_reach_kill_sets(self):
        for seed in (1, 2):
            mw = gen({**CE_H3_REACH, **self.OPTS}, seed)
            ce_levels = {n for n, d in LEVEL_DATA.items() if d.game == "CE"}
            ce = {l.name: l.address for l in milestones(mw, 1, ce_levels).values()}
            h3 = {l.name: l.address for l in milestones(mw, 1, set(H3_MISSIONS)).values()}
            rc = {l.name: l.address for l in milestones(mw, 1, REACH_LEVELS).values()}
            self.assertEqual(ce, ce_expected_milestones(25, 50), seed)
            self.assertEqual(h3, h3_expected(25, 50), seed)
            self.assertEqual(rc, reach_expected(25, 50), seed)
            everything = [l for l in mw.get_locations(1) if l.address]
            ids = [l.address for l in everything]
            self.assertEqual(len(ids), len(set(ids)), "location ids collide")
            self.assertEqual(len({l.name for l in everything}), len(everything), "location names collide")
            self.assertLess(max(ids), INT32_MAX)
            self.assertFalse(set(ce.values()) & set(h3.values()) | set(ce.values()) & set(rc.values()) | set(h3.values()) & set(rc.values()))
            self.assertTrue(all(l.item is not None for l in mw.get_locations(1)), "fill must place everything")

    def test_ce_and_h3_ids_are_byte_identical_with_reach_on(self):
        opts = {"kill_milestone_interval": 25, "kill_species_checks": True, "kill_infection_interval": 20}
        kill = lambda mw: {l.name: l.address for l in mw.get_locations(1) if l.address and 1_000_000_000 <= l.address < 1_040_000_000}
        base = gen({"ce_enabled": True, "h3_enabled": True, **opts}, 5, fill=False)
        withr = gen({**CE_H3_REACH, **opts}, 5, fill=False)
        self.assertEqual(kill(base), kill(withr))
        self.assertTrue(kill(base))

    def test_ce_progression_is_unchanged_with_reach_on(self):
        ce_levels = {n for n, d in LEVEL_DATA.items() if d.game == "CE"}
        kinds = lambda mw: {n: l.progress_type for n, l in milestones(mw, 1, ce_levels).items()}
        opts = {"kill_milestone_interval": 25, "kill_milestone_max_percent": 50, "kill_milestone_progression_percent": 50}
        self.assertEqual(kinds(gen(opts, 4, fill=False)), kinds(gen({"ce_enabled": True, "reach_enabled": True, **opts}, 4, fill=False)))


class TestClientVersionGate(unittest.TestCase):
    def test_gate(self):
        self.assertEqual(REACH_KILLS_CLIENT_VERSION, (1, 2, 17))
        self.assertGreater(REACH_KILLS_CLIENT_VERSION, REACH_SKULLS_CLIENT_VERSION)
        needs = gen({**REACH_ONLY, "kill_milestone_interval": 25}, 1, fill=False).worlds[1].required_client_version
        self.assertEqual(needs, REACH_KILLS_CLIENT_VERSION)
        # no Reach kills = no new requirement: kills off, Reach off, or kills on in another game only
        for opts in ({**REACH_ONLY, "kill_milestone_interval": 0}, {"kill_milestone_interval": 25}, {"ce_enabled": False, "h3_enabled": True, "kill_milestone_interval": 25}):
            self.assertLess(gen(opts, 1, fill=False).worlds[1].required_client_version, REACH_KILLS_CLIENT_VERSION, opts)
        self.assertEqual(gen({"ce_enabled": False, "h3_enabled": True, "kill_milestone_interval": 25}, 1, fill=False).worlds[1].required_client_version, H3_KILLS_CLIENT_VERSION)
        # Reach + kills + DeathLink: the highest rule wins
        dl = gen({**REACH_ONLY, "kill_milestone_interval": 25, "death_link": True}, 1, fill=False).worlds[1].required_client_version
        self.assertEqual(dl, REACH_KILLS_CLIENT_VERSION)


if __name__ == "__main__":
    unittest.main()
