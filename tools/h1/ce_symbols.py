"""Gate: resolve the kill hook's signatures and RIP-relative globals offline, exactly as kill_hook.cpp does at runtime.
Usage: python -I ce_symbols.py <kill_hook.cpp> <halo1.dll> [baseline.json] [--write]
Reads the patterns and RipLoad constants from the C++ source, so the gate and the DLL cannot drift apart.
Fails if a signature isn't unique, an expected opcode isn't where the C++ says, the actor table resolved via
actor_died differs from the one actor_erase uses, a global isn't in .data, or results differ from the baseline."""
import json, pathlib, re, struct, sys
sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / 'shared'))
import sigscan

FUNCS = {'Died': 'kActorDiedPattern', 'Cnt': 'kAiCountPattern', 'Erase': 'kActorErasePattern',
         'Unit': 'kUnitDeathPattern'}  # Unit: swarm hook (PLAN 5.7)
ERASE_ACTORS = (0x14, bytes.fromhex('488b05'))  # independent cross-check: actor_erase's own load of the actor table

def parse_source(text):
    text = re.sub(r'"\s*\n\s*"', '', text)
    pats = {name: ' '.join(m.split()) for name, m in re.findall(r'const char\* (k\w+Pattern)\s*=\s*"([^"]+)"', text)}
    loads = {}
    for name, off, b0, b1, b2 in re.findall(
            r'constexpr RipLoad (k\w+)\s*=\s*\{\s*(0x[0-9A-Fa-f]+),\s*\{\s*(0x[0-9A-Fa-f]+),\s*(0x[0-9A-Fa-f]+),\s*(0x[0-9A-Fa-f]+)\s*\}\s*\}', text):
        loads[name] = (int(off, 16), bytes(int(x, 16) for x in (b0, b1, b2)))
    return pats, loads

def resolve(dll, pats, loads):
    secs = list(sigscan.sections(dll))
    def off(rva):
        return next(raw + rva - va for _, va, raw, size in secs if va <= rva < va + size)
    def section(rva):
        # virtual sizes: .data globals often sit in the uninitialised tail past the raw data
        pe = struct.unpack_from('<I', dll, 0x3C)[0]
        n, opt = struct.unpack_from('<H', dll, pe + 6)[0], struct.unpack_from('<H', dll, pe + 20)[0]
        for i in range(n):
            h = pe + 24 + opt + i * 40
            vsize, va = struct.unpack_from('<II', dll, h + 8)
            if va <= rva < va + vsize:
                return dll[h:h + 8].rstrip(b'\0').decode()
        return '?'
    errors, out = [], {}
    fn = {}
    for key, pname in FUNCS.items():
        hits = sigscan.scan(dll, pats[pname], limit=3)
        if len(hits) != 1:
            errors.append(f'{pname}: {len(hits)} matches')
        else:
            fn[key] = hits[0]
            out[pname] = hex(hits[0])
    def rip(func_rva, offset, opcode, label):
        o = off(func_rva + offset)
        if dll[o:o + 3] != opcode:
            errors.append(f'{label}: expected {opcode.hex()} at fn+{offset:#x}, found {dll[o:o+3].hex()}')
            return None
        return func_rva + offset + 7 + struct.unpack_from('<i', dll, o + 3)[0]
    for lname, (offset, opcode) in loads.items():
        src = next((k for k in FUNCS if lname.endswith('From' + k)), None)
        if src not in fn:
            continue
        target = rip(fn[src], offset, opcode, lname)
        if target is not None:
            out[lname] = hex(target)
            if not section(target).startswith('.data'):
                errors.append(f'{lname}: resolves outside .data ({section(target)})')
    if 'Erase' in fn and 'kActorsFromDied' in out:
        cross = rip(fn['Erase'], *ERASE_ACTORS, 'erase-actors cross-check')
        if cross is not None and hex(cross) != out['kActorsFromDied']:
            errors.append(f'actor table mismatch: died->{out["kActorsFromDied"]} erase->{hex(cross)}')
    # the swarm hook's globals must be the very ones actor_died uses (kill_hook.cpp checks the same at runtime)
    for lname in [n for n in out if 'From' in n and not n.endswith(('FromDied', 'FromCnt'))]:
        base = lname.split('From')[0] + 'FromDied'
        if base in out and out[base] != out[lname]:
            errors.append(f'{lname} {out[lname]} differs from {base} {out[base]}')
    return out, errors

def main(argv):
    src, dll_path = pathlib.Path(argv[0]), pathlib.Path(argv[1])
    base = pathlib.Path(argv[2]) if len(argv) > 2 and not argv[2].startswith('--') else None
    text = src.read_text(encoding='utf-8')
    pats, loads = parse_source(text)
    dll_bytes = dll_path.read_bytes()
    out, errors = resolve(dll_bytes, pats, loads)
    declared = len(re.findall(r'constexpr RipLoad k\w+', text))
    if declared != len(loads):  # QA m8: a RipLoad the regex misses must not be skipped silently
        errors.append(f'{declared} RipLoad declarations but {len(loads)} parsed')
    skipped = [n for n in loads if not any(n.endswith('From' + k) for k in FUNCS)]
    if skipped:
        errors.append(f'RipLoads without a From<Died|Cnt|Erase> suffix: {skipped}')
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
