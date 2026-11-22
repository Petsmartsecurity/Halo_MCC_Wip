"""Gate: resolve the Halo 2 observe hooks' signatures, RIP-relative anchors and call-site facts offline, exactly as
hooks/h2_observe.cpp does at runtime.
Usage: python -I h2_symbols.py <h2_observe.cpp> <halo2.dll> [baseline.json] [--write]
Reads the patterns, RipLoad and offset constants from the C++ source, so the gate and the DLL cannot drift apart.
Fails if a signature isn't unique, an expected opcode isn't where the C++ says, an anchor isn't in .data/.bss, the
unit_die -> actor_died call (kill discriminator) or the game_start_for_map -> game_start call (load discriminator)
isn't where the C++ says, game_start doesn't have the expected number of direct callers, or the results differ
from the baseline (data/halo2/h2_symbols.json)."""
import json, pathlib, re, struct, sys
sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / 'shared'))
import sigscan

FUNCS = {'GameStart': 'kGameStartPattern', 'StartForMap': 'kStartForMapPattern', 'Complete': 'kCompletePattern',
         'Title': 'kTitlePattern', 'Shell': 'kShellPattern', 'Died': 'kDiedPattern', 'UnitDie': 'kUnitDiePattern',
         'Cache': 'kCachePattern', 'Difficulty': 'kDifficultyPattern'}
SIZES = ('kUnitDieCallOffset', 'kUnitDieKillRetOffset', 'kStartCallOffset', 'kStartRetOffset', 'kGameStartCallSites')
IMAGE_SCN_MEM_EXECUTE = 0x20000000

def parse_source(text):
    text = re.sub(r'"\s*\n\s*"', '', text)
    pats = {name: ' '.join(m.split()) for name, m in re.findall(r'const char\* (k\w+Pattern)\s*=\s*"([^"]+)"', text)}
    loads = {}
    for name, off, b0, b1, b2 in re.findall(
            r'constexpr RipLoad (k\w+)\s*=\s*\{\s*(0x[0-9A-Fa-f]+),\s*\{\s*(0x[0-9A-Fa-f]+),\s*(0x[0-9A-Fa-f]+),\s*(0x[0-9A-Fa-f]+)\s*\}\s*\}', text):
        loads[name] = (int(off, 16), bytes(int(x, 16) for x in (b0, b1, b2)))
    sizes = {n: int(v, 0) for n, v in re.findall(r'constexpr size_t (k\w+)\s*=\s*(0x[0-9A-Fa-f]+|\d+)', text)}
    return pats, loads, sizes

def pe_sections(dll):
    pe = struct.unpack_from('<I', dll, 0x3C)[0]
    n, opt = struct.unpack_from('<H', dll, pe + 6)[0], struct.unpack_from('<H', dll, pe + 20)[0]
    for i in range(n):
        h = pe + 24 + opt + i * 40
        name = dll[h:h + 8].rstrip(b'\0').decode()
        vsize, va, rsize, raw = struct.unpack_from('<IIII', dll, h + 8)
        chars = struct.unpack_from('<I', dll, h + 36)[0]
        yield name, va, vsize, raw, rsize, chars

