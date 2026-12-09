"""CE effect items (ADR-005): the apworld table (items.py), the DLL table (effect_table.h) and the launcher id range
(effect_cursor.h) must agree, and the command checker (tools/h1/check_effect_commands.py) must really reject bad names."""
import ast, pathlib, re, sys, unittest

ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / 'tools/h1'))
import check_effect_commands as cec  # noqa: E402

TABLE = ROOT / 'mcc-ap/HaloAP_DLL/hooks/effect_table.h'
DLL = pathlib.Path('D:/Games/steamapps/common/Halo The Master Chief Collection/halo1/halo1.dll')


def apworld_effects():
    """{id: (name, classification word, weight)} read from items.py without importing Archipelago."""
    src = (ROOT / 'mcc-ap/apworld/halo_mcc/items.py').read_text(encoding='utf-8')
    block = src[src.index('CE_EFFECT_ITEMS'):src.index('EFFECT_BY_NAME')]
    return {int(i): (n, c, int(w)) for n, i, c, w in re.findall(r'\("([^"]+)", (\d+), ItemClassification\.(\w+), (\d+)\)', block)}


def apworld_support():
    """{slot id: set of game codes} from items.py EFFECT_SUPPORT (one `id: {"CE"},` line per slot)."""
    src = (ROOT / 'mcc-ap/apworld/halo_mcc/items.py').read_text(encoding='utf-8')
    block = src[src.index('EFFECT_SUPPORT'):src.index('EFFECT_BY_NAME')]
    return {int(i): set(re.findall(r'"(\w+)"', g)) for i, g in re.findall(r'(\d+): \{([^}]*)\}', block)}


def apworld_retired():
    """{id: (name, classification word)} from items.py CE_EFFECT_RETIRED."""
    src = (ROOT / 'mcc-ap/apworld/halo_mcc/items.py').read_text(encoding='utf-8')
    block = src[src.index('CE_EFFECT_RETIRED'):src.index('CE_EFFECT_ITEMS')]
    return {int(i): (n, c) for n, i, c in re.findall(r'"([^"]+)": \((\d+), ItemClassification\.(\w+)\)', block)}


