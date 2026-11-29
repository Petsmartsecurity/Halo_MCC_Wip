"""Gate effect-natives: resolve the CE native effect ops' signatures, RIP-relative globals and the gateway offline, exactly as
mcc-ap/HaloAP_DLL/hooks/effect_native.cpp does at runtime (ADR-005 phase B, QA M2/M3).
Usage: python -I check_effect_natives.py <effect_native.cpp> <halo1.dll> [baseline.json] [--write]
Fails if a kPat* signature is not unique in halo1.dll, a RIP-relative load is not where the C++ says (or does not land in .data), the
gateway's HS table entry (`cheat_spawn_warthog`: [ret 4][name][parser][evaluate], argc 0) is missing / ambiguous, its evaluate body is
not `call <spawn warthog>; ...; jmp <pop stack>` with both targets equal to the signatures' matches, or the result differs from the
baseline (so an MCC update that moves anything shows up as a diff to re-verify)."""
import json, pathlib, re, struct, sys
sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / 'shared'))
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import sigscan
import check_effect_commands as cec

GATEWAY_NAME = 'cheat_spawn_warthog'
PAT = re.compile(r'const char\* (kPat\w+)\s*=\s*(?://[^\n]*\n\s*)?((?:"[^"\n]*"\s*)+);')
OFF = re.compile(r'constexpr int (k\w+LoadOff)\s*=\s*(0x[0-9A-Fa-f]+|\d+)\s*;')
# (offset constant, pattern it is relative to, bytes that must follow the 7-byte load (empty = nothing checked))
LOADS = {'kPlayersLoadOff': ('kPatPlayerHandle', b''), 'kCinematicLoadOff': ('kPatCinematic', bytes([0xC6, 0x40, 0x0A, 0x01]))}
GATEWAY_HEAD = bytes([0x40, 0x53, 0x48, 0x83, 0xEC, 0x20, 0x8B, 0xDA, 0xE8])
GATEWAY_MID = bytes([0x33, 0xD2, 0x8B, 0xCB, 0x48, 0x83, 0xC4, 0x20, 0x5B, 0xE9])


SK_INT = re.compile(r'constexpr int (kSkull\w+)\s*=\s*(0x[0-9A-Fa-f]+|\d+)\s*;')
SKULL_GLOBAL = 'debug_ice_cream_flavor_status_'


