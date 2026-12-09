"""Halo: Reach kill checks (8.REACH.K, ADR-010 Reach amendment): catalog, generated apworld / launcher / DLL tables and the DLL source wiring must agree with
data/reach/actors.json. Pure data tests (no game install)."""
import importlib.util, json, pathlib, re, subprocess, sys, unittest

ROOT = pathlib.Path(__file__).parents[1]
APWORLD = ROOT / 'mcc-ap/apworld/halo_mcc/data'


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


bc = load('reach_build_catalog', ROOT / 'tools/reach/build_catalog.py')
gl = load('reach_gen_launcher_kills', ROOT / 'tools/reach/gen_launcher_kills.py')
gh = load('reach_gen_shared_hostile', ROOT / 'tools/reach/gen_shared_hostile.py')
ids = load('kill_ids_reachtest', APWORLD / 'kill_ids.py')
ACTORS = json.loads((ROOT / 'data/reach/actors.json').read_text(encoding='utf-8'))
MISSIONS = json.loads((ROOT / 'data/reach/missions.json').read_text(encoding='utf-8'))
CATALOG = json.loads((ROOT / 'data/reach/kill_catalog.json').read_text(encoding='utf-8'))
HOSTILE_H = (ROOT / 'mcc-ap/HaloAP_Shared/shared/reach_hostile.h').read_text(encoding='utf-8')
KILL_MAP_H = (ROOT / 'mcc-ap/HaloAP_launcher/Data/reach_kill_map.h').read_text(encoding='utf-8')
SRC = (ROOT / 'mcc-ap/HaloAP_DLL/hooks/reach_observe.cpp').read_text(encoding='utf-8')


class Catalog(unittest.TestCase):
    def test_fresh_and_counts(self):
        self.assertEqual(bc.build(ACTORS, CATALOG), CATALOG)
        self.assertEqual(bc.dumps(CATALOG), (ROOT / 'data/reach/kill_catalog.json').read_text(encoding='utf-8'))
        live = {e['mission']: e for e in CATALOG.values() if e['kind'] == 'kill_counts'}
        self.assertEqual(list(live), [c for c, _ in bc.MISSIONS])
        self.assertNotIn('m70_bonus', live)   # Lone Wolf: no kill checks
        order = {m['code']: m['n'] for m in MISSIONS['missions']}
        for code, e in live.items():
            t = ACTORS[code]['totals']
            self.assertEqual((e['normal'], e['legendary'], e['mission_no']), (t['normal_hostile'], t['legendary_hostile_est'], order[code]), code)

    def test_gate_script_passes(self):
        r = subprocess.run([sys.executable, '-I', str(ROOT / 'tools/shared/check_catalog.py'), str(ROOT / 'tools/reach'),
                            str(ROOT / 'data/reach/actors.json'), str(ROOT / 'data/reach/kill_catalog.json')], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class Tables(unittest.TestCase):
    def test_launcher_table(self):
        self.assertEqual(gl.render(gl.build(CATALOG, json.loads((ROOT / 'data/reach/kill_basis.json').read_text(encoding='utf-8')))), KILL_MAP_H.encode('utf-8'))
        rows = re.findall(r'\{"(\w+)", \{\s*(\d+),  // mission_no', KILL_MAP_H)
        self.assertEqual(rows, [(m, str(i + 1)) for i, m in enumerate(gl.CAMPAIGN)])
        self.assertEqual(KILL_MAP_H.count(', true\n'), 12)

    def test_hostile_rows_follow_the_catalog_rule(self):
        self.assertEqual(gh.render(gh.build(ACTORS, MISSIONS)), HOSTILE_H.encode('utf-8'))
        ids_by_code = {m['code']: m['legacy_map_id'] for m in MISSIONS['missions']}
        rows = re.findall(r'\{(\d+), 0, nullptr, 0, kReachSquads_(\w+), (\d+)\}', HOSTILE_H)
        self.assertEqual([c for _m, c, _n in rows], [c for c, _ in bc.MISSIONS])
        for mid, code, n in rows:
            self.assertEqual(int(mid), ids_by_code[code])
            arr = [int(x) for x in re.search(r'kReachSquads_%s\[\] = \{([^}]*)\}' % code, HOSTILE_H).group(1).split(',')]
            self.assertEqual((len(arr), arr), (int(n), sorted(set(arr))))
            by_index = {s['index']: s for s in ACTORS[code]['squads']}
            for i in arr:
                self.assertEqual(by_index[i]['class'], 'hostile')
                self.assertTrue(any(not c['crewless'] for c in by_index[i]['designer_cells']))
            for s in ACTORS[code]['squads']:   # no hostile squad with a real character is missing
                if s['class'] == 'hostile' and any(not c['crewless'] for c in s['designer_cells']):
                    self.assertIn(s['index'], arr)
        self.assertNotIn('5080', [m for m, _c, _n in rows])

    def test_telemetry_squads_are_hostile(self):   # 12-06 Nightfall session: the sq= of died events (hex) that the DLL must count
        m30 = {s['index'] for s in ACTORS['m30']['squads'] if s['class'] == 'hostile'}
        for sq in (0x3e, 0xa, 0xb, 0xc, 0x3f, 0x8c, 0x70):
            self.assertIn(sq, m30)


class Source(unittest.TestCase):
    def test_only_unit_die_deaths_and_erase_worker_erases_are_sent(self):
        self.assertIn('if (kind == reach::DeathKind::Kill) why = CountActor(true, handle, a, ekf);', SRC)
        self.assertIn('if (fromWorker) why = CountActor(false, handle, a, 0);', SRC)
        self.assertEqual(SRC.count('CountActor('), 3)
        self.assertIn('const bool fromWorker = eraseRet != 0 && ret == eraseRet;', SRC)
        self.assertEqual(SRC.count('Orig<DiedFn>(P_DIED)(handle)'), 1)
        self.assertEqual(SRC.count('Orig<Fn4>(P_DELETE)'), 3)   # the two early-return paths and the main one: one call per path

    def test_game_won_untouched_and_no_new_stores(self):
        self.assertIn('Orig<Fn4>(P_WON)(a1, a2, a3, a4)', SRC)
        self.assertNotIn('const_cast', SRC)
        self.assertIn('constexpr int kHookCount = P_RESET_MAP;', SRC)


if __name__ == '__main__':
    unittest.main()
