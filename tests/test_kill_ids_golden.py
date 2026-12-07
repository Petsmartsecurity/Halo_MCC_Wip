"""Golden pin of every CE kill location id and name (8.KILL.0, ADR-009): written BEFORE the kill identity was made
game-parametric, so the refactor provably leaves CE byte-identical. Pure function of kill_ids.py + halo_ce_kill_data.py
(the data package set: species + every milestone k + every infection k); the launcher's formula sums are pinned in
mcc-ap/tests/test_kill_tracker.cpp with the same constants."""
import hashlib, importlib.util, pathlib, unittest

ROOT = pathlib.Path(__file__).parents[1]
APWORLD = ROOT / 'mcc-ap/apworld/halo_mcc/data'

GOLDEN = {
    'count': 5035, 'sha256': '3339517084c78ebc137f16b7ec4e2370935713bd9ac7c4bb94ac05dd7d3fa58a',
    'milestones': 3604, 'infection': 1384, 'species': 47,
    'sum_milestone_ids': 101095889400000, 'sum_infection_ids': 101195879400000,   # sum over mission 1..10, k 1..9999 (the launcher test pins the same)
}


def load(name):
    spec = importlib.util.spec_from_file_location(name, APWORLD / f'{name}.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def ce_kill_locations():
    ids, data = load('kill_ids'), load('halo_ce_kill_data')
    out = {}
    species = {name: kid for name, (_, _, kid) in data.CE_KILL_DATA.items()}
    milestones = {ids.milestone_name(level, k): ids.milestone_id(no, k)
                  for level, (no, normal, insane) in data.CE_KILL_COUNTS.items()
                  for k in range(1, ids.datapackage_milestone_max_k(normal, insane, data.CE_KILL_BASIS[level][1],
                                                                    data.CE_KILL_BASIS_LEGENDARY[level]) + 1)}
    infection = {ids.infection_name(level, k): ids.infection_id(no, k)
                 for level, (no, _m, swarm) in data.CE_KILL_BASIS.items()
                 for k in range(1, ids.milestone_cap(swarm, ids.MAX_PERCENT) + 1)}
    out.update(species), out.update(milestones), out.update(infection)
    return out, species, milestones, infection


class CeKillGolden(unittest.TestCase):
    def test_every_ce_kill_id_and_name(self):
        allv, species, milestones, infection = ce_kill_locations()
        digest = hashlib.sha256('\n'.join(f'{n}\t{i}' for n, i in sorted(allv.items())).encode()).hexdigest()
        got = {'count': len(allv), 'sha256': digest, 'milestones': len(milestones), 'infection': len(infection),
               'species': len(species)}
        self.assertEqual(got, {k: GOLDEN[k] for k in got})

    def test_spot_ids(self):
        ids = load('kill_ids')
        self.assertEqual(ids.milestone_id(1, 1), 1_011_010_001)
        self.assertEqual(ids.milestone_id(10, 9999), 1_011_109_999)
        self.assertEqual(ids.infection_id(1, 1), 1_012_010_001)
        self.assertEqual(ids.infection_id(10, 9999), 1_012_109_999)
        self.assertEqual(ids.milestone_name('Keyes', 1), 'Keyes - 1 Kill')
        self.assertEqual(ids.milestone_name('Keyes', 25), 'Keyes - 25 Kills')
        self.assertEqual(ids.infection_name('The Maw', 1), 'The Maw - 1 Infection Form')
        self.assertEqual(ids.infection_name('The Maw', 10), 'The Maw - 10 Infection Forms')

    def test_formula_sums(self):
        ids = load('kill_ids')
        self.assertEqual(sum(ids.milestone_id(n, k) for n in range(1, 11) for k in range(1, 10000)),
                         GOLDEN['sum_milestone_ids'])
        self.assertEqual(sum(ids.infection_id(n, k) for n in range(1, 11) for k in range(1, 10000)),
                         GOLDEN['sum_infection_ids'])


if __name__ == '__main__':
    unittest.main()
