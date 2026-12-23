import json
import tempfile
import unittest
from pathlib import Path

from Research_point2.Agent_Adapter import pipeline
from Research_point2.Agent_Adapter.errors import (
    OutputError,
    ScoreError,
    UsageError,
)
from Research_point2.Agent_Adapter import validator

from .fixtures import RP1_ROOT, frozen_param_dir, write_metric_enre


class TestPipelineImport(unittest.TestCase):
    def test_end_to_end_import(self):
        param_dir = frozen_param_dir()
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            metric_path, enre_path = write_metric_enre(d)
            out = d / "run-000"
            result = pipeline.analyze_existing(
                metrics_path=metric_path,
                enre_path=enre_path,
                param_dir=param_dir,
                output_dir=out,
                project_name="FixtureProject",
                rp1_root=RP1_ROOT,
                run_id="test-1",
            )
            self.assertEqual(result.status, "success_with_warnings")
            self.assertEqual(result.exit_code, 0)
            for name in (
                "manifest.json", "diagnostics.json", "project_metrics.json",
                "mmi_scores.json", "mmi_config.snapshot.json", "entities.json",
                "dependencies.json",
            ):
                self.assertTrue((out / name).is_file(), name)
            for name in ("metric.json", "enre.json", "thresholds.csv", "weights.csv", "score_table.csv", "legacy_score.xlsx"):
                self.assertTrue((out / "raw" / name).is_file(), name)

            manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["mode"], "import")
            self.assertEqual(manifest["status"], "success_with_warnings")

            mmi = json.loads((out / "mmi_scores.json").read_text(encoding="utf-8"))
            self.assertEqual(len(mmi["metrics"]), 11)
            self.assertIsInstance(mmi["total_score"], float)

            # stats
            self.assertEqual(result.summary["metric_classes"], 4)
            self.assertEqual(result.summary["matched_classes"], 3)
            self.assertEqual(result.summary["unmatched_enre_classes"], 1)
            self.assertEqual(result.summary["unmatched_metric_classes"], 1)

            # validator: no errors on the produced bundle
            errors, _ = validator.validate_bundle(out)
            self.assertEqual(errors, [])

    def test_missing_input_exit_2(self):
        param_dir = frozen_param_dir()
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            with self.assertRaises(UsageError) as ctx:
                pipeline.analyze_existing(
                    metrics_path=d / "nope_metric.json",
                    enre_path=d / "nope_enre.json",
                    param_dir=param_dir,
                    output_dir=d / "out",
                )
            self.assertEqual(ctx.exception.exit_code, 2)

    def test_missing_params_exit_4(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            metric_path, enre_path = write_metric_enre(d)
            empty_params = d / "empty_params"
            empty_params.mkdir()
            with self.assertRaises(ScoreError) as ctx:
                pipeline.analyze_existing(
                    metrics_path=metric_path,
                    enre_path=enre_path,
                    param_dir=empty_params,
                    output_dir=d / "out",
                    project_name="FixtureProject",
                    rp1_root=RP1_ROOT,
                )
            self.assertEqual(ctx.exception.exit_code, 4)

    def test_nonempty_output_exit_6(self):
        param_dir = frozen_param_dir()
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            metric_path, enre_path = write_metric_enre(d)
            out = d / "out"
            out.mkdir()
            (out / "stale.txt").write_text("x", encoding="utf-8")
            with self.assertRaises(OutputError) as ctx:
                pipeline.analyze_existing(
                    metrics_path=metric_path,
                    enre_path=enre_path,
                    param_dir=param_dir,
                    output_dir=out,
                    project_name="FixtureProject",
                    rp1_root=RP1_ROOT,
                    force=False,
                )
            self.assertEqual(ctx.exception.exit_code, 6)

    def test_force_overwrites_owned(self):
        param_dir = frozen_param_dir()
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            metric_path, enre_path = write_metric_enre(d)
            out = d / "out"
            out.mkdir()
            (out / "manifest.json").write_text("{}", encoding="utf-8")
            result = pipeline.analyze_existing(
                metrics_path=metric_path,
                enre_path=enre_path,
                param_dir=param_dir,
                output_dir=out,
                project_name="FixtureProject",
                rp1_root=RP1_ROOT,
                force=True,
            )
            self.assertEqual(result.exit_code, 0)
            manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["mode"], "import")

    def test_source_snapshot_with_project_root(self):
        # v3.1: with --project-root, generate source_snapshot.json + entity sha256 + fingerprint
        param_dir = frozen_param_dir()
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            metric_path, enre_path = write_metric_enre(d)
            proj = d / "proj"
            for rel in ("src/main/java/com/example/Foo.java", "src/main/java/com/example/Bar.java",
                        "src/main/java/com/example/Baz.java", "src/main/java/com/example/Unmatched.java"):
                p = proj / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(f"class {rel.split('/')[-1].removesuffix('.java')} {{}}", encoding="utf-8")
            out = d / "out"
            pipeline.analyze_existing(
                metrics_path=metric_path, enre_path=enre_path, param_dir=param_dir,
                output_dir=out, project_name="FixtureProject", project_root=proj,
                rp1_root=RP1_ROOT,
            )
            # source_snapshot.json exists with source_fingerprint
            snap = json.loads((out / "source_snapshot.json").read_text(encoding="utf-8"))
            self.assertIn("source_fingerprint", snap)
            self.assertEqual(len(snap["files"]), 4)
            # entities carry sha256
            entities = json.loads((out / "entities.json").read_text(encoding="utf-8"))
            foo = [e for e in entities["entities"] if e["qualified_name"] == "com.example.Foo"][0]
            self.assertIsNotNone(foo["source"]["sha256"])
            # manifest carries source_fingerprint + automation_ready
            manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["project"]["source_fingerprint"], snap["source_fingerprint"])
            self.assertTrue(manifest["automation_ready"])


if __name__ == "__main__":
    unittest.main()
