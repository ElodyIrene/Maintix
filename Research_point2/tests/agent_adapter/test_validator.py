import tempfile
import unittest
from pathlib import Path

from Research_point2.Agent_Adapter import validator


class TestValidator(unittest.TestCase):
    def test_missing_files_reported(self):
        with tempfile.TemporaryDirectory() as d:
            errors, _ = validator.validate_bundle(Path(d))
            codes = {e["code"] for e in errors}
            self.assertIn("MISSING_OUTPUT", codes)

    def test_bad_json_reported(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "manifest.json").write_text("{ bad", encoding="utf-8")
            errors, _ = validator.validate_bundle(d)
            self.assertTrue(any(e["code"] == "BAD_JSON" for e in errors))


if __name__ == "__main__":
    unittest.main()
