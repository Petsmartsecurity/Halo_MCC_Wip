"""Gate: resolve the Halo 2 observe hooks' signatures, RIP-relative anchors and call-site facts offline, exactly as
hooks/h2_observe.cpp does at runtime.
Usage: python -I h2_symbols.py <h2_observe.cpp> <halo2.dll> [baseline.json] [--write]
Reads the patterns, RipLoad and offset constants from the C++ source, so the gate and the DLL cannot drift apart.
Fails if a signature isn't unique, an expected opcode isn't where the C++ says, an anchor isn't in .data/.bss, the
unit_die -> actor_died call (kill discriminator), the unit_die -> game_time_get call (tick anchor) or the
game_start_for_map -> game_start call (load discriminator) isn't where the C++ says, game_start doesn't have the
expected number of direct callers, a struct constant disagrees with the bytes of the signature that pins it
(kActorSize, kGMode, kGDifficulty, kTimeTickOffset), the hook table order in the source is inconsistent, or the
results differ from the baseline (data/halo2/h2_symbols.json, which must exist unless --write)."""
import json, pathlib, re, struct, sys
sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / 'shared'))
import sigscan

FUNCS = {'GameStart': 'kGameStartPattern', 'StartForMap': 'kStartForMapPattern', 'Complete': 'kCompletePattern',
         'Title': 'kTitlePattern', 'Shell': 'kShellPattern', 'Died': 'kDiedPattern', 'UnitDie': 'kUnitDiePattern',
         'Cache': 'kCachePattern', 'Difficulty': 'kDifficultyPattern', 'SkullClaim': 'kSkullClaimPattern',
         'ClaimNotify': 'kClaimNotifyPattern', 'SkullApply': 'kSkullApplyPattern', 'SkullQuery': 'kSkullQueryPattern'}
SIZES = ('kUnitDieCallOffset', 'kUnitDieKillRetOffset', 'kUnitDieTimeCallOffset', 'kStartCallOffset',
         'kStartRetOffset', 'kGameStartCallSites', 'kSkullNotifyCallOffset', 'kSkullNotifyRetOffset', 'kClaimNotifyCallSites',
         'kSkullArrOpOffset', 'kSkullArrDispOffset', 'kSkullClaimCallSites', 'kSkullApplyCallSites')
# enum, pattern, kPatName entry, detour: the source tables must list them in exactly this order
TABLE = [('P_GAME_START', 'kGameStartPattern', 'game_start', 'DetourGameStart'),
         ('P_START_FOR_MAP', 'kStartForMapPattern', 'game_start_for_map', 'DetourStartForMap'),
         ('P_COMPLETE', 'kCompletePattern', 'level_complete', 'DetourComplete'),
         ('P_TITLE', 'kTitlePattern', 'cinematic_title', 'DetourTitle'),
         ('P_SHELL', 'kShellPattern', 'shell_message', 'DetourShell'),
         ('P_DIED', 'kDiedPattern', 'actor_died', 'DetourDied'),
         ('P_SKULL_CLAIM', 'kSkullClaimPattern', 'skull_claim', 'DetourSkullClaim'),
         ('P_CLAIM_NOTIFY', 'kClaimNotifyPattern', 'claim_notify', 'DetourClaimNotify'),
         ('P_SKULL_APPLY', 'kSkullApplyPattern', 'skull_apply_opts', 'DetourSkullApply'),
         ('P_UNIT_DIE', 'kUnitDiePattern', 'unit_die', None),
         ('P_CACHE', 'kCachePattern', 'cache_finish', None),
         ('P_DIFF', 'kDifficultyPattern', 'difficulty', None),
         ('P_SKULL_QUERY', 'kSkullQueryPattern', 'skull_active_query', None)]
IMAGE_SCN_MEM_EXECUTE = 0x20000000

