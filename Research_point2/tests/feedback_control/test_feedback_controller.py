"""Re-location helper (issue #1): read the new Top-1 task after re-running Locator."""

import json
import tempfile
import unittest
from pathlib import Path

from Research_point2.Refactoring_Agent.feedback_control.feedback_controller import _read_relocated_task


class TestReadRelocatedTask(unittest.TestCase):
    def _write(self, d: Path, tasks) -> None:
        (d / "refactoring_tasks.json").write_text(json.dumps({"tasks": tasks}), encoding="utf-8")

    def test_ok(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            self._write(d, [{"task_id": "locator-0002", "target": {"entity_id": "class:Y"}}])
            r = _read_relocated_task(d)
            self.assertEqual(r["status"], "ok")
            self.assertEqual(r["task_id"], "locator-0002")
            self.assertEqual(r["target_entity_id"], "class:Y")

    def test_no_eligible_targets(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            self._write(d, [])
            r = _read_relocated_task(d)
            self.assertEqual(r["status"], "no_eligible_targets")
            self.assertIsNone(r["task_id"])
            self.assertIsNone(r["target_entity_id"])


if __name__ == "__main__":
    unittest.main()
