"""Halo CE tag dependency closure + memory-span model (read-only; opens maps `rb` only).

Walks a tag's full struct tree with the Invader layouts (tagdef.Defs) and records, per tag:
  spans    contiguous tag-data memory the tag owns (root struct, reflexive arrays, internal raw data)
  fixups   every 32-bit value that must change when the tag is moved/renumbered:
             ptr    reflexive / raw-data pointer (value = virtual address of one of the tag's own spans)
             dep    TagDependency (class fourcc + tag id)
             tagid  bare TagID field (self ids in bitmap data / sound permutations, predicted resources)
  external bytes that live outside tag data (bitmaps.map pixels, sound samples, model data region)
Used by merge_model.py (offline dry merge) and check_merge.py (independent verifier).

Usage: python -I tools/h1/tag_closure.py <maps_dir> --dst a10 --weapon "weapons\\sniper rifle\\sniper rifle"
           --donors a30,a50,b40,c40,d20 --out data/h1/spike_sniper_a10_deps.json
"""
import argparse, hashlib, json, pathlib, struct, sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from maplib import H1Map
from tagdef import Defs

D = Defs()
NONE_ID = 0xFFFFFFFF

# fourcc -> Invader struct name for every class that occurs in the ten campaign maps and has a layout in defs/
FOURCC = {
    'weap': 'Weapon', 'eqip': 'Equipment', 'proj': 'Projectile', 'bipd': 'Biped', 'vehi': 'Vehicle',
    'garb': 'Garbage', 'scen': 'Scenery', 'mod2': 'GBXModel', 'mode': 'Model', 'bitm': 'Bitmap',
    'snd!': 'Sound', 'effe': 'Effect', 'jpt!': 'DamageEffect', 'coll': 'ModelCollisionGeometry',
    'antr': 'ModelAnimations', 'senv': 'ShaderEnvironment', 'soso': 'ShaderModel',
    'schi': 'ShaderTransparentChicago', 'scex': 'ShaderTransparentChicagoExtended',
    'sotr': 'ShaderTransparentGeneric', 'sgla': 'ShaderTransparentGlass', 'smet': 'ShaderTransparentMeter',
    'spla': 'ShaderTransparentPlasma', 'swat': 'ShaderTransparentWater', 'lsnd': 'SoundLooping',
    'ssce': 'SoundScenery', 'foot': 'MaterialEffects', 'ligh': 'Light', 'glw!': 'Glow',
    'lens': 'LensFlare', 'mgs2': 'LightVolume', 'elec': 'Lightning', 'cont': 'Contrail',
    'part': 'Particle', 'pctl': 'ParticleSystem', 'phys': 'Physics', 'pphy': 'PointPhysics',
    'deca': 'Decal', 'grhi': 'GrenadeHUDInterface', 'unhi': 'UnitHUDInterface', 'hud#': 'HUDNumber',
    'hmt ': 'HUDMessageText', 'fog ': 'Fog', 'ustr': 'UnicodeStringList', 'str#': 'StringList',
    'font': 'Font', 'metr': 'Meter', 'trak': 'CameraTrack', 'tagc': 'TagCollection',
    'itmc': 'ItemCollection', 'wphi': 'WeaponHUDInterface', 'sky ': 'Sky', 'ctrl': 'DeviceControl',
    'mach': 'DeviceMachine', 'lifi': 'DeviceLightFixture', 'plac': 'Placeholder', 'wind': 'Wind',
    'rain': 'WeatherParticleSystem', 'snde': 'SoundEnvironment', 'udlg': 'Dialogue', 'actv': 'ActorVariant',
    'actr': 'Actor', 'flag': 'Flag', 'ant!': 'Antenna', 'colo': 'ColorTable', 'dobc': 'DetailObjectCollection',
    'DeLa': 'UIWidgetDefinition', 'devc': 'InputDeviceDefaults', 'hudg': 'HUDGlobals', 'matg': 'Globals',
    'mply': 'MultiplayerScenarioDescription', 'vcky': 'VirtualKeyboard', 'scnr': 'Scenario',
    'sbsp': 'ScenarioStructureBSP', 'obje': 'Object', 'item': 'Item', 'unit': 'Unit', 'devi': 'Device',
}
# reflexives whose (count, ptr) are not tag-data pointers in a cache file (model data region offsets)
CACHE_ONLY_REFLEXIVES = {('ModelGeometryPart', 'uncompressed vertices'), ('ModelGeometryPart', 'compressed vertices'),
                         ('ModelGeometryPart', 'triangles')}
