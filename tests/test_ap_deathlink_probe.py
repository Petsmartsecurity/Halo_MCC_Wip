"""ADR-008 / QA M2: the DeathLink probe can only ever talk to a local test room as a DLTest* slot. No network in these tests."""
import importlib.util, pathlib, socket, sys, unittest
from unittest import mock

ROOT = pathlib.Path(__file__).parents[1]
_spec = importlib.util.spec_from_file_location('ap_deathlink_probe', ROOT / 'tools/shared/ap_deathlink_probe.py')
p = importlib.util.module_from_spec(_spec)
sys.modules['ap_deathlink_probe'] = p
_spec.loader.exec_module(p)


class TestHostGuard(unittest.TestCase):
    def test_loopback_is_accepted(self):
        self.assertEqual(p.check_host('localhost'), ('ws', 'localhost', 38281))
        self.assertEqual(p.check_host('localhost:38282'), ('ws', 'localhost', 38282))
        self.assertEqual(p.check_host('127.0.0.1:38282'), ('ws', '127.0.0.1', 38282))
        self.assertEqual(p.check_host('ws://127.0.0.1:1234'), ('ws', '127.0.0.1', 1234))
        self.assertEqual(p.check_host('wss://localhost'), ('wss', 'localhost', 38281))
        self.assertEqual(p.check_host('ws://[::1]:38282'), ('ws', '::1', 38282))
        self.assertEqual(p.check_host('LOCALHOST'), ('ws', 'localhost', 38281))

    def test_everything_else_is_refused(self):
        for bad in ('archipelago.gg', 'archipelago.gg:38281', 'ws://example.com:38282', 'localhost.evil.com', '127.0.0.1.nip.io',
                    'ws://localhost@evil.com', 'ws://evil.com@localhost', 'ws://user:pw@localhost:1', '192.168.1.5', '10.0.0.1:38282',
                    '0.0.0.0', 'ws://127.0.0.2', 'http://localhost', 'ftp://localhost', 'localhost/evil', 'localhost?x=1',
                    '', '   ', 'ws://', 'ws://:38282', 'localhost:99999', 'localhost:abc', 'evil.com/localhost', '[::2]', 'ws://localhost.'):
            with self.assertRaises(p.Refused, msg=bad):
                p.check_host(bad)


class TestSlotGuard(unittest.TestCase):
    def test_throwaway_slots_are_accepted(self):
        for ok in ('DLTestA', 'DLTestB', 'DLTest', 'DLTest_1'):
            self.assertEqual(p.check_slot(ok), ok)

    def test_real_looking_slots_are_refused(self):
        for bad in ('Alice', 'dltest', 'DLTES', 'XDLTest', ' DLTestA', '', 'dltestA', 'Player1', 'DLTest' + 'x' * 20, 'DLTest\u00e9', 'DLTest\n', None, 5):
            with self.assertRaises(p.Refused, msg=repr(bad)):
                p.check_slot(bad)


class TestMain(unittest.TestCase):
    def test_refusal_is_exit_2_before_any_socket(self):
        with mock.patch.object(socket, 'create_connection', side_effect=AssertionError('socket opened')), \
             mock.patch.object(p, 'WS', side_effect=AssertionError('socket opened')):
            self.assertEqual(p.main(['archipelago.gg', 'DLTestB']), 2)
            self.assertEqual(p.main(['localhost', 'Alice']), 2)
            self.assertEqual(p.main(['localhost.evil.com', 'Alice']), 2)
            self.assertEqual(p.main(['ws://evil.com@localhost:38282', 'DLTestB']), 2)

    def test_wrong_arg_count_is_not_a_connect(self):
        with mock.patch.object(p, 'WS', side_effect=AssertionError('socket opened')):
            self.assertEqual(p.main(['localhost']), 1)

    def test_the_server_reported_name_is_checked_too(self):
        reply = {'cmd': 'Connected', 'slot': 2, 'team': 0, 'players': [{'team': 0, 'slot': 1, 'name': 'Alice'}, {'team': 0, 'slot': 2, 'name': 'Bob'}]}
        self.assertEqual(p.connected_slot_name(reply), 'Bob')
        self.assertFalse(p.connected_slot_name(reply).startswith(p.SLOT_PREFIX))
        self.assertIsNone(p.connected_slot_name({'slot': 9, 'players': []}))


class TestPackets(unittest.TestCase):
    def test_bounce_is_a_deathlink(self):
        b = p.bounce_packet('DLTestB', 123.5)
        self.assertEqual(b['tags'], ['DeathLink'])
        self.assertEqual(b['data']['time'], 123.5)
        self.assertEqual(b['data']['source'], 'DLTestB')
        self.assertIn('DLTestB', b['data']['cause'])

    def test_connect_tags(self):
        self.assertEqual(p.connect_packet('DLTestB', '', ['DeathLink'])['tags'], ['DeathLink'])
        self.assertEqual(p.connect_packet('DLTestB', '', [])['tags'], [])
        self.assertEqual(p.connect_packet('DLTestB', '', [])['game'], 'Halo The Master Chief Collection')


if __name__ == '__main__':
    unittest.main()
