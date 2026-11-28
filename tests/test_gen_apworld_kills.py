import json, pathlib, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools' / 'h1'))
import gen_apworld_kills as g

CATALOG = ROOT / 'data' / 'h1' / 'kill_catalog.json'
BASIS = ROOT / 'data' / 'h1' / 'kill_basis.json'
LEVELS = ROOT / 'mcc-ap' / 'apworld' / 'halo_mcc' / 'data' / 'levels.py'
SCRIPT = ROOT / 'tools' / 'h1' / 'gen_apworld_kills.py'


class TestGen(unittest.TestCase):
    def setUp(self):
        self.catalog = json.loads(CATALOG.read_text(encoding='utf-8'))
        self.missions = g.mission_names(LEVELS)
        self.data = g.build(self.catalog, self.missions)
        self.counts = g.build_counts(self.catalog, self.missions)
        self.basis = g.build_basis(json.loads(BASIS.read_text(encoding='utf-8')), self.missions)

    def test_mapping(self):
        self.assertEqual(self.missions['a10'], 'The Pillar of Autumn')
        self.assertEqual(self.missions['d40'], 'The Maw')
        e = self.catalog['a10/sp/grunt']
        self.assertEqual(self.data['The Pillar of Autumn - First Grunt Kill'],
                         ('The Pillar of Autumn', 'species', e['id']))
        self.assertEqual(self.counts['The Pillar of Autumn'], (1, self.catalog['a10/counts']['normal'],
                                                               self.catalog['a10/counts']['legendary']))
        self.assertEqual(self.counts['The Maw'][0], 10)

    def test_basis(self):
        self.assertEqual(self.basis['The Maw'][0], 10)
        self.assertEqual(self.basis['The Library'][2], 872)
        self.assertEqual(self.basis['The Pillar of Autumn'][2], 0)

    def test_only_species_non_retired(self):
        want = [e for e in self.catalog.values() if e['kind'] in g.KINDS and not e.get('retired')]
        self.assertEqual(len(self.data), len(want))
        self.assertEqual({v[1] for v in self.data.values()}, set(g.KINDS))

    def test_unique_and_named(self):
        ids = [v[2] for v in self.data.values()]
        self.assertEqual(len(set(ids)), len(ids))
        for name in self.data:
            self.assertRegex(name, '[A-Za-z]')

    def test_deterministic_and_sorted(self):
        leg = {name: 0 for name in self.counts}
        self.assertEqual(g.render(self.data, self.counts, self.basis, leg),
                         g.render(g.build(self.catalog, self.missions), g.build_counts(self.catalog, self.missions), self.basis, leg))
        self.assertEqual(list(self.data), sorted(self.data))

    def test_check_mode_detects_drift(self):
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d)
            (d / 'levels.py').write_bytes(LEVELS.read_bytes())
            out = d / 'out.py'
            run = lambda *a: subprocess.run([sys.executable, '-I', str(SCRIPT), str(CATALOG), str(BASIS), str(out), *a],
                                            capture_output=True).returncode
            self.assertEqual(run('--check'), 1)  # missing file
            self.assertEqual(run(), 0)
            self.assertEqual(run('--check'), 0)
            out.write_bytes(out.read_bytes() + b'# drift\n')
            self.assertEqual(run('--check'), 1)


if __name__ == '__main__':
    unittest.main()
