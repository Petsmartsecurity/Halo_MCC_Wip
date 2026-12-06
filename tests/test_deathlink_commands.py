"""ADR-008: the DeathLink kill line (kCeKillLine in deathlink_logic.h) is checked by the `effect-commands` gate against halo1.dll's script
table (tools/h1/check_effect_commands.py check_deathlink). These tests pin the line, its self-checking shape, and that the checker rejects
unguarded or malformed variants (the live-DLL ones are skipped without an MCC install)."""
import pathlib, re, sys, unittest

ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / 'tools/h1'))
sys.path.insert(0, str(ROOT / 'tools/shared'))
import check_effect_commands as g  # noqa: E402
import check_deathlink_commands as gc  # noqa: E402

LOGIC = ROOT / 'mcc-ap/HaloAP_DLL/hooks/deathlink_logic.h'
DLL = pathlib.Path('D:/Games/steamapps/common/Halo The Master Chief Collection/halo1/halo1.dll')
LINE = '(if (> (unit_get_health (unit (list_get (players) 0))) 0) (unit_kill (unit (list_get (players) 0))))'


def with_line(line):
    return 'constexpr const char* kCeKillLine =\n    "%s";\n' % line


class TestLine(unittest.TestCase):
    def test_header_has_the_fixed_line(self):
        m = g.DEATHLINK_LINE.search(LOGIC.read_text(encoding='utf-8'))
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), LINE)

    def test_unit_kill_is_not_allowed_in_an_effect_row(self):
        # the effect table's deny list is untouched: only check_deathlink passes allow=('unit_kill',)
        self.assertIn('unit_kill', g.DENY)

    def test_missing_line_is_an_error(self):
        res, errors = g.check_deathlink('nothing here', b'')
        self.assertTrue(errors)


@unittest.skipUnless(DLL.exists(), 'no MCC install')
class TestLive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dll = DLL.read_bytes()

    def test_the_line_passes_against_halo1(self):
        resolved, errors = g.check_deathlink(with_line(LINE), self.dll)
        self.assertEqual(errors, [])
        self.assertEqual({k: v for k, v in resolved.items()},
                         {k: 'function' for k in ('if', 'unit_get_health', 'unit', 'list_get', 'players', 'unit_kill')})

    def test_unguarded_kill_is_rejected(self):
        _, errors = g.check_deathlink(with_line('(unit_kill (unit (list_get (players) 0)))'), self.dll)
        self.assertTrue(any('health check' in e for e in errors))

    def test_kill_in_the_else_branch_or_without_health_is_rejected(self):
        for bad in ('(if (> 1 0) (unit_kill (unit (list_get (players) 0))))',
                    '(if (> (unit_get_health (unit (list_get (players) 0))) 0) (unit_kill (unit (list_get (players) 0))) (unit_kill (unit (list_get (players) 0))))'):
            _, errors = g.check_deathlink(with_line(bad), self.dll)
            self.assertTrue(errors, bad)

    def test_unknown_name_wrong_arity_and_bad_types_are_rejected(self):
        for bad in ('(if (> (unit_get_health_x (unit (list_get (players) 0))) 0) (unit_kill (unit (list_get (players) 0))))',
                    '(if (> (unit_get_health) 0) (unit_kill (unit (list_get (players) 0))))',
                    '(if (> (unit_get_health (unit (list_get (players) 0))) 0) (unit_kill 5))',
                    '(if (> (unit_get_health (unit (list_get (players) 0))) 0) (unit_kill (unit (list_get (players) 0)))',
                    '(if (unit_get_health (unit (list_get (players) 0))) (unit_kill (unit (list_get (players) 0))))'):
            _, errors = g.check_deathlink(with_line(bad), self.dll)
            self.assertTrue(errors, bad)

    def test_effect_rows_still_cannot_use_unit_kill(self):
        row = dict(id=1, game='ce', apply='(unit_kill (unit (list_get (players) 0)))', undo='', name='x', trap=False, ms=0, group='')
        _, errors = g.check([row], self.dll)
        self.assertTrue(any('deny list' in e for e in errors))


# ---- DL5a: the shared line of Halo 2 / Halo 3 / ODST / Reach (gate `deathlink-commands`, tools/shared/check_deathlink_commands.py) ----
INSTALL = pathlib.Path('D:/Games/steamapps/common/Halo The Master Chief Collection')
GEN = ('(if (and (not (game_is_cooperative)) (> (unit_get_health (unit (list_get (players) 0))) 0)) '
       '(unit_kill (unit (list_get (players) 0))))')


def with_gen(line):
    return 'constexpr const char* kGenKillLine =\n    "%s";\n' % line


