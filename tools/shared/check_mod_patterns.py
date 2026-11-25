"""Verify every hook signature in the mod's C++ matches exactly once in the module that hook scans.
Usage: python -I check_mod_patterns.py <mcc_ap_src> <mcc_install>
Exit 1 if any pattern isn't exactly-once in its target module. KNOWN_AMBIGUOUS (WARN instead of FAIL) is empty
since PLAN 2.3 / ADR-002; an entry may only be added together with an ADR."""
import pathlib, re, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import sigscan

MODULES = {'halo1': 'halo1/halo1.dll', 'halo2': 'halo2/halo2.dll', 'halo3': 'halo3/halo3.dll',
           'halo3odst': 'halo3odst/halo3odst.dll', 'haloreach': 'haloreach/haloreach.dll',
           'halo4': 'halo4/halo4.dll', 'exe': 'MCC/Binaries/Win64/MCC-Win64-Shipping.exe'}
TOKEN = r'(?:[0-9A-Fa-f]{2}|\?\??)'
STR_PAT = re.compile(r'"(%s(?: +%s){3,} *)"' % (TOKEN, TOKEN))          # "48 8B ? ..." (>= 4 tokens)
ARR_PAT = re.compile(r'(\w+)\[\]\s*=\s*\{([^}]*)\};\s*static const char (\w+)\[\]\s*=\s*((?:"[x?]*"\s*(?://[^\n]*)?\s*)+);')
KNOWN_AMBIGUOUS = set()  # PLAN 2.3 resolved both (ADR-002); add (file, module) only with an ADR
SCAN_LIMIT = 200

def join_literals(text):
    """Join C++ adjacent string literals, including across line comments."""
    return re.sub(r'"\s*(?://[^\n]*)?\s*\n\s*"', '', text)

def target_module(text):
    """A hook file scans halo1.dll / halo2.dll if it asks for it; otherwise the MCC exe (GetModuleHandleA(nullptr))."""
    mods = set()
    if re.search(r'GetModuleHandle[AW]?\(\s*L?"halo1\.dll"', text): mods.add('halo1')
    # halo2.dll by name, also through GetModuleHandleExA(flags, "halo2.dll", &h)
    if re.search(r'GetModuleHandle\w*\([^;]*?"halo2\.dll"', text): mods.add('halo2')
    if re.search(r'GetModuleHandle\w*\([^;]*?"halo3\.dll"', text): mods.add('halo3')
    if re.search(r'GetModuleHandle[AW]?\(\s*(?:nullptr|NULL|0)\s*\)', text): mods.add('exe')
    return mods

def signatures(text):
    """Yield (signature string, kind) for string-literal and byte-array+mask signatures."""
    for s in STR_PAT.findall(join_literals(text)):
        yield ' '.join(s.split()), 'str'
    for _, body, _, mask_src in ARR_PAT.findall(text):
        body = re.sub(r'//[^\n]*', '', body)
        bytes_ = [int(b, 16) for b in re.findall(r'0x([0-9A-Fa-f]{1,2})', body)]
        mask = ''.join(re.findall(r'"([x?]*)"', mask_src))
        if len(mask) != len(bytes_):
            raise ValueError(f'byte-array signature and mask lengths differ ({len(bytes_)} vs {len(mask)})')
        yield ' '.join('%02X' % b if m == 'x' else '?' for b, m in zip(bytes_, mask)), 'arr'

def main(src, inst):
    inst = pathlib.Path(inst)
    bins = {k: (inst / v).read_bytes() for k, v in MODULES.items() if (inst / v).exists()}
    fails = 0
    for f in sorted(pathlib.Path(src).rglob('*.cpp')):
        if {'minhook', 'thirdparty', 'tests'} & set(f.parts):  # tests use byte-looking literals as scan inputs
            continue
        text = f.read_text(encoding='utf-8', errors='replace')
        sigs = list(signatures(text))
        if not sigs:
            continue
        mods = target_module(text)
        for sig, kind in sigs:
            # files touching both modules: the signature belongs to whichever module it hits
            counts = {m: len(sigscan.scan(bins[m], sig, limit=SCAN_LIMIT)) for m in mods or {'exe'}}
            hit = {m: n for m, n in counts.items() if n}
            if len(hit) == 1 and list(hit.values())[0] == 1:
                status = 'OK'
            elif not hit:
                status = 'MISSING'
            elif all((f.name, m) in KNOWN_AMBIGUOUS for m in hit):
                status = 'WARN'
            else:
                status = 'AMBIGUOUS'
            fails += status in ('MISSING', 'AMBIGUOUS')
            print(f'{status:9} {f.name:26} {kind} {counts}  {sig[:44]}')
    print(f'{fails} failing signature(s)')
    return fails

if __name__ == '__main__':
    sys.exit(1 if main(sys.argv[1], sys.argv[2]) else 0)
