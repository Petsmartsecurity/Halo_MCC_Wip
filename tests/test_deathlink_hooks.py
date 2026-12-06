"""ADR-008 DL5b-d: the DeathLink player-death hooks (unit_die of Halo 2 / Halo 3 / ODST / Reach) and the anchors they read. Source tests pin the
hook shape (a pre-hook that forwards every argument to the original exactly once and returns its result); live tests (skipped without an MCC
install) prove the RIP-relative anchors resolve to the globals the research names (docs/research/deathlink-all-games.md)."""
import pathlib, re, struct, sys, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools/shared'))
import sigscan  # noqa: E402

HOOKS = ROOT / 'mcc-ap/HaloAP_DLL/hooks'
INSTALL = pathlib.Path('D:/Games/steamapps/common/Halo The Master Chief Collection')


def src(name):
    return (HOOKS / name).read_text(encoding='utf-8')


def pattern(text, const):
    m = re.search(const + r'\s*=\s*((?:\s*"[^"]*")+);', text)
    return ' '.join(''.join(re.findall(r'"([^"]*)"', m.group(1))).split())


def detour_body(text):
    i = text.index('uint64_t DetourUnitDie(')
    return text[i:text.index('\n        }\n', i)]


class H2Source(unittest.TestCase):
    def test_unit_die_is_a_hook_and_the_detour_forwards_everything(self):
        t = src('h2_observe.cpp')
        self.assertIn('constexpr int kHookCount = P_CACHE;', t)
        self.assertRegex(t, r'enum Pat \{[^}]*P_UNIT_DIE, P_CACHE')
        body = detour_body(t)
        self.assertEqual(body.count('Orig<UnitDieFn>(P_UNIT_DIE)(unit, dmg, vec, b, c)'), 1)   # all five arguments, once
        self.assertTrue(body.index('ReportPlayerDeath') < body.index('Orig<UnitDieFn>'))       # pre-hook
        self.assertIn('return Orig<UnitDieFn>', body)                                          # the result passes through
        self.assertIn('DetourUnitDie', t[t.index('kDetours[kHookCount]'):])

    def test_every_game_has_a_receive_path_after_dl5d(self):
        t = src('deathlink_logic.h')
        self.assertIn('return g != LiveGame::None;', t[t.index('HasReceivePath'):])


@unittest.skipUnless(INSTALL.exists(), 'no MCC install')
class H2Live(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = (INSTALL / 'halo2/halo2.dll').read_bytes()
        cls.t = src('h2_observe.cpp')

    def rip_target(self, rva, off):
        # RIP-relative operand at rva+off: 3 opcode bytes, disp32, instruction length 7
        for _, va, raw, size in sigscan.sections(self.d):
            if va <= rva < va + size:
                o = raw + rva - va + off
                return rva + off + 7 + struct.unpack_from('<i', self.d, o + 3)[0]
        self.fail('rva not in a section')

    def test_anchors_resolve_to_the_globals_of_the_research(self):
        for const, expect, off in (('kPlayersPattern', 0xe80a28, 0xF), ('kUnitDiePattern', 0x18b7398, 0x2B), ('kCinematicPattern', 0x15f4928, 0x18)):
            hits = sigscan.scan(self.d, pattern(self.t, const))
            self.assertEqual(len(hits), 1, const)
            self.assertEqual(self.rip_target(hits[0], off), expect, const)

    def test_object_body_call_and_flag_layout(self):
        ud = sigscan.scan(self.d, pattern(self.t, 'kUnitDiePattern'))[0]
        for _, va, raw, size in sigscan.sections(self.d):
            if va <= ud < va + size:
                o = raw + ud - va + 0x57
                self.assertEqual(self.d[o], 0xE8)
                tgt = ud + 0x57 + 5 + struct.unpack_from('<i', self.d, o + 1)[0]
                self.assertEqual(tgt, 0x8d7000)
                to = raw + tgt - va
                self.assertEqual(self.d[to:to + 6], bytes([0x8B, 0x51, 0x08, 0x48, 0x8B, 0x0D]))
                break


# ---- Halo 3 / ODST / Reach (DL5c, DL5d) ----------------------------------------------------------------------------------------------
GEN3 = [  # (source, dll, enum name check, game token, players fn RVA, stride, unit_kill fn RVA, flag offset, tls players slot opcode hint)
    ('h3_observe.cpp', 'halo3/halo3.dll', 'H3', 0x1e218c, 0x2f8, 0x34d520, 0x110),
    ('odst_observe.cpp', 'halo3odst/halo3odst.dll', 'Odst', 0x214990, 0x418, 0x3918c8, 0x104),
    ('reach_observe.cpp', 'haloreach/haloreach.dll', 'Reach', 0x199634, 0x490, 0x47caa8, 0x138)]


def fn_bytes(d, rva, n):
    for _, va, raw, size in sigscan.sections(d):
        if va <= rva < va + size:
            return d[raw + rva - va: raw + rva - va + n]


class Gen3Source(unittest.TestCase):
    def test_unit_die_is_a_hook_in_each_observer_and_forwards_everything(self):
        for name, _, game, *_ in GEN3:
            t = src(name)
            body = detour_body(t)
            self.assertEqual(body.count('Orig<UnitDieFn>(P_UNIT_DIE)(unit, a2, a3, a4, a5)'), 1, name)
            self.assertIn('return Orig<UnitDieFn>', body, name)
            self.assertLess(body.index('DeathLinkGen3UnitDie'), body.index('Orig<UnitDieFn>'), name)
            self.assertIn('dl::LiveGame::' + game, body, name)
            self.assertRegex(t, r'enum Pat \{[^}]*P_UNIT_DIE,\s*P_RESET_MAP' if game != 'Reach' else r'P_UNIT_DIE', name)
            self.assertIn('reinterpret_cast<void*>(DetourUnitDie)', t[t.index('kDetours[kHookCount]'):], name)

    def test_live_signals_clear_on_every_way_a_mission_can_end(self):
        for name, _, game, *_ in GEN3:
            t = src(name)
            if 'DlLive' not in t:
                continue
            self.assertGreaterEqual(t.count('DlLive(false)'), 4, name)   # change, won / level end, shell, clear anchors
            self.assertIn('msg == 2 || msg == 0xD', t, name)


@unittest.skipUnless(INSTALL.exists(), 'no MCC install')
class Gen3Live(unittest.TestCase):
    def test_strides_and_flag_offsets_are_in_the_functions_of_the_research(self):
        for name, rel, game, players, stride, kill, flag in GEN3:
            d = (INSTALL / rel).read_bytes()
            self.assertIn(struct.pack('<I', stride), fn_bytes(d, players, 0x100), name)   # the `players` evaluator multiplies by the stride
            self.assertIn(struct.pack('<I', flag), fn_bytes(d, kill, 0x80), name)         # the unit_kill effect ORs into the flag word

    def test_unit_die_pattern_is_unique_at_the_known_rva(self):
        known = {'h3_observe.cpp': 0x354f70, 'odst_observe.cpp': 0x399750, 'reach_observe.cpp': 0x489aac}
        for name, rel, *_ in GEN3:
            d = (INSTALL / rel).read_bytes()
            self.assertEqual(sigscan.scan(d, pattern(src(name), 'kUnitDiePattern')), [known[name]], name)


if __name__ == '__main__':
    unittest.main()
