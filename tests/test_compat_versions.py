"""QA M2: the version our launcher sends in Connect must equal the apworld's required_client_version (an upstream launcher
sends 1.2.0 and is refused), and the slot_data feature level must match what the launcher understands."""
import pathlib, re, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
H = (ROOT / 'mcc-ap/HaloAP_launcher/compat.h').read_text(encoding='utf-8')
INIT = (ROOT / 'mcc-ap/apworld/halo_mcc/__init__.py').read_text(encoding='utf-8')
GEN = (ROOT / 'mcc-ap/apworld/halo_mcc/generate_early.py').read_text(encoding='utf-8')
BRIDGE = (ROOT / 'mcc-ap/HaloAP_launcher/ap_bridge.cpp').read_text(encoding='utf-8')
UPSTREAM_LAUNCHER = (1, 2, 0)


class TestCompat(unittest.TestCase):
    def test_sent_version_equals_required(self):
        sent = tuple(int(re.search(r'kClientVersion%s = (\d+);' % n, H).group(1)) for n in ('Major', 'Minor', 'Build'))
        required = tuple(int(x) for x in re.search(r'required_client_version = \((\d+), (\d+), (\d+)\)', INIT).groups())
        # ordinary seeds require 1.2.10; DeathLink seeds require what DEATHLINK_CLIENT_VERSION says (ADR-008); the launcher sends the newest
        dl = tuple(int(x) for x in re.search(r'DEATHLINK_CLIENT_VERSION = \((\d+), (\d+), (\d+)\)', GEN).groups())
        # DeathLink seeds with death_link_amnesty > 1 require AMNESTY_CLIENT_VERSION (DL4); the launcher sends the newest of all
        am = tuple(int(x) for x in re.search(r'AMNESTY_CLIENT_VERSION = \((\d+), (\d+), (\d+)\)', GEN).groups())
        # DeathLink seeds with a non-CE game enabled require ALLGAMES_DL_CLIENT_VERSION (DL5); the launcher sends the newest of all
        ag = tuple(int(x) for x in re.search(r'ALLGAMES_DL_CLIENT_VERSION = \((\d+), (\d+), (\d+)\)', GEN).groups())
        # seeds with Halo 3 and kill milestones require H3_KILLS_CLIENT_VERSION (8.H3.K); the launcher sends the newest of all
        hk = tuple(int(x) for x in re.search(r'H3_KILLS_CLIENT_VERSION = \((\d+), (\d+), (\d+)\)', GEN).groups())
        # seeds that play Reach require REACH_CLIENT_VERSION (8.REACH.B); the launcher sends the newest of all
        rc = tuple(int(x) for x in re.search(r'REACH_CLIENT_VERSION = \((\d+), (\d+), (\d+)\)', GEN).groups())
        # seeds that play Reach with skull items or skull-run checks require REACH_SKULLS_CLIENT_VERSION (8.REACH.SK4); the launcher sends the newest of all
        rs = tuple(int(x) for x in re.search(r'REACH_SKULLS_CLIENT_VERSION = \((\d+), (\d+), (\d+)\)', GEN).groups())
        # seeds that play Reach with kill milestones require REACH_KILLS_CLIENT_VERSION (8.REACH.K); the launcher sends the newest of all
        rk = tuple(int(x) for x in re.search(r'REACH_KILLS_CLIENT_VERSION = \((\d+), (\d+), (\d+)\)', GEN).groups())
        # seeds that play ODST require ODST_CLIENT_VERSION (8.ODST.B); the launcher sends the newest of all
        oc = tuple(int(x) for x in re.search(r'ODST_CLIENT_VERSION = \((\d+), (\d+), (\d+)\)', GEN).groups())
        self.assertEqual(sent, oc)
        self.assertEqual(oc, (1, 2, 18))
        self.assertLess(rk, oc)
        self.assertEqual(rk, (1, 2, 17))
        self.assertLess(rs, rk)
        self.assertEqual(rs, (1, 2, 16))
        self.assertLess(rc, rs)
        self.assertLess(hk, rc)
        self.assertEqual(ag, (1, 2, 13))
        self.assertEqual(hk, (1, 2, 14))
        self.assertLess(ag, hk)
        self.assertLess(am, ag)
        self.assertLess(dl, am)
        self.assertLessEqual(required, dl)
        self.assertGreater(required, UPSTREAM_LAUNCHER)  # AP compares tuples: minver > sent -> IncompatibleVersion
        self.assertIn('{ kClientVersionMajor, kClientVersionMinor, kClientVersionBuild }', BRIDGE)

    def test_killsanity_version_matches(self):
        launcher = int(re.search(r'kKillsanityVersion = (\d+);', H).group(1))
        world = int(re.search(r'^KILLSANITY_VERSION = (\d+)', INIT, re.M).group(1))
        self.assertEqual(launcher, world)
        self.assertIn('"killsanity_version": KILLSANITY_VERSION', INIT)
        self.assertIn('killsanity_version', BRIDGE)

    def test_launcher_does_not_force_wss(self):
        main = (ROOT / 'mcc-ap/HaloAP_launcher/main.cpp').read_text(encoding='utf-8')
        self.assertNotIn('"wss://" + serverUri', main)
        self.assertIn('NormalizeServerAddress', main)


if __name__ == '__main__':
    unittest.main()
