"""Gate hook-callers: does any DIRECT caller of a hooked function depend on a volatile register surviving the call?

Usage: python -I check_hook_callers.py <mcc_ap_src> <mcc_install> [--extra <game>:<rva> ...] [--verbose]
A C++ detour (MinHook) clobbers RCX RDX R8 R9 R10 R11 XMM0-5. A function that is only reached through the HS function table / a function
pointer / a vtable is called by dispatch code that must assume the standard ABI, so it is safe to hook. A function that is also called with
`call rel32` may be called from code that keeps a live value in a volatile register across the call (whole-program optimisation knows the
callee never touches it): Reach `game_won_impl` 0x59330 did (R10), see docs/stage-reports/reach-crash-audit.md F1/F2.
For every hooked target in every game DLL and in the MCC exe (patterns from the same C++ sources and tables as check_hooks.py) this finds
every `E8 rel32` call site and walks forward from the return address (tools/shared/x64_liveness.py), both sides of every branch:
  FAIL = a volatile register (RCX RDX R8-R11 XMM0-5) is read before it is rewritten, ALSO after later calls (a call clobbers volatiles, so a
         read without a rewrite relies on that callee preserving it), and ALSO when it is an argument register the next direct call / tail
         jump consumes (the walk follows the call target, two levels);
  WARN = undecodable bytes, a call / jump that cannot be followed while argument registers are pending (indirect through a register or a
         table, outside the executable sections), a merging scalar write, or the walk budget; counted in the last line, never a silent PASS;
  PASS = every tracked register rewritten first, or every path reached a ret / int3.
`E9` tail jumps to a target are analysed through the host function's direct callers. Targets without a direct caller are INDIRECT (exempt),
and hooks installed through a vtable slot resolved at run time are listed as EXEMPT lines (EXEMPT_RUNTIME) with their evidence.
Limits: a callee that reads a volatile register as a custom-convention argument is seen only through direct calls (2 levels); flags are not
tracked; indirect calls with pending arguments are WARN, never followed.
Reads the game DLLs and the exe `rb` only. Exit 1 on any FAIL. WARN does not fail but is counted in the last line."""
import json, pathlib, re, struct, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import check_hooks as ch
import x64_liveness as xl

ROOT = pathlib.Path(__file__).parents[2]
BUDGET = 40000  # instructions walked per call site (both sides of every conditional branch, through later calls)
CUT = [0]       # callee walks stopped at their 200-instruction budget (a visible limit)
GAME_DLL = {'halo1': 'CE', 'halo2': 'H2', 'halo3': 'H3', 'halo3odst': 'ODST', 'haloreach': 'Reach', 'exe': 'EXE'}
# MCC exe hooks (mission_select_block.cpp): pattern constant -> label. The add-item hook is resolved through a vtable at run time (EXEMPT_RUNTIME).
EXE_PATTERNS = [('mission_select_block.cpp', 'kChapterTabPattern', 'chapter_tab_setup'), ('mission_select_block.cpp', 'kAllocatorPattern', 'alloc_item'),
                ('mission_select_block.cpp', 'kMenuNavPattern', 'menu_nav'), ('mission_select_block.cpp', 'kSkullSetEnabledPattern', 'skull_set_enabled')]
