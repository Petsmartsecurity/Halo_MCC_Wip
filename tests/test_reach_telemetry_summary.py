"""tools/reach/summarize_telemetry.py on a synthetic observe-only session (lines in the format hooks/reach_observe.cpp writes)."""
import importlib.util, json, pathlib, tempfile, unittest
ROOT = pathlib.Path(__file__).parents[1]
_spec = importlib.util.spec_from_file_location('reach_summarize_telemetry', ROOT / 'tools' / 'reach' / 'summarize_telemetry.py')
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)


def line(msg, t=1.0):
    return json.dumps({'ev': 'reach', 't': t, 'gen': 0, 'msg': msg})


COMMON = 'gtype=3 mode=1 g11=0 gmap=5010 scn=1/5010'


def session():
    return [
        json.dumps({'ev': 'odst', 'msg': 'ev=start n=1 tid=1 map=5000'}),   # an ODST line in the same file: ignored
        line('ev=install n=1 tid=5 pass=0 on=game_start,game_won off=- tls=1 scn=1 load=1 reset=1 queue=1 ckpt=1 menu=1 kill=1 aikill=1 wonscript=0'),
        line('ev=change n=2 tid=5 src=queue ret=a2e6a mode=1 camp=1 map=5010 diffO=2 path=m10'),
        line(f'ev=start n=3 tid=5 kind=load ok=1 ret=a315a mode=1 camp=1 map=5010 zs=0 diffO=2 diffG=2 {COMMON} path=m10 rawA=0,0 rawB=0,2,0,0,0,0,0'),
        line(f'ev=title n=4 tid=5 pre=0 post=dd60 changed=1 chapter=1 n=1 map=5010 fn=0 arg=dd60 {COMMON}'),
        line(f'ev=title n=5 tid=5 pre=dd60 post=0 changed=0 chapter=0 n=2 map=5010 fn=0 arg=0 {COMMON}'),
        line('ev=segment n=6 tid=5 name=m10_start map=5010'),
        line(f'ev=died n=7 tid=5 kind=kill src=489f72 ah=e0010003 unit=1 sq=2 fl=0 raw=41,0,0,0,0,0,0,0 diffG=2 {COMMON}'),
        line(f'ev=died n=8 tid=5 kind=unknown src=ext ah=e0010004 unit=- bad=1 diffG=2 {COMMON}'),
        line(f'ev=erase n=9 tid=5 src=6a2ac0 ah=e0010005 unit=1 sq=2 fl=0 salt=bad raw=41,0,0,0,0,0,0,0 cnt=7'),
        line(f'ev=revert n=10 tid=5 ret=33b51 flags=1 diffG=2 {COMMON}'),
        line(f'ev=restart n=11 tid=5 ret=33bc7 diffG=2 {COMMON}'),
        line(f'ev=start n=12 tid=5 kind=reset ok=1 ret=a2c93 mode=1 camp=1 map=5010 zs=0 diffO=2 diffG=2 {COMMON} path=m10'),
        line(f'ev=won n=13 tid=5 first=1 was=0 lost=0 src=script counts=1 ret=1b0851 after=1 lostA=0 time=1234 n=1 mapgate=1 gtype3=1 mode1=1 map=5010 diffG=2 {COMMON}'),
        line(f'ev=won n=14 tid=5 first=0 was=1 lost=0 src=script counts=0 rep=1 ret=1b0851 after=1 lostA=0 time=1234 n=2 mapgate=1 gtype3=1 mode1=1 map=5010 diffG=2 {COMMON}'),
        line('ev=change n=15 tid=5 src=queue ret=a2e6a mode=1 camp=1 map=5020 diffO=2 path=m20'),
        line(f'ev=start n=16 tid=5 kind=load ok=1 ret=a315a mode=1 camp=1 map=5020 zs=0 diffO=2 diffG=2 gtype=3 mode=1 g11=0 gmap=5020 scn=1/5020 path=m20'),
        # forced end: not a completion, win time 0
        line('ev=won n=17 tid=5 first=1 was=0 lost=0 src=forced counts=0 ret=355f1 after=1 lostA=0 time=0 n=1 mapgate=1 gtype3=1 mode1=1 map=5020 diffG=2 gtype=3 mode=1'),
        line('ev=change n=18 tid=5 src=menu ret=a406b null=1 quit=1'),
        # Firefight: separate map id range, gtype 4
        line('ev=start n=19 tid=5 kind=load ok=1 ret=a315a mode=1 camp=1 map=7000 zs=0 diffO=1 diffG=1 gtype=4 mode=1 g11=0 gmap=7000 scn=1/7000 path=ff10_prototype'),
        line('ev=died n=20 tid=5 kind=kill src=489f72 ah=e0010009 unit=1 sq=2 fl=0 raw=41,0 diffG=1 gtype=4 mode=1'),
        line('ev=won n=21 tid=5 first=1 was=0 lost=0 src=script counts=0 ret=1b0851 after=1 lostA=0 time=99 n=1 mapgate=0 gtype3=0 mode1=1 map=7000 diffG=1'),
        # a continue request right before a Firefight start must not swallow the next campaign fresh load
        line('ev=change n=22 tid=5 src=checkpoint ret=16c6c mode=1 camp=1 map=7000 diffO=1 path=ff10_prototype'),
        line('ev=start n=23 tid=5 kind=load ok=1 ret=a315a mode=1 camp=1 map=7000 zs=0 diffO=1 diffG=1 gtype=4 mode=1 g11=0 gmap=7000 scn=1/7000 path=ff10_prototype'),
        line('ev=start n=24 tid=5 kind=load ok=1 ret=a315a mode=1 camp=1 map=5030 zs=0 diffO=3 diffG=3 gtype=3 mode=1 g11=0 gmap=5030 scn=1/5030 path=m30'),
        line('ev=start n=25 tid=5 kind=load ok=0 ret=a315a mode=- camp=- map=- zs=- diffO=- diffG=-1 gtype=-1 mode=-1 g11=-1 gmap=-1 scn=- path=-'),
        'not json',
    ]


