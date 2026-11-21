"""Gate: a kill catalog is append-only. Usage: python -I check_catalog.py <game_tools_dir> <actors.json> <catalog.json>
Fails if (1) rebuilding from actors.json would change the committed catalog, or (2) any key in the catalog at
git HEAD is missing now or has a different ID. Retiring a key is allowed; removing or renumbering never is."""
import importlib, json, pathlib, subprocess, sys

def head_version(path):
    rel = pathlib.Path(path).resolve()
    root = subprocess.run(['git', '-C', str(rel.parent), 'rev-parse', '--show-toplevel'],
                          capture_output=True, text=True).stdout.strip()
    if not root:
        return None
    r = subprocess.run(['git', '-C', root, 'show', f'HEAD:{rel.relative_to(pathlib.Path(root).resolve()).as_posix()}'],
                       capture_output=True)
    return json.loads(r.stdout.decode('utf-8')) if r.returncode == 0 else None

def main(tools_dir, actors_path, cat_path):
    sys.path.insert(0, tools_dir)
    bc = importlib.import_module('build_catalog')
    cat = json.loads(pathlib.Path(cat_path).read_text(encoding='utf-8'))
    actors = json.loads(pathlib.Path(actors_path).read_text(encoding='utf-8'))
    errors = []
    if bc.build(actors, cat) != cat:
        errors.append('catalog is stale: rerun build_catalog.py and commit')
    head = head_version(cat_path)
    if head is None:
        print('WARN no committed catalog at HEAD yet; append-only check skipped')
    else:
        for k, v in head.items():
            if k not in cat:
                errors.append(f'key removed: {k}')
            elif 'id' in v and cat[k].get('id') != v['id']:  # kill_counts entries have no ID
                errors.append(f'ID changed: {k} {v["id"]} -> {cat[k].get("id")}')
    for e in errors[:10]:
        print('FAIL', e)
    located = [v for v in cat.values() if 'id' in v]  # kill_counts entries carry no ID (ADR-001 Amendment A)
    n = sum(1 for v in located if not v.get('retired'))
    print(f'{len(errors)} error(s); {n} live checks, {len(located) - n} retired')
    return len(errors)

if __name__ == '__main__':
    sys.exit(1 if main(*sys.argv[1:4]) else 0)
