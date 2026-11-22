"""Halo 2 mission/chapter table: committed JSON well-formedness (pure) and byte-identical regeneration (skips without
the MCC install)."""
import importlib.util, json, os, pathlib, sys, unittest
ROOT = pathlib.Path(__file__).parents[1]
GOLDEN = ROOT / 'data' / 'halo2' / 'missions.json'
MCC = pathlib.Path(os.environ.get('MCC_DIR', r'D:/Games/steamapps/common/Halo The Master Chief Collection'))


def _load():
    spec = importlib.util.spec_from_file_location('h2_build_missions', ROOT / 'tools/h2/build_missions.py')
    mod = importlib.util.module_from_spec(spec)
    sys.modules['h2_build_missions'] = mod
    spec.loader.exec_module(mod)
    return mod

NAMES = ['The Heretic', 'The Armory', 'Cairo Station', 'Outskirts', 'Metropolis', 'The Arbiter', 'The Oracle',
         'Delta Halo', 'Regret', 'Sacred Icon', 'Quarantine Zone', 'Gravemind', 'Uprising', 'High Charity',
         'The Great Journey']


# FROZEN (QA 8.H2.6 M3): id -> name. Released IDs and names never change; only ever add entries.
FROZEN = {
    202000: 'The Armory',
    202011: 'The Armory - One Size Fits All',
    203000: 'Cairo Station',
    203011: 'Cairo Station - Home Field Advantage',
    203012: 'Cairo Station - Priority Shift',
    203013: 'Cairo Station - Authorized Personnel Only',
    203014: 'Cairo Station - Return to Sender',
    204000: 'Outskirts',
    204011: "Outskirts - They'll Regret That Too",
    204012: 'Outskirts - A Day At The Beach',
    204013: 'Outskirts - Speed Zone Ahead',
    205000: 'Metropolis',
    205011: 'Metropolis - Ladies Like Armor-Plating',
    205012: "Metropolis - This Town Ain't Big Enough for Both of Us",
    205013: 'Metropolis - Field Expedient',
    206000: 'The Arbiter',
    206011: 'The Arbiter - A Whisper in the Storm',
    206012: 'The Arbiter - To the Hunt',
    207000: 'The Oracle',
    207011: 'The Oracle - Juggernaut',
    207012: 'The Oracle - Hey, Watch This!',
    207013: 'The Oracle - Dead or Alive...Actually, Just Dead',
    208000: 'Delta Halo',
    208011: 'Delta Halo - Helljumpers',
    208012: 'Delta Halo - You Break It, You Buy It',
    208013: 'Delta Halo - Off the Rock, Through the Bush, Nothing But Jackal',
    209000: 'Regret',
    209011: 'Regret - Testament',
    209012: 'Regret - One-Way Ticket',
    209013: 'Regret - Sorry, Were You in the Middle of Something?',
    210000: 'Sacred Icon',
    210011: 'Sacred Icon - Uncomfortable Silence',
    210012: "Sacred Icon - Buyer's Remorse",
    210013: "Sacred Icon - 100,000 Year's War",
    211000: 'Quarantine Zone',
    211011: 'Quarantine Zone - Objects in Mirror are Larger Than They Appear',
    211012: 'Quarantine Zone - Healthy Competition',
    211013: 'Quarantine Zone - Shooting Gallery',
    211014: 'Quarantine Zone - That Old, Familiar Feeling',
    212000: 'Gravemind',
    212011: 'Gravemind - Inside Job',
    213000: 'Uprising',
    213011: "Uprising - Oh, So That's How it Is",
    213012: 'Uprising - Step Aside, Let the Man Go Through',
    213013: 'Uprising - Fight Club',
    214000: 'High Charity',
    214011: 'High Charity - Cross-Purposes',
    214012: 'High Charity - Please, Make Yourself at Home',
    214013: 'High Charity - Sanctified',
    214014: 'High Charity - Once More, With Feeling',
    215000: 'The Great Journey',
    215011: 'The Great Journey - Your Ass, My Size-24 Hoof',
    215012: 'The Great Journey - Backseat Driver',
    215013: 'The Great Journey - Delusions and Grandeur',
}


