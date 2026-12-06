"""Gate hook-callers: does any DIRECT caller of a hooked function depend on a volatile register surviving the call?

Usage: python -I check_hook_callers.py <mcc_ap_src> <mcc_install> [--extra <game>:<rva> ...] [--verbose]
A C++ detour (MinHook) clobbers RCX RDX R8 R9 R10 R11 XMM0-5. A function that is only reached through the HS function table / a function
pointer is called by dispatch code that must assume the standard ABI, so it is safe to hook. A function that is also called with
`call rel32` may be called from code that keeps a live value in a volatile register across the call (whole-program optimisation knows the
callee never touches it): Reach `game_won_impl` 0x59330 did (R10), see docs/stage-reports/reach-crash-audit.md F1/F2.
For every hooked target in every game DLL (patterns from the same C++ sources and tables as check_hooks.py) this finds every `E8 rel32`
call site (and `E9` tail jumps) and walks forward from the return address (tools/shared/x64_liveness.py): FAIL = a volatile register is
read before it is written; WARN = undecodable bytes, walk budget hit or a tail jump (not analysed); PASS = every register written first or
the path ended at a ret / call / far jump. Targets with no direct caller are INDIRECT (exempt).
Limits: a callee reading a volatile register as a custom-convention argument is not seen (walk stops at the call); flags are not tracked.
Reads the game DLLs `rb` only. Exit 1 on any FAIL. WARN does not fail but is counted in the last line (reviewed ones: docs/stage-reports)."""
import json, pathlib, re, struct, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import check_hooks as ch
import x64_liveness as xl

ROOT = pathlib.Path(__file__).parents[2]
BUDGET = 4000   # instructions walked per call site (both sides of every conditional branch)
GAME_DLL = {'halo1': 'CE', 'halo2': 'H2', 'halo3': 'H3', 'halo3odst': 'ODST', 'haloreach': 'Reach'}

# Halo CE hooks live in per-feature files with no SPECS table: (file, pattern constant). Derived targets are handled in ce_derived().
CE_PATTERNS = [('chapter_title.cpp', 'kPattern'), ('kill_hook.cpp', 'kActorDiedPattern'), ('kill_hook.cpp', 'kActorErasePattern'),
               ('kill_hook.cpp', 'kUnitDeathPattern'), ('mission_complete.cpp', 'kGameWonPattern'), ('mission_id_lookup.cpp', 'kPattern'),
               ('mission_load.cpp', 'kPattern'), ('skull_live.cpp', 'kPatSkullStart')]
CE_NAMES = {'kPattern': None, 'kActorDiedPattern': 'actor_died', 'kActorErasePattern': 'actor_erase', 'kUnitDeathPattern': 'unit_death',
            'kGameWonPattern': 'game_won', 'kPatSkullStart': 'skull_start_apply'}
CE_FILE_NAME = {'chapter_title.cpp': 'cinematic_set_title', 'mission_id_lookup.cpp': 'mission_id_lookup', 'mission_load.cpp': 'mission_load'}


def literals(text, name):
    m = re.search(r'const char\* %s\s*=\s*((?:"[^"]*"\s*(?://[^\n]*)?\s*)+);' % name, text)
    return ' '.join(''.join(re.findall(r'"([^"]*)"', m.group(1))).split()) if m else None


def section_bytes(img):
    """[(va, bytes)] of the executable sections (raw bytes limited to the virtual size)."""
    return [(va, img.d[raw:raw + min(rs, vs)]) for _n, va, vs, raw, rs, c in img.secs if c & ch.EXEC]


def find_sites(secs, wanted):
    """One pass: {target rva: [(site rva, opcode)]} for every E8 / E9 rel32 whose target is in `wanted`."""
    out = {t: [] for t in wanted}
    for va, code in secs:
        n = len(code)
        for opc in (0xE8, 0xE9):
            i = code.find(bytes([opc]))
            while 0 <= i <= n - 5:
                t = va + i + 5 + struct.unpack_from('<i', code, i + 1)[0]
                if t in out:
                    out[t].append((va + i, opc))
                i = code.find(bytes([opc]), i + 1)
    return out


