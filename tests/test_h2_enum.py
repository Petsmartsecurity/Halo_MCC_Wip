"""Halo 2 MCC AI enumeration: offsets vs Assembly XML, golden JSON, per-map counts, spot checks.
Map checks skip cleanly without the MCC install; XML checks skip without upstream/Assembly."""
import importlib.util, json, os, pathlib, sys, unittest
ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(pathlib.Path(__file__).parent))


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod

# unique names: tools/h1 also has enum_actors.py / tagdef.py in the same unittest process
xmldef = _load('h2_xmldef', 'tools/h2/xmldef.py')
enum = _load('h2_enum_actors', 'tools/h2/enum_actors.py')

MAPS = pathlib.Path(os.environ.get('MCC_DIR', r'D:/Games/steamapps/common/Halo The Master Chief Collection')) \
    / 'halo2' / 'h2_maps_win64_dx11'
GOLDEN = ROOT / 'data' / 'halo2' / 'actors.json'
HAVE_XML = (xmldef.PLUGINS / 'scnr.xml').exists()


class Synthetic(unittest.TestCase):
    def test_flag_names(self):
        self.assertEqual(enum.flag_names(0b10000010, enum.SQUAD_FLAGS), ['never_search', 'respawn_enabled'])
        self.assertEqual(enum.flag_names(1 << 20, enum.LOC_FLAGS), ['bit20'])

    def test_json_is_stable(self):
        a = {'b': [1, {'z': 1, 'a': 2}], 'a': None}
        self.assertEqual(enum.to_json(a), enum.to_json(json.loads(enum.to_json(a))))
        self.assertTrue(enum.to_json(a).endswith('\n'))

    def test_arbiter_maps_table(self):
        # the hero is not derivable from map data (see enum_actors.py comment), so the table is pinned here
        self.assertEqual(enum.ARBITER_MAPS, {'04a_gasgiant', '04b_floodlab', '06a_sentinelwalls', '06b_floodzone',
                                             '08a_deltacliffs', '08b_deltacontrol'})
        self.assertEqual(sorted(enum.PLAYER_SIDE.values()).count('covenant'), 6)
        self.assertEqual(enum.PLAYER_SIDE['01b_spacestation'], 'human')
        for hero in ('chief', 'arbiter'):
            self.assertFalse(enum.HOSTILE[hero] & enum.FRIENDLY[hero])

    def test_team_table_has_16_entries(self):
        self.assertEqual(len(enum.TEAMS), 16)
        self.assertEqual(enum.TEAMS[3], 'covenant')