VERTEX_SIZE = {4: 68, 5: 32}  # VertexType enum: 4 model uncompressed, 5 model compressed

# TagID fields that hold a small index, not a tag id, in the shipped caches (sound permutation `cache tag index` = 1)
NON_REF_TAGIDS = {'cache tag index'}

_flat_cache = {}


def flat(sname):
    """[(offset, field)] of a struct including inherited fields, in file order."""
    if sname in _flat_cache:
        return _flat_cache[sname]
    d = D.t[sname]
    out, off = [], 0
    if 'inherits' in d:
        out = list(flat(d['inherits']))
        off = D.struct_size(d['inherits'])
    for f in d['fields']:
        out.append((off, f))
        off += D.size_of_type(f)
    _flat_cache[sname] = out
    return out


def elem_size(f):
    return D.size_of_type({**f, 'count': 1, 'bounds': False})


class Span:
    __slots__ = ('kind', 'va', 'size', 'label')

    def __init__(self, kind, va, size, label):
        self.kind, self.va, self.size, self.label = kind, va, size, label

    def as_tuple(self):
        return (self.kind, self.va, self.size, self.label)


class TagWalk:
    def __init__(self, idx, cls, name):
        self.idx, self.cls, self.name = idx, cls, name
        self.spans = []     # Span
        self.fixups = []    # (kind, field_va, value, extra)  extra: dep class fourcc (dep) or span kind (ptr)
        self.external = []  # dict(kind, size, ...)
        self.warnings = []
        self.masked = []    # (va, length) map-specific cache fields excluded from content digests

    def struct_bytes(self):
        return sum(s.size for s in self.spans if s.kind in ('root', 'reflexive'))

    def raw_bytes(self):
        return sum(s.size for s in self.spans if s.kind == 'raw')

    def deps(self):
        return sorted({v & 0xFFFF for k, _, v, _ in self.fixups if k in ('dep', 'tagid') and v != NONE_ID})


