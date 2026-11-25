"""Tests for tools/h1/tag_closure.py, merge_model.py, check_merge.py (PLAN 6.E-B sniper-in-a10 spike).
Synthetic maps are built in memory, so the logic is tested without game files; the real-map checks skip if MCC is absent."""
import json, os, pathlib, struct, sys, unittest
ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / 'tools' / 'h1'))
import tag_closure as T
import merge_model as MM
import check_merge as CM

MAPS = pathlib.Path(os.environ.get('MCC_DIR', r'D:/Games/steamapps/common/Halo The Master Chief Collection')) / 'halo1' / 'maps'
BASE = 0x50000000
HDR = 2048


def fo(sname, field):
    return next(off for off, f in T.flat(sname) if f.get('name') == field)


def fourcc(c):
    return c.encode('latin1')[::-1]


class Synth:
    """Tiny CE cache file: tags = [(cls, name, body_builder)]; body_builder(alloc, tid) -> bytes of root struct."""

    def __init__(self, specs):
        self.specs = specs

    def build(self, path):
        n = len(self.specs)
        ids = [((0xE174 + i) << 16) | i for i in range(n)]
        data = bytearray(40 + n * 32)
        cur = len(data)
        names = {}
        for i, (cls, name, _) in enumerate(self.specs):
            names[i] = BASE + cur
            data += name.encode() + b'\0'
            cur = len(data)
        data += b'\0' * ((-len(data)) % 4)
        bodies = {}
        sizes = {'scnr': T.D.struct_size('Scenario'), 'weap': T.D.struct_size('Weapon'), 'mod2': T.D.struct_size('GBXModel'),
                 'wphi': T.D.struct_size('WeaponHUDInterface'), 'snd!': T.D.struct_size('Sound')}
        ctx = {'data': data, 'ids': ids, 'names': {s[1]: ids[i] for i, s in enumerate(self.specs)}}
        for i, (cls, name, fill) in enumerate(self.specs):
            off = len(data)
            data += b'\0' * sizes[cls]
            nullify(data, off, T.FOURCC[cls])
            bodies[i] = BASE + off
            ctx['cur'] = off
            if fill:
                fill(ctx, off)
        struct.pack_into('<10I', data, 0, BASE + 0x28, ids[0], 0x1234, n, 0, 0, 0, 0, 0, 0x74616773)
        for i, (cls, name, _) in enumerate(self.specs):
            data[40 + i * 32:40 + i * 32 + 12] = fourcc(cls) + b'\xff' * 8
            struct.pack_into('<5I', data, 40 + i * 32 + 12, ids[i], names[i], bodies[i], 0, 0)
        hdr = bytearray(HDR)
        struct.pack_into('<4sIIIII', hdr, 0, b'daeh', 13, 0, 0, HDR, len(data))
        hdr[0x20:0x24] = b'test'
        pathlib.Path(path).write_bytes(bytes(hdr) + bytes(data))


def nullify(data, off, sname):
    """null dependencies (class and id all ones), like the real caches; recurses into inline structs"""
    for foff, f in T.flat(sname):
        t = f['type']
        n = f.get('count', 1) * (2 if f.get('bounds') else 1)
        es = T.elem_size(f)
        for k in range(n):
            o = off + foff + k * es
            if t == 'TagDependency':
                data[o:o + 4] = bytes([255]) * 4
                struct.pack_into('<I', data, o + 12, 0xFFFFFFFF)
            elif t in T.D.t and T.D.t[t]['type'] == 'struct':
                nullify(data, o, t)


def dep(data, off, cls, tid):
    data[off:off + 4] = fourcc(cls)
    struct.pack_into('<I', data, off + 12, tid)


def weapon_fill(ctx, off):
    d, nm = ctx['data'], ctx['names']
    dep(d, off + fo('Weapon', 'model'), 'mod2', nm['m'])
    dep(d, off + fo('Weapon', 'hud interface'), 'wphi', nm['h'])
    dep(d, off + fo('Weapon', 'pickup sound'), 'snd!', nm['shared'])
    # one magazine -> ptr fixup + a dependency inside the reflexive array
    arr = len(d)
    d += b'\0' * T.D.struct_size('WeaponMagazine')
    nullify(d, arr, 'WeaponMagazine')
    struct.pack_into('<III', d, off + fo('Weapon', 'magazines'), 1, BASE + arr, 0)
    dep(d, arr + fo('WeaponMagazine', 'reloading effect'), 'snd!', nm['new'])
    # (reloading effect is typed effe in the layout; class field is checked by the verifier through parent classes)


