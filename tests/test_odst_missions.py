"""ODST mission table: committed JSON well-formedness + frozen MCC order (pure), byte-identical regeneration
(skipped without the MCC install)."""
import importlib.util, json, os, pathlib, sys, unittest
ROOT = pathlib.Path(__file__).parents[1]
GOLDEN = ROOT / 'data' / 'odst' / 'missions.json'
MCC = pathlib.Path(os.environ.get('MCC_DIR', r'D:/Games/steamapps/common/Halo The Master Chief Collection'))

# FROZEN (pattern of QA 8.H2.6 M3): MCC menu order n -> (map code, name). Only ever append.
ORDER = {1: ('c100', 'Prepare to Drop'), 2: ('h100', 'Mombasa Streets'), 3: ('sc100', 'Tayari Plaza'),
         4: ('sc110', 'Uplift Reserve'), 5: ('sc120', 'Kizingo Boulevard'), 6: ('sc130', 'ONI Alpha Site'),
         7: ('sc140', 'NMPD HQ'), 8: ('sc150', 'Kikowani Station'), 9: ('l200', 'Data Hive'),
         10: ('l300', 'Coastal Highway'), 11: ('c200', 'Epilogue')}


def _load():
    spec = importlib.util.spec_from_file_location('odst_build_missions', ROOT / 'tools/odst/build_missions.py')
    mod = importlib.util.module_from_spec(spec)
    sys.modules['odst_build_missions'] = mod
    spec.loader.exec_module(mod)
    return mod


class TestGolden(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads(GOLDEN.read_text(encoding='utf-8'))

    def test_order_frozen(self):
        got = {m['n']: (m['code'], m['name']) for m in self.doc['missions']}
        self.assertEqual(got, ORDER)

    def test_hub_facts(self):
        hub = {m['code']: m for m in self.doc['missions']}['h100']
        self.assertEqual(hub['sub_type'], 'hub')
        self.assertEqual(hub['beacons_found'], ['sc100', 'sc110', 'sc120', 'sc130', 'sc140', 'sc150'])
        self.assertEqual(len(hub['audio_log_scripts']), 29)      # 29 in the hub + 1 in Data Hive = 30
        self.assertEqual(sum(len(m['audio_log_scripts']) for m in self.doc['missions']), 30)
        self.assertTrue(all(m['game_won_calls'] >= 1 for m in self.doc['missions']))


@unittest.skipUnless((MCC / 'halo3odst' / 'maps' / 'h100.map').exists(), 'MCC install not found')
class TestRegenerates(unittest.TestCase):
    def test_byte_identical(self):
        mod = _load()
        want = (json.dumps(mod.build(MCC), indent=1, ensure_ascii=False) + '\n').encode('utf-8')
        self.assertEqual(GOLDEN.read_bytes(), want)


if __name__ == '__main__':
    unittest.main()
