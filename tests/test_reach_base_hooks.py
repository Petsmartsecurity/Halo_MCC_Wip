"""Halo: Reach observe-only hook source (mcc-ap/HaloAP_DLL/hooks/reach_observe.cpp, PLAN 8.REACH.O), source and data: every signature in
the source is the one of data/reach/reach_base_hooks.json (research docs/research/reach-base-hooks.md section 3.1), the baseline
data/reach/reach_symbols.json has each at its stated RVA, the source-vs-installed-DLL checks (unique signature, call sites, anchors, struct
constants, table order) are the `hook-symbols` gate (tools/shared/check_hooks.py, mutation tests tests/test_check_hooks.py). The
installed-DLL tests here re-read the json against haloreach.dll and the 12 campaign maps; they skip without the MCC install."""
import json, os, pathlib, re, struct, sys, unittest
ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / 'tools' / 'shared'))
import sigscan
HOOKS = ROOT / 'mcc-ap' / 'HaloAP_DLL' / 'hooks'
SRC = (HOOKS / 'reach_observe.cpp').read_text(encoding='utf-8')
LOGIC = (HOOKS / 'reach_observe_logic.h').read_text(encoding='utf-8')
DATA = json.loads((ROOT / 'data' / 'reach' / 'reach_base_hooks.json').read_text())
BASE = json.loads((ROOT / 'data' / 'reach' / 'reach_symbols.json').read_text())
FN = {f['name']: f for f in DATA['functions']}
MCC = pathlib.Path(os.environ.get('MCC_DIR', r'D:/Games/steamapps/common/Halo The Master Chief Collection'))
DLL = MCC / 'haloreach' / 'haloreach.dll'
I = lambda s: int(s, 16)

PATTERNS = {'kStartPattern': 'game_start', 'kChangePattern': 'change_immediate', 'kRevertPattern': 'revert', 'kRestartPattern': 'restart',
            'kWonPattern': 'won_evaluate', 'kTitlePattern': 'chapter_title_eval', 'kShellPattern': 'shell_msg', 'kDiedPattern': 'actor_died',
            'kDeletePattern': 'actor_delete', 'kSegmentPattern': 'segment_impl', 'kResetMapPattern': 'reset_map',
            'kUpdatePattern': 'change_update', 'kCkptPattern': 'checkpoint_apply', 'kMenuPattern': 'return_to_menu',
            'kGlobalsPattern': 'globals_valid', 'kUnitDiePattern': 'unit_die', 'kAiKillPattern': 'ai_kill_actor',
            'kWonImplPattern': 'game_won_impl'}
HOOK_DETOURS = ['DetourStart', 'DetourChange', 'DetourRevert', 'DetourRestart', 'DetourWon', 'DetourTitle', 'DetourShell', 'DetourDied',
                'DetourDelete', 'DetourSegment']


def source_pattern(name):
    m = re.search(r'const char\* %s =\s*((?:"[^"]*"\s*)+);' % name, SRC)
    assert m, name
    return ' '.join(''.join(re.findall(r'"([^"]*)"', m.group(1))).split())


class Source(unittest.TestCase):
    def test_plan_counts(self):
        # research section 9: 10 hooks (game_won = the script evaluate since 2026-12-06); 7 anchors + the unhooked game_won_impl anchor = 18 scanned patterns,
        # under the caps of 16 hooks / 24 patterns. engine_slot2_start is info only (json, not in the source).
        self.assertEqual(len(PATTERNS), 18)
        self.assertEqual(len(HOOK_DETOURS), 10)
        self.assertIn('engine_slot2_start', FN)
        self.assertEqual(len(DATA['functions']), 18 + 3)   # the 18 research lines + won_evaluate, game_difficulty_get, game_type_reader
        self.assertNotIn('engine_slot2_start', SRC)
        self.assertIn('static_assert(P_COUNT <= obs::kMaxPatterns && kHookCount <= obs::kMaxHooks', SRC)

    def test_json_signatures_are_the_source_signatures(self):
        for pat, fn in PATTERNS.items():
            self.assertEqual(source_pattern(pat), ' '.join(FN[fn]['sig'].split()), pat)

    def test_baseline_has_each_pattern_at_its_expected_rva(self):
        for pat, fn in PATTERNS.items():
            self.assertEqual(BASE[pat], hex(I(FN[fn]['rva'])), pat)

    def test_baseline_anchors_are_the_json_anchors(self):
        anchors = {a['name']: a['target'] for a in DATA['anchors']}
        self.assertEqual(BASE['kTlsIndexOp'], anchors['tls_index'])
        self.assertEqual(BASE['kScnPtrOp'], anchors['scenario_tag_ptr'])

    def test_every_detour_is_defined(self):
        for d in HOOK_DETOURS:
            self.assertRegex(SRC, r'\b%s\(' % d)

    def test_campaign_map_ids_are_the_missions_table(self):
        ids = sorted(m['legacy_map_id'] for m in json.loads((ROOT / 'data' / 'reach' / 'missions.json').read_text(encoding='utf-8'))['missions'])
        m = re.search(r'kCampaignMaps\[\] = \{([^}]*)\}', LOGIC)
        self.assertEqual(sorted(int(x) for x in re.findall(r'\d+', m.group(1))), ids)


