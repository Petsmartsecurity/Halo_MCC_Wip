"""Gate effect-commands: every HaloScript name used by the CE effect table (mcc-ap/HaloAP_DLL/hooks/effect_table.h) must exist
in halo1.dll's script table. A name counts as present when its NUL-terminated string is in the image AND an absolute pointer
to it (image base + RVA) is stored in the image (the function / global table entries are [type][name*]...; research
docs/research/item-effects.md 2.1). Also: a call head must be a function entry (a pointer to it is followed by pointers into
executable code), the target of `(set <name> ...)` must not be one.
Usage: python -I check_effect_commands.py <effect_table.h> <halo1.dll> [baseline.json] [--write]
Rows whose apply text is `native:<op>` (phase B) carry no HaloScript: the op must be one of kOpNames in the sibling
hooks/effect_native_logic.h and the row a one-shot. Rows `skull:<name>` (timed skulls, F2b) are checked against kSkulls of the sibling
hooks/skull_live_logic.h and the engine's `debug_ice_cream_flavor_status_<name>` global; the undo must be `skull:<name>:off`. The baseline pins the resolved name list so a build change that drops or turns a name shows up."""
import json, pathlib, re, struct, sys

LITERALS = {'true', 'false'}
# ADR-006: slot rows { id, "name", trap, durationMs, "group" } and cell rows { id, Game::Ce, "apply", "undo" }
SLOT = re.compile(r'\{\s*(\d+),\s*"([^"]*)",\s*(true|false),\s*(\d+),\s*"([^"]*)"\s*\}')
CELL = re.compile(r'\{\s*(\d+),\s*Game::(\w+),\s*"([^"]*)",\s*"([^"]*)"\s*\}')


def parse_slots(text):
    return [dict(id=int(a), name=b, trap=c == 'true', ms=int(d), group=e) for a, b, c, d, e in SLOT.findall(text)]


def parse_cells(text):
    return [dict(id=int(a), game=b.lower(), apply=c, undo=d) for a, b, c, d in CELL.findall(text)]


def parse_table(text):
    """one merged row per cell: the cell's own fields (game, apply, undo) plus its slot's (name, trap, ms, group); a cell whose
    slot is missing is left out (main() then sees fewer rows than cells)"""
    slots = {r['id']: r for r in parse_slots(text)}
    return [{**slots[c['id']], **c} for c in parse_cells(text) if c['id'] in slots]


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
# special forms whose script-table entry does not describe their syntax: unit = cast of one object, set = (set global value)
SPECIAL = {'unit': (T_UNIT, [T_OBJECT])}
FLOW = {'if', '>', '<', '>=', '<=', '='}


def parse_sexpr(text):
    """-> nested lists of atoms; raises ValueError on unbalanced parentheses or trailing text"""
    toks = re.findall(r'\(|\)|[^\s()]+', text)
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


