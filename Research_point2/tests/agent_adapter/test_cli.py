import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from .fixtures import REPO_ROOT


def _run_cli(*args, timeout=120):
    return subprocess.run(
        [sys.executable, "-m", "Research_point2.Agent_Adapter", *args],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


class TestCLI(unittest.TestCase):
    def test_help(self):
        r = _run_cli("--help")
        self.assertEqual(r.returncode, 0)

    def test_import_missing_file_exit_2(self):
        with tempfile.TemporaryDirectory() as d:
            r = _run_cli(
                "import",
                "--metrics", str(Path(d) / "no_metric.json"),
                "--enre", str(Path(d) / "no_enre.json"),
                "--params", str(Path(d)),
                "--output", str(Path(d) / "out"),
            )
            self.assertEqual(r.returncode, 2)

    def test_validate_missing_bundle_exit_2(self):
        with tempfile.TemporaryDirectory() as d:
            r = _run_cli("validate", "--bundle", str(Path(d) / "nope"))
            self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
