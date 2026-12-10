"""Halo 3: ODST observe-only hook source (mcc-ap/HaloAP_DLL/hooks/odst_observe.cpp, PLAN 8.ODST.O), source and data: every signature in
the source is the one of data/odst/odst_base_hooks.json (research docs/research/odst-base-hooks.md section 3.1), the baseline
data/odst/odst_symbols.json has each at its stated RVA, the source-vs-installed-DLL checks (unique signature, call sites, anchors, struct
constants, table order) are the `hook-symbols` gate (tools/shared/check_hooks.py, mutation tests tests/test_check_hooks.py). The
installed-DLL tests here re-read the json against halo3odst.dll and the 11 campaign maps; they skip without the MCC install."""
import json, os, pathlib, re, struct, sys, unittest
ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / 'tools' / 'shared'))
import sigscan
HOOKS = ROOT / 'mcc-ap' / 'HaloAP_DLL' / 'hooks'
SRC = (HOOKS / 'odst_observe.cpp').read_text(encoding='utf-8')
LOGIC = (HOOKS / 'odst_observe_logic.h').read_text(encoding='utf-8')
DATA = json.loads((ROOT / 'data' / 'odst' / 'odst_base_hooks.json').read_text())
BASE = json.loads((ROOT / 'data' / 'odst' / 'odst_symbols.json').read_text())
FN = {f['name']: f for f in DATA['functions']}
MCC = pathlib.Path(os.environ.get('MCC_DIR', r'D:/Games/steamapps/common/Halo The Master Chief Collection'))
DLL = MCC / 'halo3odst' / 'halo3odst.dll'
I = lambda s: int(s, 16)

PATTERNS = {'kStartPattern': 'main_game_start', 'kChangePattern': 'main_game_change_immediate', 'kRevertPattern': 'revert_handler',
            'kRestartPattern': 'restart_handler', 'kWonPattern': 'game_won', 'kTitlePattern': 'cinematic_set_title_impl',
            'kShellPattern': 'engine_slot3_shell_msg', 'kDiedPattern': 'actor_died', 'kDeletePattern': 'actor_delete',
            'kLevelAdvancePattern': 'game_level_advance_impl', 'kGpBitPattern': 'gp_bit_set', 'kBeaconPattern': 'gp_notify_beacon_found_impl',
            'kAudioPattern': 'gp_notify_audio_log_accessed_impl', 'kSegmentPattern': 'data_mine_set_mission_segment_impl',
            'kResetMapPattern': 'main_game_reset_map', 'kUpdatePattern': 'main_game_change_update', 'kCkptPattern': 'checkpoint_options_apply',
            'kMenuPattern': 'main_game_return_to_menu', 'kDiffPattern': 'game_difficulty_get_real_impl', 'kUnitDiePattern': 'unit_die',
            'kAiKillPattern': 'ai_kill', 'kGpSetPattern': 'gp_boolean_set_impl'}
HOOK_DETOURS = ['DetourStart', 'DetourChange', 'DetourRevert', 'DetourRestart', 'DetourWon', 'DetourTitle', 'DetourShell', 'DetourDied',
                'DetourDelete', 'DetourLevelAdvance', 'DetourGpBitSet', 'DetourBeacon', 'DetourAudio', 'DetourSegment']


def source_pattern(name):
    m = re.search(r'const char\* %s =\s*((?:"[^"]*"\s*)+);' % name, SRC)
    assert m, name
    return ' '.join(''.join(re.findall(r'"([^"]*)"', m.group(1))).split())


class Source(unittest.TestCase):
    def test_plan_counts(self):
        # research section 7: 14 hooks, 21 patterns; the gp_boolean_set anchor (script / init discriminator) is the 22nd, under the caps of 16 / 24
        self.assertEqual(len(PATTERNS), 22)
        self.assertEqual(len(HOOK_DETOURS), 14)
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

    def test_start_signature_is_odst_only(self):
        # QA R1 m7: the 4 extra tokens (+0x74) keep the ODST game_start from also matching halo3.dll
        self.assertTrue(source_pattern('kStartPattern').endswith('44 0F B7 40 74'))

    def test_every_detour_is_defined(self):
        for d in HOOK_DETOURS:
            self.assertRegex(SRC, r'\b%s\(' % d)