def parse_source(text):
    text = re.sub(r'"\s*\n\s*"', '', text)
    pats = {name: ' '.join(m.split()) for name, m in re.findall(r'const char\* (k\w+Pattern)\s*=\s*"([^"]+)"', text)}
    loads = {}
    for name, off, b0, b1, b2 in re.findall(
            r'constexpr RipLoad (k\w+)\s*=\s*\{\s*(0x[0-9A-Fa-f]+),\s*\{\s*(0x[0-9A-Fa-f]+),\s*(0x[0-9A-Fa-f]+),\s*(0x[0-9A-Fa-f]+)\s*\}\s*\}', text):
        loads[name] = (int(off, 16), bytes(int(x, 16) for x in (b0, b1, b2)))
    sizes = {n: int(v, 0) for n, v in re.findall(r'constexpr size_t (k\w+)\s*=\s*(0x[0-9A-Fa-f]+|\d+)', text)}
    # every `kName = number` (constexpr int a = .., b = ..; lists too): struct offsets and sizes
    ints = {n: int(v, 0) for n, v in re.findall(r'\b(k[A-Z]\w*)\s*=\s*(0x[0-9A-Fa-f]+|\d+)\b', text)}
    m = re.search(r'kSkullArrOp\[\d*\]\s*=\s*\{([^}]*)\}', text)
    if m:   # the 4 opcode bytes of the skull-array load, kept as a big-endian int in the ints dict
        ints['kSkullArrOp'] = int.from_bytes(bytes(int(x, 16) for x in re.findall(r'0x([0-9A-Fa-f]{1,2})', m.group(1))), 'big')
    m = re.search(r'kTimeTail\[\d*\]\s*=\s*\{([^}]*)\}', text)
    tail = bytes(int(x, 16) for x in re.findall(r'0x([0-9A-Fa-f]{1,2})', m.group(1))) if m else b''
    return pats, loads, sizes, ints, tail

def check_table(text):
    """The enum, kPatName, kPatText and kDetours tables, and each detour's Orig<>(P_x) index, must follow TABLE."""
    errors = []
    m = re.search(r'enum Pat \{([^}]*)\}', text)
    enum = [x.strip() for x in m.group(1).split(',')] if m else []
    if enum != [t[0] for t in TABLE] + ['P_COUNT']:
        errors.append(f'enum Pat order {enum}')
    m = re.search(r'kPatName\[[^\]]*\]\s*=\s*\{([^}]*)\}', text)
    names = re.findall(r'"([^"]*)"', m.group(1)) if m else []
    if names != [t[2] for t in TABLE]:
        errors.append(f'kPatName order {names}')
    m = re.search(r'kPatText\[[^\]]*\]\s*=\s*\{([^}]*)\}', text)
    texts = re.findall(r'&(k\w+)', m.group(1)) if m else []
    if texts != [t[1] for t in TABLE]:
        errors.append(f'kPatText order {texts}')
    m = re.search(r'kDetours\[[^\]]*\]\s*=\s*\{([^}]*)\}', text)
    dets = re.findall(r'reinterpret_cast<void\*>\((\w+)\)', m.group(1)) if m else []
    if dets != [t[3] for t in TABLE if t[3]]:
        errors.append(f'kDetours order {dets}')
    for enum_name, _p, _n, det in TABLE:
        if not det:
            continue
        body = re.search(r'(?:void|bool) ' + det + r'\([^)]*\)\s*\{(.*?)\n        \}', text, re.S)
        idx = re.findall(r'Orig<\w+>\((P_\w+)\)', body.group(1)) if body else []
        if idx != [enum_name]:
            errors.append(f'{det} calls Orig for {idx}, expected {enum_name}')
    return errors

def pe_sections(dll):
    pe = struct.unpack_from('<I', dll, 0x3C)[0]
    n, opt = struct.unpack_from('<H', dll, pe + 6)[0], struct.unpack_from('<H', dll, pe + 20)[0]
    for i in range(n):
        h = pe + 24 + opt + i * 40
        name = dll[h:h + 8].rstrip(b'\0').decode()
        vsize, va, rsize, raw = struct.unpack_from('<IIII', dll, h + 8)
        chars = struct.unpack_from('<I', dll, h + 36)[0]
        yield name, va, vsize, raw, rsize, chars

