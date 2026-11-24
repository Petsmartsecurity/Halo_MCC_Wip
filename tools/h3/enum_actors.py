"""Enumerate placed AI (squad group > squad > fire team > starting location) for the Halo 3 MCC campaign maps. Read-only.
Usage: python -I enum_actors.py <halo3/maps dir> <out.json>

Offsets: A = upstream/Assembly/src/Assembly/Plugins/Halo3MCC (GPL-3.0 XML read as data, nothing copied); the
test tests/test_h3_enum.py re-checks every constant below against that XML. TagReference = 16 B
{class 4CC, 0, 0, id}, index = low 16 bits of id (R Common/TagReference.cs:14,30-40). Tag block = 12 B.
H3 differs from H2: a squad owns FIRE-TEAMS (cells) and the starting locations live inside them; the squad
has no actor counts of its own: the fire team has ONE "normal difficulty count".
"""
import importlib.util, json, pathlib, struct, sys

_spec = importlib.util.spec_from_file_location('h3_maplib', pathlib.Path(__file__).with_name('maplib.py'))
maplib = sys.modules.get('h3_maplib') or importlib.util.module_from_spec(_spec)
if 'h3_maplib' not in sys.modules:
    sys.modules['h3_maplib'] = maplib
    _spec.loader.exec_module(maplib)
H3Map = maplib.H3Map
_bspec = importlib.util.spec_from_file_location('h3_build_missions', pathlib.Path(__file__).with_name('build_missions.py'))
build_missions = sys.modules.get('h3_build_missions') or importlib.util.module_from_spec(_bspec)
if 'h3_build_missions' not in sys.modules:
    sys.modules['h3_build_missions'] = build_missions
    _bspec.loader.exec_module(build_missions)

CAMPAIGN = ['005_intro', '010_jungle', '020_base', '030_outskirts', '040_voi', '050_floodvoi', '070_waste',
            '100_citadel', '110_hc', '120_halo', '130_epilogue']

# scnr.xml (A)
VEHICLE_PALETTE = (0xF0, 0x10)      # scnr.xml:1349 element = tagRef Vehicle at +0
SQUAD_GROUPS = (0x378, 0x28)        # :3437
SQUADS = (0x384, 0x40)              # :3444
ZONES = (0x390, 0x40)               # :3763
CHARACTER_PALETTE = (0x3A8, 0x10)   # :3832
# Squad Group element: Name ascii[0x20]@0, Parent Index i16@0x20, Initial Objective Index i16@0x24 (:3438-3442)
SQ = dict(flags=0x20,         # :3446 flags32
          team=0x24,          # :3454 enum16
          parent_group=0x26,  # :3472 i16
          zone=0x28,          # :3473 i16 Initial Zone Index
          trigger=0x2A,       # :3474
          fire_teams=0x30)    # :3477 tagblock, element 0x60
FT_SIZE = 0x60
FT = dict(place_on=0x0,       # flags16 (0 = all difficulties)
          normal=0x4,         # i16 "Normal Difficulty Count"
          upgrade=0x6,        # enum16 "Major Upgrade"
          character=0x8,      # i16 Character Type Index
          vehicle=0x12,       # i16 Vehicle Type Index
          vehicle_variant=0x14,   # stringid
          script=0x18,        # ascii[0x20] Placement Script Name
          locations=0x54)     # tagblock Starting Locations, element 0x88
LOC_SIZE = 0x88
SL = dict(place_on=0x0,       # flags16: easy normal heroic legendary
          name=0x4,           # stringid
          flags=0x24,         # flags32
          character=0x28,     # i16 (-1 = use fire team's)
          vehicle=0x30,       # i16
          seat=0x32,          # enum16
          swarm=0x36,         # i16
          actor_variant=0x38,     # stringid
          vehicle_variant=0x3C,   # stringid
          script=0x4C)        # ascii[0x20]
