"""Gate reach-effect-commands (8.REACH.FX FX.R0; research docs/research/reach-effects.md sections 4-6): every HaloScript statement of a Reach cell of the effect table
(mcc-ap/HaloAP_DLL/hooks/effect_table.h) and the line a Reach timed skull posts (kReachSkullLine in hooks/skull_live_logic.h) must be real, non-stub, correctly typed
script of haloreach.dll's own script table, in the one allowed shape.
Usage: python -I check_effect_commands.py <effect_table.h> <haloreach.dll> [baseline.json] [--write]

Entry layout: the same as halo2 / halo3 / odst (tools/h2/check_effect_commands.py Image.entries: +0 u16 return type, +8 name*, +0x10 flags, +0x20 evaluate, +0x38 argument
count, +0x3A argument types); Reach's type ids differ per game, so unit / object / object_list are DERIVED from the table exactly like the DeathLink gate does
(`unit` returns the unit type, `list_get` the object type and takes (object_list, short), `players` returns the object_list type) and the skull enum type is the first
argument type of `skull_enable`.
Rules:
 - A Reach cell is one or more statements joined by `|` (posted one after the other, e.g. Shields Down: the shield and the stun). Every statement must be exactly
   (if (not (game_is_cooperative)) <call>): a co-op game does nothing (QUESTIONS #38 c; the item is consumed silently). `begin` is accepted INSIDE the call, `set` never.
 - Every function: exactly one entry, not the no-op stub evaluator, flags 0 except the special forms `if` `begin` `unit` (flags 2); argument count and types match; the deny
   list of the CE gate (unit_kill, damage_, ai_, cheat_*...). A one-shot has no undo, a timed cell has an undo and a group.
 - Skull cells `skull:<name>` / `skull:<name>:off` (a timed skull, group skull_<name>, ms > 0, undo = apply + ':off'): <name> is a row of kReachTimedSkulls in skull_live_logic.h
   {name, engine id, hs identifier}; the identifier must be in the engine's 41-entry skull name table at the position = the engine id and the id must equal
   data/reach/skulls.json; the posted line (kReachSkullLine with the identifier and true / false) type-checks as (skull_enable <skull> <bool>) inside the same guard.
The baseline pins every resolved entry and the skull table so a build change shows up."""
import importlib.util, json, pathlib, re, struct, sys

_H2 = pathlib.Path(__file__).parents[1] / 'h2' / 'check_effect_commands.py'
_spec = importlib.util.spec_from_file_location('h2_check_effect_commands', _H2)
h2 = importlib.util.module_from_spec(_spec)
sys.modules['h2_check_effect_commands'] = h2
_spec.loader.exec_module(h2)
h1 = h2.h1

T_VOID, T_BOOL, T_REAL, T_SHORT = 4, 5, 6, 7
SPECIAL = {'if', 'begin', 'unit'}          # flags 2 (special forms); every other function has flags 0
SKULL_COUNT = 41                           # engine skull ids 0..40 (skull_enable refuses id >= 0x29)
SKULL_ROW = re.compile(r'\{\s*"([a-z_]+)",\s*(\d+),\s*"([a-z_]+)"\s*\}')
SKULL_LINE = re.compile(r'kReachSkullLine\s*=\s*"([^"]*)";')
GUARD = ['not', ['game_is_cooperative']]
SKULL_JSON_DEFAULT = pathlib.Path(__file__).parents[2] / 'data' / 'reach' / 'skulls.json'
NAMES = ('if', 'begin', 'unit', 'not', 'game_is_cooperative', 'list_get', 'players', 'skull_enable')


def skull_table(logic_text):
    """{name: (engine id, hs identifier)} from kReachTimedSkulls in hooks/skull_live_logic.h"""
    i = logic_text.find('kReachTimedSkulls[]')
    block = logic_text[i:] if i >= 0 else ''
    block = block[:block.index('};')] if '};' in block else block
    return {n: (int(e), s) for n, e, s in SKULL_ROW.findall(block)}


def skull_line(logic_text):
    m = SKULL_LINE.search(logic_text)
    return m.group(1) if m else None