class ObserveOnly(unittest.TestCase):
    """The contract of 8.REACH.O: log only. Every detour forwards what it was given and returns the original's value."""

    def body(self, name):
        m = re.search(r'\w+ %s\([^)]*\)\s*\{(.*?)\n        \}' % name, SRC, re.S)
        self.assertTrue(m, name)
        return m.group(1)

    def test_no_store_through_a_game_pointer(self):
        self.assertNotRegex(SRC, r'\*\s*reinterpret_cast<(?:int|uint|char|float)\w*\*>\([^)]*\)\s*=[^=]')
        self.assertNotRegex(SRC, r'\bmemcpy\(\s*(?:const_cast|reinterpret_cast)')

    def test_all_hooks_go_through_the_observer(self):
        self.assertNotIn('MH_CreateHook', SRC)
        self.assertNotIn('CreateThread', SRC)
        self.assertIn('obs::ModuleObserver g_obs(kSpec)', SRC)

    def test_lock_and_checks_are_gated(self):
        """8.REACH.B replaced the observe-only rule: the lock and the checks exist, but only behind the seed / lock / RunGate conditions
        (no store through a game pointer is still pinned above, and every detour still calls its original once per path)."""
        for needle in ('SeedOn()', 'g_gate.OnChange', 'g_gate.OnStart', 'g_gate.OnWon', 'g_gate.Suppressed()', 'GetMissionAccess()', 'gen3::FindByMap'):
            self.assertIn(needle, SRC, needle)
        # the three launcher checks are sent from one helper each, and each helper's caller is gated
        self.assertEqual(SRC.count('g_obs.SendRaw('), 3)   # MISSION_LOAD, MISSION_COMPLETE, REACH_CHAPTER: one helper each
        self.assertIn('if (suppressed || !gateOk || !s.ok || s.camp != kTraits.campaign || !SeedOn()) return;', SRC)
        self.assertIn('const bool arm = wrow && gen3::IsPool(*wrow) && SeedOn() && c.counts;', SRC)
        self.assertIn('const bool send = due && gate.ok() && !suppressed && trow && gen3::IsPool(*trow) && SeedOn()', SRC)
        # NULL is only ever passed to the original by the change detour (queued-path refusal)
        self.assertEqual(SRC.count('(nullptr)'), 1)
        self.assertIn('return Orig<ChangeFn>(P_CHANGE)(nullptr);', self.body('DetourChange'))

    def test_forwarding_detours_pass_all_four_registers_and_return_the_result(self):
        for d, pat in (('DetourRevert', 'P_REVERT'), ('DetourRestart', 'P_RESTART'), ('DetourWon', 'P_WON'), ('DetourTitle', 'P_TITLE'),
                       ('DetourSegment', 'P_SEGMENT')):
            self.assertRegex(SRC, r'uint64_t %s\(uint64_t a1, uint64_t a2, uint64_t a3, uint64_t a4\)' % d)
            self.assertRegex(self.body(d), r'return Orig<Fn4>\(%s\)\(a1, a2, a3, a4\);|const uint64_t r = Orig<Fn4>\(%s\)\(a1, a2, a3, a4\);' % (pat, pat))
        self.assertIn('return r;', self.body('DetourWon'))
        self.assertIn('return r;', self.body('DetourTitle'))   # QA R1 m9: the title detour forwards the return register (no void)

    def test_each_detour_calls_its_original_once_with_unchanged_arguments(self):
        calls = {'DetourStart': 'Orig<StartFn>(P_START)(opts)', 'DetourChange': 'Orig<ChangeFn>(P_CHANGE)(opts)',
                 'DetourShell': 'Orig<ShellFn>(P_SHELL)(engine, msg, ctx)', 'DetourDied': 'Orig<DiedFn>(P_DIED)(handle)'}
        for d, call in calls.items():
            self.assertEqual(self.body(d).count('Orig<'), 2 if d == 'DetourChange' else 1, d)   # change: the NULL refusal path and the normal path
            self.assertIn(call, self.body(d), d)
        for d in ('DetourRevert', 'DetourRestart', 'DetourWon', 'DetourTitle', 'DetourSegment'):
            self.assertEqual(self.body(d).count('(a1, a2, a3, a4)'), 1, d)
        self.assertEqual(self.body('DetourDelete').count('(a1, a2, a3, a4)'), 3)   # one per path, never two on the same path

    def test_won_reads_before_and_after_and_names_the_source(self):
        b = self.body('DetourWon')
        self.assertLess(b.index('ReadGlobals(&pre)'), b.index('Orig<Fn4>(P_WON)'))
        self.assertGreater(b.index('ReadGlobals(&post)'), b.index('Orig<Fn4>(P_WON)'))   # win time G[0x1eabc] AFTER the call (QA R1 M1)
        for needle in ('ClassifyWonSrc', 'DecideCompletion', 'lostA=', 'time=%u', 'counts=%d', 'mapgate=%d'):
            self.assertIn(needle, b)
        self.assertNotIn('SendRaw', b)   # the check goes through SendCompleteCheck, gated by SeedOn() and c.counts
        self.assertIn('SendCompleteCheck', b)

    def test_title_logs_before_and_after_and_dedupes(self):
        b = self.body('DetourTitle')
        self.assertLess(b.index('ReadChapterStore(&pre)'), b.index('Orig<Fn4>(P_TITLE)'))
        self.assertGreater(b.index('ReadChapterStore(&post)'), b.index('Orig<Fn4>(P_TITLE)'))
        for needle in ('ChapterChanged', 'g_chapters.Insert', 'chapter=%d', 'changed=%d'):
            self.assertIn(needle, b)

    def test_gate_is_map_id_set_plus_game_type_equals_3(self):
        self.assertRegex(LOGIC, r'g\.gtype = gtype == kGTypeCampaign;')
        self.assertIn('IsCampaignMapId(optsMap) && IsCampaignMapId(scnMap)', LOGIC)
        self.assertNotRegex(LOGIC + SRC, r'gtype\s*!=\s*4')

    def test_state_reset_on_attach_and_detach(self):
        body = SRC.split('void ClearAnchors()')[1].split('\n        }')[0]
        for needle in ('g_curMap = -1', 'g_wonCalls = 0', 'g_titleCalls = 0', 'g_eraseCount = 0', 'g_chapters.Clear()', 'g_wonRep = 0',
                       'g_wonScriptRet = 0', 'g_base = 0'):
            self.assertIn(needle, body)
        self.assertIn('g_chapters.Clear()', self.body('DetourStart'))   # the dedupe restarts at every fresh load
        self.assertIn('g_wonCalls.store(0', self.body('DetourStart'))

    def test_observe_logging_off_keeps_the_hooks_only_for_a_deathlink_seed(self):
        # DL5 QA M1: with the launcher's DEATHLINK_SEED on, the hooks stay (they are DeathLink's send and live-state source); otherwise
        # observe_logging=0 removes them as before
        self.assertIn('bool KeepWhenLoggingOff() { return SeedOn() || DeathLinkSeedOn(); }', SRC)   # 8.REACH.B: a Reach seed keeps its lock too
        self.assertRegex(SRC, r'InstallFields, KeepWhenLoggingOff \}')

    def test_logic_is_pure(self):
        for needle in ('windows.h', 'MH_', 'GetModuleHandle', '__try'):
            self.assertNotIn(needle, LOGIC)

    def test_revert_restart_start_are_expected_together(self):
        # QA R1 m6: a failed revert sets the restart flag and restart runs in the same pump tick; all three lines exist to be correlated
        for ev in ('"revert"', '"restart"', '"start"'):
            self.assertIn('NewMsg(%s)' % ev, SRC)


