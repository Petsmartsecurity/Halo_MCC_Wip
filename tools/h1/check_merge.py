"""Independent verifier for a merged tag block (merge_model.Merged). Deliberately shares no walking code with
tag_closure/merge_model: it re-reads the *merged bytes* from the tag table, with its own field iteration, and checks
  1. table: ids (low word = index, salt unique), class fourccs, names inside the block, data pointers inside the block
  2. every TagDependency / TagID field in every tag resolves to a live entry, and the dependency class matches the
     target's class or one of its parent classes
  3. every reflexive / raw-data pointer of every tag lands inside the block, and for appended tags inside the
     appended region (never in the donor's address range left over from the copy, never in the old table)
  4. appended allocations do not overlap each other or the old data
  5. the destination's original bytes are untouched except the declared header patches
Returns a list of error strings (empty = pass).
"""
import struct, sys, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from tagdef import Defs
import tag_closure as T  # only for the FOURCC->struct name table (data, not logic)

D = Defs()
NONE = 0xFFFFFFFF


def _fields(sname):
    d = D.t[sname]
    out = []
    off = 0
    if 'inherits' in d:
        out = _fields(d['inherits'])
        off = D.struct_size(d['inherits'])
    for f in d['fields']:
        out.append((off, f))
        off += D.size_of_type(f)
    return out