class ObserveOnly(unittest.TestCase):
    """The contract of 8.ODST.O: log only. Every detour forwards what it was given and returns the original's value."""

    def body(self, name):
        m = re.search(r'\w+ %s\([^)]*\)\s*\{(.*?)\n        \}' % name, SRC, re.S)
        self.assertTrue(m, name)
        return m.group(1)

    def test_no_store_through_a_game_pointer(self):
        self.assertNotRegex(SRC, r'\*\s*reinterpret_cast<(?:int|uint|char|float)\w*\*>\([^)]*\)\s*=[^=]')

    def test_all_hooks_go_through_the_observer(self):
        self.assertNotIn('MH_CreateHook', SRC)
        self.assertNotIn('CreateThread', SRC)
        self.assertIn('obs::ModuleObserver g_obs(kSpec)', SRC)

    def test_lock_and_checks_are_gated(self):
        """8.ODST.B replaced the observe-only rule: the lock and the checks exist, but only behind the seed / lock / surv==0 conditions
        (no store through a game pointer is still pinned above, and every detour still calls its original once per path)."""
        for needle in ('SeedOn()', 'g_gate.OnChange', 'g_gate.OnStart', 'g_gate.OnWon', 'g_gate.Suppressed()', 'GetMissionAccess()', 'gen3::FindByMap'):
            self.assertIn(needle, SRC, needle)
        # the launcher checks leave from one place each (MISSION_LOAD, MISSION_COMPLETE, ODST_BEACON), each gated by SeedOn() and a clean load
        self.assertEqual(SRC.count('g_obs.SendRaw('), 3)
        self.assertIn('if (suppressed || !s.ok || s.mode != 1 || s.camp != kTraits.campaign || !odst::IsCampaignRun(s.surv) || !SeedOn()) return;', SRC)
        self.assertIn('odst::ArmAfterWin(arow && gen3::IsPool(*arow), adv.once, SeedOn())', SRC)
        self.assertIn('odst::BeaconSendDue(fb != nullptr, map, g.ok, g.ok ? g.surv : -1, SeedOn(), g_gate.Suppressed(),', SRC)   # map == kHubMap, surv == 0, seed on, unlocked load: see TestSendPredicates
        # NULL is only ever passed to the original by the change detour (queued-path refusal); nothing is injected (no quit sequence)
        self.assertEqual(SRC.count('(nullptr)'), 1)
        self.assertIn('return Orig<ChangeFn>(P_CHANGE)(nullptr);', self.body('DetourChange'))
        self.assertNotIn('QuitSequence', SRC)
        self.assertNotIn('InjectQuit', SRC)

    def test_forwarding_detours_pass_all_four_registers_and_return_the_result(self):
        for d, pat in (('DetourWon', 'P_WON'), ('DetourLevelAdvance', 'P_LEVEL_ADVANCE'), ('DetourGpBitSet', 'P_GP_BIT'),
                       ('DetourBeacon', 'P_BEACON'), ('DetourAudio', 'P_AUDIO'), ('DetourSegment', 'P_SEGMENT')):
            self.assertRegex(SRC, r'uint64_t %s\(uint64_t a1, uint64_t a2, uint64_t a3, uint64_t a4\)' % d)
            self.assertRegex(self.body(d), r'return Orig<Fn4>\(%s\)\(a1, a2, a3, a4\);|const uint64_t r = Orig<Fn4>\(%s\)\(a1, a2, a3, a4\);' % (pat, pat))
        self.assertIn('return r;', self.body('DetourWon'))

    def test_each_detour_calls_its_original_once_with_unchanged_arguments(self):
        calls = {'DetourStart': 'Orig<StartFn>(P_START)(opts)', 'DetourChange': 'Orig<ChangeFn>(P_CHANGE)(opts)',
                 'DetourTitle': 'Orig<TitleFn>(P_TITLE)(idx, dur)', 'DetourShell': 'Orig<ShellFn>(P_SHELL)(engine, msg, ctx)',
                 'DetourDied': 'Orig<DiedFn>(P_DIED)(handle)'}
        for d, call in calls.items():
            self.assertEqual(self.body(d).count('Orig<'), 2 if d == 'DetourChange' else 1, d)   # change: the NULL refusal path and the normal path
            self.assertIn(call, self.body(d), d)
        self.assertEqual(self.body('DetourDelete').count('(a1, a2, a3, a4)'), 3)   # one per path, never two on the same path

    def test_every_gated_line_carries_surv(self):
        # QA R1 M2: Firefight is mode 1 with the survival flag; start / change / won / level_advance all log it
        for d in ('DetourStart', 'DetourChange', 'DetourWon', 'DetourLevelAdvance'):
            self.assertIn('surv=%d', self.body(d), d)

    def test_completion_source_is_level_advance(self):
        self.assertIn('DecideAdvance', self.body('DetourLevelAdvance'))
        self.assertNotIn('DecideAdvance', self.body('DetourWon'))
        self.assertIn('g_advanceCalls.store(0', self.body('DetourStart'))   # the once rule counts per load

    def test_state_reset_on_attach_and_detach(self):
        body = SRC.split('void ClearAnchors()')[1].split('}')[0]
        for needle in ('g_curMap = -1', 'g_advanceCalls = 0', 'g_gpOther = 0', 'g_eraseCount = 0', 'g_wonRep = 0', 'g_gpScriptRet = 0'):
            self.assertIn(needle, body)

    def test_observe_logging_off_keeps_the_hooks_only_for_a_deathlink_seed(self):
        # DL5 QA M1: with the launcher's DEATHLINK_SEED on, the hooks stay (they are DeathLink's send and live-state source); otherwise
        # observe_logging=0 removes them as before
        self.assertIn('bool KeepWhenLoggingOff() { return SeedOn() || DeathLinkSeedOn(); }', SRC)   # 8.ODST.B: an ODST seed keeps its lock too
        self.assertRegex(SRC, r'InstallFields, KeepWhenLoggingOff \}')

    def test_logic_is_pure(self):
        for needle in ('windows.h', 'MH_', 'GetModuleHandle', '__try'):
            self.assertNotIn(needle, LOGIC)


