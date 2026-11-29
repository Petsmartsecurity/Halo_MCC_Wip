"""Gate h2-effect-commands: every HaloScript name used by an H2 cell of the effect table (mcc-ap/HaloAP_DLL/hooks/effect_table.h) must be
a real, non-stub function of halo2.dll's script table, called with the right arity and argument types (F3a; research
docs/research/h2-effects.md 2.1-2.5 and its QA phase8-h2-E0-qa.md m2).
Usage: python -I check_effect_commands.py <effect_table.h> <halo2.dll> [baseline.json] [--write]

H2 entry layout (V, 899/899 entries): +0x00 u16 return type, +0x08 name*, +0x10 u64 FLAGS (0 for plain functions, 1 for latent ones such as
sleep, 2 for the special forms begin / set / unit / cs_* ..., QA m2: never asserted to be 0), +0x18 parser, +0x20 evaluate, +0x38 u16 argument
count, +0x3A u16 argument types. An entry is located from the name string: the 8-aligned pointer to it whose neighbours +0x18 / +0x20 are code.
Rules: plain functions only (flags 0, not the no-op stub evaluator `mov ecx,edx; xor edx,edx; jmp`), except the special forms in SPECIAL
(begin, unit); no `set` (the H2 cheat_* globals have no engine storage, research 2.2); no native / skull cells yet (F3b); the deny list of
the CE gate. The baseline pins every resolved entry (return type, flags, argument types) so a build change shows up.
The row parser, s-expression parser and deny list are the CE gate's (tools/h1/check_effect_commands.py), reused through import."""
import importlib.util, json, pathlib, re, struct, sys

_H1 = pathlib.Path(__file__).parents[1] / 'h1' / 'check_effect_commands.py'
_spec = importlib.util.spec_from_file_location('h1_check_effect_commands', _H1)
h1 = importlib.util.module_from_spec(_spec)
sys.modules['h1_check_effect_commands'] = h1   # dataclass-free module, but keep the import cache honest
_spec.loader.exec_module(h1)

T_VOID, T_BOOL, T_REAL, T_SHORT, T_OBJLIST, T_OBJECT, T_UNIT = 4, 5, 6, 7, 0x1F, 0x32, 0x33
T_PASS = 3                       # `begin` / `set`: the type of the last form
SPECIAL = {'begin': 'seq', 'unit': 'cast'}   # flags-2 entries we accept, by syntax rule
STUB_PREFIX = bytes.fromhex('8BCA33D2E9')    # evaluate = 0x6f9e90: store a void result, do nothing (285 names share it)
MAX_ARGS = 8


class Entry:
    def __init__(self, name, ret, flags, count, types, stub):
        self.name, self.ret, self.flags, self.count, self.types, self.stub = name, ret, flags, count, types, stub

    def as_json(self):
        return dict(ret=self.ret, flags=self.flags, args=self.types, stub=self.stub)


class Image(h1.Image):
    def entries(self, name):
        """all function entries named `name`: (offset of the name pointer - 8) whose parser and evaluate pointers are code"""
        out = []
        d = self.dll
        for rva in self.string_rvas(name):
            for off in self.refs(rva):
                b = off - 8
                if b < 0 or b + 0x50 > len(d):
                    continue
                parser, evaluate = struct.unpack_from('<QQ', d, b + 0x18)
                if not (self.is_code(parser) and self.is_code(evaluate)):
                    continue
                count = struct.unpack_from('<H', d, b + 0x38)[0]
                if count > MAX_ARGS:
                    continue
                ev = evaluate - self.base
                o = self.file_off(ev)
                stub = o is not None and d[o:o + len(STUB_PREFIX)] == STUB_PREFIX
                out.append(Entry(name, struct.unpack_from('<H', d, b)[0], struct.unpack_from('<Q', d, b + 0x10)[0], count,
                                 list(struct.unpack_from('<%dH' % count, d, b + 0x3A)), stub))
        return out

    def file_off(self, rva):
        for _, va, vsize, raw, rawsize, _ in self.secs:
            if va <= rva < va + vsize and rva - va < rawsize:
                return raw + rva - va
        return None


def lookup(img, name, cache, errors, label):
    if name not in cache:
        found = img.entries(name)
        cache[name] = found[0] if len(found) == 1 else None
        if len(found) != 1:
            errors.append(f"{label}: '{name}' has {len(found)} function entries in halo2.dll's script table (need exactly 1)")
    return cache[name]


