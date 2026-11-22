"""Enumerate placed AI (squad group > squad > starting location) for the Halo 2 MCC campaign maps. Read-only.
Usage: python -I enum_actors.py <h2_maps_win64_dx11 dir> <out.json>

Offsets: A = upstream/Assembly/src/Assembly/Plugins/Halo2MCC (GPL-3.0 XML read as data, nothing copied).
tests/test_h2_enum.py re-checks every constant below against that XML. TagReference = {u32 class 4CC, u32 id} (8 B):
upstream/Reclaimer Reclaimer.Blam/Blam/Common/TagReference.cs:30-40 (Gen2 non-beta reads classId then tagId).
"""
import importlib.util, json, pathlib, struct, sys

_spec = importlib.util.spec_from_file_location('h2_maplib', pathlib.Path(__file__).with_name('maplib.py'))
maplib = sys.modules.get('h2_maplib') or importlib.util.module_from_spec(_spec)
if 'h2_maplib' not in sys.modules:
    sys.modules['h2_maplib'] = maplib
    _spec.loader.exec_module(maplib)
H2Map = maplib.H2Map

CAMPAIGN = ['00a_introduction', '01a_tutorial', '01b_spacestation', '03a_oldmombasa', '03b_newmombasa',
            '04a_gasgiant', '04b_floodlab', '05a_deltaapproach', '05b_deltatowers', '06a_sentinelwalls',
            '06b_floodzone', '07a_highcharity', '07b_forerunnership', '08a_deltacliffs', '08b_deltacontrol']

# scnr.xml (A): block offsets in the scenario tag
VEHICLE_PALETTE = (0x78, 0x28)      # scnr.xml:412 ; element = tagRef Vehicle at +0 (:413)
SQUAD_GROUPS = (maplib.SCNR_SQUAD_GROUPS, 0x24)   # scnr.xml:1608
SQUADS = (maplib.SCNR_SQUADS, 0x74)               # scnr.xml:1613
ZONES = (maplib.SCNR_ZONES, 0x38)                 # scnr.xml:1726
CHARACTER_PALETTE = (0x178, 0x8)    # scnr.xml:1827 ; element = tagRef Character at +0 (:1828)
# Squad Group element: Name ascii[0x20]@0 (:1609), Parent Index i16@0x20 (:1610), Initial Order Index i16@0x22 (:1611)
# Squad element (scnr.xml:1613-1722)
SQ = dict(flags=0x20,         # :1615 flags32
          team=0x24,          # :1631 enum16
          parent_group=0x26,  # :1649 i16
          normal=0x2C,        # :1651 i16 "initial number of actors on normal difficulty"
          insane=0x2E,        # :1652 i16 "... on insane (hard is midway)"
          vehicle=0x34,       # :1662 i16 index into vehicle palette
          character=0x36,     # :1663 i16 index into character palette
          zone=0x38,          # :1664 i16
          vehicle_variant=0x44,  # :1674 stringid
          locations=0x48,     # :1675 tagblock, element 0x64
          script=0x50)        # :1722 ascii[0x20]
LOC_SIZE = 0x64
# Starting Location element (scnr.xml:1675-1721)
SL = dict(name=0x0,           # :1676 stringId
          flags=0x1C,         # :1681 flags32
          character=0x20,     # :1688 i16 (-1 = use squad's)
          vehicle=0x28,       # :1692 i16
          seat=0x2A,          # :1693 enum16
          swarm=0x2E,         # :1708 i16
          actor_variant=0x30,  # :1709 stringId
          vehicle_variant=0x34,  # :1710 stringId
          script=0x40)        # :1718 ascii[0x20]
# char.xml (A): Parent Character tagRef @0x4 (:10), Unit @0xC (:11), Creature @0x14 (:12), General Properties block @0x34 (:21)
# with enum16 Type @+4 (:28)
CHAR_PARENT, CHAR_UNIT, CHAR_CREATURE, CHAR_PROPS = 0x4, 0xC, 0x14, 0x34
UNIT_DEFAULT_TEAM = 0xC0            # bipd.xml:252, vehi.xml:252, crea.xml:287 (enum16)

TEAMS = ['default', 'player', 'human', 'covenant', 'flood', 'sentinel', 'heretic', 'prophet'] + \
        [f'unused{i}' for i in range(8, 16)]                        # scnr.xml:1631-1647 (also bipd.xml:252-)
SEATS = ['default', 'passenger', 'gunner', 'driver', 'small_cargo', 'large_cargo', 'no_driver', 'no_vehicle']  # :1693-1701
SQUAD_FLAGS = {0: 'bit0', 1: 'never_search', 2: 'start_timer_immediately', 3: 'no_timer_delay_forever',
               4: 'magic_sight_after_timer', 5: 'automatic_migration', 6: 'bit6', 7: 'respawn_enabled', 8: 'blind',
               9: 'deaf', 10: 'braindead', 11: '3d_firing_positions', 12: 'initially_placed',
               13: 'units_not_enterable_by_player'}                 # scnr.xml:1616-1629
