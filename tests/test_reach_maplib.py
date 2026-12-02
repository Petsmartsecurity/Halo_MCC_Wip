"""Halo: Reach MCC cache reader (8.REACH.1): the shared gen3 reader with Reach parameters, checked on the 12 installed
campaign maps (skips cleanly without the MCC install). Counts: docs/research/reach-scoping.md section 2. No actor/mission
enumeration here (8.REACH.2)."""
import importlib.util, os, pathlib, sys, tempfile, unittest
ROOT = pathlib.Path(__file__).parents[1]
_spec = importlib.util.spec_from_file_location('reach_maplib', ROOT / 'tools' / 'reach' / 'maplib.py')
maplib = importlib.util.module_from_spec(_spec)
sys.modules['reach_maplib'] = maplib
_spec.loader.exec_module(maplib)

MAPS = pathlib.Path(os.environ.get('MCC_DIR', r'D:/Games/steamapps/common/Halo The Master Chief Collection')) / 'haloreach' / 'maps'

# map -> (tags, squad groups, squads, zones, character palette, spawn points, designer cells)
EXPECT = {
    'm05': (8813, 34, 0, 0, 0, 0, 0), 'm10': (16385, 40, 120, 12, 26, 142, 136),
    'm20': (17356, 86, 145, 11, 28, 176, 177), 'm30': (14664, 115, 163, 10, 22, 213, 225),
    'm35': (17440, 67, 156, 6, 27, 181, 177), 'm45': (17754, 90, 174, 12, 26, 395, 206),
    'm50': (16858, 94, 245, 13, 29, 403, 264), 'm52': (16165, 40, 196, 12, 25, 343, 202),
    'm60': (19369, 46, 239, 10, 27, 176, 302), 'm70': (17343, 72, 157, 15, 40, 200, 204),
    'm70_a': (4335, 0, 0, 0, 0, 0, 0), 'm70_bonus': (12314, 13, 77, 2, 24, 165, 77),
}
# scnr offsets (Assembly Plugins/ReachMCC/scnr.xml): block offset, element size
SQUAD_GROUPS, SQUADS, ZONES, PALETTE = 0x38C, 0x398, 0x3A4, 0x3EC
SPAWN_POINTS, DESIGNER_CELLS = (0x3C, 0x7C), (0x54, 0x6C)    # inside a squad (0x6C B)


class Synthetic(unittest.TestCase):
    def test_parameters(self):
        self.assertEqual((maplib.HEADER_LEN, maplib.PTR_MAGIC), (0xA000, 0x50000000))
        self.assertEqual(sorted(maplib.CAMPAIGN), sorted(EXPECT))

    def test_rejects_non_map(self):
        with tempfile.NamedTemporaryFile(suffix='.map', delete=False) as f:
            f.write(b'\0' * 0x5000)         # shorter than the 0xA000 header
            name = f.name
        try:
            with self.assertRaises(ValueError):
                maplib.ReachMap(name)
        finally:
            os.unlink(name)


@unittest.skipUnless(MAPS.is_dir(), f'MCC Halo: Reach maps not found at {MAPS}')
class CampaignMaps(unittest.TestCase):
    def test_all_campaign_maps(self):
        self.assertEqual(len(EXPECT), 12)
        for name, (tags, groups, squads, zones, pal, spawns, cells) in EXPECT.items():
            with self.subTest(map=name):
                path = MAPS / f'{name}.map'
                with maplib.ReachMap(path) as m:
                    self.assertEqual(m.file_size, path.stat().st_size)
                    self.assertEqual(m.tag_count, tags)
                    self.assertEqual(m.scenario_path, f'levels\\solo\\{name}\\{name}')
                    self.assertEqual(m.build, 'Jun 21 2023 15:35:31')
                    self.assertEqual((m.sections[0][0] + m.sec_off[0]) & 0xFFFFFFFF, maplib.HEADER_LEN)
                    sc = m.scnr()                                             # tag index
                    self.assertEqual(sc['cls'], 'scnr')
                    self.assertEqual(len(m.find('scnr', sc['name'])), 1)
                    self.assertEqual(m.block(sc, SQUAD_GROUPS)[0], groups)    # blocks (needs the 0x50000000 expansion)
                    self.assertEqual(m.block(sc, SQUADS)[0], squads)
                    self.assertEqual(m.block(sc, ZONES)[0], zones)
                    self.assertEqual(m.block(sc, PALETTE)[0], pal)
                    ns = nc = 0
                    cnt, base = m.block(sc, SQUADS)
                    for i in range(cnt):
                        ns += m.block_at(base + i * 0x6C + SPAWN_POINTS[0])[0]
                        nc += m.block_at(base + i * 0x6C + DESIGNER_CELLS[0])[0]
                    self.assertEqual((ns, nc), (spawns, cells))
                    self.assertGreater(sum(1 for t in m.tags if t['name']), m.tag_count // 2)
                    self.assertEqual(m.stringid(0), '')

    def test_palette_ref_and_stringid(self):
        with maplib.ReachMap(MAPS / 'm10.map') as m:
            sc = m.scnr()
            n, b = m.block(sc, PALETTE)
            ch = m.tag_by_id(int.from_bytes(m.read(b + 12, 4), 'little'))
            self.assertEqual(ch['cls'], 'char')
            self.assertIn('chapter_01', m.strings())      # string table resolves (16 index bits)
            self.assertTrue(m.read(m.block(sc, SQUAD_GROUPS)[1], 0x20).split(b'\0')[0])   # first squad group is named


if __name__ == '__main__':
    unittest.main()
