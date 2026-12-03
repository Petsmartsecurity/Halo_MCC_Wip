"""ADR-008: the DeathLink kill line (kCeKillLine in deathlink_logic.h) is checked by the `effect-commands` gate against halo1.dll's script
table (tools/h1/check_effect_commands.py check_deathlink). These tests pin the line, its self-checking shape, and that the checker rejects
unguarded or malformed variants (the live-DLL ones are skipped without an MCC install)."""
import pathlib, re, sys, unittest

ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / 'tools/h1'))
import check_effect_commands as g  # noqa: E402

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


if __name__ == '__main__':
    unittest.main()
