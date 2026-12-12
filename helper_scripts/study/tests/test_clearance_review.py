"""PROCEDURAL. Verify paired scoring, budget enforcement, and expected random-review loss."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forecast_agents.review_evaluation import METRICS, panel_scores, score_case


class ClearanceReview(unittest.TestCase):
    def test_only_reviewed_cases_receive_their_clearance(self):
        cases = {
            str(i): {"unreviewed": dict.fromkeys(METRICS, 10.0),
                     "reviewed": dict.fromkeys(METRICS, 10.0-i)}
            for i in range(8)
        }
        result = panel_scores(cases, {"team": ["0","3"]})["horizontal_m"]
        self.assertEqual(result["team"], 10-3/8)
        self.assertEqual(result["hindsight"], 10-13/8)
        self.assertAlmostEqual(result["uniform"], 10-7/8)

    def test_same_target_under_both_information_conditions(self):
        spec = dict(origin=[0,0], scale_m_per_degree=[111_000,111_000],
                    points={"two_report_constant_velocity": {"north":[.1,0], "south":[-.1,0]}},
                    branches={"north":[0,11100], "south":[0,-11100]},
                    bare_velocity_en_m=[0,0], bare_flow_en_m=[[0,0]])
        score=score_case(spec,[.1,0],"north","two_report_constant_velocity")
        self.assertAlmostEqual(score["reviewed"]["horizontal_m"],0)
        self.assertAlmostEqual(score["reviewed"]["energy_m"],0)
        self.assertGreater(score["unreviewed"]["horizontal_m"],10_000)
        self.assertAlmostEqual(score["unreviewed"]["energy_m"],5550)

    def test_duplicate_review_rejected(self):
        with self.assertRaisesRegex(ValueError,"Invalid review budget"):
            panel_scores(dict.fromkeys("12345678", None), {"team": ["1","1"]})


if __name__=="__main__":
    unittest.main()
