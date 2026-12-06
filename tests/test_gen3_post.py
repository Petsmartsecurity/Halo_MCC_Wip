"""ADR-008 DL5a: the gen3 HaloScript post channel (mcc-ap/HaloAP_DLL/hooks/gen3_post*.{h,cpp}). The per-game facts in gen3_post_logic.h are checked
against the installed DLLs (skipped without an MCC install): the anchor signature matches exactly once, at the stated RVA, and slot 9 of the
engine vtable at the stated RVA points at it (slot 3 = the shell push the observers hook). The source tests pin the shape: nothing is hooked or
written by the channel, every gen3 observer feeds it the engine from its slot-3 detour and forgets it at attach / detach."""
import pathlib, re, struct, sys, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools/shared'))
import sigscan  # noqa: E402

HOOKS = ROOT / 'mcc-ap/HaloAP_DLL/hooks'
LOGIC = (HOOKS / 'gen3_post_logic.h').read_text(encoding='utf-8')
CPP = (HOOKS / 'gen3_post.cpp').read_text(encoding='utf-8')
INSTALL = pathlib.Path('D:/Games/steamapps/common/Halo The Master Chief Collection')

# (spec dll, install-relative path, anchor constant, game enum, observer source, slot-3 RVA of the hooked shell push)
GAMES = [('halo3.dll', 'halo3/halo3.dll', 'kH3OdstAnchor', 'H3', 'h3_observe.cpp', 0xb3e8),
         ('halo3odst.dll', 'halo3odst/halo3odst.dll', 'kH3OdstAnchor', 'Odst', 'odst_observe.cpp', 0xb9f8),
         ('haloreach.dll', 'haloreach/haloreach.dll', 'kReachAnchor', 'Reach', 'reach_observe.cpp', 0xf1bc)]


def anchor(name):
    m = re.search(name + r'\s*=\s*((?:\s*"[^"]*")+);', LOGIC)
    return ' '.join(''.join(re.findall(r'"([^"]*)"', m.group(1))).split())


def specs():
    """[(dll, vtableRva, anchorRva, anchor constant)] from the kSpecs table"""
    block = LOGIC[LOGIC.index('kSpecs[kGameCount] = {'):]
    block = block[:block.index('};')]
    return [(d, int(v, 16), int(a, 16), c) for d, v, a, c in re.findall(r'\{\s*"([a-z0-9.]+)",\s*(0x[0-9a-f]+),\s*(0x[0-9a-f]+),\s*(\w+)\s*\}', block)]


class Source(unittest.TestCase):
    def test_table_lists_the_three_games(self):
        self.assertEqual([s[0] for s in specs()], [g[0] for g in GAMES])
        self.assertEqual([s[3] for s in specs()], [g[2] for g in GAMES])

    def test_signatures_are_well_formed(self):
        for name in ('kH3OdstAnchor', 'kReachAnchor'):
            toks = anchor(name).split()
            self.assertGreaterEqual(len(toks), 40, name)
            for t in toks:
                self.assertRegex(t, r'^([0-9A-F]{2}|\?\??)$', name)

    def test_the_channel_hooks_and_writes_nothing(self):
        for banned in ('MH_', 'CreateHook', 'WriteProcessMemory', 'VirtualProtect'):
            self.assertNotIn(banned, CPP)
        self.assertIn('FindUniquePatternInModule', CPP)   # the anchor must be unique
        self.assertIn('obs::Pin', CPP)                    # the module is pinned for the check and the call
        self.assertIn('__try', CPP)                       # reads and the call are SEH-guarded
        self.assertIn('gen3post::Check(', CPP)            # the verdict logic is the tested one

    def test_no_rva_constant_in_a_cpp(self):
        # check_hardcoded_offsets scans .cpp files for 4+ digit hex constants: the anchors live in the header only (not a tracked offset)
        self.assertEqual(re.findall(r'(?:constexpr|const)\s+\w+\s+\w+\s*=\s*0x[0-9A-Fa-f]{4,}', CPP), [])

    def test_every_gen3_observer_feeds_and_clears_the_engine(self):
        for _, _, _, game, src, _ in GAMES:
            text = (HOOKS / src).read_text(encoding='utf-8')
            self.assertIn('#include "gen3_post.h"', text, src)
            self.assertEqual(text.count('Gen3NoteEngine(gen3post::Game::%s, engine)' % game), 1, src)
            self.assertEqual(text.count('Gen3ClearEngine(gen3post::Game::%s)' % game), 1, src)
            # the engine is noted inside the slot-3 detour (the only function with the (engine, msg, ctx) signature)
            det = text[text.index('void DetourShell(void* engine, int msg, void* ctx) {'):]
            det = det[:det.index('\n        }\n')]
            self.assertIn('Gen3NoteEngine', det, src)
            # and forgotten in ClearAnchors (attach and detach)
            clr = text[text.index('void ClearAnchors() {'):]
            clr = clr[:clr.index('\n        }\n')]
            self.assertIn('Gen3ClearEngine', clr, src)

    def test_project_builds_the_files(self):
        proj = (ROOT / 'mcc-ap/HaloAP_DLL/HaloAP_DLL.vcxproj').read_text(encoding='utf-8')
        for f in ('gen3_post.cpp', 'gen3_post.h', 'gen3_post_logic.h'):
            self.assertIn('hooks\\' + f, proj)

    def test_native_test_is_in_the_runner(self):
        self.assertIn('test_gen3_post', (ROOT / 'tools/build-native-tests.ps1').read_text(encoding='utf-8'))


@unittest.skipUnless(INSTALL.exists(), 'no MCC install')
class Live(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = {g[0]: (INSTALL / g[1]).read_bytes() for g in GAMES}

    def test_anchor_is_unique_and_at_the_stated_rva(self):
        for dll, vt, rva, const in specs():
            hits = sigscan.scan(self.data[dll], anchor(const), limit=5)
            self.assertEqual(hits, [rva], dll)

    def test_vtable_slot_9_is_the_anchor_and_slot_3_the_hooked_shell_push(self):
        for (dll, vt, rva, const), g in zip(specs(), GAMES):
            d = self.data[dll]
            pe = struct.unpack_from('<I', d, 0x3C)[0]
            base = struct.unpack_from('<Q', d, pe + 24 + 24)[0]
            for _, va, raw, size in sigscan.sections(d):
                if va <= vt + 0x48 < va + size:
                    off = raw + vt - va
                    self.assertEqual(struct.unpack_from('<Q', d, off + 9 * 8)[0] - base, rva, dll)
                    self.assertEqual(struct.unpack_from('<Q', d, off + 3 * 8)[0] - base, g[5], dll)
                    break
            else:
                self.fail('vtable not in a section: ' + dll)


if __name__ == '__main__':
    unittest.main()