# char.xml (A): Parent Character tagRef @0x4, Unit @0x14, Creature @0x24, General Properties block @0x6C (Type enum16 @+4)
CHAR_PARENT, CHAR_UNIT, CHAR_CREATURE, CHAR_PROPS = 0x4, 0x14, 0x24, 0x6C
UNIT_DEFAULT_TEAM = 0xFC            # bipd.xml:321, vehi.xml:321, crea.xml:304

TEAMS = ['default', 'player', 'human', 'covenant', 'flood', 'sentinel', 'heretic', 'prophet', 'guilty'] + \
        [f'unused{i}' for i in range(9, 16)]                       # scnr.xml:3454-3470
SEATS = ['default', 'passenger', 'gunner', 'driver', 'small_cargo', 'large_cargo', 'no_driver', 'no_vehicle']
SQUAD_FLAGS = {1: 'blind', 2: 'deaf', 3: 'braindead', 4: 'initially_placed', 5: 'units_not_enterable_by_player'}  # :3446-3452
LOC_FLAGS = {0: 'infection_form_explode', 2: 'always_place', 3: 'initially_hidden', 4: 'vehicle_destroyed_when_no_driver',
             5: 'vehicle_open'}                                     # :3640-3646 region
DIFFS = ['easy', 'normal', 'heroic', 'legendary']
SPECIES = ['elite', 'jackal', 'grunt', 'hunter', 'engineer', 'assassin', 'player', 'marine', 'crew', 'combat_form',
           'infection_form', 'carrier_form', 'monitor', 'sentinel', 'none', 'mounted_weapon', 'brute', 'prophet',
           'bugger', 'juggernaut', 'pure_form_stealth', 'pure_form_tank', 'pure_form_ranged', 'scarab', 'guardian']  # char.xml:47-71

# Hostility. The player is always the Master Chief in the Halo 3 campaign (the Arbiter is an AI ally; co-op players
# are Chief/Arbiter/Johnson-class avatars on the same side). Relations between teams are NOT stored in the scenario
# (they are runtime state set by ai_allegiance in scripts, see the allegiance scan in docs/research/h3-scoping.md
# section 5), so this is the static default, source U, plus a per-character override list for the known cases.
HOSTILE = {'covenant', 'prophet', 'flood', 'heretic', 'guilty'}   # 'guilty' (team 8): U, appears as the Guilty Spark team
FRIENDLY = {'human', 'player'}
# Characters whose unit default team is hostile-looking but who fight beside the player (U; confirmed by the
# squad names, e.g. sq_arbiter in 010_jungle): the Arbiter ('dervish' character).
ALLY_CHARACTERS = {'objects\\characters\\dervish\\ai\\dervish'}

# Elites on the covenant team in these maps (sq_lb_elites in 050_floodvoi, cell_c_elites/lock_c04_elites in 100_citadel)
# are the Arbiter's allies or a script-flipped group: class 'other' (U), not hostile, until telemetry/scripts decide.
ELITE_UNCERTAIN_MAPS = {'050_floodvoi', '100_citadel'}

RULE = ('class = f(resolved team). hostile = %s, friendly = %s, other = remaining teams (sentinel, unusedN), unknown = '
        'no team resolvable. Team of a starting location = the squad team (scnr Squads +0x24) if not "default", else the '
        'Default Team (+0xFC) of the unit/creature of the effective character (location char idx +0x28 if >=0, else '
        'fire-team char idx +0x08) via char -> Unit(+0x14) | Creature(+0x24) | Parent Character(+0x4), else of the '
        'vehicle (palette). Characters in ALLY_CHARACTERS are friendly. A squad is hostile/friendly only if all its '
        'locations agree (else class other, mixed). Allegiances change at runtime (ai_allegiance), so this is the '
        'static default (source U).' % (sorted(HOSTILE), sorted(FRIENDLY)))


def flag_names(value, table):
    return [table.get(i, f'bit{i}') for i in range(32) if value >> i & 1]


