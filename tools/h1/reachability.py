"""Fold Phase 4 telemetry logs into per-check reachability (PLAN 4.3).
Usage: python -I reachability.py <telemetry_dir> <kill_catalog.json> <variants.json> <variant_teams.json> <out reachability.json> [--difficulty <name>]
A catalog check is:
  seen      - the telemetry shows it would have fired (squad wiped / encounter living==0 after a kill / milestone reached /
              species killed). A "kill" is a death or an erase (script despawn, QUESTIONS #9) in a catalog (hostile)
              squad, minus scripted unit_kill deaths; milestones use distinct actor handles per gen.
  partial   - its squad or encounter had deaths, but it was never fully wiped/cleared
  not_seen  - nothing in that squad/encounter ever died
IMPORTANT (ADR-003 amendment 2): per-squad/encounter `seen`/`partial` use the (enc, sq) the actor had AT DEATH TIME.
CE scripts migrate actors (ai_migrate) into other, often empty, squads, so a kill can be attributed to its destination
squad (or to -1/-1), not the squad it spawned in. Squad/encounter checks therefore need origin tracking (remember each
actor handle's spawn squad) before they can be trusted; milestones and species do not: they use `counted_kills`, the
kills by actor VARIANT (hostile countable variant of the mission, deaths + erases, minus scripted unit_kill, unique by
actor handle per mission run), which is exactly what the launcher's KillTracker counts.
`swarm` lines (Flood infection-form deaths, PLAN 5.7, log-only) are ignored by fold(): they never make a mission "seen", never
end a pipe drop, and count toward nothing. swarm_kills() folds them separately into `_swarm_kills`.
The output also has `_counted_kills`: {mission: unique counted kills across the logs} (not a check).
Difficulty (PLAN 5.5): the fold covers ONE difficulty (default normal; `--difficulty <name>` picks another). A run is the events
of one mission_load; its difficulty is that line's `difficulty` field, and a log without the field is Normal (difficulty.py).
Runs of other difficulties are left out, so a friend's Legendary log never changes the Normal numbers.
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

def fold(events, catalog, variant_species=None, hostile_variants=None):
    """variant_species: {mission: {tag_index_str: species}} from variant_index.py.
    hostile_variants: {mission: set/list of hostile countable variant tag indices} (build_catalog.hostile_variants).
    Returns (statuses, kills) where kills = {mission: {'raw': deaths in catalog squads, 'unique': distinct actor handles
    in catalog squads (the OLD, squad-gated rule), 'counted': distinct actor handles by the actor-variant rule}}.
    `counted` is what the launcher counts (ADR-003 amendment 2); squad statuses still use the death-time squad."""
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
    cuniq = defaultdict(set)           # mission -> {(file, gen, ah)} counted by actor variant (the launcher's rule)
    hv = {m: set(v) for m, v in (hostile_variants or {}).items()}
    missions_seen = set()
    disconnected = set()               # missions with a pipe drop between mission_load and mission_end
    open_missions = {}                 # (file, gen) -> mission, from mission_load until mission_end
    pending_drop = {}                  # file -> missions open at a pipe drop, voided if that file logs anything later
    variant_species = variant_species or {}
    last = None                        # key of the death/erase the next `squad` line reports on, and its kind
    anon = 0
    for e in events:
        ev, m = e.get('ev'), e.get('mission')
        if ev == 'swarm':  # log-only (PLAN 5.7): not evidence for any check, mission presence or pipe state
            continue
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
            ah = e.get('ah')
            if ah is None:
                anon += 1
                ah = ('anon', anon)
            if counted and e.get('variant') in hv.get(m, ()):
                cuniq[m].add((gk, ah))
                # species checks follow the launcher: any counted kill of that variant, whatever its squad (5.6 QA)
                sp = variant_species.get(m, {}).get(str(e.get('variant')))
                if sp:
                    species_killed[m].add(sp)
            if counted and key in cat_squads:
                deaths[key] += 1
                raw[m] += 1
                uniq[m].add((gk, ah))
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
    return out, {m: {'raw': raw[m], 'unique': len(uniq[m]), 'counted': len(cuniq[m])} for m in sorted(missions_seen)}

def swarm_kills(events):
    """Unique Flood infection-form deaths per mission run (log-only data, PLAN 5.7). A run is one (file, gen), i.e. one
    mission_load; a checkpoint revert stays in the same run, so a swarm form that dies twice in one run counts once per
    unit handle. Returns {mission: {'runs': runs with a swarm death, 'max': largest per-run count, 'total': sum over runs,
    'by_variant': {variant tag index: largest per-run count}}}. Lines without a mission or a unit handle are skipped."""
    per_run = defaultdict(set)  # (mission, file, gen) -> {unit handle}
    per_variant = defaultdict(set)  # (mission, file, gen, variant) -> {unit handle}
    for e in events:
        if e.get('ev') != 'swarm' or not e.get('mission') or not e.get('unit'):
            continue
        if int(str(e.get('ekf', '0')), 0) & 0x20:  # scripted unit_kill (QA 5.7 m1): not counted, like CE kills
            continue
        run = (e['mission'], e.get('_file'), e.get('gen'))
        per_run[run].add(e['unit'])
        per_variant[run + (e.get('variant'),)].add(e['unit'])
    out = {}
    for (m, _f, _g), units in per_run.items():
        o = out.setdefault(m, {'runs': 0, 'max': 0, 'total': 0, 'by_variant': {}})
        o['runs'] += 1
        o['total'] += len(units)
        o['max'] = max(o['max'], len(units))
    for (m, _f, _g, var), units in per_variant.items():
        bv = out[m]['by_variant']
        bv[str(var)] = max(bv.get(str(var), 0), len(units))
    return {m: out[m] for m in sorted(out)}

if __name__ == '__main__':
    argv = sys.argv[1:]
    want_diff = 'normal'
    if '--difficulty' in argv:
        i = argv.index('--difficulty')
        want_diff = argv[i + 1].lower()
        del argv[i:i + 2]
    tele, cat_path, var_path, teams_path, out_path = argv[:5]
    sys.path.insert(0, str(pathlib.Path(__file__).parent))
    from build_catalog import hostile_variants
    from difficulty import filter_events
    teams = json.loads(pathlib.Path(teams_path).read_text(encoding='utf-8'))
    catalog = json.loads(pathlib.Path(cat_path).read_text(encoding='utf-8'))
    variants = json.loads(pathlib.Path(var_path).read_text(encoding='utf-8'))
    events = filter_events(list(load_events(tele)), want_diff)
    result, kills = fold(events, catalog, variants, {m: hostile_variants(t) for m, t in teams.items()})
    result['_swarm_kills'] = swarm_kills(events)  # log-only, per mission run (PLAN 5.7); not a check
    result['_counted_kills'] = {m: k['counted'] for m, k in kills.items()}  # per mission, by actor variant (ADR-003 am. 2)
    pathlib.Path(out_path).write_bytes((json.dumps(result, indent=1, sort_keys=True) + '\n').encode('utf-8'))
    from collections import Counter
    print('kills per mission (raw deaths / unique in squads / counted by variant):',
          {m: f"{k['raw']}/{k['unique']}/{k['counted']}" for m, k in kills.items()})
    print(dict(Counter(v for k, v in result.items() if not k.startswith('_'))))
