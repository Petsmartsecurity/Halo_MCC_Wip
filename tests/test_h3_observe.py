"""Halo 3 observe-only hook source (mcc-ap/HaloAP_DLL/hooks/h3_observe.cpp, PLAN 8.H3.2), source and data only: every
signature in the source is the one of data/halo3/h3_base_hooks.json (or the kill-path doc for the three extra ones), the
resolved baseline data/halo3/h3_symbols.json has each at its stated RVA and the RIP anchors at the json targets.
The source-vs-installed-DLL checks (unique signature, call sites, anchors, struct constants, table order) are the
`hook-symbols` gate, tools/shared/check_hooks.py (mutation tests: tests/test_check_hooks.py)."""
import json, pathlib, re, unittest
ROOT = pathlib.Path(__file__).parents[1]
SRC = (ROOT / 'mcc-ap' / 'HaloAP_DLL' / 'hooks' / 'h3_observe.cpp').read_text(encoding='utf-8')
DATA = json.loads((ROOT / 'data' / 'halo3' / 'h3_base_hooks.json').read_text())
BASE = json.loads((ROOT / 'data' / 'halo3' / 'h3_symbols.json').read_text())
FN = {f['name']: f for f in DATA['functions']}

# source pattern name -> (json function name or None, expected RVA when not in the json: h3-kill-path.md section 5)
PATTERNS = {'kStartPattern': ('main_game_start', None), 'kChangePattern': ('main_game_change_immediate', None),
            'kRevertPattern': ('revert_handler', None), 'kRestartPattern': ('restart_handler', None),
            'kWonPattern': ('game_won_impl', None), 'kTitlePattern': ('cinematic_set_title_impl', None),
            'kShellPattern': ('engine_slot3_shell_msg', None), 'kDiedPattern': ('actor_died', None),
            'kDeletePattern': (None, 0x55f2f0), 'kResetMapPattern': ('main_game_reset_map', None),
            'kUpdatePattern': ('main_game_change_update', None), 'kCkptPattern': ('checkpoint_options_apply', None),
            'kMenuPattern': ('main_game_return_to_menu', None), 'kDiffPattern': ('game_difficulty_get_real_impl', None),
            'kUnitDiePattern': (None, 0x354f70), 'kAiKillPattern': (None, 0x560b2c)}
DETOURS = ['DetourStart', 'DetourChange', 'DetourRevert', 'DetourRestart', 'DetourWon', 'DetourTitle', 'DetourShell',
           'DetourDied', 'DetourDelete']


def source_pattern(name):
    m = re.search(r'const char\* %s =\s*((?:"[^"]*"\s*)+);' % name, SRC)
    assert m, name
    return ' '.join(''.join(re.findall(r'"([^"]*)"', m.group(1))).split())


class Source(unittest.TestCase):
    def test_json_signatures_are_the_source_signatures(self):
        for pat, (fn, _) in PATTERNS.items():
            if fn:
                self.assertEqual(source_pattern(pat), ' '.join(FN[fn]['sig'].split()), pat)

    def test_baseline_has_each_pattern_at_its_expected_rva(self):
        for pat, (fn, rva) in PATTERNS.items():
            self.assertEqual(BASE[pat], hex(int(FN[fn]['rva'], 16) if fn else rva), pat)

    def test_baseline_anchors_are_the_json_anchors(self):
        anchors = {a['name']: a['target'] for a in DATA['anchors']}
        self.assertEqual(BASE['kTlsIndexOp'], anchors['tls_index'])
        self.assertEqual(BASE['kScnPtrOp'], anchors['scenario_tag_ptr'])

    def test_observe_only_shape(self):
        # no store through a game pointer; every detour is defined
        self.assertNotRegex(SRC, r'\*\s*reinterpret_cast<(?:int|uint|char|float)\w*\*>\([^)]*\)\s*=[^=]')
        for d in DETOURS:
            self.assertIn(d, SRC)


if __name__ == '__main__':
    unittest.main()