def resolve(dll, pats, loads, sizes):
    secs = list(pe_sections(dll))
    def off(rva):
        return next(raw + rva - va for _, va, vsize, raw, rsize, _c in secs if va <= rva < va + min(rsize, vsize))
    def section(rva):  # virtual sizes: globals often sit in the uninitialised tail past the raw data
        return next((n for n, va, vsize, *_ in secs if va <= rva < va + vsize), '?')
    errors, out, fn = [], {}, {}
    for key, pname in FUNCS.items():
        if pname not in pats:
            errors.append(f'{pname}: not found in source')
            continue
        hits = sigscan.scan(dll, pats[pname], limit=3)
        if len(hits) != 1:
            errors.append(f'{pname}: {len(hits)} matches')
        else:
            fn[key] = hits[0]
            out[pname] = hex(hits[0])
    for n in SIZES:
        if n not in sizes:
            errors.append(f'{n}: constant not found in source')
    def u32(rva):
        return struct.unpack_from('<I', dll, off(rva))[0]
    for lname, (offset, opcode) in loads.items():
        src = next((k for k in FUNCS if lname.endswith('From' + k)), None)
        if src is None:
            errors.append(f'{lname}: no From<Func> suffix')
            continue
        if src not in fn:
            continue
        o = off(fn[src] + offset)
        if dll[o:o + 3] != opcode:
            errors.append(f'{lname}: expected {opcode.hex()} at fn+{offset:#x}, found {dll[o:o+3].hex()}')
            continue
        target = fn[src] + offset + 7 + struct.unpack_from('<i', dll, o + 3)[0]
        out[lname] = hex(target)
        if not section(target).startswith('.data'):
            errors.append(f'{lname}: resolves outside .data ({section(target)})')

    def call_target(site_rva, label):
        o = off(site_rva)
        if dll[o] != 0xE8:
            errors.append(f'{label}: no E8 at {site_rva:#x} (found {dll[o]:02x})')
            return None
        return site_rva + 5 + struct.unpack_from('<i', dll, o + 1)[0]

    # M5: kill = actor_died called from inside unit_die
    if all(k in fn for k in ('UnitDie', 'Died')) and 'kUnitDieCallOffset' in sizes:
        site = fn['UnitDie'] + sizes['kUnitDieCallOffset']
        t = call_target(site, 'unit_die call')
        if t is not None and t != fn['Died']:
            errors.append(f'unit_die+{sizes["kUnitDieCallOffset"]:#x} calls {t:#x}, not actor_died {fn["Died"]:#x}')
        elif t is not None:
            out['killRet'] = hex(fn['UnitDie'] + sizes['kUnitDieKillRetOffset'])
            if sizes['kUnitDieKillRetOffset'] != sizes['kUnitDieCallOffset'] + 5:
                errors.append('kUnitDieKillRetOffset is not call offset + 5')
    # load = game_start called from game_start_for_map; reset = the other direct caller of game_start
    if all(k in fn for k in ('StartForMap', 'GameStart')) and 'kStartCallOffset' in sizes:
        site = fn['StartForMap'] + sizes['kStartCallOffset']
        t = call_target(site, 'game_start_for_map call')
        if t is not None and t != fn['GameStart']:
            errors.append(f'game_start_for_map+{sizes["kStartCallOffset"]:#x} calls {t:#x}, not game_start {fn["GameStart"]:#x}')
        elif t is not None:
            out['loadRet'] = hex(fn['StartForMap'] + sizes['kStartRetOffset'])
            if sizes['kStartRetOffset'] != sizes['kStartCallOffset'] + 5:
                errors.append('kStartRetOffset is not call offset + 5')
            callers = []
            for name, va, vsize, raw, rsize, chars in secs:
                if not chars & IMAGE_SCN_MEM_EXECUTE:
                    continue
                size = min(rsize, vsize)
                i = dll.find(b'\xe8', raw)
                while 0 <= i <= raw + size - 5:
                    if va + (i - raw) + 5 + struct.unpack_from('<i', dll, i + 1)[0] == fn['GameStart']:
                        callers.append(va + (i - raw))
                    i = dll.find(b'\xe8', i + 1)
            if len(callers) != sizes.get('kGameStartCallSites'):
                errors.append(f'game_start has {len(callers)} direct callers, source says {sizes.get("kGameStartCallSites")}')
            elif site not in callers:
                errors.append('game_start_for_map call site is not among the callers')
            else:
                others = [c for c in callers if c != site]
                out['resetRet'] = hex(others[0] + 5) if len(others) == 1 else None
                if len(others) != 1:
                    errors.append('cannot identify exactly one reset caller')
    return out, errors

def main(argv):
    src, dll_path = pathlib.Path(argv[0]), pathlib.Path(argv[1])
    base = pathlib.Path(argv[2]) if len(argv) > 2 and not argv[2].startswith('--') else None
    text = src.read_text(encoding='utf-8')
    pats, loads, sizes = parse_source(text)
    out, errors = resolve(dll_path.read_bytes(), pats, loads, sizes)
    declared = len(re.findall(r'constexpr RipLoad k\w+', text))
    if declared != len(loads):  # a RipLoad the regex misses must not be skipped silently
        errors.append(f'{declared} RipLoad declarations but {len(loads)} parsed')
    if base and '--write' in argv and not errors:
        base.write_bytes((json.dumps(out, indent=1) + '\n').encode('utf-8'))
    elif base and base.exists():
        old = json.loads(base.read_text(encoding='utf-8'))
        if old != out:
            errors.append(f'differs from baseline {base.name}: re-verify (MCC update or hook change), then --write')
    for e in errors:
        print('FAIL', e)
    print(f'{len(errors)} error(s); resolved {len(out)} symbols')
    return len(errors)

if __name__ == '__main__':
    sys.exit(1 if main(sys.argv[1:]) else 0)