SKULL_SESSION = [
    line('ev=start n=1 tid=5 kind=load ok=1 ret=a315a mode=1 camp=1 map=5010 zs=0 diffO=2 diffG=2 gtype=3 mode=1 g11=0 gmap=5010 scn=1/5010 path=m10'),
    line('ev=skullstart n=2 tid=5 kind=load map=5010 force=written tier=2 items=40000 layout=1 skullopts=40000 skull_new=4000f gskull_pre=0 gskull_post=4000f gcopy=4000f'),
    line('ev=skullstart n=3 tid=5 kind=load map=5020 force=none tier=0 items=0 layout=1 skullopts=40000 skull_new=- gskull_pre=4000f gskull_post=40000 gcopy=40000'),
    line('ev=skullstart n=4 tid=5 kind=reset map=5020 force=none tier=0 items=0 layout=1 skullopts=0 skull_new=- gskull_pre=40000 gskull_post=40000 gcopy=0'),   # not an assignment + copies differ
    line('ev=skullstart n=5 tid=5 kind=load map=5030 force=layout tier=2 items=0 layout=0 skullopts=800 skull_new=- gskull_pre=- gskull_post=800 gcopy=800'),
    line('ev=skull_enable n=6 tid=5 fn=3 before=40000 after=40001 map=5010 gtype=3 mode=1'),
    line('ev=skullwin n=7 tid=5 map=5010 counts=1 sent=1 run=9 runsent=1 on=1 skull_start=40001 skull_win=40000 skull_and=40000 diffG=2 gtype=3'),
    line('ev=skullwin n=8 tid=5 map=5010 counts=1 sent=1 run=9 runsent=1 on=1 skull_start=40001 skull_win=40000 skull_and=1 diffG=2 gtype=3'),   # inconsistent
]


