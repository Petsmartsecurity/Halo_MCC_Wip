"""Gate: hard-coded game RVAs in the mod must be listed in data/hardcoded_offsets.json, and that manifest must
have been re-verified for the installed build. Usage: python -I check_hardcoded_offsets.py <mcc_ap_src> <manifest> <mcc_install>
New code must not add offsets (mcc-ap-expert rule 1). Existing ones are tracked here so an MCC update can't
silently break them after the fingerprint baseline is rewritten."""
import json, pathlib, re, sys

DECL = re.compile(r'(?:constexpr|static const|const)\s+(?:size_t|uintptr_t|uint32_t|uint64_t|DWORD)\s+(\w+)\s*=\s*(0x[0-9A-Fa-f]{4,})')

def found(src):
    out = {}
    for f in sorted(pathlib.Path(src).rglob('*.cpp')):
        if {'minhook', 'thirdparty'} & set(f.parts):
            continue
        for name, val in DECL.findall(f.read_text(encoding='utf-8', errors='replace')):
            if not name.startswith('kBit'):
                out[f'{f.name}:{name}'] = val.lower()
    return out

def main(src, manifest, inst):
    m = json.loads(pathlib.Path(manifest).read_text(encoding='utf-8'))
    build = (pathlib.Path(inst) / 'build_tag.txt').read_text().split()[0]
    have, want = found(src), {k: v['value'].lower() for k, v in m['offsets'].items()}
    errors = [f'untracked offset {k}={v}' for k, v in have.items() if k not in want]
    errors += [f'offset changed in source {k}: {want[k]} -> {have[k]}' for k in have if k in want and have[k] != want[k]]
    errors += [f'manifest lists removed offset {k}' for k in want if k not in have]
    if m['verified_build'] != build:
        errors.append(f'manifest verified for {m["verified_build"]}, installed is {build}: re-verify every offset')
    for e in errors:
        print('FAIL', e)
    print(f'{len(errors)} error(s); {len(have)} tracked offsets, build {build}')
    return len(errors)

if __name__ == '__main__':
    sys.exit(1 if main(*sys.argv[1:4]) else 0)
