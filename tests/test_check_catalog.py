import contextlib, io, json, pathlib, subprocess, sys, tempfile, unittest
ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / 'tools' / 'shared'))
sys.path.insert(0, str(ROOT / 'tools' / 'h1'))
import check_catalog, build_catalog as bc

G = r'characters\grunt\grunt minor'
ACTORS = {'a10': {'actor_teams': {G: 'covenant'}, 'encounters': [
    {'name': 'e0', 'squads': [{'name': 'g', 'actor': G, 'normal': 30, 'insane': 30, 'starting_locations': 1,
                               'loc_actor_overrides': []}]}]}}

class CatalogGate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = pathlib.Path(self.tmp.name)
        self.actors, self.cat = self.d / 'actors.json', self.d / 'cat.json'
        self.actors.write_text(json.dumps(ACTORS), encoding='utf-8')
        self.good = bc.build(ACTORS, {})
        self.cat.write_text(json.dumps(self.good), encoding='utf-8')
        git = lambda *a: subprocess.run(['git', '-C', str(self.d), *a], check=True, capture_output=True)
        git('init', '-q'); git('add', '.')
        git('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '-m', 'x')

    def tearDown(self):
        self.tmp.cleanup()

    def run_gate(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return check_catalog.main(str(ROOT / 'tools' / 'h1'), str(self.actors), str(self.cat))

    def test_unchanged_catalog_passes(self):
        self.assertEqual(self.run_gate(), 0)

    def test_renumbered_key_fails(self):
        bad = json.loads(json.dumps(self.good)); k = next(iter(bad)); bad[k]['id'] += 1
        self.cat.write_text(json.dumps(bad), encoding='utf-8')
        self.assertGreater(self.run_gate(), 0)

    def test_removed_key_fails(self):
        bad = dict(self.good); bad.pop(next(iter(bad)))
        self.cat.write_text(json.dumps(bad), encoding='utf-8')
        self.assertGreater(self.run_gate(), 0)

if __name__ == '__main__':
    unittest.main()