LOC_FLAGS = {0: 'initially_asleep', 1: 'infection_form_explode', 2: 'bit2', 3: 'always_place', 4: 'initially_hidden'}  # :1682-1686
SPECIES = ['elite', 'jackal', 'grunt', 'hunter', 'engineer', 'assassin', 'player', 'marine', 'crew', 'combat_form',
           'infection_form', 'carrier_form', 'monitor', 'sentinel', 'none', 'mounted_weapon', 'brute', 'prophet',
           'bugger', 'juggernaut']                                  # char.xml:28-48

# Classification is relative to the mission's player side. The player's hero is NOT derivable from map data:
# matg.xml:1066-1109 "Player Representation" (Third Person Unit +0xB0) is one global list shared by all maps and the
# scenario (scnr.xml:1133 Player Starting Locations, :1118 Starting Profile) has no hero/team field (only MP team
# designators), so which hero is played is engine/script state. Explicit table, source U (our knowledge of the campaign):
ARBITER_MAPS = {'04a_gasgiant', '04b_floodlab', '06a_sentinelwalls', '06b_floodzone', '08a_deltacliffs', '08b_deltacontrol'}
PLAYER_SIDE = {c: ('covenant' if c in ARBITER_MAPS else 'human') for c in CAMPAIGN}   # player_team in the JSON
HERO = {c: ('arbiter' if c in ARBITER_MAPS else 'chief') for c in CAMPAIGN}
# SOURCE of the team sets: our knowledge of Halo 2 default allegiances, NOT read from game data (relations are
# runtime/script state: ai_allegiance). Tagged U in the report; confirm with the Mod Tools / telemetry.
HOSTILE = {'chief': {'covenant', 'prophet', 'flood', 'heretic'}, 'arbiter': {'heretic', 'prophet', 'flood', 'human'}}
FRIENDLY = {'chief': {'human', 'player'}, 'arbiter': {'covenant', 'player'}}
# The Great Journey (08b): Johnson, Miranda and the Marines fight beside the Arbiter (source U, campaign knowledge)
HUMAN_ALLIED_ARBITER_MAPS = {'08b_deltacontrol'}


def team_sets(code):
    """(hostile teams, friendly teams) for a campaign map."""
    hero = HERO[code]
    hostile, friendly = set(HOSTILE[hero]), set(FRIENDLY[hero])
    if code in HUMAN_ALLIED_ARBITER_MAPS:
        hostile.discard('human'); friendly.add('human')
    return hostile, friendly


RULE = ('class = f(resolved team, mission hero). Chief missions (all except %s): hostile = %s, friendly = %s. '
        'Arbiter missions (%s): hostile = %s, friendly = %s, except human is friendly in %s. Other resolved teams (sentinel, unusedN) = other '
        '(relation to the player is script-driven; catalog decision later); unresolved = unknown. Which hero is played '
        'is an explicit table (source U, not derivable from map data: scenario/globals carry no per-mission hero). '
        'Resolved team of a starting location = the squad team (scnr Squads +0x24) if not "default", else the '
        'Default Team (+0xC0) of the unit/creature of the effective character (location char idx +0x20 if >=0, '
        'else squad char idx +0x36) via char -> Unit(+0xC) | Creature(+0x14) | Parent Character(+0x4), else of '
        'the vehicle (palette). A squad is hostile/friendly only if all its locations agree (else class other, '
        'mixed=true); a squad with no locations is classed from its squad-level team/character. '
        'Allegiances can change at runtime (ai_allegiance), so this is the static default.' %
        (sorted(ARBITER_MAPS), sorted(HOSTILE['chief']), sorted(FRIENDLY['chief']),
         sorted(ARBITER_MAPS), sorted(HOSTILE['arbiter']), sorted(FRIENDLY['arbiter']),
         sorted(HUMAN_ALLIED_ARBITER_MAPS)))


def flag_names(value, table):
    return [table.get(i, f'bit{i}') for i in range(32) if value >> i & 1]


