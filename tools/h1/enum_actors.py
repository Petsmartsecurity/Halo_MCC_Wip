"""Enumerate placed AI (encounter > squad > starting location) for Halo CE campaign maps. Read-only.
Usage: python -I enum_actors.py <maps_dir> <out.json>"""
import json, struct, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from maplib import H1Map
from tagdef import Defs

CAMPAIGN = ['a10', 'a30', 'a50', 'b30', 'b40', 'c10', 'c20', 'c40', 'd20', 'd40']
D = Defs()
TEAMS = D.t['UnitDefaultTeam']['options'] if 'UnitDefaultTeam' in D.t else None
SC, EN, SQ = D.offsets('Scenario'), D.offsets('ScenarioEncounter'), D.offsets('ScenarioSquad')
SZ = {k: D.struct_size(k) for k in ('ScenarioEncounter', 'ScenarioSquad', 'ScenarioActorStartingLocation', 'ScenarioActorPalette')}

def s16(m, o): return struct.unpack_from('<h', m.d, o)[0]
def tstr(m, o): return m.d[o:o + 32].split(b'\0')[0].decode('latin1')

def variant_teams(m):
    """actor_variant (actv) tag index -> (tag name, default team): actv -> unit (biped/vehicle) -> default team.
    Tag index = the `variant` the DLL logs (var & 0xFFFF). Variants without a unit are omitted. Shared with
    variant_index.py so the per-mission hostile variant sets and actors.json actor_teams cannot drift."""
    AV, UN = D.offsets('ActorVariant'), D.offsets('Unit')
    out = {}
    for i, t in enumerate(m.tags):
        if t['cls'] == 'actv':
            uid = struct.unpack_from('<I', m.d, m.off(t['ptr']) + AV['unit'][0] + 12)[0]
            if uid != 0xFFFFFFFF:
                ut = m.tag_by_id(uid)
                out[i] = (t['name'], TEAMS[s16(m, m.off(ut['ptr']) + UN['default team'][0])])
    return out

def dump(path):
    m = H1Map(path)
    so = m.off(m.tag_by_id(m.scenario_id)['ptr'])
    n, po = m.reflexive(so, SC['actor palette'][0])
    palette = []
    for i in range(n):
        tid = struct.unpack_from('<I', m.d, po + i * SZ['ScenarioActorPalette'] + 12)[0]
        palette.append(m.tag_by_id(tid)['name'] if tid != 0xFFFFFFFF else None)
    teams = {name: team for name, team in variant_teams(m).values()}
    encounters = []
    ne, eo = m.reflexive(so, SC['encounters'][0])
    for e in range(ne):
        e0 = eo + e * SZ['ScenarioEncounter']
        squads = []
        nq, qo = m.reflexive(e0, EN['squads'][0])
        for q in range(nq):
            q0 = qo + q * SZ['ScenarioSquad']
            nl, lo = m.reflexive(q0, SQ['starting locations'][0])
            at = s16(m, q0 + SQ['actor type'][0])
            loc_types = [s16(m, lo + i * SZ['ScenarioActorStartingLocation'] + 24) for i in range(nl)]
            squads.append({'name': tstr(m, q0), 'actor': palette[at] if 0 <= at < len(palette) else None,
                           'normal': s16(m, q0 + SQ['normal diff count'][0]),
                           'insane': s16(m, q0 + SQ['insane diff count'][0]),
                           'respawn_total': s16(m, q0 + SQ['respawn total'][0]),
                           'starting_locations': nl,
                           'loc_actor_overrides': [palette[t] for t in loc_types if 0 <= t < len(palette)]})
        encounters.append({'name': tstr(m, e0), 'team': s16(m, e0 + EN['team index'][0]), 'squads': squads})
    return {'map': m.name, 'palette': palette, 'actor_teams': teams, 'encounters': encounters}

if __name__ == '__main__':
    root = pathlib.Path(sys.argv[1])
    out = {c: dump(root / f'{c}.map') for c in CAMPAIGN}
    json.dump(out, open(sys.argv[2], 'w'), indent=1)
    for c, v in out.items():
        sq = [s for e in v['encounters'] for s in e['squads']]
        print(c, 'enc', len(v['encounters']), 'squads', len(sq), 'locs', sum(s['starting_locations'] for s in sq),
              'normal', sum(s['normal'] for s in sq), 'insane', sum(s['insane'] for s in sq))
