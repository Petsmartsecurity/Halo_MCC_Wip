"""Halo: Reach actor enumeration: constants re-checked against the Assembly ReachMCC XML, golden regeneration vs data/reach/actors.json
(skips without MCC), and the scoping-doc hostile estimates (docs/research/reach-scoping.md section 2)."""
import importlib.util, json, os, pathlib, sys, unittest
import xml.etree.ElementTree as ET
ROOT = pathlib.Path(__file__).parents[1]
_spec = importlib.util.spec_from_file_location('reach_enum_actors', ROOT / 'tools' / 'reach' / 'enum_actors.py')
ea = importlib.util.module_from_spec(_spec)
sys.modules['reach_enum_actors'] = ea
_spec.loader.exec_module(ea)
PLUG = ROOT / 'upstream' / 'Assembly' / 'src' / 'Assembly' / 'Plugins'
MCC = pathlib.Path(os.environ.get('MCC_DIR', r'D:/Games/steamapps/common/Halo The Master Chief Collection'))
MAPS = MCC / 'haloreach' / 'maps'
DATA = ROOT / 'data' / 'reach' / 'actors.json'
# map -> (squads, hostile, friendly, other, unknown, normal hostile designer, normal hostile designer+templated): scoping section 2
EXPECT = {'m10': (120, 87, 28, 5, 0, 214, 391), 'm20': (145, 106, 39, 0, 0, 226, 332), 'm30': (163, 152, 6, 3, 2, 421, 759),
          'm35': (156, 126, 30, 0, 0, 290, 502), 'm45': (174, 117, 47, 0, 10, 317, 408), 'm50': (245, 157, 88, 0, 0, 297, 506),
          'm52': (196, 138, 57, 0, 1, 254, 508), 'm60': (239, 198, 27, 0, 14, 488, 952), 'm70': (157, 121, 29, 0, 7, 284, 346),
          'm70_bonus': (77, 77, 0, 0, 0, 205, 242)}


def child(node, name):
    return next(c for c in node if c.get('name') == name)


def off(node):
    return int(node.get('offset'), 16)


class Pure(unittest.TestCase):
    def test_class_helpers(self):
        self.assertEqual(ea.place_on(0), ['all'])
        self.assertEqual(ea.place_on(0b1010), ['normal', 'legendary'])
        self.assertTrue(ea.active(0, 'easy') and ea.active(0b10, 'normal') and not ea.active(0b10, 'easy'))
        self.assertEqual(ea.TEAMS[3], 'covenant')


@unittest.skipUnless((PLUG / 'ReachMCC' / 'scnr.xml').is_file(), 'upstream/Assembly not present')
class XmlLayout(unittest.TestCase):
    def test_constants_match_plugin_xml(self):
        s = ET.parse(PLUG / 'ReachMCC' / 'scnr.xml').getroot()
        for spec, name in ((ea.SQUAD_GROUPS, 'Squad Groups'), (ea.SQUADS, 'Squads'), (ea.ZONES, 'Zones'),
                           (ea.CHARACTER_PALETTE, 'Character Palette'), (ea.VEHICLE_PALETTE, 'Vehicle Palette')):
            n = child(s, name)
            self.assertEqual((off(n), int(n.get('elementSize'), 16)), spec, name)
        sq = child(s, 'Squads')
        for key, name in (('flags', 'Flags'), ('team', 'Team'), ('parent_group', 'Parent Squad Group Index'), ('zone', 'Initial Zone Index'),
                          ('spawn_points', 'Spawn Points'), ('designer_cells', 'Designer Cells'), ('templated_cells', 'Templated Cells')):
            self.assertEqual(off(child(sq, name)), ea.SQ[key], name)
        sp = child(sq, 'Spawn Points')
        self.assertEqual(int(sp.get('elementSize'), 16), ea.SP_SIZE)
        for key, name in (('place_on', 'Difficulty Flags'), ('name', 'Name'), ('cell', 'Cell Index'), ('flags', 'Flags'),
                          ('character', 'Character Type Index'), ('vehicle', 'Vehicle Type Index'), ('actor_variant', 'Actor Variant Name')):
            self.assertEqual(off(child(sp, name)), ea.SP[key], name)
        for blk in ('Designer Cells', 'Templated Cells'):
            cell = child(sq, blk)
            self.assertEqual(int(cell.get('elementSize'), 16), ea.CELL_SIZE)
            for key, name in (('name', 'Name'), ('place_on', 'Difficulty Flags'), ('normal', 'Normal Difficulty Count'),
                              ('character_types', 'Character Type'), ('vehicle', 'Vehicle Type Index')):
                self.assertEqual(off(child(cell, name)), ea.CELL[key], (blk, name))
            ct = child(cell, 'Character Type')
            self.assertEqual(int(ct.get('elementSize'), 16), ea.CT_SIZE)
            self.assertEqual(off(child(ct, 'Character Type Index')), ea.CT_CHARACTER)
        self.assertEqual([o.get('name').lower().replace(' ', '_') for o in child(sq, 'Team')], ea.TEAMS)
        c = ET.parse(PLUG / 'Reach' / 'char.xml').getroot()
        self.assertEqual((off(child(c, 'Parent Character')), off(child(c, 'Unit'))), (ea.CHAR_PARENT, ea.CHAR_UNIT))
        b = ET.parse(PLUG / 'ReachMCC' / 'bipd.xml').getroot()
        self.assertEqual(off(child(b, 'Default Team')), ea.UNIT_DEFAULT_TEAM)


