import json, sys, unittest, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / 'tools' / 'h1'))
import build_catalog as bc

G, M, E, F = r'characters\grunt\grunt minor', r'characters\marine\marine', r'characters\elite\elite minor', \
    r'characters\floodcombat_human\floodcombat_human'
MON = r'characters\monitor\monitor'
INF = r'characters\flood_infection\flood_infection'
TEAMS = {G: 'covenant', M: 'human', E: 'covenant', F: 'flood', MON: 'sentinel', INF: 'flood'}

def sq(name, actor, n, overrides=(), locs=1, insane=None):
    return {'name': name, 'actor': actor, 'normal': n, 'insane': n if insane is None else insane,
            'starting_locations': locs, 'loc_actor_overrides': list(overrides)}

def actors(encs, mission='a10'):
    return {mission: {'actor_teams': TEAMS, 'encounters': [{'name': en, 'squads': s} for en, s in encs]}}

def live(cat):
    return {k: v for k, v in cat.items() if not v.get('retired')}

class Catalog(unittest.TestCase):
    def test_ids_follow_adr_blocks_and_skip_friendlies(self):
        cat = bc.build(actors([('e0', [sq('g', G, 4), sq('m', M, 2)]), ('e1', [sq('el', E, 1)])]), {})
        ids = {k: v['id'] for k, v in cat.items() if 'id' in v}
        self.assertEqual(ids['a10/enc/0/e0'], 1_010_010_000)
        self.assertEqual(ids['a10/enc/1/e1'], 1_010_010_001)
        self.assertEqual(sorted(i for k, i in ids.items() if '/sq/' in k), [1_010_011_000, 1_010_011_001])
        self.assertFalse(any(k.endswith('.m') for k in ids), 'friendly squad must not become a check')

    def test_override_only_hostile_squad_is_a_check(self):
        # QA M1: squad actor is None, actors come only from per-location overrides
        cat = bc.build(actors([('flood', [sq('f', None, 4, overrides=[F, F], locs=2)])]), {})
        self.assertIn('a10/sq/0.0/flood.f', cat)
        self.assertIn('a10/enc/0/flood', cat)

    def test_mixed_overrides_count_both_actor_types(self):
        cat = bc.build(actors([('e', [sq('mix', G, 6, overrides=[E], locs=3)])]), {})
        self.assertEqual(sorted(v['species'] for v in cat.values() if v['kind'] == 'species'), ['elite', 'grunt'])

    def test_append_only_never_renumbers(self):
        first = bc.build(actors([('e0', [sq('g', G, 4)]), ('e1', [sq('el', E, 1)])]), {})
        # a squad inserted earlier shifts e0.g's index: its key changes, so the old key retires
        second = bc.build(actors([('e0', [sq('new', E, 2), sq('g', G, 4)]), ('e1', [sq('el', E, 1)])]), first)
        for k, v in first.items():
            if 'id' not in v:
                continue
            self.assertEqual(second[k]['id'], v['id'], f'{k} must keep its ID (live or retired)')
        self.assertTrue(second['a10/sq/0.0/e0.g']['retired'])
        moved = second['a10/sq/0.1/e0.g']['id']
        self.assertNotEqual(moved, first['a10/sq/0.0/e0.g']['id'], 'retired ID must not be reused')
        self.assertEqual(len({v['id'] for v in second.values() if 'id' in v}), len([v for v in second.values() if 'id' in v]), 'IDs must be unique')

    def test_inserting_an_encounter_does_not_crash(self):
        # QA M5: encounter IDs used to equal the index, so an insert collided with the retired key
        first = bc.build(actors([('a', [sq('g', G, 4)]), ('b', [sq('g', G, 4)])]), {})
        second = bc.build(actors([('new', [sq('g', G, 4)]), ('a', [sq('g', G, 4)]), ('b', [sq('g', G, 4)])]), first)
        self.assertEqual(len({v['id'] for v in second.values() if 'id' in v}), len([v for v in second.values() if 'id' in v]))

    def test_rebuild_is_idempotent(self):
        a = actors([('e0', [sq('g', G, 30), sq('z', G, 0, insane=2)])])
        first = bc.build(a, {})
        self.assertEqual(bc.build(a, first), first)

    def test_removed_key_is_retired_not_reused(self):
        first = bc.build(actors([('e0', [sq('g', G, 4), sq('g2', G, 4)])]), {})
        second = bc.build(actors([('e0', [sq('g', G, 4)])]), first)
        gone = set(first) - set(live(second))
        self.assertTrue(gone and all(second[k]['retired'] for k in gone))

    def test_normal_zero_squads_are_flagged(self):
        cat = bc.build(actors([('e0', [sq('leg', G, 0, insane=3)])]), {})
        self.assertTrue(cat['a10/sq/0.0/e0.leg']['normal_zero'])

    def test_no_threshold_milestones_but_counts_entry(self):
        cat = bc.build(actors([('e0', [sq('g', G, 30, insane=40)])]), {})
        self.assertFalse([k for k, v in cat.items() if v['kind'] == 'milestone'])
        self.assertEqual(cat['a10/counts'], {'kind': 'kill_counts', 'mission': 'a10', 'normal': 30, 'legendary': 40})
        self.assertNotIn('id', cat['a10/counts'])
        self.assertTrue(all(1_010_019_000 <= v['id'] <= 1_010_019_999 for v in cat.values() if v['kind'] == 'species'))

    def test_old_milestones_retire_and_counts_survive_rebuild(self):
        old = {'a10/ms/10': {'kind': 'milestone', 'mission': 'a10', 'threshold': 10, 'name': '10 kills', 'id': 1_010_019_000}}
        a = actors([('e0', [sq('g', G, 30)])])
        cat = bc.build(a, old)
        self.assertTrue(cat['a10/ms/10']['retired'])
        self.assertEqual(cat['a10/ms/10']['id'], 1_010_019_000)
        self.assertNotIn(1_010_019_000, {v['id'] for k, v in cat.items() if k != 'a10/ms/10' and 'id' in v},
                         'a retired ID must not be reused')
        self.assertEqual(bc.build(a, cat), cat)
        self.assertEqual(json.loads(bc.dumps(cat)), cat)

    def test_counts_use_hostile_filter(self):
        cat = bc.build(actors([('e0', [sq('g', G, 5, insane=9), sq('m', M, 7), sq('i', INF, 50)]),
                               ('e1', [sq('s', MON, 3)])]), {})
        self.assertEqual((cat['a10/counts']['normal'], cat['a10/counts']['legendary']), (5, 9))

    def test_species_first_kill(self):
        cat = bc.build(actors([('e0', [sq('g', G, 5), sq('el', E, 1)])]), {})
        self.assertEqual(sorted(v['species'] for v in cat.values() if v['kind'] == 'species'), ['grunt'])

    def test_unkillable_monitor_never_becomes_a_check(self):
        cat = bc.build(actors([('e0', [sq('spark', MON, 5)]), ('e1', [sq('g', G, 5)])]), {})
        self.assertFalse(any('monitor' in k or 'e0' in k for k in cat), sorted(cat))

    def test_swarm_infection_forms_never_become_checks(self):
        # they die through the swarm path, which the kill hook can't see (Phase 3 QA #2)
        cat = bc.build(actors([('e0', [sq('inf', INF, 40)]), ('e1', [sq('g', G, 30)])]), {})
        self.assertFalse(any('e0' in k or 'flood_infection' in k for k in cat), sorted(cat))
        self.assertEqual(cat['a10/counts']['normal'], 30)  # the infection forms add nothing

    def test_ids_fit_signed_int32(self):
        cat = bc.build(actors([('e0', [sq('g', G, 30)])]), {})
        self.assertTrue(all(0 < v['id'] < 2**31 for v in cat.values() if 'id' in v))

    def test_old_ids_outside_blocks_are_rejected(self):
        # QA minor 10: an old-scheme (101xxx) catalog must not be carried forward silently
        with self.assertRaises(ValueError):
            bc.build(actors([('e0', [sq('g', G, 4)])]),
                     {'a10/enc/0/e0': {'kind': 'encounter', 'mission': 'a10', 'encounter': 0, 'id': 101100}})

    def test_block_overflow_is_an_error(self):
        many = [('e%d' % i, [sq('g', G, 1)]) for i in range(1001)]
        with self.assertRaises(ValueError):
            bc.build(actors(many), {})

if __name__ == '__main__':
    unittest.main()
