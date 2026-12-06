"""DeathLink option (ADR-008): off by default and invisible (slot_data, required version), on adds exactly death_link=1 and
requires launcher 1.2.11. The goldens (ce/h2/h3_golden.json) already prove the off case is byte-identical."""
import contextlib
import io
import unittest

from Options import DeathLink

from .. import MCCWorld
from ..generate_early import AMNESTY_CLIENT_VERSION, DEATHLINK_CLIENT_VERSION, PASSTHROUGH_OPTIONS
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


class TestDeathLinkAmnesty(unittest.TestCase):
    def test_option_range_default_display(self):
        opt = MCCOptions.type_hints["death_link_amnesty"]
        self.assertEqual((opt.range_start, opt.range_end, opt.default), (1, 20, 1))
        self.assertEqual(opt.display_name, "DeathLink Amnesty")
        self.assertIn("3 = your deaths 1 and 2 send nothing", " ".join(opt.__doc__.split()))

    def test_default_adds_nothing(self):
        for dl in ({}, {"death_link": True}, {"death_link": True, "death_link_amnesty": 1}):
            w = world(dl)
            self.assertNotIn("death_link_amnesty", w.fill_slot_data())
        self.assertEqual(world({"death_link": True, "death_link_amnesty": 1}).required_client_version, (1, 2, 11))

    def test_amnesty_without_death_link_is_inert(self):
        w = world({"death_link_amnesty": 5})
        self.assertEqual(w.fill_slot_data(), world({}).fill_slot_data())
        self.assertEqual(w.required_client_version, (1, 2, 10))

    def test_amnesty_above_one_in_slot_data_and_version(self):
        w = world({"death_link": True, "death_link_amnesty": 3})
        on = w.fill_slot_data()
        self.assertEqual(on.pop("death_link_amnesty"), 3)
        self.assertEqual(on, world({"death_link": True}).fill_slot_data())   # nothing else moved
        self.assertEqual(w.required_client_version, AMNESTY_CLIENT_VERSION)
        self.assertEqual(AMNESTY_CLIENT_VERSION, (1, 2, 12))
        self.assertEqual(MCCWorld.required_client_version, (1, 2, 10))
        self.assertEqual(world({"death_link": True}).required_client_version, (1, 2, 11))   # no leak

    def test_range_bounds_enforced(self):
        from Options import OptionError
        opt = MCCOptions.type_hints["death_link_amnesty"]
        self.assertEqual(opt.from_any(20).value, 20)
        with self.assertRaises(Exception):
            opt.from_any(21)
        with self.assertRaises(Exception):
            opt.from_any(0)

    def test_ut_passthrough_and_regen(self):
        from .test_universal_tracker import _gen
        self.assertEqual(PASSTHROUGH_OPTIONS["death_link_amnesty"], "death_link_amnesty")
        real = _gen({"death_link": True, "death_link_amnesty": 4}, 3)
        slot = real.worlds[1].fill_slot_data()
        regen = _gen({}, 9, slot)
        self.assertEqual(regen.worlds[1].required_client_version, (1, 2, 12))
        self.assertEqual(regen.worlds[1].fill_slot_data()["death_link_amnesty"], 4)
        # an older DeathLink seed (no key) regenerates with amnesty 1
        old = _gen({"death_link": True}, 3).worlds[1].fill_slot_data()
        self.assertNotIn("death_link_amnesty", old)
        self.assertEqual(_gen({}, 9, old).worlds[1].required_client_version, (1, 2, 11))


if __name__ == "__main__":
    unittest.main()