class Types:
    """the per-game type ids derived from the script table (None-safe: errors are appended by derive)"""

    def __init__(self, ent, errors, label):
        self.ok = all(n in ent for n in NAMES)
        if not self.ok:
            return
        self.unit, self.obj, self.lst = ent['unit'].ret, ent['list_get'].ret, ent['players'].ret
        self.skull = ent['skull_enable'].types[0] if ent['skull_enable'].count == 2 else None
        if len({self.unit, self.obj, self.lst}) != 3:
            errors.append(f'{label}: unit / object / object-list types are not three distinct ids')
        if ent['list_get'].types != [self.lst, T_SHORT] or ent['players'].count != 0:
            errors.append(f"{label}: 'list_get' / 'players' do not have the expected (object_list, short) / () signatures")
        if ent['not'].types != [T_BOOL] or ent['not'].ret != T_BOOL or ent['game_is_cooperative'].count != 0 or ent['game_is_cooperative'].ret != T_BOOL:
            errors.append(f"{label}: 'not' / 'game_is_cooperative' signatures are not (bool) -> bool / () -> bool")
        if ent['skull_enable'].types[1:] != [T_BOOL] or ent['skull_enable'].count != 2 or self.skull in (None, T_BOOL, T_REAL, T_SHORT, self.unit, self.obj, self.lst):
            errors.append(f"{label}: 'skull_enable' is not (skull enum, bool)")


def resolve(img, cache, errors, label, name):
    if name not in cache:
        found = img.entries(name)
        cache[name] = found[0] if len(found) == 1 else None
        if len(found) != 1:
            errors.append(f"{label}: '{name}' has {len(found)} function entries in haloreach.dll's script table (need exactly 1)")
    return cache[name]


def type_check(node, img, t, cache, errors, label, skull_idents, want=None):
    """the node's type id (None = unknown); appends errors. skull_idents: names that are valid skull enum values (bare names)"""
    if isinstance(node, str):
        if re.fullmatch(r'-?\d+(\.\d+)?', node):
            if want in (T_REAL, T_SHORT):
                if want == T_SHORT and '.' in node:
                    errors.append(f'{label}: real {node} where a short is expected')
                return want
            if want is not None:
                errors.append(f'{label}: number {node} where type {want:#x} is expected')
            return T_REAL if '.' in node else T_SHORT
        if node in ('true', 'false'):
            if want not in (None, T_BOOL):
                errors.append(f'{label}: boolean {node} where type {want:#x} is expected')
            return T_BOOL
        if want is not None and want == getattr(t, 'skull', None) and node in skull_idents:
            return want
        errors.append(f"{label}: bare name '{node}'")
        return None
    if not node or not isinstance(node[0], str):
        errors.append(f'{label}: malformed form')
        return None
    head, args = node[0], node[1:]
    for bad in h1.DENY:
        if head.startswith(bad) or (bad.endswith('_') is False and head == bad):
            errors.append(f"{label}: '{head}' is on the deny list")
    if head == 'set':
        errors.append(f'{label}: (set ...) is not allowed in Reach cells (the cheat_* globals have no storage, research 4.2)')
        return T_VOID
    e = resolve(img, cache, errors, label, head)
    if e is None:
        for a in args:
            type_check(a, img, t, cache, errors, label, skull_idents)
        return None
    if e.stub:
        errors.append(f"{label}: '{head}' is the no-op stub evaluator")
    want_flags = 2 if head in SPECIAL else 0
    if e.flags != want_flags:
        errors.append(f"{label}: '{head}' has flags {e.flags}, expected {want_flags}")
    if head == 'if':
        if len(args) not in (2, 3):
            errors.append(f'{label}: (if ...) takes 2 or 3 arguments, got {len(args)}')
            return None
        cond = type_check(args[0], img, t, cache, errors, label, skull_idents, T_BOOL)
        if cond not in (None, T_BOOL):
            errors.append(f'{label}: the condition of (if ...) is type {cond:#x}, expected boolean')
        kinds = [type_check(a, img, t, cache, errors, label, skull_idents) for a in args[1:]]
        return kinds[0]
    if head == 'begin':
        if not args:
            errors.append(f'{label}: (begin ...) needs at least one form')
        last = None
        for a in args:
            last = type_check(a, img, t, cache, errors, label, skull_idents)
        return last
    if head == 'unit':
        if len(args) != 1:
            errors.append(f'{label}: (unit x) takes 1 argument, got {len(args)}')
        for a in args:
            got = type_check(a, img, t, cache, errors, label, skull_idents)
            if got not in (None, t.obj, t.unit):
                errors.append(f'{label}: (unit ...) of type {got:#x}, expected an object')
        return t.unit
    if len(args) != e.count:
        errors.append(f'{label}: ({head} ...) takes {e.count} argument(s), got {len(args)}')
    for a, p in zip(args, e.types):
        got = type_check(a, img, t, cache, errors, label, skull_idents, p)
        if got is not None and got != p and not (p == t.obj and got == t.unit) and not (p == T_REAL and got == T_SHORT):
            errors.append(f'{label}: argument of ({head} ...) is type {got:#x}, expected {p:#x}')
    return e.ret


