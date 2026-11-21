"""The apworld's kill locations and the launcher's kill map must hold exactly the same location IDs, and both must equal
the catalog's live milestone/species checks. Two generators write them; this catches either one drifting."""
import json, pathlib, re, unittest
ROOT = pathlib.Path(__file__).parents[1]

def ids_in(path, pattern):
    return {int(x) for x in re.findall(pattern, (ROOT / path).read_text(encoding='utf-8'))}

class KillIdsAgree(unittest.TestCase):
    def test_apworld_launcher_and_catalog_agree(self):
        catalog = json.loads((ROOT / 'data/h1/kill_catalog.json').read_text(encoding='utf-8'))
        live = {v['id'] for v in catalog.values() if v['kind'] in ('milestone', 'species') and not v.get('retired')}
        apworld = ids_in('mcc-ap/apworld/halo_mcc/data/halo_ce_kill_data.py', r"'(?:milestone|species)', (\d{10})\)")
        launcher = ids_in('mcc-ap/HaloAP_launcher/Data/kill_map.h', r'(1\d{9})LL')
        self.assertTrue(live, 'no live kill checks in catalog')
        self.assertEqual(apworld, live, 'apworld kill data != catalog')
        self.assertEqual(launcher, live, 'launcher kill map != catalog')

if __name__ == '__main__':
    unittest.main()
