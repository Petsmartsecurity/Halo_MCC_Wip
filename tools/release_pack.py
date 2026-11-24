"""Release packaging helpers (PLAN 6.R). Stdlib only.
  python -I release_pack.py apworld <apworld source dir> <out .apworld>
  python -I release_pack.py scan <file> [<file> ...]      neutral-binary scan, exit 1 on any finding
  python -I release_pack.py check <release dir>           validate a dist/HaloAP-release folder (gate `release-package`)

Neutral binaries: a release must not carry the builder's user name or folders (PDB path, __FILE__ strings). scan_bytes()
looks for any `<drive>:\\Users\\<name>` path (ASCII and UTF-16), the current user's name, the user profile folder and
this project's own folder names, in a binary's raw bytes."""
import json, os, pathlib, re, sys, zipfile

CONTAINER_VERSION = 7  # worlds/Files.py container_version / APWorldContainer compatible_version (checked in a test)
APWORLD_EXCLUDE_DIRS = {'__pycache__', 'test', 'tests'}
APWORLD_EXCLUDE_SUFFIX = ('.pyc', '.pyo')
RELEASE_FILES = ['HaloAP_launcher.exe', 'HaloAP.dll', 'bink2w64.dll', 'libssl-3-x64.dll', 'libcrypto-3-x64.dll',
                 'halo_mcc.apworld', 'HaloMCC-template.yaml', 'FRIENDS-SETUP.md']
BINARIES = ['HaloAP_launcher.exe', 'HaloAP.dll', 'bink2w64.dll']  # ours; the OpenSSL DLLs are a vendor's own build


def _needles(extra=()):
    """Literal strings that must not appear (lower-case). Derived from the machine, never hard-coded."""
    out = set()
    for name in (os.environ.get('USERNAME'), os.environ.get('USER'), pathlib.Path.home().name):
        if name and len(name) >= 3:
            out.add(name.lower())
    out.add('claude root')
    out.update(e.lower() for e in extra if e)
    return out


USER_PATH = re.compile(rb'[A-Za-z]:\\Users\\[^\\\x00/"\']{2,}', re.I)
WIDE_USERS = ':\\Users\\'.encode('utf-16le')  # UTF-16 text such as L"C:\Users\name\..."
# Windows' own tooling and libraries legitimately mention these profile folders; they are not a user name
BENIGN_USERS = {b'public', b'default', b'all users', b'%username%', b'<user>', b'%userprofile%'}


def scan_bytes(data, extra=()):
    """-> list of findings (strings). Empty = neutral."""
    found = []
    for m in USER_PATH.finditer(data):
        if m.group().split(b'\\')[2].lower() not in BENIGN_USERS:
            found.append('path: ' + m.group()[:120].decode('latin1'))
    pos = data.find(WIDE_USERS)
    while pos != -1:
        end = pos + len(WIDE_USERS)
        name = b''
        while end + 1 < len(data) and data[end + 1] == 0 and data[end] not in b'\\/"\'\x00' and len(name) < 64:
            name += data[end:end + 1]
            end += 2
        if len(name) >= 2 and name.lower() not in BENIGN_USERS:
            found.append('wide path: ...:\\Users\\' + name.decode('latin1'))
        pos = data.find(WIDE_USERS, pos + 2)
    low = data.lower()
    for n in sorted(_needles(extra)):
        if n.encode('utf-8') in low or n.encode('utf-16le') in low:
            found.append(f'contains {n!r}')
    return found