def check_statement(stmt, img, t, cache, errors, label, skull_idents):
    """one posted statement: it must be (if (not (game_is_cooperative)) <call>) and type-check"""
    try:
        tree = h1.parse_sexpr(stmt)
    except ValueError as e:
        errors.append(f'{label}: {e}')
        return
    if not (isinstance(tree, list) and len(tree) == 3 and tree[0] == 'if' and tree[1] == GUARD and isinstance(tree[2], list)):
        errors.append(f'{label}: a Reach statement must be exactly (if (not (game_is_cooperative)) (...)) (QUESTIONS #38 c), got: {stmt[:80]}')
        return
    type_check(tree, img, t, cache, errors, label, skull_idents)


def skull_name_table(img, skulls, errors):
    """the engine's skull name table: base RVA and the {identifier: index} it holds. Position of an identifier = engine id. -> (base rva | None, [identifier x 41])"""
    base = None
    for name, (eid, ident) in sorted(skulls.items()):
        hits = [img.rva_of(off) for rva in img.string_rvas(ident) for off in img.refs(rva)]
        hits = [h for h in hits if h is not None]
        if len(hits) != 1:
            errors.append(f"skull {name}: '{ident}' has {len(hits)} pointers in haloreach.dll (need exactly 1, the skull name table)")
            continue
        b = hits[0] - 8 * eid
        if base is None:
            base = b
        elif b != base:
            errors.append(f"skull {name}: '{ident}' is at index {(hits[0] - base) // 8} of the table, not its engine id {eid}")
    if base is None:
        return None, []
    idents = []
    for i in range(SKULL_COUNT):
        off = img.file_off(base + 8 * i)
        p = struct.unpack_from('<Q', img.dll, off)[0] - img.base if off is not None else None
        so = img.file_off(p) if p else None
        s = img.dll[so:so + 40].split(b'\0')[0].decode('ascii', 'replace') if so is not None else ''
        idents.append(s)
        if not s.startswith('skull_'):
            errors.append(f'skull name table entry {i} at {base + 8 * i:#x} is not a skull_ name ({s!r})')
    return base, idents


