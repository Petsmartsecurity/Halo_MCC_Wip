"""x64_liveness decoder + walk (tools/shared/x64_liveness.py) and the hook-callers gate (tools/shared/check_hook_callers.py).
Hand-made byte strings, the two real Reach sequences that crashed MCC (docs/stage-reports/reach-crash-audit.md F1/F2), and, when the MCC
install is present, the real gate over every game (the old game_won_impl target 0x59330 must FAIL at exactly those two sites)."""
import os, pathlib, sys, unittest
ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / 'tools' / 'shared'))
import x64_liveness as xl
import check_hook_callers as g

MCC = pathlib.Path(os.environ.get('MCC_DIR', r'D:/Games/steamapps/common/Halo The Master Chief Collection'))
H = bytes.fromhex
BASE = 0x1000


def walk(hexbytes, **kw):
    return xl.analyse(H(hexbytes.replace(' ', '')), BASE, BASE, **kw)


def regs(res):
    return sorted(xl.reg_name(r) for r, _ in res.fails)


class Decode(unittest.TestCase):
    def one(self, hexbytes):
        b = H(hexbytes.replace(' ', ''))
        i = xl.decode(b, 0, BASE)
        self.assertEqual(i.length, len(b), hexbytes)
        return i

    def test_mov_reg_reg(self):
        i = self.one('41 8b ca')              # mov ecx, r10d
        self.assertEqual((i.reads, i.writes), ({10}, {1}))
        i = self.one('48 89 d1')              # mov rcx, rdx
        self.assertEqual((i.reads, i.writes), ({2}, {1}))

    def test_zero_idioms_do_not_read(self):
        self.assertEqual(self.one('33 d2').reads, set())              # xor edx, edx
        self.assertEqual(self.one('45 33 c9').writes, {9})            # xor r9d, r9d
        self.assertEqual(self.one('0f 57 c9').reads, set())           # xorps xmm1, xmm1
        self.assertEqual(self.one('0f 57 c9').writes, {xl.XMM0 + 1})
        self.assertEqual(self.one('66 0f ef ca').reads, {xl.XMM0 + 1, xl.XMM0 + 2})  # pxor xmm1, xmm2 (different registers) is a real read of both

    def test_memory_operands_read_address_registers(self):
        i = self.one('41 83 a2 bc ea 01 00 00')   # and dword [r10+0x1EABC], 0 : the real forced-end write (r10 is the base, read)
        self.assertEqual(i.reads, {10})
        i = self.one('8b 04 8a')                  # mov eax, [rdx+rcx*4]
        self.assertEqual((i.reads, i.writes), ({1, 2}, {0}))
        i = self.one('48 8d 05 10 00 00 00')      # lea rax, [rip+0x10]
        self.assertEqual((i.reads, i.writes), (set(), {0}))

    def test_sse(self):
        i = self.one('f3 0f 10 4c 24 20')         # movss xmm1, [rsp+0x20]
        self.assertEqual((i.reads, i.writes), ({4}, {xl.XMM0 + 1}))
        i = self.one('f3 0f 58 ca')               # addss xmm1, xmm2
        self.assertEqual(i.reads, {xl.XMM0 + 1, xl.XMM0 + 2})
        i = self.one('0f 28 d1')                  # movaps xmm2, xmm1
        self.assertEqual((i.reads, i.writes), ({xl.XMM0 + 1}, {xl.XMM0 + 2}))
        i = self.one('f3 0f 11 4c 24 20')         # movss [rsp+0x20], xmm1
        self.assertEqual((i.reads, i.writes), ({4, xl.XMM0 + 1}, set()))

    def test_flow(self):
        self.assertEqual(self.one('c3').kind, 'ret')
        i = self.one('e8 00 01 00 00')
        self.assertEqual((i.kind, i.target), ('call', BASE + 5 + 0x100))
        i = self.one('74 10')
        self.assertEqual((i.kind, i.target), ('jcc', BASE + 2 + 0x10))
        i = self.one('0f 84 00 02 00 00')
        self.assertEqual((i.kind, i.target), ('jcc', BASE + 6 + 0x200))
        self.assertEqual(self.one('eb fe').target, BASE)
        i = self.one('ff d0')                     # call rax
        self.assertEqual((i.kind, i.reads), ('call', {0}))
        i = self.one('41 ff e2')                  # jmp r10: indirect, reads r10
        self.assertEqual((i.kind, i.reads, i.target), ('jmp', {10}, None))

    def test_unknown_is_reported_not_guessed(self):
        self.assertEqual(xl.decode(H('62 f1 7c 48 28 c1'), 0).kind, 'unk')   # EVEX
        self.assertEqual(xl.decode(H('0f 0f c1 9e'), 0).kind, 'unk')         # 3DNow


