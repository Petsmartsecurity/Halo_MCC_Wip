"""The ce-symbols gate must fail when kill_hook.cpp's RIP offsets or patterns are wrong. Skips without MCC."""
import os, pathlib, re, sys, unittest
ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / 'tools' / 'h1'))
import ce_symbols
DLL = pathlib.Path(os.environ.get('MCC_DIR', r'D:/Games/steamapps/common/Halo The Master Chief Collection')) / 'halo1' / 'halo1.dll'
SRC = ROOT / 'mcc-ap' / 'HaloAP_DLL' / 'hooks' / 'kill_hook.cpp'

@unittest.skipUnless(DLL.exists() and SRC.exists(), 'MCC or fork not present')
class CeSymbols(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dll = DLL.read_bytes()
        cls.text = SRC.read_text(encoding='utf-8')

    def run_on(self, text):
        pats, loads = ce_symbols.parse_source(text)
        out, errors = ce_symbols.resolve(self.dll, pats, loads)
        return out, errors, len(pats) + len(loads)

    def test_real_source_resolves_cleanly(self):
        out, errors, expected = self.run_on(self.text)
        self.assertEqual(errors, [])
        self.assertEqual(len(out), expected)
        self.assertGreaterEqual(expected, 9)  # 3 patterns + 6 RIP loads today

    def test_wrong_rip_offset_fails(self):
        bad, n = re.subn(r'(kActorsFromDied\s*=\s*\{\s*)0x18', r'\g<1>0x1C', self.text)
        self.assertEqual(n, 1, 'test setup: kActorsFromDied not found')
        out, errors, _ = self.run_on(bad)
        self.assertTrue(any('kActorsFromDied' in e for e in errors), errors)

    def test_ambiguous_pattern_fails(self):
        # shrink kActorDiedPattern to a generic prologue that matches many functions
        bad, n = re.subn(r'(kActorDiedPattern\s*=\s*)("[^"]*"\s*)+;', r'\g<1>"48 89 5C 24 18";', self.text)
        self.assertEqual(n, 1, 'test setup: kActorDiedPattern not found')
        out, errors, _ = self.run_on(bad)
        self.assertTrue(any('kActorDiedPattern' in e for e in errors), errors)

if __name__ == '__main__':
    unittest.main()
