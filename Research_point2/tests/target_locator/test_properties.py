"""Lightweight property-based tests (stdlib ``random``, fixed seed).

Covers the three invariants from the design doc §11 without a Hypothesis
dependency:
1. 0 <= L_i <= w_i and L_total == 1 - S/10 (weights sum to 1).
2. class-metric loss allocation is non-negative and conserved.
3. graph normalization features stay within [0, 1].
"""

import json
import math
import random
import unittest

from Research_point2.Refactoring_Agent.target_locator import class_attribution, graph_features, quality_diagnosis
from Research_point2.Refactoring_Agent.target_locator.config import load_config
from Research_point2.Refactoring_Agent.target_locator.schemas import Diagnostics

from .fixtures import METRIC_SPECS, WEIGHTS, make_bundle_data, make_registry

SEED = 20261212
N_ITER = 40


def _mmi_scores(scores, total):
    metrics = []
    for mid, scope, dim, direction, threshold, comparator in METRIC_SPECS:
        entry = {"metric_id": mid, "scope": scope, "original_metric_value": 0.0,
                 "project_feature_value": 0.0, "score": scores[mid], "weight": WEIGHTS[mid],
                 "weighted_score": WEIGHTS[mid] * scores[mid], "mapping_status": "verified"}
        if scope == "class":
            entry["threshold"] = threshold
            entry["threshold_comparator"] = comparator
            entry["abnormal_class_count"] = 0
            entry["class_denominator"] = 0
        metrics.append(entry)
    return {"total_score": total, "parameter_fingerprint": "fp-prop", "metrics": metrics}


def _mmi_scores_with_abnormal(class_metrics):
    """Build mmi_scores whose abnormal_class_count matches the given class data."""
    metrics = []
    for mid, scope, dim, direction, threshold, comparator in METRIC_SPECS:
        entry = {"metric_id": mid, "scope": scope, "original_metric_value": 0.0,
                 "project_feature_value": 0.0, "score": 5, "weight": WEIGHTS[mid],
                 "weighted_score": WEIGHTS[mid] * 5, "mapping_status": "verified"}
        if scope == "class":
            abnormal = 0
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
            entry["class_denominator"] = len(class_metrics)
        metrics.append(entry)
    return {"total_score": 5.0, "parameter_fingerprint": "fp-prop", "metrics": metrics}


class TestProperties(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.registry = make_registry()
        self.metric_ids = [e.metric_id for e in self.registry]
        self.weights = {e.metric_id: e.weight for e in self.registry}

    def test_quality_loss_bounds_and_total(self):
        rng = random.Random(SEED)
        for _ in range(N_ITER):
            scores = {m: rng.uniform(0, 10) for m in self.metric_ids}
            total = sum(self.weights[m] * scores[m] for m in self.metric_ids)
            bundle = make_bundle_data(mmi_scores=_mmi_scores(scores, total))
            doc, losses = quality_diagnosis.diagnose_quality(bundle, self.registry, self.cfg, Diagnostics())
            for m in self.metric_ids:
                self.assertGreaterEqual(losses[m], -1e-12)
                self.assertLessEqual(losses[m], self.weights[m] + 1e-9)
            self.assertAlmostEqual(doc["project_summary"]["loss_total"], 1.0 - total / 10.0, places=6)

    def test_class_loss_conservation(self):
        rng = random.Random(SEED)
        class_metric_ids = [e.metric_id for e in self.registry if e.scope == "class"]
        for _ in range(N_ITER):
            n = rng.randint(1, 20)
            class_metrics = []
            for i in range(n):
                # random raw values near the real thresholds
                metrics = {}
                for mid in class_metric_ids:
                    entry = [e for e in self.registry if e.metric_id == mid][0]
                    tau = entry.class_threshold
                    spread = max(abs(tau) if tau else 1.0, 1.0)
                    metrics[mid] = tau + rng.uniform(-spread, 2 * spread)
                class_metrics.append((f"class:C{i}", metrics))
            entities = [
                {"entity_id": cid, "metrics": m, "source": {"path_status": "verified"}}
                for cid, m in class_metrics
            ]
            bundle = make_bundle_data(
                mmi_scores=_mmi_scores_with_abnormal(class_metrics),
                entities=entities,
            )
            losses = {m: rng.uniform(0, 1) for m in class_metric_ids}
            doc, _ = class_attribution.attribute_class_losses(
                bundle, self.registry, losses, self.cfg, Diagnostics()
            )
            total_class_q = sum(c["q_raw"] for c in doc["classes"])
            total_attributed = sum(m["attributed_loss"] for m in doc["metrics"])
            self.assertAlmostEqual(total_class_q, total_attributed, places=6)
            for m in doc["metrics"]:
                self.assertGreaterEqual(m["attributed_loss"], -1e-12)
                self.assertGreaterEqual(m["unattributed_loss"], -1e-12)
                if m["attribution_status"] == "attributed":
                    if m["abnormal_class_count"] > 0:
                        self.assertAlmostEqual(m["attributed_loss"], m["metric_loss"], places=6)
                else:
                    self.assertAlmostEqual(m["unattributed_loss"], m["metric_loss"], places=6)

    def test_graph_normalization_bounds(self):
        rng = random.Random(SEED)
        for _ in range(N_ITER):
            n = rng.randint(2, 15)
            ids = [f"class:C{i}" for i in range(n)]
            q_raw = {c: rng.uniform(0, 5) for c in ids}
            edges = []
            for _ in range(rng.randint(0, n * 3)):
                a, b = rng.choice(ids), rng.choice(ids)
                if a != b:
                    edges.append({"source": a, "target": b, "relation_type": "Call", "direction_verified": True})
            deps = {"graph_status": "complete", "nodes": ids, "edges": edges}
            entities = {c: {"entity_id": c, "metrics": {"LOC": rng.uniform(0, 1000)}, "attributes": {"external": False}} for c in ids}
            doc, _ = graph_features.compute_graph_features(ids, q_raw, entities, deps, self.cfg, Diagnostics())
            for f in doc["features"]:
                for v in f["normalized"].values():
                    self.assertGreaterEqual(v, 0.0)
                    self.assertLessEqual(v, 1.0 + 1e-9)


if __name__ == "__main__":
    unittest.main()
