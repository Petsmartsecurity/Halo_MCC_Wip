"""Gate effect-commands: every HaloScript name used by the CE effect table (mcc-ap/HaloAP_DLL/hooks/effect_table.h) must exist
in halo1.dll's script table. A name counts as present when its NUL-terminated string is in the image AND an absolute pointer
to it (image base + RVA) is stored in the image (the function / global table entries are [type][name*]...; research
docs/research/item-effects.md 2.1). Also: a call head must be a function entry (a pointer to it is followed by pointers into
executable code), the target of `(set <name> ...)` must not be one.
Usage: python -I check_effect_commands.py <effect_table.h> <halo1.dll> [baseline.json] [--write]
The baseline pins the resolved name list so a build change that drops or turns a name shows up."""
import json, pathlib, re, struct, sys

LITERALS = {'true', 'false'}
ROW = re.compile(r'\{\s*(\d+),\s*"([^"]*)",\s*"([^"]*)",\s*"([^"]*)",\s*(\d+),\s*"([^"]*)",\s*(true|false)\s*\}')


def parse_table(text):
    rows = [dict(id=int(a), name=b, apply=c, undo=d, ms=int(e), group=f, trap=g == 'true') for a, b, c, d, e, f, g in ROW.findall(text)]
    return rows


def tokens(cmd):
    """(head names, set targets, other identifiers) of one HaloScript expression."""
    heads, sets, others = set(), set(), set()
    for m in re.finditer(r'\(\s*([A-Za-z_][A-Za-z0-9_]*)(?:\s+([A-Za-z_][A-Za-z0-9_]*))?', cmd):
        head, nxt = m.group(1), m.group(2)
        heads.add(head)
        if head == 'set' and nxt:
            sets.add(nxt)
    for name in re.findall(r'[A-Za-z_][A-Za-z0-9_]*', cmd):
        if name not in LITERALS and name not in heads and name not in sets:
            others.add(name)
    return heads, sets, others


class Image:
    def __init__(self, dll):
        self.dll = dll
        pe = struct.unpack_from('<I', dll, 0x3C)[0]
        n, opt = struct.unpack_from('<H', dll, pe + 6)[0], struct.unpack_from('<H', dll, pe + 20)[0]
        self.base = struct.unpack_from('<Q', dll, pe + 24 + 24)[0]
        self.secs = []
        for i in range(n):
            h = pe + 24 + opt + i * 40
            vsize, va, rawsize, raw = struct.unpack_from('<IIII', dll, h + 8)
            chars = struct.unpack_from('<I', dll, h + 36)[0]
            self.secs.append((dll[h:h + 8].rstrip(b'\0').decode(), va, vsize, raw, rawsize, chars))

    def rva_of(self, off):
        for _, va, vsize, raw, rawsize, _ in self.secs:
            if raw <= off < raw + rawsize:
                return va + off - raw
        return None

    def is_code(self, va):
        rva = va - self.base
        return any(c & 0x20000000 and v <= rva < v + vs for _, v, vs, _, _, c in self.secs)

    def string_rvas(self, name):
        pat = b'\0' + name.encode() + b'\0'
        out, pos = [], self.dll.find(pat)
        while pos >= 0:
            out.append(self.rva_of(pos + 1))
            pos = self.dll.find(pat, pos + 1)
        return [r for r in out if r is not None]

    def refs(self, rva):
        """file offsets of 8-byte absolute pointers to rva"""
        needle = struct.pack('<Q', self.base + rva)
        out, pos = [], self.dll.find(needle)
        while pos >= 0:
            if pos % 8 == 0:
                out.append(pos)
            pos = self.dll.find(needle, pos + 1)
        return out

    def kind(self, name):
        """'function' | 'global' | None"""
        found = None
        for rva in self.string_rvas(name):
            for off in self.refs(rva):
                if off + 24 <= len(self.dll):
                    p1, p2 = struct.unpack_from('<QQ', self.dll, off + 8)
                    if self.is_code(p1) and self.is_code(p2):
                        return 'function'
                found = 'global'
        return found


def check(rows, dll):
    img = Image(dll)
    errors, resolved = [], {}
    for r in rows:
        for label in ('apply', 'undo'):
            cmd = r[label]
            if not cmd:
                continue
            heads, sets, others = tokens(cmd)
            for name in sorted(heads | sets | others):
                if name not in resolved:
                    resolved[name] = img.kind(name)
            for name in sorted(heads):
                if resolved[name] != 'function':
                    errors.append(f"{r['id']} {label}: '{name}' is not a function in halo1.dll's script table ({resolved[name]})")
            for name in sorted(sets):
                if resolved[name] is None:
                    errors.append(f"{r['id']} {label}: global '{name}' not found in halo1.dll")
                elif resolved[name] == 'function':
                    errors.append(f"{r['id']} {label}: (set {name} ...) targets a function")
            for name in sorted(others):
                if resolved[name] is None and not re.fullmatch(r'\d+', name):
                    errors.append(f"{r['id']} {label}: '{name}' not found in halo1.dll")
        if (r['ms'] > 0) != bool(r['undo']):
            errors.append(f"{r['id']}: a timed effect needs an undo command and a one-shot must not have one")
        if r['ms'] > 0 and not r['group']:
            errors.append(f"{r['id']}: a timed effect needs an undo group")
    return resolved, errors


def main(argv):
    flags = [a for a in argv if a.startswith('--')]
    args = [a for a in argv if not a.startswith('--')]
    text = pathlib.Path(args[0]).read_text(encoding='utf-8')
    rows = parse_table(text)
    declared = len(re.findall(r'^\s*\{\s*\d{5},', text, re.M))
    if not rows or declared != len(rows):
        print(f'effect-commands: parsed {len(rows)} rows but the table has {declared}')
        return 1
    resolved, errors = check(rows, pathlib.Path(args[1]).read_bytes())
    if len(args) > 2:
        base = pathlib.Path(args[2])
        if '--write' in flags:
            base.write_bytes((json.dumps(resolved, indent=1, sort_keys=True) + '\n').encode('utf-8'))
        else:
            want = json.loads(base.read_text(encoding='utf-8'))
            if want != resolved:
                errors.append('resolved names differ from the baseline ' + str(base))
    for e in errors:
        print('FAIL', e)
    print(f'effect-commands: {len(rows)} effects, {len(resolved)} script names checked, {len(errors)} problems')
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