class MapImage:
    """A CE cache file with the tag table parsed incl. parent classes, plus the cache header fields we need."""

    def __init__(self, path):
        self.path = pathlib.Path(path)
        self.m = H1Map(str(path))
        m = self.m
        self.d, self.base, self.tag_off, self.tag_size = m.d, m.base, m.tag_off, m.tag_size
        self.table_off = m.off(m.tag_array_ptr)
        (self.tag_array_ptr, self.scenario_id, self.random, self.tag_count, self.model_part_count,
         self.model_data_off, self.model_part_count2, self.vertex_size, self.model_data_size,
         _sig) = struct.unpack_from('<10I', self.d, self.tag_off)
        self.entries = []
        for i in range(self.tag_count):
            o = self.table_off + i * 32
            cls = self.d[o:o + 4][::-1].decode('latin1')
            p1 = self.d[o + 4:o + 8][::-1].decode('latin1')
            p2 = self.d[o + 8:o + 12][::-1].decode('latin1')
            tid, nptr, dptr, flag, extra = struct.unpack_from('<5I', self.d, o + 12)
            self.entries.append({'cls': cls, 'p1': p1, 'p2': p2, 'id': tid, 'name_ptr': nptr, 'ptr': dptr,
                                 'flag': flag, 'extra': extra, 'name': m.cstr(nptr)})
        self.by_key = {}
        for i, e in enumerate(self.entries):
            self.by_key.setdefault((e['cls'], e['name']), i)
        self.end_va = self.base + self.tag_size

    def va_ok(self, va, size=0):
        return self.base <= va and va + size <= self.end_va

    def fo(self, va):
        return va - self.base + self.tag_off

    def find(self, cls, name):
        return self.by_key.get((cls, name))

    def bsp_min_va(self):
        so = D.offsets('Scenario')
        sc = self.entries[self.scenario_id & 0xFFFF]
        cnt, ptr, _ = struct.unpack_from('<III', self.d, self.fo(sc['ptr']) + so['structure bsps'][0])
        es = D.struct_size('ScenarioBSP')
        vas = [struct.unpack_from('<I', self.d, self.fo(ptr) + i * es + 8)[0] for i in range(cnt)]
        return min(vas) if vas else self.base + 0x4000000  # no BSP: the engine's tag block limit (64 MiB)

    # ---- walking -------------------------------------------------------------------------
    def walk(self, idx):
        e = self.entries[idx]
        w = TagWalk(idx, e['cls'], e['name'])
        sname = FOURCC.get(e['cls'])
        if sname is None:
            w.warnings.append('no layout for class %r' % e['cls'])
            return w
        if not e['ptr']:
            w.warnings.append('null data pointer')
            return w
        if not self.va_ok(e['ptr'], D.struct_size(sname)):
            w.warnings.append('root struct outside tag data')
            return w
        w.spans.append(Span('root', e['ptr'], D.struct_size(sname), sname))
        self._struct(w, sname, e['ptr'], 0)
        return w

    def _struct(self, w, sname, va, depth):
        if depth > 12:
            w.warnings.append('depth limit at ' + sname)
            return
        o = self.fo(va)
        for off, f in flat(sname):
            t = f['type']
            if t == 'pad':
                continue
            n = f.get('count', 1) * (2 if f.get('bounds') else 1)
            es = elem_size(f)
            for k in range(n):
                fva, fo = va + off + k * es, o + off + k * es
                if t == 'TagDependency':
                    cls = self.d[fo:fo + 4][::-1].decode('latin1')
                    tid = struct.unpack_from('<I', self.d, fo + 12)[0]
                    if tid != NONE_ID:
                        w.fixups.append(('dep', fva + 12, tid, cls))
                elif t == 'TagID':
                    tid = struct.unpack_from('<I', self.d, fo)[0]
                    if tid != NONE_ID and tid != 0 and f.get('name') not in NON_REF_TAGIDS:
                        w.fixups.append(('tagid', fva, tid, f.get('name')))
                elif t == 'TagReflexive':
                    if (sname, f.get('name')) in CACHE_ONLY_REFLEXIVES:
                        continue
                    cnt, ptr, _ = struct.unpack_from('<III', self.d, fo)
                    if not cnt:
                        continue
                    sub = f['struct']
                    ses = D.struct_size(sub)
                    if cnt > 1000000 or not self.va_ok(ptr, cnt * ses):
                        w.warnings.append('bad reflexive %s.%s count=%d ptr=%#x' % (sname, f.get('name'), cnt, ptr))
                        continue
                    w.fixups.append(('ptr', fva + 4, ptr, 'reflexive'))
                    w.spans.append(Span('reflexive', ptr, cnt * ses, sub))
                    for i in range(cnt):
                        self._struct(w, sub, ptr + i * ses, depth + 1)
                elif t == 'TagDataOffset':
                    size, flags, foff, ptr, _x = struct.unpack_from('<5I', self.d, fo)
                    if not size or (not ptr and not flags & 1):
                        continue  # empty, or stripped by the cache builder (size kept, pointer 0)
                    if flags & 1:
                        w.external.append({'kind': 'raw-external', 'field': f.get('name'), 'size': size, 'offset': foff})
                    elif self.va_ok(ptr, size):
                        w.fixups.append(('ptr', fva + 12, ptr, 'raw'))
                        w.spans.append(Span('raw', ptr, size, f.get('name')))
                    else:
                        w.warnings.append('bad raw data %s.%s size=%d ptr=%#x' % (sname, f.get('name'), size, ptr))
                elif t in D.t and D.t[t]['type'] == 'struct':
                    self._struct(w, t, fva, depth + 1)
        # special externals
        if sname == 'BitmapData':
            flags, pix_off, pix_size = struct.unpack_from('<H', self.d, o + 14)[0], *struct.unpack_from('<II', self.d, o + 24)
            ext = bool(flags & 0x100)
            w.external.append({'kind': 'bitmap-pixels-external' if ext else 'bitmap-pixels-INTERNAL',
                               'size': pix_size, 'offset': pix_off})
        if sname == 'GBXModelGeometryPart':
            po = D.offsets('ModelGeometryPart')
            vtype = struct.unpack_from('<H', self.d, o + po['vertex type'][0])[0]
            vcount = struct.unpack_from('<I', self.d, o + po['vertex count'][0])[0]
            vofs = struct.unpack_from('<I', self.d, o + po['vertex offset'][0])[0]
            tcount = struct.unpack_from('<I', self.d, o + po['triangle count'][0])[0]
            tofs = struct.unpack_from('<I', self.d, o + po['triangle offset'][0])[0]
            for nm_ in ('vertex offset', 'triangle offset', 'triangle offset 2', 'vertex pointer'):
                w.masked.append((va + po[nm_][0], 4))
            w.external.append({'kind': 'model-vertices', 'size': vcount * VERTEX_SIZE.get(vtype, 0), 'offset': vofs,
                               'count': vcount, 'vertex_type': vtype})
            w.external.append({'kind': 'model-indices', 'size': (tcount + 2) * 2, 'offset': tofs, 'count': tcount + 2})

    def walk_all_called(self, idx, memo):
        if idx not in memo:
            memo[idx] = self.walk(idx)
        return memo[idx]

    def digest(self, w, other_names):
        """Content digest of a tag with ids replaced by (class, name) of the target and pointers zeroed."""
        h = hashlib.sha1()
        skip = {}
        for kind, fva, val, extra in w.fixups:
            if kind == 'dep':
                skip[fva - 12] = (16, ('D', extra, other_names(val)))
            elif kind == 'tagid':
                skip[fva] = (4, ('T', other_names(val)))
            else:
                skip[fva] = (4, ('P',))
        for mva, ml in w.masked:
            skip.setdefault(mva, (ml, ('M',)))
        for s in sorted(w.spans, key=lambda s: (s.kind != 'root', s.va)):
            buf = bytearray(self.d[self.fo(s.va):self.fo(s.va) + s.size])
            for fva, (ln, mark) in skip.items():
                if s.va <= fva < s.va + s.size:
                    buf[fva - s.va:fva - s.va + ln] = b'\0' * min(ln, s.size - (fva - s.va))
            h.update(bytes(buf))
        for fva in sorted(skip):
            h.update(repr(skip[fva][1]).encode())
        return h.hexdigest()[:16]

    def tag_label(self, tid):
        i = tid & 0xFFFF
        if i < len(self.entries) and self.entries[i]['id'] == tid:
            return (self.entries[i]['cls'], self.entries[i]['name'])
        return ('?', hex(tid))