@unittest.skipUnless(MAPS.is_dir() and DATA.exists(), 'MCC Halo: Reach maps or data/reach/actors.json missing')
class Golden(unittest.TestCase):
    def test_regenerates_byte_identically(self):
        self.assertEqual(DATA.read_bytes(), ea.to_json(ea.build(MAPS)).encode('utf-8'),
                         'run: python -I tools/reach/enum_actors.py <haloreach/maps> data/reach/actors.json')

    def test_totals_match_scoping_doc(self):
        d = json.loads(DATA.read_bytes())
        for code, want in EXPECT.items():
            t = d[code]['totals']
            got = (t['squads'], t['hostile'], t['friendly'], t['other'], t['unknown'], t['normal_hostile_designer'],
                   t['normal_hostile_designer_templated'])
            self.assertEqual(got, want, code)
        for code in ('m05', 'm70_a'):
            self.assertEqual(d[code]['totals']['squads'], 0)

    def test_vehicle_crews_hostile_by_name(self):
        d = json.loads(DATA.read_bytes())
        ch = {c['name'].split('\\')[-1]: c for c in d['m10']['characters'] if c['name']}
        self.assertEqual((ch['null_cov_flying']['team'], ch['null_cov_flying']['source']), ('covenant', 'name'))
        self.assertEqual(ch['null_human_flying']['team'], 'human')
        self.assertEqual(ch['reach_moa']['team'], 'default')
        n = sum(1 for m in d.values() if isinstance(m, dict) and 'squads' in m for s in m['squads']
                if s['team_declared'] == 'default' and s['class'] == 'hostile' and any(
                    c.endswith('null_cov_flying') or c.endswith('null_cov_default') for c in
                    [x for k in ('designer_cells', 'templated_cells') for cell in s[k] for x in cell['characters'] if x]))
        self.assertGreater(n, 0)

    def test_templated_cells_duplicate_designer_cells(self):
        # QA M1: templated cells are exact copies of designer cells and no squad is templated-only, so the scan basis is the designer count
        d = json.loads(DATA.read_bytes())
        key = lambda c: (c['name'], c['normal'], c['place_on_flags'], c['characters'], c['vehicle'])
        n = 0
        for code in EXPECT:
            self.assertTrue(d[code]['totals']['templated_duplicates_designer'], code)
            for s in d[code]['squads']:
                if s['templated_cells']:
                    n += 1
                    self.assertEqual([key(c) for c in s['templated_cells']], [key(c) for c in s['designer_cells']], (code, s['name']))
        self.assertGreater(n, 500)

    def test_scan_basis_excludes_crewless_vehicles(self):
        d = json.loads(DATA.read_bytes())
        for code in EXPECT:
            t = d[code]['totals']
            self.assertEqual(t['normal_hostile'] + t['normal_hostile_vehicles_only'], t['normal_hostile_designer'], code)
            self.assertLessEqual(t['normal_hostile'], t['normal_hostile_designer'])
        self.assertEqual((d['m45']['totals']['normal_hostile'], d['m45']['totals']['normal_hostile_vehicles_only']), (184, 133))
        self.assertGreater(d['m45']['totals']['normal_hostile_vehicles_only'] / d['m45']['totals']['normal_hostile_designer'], 0.4)


if __name__ == '__main__':
    unittest.main()