def skull_handler_ce(img):
    """skull_hook.cpp FindOnSkullClaimed, offline: first `lea r,[rip+s]` of the "OnSkullClaimed(" string, then the next lea within 120 bytes."""
    needle = b'OnSkullClaimed('
    pos = img.d.find(needle)
    if pos < 0:
        return None
    s_rva = next(va + pos - raw for _n, va, vs, raw, rs, _c in img.secs if raw <= pos < raw + rs)
    for va, code in section_bytes(img):
        i = 0
        while i < len(code) - 7:
            if code[i] in (0x48, 0x4C) and code[i + 1] == 0x8D and (code[i + 2] & 7) == 5 and \
                    va + i + 7 + struct.unpack_from('<i', code, i + 3)[0] == s_rva:
                for j in range(120):
                    k = i + j
                    if k + 7 >= len(code):
                        break
                    if code[k] in (0x48, 0x4C) and code[k + 1] == 0x8D and (code[k + 2] & 7) == 5:
                        h = va + k + 7 + struct.unpack_from('<i', code, k + 3)[0]
                        if h != s_rva and 0 <= h < img.secs[-1][1] + img.secs[-1][2]:
                            return h
                return None
            i += 1
    return None


def targets_for(src, inst, bins):
    """-> {game: [(label, rva)]} from the same sources / tables / baselines check_hooks.py and the CE gates use."""
    out = {g: [] for g in GAME_DLL}
    texts = {f.name: f.read_text(encoding='utf-8', errors='replace') for f in src.rglob('*.cpp') if not ({'minhook', 'thirdparty', 'tests'} & set(f.parts))}
    for fname, spec in ch.SPECS.items():
        game = spec['module']
        if 'table' not in spec or game not in bins or fname not in texts:
            continue
        pats = ch.parse_source(texts[fname])[0]
        for _e, pname, label, detour in spec['table']:
            if detour is None:
                continue
            hits = bins[game].hits(pats[pname])
            if len(hits) == 1:
                out[game].append((f'{fname}:{label}', hits[0]))
            else:
                out[game].append((f'{fname}:{label} [{len(hits)} matches]', None))
    if 'halo1' in bins:
        for fname, const in CE_PATTERNS:
            sig = literals(texts.get(fname, ''), const)
            label = f'{fname}:{CE_NAMES.get(const) or CE_FILE_NAME.get(fname, const)}'
            hits = bins['halo1'].hits(sig) if sig else []
            out['halo1'].append((label, hits[0]) if len(hits) == 1 else (f'{label} [{len(hits)} matches]', None))
        eff = json.loads((ROOT / 'data' / 'h1' / 'effect_natives.json').read_text())
        out['halo1'].append(('effect_native.cpp:gateway_evaluate', int(eff['gatewayEvaluate'], 16)))
        h = skull_handler_ce(ch.Image(bins['halo1'].d))
        out['halo1'].append(('skull_hook.cpp:OnSkullClaimed', h) if h else ('skull_hook.cpp:OnSkullClaimed [not resolved]', None))
    return out


def host_start(code, base, site, max_back=0x4000):
    """Start of the function that contains `site`: the first non-padding byte after the nearest run of 0xCC padding before it that
    follows a `ret` or a jump (a lone 0xCC inside an instruction, e.g. a ModRM byte, is skipped). Heuristic; None if not found."""
    pad = bytes([0xCC])
    i = site - base
    lo = max(0, i - max_back)
    end = i
    while True:
        j = code.rfind(pad, lo, end)
        if j < 0:
            return None
        s = j
        while s > lo and code[s - 1] == 0xCC:
            s -= 1
        ends_fn = s >= 1 and (code[s - 1] == 0xC3 or (s >= 3 and code[s - 3] == 0xC2) or (s >= 5 and code[s - 5] == 0xE9)
                              or (s >= 2 and code[s - 2] == 0xEB) or (s >= 6 and code[s - 6:s - 4] == bytes([0xFF, 0x25])))
        if ends_fn:
            k = j + 1
            return base + k if k <= i else None
        end = s


def analyse_site(secs, site, opc, label_ret=''):
    """-> (status, [detail lines]) for one direct call site (E8)."""
    ret = site + 5
    base, code = next((b, c) for b, c in secs if b <= ret < b + len(c))
    r = xl.analyse(code, base, ret, budget=BUDGET)
    lines = []
    if r.status == 'FAIL':
        for reg, at in r.fails:
            o = at - base
            lines.append(f'call at {site:#x} (ret {ret:#x}){label_ret}: {xl.reg_name(reg)} read at {at:#x} before it is written  [{bytes(code[o:o + 8]).hex(" ")}]')
    elif r.status == 'WARN':
        for at, why, hx in r.unknowns:
            lines.append(f'call at {site:#x} (ret {ret:#x}){label_ret}: undecodable ({why}) at {at:#x} [{hx}]')
        if r.limit:
            lines.append(f'call at {site:#x} (ret {ret:#x}){label_ret}: walk budget reached ({r.steps} instructions)')
    elif r.steps:
        lines.append(f'call at {site:#x} (ret {ret:#x}){label_ret}: {r.steps} instructions')
    return r.status, lines


