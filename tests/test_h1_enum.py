"""Golden test: CE campaign AI enumeration from the installed maps. Skips if MCC isn't installed."""
import json, os, pathlib, sys, unittest
ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / 'tools' / 'h1'))
MAPS = pathlib.Path(os.environ.get('MCC_DIR', r'D:/Games/steamapps/common/Halo The Master Chief Collection')) / 'halo1' / 'maps'

def shape(m):
    """Everything check identity depends on: encounter/squad order and names, per mission."""
    return [(e['name'], [s['name'] for s in e['squads']]) for e in m['encounters']]

@unittest.skipUnless((MAPS / 'a10.map').exists(), 'MCC not installed')
class H1Enum(unittest.TestCase):
    def test_layout_matches_invader(self):
        from tagdef import Defs
        self.assertEqual(Defs().check(), [])

    def test_all_missions_match_golden(self):
        # QA M6: every mission's encounter + squad names and order must match the committed dump
        import enum_actors
        golden = json.loads((ROOT / 'data' / 'h1' / 'actors.json').read_text(encoding='utf-8'))
        for mission in enum_actors.CAMPAIGN:
            with self.subTest(mission=mission):
                live = enum_actors.dump(MAPS / f'{mission}.map')
                self.assertEqual(shape(live), shape(golden[mission]))
                self.assertEqual(live, golden[mission])

    def test_known_values(self):
        golden = json.loads((ROOT / 'data' / 'h1' / 'actors.json').read_text(encoding='utf-8'))
        a10 = golden['a10']
        self.assertEqual((len(a10['encounters']), sum(len(e['squads']) for e in a10['encounters'])), (39, 144))
        self.assertEqual(a10['encounters'][1]['name'], 'cryo_bane')

if __name__ == '__main__':
    unittest.main()
