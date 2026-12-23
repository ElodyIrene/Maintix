import tempfile
import unittest
from pathlib import Path

from Research_point2.Refactoring_Agent.target_locator import loader, metric_registry
from Research_point2.Refactoring_Agent.target_locator.errors import InputError, UpstreamFailedError
from Research_point2.Refactoring_Agent.target_locator.schemas import Diagnostics

from .fixtures import build_synthetic_bundle


class TestLoaderAndRegistry(unittest.TestCase):
    def test_missing_dir(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(InputError):
                loader.load_bundle(Path(d) / "nope", Diagnostics())

    def test_failed_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            import json

            d.mkdir(parents=True, exist_ok=True)
            for name in ("manifest.json", "mmi_scores.json", "mmi_config.snapshot.json", "entities.json", "dependencies.json", "diagnostics.json"):
                (d / name).write_text("{}", encoding="utf-8")
            (d / "manifest.json").write_text(json.dumps({"status": "failed", "run_id": "x"}), encoding="utf-8")
            with self.assertRaises(UpstreamFailedError):
                loader.load_bundle(d, Diagnostics())

    def test_registry_eleven_and_dimensions(self):
        with tempfile.TemporaryDirectory() as d:
            bundle_dir = build_synthetic_bundle(Path(d))
            bundle = loader.load_bundle(bundle_dir, Diagnostics())
            registry, dim_labels = metric_registry.build_metric_registry(bundle, Diagnostics())
            self.assertEqual(len(registry), 11)
            class_entries = [e for e in registry if e.scope == "class"]
            self.assertEqual(len(class_entries), 6)
            for e in class_entries:
                self.assertIsNotNone(e.class_threshold)
                self.assertIn(e.threshold_comparator, (">", "<"))
            # all 11 have a dimension merged from metric_metadata.json
            self.assertTrue(all(e.quality_dimension is not None for e in registry))
            self.assertEqual(set(dim_labels), {"coupling", "cohesion", "inheritance", "encapsulation", "size_complexity"})
            # refactoring_advice + result_indication now populated from 重构建议.md
            self.assertTrue(all(e.refactoring_advice for e in registry))
            self.assertTrue(all(e.result_indication for e in registry))
            self.assertTrue(any("Avg_CCN" == e.metric_id and e.refactoring_advice for e in registry))
            # full B-scheme advice block attached for audit snapshot (advice field)
            self.assertTrue(all(e.advice is not None for e in registry))
            self.assertTrue(any("LCOM" == e.metric_id and e.advice.get("cases") for e in registry))


if __name__ == "__main__":
    unittest.main()