def check_module(game, dll, targets, verbose=False, out=print):
    """-> (n_fail, n_warn, n_sites, n_indirect). Prints one line per target plus a detail line per FAIL / WARN site.
    A tail jump (E9) to a target makes its host function a second-level target: the host's direct callers are analysed instead."""
    img = ch.Image(dll)
    secs = section_bytes(img)
    wanted = {rva for _l, rva in targets if rva is not None}
    sites = find_sites(secs, wanted)
    hosts = {}
    for rva in wanted:
        for site, opc in sites[rva]:
            if opc == 0xE9:
                base, code = next((b, c) for b, c in secs if b <= site < b + len(c))
                hosts[site] = host_start(code, base, site)
    hsites = find_sites(secs, {h for h in hosts.values() if h is not None})
    fail = warn = nsites = indirect = 0
    for label, rva in targets:
        if rva is None:
            out(f'FAIL  {GAME_DLL[game]:5} {label}: target not resolved')
            fail += 1
            continue
        calls = sorted(sites[rva])
        if not calls:
            out(f'PASS  {GAME_DLL[game]:5} {label} {rva:#x}: indirect only (no direct caller)')
            indirect += 1
            continue
        t_fail = t_warn = 0
        details = []

        def add(status, lines, tag):
            nonlocal t_fail, t_warn
            if status == 'FAIL':
                t_fail += 1
            elif status == 'WARN':
                t_warn += 1
            if status != 'PASS' or verbose:
                details.extend(f'      {tag if status == "PASS" else status:5} {l}' for l in lines)

        for site, opc in calls:
            if opc == 0xE8:
                nsites += 1
                add(*analyse_site(secs, site, opc), 'pass')
                continue
            h = hosts.get(site)
            if h is None or h not in hsites:
                t_warn += 1
                details.append(f'      WARN  tail jump at {site:#x}: host function not found')
                continue
            hc = sorted(hsites[h])
            if not hc:
                if verbose:
                    details.append(f'      pass  tail jump at {site:#x} from {h:#x}: host has no direct caller (indirect only)')
                continue
            for hs, hopc in hc:
                nsites += 1
                if hopc == 0xE9:
                    t_warn += 1
                    details.append(f'      WARN  tail jump at {site:#x} from {h:#x}, itself tail-jumped at {hs:#x} (depth limit)')
                else:
                    add(*analyse_site(secs, hs, hopc, f' [tail-jump host {h:#x} -> {site:#x}]'), 'pass')
        status = 'FAIL' if t_fail else 'WARN' if t_warn else 'PASS'
        out(f'{status:5} {GAME_DLL[game]:5} {label} {rva:#x}: {len(calls)} direct site(s), {t_fail} fail, {t_warn} warn')
        for d in details:
            out(d)
        fail += t_fail
        warn += t_warn
    return fail, warn, nsites, indirect


def main(argv):
    extra = [a for a in argv if re.match(r'^\w+:0x[0-9a-fA-F]+$', a)]
    pos = [a for a in argv if not a.startswith('--') and a not in extra]
    src, inst = pathlib.Path(pos[0]), pathlib.Path(pos[1])
    verbose = '--verbose' in argv
    if not (inst / 'haloreach' / 'haloreach.dll').exists() and not (inst / 'halo1' / 'halo1.dll').exists():
        print(f'SKIP hook-callers: MCC not installed at {inst}')
        return 0
    bins = {k: ch.Scans((inst / v).read_bytes()) for k, v in ch.MODULES.items() if k in GAME_DLL and (inst / v).exists()}
    targets = targets_for(src, inst, bins)
    for e in extra:   # e.g. haloreach:0x59330 to see what the gate says about a known-bad target
        game, rva = e.split(':')
        targets.setdefault(game, []).append((f'extra:{rva}', int(rva, 16)))
    tf = tw = ts = ti = nt = 0
    for game, tl in targets.items():
        if not tl or game not in bins:
            continue
        f, w, s, i = check_module(game, bins[game].d, tl, verbose)
        tf, tw, ts, ti, nt = tf + f, tw + w, ts + s, ti + i, nt + len(tl)
    print(f'{tf} FAIL, {tw} WARN; {nt} hooked targets ({ti} indirect-only), {ts} direct call sites checked')
    return 1 if tf else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
