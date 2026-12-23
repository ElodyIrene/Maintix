import json
import math
import tempfile
import unittest
from pathlib import Path

from Research_point2.Agent_Adapter import metric_loader


def _write(data, tmp):
    p = tmp / "m.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    return p


class TestMetricLoader(unittest.TestCase):
    def test_normal_parse(self):
        from .fixtures import make_metric_doc

        with tempfile.TemporaryDirectory() as d:
            p = _write(make_metric_doc(), Path(d))
            pm, diag = metric_loader.load_metric_json(p)
            self.assertEqual(len(pm.classes), 4)
            self.assertEqual(pm.metrics["LOC"], 200)
            self.assertFalse(diag.has_errors)

    def test_methods_not_flattened(self):
        from .fixtures import make_metric_doc

        with tempfile.TemporaryDirectory() as d:
            p = _write(make_metric_doc(), Path(d))
            pm, _ = metric_loader.load_metric_json(p)
            foo = pm.class_by_fqn()["com.example.Foo"]
            self.assertNotIn("methods", foo.metrics)
            self.assertNotIn("run", foo.metrics)

    def test_missing_modules(self):
        with tempfile.TemporaryDirectory() as d:
            p = _write({"LOC": 10}, Path(d))
            pm, diag = metric_loader.load_metric_json(p)
            self.assertTrue(diag.has_errors)
            self.assertTrue(any(e["code"] == "BAD_MODULES" for e in diag.errors))

    def test_empty_modules_warning(self):
        with tempfile.TemporaryDirectory() as d:
            p = _write({"LOC": 10, "modules": {}}, Path(d))
            _, diag = metric_loader.load_metric_json(p)
            self.assertTrue(any(w["code"] == "EMPTY_MODULES" for w in diag.warnings))

    def test_bad_json(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "m.json"
            p.write_text("{ not json", encoding="utf-8")
            with self.assertRaises(json.JSONDecodeError):
                metric_loader.load_metric_json(p)

    def test_duplicate_fqn_warning(self):
        doc = {
            "LOC": 1,
            "modules": {
                "p": {"classes": {"a.C": {"LOC": 1}}},
                "q": {"classes": {"a.C": {"LOC": 2}}},
            },
        }
        with tempfile.TemporaryDirectory() as d:
            p = _write(doc, Path(d))
            _, diag = metric_loader.load_metric_json(p)
            self.assertTrue(any(w["code"] == "DUPLICATE_FQN" for w in diag.warnings))

    def test_suspicious_zero(self):
        doc = {"LOC": 0, "modules": {"p": {"classes": {"a.C": {"LOC": 1}}}}}
        with tempfile.TemporaryDirectory() as d:
            p = _write(doc, Path(d))
            _, diag = metric_loader.load_metric_json(p)
            self.assertTrue(any(w["code"] == "SUSPICIOUS_ZERO" for w in diag.warnings))

    def test_non_finite_value(self):
        doc = {"LOC": float("nan"), "modules": {"p": {"classes": {"a.C": {"LOC": 1}}}}}
        with tempfile.TemporaryDirectory() as d:
            p = _write(doc, Path(d))
            pm, diag = metric_loader.load_metric_json(p)
            self.assertIsNone(pm.metrics["LOC"])
            self.assertTrue(any(w["code"] == "NON_FINITE_VALUE" for w in diag.warnings))


if __name__ == "__main__":
    unittest.main()