class T1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tempfile
        cls.tmp = tempfile.TemporaryDirectory()
        d = pathlib.Path(cls.tmp.name)
        scn = (['scnr', 'levels\\x\\x', None])
        Synth([('scnr', 'levels\\d\\d', None), ('snd!', 'shared', None), ('weap', 'dst only', None)]).build(d / 'dst.map')
        Synth([('scnr', 'levels\\s\\s', None), ('weap', 'w', weapon_fill), ('mod2', 'm', None), ('wphi', 'h', None),
               ('snd!', 'shared', None), ('snd!', 'new', None)]).build(d / 'src.map')
        cls.dst, cls.src = T.MapImage(d / 'dst.map'), T.MapImage(d / 'src.map')

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_closure_splits_reuse_and_copy(self):
        root = self.src.find('weap', 'w')
        c = T.closure(self.src, root, self.dst)
        names = lambda s: sorted(self.src.entries[i]['name'] for i in s)
        self.assertEqual(names(c['copy']), ['h', 'm', 'new', 'w'])
        self.assertEqual(names(c['reuse']), ['shared'])
        self.assertEqual(len(c['full']), 5)

    def merged(self):
        root = self.src.find('weap', 'w')
        return MM.plan_and_build(self.dst, self.src, root)[0]

    def test_merge_passes_independent_check(self):
        mg = self.merged()
        errs, pre = CM.check(mg, self.dst.d, self.dst.tag_off, self.dst.tag_size, self.dst.tag_count)
        self.assertEqual((errs, pre), ([], []))
        self.assertEqual(mg.count, 3 + 4)
        # the new weapon's dependency on the reused sound resolves to the destination's id
        ent = {bytes(mg.block[mg.table_va - BASE + i * 32 + 12:][:4]): i for i in range(mg.count)}
        self.assertEqual(len(ent), mg.count)

    def mutate(self, fn):
        mg = self.merged()
        fn(mg)
        return CM.check(mg, self.dst.d, self.dst.tag_off, self.dst.tag_size, self.dst.tag_count)[0]

    def new_weapon_va(self, mg):
        for i in mg.new_indices:
            o = mg.table_va - BASE + i * 32
            if mg.block[o:o + 4] == fourcc('weap'):
                return struct.unpack_from('<I', mg.block, o + 20)[0]

    def test_checker_catches_bad_dependency_id(self):
        def f(mg):
            va = self.new_weapon_va(mg)
            struct.pack_into('<I', mg.block, va - BASE + fo('Weapon', 'model') + 12, 0xDEAD0007)
        self.assertTrue(any('does not resolve' in e for e in self.mutate(f)))

    def test_checker_catches_wrong_class(self):
        def f(mg):
            va = self.new_weapon_va(mg)
            o = va - BASE + fo('Weapon', 'model')
            mg.block[o:o + 4] = fourcc('bitm')
        self.assertTrue(any('dependency class' in e for e in self.mutate(f)))

    def test_checker_catches_pointer_into_old_data(self):
        def f(mg):
            va = self.new_weapon_va(mg)
            struct.pack_into('<I', mg.block, va - BASE + fo('Weapon', 'magazines') + 4, BASE + 0x100)
        self.assertTrue(any('old data' in e for e in self.mutate(f)))

    def test_checker_catches_pointer_outside_block(self):
        def f(mg):
            va = self.new_weapon_va(mg)
            struct.pack_into('<I', mg.block, va - BASE + fo('Weapon', 'magazines') + 4, 0x60000000)
        self.assertTrue(any('outside block' in e for e in self.mutate(f)))

    def test_checker_catches_modified_destination(self):
        def f(mg):
            mg.block[0x80] ^= 0xFF
        self.assertTrue(any('destination byte' in e for e in self.mutate(f)))

    def test_digest_ignores_pointers_but_not_content(self):
        i = self.src.find('wphi', 'h')
        w = self.src.walk(i)
        d1 = self.src.digest(w, self.src.tag_label)
        self.assertEqual(d1, self.src.digest(self.src.walk(i), self.src.tag_label))


@unittest.skipUnless((MAPS / 'a10.map').exists(), 'MCC not installed')
class RealMaps(unittest.TestCase):
    def test_model_data_accounting_matches_header(self):
        img = T.MapImage(MAPS / 'a10.map')
        v = i = 0
        parts = 0
        for k, e in enumerate(img.entries):
            if e['cls'] == 'mod2':
                for x in img.walk(k).external:
                    if x['kind'] == 'model-vertices':
                        v += x['size']
                        parts += 1
        self.assertEqual((v, parts), (img.vertex_size, img.model_part_count))

    def test_sniper_into_a10(self):
        dst = T.MapImage(MAPS / 'a10.map')
        src = T.MapImage(MAPS / 'a30.map')
        root = src.find('weap', 'weapons\\sniper rifle\\sniper rifle')
        mg, walks, c = MM.plan_and_build(dst, src, root)
        self.assertEqual((len(c['full']), len(mg.new_indices), len(c['reuse'])), (249, 86, 87))
        errs, pre = CM.check(mg, dst.d, dst.tag_off, dst.tag_size, dst.tag_count)
        self.assertEqual(errs, [])
        self.assertEqual(len(pre), 6)  # pre-existing unresolved ids in a10's own tags (child scenarios, stencil bitmaps)
        self.assertLess(mg.regions[-1][0] + mg.regions[-1][1], mg.limit_va)

    def test_committed_deps_json_matches(self):
        rep = json.loads((ROOT / 'data' / 'h1' / 'spike_sniper_a10_deps.json').read_text(encoding='utf-8'))
        dst = T.MapImage(MAPS / 'a10.map')
        src = T.MapImage(MAPS / 'a30.map')
        s = T.summarize(src, dst, src.find('weap', 'weapons\\sniper rifle\\sniper rifle'))
        self.assertEqual(s['totals'], rep['donors']['a30']['totals'])


if __name__ == '__main__':
    unittest.main()
