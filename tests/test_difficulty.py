import pathlib, sys, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools' / 'h1'))
import difficulty as d
import kill_basis as kb
import reachability as r

TEAMS = {m: {} for m in kb.CAMPAIGN}


def ev(ev_, gen, f='f1', **kw):
    return dict({'_file': f, 'ev': ev_, 'gen': gen}, **kw)


def run(gen, diff, kills, f='f1', complete=True, mission='a10'):
    load = ev('mission_load', gen, f, mission=mission)
    if diff is not None:
        load['difficulty'] = diff
    out = [load] + [ev('death', gen, f, mission=mission, ah=a, variant=10, ekf=0) for a in range(kills)]
    if complete:
        out.append(ev('mission_end', gen, f, mission=mission, reason='won'))
    return out


class TestDifficulty(unittest.TestCase):
    def test_names(self):
        g = lambda v: d.run_difficulty({'difficulty': v} if v is not None else {})
        self.assertEqual([g(None), g('Heroic'), g(3), g(1), g(0), g(7), g(''), g(True)],
                         ['normal', 'heroic', 'legendary', 'normal', 'easy', '7', 'normal', 'normal'])

    def test_filter_keeps_non_run_events(self):
        events = [ev('session', 0)] + run(1, None, 2) + run(2, 'legendary', 3, f='f2')
        self.assertEqual(len(d.filter_events(events, 'normal')), 1 + 4)
        self.assertEqual({e['_file'] for e in d.filter_events(events, 'legendary') if e['ev'] != 'session'}, {'f2'})


class TestBasis(unittest.TestCase):
    def build(self, events):
        kb_hostile = {'a10': {10}}
        runs = kb.runs(events, kb_hostile)
        return runs

    def test_runs_carry_difficulty(self):
        r_ = self.build(run(1, None, 2) + run(1, 'legendary', 5, f='f2'))
        self.assertEqual(r_[('f1', 1)]['difficulty'], 'normal')
        self.assertEqual(r_[('f2', 1)]['difficulty'], 'legendary')

    def test_build_groups_by_difficulty_and_keeps_normal_basis(self):
        import json
        teams = json.loads((ROOT / 'data' / 'h1' / 'variant_teams.json').read_text(encoding='utf-8'))
        base = kb.build(list(kb.load_events(ROOT / 'data' / 'h1' / 'telemetry')), teams)
        # the Normal logs carry no difficulty field; the 2026-11-28 Legendary logs only add by_difficulty
        self.assertEqual({m for m, v in base.items() if 'by_difficulty' in v}, {'a30', 'c10', 'c20', 'd20'})
        self.assertTrue(all(set(v['by_difficulty']) == {'legendary'} for v in base.values() if 'by_difficulty' in v))
        self.assertTrue(all(x.get('difficulty') in (None, 'legendary') for v in base.values() for x in v['runs']))
        self.assertEqual({m: base[m]['basis'] for m in ('a30', 'c10', 'c20', 'b40', 'd20')},
                         {'a30': 166, 'c10': 169, 'c20': 484, 'b40': 384, 'd20': 356})  # Normal basis unchanged

    def test_legendary_run_never_touches_normal_basis(self):
        hostile = {'a10': {10}}
        events = run(1, None, 4) + run(1, 'legendary', 9, f='f2') + run(2, 'heroic', 6, f='f2')
        runs = kb.runs(events, hostile)
        # emulate build() on a synthetic hostile set
        saved = kb.hostile_variants
        kb.hostile_variants = lambda t: {10} if t == 'a10-team' else set()
        try:
            out = kb.build(events, {m: ('a10-team' if m == 'a10' else {}) for m in kb.CAMPAIGN})
        finally:
            kb.hostile_variants = saved
        self.assertEqual(out['a10']['basis'], 4)
        self.assertEqual(out['a10']['by_difficulty'], {'legendary': {'basis': 9, 'swarm_basis': 0},
                                                       'heroic': {'basis': 6, 'swarm_basis': 0}})
        self.assertEqual([x.get('difficulty') for x in out['a10']['runs']], [None, 'legendary', 'heroic'])
        self.assertEqual(len(runs), 3)

    def test_incomplete_other_difficulty_run_gives_no_basis(self):
        saved = kb.hostile_variants
        kb.hostile_variants = lambda t: {10}
        try:
            out = kb.build(run(1, 'legendary', 9, complete=False), {m: 'x' for m in kb.CAMPAIGN})
        finally:
            kb.hostile_variants = saved
        self.assertNotIn('by_difficulty', out['a10'])
        self.assertEqual(out['a10']['basis'], 0)


class TestReachabilityFold(unittest.TestCase):
    CAT = {'a10/milestone/2': {'kind': 'milestone', 'mission': 'a10', 'threshold': 2}}

    def fold(self, events, diff):
        return r.fold(d.filter_events(events, diff), self.CAT, {}, {'a10': {10}})

    def test_runs_fold_separately(self):
        events = run(1, None, 1) + run(1, 'legendary', 3, f='f2')
        st, kills = self.fold(events, 'normal')
        self.assertEqual(st['a10/milestone/2'], 'not_seen')
        self.assertEqual(kills['a10']['counted'], 1)
        st, kills = self.fold(events, 'legendary')
        self.assertEqual(kills['a10']['counted'], 3)

    def test_no_field_equals_unfiltered(self):
        events = run(1, None, 3)
        self.assertEqual(self.fold(events, 'normal'), r.fold(events, self.CAT, {}, {'a10': {10}}))


if __name__ == '__main__':
    unittest.main()