class Mission:
    def __init__(self, path):
        self.m = m = H3Map(path)
        self.sc = m.scnr()
        self._team = {}
        self.alleg = build_missions.Scenario(m).allegiances()
        # teams allied with the player (team 1) by ai_allegiance calls in the startup-type mission_* init script
        allies = set()
        for a in self.alleg:
            if a['mission_init'] and a['fn'] == 'ai_allegiance' and a['b'] is not None and 1 in (a['a'], a['b']):
                allies.add(a['b'] if a['a'] == 1 else a['a'])
        for a in self.alleg:    # a remove/break of the same pair in the init script cancels it (source order is not recoverable)
            if a['mission_init'] and a['fn'] != 'ai_allegiance' and a['b'] is not None and 1 in (a['a'], a['b']):
                allies.discard(a['b'] if a['a'] == 1 else a['a'])
        self.allied = {TEAMS[t] for t in allies if 0 < t < len(TEAMS)} - {'player'}
        self.allied_known = any(a['mission_init'] for a in self.alleg)

    def u16(self, o): return struct.unpack_from('<H', self.m.m, o)[0]
    def i16(self, o): return struct.unpack_from('<h', self.m.m, o)[0]
    def u32(self, o): return struct.unpack_from('<I', self.m.m, o)[0]

    def ascii(self, o):
        return self.m.read(o, 0x20).split(b'\0')[0].decode('latin1')

    def ref(self, o):
        """Tag dict a 16 B TagReference at absolute file offset o points to, or None."""
        return self.m.tag_by_id(self.u32(o + 12))

    def palette(self, spec):
        n, base = self.m.block(self.sc, spec[0])
        return [self.ref(base + i * spec[1]) for i in range(n)]

    def unit_team(self, tag):
        v = self.u16(tag['off'] + UNIT_DEFAULT_TEAM)
        return TEAMS[v] if v < len(TEAMS) else f'team{v}'

    def char_info(self, tag, depth=0):
        if tag is None:
            return {'unit': None, 'species': None, 'team': None}
        if tag['index'] in self._team:
            return self._team[tag['index']]
        b = tag['off']
        unit = self.ref(b + CHAR_UNIT) or self.ref(b + CHAR_CREATURE)
        n, po = self.m.block(tag, CHAR_PROPS)
        sp = None
        if n:
            t = self.u16(po + 4)
            sp = SPECIES[t] if t < len(SPECIES) else f'type{t}'
        info = {'unit': unit['name'] if unit else None, 'species': sp, 'team': self.unit_team(unit) if unit else None}
        parent = self.ref(b + CHAR_PARENT)
        if parent and depth < 8 and (unit is None or sp is None):
            pi = self.char_info(parent, depth + 1)
            info = {'unit': info['unit'] or pi['unit'], 'species': sp or pi['species'], 'team': info['team'] or pi['team']}
        self._team[tag['index']] = info
        return info

    def dump(self):
        m, sc = self.m, self.sc
        chars, vehs = self.palette(CHARACTER_PALETTE), self.palette(VEHICLE_PALETTE)
        cinfo = [self.char_info(t) for t in chars]
        vteam = [self.unit_team(t) if t else None for t in vehs]
        name = lambda pal, i: pal[i]['name'] if 0 <= i < len(pal) and pal[i] else None

        gn, gb = m.block(sc, SQUAD_GROUPS[0])
        groups = [{'index': i, 'name': self.ascii(gb + i * SQUAD_GROUPS[1]),
                   'parent': self.i16(gb + i * SQUAD_GROUPS[1] + 0x20)} for i in range(gn)]

        def chain(g):
            out, seen = [], set()
            while 0 <= g < len(groups) and g not in seen:
                seen.add(g); out.append(groups[g]['name']); g = groups[g]['parent']
            return out
        for g in groups:
            g['parent_chain'] = chain(g['parent'])

        zn, zb = m.block(sc, ZONES[0])
        zones = [self.ascii(zb + i * ZONES[1]) for i in range(zn)]

        sn, sb = m.block(sc, SQUADS[0])
        squads = []
        for q in range(sn):
            e = sb + q * SQUADS[1]
            team_decl = TEAMS[self.u16(e + SQ['team'])]
            grp = self.i16(e + SQ['parent_group'])
            fn, fb = m.block_at(e + SQ['fire_teams'])
            fts, locs = [], []
            for f in range(fn):
                fa = fb + f * FT_SIZE
                fchar, fveh = self.i16(fa + FT['character']), self.i16(fa + FT['vehicle'])
                place = self.u16(fa + FT['place_on'])
                ln, lb = m.block_at(fa + FT['locations'])
                ft_locs = []
                for l in range(ln):
                    a = lb + l * LOC_SIZE
                    lc, lv = self.i16(a + SL['character']), self.i16(a + SL['vehicle'])
                    ec, ev = (lc if lc >= 0 else fchar), (lv if lv >= 0 else fveh)
                    ci = cinfo[ec] if 0 <= ec < len(cinfo) else {'unit': None, 'species': None, 'team': None}
                    v_team = vteam[ev] if 0 <= ev < len(vteam) else None
                    team, src = (team_decl, 'squad') if team_decl != 'default' else \
                        (ci['team'], 'character') if ci['team'] else (v_team, 'vehicle') if v_team else (None, None)
                    cname = name(chars, ec)
                    if cname in ALLY_CHARACTERS:
                        team, src = 'human', 'ally_override'
                    seat = self.u16(a + SL['seat'])
                    po = self.u16(a + SL['place_on'])
                    loc = {'fire_team': f, 'index': l, 'name': m.stringid(self.u32(a + SL['name'])),
                           'place_on': [DIFFS[i] for i in range(4) if po >> i & 1] or ['all'],
                           'character': cname, 'species': ci['species'], 'team': team, 'team_source': src,
                           'vehicle': name(vehs, ev), 'seat': SEATS[seat] if seat < len(SEATS) else f'seat{seat}',
                           'flags': flag_names(self.u32(a + SL['flags']), LOC_FLAGS),
                           'swarm_count': self.i16(a + SL['swarm']),
                           'actor_variant': m.stringid(self.u32(a + SL['actor_variant'])),
                           'script': self.ascii(a + SL['script']) or None}
                    ft_locs.append(loc)
                    locs.append(loc)
                fts.append({'index': f, 'normal': self.i16(fa + FT['normal']),
                            'place_on': [DIFFS[i] for i in range(4) if place >> i & 1] or ['all'],
                            'locations': len(ft_locs)})
            hostile_t = (HOSTILE - self.allied) if self.allied_known else HOSTILE
            friendly_t = FRIENDLY | self.allied
            cls_of = lambda t: None if t in (None, 'default') else 'friendly' if t in friendly_t else 'hostile' if t in hostile_t else 'other'
            notes = []
            if locs:
                teams = sorted({l['team'] for l in locs if l['team']})
                mapname = pathlib.Path(m.scenario_path).name
                uncertain = lambda l: l['team'] == 'covenant' and l['species'] == 'elite' and mapname in ELITE_UNCERTAIN_MAPS                     and 'covenant' not in self.allied
                classes = {'other' if uncertain(l) else cls_of(l['team']) for l in locs}
                if any(uncertain(l) for l in locs):
                    notes.append('covenant-team elite: allegiance script-driven (U)')
                if None in classes:
                    cls, team = 'unknown', None
                    notes.append('no character/vehicle/team in scenario data (script-assigned or unused placeholder)')
                elif len(classes) == 1:
                    cls = classes.pop()
                    team = teams[0] if len(teams) == 1 else '+'.join(teams)
                else:
                    cls, team = 'other', '+'.join(teams)
                    notes.append('mixed')
                team_src = sorted({l['team_source'] for l in locs if l['team_source']})
            else:
                cls, team, team_src = ('friendly' if team_decl in FRIENDLY else 'hostile' if team_decl in HOSTILE else 'unknown'), \
                    (team_decl if team_decl != 'default' else None), []
                notes.append('no starting locations')
            # per-difficulty candidate locations and the fire-team counts that are active on that difficulty
            per = {}
            for di, d in enumerate(DIFFS):
                act = [ft for ft in fts if ft['place_on'] == ['all'] or d in ft['place_on']]
                cand = sum(1 for l in locs if l['fire_team'] in {ft['index'] for ft in act} and ('all' in l['place_on'] or d in l['place_on']))
                cnt = 0
                for ft in act:
                    c = sum(1 for l in locs if l['fire_team'] == ft['index'] and ('all' in l['place_on'] or d in l['place_on']))
                    cnt += min(ft['normal'], c) if ft['normal'] > 0 else c
                per[d] = {'candidates': cand, 'estimated_count': cnt}
            squads.append({'index': q, 'name': self.ascii(e), 'group': grp,
                           'group_name': groups[grp]['name'] if 0 <= grp < len(groups) else None,
                           'group_chain': chain(grp), 'team_declared': team_decl, 'team': team,
                           'team_source': team_src, 'class': cls,
                           'normal': sum(ft['normal'] for ft in fts), 'by_difficulty': per,
                           'flags': flag_names(self.u32(e + SQ['flags']), SQUAD_FLAGS),
                           'zone': self.i16(e + SQ['zone']),
                           'fire_teams': fts, 'starting_locations': len(locs), 'locations': locs, 'notes': notes})
        tot = {'squad_groups': gn, 'squads': sn, 'zones': zn, 'fire_teams': sum(len(s['fire_teams']) for s in squads),
               'starting_locations': sum(s['starting_locations'] for s in squads)}
        for c in ('hostile', 'friendly', 'other', 'unknown'):
            tot[c] = sum(s['class'] == c for s in squads)
        tot['normal_all'] = sum(s['normal'] for s in squads)
        tot['normal_hostile'] = sum(s['normal'] for s in squads if s['class'] == 'hostile')
        tot['legendary_hostile_est'] = sum(s['by_difficulty']['legendary']['estimated_count'] for s in squads if s['class'] == 'hostile')
        return {'map': pathlib.Path(m.scenario_path).name, 'scenario': m.scenario_path,
                'startup_allied_with_player': sorted(self.allied),
                'allegiance_calls': [a for a in self.alleg],
                'characters': [{'index': i, 'name': t['name'] if t else None, 'tag_index': t['index'] if t else None,
                                **cinfo[i]} for i, t in enumerate(chars)],
                'vehicles': [{'index': i, 'name': t['name'] if t else None, 'team': vteam[i]} for i, t in enumerate(vehs)],
                'zones': zones, 'squad_groups': groups, 'squads': squads, 'totals': tot}


