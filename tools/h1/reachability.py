"""Fold Phase 4 telemetry logs into per-check reachability (PLAN 4.3).
Usage: python -I reachability.py <telemetry_dir> <kill_catalog.json> <variants.json> <out reachability.json>
A catalog check is:
  seen      - the telemetry shows it would have fired (squad wiped / encounter cleared / milestone reached / species killed)
  partial   - its squad or encounter had deaths, but it was never fully wiped/cleared
  not_seen  - nothing in that squad/encounter ever died
Missions with no telemetry at all are reported as `untested` (no status per check)."""
import json, pathlib, sys
from collections import defaultdict

def load_events(tele_dir):
    for p in sorted(pathlib.Path(tele_dir).glob('*.jsonl')):
        for n, line in enumerate(p.read_text(encoding='utf-8').splitlines(), 1):
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                print(f'WARN {p.name}:{n}: not JSON, skipped', file=sys.stderr)

def fold(events, catalog, variant_species=None):
    """variant_species: {mission: {tag_index_str: species}} from variant_index.py."""
    deaths = defaultdict(int)          # (mission, enc, sq) -> real deaths
    wiped = set()                      # (mission, enc, sq) seen with living == 0 after spawning
    alive = {}                         # (mission, enc, sq) -> last living count
    species_killed = defaultdict(set)  # mission -> species names (resolved by the caller's variant map)
    kills = defaultdict(int)           # mission -> real deaths
    missions_seen = set()
    variant_species = variant_species or {}
    last = None                        # key of the death/erase the next `squad` line reports on, and its kind
    for e in events:
        ev, m = e.get('ev'), e.get('mission')
        if m:
            missions_seen.add(m)
        if ev in ('death', 'erase'):
            key = (m, e.get('enc'), e.get('sq'))
            last = (key, ev)
            if ev == 'death':
                deaths[key] += 1
                kills[m] += 1
                sp = variant_species.get(m, {}).get(str(e.get('variant')))
                if sp:
                    species_killed[m].add(sp)
        elif ev == 'squad':
            key = (m, e.get('enc'), e.get('sq'))
            alive[key] = e.get('living', 1)
            # the in-game check fires only when a *death* empties the squad; an erase emptying it doesn't count
            if (e.get('spawned', 0) > 0 and e.get('living', 1) == 0 and last == (key, 'death')):
                wiped.add(key)
    out = {}
    enc_squads = defaultdict(list)
    for k, v in catalog.items():
        if k.startswith('_') or v.get('retired'):
            continue
        if v['kind'] == 'squad':
            enc_squads[(v['mission'], v['encounter'])].append(v['squad'])
    for k, v in catalog.items():
        if k.startswith('_') or v.get('retired'):
            continue
        m = v['mission']
        if m not in missions_seen:
            out[k] = 'untested'
            continue
        kind = v['kind']
        if kind == 'squad':
            key = (m, v['encounter'], v['squad'])
            out[k] = 'seen' if key in wiped else ('partial' if deaths[key] else 'not_seen')
        elif kind == 'encounter':
            squads = enc_squads[(m, v['encounter'])]
            died = [q for q in squads if deaths[(m, v['encounter'], q)]]
            if not died:
                out[k] = 'not_seen'
            else:
                # cleared = every squad that had any deaths ended wiped (squads that never spawned don't block)
                out[k] = 'seen' if all((m, v['encounter'], q) in wiped for q in died) else 'partial'
        elif kind == 'milestone':
            out[k] = 'seen' if kills[m] >= v['threshold'] else 'not_seen'
        elif kind == 'species':
            out[k] = 'seen' if v['species'] in species_killed[m] else 'not_seen'
    return out, {m: kills[m] for m in sorted(missions_seen)}

if __name__ == '__main__':
    tele, cat_path, var_path, out_path = sys.argv[1:5]
    catalog = json.loads(pathlib.Path(cat_path).read_text(encoding='utf-8'))
    variants = json.loads(pathlib.Path(var_path).read_text(encoding='utf-8'))
    result, kills = fold(load_events(tele), catalog, variants)
    pathlib.Path(out_path).write_bytes((json.dumps(result, indent=1, sort_keys=True) + '\n').encode('utf-8'))
    from collections import Counter
    print('kills per mission:', kills)
    print(dict(Counter(result.values())))
