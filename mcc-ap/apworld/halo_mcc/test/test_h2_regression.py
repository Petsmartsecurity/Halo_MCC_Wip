"""A Halo 2 seed (H2-only or CE+H2) that does not use Halo 3 must come out exactly as before Halo 3 support (QA 8.H3.B0 M1):
same item pool, locations, logic, slot_data (every key, so Halo 3 keys exist only with h3_enabled), RNG consumption and fill.
h2_golden.json was captured from the code before the change (see h2_snapshot.py); the data package may only grow."""
import contextlib
import io
import json
import pathlib
import unittest

from .bases import MCCTestBase
from .ce_snapshot import snapshot

GOLDEN = json.loads((pathlib.Path(__file__).parent / "h2_golden.json").read_text())


class TestH2SeedsUnchanged(unittest.TestCase):
    def test_snapshots(self):
        self.assertEqual(len(GOLDEN["cases"]), 126)
        for key, case in GOLDEN["cases"].items():
            with self.subTest(case=key), contextlib.redirect_stdout(io.StringIO()):
                got = snapshot(case["options"], case["seed"])
            self.assertEqual(got, case["snap"])


class TestH2DataPackageOnlyGrows(MCCTestBase):
    def test_old_ids_and_names_unchanged(self):
        for table, now in (("items", self.world.item_name_to_id), ("locations", self.world.location_name_to_id)):
            old = GOLDEN["datapackage"][table]
            self.assertEqual({k: now.get(k) for k in old}, old, table)
