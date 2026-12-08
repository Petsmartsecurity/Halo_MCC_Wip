"""tools/reach/gen_shared_missions.py: the Halo: Reach table shared by the launcher and the DLL (mcc-ap/HaloAP_Shared/shared/reach_map.h)."""
import importlib.util, json, pathlib, re, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools' / 'shared'))
sys.path.insert(0, str(ROOT / 'tools' / 'reach'))
_spec = importlib.util.spec_from_file_location('reach_gen_shared_missions', ROOT / 'tools' / 'reach' / 'gen_shared_missions.py')   # h3 has a module of the same name
g = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(g)

MISSIONS = ROOT / 'data' / 'reach' / 'missions.json'
OUT = ROOT / 'mcc-ap' / 'HaloAP_Shared' / 'shared' / 'reach_map.h'
APWORLD = ROOT / 'mcc-ap' / 'apworld' / 'halo_mcc' / 'data' / 'haloreach_location_data.py'
SCRIPT = ROOT / 'tools' / 'reach' / 'gen_shared_missions.py'
ROW = r'^    \{("[^"]+"), (\d+), (\d+), (true|false), (\d+)LL, ("(?:[^"\\]|\\.)*")\},$'
CROW = r'^    \{("[^"]+"), (\d+)u, (\d+)LL, ("(?:[^"\\]|\\.)*")\},$'


def parse_header(text):
    head, tail = text.split('kReachChapters')
    ms = [(json.loads(c), int(n), int(m), cut == 'true', int(i), json.loads(nm)) for c, n, m, cut, i, nm in re.findall(ROW, head, re.M)]
    chs = [(json.loads(c), int(sid), int(i), json.loads(t)) for c, sid, i, t in re.findall(CROW, tail, re.M)]
    return ms, chs


class TestGenReachMap(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads(MISSIONS.read_text(encoding='utf-8'))
        self.missions, self.chapters = g.build(self.doc)

    def test_committed_output_current(self):
        self.assertEqual(OUT.read_bytes(), g.render(self.missions, self.chapters))
        self.assertNotIn(b'\r', OUT.read_bytes())
        self.assertTrue(OUT.read_bytes().isascii())
        r = subprocess.run([sys.executable, '-I', str(SCRIPT), str(MISSIONS), str(OUT), '--check'], capture_output=True)
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_check_detects_drift(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 'x.h'
            p.write_bytes(OUT.read_bytes() + b'//\n')
            r = subprocess.run([sys.executable, '-I', str(SCRIPT), str(MISSIONS), str(p), '--check'], capture_output=True)
            self.assertEqual(r.returncode, 1)

    def test_literal_table(self):
        """Frozen on purpose (ADR-007 d1 + Reach addendum): the DLL decides locks by these map ids and ns; the launcher maps chapters by these string ids."""
        ms, chs = parse_header(OUT.read_text(encoding='utf-8'))
        self.assertEqual([(c, n, m, cut, i) for c, n, m, cut, i, _ in ms], [
            ('m05', 1, 5005, True, 0), ('m10', 2, 5010, False, 602000), ('m20', 3, 5020, False, 603000), ('m30', 4, 5030, False, 604000),
            ('m35', 5, 5035, False, 605000), ('m45', 6, 5045, False, 606000), ('m50', 7, 5050, False, 607000), ('m52', 8, 5052, False, 608000),
            ('m60', 9, 5060, False, 609000), ('m70', 10, 5070, False, 610000), ('m70_a', 11, 5075, True, 0), ('m70_bonus', 12, 5080, True, 0)])
        by = {(c, sid): i for c, sid, i, _ in chs}
        self.assertEqual(len(chs), 28)                       # 27 chapters + the ct_corvette_alt variant row
        self.assertEqual(len({i for _, _, i, _ in chs}), 27)
        # the same stringid NAME has a different VALUE per map: that is the whole reason for the (map, sid) key
        self.assertEqual(by[('m10', 56672)], 602011)         # chapter_01 on Winter Contingency
        self.assertEqual(by[('m35', 42795)], 605011)         # chapter_01 on Tip of the Spear
        self.assertNotIn(('m10', 42795), by)
        self.assertEqual([by[('m30', s)] for s in (0xe3c, 0xe3d, 0xe3e)], [604011, 604012, 604013])   # observed in the playtest telemetry
        self.assertEqual(by[('m45', 3993)], by[('m45', 3994)])                                        # ct_corvette / ct_corvette_alt = one chapter
        self.assertNotIn(('m70', 3594), by)                  # Shipbreaker (ct_wall) excluded (QUESTIONS #25)
        self.assertFalse([c for c in chs if c[0] in ('m05', 'm70_a', 'm70_bonus')])   # always-open maps have no chapters (Lone Wolf: no checks, #22 A)

    def test_agrees_with_apworld(self):
        """Fails if haloreach_location_data.py and the shared table disagree on any id or name (names compared after the ASCII fold)."""
        spec = importlib.util.spec_from_file_location('haloreach_location_data', APWORLD)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        ms, chs = parse_header(OUT.read_text(encoding='utf-8'))
        pool = {c: (n, i, nm) for c, n, _, cut, i, nm in ms if not cut}
        want = {v[1]: (v[0], v[2], k) for k, v in mod.REACH_MISSIONS.items()}
        self.assertEqual(pool, want)
        by_id = {i: g.ascii_text(loc) for loc, (_, i) in mod.REACH_CHAPTERS.items()}
        self.assertEqual({i for _, _, i, _ in chs}, set(by_id))
        for code, _, i, text in chs:
            self.assertEqual(g.ascii_text(f'{pool[code][2]} - {text}'), by_id[i])


if __name__ == '__main__':
    unittest.main()
