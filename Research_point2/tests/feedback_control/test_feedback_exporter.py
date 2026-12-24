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

    def test_quality_feedback_includes_tradeoffs_and_guards(self):
        b = BehaviorResult(status="passed", compile={"returncode": 0}, tests={"returncode": 0})
        cmp = QualityComparison(
            total_delta=0.1, metrics=[], target_progress=[], regressions={"metric_ids": ["LCOM"]},
            dimensions=[], change_scope={"strategy": "x", "changed_paths": []},
            total_before=5.0, total_after=5.1,
            dimension_tradeoffs=[{"name": "coupling", "benefit": 0.01, "loss": 0.0, "net": 0.01}],
            project_tradeoff={"benefit": 0.01, "loss": 0.0, "max_metric_drop": 0.0, "qualified": True},
            target_tradeoff={"status": "unavailable", "benefit": 0.0, "loss": 0.0, "qualified": False},
            guard_checks=[{"id": "project_loss", "value": 0.0, "limit": 0.02, "scale": "normalized_contribution", "exceeded": False}],
        )
        fb = feedback_exporter.build_quality_reoptimization_feedback(
            _lineage(), cmp, b, 2, "cand-1", "task-2", "class:Y", "/base", "fp-new", ["CBO"], []
        )
        qf = fb["quality_feedback"]
        self.assertEqual(qf["acceptance_path"], "project")
        self.assertEqual(qf["dimension_tradeoffs"][0]["name"], "coupling")
        self.assertEqual(qf["guard_checks"][0]["id"], "project_loss")

    def test_reject_context_binds_same_task(self):
        b = BehaviorResult(status="passed", compile={"returncode": 0}, tests={"returncode": 0})
        cmp = QualityComparison(total_delta=-0.05, metrics=[], target_progress=[], regressions={}, dimensions=[],
                                change_scope={"strategy": None, "changed_paths": []})
        fb = feedback_exporter.build_quality_reoptimization_feedback(
            _lineage(task_id="task-1", target="class:X"), cmp, b, 3, "cand-1",
            "task-1", "class:X", "/retained", "fp-src", ["CBO"], ["避免重复无效策略"],
            origin_candidate_decision="rejected", feedback_context="after_reject",
            reason_codes=["insufficient_compensation"], retained_fingerprint="fp-src",
        )
        self.assertEqual(fb["feedback_type"], "quality_reoptimization")
        self.assertEqual(fb["task_id"], "task-1")  # same task on reject
        self.assertEqual(fb["decision"], "revise")
        self.assertEqual(fb["origin_candidate_decision"], "rejected")
        self.assertEqual(fb["feedback_context"], "after_reject")
        self.assertEqual(fb["next_baseline"]["source_fingerprint"], "fp-src")


if __name__ == "__main__":
    unittest.main()
