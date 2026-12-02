"""Enumerate placed AI (squad group > squad > designer/templated cells + spawn points) for the Halo: Reach MCC campaign maps.
Read-only. Usage: python -I enum_actors.py <haloreach/maps dir> <out.json> [--check]

Offsets: A = upstream/Assembly/src/Assembly/Plugins/ReachMCC/scnr.xml (+ Reach/char.xml, ReachMCC/bipd.xml), GPL XML read as
data, nothing copied; tests/test_reach_enum.py re-checks every constant against that XML. Hostility rule: docs/research/reach-scoping.md
section 4 (amended): character team = unit Default Team, except null_cov_* -> covenant and null_human_* -> human by tag name;
a squad is hostile if any of its characters is. Kept separate from tools/h3 (QUESTIONS #24: the H2/H3/ODST layouts, team enums
and JSON shapes differ, so a shared actors_common would have one user).
"""
import importlib.util, json, pathlib, struct, sys

_p = pathlib.Path(__file__).with_name('maplib.py')
_spec = importlib.util.spec_from_file_location('reach_maplib', _p)
maplib = sys.modules.get('reach_maplib') or importlib.util.module_from_spec(_spec)
if 'reach_maplib' not in sys.modules:
    sys.modules['reach_maplib'] = maplib
    _spec.loader.exec_module(maplib)
ReachMap, CAMPAIGN = maplib.ReachMap, maplib.CAMPAIGN
CUTSCENE = {'m05', 'm70_a'}          # 0 squads (V); still listed so the file has all 12 maps

SQUAD_GROUPS = (0x38C, 0x28)
SQUADS = (0x398, 0x6C)
ZONES = (0x3A4, 0x40)
CHARACTER_PALETTE = (0x3EC, 0x10)
VEHICLE_PALETTE = (0x138, 0x10)
SQ = dict(flags=0x20, team=0x24, parent_group=0x26, zone=0x28, spawn_points=0x3C, designer_cells=0x54, templated_cells=0x60)
SP_SIZE = 0x7C
SP = dict(place_on=0x0, name=0xC, cell=0x10, flags=0x30, character=0x32, vehicle=0x3A, actor_variant=0x44)
CELL_SIZE = 0x6C
CELL = dict(name=0x0, place_on=0x4, normal=0x10, character_types=0x14, vehicle=0x46)
CT_SIZE, CT_CHARACTER = 0x10, 0xC          # Character Type block element: index i16 at +0xC
CHAR_PARENT, CHAR_UNIT = 0x4, 0x14
UNIT_DEFAULT_TEAM = 0x16C

TEAMS = ['default', 'player', 'human', 'covenant', 'brute', 'mule', 'spare', 'covenant_player']
HOSTILE, FRIENDLY = {'covenant', 'brute'}, {'player', 'human'}
SQUAD_FLAGS = {1: 'blind', 2: 'deaf', 3: 'braindead', 4: 'initially_placed', 5: 'units_not_enterable_by_player',
               6: 'fireteam_absorber', 7: 'squad_is_runtime', 8: 'no_wave_spawn'}
DIFFS = ['easy', 'normal', 'heroic', 'legendary']

RULE = ('Character team = Default Team (bipd +0x16C) of its Unit (char +0x14), via Parent Character (+0x4) when the character has no '
        'unit; EXCEPT a character whose tag name starts null_cov_ is covenant and null_human_ is human (the null unit has team 0; '
        'reach-scoping section 4 amended). Squad class: explicit squad team (scnr Squads +0x24) if not default (hostile = covenant/brute, '
        'friendly = player/human, other = the rest); else over the characters of its designer cells, templated cells and spawn points: '
        'hostile if ANY character is covenant/brute, else friendly if any is player/human, else other (default/mule/spare/'
        'covenant_player) if any resolves, else unknown. Static default (U): ai_allegiance can flip humans hostile at runtime.')


def flag_names(value, table):
    return [table.get(i, f'bit{i}') for i in range(32) if value >> i & 1]


def place_on(flags):
    return [DIFFS[i] for i in range(4) if flags >> i & 1] or ['all']


def active(flags, d):
    return flags == 0 or bool(flags >> DIFFS.index(d) & 1)


