"""Mock closed-loop: drive the session state machine through accept/repair/stop (doc 22.6)."""

import unittest

from Research_point2.Refactoring_Agent.feedback_control.config import load_config
from Research_point2.Refactoring_Agent.feedback_control.schemas import SessionState
from Research_point2.Refactoring_Agent.feedback_control.session_controller import advance


class TestMockClosedLoop(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()

    def test_repair_then_accept_then_stop(self):
        st = SessionState(session_id="s1", current_task_id="task-1")

        # 1) behavior fail -> repair (budget 0 < 2)
        d, r = advance(st, "behavior_repair", "failed_candidate", True, None, self.cfg)
        self.assertEqual(d, "continue_behavior_repair")
        self.assertEqual(st.behavior_repair_count, 1)

        # 2) repaired candidate passes -> accept (next target available)
        d, r = advance(st, "accepted", "passed", True, 0.1, self.cfg)
        self.assertEqual(d, "continue_quality_reoptimization")
        self.assertEqual(st.stagnation_count, 0)

        # 3) after relocate, no eligible targets -> stop
        st.current_task_id = "task-2"
        d, r = advance(st, "accepted", "passed", False, 0.1, self.cfg)
        self.assertEqual(d, "stop_no_targets")

    def test_behavior_repair_budget_exhausted(self):
        st = SessionState(session_id="s2", current_task_id="task-1")
        advance(st, "behavior_repair", "failed_candidate", True, None, self.cfg)
        d, r = advance(st, "behavior_repair", "failed_candidate", True, None, self.cfg)
        self.assertEqual(d, "reject_and_continue")  # budget (2) exhausted

    def test_reject_then_stagnation_stop(self):
        st = SessionState(session_id="s3", current_task_id="task-1")
        d, _ = advance(st, "rejected", "passed", True, None, self.cfg)
        self.assertEqual(d, "continue_quality_reoptimization")
        d, _ = advance(st, "stalled", "passed", True, None, self.cfg)
        # stagnation_count now 2 -> patience 2 -> stop
        self.assertEqual(d, "stop_stagnation")

    def test_environment_block_stop(self):
        st = SessionState(session_id="s4", current_task_id="task-1")
        d, r = advance(st, "blocked_environment", "blocked_environment", True, None, self.cfg)
        self.assertEqual(d, "stop_blocked")


if __name__ == "__main__":
    unittest.main()
