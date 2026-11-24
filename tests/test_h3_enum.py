"""Halo 3 actor enumeration: constants re-checked against the Assembly Halo3MCC XML, golden regeneration vs data/halo3/actors.json."""
import importlib.util, json, os, pathlib, sys, unittest
import xml.etree.ElementTree as ET
ROOT = pathlib.Path(__file__).parents[1]
_spec = importlib.util.spec_from_file_location('h3_enum_actors', ROOT / 'tools' / 'h3' / 'enum_actors.py')
ea = importlib.util.module_from_spec(_spec)
sys.modules['h3_enum_actors'] = ea
_spec.loader.exec_module(ea)
PLUG = ROOT / 'upstream' / 'Assembly' / 'src' / 'Assembly' / 'Plugins' / 'Halo3MCC'
MCC = pathlib.Path(os.environ.get('MCC_DIR', r'D:/Games/steamapps/common/Halo The Master Chief Collection'))
MAPS = MCC / 'halo3' / 'maps'
DATA = ROOT / 'data' / 'halo3' / 'actors.json'


def child(node, name):
    return next(c for c in node if c.get('name') == name)


@unittest.skipUnless(PLUG.is_dir(), 'upstream/Assembly not present')
class XmlLayout(unittest.TestCase):
    def test_constants_match_plugin_xml(self):
        s = ET.parse(PLUG / 'scnr.xml').getroot()
        for spec, name in ((ea.SQUAD_GROUPS, 'Squad Groups'), (ea.SQUADS, 'Squads'), (ea.ZONES, 'Zones'),
                           (ea.CHARACTER_PALETTE, 'Character Palette'), (ea.VEHICLE_PALETTE, 'Vehicle Palette')):
            n = child(s, name)
            self.assertEqual((int(n.get('offset'), 16), int(n.get('elementSize'), 16)), spec, name)
        sq = child(s, 'Squads')
        for key, name in (('team', 'Team'), ('parent_group', 'Parent Squad Group Index'), ('zone', 'Initial Zone Index'),
                          ('fire_teams', 'Fire-Teams'), ('flags', 'Flags')):
            self.assertEqual(int(child(sq, name).get('offset'), 16), ea.SQ[key], name)
        ft = child(sq, 'Fire-Teams')
        self.assertEqual(int(ft.get('elementSize'), 16), ea.FT_SIZE)
        for key, name in (('place_on', 'Place On'), ('normal', 'Normal Difficulty Count'), ('character', 'Character Type Index'),
                          ('vehicle', 'Vehicle Type Index'), ('locations', 'Starting Locations')):
            self.assertEqual(int(child(ft, name).get('offset'), 16), ea.FT[key], name)
        sl = child(ft, 'Starting Locations')
        self.assertEqual(int(sl.get('elementSize'), 16), ea.LOC_SIZE)
        for key, name in (('place_on', 'Place On'), ('name', 'Name'), ('character', 'Character Type Index'),
                          ('vehicle', 'Vehicle Type Index'), ('seat', 'Seat Type'), ('actor_variant', 'Actor Variant Name'),
                          ('flags', 'Flags')):
            self.assertEqual(int(child(sl, name).get('offset'), 16), ea.SL[key], name)
        c = ET.parse(PLUG / 'char.xml').getroot()
        self.assertEqual(int(child(c, 'Unit').get('offset'), 16), ea.CHAR_UNIT)
        self.assertEqual(int(child(c, 'Parent Character').get('offset'), 16), ea.CHAR_PARENT)
        self.assertEqual(int(child(c, 'Creature').get('offset'), 16), ea.CHAR_CREATURE)
        self.assertEqual(int(child(c, 'General Properties').get('offset'), 16), ea.CHAR_PROPS)
        b = ET.parse(PLUG / 'bipd.xml').getroot()
        self.assertEqual(int(child(b, 'Default Team').get('offset'), 16), ea.UNIT_DEFAULT_TEAM)
        names = [o.get('name').lower() for o in child(child(s, 'Squads'), 'Team')]
        self.assertEqual(names[:9], ea.TEAMS[:9])


@unittest.skipUnless(MAPS.is_dir() and DATA.exists(), 'MCC Halo 3 maps or data/halo3/actors.json missing')
class Golden(unittest.TestCase):
    def test_regenerates_byte_identically(self):
        text = ea.to_json(ea.build(MAPS)).encode('utf-8')
        self.assertEqual(DATA.read_bytes(), text, 'run: python -I tools/h3/enum_actors.py <halo3/maps> data/halo3/actors.json')

    def test_totals(self):
        d = json.loads(DATA.read_bytes())
        t = d['010_jungle']['totals']
        self.assertEqual((t['squads'], t['fire_teams'], t['starting_locations'], t['normal_hostile']), (185, 247, 620, 376))
        self.assertEqual(sum(d[c]['totals']['squads'] for c in ea.CAMPAIGN), 1769)
        self.assertEqual(d['130_epilogue']['totals']['squads'], 0)
        # the Arbiter ('dervish') is friendly although his unit team is covenant
        arb = next(s for s in d['010_jungle']['squads'] if s['name'] == 'sq_arbiter')
        self.assertEqual(arb['class'], 'friendly')


if __name__ == '__main__':
    unittest.main()