class Mission:
    def __init__(self, path):
        self.m = m = H2Map(path)
        self.img = m.image
        self.sc = m.scnr()
        self.byid = {t['id']: t for t in m.tags}
        sid_n, self.sid_buf, _, self.sid_tab = struct.unpack_from('<IIII', self.img, 0x30)  # header +0x30..: R CacheFile.cs / scoping 4.1
        self.sid_n = sid_n
        self._team = {}

    # -- primitives
    def i16(self, o): return struct.unpack_from('<h', self.img, o)[0]
    def u16(self, o): return struct.unpack_from('<H', self.img, o)[0]
    def u32(self, o): return struct.unpack_from('<I', self.img, o)[0]
    def ascii(self, o): return self.img[o:o + 0x20].split(b'\0')[0].decode('latin1')

    def stringid(self, v):
        """MCC stringid = u8 length << 24 | u24 index into the header string table (len cross-checked)."""
        if v == 0:
            return None
        idx, ln = v & 0xFFFFFF, v >> 24
        if idx >= self.sid_n:
            return f'#{v:08x}'
        s = self.m.cstr(self.sid_buf + struct.unpack_from('<i', self.img, self.sid_tab + 4 * idx)[0])
        return s if len(s) == ln else f'#{v:08x}'

    def block(self, base, off):
        """(count, abs offset) of a {u32 count, u32 offset} reflexive at absolute `base`+off."""
        c, o = struct.unpack_from('<II', self.img, base + off)
        return c, self.m.index_off + o

    def ref(self, o):
        """Tag dict a TagReference at absolute offset o points to, or None."""
        tid = self.u32(o + 4)
        return None if tid == 0xFFFFFFFF else self.byid.get(tid)

    # -- palettes
    def palette(self, spec):
        n, base = self.m.reflexive(self.sc, spec[0])
        return [self.ref(base + i * spec[1]) for i in range(n)]

    def unit_team(self, tag):
        return TEAMS[self.u16(self.m.tag_base(tag) + UNIT_DEFAULT_TEAM)]

    def char_info(self, tag, depth=0):
        """{'unit','species','team'} for a char tag following Unit | Creature | Parent Character."""
        if tag is None:
            return {'unit': None, 'species': None, 'team': None}
        if tag['id'] in self._team:
            return self._team[tag['id']]
        b = self.m.tag_base(tag)
        unit = self.ref(b + CHAR_UNIT) or self.ref(b + CHAR_CREATURE)
        n, po = self.block(b, CHAR_PROPS)
        sp = None
        if n:
            t = self.u16(po + 4)
            sp = SPECIES[t] if t < len(SPECIES) else f'type{t}'
        info = {'unit': unit['name'] if unit else None, 'species': sp,
                'team': self.unit_team(unit) if unit else None}
        parent = self.ref(b + CHAR_PARENT)
        if parent and depth < 8 and (unit is None or sp is None):
            pi = self.char_info(parent, depth + 1)
            info = {'unit': info['unit'] or pi['unit'], 'species': sp or pi['species'], 'team': info['team'] or pi['team']}
        self._team[tag['id']] = info
        return info

    # -- main dump
    def dump(self):
        chars, vehs = self.palette(CHARACTER_PALETTE), self.palette(VEHICLE_PALETTE)
        cinfo = [self.char_info(t) for t in chars]
        vteam = [self.unit_team(t) if t else None for t in vehs]
        name = lambda pal, i: pal[i]['name'] if 0 <= i < len(pal) and pal[i] else None

        gn, gb = self.m.reflexive(self.sc, SQUAD_GROUPS[0])
        groups = [{'index': i, 'name': self.ascii(gb + i * SQUAD_GROUPS[1]),
                   'parent': self.i16(gb + i * SQUAD_GROUPS[1] + 0x20),
                   'initial_order': self.i16(gb + i * SQUAD_GROUPS[1] + 0x22)} for i in range(gn)]

        def chain(g):
            out, seen = [], set()
            while 0 <= g < len(groups) and g not in seen:
                seen.add(g); out.append(groups[g]['name']); g = groups[g]['parent']
            return out
        for g in groups:
            g['parent_chain'] = chain(g['parent'])

        zn, zb = self.m.reflexive(self.sc, ZONES[0])
        zones = [self.ascii(zb + i * ZONES[1]) for i in range(zn)]

        sn, sb = self.m.reflexive(self.sc, SQUADS[0])
        squads = []
        for q in range(sn):
            e = sb + q * SQUADS[1]
            team_decl = TEAMS[self.u16(e + SQ['team'])]
            qchar, qveh = self.i16(e + SQ['character']), self.i16(e + SQ['vehicle'])
            grp = self.i16(e + SQ['parent_group'])
            nl, lb = self.block(e, SQ['locations'])
            locs = []
            for l in range(nl):
                a = lb + l * LOC_SIZE
                lc, lv = self.i16(a + SL['character']), self.i16(a + SL['vehicle'])
                ec, ev = (lc if lc >= 0 else qchar), (lv if lv >= 0 else qveh)
                ci = cinfo[ec] if 0 <= ec < len(cinfo) else {'unit': None, 'species': None, 'team': None}
                v_team = vteam[ev] if 0 <= ev < len(vteam) else None
                team, src = (team_decl, 'squad') if team_decl != 'default' else \
                    (ci['team'], 'character') if ci['team'] else (v_team, 'vehicle') if v_team else (None, None)
                seat = self.u16(a + SL['seat'])
                locs.append({'index': l, 'name': self.stringid(self.u32(a + SL['name'])),
                             'character': name(chars, ec), 'character_from': 'location' if lc >= 0 else 'squad' if qchar >= 0 else None,
                             'species': ci['species'], 'team': team, 'team_source': src,
                             'vehicle': name(vehs, ev), 'seat': SEATS[seat] if seat < len(SEATS) else f'seat{seat}',
                             'flags': flag_names(self.u32(a + SL['flags']), LOC_FLAGS),
                             'swarm_count': self.i16(a + SL['swarm']),
                             'actor_variant': self.stringid(self.u32(a + SL['actor_variant'])),
                             'vehicle_variant': self.stringid(self.u32(a + SL['vehicle_variant'])),
                             'script': self.ascii(a + SL['script']) or None})
            hostile, friendly = team_sets(pathlib.Path(self.m.scenario_path).name)
            cls_of = lambda t: None if t in (None, 'default') else 'hostile' if t in hostile else 'friendly' if t in friendly else 'other'
            notes = []
            if locs:
                teams = sorted({l['team'] for l in locs if l['team']})
                classes = {cls_of(l['team']) for l in locs}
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
                qi = cinfo[qchar] if 0 <= qchar < len(cinfo) else {'team': None}
                team = team_decl if team_decl != 'default' else qi['team'] or (vteam[qveh] if 0 <= qveh < len(vteam) else None)
                cls = cls_of(team) or 'unknown'
                team_src = ['squad' if team_decl != 'default' else 'character' if qi['team'] else 'vehicle' if team else None]
                notes.append('no starting locations')
            normal, insane = self.i16(e + SQ['normal']), self.i16(e + SQ['insane'])
            if not locs and (normal or insane):
                notes.append('counts > 0 but no starting locations')
            squads.append({'index': q, 'name': self.ascii(e), 'group': grp,
                           'group_name': groups[grp]['name'] if 0 <= grp < len(groups) else None,
                           'group_chain': chain(grp), 'team_declared': team_decl, 'team': team,
                           'team_source': team_src, 'class': cls, 'normal': normal, 'insane': insane,
                           'flags': flag_names(self.u32(e + SQ['flags']), SQUAD_FLAGS),
                           'zone': self.i16(e + SQ['zone']),
                           'character': name(chars, qchar), 'vehicle': name(vehs, qveh),
                           'vehicle_variant': self.stringid(self.u32(e + SQ['vehicle_variant'])),
                           'script': self.ascii(e + SQ['script']) or None,
                           'starting_locations': len(locs), 'locations': locs, 'notes': notes})
        tot = {'squad_groups': gn, 'squads': sn, 'zones': zn, 'starting_locations': sum(s['starting_locations'] for s in squads)}
        for c in ('hostile', 'friendly', 'other', 'unknown'):
            tot[c] = sum(s['class'] == c for s in squads)
        tot['normal_all'] = sum(s['normal'] for s in squads)
        tot['insane_all'] = sum(s['insane'] for s in squads)
        tot['normal_hostile'] = sum(s['normal'] for s in squads if s['class'] == 'hostile')
        tot['insane_hostile'] = sum(s['insane'] for s in squads if s['class'] == 'hostile')
        mp = pathlib.Path(self.m.scenario_path).name
        return {'map': mp, 'player_hero': HERO[mp], 'player_team': PLAYER_SIDE[mp], 'scenario': self.m.scenario_path,
                # tag_id = the char tag's datum handle, which the runtime actor stores at +0x54 (h2-kill-path.md, QA M5);
                # tag_index = id & 0xFFFF = its position in the map's tag table, so a live actor maps to this entry
                'characters': [{'index': i, 'name': t['name'] if t else None, 'tag_id': t['id'] if t else None,
                                'tag_index': (t['id'] & 0xFFFF) if t else None, **cinfo[i]} for i, t in enumerate(chars)],
                'vehicles': [{'index': i, 'name': t['name'] if t else None, 'team': vteam[i]} for i, t in enumerate(vehs)],
                'zones': zones, 'squad_groups': groups, 'squads': squads, 'totals': tot}


def dump(path):
    return Mission(path).dump()


def build(maps_dir):
    maps_dir = pathlib.Path(maps_dir)
    out = {'_meta': {'game': 'halo2_mcc', 'source': 'scenario tags of the 15 campaign maps (read-only)',
                     'classification_rule': RULE,
                     'fields': {'normal/insane': 'scnr Squads +0x2C/+0x2E "initial number of actors" on normal/insane; hard is midway',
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
        print(c, {k: t[k] for k in ('squads', 'hostile', 'friendly', 'other', 'unknown', 'normal_hostile', 'insane_hostile')})