def type_check(node, img, cache, errors, label, want=None):
    """returns the node's type id (None when unknown); appends errors"""
    if isinstance(node, str):
        if re.fullmatch(r'-?\d+(\.\d+)?', node):
            if want in (T_REAL, T_SHORT):
                if want == T_SHORT and '.' in node:
                    errors.append(f"{label}: real {node} where a short is expected")
                return want
            if want is not None:
                errors.append(f"{label}: number {node} where type {want:#x} is expected")
            return T_REAL if '.' in node else T_SHORT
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
    for bad in h1.DENY:
        if head.startswith(bad) or (bad.endswith('_') is False and head == bad):
            errors.append(f"{label}: '{head}' is on the deny list")
    if head == 'set':
        errors.append(f"{label}: (set ...) is not allowed in H2 cells: the cheat_* globals have no engine storage (research 2.2)")
        return T_VOID
    e = lookup(img, head, cache, errors, label)
    if e is None:
        for a in args:
            type_check(a, img, cache, errors, label)
        return None
    if e.stub:
        errors.append(f"{label}: '{head}' is the no-op stub evaluator")
    kind = SPECIAL.get(head)
    if e.flags and not kind:
        errors.append(f"{label}: '{head}' has flags {e.flags} (latent / special form), only {sorted(SPECIAL)} are allowed")
    if kind == 'seq':
        if e.flags != 2 or not args:
            errors.append(f"{label}: (begin ...) needs flags 2 and at least one form")
        last = None
        for a in args:
            last = type_check(a, img, cache, errors, label)
        return last
    if kind == 'cast':   # (unit <object|unit>) -> unit
        if e.ret != T_UNIT or e.flags != 2 or len(args) != 1:
            errors.append(f"{label}: (unit x) is the one-argument cast to type {T_UNIT:#x}")
        for a in args:
            got = type_check(a, img, cache, errors, label)
            if got not in (None, T_OBJECT, T_UNIT):
                errors.append(f"{label}: (unit ...) of type {got:#x}")
        return T_UNIT
    if len(args) != e.count:
        errors.append(f"{label}: ({head} ...) takes {e.count} argument(s), got {len(args)}")
    for a, p in zip(args, e.types):
        got = type_check(a, img, cache, errors, label, p)
        if got is not None and got != p and not (p == T_OBJECT and got == T_UNIT) and not (p == T_REAL and got == T_SHORT):
            errors.append(f"{label}: argument of ({head} ...) is type {got:#x}, expected {p:#x}")
    return e.ret


def heads(node, out):
    if isinstance(node, list) and node and isinstance(node[0], str):
        out.add(node[0])
        for a in node[1:]:
            heads(a, out)
    return out


def check(rows, dll):
    """rows: parse_table() rows; only H2 cells are checked. -> (resolved {name: json}, errors)"""
    img = Image(dll)
    cache, errors = {}, []
    for r in rows:
        if r.get('game') != 'h2':
            continue
        for label in ('apply', 'undo'):
            cmd = r[label]
            if cmd.startswith(('native:', 'skull:')):
                errors.append(f"{r['id']} {label}: H2 native / skull cells are not built yet (F3b)")
            elif cmd:
                try:
                    tree = h1.parse_sexpr(cmd)
                except ValueError as e:
                    errors.append(f"{r['id']} {label}: {e}")
                    continue
                type_check(tree, img, cache, errors, f"{r['id']} {label}")
        if (r['ms'] > 0) != bool(r['undo']):
            errors.append(f"{r['id']}: a timed effect needs an undo command and a one-shot must not have one")
        if r['ms'] > 0 and not r['group']:
            errors.append(f"{r['id']}: a timed effect needs an undo group")
        if ';' in r['apply'] + r['undo']:
            errors.append(f"{r['id']}: ';' cuts the console evaluator's line")
    resolved = {n: e.as_json() for n, e in sorted(cache.items()) if e is not None}
    return resolved, errors


def main(argv):
    flags = [a for a in argv if a.startswith('--')]
    args = [a for a in argv if not a.startswith('--')]
    text = pathlib.Path(args[0]).read_text(encoding='utf-8')
    slots, cells, rows = h1.parse_slots(text), h1.parse_cells(text), h1.parse_table(text)
    h2rows = [r for r in rows if r['game'] == 'h2']
    if not h2rows or len(rows) != len(cells):
        print(f'h2-effect-commands: no H2 cells parsed ({len(slots)} slots, {len(cells)} cells, {len(rows)} joined)')
        return 1
    resolved, errors = check(rows, pathlib.Path(args[1]).read_bytes())
    if len(args) > 2:
        base = pathlib.Path(args[2])
        if '--write' in flags:
            base.write_bytes((json.dumps(resolved, indent=1, sort_keys=True) + '\n').encode('utf-8'))
        else:
            want = json.loads(base.read_text(encoding='utf-8'))
            if want != resolved:
                errors.append('resolved entries differ from the baseline ' + str(base))
    for e in errors:
        print('FAIL', e)
    print(f'h2-effect-commands: {len(h2rows)} H2 cells, {len(resolved)} script entries checked, {len(errors)} problems')
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
