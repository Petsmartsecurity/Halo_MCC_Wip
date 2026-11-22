import json, pathlib, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools' / 'h2'))
import gen_apworld_missions as g

MISSIONS = ROOT / 'data' / 'halo2' / 'missions.json'
OUT = ROOT / 'mcc-ap' / 'apworld' / 'halo_mcc' / 'data' / 'halo2_location_data.py'
SCRIPT = ROOT / 'tools' / 'h2' / 'gen_apworld_missions.py'


class TestGen(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads(MISSIONS.read_text(encoding='utf-8'))
        self.missions, self.chapters = g.build(self.doc)

    def test_ids(self):
        self.assertEqual(len(self.missions), 14)              # The Heretic is a cutscene
        self.assertNotIn('The Heretic', self.missions)
        self.assertEqual(self.missions['The Great Journey'], (15, '08b_deltacontrol', 215000))
        self.assertEqual(self.missions['The Armory'][2], 202000)
        self.assertEqual(self.chapters['Cairo Station - Return to Sender'], ('Cairo Station', 203014))
        ids = [v[2] for v in self.missions.values()] + [v[1] for v in self.chapters.values()]
        self.assertEqual(len(set(ids)), len(ids))
        self.assertTrue(all(200000 < i < 216000 for i in ids))

    def test_chapter_count_matches_json(self):
        want = sum(1 for m in self.doc['missions'] if not m['cutscene'] for c in m['chapters'] if c['k'])
        self.assertEqual(len(self.chapters), want)

    def test_committed_output_current(self):
        self.assertEqual(OUT.read_bytes(), g.render(self.missions, self.chapters))
        r = subprocess.run([sys.executable, '-I', str(SCRIPT), str(MISSIONS), str(OUT), '--check'], capture_output=True)
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_check_detects_drift(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 'x.py'
            p.write_bytes(OUT.read_bytes() + b'#\n')
            r = subprocess.run([sys.executable, '-I', str(SCRIPT), str(MISSIONS), str(p), '--check'], capture_output=True)
            self.assertEqual(r.returncode, 1)
