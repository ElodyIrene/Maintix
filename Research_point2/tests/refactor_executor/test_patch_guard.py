import tempfile
import unittest
from pathlib import Path

from Research_point2.Refactoring_Agent.refactor_executor import _util, patch_applier, patch_guard

from .fixtures import SERVICE_REL, create_java_project


class TestPatchGuard(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="patch_"))
        self.proj = create_java_project(self.tmp)
        self.workspace = self.proj  # operate directly on the project copy in unit tests
        self.hash = _util.sha256_file(self.workspace / SERVICE_REL)

    def _proposal(self, edits):
        return {"edits": edits}

    def test_reject_path_traversal(self):
        _, errs = patch_guard.validate_edit_proposal(
            self._proposal([{"path": "../secret.java", "operation": "modify", "base_sha256": self.hash,
                             "match_text": "x", "replacement_text": "y"}]),
            self.workspace, [SERVICE_REL], False)
        self.assertTrue(any("拒绝 ../" in e["error"] for e in errs))

    def test_reject_absolute_path(self):
        _, errs = patch_guard.validate_edit_proposal(
            self._proposal([{"path": "C:/evil.java", "operation": "modify", "base_sha256": self.hash,
                             "match_text": "x", "replacement_text": "y"}]),
            self.workspace, [SERVICE_REL], False)
        self.assertTrue(any("拒绝绝对路径" in e["error"] for e in errs))

    def test_reject_non_java(self):
        _, errs = patch_guard.validate_edit_proposal(
            self._proposal([{"path": "pom.xml", "operation": "modify", "base_sha256": self.hash,
                             "match_text": "x", "replacement_text": "y"}]),
            self.workspace, [SERVICE_REL], False)
        self.assertTrue(any("只允许 .java" in e["error"] for e in errs))

    def test_reject_unapproved_write_path(self):
        _, errs = patch_guard.validate_edit_proposal(
            self._proposal([{"path": "src/main/java/com/example/Other.java", "operation": "modify",
                             "base_sha256": "x", "match_text": "x", "replacement_text": "y"}]),
            self.workspace, [SERVICE_REL], False)
        self.assertTrue(any("未在授权范围" in e["error"] for e in errs))

    def test_reject_base_hash_mismatch(self):
        _, errs = patch_guard.validate_edit_proposal(
            self._proposal([{"path": SERVICE_REL, "operation": "modify", "base_sha256": "badhash",
                             "match_text": "x", "replacement_text": "y"}]),
            self.workspace, [SERVICE_REL], False)
        self.assertTrue(any("base_sha256 不匹配" in e["error"] for e in errs))

    def test_reject_create_without_approval(self):
        _, errs = patch_guard.validate_edit_proposal(
            self._proposal([{"path": "src/main/java/com/example/New.java", "operation": "create",
                             "replacement_text": "class New {}"}]),
            self.workspace, [SERVICE_REL], False)
        self.assertTrue(any("未授权新建" in e["error"] for e in errs))

    def test_apply_modify_transactional(self):
        validated, errs = patch_guard.validate_edit_proposal(
            self._proposal([{"path": SERVICE_REL, "operation": "modify", "base_sha256": self.hash,
                             "match_text": "        int y = a + b;", "replacement_text": "        int y = x;"}]),
            self.workspace, [SERVICE_REL], False)
        self.assertEqual(errs, [])
        changed, diff = patch_applier.apply_edits_transactional(validated, self.workspace)
        self.assertEqual(len(changed), 1)
        self.assertIn("int y = x;", (self.workspace / SERVICE_REL).read_text())
        self.assertIn("--- a/" + SERVICE_REL, diff)


if __name__ == "__main__":
    unittest.main()
