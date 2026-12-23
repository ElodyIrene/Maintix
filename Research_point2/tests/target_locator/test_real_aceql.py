"""Real-data regression: run the locator on a real AceQL adapter bundle.

Skipped when the external data is not mounted. Runs the adapter on the real
AceQL metric/ENRE JSON (frozen params), then locates targets and checks the
five-dimension diagnosis and task output are produced consistently.
"""

import json
import tempfile
import unittest
from pathlib import Path

from Research_point2.Agent_Adapter.pipeline import analyze_existing
from Research_point2.Refactoring_Agent.target_locator import locate

from Research_point2.tests.agent_adapter.fixtures import RP1_ROOT, frozen_param_dir

ENRE_JSON = Path(r"G:\MMI_input\Output\RQ1_Enre_out\Train\AceQL HTTP\AceQL HTTP-out.json")
PROJECT_DIR = Path(r"G:\MMI_input\RQ1_Repos\Train\AceQL HTTP")
METRIC_JSON = Path(r"G:\MMI_input\Output\RQ1_Evaluator\Train\AceQL HTTP.json")

DATA_AVAILABLE = ENRE_JSON.is_file() and PROJECT_DIR.is_dir() and METRIC_JSON.is_file()


@unittest.skipUnless(DATA_AVAILABLE, "外部 AceQL 数据未挂载（G:\\MMI_input）")
class TestRealAceQLLocator(unittest.TestCase):
    def test_locate_on_real_bundle(self):
        param_dir = frozen_param_dir()
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            bundle = d / "run"
            analyze_existing(
                metrics_path=METRIC_JSON, enre_path=ENRE_JSON, param_dir=param_dir,
                output_dir=bundle, project_name="AceQL HTTP", project_root=PROJECT_DIR,
                rp1_root=RP1_ROOT, run_id="aceql-locator",
            )
            out = d / "locout"
            result = locate(bundle_dir=bundle, output_dir=out, force=True, top_k=10)

            self.assertIn(result.status, ("success", "success_with_warnings", "low_confidence", "quality_only"))
            qd = json.loads((out / "quality_diagnosis.json").read_text(encoding="utf-8"))
            self.assertEqual(len(qd["metrics"]), 11)
            self.assertEqual(len(qd["dimensions"]), 5)
            self.assertIsInstance(qd["project_summary"]["mmi_score"], float)

            tasks = json.loads((out / "refactoring_tasks.json").read_text(encoding="utf-8"))
            self.assertGreater(len(tasks["tasks"]), 0)
            # real project root + verified paths -> tasks are executable
            self.assertTrue(all(t["target"]["executable"] for t in tasks["tasks"]))


if __name__ == "__main__":
    unittest.main()