class TestEffectTable(unittest.TestCase):
    def setUp(self):
        self.rows = cec.parse_table(TABLE.read_text(encoding='utf-8'))

    def test_rows_parsed(self):
        text = TABLE.read_text(encoding='utf-8')
        slots, cells = cec.parse_slots(text), cec.parse_cells(text)
        self.assertEqual(len(slots) + len(cells), len(re.findall(r'^\s*\{\s*\d{5},', text, re.M)))
        self.assertEqual(len(self.rows), len(cells))                       # every cell has its slot
        self.assertEqual(len({s['id'] for s in slots}), len(slots))
        self.assertEqual(len({(c['id'], c['game']) for c in cells}), len(cells))
        self.assertGreaterEqual(len(self.rows), 7)

    def test_effect_support_equals_dll_cells(self):
        # ADR-006 4: the apworld's completeness rule reads EFFECT_SUPPORT; it must be exactly the games that have a cell
        cells = {}
        for c in cec.parse_cells(TABLE.read_text(encoding='utf-8')):
            cells.setdefault(c['id'], set()).add(c['game'].upper())
        self.assertEqual(apworld_support(), cells)
        self.assertLessEqual(set(apworld_effects()), set(cells))          # every generated item has a cell somewhere

    def test_dll_table_matches_apworld(self):
        ap = apworld_effects()
        retired = apworld_retired()
        # every generated item has a DLL row; a DLL row is a generated item or a retired one kept so older seeds still apply it
        # (81104 / 81105, QUESTIONS #15); 81002 is retired with no row
        dll = {r['id'] for r in self.rows}
        self.assertLessEqual(set(ap), dll)
        self.assertLessEqual(dll - set(ap), set(retired))
        ap = {**{i: (n, c, 0) for i, (n, c) in retired.items()}, **ap}
        for r in self.rows:
            name, cls, _ = ap[r['id']]
            self.assertTrue(name.endswith(r['name']) or r['name'] in name, (name, r['name']))
            self.assertEqual(r['trap'], cls == 'trap', r['id'])
            self.assertTrue(name.startswith('Trap: ' if r['trap'] else 'Effect: '), name)
            if r['ms']:
                self.assertIn(f"({r['ms'] // 1000} s)", name)

    def test_ids_in_launcher_range_and_scheme(self):
        h = (ROOT / 'mcc-ap/HaloAP_launcher/effect_cursor.h').read_text(encoding='utf-8')
        lo = int(re.search(r'kEffectIdFirst = (\d+)', h).group(1))
        hi = int(re.search(r'kEffectIdLast = (\d+)', h).group(1))
        self.assertEqual((lo, hi), (81000, 81999))   # 80000 + game 1 (CE) * 1000
        for r in self.rows:
            k = r['id'] - 81000
            self.assertTrue((101 <= k <= 199) if r['trap'] else (1 <= k <= 99), r['id'])
        ids = [r['id'] for r in cec.parse_slots(TABLE.read_text(encoding='utf-8'))]   # slots are unique; a slot has one cell per game
        self.assertEqual(len(ids), len(set(ids)))

    def test_no_collision_with_other_item_blocks(self):
        from_py = ROOT / 'mcc-ap/apworld/halo_mcc/data/constants.py'
        self.assertTrue(from_py.exists())
        for r in self.rows:
            self.assertFalse(90000 < r['id'] <= 90023 or r['id'] % 1000 == 0 and 100000 <= r['id'], r['id'])

    def test_no_arbitrary_text_in_commands(self):
        for r in self.rows:
            for c in (r['apply'], r['undo']):
                self.assertTrue(c == '' or re.fullmatch(r'native:[a-z_]+', c) or re.fullmatch(r'skull:[a-z_]+(:off)?', c) or
                                (c.startswith('(') and c.endswith(')') and c.count('(') == c.count(')')), c)
                self.assertLess(len(c), 200)
                self.assertTrue(c.isascii() and '"' not in c and ';' not in c, c)

    def test_native_rows_use_known_ops(self):
        # phase B: "native:<op>" rows carry no HaloScript; every op must be in effect_native_logic.h and be a one-shot
        logic = (ROOT / 'mcc-ap/HaloAP_DLL/hooks/effect_native_logic.h').read_text(encoding='utf-8')
        ops = cec.native_ops(logic)
        self.assertGreaterEqual(len(ops), 9)
        natives = [r for r in self.rows if r['apply'].startswith('native:')]
        self.assertEqual({r['id'] for r in natives}, {81003, 81004, 81005, 81006, 81007, 81008, 81009, 81010, 81101})
        for r in natives:
            self.assertIn(r['apply'][7:], ops, r['id'])
            self.assertEqual((r['undo'], r['ms'], r['group']), ('', 0, ''), r['id'])
        self.assertEqual(len({r['apply'] for r in natives}), len(natives), 'two items share one op')
        self.assertEqual(ops, {r['apply'][7:] for r in natives}, 'an op without an item (or the reverse)')

    def test_every_timed_group_has_one_undo(self):
        undo = {}
        for r in self.rows:
            if r['ms']:
                self.assertEqual(undo.setdefault((r['game'], r['group']), r['undo']), r['undo'], r['group'])   # per game: H2 undoes differ from CE's


LOGIC_SKULL = ROOT / 'mcc-ap/HaloAP_DLL/hooks/skull_live_logic.h'


