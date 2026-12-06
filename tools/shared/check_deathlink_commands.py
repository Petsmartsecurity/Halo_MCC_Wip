"""Gate deathlink-commands (ADR-008 DL5a): the HaloScript lines DeathLink posts to kill the player must be real, correctly typed script of
every game's own script table. The CE line (kCeKillLine) is the existing `effect-commands` check (tools/h1/check_effect_commands.py
check_deathlink); this gate runs it for Halo CE too and adds the shared line of Halo 2, Halo 3, ODST and Reach (kGenKillLine in
mcc-ap/HaloAP_DLL/hooks/deathlink_logic.h):

  (if (and (not (game_is_cooperative)) (> (unit_get_health (unit (list_get (players) 0))) 0)) (unit_kill (unit (list_get (players) 0))))

Per game (halo2 / halo3 / halo3odst / haloreach .dll): every name has exactly one function entry, is not the no-op stub evaluator, has the
expected flags (the special forms `if` `and` `>` `unit` carry flags 2, everything else 0), and the type ids (they differ per game) are DERIVED
from the table and cross-checked: `unit` returns the unit type U, `list_get` returns the object type O and takes (object list L, short),
`players` returns L, unit_get_health takes (U) and returns real, unit_kill takes (U) and returns void, `not` (bool) -> bool,
game_is_cooperative () -> bool. The line must type-check against them AND have exactly the fixed shape: unit_kill only as the then-branch
behind both the co-op test and the health check, so a dead player, no unit, or a co-op game does nothing (self-checking on the game thread).
The entry layout is the one of tools/h2/check_effect_commands.py (identical in the four games, docs/research/deathlink-all-games.md section 2).
Usage: python -I check_deathlink_commands.py <deathlink_logic.h> <mcc_install> [baseline.json] [--write]
The baseline pins every resolved entry (return type, flags, argument types) so a build change shows up."""
import importlib.util, json, pathlib, re, sys

_H2 = pathlib.Path(__file__).parents[1] / 'h2' / 'check_effect_commands.py'
_spec = importlib.util.spec_from_file_location('h2_check_effect_commands', _H2)
h2 = importlib.util.module_from_spec(_spec)
sys.modules['h2_check_effect_commands'] = h2
_spec.loader.exec_module(h2)
h1 = h2.h1

GEN_LINE = re.compile(r'kGenKillLine\s*=\s*"([^"]*)";')
T_VOID, T_BOOL, T_REAL, T_SHORT = 4, 5, 6, 7
MAX_LINE = 0x400   # the console evaluator takes at most this many characters (gen3_post_logic.h kLineMax)
GAMES = (('h2', 'halo2/halo2.dll'), ('h3', 'halo3/halo3.dll'), ('odst', 'halo3odst/halo3odst.dll'), ('reach', 'haloreach/haloreach.dll'))
NAMES = ('if', 'and', 'not', '>', 'game_is_cooperative', 'unit_get_health', 'unit', 'list_get', 'players', 'unit_kill')
SPECIAL = {'if', 'and', '>', 'unit'}   # flags 2: special forms (argument lists are shape-checked, not read from the table)
# the one shape the line must have (every other check is about types and names)
EXPECTED = ['if',
            ['and', ['not', ['game_is_cooperative']], ['>', ['unit_get_health', ['unit', ['list_get', ['players'], '0']]], '0']],
            ['unit_kill', ['unit', ['list_get', ['players'], '0']]]]


def resolve(img, errors, label):
    """name -> Entry for every name of the line; appends an error per name that is missing, ambiguous, a stub or has odd flags"""
    out = {}
    for name in NAMES:
        found = img.entries(name)
        if len(found) != 1:
            errors.append(f"{label}: '{name}' has {len(found)} function entries in the script table (need exactly 1)")
            continue
        e = found[0]
        if e.stub:
            errors.append(f"{label}: '{name}' is the no-op stub evaluator")
        want = 2 if name in SPECIAL else 0
        if e.flags != want:
            errors.append(f"{label}: '{name}' has flags {e.flags}, expected {want}")
        out[name] = e
    return out


def derive_types(ent, errors, label):
    """-> dict(U, O, L) type ids from the table, or None; appends an error for every inconsistency"""
    need = ('unit', 'list_get', 'players', 'unit_kill', 'unit_get_health', 'not', 'game_is_cooperative')
    if any(n not in ent for n in need):
        return None
    U, O, L = ent['unit'].ret, ent['list_get'].ret, ent['players'].ret
    if len({U, O, L}) != 3:
        errors.append(f"{label}: unit / object / object-list types are not three distinct ids ({U:#x}, {O:#x}, {L:#x})")

    def sig(name, ret, params):
        e = ent[name]
        if e.ret != ret or e.types != params or e.count != len(params):
            errors.append(f"{label}: '{name}' is ({e.ret:#x} <- {[hex(t) for t in e.types]}), expected ({ret:#x} <- {[hex(t) for t in params]})")

    sig('players', L, [])
    sig('list_get', O, [L, T_SHORT])
    sig('unit_get_health', T_REAL, [U])
    sig('unit_kill', T_VOID, [U])
    sig('not', T_BOOL, [T_BOOL])
    sig('game_is_cooperative', T_BOOL, [])
    return dict(U=U, O=O, L=L)


