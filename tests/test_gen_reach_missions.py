import importlib.util, json, pathlib, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools' / 'shared'))
_spec = importlib.util.spec_from_file_location('reach_gen_apworld_missions', ROOT / 'tools' / 'reach' / 'gen_apworld_missions.py')   # every game's wrapper has the same module name
g = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(g)

MISSIONS = ROOT / 'data' / 'reach' / 'missions.json'
OUT = ROOT / 'mcc-ap' / 'apworld' / 'halo_mcc' / 'data' / 'haloreach_location_data.py'
SCRIPT = ROOT / 'tools' / 'reach' / 'gen_apworld_missions.py'


class TestGenReach(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads(MISSIONS.read_text(encoding='utf-8'))
        self.missions, self.chapters = g.build(self.doc)

    def test_only_pool_missions_get_ids(self):             # QUESTIONS #22 A: Noble Actual, Credits and Lone Wolf have none
        self.assertEqual([v[0] for v in self.missions.values()], list(range(2, 11)))
        self.assertEqual(self.missions['The Pillar of Autumn (Reach)'], (10, 'm70', 610000))
        self.assertFalse([n for n in self.chapters if n.startswith('Lone Wolf')])
        self.assertEqual(self.chapters['The Pillar of Autumn (Reach) - Keyes'], ('The Pillar of Autumn (Reach)', 610014))   # k=3 Shipbreaker: gap
        self.assertEqual(len(self.chapters), 27)

    def test_committed_output_current(self):
        self.assertEqual(OUT.read_bytes(), g.render(self.doc))
        r = subprocess.run([sys.executable, '-I', str(SCRIPT), str(MISSIONS), str(OUT), '--check'], capture_output=True)
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_check_detects_drift(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 'x.py'
            p.write_bytes(OUT.read_bytes() + b'#\n')
            r = subprocess.run([sys.executable, '-I', str(SCRIPT), str(MISSIONS), str(p), '--check'], capture_output=True)
            self.assertEqual(r.returncode, 1)


if __name__ == '__main__':
    unittest.main()
