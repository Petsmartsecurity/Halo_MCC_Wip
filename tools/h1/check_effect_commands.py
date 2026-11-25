"""Gate effect-commands: every HaloScript name used by the CE effect table (mcc-ap/HaloAP_DLL/hooks/effect_table.h) must exist
in halo1.dll's script table. A name counts as present when its NUL-terminated string is in the image AND an absolute pointer
to it (image base + RVA) is stored in the image (the function / global table entries are [type][name*]...; research
docs/research/item-effects.md 2.1). Also: a call head must be a function entry (a pointer to it is followed by pointers into
executable code), the target of `(set <name> ...)` must not be one.
Usage: python -I check_effect_commands.py <effect_table.h> <halo1.dll> [baseline.json] [--write]
The baseline pins the resolved name list so a build change that drops or turns a name shows up."""
import json, pathlib, re, struct, sys

LITERALS = {'true', 'false'}
S = r'"((?:[^"\\]|\\.)*)"'   # a C string literal body (escapes allowed: the 81101 command carries a quoted tag name)
ROW = re.compile(r'\{\s*(\d+),\s*' + S + r',\s*' + S + r',\s*' + S + r',\s*(\d+),\s*' + S + r',\s*(true|false)\s*\}')

# the only damage_object an effect may use: one tag, direct single-target damage, no area/knockback (checked in the maps)
DAMAGE_TAGS = {'weapons\\assault rifle\\bullet'}
DAMAGE_MAX = 10.0
MAP_NAMES = 'a10 a30 a50 b30 b40 c10 c20 c40 d20 d40'.split()


def unescape(s):
    return re.sub(r'\\(.)', lambda m: {'n': '\n', 't': '\t'}.get(m.group(1), m.group(1)), s)


def parse_table(text):
    rows = [dict(id=int(a), name=unescape(b), apply=unescape(c), undo=unescape(d), ms=int(e), group=unescape(f), trap=g == 'true')
            for a, b, c, d, e, f, g in ROW.findall(text)]
    return rows


def tokens(cmd):
    """(head names, set targets, other identifiers) of one HaloScript expression (quoted strings are data, not names)."""
    cmd = re.sub(r'"[^"]*"', '""', cmd)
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

    def entry(self, name):
        """(return type, [arg types]) of the function entry for name, from the script table: entry = [ret u16 ..][name*], count at
        +0x30 and the type list at +0x32 of the entry (QA item-effects-a: every evaluator reads them there)."""
        for rva in self.string_rvas(name):
            for off in self.refs(rva):
                b = off - 8
                if b < 0 or b + 0x40 > len(self.dll):
                    continue
                p1, p2 = struct.unpack_from('<QQ', self.dll, off + 8)
                if self.is_code(p1) and self.is_code(p2):
                    ret = struct.unpack_from('<H', self.dll, b)[0]
                    n = struct.unpack_from('<H', self.dll, b + 0x30)[0]
                    if n > 8:
                        continue
                    return ret, list(struct.unpack_from('<%dH' % n, self.dll, b + 0x32))
        return None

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


# Never allowed in an effect: lethal / disruptive / persistent (QA m5). Substring match on the function names.
DENY = ('unit_kill', 'damage_', 'game_revert', 'game_save', 'cheat_teleport', 'player_enable_input', 'player_camera', 'object_destroy',
        'ai_', 'cheat_all', 'cheat_spawn', 'cheat_active', 'cheat_jetpack', 'cheat_medusa', 'cheat_omnipotent', 'cheat_bottomless')
T_VOID, T_BOOL, T_REAL, T_SHORT, T_OBJLIST, T_OBJECT, T_UNIT = 4, 5, 6, 7, 0x17, 0x25, 0x26
T_PASSTHRU, T_TAG_DAMAGE = 3, 0x1a   # `begin` returns its last value; damage_object's first parameter is a damage tag reference
# special forms whose script-table entry does not describe their syntax: unit = cast of one object, set = (set global value)
SPECIAL = {'unit': (T_UNIT, [T_OBJECT])}


def parse_sexpr(text):
    """-> nested lists of atoms; raises ValueError on unbalanced parentheses or trailing text"""
    toks = re.findall(r'"[^"]*"|\(|\)|[^\s()"]+', text)
    pos = 0

    def one():
        nonlocal pos
        if pos >= len(toks):
            raise ValueError('unbalanced: missing )')
        t = toks[pos]
        pos += 1
        if t == ')':
            raise ValueError('unbalanced: extra )')
        if t != '(':
            return t
        out = []
        while True:
            if pos >= len(toks):
                raise ValueError('unbalanced: missing )')
            if toks[pos] == ')':
                pos += 1
                return out
            out.append(one())

    tree = one()
    if pos != len(toks):
        raise ValueError('trailing text after the expression')
    return tree


