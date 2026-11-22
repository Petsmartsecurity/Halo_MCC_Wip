"""The h2-symbols gate must fail when h2_observe.cpp's patterns, RIP offsets or call-site facts are wrong.
Skips without MCC."""
import os, pathlib, re, sys, unittest
ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / 'tools' / 'h2'))
import h2_symbols
DLL = pathlib.Path(os.environ.get('MCC_DIR', r'D:/Games/steamapps/common/Halo The Master Chief Collection')) / 'halo2' / 'halo2.dll'
SRC = ROOT / 'mcc-ap' / 'HaloAP_DLL' / 'hooks' / 'h2_observe.cpp'

@unittest.skipUnless(DLL.exists() and SRC.exists(), 'MCC or fork not present')
class H2Symbols(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dll = DLL.read_bytes()
        cls.text = SRC.read_text(encoding='utf-8')

    def run_on(self, text):
        pats, loads, sizes = h2_symbols.parse_source(text)
        out, errors = h2_symbols.resolve(self.dll, pats, loads, sizes)
        return out, errors, len(pats) + len(loads)

    def sub(self, pattern, repl):
        bad, n = re.subn(pattern, repl, self.text)
        self.assertEqual(n, 1, f'test setup: {pattern} not found')
        return bad

    def test_real_source_resolves_cleanly(self):
        out, errors, expected = self.run_on(self.text)
        self.assertEqual(errors, [])
        self.assertEqual(len(out), expected + 3)  # + killRet, loadRet, resetRet
        self.assertEqual(out['killRet'], '0x8f6bb4')
        self.assertEqual(out['loadRet'], '0x3708e')
        self.assertEqual(out['resetRet'], '0x34cbe')

    def test_wrong_rip_offset_fails(self):
        out, errors, _ = self.run_on(self.sub(r'(kActorsFromDied\s*=\s*\{\s*)0xD', r'\g<1>0xE'))
        self.assertTrue(any('kActorsFromDied' in e for e in errors), errors)

    def test_ambiguous_pattern_fails(self):
        out, errors, _ = self.run_on(self.sub(r'(kShellPattern\s*=\s*)("[^"]*"\s*)+;', r'\g<1>"48 89 5C";'))
        self.assertTrue(any('kShellPattern' in e for e in errors), errors)

    def test_wrong_unit_die_call_offset_fails(self):
        out, errors, _ = self.run_on(self.sub(r'(kUnitDieCallOffset\s*=\s*)0x11F', r'\g<1>0x11E'))
        self.assertTrue(any('unit_die call' in e for e in errors), errors)

    def test_wrong_start_call_offset_fails(self):
        out, errors, _ = self.run_on(self.sub(r'(kStartCallOffset\s*=\s*)9', r'\g<1>10'))
        self.assertTrue(any('game_start_for_map call' in e for e in errors), errors)

    def test_wrong_caller_count_fails(self):
        out, errors, _ = self.run_on(self.sub(r'(kGameStartCallSites\s*=\s*)2', r'\g<1>3'))
        self.assertTrue(any('direct callers' in e for e in errors), errors)

if __name__ == '__main__':
    unittest.main()