def check_constants(pats, ints, tail):
    errors = []
    died = pats.get('kDiedPattern', '')
    imul = re.findall(r'\b(?:48|4C) 69 [0-9A-F]{2} ([0-9A-F]{2}) ([0-9A-F]{2}) ([0-9A-F]{2}) ([0-9A-F]{2})', died)
    if not imul:
        errors.append('kDiedPattern has no imul r,r,imm32 to pin kActorSize')
    elif int(''.join(reversed(imul[-1])), 16) != ints.get('kActorSize'):
        errors.append(f'kActorSize {ints.get("kActorSize")} != imul immediate {int("".join(reversed(imul[-1])), 16):#x} in kDiedPattern')
    diff = pats.get('kDifficultyPattern', '')
    m = re.search(r'\b83 78 ([0-9A-F]{2}) 01\b', diff)
    if not m or int(m.group(1), 16) != ints.get('kGMode'):
        errors.append(f'kGMode {ints.get("kGMode")} != cmp [rax+disp8],1 in kDifficultyPattern ({m.group(1) if m else None})')
    m = re.search(r'\b0F B7 80 ([0-9A-F]{2}) ([0-9A-F]{2}) ([0-9A-F]{2}) ([0-9A-F]{2})\b', diff)
    if not m or int(''.join(reversed(m.groups())), 16) != ints.get('kGDifficulty'):
        errors.append(f'kGDifficulty {ints.get("kGDifficulty")} != movzx disp32 in kDifficultyPattern')
    query = pats.get('kSkullQueryPattern', '')
    m = re.search(r'\b63 D9 83 FB ([0-9A-F]{2}) 77\b', query)
    if not m or int(m.group(1), 16) + 1 != ints.get('kSkullCount'):
        errors.append(f'kSkullCount {ints.get("kSkullCount")} != cmp ebx,imm8 + 1 in kSkullQueryPattern ({m.group(1) if m else None})')
    m = re.search(r'\b48 8B 59 ([0-9A-F]{2})\b', pats.get('kSkullApplyPattern', ''))
    if not m or int(m.group(1), 16) != ints.get('kApplyMaskOffset'):
        errors.append(f'kApplyMaskOffset {ints.get("kApplyMaskOffset")} != mov rbx,[rcx+disp8] in kSkullApplyPattern ({m.group(1) if m else None})')
    if len(tail) != 4 or tail[2] != ints.get('kTimeTickOffset'):
        errors.append('kTimeTail missing or its disp8 differs from kTimeTickOffset')
    return errors

