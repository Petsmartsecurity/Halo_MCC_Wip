"""The h2-symbols gate must fail when h2_observe.cpp's patterns, RIP offsets, call-site facts, struct constants or
hook tables are wrong. Skips without MCC. One shared scan cache: only a mutated pattern is rescanned."""
import os, pathlib, re, subprocess, sys, tempfile, unittest
ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / 'tools' / 'h2'))
import h2_symbols
MCC = pathlib.Path(os.environ.get('MCC_DIR', r'D:/Games/steamapps/common/Halo The Master Chief Collection'))
DLL = MCC / 'halo2' / 'halo2.dll'
SRC = ROOT / 'mcc-ap' / 'HaloAP_DLL' / 'hooks' / 'h2_observe.cpp'

@unittest.skipUnless(DLL.exists() and SRC.exists(), 'MCC or fork not present')
class H2Symbols(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dll = DLL.read_bytes()
        cls.text = SRC.read_text(encoding='utf-8')
        cls.cache = {}

    def run_on(self, text):
        pats, loads, sizes, ints, tail = h2_symbols.parse_source(text)
        out, errors = h2_symbols.resolve(self.dll, pats, loads, sizes, ints, tail, self.cache)
        errors += h2_symbols.check_table(text)
        return out, errors, len(pats) + len(loads)

    def sub(self, pattern, repl):
        bad, n = re.subn(pattern, repl, self.text)
        self.assertEqual(n, 1, f'test setup: {pattern} not found')
        return bad

    def fails(self, text, needle):
        out, errors, _ = self.run_on(text)
        self.assertTrue(any(needle in e for e in errors), errors)

    def test_real_source_resolves_cleanly(self):
        out, errors, expected = self.run_on(self.text)
        self.assertEqual(errors, [])
        self.assertEqual(len(out), expected + 6)  # + tickFn, killRet, loadRet, resetRet, claimRet, skullArray
        self.assertEqual(out['claimRet'], '0x6ef50b')
        self.assertEqual(out['skullArray'], '0x15f25f0')
        self.assertEqual(out['killRet'], '0x8f6bb4')
        self.assertEqual(out['loadRet'], '0x3708e')
        self.assertEqual(out['resetRet'], '0x34cbe')
        self.assertEqual(out['tickFn'], '0x706860')
        self.assertEqual(out['kTimeFromGameTime'], '0x15fe008')

    def test_wrong_rip_offset_fails(self):
        self.fails(self.sub(r'(kActorsFromDied\s*=\s*\{\s*)0xD', r'\g<1>0xE'), 'kActorsFromDied')

    def test_ambiguous_pattern_fails(self):
        self.fails(self.sub(r'(kShellPattern\s*=\s*)("[^"]*"\s*)+;', r'\g<1>"48 89 5C";'), 'kShellPattern')

    def test_wrong_unit_die_call_offset_fails(self):
        self.fails(self.sub(r'(kUnitDieCallOffset\s*=\s*)0x11F', r'\g<1>0x11E'), 'unit_die call')

    def test_wrong_start_call_offset_fails(self):
        self.fails(self.sub(r'(kStartCallOffset\s*=\s*)9', r'\g<1>10'), 'game_start_for_map call')

    def test_wrong_caller_count_fails(self):
        self.fails(self.sub(r'(kGameStartCallSites\s*=\s*)2', r'\g<1>3'), 'direct callers')

    def test_wrong_tick_call_offset_fails(self):
        self.fails(self.sub(r'(kUnitDieTimeCallOffset\s*=\s*)0x12F', r'\g<1>0x12E'), 'unit_die time call')

    def test_wrong_tick_tail_fails(self):
        self.fails(self.sub(r'kTimeTail\[4\] = \{ 0x8B, 0x40, 0x08, 0xC3 \}', 'kTimeTail[4] = { 0x8B, 0x40, 0x08, 0xC2 }'), 'tail bytes')

    def test_wrong_tick_rip_fails(self):
        self.fails(self.sub(r'(kTimeFromGameTime\s*=\s*\{\s*)0x0', r'\g<1>0x1'), 'kTimeFromGameTime')

    def test_wrong_actor_size_fails(self):
        self.fails(self.sub(r'(kActorSize\s*=\s*)0x8A0', r'\g<1>0x8A8'), 'kActorSize')

    def test_wrong_g_mode_fails(self):
        self.fails(self.sub(r'kGMode = 0x08', 'kGMode = 0x0C'), 'kGMode')

    def test_wrong_g_difficulty_fails(self):
        self.fails(self.sub(r'kGDifficulty = 0x2C6', 'kGDifficulty = 0x2C8'), 'kGDifficulty')

    def test_wrong_tick_offset_fails(self):
        self.fails(self.sub(r'kTimeTickOffset = 0x08', 'kTimeTickOffset = 0x0C'), 'kTimeTickOffset')

    def test_swapped_pattern_table_fails(self):
        self.fails(self.sub(r'&kGameStartPattern, &kStartForMapPattern', '&kStartForMapPattern, &kGameStartPattern'), 'kPatText order')

    def test_swapped_detour_table_fails(self):
        self.fails(self.sub(r'reinterpret_cast<void\*>\(DetourGameStart\),', 'reinterpret_cast<void*>(DetourComplete),'), 'kDetours order')

    def test_swapped_enum_fails(self):
        self.fails(self.sub(r'P_GAME_START, P_START_FOR_MAP,', 'P_START_FOR_MAP, P_GAME_START,'), 'enum Pat order')

    def test_wrong_orig_index_fails(self):
        self.fails(self.sub(r'Orig<TitleFn>\(P_TITLE\)', 'Orig<TitleFn>(P_SHELL)'), 'DetourTitle')

    def test_wrong_skull_notify_call_offset_fails(self):
        self.fails(self.sub(r'(kSkullNotifyCallOffset\s*=\s*)0xF6', r'\g<1>0xF5'), 'skull_claim call')

    def test_wrong_claim_notify_caller_count_fails(self):
        self.fails(self.sub(r'(kClaimNotifyCallSites\s*=\s*)2', r'\g<1>3'), 'claim_notify has')

    def test_wrong_skull_claim_caller_count_fails(self):
        self.fails(self.sub(r'(kSkullClaimCallSites\s*=\s*)1', r'\g<1>2'), 'skull_claim has')

    def test_wrong_skull_array_offset_fails(self):
        self.fails(self.sub(r'(kSkullArrOpOffset\s*=\s*)0x53', r'\g<1>0x52'), 'skull array load')

    def test_wrong_skull_count_fails(self):
        self.fails(self.sub(r'kSkullCount = 35', 'kSkullCount = 36'), 'kSkullCount')

    def test_wrong_apply_mask_offset_fails(self):
        self.fails(self.sub(r'kApplyMaskOffset = 0x48', 'kApplyMaskOffset = 0x50'), 'kApplyMaskOffset')

    def test_skull_detour_missing_from_table_fails(self):
        self.fails(self.sub(r'reinterpret_cast<void\*>\(DetourClaimNotify\),', ''), 'kDetours order')

    def test_missing_baseline_fails_without_write(self):
        with tempfile.TemporaryDirectory() as d:
            missing = pathlib.Path(d) / 'nope.json'
            r = subprocess.run([sys.executable, '-I', str(ROOT / 'tools' / 'h2' / 'h2_symbols.py'), str(SRC), str(DLL), str(missing)],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn('missing', r.stdout)

if __name__ == '__main__':
    unittest.main()
