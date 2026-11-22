import importlib.util, json, pathlib, re, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools' / 'h2'))
import gen_launcher_missions as g

MISSIONS = ROOT / 'data' / 'halo2' / 'missions.json'
OUT = ROOT / 'mcc-ap' / 'HaloAP_launcher' / 'Data' / 'h2_map.h'
APWORLD = ROOT / 'mcc-ap' / 'apworld' / 'halo_mcc' / 'data' / 'halo2_location_data.py'
SCRIPT = ROOT / 'tools' / 'h2' / 'gen_launcher_missions.py'


def parse_header(text):
    """(missions {code: (n, id, name)}, chapters [(code, title_index, id, name)]) read back from the generated C++."""
    ms = {json.loads(c): (int(n), int(i), json.loads(nm))
          for c, n, i, nm in re.findall(r'^    \{("[^"]+"), (\d+), (\d+)LL, ("(?:[^"\\]|\\.)*")\},$', text.split('kH2Chapters')[0], re.M)}
    chs = [(json.loads(c), int(ti), int(i), json.loads(nm))
           for c, ti, i, nm in re.findall(r'^    \{("[^"]+"), (\d+), (\d+)LL, ("(?:[^"\\]|\\.)*")\},$', text.split('kH2Chapters')[1], re.M)]
    return ms, chs


class TestGenLauncherMissions(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads(MISSIONS.read_text(encoding='utf-8'))
        self.missions, self.chapters = g.build(self.doc)

    def test_committed_output_current(self):
        self.assertEqual(OUT.read_bytes(), g.render(self.missions, self.chapters))
        self.assertNotIn(b'\r', OUT.read_bytes())
        r = subprocess.run([sys.executable, '-I', str(SCRIPT), str(MISSIONS), str(OUT), '--check'], capture_output=True)
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_check_detects_drift(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 'x.h'
            p.write_bytes(OUT.read_bytes() + b'//\n')
            r = subprocess.run([sys.executable, '-I', str(SCRIPT), str(MISSIONS), str(p), '--check'], capture_output=True)
            self.assertEqual(r.returncode, 1)

    def test_heretic_and_variants(self):
        codes = [m[0] for m in self.missions]
        self.assertEqual(len(codes), 14)
        self.assertNotIn('00a_introduction', codes)
        ch = {(c, ti): i for c, ti, i, _ in self.chapters}
        self.assertEqual({ch[('03b_newmombasa', t)] for t in (0, 1, 2)}, {205011})   # variants share chapter k=1
        self.assertEqual(ch[('03b_newmombasa', 3)], 205012)
        self.assertNotIn(('05b_deltatowers', 2), ch)                                 # excluded title
        self.assertFalse([c for c in ch if c[0] == '00a_introduction'])

    def test_agrees_with_apworld(self):
        """Fails if halo2_location_data.py and the launcher table disagree on any id."""
        spec = importlib.util.spec_from_file_location('halo2_location_data', APWORLD)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        ms, chs = parse_header(OUT.read_text(encoding='utf-8'))
        self.assertEqual(len(ms), len(mod.H2_MISSIONS))
        by_code = {v[1]: (v[0], v[2], k) for k, v in mod.H2_MISSIONS.items()}   # code -> (n, id, name)
        self.assertEqual(set(ms), set(by_code))
        for code, (n, i, name) in ms.items():
            self.assertEqual((n, i, name), by_code[code], code)
        want = {}
        for loc, (mname, i) in mod.H2_CHAPTERS.items():
            want.setdefault(i, (mname, loc))
        header_ids = {i for _, _, i, _ in chs}
        self.assertEqual(header_ids, set(mod.H2_CHAPTERS[k][1] for k in mod.H2_CHAPTERS))
        for code, ti, i, text in chs:
            self.assertEqual(f'{ms[code][2]} - {text}', want[i][1], (code, ti))
            self.assertEqual(want[i][0], ms[code][2])


if __name__ == '__main__':
    unittest.main()
