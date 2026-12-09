"""Halo 3 kill checks (8.H3.K, ADR-009 / ADR-010): the catalog, the generated apworld module, the launcher table and the DLL hostility table
must agree with each other and with data/halo3/actors.json. Pure data tests (no game install)."""
import importlib.util, json, pathlib, re, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).parents[1]
APWORLD = ROOT / 'mcc-ap/apworld/halo_mcc/data'


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


bc = load('h3_build_catalog', ROOT / 'tools/h3/build_catalog.py')
gk = load('h3_gen_apworld_kills', ROOT / 'tools/h3/gen_apworld_kills.py')
gl = load('h3_gen_launcher_kills', ROOT / 'tools/h3/gen_launcher_kills.py')
gh = load('h3_gen_shared_hostile', ROOT / 'tools/h3/gen_shared_hostile.py')
ids = load('kill_ids_h3test', APWORLD / 'kill_ids.py')
data = load('halo3_kill_data_h3test', APWORLD / 'halo3_kill_data.py')
locs = load('halo3_location_data_h3test', APWORLD / 'halo3_location_data.py')

ACTORS = json.loads((ROOT / 'data/halo3/actors.json').read_text(encoding='utf-8'))
MISSIONS = json.loads((ROOT / 'data/halo3/missions.json').read_text(encoding='utf-8'))
CATALOG = json.loads((ROOT / 'data/halo3/kill_catalog.json').read_text(encoding='utf-8'))
KILL_MAP_H = (ROOT / 'mcc-ap/HaloAP_launcher/Data/h3_kill_map.h').read_text(encoding='utf-8')
HOSTILE_H = (ROOT / 'mcc-ap/HaloAP_Shared/shared/h3_hostile.h').read_text(encoding='utf-8')
H3_MAP_H = (ROOT / 'mcc-ap/HaloAP_Shared/shared/h3_map.h').read_text(encoding='utf-8')


