"""Halo 3 observe-only hook source (mcc-ap/HaloAP_DLL/hooks/h3_observe.cpp, PLAN 8.H3.2) against the installed halo3.dll:
every signature in the source is the one of data/halo3/h3_base_hooks.json (or the kill-path doc for the three extra ones) and
unique at its RVA, the call-site constants point at the stated E8 calls, main_game_start has exactly two direct callers,
the RIP anchors resolve, the struct constants agree with the bytes that pin them, and the hook tables list the same order.
Skips cleanly without the MCC install (the source-only checks still run)."""
import json, os, pathlib, re, struct, sys, unittest
ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / 'tools' / 'shared'))
import sigscan
SRC = (ROOT / 'mcc-ap' / 'HaloAP_DLL' / 'hooks' / 'h3_observe.cpp').read_text(encoding='utf-8')
MCC = pathlib.Path(os.environ.get('MCC_DIR', r'D:/Games/steamapps/common/Halo The Master Chief Collection'))
DLL = MCC / 'halo3' / 'halo3.dll'
DATA = json.loads((ROOT / 'data' / 'halo3' / 'h3_base_hooks.json').read_text())
FN = {f['name']: f for f in DATA['functions']}
I = lambda s: int(s, 16)

# source pattern name -> (json function name or None, expected RVA when not in the json: h3-kill-path.md section 5)
PATTERNS = {'kStartPattern': ('main_game_start', None), 'kChangePattern': ('main_game_change_immediate', None),
            'kRevertPattern': ('revert_handler', None), 'kRestartPattern': ('restart_handler', None),
            'kWonPattern': ('game_won_impl', None), 'kTitlePattern': ('cinematic_set_title_impl', None),
            'kShellPattern': ('engine_slot3_shell_msg', None), 'kDiedPattern': ('actor_died', None),
            'kDeletePattern': (None, 0x55f2f0), 'kResetMapPattern': ('main_game_reset_map', None),
            'kUpdatePattern': ('main_game_change_update', None), 'kCkptPattern': ('checkpoint_options_apply', None),
            'kMenuPattern': ('main_game_return_to_menu', None), 'kDiffPattern': ('game_difficulty_get_real_impl', None),
            'kUnitDiePattern': (None, 0x354f70), 'kAiKillPattern': (None, 0x560b2c)}
ENUM = ['P_START', 'P_CHANGE', 'P_REVERT', 'P_RESTART', 'P_WON', 'P_TITLE', 'P_SHELL', 'P_DIED', 'P_DELETE', 'P_RESET_MAP',
        'P_UPDATE', 'P_CKPT', 'P_MENU', 'P_DIFF', 'P_UNIT_DIE', 'P_AI_KILL']
NAMES = ['game_start', 'change_immediate', 'revert', 'restart', 'game_won', 'title', 'shell_msg', 'actor_died', 'actor_delete',
         'reset_map', 'change_update', 'checkpoint_apply', 'return_to_menu', 'difficulty', 'unit_die', 'ai_kill']
DETOURS = ['DetourStart', 'DetourChange', 'DetourRevert', 'DetourRestart', 'DetourWon', 'DetourTitle', 'DetourShell',
           'DetourDied', 'DetourDelete']


def source_pattern(name):
    m = re.search(r'const char\* %s =\s*((?:"[^"]*"\s*)+);' % name, SRC)
    assert m, name
    return ' '.join(''.join(re.findall(r'"([^"]*)"', m.group(1))).split())


def const(name):
    m = re.search(r'%s = (0x[0-9A-Fa-f]+|\d+)' % name, SRC)
    assert m, name
    return int(m.group(1), 0)


def rva2off(d, r):
    pe = struct.unpack_from('<I', d, 0x3c)[0]
    nsec, opt = struct.unpack_from('<H', d, pe + 6)[0], struct.unpack_from('<H', d, pe + 20)[0]
    for i in range(nsec):
        vs, va, rs, ro = struct.unpack_from('<IIII', d, pe + 24 + opt + 40 * i + 8)
        if va <= r < va + max(vs, rs):
            return ro + r - va
    raise ValueError(hex(r))


class Source(unittest.TestCase):
    def test_tables_agree(self):
        enum = re.search(r'enum Pat \{([^}]*)\}', SRC).group(1)
        self.assertEqual(re.findall(r'P_[A-Z_]+', enum), ENUM + ['P_COUNT'])
        names = re.search(r'kPatName\[P_COUNT\] = \{([^}]*)\}', SRC).group(1)
        self.assertEqual(re.findall(r'"([a-z_]+)"', names), NAMES)
        texts = re.search(r'kPatText\[P_COUNT\] = \{([^}]*)\}', SRC).group(1)
        self.assertEqual(re.findall(r'&(k\w+Pattern)', texts), list(PATTERNS))
        det = re.search(r'kDetours\[kHookCount\] = \{([^}]*)\}', SRC).group(1)
        self.assertEqual(re.findall(r'\((Detour\w+)\)', det), DETOURS)
        self.assertEqual(re.search(r'kHookCount = (P_\w+)', SRC).group(1), 'P_RESET_MAP')

    def test_json_signatures_are_the_source_signatures(self):
        for pat, (fn, _) in PATTERNS.items():
            if fn:
                self.assertEqual(source_pattern(pat), ' '.join(FN[fn]['sig'].split()), pat)

    def test_observe_only_shape(self):
        # no store through a game pointer; every detour is defined
        self.assertNotRegex(SRC, r'\*\s*reinterpret_cast<(?:int|uint|char|float)\w*\*>\([^)]*\)\s*=[^=]')
        for d in DETOURS:
            self.assertIn(d, SRC)