# ---- closure ----------------------------------------------------------------------------
def closure(img, root, dst=None, walks=None):
    """Full closure of `root` in img, and (if dst given) the copy set: tags missing from dst by (class, name),
    traversed only through tags that must be copied. Returns dict."""
    walks = {} if walks is None else walks
    full, copy, reuse, order = set(), set(), {}, []
    stack = [root]
    while stack:
        i = stack.pop()
        if i in full:
            continue
        full.add(i)
        w = img.walk_all_called(i, walks)
        stack.extend(w.deps())
    if dst is None:
        return {'full': full, 'copy': full, 'reuse': {}}
    stack = [root]
    seen = set()
    while stack:
        i = stack.pop()
        if i in seen:
            continue
        seen.add(i)
        e = img.entries[i]
        j = dst.find(e['cls'], e['name'])
        if j is not None:
            reuse[i] = j
            continue
        copy.add(i)
        stack.extend(img.walk_all_called(i, walks).deps())
    return {'full': full, 'copy': copy, 'reuse': reuse}


def summarize(img, dst, root, walks=None):
    walks = {} if walks is None else walks
    c = closure(img, root, dst, walks)
    rows = []
    totals = {'tags': 0, 'struct': 0, 'raw': 0, 'bitmap_ext': 0, 'bitmap_internal': 0, 'bitmaps_internal': 0,
              'sound_samples_ext': 0, 'model_vertices': 0, 'model_indices': 0, 'warnings': 0}
    for i in sorted(c['full']):
        w = walks[i]
        e = img.entries[i]
        row = {'cls': e['cls'], 'name': e['name'], 'src_index': i}
        if i in c['reuse']:
            row['action'] = 'reuse'
            row['dst_index'] = c['reuse'][i]
            dw = dst.walk_all_called(c['reuse'][i], {})
            same = img.digest(w, lambda v: img.tag_label(v)) == dst.digest(dw, lambda v: dst.tag_label(v))
            row['content_equal_shallow'] = same
        elif i in c['copy']:
            ext = {}
            for x in w.external:
                ext[x['kind']] = ext.get(x['kind'], 0) + x['size']
            row.update({'action': 'copy', 'struct_bytes': w.struct_bytes(), 'raw_bytes': w.raw_bytes(),
                        'external': ext, 'spans': len(w.spans),
                        'refs': sorted(img.entries[d]['cls'] + ':' + img.entries[d]['name'] for d in w.deps())})
            totals['tags'] += 1
            totals['struct'] += w.struct_bytes()
            totals['raw'] += w.raw_bytes()
            totals['bitmap_ext'] += ext.get('bitmap-pixels-external', 0)
            totals['bitmap_internal'] += ext.get('bitmap-pixels-INTERNAL', 0)
            totals['sound_samples_ext'] += sum(x['size'] for x in w.external if x['kind'] == 'raw-external')
            totals['model_vertices'] += ext.get('model-vertices', 0)
            totals['model_indices'] += ext.get('model-indices', 0)
            if ext.get('bitmap-pixels-INTERNAL'):
                totals['bitmaps_internal'] += 1
            if w.warnings:
                row['warnings'] = w.warnings
                totals['warnings'] += len(w.warnings)
        else:
            row['action'] = 'unreached'
        rows.append(row)
    return {'rows': rows, 'totals': totals, 'full': len(c['full']), 'copy': len(c['copy']), 'reuse': len(c['reuse'])}


