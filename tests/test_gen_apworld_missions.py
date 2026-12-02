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


class TestGenOdst(unittest.TestCase):
    """ODST spec (8.ODST.A): B = 500000 + 1000n, cutscene-class (sub_type cinematic) skipped, no chapters, beacon / audio-log tables."""
    @classmethod
    def setUpClass(cls):
        import importlib.util
        script = ROOT / 'tools' / 'odst' / 'gen_apworld_missions.py'
        spec = importlib.util.spec_from_file_location('gen_apworld_missions_odst', script)
        cls.g = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.g)
        cls.src = ROOT / 'data' / 'odst' / 'missions.json'
        cls.out = ROOT / 'mcc-ap' / 'apworld' / 'halo_mcc' / 'data' / 'halo3odst_location_data.py'
        cls.script = script

    def test_ids(self):
        doc = json.loads(self.src.read_text(encoding='utf-8'))
        missions, chapters = self.g.build(doc)
        self.assertEqual((len(missions), len(chapters)), (9, 0))         # Prepare to Drop and Epilogue are cinematics
        self.assertEqual(missions['Coastal Highway'], (10, 'l300', 510000))
        extra = dict(self.g.extras(doc, missions))
        self.assertEqual((len(extra['BEACONS']), len(extra['AUDIO_LOGS'])), (6, 30))
        self.assertEqual(extra['BEACONS']['Mombasa Streets - Beacon (Kikowani Station)'], ('Mombasa Streets', 502806))
        self.assertEqual(extra['AUDIO_LOGS']['Data Hive - Audio Log 1'], ('Data Hive', 509811))

    def test_committed_output_current(self):
        r = subprocess.run([sys.executable, '-I', str(self.script), str(self.src), str(self.out), '--check'], capture_output=True)
        self.assertEqual(r.returncode, 0, r.stdout)
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 'x.py'
            p.write_bytes(self.out.read_bytes() + b'#\n')
            r = subprocess.run([sys.executable, '-I', str(self.script), str(self.src), str(p), '--check'], capture_output=True)
            self.assertEqual(r.returncode, 1)


class TestGenH3(unittest.TestCase):
    """Halo 3 spec of the shared generator (ADR-007): B = 300000 + 1000n, chapter B+10+k, cutscene-class missions skipped."""
    @classmethod
    def setUpClass(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location('gen_apworld_missions_h3', ROOT / 'tools' / 'h3' / 'gen_apworld_missions.py')
        cls.g3 = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.g3)
        cls.src = ROOT / 'data' / 'halo3' / 'missions.json'
        cls.out = ROOT / 'mcc-ap' / 'apworld' / 'halo_mcc' / 'data' / 'halo3_location_data.py'
        cls.script = ROOT / 'tools' / 'h3' / 'gen_apworld_missions.py'

    def test_ids(self):
        missions, chapters = self.g3.build(json.loads(self.src.read_text(encoding='utf-8')))
        self.assertEqual(len(missions), 9)                    # Arrival and Epilogue are cutscene-class
        self.assertEqual(len(chapters), 24)
        self.assertEqual(missions['Halo (Halo 3)'], (10, '120_halo', 310000))
        self.assertEqual(missions['Sierra 117'][2], 302000)
        self.assertEqual(chapters['The Storm - Judgment'], ('The Storm', 305012))     # k=2 (title idx 2): idx 1 is an objective
        self.assertEqual(chapters['The Covenant - Revelation'], ('The Covenant', 308014))

    def test_committed_output_current(self):
        missions, chapters = self.g3.build(json.loads(self.src.read_text(encoding='utf-8')))
        self.assertEqual(self.out.read_bytes(), self.g3.render(missions, chapters))
        r = subprocess.run([sys.executable, '-I', str(self.script), str(self.src), str(self.out), '--check'], capture_output=True)
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_h2_output_unchanged_by_the_shared_lift(self):
        self.assertTrue(OUT.read_bytes().startswith(b'# GENERATED by tools/h2/gen_apworld_missions.py - do not edit\n'))
        self.assertIn(b'H2_MISSIONS', OUT.read_bytes())