class TestSkullRows(unittest.TestCase):
    """F2b: `skull:<name>` cells agree with kSkulls, carry their own non-empty `:off` undo, and the checker rejects mutations."""

    def setUp(self):
        self.rows = [r for r in cec.parse_table(TABLE.read_text(encoding='utf-8')) if r['apply'].startswith('skull:')]
        self.skulls = cec.skull_table(LOGIC_SKULL.read_text(encoding='utf-8'))

    def test_table_rows(self):
        self.assertEqual({r['id'] for r in self.rows}, {81012, 81014, 81108, 81109, 81110, 81112})  # 81012 = Bandana since playtest R1
        self.assertEqual(set(self.skulls), {'bandana', 'grunt_birthday_party', 'famine', 'black_eye', 'catch', 'blind'})
        self.assertEqual(self.skulls['famine'], (4, 'famine'))
        self.assertEqual(self.skulls['bandana'], (14, 'bandanna'))   # the engine spells it with two n
        for r in self.rows:
            name = r['apply'][6:]
            self.assertIn(name, self.skulls)
            self.assertEqual((r['undo'], r['group'], r['game']), (r['apply'] + ':off', 'skull_' + name, r['game']))
            self.assertIn(r['game'], ('ce', 'h2', 'reach'))   # F3b + FX.R2: each skull slot has a CE, an H2 and a Reach cell
            self.assertGreater(r['ms'], 0)
        self.assertEqual(sorted((r['id'], r['game']) for r in self.rows), sorted((i, g) for i in (81012, 81014, 81108, 81109, 81110, 81112) for g in ('ce', 'h2', 'reach')))
        self.assertNotIn(81111, {r['id'] for r in cec.parse_table(TABLE.read_text(encoding='utf-8'))})  # no Tilt

    def test_structural_mutations_rejected(self):
        pe = TestChecker._tiny_pe()
        base = dict(id=81108, name='Famine', trap=True, game='ce', apply='skull:famine', undo='skull:famine:off', ms=30000, group='skull_famine')

        def errs(**kw):
            return [e for e in cec.check([dict(base, **kw)], pe, None, self.skulls)[1] if 'is not a global' not in e]
        self.assertEqual(errs(), [])
        self.assertTrue(errs(apply='skull:tilt', undo='skull:tilt:off'))       # unknown skull
        self.assertTrue(errs(undo=''))                                         # an empty undo arms no timer
        self.assertTrue(errs(undo='skull:famine'))                             # the undo must be the :off form
        self.assertTrue(errs(undo='skull:blind:off'))                          # ... of the SAME skull
        self.assertTrue(errs(ms=0))
        self.assertTrue(errs(group='gravity'))
        self.assertTrue(cec.check([dict(base)], pe, None, None)[1])            # no kSkulls table at all

    @unittest.skipUnless(DLL.exists(), 'MCC halo1.dll not installed')
    def test_engine_has_every_skull_global(self):
        dll = DLL.read_bytes()
        for r in self.rows:
            self.assertEqual(cec.check([r], dll, None, self.skulls)[1], [], r['id'])
        bad = dict(self.skulls, famine=(4, 'famine_x'))                        # a build that renamed the engine global
        self.assertTrue(cec.check([self.rows[0]] if self.rows[0]['apply'] == 'skull:famine' else [r for r in self.rows if r['apply'] == 'skull:famine'], dll, None, bad)[1])


