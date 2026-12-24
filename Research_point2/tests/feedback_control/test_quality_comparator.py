import json
import tempfile
import unittest
from pathlib import Path

from Research_point2.Refactoring_Agent.feedback_control import quality_comparator
from Research_point2.Refactoring_Agent.feedback_control.schemas import Diagnostics

from .fixtures import make_adapter_dir, make_executor_run, make_locator_dir

TASK = {
    "task_id": "locator-0001", "rank": 1,
    "target": {"entity_id": "class:com.example.X", "qualified_name": "com.example.X",
               "relative_file": "src/main/java/com/example/X.java", "source_sha256": "sha", "executable": True},
    "metric_evidence": [{"metric_id": "CBO", "threshold": 9.0, "threshold_comparator": ">", "raw_value": 18.0}],
}


class TestQualityComparator(unittest.TestCase):
    def _run(self, base_scores, cand_scores, base_cbo, cand_cbo):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            base = make_adapter_dir(d, "base", 6.0, base_scores, {"class:com.example.X": {"CBO": base_cbo, "LCOM": 100}})
            cand = make_adapter_dir(d, "cand", 6.0 + (sum(cand_scores[k] for k in cand_scores) * 0.001), cand_scores,
                                    {"class:com.example.X": {"CBO": cand_cbo, "LCOM": 100}})
            loc = make_locator_dir(d, "loc", "locator-0001", "class:com.example.X", TASK["metric_evidence"], {"CBO": 10.0})
            exe = make_executor_run(d, "exec", "locator-0001", "candidate-1")
            return quality_comparator.compare_quality(base, cand, loc, TASK, exe, Diagnostics())

    def test_total_delta_positive(self):
        c = self._run({"CBO": 5, "LCOM": 5}, {"CBO": 6, "LCOM": 5}, 18.0, 15.0)
        self.assertGreater(c.total_delta, 0)

    def test_target_progress(self):
        c = self._run({"CBO": 5, "LCOM": 5}, {"CBO": 5, "LCOM": 5}, 18.0, 15.0)
        # CBO: e_before=(18-9)/10=0.9, e_after=(15-9)/10=0.6 -> progress 0.3
        self.assertEqual(len(c.target_progress), 1)
        self.assertAlmostEqual(c.target_progress[0]["progress"], 0.3, places=6)
        self.assertAlmostEqual(c.target_progress[0]["excess_before"], 0.9, places=6)
        # bounded progress = (0.9-0.6)/max(1,0.9,0.6) = 0.3
        self.assertAlmostEqual(c.target_progress[0]["bounded_progress"], 0.3, places=6)

    def test_tradeoff_fields_populated(self):
        c = self._run({"CBO": 5, "LCOM": 5}, {"CBO": 6, "LCOM": 5}, 18.0, 15.0)
        self.assertGreaterEqual(c.project_tradeoff["benefit"], 0)
        self.assertGreaterEqual(c.project_tradeoff["loss"], 0)
        self.assertGreaterEqual(c.project_tradeoff["max_metric_drop"], 0)
        self.assertIn(c.target_tradeoff["status"], ("available", "unavailable"))
        self.assertTrue(c.dimension_tradeoffs, "dimension tradeoffs should be non-empty")

    def test_bounded_progress_and_reversal(self):
        # CBO worsens 18 -> 25 -> bounded negative, target_tradeoff.reversed True
        c = self._run({"CBO": 5, "LCOM": 5}, {"CBO": 5, "LCOM": 5}, 18.0, 25.0)
        self.assertLess(c.target_progress[0]["bounded_progress"], 0)
        self.assertTrue(c.target_tradeoff["reversed"])

    def test_total_before_after_populated(self):
        c = self._run({"CBO": 5, "LCOM": 5}, {"CBO": 6, "LCOM": 5}, 18.0, 15.0)
        self.assertIsNotNone(c.total_before)
        self.assertIsNotNone(c.total_after)
        self.assertAlmostEqual(c.total_after - c.total_before, c.total_delta, places=6)

    def test_target_reversed(self):
        c = self._run({"CBO": 5, "LCOM": 5}, {"CBO": 5, "LCOM": 5}, 18.0, 25.0)
        self.assertLess(c.target_progress[0]["progress"], 0)

    def test_non_target_regression(self):
        # CBO improves (target), LCOM drops (non-target regression)
        base = {"CBO": 5, "LCOM": 8, "NOF": 5, "NOP": 5, "DAC": 5, "MPC": 5}
        cand = {"CBO": 6, "LCOM": 2, "NOF": 5, "NOP": 5, "DAC": 5, "MPC": 5}
        c = self._run(base, cand, 18.0, 15.0)
        self.assertIn("LCOM", c.regressions["metric_ids"])
        self.assertGreater(c.regressions["weighted_regression"], 0)


if __name__ == "__main__":
    unittest.main()