class Mission:
    def __init__(self, path):
        self.m = m = ReachMap(path)
        self.sc = m.scnr()
        self._ci = {}

    def u16(self, o): return struct.unpack_from('<H', self.m.m, o)[0]
    def i16(self, o): return struct.unpack_from('<h', self.m.m, o)[0]
    def u32(self, o): return struct.unpack_from('<I', self.m.m, o)[0]

    def ascii(self, o):
        return self.m.read(o, 0x20).split(b'\0')[0].decode('latin1')

    def ref(self, o):
        return self.m.tag_by_id(self.u32(o + 12))

    def palette(self, spec):
        n, base = self.m.block(self.sc, spec[0])
        return [self.ref(base + i * spec[1]) for i in range(n)]

    def unit_team(self, tag):
        v = self.u16(tag['off'] + UNIT_DEFAULT_TEAM)
        return TEAMS[v] if v < len(TEAMS) else f'team{v}'

    def char_info(self, tag, depth=0):
        """{'unit', 'team', 'source'} of a character tag. source: name | unit | parent | None."""
        if tag is None:
            return {'unit': None, 'team': None, 'source': None}
        if tag['index'] in self._ci:
            return self._ci[tag['index']]
        base = (tag['name'] or '').replace('/', '\\').split('\\')[-1]
        unit = self.ref(tag['off'] + CHAR_UNIT)
        if base.startswith('null_cov_'):
            info = {'unit': unit['name'] if unit else None, 'team': 'covenant', 'source': 'name'}
        elif base.startswith('null_human_'):
            info = {'unit': unit['name'] if unit else None, 'team': 'human', 'source': 'name'}
        elif unit:
            info = {'unit': unit['name'], 'team': self.unit_team(unit), 'source': 'unit'}
        else:
            info = {'unit': None, 'team': None, 'source': None}
            parent = self.ref(tag['off'] + CHAR_PARENT)
            if parent and depth < 8:
                pi = self.char_info(parent, depth + 1)
                info = {'unit': pi['unit'], 'team': pi['team'], 'source': 'parent' if pi['team'] else None}
        self._ci[tag['index']] = info
        return info

    def dump(self):
        m, sc = self.m, self.sc
        chars, vehs = self.palette(CHARACTER_PALETTE), self.palette(VEHICLE_PALETTE)
        cinfo = [self.char_info(t) for t in chars]
        name = lambda pal, i: pal[i]['name'] if 0 <= i < len(pal) and pal[i] else None
        team_of = lambda i: cinfo[i]['team'] if 0 <= i < len(cinfo) else None
        cls_of = lambda t: None if t is None else 'hostile' if t in HOSTILE else 'friendly' if t in FRIENDLY else 'other'

        gn, gb = m.block(sc, SQUAD_GROUPS[0])
        groups = [{'index': i, 'name': self.ascii(gb + i * SQUAD_GROUPS[1]),
                   'parent': self.i16(gb + i * SQUAD_GROUPS[1] + 0x20)} for i in range(gn)]

        def chain(g):
            out, seen = [], set()
            while 0 <= g < len(groups) and g not in seen:
                seen.add(g); out.append(groups[g]['name']); g = groups[g]['parent']
            return out
        zn, zb = m.block(sc, ZONES[0])
        zones = [self.ascii(zb + i * ZONES[1]) for i in range(zn)]

        sn, sb = m.block(sc, SQUADS[0])
        squads = []
        for q in range(sn):
            e = sb + q * SQUADS[1]
            team_decl = TEAMS[self.u16(e + SQ['team'])] if self.u16(e + SQ['team']) < len(TEAMS) else 'unknown'
            grp = self.i16(e + SQ['parent_group'])
            cells = {}
            for key in ('designer_cells', 'templated_cells'):
                cn, cb = m.block_at(e + SQ[key])
                lst = []
                for c in range(cn):
                    a = cb + c * CELL_SIZE
                    tn, tb = m.block_at(a + CELL['character_types'])
                    cidx = [self.i16(tb + t * CT_SIZE + CT_CHARACTER) for t in range(tn)]
                    veh = self.i16(a + CELL['vehicle'])
                    po = self.u16(a + CELL['place_on'])
                    lst.append({'index': c, 'name': m.stringid(self.u32(a + CELL['name'])), 'place_on_flags': po,
                                'place_on': place_on(po), 'normal': self.i16(a + CELL['normal']),
                                'characters': [name(chars, i) for i in cidx], 'teams': sorted({team_of(i) for i in cidx if team_of(i)}),
                                'crewless': bool(cidx) and all(0 <= i < len(cinfo) and cinfo[i]['source'] == 'name' for i in cidx),
                                'vehicle': name(vehs, veh)})
                cells[key] = lst
            pn, pb = m.block_at(e + SQ['spawn_points'])
            sps = []
            for p in range(pn):
                a = pb + p * SP_SIZE
                ci, vi = self.i16(a + SP['character']), self.i16(a + SP['vehicle'])
                po = self.u16(a + SP['place_on'])
                sps.append({'index': p, 'name': m.stringid(self.u32(a + SP['name'])), 'cell': self.i16(a + SP['cell']),
                            'place_on_flags': po, 'place_on': place_on(po), 'character': name(chars, ci), 'team': team_of(ci),
                            'vehicle': name(vehs, vi), 'flags': self.u16(a + SP['flags']),
                            'actor_variant': m.stringid(self.u32(a + SP['actor_variant']))})
            allc = [t for k in cells for c in cells[k] for t in c['teams']] + [s['team'] for s in sps if s['team']]
            notes = []
            if team_decl != 'default':
                team, src = team_decl, 'squad'
                cls = cls_of(team_decl) or 'other'
            else:
                cs = {cls_of(t) for t in allc}
                teams = sorted(set(allc))
                team, src = ('+'.join(teams) if teams else None), ('character' if teams else None)
                cls = 'hostile' if 'hostile' in cs else 'friendly' if 'friendly' in cs else 'other' if 'other' in cs else 'unknown'
                if cls == 'unknown':
                    notes.append('no character resolves (script/template-assigned or unused)')
                if 'hostile' in cs and len(cs) > 1:
                    notes.append('mixed teams; hostile by the any-character rule')
            hostile = cls == 'hostile'
            dc, tc = cells['designer_cells'], cells['templated_cells']
            per = {}
            for d in DIFFS:
                per[d] = {'designer': sum(c['normal'] for c in dc if active(c['place_on_flags'], d)),
                          'designer_actors': sum(c['normal'] for c in dc if active(c['place_on_flags'], d) and not c['crewless']),
                          'designer_crewless': sum(c['normal'] for c in dc if active(c['place_on_flags'], d) and c['crewless']),
                          'designer_templated': sum(c['normal'] for c in dc + tc if active(c['place_on_flags'], d)),
                          'spawn_candidates': sum(1 for s in sps if active(s['place_on_flags'], d))}
            squads.append({'index': q, 'name': self.ascii(e), 'group': grp,
                           'group_name': groups[grp]['name'] if 0 <= grp < len(groups) else None, 'group_chain': chain(grp),
                           'team_declared': team_decl, 'team': team, 'team_source': src, 'class': cls,
                           'normal_designer': sum(c['normal'] for c in dc), 'normal_templated': sum(c['normal'] for c in tc),
                           'by_difficulty': per, 'flags': flag_names(self.u32(e + SQ['flags']), SQUAD_FLAGS),
                           'zone': self.i16(e + SQ['zone']), 'designer_cells': dc, 'templated_cells': tc,
                           'spawn_points': sps, 'notes': notes, '_hostile': hostile})
        tot = {'squad_groups': gn, 'squads': sn, 'zones': zn,
               'designer_cells': sum(len(s['designer_cells']) for s in squads),
               'templated_cells': sum(len(s['templated_cells']) for s in squads),
               'spawn_points': sum(len(s['spawn_points']) for s in squads)}
        for c in ('hostile', 'friendly', 'other', 'unknown'):
            tot[c] = sum(s['class'] == c for s in squads)
        h = [s for s in squads if s['_hostile']]
        tot['normal_all_designer'] = sum(s['normal_designer'] for s in squads)
        tot['normal_all_templated'] = sum(s['normal_templated'] for s in squads)
        # flagless = Normal Difficulty Count summed ignoring difficulty flags
        tot['flagless_hostile_designer'] = sum(s['normal_designer'] for s in h)
        tot['flagless_hostile_designer_templated'] = sum(s['normal_designer'] + s['normal_templated'] for s in h)
        tot['hostile_by_difficulty'] = {d: {k: sum(s['by_difficulty'][d][k] for s in h)
                                            for k in ('designer', 'designer_templated', 'designer_actors', 'designer_crewless')} for d in DIFFS}
        tot['templated_duplicates_designer'] = all(
            [{k: c[k] for k in ('name', 'normal', 'place_on_flags', 'characters', 'vehicle')} for c in s['templated_cells']] in
            ([], [{k: c[k] for k in ('name', 'normal', 'place_on_flags', 'characters', 'vehicle')} for c in s['designer_cells']])
            and (s['designer_cells'] or not s['templated_cells']) for s in squads)
        tot['normal_hostile_designer'] = tot['hostile_by_difficulty']['normal']['designer']
        tot['normal_hostile_designer_templated'] = tot['hostile_by_difficulty']['normal']['designer_templated']
        # SCAN BASIS (kill caps): hostile designer cells whose characters are real actors; crewless vehicle/turret cells are separate
        tot['normal_hostile'] = tot['hostile_by_difficulty']['normal']['designer_actors']
        tot['normal_hostile_vehicles_only'] = tot['hostile_by_difficulty']['normal']['designer_crewless']
        tot['legendary_hostile_est'] = tot['hostile_by_difficulty']['legendary']['designer_actors']
        tot['legendary_hostile_vehicles_only'] = tot['hostile_by_difficulty']['legendary']['designer_crewless']
        for s in squads:
            del s['_hostile']
        return {'map': pathlib.Path(m.scenario_path).name, 'scenario': m.scenario_path, 'cutscene': pathlib.Path(m.scenario_path).name in CUTSCENE,
                'characters': [{'index': i, 'name': t['name'] if t else None, **cinfo[i]} for i, t in enumerate(chars)],
                'vehicles': [{'index': i, 'name': t['name'] if t else None} for i, t in enumerate(vehs)],
                'zones': zones, 'squad_groups': groups, 'squads': squads, 'totals': tot}