@unittest.skipUnless(DLL.exists(), 'MCC install not found')
class Installed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(DLL, 'rb') as f:
            cls.d = f.read()
        cls.rva = {}
        for pat, (fn, rva) in PATTERNS.items():
            cls.rva[pat] = I(FN[fn]['rva']) if fn else rva

    def test_signatures_unique_at_expected_rva(self):
        for pat, rva in self.rva.items():
            self.assertEqual(sigscan.scan(self.d, source_pattern(pat)), [rva], pat)

    def call_target(self, site):
        o = rva2off(self.d, site)
        self.assertEqual(self.d[o], 0xE8, hex(site))
        return site + 5 + struct.unpack_from('<i', self.d, o + 1)[0]

    def test_call_sites(self):
        R = self.rva
        cases = [('kStartFromChangeCall', 'kChangePattern', 'kStartPattern'), ('kStartFromResetCall', 'kResetMapPattern', 'kStartPattern'),
                 ('kChangeFromUpdateCall', 'kUpdatePattern', 'kChangePattern'), ('kChangeFromCkptCall', 'kCkptPattern', 'kChangePattern'),
                 ('kChangeFromMenuCall', 'kMenuPattern', 'kChangePattern'), ('kDiedFromUnitDieCall', 'kUnitDiePattern', 'kDiedPattern'),
                 ('kDiedFromAiKillCall', 'kAiKillPattern', 'kDiedPattern')]
        for c, fn, callee in cases:
            self.assertEqual(self.call_target(R[fn] + const(c)), R[callee], c)
        self.assertEqual(const('kCallLen'), 5)

    def test_start_has_exactly_two_direct_callers(self):
        pe = struct.unpack_from('<I', self.d, 0x3c)[0]
        nsec, opt = struct.unpack_from('<H', self.d, pe + 6)[0], struct.unpack_from('<H', self.d, pe + 20)[0]
        target, sites = self.rva['kStartPattern'], []
        for i in range(nsec):
            name = self.d[pe + 24 + opt + 40 * i: pe + 24 + opt + 40 * i + 8].rstrip(b'\0')
            vs, va, rs, ro, = struct.unpack_from('<IIII', self.d, pe + 24 + opt + 40 * i + 8)
            if not struct.unpack_from('<I', self.d, pe + 24 + opt + 40 * i + 36)[0] & 0x20000000:
                continue
            blob, p = self.d[ro:ro + min(vs, rs)], 0
            while True:
                p = blob.find(b'\xe8', p)
                if p < 0 or p + 5 > len(blob):
                    break
                if va + p + 5 + struct.unpack_from('<i', blob, p + 1)[0] == target:
                    sites.append(va + p)
                p += 1
        self.assertEqual(len(sites), const('kStartCallSites'))
        self.assertEqual(sorted(sites), sorted(self.rva['kChangePattern'] + const('kStartFromChangeCall') if k == 'c' else
                                               self.rva['kResetMapPattern'] + const('kStartFromResetCall') for k in 'cr'))

    def test_rip_anchors(self):
        anchors = {a['name']: a for a in DATA['anchors']}
        for op_name, fn, anchor in (('kTlsIndexOp', 'kDiffPattern', 'tls_index'), ('kScnPtrOp', 'kStartPattern', 'scenario_tag_ptr')):
            m = re.search(r'RipOp %s\s*= \{ (0x[0-9A-Fa-f]+), \{ ([^}]*) \}, (\d)' % op_name, SRC)
            off, ops, n = int(m.group(1), 16), [int(x, 16) for x in m.group(2).split(',')][:int(m.group(3))], int(m.group(3))
            site = self.rva[fn] + off
            o = rva2off(self.d, site)
            self.assertEqual(list(self.d[o:o + n]), ops, op_name)
            tgt = site + n + 4 + struct.unpack_from('<i', self.d, o + n)[0]
            self.assertEqual(tgt, I(anchors[anchor]['target']), op_name)

    def body(self, pat, n):
        o = rva2off(self.d, self.rva[pat])
        return self.d[o:o + n]

    def test_struct_constants_against_bytes(self):
        le = lambda v: struct.pack('<I', v)
        self.assertIn(le(const('kActorSize')), self.body('kDiedPattern', 0x200))      # imul r, r, 0xaa0 (actor stride)
        self.assertIn(le(const('kGWon')), self.body('kWonPattern', 0x100))            # mov byte [G+0xfb80], 1
        self.assertIn(le(const('kGDifficulty')), self.body('kDiffPattern', 0x30))     # movzx eax, word [rcx+0x16c]
        self.assertIn(bytes([0xBA, const('kTlsGlobals'), 0, 0, 0]), self.body('kDiffPattern', 0x30))  # mov edx,0x48: game globals slot
        self.assertIn(bytes([0x38, 0x41, const('kGMode')]), self.body('kDiffPattern', 0x30))         # cmp [rcx+0x10], al
        self.assertIn(le(const('kGActive')), self.rva_bytes('game_globals_valid', 0x40))

    def rva_bytes(self, fn, n):
        o = rva2off(self.d, I(FN[fn]['rva']))
        return self.d[o:o + n]


if __name__ == '__main__':
    unittest.main()
