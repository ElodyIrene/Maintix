import json
import tempfile
import unittest
from pathlib import Path

from Research_point2.Refactoring_Agent.target_locator import class_attribution
from Research_point2.Refactoring_Agent.target_locator.config import load_config
from Research_point2.Refactoring_Agent.target_locator.schemas import Diagnostics

from .fixtures import make_bundle_data, make_registry


def _training_metric_docs():
    """A few metric JSONs with varied CBO/NOF values so P90-P10 is non-trivial."""
    docs = []
    for base in (0, 20, 40):
        classes = {
            f"p.C{base + i}": {"CBO": float(base + i), "NOF": float(base + i * 2),
                               "NOP": 0.0, "LCOM": float(base + i * 3), "DAC": float(base + i), "MPC": float(base + i * 5)}
            for i in range(10)
        }
        docs.append({"LOC": 100, "modules": {"p": {"DSC": 10, "classes": classes}}})
    return docs


class TestScale(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.registry = make_registry()
        self.losses = {m: 1.0 for m in ["CBO", "NOF", "NOP", "LCOM", "DAC", "MPC"]}

    def test_load_scale_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "locator_scale.snapshot.json"
            p.write_text(json.dumps({"scales": {"CBO": {"scale": 123.0, "source": "x"}}}), encoding="utf-8")
            scales = class_attribution.load_scale_snapshot(p)
            self.assertEqual(scales, {"CBO": 123.0})

    def test_frozen_scales_win(self):
        entities = [
            {"entity_id": "class:A", "metrics": {"CBO": 12.0}},
            {"entity_id": "class:B", "metrics": {"CBO": 5.0}},
        ]
        bundle = make_bundle_data(mmi_scores=self._scores([("class:A", {"CBO": 12.0}), ("class:B", {"CBO": 5.0})]), entities=entities)
        doc, _ = class_attribution.attribute_class_losses(
            bundle, self.registry, self.losses, self.cfg, Diagnostics(),
            frozen_scales={"CBO": 123.0, "NOF": 1.0, "NOP": 1.0, "LCOM": 1.0, "DAC": 1.0, "MPC": 1.0},
        )
        cbo = [m for m in doc["metrics"] if m["metric_id"] == "CBO"][0]
        self.assertEqual(cbo["scale"], 123.0)
        self.assertEqual(cbo["scale_source"], "frozen_snapshot")

    def test_training_distribution(self):
        with tempfile.TemporaryDirectory() as d:
            td = Path(d)
            for i, doc in enumerate(_training_metric_docs()):
                (td / f"p{i}_metric.json").write_text(json.dumps(doc), encoding="utf-8")
            scales = class_attribution.load_training_distribution(td, ["CBO", "NOF", "NOP", "LCOM", "DAC", "MPC"], Diagnostics())
            self.assertIn("CBO", scales)
            self.assertGreater(scales["CBO"], 0.0)

    def test_training_scale_used(self):
        with tempfile.TemporaryDirectory() as d:
            td = Path(d)
            for i, doc in enumerate(_training_metric_docs()):
                (td / f"p{i}_metric.json").write_text(json.dumps(doc), encoding="utf-8")
            self.cfg["class_attribution"]["excess_scale_source"] = "training_distribution"
            self.cfg["class_attribution"]["training_metric_dir"] = str(td)
            training = class_attribution.load_training_distribution(td, ["CBO", "NOF", "NOP", "LCOM", "DAC", "MPC"], Diagnostics())

            entities = [
                {"entity_id": "class:A", "metrics": {"CBO": 12.0}},
                {"entity_id": "class:B", "metrics": {"CBO": 5.0}},
            ]
            bundle = make_bundle_data(mmi_scores=self._scores([("class:A", {"CBO": 12.0}), ("class:B", {"CBO": 5.0})]), entities=entities)
            doc, _ = class_attribution.attribute_class_losses(
                bundle, self.registry, self.losses, self.cfg, Diagnostics(),
                training_scales=training,
            )
            cbo = [m for m in doc["metrics"] if m["metric_id"] == "CBO"][0]
            self.assertEqual(cbo["scale_source"], "training_distribution_p90_p10")
            self.assertEqual(cbo["scale"], training["CBO"])

    def _scores(self, class_metrics):
        from .fixtures import METRIC_SPECS, WEIGHTS

        metrics = []
        for mid, scope, dim, direction, threshold, comparator in METRIC_SPECS:
            entry = {"metric_id": mid, "scope": scope, "original_metric_value": 0.0,
                     "project_feature_value": 0.0, "score": 5, "weight": WEIGHTS[mid],
                     "weighted_score": WEIGHTS[mid] * 5, "mapping_status": "verified"}
            if scope == "class":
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
