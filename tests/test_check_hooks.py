"""check_hooks: module attribution (no MCC needed), and the fact checks must fail when the C++ constants, patterns or hook
tables are wrong (mutation tests on the real sources; skip without MCC). One shared scan cache per DLL."""
import os, pathlib, re, sys, unittest
ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / 'tools' / 'shared'))
import check_hooks as c
MCC = pathlib.Path(os.environ.get('MCC_DIR', r'D:/Games/steamapps/common/Halo The Master Chief Collection'))
HOOKS = ROOT / 'mcc-ap' / 'HaloAP_DLL' / 'hooks'

class TargetModule(unittest.TestCase):
    def test_halo2_by_get_module_handle(self):
        self.assertEqual(c.target_module('HMODULE h = GetModuleHandleA("halo2.dll");'), {'halo2'})

    def test_halo2_by_get_module_handle_ex(self):
        self.assertEqual(c.target_module('GetModuleHandleExA(0, "halo2.dll", &h);'), {'halo2'})

    def test_halo1_unchanged(self):
        self.assertEqual(c.target_module('GetModuleHandleA("halo1.dll")'), {'halo1'})

    def test_exe_unchanged(self):
        self.assertEqual(c.target_module('GetModuleHandleA(nullptr)'), {'exe'})

    def test_odst_is_its_own_module(self):
        # "halo3\.dll" must not match halo3odst.dll (it did not, and an ODST file used to be scanned against the exe)
        self.assertEqual(c.target_module('GetModuleHandleA("halo3odst.dll")'), {'halo3odst'})
        self.assertEqual(c.target_module('GetModuleHandleA("halo3.dll")'), {'halo3'})
        self.assertEqual(c.target_module('GetModuleHandleExA(0, "halo3odst.dll", &h);'), {'halo3odst'})

    def test_real_odst_hook_file(self):
        src = pathlib.Path(__file__).parents[1] / 'mcc-ap' / 'HaloAP_DLL' / 'hooks' / 'odst_observe.cpp'
        if src.exists():
            self.assertEqual(c.target_module(src.read_text(encoding='utf-8')), {'halo3odst'})

    def test_reach_is_its_own_module(self):
        self.assertEqual(c.target_module('GetModuleHandleA("haloreach.dll")'), {'haloreach'})
        self.assertEqual(c.target_module('GetModuleHandleExA(0, "haloreach.dll", &h);'), {'haloreach'})
        self.assertEqual(c.target_module('GetModuleHandleA("halo3.dll")'), {'halo3'})

    def test_real_reach_hook_file(self):
        src = pathlib.Path(__file__).parents[1] / 'mcc-ap' / 'HaloAP_DLL' / 'hooks' / 'reach_observe.cpp'
        if src.exists():
            self.assertEqual(c.target_module(src.read_text(encoding='utf-8')), {'haloreach'})

    def test_other_string_with_halo2_is_not_a_scan(self):
        self.assertEqual(c.target_module('printf("halo2.dll vanished"); GetModuleHandleA("halo1.dll");'), {'halo1'})

    def test_real_h2_hook_file(self):
        src = pathlib.Path(__file__).parents[1] / 'mcc-ap' / 'HaloAP_DLL' / 'hooks' / 'h2_observe.cpp'
        if src.exists():
            self.assertEqual(c.target_module(src.read_text(encoding='utf-8')), {'halo2'})


