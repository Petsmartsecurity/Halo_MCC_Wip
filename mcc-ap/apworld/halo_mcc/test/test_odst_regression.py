"""An ODST seed (ODST-only, CE+ODST, all four games) that does not use Reach must come out exactly as before Reach support (8.REACH.A):
same item pool, locations, logic, slot_data (every key, so Reach keys exist only with reach_enabled), RNG consumption and fill.
odst_golden.json was captured from the code before the change (see odst_snapshot.py); the data package may only grow."""
import contextlib
import io
import json
import pathlib
import unittest

from .bases import MCCTestBase
from .ce_snapshot import snapshot

GOLDEN = json.loads((pathlib.Path(__file__).parent / "odst_golden.json").read_text())


class TestOdstSeedsUnchanged(unittest.TestCase):
    def test_snapshots(self):
        self.assertEqual(len(GOLDEN["cases"]), 14 * 3)
        for key, case in GOLDEN["cases"].items():
            with self.subTest(case=key), contextlib.redirect_stdout(io.StringIO()):
                got = snapshot(case["options"], case["seed"])
            self.assertEqual(got, case["snap"])


class TestOdstDataPackageOnlyGrows(MCCTestBase):
    def test_old_ids_and_names_unchanged(self):
        for table, now in (("items", self.world.item_name_to_id), ("locations", self.world.location_name_to_id)):
            old = GOLDEN["datapackage"][table]
            self.assertEqual({k: now.get(k) for k in old}, old, table)
