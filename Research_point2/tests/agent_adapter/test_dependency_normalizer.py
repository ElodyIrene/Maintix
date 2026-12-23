import json
import tempfile
import unittest
from pathlib import Path

from Research_point2.Agent_Adapter import dependency_normalizer, enre_loader, entity_normalizer, metric_loader
from Research_point2.Agent_Adapter.diagnostics import Diagnostics


class TestDependencyNormalizer(unittest.TestCase):
    def _build(self, tmp):
        from .fixtures import make_metric_doc, make_enre_doc

        mp = tmp / "m.json"
        ep = tmp / "e.json"
        mp.write_text(json.dumps(make_metric_doc()), encoding="utf-8")
        ep.write_text(json.dumps(make_enre_doc()), encoding="utf-8")
        pm, _ = metric_loader.load_metric_json(mp)
        enre, _ = enre_loader.load_enre_json(ep)
        entities = entity_normalizer.build_entities(pm, enre, None, Diagnostics())
        class_ids = {e["entity_id"] for e in entities["entities"]}
        id_map = {e["enre_id"]: e["entity_id"] for e in entities["entities"] if isinstance(e["enre_id"], int)}
        return enre, class_ids, id_map

    def test_edges_and_exclusions(self):
        with tempfile.TemporaryDirectory() as d:
            enre, class_ids, id_map = self._build(Path(d))
            doc = dependency_normalizer.build_dependencies(enre, class_ids, id_map, Diagnostics())
            edges = {(e["source"], e["target"], e["relation_type"]) for e in doc["edges"]}
            self.assertIn(("class:com.example.Foo", "class:com.example.Bar", "Call"), edges)
            self.assertIn(("class:com.example.Foo", "class:com.example.Bar", "Import"), edges)
            self.assertIn(("class:com.example.Bar", "class:com.example.Baz", "Inherit"), edges)
            self.assertEqual(len(doc["edges"]), 3)
            excluded = {r["relation_type"] for r in doc["excluded_relationships"]}
            self.assertIn("Contain", excluded)
            self.assertIn("Define", excluded)
            self.assertIn("UseVar", excluded)

    def test_evidence_traceable(self):
        with tempfile.TemporaryDirectory() as d:
            enre, class_ids, id_map = self._build(Path(d))
            doc = dependency_normalizer.build_dependencies(enre, class_ids, id_map, Diagnostics())
            call_edge = [e for e in doc["edges"] if e["relation_type"] == "Call"][0]
            self.assertEqual(call_edge["evidence"][0]["original_relation"], "Call")
            self.assertIsInstance(call_edge["evidence"][0]["raw_cell_index"], int)

    def test_edge_endpoints_exist_in_nodes(self):
        with tempfile.TemporaryDirectory() as d:
            enre, class_ids, id_map = self._build(Path(d))
            doc = dependency_normalizer.build_dependencies(enre, class_ids, id_map, Diagnostics())
            nodes = set(doc["nodes"])
            for e in doc["edges"]:
                self.assertIn(e["source"], nodes)
                self.assertIn(e["target"], nodes)

    def test_self_loop_dropped(self):
        doc = {
            "variables": [
                {"id": 0, "qualifiedName": "com.a", "category": "Package", "parentId": None},
                {"id": 1, "qualifiedName": "A", "category": "Class", "parentId": 0},
                {"id": 2, "qualifiedName": "A.m1", "category": "Method", "parentId": 1},
                {"id": 3, "qualifiedName": "A.m2", "category": "Method", "parentId": 1},
            ],
            "cells": [
                {"src": 2, "dest": 3, "values": {"Call": {}}},
            ],
        }
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "e.json"
            p.write_text(json.dumps(doc), encoding="utf-8")
            enre, _ = enre_loader.load_enre_json(p)
            class_ids = {"class:A"}
            id_map = {1: "class:A"}
            out = dependency_normalizer.build_dependencies(enre, class_ids, id_map, Diagnostics())
            self.assertEqual(out["edges"], [])
            self.assertEqual(out["statistics"]["self_loop_dropped"], 1)


if __name__ == "__main__":
    unittest.main()