def dump(path):
    mi = Mission(path)
    try:
        return mi.dump()
    finally:
        mi.m.close()


def build(maps_dir):
    maps_dir = pathlib.Path(maps_dir)
    out = {'_meta': {'game': 'halo3_mcc', 'source': 'scenario tags of the 11 campaign maps (read-only)',
                     'classification_rule': RULE,
                     'fields': {'normal': 'sum of fire-team "Normal Difficulty Count" (scnr Squads > Fire-Teams +0x04): number of actors the fire team '
                                          'picks from its starting locations on Normal. H3 stores no other per-difficulty counts: starting '
                                          'locations carry Place-On difficulty flags; how Easy/Heroic/Legendary scale the count is U',
                                'by_difficulty': 'candidates = starting locations eligible on that difficulty; estimated_count = min(normal, candidates) per active fire team (U)',
                                'identity_hint': '(map, squad index, squad name); names are in the golden test'}}}
    for c in CAMPAIGN:
        out[c] = dump(maps_dir / f'{c}.map')
    return out


def to_json(data):
    return json.dumps(data, indent=1, sort_keys=True, ensure_ascii=True) + '\n'


if __name__ == '__main__':
    data = build(sys.argv[1])
    pathlib.Path(sys.argv[2]).write_bytes(to_json(data).encode('utf-8'))
    for c in CAMPAIGN:
        t = data[c]['totals']
        print(c, {k: t[k] for k in ('squads', 'fire_teams', 'starting_locations', 'hostile', 'friendly', 'other', 'unknown', 'normal_hostile')})