def pack_apworld(src, out):
    """Zip a world folder the way AP's own packager does (setup.py): <game folder>/..., manifest with the container
    fields added. No tests, no caches. Returns the manifest written."""
    src, out = pathlib.Path(src), pathlib.Path(out)
    name = src.name
    manifest = json.loads((src / 'archipelago.json').read_text(encoding='utf-8'))
    for banned in ('version', 'compatible_version'):
        if banned in manifest:
            raise SystemExit(f'source manifest must not define {banned!r} (the packager adds it)')
    manifest['compatible_version'] = CONTAINER_VERSION
    manifest['version'] = CONTAINER_VERSION
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for p in sorted(src.rglob('*')):
            rel = p.relative_to(src)
            if p.is_dir() or set(rel.parts[:-1]) & APWORLD_EXCLUDE_DIRS or p.suffix in APWORLD_EXCLUDE_SUFFIX:
                continue
            if rel.as_posix() == 'archipelago.json':
                continue
            zf.write(p, f'{name}/{rel.as_posix()}')
        zf.writestr(f'{name}/archipelago.json', json.dumps(manifest, indent=4))
    return manifest


def check_apworld(path):
    problems = []
    with zipfile.ZipFile(path) as zf:
        names = zf.namelist()
        if 'halo_mcc/__init__.py' not in names:
            problems.append('apworld has no halo_mcc/__init__.py')
        bad = [n for n in names if '__pycache__' in n or '/test/' in n or n.endswith(('.pyc', '.pyo'))]
        if bad:
            problems.append(f'apworld carries test/cache files: {bad[:3]}')
        if any(n.startswith('/') or '\\' in n or '..' in n for n in names):
            problems.append('apworld has unsafe member names')
        try:
            m = json.loads(zf.read('halo_mcc/archipelago.json'))
        except KeyError:
            return problems + ['apworld has no halo_mcc/archipelago.json']
        if m.get('game') != 'Halo The Master Chief Collection':
            problems.append(f'apworld game is {m.get("game")!r}')
        if m.get('compatible_version') != CONTAINER_VERSION:
            problems.append('apworld manifest has no/old compatible_version')
        if not re.fullmatch(r'\d+\.\d+\.\d+', str(m.get('world_version', ''))):
            problems.append(f'world_version {m.get("world_version")!r} must be three integers (AP tuplize_version)')
        for n in names:
            if n.endswith('.py') and scan_bytes(zf.read(n)):
                problems.append(f'apworld source {n} carries a local path / user name')
    return problems


def check_release(d):
    d = pathlib.Path(d)
    problems = [f'missing {f}' for f in RELEASE_FILES if not (d / f).is_file()]
    if problems:
        return problems
    for b in BINARIES:
        problems += [f'{b}: {f}' for f in scan_bytes((d / b).read_bytes())]
    problems += check_apworld(d / 'halo_mcc.apworld')
    tpl = (d / 'HaloMCC-template.yaml').read_text(encoding='utf-8-sig')
    for need in ('kill_milestone_interval', 'kill_milestone_max_percent', 'kill_milestone_progression_percent',
                 'kill_infection_interval', 'game: Halo The Master Chief Collection'):
        if need not in tpl:
            problems.append(f'template lacks {need}')
    for hidden in ('h2_enabled', 'h2_final_mission'):
        if hidden in tpl:
            problems.append(f'template exposes experimental option {hidden}')
    if scan_bytes((d / 'FRIENDS-SETUP.md').read_bytes()) or scan_bytes(tpl.encode('utf-8')):
        problems.append('docs/template carry a local path / user name')
    return problems


def main(argv):
    if len(argv) >= 3 and argv[0] == 'apworld':
        print(json.dumps(pack_apworld(argv[1], argv[2])))
        return 0
    if len(argv) >= 2 and argv[0] == 'scan':
        bad = 0
        for f in argv[1:]:
            for finding in scan_bytes(pathlib.Path(f).read_bytes()):
                print(f'{f}: {finding}')
                bad += 1
        print('scan: neutral' if not bad else f'scan: {bad} finding(s)')
        return 1 if bad else 0
    if len(argv) == 2 and argv[0] == 'check':
        problems = check_release(argv[1])
        for p in problems:
            print('PROBLEM', p)
        print('release-package: ok' if not problems else f'release-package: {len(problems)} problem(s)')
        return 1 if problems else 0
    raise SystemExit(__doc__)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
