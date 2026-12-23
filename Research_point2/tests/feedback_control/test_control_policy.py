import unittest

from Research_point2.Refactoring_Agent.feedback_control import control_policy
from Research_point2.Refactoring_Agent.feedback_control.config import load_config
from Research_point2.Refactoring_Agent.feedback_control.schemas import QualityComparison, SessionState


def _cmp(total=0.0, progress=(), regressions=0.0, max_drop=0.0, files=1, churn=10):
    return QualityComparison(
        total_delta=total,
        metrics=[],
        target_progress=[{"metric_id": "CBO", "progress": p} for p in progress],
        regressions={"metric_ids": [], "weighted_regression": regressions, "max_score_drop": max_drop},
        dimensions=[],
        change_scope={"changed_files": files, "churn": churn, "strategy": None},
    )


class TestControlPolicy(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()

    def test_accept_project_improved(self):
        cd, reasons = control_policy.decide_quality_candidate(_cmp(total=0.1), self.cfg)
        self.assertEqual(cd, "accepted")
        self.assertIn("project_improved", reasons)

    def test_accept_target_progress_flat_total(self):
        # ΔS=0 but target class excess reduced
        cd, _ = control_policy.decide_quality_candidate(_cmp(total=0.0, progress=(0.3,)), self.cfg)
        self.assertEqual(cd, "accepted")

    def test_reject_total_degraded(self):
        cd, reasons = control_policy.decide_quality_candidate(_cmp(total=-0.5), self.cfg)
        self.assertEqual(cd, "rejected")
        self.assertIn("total_score_materially_degraded", reasons)

    def test_reject_target_reversed(self):
        cd, reasons = control_policy.decide_quality_candidate(_cmp(total=0.0, progress=(-0.3,)), self.cfg)
        self.assertEqual(cd, "rejected")
        self.assertIn("target_reversed", reasons)

    def test_accept_tiny_negative_delta_with_target_progress(self):
        # ΔS within epsilon + target progress → must NOT be "degraded" → accept
        cd, reasons = control_policy.decide_quality_candidate(_cmp(total=-1e-7, progress=(0.3,)), self.cfg)
        self.assertEqual(cd, "accepted")
        self.assertIn("target_entity_progress", reasons)

    def test_reject_negative_delta_beyond_epsilon(self):
        cd, reasons = control_policy.decide_quality_candidate(_cmp(total=-0.01, progress=(0.3,)), self.cfg)
        self.assertEqual(cd, "rejected")
        self.assertIn("total_score_materially_degraded", reasons)

    def test_reject_regression_over_tolerance(self):
        cd, reasons = control_policy.decide_quality_candidate(_cmp(total=0.1, regressions=0.05), self.cfg)
        self.assertEqual(cd, "rejected")
        self.assertIn("regression_over_tolerance", reasons)

    def test_stalled_no_change(self):
        cd, reasons = control_policy.decide_quality_candidate(_cmp(total=0.0, progress=(0.0,)), self.cfg)
        self.assertEqual(cd, "stalled")

    def test_reject_scope_over_budget(self):
        cd, reasons = control_policy.decide_quality_candidate(_cmp(total=0.1, files=10, churn=1000), self.cfg)
        self.assertEqual(cd, "rejected")
        self.assertIn("change_scope_over_budget", reasons)


class TestShouldStop(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()

    def test_no_targets_stop(self):
        st = SessionState(session_id="s", current_task_id="t1")
        r = control_policy.should_stop(st, self.cfg, next_target_available=False, latest_mmi=None)
        self.assertEqual(r[0], "stop_no_targets")

    def test_stagnation(self):
        st = SessionState(session_id="s", current_task_id="t1", stagnation_count=2)
        r = control_policy.should_stop(st, self.cfg, next_target_available=True, latest_mmi=None)
        self.assertEqual(r[0], "stop_stagnation")

    def test_iteration_limit(self):
        st = SessionState(session_id="s", current_task_id="t1", quality_iteration_count=10)
        r = control_policy.should_stop(st, self.cfg, next_target_available=True, latest_mmi=None)
        self.assertEqual(r[0], "stop_iteration_limit")

    def test_target_reached(self):
        self.cfg["adaptive_control"]["target_mmi_score"] = 8.0
        st = SessionState(session_id="s", current_task_id="t1")
        r = control_policy.should_stop(st, self.cfg, next_target_available=True, latest_mmi=8.5)
        self.assertEqual(r[0], "stop_target_reached")


if __name__ == "__main__":
    unittest.main()
