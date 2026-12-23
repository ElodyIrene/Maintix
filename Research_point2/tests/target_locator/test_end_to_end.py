import json
import tempfile
import unittest
from pathlib import Path

from Research_point2.Refactoring_Agent.target_locator import locate

from .fixtures import build_synthetic_bundle


def _read(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


class TestEndToEnd(unittest.TestCase):
    def test_full_pipeline(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            bundle = build_synthetic_bundle(d)
            out = d / "locout"
            result = locate(bundle_dir=bundle, output_dir=out, force=True)
            self.assertIn(result.status, ("success", "success_with_warnings", "low_confidence", "quality_only"))
            for name in (
                "manifest.json", "quality_diagnosis.json", "class_attribution.json",
                "graph_features.json", "ranked_targets.json", "refactoring_tasks.json",
                "diagnostics.json", "locator_scale.snapshot.json",
            ):
                self.assertTrue((out / name).is_file(), name)

            manifest = _read(out / "manifest.json")
            self.assertEqual(manifest["candidate_count"], 1)
            self.assertEqual(manifest["task_count"], 1)
            self.assertIn("effective_ranking_weights", manifest)

            qd = _read(out / "quality_diagnosis.json")
            self.assertEqual(len(qd["metrics"]), 11)
            self.assertEqual(len(qd["dimensions"]), 5)

            tasks = _read(out / "refactoring_tasks.json")
            self.assertEqual(len(tasks["tasks"]), 1)
            self.assertEqual(tasks["tasks"][0]["target"]["entity_id"], "class:com.example.Bar")
            self.assertFalse(tasks["tasks"][0]["target"]["executable"])  # no project root

    def test_determinism(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            bundle = build_synthetic_bundle(d)
            o1 = d / "o1"
            o2 = d / "o2"
            locate(bundle_dir=bundle, output_dir=o1, force=True)
            locate(bundle_dir=bundle, output_dir=o2, force=True)
            for name in ("ranked_targets.json", "refactoring_tasks.json", "quality_diagnosis.json", "class_attribution.json"):
                self.assertEqual(_read(o1 / name), _read(o2 / name), name)

    def test_top_k_does_not_change_ranking(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            bundle = build_synthetic_bundle(d)
            o = d / "o"
            locate(bundle_dir=bundle, output_dir=o, force=True, top_k=5)
            ranked = _read(o / "ranked_targets.json")
            tasks = _read(o / "refactoring_tasks.json")
            self.assertEqual(len(ranked["targets"]), 1)
            self.assertEqual(len(tasks["tasks"]), 1)

    def test_ablation_q_only(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            bundle = build_synthetic_bundle(d)
            cfg = d / "ablation.yaml"
            cfg.write_text(
                "ranking:\n  quality_weight: 1.0\n  neighbor_risk_weight: 0.0\n"
                "  impact_weight: 0.0\n  modification_risk_penalty: 0.0\n",
                encoding="utf-8",
            )
            out = d / "o"
            result = locate(bundle_dir=bundle, output_dir=out, force=True, config_path=cfg)
            manifest = _read(out / "manifest.json")
            w = manifest["effective_ranking_weights"]
            # N/H/R all zeroed -> Q renormalized to 1.0
            self.assertAlmostEqual(w["Q"], 1.0)
            self.assertAlmostEqual(w["N"], 0.0)
            self.assertAlmostEqual(w["H"], 0.0)
            self.assertAlmostEqual(w["R"], 0.0)

    def test_strict_coverage_fails(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            bundle = build_synthetic_bundle(d)
            from Research_point2.Refactoring_Agent.target_locator.errors import ValidationError

            with self.assertRaises(ValidationError):
                locate(bundle_dir=bundle, output_dir=d / "o", force=True, strict=True)


if __name__ == "__main__":
    unittest.main()