class Wiring(unittest.TestCase):
    def test_worker_ticks_and_uninstalls_it(self):
        main = (ROOT / 'mcc-ap' / 'HaloAP_DLL' / 'dllmain.cpp').read_text(encoding='utf-8')
        self.assertIn('haloap::OdstTick(g_pipe);', main)
        self.assertIn('haloap::UninstallOdstObserve();', main)

    def test_launcher_routes_the_prefix_to_telemetry_only(self):
        br = (ROOT / 'mcc-ap' / 'HaloAP_launcher' / 'ap_bridge.cpp').read_text(encoding='utf-8')
        m = re.search(r'rfind\("ODST: ", 0\) == 0\) \{(.*?)\n        \}', br, re.S)
        self.assertTrue(m)
        self.assertIn('m_telemetry->Odst(message.substr(6))', m.group(1))
        self.assertNotIn('m_progress', m.group(1))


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
        rets = sorted(I(c['ret']) for c in DATA['callsites'] if I(c['callee']) == 0x150f0c)
        self.assertEqual(rets, [0x14ef85, 0x14f6c1])   # main_game_start: reset and fresh load, the only two callers

    def test_scenario_ids_match_missions(self):
        # the options map id the hooks log is the scenario tag's map id (scnr+8/+0xC = campaign 1 / legacy id): all 11 maps
        import importlib.util
        spec = importlib.util.spec_from_file_location('h3_maplib', ROOT / 'tools' / 'h3' / 'maplib.py')
        maplib = importlib.util.module_from_spec(spec)
        sys.modules['h3_maplib'] = maplib
        spec.loader.exec_module(maplib)
        missions = json.loads((ROOT / 'data' / 'odst' / 'missions.json').read_text(encoding='utf-8'))['missions']
        maps = MCC / 'halo3odst' / 'maps'
        seen = 0
        for m in missions:
            p = maps / (m['code'] + '.map')
            if not p.exists():
                continue
            with maplib.H3Map(str(p)) as mp:
                t = mp.scnr()
                cid, mid = struct.unpack_from('<ii', mp.m, t['off'] + 8)
                self.assertEqual((cid, mid), (1, m['legacy_id']), m['code'])
                seen += 1
        self.assertGreater(seen, 0)


if __name__ == '__main__':
    unittest.main()
