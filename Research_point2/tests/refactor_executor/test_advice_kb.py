"""Advice knowledge base integration: strategy vocabulary + guidance expansion."""

import unittest

from Research_point2.Refactoring_Agent.refactor_executor import advice_kb
from Research_point2.Refactoring_Agent.refactor_executor.schemas import (
    LEGACY_STRATEGIES,
    NO_SAFE_REFACTOR,
    REFACTORING_STRATEGY_VOCABULARY,
    STRATEGIES,
)


class TestStrategyVocabulary(unittest.TestCase):
    def test_b_vocabulary_has_19_keys(self):
        self.assertEqual(len(REFACTORING_STRATEGY_VOCABULARY), 19)

    def test_legal_set_is_superset_of_b_vocabulary(self):
        self.assertTrue(REFACTORING_STRATEGY_VOCABULARY <= STRATEGIES)

    def test_sentinel_and_legacy_retained(self):
        self.assertIn(NO_SAFE_REFACTOR, STRATEGIES)
        self.assertTrue(LEGACY_STRATEGIES <= STRATEGIES)


class TestBuildRefactoringGuidance(unittest.TestCase):
    def test_known_metric_expands_full_block(self):
        evidence = [{"metric_id": "LCOM", "refactoring_advice": "fallback-summary"}]
        g = advice_kb.build_refactoring_guidance(evidence)
        self.assertIn("LCOM", g)
        block = g["LCOM"]
        for field in ("problem_meaning", "result_indication", "trigger_policy", "summary", "cases", "checks", "pitfalls"):
            self.assertIn(field, block)
        self.assertTrue(block["summary"])
        self.assertIsInstance(block["cases"], list)

    def test_unknown_metric_falls_back_to_compact_summary(self):
        evidence = [{"metric_id": "NON_EXISTENT", "refactoring_advice": "only-this-summary"}]
        g = advice_kb.build_refactoring_guidance(evidence)
        self.assertEqual(g, {"NON_EXISTENT": {"summary": "only-this-summary"}})

    def test_empty_evidence(self):
        self.assertEqual(advice_kb.build_refactoring_guidance([]), {})

    def test_load_kb_returns_dict(self):
        kb = advice_kb.load_advice_kb()
        self.assertIsInstance(kb, dict)
        self.assertIn("metrics", kb)
        self.assertIn("strategies", kb)


if __name__ == "__main__":
    unittest.main()