class Wiring(unittest.TestCase):
    def test_worker_ticks_and_uninstalls_it(self):
        main = (ROOT / 'mcc-ap' / 'HaloAP_DLL' / 'dllmain.cpp').read_text(encoding='utf-8')
        self.assertIn('haloap::ReachTick(g_pipe);', main)
        self.assertIn('haloap::UninstallReachObserve();', main)

    def test_launcher_routes_the_prefix_to_telemetry_only(self):
        br = (ROOT / 'mcc-ap' / 'HaloAP_launcher' / 'ap_bridge.cpp').read_text(encoding='utf-8')
        m = re.search(r'rfind\("REACH: ", 0\) == 0\) \{(.*?)\n        \}', br, re.S)
        self.assertTrue(m)
        self.assertIn('m_telemetry->Reach(message.substr(7))', m.group(1))
        self.assertNotIn('m_progress', m.group(1))
        self.assertEqual(len('REACH: '), 7)

    def test_project_and_native_test_are_wired(self):
        proj = (ROOT / 'mcc-ap' / 'HaloAP_DLL' / 'HaloAP_DLL.vcxproj').read_text(encoding='utf-8')
        for f in ('reach_observe.cpp', 'reach_observe.h', 'reach_observe_logic.h'):
            self.assertIn('hooks\\' + f, proj)
        self.assertIn('test_reach_observe', (ROOT / 'tools' / 'build-native-tests.ps1').read_text(encoding='utf-8'))

    def test_check_hooks_knows_the_module_and_the_spec(self):
        import check_hooks
        self.assertEqual(check_hooks.target_module('GetModuleHandleA("haloreach.dll")'), {'haloreach'})
        self.assertEqual(check_hooks.target_module(SRC), {'haloreach'})
        self.assertEqual(check_hooks.SPECS['reach_observe.cpp']['module'], 'haloreach')