@unittest.skipUnless(HAVE_XML, 'upstream/Assembly not present')
class AssemblyLayout(unittest.TestCase):
    """The tagdef.py pattern: declared sizes vs computed extents, plus our constants vs the XML field offsets."""

    def test_element_sizes(self):
        s = xmldef.load('scnr')
        for path in [('Squad Groups',), ('Squads',), ('Squads', 'Starting Locations'), ('Zones',),
                     ('Character Palette',), ('Vehicle Palette',)]:
            with self.subTest(block=path):
                declared, computed, overlaps = xmldef.check_size(xmldef.block(s, *path))
                self.assertEqual((declared, overlaps), (computed, []))
        c = xmldef.load('char')
        self.assertEqual(xmldef.check_size(c)[:2], (0x104, 0x104))
        self.assertEqual(xmldef.check_size(xmldef.block(c, 'General Properties'))[:2], (0xC, 0xC))

    def test_constants_match_xml(self):
        s = xmldef.load('scnr')
        top = xmldef.fields(s)
        for name, spec in [('Squad Groups', enum.SQUAD_GROUPS), ('Squads', enum.SQUADS), ('Zones', enum.ZONES),
                           ('Character Palette', enum.CHARACTER_PALETTE), ('Vehicle Palette', enum.VEHICLE_PALETTE)]:
            off, node = top[name]
            self.assertEqual((off, int(node.get('elementSize'), 16)), spec, name)
        sq = xmldef.block(s, 'Squads')
        f = xmldef.fields(sq)
        want = {'flags': 'Flags', 'team': 'Team', 'parent_group': 'Parent Squad Group Index',
                'normal': 'Normal Difficulty Count', 'insane': 'Insane Difficulty Count',
                'vehicle': 'Vehicle Type Index', 'character': 'Character Type Index', 'zone': 'Initial Zone Index',
                'vehicle_variant': 'Vehicle Variant', 'locations': 'Starting Locations', 'script': 'Placement Script'}
        for k, n in want.items():
            self.assertEqual(f[n][0], enum.SQ[k], k)
        self.assertEqual(int(f['Starting Locations'][1].get('elementSize'), 16), enum.LOC_SIZE)
        lf = xmldef.fields(xmldef.block(s, 'Squads', 'Starting Locations'))
        want = {'name': 'Name', 'flags': 'Flags', 'character': 'Character Type Index', 'vehicle': 'Vehicle Type Index',
                'seat': 'Seat Type', 'swarm': 'Swarm Count', 'actor_variant': 'Actor Variant Name',
                'vehicle_variant': 'Vehicle Variant Name', 'script': 'Placement Script'}
        for k, n in want.items():
            self.assertEqual(lf[n][0], enum.SL[k], k)
        g = xmldef.fields(xmldef.block(s, 'Squad Groups'))
        self.assertEqual((g['Parent Index'][0], g['Initial Order Index'][0]), (0x20, 0x22))

    def test_char_and_unit_offsets(self):
        c = xmldef.fields(xmldef.load('char'))
        self.assertEqual((c['Parent Character'][0], c['Unit'][0], c['Creature'][0], c['General Properties'][0]),
                         (enum.CHAR_PARENT, enum.CHAR_UNIT, enum.CHAR_CREATURE, enum.CHAR_PROPS))
        for n in ('bipd', 'vehi', 'crea'):
            self.assertEqual(xmldef.fields(xmldef.load(n))['Default Team'][0], enum.UNIT_DEFAULT_TEAM, n)

    def test_enums_match_xml(self):
        def opts(node):
            return [o.get('name').lower().replace(' ', '_') for o in node]
        s = xmldef.load('scnr')
        sq = xmldef.block(s, 'Squads')
        team = [o.lower() for o in [x.get('name') for x in xmldef.fields(sq)['Team'][1]]]
        self.assertEqual(team, enum.TEAMS)
        loc = xmldef.block(s, 'Squads', 'Starting Locations')
        seat = [x.get('name').lower().replace(' ', '_') for x in xmldef.fields(loc)['Seat Type'][1]]
        self.assertEqual(seat, enum.SEATS)
        bits = {int(b.get('index')): b.get('name') for b in xmldef.fields(sq)['Flags'][1]}
        self.assertEqual(sorted(bits), sorted(enum.SQUAD_FLAGS))
        spec = [x.get('name').lower().replace(' ', '_') for x in
                xmldef.fields(xmldef.block(xmldef.load('char'), 'General Properties'))['Type'][1]]
        self.assertEqual(spec, enum.SPECIES)