def resolve(dll, pats, loads, sizes, ints=None, tail=b'', cache=None):
    """cache: optional dict shared between calls on the same dll (tests); keys are (pattern) / ('callers', rva)."""
    cache = {} if cache is None else cache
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
        if pats[pname] not in cache:
            cache[pats[pname]] = sigscan.scan(dll, pats[pname], limit=3)
        hits = cache[pats[pname]]
        if len(hits) != 1:
            errors.append(f'{pname}: {len(hits)} matches')
        else:
            fn[key] = hits[0]
            out[pname] = hex(hits[0])
    for n in SIZES:
        if n not in sizes:
            errors.append(f'{n}: constant not found in source')
    errors += check_constants(pats, ints or {}, tail) if ints is not None else []

    def call_target(site_rva, label):
        o = off(site_rva)
        if dll[o] != 0xE8:
            errors.append(f'{label}: no E8 at {site_rva:#x} (found {dll[o]:02x})')
            return None
        return site_rva + 5 + struct.unpack_from('<i', dll, o + 1)[0]

    # tick anchor: unit_die+0x12F calls game_time_get = `mov rax,[rip+d]; mov eax,[rax+8]; ret`
    if 'UnitDie' in fn and 'kUnitDieTimeCallOffset' in sizes:
        t = call_target(fn['UnitDie'] + sizes['kUnitDieTimeCallOffset'], 'unit_die time call')
        if t is not None:
            if dll[off(t) + 7:off(t) + 11] != tail:
                errors.append(f'game_time_get at {t:#x}: tail bytes {dll[off(t)+7:off(t)+11].hex()} != {tail.hex()}')
            else:
                fn['GameTime'] = t
                out['tickFn'] = hex(t)

    def u8x3(rva):
        o = off(rva)
        return dll[o:o + 3]
    for lname, (offset, opcode) in loads.items():
        src = next((k for k in list(FUNCS) + ['GameTime'] if lname.endswith('From' + k)), None)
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
    if 'kTimeFromGameTime' not in loads:
        errors.append('kTimeFromGameTime: not found in source')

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
            ck = ('callers', fn['GameStart'])
            if ck not in cache:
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
                cache[ck] = callers
            callers = cache[ck]
            if len(callers) != sizes.get('kGameStartCallSites'):
                errors.append(f'game_start has {len(callers)} direct callers, source says {sizes.get("kGameStartCallSites")}')
            elif site not in callers:
                errors.append('game_start_for_map call site is not among the callers')
            else:
                others = [c for c in callers if c != site]
                out['resetRet'] = hex(others[0] + 5) if len(others) == 1 else None
                if len(others) != 1:
                    errors.append('cannot identify exactly one reset caller')

    def callers_of(target):
        ck = ('callers', target)
        if ck not in cache:
            found = []
            for name, va, vsize, raw, rsize, chars in secs:
                if not chars & IMAGE_SCN_MEM_EXECUTE:
                    continue
                size = min(rsize, vsize)
                i = dll.find(b'\xe8', raw)
                while 0 <= i <= raw + size - 5:
                    if va + (i - raw) + 5 + struct.unpack_from('<i', dll, i + 1)[0] == target:
                        found.append(va + (i - raw))
                    i = dll.find(b'\xe8', i + 1)
            cache[ck] = found
        return cache[ck]

    # skulls: skull_claim calls claim_notify at +0xF6 (script path); claim_notify has exactly two direct callers, skull_claim one
    if all(k in fn for k in ('SkullClaim', 'ClaimNotify')) and 'kSkullNotifyCallOffset' in sizes:
        site = fn['SkullClaim'] + sizes['kSkullNotifyCallOffset']
        t = call_target(site, 'skull_claim call')
        if t is not None and t != fn['ClaimNotify']:
            errors.append(f'skull_claim+{sizes["kSkullNotifyCallOffset"]:#x} calls {t:#x}, not claim_notify {fn["ClaimNotify"]:#x}')
        elif t is not None:
            out['claimRet'] = hex(fn['SkullClaim'] + sizes['kSkullNotifyRetOffset'])
            if sizes['kSkullNotifyRetOffset'] != sizes['kSkullNotifyCallOffset'] + 5:
                errors.append('kSkullNotifyRetOffset is not call offset + 5')
            callers = callers_of(fn['ClaimNotify'])
            if len(callers) != sizes.get('kClaimNotifyCallSites'):
                errors.append(f'claim_notify has {len(callers)} direct callers, source says {sizes.get("kClaimNotifyCallSites")}')
            elif site not in callers:
                errors.append('skull_claim call site is not among the claim_notify callers')
    for key, cname, label in (('SkullClaim', 'kSkullClaimCallSites', 'skull_claim'), ('SkullApply', 'kSkullApplyCallSites', 'skull_apply_opts')):
        if key in fn and cname in sizes and len(callers_of(fn[key])) != sizes[cname]:
            errors.append(f'{label} has {len(callers_of(fn[key]))} direct callers, source says {sizes[cname]}')
    # skull-active array: image-relative movzx in skull_active_query; the whole array must sit inside .data
    if 'SkullQuery' in fn and 'kSkullArrOpOffset' in sizes and 'kSkullArrDispOffset' in sizes and 'kSkullArrOp' in (ints or {}):
        o = off(fn['SkullQuery'] + sizes['kSkullArrOpOffset'])
        want = ints['kSkullArrOp'].to_bytes(4, 'big')
        if dll[o:o + 4] != want:
            errors.append(f'skull array load: expected {want.hex()} at skull_active_query+{sizes["kSkullArrOpOffset"]:#x}, found {dll[o:o+4].hex()}')
        elif sizes['kSkullArrDispOffset'] != sizes['kSkullArrOpOffset'] + 4:
            errors.append('kSkullArrDispOffset is not op offset + 4')
        else:
            disp = struct.unpack_from('<i', dll, o + 4)[0]
            last = disp + ints.get('kSkullCount', 1) - 1
            if disp <= 0 or not section(disp).startswith('.data') or not section(last).startswith('.data'):
                errors.append(f'skull array {disp:#x} is not inside .data ({section(disp)})')
            else:
                out['skullArray'] = hex(disp)
    return out, errors

def main(argv):
    src, dll_path = pathlib.Path(argv[0]), pathlib.Path(argv[1])
    base = pathlib.Path(argv[2]) if len(argv) > 2 and not argv[2].startswith('--') else None
    text = src.read_text(encoding='utf-8')
    pats, loads, sizes, ints, tail = parse_source(text)
    out, errors = resolve(dll_path.read_bytes(), pats, loads, sizes, ints, tail)
    errors += check_table(text)
    declared = len(re.findall(r'constexpr RipLoad k\w+', text))
    if declared != len(loads):  # a RipLoad the regex misses must not be skipped silently
        errors.append(f'{declared} RipLoad declarations but {len(loads)} parsed')
    if base and '--write' in argv:
        if not errors:
            base.write_bytes((json.dumps(out, indent=1) + '\n').encode('utf-8'))
    elif base:
        if not base.exists():
            errors.append(f'baseline {base.name} is missing (run once with --write after verifying)')
        else:
            old = json.loads(base.read_text(encoding='utf-8'))
            if old != out:
                errors.append(f'differs from baseline {base.name}: re-verify (MCC update or hook change), then --write')
    for e in errors:
        print('FAIL', e)
    print(f'{len(errors)} error(s); resolved {len(out)} symbols')
    return len(errors)

if __name__ == '__main__':
    sys.exit(1 if main(sys.argv[1:]) else 0)
