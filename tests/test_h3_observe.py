"""Halo 3 observe-only hook source (mcc-ap/HaloAP_DLL/hooks/h3_observe.cpp, PLAN 8.H3.2), source and data only: every
signature in the source is the one of data/halo3/h3_base_hooks.json (or the kill-path doc for the three extra ones), the
resolved baseline data/halo3/h3_symbols.json has each at its stated RVA and the RIP anchors at the json targets.
The source-vs-installed-DLL checks (unique signature, call sites, anchors, struct constants, table order) are the
`hook-symbols` gate, tools/shared/check_hooks.py (mutation tests: tests/test_check_hooks.py)."""
import json, pathlib, re, unittest
ROOT = pathlib.Path(__file__).parents[1]
SRC = (ROOT / 'mcc-ap' / 'HaloAP_DLL' / 'hooks' / 'h3_observe.cpp').read_text(encoding='utf-8')
DATA = json.loads((ROOT / 'data' / 'halo3' / 'h3_base_hooks.json').read_text())
BASE = json.loads((ROOT / 'data' / 'halo3' / 'h3_symbols.json').read_text())
FN = {f['name']: f for f in DATA['functions']}

# source pattern name -> (json function name or None, expected RVA when not in the json: h3-kill-path.md section 5)
PATTERNS = {'kStartPattern': ('main_game_start', None), 'kChangePattern': ('main_game_change_immediate', None),
            'kRevertPattern': ('revert_handler', None), 'kRestartPattern': ('restart_handler', None),
            'kWonPattern': ('game_won_impl', None), 'kTitlePattern': ('cinematic_set_title_impl', None),
            'kShellPattern': ('engine_slot3_shell_msg', None), 'kDiedPattern': ('actor_died', None),
            'kDeletePattern': (None, 0x55f2f0), 'kResetMapPattern': ('main_game_reset_map', None),
            'kUpdatePattern': ('main_game_change_update', None), 'kCkptPattern': ('checkpoint_options_apply', None),
            'kMenuPattern': ('main_game_return_to_menu', None), 'kDiffPattern': ('game_difficulty_get_real_impl', None),
            'kUnitDiePattern': (None, 0x354f70), 'kAiKillPattern': (None, 0x560b2c),
            'kEraseWorkerPattern': (None, 0x560aa8)}
DETOURS = ['DetourStart', 'DetourChange', 'DetourRevert', 'DetourRestart', 'DetourWon', 'DetourTitle', 'DetourShell',
           'DetourDied', 'DetourDelete']


def source_pattern(name):
    m = re.search(r'const char\* %s =\s*((?:"[^"]*"\s*)+);' % name, SRC)
    assert m, name
    return ' '.join(''.join(re.findall(r'"([^"]*)"', m.group(1))).split())


class Source(unittest.TestCase):
    def test_json_signatures_are_the_source_signatures(self):
        for pat, (fn, _) in PATTERNS.items():
            if fn:
                self.assertEqual(source_pattern(pat), ' '.join(FN[fn]['sig'].split()), pat)

    def test_baseline_has_each_pattern_at_its_expected_rva(self):
        for pat, (fn, rva) in PATTERNS.items():
            self.assertEqual(BASE[pat], hex(int(FN[fn]['rva'], 16) if fn else rva), pat)

    def test_baseline_anchors_are_the_json_anchors(self):
        anchors = {a['name']: a['target'] for a in DATA['anchors']}
        self.assertEqual(BASE['kTlsIndexOp'], anchors['tls_index'])
        self.assertEqual(BASE['kScnPtrOp'], anchors['scenario_tag_ptr'])

    def test_observe_only_shape(self):
        # no store through a game pointer; every detour is defined
        self.assertNotRegex(SRC, r'\*\s*reinterpret_cast<(?:int|uint|char|float)\w*\*>\([^)]*\)\s*=[^=]')
        for d in DETOURS:
            self.assertIn(d, SRC)


