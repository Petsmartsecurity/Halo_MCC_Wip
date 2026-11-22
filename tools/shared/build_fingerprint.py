"""Fingerprint the installed MCC build (build_tag + sha256 of every game module) and diff against a baseline.
Usage: python -I build_fingerprint.py <mcc_install> [baseline.json] [--write]
Exit 2 if any module changed vs baseline: every offset/pattern for that game must be re-verified."""
import hashlib, json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from check_mod_patterns import MODULES  # noqa

def fingerprint(inst):
    inst = pathlib.Path(inst)
    out = {'build_tag': (inst / 'build_tag.txt').read_text().split()[0]}
    for k, rel in MODULES.items():
        p = inst / rel
        if p.exists():
            out[k] = {'size': p.stat().st_size, 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()}
    # Halo CE campaign maps: kill counting keys on their actor-variant tag indices (PLAN 5.6, QA Major)
    for p in sorted((inst / 'halo1' / 'maps').glob('[a-d][1-5]0.map')):
        out['h1map:' + p.stem] = {'size': p.stat().st_size, 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()}
    # Halo 2 campaign maps (00a..08b; MP maps / shared*.map excluded) - tools/h2/maplib.py depends on their layout
    for p in sorted((inst / 'halo2' / 'h2_maps_win64_dx11').glob('[0-9][0-9][ab]_*.map')):
        out['h2map:' + p.stem] = {'size': p.stat().st_size, 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()}
    return out

if __name__ == '__main__':
    fp = fingerprint(sys.argv[1])
    base = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 and not sys.argv[2].startswith('--') else None
    if '--write' in sys.argv and base:
        base.write_text(json.dumps(fp, indent=1)); print('baseline written', fp['build_tag']); sys.exit(0)
    if base and base.exists():
        old = json.loads(base.read_text())
        changed = sorted(k for k in set(fp) | set(old) if fp.get(k) != old.get(k))
        print('CHANGED: ' + ', '.join(changed) if changed else f'unchanged ({fp["build_tag"]})')
        sys.exit(2 if changed else 0)
    print(json.dumps(fp, indent=1))
