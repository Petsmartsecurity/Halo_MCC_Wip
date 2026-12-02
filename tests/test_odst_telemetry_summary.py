"""tools/odst/summarize_telemetry.py on a synthetic observe-only session (lines in the format hooks/odst_observe.cpp writes)."""
import importlib.util, json, pathlib, tempfile, unittest
ROOT = pathlib.Path(__file__).parents[1]
_spec = importlib.util.spec_from_file_location('odst_summarize_telemetry', ROOT / 'tools' / 'odst' / 'summarize_telemetry.py')
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)


def line(msg, t=1.0):
    return json.dumps({'ev': 'odst', 't': t, 'gen': 0, 'msg': msg})


def session():
    return [
        json.dumps({'ev': 'h3', 'msg': 'ev=start n=1 tid=1 map=3010'}),   # a Halo 3 line in the same file: ignored
        line('ev=install n=1 tid=5 pass=0 on=game_start,level_advance off=- tls=1 scn=1 load=1 reset=1 queue=1 ckpt=1 menu=1 kill=1 aikill=1 gpset=0'),
        line('ev=change n=2 tid=5 src=queue ret=14f20c mode=1 camp=1 map=6100 diff=2 surv=0 path=sc100'),
        line('ev=start n=3 tid=5 kind=load ok=1 ret=14f6c1 mode=1 camp=1 map=6100 diff=2 zs=0 ins=0 osurv=0 gdiff=2 gmode=1 surv=0 scn=1/6100 path=sc100'),
        line('ev=gpstore n=4 tid=5 kind=load map=6100 nz=2 w=0:1,5:ab'),
        line('ev=gp n=5 tid=5 id=4fd val=1 src=script ret=1c80bf map=6100'),
        line('ev=gp n=6 tid=5 id=6a2 val=1 src=other cnt=3 ret=ef91a map=6100'),
        line('ev=beacon n=7 tid=5 id=4ed known=1 map=6100'),
        line('ev=audio n=8 tid=5 raw=7 map=6100'),
        line('ev=segment n=9 tid=5 name=sc100_start map=6100'),
        line('ev=died n=10 tid=5 kind=kill src=399a9f ah=e0010003 unit=1 sq=2 ch=e0000041 st=4/5 raw=0,41 gdiff=2 scn=1/6100'),
        line('ev=died n=11 tid=5 kind=unknown src=ext ah=e0010004 unit=- bad=1 gdiff=2 scn=1/6100'),
        line('ev=erase n=12 tid=5 src=5ab2cc ah=e0010005 unit=1 sq=2 ch=e0000041 st=4/5 salt=bad raw=0 cnt=7'),
        line('ev=level_advance n=13 tid=5 id=529 map=6100 surv=0 n=1 once=1 hub=0 prep=0 ret=2267c5 scn=1/6100'),
        line('ev=level_advance n=14 tid=5 id=529 map=6100 surv=0 n=2 once=0 hub=0 prep=0 ret=2267c5 scn=1/6100'),
        line('ev=change n=15 tid=5 src=queue ret=14f20c mode=1 camp=1 map=5000 diff=2 surv=0 path=h100'),
        line('ev=start n=16 tid=5 kind=load ok=1 ret=14f6c1 mode=1 camp=1 map=5000 diff=2 zs=0 ins=0 osurv=0 gdiff=2 gmode=1 surv=0 scn=1/5000 path=h100'),
        line('ev=level_advance n=17 tid=5 id=4f4 map=5000 surv=0 n=1 once=1 hub=1 prep=0 ret=2267c5 scn=1/5000'),
        line('ev=won n=18 tid=5 first=1 was=0 mode=1 surv=0 gdiff=2 prep=0 map=5000 fn=1 ret=1 scn=1/5000'),
        line('ev=start n=19 tid=5 kind=load ok=1 ret=14f6c1 mode=1 camp=1 map=6110 diff=1 zs=0 ins=0 osurv=1 gdiff=1 gmode=1 surv=1 scn=1/6110 path=sc110'),
        line('ev=died n=19 tid=5 kind=kill src=399a9f ah=e0010009 unit=1 sq=2 ch=e0000041 st=4/5 raw=0 gdiff=1 scn=1/6110'),
        line('ev=level_advance n=20 tid=5 id=529 map=6110 surv=1 n=1 once=0 hub=0 prep=0 ret=2267c5 scn=1/6110'),
        line('ev=change n=21 tid=5 src=menu ret=150e35 null=1 quit=1'),
        'not json',
    ]


class Summary(unittest.TestCase):
    def run_session(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 't.jsonl'
            p.write_text('\n'.join(session()) + '\n', encoding='utf-8')
            return S.summarize(S.load_events([p]))

    def test_only_odst_lines_are_read(self):
        res = self.run_session()
        self.assertNotIn('h3', res['events'])
        self.assertEqual(res['events']['level_advance'], 4)

    def test_flashback_block(self):
        b = self.run_session()['missions']['sc100']
        self.assertEqual((b['loads'], b['difficulties']), (1, {'heroic': 1}))
        self.assertEqual((b['completions'], b['hub_completions']), (1, 0))
        self.assertEqual(len(b['advances']), 2)
        self.assertEqual((b['gp_script'], b['gp_other']), (['4fd'], 1))
        self.assertEqual((b['beacons'], b['audio'], b['segments']), (['4ed'], [7], ['sc100_start']))
        self.assertEqual(b['gp_store'][0]['nz'], 2)
        self.assertEqual((sum(b['kills'].values()), b['unknown_deaths'], b['erase_total']), (1, 1, 7))

    def test_hub_completion_and_a_pool_win_flag(self):
        res = self.run_session()
        h = res['missions']['h100']
        self.assertEqual((h['completions'], h['hub_completions'], h['won']), (1, 1, 1))
        self.assertTrue(any('game_won in a campaign map other than c200' in a for a in res['anomalies']))

    def test_firefight_is_never_a_completion(self):
        b = self.run_session()['missions']['sc110']
        self.assertEqual((b['completions'], b['firefight_events']), (0, 2))
        # QA 8.ODST.O m7: a Firefight start and its deaths never count as a campaign load / difficulty / kill
        self.assertEqual((b['loads'], b['difficulties'], b['firefight_starts'], b['firefight_kills']), (0, {}, 1, 1))
        self.assertEqual(sum(b['kills'].values()), 0)

    def test_anomalies(self):
        a = self.run_session()['anomalies']
        self.assertTrue(any('gpset link/anchor not resolved' in x for x in a))
        self.assertTrue(any('salt mismatch' in x for x in a))
        self.assertTrue(any('level_advance n=2' in x for x in a))
        self.assertTrue(any('kind=unknown' in x for x in a))

    def test_render_runs(self):
        out = S.render(self.run_session())
        self.assertIn('sc100:', out)
        self.assertIn('anomalies:', out)

    def test_h3_summariser_still_ignores_odst_lines(self):
        spec = importlib.util.spec_from_file_location('h3s', ROOT / 'tools' / 'h3' / 'summarize_telemetry.py')
        h3 = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(h3)
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 't.jsonl'
            p.write_text('\n'.join(session()) + '\n', encoding='utf-8')
            self.assertEqual(len(list(h3.load_events([p]))), 1)   # only the one `h3` line


if __name__ == '__main__':
    unittest.main()
