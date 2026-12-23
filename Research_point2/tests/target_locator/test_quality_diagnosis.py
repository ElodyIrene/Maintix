import math
import unittest

from Research_point2.Refactoring_Agent.target_locator import quality_diagnosis
from Research_point2.Refactoring_Agent.target_locator.config import load_config
from Research_point2.Refactoring_Agent.target_locator.schemas import Diagnostics

from .fixtures import make_bundle_data, make_mmi_scores, make_registry


class TestQualityDiagnosis(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.registry = make_registry()

    def test_score_10_no_loss(self):
        scores = make_mmi_scores(total_score=10.0, score_overrides={m: 10 for m in ["CF", "MHF", "AHF", "PF", "Avg_CCN", "CBO", "NOF", "NOP", "LCOM", "DAC", "MPC"]})
        bundle = make_bundle_data(mmi_scores=scores)
        doc, losses = quality_diagnosis.diagnose_quality(bundle, self.registry, self.cfg, Diagnostics())
        self.assertAlmostEqual(doc["project_summary"]["loss_total"], 0.0)
        self.assertTrue(all(abs(l) < 1e-12 for l in losses.values()))
        self.assertEqual(doc["selected_dimensions"], [])

    def test_consistency_delta(self):
        # all scores = 5 -> weighted total = 5.0 (weights sum to 1) -> delta ~ 0
        scores = make_mmi_scores(total_score=5.0)
        bundle = make_bundle_data(mmi_scores=scores)
        doc, _ = quality_diagnosis.diagnose_quality(bundle, self.registry, self.cfg, Diagnostics())
        loss_total = doc["project_summary"]["loss_total"]
        self.assertAlmostEqual(loss_total, 1.0 - 5.0 / 10.0, places=9)
        self.assertAlmostEqual(doc["project_summary"]["consistency_delta"], 0.0, places=9)

    def test_weights_sum_to_one(self):
        s = sum(e.weight for e in self.registry)
        self.assertAlmostEqual(s, 1.0, places=9)

    def test_single_metric_dimension_normalized_gap(self):
        # cohesion has only LCOM (weight 0.1083). gap = (10-s)/10.
        scores = make_mmi_scores(total_score=5.0, score_overrides={"LCOM": 3})
        bundle = make_bundle_data(mmi_scores=scores)
        doc, losses = quality_diagnosis.diagnose_quality(bundle, self.registry, self.cfg, Diagnostics())
        cohesion = [d for d in doc["dimensions"] if d["name"] == "cohesion"][0]
        self.assertAlmostEqual(cohesion["normalized_gap"], (10 - 3) / 10.0, places=9)
        self.assertAlmostEqual(cohesion["loss_contribution"], losses["LCOM"], places=9)

    def test_loss_total_zero_no_div_by_zero(self):
        scores = make_mmi_scores(total_score=10.0, score_overrides={m: 10 for m in ["CF", "MHF", "AHF", "PF", "Avg_CCN", "CBO", "NOF", "NOP", "LCOM", "DAC", "MPC"]})
        bundle = make_bundle_data(mmi_scores=scores)
        doc, _ = quality_diagnosis.diagnose_quality(bundle, self.registry, self.cfg, Diagnostics())
        for d in doc["dimensions"]:
            self.assertEqual(d["loss_share"], 0.0)

    def test_loss_bounds(self):
        scores = make_mmi_scores()
        bundle = make_bundle_data(mmi_scores=scores)
        _, losses = quality_diagnosis.diagnose_quality(bundle, self.registry, self.cfg, Diagnostics())
        for mid, e in zip([r.metric_id for r in self.registry], self.registry):
            self.assertGreaterEqual(losses[mid], 0.0)
            self.assertLessEqual(losses[mid], e.weight + 1e-9)


if __name__ == "__main__":
    unittest.main()
