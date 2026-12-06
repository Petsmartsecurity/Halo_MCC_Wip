"""Tiny x86-64 decoder + volatile-register liveness walk (stdlib only; no capstone on this box).

Purpose: the `hook-callers` gate (check_hook_callers.py). A detour written in C++ clobbers every volatile register
(RCX RDX R8 R9 R10 R11 XMM0-5) except it returns RAX / XMM0. A direct-call caller in a whole-program-optimised binary may keep a
live value in a volatile register across the call (the Reach `game_won` crash, docs/stage-reports/reach-crash-audit.md F1/F2).
`analyse(...)` starts at a return address and walks forward (both sides of a conditional branch, direct short jumps followed) until every
tracked register has been either WRITTEN first (safe) or READ first (FAIL), or the path ends (ret, call, far/indirect jump, hlt, int3).
Anything the decoder cannot decode is reported as `unk` (the gate prints WARN, never a silent PASS).

What the decoder knows: legacy prefixes, REX, the one-byte opcode map, the two-byte 0F map (integer + SSE/SSE2/SSE3/SSE4 + a
conservative default for the rest), 0F 38 / 0F 3A, VEX (C4/C5). Not: EVEX, 3DNow, x87 operand semantics (length only), system opcodes.
Register ids: 0-15 = RAX..R15, 16+n = XMM n. Only TRACKED ids are ever reported.
Known limitations (also in the gate's doc): a CALLEE that reads a volatile register as a custom-convention argument is not seen (the walk
stops at the call); flags are not tracked; a partial write (8 / 16 bit, high byte) does not resolve the register."""

RAX, RCX, RDX, RBX, RSP, RBP, RSI, RDI = range(8)
XMM0 = 16
VOLATILE_GPR = (RCX, RDX, 8, 9, 10, 11)
VOLATILE_XMM = tuple(XMM0 + n for n in range(1, 6))
TRACKED = frozenset(VOLATILE_GPR + VOLATILE_XMM)
_GN = ['rax', 'rcx', 'rdx', 'rbx', 'rsp', 'rbp', 'rsi', 'rdi'] + ['r%d' % i for i in range(8, 16)]


def reg_name(i):
    return _GN[i] if i < 16 else 'xmm%d' % (i - XMM0)


class Insn:
    __slots__ = ('length', 'kind', 'reads', 'writes', 'partial', 'target', 'why', 'reads8', 'w8', 'spill', 'merge', 'rip')

    def __init__(self, length, kind='seq', reads=(), writes=(), partial=(), target=None, why='', reads8=(), w8=(), spill=(), merge=(), rip=False):
        self.length, self.kind, self.target, self.why = length, kind, target, why
        self.reads, self.writes, self.partial = set(reads), set(writes), set(partial)
        self.spill, self.merge, self.rip = set(spill), set(merge), rip   # spill: registers stored raw to [rsp+x]/[rax+x]/[r11+x] (home-space spill); merge: xmm whose upper lanes a scalar write keeps; rip: indirect through [rip+x] (an import)
        self.reads8, self.w8 = set(reads8), set(w8)   # low-byte reads / low-byte writes (8-bit registers: CL, R10B, ...)


_LEGACY = frozenset((0x26, 0x2E, 0x36, 0x3E, 0x64, 0x65, 0x66, 0x67, 0xF0, 0xF2, 0xF3))

# ---- the 0F map for vector / mixed ops: op -> (kind, reg class, rm class, imm bytes) ----------------------------------------------
# kind: w = reg written (rm read), rw = reg read+written (rm read), st = rm written (reg read), r = both read.
# class: x = xmm always, v = xmm with a 66/F2/F3 prefix else MMX (untracked), g = general register, n = none.
_V = {}


def _put(ops, kind, rc, mc, imm=0):
    for o in ops:
        _V[o] = (kind, rc, mc, imm)