def check(rows, dll, skulls=None, line=None, json_skulls=None):
    """rows: parse_table() rows; only Reach cells are checked. skulls: skull_table(); line: kReachSkullLine; json_skulls: {lower name: engine id} of data/reach/skulls.json.
    `dll` = the bytes or an Image. -> (resolved {name: json}, errors)"""
    img = dll if isinstance(dll, h2.Image) else h2.Image(dll)
    cache, errors = {}, []
    ent = {}
    for n in NAMES:
        ent[n] = resolve(img, cache, errors, 'reach', n)
    ent = {k: v for k, v in ent.items() if v is not None}
    t = Types(ent, errors, 'reach')
    out = {}
    skull_idents = set()
    if skulls:
        base, idents = skull_name_table(img, skulls, errors)
        if base is not None:
            out['@skull_table'] = hex(base)
            sec = next((n for n, va, vs, _, _, _ in img.secs if va <= base < va + vs), '?')
            if not sec.startswith('.rdata') and not sec.startswith('.data'):
                errors.append(f'skull name table {base:#x} is in section {sec}')
        for name, (eid, ident) in sorted(skulls.items()):
            if not 0 <= eid < SKULL_COUNT:
                errors.append(f'skull {name}: engine id {eid} outside 0..{SKULL_COUNT - 1}')
            elif idents and idents[eid] != ident:
                errors.append(f"skull {name}: table entry {eid} is '{idents[eid]}', not '{ident}'")
            if json_skulls is not None:
                want = json_skulls.get(name.replace('_', ' '))
                if want != eid:
                    errors.append(f'skull {name}: engine id {eid} differs from data/reach/skulls.json ({want})')
            out['@skull_' + name] = eid
            skull_idents.add(ident)
        if len({e for e, _ in skulls.values()}) != len(skulls):
            errors.append('two Reach timed skulls share an engine id')
    if not t.ok:
        errors.append('reach: a script function the cells need is missing, types not derived')
        return {}, errors
    if line is not None:
        for state in ('true', 'false'):
            for name, (eid, ident) in sorted((skulls or {}).items()):
                text = line.replace('%s', ident, 1).replace('%s', state, 1)
                check_statement(text, img, t, cache, errors, f'skull line {name} {state}', skull_idents)
                if len(text) >= 200 or ';' in text:
                    errors.append(f"skull line {name}: too long or contains ';'")
        if line.count('%s') != 2 or 'skull_enable' not in line:
            errors.append('kReachSkullLine must be the guarded (skull_enable %s %s) with exactly two %s')
    elif skulls:
        errors.append('kReachSkullLine not found in skull_live_logic.h')
    for r in rows:
        if r.get('game') != 'reach':
            continue
        for label in ('apply', 'undo'):
            cmd = r[label]
            if cmd.startswith('native:'):
                errors.append(f"{r['id']} {label}: Reach native cells are not built")
            elif cmd.startswith('skull:'):
                if label == 'apply':
                    name = cmd[len('skull:'):]
                    if not skulls or name not in skulls:
                        errors.append(f"{r['id']} apply: skull '{name}' is not in kReachTimedSkulls of skull_live_logic.h")
                    if r['undo'] != cmd + ':off':
                        errors.append(f"{r['id']} undo: must be '{cmd}:off' (non-empty: the queue arms no timer without one), got '{r['undo']}'")
                    if r['ms'] <= 0 or r['group'] != 'skull_' + name:
                        errors.append(f"{r['id']}: a skull row is timed and its group is skull_<name>")
                elif not cmd.startswith('skull:' + r['apply'][len('skull:'):] + ':off'):
                    errors.append(f"{r['id']} undo: '{cmd}' does not undo '{r['apply']}'")
            elif cmd:
                for i, stmt in enumerate(cmd.split('|')):
                    check_statement(stmt.strip(), img, t, cache, errors, f"{r['id']} {label}{'' if i == 0 else ' #%d' % (i + 1)}", skull_idents)
        if (r['ms'] > 0) != bool(r['undo']):
            errors.append(f"{r['id']}: a timed effect needs an undo command and a one-shot must not have one")
        if r['ms'] > 0 and not r['group']:
            errors.append(f"{r['id']}: a timed effect needs an undo group")
        if ';' in r['apply'] + r['undo']:
            errors.append(f"{r['id']}: ';' cuts the console evaluator's line")
        if r['undo'] and '|' in r['undo']:
            errors.append(f"{r['id']}: an undo is one statement")
    resolved = {n: e.as_json() for n, e in sorted(cache.items()) if e is not None}
    resolved.update(out)
    return resolved, errors


def json_skull_ids(path):
    d = json.loads(pathlib.Path(path).read_text(encoding='utf-8'))
    return {s['name'].lower(): s['engine'] for s in d['skulls']}


def main(argv):
    flags = [a for a in argv if a.startswith('--')]
    args = [a for a in argv if not a.startswith('--')]
    table = pathlib.Path(args[0])
    dll_path = pathlib.Path(args[1])
    if not dll_path.exists():
        print('reach-effect-commands: SKIP (no haloreach.dll)')
        return 0
    text = table.read_text(encoding='utf-8')
    slots, cells, rows = h1.parse_slots(text), h1.parse_cells(text), h1.parse_table(text)
    rrows = [r for r in rows if r['game'] == 'reach']
    if len(rows) != len(cells):   # zero Reach cells is fine (FX.R0 ships the gate before the first cell); a cell without its slot is not
        print(f'reach-effect-commands: {len(cells)} cells but only {len(rows)} joined to a slot ({len(slots)} slots)')
        return 1
    skl = table.with_name('skull_live_logic.h')
    stext = skl.read_text(encoding='utf-8') if skl.exists() else ''
    resolved, errors = check(rows, dll_path.read_bytes(), skull_table(stext), skull_line(stext), json_skull_ids(SKULL_JSON_DEFAULT))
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
    nsk = sum(1 for r in rrows if r['apply'].startswith('skull:'))
    print(f'reach-effect-commands: {len(rrows)} Reach cells ({nsk} skull), {len(resolved)} entries checked, {len(errors)} problems')
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
