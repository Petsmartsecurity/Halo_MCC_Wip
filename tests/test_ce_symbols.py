"""The ce-symbols gate must fail when kill_hook.cpp's RIP offsets or patterns are wrong. Skips without MCC."""
import os, pathlib, sys, unittest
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
        return ce_symbols.resolve(self.dll, pats, loads)

    def test_real_source_resolves_cleanly(self):
        out, errors = self.run_on(self.text)
        self.assertEqual(errors, [])
        self.assertEqual(len(out), 7)

    def test_wrong_rip_offset_fails(self):
        out, errors = self.run_on(self.text.replace('kActorsFromDied  = { 0x18,', 'kActorsFromDied  = { 0x1C,'))
        self.assertTrue(any('kActorsFromDied' in e for e in errors), errors)

    def test_ambiguous_pattern_fails(self):
        bad = self.text.replace('"48 89 5C 24 18 89 4C 24 08 55 56 57 41 54 41 55 41 56 41 57 48 83 EC 20 48 8B 05 ? ? ? ? "\n            "0F B7 D1 4C 69 C2 6C 06 00 00 4C 63 58 34"', '"48 89 5C 24 18"')
        self.assertNotEqual(bad, self.text, 'test setup: pattern text not found')
        out, errors = self.run_on(bad)
        self.assertTrue(any('kActorDiedPattern' in e for e in errors), errors)

if __name__ == '__main__':
    unittest.main()