_put((0x10,), 'w', 'x', 'x'); _put((0x11,), 'st', 'x', 'x')
_put((0x12, 0x16, 0x14, 0x15), 'rw', 'x', 'x'); _put((0x13, 0x17), 'st', 'x', 'x')
_put((0x28,), 'w', 'x', 'x'); _put((0x29, 0x2B), 'st', 'x', 'x')
_put((0x2A,), 'w', 'x', 'g'); _put((0x2C, 0x2D), 'w', 'g', 'x'); _put((0x2E, 0x2F), 'r', 'x', 'x')
_put((0x50,), 'w', 'g', 'x'); _put((0x51, 0x52, 0x53, 0x5A, 0x5B), 'w', 'x', 'x')
_put((0x54, 0x55, 0x56, 0x57, 0x58, 0x59, 0x5C, 0x5D, 0x5E, 0x5F), 'rw', 'x', 'x')
_put(range(0x60, 0x6E), 'rw', 'v', 'v'); _put((0x6E,), 'w', 'v', 'g'); _put((0x6F,), 'w', 'v', 'v'); _put((0x70,), 'w', 'v', 'v', 1)
_put((0x74, 0x75, 0x76), 'rw', 'v', 'v'); _put((0x7C, 0x7D), 'rw', 'x', 'x'); _put((0x7F,), 'st', 'v', 'v')
_put((0xC2, 0xC6), 'rw', 'x', 'x', 1); _put((0xC4,), 'rw', 'v', 'g', 1); _put((0xC5,), 'w', 'g', 'v', 1)
_put((0xD6, 0xE7), 'st', 'v', 'v'); _put((0xD7,), 'w', 'g', 'v'); _put((0xE6,), 'w', 'x', 'x'); _put((0xF0,), 'w', 'x', 'x')
_put((0xF7,), 'r', 'v', 'v')
_put([o for o in range(0xD1, 0x100) if o not in (0xD6, 0xD7, 0xE6, 0xE7, 0xF0, 0xF7, 0xFF)], 'rw', 'v', 'v')
_ZERO_IDIOM_V = frozenset([0x55, 0x57, 0x64, 0x65, 0x66, 0x74, 0x75, 0x76, 0xEF] + list(range(0xF8, 0xFF)) + [0xD8, 0xD9, 0xE8, 0xE9])
_SHIFT_GROUPS = (0x71, 0x72, 0x73)   # 0F 71/72/73 /r ib: shift xmm/mm by immediate (rm register is read+written)
_P38_WRITE = frozenset([0x1C, 0x1D, 0x1E, 0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x2A, 0x30, 0x31, 0x32, 0x33, 0x34, 0x35, 0x41, 0xDB])
_P3A_ROUND = frozenset([0x08, 0x09, 0x0A, 0x0B])
_P3A_EXTRACT = frozenset([0x14, 0x15, 0x16, 0x17])
_P3A_INSERT = frozenset([0x20, 0x22])


class _Trunc(Exception):
    pass


def decode(code, off, va=0):
    """Decode one instruction at code[off]; `va` is its virtual address (for relative targets). Always returns an Insn;
    kind 'unk' = could not decode (length 1, `why` says what)."""
    try:
        return _decode(code, off, va)
    except (IndexError, _Trunc):
        return Insn(1, 'unk', why='truncated')