def resolve_skulls(dll, img, fn, pats, ints, skulls):
    """Timed skulls (hooks/skull_live.cpp, F2b): the query signature gives the active-skull array (the disp32 of its last load,
    through `lea rsi` = image base) and the game-start apply; every kSkulls row must be the engine's own global
    `debug_ice_cream_flavor_status_<suffix>` = {name*, type 5, storage*} whose storage is array + the row's index."""
    out, errors = {}, []
    q = fn.get('kPatSkullQuery')
    if q is None or 'kPatSkullStart' not in fn:
        return out, errors + ['skull signatures missing (kPatSkullQuery / kPatSkullStart)']
    for k in ('kSkullPatLen', 'kSkullLeaOff', 'kSkullGateOff'):
        if k not in ints:
            return out, errors + [f'{k} not declared in skull_live.cpp']
    n = len(pats['kPatSkullQuery'].split())
    if n != ints['kSkullPatLen']:
        errors.append(f'kSkullPatLen {ints["kSkullPatLen"]} but the pattern has {n} tokens')
    lea = file_off(img, q + ints['kSkullLeaOff'])
    if lea is None or dll[lea:lea + 3] != bytes([0x48, 0x8D, 0x35]):
        errors.append('kSkullLeaOff: expected lea rsi,[rip+x] (48 8D 35)')
    elif q + ints['kSkullLeaOff'] + 7 + struct.unpack_from('<i', dll, lea + 3)[0] != 0:
        errors.append('lea rsi does not resolve to the image base: the array is not image-relative as assumed')
    gate = file_off(img, q + ints['kSkullGateOff'])
    if gate is None or dll[gate:gate + 3] != bytes([0x48, 0x83, 0x3D]):
        errors.append('kSkullGateOff: expected cmp qword ptr [rip+x],0 (48 83 3D)')
    last = file_off(img, q + n - 7)
    if last is None or dll[last:last + 3] != bytes([0x8A, 0x84, 0x33]):
        errors.append('the final load of the skull query is not mov al,[rbx+rsi+disp32] (8A 84 33): the image-base (rsi) assumption is unchecked')
        return out, errors
    arr = struct.unpack_from('<I', dll, last + 3)[0]
    if not section_of(img, arr).startswith('.data') or not section_of(img, arr + 0x1f).startswith('.data'):
        errors.append(f'skull array {arr:#x} is not inside .data')
    out['skullArray'] = hex(arr)
    out['skullStartApply'] = hex(fn['kPatSkullStart'])
    for name, (idx, suffix) in sorted(skulls.items()):
        hits = []
        for rva in img.string_rvas(SKULL_GLOBAL + suffix):
            for off in img.refs(rva):
                if off + 0x18 <= len(dll) and struct.unpack_from('<I', dll, off + 8)[0] == 5:
                    hits.append(struct.unpack_from('<Q', dll, off + 0x10)[0] - img.base)
        if len(hits) != 1:
            errors.append(f'skull {name}: {len(hits)} global entries for {SKULL_GLOBAL}{suffix}')
        elif hits[0] != arr + idx:
            errors.append(f'skull {name}: engine storage {hits[0]:#x} is not array {arr:#x} + {idx}')
        else:
            out['skull_' + name] = hex(hits[0])
    return out, errors


def parse_source(text):
    pats = {n: ' '.join(''.join(re.findall(r'"([^"]*)"', lit)).split()) for n, lit in PAT.findall(text)}
    offs = {n: int(v, 0) for n, v in OFF.findall(text)}
    return pats, offs


def file_off(img, rva):
    for _, va, vsize, raw, rawsize, _ in img.secs:
        if va <= rva < va + min(vsize, rawsize):
            return raw + rva - va
    return None


def section_of(img, rva):
    for name, va, vsize, _, _, _ in img.secs:
        if va <= rva < va + vsize:
            return name
    return '?'


