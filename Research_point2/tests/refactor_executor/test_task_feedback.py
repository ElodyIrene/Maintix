import json
import tempfile
import unittest
from pathlib import Path

from Research_point2.Refactoring_Agent.refactor_executor import _util, feedback_loader, task_loader
from Research_point2.Refactoring_Agent.refactor_executor.errors import FeedbackMismatchError, UpstreamError
from Research_point2.Refactoring_Agent.refactor_executor.schemas import Diagnostics

from .fixtures import SERVICE_REL, create_java_project, create_locator_dir


class TestTaskFeedback(unittest.TestCase):
    def test_load_task(self):
        with tempfile.TemporaryDirectory() as d:
            loc = create_locator_dir(Path(d))
            task = task_loader.load_task(loc, None, False, Diagnostics())
            self.assertEqual(task.task_id, "locator-0001")
            self.assertEqual(task.qualified_name, "com.example.Service")
            self.assertEqual(task.relative_file, SERVICE_REL)

    def test_no_eligible_targets(self):
        with tempfile.TemporaryDirectory() as d:
            loc = create_locator_dir(Path(d), status="no_eligible_targets")
            with self.assertRaises(UpstreamError):
                task_loader.load_task(loc, None, False, Diagnostics())

    def test_low_confidence_blocked(self):
        with tempfile.TemporaryDirectory() as d:
            loc = create_locator_dir(Path(d), status="low_confidence")
            with self.assertRaises(UpstreamError):
                task_loader.load_task(loc, None, False, Diagnostics())
            # allow flag passes
            task = task_loader.load_task(loc, None, True, Diagnostics())
            self.assertEqual(task.task_id, "locator-0001")

    def test_feedback_mismatch_task(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            proj = create_java_project(d)
            loc = create_locator_dir(d)
            task = task_loader.load_task(loc, None, False, Diagnostics())
            fb = d / "fb.json"
            fb.write_text(json.dumps({"task_id": "other", "target_entity_id": "class:com.example.Service",
                                      "decision": "revise"}), encoding="utf-8")
            with self.assertRaises(FeedbackMismatchError):
                feedback_loader.load_feedback(fb, task, proj, Diagnostics())

    def test_feedback_fingerprint_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            proj = create_java_project(d)
            loc = create_locator_dir(d)
            task = task_loader.load_task(loc, None, False, Diagnostics())
            fb = d / "fb.json"
            fb.write_text(json.dumps({"task_id": "locator-0001", "target_entity_id": "class:com.example.Service",
                                      "decision": "revise",
                                      "next_baseline": {"source_fingerprint": "deadbeef"}}), encoding="utf-8")
            with self.assertRaises(FeedbackMismatchError):
                feedback_loader.load_feedback(fb, task, proj, Diagnostics())

    def test_feedback_valid(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            proj = create_java_project(d)
            loc = create_locator_dir(d)
            task = task_loader.load_task(loc, None, False, Diagnostics())
            fp = _util.source_tree_fingerprint(proj)
            fb = d / "fb.json"
            fb.write_text(json.dumps({"task_id": "locator-0001", "target_entity_id": "class:com.example.Service",
                                      "decision": "revise", "next_baseline": {"source_fingerprint": fp}}), encoding="utf-8")
            out = feedback_loader.load_feedback(fb, task, proj, Diagnostics())
            self.assertEqual(out["decision"], "revise")

    def test_feedback_type_invalid(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            proj = create_java_project(d)
            loc = create_locator_dir(d)
            task = task_loader.load_task(loc, None, False, Diagnostics())
            fp = _util.source_tree_fingerprint(proj)
            fb = d / "fb.json"
            fb.write_text(json.dumps({"task_id": "locator-0001", "target_entity_id": "class:com.example.Service",
                                      "decision": "revise", "feedback_type": "bogus",
                                      "next_baseline": {"source_fingerprint": fp}}), encoding="utf-8")
            with self.assertRaises(FeedbackMismatchError):
                feedback_loader.load_feedback(fb, task, proj, Diagnostics())


if __name__ == "__main__":
    unittest.main()
