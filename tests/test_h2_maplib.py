"""Halo 2 MCC cache reader: synthetic unit tests + golden checks on the installed campaign maps.
The map checks skip cleanly if the MCC install is absent."""
import importlib.util, os, pathlib, struct, sys, unittest, zlib
ROOT = pathlib.Path(__file__).parents[1]
# Load under a unique name: tools/h1/maplib.py is also called `maplib` and the suite shares one process.
_spec = importlib.util.spec_from_file_location('h2_maplib', ROOT / 'tools' / 'h2' / 'maplib.py')
maplib = importlib.util.module_from_spec(_spec)
sys.modules['h2_maplib'] = maplib
_spec.loader.exec_module(maplib)

MAPS = pathlib.Path(os.environ.get('MCC_DIR', r'D:/Games/steamapps/common/Halo The Master Chief Collection')) \
    / 'halo2' / 'h2_maps_win64_dx11'

# docs/research/h2-scoping.md section 4.1: map -> (squad groups, squads, zones)
EXPECT = {
    '00a_introduction': (0, 0, 0), '01a_tutorial': (0, 6, 2), '01b_spacestation': (60, 117, 11),
    '03a_oldmombasa': (48, 132, 14), '03b_newmombasa': (41, 93, 11), '04a_gasgiant': (36, 146, 57),
    '04b_floodlab': (38, 149, 23), '05a_deltaapproach': (46, 197, 15), '05b_deltatowers': (36, 157, 24),
    '06a_sentinelwalls': (27, 113, 27), '06b_floodzone': (81, 170, 23), '07a_highcharity': (52, 252, 20),
    '07b_forerunnership': (33, 78, 25), '08a_deltacliffs': (38, 85, 11), '08b_deltacontrol': (57, 112, 18),
}


class ChunkTable(unittest.TestCase):
    def test_parse_and_inflate_with_stored_chunk(self):
        a, b = b'A' * 100, b'B' * 50
        za = zlib.compress(a)
        buf = bytearray(b'\0' * 16)
        off_a = len(buf); buf += za
        off_b = len(buf); buf += b                       # stored
        table = len(buf)
        buf += struct.pack('<iIiI', len(za), off_a, -len(b), off_b)
        entries = maplib.parse_chunk_table(bytes(buf), table, 2)
        self.assertEqual(entries, [(len(za), off_a), (-len(b), off_b)])
        self.assertEqual(maplib.inflate_chunks(bytes(buf), entries, 0x40000), a + b)

    def test_stored_chunk_past_eof_rejected(self):
        with self.assertRaises(ValueError):
            maplib.inflate_chunks(b'xx', [(-10, 0)], 0x40000)

    def test_oversize_chunk_rejected(self):
        z = zlib.compress(b'A' * 100)
        with self.assertRaises(ValueError):
            maplib.inflate_chunks(z, [(len(z), 0)], 50)


@unittest.skipUnless(MAPS.is_dir(), f'MCC Halo 2 maps not found at {MAPS}')
class CampaignMaps(unittest.TestCase):
    def test_all_campaign_maps(self):
        self.assertEqual(len(EXPECT), 15)
        total = 0
        for name, want in EXPECT.items():
            with self.subTest(map=name):
                path = MAPS / f'{name}.map'
                self.assertTrue(path.exists(), path)
                m = maplib.H2Map(path)
                raw_hdr = m.image[:0x380]
                self.assertEqual(len(m.image), struct.unpack_from('<I', raw_hdr, 8)[0])
                self.assertEqual(len(m.tags), struct.unpack_from('<I', raw_hdr, 0x20)[0])
                sc = m.scnr()
                self.assertEqual(len(m.find('scnr')), 1)
                self.assertEqual(sc['name'], m.scenario_path)
                self.assertEqual(sc['name'], raw_hdr[0xD0:0x1D0].split(b'\0')[0].decode())
                self.assertEqual(sc['id'], m.scenario_id)
                got = tuple(m.reflexive(sc, o)[0] for o in
                            (maplib.SCNR_SQUAD_GROUPS, maplib.SCNR_SQUADS, maplib.SCNR_ZONES))
                self.assertEqual(got, want)
                self.assertEqual(len(m.elements(sc, maplib.SCNR_SQUADS, 116)), want[1])
                total += got[1]
                del m
        self.assertEqual(total, 1807)

    def test_squad_names_decode(self):
        # Squad / Squad Group "Name" = ascii[0x20] at +0 (upstream/Assembly .../Halo2MCC/scnr.xml:1609,1614);
        # real names prove the image, index and reflexive offsets line up (not just plausible counts)
        m = maplib.H2Map(MAPS / '01b_spacestation.map')
        sc = m.scnr()
        name = lambda e: e[:0x20].split(b'\0')[0].decode('ascii')
        self.assertEqual(name(m.elements(sc, maplib.SCNR_SQUADS, 116)[0]), '1st_hum_johnson')
        self.assertEqual(name(m.elements(sc, maplib.SCNR_SQUAD_GROUPS, 36)[0]), '1st_hum')


if __name__ == '__main__':
    unittest.main()
