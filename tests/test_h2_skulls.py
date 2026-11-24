"""Halo 2 skull table (PLAN 8.H2.9b): pure checks on the committed JSON + the two generated files, and (with the MCC install)
an independent re-count of the skull weapon placements in the 15 campaign maps."""
import importlib.util, json, os, pathlib, re, sys, unittest
ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / 'tools' / 'h2'))
import build_skulls, gen_apworld_skulls, gen_launcher_skulls
GOLDEN = ROOT / 'data' / 'halo2' / 'skulls.json'
MISSIONS = ROOT / 'data' / 'halo2' / 'missions.json'
APW = ROOT / 'mcc-ap' / 'apworld' / 'halo_mcc' / 'data' / 'halo2_skull_data.py'
HDR = ROOT / 'mcc-ap' / 'HaloAP_launcher' / 'Data' / 'h2_skull_map.h'
MCC = pathlib.Path(os.environ.get('MCC_DIR', r'D:/Games/steamapps/common/Halo The Master Chief Collection'))

# FROZEN (released IDs only grow): engine id n -> (location id, MCC bit, name)
FROZEN = {
    0: (208021, 9, 'Envy'), 1: (206021, 16, 'Grunt Birthday Party'), 2: (209021, 1, 'Assassins'), 3: (203021, 34, 'Thunderstorm'),
    4: (207021, 11, 'Famine'), 5: (204021, 19, 'IWHBYD'), 6: (204022, 4, 'Blind'), 7: (213021, 15, 'Ghost'),
    8: (215021, 3, 'Black Eye'), 9: (205021, 7, 'Catch'), 10: (211021, 29, 'Sputnik'), 11: (214021, 18, 'Iron'),
    12: (210021, 23, 'Mythic'), 13: (212021, 0, 'Anger'), 14: (202021, 32, "That's Just... Wrong"),
}
LEGENDARY = {3, 5, 7, 8, 9, 11, 14}


class SkullTable(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(GOLDEN.read_text(encoding='utf-8'))

    def test_committed_json_is_current(self):
        want = build_skulls.render(build_skulls.build(json.loads(MISSIONS.read_text(encoding='utf-8'))))
        self.assertEqual(GOLDEN.read_bytes(), want)

    def test_generated_files_are_current(self):
        self.assertEqual(APW.read_bytes(), gen_apworld_skulls.render(self.doc))
        self.assertEqual(HDR.read_bytes(), gen_launcher_skulls.render(self.doc))

    def test_frozen_hidden_table(self):
        got = {h['n']: (h['location_id'], h['bit'], h['name']) for h in self.doc['hidden']}
        self.assertEqual(got, FROZEN)
        self.assertEqual({h['n'] for h in self.doc['hidden'] if h['legendary_only']}, LEGENDARY)
        for h in self.doc['hidden']:
            self.assertEqual(h['item_id'], 92000 + h['bit'])

    def test_catalog_shape(self):
        cat = self.doc['catalog']
        self.assertEqual([c['n'] for c in cat], list(range(35)))
        self.assertEqual(len({c['bit'] for c in cat}), 35)
        self.assertTrue(all(0 <= c['bit'] <= 37 for c in cat))
        self.assertEqual({c['n'] for c in cat if c['hidden']}, set(range(15)))
        for h in self.doc['hidden']:   # the hidden table and the catalog agree
            c = cat[h['n']]
            self.assertEqual((c['name'], c['bit'], c['item_id']), (h['name'], h['bit'], h['item_id']))

    def test_id_blocks(self):
        miss = {m['name']: m['n'] for m in json.loads(MISSIONS.read_text(encoding='utf-8'))['missions']}
        seen = set()
        for h in self.doc['hidden']:
            base = 200000 + 1000 * miss[h['mission']]
            self.assertIn(h['location_id'] - base, (21, 22))
            self.assertNotIn(h['location_id'], seen)
            seen.add(h['location_id'])
            self.assertEqual(h['mission_n'], miss[h['mission']])

    def test_launcher_header_rows_follow_engine_id(self):
        text = HDR.read_text(encoding='utf-8')
        rows = re.findall(r'\{(\d+)LL, (\d+), (true|false), "([^"]*)"\}', text)
        self.assertEqual(len(rows), 15)
        for n, (loc, bit, leg, name) in enumerate(rows):
            self.assertEqual((int(loc), int(bit), name), FROZEN[n])
            self.assertEqual(leg == 'true', n in LEGENDARY)

    def test_apworld_agrees_with_catalog_bits(self):
        spec = importlib.util.spec_from_file_location('h2_skull_data', APW)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertEqual({v[1] for v in mod.H2_SKULL_ITEMS.values()}, {c['bit'] for c in self.doc['catalog']})


@unittest.skipUnless((MCC / 'halo2' / 'h2_maps_win64_dx11').is_dir(), 'MCC install not present')
class MapRecount(unittest.TestCase):
    def test_placements_per_map(self):
        doc = json.loads(GOLDEN.read_text(encoding='utf-8'))
        want = {}
        for h in doc['hidden']:
            want[h['code']] = want.get(h['code'], 0) + 1
        for code in ['00a_introduction'] + [m['code'] for m in json.loads(MISSIONS.read_text(encoding='utf-8'))['missions'] if not m['cutscene']]:
            got = build_skulls.placements(MCC / 'halo2' / 'h2_maps_win64_dx11' / f'{code}.map')
            self.assertEqual(len(got), want.get(code, 0), code)


if __name__ == '__main__':
    unittest.main()
