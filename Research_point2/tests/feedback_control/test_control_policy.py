import unittest

from Research_point2.Refactoring_Agent.feedback_control import control_policy
from Research_point2.Refactoring_Agent.feedback_control.config import load_config
from Research_point2.Refactoring_Agent.feedback_control.schemas import QualityComparison, SessionState


def _cmp(total=0.0, benefit=0.0, loss=0.0, max_metric_drop=0.0,
         target_status="unavailable", target_benefit=0.0, target_loss=0.0,
         target_max_reg=0.0, files=1, churn=10):
    return QualityComparison(
        total_delta=total,
        metrics=[],
        target_progress=[],
        regressions={"metric_ids": [], "weighted_regression": 0.0, "max_score_drop": 0.0},
        dimensions=[],
        change_scope={"changed_files": files, "churn": churn, "strategy": None},
        project_tradeoff={"benefit": benefit, "loss": loss, "max_metric_drop": max_metric_drop},
        target_tradeoff={"status": target_status, "benefit": target_benefit, "loss": target_loss,
                         "reversed": False, "max_regression": target_max_reg},
    )


class TestControlPolicy(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()

    # --- v2 weighted-tradeoff semantics (doc 修订版 §15) ---

    def test_accept_project_path(self):
        # benefit 0.016, loss 0.003, λ=2 -> U_P=0.010 > 0.0001, total rises
        cd, reasons = control_policy.decide_quality_candidate(
            _cmp(total=0.1, benefit=0.016, loss=0.003), self.cfg)
        self.assertEqual(cd, "accepted")
        self.assertIn("project_qualified", reasons)

    def test_reject_insufficient_compensation(self):
        # benefit 0.016, loss 0.010 -> U_P=-0.004 < 0, no guard exceeded
        cd, reasons = control_policy.decide_quality_candidate(
            _cmp(total=0.1, benefit=0.016, loss=0.010), self.cfg)
        self.assertEqual(cd, "rejected")
        self.assertIn("insufficient_compensation", reasons)

    def test_reject_total_score_degraded(self):
        cd, reasons = control_policy.decide_quality_candidate(_cmp(total=-0.5), self.cfg)
        self.assertEqual(cd, "rejected")
        self.assertIn("total_score_degraded", reasons)

    def test_reject_project_loss_over_limit(self):
        cd, reasons = control_policy.decide_quality_candidate(
            _cmp(total=0.1, benefit=0.1, loss=0.03), self.cfg)
        self.assertEqual(cd, "rejected")
        self.assertIn("project_loss_over_limit", reasons)

    def test_reject_single_metric_drop_over_limit(self):
        cd, reasons = control_policy.decide_quality_candidate(
            _cmp(total=0.1, benefit=0.1, max_metric_drop=0.3), self.cfg)
        self.assertEqual(cd, "rejected")
        self.assertIn("single_metric_drop_over_limit", reasons)

    def test_reject_single_target_regression_over_limit(self):
        cd, reasons = control_policy.decide_quality_candidate(
            _cmp(total=0.1, benefit=0.1, target_status="available",
                 target_benefit=0.05, target_max_reg=0.3), self.cfg)
        self.assertEqual(cd, "rejected")
        self.assertIn("single_target_regression_over_limit", reasons)

    def test_reject_scope_over_budget(self):
        cd, reasons = control_policy.decide_quality_candidate(
            _cmp(total=0.1, benefit=0.1, files=10, churn=1000), self.cfg)
        self.assertEqual(cd, "rejected")
        self.assertIn("change_scope_over_budget", reasons)

    def test_target_reversed_no_longer_rejects(self):
        # target reversed (U_T negative) but project path qualifies -> accepted
        cd, reasons = control_policy.decide_quality_candidate(
            _cmp(total=0.1, benefit=0.016, loss=0.003,
                 target_status="available", target_benefit=0.0, target_loss=0.1,
                 target_max_reg=0.1), self.cfg)
        self.assertEqual(cd, "accepted")
        self.assertIn("project_qualified", reasons)

    def test_accept_target_path_flat_total(self):
        # project score unchanged, local bounded progress clears threshold
        cd, reasons = control_policy.decide_quality_candidate(
            _cmp(total=0.0, benefit=0.0, loss=0.0, target_status="available",
                 target_benefit=0.01, target_loss=0.0), self.cfg)
        self.assertEqual(cd, "accepted")
        self.assertIn("target_qualified", reasons)

    def test_target_path_blocked_by_visible_project_loss(self):
        # local U_T positive but project loss visible and uncompensated
        cd, reasons = control_policy.decide_quality_candidate(
            _cmp(total=0.0, benefit=0.0, loss=0.01, target_status="available",
                 target_benefit=0.01, target_loss=0.0), self.cfg)
        self.assertEqual(cd, "rejected")

    def test_stalled_tiny_gain_no_loss(self):
        cd, reasons = control_policy.decide_quality_candidate(
            _cmp(total=1e-5, benefit=0.00001, loss=0.0), self.cfg)
        self.assertEqual(cd, "stalled")
        self.assertIn("below_min_utility", reasons)

    def test_stalled_no_change(self):
        cd, reasons = control_policy.decide_quality_candidate(
            _cmp(total=0.0, benefit=0.0, loss=0.0), self.cfg)
        self.assertEqual(cd, "stalled")

    def test_no_source_change_stalls(self):
        cd, reasons = control_policy.decide_quality_candidate(
            _cmp(total=0.0, files=0, churn=0), self.cfg)
        self.assertEqual(cd, "stalled")
        self.assertIn("no_source_change", reasons)

    def test_score_change_without_source_change_rejects(self):
        cd, reasons = control_policy.decide_quality_candidate(
            _cmp(total=0.1, files=0, churn=0), self.cfg)
        self.assertEqual(cd, "rejected")
        self.assertIn("score_changed_without_source_change", reasons)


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

    def test_same_task_failures(self):
        st = SessionState(session_id="s", current_task_id="t1", same_task_failure_count=2)
        r = control_policy.should_stop(st, self.cfg, next_target_available=True, latest_mmi=None)
        self.assertEqual(r[0], "stop_same_task_failures")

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