# Hooks whose target is a vtable slot resolved while the game runs (no offline address; each has only its vtable pointer as a reference,
# checked by hand in docs/stage-reports/fix-reach-won-hook-qa.md section 3). Printed on every run, never silent.
EXEMPT_RUNTIME = [('CE', 'shell_command.cpp: engine vtable slot 3 (halo1.dll 0x93ce0)'), ('CE', 'shell_level_load.cpp: engine vtable slot 9 (halo1.dll 0x955c0)'),
                  ('EXE', 'mission_select_block.cpp: add-item (vtable 0x78/8, resolved at run time)')]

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
    if 'exe' in bins:
        for fname, const, label in EXE_PATTERNS:
            sig = literals(texts.get(fname, ''), const)
            hits = bins['exe'].hits(sig) if sig else []
            out['exe'].append((f'{fname}:{label}', hits[0]) if len(hits) == 1 else (f'{fname}:{label} [{len(hits)} matches]', None))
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
    r = xl.analyse(code, base, ret, budget=BUDGET, sections=secs)
    CUT[0] += r.cut
    lines = []
    tag = f'call at {site:#x} (ret {ret:#x}){label_ret}'
    if r.status == 'FAIL':
        for reg, at, via in r.fails:
            sb, sc = next((b, c) for b, c in secs if b <= at < b + len(c))
            lines.append(f'{tag}: {xl.reg_name(reg)} read at {at:#x} before it is rewritten{" (" + via + ")" if via else ""}  [{bytes(sc[at - sb:at - sb + 8]).hex(" ")}]')
    elif r.status == 'WARN':
        for at, why, hx in r.unknowns:
            lines.append(f'{tag}: {why} at {at:#x} [{hx}]')
        if r.limit:
            lines.append(f'{tag}: walk budget reached ({r.steps} instructions)')
    elif r.steps:
        lines.append(f'{tag}: {r.steps} instructions')
    return r.status, lines


ENTRY_TRACKED = frozenset((10, 11))   # R10 / R11: the registers custom-convention (whole-program-optimised) functions take hidden inputs in


def analyse_entry(secs, rva):
    """-> (status, [detail lines]) for the ENTRY side of a hooked target (QA m1): a function that reads R10 / R11 before writing them takes a
    hidden input there, which our C++ detour (a normal-convention function) would clobber before it calls the original. The walk is the caller
    walk started at the entry; the volatile argument registers are legitimate inputs, so only R10 / R11 are tracked."""
    base, code = next((b, c) for b, c in secs if b <= rva < b + len(c))
    r = xl.analyse(code, base, rva, tracked=ENTRY_TRACKED, budget=BUDGET, sections=secs)
    lines = []
    if r.status == 'FAIL':
        for reg, at, via in r.fails:
            lines.append(f'entry {rva:#x}: {xl.reg_name(reg)} read at {at:#x} before it is written (a hidden input of the hooked function)')
    elif r.status == 'WARN':
        for at, why, hx in r.unknowns:
            lines.append(f'entry {rva:#x}: {why} at {at:#x} [{hx}]')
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
        estatus, elines = analyse_entry(secs, rva)
        if not calls:
            out(f'{"PASS" if estatus == "PASS" else estatus:5} {GAME_DLL[game]:5} {label} {rva:#x}: indirect only (no direct caller)')
            for l in elines:
                out(f'      {estatus:5} {l}')
            fail += estatus == 'FAIL'
            warn += estatus == 'WARN'
            indirect += 1
            continue
        t_fail = t_warn = 0
        details = []
        if estatus == 'FAIL':
            t_fail += 1
        elif estatus == 'WARN':
            t_warn += 1
        details.extend(f'      {estatus:5} {l}' for l in elines)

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
    if not any((inst / v).exists() for k, v in ch.MODULES.items() if k in GAME_DLL):
        print(f'SKIP hook-callers: MCC not installed at {inst}')
        return 0
    bins = {k: ch.Scans((inst / v).read_bytes()) for k, v in ch.MODULES.items() if k in GAME_DLL and (inst / v).exists()}
    targets = targets_for(src, inst, bins)
    for e in extra:   # e.g. haloreach:0x59330 to see what the gate says about a known-bad target
        game, rva = e.split(':')
        targets.setdefault(game, []).append((f'extra:{rva}', int(rva, 16)))
    for game, why in EXEMPT_RUNTIME:
        print(f'EXEMPT {game:5} {why}')
    tf = tw = ts = ti = nt = 0
    for game, tl in targets.items():
        if not tl or game not in bins:
            continue
        f, w, s, i = check_module(game, bins[game].d, tl, verbose)
        tf, tw, ts, ti, nt = tf + f, tw + w, ts + s, ti + i, nt + len(tl)
    print(f'{tf} FAIL, {tw} WARN; {nt} hooked targets ({ti} indirect-only), {ts} direct call sites checked, {CUT[0]} callee walks bounded at 200 instructions')
    return 1 if tf else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
