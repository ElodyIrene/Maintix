import json
import tempfile
import unittest
from pathlib import Path

from Research_point2.Refactoring_Agent.refactor_executor import _util, executor
from Research_point2.Refactoring_Agent.refactor_executor.errors import ModelConfigError

from .fixtures import (
    SERVICE_REL,
    create_adapter_dir,
    create_java_project,
    create_locator_dir,
    make_fake_fixture,
    write_fake_fixture,
)


class TestE2E(unittest.TestCase):
    def _setup(self, d):
        proj = create_java_project(d)
        adapter = create_adapter_dir(d)
        locator = create_locator_dir(d)
        service_hash = _util.sha256_file(proj / SERVICE_REL)
        fixture = write_fake_fixture(d, service_hash)
        return proj, adapter, locator, fixture

    def test_initial_e2e(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            proj, adapter, locator, fixture = self._setup(d)
            out = d / "exec"
            result = executor.execute(locator, adapter, proj, out, provider="fake", fixture_path=fixture)
            self.assertEqual(result.status, "candidate_ready")
            cand = out / "workspace" / "candidate" / SERVICE_REL
            self.assertIn("int y = x;", cand.read_text(encoding="utf-8"))
            # original untouched
            self.assertIn("int y = a + b;", (proj / SERVICE_REL).read_text(encoding="utf-8"))

            cm = json.loads((out / "candidate_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(cm["status"], "candidate_ready")
            self.assertEqual(cm["validation"]["compile"], "not_run")
            self.assertEqual(cm["validation"]["mmi_score"], "not_run")
            self.assertEqual(cm["acceptance"], "pending_feedback_control")

            # trace has tool records
            trace = (out / "agent_trace.jsonl").read_text(encoding="utf-8")
            self.assertIn("TOOL_RESULT", trace)
            self.assertIn("inspect_class_structure", trace)

            # validate-result
            vr = executor.validate_result(out)
            self.assertTrue(vr["valid"], vr["problems"])

    def test_original_not_modified_by_tool_reads(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            proj, adapter, locator, fixture = self._setup(d)
            before = _util.source_tree_fingerprint(proj)
            out = d / "exec"
            executor.execute(locator, adapter, proj, out, provider="fake", fixture_path=fixture)
            after = _util.source_tree_fingerprint(proj)
            self.assertEqual(before, after)

    def test_feedback_e2e(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            proj, adapter, locator, fixture = self._setup(d)
            fp = _util.source_tree_fingerprint(proj)
            fb = d / "feedback.json"
            fb.write_text(json.dumps({
                "schema_version": "1.0", "feedback_id": "fb-1", "iteration_index": 1,
                "task_id": "locator-0001", "target_entity_id": "class:com.example.Service",
                "previous_candidate_id": "candidate-locator-0001",
                "decision": "revise",
                "next_baseline": {"source_root": str(proj), "source_fingerprint": fp},
                "quality_feedback": {"regressions": ["LCOM"]},
                "behavior_feedback": {"compile": "passed", "tests": "failed", "failure_summaries": ["assertion"]},
                "next_iteration_guidance": {"focus_metric_ids": ["LCOM"], "avoid_patterns": ["改变异常类型"]},
            }), encoding="utf-8")
            out = d / "exec"
            result = executor.execute(locator, adapter, proj, out, provider="fake", fixture_path=fixture, feedback_path=fb)
            self.assertEqual(result.status, "candidate_ready")
            manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["iteration_mode"], "feedback")
            self.assertEqual(manifest["feedback_id"], "fb-1")
            self.assertTrue((out / "iteration_context.json").is_file())

    def test_feedback_non_revise_no_model(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            proj, adapter, locator, fixture = self._setup(d)
            fp = _util.source_tree_fingerprint(proj)
            fb = d / "feedback.json"
            fb.write_text(json.dumps({
                "task_id": "locator-0001", "target_entity_id": "class:com.example.Service",
                "decision": "accepted", "next_baseline": {"source_fingerprint": fp},
            }), encoding="utf-8")
            out = d / "exec"
            result = executor.execute(locator, adapter, proj, out, provider="fake", fixture_path=fixture, feedback_path=fb)
            self.assertEqual(result.status, "no_model_call")

    def test_real_model_blocked(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            proj, adapter, locator, fixture = self._setup(d)
            out = d / "exec"
            with self.assertRaises(ModelConfigError) as ctx:
                executor.execute(locator, adapter, proj, out, provider="real", fixture_path=fixture)
            self.assertIn("MODEL_CONFIG_REQUIRED", str(ctx.exception))

    def test_scope_approval_needed(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            proj, adapter, locator, fixture = self._setup(d)
            # rewrite fixture plan to require scope approval
            data = make_fake_fixture(_util.sha256_file(proj / SERVICE_REL))
            data[0]["body"]["strategy"] = "extract_class"
            data[0]["body"]["requires_scope_approval"] = True
            data[0]["body"]["requested_write_paths"] = [SERVICE_REL, "src/main/java/com/example/NewHelper.java"]
            fixture2 = d / "agent_actions_scope.json"
            fixture2.write_text(json.dumps(data), encoding="utf-8")
            out = d / "exec"
            result = executor.execute(locator, adapter, proj, out, provider="fake", fixture_path=fixture2)
            self.assertEqual(result.status, "needs_scope_approval")
            self.assertTrue((out / "scope_request.json").is_file())

    def test_invalid_approval_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            proj, adapter, locator, fixture = self._setup(d)
            ap = d / "approval.json"
            ap.write_text(json.dumps({"task_id": "locator-0001", "source_fingerprint": "deadbeef",
                                      "approved_paths": [{"path": SERVICE_REL, "operation": "modify"}]}), encoding="utf-8")
            out = d / "exec"
            with self.assertRaises(Exception):
                executor.execute(locator, adapter, proj, out, provider="fake", fixture_path=fixture,
                                 scope_approval_path=ap)

    def test_stale_locator_task(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            proj, adapter, locator, fixture = self._setup(d)
            # inject a wrong target source_sha256 -> STALE_LOCATOR_TASK
            tasks = json.loads((locator / "refactoring_tasks.json").read_text(encoding="utf-8"))
            tasks["tasks"][0]["target"]["source_sha256"] = "deadbeef" * 8
            (locator / "refactoring_tasks.json").write_text(json.dumps(tasks), encoding="utf-8")
            out = d / "exec"
            with self.assertRaises(Exception) as ctx:
                executor.execute(locator, adapter, proj, out, provider="fake", fixture_path=fixture)
            self.assertIn("STALE_LOCATOR_TASK", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
