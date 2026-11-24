import json, os, pathlib, sys, tempfile, unittest, zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import release_pack as rp

SRC = ROOT / 'mcc-ap' / 'apworld' / 'halo_mcc'


class TestScan(unittest.TestCase):
    def test_flags_user_paths_ascii_and_wide(self):
        self.assertTrue(rp.scan_bytes(b'xx C:\\Users\\someone\\proj\\a.pdb\x00'))
        wide = 'D:\\Users\\other\\x'.encode('utf-16le')
        self.assertTrue(rp.scan_bytes(b'\x00\x01' + wide + b'\x00\x00'))

    def test_benign_and_neutral_pass(self):
        self.assertEqual(rp.scan_bytes(b'C:\\Users\\Public\\Documents HaloAP_launcher.pdb\x00'), [])
        self.assertEqual(rp.scan_bytes(b'MZ\x90\x00 nothing here'), [])

    def test_flags_the_current_user_name_and_project_folder(self):
        name = (os.environ.get('USERNAME') or 'someone').encode()
        self.assertTrue(rp.scan_bytes(b'..' + name + b'..'))
        self.assertTrue(rp.scan_bytes(b'x ' + 'Claude Root'.encode('utf-16le') + b' y'))
        self.assertTrue(rp.scan_bytes(b'xx marker-token xx', extra=['marker-token']))


class TestApworldPack(unittest.TestCase):
    def test_pack_layout(self):
        with tempfile.TemporaryDirectory() as d:
            out = pathlib.Path(d) / 'halo_mcc.apworld'
            m = rp.pack_apworld(SRC, out)
            self.assertEqual((m['compatible_version'], m['game']), (7, 'Halo The Master Chief Collection'))
            self.assertEqual(rp.check_apworld(out), [])
            names = zipfile.ZipFile(out).namelist()
            self.assertTrue(all(n.startswith('halo_mcc/') for n in names))
            self.assertIn('halo_mcc/data/halo_ce_kill_data.py', names)
            self.assertFalse([n for n in names if '/test/' in n or '__pycache__' in n])

    def test_source_manifest_is_valid_for_ap(self):
        m = json.loads((SRC / 'archipelago.json').read_text(encoding='utf-8'))
        self.assertRegex(m['world_version'], r'^\d+\.\d+\.\d+$')
        self.assertNotIn('version', m)
        self.assertNotIn('compatible_version', m)

    def test_check_rejects_bad_world_version(self):
        with tempfile.TemporaryDirectory() as d:
            src = pathlib.Path(d) / 'halo_mcc'
            src.mkdir()
            (src / '__init__.py').write_text('')
            (src / 'archipelago.json').write_text(json.dumps({'game': 'Halo The Master Chief Collection',
                                                              'world_version': '1.2.3-killsanity.1'}))
            out = pathlib.Path(d) / 'x.apworld'
            rp.pack_apworld(src, out)
            self.assertTrue([p for p in rp.check_apworld(out) if 'world_version' in p])


class TestCommittedRelease(unittest.TestCase):
    def test_neutral_build_props_exist(self):
        props = (ROOT / 'mcc-ap' / 'Directory.Build.props').read_text(encoding='utf-8')
        self.assertIn('/PDBALTPATH:%_PDB%', props)
        self.assertIn('/d1trimfile:', props)
        self.assertIn("'$(HaloApNeutral)'=='true'", props)  # normal builds are untouched

    def test_package_script_builds_neutral_and_checks(self):
        ps = (ROOT / 'tools' / 'package-release.ps1').read_text(encoding='utf-8')
        self.assertIn('HaloApNeutral=true', ps)
        self.assertIn('release_pack.py" check', ps)


if __name__ == '__main__':
    unittest.main()
