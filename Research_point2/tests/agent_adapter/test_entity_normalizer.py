import json
import tempfile
import unittest
from pathlib import Path

from Research_point2.Agent_Adapter import enre_loader, entity_normalizer, metric_loader
from Research_point2.Agent_Adapter.diagnostics import Diagnostics


class TestEntityNormalizer(unittest.TestCase):
    def _build(self, tmp):
        from .fixtures import make_metric_doc, make_enre_doc

        mp = tmp / "m.json"
        ep = tmp / "e.json"
        mp.write_text(json.dumps(make_metric_doc()), encoding="utf-8")
        ep.write_text(json.dumps(make_enre_doc()), encoding="utf-8")
        pm, _ = metric_loader.load_metric_json(mp)
        enre, _ = enre_loader.load_enre_json(ep)
        return pm, enre

    def test_match_statistics(self):
        with tempfile.TemporaryDirectory() as d:
            pm, enre = self._build(Path(d))
            doc = entity_normalizer.build_entities(pm, enre, None, Diagnostics())
            self.assertEqual(doc["statistics"]["metric_classes"], 4)
            self.assertEqual(doc["statistics"]["enre_class_nodes"], 4)
            self.assertEqual(doc["statistics"]["matched_classes"], 3)
            self.assertEqual(doc["statistics"]["unmatched_enre_classes"], 1)
            self.assertEqual(doc["statistics"]["unmatched_metric_classes"], 1)
            self.assertEqual(doc["unmatched_enre_classes"], ["com.example.Unmatched"])
            self.assertEqual(doc["unmatched_metric_classes"], ["com.example.MetricOnly"])

    def test_missing_enre_class_has_empty_metrics(self):
        with tempfile.TemporaryDirectory() as d:
            pm, enre = self._build(Path(d))
            doc = entity_normalizer.build_entities(pm, enre, None, Diagnostics())
            missing = [e for e in doc["entities"] if e["qualified_name"] == "com.example.Unmatched"][0]
            self.assertEqual(missing["metric_status"], "missing")
            self.assertEqual(missing["metrics"], {})

    def test_core_metric_values_subset(self):
        with tempfile.TemporaryDirectory() as d:
            pm, enre = self._build(Path(d))
            doc = entity_normalizer.build_entities(pm, enre, None, Diagnostics())
            foo = [e for e in doc["entities"] if e["qualified_name"] == "com.example.Foo"][0]
            self.assertEqual(set(foo["mmi_core_metric_values"].keys()), {"CBO", "NOF", "NOP", "LCOM", "DAC", "MPC"})

    def test_path_status_unverified_without_root(self):
        with tempfile.TemporaryDirectory() as d:
            pm, enre = self._build(Path(d))
            doc = entity_normalizer.build_entities(pm, enre, None, Diagnostics())
            foo = [e for e in doc["entities"] if e["qualified_name"] == "com.example.Foo"][0]
            self.assertEqual(foo["source"]["path_status"], "unverified")

    def test_path_status_verified_with_root(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "proj"
            (root / "src/main/java/com/example").mkdir(parents=True)
            (root / "src/main/java/com/example/Foo.java").write_text("class Foo {}", encoding="utf-8")
            pm, enre = self._build(Path(d))
            doc = entity_normalizer.build_entities(pm, enre, root, Diagnostics())
            foo = [e for e in doc["entities"] if e["qualified_name"] == "com.example.Foo"][0]
            self.assertEqual(foo["source"]["path_status"], "verified")

    def test_is_public_export(self):
        with tempfile.TemporaryDirectory() as d:
            pm, enre = self._build(Path(d))
            doc = entity_normalizer.build_entities(pm, enre, None, Diagnostics())
            foo = [e for e in doc["entities"] if e["qualified_name"] == "com.example.Foo"][0]
            baz = [e for e in doc["entities"] if e["qualified_name"] == "com.example.Baz"][0]
            self.assertTrue(foo["attributes"]["is_public"])
            self.assertFalse(baz["attributes"]["is_public"])
            self.assertEqual(foo["attributes"]["modifiers"], "public")


if __name__ == "__main__":
    unittest.main()
