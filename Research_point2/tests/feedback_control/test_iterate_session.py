"""Mock test for the P1 full session loop (bootstrap -> module2 -> evaluate -> advance)."""

import json
import tempfile
import unittest
from pathlib import Path

from Research_point2.Refactoring_Agent.feedback_control.config import load_config
from Research_point2.Refactoring_Agent.feedback_control.schemas import FeedbackResult
from Research_point2.Refactoring_Agent.feedback_control.session_controller import iterate_session


class _Recorder:
    def __init__(self):
        self.calls = []


class FakeEvaluate:
    def __init__(self, results):
        self._results = list(results)
        self.calls = []

    def __call__(self, exec_dir, adapter, locator, param_dir, eval_dir,
                 accepted_baseline=None, iteration_index=0, config=None,
                 retained_source_root=None):
        self.calls.append(iteration_index)
        r = self._results[iteration_index]
        fb_path = eval_dir / "iteration_feedback.json" if r.get("has_feedback") else None
        return FeedbackResult(
            status=r["candidate_decision"],
            candidate_decision=r["candidate_decision"],
            session_decision=r["session_decision"],
            output_dir=eval_dir,
            iteration_feedback_path=fb_path,
            summary={"task_id": r.get("task_id")},
        )


class TestIterateSession(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()

    def _run(self, results, module2_status="candidate_ready"):
        adapter, locator, module2, evaluate = _Recorder(), _Recorder(), _Recorder(), FakeEvaluate(results)

        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            session = d / "session"

            def fake_adapter(project, param, out):
                adapter.calls.append(out)
                out.mkdir(parents=True, exist_ok=True)
                return out

            def fake_locator(adapter_dir, out, **kw):
                locator.calls.append(out)
                out.mkdir(parents=True, exist_ok=True)
                return out

            def fake_module2(loc, ad, proj, out, **kw):
                module2.calls.append({"feedback_path": kw.get("feedback_path")})
                out.mkdir(parents=True, exist_ok=True)
                (out / "manifest.json").write_text(json.dumps({"status": module2_status}), encoding="utf-8")
                return out

            manifest = iterate_session(
                str(d / "project"), str(d / "params"), str(session), config=self.cfg,
                run_adapter_fn=fake_adapter, run_locator_fn=fake_locator,
                run_module2_fn=fake_module2, evaluate_fn=evaluate,
            )
        return manifest, adapter, locator, module2, evaluate

    def test_bootstrap_then_accept_then_stop_no_targets(self):
        results = [
            {"candidate_decision": "accepted", "session_decision": "continue_quality_reoptimization", "task_id": "task-1"},
            {"candidate_decision": "accepted", "session_decision": "stop_no_targets", "task_id": "task-2"},
        ]
        manifest, adapter, locator, module2, evaluate = self._run(results)
        self.assertEqual(len(adapter.calls), 1)   # bootstrap only
        self.assertEqual(len(locator.calls), 1)   # bootstrap only
        self.assertEqual(len(module2.calls), 2)
        self.assertEqual(evaluate.calls, [0, 1])
        self.assertEqual(manifest["status"], "stopped")
        self.assertEqual(manifest["iterations"], 2)

    def test_behavior_repair_threads_feedback_then_accept(self):
        results = [
            {"candidate_decision": "behavior_repair", "session_decision": "continue_behavior_repair", "task_id": "task-1", "has_feedback": True},
            {"candidate_decision": "accepted", "session_decision": "continue_quality_reoptimization", "task_id": "task-1", "has_feedback": True},
            {"candidate_decision": "accepted", "session_decision": "stop_no_targets", "task_id": "task-2"},
        ]
        manifest, adapter, locator, module2, evaluate = self._run(results)
        self.assertEqual(len(module2.calls), 3)
        # second module2 call must receive the behavior_repair feedback
        self.assertIsNotNone(module2.calls[1]["feedback_path"])

    def test_stagnation_stops_after_two_stalled_rejected(self):
        results = [
            {"candidate_decision": "stalled", "session_decision": "continue_quality_reoptimization", "task_id": "task-1"},
            {"candidate_decision": "rejected", "session_decision": "continue_quality_reoptimization", "task_id": "task-1"},
        ]
        manifest, adapter, locator, module2, evaluate = self._run(results)
        self.assertEqual(manifest["status"], "stopped")
        self.assertEqual(manifest["stagnation_count"], 2)
        self.assertEqual(manifest["iterations"], 2)

    def test_no_candidate_stagnation_stops(self):
        # module2 keeps returning no_safe_candidate -> treated as stalled -> bounded stop
        manifest, adapter, locator, module2, evaluate = self._run([], module2_status="no_safe_candidate")
        self.assertEqual(len(module2.calls), 2)
        self.assertEqual(evaluate.calls, [])  # evaluate never called
        self.assertEqual(manifest["status"], "stopped")
        self.assertEqual(manifest["stagnation_count"], 2)
        self.assertEqual(manifest["iterations"], 2)


if __name__ == "__main__":
    unittest.main()
