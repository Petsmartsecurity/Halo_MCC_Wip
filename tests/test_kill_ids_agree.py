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
    body = re.search(r'MilestoneId\(int game, int missionNo, int count\) \{\s*return ([^;]+);', h).group(1)
    mult = re.search(r'\(100 \+ missionNo\)\) \* (\d+)LL|static_cast<int64_t>\(100 \+ missionNo\) \* (\d+)LL', body)
    return base, game, maxk, body, mult


def launcher_hostile_variants():
    """{mission: set of variant tag indices} parsed from the generated kill_map.h (last field of each mission table)."""
    h = (ROOT / 'mcc-ap/HaloAP_launcher/Data/kill_map.h').read_text(encoding='utf-8')
    out = {}
    for m, body in re.findall(r'\{"(\w{3})", \{(.*?)\n        \}\},', h, re.S):
        got = re.search(r'// hostile countable variant tag indices[^\n]*\n\s*\{([^}]*)\}', body)
        out[m] = {int(x) for x in re.findall(r'\d+', got.group(1))} if got else None
    return out


class KillIdsAgree(unittest.TestCase):
    def test_launcher_hostile_variants_match_map_data(self):
        """ADR-003 amendment 2: the launcher's hostile-variant sets == what the generator derives from map data
        (variant_teams.json, itself checked against actors.json actor_teams), recomputed here independently."""
        teams = json.loads((ROOT / 'data/h1/variant_teams.json').read_text(encoding='utf-8'))
        actors = json.loads((ROOT / 'data/h1/actors.json').read_text(encoding='utf-8'))
        bc = load('build_catalog', ROOT / 'tools/h1/build_catalog.py')
        launcher = launcher_hostile_variants()
        self.assertEqual(list(launcher), CAMPAIGN)
        for m in CAMPAIGN:
            # variant_teams (actv index -> name, team) must agree with actors.json actor_teams (name -> team)
            self.assertEqual({n: t for n, t in teams[m].values()}, actors[m]['actor_teams'], m)
            expect = {int(i) for i, (name, team) in teams[m].items()
                      if team in {'covenant', 'flood', 'sentinel'} and name.split('\\')[1] not in {'monitor', 'flood_infection'}}
            self.assertEqual(launcher[m], expect, m)
            self.assertEqual(launcher[m], set(bc.hostile_variants(teams[m])), m)
            self.assertTrue(launcher[m], m)

    def test_species_variants_are_hostile(self):
        """Species checks key on variant; every variant that maps to a catalog species location is a hostile one."""
        h = launcher_hostile_variants()
        variants = json.loads((ROOT / 'data/h1/variants.json').read_text(encoding='utf-8'))
        for v in self.catalog.values():
            if v['kind'] == 'species' and not v.get('retired'):
                idx = {int(i) for i, sp in variants[v['mission']].items() if sp == v['species']}
                self.assertTrue(idx & h[v['mission']], v)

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
        self.assertIn('kKillBase + static_cast<int64_t>(game) * 10000000LL', body)
        self.assertRegex(body.strip(), r'\* 10000LL \+ count$', 'MilestoneId must end in "* 10000LL + count"')
        self.assertIsNotNone(mult, body)
        self.assertEqual(int(mult.group(1) or mult.group(2)), 10000)
        # evaluate the launcher formula as written and compare with the apworld's function for every k
        for no in range(1, 11):
            for k in (1, 2, 25, 100, 540, 9999):
                launcher = base + game * 10000000 + (100 + no) * 10000 + k
                self.assertEqual(launcher, self.ids.milestone_id(no, k))

    def test_game_digits_agree(self):
        """ADR-009: the launcher's game digits == the apworld's (CE 1, H2 2, H3 3, ODST 5, Reach 6; 4 reserved for H4), and the
        apworld's KILL_GAMES has only the games that have kill data (CE, H3 since 8.H3.K)."""
        h = (ROOT / 'mcc-ap/HaloAP_launcher/kill_tracker.h').read_text(encoding='utf-8')
        launcher = {n: int(v) for n, v in re.findall(r'constexpr int (kGame\w+) = (\d+);', h)}
        self.assertEqual(launcher, {'kGameCe': self.ids.GAME_CE, 'kGameH2': self.ids.GAME_H2, 'kGameH3': self.ids.GAME_H3,
                                    'kGameOdst': self.ids.GAME_ODST, 'kGameReach': self.ids.GAME_REACH})
        self.assertEqual(sorted(launcher.values()), [1, 2, 3, 5, 6])
        self.assertEqual(self.ids.GAME_H4, 4)
        self.assertEqual({c: (g.digit, g.max_mission) for c, g in self.ids.KILL_GAMES.items()}, {'CE': (1, 10), 'H3': (3, 11), 'REACH': (6, 12)})
        with self.assertRaises(ValueError):
            self.ids.milestone_id(1, 1, self.ids.GAME_H2)   # no kill data for H2 yet
        with self.assertRaises(ValueError):
            self.ids.milestone_id(11, 1)                    # CE has 10 missions
        with self.assertRaises(ValueError):
            self.ids.milestone_id(12, 1, self.ids.GAME_H3)  # H3 has 11
        with self.assertRaises(ValueError):
            self.ids.milestone_id(1, 1, self.ids.GAME_H4)   # reserved, never allocated

    def test_non_ce_formula_values(self):
        """8.KILL.0 QA m5: the formula values of the other games (the launcher's native TestGameKeyed pins the same constants)."""
        ids = self.ids
        self.assertEqual(ids.milestone_id(2, 1, ids.GAME_H3), 1_031_020_001)
        self.assertEqual(ids.milestone_id(11, 9999, ids.GAME_H3), 1_030_000_000 + 111 * 10_000 + 9999)
        self.assertEqual(ids.infection_id(11, 9999, ids.GAME_H3), 1_030_000_000 + 211 * 10_000 + 9999)
        self.assertLess(ids.infection_id(11, 9999, ids.GAME_H3), 2**31)
        # the launcher's constants for the games it knows: H2 15 missions / Reach 12 (native test), pinned here as plain arithmetic
        self.assertEqual(1_000_000_000 + 2 * 10_000_000 + 115 * 10_000 + 9999, 1_021_159_999)
        self.assertEqual(1_000_000_000 + 6 * 10_000_000 + 112 * 10_000 + 9999, 1_061_129_999)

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

    def test_infection_formula_matches_launcher(self):
        """ADR-001 Amendment B: infection-form IDs, apworld formula == launcher InfectionId, own block (200 + mission_no)."""
        h = (ROOT / 'mcc-ap/HaloAP_launcher/kill_tracker.h').read_text(encoding='utf-8')
        body = re.search(r'InfectionId\(int game, int missionNo, int count\) \{\s*return ([^;]+);', h).group(1)
        self.assertIn('kKillBase + static_cast<int64_t>(game) * 10000000LL', body)
        self.assertRegex(body, r'200 \+ missionNo\) \* 10000LL \+ count$')
        base, game, _maxk, _body, _mult = launcher_formula()
        for no in range(1, 11):
            for k in (1, 2, 40, 697, 9999):
                self.assertEqual(base + game * 10000000 + (200 + no) * 10000 + k, self.ids.infection_id(no, k))

    def test_infection_blocks_never_collide(self):
        """Species (mission_no block), milestones (100 + no) and infection forms (200 + no) are disjoint for every k."""
        data = load('halo_ce_kill_data', APWORLD / 'halo_ce_kill_data.py')
        milestones, infection = set(), set()
        for name, (no, normal, legendary) in data.CE_KILL_COUNTS.items():
            for k in range(1, self.ids.datapackage_milestone_max_k(normal, legendary, data.CE_KILL_BASIS[name][1]) + 1):
                milestones.add(self.ids.milestone_id(no, k))
            swarm = data.CE_KILL_BASIS[name][2]
            for k in range(1, self.ids.milestone_cap(swarm, self.ids.MAX_PERCENT) + 1):
                infection.add(self.ids.infection_id(no, k))
        species = {v['id'] for v in self.catalog.values() if 'id' in v}
        self.assertTrue(infection)
        self.assertFalse(infection & milestones)
        self.assertFalse(infection & species)
        self.assertFalse(milestones & species)
        self.assertLess(max(infection | milestones), 2**31)
        # Halo 2 kill IDs (game digit 2) start at 1_020_000_000: above every CE ID
        self.assertLess(max(infection | milestones), 1_020_000_000)

    def test_basis_agrees_between_apworld_launcher_and_data(self):
        """apworld CE_KILL_BASIS == launcher kill_map.h basis/swarm == data/h1/kill_basis.json (per mission)."""
        data = load('halo_ce_kill_data', APWORLD / 'halo_ce_kill_data.py')
        basis = json.loads((ROOT / 'data/h1/kill_basis.json').read_text(encoding='utf-8'))
        h = (ROOT / 'mcc-ap/HaloAP_launcher/Data/kill_map.h').read_text(encoding='utf-8')
        launcher = {m: (int(a), int(b)) for m, a, b in re.findall(
            r'\{"(\w{3})", \{.*?\n            (\d+), (\d+)\n        \}\},', h, re.S)}
        self.assertEqual(list(launcher), CAMPAIGN)
        by_no = {no: (n, b, sw) for n, (no, b, sw) in data.CE_KILL_BASIS.items()}
        for i, code in enumerate(CAMPAIGN):
            _name, b, sw = by_no[i + 1]
            self.assertEqual((b, sw), (basis[code]['basis'], basis[code]['swarm_basis']), code)
            self.assertEqual(launcher[code], (b, sw), code)
            self.assertGreater(b, 0, code)  # every mission has a complete measured run
        # the basis is per complete run: never the union (b40 spans two sessions), never below any complete run
        for code in CAMPAIGN:
            done = [r['counted'] for r in basis[code]['runs'] if r['complete'] and r.get('difficulty', 'normal') == 'normal']
            self.assertEqual(basis[code]['basis'], max(done), code)
            leg = [r['counted'] for r in basis[code]['runs'] if r['complete'] and r.get('difficulty') == 'legendary']
            self.assertEqual(dict(zip(CAMPAIGN, data.CE_KILL_BASIS_LEGENDARY.values()))[code], max(leg, default=0), code)
        self.assertEqual(basis['b40']['basis'], 384)  # the union would give 663

    def test_names(self):
        self.assertEqual(self.ids.milestone_name('Keyes', 1), 'Keyes - 1 Kill')
        self.assertEqual(self.ids.milestone_name('Keyes', 25), 'Keyes - 25 Kills')


if __name__ == '__main__':
    unittest.main()
