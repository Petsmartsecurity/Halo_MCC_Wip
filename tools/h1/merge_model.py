"""Offline dry run of a load-time tag merge (PLAN 6.E-B spike): build, in memory only, what the destination map's
tag-data block would look like after appending a donor weapon's missing tags. Nothing is written to disk by this
module and map files are only read. The result is verified by check_merge.py (independent code path).

Model of the engine block: the destination's tag data is read to `dst.base` (0x50000000 on every campaign map) and
the appended region lives between its end and the lowest BSP address (free room, ~49 MiB on a10).
"""
import struct, sys, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import tag_closure as T
from tagdef import Defs

ALIGN = 16


def align(x, a=ALIGN):
    return (x + a - 1) // a * a


class Merged:
    def __init__(self):
        self.block = None          # bytearray: dst tag data followed by the appended region (index 0 = dst.base)
        self.base = 0
        self.orig_size = 0
        self.table_va = 0
        self.count = 0
        self.new_indices = []      # dst indices of appended tags
        self.idmap = {}            # donor tag id -> merged tag id
        self.header_patches = []   # (offset, old, new, what)
        self.regions = []          # (va, size, what) appended allocations
        self.model_patches = []    # human-readable list of model-data changes the engine side would need
        self.model_supplement = {'vertices': 0, 'indices': 0, 'parts': 0}
        self.limit_va = 0