# (source file, regex that must match once, replacement, text expected in an error)
MUTATIONS = [
    ('kill_hook.cpp', r'(kActorsFromDied\s*=\s*\{\s*)0x18', r'\g<1>0x1C', 'kActorsFromDied'),
    ('kill_hook.cpp', r'(kActorDiedPattern\s*=\s*)("[^"]*"\s*)+;', r'\g<1>"48 89 5C 24 18";', 'kActorDiedPattern'),
    ('h2_observe.cpp', r'(kActorsFromDied\s*=\s*\{\s*)0xD', r'\g<1>0xE', 'kActorsFromDied'),
    ('h2_observe.cpp', r'(kShellPattern\s*=\s*)("[^"]*"\s*)+;', r'\g<1>"48 89 5C";', 'kShellPattern'),
    ('h2_observe.cpp', r'(kUnitDieCallOffset\s*=\s*)0x11F', r'\g<1>0x11E', 'kUnitDieCallOffset'),
    ('h2_observe.cpp', r'(kStartCallOffset\s*=\s*)9', r'\g<1>10', 'kStartCallOffset'),
    ('h2_observe.cpp', r'(kGameStartCallSites\s*=\s*)2', r'\g<1>3', 'kGameStartCallSites'),
    ('h2_observe.cpp', r'(kUnitDieTimeCallOffset\s*=\s*)0x12F', r'\g<1>0x12E', 'unit_die time call'),
    ('h2_observe.cpp', r'kTimeTail\[4\] = \{ 0x8B, 0x40, 0x08, 0xC3 \}', 'kTimeTail[4] = { 0x8B, 0x40, 0x08, 0xC2 }', 'tail bytes'),
    ('h2_observe.cpp', r'(kTimeFromGameTime\s*=\s*\{\s*)0x0', r'\g<1>0x1', 'kTimeFromGameTime'),
    ('h2_observe.cpp', r'(kActorSize\s*=\s*)0x8A0', r'\g<1>0x8A8', 'kActorSize'),
    ('h2_observe.cpp', r'kGMode = 0x08', 'kGMode = 0x0C', 'kGMode'),
    ('h2_observe.cpp', r'kGDifficulty = 0x2C6', 'kGDifficulty = 0x2C8', 'kGDifficulty'),
    ('h2_observe.cpp', r'kTimeTickOffset = 0x08', 'kTimeTickOffset = 0x0C', 'kTimeTickOffset'),
    ('h2_observe.cpp', r'&kGameStartPattern, &kStartForMapPattern', '&kStartForMapPattern, &kGameStartPattern', 'kPatText order'),
    ('h2_observe.cpp', r'reinterpret_cast<void\*>\(DetourGameStart\),', 'reinterpret_cast<void*>(DetourComplete),', 'kDetours order'),
    ('h2_observe.cpp', r'P_GAME_START, P_START_FOR_MAP,', 'P_START_FOR_MAP, P_GAME_START,', 'enum Pat order'),
    ('h2_observe.cpp', r'Orig<TitleFn>\(P_TITLE\)', 'Orig<TitleFn>(P_SHELL)', 'DetourTitle'),
    ('h2_observe.cpp', r'(kSkullNotifyCallOffset\s*=\s*)0xF6', r'\g<1>0xF5', 'kSkullNotifyCallOffset'),
    ('h2_observe.cpp', r'(kClaimNotifyCallSites\s*=\s*)2', r'\g<1>3', 'kClaimNotifyCallSites'),
    ('h2_observe.cpp', r'(kSkullClaimCallSites\s*=\s*)1', r'\g<1>2', 'kSkullClaimCallSites'),
    ('h2_observe.cpp', r'(kSkullArrOpOffset\s*=\s*)0x53', r'\g<1>0x52', 'skull array load'),
    ('h2_observe.cpp', r'kSkullCount = 35', 'kSkullCount = 36', 'kSkullCount'),
    ('h2_observe.cpp', r'kApplyMaskOffset = 0x48', 'kApplyMaskOffset = 0x50', 'kApplyMaskOffset'),
    ('h2_observe.cpp', r'reinterpret_cast<void\*>\(DetourClaimNotify\),', '', 'kDetours order'),
    ('h3_observe.cpp', r'(kStartFromChangeCall\s*=\s*)0x386', r'\g<1>0x387', 'kStartFromChangeCall'),
    ('h3_observe.cpp', r'(kStartCallSites\s*=\s*)2', r'\g<1>3', 'kStartCallSites'),
    ('h3_observe.cpp', r'(kTlsIndexOp\s*=\s*\{\s*)0x0,', r'\g<1>0x1,', 'kTlsIndexOp'),
    ('h3_observe.cpp', r'(kActorSize\s*=\s*)0xAA0', r'\g<1>0xAA8', 'kActorSize'),
    ('h3_observe.cpp', r'kGMode = 0x10', 'kGMode = 0x14', 'kGMode'),
    ('h3_observe.cpp', r'(kShellPattern\s*=\s*)("[^"]*"\s*)+;', r'\g<1>"48 89 5C";', 'kShellPattern'),
    ('h3_observe.cpp', r'P_START, P_CHANGE,', 'P_CHANGE, P_START,', 'enum Pat order'),
    ('h3_observe.cpp', r'kHookCount = P_RESET_MAP', 'kHookCount = P_UPDATE', 'kHookCount'),
    ('odst_observe.cpp', r'(kStartFromChangeCall\s*=\s*)0x494', r'\g<1>0x495', 'kStartFromChangeCall'),
    ('odst_observe.cpp', r'(kGpFromSetCall\s*=\s*)0x182', r'\g<1>0x181', 'kGpFromSetCall'),
    ('odst_observe.cpp', r'(kStartCallSites\s*=\s*)2', r'\g<1>3', 'kStartCallSites'),
    ('odst_observe.cpp', r'(kTlsIndexOp\s*=\s*\{\s*)0x0,', r'\g<1>0x1,', 'kTlsIndexOp'),
    ('odst_observe.cpp', r'(kActorSize\s*=\s*)0xAB0', r'\g<1>0xAA0', 'kActorSize'),
    ('odst_observe.cpp', r'kOptsSurvival = 0x163', 'kOptsSurvival = 0x164', 'kOptsSurvival'),
    ('odst_observe.cpp', r'kGSurvival = 0x173', 'kGSurvival = 0x174', 'kGSurvival'),
    ('odst_observe.cpp', r'kGWon = 0xFB04', 'kGWon = 0xFB80', 'kGWon'),
    ('odst_observe.cpp', r'kGMode = 0x10', 'kGMode = 0x14', 'kGMode'),
    ('odst_observe.cpp', r'(kLevelAdvancePattern\s*=\s*)("[^"]*"\s*)+;', r'\g<1>"48 89 5C";', 'kLevelAdvancePattern'),
    ('odst_observe.cpp', r'&kLevelAdvancePattern,\s*&kGpBitPattern', '&kGpBitPattern, &kLevelAdvancePattern', 'kPatText order'),
    ('odst_observe.cpp', r'kHookCount = P_RESET_MAP', 'kHookCount = P_UPDATE', 'kHookCount'),
    ('odst_observe.cpp', r'Orig<Fn4>\(P_BEACON\)', 'Orig<Fn4>(P_AUDIO)', 'DetourBeacon'),
    ('reach_observe.cpp', r'(kStartFromChangeCall\s*=\s*)0x2D5', r'\g<1>0x2D6', 'kStartFromChangeCall'),
    ('reach_observe.cpp', r'(kStartFromResetCall\s*=\s*)0x20E', r'\g<1>0x20F', 'kStartFromResetCall'),
    ('reach_observe.cpp', r'(kWonFromEvalCall\s*=\s*)0x3C', r'\g<1>0x3D', 'kWonFromEvalCall'),
    ('reach_observe.cpp', r'(kDiedFromUnitDieCall\s*=\s*)0x4C1', r'\g<1>0x4C2', 'kDiedFromUnitDieCall'),
    ('reach_observe.cpp', r'(kWonCallSites\s*=\s*)5', r'\g<1>6', 'kWonCallSites'),
    ('reach_observe.cpp', r'(kStartCallSites\s*=\s*)2', r'\g<1>3', 'kStartCallSites'),
    ('reach_observe.cpp', r'(kTlsIndexOp\s*=\s*\{\s*)0x0,', r'\g<1>0x1,', 'kTlsIndexOp'),
    ('reach_observe.cpp', r'(kScnPtrOp\s*=\s*\{\s*)0x106,', r'\g<1>0x107,', 'kScnPtrOp'),
    ('reach_observe.cpp', r'(kActorSize\s*=\s*)0xD00', r'\g<1>0xD08', 'kActorSize'),
    ('reach_observe.cpp', r'kGWon = 0x1EAB8', 'kGWon = 0x1EAC8', 'kGWon'),
    ('reach_observe.cpp', r'kGWinTime = 0x1EABC', 'kGWinTime = 0x1EAC4', 'kGWinTime'),
    ('reach_observe.cpp', r'kGWonMark = 0x1EAC0', 'kGWonMark = 0x1EAC8', 'kGWonMark'),
    ('reach_observe.cpp', r'kGActive = 0x1EAB0', 'kGActive = 0x1EAB4', 'kGActive'),
    ('reach_observe.cpp', r'kGMode = 0x10', 'kGMode = 0x14', 'kGMode'),
    ('reach_observe.cpp', r'kGType = 0x14E8', 'kGType = 0x14EC', 'kGType'),
    ('reach_observe.cpp', r'kGDifficulty = 0x1E4', 'kGDifficulty = 0x1E8', 'kGDifficulty'),
    ('reach_observe.cpp', r'kTlsGlobals = 0x48', 'kTlsGlobals = 0x40', 'kTlsGlobals'),
    ('reach_observe.cpp', r'kTlsChapter = 0x5B0', 'kTlsChapter = 0x5B8', 'kTlsChapter'),
    ('reach_observe.cpp', r'kChapterStore = 0x16C', 'kChapterStore = 0x170', 'kChapterStore'),
    ('reach_observe.cpp', r'(kWonPattern\s*=\s*)("[^"]*"\s*)+;', r'\g<1>"48 83 EC";', 'kWonPattern'),
    ('reach_observe.cpp', r'&kTitlePattern, &kShellPattern', '&kShellPattern, &kTitlePattern', 'kPatText order'),
    ('reach_observe.cpp', r'kHookCount = P_RESET_MAP', 'kHookCount = P_UPDATE', 'kHookCount'),
    ('reach_observe.cpp', r'Orig<Fn4>\(P_TITLE\)', 'Orig<Fn4>(P_SEGMENT)', 'DetourTitle'),
    ('reach_observe.cpp', r'reinterpret_cast<void\*>\(DetourRevert\), reinterpret_cast<void\*>\(DetourRestart\)', 'reinterpret_cast<void*>(DetourRestart), reinterpret_cast<void*>(DetourRevert)', 'kDetours order'),
]


@unittest.skipUnless(MCC.exists() and HOOKS.exists(), 'MCC or fork not present')
class Facts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src, cls.scans = {}, {}
        for f, spec in c.SPECS.items():
            cls.src[f] = (HOOKS / f).read_text(encoding='utf-8')
            cls.scans[f] = c.Scans((MCC / c.MODULES[spec['module']]).read_bytes())

    def errors(self, fname, text):
        return c.facts(fname, text, self.scans[fname].d, self.scans[fname])[1]

    def test_real_sources_resolve_cleanly(self):
        for f in c.SPECS:
            self.assertEqual(self.errors(f, self.src[f]), [], f)

    def test_mutations_fail(self):
        for fname, pattern, repl, needle in MUTATIONS:
            bad, n = re.subn(pattern, repl, self.src[fname])
            self.assertEqual(n, 1, f'test setup: {pattern} not found in {fname}')
            errs = self.errors(fname, bad)
            self.assertTrue(any(needle in e for e in errs), (fname, needle, errs))


if __name__ == '__main__':
    unittest.main()
