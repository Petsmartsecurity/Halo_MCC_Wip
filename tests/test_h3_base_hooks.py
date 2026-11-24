"""Halo 3 base-hook facts (step 8.H3.1, docs/research/h3-base-hooks.md): every signature in data/halo3/h3_base_hooks.json is
unique in the installed halo3.dll and hits its RVA, every RIP anchor / call-site resolves as documented, and the scenario
tags of the 11 campaign maps carry the campaign id 1 and the legacy map ids of data/halo3/missions.json (the values the
engine compares in 0x9b970). Skips cleanly without the MCC install."""
import importlib.util, json, os, pathlib, struct, sys, unittest
ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / 'tools' / 'shared'))
import sigscan
MCC = pathlib.Path(os.environ.get('MCC_DIR', r'D:/Games/steamapps/common/Halo The Master Chief Collection'))
DLL = MCC / 'halo3' / 'halo3.dll'
DATA = json.loads((ROOT / 'data' / 'halo3' / 'h3_base_hooks.json').read_text())
I = lambda s: int(s, 16)


def rva2off(d, r):
    pe = struct.unpack_from('<I', d, 0x3c)[0]
    nsec, opt = struct.unpack_from('<H', d, pe + 6)[0], struct.unpack_from('<H', d, pe + 20)[0]
    for i in range(nsec):
        vs, va, rs, ro = struct.unpack_from('<IIII', d, pe + 24 + opt + 40 * i + 8)
        if va <= r < va + max(vs, rs):
            return ro + r - va
    raise ValueError(hex(r))


class Table(unittest.TestCase):
    def test_table_shape(self):
        names = [f['name'] for f in DATA['functions']]
        self.assertEqual(len(names), len(set(names)))
        for f in DATA['functions']:
            self.assertEqual(len(f['sig'].split()), f['tokens'])
        for need in ('main_game_start', 'main_game_change_immediate', 'main_game_change', 'game_won_impl',
                     'cinematic_set_title_impl', 'actor_died', 'engine_slot3_shell_msg', 'engine_slot9_string'):
            self.assertIn(need, names)


@unittest.skipUnless(DLL.exists(), 'MCC install not found')
class Installed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(DLL, 'rb') as f:
            cls.d = f.read()

    def test_binary_is_the_researched_build(self):
        self.assertEqual(len(self.d), DATA['size'])

    def test_signatures_unique_at_rva(self):
        for f in DATA['functions']:
            self.assertEqual(sigscan.scan(self.d, f['sig']), [I(f['rva'])], f['name'])

    def test_anchors_and_callsites(self):
        d = self.d
        for a in DATA['anchors']:
            o = rva2off(d, I(a['fn']) + I(a['off']))
            self.assertEqual(d[o:o + len(a['opcode']) // 2].hex(), a['opcode'], a['name'])
            disp = struct.unpack_from('<i', d, o + a['dispoff'])[0]
            self.assertEqual(I(a['fn']) + I(a['off']) + a['len'] + disp, I(a['target']), a['name'])
        for c in DATA['callsites']:
            o = rva2off(d, I(c['caller']) + I(c['call_off']))
            self.assertEqual(d[o], 0xE8)
            disp = struct.unpack_from('<i', d, o + 1)[0]
            self.assertEqual(I(c['caller']) + I(c['call_off']) + 5 + disp, I(c['callee']))
            self.assertEqual(I(c['caller']) + I(c['call_off']) + 5, I(c['ret']))
        # main_game_start has exactly the two direct callers that classify load vs map reset
        rets = sorted(I(c['ret']) for c in DATA['callsites'] if I(c['callee']) == 0x12f778)
        self.assertEqual(rets, [0x12e487, 0x12ea63])

    def test_scenario_ids_match_missions(self):
        spec = importlib.util.spec_from_file_location('h3_maplib', ROOT / 'tools' / 'h3' / 'maplib.py')
        maplib = importlib.util.module_from_spec(spec)
        sys.modules['h3_maplib'] = maplib
        spec.loader.exec_module(maplib)
        missions = json.loads((ROOT / 'data' / 'halo3' / 'missions.json').read_text())['missions']
        maps = MCC / 'halo3' / 'maps'
        for m in missions:
            p = maps / (m['code'] + '.map')
            if not p.exists():
                continue
            with maplib.H3Map(str(p)) as mp:
                t = mp.scnr()
                cid, mid = struct.unpack_from('<ii', mp.m, t['off'] + 8)
                self.assertEqual((cid, mid), (1, m['legacy_map_id']), m['code'])
                self.assertEqual(mp.m[0xC0:0xC0 + 32].split(b'\0')[0].decode(), m['code'])


if __name__ == '__main__':
    unittest.main()