class Synthetic(unittest.TestCase):
    def test_strip_comments_keeps_strings(self):
        bm = _load()
        text = '{"a": "http://x//y", // note\n "b": 1}'
        self.assertEqual(json.loads(bm.strip_line_comments(text)), {'a': 'http://x//y', 'b': 1})

    def test_display_name(self):
        bm = _load()
        self.assertEqual(bm.display_name('_map_id_halo2_the_great_journey'), 'The Great Journey')


class AppendOnly(unittest.TestCase):
    def test_new_title_never_renumbers(self):
        bm = _load()
        rec = [{'title_index': i, 'exclude': None, 'k': None} for i in range(4)]   # 05b with ti2 "Pressure" turned on
        bm.assign_k('05b_deltatowers', rec)
        self.assertEqual([c['k'] for c in rec], [1, 2, 4, 3])

    def test_released_title_cannot_vanish(self):
        bm = _load()
        rec = [{'title_index': i, 'exclude': 'x' if i == 1 else None, 'k': None} for i in range(4)]
        with self.assertRaises(ValueError):
            bm.assign_k('05b_deltatowers', rec)

    def test_frozen_ids(self):
        ids = {}
        for m in json.loads(GOLDEN.read_text(encoding='utf-8'))['missions']:
            if not m['cutscene']:
                base = 200000 + 1000 * m['n']
                ids[base] = m['name']
                ids.update({base + 10 + c['k']: f"{m['name']} - {c['text']}" for c in m['chapters'] if c['k']})
        self.assertEqual({k: ids.get(k) for k in FROZEN}, FROZEN)


class CommittedJson(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(GOLDEN.read_text(encoding='utf-8'))
        cls.missions = cls.data['missions']

    def test_missions(self):
        ms = self.missions
        self.assertEqual([m['n'] for m in ms], list(range(1, 16)))
        self.assertEqual([m['name'] for m in ms], NAMES)
        self.assertEqual(len({m['code'] for m in ms}), 15)
        self.assertEqual([m['code'] for m in ms if m['cutscene']], ['00a_introduction'])
        self.assertEqual(ms[11]['code'], '07a_highcharity')     # MCC order, not alphabetical
        self.assertEqual(ms[13]['code'], '07b_forerunnership')

    def test_chapters(self):
        names = set()
        for m in self.missions:
            ks = [c['k'] for c in m['chapters'] if c['k'] is not None]
            self.assertEqual(sorted(ks), list(range(1, len(ks) + 1)), m['code'])
            self.assertLessEqual(len(ks), 9)
            self.assertEqual([c['title_index'] for c in m['chapters']], list(range(len(m['chapters']))))
            for c in m['chapters']:
                self.assertEqual(c['k'] is None, c['exclude'] is not None, (m['code'], c['title_index']))
                if c['k'] is not None:
                    self.assertTrue(c['used'] and c['shown_by'] and c['text'])
                    self.assertEqual(c['text_source'], 'unic')
                    self.assertNotIn((m['name'], c['text']), names)
                    names.add((m['name'], c['text']))
            if m['cutscene']:
                self.assertEqual(ks, [])
        self.assertEqual(len(names), 40)

    def test_known_exclusions(self):
        by = {m['code']: m for m in self.missions}
        self.assertEqual(by['03b_newmombasa']['chapters'][0]['variants'], [1, 2])
        self.assertIn('caption', by['06a_sentinelwalls']['chapters'][3]['exclude'])
        self.assertIn('blank', by['01b_spacestation']['chapters'][4]['exclude'])


@unittest.skipUnless((MCC / 'halo2' / 'h2_maps_win64_dx11').is_dir(), 'MCC Halo 2 maps not found')
class Golden(unittest.TestCase):
    def test_byte_identical(self):
        bm = _load()
        self.assertEqual(bm.to_json(bm.build(MCC)).encode('utf-8'), GOLDEN.read_bytes())
