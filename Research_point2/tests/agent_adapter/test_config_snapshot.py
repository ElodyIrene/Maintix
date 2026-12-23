import shutil
import tempfile
import unittest
from pathlib import Path

from Research_point2.Agent_Adapter import config_snapshot, legacy_bridge
from Research_point2.Agent_Adapter.diagnostics import Diagnostics

from .fixtures import RP1_ROOT, frozen_param_dir


class TestConfigSnapshot(unittest.TestCase):
    def _constants(self):
        return legacy_bridge.get_mmi_constants(RP1_ROOT)

    def test_snapshot_and_fingerprint(self):
        param_dir = frozen_param_dir()
        with tempfile.TemporaryDirectory() as d:
            raw = Path(d) / "raw"
            snap = config_snapshot.snapshot_params(param_dir, raw, self._constants(), Diagnostics())
            self.assertEqual(len(snap["core_metrics"]), 11)
            self.assertTrue(all(f["sha256"] for f in snap["files"]))
            self.assertTrue(snap["parameter_fingerprint"])
            for f in ("thresholds.csv", "weights.csv", "score_table.csv"):
                self.assertTrue((raw / f).is_file())

    def test_fingerprint_changes_when_csv_changes(self):
        param_dir = frozen_param_dir()
        with tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
            snap1 = config_snapshot.snapshot_params(param_dir, Path(d1), self._constants(), Diagnostics())
            # modify one byte of the copied weights.csv
            weights = param_dir / "weights.csv"
            content = weights.read_bytes()
            altered = param_dir / "weights_altered"
            altered.write_bytes(content + b"\n")
            shutil.copyfile(altered, param_dir / "weights.csv")
            snap2 = config_snapshot.snapshot_params(param_dir, Path(d2), self._constants(), Diagnostics())
            self.assertNotEqual(snap1["parameter_fingerprint"], snap2["parameter_fingerprint"])

    def test_missing_csv(self):
        with tempfile.TemporaryDirectory() as d:
            param_dir = Path(d)
            snap = config_snapshot.snapshot_params(param_dir, Path(d) / "raw", self._constants(), Diagnostics())
            self.assertEqual(snap["files"], [])
            self.assertEqual(snap["core_metrics"], [])

    def test_scope_and_direction(self):
        param_dir = frozen_param_dir()
        with tempfile.TemporaryDirectory() as d:
            snap = config_snapshot.snapshot_params(param_dir, Path(d), self._constants(), Diagnostics())
            by_id = {m["metric_id"]: m for m in snap["core_metrics"]}
            self.assertEqual(by_id["CF"]["scope"], "project")
            self.assertEqual(by_id["CBO"]["scope"], "class")
            self.assertEqual(by_id["MHF"]["direction"], "higher_is_better")
            self.assertEqual(by_id["CBO"]["direction"], "lower_is_better")


if __name__ == "__main__":
    unittest.main()
