"""Build the append-only CE kill-check catalog (ADR-001) from data/h1/actors.json.
Usage: python -I build_catalog.py <actors.json> <kill_catalog.json>   (reads + rewrites the catalog)"""
import json, pathlib, sys

CAMPAIGN = ['a10', 'a30', 'a50', 'b30', 'b40', 'c10', 'c20', 'c40', 'd20', 'd40']
HOSTILE = {'covenant', 'flood', 'sentinel'}  # 'unused6' (marine_suicidal, c10) is deliberately non-hostile
KILL_BASE, GAME_CE = 1_000_000_000, 1
BLOCKS = {'encounter': (0, 999), 'squad': (1000, 8999), 'milestone': (9000, 9999), 'species': (9000, 9999)}
# 'milestone' (threshold) entries are RETIRED (ADR-001 Amendment A): none are generated any more, old ones stay forever.
# Milestone IDs are a formula of (mission, kill count), not catalog entries. 'kill_counts' entries carry the
# per-mission hostile enemy counts and have NO id; consumers must skip them when listing locations.
NO_ID_KINDS = {'kill_counts'}
UNKILLABLE = {'monitor'}  # 343 Guilty Spark: hostile team (sentinel) but invulnerable
# Swarm actors (Flood infection forms) die through 0xc044c8, never actor_died (Phase 3 QA #2), so the kill hook can't
# see them: no check may depend on them. shortcut: revisit if a swarm death hook is added.
UNCOUNTABLE = UNKILLABLE | {'flood_infection'}
MIN_SPECIES = 3  # shortcut: species with <3 placed actors skipped as likely unreachable; revisit after telemetry

def species(actor_path):
    parts = actor_path.split('\\')
    return parts[1] if len(parts) > 2 else parts[-1]

def hostile_variants(teams):
    """ADR-003 amendment 2: the actor-variant tag indices whose deaths/erases count as kills in one mission.
    teams = variant_teams.json[mission] = {tag_index: [actv tag name, default team]}. Hostile team and a countable
    species; the squad/encounter the actor sits in at death time does not matter (migration). Returns sorted ints."""
    return sorted(int(i) for i, (name, team) in teams.items() if team in HOSTILE and species(name) not in UNCOUNTABLE)

def mission_base(mission):
    return KILL_BASE + GAME_CE * 10_000_000 + (CAMPAIGN.index(mission) + 1) * 10_000  # ADR-001 s3

def effective_actors(s):
    """Actor types a squad can spawn: per-location overrides, plus the squad actor for locations without one."""
    acts = list(s.get('loc_actor_overrides', []))
    if s['actor'] and len(acts) < s.get('starting_locations', 1):
        acts.append(s['actor'])
    return acts

def candidates(mission, m):
    """Yield (key, entry) for every check the data supports, in stable order."""
    teams, total, total_leg, per_species = m['actor_teams'], 0, 0, {}
    for ei, enc in enumerate(m['encounters']):
        hostile = []
        for qi, s in enumerate(enc['squads']):
            acts = [a for a in effective_actors(s) if teams.get(a) in HOSTILE and species(a) not in UNCOUNTABLE]
            if acts and max(s['normal'], s['insane']) > 0:
                hostile.append((qi, s, acts))
        if not hostile:
            continue
        yield f'{mission}/enc/{ei}/{enc["name"]}', {'kind': 'encounter', 'mission': mission, 'encounter': ei,
                                                     'name': f'{enc["name"]} cleared'}
        for qi, s, acts in hostile:
            entry = {'kind': 'squad', 'mission': mission, 'encounter': ei, 'squad': qi,
                     'name': f'{enc["name"]}/{s["name"]} wiped'}
            if s['normal'] == 0:
                entry['normal_zero'] = True  # spawns nothing on Easy/Normal; reachability phase decides
            yield f'{mission}/sq/{ei}.{qi}/{enc["name"]}.{s["name"]}', entry
            # only the countable share of a mixed squad (e.g. flood combat forms + infection forms; QA 5.4 M1)
            share = len(acts) / len(effective_actors(s))
            total += s['normal'] * share
            total_leg += s['insane'] * share
            for a in acts:  # split the squad's count evenly across the actor types it can spawn
                per_species[species(a)] = per_species.get(species(a), 0) + s['normal'] / len(acts)
    yield f'{mission}/counts', {'kind': 'kill_counts', 'mission': mission, 'normal': int(total),
                                'legendary': int(total_leg)}
    for sp in sorted(per_species):
        if per_species[sp] >= MIN_SPECIES:
            yield f'{mission}/sp/{sp}', {'kind': 'species', 'mission': mission, 'species': sp, 'name': f'first {sp} kill'}

def in_block(entry):
    if entry['kind'] in NO_ID_KINDS:
        return 'id' not in entry
    lo, hi = BLOCKS[entry['kind']]
    return mission_base(entry['mission']) + lo <= entry['id'] <= mission_base(entry['mission']) + hi

def build(actors, old):
    """Return a new catalog. Existing keys keep their IDs forever; vanished keys are marked retired.
    New keys take the lowest free ID in their kind's block; retired IDs are never reused."""
    bad = [k for k, v in old.items() if not in_block(v)]
    if bad:
        raise ValueError(f'catalog IDs outside the ADR-001 blocks: {bad[:3]}')
    cat = {k: dict(v) for k, v in old.items()}
    used = {v['id'] for v in cat.values() if 'id' in v}
    seen = set()
    for mission in CAMPAIGN:
        if mission not in actors:
            continue
        base = mission_base(mission)
        for key, entry in candidates(mission, actors[mission]):
            seen.add(key)
            if entry['kind'] in NO_ID_KINDS:
                cat[key] = dict(entry)
                continue
            if key in cat:
                cat[key] = dict(entry, id=cat[key]['id'])  # refresh data, keep the ID
                continue
            lo, hi = BLOCKS[entry['kind']]
            new_id = next((i for i in range(base + lo, base + hi + 1) if i not in used), None)
            if new_id is None:
                raise ValueError(f'ID block {entry["kind"]} full for {key}')
            used.add(new_id)
            cat[key] = dict(entry, id=new_id)
    for key in cat:
        if key not in seen and cat[key]['mission'] in actors and cat[key]['kind'] not in NO_ID_KINDS:
            cat[key]['retired'] = True
    return cat

def dumps(cat):
    # entries without an id (kill_counts) sort after the id'd ones, by key
    return json.dumps(dict(sorted(cat.items(), key=lambda kv: (kv[1].get('id', 1 << 62), kv[0]))), indent=1) + '\n'

if __name__ == '__main__':
    actors = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding='utf-8'))
    out = pathlib.Path(sys.argv[2])
    old = json.loads(out.read_text(encoding='utf-8')) if out.exists() else {}
    cat = build(actors, old)
    out.write_bytes(dumps(cat).encode('utf-8'))
    from collections import Counter
    print(dict(Counter(v['kind'] for v in cat.values() if not v.get('retired'))),
          'retired', sum(1 for v in cat.values() if v.get('retired')))
