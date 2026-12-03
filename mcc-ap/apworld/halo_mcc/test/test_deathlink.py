"""DeathLink option (ADR-008): off by default and invisible (slot_data, required version), on adds exactly death_link=1 and
requires launcher 1.2.11. The goldens (ce/h2/h3_golden.json) already prove the off case is byte-identical."""
import contextlib
import io
import unittest

from Options import DeathLink

from .. import MCCWorld
from ..generate_early import DEATHLINK_CLIENT_VERSION, PASSTHROUGH_OPTIONS
from ..mcc_options import MCCOptions
from .ce_snapshot import build


def world(options, seed=1):
    with contextlib.redirect_stdout(io.StringIO()):
        return build(options, seed).worlds[1]


class TestDeathLink(unittest.TestCase):
    def test_option_is_aps_standard_toggle_default_off(self):
        self.assertIs(MCCOptions.type_hints["death_link"], DeathLink)
        self.assertEqual(DeathLink.default, 0)

    def test_off_changes_nothing(self):
        w = world({})
        self.assertNotIn("death_link", w.fill_slot_data())
        self.assertEqual(w.required_client_version, (1, 2, 10))
        self.assertNotIn("required_client_version", vars(w))      # still the class attribute
        self.assertEqual(w.fill_slot_data()["killsanity_version"], 1)

    def test_on_adds_the_key_and_the_version(self):
        w = world({"death_link": True})
        off = world({}).fill_slot_data()
        on = w.fill_slot_data()
        self.assertEqual(on.pop("death_link"), 1)
        self.assertEqual(on, off)                                  # nothing else moved
        self.assertEqual(w.required_client_version, DEATHLINK_CLIENT_VERSION)
        self.assertEqual(DEATHLINK_CLIENT_VERSION, (1, 2, 11))
        self.assertEqual(MCCWorld.required_client_version, (1, 2, 10))  # class value unchanged: other seeds keep it
        self.assertEqual(on["killsanity_version"], 1)

    def test_instance_version_does_not_leak_between_worlds(self):
        world({"death_link": True})
        self.assertEqual(world({}).required_client_version, (1, 2, 10))

    def test_ut_passthrough_lists_it(self):
        self.assertEqual(PASSTHROUGH_OPTIONS["death_link"], "death_link")

    def test_ut_regen_keeps_the_version(self):
        from .test_universal_tracker import _gen
        real = _gen({"death_link": True}, 3)
        slot = real.worlds[1].fill_slot_data()
        regen = _gen({}, 9, slot)
        self.assertEqual(regen.worlds[1].required_client_version, (1, 2, 11))
        self.assertEqual(regen.worlds[1].fill_slot_data()["death_link"], 1)

    def test_yaml_value_parses(self):
        self.assertEqual(DeathLink.from_any(True).value, 1)
        self.assertEqual(DeathLink.from_text("true").value, 1)


if __name__ == "__main__":
    unittest.main()
