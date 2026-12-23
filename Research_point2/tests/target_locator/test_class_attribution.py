import unittest

from Research_point2.Refactoring_Agent.target_locator import class_attribution
from Research_point2.Refactoring_Agent.target_locator.config import load_config
from Research_point2.Refactoring_Agent.target_locator.schemas import Diagnostics

from .fixtures import make_bundle_data, make_entities, make_registry


class TestClassAttribution(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.registry = make_registry()
        # metric losses: give each class metric a known loss of 1.0 for easy checks
        self.losses = {"CF": 0.1, "MHF": 0.1, "AHF": 0.1, "PF": 0.1, "Avg_CCN": 0.1,
                       "CBO": 1.0, "NOF": 1.0, "NOP": 1.0, "LCOM": 1.0, "DAC": 1.0, "MPC": 1.0}

    def _entities(self, class_metrics):
        return make_entities(class_metrics)

    def test_threshold_equal_raw_not_abnormal(self):
        # CBO threshold 9.0, lower_is_better -> abnormal only if > threshold (strict)
        entities = self._entities([{"entity_id": "class:A", "metrics": {"CBO": 9.0, "NOF": 9.0, "NOP": 0.0, "LCOM": 496.0, "DAC": 8.0, "MPC": 44.0}}])
        bundle = make_bundle_data(mmi_scores=self._scores([("class:A", {"CBO": 9.0, "NOF": 9.0, "NOP": 0.0, "LCOM": 496.0, "DAC": 8.0, "MPC": 44.0})]), entities=entities)
        doc, _ = class_attribution.attribute_class_losses(bundle, self.registry, self.losses, self.cfg, Diagnostics())
        self.assertEqual(doc["classes"][0]["violations"], [])

    def test_k_abnormal_conserve_loss(self):
        # CBO: A=12 (abnormal), B=10 (abnormal), C=5 (normal) -> 2 abnormal, sum C_ci = L_CBO=1.0
        class_metrics = [
            {"entity_id": "class:A", "metrics": {"CBO": 12.0}},
            {"entity_id": "class:B", "metrics": {"CBO": 10.0}},
            {"entity_id": "class:C", "metrics": {"CBO": 5.0}},
        ]
        entities = self._entities(class_metrics)
        bundle = make_bundle_data(mmi_scores=self._scores([(c["entity_id"], c["metrics"]) for c in class_metrics]), entities=entities)
        doc, _ = class_attribution.attribute_class_losses(bundle, self.registry, self.losses, self.cfg, Diagnostics())
        cbo = [m for m in doc["metrics"] if m["metric_id"] == "CBO"][0]
        self.assertEqual(cbo["abnormal_class_count"], 2)
        self.assertAlmostEqual(cbo["attributed_loss"], 1.0, places=9)
        self.assertAlmostEqual(sum(c["q_raw"] for c in doc["classes"] if c["entity_id"] in ("class:A", "class:B")), 1.0, places=9)

    def test_severity_ordering(self):
        # CBO threshold 9.0, lower_is_better: A=20 more severe than B=10
        class_metrics = [
            {"entity_id": "class:A", "metrics": {"CBO": 20.0}},
            {"entity_id": "class:B", "metrics": {"CBO": 10.0}},
        ]
        entities = self._entities(class_metrics)
        bundle = make_bundle_data(mmi_scores=self._scores([(c["entity_id"], c["metrics"]) for c in class_metrics]), entities=entities)
        doc, _ = class_attribution.attribute_class_losses(bundle, self.registry, self.losses, self.cfg, Diagnostics())
        va = doc["classes"][0]["violations"][0]["severity"]
        vb = doc["classes"][1]["violations"][0]["severity"]
        self.assertGreaterEqual(va, vb)

    def test_no_abnormal_unattributed(self):
        # NOP threshold 0.0, higher_is_better -> abnormal if < 0; all NOP=0 -> none abnormal
        class_metrics = [{"entity_id": "class:A", "metrics": {"NOP": 0.0}}]
        entities = self._entities(class_metrics)
        bundle = make_bundle_data(mmi_scores=self._scores([(c["entity_id"], c["metrics"]) for c in class_metrics]), entities=entities)
        doc, _ = class_attribution.attribute_class_losses(bundle, self.registry, self.losses, self.cfg, Diagnostics())
        nop = [m for m in doc["metrics"] if m["metric_id"] == "NOP"][0]
        self.assertEqual(nop["abnormal_class_count"], 0)
        self.assertAlmostEqual(nop["unattributed_loss"], 1.0, places=9)
        self.assertEqual(doc["classes"][0]["q_raw"], 0.0)

    def test_missing_metric_not_abnormal(self):
        class_metrics = [{"entity_id": "class:A", "metrics": {"CBO": 5.0}}]  # NOF/LCOM/... missing
        entities = self._entities(class_metrics)
        bundle = make_bundle_data(mmi_scores=self._scores([(c["entity_id"], c["metrics"]) for c in class_metrics]), entities=entities)
        doc, _ = class_attribution.attribute_class_losses(bundle, self.registry, self.losses, self.cfg, Diagnostics())
        self.assertEqual(doc["classes"][0]["violations"], [])

    def test_project_metrics_not_attributed(self):
        class_metrics = [{"entity_id": "class:A", "metrics": {"CBO": 5.0}}]
        entities = self._entities(class_metrics)
        bundle = make_bundle_data(mmi_scores=self._scores([(c["entity_id"], c["metrics"]) for c in class_metrics]), entities=entities)
        doc, _ = class_attribution.attribute_class_losses(bundle, self.registry, self.losses, self.cfg, Diagnostics())
        metric_ids = [m["metric_id"] for m in doc["metrics"]]
        for proj in ("CF", "MHF", "AHF", "PF", "Avg_CCN"):
            self.assertNotIn(proj, metric_ids)

    def test_strict_threshold_consistency(self):
        # CBO=12 is abnormal, but mmi_scores claims abnormal_class_count=0 -> mismatch
        class_metrics = [{"entity_id": "class:A", "metrics": {"CBO": 12.0}}]
        entities = self._entities(class_metrics)
        mmi = self._scores([("class:A", {"CBO": 12.0})])
        for m in mmi["metrics"]:
            if m["metric_id"] == "CBO":
                m["abnormal_class_count"] = 0  # wrong on purpose
        bundle = make_bundle_data(mmi_scores=mmi, entities=entities)

        # strict -> error
        d1 = Diagnostics()
        self.cfg["class_attribution"]["strict_threshold_consistency"] = True
        class_attribution.attribute_class_losses(bundle, self.registry, self.losses, self.cfg, d1)
        self.assertTrue(any(e["code"] == "CLASS_DENOMINATOR_MISMATCH" for e in d1.errors))

        # non-strict -> warning only
        d2 = Diagnostics()
        self.cfg["class_attribution"]["strict_threshold_consistency"] = False
        class_attribution.attribute_class_losses(bundle, self.registry, self.losses, self.cfg, d2)
        self.assertFalse(d2.has_errors)
        self.assertTrue(any(w["code"] == "CLASS_DENOMINATOR_MISMATCH" for w in d2.warnings))

    def _scores(self, class_metrics):
        """Build mmi_scores with abnormal_class_count matching the class data."""
        from .fixtures import METRIC_SPECS, WEIGHTS

        metrics = []
        for mid, scope, dim, direction, threshold, comparator in METRIC_SPECS:
            entry = {"metric_id": mid, "scope": scope, "original_metric_value": 0.0,
                     "project_feature_value": 0.0, "score": 5, "weight": WEIGHTS[mid],
                     "weighted_score": WEIGHTS[mid] * 5, "mapping_status": "verified"}
            if scope == "class":
                # count abnormal per comparator
                abnormal = 0
                denom = len(class_metrics)
                for _, m in class_metrics:
                    v = m.get(mid)
                    if isinstance(v, (int, float)):
                        if comparator == ">" and v > threshold:
                            abnormal += 1
                        elif comparator == "<" and v < threshold:
                            abnormal += 1
                entry["threshold"] = threshold
                entry["threshold_comparator"] = comparator
                entry["abnormal_class_count"] = abnormal
                entry["class_denominator"] = denom
            metrics.append(entry)
        return {"total_score": 5.0, "parameter_fingerprint": "fp", "metrics": metrics}


if __name__ == "__main__":
    unittest.main()
