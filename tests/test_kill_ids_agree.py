"""The catalog, the apworld and the launcher must agree on every kill location ID (ADR-001 Amendment A).
Species IDs: catalog == apworld table == launcher table. Milestone IDs: the apworld's formula (data/kill_ids.py), the
launcher's formula constants (kill_tracker.h MilestoneId) and the catalog's hostile counts must agree for every k in
1..datapackage_max_k (floor(max(normal, legendary)*90/100)) of every mission. Two generators and two formulas write these; this catches any drifting."""
import importlib.util, json, pathlib, re, unittest
ROOT = pathlib.Path(__file__).parents[1]
APWORLD = ROOT / 'mcc-ap/apworld/halo_mcc/data'
CAMPAIGN = ['a10', 'a30', 'a50', 'b30', 'b40', 'c10', 'c20', 'c40', 'd20', 'd40']


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def ids_in(path, pattern):
    return {int(x) for x in re.findall(pattern, (ROOT / path).read_text(encoding='utf-8'))}


def launcher_formula():
    """(base, game, max_count) parsed from kill_tracker.h, and the MilestoneId body checked against the formula shape."""
    h = (ROOT / 'mcc-ap/HaloAP_launcher/kill_tracker.h').read_text(encoding='utf-8')
    base = int(re.search(r'kKillBase = (\d+)LL', h).group(1))
    game = int(re.search(r'kGameCe = (\d+);', h).group(1))
    maxk = int(re.search(r'kMaxMilestoneCount = (\d+);', h).group(1))
    body = re.search(r'MilestoneId\(int missionNo, int count\) \{\s*return ([^;]+);', h).group(1)
    mult = re.search(r'\(100 \+ missionNo\)\) \* (\d+)LL|static_cast<int64_t>\(100 \+ missionNo\) \* (\d+)LL', body)
    return base, game, maxk, body, mult


class KillIdsAgree(unittest.TestCase):
    def setUp(self):
        self.catalog = json.loads((ROOT / 'data/h1/kill_catalog.json').read_text(encoding='utf-8'))
        self.ids = load('kill_ids', APWORLD / 'kill_ids.py')

    def test_species_ids_agree(self):
        live = {v['id'] for v in self.catalog.values() if v['kind'] == 'species' and not v.get('retired')}
        apworld = ids_in('mcc-ap/apworld/halo_mcc/data/halo_ce_kill_data.py', r"'species', (\d{10})\)")
        launcher = ids_in('mcc-ap/HaloAP_launcher/Data/kill_map.h', r'(1\d{9})LL')
        self.assertTrue(live, 'no live species checks in catalog')
        self.assertEqual(apworld, live, 'apworld species data != catalog')
        self.assertEqual(launcher, live, 'launcher species map != catalog')

    def test_no_milestone_ids_in_generated_tables(self):
        apworld = (APWORLD / 'halo_ce_kill_data.py').read_text(encoding='utf-8')
        self.assertNotIn("'milestone'", apworld)
        retired = {v['id'] for v in self.catalog.values() if v['kind'] == 'milestone'}
        self.assertTrue(retired and all(self.catalog[k].get('retired') for k, v in self.catalog.items()
                                        if v['kind'] == 'milestone'), 'old threshold milestones must be retired')
        launcher = ids_in('mcc-ap/HaloAP_launcher/Data/kill_map.h', r'(1\d{9})LL')
        self.assertFalse(launcher & retired)

    def test_milestone_formula_constants_match_launcher(self):
        base, game, maxk, body, mult = launcher_formula()
        self.assertEqual((base, game, maxk), (self.ids.KILL_BASE, self.ids.GAME_CE, self.ids.MAX_K))
        self.assertIn('kKillBase + kGameCe * 10000000LL', body)
        self.assertRegex(body.strip(), r'\* 10000LL \+ count$', 'MilestoneId must end in "* 10000LL + count"')
        self.assertIsNotNone(mult, body)
        self.assertEqual(int(mult.group(1) or mult.group(2)), 10000)
        # evaluate the launcher formula as written and compare with the apworld's function for every k
        for no in range(1, 11):
            for k in (1, 2, 25, 100, 540, 9999):
                launcher = base + game * 10000000 + (100 + no) * 10000 + k
                self.assertEqual(launcher, self.ids.milestone_id(no, k))

    def test_launcher_mission_numbers_match_catalog_order(self):
        h = (ROOT / 'mcc-ap/HaloAP_launcher/Data/kill_map.h').read_text(encoding='utf-8')
        nos = re.findall(r'\{"(\w{3})", \{\s*(\d+),  // mission_no', h)
        self.assertEqual(nos, [(m, str(i + 1)) for i, m in enumerate(CAMPAIGN)])

    def test_apworld_milestones_for_every_k(self):
        data = load('halo_ce_kill_data', APWORLD / 'halo_ce_kill_data.py')
        counts = data.CE_KILL_COUNTS
        self.assertEqual(len(counts), 10)
        by_mission = {v['mission']: v for k, v in self.catalog.items() if v['kind'] == 'kill_counts'}
        self.assertEqual(set(by_mission), set(CAMPAIGN))
        seen = set()
        for i, code in enumerate(CAMPAIGN):
            name = [n for n, (no, _, _) in counts.items() if no == i + 1]
            self.assertEqual(len(name), 1, code)
            no, normal, legendary = counts[name[0]]
            self.assertEqual((normal, legendary), (by_mission[code]['normal'], by_mission[code]['legendary']), code)
            top = self.ids.datapackage_max_k(normal, legendary)
            self.assertGreaterEqual(top, legendary * 90 // 100)  # the spec's floor(legendary*90/100) is covered
            for k in range(1, top + 1):
                mid = self.ids.milestone_id(no, k)
                self.assertEqual(mid, 1_000_000_000 + 1 * 10_000_000 + (100 + no) * 10_000 + k)
                self.assertLess(mid, 2**31)
                self.assertNotIn(mid, seen)
                seen.add(mid)
        species = {v['id'] for v in self.catalog.values() if v['kind'] == 'species'}
        retired = {v['id'] for v in self.catalog.values() if 'id' in v}
        self.assertFalse(seen & retired, 'milestone IDs collide with a catalog ID')
        self.assertFalse(seen & species)

    def test_names(self):
        self.assertEqual(self.ids.milestone_name('Keyes', 1), 'Keyes - 1 Kill')
        self.assertEqual(self.ids.milestone_name('Keyes', 25), 'Keyes - 25 Kills')


if __name__ == '__main__':
    unittest.main()
