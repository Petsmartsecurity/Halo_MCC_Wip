"""Compute Halo CE tag struct field offsets from Invader JSON definitions (defs/)."""
import json, pathlib

PRIM = {'int8': 1, 'uint8': 1, 'int16': 2, 'uint16': 2, 'int32': 4, 'uint32': 4, 'float': 4,
        'Angle': 4, 'Fraction': 4, 'Index': 2, 'TagString': 32, 'TagReflexive': 12,
        'TagDependency': 16, 'TagDataOffset': 20, 'TagID': 4, 'Pointer': 4, 'TagFourCC': 4,
        'Point2D': 8, 'Point3D': 12, 'Point2DInt': 4, 'Vector2D': 8, 'Vector3D': 12,
        'Euler2D': 8, 'Euler3D': 12, 'Quaternion': 16, 'Plane2D': 12, 'Plane3D': 16,
        'ColorRGB': 12, 'ColorARGB': 16, 'ColorARGBInt': 4, 'Rectangle2D': 8, 'Matrix': 36,
        'ScenarioScriptNodeValue': 4}

class Defs:
    def __init__(self):
        self.t = {}
        for p in sorted((pathlib.Path(__file__).parent / 'defs').glob('*.json')):
            for x in json.loads(p.read_text(encoding='utf-8')):
                self.t[x['name']] = x

    def size_of_type(self, f):
        t = f['type']
        if t == 'pad':
            return f['size']
        if t in PRIM:
            n = PRIM[t]
        else:
            d = self.t[t]
            if d['type'] == 'struct':
                n = self.struct_size(t)
            elif d['type'] == 'enum':
                n = d.get('width', 16) // 8 if 'width' in d else 2
            else:  # bitfield
                n = d['width'] // 8
        if f.get('bounds'):
            n *= 2
        return n * f.get('count', 1)

    def struct_size(self, name):
        d = self.t[name]
        base = self.struct_size(d['inherits']) if 'inherits' in d else 0
        return base + sum(self.size_of_type(f) for f in d['fields'])

    def offsets(self, name):
        d = self.t[name]
        off = self.struct_size(d['inherits']) if 'inherits' in d else 0
        out = {}
        for f in d['fields']:
            if 'name' in f:
                out[f['name']] = (off, f)
            off += self.size_of_type(f)
        return out

    def check(self):
        """Every struct with a declared size must match the computed size."""
        bad = [(k, v['size'], self.struct_size(k)) for k, v in self.t.items()
               if v['type'] == 'struct' and 'size' in v and v['size'] != self.struct_size(k)]
        return bad
