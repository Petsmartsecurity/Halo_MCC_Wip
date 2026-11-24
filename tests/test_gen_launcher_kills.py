import json, pathlib, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools' / 'h1'))
import gen_launcher_kills as g

CATALOG = ROOT / 'data' / 'h1' / 'kill_catalog.json'
VARIANTS = ROOT / 'data' / 'h1' / 'variants.json'
TEAMS = ROOT / 'data' / 'h1' / 'variant_teams.json'
BASIS = ROOT / 'data' / 'h1' / 'kill_basis.json'
SCRIPT = ROOT / 'tools' / 'h1' / 'gen_launcher_kills.py'


class TestGen(unittest.TestCase):
    def setUp(self):
        self.catalog = json.loads(CATALOG.read_text(encoding='utf-8'))
        self.variants = json.loads(VARIANTS.read_text(encoding='utf-8'))
        self.teams = json.loads(TEAMS.read_text(encoding='utf-8'))
        self.basis = json.loads(BASIS.read_text(encoding='utf-8'))
        self.data = g.build(self.catalog, self.variants, self.teams, self.basis)

    def test_all_missions_and_counts(self):
        self.assertEqual(list(self.data), g.CAMPAIGN)
        live = lambda k: [e for e in self.catalog.values() if e['kind'] == k and not e.get('retired')]
        self.assertEqual(sum(len(t['squads']) for t in self.data.values()), len(live('squad')))
        self.assertEqual([t['no'] for t in self.data.values()], list(range(1, 11)))
        self.assertFalse(any('milestones' in t for t in self.data.values()))
        self.assertEqual(sum(len(t['species']) for t in self.data.values()), len(live('species')))

    def test_a10_values(self):
        t = self.data['a10']
        self.assertIn((1, 0), t['squads'])
        self.assertEqual(t['no'], 1)
        self.assertEqual(dict(t['species'])['grunt'], self.catalog['a10/sp/grunt']['id'])
        self.assertIn((2655, 'grunt'), t['variants'])
        self.assertIn(2655, t['hostile_variants'])      # grunt
        self.assertNotIn(2413, t['hostile_variants'])   # crewman (human)

    def test_basis_in_table(self):
        for m, t in self.data.items():
            self.assertEqual((t['basis'], t['swarm']), (self.basis[m]['basis'], self.basis[m]['swarm_basis']))
        self.assertGreater(self.data['d40']['swarm'], 0)
        self.assertEqual(self.data['a10']['swarm'], 0)

    def test_retired_skipped(self):
        retired = [e for e in self.catalog.values() if e['kind'] == 'squad' and e.get('retired')]
        self.assertTrue(retired)
        e = retired[0]
        live = {(x['encounter'], x['squad']) for x in self.catalog.values()
                if x['kind'] == 'squad' and not x.get('retired') and x['mission'] == e['mission']}
        if (e['encounter'], e['squad']) not in live:
            self.assertNotIn((e['encounter'], e['squad']), self.data[e['mission']]['squads'])

    def test_sorted_and_deterministic(self):
        for t in self.data.values():
            for k in t:
                if k not in ('no', 'basis', 'swarm'):
                    self.assertEqual(t[k], sorted(t[k]))
        self.assertEqual(g.render(self.data), g.render(g.build(self.catalog, self.variants, self.teams, self.basis)))
        self.assertTrue(g.render(self.data).startswith(b'// GENERATED'))

    def test_check_mode_detects_drift(self):
        with tempfile.TemporaryDirectory() as d:
            out = pathlib.Path(d) / 'kill_map.h'
            run = lambda *a: subprocess.run([sys.executable, '-I', str(SCRIPT), str(CATALOG), str(VARIANTS),
                                             str(TEAMS), str(BASIS), str(out), *a], capture_output=True).returncode
            self.assertEqual(run('--check'), 1)  # missing file
            self.assertEqual(run(), 0)
            self.assertEqual(run('--check'), 0)
            out.write_bytes(out.read_bytes() + b'// drift\n')
            self.assertEqual(run('--check'), 1)


if __name__ == '__main__':
    unittest.main()