def plan_and_build(dst, src, root, table_gap=0):
    walks = {}
    c = T.closure(src, root, dst, walks)
    copy = sorted(c['copy'])
    n_new = len(copy)
    mg = Merged()
    mg.base, mg.orig_size = dst.base, dst.tag_size
    mg.limit_va = dst.bsp_min_va()
    new_index = {si: dst.tag_count + k for k, si in enumerate(copy)}
    # ids: continue the salt sequence, skipping salts already used
    used = {e['id'] >> 16 for e in dst.entries}
    salt = max(used)
    for si in copy:
        salt = (salt + 1) & 0xFFFF
        while salt in used:
            salt = (salt + 1) & 0xFFFF
        used.add(salt)
        mg.idmap[src.entries[si]['id']] = (salt << 16) | new_index[si]
    for si, dj in c['reuse'].items():
        mg.idmap[src.entries[si]['id']] = dst.entries[dj]['id']

    # ---- allocate -----------------------------------------------------------------------
    cur = align(dst.end_va)
    mg.table_va = cur
    mg.regions.append((cur, (dst.tag_count + n_new) * 32, 'tag table'))
    cur += (dst.tag_count + n_new) * 32
    alloc = {}       # (src idx, src va) -> new va
    name_va = {}
    for si in copy:
        nm = src.entries[si]['name'].encode('latin1') + b'\0'
        cur = align(cur, 4)
        name_va[si] = cur
        mg.regions.append((cur, len(nm), 'name:' + src.entries[si]['name']))
        cur += len(nm)
    for si in copy:
        w = walks[si]
        starts = {}
        for s in w.spans:
            if s.va in starts and starts[s.va] != s.size:
                raise ValueError('span size clash in %s at %#x' % (w.name, s.va))
            starts[s.va] = s.size
        for va in sorted(starts):
            cur = align(cur)
            alloc[(si, va)] = cur
            mg.regions.append((cur, starts[va], '%s@%#x' % (w.name, va)))
            cur += starts[va]
    end = align(cur)
    if end > mg.limit_va:
        raise ValueError('appended region %#x..%#x exceeds free room (BSP at %#x)' % (mg.regions[0][0], end, mg.limit_va))

    # ---- model data supplement (vertices/indices live in the map's model-data region, not in tag data) ----
    # Offsets are relative to two SUPPLEMENT buffers (own vertex + index buffer created by the DLL after the
    # engine's b7ed0c pass), not appended to the destination's: the engine reads its own buffers straight from the
    # destination file at header offsets, which cannot contain donor data.
    vcur, icur = 0, 0
    part_patch = {}
    for si in copy:
        if src.entries[si]['cls'] != 'mod2':
            continue
        w = walks[si]
        ps = [s for s in w.spans if s.label == 'GBXModelGeometryPart']
        po = Defs().offsets('ModelGeometryPart')
        for s in ps:
            for k in range(s.size // 132):
                fva = s.va + k * 132
                fo = src.fo(fva)
                vt = struct.unpack_from('<H', src.d, fo + po['vertex type'][0])[0]
                vc = struct.unpack_from('<I', src.d, fo + po['vertex count'][0])[0]
                tc = struct.unpack_from('<I', src.d, fo + po['triangle count'][0])[0]
                vb, ib = vc * T.VERTEX_SIZE[vt], (tc + 2) * 2
                part_patch[(si, fva)] = (vcur, icur, vb, ib,
                                         struct.unpack_from('<I', src.d, fo + po['vertex offset'][0])[0],
                                         struct.unpack_from('<I', src.d, fo + po['triangle offset'][0])[0])
                vcur += vb
                icur += align(ib, 4)
                mg.model_supplement['parts'] += 1
    mg.model_supplement['vertices'] = vcur
    mg.model_supplement['indices'] = icur

    # ---- build the block ------------------------------------------------------------------
    off = lambda va: va - mg.base
    blk = bytearray(dst.d[dst.tag_off:dst.tag_off + dst.tag_size])
    blk.extend(b'\0' * (end - mg.base - len(blk)))
    mg.block = blk
    # table: old entries verbatim, then new
    tab = off(mg.table_va)
    blk[tab:tab + dst.tag_count * 32] = dst.d[dst.table_off:dst.table_off + dst.tag_count * 32]
    for si in copy:
        e = src.entries[si]
        ni = new_index[si]
        ent = (e['cls'][::-1].encode('latin1') + e['p1'][::-1].encode('latin1') + e['p2'][::-1].encode('latin1')
               + struct.pack('<5I', mg.idmap[e['id']], name_va[si], alloc[(si, e['ptr'])], 0, 0))
        blk[tab + ni * 32:tab + ni * 32 + 32] = ent
        nm = e['name'].encode('latin1') + b'\0'
        blk[off(name_va[si]):off(name_va[si]) + len(nm)] = nm
        mg.new_indices.append(ni)
    # tag bodies
    for si in copy:
        w = walks[si]
        for s in w.spans:
            nva = alloc[(si, s.va)]
            blk[off(nva):off(nva) + s.size] = src.d[src.fo(s.va):src.fo(s.va) + s.size]
        for kind, fva, val, extra in w.fixups:
            # field lives in some span of this tag: find its new address
            owner = [s for s in w.spans if s.va <= fva < s.va + s.size]
            if len(owner) != 1:
                raise ValueError('fixup field %#x in %s owned by %d spans' % (fva, w.name, len(owner)))
            nfva = alloc[(si, owner[0].va)] + (fva - owner[0].va)
            if kind == 'ptr':
                new = alloc[(si, val)]
            else:
                if val not in mg.idmap:
                    raise ValueError('unmapped tag id %#x in %s' % (val, w.name))
                new = mg.idmap[val]
            struct.pack_into('<I', blk, off(nfva), new)
        # model part offsets
        for s in w.spans:
            if s.label == 'GBXModelGeometryPart':
                po = Defs().offsets('ModelGeometryPart')
                for k in range(s.size // 132):
                    nv, ni_, vb, ib, ov, ot = part_patch[(si, s.va + k * 132)]
                    base_o = off(alloc[(si, s.va)]) + k * 132
                    struct.pack_into('<I', blk, base_o + po['vertex offset'][0], nv)
                    struct.pack_into('<I', blk, base_o + po['triangle offset'][0], ni_)
                    struct.pack_into('<I', blk, base_o + po['triangle offset 2'][0], ni_)
    # header: tag array pointer and count (the engine also keeps the count in DAT_182b22f50+0xC)
    for o_, new, what in ((0, mg.table_va, 'tag array pointer'), (0xC, dst.tag_count + n_new, 'tag count')):
        old = struct.unpack_from('<I', blk, o_)[0]
        mg.header_patches.append((o_, old, new, what))
        struct.pack_into('<I', blk, o_, new)
    mg.count = dst.tag_count + n_new
    mg.model_patches = [('supplement vertex buffer bytes', 0, mg.model_supplement['vertices']),
                        ('supplement index buffer bytes', 0, mg.model_supplement['indices'])]
    mg.part_patch = part_patch
    return mg, walks, c
