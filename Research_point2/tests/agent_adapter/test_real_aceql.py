"""Real-data compatibility check on the AceQL HTTP sample (spec 8.2).

Skipped automatically when the external data is not mounted. When present, it
generates the ``*_metric.json`` from the existing ENRE output (reusing the
legacy ``compute_metric``, no re-extraction of ENRE) and asserts the fixed
sample figures: 379 metric classes, 397 ENRE classes, 379 matched, 18
unmatched ENRE classes, 11,107 raw entities, 21,003 raw cells.
"""

import importlib.util
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from Research_point2.Agent_Adapter.pipeline import analyze_existing

from .fixtures import RP1_ROOT, frozen_param_dir

ENRE_JSON = Path(r"G:\MMI_input\Output\RQ1_Enre_out\Train\AceQL HTTP\AceQL HTTP-out.json")
PROJECT_DIR = Path(r"G:\MMI_input\RQ1_Repos\Train\AceQL HTTP")
METRIC_JSON = Path(r"G:\MMI_input\Output\RQ1_Evaluator\Train\AceQL HTTP.json")

DATA_AVAILABLE = ENRE_JSON.is_file() and PROJECT_DIR.is_dir()


def _generate_metric_json(tmp: Path) -> Path:
    eval_dir = RP1_ROOT / "Evaluator_Java"
    if str(eval_dir) not in sys.path:
        sys.path.insert(0, str(eval_dir))

    def load(name, path):
        spec = importlib.util.spec_from_file_location(name, path)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m

    ev = load("eval_run_aceql_test", eval_dir / "run.py")
    ev.ensure_tool_path()
    metric_json = tmp / "AceQL HTTP_metric.json"
    ev.compute_metric(str(PROJECT_DIR), str(ENRE_JSON), str(metric_json))
    return metric_json


@unittest.skipUnless(DATA_AVAILABLE, "外部 AceQL 数据未挂载（G:\\MMI_input）")
class TestRealAceQL(unittest.TestCase):
    def test_fixed_sample_figures(self):
        param_dir = frozen_param_dir()
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            # Prefer the already-computed metric JSON; regenerate only if absent.
            metric_json = METRIC_JSON if METRIC_JSON.is_file() else _generate_metric_json(d)
            out = d / "run"
            result = analyze_existing(
                metrics_path=metric_json,
                enre_path=ENRE_JSON,
                param_dir=param_dir,
                output_dir=out,
                project_name="AceQL HTTP",
                project_root=PROJECT_DIR,
                rp1_root=RP1_ROOT,
                run_id="aceql-fixed-sample",
            )
            self.assertIn(result.status, ("success", "success_with_warnings"))
            self.assertEqual(result.summary["metric_classes"], 379)
            self.assertEqual(result.summary["enre_class_nodes"], 397)
            self.assertEqual(result.summary["matched_classes"], 379)
            self.assertEqual(result.summary["unmatched_enre_classes"], 18)
            self.assertEqual(result.summary["unmatched_metric_classes"], 0)
            self.assertEqual(result.summary["raw_enre_entities"], 11107)
            self.assertEqual(result.summary["raw_enre_cells"], 21003)

            mmi = json.loads((out / "mmi_scores.json").read_text(encoding="utf-8"))
            self.assertEqual(len(mmi["metrics"]), 11)
            self.assertIsInstance(mmi["total_score"], float)


if __name__ == "__main__":
    unittest.main()
