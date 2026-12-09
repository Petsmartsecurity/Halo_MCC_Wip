"""8.REACH.FX FX.R0: the Reach effect-command gate (tools/reach/check_effect_commands.py) and the ties between the Reach cells of
effect_table.h, the apworld mirror (EFFECT_SUPPORT) and the Reach timed-skull table of skull_live_logic.h."""
import importlib.util, json, pathlib, re, sys, unittest

ROOT = pathlib.Path(__file__).parents[1]
_spec = importlib.util.spec_from_file_location('reach_check_effect_commands', ROOT / 'tools/reach/check_effect_commands.py')
g = importlib.util.module_from_spec(_spec)
sys.modules['reach_check_effect_commands'] = g
_spec.loader.exec_module(g)

TABLE = ROOT / 'mcc-ap/HaloAP_DLL/hooks/effect_table.h'
SKULLS = ROOT / 'mcc-ap/HaloAP_DLL/hooks/skull_live_logic.h'
DLL = pathlib.Path('D:/Games/steamapps/common/Halo The Master Chief Collection/haloreach/haloreach.dll')
BASE = ROOT / 'data/reach/effect_commands.json'
GUARD = '(if (not (game_is_cooperative)) %s)'
P = '(unit (list_get (players) 0))'


def rows():
    return [r for r in g.h1.parse_table(TABLE.read_text(encoding='utf-8')) if r['game'] == 'reach']


class TestTableTies(unittest.TestCase):
    def test_the_reach_slots_are_the_tier_a_set(self):
        # FX.R1: Medkit, Invulnerable, Moon Gravity, Shields Down (HaloScript); FX.R2 adds the six timed skulls. Not Reach: weapon drops, grenades, ammo,
        # overshield, camo (no HaloScript route, QUESTIONS #38 f), the retired slots, Tilt.
        self.assertEqual({r['id'] for r in rows()}, {81001, 81011, 81013, 81101, 81012, 81014, 81108, 81109, 81110, 81112})
        self.assertEqual({r['id'] for r in rows() if r['apply'].startswith('skull:')}, {81012, 81014, 81108, 81109, 81110, 81112})
        by = {r['id']: r for r in rows()}
        self.assertEqual(by[81011]['undo'], GUARD % '(object_can_take_damage (players))')
        self.assertEqual(by[81013]['undo'], GUARD % '(physics_constants_reset)')
        self.assertEqual(by[81101]['apply'].count('|'), 1)                  # Shields Down: the shield, then the stun, as two posts (QUESTIONS #38 b)
        self.assertIn('object_set_shield_stun', by[81101]['apply'].split('|')[1])
        self.assertTrue(by[81001]['apply'].endswith('9999 9999))'))

    def test_apworld_support_mirror_has_reach_exactly_where_there_is_a_cell(self):
        src = (ROOT / 'mcc-ap/apworld/halo_mcc/items.py').read_text(encoding='utf-8')
        block = src[src.index('EFFECT_SUPPORT'):src.index('EFFECT_BY_NAME')]
        support = {int(i): set(re.findall(r'"(\w+)"', g)) for i, g in re.findall(r'(\d+): \{([^}]*)\}', block)}
        self.assertEqual({i for i, s in support.items() if 'REACH' in s}, {r['id'] for r in rows()})

    def test_reach_cells_are_guarded_haloscript_or_skull_cells(self):
        for r in rows():
            for c in (r['apply'], r['undo']):
                if not c:
                    continue
                if c.startswith('skull:'):
                    continue
                for stmt in c.split('|'):
                    self.assertTrue(stmt.startswith('(if (not (game_is_cooperative)) ') and stmt.endswith(')'), (r['id'], stmt))
                    self.assertNotIn('cheat_', stmt)                 # the Reach cheat_* globals have no engine storage (research 4.2)
                    self.assertTrue(stmt.isascii() and ';' not in stmt and '"' not in stmt and len(stmt) < 200, stmt)
            self.assertEqual(bool(r['undo']), r['ms'] > 0, r['id'])
            self.assertNotIn(r['id'], (81111, 81104, 81105, 81002))   # no Tilt, nothing retired
            self.assertNotIn('|', r['undo'])

    def test_skull_cells_match_the_skull_table(self):
        skulls = g.skull_table(SKULLS.read_text(encoding='utf-8'))
        self.assertEqual(set(skulls), {'bandana', 'grunt_birthday_party', 'famine', 'black_eye', 'catch', 'blind'})
        for r in rows():
            if r['apply'].startswith('skull:'):
                name = r['apply'][6:]
                self.assertIn(name, skulls, r['id'])
                self.assertEqual((r['undo'], r['group']), (r['apply'] + ':off', 'skull_' + name))
                self.assertGreater(r['ms'], 0)

    def test_engine_ids_equal_the_generated_skull_catalog(self):
        text = SKULLS.read_text(encoding='utf-8')
        cat = g.json_skull_ids(ROOT / 'data/reach/skulls.json')
        for name, (eid, ident) in g.skull_table(text).items():
            self.assertEqual(cat[name.replace('_', ' ')], eid, name)
            self.assertTrue(ident.startswith('skull_'))