def _decode(code, off, va):
    n = len(code)
    p = off
    pfx = set()
    while p < n and code[p] in _LEGACY:
        pfx.add(code[p]); p += 1
        if p - off > 14:
            return Insn(1, 'unk', why='prefixes')
    rex = 0
    if 0x40 <= code[p] <= 0x4F:
        rex = code[p]; p += 1
    W, R, X, B = rex & 8, (rex & 4) << 1, (rex & 2) << 2, (rex & 1) << 3
    has_rex = rex != 0
    op = code[p]; p += 1
    opsz = 64 if W else (16 if 0x66 in pfx else 32)
    rep = bool(pfx & {0xF2, 0xF3})
    reads, writes, partial, reads8, w8 = set(), set(), set(), set(), set()
    spill, merge, ripf = set(), set(), False
    kind, target = 'seq', None

    def breg(i):  # 8-bit register without a REX prefix: 4-7 are AH CH DH BH
        return i - 4 if (not has_rex and 4 <= i <= 7) else i

    def rreg(i, byte):   # a register read: a low-byte read only needs the low byte written (reads8)
        if byte and not (not has_rex and 4 <= i <= 7):
            reads8.add(i)
        else:
            reads.add(breg(i) if byte else i)

    def wreg(i, size, byte):
        if byte and not (not has_rex and 4 <= i <= 7):
            w8.add(i)
        elif byte:
            partial.add(i - 4)
        else:
            wr(i, size)

    def wr(i, size):
        if i is not None:
            (writes if size >= 32 else partial).add(i)

    def modrm():
        nonlocal p
        m = code[p]; p += 1
        mod, reg, rm = m >> 6, ((m >> 3) & 7) | R, m & 7
        addr = []
        if mod == 3:
            return mod, reg, rm | B, addr, m
        if rm == 4:
            sib = code[p]; p += 1
            idx, base = ((sib >> 3) & 7) | X, sib & 7
            if idx != 4:
                addr.append(idx)
            if base == 5 and mod == 0:
                p += 4
            else:
                addr.append(base | B)
        elif rm == 5 and mod == 0:
            p += 4
        else:
            addr.append(rm | B)
        if mod == 1:
            p += 1
        elif mod == 2:
            p += 4
        return mod, reg, rm, addr, m

    def rm_read(mod, rmid, addr, byte=False):
        if mod == 3:
            rreg(rmid, byte)
        else:
            reads.update(addr)

    def rm_write(mod, rmid, addr, size, byte=False):
        if mod == 3:
            wreg(rmid, size, byte)
        else:
            reads.update(addr)

    def vec(i, cls):
        if cls == 'x' or (cls == 'v' and pfx & {0x66, 0xF2, 0xF3}):
            return XMM0 + i
        return None

    def finish(k=None):
        return Insn(p - off, k or kind, reads, writes, partial, target, reads8=reads8, w8=w8, spill=spill, merge=merge, rip=ripf)

    def rel(size):
        nonlocal p, target
        d = int.from_bytes(code[p:p + size], 'little', signed=True)
        p += size
        target = va + (p - off) + d

    # ---- one-byte opcodes ---------------------------------------------------------------------------------------------------
    if op < 0x40 and (op & 7) < 6:
        alu, form = op >> 3, op & 7
        byte = form in (0, 2, 4)
        sz = 8 if byte else opsz
        if form >= 4:
            p += 1 if byte else (2 if opsz == 16 else 4)
            if alu not in (5, 6):
                pass  # reads rax: untracked
        else:
            mod, reg, rmid, addr, _ = modrm()
            if form in (0, 1):   # E, G: destination is the r/m operand
                if alu in (3, 5, 6) and mod == 3 and reg == rmid:   # sbb / sub / xor r,r: the result does not depend on r
                    wreg(rmid, sz, byte)
                else:
                    rreg(reg, byte)
                    rm_read(mod, rmid, addr, byte)
                    if alu != 7:
                        rm_write(mod, rmid, addr, sz, byte)
            else:                # G, E: destination is the register
                if alu in (3, 5, 6) and mod == 3 and reg == rmid:
                    wreg(reg, sz, byte)
                else:
                    rreg(reg, byte)
                    rm_read(mod, rmid, addr, byte)
                    if alu != 7:
                        wreg(reg, sz, byte)
        return finish()
    if 0x50 <= op <= 0x57:
        reads.add((op & 7) | B); return finish()
    if 0x58 <= op <= 0x5F:
        writes.add((op & 7) | B); return finish()
    if op == 0x63:
        mod, reg, rmid, addr, _ = modrm(); rm_read(mod, rmid, addr); wr(reg, opsz); return finish()
    if op == 0x68:
        p += 2 if 0x66 in pfx else 4; return finish()
    if op == 0x6A:
        p += 1; return finish()
    if op in (0x69, 0x6B):
        mod, reg, rmid, addr, _ = modrm(); p += 1 if op == 0x6B else (2 if opsz == 16 else 4)
        rm_read(mod, rmid, addr); wr(reg, opsz); return finish()
    if 0x70 <= op <= 0x7F:
        rel(1); return finish('jcc')
    if op in (0x80, 0x81, 0x83):
        mod, reg, rmid, addr, _ = modrm()
        isz = 1 if op != 0x81 else (2 if opsz == 16 else 4)
        imm = int.from_bytes(code[p:p + isz], 'little', signed=True); p += isz
        byte = op == 0x80
        if mod == 3 and ((reg & 7) == 1 and imm == -1 or (reg & 7) == 4 and imm == 0):   # or r,-1 / and r,0: independent of the old value
            wreg(rmid, 8 if byte else opsz, byte); return finish()
        rm_read(mod, rmid, addr, byte)
        if (reg & 7) != 7:
            rm_write(mod, rmid, addr, 8 if byte else opsz, byte)
        return finish()
    if op in (0x84, 0x85):
        mod, reg, rmid, addr, _ = modrm(); rreg(reg, op == 0x84); rm_read(mod, rmid, addr, op == 0x84); return finish()
    if op in (0x86, 0x87):
        mod, reg, rmid, addr, _ = modrm(); byte = op == 0x86
        rreg(reg, byte); rm_read(mod, rmid, addr, byte)
        wreg(reg, 8 if byte else opsz, byte); rm_write(mod, rmid, addr, 8 if byte else opsz, byte); return finish()
    if op in (0x88, 0x89):
        mod, reg, rmid, addr, _ = modrm(); byte = op == 0x88
        rreg(reg, byte); rm_write(mod, rmid, addr, 8 if byte else opsz, byte)
        if mod != 3 and len(addr) == 1 and addr[0] in (RSP, RAX, 11):   # home-space store through rsp / rax / r11 (mov rax,rsp ; mov r11,rsp prologues)
            spill.add(reg)
        return finish()
    if op in (0x8A, 0x8B):
        mod, reg, rmid, addr, _ = modrm(); byte = op == 0x8A
        rm_read(mod, rmid, addr, byte); wreg(reg, 8 if byte else opsz, byte); return finish()
    if op == 0x8C:
        mod, reg, rmid, addr, _ = modrm(); rm_write(mod, rmid, addr, opsz); return finish()
    if op == 0x8E:
        mod, reg, rmid, addr, _ = modrm(); rm_read(mod, rmid, addr); return finish()
    if op == 0x8D:
        mod, reg, rmid, addr, _ = modrm()
        if mod == 3:
            return Insn(1, 'unk', why='lea reg')
        reads.update(addr); wr(reg, opsz); return finish()
    if op == 0x8F:
        mod, reg, rmid, addr, _ = modrm(); rm_write(mod, rmid, addr, 64); return finish()
    if op == 0x90:
        if B or rep and pfx == {0xF3}:
            if B:
                reads.add(8); writes.add(8)
        return finish()
    if 0x91 <= op <= 0x97:
        r = (op & 7) | B; reads.add(r); writes.add(r); return finish()
    if op == 0x98 or op in (0x9B, 0x9C, 0x9D, 0x9E, 0x9F):
        return finish()
    if op == 0x99:
        wr(RDX, opsz); return finish()
    if 0xA0 <= op <= 0xA3:
        p += 4 if 0x67 in pfx else 8; return finish()
    if op in (0xA4, 0xA5, 0xA6, 0xA7, 0xAA, 0xAB, 0xAC, 0xAD, 0xAE, 0xAF):
        reads.update((RSI, RDI))
        if rep:
            reads.add(RCX); writes.add(RCX)
        return finish()
    if op == 0xA8:
        p += 1; return finish()
    if op == 0xA9:
        p += 2 if opsz == 16 else 4; return finish()
    if 0xB0 <= op <= 0xB7:
        p += 1; wreg((op & 7) | B, 8, True); return finish()
    if 0xB8 <= op <= 0xBF:
        p += 8 if W else (2 if opsz == 16 else 4); wr((op & 7) | B, opsz); return finish()
    if op in (0xC0, 0xC1):
        mod, reg, rmid, addr, _ = modrm(); p += 1; byte = op == 0xC0
        rm_read(mod, rmid, addr, byte); rm_write(mod, rmid, addr, 8 if byte else opsz, byte); return finish()
    if op in (0xD0, 0xD1, 0xD2, 0xD3):
        mod, reg, rmid, addr, _ = modrm(); byte = op in (0xD0, 0xD2)
        if op in (0xD2, 0xD3):
            reads8.add(RCX)   # the count is CL only
        rm_read(mod, rmid, addr, byte); rm_write(mod, rmid, addr, 8 if byte else opsz, byte); return finish()
    if op == 0xC2:
        p += 2; return finish('ret')
    if op == 0xC3:
        return finish('ret')
    if op in (0xC6, 0xC7):
        mod, reg, rmid, addr, _ = modrm()
        if (reg & 7) != 0:
            return Insn(1, 'unk', why='C6/C7 /%d' % (reg & 7))
        byte = op == 0xC6
        p += 1 if byte else (2 if opsz == 16 else 4)
        rm_write(mod, rmid, addr, 8 if byte else opsz, byte); return finish()
    if op == 0xC9:
        return finish()
    if op in (0xCC, 0xF4):
        return finish('stop')
    if op == 0xCD:
        p += 1; return finish('stop')
    if 0xD8 <= op <= 0xDF:
        mod, reg, rmid, addr, _ = modrm(); reads.update(addr); return finish()
    if op in (0xE0, 0xE1, 0xE2, 0xE3):
        rel(1); reads.add(RCX)
        if op != 0xE3:
            writes.add(RCX)
        return finish('jcc')
    if op == 0xE8:
        rel(4); return finish('call')
    if op == 0xE9:
        rel(4); return finish('jmp')
    if op == 0xEB:
        rel(1); return finish('jmp')
    if op in (0xF5, 0xF8, 0xF9, 0xFA, 0xFB, 0xFC, 0xFD):
        return finish()
    if op in (0xF6, 0xF7):
        mod, reg, rmid, addr, _ = modrm(); byte = op == 0xF6; sub = reg & 7
        sz = 8 if byte else opsz
        if sub in (0, 1):
            p += 1 if byte else (2 if opsz == 16 else 4); rm_read(mod, rmid, addr, byte)
        elif sub in (2, 3):
            rm_read(mod, rmid, addr, byte); rm_write(mod, rmid, addr, sz, byte)
        else:
            rm_read(mod, rmid, addr, byte)
            if sub in (6, 7) and not byte:
                reads.add(RDX)
            if not byte:
                wr(RDX, opsz)
        return finish()
    if op in (0xFE, 0xFF):
        mod, reg, rmid, addr, mbyte = modrm(); sub = reg & 7; byte = op == 0xFE
        if sub in (0, 1):
            rm_read(mod, rmid, addr, byte); rm_write(mod, rmid, addr, 8 if byte else opsz, byte); return finish()
        if op == 0xFF and sub in (2, 3, 4, 5):
            rm_read(mod, rmid, addr)
            ripf = (mbyte >> 6) == 0 and (mbyte & 7) == 5   # call/jmp [rip+x]: an import or a global function pointer
            return finish('call' if sub in (2, 3) else 'jmp')   # indirect: target None
        if op == 0xFF and sub == 6:
            rm_read(mod, rmid, addr); return finish()
        return Insn(1, 'unk', why='FE/FF /%d' % sub)

    # ---- VEX ------------------------------------------------------------------------------------------------------------------
    if op in (0xC4, 0xC5):
        if op == 0xC5:
            b1 = code[p]; p += 1
            R = 0 if b1 & 0x80 else 8; Xv = Bv = 0; vvvv = (~(b1 >> 3)) & 15; mp = 1; pp = b1 & 3
        else:
            b1, b2 = code[p], code[p + 1]; p += 2
            R = 0 if b1 & 0x80 else 8; Xv = 0 if b1 & 0x40 else 8; Bv = 0 if b1 & 0x20 else 8; mp = b1 & 0x1F
            vvvv = (~(b2 >> 3)) & 15; pp = b2 & 3
        vop = code[p]; p += 1
        X, B = Xv, Bv
        if mp == 1 and vop == 0x77:
            return finish()
        mod, reg, rmid, addr, _ = modrm()
        if mp == 3:
            p += 1
        elif mp == 1 and vop in (0x70, 0x71, 0x72, 0x73, 0xC2, 0xC4, 0xC5, 0xC6):
            p += 1
        elif mp not in (1, 2):
            return Insn(1, 'unk', why='VEX map %d' % mp)
        if mp == 2 and vop in (0xF2, 0xF3, 0xF5, 0xF6, 0xF7) or mp == 3 and vop == 0xF0:   # BMI: general registers
            reads.add(vvvv); rm_read(mod, rmid, addr); writes.add(reg); return finish()
        x_reg, x_rm = XMM0 + reg, XMM0 + rmid
        stores = (mp == 1 and vop in (0x11, 0x13, 0x17, 0x29, 0x2B, 0x7F, 0xD6, 0xE7)) or (mp == 3 and vop in _P3A_EXTRACT)
        gpr_rm_w = (mp == 1 and vop == 0x7E and pp == 1) or (mp == 3 and vop in _P3A_EXTRACT)
        gpr_reg_w = mp == 1 and vop in (0x2C, 0x2D, 0x50, 0xD7, 0xC5) or (mp == 1 and vop == 0x6E and False)
        if stores or gpr_rm_w:
            reads.add(x_reg)
            if gpr_rm_w:
                rm_write(mod, rmid, addr, 64)
            elif mod == 3:
                writes.add(x_rm)
                reads.add(XMM0 + vvvv)
            else:
                reads.update(addr)
            return finish()
        if mp == 1 and vop in (0x2E, 0x2F):
            reads.update((x_reg, x_rm) if mod == 3 else (x_reg,)); reads.update(addr); return finish()
        if gpr_reg_w:
            writes.add(reg); reads.add(x_rm) if mod == 3 else reads.update(addr); return finish()
        gpr_src = (mp == 1 and vop in (0x2A, 0x6E)) or (mp == 3 and vop in _P3A_INSERT)
        reads.add(XMM0 + vvvv)
        if gpr_src:
            rm_read(mod, rmid, addr)
        elif mod == 3:
            reads.add(x_rm)
        else:
            reads.update(addr)
        if mp == 2 and 0x96 <= vop <= 0xBF:
            reads.add(x_reg)
        writes.add(x_reg)
        return finish()
    if op == 0x62:
        return Insn(1, 'unk', why='EVEX')

    # ---- two-byte 0F map -------------------------------------------------------------------------------------------------------
    if op != 0x0F:
        return Insn(1, 'unk', why='opcode %02X' % op)
    op2 = code[p]; p += 1
    if op2 == 0x05 or op2 == 0x0B:
        return finish('stop')
    if op2 == 0x31:
        writes.update((RAX, RDX)); return finish()
    if op2 == 0xA2:
        reads.update((RAX, RCX)); writes.update((RAX, RBX, RCX, RDX)); return finish()
    if op2 == 0x77:
        return finish()
    if op2 in (0x0D, 0x18, 0x19, 0x1A, 0x1B, 0x1C, 0x1D, 0x1E, 0x1F):
        mod, reg, rmid, addr, _ = modrm(); reads.update(addr); return finish()
    if 0x80 <= op2 <= 0x8F:
        rel(4); return finish('jcc')
    if 0x90 <= op2 <= 0x9F:
        mod, reg, rmid, addr, _ = modrm(); rm_write(mod, rmid, addr, 8, True); return finish()
    if 0x40 <= op2 <= 0x4F:
        mod, reg, rmid, addr, _ = modrm(); reads.add(reg); rm_read(mod, rmid, addr); wr(reg, opsz)
        if opsz >= 32:
            writes.discard(reg); reads.add(reg); writes.add(reg)
        return finish()
    if op2 in (0xA3, 0xAB, 0xB3, 0xBB):
        mod, reg, rmid, addr, _ = modrm(); reads.add(reg); rm_read(mod, rmid, addr)
        if op2 != 0xA3:
            rm_write(mod, rmid, addr, opsz)
        return finish()
    if op2 in (0xA4, 0xA5, 0xAC, 0xAD):
        mod, reg, rmid, addr, _ = modrm()
        if op2 in (0xA4, 0xAC):
            p += 1
        else:
            reads.add(RCX)
        reads.add(reg); rm_read(mod, rmid, addr); rm_write(mod, rmid, addr, opsz); return finish()
    if op2 == 0xAF:
        mod, reg, rmid, addr, _ = modrm(); reads.add(reg); rm_read(mod, rmid, addr); wr(reg, opsz); return finish()
    if op2 == 0xAE:
        mod, reg, rmid, addr, _ = modrm()
        reads.update(addr)
        if mod == 3:
            reads.add(rmid)
        return finish()
    if op2 in (0xB0, 0xB1):
        mod, reg, rmid, addr, _ = modrm(); byte = op2 == 0xB0
        rreg(reg, byte); rm_read(mod, rmid, addr, byte); rm_write(mod, rmid, addr, 8 if byte else opsz, byte)
        return finish()
    if op2 in (0xB6, 0xB7, 0xBE, 0xBF):
        mod, reg, rmid, addr, _ = modrm(); rm_read(mod, rmid, addr, op2 in (0xB6, 0xBE)); wr(reg, opsz); return finish()
    if op2 in (0xB8, 0xBC, 0xBD):
        mod, reg, rmid, addr, _ = modrm(); rm_read(mod, rmid, addr); wr(reg, opsz); return finish()
    if op2 == 0xBA:
        mod, reg, rmid, addr, _ = modrm(); p += 1; rm_read(mod, rmid, addr)
        if (reg & 7) >= 5:
            rm_write(mod, rmid, addr, opsz)
        return finish()
    if op2 in (0xC0, 0xC1):
        mod, reg, rmid, addr, _ = modrm(); byte = op2 == 0xC0
        rreg(reg, byte); rm_read(mod, rmid, addr, byte)
        wreg(reg, 8 if byte else opsz, byte); rm_write(mod, rmid, addr, 8 if byte else opsz, byte); return finish()
    if op2 == 0xC7:
        mod, reg, rmid, addr, _ = modrm()
        if mod == 3:
            if (reg & 7) in (6, 7):
                wr(rmid, opsz); return finish()
            return Insn(1, 'unk', why='0F C7 reg')
        reads.update(addr); reads.update((RAX, RBX, RCX, RDX)); writes.update((RAX, RDX)); return finish()
    if 0xC8 <= op2 <= 0xCF:
        r = (op2 & 7) | B; reads.add(r); writes.add(r); return finish()
    if op2 == 0x38:
        op3 = code[p]; p += 1
        mod, reg, rmid, addr, _ = modrm()
        if op3 in (0xF0, 0xF1) and 0xF2 not in pfx:      # movbe
            if op3 == 0xF0:
                rm_read(mod, rmid, addr); wr(reg, opsz)
            else:
                reads.add(reg); rm_write(mod, rmid, addr, opsz)
            return finish()
        if op3 in (0xF0, 0xF1):                           # crc32
            reads.add(reg); rm_read(mod, rmid, addr, op3 == 0xF0); wr(reg, 32); return finish()
        if op3 in (0xF6,):
            reads.add(reg); rm_read(mod, rmid, addr); wr(reg, opsz); return finish()
        rv = vec(reg - R + R, 'v')
        if mod == 3:
            mv = vec(rmid, 'v')
            if mv is not None:
                reads.add(mv)
        else:
            reads.update(addr)
        if rv is not None:
            if op3 in (0x17,):
                reads.add(rv)
            elif op3 in _P38_WRITE:
                writes.add(rv)
            else:
                reads.add(rv); writes.add(rv)
        return finish()
    if op2 == 0x3A:
        op3 = code[p]; p += 1
        mod, reg, rmid, addr, _ = modrm(); p += 1
        rv = vec(reg, 'v')
        if op3 in _P3A_EXTRACT:
            if rv is not None:
                reads.add(rv)
            rm_write(mod, rmid, addr, 64); return finish()
        if op3 in _P3A_INSERT:
            rm_read(mod, rmid, addr)
        elif mod == 3:
            mv = vec(rmid, 'v')
            if mv is not None:
                reads.add(mv)
        else:
            reads.update(addr)
        if rv is not None:
            if op3 in _P3A_ROUND:
                writes.add(rv)
            else:
                reads.add(rv); writes.add(rv)
        return finish()
    if op2 in _SHIFT_GROUPS:
        mod, reg, rmid, addr, _ = modrm(); p += 1
        mv = vec(rmid, 'v') if mod == 3 else None
        if mv is not None:
            reads.add(mv); writes.add(mv)
        reads.update(addr)
        return finish()
    if op2 == 0x7E:
        mod, reg, rmid, addr, _ = modrm()
        if 0xF3 in pfx:   # movq xmm, xmm/m64
            rv = vec(reg, 'x')
            if mod == 3:
                reads.add(XMM0 + rmid)
            else:
                reads.update(addr)
            writes.add(rv)
        else:             # movd/movq r/m, mm/xmm
            rv = vec(reg, 'v')
            if rv is not None:
                reads.add(rv)
            rm_write(mod, rmid, addr, 64 if W else 32)
        return finish()
    if op2 == 0x6E:
        mod, reg, rmid, addr, _ = modrm(); rv = vec(reg, 'v'); rm_read(mod, rmid, addr)
        if rv is not None:
            writes.add(rv)
        return finish()
    if op2 in _V:
        kind_v, rc, mc, imm = _V[op2]
        mod, reg, rmid, addr, _ = modrm(); p += imm
        if rc == 'g':
            rg = reg; rv = None
        else:
            rg = None; rv = vec(reg, rc)
        if mc == 'g':
            mg, mv = True, None
        else:
            mg, mv = False, (vec(rmid, mc) if mod == 3 else None)
        if rv is not None and kind_v == 'w' and pfx & {0xF2, 0xF3} and (op2 in (0x2A, 0x51, 0x52, 0x53, 0x5A) or (op2 == 0x10 and mod == 3)):
            merge.add(rv)   # scalar form: the destination's upper lanes are kept (movss/movsd reg,reg, cvtsi2ss, sqrtss, cvtss2sd ...)
        same = mod == 3 and reg == rmid and rc == mc and op2 in _ZERO_IDIOM_V
        # source operand (the r/m side)
        if kind_v == 'st':
            if mod == 3:
                if mg:
                    wr(rmid, 64 if W else 32)
                elif mv is not None:
                    writes.add(mv)
            else:
                reads.update(addr)
            if rv is not None:
                reads.add(rv)
            if rg is not None:
                reads.add(rg)
            return finish()
        if same:
            if rv is not None:
                writes.add(rv)
            return finish()
        if mod == 3:
            if mg:
                reads.add(rmid)
            elif mv is not None:
                reads.add(mv)
        else:
            reads.update(addr)
        if kind_v == 'r':
            if rv is not None:
                reads.add(rv)
            if rg is not None:
                reads.add(rg)
        elif kind_v == 'rw':
            if rv is not None:
                reads.add(rv); writes.add(rv)
        else:   # 'w'
            if rv is not None:
                writes.add(rv)
            if rg is not None:
                wr(rg, 64 if W else 32)
        return finish()
    return Insn(1, 'unk', why='0F %02X' % op2)


