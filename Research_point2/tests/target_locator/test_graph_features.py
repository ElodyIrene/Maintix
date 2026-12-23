import unittest

from Research_point2.Refactoring_Agent.target_locator import graph_features
from Research_point2.Refactoring_Agent.target_locator.config import load_config
from Research_point2.Refactoring_Agent.target_locator.schemas import Diagnostics


def _entity(eid, loc=100):
    return {eid: {"entity_id": eid, "metrics": {"LOC": loc}, "source": {"path_status": "verified"}, "attributes": {"external": False}}}


class TestGraphFeatures(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()

    def test_in_dependents_direction(self):
        # A->B means A uses B, so B gains an in-dependent (A).
        deps = {
            "graph_status": "complete",
            "edge_direction": "source_class_uses_or_refers_to_target_class",
            "nodes": ["class:A", "class:B"],
            "edges": [{"source": "class:A", "target": "class:B", "relation_type": "Call", "direction_verified": True}],
        }
        q_raw = {"class:A": 1.0, "class:B": 1.0}
        entities = {"class:A": _entity("class:A")["class:A"], "class:B": _entity("class:B")["class:B"]}
        doc, avail = graph_features.compute_graph_features(["class:A", "class:B"], q_raw, entities, deps, self.cfg, Diagnostics())
        by_id = {f["entity_id"]: f for f in doc["features"]}
        self.assertIn("class:A", by_id["class:B"]["in_dependents"])
        self.assertNotIn("class:B", by_id["class:A"]["in_dependents"])
        self.assertEqual(avail["N"], "available")

    def test_duplicate_edges_dedup(self):
        deps = {
            "graph_status": "complete",
            "nodes": ["class:A", "class:B"],
            "edges": [
                {"source": "class:A", "target": "class:B", "relation_type": "Call", "direction_verified": True},
                {"source": "class:A", "target": "class:B", "relation_type": "Import", "direction_verified": True},
            ],
        }
        q_raw = {"class:A": 1.0, "class:B": 1.0}
        entities = {"class:A": _entity("class:A")["class:A"], "class:B": _entity("class:B")["class:B"]}
        doc, _ = graph_features.compute_graph_features(["class:A", "class:B"], q_raw, entities, deps, self.cfg, Diagnostics())
        by_id = {f["entity_id"]: f for f in doc["features"]}
        self.assertEqual(by_id["class:A"]["neighbors"], ["class:B"])
        self.assertEqual(by_id["class:B"]["neighbors"], ["class:A"])

    def test_self_loop_removed(self):
        deps = {
            "graph_status": "complete",
            "nodes": ["class:A"],
            "edges": [{"source": "class:A", "target": "class:A", "relation_type": "Call", "direction_verified": True}],
        }
        q_raw = {"class:A": 1.0}
        entities = {"class:A": _entity("class:A")["class:A"]}
        doc, _ = graph_features.compute_graph_features(["class:A"], q_raw, entities, deps, self.cfg, Diagnostics())
        self.assertEqual(doc["features"][0]["neighbors"], [])

    def test_normalization_bounds(self):
        deps = {
            "graph_status": "complete",
            "nodes": ["class:A", "class:B", "class:C"],
            "edges": [{"source": "class:A", "target": "class:B", "relation_type": "Call", "direction_verified": True}],
        }
        q_raw = {"class:A": 3.0, "class:B": 1.0, "class:C": 2.0}
        entities = {k: v for k, v in [
            ("class:A", _entity("class:A")["class:A"]),
            ("class:B", _entity("class:B")["class:B"]),
            ("class:C", _entity("class:C")["class:C"]),
        ]}
        doc, _ = graph_features.compute_graph_features(["class:A", "class:B", "class:C"], q_raw, entities, deps, self.cfg, Diagnostics())
        for f in doc["features"]:
            for v in f["normalized"].values():
                self.assertGreaterEqual(v, 0.0)
                self.assertLessEqual(v, 1.0 + 1e-9)

    def test_risk_degrades_to_loc_only(self):
        # no is_public/modifiers in entities -> R uses LOC only (renormalized)
        deps = {"graph_status": "complete", "nodes": ["class:A"], "edges": []}
        q_raw = {"class:A": 1.0}
        entities = {"class:A": _entity("class:A", loc=100)["class:A"]}
        doc, avail = graph_features.compute_graph_features(["class:A"], q_raw, entities, deps, self.cfg, Diagnostics())
        self.assertEqual(avail["R"], "loc_only")
        self.assertIsNone(doc["features"][0]["risk_proxy"]["is_public"])

    def test_graph_unavailable(self):
        q_raw = {"class:A": 1.0}
        entities = {"class:A": _entity("class:A")["class:A"]}
        doc, avail = graph_features.compute_graph_features(["class:A"], q_raw, entities, {}, self.cfg, Diagnostics())
        self.assertEqual(avail["N"], "unavailable")
        self.assertEqual(avail["H"], "unavailable")


if __name__ == "__main__":
    unittest.main()
