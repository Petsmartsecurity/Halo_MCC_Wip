"""Halo: Reach skull table (PLAN 8.REACH.SK3): tools/reach/build_skulls.py -> data/reach/skulls.json -> the apworld data module and the shared C++ header.
Frozen ids (released ids only grow), committed outputs current, the three outputs agree, and (with the MCC install) the careerdb menu order."""
import importlib.util, json, os, pathlib, re, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
TOOLS = ROOT / 'tools' / 'reach'


def load(name):
    spec = importlib.util.spec_from_file_location('reach_' + name, TOOLS / (name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


B, A, H = load('build_skulls'), load('gen_apworld_skulls'), load('gen_shared_skulls')
JSON = ROOT / 'data' / 'reach' / 'skulls.json'
APW = ROOT / 'mcc-ap' / 'apworld' / 'halo_mcc' / 'data' / 'reach_skull_data.py'
HDR = ROOT / 'mcc-ap' / 'HaloAP_Shared' / 'shared' / 'reach_skull_map.h'
MCC = pathlib.Path(os.environ.get('MCC_DIR', r'D:/Games/steamapps/common/Halo The Master Chief Collection'))

# FROZEN: index -> (name, MCC bit, scoring). Item id 96000 + bit, run-check location id 600100 + index. Engine ids are H (settled by the observe session) and may change.
FROZEN = {1: ('Bandana', 2, False), 2: ('Black Eye', 3, True), 3: ('Blind', 4, True), 4: ('Catch', 7, True), 5: ('Cowbell', 8, False), 6: ('Famine', 11, True),
          7: ('Fog', 13, True), 8: ('Grunt Birthday Party', 16, False), 9: ('Iron', 18, True), 10: ('IWHBYD', 19, False), 11: ('Mythic', 23, True),
          12: ('Thunderstorm', 34, True), 13: ('Tilt', 35, True), 14: ('Tough Luck', 36, True)}


class TestTable(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads(JSON.read_text(encoding='utf-8'))

    def test_frozen_ids(self):
        got = {s['i']: (s['name'], s['bit'], s['scoring']) for s in self.doc['skulls']}
        self.assertEqual(got, FROZEN)
        for s in self.doc['skulls']:
            self.assertEqual((s['item_id'], s['run_id']), (96000 + s['bit'], 600100 + s['i']))
            self.assertEqual(s['item'], f"{s['name']} Skull (Halo Reach)")
            self.assertEqual(s['run_location'], f"Skull Run - {s['name']} (Halo Reach)")
        self.assertEqual(len({s['engine'] for s in self.doc['skulls']}), 14)
        self.assertTrue(all(0 <= s['engine'] < 41 for s in self.doc['skulls']))   # engine skull ids 0..40 (reach-skulls.md 1.1); Boots Off The Ground (40) is never ours
        self.assertNotIn(40, {s['engine'] for s in self.doc['skulls']})

    def test_committed_outputs_current(self):
        self.assertEqual(JSON.read_bytes(), B.render(B.build()))
        self.assertEqual(APW.read_bytes(), A.render(self.doc))
        self.assertEqual(HDR.read_bytes(), H.render(self.doc))
        for p in (JSON, APW, HDR):
            self.assertNotIn(b'\r', p.read_bytes())
        self.assertTrue(HDR.read_bytes().isascii())
        for script, args in ((TOOLS / 'build_skulls.py', [JSON]), (TOOLS / 'gen_apworld_skulls.py', [JSON, APW]), (TOOLS / 'gen_shared_skulls.py', [JSON, HDR])):
            r = subprocess.run([sys.executable, '-I', str(script), *map(str, args), '--check'], capture_output=True)
            self.assertEqual(r.returncode, 0, r.stdout)

    def test_check_detects_drift(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 'x.json'
            p.write_bytes(JSON.read_bytes() + b' ')
            r = subprocess.run([sys.executable, '-I', str(TOOLS / 'build_skulls.py'), str(p), '--check'], capture_output=True)
            self.assertEqual(r.returncode, 1)

    def test_header_rows_match_the_json(self):
        rows = re.findall(r'\{(\d+), (\d+), (\d+), (true|false), (\d+)LL, "([^"]+)"\}', HDR.read_text(encoding='utf-8'))
        self.assertEqual([(int(i), int(b), int(e), s == 'true', int(r), n) for i, b, e, s, r, n in rows],
                         [(s['i'], s['bit'], s['engine'], s['scoring'], s['run_id'], s['name']) for s in self.doc['skulls']])
        self.assertIn('kReachSkullItemBase = 96000', HDR.read_text(encoding='utf-8'))
        self.assertIn('kReachSkullRunBase = 600100', HDR.read_text(encoding='utf-8'))

    def test_research_bit_table(self):
        # reach-skulls.md 2.3 `kReachSkullBits` (H until the observe session): MCC bit -> engine id
        want = {2: 18, 3: 1, 4: 10, 7: 3, 8: 11, 11: 5, 13: 4, 16: 12, 18: 0, 19: 13, 23: 8, 34: 6, 35: 7, 36: 2}
        self.assertEqual({s['bit']: s['engine'] for s in self.doc['skulls']}, want)

    def test_no_id_collisions_with_other_blocks(self):
        for s in self.doc['skulls']:
            self.assertLess(s['item_id'], 100000)          # items below the location blocks
            self.assertTrue(600100 < s['run_id'] < 601000)  # below the first mission block (601000), above B + 0


@unittest.skipUnless((MCC / 'data' / 'careerdb' / 'careerdb.xml').exists(), 'MCC install not found')
class TestCareerdb(unittest.TestCase):
    def test_menu_order_and_exclusions(self):
        text = (MCC / 'data' / 'careerdb' / 'careerdb.xml').read_text(encoding='utf-8', errors='replace')
        reach = text[text.index('<HaloReach>'):]
        sk = reach[reach.index('<Skulls>'):reach.index('</Skulls>')]
        ids = re.findall(r'<Skull id="_skull_(\w+)"', sk)
        self.assertEqual(ids[-1], 'boots_off_the_ground')   # the 15th, never an item
        norm = lambda n: re.sub(r'[^a-z]', '', n.lower().replace('bandana', 'bandanna'))
        self.assertEqual([norm(n) for n in ids[:-1]], [norm(v[0]) for _i, v in sorted(FROZEN.items())])


class TestQaFixesPins(unittest.TestCase):
    """8.REACH.SK QA fixes: source pins for what a native test cannot see."""
    def test_decide_reads_force_once(self):
        src = (ROOT / 'mcc-ap' / 'HaloAP_DLL' / 'hooks' / 'reach_skull_logic.h').read_text(encoding='utf-8')
        body = src[src.index('inline ForceStatus Decide('):src.index('inline int FilterRunIndices')]
        self.assertEqual(body.count('.Force()'), 1)   # QA m7

    def test_detour_filters_run_indices_by_lock_state(self):
        src = (ROOT / 'mcc-ap' / 'HaloAP_DLL' / 'hooks' / 'reach_observe.cpp').read_text(encoding='utf-8')
        self.assertIn('FilterRunIndices(', src)   # QA m1
        self.assertIn('g_lockWrote.store(sf.status == reachskull::ForceStatus::Written', src)

    def test_launcher_treats_junk_config_as_off(self):
        src = (ROOT / 'mcc-ap' / 'HaloAP_launcher' / 'main.cpp').read_text(encoding='utf-8')
        self.assertIn('kReachSkullForceKey, 1, 0, 2, 0, &forceJunk', src)   # QA m2
        self.assertIn('kReachSkullRunKey, 1, 0, 1, 0, &runsJunk', src)


if __name__ == '__main__':
    unittest.main()