# ---- liveness walk -------------------------------------------------------------------------------------------------------------
ARG_GPR = (RCX, RDX, 8, 9)
ARG_XMM = tuple(XMM0 + n for n in range(1, 4))
ARGS = frozenset(ARG_GPR + ARG_XMM)
TRACKED_DEFAULT = TRACKED | {XMM0}   # XMM0 too: a detour returns RAX only, so a caller reading XMM0 after the call (a float return) is broken as well


class Result:
    """status: 'PASS' | 'FAIL' | 'WARN'.
    fails = [(reg id, va of the reading instruction, via)] (via = '' or 'argument of the call at <va>');
    unknowns = [(va, why, bytes)] (undecodable bytes, an unfollowable jump / call, a merging write ...); limit = budget hit."""
    __slots__ = ('status', 'fails', 'unknowns', 'limit', 'steps', 'cut')

    def __init__(self):
        self.status, self.fails, self.unknowns, self.limit, self.steps, self.cut = 'PASS', [], [], False, 0, 0   # cut = callee walks stopped at their budget (a visible limit, not a WARN)


def _find(sections, va):
    for base, code in sections:
        if base <= va < base + len(code):
            return base, code
    return None


_CALLEE = {}


def _callee(secs, target, pending, bok, depth, jmp_reach, budget):
    """-> ([(kind, reg, va, why)], cut). kind 'fail' = an argument register read before any conditional branch (the caller never set it);
    'warn' = read after a branch (the callee's path is unknown, so it may belong to another case) or an undecodable instruction."""
    key = (id(secs), target, pending, bok, depth)
    _KEEP[id(secs)] = secs
    hit = _CALLEE.get(key)
    if hit is not None:
        return hit
    _CALLEE[key] = ((), 0)   # recursion guard
    items, cut = [], 0
    sec = _find(secs, target)
    if sec is None:
        items.append(('warn', None, target, 'call target outside the executable sections'))
    else:
        cbase, ccode = sec
        st = [(target, pending, bok, 0)]
        sn = set()
        steps = 0
        while st:
            va, pend, bk, nbr = st.pop()
            while True:
                if (va, pend, bk, nbr) in sn:
                    break
                sn.add((va, pend, bk, nbr))
                steps += 1
                if steps > budget:
                    cut += 1; st.clear(); break
                off = va - cbase
                if not 0 <= off < len(ccode):
                    break
                ins = _decode_cached(ccode, off, va)
                if ins.kind == 'unk':
                    items.append(('warn', None, va, ins.why)); break
                rd = ((ins.reads - ins.spill) & pend) | (((ins.reads8 - ins.spill) & pend) - bk)
                for r in sorted(rd):
                    if nbr == 0:
                        items.append(('fail', r, va, ''))
                    else:
                        items.append(('warn', r, va, '%s read after a branch (possible argument, path-insensitive)' % reg_name(r)))
                pend = pend - rd - ins.writes
                bk = (bk | ins.w8) - ins.writes
                if not pend:
                    break
                nxt = va + ins.length
                if ins.kind == 'seq':
                    va = nxt
                elif ins.kind == 'jcc':
                    if ins.target is not None and cbase <= ins.target < cbase + len(ccode):
                        st.append((ins.target, pend, bk, nbr + 1))
                    nbr += 1
                    va = nxt
                elif ins.kind in ('jmp', 'call'):
                    if ins.kind == 'jmp' and ins.target is not None and abs(ins.target - va) <= jmp_reach and cbase <= ins.target < cbase + len(ccode):
                        va = ins.target
                        continue
                    if ins.target is not None and depth > 1:
                        sub, c2 = _callee(secs, ins.target, pend & ARGS, bk, depth - 1, jmp_reach, budget)
                        items.extend(sub if nbr == 0 else [(k if k == 'warn' else 'warn', r, a, w or '%s read after a branch (possible argument, path-insensitive)' % reg_name(r)) for k, r, a, w in sub])
                        cut += c2
                    if ins.kind == 'jmp':
                        break
                    pend = pend - {XMM0}
                    va = nxt
                else:
                    break
    out = (tuple(items), cut)
    _CALLEE[key] = out
    return out