class Summary(unittest.TestCase):
    def test_skull_lines(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 't.jsonl'
            p.write_text(chr(10).join(SKULL_SESSION) + chr(10), encoding='utf-8')
            res = S.summarize(S.load_events([p]))
        sk = res['skulls']
        self.assertEqual((len(sk['starts']), len(sk['enables']), len(sk['wins'])), (4, 1, 2))
        self.assertEqual(sk['single_bit'], {'18': ['5010', '5020'], '11': ['5030']})   # 0x40000 = bit 18, 0x800 = bit 11
        self.assertEqual(sk['enables'][0]['changed'], '1')
        a = ' | '.join(res['anomalies'])
        self.assertIn('the second copy G+0x1E8', a)
        self.assertIn('nothing written, reason layout', a)
        self.assertIn('skullwin map=5010: skull_and 1 != skull_start & skull_win', a)
        self.assertNotIn('skull start map=5010: G+0x1EAC8', a)
        out = S.render(res)
        self.assertIn('single-skull starts', out)
        self.assertIn('skull win:', out)

    def run_session(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 't.jsonl'
            p.write_text('\n'.join(session()) + '\n', encoding='utf-8')
            return S.summarize(S.load_events([p]))

    def test_only_reach_lines_are_read(self):
        res = self.run_session()
        self.assertNotIn('odst', res['events'])
        self.assertEqual(res['events']['won'], 4)

    def test_campaign_block(self):
        b = self.run_session()['missions']['m10']
        self.assertEqual((b['loads'], b['resets'], b['reverts'], b['restarts']), (1, 1, 1, 1))
        self.assertEqual(b['diffs'], {'diffO=2 diffG=2': 1})
        self.assertEqual((b['completions'], b['forced_ends'], len(b['wons'])), (1, 0, 2))   # the repeat does not count
        self.assertEqual((b['title_calls'], b['chapters']), (2, ['dd60']))                  # every call listed, the chapter once
        self.assertEqual(b['segments'], ['m10_start'])
        self.assertEqual((sum(b['kills'].values()), b['unknown_deaths'], b['erase_total']), (1, 1, 7))

    def test_forced_end_is_never_a_completion(self):
        res = self.run_session()
        b = res['missions']['m20']
        self.assertEqual((b['completions'], b['forced_ends'], b['quits']), (0, 1, 1))
        self.assertTrue(any('forced game end' in a for a in res['anomalies']))

    def test_new_format_won_line_from_the_hooked_evaluate(self):
        # since 2026-12-06 the hook is the script evaluate: src=script on every call, ret is an HS-table caller (not 0x1b0851)
        lines = [line('ev=start n=1 tid=5 kind=load ok=1 ret=a315a mode=1 camp=1 map=5010 zs=0 diffO=2 diffG=2 gtype=3 mode=1 g11=0 gmap=5010 scn=1/5010 path=m10'),
                 line('ev=won n=2 tid=5 first=1 was=0 lost=0 src=script counts=1 ret=2a4f10 after=1 lostA=0 time=777 n=1 mapgate=1 gtype3=1 mode1=1 map=5010 diffG=2 ' + COMMON)]
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 't.jsonl'
            p.write_text(chr(10).join(lines) + chr(10), encoding='utf-8')
            b = S.summarize(S.load_events([p]))['missions']['m10']
        self.assertEqual((b['completions'], b['forced_ends'], len(b['wons'])), (1, 0, 1))

    def test_firefight_is_counted_apart(self):
        res = self.run_session()
        b = res['missions']['firefight']
        self.assertEqual((b['starts'], b['completions'], b['loads']), (3, 0, 0))   # two 7000 starts + the unreadable one   # a script-source won there is listed, never a completion
        self.assertEqual(len(b['wons']), 1)
        self.assertEqual(b['firefight_maps'], {'7000': 2, 'None': 1})
        self.assertIn('gtype=4 mode=1 g11=0', b['gtypes'])
        self.assertNotIn('map_7000', res['missions'])
        self.assertEqual(sum(res['missions']['m10']['kills'].values()), 1)   # the Firefight kill is not a campaign kill

    def test_ff_continue_request_does_not_swallow_next_load(self):
        res = self.run_session()
        self.assertEqual(res['missions']['m30']['loads'], 1)
        self.assertEqual(res['missions']['m30']['checkpoint_continues'], 0)

    def test_unreadable_start_is_flagged(self):
        self.assertTrue(any('unreadable options' in x for x in self.run_session()['anomalies']))

    def test_anomalies(self):
        a = self.run_session()['anomalies']
        self.assertTrue(any('wonscript link/anchor not resolved' in x for x in a))
        self.assertTrue(any('salt mismatch' in x for x in a))
        self.assertTrue(any('kind=unknown' in x for x in a))

    def test_render_runs(self):
        out = S.render(self.run_session())
        self.assertIn('m10:', out)
        self.assertIn('firefight:', out)
        self.assertIn('anomalies:', out)

    def test_other_summarisers_ignore_reach_lines(self):
        for name in ('h3', 'odst'):
            spec = importlib.util.spec_from_file_location(name + 's', ROOT / 'tools' / name / 'summarize_telemetry.py')
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            with tempfile.TemporaryDirectory() as d:
                p = pathlib.Path(d) / 't.jsonl'
                p.write_text('\n'.join(line('ev=start n=1 tid=1 map=5010') for _ in range(3)) + '\n', encoding='utf-8')
                self.assertEqual(len(list(mod.load_events([p]))), 0, name)


if __name__ == '__main__':
    unittest.main()
