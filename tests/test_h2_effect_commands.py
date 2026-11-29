"""F3a: the H2 effect-command gate (tools/h2/check_effect_commands.py) and the ties between the H2 cells, the apworld mirror and the
mission list in h2_observe_logic.h."""
import json, pathlib, re, sys, unittest

ROOT = pathlib.Path(__file__).parents[1]
import importlib.util  # noqa: E402  (tools/h1 and tools/h2 both have a check_effect_commands.py: load this one under its own name)
_spec = importlib.util.spec_from_file_location('h2_check_effect_commands', ROOT / 'tools/h2/check_effect_commands.py')
g = importlib.util.module_from_spec(_spec)
sys.modules['h2_check_effect_commands'] = g
_spec.loader.exec_module(g)

TABLE = ROOT / 'mcc-ap/HaloAP_DLL/hooks/effect_table.h'
LOGIC = ROOT / 'mcc-ap/HaloAP_DLL/hooks/h2_observe_logic.h'
SKULLS = ROOT / 'mcc-ap/HaloAP_DLL/hooks/skull_live_logic.h'
DLL = pathlib.Path('D:/Games/steamapps/common/Halo The Master Chief Collection/halo2/halo2.dll')
BASE = ROOT / 'data/halo2/effect_commands.json'


def rows():
    return [r for r in g.h1.parse_table(TABLE.read_text(encoding='utf-8')) if r['game'] == 'h2']


class TestTableTies(unittest.TestCase):
    def test_h2_slots_are_the_four_haloscript_ones_and_the_six_skulls(self):
        self.assertEqual({r['id'] for r in rows()}, {81001, 81011, 81013, 81101, 81012, 81014, 81108, 81109, 81110, 81112})
        self.assertEqual({r['id'] for r in rows() if r['apply'].startswith('skull:')}, {81012, 81014, 81108, 81109, 81110, 81112})
        self.assertFalse([r for r in rows() if r['id'] == 81111])     # Tilt: absent from H2
        for r in rows():
            self.assertTrue(r['apply'].startswith(('(', 'skull:')), r)
            self.assertEqual(bool(r['undo']), r['ms'] > 0)
            self.assertNotIn('cheat_', r['apply'] + r['undo'])        # the H2 cheat globals have no engine storage

    def test_saved_mask_bits_match_the_frozen_skull_catalog(self):
        """F3b QA m1: kH2SkullBits (id -> MCC mask bit, from 0x38a00) == data/halo2/skulls.json for every skull cell."""
        text = SKULLS.read_text(encoding='utf-8')
        block = text[text.index('kH2SkullBits[]'):]
        bits = {int(i): int(b) for i, b in re.findall(r'\{\s*(\d+),\s*(\d+)\s*\}', block[:block.index('};')])}
        cat = {c['n']: c['bit'] for c in json.loads((ROOT / 'data/halo2/skulls.json').read_text(encoding='utf-8'))['catalog']}
        skulls = g.skull_table(text)
        self.assertEqual(set(bits), {i for i, _ in skulls.values()})
        for sid, bit in bits.items():
            self.assertEqual(cat[sid], bit, sid)

    def test_shields_down_includes_the_stun_and_deathless_targets_all_players(self):
        by = {r['id']: r for r in rows()}
        self.assertIn('object_set_shield_stun', by[81101]['apply'])   # QA m9
        self.assertEqual(by[81011]['apply'], '(object_cannot_take_damage (players))')
        self.assertEqual(by[81011]['undo'], '(object_can_take_damage (players))')
        self.assertEqual(by[81013]['undo'], '(physics_constants_reset)')

    def test_campaign_codes_equal_missions_json_and_conflict_maps_are_campaign_maps(self):
        text = LOGIC.read_text(encoding='utf-8')
        block = text[text.index('kCampaignCodes[]'):]
        codes = re.findall(r'"([0-9a-z_]+)"', block[:block.index('};')])
        want = [m['code'] if 'code' in m else m['name'] for m in json.loads((ROOT / 'data/halo2/missions.json').read_text(encoding='utf-8'))['missions']]
        self.assertEqual(sorted(codes), sorted(want))
        tbl = TABLE.read_text(encoding='utf-8')
        maps = re.findall(r'"([0-9a-z_]+)"', tbl[tbl.index('kH2GravityConflictMaps'):].split('};')[0])
        self.assertEqual(maps, ['01b_spacestation', '04b_floodlab'])
        self.assertLessEqual(set(maps), set(codes))