def type_check(node, img, errors, label, want=None):
    """returns the node's type id; appends errors for unknown functions, arity, argument types, denied names"""
    if isinstance(node, str):
        if node.startswith('"'):
            if want != T_TAG_DAMAGE or node[1:-1] not in DAMAGE_TAGS:
                errors.append(f"{label}: string {node} is not an allowed damage tag where type {want} is expected")
            return T_TAG_DAMAGE
        if re.fullmatch(r'-?\d+(\.\d+)?', node):
            got = T_REAL if '.' in node or want == T_REAL else T_SHORT
            if want in (T_REAL, T_SHORT) or want is None:
                return want if want in (T_REAL, T_SHORT) else got
            errors.append(f"{label}: number {node} where type {want:#x} is expected")
            return got
        if node in ('true', 'false'):
            if want not in (None, T_BOOL):
                errors.append(f"{label}: boolean {node} where type {want:#x} is expected")
            return T_BOOL
        errors.append(f"{label}: bare name '{node}'")
        return None
    if not node or not isinstance(node[0], str):
        errors.append(f"{label}: malformed form")
        return None
    head, args = node[0], node[1:]
    for bad in DENY:
        if head == 'damage_object':
            continue   # allowed only in the pinned form below
        if head.startswith(bad) or (bad.endswith('_') is False and head == bad):
            errors.append(f"{label}: '{head}' is on the deny list")
    if head == 'damage_object' and (len(args) != 2 or args[1] != ['list_get', ['players'], '0']):
        errors.append(f"{label}: damage_object must target (list_get (players) 0)")
    if head == 'begin':
        if not args:
            errors.append(f"{label}: empty (begin)")
        for a in args:
            type_check(a, img, errors, label)
        return T_PASSTHRU
    if head == 'set':
        if len(args) != 2 or not isinstance(args[0], str) or not args[0].startswith('cheat_') or args[1] not in ('true', 'false'):
            errors.append(f"{label}: only (set cheat_<flag> true|false) is allowed")
        return T_VOID
    sig = SPECIAL.get(head) or img.entry(head)
    if sig is None:
        errors.append(f"{label}: '{head}' has no function entry in halo1.dll")
        for a in args:
            type_check(a, img, errors, label)
        return None
    ret, params = sig
    if len(args) != len(params):
        errors.append(f"{label}: ({head} ...) takes {len(params)} argument(s), got {len(args)}")
    for a, p in zip(args, params):
        got = type_check(a, img, errors, label, p)
        if got is not None and got != p and not (p == T_OBJECT and got == T_UNIT) and not (p == T_REAL and got == T_SHORT):
            errors.append(f"{label}: argument of ({head} ...) is type {got:#x}, expected {p:#x}")
    return ret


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
        for label in ('apply', 'undo'):
            if r[label]:
                try:
                    type_check(parse_sexpr(r[label]), img, errors, f"{r['id']} {label}")
                except ValueError as e:
                    errors.append(f"{r['id']} {label}: {e}")
        if (r['ms'] > 0) != bool(r['undo']):
            errors.append(f"{r['id']}: a timed effect needs an undo command and a one-shot must not have one")
        if r['ms'] > 0 and not r['group']:
            errors.append(f"{r['id']}: a timed effect needs an undo group")
    return resolved, errors


def check_damage_tags(maps_dir, tags):
    """Every damage tag an effect uses must be a jpt! tag in all 10 campaign maps, direct single-target damage of at most
    DAMAGE_MAX (no radius, no area core, no stun, no side effect, no instantaneous acceleration). Maps are read only."""
    sys.path.insert(0, str(pathlib.Path(__file__).parent))
    from maplib import H1Map
    from tagdef import Defs
    offs = Defs().offsets('DamageEffect')
    errors = []

    def fl(m, base, name, n=1):
        return struct.unpack_from('<%df' % n, m.d, base + offs[name][0])

    for n in MAP_NAMES:
        p = pathlib.Path(maps_dir) / (n + '.map')
        if not p.exists():
            errors.append(f'damage tag check: {p} missing')
            continue
        m = H1Map(str(p))
        for t in sorted(tags):
            hit = [x for x in m.tags if x['cls'] == 'jpt!' and x['name'] == t]
            if len(hit) != 1:
                errors.append(f'{n}: damage tag {t!r} is not a jpt! tag (found {len(hit)})')
                continue
            b = m.off(hit[0]['ptr'])
            hi = fl(m, b, 'damage upper bound', 2)
            bad = []
            if not (0 < fl(m, b, 'damage lower bound')[0] <= DAMAGE_MAX and 0 < hi[0] <= DAMAGE_MAX and 0 < hi[1] <= DAMAGE_MAX):
                bad.append('damage')
            if any(fl(m, b, 'radius', 2)) or fl(m, b, 'damage aoe core radius')[0] or fl(m, b, 'damage stun')[0]:
                bad.append('radius/aoe/stun')
            if any(fl(m, b, 'damage instantaneous acceleration', 3)):
                bad.append('acceleration')
            if struct.unpack_from('<H', m.d, b + offs['damage side effect'][0])[0]:
                bad.append('side effect')
            if bad:
                errors.append(f'{n}: damage tag {t!r} no longer small and single-target ({", ".join(bad)})')
    return errors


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
    used = set(re.findall(r'\(\s*damage_object\s+"([^"]*)"', ' '.join(r['apply'] + ' ' + r['undo'] for r in rows)))
    if used:
        errors += check_damage_tags(pathlib.Path(args[1]).parent / 'maps', used)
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
