"""Halo 3 missions.json: regenerates byte-identically from the installed maps; golden chapter list."""
import importlib.util, json, os, pathlib, sys, unittest
ROOT = pathlib.Path(__file__).parents[1]
_spec = importlib.util.spec_from_file_location('h3_build_missions', ROOT / 'tools' / 'h3' / 'build_missions.py')
bm = importlib.util.module_from_spec(_spec)
sys.modules['h3_build_missions'] = bm
_spec.loader.exec_module(bm)
MCC = pathlib.Path(os.environ.get('MCC_DIR', r'D:/Games/steamapps/common/Halo The Master Chief Collection'))
DATA = ROOT / 'data' / 'halo3' / 'missions.json'


class Pure(unittest.TestCase):
    def test_k_order_frozen(self):
        # released chapter ids: append-only (ADR-007 D1). The Storm skips title idx 1 (an objective).
        self.assertEqual(bm.K_ORDER['040_voi'], (0, 2))
        self.assertEqual(bm.K_ORDER['100_citadel'], (0, 1, 2, 3))
        self.assertEqual(sum(len(v) for v in bm.K_ORDER.values()), 24)

    def test_last_mission_named_halo_halo3(self):
        self.assertEqual(bm.display_name('_map_id_halo3_halo'), 'Halo (Halo 3)')
        self.assertEqual(bm.display_name('_map_id_halo3_crows_nest'), 'Crows Nest')

    def test_comment_strip_keeps_urls(self):
        self.assertEqual(json.loads(bm.strip_line_comments('{"a": "http://x" // c\n}')), {'a': 'http://x'})


@unittest.skipUnless((MCC / 'halo3' / 'maps').is_dir() and DATA.exists(), 'MCC Halo 3 or missions.json missing')
class Golden(unittest.TestCase):
    def test_regenerates(self):
        self.assertEqual(DATA.read_bytes(), bm.to_json(bm.build(MCC)).encode('utf-8'))

    def test_chapters(self):
        d = json.loads(DATA.read_bytes())['missions']
        self.assertEqual([m['code'] for m in d], ['005_intro', '010_jungle', '020_base', '030_outskirts', '040_voi', '050_floodvoi',
                                                  '070_waste', '100_citadel', '110_hc', '120_halo', '130_epilogue'])
        ch = {m['code']: [c['text'] for c in m['chapters'] if c['k']] for m in d}
        self.assertEqual(ch['010_jungle'], ['Walk It Off', 'Charlie Foxtrot', 'Quid Pro Quo'])
        self.assertEqual(ch['100_citadel'][3], 'Revelation')
        self.assertEqual(sum(len(v) for v in ch.values()), 24)


if __name__ == '__main__':
    unittest.main()