def rva2off(d, r):
    pe = struct.unpack_from('<I', d, 0x3c)[0]
    nsec, opt = struct.unpack_from('<H', d, pe + 6)[0], struct.unpack_from('<H', d, pe + 20)[0]
    for i in range(nsec):
        vs, va, rs, ro = struct.unpack_from('<IIII', d, pe + 24 + opt + 40 * i + 8)
        if va <= r < va + max(vs, rs):
            return ro + r - va
    raise ValueError(hex(r))


@unittest.skipUnless(DLL.exists(), 'MCC install not found')
class Installed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(DLL, 'rb') as f:   # rb only: the install is never opened for writing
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
        rets = sorted(I(c['ret']) for c in DATA['callsites'] if I(c['callee']) == I(FN['game_start']['rva']))
        self.assertEqual(rets, [0xa2c93, 0xa315a])   # game_start: reset and fresh load, the only two callers

    def test_game_won_impl_callers_are_the_five_labelled_ones_and_the_hooked_evaluate_has_none(self):
        # the impl 0x59330 is NOT hooked (its callers keep live values in R10, crash audit F1/F2); the hooked game_won is the script evaluate,
        # which only the HS function table reaches (no direct caller). The impl's five direct callers stay pinned as facts.
        import check_hooks
        img = check_hooks.Image(self.d)
        callers = sorted(x + 5 for x in img.callers_of(I(FN['game_won_impl']['rva'])))
        labels = {k: I(v) for k, v in DATA['won_callers'].items()}
        self.assertEqual(callers, sorted(labels.values()))
        self.assertEqual(img.callers_of(I(FN['won_evaluate']['rva'])), [])
        self.assertEqual(BASE['kWonPattern'], FN['won_evaluate']['rva'])
        script = next(c for c in DATA['callsites'] if c['caller'] == FN['won_evaluate']['rva'])
        self.assertEqual(I(script['ret']), labels['script'])

    def test_scenario_ids_match_missions(self):
        # the options map id the hooks log is the scenario tag's map id (scnr+0xC / +0x10 = campaign 1 / legacy id): all 12 maps
        import importlib.util   # by path: other tests put tools/h3/maplib.py under the same module name
        spec = importlib.util.spec_from_file_location('reach_maplib', ROOT / 'tools' / 'reach' / 'maplib.py')
        maplib = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(maplib)
        missions = json.loads((ROOT / 'data' / 'reach' / 'missions.json').read_text(encoding='utf-8'))['missions']
        maps = MCC / 'haloreach' / 'maps'
        seen = 0
        for m in missions:
            p = maps / (m['code'] + '.map')
            if not p.exists():
                continue
            with maplib.ReachMap(str(p)) as mp:
                t = mp.scnr()
                cid, mid = struct.unpack_from('<ii', mp.m, t['off'] + 0xC)
                self.assertEqual((cid, mid), (1, m['legacy_map_id']), m['code'])
                seen += 1
        self.assertGreater(seen, 0)


if __name__ == '__main__':
    unittest.main()