def type_check(node, img, errors, label, want=None, allow=()):
    """returns the node's type id; appends errors for unknown functions, arity, argument types, denied names. `allow`: deny-list names
    that are permitted in this expression (the DeathLink line may call unit_kill; no effect row may)"""
    if isinstance(node, str):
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
        if head in allow:
            continue
        if head.startswith(bad) or (bad.endswith('_') is False and head == bad):
            errors.append(f"{label}: '{head}' is on the deny list")
    if head == 'set':
        if len(args) != 2 or not isinstance(args[0], str) or not args[0].startswith('cheat_') or args[1] not in ('true', 'false'):
            errors.append(f"{label}: only (set cheat_<flag> true|false) is allowed")
        return T_VOID
    if head in FLOW:   # `if` and the comparisons have no usable signature in the table (variadic / passthrough): checked by shape
        if img.kind(head) != 'function':
            errors.append(f"{label}: '{head}' is not a function in halo1.dll's script table")
        if head == 'if':
            if len(args) not in (2, 3):
                errors.append(f"{label}: (if ...) takes 2 or 3 arguments, got {len(args)}")
                return None
            cond = type_check(args[0], img, errors, label, T_BOOL, allow)
            if cond not in (None, T_BOOL):
                errors.append(f"{label}: the condition of (if ...) is type {cond:#x}, expected boolean")
            kinds = [type_check(a, img, errors, label, None, allow) for a in args[1:]]
            return kinds[0]
        if len(args) < 2:
            errors.append(f"{label}: ({head} ...) needs at least 2 arguments")
        for a in args:
            got = type_check(a, img, errors, label, T_REAL, allow)
            if got not in (None, T_REAL, T_SHORT):
                errors.append(f"{label}: argument of ({head} ...) is type {got:#x}, expected a number")
        return T_BOOL
    sig = SPECIAL.get(head) or img.entry(head)
    if sig is None:
        errors.append(f"{label}: '{head}' has no function entry in halo1.dll")
        for a in args:
            type_check(a, img, errors, label, None, allow)
        return None
    ret, params = sig
    if len(args) != len(params):
        errors.append(f"{label}: ({head} ...) takes {len(params)} argument(s), got {len(args)}")
    for a, p in zip(args, params):
        got = type_check(a, img, errors, label, p, allow)
        if got is not None and got != p and not (p == T_OBJECT and got == T_UNIT) and not (p == T_REAL and got == T_SHORT):
            errors.append(f"{label}: argument of ({head} ...) is type {got:#x}, expected {p:#x}")
    return ret


NATIVE_OP = re.compile(r'\{\s*"([a-z_]+)",\s*Op::(\w+)\s*\}')


def native_ops(logic_text):
    """op names declared in hooks/effect_native_logic.h (kOpNames)"""
    return {n for n, _ in NATIVE_OP.findall(logic_text)}


SKULL_ROW = re.compile(r'\{\s*"([a-z_]+)",\s*(\d+),\s*"([a-z_]+)"\s*\}')
SKULL_GLOBAL = 'debug_ice_cream_flavor_status_'


def skull_table(logic_text):
    """{name: (CE array index, engine global suffix)} from kSkulls in hooks/skull_live_logic.h"""
    block = logic_text[logic_text.index('kSkulls[]'):] if 'kSkulls[]' in logic_text else ''
    block = block[:block.index('};')] if '};' in block else block
    return {n: (int(i), s) for n, i, s in SKULL_ROW.findall(block)}


def check(rows, dll, ops=None, skulls=None):
    """ops: the set of native op names (None = the table must not use native rows). Only CE cells are checked against halo1.dll
    (a row without a 'game' key is CE); other games' cells are ignored until their own gate exists."""
    img = Image(dll)
    errors, resolved = [], {}
    for r in rows:
        if r.get('game', 'ce') != 'ce':
            continue
        if r['apply'].startswith('native:'):
            # phase B (ADR-005): no HaloScript text; the op must exist in the DLL's op table, be a one-shot with no undo
            op = r['apply'][len('native:'):]
            if ops is None or op not in ops:
                errors.append(f"{r['id']} apply: native op '{op}' is not in effect_native_logic.h kOpNames")
            if r['undo'] or r['ms'] or r['group']:
                errors.append(f"{r['id']}: a native row is a one-shot (no undo, no duration, no group)")
            continue
        if r['apply'].startswith('skull:') or r['undo'].startswith('skull:'):
            # ADR-006 6: a timed skull is a byte write, no HaloScript: the name must be in kSkulls, the undo its own ":off" (never
            # empty: the queue arms no timer without one), a timed one-group-per-skull slot, and the engine must have the global
            name = r['apply'][len('skull:'):]
            if skulls is None or name not in skulls:
                errors.append(f"{r['id']} apply: skull '{name}' is not in kSkulls of skull_live_logic.h")
            elif img.kind(SKULL_GLOBAL + skulls[name][1]) != 'global':
                errors.append(f"{r['id']} apply: '{SKULL_GLOBAL}{skulls[name][1]}' is not a global in halo1.dll")
            if r['undo'] != r['apply'] + ':off':
                errors.append(f"{r['id']} undo: must be '{r['apply']}:off' (non-empty, research finding 3), got '{r['undo']}'")
            if r['ms'] <= 0 or r['group'] != 'skull_' + name:
                errors.append(f"{r['id']}: a skull row is timed and its group is skull_<name>")
            continue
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


