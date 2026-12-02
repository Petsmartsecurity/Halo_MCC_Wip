"""tools/h3/summarize_telemetry.py on a synthetic observe-only session (lines in the format hooks/h3_observe.cpp writes)."""
import json, pathlib, sys, tempfile, unittest
ROOT = pathlib.Path(__file__).parents[1]
import importlib.util  # same file name as tools/h2/summarize_telemetry.py: load under its own module name
_spec = importlib.util.spec_from_file_location('h3_summarize_telemetry', ROOT / 'tools' / 'h3' / 'summarize_telemetry.py')
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)
ACTORS = json.loads((ROOT / 'data' / 'halo3' / 'actors.json').read_text(encoding='utf-8'))
MARINE = ACTORS['010_jungle']['characters'][0]  # (a marine of 010_jungle: tag index, team)


def line(msg, t=1.0):
    return json.dumps({'ev': 'h3', 't': t, 'gen': 1, 'msg': msg})


def session():
    ch = '%x' % (0xE0000000 | MARINE['tag_index'])
    return [
        json.dumps({'ev': 'mission_load', 'mission': 'x'}),
        line('ev=install n=1 tid=5 pass=0 on=game_start,change_immediate,actor_died off=title:none tls=1 scn=1 load=1 reset=1 queue=1 ckpt=1 menu=1 kill=1 aikill=0'),
        line('ev=change n=2 tid=5 src=queue ret=12e6c3 mode=1 camp=1 map=3010 diff=2 path=010_jungle'),
        line('ev=start n=3 tid=5 kind=load ok=1 ret=12ea63 mode=1 camp=1 map=3010 diff=2 zs=0 ins=0 gdiff=2 gmode=1 scn=1/3010 path=010_jungle'),
        line('ev=died n=4 tid=5 kind=kill src=3552cd ah=e0010003 unit=1 sq=2 ch=%s sub=3 st=4/5 gdiff=2 scn=1/3010' % ch),
        line('ev=died n=5 tid=5 kind=script src=560bd9 ah=e0010004 unit=1 sq=2 ch=%s sub=3 st=4/5 gdiff=2 scn=1/3010' % ch),
        line('ev=died n=6 tid=5 kind=unknown src=ext ah=e0010005 unit=- bad=1 gdiff=2 scn=1/3010'),
        line('ev=erase n=7 tid=5 src=5ad8ff ah=e0010006 unit=1 sq=2 ch=%s sub=3 st=4/5 salt=bad cnt=1' % ch),
        line('ev=title n=8 tid=5 idx=0 dur=3.00 scn=1/3010'),
        line('ev=revert n=9 tid=5 ret=b3700 gdiff=2 gmode=1 scn=1/3010'),
        line('ev=shell n=10 tid=6 msg=13 ret=ext'),
        line('ev=change n=11 tid=5 src=checkpoint ret=9ea30 mode=1 camp=1 map=3010 diff=2 path=010_jungle'),
        line('ev=start n=12 tid=5 kind=reset ok=1 ret=12e487 mode=1 camp=1 map=3010 diff=2 zs=0 ins=0 gdiff=1 gmode=1 scn=1/3010 path=010_jungle'),
        line('ev=won n=13 tid=5 first=1 was=0 mode=1 gdiff=2 ret=1f2f84 scn=1/3010'),
        line('ev=won n=14 tid=5 first=0 was=1 rep=1 mode=1 gdiff=2 ret=1f2f84 scn=1/3010'),
        line('ev=change n=15 tid=5 src=menu ret=12f6a1 mode=3 camp=0 map=0 diff=0 quit=1 path=-'),
        'not json',
    ]


