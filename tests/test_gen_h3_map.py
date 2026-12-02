"""tools/h3/gen_shared_missions.py: the Halo 3 table shared by the launcher and the DLL (mcc-ap/HaloAP_Shared/shared/h3_map.h)."""
import importlib.util, json, pathlib, re, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools' / 'h3'))
import gen_shared_missions as g

MISSIONS = ROOT / 'data' / 'halo3' / 'missions.json'
OUT = ROOT / 'mcc-ap' / 'HaloAP_Shared' / 'shared' / 'h3_map.h'
APWORLD = ROOT / 'mcc-ap' / 'apworld' / 'halo_mcc' / 'data' / 'halo3_location_data.py'
SCRIPT = ROOT / 'tools' / 'h3' / 'gen_shared_missions.py'
ROW = r'^    \{("[^"]+"), (\d+), (\d+), (true|false), (\d+)LL, ("(?:[^"\\]|\\.)*")\},$'
CROW = r'^    \{("[^"]+"), (\d+), (\d+)LL, ("(?:[^"\\]|\\.)*")\},$'


def parse_header(text):
    head, tail = text.split('kH3Chapters')
    ms = [(json.loads(c), int(n), int(m), cut == 'true', int(i), json.loads(nm)) for c, n, m, cut, i, nm in re.findall(ROW, head, re.M)]
    chs = [(json.loads(c), int(ti), int(i), json.loads(t)) for c, ti, i, t in re.findall(CROW, tail, re.M)]
    return ms, chs


class TestGenH3Map(unittest.TestCase):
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

    def test_literal_table(self):
        """Frozen on purpose (ADR-007 d1): the DLL decides locks by these map ids and ns."""
        ms, chs = parse_header(OUT.read_text(encoding='utf-8'))
        self.assertEqual([(c, n, m, cut, i) for c, n, m, cut, i, _ in ms], [
            ('005_intro', 1, 3005, True, 0), ('010_jungle', 2, 3010, False, 302000), ('020_base', 3, 3020, False, 303000),
            ('030_outskirts', 4, 3030, False, 304000), ('040_voi', 5, 3040, False, 305000), ('050_floodvoi', 6, 3050, False, 306000),
            ('070_waste', 7, 3070, False, 307000), ('100_citadel', 8, 3100, False, 308000), ('110_hc', 9, 3110, False, 309000),
            ('120_halo', 10, 3120, False, 310000), ('130_epilogue', 11, 3130, True, 0)])
        self.assertEqual(len(chs), 24)
        ch = {(c, ti): i for c, ti, i, _ in chs}
        self.assertEqual(ch[('040_voi', 0)], 305011)
        self.assertEqual(ch[('040_voi', 2)], 305012)           # The Storm: title 1 is an excluded objective, idx 2 is chapter k=2
        self.assertNotIn(('040_voi', 1), ch)
        self.assertEqual(ch[('100_citadel', 3)], 308014)
        self.assertFalse([c for c in ch if c[0] in ('005_intro', '130_epilogue')])   # cutscenes have no chapters

    def test_agrees_with_apworld(self):
        """Fails if halo3_location_data.py and the shared table disagree on any id or name."""
        spec = importlib.util.spec_from_file_location('halo3_location_data', APWORLD)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        ms, chs = parse_header(OUT.read_text(encoding='utf-8'))
        pool = {c: (n, i, nm) for c, n, _, cut, i, nm in ms if not cut}
        want = {v[1]: (v[0], v[2], k) for k, v in mod.H3_MISSIONS.items()}
        self.assertEqual(pool, want)
        by_id = {i: loc for loc, (_, i) in mod.H3_CHAPTERS.items()}
        self.assertEqual({i for _, _, i, _ in chs}, set(by_id))
        for code, _, i, text in chs:
            self.assertEqual(f'{pool[code][2]} - {text}', by_id[i])


if __name__ == '__main__':
    unittest.main()
