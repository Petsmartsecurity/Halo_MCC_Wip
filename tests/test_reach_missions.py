"""Halo: Reach missions.json: regenerates byte-identically from the installed maps (skips without MCC); golden chapter list."""
import importlib.util, json, os, pathlib, sys, unittest
ROOT = pathlib.Path(__file__).parents[1]
_spec = importlib.util.spec_from_file_location('reach_build_missions', ROOT / 'tools' / 'reach' / 'build_missions.py')
bm = importlib.util.module_from_spec(_spec)
sys.modules['reach_build_missions'] = bm
_spec.loader.exec_module(bm)
MCC = pathlib.Path(os.environ.get('MCC_DIR', r'D:/Games/steamapps/common/Halo The Master Chief Collection'))
DATA = ROOT / 'data' / 'reach' / 'missions.json'
CODES = ['m05', 'm10', 'm20', 'm30', 'm35', 'm45', 'm50', 'm52', 'm60', 'm70', 'm70_a', 'm70_bonus']


class Pure(unittest.TestCase):
    def test_k_order_frozen(self):
        # released chapter ids: append-only (ADR-007 D1). Keyed by (map, string name); ct_wall holds k=3 on m70.
        self.assertEqual(bm.K_ORDER['m70'], ('ct_dirtroad', 'ct_blockade', 'ct_wall', 'ct_platform'))
        self.assertEqual(bm.K_ORDER['m45'][2], 'ct_corvette')
        self.assertEqual(sum(len(v) for v in bm.K_ORDER.values()), 29)
        self.assertTrue(all(len(v) <= bm.MAX_K for v in bm.K_ORDER.values()))

    def test_names(self):
        self.assertEqual(bm.display_name('_map_id_haloreach_oni_sword_base'), 'ONI Sword Base')
        self.assertEqual(bm.display_name('_map_id_haloreach_the_pillar_of_autumn_credits'), 'Credits')
        self.assertEqual(bm.display_name('_map_id_haloreach_nightfall'), 'Nightfall')
        self.assertEqual(bm.display_name('_map_id_haloreach_lone_wolf'), 'Lone Wolf')


@unittest.skipUnless((MCC / 'haloreach' / 'maps').is_dir() and DATA.exists(), 'MCC Halo: Reach or data/reach/missions.json missing')
class Golden(unittest.TestCase):
    def test_regenerates(self):
        self.assertEqual(DATA.read_bytes(), bm.to_json(bm.build(MCC)).encode('utf-8'))

    def test_missions_and_chapters(self):
        d = json.loads(DATA.read_bytes())['missions']
        self.assertEqual([m['code'] for m in d], CODES)
        self.assertEqual([m['name'] for m in d], ['Noble Actual', 'Winter Contingency', 'ONI Sword Base', 'Nightfall', 'Tip of the Spear',
                                                  'Long Night of Solace', 'Exodus', 'New Alexandria', 'The Package',
                                                  'The Pillar of Autumn (Reach)', 'Credits', 'Lone Wolf'])
        self.assertEqual([m['pool'] for m in d], [False] + [True] * 9 + [False, False])
        ch = {m['code']: {c['stringid_name']: c for c in m['chapters']} for m in d}
        self.assertEqual(ch['m10']['chapter_01']['text'], 'NOBLE Team')
        self.assertEqual(ch['m10']['chapter_02']['text'], 'Rebels Don\u2019t Leave Plasma Burns...')
        self.assertEqual(ch['m45']['ct_corvette']['variants'], ['ct_corvette_alt'])
        self.assertIsNone(ch['m45']['ct_corvette_alt']['k'])
        self.assertIn('duplicate', ch['m45']['ct_corvette_alt']['exclude'])
        self.assertEqual(ch['m70']['ct_platform']['k'], 4)
        self.assertIn('unreachable', ch['m70']['ct_wall']['exclude'])     # QUESTIONS #25
        self.assertEqual(sum(1 for m in d for c in m['chapters'] if c['k']), 28)
        self.assertEqual(len({c['text'] for m in d for c in m['chapters']}), 29)    # scoping section 5: 29 distinct titles
        for m in d:
            ks = [c['k'] for c in m['chapters'] if c['k']]
            self.assertEqual(len(ks), len(set(ks)), m['code'])


if __name__ == '__main__':
    unittest.main()