class Summary(unittest.TestCase):
    def run_session(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 't.jsonl'
            p.write_text('\n'.join(session()) + '\n', encoding='utf-8')
            return S.summarize(S.load_events([p]))

    def test_parse_msg_keeps_sequence_apart(self):
        e = S.parse_msg('ev=died n=3 tid=5 kind=kill')
        self.assertEqual((e['seq'], e['kind']), ('3', 'kill'))

    def test_mission_block(self):
        res = self.run_session()
        self.assertEqual(res['events']['died'], 3)
        b = res['missions']['010_jungle']
        self.assertEqual((b['loads'], b['resets'], b['checkpoint_continues'], b['reverts'], b['quits']), (1, 1, 1, 1, 1))
        self.assertEqual(b['difficulties'], {'heroic': 1})
        self.assertEqual((b['won'], b['won_repeats']), (1, 1))
        self.assertEqual(sum(b['kills'].values()), 1)
        self.assertEqual(sum(b['script_kills'].values()), 1)
        self.assertEqual(sum(b['erases'].values()), 1)
        self.assertEqual(b['unknown_deaths'], 1)
        self.assertEqual(b['titles'][0]['idx'], 0)
        self.assertEqual(res['shell'], {'13': 1})

    def test_anomalies(self):
        res = self.run_session()
        text = ' | '.join(res['anomalies'])
        self.assertIn('hooks not installed: title:none', text)
        self.assertIn('aikill link/anchor not resolved', text)
        self.assertIn('salt mismatch', text)
        self.assertIn('options difficulty 2 != game globals 1', text)
        self.assertIn('kind=unknown', text)
        self.assertNotIn('scenario tag', text)

    def test_render_and_missing_file_mid_mission(self):
        res = self.run_session()
        out = S.render(res)
        self.assertIn('010_jungle: loads=1', out)
        res2 = S.summarize([S.parse_msg('ev=died n=1 kind=kill ch=1') | {'file': 0}])
        self.assertTrue(any('before any start' in a for a in res2['anomalies']))


class CountingAndLockLines(unittest.TestCase):
    """QA 8.H3.2 m2 / m3 and the 8.H3.B2 lock fields."""
    def fold(self, msgs):
        ev = [S.parse_msg(m) | {'file': 0} for m in msgs]
        return S.summarize(ev)

    def test_checkpoint_continue_is_not_a_second_load(self):
        res = self.fold([
            'ev=change n=1 src=queue mode=1 camp=1 map=3010 diff=1',
            'ev=start n=2 kind=load ok=1 mode=1 camp=1 map=3010 diff=1 gdiff=1 scn=1/3010',
            'ev=change n=3 src=checkpoint mode=1 camp=1 map=3010 diff=1',
            'ev=start n=4 kind=load ok=1 mode=1 camp=1 map=3010 diff=1 gdiff=1 scn=1/3010',
            'ev=change n=5 src=queue mode=1 camp=1 map=3010 diff=3',
            'ev=start n=6 kind=load ok=1 mode=1 camp=1 map=3010 diff=3 gdiff=3 scn=1/3010'])
        b = res['missions']['010_jungle']
        self.assertEqual((b['loads'], b['checkpoint_continues']), (2, 1))
        self.assertEqual(b['difficulties'], {'normal': 1, 'legendary': 1})

    def test_erase_totals_use_the_running_count(self):
        res = self.fold(['ev=start n=1 kind=load ok=1 mode=1 camp=1 map=3010 diff=0 scn=1/3010',
                         'ev=erase n=2 src=1 ah=e0010001 unit=- bad=1 cnt=399', 'ev=erase n=3 src=1 ah=e0010002 unit=- bad=1 cnt=450',
                         'ev=start n=4 kind=reset ok=1 mode=1 camp=1 map=3010 diff=0 scn=1/3010',
                         'ev=erase n=5 src=1 ah=e0010003 unit=- bad=1 cnt=7'])
        b = res['missions']['010_jungle']
        self.assertEqual(sum(b['erases'].values()), 3)          # lines
        self.assertEqual(b['erase_total'], 457)                  # 450 before the reset + 7 after
        self.assertIn('457 in all', S.render(res))

    def test_shell_lines_and_repeats(self):
        res = self.fold(['ev=shell n=1 msg=5', 'ev=shell n=2 msg=5 rep=18 flush=1', 'ev=shell n=3 msg=13'])
        self.assertEqual(res['shell'], {'13': 1, '5': 2})
        self.assertEqual(res['shell_repeats'], {'5': 18})
        self.assertIn('shell message lines by id', S.render(res))

    def test_lock_fields(self):
        res = self.fold([
            'ev=install n=1 pass=0 on=game_start off=- late=1 map=3020 lock=1',
            'ev=change n=2 src=queue mode=1 camp=1 map=3020 diff=0 lock=null why=locked n=3',
            'ev=change n=3 src=checkpoint mode=1 camp=1 map=3020 diff=0 lock=quit why=unreported n=3',
            'ev=start n=4 kind=load ok=1 sup=1 mode=1 camp=1 map=3020 diff=0 scn=1/3020',
            'ev=title n=5 idx=0 dur=0.00 sup=1 scn=1/3020', 'ev=lock_quit n=6 via=tick ok=1',
            'ev=change n=7 src=queue mode=1 camp=1 map=3010 diff=0 lock=allow why=unlocked n=2',
            'ev=start n=8 kind=load ok=1 mode=1 camp=1 map=3010 diff=0 scn=1/3010',
            'ev=won n=9 first=1 was=0 sent=1 mode=1 scn=1/3010',
            'ev=won n=10 first=1 was=0 sent=0 mode=1 scn=1/3010'])
        b = res['missions']['020_base']
        self.assertEqual(b['locks'], {'null:locked': 1, 'quit:unreported': 1})
        self.assertEqual((b['quit_injections'], b['suppressed_events']), (1, 2))
        self.assertEqual(res['missions']['010_jungle']['completions_sent'], 1)
        text = ' | '.join(res['anomalies'])
        self.assertIn('attached after a mission was already loaded', text)
        self.assertIn('a win in a pool mission was not sent', text)
        self.assertEqual((b['loads'], b['checkpoint_continues']), (0, 1))   # that start belongs to the checkpoint continue


if __name__ == '__main__':
    unittest.main()
