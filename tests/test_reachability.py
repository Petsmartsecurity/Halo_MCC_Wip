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
    'a10/counts': {'kind': 'kill_counts', 'mission': 'a10', 'normal': 143, 'legendary': 148},  # no id, never a check
    'a30/ms/10': {'kind': 'milestone', 'mission': 'a30', 'threshold': 10, 'id': 9},
}
VARIANTS = {'a10': {'7': 'grunt'}}
HV = {'a10': {7, 9}}  # hostile countable variants (PLAN 5.6); 3 = a friendly variant

def ev(kind, **kw):
    return dict(ev=kind, mission='a10', **kw)

def death(enc, sq, ah, el=None, et=None, **kw):
    d = ev('death', enc=enc, sq=sq, ah=ah, variant=kw.pop('variant', 7), gen=kw.pop('gen', 1), **kw)
    if el is not None:
        d.update(el=el, et=et)
    return d

class Reachability(unittest.TestCase):
    def test_statuses(self):
        events = [ev('mission_load', gen=1),
                  death(0, 0, '0x1', el=2, et=3), ev('squad', enc=0, sq=0, living=1, spawned=2),
                  death(0, 0, '0x2', el=1, et=3), ev('squad', enc=0, sq=0, living=0, spawned=2),
                  death(1, 0, '0x3', el=2, et=3, variant=9), ev('squad', enc=1, sq=0, living=2, spawned=3),
                  ev('erase', enc=0, sq=1, variant=9, ah='0x4', gen=1), ev('squad', enc=0, sq=1, living=0, spawned=1),
                  death(5, 5, '0x5', el=0, et=1, variant=3)]    # ally variant in a non-catalog squad: ignored everywhere
        out, kills = r.fold(events, CAT, VARIANTS, HV)
        self.assertEqual(out['a10/sq/0.0/e0.g'], 'seen')
        # squad 0.1 was emptied by an erase: erases count as kills (QUESTIONS #9), so its wipe check fires
        self.assertEqual(out['a10/sq/0.1/e0.el'], 'seen')
        # squad 0.0 wiped but encounter living never reached 0 (squad 0.1 still up): partial, not seen
        self.assertEqual(out['a10/enc/0/e0'], 'partial')
        self.assertEqual(out['a10/sq/1.0/e1.g'], 'partial')
        self.assertEqual(out['a10/enc/1/e1'], 'partial')
        self.assertEqual(out['a10/ms/2'], 'seen')
        self.assertEqual(out['a10/ms/10'], 'not_seen')
        self.assertEqual(out['a10/sp/grunt'], 'seen')

        self.assertEqual(out['a30/ms/10'], 'untested')
        self.assertNotIn('a10/counts', out)
        self.assertEqual(kills, {'a10': {'raw': 4, 'unique': 4, 'counted': 4}})   # the erase counts; the friendly-variant death does not


    def test_species_seen_from_migrated_squad(self):
        # 5.6 QA: species follow the launcher (any counted kill of the variant), not the death-time squad
        events = [ev('mission_load', gen=1), death(7, 40, '0x9')]   # grunt in an empty destination squad
        out, _ = r.fold(events, CAT, VARIANTS, HV)
        self.assertEqual(out['a10/sp/grunt'], 'seen')
    def test_counted_kills_by_actor_variant(self):
        # ADR-003 amendment 2: counted by hostile variant, regardless of squad (migration destination, -1/-1)
        hv = {'a10': {7}}
        events = [ev('mission_load', gen=1),
                  death(0, 0, '0x1'),                         # hostile variant in a catalog squad
                  death(77, 3, '0x2'),                        # hostile variant in an empty destination squad
                  death(-1, -1, '0x3'),                       # enc/sq = -1
                  ev('erase', enc=-1, sq=-1, variant=7, ah='0x4', gen=1),
                  death(0, 0, '0x5', variant=9),              # friendly variant inside a catalog squad
                  death(0, 0, '0x6', ekf='0x20'),             # scripted unit_kill
                  death(0, 0, '0x1')]                         # same actor again
        _, kills = r.fold(events, CAT, VARIANTS, hv)
        self.assertEqual(kills['a10']['counted'], 4)
        self.assertEqual(kills['a10']['unique'], 2)           # the old squad-gated count only sees catalog squads
        _, kills = r.fold(events, CAT, VARIANTS)
        self.assertEqual(kills['a10']['counted'], 0)          # no variant sets given: nothing is hostile

    def test_encounter_seen_needs_el_zero(self):
        events = [ev('mission_load', gen=1), death(0, 0, '0x1', el=1, et=3), death(0, 1, '0x2', el=0, et=3)]
        out, _ = r.fold(events, CAT, VARIANTS)
        self.assertEqual(out['a10/enc/0/e0'], 'seen')

    def test_scripted_unit_kill_is_not_a_kill(self):
        # QA n2: ekf 0x20 = scripted unit_kill; it must not count, and must not make its squad "wiped"
        events = [ev('mission_load', gen=1), death(0, 0, '0x1', ekf='0x20'),
                  ev('squad', enc=0, sq=0, living=0, spawned=1, gen=1)]
        out, kills = r.fold(events, CAT, VARIANTS)
        self.assertEqual(kills['a10']['raw'], 0)
        self.assertEqual(out['a10/sq/0.0/e0.g'], 'not_seen')
        # unreadable flags (0xff) still count as a normal death
        out, kills = r.fold([ev('mission_load', gen=1), death(0, 0, '0x1', ekf='0xff')], CAT, VARIANTS)
        self.assertEqual(kills['a10']['raw'], 1)

    def test_dedupe_by_ah_within_gen(self):
        events = [ev('mission_load', gen=1)] + [death(0, 0, '0x1') for _ in range(5)] + [death(0, 0, '0x2')]
        out, kills = r.fold(events, CAT, VARIANTS)
        self.assertEqual(kills['a10'], {'raw': 6, 'unique': 2, 'counted': 0})
        self.assertEqual(out['a10/ms/2'], 'seen')
        # same handle in a new gen (new mission load) is a different actor
        events += [ev('mission_load', gen=2), death(0, 0, '0x1', gen=2)]
        _, kills = r.fold(events, CAT, VARIANTS)
        self.assertEqual(kills['a10']['unique'], 3)

    def test_pipe_disconnect_makes_mission_untested(self):
        events = [ev('mission_load', gen=1), death(0, 0, '0x1'), dict(ev='pipe', state='disconnected', gen=1),
                  ev('mission_end', gen=1, reason='won')]
        out, _ = r.fold(events, CAT, VARIANTS)
        self.assertEqual(out['a10/sq/0.0/e0.g'], 'untested')
        self.assertEqual(out['a10/ms/2'], 'untested')
        # a drop as the log's last event is the player quitting mid-mission: keep the partial data
        events = [ev('mission_load', gen=1), death(0, 0, '0x1'), dict(ev='pipe', state='disconnected', gen=1)]
        out, _ = r.fold(events, CAT, VARIANTS)
        self.assertEqual(out['a10/sq/0.0/e0.g'], 'partial')
        # ...but only for that log: a later line in the same file voids it
        events.append(dict(ev='pipe', state='connected', gen=1))
        out, _ = r.fold(events, CAT, VARIANTS)
        self.assertEqual(out['a10/sq/0.0/e0.g'], 'untested')
        # a disconnect after mission_end does not matter
        events = [ev('mission_load', gen=1), death(0, 0, '0x1'), ev('mission_end', gen=1, reason='won'),
                  dict(ev='pipe', state='disconnected', gen=1)]
        out, _ = r.fold(events, CAT, VARIANTS)
        self.assertEqual(out['a10/sq/0.0/e0.g'], 'partial')

    def test_h2_lines_are_ignored(self):
        base = [ev('mission_load', gen=1), death(0, 0, '0x1', el=0, et=1), ev('squad', enc=0, sq=0, living=0, spawned=1)]
        h2 = [dict(ev='h2', t=5, gen=1, msg='MISSION_LOAD 03a_oldmombasa'), dict(ev='h2', t=6, gen=1, msg='kill ah=0x1')]
        want = r.fold(base, CAT, VARIANTS, HV)
        self.assertEqual(r.fold(h2[:1] + base[:2] + h2[1:] + base[2:] + h2, CAT, VARIANTS, HV), want)

    def test_bad_lines_are_skipped(self):
        import tempfile, io, contextlib
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / 'x.jsonl').write_text('{"ev":"death","mission":"a10","enc":0,"sq":0}\nnot json\n\n', encoding='utf-8')
            with contextlib.redirect_stderr(io.StringIO()):
                events = list(r.load_events(d))
        self.assertEqual(len(events), 1)

if __name__ == '__main__':
    unittest.main()
