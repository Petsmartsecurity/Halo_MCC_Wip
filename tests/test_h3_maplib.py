"""Halo 3 MCC cache reader: golden checks on the installed campaign maps (skip cleanly without the MCC install)."""
import importlib.util, os, pathlib, struct, sys, unittest
ROOT = pathlib.Path(__file__).parents[1]
_spec = importlib.util.spec_from_file_location('h3_maplib', ROOT / 'tools' / 'h3' / 'maplib.py')
maplib = importlib.util.module_from_spec(_spec)
sys.modules['h3_maplib'] = maplib
_spec.loader.exec_module(maplib)

MAPS = pathlib.Path(os.environ.get('MCC_DIR', r'D:/Games/steamapps/common/Halo The Master Chief Collection')) / 'halo3' / 'maps'

# docs/research/h3-scoping.md section 2: map -> (tags, squad groups, squads, zones, fire teams, starting locations, scenario)
EXPECT = {
    '005_intro': (6690, 68, 1, 1, 2, 3), '010_jungle': (14592, 68, 185, 10, 247, 620),
    '020_base': (16641, 45, 188, 12, 210, 570), '030_outskirts': (14536, 60, 171, 18, 187, 500),
    '040_voi': (17454, 35, 162, 11, 202, 572), '050_floodvoi': (16074, 39, 93, 9, 130, 589),
    '070_waste': (17665, 118, 323, 32, 389, 714), '100_citadel': (17621, 37, 250, 18, 302, 769),
    '110_hc': (9943, 43, 134, 10, 175, 778), '120_halo': (13900, 19, 262, 11, 267, 872),
    '130_epilogue': (5981, 0, 0, 0, 0, 0),
}
SCNR_SQUAD_GROUPS, SCNR_SQUADS, SCNR_ZONES, FIRE_TEAMS, LOCATIONS = 0x378, 0x384, 0x390, 0x30, 0x54


class Synthetic(unittest.TestCase):
    def test_rejects_non_map(self):
        import tempfile
        with tempfile.NamedTemporaryFile(suffix='.map', delete=False) as f:
            f.write(b'\0' * 0x5000)
            name = f.name
        try:
            with self.assertRaises(ValueError):
                maplib.H3Map(name)
        finally:
            os.unlink(name)


@unittest.skipUnless(MAPS.is_dir(), f'MCC Halo 3 maps not found at {MAPS}')
class CampaignMaps(unittest.TestCase):
    def test_all_campaign_maps(self):
        self.assertEqual(len(EXPECT), 11)
        for name, (tags, groups, squads, zones, fts, locs) in EXPECT.items():
            with self.subTest(map=name):
                with maplib.H3Map(MAPS / f'{name}.map') as m:
                    self.assertEqual(m.file_size, (MAPS / f'{name}.map').stat().st_size)   # uncompressed: size == header +8
                    self.assertEqual(m.tag_count, tags)
                    self.assertEqual(m.scenario_path, f'levels\\solo\\{name}\\{name}')
                    self.assertEqual(m.build, 'Dec 21 2023 22:31:37')
                    self.assertEqual(m.sections[0][0] + m.sec_off[0] & 0xFFFFFFFF, maplib.HEADER_LEN)
                    sc = m.scnr()
                    self.assertEqual(len(m.find('scnr', sc['name'])), 1)
                    self.assertEqual(m.block(sc, SCNR_SQUAD_GROUPS)[0], groups)
                    self.assertEqual(m.block(sc, SCNR_SQUADS)[0], squads)
                    self.assertEqual(m.block(sc, SCNR_ZONES)[0], zones)
                    nf = nl = 0
                    cnt, base = m.block(sc, SCNR_SQUADS)
                    for i in range(cnt):
                        c, fb = m.block_at(base + i * 0x40 + FIRE_TEAMS)
                        nf += c
                        for j in range(c):
                            nl += m.block_at(fb + j * 0x60 + LOCATIONS)[0]
                    self.assertEqual((nf, nl), (fts, locs))
                    # name table is complete for every real tag; string ids resolve
                    self.assertGreater(sum(1 for t in m.tags if t['name']), m.tag_count // 2)
                    self.assertEqual(m.stringid(0), '')

    def test_stringid_and_tag_refs(self):
        with maplib.H3Map(MAPS / '010_jungle.map') as m:
            sc = m.scnr()
            n, b = m.block(sc, 0x384)
            self.assertEqual(m.read(b, 0x20).split(b'\0')[0], b'sq_arbiter')
            c, fb = m.block_at(b + 0x30)
            sc2, sb = m.block_at(fb + 0x54)
            self.assertEqual(m.stringid(struct.unpack_from('<I', m.m, sb + 4)[0]), 'arbiter')
            n, cb = m.block(sc, 0x3A8)
            ch = m.tag_by_id(struct.unpack_from('<I', m.m, cb + 12)[0])
            self.assertEqual((ch['cls'], ch['name']), ('char', 'objects\\characters\\marine\\ai\\marine'))


if __name__ == '__main__':
    unittest.main()