@unittest.skipUnless(MAPS.is_dir(), f'MCC Halo 2 maps not found at {MAPS}')
class CampaignEnum(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.live = enum.build(MAPS)   # one map in memory at a time (Mission is dropped after dump)
        cls.golden_bytes = GOLDEN.read_bytes()

    def test_golden_byte_identical(self):
        self.assertEqual(enum.to_json(self.live).encode('utf-8'), self.golden_bytes)

    def test_squad_counts_match_maplib(self):
        from test_h2_maplib import EXPECT
        self.assertEqual(set(EXPECT), set(enum.CAMPAIGN))
        total = 0
        for name, (ng, nq, nz) in EXPECT.items():
            with self.subTest(map=name):
                m = self.live[name]
                self.assertEqual((len(m['squad_groups']), len(m['squads']), len(m['zones'])), (ng, nq, nz))
                self.assertEqual([s['index'] for s in m['squads']], list(range(nq)))
                total += nq
        self.assertEqual(total, 1807)

    def test_every_squad_has_team_or_flag(self):
        for name in enum.CAMPAIGN:
            for s in self.live[name]['squads']:
                self.assertIn(s['class'], ('hostile', 'friendly', 'other', 'unknown'))
                if s['class'] == 'unknown':
                    self.assertTrue(s['notes'], (name, s['name']))      # flagged with a reason
                else:
                    self.assertTrue(s['team'], (name, s['name']))

    def test_hostile_squads_have_locations_or_reason(self):
        for name in enum.CAMPAIGN:
            for s in self.live[name]['squads']:
                if s['class'] == 'hostile' and not s['starting_locations']:
                    self.assertIn('no starting locations', s['notes'], (name, s['name']))
                self.assertEqual(s['starting_locations'], len(s['locations']))

    def test_stringids_resolve(self):
        for name in enum.CAMPAIGN:
            for s in self.live[name]['squads']:
                for loc in s['locations']:
                    for f in ('name', 'actor_variant', 'vehicle_variant'):
                        self.assertFalse((loc[f] or '').startswith('#'), (name, s['name'], f))

    def test_totals_consistent(self):
        for name in enum.CAMPAIGN:
            t = self.live[name]['totals']
            self.assertEqual(t['hostile'] + t['friendly'] + t['other'] + t['unknown'], t['squads'])
            self.assertEqual(t['normal_hostile'], sum(s['normal'] for s in self.live[name]['squads'] if s['class'] == 'hostile'))

    def test_player_team_recorded(self):
        for name in enum.CAMPAIGN:
            m = self.live[name]
            self.assertEqual((m['player_hero'], m['player_team']),
                             ('arbiter', 'covenant') if name in enum.ARBITER_MAPS else ('chief', 'human'))

    def test_hostility_is_relative_to_player(self):
        # Chief mission: covenant hostile, human friendly
        m = self.live['01b_spacestation']['squads']
        self.assertTrue(any(s['team'] == 'covenant' and s['class'] == 'hostile' for s in m))
        self.assertFalse(any(s['team'] == 'covenant' and s['class'] != 'hostile' for s in m))
        self.assertEqual(next(s for s in m if s['name'] == '1st_hum_johnson')['class'], 'friendly')
        # Arbiter mission 04a: covenant allies, heretics hostile
        a = self.live['04a_gasgiant']['squads']
        self.assertTrue(any(s['team'] == 'covenant' and s['class'] == 'friendly' for s in a))
        heretic = [s for s in a if s['team'] == 'heretic']
        self.assertTrue(heretic and all(s['class'] == 'hostile' for s in heretic))
        # Arbiter missions never class covenant as hostile; Chief missions never class human as hostile
        for name in enum.CAMPAIGN:
            for s in self.live[name]['squads']:
                if name in enum.ARBITER_MAPS:
                    self.assertFalse(s['team'] == 'covenant' and s['class'] == 'hostile', (name, s['name']))
                if name not in enum.ARBITER_MAPS or name in enum.HUMAN_ALLIED_ARBITER_MAPS:
                    self.assertFalse(s['team'] == 'human' and s['class'] == 'hostile', (name, s['name']))
        # The Great Journey: Johnson and Miranda fight beside the Arbiter
        gj = {s['name']: s['class'] for s in self.live['08b_deltacontrol']['squads']}
        self.assertEqual((gj['e13_mars_johnson'], gj['e13_mars_miranda']), ('friendly', 'friendly'))
        self.assertEqual(enum.HUMAN_ALLIED_ARBITER_MAPS, {'08b_deltacontrol'})

    def test_spot_checks(self):
        m = self.live['01b_spacestation']
        s0 = m['squads'][0]
        self.assertEqual((s0['name'], s0['class'], s0['team']), ('1st_hum_johnson', 'friendly', 'human'))
        self.assertEqual(s0['group_chain'], ['1st_hum_balcony', '1st_hum'])
        self.assertEqual(s0['locations'][0]['species'], 'marine')
        self.assertIn('elite', {loc['species'] for s in m['squads'] if s['class'] == 'hostile' for loc in s['locations']})
        # sentinels are recorded, not dropped, and are not classed hostile by the static rule
        sen = [s for s in self.live['06a_sentinelwalls']['squads'] if s['team'] == 'sentinel']
        self.assertTrue(sen and all(s['class'] == 'other' for s in sen))
        # flood stays in the data and is hostile
        self.assertTrue(any(s['team'] == 'flood' and s['class'] == 'hostile' for s in self.live['04b_floodlab']['squads']))
        self.assertEqual(self.live['00a_introduction']['totals']['squads'], 0)


class CharacterTagIndex(unittest.TestCase):
    def test_tag_index_is_tag_table_position(self):
        """Runtime actor+0x54 holds the char tag datum handle; its low 16 bits must be the tag-table position
        (h2-kill-path.md QA M5) so live kills map to actors.json characters offline."""
        if not MAPS.is_dir():
            self.skipTest('no install')
        for name in ('03a_oldmombasa', '08b_deltacontrol'):
            m = enum.H2Map(MAPS / f'{name}.map')
            for c in enum.dump(MAPS / f'{name}.map')['characters']:
                if c['tag_id'] is None:
                    continue
                t = m.tags[c['tag_index']]
                self.assertEqual((t['id'], t['cls'], t['name']), (c['tag_id'], 'char', c['name']), (name, c))
            del m


if __name__ == '__main__':
    unittest.main()
