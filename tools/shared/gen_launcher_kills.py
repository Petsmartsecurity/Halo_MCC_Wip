"""Game-parametric generator of the launcher's kill-tracking tables (PLAN 5.3, ADR-001, ADR-009, step 8.KILL.0).
A game is a `GameSpec` (campaign order, generated-file header, table function name, hostile-variant rule); the per-game
wrapper (tools/h1/gen_launcher_kills.py for CE) builds its spec and calls main(). A new game is a spec + a catalog, not a rewrite.
Input per game: kill_catalog.json, variants.json, variant_teams.json, kill_basis.json -> Data/<kill map>.h (usage and --check: see the wrapper).
Per mission: mission_no (campaign order; the launcher's id formula takes game and mission_no, kill_tracker.h MilestoneId),
hostile catalog squads (enc, sq; not used for counting any more), species -> location id, variant tag index -> species,
the measured per-run basis (kill_basis.json: Normal counted kills, swarm max; 0 = no data), and the hostile countable variant
tag indices that gate every counted kill (ADR-003 amendment 2). Retired entries and kill_counts entries (no ID) are skipped."""
import json, pathlib, sys
from typing import Callable, NamedTuple


class GameSpec(NamedTuple):
    campaign: list            # mission codes in campaign order (mission_no = index + 1)
    header: str               # first line of the generated file (names the wrapper that wrote it)
    hostile_variants: Callable  # variant_teams[mission] -> sorted hostile countable tag indices
    fn_name: str = 'GetKillTables'   # the accessor the file defines (CE: GetKillTables, kept for byte-identical output)
    # 8.H3.K: the DLL decides hostility itself (gen3 team + character rule, ADR-010) and sends only hostile events: the generated
    # tables then carry `dllHostile = true` and no variant list (the launcher counts every event of the mission, once per actor handle).
    dll_hostile: bool = False
    basis_comment: str = 'measured Normal kills in one complete run (tools/h1/kill_basis.py), measured infection-form max (0 = no data: no infection checks)'


def build(spec, catalog, variants, variant_teams, basis):
    """-> {mission: {'no': mission_no, 'squads': [(enc, sq)], 'species': [(name, id)],
    'variants': [(tag index, species)], 'hostile_variants': [tag index]}} with every list sorted."""
    out = {m: {'no': spec.campaign.index(m) + 1, 'squads': set(), 'species': [], 'variants': [], 'hostile_variants': [], 'basis': basis[m]['basis'], 'swarm': basis[m]['swarm_basis']} for m in spec.campaign}
    for e in catalog.values():
        if e.get('retired'):
            continue
        t = out.get(e['mission'])
        if t is None:
            raise SystemExit(f"unknown mission in catalog: {e['mission']}")
        if e['kind'] == 'squad':
            t['squads'].add((e['encounter'], e['squad']))
        elif e['kind'] == 'species':
            t['species'].append((e['species'], e['id']))
    for m, t in out.items():
        t['squads'] = sorted(t['squads'])
        t['species'].sort()
        if len({s for s, _ in t['species']}) != len(t['species']):
            raise SystemExit(f'duplicate species location in {m}')
        t['variants'] = sorted((int(k), v) for k, v in variants.get(m, {}).items())
        t['hostile_variants'] = spec.hostile_variants(variant_teams[m])
    return out


def render(spec, data):
    L = [spec.header, '#pragma once\n#include "kill_tracker.h"\n\nnamespace haloap {\n\n',
         f'inline const KillTables& {spec.fn_name}() {{\n    static const KillTables tables = {{\n']
    for m in spec.campaign:
        t = data[m]
        L.append(f'        {{"{m}", {{\n')
        L.append(f'            {t["no"]},  // mission_no (milestone IDs are a formula of it: kill_tracker.h)\n')
        L.append('            // hostile squads (encounter, squad)\n            {')
        L.append(', '.join('{%d, %d}' % s for s in t['squads']))
        L.append('},\n            // species (name, location id)\n            {')
        L.append(', '.join('{"%s", %dLL}' % s for s in t['species']))
        L.append('},\n            // variant tag index -> species\n            {')
        L.append(', '.join('{%d, "%s"}' % s for s in t['variants']))
        L.append('},\n            // hostile countable variant tag indices: only these deaths/erases count as kills\n            {')
        L.append(', '.join(str(v) for v in t['hostile_variants']))
        L.append('},\n            // ' + spec.basis_comment + '\n')
        L.append('            %d, %d%s\n        }},\n' % (t['basis'], t['swarm'], ', true' if spec.dll_hostile else ''))
    L.append('    };\n    return tables;\n}\n\n}  // namespace haloap\n')
    return ''.join(L).encode('utf-8')


def main(spec, argv, doc):
    """argv: <kill_catalog.json> <variants.json> <variant_teams.json> <kill_basis.json> <kill_map.h> [--check];
    --check exits 1 if the committed output differs from what would be generated (gate)."""
    check = '--check' in argv
    args = [a for a in argv if a != '--check']
    if len(args) != 5:
        raise SystemExit(doc)
    cat_path, var_path, teams_path, basis_path, out_path = map(pathlib.Path, args)
    load = lambda p: json.loads(p.read_text(encoding='utf-8'))
    return write_or_check(out_path, render(spec, build(spec, load(cat_path), load(var_path), load(teams_path), load(basis_path))), check)


def write_or_check(out_path, text, check):
    """The shared --check tail: 1 if the committed file differs (or is missing), else 0; without --check it writes the file."""
    script = pathlib.Path(sys.argv[0]).name
    if check:
        if not out_path.exists() or out_path.read_bytes() != text:
            print(f'DRIFT: {out_path} is stale; run {script} without --check')
            return 1
        print(f'ok: {out_path.name} up to date')
        return 0
    out_path.write_bytes(text)
    print(f'wrote {out_path}')
    return 0
