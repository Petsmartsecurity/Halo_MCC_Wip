"""tools/odst/gen_shared_missions.py: the Halo 3: ODST table shared by the launcher and the DLL (mcc-ap/HaloAP_Shared/shared/odst_map.h)."""
import importlib.util, json, pathlib, re, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools' / 'shared'))
_spec = importlib.util.spec_from_file_location('odst_gen_shared_missions', ROOT / 'tools' / 'odst' / 'gen_shared_missions.py')   # h3 / reach have modules of the same name
g = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(g)

MISSIONS = ROOT / 'data' / 'odst' / 'missions.json'
OUT = ROOT / 'mcc-ap' / 'HaloAP_Shared' / 'shared' / 'odst_map.h'
APWORLD = ROOT / 'mcc-ap' / 'apworld' / 'halo_mcc' / 'data' / 'halo3odst_location_data.py'
SCRIPT = ROOT / 'tools' / 'odst' / 'gen_shared_missions.py'
ROW = r'^    \{("[^"]+"), (\d+), (\d+), (true|false), (\d+)LL, ("(?:[^"\\]|\\.)*")\},$'
BROW = r'^    \{(\d+), ("[^"]+"), (\d+)LL\},$'


def parse_header(text):
    head, tail = text.split('kOdstBeacons')
    ms = [(json.loads(c), int(n), int(m), cut == 'true', int(i), json.loads(nm)) for c, n, m, cut, i, nm in re.findall(ROW, head, re.M)]
    bs = [(int(k), json.loads(c), int(i)) for k, c, i in re.findall(BROW, tail, re.M)]
    return ms, bs


class TestGenOdstMap(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads(MISSIONS.read_text(encoding='utf-8'))
        self.missions, self.beacons = g.build(self.doc)

    def test_committed_output_current(self):
        self.assertEqual(OUT.read_bytes(), g.render(self.missions, self.beacons))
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
        """Frozen on purpose (ADR-007 d1 + ODST B addendum): the DLL decides locks by these map ids and ns, and maps beacon ids 0x4ED + k - 1 to these rows."""
        ms, bs = parse_header(OUT.read_text(encoding='utf-8'))
        self.assertEqual([(c, n, m, cut, i) for c, n, m, cut, i, _ in ms], [
            ('c100', 1, 4100, True, 0), ('h100', 2, 5000, True, 0), ('sc100', 3, 6100, False, 503000), ('sc110', 4, 6110, False, 504000),
            ('sc120', 5, 6120, False, 505000), ('sc130', 6, 6130, False, 506000), ('sc140', 7, 6140, False, 507000), ('sc150', 8, 6150, False, 508000),
            ('l200', 9, 5200, False, 509000), ('l300', 10, 5300, False, 510000), ('c200', 11, 4200, True, 0)])
        # beacon k opens the flashback of engine beacon id 0x4ED + k - 1 = sc100..sc150 in order (R1: gp_notify_beacon_found switch)
        self.assertEqual(bs, [(1, 'sc100', 502801), (2, 'sc110', 502802), (3, 'sc120', 502803), (4, 'sc130', 502804), (5, 'sc140', 502805), (6, 'sc150', 502806)])
        self.assertEqual([m for m in ms if m[0] == 'h100'][0][3:5], (True, 0))     # the hub is always open and has no Complete location (#19 C)

    def test_agrees_with_apworld(self):
        """Fails if halo3odst_location_data.py and the shared table disagree on any id, n, name or beacon location."""
        spec = importlib.util.spec_from_file_location('halo3odst_location_data', APWORLD)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        ms, bs = parse_header(OUT.read_text(encoding='utf-8'))
        pool = {nm: (n, c, i) for c, n, _, cut, i, nm in ms if not cut}
        want = {k: v for k, v in mod.ODST_MISSIONS.items() if k not in mod.ODST_NO_COMPLETE}
        self.assertEqual(pool, want)
        self.assertEqual(sorted((i for _, _, i in bs)), sorted(v[1] for v in mod.ODST_BEACONS.values()))
        code_name = {c: nm for c, _, _, _, _, nm in ms}
        for k, code, i in bs:
            self.assertEqual([loc for loc, v in mod.ODST_BEACONS.items() if v[1] == i], [f"Mombasa Streets - Beacon ({code_name[code]})"])


if __name__ == '__main__':
    unittest.main()
