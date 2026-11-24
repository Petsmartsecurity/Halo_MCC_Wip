"""QA M2: the version our launcher sends in Connect must equal the apworld's required_client_version (an upstream launcher
sends 1.2.0 and is refused), and the slot_data feature level must match what the launcher understands."""
import pathlib, re, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
H = (ROOT / 'mcc-ap/HaloAP_launcher/compat.h').read_text(encoding='utf-8')
INIT = (ROOT / 'mcc-ap/apworld/halo_mcc/__init__.py').read_text(encoding='utf-8')
BRIDGE = (ROOT / 'mcc-ap/HaloAP_launcher/ap_bridge.cpp').read_text(encoding='utf-8')
UPSTREAM_LAUNCHER = (1, 2, 0)


class TestCompat(unittest.TestCase):
    def test_sent_version_equals_required(self):
        sent = tuple(int(re.search(r'kClientVersion%s = (\d+);' % n, H).group(1)) for n in ('Major', 'Minor', 'Build'))
        required = tuple(int(x) for x in re.search(r'required_client_version = \((\d+), (\d+), (\d+)\)', INIT).groups())
        self.assertEqual(sent, required)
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
