"""tools/h2/summarize_telemetry.py on a synthetic observe-only session (lines in the exact format the DLL writes)."""
import json, pathlib, subprocess, sys, tempfile, unittest
ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / 'tools' / 'h2'))
import summarize_telemetry as S
SKULLS = json.loads((ROOT / 'data' / 'halo2' / 'skulls.json').read_text(encoding='utf-8'))


def line(msg, t=1.0):
    return json.dumps({'ev': 'h2', 't': t, 'gen': 1, 'msg': msg})


SESSION = [
    json.dumps({'ev': 'mission_load', 'mission': 'x'}),
    line('ev=install n=1 tid=5 tick=- pass=0 on=game_start,skull_claim,claim_notify,skull_apply_opts off=-'),
    # first start: nothing active before, MCC asks for Envy (bit 9 = engine id 0) and Anger (bit 0 = engine id 13)
    line('ev=skull_apply n=2 tid=5 tick=0 mask=201 pre=0 act=2001 mode=1 diff=1 code=05a_deltaapproach'),
    # Envy picked up (skull_claim + its host notify), in its own mission
    line('ev=skull n=3 tid=5 tick=900 path=notify_script n=0 plr=0 src=6ef50b code=05a_deltaapproach diff=1'),
    line('ev=skull n=4 tid=5 tick=900 path=claim n=0 src=78b649 code=05a_deltaapproach diff=1'),
    # IWHBYD only through the event handler, Legendary
    line('ev=skull n=5 tid=5 tick=50 path=notify_event n=5 plr=0 src=73de5e code=03a_oldmombasa diff=3'),
    line('ev=skull n=6 tid=5 tick=50 path=claim n=5 src=78b649 code=03a_oldmombasa diff=3'),
    # a claim in the wrong mission and a notify-less claim (sanity flags)
    line('ev=skull n=7 tid=5 tick=1 path=claim n=1 src=78b649 code=01b_spacestation diff=1'),
    # second start with stale state: Envy still on, mask empty
    line('ev=skull_apply n=8 tid=5 tick=0 mask=0 pre=1 act=1 mode=1 diff=1 code=01a_tutorial'),
    line('ev=skull_apply n=9 tid=5 tick=0 mask=- pre=- act=- mode=-1 diff=-1 code=-'),
    'not json',
]


class Summary(unittest.TestCase):
    def run_session(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 't.jsonl'
            p.write_text('\n'.join(SESSION) + '\n', encoding='utf-8')
            return S.summarize(S.load_events(p), SKULLS), p

    def test_parse_msg_keeps_sequence_and_skull_id_apart(self):
        e = S.parse_msg('ev=skull n=3 tid=5 tick=900 path=claim n=7')
        self.assertEqual((e['seq'], e['n'], e['path']), ('3', '7', 'claim'))

    def test_counts_and_claims(self):
        res, _ = self.run_session()
        self.assertEqual(res['events']['skull'], 5)
        self.assertEqual(res['events']['skull_apply'], 3)
        byn = {r['n']: r for r in res['skull_claims']}
        self.assertEqual(byn[0]['paths'], {'claim': 1, 'notify_script': 1})
        self.assertEqual(byn[0]['name'], 'Envy')
        self.assertEqual(byn[0]['notes'], [])
        self.assertEqual(byn[5]['paths'], {'claim': 1, 'notify_event': 1})   # IWHBYD reports through both paths here
        self.assertTrue(any('IWHBYD' in n for n in byn[5]['notes']))
        self.assertTrue(any('different mission' in n for n in byn[1]['notes']))
        self.assertTrue(any('without its host notify' in n for n in byn[1]['notes']))

    def test_applies_decode_masks_and_flag_stale_state(self):
        res, _ = self.run_session()
        a0, a1, a2 = res['skull_applies']
        self.assertEqual(a0['mask_bits'], [0, 9])
        self.assertEqual(sorted(a0['act']), ['Anger', 'Envy'])
        self.assertEqual(a0['notes'], [])
        self.assertTrue(a1['notes'] and any('stale' in n for n in a1['notes']))
        self.assertIsNone(a2['mask_bits'])
        self.assertTrue(res['stale_state_seen'] and res['mask_seen'])

    def test_missing_active_bit_is_flagged(self):
        ev = [S.parse_msg('ev=skull_apply n=1 tid=1 mask=201 pre=0 act=1 mode=1 diff=1 code=x')]
        res = S.summarize(ev, SKULLS)
        self.assertTrue(any('not active after apply' in n for n in res['skull_applies'][0]['notes']))

    def test_cli_text_and_json(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 't.jsonl'
            p.write_text(chr(10).join(SESSION) + chr(10), encoding='utf-8')
            for extra in ([], ['--json']):
                r = subprocess.run([sys.executable, '-I', str(ROOT / 'tools' / 'h2' / 'summarize_telemetry.py'), str(p), *extra],
                                   capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertIn('Envy', r.stdout)

    def test_empty_session(self):
        res = S.summarize([], SKULLS)
        self.assertIn('none', S.render(res))


if __name__ == '__main__':
    unittest.main()