def check(mg, dst_bytes, dst_tag_off, dst_tag_size, dst_count):
    """Returns (errors, preexisting): errors concern appended tags/table/header; `preexisting` are problems already
    present in the unmodified destination tags (reported, not blamed on the merge)."""
    errs = []
    pre = []
    blk, base = mg.block, mg.base
    lim = base + len(blk)
    app_lo = mg.regions[0][0]

    def u32(va):
        return struct.unpack_from('<I', blk, va - base)[0]

    def inb(va, n=1):
        return base <= va and va + n <= lim

    tva = u32(base)
    cnt = u32(base + 0xC)
    if tva != mg.table_va or cnt != mg.count:
        errs.append('header table/count mismatch')
    ent = []
    ids, keys = set(), set()
    for i in range(cnt):
        o = tva + i * 32
        if not inb(o, 32):
            errs.append('table entry %d outside block' % i)
            return list(errs_list), pre
        cls = bytes(blk[o - base:o - base + 4][::-1]).decode('latin1')
        p1 = bytes(blk[o - base + 4:o - base + 8][::-1]).decode('latin1')
        p2 = bytes(blk[o - base + 8:o - base + 12][::-1]).decode('latin1')
        tid, nptr, dptr = struct.unpack_from('<3I', blk, o - base + 12)
        if (tid & 0xFFFF) != i:
            errs.append('entry %d id %#x low word != index' % (i, tid))
        if tid in ids:
            errs.append('duplicate id %#x' % tid)
        ids.add(tid)
        if not inb(nptr, 1):
            errs.append('entry %d name ptr %#x outside block' % (i, nptr))
            nm = '?'
        else:
            s = nptr - base
            nm = bytes(blk[s:blk.index(b'\0', s)]).decode('latin1')
        if (cls, nm) in keys:
            errs.append('duplicate tag %s %s' % (cls, nm))
        keys.add((cls, nm))
        if dptr and not inb(dptr, 4):
            errs.append('entry %d data ptr %#x outside block' % (i, dptr))
        ent.append((cls, p1, p2, tid, nm, dptr))
        if i >= dst_count and nptr < app_lo:
            errs.append('new entry %d name in old data' % i)
        if i >= dst_count and dptr < app_lo:
            errs.append('new entry %d body in old data' % i)

    owned = []  # (lo, hi, label) allocations reached from new tags

    cur_new = [True]

    class _Sink(list):
        def append(self, x):
            (errs_list if cur_new[0] else pre).append(x)

    errs_list = errs
    errs = _Sink()

    def walk_tag(i, new):
        cur_new[0] = new
        cls, _, _, tid, nm, dptr = ent[i]
        sname = T.FOURCC.get(cls)
        if sname is None or not dptr:
            return
        spans = []

        def ptr_ok(p, n, what):
            if not inb(p, n):
                errs.append('%s: %s ptr %#x+%d outside block' % (nm, what, p, n))
                return False
            if new and p < app_lo:
                errs.append('%s: %s ptr %#x points into old data/old table' % (nm, what, p))
                return False
            spans.append((p, p + n, nm + ':' + what))
            return True

        def rec(sn, va, depth):
            if depth > 12:
                errs.append(nm + ': depth')
                return
            for off, f in _fields(sn):
                t = f['type']
                if t == 'pad':
                    continue
                n = f.get('count', 1) * (2 if f.get('bounds') else 1)
                es = D.size_of_type({**f, 'count': 1, 'bounds': False})
                for k in range(n):
                    fva = va + off + k * es
                    if t == 'TagDependency':
                        dcls = bytes(blk[fva - base:fva - base + 4][::-1]).decode('latin1')
                        v = u32(fva + 12)
                        if v != NONE:
                            resolve(v, dcls, nm, f.get('name'))
                    elif t == 'TagID':
                        v = u32(fva)
                        if v not in (NONE, 0) and f.get('name') not in T.NON_REF_TAGIDS:
                            resolve(v, None, nm, f.get('name'))
                    elif t == 'TagReflexive':
                        if (sn, f.get('name')) in T.CACHE_ONLY_REFLEXIVES:
                            continue
                        c, p, _ = struct.unpack_from('<III', blk, fva - base)
                        if c:
                            es2 = D.struct_size(f['struct'])
                            if ptr_ok(p, c * es2, f.get('name')):
                                for j in range(c):
                                    rec(f['struct'], p + j * es2, depth + 1)
                    elif t == 'TagDataOffset':
                        sz, fl, _fo, p, _x = struct.unpack_from('<5I', blk, fva - base)
                        if sz and p and not fl & 1:
                            ptr_ok(p, sz, f.get('name'))
                    elif t in D.t and D.t[t]['type'] == 'struct':
                        rec(t, fva, depth + 1)

        spans.append((dptr, dptr + D.struct_size(sname), nm + ':root'))
        if new and dptr < app_lo:
            errs.append(nm + ': root in old data')
        rec(sname, dptr, 0)
        if new:
            owned.extend(spans)

    def resolve(v, dcls, who, field):
        idx = v & 0xFFFF
        if idx >= cnt or ent[idx][3] != v:
            errs.append('%s.%s: id %#x does not resolve' % (who, field, v))
            return
        if dcls is not None and dcls not in (ent[idx][0], ent[idx][1], ent[idx][2]) and dcls != '\xff\xff\xff\xff':
            errs.append('%s.%s: dependency class %r but target %s is %r' % (who, field, dcls, ent[idx][4], ent[idx][0]))

    for i in range(cnt):
        walk_tag(i, i >= dst_count)
    cur_new[0] = True

    # overlap check over everything the new tags own (distinct spans only: shared identical spans of one tag are fine)
    owned = sorted(set(owned))
    last_hi, last = 0, None
    for lo, hi, lab in owned:
        if lo < last_hi and not (last and last[0] == lo and last[1] == hi):
            errs.append('overlap: %s and %s' % (last[2], lab))
        if hi > last_hi:
            last_hi, last = hi, (lo, hi, lab)
    # allocations (regions) must be disjoint and inside the free room
    regs = sorted(mg.regions)
    for a, b in zip(regs, regs[1:]):
        if a[0] + a[1] > b[0]:
            errs.append('region overlap %s / %s' % (a[2], b[2]))
    if regs and regs[-1][0] + regs[-1][1] > mg.limit_va:
        errs.append('appended region reaches the BSP area')
    # original bytes untouched except header patches
    patched = {o + k for o, _, _, _ in mg.header_patches for k in range(4)}
    orig = dst_bytes[dst_tag_off:dst_tag_off + dst_tag_size]
    cur = bytes(blk[:len(orig)])
    if orig != cur:
        k = next((i for i in range(len(orig)) if orig[i] != cur[i] and i not in patched), None)
        if k is not None:
            errs.append('destination byte %#x modified' % k)
    return list(errs_list), pre
