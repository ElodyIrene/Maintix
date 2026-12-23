import unittest

from Research_point2.Refactoring_Agent.target_locator import ranker
from Research_point2.Refactoring_Agent.target_locator.config import load_config
from Research_point2.Refactoring_Agent.target_locator.schemas import Diagnostics


class TestRanker(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()

    def test_full_weights(self):
        avail = {"Q": "available", "N": "available", "H": "available", "R": "available"}
        w, mode = ranker.effective_ranking_weights(avail, self.cfg)
        self.assertAlmostEqual(w["Q"], 0.60)
        self.assertAlmostEqual(w["N"], 0.30)
        self.assertAlmostEqual(w["H"], 0.00)
        self.assertAlmostEqual(w["R"], 0.10)
        self.assertEqual(mode, "none")

    def test_fallback_defaults_match_config(self):
        # Missing ranking keys must not silently switch to the old 0.55/0.25/0.10.
        w, _ = ranker.effective_ranking_weights(
            {"Q": "available", "N": "available", "H": "available", "R": "available"},
            {"ranking": {}},
        )
        self.assertAlmostEqual(w["Q"], 0.60)
        self.assertAlmostEqual(w["N"], 0.30)
        self.assertAlmostEqual(w["H"], 0.00)
        self.assertAlmostEqual(w["R"], 0.10)

    def test_quality_only_degradation(self):
        avail = {"Q": "available", "N": "unavailable", "H": "unavailable", "R": "unavailable"}
        w, mode = ranker.effective_ranking_weights(avail, self.cfg)
        self.assertAlmostEqual(w["Q"], 1.0)
        self.assertAlmostEqual(w["N"], 0.0)
        self.assertAlmostEqual(w["H"], 0.0)
        self.assertAlmostEqual(w["R"], 0.0)
        self.assertEqual(mode, "quality_only")

    def test_no_risk_degradation(self):
        avail = {"Q": "available", "N": "available", "H": "available", "R": "unavailable"}
        w, mode = ranker.effective_ranking_weights(avail, self.cfg)
        # positives renormalized to sum 1, risk zeroed
        self.assertAlmostEqual(w["Q"] + w["N"] + w["H"], 1.0)
        self.assertAlmostEqual(w["R"], 0.0)

    def test_deterministic_tie_break(self):
        features = {c: {"normalized": {"Q": 0.5, "N": 0.0, "H": 0.0, "R": 0.0}} for c in ("class:B", "class:A")}
        q_raw = {"class:A": 0.3, "class:B": 0.7}
        vcount = {"class:A": 2, "class:B": 2}
        avail = {"Q": "available", "N": "unavailable", "H": "unavailable", "R": "unavailable"}
        ranked, _, _ = ranker.rank_candidates(["class:B", "class:A"], features, q_raw, vcount, self.cfg, avail, Diagnostics())
        # same P -> Q_raw desc -> class:B (0.7) before class:A (0.3)
        self.assertEqual([r["entity_id"] for r in ranked], ["class:B", "class:A"])

    def test_constant_features_zero_and_stable(self):
        features = {c: {"normalized": {"Q": 0.0, "N": 0.0, "H": 0.0, "R": 0.0}} for c in ("class:A",)}
        q_raw = {"class:A": 1.0}
        vcount = {"class:A": 1}
        avail = {"Q": "available", "N": "available", "H": "available", "R": "available"}
        ranked, _, _ = ranker.rank_candidates(["class:A"], features, q_raw, vcount, self.cfg, avail, Diagnostics())
        self.assertAlmostEqual(ranked[0]["priority_score"], 0.0)


if __name__ == "__main__":
    unittest.main()