def dump(path):
    mi = Mission(path)
    try:
        return mi.dump()
    finally:
        mi.m.close()


def build(maps_dir):
    maps_dir = pathlib.Path(maps_dir)
    out = {'_meta': {'game': 'haloreach_mcc', 'source': 'scenario tags of the 12 campaign maps (read-only)', 'classification_rule': RULE,
                     'fields': {'designer_cells / templated_cells': 'scnr Squads > Designer Cells (+0x54) / Templated Cells (+0x60); each cell has a '
                                'Normal Difficulty Count, difficulty flags (0 = all) and Character Types. Counts are upper bounds, not spawn counts (R)',
                                'normal_hostile': 'THE SCAN BASIS for kill caps (8.REACH.K): Normal Difficulty Count of hostile squads designer cells active on Normal (flags 0 = all) whose characters are real actors. Templated cells are exact copies of the designer cells (QA M1, totals.templated_duplicates_designer, tested), so designer+templated double-counts: designer_templated is a cross-check only, never a basis',
                                'normal_hostile_vehicles_only': 'hostile cells whose characters are ALL null_cov_/null_human_ placeholders (crew-less Phantoms, Banshees, turrets, tuning forks): excluded from normal_hostile because the kill hook counts actor deaths and an empty vehicle/turret has no actor (QUESTIONS #27); normal_hostile_designer = normal_hostile + normal_hostile_vehicles_only',
                                'by_difficulty': 'per difficulty, counts of cells whose difficulty flags include it (Easy..Legendary; Legendary = insane); '
                                'the engine scaling of counts per difficulty is U',
                                'identity_hint': '(map, squad index, squad name) with cell index as sub-key (ADR-001 style)'}}}
    for c in CAMPAIGN:
        out[c] = dump(maps_dir / f'{c}.map')
    return out


def to_json(data):
    return json.dumps(data, indent=1, sort_keys=True, ensure_ascii=True) + '\n'


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if a != '--check']
    data = build(args[0])
    text = to_json(data).encode('utf-8')
    out = pathlib.Path(args[1])
    if '--check' in sys.argv:
        if not out.exists() or out.read_bytes() != text:
            print(f'DRIFT: {out} differs from the maps')
            sys.exit(1)
        print('ok: actors.json up to date')
        sys.exit(0)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(text)
    for c in CAMPAIGN:
        t = data[c]['totals']
        print(c, {k: t[k] for k in ('squads', 'hostile', 'friendly', 'other', 'unknown', 'normal_hostile', 'normal_hostile_designer_templated')})