class TestGenLineSource(unittest.TestCase):
    def test_header_has_the_fixed_shared_line(self):
        m = gc.GEN_LINE.search(LOGIC.read_text(encoding='utf-8'))
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), GEN)
        self.assertLess(len(GEN), 0x400)

    def test_the_fixed_line_has_exactly_the_expected_shape(self):
        self.assertEqual(g.parse_sexpr(GEN), gc.EXPECTED)

    def test_ce_line_is_untouched(self):
        self.assertEqual(g.DEATHLINK_LINE.search(LOGIC.read_text(encoding='utf-8')).group(1), LINE)

    def test_missing_line_is_an_error(self):
        _, errors = gc.check_gen('nothing here', b'', 'h2')
        self.assertTrue(errors)

    def test_the_gate_is_in_run_gates_and_covers_the_four_games(self):
        gates = (ROOT / 'tools/run-gates.ps1').read_text(encoding='utf-8')
        self.assertIn("Gate 'deathlink-commands'", gates)
        self.assertEqual([k for k, _ in gc.GAMES], ['h2', 'h3', 'odst', 'reach'])


def _dll(rel):
    return INSTALL / rel


@unittest.skipUnless(INSTALL.exists(), 'no MCC install')
class TestGenLive(unittest.TestCase):
    TYPES = {'h2': 0x33, 'h3': 0x42, 'odst': 0x44, 'reach': 0x48}   # the unit type id differs per game: derived by the gate, pinned here

    @classmethod
    def setUpClass(cls):
        cls.dlls = {k: gc.h2.Image(_dll(rel).read_bytes()) for k, rel in gc.GAMES}

    def test_the_line_passes_in_every_game(self):
        for game, dll in self.dlls.items():
            resolved, errors = gc.check_gen(with_gen(GEN), dll, game)
            self.assertEqual(errors, [], game)
            self.assertEqual(set(resolved), set(gc.NAMES), game)
            self.assertEqual(resolved['unit']['ret'], self.TYPES[game], game)
            self.assertEqual(resolved['unit_kill']['args'], [self.TYPES[game]], game)
            self.assertTrue(all(not v['stub'] for v in resolved.values()), game)

    def test_unguarded_or_misplaced_kill_is_rejected_everywhere(self):
        bad = ['(unit_kill (unit (list_get (players) 0)))',
               '(if (> (unit_get_health (unit (list_get (players) 0))) 0) (unit_kill (unit (list_get (players) 0))))',     # no co-op test
               '(if (not (game_is_cooperative)) (unit_kill (unit (list_get (players) 0))))',                              # no health check
               '(if (and (not (game_is_cooperative)) (> (unit_get_health (unit (list_get (players) 0))) 0)) '
               '(unit_kill (unit (list_get (players) 0))) (unit_kill (unit (list_get (players) 0))))',                    # else branch kills
               '(if (and (game_is_cooperative) (> (unit_get_health (unit (list_get (players) 0))) 0)) (unit_kill (unit (list_get (players) 0))))']  # kills IN co-op
        for game, dll in self.dlls.items():
            for line in bad:
                _, errors = gc.check_gen(with_gen(line), dll, game)
                self.assertTrue(errors, (game, line))

    def test_unknown_name_arity_types_unbalanced_and_semicolon_are_rejected(self):
        bad = [GEN.replace('unit_get_health', 'unit_get_health_x'),
               GEN.replace('(list_get (players) 0)', '(list_get (players))', 1),
               GEN.replace('(unit_kill (unit (list_get (players) 0)))', '(unit_kill 5)'),
               GEN.replace('(not (game_is_cooperative))', '(not 3)'),
               GEN[:-1],
               GEN.replace('0)) (unit_kill', '0)) ; (unit_kill')]
        for game, dll in self.dlls.items():
            for line in bad:
                _, errors = gc.check_gen(with_gen(line), dll, game)
                self.assertTrue(errors, (game, line))

    def test_a_type_id_of_another_game_is_caught(self):
        # the per-game derivation really reads the table: a table whose `unit` return differs from unit_kill's parameter is an error
        res, errors = gc.check_gen(with_gen(GEN), self.dlls['h3'], 'h3')
        self.assertEqual(errors, [])
        self.assertNotEqual(res['unit']['ret'], 0x33)   # Halo 2's id is not Halo 3's

    def test_baseline_matches(self):
        import json
        base = json.loads((ROOT / 'data/deathlink_commands.json').read_text(encoding='utf-8'))
        for game, dll in self.dlls.items():
            res, _ = gc.check_gen(with_gen(GEN), dll, game)
            self.assertEqual(base[game], res, game)

    def test_the_whole_gate_passes(self):
        self.assertEqual(gc.main([str(LOGIC), str(INSTALL), str(ROOT / 'data/deathlink_commands.json')]), 0)


if __name__ == '__main__':
    unittest.main()