def type_check(node, ent, t, errors, label, want=None):
    """the type id of the node; special forms by their fixed rules, everything else by its table entry"""
    if isinstance(node, str):
        if re.fullmatch(r'-?\d+', node):
            return T_SHORT
        errors.append(f"{label}: bare name '{node}'")
        return None
    if not node or not isinstance(node[0], str):
        errors.append(f"{label}: malformed form")
        return None
    head, args = node[0], node[1:]
    if head == 'if':
        if len(args) not in (2, 3):
            errors.append(f"{label}: (if ...) takes 2 or 3 arguments, got {len(args)}")
            return None
        cond = type_check(args[0], ent, t, errors, label)
        if cond not in (None, T_BOOL):
            errors.append(f"{label}: the condition of (if ...) is type {cond:#x}, expected boolean")
        kinds = [type_check(a, ent, t, errors, label) for a in args[1:]]
        return kinds[0]
    if head == 'and':
        if len(args) < 2:
            errors.append(f"{label}: (and ...) needs at least 2 arguments")
        for a in args:
            got = type_check(a, ent, t, errors, label)
            if got not in (None, T_BOOL):
                errors.append(f"{label}: argument of (and ...) is type {got:#x}, expected boolean")
        return T_BOOL
    if head == '>':
        if len(args) != 2:
            errors.append(f"{label}: (> ...) takes 2 arguments, got {len(args)}")
        for a in args:
            got = type_check(a, ent, t, errors, label)
            if got not in (None, T_REAL, T_SHORT):
                errors.append(f"{label}: argument of (> ...) is type {got:#x}, expected a number")
        return T_BOOL
    if head == 'unit':
        if len(args) != 1:
            errors.append(f"{label}: (unit x) takes 1 argument, got {len(args)}")
        for a in args:
            got = type_check(a, ent, t, errors, label)
            if got not in (None, t['O'], t['U']):
                errors.append(f"{label}: (unit ...) of type {got:#x}, expected an object")
        return t['U']
    e = ent.get(head)
    if e is None:
        errors.append(f"{label}: '{head}' is not one of the names this gate resolves")
        return None
    if len(args) != e.count:
        errors.append(f"{label}: ({head} ...) takes {e.count} argument(s), got {len(args)}")
    for a, p in zip(args, e.types):
        got = type_check(a, ent, t, errors, label, p)
        if got is not None and got != p and not (p == t['O'] and got == t['U']) and not (p == T_REAL and got == T_SHORT):
            errors.append(f"{label}: argument of ({head} ...) is type {got:#x}, expected {p:#x}")
    return e.ret


def check_gen(logic_text, dll, game):
    """-> (resolved {name: entry json}, errors) for kGenKillLine against one game's script table. `dll` = the bytes, or an Image
    already built from them (the tests reuse it: the name lookups are the slow part)"""
    label = f'deathlink[{game}]'
    m = GEN_LINE.search(logic_text)
    if not m:
        return {}, [f'{label}: kGenKillLine not found in deathlink_logic.h']
    line = m.group(1)
    errors = []
    if len(line) >= MAX_LINE:
        errors.append(f'{label}: the line is {len(line)} characters, the console evaluator takes {MAX_LINE}')
    if ';' in line:
        errors.append(f"{label}: ';' would cut the console line")
    img = dll if isinstance(dll, h2.Image) else h2.Image(dll)
    if not hasattr(img, '_dl_entries'):
        img._dl_entries = {}
        img._dl_errors = []
        img._dl_entries.update(resolve(img, img._dl_errors, label))
    ent = img._dl_entries
    errors += img._dl_errors
    t = derive_types(ent, errors, label)
    try:
        tree = h1.parse_sexpr(line)
    except ValueError as e:
        return {n: e_.as_json() for n, e_ in ent.items()}, errors + [f'{label}: {e}']
    if t:
        type_check(tree, ent, t, errors, label)
    if tree != EXPECTED:
        errors.append(f'{label}: the line must be exactly (if (and (not (game_is_cooperative)) (> (unit_get_health ...) 0)) (unit_kill ...)): '
                      'unit_kill once, only behind the co-op test and the health check')
    if line.count('unit_kill') != 1 or line.count('unit_get_health') != 1 or line.count('game_is_cooperative') != 1:
        errors.append(f'{label}: unit_kill, unit_get_health and game_is_cooperative must each appear exactly once')
    return {n: e_.as_json() for n, e_ in sorted(ent.items())}, errors


def main(argv):
    flags = [a for a in argv if a.startswith('--')]
    args = [a for a in argv if not a.startswith('--')]
    logic = pathlib.Path(args[0])
    inst = pathlib.Path(args[1])
    if not inst.exists():
        print('deathlink-commands: SKIP (no MCC install)')
        return 0
    text = logic.read_text(encoding='utf-8')
    errors, resolved = [], {}
    ce_dll = inst / 'halo1' / 'halo1.dll'
    ce, ce_err = h1.check_deathlink(text, ce_dll.read_bytes())
    resolved['ce'] = ce
    errors += ce_err
    for game, rel in GAMES:
        res, err = check_gen(text, (inst / rel).read_bytes(), game)
        resolved[game] = res
        errors += err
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
    names = sum(len(v) for v in resolved.values())
    print(f'deathlink-commands: the CE line + the shared line in {len(GAMES)} games, {names} script entries checked, {len(errors)} problems')
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