class TestChecker(unittest.TestCase):
    def test_tokens(self):
        heads, sets, others = cec.tokens('(set cheat_x true)')
        self.assertEqual((heads, sets, others), ({'set'}, {'cheat_x'}, set()))
        heads, sets, others = cec.tokens('(unit_set_current_vitality (unit (list_get (players) 0)) 9999 9999)')
        self.assertEqual(heads, {'unit_set_current_vitality', 'unit', 'list_get', 'players'})
        self.assertEqual(others, set())

    def test_synthetic_image(self):
        # a minimal PE-like blob is overkill: check the row parser and error paths with a crafted table instead
        rows = cec.parse_table('{ 81001, "A", false, 0, "" },\n{ 81001, Game::Ce, "(f 1)", "(g)" },')
        self.assertEqual((rows[0]['undo'], rows[0]['game'], rows[0]['name']), ('(g)', 'ce', 'A'))
        _, errors = cec.check(rows, self._tiny_pe())
        self.assertTrue(any('not a function' in e for e in errors))
        self.assertTrue(any('one-shot must not' in e for e in errors))

    @staticmethod
    def _tiny_pe():
        import struct
        b = bytearray(0x400)
        struct.pack_into('<I', b, 0x3C, 0x80)
        b[0x80:0x84] = b'PE\0\0'
        struct.pack_into('<H', b, 0x80 + 6, 1)           # one section
        struct.pack_into('<H', b, 0x80 + 20, 0xF0)       # optional header size
        struct.pack_into('<Q', b, 0x80 + 24 + 24, 0x180000000)
        h = 0x80 + 24 + 0xF0
        b[h:h + 8] = b'.rdata\0\0'
        struct.pack_into('<IIII', b, h + 8, 0x400, 0x1000, 0x400, 0)
        struct.pack_into('<I', b, h + 36, 0x40000040)
        return bytes(b)




class TestTypeCheck(unittest.TestCase):
    def test_parse_sexpr(self):
        self.assertEqual(cec.parse_sexpr('(a (b 1) 2)'), ['a', ['b', '1'], '2'])
        for bad in ('(a', 'a)', '(a))', '(a) b', ''):
            with self.assertRaises(ValueError, msg=bad):
                cec.parse_sexpr(bad)

    def test_other_games_cells_are_ignored(self):
        pe = TestChecker._tiny_pe()
        text = '{ 81001, "A", false, 0, "" },\n{ 81001, Game::H2, "(no_such_function 1)", "" },'
        rows = cec.parse_table(text)
        self.assertEqual(rows[0]['game'], 'h2')
        self.assertEqual(cec.check(rows, pe)[1], [])                              # not checked against halo1.dll
        self.assertTrue(cec.check([dict(rows[0], game='ce')], pe)[1])             # the same cell as CE is

    def test_native_rows_checked_without_the_dll(self):
        pe = TestChecker._tiny_pe()
        row = dict(id=81003, name='x', apply='native:sniper_drop', undo='', ms=0, group='', trap=False)
        self.assertEqual(cec.check([row], pe, {'sniper_drop'})[1], [])
        self.assertTrue(cec.check([row], pe, {'other'})[1])                       # unknown op
        self.assertTrue(cec.check([row], pe, None)[1])                            # no op table at all
        self.assertTrue(cec.check([dict(row, ms=5000, undo='native:x')], pe, {'sniper_drop'})[1])  # a native row must be a one-shot
        self.assertTrue(cec.check([dict(row, group='g')], pe, {'sniper_drop'})[1])

    @unittest.skipUnless(DLL.exists(), 'MCC halo1.dll not installed')
    def test_mutations_rejected_against_the_script_table(self):
        dll = DLL.read_bytes()

        def problems(cmd):
            row = dict(id=1, name='x', apply=cmd, undo='', ms=0, group='', trap=False)
            return cec.check([row], dll)[1]
        P = '(unit (list_get (players) 0))'
        self.assertEqual(problems('(object_set_shield (list_get (players) 0) 0)'), [])  # still a valid HS line (no item uses it now)
        self.assertEqual(problems(f'(unit_set_current_vitality {P} 9999 9999)'), [])
        self.assertEqual(problems('(physics_set_gravity 2.0)'), [])
        for bad in (f'(object_set_shield {P} 1 2 3)', '(set cheat_infinite_ammo 0.5)', '(game_speed 0.5', f'(unit_kill {P})',
                    '(game_speed true)', '(object_set_shield 1 0)', '(physics_set_gravity)', '(damage_object x y)', '(set game_speed 1)'):
            self.assertTrue(problems(bad), bad)


if __name__ == '__main__':
    unittest.main()