@unittest.skipUnless(DLL.exists(), 'MCC halo2.dll not installed')
class TestGateAgainstTheDll(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dll = DLL.read_bytes()

    def problems(self, apply, undo='', ms=0, group='', skulls=None):
        row = dict(id=1, name='x', trap=False, ms=ms, group=group, game='h2', apply=apply, undo=undo)
        return g.check([row], self.dll, skulls)[1]

    def test_the_table_passes_and_matches_the_baseline(self):
        sym = json.loads((ROOT / 'data/halo2/h2_symbols.json').read_text(encoding='utf-8'))
        resolved, errors = g.check(g.h1.parse_table(TABLE.read_text(encoding='utf-8')), self.dll, g.skull_table(SKULLS.read_text(encoding='utf-8')), sym['skullArray'])
        self.assertEqual(errors, [])
        self.assertEqual(resolved['@skull_array'], sym['skullArray'])      # the array hook-symbols pins from skull_active_query
        self.assertEqual(resolved, json.loads(BASE.read_text(encoding='utf-8')))
        self.assertEqual(resolved['begin']['flags'], 2)               # QA m2: flags are recorded, not asserted to be 0
        self.assertEqual(resolved['unit']['flags'], 2)
        self.assertEqual(resolved['physics_set_gravity']['flags'], 0)

    def test_valid_forms(self):
        P = '(unit (list_get (players) 0))'
        self.assertEqual(self.problems(f'(unit_set_current_vitality {P} 9999 9999)'), [])
        self.assertEqual(self.problems('(object_cannot_take_damage (players))'), [])
        self.assertEqual(self.problems('(object_set_shield (list_get (players) 0) 0)'), [])
        self.assertEqual(self.problems('(physics_set_gravity 0.4)', '(physics_constants_reset)', 30000, 'gravity'), [])

    def test_mutations_rejected(self):
        P = '(unit (list_get (players) 0))'
        for bad in ('(set cheat_deathless_player true)',                # no engine storage in H2
                    '(set cheat_infinite_ammo true)',
                    '(object_cannot_take_damage (list_get (players) 0))',  # object where an object_list is expected
                    '(object_cannot_take_damage)', '(object_cannot_take_damage (players) (players))',
                    '(physics_set_gravity true)', '(physics_set_gravity (players))',
                    '(no_such_function 1)', f'(unit_kill {P})', '(ai_kill_all)', '(sleep 30)', '(sleep_until true)',  # deny list / latent
                    '(unit_set_current_vitality 1 2 3)', '(begin)', '(begin (physics_set_gravity 0.4)', '(game_speed 0.5)',
                    'native:sniper_drop', 'skull:famine', '(physics_constants_reset); (x)'):
            self.assertTrue(self.problems(bad), bad)
        self.assertTrue(self.problems('(physics_set_gravity 0.4)', '', 30000, 'gravity'))      # timed without undo
        self.assertTrue(self.problems('(physics_set_gravity 0.4)', '(physics_constants_reset)', 30000, ''))   # timed without group
        self.assertTrue(self.problems('(physics_constants_reset)', '(physics_constants_reset)', 0, ''))      # one-shot with undo

    def test_skull_rows(self):
        S = g.skull_table(SKULLS.read_text(encoding='utf-8'))
        self.assertEqual({n: i for n, (i, _) in S.items()},
                         {'bandana': 15, 'grunt_birthday_party': 1, 'famine': 4, 'black_eye': 8, 'catch': 9, 'blind': 6})
        ok = lambda n: self.problems('skull:' + n, 'skull:' + n + ':off', 30000, 'skull_' + n, S)
        for n in S:
            self.assertEqual(ok(n), [], n)
        self.assertTrue(self.problems('skull:tilt', 'skull:tilt:off', 30000, 'skull_tilt', S))              # not in the table
        self.assertTrue(self.problems('skull:famine', '', 30000, 'skull_famine', S))                        # undo must be non-empty
        self.assertTrue(self.problems('skull:famine', 'skull:blind:off', 30000, 'skull_famine', S))         # undo of another skull
        self.assertTrue(self.problems('skull:famine', 'skull:famine:off', 30000, 'gravity', S))             # group = skull_<name>
        self.assertTrue(self.problems('skull:famine', 'skull:famine:off', 0, 'skull_famine', S))            # timed
        self.assertTrue(self.problems('skull:famine', 'skull:famine:off', 30000, 'skull_famine'))           # no table given
        self.assertTrue(self.problems('native:sniper_drop'))

    def test_skull_ids_are_checked_against_the_engine_globals(self):
        S = g.skull_table(SKULLS.read_text(encoding='utf-8'))
        img = g.Image(self.dll)
        errors = []
        g.check_skulls(img, S, '0x15f25f0', errors)
        self.assertEqual(errors, [])
        for mutate in ({**S, 'blind': (7, 'blind')},                 # wrong id
                       {**S, 'blind': (6, 'blindx')},                # no such global
                       {**S, 'blind': (99, 'blind')}):               # outside the array
            errors = []
            g.check_skulls(img, mutate, '0x15f25f0', errors)
            self.assertTrue(errors, mutate['blind'])
        errors = []
        g.check_skulls(img, S, '0x15f2600', errors)                  # array differs from the pinned query load
        self.assertTrue(errors)

    def test_stub_evaluators_are_rejected(self):
        img = g.Image(self.dll)
        stubs = [n for n in ('hud_show_ammo', 'game_difficulty', 'cheat_all_weapons') if any(e.stub for e in img.entries(n))]
        self.assertTrue(stubs, 'no known stub name found in this build')
        for n in stubs:
            self.assertTrue(any('stub' in e for e in g.check([dict(id=1, name='x', trap=False, ms=0, group='', game='h2', apply=f'({n})', undo='')], self.dll)[1]), n)

    def test_ce_cells_are_ignored(self):
        row = dict(id=1, name='x', trap=False, ms=0, group='', game='ce', apply='(no_such_function 1)', undo='')
        self.assertEqual(g.check([row], self.dll)[1], [])


if __name__ == '__main__':
    unittest.main()