_CACHE = {}
_KEEP = {}


def _decode_cached(code, off, va):
    k = (id(code), off)
    r = _CACHE.get(k)
    if r is None:
        _KEEP[id(code)] = code   # keep the buffer alive: an id() must never be reused for another module's bytes
        if len(_CACHE) > 3_000_000:
            _CACHE.clear()
        r = _CACHE[k] = decode(code, off, va)
    return r


def analyse(code, base_va, start_va, tracked=TRACKED_DEFAULT, budget=20000, jmp_reach=0x800, sections=None, callee_depth=2, callee_budget=200):
    """Walk from `start_va` (a return address) inside `code` (bytes of one executable section starting at `base_va`). Returns a Result.
    `sections` = [(base, bytes)] of every executable section, so a direct call / far jump can be followed into its target.
    A CALL does not end the walk: the callee clobbers every volatile register, so a later read of a still-pending register (one that was
    never rewritten since the hooked call) is a FAIL exactly like a read right after the hooked call (the compiler relied on the callee
    preserving it). At a direct call or tail jump the pending argument registers (RCX RDX R8 R9 XMM1-3) are also walked into the target
    (`callee_depth` levels): a read there is an argument the caller did not set = FAIL (a raw spill to [rsp+x] / [rax+x] is the home-space
    store of an unused argument and is ignored). Anything that cannot be followed with argument registers pending is a WARN:
    an indirect call / jump through a register or a table, a target outside the executable sections."""
    res = Result()
    secs = sections or [(base_va, code)]
    stack = [(start_va, frozenset(tracked), frozenset(), '')]
    seen = set()
    first_fail = set()

    def fail(r, at, via):
        if (r, at, via) not in first_fail:
            first_fail.add((r, at, via)); res.fails.append((r, at, via))

    def unknown(va, why):
        sec = _find(secs, va)
        raw = bytes(sec[1][va - sec[0]:va - sec[0] + 8]).hex(' ') if sec else ''
        res.unknowns.append((va, why, raw))

    def into_callee(target, pending, bok, site, depth):
        """Walk the pending argument registers into a direct call / jump target (cached per target: independent of the call site)."""
        items, cut = _callee(secs, target, pending, bok, depth, jmp_reach, callee_budget)
        res.cut += cut
        for kind, r, at, why in items:
            if kind == 'fail':
                fail(r, at, 'argument of the call at %#x' % site)
            else:
                unknown(at, why + ' (callee of the call at %#x)' % site)

    while stack:
        va, pending, bok, _tag = stack.pop()
        while True:
            if (va, pending, bok) in seen:
                break
            seen.add((va, pending, bok))
            if res.steps >= budget:
                res.limit = True
                break
            res.steps += 1
            sec = _find(secs, va)
            if sec is None:
                unknown(va, 'walked out of the executable sections'); break
            sbase, scode = sec
            ins = _decode_cached(scode, va - sbase, va)
            if ins.kind == 'unk':
                unknown(va, ins.why); break
            bad = (ins.reads & pending) | ((ins.reads8 & pending) - bok)
            for r in sorted(bad):
                fail(r, va, '')
            pending = pending - bad   # each register once per path
            for r in sorted(ins.merge & pending):
                unknown(va, 'scalar write keeps the upper lanes of %s' % reg_name(r))
            pending = pending - ins.writes
            bok = (bok | ins.w8) - ins.writes
            if not pending:
                break
            nxt = va + ins.length
            args = pending & ARGS
            if ins.kind == 'seq':
                va = nxt
            elif ins.kind == 'jcc':
                if ins.target is None or _find(secs, ins.target) is None:
                    unknown(va, 'conditional branch target outside the executable sections')
                else:
                    stack.append((ins.target, pending, bok, ''))
                va = nxt
            elif ins.kind == 'jmp':
                if ins.target is not None and abs(ins.target - va) <= jmp_reach and _find(secs, ins.target):
                    va = ins.target
                elif ins.target is not None:       # tail call
                    if args:
                        into_callee(ins.target, args, bok, va, callee_depth)
                    break
                else:
                    if RCX in args and not ins.rip:
                        unknown(va, 'indirect jump with rcx still holding its pre-call value (jump table / tail call through a register)')
                    break
            elif ins.kind == 'call':
                if ins.target is not None:
                    if args:
                        into_callee(ins.target, args, bok, va, callee_depth)
                elif RCX in args and not ins.rip:   # RDX / R8 / R9 / XMM1-3 depend on the callee's arity, unknown for an indirect callee (documented limit)
                    unknown(va, 'indirect call with rcx still holding its pre-call value (the callee may take it as an argument)')
                pending = pending - {XMM0}   # xmm0 / rax = the callee's return value
                if not pending:
                    break
                va = nxt   # a call clobbers all volatiles; the pending ones stay "never rewritten"
            else:   # ret, stop
                break
    if res.fails:
        res.status = 'FAIL'
    elif res.unknowns or res.limit:
        res.status = 'WARN'
    return res