class Catalog(unittest.TestCase):
    def test_fresh_and_append_only_contract(self):
        self.assertEqual(bc.build(ACTORS, CATALOG), CATALOG)
        # a mission that vanishes from the data is retired, never deleted; a kept entry never loses its keys
        smaller = {k: v for k, v in ACTORS.items() if k != '010_jungle'}
        again = bc.build(smaller, CATALOG)
        self.assertEqual(set(again), set(CATALOG))
        self.assertTrue(again['010_jungle/counts'].get('retired') or '010_jungle' not in smaller)
        self.assertEqual(bc.dumps(CATALOG), (ROOT / 'data/halo3/kill_catalog.json').read_text(encoding='utf-8'))

    def test_counts_are_the_actor_totals(self):
        live = {e['mission']: e for e in CATALOG.values() if e['kind'] == 'kill_counts'}
        self.assertEqual(list(live), [m for m in bc.CAMPAIGN if ACTORS[m]['totals']['normal_hostile'] > 0])
        for m, e in live.items():
            t = ACTORS[m]['totals']
            self.assertEqual((e['normal'], e['legendary']), (t['normal_hostile'], t['legendary_hostile_est']), m)
            self.assertEqual(e['mission_no'], bc.CAMPAIGN.index(m) + 1)
        self.assertEqual(len(live), 9)   # Arrival and the Epilogue have no hostile AI
        self.assertNotIn('id', json.dumps(CATALOG))  # milestone-only game: no squad / species ids exist to freeze

    def test_gate_script_passes(self):
        # in a subprocess: check_catalog puts the game's tools dir first on sys.path and imports `build_catalog` by that name
        r = subprocess.run([sys.executable, '-I', str(ROOT / 'tools/shared/check_catalog.py'), str(ROOT / 'tools/h3'),
                            str(ROOT / 'data/halo3/actors.json'), str(ROOT / 'data/halo3/kill_catalog.json')], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class Apworld(unittest.TestCase):
    def test_mission_numbers_follow_the_mcc_order(self):
        order = [m['code'] for m in MISSIONS['missions']]
        self.assertEqual(order, bc.CAMPAIGN)
        names = {code: name for name, (n, code, _id) in locs.H3_MISSIONS.items()}
        for name, (no, normal, legendary) in data.H3_KILL_COUNTS.items():
            code = locs.H3_MISSIONS[name][1]
            self.assertEqual(no, bc.CAMPAIGN.index(code) + 1, name)
            self.assertEqual(no, locs.H3_MISSIONS[name][0], name)   # mission_no == the MCC n of the Access item
            self.assertEqual(CATALOG[f'{code}/counts']['normal'], normal)
        self.assertEqual(set(data.H3_KILL_COUNTS), set(data.H3_KILL_BASIS) | set(), 'same missions in counts and basis')
        self.assertEqual(set(names.values()), set(data.H3_KILL_COUNTS))

    def test_basis_is_the_scan_basis_and_legendary_rule(self):
        self.assertEqual(data.H3_KILL_DATA, {})
        for name, (no, normal, legendary) in data.H3_KILL_COUNTS.items():
            self.assertEqual(data.H3_KILL_BASIS[name], (no, ids.scan_basis(normal), 0))   # swarm 0: no infection checks
            self.assertEqual(data.H3_KILL_BASIS_LEGENDARY[name], 0)
            basis = data.H3_KILL_BASIS[name][1]
            self.assertEqual(ids.basis_for('normal', normal, legendary, basis, 0), basis)
            self.assertEqual(ids.basis_for('heroic', normal, legendary, basis, 0), basis)                  # Heroic = Normal
            self.assertEqual(ids.basis_for('legendary', normal, legendary, basis, 0),
                             max(basis * legendary // normal if legendary < normal else basis, ids.scan_basis(legendary)))
            self.assertGreaterEqual(ids.basis_for('legendary', normal, legendary, basis, 0), min(basis, ids.scan_basis(legendary)))

    def test_every_h3_id_is_in_range_and_in_its_block(self):
        seen = set()
        for name, (no, normal, legendary) in data.H3_KILL_COUNTS.items():
            top = ids.datapackage_milestone_max_k(normal, legendary, data.H3_KILL_BASIS[name][1], 0)
            self.assertGreaterEqual(top, ids.datapackage_max_k(normal, legendary))
            for k in (1, 2, top // 2 or 1, top):
                mid = ids.milestone_id(no, k, ids.GAME_H3)
                self.assertEqual(mid, 1_030_000_000 + (100 + no) * 10_000 + k)
                self.assertLess(mid, 2**31)
                self.assertNotIn(mid, seen)
                seen.add(mid)
        self.assertLess(ids.infection_id(11, 9999, ids.GAME_H3), 2**31)
        self.assertGreater(min(seen), ids.milestone_id(10, 9999, ids.GAME_CE))   # above every CE id

    def test_registry_rows(self):
        self.assertEqual({c: (g.digit, g.max_mission) for c, g in ids.KILL_GAMES.items()}, {'CE': (1, 10), 'H3': (3, 11), 'REACH': (6, 12)})
        text = (ROOT / 'mcc-ap/apworld/halo_mcc/locations.py').read_text(encoding='utf-8')
        self.assertIn('"H3": (H3_KILL_DATA, H3_KILL_COUNTS, H3_KILL_BASIS, H3_KILL_BASIS_LEGENDARY)', text)
        self.assertIn('PROGRESSION_SAFE_CAP.get(level, count)', text)   # QA m: no KeyError for a game without a frozen CE cap

    def test_generators_reproduce_the_committed_modules(self):
        self.assertEqual(gk.render(*gk.build(CATALOG, gk.mission_names(APWORLD / 'halo3_location_data.py'), ids.scan_basis)),
                         (APWORLD / 'halo3_kill_data.py').read_bytes())


class LauncherTable(unittest.TestCase):
    def test_table_matches_catalog_and_mission_order(self):
        rows = re.findall(r'\{"(\w+)", \{\s*(\d+),  // mission_no', KILL_MAP_H)
        self.assertEqual(rows, [(m, str(i + 1)) for i, m in enumerate(bc.CAMPAIGN)])
        basis = {m: int(b) for m, b in re.findall(r'\{"(\w+)", \{.*?\n            (\d+), 0, true\n        \}\},', KILL_MAP_H, re.S)}
        self.assertEqual(list(basis), bc.CAMPAIGN)
        for m in bc.CAMPAIGN:
            e = CATALOG.get(f'{m}/counts')
            self.assertEqual(basis[m], ids.scan_basis(e['normal']) if e else 0, m)
            name = next((n for n, (_no, code, _id) in locs.H3_MISSIONS.items() if code == m), None)
            if name:
                self.assertEqual(basis[m], data.H3_KILL_BASIS[name][1], m)   # apworld and launcher share one basis
        self.assertEqual(KILL_MAP_H.count('true'), 11)   # every H3 table is DLL-decided
        self.assertNotIn('LL}', KILL_MAP_H)              # no species ids

    def test_check_mode_detects_drift(self):
        with tempfile.TemporaryDirectory() as d:
            out = pathlib.Path(d) / 'h3_kill_map.h'
            run = lambda *a: subprocess.run([sys.executable, '-I', str(ROOT / 'tools/h3/gen_launcher_kills.py'),
                                             str(ROOT / 'data/halo3/kill_catalog.json'), str(out), *a], capture_output=True).returncode
            self.assertEqual(run('--check'), 1)
            self.assertEqual(run(), 0)
            self.assertEqual(run('--check'), 0)
            self.assertEqual(out.read_bytes(), KILL_MAP_H.encode('utf-8'))
            out.write_bytes(out.read_bytes() + b'// drift\n')
            self.assertEqual(run('--check'), 1)

    def test_ce_output_unchanged_by_the_shared_generator_change(self):
        ce = load('h1_gen_launcher_kills', ROOT / 'tools/h1/gen_launcher_kills.py')
        rest = [json.loads((ROOT / f'data/h1/{n}.json').read_text(encoding='utf-8')) for n in ('variants', 'variant_teams', 'kill_basis')]
        cat = json.loads((ROOT / 'data/h1/kill_catalog.json').read_text(encoding='utf-8'))
        self.assertEqual(ce.render(ce.build(cat, *rest)), (ROOT / 'mcc-ap/HaloAP_launcher/Data/kill_map.h').read_bytes())


class Hostility(unittest.TestCase):
    def rows(self):
        out = {}
        for mid, mask, chars, n in re.findall(r'\{(\d+), 0x([0-9A-F]{4}), kH3Chars_(\w+), (\d+)\}', HOSTILE_H):
            arr = re.search(r'kH3Chars_%s\[\] = \{([^}]*)\}' % chars, HOSTILE_H).group(1)
            out[chars] = (int(mid), int(mask, 16), [int(x) for x in arr.split(',')], int(n))
        return out

    def test_rows_match_the_generator_and_the_mission_table(self):
        self.assertEqual(gh.render(gh.build(ACTORS, MISSIONS)), HOSTILE_H.encode('utf-8'))
        rows = self.rows()
        ids_by_code = {code: int(mid) for code, _n, mid in re.findall(r'\{"(\w+)", (\d+), (\d+), (?:true|false)', H3_MAP_H)}
        self.assertEqual(len(rows), 9)
        for code, (mid, mask, chars, n) in rows.items():
            self.assertEqual(mid, ids_by_code[code], code)
            self.assertEqual(n, len(chars), code)
            self.assertEqual(chars, sorted(set(chars)), code)
            self.assertTrue(all(0 < c < 65536 for c in chars))
            self.assertEqual(mask & 0b111, 0, f'{code}: default / player / human can never be hostile')
        self.assertEqual(set(rows), {m for m in bc.CAMPAIGN if CATALOG.get(f'{m}/counts')})

    def test_team_masks_follow_the_catalog_rule(self):
        teams = gh.ea.TEAMS
        for code, (mid, mask, chars, n) in self.rows().items():
            m = ACTORS[code]
            allied = set(m['startup_allied_with_player'])
            want = {t for t in gh.ea.HOSTILE if t not in allied}
            if code in gh.ea.ELITE_UNCERTAIN_MAPS and 'covenant' not in allied:
                want.discard('covenant')
            self.assertEqual({teams[i] for i in range(16) if mask >> i & 1}, want, code)
            # consistency with the catalog: every hostile-class squad's every starting location is on a team of the mask and a listed character
            by_name = {c['name']: c['tag_index'] for c in m['characters'] if c['name']}
            for s in m['squads']:
                if s['class'] != 'hostile':
                    continue
                for loc in s['locations']:
                    self.assertIn(loc['team'], want, f"{code} {s['name']}")
                    self.assertIn(by_name[loc['character']], chars, f"{code} {s['name']}")

    def test_known_missions(self):
        rows = self.rows()
        team = lambda code, t: rows[code][1] >> gh.ea.TEAMS.index(t) & 1
        self.assertTrue(team('010_jungle', 'prophet') and not team('010_jungle', 'covenant'))    # the Arbiter's side is allied
        self.assertTrue(team('030_outskirts', 'covenant'))                                         # only human is allied there
        self.assertTrue(team('110_hc', 'flood') and team('050_floodvoi', 'flood'))
        self.assertFalse(any(team(c, 'human') or team(c, 'player') for c in rows))
        self.assertFalse(team('100_citadel', 'covenant'))                                          # script-driven Elites: not counted


class Source(unittest.TestCase):
    """The DLL source wires only what the ADR says (the rules are native-tested: mcc-ap/tests/test_gen3_kill.cpp)."""
    SRC = (ROOT / 'mcc-ap/HaloAP_DLL/hooks/h3_observe.cpp').read_text(encoding='utf-8')
    LOGIC = (ROOT / 'mcc-ap/HaloAP_DLL/hooks/gen3_kill_logic.h').read_text(encoding='utf-8')

    def test_only_unit_die_deaths_and_erase_worker_erases_are_sent(self):
        self.assertIn('if (kind == h3::DeathKind::Kill) why = CountActor(true, handle, a, ekf);', self.SRC)
        self.assertIn('if (fromWorker) why = CountActor(false, handle, a, 0);', self.SRC)
        self.assertEqual(self.SRC.count('CountActor('), 3)   # definition + the two call sites
        self.assertIn('const bool fromWorker = eraseRet != 0 && ret == eraseRet;', self.SRC)   # an unverified link sends nothing

    def test_a_failed_send_is_not_sent_not_unreadable(self):   # QA m3
        self.assertIn('NotSent', self.LOGIC)
        self.assertIn('Why::NotSent', self.SRC)

    def test_every_unknown_is_not_counted(self):
        body = self.LOGIC.split('inline Why Decide')[1].split('inline int FormatLine')[0]
        for why in ('NoRow', 'Unreadable', 'TeamUnknown', 'TeamNotHostile', 'CharNotHostile', 'FlagsUnreadable'):
            self.assertIn(f'return Why::{why};', body)
        self.assertEqual(body.count('return Why::Count;'), 1)   # the only road to a count is the end of the function

    def test_no_store_through_game_pointers_was_added(self):
        # QA m5: neither file may write through a game pointer (const_cast, or an assignment through a reinterpret_cast deref)
        for name, text in (('h3_observe.cpp', self.SRC), ('gen3_kill_logic.h', self.LOGIC)):
            self.assertNotIn('const_cast', text, name)
            self.assertIsNone(re.search(r'\*\s*reinterpret_cast<[^;=]*?>\([^;=]*?\)\s*=[^=]', text), name)
            self.assertIsNone(re.search(r'\*\s*\(\s*\w[\w:\s]*\*\s*\)[^;=]*?=[^=]', text), name)


if __name__ == '__main__':
    unittest.main()
