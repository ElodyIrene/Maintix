import unittest

from Research_point2.Refactoring_Agent.feedback_control import feedback_exporter
from Research_point2.Refactoring_Agent.feedback_control.schemas import BehaviorResult, LineageInfo, QualityComparison


def _lineage(task_id="task-1", target="class:X"):
    return LineageInfo(task_id=task_id, candidate_id="cand-1", adapter_source_fingerprint="fp-src",
                       parameter_fingerprint="fp-params", target_entity_id=target,
                       target_source_sha256="sha", baseline_source_fingerprint="fp-src")


class TestFeedbackExporter(unittest.TestCase):
    def test_behavior_repair_keeps_same_task(self):
        b = BehaviorResult(status="failed_candidate", compile={"returncode": 1}, summaries=["error: x"])
        fb = feedback_exporter.build_behavior_repair_feedback(_lineage(), b, 1, "cand-1", "/cand", "fp-src")
        self.assertEqual(fb["feedback_type"], "behavior_repair")
        self.assertEqual(fb["task_id"], "task-1")  # same task
        self.assertEqual(fb["decision"], "revise")
        self.assertIsNone(fb["quality_feedback"])

    def test_quality_reoptimization_binds_new_task(self):
        b = BehaviorResult(status="passed", compile={"returncode": 0}, tests={"returncode": 0})
        cmp = QualityComparison(total_delta=0.1, metrics=[], target_progress=[], regressions={}, dimensions=[], change_scope={"strategy": None})
        fb = feedback_exporter.build_quality_reoptimization_feedback(
            _lineage(), cmp, b, 2, "cand-1", "task-2", "class:Y", "/base", "fp-new", ["CBO"], []
        )
        self.assertEqual(fb["feedback_type"], "quality_reoptimization")
        self.assertEqual(fb["task_id"], "task-2")  # new task
        self.assertEqual(fb["target_entity_id"], "class:Y")
        self.assertIn("quality_feedback", fb)

    def test_quality_feedback_writes_real_before_after(self):
        b = BehaviorResult(status="passed", compile={"returncode": 0}, tests={"returncode": 0})
        cmp = QualityComparison(total_delta=0.1, metrics=[], target_progress=[], regressions={}, dimensions=[],
                                change_scope={"strategy": None}, total_before=5.0, total_after=5.1)
        fb = feedback_exporter.build_quality_reoptimization_feedback(
            _lineage(), cmp, b, 2, "cand-1", "task-2", "class:Y", "/base", "fp-new", ["CBO"], []
        )
        qf = fb["quality_feedback"]
        self.assertEqual(qf["mmi_total_before"], 5.0)
        self.assertEqual(qf["mmi_total_after"], 5.1)


if __name__ == "__main__":
    unittest.main()
