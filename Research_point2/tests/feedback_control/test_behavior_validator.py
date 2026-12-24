import unittest

from Research_point2.Refactoring_Agent.feedback_control import behavior_validator
from Research_point2.Refactoring_Agent.feedback_control.config import load_config
from Research_point2.Refactoring_Agent.feedback_control.schemas import CommandResult


class FakeRunner:
    def __init__(self, results):
        self.results = list(results)
        self.calls = []

    def run(self, argv, cwd, timeout, max_output_bytes=200000, env=None):
        self.calls.append(argv)
        r = self.results.pop(0)
        return CommandResult(returncode=r[0], stdout=r[1], stderr=r[2])


class TestBehaviorValidator(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path

        self.tmp = Path(tempfile.mkdtemp(prefix="bhv_"))
        self.cfg = load_config()
        # a fake "candidate" with a pom.xml so build detection works
        self.root = self.tmp / "proj"
        self.root.mkdir()
        (self.root / "pom.xml").write_text("<project/>", encoding="utf-8")

    def test_pass(self):
        r = FakeRunner([(0, "", ""), (0, "", "")])  # compile ok, tests ok
        b = behavior_validator.run_behavior(self.root, None, self.cfg, command_runner=r)
        self.assertEqual(b.status, "passed")

    def test_compile_failed(self):
        r = FakeRunner([(1, "", "error: cannot find symbol\n")])
        b = behavior_validator.run_behavior(self.root, None, self.cfg, command_runner=r)
        self.assertEqual(b.status, "failed_candidate")
        self.assertTrue(b.summaries)

    def test_tests_failed(self):
        r = FakeRunner([(0, "", ""), (1, "", "FAIL: testFoo\n")])
        b = behavior_validator.run_behavior(self.root, None, self.cfg, command_runner=r)
        self.assertEqual(b.status, "failed_candidate")

    def test_build_tool_missing(self):
        r = FakeRunner([(-2, "", "command not found")])
        b = behavior_validator.run_behavior(self.root, None, self.cfg, command_runner=r)
        self.assertEqual(b.status, "blocked_environment")

    def test_dependency_resolution_env(self):
        r = FakeRunner([(1, "", "Could not resolve dependencies: ...")])
        b = behavior_validator.run_behavior(self.root, None, self.cfg, command_runner=r)
        self.assertEqual(b.status, "blocked_environment")

    def test_compile_only_when_no_tests(self):
        self.cfg["behavior"]["run_existing_tests"] = False
        r = FakeRunner([(0, "", "")])
        b = behavior_validator.run_behavior(self.root, None, self.cfg, command_runner=r)
        self.assertEqual(b.status, "compile_only")

    def test_build_system_unknown(self):
        # no pom.xml/gradle -> blocked_environment
        import tempfile
        from pathlib import Path

        empty = Path(tempfile.mkdtemp(prefix="bhv_empty_"))
        b = behavior_validator.run_behavior(empty, None, self.cfg, command_runner=FakeRunner([]))
        self.assertEqual(b.status, "blocked_environment")


if __name__ == "__main__":
    unittest.main()
