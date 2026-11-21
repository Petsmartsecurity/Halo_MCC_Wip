"""Fold Phase 4 telemetry logs into per-check reachability (PLAN 4.3).
Usage: python -I reachability.py <telemetry_dir> <kill_catalog.json> <variants.json> <out reachability.json>
A catalog check is:
  seen      - the telemetry shows it would have fired (squad wiped / encounter living==0 after a kill / milestone reached /
              species killed). A "kill" is a death or an erase (script despawn, QUESTIONS #9) in a catalog (hostile)
              squad, minus scripted unit_kill deaths; milestones use distinct actor handles per gen.
  partial   - its squad or encounter had deaths, but it was never fully wiped/cleared
  not_seen  - nothing in that squad/encounter ever died
Missions with no telemetry, or whose pipe dropped between mission_load and mission_end with the same log carrying on
afterwards, are `untested`. A drop as the log's last event is the player quitting: the mission keeps its partial data."""
import json, pathlib, sys
from collections import defaultdict

def load_events(tele_dir):
    for p in sorted(pathlib.Path(tele_dir).glob('*.jsonl')):
        for n, line in enumerate(p.read_text(encoding='utf-8').splitlines(), 1):
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
                if isinstance(e, dict):
                    e['_file'] = p.name
                yield e
            except json.JSONDecodeError:
                print(f'WARN {p.name}:{n}: not JSON, skipped', file=sys.stderr)

def fold(events, catalog, variant_species=None):
    """variant_species: {mission: {tag_index_str: species}} from variant_index.py.
    Returns (statuses, kills) where kills = {mission: {'raw': deaths in catalog squads, 'unique': distinct actor handles}}.
    Only deaths in catalog (hostile) squads count; milestones use the unique-ah number."""
    cat_squads = set()
    enc_squads = defaultdict(list)
    for k, v in catalog.items():
        if k.startswith('_') or v.get('retired'):
            continue
        if v['kind'] == 'squad':
            cat_squads.add((v['mission'], v['encounter'], v['squad']))
            enc_squads[(v['mission'], v['encounter'])].append(v['squad'])
    deaths = defaultdict(int)          # (mission, enc, sq) -> deaths in a catalog squad
    wiped = set()                      # (mission, enc, sq) squad emptied by a death
    enc_clear = set()                  # (mission, enc) a death showed el == 0 and et > 0
    species_killed = defaultdict(set)  # mission -> species of catalog-squad deaths
    raw = defaultdict(int)             # mission -> deaths in catalog squads
    uniq = defaultdict(set)            # mission -> {(file, gen, ah)} (deaths without ah count individually)
    missions_seen = set()
    disconnected = set()               # missions with a pipe drop between mission_load and mission_end
    open_missions = {}                 # (file, gen) -> mission, from mission_load until mission_end
    pending_drop = {}                  # file -> missions open at a pipe drop, voided if that file logs anything later
    variant_species = variant_species or {}
    last = None                        # key of the death/erase the next `squad` line reports on, and its kind
    anon = 0
    for e in events:
        ev, m = e.get('ev'), e.get('mission')
        if m:
            missions_seen.add(m)
        gk = (e.get('_file'), e.get('gen'))
        # a pipe drop only loses data if the same log carries on afterwards; a drop as the log's last word is a quit
        if e.get('_file') in pending_drop:
            disconnected.update(pending_drop.pop(e.get('_file')))
        if ev == 'mission_load':
            open_missions[gk] = m
        elif ev == 'mission_end':
            open_missions.pop(gk, None)
        elif ev == 'pipe' and e.get('state') == 'disconnected':
            drop = {om for ok, om in open_missions.items() if ok[0] == e.get('_file') and om}
            if drop:
                pending_drop[e.get('_file')] = drop
            for ok in [o for o in open_missions if o[0] == e.get('_file')]:
                del open_missions[ok]
        elif ev in ('death', 'erase'):
            key = (m, e.get('enc'), e.get('sq'))
            # a scripted unit_kill (unit kill flag 0x20; 0xff = unreadable) is not a player kill (QUESTIONS #5)
            ekf = e.get('ekf', 0)
            try:
                ekf = int(ekf, 16) if isinstance(ekf, str) else int(ekf or 0)
            except ValueError:
                ekf = 0xFF
            if ev == 'death' and ekf != 0xFF and ekf & 0x20:
                ev = 'scripted'
            # an erase (script despawn) of a hostile actor counts as a kill, like the launcher does (QUESTIONS #9)
            counted = ev in ('death', 'erase')
            last = (key, counted)
            if counted and key in cat_squads:
                deaths[key] += 1
                raw[m] += 1
                ah = e.get('ah')
                if ah is None:
                    anon += 1
                    ah = ('anon', anon)
                uniq[m].add((gk, ah))
                sp = variant_species.get(m, {}).get(str(e.get('variant')))
                if sp:
                    species_killed[m].add(sp)
                if e.get('el') == 0 and (e.get('et') or 0) > 0:
                    enc_clear.add((m, e.get('enc')))
        elif ev == 'squad':
            key = (m, e.get('enc'), e.get('sq'))
            # the check fires when a counted death or erase empties the squad; a scripted unit_kill doesn't count
            if (e.get('spawned', 0) > 0 and e.get('living', 1) == 0 and last == (key, True)):
                wiped.add(key)
    out = {}
    for k, v in catalog.items():
        if k.startswith('_') or v.get('retired') or v['kind'] == 'kill_counts':  # counts: data, not a check
            continue
        m = v['mission']
        if m not in missions_seen or m in disconnected:
            out[k] = 'untested'
            continue
        kind = v['kind']
        if kind == 'squad':
            key = (m, v['encounter'], v['squad'])
            out[k] = 'seen' if key in wiped else ('partial' if deaths[key] else 'not_seen')
        elif kind == 'encounter':
            if (m, v['encounter']) in enc_clear:
                out[k] = 'seen'
            elif any(deaths[(m, v['encounter'], q)] for q in enc_squads[(m, v['encounter'])]):
                out[k] = 'partial'
            else:
                out[k] = 'not_seen'
        elif kind == 'milestone':
            out[k] = 'seen' if len(uniq[m]) >= v['threshold'] else 'not_seen'
        elif kind == 'species':
            out[k] = 'seen' if v['species'] in species_killed[m] else 'not_seen'
    return out, {m: {'raw': raw[m], 'unique': len(uniq[m])} for m in sorted(missions_seen)}

if __name__ == '__main__':
    tele, cat_path, var_path, out_path = sys.argv[1:5]
    catalog = json.loads(pathlib.Path(cat_path).read_text(encoding='utf-8'))
    variants = json.loads(pathlib.Path(var_path).read_text(encoding='utf-8'))
    result, kills = fold(load_events(tele), catalog, variants)
    pathlib.Path(out_path).write_bytes((json.dumps(result, indent=1, sort_keys=True) + '\n').encode('utf-8'))
    from collections import Counter
    print('kills per mission (raw deaths / unique actors):', {m: f"{k['raw']}/{k['unique']}" for m, k in kills.items()})
    print(dict(Counter(result.values())))