@unittest.skipUnless(DLL.exists(), 'MCC haloreach.dll not installed')
class TestGateAgainstTheDll(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.img = g.h2.Image(DLL.read_bytes())   # the name lookups are the slow part: one Image for every test

    def problems(self, apply, undo='', ms=0, group='', skulls=None, line=None):
        row = dict(id=1, name='x', trap=False, ms=ms, group=group, game='reach', apply=apply, undo=undo)
        return g.check([row], self.img, skulls, line)[1]

    def test_the_table_passes_and_matches_the_baseline(self):
        text = SKULLS.read_text(encoding='utf-8')
        resolved, errors = g.check(g.h1.parse_table(TABLE.read_text(encoding='utf-8')), self.img, g.skull_table(text) or None, g.skull_line(text),
                                   g.json_skull_ids(ROOT / 'data/reach/skulls.json'))
        self.assertEqual(errors, [])
        self.assertEqual(resolved, json.loads(BASE.read_text(encoding='utf-8')))
        self.assertEqual(resolved['begin']['flags'], 2)
        self.assertEqual(resolved['unit']['flags'], 2)
        self.assertEqual(resolved['skull_enable']['args'][1], 5)            # (skull enum, bool)
        self.assertEqual(resolved['list_get']['ret'], 0x47)                 # object; unit 0x48, object_list 0x20: derived, not hard-coded, by the gate

    def test_the_intended_cells_pass(self):
        ok = [GUARD % f'(unit_set_current_vitality {P} 9999 9999)',
              GUARD % '(object_cannot_take_damage (players))', GUARD % '(object_can_take_damage (players))',
              GUARD % '(physics_set_gravity 0.4)', GUARD % '(physics_constants_reset)',
              GUARD % '(object_set_shield (list_get (players) 0) 0)', GUARD % '(object_set_shield_stun (list_get (players) 0) 5)',
              GUARD % '(begin (object_set_shield (list_get (players) 0) 0) (object_set_shield_stun (list_get (players) 0) 5))']
        for cmd in ok:
            self.assertEqual(self.problems(cmd), [], cmd)
        self.assertEqual(self.problems(ok[5] + '|' + ok[6]), [])            # Shields Down: two statements, posted one after the other

    def test_mutations_are_rejected(self):
        bad = {
            'unguarded': f'(unit_set_current_vitality {P} 9999 9999)',
            'wrong guard': '(if (game_is_cooperative) (physics_constants_reset))',
            'else branch': GUARD[:-1] % '(physics_constants_reset)' + ' (physics_constants_reset))',
            'two statements in one': '(begin ' + GUARD % '(physics_constants_reset)' + ')',
            'unit_kill': GUARD % f'(unit_kill {P})',
            'damage_': GUARD % '(damage_object x y)',
            'set': GUARD % '(set cheat_deathless_player true)',
            'stub (no-op evaluator)': GUARD % '(cheat_all_weapons)',
            'unknown function': GUARD % '(no_such_function 1)',
            'too many arguments': GUARD % f'(unit_set_current_vitality {P} 9999 9999 1)',
            'too few arguments': GUARD % '(physics_set_gravity)',
            'unit where an object_list is wanted': GUARD % f'(object_cannot_take_damage {P})',
            'object_list where an object is wanted': GUARD % '(object_set_shield (players) 0)',
            'bool where a real is wanted': GUARD % '(physics_set_gravity true)',
            'real where a short is wanted': GUARD % '(object_set_shield (list_get (players) 0.5) 0)',
            'bare name': GUARD % '(physics_set_gravity moon)',
            'unbalanced': '(if (not (game_is_cooperative)) (physics_constants_reset)',
            'a semicolon': GUARD % '(physics_constants_reset) ; x',
        }
        for why, cmd in bad.items():
            self.assertTrue(self.problems(cmd), why)

    def test_row_shape_rules(self):
        one = GUARD % '(physics_constants_reset)'
        self.assertTrue(self.problems(one, undo=''  , ms=30000, group='g'))      # timed without an undo
        self.assertTrue(self.problems(one, undo=one))                             # a one-shot with an undo
        self.assertTrue(self.problems(one, undo=one, ms=1000))                    # timed without a group
        self.assertTrue(self.problems(one, undo=one + '|' + one, ms=1000, group='g'))   # an undo is one statement
        self.assertTrue(self.problems('native:sniper_drop'))                      # no Reach natives

    SK = {'famine': (5, 'skull_famine'), 'blind': (10, 'skull_blind')}
    LINE = '(if (not (game_is_cooperative)) (skull_enable %s %s))'

    def test_skull_rows_and_line(self):
        ok = dict(apply='skull:famine', undo='skull:famine:off', ms=30000, group='skull_famine', skulls=self.SK, line=self.LINE)
        self.assertEqual(self.problems(**ok), [])
        self.assertTrue(self.problems(**{**ok, 'apply': 'skull:tilt', 'undo': 'skull:tilt:off'}))     # not in the table
        self.assertTrue(self.problems(**{**ok, 'undo': ''}))
        self.assertTrue(self.problems(**{**ok, 'undo': 'skull:famine'}))
        self.assertTrue(self.problems(**{**ok, 'undo': 'skull:blind:off'}))
        self.assertTrue(self.problems(**{**ok, 'group': 'gravity'}))
        self.assertTrue(self.problems(**{**ok, 'ms': 0}))
        self.assertTrue(self.problems(**{**ok, 'skulls': {'famine': (6, 'skull_famine')}}))           # wrong engine id (the name sits at index 5)
        self.assertTrue(self.problems(**{**ok, 'skulls': {'famine': (5, 'skull_fog')}}))              # wrong identifier for the id
        self.assertTrue(self.problems(**{**ok, 'skulls': {'famine': (5, 'skull_nonexistent')}}))      # not in the engine's table
        self.assertTrue(self.problems(**{**ok, 'line': '(skull_enable %s %s)'}))                      # unguarded
        self.assertTrue(self.problems(**{**ok, 'line': '(if (not (game_is_cooperative)) (skull_enable %s))'}))
        self.assertTrue(self.problems(**{**ok, 'line': '(if (not (game_is_cooperative)) (skull_enable %s 1))'}))   # a short is not a bool
        self.assertTrue(self.problems(**{**ok, 'line': None}))                                        # no line constant at all

    def test_a_json_disagreement_is_rejected(self):
        errs = g.check([], self.img, self.SK, self.LINE, {'famine': 5, 'blind': 11})[1]
        self.assertTrue([e for e in errs if 'skulls.json' in e])
        self.assertEqual(g.check([], self.img, self.SK, self.LINE, {'famine': 5, 'blind': 10})[1], [])


if __name__ == '__main__':
    unittest.main()
