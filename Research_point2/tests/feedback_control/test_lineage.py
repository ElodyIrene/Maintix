import tempfile
import unittest
from pathlib import Path

from Research_point2.Refactoring_Agent.feedback_control import _util, lineage
from Research_point2.Refactoring_Agent.feedback_control.errors import LineageError, ParameterMismatchError
from Research_point2.Refactoring_Agent.feedback_control.schemas import Diagnostics

from .fixtures import make_adapter_dir, make_executor_run, make_locator_dir, make_params_dir


class TestLineage(unittest.TestCase):
    def _setup(self, d, param_fp=None):
        params = make_params_dir(d)
        fp = param_fp if param_fp is not None else _util.params_fingerprint(params)
        base = make_adapter_dir(d, "base", 6.0, {}, param_fp=fp)
        loc = make_locator_dir(d, "loc", "locator-0001", "class:com.example.X",
                               [{"metric_id": "CBO", "threshold": 9.0, "threshold_comparator": ">"}], {"CBO": 10.0})
        exe = make_executor_run(d, "exec", "locator-0001", "candidate-1")
        return params, base, loc, exe

    def test_valid_lineage(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            params, base, loc, exe = self._setup(d)
            info = lineage.validate_lineage(exe, base, loc, params, Diagnostics())
            self.assertEqual(info.task_id, "locator-0001")
            self.assertEqual(info.candidate_id, "candidate-1")
            self.assertEqual(info.parameter_fingerprint, _util.params_fingerprint(params))

    def test_wrong_task_id(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            params, base, loc, exe = self._setup(d)
            # locator has a different task
            bad_loc = make_locator_dir(d, "loc2", "locator-9999", "class:com.example.Y",
                                       [{"metric_id": "CBO", "threshold": 9.0, "threshold_comparator": ">"}], {"CBO": 10.0})
            with self.assertRaises(LineageError):
                lineage.validate_lineage(exe, base, bad_loc, params, Diagnostics())

    def test_parameter_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            params, base, loc, exe = self._setup(d, param_fp="wrong-fp")
            with self.assertRaises(ParameterMismatchError):
                lineage.validate_lineage(exe, base, loc, params, Diagnostics())


if __name__ == "__main__":
    unittest.main()
