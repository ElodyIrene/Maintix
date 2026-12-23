import json
import tempfile
import unittest
from pathlib import Path

from Research_point2.Agent_Adapter import legacy_bridge, score_exporter
from Research_point2.Agent_Adapter.diagnostics import Diagnostics

from .fixtures import RP1_ROOT, frozen_param_dir, make_metric_doc


class TestScoreExporter(unittest.TestCase):
    def _extract(self, metric_path, param_dir):
        diag = Diagnostics()
        extracted = legacy_bridge.extract_scores(RP1_ROOT, param_dir, metric_path, diag)
        constants = legacy_bridge.get_mmi_constants(RP1_ROOT)
        return extracted, constants, diag

    def test_eleven_metrics_and_total(self):
        param_dir = frozen_param_dir()
        with tempfile.TemporaryDirectory() as d:
            mp = Path(d) / "m_metric.json"
            mp.write_text(json.dumps(make_metric_doc()), encoding="utf-8")
            extracted, constants, diag = self._extract(mp, param_dir)
            mmi = score_exporter.build_mmi_scores(extracted, constants, mp, "fakefp", diag)
            self.assertEqual(len(mmi["metrics"]), 11)
            self.assertIsInstance(mmi["total_score"], float)
            # total == sum(score * weight)
            s = sum(m["weighted_score"] for m in mmi["metrics"])
            self.assertAlmostEqual(mmi["total_score"], s, places=9)
            self.assertEqual(mmi["score_engine"], "legacy_MMI_score")

    def test_class_stats_match_legacy_ratio(self):
        param_dir = frozen_param_dir()
        with tempfile.TemporaryDirectory() as d:
            mp = Path(d) / "m_metric.json"
            mp.write_text(json.dumps(make_metric_doc()), encoding="utf-8")
            extracted, constants, diag = self._extract(mp, param_dir)
            mmi = score_exporter.build_mmi_scores(extracted, constants, mp, "fakefp", diag)
            for m in mmi["metrics"]:
                if m["scope"] == "class":
                    denom = m["class_denominator"]
                    abnormal = m["abnormal_class_count"]
                    self.assertEqual(denom, 4)
                    self.assertAlmostEqual(round(abnormal / denom, 4), m["original_metric_value"], places=6)
            # no ratio mismatch warnings
            self.assertFalse(any(w["code"] == "CLASS_RATIO_MISMATCH" for w in diag.warnings))

    def test_verify_against_excel(self):
        param_dir = frozen_param_dir()
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            # organize work dir for legacy score
            work = d / "work" / "FixtureProject"
            work.mkdir(parents=True)
            mp = work / "FixtureProject_metric.json"
            mp.write_text(json.dumps(make_metric_doc()), encoding="utf-8")
            (work / "FixtureProject_enre.json").write_text("{}", encoding="utf-8")
            score_out = d / "score_out"
            run = legacy_bridge.run_legacy_score(RP1_ROOT, d / "work", score_out, param_dir, Diagnostics())
            self.assertEqual(run.returncode, 0)
            xlsx = score_out / "FixtureProject" / "FixtureProject_MMI.xlsx"
            self.assertTrue(xlsx.is_file())
            extracted, constants, diag = self._extract(mp, param_dir)
            mmi = score_exporter.build_mmi_scores(extracted, constants, mp, "fp", diag)
            ok, diffs = score_exporter.verify_against_excel(xlsx, mmi, "FixtureProject")
            self.assertTrue(ok, f"diffs: {diffs}")


if __name__ == "__main__":
    unittest.main()