class LockSource(unittest.TestCase):
    """8.H3.B2: the lock / check wiring in the source (the rules themselves are native-tested: mcc-ap/tests/test_gen3_lock.cpp)."""
    LOGIC = (ROOT / 'mcc-ap' / 'HaloAP_DLL' / 'hooks' / 'gen3_lock_logic.h').read_text(encoding='utf-8')

    def test_all_hooks_go_through_the_observer(self):
        # reload-safe install: no raw MinHook call, no own threads; the shared ModuleObserver owns install / retry / forget
        self.assertNotIn('MH_CreateHook', SRC)
        self.assertNotIn('CreateThread', SRC)
        self.assertIn('obs::ModuleObserver g_obs(kSpec)', SRC)

    def test_state_reset_on_attach_and_detach(self):
        body = SRC.split('void ClearAnchors()')[1].split('}')[0]
        for needle in ('g_gate.Reset()', 'g_engine = nullptr', 'g_curMap = -1', 'g_sentMap = -1'):
            self.assertIn(needle, body)

    def test_null_only_from_the_decision(self):
        # the only call of the original change_immediate with NULL is the Action::Null branch
        self.assertEqual(SRC.count('P_CHANGE)(nullptr)'), 1)
        self.assertRegex(SRC, r'if \(out\.action == gen3::Action::Null\) \{[^}]*P_CHANGE\)\(nullptr\)')
        self.assertIn('in.src = src;', SRC)   # keyed by the verified return address
        self.assertRegex(self.LOGIC, r'o\.action = in\.src == h3::ChangeSrc::Queue \? Action::Null : Action::QuitAfterLoad')

    def test_checks_are_the_three_launcher_messages(self):
        self.assertIn('"MISSION_COMPLETE: %s"', SRC)
        self.assertIn('"CHAPTER:%u"', SRC)
        self.assertIn('FormatMissionLoad', SRC)
        self.assertIn("MISSION_LOAD: path='%s%s", self.LOGIC)

    def test_every_check_is_gated(self):
        # a check needs the launcher's On report (SeedOn), an unlocked load, and the map whose MISSION_LOAD went out
        self.assertIn('if (suppressed || !s.ok || s.camp != kTraits.campaign || !SeedOn()) return;', SRC)
        self.assertIn('g_sentMap.load(std::memory_order_relaxed) == map', SRC)
        self.assertIn('const bool send = !suppressed && row && gen3::IsPool(*row) && SeedOn()', SRC)
        self.assertIn('w.send && g_sentMap', SRC)

    def test_completion_is_sent_before_the_original_returns_control_to_the_advance(self):
        # the win path (user session): won -> immediately a queued change. The completion leaves inside DetourWon, the change comes later.
        won = SRC.split('void DetourWon()')[1].split('void DetourTitle')[0]
        self.assertIn('SendCompleteCheck(*row)', won)
        self.assertIn('g_gate.OnWon(was, arm)', won)

    def test_observe_logging_off_keeps_the_lock_of_an_h3_seed(self):
        # QA B2 m3: the observer stays installed when the seed plays Halo 3; only telemetry is silenced
        self.assertIn('bool KeepWhenLoggingOff() { return SeedOn() || DeathLinkSeedOn(); }', SRC)   # DL5 QA M1: or the seed has DeathLink
        self.assertRegex(SRC, r'InstallFields, KeepWhenLoggingOff \}')
        obs = (ROOT / 'mcc-ap' / 'HaloAP_DLL' / 'hooks' / 'module_observer.cpp').read_text(encoding='utf-8')
        self.assertIn('ObserverWanted(ObserveLoggingEnabled(), m_spec.keepWhenLoggingOff && m_spec.keepWhenLoggingOff())', obs)
        send = obs.split('void ModuleObserver::Send(Msg& m)')[1].split('}')[0]
        self.assertIn('TelemetryWanted', send)
        raw = obs.split('bool ModuleObserver::SendRaw')[1].split('}')[0]
        self.assertNotIn('ObserveLogging', raw)      # the checks never follow the telemetry switch

    def test_quit_deadline_is_stored_with_the_arming(self):
        # QA B2 m1: no separate deadline variable next to the pending flag any more
        self.assertNotIn('g_quitAt', SRC)
        self.assertIn('g_gate.OnStart(kind, GetTickCount64())', SRC)
        self.assertRegex(self.LOGIC, r'm_quitAt\.store\(nowMs \+ kQuitSettleMs[^;]*;\s*m_quitPending\.store\(true')

    def test_table_is_data_not_code(self):
        self.assertIn('kH3Missions', SRC)
        self.assertNotIn('kH3Missions', self.LOGIC)   # the rules take the table as a Traits row: they name no Halo 3 table


if __name__ == '__main__':
    unittest.main()