def build_report(maps_dir, dst_name, weapon, donors):
    maps_dir = pathlib.Path(maps_dir)
    dst = MapImage(maps_dir / (dst_name + '.map'))
    rep = {'dst': dst_name, 'weapon': weapon, 'dst_tags': dst.tag_count, 'dst_tag_data_bytes': dst.tag_size,
           'dst_base': hex(dst.base), 'dst_bsp_min_va': hex(dst.bsp_min_va()),
           'dst_free_bytes': dst.bsp_min_va() - dst.end_va, 'donors': {}}
    best = None
    for dn in donors:
        img = MapImage(maps_dir / (dn + '.map'))
        root = img.find('weap', weapon)
        if root is None:
            continue
        s = summarize(img, dst, root)
        t = s['totals']
        walks = {}
        cl = closure(img, root, dst, walks)
        dg = hashlib.sha1()
        for i in sorted(cl['copy'], key=lambda i: (img.entries[i]['cls'], img.entries[i]['name'])):
            e = img.entries[i]
            dg.update(repr((e['cls'], e['name'], img.digest(walks[i], img.tag_label))).encode())
            for x in walks[i].external:
                if x['kind'].startswith('model-'):
                    o = img.model_data_off + (0 if x['kind'] == 'model-vertices' else img.vertex_size) + x['offset']
                    dg.update(img.d[o:o + x['size']])
        rep['donors'][dn] = {'copy_set_digest': dg.hexdigest()[:16], 'map_bytes': len(img.d), 'full_closure': s['full'], 'copy': s['copy'], 'reuse': s['reuse'],
                             'reuse_content_differs': sum(1 for r in s['rows'] if r['action'] == 'reuse' and not r['content_equal_shallow']),
                             'totals': t, '_rows': s['rows']}
        score = (t['bitmaps_internal'], t['warnings'], t['tags'], t['struct'] + t['raw'] + t['model_vertices'] + t['model_indices'])
        if best is None or score < best[0]:
            best = (score, dn)
    rep['best_donor'] = best[1] if best else None
    dig = {v['copy_set_digest'] for v in rep['donors'].values()}
    rep['donors_identical'] = len(dig) == 1
    rep['chosen'] = {k: v for k, v in rep['donors'][best[1]].items() if k != '_rows'}
    rep['tags'] = rep['donors'][best[1]]['_rows']
    for dn in rep['donors']:
        del rep['donors'][dn]['_rows']
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('maps_dir')
    ap.add_argument('--dst', default='a10')
    ap.add_argument('--weapon', default='weapons\\sniper rifle\\sniper rifle')
    ap.add_argument('--donors', default='a30,a50,b40,c40,d20')
    ap.add_argument('--out')
    a = ap.parse_args(argv)
    rep = build_report(a.maps_dir, a.dst, a.weapon, a.donors.split(','))
    txt = json.dumps(rep, indent=1, sort_keys=True)
    if a.out:
        pathlib.Path(a.out).write_text(txt + '\n', encoding='utf-8')
    for dn, v in rep['donors'].items():
        print(dn, {k: v[k] for k in ('full_closure', 'copy', 'reuse', 'reuse_content_differs')}, v['totals'])
    print('best donor:', rep['best_donor'])


if __name__ == '__main__':
    main()
