"""A Halo 3 seed (H3-only, CE+H3, CE+H2+H3) that does not use ODST must come out exactly as before ODST support (8.ODST.A): same item
pool, locations, logic, slot_data (every key, so ODST keys exist only with odst_enabled), RNG consumption and fill.
h3_golden.json was captured from the code before the change (see h3_snapshot.py); the data package may only grow."""
import contextlib
import io
import json
import pathlib
import unittest

from .bases import MCCTestBase
from .ce_snapshot import snapshot

GOLDEN = json.loads((pathlib.Path(__file__).parent / "h3_golden.json").read_text())


class TestH3SeedsUnchanged(unittest.TestCase):
    def test_snapshots(self):
        self.assertEqual(len(GOLDEN["cases"]), 15 * 6)
        for key, case in GOLDEN["cases"].items():
            with self.subTest(case=key), contextlib.redirect_stdout(io.StringIO()):
                got = snapshot(case["options"], case["seed"])
            self.assertEqual(got, case["snap"])


class TestH3DataPackageOnlyGrows(MCCTestBase):
    def test_old_ids_and_names_unchanged(self):
        for table, now in (("items", self.world.item_name_to_id), ("locations", self.world.location_name_to_id)):
            old = GOLDEN["datapackage"][table]
            self.assertEqual({k: now.get(k) for k in old}, old, table)
