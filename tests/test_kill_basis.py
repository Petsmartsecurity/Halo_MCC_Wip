import json, pathlib, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools' / 'h1'))
import kill_basis as kb

TEAMS = ROOT / 'data' / 'h1' / 'variant_teams.json'
SCRIPT = ROOT / 'tools' / 'h1' / 'kill_basis.py'
HOSTILE = {'a10': {10, 11}, 'c20': {20}}


def load(mission, gen, f='f1'):
    return {'_file': f, 'ev': 'mission_load', 'gen': gen, 'mission': mission}


def death(mission, gen, ah, variant=10, f='f1', ev='death', ekf=0):
    return {'_file': f, 'ev': ev, 'gen': gen, 'mission': mission, 'ah': ah, 'variant': variant, 'ekf': ekf}


def end(mission, gen, f='f1', reason='won'):
    return {'_file': f, 'ev': 'mission_end', 'gen': gen, 'mission': mission, 'reason': reason}


def swarm(mission, gen, unit, f='f1', ekf=0):
    return {'_file': f, 'ev': 'swarm', 'gen': gen, 'mission': mission, 'unit': unit, 'ekf': ekf}


class TestRuns(unittest.TestCase):
    def runs(self, events):
        return kb.runs(events, HOSTILE)

    def test_per_run_not_union(self):
        # two sessions of one mission: a partial run (ah 1..3) and a complete run (ah 3..7): the union is 7, the basis 5
        ev = [load('a10', 1, 'f1')] + [death('a10', 1, a, f='f1') for a in (1, 2, 3)]
        ev += [load('a10', 1, 'f2')] + [death('a10', 1, a, f='f2') for a in (3, 4, 5, 6, 7)] + [end('a10', 1, 'f2')]
        out = kb.build(ev + [], {'a10': {'10': ['x\\grunt\\a', 'covenant']}} | {m: {} for m in kb.CAMPAIGN if m != 'a10'})
        self.assertEqual(out['a10']['basis'], 5)
        self.assertEqual([r['complete'] for r in out['a10']['runs']], [False, True])

    def test_partial_run_never_lowers_basis(self):
        ev = ([load('a10', 1)] + [death('a10', 1, a) for a in range(10)] + [end('a10', 1)]
              + [load('a10', 2)] + [death('a10', 2, a) for a in range(30)])  # a longer but unfinished run
        r = self.runs(ev)
        self.assertEqual({k: v['counted'] for k, v in r.items()}, {('f1', 1): 10, ('f1', 2): 30})
        best = max(v['counted'] for v in r.values() if v['complete'])
        self.assertEqual(best, 10)  # a partial run (even a bigger one) is not a basis

    def test_filters(self):
        ev = [load('a10', 1), death('a10', 1, 1), death('a10', 1, 1),            # same actor twice
              death('a10', 1, 2, ev='erase'),                                      # erase counts
              death('a10', 1, 3, ekf=0x20),                                        # scripted unit_kill: no
              death('a10', 1, 4, variant=99),                                      # not a hostile variant
              {'_file': 'f1', 'ev': 'death', 'gen': 1, 'mission': 'a10', 'variant': 10},  # no actor handle
              end('a10', 1, reason='quit')]
        r = self.runs(ev)[('f1', 1)]
        self.assertEqual((r['counted'], r['complete']), (2, False))

    def test_swarm_unique_units_and_scripted_excluded(self):
        ev = [load('c20', 1), swarm('c20', 1, 5), swarm('c20', 1, 5), swarm('c20', 1, 6), swarm('c20', 1, 7, ekf=0x20), end('c20', 1)]
        r = self.runs(ev)[('f1', 1)]
        self.assertEqual((r['swarm'], r['complete']), (2, True))

    def test_events_must_match_the_run_mission(self):
        ev = [load('a10', 1), death('c20', 1, 1, variant=20)]
        self.assertEqual(self.runs(ev)[('f1', 1)]['counted'], 0)


class TestCommitted(unittest.TestCase):
    def test_check_mode(self):
        out = ROOT / 'data' / 'h1' / 'kill_basis.json'
        tele = ROOT / 'data' / 'h1' / 'telemetry'
        r = subprocess.run([sys.executable, '-I', str(SCRIPT), str(tele), str(TEAMS), str(out), '--check'], capture_output=True)
        self.assertEqual(r.returncode, 0, r.stdout)
        with tempfile.TemporaryDirectory() as d:
            o = pathlib.Path(d) / 'b.json'
            run = lambda *a: subprocess.run([sys.executable, '-I', str(SCRIPT), str(tele), str(TEAMS), str(o), *a],
                                            capture_output=True).returncode
            self.assertEqual(run('--check'), 1)
            self.assertEqual(run(), 0)
            self.assertEqual(run('--check'), 0)
            o.write_bytes(o.read_bytes() + b' ')
            self.assertEqual(run('--check'), 1)

    def test_committed_values(self):
        d = json.loads((ROOT / 'data' / 'h1' / 'kill_basis.json').read_text(encoding='utf-8'))
        self.assertEqual(list(d), kb.CAMPAIGN)
        self.assertEqual(d['b40']['basis'], 384)
        self.assertTrue(all(v['basis'] > 0 for v in d.values()))
        self.assertEqual({m for m, v in d.items() if v['swarm_basis']}, {'c20', 'c40', 'd20', 'd40'})


if __name__ == '__main__':
    unittest.main()
