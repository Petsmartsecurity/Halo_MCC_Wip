import sys, unittest, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / 'tools' / 'h1'))
import reachability as r

CAT = {
    'a10/enc/0/e0': {'kind': 'encounter', 'mission': 'a10', 'encounter': 0, 'id': 1},
    'a10/sq/0.0/e0.g': {'kind': 'squad', 'mission': 'a10', 'encounter': 0, 'squad': 0, 'id': 2},
    'a10/sq/0.1/e0.el': {'kind': 'squad', 'mission': 'a10', 'encounter': 0, 'squad': 1, 'id': 3},
    'a10/enc/1/e1': {'kind': 'encounter', 'mission': 'a10', 'encounter': 1, 'id': 4},
    'a10/sq/1.0/e1.g': {'kind': 'squad', 'mission': 'a10', 'encounter': 1, 'squad': 0, 'id': 5},
    'a10/ms/10': {'kind': 'milestone', 'mission': 'a10', 'threshold': 10, 'id': 6},
    'a10/ms/2': {'kind': 'milestone', 'mission': 'a10', 'threshold': 2, 'id': 7},
    'a10/sp/grunt': {'kind': 'species', 'mission': 'a10', 'species': 'grunt', 'id': 8},
    'a30/ms/10': {'kind': 'milestone', 'mission': 'a30', 'threshold': 10, 'id': 9},
}
VARIANTS = {'a10': {'7': 'grunt'}}

def ev(kind, **kw):
    return dict(ev=kind, mission='a10', **kw)

class Reachability(unittest.TestCase):
    def test_statuses(self):
        events = [ev('mission_load'),
                  ev('death', enc=0, sq=0, variant=7), ev('squad', enc=0, sq=0, living=1, spawned=2),
                  ev('death', enc=0, sq=0, variant=7), ev('squad', enc=0, sq=0, living=0, spawned=2),
                  ev('death', enc=1, sq=0, variant=9), ev('squad', enc=1, sq=0, living=2, spawned=3),
                  ev('erase', enc=0, sq=1, variant=9), ev('squad', enc=0, sq=1, living=0, spawned=1)]
        out, kills = r.fold(events, CAT, VARIANTS)
        self.assertEqual(out['a10/sq/0.0/e0.g'], 'seen')
        # squad 0.1 was emptied by an erase, not a death: its wipe check would never fire in-game
        self.assertEqual(out['a10/sq/0.1/e0.el'], 'not_seen')
        self.assertEqual(out['a10/enc/0/e0'], 'seen')      # only squad 0 had deaths, and it was wiped
        self.assertEqual(out['a10/sq/1.0/e1.g'], 'partial')
        self.assertEqual(out['a10/enc/1/e1'], 'partial')
        self.assertEqual(out['a10/ms/2'], 'seen')
        self.assertEqual(out['a10/ms/10'], 'not_seen')
        self.assertEqual(out['a10/sp/grunt'], 'seen')
        self.assertEqual(out['a30/ms/10'], 'untested')
        self.assertEqual(kills, {'a10': 3})                 # erase is not a kill

    def test_bad_lines_are_skipped(self):
        import tempfile, io, contextlib
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / 'x.jsonl').write_text('{"ev":"death","mission":"a10","enc":0,"sq":0}\nnot json\n\n', encoding='utf-8')
            with contextlib.redirect_stderr(io.StringIO()):
                events = list(r.load_events(d))
        self.assertEqual(len(events), 1)

if __name__ == '__main__':
    unittest.main()