def resolve(dll, pats, offs, ints=None, skulls=None):
    img = cec.Image(dll)
    out, errors = {}, []
    fn = {}
    for name, sig in pats.items():
        hits = sigscan.scan(dll, sig, limit=3)
        if len(hits) != 1:
            errors.append(f'{name}: {len(hits)} matches')
        else:
            fn[name] = hits[0]
            out[name] = hex(hits[0])
    for oname, (pname, follow) in LOADS.items():
        if oname not in offs:
            errors.append(f'{oname} not declared')
            continue
        if pname not in fn:
            continue
        o = file_off(img, fn[pname] + offs[oname])
        if o is None or dll[o:o + 3] != bytes([0x48, 0x8B, 0x05]):
            errors.append(f'{oname}: expected 48 8B 05 at {pname}+{offs[oname]:#x}')
            continue
        target = fn[pname] + offs[oname] + 7 + struct.unpack_from('<i', dll, o + 3)[0]
        sec = section_of(img, target)
        if not sec.startswith('.data'):
            errors.append(f'{oname}: global {target:#x} is in {sec}, not .data')
        if follow and dll[o + 7:o + 7 + len(follow)] != follow:
            errors.append(f'{oname}: expected {follow.hex()} right after the load, found {dll[o + 7:o + 7 + len(follow)].hex()}')
        out[oname.replace('LoadOff', 'Var')] = hex(target)
    # the gateway: the HS table entry of cheat_spawn_warthog
    name_rvas = img.string_rvas(GATEWAY_NAME)
    entries = []
    for rva in name_rvas:
        for off in img.refs(rva):
            p1, p2 = struct.unpack_from('<QQ', dll, off + 8)
            b = off - 8
            if img.is_code(p1) and img.is_code(p2) and struct.unpack_from('<H', dll, b)[0] == 4 and struct.unpack_from('<H', dll, b + 0x30)[0] == 0:
                entries.append(p2 - img.base)
    if len(name_rvas) != 1 or len(entries) != 1:
        errors.append(f'gateway: {len(name_rvas)} name strings, {len(entries)} void 0-arg table entries')
    elif 'kPatSpawnWarthog' in fn and 'kPatPopStack' in fn:
        ev = entries[0]
        o = file_off(img, ev)
        body = dll[o:o + 27]
        if body[:9] != GATEWAY_HEAD or body[13:23] != GATEWAY_MID:
            errors.append(f'gateway: evaluate {ev:#x} has an unexpected body {body.hex()}')
        else:
            call = ev + 13 + struct.unpack_from('<i', body, 9)[0]
            jmp = ev + 27 + struct.unpack_from('<i', body, 23)[0]
            if call != fn['kPatSpawnWarthog']:
                errors.append(f'gateway: evaluate calls {call:#x}, signature kPatSpawnWarthog is {fn["kPatSpawnWarthog"]:#x}')
            if jmp != fn['kPatPopStack']:
                errors.append(f'gateway: evaluate jumps to {jmp:#x}, signature kPatPopStack is {fn["kPatPopStack"]:#x}')
            out['gatewayEvaluate'] = hex(ev)
    if ints is not None:
        o, e = resolve_skulls(dll, img, fn, pats, ints, skulls or {})
        out.update(o)
        errors += e
    return out, errors


def main(argv):
    flags = [a for a in argv if a.startswith('--')]
    args = [a for a in argv if not a.startswith('--')]
    text = pathlib.Path(args[0]).read_text(encoding='utf-8')
    pats, offs = parse_source(text)
    declared = len(re.findall(r'const char\* kPat\w+\s*=', text))
    # F2b: the timed-skull signatures live in the sibling skull_live.cpp, the kSkulls rows in skull_live_logic.h
    sk_cpp = pathlib.Path(args[0]).with_name('skull_live.cpp')
    sk_logic = pathlib.Path(args[0]).with_name('skull_live_logic.h')
    ints, skulls = None, None
    if sk_cpp.exists() and sk_logic.exists():
        sk_text = sk_cpp.read_text(encoding='utf-8')
        sk_pats, _ = parse_source(sk_text)
        declared += len(re.findall(r'const char\* kPat\w+\s*=', sk_text))
        pats.update(sk_pats)
        ints = {n: int(v, 0) for n, v in SK_INT.findall(sk_text)}
        skulls = cec.skull_table(sk_logic.read_text(encoding='utf-8'))
    errors = []
    if ints is None:
        errors.append('skull_live.cpp / skull_live_logic.h missing next to effect_native.cpp')
    if not pats or declared != len(pats):
        errors.append(f'{declared} kPat declarations but {len(pats)} parsed')
    out, errs = resolve(pathlib.Path(args[1]).read_bytes(), pats, offs, ints, skulls)
    errors += errs
    if len(args) > 2:
        base = pathlib.Path(args[2])
        if '--write' in flags and not errors:
            base.write_bytes((json.dumps(out, indent=1, sort_keys=True) + '\n').encode('utf-8'))
        elif base.exists():
            if json.loads(base.read_text(encoding='utf-8')) != out:
                errors.append(f'differs from baseline {base.name}: re-verify (MCC update or hook change), then --write')
        else:
            errors.append(f'baseline {base.name} missing')
    for e in errors:
        print('FAIL', e)
    print(f'effect-natives: {len(errors)} error(s); resolved {len(out)} symbols')
    return len(errors)


if __name__ == '__main__':
    sys.exit(1 if main(sys.argv[1:]) else 0)