class Walk(unittest.TestCase):
    def test_written_first_passes(self):
        r = walk('33 d2 8b ca 41 b8 01 00 00 00 c3')          # xor edx,edx ; mov ecx,edx ; mov r8d,1 ; ret
        self.assertEqual(r.status, 'PASS')

    def test_read_before_write_fails(self):
        self.assertEqual(regs(walk('8b c1 c3')), ['rcx'])     # mov eax, ecx
        self.assertEqual(regs(walk('0f 28 c1 c3')), ['xmm1'])  # movaps xmm0, xmm1
        self.assertEqual(walk('0f 28 c0 c3').status, 'PASS')  # xmm0 is the return register, not tracked
        self.assertEqual(walk('8b c0 c3').status, 'PASS')     # rax likewise

    def test_stops_at_call_ret_and_far_jump(self):
        self.assertEqual(walk('e8 00 00 00 00 8b c1').status, 'PASS')   # a call ends the walk (everything volatile is clobbered)
        self.assertEqual(walk('c3 8b c1').status, 'PASS')
        self.assertEqual(walk('e9 00 10 00 00 8b c1').status, 'PASS')   # a far jmp is not followed

    def test_both_sides_of_a_branch(self):
        # test eax,eax ; jz +3 ; mov r10d, 1 ; mov ecx, r10d
        self.assertEqual(walk('85 c0 74 06 41 ba 01 00 00 00 44 89 d1 c3').status, 'FAIL')   # taken side reads r10 unwritten
        ok = walk('85 c0 74 00 41 ba 01 00 00 00 44 89 d1 c3')   # jz +0: both paths write r10 before the read
        self.assertEqual(ok.status, 'PASS')

    def test_short_jump_followed(self):
        # jmp +2 ; (skipped bytes) ; mov ecx, edx
        self.assertEqual(regs(walk('eb 02 90 90 8b ca c3')), ['rdx'])

    def test_byte_write_then_byte_read(self):
        # setl cl ; mov [rsi], cl : the low byte was written first, reading it is fine; reading ecx is not
        self.assertEqual(walk('0f 9c c1 88 0e c3').status, 'PASS')
        self.assertEqual(regs(walk('0f 9c c1 0f b6 c1 c3')), [])      # movzx eax, cl reads the low byte only
        self.assertEqual(regs(walk('0f 9c c1 89 c8 c3')), ['rcx'])    # mov eax, ecx reads the whole register
        self.assertEqual(walk('41 b2 01 41 8a c2 c3').status, 'PASS')  # mov r10b,1 ; mov al,r10b

    def test_unknown_instruction_is_a_warning(self):
        r = walk('62 f1 7c 48 28 c1 c3')
        self.assertEqual(r.status, 'WARN')
        self.assertTrue(r.unknowns)

    def test_budget_is_a_warning(self):
        r = walk('90' * 50 + 'c3', budget=10)
        self.assertEqual((r.status, r.limit), ('WARN', True))

    # ---- the two real Reach sequences from haloreach.dll (sha256 738dd2d2...), return addresses of `call 0x59330` --------------
    def test_reach_script_evaluate_return_0x1b0851(self):
        # 1b0851: xor edx,edx ; 1b0853: mov ecx,r10d ; add rsp,28h ; jmp hs_return
        r = walk('33 d2 41 8b ca 48 83 c4 28 e9 81 55 ed ff')
        self.assertEqual((r.status, regs(r)), ('FAIL', ['r10']))

    def test_reach_forced_end_return_0x355f1(self):
        # 355f1: and dword [r10+1EABCh],0 ; mov byte [rip+x],0 ; add rsp,28h ; ret
        r = walk('41 83 a2 bc ea 01 00 00 c6 05 bf 94 60 02 00 48 83 c4 28 c3')
        self.assertEqual((r.status, regs(r)), ('FAIL', ['r10']))


@unittest.skipUnless((MCC / 'haloreach' / 'haloreach.dll').exists(), 'MCC not installed')
class RealGate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import check_hooks as ch
        cls.ch = ch
        cls.bins = {k: ch.Scans((MCC / v).read_bytes()) for k, v in ch.MODULES.items() if k in g.GAME_DLL and (MCC / v).exists()}

    def test_old_reach_won_impl_target_fails_at_exactly_the_two_crash_sites(self):
        lines = []
        f, w, s, i = g.check_module('haloreach', self.bins['haloreach'].d, [('old', 0x59330)], out=lines.append)
        self.assertEqual(f, 2, lines)
        joined = '\n'.join(lines)
        self.assertIn('call at 0x1b084c', joined)
        self.assertIn('call at 0x355ec', joined)
        self.assertEqual(joined.count('r10 read'), 2)

    def test_all_hooked_targets_pass(self):
        targets = g.targets_for(ROOT / 'mcc-ap', MCC, self.bins)
        for game, tl in targets.items():
            if not tl or game not in self.bins:
                continue
            lines = []
            f, w, s, i = g.check_module(game, self.bins[game].d, tl, out=lines.append)
            self.assertEqual(f, 0, '\n'.join(lines))
        self.assertTrue(any(l for l in targets['haloreach']))

    def test_reach_hooks_the_evaluate_not_the_impl(self):
        labels = {l: r for l, r in g.targets_for(ROOT / 'mcc-ap', MCC, self.bins)['haloreach']}
        self.assertEqual(labels['reach_observe.cpp:game_won'], 0x1b0810)
        self.assertNotIn(0x59330, labels.values())


if __name__ == '__main__':
    unittest.main()