DEATHLINK_LINE = re.compile(r'kCeKillLine\s*=\s*"([^"]*)";')


def check_deathlink(logic_text, dll):
    """ADR-008: the one HaloScript line DeathLink posts (kCeKillLine in hooks/deathlink_logic.h). Every name must be a function of the live
    script table and the line must type-check; unit_kill is allowed here only, and only as the then-branch of an `if` whose condition
    reads the player's health, so a dead player / no unit does nothing (the line is self-checking). -> (resolved names, errors)"""
    m = DEATHLINK_LINE.search(logic_text)
    if not m:
        return {}, ['deathlink: kCeKillLine not found in deathlink_logic.h']
    line = m.group(1)
    img = Image(dll)
    errors, resolved = [], {}
    heads, _, others = tokens(line)
    for name in sorted(heads | others):
        if re.fullmatch(r'-?\d+(\.\d+)?', name):
            continue   # a number literal
        resolved[name] = img.kind(name)
        if resolved[name] != 'function' and not re.fullmatch(r'\d+', name):
            errors.append(f"deathlink: '{name}' is not a function in halo1.dll's script table ({resolved[name]})")
    try:
        tree = parse_sexpr(line)
    except ValueError as e:
        return resolved, errors + [f'deathlink: {e}']
    type_check(tree, img, errors, 'deathlink', allow=('unit_kill',))
    ok = (isinstance(tree, list) and tree[0] == 'if' and len(tree) == 3 and isinstance(tree[2], list) and tree[2][0] == 'unit_kill'
          and isinstance(tree[1], list) and tree[1][0] == '>' and 'unit_get_health' in line.split('unit_kill')[0]
          and line.count('unit_kill') == 1)
    if not ok:
        errors.append('deathlink: the line must be (if (> (unit_get_health ...) 0) (unit_kill ...)): unit_kill only behind a health check')
    return resolved, errors


def main(argv):
    flags = [a for a in argv if a.startswith('--')]
    args = [a for a in argv if not a.startswith('--')]
    text = pathlib.Path(args[0]).read_text(encoding='utf-8')
    slots, cells, rows = parse_slots(text), parse_cells(text), parse_table(text)
    declared = len(re.findall(r'^\s*\{\s*\d{5},', text, re.M))
    if not rows or declared != len(slots) + len(cells) or len(rows) != len(cells):
        print(f'effect-commands: parsed {len(slots)} slots + {len(cells)} cells ({len(rows)} joined) but the table has {declared} rows')
        return 1
    logic = pathlib.Path(args[0]).with_name('effect_native_logic.h')
    ops = native_ops(logic.read_text(encoding='utf-8')) if logic.exists() else None
    skl = pathlib.Path(args[0]).with_name('skull_live_logic.h')
    skulls = skull_table(skl.read_text(encoding='utf-8')) if skl.exists() else None
    resolved, errors = check(rows, pathlib.Path(args[1]).read_bytes(), ops, skulls)
    dll = pathlib.Path(args[1]).read_bytes()
    dlogic = pathlib.Path(args[0]).with_name('deathlink_logic.h')
    if dlogic.exists():
        dres, derr = check_deathlink(dlogic.read_text(encoding='utf-8'), dll)
        resolved.update(dres)
        errors += derr
    else:
        errors.append('deathlink_logic.h not found next to the effect table')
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
    natives = sum(1 for r in rows if r['apply'].startswith('native:'))
    nsk = sum(1 for r in rows if r['apply'].startswith('skull:') and r.get('game', 'ce') == 'ce')
    print(f'effect-commands: {len(rows)} cells ({natives} native, {nsk} skull) + the DeathLink line, {len(resolved)} script names checked, {len(errors)} problems')
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
